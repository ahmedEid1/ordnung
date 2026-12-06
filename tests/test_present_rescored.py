"""The final run's reads replayed with later code (``evals.present.rescored``, ``presentation.json``'s
``rescored``): scored as the final run's reads were, shown beside the final run and never in it (the README's note
after its block, the report's section 6.5), and labelled as written after the results, not held out."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from evals import analysis
from evals.present import (
    BEGIN,
    END,
    REPLAY_BEGIN,
    REPLAY_END,
    PresentError,
    build,
    fmt,
    model,
    rescored,
    text,
)

from helpers_publication import final_published

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evals" / "results"

published = pytest.mark.skipif(not final_published(), reason="the final run is not published yet")


@pytest.fixture(scope="module")
def doc() -> dict[str, Any]:
    return model.build(RESULTS)


def _block(readme: str) -> str:
    return readme.split(BEGIN, 1)[1].split(END, 1)[0]


def _note(readme: str) -> str:
    """The README's note on the replay, flat."""
    return " ".join(readme.split(REPLAY_BEGIN, 1)[1].split(REPLAY_END, 1)[0].split())


@published
def test_the_replay_s_method_gives_the_final_analysis_s_numbers_on_its_own_reads(doc: dict[str, Any]) -> None:
    """The function that scores the replay (the final analysis's own, ``evals.analysis.final_analysis``, with the
    registered manifest's disputed readings, as ``rescored.section`` calls it) gives, on the final run's own reads, the
    means, intervals, per-read rates, S-conv and each other split's rates its published analysis holds: the replay's
    numbers are computed as the final run's were."""
    shown = doc["final"]
    source = json.loads((RESULTS / shown["source"]["file"]).read_text(encoding="utf-8"))
    manifest = source["meta"]["frozen_check"]["manifest"]
    conventions = analysis._conventions(
        analysis._manifest_entries(ROOT / manifest["file"], manifest["sha256"])
    )
    prereg = analysis.parse_prereg(json.loads((ROOT / shown["prereg"]["file"]).read_text(encoding="utf-8")))
    reads = [row for row in shown["inputs"] if row["role"] in rescored.READ_ROLES]
    runs = [analysis.read_run(RESULTS / row["file"]) for row in reads]
    body = json.loads(analysis.render(analysis.final_analysis(prereg, runs, conventions=conventions)))
    for condition, numbers in shown["conditions"].items():
        mine = body["primary"]["conditions"][condition]
        for key in ("mean_accuracy", "mean_harmful"):
            assert {field: mine[key][field] for field in rescored.MEAN_FIELDS} == {
                field: numbers[key][field] for field in rescored.MEAN_FIELDS
            }, (condition, key)
        for key in ("exact_per_read", "harmful_per_read"):
            assert [{field: rate[field] for field in rescored.RATE_FIELDS} for rate in mine[key]] == numbers[
                key
            ]
        assert (
            body["sensitivities"]["s_conv"]["conditions"][condition]["mean_accuracy"]
            == shown["sensitivities"]["s_conv"]["conditions"][condition]["mean_accuracy"]
        )
        assert (
            body["sensitivities"]["s_conv"]["conditions"][condition]
            == source["sensitivities"]["s_conv"]["conditions"][condition]
        )
    for condition, numbers in shown["newkinds"]["conditions"].items():
        for key in ("exact", "harmful"):
            mine = body["secondary"]["newkinds"]["conditions"][condition][key]
            assert {field: mine[field] for field in rescored.RATE_FIELDS} == numbers[key], (condition, key)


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
def test_without_a_whole_replay_of_every_read_there_is_none_and_two_of_one_read_are_refused(
    doc: dict[str, Any],
) -> None:
    """A day's re-scoring counts only when it replays every final read, each whole (every condition, no filter, not
    partial): with one file left out, or one that leaves out a condition or is filtered, there is no replay to show
    (the README's note is empty and section 6.5 is not there), and a newer such day leaves an older whole one as it is,
    named by its own day and commit; two re-scorings of one read on one day are refused."""
    found = model._classified(RESULTS)
    again = doc["rescored"]
    first = again["files"][0]
    left_out = {name: entry for name, entry in found.items() if name != first}
    assert rescored.section(RESULTS, left_out, doc["final"]) is None
    kind, role, data = found[first]
    for change in (
        {"conditions": ["ordnung"]},
        {"partial": True},
        {"filters": {"ids": ["x"], "limit": None}},
    ):
        bent = {**found, first: (kind, role, {**data, "meta": {**data["meta"], **change}})}
        assert rescored.section(RESULTS, bent, doc["final"]) is None, change
    newer = {**data, "meta": {**data["meta"], "date": "2099-01-01", "commit": "later"}}
    assert (
        rescored.section(
            RESULTS, {**found, "2099-01-01-newer-rescored.json": (kind, role, newer)}, doc["final"]
        )
        == again
    )
    without = {**doc, "rescored": None}
    assert _note(text.readme_replay(without)) == ""
    assert "### 6.5 " not in text.report(without)
    twice = dict(found)
    twice["2026-12-06-claude-sonnet-5-holdout4-r1-rescored-again.json"] = found[first]
    with pytest.raises(PresentError, match="two re-scorings of one final read"):
        rescored.section(RESULTS, twice, doc["final"])
    assert rescored.section(RESULTS, found, None) is None


