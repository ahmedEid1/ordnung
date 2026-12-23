"""Two dates for one obligation: the letter's own text checked for a second deadline statement
(:mod:`ordnung.ingest.conflicts`, SPEC § 8 stage 6, § 21)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from fixtures_llm import Letter
from helpers_tables import check_rows
from helpers_timing import assert_linear
from ordnung import clock
from ordnung.api.routes.dates import recompute_document_items
from ordnung.ingest.conflicts import CONFLICTING_DATES, find_rivals, letter_statements
from ordnung.ingest.plan import ComputedDate, VerifiedItem, compute_item, needs_check, verify_extraction
from ordnung.models import DocumentExtraction, ExtractedItem
from ordnung.rules import RuleContext, catalog
from ordnung.rules.explain import fmt_date
from test_api_support import ApiRouter, api_for

BUFFER = 3


def item(quote: str, *, kind: str = "payment", money: float | None = None, **spec: Any) -> ExtractedItem:
    return ExtractedItem.model_validate(
        {"kind": kind, "title": "t", "date": spec or {"type": "none"}, "amount": money, "quote": quote}
    )


def fixed(quote: str, day: str, *, money: float | None = None, nature: str = "payment") -> ExtractedItem:
    kind = "payment" if nature == "payment" else "deadline"
    return item(quote, kind=kind, money=money, type="fixed", date=day, nature=nature, text=quote)


def read(text: str, *items: ExtractedItem, kind: str = "invoice") -> list[VerifiedItem]:
    reading = DocumentExtraction(kind=kind, title="Letter", summary="s", explanation="e", items=list(items))
    return verify_extraction("doc_x", reading, [(1, text, [], "text")]).items


def company(letter: date, today: date | None = None) -> RuleContext:
    """A company's letter (no deemed delivery), holidays nationwide."""
    return RuleContext(
        today=today or letter, document_date=letter, private_sender=True, sender_kind="company"
    )


def computed(verified: VerifiedItem, ctx: RuleContext) -> ComputedDate:
    return compute_item(verified, ctx, postal_buffer_days=BUFFER)


# --------------------------------------------------------------------------------------------------
# A real conflict: the earlier date, both named, "Please check"
# --------------------------------------------------------------------------------------------------

TWO_DATES = (
    "Musterstadt, 02.03.2026\n"
    "Rechnung Nr. DM-77\n"
    "Bitte überweisen Sie den Rechnungsbetrag von 120,00 EUR binnen 14 Tagen nach dem\n"
    "Rechnungsdatum.\n"
    "Zahlbar bis: 23.03.2026\n"
    "Betrag: 120,00 EUR\n"
)
BOX = fixed("Zahlbar bis: 23.03.2026", "2026-03-23", money=120.0)


def test_a_second_due_date_keeps_the_earlier_one_names_both_and_needs_a_check() -> None:
    from ordnung.ingest.plan import checked_evidence

    [verified] = read(TWO_DATES, BOX)
    assert verified.evidence.value_consistent  # its own sentence states its date …
    result = computed(verified, company(date(2026, 3, 2)))
    assert not checked_evidence(verified, result).value_consistent  # … but the letter gives another
    # 14 days after Mon 2 Mar 2026 is Mon 16 Mar 2026, a week before the box's date
    assert result.due_date == "2026-03-16"
    assert result.conflict
    assert result.source == "computed"
    receipt = result.receipt
    assert receipt is not None
    assert receipt.confidence == "low"
    assert CONFLICTING_DATES in receipt.rule_ids
    [warning] = [w for w in receipt.warnings if w.startswith("The letter gives two dates")]
    assert "Mon 16 Mar 2026" in warning and "Mon 23 Mar 2026" in warning
    assert "binnen 14 Tagen nach dem Rechnungsdatum" in warning and "Zahlbar bis: 23.03.2026" in warning
    # the receipt says why the date is the earlier one
    last = receipt.steps[-1]
    assert last.rule_id == CONFLICTING_DATES and last.date == "2026-03-16"
    assert "we keep the earliest" in last.label
    assert any(step.date == "2026-03-23" and step.rule_id == CONFLICTING_DATES for step in receipt.steps)
    assert last.citation == catalog.citation(CONFLICTING_DATES)


def test_a_to_do_read_as_the_earlier_date_keeps_it_and_is_still_flagged() -> None:
    text = (
        "Musterstadt, 30.04.2026\n"
        "Bitte zahlen Sie den Rechnungsbetrag bis zum 13.05.2026 ohne Abzug.\n"
        "Fälligkeitsdatum: 20.05.2026\n"
        "Betrag: 56,90 EUR\n"
    )
    own = fixed(
        "Bitte zahlen Sie den Rechnungsbetrag bis zum 13.05.2026 ohne Abzug.", "2026-05-13", money=56.9
    )
    [verified] = read(text, own)
    result = computed(verified, company(date(2026, 4, 30)))
    assert result.due_date == "2026-05-13"
    assert result.conflict and result.source == "fixed"
    assert result.receipt is not None and result.receipt.confidence == "low"
    assert any("Wed 20 May 2026" in w for w in result.receipt.warnings)


def test_two_dates_the_letter_gives_for_itself_count_the_period_from_the_earlier() -> None:
    text = (
        "Finanzamt Musterstadt\nDatum\n10.06.2026\n"
        "Mit diesem Bescheid vom 05.06.2026 setzen wir Zinsen in Höhe von 12,00 EUR fest.\n"
        "Einspruch ist binnen eines Monats nach Bekanntgabe möglich.\n"
    )
    objection = item(
        "Einspruch ist binnen eines Monats nach Bekanntgabe möglich.",
        kind="deadline",
        type="relative",
        amount=1,
        unit="months",
        anchor="deemed_delivery",
        delivery_rule="de_admin_post",
        nature="objection",
    )
    [verified] = read(text, objection, kind="tax_assessment")
    ctx = RuleContext(
        today=date(2026, 6, 12),
        document_date=date(2026, 6, 10),
        delivery_scope="ao",
        sender_kind="tax_office",
    )
    alone = compute_item(
        VerifiedItem(verified.item, verified.evidence, verified.reasons, verified.slot_key),
        ctx,
        postal_buffer_days=BUFFER,
    )
    result = computed(verified, ctx)
    # posted Fri 5 Jun: delivered Tue 9 Jun, one month → Thu 9 Jul; from Wed 10 Jun: Sun 14 → Mon 15 Jun → Wed 15 Jul
    assert alone.due_date == "2026-07-15"
    assert result.due_date == "2026-07-09"
    assert result.conflict
    assert result.receipt is not None
    assert any("gives two dates for itself" in w and "Fri 5 Jun 2026" in w for w in result.receipt.warnings)
    assert result.receipt.steps[0].rule_id == CONFLICTING_DATES  # where the earlier start comes from


def test_a_head_of_authority_s_own_decision_is_a_date_the_letter_gives_for_itself() -> None:
    """ "Mit Bescheid vom 05.06.2026 ordne ich … an": a Landrat or a mayor decides in the first person singular —
    the letter's own decision, as an office's "setzen wir … fest", so the period counts from the earlier date."""
    text = (
        "Landratsamt Musterkreis\nDatum\n10.06.2026\n"
        "Mit Bescheid vom 05.06.2026 ordne ich die Beseitigung des Holzlagers an.\n"
        "Gegen diesen Bescheid kann innerhalb eines Monats nach Bekanntgabe Widerspruch erhoben werden.\n"
    )
    objection = item(
        "Gegen diesen Bescheid kann innerhalb eines Monats nach Bekanntgabe Widerspruch erhoben werden.",
        kind="deadline",
        type="relative",
        amount=1,
        unit="months",
        anchor="deemed_delivery",
        delivery_rule="de_admin_post",
        nature="objection",
    )
    [verified] = read(text, objection, kind="authority_letter")
    ctx = RuleContext(
        today=date(2026, 6, 12),
        document_date=date(2026, 6, 10),
        delivery_scope="vwvfg",
        sender_kind="authority",
    )
    result = computed(verified, ctx)
    # dated Fri 5 Jun: notified Tue 9 Jun (no Land known: the 4th day, the 3rd's Wed 8 Jul in a note), one month →
    # Thu 9 Jul; from Wed 10 Jun: Tue 14 Jul
    assert result.due_date == "2026-07-09" and result.conflict
    assert result.receipt is not None
    assert any("gives two dates for itself" in w and "Fri 5 Jun 2026" in w for w in result.receipt.warnings)


# --------------------------------------------------------------------------------------------------
# No conflict
# --------------------------------------------------------------------------------------------------


def test_a_reminder_repeating_the_original_due_date_is_no_conflict() -> None:
    text = (
        "Musterstadt, 01.04.2026\n"
        "Zahlungserinnerung\n"
        "Rechnung vom 01.03.2026, ursprünglich fällig am 15.03.2026.\n"
        "Die Zahlung war am 15.03.2026 fällig.\n"
        "Bitte überweisen Sie 49,99 EUR bis zum 10.04.2026.\n"
    )
    own = fixed("Bitte überweisen Sie 49,99 EUR bis zum 10.04.2026.", "2026-04-10", money=49.99)
    [verified] = read(text, own, kind="dunning")
    result = computed(verified, company(date(2026, 4, 1)))
    assert result.due_date == "2026-04-10"
    assert not result.conflict
    assert result.receipt is not None and CONFLICTING_DATES not in result.receipt.rule_ids


def test_a_reminder_quoting_the_invoices_payment_terms_is_no_conflict() -> None:
    text = (
        "Musterstadt, 01.04.2026\n"
        "Zahlbar innerhalb von 14 Tagen nach Rechnungsdatum.\n"
        "Bitte überweisen Sie 49,99 EUR bis zum 20.04.2026.\n"
    )
    own = fixed("Bitte überweisen Sie 49,99 EUR bis zum 20.04.2026.", "2026-04-20", money=49.99)
    [verified] = read(text, own, kind="dunning")
    ctx = RuleContext(
        today=date(2026, 4, 1),
        document_date=date(2026, 4, 1),
        private_sender=True,
        sender_kind="company",
        letter_kind="dunning",
    )
    assert not computed(verified, ctx).conflict  # the terms count from the old invoice's date


def test_a_payment_date_and_an_objection_deadline_are_different_obligations() -> None:
    text = (
        "Stadt Musterstadt, 02.03.2026\n"
        "Bitte zahlen Sie die Gebühr von 80,00 EUR bis zum 20.03.2026.\n"
        "Gegen diesen Bescheid können Sie bis zum 06.04.2026 Widerspruch einlegen.\n"
    )
    pay = fixed("Bitte zahlen Sie die Gebühr von 80,00 EUR bis zum 20.03.2026.", "2026-03-20", money=80.0)
    objection = fixed(
        "Gegen diesen Bescheid können Sie bis zum 06.04.2026 Widerspruch einlegen.",
        "2026-04-06",
        nature="objection",
    )
    verified = read(text, pay, objection, kind="authority_letter")
    assert [v.rivals for v in verified] == [(), ()]
    ctx = RuleContext(today=date(2026, 3, 4), document_date=date(2026, 3, 2), delivery_scope="vwvfg")
    assert [computed(v, ctx).conflict for v in verified] == [False, False]


def test_an_objection_deadline_stated_twice_differently_is_a_conflict() -> None:
    text = (
        "Stadt Musterstadt, 02.03.2026\n"
        "Gegen diesen Bescheid können Sie bis zum 06.04.2026 Widerspruch einlegen.\n"
        "Frist für den Widerspruch: bis 02.04.2026\n"
    )
    objection = fixed(
        "Gegen diesen Bescheid können Sie bis zum 06.04.2026 Widerspruch einlegen.",
        "2026-04-06",
        nature="objection",
    )
    [verified] = read(text, objection, kind="authority_letter")
    ctx = RuleContext(today=date(2026, 3, 4), document_date=date(2026, 3, 2), delivery_scope="vwvfg")
    result = computed(verified, ctx)
    assert result.conflict and result.due_date == "2026-04-02"


def test_the_same_date_written_twice_is_no_conflict() -> None:
    text = (
        "Musterstadt, 30.04.2026\n"
        "Bitte zahlen Sie den Rechnungsbetrag bis zum 15.05.2026.\n"
        "Fälligkeitsdatum: 15.05.2026\n"
    )
    own = fixed("Bitte zahlen Sie den Rechnungsbetrag bis zum 15.05.2026.", "2026-05-15")
    [verified] = read(text, own)
    result = computed(verified, company(date(2026, 4, 30)))
    assert not result.conflict
    assert result.receipt is not None and result.receipt.confidence == "high"
    assert not needs_check_after(verified, result)


def test_a_period_giving_the_same_date_is_no_conflict() -> None:
    text = (
        "Musterstadt, 02.03.2026\n"
        "Zahlbar innerhalb von 14 Tagen nach Rechnungsdatum.\n"
        "Zahlbar bis: 16.03.2026\n"
    )
    [verified] = read(text, fixed("Zahlbar bis: 16.03.2026", "2026-03-16"))
    assert not computed(verified, company(date(2026, 3, 2))).conflict


AN_EARLY_PAYMENT_DISCOUNT_DATE_IS_NO_SECOND_DUE_DATE = [
    "Zahlbar bis zum 10.02.2026 abzüglich 2 % Skonto.",
    "Bei Zahlung bis zum 10.02.2026 gewähren wir 2 % Skonto.",
    "Payable by 10 February 2026 less a 2 % discount.",
]


