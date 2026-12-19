"""The split registry's state comes from the data (``evals/splits.py``): a split's letters exist when the manifest has
entries of it, and it is recorded once the request lock beside the model's recordings names a letter of it (a live
recording writes each request's entry with its cassette), a final split once the day index beside the lock holds its
whole first read. No constant in the code says either, so adding a split's letters or its recording never edits a
top-level ``evals/*.py`` file (each is in every condition's fingerprint). A split's role says which rules its
recording keeps: the splits earlier runs held out are retired, recorded again in the open with Ordnung alone."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

from evals import harness, splits
from evals.records import CONDITIONS

MODEL = "claude-sonnet-5"


def _manifest(folder: Path, letters: dict[str, str]) -> Path:
    """A manifest of ``letters`` (id → split)."""
    path = folder / "manifest.json"
    path.write_text(
        json.dumps({"entries": [{"id": letter, "split": split} for letter, split in letters.items()]}),
        encoding="utf-8",
    )
    return path


def _lock(recorded: Path, entries: dict[str, dict[str, Any]], model: str = MODEL) -> Path:
    path = splits.lock_path(recorded, model)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path


def _days(recorded: Path, reads: dict[str, dict[str, dict[str, Any]]], model: str = MODEL) -> None:
    """The day index beside ``model``'s lock: split → read (``r1``…) → entry id → its unit."""
    path = splits.lock_path(recorded, model).with_name(splits.DAY_INDEX_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reads), encoding="utf-8")


def test_the_registry_reads_the_files_the_harness_writes() -> None:
    assert (splits.LOCK_FILE, splits.DAY_INDEX_FILE) == (harness.LOCK_FILE, harness.DAY_INDEX_FILE)


def test_no_constant_says_whether_a_split_is_recorded() -> None:
    assert "recorded" not in {field.name for field in dataclasses.fields(splits.Split)}
    assert splits.names() == (
        *("dev", "test", "holdout", "holdout2", "holdout3", "holdout4", "newkinds"),
        *("dev2", "holdout5", "newkinds2"),
    )


def test_the_checked_out_recordings_record_the_splits_read_so_far() -> None:
    """Every split 0.4.0 recorded, its final run's included (retired now); dev2, holdout5 and newkinds2 once their
    letters are recorded (the run that records them adds lock entries, never an edit here)."""
    recorded = splits.recorded()
    assert recorded[:7] == ("dev", "test", "holdout", "holdout2", "holdout3", "holdout4", "newkinds")
    assert set(recorded[7:]) <= {"dev2", "holdout5", "newkinds2"}
    assert recorded == tuple(name for name in splits.names() if splits.is_recorded(name))


def test_a_split_is_recorded_once_the_request_lock_names_a_letter_of_it(tmp_path: Path) -> None:
    manifest = _manifest(
        tmp_path,
        {
            "dev-a-A1": "dev",
            "dev-a-A2": "dev",
            "holdout3-b-J1": "holdout3",
            "n-1": "newkinds",
        },
    )
    recorded = tmp_path / "recorded"

    def found() -> tuple[str, ...]:
        return splits.recorded(recorded, manifest=manifest)

    # no lock (a scratch folder), or an empty one: nothing is recorded
    assert found() == ()
    _lock(recorded, {})
    assert found() == () and not splits.is_recorded("holdout3", recorded, manifest=manifest)
    # an entry of any read records its letters' splits (one letter of a split is enough), in the registry's order; a
    # letter the manifest does not know, and another model's lock, record nothing
    _lock(recorded, {"eval_baseline/1": {"content": "x", "docs": ["holdout3-b-J1"], "repeat": 2}})
    _lock(recorded, {"eval_baseline/2": {"content": "y", "docs": ["n-1"]}}, model="another-model")
    _days(
        recorded,
        {"newkinds": {"r1": {"n-1": {"day": "2026-11-24", "cli": "2.1.326"}}}},
        model="another-model",
    )
    assert found() == ("holdout3",)
    assert splits.is_recorded("holdout3", recorded, manifest=manifest)
    assert not splits.is_recorded("newkinds", recorded, manifest=manifest)
    _lock(
        recorded,
        {
            "eval_baseline/1": {"content": "x", "docs": ["holdout3-b-J1"], "repeat": 2},
            "extract/3": {"content": "z", "docs": ["dev-a-A1", "unknown-letter"]},
        },
    )
    assert found() == ("dev", "holdout3")
    assert splits.recorded(recorded, model="another-model", manifest=manifest) == ("newkinds",)


