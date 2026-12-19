"""Which way a period counts, and the day of the month it ends on: the reading checked against its own words
(:func:`ordnung.ingest.verify.period_directions`, :func:`~ordnung.ingest.verify.direction_reasons`,
:func:`~ordnung.ingest.verify.month_ends_named`) and the date the plan computes from it
(:func:`ordnung.ingest.plan.compute_item`)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from helpers_tables import check_rows
from ordnung.ingest.plan import compute_item, consistency_reasons, verify_extraction
from ordnung.ingest.verify import (
    END_DAY_NOT_IN_QUOTE,
    PERIOD_COUNTED_BACK,
    PERIOD_DIRECTION_UNCLEAR,
    PERIOD_NOT_IN_QUOTE,
    REASON_TEXT,
    counted_back,
    direction_reasons,
    grade_reading,
    month_ends_named,
    period_directions,
    quote_unit,
    spec_consistency,
)
from ordnung.models import ComputationReceipt, DateSpec, DocumentExtraction, ExtractedItem, PeriodUnit
from ordnung.rules import RuleContext

# --------------------------------------------------------------------------------------------------
# Which way the words count a period
# --------------------------------------------------------------------------------------------------

DIRECTIONS: list[Any] = [
    # counted back: a word that counts back right after the period
    pytest.param("spätestens zwei Wochen vor Kursbeginn am 14.01.2027", 2, "weeks", {"back"}, id="vor"),
    pytest.param("bis spätestens 14 Tage vor dem Termin", 2, "weeks", {"back"}, id="14 days = 2 weeks"),
    pytest.param("zwei Wochen (14 Tage) vor Reisebeginn", 2, "weeks", {"back"}, id="the period in brackets"),
    pytest.param("Die Anzahlung ist einen Monat vorher fällig.", 1, "months", {"back"}, id="vorher"),
    pytest.param("Bitte melden Sie sich drei Tage zuvor.", 3, "days", {"back"}, id="zuvor"),
    pytest.param(
        "Die Kündigung muss drei Monate vor Ablauf des Vertrags eingehen.",
        3,
        "months",
        {"back"},
        id="vor Ablauf, governed",
    ),
    pytest.param("3 Werktage, spätestens vor Fälligkeit", 3, "werktage", {"back"}, id="a bound between"),
    pytest.param("two weeks before the course starts", 2, "weeks", {"back"}, id="before"),
    pytest.param("at least 7 days prior to departure", 7, "days", {"back"}, id="prior to"),
    pytest.param("Please book 10 days in advance.", 10, "days", {"back"}, id="in advance"),
    # counted on
    pytest.param("innerhalb von 14 Tagen nach Zugang", 14, "days", {"on"}, id="nach"),
    pytest.param("zahlbar 30 Tage ab Rechnungsdatum", 30, "days", {"on"}, id="ab"),
    pytest.param("vor Ablauf von zwei Wochen nach Zugang", 2, "weeks", {"on"}, id="vor before the period"),
    pytest.param("within 14 days of the invoice date", 14, "days", {"on"}, id="of"),
    pytest.param(
        "14 Tage nach Rechnungsdatum, spätestens jedoch vor Kursbeginn", 14, "days", {"on"}, id="a cap after"
    ),
    # "vor" that governs no period
    pytest.param(
        "innerhalb von 14 Tagen. Vor Ablauf der Frist mahnen wir nicht.",
        14,
        "days",
        set(),
        id="next sentence",
    ),
    pytest.param(
        "Wie vorher vereinbart, zahlen Sie innerhalb von 14 Tagen.", 14, "days", set(), id="vorher before"
    ),
    pytest.param("innerhalb von 14 Tagen, wie vorher vereinbart", 14, "days", set(), id="wie vorher"),
    pytest.param("within 14 days, as before", 14, "days", set(), id="as before"),
    pytest.param(
        "innerhalb eines Monats Klage vor dem Sozialgericht erheben", 1, "months", set(), id="court"
    ),
    pytest.param(
        "binnen eines Monats vor dem örtlich zuständigen Verwaltungsgericht", 1, "months", set(), id="court 2"
    ),
    pytest.param("innerhalb eines Monats Klage vor Gericht", 1, "months", set(), id="court without article"),
    pytest.param(
        "Reichen Sie die Belege innerhalb von zwei Wochen ein, damit wir vor Ablauf entscheiden.",
        2,
        "weeks",
        set(),
        id="another clause",
    ),
    pytest.param("Legen Sie uns die Belege 14 Tage vor.", 14, "days", set(), id="separable verb"),
    pytest.param("eine Woche vor Ort", 1, "weeks", set(), id="vor Ort"),
    pytest.param("zwei Wochen vor Kursbeginn", 1, "months", set(), id="another period"),
    # a word that counts back a few words on: open
    pytest.param("zwei Wochen und damit rechtzeitig vor Kursbeginn", 2, "weeks", {"nearby"}, id="nearby"),
    # a notice period to an end: counted back from it
    pytest.param(
        "Der Vertrag kann mit einer Frist von drei Monaten zum 31.03.2027 gekündigt werden.",
        3,
        "months",
        {"to_end"},
        id="Frist von … zum date",
    ),
    pytest.param(
        "Kündigungsfrist: 3 Monate zum Ende der Vertragslaufzeit", 3, "months", {"to_end"}, id="zum Ende"
    ),
    pytest.param("vier Wochen zum Monatsende", 4, "weeks", {"to_end"}, id="zum Monatsende"),
    pytest.param(
        "three months' notice to the end of the term", 3, "months", {"to_end"}, id="notice to the end"
    ),
    # "zum" before no date or end
    pytest.param("14 Tage zum Probepreis", 14, "days", set(), id="zum, no end"),
]


def test_the_words_right_after_a_period_say_which_way_it_counts() -> None:
    def check(text: str, amount: int, unit: PeriodUnit, expected: set[str]) -> None:
        assert period_directions(text, amount, unit) == expected
        assert period_directions(text, -amount, unit) == expected  # the reading's sign doesn't matter

    check_rows(DIRECTIONS, check)


def relative(amount: int, unit: PeriodUnit = "weeks", **kw: Any) -> DateSpec:
    base: dict[str, Any] = {"type": "relative", "amount": amount, "unit": unit, "nature": "payment"}
    base.update({"anchor": "explicit_date", "anchor_date": "2027-01-14"})
    base.update(kw)
    return DateSpec(**base)


BACK = "Die Kursgebühr ist spätestens zwei Wochen vor Kursbeginn am 14.01.2027 zu zahlen."

DIRECTION_REASONS: list[Any] = [
    pytest.param(relative(2), BACK, [PERIOD_COUNTED_BACK], -2, id="read forward from the date: counted back"),
    pytest.param(
        relative(2, text="zwei Wochen vor Kursbeginn"),
        "Zahlen Sie rechtzeitig.",
        [PERIOD_COUNTED_BACK],
        -2,
        id="the spec's own text",
    ),
    pytest.param(relative(-2), BACK, [], -2, id="read back: agrees"),
    pytest.param(
        relative(2, anchor="document_date", anchor_date=None),
        BACK,
        [PERIOD_DIRECTION_UNCLEAR],
        2,
        id="no date to count back from",
    ),
    pytest.param(
        relative(2),
        "zwei Wochen und damit rechtzeitig vor Kursbeginn",
        [PERIOD_DIRECTION_UNCLEAR],
        2,
        id="open",
    ),
    pytest.param(
        relative(2),
        "zwei Wochen nach dem 14.01.2027, also zwei Wochen vor dem Termin",
        [PERIOD_DIRECTION_UNCLEAR],
        2,
        id="both ways",
    ),
    pytest.param(
        relative(-2),
        "innerhalb von zwei Wochen nach dem 14.01.2027",
        [PERIOD_DIRECTION_UNCLEAR],
        -2,
        id="read back, words count on",
    ),
    pytest.param(
        relative(-2),
        "Frist: zwei Wochen ab dem 14.01.2027",
        [PERIOD_DIRECTION_UNCLEAR],
        -2,
        id="read back, words say nothing back",
    ),
    pytest.param(relative(2), "innerhalb von zwei Wochen nach dem 14.01.2027", [], 2, id="forward agrees"),
    pytest.param(
        relative(2),
        "zwei Wochen nach dem 14.01.2027, also zwei Wochen und damit vor dem Termin",
        [],
        2,
        id="a word right after it decides alone",
    ),
    pytest.param(
        relative(2), "Wie vorher vereinbart: zwei Wochen ab dem 14.01.2027.", [], 2, id="unrelated vorher"
    ),
    pytest.param(
        relative(0, "months", day_of_month=31),
        "bis zum Ende des Monats vor Kursbeginn",
        [],
        0,
        id="no period",
    ),
    pytest.param(DateSpec(type="fixed", date="2027-01-14"), BACK, [], None, id="a fixed date"),
    # a month's end counted back from the event ("bis zum Ende des Vormonats"): read back it agrees, read forward
    # from the event it is counted back; read back to no day of the month, the words say nothing back
    pytest.param(
        relative(-1, "months", day_of_month=31, anchor_date="2027-03-01"),
        "Die Abmeldung muss bis zum Ende des Vormonats vorliegen.",
        [],
        -1,
        id="Vormonat, read back",
    ),
    pytest.param(
        relative(1, "months", day_of_month=31, anchor_date="2027-03-01"),
        "Die Abmeldung muss bis zum Ende des Vormonats vorliegen.",
        [PERIOD_COUNTED_BACK],
        -1,
        id="Vormonat, read forward from the event",
    ),
    pytest.param(
        relative(1, "months", day_of_month=31, anchor="receipt", anchor_date=None),
        "Die Abmeldung muss bis zum Ende des Vormonats vorliegen.",
        [PERIOD_DIRECTION_UNCLEAR],
        1,
        id="Vormonat, read forward from the arrival",
    ),
    pytest.param(
        relative(-1, "months", anchor_date="2027-03-01"),
        "Die Abmeldung muss bis zum Ende des Vormonats vorliegen.",
        [PERIOD_DIRECTION_UNCLEAR],
        -1,
        id="Vormonat, read back to no day",
    ),
    pytest.param(
        relative(-2, "months", day_of_month=31, anchor_date="2027-03-01"),
        "zum Ende des zweiten Monats vor Vertragsbeginn",
        [],
        -2,
        id="the second month before",
    ),
    pytest.param(
        relative(-1, "months", day_of_month=31, anchor_date="2027-03-01"),
        "Bitte zahlen Sie bis zum Ende des Folgemonats.",
        [PERIOD_DIRECTION_UNCLEAR],
        -1,
        id="read back, the following month",
    ),
    # a notice period to an end (§§ 573c, 622 BGB): read back, it agrees; a notice read forward from the end it
    # names is counted back; another date "zum" an end is left as read
    pytest.param(
        relative(-3, "months", nature="notice", anchor_date="2027-03-31"),
        "Der Vertrag kann mit einer Frist von drei Monaten zum 31.03.2027 gekündigt werden.",
        [],
        -3,
        id="notice to an end, read back",
    ),
    pytest.param(
        relative(3, "months", nature="notice", anchor_date="2027-03-31"),
        "Kündigungsfrist: 3 Monate zum Ende der Vertragslaufzeit (31.03.2027)",
        [PERIOD_COUNTED_BACK],
        -3,
        id="notice to an end, read forward",
    ),
    pytest.param(
        relative(3, "months", anchor_date="2027-03-31"),
        "Zahlung 3 Monate zum Quartalsende",
        [],
        3,
        id="not a notice: as read",
    ),
    pytest.param(
        relative(3, "months", nature="notice", anchor="document_date", anchor_date=None),
        "Frist von drei Monaten zum Monatsende",
        [],
        3,
        id="no date to count back from: as read",
    ),
]


def test_a_period_read_forward_that_its_words_count_back_is_counted_back() -> None:
    """ "spätestens zwei Wochen vor Kursbeginn am 14.01.2027" read as +2 weeks from that day would be four weeks
    late: counted back, one level lower; words that leave it open keep the reading, ``low``."""

    def check(spec: DateSpec, quote: str, reasons: list[str], amount: int | None) -> None:
        assert direction_reasons(quote, spec) == reasons
        assert counted_back(spec, quote).amount == amount
        assert counted_back(spec, quote).model_copy(update={"amount": spec.amount}) == spec

    check_rows(DIRECTION_REASONS, check)


def test_the_direction_reasons_grade_the_date() -> None:
    receipt = ComputationReceipt(due_date="2026-12-30", confidence="high")
    flipped = grade_reading(receipt, "verified", [PERIOD_COUNTED_BACK])
    assert flipped.confidence == "medium" and flipped.warnings == [REASON_TEXT[PERIOD_COUNTED_BACK]]
    unclear = grade_reading(receipt, "verified", [PERIOD_DIRECTION_UNCLEAR])
    assert unclear.confidence == "low" and unclear.warnings == [REASON_TEXT[PERIOD_DIRECTION_UNCLEAR]]


# --------------------------------------------------------------------------------------------------
# The day of the month a period ends on
# --------------------------------------------------------------------------------------------------

MONTH_ENDS: list[Any] = [
    ("bis zum Ende des auf den Zugang folgenden Monats", {(1, 31)}),
    ("Zahlbar bis Ende des Folgemonats.", {(1, 31)}),
    ("bis zum Ende des Monats, der auf den Zugang folgt", {(1, 31)}),
    ("zum Ende des dritten auf die Bekanntgabe folgenden Kalendermonats", {(3, 31)}),
    ("bis zum Ablauf des übernächsten Monats", {(2, 31)}),
    ("am 15. des Folgemonats", {(1, 15)}),
    ("bis zum 10. Tag des Folgemonats", {(1, 10)}),
    ("am zehnten Tag des Folgemonats", {(1, 10)}),
    ("bis Mitte des nächsten Monats", {(1, 15)}),
    ("bis zum Ende des Monats", {(0, 31)}),
    ("bis Ende des laufenden Monats", {(0, 31)}),
    ("zum Monatsende", {(0, 31)}),
    ("by the end of the month following receipt", {(1, 31)}),
    ("by the 15th of the following month", {(1, 15)}),
    ("at the end of the month", {(0, 31)}),
    # the n-th month: a calendar month, a following one, or "Ende" — up to the twelfth
    ("bis zum Ablauf des zweiten Kalendermonats nach dem Zugang", {(2, 31)}),
    ("zum Ende des übernächsten Monats", {(2, 31)}),
    ("bis zum Ende des zwölften Monats nach Zugang", {(12, 31)}),
    ("spätestens zum Schluss des elften Kalendermonats", {(11, 31)}),
    ("am 15. des zweiten Monats nach Rechnungsstellung", {(2, 15)}),
    ("by the end of the twelfth month after receipt", {(12, 31)}),
    # "Ablauf" of a plain n-th month is a period of n months (§ 188 Abs. 2 BGB), not that month's last day
    ("bis zum Ablauf des zwölften Monats, nachdem Ihnen diese Abrechnung zugegangen ist", set()),
    ("bis zum Ablauf des 12. Monats nach Zugang", set()),
    ("mit Ablauf des dritten Monats ab Vertragsbeginn", set()),
    # counted back from the event the period comes before
    ("bis zum Ende des Vormonats", {(-1, 31)}),
    ("Die Abmeldung muss bis zum 15. des Vormonats vorliegen.", {(-1, 15)}),
    ("bis zum letzten Tag des Vormonats", {(-1, 31)}),
    ("bis Ende des vorangehenden Monats", {(-1, 31)}),
    ("spätestens zum Ende des vorhergehenden Kalendermonats", {(-1, 31)}),
    ("zum Monatsende vor Kursbeginn", {(-1, 31)}),
    ("bis zum Ende des Monats vor dem Umzug", {(-1, 31)}),
    ("am 15. des Monats vor Mietbeginn", {(-1, 15)}),
    ("zum Ende des zweiten Monats vor Vertragsende", {(-2, 31)}),
    ("by the end of the previous month", {(-1, 31)}),
    ("on the 15th of the month before the course starts", {(-1, 15)}),
    ("by the end of the month preceding the move", {(-1, 31)}),
    # "vor" that names no event: a separable verb's particle, "vor Ort", a court
    ("Legen Sie die Belege bitte bis zum Ende des Monats vor.", {(0, 31)}),
    ("bis zum Monatsende vor Ort abholen", {(0, 31)}),
    ("bis zum Ende des Monats vor dem Amtsgericht", {(0, 31)}),
    # which month isn't said, or no month at all
    ("bis zum Ende des Monats nach Zugang", set()),
    ("zum Quartalsende", set()),
    ("bis zum 15.12.2026", set()),
    ("innerhalb eines Monats nach Bekanntgabe", set()),
]


def test_the_months_and_the_day_a_period_ends_on_are_read_from_its_words() -> None:
    check_rows(MONTH_ENDS, lambda text, named: assert_equal(month_ends_named(text), named))


def assert_equal(found: object, expected: object) -> None:
    assert found == expected


ZUSTIMMUNG = "Für Ihre Entscheidung haben Sie bis zum Ablauf des zweiten Kalendermonats nach dem Zugang Zeit."
EINWENDUNGEN = (
    "Einwände gegen die Abrechnung sind bis zum Ablauf des 12. Monats nach ihrem Zugang zu erheben."
)
VORMONAT = "Die Kündigung des Kurses muss bis zum Ende des Vormonats schriftlich bei uns eingehen."

END_DAYS: list[Any] = [
    pytest.param(
        1, 31, "Zahlbar bis zum Ende des auf den Zugang folgenden Monats.", [], id="months and day together"
    ),
    pytest.param(1, 15, "Zahlbar am 15. des Folgemonats.", [], id="the 15th"),
    pytest.param(1, 31, "Zahlbar innerhalb eines Monats zum Monatsende.", [], id="period and day apart"),
    pytest.param(
        1, 31, "Zahlbar innerhalb eines Monats nach Zugang.", [END_DAY_NOT_IN_QUOTE], id="day not named"
    ),
    pytest.param(2, 31, "Zahlbar bis Ende des Folgemonats.", [PERIOD_NOT_IN_QUOTE], id="other months"),
    pytest.param(1, 15, "Zahlbar bis Ende des Folgemonats.", [END_DAY_NOT_IN_QUOTE], id="other day"),
    # ordinal months (§ 558b Abs. 2 BGB: the second calendar month, to its end)
    pytest.param(2, 31, ZUSTIMMUNG, [], id="the second calendar month, to its end"),
    pytest.param(
        2, None, ZUSTIMMUNG, [PERIOD_NOT_IN_QUOTE], id="the second calendar month read as two months"
    ),
    pytest.param(3, 31, ZUSTIMMUNG, [PERIOD_NOT_IN_QUOTE], id="the third"),
    pytest.param(
        2, 31, "Sie haben Zeit bis zum Ende des übernächsten Monats.", [], id="übernächsten, to its end"
    ),
    pytest.param(
        2,
        None,
        "Sie haben Zeit bis zum Ende des übernächsten Monats.",
        [PERIOD_NOT_IN_QUOTE],
        id="übernächsten",
    ),
    # "bis zum Ablauf des zwölften Monats nach Zugang" (§ 556 Abs. 3 S. 5 BGB): twelve months, day for day
    pytest.param(12, None, EINWENDUNGEN, [], id="the twelfth month: twelve months"),
    pytest.param(1, None, EINWENDUNGEN.replace("12.", "zwölften"), [PERIOD_NOT_IN_QUOTE], id="not one month"),
    pytest.param(11, None, EINWENDUNGEN, [PERIOD_NOT_IN_QUOTE], id="not eleven months"),
    pytest.param(12, 31, EINWENDUNGEN, [END_DAY_NOT_IN_QUOTE], id="the twelfth month's end is the reading's"),
    pytest.param(
        12,
        None,
        "Einwände teilen Sie uns bis zum Ablauf des zwölften Monats nach Zugang der Abrechnung mit.",
        [],
        id="in words",
    ),
    pytest.param(2, None, "bis zum Ende der zweiten Woche nach Zugang", [PERIOD_NOT_IN_QUOTE], id="weeks"),
    pytest.param(
        36, None, "mit Ablauf des dritten Jahres nach Vertragsschluss", [], id="three years: 36 months"
    ),
    pytest.param(12, None, "by the end of the twelfth month after receipt", [], id="English"),
    # counted back from the event: "bis zum Ende des Vormonats" is one month back, day 31
    pytest.param(-1, 31, VORMONAT, [], id="the month before, to its end"),
    pytest.param(-1, 15, VORMONAT, [END_DAY_NOT_IN_QUOTE], id="the month before, another day"),
    pytest.param(-2, 31, VORMONAT, [PERIOD_NOT_IN_QUOTE], id="two months before"),
    pytest.param(-1, None, VORMONAT, [PERIOD_NOT_IN_QUOTE], id="no day: not the month's end"),
    pytest.param(-1, 15, "Die Abmeldung muss bis zum 15. des Vormonats vorliegen.", [], id="the 15th"),
    pytest.param(-1, 31, "Die Kaution ist zum Monatsende vor Mietbeginn fällig.", [], id="Monatsende vor"),
    pytest.param(-1, 31, "Zahlbar bis Ende des Folgemonats.", [], id="read back: the direction decides"),
]


def test_a_day_of_the_month_must_be_named_by_the_quote() -> None:
    def check(months: int, day: int | None, quote: str, reasons: list[str]) -> None:
        spec = relative(months, "months", anchor="receipt", anchor_date=None, day_of_month=day)
        assert spec_consistency(quote, spec, None) == (not reasons, reasons)

    check_rows(END_DAYS, check)


def test_a_period_counted_back_is_stated_by_its_length() -> None:
    assert spec_consistency(BACK, relative(-2), None) == (True, [])
    assert spec_consistency(BACK, relative(-3), None) == (False, [PERIOD_NOT_IN_QUOTE])


# --------------------------------------------------------------------------------------------------
# The plan: the date computed from such a reading
# --------------------------------------------------------------------------------------------------


def reading(spec: DateSpec, quote: str) -> ExtractedItem:
    return ExtractedItem(kind="payment", title="Course fee", date=spec, quote=quote)


def computed(spec: DateSpec, quote: str, page: str | None = None) -> tuple[Any, Any]:
    extraction = DocumentExtraction(
        kind="invoice", title="Course", summary="s", explanation="e", items=[reading(spec, quote)]
    )
    verified = verify_extraction("doc_x", extraction, [(1, page or quote, [], "text")]).items[0]
    ctx = RuleContext(
        today=date(2026, 11, 24),
        document_date=date(2026, 11, 20),
        private_sender=True,
        sender_kind="company",
        recipient_region="NW",
    )
    return verified, compute_item(verified, ctx, postal_buffer_days=4)


def test_a_course_fee_due_two_weeks_before_the_course_is_counted_back() -> None:
    """Read as +2 weeks from Thu 14 Jan 2027 (Thu 28 Jan, four weeks late); counted back, the full two weeks lie
    before the course day: Wed 30 Dec 2026, "Please check" (``medium``). The stored reading stays as read."""
    verified, result = computed(relative(2), BACK)
    assert verified.reasons == (PERIOD_COUNTED_BACK,) and verified.needs_check
    assert verified.item.date.amount == 2
    assert (result.due_date, result.receipt.confidence) == ("2026-12-30", "medium")
    assert REASON_TEXT[PERIOD_COUNTED_BACK] in result.receipt.warnings
    assert consistency_reasons(verified.item, [(1, BACK, [], "text")]) == (PERIOD_COUNTED_BACK,)
    # read back already: the same date, nothing to check
    agreed, same = computed(relative(-2), BACK)
    assert agreed.reasons == () and (same.due_date, same.receipt.confidence) == ("2026-12-30", "high")


def test_a_period_whose_direction_is_open_keeps_the_reading_at_low() -> None:
    quote = "Die Kursgebühr ist zwei Wochen und damit rechtzeitig vor Kursbeginn am 14.01.2027 zu zahlen."
    verified, result = computed(relative(2), quote)
    assert verified.reasons == (PERIOD_DIRECTION_UNCLEAR,)
    assert (result.due_date, result.receipt.confidence) == ("2027-01-28", "low")


def test_a_day_of_the_month_the_quote_names_ends_the_period_there() -> None:
    quote = "Bitte zahlen Sie bis zum Ende des Folgemonats."
    spec = relative(1, "months", anchor="document_date", anchor_date=None, day_of_month=31)
    verified, result = computed(spec, quote)
    assert verified.reasons == ()
    assert (result.due_date, result.receipt.confidence) == ("2026-12-31", "high")


def test_a_day_of_the_month_the_quote_does_not_name_never_makes_the_date_later() -> None:
    """ "innerhalb eines Monats" read with the month's end: the end is the reading's, not the letter's — the
    period's own end (Sun 20 Dec, moved to Mon 21 Dec) counts, "Please check"; a day before it stays."""
    quote = "Bitte zahlen Sie innerhalb eines Monats."
    spec = relative(1, "months", anchor="document_date", anchor_date=None, day_of_month=31)
    verified, result = computed(spec, quote)
    assert verified.reasons == (END_DAY_NOT_IN_QUOTE,)
    assert (result.due_date, result.receipt.confidence) == ("2026-12-21", "medium")
    assert result.receipt.warnings[-1] == (
        "Read as ending on Thu 31 Dec 2026, a day of the month the letter's sentence doesn't name: we show the "
        "earlier date the period itself ends on."
    )
    earlier = spec.model_copy(update={"day_of_month": 15})
    _, kept = computed(earlier, quote)
    assert (kept.due_date, kept.receipt.confidence) == ("2026-12-15", "medium")


