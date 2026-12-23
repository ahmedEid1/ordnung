"""What a contract's own words say beyond its read fields (:mod:`ordnung.contract_words`)."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from helpers_tables import check_rows
from ordnung.contract_words import own_words
from ordnung.models import Contract, ContractComputation, Evidence
from ordnung.rules import RuleContext, compute_contract
from ordnung.secretary.ledger import is_decision

NOTICE_ENDS = [
    ("Die Kündigungsfrist beträgt sechs Wochen zum Quartalsende.", "quarter"),
    ("Kündbar mit drei Monaten Frist zum Ende eines jeden Kalendervierteljahres.", "quarter"),
    ("Either side may give three months' notice to the end of a calendar quarter.", "quarter"),
    (
        "Der Austritt ist mit einer Frist von einem Monat zum Ende des Kalenderhalbjahres möglich.",
        "half_year",
    ),
    ("Der Austritt ist zum Jahresende mit einer Frist von drei Monaten zu erklären.", "year_end"),
    ("Eine Kündigung ist zum Schluss eines Kalenderjahres möglich.", "calendar_year"),
    ("Kündigungsfrist: drei Monate zum Quartalsende", "quarter"),
    ("mit dreimonatiger Frist zum Ende eines Quartals kündbar", "quarter"),
    ("nur zum nächsten Quartalsende kündbar", "quarter"),
    # a year that isn't called the calendar year: the contract's own may be meant (the rules plan both)
    (
        "Das Abonnement verlängert sich um ein weiteres Jahr, wenn es nicht mit einer Frist von drei Monaten zum "
        "Ablauf eines Jahres gekündigt wird.",
        "year",
    ),
    ("Notice: three months to the end of the year", "year"),
    # the notice's period written another way, or right before its end
    ("Die Kündigungsfrist beträgt sechs (6) Wochen zum Quartalsende.", "quarter"),
    ("Kündbar mit einer Frist von einem Vierteljahr zum Ende eines Kalenderhalbjahres.", "half_year"),
    ("Der Austritt ist mit vierteljährlicher Frist zum Jahresende zulässig.", "year_end"),
    ("Kündbar mit einer Frist von einem halben Jahr zum Schluss eines Kalenderjahres.", "calendar_year"),
    ("Eine Kündigung muss sechs Wochen vor Ablauf des Kalenderjahres eingehen.", "calendar_year"),
    ("Notice must reach us six weeks prior to the end of a calendar quarter.", "quarter"),
    ("Kündbar mit sechs Wochen Frist zum Quartal.", "quarter"),
    # an association's financial year may end on any day (30 June): its own kind of end, unless the words make it the
    # calendar's
    ("Der Austritt ist mit sechs Wochen Frist zum Ende des Geschäftsjahres zu erklären.", "business_year"),
    ("Der Austritt ist mit sechs Wochen Frist zum Ende eines Vereinsjahres zu erklären.", "business_year"),
    (
        "Der Austritt ist mit sechs Wochen Frist zum Ende des Geschäftsjahres möglich. Geschäftsjahr ist das "
        "Kalenderjahr.",
        "year_end",
    ),
    (
        "Der Austritt ist mit sechs Wochen Frist zum Ende des Geschäftsjahres (31. Dezember) möglich.",
        "year_end",
    ),
    ("Kündigungsfrist: sechs Wochen zum Geschäftsjahresende (Kalenderjahr)", "year_end"),
    (
        "Der Austritt ist mit sechs Wochen Frist zum Schluss des Geschäftsjahres möglich. Das Geschäftsjahr läuft vom "
        "1. Januar bis zum 31. Dezember.",
        "year_end",
    ),
    (
        "Der Austritt ist mit sechs Wochen Frist zum Ende des Geschäftsjahres möglich. Das Geschäftsjahr läuft vom "
        "1. Juli bis zum 30. Juni, der Beitrag gilt für das Kalenderjahr.",
        "business_year",
    ),
    # … and only where no sentence gives the notice another end of its own; the end of something else is none
    (
        "Kündbar mit sechs Wochen Frist zum Quartalsende. Ihre Kündigung zum Ende des Geschäftsjahres ist da.",
        "quarter",
    ),
    (
        "Kündbar mit sechs Wochen Frist zum Ende des Geschäftsjahres, für Schüler zum Quartalsende.",
        "business_year",
    ),
    (
        "Die Kündigungsfrist beträgt sechs Wochen zum 30.06. Bei Kündigung zum Ende des Geschäftsjahres entfällt der Bonus.",
        "mid_year",
    ),
    (
        "Bei einer Kündigung zum Jahresende entfällt der Bonus. Austritt mit sechs Wochen Frist zum Geschäftsjahresende.",
        "business_year",
    ),
    ("Die Versammlung findet zum Ende des Geschäftsjahres statt. Kündbar mit sechs Wochen Frist.", None),
    # an end by its days, without a year
    ("Der Austritt ist mit sechs Wochen Frist zum 31.12. eines jeden Jahres möglich.", "calendar_year"),
    ("Der Austritt ist mit sechs Wochen Frist zum 31. Dezember möglich.", "calendar_year"),
    ("Kündbar mit sechs Wochen Frist zum 30.06. oder zum 31.12.", "half_year"),
    ("Kündbar mit sechs Wochen Frist zum 31.3., 30.6., 30.9. und 31.12. eines Jahres.", "quarter"),
    ("Der Austritt ist mit sechs Wochen Frist zum 30. Juni möglich.", "mid_year"),
    # … joined in every usual way, and in one that isn't known no day at all: never the first one alone
    ("Kündbar mit sechs Wochen Frist zum 30.06. bzw. 31.12.", "half_year"),
    ("Kündbar mit sechs Wochen Frist zum 30.06. sowie zum 31.12. eines Jahres.", "half_year"),
    ("Kündbar mit sechs Wochen Frist zum 30.06. u. 31.12.", "half_year"),
    ("Kündbar mit sechs Wochen Frist zum 30. Juni & 31. Dezember.", "half_year"),
    ("Kündbar mit sechs Wochen Frist zum 30.06. (Sommer) oder 31.12. (Winter).", None),
    ("Kündbar mit sechs Wochen Frist zum 30.06.; 31.12.", None),
    # … beside the day by which it must be declared, or another sentence's day
    ("Kündbar mit drei Monaten Frist zum 31.12. Der Beitrag ist zum 01.04. fällig.", "calendar_year"),
    ("Kündbar mit drei Monaten Frist zum 31.12. und bis zum 30.09. zu erklären.", "calendar_year"),
    # … an end in words comes first, whatever day stands beside it
    ("Kündbar mit sechs Wochen Frist zum Quartalsende, erstmals zum 31.12.", "quarter"),
    (
        "Der Beitrag ist zum 31.12. fällig, die Kündigungsfrist beträgt sechs Wochen zum Quartalsende.",
        "quarter",
    ),
    # … never other days, nor a day of one year
    ("Kündbar mit sechs Wochen Frist zum 31.03. oder 30.09.", None),
    ("Kündbar mit sechs Wochen Frist zum 30.06. oder 31.12.2028.", None),
    ("Kündbar mit sechs Wochen Frist zum 31. Dezember 2028.", None),
    # "vor …" bounds something else unless the period stands right before it
    ("Kündigungen vor Jahresende bearbeiten wir im Januar.", None),
    ("Kündbar mit sechs Wochen Frist zum Quartalsende, für Schüler auch vor Jahresende.", "quarter"),
    # a contract's own year, a month's end, a date, no notice at all
    ("Kündbar mit einem Monat Frist zum Ende des Vertragsjahres.", None),
    ("Kündbar mit einem Monat Frist zum Monatsende.", None),
    ("Kündbar mit einer Frist von drei Monaten zum 31.12.2027.", None),
    ("Die Rechnung kommt zum Ende eines Quartals.", None),
    # two ends in the sentences: neither
    ("Kündigung zum Quartalsende, für Schüler zum Jahresende.", None),
    # another thing's end beside the notice: leave, a price, a bonus, a payment
    (
        "Der Vertrag ist mit drei Monaten Frist zum Monatsende kündbar; Resturlaub ist bis zum Jahresende zu nehmen.",
        None,
    ),
    (
        "Kündigung jederzeit mit einer Frist von drei Monaten möglich. Der Aktionspreis gilt bis zum Jahresende.",
        None,
    ),
    ("Kündbar mit drei Monaten Frist, Preisgarantie bis Ende des Kalenderjahres.", None),
    ("Bei einer Kündigung zum Jahresende entfällt der Bonus.", None),
    ("Der Beitrag wird zum Quartalsende abgebucht, die Kündigungsfrist beträgt drei Monate.", None),
    ("Die Jahresprämie wird zum Jahresende gezahlt und entfällt bei Kündigung.", None),
    (
        "Preise ändern wir mit einer Frist von drei Monaten zum Quartalsende. Die Kündigungsfrist beträgt drei Monate.",
        None,
    ),
]


def test_the_end_a_notice_runs_to() -> None:
    def check(quote: str, end: str | None) -> None:
        assert own_words("Vertrag", ["Der Beitrag ist monatlich fällig.", quote])["notice_to"] == end

    check_rows(NOTICE_ENDS, check)


BUSINESS_YEARS: list[tuple[str, int | None]] = [
    # (what the rules say about the year, the month it ends in)
    ("Der Austritt ist nur zum Ende des Geschäftsjahres (30.06.) möglich.", None),
    ("Der Austritt ist nur zum Ende des Geschäftsjahres (= 30. September) möglich.", None),
    ("Der Austritt ist nur zum Ende des Geschäftsjahres, jeweils am 31. März, möglich.", None),
    ("Der Austritt ist nur zum Ende des Geschäftsjahres (1.8. - 31.7.) möglich.", 7),
    ("Das Geschäftsjahr endet am 30. Juni.", 6),
    ("Beiträge gelten für das Geschäftsjahr (30.06.).", None),
    ("Das Geschäftsjahr des Vereins endet jeweils am 28.02.", 2),
    ("Das Vereinsjahr 2026/27 endet am 31. August 2027.", 8),
    ("Geschäftsjahresende ist der 31. Mai.", 5),
    ("Geschäftsjahr: 01.10.2026 bis 30.09.2027", 9),
    ("Unser Geschäftsjahr läuft vom 1. April eines Jahres bis zum 31. März des Folgejahres.", 3),
    ("Das Geschäftsjahr beginnt am 1. September.", 8),
    ("Das Geschäftsjahr beginnt am 1. Juli und endet am 30. Juni.", 6),
    ("Das Vereinsjahr ist der Zeitraum vom 1. Oktober bis 30. September.", 9),
    ("Unser Geschäftsjahr umfasst die Monate vom 01.05. eines Jahres bis zum 30.04. des Folgejahres.", 4),
    ("Austreten kann man nur zum Schluss des Vereinsjahres, also zum 31. Mai, mit acht Wochen Frist.", None),
    ("Der Austritt kann nur zum Schluss des Vereinsjahres, also zum 31. Mai, erfolgen.", None),
    (
        "Der Austritt ist zum Ende eines Vereinsjahres, jeweils zum 31.05., mit einer Frist von drei Monaten möglich.",
        None,
    ),
    ("Der Vertrag kann zum Geschäftsjahresende (somit zum 31.05.) gekündigt werden.", None),
    ("Der Austritt ist zum Ende eines jeden Vereinsjahres (31.05. eines jeden Jahres) zu erklären.", None),
    ("Der Austritt muss drei Monate vor Ende des Vereinsjahres (31.05.) erklärt sein.", None),
    # the day by which to give notice, a day that is no month's last, or two years: not known
    ("Die Kündigung ist bis zum 30.09. zu erklären.", None),
    ("Der Austritt ist zum Ende des Geschäftsjahres möglich, spätestens am 30.09. zu erklären.", None),
    ("Der Austritt zum Ende des Geschäftsjahres ist zum 30.09. zu erklären.", None),
    ("Der Austritt ist zum Ende des Geschäftsjahres zum 30.09. schriftlich zu erklären.", None),
    ("Die Kündigung zum Geschäftsjahresende muss uns am 30.09. vorliegen.", None),
    (
        "Kündigungen zum Ende des Geschäftsjahres, jeweils zum 30.09. einzureichen, nimmt der Vorstand an.",
        None,
    ),
    ("Der Austritt ist zum Ende des Geschäftsjahres (30.06.) schriftlich zu erklären.", None),
    # … whatever the words for giving it, also in a bracket, or with the day the notice for 31 Dec has to be there
    ("Die Austrittserklärung zum Geschäftsjahresende ist zum 30.09. beim Vorstand abzugeben.", None),
    ("Der Austritt ist zum Ende des Vereinsjahres, somit zum 30.09. der Geschäftsstelle zu melden.", None),
    ("Der Brief muss zum Ende des Vereinsjahres (also am 30.09.) im Vereinsheim liegen.", None),
    ("Der Austritt muss drei Monate vor Ende des Vereinsjahres (30.09.) erklärt sein.", None),
    ("Letzter Tag für den Austritt zum Geschäftsjahresende ist der 30.09.", None),
    ("Die Frist zum Austritt für das laufende Geschäftsjahr endet am 30.09.", None),
    ("Die Austrittsfrist zum neuen Vereinsjahr endet am 30.09.", None),
    ("Stichtag für das Geschäftsjahresende ist der 30.09.", None),
    # a club's first year, which may be a short one, what comes after its year, and what starts with the next one
    ("Das erste Vereinsjahr endet am 31.08.2019.", None),
    ("Das Rumpfgeschäftsjahr endet am 31.08.2019.", None),
    ("Der Kassenbericht folgt zwei Monate nach Schluss des Geschäftsjahres (28.02.).", None),
    ("Die neue Beitragsordnung zum kommenden Geschäftsjahr beginnt am 1. Mai.", None),
    ("Hinweis: Unser Geschäftsjahr endet am 31. Mai.", 5),
    ("Die Versammlung tagt nach Ende des Geschäftsjahres (31.08.). Unser Geschäftsjahr endet am 31. Mai.", 5),
    # a fee's day, a span that is no whole year, and another year than the club's
    ("Der Beitrag wird zur Mitte des Geschäftsjahres, jeweils am 30.06., abgebucht.", None),
    ("Der Beitrag wird in der Mitte des Geschäftsjahres (30.06.) abgebucht.", None),
    ("Beitrag für das Geschäftsjahr (31.03. fällig): 60 Euro.", None),
    ("Im Geschäftsjahr gilt die Sommerzeit vom 1. April bis 30. September.", None),
    ("Beitrag je Geschäftsjahr. Das Kursjahr läuft vom 1. September bis 31. August.", None),
    ("Der Austritt ist zum Ende des Geschäftsjahres (30.06./31.12.) zu erklären.", None),
    ("Das Geschäftsjahr endet am 15. Juli.", None),
    ("Das Geschäftsjahr beginnt am 15. Juli.", None),
    ("Das Geschäftsjahr endet am 30.00.", None),
    ("Das Geschäftsjahr beginnt am 1.13.", None),
    ("Das Geschäftsjahr endet am 30.06. Das Geschäftsjahr der Jugend endet am 31.07.", None),
]


def test_the_day_a_club_s_year_ends_is_read_from_its_words() -> None:
    rule = "Der Austritt ist mit drei Monaten Frist zum Ende des Geschäftsjahres möglich."

    def check(said: str, month: int | None) -> None:
        words = own_words("Mitgliedschaft Chor", [rule, said], notice=(3, "months"))
        assert (words["notice_to"], words["notice_to_month"]) == ("business_year", month)
        # a sentence that says more than when the year ends, or names a day beside it, leaves the day open
        its_own = month is not None and not re.search(r"Zeitraum|umfasst|Hinweis|Versammlung|1\.8\.", said)
        assert (words["notice_left_open"] == ()) is its_own, words["notice_left_open"]

    check_rows(BUSINESS_YEARS, check)
    calendar = own_words("Mitgliedschaft Chor", [rule, "Das Geschäftsjahr endet am 31. Dezember."])
    assert (calendar["notice_to"], calendar["notice_to_month"]) == ("year_end", None)


CLUB: dict[str, Any] = {
    "name": "Mitgliedschaft Schwimmclub Musterstadt e. V.",
    "category": "membership",
    "start_date": "2021-05-01",
    "initial_term_months": 12,
    "renewal_term_months": 12,
    "notice_value": 3,
    "notice_unit": "months",
}


def test_a_day_beside_a_club_s_year_end_may_be_the_day_to_give_notice_by() -> None:
    """A bracket after "Ende des Geschäftsjahres" may hold that end, or the last day to give notice for another. Taken
    for the year's end alone, it showed a last day up to a year too late: the earliest of all counts, and the others are
    named."""
    six_weeks = "Der Austritt ist sechs Wochen vor Ende des Geschäftsjahres (31.10.) zu erklären."
    three_months = (
        "Der Austritt ist mit drei Monaten Frist zum Ende des Vereinsjahres (30.09.) schriftlich zu erklären."
    )
    for quote, period, today, by, leaving, others in (
        (six_weeks, (6, "weeks"), "2026-10-20", "2026-10-31", "2026-12-31", ("19 Nov 2026", "19 Sep 2027")),
        (six_weeks, (6, "weeks"), "2026-11-02", "2026-11-19", "2026-12-31", ("19 Sep 2027", "31 Oct 2027")),
        (three_months, (3, "months"), "2026-07-14", "2026-09-30", "2026-12-31", ("30 Jun 2027",)),
        (
            three_months,
            (3, "months"),
            "2026-10-14",
            "2026-12-31",
            "2027-12-31",
            ("30 Jun 2027", "30 Sep 2027"),
        ),
        # three months to 31 March are over: by 31 March, it may still be in time
        (
            "Der Austritt ist zum Ende des Geschäftsjahres (31.03.) möglich.",
            (3, "months"),
            "2027-02-10",
            "2027-03-31",
            "2027-12-31",
            ("30 Sep 2027", "31 Dec 2027"),
        ),
    ):
        fields = {**CLUB, "notice_value": period[0], "notice_unit": period[1]}
        plan = compute_contract(
            _contract(quote, **fields).terms(), RuleContext(today=date.fromisoformat(today))
        )
        assert (plan.cancel_by, plan.earliest_exit, plan.confidence) == (by, leaving, "low"), quote
        for other in others:
            assert any(re.search(rf"arrive.* by \w+ {other} to leave", said) for said in plan.warnings), other
    # a sentence about the year itself leaves nothing open, whatever the notice
    said = "Der Austritt ist mit drei Monaten Frist zum Ende des Vereinsjahres möglich. "
    for year in (
        "Das Vereinsjahr endet am 30.09.",
        "Das Vereinsjahr läuft vom 1. Oktober bis 30. September.",
    ):
        plan = compute_contract(_contract(said + year, **CLUB).terms(), RuleContext(today=date(2026, 7, 14)))
        assert (plan.cancel_by, plan.confidence) == ("2027-06-30", "medium"), year
    # a job can end every month by the law's days: no such day comes later than those
    job = {"name": "Anstellungsvertrag", "category": "employment", "start_date": "2020-02-01"}
    quote = "Die Kündigungsfrist beträgt drei Monate zum Ende des Geschäftsjahres (30.09.)."
    terms = _contract(quote, notice_value=3, notice_unit="months", **job).terms()
    plan = compute_contract(terms, RuleContext(today=date(2026, 7, 14)))
    assert plan == compute_contract(
        terms.model_copy(update={"notice_left_open": ()}), RuleContext(today=date(2026, 7, 14))
    )
    assert plan.cancel_by is not None and plan.cancel_by < "2026-08-01"


QUARTERS = ((3, 31), (6, 30), (9, 30), (12, 31))
LEFT_OPEN: list[tuple[str, tuple[tuple[int, int], ...]]] = [
    # (what the contract says about leaving, the days it may run to or have to be there by): any grammar …
    ("Austritte aus dem Schwimmclub nimmt der Vorstand nur zum Jahresende an.", ((12, 31),)),
    ("Der Austritt steht jedem frei. Er ist nur zum Jahresende zulässig.", ((12, 31),)),
    ("Die Mitgliedschaft lässt sich ausschließlich zum Ende eines Kalenderjahres beenden.", ((12, 31),)),
    ("Kündigen kann man bei uns nur zum 31.12.", ((12, 31),)),
    ("Der Austritt aus dem Schwimmclub wird erst zum Quartalsende wirksam.", QUARTERS),
    ("Der Austritt ist einmal im Jahr möglich.", ((12, 31),)),
    ("Eine Kündigung ist nur einmal jährlich möglich.", ((12, 31),)),
    ("You can leave once a year.", ((12, 31),)),
    (
        "Der Austritt ist möglich. Er wird zum 30.06. wirksam, bis dahin ist der Beitrag zu zahlen.",
        ((6, 30), (12, 31)),
    ),
    ("Kündigungen gelten zum Halbjahr.", ((6, 30), (12, 31))),
    # … also by a word for it that no list has, or a year that isn't the calendar's
    (
        "Die Mitgliedschaft kann mit einer Frist von drei Monaten zum Jahresultimo gekündigt werden.",
        ((12, 31),),
    ),
    ("Der Austritt ist mit einer Frist von drei Monaten zur Jahreswende möglich.", ((12, 31),)),
    ("Austritt mit drei Monaten Frist zum Ende d. Kj.", ((12, 31),)),
    ("Kündigungen sind mit drei Monaten Frist zum Ende jeder Jahreshälfte möglich.", ((6, 30), (12, 31))),
    ("Abmeldungen sind nur zum Ende des Schuljahres möglich.", ((1, 31), (7, 31), (12, 31))),
    # … in a sentence that starts with a fee or a change but speaks of the contract's end too
    ("Beitragsfälligkeit und Vertragsablauf: jeweils 1. Januar", ((1, 1), (12, 31))),
    ("Änderungen und Abbestellungen bearbeiten wir zum Quartalsende.", QUARTERS),
    ("Beiträge und Mitgliedschaft laufen immer bis zum Jahresende.", ((12, 31),)),
    ("Ein Mitglied bleibt bis zum Ende des laufenden Jahres beitragspflichtig.", ((12, 31),)),
    ("Zahlbar jährlich zum 1. Juli, dann beginnt auch das neue Versicherungsjahr.", ((7, 1), (12, 31))),
    # … a day in any form, or a month
    ("Der Unterricht ist zum 31.1./31.7. kündbar.", ((1, 31), (7, 31), (12, 31))),
    ("Kündigungen müssen bis Mitte August beim Vorstand liegen.", ((8, 15), (12, 31))),
    ("Kündigungen müssen bis zum letzten Septembertag im Büro sein.", ((9, 1), (9, 30), (12, 31))),
    ("Ihre Kündigung muss vor dem 1. Dezember bei uns eingehen.", ((11, 30), (12, 1), (12, 31))),
    ("Mit Wirkung zum 30. Sept. kann jedes Mitglied den Austritt erklären.", ((9, 30), (12, 31))),
    # … by a feast or the holidays: the earliest day they fall on
    ("Kündigungen nehmen wir bis Michaeli entgegen.", ((9, 29), (12, 31))),
    ("Abmeldungen bitte vor den Sommerferien.", ((6, 19), (6, 20), (12, 31))),
    ("Das Abo geht weiter, wenn bis Pfingsten keine Kündigung kommt.", ((5, 10), (12, 31))),
    # … with its year too, where it is the last one to give notice by
    ("Kündigung spätestens bis 30.09.2026", ((9, 30), (12, 31))),
    ("Kündigung: spätestens sechs Wochen vor dem 30.06.2027", ((6, 30), (12, 31))),
    ("Die Kündigung muss uns bis zum 30. September 2026 erreichen.", ((9, 30), (12, 31))),
    ("Der Austritt ist nur zum Ende des Geschäftsjahres (31.03.) möglich.", ((3, 31), (12, 31))),
    ("Austritt: 30/09", ((9, 30), (12, 31))),
    ("Letzter Termin für eine Kündigung: 30. Sept.", ((9, 30), (12, 31))),
    ("Notice has to reach us before September 30th.", ((9, 29), (9, 30), (12, 31))),
    ("Der Austritt muss bis Ende September vorliegen.", ((9, 1), (9, 30), (12, 31))),
    ("Kündbar zum 31.02.", ((2, 29), (12, 31))),
    (
        "Der Austritt ist am Ende des Vereinsjahres 01.07.2026 bis 30.06.2027 möglich.",
        ((6, 30), (7, 1), (12, 31)),
    ),
    # … a rule and a day by which to give notice, in a sentence of its own that names no leaving
    (
        "Der Austritt ist mit drei Monaten Frist zum Jahresende möglich. Stichtag ist der 30.09.",
        ((9, 30), (12, 31)),
    ),
    (
        "Der Austritt ist mit drei Monaten Frist zum Jahresende möglich. Er muss bis Ende August vorliegen.",
        ((8, 1), (8, 31), (12, 31)),
    ),
    ("Der Austritt ist möglich. It has to be with us by 30 June.", ((6, 30), (12, 31))),
    ("Abgang zum 30.09. jeden Jahres.", ((9, 30), (12, 31))),
    ("Austritt mit drei Monaten Frist. Den Brief schicken Sie bis zum 30.09. ab.", ((9, 30), (12, 31))),
    ("Der Austritt ist mit drei Monaten Frist vor dem 30.06. zu erklären.", ((6, 29), (6, 30), (12, 31))),
    ("Der Austritt ist zum Jahresende zu erklären.", ((12, 31),)),
    ("Der Austritt ist mit sechs Monaten Frist zum Jahresende möglich.", ((12, 31),)),
    ("Kündigung zum Jahresende. Das Geschäftsjahr endet am 30.06.", ((6, 30), (12, 31))),
    (
        "Austritt mit drei Monaten Frist zum Ende des Geschäftsjahres. Beitrag im Geschäftsjahr (30.06.): 9 Euro.",
        ((6, 30), (12, 31)),
    ),
    # as a PDF gives the words: split at a line's end, umlauts in two characters
    ("Der Austritt aus dem Schwimmclub wirkt zum Ende des Kalen-\nderjahres.", ((12, 31),)),
    ("Der Austritt aus dem Schwimmclub gilt nach rechtzeitiger Erkla\u0308rung zum Jahresende.", ((12, 31),)),
    # a sentence understood in full: one end, the notice's own period, and nothing else
    ("Der Austritt ist mit drei Monaten Frist zum Jahresende möglich.", ()),
    ("Der Austritt ist mit drei Monaten Frist zum Ende des Geschäftsjahres (31.12.) möglich.", ()),
    (
        "Der Vertrag verlängert sich um ein Jahr, wenn er nicht mit drei Monaten Frist zum Jahresende gekündigt wird.",
        (),
    ),
    ("Der Mietvertrag ist mit einer Frist von drei Monaten zum Quartalsende kündbar.", ()),
    ("Kündigungen richten Sie bitte mit drei Monaten Frist zum Quartalsende an unseren Leserservice.", ()),
    (
        "Der Austritt ist gegenüber dem Vorstand zu erklären. Er ist mit drei Monaten Frist zum Ende eines Kalenderjahres "
        "zulässig.",
        (),
    ),
    (
        "Die Mitgliedschaft gilt für das Kalenderjahr und verlängert sich um ein weiteres Kalenderjahr, wenn sie nicht mit "
        "einer Frist von drei Monaten zum Jahresende gekündigt wird.",
        (),
    ),
    # no year's end and no day of the year: a contract's own term, how long it lasts, what a year of it costs, a date
    (
        "Der Vertrag verlängert sich um ein weiteres Jahr, wenn er nicht drei Monate vor Ablauf gekündigt wird.",
        (),
    ),
    ("Der Vertrag kann nach Ablauf eines Jahres mit drei Monaten Frist gekündigt werden.", ()),
    (
        "Kündbar mit drei Monaten Frist zum Ende des Vertragsjahres. Laufzeit: zwei Jahre ab dem 01.05.2021.",
        (),
    ),
    ("Die Jahresmitgliedschaft ist mit drei Monaten Frist kündbar. Ihr Vertrag endet am 31.12.2027.", ()),
    ("Der Austritt aus dem Schwimmclub wirkt zum Monatsende.", ()),
    (
        "Der Vertrag verlängert sich von Jahr zu Jahr, wenn er nicht drei Monate vor Ablauf gekündigt wird.",
        (),
    ),
    ("Der Vertrag ist für die Dauer eines Jahres geschlossen und mit drei Monaten Frist kündbar.", ()),
    ("Der Vertrag läuft bis zum 31.12.2026, danach ist er mit drei Monaten Frist kündbar.", ()),
    ("Eine ordentliche Kündigung ist bis zum 31.12.2026 ausgeschlossen.", ()),
    ("Verträge, die vor dem 01.03.2022 geschlossen wurden, sind mit drei Monaten Frist kündbar.", ()),
    ("Sie können bis zum 30.11.2026 wegen der Preiserhöhung kündigen.", ()),
    ("Austritt jederzeit. Bei Austritt im laufenden Jahr wird der Beitrag anteilig erstattet.", ()),
    # another event, and no word of leaving in its sentence
    ("Kündigungsfrist: drei Monate. Im Dezember erscheint unser Jahresrückblick.", ()),
    ("Kündigungsfrist: drei Monate. Das Training entfällt vom 23. Dezember bis 6. Januar.", ()),
    ("Kündigungsfrist: drei Monate. In den Sommerferien ruht der Betrieb, an Weihnachten auch.", ()),
    ("Kündigungsfrist: drei Monate. Der Kurs läuft vom 1. September bis 30. Juni.", ()),
    ("Kündigungsfrist: drei Monate. Das Studio ist am 24., 25. und 31. Dezember geschlossen.", ()),
    ("Kündigungsfrist: drei Monate. Der Vertrag kann einmal im Jahr für bis zu drei Monate ruhen.", ()),
    ("Kündigungsfrist: drei Monate. Sie erhalten Ihre Jahresrechnung im Januar.", ()),
    ("Kündigungsfrist: drei Monate. Der Vorstand wird alle zwei Jahre im Frühjahr gewählt.", ()),
    ("Kündigungsfrist: drei Monate. Im ersten Kalenderjahr erstatten wir höchstens 250 Euro.", ()),
    ("Kündigungsfrist: drei Monate. Wir passen zum 01.01. jeden Jahres alles an die Inflation an.", ()),
    ("Der Austritt ist möglich. Der Jahresbeitrag ist zum 01.04. fällig.", ()),
    ("Kündigungsfrist: drei Monate. Die Zinsen schreiben wir zum Jahresende gut.", ()),
    # … nor what only starts on a day
    (
        "Kündigungsfrist: drei Monate. Sie trainieren ab Januar für 29 Euro im Monat, ab dem 1. Mai für 25.",
        (),
    ),
    ("Den Beitrag, 60 Euro pro Jahr, buchen wir zum Quartalsende ab. Kündigungsfrist: drei Monate.", ()),
]


def test_words_on_leaving_that_code_does_not_understand_leave_every_day_open() -> None:
    def check(quote: str, days: tuple[tuple[int, int], ...]) -> None:
        words = own_words(CLUB["name"], [quote], notice=(3, "months"), category="membership")
        assert words["notice_left_open"] == days

    check_rows(LEFT_OPEN, check)


def test_the_earliest_day_the_words_leave_open_counts_and_the_others_are_named() -> None:
    """A member since 1 May, three months' notice: it must be there by 30 Sep for 31 Dec, not only by 31 Jan for 30
    April, whatever the club's sentence looks like, and whether or not the reading says "any day"."""
    for quote in (
        "Austritte aus dem Schwimmclub nimmt der Vorstand nur zum Jahresende an. Frist: drei Monate.",
        "Der Austritt steht jedem frei. Er ist nur zum Jahresende zulässig.",
        "Wenn Sie den Club verlassen wollen, geht das per Kündigung nur zum Jahresende.",
    ):
        for basis in (None, "any_time", "end_of_term"):
            terms = _contract(quote, **CLUB, notice_basis=basis).terms()
            plan = compute_contract(terms, RuleContext(today=date(2026, 8, 3)))
            assert (plan.cancel_by, plan.earliest_exit, plan.confidence) == (
                "2026-09-30",
                "2026-12-31",
                "low",
            )
            assert is_decision(plan)
            [note] = [said for said in plan.warnings if "more than one way" in said]
            assert "by Thu 31 Dec 2026 to leave on Fri 31 Dec 2027" in note and "please check" in note
            assert "by Sun 31 Jan 2027 to leave on Fri 30 Apr 2027" in " ".join(plan.warnings)
    quote = "Austritte nimmt der Vorstand nur zum Jahresende an."
    # no notice period is known: no day, and it says so
    unknown = _contract(quote, **{**CLUB, "notice_value": None, "notice_unit": None}).terms()
    plan = compute_contract(unknown, RuleContext(today=date(2026, 8, 3)))
    assert (plan.cancel_by, plan.confidence) == (None, "low")
    # cancelled already, or a flat: the law's days and the confirmed end stay
    for own in ({"status": "cancelled"}, {"name": "Mietvertrag Musterweg 3", "category": "rent"}):
        terms = _contract(quote, **{**CLUB, **own}).terms()
        assert terms.notice_left_open
        plan = compute_contract(terms, RuleContext(today=date(2026, 8, 3)))
        assert not any("more than one way" in said for said in plan.warnings)


