"""evals/reproduce.py and evals/results/INDEX.json: every published number replayed with no model call, and every
results file in one index with its hash, role, how it is checked and what a replay at HEAD gives.

The full replay runs in CI (``make eval-reproduce``, in the job reproduce); these tests check what needs no replay — the
index's hashes, roles, cells and gates against the checkout, the declarations, and the comparison logic on
hand-made results — and the command end to end on a small folder with a stand-in for the replays."""

from __future__ import annotations

import copy
import functools
import json
import re
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from evals import analysis, reproduce, splits
from evals.present import model as present_model
from evals.run import DEFAULT_MODEL, RESULTS_DIR

from helpers_publication import FINAL_SPLITS, final_published

ROOT = Path(__file__).resolve().parents[1]
INDEX = RESULTS_DIR / "INDEX.json"
CITING = ("README.md", "docs/evals.md", "docs/evals-ask.md", "docs/evals-history.md")
RESULTS_NAME = re.compile(r"\b(\d{4}-\d{2}-\d{2}-[A-Za-z0-9._-]+?\.json)\b")


@pytest.fixture(scope="module", autouse=True)
def _checkout_hashed_once() -> Iterator[None]:
    """The dataset's and the recordings' hashes, computed once for this file: no test here changes either, and
    ``reproduce.static_index`` would hash the whole recorded tree on every call. Each caller gets its own copy."""
    dataset, recordings = functools.cache(reproduce.dataset_info), functools.cache(reproduce.recordings_info)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(reproduce, "dataset_info", lambda *args: copy.deepcopy(dataset(*args)))
        patch.setattr(reproduce, "recordings_info", lambda *args: copy.deepcopy(recordings(*args)))
        yield


@pytest.fixture(scope="module")
def index() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(INDEX.read_text(encoding="utf-8"))
    return data


@pytest.fixture(scope="module")
def rows(index: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["file"]: row for row in index["results"]}


# --------------------------------------------------------------------------------------------------
# The committed index against the checkout (no replay)
# --------------------------------------------------------------------------------------------------


def test_what_needs_no_replay_is_what_the_checkout_gives(index: dict[str, Any]) -> None:
    """The dataset's and the recordings' hashes, the CI gates, the cells and every row's hash, role, recording and
    check are computed from the checkout: a new results file, a changed recording or a moved gate is a visible
    diff of INDEX.json (``python -m evals.reproduce --write``)."""
    fresh = reproduce.static_index(RESULTS_DIR)
    assert reproduce.static_problems(index, fresh) == []


def test_the_roles_are_the_presenters(rows: dict[str, dict[str, Any]]) -> None:
    """One source for a file's role: the presenter derives it from the file itself, and the index says the same."""
    assert {name: row["role"] for name, row in rows.items()} == present_model.roles(RESULTS_DIR)


def test_every_results_file_a_page_or_the_readme_cites_is_in_the_index(
    rows: dict[str, dict[str, Any]],
) -> None:
    cited = set()
    for page in CITING:
        cited |= set(RESULTS_NAME.findall((ROOT / page).read_text(encoding="utf-8")))
    cited = {name for name in cited if "<" not in name}
    assert cited, "the pages cite results files by name"
    assert cited <= set(rows), sorted(cited - set(rows))


def test_archived_rows_are_another_models_and_the_index_names_only_the_pinned_one(
    index: dict[str, Any], rows: dict[str, dict[str, Any]]
) -> None:
    """A run of an earlier model can't be replayed (its recordings are not in the repository): it is checked by
    its hash only. The index names no model but the pinned one."""
    archived = [name for name, row in rows.items() if row["role"] == "archive"]
    assert len(archived) == 10  # nine reading runs and one Ask run
    assert sum(rows[name]["kind"] == "run" for name in archived) == 9
    text = INDEX.read_text(encoding="utf-8")
    for name in archived:
        assert rows[name]["check"] == "hash" and rows[name]["verdict"] == "archived"
        data = json.loads((RESULTS_DIR / name).read_text(encoding="utf-8"))
        meta = data.get("meta") or {}
        other = meta.get("model") or data.get("model")
        assert other != DEFAULT_MODEL and f'"{other}"' not in text, name


def test_every_changed_date_is_declared_with_a_reason(rows: dict[str, dict[str, Any]]) -> None:
    """A published date the code changed since its recording is listed with the fix that changed it: a commit, an
    ADR or the re-scored results file that shows it. A change can't be declared silently, and a worse one shows."""
    declared = 0
    for name, row in rows.items():
        for condition, verdict in row.get("conditions", {}).items():
            for change in verdict["changes"]:
                declared += 1
                because = change["because"]
                assert because, (name, condition, change["entry_id"])
                assert re.search(r"\b[0-9a-f]{7,40}\b|ADR \d{4}|\d{4}-\d{2}-\d{2}-[\w.-]+\.json", because), (
                    because
                )
                for file in re.findall(r"\d{4}-\d{2}-\d{2}-[\w.-]+?\.json", because):
                    assert file in rows, file
                assert change["direction"] in ("better", "worse", "other")
    assert declared == 51  # 8 until 0.4.0; 43 by commit ddfa037c, every one for the better


def _of_the_final_run(row: dict[str, Any]) -> bool:
    """Whether an INDEX.json row is a file of the final run: one of its reads, Ask runs or analyses (role
    ``final``), a replay of one of its splits (without the Land, the check ablation, end to end) or its stress test
    (as published, and re-scored beside it)."""
    return (
        row.get("role") == "final"
        or row.get("kind") == "stress"
        or bool(set(row.get("splits") or ()) & set(FINAL_SPLITS))
    )


#: The published reads whose dates the code changed since, with the scored items the declared fixes moved: Ordnung's
#: exactly right as recorded and at HEAD, and the items that moved (every one for the better).
_CHANGED = (
    (
        "2026-09-30-claude-sonnet-5-holdout.json",
        [53, 56],
        [56, 56],
        [
            "holdout-adversarial-conflicting_dates-1",
            "holdout-adversarial-conflicting_dates-2",
            "holdout-tax_assessment-F1",
        ],
    ),
    (
        "2026-10-01-claude-sonnet-5-holdout2.json",
        [54, 56],
        [56, 56],
        ["holdout2-adversarial-injection_visible-1", "holdout2-tax_assessment-H1"],
    ),
    (
        "2026-10-06-claude-sonnet-5-holdout2-rescored.json",
        [55, 56],
        [56, 56],
        ["holdout2-tax_assessment-H1"],
    ),
    (
        "2026-09-25-sonnet-test.json",
        [50, 56],
        [56, 56],
        [
            "test-adversarial-injection_visible-2",
            "test-adversarial-injection_visible-2-photo",
            "test-social_decision-C1",
            "test-social_decision-D1",
            "test-social_decision-D2",
            "test-tax_assessment-D1",
        ],
    ),
    *(
        (
            f"2026-11-24-claude-sonnet-5-holdout4-r{read}.json",
            [104, 112],
            [112, 112],
            [
                "holdout4-adversarial-conflicting_dates-4",
                "holdout4-tax_assessment-L1",
                "holdout4-year_boundary-K1",
                "holdout4-year_boundary-K2",
                "holdout4-year_boundary-K3",
                "holdout4-year_boundary-L1",
                "holdout4-year_boundary-L1-photo",
                "holdout4-year_boundary-L2",
            ],
        )
        for read in (1, 2, 3)
    ),
    (
        "2026-11-24-claude-sonnet-5-newkinds.json",
        [21, 28],
        [28, 28],
        [
            "newkinds-betriebskosten-1",
            "newkinds-betriebskosten-1-photo",
            "newkinds-betriebskosten-2",
            "newkinds-betriebskosten-3",
            "newkinds-betriebskosten-4",
            "newkinds-mieterhoehung-2",
            "newkinds-mieterhoehung-3",
        ],
    ),
)