def test_the_end_of_the_month_before_an_event_is_grounded_and_dated_in_that_month() -> None:
    """ "bis zum Ende des Vormonats" before a course that starts Mon 1 Mar 2027, read as one month back to the
    month's end: the quote names both, so nothing is flagged, and the date is February's last day — Sun 28 Feb
    2027, kept (a period counted back never ends later) — never January's, a month early."""
    quote = "Ihre Abmeldung vom Kurs, der am 01.03.2027 beginnt, muss bis zum Ende des Vormonats bei uns eingehen."
    spec = relative(-1, "months", day_of_month=31, anchor_date="2027-03-01", nature="declaration")
    verified, result = computed(spec, quote)
    assert verified.reasons == () and not verified.needs_check
    assert (result.due_date, result.receipt.confidence) == ("2027-02-28", "high")
    # read forward from the course start: counted back to the same day, one level lower
    forward, again = computed(spec.model_copy(update={"amount": 1}), quote)
    assert forward.reasons == (PERIOD_COUNTED_BACK,)
    assert (again.due_date, again.receipt.confidence) == ("2027-02-28", "medium")
    # the 15th of the month before
    fifteenth = quote.replace("Ende des Vormonats", "15. des Vormonats")
    _, mid = computed(spec.model_copy(update={"day_of_month": 15}), fifteenth)
    assert (mid.due_date, mid.receipt.confidence) == ("2027-02-15", "high")


