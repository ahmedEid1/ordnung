"""The final run's reads replayed with today's code (``evals.present.rescored``, ``presentation.json``'s
``rescored``): scored as the final run's reads were, shown beside the final run and never in it, and labelled as
written after the results, not held out."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from evals import analysis
from evals.present import BEGIN, END, PresentError, fmt, model, rescored, text

from helpers_publication import final_published

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evals" / "results"
REPLAYED = "**Ordnung**, the same answers replayed with today's code"

published = pytest.mark.skipif(not final_published(), reason="the final run is not published yet")


@pytest.fixture(scope="module")
def doc() -> dict[str, Any]:
    return model.build(RESULTS)


def _block(readme: str) -> str:
    return readme.split(BEGIN, 1)[1].split(END, 1)[0]


def _rows(block: str) -> dict[str, list[str]]:
    return {
        cells[0]: cells[1:]
        for cells in (line.strip("| ").split(" | ") for line in block.splitlines() if line.startswith("| "))
    }


@published
def test_the_replay_s_methods_give_the_final_analysis_s_numbers_on_its_own_reads(doc: dict[str, Any]) -> None:
    """The functions that score the replay (the pre-registered analysis's ``multi_read`` and ``single_read``, as
    ``rescored.section`` calls them) give, on the final run's own reads, the means, intervals and per-read rates its
    published analysis holds: the replay's numbers are computed as the final run's were."""
    shown = doc["final"]
    prereg = analysis.parse_prereg(json.loads((ROOT / shown["prereg"]["file"]).read_text(encoding="utf-8")))
    inputs = [row for row in shown["inputs"] if row["role"] == "primary"]
    reads = [
        analysis.read_run(RESULTS / row["file"]) for row in sorted(inputs, key=lambda row: row["repeat"])
    ]
    primary = json.loads(analysis.render(analysis.multi_read(reads, prereg)))
    for condition, numbers in shown["conditions"].items():
        for key in ("mean_accuracy", "mean_harmful"):
            assert {
                field: primary["conditions"][condition][key][field] for field in rescored.MEAN_FIELDS
            } == {field: numbers[key][field] for field in rescored.MEAN_FIELDS}, (condition, key)
        for key in ("exact_per_read", "harmful_per_read"):
            assert [
                {field: rate[field] for field in rescored.RATE_FIELDS}
                for rate in primary["conditions"][condition][key]
            ] == numbers[key], (condition, key)
    (row,) = [row for row in shown["inputs"] if row["role"] == "secondary"]
    body = json.loads(
        analysis.render(
            analysis.single_read([analysis.read_run(RESULTS / row["file"])], prereg.settings, paired=False)
        )
    )
    for condition, numbers in shown["newkinds"]["conditions"].items():
        for key in ("exact", "harmful"):
            assert {
                field: body["conditions"][condition][key][field] for field in rescored.RATE_FIELDS
            } == numbers[key], (condition, key)


@published
def test_the_replay_is_one_day_s_re_scoring_of_every_final_read(doc: dict[str, Any]) -> None:
    """``rescored`` names one day's re-scored files, one for each read the final analysis read (its three holdout4
    reads and its newkinds read), each replayed with no model call; the final run's own section is left as it is."""
    again = doc["rescored"]
    assert again is not None
    wanted = sorted(
        (row["split"], row["repeat"]) for row in doc["final"]["inputs"] if row["role"] in rescored.READ_ROLES
    )
    found = []
    for name in again["files"]:
        meta = json.loads((RESULTS / name).read_text(encoding="utf-8"))["meta"]
        assert name.endswith("-rescored.json") and meta["date"] == again["date"], name
        assert meta["backend"] == "replay" and meta["dirty"] == [] and meta["commit"] in again["commits"], (
            name
        )
        found.append((meta["split"], meta["repeat"]))
    assert sorted(found) == wanted
    assert model.roles(RESULTS)[again["files"][0]] == "re-scored"
    assert again["reads"] == sorted(r for split, r in wanted if split == again["split"])
    assert set(again["secondary"]) == {split for split, _ in wanted if split != again["split"]}


