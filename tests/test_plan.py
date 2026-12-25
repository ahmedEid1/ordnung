"""Verification, confidence grading and writing items by slot (SPEC § 8 stages 5–7, § 21)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from itertools import product
from typing import Any

import pytest

from helpers_tables import check_rows
from ordnung.db.store import Store
from ordnung.ingest.gaps import CHECK_SLOT
from ordnung.ingest.link import LinkResult
from ordnung.ingest.plan import (
    ComputedDate,
    activity_message,
    compute_item,
    consistency_reasons,
    end_date_grounding,
    for_item,
    grade_receipt,
    needs_check,
    payment_details,
    remedy_text,
    remedy_warnings,
    rent_increase_note,
    rule_context,
    slot_key,
    slot_keys,
    square_iban_claims,
    verify_extraction,
    write_items,
)
from ordnung.ingest.text import Word
from ordnung.ingest.verify import (
    DATE_NOT_IN_QUOTE,
    DAY_OF_MONTH_NOT_IN_QUOTE,
    MODEL_READ_NOTE,
    REASON_TEXT,
    UNVERIFIED_NOTE,
    WORKING_DAY_NOT_IN_QUOTE,
    PageInput,
)
from ordnung.models import (
    ComputationReceipt,
    DateSpec,
    Document,
    DocumentExtraction,
    Evidence,
    ExtractedChange,
    ExtractedItem,
    Item,
    PaymentDetails,
    Profile,
    Recurrence,
    Remedy,
)
from ordnung.rules import RuleContext, compute_due, routing
from ordnung.rules.advice import RENT_INCREASE_PAYMENT_WARNING
from ordnung.secretary.scam import invalid_iban_message

PAGE_TEXT = (
    "Musterstadt, 15.09.2026\n"
    "Bitte zahlen Sie 49,99 EUR bis zum 15.10.2026.\n"
    "Der Einspruch ist innerhalb eines Monats nach Bekanntgabe einzulegen."
)
TEXT_PAGE = (1, PAGE_TEXT, [], "text")
TRANSCRIPT_PAGE = (1, PAGE_TEXT, [], "transcript")


def item(quote: str, *, kind: str = "payment", money: float | None = None, **date_spec: Any) -> ExtractedItem:
    spec = date_spec or {"type": "none"}
    return ExtractedItem.model_validate(
        {"kind": kind, "title": "t", "date": spec, "amount": money, "quote": quote}
    )


PAYMENT = item(
    "Bitte zahlen Sie 49,99 EUR bis zum 15.10.2026.",
    money=49.99,
    type="fixed",
    date="2026-10-15",
    nature="payment",
)
OBJECTION = item(
    "Der Einspruch ist innerhalb eines Monats nach Bekanntgabe einzulegen.",
    kind="deadline",
    type="relative",
    amount=1,
    unit="months",
    anchor="deemed_delivery",
    delivery_rule="de_admin_post",
    nature="objection",
)


def extraction(items: list[ExtractedItem], **fields: Any) -> DocumentExtraction:
    return DocumentExtraction(
        kind="invoice", title="Bill", summary="s", explanation="e", items=items, **fields
    )


# --------------------------------------------------------------------------------------------------
# Slot keys
# --------------------------------------------------------------------------------------------------


def test_slot_key_ignores_case_and_spacing_but_not_kind() -> None:
    assert slot_key("payment", "Bitte  zahlen\nSie") == slot_key("payment", "bitte zahlen sie")
    assert slot_key("payment", "x") != slot_key("deadline", "x")


def test_repeated_items_get_distinct_slots() -> None:
    keys = slot_keys([PAYMENT, PAYMENT, OBJECTION])
    assert keys[1] == f"{keys[0]}#2"
    assert len(set(keys)) == 3


# --------------------------------------------------------------------------------------------------
# Verification
# --------------------------------------------------------------------------------------------------


def test_items_found_on_a_text_page_are_verified() -> None:
    result = verify_extraction("doc_x", extraction([PAYMENT, OBJECTION]), [TEXT_PAGE])
    assert [v.evidence.grounding for v in result.items] == ["verified", "verified"]
    assert all(v.evidence.value_consistent for v in result.items)
    assert not result.needs_review
    assert result.warnings == []


def test_transcript_pages_give_model_read() -> None:
    result = verify_extraction("doc_x", extraction([PAYMENT]), [TRANSCRIPT_PAGE])
    assert result.items[0].evidence.grounding == "model_read"
    assert not result.needs_review


def test_unfound_or_inconsistent_dated_items_need_review() -> None:
    wrong_amount = PAYMENT.model_copy(update={"amount": 59.99})
    result = verify_extraction("doc_x", extraction([wrong_amount]), [TEXT_PAGE])
    assert result.items[0].reasons == ("amount_not_in_quote",)
    assert not result.items[0].evidence.value_consistent
    assert result.needs_review

    missing = item("Zahlen Sie 10,00 EUR bis zum 01.11.2026.", type="fixed", date="2026-11-01")
    result = verify_extraction("doc_x", extraction([missing]), [TEXT_PAGE])
    assert result.items[0].evidence.grounding == "unverified"
    assert result.needs_review
    # no "Please check:" before it: the letter's page shows it under that heading
    assert result.warnings == ["1 date could not be confirmed against the letter's text."]


def test_undated_items_never_need_review() -> None:
    task = item("Ein Satz, der nicht im Brief steht.", kind="task")
    assert not verify_extraction("doc_x", extraction([task]), [TEXT_PAGE]).needs_review


RENT_BY_WORKING_DAY = "Die Miete ist spätestens am dritten Werktag eines jeden Monats zu zahlen."
RENT_IN_ADVANCE = "Die Miete ist monatlich im Voraus zu zahlen."
LEASE_PAGE = (1, f"Monatliche Miete: 640,00 EUR\n{RENT_BY_WORKING_DAY}\n{RENT_IN_ADVANCE}", [], "text")


def rent(quote: str, working_day: int | None) -> ExtractedItem:
    """A lease's monthly rent as a reading gives it: no date of its own, its amount on the line above."""
    reading = item(quote, money=640.0, type="none", nature="payment")
    return reading.model_copy(update={"recurrence": Recurrence(working_day=working_day)})


def test_a_working_day_its_quote_names_is_consistent() -> None:
    """The words "spätestens am dritten Werktag" name the working day the reading gives (3)."""
    [verified] = verify_extraction("doc_x", extraction([rent(RENT_BY_WORKING_DAY, 3)]), [LEASE_PAGE]).items
    assert verified.reasons == () and verified.evidence.value_consistent
    assert verified.dated and not verified.needs_check  # dated by its working day, and it checks out
    assert consistency_reasons(rent(RENT_BY_WORKING_DAY, None), [LEASE_PAGE]) == ()  # no working day read


NO_DAY_LEASE_PAGE = (1, f"Monatliche Miete: 640,00 EUR\n{RENT_IN_ADVANCE}", [], "text")


A_WORKING_DAY_ITS_QUOTE_DOES_NOT_NAME_NEEDS_A_CHECK = [
    (RENT_IN_ADVANCE, 3, NO_DAY_LEASE_PAGE),  # the letter names no working day at all
    (RENT_IN_ADVANCE, 1, LEASE_PAGE),  # the letter names another working day (the 3rd)
    (RENT_BY_WORKING_DAY, 1, LEASE_PAGE),  # the quote names another working day
]


def test_a_working_day_its_quote_does_not_name_needs_a_check() -> None:
    """The working day is the reading's claim about the item's sentence: one the sentence doesn't name — nor
    the letter's sentence about when the rent is due (:func:`test_a_due_day_the_letter_states_elsewhere_is_
    grounded_on_that_sentence`) — is ``working_day_not_in_quote``, so the value is not consistent with its
    quote and the letter says a date could not be confirmed ("Please check"); its receipt is graded one level
    lower, with the reason's note."""

    def check(quote: str, working_day: int, page: tuple[int, str, list[Any], str]) -> None:
        result = verify_extraction("doc_x", extraction([rent(quote, working_day)]), [page])
        [verified] = result.items
        assert verified.reasons == (WORKING_DAY_NOT_IN_QUOTE,)
        assert not verified.evidence.value_consistent and verified.evidence.grounding == "verified"
        assert result.needs_review
        assert result.warnings == ["1 date could not be confirmed against the letter's text."]
        receipt = grade_receipt(ComputationReceipt(due_date="2026-10-05", confidence="high"), verified)
        assert receipt.confidence == "medium" and receipt.warnings == [REASON_TEXT[WORKING_DAY_NOT_IN_QUOTE]]

    check_rows(A_WORKING_DAY_ITS_QUOTE_DOES_NOT_NAME_NEEDS_A_CHECK, check)


RENT_ON_THE_FIRST = "Die Miete ist monatlich im Voraus, spätestens zum 1. eines Monats zu zahlen."
DAY_PAGE = (1, f"Monatliche Miete: 640,00 EUR\n{RENT_ON_THE_FIRST}\n{RENT_IN_ADVANCE}", [], "text")


def test_a_day_of_the_month_is_graded_like_a_working_day() -> None:
    """Point 10 of ``ordnung.recurrence``: a reading's day of the month dates the rent, so the item is dated
    and its quote must name that day ("zum 1. eines Monats"); another day, or a sentence without one (when the
    letter states another day), is ``day_of_month_not_in_quote`` ("Please check", one level lower). A day beside
    a working day is not the rule's (the working day wins), so it is not graded."""
    on_the_first = rent(RENT_ON_THE_FIRST, None).model_copy(update={"recurrence": Recurrence(day_of_month=1)})
    [verified] = verify_extraction("doc_x", extraction([on_the_first]), [DAY_PAGE]).items
    assert verified.reasons == () and verified.dated and not verified.needs_check
    for quote, day in ((RENT_ON_THE_FIRST, 15), (RENT_IN_ADVANCE, 15)):
        misread = rent(quote, None).model_copy(update={"recurrence": Recurrence(day_of_month=day)})
        result = verify_extraction("doc_x", extraction([misread]), [DAY_PAGE])
        assert result.items[0].reasons == (DAY_OF_MONTH_NOT_IN_QUOTE,) and result.needs_review
        receipt = grade_receipt(ComputationReceipt(due_date="2026-10-01", confidence="high"), result.items[0])
        assert receipt.confidence == "medium" and receipt.warnings == [REASON_TEXT[DAY_OF_MONTH_NOT_IN_QUOTE]]
    both = rent(RENT_BY_WORKING_DAY, None).model_copy(
        update={"recurrence": Recurrence(working_day=3, day_of_month=1)}
    )
    assert consistency_reasons(both, [LEASE_PAGE]) == ()


TICKET_PRICE = "Preis   63,00 € pro Monat"
TICKET_DEBIT = "Zahlungsweise   SEPA-Lastschrift, Abbuchung zum Monatsanfang, Gläubiger-ID"
TICKET_NOTICE = "Die Kündigung muss bis zum 10. eines Monats zum Ende dieses Monats bei uns eingehen."


def ticket_page(*lines: str, source: str = "text") -> tuple[int, str, list[Word], str]:
    """A page with a box per word (one text line per line), as the text layer gives it."""
    words = [
        Word(word, 0.1 * column, 0.05 * row, 0.1 * column + 0.08, 0.05 * row + 0.03)
        for row, line in enumerate(lines)
        for column, word in enumerate(line.split())
    ]
    return (1, "\n".join(lines), words, source)


def ticket(day: int | None = 1, *, working_day: int | None = None) -> ExtractedItem:
    """The demo's Deutschlandticket as its reading gives it: the price line quoted, the debit's day not."""
    reading = item(TICKET_PRICE, money=63.0, type="none", nature="payment")
    return reading.model_copy(update={"recurrence": Recurrence(day_of_month=day, working_day=working_day)})


A_DUE_DAY_THE_LETTER_STATES_ELSEWHERE_IS_GROUNDED_ON_THAT_SENTENCE = ["text", "transcript"]


def test_a_due_day_the_letter_states_elsewhere_is_grounded_on_that_sentence() -> None:
    """A monthly debit whose quote (the price line) doesn't name its day, while the letter's payment terms do
    ("Abbuchung zum Monatsanfang": the 1st, the reading's day): the day counts as stated, and that sentence
    is the to-do's evidence too, grounded as any quote is (boxes on a text page, ``model_read`` on a
    transcript) — no "Please check", no unconfirmed date, the receipt keeps its grade. The notice period's
    "bis zum 10. eines Monats" is no payment's day."""

    def check(source: str) -> None:
        page = ticket_page(TICKET_PRICE, TICKET_DEBIT, TICKET_NOTICE, source=source)
        result = verify_extraction("doc_x", extraction([ticket()]), [page])
        [verified] = result.items
        assert verified.reasons == () and verified.evidence.value_consistent
        assert verified.dated and not verified.needs_check and not result.needs_review
        assert result.warnings == []
        day = verified.day_evidence
        assert day is not None and day.quote == " ".join(TICKET_DEBIT.split()) and day.value_consistent
        grounding = "verified" if source == "text" else "model_read"
        assert day.grounding == grounding and day.page == 1 and bool(day.boxes) == (source == "text")
        assert verified.all_evidence == [verified.evidence, day]
        receipt = grade_receipt(ComputationReceipt(due_date="2026-10-01", confidence="high"), verified)
        assert receipt.warnings == ([] if source == "text" else [MODEL_READ_NOTE])
        assert consistency_reasons(ticket(), [page]) == ()  # recomputing its dates grades it the same way

    check_rows(A_DUE_DAY_THE_LETTER_STATES_ELSEWHERE_IS_GROUNDED_ON_THAT_SENTENCE, check)


