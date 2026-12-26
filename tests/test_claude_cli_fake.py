"""``ClaudeCLIBackend`` end to end against a fake ``claude`` executable (``tests/fake_claude.py``).

The fake is put on PATH and replays stream-json transcripts in the shape Claude Code 2.1 prints them
(``tests/claude_cli_outputs/*.jsonl``; a real capture can be dropped in as it is). The tests check
what the backend sends (flags on argv, the letter only on stdin), how it reads answers and errors
(classified from the ``result`` event, not the exit code), that unreadable or oversized lines don't
break it, and that a timeout or a cancelled call leaves no process behind (the CLI's process group,
MCP servers included, is killed).
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
import signal
import stat
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from helpers_tables import check_rows_async
from ordnung.llm import claude_cli
from ordnung.llm.base import (
    Attachment,
    ClaudeAuthError,
    ClaudeBadOutput,
    ClaudeExited,
    ClaudeNotInstalled,
    ClaudeOutdated,
    ClaudeRateLimited,
    ClaudeTimeout,
    LLMError,
    LLMRequest,
    StreamEvent,
)
from ordnung.llm.claude_cli import ClaudeCLIBackend

pytestmark = pytest.mark.skipif(os.name != "posix", reason="the fake CLI is started through /bin/sh")

FAKE = Path(__file__).resolve().parent / "fake_claude.py"
LETTER = (
    "Rechnung Nr. 4711 vom 18.09.2026\nSam Rivera, Beispielweg 5, 12345 Musterstadt\n"
    "Bitte überweisen Sie 94,99 EUR bis zum 02.10.2026 auf DE02 1203 0000 0000 2020 51."
)
SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}, "amount": {"type": "number"}, "due_date": {"type": "string"}},
    "required": ["title"],
}
ANSWER = {"title": "Invoice 4711", "amount": 94.99, "due_date": "2026-10-02"}


@dataclass
class FakeClaude:
    """The fake ``claude`` on PATH: :meth:`play` sets what its calls do, :attr:`calls` what it got."""

    path: Path
    scenario: Path
    log: Path

    def play(self, *calls: dict[str, Any]) -> None:
        self.scenario.write_text(json.dumps({"log": str(self.log), "calls": list(calls)}), encoding="utf-8")

    @property
    def calls(self) -> list[dict[str, Any]]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeClaude:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    claude = bin_dir / "claude"
    claude.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n', encoding="utf-8")
    claude.chmod(claude.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.delenv("ORDNUNG_CLAUDE_BIN", raising=False)
    scenario = tmp_path / "scenario.json"
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", str(scenario))
    return FakeClaude(path=claude, scenario=scenario, log=tmp_path / "calls.jsonl")


@pytest.fixture
def letter(tmp_path: Path) -> LLMRequest:
    """A letter to read: the text plus a page photo and the PDF, as extraction sends them."""
    photo = tmp_path / "page-1.jpg"
    photo.write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF fake page photo \xff\xd9")
    pdf = tmp_path / "letter.pdf"
    pdf.write_bytes(b"%PDF-1.7\n% fake letter\n%%EOF\n")
    return LLMRequest(
        purpose="extract",
        prompt=LETTER,
        system="You read letters and return the dates in them.",
        schema=SCHEMA,
        attachments=[
            Attachment(path=photo, media_type="image/jpeg"),
            Attachment(path=pdf, media_type="application/pdf"),
        ],
        timeout_s=20,
    )


def _alive(pid: int) -> bool:
    """Whether ``pid`` still runs (a zombie waiting to be reaped counts as gone)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    proc_stat = Path(f"/proc/{pid}/stat")
    try:
        state = proc_stat.read_text().rpartition(")")[2].split()[0]
    except (OSError, IndexError):
        return True
    return state != "Z"


async def _eventually(check: Callable[[], bool], within: float = 5.0) -> bool:
    """Poll ``check``; the event loop keeps running meanwhile, so the backend can clean up."""
    deadline = time.monotonic() + within
    while not check():
        if time.monotonic() > deadline:
            return False
        await asyncio.sleep(0.05)
    return True


async def _gone(*pids: int) -> bool:
    return await _eventually(lambda: not any(_alive(pid) for pid in pids))


# --------------------------------------------------------------------------------------------------
# what is sent
# --------------------------------------------------------------------------------------------------


