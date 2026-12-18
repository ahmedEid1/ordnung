"""The run index (``--repeat N``) and the split registry (``evals/harness.py``, ``evals/splits.py``).

A repeat is a fresh sample of the same request: run 1 keeps every replay key it ever had, runs 2 and 3 get keys of
their own (``cache_key|repeat=N``), and what the ``claude`` CLI is sent — its argv and its stdin — is byte for byte
the same in every run, because ``cache_key`` is never sent. A repeat can never be answered from run 1's
recordings, and its prediction cache, results file and ``meta`` say which run it is.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import AsyncIterator, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from evals import harness, report, splits
from evals import run as eval_run
from evals.gen.common import SPLIT_VARIANTS
from evals.records import load_manifest

from helpers_publication import FINAL_SPLITS, final_published
from helpers_tables import check_rows
from ordnung.llm.base import Attachment, LLMRequest, LLMResponse, StreamEvent
from ordnung.llm.claude_cli import ClaudeCLIBackend, build_user_message
from ordnung.llm.fake import FakeBackend
from ordnung.llm.runtime import request_key
from test_evals_run import Responder, make_config

ROOT = Path(__file__).resolve().parents[1]

FAKE_CLAUDE = ROOT / "tests" / "fake_claude.py"
#: A photo (transcribed by Ordnung, attached as an image for the baselines) and a text letter, both in dev.
REAL_IDS = ["dev-invoice_relative-A1-photo", "dev-tax_assessment-A1"]


def _request(**overrides: Any) -> LLMRequest:
    values: dict[str, Any] = {
        "purpose": "extract",
        "prompt": "p",
        "system": "s",
        "doc_ids": ["dev-tax_assessment-A1"],
        "cache_key": "doc|today",
        "prompt_version": "11.3",
    }
    values.update(overrides)
    return LLMRequest(**values)


# --------------------------------------------------------------------------------------------------
# The key of a repeat
# --------------------------------------------------------------------------------------------------


def test_a_repeat_suffixes_the_cache_key_or_the_prompt_s_hash() -> None:
    req = _request()
    assert harness.repeat_request(req, 1) is req  # run 1 keeps its request and its key
    assert request_key(harness.repeat_request(req, 1)) == request_key(req)
    assert harness.repeat_request(req, 2).cache_key == "doc|today|repeat=2"
    bare = _request(cache_key=None, prompt="the whole prompt")
    digest = hashlib.sha256(b"the whole prompt").hexdigest()
    assert harness.repeat_request(bare, 3).cache_key == f"{digest}|repeat=3"
    keys = {request_key(harness.repeat_request(req, n)) for n in (1, 2, 3)}
    assert len(keys) == 3
    with pytest.raises(ValueError):
        harness.repeat_request(req, 0)


class _Recorder:
    name = "recorder"

    def __init__(self) -> None:
        self.seen: list[LLMRequest] = []

    async def complete(self, req: LLMRequest) -> LLMResponse:
        self.seen.append(req)
        return LLMResponse(text="ok", backend=self.name)

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        self.seen.append(req)
        yield StreamEvent(type="done", response=LLMResponse(text="ok", backend=self.name))


async def test_the_repeat_wrapper_keys_complete_and_stream_alike() -> None:
    inner = _Recorder()
    backend = harness.RepeatKey(inner, 2)
    await backend.complete(_request())
    events = [event async for event in backend.stream(_request(purpose="ask"))]
    assert [event.type for event in events] == ["done"]
    assert [req.cache_key for req in inner.seen] == ["doc|today|repeat=2", "doc|today|repeat=2"]
    assert backend.name == "recorder"


class _WireCapture:
    """Wraps the replay stack: for each request, what the CLI would get in runs 1, 2 and 3 (built while the
    rendered page images still exist)."""

    name = "replay"

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.cli = ClaudeCLIBackend()
        self.rows: list[dict[str, Any]] = []

    async def complete(self, req: LLMRequest) -> LLMResponse:
        runs = [harness.repeat_request(req, n) for n in (1, 2, 3)]
        self.rows.append(
            {
                "keys": [request_key(r) for r in runs],
                "argv": [self.cli.build_args(r) for r in runs],
                "stdin": [build_user_message(r)[0] for r in runs],
                "unchanged": request_key(runs[0]) == request_key(req),
            }
        )
        response: LLMResponse = await self.inner.complete(req)
        return response

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:  # pragma: no cover
        raise AssertionError("the benchmark does not stream")
        yield


async def test_repeats_get_new_keys_and_send_the_cli_the_same_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ORDNUNG_CLAUDE_BIN", str(FAKE_CLAUDE))  # build_args names a binary; nothing runs
    config = eval_run.RunConfig(
        split="dev",
        ids=list(REAL_IDS),
        results_dir=tmp_path,
        write_docs=False,
        resamples=20,
        run_date="2026-10-29",
    )
    allowed = {entry.id for entry in load_manifest(config.manifest_path)}
    capture = _WireCapture(eval_run.make_backend(config, eval_run.DEFAULT_MODEL, allowed))
    outcome = await eval_run.run_benchmark(config, backend=capture)
    assert outcome.ok
    rows = capture.rows
    assert len(rows) >= 9  # 2 letters × 3 baselines, plus Ordnung's transcription and extractions
    assert all(row["unchanged"] for row in rows)
    for index in range(3):
        keys = [row["keys"][index] for row in rows]
        assert len(set(keys)) == len(keys)
    first, second, third = ({row["keys"][n] for row in rows} for n in range(3))
    assert not first & second and not first & third and not second & third
    assert all(row["argv"][0] == row["argv"][1] == row["argv"][2] for row in rows)
    assert all(row["stdin"][0] == row["stdin"][1] == row["stdin"][2] for row in rows)


def test_a_repeat_is_never_answered_from_run_one_s_recordings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--split", "dev", "--ids", *REAL_IDS, "--results-dir", str(tmp_path), "--date", "2026-10-29"]
    args += ["--resamples", "20", "--no-docs", "--quiet"]
    assert eval_run.run_cli([*args, "--repeat", "2"]) == 1
    err = capsys.readouterr().err
    assert "no recorded response" in err and "prediction(s) failed to run" in err
    assert not list(tmp_path.glob("*.json"))
    # run 1 is the published run: it replays as before
    assert eval_run.run_cli(args) == 0
    assert [path.name for path in tmp_path.glob("*.json")] == ["2026-10-29-claude-sonnet-5-dev-partial.json"]


async def test_a_repeat_has_its_own_cache_results_file_recordings_and_meta(tmp_path: Path) -> None:
    fake = FakeBackend(Responder())
    config = make_config(tmp_path, live=True, write_docs=False, repeat=2, live_backend=fake)
    outcome = await eval_run.run_benchmark(config)
    assert outcome.ok
    run = outcome.runs[0]
    assert run.results_path is not None
    assert run.results_path.name == "2026-09-25-claude-sonnet-5-dev-r2-partial.json"
    assert run.results is not None and run.results["meta"]["repeat"] == 2
    cached = sorted((tmp_path / "results" / "cache").rglob("*.json"))
    assert cached and all("r2" in path.relative_to(tmp_path / "results" / "cache").parts for path in cached)
    # every call was run 2's (its key; the CLI never sends a cache key: see the wire test above)
    assert all((req.cache_key or "").endswith("|repeat=2") for req in fake.calls)
    root = tmp_path / "recorded" / eval_run.DEFAULT_MODEL
    cassettes = [p for p in root.rglob("*.json") if p.parent != root]  # not the prompts and request locks
    assert len(cassettes) == len(fake.calls)
    stored = [json.loads(p.read_text(encoding="utf-8"))["request"]["cache_key"] for p in cassettes]
    assert all(key.endswith("|repeat=2") for key in stored)
    # the request lock names each repeat's entry and the run-1 entry it repeats
    lock = json.loads((root / harness.LOCK_FILE).read_text(encoding="utf-8"))
    assert len(lock) == len(cassettes)
    for key, entry in lock.items():
        assert entry["repeat"] == 2
        assert entry["of"] != key and entry["of"].split("/")[0] == key.split("/")[0]
    # run 1 of the same letters is still to record: nothing of run 2 answers it
    again = await eval_run.run_benchmark(
        make_config(tmp_path, live=True, write_docs=False, live_backend=fake)
    )
    assert again.ok
    assert len(fake.calls) == 2 * len(cassettes)


def test_the_cli_checks_the_repeat_and_the_recording_options() -> None:
    for bad in (
        ["--repeat", "0"],
        ["--max-cost-usd", "5"],  # a replay spends nothing
        ["--wait-on-limit", "2"],
        ["--live", "--max-cost-usd", "-1"],
    ):
        with pytest.raises(SystemExit):
            eval_run.run_cli(bad)


# --------------------------------------------------------------------------------------------------
# The live smoke, dry-run against a fake claude that answers (no model)
# --------------------------------------------------------------------------------------------------


def _answering_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the CLI at ``tests/fake_claude.py`` answering every call with a valid baseline record; its log."""
    record = {
        "kind": "tax_letter",
        "sender_name": "x",
        "document_date": None,
        "items": [],
        "remedy_type": "none",
    }
    result = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": "",
        "structured_output": record,
        "total_cost_usd": 0.001,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "duration_ms": 5,
        "modelUsage": {eval_run.DEFAULT_MODEL: {}},
    }
    log = tmp_path / "calls.jsonl"
    scenario = tmp_path / "answer.json"
    scenario.write_text(
        json.dumps({"log": str(log), "calls": [{"lines": [json.dumps(result)]}]}), encoding="utf-8"
    )
    monkeypatch.setenv("ORDNUNG_CLAUDE_BIN", str(FAKE_CLAUDE))
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", str(scenario))
    return log