def test_an_early_payment_discount_date_is_no_second_due_date() -> None:
    """Skonto: paying after the discount date is not late, so the net date stays the to-do's date."""

    def check(discount: str) -> None:
        text = f"Musterstadt, 27.01.2026\nZahlbar bis zum 24.02.2026 ohne Abzug.\n{discount}\n"
        net = fixed("Zahlbar bis zum 24.02.2026 ohne Abzug.", "2026-02-24")
        [verified] = read(text, net)
        assert verified.rivals == ()
        result = computed(verified, company(date(2026, 1, 27)))
        assert result.due_date == "2026-02-24" and not result.conflict

    check_rows(AN_EARLY_PAYMENT_DISCOUNT_DATE_IS_NO_SECOND_DUE_DATE, check)


def test_a_to_do_read_from_the_discount_sentence_is_left_to_the_reading() -> None:
    text = "Musterstadt, 27.01.2026\nZahlbar bis zum 24.02.2026 ohne Abzug.\nZahlbar bis zum 10.02.2026 abzüglich 2 % Skonto.\n"
    discount = fixed("Zahlbar bis zum 10.02.2026 abzüglich 2 % Skonto.", "2026-02-10")
    [verified] = read(text, discount)
    assert verified.rivals == ()


def test_another_to_dos_date_or_amount_is_not_a_second_date() -> None:
    text = (
        "Musterstadt, 20.04.2026\n"
        "Die erste Rate ist bis zum 15.05.2026 zu zahlen.\n"
        "Die zweite Rate ist bis zum 15.06.2026 zu zahlen.\n"
        "Die Mahngebühr von 5,00 EUR ist bis zum 01.06.2026 zu zahlen.\n"
    )
    first = fixed("Die erste Rate ist bis zum 15.05.2026 zu zahlen.", "2026-05-15", money=100.0)
    second = fixed("Die zweite Rate ist bis zum 15.06.2026 zu zahlen.", "2026-06-15", money=100.0)
    verified = read(text, first, second)
    assert [v.rivals for v in verified] == [(), ()]


def test_a_changed_decision_naming_the_old_one_is_not_the_letters_own_date() -> None:
    text = (
        "Finanzamt Musterstadt, 10.06.2026\n"
        "Der Bescheid vom 14.01.2026 wird geändert.\n"
        "Mit Bescheid vom 14.01.2026 hatten wir die Steuer auf 900,00 EUR festgesetzt.\n"
        "Einspruch ist binnen eines Monats nach Bekanntgabe möglich.\n"
    )
    objection = item(
        "Einspruch ist binnen eines Monats nach Bekanntgabe möglich.",
        kind="deadline",
        type="relative",
        amount=1,
        unit="months",
        anchor="deemed_delivery",
        delivery_rule="de_admin_post",
        nature="objection",
    )
    [verified] = read(text, objection, kind="tax_assessment")
    assert verified.rivals == ()


def test_recurring_undated_and_incoming_to_dos_are_not_checked() -> None:
    monthly = ExtractedItem.model_validate(
        {
            "kind": "payment",
            "title": "t",
            "date": {"type": "fixed", "date": "2026-03-23", "nature": "payment"},
            "recurrence": {"interval": 1, "unit": "months"},
            "quote": "Zahlbar bis: 23.03.2026",
        }
    )
    refund = BOX.model_copy(update={"direction": "in"})
    undated = item("Zahlbar bis: 23.03.2026")
    pages = [(1, TWO_DATES, [], "text")]
    assert find_rivals(monthly, [monthly], pages) == ()
    assert find_rivals(refund, [refund], pages) == ()
    assert find_rivals(undated, [undated], pages) == ()


AN_INVOICE_HEADERS_OWN_DATE_IS_NO_SECOND_DUE_DATE_HEADERS = [
    (
        "Rechnung Nr. RV-12\nRechnungsdatum: 02.03.2026\nZahlbar bis: 16.03.2026\nBetrag: 120,00 EUR",
        "Zahlbar bis: 16.03.2026",
    ),
    (
        "Gesamtbetrag fällig: 120,00 EUR\nDatum: 02.03.2026\nZahlbar bis: 16.03.2026",
        "Zahlbar bis: 16.03.2026",
    ),
    (
        "Rechnungsdatum: 02.03.2026 · Zahlbar bis: 16.03.2026\nBetrag: 120,00 EUR",
        "Zahlbar bis: 16.03.2026",
    ),
    ("Invoice date: 02.03.2026\nDue date: 16.03.2026\nAmount: 120.00 EUR", "Due date: 16.03.2026"),
    (
        "Total due: 120.00 EUR\nInvoice date: 02.03.2026\nPayment due: 16.03.2026",
        "Payment due: 16.03.2026",
    ),
]


AN_INVOICE_HEADERS_OWN_DATE_IS_NO_SECOND_DUE_DATE_LETTER_DATES = [date(2026, 3, 2), None]


def test_an_invoice_headers_own_date_is_no_second_due_date() -> None:
    """The invoice's date stands on its own label: the next label's "Zahlbar", or a payment word of an
    earlier label, is not its — and the letter's own date is never a date to pay by."""

    def check(header: str, own_quote: str, letter_date: date | None) -> None:
        [verified] = read(f"Druckerei Muster GmbH\n{header}\n", fixed(own_quote, "2026-03-16", money=120.0))
        assert verified.rivals == ()
        ctx = RuleContext(
            today=date(2026, 3, 4), document_date=letter_date, private_sender=True, sender_kind="company"
        )
        result = computed(verified, ctx)
        assert result.due_date == "2026-03-16" and not result.conflict

    check_rows(
        [
            (header, own_quote, letter_date)
            for (header, own_quote), letter_date in product(
                AN_INVOICE_HEADERS_OWN_DATE_IS_NO_SECOND_DUE_DATE_HEADERS,
                AN_INVOICE_HEADERS_OWN_DATE_IS_NO_SECOND_DUE_DATE_LETTER_DATES,
            )
        ],
        check,
    )


def test_the_letters_own_date_is_never_a_second_date_to_pay_by() -> None:
    text = "Musterstadt, 02.03.2026\nDer Betrag ist fällig am 02.03.2026.\nZahlbar bis: 16.03.2026\n"
    [verified] = read(text, fixed("Zahlbar bis: 16.03.2026", "2026-03-16"))
    assert [rival.statement for rival in verified.rivals] == ["fällig am 02.03.2026"]
    assert not computed(verified, company(date(2026, 3, 2))).conflict


def test_a_payment_request_wrapped_over_two_lines_is_still_a_second_date() -> None:
    text = (
        "Musterstadt, 02.03.2026\n"
        "Bitte überweisen Sie den Betrag von 120,00 EUR bis\n"
        "zum 09.03.2026.\n"
        "Zahlbar bis: 16.03.2026\n"
    )
    [verified] = read(text, fixed("Zahlbar bis: 16.03.2026", "2026-03-16", money=120.0))
    result = computed(verified, company(date(2026, 3, 2)))
    assert result.conflict and result.due_date == "2026-03-09"


def test_a_label_whose_date_wraps_to_the_next_line_still_names_it() -> None:
    asks = "Bitte überweisen Sie 120,00 EUR innerhalb von 14 Tagen ab Rechnungsdatum."
    period = item(
        asks,
        type="relative",
        amount=14,
        unit="days",
        anchor="document_date",
        nature="payment",
        text="innerhalb von 14 Tagen",
    )

    def due(lines: str) -> tuple[str | None, bool]:
        [verified] = read(f"Musterstadt, 02.03.2026\n{asks}{lines}\n", period)
        result = computed(verified, company(date(2026, 3, 2)))
        return result.due_date, result.conflict

    assert due(" Zahlungsziel:\n12.03.2026. Vielen Dank.") == ("2026-03-12", True)
    # labels on lines of their own: which of the values below is whose, the text doesn't say
    assert due("\nZahlungsziel:\nLieferdatum:\n12.03.2026") == ("2026-03-16", False)
    assert due(" Zahlungsziel:\nsiehe unten\nLieferdatum: 12.03.2026") == ("2026-03-16", False)


def test_a_reminder_whose_own_date_was_not_read_keeps_the_original_due_date_as_history() -> None:
    text = (
        "Zahlungserinnerung\n"
        "Die Rechnung vom 01.03.2026 ist fällig am 15.03.2026.\n"
        "Bitte überweisen Sie 49,99 EUR bis zum 10.04.2026.\n"
    )
    own = fixed("Bitte überweisen Sie 49,99 EUR bis zum 10.04.2026.", "2026-04-10", money=49.99)
    [verified] = read(text, own, kind="dunning")
    ctx = RuleContext(
        today=date(2026, 4, 2),
        document_date=None,
        private_sender=True,
        sender_kind="company",
        letter_kind="dunning",
    )
    result = computed(verified, ctx)
    assert result.due_date == "2026-04-10" and not result.conflict
    # the day it arrived counts before today when it is known
    arrived = replace(ctx, today=date(2026, 4, 20), received_date=date(2026, 4, 2))
    assert not computed(verified, arrived).conflict


A_DATE_FOR_ANOTHER_KIND_OF_PAYMENT_IS_NOT_A_SECOND_DATE = [
    pytest.param(
        "Stadtwerke, 02.03.2026\nDer Nachzahlungsbetrag von 120,00 EUR ist bis zum 31.03.2026 zu zahlen, "
        "die neuen Abschläge sind monatlich fällig, erstmals am 15.03.2026.\n",
        fixed(
            "Der Nachzahlungsbetrag von 120,00 EUR ist bis zum 31.03.2026 zu zahlen",
            "2026-03-31",
            money=120.0,
        ),
        id="new-instalments",
    ),
    pytest.param(
        "Finanzamt, 02.03.2026\nBitte zahlen Sie die Abschlusszahlung von 1.200,00 EUR bis zum 31.03.2026.\n"
        "Die nächste Vorauszahlung ist fällig am 10.03.2026.\n",
        fixed(
            "Bitte zahlen Sie die Abschlusszahlung von 1.200,00 EUR bis zum 31.03.2026.",
            "2026-03-31",
            money=1200.0,
        ),
        id="next-prepayment",
    ),
    pytest.param(
        "Finanzamt, 02.03.2026\nBitte zahlen Sie die Abschlusszahlung von 1.200,00 EUR bis zum 31.03.2026.\n"
        "Vorauszahlungen: Die Vorauszahlungen sind jeweils fällig am 10.06.2026 und 10.09.2026.\n",
        fixed(
            "Bitte zahlen Sie die Abschlusszahlung von 1.200,00 EUR bis zum 31.03.2026.",
            "2026-03-31",
            money=1200.0,
        ),
        id="prepayment-dates",
    ),
    pytest.param(
        "Versicherung AG, 02.03.2026\n"
        "Der Erstbeitrag von 60,00 EUR ist fällig am 01.04.2026 und wird von Ihrem Konto abgebucht.\n"
        "Bitte zahlen Sie den Restbetrag von 60,00 EUR bis zum 16.03.2026.\n",
        fixed("Bitte zahlen Sie den Restbetrag von 60,00 EUR bis zum 16.03.2026.", "2026-03-16", money=60.0),
        id="first-premium-debited",
    ),
]


def test_a_date_for_another_kind_of_payment_is_not_a_second_date() -> None:
    """Instalments, prepayments, a premium collected by direct debit: the letter's other payments, even
    when the reading did not list them as to-dos."""

    def check(text: str, own: ExtractedItem) -> None:
        [verified] = read(text, own, kind="utility_bill")
        assert verified.rivals == ()
        result = computed(verified, company(date(2026, 3, 2)))
        assert result.due_date == own.date.date and not result.conflict

    check_rows(A_DATE_FOR_ANOTHER_KIND_OF_PAYMENT_IS_NOT_A_SECOND_DATE, check)


def test_a_remedy_period_mentioning_the_payment_duty_is_no_payment_period() -> None:
    text = (
        "Stadt Musterstadt, 02.03.2026\n"
        "Bitte zahlen Sie die Gebühr von 80,00 EUR bis zum 16.03.2026.\n"
        "Gegen diesen Bescheid kann innerhalb eines Monats nach Zugang Widerspruch erhoben werden; "
        "die Zahlungspflicht bleibt davon unberührt.\n"
    )
    pay = fixed("Bitte zahlen Sie die Gebühr von 80,00 EUR bis zum 16.03.2026.", "2026-03-16", money=80.0)
    [verified] = read(text, pay, kind="authority_letter")
    assert verified.rivals == ()
    ctx = RuleContext(today=date(2026, 3, 4), document_date=date(2026, 3, 2), delivery_scope="vwvfg")
    assert not computed(verified, ctx).conflict


def test_another_remedys_deadline_is_not_a_second_objection_deadline() -> None:
    text = (
        "Amtsgericht, 02.03.2026\n"
        "Gegen den Beschluss ist die Beschwerde bis zum 30.03.2026 zulässig.\n"
        "Eine Klage ist bis zum 02.04.2026 möglich.\n"
    )
    complaint = fixed(
        "Gegen den Beschluss ist die Beschwerde bis zum 30.03.2026 zulässig.",
        "2026-03-30",
        nature="objection",
    )
    [verified] = read(text, complaint, kind="authority_letter")
    assert verified.rivals == ()
    ctx = RuleContext(today=date(2026, 3, 4), document_date=date(2026, 3, 2))
    assert not computed(verified, ctx).conflict


def needs_check_after(verified: VerifiedItem, result: ComputedDate) -> bool:
    from ordnung.ingest.plan import checked_evidence

    return not checked_evidence(verified, result).value_consistent


