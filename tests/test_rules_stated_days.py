"""How the rules engine counts from the days a letter states for its own posting and delivery
(``ordnung.rules.deadlines``: ``stated_posting_day``, ``stated_delivery_day``). Finding those days in the letter's
text is in ``test_stated_days.py``."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from helpers_tables import check_rows
from ordnung.models import DateSpec
from ordnung.rules import RuleContext, compute_due
from ordnung.rules.deadlines import STATED_DELIVERY, from_stated_delivery, stated_delivery_day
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


def test_a_letter_dated_on_the_calendar_s_last_day_has_no_delivery_day_after_it() -> None:
    """A misread "9999" as the letter's date: the span after it is no error, and no day is in it."""
    assert stated_delivery_day(_private((date(2026, 11, 20),), document_date=date.max)) is None
    assert stated_delivery_day(_private((date.max,), document_date=date.max)) == date.max


def test_the_reading_s_own_day_counts_when_the_letter_writes_it() -> None:
    days = (date(2026, 11, 20),)
    named = TWO_WEEKS.model_copy(update={"anchor_date": "2026-11-19"})
    # the day the reading names, written beside a delivery word, counts when code found none of its own
    written = _private((), delivery_word_days=frozenset({date(2026, 11, 19)}))
    receipt = compute_due(named, written, postal_buffer_days=BUFFER)
    assert receipt.due_date == "2026-12-03" and receipt.confidence == "high"
    # another day than the one code found: the letter's own day counts, "please check"
    other = compute_due(named, _private(days), postal_buffer_days=BUFFER)
    assert other.due_date == "2026-12-04" and other.confidence == "medium"
    assert any("the letter states Fri 20 Nov 2026" in w for w in other.warnings)


def test_the_person_s_earlier_day_comes_first() -> None:
    days = (date(2026, 11, 20),)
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


# --------------------------------------------------------------------------------------------------
# A posting day the reading names: counted from when the letter writes it, else please check
# --------------------------------------------------------------------------------------------------


def _read(day: str) -> DateSpec:
    return ONE_MONTH.model_copy(update={"anchor_date": day})


def _printed(days: tuple[date, ...], *printed: date) -> RuleContext:
    """A tax office's letter dated Wed 18 Nov 2026 whose visible text writes ``printed`` (and its own date) beside a
    word for sending it."""
    written = frozenset({date(2026, 11, 18), *printed})
    return replace(_tax_office(days), printed_days=written, posting_word_days=written)


def test_a_posting_day_the_reading_names_counts_when_the_letter_writes_it() -> None:
    """The reading names Fri 20 Nov as the posting day, code found none in a wording it knows, and the letter's
    visible text writes that day beside a word for sending it: it is grounded, so counted from — but please check
    (medium), as code didn't find it itself."""
    receipt = compute_due(_read("2026-11-20"), _printed((), date(2026, 11, 20)), postal_buffer_days=BUFFER)
    assert receipt.due_date == "2026-12-24"
    assert receipt.confidence == "medium"
    assert receipt.summary.startswith("Letter sent Fri 20 Nov 2026 counts as delivered on Tue 24 Nov")
    assert any(
        "Wed 23 Dec 2026" in warning for warning in receipt.warnings
    )  # the date from the letter's date
    assert any("the posting day as read from the letter" in warning for warning in receipt.warnings)


def test_a_reading_s_posting_day_the_letter_writes_only_for_something_else_is_please_check() -> None:
    """The letter writes Sun 22 Nov, but not beside a word for sending it — as the day it counts as delivered ("gilt …
    am 22.11.2026 als bekannt gegeben"), a due day, an appointment, an e-mail's header: no posting day. Counted from
    it as one, the 4th day would be added again and the date days late; the letter's date stays, please check."""
    printed_only = replace(_tax_office(()), printed_days=frozenset({date(2026, 11, 18), date(2026, 11, 22)}))
    receipt = compute_due(_read("2026-11-22"), printed_only, postal_buffer_days=BUFFER)
    assert receipt.due_date == "2026-12-23"
    assert receipt.confidence == "medium"
    assert any("beside a word for sending it" in warning for warning in receipt.warnings)