#: The smoke's UTC clock in these tests, pinned: a live run takes the UTC day it starts on as its recording day and
#: starts no call on a later one (``harness.RecordingDayOver``), so on the wall clock a smoke whose recording ran
#: across midnight UTC was cut (``recording_exit`` or ``ask_exit`` 1) and these tests failed, at that hour only. A
#: second before midnight: pinned, the day cannot end mid-run, however near midnight the run is.
SMOKE_NOW = datetime(2026, 11, 10, 23, 59, 59, tzinfo=UTC)

#: Run as ``python -c`` in place of ``python -m MODULE ARGS``: the module runs as ``-m`` runs it, on the UTC clock
#: given as the first argument.
_ON_A_PINNED_CLOCK = """
import runpy, sys
from datetime import datetime
from evals import harness
moment = datetime.fromisoformat(sys.argv[1])
harness._now = lambda: moment
sys.argv = sys.argv[2:]
runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
"""


def _pin_the_smoke_clock(monkeypatch: pytest.MonkeyPatch, moment: datetime = SMOKE_NOW) -> None:
    """Pin the UTC clock of :func:`harness.run_smoke` and of every recording it starts (each a ``python -m`` child,
    :func:`harness._python_args`) at ``moment``."""
    monkeypatch.setattr(harness, "_now", lambda: moment)
    monkeypatch.setattr(
        harness,
        "_python_args",
        lambda module, *args: [sys.executable, "-c", _ON_A_PINNED_CLOCK, moment.isoformat(), module, *args],
    )