def test_a_working_day_the_letter_states_elsewhere_is_grounded_on_that_sentence() -> None:
    [verified] = verify_extraction("doc_x", extraction([rent(RENT_IN_ADVANCE, 3)]), [LEASE_PAGE]).items
    assert verified.reasons == () and not verified.needs_check
    assert verified.day_evidence is not None and verified.day_evidence.quote == RENT_BY_WORKING_DAY
    assert verified.day_evidence.grounding == "verified"


A_DUE_DAY_THE_LETTER_DOES_NOT_STATE_ALONE_STILL_NEEDS_A_CHECK = [
    # the letter states no day
    ((TICKET_PRICE, TICKET_NOTICE), ticket(), DAY_OF_MONTH_NOT_IN_QUOTE),
    # the letter states another day than the reading's
    ((TICKET_PRICE, TICKET_DEBIT, TICKET_NOTICE), ticket(15), DAY_OF_MONTH_NOT_IN_QUOTE),
    # the letter states a day of the month, the reading a working day
    ((TICKET_PRICE, TICKET_DEBIT), ticket(None, working_day=1), WORKING_DAY_NOT_IN_QUOTE),
    # the letter states two different days: which one is the reading's?
    (
        (TICKET_PRICE, TICKET_DEBIT, "Die Servicegebühr wird jeweils zum 15. eines Monats abgebucht."),
        ticket(),
        DAY_OF_MONTH_NOT_IN_QUOTE,
    ),
    # the reading's day, but in a sentence that is not about paying: a tenant's duty, a count, moving in,
    # an installation, late fees from that day on, a contract's end
    (
        (TICKET_PRICE, "Der Mieter hat den Zählerstand bis zum 15. eines Monats zu melden."),
        ticket(15),
        DAY_OF_MONTH_NOT_IN_QUOTE,
    ),
    (
        (TICKET_PRICE, "Die Anzahl der Fahrten ist bis zum 15. eines Monats zu melden."),
        ticket(15),
        DAY_OF_MONTH_NOT_IN_QUOTE,
    ),
    (
        (TICKET_PRICE, "Der Einzug in die Wohnung erfolgt zum 15. des Monats."),
        ticket(15),
        DAY_OF_MONTH_NOT_IN_QUOTE,
    ),
    (
        (TICKET_PRICE, "Die Installation erfolgt am 3. Werktag."),
        ticket(None, working_day=3),
        WORKING_DAY_NOT_IN_QUOTE,
    ),
    (
        (TICKET_PRICE, "Mahngebühren werden ab dem 15. eines Monats fällig."),
        ticket(15),
        DAY_OF_MONTH_NOT_IN_QUOTE,
    ),
    (
        (TICKET_PRICE, "Ihr Vertrag endet zum Monatsende, der Beitrag wird monatlich abgebucht."),
        ticket(31),
        DAY_OF_MONTH_NOT_IN_QUOTE,
    ),
    # the reading's day in a sentence that names a sum but pays nothing, or after a word
    # that makes it a bound ("nach der Monatsmitte")
    (
        (TICKET_PRICE, "Den neuen Rechnungsbetrag teilen wir Ihnen jeweils zur Monatsmitte mit."),
        ticket(15),
        DAY_OF_MONTH_NOT_IN_QUOTE,
    ),
    (
        (TICKET_PRICE, "Der Abschlag wird nach der Monatsmitte abgebucht."),
        ticket(15),
        DAY_OF_MONTH_NOT_IN_QUOTE,
    ),
]


def test_a_due_day_the_letter_does_not_state_alone_still_needs_a_check() -> None:
    def check(lines: tuple[str, ...], reading: ExtractedItem, reason: str) -> None:
        result = verify_extraction("doc_x", extraction([reading]), [ticket_page(*lines)])
        [verified] = result.items
        assert verified.reasons == (reason,) and verified.day_evidence is None and verified.needs_check
        assert result.warnings == ["1 date could not be confirmed against the letter's text."]
        assert consistency_reasons(reading, [ticket_page(*lines)]) == (reason,)

    check_rows(A_DUE_DAY_THE_LETTER_DOES_NOT_STATE_ALONE_STILL_NEEDS_A_CHECK, check)


PREMIUM_DEBIT = "Der nächste Jahresbeitrag in Höhe von 59,90 € wird am 01.12.2026 von Ihrem Konto abgebucht."
PREMIUM_DUE = "Hauptfälligkeit   01.12. eines jeden Jahres"


def premium(quote: str = PREMIUM_DEBIT, day: int = 1) -> ExtractedItem:
    """A yearly premium as its reading gives it: the next debit's date, due on that day every year."""
    reading = item(quote, money=59.9, type="fixed", date="2026-12-01", nature="payment")
    return reading.model_copy(update={"recurrence": Recurrence(interval=1, unit="years", day_of_month=day)})


def test_a_day_the_letter_states_as_a_schedule_of_dates_is_confirmed() -> None:
    """A day of the month the letter states as a schedule of dates counts as stated: in the quote (quarterly
    dates on the 10th), or in the letter's sentence about when a yearly premium is due ("01.12. eines jeden
    Jahres", then the to-do's evidence too); the quote's single debit date alone never is."""
    quarterly = "Die Vorauszahlungen betragen 300,00 € (fällig jeweils am 10.03., 10.06., 10.09. und 10.12.)."
    advance = item(quarterly, money=300.0, type="fixed", date="2026-03-10", nature="payment").model_copy(
        update={"recurrence": Recurrence(interval=3, unit="months", day_of_month=10)}
    )
    [verified] = verify_extraction("doc_x", extraction([advance]), [ticket_page(quarterly)]).items
    assert verified.reasons == () and not verified.needs_check and verified.day_evidence is None
    page = ticket_page(PREMIUM_DUE, PREMIUM_DEBIT)
    result = verify_extraction("doc_x", extraction([premium()]), [page])
    [verified] = result.items
    assert verified.reasons == () and not verified.needs_check and not result.needs_review
    assert verified.day_evidence is not None and verified.day_evidence.grounding == "verified"
    assert verified.day_evidence.quote == " ".join(PREMIUM_DUE.split())
    assert consistency_reasons(premium(), [page]) == ()
    for lines, reading in (
        ((PREMIUM_DEBIT,), premium()),  # the letter states the date of one debit only
        ((PREMIUM_DUE, PREMIUM_DEBIT), premium(day=15)),  # another day than the letter's
    ):
        [verified] = verify_extraction("doc_x", extraction([reading]), [ticket_page(*lines)]).items
        assert verified.reasons == (DAY_OF_MONTH_NOT_IN_QUOTE,) and verified.needs_check


MONTHLY_ON_1ST = Recurrence(day_of_month=1)
YEARLY_ON_1ST = Recurrence(interval=1, unit="years", day_of_month=1)


A_SINGLE_START_DATE_IS_NEVER_THE_RECURRING_DAY = [
    ("Ihre Gesamtmiete beträgt ab dem 01.11.2026 somit 670,00 € monatlich.", MONTHLY_ON_1ST),
    ("Your new monthly rent of 670.00 EUR is payable from 1 November 2026.", MONTHLY_ON_1ST),
    (
        "Die Miete von 670,00 € ist ab dem 01.11.2026 monatlich zu zahlen, erstmals am 01.12.2026.",
        MONTHLY_ON_1ST,
    ),
    # beside a clause number, which reads like a date without a year
    (
        "Gemäß Ziffer 1.3. der AVB ist der Jahresbeitrag von 670,00 € ab dem 01.11.2026 fällig.",
        YEARLY_ON_1ST,
    ),
    # a start in other words, with yearly wording after it or a recurring one before it
    ("Versicherungsbeginn 01.11.2026 jährlich 670,00 EUR", YEARLY_ON_1ST),
    ("Der Beitrag von 670,00 € ist erstmals jeweils am 01.11.2026 fällig.", MONTHLY_ON_1ST),
    # beside the contract's end, or the invoice's date, on the same day of the month
    (
        "Der Vertrag beginnt am 01.11.2026 und endet am 01.11.2028; Beitrag monatlich 670,00 €.",
        MONTHLY_ON_1ST,
    ),
    ("Rechnungsdatum 01.10.2026, Monatsbeitrag 670,00 € fällig am 01.11.2026.", MONTHLY_ON_1ST),
    # a one-off deadline in "each … by" wording
    ("Please return each form by 1 November 2026; the monthly fee is 670.00 EUR.", MONTHLY_ON_1ST),
]


def test_a_single_start_date_is_never_the_recurring_day() -> None:
    """A day of the month read from the date a schedule starts on (the extraction prompt forbids it) stays
    unconfirmed ("Please check"), even beside another date on that day or a clause number."""

    def check(quote: str, rule: Recurrence) -> None:
        reading = item(quote, money=670.0, type="fixed", date="2026-11-01", nature="payment").model_copy(
            update={"recurrence": rule}
        )
        result = verify_extraction("doc_x", extraction([reading]), [ticket_page(quote)])
        [verified] = result.items
        assert (
            verified.reasons == (DAY_OF_MONTH_NOT_IN_QUOTE,) and verified.needs_check and result.needs_review
        )

    check_rows(A_SINGLE_START_DATE_IS_NEVER_THE_RECURRING_DAY, check)


A_START_DATE_OR_CLAUSE_NUMBER_ELSEWHERE_IS_NO_DUE_DAY = [
    "Die Beitragszahlung richtet sich nach Ziffer 1.4. der Allgemeinen Bedingungen.",
    "Versicherungsbeginn 01.11. / Jahresbeitrag 670,00 €",
]


def test_a_start_date_or_clause_number_elsewhere_is_no_due_day() -> None:
    """A yearly premium's day read from its start date is not confirmed by another payment sentence of the
    letter citing a clause number or giving the start without a year: no day evidence, "Please check"."""

    def check(stated: str) -> None:
        quote = "Der Jahresbeitrag beträgt ab dem 01.11.2026 670,00 €."
        reading = item(quote, money=670.0, type="fixed", date="2026-11-01", nature="payment").model_copy(
            update={"recurrence": YEARLY_ON_1ST}
        )
        result = verify_extraction("doc_x", extraction([reading]), [ticket_page(quote, stated)])
        [verified] = result.items
        assert verified.reasons == (DAY_OF_MONTH_NOT_IN_QUOTE,) and verified.day_evidence is None
        assert verified.needs_check and result.needs_review

    check_rows(A_START_DATE_OR_CLAUSE_NUMBER_ELSEWHERE_IS_NO_DUE_DAY, check)


FEE_TERMS = (
    "Der Rundfunkbeitrag ist monatlich geschuldet und jeweils in der Mitte eines Dreimonatszeitraums für drei "
    "Monate zu zahlen (§ 7 Abs. 3 Rundfunkbeitragsstaatsvertrag)."
)
FEE_DUE = "Der Betrag von 55,08 € für den Zeitraum 10.2026 bis 12.2026 ist fällig am 15.11.2026."
EVERY_QUARTER_ON_15TH = Recurrence(interval=3, unit="months", day_of_month=15)


def fee(*, rule: Recurrence = EVERY_QUARTER_ON_15TH, quote: str = FEE_DUE, **date_spec: Any) -> ExtractedItem:
    """The demo's broadcasting fee as its reading gives it: the due date's sentence quoted, every three months
    on the 15th."""
    spec = date_spec or {"type": "fixed", "date": "2026-11-15", "nature": "payment"}
    return item(quote, money=55.08, **spec).model_copy(update={"recurrence": rule})


def test_the_middle_of_each_three_month_period_confirms_a_quarterly_15th() -> None:
    """§ 7 Abs. 3 RBStV's "in der Mitte eines Dreimonatszeitraums" states the 15th of each period's middle month
    (§§ 189, 192 BGB): the letter's terms vouch for the reading's day — every three months from 15.11.2026 —
    and become the to-do's evidence; no "Please check" (the demo's letter 16)."""
    page = ticket_page(FEE_TERMS, FEE_DUE)
    result = verify_extraction("doc_x", extraction([fee()]), [page])
    [verified] = result.items
    assert verified.reasons == () and not verified.needs_check and not result.needs_review
    assert verified.day_evidence is not None and verified.day_evidence.quote == FEE_TERMS
    assert verified.day_evidence.grounding == "verified"
    assert consistency_reasons(fee(), [page]) == ()  # recomputing its dates grades it the same way


THE_MIDDLE_OF_EACH_QUARTER_CONFIRMS_NO_OTHER_READING = [
    # every month: no quarter's middle
    fee(rule=Recurrence(interval=1, unit="months", day_of_month=15)),
    # a first date off the middle
    fee(type="fixed", date="2026-11-01", nature="payment"),
    # no first date
    fee(type="relative", amount=2, unit="weeks", anchor="document_date", nature="payment"),
]


def test_the_middle_of_each_quarter_confirms_no_other_reading() -> None:
    def check(reading: ExtractedItem) -> None:
        page = ticket_page(FEE_TERMS, FEE_DUE)
        [verified] = verify_extraction("doc_x", extraction([reading]), [page]).items
        assert DAY_OF_MONTH_NOT_IN_QUOTE in verified.reasons and verified.day_evidence is None
        assert verified.needs_check

    check_rows(THE_MIDDLE_OF_EACH_QUARTER_CONFIRMS_NO_OTHER_READING, check)


FEE_TABLE = "10.2026 – 12.2026   18,36 €   55,08 €   15.11.2026"