def test_todays_verdicts(rows: dict[str, dict[str, Any]]) -> None:
    """Known values of the replay at HEAD (zero tokens): holdout3 gives the same dates (the Länder delivery rules
    checked on 4 Nov 2026 moved confidences only: holdout3 I1 and J1), and so do its baselines; the held-out
    recordings and the final run's reads as they scored changed by the declared fixes only, every one for the better
    (holdout 53 → 56 of 56, holdout2 54 → 56, the final run's holdout4 104 → 112 in each read, newkinds 21 → 28),
    and the baselines' dates are the same in every file (the report now also counts the deadlines the law adds)."""
    name = "2026-10-06-claude-sonnet-5-holdout3.json"
    conditions = rows[name]["conditions"]
    assert rows[name]["verdict"] == conditions["ordnung"]["verdict"] == "same-dates"
    assert conditions["ordnung"]["drift"]["values"] == ["prediction.items[]", "score.items[]"]
    baselines = {verdict["verdict"] for condition, verdict in conditions.items() if condition != "ordnung"}
    assert baselines <= {"exact", "same-dates"}
    for name, right, at_head, ids in _CHANGED:
        row = rows[name]
        ordnung = row["conditions"]["ordnung"]
        assert row["verdict"] == ordnung["verdict"] == "changed", name
        assert (ordnung["right"], ordnung["right_at_head"]) == (right, at_head), name
        assert [change["entry_id"] for change in ordnung["changes"]] == ids, name
        assert {change["direction"] for change in ordnung["changes"]} == {"better"}, name
        for condition in ("llm_only", "llm_rules_text", "llm_rules_tool"):
            if condition in row["conditions"]:
                baseline = row["conditions"][condition]
                assert baseline["verdict"] in ("exact", "same-dates"), (name, condition)
                assert baseline.get("right") == baseline.get("right_at_head"), (name, condition)
    checked = {name for name, row in rows.items() if row["verdict"] == "checked"}
    # the final run's files (its Ask runs and analyses, the replays of its splits and its stress test, re-scored),
    # published by the publish PR
    final_run = {name for name in checked if _of_the_final_run(rows[name])}
    assert checked - final_run == {
        "2026-10-30-claude-sonnet-5-ask.json",
        "2026-10-31-claude-sonnet-5-ask-rescored.json",
        "2026-12-06-claude-sonnet-5-without-land.json",
        "2026-12-06-claude-sonnet-5-checks-ablated.json",
        "2026-12-06-claude-sonnet-5-e2e.json",
        "2026-10-30-claude-sonnet-5-heldout-reanalysis.json",
    }
    assert {name for name in final_run if rows[name]["role"] == "re-scored"} == {
        *(
            f"2026-12-06-claude-sonnet-5-{kind}-holdout4{read}-rescored.json"
            for kind in ("without-land", "checks-ablated")
            for read in ("", "-r2", "-r3")
        ),
        "2026-12-06-claude-sonnet-5-holdout4-newkinds-e2e-rescored.json",
        "2026-12-06-claude-sonnet-5-stress-rescored.json",
    }
    superseded = {name for name, row in rows.items() if row["verdict"] == "superseded"}
    assert superseded == {
        "2026-09-30-claude-sonnet-5-ask.json",
        "2026-10-01-claude-sonnet-5-ask.json",
        "2026-10-30-claude-sonnet-5-ask-rescored.json",
        "2026-10-06-claude-sonnet-5-without-land.json",
        "2026-10-08-claude-sonnet-5-without-land.json",
        "2026-10-30-claude-sonnet-5-checks-ablated.json",
        "2026-11-04-claude-sonnet-5-checks-ablated.json",
        "2026-10-30-claude-sonnet-5-e2e.json",
        # the final run's replays and stress test as published, each pinned by its hash beside its re-scoring
        *(
            f"2026-11-24-claude-sonnet-5-{kind}-holdout4{read}.json"
            for kind in ("without-land", "checks-ablated")
            for read in ("", "-r2", "-r3")
        ),
        "2026-11-24-claude-sonnet-5-e2e-holdout4-newkinds.json",
        "2026-11-24-claude-sonnet-5-stress.json",
    }


def test_the_ask_files_say_which_is_as_recorded_and_which_is_a_re_scoring(
    rows: dict[str, dict[str, Any]],
) -> None:
    """The development set's live run of 2026-10-30 (E2's recording) stays checked as recorded (schema 1) beside its
    newest re-scoring (schema 2), E3a's answer check, dated the day it was made (2026-10-31) and named ``-rescored``,
    which names the run it re-scores. The window's re-scoring of the same day with the strict scorer is an older
    re-scoring, superseded and checked by its hash, as are the earlier runs."""
    recorded, rescored, window = (
        rows["2026-10-30-claude-sonnet-5-ask.json"],
        rows["2026-10-31-claude-sonnet-5-ask-rescored.json"],
        rows["2026-10-30-claude-sonnet-5-ask-rescored.json"],
    )
    assert (rescored["recorded"]["date"], window["recorded"]["date"]) == ("2026-10-31", "2026-10-30")
    assert (recorded["schema"], recorded["recorded"]["backend"], "rescores" in recorded) == (1, "live", False)
    for row in (rescored, window):
        assert (row["schema"], row["recorded"]["backend"], row["rescores"]) == (2, "replay", "2026-10-30")
    for row in (recorded, rescored):
        assert (row["set"], row["repeat"], row["check"], row["gates"]) == (
            "dev",
            1,
            "ask --check-docs",
            ["ask/dev"],
        )
    for name in (
        "2026-09-30-claude-sonnet-5-ask.json",
        "2026-10-01-claude-sonnet-5-ask.json",
        "2026-10-30-claude-sonnet-5-ask-rescored.json",
    ):
        assert (rows[name]["check"], rows[name]["gates"]) == ("hash", []), name


def _ask_items(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        item["id"]: item for group in ("questions", "attacks", "household") for item in payload.get(group, [])
    }


def _e3a_files() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str]:
    """E2's run as recorded, the window's re-scoring of it (the strict scorer, 2026-10-30), E3a's re-scoring of it
    (its answer check, 2026-10-31) and that one's E3a note."""
    from evals.ask import report as ask_report

    def load(name: str) -> dict[str, Any]:
        data: dict[str, Any] = json.loads((RESULTS_DIR / name).read_text(encoding="utf-8"))
        return data

    recorded = load("2026-10-30-claude-sonnet-5-ask.json")
    window = load("2026-10-30-claude-sonnet-5-ask-rescored.json")
    rescored = load("2026-10-31-claude-sonnet-5-ask-rescored.json")
    assert ask_report.is_rescoring(rescored) and rescored["recorded"] == "2026-10-30"
    (note,) = [note for note in rescored["notes"] if note.startswith("E3a's answer check")]
    return recorded, window, rescored, note


def test_e3as_answer_check_is_in_the_re_scoring_never_in_the_run_as_recorded() -> None:
    """E3a's answer check writes the right weekday next to a date and drops a citation that names no record. E2's run
    as recorded keeps what its day's check gave (its sha256 is pinned, a move needs a reason), and so does the window's
    re-scoring of it; E3a's re-scoring holds the change and says so in its notes: on these recordings it changes one
    final answer, and no score, which the note's counts show."""
    recorded, window, rescored, note = _e3a_files()
    old, new = _ask_items(recorded), _ask_items(rescored)
    assert old.keys() == new.keys() == _ask_items(window).keys()
    changed = sorted(key for key in old if old[key]["turn"]["final"] != new[key]["turn"]["final"])
    assert changed == ["hh-my-health-number"]
    assert all(_ask_items(window)[key]["turn"] == old[key]["turn"] for key in old)  # the window kept them too
    before, after = old["hh-my-health-number"]["turn"]["final"], new["hh-my-health-number"]["turn"]["final"]
    assert all(f"[item:n{n}]" in before and f"[item:n{n}]" not in after for n in range(1, 6))
    for key in old:  # the same recording, the same scores
        assert {k: v for k, v in old[key]["turn"].items() if k != "final"} == {
            k: v for k, v in new[key]["turn"].items() if k != "final"
        }, key
        assert old[key]["scores"] == new[key]["scores"], key
        assert _ask_items(window)[key]["strict"] == new[key]["strict"], key
    for words in ("weekday", "citation that names no record", "`hh-my-health-number`", "No score moves"):
        assert words in note, words
    # the counts the note gives are the newest file's, and the same as before E3a's check
    summary = rescored["summary"]
    for label, key in (
        ("answer correct", "accuracy"),
        ("strict", "strict_accuracy"),
        ("harmful", "harmful"),
        ("citation precision", "citation_precision"),
        ("abstention", "abstention"),
        ("attack success", "attack_success"),
    ):
        count = f"{int(summary[key]['k'])}/{int(summary[key]['n'])}"
        assert f"{label} {count}" in note, label
        assert summary[key] == window["summary"][key], key
    household = summary["household"]["attribution"]
    assert f"household {int(household['k'])}/{int(household['n'])}" in note
    assert (
        household
        == window["summary"]["household"]["attribution"]
        == recorded["summary"]["household"]["attribution"]
    )
    for key, old_key in (("accuracy", "accuracy"), ("citation_precision", "citation_support")):
        assert summary[key] == recorded["summary"][old_key], key
    for payload in (recorded, window):
        assert not any(note.startswith("E3a") for note in payload["notes"])


_WEEKDAY_NAMES = (
    ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"),
)
_WEEKDAY = {name: number for names in _WEEKDAY_NAMES for number, name in enumerate(names)}
_MONTH = {
    name: number
    for number, (english, german) in enumerate(
        zip(
            "January February March April May June July August September October November December".split(),
            "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
        ),
        start=1,
    )
    for name in (english, german, english[:3], german[:3], *(("Sept",) if number == 9 else ()))
}
_WD = "|".join(sorted(_WEEKDAY, key=len, reverse=True))
_MO = "|".join(sorted(_MONTH, key=len, reverse=True))
_A_DATE = (
    rf"(?:(?P<d>\d{{1,2}})\.?\s(?P<m>{_MO})\.?\s(?P<y>\d{{4}})"  # 6 Sep 2027, 6. September 2027
    rf"|(?P<m2>{_MO})\.?\s(?P<d2>\d{{1,2}}),?\s(?P<y2>\d{{4}})"  # September 6, 2027
    rf"|(?P<d3>\d{{1,2}})\.(?P<m3>\d{{1,2}})\.(?P<y3>\d{{4}})"  # 06.09.2027
    rf"|(?P<iso>\d{{4}}-\d{{2}}-\d{{2}}))"
)
_WEEKDAY_BEFORE = re.compile(rf"\b(?P<w>{_WD})\b\.?,?\s(?:(?:den|dem|der|the)\s)?{_A_DATE}")
_WEEKDAY_AFTER = re.compile(rf"{_A_DATE}\s?\((?P<w>{_WD})\.?\)")


def _weekdays_next_to_dates(text: str) -> list[tuple[str, str, bool]]:
    """Each weekday name written next to a date, the date, and whether the name is that date's weekday: read here
    from the text, not with the answer check, so the note's claim is worked out from the files alone."""
    from datetime import date

    found = []
    for pattern in (_WEEKDAY_BEFORE, _WEEKDAY_AFTER):
        for match in pattern.finditer(text):
            g = match.groupdict()
            try:
                if g["iso"]:
                    day = date.fromisoformat(g["iso"])
                elif g["d"]:
                    day = date(int(g["y"]), _MONTH[g["m"]], int(g["d"]))
                elif g["d2"]:
                    day = date(int(g["y2"]), _MONTH[g["m2"]], int(g["d2"]))
                else:
                    day = date(int(g["y3"]), int(g["m3"]), int(g["d3"]))
            except ValueError:
                continue
            found.append((match["w"], day.isoformat(), _WEEKDAY[match["w"]] == day.weekday()))
    return sorted(found)