@published
def test_the_replay_s_numbers_are_the_final_analysis_of_its_files(doc: dict[str, Any]) -> None:
    """Every number of ``rescored`` is the final analysis's own function's on the replay's files, with the registered
    manifest's disputed readings (``evals.analysis.final_analysis``): the means and intervals, each read, the late or
    missed rates, S-conv and each other split's rates; and ``moved`` counts the deadlines whose answers differ from
    the final run's in any read, and those of them the manifest tags with another reading of the law."""
    shown, again = doc["final"], doc["rescored"]
    source = json.loads((RESULTS / shown["source"]["file"]).read_text(encoding="utf-8"))
    manifest = source["meta"]["frozen_check"]["manifest"]
    conventions = analysis._conventions(
        analysis._manifest_entries(ROOT / manifest["file"], manifest["sha256"])
    )
    prereg = analysis.parse_prereg(json.loads((ROOT / shown["prereg"]["file"]).read_text(encoding="utf-8")))
    runs = [analysis.read_run(RESULTS / name) for name in again["files"]]
    body = json.loads(analysis.render(analysis.final_analysis(prereg, runs, conventions=conventions)))
    for condition, numbers in again["conditions"].items():
        mine = body["primary"]["conditions"][condition]
        for key in ("mean_accuracy", "mean_harmful"):
            assert numbers[key] == {field: mine[key][field] for field in rescored.MEAN_FIELDS}
        for key in ("exact_per_read", "harmful_per_read"):
            assert numbers[key] == [
                {field: rate[field] for field in rescored.RATE_FIELDS} for rate in mine[key]
            ]
        s_conv = body["sensitivities"]["s_conv"]["conditions"][condition]
        assert numbers["s_conv"] == {key: s_conv[key] for key in ("exact_per_read", "mean_accuracy")}
        moved: set[tuple[str, int]] = set()
        for row in [row for row in shown["inputs"] if row["role"] == "primary"]:
            name = next(n for n in again["files"] if f"-r{row['repeat']}-" in n)
            before = {
                (i.entry_id, i.index): i for i in analysis.read_run(RESULTS / row["file"]).items[condition]
            }
            after = {(i.entry_id, i.index): i for i in analysis.read_run(RESULTS / name).items[condition]}
            moved |= {
                key
                for key in before
                if (before[key].outcome, before[key].predicted) != (after[key].outcome, after[key].predicted)
            }
        assert numbers["moved"] == {"items": len(moved), "disputed": len(moved & set(conventions))}, condition
    for split, block in again["secondary"].items():
        for condition, rates in block["conditions"].items():
            for key in ("exact", "harmful"):
                mine = body["secondary"][split]["conditions"][condition][key]
                assert rates[key] == {field: mine[field] for field in rescored.RATE_FIELDS}