# --------------------------------------------------------------------------------------------------
# Notices and declarations: a cancellation, a form, documents or a statement to send by a day
# --------------------------------------------------------------------------------------------------


def _said(result: ComputedDate) -> str:
    """Everything the receipt says: its warnings and its steps."""
    receipt = result.receipt
    assert receipt is not None
    return " ".join([*receipt.warnings, *(step.label for step in receipt.steps)])


def _two_dates(result: ComputedDate) -> list[str]:
    """The receipt's warnings that the letter gives another date for the to-do."""
    receipt = result.receipt
    assert receipt is not None
    return [warning for warning in receipt.warnings if warning.startswith("The letter gives two dates")]


A_NOTICE_OR_DECLARATION_DATED_TWICE_KEEPS_THE_EARLIER_AND_NEEDS_A_CHECK = [
    pytest.param(
        "Beispiel Versicherung AG, 02.03.2026\n"
        "Bitte reichen Sie die fehlenden Unterlagen bis zum 27.03.2026 ein.\n"
        "Frist für die Unterlagen: 20.03.2026\n",
        fixed(
            "Bitte reichen Sie die fehlenden Unterlagen bis zum 27.03.2026 ein.",
            "2026-03-27",
            nature="declaration",
        ),
        "2026-03-20",
        id="documents-label",
    ),
    pytest.param(
        "Beispiel Versicherung AG, 02.03.2026\n"
        "Bitte senden Sie den ausgefüllten Fragebogen innerhalb von 14 Tagen nach dem Datum dieses "
        "Schreibens zurück.\n"
        "Der Fragebogen muss bis spätestens 23.03.2026 bei uns eingehen.\n",
        fixed(
            "Der Fragebogen muss bis spätestens 23.03.2026 bei uns eingehen.",
            "2026-03-23",
            nature="declaration",
        ),
        "2026-03-16",
        id="questionnaire-period",
    ),
    pytest.param(
        "Studienwerk Muster, 02.03.2026\n"
        "Please return the signed form by 20 March 2026.\n"
        "The form must be received no later than 16 March 2026.\n",
        fixed("Please return the signed form by 20 March 2026.", "2026-03-20", nature="declaration"),
        "2026-03-16",
        id="english-form",
    ),
    pytest.param(
        "Muster Mobilfunk GmbH, 02.03.2026\n"
        "Ihre Kündigung muss uns bis spätestens 30.09.2026 vorliegen.\n"
        "Sie können den Vertrag bis zum 31.08.2026 kündigen.\n",
        fixed("Ihre Kündigung muss uns bis spätestens 30.09.2026 vorliegen.", "2026-09-30", nature="notice"),
        "2026-08-31",
        id="notice",
    ),
]


def test_a_notice_or_declaration_dated_twice_keeps_the_earlier_and_needs_a_check() -> None:
    def check(text: str, own: ExtractedItem, earlier: str) -> None:
        [verified] = read(text, own, kind="other")
        result = computed(verified, company(date(2026, 3, 2)))
        assert result.due_date == earlier
        assert result.conflict
        receipt = result.receipt
        assert receipt is not None and receipt.confidence == "low" and CONFLICTING_DATES in receipt.rule_ids
        [warning] = _two_dates(result)
        assert fmt_date(date.fromisoformat(own.date.date or "")) in warning
        assert fmt_date(date.fromisoformat(earlier)) in warning
        assert needs_check_after(verified, result)

    check_rows(A_NOTICE_OR_DECLARATION_DATED_TWICE_KEEPS_THE_EARLIER_AND_NEEDS_A_CHECK, check)


DOCUMENTS = fixed(
    "Bitte reichen Sie die fehlenden Unterlagen bis zum 27.03.2026 ein.", "2026-03-27", nature="declaration"
)


A_DECLARATIONS_GUARDS_LEAVE_OUT_WHAT_IS_NO_SECOND_DATE = [
    pytest.param("Die Unterlagen waren ursprünglich bis zum 13.03.2026 einzureichen.", id="past"),
    pytest.param("Wenn möglich, reichen Sie die Unterlagen bis zum 13.03.2026 ein.", id="optional"),
    pytest.param(
        "Künftige Unterlagen reichen Sie bitte jeweils bis zum 15. eines Monats ein, erstmals bis zum 13.03.2026.",
        id="series",
    ),
    pytest.param(
        "Wie mit Schreiben vom 16.02.2026 erbeten, sind die Unterlagen binnen 10 Tagen nach Erhalt unseres "
        "Schreibens einzureichen.",
        id="another-letters-period",
    ),
    pytest.param("Checkliste Unterlagen – Stand: 13.03.2026", id="label-names-no-deadline"),
    pytest.param("Den Fragebogen senden Sie bitte bis zum 13.03.2026 zurück.", id="another-thing"),
]


def test_a_declarations_guards_leave_out_what_is_no_second_date() -> None:
    """Written in the past, optional (as *Skonto* is for a payment), a series, a period from another
    letter, a label that names a date but no deadline, something else to send: none of them dates the
    to-do — the letter's real second date still does."""

    def check(other: str) -> None:
        text = (
            "Beispiel Versicherung AG, 02.03.2026\n"
            "Bitte reichen Sie die fehlenden Unterlagen bis zum 27.03.2026 ein.\n"
            f"{other}\n"
            "Frist für die Unterlagen: 20.03.2026\n"
        )
        [verified] = read(text, DOCUMENTS, kind="other")
        result = computed(verified, company(date(2026, 3, 2)))
        assert result.due_date == "2026-03-20" and result.conflict  # the label's date, and no other
        [warning] = _two_dates(result)
        assert "Fri 20 Mar 2026" in warning and "Fri 27 Mar 2026" in warning

    check_rows(A_DECLARATIONS_GUARDS_LEAVE_OUT_WHAT_IS_NO_SECOND_DATE, check)


def test_a_reminder_repeating_the_declarations_original_date_is_no_second_date() -> None:
    text = (
        "Beispiel Versicherung AG, 12.03.2026\n"
        "Erinnerung\n"
        "In unserem Schreiben vom 16.02.2026 baten wir Sie, die Unterlagen bis zum 06.03.2026 einzureichen.\n"
        "Bitte reichen Sie die fehlenden Unterlagen bis zum 27.03.2026 ein.\n"
        "Frist für die Unterlagen: 20.03.2026\n"
    )
    [verified] = read(text, DOCUMENTS, kind="other")
    result = computed(verified, company(date(2026, 3, 12)))
    assert result.due_date == "2026-03-20" and result.conflict
    [warning] = _two_dates(result)
    assert "Fri 20 Mar 2026" in warning and "Fri 27 Mar 2026" in warning
    # the letter's date not read: the original date is still history, before the day it arrived
    undated = replace(company(date(2026, 3, 12)), document_date=None, received_date=date(2026, 3, 12))
    result = computed(verified, undated)
    assert result.due_date == "2026-03-20"
    [warning] = _two_dates(result)
    assert "Fri 20 Mar 2026" in warning and "Fri 27 Mar 2026" in warning


def test_another_declarations_date_is_not_a_second_date() -> None:
    text = (
        "Jobcenter Musterstadt, 02.03.2026\n"
        "Bitte reichen Sie die Lohnabrechnungen bis zum 27.03.2026 ein.\n"
        "Die Kontoauszüge reichen Sie bitte bis zum 13.03.2026 ein.\n"
        "Frist für die Unterlagen: 20.03.2026\n"
    )
    payslips = fixed(
        "Bitte reichen Sie die Lohnabrechnungen bis zum 27.03.2026 ein.", "2026-03-27", nature="declaration"
    )
    statements = fixed(
        "Die Kontoauszüge reichen Sie bitte bis zum 13.03.2026 ein.", "2026-03-13", nature="declaration"
    )
    first, _ = read(text, payslips, statements, kind="authority_letter")
    assert [rival.statement for rival in first.rivals] == ["Frist für die Unterlagen: 20.03.2026"]
    assert computed(first, company(date(2026, 3, 2))).due_date == "2026-03-20"


A_NOTICES_GUARDS_LEAVE_OUT_ITS_END_AND_ANOTHER_RIGHT = [
    pytest.param(
        "Der Vertrag kann mit einer Frist von drei Monaten zum 31.12.2026 gekündigt werden.",
        id="the-end-it-takes-effect",
    ),
    pytest.param("Ihr Sonderkündigungsrecht können Sie bis zum 31.08.2026 ausüben.", id="a-special-right"),
]


def test_a_notices_guards_leave_out_its_end_and_another_right() -> None:
    """A notice "zum 31.12." names the end it takes effect, not the day it must arrive by; a special
    right to cancel is another obligation than the ordinary notice."""

    def check(other: str) -> None:
        text = (
            "Muster Mobilfunk GmbH, 02.03.2026\n"
            "Ihre Kündigung muss uns bis spätestens 30.09.2026 vorliegen.\n"
            f"{other}\n"
            "Kündigungen müssen bis zum 15.09.2026 bei uns eingehen.\n"
        )
        own = fixed(
            "Ihre Kündigung muss uns bis spätestens 30.09.2026 vorliegen.", "2026-09-30", nature="notice"
        )
        [verified] = read(text, own, kind="contract")
        result = computed(verified, company(date(2026, 3, 2)))
        assert result.due_date == "2026-09-15" and result.conflict
        [warning] = _two_dates(result)
        assert "Tue 15 Sep 2026" in warning and "Wed 30 Sep 2026" in warning

    check_rows(A_NOTICES_GUARDS_LEAVE_OUT_ITS_END_AND_ANOTHER_RIGHT, check)


# --------------------------------------------------------------------------------------------------
# The letter's own date in its header
# --------------------------------------------------------------------------------------------------

INTEREST_OBJECTION = item(
    "Einspruch ist binnen eines Monats nach Bekanntgabe möglich.",
    kind="deadline",
    type="relative",
    amount=1,
    unit="months",
    anchor="deemed_delivery",
    delivery_rule="de_admin_post",
    nature="objection",
)


def _tax_office(letter: date) -> RuleContext:
    return RuleContext(
        today=date(2026, 3, 18), document_date=letter, delivery_scope="ao", sender_kind="tax_office"
    )


A_HEADER_DATE_AFTER_THE_ONE_READ_IS_NAMED_AND_THE_EARLIER_DATE_KEPT = [
    "Datum: 16.03.2026",
    "Steuernummer 123/456/78901 · Datum: Montag, 16.03.2026",
    "Datum\n16.03.2026",
    "Datum   16.03.2026",
    "Date: 16 March 2026",
]


def test_a_header_date_after_the_one_read_is_named_and_the_earlier_date_kept() -> None:
    """The reading took the decision's date in the text (12 Mar) as the letter's; its header says 16 Mar.
    The date counted from 12 Mar is already the earlier: it stays, but the letter contradicts itself, so
    it is named and the to-do is "Please check"."""

    def check(header: str) -> None:
        text = (
            f"Finanzamt Musterstadt\n{header}\n"
            "Sehr geehrte Damen und Herren,\n"
            "mit Bescheid vom 12.03.2026 setzen wir Zinsen in Höhe von 12,00 EUR fest.\n"
            "Einspruch ist binnen eines Monats nach Bekanntgabe möglich.\n"
        )
        [verified] = read(text, INTEREST_OBJECTION, kind="tax_assessment")
        result = computed(verified, _tax_office(date(2026, 3, 12)))
        # posted Thu 12 Mar: delivered Mon 16 Mar, one month → Thu 16 Apr; from Mon 16 Mar: Fri 20 Mar → Mon 20 Apr
        assert result.due_date == "2026-04-16"
        assert result.conflict
        receipt = result.receipt
        assert receipt is not None and receipt.confidence == "low"
        [warning] = [w for w in receipt.warnings if "gives two dates for itself" in w]
        assert "Thu 12 Mar 2026" in warning and "Mon 16 Mar 2026" in warning and "Mon 20 Apr 2026" in warning
        assert needs_check_after(verified, result)

    check_rows(A_HEADER_DATE_AFTER_THE_ONE_READ_IS_NAMED_AND_THE_EARLIER_DATE_KEPT, check)


A_DATE_IN_THE_LETTERS_BODY_IS_NOT_ITS_OWN_DATE = [
    "Bescheid   Datum\nVorauszahlungen   02.03.2026",
    "Bescheid über Vorauszahlungen · Datum: 02.03.2026",
]


def test_a_date_in_the_letters_body_is_not_its_own_date() -> None:
    """Only the header's label counts — never a "Datum" in the letter's body (a table of earlier
    decisions, the old invoice a reminder lists), which would count the period from long before."""

    def check(table: str) -> None:
        body = (
            "Sehr geehrte Damen und Herren,\n"
            f"{table}\n"
            "mit Bescheid vom 12.03.2026 setzen wir Zinsen in Höhe von 12,00 EUR fest.\n"
            "Einspruch ist binnen eines Monats nach Bekanntgabe möglich.\n"
        )
        [unlabelled] = read(f"Finanzamt Musterstadt\nMusterstadt, 16.03.2026\n{body}", INTEREST_OBJECTION)
        assert {rival.letter_date for rival in unlabelled.rivals} == {date(2026, 3, 12)}
        [labelled] = read(f"Finanzamt Musterstadt\nDatum: 16.03.2026\n{body}", INTEREST_OBJECTION)
        assert {rival.letter_date for rival in labelled.rivals} == {date(2026, 3, 16), date(2026, 3, 12)}
        result = computed(labelled, _tax_office(date(2026, 3, 12)))
        assert result.due_date == "2026-04-16" and result.conflict
        assert "Mon 16 Mar 2026" in _said(result) and "Mon 2 Mar 2026" not in _said(result)

    check_rows(A_DATE_IN_THE_LETTERS_BODY_IS_NOT_ITS_OWN_DATE, check)


