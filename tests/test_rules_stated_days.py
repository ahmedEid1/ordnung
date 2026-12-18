"""How the rules engine counts from the days a letter states for its own posting and delivery
(``ordnung.rules.deadlines``: ``stated_posting_day``, ``stated_delivery_day``). Finding those days in the letter's
text is in ``test_stated_days.py``."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest

from helpers_tables import check_rows
from ordnung.models import DateSpec
from ordnung.rules import RuleContext, compute_due
from ordnung.rules.deadlines import STATED_DELIVERY, from_stated_delivery
from ordnung.rules.routing import derived_deadlines

BUFFER = 4


# --------------------------------------------------------------------------------------------------
# Counting from a stated delivery day
# --------------------------------------------------------------------------------------------------

#: Two weeks from the arrival, as a deadline the law adds names none (``routing.derived_deadlines``).
TWO_WEEKS = DateSpec(type="relative", anchor="receipt", amount=2, unit="weeks", nature="objection")


def _private(days: tuple[date, ...], **overrides: object) -> RuleContext:
    """A landlord's letter dated Wed 18 Nov 2026."""
    fields: dict[str, object] = {
        "today": date(2026, 11, 25),
        "document_date": date(2026, 11, 18),
        "private_sender": True,
        "sender_kind": "landlord",
        "delivery_days": days,
    }
    return RuleContext(**{**fields, **overrides})  # type: ignore[arg-type]


def test_a_period_from_arrival_counts_from_the_delivery_day_the_letter_states() -> None:
    assumed = compute_due(TWO_WEEKS, _private(()), postal_buffer_days=BUFFER)
    stated = compute_due(TWO_WEEKS, _private((date(2026, 11, 20),)), postal_buffer_days=BUFFER)
    # from the letter's date until the arrival is known, with a warning that asks for it
    assert assumed.due_date == "2026-12-02" and assumed.confidence == "low"
    # from the day the letter says it was put in the letter box: no question left
    assert stated.due_date == "2026-12-04" and stated.confidence == "high"
    assert "(as stated on the letter)" in stated.summary


#: Letters whose period runs from their arrival, whoever sent them and whichever law dates them.
COUNTED_FROM_ARRIVAL: list[tuple[str, DateSpec, dict[str, object]]] = [
    ("a landlord's letter", TWO_WEEKS, {}),
    (
        "a company's letter read with delivery days",
        DateSpec(
            type="relative",
            anchor="deemed_delivery",
            amount=14,
            unit="days",
            delivery_rule="de_admin_post",
            nature="payment",
        ),
        {"sender_kind": "company"},
    ),
    (
        "a fine in its yellow envelope",
        TWO_WEEKS.model_copy(update={"legal_basis": "§ 67 OWiG"}),
        {
            "private_sender": False,
            "sender_kind": "authority",
            "delivery_scope": "vwvfg",
            "letter_kind": "fine",
        },
    ),
    *(
        (kind, entry.spec, {"letter_kind": kind, "private_sender": not court, "court": court})
        for kind, court in (
            ("court_payment_order", True),
            ("enforcement_order", True),
            ("dismissal", False),
            ("operating_costs", False),
            ("rent_increase", False),
        )
        for entry in derived_deadlines(kind, end=None)
    ),
]


def test_a_receipt_says_when_it_counts_from_a_delivery_day_the_letter_states() -> None:
    """The words the letter page goes by: there exactly when the letter's own day is counted from, with that day."""

    def check(name: str, spec: DateSpec, facts: dict[str, object]) -> None:
        assumed = compute_due(spec, _private((), **facts), postal_buffer_days=BUFFER)
        assert not from_stated_delivery(assumed)
        entered = {"received_date": date(2026, 11, 20), "received_confirmed": True}
        assert not from_stated_delivery(
            compute_due(spec, _private((), **facts, **entered), postal_buffer_days=BUFFER)
        )
        stated = compute_due(spec, _private((date(2026, 11, 20),), **facts), postal_buffer_days=BUFFER)
        texts = " | ".join((stated.summary, *(step.label for step in stated.steps)))
        named = STATED_DELIVERY.search(texts)
        assert from_stated_delivery(stated) and named is not None
        assert named.group(1) == "Fri 20 Nov 2026"

    check_rows(COUNTED_FROM_ARRIVAL, check)


def test_other_receipts_never_say_they_count_from_a_stated_delivery() -> None:
    invoice = TWO_WEEKS.model_copy(update={"anchor": "document_date"})
    receipt = compute_due(invoice, _private((date(2026, 11, 20),)), postal_buffer_days=BUFFER)
    assert receipt.due_date == "2026-12-02" and not from_stated_delivery(receipt)
    posted = DateSpec(
        type="relative",
        anchor="deemed_delivery",
        amount=1,
        unit="months",
        delivery_rule="de_admin_post",
        nature="objection",
    )
    office = RuleContext(
        today=date(2026, 11, 25),
        document_date=date(2026, 11, 18),
        delivery_scope="vwvfg",
        posting_days=(date(2026, 11, 20),),
    )
    assert not from_stated_delivery(compute_due(posted, office, postal_buffer_days=BUFFER))
    assert not from_stated_delivery(None)