def test_words_that_only_repeat_what_was_read_leave_the_plan_as_it_was() -> None:
    """The contract's own year's end by its day, a contract that ends by its date, and a right to leave any day: no
    invented last day, and the confidence stays."""
    home = {
        "name": "Hausratversicherung",
        "category": "insurance",
        "start_date": "2024-04-10",
        "initial_term_months": 12,
        "renewal_term_months": 12,
        "notice_value": 3,
        "notice_unit": "months",
    }
    for quote in (
        "Hauptfälligkeit: 10.04.",
        "Hauptfälligkeit jeweils am 10. April eines Jahres",
        "Versicherungsjahr: 10. April bis 10. April",
        "Laufzeit vom 10. April bis 9. April des Folgejahres",
    ):
        plan = compute_contract(_contract(quote, **home).terms(), RuleContext(today=date(2026, 6, 10)))
        assert (plan.cancel_by, plan.confidence) == ("2027-01-09", "high"), quote
    # … but not a last day to give notice, another day, a term of no whole years, or a date that can't be right
    for quote, own in (
        ("Die Laufzeit endet, wenn die Kündigung bis zum 10. April vorliegt.", {}),
        ("Hauptfälligkeit: 01.07.", {}),
        ("Hauptfälligkeit: 10.04.", {"initial_term_months": 18}),
        ("Hauptfälligkeit: 10.04.", {"initial_term_months": None, "renewal_term_months": None}),
        ("Hauptfälligkeit: 31.12.", {"end_date": "9999-12-31"}),
    ):
        assert _contract(quote, **{**home, **own}).terms().notice_left_open, quote
    moped = {"name": "Mopedversicherung", "category": "insurance", "start_date": "2026-03-01"}
    ends = "Der Vertrag gilt für ein Verkehrsjahr und endet am letzten Tag im Februar, ohne dass Sie kündigen müssen."
    terms = _contract(ends, **moped, end_date="2027-02-28").terms()
    plan = compute_contract(terms, RuleContext(today=date(2027, 2, 5)))
    assert (plan.cancel_by, plan.next_renewal, plan.confidence) == (None, None, "high")
    assert "ends by itself" in plan.summary
    for quote in (
        "Der Vertrag endet am 28. Februar und verlängert sich ohne Kündigung bis zum 30. November.",
        "Der Vertrag endet am 28. Februar, wenn Sie bis zum 30. November kündigen.",
    ):
        assert _contract(quote, **moped, end_date="2027-02-28").terms().notice_left_open, quote
    paper = {"name": "Onlinezugang Musterbote", "category": "other", "start_date": "2019-08-15"}
    any_day = {**paper, "notice_value": 1, "notice_unit": "months", "notice_basis": "any_time"}
    rule = "Das Abonnement kann jederzeit mit einer Frist von einem Monat gekündigt werden."
    for more, confidence in (
        ("Im Dezember erscheint unser Jahresrückblick.", "medium"),
        ("Austritt: 30.11.", "low"),
    ):
        plan = compute_contract(
            _contract(f"{rule} {more}", **any_day).terms(), RuleContext(today=date(2027, 2, 5))
        )
        assert (plan.cancel_by is None, plan.confidence) == (confidence == "medium", confidence), more
        assert plan.cancel_by or "any time" in plan.summary
    # where a day may bind it after all, the warning says that any day may do
    assert "you can leave on any day with notice, the first being Thu 11 Mar 2027" in plan.warnings[-1]


