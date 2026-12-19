"""A recording's simulated today is the day it is recorded.

The ``claude`` CLI tells the model the machine's date in its own context, beside the today Ordnung gives it, and its
date override does not work in ``-p`` mode. E2 recorded the Ask benchmark, pinned to Mon 28 Sep 2026, on Fri 30 Oct
2026: the model saw two todays and called open deadlines passed. So every recording after the code freeze takes the
day it is recorded as its today. The reading benchmark's harness (:mod:`evals.harness`, :mod:`evals.run`) checks it:
it writes each run's simulated today into its results' ``meta``, refuses a recording whose simulated today is not the
UTC date at its start (the day the CLI tells the model), and stops starting calls once that day is over (a turn
recorded on a later day is invalid).
"""

from __future__ import annotations

import dataclasses
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from evals import harness
from evals import run as eval_run
from evals.records import load_manifest

from ordnung.llm.base import LLMError, LLMRequest, LLMResponse, StreamEvent, Usage
from ordnung.llm.fake import FakeBackend
from test_evals_run import Responder, make_config

ROOT = Path(__file__).resolve().parents[1]

DAY = date(2026, 11, 20)


def _at(monkeypatch: pytest.MonkeyPatch, day: date, hour: int = 9) -> None:
    monkeypatch.setattr(harness, "_now", lambda: datetime(day.year, day.month, day.day, hour, tzinfo=UTC))


# --------------------------------------------------------------------------------------------------
# the harness
# --------------------------------------------------------------------------------------------------


def test_the_recording_day_is_the_utc_date_the_run_starts_on(monkeypatch: pytest.MonkeyPatch) -> None:
    _at(monkeypatch, DAY, hour=23)
    assert harness.utc_today() == DAY


def test_a_recording_whose_simulated_today_is_another_day_is_refused() -> None:
    harness.check_recording_day(["2026-11-20"], DAY)
    harness.check_recording_day([DAY, DAY], DAY)
    with pytest.raises(harness.HarnessError) as refused:
        harness.check_recording_day(["2026-09-28", "2026-11-20"], DAY)
    message = str(refused.value)
    assert "2026-09-28" in message and "2026-11-20" in message and "two todays" in message
    # a smoke into a scratch folder, thrown away, may record on another day; it says so
    harness.check_recording_day(["2026-09-28"], DAY, allow=True)


class _Answers(FakeBackend):
    def __init__(self) -> None:
        super().__init__(lambda req: "{}")

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        self.calls.append(req)
        yield StreamEvent(type="done", response=LLMResponse(text="ok", usage=Usage(cost_usd=0.01)))


async def test_no_call_starts_once_the_recording_day_is_over(monkeypatch: pytest.MonkeyPatch) -> None:
    inner = _Answers()
    calls = harness.LiveCalls(inner, day=DAY)
    request = LLMRequest(purpose="ask", prompt="p", system="s")
    _at(monkeypatch, DAY, hour=23)
    await calls.complete(request)
    assert len(inner.calls) == 1
    _at(monkeypatch, date(2026, 11, 21), hour=0)
    with pytest.raises(harness.RecordingDayOver) as over:
        await calls.complete(request)
    assert isinstance(over.value, LLMError) and "2026-11-20" in str(over.value)
    events = [event async for event in calls.stream(request)]
    assert [event.type for event in events] == ["error"] and "2026-11-20" in (events[0].error or "")
    assert len(inner.calls) == 1  # neither reached the model
    assert calls.unasked == {harness.UNASKED_DAY_OVER: 2}  # each counted as a call the run left unasked
    assert harness.RecordingDayOver in eval_run.FATAL_ERRORS  # the run stops scheduling, keeps what is done


# --------------------------------------------------------------------------------------------------
# the reading benchmark
# --------------------------------------------------------------------------------------------------


