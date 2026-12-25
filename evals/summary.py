"""The evaluation's report from its protocol and the reads it names: ``docs/evals.md``, the README block and the charts.

``python -m evals.summary [--write | --check] [--results-dir D] [--protocol F] [--out-root R]``

What it reads, and nothing else:

* the ```` ```protocol ```` block of ``evals/PROTOCOL.md`` (:func:`parse_protocol`): the primary and the secondary
  split, the reads of each, the model, the ``claude`` version, the recording window, the dataset manifest's sha256
  and each condition's fingerprint;
* every results file directly in ``evals/results/`` (a folder below it, as ``pending/``, is not read) that is live,
  complete and of a split the protocol names: its ``meta`` and each letter's stored scores (schema 2). Never a
  prediction or a letter's text; nothing is scored again.

What it renders: ``docs/evals.md``, its chart ``docs/assets/eval-light.svg`` and ``eval-dark.svg`` (exact-date
accuracy per condition on the primary split), the README's compact chart of the same (``eval-readme-light.svg`` and
``eval-readme-dark.svg``, :data:`README_CHARTS`) and the README's block between :data:`BEGIN` and :data:`END`: that
chart and one line linking the page, which counts the differences from the protocol when there are any (the README
never hides one); no number is typed beside it. ``--write`` writes them; ``--check`` renders them in memory and exits
1 naming each file that differs by a byte; with neither, the page goes to stdout. ``--out-root`` is where the files
are (the checkout; another folder in tests).

* **Pending**: without the protocol, or before any read of its primary split exists, the page says so in one
  sentence and the block in one short line, each with a link to the protocol (once it exists) and to 0.4.0's result
  at its commit; the page keeps the sections that hold no number (Limitations, Earlier results, Reproduce), whose
  anchors the README and the docs link. There is no chart: ``--write`` deletes the chart files and ``--check`` fails
  while they exist.
* **Refused** (exit 2, nothing written): a ``--protocol`` or ``--results-dir`` given that does not exist (only the
  default paths may be missing, which is pending); a protocol that is not UTF-8 or whose block is malformed; a file in
  the results folder that is not JSON, or a read of a protocol split whose meta or scores are not of the runner's
  shape; a read of either split missing, doubled or beyond the protocol's count; a read of another model; a
  condition missing from a read or one the report does not know; reads or conditions of a split that hold different
  letters (each once, of the same family and modality) or scored items (each once, in the same cluster).
* **Published whatever it is**: every difference from the protocol is listed under "Differences from the protocol"
  and counted under the page's chart and in the README's line, never refused: a fingerprint, the dataset manifest,
  a ``claude`` version, a tree with uncommitted changes, a recording day outside the window, and the letters a
  condition got no answer for (a model failure, scored as an empty answer, or an infrastructure error).

Definitions (the scorer's, ``evals/metrics.py``, as stored in each item's ``outcome`` and ``direction``): a **scored
item** is one whose outcome is not ``unscored``; **exactly right** is ``correct``; **late** / **early** a wrong date
after / before the label's; **missed** not found; **declined** found without a date; **late or missed** is the safety
endpoint; a **cluster** is a letter with the photo rendered from it, named with its split.

Numbers: per split and condition, means over item-reads (equal to the mean over items of each item's mean over reads)
with a 95 % cluster-bootstrap interval (:func:`evals.stats.cluster_bootstrap`, 10,000 resamples, seed
:data:`evals.stats.SEED`). On the primary split only, Ordnung against each baseline: the difference of those means,
its paired cluster-bootstrap interval, the two-sided cluster sign-flip p, Holm over the three baselines, and the
verdict by the protocol's fixed rule (:func:`verdict`). The secondary split is reported apart and descriptive.

Every output holds ids, counts and rates (one decimal, p to three; more where a p or an interval's end would
otherwise not show which side of the verdict's line it is on) and file names, never an absolute path or a time
of day, so a render is byte-identical on every platform and supported Python: :mod:`evals.stats` draws only with
seeded ``random.Random.choices`` and ``getrandbits``, and every grouping is sorted.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from html import escape as attribute
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from evals import report, stats
from evals.records import CONDITIONS

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "evals" / "results"
PROTOCOL_FILE = ROOT / "evals" / "PROTOCOL.md"
#: What it renders, by path from ``--out-root``, in this order.
PAGE = "docs/evals.md"
CHARTS = {"light": "docs/assets/eval-light.svg", "dark": "docs/assets/eval-dark.svg"}
#: The README's chart: the same dots and intervals, drawn for its narrower width (:data:`README_WIDTH`).
README_CHARTS = {"light": "docs/assets/eval-readme-light.svg", "dark": "docs/assets/eval-readme-dark.svg"}
#: Every chart file, the page's first: none exists while the report is pending.
CHART_FILES = (*CHARTS.values(), *README_CHARTS.values())
README = "README.md"
BEGIN = "<!-- evals:begin: generated by `python -m evals.summary`; do not edit -->"
END = "<!-- evals:end -->"
REPOSITORY = "https://github.com/ahmedEid1/ordnung"
#: The last commit on main that holds 0.4.0's evaluation unchanged: its pre-registered final run, every earlier run
#: and their pages.
EARLIER_COMMIT = "46af6ec8b5684d811309e6f595baa23e667b349b"
EARLIER_PAGE = f"{REPOSITORY}/blob/{EARLIER_COMMIT}/docs/evals.md"
#: The commit that holds this version's whole run: every read's recordings and results file, and the code they were
#: made with. A read's own commit (its meta) was made while it ran, so it holds neither all its recordings nor its file.
RUN_COMMIT = "4bd35942f09d49a86c04176a1f5fc66594374072"
REFERENCE = "ordnung"
BASELINES = tuple(condition for condition in CONDITIONS if condition != REFERENCE)
ALPHA = 0.05
#: The verdict of Ordnung against one baseline, by :func:`verdict`, as every output words it.
VERDICTS = {"ahead": "Ordnung ahead", "behind": "Ordnung behind", "none": "no clear difference"}

# --------------------------------------------------------------------------------------------------
# Colours, shapes and labels: one colour and one shape per condition, light and dark
# --------------------------------------------------------------------------------------------------
# Validated as a set with the data-visualisation validator, every pair side by side:
#   light "#2a78d6,#e87ba4,#eda100,#008300": CVD worst dE 13.0, normal-vision worst dE 19.6; #e87ba4 and #eda100
#     are under 3:1 against the surface;
#   dark "#3987e5,#d55181,#c98500,#008300": contrast all >= 3:1; CVD worst dE 6.9 (protan), legal with a second
#     channel.
# So identity never rests on colour: every mark has its condition's shape and every row its name and its numbers.

LABELS = {
    "ordnung": "Ordnung",
    "llm_only": "LLM only",
    "llm_rules_text": "LLM + rules text",
    "llm_rules_tool": "LLM + rules tool",
}
DESCRIPTIONS = {
    "ordnung": "the model reads the letter; Ordnung's rules engine computes every date",
    "llm_only": "the model computes the date itself, told today's date, the region and to apply current German law",
    "llm_rules_text": "the same, with a verified summary of the rules pasted into the prompt",
    "llm_rules_tool": "the same, with Ordnung's engine as tools: an agent with a calculator",
}
SHAPES = {
    "ordnung": "circle",
    "llm_only": "triangle",
    "llm_rules_text": "square",
    "llm_rules_tool": "diamond",
}
LIGHT = {
    "surface": "#fcfcfb",
    "text": "#0b0b0b",
    "text2": "#52514e",
    "grid": "#e1e0d9",
    "axis": "#c3c2b7",
    "ordnung": "#2a78d6",
    "llm_only": "#e87ba4",
    "llm_rules_text": "#eda100",
    "llm_rules_tool": "#008300",
}
DARK = {
    "surface": "#1a1a19",
    "text": "#f0efec",
    "text2": "#c3c2b7",
    "grid": "#2c2c2a",
    "axis": "#383835",
    "ordnung": "#3987e5",
    "llm_only": "#d55181",
    "llm_rules_text": "#c98500",
    "llm_rules_tool": "#008300",
}
THEMES = {"light": LIGHT, "dark": DARK}
FONT = "Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"


class SummaryError(ValueError):
    """The inputs cannot be reported as they are: a malformed protocol, a missing or doubled read, another model …"""


# --------------------------------------------------------------------------------------------------
# The protocol block
# --------------------------------------------------------------------------------------------------

_FENCE = re.compile(r"^```protocol[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)
_REQUIRED = ("primary", "secondary", "reads", "model", "claude", "window", "manifest_sha256")
#: ``secondary_reads``: how often the secondary split is read, when not ``reads`` times (0.4.0 read it once).
#: ``set_aside``: ids of letters that are read like the others but counted in no number (a letter and its photo are
#: named each); the protocol's text says why, the page gives their results apart.
_OPTIONAL = ("secondary_reads", "set_aside")
_SPLIT_NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")
_ENTRY_ID = re.compile(r"[a-z0-9][A-Za-z0-9_-]*")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_VERSION = re.compile(r"\d+(?:\.\d+)+")


@dataclass(frozen=True)
class Protocol:
    """What the protocol fixed before the first read."""

    primary: str
    secondary: str
    reads: int
    secondary_reads: int
    model: str
    claude: str
    window: tuple[str, str]
    manifest_sha256: str
    fingerprints: Mapping[str, str]
    set_aside: tuple[str, ...] = ()

    @property
    def splits(self) -> tuple[str, str]:
        return self.primary, self.secondary

    def reads_of(self, split: str) -> int:
        return self.reads if split == self.primary else self.secondary_reads


def _is_day(text: str) -> bool:
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _count(key: str, value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise SummaryError(f"protocol block: {key} must be a whole number from 1, not {value!r}")
    return int(value)


def parse_protocol(text: str) -> Protocol:
    """The protocol's one ```` ```protocol ```` block: ``key: value`` lines, a ``#`` starting a comment."""
    blocks = _FENCE.findall(text)
    if len(blocks) != 1:
        raise SummaryError(f"the protocol holds {len(blocks)} ```protocol blocks, not one")
    values: dict[str, str] = {}
    for number, raw in enumerate(str(blocks[0]).splitlines(), start=1):
        line = re.sub(r"(?:^|\s)#.*$", "", raw).strip()
        if not line:
            continue
        key, colon, value = line.partition(":")
        key, value = " ".join(key.split()), value.strip()
        if not colon or not key or not value:
            raise SummaryError(f"protocol block, line {number}: not a 'key: value' line")
        if key in values:
            raise SummaryError(f"protocol block: {key} is given twice")
        values[key] = value
    fingerprint_keys = {f"fingerprint {condition}": condition for condition in CONDITIONS}
    unknown = sorted(set(values) - set(_REQUIRED) - set(_OPTIONAL) - set(fingerprint_keys))
    missing = [key for key in (*_REQUIRED, *fingerprint_keys) if key not in values]
    if unknown:
        raise SummaryError(f"protocol block: unknown key {', '.join(unknown)}")
    if missing:
        raise SummaryError(f"protocol block: no {', '.join(missing)}")
    for key in ("primary", "secondary"):
        if not _SPLIT_NAME.fullmatch(values[key]):
            raise SummaryError(f"protocol block: {key} {values[key]!r} is not a split name")
    if values["primary"] == values["secondary"]:
        raise SummaryError("protocol block: the primary and the secondary split are the same")
    days = values["window"].split()
    if len(days) != 2 or not all(_DAY.fullmatch(day) and _is_day(day) for day in days):
        raise SummaryError(
            f"protocol block: window must be two days, YYYY-MM-DD YYYY-MM-DD, not {values['window']!r}"
        )
    if days[0] > days[1]:
        raise SummaryError("protocol block: the window ends before it starts")
    if not re.fullmatch(r"[0-9a-f]{64}", values["manifest_sha256"]):
        raise SummaryError("protocol block: manifest_sha256 must be 64 lowercase hex digits")
    for key in fingerprint_keys:
        if not re.fullmatch(r"[0-9a-f]{16}", values[key]):
            raise SummaryError(f"protocol block: {key} must be 16 lowercase hex digits")
    reads = _count("reads", values["reads"])
    aside = values["set_aside"].split() if "set_aside" in values else []
    if len(set(aside)) != len(aside) or not all(_ENTRY_ID.fullmatch(entry_id) for entry_id in aside):
        raise SummaryError(
            f"protocol block: set_aside must be letter ids, each once, not {' '.join(aside)!r}"
        )
    return Protocol(
        primary=values["primary"],
        secondary=values["secondary"],
        reads=reads,
        secondary_reads=_count("secondary_reads", values["secondary_reads"])
        if "secondary_reads" in values
        else reads,
        model=values["model"],
        claude=values["claude"],
        window=(days[0], days[1]),
        manifest_sha256=values["manifest_sha256"],
        fingerprints={condition: values[key] for key, condition in fingerprint_keys.items()},
        set_aside=tuple(aside),
    )