async def test_the_letter_goes_on_stdin_never_on_argv(fake: FakeClaude, letter: LLMRequest) -> None:
    """The letter goes on stdin, never on argv, and the answer is read back whole: a call without tools has
    no tool calls."""
    fake.play({"transcript": "extract_structured.jsonl"})
    response = await ClaudeCLIBackend(max_retries=0).complete(letter)

    (call,) = fake.calls
    argv = call["argv"]
    for secret in ("4711", "Sam Rivera", "Beispielweg", "94,99", "DE02"):
        assert not any(secret in arg for arg in argv), secret
    assert "--dangerously-skip-permissions" not in argv
    assert argv[argv.index("--tools") + 1] == ""  # extraction may use no tool at all
    assert argv[argv.index("--setting-sources") + 1] == ""
    assert {"-p", "--strict-mcp-config", "--no-session-persistence"} <= set(argv)
    assert argv[argv.index("--input-format") + 1] == argv[argv.index("--output-format") + 1] == "stream-json"
    assert json.loads(argv[argv.index("--json-schema") + 1]) == SCHEMA
    assert "--include-partial-messages" not in argv
    # the system prompt is a file in the call's own folder, which is gone once the call is over
    assert letter.system not in argv and "--system-prompt" not in argv
    assert argv[argv.index("--system-prompt-file") + 1] == "system-prompt.md"
    assert call["system"] == letter.system
    assert Path(call["cwd"]).name.startswith("ordnung-llm-")
    assert not await asyncio.to_thread(os.path.exists, call["cwd"])

    (line,) = call["stdin"].splitlines()
    message = json.loads(line)
    assert message["type"] == "user" and message["message"]["role"] == "user"
    text, photo, pdf = message["message"]["content"]
    assert text == {"type": "text", "text": LETTER}
    assert photo["type"] == "image" and photo["source"]["media_type"] == "image/jpeg"
    assert base64.b64decode(photo["source"]["data"]) == letter.attachments[0].path.read_bytes()
    assert pdf["type"] == "document" and pdf["source"]["media_type"] == "application/pdf"
    assert base64.b64decode(pdf["source"]["data"]) == letter.attachments[1].path.read_bytes()

    assert response.data == ANSWER
    assert response.text == "Done."
    assert response.model == "claude-family-x-1"  # the model that answered, from modelUsage
    assert response.backend == "claude"
    assert response.tool_calls == []  # a call without tools
    usage = response.usage
    assert (usage.input_tokens, usage.output_tokens, usage.cache_read_tokens) == (6, 70, 2311)
    assert (usage.cost_usd, usage.duration_ms, usage.turns) == (0.01234, 5123, 2)


async def test_a_long_system_prompt_arrives_whole(fake: FakeClaude, letter: LLMRequest) -> None:
    """A system prompt far longer than any command line Windows starts, with quotes, percent signs and newlines,
    reaches Claude Code byte for byte, and the command line stays short."""
    system = "\n".join(f'Regel {n}: „Frist“ = 100 % & "mehr" | <Ende>' for n in range(2000))
    fake.play({"transcript": "extract_structured.jsonl"})
    response = await ClaudeCLIBackend(max_retries=0).complete(letter.model_copy(update={"system": system}))
    (call,) = fake.calls
    assert len(system) > 80_000 and call["system"] == system
    assert sum(len(arg) for arg in call["argv"]) < 1_000 and response.data == ANSWER


