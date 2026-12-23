"""A letter that says which days its own period in working days counts (§ 186 BGB): the engine's side.

What :mod:`ordnung.ingest.day_definitions` found is given here as facts (``RuleContext.day_definitions``). Leaving
days out makes a date later, so half of this file is what must *not* move it: a period the law or a court sets, a
definition beside another period, one not read in full, one that leaves out more than a month.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from ordnung.models import ComputationReceipt, DateSpec
from ordnung.rules import RuleContext, compute_due
from ordnung.rules.own_days import (
    MOST_LEFT_OUT,
    DayDefinition,
    DaySpan,
    Doubt,
    counted_with,
    own_days,
    plain_words,
)
from ordnung.rules.periods import add_period, latest_receipt_for

D = date.fromisoformat

EVES = (
    DaySpan(date(2024, 12, 24), date(2024, 12, 24), yearly=True),
    DaySpan(date(2024, 12, 31), date(2024, 12, 31), yearly=True),
)
#: 24 December to 1 January, every year.
CLOSURE = DaySpan(date(2023, 12, 24), date(2024, 1, 1), yearly=True)
QUOTE = "Melden Sie sich binnen 6 Arbeitstagen ab dem Datum dieses Briefes."


def definition(
    *left_out: DaySpan,
    amount: int = 6,
    unit: Any = "business_days",
    sentence: str = QUOTE,
    saturdays: bool | None = None,
    doubt: Doubt | None = None,
    words: str = "der 24. und der 31. Dezember zählen nicht mit",
) -> DayDefinition:
    return DayDefinition(amount, unit, plain_words(sentence), words, left_out, saturdays, doubt)


def due(
    *definitions: DayDefinition,
    amount: int = 6,
    unit: Any = "business_days",
    quote: str | None = QUOTE,
    text: str = "",
    nature: Any = "declaration",
    written: str = "2026-12-18",
    region: str | None = "HE",
    day: str | None = None,
    legal_basis: str | None = None,
    **facts: Any,
) -> ComputationReceipt:
    """The date of a period from the letter's date (a Friday) — or before ``day`` — with these definitions."""
    spec = DateSpec(
        type="relative",
        amount=amount,
        unit=unit,
        anchor="explicit_date" if day else "document_date",
        anchor_date=day,
        nature=nature,
        text=text,
        legal_basis=legal_basis,
    )
    ctx = RuleContext(
        today=D(written),
        document_date=D(written),
        region=region,
        quote=quote,
        day_definitions=definitions,
        **facts,
    )
    return compute_due(spec, ctx)


def step(receipt: ComputationReceipt) -> str:
    """The step that names the letter's own count, "" when there is none."""
    return next((s.label for s in receipt.steps if s.rule_id == "letter_counts_days"), "")


def about(receipt: ComputationReceipt) -> str:
    """The warning about the letter's own count, "" when there is none."""
    return next((w for w in receipt.warnings if "days" in w and w.startswith("The letter ")), "")


# ------------------------------------------------------------------------------------ the days


@pytest.mark.parametrize(
    ("days", "inside", "outside"),
    [
        (
            DaySpan(D("2026-12-28"), D("2026-12-30")),
            ["2026-12-28", "2026-12-30"],
            ["2026-12-31", "2027-12-29"],
        ),
        (EVES[0], ["2026-12-24", "2031-12-24"], ["2026-12-23", "2026-12-25"]),
        (CLOSURE, ["2026-12-24", "2026-12-31", "2027-01-01"], ["2026-12-23", "2027-01-02", "2027-07-01"]),
    ],
)
def test_the_days_a_letter_leaves_out(days: DaySpan, inside: list[str], outside: list[str]) -> None:
    assert all(days.covers(D(day)) for day in inside)
    assert not any(days.covers(D(day)) for day in outside)


def test_the_length_of_what_is_left_out() -> None:
    assert (EVES[0].length, CLOSURE.length) == (1, 9)


def test_a_period_leaves_the_days_out_forward_and_backward() -> None:
    assert add_period(D("2026-12-18"), 6, "business_days")[0] == D("2026-12-29")
    assert add_period(D("2026-12-18"), 6, "business_days", left_out=EVES)[0] == D("2026-12-30")
    assert add_period(D("2026-12-18"), 6, "werktage", left_out=EVES)[0] == D("2026-12-29")
    assert latest_receipt_for(D("2027-01-05"), 4, "business_days") == D("2026-12-29")
    assert latest_receipt_for(D("2027-01-05"), 4, "business_days", left_out=EVES) == D("2026-12-28")


