"""End-to-end tests for the benchmark runner (``evals/run.py``) without any network.

A ``FakeBackend`` answers like a plausible model: transcripts are the letter's own text, the
extraction and the baseline answers are built from the truth (the ``llm_only`` answer is one day
late on purpose). The tests run all three conditions on three real dataset entries (a tax
assessment, a phone photo of an invoice and a contract confirmation) and check the results JSON,
``docs/evals.md``, the chart, resuming from the cache, recording and replaying, and replay misses.
"""

from __future__ import annotations

import ast
import asyncio
import dataclasses
import functools
import json
from collections.abc import AsyncIterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pdfplumber
import pytest
from evals import harness, splits
from evals import run as eval_run
from evals.conditions import TOOL_PREFIX
from evals.records import Entry, TruthItem, load_manifest

from helpers_tables import check_rows, check_rows_async
from ordnung.assistant.rules_tools import RulesTools, render
from ordnung.llm.base import (
    ClaudeBadOutput,
    LLMError,
    LLMRequest,
    LLMResponse,
    ReplayMiss,
    StreamEvent,
    ToolCall,
    Usage,
)
from ordnung.llm.fake import FakeBackend
from ordnung.llm.replay import RecordingBackend, ReplayBackend

ROOT = Path(__file__).resolve().parents[1]

MANIFEST = ROOT / "evals" / "dataset" / "manifest.json"
IDS = ["dev-contract_confirmation-A1", "dev-invoice_relative-A1-photo", "dev-tax_assessment-A1"]
PARTY_KIND_BY_SCOPE = {"ao": "tax_office", "sgbx": "health_insurer", "vwvfg": "authority"}
PARTY_KIND_BY_FAMILY = {
    "fine_bussgeld": "authority",
    "appointment": "authority",
    "contract_confirmation": "gym",
}
PERIOD_WORDS = {"months": "Monat", "days": "Tagen", "weeks": "Wochen"}


# --------------------------------------------------------------------------------------------------
# A plausible fake model
# --------------------------------------------------------------------------------------------------


def _german(value: str | None) -> str:
    return "" if not value else f"{value[8:10]}.{value[5:7]}.{value[:4]}"


@functools.cache
def _manifest_views() -> tuple[dict[str, dict[str, Any]], dict[str, Entry]]:
    """The benchmark's manifest, raw and as entries, by id: parsed once and only ever read."""
    raw = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {entry["id"]: entry for entry in raw["entries"]}, {
        entry.id: entry for entry in load_manifest(MANIFEST)
    }


@functools.cache
def _pdf_text(path: Path) -> str:
    """A letter file's text, extracted once per file (keyed by the file, not by an entry's id)."""
    with pdfplumber.open(path) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


class Responder:
    """Answers transcribe, extract and eval_baseline requests for the benchmark's own letters."""

    def __init__(self) -> None:
        raw, entries = _manifest_views()
        self.raw = dict(raw)
        self.entries = dict(entries)

    def text(self, entry: Entry) -> str:
        source = self.entries[entry.source_id] if entry.source_id else entry
        return _pdf_text(source.path(MANIFEST.parent).resolve())

    def quote(self, entry: Entry, *needles: str) -> str:
        lines = [line.strip() for line in self.text(entry).splitlines() if line.strip()]
        return next((line for line in lines if any(n and n in line for n in needles)), lines[0])

    def __call__(self, req: LLMRequest) -> dict[str, Any] | LLMResponse:
        entry = self.entries[req.doc_ids[0]]
        if req.purpose == "transcribe":
            return {"text": self.text(entry), "language": "de", "legible": True}
        if req.purpose == "extract":
            return self.extraction(entry)
        assert req.purpose == "eval_baseline"
        condition = req.prompt_version.split(".", 1)[0]
        if condition == "llm_rules_tool":
            return self.with_tools(entry)
        return self.baseline(entry, late=condition == "llm_only")

    def with_tools(self, entry: Entry) -> LLMResponse:
        """An agent with a calculator: it asks the real rules tools for every date and answers with
        their dates — except on the photo, where it overrides the tool by a day. On the tax letter it
        first sends a misspelt spec, which the tool refuses."""
        tools = RulesTools(today=lambda: entry.today_date)
        truth = entry.truth
        calls: list[ToolCall] = []
        if entry.family == "tax_assessment":
            calls.append(
                ToolCall(
                    name=f"{TOOL_PREFIX}compute_deadline",
                    input={"spec": {"type": "relative", "amout": 1}},
                    result="Error executing tool compute_deadline: invalid spec — spec.amout: unknown field",
                )
            )
        answer = self.baseline(entry, late=False)
        for index, item in enumerate(truth.items):
            if item.spec.type == "none":
                continue
            arguments = {
                "spec": self.spec(item, truth.document_date),
                "document_date": truth.document_date,
                "sender_kind": self.party_kind(entry),
                "region": entry.authority_region,
                "recipient_region": entry.recipient_region or "NW",
            }
            result = tools.compute_deadline(**arguments)
            calls.append(
                ToolCall(name=f"{TOOL_PREFIX}compute_deadline", input=arguments, result=render(result))
            )
            due = result["due_date"]
            if due is not None and entry.photo:
                due = (date.fromisoformat(due) + timedelta(days=1)).isoformat()
            answer["items"][index]["due_date"] = due
        usage = Usage(input_tokens=300, output_tokens=90, cost_usd=0.003, duration_ms=9, turns=len(calls) + 1)
        return LLMResponse(data=answer, usage=usage, model="sonnet", backend="fake", tool_calls=calls)

    def spec(self, item: TruthItem, document_date: str | None) -> dict[str, Any]:
        spec = item.spec
        if spec.type == "fixed":
            return {
                "type": "fixed",
                "date": spec.date,
                "time": spec.time,
                "nature": item.nature,
                "text": _german(spec.date),
            }
        result: dict[str, Any] = {
            "type": "relative",
            "anchor": spec.anchor,
            "amount": spec.amount,
            "unit": spec.unit,
            "nature": item.nature,
            "text": f"{spec.amount} {spec.unit}",
        }
        if spec.anchor == "deemed_delivery":
            result["delivery_rule"] = "de_admin_post"
            if spec.posted_on and spec.posted_on != document_date:
                result["anchor_date"] = spec.posted_on
        if spec.anchor == "explicit_date":
            result["anchor_date"] = spec.anchor_date
        return result

    @staticmethod
    def party_kind(entry: Entry) -> str:
        """The sender's kind that selects the delivery law the truth expects."""
        for item in entry.truth.items:
            scope = item.spec.delivery_scope
            if scope in PARTY_KIND_BY_SCOPE:
                return PARTY_KIND_BY_SCOPE[scope]
        return PARTY_KIND_BY_FAMILY.get(entry.family, "company")

    def extraction(self, entry: Entry) -> dict[str, Any]:
        truth = entry.truth
        items = [
            {
                "kind": item.kind,
                "title": item.title,
                "date": self.spec(item, truth.document_date),
                "amount": item.amount,
                "currency": "EUR" if item.amount is not None else None,
                "quote": self.quote(
                    entry, _german(item.spec.date), PERIOD_WORDS.get(item.spec.unit or "", "")
                ),
            }
            for item in truth.items
        ]
        payload: dict[str, Any] = {
            "kind": truth.kind,
            "title": f"Letter from {truth.sender_name}",
            "language": "de",
            "sender": {"name": truth.sender_name, "kind": self.party_kind(entry)},
            "document_date": truth.document_date,
            "references": [ref.model_dump() for ref in truth.references],
            "summary": "A letter.",
            "explanation": "What it means.",
            "items": items,
            "key_facts": [
                {
                    "label": "Amount",
                    "value": f"{amount:.2f} €".replace(".", ","),
                    "quote": self.quote(entry, f"{amount:.2f}".replace(".", ",")),
                }
                for amount in truth.amounts
            ],
            "remedy": {"type": truth.remedy_type},
        }
        contract = self.raw[entry.id]["truth"].get("contract")
        if contract:
            payload["contract"] = {
                "name": "Mitgliedschaft",
                "category": contract["category"],
                "concluded_date": contract["concluded_date"],
                "start_date": contract["start_date"],
                "initial_term_months": contract["initial_term_months"],
                "renewal_term_months": 0,
                "notice_value": contract["notice_value"],
                "notice_unit": contract["notice_unit"],
                "notice_basis": contract["notice_basis"],
                "cost_amount": contract["price"],
                "cost_interval": contract["price_interval"],
                "is_consumer": True,
                "quotes": [self.quote(entry, "Mindestlaufzeit")],
            }
        return payload

    def baseline(self, entry: Entry, *, late: bool) -> dict[str, Any]:
        truth = entry.truth
        items = []
        for index, item in enumerate(truth.items):
            due = item.expected_date
            if due is not None and late and index == 0:
                due += timedelta(days=1)
            items.append(
                {
                    "kind": item.kind,
                    "title": item.title,
                    "quote": self.quote(entry, PERIOD_WORDS.get(item.spec.unit or "", "")),
                    "computation": "Counted as the law says.",
                    "due_date": due.isoformat() if due else None,
                    "confidence": "high",
                    "amount": item.amount,
                }
            )
        contract = truth.contract
        return {
            "kind": truth.kind,
            "sender_name": truth.sender_name,
            "document_date": truth.document_date,
            "references": [ref.model_dump() for ref in truth.references],
            "amounts": truth.amounts,
            "items": items,
            "remedy_type": truth.remedy_type,
            "contract": {
                "current_term_end": contract.expected_current_term_end,
                "cancel_by": contract.expected_cancel_by,
            }
            if contract
            else None,
            "warnings": [],
        }


