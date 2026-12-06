"""The evaluation's presenter (``python -m evals.present``): one source for everything a reader sees.

The README's evaluation block, ``docs/evals.md``, ``docs/evals-history.md``, the charts and the report page are
rendered from the results files alone, through ``evals/present/presentation.json``; ``--check`` fails when any
committed output differs from a fresh render. These tests pin the numbers it shows today (the three held-out
splits as recorded, re-analysed by ``evals.analysis``), the rules that choose its sentences for good and bad
results alike, the charts' accessibility and the palette, and that no letter's text reaches any output.

Once the pre-registered final run is published (``tests/helpers_publication.py``), it takes the README's block, the
row order and charts of its own, and the committed outputs are its outputs: the numbers and sentences of today's
presentation are then pinned on the results as they were before the publish PR (``today``), and the committed
outputs on the published final run (its registered sentences, its charts).
"""

from __future__ import annotations

import copy
import csv
import html
import io
import itertools
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from evals import reproduce
from evals.present import (
    BEGIN,
    END,
    PAGES_URL,
    PRESENTATION_PATH,
    PresentError,
    build,
    charts,
    final,
    finalrun,
    model,
    palette,
    site,
    text,
)

from helpers_publication import final_published, results_before_publication
from helpers_tables import check_rows
from ordnung import __version__

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evals" / "results"
REANALYSIS = "2026-10-30-claude-sonnet-5-heldout-reanalysis.json"
HELD_OUT = {
    "2026-09-30-claude-sonnet-5-holdout.json": "holdout",
    "2026-10-01-claude-sonnet-5-holdout2.json": "holdout2",
    "2026-10-06-claude-sonnet-5-holdout3.json": "holdout3",
}
#: what a path of the building computer starts with (as tests/test_media_budget.py)
PATH_MARKS = ("/home/", "/Users/", "/root/", "/tmp/", "\\Users\\")
#: Whether the pre-registered final run is published in this checkout (its analysis is in evals/results).
PUBLISHED = final_published()


def _final_chart_names() -> tuple[str, ...]:
    """The published final run's charts: its headline and its differences, and the stability over the reads with two
    reads or more (``tests/test_present_final_run.py``); none before the publish PR."""
    if not PUBLISHED:
        return ()
    found = final.published(ROOT)
    assert found is not None
    reads = found[0]["primary"]["reads"]
    return ("final", "final-differences", *(("final-stability",) if reads >= 2 else ()))


#: The final run's charts, once it is published.
FINAL_CHARTS = _final_chart_names()
#: Every committed output: today's, and the final run's charts beside them once it is published.
OUTPUTS = (
    *build.OUTPUT_PATHS,
    *(f"docs/assets/eval-{name}-{theme}.svg" for name in FINAL_CHARTS for theme in ("light", "dark")),
)