# --------------------------------------------------------------------------------- which period


@pytest.mark.parametrize(
    "quote",
    [
        QUOTE,
        "melden sie sich binnen 6 arbeitstagen",  # a part of the sentence
        f"Bitte lesen Sie genau. {QUOTE} Vielen Dank.",  # the sentence within a longer quote
        "Melden Sie sich „binnen 6 Arbeitstagen“ – ab dem Datum",  # other marks
    ],
)
def test_a_definition_is_about_the_period_quoted(quote: str) -> None:
    for amount in (6, -6):
        own = own_days([definition(*EVES)], amount, "business_days", quote)
        assert own is not None
        assert (own.left_out, own.doubt) == (EVES, None)


@pytest.mark.parametrize(
    ("amount", "unit", "quote"),
    [
        (6, "business_days", None),  # a recurring to-do, a date computed without its quote
        (6, "business_days", "  –  "),
        (5, "business_days", QUOTE),
        (6, "werktage", QUOTE),
        (6, "weeks", QUOTE),
        # the only one of its length, but in another sentence: the letter writes this one another way
        (6, "business_days", "Melden Sie sich binnen einer Woche, spätestens nach sechs Arbeitstagen."),
    ],
)
def test_a_definition_is_about_no_other_period(amount: int, unit: Any, quote: str | None) -> None:
    assert own_days([definition(*EVES)], amount, unit, quote) is None


def test_of_two_periods_of_one_length_the_quote_tells_which() -> None:
    first = definition(*EVES, sentence="Die Prüfung dauert 6 Arbeitstage, der 24. Dezember zählt nicht mit.")
    second = definition(sentence="Zahlen Sie dann binnen 6 Arbeitstagen.", words="")

    def said(quote: str, *periods: DayDefinition) -> DayDefinition | None:
        return own_days(periods, 6, "business_days", quote)

    assert said("Die Prüfung dauert 6 Arbeitstage", first, second) == first
    assert said("Zahlen Sie dann binnen 6 Arbeitstagen.", first, second) is None
    assert said("Antworten Sie binnen 6 Arbeitstagen.", first, second) is None
    # it fits both, of which the letter says different things, or the same
    assert said("6 Arbeitstage", first, second) == replace(first, doubt="unclear")
    assert said("6 Arbeitstage", first, replace(second, doubt="unread")) == replace(first, doubt="unclear")
    assert said("6 Arbeitstage", first, replace(first, sentence=second.sentence)) == first


def test_more_than_a_month_left_out_is_a_doubt() -> None:
    def doubt(*left_out: DaySpan) -> Doubt | None:
        own = own_days([definition(*left_out, doubt="unread")], 6, "business_days", QUOTE)
        assert own is not None
        return own.doubt

    month = DaySpan(D("2026-12-01"), D("2026-12-31"))
    assert doubt(month) == "unread" and month.length == MOST_LEFT_OUT
    assert doubt(month, EVES[0]) == "too_many"


def test_in_doubt_only_the_earlier_date_is_counted() -> None:
    def used(doubt: Any, unit: Any, saturdays: bool | None, *, backward: bool) -> tuple[str, int]:
        own = definition(*EVES, saturdays=saturdays, unit=unit, doubt=doubt)
        counted, left_out = counted_with(own, unit, backward=backward)
        return counted, len(left_out)

    assert used(None, "werktage", False, backward=False) == ("business_days", 2)
    assert used(None, "business_days", None, backward=True) == ("business_days", 2)
    # forward: no day left out, but a Saturday counted makes it earlier
    assert used("unread", "werktage", False, backward=False) == ("werktage", 0)
    assert used("law", "business_days", True, backward=False) == ("werktage", 0)
    # backward: days left out make it earlier, a Saturday counted later — a month of days never
    assert used("unclear", "werktage", False, backward=True) == ("business_days", 2)
    assert used("unread", "business_days", True, backward=True) == ("business_days", 2)
    assert used("too_many", "business_days", None, backward=True) == ("business_days", 0)