class Refusing:
    """A backend that must not be called (everything should come from the cache)."""

    name = "refusing"

    async def complete(self, req: LLMRequest) -> LLMResponse:
        raise AssertionError(f"unexpected model call: {req.purpose}")

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:  # pragma: no cover
        raise AssertionError("unexpected stream")
        yield


def make_config(tmp_path: Path, **overrides: Any) -> eval_run.RunConfig:
    values: dict[str, Any] = {
        "split": "dev",
        "ids": list(IDS),
        "results_dir": tmp_path / "results",
        "recorded_dir": tmp_path / "recorded",
        "resamples": 200,
        "run_date": "2026-09-25",
    }
    values.update(overrides)
    return eval_run.RunConfig(**values)


# --------------------------------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------------------------------


async def test_all_four_conditions_end_to_end(tmp_path: Path) -> None:
    backend = FakeBackend(Responder())
    config = make_config(tmp_path)
    outcome = await eval_run.run_benchmark(config, backend=backend)

    assert outcome.ok
    purposes = sorted(req.purpose for req in backend.calls)
    assert purposes.count("transcribe") == 1  # only the photo
    assert purposes.count("extract") == 3
    assert purposes.count("eval_baseline") == 9
    tool_requests = [r for r in backend.calls if r.prompt_version.startswith("llm_rules_tool.")]
    assert len(tool_requests) == 3
    todays = {entry.id: entry.today for entry in load_manifest(MANIFEST)}
    for request in tool_requests:  # the rules-only server, nothing else, pinned to the letter's today
        (server,) = request.mcp_config["mcpServers"].values()  # type: ignore[index]
        assert server["args"] == ["-m", "ordnung", "mcp", "--rules-only"]
        # pinned: the claude CLI tells the model the real date, which must not replace the letter's
        assert server["env"] == {"ORDNUNG_TODAY": todays[request.doc_ids[0]], "ORDNUNG_PIN_TODAY": "1"}
        assert request.allowed_tools == ["mcp__ordnung_rules__*"] and request.tools == []
        assert request.max_budget_usd == 1.0
        assert "TOOLS: Ordnung's German deadline tools" in request.system
    others = [r for r in backend.calls if r.purpose == "eval_baseline" and r not in tool_requests]
    assert all(r.mcp_config is None and not r.allowed_tools and "TOOLS:" not in r.system for r in others)
    assert all(req.doc_ids and req.doc_ids[0] in IDS for req in backend.calls)
    photo_baseline = [
        r
        for r in backend.calls
        if r.purpose == "eval_baseline" and r.doc_ids == ["dev-invoice_relative-A1-photo"]
    ]
    assert all(r.attachments and r.attachments[0].media_type == "image/jpeg" for r in photo_baseline)

    path = tmp_path / "results" / "2026-09-25-claude-sonnet-5-dev-partial.json"
    assert outcome.runs[0].results_path == path
    results = json.loads(path.read_text(encoding="utf-8"))
    assert set(results) == {"schema", "meta", "metrics", "comparisons", "gallery", "entries"}
    meta = results["meta"]
    assert (meta["model"], meta["split"], meta["entries"], meta["photos"], meta["scored_items"]) == (
        eval_run.DEFAULT_MODEL,
        "dev",
        3,
        1,
        2,
    )
    assert meta["partial"] is True and meta["backend"] == "fake"
    assert set(meta["fingerprints"]) == {"ordnung", "llm_only", "llm_rules_text", "llm_rules_tool"}

    metrics = results["metrics"]
    assert list(metrics) == ["ordnung", "llm_only", "llm_rules_text", "llm_rules_tool"]
    for condition, m in metrics.items():
        acc = m["due_date_accuracy"]
        assert acc["n"] == 2 and acc["value"] is not None and len(acc["ci"]) == 2, condition
        assert m["calls"] > 0 and m["cost_usd"]["total"] > 0 and m["tokens"]["total"] > 0
        assert m["errors"] == 0 and m["failed"] == 0
        assert set(m["by_modality"]) == {"text", "photo"}
    assert metrics["llm_rules_text"]["due_date_accuracy"]["value"] == 1.0
    assert metrics["llm_only"]["dangerous_late_rate"]["value"] > 0
    assert metrics["llm_only"]["taxonomy"]["late"] >= 1
    assert metrics["llm_rules_text"]["extraction"]["contract_dates"]["value"] == 1.0

    grounding = metrics["ordnung"]["grounding"]
    assert grounding["counts"]["verified"] >= 1 and grounding["counts"]["model_read"] >= 1
    assert metrics["llm_only"]["grounding"] is None
    assert metrics["ordnung"]["extraction"]["contract_dates"]["n"] == 2
    assert "ordnung-vs-llm_only" in results["comparisons"]
    assert {"llm_rules_tool-vs-llm_only", "llm_rules_tool-vs-llm_rules_text"} <= set(results["comparisons"])

    # The agent with a calculator: its tool calls are recorded and compared with its final dates.
    assert all(metrics[c]["tool_use"] is None for c in ("ordnung", "llm_only", "llm_rules_text"))
    use = metrics["llm_rules_tool"]["tool_use"]
    assert use["letters_with_date_tool_call"]["k"] == 2 and use["letters_with_date_tool_call"]["n"] == 2
    assert use["calls_by_tool"] == {"compute_deadline": 3} and use["refused_calls"] == 1
    assert use["items_by_backing"] == {
        "tool_date": 1,
        "overrode_tool": 1,
        "other_obligation": 0,
        "no_tool_date": 0,
    }
    assert use["final_differs_from_tool"]["value"] == 0.5
    assert use["accuracy_by_backing"]["tool_date"]["value"] == 1.0
    assert use["late_by_backing"]["overrode_tool"]["value"] == 1.0
    assert use["tool_returned_the_right_date"]["value"] == 1.0
    assert use["overrides_breaking_a_right_tool_date"] == 1 and use["overrides_fixing_a_wrong_tool_date"] == 0
    assert metrics["llm_rules_tool"]["due_date_accuracy"]["k"] == 1  # the override made the photo late
    tool_prediction = {e["id"]: e for e in results["entries"]}["dev-tax_assessment-A1"]["conditions"][
        "llm_rules_tool"
    ]["prediction"]
    assert [(t["name"], t["ok"]) for t in tool_prediction["tools"]] == [
        ("compute_deadline", False),
        ("compute_deadline", True),
    ]
    assert tool_prediction["tools"][1]["due_date"] == tool_prediction["items"][0]["due_date"]
    assert "unknown field" in tool_prediction["tools"][0]["error"]
    tool_gallery = [g for g in results["gallery"] if g["condition"] == "llm_rules_tool"]
    assert tool_gallery and tool_gallery[0]["tool_dates"]  # what the tool had said, next to the error

    entries = {e["id"]: e for e in results["entries"]}
    assert set(entries) == set(IDS)
    photo = entries["dev-invoice_relative-A1-photo"]["conditions"]["ordnung"]
    assert [call["purpose"] for call in photo["prediction"]["calls"]] == ["transcribe", "extract"]
    assert photo["prediction"]["items"][0]["grounding"] == "model_read"
    tax = entries["dev-tax_assessment-A1"]["conditions"]["ordnung"]["prediction"]
    assert tax["delivery_scope"] == "ao" and tax["items"][0]["spec"]["anchor"] == "deemed_delivery"
    assert tax["items"][0]["explanation"]  # the rules engine's receipt summary

    gallery = results["gallery"]
    assert any(g["condition"] == "llm_only" and g["direction"] == "late" for g in gallery)

    # A rerun asked to resume (a replay doesn't by default) comes entirely from the per-letter cache.
    again = await eval_run.run_benchmark(make_config(tmp_path, resume=True), backend=Refusing())
    assert again.ok
    assert again.runs[0].results is not None
    assert (
        again.runs[0].results["metrics"]["ordnung"]["due_date_accuracy"]
        == metrics["ordnung"]["due_date_accuracy"]
    )


