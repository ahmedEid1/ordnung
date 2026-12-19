"""The benchmark's splits in one place: their role and their letter variants; whether their letters exist and whether
they are recorded is read from the data.

``evals/run.py`` reads this registry for ``--split`` and for the held-out rules (a held-out or final split is
recorded once, and a replay of it needs ``--results-dir``, so it never lands beside its recording). A new split is
one row here plus its letters (``evals/gen``), nothing else in the runner.

Roles (the registry lists the splits in the order they were declared):

* ``development`` — ``dev``: prompts and code were tuned on it; ``dev2``: a second development split, its letters
  read on one planned day as a final split's are (``evals/gen/final_dev2.py``);
* ``iterated`` — ``test``: the published split, re-scored as the code changed;
* ``held-out`` — ``holdout``, ``holdout2``, ``holdout3``: each written after a freeze and recorded once;
* ``final`` — ``holdout4`` and ``newkinds``: written blind after the 0.4.0 freeze for 0.4.0's final run;
  ``holdout5`` and ``newkinds2``: the next pair of the same make, written blind for a later final run
  (``evals/gen/final_h5.py``).

A role says how a split was written and recorded, and so which rules its recording keeps; it does not say what the
code was tuned on. Ordnung's prompts and code were tuned on what every recorded split showed, held-out and final ones
included: ``holdout`` to ``holdout4`` and ``newkinds`` are development material now, and only a split written and
recorded after the code it measures was frozen is held out from it.

A split may be declared before its letters exist (dev2, holdout5 and newkinds2 were), so the run that adds them adds
data only.

A split's state comes from the data, never from a constant here (each top-level ``evals/*.py`` file is in every
condition's fingerprint, so adding letters or a recording edits none of them):

* its letters exist when the manifest has entries of it (:func:`has_letters`);
* it is recorded once the request lock beside the model's recordings (``evals/recorded/<model>/requests.lock.json``)
  names a letter of it (:func:`recorded`): a live recording writes each request's entry with its cassette, naming
  the letters it was made for. A final split counts once its first read is whole: the day index beside the lock
  (``final-days.json``) holds a read-1 unit, complete or kept unanswered, for every letter of it. A read committed
  part of the way (a checkpoint) is not replayed as a recorded split until it is.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ordnung.llm.base import DEFAULT_MODEL

Role = Literal["development", "iterated", "held-out", "final"]

EVALS_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = EVALS_DIR / "dataset" / "manifest.json"
RECORDED_DIR = EVALS_DIR / "recorded"
#: The request lock beside a model's recordings (``evals/harness.py``'s ``LOCK_FILE``).
LOCK_FILE = "requests.lock.json"
#: The final splits' day index beside it (``evals/harness.py``'s ``DAY_INDEX_FILE``).
DAY_INDEX_FILE = "final-days.json"


@dataclass(frozen=True)
class Split:
    """One split of the benchmark."""

    name: str
    role: Role
    #: The letter variants written for it (``evals/gen/common.py``'s ``SPLIT_VARIANTS``); empty when its letters
    #: are not variants of the twelve families.
    variants: tuple[str, ...]

    @property
    def held_out(self) -> bool:
        """Recorded once, never tuned on, and never the published page's own run."""
        return self.role in ("held-out", "final")


REGISTRY: tuple[Split, ...] = (
    Split("dev", "development", ("A", "B")),
    Split("test", "iterated", ("C", "D")),
    Split("holdout", "held-out", ("E", "F")),
    Split("holdout2", "held-out", ("G", "H")),
    Split("holdout3", "held-out", ("I", "J")),
    Split("holdout4", "final", ("K", "L", "M", "N")),
    Split("newkinds", "final", ()),
    Split("dev2", "development", ("S", "T")),
    Split("holdout5", "final", ("O", "P", "Q", "R")),
    Split("newkinds2", "final", ()),
)

_BY_NAME = {split.name: split for split in REGISTRY}


def names() -> tuple[str, ...]:
    """Every split's name, in the order they were declared."""
    return tuple(split.name for split in REGISTRY)


def get(name: str) -> Split:
    """The split called ``name`` (``KeyError`` for an unknown one)."""
    return _BY_NAME[name]


def is_held_out(name: str) -> bool:
    """Whether ``name`` is a held-out or final split (an unknown name is not)."""
    split = _BY_NAME.get(name)
    return split is not None and split.held_out


def is_final(name: str) -> bool:
    """Whether ``name`` is one of the final run's splits (an unknown name is not)."""
    split = _BY_NAME.get(name)
    return split is not None and split.role == "final"


def has_letters(name: str, manifest: Path = MANIFEST_PATH) -> bool:
    """Whether the manifest has entries of the split ``name``."""
    entries = json.loads(manifest.read_text(encoding="utf-8")).get("entries") or []
    return any(isinstance(entry, dict) and entry.get("split") == name for entry in entries)


def lock_path(recorded_dir: Path = RECORDED_DIR, model: str = DEFAULT_MODEL) -> Path:
    """The request lock of ``model``'s recordings in ``recorded_dir`` (the model's name made a folder's, as
    ``evals/run.py``'s ``safe_name`` makes it)."""
    return recorded_dir / re.sub(r"[^A-Za-z0-9._-]+", "_", model) / LOCK_FILE


def recorded(
    recorded_dir: Path = RECORDED_DIR, *, model: str = DEFAULT_MODEL, manifest: Path = MANIFEST_PATH
) -> tuple[str, ...]:
    """The splits with a letter that ``model``'s request lock in ``recorded_dir`` names (any read), in the order they
    were declared; a letter's split is the manifest's. A final split counts only once its first read is whole: the
    day index beside the lock has a read-1 unit (complete or kept unanswered) for every letter the manifest gives
    it. No lock (a scratch folder): none."""
    path = lock_path(recorded_dir, model)
    if not path.is_file():
        return ()
    entries = json.loads(path.read_text(encoding="utf-8"))
    docs = {
        str(doc)
        for entry in (entries.values() if isinstance(entries, dict) else ())
        if isinstance(entry, dict)
        for doc in entry.get("docs") or ()
    }
    letters = [
        entry
        for entry in json.loads(manifest.read_text(encoding="utf-8")).get("entries") or []
        if isinstance(entry, dict)
    ]
    found = {entry.get("split") for entry in letters if str(entry.get("id")) in docs}
    index = path.with_name(DAY_INDEX_FILE)
    days = json.loads(index.read_text(encoding="utf-8")) if index.is_file() else {}

    def whole(name: str) -> bool:
        reads = days.get(name) if isinstance(days, dict) else None
        first = reads.get("r1") if isinstance(reads, dict) else None
        ids = {str(entry.get("id")) for entry in letters if entry.get("split") == name}
        return bool(ids) and isinstance(first, dict) and ids <= set(first)

    return tuple(name for name in names() if name in found and (not is_final(name) or whole(name)))


def is_recorded(
    name: str,
    recorded_dir: Path = RECORDED_DIR,
    *,
    model: str = DEFAULT_MODEL,
    manifest: Path = MANIFEST_PATH,
) -> bool:
    """Whether the split ``name`` is recorded in ``recorded_dir`` (:func:`recorded`)."""
    return name in recorded(recorded_dir, model=model, manifest=manifest)