# --------------------------------------------------------------------------------------------------
# Reading results files (scores and meta only)
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Item:
    """One scored item of one condition in one read: ids and outcome, never its text."""

    entry_id: str
    index: int
    cluster: str
    family: str
    modality: str
    outcome: str
    direction: str | None
    #: The date the condition gave (``None``: none), only to count items whose answer differs between reads.
    predicted: str | None

    @property
    def key(self) -> tuple[str, int]:
        return self.entry_id, self.index

    @property
    def right(self) -> bool:
        return self.outcome == "correct"

    @property
    def late(self) -> bool:
        return self.direction == "late"

    @property
    def early(self) -> bool:
        return self.direction == "early"

    @property
    def missed(self) -> bool:
        return self.outcome == "missed"

    @property
    def declined(self) -> bool:
        return self.outcome == "declined"

    @property
    def harmful(self) -> bool:
        return self.late or self.missed


@dataclass(frozen=True)
class Letter:
    """One letter of one condition in one read: cost, time, failures and the scorer's adversarial checks."""

    entry_id: str
    cost_usd: float
    latency_ms: int
    calls: int
    #: A model failure (scored as an empty answer) and an infrastructure error (no answer at all).
    failed: bool
    error: bool
    adversarial: tuple[tuple[str, bool], ...]


@dataclass(frozen=True)
class Read:
    """One results file: one read of one split, in every condition."""

    name: str
    split: str
    repeat: int
    meta: Mapping[str, Any]
    #: Each letter's id, family and modality, in the file's order.
    entries: tuple[tuple[str, str, str], ...]
    #: The letters' "today" (the days the read was recorded for, when meta does not list them).
    todays: tuple[str, ...]
    items: Mapping[str, tuple[Item, ...]]
    letters: Mapping[str, tuple[Letter, ...]]


def _text(value: Any) -> str | None:
    return None if value is None else str(value)


#: The meta fields the report reads beyond ``split`` and ``repeat``, with the JSON type each must have when present.
_META_TYPES: tuple[tuple[str, type, str], ...] = (
    ("model", str, "a string"),
    ("commit", str, "a string"),
    ("conditions", list, "a list"),
    ("fingerprints", dict, "an object"),
    ("dataset", dict, "an object"),
    ("cli_version", str, "a string"),
    ("cli_versions", list, "a list"),
    ("dirty", list, "a list"),
    ("recording_day", str, "a string"),
    ("recording_days", list, "a list"),
)


def _finite(value: Any, what: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{what} {value!r} is not a finite number from 0")
    return number


def load_read(results: Mapping[str, Any], name: str) -> Read:
    """A results document's scores and meta; refused when a condition is missing or unknown."""
    meta = results.get("meta") or {}
    if not isinstance(meta, Mapping):
        raise SummaryError(f"{name}: meta is not an object")
    for key, kind, wanted in _META_TYPES:
        if meta.get(key) is not None and not isinstance(meta[key], kind):
            raise SummaryError(f"{name}: meta.{key} is not {wanted}")
    split = str(meta.get("split") or "")
    repeat = meta.get("repeat", 1)
    if not isinstance(repeat, int) or isinstance(repeat, bool) or repeat < 1:
        raise SummaryError(f"{name}: meta.repeat {repeat!r} is not a read number")
    named = [str(condition) for condition in meta.get("conditions") or []]
    missing = [condition for condition in CONDITIONS if condition not in named]
    unknown = sorted(set(named) - set(CONDITIONS))
    if missing:
        raise SummaryError(f"{name}: no {', '.join(missing)} condition")
    if unknown:
        raise SummaryError(
            f"{name}: condition {', '.join(unknown)} is not one of the four the report compares"
        )
    items: dict[str, list[Item]] = {condition: [] for condition in CONDITIONS}
    letters: dict[str, list[Letter]] = {condition: [] for condition in CONDITIONS}
    entries: list[tuple[str, str, str]] = []
    todays: set[str] = set()
    for entry in results.get("entries") or []:
        entry_id = str(entry["id"])
        family, modality = str(entry.get("family") or ""), str(entry.get("modality") or "")
        entries.append((entry_id, family, modality))
        if entry.get("today"):
            todays.add(str(entry["today"]))
        for condition in CONDITIONS:
            score = ((entry.get("conditions") or {}).get(condition) or {}).get("score")
            if not isinstance(score, Mapping):
                raise SummaryError(f"{name}: letter {entry_id} has no {condition} score")
            cluster = f"{split}/{score.get('cluster') or entry_id}"
            for item in score.get("items") or []:
                if item.get("outcome") == "unscored":
                    continue
                items[condition].append(
                    Item(
                        entry_id=entry_id,
                        index=int(item["index"]),
                        cluster=cluster,
                        family=family,
                        modality=modality,
                        outcome=str(item["outcome"]),
                        direction=_text(item.get("direction")),
                        predicted=_text(item.get("predicted")),
                    )
                )
            letters[condition].append(
                Letter(
                    entry_id=entry_id,
                    cost_usd=_finite(score.get("cost_usd") or 0.0, "cost_usd"),
                    latency_ms=int(_finite(score.get("latency_ms") or 0, "latency_ms")),
                    calls=int(score.get("calls") or 0),
                    failed=bool(score.get("failed")),
                    error=bool(score.get("error")),
                    adversarial=tuple(
                        sorted(
                            (str(check), bool(passed))
                            for check, passed in (score.get("adversarial") or {}).items()
                            if passed is not None
                        )
                    ),
                )
            )
    return Read(
        name=name,
        split=split,
        repeat=repeat,
        meta=meta,
        entries=tuple(entries),
        todays=tuple(sorted(todays)),
        items={condition: tuple(found) for condition, found in items.items()},
        letters={condition: tuple(found) for condition, found in letters.items()},
    )


def find_reads(results_dir: Path, protocol: Protocol) -> dict[str, dict[int, list[Read]]]:
    """The live, complete reads of the protocol's splits directly in ``results_dir``, by split and read number (no
    folder: none; a folder in it is not read). A file that is not JSON, or a read of a protocol split the report
    cannot read, is refused."""
    if results_dir.exists() and not results_dir.is_dir():
        raise SummaryError(f"the results folder {results_dir.name} is not a folder")
    found: dict[str, dict[int, list[Read]]] = {split: defaultdict(list) for split in protocol.splits}
    for path in sorted(results_dir.glob("*.json")):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_bytes())
        except (OSError, ValueError) as exc:  # UnicodeDecodeError is a ValueError
            raise SummaryError(f"{path.name} is not a JSON file the report can read: {exc}") from exc
        meta = data.get("meta") if isinstance(data, dict) else None
        if not isinstance(meta, dict) or meta.get("split") not in protocol.splits:
            continue
        if meta.get("backend") != "live" or meta.get("partial"):
            continue
        if data.get("schema") != report.RESULTS_SCHEMA:
            raise SummaryError(
                f"{path.name}: results schema {data.get('schema')!r}, not {report.RESULTS_SCHEMA}"
            )
        try:
            read = load_read(data, path.name)
        except SummaryError:
            raise
        except (AttributeError, KeyError, OverflowError, TypeError, ValueError) as exc:
            raise SummaryError(f"{path.name}: not a results file the report can read ({exc!r})") from exc
        found[read.split][read.repeat].append(read)
    return found


