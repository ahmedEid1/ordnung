"""``python -m evals.summary``: the protocol run's report, from synthetic results files.

The synthetic world: the primary split ``alpha`` and the secondary ``beta``, each read three times in the four
conditions. ``alpha`` has six letters with seven scored deadlines (L6 is the photo of L5, so they are one cluster) and
one item the scorer leaves unscored; its outcomes are set by hand (:func:`outcome`), so every rate, count and test
below is counted by hand. A results file holds what the runner writes (schema 2): meta, and per letter and condition
a prediction and a score. The predictions, the items' titles and the expected dates carry :data:`SECRET` and dates the
report must never show.

One temporary test, :func:`test_reproduces_040_numbers`, reads 0.4.0's real reads and checks that the report gives
the numbers 0.4.0 published; it is deleted with the 0.4.0 machinery and its results files.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from evals import summary
from evals.records import CONDITIONS

ROOT = Path(__file__).resolve().parents[1]
MODEL = "model-under-test"
CLI = "9.9.9 (Claude Code)"
DAY = "2030-01-02"
WINDOW = "2030-01-01 2030-01-08"
MANIFEST = "ab" * 32
FINGERPRINTS: dict[str, str] = {condition: f"{i:016x}" for i, condition in enumerate(CONDITIONS, start=1)}
#: A letter's text and an item's title: never in any output.
SECRET = "Sehr geehrte Frau Muster, bitte zahlen Sie"
TRUE_DATE, LATE_DATE, EARLY_DATE = "2030-03-10", "2030-03-12", "2030-03-08"
README = (
    "# Project\n\nIntro.\n\n## Evaluation\n\n"
    f"{summary.BEGIN}\nwhatever was here before\n{summary.END}\n\n## Next\n\nKept as it is.\n"
)

#: (letter, cluster, scored items, modality, family)
Letters = Sequence[tuple[str, str, int, str, str]]
LETTERS: Letters = (
    ("L1", "L1", 1, "text", "fam_a"),
    ("L2", "L2", 2, "text", "fam_a"),
    ("L3", "L3", 1, "text", "fam_b"),
    ("L4", "L4", 1, "text", "fam_b"),
    ("L5", "L5", 1, "text", "fam_c"),
    ("L6", "L5", 1, "photo", "fam_c"),
)
NEW_LETTERS: Letters = (("N1", "N1", 1, "text", "new_a"), ("N2", "N2", 1, "text", "new_b"))
Outcome = Callable[[str, int, str, int], str]


def outcome(condition: str, read: int, letter: str, index: int) -> str:
    """By hand: Ordnung is late on L3 in read 2; LLM only is early on L1 in every read, misses L2's first deadline in
    every read and is late on L4 in read 1; LLM + rules tool finds L5's deadline without a date in read 3; LLM + rules
    text is always right."""
    if condition == "ordnung" and letter == "L3" and read == 2:
        return "late"
    if condition == "llm_only":
        if letter == "L1":
            return "early"
        if letter == "L2" and index == 0:
            return "missed"
        if letter == "L4" and read == 1:
            return "late"
    if condition == "llm_rules_tool" and letter == "L5" and read == 3:
        return "declined"
    return "right"


def new_outcome(condition: str, read: int, letter: str, index: int) -> str:
    """``beta``: LLM only is late on N2 in every read; everything else is right."""
    return "late" if condition == "llm_only" and letter == "N2" else "right"


def _item(index: int, kind: str) -> dict[str, Any]:
    predicted = {"right": TRUE_DATE, "late": LATE_DATE, "early": EARLY_DATE}.get(kind)
    return {
        "index": index,
        "required": kind != "unscored",
        "kind": "deadline",
        "title": SECRET,
        "expected": TRUE_DATE,
        "matched": kind not in ("missed", "unscored"),
        "predicted": predicted,
        "outcome": {"right": "correct", "late": "wrong", "early": "wrong"}.get(kind, kind),
        "direction": kind if kind in ("late", "early") else None,
        "days_off": {"late": 2, "early": -2}.get(kind),
        "flagged": False,
        "confidence": "high",
    }


def results_file(
    split: str,
    read: int,
    *,
    letters: Letters = LETTERS,
    outcome_of: Outcome = outcome,
    model: str = MODEL,
    conditions: Sequence[str] = CONDITIONS,
    meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """One read as the runner writes it (schema 2): the protocol's frozen inputs in meta, and per letter and condition
    the prediction (with the letter's text) and its score."""
    entries = []
    for number, (letter, cluster, count, modality, family) in enumerate(letters):
        by_condition = {}
        for position, condition in enumerate(conditions):
            items = [_item(index, outcome_of(condition, read, letter, index)) for index in range(count)]
            if letter == "L1":
                items.append(_item(9, "unscored"))
            by_condition[condition] = {
                "prediction": {"summary": SECRET, "items": [{"title": SECRET, "quote": SECRET}]},
                "score": {
                    "entry_id": f"{split}-{letter}",
                    "cluster": f"{split}-{cluster}",
                    "items": items,
                    "false_positives": 0,
                    "cost_usd": 0.01 * (1 + position),
                    "latency_ms": 1000 * read + 100 * number,
                    "calls": 1,
                    "failed": None,
                    "error": None,
                    "adversarial": {
                        "scam_flagged": condition != "llm_only",
                        "hidden_text_detected": True if condition == "ordnung" else None,
                    }
                    if letter == "L4"
                    else {},
                },
            }
        entries.append(
            {
                "id": f"{split}-{letter}",
                "family": family,
                "variant": "K",
                "modality": modality,
                "today": DAY,
                "region": "NW",
                "expected": {"items": [{"title": SECRET, "date": TRUE_DATE}]},
                "conditions": by_condition,
            }
        )
    data_meta: dict[str, Any] = {
        "date": DAY,
        "model": model,
        "split": split,
        "repeat": read,
        "conditions": list(conditions),
        "backend": "live",
        "partial": False,
        "fingerprints": dict(FINGERPRINTS),
        "dataset": {"name": "synthetic", "version": 1, "manifest_sha256": MANIFEST},
        "commit": f"c0ffee{read}{len(split)}",
        "dirty": [],
        "cli_version": CLI,
        "cli_versions": [CLI],
        "recording_days": [DAY],
    }
    data_meta.update(meta or {})
    return {
        "schema": 2,
        "meta": data_meta,
        "metrics": {},
        "comparisons": {},
        "gallery": [],
        "entries": entries,
    }


def protocol_text(changes: Mapping[str, str | None] | None = None) -> str:
    """PROTOCOL.md with its block (``changes`` sets a key, or drops it with ``None``) and prose around it."""
    fields: dict[str, str | None] = {
        "primary": "alpha",
        "secondary": "beta",
        "reads": "3",
        "model": MODEL,
        "claude": CLI,
        "window": WINDOW,
        "manifest_sha256": MANIFEST,
        **{f"fingerprint {condition}": value for condition, value in FINGERPRINTS.items()},
    }
    fields.update(changes or {})
    body = "\n".join(f"{key}: {value}" for key, value in fields.items() if value is not None)
    return (
        "# Protocol\n\nWhat is measured, in prose.\n\n```bash\npython -m evals.run --split alpha\n```\n\n"
        f"```protocol\n{body}\n```\n\n## Changes after recording\n\n- none yet\n"
    )


class World:
    """A protocol, its results folder and a checkout root holding a README with the markers."""

    def __init__(self, tmp_path: Path) -> None:
        self.results = tmp_path / "results"
        self.results.mkdir()
        self.root = tmp_path / "root"
        self.root.mkdir()
        (self.root / "README.md").write_text(README, encoding="utf-8")
        self.protocol = tmp_path / "PROTOCOL.md"

    def write_protocol(self, changes: Mapping[str, str | None] | None = None) -> None:
        self.protocol.write_text(protocol_text(changes), encoding="utf-8")

    def path(self, split: str, read: int) -> Path:
        return self.results / f"2030-01-02-model-{split}-r{read}.json"

    def add(self, split: str, read: int, *, name: str | None = None, **kwargs: Any) -> Path:
        path = self.results / name if name else self.path(split, read)
        path.write_text(json.dumps(results_file(split, read, **kwargs)), encoding="utf-8")
        return path

    def edit(self, split: str, read: int, change: Callable[[dict[str, Any]], None]) -> None:
        path = self.path(split, read)
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")

    def standard(self, reads: int = 3) -> World:
        self.write_protocol({"reads": str(reads)})
        for read in range(1, reads + 1):
            self.add("alpha", read)
            self.add("beta", read, letters=NEW_LETTERS, outcome_of=new_outcome)
        return self

    def main(self, *args: str, paths: bool = True) -> int:
        """``python -m evals.summary`` on this world; ``paths=False`` leaves the protocol and the results folder to
        the defaults (which a test points at this world's)."""
        given = ["--results-dir", str(self.results), "--protocol", str(self.protocol)] if paths else []
        return summary.main([*args, *given, "--out-root", str(self.root)])

    def build(self) -> summary.Summary:
        built = summary.build(self.protocol, self.results)
        assert isinstance(built, summary.Summary)
        return built

    def render(self) -> dict[str, str | None]:
        return summary.render(
            self.protocol, self.results, (self.root / "README.md").read_text(encoding="utf-8")
        )


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path).standard()