@pytest.mark.parametrize(
    ("spec", "found", "printed", "why"),
    [
        # the reading's day isn't written on the letter: it may be misread or made up
        (_read("2026-11-20"), (), (), "that date wasn't found in the letter's text"),
        # written, but more than two weeks after the letter's date: no posting day of this letter's
        (_read("2026-12-04"), (), (date(2026, 12, 4),), "more than 14 days after it"),
        # written, but code found another day beside a sending word: code's day wins, and the two disagree
        (
            _read("2026-11-20"),
            (date(2026, 11, 21),),
            (date(2026, 11, 20), date(2026, 11, 21)),
            "the letter states Sat 21 Nov 2026",
        ),
        # written, but the letter says it was posted on its own date
        (
            _read("2026-11-20"),
            (date(2026, 11, 18),),
            (date(2026, 11, 20),),
            "the letter states Wed 18 Nov 2026",
        ),
        # code found the reading's day, but long after the letter's date
        (_read("2026-12-10"), (date(2026, 12, 10),), (date(2026, 12, 10),), "more than 14 days after it"),
        # code found two days and the reading names none
        (ONE_MONTH, (date(2026, 11, 20), date(2026, 11, 21)), (), "it states more than one"),
        # code found one, long after the letter's date
        (ONE_MONTH, (date(2026, 12, 10),), (), "more than 14 days after it"),
    ],
)
def test_a_later_posting_day_not_counted_from_is_please_check(
    spec: DateSpec, found: tuple[date, ...], printed: tuple[date, ...], why: str
) -> None:
    """The letter's date stays the start — the earliest plausible, never late — but a later posting day the letter or
    its reading names may be the real one: a soft failure that says why it wasn't counted from (medium)."""
    receipt = compute_due(spec, _printed(found, *printed), postal_buffer_days=BUFFER)
    assert receipt.due_date == "2026-12-23"
    assert receipt.confidence == "medium"
    note = next(warning for warning in receipt.warnings if "as the posting day" in warning)
    assert why in note and "Please check the posting day on the letter." in note


def test_a_reading_s_posting_day_the_letter_gives_as_its_delivery_day_is_please_check() -> None:
    """A day the letter says it was delivered on ("Zugestellt am 20.11.2026") is no posting day, though the letter
    writes it: counted from it as posting, the date would be days late. The letter's date stays, please check."""
    delivered = replace(_printed((), date(2026, 11, 20)), delivery_days=(date(2026, 11, 20),))
    receipt = compute_due(_read("2026-11-20"), delivered, postal_buffer_days=BUFFER)
    assert receipt.due_date == "2026-12-23"
    assert receipt.confidence == "medium"
    assert any("the letter gives that as the day it was delivered" in warning for warning in receipt.warnings)


def test_no_later_posting_day_is_no_doubt() -> None:
    """Without a later posting day — none named or the letter's own date named — the letter leaves nothing open to
    check."""
    for spec in (ONE_MONTH, _read("2026-11-18")):
        assert compute_due(spec, _printed(()), postal_buffer_days=BUFFER).confidence == "high"


def test_a_posting_day_before_the_letter_s_date_is_counted_from_but_please_check() -> None:
    """A reading's posting day before the letter's date is counted from — the earlier day is never late — but a letter
    is posted on its date or later, so the day may be misread or another document's: counted from the letter's date
    the deadline would be later (Wed 23 Dec, not Tue 22 Dec), please check. A day the letter states beside a sending
    word is its own statement: no doubt."""
    earlier = compute_due(_read("2026-11-16"), _printed(()), postal_buffer_days=BUFFER)
    assert earlier.due_date == "2026-12-21"
    assert earlier.summary.startswith("Letter sent Mon 16 Nov 2026")
    assert earlier.confidence == "medium"
    note = next(warning for warning in earlier.warnings if "as the posting day" in warning)
    assert (
        "before its date (Wed 18 Nov 2026)" in note and "Please check the posting day on the letter." in note
    )
    stated = compute_due(_read("2026-11-16"), _printed((date(2026, 11, 16),)), postal_buffer_days=BUFFER)
    assert stated.due_date == "2026-12-21" and stated.confidence == "high"


def test_a_posting_day_without_the_letter_s_date() -> None:
    """Without the letter's date nothing is later than it: a named posting day is the start (as before), and
    without one no date can be computed."""
    undated = replace(_tax_office(()), document_date=None)
    assert compute_due(_read("2026-11-20"), undated, postal_buffer_days=BUFFER).due_date == "2026-12-24"
    missing = compute_due(ONE_MONTH, undated, postal_buffer_days=BUFFER)
    assert missing.due_date is None and missing.confidence == "low"
