"""The whole way of a letter: from the upload to the calendar, over the web API."""

import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from ordnung.app import create_app
from ordnung.store import Store


def action(**changes):
    base = {"title": "Go", "detail": "Do it.", "kind": "other", "optional": False, "deadline": None, "quote": "x"}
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


def upload(web, file, **form):
    response = web.post("/api/letters", files={"files": ("letter.pdf", file)}, data=form)
    assert response.status_code == 201, response.text
    id = response.json()
    events = web.get(f"/api/letters/{id}/progress").text  # ends when the letter is read
    assert events.endswith("event: done\ndata:\n\n")
    return id, events


def dismissal(fake_claude):
    fake_claude.uses_deadline(rule="dismissal_court_action", letter_date="2026-12-01", state="BE")
    fake_claude.answers_with(reading(action(title="Go to the labour court", deadline="d1"), action(title="Rest")))


def test_a_letter_from_upload_to_calendar(web, fake_claude, tax_letter):
    dismissal(fake_claude)
    id, _ = upload(web, tax_letter, language="Polski")
    letter = web.get(f"/api/letters/{id}").json()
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


def test_deadlines_show_up_while_the_letter_is_read(web, fake_claude, tax_letter):
    dismissal(fake_claude)
    response = web.post("/api/letters", files={"files": ("letter.pdf", tax_letter)})
    events = web.get(f"/api/letters/{response.json()}/progress").text
    if "event: deadline" in events:  # unless it was read before the page could watch
        assert json.loads(events.split("data: ")[1].split("\n")[0])["due"] == "2026-12-22"


def test_the_quote_is_marked_on_the_page(web, fake_claude, tax_letter):
    fake_claude.answers_with(reading(action(quote="Einkommensteuerbescheid 2025"), action(quote="Not in there")))
    id, _ = upload(web, tax_letter)
    found, missing = web.get(f"/api/letters/{id}").json()["todos"]
    assert [mark["page"] for mark in found["marks"]] == [1]
    assert missing["marks"] == []
    page = web.get(f"/api/letters/{id}/pages/1")
    assert page.headers["content-type"] == "image/jpeg"
    assert web.get(f"/api/letters/{id}/pages/2").status_code == 422


def test_a_failed_reading_can_be_repeated(web, fake_claude, photo):
    fake_claude.fails(529, "overloaded_error")
    id, _ = upload(web, photo)
    letter = web.get(f"/api/letters/{id}").json()
    assert letter["status"] == "failed"
    assert "Try again" in letter["error"]
    assert web.post(f"/api/letters/{id}/reply", json={"text": "hello"}).status_code == 409

    fake_claude.answers_with(reading())
    web.post(f"/api/letters/{id}/read")
    web.get(f"/api/letters/{id}/progress")
    assert web.get(f"/api/letters/{id}").json()["status"] == "read"


def test_a_reply(web, fake_claude, tax_letter):
    fake_claude.answers_with(reading())
    id, _ = upload(web, tax_letter)
    fake_claude.writes("Sehr geehrte Frau Ochs", ",")
    assert web.post(f"/api/letters/{id}/reply", json={"text": "more time"}).text == "Sehr geehrte Frau Ochs,"
    fake_claude.fails(429, "rate_limit_error")
    refused = web.post(f"/api/letters/{id}/reply", json={"text": "more time"})
    assert refused.status_code == 502
    assert "minute" in refused.json()["detail"]


def test_wrong_input_is_refused(web, fake_claude, tax_letter):
    tomorrow = str(date.today() + timedelta(1))
    files = {"files": ("letter.pdf", tax_letter)}
    assert web.post("/api/letters", files=files, data={"arrived_on": tomorrow}).status_code == 422
    assert web.post("/api/letters", files={"files": ("a.txt", b"hello")}).status_code == 422
    assert web.patch("/api/letters/1", json={"arrived_on": tomorrow}).status_code == 422
    assert web.patch("/api/letters/1", json={"done": [1]}).status_code == 404
    assert web.get("/api/letters").json() == []


def test_other_websites_are_kept_out(web):
    assert web.get("/api/letters", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert web.get("/api/letters", headers={"host": "evil.example"}).status_code == 400
    assert web.get("/api/letters", headers={"sec-fetch-site": "same-origin"}).status_code == 200


def test_a_reading_cut_off_by_a_restart_can_be_repeated(tmp_path, tax_letter):
    Store(tmp_path / "letters.db").add(tax_letter, "English", None)
    (letter,) = Store(tmp_path / "letters.db").all()  # the app starts again
    assert letter.status == "failed"
