"""What goes to Claude, what comes back, and what happens when it goes wrong."""

import asyncio
import json
from datetime import date

import pytest

from ordnung.claude import ClaudeError, client
from ordnung.law import RULES, compute
from ordnung.reader import read
from ordnung.reply import write_reply

READING = {
    "sender": "Finanzamt Beispieldiabasbach",
    "title": "Tax assessment for 2025",
    "letter_date": "2026-12-17",
    "summary": "You get 103 euros back.",
    "actions": [
        {
            "title": "Object if something is wrong",
            "detail": "Write to the tax office.",
            "optional": True,
            "deadline": "d1",
            "quote": "Dieser muss innerhalb eines Monats seit Bekanntgabe beim Finanzamt Beispieldiabasbach eingehen",
        }
    ],
    "payment": None,
    "warnings": [],
    "reply_ideas": ["Object to the decision"],
}


def tool_results(request):
    return [
        (block["tool_use_id"], block.get("is_error", False), block["content"])
        for block in request["messages"][-1]["content"]
        if block["type"] == "tool_result"
    ]


def test_the_date_comes_from_the_calculator(fake_claude, tax_letter):
    fake_claude.uses_deadline(rule="tax_objection", letter_date="2026-12-17", state="HE")
    fake_claude.answers_with(READING)
    result = asyncio.run(read(tax_letter, "Türkçe"))

    ((_, failed, content),) = tool_results(fake_claude.requests[1])
    assert not failed
    assert json.loads(content)["due"] == "2027-01-21"
    assert "Thursday 2027-01-21: 1 month later" in json.loads(content)["steps"]
    assert compute(result.claims["d1"]).due == date(2027, 1, 21)
    assert result.reading.actions[0].deadline == "d1"
    assert result.cost > 0


def test_every_letter_shares_a_cached_beginning(fake_claude, tax_letter, photo):
    for letter, language in ((tax_letter, "English"), (tax_letter, "Polski")):
        fake_claude.answers_with({**READING, "actions": []})
        asyncio.run(read(letter, language=language))
    first, second = fake_claude.requests
    assert (first["tools"], first["system"]) == (second["tools"], second["system"])
    assert first["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "Polski" in second["messages"][0]["content"][-1]["text"]  # what differs comes last
    tool = first["tools"][0]
    assert tool["strict"]
    assert all(f"- {rule}: " in tool["description"] for rule in RULES)


def test_claude_hears_what_is_wrong_with_its_facts(fake_claude, tax_letter):
    fake_claude.uses_deadline(rule="tax_objection")  # no date
    fake_claude.uses_deadline(rule="printed_date", letter_date="2026-12-17", event_date="2026-01-12")  # wrong year
    fake_claude.uses_deadline(
        rule="printed_date", letter_date="2026-12-17", event_date="2027-03-04"
    )  # not in the letter
    fake_claude.answers_with({**READING, "actions": []})
    asyncio.run(read(tax_letter))
    results = [tool_results(request)[0] for request in fake_claude.requests[1:]]
    assert [failed for _, failed, _ in results] == [True, True, False]
    assert "letter_date" in results[0][2]
    assert "before the letter was written" in results[1][2]
    assert "isn't printed" in json.loads(results[2][2])["check"]


def test_a_deadline_claude_made_up_is_dropped(fake_claude, tax_letter):
    fake_claude.answers_with(READING)  # refers to d1 without ever calling the calculator
    result = asyncio.run(read(tax_letter))
    assert result.reading.actions[0].deadline is None


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_an_unfinished_answer_is_not_used(fake_claude, tax_letter, stop_reason):
    fake_claude.says(stop_reason=stop_reason)
    fake_claude.says({"type": "text", "text": '{"sender": "Finanz'}, stop_reason=stop_reason)
    for _ in range(2):
        with pytest.raises(ClaudeError, match="couldn't finish"):
            asyncio.run(read(tax_letter))


@pytest.mark.parametrize(
    ("status", "kind", "message"),
    [
        (401, "authentication_error", "sign-in"),
        (429, "rate_limit_error", "minute"),
        (529, "overloaded_error", "few minutes"),
        (400, "invalid_request_error", "refused"),
        (404, "not_found_error", "refused"),
    ],
)
def test_errors_are_readable(fake_claude, tax_letter, status, kind, message):
    fake_claude.fails(status, kind)
    with pytest.raises(ClaudeError, match=message):
        asyncio.run(read(tax_letter))


def test_without_a_sign_in_the_message_says_so(monkeypatch, tmp_path, tax_letter):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    client.cache_clear()
    with pytest.raises(ClaudeError, match="Sign in"):
        asyncio.run(read(tax_letter))


def test_a_reply_arrives_as_it_is_written(fake_claude, tax_letter):
    fake_claude.answers_with({**READING, "actions": []})
    fake_claude.writes("Sehr geehrte ", "Damen und Herren")

    async def run():
        reading = (await read(tax_letter)).reading
        return [part async for part in write_reply(tax_letter, reading, "ask for more time", "English")]

    assert asyncio.run(run()) == ["Sehr geehrte ", "Damen und Herren"]
    assert "ask for more time" in fake_claude.requests[1]["messages"][0]["content"][-1]["text"]