def test_the_document_page_reads_the_engine_s_words_for_a_stated_delivery() -> None:
    """``web/src/features/document/verdict.ts`` finds the day by the same pattern as the engine."""
    verdict = Path(__file__).resolve().parents[1] / "web" / "src" / "features" / "document" / "verdict.ts"
    found = re.search(r"^const STATED_DELIVERY = /(.+)/;$", verdict.read_text("utf-8"), re.M)
    assert found is not None
    assert found.group(1) == STATED_DELIVERY.pattern


@pytest.mark.parametrize(
    ("days", "why"),
    [
        ((date(2026, 11, 17),), "before the letter's date: another document's"),
        ((date(2026, 12, 3),), "more than two weeks after it: a misread date"),
        ((date(2026, 11, 19), date(2026, 11, 20)), "two different days"),
    ],
)
def test_a_delivery_day_it_cant_be_sure_of_is_never_counted_from(days: tuple[date, ...], why: str) -> None:
    receipt = compute_due(TWO_WEEKS, _private(days), postal_buffer_days=BUFFER)
    assert receipt.due_date == "2026-12-02", why


def test_the_reading_s_own_day_and_the_person_s_come_first() -> None:
    days = (date(2026, 11, 20),)
    # the day the reading names wins over the one code found
    named = TWO_WEEKS.model_copy(update={"anchor_date": "2026-11-19"})
    assert compute_due(named, _private(days), postal_buffer_days=BUFFER).due_date == "2026-12-03"
    # an earlier arrival the person entered counts: the earlier of the two
    entered = _private(days, received_date=date(2026, 11, 19), received_confirmed=True)
    assert compute_due(TWO_WEEKS, entered, postal_buffer_days=BUFFER).due_date == "2026-12-03"


# --------------------------------------------------------------------------------------------------
# Counting from a stated posting day
# --------------------------------------------------------------------------------------------------

#: A tax assessment's month from notification (deemed delivery under the AO).
ONE_MONTH = DateSpec(
    type="relative",
    anchor="deemed_delivery",
    amount=1,
    unit="months",
    delivery_rule="de_admin_post",
    nature="objection",
)


def _tax_office(days: tuple[date, ...]) -> RuleContext:
    """A tax office's letter dated Wed 18 Nov 2026."""
    return RuleContext(
        today=date(2026, 11, 25),
        document_date=date(2026, 11, 18),
        delivery_scope="ao",
        sender_kind="tax_office",
        posting_days=days,
    )


def test_deemed_delivery_counts_from_the_posting_day_the_letter_states() -> None:
    from_date = compute_due(ONE_MONTH, _tax_office(()), postal_buffer_days=BUFFER)
    stated = compute_due(ONE_MONTH, _tax_office((date(2026, 11, 20),)), postal_buffer_days=BUFFER)
    # posted Wed 18 Nov: notified Sun 22 → Mon 23 Nov (§ 108 Abs. 3 AO), one month → Wed 23 Dec
    assert from_date.due_date == "2026-12-23"
    # posted Fri 20 Nov: notified Tue 24 Nov, one month → Thu 24 Dec
    assert stated.due_date == "2026-12-24"
    assert stated.summary.startswith("Letter sent Fri 20 Nov 2026 counts as delivered on Tue 24 Nov")
    # the date counted from the letter's own date is named: acting by then is on time either way
    assert any("Wed 23 Dec 2026" in warning for warning in stated.warnings)


def test_a_posting_day_the_reading_contradicts_is_never_counted_from() -> None:
    found = _tax_office((date(2026, 11, 20),))
    # the reading names another later day: neither is sure, the letter's date counts
    other = ONE_MONTH.model_copy(update={"anchor_date": "2026-11-21"})
    assert compute_due(other, found, postal_buffer_days=BUFFER).due_date == "2026-12-23"
    # the reading names the day found: counted from it
    same = ONE_MONTH.model_copy(update={"anchor_date": "2026-11-20"})
    assert compute_due(same, found, postal_buffer_days=BUFFER).due_date == "2026-12-24"
    # a day long after the letter's date is no posting day of this letter's
    late = _tax_office((date(2026, 12, 10),))
    assert compute_due(ONE_MONTH, late, postal_buffer_days=BUFFER).due_date == "2026-12-23"


def test_a_posting_day_that_moves_nothing_names_no_other_date() -> None:
    """Posted Thu 19 Nov, a day after the letter's date: notified Mon 23 Nov either way (from Wed 18 Nov the fourth
    day is a Sunday, § 108 Abs. 3 AO), so the stated day is counted from and no earlier date is named."""
    stated = compute_due(ONE_MONTH, _tax_office((date(2026, 11, 19),)), postal_buffer_days=BUFFER)
    assert stated.due_date == "2026-12-23"
    assert stated.summary.startswith("Letter sent Thu 19 Nov 2026 counts as delivered on Mon 23 Nov")
    assert not any("acting by then is on time either way" in warning for warning in stated.warnings)
