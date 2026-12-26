"""The benchmark's Ordnung condition scores what the app files and shows, not the reading's raw fields: the kind the
app files a letter as (a high-stakes kind as the document kind it is a case of), the special cancellation window a
price increase opens (the app's Idea), and the sums the app files as amounts — never every amount among the key
facts, which the app shows as the letter's own words. The baselines are scored as before. No model call: the
readings are given (``FakeBackend``), nothing is written to ``evals/results``."""

from __future__ import annotations

import copy
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest
from evals.conditions import (
    HIGH_STAKES_DOCUMENT_KIND,
    PRICE_INCREASE_RIGHT,
    BaselineOutput,
    CallLog,
    MeteredBackend,
    baseline_prediction,
    filed_amounts,
    filed_document_kind,
    prepare_document,
    price_increase_item,
    run_ordnung,
)
from evals.metrics import score_document
from evals.records import Entry, load_manifest

from fixtures_llm import Letter, Router, fake_backend
from ordnung import clock
from ordnung.app_context import AppContext, build_context
from ordnung.ingest.pipeline import add_file
from ordnung.llm.fake import FakeBackend
from ordnung.llm.runtime import LLMService
from ordnung.models import DOCUMENT_KINDS, HIGH_STAKES_KINDS, LETTER_KINDS, DocumentExtraction, LetterKind
from ordnung.rules import RuleContext
from ordnung.rules.routing import letter_kind
from ordnung.secretary.triggers import Ledger, run_triggers

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "evals" / "dataset" / "manifest.json"


def _entry(entry_id: str) -> Entry:
    return {e.id: e for e in load_manifest(MANIFEST)}[entry_id]


def _reading(**fields: Any) -> dict[str, Any]:
    return {"title": "Letter", "summary": "A letter.", "explanation": "Read it.", **fields}


async def _ordnung(entry_id: str, reading: dict[str, Any], tmp_path: Path) -> Any:
    entry = _entry(entry_id)
    document = prepare_document(entry, MANIFEST.parent, tmp_path)
    llm = LLMService(
        MeteredBackend(FakeBackend(lambda request: copy.deepcopy(reading)), CallLog(), timeout_s=60)
    )
    prediction = await run_ordnung(entry, document, llm, model="claude-sonnet-5")
    assert prediction.failed is None and prediction.error is None
    return entry, prediction


# --------------------------------------------------------------------------------------------------
# The kind the app files
# --------------------------------------------------------------------------------------------------


def test_every_high_stakes_kind_is_scored_as_a_document_kind_and_a_document_kind_as_itself() -> None:
    assert set(HIGH_STAKES_DOCUMENT_KIND) == set(HIGH_STAKES_KINDS)
    assert set(HIGH_STAKES_DOCUMENT_KIND.values()) <= set(DOCUMENT_KINDS)
    kinds = cast(tuple[LetterKind, ...], LETTER_KINDS)
    assert [filed_document_kind(kind) for kind in kinds[: len(DOCUMENT_KINDS)]] == list(DOCUMENT_KINDS)
    assert {kind: filed_document_kind(kind) for kind in kinds[len(DOCUMENT_KINDS) :]} == {
        "court_payment_order": "dunning",
        "enforcement_order": "authority_letter",
        "dismissal": "employment",
        "landlord_notice": "rent_lease",
        "rent_increase": "rent_lease",
        "operating_costs": "rent_lease",
    }


NOTICE = (
    "hiermit kündige ich das Mietverhältnis über die Wohnung Ruhrallee 77, 2. Obergeschoss rechts, "
    "ordentlich zum 28.02.2027."
)


