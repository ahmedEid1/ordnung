"""The deadlines the law adds to a letter in the benchmark's Ordnung condition (``origin="rule"``): filed as the app
files them (``ingest.plan.law_dates``), scored with the other to-dos, counted apart in the report, and never part
of the reading's extraction metrics. Replay only: no model call, nothing written to ``evals/results``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from evals import run as eval_run
from evals.conditions import CallLog, MeteredBackend, prepare_document, run_ordnung
from evals.metrics import score_document, summarise_condition
from evals.records import PredictedItem, Prediction, load_manifest

from ordnung.llm.replay import ReplayBackend
from ordnung.llm.runtime import LLMService

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "evals" / "dataset" / "manifest.json"
RECORDED = ROOT / "evals" / "recorded" / "claude-sonnet-5"
#: An operating-cost statement whose recorded reading dates no to-do at all: the deadline to object is the law's alone.
STATEMENT = "newkinds-betriebskosten-3"
#: A rent increase whose recorded reading has a to-do to decide on it, with no date: the law's date is all it gets.
RENT_INCREASE = "newkinds-mieterhoehung-2"


def _entry(entry_id: str) -> Any:
    return {e.id: e for e in load_manifest(MANIFEST)}[entry_id]


async def _replayed(entry: Any, tmp_path: Path) -> Prediction:
    """The recorded reading of ``entry``, as the benchmark's Ordnung condition replays it."""
    document = prepare_document(entry, MANIFEST.parent, tmp_path)
    backend = eval_run.RecordedFailures(ReplayBackend(RECORDED), RECORDED, record=False)
    llm = LLMService(MeteredBackend(backend, CallLog(), timeout_s=60))
    return await run_ordnung(entry, document, llm, model="claude-sonnet-5")


async def test_the_deadline_the_law_adds_is_filed_as_the_app_files_it(tmp_path: Path) -> None:
    """The recorded reading names no date; the law's deadline to object to the statement (§ 556 Abs. 3 S. 5 BGB) is
    filed, counted from the day the messenger put the statement in the letter box (as the letter states), and scores
    right."""
    entry = _entry(STATEMENT)
    prediction = await _replayed(entry, tmp_path)
    assert [item.due_date for item in prediction.items if item.origin != "rule"] == [None]
    [law] = [item for item in prediction.items if item.origin == "rule"]
    assert (law.kind, law.due_date, law.confidence) == ("deadline", "2027-11-22", "high")
    assert law.spec is not None and law.spec["legal_basis"] == "§ 556 Abs. 3 S. 5 BGB"
    assert {"bgb_188", "bgb_193"} <= set(law.rule_ids) and not law.needs_check
    score = score_document(entry, prediction)
    [required] = [item for item in score.items if item.required]
    assert required.outcome == "correct"
    assert required.pred_index is not None and prediction.items[required.pred_index] is law
    assert (score.rule_filed, score.rule_false_alarms) == (1, 0)


async def test_the_law_s_date_is_filed_on_the_reading_s_own_undated_to_do(tmp_path: Path) -> None:
    """The recorded reading has the decision on the rent increase as a to-do and names no date; it is filed with the
    law's consent deadline (§ 558b Abs. 2 BGB), counted from the day the messenger put the request in the letter box
    (as the letter states), scores right, and no second to-do is filed for it."""
    entry = _entry(RENT_INCREASE)
    prediction = await _replayed(entry, tmp_path)
    [item] = prediction.items
    assert (item.origin, item.due_date, item.confidence) == ("model", "2027-02-01", "high")
    assert item.spec is not None and item.spec["type"] == "none"
    assert "bgb_558b" in item.rule_ids and not item.needs_check
    score = score_document(entry, prediction)
    [required] = [outcome for outcome in score.items if outcome.required]
    assert required.outcome == "correct"
    assert (score.rule_filed, score.rule_false_alarms) == (0, 0)


def test_a_law_added_to_do_counts_apart_from_the_reading() -> None:
    """Unmatched, it is no false positive of the reading's, but a law-added to-do the labels don't ask for; a
    wrong one is the rules engine's error ("computing"), never the reading's."""
    entry = _entry("dev-contract_confirmation-A1")
    stray = PredictedItem(kind="deadline", title="Decide on it", due_date="2031-01-01", origin="rule")
    score = score_document(
        entry, Prediction(entry_id=entry.id, condition="ordnung", model="m", items=[stray])
    )
    assert score.false_positives == 0
    assert (score.rule_filed, score.rule_false_alarms) == (1, 1)
    assert summarise_condition([score], resamples=50)["law_deadlines"] == {"filed": 1, "unmatched": 1}

    entry = _entry("dev-municipal_decision-A1")
    [truth] = entry.truth.items[:1]
    wrong = PredictedItem(kind=truth.kind, title=truth.title, due_date="2001-01-01", origin="rule")
    score = score_document(
        entry, Prediction(entry_id=entry.id, condition="ordnung", model="m", items=[wrong])
    )
    [scored] = [item for item in score.items if item.predicted == "2001-01-01"]
    assert scored.outcome != "correct" and scored.cause == "computing"
    assert (score.rule_filed, score.rule_false_alarms) == (1, 0)


def test_the_reading_s_own_to_do_for_a_law_deadline_is_scored_as_the_app_files_it() -> None:
    """One duty, one to-do (``plan.law_dates``): the reading's own to-do that takes the law's date is scored with the
    law's date, receipt and "Please check", as the app files it; one that keeps an earlier date says the law's."""
    from datetime import date

    from evals.conditions import _answering

    from ordnung.ingest.plan import LawDate, OwnDate, law_dates
    from ordnung.models import DateSpec
    from ordnung.rules import RuleContext
    from ordnung.rules.routing import derived_deadlines

    ctx = RuleContext(
        today=date(2026, 12, 21),
        document_date=date(2026, 12, 14),
        received_date=date(2026, 12, 17),
        received_confirmed=True,
        letter_kind="dismissal",
        end_date=date(2027, 5, 31),
    )
    register = DateSpec(type="none", nature="declaration", text="umgehend")
    own = [OwnDate(register, [], None, "Register as job-seeking (arbeitsuchend)")]
    [_, law] = law_dates(derived_deadlines("dismissal", end=ctx.end_date), own, ctx, [], postal_buffer_days=3)
    assert isinstance(law, LawDate) and law.redated and not law.wanted
    item = PredictedItem(
        kind="task", title="Register as job-seeking", grounding="verified", needs_check=False
    )
    scored = _answering(item, law)
    assert (scored.due_date, scored.confidence, scored.needs_check) == ("2027-02-28", "high", False)
    assert "sgb3_38" in scored.rule_ids and "gives no date" in scored.notes[-1]
    assert _answering(
        item.model_copy(update={"grounding": "unverified"}), law
    ).needs_check  # its quote not found
    assert _answering(item, None) is item
    # an earlier date of the reading's own is kept, with the law's in its notes
    early = PredictedItem(kind="task", title="Register", due_date="2027-01-15", notes=["x"])
    kept = LawDate(law.entry, law.receipt, (), False, 0, False, "2027-01-15")
    assert _answering(early, kept).notes == [
        "x",
        "By law the date is Sun 28 Feb 2027 (§ 38 Abs. 1 SGB III); the letter's earlier date is kept.",
    ]
    same = LawDate(law.entry, law.receipt, (), False, 0, False, "2027-02-28")
    assert _answering(early.model_copy(update={"due_date": "2027-02-28"}), same).notes == ["x"]