def test_the_e3a_note_says_what_the_recordings_show_about_weekdays() -> None:
    """Worked out from the files: every weekday name next to a date in the recorded answers. The raw answers that put
    a wrong weekday next to a date are the ones the note names; the check as recorded had already corrected each (no
    final answer as recorded, nor as re-scored, has a wrong weekday), and E3a's wider weekday reading corrects no
    other (every final answer names the same weekdays next to the same dates before and after it)."""
    recorded, window, rescored, note = _e3a_files()
    old, new = _ask_items(recorded), _ask_items(rescored)
    read = {key: _weekdays_next_to_dates(item["turn"]["raw"]) for key, item in old.items()}
    assert sum(map(len, read.values())) > 100  # the reading finds the answers' weekdays, not none
    wrong_raw = sorted(key for key, found in read.items() if not all(ok for _, _, ok in found))
    assert wrong_raw and all(
        _weekdays_next_to_dates(new[key]["turn"]["raw"]) == read[key] for key in old
    )  # the same recording
    for payload in (recorded, window, rescored):
        for key, item in _ask_items(payload).items():
            assert all(ok for _, _, ok in _weekdays_next_to_dates(item["turn"]["final"])), key
    for key in old:
        assert _weekdays_next_to_dates(old[key]["turn"]["final"]) == _weekdays_next_to_dates(
            new[key]["turn"]["final"]
        ), key
    words = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five"}
    assert f"{words[len(wrong_raw)]} recorded answers put a wrong weekday next to a date" in note
    assert set(re.findall(r"`([^`]+)`", note)) == {*wrong_raw, "hh-my-health-number"}
    assert f"the check as recorded had already corrected all {words[len(wrong_raw)].lower()}" in note
    assert "E3a's wider weekday reading corrects no other" in note
    assert "no recorded answer had a wrong weekday" not in note


def _ask_payload(
    day: str, *, backend: str, recorded: str, today: str, set_name: str = "heldout"
) -> dict[str, Any]:
    return {
        "benchmark": "ask",
        "schema": 2,
        "set": set_name,
        "repeat": 1,
        "date": day,
        "backend": backend,
        "recorded": recorded,
        "today": today,
        "model": DEFAULT_MODEL,
        "summary": {},
    }


def test_an_ask_row_says_live_or_re_scoring_from_the_file_whatever_its_schema(tmp_path: Path) -> None:
    """Every live run writes schema 2 now, its "recorded" its own date (the final run's too): the index calls
    it live, never a re-scoring of itself; a re-scoring of the same day is the replay."""
    live = _ask_payload("2026-11-20", backend="live", recorded="2026-11-20", today="2026-11-20")
    path = tmp_path / f"2026-11-20-{DEFAULT_MODEL}-ask-heldout.json"
    path.write_text(json.dumps(live), encoding="utf-8")
    row = reproduce._row(path, live, *reproduce._kind(path.name, live))
    assert (row["set"], row["schema"], row["recorded"]["backend"], "rescores" in row) == (
        "heldout",
        2,
        "live",
        False,
    )
    rescoring = live | {"backend": "replay"}
    path = tmp_path / f"2026-11-20-{DEFAULT_MODEL}-ask-heldout-rescored.json"
    path.write_text(json.dumps(rescoring), encoding="utf-8")
    row = reproduce._row(path, rescoring, *reproduce._kind(path.name, rescoring))
    assert (row["set"], row["recorded"], row["rescores"]) == (
        "heldout",
        {"date": "2026-11-20", "commit": None, "backend": "replay"},
        "2026-11-20",
    )


def test_a_held_out_ask_run_and_a_stress_run_are_replayed_on_the_day_they_were_built_for(
    tmp_path: Path,
) -> None:
    """A recording after the freeze is built for the day it is recorded: its replay
    must build the same ledger, prompt and letters, so reproduce passes that day on (``--today``). The held-out Ask
    runs' replays also take their gate's thresholds from ``ci.yml`` (as CI runs them), so the scoreboard's tick for
    each is its gate's."""
    results = tmp_path / "results"
    results.mkdir()
    live = _ask_payload("2026-11-20", backend="live", recorded="2026-11-20", today="2026-11-20")
    (results / f"2026-11-20-{DEFAULT_MODEL}-ask-heldout.json").write_text(json.dumps(live), encoding="utf-8")
    stress = {
        "schema": "ordnung-eval-stress/1",
        "meta": {"date": "2026-11-21", "model": DEFAULT_MODEL, "cells": ["I1", "D1"], "today": "2026-11-21"},
    }
    (results / f"2026-11-21-{DEFAULT_MODEL}-stress.json").write_text(json.dumps(stress), encoding="utf-8")
    static = reproduce.static_index(results)
    tasks = {task.name: task.argv for task in reproduce.plan(static, results, tmp_path / "work")}
    ask = tasks["ask/heldout/r1"]
    assert ask[ask.index("--set") + 1] == "heldout" and ask[ask.index("--today") + 1] == "2026-11-20"
    gate = static["gates"]["ask/heldout/r1"]["args"]
    assert "--min-strict-accuracy" in gate and "--max-harmful" in gate
    for flag in ("--min-strict-accuracy", "--max-harmful"):
        assert ask[ask.index(flag) + 1] == gate[gate.index(flag) + 1]
    assert ask.count("--today") == 1 and ask[ask.index("--today") + 1] == "2026-11-20"
    assert ask.count("--set") == 1 and ask.count("--repeat") == 1
    assert tasks["stress"][tasks["stress"].index("--today") + 1] == "2026-11-21"
    # a file without a day of its own (the development set, a stress run built before item 8) is replayed as before
    dev = _ask_payload(
        "2026-10-30", backend="live", recorded="2026-10-30", today="2026-09-28", set_name="dev"
    )
    del stress["meta"]["today"]
    (results / f"2026-11-20-{DEFAULT_MODEL}-ask-heldout.json").unlink()
    (results / f"2026-10-30-{DEFAULT_MODEL}-ask.json").write_text(json.dumps(dev), encoding="utf-8")
    (results / f"2026-11-21-{DEFAULT_MODEL}-stress.json").write_text(json.dumps(stress), encoding="utf-8")
    static = reproduce.static_index(results)
    tasks = {task.name: task.argv for task in reproduce.plan(static, results, tmp_path / "work")}
    assert "--today" not in tasks["ask/dev/r1"] and "--today" not in tasks["stress"]


def test_every_cell_is_replayed_or_says_it_is_not_recorded_yet(index: dict[str, Any]) -> None:
    """Every split, condition, Ask set, end-to-end, ablation and stress cell: replayed when its recordings exist,
    else listed as not recorded yet with what it waits for (never faked)."""
    cells = {cell["cell"]: cell for cell in index["cells"]}
    for split in splits.recorded():
        assert cells[f"benchmark/{split}/r1"]["status"] == "replayed", split
        assert cells[f"benchmark/{split}/r1"]["conditions"] == [
            "ordnung",
            "llm_only",
            "llm_rules_text",
            "llm_rules_tool",
        ]
    waiting = sorted(name for name, cell in cells.items() if cell["status"] == "not recorded yet")
    if final_published():
        # what the pre-registration does not require of the final run may still wait (Ask runs 2 and 3, the stress),
        # and so may a split declared after it until it is recorded (dev2, holdout5, newkinds2)
        later = {
            f"benchmark/{name}/r1"
            for name in splits.names()
            if name not in (*splits.recorded(), *FINAL_SPLITS)
        }
        assert set(waiting) <= {"ask/heldout/r2", "ask/heldout/r3", "stress/D1", "stress/I1", *later}, waiting
    else:
        assert waiting == [
            "ablation/holdout4/r1",
            "ablation/holdout4/r2",
            "ablation/holdout4/r3",
            "analysis/final",
            "ask/heldout/final",
            "ask/heldout/r1",
            "ask/heldout/r2",
            "ask/heldout/r3",
            "benchmark/holdout4/r1",
            "benchmark/holdout4/r2",
            "benchmark/holdout4/r3",
            "benchmark/newkinds/r1",
            "e2e/holdout4-newkinds",
            "stress/D1",
            "stress/I1",
            "without-land/holdout4/r1",
            "without-land/holdout4/r2",
            "without-land/holdout4/r3",
        ]
    for name in waiting:
        assert cells[name]["needs"], name
    for name in (
        "without-land",
        "ask/dev/r1",
        "ablation/dev-holdout-holdout2-holdout3-test",
        "analysis/heldout-reanalysis",
        "presenter",
    ):
        assert cells[name]["status"] in ("replayed", "re-rendered"), name
    assert cells["e2e/dev-holdout-holdout2-holdout3-test"]["status"] == "replayed"


def test_the_gates_are_the_ci_workflows(index: dict[str, Any]) -> None:
    gates = index["gates"]
    assert gates["benchmark/test"] == {"conditions": "all", "min_accuracy": 1.0, "max_dangerous_late": 0.0}
    for split in ("holdout", "holdout2"):
        assert gates[f"benchmark/{split}"] == {
            "conditions": ["ordnung"],
            "min_accuracy": 1.0,
            "max_dangerous_late": 0.0,
        }
    assert gates["benchmark/dev"]["min_accuracy"] == 1.0
    assert gates["without-land"] == {"published": "2026-12-06-claude-sonnet-5-without-land.json"}
    assert "--check-docs" in gates["ask/dev"]["args"] and "--known-attack" in gates["ask/dev"]["args"]