# --------------------------------------------------------------------------------- counted so


def test_24_and_31_december_left_out() -> None:
    plain, receipt = due(), due(definition(*EVES))
    assert (plain.due_date, receipt.due_date) == ("2026-12-29", "2026-12-30")
    assert step(receipt) == (
        "The letter says how it counts its days (“der 24. und der 31. Dezember zählen nicht mit”): "
        "Thu 24 Dec 2026 is left out"
    )
    assert about(receipt) == (
        "The letter leaves days out of its own count (“der 24. und der 31. Dezember zählen nicht mit”). A plain count "
        "of working days would end on Tue 29 Dec 2026: acting by then is on time either way."
    )
    assert receipt.confidence == plain.confidence  # it is what the letter says: no doubt
    assert "letter_counts_days" in receipt.rule_ids and "letter_counts_days" not in plain.rule_ids


def test_a_closure_over_the_turn_of_the_year() -> None:
    receipt = due(definition(CLOSURE, words="die Tage unserer Schließung zählen nicht"))
    assert receipt.due_date == "2027-01-06"
    assert "Thu 24 Dec, Mon 28 Dec, Tue 29 Dec, Wed 30 Dec and Thu 31 Dec 2026 are left out" in step(receipt)


def test_many_days_are_named_by_the_first_and_the_last() -> None:
    weeks = DaySpan(D("2026-12-21"), D("2027-01-08"))
    receipt = due(definition(weeks))
    assert receipt.due_date == "2027-01-18"
    assert "Mon 21 Dec, Tue 22 Dec, Wed 23 Dec, 9 more and Fri 8 Jan 2027 are left out" in step(receipt)


def test_saturday_is_no_werktag_for_this_letter() -> None:
    quote = "Zahlen Sie innerhalb von 6 Werktagen."
    said = definition(
        unit="werktage", sentence=quote, saturdays=False, words="Als Werktage gelten Montag bis Freitag"
    )
    facts: dict[str, Any] = {"unit": "werktage", "quote": quote, "nature": "payment", "written": "2026-09-04"}
    assert due(**facts).due_date == "2026-09-11"
    receipt = due(said, **facts)
    assert receipt.due_date == "2026-09-14"
    assert step(receipt).endswith("Saturdays are not counted")
    assert "would end on Fri 11 Sep 2026" in about(receipt)


def test_a_saturday_counted_makes_it_earlier_without_a_warning() -> None:
    receipt = due(definition(saturdays=True, words="Samstage zählen mit"), written="2026-09-04")
    assert due(written="2026-09-04").due_date == "2026-09-14"
    assert receipt.due_date == "2026-09-11"
    assert step(receipt).endswith("(“Samstage zählen mit”): Saturdays are counted")
    assert about(receipt) == ""


def test_a_definition_that_changes_nothing_is_not_shown() -> None:
    plain = due(written="2026-09-04")
    for said in (definition(*EVES), definition(saturdays=False, words="Arbeitstage sind Montag bis Freitag")):
        assert due(said, written="2026-09-04") == plain


def test_counted_back_the_days_left_out_make_it_earlier() -> None:
    quote = "Sagen Sie spätestens 4 Arbeitstage vor dem 6. Januar 2027 ab."
    said = definition(*EVES, amount=4, sentence=quote)
    facts: dict[str, Any] = {"amount": -4, "day": "2027-01-06", "quote": quote}
    plain, receipt = due(**facts), due(said, **facts)
    assert (plain.due_date, receipt.due_date) == ("2026-12-29", "2026-12-28")
    assert step(receipt).endswith("Thu 31 Dec 2026 is left out")
    assert about(receipt) == ""


def test_counted_back_a_saturday_the_letter_counts_makes_it_later_and_is_said() -> None:
    quote = "Sagen Sie spätestens 4 Arbeitstage vor dem 14. September 2026 ab."
    facts: dict[str, Any] = {"amount": -4, "day": "2026-09-14", "quote": quote, "written": "2026-09-01"}
    receipt = due(definition(saturdays=True, amount=4, sentence=quote, words="Samstage zählen mit"), **facts)
    assert (due(**facts).due_date, receipt.due_date) == ("2026-09-07", "2026-09-08")
    assert about(receipt) == (
        "The letter counts Saturdays (“Samstage zählen mit”). A plain count of working days would end on Mon 7 Sep 2026: "
        "acting by then is on time either way."
    )