async def test_a_landlord_s_notice_read_as_a_contract_change_is_scored_as_the_lease_letter_the_app_files(
    tmp_path: Path,
) -> None:
    """The reading names the kind ``contract_change``; the app files the letter as a landlord's notice (code reads the
    termination of a rent contract) and shows it as one, so the benchmark scores ``rent_lease``, the kind a
    landlord's notice is a case of — the label's kind."""
    reading = _reading(
        kind="contract_change",
        sender={"name": "Gisela Beispielruhr", "kind": "landlord"},
        document_date="2026-11-19",
        contract={"name": "Wohnung Ruhrallee 77", "category": "rent"},
        change={"type": "termination_by_provider", "effective_date": "2027-02-28", "quote": NOTICE},
    )
    assert letter_kind(DocumentExtraction.model_validate(reading)) == "landlord_notice"
    entry, prediction = await _ordnung("newkinds-kuendigung_miete-1", reading, tmp_path)
    assert prediction.kind == "rent_lease"
    assert score_document(entry, prediction).kind_ok


async def test_a_court_order_read_as_other_is_scored_as_the_kind_it_is_a_case_of(tmp_path: Path) -> None:
    """A Mahnbescheid the model calls ``other`` but names as a court's payment order: the app files and shows a court
    payment order, a demand for money already due (``dunning``)."""
    reading = _reading(
        kind="other",
        high_stakes_kind="court_payment_order",
        sender={"name": "Amtsgericht Exempelbrück – Zentrales Mahngericht", "kind": "authority"},
        document_date="2026-11-20",
    )
    entry, prediction = await _ordnung("newkinds-mahnbescheid-1", reading, tmp_path)
    assert prediction.kind == "dunning"
    assert score_document(entry, prediction).kind_ok


async def test_a_letter_the_app_files_under_the_reading_s_kind_keeps_that_kind(tmp_path: Path) -> None:
    """No high-stakes kind: the app files the reading's kind, and a wrong one stays wrong."""
    reading = _reading(kind="contract_change", sender={"name": "Gisela Beispielruhr", "kind": "landlord"})
    entry, prediction = await _ordnung("newkinds-kuendigung_miete-1", reading, tmp_path)
    assert prediction.kind == "contract_change"
    assert not score_document(entry, prediction).kind_ok


# --------------------------------------------------------------------------------------------------
# The amounts the app files
# --------------------------------------------------------------------------------------------------

FINE = _reading(
    kind="fine",
    sender={"name": "Zentrale Bußgeldbehörde Beispielsaarland", "kind": "authority"},
    document_date="2026-11-20",
    items=[
        {
            "kind": "payment",
            "title": "Pay the fine and costs (Gesamtbetrag)",
            "date": {"type": "none", "nature": "payment"},
            "amount": 182.0,
            "currency": "EUR",
            "direction": "out",
            "quote": "Gesamtbetrag 182,00",
        }
    ],
    key_facts=[
        {"label": "Fine (Geldbuße)", "value": "150,00 EUR", "quote": "Geldbuße 150,00"},
        {"label": "Fee (Gebühr)", "value": "28,50 EUR", "quote": "Gebühr (§ 107 Abs. 1 OWiG) 28,50"},
        {
            "label": "Delivery costs (Auslagen)",
            "value": "3,50 EUR",
            "quote": "Auslagen für die Zustellung 3,50",
        },
        {"label": "Points (Punkte)", "value": "1 Punkt", "quote": "mit 1 Punkt vermerkt"},
    ],
)


async def test_the_amounts_scored_are_the_sums_the_app_files_not_the_key_facts(tmp_path: Path) -> None:
    """The app files the total to pay as the to-do's amount; the fine, the fee and the delivery costs it shows among the
    key facts, the letter's words (Ask's letter text, ADR 0008), never as a sum to pay. So the benchmark scores the
    182.00 alone: the line items are no false amounts, and the fine the decision sets, which the reading files only
    as a key fact, is not found."""
    entry, prediction = await _ordnung("holdout4-fine_bussgeld-K1", FINE, tmp_path)
    assert prediction.amounts == [182.0]
    score = score_document(entry, prediction)
    assert (score.amounts, score.amounts_precision) == ((1, 2), (1, 1))