THE_MIDDLE_OF_A_PERIOD_IS_ANCHORED_ON_THE_LETTERS_OWN_DUE_DATE_QUOTES = [FEE_DUE, FEE_TERMS]


THE_MIDDLE_OF_A_PERIOD_IS_ANCHORED_ON_THE_LETTERS_OWN_DUE_DATE_FIRSTS = [
    "2026-10-15",
    "2026-12-15",
    "2027-01-15",
]


def test_the_middle_of_a_period_is_anchored_on_the_letters_own_due_date() -> None:
    """A reading a month or two off the letter's due date (15.11.2026) is a 15th too, but no
    middle the letter states — the phrase says nothing of which months make the periods, so only a first
    date the letter writes anchors them (``first_date_written``). "Please check", whichever sentence it
    quotes."""

    def check(quote: str, first: str) -> None:
        page = ticket_page(FEE_TERMS, FEE_TABLE, FEE_DUE)
        reading = fee(quote=quote, type="fixed", date=first, nature="payment")
        [verified] = verify_extraction("doc_x", extraction([reading]), [page]).items
        assert DAY_OF_MONTH_NOT_IN_QUOTE in verified.reasons and verified.day_evidence is None
        assert verified.needs_check
        [written] = verify_extraction("doc_x", extraction([fee(quote=quote)]), [page]).items
        assert written.reasons == () and not written.needs_check

    check_rows(
        product(
            THE_MIDDLE_OF_A_PERIOD_IS_ANCHORED_ON_THE_LETTERS_OWN_DUE_DATE_QUOTES,
            THE_MIDDLE_OF_A_PERIOD_IS_ANCHORED_ON_THE_LETTERS_OWN_DUE_DATE_FIRSTS,
        ),
        check,
    )


QUARTER_MIDDLE = "Der Abschlag von 55,08 € ist jeweils zur Quartalsmitte fällig, erstmals am 15.02.2027."


THE_MIDDLE_OF_EACH_QUARTER_IS_ANCHORED_ON_THE_DATE_THE_LETTER_WRITES = [
    ("2027-02-15", True),
    ("2027-05-15", False),
    ("2027-08-15", False),
]


def test_the_middle_of_each_quarter_is_anchored_on_the_date_the_letter_writes() -> None:
    """The words "zur Quartalsmitte …, erstmals am 15.02.2027" vouch for a quarterly 15th from
    15.02.2027 only, not for one read from 15.05.2027 or 15.08.2027 (each a quarter's middle, too)."""

    def check(first: str, confirmed: bool) -> None:
        reading = fee(quote=QUARTER_MIDDLE, type="fixed", date=first, nature="payment")
        [verified] = verify_extraction("doc_x", extraction([reading]), [ticket_page(QUARTER_MIDDLE)]).items
        assert verified.needs_check is not confirmed
        assert (DAY_OF_MONTH_NOT_IN_QUOTE in verified.reasons) is not confirmed

    check_rows(THE_MIDDLE_OF_EACH_QUARTER_IS_ANCHORED_ON_THE_DATE_THE_LETTER_WRITES, check)


def test_a_recurring_date_counts_as_stated_only_on_its_quotes_schedule() -> None:
    """A recurring item's date its quote doesn't write is excused as an occurrence of the schedule from a date
    the quote writes (15.02.2027, three months after "fällig am 15.11.2026"), never one off it (15.12.2026, a
    month after it); a quote without a date leaves the month to the reading
    (``test_fixed_date_stated_elsewhere_and_recurring_schedules_are_not_flagged``)."""
    page = ticket_page(FEE_TERMS, FEE_DUE)
    on = fee(type="fixed", date="2027-02-15", nature="payment")
    off = fee(type="fixed", date="2026-12-15", nature="payment")
    assert DATE_NOT_IN_QUOTE not in consistency_reasons(on, [page])
    assert DATE_NOT_IN_QUOTE in consistency_reasons(off, [page])
    monthly = fee(
        rule=Recurrence(interval=1, unit="months", day_of_month=15), type="fixed", date="2026-12-15"
    )
    assert DATE_NOT_IN_QUOTE not in consistency_reasons(monthly, [page])  # a month on, every month


def test_quarter_ends_one_may_cancel_by_are_no_due_days() -> None:
    """Notice dates on the quarter ends are no schedule of the 31st (no due wording)."""
    quote = "Der Vertrag ist zum 31.03., 30.06., 30.09. oder 31.12. kündbar; der Abschlag beträgt 300,00 €."
    reading = item(quote, money=300.0, type="fixed", date="2026-12-31", nature="payment").model_copy(
        update={"recurrence": Recurrence(interval=3, unit="months", day_of_month=31)}
    )
    [verified] = verify_extraction("doc_x", extraction([reading]), [ticket_page(quote)]).items
    assert DAY_OF_MONTH_NOT_IN_QUOTE in verified.reasons and verified.needs_check


QUARTER_ENDS = "Die Abschläge von 300,00 € sind am 31.03., 30.06., 30.09. und 31.12. fällig."


QUARTER_ENDS_STATE_THE_LAST_DAY_OF_THE_MONTH = [(31, "2026-12-31", True), (30, "2026-12-30", False)]


def test_quarter_ends_state_the_last_day_of_the_month() -> None:
    """Quarter ends confirm a reading of the 31st (each month's last day), and no longer the 30th, which
    two of them share (30.06., 30.09.): it would date March and December on the 30th."""

    def check(day: int, first: str, confirmed: bool) -> None:
        advance = item(QUARTER_ENDS, money=300.0, type="fixed", date=first, nature="payment").model_copy(
            update={"recurrence": Recurrence(interval=3, unit="months", day_of_month=day)}
        )
        [verified] = verify_extraction("doc_x", extraction([advance]), [ticket_page(QUARTER_ENDS)]).items
        assert verified.needs_check is not confirmed
        assert verified.reasons == (() if confirmed else (DAY_OF_MONTH_NOT_IN_QUOTE,))

    check_rows(QUARTER_ENDS_STATE_THE_LAST_DAY_OF_THE_MONTH, check)


def test_a_list_with_a_date_on_another_day_confirms_no_day() -> None:
    """A list of quarterly dates with one on another day (14.07. among the 15ths) states no schedule on the
    15th: the reading's 15th would be a day late in July, so it stays "Please check"."""
    quote = "Die Raten von 300,00 € sind jeweils am 15.01., 15.04., 14.07. und 15.10. fällig."
    reading = item(quote, money=300.0, type="fixed", date="2027-01-15", nature="payment").model_copy(
        update={"recurrence": EVERY_QUARTER_ON_15TH}
    )
    [verified] = verify_extraction("doc_x", extraction([reading]), [ticket_page(quote)]).items
    assert verified.reasons == (DAY_OF_MONTH_NOT_IN_QUOTE,) and verified.needs_check


def test_key_facts_contract_and_remedy_quotes_are_grounded() -> None:
    data = extraction(
        [],
        key_facts=[{"label": "Amount", "value": "49.99", "quote": "Bitte zahlen Sie 49,99 EUR"}],
        remedy={"type": "einspruch", "quote": "Das steht nirgends im Brief."},
        contract={"name": "c", "quotes": ["Der Einspruch ist innerhalb eines Monats"]},
    )
    result = verify_extraction("doc_x", data, [TEXT_PAGE])
    assert result.key_facts[0].evidence is not None and result.key_facts[0].evidence.grounding == "verified"
    assert result.contract_evidence[0].grounding == "verified"
    assert result.remedy_evidence is not None and result.remedy_evidence.grounding == "unverified"
    assert any("Rechtsbehelfsbelehrung" in warning for warning in result.warnings)


# --------------------------------------------------------------------------------------------------
# Compute & grading
# --------------------------------------------------------------------------------------------------


def verified_item(extracted: ExtractedItem, page: tuple[int, str, list[Any], str] = TEXT_PAGE) -> Any:
    return verify_extraction("doc_x", extraction([extracted]), [page]).items[0]


def test_grading_keeps_high_for_verified_consistent_items() -> None:
    receipt = ComputationReceipt(due_date="2026-10-15", confidence="high")
    graded = grade_receipt(receipt, verified_item(PAYMENT))
    assert graded.confidence == "high" and graded.warnings == []


def test_grading_lowers_for_model_read_and_unverified() -> None:
    receipt = ComputationReceipt(due_date="2026-10-15", confidence="high")
    photo = grade_receipt(receipt, verified_item(PAYMENT, TRANSCRIPT_PAGE))
    assert photo.confidence == "medium" and photo.warnings == [MODEL_READ_NOTE]
    lost = item("Nicht im Brief: 01.11.2026", type="fixed", date="2026-11-01")
    unverified = grade_receipt(receipt.model_copy(update={"confidence": "medium"}), verified_item(lost))
    assert unverified.confidence == "low"
    assert UNVERIFIED_NOTE in unverified.warnings


def test_ambiguous_dates_are_always_low() -> None:
    page = (1, "Please pay by 03/05/2027.", [], "text")
    ambiguous = item("Please pay by 03/05/2027.", type="fixed", date="2027-05-03")
    graded = grade_receipt(ComputationReceipt(due_date="2027-05-03"), verified_item(ambiguous, page))
    assert graded.confidence == "low"
    assert any("two ways" in warning for warning in graded.warnings)


def test_compute_item_sources() -> None:
    ctx = RuleContext(today=date(2026, 9, 25), document_date=date(2026, 9, 15), delivery_scope="ao")
    fixed = compute_item(verified_item(PAYMENT), ctx, postal_buffer_days=4)
    assert (fixed.due_date, fixed.source) == ("2026-10-15", "fixed")
    computed = compute_item(verified_item(OBJECTION), ctx, postal_buffer_days=4)
    assert (computed.due_date, computed.source) == ("2026-10-21", "computed")
    undated = compute_item(
        verified_item(item("Bitte zahlen Sie 49,99 EUR", kind="task")), ctx, postal_buffer_days=4
    )
    assert undated == ComputedDate(receipt=None, due_date=None, send_by=None, source="none")


def test_a_payment_made_in_person_is_stored_without_a_send_by_day() -> None:
    """The residence permit's 100 € fee, paid by girocard at the appointment, was
    stored with a bank transfer's send-by day ("transfer by 13 Oct"). Its words say it is paid on site
    (``pays_on_site``), so its date is computed without one; a transfer keeps its day."""
    ctx = RuleContext(today=date(2026, 9, 25), document_date=date(2026, 9, 15))
    on_site = PAYMENT.model_copy(
        update={"action": "Pay the €100 fee on site at the appointment by girocard."}
    )
    computed = compute_item(verified_item(on_site), for_item(ctx, on_site, None), postal_buffer_days=4)
    assert (computed.due_date, computed.send_by) == ("2026-10-15", None)
    assert computed.receipt is not None and "bgb_675s" not in computed.receipt.rule_ids
    transfer = PAYMENT.model_copy(update={"action": "Transfer 49,99 EUR to the account below."})
    kept = compute_item(verified_item(transfer), for_item(ctx, transfer, None), postal_buffer_days=4)
    assert (kept.due_date, kept.send_by) == ("2026-10-15", "2026-10-14")


def test_a_collected_or_incoming_payment_is_stored_without_a_send_by_day() -> None:
    """The Deutschlandticket's direct debit (due Thu 1 Oct) was stored with a bank
    transfer's send-by day, Wed 30 Sep, which the daily note then called its date. Nobody transfers money the
    sender collects or money that comes in (``is_collected_or_incoming``): the due day is the day."""
    ctx = RuleContext(today=date(2026, 9, 25), document_date=date(2026, 9, 15))
    debit = PAYMENT.model_copy(
        update={"title": "Monatliche Abbuchung Deutschlandticket", "action": "Keep €63 in your account."}
    )
    computed = compute_item(verified_item(debit), for_item(ctx, debit, None), postal_buffer_days=4)
    assert (computed.due_date, computed.send_by) == ("2026-10-15", None)
    assert computed.receipt is not None and "bgb_675s" not in computed.receipt.rule_ids
    incoming = PAYMENT.model_copy(update={"direction": "in", "title": "Salary"})
    paid_in = compute_item(verified_item(incoming), for_item(ctx, incoming, None), postal_buffer_days=4)
    assert (paid_in.due_date, paid_in.send_by) == ("2026-10-15", None)
    # a direct debit that failed is paid by transfer again: it keeps its day
    failed = debit.model_copy(update={"action": "Die Lastschrift wurde zurückgegeben: bitte überweisen."})
    kept = compute_item(verified_item(failed), for_item(ctx, failed, None), postal_buffer_days=4)
    assert kept.send_by == "2026-10-14"


def test_a_payment_by_standing_order_keeps_its_send_by_day() -> None:
    """The demo's €670 rent: "Adjust your standing order to the new total rent unless you use direct debit".
    The standing order is the person's own transfer (``ordnung.payments.asks_for_transfer``), so the rent
    keeps a transfer's send-by day; "direct debit" named as the alternative once made it collected, without
    one. A standing order the person is told to cancel, because the payee now collects, gets none."""
    ctx = RuleContext(today=date(2026, 9, 25), document_date=date(2026, 9, 15))
    rent = PAYMENT.model_copy(
        update={
            "title": "New monthly total rent €670",
            "action": "Adjust your standing order to the new total rent unless you use direct debit.",
        }
    )
    kept = compute_item(verified_item(rent), for_item(ctx, rent, None), postal_buffer_days=4)
    assert (kept.due_date, kept.send_by) == ("2026-10-15", "2026-10-14")
    collected = rent.model_copy(update={"action": "Cancel your standing order: the rent is now debited."})
    computed = compute_item(verified_item(collected), for_item(ctx, collected, None), postal_buffer_days=4)
    assert (computed.due_date, computed.send_by) == ("2026-10-15", None)