async def test_a_recording_with_the_real_claude_is_refused_on_another_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The dev letters' simulated today is not today: with the real ``claude`` (no stand-in) the run is refused
    before any call, the recorder lock untouched."""
    _at(monkeypatch, DAY)
    lock = tmp_path / "recording.lock"
    with pytest.raises(harness.HarnessError, match="two todays"):
        await eval_run.run_benchmark(make_config(tmp_path, live=True, recorder_lock=lock))
    assert not lock.exists() and not (tmp_path / "recorded").exists()


async def test_a_run_records_its_simulated_today_and_its_recording_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = next(e for e in load_manifest(eval_run.MANIFEST_PATH) if e.id == "dev-tax_assessment-A1")
    day = date.fromisoformat(entry.today)
    _at(monkeypatch, day)
    config = make_config(tmp_path, ids=[entry.id], live=True, live_backend=FakeBackend(Responder()))
    live = await eval_run.run_benchmark(_with(config, recording_day=day))
    meta = live.runs[0].results["meta"]  # type: ignore[index]
    assert meta["simulated_today"] == [entry.today] and meta["recording_day"] == entry.today
    # a stand-in given another recording day is refused as the real claude would be
    with pytest.raises(harness.HarnessError, match="two todays"):
        await eval_run.run_benchmark(_with(config, recording_day=DAY, recorded_dir=tmp_path / "other"))
    # a replay names the letters' today and no recording day
    replay = await eval_run.run_benchmark(
        _with(config, live=False, live_backend=None, results_dir=tmp_path / "replayed")
    )
    meta = replay.runs[0].results["meta"]  # type: ignore[index]
    assert meta["simulated_today"] == [entry.today] and meta["recording_day"] is None


def _with(config: eval_run.RunConfig, **changes: Any) -> eval_run.RunConfig:
    return dataclasses.replace(config, **changes)


def test_the_command_line_says_when_another_today_is_allowed() -> None:
    def config(*args: str) -> eval_run.RunConfig:
        return eval_run.config_from_args(eval_run.build_parser().parse_args(list(args)))

    assert config("--live", "--allow-another-today").allow_another_today is True
    assert config("--live").allow_another_today is False


# --------------------------------------------------------------------------------------------------
# another today: a disclosed re-recording of a set that is not held out, or a smoke into a scratch folder
# --------------------------------------------------------------------------------------------------

COMMITTED = ROOT / "evals" / "recorded"


def test_another_today_records_into_the_checkout_only_a_development_set() -> None:
    """A development set is pinned to its own today and can only be recorded again on another day:
    --allow-another-today is that re-recording, disclosed. A final set takes it only for a smoke into a scratch folder
    outside the checkout."""
    harness.check_another_today(COMMITTED, development=True)
    harness.check_another_today(Path("/tmp/scratch-smoke"), development=False)
    for folder in (COMMITTED, COMMITTED / "claude-sonnet-5", ROOT / "anything"):
        with pytest.raises(harness.HarnessError, match="scratch folder"):
            harness.check_another_today(folder, development=False)


def _run_config(*args: str) -> eval_run.RunConfig:
    return eval_run.config_from_args(eval_run.build_parser().parse_args(list(args)))


def test_a_final_split_is_never_recorded_into_the_checkout_on_another_day(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A final split's letters are built for the day they are recorded: --allow-another-today records them only as a
    smoke into a scratch folder (a dev letter stands in for one of holdout5, whose letters are not written yet)."""
    _at(monkeypatch, DAY)
    dev = [e for e in load_manifest(eval_run.MANIFEST_PATH) if e.split == "dev"][:1]
    letters = [entry.model_copy(update={"split": "holdout5"}) for entry in dev]
    config = _run_config("--live", "--split", "holdout5", "--allow-another-today")
    assert config.recorded_dir.resolve().is_relative_to(ROOT)
    with pytest.raises(harness.HarnessError, match="scratch folder"):
        eval_run.recording_day(config, letters)
    smoke = _run_config(
        "--live", "--split", "holdout5", "--allow-another-today", "--recorded-dir", "/tmp/smoke"
    )
    assert eval_run.recording_day(smoke, letters) == DAY  # a smoke still stops at midnight
    # one final letter among development ones is enough to keep the run out of the checkout
    with pytest.raises(harness.HarnessError, match="scratch folder"):
        eval_run.recording_day(config, [*dev, *letters])


def test_a_retired_split_is_recorded_again_into_the_checkout_on_its_letters_days(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The splits earlier runs held out are retired, development material now: each is recorded again in the open,
    into the committed folder, its letters pinned to their own days (every new cassette says the day it was recorded
    on), as ``python -m evals.run --live --split S --conditions ordnung --allow-another-today`` records it."""
    _at(monkeypatch, DAY)
    manifest = load_manifest(eval_run.MANIFEST_PATH)
    for split in ("holdout", "holdout2", "holdout3", "holdout4", "newkinds"):
        letters = [e for e in manifest if e.split == split]
        assert letters and all(e.today != DAY.isoformat() for e in letters), split
        args = ["--live", "--split", split, "--conditions", "ordnung", "--allow-another-today"]
        config = _run_config(*args)
        assert config.recorded_dir.resolve().is_relative_to(ROOT) and config.conditions == ["ordnung"]
        live = eval_run.live_setup(config, lambda _message: None, letters)
        assert live.day == DAY and live.provenance["recorded_on"] == DAY.isoformat(), split
        assert "today" not in live.provenance, split
        # without the flag, the two todays are refused as for any other split
        with pytest.raises(harness.HarnessError, match="two todays"):
            eval_run.recording_day(_run_config(*args[:-1]), letters)


def test_a_disclosed_re_recording_says_both_days(monkeypatch: pytest.MonkeyPatch) -> None:
    """The development letters re-recorded on another day: every new cassette says the day it was recorded on, and
    no "today" (the letters' today is in each request); a recording on its own day says both, the same."""
    _at(monkeypatch, DAY)
    letters = [e for e in load_manifest(eval_run.MANIFEST_PATH) if e.split == "dev"][:2]
    config = _run_config("--live", "--split", "dev", "--allow-another-today")
    live = eval_run.live_setup(config, lambda _message: None, letters)
    assert live.day == DAY  # a turn recorded after midnight is refused here too
    assert live.provenance["recorded_on"] == DAY.isoformat() and "today" not in live.provenance
    own = letters[0].model_copy(update={"today": DAY.isoformat()})
    live = eval_run.live_setup(_run_config("--live", "--split", "dev"), lambda _message: None, [own])
    assert (live.provenance["recorded_on"], live.provenance["today"]) == (DAY.isoformat(), DAY.isoformat())
