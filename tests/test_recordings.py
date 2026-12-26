"""Every committed recording is what a recording run should leave: answered by the model its folder names, with
real usage, and no tool call in it that failed. Recordings are replayed by key, and the key holds the model the
request asked for, never the one that answered (``ordnung.llm.runtime.request_key``): a run with
``ORDNUNG_CLAUDE_MODEL`` set, or one whose MCP server did not start, replays without a word. These checks read
the files themselves (about 1,400, in well under a second)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from ordnung.llm.base import DEFAULT_MODEL

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "evals" / "recorded"
DEMO = ROOT / "src" / "ordnung" / "demo" / "fixtures"
#: Files beside the recordings that are no recording: the prompts lock, the harness's request lock and the final
#: splits' day index; and the turns an Ask run kept unanswered (``--allow-errors``: ``unanswered-r<N>.json``).
LOCKS = ("prompts.lock.json", "requests.lock.json", "final-days.json")
KEPT_UNANSWERED = re.compile(r"unanswered-r\d+\.json")


def _recordings(benchmark: Path = BENCHMARK, demo: Path = DEMO) -> Iterator[tuple[Path, str, dict[str, Any]]]:
    """Each recording (not a recorded model failure, not a lock, the day index or the turns kept unanswered), the model
    its folder is for, and its content. A recording is ``<model>/<purpose>/<key>.json`` in its set's folder:
    ``evals/recorded/`` for the reading benchmark, ``evals/recorded/<set>/`` for any other set (0.4.0's Ask benchmark
    and stress test had theirs, retired with them), so its model is the folder two above it, whatever the set; the
    demo's are the app's pinned model's."""
    for root in (benchmark, demo):
        for path in sorted(root.rglob("*.json")):
            if (
                path.name in LOCKS
                or KEPT_UNANSWERED.fullmatch(path.name)
                or path.name.endswith(".failure.json")
            ):
                continue
            if root == demo:
                model = DEFAULT_MODEL
            else:
                parts = path.relative_to(root).parts
                assert len(parts) >= 3, (
                    f"{path}: a recording is <model>/<purpose>/<key>.json in its set's folder"
                )
                model = parts[-3]
            yield path, model, json.loads(path.read_text(encoding="utf-8"))


Recording = tuple[Path, str, dict[str, Any]]


@pytest.fixture(scope="module")
def committed() -> tuple[Recording, ...]:
    """The committed recordings, read once for the module (the tests only read them)."""
    return tuple(_recordings())


def test_every_committed_recording_was_answered_by_the_pinned_model_with_usage(
    committed: tuple[Recording, ...],
) -> None:
    found = list(committed)
    assert len(found) > 1000  # the benchmark's and the demo's
    wrong = [
        f"{path.relative_to(ROOT)}: {data['response'].get('model')!r}, not {model!r}"
        for path, model, data in found
        if data["response"].get("model") != model
    ]
    assert wrong == []
    unused = [
        str(path.relative_to(ROOT))
        for path, _, data in found
        if not (data["response"]["usage"]["output_tokens"] > 0 and data["response"]["usage"]["cost_usd"] > 0)
    ]
    assert unused == []


def test_every_set_s_recordings_are_read_as_their_model_s(tmp_path: Path) -> None:
    """Each set records into a folder of its own beside the reading benchmark's (``evals/recorded/<model>/…``), as
    0.4.0's Ask benchmark (``ask/<model>/…``, ``ask-heldout/<model>/…``) and stress test (``stress/<model>/…``) did.
    Every one of them is read as its model's recordings, so the check above holds them to the model that answered;
    the locks, the day index and the turns kept unanswered beside them are no recording."""
    cassette = {
        "request": {},
        "response": {"model": DEFAULT_MODEL, "usage": {"output_tokens": 1, "cost_usd": 0.01}},
    }
    expected = []
    for folder in ("", "ask", "ask-heldout", "stress"):
        root = tmp_path / folder / DEFAULT_MODEL
        path = root / "extract" / "0123456789abcdef01234567.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(cassette), encoding="utf-8")
        expected.append((path.relative_to(tmp_path).as_posix(), DEFAULT_MODEL))
        for name in (*LOCKS, "unanswered-r2.json", "0123456789abcdef01234567.failure.json"):
            (root / name).write_text("{}", encoding="utf-8")
    found = [
        (path.relative_to(tmp_path).as_posix(), model)
        for path, model, _ in _recordings(tmp_path, tmp_path / "demo")
    ]
    assert sorted(found) == sorted(expected)


#: A tool's own answer to a call the model got wrong ("Error executing tool explain_date: explain_date takes an
#: item id …"): the server answered, Ask's tools tell the model how to correct the call this way, and the replay
#: gives the same text again (``mcp_server.answer_again``). Any other result that starts with "Error" is a call
#: the server did not answer: the bare "Error executing tool <name>" when it was not ready or the tool crashed,
#: or the server's own error when it could not start.
_ANSWERED_BAD_CALL = re.compile(r"^Error executing tool \S+: \S")


def _broken_setup(result: str) -> bool:
    text = result.strip()
    return text.startswith("Error") and not _ANSWERED_BAD_CALL.match(text)


def test_no_recorded_turn_holds_a_tool_error(committed: tuple[Recording, ...]) -> None:
    """A recorded Ask turn with a tool call its server did not answer measured a broken setup, not Ask: it is
    recorded again, never committed. A call the model got wrong and the tool answered with how to correct it is
    Ask's own doing, and stays (0.4.0's Ask benchmark's E2 recording, retired with it: two takes of one attack were
    recorded before this distinction, and the first stood)."""
    turns = [(path, data["stream"]) for path, _, data in committed if data.get("stream")]
    assert len(turns) >= 30  # the demo's Ask answers (0.4.0's Ask benchmark's turns left with it)
    failed = [
        str(path.relative_to(ROOT))
        for path, stream in turns
        for event in stream
        if event.get("type") == "tool_result" and _broken_setup(str(event.get("text") or ""))
    ]
    assert failed == []
    # the forms a broken setup leaves (E2: the tool server ran two first calls at once and both crashed)
    assert _broken_setup("Error executing tool get_profile")
    assert _broken_setup("Error: MCP server ordnung failed to start")
    assert not _broken_setup(
        "Error executing tool explain_date: explain_date takes an item id (itm_…) or a contract id (ctr_…)"
    )