def test_only_the_first_header_date_that_reads_one_way_is_the_letters() -> None:
    def header_dates(header: str) -> list[date | None]:
        page = (1, f"Studienwerk Muster\n{header}\nDear Ms Muster,\nThank you.\n", [], "text")
        return [statement.letter_date for statement in letter_statements([page]) if statement.letter_date]

    assert header_dates("Date: 16/03/2026") == [date(2026, 3, 16)]
    assert header_dates("Date: 07/08/2026") == []  # 7 Aug or 8 Jul: it can't be told
    assert header_dates("Date: 16/03/2026\nDate: 18/03/2026") == [date(2026, 3, 16)]


# --------------------------------------------------------------------------------------------------
# the widened check: what must never be a second date
# --------------------------------------------------------------------------------------------------


def _alone(verified: VerifiedItem, ctx: RuleContext) -> ComputedDate:
    """The to-do's date as the reading gives it, without the letter's other statements."""
    return computed(VerifiedItem(verified.item, verified.evidence, verified.reasons, verified.slot_key), ctx)


HOW_LONG_A_DOCUMENT_IS_VALID_OR_AN_OPTIONAL_DAY_IS_NO_SECOND_SEND_BY_DATE = [
    pytest.param(
        "Die Schulbescheinigung Ihres Kindes gilt nur bis zum 30.09.2026. Bitte reichen Sie eine aktuelle "
        "Schulbescheinigung bis zum 31.10.2026 ein.",
        "Bitte reichen Sie eine aktuelle Schulbescheinigung bis zum 31.10.2026 ein.",
        "2026-10-31",
        id="certificate-valid-until",
    ),
    pytest.param(
        "Ihr Nachweis über die Krankenversicherung ist bis zum 30.09.2026 gültig. Bitte legen Sie uns einen "
        "neuen Nachweis bis zum 31.10.2026 vor.",
        "Bitte legen Sie uns einen neuen Nachweis bis zum 31.10.2026 vor.",
        "2026-10-31",
        id="proof-valid-until",
    ),
    pytest.param(
        "Ihre Arbeitsunfähigkeitsbescheinigung gilt bis zum 15.09.2026.\n"
        "Bitte reichen Sie die fehlenden Unterlagen bis zum 30.09.2026 ein.",
        "Bitte reichen Sie die fehlenden Unterlagen bis zum 30.09.2026 ein.",
        "2026-09-30",
        id="sick-note-valid-until",
    ),
    pytest.param(
        "Bitte reichen Sie die fehlenden Unterlagen bis zum 30.09.2026 ein.\n"
        "Unterlagen, die bis zum 15.09.2026 eingehen, bearbeiten wir noch im September.",
        "Bitte reichen Sie die fehlenden Unterlagen bis zum 30.09.2026 ein.",
        "2026-09-30",
        id="handled-first",
    ),
    pytest.param(
        "Bitte reichen Sie Ihre Steuererklärung bis zum 31.07.2026 ein.\n"
        "Wird die Erklärung von einem Steuerberater erstellt, verlängert sich die Abgabefrist bis zum "
        "01.03.2027.",
        "Bitte reichen Sie Ihre Steuererklärung bis zum 31.07.2026 ein.",
        "2026-07-31",
        id="adviser",
    ),
]


def test_how_long_a_document_is_valid_or_an_optional_day_is_no_second_send_by_date() -> None:
    """A certificate's validity, an earlier day documents are handled by, the longer period with
    a tax adviser — none is a second day to send the documents by."""

    def check(text: str, quote: str, due: str) -> None:
        own = fixed(quote, due, nature="declaration")
        [verified] = read(f"Familienkasse Musterstadt, 01.09.2026\n{text}\n", own, kind="authority_letter")
        assert verified.rivals == ()
        result = computed(verified, company(date(2026, 9, 1)))
        assert result.due_date == due and not result.conflict

    check_rows(HOW_LONG_A_DOCUMENT_IS_VALID_OR_AN_OPTIONAL_DAY_IS_NO_SECOND_SEND_BY_DATE, check)


CANCEL_BY = "Ihre Kündigung muss uns bis zum 30.09.2026 vorliegen."


A_CONTRACTS_TERM_OR_SERVICE_END_IS_NO_SECOND_CANCELLATION_DEADLINE = [
    pytest.param(
        f"{CANCEL_BY}\nDer Versicherungsschutz besteht bis zum 31.12.2026, wenn Sie kündigen.",
        CANCEL_BY,
        id="cover-lasts",
    ),
    pytest.param(
        f"{CANCEL_BY}\nBei Kündigung werden Sie bis zum 31.12.2026 weiter beliefert.",
        CANCEL_BY,
        id="supply-goes-on",
    ),
    pytest.param(
        f"{CANCEL_BY}\nNach Ihrer Kündigung können Sie das Studio bis zum 31.12.2026 weiter nutzen.",
        CANCEL_BY,
        id="use-goes-on",
    ),
    pytest.param(
        "Your cancellation must reach us by 30 September 2026.\n"
        "If you cancel, your service continues until 31 December 2026.",
        "Your cancellation must reach us by 30 September 2026.",
        id="service-continues",
    ),
    pytest.param(
        "Your cancellation must reach us by 30 September 2026.\n"
        "Your contract runs until 31 December 2026 and will then terminate automatically.",
        "Your cancellation must reach us by 30 September 2026.",
        id="contract-runs",
    ),
    pytest.param(
        f"{CANCEL_BY}\nIhr Preis ist bis zum 31.03.2027 garantiert und kann bis dahin nicht gekündigt werden.",
        CANCEL_BY,
        id="price-guaranteed",
    ),
    pytest.param(
        "Ihr Vertrag läuft bis zum 31.12.2026; eine Kündigung muss bis zum 30.09.2026 bei uns eingehen.",
        "eine Kündigung muss bis zum 30.09.2026 bei uns eingehen",
        id="term-then-notice",
    ),
    pytest.param(
        "Wenn Sie nicht bis zum 30.09.2026 kündigen, verlängert sich der Vertrag bis zum 30.09.2027.",
        "Wenn Sie nicht bis zum 30.09.2026 kündigen",
        id="renewal",
    ),
    pytest.param(
        "Mindestlaufzeit bis 31.12.2026, Kündigung bis 30.09.2026",
        "Kündigung bis 30.09.2026",
        id="minimum-term",
    ),
]


def test_a_contracts_term_or_service_end_is_no_second_cancellation_deadline() -> None:
    """How long cover, supply, a term or a price lasts — even in a sentence that speaks of
    cancelling — is not the day a cancellation must arrive by."""

    def check(text: str, quote: str) -> None:
        own = fixed(quote, "2026-09-30", nature="notice")
        [verified] = read(f"Muster Versicherung AG, 01.06.2026\n{text}\n", own, kind="contract")
        assert verified.rivals == ()
        result = computed(verified, company(date(2026, 6, 1)))
        assert result.due_date == "2026-09-30" and not result.conflict

    check_rows(A_CONTRACTS_TERM_OR_SERVICE_END_IS_NO_SECOND_CANCELLATION_DEADLINE, check)


def _box(text: str, x0: float, y0: float) -> list[Any]:
    """A word's box on a page (text, x0, y0, x1, y1), one character ≈ 0.01 of the page wide."""
    return [text, x0, y0, x0 + 0.01 * len(text), y0 + 0.012]


def test_an_old_invoices_date_in_a_reminders_table_is_not_its_own() -> None:
    """A reminder dated in its first line ("Musterstadt, 01.09.2026", no salutation) lists the
    invoice in a table — "Rechnungsnummer | Datum" over "RE-2026-123 | 14.07.2026". Counted from that
    date, the payment "7 Tage nach Zugang dieses Schreibens" was due on 21 Jul, before the letter itself."""
    quote = "Bitte zahlen Sie den Betrag innerhalb von 7 Tagen nach Zugang dieses Schreibens."
    text = (
        "Inkasso Muster GmbH\nMusterstadt, 01.09.2026\nRechnungsnummer | Datum\nRE-2026-123 | 14.07.2026\n"
        f"Offener Betrag 120,00 EUR. {quote}\n"
    )
    own = item(quote, money=120.0, type="relative", amount=7, unit="days", anchor="receipt", nature="payment")
    words = [_box("Datum", 0.4, 0.30), _box("14.07.2026", 0.4, 0.32)]
    reading = DocumentExtraction(kind="dunning", title="Letter", summary="s", explanation="e", items=[own])
    [verified] = verify_extraction("doc_x", reading, [(1, text, words, "text")]).items
    assert not any(rival.letter_date for rival in verified.rivals)
    ctx = replace(company(date(2026, 9, 1)), letter_kind="dunning")
    result = computed(verified, ctx)
    assert result.due_date == "2026-09-08" and not result.conflict


ANOTHER_DECISIONS_OR_AN_OFFENCES_DATE_IS_NOT_THE_LETTERS = [
    pytest.param(
        "Datum des Bescheids: 10.08.2026\nDatum: 25.09.2026",
        date(2026, 9, 25),
        "vwvfg",
        id="the-decision-ruled-on",
    ),
    pytest.param(
        "Datum: 28.08.2026\nTatort: Hauptstraße 5   Datum: 14.08.2026   Uhrzeit: 14:32",
        date(2026, 8, 28),
        "vwvfg",
        id="an-offence-after-the-header",
    ),
    pytest.param(
        "Tatort: Hauptstraße 5   Datum: 14.08.2026   Uhrzeit: 14:32",
        date(2026, 8, 28),
        "vwvfg",
        id="an-offence-in-the-header",
    ),
]


def test_another_decisions_or_an_offences_date_is_not_the_letters() -> None:
    """A Widerspruchsbescheid's "Datum des Bescheids" names the decision it rules on; a
    fine's "Tatort … Datum … Uhrzeit" names the offence. Counted from either, the Klage or the Einspruch was
    weeks too early."""

    def check(header: str, letter: date, scope: str) -> None:
        text = (
            f"Landratsamt Musterkreis\n{header}\n"
            "Sehr geehrte Damen und Herren,\n"
            "Einspruch ist binnen eines Monats nach Bekanntgabe möglich.\n"
        )
        [verified] = read(text, INTEREST_OBJECTION, kind="authority_letter")
        ctx = RuleContext(today=letter, document_date=letter, delivery_scope=scope)
        result = computed(verified, ctx)
        assert result.due_date == _alone(verified, ctx).due_date and not result.conflict

    check_rows(ANOTHER_DECISIONS_OR_AN_OFFENCES_DATE_IS_NOT_THE_LETTERS, check)


def test_a_claims_table_in_a_court_order_is_not_its_date_for_the_laws_deadline() -> None:
    """A Mahnbescheid without a salutation lists the claim "Kaufvertrag   500,00 EUR
    12.03.2026" under "Hauptforderung   Betrag   Datum" — the date is in the column, but it is the
    contract's: the § 692 ZPO deadline still counts from the letter's own date."""
    from ordnung.ingest.conflicts import law_rivals, settle_law
    from ordnung.rules import compute_due
    from ordnung.rules.routing import derived_deadlines

    text = (
        "Amtsgericht Hagen - Zentrales Mahngericht\nMahnbescheid\nHagen, 01.09.2026\n"
        "Hauptforderung   Betrag   Datum\nKaufvertrag   500,00 EUR   12.03.2026\n"
        "Sie können binnen zwei Wochen seit der Zustellung Widerspruch erheben.\n"
    )
    words = [_box("Datum", 0.7, 0.30), _box("12.03.2026", 0.7, 0.32)]
    [order] = derived_deadlines("court_payment_order", end=None, letter_date=date(2026, 9, 1))
    ctx = RuleContext(today=date(2026, 9, 2), document_date=date(2026, 9, 1), court=True)
    rivals = law_rivals(order.spec, [(1, text, words, "text")])
    receipt = compute_due(order.spec, ctx, postal_buffer_days=BUFFER)
    assert rivals == () and settle_law(receipt, order.spec, rivals, ctx, postal_buffer_days=BUFFER) is None


A_DATE_NEAR_THE_HEADER_LABEL_THAT_IS_NOT_ITS_VALUE_IS_NOT_THE_LETTERS = [
    pytest.param("Ihr Termin / Datum: 20.10.2026", [], id="appointment"),
    pytest.param("Ihr Termin   Datum: 20.10.2026", [], id="appointment-column"),
    pytest.param(
        "Zustelldatum   Datum\n15.09.2026",
        [_box("Zustelldatum", 0.1, 0.2), _box("Datum", 0.6, 0.2), _box("15.09.2026", 0.1, 0.22)],
        id="another-column",
    ),
    pytest.param("Zustelldatum   Datum\n15.09.2026", [], id="no-boxes"),
    pytest.param(
        "Datum\nIhr Schreiben vom 15.09.2026",
        [_box("Datum", 0.6, 0.2), _box("15.09.2026", 0.6, 0.22)],
        id="after-vom",
    ),
    pytest.param(
        "Datum\n15.09.2026 Eingang",
        [_box("Datum", 0.6, 0.2), _box("15.09.2026", 0.6, 0.22)],
        id="not-ending-its-line",
    ),
]