@published
def test_without_a_replay_of_every_read_there_is_none_and_two_of_one_read_are_refused(
    doc: dict[str, Any],
) -> None:
    """A day's re-scoring counts only when it replays every final read: with one file left out there is no replay
    to show (and the block and section 6.5 say nothing of it); two re-scorings of one read on one day are refused."""
    found = model._classified(RESULTS)
    again = doc["rescored"]
    left_out = {name: entry for name, entry in found.items() if name != again["files"][0]}
    assert rescored.section(RESULTS, left_out, doc["final"]) is None
    without = {**doc, "rescored": None}
    assert REPLAYED not in text.readme_block(without)
    assert "### 6.5 " not in text.report(without)
    twice = dict(found)
    twice["2026-12-06-claude-sonnet-5-holdout4-r1-rescored-again.json"] = found[again["files"][0]]
    with pytest.raises(PresentError, match="two re-scorings of one final read"):
        rescored.section(RESULTS, twice, doc["final"])
    assert rescored.section(RESULTS, found, None) is None


@published
def test_the_readme_block_shows_the_replay_under_the_pre_registered_row(doc: dict[str, Any]) -> None:
    """The README's block keeps the final run as its headline: the pre-registered row first, then Ordnung's replay
    with today's code, each number the analysis's or the replay's; it says the replay is written after the results,
    not held out and decides nothing, and never says "not pre-registered" (the README test on the evaluation card
    holds that phrase to the card)."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    block = _block(readme)
    assert block == _block(text.readme_block(doc))
    rows = _rows(block)
    labels = list(rows)
    assert labels[1:3] == ["**Ordnung**, as pre-registered", REPLAYED]
    again, shown = doc["rescored"], doc["final"]
    assert rows[REPLAYED] == [
        fmt.pct(again["conditions"]["ordnung"]["mean_accuracy"]["value"]),
        fmt.pct(again["conditions"]["ordnung"]["mean_harmful"]["value"]),
        fmt.pct(again["secondary"]["newkinds"]["conditions"]["ordnung"]["exact"]["value"]),
    ]
    assert rows["**Ordnung**, as pre-registered"][0] == fmt.pct(
        shown["conditions"]["ordnung"]["mean_accuracy"]["value"]
    )
    flat = " ".join(block.split())
    assert "written after the results, it is not held out and decides nothing" in flat
    assert f"The replay ({again['date']}, the code of commit `{again['commits'][0]}`, no model call)" in flat
    assert "The other conditions score the same replayed." in flat
    assert "not pre-registered" not in readme
    assert f"](docs/evals.md#{text.slug(text.RESCORED_HEADING)})" in block


@published
def test_a_condition_the_replay_scores_otherwise_shows_both_numbers(doc: dict[str, Any]) -> None:
    """Should a later fix move another condition's numbers too, its row gives both, and the block no longer says the
    other conditions score the same."""
    moved = copy.deepcopy(doc)
    moved["rescored"]["conditions"]["llm_only"]["mean_accuracy"]["value"] = 0.5
    block = _block(text.readme_block(moved))
    before = fmt.pct(doc["final"]["conditions"]["llm_only"]["mean_accuracy"]["value"])
    assert _rows(block)["LLM only"][0] == f"{before} (50.0 % replayed)"
    assert "score the same replayed" not in block


@published
def test_section_6_5_gives_the_replay_beside_the_final_run_s_numbers(doc: dict[str, Any]) -> None:
    """Section 6.5, after 6.4: what the replay is (written after the results, not held out, no decision taken), the
    files it read, and each condition's numbers as pre-registered and replayed, with their intervals and each read."""
    report = (ROOT / "docs" / "evals.md").read_text(encoding="utf-8")
    heading = f"\n### {text.RESCORED_HEADING}\n"
    assert report.index("\n### 6.4 ") < report.index(heading) < report.index("\n## 7. Statistics\n")
    section = report.split(heading, 1)[1].split("\n## ", 1)[0]
    flat = " ".join(section.split())
    assert flat.startswith("Written after the results, and not held out:")
    assert "No decision is taken from it" in flat
    for name in doc["rescored"]["files"]:
        assert f"`{name}`" in section, name
    again, shown = doc["rescored"], doc["final"]
    ordnung = next(line for line in section.splitlines() if line.startswith("| Ordnung | "))
    for numbers in (shown["conditions"]["ordnung"], again["conditions"]["ordnung"]):
        mean = numbers["mean_accuracy"]
        assert f"{fmt.pct(mean['value'])} [{fmt.ci(mean['ci'])}]" in ordnung
    assert " · ".join(fmt.kn(rate) for rate in again["conditions"]["ordnung"]["exact_per_read"]) in ordnung