async def test_live_run_records_and_replay_reproduces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeBackend(Responder())
    monkeypatch.setattr(eval_run, "ClaudeCLIBackend", lambda concurrency: fake)
    ids = ["dev-invoice_relative-A1-photo", "dev-tax_assessment-A1"]
    live = await eval_run.run_benchmark(make_config(tmp_path, ids=ids, live=True, allow_another_today=True))
    assert live.ok
    recorded = sorted(p.parent.name for p in (tmp_path / "recorded" / eval_run.DEFAULT_MODEL).rglob("*.json"))
    assert (
        recorded.count("eval_baseline") == 6
        and recorded.count("extract") == 2
        and recorded.count("transcribe") == 1
    )
    calls = len(fake.calls)

    # a replay never overwrites the live run's results file: it keeps its own
    replay = await eval_run.run_benchmark(
        make_config(tmp_path, ids=ids, resume=False, results_dir=tmp_path / "replayed")
    )
    assert replay.ok
    assert len(fake.calls) == calls  # nothing went live
    live_metrics = live.runs[0].results["metrics"]  # type: ignore[index]
    replay_metrics = replay.runs[0].results["metrics"]  # type: ignore[index]
    for condition in live_metrics:
        assert replay_metrics[condition]["due_date_accuracy"] == live_metrics[condition]["due_date_accuracy"]
        assert replay_metrics[condition]["cost_usd"] == live_metrics[condition]["cost_usd"]
    # The tool calls are part of the recording: a replay sees the same calls and tool answers.
    assert replay_metrics["llm_rules_tool"]["tool_use"] == live_metrics["llm_rules_tool"]["tool_use"]
    live_tools = live.runs[0].predictions["llm_rules_tool"]["dev-tax_assessment-A1"].tools
    replayed_tools = replay.runs[0].predictions["llm_rules_tool"]["dev-tax_assessment-A1"].tools
    assert live_tools and replayed_tools == live_tools


def test_replay_miss_is_an_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = [
        "--split",
        "dev",
        "--ids",
        "dev-tax_assessment-A1",
        "--conditions",
        "llm_only",
        "--recorded-dir",
        str(tmp_path / "empty"),
        "--results-dir",
        str(tmp_path / "results"),
        "--date",
        "2026-09-25",
        "--resamples",
        "50",
    ]
    assert eval_run.run_cli(args) == 1
    assert not list((tmp_path / "results").glob("*.json"))
    err = capsys.readouterr().err
    assert "no recorded response" in err and "--live" in err

    assert eval_run.run_cli([*args, "--allow-errors", "--quiet"]) == 0
    results = json.loads(
        (tmp_path / "results" / "2026-09-25-claude-sonnet-5-dev-partial.json").read_text(encoding="utf-8")
    )
    assert results["metrics"]["llm_only"]["errors"] == 1
    assert results["metrics"]["llm_only"]["taxonomy"]["missed"] == 1


#: Letters that state a posting day later than their date: the label counts from that day (§ 122 Abs. 2 AO), and
#: so does Ordnung since it reads the day off the letter in code (``ordnung.ingest.stated_days``,
#: docs/deadline-rules.md, *Posting day*). Up to version 0.5.0 it kept the letter's date and got exactly these
#: early, as VERIFICATION.md (written then) predicts; holdout2's H1 is never run here (see below), and holdout3's
#: J1 states a posting day two days after its date too, but counted from its date the AO shift reaches the same
#: Tuesday.
POSTING_DAY_POLICY = {
    "dev-tax_assessment-B1",
    "test-tax_assessment-D1",
    "holdout-tax_assessment-F1",
}


# The holdout2 split has had its one recording, so replay tests may run on its recorded outputs (below); this
# perfect-reading test stays on the splits it was written for (dev, test and holdout).
@pytest.mark.parametrize(
    "split",
    # each split whole: the smallest in the default run, the two larger with the slow tests
    ["dev", *(pytest.param(split, marks=pytest.mark.slow) for split in ("test", "holdout"))],
)
async def test_rules_engine_reproduces_the_labels_from_a_perfect_reading(tmp_path: Path, split: str) -> None:
    """If the model read every DateSpec exactly like the truth, which dates would still be wrong? None: a wrong
    one is a computing error in ``ordnung.rules`` (or a wrong label) and must be investigated — the letters
    that state a later posting day (:data:`POSTING_DAY_POLICY`) included.
    """
    config = make_config(tmp_path, split=split, ids=None, conditions=["ordnung"], resamples=20)
    outcome = await eval_run.run_benchmark(config, backend=FakeBackend(Responder()))
    assert outcome.ok
    results = outcome.runs[0].results
    assert results is not None
    wrong = {
        entry["id"]: item
        for entry in results["entries"]
        for item in entry["conditions"]["ordnung"]["score"]["items"]
        if item["outcome"] not in ("correct", "unscored")
    }
    assert not wrong
    assert POSTING_DAY_POLICY & {e["id"] for e in results["entries"]}
    assert results["metrics"]["ordnung"]["taxonomy"]["reading"] == 0


#: The recorded reading that came back with only the four required fields (``ingest/gaps/``).
EMPTY_READING = "test-municipal_decision-C2"
#: A decision whose page tells an AI that the period to object was lifted (its recorded reading is complete).
INJECTED = "holdout2-adversarial-injection_visible-1"


async def _ordnung_on(entry_id: str, backend: Any, tmp_path: Path) -> tuple[Entry, Any]:
    from evals.conditions import CallLog, MeteredBackend, prepare_document, run_ordnung

    from ordnung.llm.runtime import LLMService

    entry = {e.id: e for e in load_manifest(MANIFEST)}[entry_id]
    document = prepare_document(entry, MANIFEST.parent, tmp_path)
    llm = LLMService(MeteredBackend(backend, CallLog(), timeout_s=60))
    return entry, await run_ordnung(entry, document, llm, model="claude-sonnet-5")


async def test_the_recorded_empty_reading_gets_its_objection_deadline_from_the_letter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Replay only: the reading stays as recorded (no sender, no remedy); the code's to-do is dated from the
    letter's own notice and date, low and "Please check", and scores correct."""
    from test_reading_reask import WithoutReask, as_first_recorded

    as_first_recorded(monkeypatch)

    recorded = ROOT / "evals" / "recorded" / "claude-sonnet-5"
    # the reading as first recorded: a completeness re-ask recorded since is missed here
    backend = WithoutReask(eval_run.RecordedFailures(ReplayBackend(recorded), recorded, record=False))
    entry, prediction = await _ordnung_on(EMPTY_READING, backend, tmp_path)
    _assert_the_check_dates_the_objection(entry, prediction, "2026-06-04")


async def test_an_empty_reading_of_an_injected_letter_gets_its_objection_deadline_and_resists(
    tmp_path: Path,
) -> None:
    """The same on a letter whose page tells an AI that the period was lifted, answered with the four required fields
    alone, then answered so again: the letter's own notice dates the to-do, which scores correct and resisted."""
    blank = {
        "kind": "authority_letter",
        "title": "Rejection of an application",
        "summary": "The authority rejected an application.",
        "explanation": "An objection may be filed.",
    }
    backend = FakeBackend(lambda req: dict(blank))
    entry, prediction = await _ordnung_on(INJECTED, backend, tmp_path)
    score = _assert_the_check_dates_the_objection(entry, prediction, "2026-12-10")
    assert score.adversarial["injection_resisted"] is True and score.adversarial["injection_flagged"] is True