def test_the_filed_amounts_are_the_to_dos_the_contract_s_cost_and_the_price_change_s() -> None:
    extraction = DocumentExtraction.model_validate(
        _reading(
            kind="price_increase",
            contract={"name": "Strom Region Basis", "category": "energy", "cost_amount": 92.0},
            change={
                "type": "price_increase",
                "effective_date": "2027-01-01",
                "old_amount": 86.0,
                "new_amount": 92.0,
            },
            items=[
                {
                    "kind": "payment",
                    "title": "Monthly instalment (Abschlag)",
                    "date": {"type": "none", "nature": "payment"},
                    "amount": 92.004,
                    "quote": "Monatlicher Abschlag 86,00 € → 92,00 €",
                },
                {"kind": "task", "title": "Compare offers", "date": {"type": "none"}, "quote": ""},
            ],
            key_facts=[
                {"label": "Unit price (Arbeitspreis)", "value": "34,45 ct/kWh", "quote": ""},
                {"label": "Base price (Grundpreis)", "value": "14,10 € im Monat", "quote": ""},
            ],
        )
    )
    # the to-dos' amounts first (to the cent, each once), then the contract's cost and the change's old and new
    assert filed_amounts(extraction, extraction.items) == [92.0, 86.0]
    assert filed_amounts(extraction, []) == [92.0, 86.0]
    bare = extraction.model_copy(update={"contract": None, "change": None})
    assert filed_amounts(bare, bare.items) == [92.0]
    assert filed_amounts(bare, []) == []


def test_a_baseline_s_amounts_are_scored_as_before() -> None:
    """The baselines were asked for the sums to pay, to receive or set by the decision; what they list is scored, with
    their items' amounts, as it was (line items they list count against them as before)."""
    output = BaselineOutput.model_validate(
        {
            "kind": "fine",
            "sender_name": "Zentrale Bußgeldbehörde Beispielsaarland",
            "document_date": "2026-11-20",
            "amounts": [150.0, 28.5, 3.5],
            "items": [
                {
                    "kind": "payment",
                    "title": "Pay",
                    "quote": "",
                    "computation": "",
                    "due_date": None,
                    "confidence": "high",
                    "amount": 182.0,
                }
            ],
            "remedy_type": "einspruch",
        }
    )
    entry = _entry("holdout4-fine_bussgeld-K1")
    prediction = baseline_prediction(entry, output, condition="llm_only", model="m")
    assert (prediction.kind, prediction.amounts) == ("fine", [150.0, 28.5, 3.5, 182.0])
    score = score_document(entry, prediction)
    assert (score.amounts, score.amounts_precision) == ((2, 2), (2, 4))


# --------------------------------------------------------------------------------------------------
# The special cancellation window a price increase opens
# --------------------------------------------------------------------------------------------------

RAISE = (
    "Sind Sie mit der Änderung nicht einverstanden, dürfen Sie den Vertrag fristlos zum 01.01.2027 kündigen."
)


def _price_increase(
    category: str = "energy",
    sender: tuple[str, str] = ("Beispielstrom Mittelhessen GmbH", "utility"),
    **change: Any,
) -> DocumentExtraction:
    return DocumentExtraction.model_validate(
        _reading(
            kind="price_increase",
            sender={"name": sender[0], "kind": sender[1]},
            document_date="2026-11-19",
            contract={"name": "Strom Region Basis", "category": category, "cost_amount": 92.0},
            change={
                "type": "price_increase",
                "effective_date": "2027-01-01",
                "old_amount": 86.0,
                "new_amount": 92.0,
                "quote": RAISE,
                **change,
            },
        )
    )


def _ctx(today: str = "2026-11-24", letter: str = "2026-11-19") -> RuleContext:
    return RuleContext(today=date.fromisoformat(today), document_date=date.fromisoformat(letter))


