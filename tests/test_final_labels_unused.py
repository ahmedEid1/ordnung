"""A final split's labels stay unread until it is recorded.

A final split counts as recorded once its first read is whole (``evals.splits.recorded``): the request lock beside
the model's recordings names its letters (a live recording writes each request's entry with its cassette) and the day
index beside the lock holds a read-1 unit for every one of them. Until then the census of recorded readings
(``tests/test_reading_gaps_census.py``) leaves the split out, and the prediction cache of a read recorded into
``evals/results/pending/`` is never committed (``evals/.gitignore``)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, NamedTuple

from evals import splits

ROOT = Path(__file__).resolve().parents[1]

#: The final splits: the registry's role ``final``.
FINAL = tuple(split.name for split in splits.REGISTRY if split.role == "final")


def unrecorded_final_splits(
    recorded_dir: Path = splits.RECORDED_DIR, manifest: Path = splits.MANIFEST_PATH
) -> set[str]:
    """The final splits not recorded in ``recorded_dir`` yet (their first read not whole): their labels stay
    unread."""
    return set(FINAL) - set(splits.recorded(recorded_dir, manifest=manifest))


def _manifest(folder: Path) -> Path:
    letters = {
        "holdout3-a-J1": "holdout3",
        "holdout4-a-K1": "holdout4",
        "n-1": "newkinds",
        "holdout5-a-O1": "holdout5",
        "newkinds2-a-1": "newkinds2",
    }
    path = folder / "manifest.json"
    path.write_text(
        json.dumps({"entries": [{"id": letter, "split": split} for letter, split in letters.items()]}),
        encoding="utf-8",
    )
    return path


def _lock(recorded: Path, *docs: str, **entry: Any) -> None:
    path = splits.lock_path(recorded)
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = {f"extract/{at}": {"content": "x", "docs": [doc], **entry} for at, doc in enumerate(docs)}
    path.write_text(json.dumps(entries), encoding="utf-8")


def _first_read(recorded: Path, split: str, *letters: str) -> None:
    """The day index beside the lock, holding read 1 of ``split`` for ``letters``."""
    path = splits.lock_path(recorded).with_name(splits.DAY_INDEX_FILE)
    unit = {"day": "2026-11-24", "cli": "2.1.326"}
    path.write_text(json.dumps({split: {"r1": dict.fromkeys(letters, unit)}}), encoding="utf-8")


def test_a_final_split_is_unrecorded_until_its_first_read_is_whole(tmp_path: Path) -> None:
    manifest, recorded = _manifest(tmp_path), tmp_path / "recorded"
    assert FINAL == ("holdout5", "newkinds2")
    assert unrecorded_final_splits(recorded, manifest) == set(FINAL)
    # a lock of other splits' letters (a retired split's among them), or of letters the manifest does not know,
    # records no final split
    _lock(recorded, "holdout3-a-J1", "holdout4-a-K1", "holdout5-a-O9")
    assert unrecorded_final_splits(recorded, manifest) == set(FINAL)
    # the lock names a letter, but its first read is not in the day index yet: still unread
    _lock(recorded, "holdout3-a-J1", "holdout5-a-O1", repeat=2)
    assert unrecorded_final_splits(recorded, manifest) == set(FINAL)
    # read 1 whole (every letter the manifest gives the split): recorded
    _first_read(recorded, "holdout5", "holdout5-a-O1")
    assert unrecorded_final_splits(recorded, manifest) == {"newkinds2"}
    # the checked-out recordings: the earlier splits are recorded, the retired ones among them
    assert set(splits.recorded()) >= {
        "dev",
        "test",
        "holdout",
        "holdout2",
        "holdout3",
        "holdout4",
        "newkinds",
    }


class _Letter(NamedTuple):
    id: str
    split: str


def test_the_census_reads_a_final_split_only_once_it_is_recorded(tmp_path: Path) -> None:
    """The census replays every recorded reading of the benchmark: a final split's letters join it once the split is
    recorded, never before (``tests/test_reading_gaps_census.py``)."""
    import test_reading_gaps_census as census

    manifest, recorded = _manifest(tmp_path), tmp_path / "recorded"
    letters = [
        _Letter("holdout3-a-J1", "holdout3"),
        _Letter("holdout4-a-K1", "holdout4"),
        _Letter("holdout5-a-O1", "holdout5"),
        _Letter("newkinds2-a-1", "newkinds2"),
    ]
    # the retired splits' letters are read whatever the lock says; a final split's only once it is recorded
    expected = ["holdout3-a-J1", "holdout4-a-K1"]
    _lock(recorded, "holdout3-a-J1")
    assert [letter.id for letter in census.recorded_letters(letters, recorded, manifest)] == expected
    _lock(recorded, "holdout3-a-J1", "holdout5-a-O1")
    assert [letter.id for letter in census.recorded_letters(letters, recorded, manifest)] == expected
    _first_read(recorded, "holdout5", "holdout5-a-O1")
    assert [letter.id for letter in census.recorded_letters(letters, recorded, manifest)] == [
        *expected,
        "holdout5-a-O1",
    ]


def _ignored(path: str) -> bool:
    done = subprocess.run(["git", "check-ignore", "--no-index", "-q", path], cwd=ROOT, check=False)
    assert done.returncode in (0, 1), path
    return done.returncode == 0


def test_a_pending_read_s_prediction_cache_is_never_committed() -> None:
    """A final read recorded into ``evals/results/pending/`` (``--results-dir``) keeps its per-letter prediction cache
    beside it, in ``pending/cache/`` (``evals/run.py``): ignored, so a checkpoint commits the pending results file and
    never the predictions cached for it."""
    assert _ignored("evals/results/pending/cache/2026-12-08-holdout4/one-letter.json")
    assert _ignored("evals/results/cache/2026-12-08-holdout4/one-letter.json")
    assert not _ignored("evals/results/pending/2026-12-08-claude-sonnet-5-holdout4.json")