def test_notice_by_a_day_within_a_first_term_counts_for_its_end() -> None:
    """A car insurance from 1 April that says "bis zum 30. September": the first one is due this year, for 31 March."""
    quote = "Der Vertrag läuft bis zum 31. März und verlängert sich, wenn er nicht bis zum 30. September gekündigt wird."
    car = {"name": "Kfz-Versicherung", "category": "insurance", "start_date": "2026-04-01"}
    terms = _contract(quote, **car, initial_term_months=12, renewal_term_months=12).terms()
    plan = compute_contract(terms, RuleContext(today=date(2026, 6, 10)))
    assert (plan.cancel_by, plan.earliest_exit, plan.confidence) == ("2026-09-30", "2027-03-31", "low")


def test_an_insurance_whose_year_is_the_calendar_s_by_its_words_shows_the_earlier_day() -> None:
    """A car insurance from 15 March, a month's notice: its words make 31 December its end, so notice has to be there by
    30 November. 14 February, for 14 March, stood alone and sure."""
    car = {
        "name": "Kfz-Versicherung",
        "category": "insurance",
        "start_date": "2024-03-15",
        "initial_term_months": 12,
        "renewal_term_months": 12,
        "notice_value": 1,
        "notice_unit": "months",
    }
    for quote, by, confidence in (
        ("Kündbar mit einem Monat Frist zum Ende des Kalenderjahres.", "2026-11-30", "low"),
        ("Hauptfälligkeit ist der 1. Januar.", "2026-11-30", "low"),
        ("Das Versicherungsjahr beginnt am 1. Januar.", "2026-11-30", "low"),
        # its own year, and a premium's day: nothing to doubt
        ("Kündbar mit einem Monat Frist zum Ende des Versicherungsjahres.", "2027-02-14", "high"),
        ("Der Jahresbeitrag ist zum 1. Januar fällig.", "2027-02-14", "high"),
    ):
        plan = compute_contract(_contract(quote, **car).terms(), RuleContext(today=date(2026, 10, 20)))
        assert (plan.cancel_by, plan.confidence) == (by, confidence), quote
        assert any("by Sun 14 Feb 2027 to leave" in said for said in plan.warnings) is (confidence == "low")


