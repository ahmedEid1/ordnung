"""The whole way of a letter: from the upload to the calendar, over the web API."""

import asyncio
import json
import sqlite3
import time
from contextlib import closing
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from ordnung.app import create_app
from ordnung.claude import ClaudeError
from ordnung.law import Claim
from ordnung.store import Store


def action(**changes):
    base = {"title": "Go", "detail": "Do it.", "optional": False, "deadline": None, "quote": "x"}
    return base | changes


def reading(*actions):
    return {
        "sender": "Muster GmbH",
        "title": "Dismissal",
        "letter_date": "2026-12-01",
        "summary": "Your job ends.",
        "actions": list(actions),
        "payment": None,
        "warnings": [],
        "reply_ideas": [],
    }


@pytest.fixture
def web(tmp_path):
    with TestClient(create_app(Store(tmp_path / "letters.db")), base_url="http://127.0.0.1") as client:
        yield client


def when_read(web, id):
    """The letter, once it has been read."""
    for _ in range(200):
        letter = web.get(f"/api/letters/{id}").json()
        if letter["status"] != "reading":
            return letter
        time.sleep(0.02)
    raise TimeoutError


def upload(web, file, **form):
    response = web.post("/api/letters", files={"files": ("letter.pdf", file)}, data=form)
    assert response.status_code == 201, response.text
    return when_read(web, response.json())


def dismissal(fake_claude):
    fake_claude.uses_deadline(rule="dismissal_court_action", letter_date="2026-12-01", state="BE")
    fake_claude.answers_with(reading(action(title="Go to the labour court", deadline="d1"), action(title="Rest")))


def test_a_letter_from_upload_to_calendar(web, fake_claude, tax_letter):
    dismissal(fake_claude)
    letter = upload(web, tax_letter, language="Polski")
    id = letter["id"]
    assert (letter["status"], letter["sender"], letter["pages"]) == ("read", "Muster GmbH", 1)
    court, rest = letter["todos"]
    assert court["receipt"]["due"] == "2026-12-22"
    assert court["receipt"]["depends_on_arrival"]
    assert rest["receipt"] is None

    # The day it arrived changes the date at once, without asking Claude again
    changed = web.patch(f"/api/letters/{id}", json={"arrived_on": "2026-12-04"}).json()
    assert changed["todos"][0]["receipt"]["due"] == "2026-12-28"
    (row,) = web.get("/api/letters").json()
    assert (row["next_step"], row["due"]) == ("Go to the labour court", "2026-12-28")
    calendar = web.get("/api/calendar.ics").text
    assert "DTSTART;VALUE=DATE:20261228" in calendar
    assert all(len(line.encode()) <= 75 for line in calendar.split("\r\n"))

    # What is done leaves the list and the calendar
    web.patch(f"/api/letters/{id}", json={"done": [0]})
    (row,) = web.get("/api/letters").json()
    assert (row["next_step"], row["due"]) == ("Rest", None)
    assert "BEGIN:VEVENT" not in web.get("/api/calendar.ics").text

    assert web.delete(f"/api/letters/{id}").status_code == 204
    assert web.get(f"/api/letters/{id}").status_code == 404
    assert web.get("/api/letters").json() == []


def test_the_quote_is_marked_on_the_page(web, fake_claude, tax_letter):
    fake_claude.answers_with(reading(action(quote="Einkommensteuerbescheid 2025"), action(quote="Not in there")))
    letter = upload(web, tax_letter)
    found, missing = letter["todos"]
    assert [mark["page"] for mark in found["marks"]] == [1]
    assert missing["marks"] == []
    page = web.get(f"/api/letters/{letter['id']}/pages/1")
    assert page.headers["content-type"] == "image/jpeg"
    assert page.headers["cache-control"] == "no-store"
    assert web.get(f"/api/letters/{letter['id']}/pages/2").status_code == 422


def test_a_failed_reading_can_be_repeated(web, fake_claude, photo):
    fake_claude.fails(529, "overloaded_error")
    letter = upload(web, photo)
    id = letter["id"]
    assert letter["status"] == "failed"
    assert "Try again" in letter["error"]
    assert web.post(f"/api/letters/{id}/reply", json={"text": "hello"}).status_code == 409

    fake_claude.answers_with(reading())
    web.post(f"/api/letters/{id}/read")
    assert when_read(web, id)["status"] == "read"


def test_a_reply(web, fake_claude, tax_letter):
    fake_claude.answers_with(reading())
    id = upload(web, tax_letter)["id"]
    fake_claude.writes("Sehr geehrte Frau Ochs", ",")
    assert web.post(f"/api/letters/{id}/reply", json={"text": "more time"}).text == "Sehr geehrte Frau Ochs,"
    fake_claude.fails(429, "rate_limit_error")
    refused = web.post(f"/api/letters/{id}/reply", json={"text": "more time"})
    assert refused.status_code == 502
    assert "minute" in refused.json()["detail"]