def test_rule_context_from_party_and_document(store: Store) -> None:
    party = store.add_party(name="Finanzamt", kind="tax_office", region="BY")
    document = store.add_document(
        sha256="d" * 64, filename="x", mime="application/pdf", file_path="x", received_date="2026-09-20"
    )
    ctx = rule_context(
        party, document, extraction([], document_date="2026-09-15"), date(2026, 9, 25), recipient_region="NW"
    )
    assert ctx.region == "BY" and ctx.recipient_region == "NW" and ctx.delivery_scope == "ao"
    assert ctx.document_date == date(2026, 9, 15)
    assert ctx.received_date == date(2026, 9, 20) and ctx.received_confirmed
    fallback = rule_context(
        None,
        document.model_copy(update={"received_date": None}),
        extraction([], sender={"name": "AOK", "kind": "health_insurer"}),
        date(2026, 9, 25),
    )
    assert fallback.delivery_scope == "sgbx" and fallback.region is None and not fallback.received_confirmed


def test_rule_context_marks_a_private_sender_but_not_an_unknown_one(store: Store) -> None:
    """A company's letter has no deemed delivery (the engine counts it from arrival); a party of kind
    ``other`` is the app's "don't know" and keeps the earliest plausible deemed delivery; a sender filed
    as an insurer whose remedy notice names a Widerspruch against a Bescheid is an authority's decision,
    an employer's letter naming the Kündigungsschutzklage is not."""
    document = store.add_document(sha256="f" * 64, filename="x", mime="application/pdf", file_path="x")
    company = store.add_party(name="Muster GmbH", kind="company")
    assert rule_context(company, document, extraction([]), date(2026, 9, 25)).private_sender is True
    unknown = store.add_party(name="Stadt Musterstadt")  # kind "other" by default
    assert rule_context(unknown, document, extraction([]), date(2026, 9, 25)).private_sender is False
    bescheid = {
        "type": "widerspruch",
        "quote": "Gegen diesen Bescheid kann innerhalb eines Monats nach Bekanntgabe Widerspruch erhoben werden.",
    }
    misfiled = rule_context(
        None,
        document,
        extraction([], sender={"name": "AOK Nordost", "kind": "insurer"}, remedy=bescheid),
        date(2026, 9, 25),
    )
    assert misfiled.private_sender is False and misfiled.delivery_scope == "sgbx"  # a statutory insurer
    muster = rule_context(
        None,
        document,
        extraction([], sender={"name": "Muster Versicherung", "kind": "insurer"}, remedy=bescheid),
        date(2026, 9, 25),
    )
    assert muster.private_sender is False and muster.delivery_scope is None
    dismissal = {
        "type": "klage",
        "quote": "Eine Kündigungsschutzklage muss innerhalb von drei Wochen nach Zugang erhoben werden.",
        "addressee": "Arbeitsgericht Berlin",
    }
    employer = rule_context(
        None,
        document,
        extraction([], sender={"name": "Land Berlin", "kind": "employer"}, remedy=dismissal),
        date(2026, 9, 25),
    )
    assert employer.private_sender is True and employer.delivery_scope is None


@pytest.mark.parametrize(
    ("kind", "quote"),
    [
        ("gym", "Sie können innerhalb von zwei Wochen nach Bekanntgabe der Preiserhöhung kündigen."),
        ("bank", "Bitte legen Sie uns Ihren Rentenbescheid innerhalb von zwei Wochen vor."),
    ],
)
def test_a_quote_naming_a_bescheid_never_brings_deemed_delivery_back(
    store: Store, kind: str, quote: str
) -> None:
    """A gym's "nach Bekanntgabe der Preiserhöhung", a bank asking for "Ihren
    Rentenbescheid". The item's quote may name an administrative act, but a private sender's period still
    runs from the day it arrived (Fri 16 Oct) — deemed delivery would give Sun 18 Oct — and the app keeps
    asking for that day while it is missing (``private_sender_arrival``)."""
    party = store.add_party(name="FitWell GmbH", kind=kind)
    spec = {
        "type": "relative",
        "amount": 2,
        "unit": "weeks",
        "anchor": "deemed_delivery",
        "nature": "notice",
        "text": "innerhalb von zwei Wochen",
    }
    extracted = item(quote, kind="deadline", **spec)
    page = (1, "Musterstadt, 01.10.2026\n" + quote, [], "text")
    for digit, received, due in (("1", "2026-10-02", "2026-10-16"), ("2", None, "2026-10-15")):
        document = store.add_document(
            sha256=digit * 64,
            filename="x",
            mime="application/pdf",
            file_path="x",
            received_date=received,
        )
        ctx = rule_context(
            party, document, extraction([extracted], document_date="2026-10-01"), date(2026, 10, 5)
        )
        computed = compute_item(verified_item(extracted, page), ctx, postal_buffer_days=4)
        assert computed.due_date == due and computed.receipt is not None
        assert "private_sender_arrival" in computed.receipt.rule_ids
        assert "posting_day" not in computed.receipt.rule_ids


@pytest.mark.parametrize(
    "words",
    ["innerhalb eines Monats nach Bekanntgabe dieses Bescheides", "innerhalb eines Monats"],
)
def test_a_late_arrival_of_a_letter_naming_a_bescheid_keeps_the_earlier_date(
    store: Store, words: str
) -> None:
    """A municipal office's Gebührenbescheid filed under a kind no public body goes by (a ``landlord``),
    without a remedy notice read. It counts from the day it arrived, but its sentence names the
    Bescheid — in the spec's words, or only in the item's quote around them — so an arrival after the day
    it would usually count as delivered does not make the date later: Mon 5 Oct, not Wed 14 Oct."""
    document = store.add_document(
        sha256="d" * 64, filename="x", mime="application/pdf", file_path="x", received_date="2026-09-14"
    )
    office = store.add_party(name="Stadt Musterstadt Wohnungsamt", kind="landlord")
    fee = item(
        "Die Gebühr ist innerhalb eines Monats nach Bekanntgabe dieses Bescheides zu zahlen.",
        type="relative",
        amount=1,
        unit="months",
        anchor="deemed_delivery",
        delivery_rule="de_admin_post",
        nature="payment",
        text=words,
    )
    page = (1, "Musterstadt, 01.09.2026\n" + fee.quote, [], "text")
    ctx = rule_context(
        office,
        document,
        extraction([fee], document_date="2026-09-01"),
        date(2026, 9, 26),
        recipient_region="NW",
    )
    assert ctx.private_sender is True and ctx.sender_kind == "landlord" and ctx.region is None
    computed = compute_item(verified_item(fee, page), ctx, postal_buffer_days=4)
    assert computed.due_date == "2026-10-05" and computed.receipt is not None
    assert "private_sender_late_arrival" in computed.receipt.rule_ids
    assert "posting_day" not in computed.receipt.rule_ids and computed.receipt.confidence == "medium"
    # a sentence without one runs from the day it arrived, however late (§ 130 BGB)
    firm = item(
        "Bitte zahlen Sie innerhalb eines Monats.",
        **{**fee.date.model_dump(), "text": "innerhalb eines Monats"},
    )
    firm_page = (1, "Musterstadt, 01.09.2026\n" + firm.quote, [], "text")
    private = compute_item(verified_item(firm, firm_page), ctx, postal_buffer_days=4)
    assert private.due_date == "2026-10-14" and private.receipt is not None
    assert "private_sender_arrival" in private.receipt.rule_ids


def test_rule_context_recognises_social_law_senders_filed_as_authority(store: Store) -> None:
    """In the benchmark, job centres and pension insurers are read as a plain ``authority``, which
    applied the VwVfG (and a Land's 3-day rule) instead of § 37 SGB X."""
    document = store.add_document(sha256="e" * 64, filename="x", mime="application/pdf", file_path="x")
    jobcenter = store.add_party(name="Jobcenter Beispielkreis", kind="authority")
    ctx = rule_context(jobcenter, document, extraction([]), date(2026, 5, 1))
    assert ctx.delivery_scope == "sgbx"
    by_remedy = rule_context(
        None,
        document,
        extraction(
            [],
            sender={"name": "Kreis Beispiel", "kind": "authority"},
            remedy={
                "type": "widerspruch",
                "quote": "Gegen die Entscheidung des Widerspruchs ist Klage beim Sozialgericht möglich.",
            },
        ),
        date(2026, 5, 1),
    )
    assert by_remedy.delivery_scope == "sgbx"
    child_benefit = rule_context(
        None,
        document,
        extraction(
            [], sender={"name": "Familienkasse Nord", "kind": "authority"}, remedy={"type": "einspruch"}
        ),
        date(2026, 5, 1),
    )
    assert child_benefit.delivery_scope == "ao"
    assert remedy_text(None) == ""
    assert (
        remedy_text(Remedy(type="widerspruch", addressee="Jobcenter", period_text="ein Monat"))
        == "Jobcenter ein Monat"
    )


def test_rule_context_marks_a_courts_letter_whatever_kind_it_was_filed_as(store: Store) -> None:
    """A court's letter never gets an authority's delivery fiction, even when it isn't filed as a court
    order (the policy missed it, or it is another kind of court letter); a labour court's orders give one
    week."""
    document = store.add_document(sha256="f" * 64, filename="x", mime="application/pdf", file_path="x")
    court = rule_context(
        None,
        document,
        extraction([], sender={"name": "AG Coburg – Mahngericht", "kind": "authority"}),
        date(2026, 9, 25),
    )
    assert court.court and not court.labour_court and court.letter_kind != "court_payment_order"
    labour = store.add_party(name="Arbeitsgericht Berlin", kind="authority")
    assert rule_context(labour, document, extraction([]), date(2026, 9, 25)).labour_court
    bailiff = rule_context(
        None,
        document,
        extraction([], sender={"name": "Gerichtsvollzieher beim Amtsgericht Köln", "kind": "authority"}),
        date(2026, 9, 25),
    )
    assert not bailiff.court


def _notice(quote: str, end: str) -> DocumentExtraction:
    return extraction([], change={"type": "termination_by_provider", "effective_date": end, "quote": quote})


def test_a_dismissal_without_notice_period_ends_the_job_on_arrival() -> None:
    """The words "außerordentlich fristlos, hilfsweise fristgerecht zum 31.12.2026" counted the
    § 38 SGB III registration from the end given in the alternative (Wed 30 Sep, high) — the job ends when a
    notice without notice period arrives, so the three days count from then (Mon 28 Sep)."""
    from ordnung.ingest.plan import law_deadlines
    from ordnung.rules import compute_due

    quote = "Hiermit kündigen wir das Arbeitsverhältnis außerordentlich fristlos, hilfsweise fristgerecht zum 31.12.2026."
    reading = extraction(
        [],
        document_date="2026-09-24",
        sender={"name": "Muster GmbH", "kind": "employer"},
        change={"type": "termination_by_provider", "effective_date": "2026-12-31", "quote": quote},
    ).model_copy(update={"kind": "employment"})
    document = Document(
        id="doc_x", sha256="a" * 64, filename="x.pdf", mime="application/pdf", file_path="x",
        received_date="2026-09-25", doc_date="2026-09-24", created_at="2026-09-25T00:00:00",
        updated_at="2026-09-25T00:00:00",
    )  # fmt: skip
    ctx = rule_context(None, document, reading, date(2026, 9, 26), pages=[(1, quote, [], "text")])
    assert ctx.letter_kind == "dismissal" and ctx.ends_on_arrival
    dates = {
        entry.rule_id: compute_due(entry.spec, ctx).due_date
        for entry in law_deadlines("dismissal", reading, ctx)
    }
    assert dates == {"kschg_4": "2026-10-16", "sgb3_38": "2026-09-28"}
    ordinary = reading.model_copy(
        update={
            "change": reading.change.model_copy(update={"quote": "Wir kündigen fristgerecht zum 31.12.2026."})
        }
    )
    assert not rule_context(None, document, ordinary, date(2026, 9, 26)).ends_on_arrival
    # only a dismissal: a landlord's notice without notice period keeps its end (the objection counts from it)
    notice = reading.model_copy(update={"kind": "rent_lease", "sender": None})
    assert not rule_context(None, document, notice, date(2026, 9, 26)).ends_on_arrival


def test_a_notice_too_short_for_its_period_counts_its_objection_from_the_earliest_end() -> None:
    """A notice dated 25 Aug "zum 31.10.2026" that arrived on 28 Aug can end the
    tenancy on 30 Nov at the earliest (§ 573c Abs. 1 BGB): the law's objection counts back from that end."""
    from ordnung.ingest.plan import law_deadlines

    quote = "Hiermit kündigen wir das Mietverhältnis zum 31.10.2026."
    reading = extraction(
        [],
        document_date="2026-08-25",
        change={"type": "termination_by_provider", "effective_date": "2026-10-31", "quote": quote},
    ).model_copy(update={"kind": "rent_lease"})
    ctx = RuleContext(
        today=date(2026, 9, 2),
        document_date=date(2026, 8, 25),
        received_date=date(2026, 8, 28),
        received_confirmed=True,
        end_date=date(2026, 10, 31),
    )
    [objection] = law_deadlines("landlord_notice", reading, ctx)
    assert objection.spec.legal_basis == "§ 574b Abs. 2, § 573c Abs. 1 BGB"
    early = RuleContext(today=date(2026, 8, 5), document_date=date(2026, 8, 3), end_date=date(2026, 10, 31))
    [stated] = law_deadlines("landlord_notice", reading, early)
    assert stated.spec.anchor_date == "2026-10-31"