def test_a_club_left_once_a_year_is_a_decision_with_a_last_day() -> None:
    """Missing 30 September costs a member another year, so the brief, the calendar and the ideas have to say so: they
    list a contract that runs on for a term (``next_renewal``). A quarter's end and a job are no such decision."""
    rule = "Der Austritt ist mit einer Frist von drei Monaten zum {} möglich."
    for end, own, renewal in (
        ("Ende des Vereinsjahres", {"start_date": "2020-01-01"}, "2027-01-01"),
        ("Ende des Vereinsjahres (31.12.)", {}, "2027-01-01"),
        ("Jahresende", {"initial_term_months": None, "renewal_term_months": None}, "2027-01-01"),
        ("Quartalsende", {"initial_term_months": None, "renewal_term_months": None}, None),
    ):
        terms = _contract(rule.format(end), **{**CLUB, **own}).terms()
        plan = compute_contract(terms, RuleContext(today=date(2026, 9, 21)))
        assert (plan.cancel_by, plan.next_renewal) == ("2026-09-30", renewal), end
        assert is_decision(plan) is (renewal is not None), end
    quote = "Die Kündigungsfrist beträgt drei Monate zum Jahresende."
    job = _contract(
        quote, name="Anstellungsvertrag", category="employment", notice_value=3, notice_unit="months"
    )
    assert not is_decision(compute_contract(job.terms(), RuleContext(today=date(2026, 9, 21))))