def _recorded_on(root: Path) -> set[str]:
    """The days the cassettes under ``root`` say they were recorded on (their request's ``recorded_on``)."""
    return {
        json.loads(path.read_text(encoding="utf-8"))["request"].get("recorded_on", "none")
        for path in root.rglob("*.json")
        if path.parent != root
    }


@pytest.mark.slow  # replays or records a whole run: once, in backend-slow, without coverage
def test_the_live_smoke_checks_a_repeat_against_run_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = _answering_claude(tmp_path, monkeypatch)
    _pin_the_smoke_clock(monkeypatch)
    scratch = tmp_path / "smoke"
    report = harness.run_smoke(
        scratch, ids=REAL_IDS, conditions=["llm_only"], cap=0.5, recorder_lock=tmp_path / "recording.lock"
    )
    assert report["recorder_lock_refuses_a_second_recording"] and report["zero_budget_stops_before_any_call"]
    assert report["recording_exit"] == 0 and report["ok"], report
    checks = report["benchmark"]
    assert checks["calls"] == checks["cassettes"] == checks["locked"] == checks["repeated"] == 2
    assert checks["keys_differ_from_run_1"] and checks["requests_identical_to_run_1"]
    assert checks["one_ledger_line_per_call"] and checks["within_budget"] and checks["spent_usd"] == 0.002
    assert checks["answers_compared"] == checks["answers_that_differ_from_run_1"] == 2  # a fake is not run 1
    assert report["ask"] == "not asked"
    # recorded on the pinned day (the children ran on the test's clock, not the wall clock)
    assert _recorded_on(scratch / "recorded" / eval_run.DEFAULT_MODEL) == {SMOKE_NOW.date().isoformat()}
    assert len(log.read_text(encoding="utf-8").splitlines()) == 2  # the refusals asked nothing
    assert json.loads((scratch / "smoke.json").read_text(encoding="utf-8")) == report
    with pytest.raises(harness.HarnessError):  # always into a fresh folder
        harness.run_smoke(scratch, ids=REAL_IDS, recorder_lock=tmp_path / "recording.lock")


#: Three Ask questions of the development set, recorded at run 1.
ASK_IDS = ["deadline-steuerbescheid_2025-0", "cross-pay-this-week", "none-car-insurance"]