#: A dismissal dated Wed 18 Nov 2026 whose page writes, beside the letter's date, the day it was handed over in a
#: way the delivery-day finder doesn't read as one.
_HANDED_OVER = "Musterstadt, 18.11.2026\nHiermit kündigen wir das Arbeitsverhältnis zum 31.03.2027.\nPersonalbüro, 20.11.2026"


def _dismissal_reading(**fields: Any) -> DocumentExtraction:
    base: dict[str, Any] = {
        "document_date": "2026-11-18",
        "sender": {"name": "Muster GmbH", "kind": "employer"},
        "change": {
            "type": "termination_by_provider",
            "effective_date": "2027-03-31",
            "quote": "Hiermit kündigen wir das Arbeitsverhältnis zum 31.03.2027.",
        },
    }
    title = fields.pop("title", "Kündigung")
    return extraction([], **(base | fields)).model_copy(update={"kind": "employment", "title": title})


def _dismissal_context(reading: DocumentExtraction, text: str = _HANDED_OVER) -> RuleContext:
    document = Document(
        id="doc_x", sha256="a" * 64, filename="x.pdf", mime="application/pdf", file_path="x",
        doc_date="2026-11-18", created_at="2026-11-20T00:00:00", updated_at="2026-11-20T00:00:00",
    )  # fmt: skip
    return rule_context(None, document, reading, date(2026, 11, 25), pages=[(1, text, [], "text")])


def test_the_law_s_deadlines_count_from_a_delivery_day_the_reading_names_when_the_letter_writes_it() -> None:
    """The dismissal's three weeks count from its arrival: code finds no delivery day on the page (the line has two
    dates), but the reading names one (a key fact) that the letter writes beside a word for delivering it, in the
    span after its date — the law's deadlines count from it, as if the letter stated it. One the letter doesn't
    write is the model's alone, and one it writes only for something else too: the letter's date stays."""
    from ordnung.ingest.plan import law_deadlines
    from ordnung.rules import compute_due

    handed = f"{_HANDED_OVER}\nDie Kündigung vom 18.11.2026 wurde Ihnen am 20.11.2026 durch Boten überbracht."
    fact = {
        "label": "Zugang der Kündigung",
        "value": "20.11.2026",
        "quote": "am 20.11.2026 durch Boten überbracht",
    }
    reading = _dismissal_reading(key_facts=[fact])
    ctx = _dismissal_context(reading, handed)
    assert ctx.delivery_days == ()
    derived = law_deadlines("dismissal", reading, ctx)
    assert {entry.rule_id: entry.spec.anchor_date for entry in derived} == {
        "kschg_4": "2026-11-20",
        "sgb3_38": "2026-11-20",
    }
    [action, _] = derived
    receipt = compute_due(action.spec, ctx)
    assert receipt.due_date == "2026-12-11" and receipt.confidence == "medium"  # a court action: never high
    unwritten = _dismissal_context(reading, _HANDED_OVER.replace("20.11.2026", ""))
    [action, _] = law_deadlines("dismissal", reading, unwritten)
    assert action.spec.anchor_date is None
    assert (
        compute_due(action.spec, unwritten).confidence == "low"
    )  # from the letter's date, asking for the day
    # written only beside the office's name, or as the day the papers come: no delivery day of the letter's
    for page in (_HANDED_OVER, f"{_HANDED_OVER}\nIhre Arbeitspapiere erhalten Sie am 20.11.2026 per Post."):
        [action, _] = law_deadlines("dismissal", reading, _dismissal_context(reading, page))
        assert action.spec.anchor_date is None


def test_a_delivery_day_the_letter_states_wins_over_the_reading_s() -> None:
    from ordnung.ingest.plan import law_deadlines

    fact = {"label": "Zugestellt", "value": "20.11.2026", "quote": "x"}
    reading = _dismissal_reading(key_facts=[fact])
    stated = _dismissal_context(reading, f"{_HANDED_OVER}\nPersönlich übergeben am 19.11.2026")
    assert stated.delivery_days == (date(2026, 11, 19),)
    # the engine counts from the stated day itself: nothing is written into the deadline
    assert all(entry.spec.anchor_date is None for entry in law_deadlines("dismissal", reading, stated))


def test_the_days_a_reading_gives_for_the_letter_s_arrival() -> None:
    from ordnung.ingest.plan import reading_delivery_days

    receipt = item("binnen drei Wochen nach Zugang", kind="deadline", type="relative", anchor="receipt",
                   anchor_date="2026-11-20", amount=3, unit="weeks", nature="objection")  # fmt: skip
    posted = item("Zur Post gegeben am 19.11.2026", kind="deadline", type="relative", anchor="deemed_delivery",
                  anchor_date="2026-11-19", amount=1, unit="months", nature="objection")  # fmt: skip
    facts = [
        {"label": "Zustellung", "value": "am 21.11.2026", "quote": "x"},
        {"label": "Persönlich übergeben", "value": "20.11.2026", "quote": "x"},
        {"label": "Zugang zum Portal", "value": "01.12.2026", "quote": "x"},  # access, no delivery
        # another thing's delivery, or a bare word that may be anything's
        {"label": "Delivery of employment reference and papers", "value": "10.12.2026", "quote": "x"},
        {"label": "Zustellung des Arbeitszeugnisses", "value": "10.12.2026", "quote": "x"},
        {"label": "Zugang", "value": "11.12.2026", "quote": "x"},
        {"label": "Eingang", "value": "22.11.2026", "quote": "x"},  # a stamp, whose can't be told
        {"label": "Zugestellt", "value": "20.11.2026 oder 23.11.2026", "quote": "x"},  # two days: none
    ]
    reading = extraction([receipt, posted, item("x")], key_facts=facts)
    assert reading_delivery_days(reading) == (date(2026, 11, 20), date(2026, 11, 21))


def test_the_law_adds_the_deadlines_of_letters_the_reading_shows() -> None:
    """An Änderungskündigung brings the reservation (§ 2 KSchG); a fixed-term job's end the claim against the fixed
    term (§ 17 TzBfG); a probate court's letter to an heir the renunciation (§ 1944 BGB) — a deadline the letter
    already gives itself (computed under the same rule) is not filed twice."""
    from ordnung.ingest.plan import OwnDate, law_dates, law_deadlines
    from ordnung.rules import compute_due

    change = _dismissal_reading(title="Änderungskündigung")
    ctx = _dismissal_context(change)
    derived = law_deadlines("dismissal", change, ctx)
    assert [entry.rule_id for entry in derived] == ["kschg_4", "kschg_2", "sgb3_38"]
    own = DateSpec(type="relative", anchor="receipt", amount=3, unit="weeks", nature="declaration",
                   legal_basis="§ 2 KSchG", text="Annahme unter Vorbehalt")  # fmt: skip
    mine = compute_due(own, ctx)
    laws = law_dates(derived, [OwnDate(own, mine.rule_ids, mine.due_date)], ctx, [], postal_buffer_days=3)
    assert {law.entry.rule_id: law.wanted for law in laws} == {
        "kschg_4": True,
        "kschg_2": False,
        "sgb3_38": True,
    }

    sentence = "Ihr befristeter Arbeitsvertrag endet am 31.03.2027 und wird nicht verlängert."
    fixed = _dismissal_reading(
        title="Ende Ihres befristeten Arbeitsvertrags",
        change={"type": "other", "effective_date": "2027-03-31", "quote": sentence},
    )
    [claim] = law_deadlines("employment", fixed, _dismissal_context(fixed, f"18.11.2026\n{sentence}"))
    assert (claim.rule_id, claim.spec.anchor_date) == ("tzbfg_17", "2027-03-31")

    probate = extraction(
        [],
        document_date="2026-11-18",
        sender={"name": "Amtsgericht Musterstadt – Nachlassgericht –", "kind": "authority"},
    ).model_copy(update={"summary": "Testamentseröffnung: Sie sind als Erbin berufen."})
    [renounce] = law_deadlines("authority_letter", probate, _dismissal_context(probate, "18.11.2026"))
    assert renounce.rule_id == "bgb_1944"


def test_the_end_a_termination_announces_is_grounded_like_an_items_date() -> None:
    quote = "hiermit kündigen wir das Mietverhältnis fristgerecht zum 31.03.2027."
    page = (1, f"Hausverwaltung\nMietende: 31.03.2027\n{quote}", [], "text")
    assert end_date_grounding(_notice(quote, "2027-03-31"), [page]) == "quote"
    assert end_date_grounding(_notice(quote, "2027-05-31"), [page]) == "none"  # misread
    plain = "hiermit kündigen wir das Mietverhältnis fristgerecht."
    heading = (1, f"Mietende: 31.03.2027\n{plain}", [], "text")
    assert end_date_grounding(_notice(plain, "2027-03-31"), [heading]) == "letter"
    # a notice "zum nächstmöglichen Zeitpunkt" states no end, whatever the reading's day: nothing to ground
    vague = "hiermit kündigen wir das Mietverhältnis fristgerecht zum nächstmöglichen Zeitpunkt."
    assert routing.termination_end(_notice(vague, "2027-03-31")) is None
    assert (
        end_date_grounding(_notice(vague, "2027-03-31"), [(1, f"Mietende: 31.03.2027\n{vague}", [], "text")])
        == "quote"
    )
    # a quote that states the end but isn't on the page: only the page counts
    assert (
        end_date_grounding(_notice(quote, "2027-03-31"), [(1, "Mietende: 31.03.2027", [], "text")])
        == "letter"
    )
    assert end_date_grounding(_notice(quote, "2027-03-31"), []) == "none"  # no letter text to check
    assert end_date_grounding(extraction([]), []) == "quote"  # no end: nothing to ground


def test_an_aenderungskuendigung_ends_the_day_before_its_new_terms_apply() -> None:
    """Read as a change of terms, an Änderungskündigung's effective date is the first day of the new terms: the old
    ones end the day before (§ 38 SGB III counts three months back from that end), and that end is written where the
    effective date is."""
    quote = "Änderungskündigung: Ab dem 01.02.2027 gelten neue Arbeitsbedingungen."
    change = _dismissal_reading(title="Änderungskündigung").model_copy(
        update={"change": ExtractedChange(type="terms_change", effective_date="2027-02-01", quote=quote)}
    )
    ctx = _dismissal_context(change, f"Musterstadt, 18.11.2026\n{quote}")
    assert ctx.end_date == date(2027, 1, 31) and ctx.end_date_grounding == "quote"


def test_a_rule_to_do_needs_checking_only_when_its_end_date_isnt_written(store: Store) -> None:
    document = store.add_document(sha256="e" * 64, filename="x", mime="application/pdf", file_path="x")
    fields: dict[str, Any] = {
        "kind": "deadline",
        "title": "Decide whether to object",
        "due_date": "2027-01-29",
        "origin": "rule",
        "grounding": "model_read",
    }
    plain = store.add_item(doc_id=document.id, **fields)
    assert not needs_check(plain)  # the law's date: nothing quoted, nothing to check
    unwritten = Evidence(doc_id=document.id, quote="zum 31.03.2027", value_consistent=False)
    flagged = store.add_item(doc_id=document.id, evidence=[unwritten], **fields)
    assert needs_check(flagged)
    confirmed = store.update_item(flagged.id, grounding="user")
    assert not needs_check(confirmed)


def test_the_to_do_code_files_for_an_incomplete_reading_needs_checking_dated_or_not(store: Store) -> None:
    """``ingest/gaps/``: an incomplete reading's to-do keeps the letter "Please check" until the person acts on
    it, even without a date; any other undated to-do of a reading still never does."""
    document = store.add_document(sha256="e" * 64, filename="x", mime="application/pdf", file_path="x")
    unfound = Evidence(doc_id=document.id, quote="", grounding="unverified", value_consistent=False)
    fields: dict[str, Any] = {"kind": "task", "title": "Read this letter yourself", "evidence": [unfound]}
    check = store.add_item(doc_id=document.id, slot_key=CHECK_SLOT, **fields)
    assert check.due_date is None and needs_check(check)
    assert not needs_check(store.update_item(check.id, grounding="user"))  # confirmed
    for status in ("done", "dismissed"):
        assert not needs_check(store.update_item(check.id, grounding="unverified", status=status))
    ordinary = store.add_item(doc_id=document.id, slot_key="a" * 40, **fields)
    assert not needs_check(ordinary)


def test_verifying_without_the_reading_check_adds_nothing() -> None:
    """Only the pipeline and the benchmark ask for the reading check (``check_reading``): an empty reading of a
    letter with a notice on how to object gets no to-do of its own here."""
    empty = DocumentExtraction(kind="other", title="Letter", summary="s", explanation="e")
    assert verify_extraction("doc_x", empty, [TEXT_PAGE]).items == []
    assert verify_extraction("doc_x", empty, [TEXT_PAGE]).warnings == []
    [check] = verify_extraction("doc_x", empty, [TEXT_PAGE], check_reading=True).items
    assert check.slot_key == CHECK_SLOT and check.needs_check


def test_remedy_warnings_and_payment_details() -> None:
    assert remedy_warnings(Remedy(type="klage"))[0].startswith(
        "This decision can only be challenged in court"
    )
    assert "one-year" in remedy_warnings(Remedy(type="unclear"))[0]
    assert remedy_warnings(Remedy(type="einspruch")) == remedy_warnings(None) == []
    details = payment_details(PaymentDetails(iban="de89 3704 0044 0532 0130 00"))
    assert details is not None and details.iban == "DE89370400440532013000" and details.iban_valid


