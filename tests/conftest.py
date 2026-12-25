"""A stand-in for the Claude API: it gives scripted answers and keeps what it was asked. No key, no network."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest

from ordnung import claude, reader, reply

LETTERS = Path(__file__).parent.parent / "evals" / "letters"


class FakeClaude:
    def __init__(self) -> None:
        self.answers: list[httpx2.Response] = []
        self.requests: list[dict[str, Any]] = []

    def says(self, *content: dict[str, Any], stop_reason: str = "end_turn") -> None:
        """Plans an answer. Several plans are given in their order."""
        self.answers.append(httpx2.Response(200, json=_message(list(content), stop_reason)))

    def uses_deadline(self, **given: Any) -> None:
        facts = {
            "letter_date": None,
            "event_date": None,
            "period": None,
            "law": None,
            "counts_from": None,
            "state": None,
        }
        facts |= given
        call = {"type": "tool_use", "id": f"call{len(self.answers)}", "name": "deadline", "input": facts}
        self.says(call, stop_reason="tool_use")

    def answers_with(self, reading: dict[str, Any]) -> None:
        self.says({"type": "text", "text": json.dumps(reading)})

    def writes(self, *parts: str, stop_reason: str = "end_turn") -> None:
        """Plans a streamed text."""
        start = _message([], None)
        events: list[dict[str, Any]] = [
            {"type": "message_start", "message": start},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            *(
                {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": part}}
                for part in parts
            ),
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                "usage": {"output_tokens": 9},
            },
            {"type": "message_stop"},
        ]
        body = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events)
        self.answers.append(httpx2.Response(200, text=body, headers={"content-type": "text/event-stream"}))

    def fails(self, status: int, kind: str) -> None:
        self.answers.append(httpx2.Response(status, json={"type": "error", "error": {"type": kind, "message": kind}}))

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        return self.answers.pop(0)


def _message(content: list[dict[str, Any]], stop_reason: str | None) -> dict[str, Any]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": claude.MODEL,
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1000, "output_tokens": 100},
    }


@pytest.fixture
def fake_claude(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeClaude]:
    fake = FakeClaude()

    def client() -> anthropic.AsyncAnthropic:
        transport = httpx2.MockTransport(fake.handle)
        return anthropic.AsyncAnthropic(
            api_key="test", max_retries=0, http_client=httpx2.AsyncClient(transport=transport)
        )

    monkeypatch.setattr(reader, "client", client)
    monkeypatch.setattr(reply, "client", client)
    yield fake
    assert not fake.answers, "Claude was asked less often than planned"


@pytest.fixture
def tax_letter() -> bytes:
    return (LETTERS / "tax_assessment-R1.pdf").read_bytes()


@pytest.fixture
def photo() -> bytes:
    return (LETTERS / "mahnbescheid-3-photo.jpg").read_bytes()