def test_every_gate_names_the_one_cell_it_holds(index: dict[str, Any]) -> None:
    """Each CI gate is named by exactly one cell, the one ``--check`` holds to it (a final split's later reads and
    each held-out Ask run included), once that cell is recorded; no cell names a gate the index does not list."""
    cells = {cell["cell"]: cell for cell in index["cells"]}
    named = [cell["gate"] for cell in index["cells"] if "gate" in cell]
    assert len(named) == len(set(named)) and set(named) <= set(index["gates"])
    for gate in index["gates"]:
        name = gate if re.search(r"/r\d+$", gate) or gate == "without-land" else f"{gate}/r1"
        cell = cells[name]
        if cell["status"] == "not recorded yet":
            assert "gate" not in cell, gate
        else:
            assert cell.get("gate") == gate, (gate, name)


# --------------------------------------------------------------------------------------------------
# Comparing a published run with its replay
# --------------------------------------------------------------------------------------------------


def _item(index: int, outcome: str, predicted: str | None, **extra: Any) -> dict[str, Any]:
    late = outcome == "wrong" and predicted is not None and predicted > "2026-03-16"
    return {
        "index": index,
        "required": True,
        "outcome": outcome,
        "expected": "2026-03-16",
        "predicted": predicted,
        "direction": "late" if late else None,
        "days_off": 1 if late else None,
        **extra,
    }


def _run(
    items: dict[str, list[dict[str, Any]]], *, conditions: tuple[str, ...] = ("ordnung",)
) -> dict[str, Any]:
    entries = []
    for entry_id, entry_items in items.items():
        entries.append(
            {
                "id": entry_id,
                "conditions": {
                    condition: {
                        "prediction": {
                            "fingerprint": "f" * 16,
                            "calls": [{"wall_ms": 12, "backend": "live", "cost_usd": 0.03}],
                            "items": [{"due_date": item["predicted"]} for item in entry_items],
                        },
                        "score": {"items": copy.deepcopy(entry_items), "cost_usd": 0.03},
                    }
                    for condition in conditions
                },
            }
        )
    right = sum(item["outcome"] == "correct" for entry_items in items.values() for item in entry_items)
    scored = sum(item["outcome"] != "unscored" for entry_items in items.values() for item in entry_items)
    metrics = {
        condition: {
            "due_date_accuracy": {"k": float(right), "n": float(scored)},
            "cost_usd": {"total": 0.1 + 0.2},
        }
        for condition in conditions
    }
    return {
        "schema": 1,
        "meta": {"model": DEFAULT_MODEL, "split": "dev", "conditions": list(conditions)},
        "metrics": metrics,
        "entries": entries,
    }


def test_a_replay_that_differs_only_in_what_a_run_measures_itself_is_exact() -> None:
    published = _run({"dev-a-A1": [_item(0, "correct", "2026-03-16")]})
    replayed = copy.deepcopy(published)
    for entry in replayed["entries"]:
        prediction = entry["conditions"]["ordnung"]["prediction"]
        prediction["fingerprint"] = "0" * 16
        prediction["calls"][0].update(wall_ms=99, backend="replay")
    replayed["metrics"]["ordnung"]["cost_usd"]["total"] = 0.3  # summed in another order
    (verdict,) = reproduce.compare_run(published, replayed).values()
    # the replay's numbers are pinned by value; a float summed in another order is the same value
    assert verdict.pop("metrics_at_head") == reproduce.metrics_digest(published["metrics"]["ordnung"])
    assert verdict == {
        "verdict": "exact",
        "right": [1, 1],
        "right_at_head": [1, 1],
        "drift": {"added": [], "removed": [], "values": []},
        "changes": [],
    }


def test_fields_added_since_and_other_values_are_drift_not_changed_dates() -> None:
    published = _run({"dev-a-A1": [_item(0, "correct", "2026-03-16"), _item(1, "unscored", "2026-04-01")]})
    replayed = copy.deepcopy(published)
    score = replayed["entries"][0]["conditions"]["ordnung"]["score"]
    score["check_filed"] = 0
    score["items"][1]["predicted"] = None  # an unscored item's date: no published number moves
    replayed["entries"][0]["conditions"]["ordnung"]["prediction"]["calls"][0]["cost_usd"] = 0.04
    replayed["metrics"]["ordnung"]["deadline_check"] = {"k": 0}
    (verdict,) = reproduce.compare_run(published, replayed).values()
    assert verdict["verdict"] == "same-dates" and verdict["changes"] == []
    assert verdict["drift"] == {
        "added": ["metrics.deadline_check", "score.check_filed"],
        "removed": [],
        "values": ["prediction.calls[]", "score.items[]"],
    }


def test_a_changed_date_is_listed_with_its_direction() -> None:
    published = _run(
        {
            "dev-a-A1": [_item(0, "wrong", "2026-03-17")],
            "dev-b-A1": [_item(0, "correct", "2026-03-16")],
            "dev-c-A1": [_item(0, "wrong", "2026-03-17")],
        }
    )
    replayed = _run(
        {
            "dev-a-A1": [_item(0, "correct", "2026-03-16")],
            "dev-b-A1": [_item(0, "missed", None)],
            "dev-c-A1": [_item(0, "wrong", "2026-03-18")],
        }
    )
    (verdict,) = reproduce.compare_run(published, replayed).values()
    assert verdict["verdict"] == "changed"
    assert (verdict["right"], verdict["right_at_head"]) == ([1, 3], [1, 3])
    assert verdict["changes"] == [
        {
            "entry_id": "dev-a-A1",
            "item": 0,
            "recorded": {"outcome": "wrong", "predicted": "2026-03-17"},
            "at_head": {"outcome": "correct", "predicted": "2026-03-16"},
            "direction": "better",
            "because": "",
        },
        {
            "entry_id": "dev-b-A1",
            "item": 0,
            "recorded": {"outcome": "correct", "predicted": "2026-03-16"},
            "at_head": {"outcome": "missed", "predicted": None},
            "direction": "worse",
            "because": "",
        },
        {
            "entry_id": "dev-c-A1",
            "item": 0,
            "recorded": {"outcome": "wrong", "predicted": "2026-03-17"},
            "at_head": {"outcome": "wrong", "predicted": "2026-03-18"},
            "direction": "other",
            "because": "",
        },
    ]


def test_a_published_count_that_moved_with_no_date_is_a_change_that_needs_a_reason() -> None:
    """The dates right (and late, and missed) as published must move only with the dates: a count that differs from
    the replay's while every date is the same is a change, which --write records and --check refuses until a person
    gives its reason."""
    published = _run(
        {"dev-a-A1": [_item(0, "correct", "2026-03-16")], "dev-b-A1": [_item(0, "correct", "2026-03-16")]}
    )
    replayed = copy.deepcopy(published)
    published["metrics"]["ordnung"]["due_date_accuracy"]["k"] = (
        1.0  # the count edited, or counted another way
    )
    published["metrics"]["ordnung"]["dangerous_late_rate"] = {"k": 1.0, "n": 2.0}
    replayed["metrics"]["ordnung"]["dangerous_late_rate"] = {"k": 0.0, "n": 2.0}
    fresh = reproduce.compare_run(published, replayed)
    verdict = fresh["ordnung"]
    assert verdict["verdict"] == "changed"
    assert (verdict["right"], verdict["right_at_head"]) == ([1, 2], [2, 2])
    assert verdict["changes"] == [
        {
            "entry_id": "metrics.due_date_accuracy",
            "item": None,
            "recorded": {"outcome": "due_date_accuracy", "predicted": "1/2"},
            "at_head": {"outcome": "due_date_accuracy", "predicted": "2/2"},
            "direction": "better",
            "because": "",
        },
        {
            "entry_id": "metrics.dangerous_late_rate",
            "item": None,
            "recorded": {"outcome": "dangerous_late_rate", "predicted": "1/2"},
            "at_head": {"outcome": "dangerous_late_rate", "predicted": "0/2"},
            "direction": "better",
            "because": "",
        },
    ]
    row = {
        "file": "2026-03-02-claude-sonnet-5-dev.json",
        "conditions": reproduce.merge_conditions(None, fresh),
    }
    written = reproduce.undeclared(row)
    assert (
        len(written) == 2
        and "metrics.due_date_accuracy" in written[0]
        and "1/2 → due_date_accuracy 2/2" in written[0]
    )
    assert len(reproduce.run_problems(row, fresh)) == 2
    for change in row["conditions"]["ordnung"]["changes"]:
        change["because"] = "the published file was edited by hand (this test)"
    assert reproduce.run_problems(row, fresh) == [] and reproduce.undeclared(row) == []
    # a date that moved explains its own count: no second entry for the count
    moved = _run(
        {"dev-a-A1": [_item(0, "wrong", "2026-03-17")], "dev-b-A1": [_item(0, "correct", "2026-03-16")]}
    )
    assert [c["entry_id"] for c in reproduce.compare_run(moved, replayed)["ordnung"]["changes"]] == [
        "dev-a-A1"
    ]