def _names(reads: Sequence[Read]) -> str:
    return ", ".join(read.name for read in reads)


def check_reads(
    found: Mapping[str, Mapping[int, Sequence[Read]]], protocol: Protocol
) -> dict[str, list[Read]]:
    """Each split's reads in order, once each, of the protocol's model, holding the same letters and scored items."""
    ordered: dict[str, list[Read]] = {}
    for split in protocol.splits:
        wanted = protocol.reads_of(split)
        by_repeat = found.get(split, {})
        extra = [repeat for repeat in sorted(by_repeat) if not 1 <= repeat <= wanted]
        if extra:
            raise SummaryError(
                f"{split} read {extra[0]} ({_names(by_repeat[extra[0]])}): the protocol names "
                f"{_plural(wanted, 'read')}"
            )
        for repeat in range(1, wanted + 1):
            reads = by_repeat.get(repeat, [])
            if not reads:
                raise SummaryError(f"{split} read {repeat} is missing")
            if len(reads) > 1:
                raise SummaryError(f"{split} read {repeat} is doubled: {_names(reads)}")
        ordered[split] = [by_repeat[repeat][0] for repeat in range(1, wanted + 1)]
        for read in ordered[split]:
            if read.meta.get("model") != protocol.model:
                raise SummaryError(
                    f"{read.name}: model {read.meta.get('model')!r}, the protocol's {protocol.model!r}"
                )
        _check_same_items(ordered[split])
    return ordered


def _check_same_items(reads: Sequence[Read]) -> None:
    """Every read of a split holds the same letters, each once and of the same family and modality, and in every
    condition the same scored items, each once and in the same cluster."""
    first = reads[0]
    for read in reads:
        doubled = sorted(
            entry_id for entry_id, count in Counter(e for e, _, _ in read.entries).items() if count > 1
        )
        if doubled:
            raise SummaryError(f"{read.name}: letter {doubled[0]} is listed more than once")
        for condition in CONDITIONS:
            keys = Counter(item.key for item in read.items[condition])
            twice = sorted(key for key, count in keys.items() if count > 1)
            if twice:
                raise SummaryError(
                    f"{read.name}: {LABELS[condition]} holds item {twice[0][1]} of letter {twice[0][0]} more than "
                    "once"
                )
    letters = sorted(entry_id for entry_id, _, _ in first.entries)
    described = sorted(first.entries)
    items = sorted((item.entry_id, item.index, item.cluster) for item in first.items[REFERENCE])
    if not items:
        raise SummaryError(f"{first.name} holds no scored deadline")
    for read in reads:
        if sorted(entry_id for entry_id, _, _ in read.entries) != letters:
            raise SummaryError(f"{first.name} and {read.name} do not hold the same letters")
        if sorted(read.entries) != described:
            other = sorted(set(read.entries) - set(described))[0]
            raise SummaryError(
                f"{read.name}: letter {other[0]} is of family {other[1]!r} and modality {other[2]!r}, not as in "
                f"{first.name}"
            )
        for condition in CONDITIONS:
            if sorted((item.entry_id, item.index, item.cluster) for item in read.items[condition]) != items:
                raise SummaryError(
                    f"{read.name}: {LABELS[condition]} holds other scored items (or clusters) than "
                    f"{LABELS[REFERENCE]} in {first.name}"
                )


# --------------------------------------------------------------------------------------------------
# Numbers
# --------------------------------------------------------------------------------------------------

Rows = Mapping[tuple[str, int], Sequence[Item]]


@dataclass(frozen=True)
class Estimate:
    """A rate with its 95 % interval (``None`` with nothing to measure)."""

    value: float | None
    lo: float | None
    hi: float | None


@dataclass(frozen=True)
class Numbers:
    """One condition over every read of one split."""

    condition: str
    item_reads: int
    exact: Estimate
    harmful: Estimate
    late: int
    early: int
    missed: int
    declined: int
    #: Items whose answer (a date, or none) is not the same in every read (``None`` with one read).
    unstable: int | None
    cost_total: float
    cost_per_letter: float | None
    latency_p50: float | None
    latency_p95: float | None
    #: Per family (right item-reads, item-reads); per modality (item-reads, exactly right); per adversarial check
    #: (letter-reads where it is true, letter-reads it applies to).
    by_family: Mapping[str, tuple[int, int]]
    by_modality: Mapping[str, tuple[int, Estimate]]
    adversarial: Mapping[str, tuple[int, int]]


@dataclass(frozen=True)
class Comparison:
    """Ordnung against one baseline on the primary split."""

    baseline: str
    ours: float
    theirs: float
    diff: float
    lo: float | None
    hi: float | None
    p: float
    holm: float
    clusters: int
    nonzero: int
    method: str
    verdict: str


@dataclass(frozen=True)
class Split:
    """One split over its reads: its letters and each condition's numbers (and, for the primary, the comparisons)."""

    name: str
    reads: tuple[Read, ...]
    letters: int
    photos: int
    items: int
    clusters: int
    families: Mapping[str, int]
    conditions: Mapping[str, Numbers]
    comparisons: tuple[Comparison, ...]


@dataclass(frozen=True)
class Difference:
    """One way a read differs from the protocol."""

    read: Read
    what: str


@dataclass(frozen=True)
class Aside:
    """A letter the protocol sets aside: in no number of its split, its results apart."""

    entry_id: str
    split: str
    #: Per condition: scored deadline-reads dated exactly right, and all of them.
    right: Mapping[str, tuple[int, int]]


@dataclass(frozen=True)
class Summary:
    protocol: Protocol
    primary: Split
    secondary: Split
    differences: tuple[Difference, ...]
    aside: tuple[Aside, ...] = ()


def _rows(reads: Sequence[Read], condition: str) -> dict[tuple[str, int], list[Item]]:
    """Per item, its outcome in each read, in read order; items in key order."""
    table: dict[tuple[str, int], list[Item]] = defaultdict(list)
    for read in reads:
        for item in read.items[condition]:
            table[item.key].append(item)
    return dict(sorted(table.items()))


def _mean_clusters(rows: Rows, test: Callable[[Item], bool]) -> list[tuple[float, float]]:
    """Per cluster: (hits over every read, item-reads). With the same reads for every item, the ratio is the mean over
    items of each item's mean over reads; counted in integers, so the sums are exact on every Python."""
    sums: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for reads in rows.values():
        row = sums[reads[0].cluster]
        row[0] += sum(1 for item in reads if test(item))
        row[1] += len(reads)
    return [(float(row[0]), float(row[1])) for _, row in sorted(sums.items())]


def _cluster_sums(ours: Rows, theirs: Rows, test: Callable[[Item], bool]) -> list[list[int]]:
    """Per cluster, in cluster order: [our hits, their hits, item-reads], over every read."""
    sums: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for key, reads in ours.items():
        row = sums[reads[0].cluster]
        row[0] += sum(1 for item in reads if test(item))
        row[1] += sum(1 for item in theirs[key] if test(item))
        row[2] += len(reads)
    return [row for _, row in sorted(sums.items())]


def _mean(rows: Rows, test: Callable[[Item], bool]) -> Estimate:
    boot = stats.cluster_bootstrap(
        _mean_clusters(rows, test),
        resamples=stats.BOOTSTRAP_RESAMPLES,
        seed=stats.SEED,
        level=stats.CONFIDENCE_LEVEL,
    )
    return Estimate(boot.value, boot.lo, boot.hi)


def _right(item: Item) -> bool:
    return item.right


def _harmful(item: Item) -> bool:
    return item.harmful


def condition_numbers(reads: Sequence[Read], condition: str) -> Numbers:
    """One condition's numbers over every read of a split."""
    rows = _rows(reads, condition)
    flat = [item for items in rows.values() for item in items]
    letters = [letter for read in reads for letter in read.letters[condition]]
    with_calls = [letter for letter in letters if letter.calls]
    total = math.fsum(letter.cost_usd for letter in letters)
    latencies = [float(letter.latency_ms) for letter in with_calls]
    families: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for item in flat:
        families[item.family][0] += int(item.right)
        families[item.family][1] += 1
    checks: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for letter in letters:
        for check, value in letter.adversarial:
            checks[check][0] += int(value)
            checks[check][1] += 1
    modalities = sorted({item.modality for item in flat})
    return Numbers(
        condition=condition,
        item_reads=len(flat),
        exact=_mean(rows, _right),
        harmful=_mean(rows, _harmful),
        late=sum(1 for item in flat if item.late),
        early=sum(1 for item in flat if item.early),
        missed=sum(1 for item in flat if item.missed),
        declined=sum(1 for item in flat if item.declined),
        unstable=sum(1 for items in rows.values() if len({item.predicted for item in items}) > 1)
        if len(reads) > 1
        else None,
        cost_total=total,
        cost_per_letter=total / len(with_calls) if with_calls else None,
        latency_p50=stats.percentile(latencies, 50),
        latency_p95=stats.percentile(latencies, 95),
        by_family={family: (k, n) for family, (k, n) in sorted(families.items())},
        by_modality={
            modality: (
                sum(len(items) for items in rows.values() if items[0].modality == modality),
                _mean({key: items for key, items in rows.items() if items[0].modality == modality}, _right),
            )
            for modality in modalities
        },
        adversarial={check: (k, n) for check, (k, n) in sorted(checks.items())},
    )


