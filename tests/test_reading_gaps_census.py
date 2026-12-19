"""Guard: on every recorded reading of the benchmark, the check for incomplete readings (``ingest/gaps/``)
fires on exactly one letter — the empty reading it was written after —, the letter's own notice is never
set beside a reading's objection date (``gaps.notice_rival``: no recorded reading dates it weeks later), and no
reading left out a fixed date the letter sets (``gaps.deadline_items``: no ``check:deadline`` to-do).

A final split's readings (holdout4, newkinds) join once it is recorded (``evals.splits.recorded``: its request lock
names a letter of it), each replayed on its first read's day (the day index) with its re-ask as recorded, and are held
to the same: every letter read, and none of the three signals. That is what 0.4.0's first reads of holdout4 and
newkinds recorded on every one of their 158 letters (their results files, kept unchanged at commit ``46af6ec8``); a
verdict that differs is a defect: a replay on another day, a missing recording, a check that no longer gives what it
gave.

Every manifest entry of a recorded split is read as the benchmark's Ordnung condition reads it, on replay only (no
model call): its pages rendered and their text layer read (``prepare_document``), photos transcribed from the
recorded transcripts, the recorded extraction, then the verification with the reading check. A new false positive on a
recorded letter — or a recording the current prompts no longer match — fails here. Only entry ids are compared.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from pathlib import Path

import pytest
from evals import harness, splits
from evals.conditions import CallLog, MeteredBackend, prepare_document, run_ordnung
from evals.records import Entry, load_manifest
from evals.run import RecordedFailures

from ordnung.llm.replay import ReplayBackend
from ordnung.llm.runtime import LLMService
from test_final_labels_unused import unrecorded_final_splits
from test_reading_reask import WithoutReask, as_first_recorded

ROOT = Path(__file__).resolve().parents[1]

DATASET = ROOT / "evals" / "dataset"
MODEL = "claude-sonnet-5"
RECORDED = ROOT / "evals" / "recorded" / MODEL
#: Replays every recorded reading (about 45 s; five times that under coverage): CI runs it once, in the job of the
#: longest slow tests, without coverage (``.github/workflows/ci.yml``).
pytestmark = pytest.mark.slow
#: The one letter whose recorded reading came back incomplete (only its required fields).
EXPECTED = {"holdout2-adversarial-injection_visible-1"}
#: The signals the census reads (``evals/conditions.py`` adds them to a prediction).
SIGNALS = ("reading_incomplete", "objection_after_notice", "deadline_left_out")
#: One letter's verdicts: whether it was read, then each of :data:`SIGNALS`.
Verdict = tuple[bool, bool, bool, bool]


def recorded_letters(
    entries: Sequence[Entry], recorded_dir: Path = splits.RECORDED_DIR, manifest: Path = splits.MANIFEST_PATH
) -> list[Entry]:
    """The letters whose readings the census replays: every split's but those of a final split not recorded in
    ``recorded_dir`` yet (``tests/test_final_labels_unused.py``; a letter's split is ``manifest``'s). Those stay unseen
    until their one recording, so the app is never run on them here; read from the request lock, a recorded final
    split joins the census with no edit here."""
    unrecorded = unrecorded_final_splits(recorded_dir, manifest)
    return [entry for entry in entries if entry.split not in unrecorded]


def on_their_days(entries: Sequence[Entry], recorded: Path = RECORDED) -> list[Entry]:
    """Each final split's letter on the day its first read recorded it (the day index, ``final-days.json``), as
    ``ordnung eval --split <split>`` replays it: a recording's request holds the day it was made on, and the final
    run's reads span several days. Every other letter keeps the manifest's day."""
    index = harness.DayIndex(recorded / "final-days.json")
    on_days = []
    for entry in entries:
        unit = index.attempted(entry.split, 1).get(entry.id) if splits.is_final(entry.split) else None
        on_days.append(entry.model_copy(update={"today": str(unit["day"])}) if unit else entry)
    return on_days


def verdict(failed: object, signals: Sequence[str]) -> Verdict:
    """A prediction's verdicts (:data:`Verdict`) from its ``failed`` and ``signals``."""
    incomplete, notice, left_out = (signal in signals for signal in SIGNALS)
    return failed is None, incomplete, notice, left_out


async def _verdicts(entries: list[Entry], work: Path) -> dict[str, Verdict]:
    """Each entry's verdicts, its reading replayed as the benchmark's Ordnung condition reads it."""
    replay = RecordedFailures(ReplayBackend(RECORDED), RECORDED, record=False)
    # the check guards the readings as first recorded: a completeness re-ask recorded since is missed here; the
    # final run's readings are replayed as they were recorded, their re-asks with them
    first = WithoutReask(replay)
    limit = asyncio.Semaphore(8)

    async def one(entry: Entry) -> tuple[str, Verdict]:
        async with limit:
            document = await asyncio.to_thread(prepare_document, entry, DATASET, work)
            backend = replay if splits.is_final(entry.split) else first
            llm = LLMService(MeteredBackend(backend, CallLog(), timeout_s=60))
            prediction = await run_ordnung(entry, document, llm, model=MODEL)
            return entry.id, verdict(prediction.failed, prediction.signals)

    return dict(await asyncio.gather(*(one(entry) for entry in entries)))


async def test_the_reading_check_fires_on_exactly_the_one_empty_recorded_reading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    as_first_recorded(monkeypatch)  # the readings as first recorded: the empty one's re-ask is missed
    entries = on_their_days(recorded_letters(load_manifest(DATASET / "manifest.json")))
    verdicts = await _verdicts(entries, tmp_path)
    assert {entry.split for entry in entries} >= {"dev", "test", "holdout", "holdout2"}
    assert [entry_id for entry_id, found in verdicts.items() if not found[0]] == []  # none failed or missing
    assert {entry_id for entry_id, found in verdicts.items() if found[1]} == EXPECTED
    assert {entry_id for entry_id, found in verdicts.items() if found[2]} == set()
    assert {entry_id for entry_id, found in verdicts.items() if found[3]} == set()