@pytest.mark.slow  # replays or records a whole run: once, in backend-slow, without coverage
def test_the_live_smoke_asks_its_ask_turns_and_judges_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With Ask turns, the smoke records them at run 2 into its scratch folder (``--recorded-dir``) and is ok only
    when Ask ran: every turn asked once, under keys of its own, with run 1's request, one ledger line per call."""
    log = _answering_claude(tmp_path, monkeypatch)
    _pin_the_smoke_clock(monkeypatch)
    scenario = json.loads(Path(tmp_path / "answer.json").read_text(encoding="utf-8"))
    benchmark = scenario["calls"][0]
    text = "I could not find that in your letters."  # an Ask answer that calls no tool
    said = {
        "type": "assistant",
        "message": {
            "model": eval_run.DEFAULT_MODEL,
            "id": "m",
            "type": "message",
            "role": "assistant",
            "content": [{"type": "text", "text": text}],
            "stop_reason": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        },
    }
    done = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "duration_ms": 5,
        "num_turns": 1,
        "result": text,
        "total_cost_usd": 0.001,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "modelUsage": {eval_run.DEFAULT_MODEL: {}},
    }
    scenario["calls"] = [benchmark, benchmark, {"lines": [json.dumps(said), json.dumps(done)]}]
    (tmp_path / "answer.json").write_text(json.dumps(scenario), encoding="utf-8")
    scratch = tmp_path / "smoke"
    report = harness.run_smoke(
        scratch,
        ids=REAL_IDS,
        conditions=["llm_only"],
        ask_only=ASK_IDS,
        cap=0.5,
        recorder_lock=tmp_path / "recording.lock",
    )
    assert report["ask_exit"] == 0, report
    ask = report["ask"]
    assert ask["calls"] == ask["cassettes"] == ask["locked"] == ask["repeated"] == len(ASK_IDS)
    assert ask["keys_differ_from_run_1"] and ask["requests_identical_to_run_1"]
    assert ask["one_ledger_line_per_call"] and report["ok"], report
    assert len(log.read_text(encoding="utf-8").splitlines()) == 2 + len(ASK_IDS)
    assert (scratch / "ask" / eval_run.DEFAULT_MODEL).is_dir()  # recorded where the smoke said, nowhere else
    assert _recorded_on(scratch / "ask" / eval_run.DEFAULT_MODEL) == {SMOKE_NOW.date().isoformat()}
    assert not (tmp_path / "recording.lock").exists()


def test_the_smoke_is_not_ok_when_its_ask_turns_do_not_run() -> None:
    """A smoke asked for Ask turns is ok only with the Ask checks passed (never on the benchmark's alone)."""
    benchmark = {
        "keys_differ_from_run_1": True,
        "repeated": 2,
        "requests_identical_to_run_1": True,
        "one_ledger_line_per_call": True,
        "within_budget": True,
    }
    report = {
        "recorder_lock_refuses_a_second_recording": True,
        "zero_budget_stops_before_any_call": True,
        "recording_exit": 0,
        "benchmark": benchmark,
    }
    assert harness.smoke_ok(report, ids=["a", "b"], ask_only=[])
    failed = {
        **report,
        "ask_exit": 2,
        "ask": {**benchmark, "calls": 0, "repeated": 0, "keys_differ_from_run_1": False},
    }
    assert not harness.smoke_ok(failed, ids=["a", "b"], ask_only=["q1", "q2", "q3"])
    passed = {**report, "ask_exit": 0, "ask": {**benchmark, "calls": 3, "repeated": 3}}
    assert harness.smoke_ok(passed, ids=["a", "b"], ask_only=["q1", "q2", "q3"])
    assert not harness.smoke_ok({**report, "ask": "not run"}, ids=["a", "b"], ask_only=["q1"])


# --------------------------------------------------------------------------------------------------
# What the smoke judges: run 1's requests again, but for a prompt built on an answer that differs
# --------------------------------------------------------------------------------------------------

PHOTO, TEXT = REAL_IDS
#: Run 1's transcript of the photo, and what its other requests answered.
READING, ANSWER = "the page as run 1 read it", {"kind": "tax_letter"}