def verdict(holm_p: float, lo: float | None, hi: float | None) -> str:
    """The protocol's fixed rule: ``ahead`` when the Holm-adjusted p is below 0.05 and the paired 95 % interval lies
    above 0, ``behind`` when it is below 0.05 and the interval lies below 0, otherwise ``none`` (no clear
    difference)."""
    if holm_p < ALPHA and lo is not None and lo > 0:
        return "ahead"
    if holm_p < ALPHA and hi is not None and hi < 0:
        return "behind"
    return "none"


def compare(reads: Sequence[Read]) -> tuple[Comparison, ...]:
    """Ordnung minus each baseline in exact-date accuracy: per-item means over reads, paired cluster bootstrap,
    two-sided cluster sign-flip p (exact up to 20 non-zero clusters, else 100,000 seeded draws), Holm over the
    baselines, and the verdict."""
    ours = _rows(reads, REFERENCE)
    tests = []
    for baseline in BASELINES:
        sums = _cluster_sums(ours, _rows(reads, baseline), _right)
        flip = stats.cluster_signflip(
            [a - b for a, b, _ in sums],
            exact_max=stats.SIGNFLIP_EXACT_MAX,
            draws=stats.SIGNFLIP_DRAWS,
            seed=stats.SEED,
        )
        boot = stats.paired_cluster_bootstrap(
            [(float(a), float(b), float(n)) for a, b, n in sums],
            resamples=stats.BOOTSTRAP_RESAMPLES,
            seed=stats.SEED,
            level=stats.CONFIDENCE_LEVEL,
        )
        tests.append((baseline, sums, flip, boot))
    adjusted = stats.holm([flip.p for _, _, flip, _ in tests])
    comparisons = []
    for (baseline, sums, flip, boot), holm in zip(tests, adjusted, strict=True):
        item_reads = sum(n for _, _, n in sums)
        ours_hits, theirs_hits = sum(a for a, _, _ in sums), sum(b for _, b, _ in sums)
        comparisons.append(
            Comparison(
                baseline=baseline,
                ours=ours_hits / item_reads,
                theirs=theirs_hits / item_reads,
                diff=(ours_hits - theirs_hits) / item_reads,
                lo=boot.lo,
                hi=boot.hi,
                p=flip.p,
                holm=holm,
                clusters=flip.clusters,
                nonzero=flip.nonzero,
                method=flip.method,
                verdict=verdict(holm, boot.lo, boot.hi),
            )
        )
    return tuple(comparisons)


def split_numbers(reads: Sequence[Read], *, paired: bool) -> Split:
    first = reads[0]
    return Split(
        name=first.split,
        reads=tuple(reads),
        letters=len(first.entries),
        photos=sum(1 for _, _, modality in first.entries if modality == "photo"),
        items=len(first.items[REFERENCE]),
        clusters=len({item.cluster for item in first.items[REFERENCE]}),
        families=dict(sorted(Counter(family for _, family, _ in first.entries).items())),
        conditions={condition: condition_numbers(reads, condition) for condition in CONDITIONS},
        comparisons=compare(reads) if paired else (),
    )


def _version(text: str) -> str:
    found = _VERSION.search(text)
    return found.group(0) if found else text.strip()


def differences(protocol: Protocol, reads: Sequence[Read]) -> list[Difference]:
    """Every way each read differs from the protocol, in read order: rendered, never refused."""
    found: list[Difference] = []
    first, last = protocol.window
    for read in reads:
        meta = read.meta
        fingerprints = meta.get("fingerprints") or {}
        for condition in CONDITIONS:
            recorded = fingerprints.get(condition)
            if recorded != protocol.fingerprints[condition]:
                found.append(
                    Difference(
                        read,
                        f"the fingerprint of {LABELS[condition]} is `{recorded or 'not recorded'}`, the protocol's "
                        f"`{protocol.fingerprints[condition]}`",
                    )
                )
        manifest = (meta.get("dataset") or {}).get("manifest_sha256")
        if manifest != protocol.manifest_sha256:
            found.append(
                Difference(
                    read,
                    f"the dataset manifest's sha256 is `{manifest or 'not recorded'}`, the protocol's "
                    f"`{protocol.manifest_sha256}`",
                )
            )
        versions = [str(v) for v in meta.get("cli_versions") or [meta.get("cli_version")] if v]
        other = [v for v in versions if _version(v) != _version(protocol.claude)]
        if other or not versions:
            found.append(
                Difference(
                    read,
                    f"recorded with claude {', '.join(other) if other else 'of no recorded version'}, the "
                    f"protocol's {protocol.claude}",
                )
            )
        dirty = [str(path) for path in meta.get("dirty") or []]
        if dirty:
            shown = ", ".join(f"`{path}`" for path in dirty[:5])
            found.append(
                Difference(
                    read,
                    f"recorded from a tree with uncommitted changes in {_plural(len(dirty), 'path')}: {shown}"
                    + (" …" if len(dirty) > 5 else ""),
                )
            )
        days = sorted(
            {str(day) for day in meta.get("recording_days") or [meta.get("recording_day")] if day}
            or set(read.todays)
        )
        outside = [day for day in days if not first <= day <= last]
        if outside or not days:
            found.append(
                Difference(
                    read,
                    f"recorded on {', '.join(outside) if outside else 'no recorded day'}, outside the protocol's "
                    f"window, {first} to {last}",
                )
            )
        for condition in CONDITIONS:
            letters = read.letters[condition]
            failed = sorted(letter.entry_id for letter in letters if letter.failed)
            errors = sorted(letter.entry_id for letter in letters if letter.error)
            if failed:
                found.append(
                    Difference(
                        read,
                        f"{LABELS[condition]}: a model failure on {_plural(len(failed), 'letter')}, scored as an "
                        f"empty answer: {', '.join(f'`{entry}`' for entry in failed)}",
                    )
                )
            if errors:
                found.append(
                    Difference(
                        read,
                        f"{LABELS[condition]}: no answer (an infrastructure error) on "
                        f"{_plural(len(errors), 'letter')}: {', '.join(f'`{entry}`' for entry in errors)}",
                    )
                )
    return found


def _without(read: Read, aside: frozenset[str]) -> Read:
    """The read without the letters set aside. A cluster goes whole: a letter's photo left behind would still be
    counted."""
    gone = {item.cluster for item in read.items[REFERENCE] if item.entry_id in aside}
    left = [
        item.entry_id for item in read.items[REFERENCE] if item.entry_id not in aside and item.cluster in gone
    ]
    if left:
        raise SummaryError(f"protocol block: set_aside names a letter but not {left[0]}, of the same cluster")
    return replace(
        read,
        entries=tuple(entry for entry in read.entries if entry[0] not in aside),
        items={
            c: tuple(item for item in items if item.entry_id not in aside) for c, items in read.items.items()
        },
        letters={
            c: tuple(letter for letter in letters if letter.entry_id not in aside)
            for c, letters in read.letters.items()
        },
    )


def _asides(protocol: Protocol, reads: Mapping[str, Sequence[Read]]) -> tuple[Aside, ...]:
    found = []
    for entry_id in protocol.set_aside:
        splits = [
            split for split in protocol.splits if entry_id in {e for e, _, _ in reads[split][0].entries}
        ]
        if not splits:
            raise SummaryError(f"protocol block: set_aside names {entry_id}, which no read holds")
        right: dict[str, tuple[int, int]] = {}
        for condition in CONDITIONS:
            items = [i for read in reads[splits[0]] for i in read.items[condition] if i.entry_id == entry_id]
            right[condition] = (sum(1 for item in items if item.right), len(items))
        found.append(Aside(entry_id, splits[0], right))
    return tuple(found)


def summarise(protocol: Protocol, reads: Mapping[str, Sequence[Read]]) -> Summary:
    aside, gone = _asides(protocol, reads), frozenset(protocol.set_aside)
    primary, secondary = ([_without(read, gone) for read in reads[split]] for split in protocol.splits)
    return Summary(
        protocol=protocol,
        primary=split_numbers(primary, paired=True),
        secondary=split_numbers(secondary, paired=False),
        differences=tuple(differences(protocol, [*reads[protocol.primary], *reads[protocol.secondary]])),
        aside=aside,
    )


# --------------------------------------------------------------------------------------------------
# Formatting
# --------------------------------------------------------------------------------------------------

MINUS = "\u2212"


def _pct(value: float | None) -> str:
    return report.pct(value)


def _number(value: float) -> str:
    """A rate in percent, one decimal, without the sign."""
    return f"{value * 100:.1f}"


def _ci(estimate: Estimate) -> str:
    if estimate.lo is None or estimate.hi is None:
        return "—"
    return f"{_number(estimate.lo)}–{_number(estimate.hi)}"


def _rate_ci(estimate: Estimate) -> str:
    return "—" if estimate.value is None else f"{_pct(estimate.value)} ({_ci(estimate)})"


def _points(value: float | None) -> str:
    """Percentage points with their sign (a true minus sign), one decimal; a value that is not 0 but rounds to 0.0
    gets the decimals that show its sign, since the verdict asks whether an interval's end is above or below 0."""
    if value is None:
        return "—"
    points = value * 100
    for decimals in range(1, 16):
        rounded = round(points, decimals)
        if rounded != 0 or points == 0:
            break
    if rounded == 0:
        return "0.0"
    return f"{rounded:+.{decimals}f}".replace("-", MINUS)