def test_a_turkish_i_in_a_contract_s_words_is_read_as_an_i() -> None:
    """A pattern that ignores case takes "ı" and "İ" for an "i"; the month's name was then looked up as written, and
    one such letter in one contract stopped the whole brief."""
    rule = "Der Austritt ist mit drei Monaten Frist zum Ende des Vereinsjahres möglich. Das Vereinsjahr endet am {}."
    for day in ("30. Junı", "30. JUNİ"):
        words = own_words(CLUB["name"], [rule.format(day)], notice=(3, "months"), category="membership")
        assert (words["notice_to"], words["notice_to_month"]) == ("business_year", 6), day
    words = own_words("Vertrag", ["Kündbar mit dreı Monaten Frist zum Quartalsende."], notice=(3, "months"))
    assert words["notice_to"] == "quarter"


def test_a_job_s_notice_to_a_business_year_counts_only_with_its_day() -> None:
    """Without it the law's days for a job stay; a guess at the calendar year could be months later."""
    quote = "Die Kündigungsfrist beträgt drei Monate zum Ende des Geschäftsjahres."
    assert own_words("Arbeitsvertrag", [quote], category="employment")["notice_to"] is None
    dated = own_words("Arbeitsvertrag", [quote, "Das Geschäftsjahr endet am 30.06."], category="employment")
    assert (dated["notice_to"], dated["notice_to_month"]) == ("business_year", 6)