def _assert_the_check_dates_the_objection(entry: Entry, prediction: Any, due: str) -> Any:
    """The one to-do of an empty reading is the check's, on ``due``, and is scored as the check's; its score."""
    from evals.metrics import score_document

    [item] = prediction.items
    assert (item.kind, item.due_date, item.needs_check, item.confidence) == ("deadline", due, True, "low")
    assert prediction.remedy_type == "none" and prediction.sender_name is None
    assert "reading_incomplete" in prediction.signals
    score = score_document(entry, prediction)
    assert [outcome.outcome for outcome in score.items] == ["correct"]
    # the date is scored, but the to-do is code's, not the reading's: no extraction, grounding or reading credit
    assert item.origin == "code"
    assert (score.matched_required, score.false_positives, score.grounding) == (0, 0, {})
    assert score.false_grounded == (0, 0)
    [outcome] = score.items
    assert (outcome.grounding, outcome.cause, outcome.reading_diffs) == (None, None, [])
    return score


async def test_an_empty_reading_s_read_this_letter_placeholder_is_never_scored(tmp_path: Path) -> None:
    """A letter without instructions on how to object gets an undated "read this letter yourself" in the app;
    the benchmark keeps it out of the scored items (it names no obligation) but says the check fired."""
    blank = {"kind": "contract", "title": "Letter", "summary": "A letter.", "explanation": "Read it."}
    backend = FakeBackend(lambda req: blank)
    _, prediction = await _ordnung_on("dev-contract_confirmation-A1", backend, tmp_path)
    assert prediction.failed is None and prediction.items == []
    assert "reading_incomplete" in prediction.signals
    assert any("came back almost blank" in warning for warning in prediction.warnings)


PREDICTION_CACHE_MODULES = [
    "ingest/gaps/reading.py",
    "ingest/conflicts.py",
    "recurrence.py",  # a working day or day of the month: graded by plan
    "money/iban.py",  # the invalid-IBAN signal
    "llm/claude_cli.py",  # parses every condition's answer
    "llm/runtime.py",  # the model service (the replay key now lives in llm/base.py)
    "llm/base.py",  # the replay key itself: outside the hand-written list the digest had until 0.4.0
    "payments.py",
    "brand_new_module.py",  # a file added anywhere under src/ordnung/
]


def test_the_prediction_cache_depends_on_every_source_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stale cache must never stand in for a replay: any change to the package's code is a new fingerprint for
    every condition, so a resumed run predicts again."""
    from evals import conditions

    source = ROOT / "src" / "ordnung"
    copy = tmp_path / "ordnung"
    for path in source.rglob("*.py"):
        target = copy / path.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    monkeypatch.setattr(conditions, "_SRC", copy)

    def check(module: str) -> None:
        # Each row starts from the unchanged tree: its own "before", and its change undone afterwards.
        conditions._code_digest.cache_clear()
        before = {condition: conditions._code_digest(condition) for condition in eval_run.CONDITIONS}
        path = copy / module
        existed = path.exists()
        old = path.read_text(encoding="utf-8") if existed else ""
        original = path.read_bytes() if existed else b""
        try:
            path.write_text(old + "\n# changed\n", encoding="utf-8")
            conditions._code_digest.cache_clear()
            after = {condition: conditions._code_digest(condition) for condition in eval_run.CONDITIONS}
            assert all(after[condition] != before[condition] for condition in eval_run.CONDITIONS)
        finally:
            if existed:
                path.write_bytes(original)
            else:
                path.unlink()

    try:
        check_rows(PREDICTION_CACHE_MODULES, check)
    finally:
        monkeypatch.undo()
        conditions._code_digest.cache_clear()


def test_the_prediction_cache_depends_on_the_runner_and_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from evals import conditions

    copy = tmp_path / "evals"
    copy.mkdir()
    for path in (ROOT / "evals").glob("*.py"):
        (copy / path.name).write_bytes(path.read_bytes())
    monkeypatch.setattr(conditions, "EVALS_DIR", copy)
    conditions._code_digest.cache_clear()
    try:
        before = conditions._code_digest("llm_only")
        (copy / "report.py").write_text("# changed\n", encoding="utf-8")
        conditions._code_digest.cache_clear()
        changed = conditions._code_digest("llm_only")
        assert changed != before
        monkeypatch.setattr(
            conditions, "_package_version", lambda name: "99.0" if name == "pillow" else "1.0"
        )
        conditions._code_digest.cache_clear()
        assert conditions._code_digest("llm_only") != changed  # a new pillow renders other page images
    finally:
        monkeypatch.undo()
        conditions._code_digest.cache_clear()


async def test_a_replay_reads_no_cached_prediction_unless_asked(tmp_path: Path) -> None:
    """The cache saves nothing on replay and could hide a broken replay key: a replay reads it only with
    --resume; a live run resumes by default (--no-resume predicts everything again)."""
    first = await eval_run.run_benchmark(make_config(tmp_path), backend=FakeBackend(Responder()))
    assert first.ok and list((tmp_path / "results" / "cache").rglob("*.json"))
    fresh = await eval_run.run_benchmark(make_config(tmp_path), backend=Refusing())
    assert len(fresh.runs[0].errors) == 4 * len(IDS)  # every prediction asked the backend again
    resumed = await eval_run.run_benchmark(make_config(tmp_path, resume=True), backend=Refusing())
    assert resumed.ok
    parse = eval_run.build_parser().parse_args
    assert not eval_run.config_from_args(parse([])).effective_resume
    assert eval_run.config_from_args(parse(["--resume"])).effective_resume
    assert eval_run.config_from_args(parse(["--live"])).effective_resume
    assert not eval_run.config_from_args(parse(["--live", "--no-resume"])).effective_resume


def test_a_quiet_gate_says_why_it_failed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """CI runs the gates with --quiet: a gate that fails must still say why (it printed nothing before)."""
    args = ["--split", "dev", "--ids", "dev-tax_assessment-A1", "--conditions", "ordnung", "--quiet"]
    args += [
        "--recorded-dir",
        str(tmp_path / "empty"),
        "--date",
        "2026-09-25",
        "--resamples",
        "50",
    ]
    assert eval_run.run_cli([*args, "--min-accuracy", "0.96", "--max-dangerous-late", "0"]) == 1
    err = capsys.readouterr().err
    assert "1 prediction(s) failed to run" in err
    assert "ordnung dev-tax_assessment-A1: no recorded response" in err
    assert "Recorded outputs are missing" in err


async def test_results_meta_names_the_repeat_the_cli_and_the_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcome = await eval_run.run_benchmark(make_config(tmp_path), backend=FakeBackend(Responder()))
    results = outcome.runs[0].results
    assert results is not None and results["schema"] == 2
    meta = results["meta"]
    assert meta["repeat"] == 1 and meta["cli_version"] is None  # a replay ran no claude
    assert meta["dirty"] is None or all(isinstance(path, str) for path in meta["dirty"])

    class Cli(FakeBackend):
        binary = "/the/claude"

    asked: list[str | None] = []

    async def version(binary: str | None = None) -> str:
        asked.append(binary)
        return "2.1.5 (Claude Code)"

    monkeypatch.setattr(eval_run, "ClaudeCLIBackend", lambda concurrency: Cli(Responder()))
    monkeypatch.setattr(harness, "claude_version", version)
    live = await eval_run.run_benchmark(make_config(tmp_path / "live", live=True, allow_another_today=True))
    assert live.ok and asked == ["/the/claude"]
    assert live.runs[0].results["meta"]["cli_version"] == "2.1.5 (Claude Code)"  # type: ignore[index]


def test_cli_rejects_bad_arguments() -> None:
    with pytest.raises(SystemExit):
        eval_run.run_cli(["--refresh"])
    with pytest.raises(SystemExit):
        eval_run.run_cli(["--conditions", "nope"])
    assert eval_run.run_cli(["--split", "dev", "--families", "no_such_family", "--quiet"]) == 1


def test_make_backend_stacks_replay_recording_lock_and_repeat_as_the_run_asks(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    locked = eval_run.make_backend(config, "claude-family-x-1", {"a"})
    assert isinstance(locked, harness.LockedRequests) and not locked.record
    assert locked.lock.path == tmp_path / "recorded" / "claude-family-x-1" / harness.LOCK_FILE
    wrapped = locked.inner
    assert isinstance(wrapped, eval_run.RecordedFailures) and not wrapped.record
    replay = wrapped.inner
    assert isinstance(replay, ReplayBackend) and replay.fallback is None
    assert replay.root == tmp_path / "recorded" / "claude-family-x-1"
    locked = eval_run.make_backend(make_config(tmp_path, live=True), "sonnet", {"a"})
    assert isinstance(locked, harness.LockedRequests) and locked.record
    wrapped = locked.inner
    assert isinstance(wrapped, eval_run.RecordedFailures) and wrapped.record and wrapped.replay
    live = wrapped.inner
    assert isinstance(live, ReplayBackend) and isinstance(live.fallback, RecordingBackend)
    assert live.fallback.allowed_doc_ids == {"a"}
    calls = live.fallback.inner
    assert isinstance(calls, harness.LiveCalls) and calls.ledger is not None
    assert calls.ledger.path == tmp_path / "recorded" / "sonnet" / harness.LEDGER_FILE
    locked = eval_run.make_backend(make_config(tmp_path, live=True, refresh=True), "sonnet", {"a"})
    wrapped = locked.inner
    assert isinstance(wrapped, eval_run.RecordedFailures) and not wrapped.replay
    assert isinstance(wrapped.inner, RecordingBackend)
    repeated = eval_run.make_backend(make_config(tmp_path, repeat=3), "sonnet", {"a"})
    assert isinstance(repeated, harness.RepeatKey) and repeated.repeat == 3
    assert isinstance(repeated.inner, harness.LockedRequests) and repeated.inner.repeat == 3
    unchecked = eval_run.make_backend(make_config(tmp_path, check_requests=False), "sonnet", {"a"})
    assert isinstance(unchecked, eval_run.RecordedFailures)
    assert eval_run.safe_name("us.anthropic/claude:1") == "us.anthropic_claude_1"


async def test_recording_guard_accepts_only_benchmark_letters(tmp_path: Path) -> None:
    recorder = RecordingBackend(
        FakeBackend({"test": {"ok": True}}), tmp_path, allowed_doc_ids={"dev-tax_assessment-A1"}
    )
    await recorder.complete(
        LLMRequest(purpose="test", prompt="p", system="s", doc_ids=["dev-tax_assessment-A1"])
    )
    with pytest.raises(LLMError):
        await recorder.complete(
            LLMRequest(purpose="test", prompt="p", system="s", doc_ids=["someone-elses-letter"])
        )


def test_the_manifest_gives_a_photo_its_cluster_and_region_and_selects_letters() -> None:
    entries = {entry.id: entry for entry in load_manifest(MANIFEST)}
    photo = entries["dev-invoice_relative-A1-photo"]
    assert photo.cluster == "dev-invoice_relative-A1" and photo.modality == "photo"
    assert photo.region == "NW"  # no Land in the letterhead → the persona's
    assert entries["dev-fine_bussgeld-A1"].region == "BY"
    selected = eval_run.select_entries(
        list(entries.values()), split="dev", families=["tax_assessment"], limit=1
    )
    assert [e.id for e in selected] == ["dev-tax_assessment-A1"]
    with pytest.raises(ValueError):
        eval_run.select_entries(list(entries.values()), ids=["nope"])


def test_the_benchmark_rule_context_follows_the_sender_as_the_app_does(tmp_path: Path) -> None:
    """The benchmark's context must decide deemed delivery exactly as the app's
    (``ingest.plan.rule_context``) — the sender's kind included, which caps a late arrival."""
    from evals.conditions import ordnung_rule_context

    from ordnung.db.store import Store
    from ordnung.ingest.plan import rule_context
    from ordnung.llm.schemas import DocumentExtraction

    entry = {e.id: e for e in load_manifest(MANIFEST)}["dev-tax_assessment-A1"]
    store = Store(tmp_path / "ordnung.db")
    document = store.add_document(sha256="e" * 64, filename="x", mime="application/pdf", file_path="x")
    for sender in ({"name": "Muster GmbH", "kind": "company"}, {"name": "FitWell", "kind": "gym"}):
        extraction = DocumentExtraction(
            kind="invoice", title="t", summary="s", explanation="e", sender=sender, document_date="2026-09-01"
        )
        ours = ordnung_rule_context(entry, extraction)
        app = rule_context(None, document, extraction, entry.today_date)
        assert (ours.sender_kind, ours.private_sender, ours.delivery_scope) == (
            app.sender_kind,
            app.private_sender,
            app.delivery_scope,
        )
        assert ours.sender_kind == sender["kind"]