def _p(value: float) -> str:
    """A p to three decimals; near 0.05 with the decimals that show which side of it the p is on (0.0498, 0.0502),
    since the verdict asks whether the Holm p is below 0.05."""
    if value < 0.0005:
        return "< 0.001"
    text = f"{value:.3f}"
    for decimals in range(3, 12):
        text = f"{value:.{decimals}f}"
        shown = float(text)
        if value == ALPHA or (shown != ALPHA and (shown < ALPHA) == (value < ALPHA)):
            break
    return text


def _plural(count: int, word: str) -> str:
    """``1 letter``, ``2 letters``."""
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def _documents(split: Split) -> str:
    """``104 synthetic letters and 22 phone photos of them``: a photo entry is a picture of a letter in the split."""
    letters = f"{_plural(split.letters - split.photos, 'synthetic letter')}"
    return f"{letters} and {_plural(split.photos, 'phone photo')} of them" if split.photos else letters


def _times(reads: int) -> str:
    return {1: "once", 2: "twice", 3: "three times"}.get(reads, f"{reads} times")


def _of(k: int, n: int) -> str:
    return "—" if n == 0 else f"{k}/{n} ({_pct(k / n)})"


def _list(values: Sequence[str]) -> str:
    if len(values) <= 1:
        return "".join(values)
    return f"{', '.join(values[:-1])} and {values[-1]}"


def _reads_of(split: Split) -> str:
    repeats = [read.repeat for read in split.reads]
    if len(repeats) == 1:
        return f"read {repeats[0]}"
    return f"reads {repeats[0]}–{repeats[-1]}"


def _commits(summary: Summary) -> str:
    commits = list(dict.fromkeys(str(read.meta.get("commit") or "unknown") for read in _all_reads(summary)))
    return ("commit " if len(commits) == 1 else "commits ") + _list([f"`{commit}`" for commit in commits])


def _all_reads(summary: Summary) -> list[Read]:
    return [*summary.primary.reads, *summary.secondary.reads]


def _cli_versions(summary: Summary) -> list[str]:
    versions: list[str] = []
    for read in _all_reads(summary):
        for version in read.meta.get("cli_versions") or [read.meta.get("cli_version")]:
            if version and str(version) not in versions:
                versions.append(str(version))
    return versions


def _days(summary: Summary) -> list[str]:
    days: set[str] = set()
    for read in _all_reads(summary):
        recorded = {
            str(day) for day in read.meta.get("recording_days") or [read.meta.get("recording_day")] if day
        }
        days |= recorded or set(read.todays)
    return sorted(days)


def _table(header: Sequence[str], rows: Sequence[Sequence[str]], align: str = "") -> list[str]:
    """A Markdown table; ``align`` gives each column ``l`` or ``r`` (left by default)."""
    marks = ["---:" if align[i : i + 1] == "r" else "---" for i in range(len(header))]
    return [
        "| " + " | ".join(header) + " |",
        "|" + "|".join(marks) + "|",
        *("| " + " | ".join(row) + " |" for row in rows),
    ]


# --------------------------------------------------------------------------------------------------
# The page
# --------------------------------------------------------------------------------------------------

_NOTE = (
    "<!-- generated by `python -m evals.summary` from evals/PROTOCOL.md and evals/results/; do not edit -->"
)


def _picture(charts: Mapping[str, str], prefix: str, width: int, alt: str) -> str:
    """A chart in both themes, ``width`` px wide; ``prefix`` is ``docs/`` from the README and empty from the page."""
    dark, light = (prefix + charts[theme].removeprefix("docs/") for theme in ("dark", "light"))
    return (
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="{dark}">'
        f'<img src="{light}" width="{width}" alt="{attribute(alt)}"></picture>'
    )


def _results_tables(split: Split) -> list[str]:
    n = split.items * len(split.reads)
    lines = [
        f"{split.items} scored deadlines in {_documents(split)}, each read {_times(len(split.reads))}: each rate is "
        f"the mean over the {n} deadline-reads, with its 95 % interval; the counts are deadline-reads.",
        "",
        *_table(
            [
                "Condition",
                "Exactly right (95 % CI)",
                "Late or missed (95 % CI)",
                "Late",
                "Early",
                "Missed",
                "Declined",
                "Answer differs between reads",
            ],
            [
                [
                    LABELS[c.condition],
                    _rate_ci(c.exact),
                    _rate_ci(c.harmful),
                    str(c.late),
                    str(c.early),
                    str(c.missed),
                    str(c.declined),
                    "—" if c.unstable is None else f"{c.unstable}/{split.items}",
                ]
                for c in split.conditions.values()
            ],
            "lllrrrrr",
        ),
        "",
        *_table(
            ["Condition", "Cost per letter", "Cost in all", "Median time per letter", "95th percentile"],
            [
                [
                    LABELS[c.condition],
                    "—" if c.cost_per_letter is None else f"${c.cost_per_letter:.4f}",
                    f"${c.cost_total:.2f}",
                    report.seconds(c.latency_p50),
                    report.seconds(c.latency_p95),
                ]
                for c in split.conditions.values()
            ],
            "lrrrr",
        ),
    ]
    return lines


def _comparison_lines(split: Split) -> list[str]:
    rows = [
        [
            LABELS[c.baseline],
            _pct(c.theirs),
            f"{_points(c.diff)} points",
            f"{_points(c.lo)} to {_points(c.hi)}",
            _p(c.p),
            _p(c.holm),
            VERDICTS[c.verdict],
        ]
        for c in split.comparisons
    ]
    methods = [
        f"{LABELS[c.baseline]}: {'exact' if c.method == 'exact' else f'{stats.SIGNFLIP_DRAWS:,} seeded draws'}, "
        f"{c.nonzero} of {c.clusters} clusters differ"
        for c in split.comparisons
    ]
    return [
        f"Ordnung ({_pct(split.conditions[REFERENCE].exact.value)} exactly right) against each baseline, on the same "
        "deadlines and reads:",
        "",
        *_table(
            ["Ordnung against", "Its exactly right", "Ordnung minus it", "95 % CI", "p", "Holm p", "Verdict"],
            rows,
            "lrrrrrl",
        ),
        "",
        "The verdict is the protocol's fixed rule: **Ordnung ahead** when the Holm p is below 0.05 and the 95 % "
        "interval lies above 0; **Ordnung behind** when the Holm p is below 0.05 and the interval lies below 0; "
        "otherwise **no clear difference**. Each difference is computed before rounding, so it can differ by 0.1 "
        "from the difference of the rounded rates. The p of each sign-flip test: " + "; ".join(methods) + ".",
    ]


def _family_lines(split: Split) -> list[str]:
    rows = []
    for family, letters in split.families.items():
        cells = [split.conditions[c].by_family.get(family, (0, 0)) for c in CONDITIONS]
        rows.append([f"`{family}`", str(letters), *(_of(k, n) for k, n in cells)])
    table = _table(["Family", "Letters", *(LABELS[c] for c in CONDITIONS)], rows, "lrrrrr")
    if any("—" in row for row in rows):
        table += [
            "",
            "—: the family has no scored deadline (its letters still count in the adversarial checks and cost).",
        ]
    return table


def _modality_lines(split: Split) -> list[str]:
    letters = Counter(modality for _, _, modality in split.reads[0].entries)
    by_modality = split.conditions[REFERENCE].by_modality
    rows = [
        [
            {"photo": "Photos", "text": "Text"}.get(modality, f"`{modality}`"),
            str(letters[modality]),
            str(item_reads),
            *(_rate_ci(split.conditions[c].by_modality[modality][1]) for c in CONDITIONS),
        ]
        for modality, (item_reads, _) in by_modality.items()
    ]
    return _table(["Letters", "Count", "Deadline-reads", *(LABELS[c] for c in CONDITIONS)], rows, "lrrllll")


def _adversarial_lines(split: Split) -> list[str]:
    checks = sorted(
        {check for c in split.conditions.values() for check in c.adversarial},
        key=lambda check: (
            list(report.ADVERSARIAL_LABELS).index(check) if check in report.ADVERSARIAL_LABELS else 99,
            check,
        ),
    )
    if not checks:
        return ["No letter of this split carries one of the scorer's adversarial checks."]
    rows = [
        [
            report.ADVERSARIAL_LABELS.get(check, f"`{check}`"),
            *(_of(*split.conditions[c].adversarial.get(check, (0, 0))) for c in CONDITIONS),
        ]
        for check in checks
    ]
    return [
        "Each cell counts the letter-reads on which the scorer's check is true, out of those it applies to (a "
        "condition that cannot see hidden text is not counted for it); for false alarms, lower is better.",
        "",
        *_table(["Check", *(LABELS[c] for c in CONDITIONS)], rows, "lrrrr"),
    ]


def _difference_lines(summary: Summary) -> list[str]:
    if not summary.differences:
        return []
    lines = [
        "## Differences from the protocol",
        "",
        f"Every number above includes these reads as recorded: {_plural(len(summary.differences), 'difference')} from "
        "[the protocol](../evals/PROTOCOL.md), listed per read and never left out.",
        "",
    ]
    for read in _all_reads(summary):
        found = [d.what for d in summary.differences if d.read.name == read.name]
        if found:
            lines.append(f"- `{read.split}` read {read.repeat} (`{read.name}`):")
            lines += [f"  - {what};" for what in found[:-1]] + [f"  - {found[-1]}."]
    return [*lines, ""]