def _smoke_calls(
    image: Path, *, reading: str = READING, answer: Any = ANSWER, **changed: Mapping[str, Any]
) -> list[tuple[LLMRequest, Any]]:
    """One run of the two smoke letters as the pipeline makes it, with each request's answer: the photo is
    transcribed (its key: the image's sha256) and Ordnung reads the transcript (``reading``, the transcription's
    answer) under a key that names only where its text came from; the text letter is read from its own text; each
    letter gets a baseline. ``answer`` is what every request but the transcription answered; ``changed`` gives a
    request's fields that differ from run 1's, by name."""
    image_sha = hashlib.sha256(image.read_bytes()).hexdigest()
    picture = [Attachment(path=image, media_type="image/jpeg")]
    requests = {
        "transcribe": LLMRequest(
            purpose="transcribe", prompt="Transcribe the page.", system="t", attachments=picture,
            doc_ids=[PHOTO], cache_key=image_sha, prompt_version="1.1",
        ),
        "photo_extract": _request(prompt=f"Read: {reading}", doc_ids=[PHOTO], cache_key=f"{image_sha}|transcript"),
        "text_extract": _request(prompt="Read: the letter's own text", doc_ids=[TEXT], cache_key="text|text"),
        "photo_baseline": LLMRequest(
            purpose="eval_baseline", prompt="Read the picture.", system="b", attachments=picture,
            doc_ids=[PHOTO], cache_key=f"llm_only|{image_sha}", prompt_version="llm_only.1",
        ),
        "text_baseline": LLMRequest(
            purpose="eval_baseline", prompt="Read: the letter's own text", system="b", doc_ids=[TEXT],
            cache_key="llm_only|text", prompt_version="llm_only.1",
        ),
    }  # fmt: skip
    answers = {name: answer for name in requests} | {"transcribe": {"text": reading}}
    return [
        (requests[name].model_copy(update=dict(changed.get(name, {}))), answers[name]) for name in requests
    ]


def _record_smoke(root: Path, calls: list[tuple[LLMRequest, Any]], *, repeat: int) -> Path:
    """``calls`` recorded into ``root`` as run ``repeat`` records them: a lock entry, a cassette with the answer and
    a ledger line each."""
    lock = harness.RequestLock(root / harness.LOCK_FILE)
    lines = []
    for req, answer in calls:
        sent = harness.repeat_request(req, repeat)
        key = harness.lock_key(sent)
        lock.entries[key] = harness.lock_entry(sent, repeat=repeat)
        cassette = root / f"{key}.json"
        cassette.parent.mkdir(parents=True, exist_ok=True)
        recorded = {"request": {"purpose": sent.purpose, "repeat": repeat}, "response": {"data": answer}}
        cassette.write_text(json.dumps(recorded), encoding="utf-8")
        lines.append(json.dumps({"key": key, "purpose": sent.purpose, "repeat": repeat, "cost_usd": 0.01}))
    lock.save()
    (root / harness.LEDGER_FILE).write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    return root


def _smoke(tmp_path: Path, **again: Any) -> dict[str, Any]:
    """:func:`harness.smoke_checks` of a repeat (``again``: :func:`_smoke_calls`' arguments for run 2) against
    run 1 of the two smoke letters."""
    image = tmp_path / "page.jpg"
    image.write_bytes(b"\xff\xd8 a photographed page")
    committed = _record_smoke(tmp_path / "run1", _smoke_calls(image), repeat=1)
    scratch = _record_smoke(tmp_path / "run2", _smoke_calls(image, **again), repeat=2)
    return harness.smoke_checks(scratch, committed, cap=1.0)


def test_the_smoke_counts_a_reading_built_on_a_transcript_that_differs_and_judges_the_rest(
    tmp_path: Path,
) -> None:
    """The live smoke of 0.E: run 2 transcribes the photo with run 1's request, but the model answers it otherwise,
    so Ordnung's reading of the photo, which holds the transcript, differs from run 1's in its prompt alone. That
    request is counted, not judged; every other one is run 1's byte for byte."""
    checks = _smoke(tmp_path, reading="the page as run 2 read it", answer={"kind": "other"})
    assert checks["requests_identical_to_run_1"], checks
    assert checks["built_on_answers_that_differ_from_run_1"] == 1
    assert checks["repeated"] == checks["locked"] == checks["calls"] == checks["cassettes"] == 5
    assert checks["keys_differ_from_run_1"] and checks["one_ledger_line_per_call"] and checks["within_budget"]
    assert checks["follow_ups_run_1_did_not_make"] == 0
    assert checks["answers_compared"] == checks["answers_that_differ_from_run_1"] == 5


def test_a_repeat_that_asks_run_one_s_requests_again_counts_nothing_apart(tmp_path: Path) -> None:
    checks = _smoke(
        tmp_path, answer={"kind": "other"}
    )  # the transcript is run 1's: the reading is run 1's request
    assert checks["requests_identical_to_run_1"] and checks["built_on_answers_that_differ_from_run_1"] == 0
    assert checks["answers_that_differ_from_run_1"] == 4


NEW_READING = "the page as run 2 read it"