def test_a_date_near_the_header_label_that_is_not_its_value_is_not_the_letters() -> None:
    """An appointment's date, a date under another column, after "vom" or not
    ending the label's next line is never read as the letter's own date."""

    def check(header: str, words: list[Any]) -> None:
        page = (1, f"Stadt Musterstadt\n{header}\nSehr geehrte Damen und Herren,\nDanke.\n", words, "text")
        assert [statement for statement in letter_statements([page]) if statement.letter_date] == []

    check_rows(A_DATE_NEAR_THE_HEADER_LABEL_THAT_IS_NOT_ITS_VALUE_IS_NOT_THE_LETTERS, check)


def test_a_column_label_with_its_value_right_under_it_is_the_letters_date() -> None:
    """The column layout of a printed letter: "… 44135 Musterstadt   Datum" over "Lindenweg 12   27.03.2026",
    the date right under the label on the page — and its evidence quotes the page's own line."""
    page = (
        1,
        "Stadt Musterstadt · Rathausplatz 1 · 44135 Musterstadt   Datum\nLindenweg 12   27.03.2026\n"
        "Sehr geehrte Damen und Herren,\nDanke.\n",
        [_box("Datum", 0.7, 0.2), _box("27.03.2026", 0.7, 0.22)],
        "text",
    )
    [header] = [statement for statement in letter_statements([page]) if statement.letter_date]
    assert header.letter_date == date(2026, 3, 27) and header.quote == "Lindenweg 12 27.03.2026"


def test_a_header_ends_at_the_letters_first_sentence_without_a_salutation() -> None:
    """A letter without a salutation — its header ends with its first sentence, so a
    "Datum:" after it (a receipt it confirms) is not the letter's date."""
    page = (
        1,
        "Stadtwerke Musterstadt\nKundennummer 4711\nWir bestätigen den Eingang Ihrer Unterlagen. Vielen Dank.\n"
        "Datum: 15.09.2026\n",
        [],
        "text",
    )
    assert [statement for statement in letter_statements([page]) if statement.letter_date] == []
    page = (
        1,
        "Stadtwerke Musterstadt\nDatum: 15.09.2026\nWir bestätigen den Eingang Ihrer Unterlagen.\n",
        [],
        "text",
    )
    assert [statement.letter_date for statement in letter_statements([page]) if statement.letter_date] == [
        date(2026, 9, 15)
    ]


def test_an_optional_day_in_the_to_dos_own_sentence_leaves_the_date_to_the_reading() -> None:
    """A "möglichst bis" in the to-do's own sentence: which date must be met is the reading's to
    tell, so the letter's other date is no rival."""
    quote = "Bitte reichen Sie die fehlenden Unterlagen möglichst bis zum 20.03.2026 ein."
    text = f"Beispiel Versicherung AG, 02.03.2026\n{quote}\nFrist für die Unterlagen: 27.03.2026\n"
    [verified] = read(text, fixed(quote, "2026-03-20", nature="declaration"), kind="other")
    assert verified.rivals == ()
    assert not computed(verified, company(date(2026, 3, 2))).conflict


def test_a_letter_date_far_from_the_one_read_or_a_date_before_the_letter_is_never_kept() -> None:
    """A date the letter gives for itself weeks from the one read is another's; and no rival
    ever moves a date before the letter's own date as read."""
    text = (
        "Finanzamt Musterstadt\nDatum: 16.02.2026\nSehr geehrte Damen und Herren,\n"
        "Einspruch ist binnen eines Monats nach Bekanntgabe möglich.\n"
    )
    [verified] = read(text, INTEREST_OBJECTION, kind="tax_assessment")
    assert {rival.letter_date for rival in verified.rivals} == {date(2026, 2, 16)}
    result = computed(verified, _tax_office(date(2026, 3, 12)))  # 24 days apart: not the letter's
    assert result.due_date == "2026-04-16" and not result.conflict

    quote = "Bitte zahlen Sie innerhalb von 3 Tagen nach dem Datum dieses Schreibens."
    text = f"Muster GmbH\nDatum: 02.03.2026\nSehr geehrte Damen und Herren,\n{quote}\n"
    own = item(quote, type="relative", amount=3, unit="days", anchor="document_date", nature="payment")
    [verified] = read(text, own)
    assert {rival.letter_date for rival in verified.rivals} == {date(2026, 3, 2)}
    result = computed(verified, company(date(2026, 3, 12)))  # from 2 Mar: Thu 5 Mar, before the letter
    assert result.due_date == "2026-03-16" and not result.conflict


A_DECLARATION_DATE_WITHOUT_THE_ACT_IT_IS_THE_LAST_DAY_FOR_IS_NO_RIVAL = [
    pytest.param(
        "Die Bescheinigungen, die Sie einreichen, müssen bis zum 30.09.2026 gültig sein.",
        "Bitte reichen Sie die Bescheinigungen bis zum 31.10.2026 ein.",
        {"type": "fixed", "date": "2026-10-31"},
        id="valid-until",
    ),
    pytest.param(
        "Wir benötigen die Unterlagen für die Zeit bis zum 15.09.2026.",
        "Bitte reichen Sie die Unterlagen bis zum 31.10.2026 ein.",
        {"type": "fixed", "date": "2026-10-31"},
        id="covers-until",
    ),
    pytest.param(
        "Unterlagen, die Sie einreichen, bleiben 6 Monate nach Zugang dieses Schreibens gültig.",
        "Bitte reichen Sie die Unterlagen innerhalb von 4 Wochen nach Zugang dieses Schreibens ein.",
        {"type": "relative", "amount": 4, "unit": "weeks", "anchor": "receipt"},
        id="valid-for-a-period",
    ),
    pytest.param(
        "Wir prüfen die Unterlagen innerhalb von 10 Tagen nach Zugang dieses Schreibens.",
        "Bitte reichen Sie die Unterlagen innerhalb von 4 Wochen nach Zugang dieses Schreibens ein.",
        {"type": "relative", "amount": 4, "unit": "weeks", "anchor": "receipt"},
        id="checked-within",
    ),
]


def test_a_declaration_date_without_the_act_it_is_the_last_day_for_is_no_rival() -> None:
    def check(other: str, quote: str, spec: dict[str, Any]) -> None:
        own = item(quote, kind="deadline", nature="declaration", **spec)
        [verified] = read(
            f"Familienkasse Musterstadt, 01.09.2026\n{quote}\n{other}\n", own, kind="authority_letter"
        )
        assert verified.rivals == ()

    check_rows(A_DECLARATION_DATE_WITHOUT_THE_ACT_IT_IS_THE_LAST_DAY_FOR_IS_NO_RIVAL, check)


def test_a_cancellation_named_after_the_date_in_another_clause_is_no_notice_deadline() -> None:
    """ "Bitte senden Sie uns die Geräte bis zum 31.12.2026 zurück, wenn Sie gekündigt haben": the date is
    for the devices, the cancellation only its condition."""
    text = (
        f"Muster Kabel GmbH, 01.06.2026\n{CANCEL_BY}\n"
        "Bitte senden Sie uns die Geräte bis zum 31.12.2026 zurück, wenn Sie gekündigt haben.\n"
    )
    [verified] = read(text, fixed(CANCEL_BY, "2026-09-30", nature="notice"), kind="contract")
    assert verified.rivals == ()


A_TABLES_OR_AN_APPOINTMENTS_DATE_COLUMN_IS_NOT_THE_LETTERS_DATE = [
    pytest.param(
        "Muster GmbH\nArtikel   Menge   Preis\nKabel   2   10,00 EUR\nDatum: 05.09.2026\n",
        [],
        id="after-a-table",
    ),
    pytest.param(
        "Muster GmbH\nRechnung   Betrag   Datum\nRE-1   120,00 EUR   05.09.2026\nSehr geehrte Damen und Herren,\n",
        [_box("Datum", 0.7, 0.2), _box("05.09.2026", 0.7, 0.22)],
        id="table-column",
    ),
    pytest.param(
        "Muster GmbH\nIhr Termin   Datum\n10:30 Uhr   20.10.2026\nSehr geehrte Damen und Herren,\n",
        [_box("Datum", 0.7, 0.2), _box("20.10.2026", 0.7, 0.22)],
        id="appointment-column",
    ),
]


def test_a_tables_or_an_appointments_date_column_is_not_the_letters_date() -> None:
    def check(text: str, words: list[Any]) -> None:
        assert [
            statement for statement in letter_statements([(1, text, words, "text")]) if statement.letter_date
        ] == []

    check_rows(A_TABLES_OR_AN_APPOINTMENTS_DATE_COLUMN_IS_NOT_THE_LETTERS_DATE, check)


# --------------------------------------------------------------------------------------------------
# Through the pipeline, and when the letter's dates are recomputed
# --------------------------------------------------------------------------------------------------

TWO_DATES_LETTER = Letter(
    marker="Rechnung Nr. DM-77",
    pages=(
        (
            "Druckerei Muster GmbH · Satzweg 1 · 12345 Musterstadt",
            "SPECIMEN",
            "Musterstadt, 02.03.2026",
            "Rechnung Nr. DM-77",
            "Bitte überweisen Sie den Rechnungsbetrag von 120,00 EUR",
            "binnen 14 Tagen nach dem Rechnungsdatum.",
            "Zahlbar bis: 23.03.2026",
        ),
    ),
    payload={
        "kind": "invoice",
        "area": "money",
        "title": "Print order",
        "sender": {"name": "Druckerei Muster GmbH", "kind": "company"},
        "document_date": "2026-03-02",
        "summary": "Druckerei Muster bills 120.00 EUR.",
        "explanation": "Pay the bill.",
        "items": [
            {
                "kind": "payment",
                "title": "Pay the print order",
                "date": {
                    "type": "fixed",
                    "date": "2026-03-23",
                    "nature": "payment",
                    "text": "Zahlbar bis: 23.03.2026",
                },
                "amount": 120.0,
                "currency": "EUR",
                "direction": "out",
                "quote": "Zahlbar bis: 23.03.2026",
            }
        ],
    },
)


def _router() -> ApiRouter:
    router = ApiRouter()
    router.letters = (TWO_DATES_LETTER, *router.letters)
    router.payloads[TWO_DATES_LETTER.marker] = TWO_DATES_LETTER.extraction()
    return router


async def test_a_letter_with_two_dates_is_filed_with_the_earlier_and_stays_so(data_dir: Path) -> None:
    clock.set_today("2026-03-04")
    try:
        async with api_for(data_dir, router=_router()) as api:
            body = await api.upload(("druck.pdf", TWO_DATES_LETTER.pdf()))
            await api.read_all()
            doc_id = body["documents"][0]["id"]
            store = api.ctx.store
            [stored] = [i for i in store.list_items(doc_id=doc_id) if i.origin == "extracted"]
            assert stored.due_date == "2026-03-16"
            assert stored.computation is not None and stored.computation.confidence == "low"
            assert needs_check(stored)
            document = store.get_document(doc_id)
            assert document is not None and document.status == "needs_review"

            # confirming the arrival day recomputes the dates: the earlier one stays, still "Please check"
            patched = await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-03-03"})
            assert patched.status_code == 200
            [again] = [i for i in store.list_items(doc_id=doc_id) if i.origin == "extracted"]
            assert again.due_date == "2026-03-16"
            assert again.computation is not None and CONFLICTING_DATES in again.computation.rule_ids
            assert needs_check(again)

            # a letter read before the check: recomputing its dates settles them and marks the to-do
            evidence = [e.model_copy(update={"value_consistent": True}) for e in again.evidence]
            store.update_item(again.id, evidence=evidence, due_date="2026-03-23", computation=None)
            document = store.get_document(doc_id)
            assert document is not None
            recompute_document_items(store, document, date(2026, 3, 4))
            settled = store.get_item(again.id)
            assert settled is not None and settled.due_date == "2026-03-16"
            assert needs_check(settled)
    finally:
        clock.set_today(None)


DISMISSAL_TWO_DATES = Letter(
    marker="Kündigung Ihres Arbeitsverhältnisses PN-4471",
    pages=(
        (
            "Café Kranz GmbH · Marktplatz 3 · 12345 Musterstadt",
            "SPECIMEN",
            "Musterstadt, 24.09.2026",
            "Kündigung Ihres Arbeitsverhältnisses PN-4471",
            "Sehr geehrte Frau Rivera,",
            "mit diesem Schreiben vom 21.09.2026",
            "kündigen wir das Arbeitsverhältnis fristgerecht zum 31.12.2026.",
        ),
    ),
    payload={
        "kind": "employment",
        "area": "work",
        "title": "Dismissal by Café Kranz",
        "sender": {"name": "Café Kranz GmbH", "kind": "employer"},
        "document_date": "2026-09-24",
        "summary": "Your employer ends your job on 31 Dec 2026.",
        "explanation": "Your job ends.",
        "items": [],
        "change": {
            "type": "termination_by_provider",
            "effective_date": "2026-12-31",
            "quote": "kündigen wir das Arbeitsverhältnis fristgerecht zum 31.12.2026",
        },
        "urgency": "high",
    },
)