def test_a_club_s_year_whose_end_isn_t_given_plans_the_calendar_year_and_the_member_s_own() -> None:
    """A choir's member since 1 March, renewed every year, three months' notice "zum Ende des Geschäftsjahres". On
    22 Sep 2026 the notice must arrive by 30 Sep for 31 Dec; the member's own year (28 Feb 2027: 30 Nov) is named.
    Before, 30 Nov alone was shown: two months late if the club's year is the calendar's."""
    club = {
        "name": "Mitgliedschaft Chor Musterstadt e. V.",
        "category": "membership",
        "start_date": "2022-03-01",
        "initial_term_months": 12,
        "renewal_term_months": 12,
        "notice_value": 3,
        "notice_unit": "months",
    }
    rule = "Der Austritt ist mit einer Frist von drei Monaten zum Ende des Geschäftsjahres möglich."

    def plan(quote: str, today: str = "2026-09-22", **fields: Any) -> ContractComputation:
        terms = _contract(quote, **{**club, **fields}).terms()
        return compute_contract(terms, RuleContext(today=date.fromisoformat(today)))

    autumn = plan(rule)
    assert (autumn.cancel_by, autumn.earliest_exit) == ("2026-09-30", "2026-12-31")
    assert autumn.confidence == "low"
    [note] = [warning for warning in autumn.warnings if "Geschäftsjahr" in warning]
    assert "Mon 30 Nov 2026" in note and "Sun 28 Feb 2027" in note
    # after September the member's own year comes first, and the calendar year's day is the one named
    winter = plan(rule, today="2026-10-05")
    assert (winter.cancel_by, winter.earliest_exit, winter.confidence) == ("2026-11-30", "2027-02-28", "low")
    assert any("Thu 30 Sep 2027" in warning for warning in winter.warnings)
    # a sentence of its own gives the year's end: that day alone
    dated = plan(f"{rule} Das Geschäftsjahr endet am 30.06.")
    assert (dated.cancel_by, dated.earliest_exit, dated.confidence) == ("2027-03-31", "2027-06-30", "medium")
    assert not any("Geschäftsjahr" in warning for warning in dated.warnings)
    # the day to give notice by is no year's end: both are planned, never 30 Jun 2027 for 30 Sep 2027 alone
    told = plan(f"{rule} Die Erklärung zum Geschäftsjahresende ist zum 30.09. abzugeben.", today="2026-08-10")
    assert (told.cancel_by, told.earliest_exit, told.confidence) == ("2026-09-30", "2026-12-31", "low")
    # a membership from 1 January that renews by the month, and a parking space: the own term's end stays beside it
    for own, by, leaving, other in (
        ({"start_date": "2020-01-01", "renewal_term_months": 1}, "2026-12-31", "2027-03-31", "30 Sep 2027"),
        (
            {"name": "Stellplatz 7", "category": "rent", "start_date": "2026-05-01"},
            "2027-01-31",
            "2027-04-30",
            "30 Sep 2027",
        ),
    ):
        both = plan(rule, today="2026-12-20", **own)
        assert (both.cancel_by, both.earliest_exit, both.confidence) == (by, leaving, "low")
        assert any(other in warning for warning in both.warnings), both.warnings
    # no term of its own is known: the calendar year, and that this is a guess
    for own in ({"initial_term_months": None, "renewal_term_months": None}, {"start_date": "2022-01-01"}):
        guess = plan(rule, **own)
        assert (guess.cancel_by, guess.earliest_exit) == ("2026-09-30", "2026-12-31")
        assert guess.confidence == "low"
        assert sum("Geschäftsjahr" in warning for warning in guess.warnings) == 1


ONE_CANCELLATION: list[tuple[str, str | None, bool]] = [
    # (the sentence, the notice's end, whether the contract's own term's end counts beside it)
    # a day of one person's cancellation, received, refused or advised: no rule for the notice's end
    ("Ihre Kündigung zum 31.12. haben wir erhalten.", None, False),
    ("Ihre Kündigung zum 30.06. ist zu spät eingegangen.", None, False),
    ("Eine Kündigung zum 31.12. ist leider nicht möglich.", None, False),
    ("Aufgrund der Preiserhöhung können Sie den Vertrag zum 31.12. kündigen.", None, False),
    ("Sie können Ihre Mitgliedschaft leider nicht zum 31.12. kündigen.", None, False),
    ("Wir bestätigen, dass Sie den Vertrag zum 31.12. kündigen.", None, False),
    # an end in words, or a day that leaving is possible at, may be the rule: the term's own end counts too
    ("Ihre Kündigung zum Ende des Kalenderjahres haben wir erhalten.", "calendar_year", True),
    ("Ihre Kündigung ist zum Quartalsende wirksam.", "quarter", True),
    ("Eine Kündigung zum Jahresende ist leider nicht möglich.", "year_end", True),
    ("Der Austritt ist zum 31.12. möglich.", "calendar_year", True),
    # … so may what a member can do, worded with "kündigen"
    ("Mitglieder können nur zum 31.12. kündigen.", "calendar_year", True),
    ("Sie können Ihre Mitgliedschaft zum 30.06. kündigen.", "mid_year", True),
    ("Den Vertrag können Sie jeweils zum 31.12. kündigen.", "calendar_year", True),
    # a rule: a day of every year, two days, an end in words that leaving is possible at
    ("Der Austritt ist nur zum 31.12. eines jeden Jahres möglich.", "calendar_year", False),
    ("Der Austritt ist nur zum 30.06. und 31.12. möglich.", "half_year", False),
    ("Ihre Kündigung ist nur zum Jahresende möglich.", "year_end", False),
]


def test_the_end_of_one_cancellation_is_not_the_notice_s() -> None:
    def check(quote: str, end: str | None, beside: bool) -> None:
        words = own_words(
            "Vertrag", ["Die Kündigungsfrist beträgt drei Monate.", quote], notice=(3, "months")
        )
        assert (words["notice_to"], words["notice_to_term"]) == (end, beside)

    check_rows(ONE_CANCELLATION, check)


def test_one_cancellation_s_end_never_moves_the_last_day_later() -> None:
    """A contract that renews every 1 April, on 22 Dec 2026: 31 Dec 2026 for 31 Mar 2027 stands, whatever end the letter
    about one cancellation names — 30 Sep 2027 for 31 Dec would be nine months late."""
    for quote, *_ in ONE_CANCELLATION[:13]:
        contract = _contract(
            quote,
            name="Wartungsvertrag",
            category="other",
            is_consumer=False,
            start_date="2024-04-01",
            initial_term_months=12,
            renewal_term_months=12,
            notice_value=3,
            notice_unit="months",
        )
        plan = compute_contract(contract.terms(), RuleContext(today=date(2026, 12, 22)))
        assert (plan.cancel_by, plan.earliest_exit) == ("2026-12-31", "2027-03-31"), quote


def test_a_club_s_calendar_year_end_worded_as_its_rule_gives_a_day() -> None:
    """Three months' notice on 14 Sep 2026, in a membership that renews every 1 October: its rules let a member leave on
    31 Dec, so the notice must arrive by 30 Sep 2026 — not by 30 Jun 2027 for the end of its year."""
    period = " Die Kündigungsfrist beträgt drei Monate."
    for rule in (
        "Der Austritt ist nur zum Ende des Geschäftsjahres möglich. Unser Geschäftsjahr ist das Kalenderjahr.",
        "Mitglieder können nur zum 31.12. kündigen.",
        "Sie können Ihre Mitgliedschaft zum 31.12. kündigen.",
    ):
        contract = _contract(
            rule + period,
            name="Mitgliedschaft Turnverein Musterstadt",
            category="membership",
            start_date="2020-10-01",
            initial_term_months=12,
            renewal_term_months=12,
            notice_value=3,
            notice_unit="months",
        )
        plan = compute_contract(contract.terms(), RuleContext(today=date(2026, 9, 14)))
        assert (plan.cancel_by, plan.earliest_exit) == ("2026-09-30", "2026-12-31"), rule