def test_a_final_split_is_recorded_once_its_first_read_is_whole(tmp_path: Path) -> None:
    """A final split's read may be committed part of the way (a checkpoint): the split counts as recorded, and so is
    replayed by the request lock's check and the census, only once the day index holds a read-1 unit for every letter
    of it, complete or kept unanswered (a letter the model failed on after the resumes the protocol allows)."""
    manifest = _manifest(
        tmp_path,
        {"holdout5-b-O1": "holdout5", "holdout5-b-O1-photo": "holdout5", "holdout5-c-P1": "holdout5"},
    )
    recorded = tmp_path / "recorded"
    unit = {"day": "2026-12-28", "cli": "2.1.326"}

    def found() -> tuple[str, ...]:
        return splits.recorded(recorded, manifest=manifest)

    letters = ["holdout5-b-O1", "holdout5-b-O1-photo", "holdout5-c-P1"]
    _lock(
        recorded, {f"extract/{at}": {"content": "x", "docs": [letter]} for at, letter in enumerate(letters)}
    )
    # the lock names every letter, but no day index (or another read's alone): not recorded
    assert found() == ()
    _days(recorded, {"holdout5": {"r2": dict.fromkeys(letters, unit)}})
    assert found() == ()
    # read 1 part of the way: two of three units
    _days(recorded, {"holdout5": {"r1": dict.fromkeys(letters[:2], unit)}})
    assert found() == () and not splits.is_recorded("holdout5", recorded, manifest=manifest)
    # read 1 whole, one unit kept unanswered: recorded
    kept = {**unit, "complete": False, "unanswered": {"ordnung": {"failed": "timeout"}}}
    _days(recorded, {"holdout5": {"r1": {**dict.fromkeys(letters[:2], unit), letters[2]: kept}}})
    assert found() == ("holdout5",) and splits.is_recorded("holdout5", recorded, manifest=manifest)


def test_a_retired_split_is_recorded_once_the_lock_names_a_letter_whatever_the_day_index_says(
    tmp_path: Path,
) -> None:
    """A retired split is recorded again in the open, like a development split: one letter the lock names records it,
    with or without its final run's units in the day index (0.4.0's units of holdout4 stay there, unread)."""
    manifest = _manifest(tmp_path, {"holdout4-b-K1": "holdout4", "holdout4-c-L1": "holdout4"})
    recorded = tmp_path / "recorded"
    _lock(recorded, {"extract/1": {"content": "x", "docs": ["holdout4-b-K1"]}})
    assert splits.recorded(recorded, manifest=manifest) == ("holdout4",)
    _days(recorded, {"holdout4": {"r2": {"holdout4-c-L1": {"day": "2026-11-24", "cli": "2.1.326"}}}})
    assert splits.recorded(recorded, manifest=manifest) == ("holdout4",)


def test_letters_exist_when_the_manifest_has_entries_of_the_split(tmp_path: Path) -> None:
    assert splits.has_letters("holdout3") and splits.has_letters("dev")
    # 0.4.0's final splits' letters are committed (written blind after its code freeze, before their recording)
    assert splits.has_letters("holdout4") and splits.has_letters("newkinds")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"entries": [{"id": "holdout4-x-K1", "split": "holdout4"}]}), encoding="utf-8"
    )
    assert splits.has_letters("holdout4", manifest) and not splits.has_letters("dev", manifest)


def test_the_final_splits_are_named_by_their_role() -> None:
    finals = [name for name in splits.names() if splits.is_final(name)]
    assert finals == ["holdout5", "newkinds2"]
    assert [name for name in splits.names() if splits.is_held_out(name)] == finals
    assert (
        not splits.is_final("holdout3")
        and not splits.is_final("holdout4")
        and not splits.is_final("stress-I1")
    )


def test_the_splits_earlier_runs_held_out_are_retired_and_keep_ordnung_s_recordings_alone() -> None:
    """holdout to holdout3 (each held out by one run) and holdout4 and newkinds (0.4.0's final run) were tuned on
    since: retired, development material recorded again in the open with Ordnung alone. Their baselines are neither
    recorded again nor replayed; every other split keeps every condition."""
    retired = ("holdout", "holdout2", "holdout3", "holdout4", "newkinds")
    roles = {split.name: split.role for split in splits.REGISTRY}
    assert roles == {
        **dict.fromkeys(("dev", "dev2"), "development"),
        "test": "iterated",
        **dict.fromkeys(retired, "retired"),
        **dict.fromkeys(("holdout5", "newkinds2"), "final"),
    }
    for name in splits.names():
        split = splits.get(name)
        assert split.conditions == splits.conditions(name)
        assert split.conditions == (("ordnung",) if name in retired else CONDITIONS), name
        assert split.held_out == (split.role == "final") == splits.is_held_out(name), name
    assert splits.conditions("not-a-split") == CONDITIONS and not splits.is_held_out("not-a-split")