def test_the_end_of_the_twelfth_month_is_twelve_months_never_a_later_month_end() -> None:
    """ "bis zum Ablauf des zwölften Monats nach Zugang" (§ 556 Abs. 3 S. 5 BGB) read as twelve months from the day
    the letter states it was delivered: stated, so ``high`` — Sat 20 Nov 2027, moved to Mon 22 Nov. Read to the
    twelfth month's last day (Tue 30 Nov 2027), that day is the reading's: the earlier day-for-day end counts,
    "Please check"."""
    quote = (
        "Einwände teilen Sie uns bitte bis zum Ablauf des zwölften Monats nach Zugang dieser Abrechnung mit."
    )
    spec = relative(12, "months", anchor="explicit_date", anchor_date="2026-11-20", nature="objection")
    page = f"Zugestellt am 20.11.2026.\n{quote}"
    verified, result = computed(spec, quote, page)
    assert verified.reasons == () and (result.due_date, result.receipt.confidence) == ("2027-11-22", "high")
    month_end, later = computed(spec.model_copy(update={"day_of_month": 31}), quote, page)
    assert month_end.reasons == (END_DAY_NOT_IN_QUOTE,) and month_end.needs_check
    assert (later.due_date, later.receipt.confidence) == ("2027-11-22", "medium")