def test_where_the_reading_says_any_day_an_end_the_words_allow_leaving_at_counts() -> None:
    """ "Any day" by the reading, and a sentence that only names one cancellation's day: no end, as the reading says.
    "Drei Monate zum Quartalsende" is the notice's own, beside "jederzeit" too, and so is the end at which the words
    allow leaving: the rules plan both."""
    for quote, end in (
        ("Ihre Kündigung zum 31.12. haben wir erhalten.", None),
        ("Die Kündigung zum Quartalsende ist bei uns eingegangen.", None),
        ("Ihre Kündigung wird zum Jahresende wirksam.", None),
        ("Eine Kündigung zum Quartalsende ist leider nicht möglich.", None),
        ("Aufgrund der Beitragserhöhung können Sie zum 31.12. kündigen.", None),
        # what a reason of its own allows is not the rule
        ("Im Falle eines Wegzugs ist der Austritt zum Quartalsende möglich.", None),
        ("Der Austritt ist bei längerer Krankheit zum Jahresende möglich.", None),
        ("Nach einer Beitragserhöhung kann die Mitgliedschaft zum 31.12. gekündigt werden.", None),
        ("Bei Einhaltung der Frist ist der Austritt zum Quartalsende möglich.", "quarter"),
        ("Nach der Mindestlaufzeit ist der Austritt zum Quartalsende möglich.", "quarter"),
        ("Der Austritt ist zum Quartalsende möglich.", "quarter"),
        ("Der Austritt ist zum 31.12. möglich.", "calendar_year"),
        ("Austritt nur zum 30.06.", "mid_year"),
        ("Mitglieder können nur zum 31.12. kündigen.", "calendar_year"),
        ("Der Vertrag ist zum 31.12. eines jeden Jahres kündbar.", "calendar_year"),
        ("Der Austritt ist zum Ende des Geschäftsjahres möglich.", "business_year"),
        ("Kündbar jederzeit mit einer Frist von drei Monaten zum Quartalsende.", "quarter"),
        # … so is an end right after "jederzeit", which says how often one may leave, not on which day
        ("Der Carport kann jederzeit zum Quartalsende gekündigt werden.", "quarter"),
        ("Sie können jederzeit zum Jahresende kündigen.", "year_end"),
        ("Der Vertrag ist jederzeit kündbar. Den Beitrag buchen wir zum Quartalsende ab.", None),
        (
            "Der Vertrag ist jederzeit kündbar. Die Kündigungsfrist beträgt drei Monate zum Quartalsende.",
            "quarter",
        ),
    ):
        words = own_words("Vertrag", [quote], notice=(3, "months"), basis="any_time")
        assert words["notice_to"] == end, quote


def test_any_day_by_the_reading_but_a_club_s_rule_names_the_day_shows_the_last_day() -> None:
    """Three months' notice on 14 Sep 2026: the rule's day is 31 Dec, so the notice must arrive by 30 Sep. Before, no
    last day was shown at all, as if notice sent in October ended the membership in January."""
    for rule in ("Der Austritt ist zum 31.12. möglich.", "Mitglieder können nur zum 31.12. kündigen."):
        contract = _contract(
            f"{rule} Die Kündigungsfrist beträgt drei Monate.",
            name="Mitgliedschaft Turnverein Musterstadt",
            category="membership",
            start_date="2020-10-01",
            notice_value=3,
            notice_unit="months",
            notice_basis="any_time",
        )
        plan = compute_contract(contract.terms(), RuleContext(today=date(2026, 9, 14)))
        assert (plan.cancel_by, plan.earliest_exit) == ("2026-09-30", "2026-12-31"), rule
        assert any("or to any day" in warning for warning in plan.warnings), rule


def test_a_sentence_that_names_the_term_s_own_end_too() -> None:
    first = "Die Kündigungsfrist beträgt drei Monate zum Ende der Mindestlaufzeit und danach drei Monate zum "
    for quote, end, named in (
        (f"{first}31.12. eines jeden Jahres.", "calendar_year", True),
        (f"{first}Quartalsende.", "quarter", True),
        (
            "Drei Monate Frist zum Ende der festen Vertragslaufzeit, danach drei Monate zum 31.12.",
            "calendar_year",
            True,
        ),
        (
            "Die Kündigungsfrist beträgt drei Monate zum 31.12. Das Gerät ist zum Vertragsende zurückzugeben.",
            "calendar_year",
            False,
        ),
        (
            "Kündbar mit drei Monaten Frist zum Ende der festen Laufzeit, danach mit drei Monaten zum 31.12.",
            "calendar_year",
            True,
        ),
        (
            "Kündbar drei Monate vor Ablauf, danach mit drei Monaten Frist zum Quartalsende.",
            "quarter",
            True,
        ),
        (
            "Kündbar mit drei Monaten Frist zum Quartalsende, vor Ablauf eines Jahres nicht.",
            "quarter",
            False,
        ),
        ("Kündbar mit drei Monaten Frist zum Vertragsende, danach zum Quartalsende.", None, False),
        (
            "Three months' notice to the end of the first term, then three months to the end of a quarter.",
            "quarter",
            True,
        ),
        ("Kündbar mit drei Monaten Frist zum Quartalsende.", "quarter", False),
        ("Kündbar mit drei Monaten Frist zum Ende der Laufzeit.", None, False),
    ):
        words = own_words("Vertrag", [quote], notice=(3, "months"))
        assert (words["notice_to"], words["notice_to_term"]) == (end, named), quote


def test_a_job_s_single_day_may_be_a_dismissal_s_own() -> None:
    """ "kündigen wir … zum 30.06." names the day one job ends; two or four days, or a year's end in words, are terms."""
    quote = "Hiermit kündigen wir das Arbeitsverhältnis mit einer Frist von sechs Wochen zum 30.06."
    assert own_words("Arbeitsvertrag", [quote], category="employment")["notice_to"] is None
    both = "Beide Seiten können mit sechs Wochen Frist zum 30.06. und 31.12. kündigen."
    assert own_words("Arbeitsvertrag", [both], category="employment")["notice_to"] == "half_year"


def test_a_notice_period_in_words_is_compared_with_the_one_read() -> None:
    for quote, notice in (
        ("Kündbar mit einer Frist von einem Vierteljahr zum Jahresende.", (3, "months")),
        ("Kündbar mit einer Frist von einem halben Jahr zum Jahresende.", (6, "months")),
        ("Kündbar mit halbjährlicher Kündigungsfrist zum Jahresende.", (6, "months")),
    ):
        assert own_words("Vertrag", [quote], notice=notice)["notice_to"] == "year_end", quote
        assert own_words("Vertrag", [quote], notice=(4, "weeks"))["notice_to"] is None, quote


def test_the_end_of_another_period_than_the_contract_s_is_not_its_notice_s() -> None:
    """A longer period "nach fünf Jahren" runs to a quarter's end; the one that applies runs to the 15th or a month's."""
    longer = "Nach fünf Jahren beträgt die Kündigungsfrist zwei Monate zum Ende eines Kalendervierteljahres."
    for quotes in (
        ["Die Kündigungsfrist beträgt vier Wochen.", longer],
        ["Die Kündigungsfrist beträgt vier Wochen zum 15. oder zum Ende eines Kalendermonats.", longer],
        [longer],
    ):
        assert own_words("Arbeitsvertrag", quotes, notice=(4, "weeks"))["notice_to"] is None
    assert own_words("Arbeitsvertrag", [longer], notice=(2, "months"))["notice_to"] == "quarter"