def test_a_misread_iban_is_taken_from_the_page() -> None:
    """In the demo, the model read "DE05 1234 5600 0004 4556 60" as DE05123456000044556660 (one zero
    too many), which failed the checksum and raised a false "misprinted IBAN" warning."""
    page = "Bankverbindung: Musterbank, IBAN DE05 1234 5600 0004 4556 60 · BIC MUSKDEM1XXX"
    fixed = payment_details(PaymentDetails(iban="DE05123456000044556660"), page)
    assert fixed is not None and fixed.iban == "DE05123456000004455660" and fixed.iban_valid
    # a page that really prints a broken IBAN stays flagged
    broken = payment_details(
        PaymentDetails(iban="DE05123456000044556660"), "IBAN DE05 1234 5600 0044 5566 60"
    )
    assert broken is not None and broken.iban == "DE05123456000044556660" and broken.iban_valid is False
    # an unrelated IBAN on the page is never swapped in
    other = payment_details(PaymentDetails(iban="DE05123456000044556660"), "IBAN DE89 3704 0044 0532 0130 00")
    assert other is not None and other.iban == "DE05123456000044556660" and not other.iban_valid


#: The demo fitness contract's reading: a false checksum claim about a valid IBAN.
FALSE_CLAIM = (
    "The studio's stated bank account IBAN (DE05 1234 6700 0029 9001 50) does not pass the standard IBAN "
    "checksum, and several details in this document (names, addresses) look like generic placeholder/sample "
    "data, so verify the account before relying on it."
)
VALID = PaymentDetails(iban="DE89370400440532013000", iban_valid=True)
BROKEN = PaymentDetails(iban="DE89370400440532013001", iban_valid=False)


def test_a_checksum_claim_the_check_contradicts_is_not_stored() -> None:
    """Code checks the IBAN's digits (ADR 0002); the model's claim about them is squared with
    that check when the letter is read, sentence by sentence."""
    assert square_iban_claims([FALSE_CLAIM, "Payment is due monthly."], VALID) == ["Payment is due monthly."]
    mixed = "The IBAN fails its checksum. The contract renews automatically."
    assert square_iban_claims([mixed], VALID) == ["The contract renews automatically."]
    # a claim that agrees with the check stays, in German too
    agrees = "The IBAN's check digits are valid, but the payee differs from the sender."
    assert square_iban_claims([agrees], VALID) == [agrees]
    german = "Die Prüfziffer der IBAN ist ungültig."
    assert square_iban_claims([german], VALID) == []
    # warnings about something else are kept as read
    other = "The IBAN belongs to a bank in Lithuania, not Germany."
    assert square_iban_claims([other], VALID) == [other]


def test_a_failing_iban_is_said_in_ordnungs_words_once() -> None:
    claims = ["The IBAN does not pass its checksum.", "IBAN checksum wrong — maybe a typo. Pay soon."]
    squared = square_iban_claims(claims, BROKEN)
    assert squared[0] == "Pay soon."
    assert squared[1:] == [invalid_iban_message(BROKEN.iban or "")]
    assert "valid" in squared[1] and "IBAN" in squared[1]
    # a positive claim about a failing IBAN is wrong too
    assert square_iban_claims(["The IBAN's checksum is fine."], BROKEN) == [
        invalid_iban_message("DE89370400440532013001")
    ]


def test_without_an_iban_the_warnings_stay_as_read() -> None:
    assert square_iban_claims([FALSE_CLAIM], None) == [FALSE_CLAIM]
    assert square_iban_claims([FALSE_CLAIM], PaymentDetails(iban=None)) == [FALSE_CLAIM]
    assert square_iban_claims([FALSE_CLAIM], PaymentDetails(iban="DE89370400440532013000")) == [FALSE_CLAIM]


# --------------------------------------------------------------------------------------------------
# Writing items
# --------------------------------------------------------------------------------------------------


def add_doc(store: Store) -> Document:
    return store.add_document(sha256="e" * 64, filename="bill.pdf", mime="application/pdf", file_path="b.pdf")


def write(
    store: Store, doc_id: str, items: list[ExtractedItem], pages: Sequence[PageInput] = (TEXT_PAGE,)
) -> list[Item]:
    data = extraction(items)
    verification = verify_extraction(doc_id, data, pages)
    ctx = RuleContext(today=date(2026, 9, 25), document_date=date(2026, 9, 15))
    computed = [compute_item(v, ctx, postal_buffer_days=4) for v in verification.items]
    return write_items(
        store,
        doc_id,
        verification,
        computed,
        data,
        LinkResult(),
        today=ctx.today,
        ctx=ctx,
        postal_buffer_days=4,
    )


def test_write_items_upserts_by_slot_and_keeps_user_edits(store: Store) -> None:
    document = add_doc(store)
    payment, objection = write(store, document.id, [PAYMENT, OBJECTION])
    assert payment.evidence == [Evidence.model_validate(payment.evidence[0].model_dump())]
    assert payment.due_date_source == "fixed" and objection.due_date_source == "computed"
    store.update_item(objection.id, title="My own title", user_modified=True)
    store.update_item(payment.id, status="done")

    changed = PAYMENT.model_copy(update={"title": "Pay the bill"})
    rewritten = write(store, document.id, [changed])
    assert rewritten[0].id == payment.id
    assert rewritten[0].title == "Pay the bill"
    assert rewritten[0].status == "done"  # the person's status is never reset
    kept = store.get_item(objection.id)
    assert kept is not None and kept.title == "My own title"

    write(store, document.id, [])  # the edited and the paid to-do stay; nothing else was read
    assert {i.id for i in store.list_items(doc_id=document.id)} == {objection.id, payment.id}


def test_a_due_day_grounded_elsewhere_is_stored_as_the_to_dos_evidence(store: Store) -> None:
    """The to-do keeps its own sentence first and the one stating its day after it; neither needs a check."""
    document = add_doc(store)
    page = ticket_page(TICKET_PRICE, TICKET_DEBIT, TICKET_NOTICE)
    [stored] = write(store, document.id, [ticket()], [page])
    assert [e.quote for e in stored.evidence] == [TICKET_PRICE, " ".join(TICKET_DEBIT.split())]
    assert [e.grounding for e in stored.evidence] == ["verified", "verified"]
    assert all(e.value_consistent for e in stored.evidence) and stored.evidence[1].boxes
    assert stored.grounding == "verified" and not needs_check(stored)
    [unstated] = write(store, add_doc_named(store, "other.pdf").id, [ticket()], [ticket_page(TICKET_PRICE)])
    assert len(unstated.evidence) == 1 and needs_check(unstated)


def add_doc_named(store: Store, filename: str) -> Document:
    return store.add_document(sha256="f" * 64, filename=filename, mime="application/pdf", file_path=filename)


def test_a_to_do_the_person_acted_on_moves_to_a_reworded_reading(store: Store) -> None:
    """Reading the letter again with the sentence quoted differently must not bring back a paid bill."""
    document = add_doc(store)
    [payment] = write(store, document.id, [PAYMENT])
    store.update_item(payment.id, status="done")

    reworded = PAYMENT.model_copy(update={"quote": "Wir bitten Sie, 49,99 EUR bis zum 15.10.2026 zu zahlen."})
    fee = PAYMENT.model_copy(update={"quote": "Bitte zahlen Sie 5,00 EUR bis zum 15.10.2026.", "amount": 5.0})
    [again, new_fee] = write(store, document.id, [reworded, fee])
    assert again.id == payment.id and again.status == "done"  # same obligation: still paid
    assert new_fee.id != payment.id and new_fee.status == "open"  # another amount: a new to-do
    assert len(store.list_items(doc_id=document.id)) == 2


def test_a_recurring_to_do_moves_to_a_reading_that_corrects_its_amount(store: Store) -> None:
    """Two advance payments of one schedule (monthly from 15 Oct); electricity is paid ahead to
    December. Read again with both sentences quoted differently and electricity's amount corrected:
    each keeps its own to-do (a reading with the stored amount is matched first), and the corrected
    one keeps its paid-ahead occurrence (recurrence.py, point 6)."""
    monthly = {"type": "fixed", "date": "2026-10-15", "nature": "payment"}
    power = item("Abschlag Strom: 50,00 EUR monatlich ab 15.10.2026", money=50.0, **monthly)
    gas = item("Abschlag Gas: 30,00 EUR monatlich ab 15.10.2026", money=30.0, **monthly)
    power, gas = (reading.model_copy(update={"recurrence": Recurrence()}) for reading in (power, gas))
    document = add_doc(store)
    stored_power, stored_gas = write(store, document.id, [power, gas])
    store.update_item(stored_power.id, due_date="2026-12-15")  # paid ahead

    corrected = power.model_copy(
        update={"quote": "Strom: monatlich 55,00 EUR ab dem 15.10.2026", "amount": 55.0}
    )
    reworded = gas.model_copy(update={"quote": "Gas: monatlich 30,00 EUR ab dem 15.10.2026"})
    again_power, again_gas = write(store, document.id, [corrected, reworded])
    assert (again_power.id, again_power.amount, again_power.due_date) == (stored_power.id, 55.0, "2026-12-15")
    assert (again_gas.id, again_gas.due_date) == (stored_gas.id, "2026-10-15")
    assert len(store.list_items(doc_id=document.id)) == 2


def test_a_new_rent_dated_by_its_working_day_starts_when_the_law_allows_with_its_note(store: Store) -> None:
    """recurrence.py point 8 when the letter is read: a rent increase's new rent "ab dem 01.11.2026", paid by
    the 3rd working day (read with its working day, which its quote names), in a request of
    24 Sep. Its first rent is December's (Thu 3 Dec: § 558b Abs. 1 BGB allows no earlier month), and dated by
    its working day it is still only owed once the person agrees (the note and its rule stay)."""
    from ordnung.ingest.pipeline import compute_dates

    quote = "Neue monatliche Miete 670,00 EUR ab dem 01.11.2026, zahlbar bis zum 3. Werktag."
    reading = item(
        quote, money=670.0, type="fixed", date="2026-11-01", nature="payment", text="ab dem 01.11.2026"
    )
    new_rent = reading.model_copy(update={"recurrence": Recurrence(working_day=3)})
    change = ExtractedChange(type="price_increase", old_amount=640.0, new_amount=670.0)
    data = DocumentExtraction(
        kind="rent_lease",
        title="Rent increase",
        summary="s",
        explanation="e",
        items=[new_rent],
        change=change,
    )
    document = add_doc(store)
    verification = verify_extraction(document.id, data, [(1, quote, [], "text")])
    ctx = RuleContext(today=date(2026, 9, 29), document_date=date(2026, 9, 24), letter_kind="rent_increase")
    note = rent_increase_note("rent_increase", data)
    computed = compute_dates(verification.items, ctx, postal_buffer_days=4, note=note)
    [written] = write_items(
        store,
        document.id,
        verification,
        computed,
        data,
        LinkResult(),
        today=ctx.today,
        ctx=ctx,
        postal_buffer_days=4,
    )
    assert written.due_date == "2026-12-03" and written.computation is not None
    assert RENT_INCREASE_PAYMENT_WARNING in written.computation.warnings
    assert "bgb_558b" in written.computation.rule_ids


def test_activity_message() -> None:
    now = "2026-09-25T10:00:00Z"
    items = [
        Item(id=f"itm_{n}", kind=kind, title="t", created_at=now, updated_at=now)
        for n, kind in enumerate(["payment", "deadline", "deadline"])
    ]
    assert (
        activity_message("Tax", items, "Finanzamt")
        == "Read “Tax” · 2 deadlines, 1 payment · linked to Finanzamt"
    )
    assert activity_message("Note", [], None) == "Read “Note” · no dates"


def test_rule_context_carries_the_person_s_country_and_only_a_chosen_region(store: Store) -> None:
    """Letters honour ``Profile.country`` like contracts do, and the default region
    of a profile that never chose one is not "known" (it would move payments on the wrong holidays)."""
    document = store.add_document(sha256="e" * 64, filename="x", mime="application/pdf", file_path="x")
    ctx = rule_context(None, document, extraction([]), date(2026, 9, 25), country="AT")
    assert ctx.country == "AT" and ctx.recipient_region is None
    assert Profile().known_region is None
    assert Profile(region="BY", onboarded=True).known_region == "BY"


# --------------------------------------------------------------------------------------------------
# regressions from the recorded demo: values stated elsewhere in the letter are not "please check"
# --------------------------------------------------------------------------------------------------


def test_amount_stated_elsewhere_in_the_letter_is_not_flagged() -> None:
    from ordnung.ingest.plan import verify_extraction
    from ordnung.models import DateSpec, DocumentExtraction, ExtractedItem

    page = (
        1,
        "Rechnungsbetrag 89,99 €\nZahlbar innerhalb von 14 Tagen nach Rechnungsdatum ohne Abzug.",
        [],
        "text",
    )
    item = ExtractedItem(
        kind="payment",
        title="Pay the invoice",
        date=DateSpec(type="relative", anchor="document_date", amount=14, unit="days", nature="payment"),
        amount=89.99,
        quote="Zahlbar innerhalb von 14 Tagen nach Rechnungsdatum ohne Abzug.",
    )
    extraction = DocumentExtraction(
        kind="invoice", title="Invoice", summary="s", explanation="e", items=[item]
    )
    verification = verify_extraction("doc_x", extraction, [page])
    assert not verification.needs_review
    assert verification.items[0].evidence.value_consistent