async def test_a_deadline_the_law_adds_counts_from_the_earlier_of_the_letters_two_dates(
    data_dir: Path,
) -> None:
    """A dismissal dated 24 Sep in its header and 21 Sep in its text: the three weeks for the court action
    (§ 4 KSchG) count from its arrival — unknown, so from its date, the earlier one: Mon 12 Oct, not Thu 15
    Oct. The receipt says why, the warning names both and the to-do is "Please check"; the registration
    (three months before the end) doesn't depend on the letter's date and stays as it is."""
    router = ApiRouter()
    router.letters = (DISMISSAL_TWO_DATES, *router.letters)
    router.payloads[DISMISSAL_TWO_DATES.marker] = DISMISSAL_TWO_DATES.extraction()
    clock.set_today("2026-09-26")
    try:
        async with api_for(data_dir, router=router) as api:
            body = await api.upload(("kuendigung.pdf", DISMISSAL_TWO_DATES.pdf()))
            await api.read_all()
            doc_id = body["documents"][0]["id"]
            store = api.ctx.store
            document = store.get_document(doc_id)
            assert document is not None and document.kind == "dismissal"
            rules = {item.slot_key: item for item in store.list_items(doc_id=doc_id) if item.origin == "rule"}
            court, register = rules["rule:kschg_4"], rules["rule:sgb3_38"]
            assert court.due_date == "2026-10-12"
            receipt = court.computation
            assert (
                receipt is not None and receipt.confidence == "low" and CONFLICTING_DATES in receipt.rule_ids
            )
            [warning] = [w for w in receipt.warnings if "gives two dates for itself" in w]
            assert (
                "Mon 21 Sep 2026" in warning and "Thu 24 Sep 2026" in warning and "Thu 15 Oct 2026" in warning
            )
            assert (
                receipt.steps[-1].rule_id == CONFLICTING_DATES and "The law counts" in receipt.steps[-1].label
            )
            assert needs_check(court) and court.evidence and not court.evidence[0].value_consistent
            assert register.due_date == "2026-09-30" and not needs_check(register)
            assert document.status == "needs_review"

            # recomputing the letter's dates (a changed region or postal buffer) keeps the earlier, still flagged
            recompute_document_items(store, document, date(2026, 9, 26))
            again = store.get_item(court.id)
            assert again is not None and again.due_date == "2026-10-12" and needs_check(again)
            assert again.computation is not None and CONFLICTING_DATES in again.computation.rule_ids

            # the person corrects the letter's date to the one in its text: one date, nothing to check
            patched = await api.client.patch(f"/api/documents/{doc_id}", json={"doc_date": "2026-09-21"})
            assert patched.status_code == 200
            corrected = store.get_item(court.id)
            assert corrected is not None and corrected.due_date == "2026-10-12" and not needs_check(corrected)
            assert (
                corrected.computation is not None and CONFLICTING_DATES not in corrected.computation.rule_ids
            )

            # once its arrival is confirmed, the law counts from that day: one date, nothing to check
            patched = await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-25"})
            assert patched.status_code == 200
            after = store.get_item(court.id)
            assert after is not None and after.due_date == "2026-10-16"
            assert after.computation is not None and CONFLICTING_DATES not in after.computation.rule_ids
            assert not needs_check(after)
    finally:
        clock.set_today(None)


# --------------------------------------------------------------------------------------------------
# More ways a letter asks for its money
# --------------------------------------------------------------------------------------------------

PAYMENT_WORDINGS = [
    # (the sentence, the date it gives on an invoice of Mon 2 Mar 2026)
    ("Wir freuen uns, wenn Sie den Betrag innerhalb von 10 Tagen ab Ausstellung bezahlen.", "2026-03-12"),
    ("Bitte begleichen Sie die Rechnung innerhalb von zwei Wochen ab Ausstellungsdatum.", "2026-03-16"),
    ("Bitte zahlen Sie binnen zehn Arbeitstagen nach Rechnungsdatum.", "2026-03-16"),
    ("Zahlbar innerhalb von 10 Tagen.", "2026-03-12"),
    ("Zahlungsziel: 10 Tage netto", "2026-03-12"),
    ("Der Betrag ist innerhalb von 10 Tagen auf unser Konto zu überweisen.", "2026-03-12"),
    ("Wir bitten Sie, die Rechnung innerhalb von 10 Tagen zu bezahlen.", "2026-03-12"),
    ("Bitte prüfen Sie die Rechnung und zahlen Sie den Betrag innerhalb von 10 Tagen.", "2026-03-12"),
    (
        "Bitte überweisen Sie das Geld für die Lieferung innerhalb von 10 Tagen und senden Sie uns den Beleg.",
        "2026-03-12",
    ),
    ("Payment is due within 10 days.", "2026-03-12"),
    # an amount, an aside in brackets or "spätestens" between the words and the period
    ("Bitte überweisen Sie den Gesamtbetrag von 1.240,50 € innerhalb von 10 Tagen.", "2026-03-12"),
    (
        "Bitte überweisen Sie den Gesamtbetrag von 87,30 € (inkl. MwSt.) innerhalb von 10 Tagen.",
        "2026-03-12",
    ),
    ("Wir bitten um Zahlung des Rechnungsbetrags von 87,30 EUR binnen 10 Tagen.", "2026-03-12"),
    ("Fällig sofort, spätestens innerhalb von 10 Tagen.", "2026-03-12"),
    ("Please pay EUR 87.30 within 10 days.", "2026-03-12"),
    # goods named beside a period that says what it counts from
    ("Please pay for the parts delivered within 10 days of the invoice date.", "2026-03-12"),
    ("Parts delivered in February are to be paid within 10 days of the invoice date.", "2026-03-12"),
    ("Bezahlen Sie bitte bis zum 12.03.2026.", "2026-03-12"),
    ("Wir bitten um Zahlung bis zum 12.03.2026.", "2026-03-12"),
    ("Wir erwarten Ihre Überweisung bis zum 12.03.2026.", "2026-03-12"),
    ("Bitte gleichen Sie den Betrag bis zum 12.03.2026 aus.", "2026-03-12"),
    ("Der Betrag muss bis zum 12.03.2026 auf unserem Konto sein.", "2026-03-12"),
    ("Bitte entrichten Sie den Betrag bis zum 12.03.2026.", "2026-03-12"),
    ("Zahlungseingang bis spätestens 12.03.2026", "2026-03-12"),
]


def test_other_words_for_a_payment_date_are_read_too() -> None:
    """The slip says 23 March, the letter's own sentence 12 or 16 March: the earlier counts, both are named."""

    def check(sentence: str, due: str) -> None:
        text = f"Musterstadt, 02.03.2026\nRechnung Nr. FW-19\n{sentence}\nZahlbar bis: 23.03.2026\n"
        [verified] = read(text, fixed("Zahlbar bis: 23.03.2026", "2026-03-23"))
        ctx = replace(company(date(2026, 3, 2)), letter_kind="invoice")
        result = computed(verified, ctx)
        assert (result.due_date, result.conflict) == (due, True)

    check_rows(PAYMENT_WORDINGS, check)


def test_a_total_with_its_tax_does_not_hide_the_payment_period_below_it() -> None:
    """The lines above "Gesamtbetrag inkl. MwSt." speak of a discount, instalments paid or work done: they belong to
    another sentence than "Zahlbar innerhalb von 10 Tagen", whose 12 March counts before the slip's 23 March."""
    above = (
        "Verbrauchskosten 700,00 EUR\nabzüglich geleisteter Abschläge 581,00 EUR",
        "Treuerabatt 10,00 EUR",
        "Die Heizung wurde am 24.02.2026 gewartet",
    )
    totals = ("Gesamtbetrag inkl. MwSt. 119,00 EUR", "100,00 EUR zzgl. MwSt.\nSumme 119,00 EUR")
    payable = ("Zahlbar innerhalb von 10 Tagen nach Rechnungsdatum.", "Zahlbar bis 12.03.2026.")

    def check(lines: str, total: str, sentence: str) -> None:
        text = f"Musterstadt, 02.03.2026\nRechnung Nr. FW-19\n{lines}\n{total}\n{sentence}\nFällig am: 23.03.2026\n"
        [verified] = read(text, fixed("Fällig am: 23.03.2026", "2026-03-23"))
        ctx = replace(company(date(2026, 3, 2)), letter_kind="invoice")
        result = computed(verified, ctx)
        assert (result.due_date, result.conflict) == ("2026-03-12", True)

    check_rows(list(product(above, totals, payable)), check)


def test_a_payment_asked_for_with_its_tax_keeps_the_period_after_it() -> None:
    """ "inkl. MwSt." ends no sentence in a request to pay, however it is worded: the 12 March after it counts before the
    slip's 23 March, and both are named."""
    requests = (
        "Wir bitten um Zahlung des Betrags von 119,00 € inkl. MwSt. {}.",
        "Wir bitten um Überweisung von 119,00 € (inkl. MwSt.) {}.",
        "Wir erwarten Ihre Zahlung von 119,00 € inkl. MwSt. {}.",
        "Zu zahlen sind 119,00 € zzgl. Versand {}.",
        "Der Betrag von 119,00 € inkl. MwSt. ist {} zu überweisen.",
        "Please pay EUR 119.00 inkl. MwSt. {}.",
        # the tax by its rate or its sum, in words, or with the postage
        "Bitte überweisen Sie 119,00 € inkl. 19 % USt. {}.",
        "Wir bitten um Zahlung von 119,00 € inkl. 19 % MwSt. (19,00 €) {}.",
        "Wir bitten um Zahlung von 119,00 € inklusive der gesetzlichen Mehrwertsteuer {}.",
        "Zahlbar sind 119,00 € zzgl. Versandkosten und MwSt. {}.",
        "Bitte überweisen Sie 119,00 € einschl. 19 % MwSt. {}.",
        "Wir bitten um Zahlung von 119,00 € einschl. MwSt. {}.",
        "Wir bitten um Zahlung von 119,00 € inkl. gesetzl. USt. {}.",
        "Wir erwarten Ihre Zahlung von 119,00 € incl. MWSt. {}.",
        "Bitte überweisen Sie 119,00 € inkl. MwSt. (19 %) {}.",
        "Zahlbar sind 119,00 € inkl. Umsatzsteuer (19 %) {}.",
    )

    def check(request: str, period: str) -> None:
        text = (
            f"Musterstadt, 02.03.2026\nRechnung Nr. FW-19\n{request.format(period)}\nFällig am: 23.03.2026\n"
        )
        [verified] = read(text, fixed("Fällig am: 23.03.2026", "2026-03-23"))
        ctx = replace(company(date(2026, 3, 2)), letter_kind="invoice")
        result = computed(verified, ctx)
        assert (result.due_date, result.conflict) == ("2026-03-12", True)

    check_rows(
        list(
            product(
                requests,
                (
                    "innerhalb von 10 Tagen nach Rechnungsdatum",
                    "bis zum 12.03.2026",
                    "innerhalb von 10 Tagen",
                    "binnen zehn Tagen",
                ),
            )
        ),
        check,
    )


NO_PAYMENT_DATES = [
    # the sender pays
    "Wir werden den Betrag bis zum 12.03.2026 auf Ihr Konto überweisen.",
    "Ihr Guthaben erstatten wir innerhalb von 10 Tagen; Sie müssen nichts bezahlen.",
    # a condition, a discount, a period that starts with something else, the letter's own date
    "Wenn Sie nicht innerhalb von 10 Tagen zahlen, berechnen wir Mahngebühren.",
    "Zahlbar innerhalb von 10 Tagen mit 2 % Skonto.",
    "Zahlbar innerhalb von 10 Tagen nach Lieferung der Ware.",
    "Datum: 12.03.2026 Bitte zahlen Sie den Betrag.",
    "Zahlen Sie innerhalb von 10 Tagen, sparen Sie 3 EUR.",
    # something else is done within the period: goods sent, a payment booked, a complaint, a visit
    "Nach Zahlungseingang versenden wir die Ware innerhalb von 3 Werktagen.",
    "Nach Eingang Ihrer Zahlung liefern wir innerhalb von 5 Tagen nach Rechnungsdatum.",
    "Zahlen Sie bequem per Karte und wir liefern innerhalb von 5 Tagen.",
    "Zahlungen werden innerhalb von 2 Tagen verbucht.",
    "Nach Zahlung von 87,30 € versenden wir die Teile innerhalb von 5 Tagen.",
    "Bitte überweisen Sie den Betrag von 87,30 € (Versand innerhalb von 5 Tagen).",
    "Please pay in advance and the parts are delivered within 10 days of the invoice date.",
    "Wir bitten um Zahlung von 87,30 € inkl. 19 % MwSt. Die Teile versenden wir innerhalb von 5 Tagen.",
    "Wir bitten um Zahlung von 87,30 € inkl. MwSt., Versand innerhalb von 5 Tagen.",
    "Wir bitten um Zahlung von 87,30 € einschl. MwSt. (19 %). Die Teile versenden wir innerhalb von 5 Tagen.",
    "Bitte überweisen Sie 87,30 € inkl. MwSt. (2 % Skonto innerhalb von 10 Tagen).",
    "Bitte überweisen Sie 87,30 € inkl. 19 % MwSt., innerhalb von 10 Tagen abzüglich 2 %.",
    "Die Teile werden nach Zahlung verschickt, spätestens innerhalb von 10 Tagen.",
    "Beanstandungen teilen Sie uns bitte innerhalb von 7 Tagen mit, Zahlungsziel siehe unten.",
    "Der Monteur kommt innerhalb von 5 Tagen, die Zahlung ist danach zu leisten.",
    "Die Zahlung per Rechnung ist innerhalb von 10 Tagen möglich, die Rücksendung innerhalb von 5 Tagen.",
    "Einwände gegen die Zahlung innerhalb von 8 Tagen.",
    "Die Übersicht nennt alle bis 12.03.2026 auf unserem Konto eingegangenen Zahlungen.",
]


