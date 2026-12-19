"""The split registry's state comes from the data (``evals/splits.py``): a split's letters exist when the manifest has
entries of it, and it is recorded once the request lock beside the model's recordings names a letter of it (a live
recording writes each request's entry with its cassette). No constant in the code says either, so adding a split's
letters or its recording never edits a top-level ``evals/*.py`` file (each is in every condition's fingerprint)."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

from evals import splits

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


def test_no_constant_says_whether_a_split_is_recorded() -> None:
    assert "recorded" not in {field.name for field in dataclasses.fields(splits.Split)}
    assert splits.names() == (
        *("dev", "test", "holdout", "holdout2", "holdout3", "holdout4", "newkinds"),
        *("dev2", "holdout5", "newkinds2"),
    )


def test_the_checked_out_recordings_record_the_splits_read_so_far() -> None:
    """Every split 0.4.0 recorded, its final run's included; dev2, holdout5 and newkinds2 once their letters are
    recorded (the run that records them adds lock entries, never an edit here)."""
    recorded = splits.recorded()
    assert recorded[:7] == ("dev", "test", "holdout", "holdout2", "holdout3", "holdout4", "newkinds")
    assert set(recorded[7:]) <= {"dev2", "holdout5", "newkinds2"}
    assert recorded == tuple(name for name in splits.names() if splits.is_recorded(name))


def test_a_split_is_recorded_once_the_request_lock_names_a_letter_of_it(tmp_path: Path) -> None:
    manifest = _manifest(
        tmp_path,
        {
            "dev-a-A1": "dev",
            "holdout4-b-K1": "holdout4",
            "holdout4-b-K1-photo": "holdout4",
            "n-1": "newkinds",
        },
    )
    recorded = tmp_path / "recorded"

    def found() -> tuple[str, ...]:
        return splits.recorded(recorded, manifest=manifest)

    # no lock (a scratch folder), or an empty one: nothing is recorded
    assert found() == ()
    _lock(recorded, {})
    assert found() == () and not splits.is_recorded("holdout4", recorded, manifest=manifest)
    # an entry of any read records its letters' splits, in the registry's order; a letter the manifest does not
    # know, and another model's lock, record nothing
    _lock(recorded, {"eval_baseline/1": {"content": "x", "docs": ["holdout4-b-K1-photo"], "repeat": 2}})
    _lock(recorded, {"eval_baseline/2": {"content": "y", "docs": ["n-1"]}}, model="another-model")
    assert found() == ("holdout4",)
    assert splits.is_recorded("holdout4", recorded, manifest=manifest)
    assert not splits.is_recorded("newkinds", recorded, manifest=manifest)
    _lock(
        recorded,
        {
            "eval_baseline/1": {"content": "x", "docs": ["holdout4-b-K1-photo"], "repeat": 2},
            "extract/3": {"content": "z", "docs": ["dev-a-A1", "unknown-letter"]},
        },
    )
    assert found() == ("dev", "holdout4")
    assert splits.recorded(recorded, model="another-model", manifest=manifest) == ("newkinds",)


def test_letters_exist_when_the_manifest_has_entries_of_the_split(tmp_path: Path) -> None:
    assert splits.has_letters("holdout3") and splits.has_letters("dev")
    # the final splits' letters are committed (written blind after the code freeze, before their recording)
    assert splits.has_letters("holdout4") and splits.has_letters("newkinds")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"entries": [{"id": "holdout4-x-K1", "split": "holdout4"}]}), encoding="utf-8"
    )
    assert splits.has_letters("holdout4", manifest) and not splits.has_letters("dev", manifest)


def test_the_final_splits_are_named_by_their_role() -> None:
    finals = [name for name in splits.names() if splits.is_final(name)]
    assert finals == ["holdout4", "newkinds", "holdout5", "newkinds2"]
    assert not splits.is_final("holdout3") and not splits.is_final("stress-I1")