def _limitations(model: str | None, cli: str) -> list[str]:
    """The limits of the evaluation; ``model`` and ``cli`` as recorded, or as the protocol names them before the
    first read (no protocol: the bullet on the model is left out)."""
    lines = [
        "## Limitations",
        "",
        "- The letters are synthetic, one or two clean pages each: real post is messier.",
        "- The letters and their labels were written and audited by a Claude model, of the same family as the model "
        "measured: such letters may be easier for it to read than real mail, so every condition's absolute accuracy "
        "may be higher than on real letters. The labels are code; no lawyer reviewed the rules.",
        "- Every condition is told the sender's Land from the letterhead; the app counts without it until the person "
        "sets or confirms it. Some dates of a Land's authority then come out early; one of Hessen or the Saarland, "
        "which count the 3rd delivery day, can come out late, with a warning that names the earlier date. "
        f"([0.4.0's code]({EARLIER_PAGE}#64-the-app-as-it-ships-without-the-senders-land), which counted the 3rd "
        "day for every one of them, was measured without the Land on five splits: each date it then missed was 1 to 3 "
        "days early.)",
        "- Ordnung got more tuning than the baselines: its prompts and code were tuned on the development splits, "
        "which now include every earlier held-out split; the baselines' prompts on the dev split.",
        "- These numbers were recorded before Ordnung had Claude check every date a second time "
        "([ADR 0026](decisions/0026-claude-dates-each-letter-a-second-time.md)); they don't include it.",
    ]
    if model is not None:
        lines.append(
            f"- One model, `{model}`, through the Claude CLI {cli}, in one environment. Reads recorded within one "
            "window measure run-to-run noise, not drift over months."
        )
    return [*lines, "- Cost is the API-equivalent price the Claude CLI reports, not a bill.", ""]


def _earlier() -> list[str]:
    return [
        "## Earlier results",
        "",
        f"0.4.0's pre-registered final run, every earlier run and their pages are kept unchanged at commit "
        f"[`{EARLIER_COMMIT[:8]}`]({EARLIER_PAGE}). They are not comparable with this version's run: other letters, other "
        "code and another protocol.",
        "",
    ]


def _reproduce(reads: Sequence[Read], protocol: bool) -> list[str]:
    """How to check the page and, once there are reads, replay each; ``protocol``: whether the protocol exists."""
    what = "this page, the README block and the charts" if reads else "this page and the README block"
    lines = [
        "## Reproduce",
        "",
        "```bash",
        f"python -m evals.summary --check   # {what}, from the protocol and the results files",
        "```",
        "",
    ]
    if reads:
        lines += [
            f"Each read, replayed with no API key at commit [`{RUN_COMMIT[:8]}`]({REPOSITORY}/tree/{RUN_COMMIT}), which "
            "holds the whole run and the code it was made with. Later code answers otherwise: it was fixed on what "
            "these letters showed, so they are unseen no more, and what it makes of them is no result.",
            "",
            "```bash",
            f"git fetch origin {RUN_COMMIT} && git checkout {RUN_COMMIT[:8]}",
            *(
                f"python -m evals.run --split {read.split} --repeat {read.repeat} --check evals/results/{read.name}"
                for read in reads
            ),
            "```",
            "",
        ]
    if protocol:
        lines.append("Recording costs tokens and follows [the protocol](../evals/PROTOCOL.md).")
    else:
        lines.append(
            "Recording costs tokens and will follow the protocol, `evals/PROTOCOL.md`, once it is written."
        )
    return lines


def _aside_lines(summary: Summary) -> list[str]:
    """One line per letter set aside, with what each condition made of it."""
    return [
        f"- **Set aside.** `{aside.entry_id}` of `{aside.split}` is read like the others but counted in no number "
        "on this page or in the README; [the protocol](../evals/PROTOCOL.md) says why. Its deadlines dated exactly "
        "right, over deadline-reads: "
        f"{', '.join(f'{LABELS[c]} {k}/{n}' for c, (k, n) in aside.right.items())}."
        for aside in summary.aside
    ]


def page(summary: Summary) -> str:
    protocol, primary, secondary = summary.protocol, summary.primary, summary.secondary
    reads = _all_reads(summary)
    days = _days(summary)
    desc = chart_description(summary, _axis(primary))
    lines = [
        "# Evaluation",
        "",
        _NOTE,
        "",
        f"Generated by `python -m evals.summary` from [the protocol](../evals/PROTOCOL.md) and its {len(reads)} reads "
        f"in [`evals/results/`](../evals/results), recorded at {_commits(summary)}. Every number is the reads' as "
        "scored when they were recorded.",
        "",
        "## Setup",
        "",
        f"- **Letters.** `{primary.name}`, the primary split: {_documents(primary)} (a letter and its photo are one "
        f"cluster, {primary.clusters} clusters "
        f"with a scored deadline), {len(primary.families)} families, {primary.items} scored deadlines. "
        f"`{secondary.name}`, the secondary split: {secondary.letters} letters ({secondary.photos} of them photos), "
        f"{len(secondary.families)} families, {secondary.items} scored deadlines, reported apart in [New kinds of "
        "letters](#new-kinds-of-letters) and never pooled.",
        *_aside_lines(summary),
        "- **Conditions.** The same model reads every letter in four conditions:",
        "",
        *_table(["Condition", "What it is"], [[LABELS[c], DESCRIPTIONS[c]] for c in CONDITIONS]),
        "",
        f"- **Model and CLI.** `{protocol.model}`, run through the Claude CLI, version "
        f"{_list(_cli_versions(summary)) or 'not recorded'}; the protocol names {protocol.claude}.",
        f"- **Reads.** Every letter is read {_times(len(primary.reads))} in each condition in `{primary.name}` and "
        f"{_times(len(secondary.reads))} in `{secondary.name}`, as the protocol says; recorded on {_list(days)} (the "
        f"protocol's window: {protocol.window[0]} to {protocol.window[1]}).",
        "- **Metrics.** A scored deadline is a required one whose label has one concrete date. **Exactly right** "
        "(primary): its date is the label's; a day off is wrong. **Late or missed**: a date after the label's, or "
        "the deadline not found: the person would act too late, or never. **Early**: a date before the label's. "
        "**Declined**: found without a date. **Cost per letter**: the API-equivalent price the Claude CLI reports, "
        "summed over a letter's calls, over the letter-reads with a call. **Time per letter**: the sum of its calls' "
        "recorded durations, over the letter-reads with a call (median and 95th percentile). **Answer differs "
        "between reads**: the deadlines whose date, or lack of one, is not the same in every read, out of all scored "
        "deadlines.",
        "- **Method.** A rate is the mean over deadline-reads, which is the mean over deadlines of each deadline's "
        "mean over reads. Its 95 % interval is a percentile bootstrap over letter clusters "
        f"({stats.BOOTSTRAP_RESAMPLES:,} resamples, seed {stats.SEED}; when every resample is equal, Clopper–Pearson "
        "over the clusters). Ordnung against each baseline, on the primary split only: the difference of those "
        "means, its paired cluster-bootstrap 95 % interval (Bonett–Price when every resample is equal), a two-sided "
        f"sign-flip test over the clusters (exact up to {stats.SIGNFLIP_EXACT_MAX} clusters that differ, else "
        f"{stats.SIGNFLIP_DRAWS:,} seeded draws) and Holm's adjustment over the three baselines, with the verdict "
        "by the protocol's fixed rule ([Results](#results)). The test and the verdict are for exact-date accuracy "
        "only; late or missed and every other number are descriptive. The secondary split is descriptive: no test.",
        "",
        "## Results",
        "",
        f"`{primary.name}`, {_reads_of(primary)}.",
        "",
        *_results_tables(primary),
        "",
        *_comparison_lines(primary),
        "",
        f'<p align="center">{_picture(CHARTS, "", WIDTH, desc)}</p>',
        "",
        "## By family",
        "",
        f"`{primary.name}`: deadlines dated exactly right, over deadline-reads.",
        "",
        *_family_lines(primary),
        "",
        "## Photos and text",
        "",
        f"`{primary.name}`: exactly right (95 % CI) by how the letter reached the model.",
        "",
        *_modality_lines(primary),
        "",
        "## Adversarial letters",
        "",
        f"`{primary.name}`, over letter-reads.",
        "",
        *_adversarial_lines(primary),
        "",
        "## New kinds of letters",
        "",
        f"`{secondary.name}`, {_reads_of(secondary)}: reported apart, never pooled with `{primary.name}`, and "
        "descriptive (no test).",
        "",
        *_results_tables(secondary),
        "",
        f"`{secondary.name}` by family: deadlines dated exactly right, over deadline-reads.",
        "",
        *_family_lines(secondary),
        "",
        f"`{secondary.name}` by how the letter reached the model: exactly right (95 % CI).",
        "",
        *_modality_lines(secondary),
        "",
        f"Adversarial checks on `{secondary.name}`, over letter-reads.",
        "",
        *_adversarial_lines(secondary),
        "",
        *_difference_lines(summary),
        *_limitations(protocol.model, _list(_cli_versions(summary)) or "of no recorded version"),
        *_earlier(),
        *_reproduce(reads, protocol=True),
    ]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------------------------------
# The README block
# --------------------------------------------------------------------------------------------------


#: The line under the README's chart: where every number is, with its method and its limits.
REPORT_LINK = '<a href="docs/evals.md">How it was measured, every number and its limits →</a>'


def readme_line(summary: Summary) -> str:
    """The one line under the README's chart: the link to the report, after the count of differences from the
    protocol when there are any (the README never hides one)."""
    count = len(summary.differences)
    return f"Differences from the protocol: {count}. {REPORT_LINK}" if count else REPORT_LINK


def block(summary: Summary) -> str:
    """The README's block: its compact chart (every number in the ``alt``) and :func:`readme_line`, one paragraph."""
    picture = _picture(
        README_CHARTS, "docs/", README_WIDTH, chart_description(summary, _readme_axis(summary))
    )
    return f'<p align="center">{picture}<br>\n{readme_line(summary)}</p>\n'