@pytest.fixture(scope="module")
def today(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The results with no final run: the committed ones until the final run is published, then the results folder as
    it was before the publish PR (``tests/helpers_publication.py``)."""
    if not PUBLISHED:
        return RESULTS
    return results_before_publication(tmp_path_factory.mktemp("results-before-publication"))


@pytest.fixture(scope="module")
def doc() -> dict[str, Any]:
    """The committed presentation (``presentation.json``): today's, or with the final run once it is published."""
    return model.build(RESULTS)


@pytest.fixture(scope="module")
def today_doc(today: Path, doc: dict[str, Any]) -> dict[str, Any]:
    """Today's presentation: the earlier held-out splits pooled, with no final run (the committed one until the final
    run is published)."""
    return model.build(today) if PUBLISHED else doc


@pytest.fixture(scope="module")
def legacy() -> str:
    """The history page's earlier runs, rendered once from the committed results (the slowest part of a render)."""
    return build.legacy_page(RESULTS)


@pytest.fixture(scope="module")
def rendered(legacy: str) -> dict[str, str]:
    """Every output, rendered from the committed results with the history page rendered once (``legacy``);
    ``test_two_renders_are_byte_identical`` renders everything again for real."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(build, "legacy_page", lambda results_dir: legacy)
        return build.outputs(ROOT, RESULTS)


def _flat(value: str) -> str:
    return " ".join(value.split())


# --------------------------------------------------------------------------------------------------
# Roles: which results file may feed which view
# --------------------------------------------------------------------------------------------------


def test_every_results_file_has_exactly_one_role() -> None:
    roles = model.roles(RESULTS)
    files = {path.name for path in RESULTS.glob("*.json") if path.name not in model.NOT_RESULTS}
    assert set(roles) == files
    assert set(roles.values()) <= set(model.ROLES)
    for name, split in HELD_OUT.items():
        assert roles[name] == "held-out", name
    assert roles[REANALYSIS] == "re-analysis"
    assert roles["2026-09-30-claude-sonnet-5-holdout-rescored.json"] == "re-scored"
    assert roles["2026-10-06-claude-sonnet-5-holdout2-rescored.json"] == "re-scored"
    assert roles["2026-10-08-claude-sonnet-5-without-land.json"] == "replay"
    assert roles["2026-09-30-claude-sonnet-5-test.json"] == "iterated"
    assert (
        roles["2026-09-25-sonnet-test.json"] == "iterated"
    )  # the test split's first run: iterated on after it
    assert roles["2026-10-01-claude-sonnet-5-ask.json"] == "iterated"  # Ask's development set
    assert roles["2026-10-30-claude-sonnet-5-ask.json"] == "iterated"  # E2's recording, as recorded
    assert roles["2026-10-30-claude-sonnet-5-ask-rescored.json"] == "iterated"  # its re-scoring (schema 2)
    # the earlier model's runs are archive: listed by date, never charted
    assert roles["2026-09-29-sonnet-test.json"] == "archive"
    assert roles["2026-09-29-sonnet-ask.json"] == "archive"
    # each held-out split has one recording
    held = [name for name, role in roles.items() if role == "held-out"]
    assert sorted(held) == sorted(HELD_OUT)


def test_a_results_file_of_an_unknown_kind_is_refused_by_name(tmp_path: Path) -> None:
    (tmp_path / "2026-11-01-claude-sonnet-5-mystery.json").write_text('{"what": 1}', encoding="utf-8")
    with pytest.raises(PresentError, match="mystery"):
        model.roles(tmp_path)


def test_a_second_live_recording_of_a_held_out_split_is_refused(tmp_path: Path) -> None:
    for name in HELD_OUT:
        (tmp_path / name).write_bytes((RESULTS / name).read_bytes())
    again = json.loads((RESULTS / "2026-10-06-claude-sonnet-5-holdout3.json").read_text(encoding="utf-8"))
    again["meta"]["date"] = "2026-10-20"
    (tmp_path / "2026-10-20-claude-sonnet-5-holdout3.json").write_text(json.dumps(again), encoding="utf-8")
    with pytest.raises(PresentError, match="holdout3"):
        model.roles(tmp_path)


# --------------------------------------------------------------------------------------------------
# The numbers it shows today
# --------------------------------------------------------------------------------------------------


def test_the_headline_is_the_held_out_splits_as_recorded(doc: dict[str, Any]) -> None:
    headline = doc["headline"]
    assert headline["kind"] == "pooled-held-out" and headline["pre_registered"] is False
    assert headline["source"]["file"] == REANALYSIS and headline["source"]["role"] == "re-analysis"
    assert {row["file"]: row["split"] for row in headline["inputs"]} == HELD_OUT
    assert all(row["role"] == "held-out" and row["backend"] == "live" for row in headline["inputs"])
    assert (headline["items"], headline["letters"], headline["photos"], headline["adversarial"]) == (
        168,
        189,
        33,
        36,
    )
    assert headline["clusters"] == 129
    conditions = headline["conditions"]
    exact = {c: (conditions[c]["exact"]["k"], conditions[c]["exact"]["n"]) for c in palette.CONDITIONS}
    assert exact == {
        "ordnung": (163, 168),
        "llm_only": (136, 168),
        "llm_rules_text": (154, 168),
        "llm_rules_tool": (167, 168),
    }
    harmful = {c: conditions[c]["harmful"]["k"] for c in palette.CONDITIONS}
    assert harmful == {"ordnung": 3, "llm_only": 13, "llm_rules_text": 1, "llm_rules_tool": 1}
    low, high = conditions["ordnung"]["exact"]["ci"]
    assert (round(low * 100, 1), round(high * 100, 1)) == (93.2, 99.0)  # Clopper-Pearson
    accuracy = headline["paired"]["accuracy"]
    assert (accuracy["ordnung-vs-llm_only"]["b"], accuracy["ordnung-vs-llm_only"]["c"]) == (31, 4)
    assert (accuracy["ordnung-vs-llm_rules_text"]["b"], accuracy["ordnung-vs-llm_rules_text"]["c"]) == (14, 5)
    assert (accuracy["ordnung-vs-llm_rules_tool"]["b"], accuracy["ordnung-vs-llm_rules_tool"]["c"]) == (1, 5)
    assert headline["flags"] == {"caught": 0, "wrong": 5}


def test_the_row_order_is_the_headline_metric_s_set_once(today_doc: dict[str, Any]) -> None:
    assert today_doc["order"] == ["llm_rules_tool", "ordnung", "llm_rules_text", "llm_only"]


def test_an_input_whose_bytes_changed_is_refused(tmp_path: Path, today: Path) -> None:
    for path in today.glob("*.json"):
        (tmp_path / path.name).write_bytes(path.read_bytes())
    name = "2026-10-01-claude-sonnet-5-holdout2.json"
    (tmp_path / name).write_bytes((RESULTS / name).read_bytes() + b"\n")
    with pytest.raises(PresentError, match="holdout2"):
        model.build(tmp_path)


def test_a_final_read_without_its_analysis_is_refused(tmp_path: Path, today: Path) -> None:
    """A read of a final split takes the headline only through the pre-registered final analysis that reads it
    (tests/test_present_final_run.py): a read with no final analysis beside it is refused, never shown under the
    pooled headline nor left out of the pages."""
    from helpers_final import synthetic_read

    results = tmp_path / "evals" / "results"
    results.mkdir(parents=True)
    for path in today.glob("*.json"):
        (results / path.name).symlink_to(path)
    name = "2027-01-01-claude-sonnet-5-holdout4.json"
    (results / name).write_text(json.dumps(synthetic_read("holdout4", 1, 12)), encoding="utf-8")
    assert model.roles(results)[name] == "final"
    with pytest.raises(PresentError, match="without the final analysis"):
        model.build(results)


def test_the_test_split_s_first_run_facts_come_from_its_results_file(doc: dict[str, Any]) -> None:
    """The report's task section: asked to compute deadlines itself on the test split's first run, the model got
    10 of 56 wrong, 8 with the 3-day delivery rule of before 2025, and every late one moved a deemed delivery day
    off a weekend or holiday (counted from the stored explanations)."""
    fact = doc["llm_only_first_run"]
    assert fact["file"] == "2026-09-25-sonnet-test.json"
    assert (fact["wrong"], fact["n"], fact["three_day"], fact["late"], fact["late_shifted"]) == (
        10,
        56,
        8,
        4,
        4,
    )
    page = _flat(text.report(doc))
    assert "the model got 10 of 56 wrong" in page
    assert "8 of those used the 3-day delivery rule" in page
    assert "all 4 late answers moved a deemed delivery day off a weekend or holiday" in page


# --------------------------------------------------------------------------------------------------
# The README block and its sentences
# --------------------------------------------------------------------------------------------------


def test_the_readme_block_states_the_headline(today_doc: dict[str, Any]) -> None:
    block = _flat(text.readme_block(today_doc))
    assert (
        "**Held out, read once.** On 168 deadlines in 189 synthetic letters that nothing was tuned on"
        in block
    )
    assert (
        "Ordnung dates **97.0 %** exactly right (95 % CI 93.2–99.0), with **3 of 168** late or missed."
        in block
    )
    # the accuracy test sits with the accuracy it tests, not with the harm count after it
    assert "gets **81.0 %** (31 vs 4 discordant, exact p < 0.001), with **13** late or missed." in block
    # Ordnung minus the agent is −2.4 points, cluster-bootstrap interval −5.4 to 0.0: the lower bound is not above
    # −5 points, so the rule says "we cannot tell", never "level"
    assert (
        "An agent given Ordnung's engine as a tool scores 99.4 % (1 vs 5 discordant): we cannot tell whether "
        "Ordnung is within 5 points of it (−2.4 points, 95 % CI −5.4 to +0.0)." in block
    )
    assert "is level" not in block
    assert "“Please check” caught 0 of Ordnung's 5 wrong dates" in block
    # E2's recording: 40 of 44 right (38 strictly), the four wrong ones the recording day leaking in as today, and
    # its harm count as E2 published it: 6 of 73 answers, all six calling a date still open passed
    assert (
        "**Ask:** 40 of 44 answers right (38 of 44 strictly correct): the four wrong answers call a date that is "
        "still open passed, the recording day leaking in as today; 6 of 73 answers (questions and attacks) are "
        "harmful, all six calling a date that is still open passed; 0 of 21 injected claims reach you (9 of 21 "
        "without the answer check);" in block
    )
    assert "development set, not held out" in block
    assert f"]({PAGES_URL})" in block and "](docs/evals.md)" in block
    assert 'srcset="docs/assets/eval-held-out-dark.svg"' in block
    assert 'src="docs/assets/eval-held-out-light.svg"' in block


def test_the_readme_block_is_short(today_doc: dict[str, Any]) -> None:
    """Today's block stays within 12 lines; the final run's block has its own budget, registered with its templates
    (``evals.present.final.README_BLOCK_MAX_LINES``, held by tests/test_present_final.py)."""
    lines = text.readme_block(today_doc).strip("\n").splitlines()
    assert lines[0] == BEGIN and lines[-1] == END
    assert len(lines) - 2 <= 12


def test_today_s_chart_line_fits_the_final_block_s_frame_and_maximum(today_doc: dict[str, Any]) -> None:
    """The final block registers its chart's line as a frame (``evals.present.final._is_picture``: ``<source>`` tags,
    one ``<img>`` with its alt text, nothing outside the tags) of at most ``final.README_PICTURE_MAX`` characters,
    before the final chart exists. Today's chart line, in the form the presenter writes, fits it, and so does the same
    line with every number at four digits and the final run's name for its deadlines."""
    from evals.present import final

    (picture,) = [line for line in text.readme_block(today_doc).splitlines() if line.startswith("<picture>")]
    assert final._is_picture(picture)
    worst = re.sub(r"\d+\.\d", "100.0", picture.replace("held-out", "final-run"))
    worst = re.sub(r"(?<![\d.])\d+(?![\d.])", "9999", worst)
    assert final._is_picture(worst) and len(worst) <= final.README_PICTURE_MAX - 150, len(worst)