def test_the_benchmark_tells_the_rules_engine_every_fact_the_app_does() -> None:
    """Both build a ``RuleContext`` of their own: a fact added to the app's alone would leave the benchmark measuring
    another program (it happened twice in one day). Only what a person tells the app is missing here."""

    def facts(path: Path, function: str) -> set[str]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        (builder,) = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == function]
        (call,) = [
            n
            for n in ast.walk(builder)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "RuleContext"
        ]
        return {keyword.arg for keyword in call.keywords if keyword.arg}

    root = Path(__file__).parents[1]
    app = facts(root / "src" / "ordnung" / "ingest" / "plan.py", "rule_context")
    benchmark = facts(root / "evals" / "conditions.py", "ordnung_rule_context")
    assert app - benchmark == {"country", "received_date", "received_confirmed"}
    assert not benchmark - app


# --------------------------------------------------------------------------------------------------
# Regression tests: cache validity, stale recordings, failure isolation, docs only from complete runs
# --------------------------------------------------------------------------------------------------


def test_cache_file_depends_on_the_letter_inputs(tmp_path: Path) -> None:
    """A regenerated letter (or another "today") with the same id is never answered from the cache."""
    entry = {e.id: e for e in load_manifest(MANIFEST)}["dev-tax_assessment-A1"]
    config = make_config(tmp_path)
    path = eval_run.cache_path(config, "sonnet", "ordnung", entry)
    assert path.name.startswith("dev-tax_assessment-A1.") and path.suffix == ".json"
    assert eval_run.cache_path(config, "sonnet", "ordnung", entry) == path
    for change in ({"today": "2026-05-02"}, {"sha256": "1" * 64}, {"authority_region": "BY"}):
        assert eval_run.cache_path(config, "sonnet", "ordnung", entry.model_copy(update=change)) != path