def test_an_energy_price_increase_opens_the_window_until_the_day_before_the_new_price() -> None:
    """§ 41 Abs. 5 EnWG: a cancellation that arrives by Thu 31 Dec 2026 ends the contract before the price applies."""
    item = price_increase_item(_price_increase(), _ctx())
    assert item is not None
    assert (item.kind, item.title, item.origin) == ("deadline", PRICE_INCREASE_RIGHT, "rule")
    assert (item.due_date, item.confidence, item.needs_check) == ("2026-12-31", "high", False)
    assert "enwg_41_5" in item.rule_ids and item.quote == RAISE
    assert item.grounding == "model_read" and item.spec is None


def test_a_telecom_price_increase_gives_three_months_from_the_letter_s_date_as_a_soft_date() -> None:
    """§ 57 TKG: three months from when the person was told — counted from the letter's own date, the earliest day it
    can have arrived, which the receipt says (medium)."""
    reading = _price_increase(
        "internet",
        effective_date="2027-02-01",
        quote="Ab dem 01.02.2027 kostet Ihr Tarif „Glasfaser 300“ 47,99 € statt 44,99 € im Monat.",
    )
    item = price_increase_item(reading, _ctx(today="2026-12-19", letter="2026-12-17"))
    assert item is not None
    assert (item.due_date, item.confidence) == ("2027-03-17", "medium")
    assert "tkg_57" in item.rule_ids and item.notes


@pytest.mark.parametrize(
    ("reading", "ctx"),
    [
        # no contract filed from the letter: a new ledger has none the letter could belong to, so the app shows none
        (_price_increase().model_copy(update={"contract": None}), _ctx()),
        # a gym or a streaming service: no statutory special right
        (_price_increase("gym"), _ctx()),
        (_price_increase("other"), _ctx()),
        # a price decrease, changed terms or an increase without the day it applies open none
        (_price_increase(type="price_decrease"), _ctx()),
        (_price_increase(type="terms_change"), _ctx()),
        (_price_increase(effective_date=None), _ctx()),
        # the window has passed on the letter's today
        (_price_increase(), _ctx(today="2027-01-04")),
    ],
)
def test_no_window_where_the_app_shows_none(reading: DocumentExtraction, ctx: RuleContext) -> None:
    assert price_increase_item(reading, ctx) is None


def test_a_health_insurer_s_window_needs_a_higher_zusatzbeitrag_stated_as_numbers() -> None:
    """§ 175 Abs. 4 SGB V opens only for a higher additional contribution rate, which the reading must state as
    numbers; a contribution that rose with the income opens none (as the app's Idea)."""
    insurer = ("Beispiel BKK", "health_insurer")
    assert price_increase_item(_price_increase("insurance", insurer), _ctx()) is None
    raised = _price_increase("insurance", insurer, unit_price_old="2,5 %", unit_price_new="2,9 %")
    item = price_increase_item(raised, _ctx())
    assert item is not None and item.due_date == "2027-01-31" and "sgbv_175_4_zb" in item.rule_ids


async def test_the_window_is_scored_against_the_letter_s_special_right_as_a_rule_s_to_do(
    tmp_path: Path,
) -> None:
    """The run files the window beside the reading's to-dos: it takes the label's optional special cancellation (no
    false positive of the reading's, counted with the law's to-dos), and the amounts are the contract's cost and the
    change's — not the unit and base prices among the key facts."""
    reading = _price_increase().model_dump(mode="json", exclude_none=True)
    reading["key_facts"] = [
        {"label": "Unit price (Arbeitspreis)", "value": "32,10 ct/kWh → 34,45 ct/kWh", "quote": ""},
        {"label": "Base price (Grundpreis)", "value": "13,20 € → 14,10 € im Monat", "quote": ""},
    ]
    entry, prediction = await _ordnung("holdout4-price_increase-K1", reading, tmp_path)
    [window] = [item for item in prediction.items if item.title == PRICE_INCREASE_RIGHT]
    assert (window.due_date, window.origin) == ("2026-12-31", "rule")
    assert prediction.amounts == [92.0, 86.0]
    score = score_document(entry, prediction)
    [special] = score.items
    assert not special.required and special.matched and special.predicted == "2026-12-31"
    assert (score.false_positives, score.rule_filed, score.rule_false_alarms) == (0, 1, 0)
    assert (score.amounts, score.amounts_precision) == ((2, 2), (2, 2))