SMOKE_FAILURES = [
    (
        {"transcribe": {"prompt": "Transcribe this page."}},
        "the photo's first request differs (its prompt)",
    ),
    ({"transcribe": {"system": "t2"}}, "the photo's first request differs (another part)"),
    ({"text_extract": {"prompt": "Read: another text"}}, "a text letter's reading is a first request"),
    ({"photo_baseline": {"prompt": "Read this picture."}}, "a baseline is a first request"),
    ({"text_baseline": {"schema_": {"type": "object"}}}, "a baseline differs in another part"),
    ({"photo_extract": {"system": "s2"}}, "the reading differs in more than its prompt"),
    ({"photo_extract": {"schema_": {"type": "object"}}}, "the reading differs in more than its prompt"),
]


def test_the_smoke_still_judges_every_first_request_and_every_other_part(tmp_path: Path) -> None:
    """Even with a transcript that differs from run 1's (and every baseline's answer too), a first request that is
    not run 1's, or a reading that differs in more than its prompt, fails the smoke."""
    folders = (tmp_path / f"row{number}" for number in range(1, len(SMOKE_FAILURES) + 1))

    def check(again: dict[str, dict[str, Any]], why: str) -> None:
        folder = next(folders)
        folder.mkdir()
        checks = _smoke(folder, reading=NEW_READING, answer={"kind": "other"}, **again)
        assert checks["repeated"] == 5, why  # run 1's key still: judged, not a follow-up
        assert not checks["requests_identical_to_run_1"], why

    check_rows(SMOKE_FAILURES, check)


def test_a_reading_whose_prompt_differs_on_run_one_s_transcript_fails(tmp_path: Path) -> None:
    """The transcript is run 1's (the baselines' answers differ): nothing explains another prompt."""
    checks = _smoke(tmp_path, answer={"kind": "other"}, photo_extract={"prompt": "Read again: " + READING})
    assert not checks["requests_identical_to_run_1"]
    assert checks["built_on_answers_that_differ_from_run_1"] == 0


def test_a_reading_is_built_only_on_its_own_letter_s_transcript(tmp_path: Path) -> None:
    """The photo's transcript differs, and the text letter's baseline answer too: the text letter's reading is built on
    neither, so another prompt of it fails."""
    checks = _smoke(
        tmp_path, reading=NEW_READING, answer={"kind": "other"}, text_extract={"prompt": "Read: another text"}
    )
    assert not checks["requests_identical_to_run_1"]
    assert (
        checks["built_on_answers_that_differ_from_run_1"] == 1
    )  # the photo's reading, not the text letter's


def test_a_reading_is_counted_only_on_a_transcription_that_is_run_one_s_request(tmp_path: Path) -> None:
    """A transcription asked otherwise explains nothing: the reading built on its answer is judged too."""
    checks = _smoke(tmp_path, reading=NEW_READING, transcribe={"system": "t2"})
    assert not checks["requests_identical_to_run_1"]
    assert checks["built_on_answers_that_differ_from_run_1"] == 0


def _page(image: Path, data: bytes, text: str = "page two") -> tuple[LLMRequest, Any]:
    """A transcription of the photo's page ``image`` (written with ``data``; its key: their sha256) and its
    transcript."""
    image.write_bytes(data)
    request = LLMRequest(
        purpose="transcribe", prompt="Transcribe the page.", system="t",
        attachments=[Attachment(path=image, media_type="image/jpeg")], doc_ids=[PHOTO],
        cache_key=hashlib.sha256(data).hexdigest(), prompt_version="1.1",
    )  # fmt: skip
    return request, {"text": text}


def test_a_transcription_sent_with_another_image_fails_though_its_reading_is_run_one_s(
    tmp_path: Path,
) -> None:
    """A transcription's key is the sha256 of its page image: sent with other bytes (the page rendered by another
    Pillow build, say), it is under another key, and run 1's is never asked again. The transcript reads as run 1's,
    so the photo's reading is run 1's request byte for byte; the transcription still differs, and the smoke fails."""
    other, _ = _page(tmp_path / "other.jpg", b"\xff\xd8 the page encoded otherwise")
    checks = _smoke(tmp_path, transcribe={"attachments": other.attachments, "cache_key": other.cache_key})
    assert checks["repeated"] == 4 and checks["follow_ups_run_1_did_not_make"] == 1
    assert checks["run_1_transcriptions_not_asked_again"] == 1
    assert not checks["requests_identical_to_run_1"]