def test_no_payment_date_is_read_where_none_is_asked_for() -> None:
    def check(sentence: str) -> None:
        text = f"Musterstadt, 02.03.2026\nRechnung Nr. FW-19\n{sentence}\nZahlbar bis: 23.03.2026\n"
        [verified] = read(text, fixed("Zahlbar bis: 23.03.2026", "2026-03-23"))
        ctx = replace(company(date(2026, 3, 2)), letter_kind="invoice")
        assert computed(verified, ctx).due_date == "2026-03-23"

    check_rows(NO_PAYMENT_DATES, check)


def test_a_period_without_a_start_counts_on_an_invoice_only_and_only_when_earlier() -> None:
    """ "Zahlbar innerhalb von 30 Tagen" names no start, so it may count from the letter's arrival: it moves no date
    that is earlier, and in another kind of letter it says too little."""
    lines = "Musterstadt, 02.03.2026\nRechnung Nr. FW-19\nZahlbar innerhalb von {} Tagen.\nZahlbar bis: 23.03.2026\n"
    own = fixed("Zahlbar bis: 23.03.2026", "2026-03-23")
    [long] = read(lines.format(30), own)
    [short] = read(lines.format(10), own)
    invoice = replace(company(date(2026, 3, 2)), letter_kind="invoice")
    assert (computed(long, invoice).due_date, computed(long, invoice).conflict) == ("2026-03-23", False)
    assert computed(short, invoice).due_date == "2026-03-12"
    other = replace(invoice, letter_kind="contract")
    assert (computed(short, other).due_date, computed(short, other).conflict) == ("2026-03-23", False)


# --------------------------------------------------------------------------------------------------
# The usual forms of a payment's period, beside a printed due date
# --------------------------------------------------------------------------------------------------

#: An upholsterer's bill of Mon 2 Mar 2026: a table without a full stop, a payment sentence, a printed day.
_BILL = (
    "Polsterei Muster\nMusterstadt, 02.03.2026\nRechnung Nr. PM-208\nPosition EUR\nSessel neu bezogen 180,00\n"
    "Treuerabatt 10,00\nNetto 170,00\n19 % USt. 32,30\nRechnungsbetrag 202,30\n{}\nFällig am: 23.03.2026\n"
)


def _bill(sentence: str, own: ExtractedItem) -> ComputedDate:
    [verified] = read(_BILL.format(sentence), own)
    return computed(verified, replace(company(date(2026, 3, 2)), letter_kind="invoice"))


PERIOD_FORMS = [
    # words that refuse a discount name the full amount, whole or broken over the line's end
    "Der Betrag ist binnen 10 Tagen nach Rechnungsdatum ohne\nAbzug zu begleichen.",
    "Zahlbar binnen 10 Tagen nach Rechnungsdatum ohne jeden Abzug.",
    "Zahlbar innerhalb von 10 Tagen nach Rechnungsstellung ohne Skontoabzug.",
    "Zahlbar innerhalb von 10 Tagen ohne Abzug. Skonto wird nicht gewährt.",
    "Please pay within 10 days from the date of this invoice, without any deduction.",
    # counted from the invoice's arrival, whose earliest day is its date
    "Bitte überweisen Sie innerhalb von 10 Tagen nach Zugang dieser Rechnung.",
    "Zahlbar innerhalb von 10 Tagen nach Eingang der Rechnung.",
    # net days, a trade term
    "Zahlbar 10 Tage netto",
    "Zahlbar 10 Tage netto ab Rechnungsdatum",
    "Zahlungsbedingungen: 10 Tage rein netto, kein Skonto",
    "Zahlung per Überweisung, 10 Tage netto",
    "Payment terms: net 10 days",
    "Zahlbar in 10 Tagen.",
    # the number in both ways, a word broken at the line's end, a value that ends with its line
    "Zahlbar innerhalb von 10 (zehn) Tagen ab Rechnungs-\ndatum.",
    "Zahlungsziel: 10 Tage netto\nBei Zahlung bitte die Rechnungsnummer angeben",
    # a label without its colon, right before its date
    "Zahlungsziel 12.03.2026",
    "Zahlbar bis Do., 12.03.2026",
]

NO_PERIODS = [
    # a discount, in any words, and the full amount's own day beside it
    "Zahlbar innerhalb von 10 Tagen ab Rechnungsdatum mit 2 % Skonto.",
    "Bei Zahlung innerhalb von 10 Tagen ab Rechnungsdatum gewähren wir 2 % Skonto, sonst ohne Abzug.",
    "10 Tage 2 % Skonto, 21 Tage netto",
    "Zahlbar innerhalb von 10 Tagen ab Rechnungsdatum 2 %, 21 Tage ohne Abzug",
    "Skontobetrag 198,25\nZahlbar bis 12.03.2026",
    # counted from something else than the invoice
    "Zahlbar 10 Tage netto nach Lieferung.",
    "Zahlbar innerhalb von 10 Tagen, nachdem die Möbel geliefert wurden.",
    # days of something else: a rental, a delivery, a guarantee, an objection
    "Leihsessel 10 Tage\nNetto 170,00",
    "Lieferzeit: 10 Tage netto",
    "Nach Zahlungseingang senden wir Ihnen die Quittung innerhalb von 10 Tagen zu.",
    "Zahlungen, die in den letzten 10 Tagen eingegangen sind, stehen noch nicht auf dieser Rechnung.",
    "Bitte zahlen Sie den Betrag vollständig. Mängel melden Sie bitte innerhalb von 10 Tagen.",
    "Bezogene Möbel sind 10 Tage nach Lieferung voll belastbar. Zahlung per Überweisung.",
    "Widerspruch gegen die Zahlung ist innerhalb von 10 Tagen nach Zugang möglich.",
    # another amount, and a row of labels over a row of values
    "1. Rate 101,15 EUR\nZahlbar innerhalb von 10 Tagen ab Rechnungsdatum",
    "Fälligkeit Lieferung\n12.03.2026 23.03.2026",
    "Lieferdatum Fälligkeit\n12.03.2026 23.03.2026",
]


def test_a_payment_period_in_its_usual_forms_counts_beside_a_later_printed_day() -> None:
    def check(sentence: str) -> None:
        result = _bill(sentence, fixed("Fällig am: 23.03.2026", "2026-03-23", money=202.3))
        assert (result.due_date, result.conflict) == ("2026-03-12", True)
        assert result.receipt is not None and result.receipt.confidence == "low"
        assert any("Thu 12 Mar 2026" in w and "Mon 23 Mar 2026" in w for w in result.receipt.warnings)

    check_rows(PERIOD_FORMS, check)


def test_words_that_set_no_period_to_pay_the_full_amount_leave_the_printed_day() -> None:
    def check(sentence: str) -> None:
        result = _bill(sentence, fixed("Fällig am: 23.03.2026", "2026-03-23", money=202.3))
        assert (result.due_date, result.conflict) == ("2026-03-23", False)

    check_rows(NO_PERIODS, check)


def test_a_printed_day_before_the_period_s_end_counts_too() -> None:
    """The other way round: the reading took "30 Tage", the slip prints an earlier day."""
    sentence = "Zahlbar innerhalb von 30 Tagen nach Rechnungsdatum ohne\nAbzug."
    own = item(
        sentence,
        money=202.3,
        type="relative",
        amount=30,
        unit="days",
        anchor="document_date",
        nature="payment",
        text=sentence,
    )
    result = _bill(sentence, own)
    # 30 days after Mon 2 Mar 2026 is Wed 1 Apr 2026
    assert (result.due_date, result.conflict) == ("2026-03-23", True)
    assert result.receipt is not None
    assert any("Mon 23 Mar 2026" in w and "Wed 1 Apr 2026" in w for w in result.receipt.warnings)


def test_a_to_do_that_quotes_the_period_but_takes_the_printed_day_has_two_dates() -> None:
    """The to-do's own sentence is no second date for it — unless the day it was given stands elsewhere."""
    sentence = "Bitte begleichen Sie den Betrag binnen {} Tagen nach Rechnungsdatum."
    ten = sentence.format(10)
    result = _bill(ten, fixed(ten, "2026-03-23", money=202.3))
    assert (result.due_date, result.conflict) == ("2026-03-12", True)
    assert result.receipt is not None
    [warning] = [w for w in result.receipt.warnings if w.startswith("The letter gives two dates")]
    assert "Fällig am: 23.03.2026" in warning and "binnen 10 Tagen nach Rechnungsdatum" in warning
    # the period gives the printed day (21 days), or the reading counted the period itself: no second date
    same = sentence.format(21)
    assert _bill(same, fixed(same, "2026-03-23", money=202.3)).conflict is False
    [counted] = read(f"Musterstadt, 02.03.2026\n{ten}\n", fixed(ten, "2026-03-13", money=202.3))
    assert counted.rivals == ()


def test_a_reminder_s_older_payment_terms_stay_history() -> None:
    """A *Mahnung* repeats the invoice's terms: they count from the old invoice's date, not the reminder's — with a
    start of its own ("ab Rechnungsdatum") or as net days."""

    def check(terms: str) -> None:
        text = (
            "Polsterei Muster\nMusterstadt, 20.04.2026\n1. Mahnung zur Rechnung PM-208 vom 02.03.2026\n"
            f"{terms}\nBitte zahlen Sie bis 04.05.2026.\n"
        )
        [verified] = read(text, fixed("Bitte zahlen Sie bis 04.05.2026.", "2026-05-04"), kind="dunning")
        result = computed(verified, replace(company(date(2026, 4, 20)), letter_kind="dunning"))
        assert (result.due_date, result.conflict) == ("2026-05-04", False)

    check_rows(
        [
            "Vereinbart ist: zahlbar 10 Tage netto ab Rechnungsdatum ohne\nAbzug.",
            "Zahlungsbedingungen: 10 Tage netto",
            "Zahlbar innerhalb von 10 Tagen nach Zugang der Rechnung ohne Abzug.",
            "Zahlungsziel 12.03.2026",
        ],
        check,
    )


def test_a_hostile_line_of_payment_words_is_read_in_linear_time() -> None:
    own = fixed("Zahlbar bis 14.05.2026", "2026-05-14")
    builds = (
        lambda n: "Zahlbar " + "14 Tage netto " * n,
        lambda n: "Zahlbar " + "14 Tage ab Rechnungsdatum " * n,
        lambda n: "Zahlbar " + "innerhalb von 14 Tagen " * n,
        lambda n: "zahlbar " + "ohne jeden weiteren " * n + "Abzug, 14 Tage netto",
        lambda n: "Zahlbar 14 Tage netto, " + "Skonto wird nicht " * n,
        lambda n: "Treuerabatt 10,00\n" * n + "Zahlbar 14 Tage netto",
        lambda n: "Zahlungsziel " * n + "14.05.2026",
        lambda n: "Zahlungsziel\n" * n + "14.05.2026",
        lambda n: "Rechnungs-\n" * n + "datum, zahlbar 14 Tage netto",
        lambda n: "Zahlbar bis " + "14.05.2026 " * n,
    )

    def check(index: int) -> None:
        assert_linear(builds[index], 400, lambda text: find_rivals(own, [own], [(1, text, [], "text")]))

    check_rows(range(len(builds)), check)


# --------------------------------------------------------------------------------------------------
# Terms that say "gilt", a net term beside a discount, and what only looks like a second date
# --------------------------------------------------------------------------------------------------

#: 10 days after Mon 2 Mar 2026 is Thu 12 Mar 2026; the bill (:data:`_BILL`) prints Mon 23 Mar 2026.
TERMS_THAT_COUNT = [
    # "gilt" is said of the term itself, not of how long something lasts
    "Es gilt ein Zahlungsziel von 10 Tagen nach Rechnungsdatum.",
    "Es gilt ein Zahlungsziel von 10 Tagen.",
    "Für diesen Auftrag gilt eine Zahlungsfrist von 10 Tagen ab Rechnungsdatum.",
    "Als Zahlungsziel gelten 10 Tage ab Rechnungsdatum.",
    "Für Ihre Zahlung gilt eine Frist von 10 Tagen nach Zugang dieser Rechnung.",
    # "nicht später als" is a last day, "um Verzug zu vermeiden" a reason to pay by it
    "Begleichen Sie die Rechnung bitte nicht später als 10 Tage nach Rechnungsdatum.",
    "Please pay not later than 10 days after the invoice date.",
    "Um Verzugszinsen zu vermeiden überweisen Sie bitte binnen 10 Tagen nach Rechnungsdatum.",
    "Zur Vermeidung von Zahlungsverzug erbitten wir die Zahlung binnen 10 Tagen ab Rechnungsdatum.",
    # a tax rate is no discount
    "Der Endbetrag enthält 19 % USt. und ist innerhalb von 10 Tagen nach Rechnungsdatum fällig.",
    # the full amount's term beside the discount's
    "Zahlungsbedingungen: 5 Tage 2 % Skonto, 10 Tage netto",
    "Zahlbar: 5 Tage 2 %, 10 Tage netto",
    "Zahlungsbedingungen:\n5 Tage 2 %\n10 Tage netto",
    "Zahlbar innerhalb von 5 Tagen mit 2 % Skonto oder innerhalb von 10 Tagen ohne Abzug.",
    "Zahlbar innerhalb von 5 Tagen mit 2 % Skonto, innerhalb von 10 Tagen ohne\nAbzug.",
    "Zahlbar innerhalb 5 Tagen mit 2 % Skonto\nZahlbar innerhalb 10 Tagen netto",
    "Payment terms: 2% 5 days, net 10 days",
    # an earlier printed day with a tax rate, an interest rate or a net sum beside it is no discount's
    "Zahlbar bis 12.03.2026 (inkl. 19 % MwSt.)",
    "Zahlbar bis 12.03.2026 7 % MwSt. enthalten",
    "Zahlbar bis 12.03.2026: 170,00 EUR zzgl. 32,30 EUR USt.",
    "Zahlbar bis 12.03.2026: 190,00 EUR und 12,30 EUR Versand",
    "Zahlbar bis 12.03.2026 - 5 % Verzugszinsen ab dann",
    "Zahlbar bis 12.03.2026 ohne Abzug: 202,30 EUR",
]