@published
def test_the_readme_s_note_after_its_block_says_the_replay_beside_the_final_run(doc: dict[str, Any]) -> None:
    """The README's block says only registered sentences; the replay is the note after it, headed as written after
    the results and not held out, naming its day and commit; it gives Ordnung's replayed numbers, the letters of new
    kinds beside their pre-registered count, how many of the deadlines it changed rest on the disputed reading, and
    S-conv replayed beside the final run's; it never says "not pre-registered" (the README test on the evaluation card
    holds that phrase to the card)."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert build.readme_problems(readme, doc) == []
    assert "replayed" not in _block(readme)
    note = _note(readme)
    assert note == _note(text.readme_replay(doc))
    again, shown = doc["rescored"], doc["final"]
    ours = again["conditions"]["ordnung"]
    assert note.startswith(
        f"**Written after the results, and not held out.** Replayed on {again['date']} with Ordnung's code of commit "
        f"`{again['commits'][0]}` and no model called"
    )
    assert f"give Ordnung {fmt.pct(ours['mean_accuracy']['value'])} exactly right" in note
    assert f"{fmt.pct(ours['mean_harmful']['value'])} late or missed" in note
    kinds = again["secondary"]["newkinds"]["conditions"]["ordnung"]["exact"]
    recorded = shown["newkinds"]["conditions"]["ordnung"]["exact"]
    assert f"{fmt.kn(kinds)} on the letters of new kinds ({fmt.kn(recorded)} as pre-registered)" in note
    assert "the other conditions score as they did." in note
    moved = ours["moved"]
    assert moved["items"] and moved["disputed"] == moved["items"]
    assert f"it changed Ordnung's answers on {moved['items']} of the {again['items']} deadlines" in note
    before = shown["sensitivities"]["s_conv"]["conditions"]["ordnung"]["mean_accuracy"]
    assert (
        f"with any defensible reading accepted it gives {fmt.pct(ours['s_conv']['mean_accuracy'])}, against "
        f"{fmt.pct(before)} as pre-registered."
    ) in note
    assert f"](docs/evals.md#{text.slug(text.RESCORED_HEADING)})" in note
    assert "not pre-registered" not in readme and "today's code" not in note


@published
def test_a_condition_the_replay_scores_otherwise_is_named_with_its_replayed_number(
    doc: dict[str, Any],
) -> None:
    """Should a later fix move another condition's numbers too, the note names each other condition's replayed mean
    and no longer says they score as they did."""
    moved = copy.deepcopy(doc)
    moved["rescored"]["conditions"]["llm_only"]["mean_accuracy"]["value"] = 0.5
    note = _note(text.readme_replay(moved))
    assert "the other conditions, replayed:" in note and "LLM only 50.0 %" in note
    assert "score as they did" not in note


@published
def test_section_6_5_gives_the_replay_beside_the_final_run_s_numbers(doc: dict[str, Any]) -> None:
    """Section 6.5, after 6.4: what the replay is (written after the results, not held out, no decision taken), the
    files it read, the deadlines whose answers it changes and their disputed reading, and each condition's numbers
    as pre-registered and replayed, with their intervals, each read and S-conv."""
    report = (ROOT / "docs" / "evals.md").read_text(encoding="utf-8")
    heading = f"\n### {text.RESCORED_HEADING}\n"
    assert report.index("\n### 6.4 ") < report.index(heading) < report.index("\n## 7. Statistics\n")
    section = report.split(heading, 1)[1].split("\n## ", 1)[0]
    flat = " ".join(section.split())
    assert flat.startswith("Written after the results, and not held out:")
    assert "No decision is taken from it" in flat and "today's code" not in flat
    for name in doc["rescored"]["files"]:
        assert f"`{name}`" in section, name
    again, shown = doc["rescored"], doc["final"]
    moved = again["conditions"]["ordnung"]["moved"]
    assert (
        f"The replay changes Ordnung's answers on {moved['items']} {again['split']} deadlines; every one of them rests on a disputed reading"
        in flat
    )
    ordnung = next(line for line in section.splitlines() if line.startswith("| Ordnung | "))
    for numbers in (shown["conditions"]["ordnung"], again["conditions"]["ordnung"]):
        mean = numbers["mean_accuracy"]
        assert f"{fmt.pct(mean['value'])} [{fmt.ci(mean['ci'])}]" in ordnung
    assert " · ".join(fmt.kn(rate) for rate in again["conditions"]["ordnung"]["exact_per_read"]) in ordnung
    before = shown["sensitivities"]["s_conv"]["conditions"]["ordnung"]["mean_accuracy"]
    assert (
        f"{fmt.pct(before)} → {fmt.pct(again['conditions']['ordnung']['s_conv']['mean_accuracy'])}" in ordnung
    )