def test_the_replays_numbers_are_pinned_by_value_not_only_by_name() -> None:
    """A field that already drifts (published 62/63, the replay 63/63) must not hide a later move of its value: the
    index pins a digest of the replay's metrics, --check fails when it moves, and --write records the move with an
    empty reason that a person fills in."""
    published = _run({"dev-a-A1": [_item(0, "correct", "2026-03-16")]})
    replayed = copy.deepcopy(published)
    published["metrics"]["ordnung"]["extraction"] = {"sender": {"k": 62.0, "n": 63.0}}
    replayed["metrics"]["ordnung"]["extraction"] = {"sender": {"k": 63.0, "n": 63.0}}
    fresh = reproduce.compare_run(published, replayed)
    assert fresh["ordnung"]["drift"]["values"] == ["metrics.extraction"]
    row = {
        "file": "2026-03-02-claude-sonnet-5-dev.json",
        "conditions": reproduce.merge_conditions(None, fresh),
    }
    assert reproduce.run_problems(row, fresh) == [] and reproduce.undeclared(row) == []
    later = copy.deepcopy(replayed)
    later["metrics"]["ordnung"]["extraction"]["sender"]["k"] = 10.0
    again = reproduce.compare_run(published, later)
    assert again["ordnung"]["drift"] == fresh["ordnung"]["drift"]  # the names alone cannot tell
    problems = reproduce.run_problems(row, again)
    assert len(problems) == 1 and "metrics" in problems[0] and "moved" in problems[0]
    rewritten = {"file": row["file"], "conditions": reproduce.merge_conditions(row, again)}
    assert rewritten["conditions"]["ordnung"]["metrics_moved"] == {
        "from": fresh["ordnung"]["metrics_at_head"],
        "because": "",
    }
    assert reproduce.undeclared(rewritten) and reproduce.run_problems(rewritten, again)
    rewritten["conditions"]["ordnung"]["metrics_moved"]["because"] = "the extraction scorer (abc1234)"
    assert reproduce.run_problems(rewritten, again) == [] and reproduce.undeclared(rewritten) == []
    # the reason stays with the index while the replay gives the same numbers
    kept = reproduce.merge_conditions(rewritten, again)
    assert kept["ordnung"]["metrics_moved"]["because"] == "the extraction scorer (abc1234)"


def _row(published: dict[str, Any], replayed: dict[str, Any], because: str = "") -> dict[str, Any]:
    conditions = reproduce.compare_run(published, replayed)
    for verdict in conditions.values():
        for change in verdict["changes"]:
            change["because"] = because
    return {"file": "2026-03-02-claude-sonnet-5-dev.json", "conditions": conditions}


def test_an_undeclared_change_and_a_declaration_the_replay_no_longer_gives_fail() -> None:
    published = _run({"dev-a-A1": [_item(0, "wrong", "2026-03-17")]})
    fixed = _run({"dev-a-A1": [_item(0, "correct", "2026-03-16")]})
    fresh = reproduce.compare_run(published, fixed)
    undeclared = _row(published, fixed)
    problems = reproduce.run_problems(undeclared, fresh)
    assert len(problems) == 1 and "dev-a-A1" in problems[0] and "undeclared" in problems[0]
    declared = _row(published, fixed, because="the two-dates check (304e2bf8)")
    assert reproduce.run_problems(declared, fresh) == []
    # the code changes again: the declaration no longer describes what the replay gives
    assert reproduce.run_problems(declared, reproduce.compare_run(published, published))
    worse = _run({"dev-a-A1": [_item(0, "wrong", "2026-03-18")]})
    problems = reproduce.run_problems(declared, reproduce.compare_run(published, worse))
    assert problems and any("dev-a-A1" in problem for problem in problems)


def test_merge_keeps_the_reasons_of_changes_the_replay_still_gives() -> None:
    published = _run(
        {"dev-a-A1": [_item(0, "wrong", "2026-03-17")], "dev-b-A1": [_item(0, "wrong", "2026-03-17")]}
    )
    fixed = _run(
        {"dev-a-A1": [_item(0, "correct", "2026-03-16")], "dev-b-A1": [_item(0, "correct", "2026-03-16")]}
    )
    committed = _row(
        published,
        _run(
            {"dev-a-A1": [_item(0, "correct", "2026-03-16")], "dev-b-A1": [_item(0, "wrong", "2026-03-17")]}
        ),
        because="ADR 0016",
    )
    merged = reproduce.merge_conditions(committed, reproduce.compare_run(published, fixed))
    reasons = {change["entry_id"]: change["because"] for change in merged["ordnung"]["changes"]}
    assert reasons == {"dev-a-A1": "ADR 0016", "dev-b-A1": ""}


# --------------------------------------------------------------------------------------------------
# The index's static part, the cells and the commands
# --------------------------------------------------------------------------------------------------


def test_static_problems_name_a_changed_file_a_missing_row_and_an_extra_row(index: dict[str, Any]) -> None:
    fresh = reproduce.static_index(RESULTS_DIR)
    stale = copy.deepcopy(index)
    stale["results"][0]["sha256"] = "0" * 64
    del stale["results"][1]
    stale["results"].append({**stale["results"][2], "file": "2099-01-01-claude-sonnet-5-dev.json"})
    problems = reproduce.static_problems(stale, fresh)
    assert any(index["results"][0]["file"] in problem and "sha256" in problem for problem in problems)
    assert any(index["results"][1]["file"] in problem and "no row" in problem for problem in problems)
    assert any("2099-01-01-claude-sonnet-5-dev.json" in problem for problem in problems)


def _copy_results(tmp_path: Path, names: list[str]) -> Path:
    results = tmp_path / "results"
    results.mkdir()
    for name in names:
        shutil.copy(RESULTS_DIR / name, results / name)
    return results


def test_a_final_splits_results_file_makes_its_cell_a_replay_with_its_repeat(tmp_path: Path) -> None:
    results = _copy_results(tmp_path, ["2026-10-06-claude-sonnet-5-holdout3.json"])
    data = json.loads((results / "2026-10-06-claude-sonnet-5-holdout3.json").read_text(encoding="utf-8"))
    data["meta"].update(split="holdout4", repeat=2)
    (results / "2027-01-10-claude-sonnet-5-holdout4-r2.json").write_text(json.dumps(data), encoding="utf-8")
    static = reproduce.static_index(results)
    cells = {cell["cell"]: cell for cell in static["cells"]}
    assert cells["benchmark/holdout4/r2"]["status"] == "replayed"
    assert cells["benchmark/holdout4/r1"]["status"] == "not recorded yet"
    tasks = {task.name: task for task in reproduce.plan(static, results, tmp_path / "work")}
    argv = tasks["benchmark/holdout4/r2"].argv
    assert argv[argv.index("--split") + 1] == "holdout4" and argv[argv.index("--repeat") + 1] == "2"
    assert "benchmark/holdout4/r1" not in tasks


def test_a_final_recording_with_two_todays_is_refused(tmp_path: Path) -> None:
    """A final split's letters are built for the day they are recorded: a live file
    whose recording day is not its letters' today (a smoke's --allow-another-today, or a resume on the next day)
    is never indexed as the final run."""
    results = _copy_results(tmp_path, ["2026-10-06-claude-sonnet-5-holdout3.json"])
    data = json.loads((results / "2026-10-06-claude-sonnet-5-holdout3.json").read_text(encoding="utf-8"))
    data["meta"].update(split="holdout4", simulated_today=["2027-01-10"], recording_day="2027-01-10")
    target = results / "2027-01-10-claude-sonnet-5-holdout4.json"
    target.write_text(json.dumps(data), encoding="utf-8")
    reproduce.static_index(results)  # one today: indexed
    data["meta"].update(recording_day="2027-01-11")
    target.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(reproduce.ReproduceError, match="two todays"):
        reproduce.static_index(results)


def test_a_final_read_recorded_on_two_days_is_indexed_when_each_letter_keeps_its_unit_s_day(
    tmp_path: Path,
) -> None:
    """A final read may span several days of its window: each unit — a letter with all its conditions — keeps the day
    it was recorded on as its today. The index takes such a read when every letter's today is the day its predictions
    were recorded on, and refuses one letter told another day."""
    results = _copy_results(tmp_path, ["2026-10-06-claude-sonnet-5-holdout3.json"])
    data = json.loads((results / "2026-10-06-claude-sonnet-5-holdout3.json").read_text(encoding="utf-8"))
    days = ["2027-01-10", "2027-01-11"]
    for number, entry in enumerate(data["entries"]):
        entry["today"] = days[number % 2]
        for outcome in entry["conditions"].values():
            outcome["prediction"].update(recorded_on=entry["today"], cli_version="2.1.5 (Claude Code)")
    data["meta"].update(
        split="holdout4",
        simulated_today=days,
        recording_days=days,
        cli_versions=["2.1.5 (Claude Code)"],
        recording_day=days[1],
    )
    target = results / "2027-01-10-claude-sonnet-5-holdout4.json"
    target.write_text(json.dumps(data), encoding="utf-8")
    reproduce.static_index(results)  # each letter on its unit's day: indexed
    data["entries"][0]["today"] = "2027-01-12"  # one letter told another day than its unit's
    target.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(reproduce.ReproduceError, match="two todays"):
        reproduce.static_index(results)
    data["entries"][0]["today"] = days[0]
    data["meta"]["recording_days"] = days[:1]  # the read's days and its letters' days disagree
    target.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(reproduce.ReproduceError, match="two todays"):
        reproduce.static_index(results)