NO_SECOND_DATES = [
    # the discount's term, the net one being the printed day or later
    "Zahlungsbedingungen: 10 Tage 2 % Skonto, 30 Tage netto",
    "Zahlbar: 10 Tage 2 %, 21 Tage netto",
    "Zahlbar innerhalb von 10 Tagen mit 2 % Skonto oder innerhalb von 21 Tagen ohne Abzug.",
    "Zahlungsbedingungen:\n8 Tage 3 %\n10 Tage 2 %\n30 Tage netto",
    "Payment terms: 2% 10 days, net 30 days",
    # the discount's day, by its name or the share beside it
    "Zahlbar bis 12.03.2026 mit 2% Skonto: 198,25 EUR",
    "Zahlbar bis 12.03.2026: 2,00 % Skonto",
    "Zahlungsziel 12.03.2026 2,00 %",
    "Zahlbar bis 12.03.2026 abzgl. 2 %",
    "Zahlbar bis 12.03.2026 (./. 2 % = 198,25 EUR)",
    "2 % bei Zahlung bis 12.03.2026",
    "Payable by 12 March 2026 less 2%",
    # a default that starts after 30 days (§ 286 Abs. 3 BGB), a guarantee, a right to complain, a price for days
    "Sie kommen in Verzug, wenn Sie nicht innerhalb von 30 Tagen nach Zugang der Rechnung zahlen.",
    "Zahlungsverzug tritt 30 Tage nach Rechnungsdatum ein.",
    "Gewährleistung: 24 Monate ab Rechnungsdatum\nZahlungsart: Rechnung",
    "Einwendungen gegen die Rechnung sind innerhalb von 10 Tagen nach Zugang geltend zu machen.",
    "Zahlungsart: Überweisung\nLeihgerät 3 Tage netto 45,00 EUR",
    # a term as long as the printed day, or longer
    "Es gilt ein Zahlungsziel von 21 Tagen nach Rechnungsdatum.",
    "Zahlbar innerhalb von 30 Tagen nach Rechnungsdatum ohne Abzug.",
]


def test_a_term_that_counts_is_held_against_a_later_printed_day() -> None:
    def check(sentence: str) -> None:
        result = _bill(sentence, fixed("Fällig am: 23.03.2026", "2026-03-23", money=202.3))
        assert (result.due_date, result.conflict) == ("2026-03-12", True)
        assert result.receipt is not None and result.receipt.confidence == "low"

    check_rows(TERMS_THAT_COUNT, check)


def test_a_discount_a_default_or_a_later_term_is_no_second_date() -> None:
    def check(sentence: str) -> None:
        result = _bill(sentence, fixed("Fällig am: 23.03.2026", "2026-03-23", money=202.3))
        assert (result.due_date, result.conflict) == ("2026-03-23", False)
        assert result.receipt is not None
        assert not any("two dates" in warning for warning in result.receipt.warnings)

    check_rows(NO_SECOND_DATES, check)


def _invoice(letter: date, lines: str, own: ExtractedItem, **more: Any) -> ComputedDate:
    text = f"Polsterei Muster\nRechnungsdatum {letter:%d.%m.%Y}\nRechnungsbetrag 202,30 EUR\n{lines}\n"
    [verified] = read(text, own)
    return computed(verified, replace(company(letter), letter_kind="invoice", **more))


def test_a_term_that_ends_on_a_weekend_says_the_same_as_the_printed_day() -> None:
    """30 days after Fri 2 Oct 2026 is Sun 1 Nov 2026: printed as such, paid on time on Mon 2 Nov (§ 193 BGB)."""
    letter = date(2026, 10, 2)
    sentence = "Zahlbar innerhalb von 30 Tagen nach Rechnungsdatum ohne Abzug."
    lines = f"{sentence}\nFällig am: 01.11.2026"
    printed = _invoice(letter, lines, fixed("Fällig am: 01.11.2026", "2026-11-01", money=202.3))
    assert (printed.due_date, printed.conflict) == ("2026-11-01", False)
    # the to-do quotes the term and took the printed day, or counted the term itself
    quoted = _invoice(letter, lines, fixed(sentence, "2026-11-01", money=202.3))
    assert (quoted.due_date, quoted.conflict) == ("2026-11-01", False)
    term = {"type": "relative", "amount": 30, "unit": "days", "anchor": "document_date", "nature": "payment"}
    counted = _invoice(letter, lines, item(sentence, money=202.3, text=sentence, **term))
    assert (counted.due_date, counted.conflict) == ("2026-11-02", False)
    # a printed day that is not the term's end is another date all the same
    other = _invoice(
        letter,
        f"{sentence}\nFällig am: 30.10.2026",
        item(sentence, money=202.3, text=sentence, **term),
    )
    assert (other.due_date, other.conflict) == ("2026-10-30", True)


def test_a_term_counted_from_the_day_the_invoice_arrived_flags_nothing_later() -> None:
    lines = "Zahlbar innerhalb von 21 Tagen nach Erhalt der Rechnung.\nFällig am: 23.03.2026"
    own = fixed("Fällig am: 23.03.2026", "2026-03-23", money=202.3)
    result = _invoice(date(2026, 3, 2), lines, own, received_date=date(2026, 3, 6))
    assert (result.due_date, result.conflict) == ("2026-03-23", False)


_DEBIT = "Der Rechnungsbetrag wird am 18.03.2026 von Ihrem Konto abgebucht."


def test_general_terms_are_no_second_date_for_a_sum_the_sender_collects() -> None:
    """Net days or a due label in the invoice's box are the house's terms; the debit's day is this bill's."""
    debits = [
        _DEBIT,
        "Den Rechnungsbetrag buchen wir am 18.03.2026 von Ihrem Konto ab.",
        "Wir ziehen den Betrag am 18.03.2026 per SEPA-Lastschrift ein.",
        "Ihr Konto wird am 18.03.2026 mit dem Rechnungsbetrag belastet.",
        "We will debit your account on 18 March 2026.",
    ]

    def quiet(terms: str, debit: str) -> None:
        result = _invoice(date(2026, 3, 2), f"{terms}\n{debit}", fixed(debit, "2026-03-18", money=202.3))
        assert (result.due_date, result.conflict) == ("2026-03-18", False)

    general = [
        "Zahlungsbedingungen: 14 Tage netto",
        "Zahlbar 14 Tage netto ab Rechnungsdatum",
        "Zahlungsart: SEPA-Lastschrift\nFälligkeit 16.03.2026",
    ]
    check_rows([(terms, debit) for terms in general for debit in debits], quiet)
    # another day of collection is a second date
    two = f"Fällige Beträge werden zum Fälligkeitstermin am 13.03.2026 abgebucht.\n{_DEBIT}"
    result = _invoice(date(2026, 3, 2), two, fixed(_DEBIT, "2026-03-18", money=202.3))
    assert (result.due_date, result.conflict) == ("2026-03-13", True)


def test_a_last_day_for_those_who_transfer_is_never_dropped_beside_a_debit() -> None:
    """One letter for members with a mandate and members who transfer: nothing tells which of them reads it, so the
    earlier day stays, with "Please check"."""

    def check(terms: str, sentence: str, day: str) -> None:
        result = _invoice(
            date(2026, 3, 2), f"{terms}\n{sentence}", fixed(sentence, "2026-03-18", money=202.3)
        )
        assert (result.due_date, result.conflict) == (day, True)

    check_rows(
        [
            ("Ohne Mandat überweisen Sie den Beitrag bitte bis zum 11.03.2026.", _DEBIT, "2026-03-11"),
            ("Für alle, die selbst überweisen: Bitte zahlen Sie bis zum 11.03.2026.", _DEBIT, "2026-03-11"),
            ("Selbstzahler: Zahlbar bis 11.03.2026", _DEBIT, "2026-03-11"),
            ("Zahlbar innerhalb von 14 Tagen nach Rechnungsdatum.", _DEBIT, "2026-03-16"),
            # a sentence that asks for a transfer, whatever it says about a debit
            (
                "Zahlbar innerhalb von 14 Tagen nach Rechnungsdatum.",
                "Die Lastschrift wurde nicht eingelöst, bitte überweisen Sie bis zum 18.03.2026.",
                "2026-03-16",
            ),
        ],
        check,
    )


def test_general_terms_leave_an_instalment_plan_s_days() -> None:
    """The bill's usual net days beside "in drei Raten": each part keeps its own day."""
    parts = [
        ("16.04.2026: 70,00 EUR", "2026-04-16", 70.0),
        ("18.05.2026: 70,00 EUR", "2026-05-18", 70.0),
        ("16.06.2026: 62,30 EUR", "2026-06-16", 62.3),
    ]
    text = (
        "Zahntechnik Muster\nRechnungsdatum 02.03.2026\nRechnungsbetrag 202,30 EUR\nZahlungsbedingungen: 10 Tage netto\n"
        "Wie vereinbart zahlen Sie in drei Teilen:\n" + "\n".join(line for line, *_ in parts) + "\n"
    )
    own = [fixed(line, iso, money=money) for line, iso, money in parts]
    invoice = replace(company(date(2026, 3, 2)), letter_kind="invoice")
    results = [computed(verified, invoice) for verified in read(text, *own)]
    assert [(r.due_date, r.conflict) for r in results] == [(iso, False) for _, iso, _ in parts]
    # one payment under the same terms has two dates
    single = _invoice(
        date(2026, 3, 2),
        "Zahlungsbedingungen: 10 Tage netto\nFällig am: 16.04.2026",
        fixed("Fällig am: 16.04.2026", "2026-04-16", money=202.3),
    )
    assert (single.due_date, single.conflict) == ("2026-03-12", True)


def test_a_footer_beside_the_period_does_not_hide_it() -> None:
    """What the lines around the period say about a default, a price, a tax or how long something lasts is their own."""
    term = "Zahlbar innerhalb von 10 Tagen nach Rechnungsdatum"

    def check(lines: str) -> None:
        result = _bill(lines, fixed("Fällig am: 23.03.2026", "2026-03-23", money=202.3))
        assert (result.due_date, result.conflict) == ("2026-03-12", True)

    check_rows(
        [
            f"{term}, danach geraten Sie in Verzug.",
            f"{term}, sonst entstehen Verzugszinsen von 5 % über dem Basiszinssatz.",
            f"{term}\nEs gelten unsere Geschäftsbedingungen",
            f"{term}\nDie Ware bleibt bis zur Zahlung unser Eigentum",
            f"Das Angebot läuft weiter\n{term}",
            f"{term}\n7 % der Arbeitskosten sind steuerlich absetzbar",
            f"Lohnanteil 70 %\n{term}",
            "Der Jahrespreis gilt bis Ende 2026 und ist innerhalb von 10 Tagen nach Rechnungsdatum fällig.",
        ],
        check,
    )


def test_a_sentence_that_writes_the_day_read_is_no_second_date_for_itself() -> None:
    def quiet(sentence: str) -> None:
        own = fixed(sentence, "2026-03-18", money=202.3)
        result = _invoice(date(2026, 3, 2), f"{sentence}\nZahlschein\nZahlbar bis: 18.03.2026", own)
        assert (result.due_date, result.conflict) == ("2026-03-18", False)

    check_rows(
        [
            "Bitte überweisen Sie innerhalb von 14 Tagen, spätestens bis zum 18.03.2026, auf unser Konto.",
            "Zahlbar innerhalb von 14 Tagen nach Rechnungsdatum, d. h. bis Mittwoch, den 18.03.2026.",
            "Zahlbar innerhalb von 14 Tagen (bis 18.03.2026) ohne Abzug.",
        ],
        quiet,
    )
    # a quote that ends before the box's label says nothing of the box's day
    lines = "Zahlbar innerhalb von 14 Tagen nach Rechnungsdatum\nFällig am: 18.03.2026"
    result = _invoice(date(2026, 3, 2), lines, fixed(lines.split("\n")[0], "2026-03-18", money=202.3))
    assert (result.due_date, result.conflict) == ("2026-03-16", True)


def test_hostile_terms_are_read_in_linear_time() -> None:
    own = fixed("Zahlbar bis 14.05.2026", "2026-05-14", money=100.0)
    builds = (
        lambda n: "Zahlbar 14 Tage ab Rechnungsdatum 14.05.2026 " * n,
        lambda n: "Zahlbar " + "14 Tage netto, 2 % Skonto " * n,
        lambda n: "Zahlbar bis 14.05.2026 2 % " * n,
        lambda n: "Es gilt " * n + "ein Zahlungsziel von 14 Tagen",
        lambda n: "Zahlbar bis 14.05.2026" + " können" * n + " abziehen",
        lambda n: "Zahlbar bis 14.05.2026: 98,00 EUR\n" * n,
        lambda n: "vermeiden " * n + "Verzug, zahlbar 14 Tage netto",
        lambda n: "9" * n + " % MwSt. zahlbar 14 Tage netto",
    )

    def check(index: int) -> None:
        assert_linear(builds[index], 400, lambda text: find_rivals(own, [own], [(1, text, [], "text")]))

    check_rows(range(len(builds)), check)