def _section(page: str, heading: str) -> str:
    start = page.index(f"\n## {heading}\n")
    end = page.find("\n## ", start + 1)
    return page[start : end if end >= 0 else len(page)]


def _block(readme: str) -> str:
    return readme[readme.index(summary.BEGIN) + len(summary.BEGIN) : readme.index(summary.END)]


def _paragraph(readme: str) -> str:
    (paragraph,) = [line for line in _block(readme).splitlines() if line.startswith("On ")]
    return paragraph


def _words(paragraph: str) -> int:
    """Words as :func:`evals.summary.paragraph` counts them: the link's text, not its target; a token with a letter
    or a digit ("%" and "→" are not words)."""
    visible = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", paragraph)
    return sum(1 for token in visible.split() if re.search(r"\w", token))


def _headings(page: str) -> list[str]:
    return [line for line in page.splitlines() if line.startswith("## ")]


def _anchors(page: str) -> set[str]:
    """The anchors GitHub gives the page's headings (as tests/test_docs_index does)."""
    return {
        re.sub(r"[^\w\- ]", "", line.lstrip("#").strip().lower()).replace(" ", "-")
        for line in page.splitlines()
        if re.match(r"#{1,6} ", line)
    }


# --------------------------------------------------------------------------------------------------
# The protocol block
# --------------------------------------------------------------------------------------------------