def test_with_the_land_unknown_a_holiday_left_out_anyway_is_no_question() -> None:
    # 6 January is a holiday in three Länder; the letter leaves it out of its count itself
    epiphany = DaySpan(D("2027-01-04"), D("2027-01-06"))
    plain = due(region=None, written="2026-12-30")
    receipt = due(definition(epiphany), region=None, written="2026-12-30")
    assert any("Wed 6 Jan 2027" in warning for warning in plain.warnings)
    assert not any("Wed 6 Jan 2027" in warning for warning in receipt.warnings)
    quote = "Sagen Sie spätestens 4 Arbeitstage vor dem 11. Januar 2027 ab."
    facts: dict[str, Any] = {"amount": -4, "day": "2027-01-11", "quote": quote, "region": None}
    said = definition(epiphany, amount=4, sentence=quote)
    assert due(said, **facts).due_date == "2026-12-29"
    assert not any("Wed 6 Jan 2027" in warning for warning in due(said, **facts).warnings)


# ------------------------------------------------------------------------- must not move it later


@pytest.mark.parametrize(
    "facts",
    [
        {"nature": "objection"},
        {"nature": "appointment"},
        {"court": True},
        {"rent": True, "nature": "payment"},
        {"text": "Widerspruch binnen 6 Arbeitstagen"},
        {"text": "gesetzliche Frist von 6 Arbeitstagen"},
        {"text": "nach § 28 VwVfG binnen 6 Arbeitstagen"},
        {"text": "the statutory period of 6 working days"},
        # … by its name, an agreement, a court or an authority that isn't the sender
        {"quote": "Laut Gesetz haben Sie dafür 6 Arbeitstage."},
        {"quote": "Das Arbeitszeitgesetz lässt Ihnen 6 Arbeitstage."},
        {"quote": "Gesetzlich vorgesehen sind 6 Arbeitstage."},
        {"quote": "Der Haustarifvertrag verlangt den Antrag binnen 6 Arbeitstagen."},
        {"quote": "Nach der Betriebsvereinbarung melden Sie sich binnen 6 Arbeitstagen."},
        {"quote": "Das Landgericht erwartet Ihre Antwort binnen 6 Arbeitstagen."},
        {"quote": "Die Baubehörde hat Ihnen 6 Arbeitstage gegeben."},
        {"quote": "The court gave you 6 working days."},
        {"quote": "Under the law you have 6 working days."},
        # … a right a law or a contract gives
        {"quote": "Den Kauf können Sie binnen 6 Arbeitstagen widerrufen."},
        {"quote": "Kündigen können Sie binnen 6 Arbeitstagen."},
        {"quote": "Einwendungen nehmen wir 6 Arbeitstage lang entgegen."},
        {"quote": "Die Miete ist binnen 6 Arbeitstagen fällig."},
    ],
)
def test_a_period_the_law_or_a_court_sets_is_not_counted_the_senders_way(facts: dict[str, Any]) -> None:
    receipt = due(definition(*EVES, sentence=facts.get("quote", QUOTE)), **facts)
    assert receipt.due_date == due(**facts).due_date
    assert step(receipt) == ""
    assert "set by law or by a court" in about(receipt) and "please check" in about(receipt)
    assert "Counted the letter's way it would be" in about(receipt)
    assert receipt.confidence != "high"


@pytest.mark.parametrize("cited", ["§ 187 BGB", "§§ 187, 188 BGB", "§ 193 BGB"])
def test_the_rules_for_counting_set_no_period(cited: str) -> None:
    assert due(definition(*EVES), text=f"binnen 6 Arbeitstagen ({cited})").due_date == "2026-12-30"
    assert due(definition(*EVES), legal_basis=cited).due_date == "2026-12-30"


@pytest.mark.parametrize(
    "cited", ["§ 5 Abs. 1 EFZG", "§ 99 Abs. 3 BetrVG", "Art. 12 DSGVO", "§§ 187, 286 BGB"]
)
def test_a_provision_only_the_reading_cites_sets_the_period_too(cited: str) -> None:
    receipt = due(definition(*EVES), legal_basis=cited)
    assert receipt.due_date == "2026-12-29" and "set by law or by a court" in about(receipt)