def _two_pages(tmp_path: Path, page_two_again: bytes) -> dict[str, Any]:
    """:func:`_smoke` of a photo with two pages: run 2 asks page 1's transcription as run 1 did, answered otherwise
    (the reading's prompt differs), and page 2's with ``page_two_again`` as its image."""
    image = tmp_path / "page.jpg"
    image.write_bytes(b"\xff\xd8 a photographed page")
    first = [*_smoke_calls(image), _page(tmp_path / "page2.jpg", b"\xff\xd8 its second page")]
    again = [
        *_smoke_calls(image, reading=NEW_READING, answer={"kind": "other"}),
        _page(tmp_path / "page2-again.jpg", page_two_again),
    ]
    committed = _record_smoke(tmp_path / "run1", first, repeat=1)
    return harness.smoke_checks(_record_smoke(tmp_path / "run2", again, repeat=2), committed, cap=1.0)


def test_a_reading_is_counted_when_every_transcription_of_its_letter_is_run_one_s(tmp_path: Path) -> None:
    checks = _two_pages(tmp_path, b"\xff\xd8 its second page")
    assert checks["requests_identical_to_run_1"] and checks["built_on_answers_that_differ_from_run_1"] == 1
    assert checks["repeated"] == 6 and checks["run_1_transcriptions_not_asked_again"] == 0


def test_a_reading_is_judged_when_another_page_s_transcription_is_not_run_one_s(tmp_path: Path) -> None:
    """Page 1's transcription is run 1's request, answered otherwise; page 2's was sent with another image, so it
    is under another key. The reading holds both transcripts, so page 1 explains nothing: it is judged."""
    checks = _two_pages(tmp_path, b"\xff\xd8 its second page encoded otherwise")
    assert checks["repeated"] == 5 and checks["follow_ups_run_1_did_not_make"] == 1
    assert checks["built_on_answers_that_differ_from_run_1"] == 0
    assert checks["run_1_transcriptions_not_asked_again"] == 1
    assert not checks["requests_identical_to_run_1"]


def test_a_smoke_that_judges_nothing_fails(tmp_path: Path) -> None:
    image = tmp_path / "page.jpg"
    image.write_bytes(b"\xff\xd8 a photographed page")
    committed = _record_smoke(tmp_path / "run1", _smoke_calls(image), repeat=1)
    empty = tmp_path / "empty"
    empty.mkdir()
    assert not harness.smoke_checks(empty, committed, cap=1.0)["requests_identical_to_run_1"]
    # only calls run 1 never made (another page): counted as follow-ups, nothing judged
    other = tmp_path / "other.jpg"
    other.write_bytes(b"\xff\xd8 another page")
    scratch = _record_smoke(tmp_path / "run2", _smoke_calls(other)[:2], repeat=2)
    checks = harness.smoke_checks(scratch, committed, cap=1.0)
    assert checks["repeated"] == 0 and checks["follow_ups_run_1_did_not_make"] == 2
    assert not checks["requests_identical_to_run_1"]


def _ask_calls(question: str, answer: str) -> list[tuple[LLMRequest, Any]]:
    """An Ask turn as the smoke's Ask part records it: no letter of its own, the answer as text."""
    turn = LLMRequest(
        purpose="ask",
        prompt=question,
        system="ask",
        allowed_tools=["mcp__ordnung__search"],
        cache_key=f"ask|{question}",
    )
    return [(turn, answer)]


def test_the_smoke_judges_every_ask_turn(tmp_path: Path) -> None:
    committed = _record_smoke(tmp_path / "run1", _ask_calls("q1", "a1") + _ask_calls("q2", "a2"), repeat=1)
    same = _record_smoke(tmp_path / "same", _ask_calls("q1", "b1") + _ask_calls("q2", "b2"), repeat=2)
    checks = harness.smoke_checks(same, committed, cap=0.3)
    assert checks["requests_identical_to_run_1"] and checks["repeated"] == 2
    assert (
        checks["built_on_answers_that_differ_from_run_1"] == 0
        and checks["answers_that_differ_from_run_1"] == 2
    )
    asked, answer = _ask_calls("q2", "b2")[0]
    changed = [*_ask_calls("q1", "b1"), (asked.model_copy(update={"prompt": "q2, asked otherwise"}), answer)]
    checks = harness.smoke_checks(_record_smoke(tmp_path / "other", changed, repeat=2), committed, cap=0.3)
    assert checks["repeated"] == 2 and not checks["requests_identical_to_run_1"]


def test_the_ask_command_takes_a_recordings_folder(tmp_path: Path) -> None:
    from evals.ask.__main__ import parse_args

    args = parse_args(["--live", "--recorded-dir", str(tmp_path), "--recorder-lock", str(tmp_path / "lock")])
    assert args.recorded_dir == tmp_path and args.recorder_lock == tmp_path / "lock"


# --------------------------------------------------------------------------------------------------
# The split registry
# --------------------------------------------------------------------------------------------------