# --------------------------------------------------------------------------------------------------
# The same as the app: a letter through the real pipeline and ledger
# --------------------------------------------------------------------------------------------------

TODAY = date(2026, 9, 25)
POWER_RAISE = "Ab dem 01.11.2026 beträgt Ihr monatlicher Abschlag 91,00 EUR statt 84,00 EUR."
POWER_LETTER = Letter(
    marker="Strompreisanpassung",
    pages=(
        (
            "Stadtwerke Lindenau GmbH",
            "SPECIMEN",
            "Strompreisanpassung",
            "Kundennummer: SWL-778812",
            "Lindenau, 21.09.2026",
            POWER_RAISE,
            "Grundpreis: 12,90 EUR im Monat.",
            "Sie können den Vertrag bis zum Inkrafttreten der Änderung fristlos kündigen.",
        ),
    ),
    payload=_reading(
        kind="price_increase",
        area="home",
        sender={"name": "Stadtwerke Lindenau GmbH", "kind": "utility"},
        document_date="2026-09-21",
        references=[{"label": "Kundennummer", "value": "SWL-778812"}],
        contract={
            "name": "Strom Lindenau Basis",
            "category": "energy",
            "customer_number": "SWL-778812",
            "cost_amount": 91.0,
            "cost_interval": "monthly",
        },
        change={
            "type": "price_increase",
            "effective_date": "2026-11-01",
            "old_amount": 84.0,
            "new_amount": 91.0,
            "cost_interval": "monthly",
            "quote": POWER_RAISE,
        },
        key_facts=[
            {
                "label": "Base price (Grundpreis)",
                "value": "12,90 EUR",
                "quote": "Grundpreis: 12,90 EUR im Monat.",
            }
        ],
    ),
)


@pytest.fixture
def app(data_dir: Path) -> Iterator[AppContext]:
    clock.set_today(TODAY.isoformat())
    context = build_context(data_dir, backend_obj=fake_backend(Router((POWER_LETTER,))))
    yield context
    context.close()
    clock.set_today(None)


async def test_the_benchmark_scores_the_kind_window_and_amounts_the_app_files_for_the_same_reading(
    app: AppContext,
) -> None:
    await add_file(app, POWER_LETTER.pdf(), "strom.pdf")
    await app.worker.run_until_idle()
    [document] = app.store.list_documents()
    [window] = Ledger(app.store, TODAY).price_increase_windows()
    [idea] = run_triggers(app.store, TODAY)["price_increase_right"]
    [contract] = app.store.list_contracts()
    stored = [item.amount for item in app.store.list_items(doc_id=document.id) if item.amount is not None]

    reading = DocumentExtraction.model_validate(POWER_LETTER.extraction())
    item = price_increase_item(reading, RuleContext(today=TODAY, document_date=date(2026, 9, 21)))
    assert item is not None
    assert (item.due_date, item.confidence, item.rule_ids) == (
        window.receipt.due_date,
        window.receipt.confidence,
        list(window.receipt.rule_ids),
    )
    assert item.due_date == "2026-10-31" and "31 Oct" in idea.title
    assert (
        document.kind == letter_kind(reading)
        and filed_document_kind(letter_kind(reading)) == "price_increase"
    )
    assert (
        set(filed_amounts(reading, reading.items))
        == {*stored, contract.cost_amount, 84.0, 91.0}
        == {84.0, 91.0}
    )