@pytest.mark.parametrize(
    "quote",
    [
        "Melden Sie sich beim Amt binnen 6 Arbeitstagen.",
        "Senden Sie alles fristgerecht binnen 6 Arbeitstagen, das hat insgesamt Zeit.",
        "Zahlen Sie binnen 6 Arbeitstagen, gesetzliche Feiertage zählen nicht.",
    ],
)
def test_a_period_the_sender_sets_itself_is_counted_its_way(quote: str) -> None:
    assert due(definition(*EVES, sentence=quote), quote=quote).due_date == "2026-12-30"


@pytest.mark.parametrize(
    ("said", "why"),
    [
        (definition(*EVES, doubt="unclear"), "it may not mean this period"),
        (definition(*EVES, doubt="unread"), "we couldn't read which days"),
    ],
)
def test_in_doubt_the_earlier_date_stays_and_the_letter_is_to_be_checked(
    said: DayDefinition, why: str
) -> None:
    plain, receipt = due(), due(said)
    assert receipt.due_date == plain.due_date == "2026-12-29"
    assert why in about(receipt) and "We kept the earlier date — please check." in about(receipt)
    assert (plain.confidence, receipt.confidence) == ("high", "medium")
    assert step(receipt) == ""


def test_the_date_the_letters_way_is_named_when_it_can_be_told() -> None:
    assert "it would be Wed 30 Dec 2026" in about(due(definition(*EVES, doubt="unclear")))
    # not when only some of the days were read: that date would be nobody's
    assert "it would be" not in about(due(definition(*EVES, doubt="unread")))


def test_a_doubt_that_changes_nothing_is_not_shown() -> None:
    plain = due(written="2026-09-04")
    assert due(definition(*EVES, doubt="unclear"), written="2026-09-04") == plain
    assert due(definition(*EVES), written="2026-09-04", court=True) == due(written="2026-09-04", court=True)


@pytest.mark.parametrize(
    ("untold", "why"),
    [
        (definition(doubt="unread", words="unsere Brückentage zählen nicht"), "we couldn't read which days"),
        (definition(DaySpan(D("2026-06-19"), D("2027-03-31"))), "more than a month of days"),
    ],
)
def test_days_that_cant_be_told_are_shown_only_where_they_may_make_it_too_late(
    untold: DayDefinition, why: str
) -> None:
    assert due(untold, written="2026-09-04") == due(written="2026-09-04")
    quote = "Sagen Sie spätestens 6 Arbeitstage vor dem 14. September 2026 ab."
    facts: dict[str, Any] = {"amount": -6, "day": "2026-09-14", "quote": quote}
    back = due(replace(untold, sentence=plain_words(quote)), **facts)
    assert back.due_date == due(**facts).due_date
    assert why in about(back) and "so act earlier to be safe — please check." in about(back)


@pytest.mark.parametrize("doubt", ["unread", "unclear"])
def test_counted_back_in_doubt_the_earlier_date_leaves_the_days_out(doubt: Doubt) -> None:
    quote = "Sagen Sie spätestens 4 Arbeitstage vor dem 6. Januar 2027 ab."
    said = definition(*EVES, amount=4, sentence=quote, doubt=doubt)
    receipt = due(said, amount=-4, day="2027-01-06", quote=quote)
    assert receipt.due_date == "2026-12-28"
    assert ("so act earlier to be safe" if doubt == "unread" else "We kept the earlier date") in about(
        receipt
    )
    assert "please check" in about(receipt)


def test_a_flood_of_days_never_moves_a_date_or_runs_on() -> None:
    always = DaySpan(D("2024-01-01"), D("2024-12-31"), yearly=True)
    assert due(definition(always)).due_date == "2026-12-29"
    assert due(definition(*(EVES * 40), always, doubt="unclear")).due_date == "2026-12-29"


def test_a_period_in_weeks_or_months_is_never_counted_so() -> None:
    quote = "Melden Sie sich binnen 2 Wochen; der 24. Dezember zählt nicht mit."
    facts: dict[str, Any] = {"amount": 2, "unit": "weeks", "quote": quote}
    assert due(definition(*EVES, amount=2, sentence=quote), **facts) == due(**facts)