LETS = [
    ("Mietvertrag Garage Nr. 12", ["Die Garage wird ab 1. Mai 2027 vermietet."], "own"),
    ("Tiefgaragenstellplatz 4", [], "own"),
    ("Underground parking space", [], "own"),
    ("Stellplatz im 2. UG, Parkhaus Mitte", [], "own"),
    # written with a hyphen, or a place for a garage: no street's name
    ("Mietvertrag Kfz-Stellplatz 9", [], "own"),
    ("Außen-Stellplatz Nr. 21", [], "own"),
    ("Mietvertrag Garagenplatz 5", [], "own"),
    # at a house by its number or its street: where it is, not what is let — but not sure
    ("Stellplatz 8, Haus 2", [], "unsure"),
    ("Haus 2, Stellplatz 8", [], "unsure"),
    ("Stellplatz 8 (WE 14)", [], "unsure"),
    ("Garage zu Whg. 6", [], "unsure"),
    ("Tiefgaragenplatz des Hauses Birkenweg 11", [], "unsure"),
    # with a home: a flat's or a house's lease
    ("Mietvertrag Wohnung mit Stellplatz", [], "home"),
    ("Mietvertrag Haus mit Garage, Lindenweg 4", [], "home"),
    ("Einfamilienhaus mit Garage", [], "home"),
    ("Rental agreement: house with garage", [], "home"),
    ("Mietvertrag Whg. 6 mit Garage", [], "home"),
    ("Wohneinheit 4 und Stellplatz", [], "home"),
    ("Mietvertrag WE 12, Stellplatz 3", [], "home"),
    # a street's name is no parking space
    ("Mietvertrag Garagenstraße 12, 2. OG links", [], "home"),
    ("Mietvertrag Am Parkplatz 3", [], "home"),
    # named with an address, with something else or beside a home: not sure (the rules plan both)
    ("Garage hinter dem Haus Lindenweg 4", [], "unsure"),
    ("Garage, Lindenweg 4", [], "unsure"),
    ("Lindenstr. 4 incl. garage", [], "unsure"),
    ("Garage und Stellplatz", ["Sie gehören zur Mietwohnung im 2. Stock."], "unsure"),
    ("Stellplatz 7", ["Der Stellplatz ist Bestandteil des Mietvertrags vom 1. Mai 2024."], "unsure"),
    # named only in a sentence: it may be the flat's
    ("Mietvertrag Musterweg 3", ["Für den Stellplatz zahlen Sie 40 Euro."], "home"),
    ("Mietvertrag Musterweg 3", [], "home"),
]


def test_a_parking_space_let_on_its_own() -> None:
    def check(name: str, quotes: list[str], let: str) -> None:
        words = own_words(name, quotes)
        assert (words["own_let"], words["own_let_unsure"]) == (let == "own", let == "unsure")

    check_rows(LETS, check)


ASSOCIATIONS = [
    # (name, sentences, the other side, the contract's category, an association's membership)
    ("Mitgliedschaft Turnverein Musterstadt", [], None, None, True),
    ("Mitgliedschaft", ["Der Austritt richtet sich nach § 6 der Satzung."], None, None, True),
    ("Mitgliedschaft Schwimmen", [], "SC Musterstadt 1920 e. V.", None, True),
    (
        "Mitgliedschaft Rudern",
        ["Der Austritt ist zum Ende des Vereinsjahres möglich."],
        "RC Muster",
        None,
        True,
    ),
    ("Mitgliedschaft Schwimmen", [], "SC Musterstadt 1920 e.V.", None, True),
    ("Rudern", [], "Ruderclub Musterstadt e. V.", "membership", True),
    ("Rudern", [], "Ruderclub Musterstadt e. V.", "gym", True),
    (
        "Mitgliedschaft Fitness",
        ["Wie vereinbart beginnt der Vertrag am 1. Mai."],
        "FitMuster GmbH",
        "gym",
        False,
    ),
    ("Servicevereinbarung", [], "Ev. Klinik Musterstadt", None, False),
    # a service an association sells is no membership: the consumer rules count
    ("Hausnotruf Basis", [], "Hilfsdienst Musterstadt e. V.", "other", False),
    ("Hausnotruf Basis", ["Kündbar mit drei Monaten Frist."], "Hilfsdienst Musterstadt e. V.", None, False),
]


def test_an_association_s_membership() -> None:
    def check(name: str, quotes: list[str], party: str | None, category: str | None, found: bool) -> None:
        assert own_words(name, quotes, party, category=category)["association"] is found

    check_rows(ASSOCIATIONS, check)


def _contract(quote: str, grounding: str = "verified", **fields: Any) -> Contract:
    return Contract.model_validate(
        {
            "id": "con_x",
            "name": "Garage 7",
            "category": "rent",
            "evidence": [Evidence(doc_id="doc_x", quote=quote, grounding=grounding)],  # type: ignore[arg-type]
            "created_at": "2026-09-01T00:00:00Z",
            "updated_at": "2026-09-01T00:00:00Z",
            **fields,
        }
    )


def test_any_time_to_a_quarter_s_end_has_a_last_day() -> None:
    """ "Jederzeit zum Quartalsende", three months' notice, read as "any day": on 14 Sep 2026 the notice must arrive by
    30 Sep for 31 Dec. Before, the card said that notice by Fri 18 Sep ends the contract on Fri 18 Dec."""
    quote = "Der Stellplatz ist jederzeit zum Quartalsende kündbar. Die Kündigungsfrist beträgt drei Monate."
    contract = _contract(quote, notice_value=3, notice_unit="months", notice_basis="any_time")
    plan = compute_contract(contract.terms(), RuleContext(today=date(2026, 9, 14)))
    assert (plan.cancel_by, plan.earliest_exit) == ("2026-09-30", "2026-12-31")


def test_a_collective_agreement_is_read_from_the_contract_s_own_words() -> None:
    for quote, named in (
        ("Es gilt der Manteltarifvertrag für das Hotelgewerbe.", True),
        ("Die Kündigungsfrist beträgt zwei Wochen (§ 9 MTV).", True),
        ("Es gelten die tariflichen Kündigungsfristen.", True),
        ("The collective agreement for retail applies.", True),
        ("Die Kündigungsfrist beträgt zwei Wochen zum Monatsende.", False),
        ("Ihr Tarif: Teilzeit 20 Stunden.", False),
    ):
        assert own_words("Arbeitsvertrag", [quote])["collective_agreement"] is named, quote


def test_a_stored_contract_gives_its_words_to_the_rules() -> None:
    """A contract filed before gains them too: they are read from its name and quotes each time its dates are worked
    out. The notice terms the person entered on the card win over the letter's sentence."""
    quote = "Kündbar mit einer Frist von drei Monaten zum Quartalsende."
    terms = _contract(quote, cost_interval="once").terms("landlord", "Garagen Muster e. K.")
    assert terms.own_let and terms.notice_to == "quarter" and terms.paid_once and not terms.association
    entered = _contract(quote, grounding="user", cost_interval="monthly").terms()
    assert entered.own_let and entered.notice_to is None and not entered.paid_once
    # filed as "any day", an end that only a cancellation names says nothing
    leaving = "Die Kündigung zum Quartalsende haben wir erhalten."
    assert _contract(leaving, notice_basis="end_of_term").terms().notice_to == "quarter"
    assert _contract(leaving, notice_basis="any_time").terms().notice_to is None
    # the period it was filed with tells its own notice from the longer one after years
    longer = "Nach fünf Jahren beträgt die Kündigungsfrist zwei Monate zum Ende eines Kalendervierteljahres."
    job = {"name": "Arbeitsvertrag", "category": "employment"}
    assert _contract(longer, notice_value=4, notice_unit="weeks", **job).terms().notice_to is None
    assert _contract(longer, notice_value=2, notice_unit="months", **job).terms().notice_to == "quarter"


def test_the_benchmark_builds_a_reading_s_terms_as_the_app_does() -> None:
    from evals.conditions import contract_terms

    from ordnung.models import DocumentExtraction, ExtractedContract, ExtractedParty

    quote = "Der Austritt ist mit drei Monaten Frist zum Jahresende möglich."
    fields: dict[str, Any] = {"category": "membership", "cost_interval": "yearly", "notice_value": 3}
    reading = DocumentExtraction(
        kind="contract",
        title="Mitgliedschaft",
        summary="s",
        explanation="e",
        sender=ExtractedParty(name="Ruderclub Musterstadt e. V.", kind="other"),
        contract=ExtractedContract(name="Mitgliedschaft Rudern", quotes=[quote], **fields),
    )
    stored = _contract(quote, name="Mitgliedschaft Rudern", **{**fields, "category": "membership"})
    built = contract_terms(reading)
    assert built == stored.terms("other", "Ruderclub Musterstadt e. V.")
    assert built is not None and built.association and built.notice_to == "year_end"
    leaving = (
        "Der Austritt zum Jahresende ist bei uns vermerkt."  # … "any day" by the reading: no end, in both
    )
    assert reading.contract is not None
    any_day = reading.contract.model_copy(update={"quotes": [leaving], "notice_basis": "any_time"})
    built = contract_terms(reading.model_copy(update={"contract": any_day}))
    assert built is not None and built.notice_to is None