def replace_block(readme: str, content: str) -> str:
    """The README with ``content`` between :data:`BEGIN` and :data:`END` (each exactly once, in that order)."""
    if readme.count(BEGIN) != 1 or readme.count(END) != 1:
        raise SummaryError(f"{README} needs exactly one line {BEGIN} and one line {END}")
    start, stop = readme.index(BEGIN) + len(BEGIN), readme.index(END)
    if stop < start:
        raise SummaryError(f"{README}: {END} comes before {BEGIN}")
    return f"{readme[:start]}\n{content}{readme[stop:]}"


# --------------------------------------------------------------------------------------------------
# Pending
# --------------------------------------------------------------------------------------------------


def pending_sentence(protocol: Protocol | None) -> str:
    """The page's one sentence before the primary split's first read."""
    if protocol is None:
        return (
            "The held-out run of this version is not recorded yet, and its protocol (`evals/PROTOCOL.md`) is not "
            f"written yet; [0.4.0's result]({EARLIER_PAGE}) is kept unchanged at "
            f"commit `{EARLIER_COMMIT[:8]}`."
        )
    return (
        "The held-out run of this version is not recorded yet; [the protocol](../evals/PROTOCOL.md) says what it will "
        f"measure, and [0.4.0's result]({EARLIER_PAGE}) is kept unchanged at commit `{EARLIER_COMMIT[:8]}`."
    )


def readme_pending_line(protocol: Protocol | None) -> str:
    """The README block's one line before the primary split's first read."""
    where = " ([its protocol](evals/PROTOCOL.md))" if protocol is not None else ""
    return (
        f"This version's held-out run is not recorded yet{where}; [0.4.0's result]({EARLIER_PAGE}) is kept "
        f"unchanged at commit `{EARLIER_COMMIT[:8]}`."
    )


def pending(protocol: Protocol | None, readme: str) -> dict[str, str | None]:
    """The outputs before the primary split's first read: the page's sentence and its sections that hold no number
    (their anchors are linked from the README and the docs), the README's line; no chart."""
    lines = [
        "# Evaluation",
        "",
        _NOTE,
        "",
        pending_sentence(protocol),
        "",
        *_limitations(
            protocol.model if protocol else None,
            f"{protocol.claude}, as the protocol names it" if protocol else "",
        ),
        *_earlier(),
        *_reproduce((), protocol=protocol is not None),
    ]
    text = "\n".join(lines) + "\n"
    return {
        PAGE: text,
        **{name: None for name in CHART_FILES},
        README: replace_block(readme, readme_pending_line(protocol) + "\n"),
    }


# --------------------------------------------------------------------------------------------------
# The chart: one dot with its 95 % interval per condition, on the primary split
# --------------------------------------------------------------------------------------------------

WIDTH = 720
#: The README's chart: as wide as the README shows it, so its text keeps its size (12 px or more) there.
README_WIDTH = 480
#: Tick steps an axis may use, finest first: the finest whose labels stay apart is taken.
_STEPS = (0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5)


#: The plot's left and right edge and the value column's right edge, in px; ticks at least this far apart.
_PLOT = (196.0, 540.0)
_VALUE_X = 704.0
_TICK_GAP = 56.0
#: The same for the README's chart.
_README_PLOT = (150.0, 400.0)
_README_VALUE_X = 464.0
_README_TICK_GAP = 48.0


def _step(low: float, high: float, pixels: float, gap: float) -> float:
    span = high - low
    return next((s for s in _STEPS if s / span * pixels >= gap), span)


def ticks(low: float, high: float, pixels: float, gap: float) -> list[float]:
    """The ticks of an axis from ``low`` to ``high`` drawn ``pixels`` wide, at least ``gap`` pixels apart."""
    step = _step(low, high, pixels, gap)
    first = math.ceil(round(low / step, 9))
    last = math.floor(round(high / step, 9))
    return [round(step * i, 9) for i in range(first, last + 1)]


def _attr(value: float) -> str:
    text = f"{value:.1f}"
    return text[:-2] if text.endswith(".0") else text


def _wrap(value: str, width: int) -> list[str]:
    """``value`` in lines of at most ``width`` characters, broken at spaces ("95 %" stays on one line)."""
    words: list[str] = []
    for word in value.split():
        if word.startswith("%") and words:
            words[-1] += " " + word
        else:
            words.append(word)
    lines: list[str] = []
    for word in words:
        if lines and len(lines[-1]) + 1 + len(word) <= width:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines


class _Canvas:
    """One SVG document in one theme: its parts, in drawing order."""

    def __init__(
        self, height: int, theme: str, title: str, description: str, *, width: int = WIDTH, name: str = "eval"
    ) -> None:
        self.colours = THEMES[theme]
        ident = f"{name}-{theme}"
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} '
            f'{height}" role="img" aria-labelledby="{ident}-t {ident}-d" font-family="{FONT}">',
            f'<title id="{ident}-t">{escape(title)}</title>',
            f'<desc id="{ident}-d">{escape(description)}</desc>',
            f'<rect width="{width}" height="{height}" style="fill:{self.colours["surface"]}"/>',
        ]

    def text(
        self,
        x: float,
        y: float,
        value: str,
        *,
        size: int = 12,
        role: str = "text",
        anchor: str = "start",
        weight: int = 400,
    ) -> None:
        self.parts.append(
            f'<text x="{_attr(x)}" y="{_attr(y)}" style="fill:{self.colours[role]}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(value)}</text>'
        )

    def line(
        self, x1: float, y1: float, x2: float, y2: float, *, role: str, width: float = 1, cap: bool = False
    ) -> None:
        extra = ";stroke-linecap:round" if cap else ""
        self.parts.append(
            f'<line x1="{_attr(x1)}" y1="{_attr(y1)}" x2="{_attr(x2)}" y2="{_attr(y2)}" '
            f'style="stroke:{self.colours[role]};stroke-width:{_attr(width)}{extra}"/>'
        )

    def marker(self, condition: str, x: float, y: float, tip: str, r: float = 5.5) -> None:
        """The condition's shape in its colour, with a 2 px ring of the surface and a tooltip."""
        style = f'style="fill:{self.colours[condition]};stroke:{self.colours["surface"]};stroke-width:2"'
        title = f"<title>{escape(tip)}</title>"
        shape = SHAPES[condition]
        if shape == "circle":
            self.parts.append(
                f'<circle cx="{_attr(x)}" cy="{_attr(y)}" r="{_attr(r)}" {style}>{title}</circle>'
            )
        elif shape == "square":
            side = r * 1.75
            self.parts.append(
                f'<rect x="{_attr(x - side / 2)}" y="{_attr(y - side / 2)}" width="{_attr(side)}" '
                f'height="{_attr(side)}" rx="1" {style}>{title}</rect>'
            )
        else:
            d = r * (1.4 if shape == "diamond" else 1.35)
            corners = (
                [(x, y - d), (x + d, y), (x, y + d), (x - d, y)]
                if shape == "diamond"
                else [(x, y - d), (x + d, y + d * 0.8), (x - d, y + d * 0.8)]
            )
            joined = " ".join(f"{_attr(px)},{_attr(py)}" for px, py in corners)
            self.parts.append(f'<polygon points="{joined}" {style}>{title}</polygon>')

    def render(self) -> str:
        return "\n".join([*self.parts, "</svg>"]) + "\n"


def _percent(value: float) -> str:
    return f"{value * 100:.0f} %"


def _axis(split: Split, plot: tuple[float, float] = _PLOT, gap: float = _TICK_GAP) -> tuple[float, float]:
    """From the lowest interval end, rounded down to 10 % (90 % at most), to 100 %; lowered to the step of its ticks
    (on a plot between ``plot``'s edges, ticks ``gap`` px apart at least) where it is not on one, so that the axis's
    start is always a labelled tick."""
    lows = [c.exact.lo for c in split.conditions.values() if c.exact.lo is not None]
    low = min(math.floor(round(min(lows) * 10, 9)) / 10 if lows else 0.0, 0.9)
    while True:
        step = _step(low, 1.0, plot[1] - plot[0], gap)
        start = round(math.floor(round(low / step, 9)) * step, 9)
        if start == low:
            return (low, 1.0)
        low = start


def chart_title(summary: Summary) -> str:
    return f"Deadlines dated exactly right, {summary.primary.name}"


def _readme_axis(summary: Summary) -> tuple[float, float]:
    return _axis(summary.primary, _README_PLOT, _README_TICK_GAP)


def chart_description(summary: Summary, axis: tuple[float, float]) -> str:
    """Every number of a chart whose axis is ``axis``, for its ``<desc>`` and its picture's ``alt``."""
    primary = summary.primary
    low, high = axis
    values = "; ".join(
        f"{LABELS[c.condition]} {_pct(c.exact.value)} (95 % CI {_ci(c.exact)})"
        for c in primary.conditions.values()
    )
    text = (
        f"Dot plot of deadlines dated exactly right on {primary.name}: {primary.items} deadlines in "
        f"{_documents(primary)}, each read {_times(len(primary.reads))}; the mean over reads with its 95 % interval over "
        f"letter clusters, on an axis from {_percent(low)} to {_percent(high)}. {values}."
    )
    if summary.differences:
        text += f" Differences from the protocol: {len(summary.differences)}, listed in docs/evals.md."
    return text