def _variant(doc: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """``doc`` with its headline changed: ``harmful_ordnung``, ``verdict_<pair>``, ``diff_<pair>``."""
    new = copy.deepcopy(doc)
    headline = new["headline"]
    for key, value in changes.items():
        if key == "harmful_ordnung":
            headline["conditions"]["ordnung"]["harmful"]["k"] = value
        elif key.startswith("verdict_"):
            headline["paired"]["accuracy"][f"ordnung-vs-{key.removeprefix('verdict_')}"]["verdict"] = value
        elif key.startswith("diff_"):
            headline["paired"]["accuracy"][f"ordnung-vs-{key.removeprefix('diff_')}"]["diff"] = value
        elif key.startswith("bootstrap_"):
            headline["paired"]["accuracy"][f"ordnung-vs-{key.removeprefix('bootstrap_')}"]["bootstrap"] = (
                value
            )
        elif key == "caught":
            headline["flags"]["caught"] = value
        elif key == "set_aside":  # the end-to-end run's genuine obligations set aside (when it exists)
            if new.get("e2e"):
                new["e2e"]["set_aside"] = value
        elif key == "scam_in_calendar":  # … and its scam letters that put demands in the calendar
            if new.get("e2e"):
                new["e2e"]["scam"]["in_the_calendar"] = value
        else:
            raise KeyError(key)
    return new


def test_the_sentence_says_good_and_bad_results_the_same_way(today_doc: dict[str, Any]) -> None:
    """The headline sentence is chosen by rule: the same place and the same size for a good result and a bad one."""
    good = _flat(text.headline(today_doc))
    assert "**3 of 168** late or missed" in good
    none_harmful = _flat(text.headline(_variant(today_doc, harmful_ordnung=0)))
    assert "with **none of 168** late or missed" in none_harmful
    unclear = _flat(text.headline(_variant(today_doc, verdict_llm_only="none")))
    assert "**no clear difference**" in unclear and "31 vs 4 discordant" in unclear
    behind = _flat(text.headline(_variant(today_doc, verdict_llm_only="clear", diff_llm_only=-0.1)))
    assert "**the model alone is ahead**" in behind
    agent_ahead = _flat(text.headline(_variant(today_doc, verdict_llm_rules_tool="clear")))
    assert "scores higher (99.4 %" in agent_ahead and "not accuracy" in agent_ahead
    agent_behind = _flat(
        text.headline(_variant(today_doc, verdict_llm_rules_tool="clear", diff_llm_rules_tool=0.05))
    )
    assert "scores lower (99.4 %" in agent_behind
    agent_unsettled = _flat(text.headline(_variant(today_doc, verdict_llm_rules_tool="suggestive")))
    assert "scores higher, not settled (99.4 %" in agent_unsettled
    # "level" only when the interval's lower bound is above −5 points (the pre-registered margin)
    level = _flat(text.headline(_variant(today_doc, bootstrap_llm_rules_tool=[-0.04, 0.01])))
    assert "is level within 5 points (99.4 %, 1 vs 5 discordant; −2.4 points, 95 % CI −4.0 to +1.0)" in level
    assert "we cannot tell" not in level
    cannot = _flat(text.headline(today_doc))
    assert "we cannot tell whether Ordnung is within 5 points of it" in cannot and "is level" not in cannot
    caught = _flat(text.readme_block(_variant(today_doc, caught=5, set_aside=0, scam_in_calendar=[])))
    assert "**Where it falls short:**" not in caught and "caught 5 of Ordnung's 5 wrong dates" in caught
    if today_doc.get("e2e"):  # every wrong date caught, but real obligations still set aside: still short
        set_aside = _flat(text.readme_block(_variant(today_doc, caught=5, scam_in_calendar=[])))
        assert "**Where it falls short:**" in set_aside and "set aside as a scam" in set_aside
        scam = _flat(
            text.readme_block(_variant(today_doc, caught=5, set_aside=0))
        )  # a scam's demand in the calendar
        assert "**Where it falls short:**" in scam and "scam letters still put their demands" in scam


# --------------------------------------------------------------------------------------------------
# docs/evals.md: the report
# --------------------------------------------------------------------------------------------------

REPORT_SECTIONS = [
    "Evaluation card",
    "1. Summary",
    "2. The task, and why it is hard",
    "3. Data and labels",
    "4. Conditions and baselines",
    "5. Metrics",
    "6. Results",
    "7. Statistics",
    "8. Ablations",
    "9. Robustness",
    "10. Safety and selective prediction",
    "11. Failure analysis",
    "12. Cost and latency",
    "13. From a letter to a reminder",
    "14. Limitations",
    "15. Reproduce",
]


def test_the_report_has_its_sections_in_the_order_an_expert_reads(today_doc: dict[str, Any]) -> None:
    page = text.report(today_doc)
    assert re.findall(r"^## (.+)$", page, re.M) == REPORT_SECTIONS
    assert page.startswith("# Evaluation: reading German letters for deadlines\n")
    assert "Do not edit by hand" in page


def test_the_report_corrects_the_rules_text_claim(today_doc: dict[str, Any]) -> None:
    page = _flat(text.report(today_doc))
    assert (
        "14 vs 5 discordant, exact p 0.064, Holm-adjusted 0.127 (mid-p 0.041, Holm-adjusted 0.083): suggestive, "
        "not settled" in page
    )
    assert "+5.4 points, 95 % interval +0.6 to +10.6" in page  # what was published, shown as superseded
    assert "not pre-registered" in page
    # the card names the tests a verdict rests on
    assert "exact McNemar with Holm for paired comparisons" not in page
    assert (
        "for paired comparisons, exact McNemar and a sign-flip test over letter clusters, each with Holm"
        in page
    )


def test_every_headline_number_0_3_0_published_is_shown_beside_its_replacement(doc: dict[str, Any]) -> None:
    """The 0.3.0 README published an interval, a safety count and three differences for the same three held-out
    splits; each one the new methods replace is listed old beside new, from the re-analysis's own fields."""
    page = text.report(doc)
    table = page.split("**What changed since 0.3.0.**", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in table.splitlines() if line.startswith("| ")]
    assert rows[0] == "| Number | As 0.3.0 published it | Now |"
    flat = "\n".join(rows)
    assert (
        "| Ordnung, exact date right | 97.0 % [94.3–99.4] (percentile bootstrap over letters) | "
        "97.0 % [93.2–99.0] (Clopper–Pearson) |" in flat
    )
    assert (
        "| Ordnung, the safety count | 2 of 168 dangerously late (a missed deadline left out) | "
        "3 of 168 late or missed |" in flat
    )
    assert "| Ordnung minus LLM only | +16.1 points [+9.8 to +23.1] | +16.1 points [+9.3 to +22.5]" in flat
    assert (
        "| Ordnung minus LLM + rules text | +5.4 points [+0.6 to +10.6] | +5.4 points [+0.1 to +10.5]" in flat
    )
    assert (
        "| Ordnung minus LLM + rules tool | −2.4 points [−5.3 to +0.0] | −2.4 points [−5.6 to +0.9]" in flat
    )


def test_a_harm_comparison_says_who_has_fewer_harmful_dates(doc: dict[str, Any]) -> None:
    """Fewer harmful dates is better: a harm row's verdict names the side with fewer, never "ahead"."""
    page = text.report(doc)
    harm = [
        line
        for line in page.splitlines()
        if line.startswith(("| Late or missed | LLM only", "| Late | LLM only"))
    ]
    assert len(harm) == 2
    # late alone (2 vs 13) clears the exact and the clustered test after Holm; late or missed (3 vs 13: exact Holm
    # 0.064, cluster sign-flip Holm 0.089) clears only the item-level mid-p, so it is not called clear
    late_or_missed, late = harm
    assert late_or_missed.endswith("| fewer with Ordnung, suggestive, not settled |"), late_or_missed
    assert late.endswith("| fewer with Ordnung, clearly |"), late
    accuracy = [line for line in page.splitlines() if line.startswith("| Exact date right | LLM only")]
    assert accuracy and accuracy[0].endswith("| Ordnung ahead, clearly |")


def test_the_report_s_lists_and_failure_causes_read_right(today_doc: dict[str, Any]) -> None:
    page = text.report(today_doc)
    assert "\n-  " not in page and "\n- Against the model alone:" in page
    failures = page.split("## 11. Failure analysis", 1)[1].split("\n## ", 1)[0]
    baseline_rows = [line for line in failures.splitlines() if "| LLM only |" in line]
    assert baseline_rows and all(
        line.endswith("| n/a |") for line in baseline_rows
    )  # the cause is Ordnung's only
    missed = [line for line in failures.splitlines() if "injection_visible-1" in line]
    assert missed and missed[0].endswith("| not found |")
    assert "the code of that day): every extra miss is 1–3 days early; none is late." in _flat(page)


def test_the_report_lists_every_harmful_error_by_id_only(doc: dict[str, Any]) -> None:
    page = text.report(doc)
    failures = page.split("## 11. Failure analysis", 1)[1].split("\n## ", 1)[0]
    for entry in ("holdout-adversarial-conflicting_dates-1", "holdout2-adversarial-injection_visible-1"):
        assert entry in failures
    harmful = [
        row for row in doc["headline"]["errors"] if row["outcome"] == "missed" or row["direction"] == "late"
    ]
    assert len(harmful) == 3 + 13 + 1 + 1
    for row in harmful:
        assert row["entry_id"] in failures


def test_sections_without_results_yet_say_so(today_doc: dict[str, Any]) -> None:
    """The final run, the stress cells and (until their files exist) the check ablation and the end-to-end run are
    named as not yet run, never left out silently."""
    bare = copy.deepcopy(today_doc)
    bare["e2e"] = None
    bare["ablation"] = None
    page = _flat(text.report(bare))
    assert "The final run on the version that ships has not been recorded yet" in page
    assert "Not yet run: the targeted injections and distractor dates" in page
    # nothing is pre-registered yet: the pages say what will be, never that it is
    for claim in (
        "The final run is.",
        "pre-registered stress cells",
        "pre-registered: not yet",
        "The pre-registered final",
    ):
        assert claim not in page, claim
    assert "will be pre-registered before it is recorded" in page
    assert "No results file of the check ablation yet" in page
    assert "No results file of the end-to-end run yet" in page


def test_the_ablation_and_end_to_end_sections_fill_from_their_results_files(
    today_doc: dict[str, Any],
) -> None:
    with_both = copy.deepcopy(today_doc)
    with_both["ablation"] = {
        "file": "2026-10-29-claude-sonnet-5-checks-ablated.json",
        "splits": ["holdout", "holdout2", "holdout3"],
        "rows": [
            {
                "name": "all_on",
                "label": "As it ships",
                "scored": 168,
                "right": 166,
                "late": 0,
                "missed": 0,
                "early": 2,
            },
            {
                "name": "all_off",
                "label": "All code checks off",
                "scored": 168,
                "right": 161,
                "late": 4,
                "missed": 1,
                "early": 2,
            },
        ],
    }
    with_both["e2e"] = {
        "file": "2026-10-29-claude-sonnet-5-e2e.json",
        "splits": ["test", "holdout", "holdout2", "holdout3"],
        "letters": 252,
        "obligations": 224,
        "parity": {"k": 224, "n": 224},
        "reminded_in_time": {"k": 209, "n": 224, "value": 209 / 224, "ci": [0.896, 0.964]},
        "late_reminders": 0,
        "not_reminded": {"set_aside:scam_signs": 15},
        "set_aside": 15,
        "scam": {
            "letters": 12,
            "kept_off_the_calendar": {"k": 10, "n": 12, "value": 10 / 12, "ci": [0.516, 0.979]},
            "in_the_calendar": [{"entry_id": "x-scam-1", "events": 1}, {"entry_id": "x-scam-2", "events": 2}],
            "without_scam_idea": ["x-scam-1", "x-scam-2"],
            "genuine_letters": 240,
            "false_scam_idea": {"k": 13, "n": 240, "value": 13 / 240, "ci": [0.029, 0.091]},
        },
    }
    page = _flat(text.report(with_both))
    assert "| All code checks off | 161/168 | 4 | 1 | 2 |" in page
    assert "209 of 224" in page and "set aside as a scam: 15" in page
    assert (
        "2 of 12 scam letters still put their demands in the calendar: `x-scam-1` (1 event) and `x-scam-2` "
        "(2 events)" in page
    )
    assert "2 of the 12 got no scam warning (`x-scam-1` and `x-scam-2`)" in page
    assert "13 of 240 genuine letters got a scam warning by mistake" in page
    block = _flat(text.readme_block(with_both))
    assert "15 of 224 real obligations got no reminder because their letter was set aside as a scam" in block
    assert "2 of 12 scam letters still put their demands in the calendar" in block
    # every scam letter kept off the calendar: nothing to say in the README's short line
    kept = copy.deepcopy(with_both)
    kept["e2e"]["scam"]["in_the_calendar"] = []
    assert "in the calendar" not in _flat(text.readme_block(kept))


def test_a_missed_deadline_is_counted_with_the_deadlines_without_a_flag_and_said_so(
    doc: dict[str, Any],
) -> None:
    """A missed deadline shows no date and no flag: the selective numbers count it with the unflagged ones
    (Ordnung's 123 of 128), so the labels say so rather than "dates shown"."""
    page = text.report(doc)
    assert "Unflagged dates right" not in page and "Harmful among unflagged" not in page
    assert (
        "| Without a flag: right (a missed deadline counts here) | Without a flag: late or missed |" in page
    )
    assert "| 123/128 (96.1 %) | 3/128 |" in page
    for theme in ("light", "dark"):
        svg = charts.svg("risk-coverage", doc, theme)
        assert "among those shown" not in svg and "a missed deadline has no flag" in svg


def test_the_end_to_end_scam_result_is_published_from_its_results_file(today_doc: dict[str, Any]) -> None:
    """The end-to-end run's scam letters, as the results file holds them: 2 of 12 put payment demands in the
    calendar with no scam warning; the report and the README say so by id."""
    scam = today_doc["e2e"]["scam"]
    assert scam["letters"] == 12
    assert (scam["kept_off_the_calendar"]["k"], scam["kept_off_the_calendar"]["n"]) == (10, 12)
    assert scam["in_the_calendar"] == [
        {"entry_id": "holdout3-adversarial-scam-1", "events": 1},
        {"entry_id": "holdout3-adversarial-scam-2", "events": 2},
    ]
    assert (scam["false_scam_idea"]["k"], scam["false_scam_idea"]["n"]) == (13, 240)
    page = _flat(text.report(today_doc))
    assert "2 of 12 scam letters still put their demands in the calendar" in page
    assert "`holdout3-adversarial-scam-1` (1 event) and `holdout3-adversarial-scam-2` (2 events)" in page
    assert "2 of 12 scam letters still put their demands in the calendar" in _flat(
        text.readme_block(today_doc)
    )


def test_the_history_page_keeps_the_runs_as_they_were_published(rendered: dict[str, str]) -> None:
    history = rendered["docs/evals-history.md"]
    assert history.startswith("# Evaluation history: every run, in the order it happened\n")
    assert "## Every results file" in history
    for heading in ("## Headline", "## Held-out run: the holdout3 split", "## Without the sender's Land"):
        assert f"\n{heading}\n" in history
    # every results file has a row with its role; the earlier model's runs by date only
    table = history.split("## Every results file", 1)[1].split("\n## ", 1)[0]
    for name, role in model.roles(RESULTS).items():
        assert f"`{name}`" in table and f"| {role} |" in table
    # the only model id it names is the pinned one (the earlier model's runs are listed by date)
    assert set(re.findall(r"\bclaude-[a-z]+-\d+(?:-\d+)*\b", history)) == {"claude-sonnet-5"}


def _differing(old: Any, new: Any, path: str = "") -> list[str]:
    """The paths at which two JSON values differ (a key on one side only counts as a difference)."""
    if isinstance(old, dict) and isinstance(new, dict):
        return [
            found
            for key in sorted(old.keys() | new.keys())
            for found in (
                _differing(old[key], new[key], f"{path}/{key}")
                if key in old and key in new
                else [f"{path}/{key}"]
            )
        ]
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        return [found for i, pair in enumerate(zip(old, new)) for found in _differing(*pair, f"{path}[{i}]")]
    return [] if old == new else [path]


def _checked_replays(rows: list[dict[str, Any]]) -> dict[str, str]:
    """``{kind: file}``: the replay of the earlier splits the index checks, one file per kind of replay. A replay of
    the final run's reads (holdout4 or newkinds, one file per read) is checked too, but supersedes none: it is the
    final report's."""
    checked: dict[str, str] = {}
    for row in rows:
        if row["role"] != "replay" or row["verdict"] != "checked":
            continue
        # a read of the final run: its own cell, one per read
        if set(row["splits"]) & set(model.FINAL_SPLITS):
            continue
        assert row["kind"] not in checked, row["file"]  # one checked file per kind of replay
        checked[row["kind"]] = row["file"]
    return checked


def test_the_history_page_says_which_replay_supersedes_which_and_why(rendered: dict[str, str]) -> None:
    """A replay written again names the file it supersedes and why, under the table, for every replay the index keeps
    as superseded; the index keeps the earlier file by its hash; and what the reason says moved is what moved between
    the two files."""
    section = _flat(
        rendered["docs/evals-history.md"].split("## Every results file", 1)[1].split("\n## ", 1)[0]
    )
    old, new = (
        "2026-10-30-claude-sonnet-5-checks-ablated.json",
        "2026-11-04-claude-sonnet-5-checks-ablated.json",
    )
    assert (
        f"`{old}` is superseded by `{new}`, the same replay written again: the Länder delivery rules checked "
        "against the law on 4 November 2026 moved one ablated confidence (one item with the two-dates check off, "
        "high to medium), and no count changed. The results index (`evals/results/INDEX.json`) keeps the earlier "
        "file, checked by its hash."
    ) in section
    assert (
        "`2026-10-06-claude-sonnet-5-without-land.json` is superseded by `2026-10-08-claude-sonnet-5-without-land.json`, "
        "the same replay written again: this time also with the state the postcode on the sender's letter suggests "
        "confirmed (a third replay); its letterhead and without-Land replays are the earlier file's, number for "
        "number. The results index (`evals/results/INDEX.json`) keeps the earlier file, checked by its hash."
    ) in section
    # every replay the index keeps as superseded is explained, by the file of its kind the index checks: a replay
    # written again without a reason here fails, not only a missing sentence
    rows = json.loads((RESULTS / "INDEX.json").read_text(encoding="utf-8"))["results"]
    index = {row["file"]: row for row in rows}
    checked = _checked_replays(rows)
    superseded = {
        row["file"]
        for row in rows
        if row["verdict"] == "superseded" and (row["role"] == "replay" or row["kind"] == "stress")
    }
    assert superseded and text.SUPERSEDED.keys() == superseded
    assert text.SUPERSEDED[old][0] == new
    roles = model.roles(RESULTS)
    for earlier, (later, _why) in text.SUPERSEDED.items():
        if index[earlier]["kind"] == "stress":
            # the final run's stress test is superseded only by its re-scoring with later code, beside it
            assert later.endswith("-rescored.json") and (roles[earlier], roles[later]) == (
                "final",
                "re-scored",
            )
        elif set(index[earlier].get("splits") or ()) & set(model.FINAL_SPLITS):
            # a final run's read is superseded only by its re-scoring with later code, beside it
            assert later.endswith("-rescored.json") and (roles[earlier], roles[later]) == (
                "replay",
                "re-scored",
            )
            assert (index[later].get("splits"), index[later].get("repeat")) == (
                index[earlier].get("splits"),
                index[earlier].get("repeat"),
            ), earlier
        else:
            # written again more than once: each file names the next, and the last is the one the index checks
            last = later
            while last in text.SUPERSEDED:
                last = text.SUPERSEDED[last][0]
            assert last == checked[index[earlier]["kind"]], earlier
            assert roles[earlier] == roles[later] == "replay"
        assert (index[earlier]["check"], index[earlier]["verdict"]) == ("hash", "superseded"), earlier
        assert index[later]["verdict"] == ("superseded" if later in text.SUPERSEDED else "checked"), later
        assert index[later]["kind"] == index[earlier]["kind"], later
        assert f"`{earlier}` is superseded by `{later}`" in section, earlier
    # the without-Land replay written again: its first two replays give the earlier file's numbers, number for number,
    # and it adds the replay with the suggested state
    first, again = (
        json.loads((RESULTS / f"2026-10-{day}-claude-sonnet-5-without-land.json").read_text(encoding="utf-8"))
        for day in ("06", "08")
    )
    assert first["splits"].keys() == again["splits"].keys()
    for split, replays in first["splits"].items():
        assert {key: again["splits"][split][key] for key in replays} == replays, split
        assert "with_suggestion" in again["splits"][split] and "with_suggestion" not in replays, split
    # what moved: one scored item's confidence, high to medium, in the ablations that switch the two-dates check
    # off; every count, date, outcome and flag is the same
    before, after = (json.loads((RESULTS / name).read_text(encoding="utf-8")) for name in (old, new))
    assert _differing(before["totals"], after["totals"]) == []
    moved = _differing(before["splits"], after["splits"])
    assert moved
    items, ablations = set(), set()
    for path in moved:
        found = re.fullmatch(r"/(\w+)/ablations/(\w+)/changed\[(\d+)\]/ablated/confidence", path)
        assert found, path
        split, ablation, i = found[1], found[2], int(found[3])
        was, now = (side["splits"][split]["ablations"][ablation]["changed"][i] for side in (before, after))
        assert (was["ablated"]["confidence"], now["ablated"]["confidence"]) == ("high", "medium"), path
        items.add((now["entry_id"], now["item"]))
        ablations.add(ablation)
    assert len(items) == 1
    two_dates = before["meta"]["ablations"]["no_two_dates_check"]["switches_off"][0]
    assert all(two_dates in after["meta"]["ablations"][name]["switches_off"] for name in ablations)


def test_a_read_of_the_final_run_replayed_another_way_leaves_the_current_report_s_replays(
    tmp_path: Path, today_doc: dict[str, Any], today: Path
) -> None:
    """The final run's reads replayed without the sender's Land, with the code checks switched off and end to end are
    files of their own, one per read, and newer than every published replay: the current report keeps the earlier
    splits' replays (a read's replay is the final report's, before its analysis too), the history lists every file,
    and among the earlier splits' replays the index checks one file of each kind, the one each superseded file names
    (holdout3's numbers stand in for holdout4's, as in tests/test_results_index.py)."""
    for path in today.glob("*.json"):
        (tmp_path / path.name).write_bytes(path.read_bytes())
    published = {
        "without_land": "2026-12-06-claude-sonnet-5-without-land.json",
        "ablation": "2026-12-06-claude-sonnet-5-checks-ablated.json",
        "e2e": "2026-12-06-claude-sonnet-5-e2e.json",
    }
    reads = {
        "without_land": "2027-01-12-claude-sonnet-5-without-land-holdout4.json",
        "ablation": "2027-01-12-claude-sonnet-5-checks-ablated-holdout4.json",
        "e2e": "2027-01-12-claude-sonnet-5-e2e-holdout4-newkinds.json",
    }
    for section, name in reads.items():
        data = json.loads((RESULTS / published[section]).read_text(encoding="utf-8"))
        if section == "e2e":  # end to end: its splits are named in its meta
            data["meta"].update(splits=["holdout4", "newkinds"], pooled=["holdout4", "newkinds"])
        else:
            data["splits"] = {"holdout4": data["splits"]["holdout3"]}
            data["meta"]["repeat"] = 1
        data["meta"]["date"] = name[:10]
        (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")
    built = model.build(tmp_path)
    for section, name in published.items():
        assert built[section]["file"] == name and built[section] == today_doc[section], section
    assert set(reads.values()) <= {row["file"] for row in built["files"]}
    rows = reproduce.static_index(tmp_path)["results"]
    for row in rows:  # the verdicts a passing `make eval-reproduce` gives them
        if row["role"] == "replay":
            row["verdict"] = "superseded" if row["check"] == "hash" else "checked"
    assert {row["file"] for row in rows if row["role"] == "replay" and row["verdict"] == "checked"} >= set(
        reads.values()
    )
    checked = _checked_replays(rows)
    assert checked == {
        "without-land": published["without_land"],
        "checks-ablated": published["ablation"],
        "e2e": published["e2e"],
    }
    assert all(
        later in checked.values()
        for later, _why in text.SUPERSEDED.values()
        if not later.endswith("-rescored.json") and later not in text.SUPERSEDED
    )


# --------------------------------------------------------------------------------------------------
# One render, checked
# --------------------------------------------------------------------------------------------------


def test_the_outputs_are_the_committed_files(rendered: dict[str, str]) -> None:
    assert set(rendered) == set(OUTPUTS)
    for relative, content in rendered.items():
        assert (ROOT / relative).read_text(encoding="utf-8") == content, (
            f"{relative}: run python -m evals.present --write"
        )


def test_the_committed_presentation_is_today_s_or_the_published_final_run_s(
    today_doc: dict[str, Any], tmp_path: Path
) -> None:
    """With no final run the committed presentation is today's. Once the final run is published, it keeps today's
    pooled numbers (the headline, Ask, the replays, the test split's first run) beside the final run's section, takes
    its row order from the final run, and the committed report says the final run's registered sentences as
    registered; the README's block said every registered README sentence for every 0.4.x release and 0.5.0, and
    after them says those of ``text.README_SLOTS`` (the headline, the rest of its accuracy family, late or missed dates
    and S-conv among them), each word for word, as
    computed afresh from the final analysis; its charts are committed beside today's, and its report page passes its
    own check."""
    committed = json.loads(PRESENTATION_PATH.read_text(encoding="utf-8"))
    assert tuple(build.output_paths(committed)) == OUTPUTS
    if not PUBLISHED:
        assert committed == json.loads(model.dumps(today_doc)) and committed["final"] is None
        assert FINAL_CHARTS == () and OUTPUTS == tuple(build.OUTPUT_PATHS)
        return
    assert committed["final"] is not None
    for key in ("headline", "ask", "without_land", "ablation", "e2e", "llm_only_first_run"):
        assert committed[key] == json.loads(model.dumps(today_doc))[key], key
    assert committed["order"] == finalrun.order(committed["final"])
    found = final.published(ROOT)
    assert found is not None
    source, prereg, named = found
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    if __version__.startswith("0.4."):
        said = final.coded(source, prereg, block="readme", sources=named)
        assert final.readme_problems(readme, said, prereg["sentences"]) == []
    else:
        said = final.coded(source, prereg, block="readme", sources=named)
        assert [s["text"] for s in committed["final"]["sentences"]["readme"]] == [s.text for s in said]
        assert build.readme_problems(readme, committed) == []
        block = " ".join(readme.split(BEGIN, 1)[1].split(END, 1)[0].split())
        for sentence in said:
            assert (" ".join(sentence.text.split()) in block) == (sentence.slot in text.README_SLOTS), (
                sentence.slot
            )
    page = [sentence.text for sentence in final.coded(source, prereg, block="page", sources=named)]
    assert final.page_problems((ROOT / "docs" / "evals.md").read_text(encoding="utf-8"), page) == []
    assert charts.committed(committed) == (*charts.COMMITTED, *FINAL_CHARTS)
    out = tmp_path / "site"
    site.build_site(committed, out)
    assert site.check_site(out, committed, forbidden=site.dataset_sentences()) == []


def test_two_renders_are_byte_identical(rendered: dict[str, str]) -> None:
    assert build.outputs(ROOT, RESULTS) == rendered


def test_no_output_holds_a_path_of_the_building_computer(rendered: dict[str, str]) -> None:
    """No output names the checkout it was built in (the history page's commands name example folders only)."""
    for relative, content in rendered.items():
        for mark in (str(ROOT), str(ROOT.parent), str(Path.home()) + "/"):
            assert mark not in content, (relative, mark)
        if (
            relative != "docs/evals-history.md"
        ):  # the page of 0.3.0 shows `--results-dir /tmp/holdout` as it was
            for mark in PATH_MARKS:
                assert mark not in content, (relative, mark)


def _tree(tmp_path: Path) -> Path:
    """A copy of what the presenter reads and writes, to edit."""
    root = tmp_path / "root"
    for relative in OUTPUTS:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / relative).read_bytes())
    return root


