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
    missed rates, S-conv and each other split's rates; and ``moved`` counts, per split, the answers that differ from
    the final run's, on how many deadlines, and what the final run had answered on the to-do the replay scores (the
    date the manifest gives for the other side of a disputed reading, no date, or a date neither reading gives); how
    many had been late as scored, how many the replay scores against another to-do of the letter than the final run
    did, and how many are now exactly right; ``because`` gives each changed answer's reason as INDEX.json declares
    it."""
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
    for split, block in again["secondary"].items():
        for condition, rates in block["conditions"].items():
            for key in ("exact", "harmful"):
                mine = body["secondary"][split]["conditions"][condition][key]
                assert rates[key] == {field: mine[field] for field in rescored.RATE_FIELDS}
    replays = {}
    for name in again["files"]:
        meta = json.loads((RESULTS / name).read_text(encoding="utf-8"))["meta"]
        replays[(meta["split"], meta["repeat"])] = name
    index = json.loads((RESULTS / "INDEX.json").read_text(encoding="utf-8"))
    declared = {
        (row["file"], condition, change["entry_id"], change["item"], change["recorded"]["outcome"]): change
        for row in index["results"]
        for condition, block in (row.get("conditions") or {}).items()
        for change in block.get("changes") or ()
        if change.get("item") is not None
    }

    def scored(name: str, condition: str) -> dict[tuple[str, int], tuple[Any, list[dict[str, Any]]]]:
        """Per (entry, label item): the to-do the scorer paired it with, and the prediction's to-dos."""
        data = json.loads((RESULTS / name).read_text(encoding="utf-8"))
        return {
            (entry["id"], item["index"]): (
                item.get("pred_index"),
                entry["conditions"][condition]["prediction"]["items"],
            )
            for entry in data["entries"]
            if condition in entry["conditions"]
            for item in entry["conditions"][condition]["score"]["items"]
        }

    for split in (again["split"], *again["secondary"]):
        reads = [
            row for row in shown["inputs"] if row["role"] in rescored.READ_ROLES and row["split"] == split
        ]
        for condition in shown["conditions"]:
            changed = []
            reasons: dict[str, tuple[set[tuple[str, int]], int]] = {}
            for row in reads:
                replay = replays[(split, row["repeat"])]
                before = analysis.read_run(RESULTS / row["file"]).items[condition]
                after = analysis.read_run(RESULTS / replay).items[condition]
                assert [(i.entry_id, i.index) for i in before] == [(i.entry_id, i.index) for i in after]
                pairs = [
                    (b, a)
                    for b, a in zip(before, after, strict=True)
                    if (b.outcome, b.predicted) != (a.outcome, a.predicted)
                ]
                if not pairs:
                    continue
                was_paired, now_paired = scored(row["file"], condition), scored(replay, condition)
                for b, a in pairs:
                    key = (b.entry_id, b.index)
                    (old_index, old), (new_index, new) = was_paired[key], now_paired[key]
                    # the replay scores the label against another to-do the final run's prediction has too
                    other = (
                        new_index is not None
                        and new_index != old_index
                        and new_index < min(len(old), len(new))
                        and (old[new_index]["title"], old[new_index]["kind"])
                        == (new[new_index]["title"], new[new_index]["kind"])
                    )
                    changed.append((b, a, other, old[new_index].get("due_date") if other else b.predicted))
                    # KeyError: a changed answer INDEX.json declares no reason for
                    because = declared[(row["file"], condition, b.entry_id, b.index, b.outcome)]
                    assert because["recorded"]["predicted"] == b.predicted
                    keys, answers = reasons.get(because["because"], (set(), 0))
                    reasons[because["because"]] = (keys | {key}, answers + 1)

            def label(b: analysis.Item) -> Any:
                return next(
                    e["expected"][b.index]["expected_due"]
                    for e in json.loads((RESULTS / reads[0]["file"]).read_text(encoding="utf-8"))["entries"]
                    if e["id"] == b.entry_id
                )

            labels = {(b.entry_id, b.index): label(b) for b, *_ in changed}
            right = [date is not None and date == labels[(b.entry_id, b.index)] for b, _, _, date in changed]
            expected = {
                "items": len({(b.entry_id, b.index) for b, *_ in changed}),
                "answers": len(changed),
                "right_before": sum(right),
                "other_reading": sum(
                    not was_right and date is not None and date in conventions.get((b.entry_id, b.index), ())
                    for (b, _, _, date), was_right in zip(changed, right, strict=True)
                ),
                "undated": sum(date is None for *_, date in changed),
                "neither": sum(
                    not was_right
                    and date is not None
                    and date not in conventions.get((b.entry_id, b.index), ())
                    for (b, _, _, date), was_right in zip(changed, right, strict=True)
                ),
                "late": sum(b.direction == "late" for b, *_ in changed),
                "repaired": sum(other for _, _, other, _ in changed),
                "now_right": sum(a.outcome == "correct" for _, a, *_ in changed),
            }
            block = again if split == again["split"] else again["secondary"][split]
            assert block["conditions"][condition]["moved"] == expected, (split, condition)
            assert tuple(expected) == rescored.MOVED_FIELDS
            assert (
                expected["right_before"]
                + expected["other_reading"]
                + expected["undated"]
                + expected["neither"]
                == expected["answers"]
            )
            # every changed answer's reason, as INDEX.json declares it for the answer the final run recorded
            assert again["because"].get(split, {}).get(condition, []) == sorted(
                (
                    {"because": because, "items": len(keys), "answers": answers}
                    for because, (keys, answers) in reasons.items()
                ),
                key=lambda reason: (-reason["items"], reason["because"]),
            ), (split, condition)
    # the published replay changes Ordnung's answers alone: on holdout4 every one had given the other side of a
    # disputed reading, one of them on the to-do the replay scores, as the final run's scorer had paired its label with
    # another; on newkinds the final run had given no date
    ordnung = again["conditions"]["ordnung"]["moved"]
    assert ordnung["answers"] == ordnung["other_reading"] == ordnung["now_right"] > ordnung["repaired"] > 0
    assert ordnung["right_before"] == 0
    kinds = again["secondary"]["newkinds"]["conditions"]["ordnung"]["moved"]
    assert kinds["answers"] == kinds["undated"] == kinds["now_right"] > 0
    assert not any(
        block["conditions"][c]["moved"]["answers"]
        for block in (again, *again["secondary"].values())
        for c in block["conditions"]
        if c != "ordnung"
    )
    assert set(again["because"]) == {again["split"], *again["secondary"]}