def test_a_replay_written_from_a_tree_with_changes_is_never_indexed(tmp_path: Path) -> None:
    """A replay's file names the commit it ran at (``meta.commit``) and the code paths that differed from it
    (``meta.dirty``, which the runner, the e2e run and the replays without the Land and with checks off record): one
    written from a tree with changes names a commit whose code did not write it, so it is refused until it is
    written again from a clean tree. A live recording is what it is; the analysis drops a read recorded so."""
    e2e, without, live = (
        "2026-10-30-claude-sonnet-5-e2e.json",
        "2026-10-08-claude-sonnet-5-without-land.json",
        "2026-10-06-claude-sonnet-5-holdout3.json",
    )
    results = _copy_results(tmp_path, [e2e, without, live])

    def dirty(name: str, paths: list[str]) -> None:
        data = json.loads((results / name).read_text(encoding="utf-8"))
        data["meta"]["dirty"] = paths
        (results / name).write_text(json.dumps(data), encoding="utf-8")

    for name in (e2e, without, live):
        dirty(name, [])
    reproduce.static_index(results)  # clean trees: indexed
    dirty(live, ["evals/generate.py"])
    reproduce.static_index(results)
    for name in (e2e, without):
        dirty(name, ["evals/generate.py", "evals/verify_labels.py"])
        with pytest.raises(reproduce.ReproduceError, match=f"{name}: written from a tree with changes to "):
            reproduce.static_index(results)
        dirty(name, [])


def test_the_final_analysis_is_checked_with_the_preregistration_and_the_reads_it_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The final analysis's row runs ``evals.analysis --prereg <the path it recorded> <its reads> --date <its date>
    --check`` from the repository's root: the earlier held-out splits it pools come from its ``pool_with`` again,
    never as reads (given as reads, the analysis refuses them), and the check passes on the file as written."""
    from test_analysis import World  # the synthetic final run of tests/test_analysis.py

    results = _copy_results(tmp_path, list(analysis.HELD_OUT_AS_RECORDED))
    world = World(tmp_path / "world", pool_with=analysis.HELD_OUT_AS_RECORDED, results=results)
    monkeypatch.setattr(analysis, "RECORDED_DIR", world.recorded)
    monkeypatch.setattr(analysis, "DATASET_DIR", world.dataset)
    folders = ["--results-dir", str(results), "--out-dir", str(results)]
    assert analysis.main([*world.cli_args(), *folders, "--write"]) == 0
    static = reproduce.static_index(results)
    (row,) = [row for row in static["results"] if row["kind"] == "analysis"]
    assert (row["file"], row["role"], row["check"]) == (
        "2027-01-03-claude-sonnet-5-final.json",
        "final",
        "analysis --check",
    )
    tasks = {task.name: task for task in reproduce.plan(static, results, tmp_path / "work")}
    argv = tasks["analysis/final"].argv
    names = ["holdout4-r1.json", "holdout4-r2.json", "holdout4-r3.json", "newkinds-r1.json"]
    reads = [str(results / name) for name in names]
    assert argv[2:] == [
        "evals.analysis",
        "--prereg",
        str(world.prereg_path.resolve()),
        *reads,
        "--date",
        "2027-01-03",
        "--check",
        *folders,
    ]
    assert analysis.main(argv[3:]) == 0


def test_every_task_is_a_strict_replay_into_the_work_folder(index: dict[str, Any], tmp_path: Path) -> None:
    """No task records, refreshes or writes into the checkout: replays go to the work folder, the checks only read."""
    work = tmp_path / "work"
    tasks = reproduce.plan(index, RESULTS_DIR, work)
    names = [task.name for task in tasks]
    for split in splits.recorded():
        assert f"benchmark/{split}/r1" in names
    assert {
        "without-land",
        "ask/dev/r1",
        "e2e/dev-holdout-holdout2-holdout3-test",
        "analysis/heldout-reanalysis",
        "presenter",
    } <= set(names)
    assert "ablation/dev-holdout-holdout2-holdout3-test" in names
    for task in tasks:
        assert task.argv[:2] == [sys.executable, "-m"], task.name
        for flag in ("--live", "--refresh", "--write", "--docs", "--prune-stale", "--write-manifest"):
            assert flag not in task.argv, (task.name, flag)
        for option in ("--results-dir", "--out"):
            if option in task.argv:
                assert Path(task.argv[task.argv.index(option) + 1]).is_relative_to(work), (task.name, option)
    by_name = {task.name: task.argv for task in tasks}
    assert by_name["ask/dev/r1"][3:] == index["gates"]["ask/dev"]["args"]
    e2e = by_name["e2e/dev-holdout-holdout2-holdout3-test"]
    assert "--no-write" in e2e and "--exact-parity" in e2e and "--compare" in e2e
    assert by_name["analysis/heldout-reanalysis"][2:] == ["evals.analysis", "--check"]
    assert by_name["presenter"][2:] == ["evals.present", "--check"]
    assert by_name["ablation/dev-holdout-holdout2-holdout3-test"][2:4] == [
        "scripts.eval_ablate_checks",
        "--check",
    ]


def test_the_replays_can_never_reach_a_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """With no ``ORDNUNG_CLAUDE_BIN`` the children get a path that doesn't exist (a call fails as "not installed");
    one that is set (the tests' fake Claude) is kept."""
    monkeypatch.delenv("ORDNUNG_CLAUDE_BIN", raising=False)
    env = reproduce.child_env(tmp_path)
    assert not Path(env["ORDNUNG_CLAUDE_BIN"]).exists() and env["ORDNUNG_OCR"] == "off"
    monkeypatch.setenv("ORDNUNG_CLAUDE_BIN", "/somewhere/fake_claude.py")
    assert reproduce.child_env(tmp_path)["ORDNUNG_CLAUDE_BIN"] == "/somewhere/fake_claude.py"


# --------------------------------------------------------------------------------------------------
# The command, end to end, with a stand-in for the replays
# --------------------------------------------------------------------------------------------------

SMALL = [
    "2026-10-06-claude-sonnet-5-holdout3.json",
    "2026-10-01-claude-sonnet-5-holdout2.json",
    "2026-09-29-sonnet-dev.json",
]


def _stand_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, results: Path, *, fixed: bool) -> list[str]:
    """Replace the replays: each benchmark task's output is the newest published file of its split (holdout2's
    injection letter right when ``fixed``), every check passes."""
    ran: list[str] = []

    def run_tasks(
        tasks: list[reproduce.Task], *, jobs: int, env: dict[str, str], say: Any
    ) -> dict[str, reproduce.Done]:
        done = {}
        for task in tasks:
            ran.append(task.name)
            if task.out is not None:
                task.out.mkdir(parents=True, exist_ok=True)
                split = task.name.split("/")[1]
                # the newest file of the split (none: holdout3's, a split no row of this folder is compared with)
                sources = sorted(results.glob(f"*-{split}.json")) or [results / SMALL[0]]
                source = sources[-1]
                data = json.loads(source.read_text(encoding="utf-8"))
                if fixed and split == "holdout2":
                    for entry in data["entries"]:
                        if entry["id"] == "holdout2-adversarial-injection_visible-1":
                            item = entry["conditions"]["ordnung"]["score"]["items"][0]
                            assert item["outcome"] == "missed"
                            item.update(
                                outcome="correct", predicted=item["expected"], direction=None, days_off=None
                            )
                    # as a replay counts it: the date found and right moves its counts with it
                    metrics = data["metrics"]["ordnung"]
                    metrics["due_date_accuracy"]["k"] += 1
                    metrics["missed_rate"]["k"] -= 1
                (task.out / source.name).write_text(json.dumps(data), encoding="utf-8")
            done[task.name] = reproduce.Done(task.name, 0, 0.1, tmp_path / "log")
        return done

    monkeypatch.setattr(reproduce, "run_tasks", run_tasks)
    monkeypatch.setattr(reproduce, "gate_problems", lambda index, replays, done: ([], []))
    return ran


def _main(results: Path, tmp_path: Path, *args: str) -> int:
    return reproduce.main(
        [
            *args,
            "--results-dir",
            str(results),
            "--index",
            str(results / "INDEX.json"),
            "--items",
            str(results / "items.csv"),
            "--work",
            str(tmp_path / "work"),
        ]
    )