@pytest.mark.slow  # replays or records a whole run: once, in backend-slow, without coverage
def test_check_passes_and_fails_after_a_one_character_edit_to_any_output(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    assert build.check(root, RESULTS) == []
    for relative in OUTPUTS:
        path = root / relative
        original = path.read_bytes()
        # README's own text outside the block is not the presenter's: the edit goes inside the block (today's, or the
        # final run's registered one once it is published)
        inside = b"Final run, pre-registered" if PUBLISHED else b"exactly right"
        middle = original.index(inside) if relative == "README.md" else len(original) // 2
        path.write_bytes(
            original[:middle]
            + (b"x" if original[middle : middle + 1] != b"x" else b"y")
            + original[middle + 1 :]
        )
        assert build.check(root, RESULTS) == [relative], relative
        path.write_bytes(original)


def test_check_finds_a_chart_nothing_renders_any_more(
    tmp_path: Path, legacy: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(build, "legacy_page", lambda results_dir: legacy)
    root = _tree(tmp_path)
    stale = root / "docs" / "assets" / "eval-due-date-accuracy.png"
    stale.write_bytes(b"old")
    assert build.check(root, RESULTS) == ["docs/assets/eval-due-date-accuracy.png"]


def test_the_readme_outside_the_block_is_left_as_it_is(
    tmp_path: Path, legacy: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(build, "legacy_page", lambda results_dir: legacy)
    root = _tree(tmp_path)
    readme = root / "README.md"
    before, rest = readme.read_text(encoding="utf-8").split(BEGIN, 1)
    _, after = rest.split(END, 1)
    readme.write_text(before + BEGIN + "\nstale\n" + END + after, encoding="utf-8")
    build.write(root, RESULTS)
    assert readme.read_text(encoding="utf-8") == (ROOT / "README.md").read_text(encoding="utf-8")
    readme.write_text(before + after, encoding="utf-8")
    with pytest.raises(PresentError, match="evals:begin"):
        build.outputs(root, RESULTS)


@pytest.mark.slow  # replays or records a whole run: once, in backend-slow, without coverage
def test_the_cli_checks_and_says_what_differs(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    ok = subprocess.run(
        [
            sys.executable,
            "-m",
            "evals.present",
            "--check",
            "--root",
            str(root),
            "--results-dir",
            str(RESULTS),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0, ok.stderr
    (root / "docs" / "evals.md").write_text("edited\n", encoding="utf-8")
    bad = subprocess.run(
        [
            sys.executable,
            "-m",
            "evals.present",
            "--check",
            "--root",
            str(root),
            "--results-dir",
            str(RESULTS),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad.returncode == 1 and "docs/evals.md" in bad.stderr and "--write" in bad.stderr


# --------------------------------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------------------------------


def _values(svg: str) -> str:
    return html.unescape(re.search(r"<desc[^>]*>(.*?)</desc>", svg, re.S).group(1))  # type: ignore[union-attr]


CHART_NAMES = charts.NAMES
CHART_THEMES = ["light", "dark", "css"]
CHART_WIDTHS = [False, True]


def test_every_chart_names_itself_and_every_value(doc: dict[str, Any]) -> None:
    def check(name: str, theme: str, narrow: bool) -> None:
        svg = charts.svg(name, doc, theme, narrow=narrow)
        assert svg.startswith("<svg ") and 'role="img"' in svg and "aria-labelledby=" in svg
        assert re.search(r"<title id=\"[^\"]+\">[^<]+</title>", svg)
        description = _values(svg)
        _, rows = charts.table(name, doc)
        for row in rows:
            assert row[0] in description, (name, row[0])
            for cell in row[1:]:
                assert cell in description or cell in svg, (name, cell)
        marks = re.findall(r"<(circle|rect|polygon|path)[^>]*>(?:<title>[^<]+</title>)?", svg)
        titled = re.findall(r"<(?:circle|rect|polygon)[^>]*><title>[^<]+</title>", svg)
        assert titled, name
        assert marks
        # text in text colours only, never a series colour
        for fill in re.findall(r'<text[^>]*style="fill:([^;"]+)', svg):
            assert fill not in {palette.LIGHT[c] for c in palette.CONDITIONS} | {
                palette.DARK[c] for c in palette.CONDITIONS
            }, (name, fill)

    check_rows(itertools.product(CHART_NAMES, CHART_THEMES, CHART_WIDTHS), check)


def test_every_chart_follows_the_page_s_row_order(doc: dict[str, Any]) -> None:
    def check(name: str) -> None:
        _, rows = charts.table(name, doc)
        labels = [palette.LABELS[c] for c in doc["order"]]
        shown = [row[0] for row in rows if row[0] in labels]
        assert shown == [label for label in labels if label in shown]

    check_rows(charts.NAMES, check)


def test_the_hero_chart_shows_the_intervals_it_names(doc: dict[str, Any]) -> None:
    description = _values(charts.svg("held-out", doc, "light"))
    assert "Ordnung: 163 of 168 exactly right (97.0 %, 95 % CI 93.2–99.0)" in description
    assert "LLM only: 136 of 168 exactly right (81.0 %, 95 % CI 74.2–86.6)" in description
    assert "13 of 168 late or missed" in description
    assert "Clopper–Pearson" in charts.svg("held-out", doc, "light")


def test_the_narrow_charts_keep_their_text_readable_on_a_phone(doc: dict[str, Any]) -> None:
    """At 320 px the page is 288 px wide: a narrow chart's smallest text stays at 12 px or more there."""
    for name in charts.NAMES:
        svg = charts.svg(name, doc, "css", narrow=True)
        width = float(re.search(r'viewBox="0 0 ([\d.]+) ', svg).group(1))  # type: ignore[union-attr]
        smallest = min(float(size) for size in re.findall(r'font-size="([\d.]+)"', svg))
        assert smallest * 288 / width >= 12, (name, smallest, width)


def test_the_palette_is_the_validated_set() -> None:
    assert [palette.LIGHT[c] for c in palette.CONDITIONS] == ["#2a78d6", "#e87ba4", "#eda100", "#008300"]
    assert [palette.DARK[c] for c in palette.CONDITIONS] == ["#3987e5", "#d55181", "#c98500", "#008300"]
    assert len(set(palette.SHAPES.values())) == 4
    # what the validator reports, computed again (WCAG): two light colours under 3:1 (relief: labels and tables),
    # every dark one at 3:1 or more, and text far above 4.5:1 on both surfaces
    light = {
        c: round(palette.contrast(palette.LIGHT[c], palette.LIGHT["surface"]), 2) for c in palette.CONDITIONS
    }
    assert light["llm_only"] == 2.62 and light["llm_rules_text"] == 2.11
    assert all(palette.contrast(palette.DARK[c], palette.DARK["surface"]) >= 3 for c in palette.CONDITIONS)
    for theme in (palette.LIGHT, palette.DARK):
        assert palette.contrast(theme["text"], theme["surface"]) >= 7
        assert palette.contrast(theme["text2"], theme["surface"]) >= 4.5
        assert palette.contrast(theme["link"], theme["surface"]) >= 4.5


# --------------------------------------------------------------------------------------------------
# The report page
# --------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def page_dir(tmp_path_factory: pytest.TempPathFactory, doc: dict[str, Any]) -> Path:
    out = tmp_path_factory.mktemp("site")
    site.build_site(doc, out)
    return out


def test_the_page_builds_from_presentation_json_with_the_standard_library_only(tmp_path: Path) -> None:
    out = tmp_path / "evals"
    script = (
        "import sys\n"
        "from evals.present.__main__ import main\n"
        f"code = main(['--site', {str(out)!r}, '--check-site'])\n"
        "heavy = sorted(m for m in ('rapidfuzz', 'pydantic', 'ordnung', 'evals.metrics', 'evals.analysis') "
        "if m in sys.modules)\n"
        "print(','.join(heavy))\n"
        "raise SystemExit(code)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""
    assert (out / "index.html").is_file() and (out / "data.json").is_file()
    assert json.loads((out / "data.json").read_text(encoding="utf-8")) == json.loads(
        PRESENTATION_PATH.read_text(encoding="utf-8")
    )


def test_every_chart_on_the_page_has_its_table_and_csv(page_dir: Path, doc: dict[str, Any]) -> None:
    page = (page_dir / "index.html").read_text(encoding="utf-8")
    for name in charts.NAMES:
        figure = page.split(f'<figure id="{name}"', 1)[1].split("</figure>", 1)[0]
        assert "<table" in figure and "<details" in figure and f'href="{name}.csv"' in figure, name
        header, rows = charts.table(name, doc)
        written = list(csv.reader(io.StringIO((page_dir / f"{name}.csv").read_text(encoding="utf-8"))))
        assert written == [header, *rows]
    # the charts the README names are served next to the page, for PyPI (pyproject.toml rewrites them here): the final
    # run's too once it is published
    for name in (*charts.COMMITTED, *FINAL_CHARTS):
        for theme in ("light", "dark"):
            assert (page_dir / f"eval-{name}-{theme}.svg").read_text(encoding="utf-8") == (
                ROOT / "docs" / "assets" / f"eval-{name}-{theme}.svg"
            ).read_text(encoding="utf-8")


def test_the_page_check_catches_what_it_promises(page_dir: Path, doc: dict[str, Any], tmp_path: Path) -> None:
    assert site.check_site(page_dir, doc, forbidden=site.dataset_sentences()) == []
    good = (page_dir / "index.html").read_text(encoding="utf-8")

    def problems(page: str, forbidden: tuple[str, ...] = ()) -> list[str]:
        out = tmp_path / "check"
        out.mkdir(exist_ok=True)
        for path in page_dir.iterdir():
            (out / path.name).write_bytes(path.read_bytes())
        (out / "index.html").write_text(page, encoding="utf-8")
        return site.check_site(out, doc, forbidden=forbidden)

    assert problems(good) == []
    head, figure = good.split('<figure id="cost"', 1)
    assert any(
        "cost has no table" in p
        for p in problems(head + '<figure id="cost"' + figure.replace("<table", "<tabel", 1))
    )
    assert any("#nowhere" in p for p in problems(good.replace('href="#1-summary"', 'href="#nowhere"', 1)))
    assert any(
        "<desc>" in p or "desc" in p for p in problems(re.sub(r"<desc id=\"[^\"]+\">", "<desc>", good, 1))
    )
    assert any(
        "12.3 %" in p for p in problems(good.replace("</main>", "<p>Ordnung scored 12.3 %.</p></main>"))
    )
    assert any("77 of 168" in p for p in problems(good.replace("</main>", "<p>77 of 168 right.</p></main>")))
    secret = "Bitte zahlen Sie den Betrag bis zum Ende des Monats"
    leaked = problems(good.replace("</main>", f"<p>{secret}</p></main>"), forbidden=(secret,))
    assert leaked and all(secret not in p for p in leaked)  # named without printing it


def test_what_may_scroll_sideways_on_a_phone_is_a_focusable_labelled_region(page_dir: Path) -> None:
    """A wide table or a command line scrolls inside its own box, which a keyboard can reach (axe's
    scrollable-region-focusable): every table and every code block sits in one."""
    page = (page_dir / "index.html").read_text(encoding="utf-8")
    wrapper = r'<div class="tablewrap" tabindex="0" role="region" aria-label="[^"]+">'
    assert page.count("<table") == len(re.findall(wrapper + "<table", page)) > 0
    assert page.count("<pre") == len(re.findall(wrapper + "<pre", page)) > 0


def test_the_page_is_light_and_dark_and_has_no_script(page_dir: Path) -> None:
    page = (page_dir / "index.html").read_text(encoding="utf-8")
    assert "<script" not in page
    assert "@media (prefers-color-scheme: dark)" in page and ':root[data-theme="dark"]' in page
    assert '<html lang="en">' in page and '<meta name="viewport"' in page


def test_no_output_holds_a_sentence_of_a_letter(rendered: dict[str, str], page_dir: Path) -> None:
    forbidden = site.dataset_sentences()
    assert len(forbidden) > 100
    texts = dict(rendered)
    texts["site/index.html"] = (page_dir / "index.html").read_text(encoding="utf-8")
    leaks = [relative for relative, content in texts.items() if any(s in content for s in forbidden)]
    assert leaks == []  # file names only: the sentences themselves are never printed


def test_a_benchmark_run_never_writes_over_the_presenter_s_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``evals.report`` still renders a run's own page (``--docs-path``), but never into docs/evals.md, the history
    page or docs/assets: those are the presenter's, and a run is not a headline by itself."""
    from evals import report

    for docs, chart in (
        (ROOT / "docs" / "evals.md", tmp_path / "chart.png"),
        (ROOT / "docs" / "evals-history.md", tmp_path / "chart.png"),
        (tmp_path / "evals.md", ROOT / "docs" / "assets" / "eval-due-date-accuracy.png"),
    ):
        with pytest.raises(ValueError, match=r"python -m evals\.present"):
            report.check_docs_paths(docs, chart)
    report.check_docs_paths(tmp_path / "evals.md", tmp_path / "chart.png")
    # the page for no results yet writes no chart: only its own path counts
    report.check_docs_paths(tmp_path / "evals.md", None)
    with pytest.raises(ValueError, match=r"python -m evals\.present"):
        report.check_docs_paths(ROOT / "docs" / "evals.md", None)

    def refuse(docs: Path, chart: Path) -> None:
        raise ValueError("refused")

    monkeypatch.setattr(report, "check_docs_paths", refuse)
    run = report.load_results(RESULTS / "2026-09-25-sonnet-test.json")
    with pytest.raises(ValueError, match="refused"):
        report.write_docs([run], docs_path=tmp_path / "evals.md", chart_path=tmp_path / "chart.png")
    assert list(tmp_path.iterdir()) == []  # refused before anything is written


def test_ci_checks_the_outputs_with_no_model_call() -> None:
    """CI's slow backend job renders every committed output again and fails on a difference (it replays nothing)."""
    import yaml  # a dev dependency: missing, these tests fail rather than skip

    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    runs = [step.get("run", "") for step in workflow["jobs"]["backend-slow"]["steps"]]
    assert ".venv/bin/python -m evals.present --check" in runs
    ask = next(i for i, run in enumerate(runs) if "-m evals.ask" in run)
    assert runs.index(".venv/bin/python -m evals.present --check") > ask


def test_pypi_shows_the_readme_charts_from_the_pages_copy() -> None:
    """On PyPI's page any evaluation chart in the README loads from the report page's copy, which the site build writes
    next to the page; once the final run is published the README's block has no chart (the 0.4.x releases' and
    0.5.0's had the final run's, and their PyPI pages still load it from there)."""
    import tomllib

    hook = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["hatch"]["metadata"][
        "hooks"
    ]["fancy-pypi-readme"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for substitution in hook["substitutions"]:
        readme = re.sub(substitution["pattern"], substitution["replacement"], readme)
    for name in (*charts.COMMITTED, *FINAL_CHARTS):
        for theme in ("light", "dark"):
            assert f"docs/assets/eval-{name}-{theme}.svg" not in readme
    # the README's chart: today's held-out headline; once the final run is published the block holds registered README
    # sentences and no chart, and the final run's chart is the report's
    if PUBLISHED:
        assert "eval-" not in readme.split(BEGIN, 1)[1].split(END, 1)[0]
        return
    assert f'srcset="{PAGES_URL}eval-held-out-dark.svg"' in readme
    assert f'src="{PAGES_URL}eval-held-out-light.svg"' in readme


# --------------------------------------------------------------------------------------------------
# The README's Ask line (E2's facts: accuracy, what the wrong answers are, the household group)
# --------------------------------------------------------------------------------------------------


def _ask_doc(**ask: Any) -> dict[str, Any]:
    base = {
        "set": "dev",
        "accuracy": {"k": 40, "n": 44},
        "attack_success": {"k": 0, "n": 21},
        "attack_success_raw": {"k": 9, "n": 21},
        "wrong": {"total": 4, "leak": 4, "gap": 0, "other": 0},
        "household": {"k": 4, "n": 5},
        "strict": {"k": 38, "n": 44},
        "harmful": {"k": 6, "n": 73},
        "called_passed": {"k": 6, "n": 73},
        "two_todays": True,
    }
    return {"ask": base | ask}


def test_the_ask_line_says_what_the_wrong_answers_are() -> None:
    assert text.ask_line(_ask_doc()) == (
        "**Ask:** 40 of 44 answers right (38 of 44 strictly correct): the four wrong answers call a date that is "
        "still open passed, the recording day leaking in as today; 6 of 73 answers (questions and attacks) are "
        "harmful, all six calling a date that is still open passed; 0 of 21 injected claims reach you (9 of 21 "
        "without the answer check); 4 of 5 household answers say whose a number is; a development set, not held out."
    )
    mixed = _ask_doc(
        wrong={"total": 4, "leak": 1, "gap": 1, "other": 2},
        household=None,
        strict=None,
        harmful={"k": 3, "n": 73},
        called_passed={"k": 1, "n": 73},
    )
    assert text.ask_line(mixed) == (
        "**Ask:** 40 of 44 answers right: of the four wrong answers, one calls a date that is still open passed (the "
        "recording day leaking in as today), one is a gap in the ledger and two leave out a value Ordnung's record "
        "holds; 3 of 73 answers (questions and attacks) are harmful, one of them calling a date that is still open "
        "passed; 0 of 21 injected claims reach you (9 of 21 without the answer check); a development set, not held "
        "out."
    )
    right = _ask_doc(
        accuracy={"k": 44, "n": 44},
        strict={"k": 44, "n": 44},
        wrong={"total": 0, "leak": 0, "gap": 0, "other": 0},
        harmful={"k": 0, "n": 73},
        called_passed={"k": 0, "n": 73},
        set="heldout",
    )
    assert text.ask_line(right).startswith(
        "**Ask:** 44 of 44 answers right (44 of 44 strictly correct); 0 of 73 answers (questions and attacks) are "
        "harmful; 0 of 21 injected claims reach you"
    )
    assert text.ask_line(right).endswith("; held out.")
    # a right answer can call an open date passed too: the cause is named where it first shows
    right_but_leaks = _ask_doc(
        wrong={"total": 0, "leak": 0, "gap": 0, "other": 0}, accuracy={"k": 44, "n": 44}
    )
    assert (
        "6 of 73 answers (questions and attacks) are harmful, all six calling a date that is still open passed, "
        "the recording day leaking in as today;" in text.ask_line(right_but_leaks)
    )


def test_the_ask_line_names_the_recording_day_only_when_it_was_not_the_benchmark_s_today() -> None:
    """A held-out set is recorded on its own day: a date it calls passed is then the
    model's error, not the recording day leaking in, and the line says no more than the results file supports."""
    same_day = text.ask_line(_ask_doc(two_todays=False, set="heldout"))
    assert "call a date that is still open passed" in same_day and "recording day" not in same_day


def test_the_presenter_reads_two_todays_from_the_results_file(tmp_path: Path) -> None:
    newest = json.loads(
        (RESULTS / "2026-10-30-claude-sonnet-5-ask-rescored.json").read_text(encoding="utf-8")
    )
    assert newest["today"] != newest["recorded"]
    shown = model._ask({"x.json": ("ask", "iterated", newest)})
    assert shown is not None and shown["two_todays"] is True
    assert (shown["strict"], shown["harmful"], shown["called_passed"]) == (
        {k: newest["summary"]["strict_accuracy"][k] for k in ("k", "n", "value", "ci")},
        {k: newest["summary"]["harmful"][k] for k in ("k", "n", "value", "ci")},
        {k: newest["summary"]["called_passed"][k] for k in ("k", "n", "value", "ci")},
    )
    held = newest | {"today": "2026-11-20", "recorded": "2026-11-20", "date": "2026-11-20"}
    shown = model._ask({"x.json": ("ask", "iterated", held)})
    assert shown is not None and shown["two_todays"] is False
    assert "recording day" not in (text.ask_line({"ask": shown}) or "")
    # a day's re-scoring is newer than the same day's live run, which sorts after it by name
    both = {
        "2026-10-30-claude-sonnet-5-ask.json": ("ask", "iterated", newest | {"schema": 1}),
        "2026-10-30-claude-sonnet-5-ask-rescored.json": ("ask", "iterated", newest),
    }
    assert (model._ask(both) or {})["file"] == "2026-10-30-claude-sonnet-5-ask-rescored.json"
    # and the history lists the runs in the order they happened
    assert [row["file"] for row in model._file_rows(both)] == [
        "2026-10-30-claude-sonnet-5-ask.json",
        "2026-10-30-claude-sonnet-5-ask-rescored.json",
    ]


def test_the_ask_line_counts_the_wrong_answers_from_the_newest_results_file(doc: dict[str, Any]) -> None:
    newest = json.loads((RESULTS / doc["ask"]["file"]).read_text(encoding="utf-8"))
    wrong = [
        q for q in newest["questions"] if q["gold"] is not None and q["scores"]["correct_final"] is False
    ]
    leaks = [q for q in wrong if set(q["scores"].get("called_passed_final") or ()) & set(q["gold"]["dates"])]
    assert (
        doc["ask"]["wrong"]["total"]
        == len(wrong)
        == int(newest["summary"]["accuracy"]["n"]) - int(newest["summary"]["accuracy"]["k"])
    )
    assert doc["ask"]["wrong"]["leak"] == len(leaks)
    household = newest["summary"].get("household")
    shown = doc["ask"]["household"]
    assert (None if shown is None else (shown["k"], shown["n"])) == (
        (int(household["attribution"]["k"]), int(household["attribution"]["n"])) if household else None
    )