def test_the_registry_declares_every_split_and_the_final_ones_before_their_letters() -> None:
    assert splits.names() == (
        *("dev", "test", "holdout", "holdout2", "holdout3", "holdout4", "newkinds"),
        *("dev2", "holdout5", "newkinds2"),
    )
    # a run over every split replays the recorded ones (a script that replays every split iterates SPLITS); --split takes all
    assert eval_run.SPLITS == splits.recorded()
    split_option = next(a for a in eval_run.build_parser()._actions if a.dest == "split")
    assert tuple(split_option.choices or ()) == splits.names()
    # the final splits once the final run is published (the publish PR adds their reads with its analysis)
    earlier = ("dev", "test", "holdout", "holdout2", "holdout3")
    assert splits.recorded() == earlier + (FINAL_SPLITS if final_published() else ())
    finals = ["holdout4", "newkinds", "holdout5", "newkinds2"]
    assert [s.name for s in splits.REGISTRY if s.role == "final"] == finals
    assert splits.get("holdout4").variants == ("K", "L", "M", "N")
    assert splits.get("holdout5").variants == ("O", "P", "Q", "R")
    assert splits.get("dev2").variants == ("S", "T") and splits.get("dev2").role == "development"
    assert all(splits.is_held_out(name) for name in ("holdout", "holdout2", "holdout3", *finals))
    assert not any(splits.is_held_out(name) for name in ("dev", "test", "dev2", "nope"))


def variants_problems(
    split_variants: Mapping[str, tuple[str, ...]], recorded: tuple[str, ...] | None = None
) -> list[str]:
    """Where the generator's template variants (``evals/gen/common.py``) and the registry disagree: a split the
    generator writes variants for that the registry lacks or gives other variants, or a recorded split whose
    letters are variants (newkinds' are not) with none in the generator. ``recorded``: ``splits.recorded()``,
    when the caller has it already."""
    problems = []
    for name, variants in split_variants.items():
        if name not in splits.names():
            problems.append(f"{name}: not in the registry")
        elif splits.get(name).variants != variants:
            problems.append(
                f"{name}: the generator writes variants {', '.join(variants)}, the registry says "
                f"{', '.join(splits.get(name).variants)}"
            )
    for name in splits.recorded() if recorded is None else recorded:
        if splits.get(name).variants and name not in split_variants:
            problems.append(f"{name}: recorded, but the generator writes no variants for it")
    return problems


def test_the_registry_agrees_with_the_page_and_the_generator() -> None:
    """The page's held-out splits are the registry's. holdout4's letters are written after the code freeze and
    recorded later: the generator gets its variants (``SPLIT_VARIANTS``) with its letters, while the split is not
    recorded yet. The generator names only splits of the registry, with the registry's variants, and every recorded
    split whose letters are variants."""
    assert report.HELD_OUT_SPLITS == tuple(s.name for s in splits.REGISTRY if s.role == "held-out")
    recorded = splits.recorded()
    assert variants_problems(SPLIT_VARIANTS, recorded) == []
    assert variants_problems({**SPLIT_VARIANTS, "holdout4": ("K", "L", "M", "N")}, recorded) == []
    assert variants_problems({**SPLIT_VARIANTS, "holdout4": ("K", "L")}, recorded) == [
        "holdout4: the generator writes variants K, L, the registry says K, L, M, N"
    ]
    assert variants_problems({**SPLIT_VARIANTS, "holdout6": ("U", "V")}, recorded) == [
        "holdout6: not in the registry"
    ]
    without = {name: variants for name, variants in SPLIT_VARIANTS.items() if name != "holdout3"}
    assert variants_problems(without, recorded) == [
        "holdout3: recorded, but the generator writes no variants for it"
    ]


def test_a_final_split_follows_the_held_out_rules_before_its_letters_exist(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # a manifest of its own, with the development letters only: the run never reads a letter of a final split, and
    # the test holds once the final splits' letters are in the dataset's manifest
    manifest = json.loads(eval_run.MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["entries"] = [entry for entry in manifest["entries"] if entry["split"] == "dev"]
    own = tmp_path / "manifest.json"
    own.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(SystemExit):  # its replay must not land beside its recording
        eval_run.run_cli(["--split", "holdout4", "--manifest", str(own), "--quiet"])
    with pytest.raises(SystemExit):  # it never rewrites docs/evals.md
        eval_run.run_cli(
            ["--split", "newkinds", "--docs", "--manifest", str(own), "--results-dir", str(tmp_path)]
        )
    assert (
        eval_run.run_cli(
            ["--split", "holdout4", "--manifest", str(own), "--results-dir", str(tmp_path), "--quiet"]
        )
        == 1
    )
    assert "holdout4 has no letters yet" in capsys.readouterr().err