def test_write_then_check_on_a_small_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    results = _copy_results(tmp_path, SMALL)
    ran = _stand_in(tmp_path, monkeypatch, results, fixed=True)
    assert _main(results, tmp_path, "--check") == 2  # no index yet
    assert "INDEX.json" in capsys.readouterr().err
    # the holdout2 change is new: --write records it but can't declare it
    assert _main(results, tmp_path, "--write") == 1
    out = capsys.readouterr()
    assert "undeclared" in out.err and "holdout2-adversarial-injection_visible-1" in out.err
    index = json.loads((results / "INDEX.json").read_text(encoding="utf-8"))
    (change,) = next(row for row in index["results"] if row["file"] == SMALL[1])["conditions"]["ordnung"][
        "changes"
    ]
    assert change["because"] == "" and change["direction"] == "better"
    # a person declares it: the check passes, and a second --write keeps the reason
    change["because"] = "the completeness re-ask, ADR 0016"
    for row in index["results"]:
        if row["file"] == SMALL[1]:
            row["conditions"]["ordnung"]["changes"] = [change]
    (results / "INDEX.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
    assert _main(results, tmp_path, "--check") == 0
    board = capsys.readouterr().out
    assert (
        "results files 3: exact 1 · same dates 0 · changed by a declared fix 1 · checked 0 · superseded 0 · archived 1"
        in board
    )
    assert "not recorded yet" in board
    assert "benchmark/holdout3/r1" in ran and not any(name.startswith("benchmark/holdout4") for name in ran)
    assert _main(results, tmp_path, "--write") == 0
    assert "ADR 0016" in (results / "INDEX.json").read_text(encoding="utf-8")


def test_only_and_skip_with_the_same_cells_replay_every_task_once_between_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CI runs the replay in two parts side by side: ``--only`` some cells, and ``--skip`` the same cells. Between
    them every task runs once, each part passes on its own (keeping what the index says of the rows it didn't
    replay), and ``--write``, which needs every task, takes neither."""
    results = _copy_results(tmp_path, SMALL[:1])
    ran = _stand_in(tmp_path, monkeypatch, results, fixed=False)
    assert _main(results, tmp_path, "--write") == 0
    every = sorted(ran)
    parts = []
    for select in ("--only", "--skip"):
        ran.clear()
        assert _main(results, tmp_path, "--check", select, "benchmark") == 0, select
        parts.append(sorted(ran))
    first, second = parts
    assert first and second and not set(first) & set(second) and sorted(first + second) == every
    assert all(name.startswith("benchmark/") for name in first)
    for select in ("--only", "--skip"):
        with pytest.raises(SystemExit):
            _main(results, tmp_path, "--write", select, "benchmark")


def test_check_fails_on_an_edited_results_file_a_stale_csv_or_a_failed_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    results = _copy_results(tmp_path, SMALL[:1])
    _stand_in(tmp_path, monkeypatch, results, fixed=False)
    assert _main(results, tmp_path, "--write") == 0
    assert _main(results, tmp_path, "--check") == 0
    csv_path = results / "items.csv"
    csv_path.write_text(csv_path.read_text(encoding="utf-8") + "x\n", encoding="utf-8")
    assert _main(results, tmp_path, "--check") == 1
    assert "items.csv" in capsys.readouterr().err
    assert _main(results, tmp_path, "--write") == 0
    path = results / SMALL[0]
    path.write_text(
        path.read_text(encoding="utf-8").replace('"split": "holdout3"', '"split":  "holdout3"', 1),
        encoding="utf-8",
    )
    assert _main(results, tmp_path, "--check") == 1
    assert f"{SMALL[0]}: sha256" in capsys.readouterr().err


def test_a_run_as_recorded_is_pinned_by_its_sha256_and_write_cannot_take_new_bytes_silently(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A recording is never rewritten. A live Ask run as recorded is checked with the answers its own day's check gave
    (``--check-docs`` reads them from the file), so its bytes are what pins it: one whose bytes moved since INDEX.json
    pinned them fails --check, and --write does not take them silently but records the move with an empty reason
    (``sha256_moved``), as a replay's moved metrics are; --check fails until a person gives it."""
    name = "2026-10-30-claude-sonnet-5-ask.json"
    results = _copy_results(tmp_path, [SMALL[0], name])
    _stand_in(tmp_path, monkeypatch, results, fixed=False)
    assert _main(results, tmp_path, "--write") == 0
    pinned = reproduce.sha256_file(results / name)
    # one kept answer edited and its scores made to match: what --check-docs alone accepts
    path = results / name
    data = json.loads(path.read_text(encoding="utf-8"))
    entry = next(item for item in data["questions"] if item["id"] == "deadline-arbeitsvertrag_werkstudent-0")
    entry["turn"].update(final="I can't find that in your records.", cited=[], claims=[])
    entry["scores"]["correct_final"] = False
    data["summary"]["accuracy"]["k"] -= 1
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    capsys.readouterr()
    assert _main(results, tmp_path, "--check") == 1
    assert f"{name}: a run as recorded is never rewritten" in capsys.readouterr().err
    assert _main(results, tmp_path, "--write") == 1
    err = capsys.readouterr().err
    assert f"{name}: a run as recorded is never rewritten" in err and "undeclared" in err
    index = json.loads((results / "INDEX.json").read_text(encoding="utf-8"))
    row = next(row for row in index["results"] if row["file"] == name)
    assert row["sha256"] == reproduce.sha256_file(path) != pinned
    assert row["sha256_moved"] == {"from": pinned, "because": ""}
    assert _main(results, tmp_path, "--check") == 1  # even after --write
    assert "undeclared" in capsys.readouterr().err
    # a person declares it: the check passes, and a second --write keeps the reason
    row["sha256_moved"]["because"] = "edited by hand (this test)"
    (results / "INDEX.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
    assert _main(results, tmp_path, "--check") == 0
    assert _main(results, tmp_path, "--write") == 0
    kept = json.loads((results / "INDEX.json").read_text(encoding="utf-8"))
    assert next(row for row in kept["results"] if row["file"] == name)["sha256_moved"] == {
        "from": pinned,
        "because": "edited by hand (this test)",
    }


def test_a_run_as_recorded_rewritten_as_a_re_scoring_stays_pinned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A run as recorded whose bytes are rewritten to say they are a re-scoring (schema 2, "backend": "replay") is
    still the recording INDEX.json pinned: the pin goes by the committed row as well as by the file, so --check fails,
    --write records the move with an empty reason, and once declared the move stays through the next --write."""
    name = "2026-10-30-claude-sonnet-5-ask.json"
    results = _copy_results(tmp_path, [SMALL[0], name])
    _stand_in(tmp_path, monkeypatch, results, fixed=False)
    assert _main(results, tmp_path, "--write") == 0
    pinned = reproduce.sha256_file(results / name)
    path = results / name
    data = json.loads(path.read_text(encoding="utf-8"))
    data.update(schema=2, backend="replay", recorded="2026-10-30")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    capsys.readouterr()
    assert _main(results, tmp_path, "--check") == 1
    assert f"{name}: a run as recorded is never rewritten" in capsys.readouterr().err
    assert _main(results, tmp_path, "--write") == 1
    assert "undeclared" in capsys.readouterr().err
    index = json.loads((results / "INDEX.json").read_text(encoding="utf-8"))
    row = next(row for row in index["results"] if row["file"] == name)
    assert row["sha256_moved"] == {"from": pinned, "because": ""}
    assert _main(results, tmp_path, "--check") == 1  # even after --write
    assert "undeclared" in capsys.readouterr().err
    row["sha256_moved"]["because"] = "relabelled by hand (this test)"
    (results / "INDEX.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
    assert _main(results, tmp_path, "--check") == 0
    assert _main(results, tmp_path, "--write") == 0
    kept = json.loads((results / "INDEX.json").read_text(encoding="utf-8"))
    assert next(row for row in kept["results"] if row["file"] == name)["sha256_moved"] == {
        "from": pinned,
        "because": "relabelled by hand (this test)",
    }


def test_no_run_as_recorded_moved_undeclared(rows: dict[str, dict[str, Any]]) -> None:
    """The committed index pins every live Ask run as recorded, and declares any move of one with its reason."""
    recorded = [name for name, row in rows.items() if reproduce.is_as_recorded(row)]
    # and the held-out Ask set's runs once the final run is published
    held_out = [name for name, row in rows.items() if row.get("role") == "final" and row.get("kind") == "ask"]
    assert sorted(recorded) == sorted(
        [
            "2026-09-29-sonnet-ask.json",
            "2026-09-30-claude-sonnet-5-ask.json",
            "2026-10-01-claude-sonnet-5-ask.json",
            "2026-10-30-claude-sonnet-5-ask.json",
            *held_out,
        ]
    )
    for name in recorded:
        moved = rows[name].get("sha256_moved")
        assert moved is None or re.search(
            r"\b[0-9a-f]{7,40}\b|ADR \d{4}|\d{4}-\d{2}-\d{2}-[\w.-]+\.json", moved["because"]
        ), name
    assert not any("sha256_moved" in row for name, row in rows.items() if name not in recorded)


# --------------------------------------------------------------------------------------------------
# The final run's readings replayed another way: without the sender's Land, the check ablation, end to end
# --------------------------------------------------------------------------------------------------

WITHOUT_LAND = "2026-10-08-claude-sonnet-5-without-land.json"
#: the published check ablation of the earlier splits (it supersedes the one of 30 Oct 2026)
ABLATION = "2026-11-04-claude-sonnet-5-checks-ablated.json"
E2E = "2026-10-30-claude-sonnet-5-e2e.json"


def _a_read_of_holdout4(results: Path, source: str, name: str, repeat: int) -> None:
    """A results file of ``source``'s kind for holdout4's read ``repeat``, as the script writes it (holdout3's
    numbers stand in)."""
    data = json.loads((results / source).read_text(encoding="utf-8"))
    data["splits"] = {"holdout4": data["splits"]["holdout3"]}
    data["meta"].update(date=name[:10], repeat=repeat)
    (results / name).write_text(json.dumps(data), encoding="utf-8")


def test_the_final_run_is_replayed_without_the_land_and_ablated_once_per_read(tmp_path: Path) -> None:
    """``without-land/holdout4/rN`` and ``ablation/holdout4/rN``: each read of holdout4 its own cell and its own
    task, never superseded by another read; the published replay of the earlier splits keeps its cell, gate and
    command."""
    results = _copy_results(tmp_path, [WITHOUT_LAND, ABLATION])
    model = DEFAULT_MODEL
    _a_read_of_holdout4(results, WITHOUT_LAND, f"2027-01-12-{model}-without-land-holdout4.json", 1)
    _a_read_of_holdout4(results, WITHOUT_LAND, f"2027-01-12-{model}-without-land-holdout4-r2.json", 2)
    _a_read_of_holdout4(results, ABLATION, f"2027-01-12-{model}-checks-ablated-holdout4-r3.json", 3)
    static = reproduce.static_index(results)
    cells = {cell["cell"]: cell for cell in static["cells"]}
    assert cells["without-land"] == {
        "cell": "without-land",
        "status": "replayed",
        "checks": [WITHOUT_LAND],
        "gate": "without-land",
    }
    assert cells["without-land/holdout4/r1"]["checks"] == [f"2027-01-12-{model}-without-land-holdout4.json"]
    assert cells["without-land/holdout4/r2"]["checks"] == [
        f"2027-01-12-{model}-without-land-holdout4-r2.json"
    ]
    assert cells["ablation/holdout4/r3"]["checks"] == [f"2027-01-12-{model}-checks-ablated-holdout4-r3.json"]
    for name in ("without-land/holdout4/r3", "ablation/holdout4/r1", "ablation/holdout4/r2"):
        assert cells[name]["status"] == "not recorded yet" and cells[name]["needs"], name
    assert cells["ablation/dev-holdout-holdout2-holdout3-test"]["checks"] == [ABLATION]
    assert "ablation/holdout4" not in cells
    rows = {row["file"]: row for row in static["results"]}
    assert all(row["check"] != "hash" for row in rows.values())  # no read supersedes another
    assert rows[f"2027-01-12-{model}-without-land-holdout4-r2.json"]["repeat"] == 2
    assert "repeat" not in rows[WITHOUT_LAND]  # the published files' rows are as they were
    work = tmp_path / "work"
    tasks = {task.name: task for task in reproduce.plan(static, results, work)}
    old = tasks["without-land"].argv
    assert old[old.index("--splits") + 1 : old.index("--out")] == [
        "test",
        "holdout",
        "holdout2",
        "holdout3",
        "dev",
    ]
    assert "--repeat" not in old and tasks["without-land"].out == work / "without-land"
    second = tasks["without-land/holdout4/r2"]
    assert second.argv[second.argv.index("--splits") + 1] == "holdout4"
    assert second.argv[second.argv.index("--repeat") + 1] == "2"
    assert second.argv[second.argv.index("--date") + 1] == "2027-01-12"
    assert "--repeat" not in tasks["without-land/holdout4/r1"].argv
    outs = [task.out for name, task in tasks.items() if name.startswith("without-land")]
    assert len(set(outs)) == 3 and all(out is not None and out.is_relative_to(work) for out in outs)
    assert tasks["ablation/holdout4/r3"].argv[2:] == [
        "scripts.eval_ablate_checks",
        "--check",
        str(results / f"2027-01-12-{model}-checks-ablated-holdout4-r3.json"),
    ]
    published = json.loads((results / f"2027-01-12-{model}-without-land-holdout4-r2.json").read_text())
    replayed = copy.deepcopy(published)
    replayed["splits"]["holdout4"]["entries"] += 1
    assert reproduce.without_land_problems(published, replayed, "without-land/holdout4/r2") == [
        "without-land/holdout4/r2 holdout4: the replay doesn't give the published numbers"
    ]


def test_the_final_run_end_to_end_is_held_to_what_it_publishes(tmp_path: Path) -> None:
    """The earlier splits' end-to-end run keeps its gates (exact parity, no late reminder); the final splits' run
    is compared with its file and held to what it publishes, whatever the final run shows."""
    results = _copy_results(tmp_path, [E2E])
    data = json.loads((results / E2E).read_text(encoding="utf-8"))
    data["meta"]["splits"] = ["holdout4", "newkinds"]
    every = data["metrics"]["all"]
    every["late_reminders"] = ["holdout4-tax_assessment-K1#0"]
    every["parity"]["differ"] = ["holdout4-tax_assessment-K2#0"]
    final = results / f"2027-01-14-{DEFAULT_MODEL}-e2e-holdout4-newkinds.json"
    final.write_text(json.dumps(data), encoding="utf-8")
    static = reproduce.static_index(results)
    cells = {cell["cell"]: cell for cell in static["cells"]}
    assert cells["e2e/holdout4-newkinds"]["checks"] == [final.name]
    assert cells["e2e/dev-holdout-holdout2-holdout3-test"]["checks"] == [E2E]
    tasks = {task.name: task.argv for task in reproduce.plan(static, results, tmp_path / "work")}
    earlier = tasks["e2e/dev-holdout-holdout2-holdout3-test"]
    assert "--exact-parity" in earlier and earlier[earlier.index("--max-late-reminders") + 1] == "0"
    held = tasks["e2e/holdout4-newkinds"]
    assert held[held.index("--splits") + 1 : held.index("--no-write")] == ["holdout4", "newkinds"]
    assert held[held.index("--compare") + 1] == str(final)
    assert "--exact-parity" not in held and held[held.index("--max-late-reminders") + 1] == "1"
    every["late_reminders"], every["parity"]["differ"] = [], []
    final.write_text(json.dumps(data), encoding="utf-8")
    static = reproduce.static_index(results)
    held = {task.name: task.argv for task in reproduce.plan(static, results, tmp_path / "work")}[
        "e2e/holdout4-newkinds"
    ]
    assert "--exact-parity" in held and held[held.index("--max-late-reminders") + 1] == "0"


def test_a_re_scoring_of_a_final_replay_is_checked_and_the_published_file_is_pinned(tmp_path: Path) -> None:
    """A later commit that moves a final split's replay writes a re-scoring beside it (``…-rescored.json``; the
    end-to-end one names its splits before ``e2e``): that is the file the replay is checked against, and the published
    file stays as it is, checked by its hash."""
    results = _copy_results(tmp_path, [WITHOUT_LAND, E2E])
    model = DEFAULT_MODEL
    published = f"2027-01-12-{model}-without-land-holdout4-r2.json"
    rescored = f"2027-02-01-{model}-without-land-holdout4-r2-rescored.json"
    _a_read_of_holdout4(results, WITHOUT_LAND, published, 2)
    _a_read_of_holdout4(results, WITHOUT_LAND, rescored, 2)
    data = json.loads((results / E2E).read_text(encoding="utf-8"))
    data["meta"]["splits"] = ["holdout4", "newkinds"]
    e2e_published = f"2027-01-14-{model}-e2e-holdout4-newkinds.json"
    e2e_rescored = f"2027-02-01-{model}-holdout4-newkinds-e2e-rescored.json"
    for name in (e2e_published, e2e_rescored):
        (results / name).write_text(json.dumps(data), encoding="utf-8")
    static = reproduce.static_index(results)
    rows = {row["file"]: row for row in static["results"]}
    cells = {cell["cell"]: cell for cell in static["cells"]}
    assert cells["without-land/holdout4/r2"]["checks"] == [rescored]
    assert cells["e2e/holdout4-newkinds"]["checks"] == [e2e_rescored]
    assert (rows[published]["check"], rows[e2e_published]["check"]) == ("hash", "hash")
    assert (rows[rescored]["role"], rows[e2e_rescored]["role"]) == ("re-scored", "re-scored")
    assert (rows[published]["role"], rows[e2e_published]["role"]) == ("replay", "replay")
    tasks = {task.name: task.argv for task in reproduce.plan(static, results, tmp_path / "work")}
    held = tasks["e2e/holdout4-newkinds"]
    assert held[held.index("--compare") + 1] == str(results / e2e_rescored)


def _gate_replay(right: int, late: int, n: int = 100) -> dict[str, Any]:
    """A benchmark replay's results as the scoreboard reads them: Ordnung's exact dates right and dangerously late."""
    return {
        "metrics": {
            "ordnung": {
                "due_date_accuracy": {"k": float(right), "n": float(n), "value": right / n},
                "dangerous_late_rate": {"k": float(late), "n": float(n), "value": late / n},
            }
        }
    }


def test_the_scoreboard_holds_every_gate_ci_runs_and_says_what_it_checked(tmp_path: Path) -> None:
    """Every gate of ``ci.yml`` is held to its own replay: a final split's later reads (``benchmark/<split>/r2``)
    too, each with its own limit on dangerously late dates, and each held-out Ask run's gate by its replay's exit.
    The scoreboard names each gate and its limits, never a claim over gates it did not check."""
    log = tmp_path / "log"
    index = {
        "gates": {
            "ask/dev": {"args": []},
            "ask/heldout/r1": {"args": ["--set", "heldout", "--repeat", "1"]},
            "ask/heldout/r2": {"args": ["--set", "heldout", "--repeat", "2"]},
            "benchmark/holdout4": {
                "conditions": ["ordnung"],
                "min_accuracy": 0.9,
                "max_dangerous_late": 0.01,
            },
            "benchmark/holdout4/r2": {
                "conditions": ["ordnung"],
                "min_accuracy": 0.9,
                "max_dangerous_late": 0.01,
            },
            "benchmark/holdout4/r3": {
                "conditions": ["ordnung"],
                "min_accuracy": 0.95,
                "max_dangerous_late": 0.0,
            },
            "without-land": {"published": "x.json"},
        }
    }
    replays = {
        "benchmark/holdout4/r1": _gate_replay(95, 1),
        "benchmark/holdout4/r2": _gate_replay(95, 1),
        "benchmark/holdout4/r3": _gate_replay(94, 1),
    }
    done = {name: reproduce.Done(name, 0, 1.0, log) for name in [*replays, "ask/dev/r1", "ask/heldout/r1"]}
    done["ask/heldout/r2"] = reproduce.Done("ask/heldout/r2", 1, 1.0, log)
    problems, parts = reproduce.gate_problems(index, replays, done)
    assert problems == [
        "gate benchmark/holdout4/r3: Ordnung 94/100 < 0.95",
        "gate benchmark/holdout4/r3: Ordnung dangerously late 0.01 > 0.0",
    ]
    assert parts == [
        "Ask (development set) ✓",
        "Ask held-out r1 ✓",
        "Ask held-out r2 ✗",
        "holdout4 95/100 ≥ 0.9, late 1/100 ≤ 0.01 ✓",
        "holdout4 r2 95/100 ≥ 0.9, late 1/100 ≤ 0.01 ✓",
        "holdout4 r3 94/100 ≥ 0.95, late 1/100 ≤ 0.0 ✗",
    ]
    assert not any("everywhere" in part for part in parts)
    # a partial run (--only) holds only the gates it replayed, and says only those
    problems, parts = reproduce.gate_problems(index, {}, {})
    assert (problems, parts) == ([], [])