def test_a_reply_that_breaks_off_does_not_look_finished(web, fake_claude, tax_letter):
    fake_claude.answers_with(reading())
    id = upload(web, tax_letter)["id"]
    fake_claude.writes("Sehr geehrte Frau", stop_reason="max_tokens")
    sent = []

    async def ask():
        async def receive():
            return {"type": "http.request", "body": b'{"text": "more time"}'}

        async def send(message):
            sent.append(message)

        path = f"/api/letters/{id}/reply"
        headers = [(b"host", b"127.0.0.1"), (b"content-type", b"application/json")]
        scope = {
            "type": "http",
            "asgi": {"spec_version": "2.4"},
            "method": "POST",
            "path": path,
            "query_string": b"",
            "headers": headers,
        }
        await web.app(scope, receive, send)

    with pytest.raises(ClaudeError):
        asyncio.run(ask())
    assert sent[-1]["body"] == b"Sehr geehrte Frau"
    assert sent[-1]["more_body"]  # the browser is never told that this was the end


def test_a_letter_stored_by_an_older_version_still_opens(web, fake_claude, tax_letter, tmp_path):
    fake_claude.answers_with(reading(action(title="Go to the labour court")))
    upload(web, tax_letter)
    with sqlite3.connect(tmp_path / "letters.db") as db:
        db.execute("""UPDATE letters SET result = json_set(result, '$.reading.actions[0].kind', 'object')""")
    assert web.get("/api/letters").json()[0]["next_step"] == "Go to the labour court"


@pytest.mark.parametrize(
    "claim",
    [
        {"rule": "tax_objection"},  # facts that didn't exist yet are missing
        dict.fromkeys(Claim.model_fields) | {"rule": "tax_objection"},  # the calculator no longer accepts them
    ],
)
def test_a_letter_an_older_version_read_differently_can_be_read_again(web, fake_claude, tax_letter, tmp_path, claim):
    fake_claude.uses_deadline(rule="tax_objection", letter_date="2026-09-15")
    fake_claude.answers_with(reading(action(deadline="d1")))
    fake_claude.answers_with(reading())
    old, new = upload(web, tax_letter)["id"], upload(web, tax_letter)["id"]
    url = f"/api/letters/{old}"
    with closing(sqlite3.connect(tmp_path / "letters.db", isolation_level=None)) as db:
        db.execute(
            "UPDATE letters SET result = json_set(result, '$.claims.d1', json(?)) WHERE id = ?",
            (json.dumps(claim), old),
        )
        assert {row["id"]: row["status"] for row in web.get("/api/letters").json()} == {old: "failed", new: "read"}
        assert web.get("/api/calendar.ics").status_code == 200
        assert "read it again" in web.get(url).json()["error"]
        # While it is read again, and if that fails, the page says so
        db.execute("UPDATE letters SET status = 'reading' WHERE id = ?", (old,))
        assert web.get(url).json()["status"] == "reading"
        db.execute("UPDATE letters SET status = 'failed', error = 'No key' WHERE id = ?", (old,))
        assert web.get(url).json()["error"] == "No key"


def test_a_claim_without_its_facts_never_gets_stored(web, fake_claude, tax_letter):
    fake_claude.uses_deadline(rule="letter_period", counts_from="delivered")  # no period, no date
    fake_claude.answers_with(reading(action(deadline="d1")))
    id = upload(web, tax_letter)["id"]
    assert web.patch(f"/api/letters/{id}", json={"arrived_on": "2026-12-04"}).status_code == 200
    assert web.get("/api/letters").status_code == 200


def test_wrong_input_is_refused(web):
    tomorrow = str(date.today() + timedelta(1))
    assert web.post("/api/letters", files={"files": ("a.txt", b"hello")}).status_code == 422
    assert web.patch("/api/letters/1", json={"arrived_on": tomorrow}).status_code == 422
    assert web.patch("/api/letters/1", json={"done": [1]}).status_code == 404
    assert web.get("/api/letters").json() == []


def test_other_websites_are_kept_out(web):
    assert web.get("/api/letters", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert web.get("/api/letters", headers={"host": "evil.example"}).status_code == 400
    assert web.get("/api/letters", headers={"sec-fetch-site": "same-origin"}).status_code == 200


def test_a_reading_cut_off_by_a_restart_can_be_repeated(tmp_path, tax_letter):
    Store(tmp_path / "letters.db").add(tax_letter, "English")
    (letter,) = Store(tmp_path / "letters.db").all()  # the app starts again
    assert letter.status == "failed"