def test_amount_missing_from_the_whole_letter_is_still_flagged() -> None:
    from ordnung.ingest.plan import verify_extraction
    from ordnung.models import DateSpec, DocumentExtraction, ExtractedItem

    page = (1, "Zahlbar innerhalb von 14 Tagen nach Rechnungsdatum.", [], "text")
    item = ExtractedItem(
        kind="payment",
        title="Pay",
        date=DateSpec(type="relative", anchor="document_date", amount=14, unit="days", nature="payment"),
        amount=120.0,
        quote="Zahlbar innerhalb von 14 Tagen nach Rechnungsdatum.",
    )
    extraction = DocumentExtraction(
        kind="invoice", title="Invoice", summary="s", explanation="e", items=[item]
    )
    assert verify_extraction("doc_x", extraction, [page]).needs_review


def test_fixed_date_stated_elsewhere_and_recurring_schedules_are_not_flagged() -> None:
    from ordnung.ingest.plan import verify_extraction
    from ordnung.models import DateSpec, DocumentExtraction, ExtractedItem, Recurrence

    text = "Termin: Mittwoch, 14.10.2026, 10:30 Uhr\nDie Gebühr in Höhe von 100,00 € zahlen Sie vor Ort.\nAbbuchung zum Monatsanfang."
    page = (1, text, [], "text")
    fee = ExtractedItem(
        kind="payment",
        title="Fee",
        date=DateSpec(type="fixed", date="2026-10-14", nature="payment"),
        amount=100.0,
        quote="Die Gebühr in Höhe von 100,00 € zahlen Sie vor Ort.",
    )
    monthly = ExtractedItem(
        kind="payment",
        title="Monthly ticket",
        date=DateSpec(type="fixed", date="2026-10-01", nature="payment"),
        recurrence=Recurrence(interval=1, unit="months"),
        quote="Abbuchung zum Monatsanfang.",
    )
    extraction = DocumentExtraction(
        kind="contract", title="Letter", summary="s", explanation="e", items=[fee, monthly]
    )
    assert not verify_extraction("doc_x", extraction, [page]).needs_review


# --------------------------------------------------------------------------------------------------
# The end a termination states outside ``change``, and one to-do per duty the law adds
# --------------------------------------------------------------------------------------------------

_LEFT_OUT = (
    "Hiermit kündigen wir Ihr seit dem 01.03.2015 bestehendes Arbeitsverhältnis fristgerecht zum 31.05.2027."
)
#: The letter: its date, the notice, and the day it was handed over.
_LEFT_OUT_PAGE = f"Musterstadt, 18.11.2026\n{_LEFT_OUT}\nPersönlich übergeben am 20.11.2026."


def _unrecorded_end(**fields: Any) -> DocumentExtraction:
    """A dismissal whose reading leaves ``change`` empty and writes the end into the contract and a key fact."""
    return _dismissal_reading(
        change=None,
        high_stakes_kind="dismissal",
        contract={
            "name": "Arbeitsvertrag",
            "category": "employment",
            "end_date": "2027-05-31",
            "quotes": [_LEFT_OUT],
        },
        key_facts=[{"label": "Termination date (Kündigung zum)", "value": "31.05.2027", "quote": _LEFT_OUT}],
        **fields,
    )


def test_an_end_written_outside_the_change_is_graded_like_the_change_s() -> None:
    """The contract quote stands in for the termination's sentence: written there and found on the page counts like
    a change's quote; found only elsewhere in the letter is soft, nowhere a hard failure (low, "Please check")."""
    reading = _unrecorded_end()
    page = (1, f"Musterstadt, 18.11.2026\n{_LEFT_OUT}", [], "text")
    assert end_date_grounding(reading, [page]) == "quote"
    elsewhere = (1, "Ende des Arbeitsverhältnisses: 31.05.2027", [], "text")
    assert end_date_grounding(reading, [elsewhere]) == "letter"
    assert end_date_grounding(reading, [(1, "Musterstadt, 18.11.2026", [], "text")]) == "none"
    # filed as something else by the person: no end is taken from the contract
    assert end_date_grounding(reading, [], "employment") == "quote"
    ctx = _dismissal_context(reading, page[1])
    assert ctx.end_date == date(2027, 5, 31) and ctx.end_date_grounding == "quote"


def test_the_registration_counts_from_the_end_the_contract_quote_writes() -> None:
    """§ 38 SGB III: three months before the stated end — not three days after the letter arrived, which the
    reading's empty ``change`` gave before (already past when the person read it)."""
    from ordnung.ingest.plan import law_dates, law_deadlines

    reading = _unrecorded_end()
    ctx = _dismissal_context(reading, _LEFT_OUT_PAGE)
    laws = {
        law.entry.rule_id: law
        for law in law_dates(law_deadlines("dismissal", reading, ctx), [], ctx, [], postal_buffer_days=3)
    }
    assert laws["sgb3_38"].receipt.due_date == "2027-02-28" and laws["sgb3_38"].receipt.confidence == "high"


def test_the_termination_s_evidence_is_the_quote_its_end_is_read_from() -> None:
    from ordnung.ingest.plan import termination_evidence

    reading = _unrecorded_end()
    page = (1, f"Musterstadt, 18.11.2026\n{_LEFT_OUT}", [], "text")
    verification = verify_extraction("doc_x", reading, [page])
    evidence = termination_evidence(reading, verification)
    assert evidence is not None and evidence.quote == _LEFT_OUT and evidence.grounding == "verified"
    # with a change, the change's; without an end, the change's (none here)
    assert termination_evidence(reading, verification, "employment") is None
    dismissal = _dismissal_reading()
    checked = verify_extraction("doc_x", dismissal, [(1, _HANDED_OVER, [], "text")])
    assert termination_evidence(dismissal, checked) == checked.change_evidence


def _register(**fields: Any) -> DateSpec:
    return DateSpec.model_validate({"type": "none", "nature": "declaration", "text": "umgehend"} | fields)


def test_a_letter_s_own_to_do_for_the_same_duty_is_the_only_one() -> None:
    """One duty, one to-do: the reading's "melden Sie sich umgehend arbeitsuchend" (no date) takes the law's date;
    its court action in three weeks, computed under § 4 KSchG, is the law's own date — the law files neither again."""
    from ordnung.ingest.plan import OwnDate, law_dates, law_deadlines
    from ordnung.rules import compute_due

    reading = _unrecorded_end()
    ctx = _dismissal_context(reading, _LEFT_OUT_PAGE)
    action = DateSpec(type="relative", anchor="receipt", anchor_date="2026-11-20", amount=3, unit="weeks",
                      nature="objection", text="innerhalb von drei Wochen, nachdem Ihnen dieses Schreiben zugegangen ist")  # fmt: skip
    computed = compute_due(action, ctx)
    assert "kschg_4" in computed.rule_ids  # a dismissal's three weeks are the court action's
    own = [
        OwnDate(action, computed.rule_ids, computed.due_date, "File a lawsuit against the dismissal"),
        OwnDate(
            _register(), [], None, "Register as job-seeking\nBitte melden Sie sich umgehend arbeitsuchend."
        ),
    ]
    laws = {
        law.entry.rule_id: law
        for law in law_dates(law_deadlines("dismissal", reading, ctx), own, ctx, [], postal_buffer_days=3)
    }
    assert not any(law.wanted for law in laws.values())
    court, register = laws["kschg_4"], laws["sgb3_38"]
    assert (court.own, court.redated, court.own_receipt(computed)) == (
        0,
        False,
        None,
    )  # the same date: as it is
    assert (register.own, register.redated) == (1, True)
    taken = register.own_receipt(None)
    assert taken is not None and taken.due_date == "2027-02-28" and "sgb3_38" in taken.rule_ids
    assert (
        taken.warnings[-1]
        == "The letter gives no date for this; Sun 28 Feb 2027 is the law's date (§ 38 Abs. 1 SGB III)."
    )


def test_another_duty_whose_sentence_names_the_law_s_never_stands_in_for_it() -> None:
    """The works council's objection within a week (§ 3 KSchG) whose sentence says the court action's period is
    unaffected is no court action: the law's three weeks are filed beside it. Registering as unemployed (arbeitslos,
    § 141 SGB III) is no registration as job-seeking: of the two undated or later to-dos, the job-seeking one takes
    the law's date and the other keeps its own."""
    from ordnung.ingest.plan import OwnDate, law_dates, law_deadlines
    from ordnung.rules import compute_due

    reading = _unrecorded_end()
    ctx = _dismissal_context(reading, _LEFT_OUT_PAGE)
    derived = law_deadlines("dismissal", reading, ctx)
    council = DateSpec(type="relative", anchor="receipt", anchor_date="2026-11-20", amount=1, unit="weeks",
                       nature="objection", legal_basis="§ 3 KSchG",
                       text="binnen einer Woche Einspruch beim Betriebsrat; die Frist für die Kündigungsschutzklage bleibt unberührt")  # fmt: skip
    computed = compute_due(council, ctx)
    jobless = DateSpec(
        type="fixed", date="2027-06-01", nature="declaration", text="am ersten Tag der Arbeitslosigkeit"
    )
    seeking = _register(text="spätestens drei Monate vor Beendigung")
    own = [
        OwnDate(council, computed.rule_ids, computed.due_date, "Einspruch beim Betriebsrat einlegen"),
        OwnDate(jobless, [], "2027-06-01", "Register as unemployed (arbeitslos melden)"),
        OwnDate(seeking, [], None, "Register as job-seeking (arbeitsuchend melden)"),
    ]
    laws = {law.entry.rule_id: law for law in law_dates(derived, own, ctx, [], postal_buffer_days=3)}
    court, register = laws["kschg_4"], laws["sgb3_38"]
    assert (court.wanted, court.own) == (True, None)
    assert (register.wanted, register.own, register.redated) == (False, 2, True)


def test_an_earlier_date_stands_in_only_when_counted_under_the_rule_or_a_date_of_its_own() -> None:
    """A to-do that names the duty with an earlier date of its own ("bis zum 20.12.2026 arbeitsuchend melden") keeps
    it and stands in; an earlier period of its own (the rule didn't count it) is another duty's, and an earlier date
    for a deadline a letter can't shorten (the fixed-term action) leaves the law's to-do filed beside it."""
    from ordnung.ingest.plan import OwnDate, law_dates, law_deadlines
    from ordnung.rules.routing import derived_deadlines

    reading = _unrecorded_end()
    ctx = _dismissal_context(reading, _LEFT_OUT_PAGE)
    derived = [entry for entry in law_deadlines("dismissal", reading, ctx) if entry.rule_id == "sgb3_38"]
    asked = DateSpec(type="fixed", date="2026-12-20", nature="declaration", text="bis zum 20.12.2026")
    [law] = law_dates(
        derived, [OwnDate(asked, [], "2026-12-20", "Register as job-seeking")], ctx, [], postal_buffer_days=3
    )
    assert (law.wanted, law.own, law.redated) == (False, 0, False)
    period = DateSpec(
        type="relative",
        anchor="receipt",
        amount=3,
        unit="days",
        nature="declaration",
        text="binnen drei Tagen",
    )
    [law] = law_dates(
        derived, [OwnDate(period, [], "2026-11-23", "Register as job-seeking")], ctx, [], postal_buffer_days=3
    )
    assert (law.wanted, law.own) == (True, None)
    fixed_term = derived_deadlines("employment", end=None, fixed_term=date(2027, 1, 31))
    action = DateSpec(type="fixed", date="2027-02-10", nature="objection", text="bis zum 10.02.2027")
    [law] = law_dates(
        fixed_term,
        [OwnDate(action, [], "2027-02-10", "File an Entfristungsklage")],
        ctx,
        [],
        postal_buffer_days=3,
    )
    assert (law.wanted, law.own) == (True, None)
    # the same date stands in for any duty
    same = action.model_copy(update={"date": law.receipt.due_date})
    [law] = law_dates(
        fixed_term,
        [OwnDate(same, [], law.receipt.due_date, "File an Entfristungsklage")],
        ctx,
        [],
        postal_buffer_days=3,
    )
    assert (law.wanted, law.own, law.redated) == (False, 0, False)
    # the employer's request to hear about the fixed term is no court action
    request = DateSpec(type="fixed", date="2027-01-15", nature="objection",
                       text="Sollten Sie die Befristung für unwirksam halten, teilen Sie uns dies bitte bis zum 15.01.2027 mit.")  # fmt: skip
    [law] = law_dates(
        fixed_term, [OwnDate(request, [], "2027-01-15", "Tell the employer if you think the fixed term is invalid")],
        ctx, [], postal_buffer_days=3,
    )  # fmt: skip
    assert (law.wanted, law.own) == (True, None)


def test_of_two_to_dos_that_showed_the_laws_date_the_open_one_keeps_it() -> None:
    """A reading that got the letter's date wrong left the law's old date on one the person has snoozed since."""
    from ordnung.ingest.plan import OwnDate, law_dates
    from ordnung.rules.routing import derived_deadlines

    derived = derived_deadlines("employment", end=None, fixed_term=date(2027, 1, 31))
    later = DateSpec(type="fixed", date="2027-03-10", nature="objection", text="bis zum 10.03.2027")
    snoozed = OwnDate(later, [], "2027-03-10", "File an Entfristungsklage", open=False, ranks={"tzbfg_17": 0})
    ctx = RuleContext(today=date(2026, 12, 1), document_date=date(2026, 12, 1))
    for own in ([snoozed, snoozed._replace(open=True)], [snoozed._replace(open=True), snoozed]):
        [law] = law_dates(derived, own, ctx, [], postal_buffer_days=3)
        assert law.redated and law.own is not None and own[law.own].open