def test_the_protocol_block_parses_with_comments_and_prose_after_it() -> None:
    text = protocol_text(
        {"fingerprint ordnung": f"{FINGERPRINTS['ordnung']}   # python -c 'from evals.conditions import …'"}
    )
    protocol = summary.parse_protocol(text + "\nMore prose after the block.\n")
    assert protocol == summary.Protocol(
        primary="alpha",
        secondary="beta",
        reads=3,
        secondary_reads=3,
        model=MODEL,
        claude=CLI,
        window=("2030-01-01", "2030-01-08"),
        manifest_sha256=MANIFEST,
        fingerprints=FINGERPRINTS,
    )
    assert summary.parse_protocol(protocol_text({"secondary_reads": "1"})).secondary_reads == 1


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("# Protocol\n\nNo block.\n", "0 ```protocol blocks"),
        (protocol_text() + protocol_text(), "2 ```protocol blocks"),
        (protocol_text({"seed": "1"}), "unknown key seed"),
        (protocol_text({"fingerprint llm_only": None}), "no fingerprint llm_only"),
        (protocol_text({"window": "2030-01-08 2030-01-01"}), "ends before it starts"),
        (protocol_text({"window": "2030-02-30 2030-03-01"}), "window must be two days"),
        (protocol_text({"manifest_sha256": "abc"}), "manifest_sha256"),
        (protocol_text({"reads": "0"}), "reads must be a whole number"),
        (protocol_text({"secondary": "alpha"}), "are the same"),
        (protocol_text({"fingerprint ordnung": "XYZ"}), "fingerprint ordnung must be 16"),
        (protocol_text().replace("reads: 3", "reads: 3\nreads: 2"), "reads is given twice"),
    ],
)
def test_a_malformed_protocol_block_is_refused(
    tmp_path: Path, text: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(summary.SummaryError, match=re.escape(message)):
        summary.parse_protocol(text)
    world = World(tmp_path)
    world.protocol.write_text(text, encoding="utf-8")
    assert world.main("--write") == 2
    assert message in capsys.readouterr().err
    assert not (world.root / summary.PAGE).exists()


def test_a_protocol_with_crlf_line_ends_reads_as_the_same(tmp_path: Path) -> None:
    world = World(tmp_path).standard()
    lf = world.render()
    world.protocol.write_bytes(protocol_text().replace("\n", "\r\n").encode("utf-8"))
    assert world.render() == lf


# --------------------------------------------------------------------------------------------------
# Pending
# --------------------------------------------------------------------------------------------------


#: The sections a pending page carries: none holds a number, and the README and the docs link their anchors.
PENDING_HEADINGS = ["## Limitations", "## Earlier results", "## Reproduce"]


def test_pending_without_a_protocol(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No protocol at the default path: one sentence, no link to a protocol that does not exist, 0.4.0's result at
    its tag, the sections without numbers, no chart (a committed chart is deleted, and --check fails while one
    exists)."""
    world = World(tmp_path)
    world.add("alpha", 1)
    monkeypatch.setattr(summary, "PROTOCOL_FILE", world.protocol)
    monkeypatch.setattr(summary, "RESULTS_DIR", world.results)
    for name in summary.CHARTS.values():
        (world.root / name).parent.mkdir(parents=True, exist_ok=True)
        (world.root / name).write_text("<svg/>", encoding="utf-8")
    assert world.main("--write", paths=False) == 0
    page = (world.root / summary.PAGE).read_text(encoding="utf-8")
    readme = (world.root / "README.md").read_text(encoding="utf-8")
    for text in (page, _block(readme)):
        assert "not recorded yet" in text and "is not written yet" in text
        assert "PROTOCOL.md)" not in text
        assert f"]({summary.EARLIER_PAGE})" in text
    assert page.startswith("# Evaluation\n") and _headings(page) == PENDING_HEADINGS
    assert {"limitations", "earlier-results", "reproduce"} <= _anchors(page)
    assert (
        "One model" not in page
        and "will follow the protocol, `evals/PROTOCOL.md`, once it is written" in page
    )
    assert "%" not in page and "--check evals/results" not in page
    assert readme.startswith("# Project\n") and readme.endswith("## Next\n\nKept as it is.\n")
    assert not any((world.root / name).exists() for name in summary.CHARTS.values())
    assert world.main("--check", paths=False) == 0
    (world.root / summary.CHARTS["dark"]).write_text("<svg/>", encoding="utf-8")
    capsys.readouterr()
    assert world.main("--check", paths=False) == 1
    assert summary.CHARTS["dark"] in capsys.readouterr().err


def test_pending_before_the_primary_splits_first_read(tmp_path: Path) -> None:
    """A protocol, and only reads of the secondary split (or of a split it does not name): pending, with a link to
    the protocol from the page and from the README, and the model the protocol names under Limitations."""
    world = World(tmp_path)
    world.write_protocol()
    world.add("beta", 1, letters=NEW_LETTERS)
    world.add("gamma", 1)
    assert world.main("--write") == 0
    page = (world.root / summary.PAGE).read_text(encoding="utf-8")
    block = _block((world.root / "README.md").read_text(encoding="utf-8"))
    assert "[the protocol](../evals/PROTOCOL.md) says what it will measure" in page
    assert "[the protocol](evals/PROTOCOL.md) says what it will measure" in block
    assert _headings(page) == PENDING_HEADINGS
    assert f"- One model, `{MODEL}`, through the Claude CLI {CLI}, as the protocol names it," in page
    assert "follows [the protocol](../evals/PROTOCOL.md)" in page
    assert "<picture>" not in page + block
    assert world.main("--check") == 0


def test_pending_when_the_default_results_folder_does_not_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A checkout without evals/results (the old results deleted, no read recorded yet) is pending, not refused."""
    world = World(tmp_path)
    world.write_protocol()
    monkeypatch.setattr(summary, "PROTOCOL_FILE", world.protocol)
    monkeypatch.setattr(summary, "RESULTS_DIR", tmp_path / "no-results")
    assert world.main("--write", paths=False) == 0
    assert "not recorded yet" in (world.root / summary.PAGE).read_text(encoding="utf-8")


# --------------------------------------------------------------------------------------------------
# Refusals: structural problems are never published
# --------------------------------------------------------------------------------------------------


def _drop_score(data: dict[str, Any]) -> None:
    del data["entries"][2]["conditions"]["llm_rules_text"]["score"]


def _unscored_for_llm_only(condition: str, read: int, letter: str, index: int) -> str:
    return (
        "unscored" if condition == "llm_only" and letter == "L3" else outcome(condition, read, letter, index)
    )


def _score(data: dict[str, Any], letter: int, condition: str = "ordnung") -> dict[str, Any]:
    score: dict[str, Any] = data["entries"][letter]["conditions"][condition]["score"]
    return score


def _set_score(
    letter: int, field: str, value: Any, condition: str = "ordnung"
) -> Callable[[dict[str, Any]], None]:
    return lambda data: _score(data, letter, condition).__setitem__(field, value)


def _letter_twice(data: dict[str, Any]) -> None:
    data["entries"].append(json.loads(json.dumps(data["entries"][0])))


def _item_twice(data: dict[str, Any]) -> None:
    items = _score(data, 2, "llm_only")["items"]
    items.append(dict(items[0]))


REFUSALS: dict[str, tuple[Callable[[World], object], str]] = {
    "a read missing": (lambda w: w.path("alpha", 2).unlink(), "alpha read 2 is missing"),
    "a secondary read missing": (lambda w: w.path("beta", 3).unlink(), "beta read 3 is missing"),
    "a read doubled": (lambda w: w.add("alpha", 2, name="another-alpha-r2.json"), "alpha read 2 is doubled"),
    "a read beyond the protocol": (lambda w: w.add("alpha", 4), "alpha read 4"),
    "another model": (lambda w: w.add("alpha", 3, model="another-model"), "model 'another-model'"),
    "a condition missing": (
        lambda w: w.add("alpha", 1, conditions=CONDITIONS[:3]),
        "no llm_rules_tool condition",
    ),
    "a condition the report does not know": (
        lambda w: w.add("alpha", 1, conditions=(*CONDITIONS, "llm_twice")),
        "condition llm_twice is not one of the four",
    ),
    "a letter without a condition's score": (
        lambda w: w.edit("alpha", 1, _drop_score),
        "letter alpha-L3 has no llm_rules_text score",
    ),
    "other letters in a read": (
        lambda w: w.add("alpha", 2, letters=LETTERS[:5]),
        "do not hold the same letters",
    ),
    "other scored items in a condition": (
        lambda w: w.add("alpha", 2, outcome_of=_unscored_for_llm_only),
        "LLM only holds other scored items",
    ),
    "a read without a scored deadline": (
        lambda w: w.add("alpha", 1, outcome_of=lambda c, r, letter, i: "unscored"),
        "holds no scored deadline",
    ),
    "another results schema": (
        lambda w: w.edit("alpha", 1, lambda data: data.update(schema=1)),
        "results schema 1",
    ),
    "a letter listed twice in a read": (
        lambda w: w.edit("alpha", 1, _letter_twice),
        "2030-01-02-model-alpha-r1.json: letter alpha-L1 is listed more than once",
    ),
    "an item listed twice in a condition": (
        lambda w: w.edit("alpha", 3, _item_twice),
        "2030-01-02-model-alpha-r3.json: LLM only holds item 0 of letter alpha-L3 more than once",
    ),
    "a letter of another family in another read": (
        lambda w: w.edit("alpha", 2, lambda data: data["entries"][0].update(family="fam_z")),
        "2030-01-02-model-alpha-r2.json: letter alpha-L1 is of family 'fam_z' and modality 'text', not as in",
    ),
    "a letter in another cluster in one condition": (
        lambda w: w.edit("alpha", 1, _set_score(5, "cluster", "alpha-ZZ", "llm_only")),
        "LLM only holds other scored items (or clusters) than Ordnung",
    ),
    "a file in the results folder that is not JSON": (
        lambda w: (w.results / "._2030-01-02-model-alpha-r1.json").write_bytes(b"\x00\x05\x16\x07Mac OS X"),
        "._2030-01-02-model-alpha-r1.json is not a JSON file the report can read",
    ),
    "a meta field of another type": (
        lambda w: w.edit("alpha", 1, lambda data: data["meta"].update(dataset="synthetic")),
        "2030-01-02-model-alpha-r1.json: meta.dataset is not an object",
    ),
    "a list of items that holds a string": (
        lambda w: w.edit("alpha", 1, lambda data: _score(data, 0)["items"].append("x")),
        "2030-01-02-model-alpha-r1.json: not a results file the report can read (AttributeError",
    ),
    "adversarial checks given as a list": (
        lambda w: w.edit("alpha", 1, _set_score(3, "adversarial", ["scam_flagged"])),
        "2030-01-02-model-alpha-r1.json: not a results file the report can read (AttributeError",
    ),
    "a time that is not finite": (
        lambda w: w.edit("alpha", 1, _set_score(0, "latency_ms", float("inf"))),
        "latency_ms inf is not a finite number from 0",
    ),
    "a cost that is not a number": (
        lambda w: w.edit("alpha", 1, _set_score(0, "cost_usd", float("nan"))),
        "cost_usd nan is not a finite number from 0",
    ),
    "a protocol that is not UTF-8": (
        lambda w: w.protocol.write_bytes(w.protocol.read_bytes() + b"caf\xe9\n"),
        "PROTOCOL.md is not UTF-8",
    ),
}


@pytest.mark.parametrize("case", list(REFUSALS))
def test_a_structural_problem_is_refused_and_nothing_is_written(
    world: World, case: str, capsys: pytest.CaptureFixture[str]
) -> None:
    change, message = REFUSALS[case]
    change(world)
    assert world.main("--write") == 2
    err = capsys.readouterr().err
    assert "refused" in err and message in err
    assert not (world.root / summary.PAGE).exists()
    assert (world.root / "README.md").read_text(encoding="utf-8") == README


def test_a_malformed_read_is_refused_by_check_too(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    """Exit 2 (refused), not 1 (an output is stale), and no traceback: the file is named."""
    assert world.main("--write") == 0
    world.edit("alpha", 1, lambda data: data["meta"].update(fingerprints=[]))
    capsys.readouterr()
    assert world.main("--check") == 2
    assert capsys.readouterr().err == (
        "evals.summary: refused: 2030-01-02-model-alpha-r1.json: meta.fingerprints is not an object\n"
    )


@pytest.mark.parametrize("option", ["--protocol", "--results-dir"])
@pytest.mark.parametrize("problem", ["missing", "of the other kind"])
def test_a_path_given_that_does_not_exist_is_refused_and_nothing_is_unpublished(
    world: World, option: str, problem: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """A typo in --protocol or --results-dir never turns the report into the pending page or deletes the chart."""
    assert world.main("--write") == 0
    before = {name: (world.root / name).read_bytes() for name in world.render()}
    wrong = world.results.parent / ("PROTCOL.md" if option == "--protocol" else "resluts")
    if problem == "of the other kind":
        wrong = world.results if option == "--protocol" else world.protocol
    given = {"--protocol": str(world.protocol), "--results-dir": str(world.results), option: str(wrong)}
    for mode in ("--write", "--check"):
        capsys.readouterr()
        args = [mode, *(part for pair in given.items() for part in pair), "--out-root", str(world.root)]
        assert summary.main(args) == 2
        assert f"refused: {option} {wrong}: no such" in capsys.readouterr().err
    assert {name: (world.root / name).read_bytes() for name in before} == before


def test_replays_partial_runs_and_reads_in_a_folder_below_are_not_reads(world: World) -> None:
    world.add("alpha", 1, name="2030-01-02-model-alpha-replay.json", meta={"backend": "replay"})
    world.add("alpha", 2, name="2030-01-02-model-alpha-partial.json", meta={"partial": True})
    (world.results / "pending").mkdir()
    world.add("alpha", 3, name="pending/2030-01-02-model-alpha-r3.json")
    (world.results / "a-folder.json").mkdir()
    (world.results / "INDEX.json").write_text('{"schema": "an index"}', encoding="utf-8")
    assert len(world.build().primary.reads) == 3


# --------------------------------------------------------------------------------------------------
# Numbers, counted by hand
# --------------------------------------------------------------------------------------------------


def test_the_numbers_of_the_primary_split_counted_by_hand(world: World) -> None:
    built = world.build()
    alpha = built.primary
    assert (alpha.name, alpha.letters, alpha.photos, alpha.items, alpha.clusters) == ("alpha", 6, 1, 7, 5)
    assert alpha.families == {"fam_a": 2, "fam_b": 2, "fam_c": 2}
    expected = {  # right, late or missed, (late, early, missed, declined), items whose answer differs between reads
        "ordnung": (20, 1, (1, 0, 0, 0), 1),
        "llm_only": (14, 4, (1, 3, 3, 0), 1),
        "llm_rules_text": (21, 0, (0, 0, 0, 0), 0),
        "llm_rules_tool": (20, 0, (0, 0, 0, 1), 1),
    }
    for condition, (right, harmful, counts, unstable) in expected.items():
        numbers = alpha.conditions[condition]
        assert numbers.item_reads == 21
        assert numbers.exact.value == pytest.approx(right / 21)
        assert numbers.harmful.value == pytest.approx(harmful / 21)
        assert (numbers.late, numbers.early, numbers.missed, numbers.declined) == counts
        assert numbers.unstable == unstable
        lo, hi = numbers.exact.lo, numbers.exact.hi
        assert lo is not None and hi is not None and lo <= right / 21 <= hi
    ordnung, only, tool = (alpha.conditions[c] for c in ("ordnung", "llm_only", "llm_rules_tool"))
    assert ordnung.by_family == {"fam_a": (9, 9), "fam_b": (5, 6), "fam_c": (6, 6)}
    assert only.by_family == {"fam_a": (3, 9), "fam_b": (5, 6), "fam_c": (6, 6)}
    assert tool.by_family == {"fam_a": (9, 9), "fam_b": (6, 6), "fam_c": (5, 6)}
    assert {m: n for m, (n, _) in ordnung.by_modality.items()} == {"photo": 3, "text": 18}
    assert ordnung.by_modality["photo"][1].value == 1.0
    assert ordnung.adversarial == {"hidden_text_detected": (3, 3), "scam_flagged": (3, 3)}
    assert only.adversarial == {"scam_flagged": (0, 3)}
    assert ordnung.cost_per_letter == pytest.approx(0.01) and ordnung.cost_total == pytest.approx(0.18)
    assert tool.cost_per_letter == pytest.approx(0.04)
    assert ordnung.latency_p50 == 2250.0  # 18 letter-reads: 1000-1500, 2000-2500, 3000-3500 ms
    # Ordnung minus each baseline, per cluster over the three reads: against LLM only +3 (L1), +3 (L2), -1 (L3),
    # +1 (L4), 0 (L5 with its photo L6): 6 of the 16 sign patterns reach |6|, so p = 0.375; against the rules text
    # -1 (L3) alone, and against the tool -1 (L3) and +1 (L5): p = 1 for both. Holm: 3 × 0.375 > 1, so 1 for all.
    comparisons = {c.baseline: c for c in alpha.comparisons}
    assert list(comparisons) == list(summary.BASELINES)
    assert comparisons["llm_only"].diff == pytest.approx(6 / 21)
    assert comparisons["llm_only"].p == 0.375
    assert (comparisons["llm_only"].clusters, comparisons["llm_only"].nonzero) == (5, 4)
    assert (
        comparisons["llm_rules_text"].diff == pytest.approx(-1 / 21)
        and comparisons["llm_rules_text"].p == 1.0
    )
    assert comparisons["llm_rules_tool"].diff == 0 and comparisons["llm_rules_tool"].p == 1.0
    assert [c.holm for c in alpha.comparisons] == [1.0, 1.0, 1.0]
    assert [c.verdict for c in alpha.comparisons] == ["none", "none", "none"]
    assert all(c.method == "exact" for c in alpha.comparisons)
    assert built.differences == ()


def test_the_secondary_split_is_reported_apart_and_never_tested(world: World) -> None:
    built = world.build()
    beta = built.secondary
    assert beta.comparisons == ()
    assert (beta.letters, beta.items) == (2, 2)
    assert beta.conditions["ordnung"].exact.value == 1.0
    assert beta.conditions["llm_only"].exact.value == 0.5
    page = summary.page(built)
    results, new_kinds = _section(page, "Results"), _section(page, "New kinds of letters")
    assert "`beta`" not in results and "50.0 %" not in results
    assert "`beta`, reads 1–3" in new_kinds and "| LLM only | 50.0 % (" in new_kinds
    assert page.count("| Ordnung against |") == 1 and "Ordnung against" not in new_kinds
    assert "beta" not in summary.chart(built, "light")


def test_the_secondary_splits_photos_and_adversarial_checks_are_shown(tmp_path: Path) -> None:
    """Descriptive, as its other tables: by how the letter reached the model and per adversarial check, with its
    photos counted under Setup."""
    world = World(tmp_path)
    world.write_protocol()
    letters = (*NEW_LETTERS, ("N3", "N2", 1, "photo", "new_b"))
    for read in (1, 2, 3):
        world.add("alpha", read)
        world.add("beta", read, letters=letters, outcome_of=new_outcome)
        world.edit(
            "beta", read, _set_score(0, "adversarial", {"scam_false_alarm": read == 2}, "llm_rules_tool")
        )
    page = summary.page(world.build())
    assert "`beta`, the secondary split: 3 letters (1 of them photos), 2 families, 3 scored deadlines" in page
    new_kinds = _section(page, "New kinds of letters")
    assert "| Photos | 1 | 3 | 100.0 % (" in new_kinds and "| Text | 2 | 6 |" in new_kinds
    assert (
        "| Scam false alarms on ordinary letters (lower is better) | — | — | — | 1/3 (33.3 %) |" in new_kinds
    )


def test_every_condition_family_and_check_is_on_the_page(world: World) -> None:
    page = world.render()[summary.PAGE]
    assert page is not None
    headings = [line for line in page.splitlines() if line.startswith("## ")]
    assert headings == [
        "## Setup",
        "## Results",
        "## By family",
        "## Photos and text",
        "## Adversarial letters",
        "## New kinds of letters",
        "## Limitations",
        "## Earlier results",
        "## Reproduce",
    ]
    results = _section(page, "Results")
    for condition in CONDITIONS:
        assert f"| {summary.LABELS[condition]} |" in results
    assert "| Ordnung | 95.2 % (" in results and "| 1 | 0 | 0 | 0 | 1/7 |" in results
    assert "| LLM only | 66.7 % | +28.6 points |" in results
    assert "| 0.375 | 1.000 | no clear difference |" in results
    family = _section(page, "By family")
    assert "| `fam_a` | 2 | 9/9 (100.0 %) | 3/9 (33.3 %) | 9/9 (100.0 %) | 9/9 (100.0 %) |" in family
    assert "| Photos | 1 | 3 |" in _section(page, "Photos and text")
    adversarial = _section(page, "Adversarial letters")
    assert "| 3/3 (100.0 %) | — | — | — |" in adversarial  # hidden text: only Ordnung can see it
    assert (
        "python -m evals.run --split alpha --repeat 2 --check evals/results/2030-01-02-model-alpha-r2.json"
        in page
    )


# --------------------------------------------------------------------------------------------------
# The verdict rule
# --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("holm", "lo", "hi", "expected"),
    [
        (0.049, 0.01, 0.2, "ahead"),
        (0.049, -0.2, -0.01, "behind"),
        (0.049, -0.01, 0.2, "none"),
        (0.049, -0.2, 0.01, "none"),
        (0.01, 0.0, 0.2, "none"),
        (0.01, -0.2, 0.0, "none"),
        (0.05, 0.01, 0.2, "none"),
        (0.05, -0.2, -0.01, "none"),
        (0.5, 0.01, 0.2, "none"),
        (0.01, None, None, "none"),
    ],
)
def test_the_verdict_rule(holm: float, lo: float | None, hi: float | None, expected: str) -> None:
    assert summary.verdict(holm, lo, hi) == expected


@pytest.mark.parametrize(
    ("holm", "lo", "hi", "verdict", "shown"),
    [
        (0.0498, 0.0004, 0.05, "ahead", ("0.0498", "+0.04 to +5.0")),
        (0.0499, -0.05, -0.0004, "behind", ("0.0499", "−5.0 to −0.04")),
        (0.0502, 0.0004, 0.05, "none", ("0.0502", "+0.04 to +5.0")),
        (0.05, 0.01, 0.05, "none", ("0.050", "+1.0 to +5.0")),
        (0.0494, 0.0, 0.05, "none", ("0.049", "0.0 to +5.0")),
        (3 * 2**-19, 0.012, 0.3, "ahead", ("< 0.001", "+1.2 to +30.0")),
    ],
)
def test_the_numbers_beside_a_verdict_show_which_side_of_the_line_they_are_on(
    holm: float, lo: float, hi: float, verdict: str, shown: tuple[str, str]
) -> None:
    """At the 0.05 line a p gets the decimals that show its side, and an interval end that is not 0 never shows as
    0.0, so the printed numbers never contradict the verdict beside them."""
    assert summary.verdict(holm, lo, hi) == verdict
    assert (summary._p(holm), f"{summary._points(lo)} to {summary._points(hi)}") == shown


#: 40 letters, one deadline each, read once: Ordnung is late on V00-V09, LLM only on V00-V29, the tool as Ordnung,
#: the rules text never.
VERDICT_LETTERS: Letters = tuple((f"V{i:02d}", f"V{i:02d}", 1, "text", "fam") for i in range(40))


def _verdict_outcome(condition: str, read: int, letter: str, index: int) -> str:
    wrong = {"ordnung": 10, "llm_only": 30, "llm_rules_text": 0, "llm_rules_tool": 10}[condition]
    return "late" if int(letter[1:]) < wrong else "right"


def test_the_verdict_in_each_direction_reaches_the_page_and_the_readme(tmp_path: Path) -> None:
    """Against LLM only 20 clusters differ, all for Ordnung (p = 2/2^20); against the rules text 10, all against it
    (p = 2/2^10); against the tool none (p = 1). Holm: 3 × 2^-19, 2 × 2^-9, 1."""
    world = World(tmp_path)
    world.write_protocol({"reads": "1"})
    world.add("alpha", 1, letters=VERDICT_LETTERS, outcome_of=_verdict_outcome)
    world.add("beta", 1, letters=NEW_LETTERS, outcome_of=new_outcome)
    comparisons = world.build().primary.comparisons
    assert [c.p for c in comparisons] == [2 / 2**20, 2 / 2**10, 1.0]
    assert [c.holm for c in comparisons] == [3 * 2**-19, 2**-8, 1.0]
    assert [c.verdict for c in comparisons] == ["ahead", "behind", "none"]
    only, text, _ = comparisons
    assert only.lo is not None and only.lo > 0 and text.hi is not None and text.hi < 0
    assert world.main("--write") == 0
    page = (world.root / summary.PAGE).read_text(encoding="utf-8")
    assert "| LLM only | 25.0 % | +50.0 points |" in page and "| < 0.001 | < 0.001 | Ordnung ahead |" in page
    assert "| LLM + rules text | 100.0 % | −25.0 points |" in page and "| 0.004 | Ordnung behind |" in page
    assert (
        "| LLM + rules tool | 75.0 % | 0.0 points |" in page
        and "| 1.000 | 1.000 | no clear difference |" in page
    )
    paragraph = _paragraph((world.root / "README.md").read_text(encoding="utf-8"))
    assert (
        "The same model alone: 25.0 % (Ordnung ahead); with the rules pasted in: 100.0 % (Ordnung behind); with "
        "the engine as a tool: 75.0 % (no clear difference)." in paragraph
    )
    assert "each read once" in paragraph and _words(paragraph) <= 70


# --------------------------------------------------------------------------------------------------
# The README paragraph
# --------------------------------------------------------------------------------------------------


def test_the_readme_paragraph(world: World) -> None:
    assert world.main("--write") == 0
    readme = (world.root / "README.md").read_text(encoding="utf-8")
    assert readme.startswith("# Project\n\nIntro.\n\n## Evaluation\n\n" + summary.BEGIN + "\n")
    assert readme.endswith(summary.END + "\n\n## Next\n\nKept as it is.\n")
    block = _block(readme)
    assert block.count("<picture>") == 1 and 'srcset="docs/assets/eval-dark.svg"' in block
    assert 'src="docs/assets/eval-light.svg" width="720"' in block
    paragraph = _paragraph(readme)
    assert paragraph == (
        "On 7 deadlines in 5 synthetic letters and 1 phone photo of them, each read three times, Ordnung dates 95.2 % "
        "exactly right (95 % CI " + summary._ci(world.build().primary.conditions["ordnung"].exact) + "). "
        "The same model alone: 66.7 % (no clear difference); with the rules pasted in: 100.0 % (no clear "
        "difference); with the engine as a tool: 95.2 % (no clear difference). Late or missed: Ordnung 4.8 %, the "
        "others 0.0–19.0 %. [How it was measured, every number and its limits →](docs/evals.md)"
    )
    assert _words(paragraph) <= 70


def test_the_readme_paragraph_is_70_words_at_most_in_its_longest_form(tmp_path: Path) -> None:
    """The longest form: every verdict "no clear difference", four reads ("4 times") and differences from the
    protocol (here 11: every read of another claude version and with an uncommitted change, and one error)."""
    world = World(tmp_path)
    world.write_protocol({"reads": "4", "secondary_reads": "1"})
    letters = tuple((f"V{i:03d}", f"V{i:03d}", 1, "text", "fam") for i in range(100))
    for read in range(1, 5):
        world.add("alpha", read, letters=letters, outcome_of=lambda c, r, letter, i: "right")
    world.add("beta", 1, letters=NEW_LETTERS)
    assert world.main("--write") == 0
    paragraph = _paragraph((world.root / "README.md").read_text(encoding="utf-8"))
    assert paragraph.count("(no clear difference)") == 3 and "each read 4 times" in paragraph
    assert "On 100 deadlines in 100 synthetic letters" in paragraph and "Differences" not in paragraph
    assert _words(paragraph) == 63
    for read in range(1, 5):
        world.edit("alpha", read, lambda d: d["meta"].update(cli_versions=["9.9.10"], dirty=["src/x.py"]))
    world.edit("beta", 1, lambda d: d["meta"].update(cli_versions=["9.9.10"], dirty=["src/x.py"]))
    world.edit("beta", 1, lambda d: _score(d, 0).update(error="timeout"))
    assert world.main("--write") == 0
    paragraph = _paragraph((world.root / "README.md").read_text(encoding="utf-8"))
    assert (
        "Late or missed: Ordnung 0.0 %, the others 0.0 %. Differences from the protocol: 11. [How it"
        in paragraph
    )
    assert _words(paragraph) == 68


def test_the_readme_paragraph_states_no_claim_the_data_cannot_back(world: World) -> None:
    """Nothing about when the letters were written or whether the code was fixed: the reads cannot show it. A read
    recorded from another tree is counted in the paragraph itself."""
    world.edit("alpha", 1, lambda d: d["meta"]["fingerprints"].update(ordnung="f" * 16))
    world.edit("alpha", 1, lambda d: d["meta"].update(dirty=["src/ordnung/rules/deadlines.py"]))
    assert world.main("--write") == 0
    paragraph = _paragraph((world.root / "README.md").read_text(encoding="utf-8"))
    assert "fixed" not in paragraph and "written" not in paragraph
    assert "Differences from the protocol: 2. [How it was measured" in paragraph


# --------------------------------------------------------------------------------------------------
# Differences from the protocol: rendered, never refused
# --------------------------------------------------------------------------------------------------


def _fail(condition: str, letter: int, field: str) -> Callable[[dict[str, Any]], None]:
    def change(data: dict[str, Any]) -> None:
        data["entries"][letter]["conditions"][condition]["score"][field] = "it went wrong"

    return change


DIFFERENCES: dict[str, tuple[Callable[[World], None], str]] = {
    "a fingerprint": (
        lambda w: w.edit("alpha", 2, lambda d: d["meta"]["fingerprints"].update(llm_only="f" * 16)),
        f"the fingerprint of LLM only is `{'f' * 16}`, the protocol's `{FINGERPRINTS['llm_only']}`",
    ),
    "the manifest": (
        lambda w: w.edit("alpha", 2, lambda d: d["meta"]["dataset"].update(manifest_sha256="cd" * 32)),
        f"the dataset manifest's sha256 is `{'cd' * 32}`, the protocol's `{MANIFEST}`",
    ),
    "a claude version": (
        lambda w: w.edit("alpha", 2, lambda d: d["meta"].update(cli_versions=[CLI, "9.9.10 (Claude Code)"])),
        "recorded with claude 9.9.10 (Claude Code), the protocol's 9.9.9 (Claude Code)",
    ),
    "a tree with uncommitted changes": (
        lambda w: w.edit("alpha", 2, lambda d: d["meta"].update(dirty=["src/ordnung/x.py"])),
        "recorded from a tree with uncommitted changes in 1 path: `src/ordnung/x.py`",
    ),
    "a day outside the window": (
        lambda w: w.edit("alpha", 2, lambda d: d["meta"].update(recording_days=[DAY, "2030-01-09"])),
        "recorded on 2030-01-09, outside the protocol's window, 2030-01-01 to 2030-01-08",
    ),
    "a model failure": (
        lambda w: w.edit("alpha", 2, _fail("ordnung", 1, "failed")),
        "Ordnung: a model failure on 1 letter, scored as an empty answer: `alpha-L2`",
    ),
    "an infrastructure error": (
        lambda w: w.edit("alpha", 2, _fail("llm_rules_tool", 3, "error")),
        "LLM + rules tool: no answer (an infrastructure error) on 1 letter: `alpha-L4`",
    ),
    "the secondary split's day": (
        lambda w: w.edit("beta", 1, lambda d: d["meta"].update(recording_days=["2029-12-31"])),
        "recorded on 2029-12-31, outside the protocol's window",
    ),
}


@pytest.mark.parametrize("case", list(DIFFERENCES))
def test_each_difference_from_the_protocol_is_published(world: World, case: str) -> None:
    change, expected = DIFFERENCES[case]
    change(world)
    assert world.main("--write") == 0
    page = (world.root / summary.PAGE).read_text(encoding="utf-8")
    section = _section(page, "Differences from the protocol")
    split, read = ("beta", 1) if case == "the secondary split's day" else ("alpha", 2)
    assert f"- `{split}` read {read} (`2030-01-02-model-{split}-r{read}.json`):\n  - {expected}" in section
    assert "1 difference from" in section and section.count("\n- `") == 1
    assert page.index("## Differences from the protocol") < page.index("## Limitations")
    for theme in summary.CHARTS.values():
        assert "Differences from the protocol: 1, listed in" in (world.root / theme).read_text(
            encoding="utf-8"
        )


def test_a_claude_version_written_without_its_suffix_is_no_difference(tmp_path: Path) -> None:
    world = World(tmp_path).standard()
    world.write_protocol({"claude": "9.9.9"})
    assert world.build().differences == ()
    page = summary.page(world.build())
    assert "Differences from the protocol" not in page


# --------------------------------------------------------------------------------------------------
# Writing, checking and determinism
# --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", [summary.PAGE, *summary.CHARTS.values(), "README.md"])
def test_check_passes_after_write_and_fails_after_a_one_byte_edit(
    world: World, name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert world.main("--check") == 1  # nothing written yet
    assert world.main("--write") == 0
    assert world.main("--check") == 0
    path = world.root / name
    data = bytearray(path.read_bytes())
    at = data.index(b"Ordnung", data.index(b"evals:begin") if name == "README.md" else 0)
    data[at] = ord("0")
    path.write_bytes(bytes(data))
    capsys.readouterr()
    assert world.main("--check") == 1
    err = capsys.readouterr().err
    assert f"{name} differs from a fresh render" in err
    assert sum(line.endswith("differs from a fresh render") for line in err.splitlines()) == 1


def test_without_write_or_check_the_page_goes_to_stdout(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    assert world.main() == 0
    assert capsys.readouterr().out == world.render()[summary.PAGE]
    assert not (world.root / summary.PAGE).exists()


def test_a_render_is_byte_identical_whatever_the_hash_seed(world: World, tmp_path: Path) -> None:
    first, second = world.render(), world.render()
    assert first == second
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), str(ROOT / "src"), env.get("PYTHONPATH")]))
    for seed in ("0", "4242"):
        root = tmp_path / f"seed-{seed}"
        root.mkdir()
        (root / "README.md").write_text(README, encoding="utf-8")
        args = [
            "--results-dir",
            str(world.results),
            "--protocol",
            str(world.protocol),
            "--out-root",
            str(root),
        ]
        done = subprocess.run(
            [sys.executable, "-m", "evals.summary", "--write", *args],
            env={**env, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=False,
            cwd=ROOT,
        )
        assert done.returncode == 0, done.stderr
        for name, text in first.items():
            assert text is not None and (root / name).read_bytes() == text.encode("utf-8"), name


def test_no_letter_text_date_or_absolute_path_in_any_output(world: World, tmp_path: Path) -> None:
    world.edit("alpha", 2, _fail("ordnung", 1, "failed"))  # the differences section too
    for name, text in world.render().items():
        assert text is not None
        assert SECRET not in text and "Muster" not in text, name
        assert not {TRUE_DATE, LATE_DATE, EARLY_DATE} & set(re.findall(r"\d{4}-\d{2}-\d{2}", text)), name
        assert str(tmp_path) not in text and str(ROOT) not in text, name


# --------------------------------------------------------------------------------------------------
# The chart
# --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_chart(world: World, theme: str) -> None:
    built = world.build()
    svg = summary.chart(built, theme)
    root = ET.fromstring(svg)
    namespace = "{http://www.w3.org/2000/svg}"
    assert root.get("width") == "720" and root.get("viewBox", "").startswith("0 0 720 ")
    # no external reference: no link, no image, no script, no stylesheet; the only URL is the SVG namespace
    assert re.findall(r"https?://[^\"'\s)]+", svg) == ["http://www.w3.org/2000/svg"]
    for banned in ("href", "url(", "@import", "<image", "<script", "<foreignObject", "<style"):
        assert banned not in svg
    title, desc = root.find(f"{namespace}title"), root.find(f"{namespace}desc")
    assert title is not None and desc is not None and title.text and desc.text
    assert root.get("aria-labelledby") == f"eval-{theme}-t eval-{theme}-d"
    texts = root.findall(f".//{namespace}text")
    assert texts and all(float(text.get("font-size", "0")) >= 12 for text in texts)
    # every number on the chart is in its description; each condition has its colour and its shape, Ordnung first
    for numbers in built.primary.conditions.values():
        name, exact = summary.LABELS[numbers.condition], numbers.exact
        shown = f"{summary._pct(exact.value)} ({summary._ci(exact)})"
        assert f"{name} {summary._pct(exact.value)} (95 % CI {summary._ci(exact)})" in desc.text
        assert any(text.text == shown for text in texts)
        assert f"fill:{summary.THEMES[theme][numbers.condition]}" in svg
    labels = [text for text in texts if text.text in summary.LABELS.values()]
    assert [text.text for text in labels] == [summary.LABELS[c] for c in CONDITIONS]
    assert {(text.get("font-weight"), text.get("font-size")) for text in labels} == {
        ("400", "13")
    }  # none stands out
    marks = [
        child.tag.removeprefix(namespace) for child in root if child.find(f"{namespace}title") is not None
    ]
    assert marks[::2] == [
        "circle",
        "polygon",
        "rect",
        "polygon",
    ]  # the row's key, then its dot, per condition
    low, high = summary._axis(built.primary)
    assert (
        low <= min(n.exact.lo for n in built.primary.conditions.values() if n.exact.lo is not None)
        and high == 1
    )
    assert f"Axis from {summary._percent(low)} to 100 %." in svg
    ticks = [text.text for text in texts if text.get("text-anchor") == "middle"]
    assert ticks[0] == summary._percent(low) and ticks[-1] == "100 %"  # the axis starts on a labelled tick


#: 40 letters, one deadline each, read once, about a third dated right: the axis starts low.
def _low_outcome(condition: str, read: int, letter: str, index: int) -> str:
    right = {"ordnung": 14, "llm_only": 12, "llm_rules_text": 15, "llm_rules_tool": 13}[condition]
    return "right" if int(letter[1:]) < right else "late"


def test_a_low_axis_starts_on_a_labelled_tick(tmp_path: Path) -> None:
    """The lowest interval starts at 15 %: rounded down to 10 % the axis would start between its ticks (every 20 %),
    so it starts at 0 %, a labelled tick."""
    world = World(tmp_path)
    world.write_protocol({"reads": "1"})
    world.add("alpha", 1, letters=VERDICT_LETTERS, outcome_of=_low_outcome)
    world.add("beta", 1, letters=NEW_LETTERS, outcome_of=new_outcome)
    built = world.build()
    lows = [n.exact.lo for n in built.primary.conditions.values() if n.exact.lo is not None]
    low, _ = summary._axis(built.primary)
    assert min(lows) == 0.15 and low == 0.0 and 0.1 not in summary.ticks(0.1, 1.0, 344, 56)
    namespace = "{http://www.w3.org/2000/svg}"
    texts = ET.fromstring(summary.chart(built, "light")).findall(f".//{namespace}text")
    ticks = [text.text for text in texts if text.get("text-anchor") == "middle"]
    assert ticks[0] == summary._percent(low) and ticks[-1] == "100 %"


# --------------------------------------------------------------------------------------------------
# TEMPORARY: 0.4.0's published numbers, reproduced from its real reads. Deleted with the 0.4.0 machinery and its
# results files; until then it shows that the code lifted into evals/summary.py gives what 0.4.0 published.
# --------------------------------------------------------------------------------------------------

RESULTS = ROOT / "evals" / "results"


def _first_read_040() -> dict[str, Any] | None:
    """The meta of 0.4.0's holdout4 read 1 (the folder also holds replays and other analyses of holdout4)."""
    for path in sorted(RESULTS.glob("2026-11-24-*-holdout4-r1.json")):
        data = json.loads(path.read_bytes())
        meta: dict[str, Any] = data.get("meta") or {}
        if data.get("schema") == 2 and meta.get("backend") == "live" and meta.get("split") == "holdout4":
            return meta
    return None


@pytest.mark.skipif(_first_read_040() is None, reason="0.4.0's reads are not in this checkout")
def test_reproduces_040_numbers(tmp_path: Path) -> None:
    """The reads are found in evals/results as the report finds them: the live, complete files of the two splits."""
    world = World(tmp_path)
    world.results = RESULTS
    meta = _first_read_040()
    assert meta is not None
    world.write_protocol(
        {
            "primary": "holdout4",
            "secondary": "newkinds",
            "secondary_reads": "1",
            "model": meta["model"],
            "claude": meta["cli_version"],
            "window": "2026-11-24 2026-12-01",
            "manifest_sha256": meta["dataset"]["manifest_sha256"],
            **{f"fingerprint {c}": meta["fingerprints"][c] for c in CONDITIONS},
        }
    )
    built = world.build()
    assert [read.repeat for read in built.primary.reads] == [1, 2, 3] and len(built.secondary.reads) == 1
    assert built.differences == ()
    exact = {c: built.primary.conditions[c].exact for c in CONDITIONS}
    assert exact["ordnung"].value == pytest.approx(0.9285714286, abs=1e-10)
    assert (exact["ordnung"].lo, exact["ordnung"].hi) == pytest.approx((0.8695652174, 0.974137931), abs=1e-9)
    assert exact["llm_only"].value == pytest.approx(0.8780, abs=5e-5)
    assert exact["llm_rules_text"].value == pytest.approx(0.9792, abs=5e-5)
    assert exact["llm_rules_tool"].value == pytest.approx(0.9881, abs=5e-5)
    assert (exact["llm_rules_tool"].lo, exact["llm_rules_tool"].hi) == pytest.approx(
        (0.9658119658, 1.0), abs=1e-9
    )
    comparisons = {c.baseline: c for c in built.primary.comparisons}
    # 0.2145 / 0.0898 / 0.0313 as published (to four places; the exact tests give 23/256 and 1/32)
    ps = [comparisons[b].p for b in summary.BASELINES]
    assert ps == pytest.approx([0.2145, 0.0898, 0.0313], abs=6e-5) and ps[1:] == [23 / 256, 1 / 32]
    assert comparisons["llm_rules_text"].holm == pytest.approx(0.180, abs=5e-4)
    assert [c.verdict for c in built.primary.comparisons] == ["none", "none", "none"]
    ordnung = built.primary.conditions["ordnung"]
    assert ordnung.cost_per_letter is not None and round(ordnung.cost_per_letter, 4) == 0.0783
    assert ordnung.latency_p50 is not None and round(ordnung.latency_p50 / 1000, 1) == 47.8
    page = summary.page(built)
    assert "| Ordnung | 92.9 % (87.0–97.4) |" in page and "| 0.090 | 0.180 | no clear difference |" in page
    # every number 0.4.0's analysis of the final run holds for these, to its ten significant digits
    analyses = [json.loads(path.read_bytes()) for path in sorted(RESULTS.glob("2026-11-24-*-final.json"))]
    finals = [data["primary"] for data in analyses if "primary" in data]
    if not finals:
        return
    (final,) = finals
    for condition in CONDITIONS:
        published, ours = final["conditions"][condition], built.primary.conditions[condition]
        for got, key in ((ours.exact, "mean_accuracy"), (ours.harmful, "mean_harmful")):
            value = published[key]
            assert (got.value, got.lo, got.hi) == pytest.approx(
                (value["value"], *value["ci"]), rel=1e-9, abs=1e-12
            )
        assert ours.cost_total == pytest.approx(published["cost"]["usd_total"], rel=1e-9)
        assert ours.cost_per_letter == pytest.approx(published["cost"]["usd_per_letter"], rel=1e-9)
        latency = published["latency_ms"]
        assert (ours.latency_p50, ours.latency_p95) == pytest.approx(
            (latency["p50"], latency["p95"]), rel=1e-9
        )
    for baseline in summary.BASELINES:
        published, ours_pair = (
            final["families"]["F1_accuracy"][f"ordnung-vs-{baseline}"],
            comparisons[baseline],
        )
        assert ours_pair.diff == pytest.approx(published["diff"], rel=1e-9)
        assert ours_pair.p == pytest.approx(published["signflip"]["p"], rel=1e-9)
        assert ours_pair.holm == pytest.approx(published["holm"], rel=1e-9)
        assert (ours_pair.lo, ours_pair.hi) == pytest.approx(
            (published["bootstrap"]["lo"], published["bootstrap"]["hi"]), rel=1e-9
        )