async def test_a_command_line_windows_would_refuse_starts_nothing(
    fake: FakeClaude, letter: LLMRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A command line too long for Windows is refused before Claude Code is started, with what to do."""
    seen: list[list[str]] = []

    def too_long(args: list[str]) -> str:
        seen.append(list(args))
        return "Claude Code can't be started for this request: install claude.exe."

    monkeypatch.setattr(claude_cli, "command_line_problem", too_long)
    fake.play({"transcript": "extract_structured.jsonl"})
    with pytest.raises(LLMError, match=r"install claude\.exe"):
        await ClaudeCLIBackend(max_retries=0).complete(letter)
    assert fake.calls == [] and seen and seen[0][0] == str(fake.path)


async def test_an_explicit_binary_path_is_used(fake: FakeClaude, letter: LLMRequest) -> None:
    fake.play({"transcript": "extract_structured.jsonl"})
    backend = ClaudeCLIBackend(binary=str(fake.path), max_retries=0)
    assert backend.binary == str(fake.path)
    assert (await backend.complete(letter)).data == ANSWER


async def test_an_old_claude_is_asked_nothing_until_it_is_updated(
    fake: FakeClaude, monkeypatch: pytest.MonkeyPatch, letter: LLMRequest
) -> None:
    """Claude Code older than Ordnung needs would reject flags every call passes: the call is refused
    before anything is sent — like a missing Claude, so a letter waits — and names the update command.
    Updated while Ordnung runs, the same backend calls it."""
    fake.play({"transcript": "extract_structured.jsonl"})
    monkeypatch.setenv("FAKE_CLAUDE_VERSION", "2.0.9 (Claude Code)")
    backend = ClaudeCLIBackend(max_retries=0)
    with pytest.raises(ClaudeOutdated) as raised:
        await backend.complete(letter)
    assert isinstance(raised.value, ClaudeNotInstalled)
    message = str(raised.value)
    assert "2.0.9" in message and "2.1.0 or newer" in message and "“claude update”" in message
    assert fake.calls == []

    monkeypatch.setenv("FAKE_CLAUDE_VERSION", "2.1.0 (Claude Code)")
    assert (await backend.complete(letter)).data == ANSWER


async def test_a_version_claude_does_not_name_lets_the_call_go_ahead(
    fake: FakeClaude, monkeypatch: pytest.MonkeyPatch, letter: LLMRequest
) -> None:
    """``ordnung doctor`` only warns about a ``claude --version`` it can't read: a call isn't refused for it."""
    fake.play({"transcript": "extract_structured.jsonl"})
    monkeypatch.setenv("FAKE_CLAUDE_VERSION", "nightly (Claude Code)")
    assert (await ClaudeCLIBackend(max_retries=0).complete(letter)).data == ANSWER


async def test_claude_installed_after_the_backend_was_made_is_found(
    fake: FakeClaude, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, letter: LLMRequest
) -> None:
    """Not found when the backend was made: each call looks on PATH again, so installing Claude while
    Ordnung runs needs no restart (and no status check in between)."""
    path = os.environ["PATH"]
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    backend = ClaudeCLIBackend(max_retries=0)
    assert backend.binary is None
    with pytest.raises(ClaudeNotInstalled):
        await backend.complete(letter)
    monkeypatch.setenv("PATH", path)  # installed meanwhile
    fake.play({"transcript": "extract_structured.jsonl"})
    assert (await backend.complete(letter)).data == ANSWER
    assert backend.binary == str(fake.path)


@pytest.mark.parametrize("broken", ["not_executable", "moved"])
async def test_a_claude_that_cant_be_started_is_not_installed(
    fake: FakeClaude, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, letter: LLMRequest, broken: str
) -> None:
    """An operating-system error starting ``claude`` (not executable, moved or uninstalled since it
    was found) is :class:`ClaudeNotInstalled` with a readable message — for a reading, Ask's stream and the
    probe behind "Run check" and ``doctor --probe`` — never a crash."""
    found = str(fake.path)
    backend, asking = ClaudeCLIBackend(max_retries=0), ClaudeCLIBackend(max_retries=0)
    assert backend.binary == asking.binary == found
    if broken == "not_executable":
        fake.path.chmod(0o644)
    else:
        fake.path.rename(tmp_path / "claude-elsewhere")
    with pytest.raises(ClaudeNotInstalled, match="could not be started"):
        await backend.complete(letter)
    assert backend.binary is None  # looked for again next time
    request = LLMRequest(purpose="ask", prompt="Anything due?", system="Answer.", timeout_s=20)
    events = [event async for event in asking.stream(request)]
    assert [event.type for event in events] == ["error"] and "could not be started" in (events[0].error or "")
    ok, message, *_ = await claude_cli.probe(binary=found)  # Settings' "Run check" with that path
    expected = "could not be started" if broken == "not_executable" else "was not found"
    assert not ok and expected in message
    assert fake.calls == []


# --------------------------------------------------------------------------------------------------
# answers
# --------------------------------------------------------------------------------------------------


async def test_ask_streams_text_tool_calls_and_results(fake: FakeClaude) -> None:
    fake.play({"transcript": "ask_stream.jsonl"})
    request = LLMRequest(
        purpose="ask",
        prompt="When is the parking fine due?",
        system="Answer from the records.",
        tools=["mcp__ordnung__search"],
        allowed_tools=["mcp__ordnung__search"],
        mcp_config={"mcpServers": {"ordnung": {"command": "ordnung", "args": ["mcp"]}}},
        timeout_s=20,
    )
    events = [event async for event in ClaudeCLIBackend(max_retries=0).stream(request)]

    argv = fake.calls[0]["argv"]
    assert "--include-partial-messages" in argv
    assert argv[argv.index("--tools") + 1] == "mcp__ordnung__search"
    assert argv[argv.index("--allowedTools") + 1] == "mcp__ordnung__search"
    assert json.loads(argv[argv.index("--mcp-config") + 1]) == request.mcp_config
    assert [event.type for event in events] == ["tool_use", "tool_result", "text", "text", "done"]
    assert (events[0].name, events[0].input) == ("mcp__ordnung__search", {"query": "parking"})
    assert events[1].text == "itm_parking · Pay parking fine · 25.00 EUR · due 2026-09-29"
    assert "".join(event.text or "" for event in events if event.type == "text") == (
        "The parking fine is due on 29 September."
    )
    done = events[-1].response
    assert done is not None and done.text == "The parking fine is due on 29 September." and done.data is None


async def test_json_in_the_text_is_used_when_structured_output_is_missing(
    fake: FakeClaude, letter: LLMRequest
) -> None:
    result = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": f"Here it is:\n```json\n{json.dumps(ANSWER)}\n```",
    }
    fake.play({"lines": [json.dumps(result)]})
    assert (await ClaudeCLIBackend(max_retries=0).complete(letter)).data == ANSWER


async def test_an_answer_without_structured_output_is_retried_once(
    fake: FakeClaude, letter: LLMRequest
) -> None:
    result = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": "I can't read this letter.",
    }
    fake.play({"lines": [json.dumps(result)]})
    with pytest.raises(ClaudeBadOutput):
        await ClaudeCLIBackend(max_retries=0).complete(letter)
    assert len(fake.calls) == 2


#: What Claude Code 2.1.355 ends with when its own tries at the form ran out (exit code 1; no ``result`` text).
FORM_GIVEN_UP = {
    "type": "result",
    "subtype": "error_max_structured_output_retries",
    "is_error": True,
    "num_turns": 6,
    "duration_ms": 9000,
    "total_cost_usd": 0.05,
    "usage": {"input_tokens": 10, "output_tokens": 565},
    "terminal_reason": "structured_output_retry_exhausted",
    "errors": [
        "Failed to provide valid structured output after 5 attempts — last StructuredOutput error: Output does "
        "not match required schema: /amount: must be number"
    ],
}


async def test_a_form_the_cli_gave_up_on_is_asked_for_once_more(fake: FakeClaude, letter: LLMRequest) -> None:
    """Claude Code's own tries at the form can run out: no answer in the form asked for, like an answer without one,
    so it is asked for once more, and the answer counts what both calls used."""
    given_up = {"lines": [json.dumps(FORM_GIVEN_UP)], "exit": 1}
    fake.play(given_up, {"transcript": "extract_structured.jsonl"})
    response = await ClaudeCLIBackend(max_retries=0).complete(letter)
    assert response.data == ANSWER and len(fake.calls) == 2
    assert response.usage.cost_usd == pytest.approx(0.05 + 0.01234)
    assert (response.usage.duration_ms, response.usage.turns) == (9000 + 5123, 6 + 2)
    assert (response.usage.input_tokens, response.usage.output_tokens) == (10 + 6, 565 + 70)


async def test_a_form_given_up_on_twice_fails_in_words_for_people(
    fake: FakeClaude, letter: LLMRequest
) -> None:
    fake.play({"lines": [json.dumps(FORM_GIVEN_UP)], "exit": 1})
    with pytest.raises(ClaudeBadOutput) as caught:
        await ClaudeCLIBackend(max_retries=2).complete(letter)
    assert len(fake.calls) == 2  # once more, whatever the retries of a failing API
    # never the CLI's code for it, nor its schema error, which may quote the letter
    assert str(caught.value) == "Claude's answer wasn't in the form Ordnung asked for. Please try again."
    assert caught.value.usage.cost_usd == pytest.approx(0.10) and caught.value.usage.turns == 12


# --------------------------------------------------------------------------------------------------
# errors (classified from the result event, not the exit code)
# --------------------------------------------------------------------------------------------------


async def test_a_usage_limit_pauses_until_the_reset(fake: FakeClaude, letter: LLMRequest) -> None:
    fake.play({"transcript": "usage_limit.jsonl", "exit": 1})
    with pytest.raises(ClaudeRateLimited) as caught:
        await ClaudeCLIBackend(max_retries=2).complete(letter)
    assert caught.value.reset_at == "5pm (Europe/Berlin)"
    assert len(fake.calls) == 1  # never hammered with retries


async def test_an_overloaded_api_pauses_like_a_rate_limit(fake: FakeClaude, letter: LLMRequest) -> None:
    fake.play({"transcript": "overloaded.jsonl", "exit": 1})
    with pytest.raises(ClaudeRateLimited) as caught:
        await ClaudeCLIBackend(max_retries=2).complete(letter)
    assert caught.value.reset_at is None  # the worker then waits its default pause
    assert len(fake.calls) == 1


async def test_a_login_problem_is_an_auth_error(fake: FakeClaude, letter: LLMRequest) -> None:
    fake.play({"transcript": "auth_error.jsonl", "exit": 1})
    with pytest.raises(ClaudeAuthError, match="not signed in"):
        await ClaudeCLIBackend(max_retries=2).complete(letter)
    assert len(fake.calls) == 1


async def test_a_server_error_is_retried(
    fake: FakeClaude, letter: LLMRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    sleep = asyncio.sleep
    waits: list[float] = []

    async def no_wait(seconds: float) -> None:
        waits.append(seconds)
        await sleep(0)

    monkeypatch.setattr(claude_cli.asyncio, "sleep", no_wait)
    fake.play({"transcript": "api_error_500.jsonl", "exit": 1}, {"transcript": "extract_structured.jsonl"})
    response = await ClaudeCLIBackend(max_retries=2).complete(letter)
    assert response.data == ANSWER
    assert len(fake.calls) == 2 and waits == [2.0]


STOPPED_RUNS = [
    ("error_max_turns", "too many steps"),
    ("error_max_budget_usd", "cost cap"),
    ("error_during_execution", ""),
]


async def test_a_stopped_run_is_an_error(fake: FakeClaude, letter: LLMRequest) -> None:
    async def check(subtype: str, message: str) -> None:
        fake.log.unlink(missing_ok=True)  # each row sees only its own call
        result = {"type": "result", "subtype": subtype, "is_error": True, "num_turns": 9}
        fake.play({"lines": [json.dumps(result)], "exit": 1})
        with pytest.raises(LLMError, match=message or subtype) as caught:
            await ClaudeCLIBackend(max_retries=2).complete(letter.model_copy(update={"max_budget_usd": 0.5}))
        assert type(caught.value) is LLMError  # not retried, not a pause
        argv = fake.calls[0]["argv"]
        assert argv[argv.index("--max-budget-usd") + 1] == "0.50"
        assert len(fake.calls) == 1

    await check_rows_async(STOPPED_RUNS, check)


async def test_a_crash_without_a_result_reports_stderr(fake: FakeClaude, letter: LLMRequest) -> None:
    fake.play({"stderr": "error: unknown option '--no-session-persistence'\n", "exit": 1})
    with pytest.raises(LLMError, match="unknown option"):
        await ClaudeCLIBackend(max_retries=0).complete(letter)


#: A broken install: the ``claude`` script can't start its runtime, says so and exits, the request unread.
EXITS_AT_ONCE = {"exit_before_reading": True, "stderr": "env: node: No such file or directory\n", "exit": 127}


async def test_a_cli_that_exits_before_reading_reports_stderr(fake: FakeClaude, letter: LLMRequest) -> None:
    """The request is more than a pipe holds, so writing it meets the closed pipe: the reading fails with the
    CLI's own words, as any exit without an answer does, never with "Broken pipe"."""
    big = letter.attachments[0].path.parent / "big-scan.png"
    big.write_bytes(os.urandom(2 * 1024 * 1024))
    request = letter.model_copy(update={"attachments": [Attachment(path=big, media_type="image/png")]})
    fake.play(EXITS_AT_ONCE)
    with pytest.raises(LLMError, match="env: node: No such file or directory") as caught:
        await ClaudeCLIBackend(max_retries=2).complete(request)
    assert type(caught.value) is ClaudeExited  # not retried, not a pause
    assert len(fake.calls) == 1


async def test_a_cli_gone_before_the_request_is_written_reports_stderr(
    fake: FakeClaude, letter: LLMRequest, claude_exits_first: None
) -> None:
    """A small request to a ``claude`` that has already exited: "Connection lost" while writing it, then the
    same error as above."""
    fake.play(EXITS_AT_ONCE)
    with pytest.raises(LLMError, match="env: node: No such file or directory") as caught:
        await ClaudeCLIBackend(max_retries=0).complete(letter)
    assert type(caught.value) is ClaudeExited
    request = LLMRequest(purpose="ask", prompt="Anything due?", system="Answer.", timeout_s=20)
    events = [event async for event in ClaudeCLIBackend(max_retries=0).stream(request)]
    assert [event.type for event in events] == ["error"]
    assert "env: node: No such file or directory" in (events[0].error or "")
    assert len(fake.calls) == 2


async def _probes_of_a_cli_that_exits_before_reading(
    fake: FakeClaude, monkeypatch: pytest.MonkeyPatch, runs: int
) -> None:
    async def recent(binary: str | None = None, timeout_s: float = 15) -> str:
        return "2.1.5 (Claude Code)"

    # every probe makes a new backend, which would first start ``claude --version``: the race under test is
    # the ``-p`` call's, so the version is taken as read (the version gate has its own tests above)
    monkeypatch.setattr(claude_cli, "version", recent)
    fake.play(EXITS_AT_ONCE)
    found = [await claude_cli.probe() for _ in range(runs)]
    assert found == [(False, "env: node: No such file or directory", "haiku", True)] * runs
    assert len(fake.calls) == runs


async def test_the_doctor_probe_of_a_cli_that_exits_before_reading(
    fake: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Settings' *Run check* and ``ordnung doctor --probe`` get a failed probe with the CLI's words, 20 times
    out of 20, however the race between the CLI's exit and the request goes."""
    monkeypatch.delenv("ORDNUNG_CLAUDE_MODEL", raising=False)
    await _probes_of_a_cli_that_exits_before_reading(fake, monkeypatch, 20)


async def test_the_doctor_probe_of_a_cli_gone_before_the_request(
    fake: FakeClaude, monkeypatch: pytest.MonkeyPatch, claude_exits_first: None
) -> None:
    """The same when the CLI has always exited before the request is written (it raised "Connection lost")."""
    monkeypatch.delenv("ORDNUNG_CLAUDE_MODEL", raising=False)
    await _probes_of_a_cli_that_exits_before_reading(fake, monkeypatch, 5)


async def test_a_stream_reports_errors_as_an_event(fake: FakeClaude) -> None:
    fake.play({"transcript": "auth_error.jsonl", "exit": 1})
    request = LLMRequest(purpose="ask", prompt="Anything due?", system="Answer.", timeout_s=20)
    events = [event async for event in ClaudeCLIBackend(max_retries=0).stream(request)]
    assert [event.type for event in events] == ["error"]
    assert "not signed in" in (events[0].error or "")


async def test_the_doctor_probe(fake: FakeClaude, monkeypatch: pytest.MonkeyPatch) -> None:
    """The probe runs on the model it is given — the one every call runs on, so a name Claude Code
    refuses fails at "Run check" and not on the next letter — else ``haiku``, and says which."""
    monkeypatch.delenv("ORDNUNG_CLAUDE_MODEL", raising=False)
    result = {"type": "result", "subtype": "success", "is_error": False, "result": "OK"}
    fake.play({"lines": [json.dumps(result)]})
    assert await claude_cli.probe() == (True, "OK", "haiku", False)
    argv = fake.calls[0]["argv"]
    assert argv[argv.index("--model") + 1] == "haiku" and "--json-schema" not in argv
    fake.play({"lines": [json.dumps(result)]})
    assert await claude_cli.probe(model="claude-opus-5-5") == (True, "OK", "claude-opus-5-5", False)
    argv = fake.calls[1]["argv"]
    assert argv[argv.index("--model") + 1] == "claude-opus-5-5"
    fake.play({"transcript": "auth_error.jsonl", "exit": 1})
    ok, message, model, exited = await claude_cli.probe(model="claude-opus-5-5")
    assert not ok and "not signed in" in message and model == "claude-opus-5-5" and not exited


# --------------------------------------------------------------------------------------------------
# lines the backend can't use
# --------------------------------------------------------------------------------------------------


async def test_unreadable_lines_are_skipped(fake: FakeClaude, letter: LLMRequest) -> None:
    junk = ["Warning: something on stdout", "{not json", "[1, 2, 3]", "42", "null", ""]
    fake.play({"lines": junk, "transcript": "extract_structured.jsonl"})
    assert (await ClaudeCLIBackend(max_retries=0).complete(letter)).data == ANSWER


async def test_an_oversized_line_is_skipped(
    fake: FakeClaude, letter: LLMRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(claude_cli, "_STREAM_LIMIT", 64 * 1024)  # the real limit is 32 MiB
    fake.play({"big_line": 300 * 1024, "transcript": "extract_structured.jsonl"})
    assert (await ClaudeCLIBackend(max_retries=0).complete(letter)).data == ANSWER


# --------------------------------------------------------------------------------------------------
# no process is left behind
# --------------------------------------------------------------------------------------------------


async def test_the_mcp_server_does_not_outlive_an_answer(fake: FakeClaude, letter: LLMRequest) -> None:
    fake.play({"child": True, "transcript": "extract_structured.jsonl"})
    assert (await ClaudeCLIBackend(max_retries=0).complete(letter)).data == ANSWER
    (call,) = fake.calls
    assert await _gone(call["pid"], call["child_pid"])


async def test_a_timeout_kills_the_whole_process_group(fake: FakeClaude, letter: LLMRequest) -> None:
    fake.play({"child": True, "lines": ['{"type": "system", "subtype": "init"}'], "hang": True})
    started = time.monotonic()
    with pytest.raises(ClaudeTimeout, match="did not answer within 1 s"):
        await ClaudeCLIBackend(max_retries=0).complete(letter.model_copy(update={"timeout_s": 1.0}))
    assert time.monotonic() - started < 10
    (call,) = fake.calls
    assert await _gone(call["pid"], call["child_pid"])


async def test_a_cli_that_never_reads_the_request_times_out(fake: FakeClaude, letter: LLMRequest) -> None:
    big = letter.attachments[0].path.parent / "big-scan.png"
    big.write_bytes(os.urandom(2 * 1024 * 1024))  # far more than a pipe holds
    request = letter.model_copy(
        update={"timeout_s": 1.0, "attachments": [Attachment(path=big, media_type="image/png")]}
    )
    fake.play({"read_stdin": False, "child": True})
    with pytest.raises(ClaudeTimeout, match="did not read the request"):
        await ClaudeCLIBackend(max_retries=0).complete(request)
    (call,) = fake.calls
    assert await _gone(call["pid"], call["child_pid"])


def _status_calls(log: Path) -> list[dict[str, Any]]:
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


async def test_a_status_check_that_hangs_is_stopped(
    fake: FakeClaude, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``claude --version`` and ``claude auth status`` (zero tokens, asked by the app every 10 minutes and by the
    doctor) that don't answer in time are killed and waited for, not left running."""
    log = tmp_path / "status.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_STATUS_LOG", str(log))
    monkeypatch.setenv("FAKE_CLAUDE_STATUS_HANG", "1")
    try:
        started = time.monotonic()
        assert await claude_cli.run_cli_json([str(fake.path), "auth", "status"], timeout_s=1) is None
        assert [call["pid"] for call in _status_calls(log) if _alive(call["pid"])] == []
        assert await claude_cli.version(str(fake.path), timeout_s=1) is None
        assert time.monotonic() - started < 10
        calls = _status_calls(log)
        assert [call["argv"] for call in calls] == [["auth", "status"], ["--version"]]
        assert [call["pid"] for call in calls if _alive(call["pid"])] == []
    finally:  # never leave one behind, even when the test fails
        for call in _status_calls(log):
            with contextlib.suppress(ProcessLookupError):
                os.kill(call["pid"], signal.SIGKILL)


async def test_status_checks_read_nothing_from_the_servers_terminal(
    fake: FakeClaude, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Their input is the null device, never the input Ordnung itself was started with (a terminal)."""
    log = tmp_path / "status.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_STATUS_LOG", str(log))
    saved = os.dup(0)
    reader, writer = os.pipe()  # stands in for the terminal: open, and nothing typed
    os.dup2(reader, 0)
    try:
        assert await claude_cli.version(str(fake.path)) == "2.1.5 (Claude Code)"
        assert await claude_cli.auth_status(str(fake.path)) == {"loggedIn": True, "authMethod": "claude.ai"}
    finally:
        os.dup2(saved, 0)
        for fd in (saved, reader, writer):
            os.close(fd)
    assert [(call["argv"], call["stdin_null"]) for call in _status_calls(log)] == [
        (["--version"], True),
        (["auth", "status"], True),
    ]


async def test_cancelling_a_call_kills_the_whole_process_group(fake: FakeClaude, letter: LLMRequest) -> None:
    fake.play({"child": True, "lines": ['{"type": "system", "subtype": "init"}'], "hang": True})
    # only the cancel ends this call: a call timeout must not, however slow a busy machine starts the fake
    long = letter.model_copy(update={"timeout_s": 600})
    task = asyncio.create_task(ClaudeCLIBackend(max_retries=0).complete(long))
    assert await _eventually(lambda: bool(fake.calls), within=10), "the fake claude never started"
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    (call,) = fake.calls
    assert await _gone(call["pid"], call["child_pid"])


async def test_a_cancel_that_lands_as_a_line_arrives_is_not_lost() -> None:
    """On Python 3.11 ``asyncio.wait_for`` drops a cancel that lands just as the read it waits for
    completes (CPython gh-86296), and a stopped call would read on until claude exits by itself."""
    reader = asyncio.StreamReader()
    lines: list[bytes] = []

    async def read_lines() -> None:
        while raw := await claude_cli._within(600, reader.readline()):
            lines.append(raw)

    task = asyncio.create_task(read_lines())
    await asyncio.sleep(0.01)  # waiting for a line
    reader.feed_data(b'{"type": "system", "subtype": "init"}\n')
    await asyncio.sleep(0)  # the read completes ...
    task.cancel()  # ... and the cancel lands before the loop resumes
    reader.feed_eof()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_stopping_a_stream_early_kills_the_process_group(fake: FakeClaude) -> None:
    """Ask's reader goes away (the browser closed the page) after the first event."""
    fake.play({"child": True, "transcript": "ask_stream.jsonl", "hang": True})
    request = LLMRequest(
        purpose="ask", prompt="When is the parking fine due?", system="Answer.", timeout_s=600
    )
    stream = ClaudeCLIBackend(max_retries=0).stream(request)
    first: StreamEvent = await anext(stream)
    assert first.type == "tool_use"
    await stream.aclose()
    (call,) = fake.calls
    assert await _gone(call["pid"], call["child_pid"])


# --------------------------------------------------------------------------------------------------
# tool calls of a complete() call (the benchmark's agent with a calculator)
# --------------------------------------------------------------------------------------------------


async def test_complete_returns_the_tool_calls_paired_by_id(fake: FakeClaude) -> None:
    """Parallel calls answer out of order, and the CLI's own StructuredOutput call is not a tool call."""
    fake.play({"transcript": "tool_calls_parallel.jsonl"})
    request = LLMRequest(
        purpose="eval_baseline",
        prompt="When is the objection due?",
        system="Answer.",
        schema={"type": "object", "properties": {"due_date": {"type": "string"}}},
        allowed_tools=["mcp__ordnung_rules__*"],
        mcp_config={"mcpServers": {"ordnung_rules": {"command": "python", "args": ["-m", "ordnung", "mcp"]}}},
        timeout_s=20,
    )
    response = await ClaudeCLIBackend(max_retries=0).complete(request)
    assert response.data == {"due_date": "2026-10-21"}
    deadline, iban = response.tool_calls
    assert deadline.name == "mcp__ordnung_rules__compute_deadline"
    assert deadline.input["document_date"] == "2026-09-15"
    assert json.loads(deadline.result or "")["due_date"] == "2026-10-21"  # not the IBAN answer
    assert iban.name == "mcp__ordnung_rules__check_iban" and json.loads(iban.result or "")["valid"] is True


def test_translate_keeps_the_tool_use_ids() -> None:
    events = claude_cli.translate(
        {
            "type": "assistant",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "id": "toolu_1",
                        "name": "mcp__ordnung__search",
                        "input": {"query": "x"},
                    },
                    {"type": "tool_use", "id": "toolu_2", "name": "StructuredOutput", "input": {}},
                ]
            },
        }
    )
    assert [(e.type, e.name, e.tool_use_id) for e in events] == [
        ("tool_use", "mcp__ordnung__search", "toolu_1")
    ]
    (result,) = claude_cli.translate(
        {
            "type": "user",
            "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "ok"}]},
        }
    )
    assert (result.type, result.text, result.tool_use_id) == ("tool_result", "ok", "toolu_1")


def test_tool_trace_pairs_by_id_and_falls_back_to_order() -> None:
    trace = claude_cli.ToolTrace()
    for event in (
        StreamEvent(type="tool_use", name="a", input={"n": 1}, tool_use_id="1"),
        StreamEvent(type="tool_use", name="b", input={}, tool_use_id="2"),
        StreamEvent(type="tool_result", text="for b", tool_use_id="2"),
        StreamEvent(type="tool_result", text="for nobody", tool_use_id="unknown"),
        StreamEvent(type="tool_result", text="for a", tool_use_id="1"),
        StreamEvent(type="text", text="thinking"),
    ):
        trace.add(event)
    assert [(c.name, c.input, c.result) for c in trace.calls] == [
        ("a", {"n": 1}, "for a"),
        ("b", {}, "for b"),
    ]

    legacy = claude_cli.ToolTrace()  # events recorded before ids were kept
    for event in (
        StreamEvent(type="tool_use", name="a"),
        StreamEvent(type="tool_use", name="b"),
        StreamEvent(type="tool_result", text="first"),
        StreamEvent(type="tool_result", text="second"),
        StreamEvent(type="tool_result", text="extra"),
    ):
        legacy.add(event)
    assert [(c.name, c.result) for c in legacy.calls] == [("a", "first"), ("b", "second")]


def test_the_chosen_model_beats_the_request_and_yields_to_the_environment(
    fake: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The model the person chose (Settings → Claude) is read when the call is made, so a new choice
    counts from the next call; it beats the request's alias, and only ORDNUNG_CLAUDE_MODEL beats it.
    ORDNUNG_CLAUDE_MODEL names the id every call uses, whatever alias the request carries (an alias moves
    with releases)."""
    request = LLMRequest(purpose="brief", prompt="Today?", system="Answer.", model="haiku")
    monkeypatch.delenv("ORDNUNG_CLAUDE_MODEL", raising=False)
    chosen = {"model": "claude-opus-5-5"}
    backend = ClaudeCLIBackend(model_setting=lambda: chosen["model"])
    assert backend.model_for(request) == "claude-opus-5-5"
    argv = backend.build_args(request)
    assert argv[argv.index("--model") + 1] == "claude-opus-5-5"
    chosen["model"] = "sonnet"  # saved meanwhile: the next call uses it, nothing is rebuilt
    assert backend.build_args(request)[argv.index("--model") + 1] == "sonnet"
    monkeypatch.setenv("ORDNUNG_CLAUDE_MODEL", "claude-sonnet-5")
    assert backend.model_for(request) == "claude-sonnet-5"
    monkeypatch.delenv("ORDNUNG_CLAUDE_MODEL")
    # no setting at all (the doctor probe, the benchmarks): the request's own model
    assert ClaudeCLIBackend().model_for(request) == "haiku"

    default = LLMRequest(purpose="ask", prompt="Anything due?", system="Answer.")
    argv = ClaudeCLIBackend().build_args(default)
    assert argv[argv.index("--model") + 1] == "claude-sonnet-5"  # ordnung.llm.base.DEFAULT_MODEL
    monkeypatch.setenv("ORDNUNG_CLAUDE_MODEL", "claude-sonnet-5-5")
    argv = ClaudeCLIBackend().build_args(default)
    assert argv[argv.index("--model") + 1] == "claude-sonnet-5-5"


async def test_a_wrapper_that_clears_the_environment_still_gets_argv_stdin_and_is_killed(
    fake: FakeClaude, letter: LLMRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Recordings are made through a wrapper (``ORDNUNG_CLAUDE_BIN``) that starts ``claude`` with a cleared
    environment — ``exec env -i`` with only what sign-in needs — so no variable of the session that records
    (a thinking budget, an effort level) changes what is asked. The request still arrives whole (every flag
    on argv, the letter on stdin, exactly as without it), the answer is read, and a call that hangs leaves no
    process behind: ``exec`` keeps the process the backend started, so its process group is killed."""
    wrapper = tmp_path / "claude-isolated"
    wrapper.write_text(
        "#!/bin/sh\n"
        'exec env -i HOME="$HOME" PATH="$PATH" FAKE_CLAUDE_SCENARIO="$FAKE_CLAUDE_SCENARIO" '
        f'"{sys.executable}" "{FAKE}" "$@"\n',
        encoding="utf-8",
    )
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("MAX_THINKING_TOKENS", "1024")  # the recording session's own: never passed on
    hang = {"child": True, "lines": ['{"type": "system", "subtype": "init"}'], "hang": True}
    fake.play({"transcript": "extract_structured.jsonl"}, {"transcript": "extract_structured.jsonl"}, hang)
    direct = await ClaudeCLIBackend(max_retries=0).complete(letter)
    wrapped = await ClaudeCLIBackend(binary=str(wrapper), max_retries=0).complete(letter)
    first, second = fake.calls
    assert (second["argv"], second["stdin"]) == (first["argv"], first["stdin"])
    assert wrapped.data == direct.data == ANSWER and wrapped.usage == direct.usage
    with pytest.raises(ClaudeTimeout):
        await ClaudeCLIBackend(binary=str(wrapper), max_retries=0).complete(
            letter.model_copy(update={"timeout_s": 1.0})
        )
    hung = fake.calls[2]
    assert await _gone(hung["pid"], hung["child_pid"])


async def test_the_answer_names_the_model_the_call_ran_on(fake: FakeClaude) -> None:
    """When the CLI's result carries no ``modelUsage``, the answer (and so the usage log and the trace)
    names the model the call was made with — the chosen one, not the request's alias."""
    fake.play({"lines": [json.dumps({"type": "result", "subtype": "success", "result": "OK"})]})
    request = LLMRequest(purpose="brief", prompt="Today?", system="Answer.", model="haiku")
    backend = ClaudeCLIBackend(max_retries=0, model_setting=lambda: "claude-opus-5-5")
    response = await backend.complete(request)
    assert response.text == "OK" and response.model == "claude-opus-5-5"