def test_a_count_index_json_declares_moved_is_no_answer(tmp_path: Path) -> None:
    """INDEX.json declares a published count that moved with no item (``evals.reproduce``'s aggregate changes): the
    replay's reasons look answers up by their item, so it passes such a change over."""
    change = {"entry_id": "e-1", "item": 0, "recorded": {"outcome": "wrong", "predicted": "2026-01-02"}}
    aggregate = {"entry_id": "metrics.due_date_accuracy", "item": None, "because": "a count moved"}
    rows = [
        {"file": "f.json", "conditions": {"ordnung": {"changes": [aggregate, {**change, "because": "why"}]}}}
    ]
    (tmp_path / "INDEX.json").write_text(json.dumps({"results": rows}), encoding="utf-8")
    assert rescored._declared(tmp_path) == {("f.json", "ordnung", "e-1", 0): [{**change, "because": "why"}]}
    assert rescored._declared(tmp_path / "nowhere") == {}


@published
def test_the_readme_s_note_after_its_block_says_the_replay_beside_the_final_run(doc: dict[str, Any]) -> None:
    """The README's block says only registered sentences; the replay is the note after it, headed as written after
    the results and not held out, naming its day and commit; it gives Ordnung's replayed accuracy and late or missed
    answers on the primary split, to read beside the block's, the answers it changed and what they had been (the
    other side of the disputed reading above, or not), and that which side the code takes is a choice. S-conv
    replayed, and the letters of new kinds, which the pre-registration keeps out of the README, are section 6.5's. It
    never says "not pre-registered" (the README test on the evaluation card holds that phrase to the card)."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert build.readme_problems(readme, doc) == []
    assert "replayed" not in _block(readme)
    note = _note(readme)
    assert note == _note(text.readme_replay(doc))
    again, shown = doc["rescored"], doc["final"]
    ours = again["conditions"]["ordnung"]
    assert note.startswith(
        f"**Written after the results, and not held out.** Replayed on {again['date']} with commit "
        f"`{again['commits'][0]}`, no model called, this run's answers give Ordnung "
        f"{fmt.pct(ours['mean_accuracy']['value'])} exactly right"
    )
    assert "defensible" not in note and "as pre-registered" not in note

    def late(per_read: list[dict[str, Any]]) -> int:
        return sum(int(rate["k"]) for rate in per_read)

    answers = sum(int(rate["n"]) for rate in ours["harmful_per_read"])
    pre_registered = late(shown["conditions"]["ordnung"]["harmful_per_read"])
    assert f" exactly right and {late(ours['harmful_per_read'])} of {answers} late or missed. " in note
    # the pre-registered count to read it beside is the registered sentence's, in the block above
    assert f"{pre_registered} from Ordnung" in " ".join(_block(readme).split())
    assert "new kinds" not in note and "newkinds" not in note
    # the other conditions replay as they scored, so the note names none of them
    assert "the other conditions" not in note and "score as they did" not in note
    moved = ours["moved"]
    assert (
        f"That code was written after these results, with their misses in view: of the {moved['answers']} answers it "
        f"changed, on {moved['items']} of the {again['items']} deadlines, all had given the other side of the "
        f"disputed reading above ({moved['repaired']} had been scored against another to-do); all now give the label's "
        "date."
    ) in note
    assert "late as scored" not in note
    # "the disputed reading above" is the registered S-conv sentence, in the block; which side is a choice
    assert "rests on a disputed reading of the law" in " ".join(_block(readme).split())
    assert (
        "Which side the code takes is a choice ([the rules](docs/deadline-rules.md) say which, and why)."
    ) in note
    assert "documentation shares" not in note and "fixed" not in note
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
    kinds = again["secondary"]["newkinds"]["conditions"]["ordnung"]["moved"]
    assert (
        f"The replay changes Ordnung's answers and no other condition's. On {again['split']}, of the "
        f"{moved['answers']} answers it changed, on {moved['items']} of the {again['items']} deadlines, all had given "
        f"the other side of a disputed reading of the law ({moved['late']} had been late as scored; "
        f"{moved['repaired']} had been scored against another to-do); all now give the label's date."
    ) in flat
    assert (
        f"On newkinds, of the {kinds['answers']} answers it changed, on {kinds['items']} of the "
        f"{again['secondary']['newkinds']['items']} deadlines, all had given no date; all now give the label's date."
    ) in flat
    assert "Which side the code takes is a choice" in flat and "documentation shares" not in flat
    for split, by_condition in again["because"].items():
        for reason in by_condition["ordnung"]:
            n = reason["items"]
            assert (
                f"- {split}: {n} {'deadline' if n == 1 else 'deadlines'}, {reason['answers']} "
                f"{'answer' if reason['answers'] == 1 else 'answers'}: {' '.join(reason['because'].split())}"
            ) in flat
    ordnung = next(line for line in section.splitlines() if line.startswith("| Ordnung | "))
    for numbers in (shown["conditions"]["ordnung"], again["conditions"]["ordnung"]):
        mean = numbers["mean_accuracy"]
        assert f"{fmt.pct(mean['value'])} [{fmt.ci(mean['ci'])}]" in ordnung
    assert " · ".join(fmt.kn(rate) for rate in again["conditions"]["ordnung"]["exact_per_read"]) in ordnung
    before = shown["sensitivities"]["s_conv"]["conditions"]["ordnung"]["mean_accuracy"]
    assert (
        f"{fmt.pct(before)} → {fmt.pct(again['conditions']['ordnung']['s_conv']['mean_accuracy'])}" in ordnung
    )


def test_the_changed_answers_are_said_as_counted() -> None:
    """The clause on the answers a replay changed says each count it has, and only those, in any mix."""

    def counts(**given: int) -> dict[str, int]:
        return {field: given.get(field, 0) for field in rescored.MOVED_FIELDS}

    assert text._moved_clause(counts(items=1, answers=1, undated=1), 28, "x") == (
        "the one answer it changed, on 1 of the 28 deadlines, had given no date; it still does not give the label's "
        "date"
    )
    assert text._moved_clause(
        counts(items=3, answers=5, other_reading=2, undated=3, late=2, now_right=4), 28, "a reading"
    ) == (
        "of the 5 answers it changed, on 3 of the 28 deadlines, 2 had given the other side of a reading and 3 no date "
        "(2 had been late as scored); 4 now give the label's date"
    )
    assert text._moved_clause(
        counts(items=2, answers=6, other_reading=6, late=1, repaired=6, now_right=6), 112, "a reading"
    ) == (
        "of the 6 answers it changed, on 2 of the 112 deadlines, all had given the other side of a reading (1 had been "
        "late as scored; all had been scored against another to-do); all now give the label's date"
    )
    assert text._moved_clause(
        counts(items=2, answers=3, other_reading=1, undated=1, neither=1, late=1), 28, "a reading"
    ) == (
        "of the 3 answers it changed, on 2 of the 28 deadlines, 1 had given the other side of a reading, 1 no date and "
        "1 a date neither reading gives (1 had been late as scored); none now gives the label's date"
    )
    assert text._moved_clause(
        counts(items=2, answers=6, other_reading=6, late=1, repaired=6, now_right=6),
        112,
        "a reading",
        late_as_scored=False,
    ) == (
        "of the 6 answers it changed, on 2 of the 112 deadlines, all had given the other side of a reading (all had "
        "been scored against another to-do); all now give the label's date"
    )
    assert (
        text._moved_clause(
            counts(items=1, answers=1, other_reading=1, late=1, now_right=1),
            112,
            "a reading",
            late_as_scored=False,
        )
        == "the one answer it changed, on 1 of the 112 deadlines, had given the other side of a reading; it now gives the label's date"
    )
    assert text._moved_clause(counts(items=1, answers=1, right_before=1), 112, "a reading") == (
        "the one answer it changed, on 1 of the 112 deadlines, had given the label's date; it no longer does"
    )
    assert text._moved_clause(
        counts(items=2, answers=3, right_before=1, other_reading=2, now_right=2), 112, "a reading"
    ) == (
        "of the 3 answers it changed, on 2 of the 112 deadlines, 1 had given the label's date and 2 the other side of "
        "a reading; 2 now give the label's date"
    )