def test_the_to_do_counted_under_the_rule_takes_the_law_s_date_first() -> None:
    """Of two to-dos for the duty without a date or with a later one, the one counted under the rule takes the law's
    date, whatever their order."""
    from ordnung.ingest.plan import OwnDate, law_dates, law_deadlines

    reading = _unrecorded_end()
    ctx = _dismissal_context(reading, _LEFT_OUT_PAGE)
    derived = [entry for entry in law_deadlines("dismissal", reading, ctx) if entry.rule_id == "kschg_4"]
    words = DateSpec(type="fixed", date="2027-01-29", nature="objection", text="bis zum 29.01.2027")
    routed = DateSpec(type="relative", anchor="receipt", amount=4, unit="weeks", nature="objection",
                      legal_basis="§ 4 KSchG", text="binnen vier Wochen")  # fmt: skip
    own = [
        OwnDate(words, [], "2027-01-29", "Klage beim Arbeitsgericht"),
        OwnDate(routed, ["kschg_4"], "2027-01-29", "Get advice"),
    ]
    [law] = law_dates(derived, own, ctx, [], postal_buffer_days=3)
    assert (law.wanted, law.own, law.redated) == (False, 1, True)


def test_the_earlier_of_two_dates_for_one_duty_is_kept_and_the_other_said() -> None:
    from ordnung.ingest.plan import OwnDate, law_dates, law_deadlines
    from ordnung.models import ComputationReceipt

    reading = _unrecorded_end()
    ctx = _dismissal_context(reading, _LEFT_OUT_PAGE)
    derived = [entry for entry in law_deadlines("dismissal", reading, ctx) if entry.rule_id == "kschg_4"]
    objection = DateSpec(type="fixed", date="2026-12-18", nature="objection", text="Klage bis zum 18.12.2026")
    later = law_dates(
        derived, [OwnDate(objection, [], "2026-12-18", "Klage erheben")], ctx, [], postal_buffer_days=3
    )
    [law] = later
    assert (law.wanted, law.own, law.redated, law.own_due) == (False, 0, True, "2026-12-18")
    taken = law.own_receipt(None)
    assert taken is not None and taken.due_date == law.receipt.due_date == "2026-12-11"
    assert "Fri 18 Dec 2026" in taken.warnings[-1] and "we show the earlier" in taken.warnings[-1]
    # an earlier date of the letter's own is kept, and says the law's
    earlier = objection.model_copy(update={"date": "2026-12-04"})
    [law] = law_dates(
        derived, [OwnDate(earlier, [], "2026-12-04", "Klage erheben")], ctx, [], postal_buffer_days=3
    )
    assert (law.wanted, law.redated) == (False, False)
    mine = ComputationReceipt(due_date="2026-12-04")
    kept = law.own_receipt(mine)
    assert kept is not None and kept.warnings == [
        "By law the date is Fri 11 Dec 2026 (§ 4 S. 1 KSchG); the letter's earlier date is kept."
    ]
    assert law.own_receipt(kept) is None  # said once
    # a to-do the person acted on keeps its date: the law's is filed next to a later one
    [law] = law_dates(
        derived, [OwnDate(objection, [], "2026-12-18", "Klage erheben", False)], ctx, [], postal_buffer_days=3
    )
    assert (law.wanted, law.own) == (True, None)
    # another duty that names the court action is no court action
    payment = DateSpec(
        type="fixed", date="2026-12-04", nature="payment", text="Abfindung bei Verzicht auf Klage"
    )
    [law] = law_dates(
        derived, [OwnDate(payment, [], "2026-12-04", "Abfindung")], ctx, [], postal_buffer_days=3
    )
    assert law.wanted


def test_a_milestone_that_only_opens_something_has_no_day() -> None:
    """§ 75 S. 2 VwGO: "frühestens nach Ablauf von drei Monaten" is a time to wait. The engine's earliest plausible end
    of the period would tell the person to act too early, so the milestone keeps its words and gets no date; what has
    to be done or paid keeps its own."""
    ctx = RuleContext(today=date(2026, 9, 25), document_date=date(2026, 9, 15))
    wait = item(
        "Eine Untätigkeitsklage ist frühestens nach Ablauf von drei Monaten zulässig.",
        kind="milestone",
        type="relative",
        anchor="document_date",
        amount=3,
        unit="months",
        text="frühestens nach Ablauf von drei Monaten",
    )
    assert compute_item(verified_item(wait), ctx, postal_buffer_days=4).due_date is None
    after = wait.model_copy(update={"date": wait.date.model_copy(update={"text": "nach drei Monaten"})})
    assert compute_item(verified_item(after), ctx, postal_buffer_days=4).due_date == "2026-12-15"
    owed = wait.model_copy(update={"kind": "task"})
    assert compute_item(verified_item(owed), ctx, postal_buffer_days=4).due_date == "2026-12-15"
    # what the reading files as an objection, a payment or a notice is one, whatever its words
    for nature in ("objection", "payment", "notice"):
        dated = wait.model_copy(update={"date": wait.date.model_copy(update={"nature": nature})})
        assert compute_item(verified_item(dated), ctx, postal_buffer_days=4).due_date is not None

    # a remedy of the person's own, though the sentence names what "we" have not done
    own = (
        "Klage können Sie frühestens nach Ablauf von drei Monaten erheben, wenn wir nicht entschieden haben."
    )
    klage = wait.model_copy(update={"title": "Klage", "quote": own})
    assert compute_item(verified_item(klage), ctx, postal_buffer_days=4).due_date is None


THEIR_FIRST_DAYS = [
    # from this day the other side may act: the person has until then
    "Die Unterbrechung der Stromversorgung erfolgt frühestens vier Wochen nach dem Datum dieses Schreibens.",
    "Eine Sperrung des Anschlusses ist frühestens vier Wochen nach diesem Schreiben möglich.",
    "Die Räumung wird frühestens vier Wochen nach Zustellung durchgeführt.",
    "Vor der Vollstreckung, die frühestens vier Wochen nach diesem Schreiben zulässig ist, können Sie zahlen.",
    "The supply will be cut off no earlier than four weeks after this letter.",
    # the other side's own court or collection steps, an entry, a removal
    "Den Mahnbescheid beantragen wir frühestens vier Wochen nach dem Datum dieses Schreibens.",
    "Klage werden wir frühestens vier Wochen nach diesem Schreiben erheben.",
    "Die Übergabe an ein Inkassobüro ist frühestens vier Wochen nach diesem Schreiben möglich.",
    "Ein Eintrag bei der SCHUFA ist frühestens vier Wochen nach diesem Schreiben zulässig.",
    "Die Abschiebung ist frühestens vier Wochen nach Zustellung zulässig.",
    "Die Löschung Ihres Kontos ist frühestens vier Wochen nach dieser Mitteilung möglich.",
    "We may file a court action no earlier than four weeks after this letter.",
    # the person's own "Untätigkeit" is no action for a late decision (§ 75 VwGO)
    "Bei weiterer Untätigkeit sperren wir Ihren Anschluss frühestens vier Wochen nach diesem Schreiben.",
    "Bei weiterer Untätigkeit erheben wir frühestens vier Wochen nach diesem Schreiben Klage.",
    "Der Entzug nach § 75 AufenthG erfolgt frühestens vier Wochen nach diesem Schreiben.",
    # no right named: the day stays, to be checked
    "Der Abtransport geschieht frühestens vier Wochen nach dem Datum dieses Schreibens.",
]


def test_the_first_day_the_other_side_may_act_is_kept() -> None:
    """§ 41f Abs. 1 EnWG and the like: "frühestens" bounds the power cut, and the person has to pay or object before
    it — the day from which something is done to them is one to know."""
    ctx = RuleContext(today=date(2026, 9, 25), document_date=date(2026, 9, 15))

    def check(sentence: str) -> None:
        spec = {
            "type": "relative",
            "anchor": "document_date",
            "amount": 4,
            "unit": "weeks",
            "nature": "other",
        }
        acts = item(sentence, kind="milestone", text=sentence, **spec)
        assert compute_item(verified_item(acts), ctx, postal_buffer_days=4).due_date == "2026-10-13"

    check_rows(THEIR_FIRST_DAYS, check)


def test_rule_context_reads_what_the_letter_says_of_its_law_matter_and_address(store: Store) -> None:
    """The app and the benchmark give the engine the same: a municipality's Grundsteuer notice under the AO, the
    application's day, a foreign address."""
    from evals.conditions import ordnung_rule_context
    from evals.records import Entry

    text = (
        "Gemeinde Beispielheim\nRathausplatz 1\n12345 Beispielheim\n\nMira Muster\nBeispielgasse 7\n1010 Wien\n"
        "ÖSTERREICH\n\nBescheid über die Grundsteuer B 2028\n\nSehr geehrte Frau Muster,\n"
        "Ihr Antrag vom 12.08.2024 wurde berücksichtigt."
    )
    pages = [(1, text, [], "text")]
    reading = extraction(
        [],
        document_date="2028-01-14",
        sender={"name": "Gemeinde Beispielheim", "kind": "authority"},
        remedy={"type": "widerspruch", "quote": "Widerspruch binnen eines Monats nach Bekanntgabe"},
    )
    document = store.add_document(sha256="e" * 64, filename="x", mime="application/pdf", file_path="x")
    entry = Entry(
        id="x",
        split="dev",
        family="f",
        file="f.pdf",
        sha256="0" * 64,
        today="2028-01-17",
        truth={"kind": "tax_assessment"},
    )
    for ctx in (
        rule_context(None, document, reading, date(2028, 1, 17), pages=pages),
        ordnung_rule_context(entry, reading, pages),
    ):
        assert ctx.delivery_scope == "ao"
        assert ctx.matter_days == (date(2024, 8, 12),)
        assert ctx.sent_abroad == "Austria"
    plain = rule_context(None, document, reading, date(2028, 1, 17), pages=[(1, "Bescheid", [], "text")])
    assert (plain.delivery_scope, plain.matter_days, plain.sent_abroad) == ("vwvfg", (), None)


def test_rule_context_reads_the_delivery_day_the_letter_states_for_itself(store: Store) -> None:
    """Its visible text alone: "am dritten Tag nach der Aufgabe zur Post", over the end of a line."""
    reading = extraction(
        [],
        document_date="2026-11-11",
        sender={"name": "Gemeinde Beispielheim", "kind": "authority"},
        remedy={"type": "widerspruch", "quote": "Widerspruch binnen eines Monats nach Bekanntgabe"},
    )
    document = store.add_document(sha256="f" * 64, filename="x", mime="application/pdf", file_path="x")
    for day, stated in (("dritten", True), ("vierten", False)):
        text = f"Dieser Bescheid gilt am\n{day} Tag nach der Aufgabe zur Post als bekannt gegeben."
        ctx = rule_context(None, document, reading, date(2026, 11, 13), pages=[(1, text, [], "text")])
        assert ctx.states_third_day is stated


def test_a_municipal_notice_of_the_grundsteuer_with_fees_counts_the_earlier_day(store: Store) -> None:
    """A yearly notice whose remedy section names the Grundsteuer alone. Posted Tue 11 Jan 2028, its 4th day is Sat 15
    Jan: under the AO delivery moves to Mon 17 Jan, and the objection's month ends on Thu 17 Feb. With a waste fee
    decided beside the tax, the Saturday counts: Tue 15 Feb."""
    from evals.conditions import ordnung_rule_context
    from evals.records import Entry

    def notice(rows: str) -> list[PageInput]:
        text = (
            "Stadt Beispielau\nFachbereich Finanzen – Steuern und Abgaben\n\nJahresbescheid 2028\n\n"
            f"Sehr geehrter Herr Muster,\n\nfür Ihr Grundstück setzen wir fest:\n{rows}\n\n"
            "Rechtsbehelfsbelehrung\nGegen diesen Grundsteuerbescheid können Sie innerhalb eines Monats nach "
            "Bekanntgabe Widerspruch erheben."
        )
        return [(1, text, [], "text")]

    reading = extraction(
        [],
        document_date="2028-01-11",
        sender={"name": "Stadt Beispielau", "kind": "authority"},
        remedy={
            "type": "widerspruch",
            "quote": "Gegen diesen Grundsteuerbescheid können Sie innerhalb eines Monats nach Bekanntgabe "
            "Widerspruch erheben.",
        },
    )
    objection = DateSpec(
        type="relative",
        anchor="deemed_delivery",
        delivery_rule="de_admin_post",
        amount=1,
        unit="months",
        nature="objection",
        text="innerhalb eines Monats nach Bekanntgabe",
    )
    document = store.add_document(sha256="d" * 64, filename="x", mime="application/pdf", file_path="x")
    entry = Entry(
        id="x",
        split="dev",
        family="f",
        file="f.pdf",
        sha256="0" * 64,
        today="2028-01-17",
        authority_region="NW",
        truth={"kind": "tax_assessment"},
    )
    party = store.add_party(name="Stadt Beispielau", kind="authority", region="NW")
    for rows, scope, due in (
        ("Grundsteuer B 412,60 €", "ao", "2028-02-17"),
        ("Grundsteuer B 412,60 €\nAbfallgebühren 187,20 €", "vwvfg", "2028-02-15"),
    ):
        for ctx in (
            rule_context(party, document, reading, date(2028, 1, 17), pages=notice(rows)),
            ordnung_rule_context(entry, reading, notice(rows)),
        ):
            assert ctx.delivery_scope == scope
            assert compute_due(objection, ctx).due_date == due