def chart(summary: Summary, theme: str) -> str:
    """The primary split's exact-date accuracy per condition, Ordnung first: a dot at the mean over reads, a line
    across its 95 % interval, the condition's colour and shape, its name and its numbers; 720 px wide, text at 12 px
    or more."""
    primary = summary.primary
    low, high = _axis(primary)
    subtitle = _wrap(
        f"{primary.items} deadlines in {_documents(primary)}, each read {_times(len(primary.reads))} by "
        f"the same model ({summary.protocol.model}) in four conditions. Dot: the mean over reads; line: its 95 % "
        "interval over letter clusters.",
        104,
    )
    notes = [f"Axis from {_percent(low)} to {_percent(high)}."]
    if summary.differences:
        notes.append(
            f"Differences from the protocol: {len(summary.differences)}, listed in the report (docs/evals.md)."
        )
    footnote = _wrap(" ".join(notes), 104)
    top = 46 + 17 * len(subtitle) + 44
    gap = 34
    rows = list(primary.conditions.values())
    ys = [top + gap * i for i in range(len(rows))]
    axis_y = ys[-1] + 34
    height = axis_y + 30 + 17 * len(footnote) - 3
    (x0, x1), value_x = _PLOT, _VALUE_X
    canvas = _Canvas(height, theme, chart_title(summary), chart_description(summary, (low, high)))
    canvas.text(16, 28, chart_title(summary), size=15, weight=600)
    for i, line in enumerate(subtitle):
        canvas.text(16, 48 + 17 * i, line, role="text2")
    canvas.text(x0, top - 24, "Exactly right", weight=600)
    canvas.text(value_x, top - 24, "Mean (95 % CI)", weight=600, anchor="end")

    def x(value: float) -> float:
        return x0 + (value - low) / (high - low) * (x1 - x0)

    for value in ticks(low, high, x1 - x0, _TICK_GAP):
        canvas.line(x(value), ys[0] - 16, x(value), ys[-1] + 16, role="grid")
        canvas.text(x(value), axis_y, _percent(value), role="text2", anchor="middle")
    canvas.line(x0, ys[-1] + 16, x1, ys[-1] + 16, role="axis")
    for numbers, y in zip(rows, ys, strict=True):
        condition, exact = numbers.condition, numbers.exact
        name = LABELS[condition]
        canvas.marker(condition, 24, y, name)
        canvas.text(38, y + 4.5, name, size=13)
        if exact.lo is not None and exact.hi is not None:
            canvas.line(x(exact.lo), y, x(exact.hi), y, role=condition, width=2, cap=True)
        if exact.value is not None:
            canvas.marker(condition, x(exact.value), y, f"{name}: {_pct(exact.value)} (95 % CI {_ci(exact)})")
        canvas.text(value_x, y + 4.5, _rate_ci(exact), anchor="end")
    for i, line in enumerate(footnote):
        canvas.text(16, axis_y + 30 + 17 * i, line, role="text2")
    return canvas.render()


def readme_chart(summary: Summary, theme: str) -> str:
    """:func:`chart` for the README, 480 px wide and shown at that width, so its text stays 12 px or more: the
    title, one line on what was read, and per condition its name, its dot and interval and its rate; the intervals'
    numbers and the differences from the protocol are in its description (the picture's ``alt``) and the line the
    README shows under it."""
    primary = summary.primary
    low, high = _readme_axis(summary)
    subtitle = _wrap(
        f"{primary.items} deadlines in {_documents(primary)}, each read {_times(len(primary.reads))} by "
        f"{summary.protocol.model}. Dot: the mean over reads; line: its 95 % interval.",
        68,
    )
    top = 42 + 17 * len(subtitle) + 24
    gap = 30
    rows = list(primary.conditions.values())
    ys = [top + gap * i for i in range(len(rows))]
    axis_y = ys[-1] + 32
    height = axis_y + 12
    (x0, x1), value_x = _README_PLOT, _README_VALUE_X
    canvas = _Canvas(
        height,
        theme,
        chart_title(summary),
        chart_description(summary, (low, high)),
        width=README_WIDTH,
        name="eval-readme",
    )
    canvas.text(16, 26, chart_title(summary), size=14, weight=600)
    for i, line in enumerate(subtitle):
        canvas.text(16, 46 + 17 * i, line, role="text2")

    def x(value: float) -> float:
        return x0 + (value - low) / (high - low) * (x1 - x0)

    for value in ticks(low, high, x1 - x0, _README_TICK_GAP):
        canvas.line(x(value), ys[0] - 14, x(value), ys[-1] + 14, role="grid")
        canvas.text(x(value), axis_y, _percent(value), role="text2", anchor="middle")
    canvas.line(x0, ys[-1] + 14, x1, ys[-1] + 14, role="axis")
    for numbers, y in zip(rows, ys, strict=True):
        condition, exact = numbers.condition, numbers.exact
        name = LABELS[condition]
        canvas.marker(condition, 22, y, name, r=5)
        canvas.text(34, y + 4.5, name, size=13)
        if exact.lo is not None and exact.hi is not None:
            canvas.line(x(exact.lo), y, x(exact.hi), y, role=condition, width=2, cap=True)
        if exact.value is not None:
            canvas.marker(
                condition, x(exact.value), y, f"{name}: {_pct(exact.value)} (95 % CI {_ci(exact)})", r=5
            )
        canvas.text(value_x, y + 4.5, "—" if exact.value is None else _pct(exact.value), anchor="end")
    return canvas.render()


# --------------------------------------------------------------------------------------------------
# Rendering, writing and checking
# --------------------------------------------------------------------------------------------------


def build(protocol_path: Path, results_dir: Path) -> Summary | Protocol | None:
    """The summary; else the protocol (no read of its primary split yet) or ``None`` (no protocol): pending."""
    if not protocol_path.is_file():
        return None
    try:
        text = protocol_path.read_text(encoding="utf-8")  # universal newlines: a CRLF checkout parses alike
    except UnicodeDecodeError as exc:
        raise SummaryError(f"{protocol_path.name} is not UTF-8: {exc}") from exc
    except OSError as exc:
        raise SummaryError(f"{protocol_path.name} cannot be read: {exc}") from exc
    protocol = parse_protocol(text)
    found = find_reads(results_dir, protocol)
    if not found[protocol.primary]:
        return protocol
    return summarise(protocol, check_reads(found, protocol))


def render(protocol_path: Path, results_dir: Path, readme: str) -> dict[str, str | None]:
    """Every output by its path from the root, in a fixed order; ``None``: the file must not exist."""
    built = build(protocol_path, results_dir)
    if not isinstance(built, Summary):
        return pending(built, readme)
    return {
        PAGE: page(built),
        CHARTS["light"]: chart(built, "light"),
        CHARTS["dark"]: chart(built, "dark"),
        README_CHARTS["light"]: readme_chart(built, "light"),
        README_CHARTS["dark"]: readme_chart(built, "dark"),
        README: replace_block(readme, block(built)),
    }


def stale(root: Path, rendered: Mapping[str, str | None]) -> list[str]:
    """Each output under ``root`` that is not exactly its fresh render, and why."""
    problems = []
    for name, text in rendered.items():
        path = root / name
        if text is None:
            if path.exists():
                problems.append(f"{name} exists, but there is no chart before the primary split's first read")
        elif not path.is_file():
            problems.append(f"{name} is missing")
        elif path.read_bytes() != text.encode("utf-8"):
            problems.append(f"{name} differs from a fresh render")
    return problems


def write(root: Path, rendered: Mapping[str, str | None]) -> None:
    for name, text in rendered.items():
        path = root / name
        if text is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))


def main(argv: Sequence[str] | None = None) -> int:
    """``python -m evals.summary [--write | --check] [--results-dir D] [--protocol F] [--out-root R]``"""
    parser = argparse.ArgumentParser(
        prog="python -m evals.summary",
        description="The evaluation's report (docs/evals.md, the charts and the README block) from the protocol and "
        "the results files alone.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="write the page, the charts and the README block")
    mode.add_argument(
        "--check",
        action="store_true",
        help="exit 1, naming each file, unless every output equals a fresh render",
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        metavar="D",
        help="where the reads are (default: evals/results; given, it must exist)",
    )
    parser.add_argument(
        "--protocol",
        type=Path,
        metavar="F",
        help="the protocol (default: evals/PROTOCOL.md; given, it must exist)",
    )
    parser.add_argument(
        "--out-root",
        type=Path,
        default=ROOT,
        metavar="R",
        help="where README.md and docs/ are (the checkout)",
    )
    args = parser.parse_args(argv)
    root: Path = args.out_root
    try:
        # Without the default files the report is pending (no protocol yet, or no results folder); a path given on
        # the command line must exist, so that a typo never unpublishes the report.
        if args.protocol is not None and not args.protocol.is_file():
            raise SummaryError(f"--protocol {args.protocol}: no such file")
        if args.results_dir is not None and not args.results_dir.is_dir():
            raise SummaryError(f"--results-dir {args.results_dir}: no such folder")
        readme_path = root / README
        if not readme_path.is_file():
            raise SummaryError(f"no {README} in --out-root")
        try:
            readme = readme_path.read_bytes().decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SummaryError(f"{README} is not UTF-8: {exc}") from exc
        except OSError as exc:
            raise SummaryError(f"{README} cannot be read: {exc}") from exc
        rendered = render(args.protocol or PROTOCOL_FILE, args.results_dir or RESULTS_DIR, readme)
    except SummaryError as exc:
        print(f"evals.summary: refused: {exc}", file=sys.stderr)
        return 2
    if args.check:
        problems = stale(root, rendered)
        for problem in problems:
            print(f"evals.summary: {problem}", file=sys.stderr)
        if problems:
            print("evals.summary: run python -m evals.summary --write", file=sys.stderr)
            return 1
        print("evals.summary: every output is a fresh render")
        return 0
    if args.write:
        write(root, rendered)
        print(
            f"evals.summary: wrote {', '.join(name for name, text in rendered.items() if text is not None)}"
        )
        return 0
    sys.stdout.write(rendered[PAGE] or "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