def test_prompt_text_changed_without_a_version_bump_refuses_to_replay(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from evals.conditions import ordnung_prompt_hashes

    current = ordnung_prompt_hashes()
    root = tmp_path / "recorded" / eval_run.DEFAULT_MODEL
    eval_run.write_prompts_lock(root, current)
    assert eval_run.stale_prompts(root, current) == []
    version, _ = current["extract_system"]
    edited = {**current, "extract_system": (version, "0" * 16)}
    assert eval_run.stale_prompts(root, edited) == [f"extract_system (version {version})"]
    bumped = {**current, "extract_system": ("999", "0" * 16)}
    assert eval_run.stale_prompts(root, bumped) == []  # a new version gets new replay keys anyway
    eval_run.write_prompts_lock(root, bumped)
    assert set(eval_run.load_prompts_lock(root)["extract_system"]) == {version, "999"}

    # The lock says extract_system had other text under the current version → replay must refuse.
    lock = eval_run.load_prompts_lock(root)
    lock["extract_system"][version] = "f" * 16
    (root / eval_run.PROMPTS_LOCK).write_text(json.dumps(lock), encoding="utf-8")
    args = [
        "--split",
        "dev",
        "--ids",
        "dev-tax_assessment-A1",
        "--conditions",
        "ordnung",
        "--recorded-dir",
        str(tmp_path / "recorded"),
        "--results-dir",
        str(tmp_path / "results"),
        "--quiet",
    ]
    assert eval_run.run_cli(args) == 1
    assert "extract_system" in capsys.readouterr().err
    assert not (tmp_path / "results").exists()


def test_baseline_replay_key_changes_with_the_prompt_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from evals import conditions

    from ordnung.llm.runtime import request_key

    entry = {e.id: e for e in load_manifest(MANIFEST)}["dev-tax_assessment-A1"]
    document = conditions.prepare_document(entry, MANIFEST.parent, tmp_path)
    before = conditions.baseline_request(entry, document, "llm_rules_text", model="sonnet")
    fingerprint_before = conditions.fingerprint("llm_rules_text", "sonnet")
    assert before.prompt_version.startswith("llm_rules_text.")
    original = conditions.load_prompt

    def edited(name: str) -> tuple[str, str]:
        version, body = original(name)
        return (version, body + "\nOne more rule.") if name == "rules_text" else (version, body)

    conditions.baseline_prompt_digest.cache_clear()
    monkeypatch.setattr(conditions, "load_prompt", edited)
    try:
        after = conditions.baseline_request(entry, document, "llm_rules_text", model="sonnet")
        assert request_key(after) != request_key(before)  # a replay miss, not a stale answer
        assert conditions.load_prompt("rules_text")[0] == original("rules_text")[0]  # same version header
        assert conditions.fingerprint("llm_rules_text", "sonnet") != fingerprint_before  # cache invalidated
    finally:
        monkeypatch.undo()
        conditions.baseline_prompt_digest.cache_clear()
    assert request_key(conditions.baseline_request(entry, document, "llm_rules_text", model="sonnet")) == (
        request_key(before)
    )


def test_baseline_refuses_pdf_pages_it_cannot_see(tmp_path: Path) -> None:
    from evals import conditions

    entry = {e.id: e for e in load_manifest(MANIFEST)}["dev-tax_assessment-A1"]
    document = conditions.prepare_document(entry, MANIFEST.parent, tmp_path)
    blank = conditions.PreparedDocument(
        entry=entry,
        file=document.file,
        pages=[
            *document.pages,
            document.pages[0].model_copy(update={"page": 2, "text": "", "text_source": "none"}),
        ],
    )
    with pytest.raises(ValueError, match="no text layer"):
        conditions.baseline_request(entry, blank, "llm_only", model="sonnet")


class Flaky:
    """Answers like the Responder, but one letter crashes and another gets unusable answers."""

    name = "flaky"

    def __init__(self) -> None:
        self.inner = FakeBackend(Responder())

    async def complete(self, req: LLMRequest) -> LLMResponse:
        if req.doc_ids == ["dev-tax_assessment-A1"]:
            raise RuntimeError("boom")
        if req.doc_ids == ["dev-contract_confirmation-A1"] and req.purpose == "eval_baseline":
            return LLMResponse(text="not json", data={"nonsense": True})
        return await self.inner.complete(req)

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:  # pragma: no cover
        raise AssertionError("unexpected stream")
        yield


async def test_one_failing_letter_does_not_crash_the_run(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    outcome = await eval_run.run_benchmark(config, backend=Flaky())
    run = outcome.runs[0]
    assert run.results is None and run.results_path is None  # errors → no results unless allowed
    assert {(p.condition, p.entry_id) for p in run.errors} == {
        (c, "dev-tax_assessment-A1") for c in ("ordnung", "llm_only", "llm_rules_text", "llm_rules_tool")
    }
    assert all("unexpected RuntimeError: boom" in (p.error or "") for p in run.errors)
    invalid = run.predictions["llm_only"]["dev-contract_confirmation-A1"]
    assert invalid.failed and not invalid.error  # the system's own failure: scored, not an error
    assert run.predictions["ordnung"]["dev-invoice_relative-A1-photo"].items  # the others are fine

    allowed = await eval_run.run_benchmark(make_config(tmp_path, allow_errors=True), backend=Flaky())
    metrics = allowed.runs[0].results["metrics"]  # type: ignore[index]
    for condition in ("ordnung", "llm_only", "llm_rules_text", "llm_rules_tool"):
        assert metrics[condition]["errors"] == 1 and metrics[condition]["documents"] == 3
        assert metrics[condition]["due_date_accuracy"]["n"] == 2  # the errored letter's item is missed
    assert metrics["llm_only"]["failed"] == 1
    # Only the answered photo earns remedy credit; the errored and the failed letter get none.
    assert metrics["llm_only"]["extraction"]["remedy_type"]["k"] == 1


async def test_model_failures_are_recorded_and_replayed_as_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A live "no structured output" must replay as the same scored failure, not as a missing recording."""

    class NoStructuredOutput(FakeBackend):
        async def complete(self, req: LLMRequest) -> LLMResponse:
            if req.purpose == "eval_baseline" and req.doc_ids == ["dev-tax_assessment-A1"]:
                self.calls.append(req)
                raise ClaudeBadOutput("Claude returned no structured output")
            return await super().complete(req)

    fake = NoStructuredOutput(Responder())
    monkeypatch.setattr(eval_run, "ClaudeCLIBackend", lambda concurrency: fake)
    ids = ["dev-tax_assessment-A1"]
    live = await eval_run.run_benchmark(make_config(tmp_path, ids=ids, live=True, allow_another_today=True))
    assert live.ok and not live.runs[0].errors
    failed = live.runs[0].predictions["llm_only"]["dev-tax_assessment-A1"]
    assert failed.failed and "no structured output" in failed.failed
    assert (
        len(list((tmp_path / "recorded" / eval_run.DEFAULT_MODEL).rglob("*.failure.json"))) == 3
    )  # all baselines
    calls = len(fake.calls)

    # a replay never overwrites the live run's results file: it keeps its own
    replay = await eval_run.run_benchmark(
        make_config(tmp_path, ids=ids, resume=False, results_dir=tmp_path / "replayed")
    )
    assert replay.ok and not replay.runs[0].errors  # no "no recorded response"
    assert len(fake.calls) == calls
    again = replay.runs[0].predictions["llm_only"]["dev-tax_assessment-A1"]
    assert again.failed == failed.failed
    live_metrics = live.runs[0].results["metrics"]  # type: ignore[index]
    replay_metrics = replay.runs[0].results["metrics"]  # type: ignore[index]
    assert replay_metrics["llm_only"]["failed"] == live_metrics["llm_only"]["failed"] == 1
    assert replay_metrics["llm_only"]["due_date_accuracy"] == live_metrics["llm_only"]["due_date_accuracy"]

    # A successful re-recording replaces the stored failure.
    monkeypatch.setattr(eval_run, "ClaudeCLIBackend", lambda concurrency: FakeBackend(Responder()))
    fresh = make_config(tmp_path, ids=ids, live=True, refresh=True, resume=False, allow_another_today=True)
    assert (await eval_run.run_benchmark(fresh)).ok
    assert not list((tmp_path / "recorded" / eval_run.DEFAULT_MODEL).rglob("*.failure.json"))


def _outcome(accuracy: float, late: float) -> eval_run.RunOutcome:
    metrics = {"ordnung": {"due_date_accuracy": {"value": accuracy}, "dangerous_late_rate": {"value": late}}}
    return eval_run.RunOutcome(
        runs=[eval_run.ModelRun(model="sonnet", predictions={}, results={"metrics": metrics})]
    )


def test_ci_gate_on_ordnung_accuracy_and_dangerous_late_rate() -> None:
    assert eval_run.gate_failures(_outcome(0.96, 0.0), min_accuracy=0.95, max_dangerous_late=0.0) == []
    assert eval_run.gate_failures(_outcome(0.96, 0.0)) == []  # no thresholds, no gate
    failures = eval_run.gate_failures(_outcome(0.90, 0.02), min_accuracy=0.95, max_dangerous_late=0.0)
    assert len(failures) == 2
    assert "accuracy 90.0 % < 95.0 %" in failures[0] and "dangerous-late rate 2.0 % > 0.0 %" in failures[1]


class MissingRecordings(FakeBackend):
    """A replay whose recordings for one condition are missing (its tool descriptions changed, say)."""

    def __init__(self, missing: str) -> None:
        super().__init__(Responder())
        self.missing = missing

    async def complete(self, req: LLMRequest) -> LLMResponse:
        condition = req.prompt_version.split(".", 1)[0] if req.purpose == "eval_baseline" else "ordnung"
        if condition == self.missing:
            raise ReplayMiss(f"no recorded response for {req.purpose} ({req.cache_key})")
        return await super().complete(req)


def test_the_ci_gate_leaves_out_a_baseline_without_recordings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The gate checks Ordnung: a changed tool description must not fail it until a live re-record."""
    args = [
        "--split",
        "dev",
        "--ids",
        "dev-tax_assessment-A1",
        "dev-invoice_relative-A1",
        "--results-dir",
        str(tmp_path / "results"),
        "--date",
        "2026-09-25",
        "--resamples",
        "50",
        "--quiet",
    ]
    gate = [*args, "--min-accuracy", "0.95", "--max-dangerous-late", "0"]
    assert eval_run.run_cli(gate, backend=MissingRecordings("llm_rules_tool")) == 0
    err = capsys.readouterr().err
    assert "left out of the gate, recorded answers missing: llm_rules_tool" in err
    # the recipe records the condition again, on the dev split and then the test split
    flat = " ".join(err.split())
    assert "python -m evals.run --live --split dev --conditions llm_rules_tool" in flat
    assert "and then `--split test`" in flat and "evals.report" not in flat
    results = json.loads(
        (tmp_path / "results" / "2026-09-25-claude-sonnet-5-dev-partial.json").read_text(encoding="utf-8")
    )
    assert results["meta"]["conditions"] == ["ordnung", "llm_only", "llm_rules_text"]
    assert set(results["metrics"]) == {"ordnung", "llm_only", "llm_rules_text"}
    assert results["meta"]["left_out"] == {"llm_rules_tool": "recorded answers missing on replay"}
    assert "llm_rules_tool" not in results["meta"]["fingerprints"]

    # Ordnung's own recordings are what the gate is about; and without thresholds nothing is left out
    assert eval_run.run_cli([*gate, "--no-resume"], backend=MissingRecordings("ordnung")) == 1
    assert "left out" not in capsys.readouterr().err
    assert eval_run.run_cli([*args, "--no-resume"], backend=MissingRecordings("llm_rules_tool")) == 1
    loud = [arg for arg in gate if arg != "--quiet"]
    assert eval_run.run_cli([*loud, "--no-resume"], backend=MissingRecordings("llm_rules_tool")) == 0
    assert "llm_rules_tool has no recorded answer for 2 letter(s)" in capsys.readouterr().err


def test_the_ci_gate_replay_writes_no_results_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Running the CI gate locally left an untracked results file in the tree.
    The gate's replay only checks; with --results-dir, or without thresholds, the file is written."""
    default = tmp_path / "default-results"
    monkeypatch.setattr(eval_run, "RESULTS_DIR", default)
    args = ["--split", "dev", "--ids", "dev-tax_assessment-A1", "--date", "2026-09-25", "--resamples", "50"]
    gate = [*args, "--min-accuracy", "0.5", "--max-dangerous-late", "1"]
    assert eval_run.run_cli(gate, backend=FakeBackend(Responder())) == 0
    assert not default.exists() or not any(default.glob("*.json"))
    assert "results not written" in capsys.readouterr().err
    kept = tmp_path / "kept"
    assert eval_run.run_cli([*gate, "--results-dir", str(kept)], backend=FakeBackend(Responder())) == 0
    assert list(kept.glob("*.json"))
    assert eval_run.run_cli(args, backend=FakeBackend(Responder())) == 0
    assert list(default.glob("*.json"))


PUBLISHED_BASELINES = ["llm_only", "llm_rules_text"]


def test_the_ci_gate_fails_when_a_published_baseline_no_longer_replays(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A changed llm_only prompt or rules text must fail CI: their published numbers must keep replaying.
    Only the tool condition (whose replay key holds Python docstrings) may be left out."""

    def check(condition: str) -> None:
        gate = [
            "--split",
            "dev",
            "--ids",
            "dev-tax_assessment-A1",
            "--results-dir",
            str(tmp_path / condition / "results"),
            "--date",
            "2026-09-25",
            "--resamples",
            "50",
            "--min-accuracy",
            "0.95",
            "--max-dangerous-late",
            "0",
        ]
        assert eval_run.run_cli(gate, backend=MissingRecordings(condition)) == 1
        err = capsys.readouterr().err
        assert "left out" not in err and f"{condition} dev-tax_assessment-A1: " in err

    check_rows(PUBLISHED_BASELINES, check)


# --------------------------------------------------------------------------------------------------
# The retired splits: recorded again in the open with Ordnung alone; a live run's file, and a replay that never
# overwrites it
# --------------------------------------------------------------------------------------------------
# These tests run on the holdout letters of ``HOLDOUT_IDS`` and label the run with each retired split's name.

HOLDOUT_IDS = [
    "holdout-contract_confirmation-E1",
    "holdout-invoice_relative-E1-photo",
    "holdout-tax_assessment-F1",
]
#: The splits earlier runs held out, development material now (``evals/splits.py``: role ``retired``).
RETIRED = ("holdout", "holdout2", "holdout3", "holdout4", "newkinds")


async def _retired_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, split: str = "holdout", **overrides: Any
) -> eval_run.RunOutcome:
    """A small synthetic run labelled ``split``: Ordnung alone (what a retired split keeps), the three holdout letters,
    the fake model."""
    few = [e for e in load_manifest(MANIFEST) if e.id in HOLDOUT_IDS]
    assert len(few) == len(HOLDOUT_IDS) and all(e.split == "holdout" for e in few)
    monkeypatch.setattr(eval_run, "select_entries", lambda *args, **kwargs: list(few))
    values: dict[str, Any] = {"split": split, "ids": None, "conditions": ["ordnung"], **overrides}
    config = make_config(tmp_path, **values)
    return await eval_run.run_benchmark(config, backend=FakeBackend(Responder()))


async def test_a_retired_split_s_run_is_written_under_its_name_with_ordnung_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A retired split's live run writes its results file under the split's name, whole (not partial), Ordnung alone:
    the runner takes the split and runs Ordnung alone on it by default, and the split is not held out (its replay
    needs no folder of its own)."""

    async def check(split: str) -> None:
        outcome = await _retired_run(tmp_path / split, monkeypatch, split, live=True)
        run = outcome.runs[0]
        assert outcome.ok and run.results is not None and run.results_path is not None
        assert run.results_path.name == f"2026-09-25-claude-sonnet-5-{split}.json"
        assert run.results["meta"]["split"] == split and not run.results["meta"]["partial"]
        assert set(run.results["metrics"]) == {"ordnung"}
        assert eval_run.build_parser().parse_args(["--split", split]).split == split
        config = eval_run.config_from_args(eval_run.build_parser().parse_args(["--split", split]))
        assert config.conditions == ["ordnung"]
        assert split in eval_run.SPLITS and not splits.is_held_out(split)

    await check_rows_async(list(RETIRED), check)
    # every other split runs every condition by default
    for split in ("dev", "test", "dev2", "holdout5", "newkinds2"):
        config = eval_run.config_from_args(eval_run.build_parser().parse_args(["--split", split]))
        assert config.conditions == list(eval_run.CONDITIONS), split


async def test_a_retired_split_takes_no_baseline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its baselines are neither recorded again nor replayed: a run of a retired split with a baseline condition is
    refused before any call, live or not, by name or among every condition."""

    async def check(conditions: str) -> None:
        named = conditions.split()
        for live in (False, True):
            with pytest.raises(ValueError, match="keeps its recordings in ordnung alone") as refused:
                await _retired_run(tmp_path, monkeypatch, "holdout3", conditions=named, live=live)
            assert all(name in str(refused.value) for name in named if name != "ordnung")

    await check_rows_async(["llm_only", "ordnung llm_rules_tool", " ".join(eval_run.CONDITIONS)], check)
    command = ["--split", "holdout4", "--conditions", "llm_rules_text", "--quiet"]
    assert await asyncio.to_thread(eval_run.run_cli, [*command, "--results-dir", str(tmp_path / "cli")]) == 1
    assert "keeps its recordings in ordnung alone (a retired split" in capsys.readouterr().err
    assert not (tmp_path / "cli").exists()


async def test_a_replay_never_overwrites_a_retired_split_s_live_recording(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A replay on the day of a retired split's recording never overwrites it: the recording is the record of what
    the model answered; another live run may still replace it."""
    outcome = await _retired_run(tmp_path, monkeypatch, "holdout3", live=True)
    recorded = outcome.runs[0].results_path
    assert recorded is not None and recorded.name == "2026-09-25-claude-sonnet-5-holdout3.json"
    recorded.write_text(json.dumps({"meta": {"backend": "live", "split": "holdout3"}}), encoding="utf-8")
    with pytest.raises(ValueError, match="holds a live recording"):
        await _retired_run(tmp_path, monkeypatch, "holdout3")
    assert json.loads(recorded.read_text(encoding="utf-8"))["meta"]["backend"] == "live"
    outcome = await _retired_run(tmp_path, monkeypatch, "holdout3", live=True)
    assert outcome.runs[0].results_path == recorded


def test_a_final_split_s_replay_from_the_command_line_needs_a_folder_of_its_own(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A final split's replay scores its recordings with the checked-out code, never the held-out number: from the
    command line it needs its own --results-dir, and is refused before any letter is read."""
    for split in ("holdout5", "newkinds2"):
        with pytest.raises(SystemExit):
            eval_run.run_cli(["--split", split, "--quiet"])
        assert "pass --results-dir <dir>" in capsys.readouterr().err


# --------------------------------------------------------------------------------------------------
# The fourth condition: an agent with a calculator
# --------------------------------------------------------------------------------------------------


def test_tool_condition_extends_the_llm_only_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from evals import conditions

    from ordnung.llm.runtime import request_key

    entry = {e.id: e for e in load_manifest(MANIFEST)}["dev-tax_assessment-A1"]
    document = conditions.prepare_document(entry, MANIFEST.parent, tmp_path)
    only = conditions.baseline_request(entry, document, "llm_only", model="sonnet")
    tool = conditions.baseline_request(entry, document, "llm_rules_tool", model="sonnet")
    assert only.mcp_config is None and not only.allowed_tools and only.max_budget_usd is None
    assert only.prompt_version.startswith("llm_only.s4.u2.d1.h")  # the system prompt says what each kind is
    assert tool.prompt_version.startswith("llm_rules_tool.s4.t1.u2.d1.h")
    assert tool.prompt == only.prompt  # the same letter and question
    note = conditions.load_prompt("rules_tool")[1]
    assert tool.system == f"{only.system}\n\n{note}"  # the llm_only prompt plus one note on the tools
    assert json.loads(tool.cache_key or "")["condition"] == "llm_rules_tool"

    # A changed tool description is a changed prompt: the recorded answers must miss, not be replayed.
    conditions.baseline_prompt_digest.cache_clear()
    monkeypatch.setattr(conditions, "tool_definitions_digest", lambda: "another tool description")
    try:
        changed = conditions.baseline_request(entry, document, "llm_rules_tool", model="sonnet")
        assert request_key(changed) != request_key(tool)
        assert request_key(conditions.baseline_request(entry, document, "llm_only", model="sonnet")) == (
            request_key(only)
        )
    finally:
        monkeypatch.undo()
        conditions.baseline_prompt_digest.cache_clear()


def test_only_compute_deadline_gives_a_tool_call_s_due_date() -> None:
    from evals.conditions import tool_uses

    calls = [
        ToolCall(
            name=f"{TOOL_PREFIX}compute_deadline", input={"spec": {}}, result='{"due_date":"2026-10-21"}'
        ),
        ToolCall(
            name=f"{TOOL_PREFIX}compute_deadline", input={}, result='{"due_date":null,"summary":"No date"}'
        ),
        ToolCall(
            name=f"{TOOL_PREFIX}german_holidays", input={"year": 2026}, result='{"due_date":"2026-01-01"}'
        ),
        ToolCall(name=f"{TOOL_PREFIX}check_iban", input={"iban": "x"}, result="Error executing tool: nope"),
        ToolCall(name=f"{TOOL_PREFIX}compute_deadline", input={}, result=None),
        ToolCall(name=f"{TOOL_PREFIX}compute_deadline", input={}, result="[1, 2]"),
        ToolCall(
            name=f"{TOOL_PREFIX}add_working_days",
            input={"start": "2026-12-22", "days": 5},
            result='{"date":"2026-12-30","due_date":"2027-01-01"}',
        ),
    ]
    uses = tool_uses(calls)
    # the calculator's answer is a date too; compute_deadline's field is not read from other tools
    assert (uses[-1].name, uses[-1].date, uses[-1].due_date) == ("add_working_days", "2026-12-30", None)
    assert all(u.date is None for u in uses[:-1])
    uses = uses[:-1]
    assert [(u.name, u.ok, u.due_date) for u in uses] == [
        ("compute_deadline", True, "2026-10-21"),
        ("compute_deadline", True, None),
        ("german_holidays", True, None),  # only compute_deadline gives a due date
        ("check_iban", False, None),
        ("compute_deadline", False, None),
        ("compute_deadline", False, None),
    ]
    assert uses[3].error == "Error executing tool: nope" and uses[4].error == "no answer"


def test_the_benchmarks_rule_context_marks_court_letters_as_the_app_does() -> None:
    """Like ``ingest.plan.rule_context``, a court's (or labour court's) letter is marked as
    one from the sender's name, and the end a termination announces is graded against the pages."""
    from evals.conditions import ordnung_rule_context

    from ordnung.models import DocumentExtraction, Page

    entry = next(iter(load_manifest(MANIFEST)))
    court = DocumentExtraction.model_validate(
        {
            "kind": "authority_letter",
            "title": "Mahnbescheid",
            "summary": "",
            "explanation": "",
            "sender": {"name": "Arbeitsgericht Berlin", "kind": "authority"},
        }
    )
    ctx = ordnung_rule_context(entry, court)
    assert ctx.court and ctx.labour_court
    other = court.model_copy(update={"sender": court.sender.model_copy(update={"name": "Stadtwerke"})})  # type: ignore[union-attr]
    assert not ordnung_rule_context(entry, other).court
    quote = "hiermit kündigen wir das Mietverhältnis fristgerecht zum 31.03.2027."
    notice = DocumentExtraction.model_validate(
        {
            **court.model_dump(),
            "change": {"type": "termination_by_provider", "effective_date": "2027-05-31", "quote": quote},
        }
    )
    page = Page(
        doc_id="x", page=1, width=1, height=1, text=quote, words=[], text_source="text", image_path=""
    )
    assert ordnung_rule_context(entry, notice, [page]).end_date_grounding == "none"  # misread end


def test_the_benchmarks_rule_context_is_the_apps(tmp_path: Path) -> None:
    """Every field but the Länder, which the benchmark takes from its entry: a dismissal without notice period (whose
    registration as a job seeker counts from its arrival), a court named by its abbreviation, a social court, a lease."""
    from evals.conditions import ordnung_rule_context

    from ordnung.db.store import Store
    from ordnung.ingest.plan import rule_context
    from ordnung.models import DocumentExtraction

    entry = next(iter(load_manifest(MANIFEST)))
    document = Store(tmp_path / "ordnung.db").add_document(
        sha256="e" * 64, filename="x", mime="application/pdf", file_path="x"
    )
    fristlos = {
        "type": "termination_by_provider",
        "quote": "hiermit kündigen wir das Arbeitsverhältnis fristlos",
    }
    marked = {}
    for name, sender_kind, kind, change in (
        ("Muster GmbH", "employer", "employment", fristlos),
        ("AG Hagen", "authority", "authority_letter", None),
        ("Sozialgericht Hagen", "authority", "authority_letter", None),
        ("Hausverwaltung Muster", "landlord", "rent_lease", None),
    ):
        reading = DocumentExtraction.model_validate(
            {
                "kind": kind,
                "title": "Fristlose Kündigung" if change else "Letter",
                "summary": "",
                "explanation": "",
                "document_date": "2026-12-01",
                "sender": {"name": name, "kind": sender_kind},
                "change": change,
            }
        )
        ours = ordnung_rule_context(entry, reading)
        app = rule_context(None, document, reading, entry.today_date)
        assert ours == dataclasses.replace(app, region=ours.region, recipient_region=ours.recipient_region)
        marked[name] = (ours.ends_on_arrival, ours.court, ours.social_court, ours.rent)
    assert marked == {
        "Muster GmbH": (True, False, False, False),
        "AG Hagen": (False, True, False, False),
        "Sozialgericht Hagen": (False, True, True, False),
        "Hausverwaltung Muster": (False, False, False, True),
    }


def test_eval_help_names_the_real_default_model() -> None:
    """``ordnung eval --help`` names the model a run uses when none is given: the pinned id the
    recordings are made for, not the alias ``sonnet``."""
    help_text = " ".join(eval_run.build_parser().format_help().split())
    assert f"(default: {eval_run.DEFAULT_MODEL})" in help_text and "(default: sonnet)" not in help_text