def test_a_spec_without_a_day_of_the_month_serialises_as_before_it_existed() -> None:
    """Stored to-dos, Ask's ledger fingerprint and its recorded tool results hold specs as they were: an empty
    ``day_of_month`` is left out of a dump, a set one is kept."""
    spec = relative(1, "months")
    assert "day_of_month" not in spec.model_dump() and '"day_of_month"' not in spec.model_dump_json()
    month_end = spec.model_copy(update={"day_of_month": 31})
    assert DateSpec.model_validate_json(month_end.model_dump_json()) == month_end
    assert DateSpec.model_validate_json(spec.model_dump_json()).day_of_month is None


# --------------------------------------------------------------------------------------------------
# The kind of day a period counts: the quote's, when the reading names another
# --------------------------------------------------------------------------------------------------


def test_a_period_counted_in_another_kind_of_day_than_the_quote_s_is_counted_in_the_quote_s() -> None:
    """ "innerhalb von 5 Werktagen" read as 5 working days (Monday to Friday): Werktage count Saturdays, so the
    letter's period ends earlier — the quote's kind of day counts, "Please check", with a word on the reading's.
    From Fri 20 Nov 2026: 5 Werktage → Thu 26 Nov; 5 Arbeitstage → Fri 27 Nov."""
    werktage = "Bitte zahlen Sie innerhalb von 5 Werktagen nach dem Datum dieses Schreibens."
    spec = relative(5, "business_days", anchor="document_date", anchor_date=None)
    verified, result = computed(spec, werktage)
    assert verified.reasons == (PERIOD_NOT_IN_QUOTE,)
    assert (result.due_date, result.receipt.confidence) == ("2026-11-26", "medium")
    assert result.receipt.warnings[-1] == (
        "Counted in Werktage (Monday to Saturday), as the letter's sentence says — it was read as working days "
        "(Monday to Friday)."
    )
    # read as calendar days though the letter counts Arbeitstage: the letter's later end is its own, grounded
    arbeitstage = werktage.replace("Werktagen", "Arbeitstagen")
    _, calendar = computed(spec.model_copy(update={"unit": "days"}), arbeitstage)
    assert (calendar.due_date, calendar.receipt.confidence) == ("2026-11-27", "medium")
    # read in the quote's kind: as read, nothing said
    agreed, same = computed(spec, arbeitstage)
    assert agreed.reasons == () and (same.due_date, same.receipt.confidence) == ("2026-11-27", "high")
    # a quote with that number in two other kinds, or in none, settles nothing: as read
    both = (
        "Bitte zahlen Sie innerhalb von 5 Werktagen, spätestens aber 5 Tage nach dem Datum dieses Schreibens."
    )
    _, open_ = computed(spec, both)
    assert open_.due_date == "2026-11-27"


def test_quote_unit_keeps_what_it_cannot_settle() -> None:
    assert quote_unit(relative(5, "business_days"), "innerhalb von 5 Werktagen").unit == "werktage"
    assert quote_unit(relative(-5, "werktage"), "5 Arbeitstage vor dem Termin").unit == "business_days"
    for spec, quote in (
        (relative(2, "weeks"), "innerhalb von 14 Tagen"),
        (relative(5, "days"), "innerhalb von 6 Werktagen"),
        (relative(5, "days"), "innerhalb von 5 Tagen"),
        (DateSpec(type="fixed", date="2026-12-01"), "5 Werktage"),
    ):
        assert quote_unit(spec, quote) is spec, quote
