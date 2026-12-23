"""What a letter says about the days its own period counts, found in its text (``ingest.day_definitions``), and the
dates that come of it (``ingest.plan``). A day left out makes a deadline later, so what must change nothing takes as
much room here as what counts."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from fixtures_llm import Letter
from helpers_timing import assert_linear
from ordnung import clock
from ordnung.api.routes.dates import recompute_document_items
from ordnung.ingest.day_definitions import day_definitions
from ordnung.ingest.verify import PageInput
from ordnung.models import DateSpec, Item, Page
from ordnung.rules import RuleContext, compute_due
from ordnung.rules.own_days import DayDefinition, DaySpan, MovingDay
from test_api_support import Api, ApiRouter, api_for

ASKS = "Bitte schicken Sie uns die Unterlagen innerhalb von 8 Arbeitstagen nach dem Datum dieses Briefes. "


def page(text: str) -> PageInput:
    return (1, text, [], "text")


def found(text: str) -> tuple[DayDefinition, ...]:
    return day_definitions([page(text)])


def shown(days: DaySpan | MovingDay) -> str:
    """ "24.12." for a day of every year, "24.12.2026" with a year, "24.12.-01.01." for a stretch."""
    if isinstance(days, MovingDay):
        return f"Good Friday {days.offset}"
    form = "%d.%m." if days.yearly else "%d.%m.%Y"
    ends = dict.fromkeys((days.first.strftime(form), days.last.strftime(form)))
    return "-".join(ends)


def read(text: str) -> str:
    """What the definitions beside a period say in one line: its days, "Sat" or "no Sat", "unread" — "" for none,
    "(far)" for one that is only a reason to check."""
    said: list[str] = []
    far = False
    for one in found(text):
        if any(period.beside for period in one.periods if period.amount > 1):  # not "kein Arbeitstag"
            said += map(shown, one.left_out)
            said += [] if one.saturdays is None else ["Sat" if one.saturdays else "no Sat"]
            said += ["unread"] if one.unread else []
        else:
            far = True
    return " ".join(dict.fromkeys(said)) or ("(far)" if far else "")


# --------------------------------------------------------------------------------------------------
# Definitions
# --------------------------------------------------------------------------------------------------

NOT_COUNTED = [
    ("Der 24. und der 31. Dezember zählen nicht mit.", "24.12. 31.12."),
    ("Dabei werden Heiligabend und Silvester nicht mitgezählt.", "24.12. 31.12."),
    ("Heiligabend (24.12.) und Silvester (31.12.) zählen hierbei nicht.", "24.12. 31.12."),
    (
        "Bei der Berechnung der Frist bleiben der 23., 24. und 31. Dezember unberücksichtigt.",
        "23.12. 24.12. 31.12.",
    ),
    ("Der 24./31.12. gilt nicht als Arbeitstag.", "24.12. 31.12."),
    ("Weder der 24. noch der 31. Dezember zählt mit.", "24.12. 31.12."),
    ("Keine Arbeitstage sind für uns der Rosenmontag und der 24. Dezember.", "Good Friday -46 24.12."),
    ("Den 28.12.2026 rechnen wir nicht mit.", "28.12.2026"),
    ("Donnerstag, der 24.12.2026, und Donnerstag, der 31.12.2026, zählen nicht.", "24.12.2026 31.12.2026"),
    ("Neben den Feiertagen zählen auch der 24. und der 31. Dezember nicht mit.", "24.12. 31.12."),
    ("Die Tage vom 24.12. bis einschließlich 02.01. werden nicht mitgerechnet.", "24.12.-02.01."),
    ("Die Zeit vom 24. Dezember 2026 bis zum 3. Januar 2027 bleibt außer Betracht.", "24.12.2026-03.01.2027"),
    ("Der Zeitraum 21.12.–31.12.2026 wird auf die Frist nicht angerechnet.", "21.12.2026-31.12.2026"),
    ("Unsere Betriebsferien (03.08. bis 14.08.) zählen wir nicht mit.", "03.08.-14.08."),
    (
        "Die Schließtage unserer Einrichtung vom 23.12. bis 06.01. gelten nicht als Arbeitstage.",
        "23.12.-06.01.",
    ),
    ("Die Kita-Schließtage vom 23.12. bis 06.01. gelten nicht als Arbeitstage.", "23.12.-06.01."),
    ("Unser Lager ist vom 24.12. bis 01.01. geschlossen. Diese Tage zählen nicht mit.", "24.12.-01.01."),
    ("Unser Lager ist vom 24.12. bis 01.01. geschlossen, diese Zeit wird nicht mitgezählt.", "24.12.-01.01."),
    ("Unser Lager ist vom 24.12. bis 01.01. geschlossen und diese Tage zählen nicht mit.", "24.12.-01.01."),
    ("Tage, an denen unser Lager geschlossen ist (24.12. bis 01.01.), zählen nicht mit.", "24.12.-01.01."),
    ("Samstage, Sonntage und Feiertage sowie der 31. Dezember bleiben außen vor.", "31.12. no Sat"),
    ("Samstage und Feiertage zählen nicht als Arbeitstage, ebenso wenig der 24. Dezember.", "24.12. no Sat"),
    # a year written once, days without a month of their own, a weekend
    ("Die Tage vom 24.12. bis 01.01.2027 zählen nicht mit.", "24.12.2026-01.01.2027"),
    ("Die Tage vom 24.12.2026 bis 01.01. zählen nicht mit.", "24.12.2026-01.01.2027"),
    ("Die Tage vom 27. bis 30.12.2026 zählen nicht mit.", "27.12.2026-30.12.2026"),
    ("Wochenenden und der 24.12. Heiligabend zählen nicht mit.", "24.12. no Sat"),
    ("Achtung! Der 24.12. zählt nicht mit.", "24.12."),
    ("Auf die Frist von 8 Arbeitstagen werden der 24. und 31.12. nicht angerechnet.", "24.12. 31.12."),
    ("Hinweis - der 24.12. zählt nicht mit.", "24.12."),
    ("The days of 24 and 31 December are not counted.", "24.12. 31.12."),
    ("December 24 and 31 are not counted.", "24.12. 31.12."),
    ("Christmas Eve and New Year's Eve do not count as working days.", "24.12. 31.12."),
    ("The days of our Christmas closure from 24 December to 1 January are disregarded.", "24.12.-01.01."),
    (
        "We are closed from 24 December 2026 to 3 January 2027; these days are not counted.",
        "24.12.2026-03.01.2027",
    ),
]


def test_days_the_letter_does_not_count() -> None:
    wrong = {text: read(ASKS + text) for text, days in NOT_COUNTED if read(ASKS + text) != days}
    assert wrong == {}


TAKEN_OUT = [
    ("Zahlen Sie binnen 10 Arbeitstagen (ohne den 24. und 31. Dezember).", "24.12. 31.12."),
    ("Zahlen Sie binnen 10 Arbeitstagen nach Erhalt dieser Rechnung, ausgenommen Heiligabend.", "24.12."),
    ("Zahlen Sie binnen 10 Arbeitstagen; ausgenommen sind der 24. und der 31. Dezember.", "24.12. 31.12."),
    (
        "Zahlen Sie binnen 10 Arbeitstagen. Als Arbeitstage gelten Montag bis Freitag. Ausgenommen sind Feiertage und "
        "der 24. Dezember.",
        "no Sat 24.12.",
    ),
    (
        "Zahlen Sie binnen 10 Arbeitstagen. Am 24.12. und Samstag bis Sonntag wird nicht gezählt.",
        "24.12. no Sat",
    ),
    (
        "Zahlen Sie binnen 10 Arbeitstagen (Montag bis Freitag, der 24.12. nicht mitgerechnet).",
        "no Sat 24.12.",
    ),
    ("Zahlen Sie binnen 10 Arbeitstagen mit Ausnahme des 24. und des 31. Dezember.", "24.12. 31.12."),
    ("Zahlen Sie binnen 10 Arbeitstagen (Mo-Fr, außer 24.12. und 31.12.).", "no Sat 24.12. 31.12."),
    ("Zahlen Sie binnen 10 Arbeitstagen, wobei der 24.12. nicht mitgezählt wird.", "24.12."),
    ("Zahlen Sie binnen 10 Arbeitstagen, den 24. und 31. Dezember nicht mitgerechnet.", "24.12. 31.12."),
    (
        "Zahlen Sie binnen 10 Arbeitstagen. Arbeitstage sind Montag bis Freitag mit Ausnahme der gesetzlichen "
        "Feiertage sowie des 24. und 31. Dezember.",
        "no Sat 24.12. 31.12.",
    ),
    (
        "Zahlen Sie binnen 10 Bankarbeitstagen. Bankarbeitstage sind alle Tage außer Samstagen, Sonntagen, Feiertagen "
        "und dem 24. Dezember.",
        "24.12. no Sat",
    ),
    ("Please pay within ten working days (not counting 24 and 31 December).", "24.12. 31.12."),
    ("Please pay within 10 business days, excluding public holidays and 24 December.", "24.12."),
    # the definition may come first when it names the kind of day the period counts
    ("Der 24. Dezember gilt nicht als Bankarbeitstag. Zahlen Sie binnen 10 Bankarbeitstagen.", "24.12."),
    (
        "Sagen Sie spätestens 5 Arbeitstage vor dem Termin ab; der 24. und der 31.12. zählen nicht mit.",
        "24.12. 31.12.",
    ),
]


def test_days_taken_out_of_a_period_or_of_a_definition() -> None:
    assert {text: read(text) for text, days in TAKEN_OUT if read(text) != days} == {}


SATURDAYS = [
    ("Antworten Sie binnen 6 Werktagen (Montag bis Freitag).", "no Sat"),
    ("Antworten Sie binnen 6 Werktagen. Als Werktage gelten Montag bis Freitag.", "no Sat"),
    ("Antworten Sie binnen 6 Werktagen. Samstage zählen dabei nicht mit.", "no Sat"),
    ("Antworten Sie binnen 6 Werktagen; der Samstag gilt nicht als Werktag.", "no Sat"),
    ("Reply within 6 working days. Saturdays count as working days.", "Sat"),
    ("Antworten Sie binnen 6 Arbeitstagen; Samstage zählen mit, Sonn- und Feiertage nicht.", "Sat"),
    ("Antworten Sie binnen 6 Werktagen (Mo-Sa, ohne Feiertage).", "Sat"),
    ("Antworten Sie binnen 6 Werktagen. Werktage: Montag bis Samstag.", "Sat"),
]


def test_whether_saturdays_count() -> None:
    assert {text: read(text) for text, days in SATURDAYS if read(text) != days} == {}


# --------------------------------------------------------------------------------------------------
# What changes nothing
# --------------------------------------------------------------------------------------------------

#: Sentences beside a period in working days that say nothing about which days it counts.
NO_DEFINITION = [
    # a closure, opening hours
    "Unser Büro ist vom 24.12. bis 01.01. geschlossen.",
    "In der Zeit vom 24.12.2026 bis 03.01.2027 sind wir nicht erreichbar.",
    "Zwischen Heiligabend und Neujahr bleibt unser Ladengeschäft geschlossen.",
    "Our office is closed from 24 December to 1 January.",
    "An Arbeitstagen erreichen Sie uns von 9 bis 16 Uhr, ausgenommen am 24. und 31. Dezember.",
    "Unsere Hotline ist an allen Arbeitstagen außer am 24. Dezember besetzt.",
    "Sie erreichen uns an Arbeitstagen (Montag bis Samstag).",
    "Wir liefern an allen Arbeitstagen außer samstags.",
    "We are open on all working days except 24 December.",
    "Arbeitstage sind Montag bis Freitag; erreichbar sind wir täglich außer am 24. Dezember.",
    "Arbeitstage sind Montag bis Freitag. Unser Telefon ist täglich besetzt, ausgenommen am 24. Dezember.",
    "Unser Notdienst kommt täglich, außer an Arbeitstagen vom 24.12. bis 31.12.",
    "Alle Überweisungen außer am 24.12. werden mitgezählt.",
    # not a holiday, a day of leave, a day of delivery — but no word of the period
    "Der 24. und der 31. Dezember zählen nicht zu den gesetzlichen Feiertagen.",
    "Der 24. Dezember gilt nicht als Feiertag.",
    "Christmas Eve is not a public holiday.",
    "Samstage zählen nicht als Liefertage.",
    # something else that isn't counted
    "Zahlungen, die nach dem 24.12.2026 eingegangen sind, sind nicht berücksichtigt.",
    "Payments received after 24 December are not counted.",
    "Urlaubstage vom 24.12. bis 31.12. werden nicht mitgezählt.",
    "Der Abschlag vom 24.12. ist nicht eingerechnet.",
    "Fehlstunden am 24. und 31. Dezember zählen nicht mit.",
    "Lieferungen am 24.12. sind ausgenommen.",
    "Rechnen Sie nicht mit einer Antwort vor dem 02.01.",
    "Vom 24.12. bis 01.01. ist nicht mit uns zu rechnen.",
    "Bis zum 24.12. eingegangene Anträge werden nicht mitgezählt.",
    "Überweisungen am 24. und 31. Dezember gelten nicht als Zahlungseingang.",
    "Der 24. und der 31. Dezember werden auf Ihren Urlaub nicht angerechnet.",
    "Vielen Dank. Ausgenommen ist der 24. Dezember.",
    "Ohne uns.",
    # another rule that doesn't hold on those days
    "Dies gilt nicht am 24. und 31. Dezember.",
    "Das gilt nicht für Arbeitstage vom 24.12. bis 31.12.",
    "Der Kurs findet an Werktagen statt, der 24. und der 31. Dezember sind ausgenommen.",
    "Es zählen nicht nur der 24., sondern auch der 31. Dezember mit.",
    # the day of the event, which never counts anyway; Sundays and holidays, which never do either
    "Der Tag des Zugangs wird nicht mitgezählt.",
    "Sonntage und gesetzliche Feiertage zählen nicht mit.",
    "Der 25. und der 26. Dezember sind gesetzliche Feiertage.",
    # said to count
    "Der 24. und der 31. Dezember zählen als Arbeitstage.",
    "Auch der 24. Dezember wird mitgezählt.",
    # the period, but not its days
    "Die Frist endet nicht am 24. Dezember.",
    "Diese Frist gilt nicht für Verträge vom 24.12.2025.",
    "Ohne Ihre Antwort bis zum 31.12. schließen wir den Vorgang.",
]


def test_what_is_no_definition() -> None:
    # "no Sat" is how a period in Arbeitstage is counted anyway
    assert {
        text: read(ASKS + text) for text in NO_DEFINITION if read(ASKS + text) not in ("", "no Sat")
    } == {}


#: Definitions code can't read in full: the period keeps its plain count, and the letter is to be checked.
UNREAD = [
    "Die Tage zwischen den Jahren zählen nicht mit.",
    "Unsere Brückentage gelten nicht als Arbeitstage.",
    "Für die Berechnung Ihres Urlaubs zählt der 24. Dezember nicht als Arbeitstag.",
    "Die Tage unserer Betriebsruhe zählen nicht mit.",
    "Unser Lager ist über den Jahreswechsel geschlossen. Diese Tage zählen nicht mit.",
    "Ab dem 24.12. zählen die Tage nicht mit.",
    "Die Tage zwischen dem 24.12. und dem 01.01. zählen nicht mit.",
    "Der 24. Dezember zählt nicht mit, sofern Sie uns vorher anrufen.",
    "Der 24. und der 31. Dezember zählen nicht mit, außer bei Eilsachen am 24.12.",
    "Der 31. November zählt nicht mit.",
    "Mittwoche zählen nicht als Arbeitstage.",
    "Die Tage von Weiberfastnacht bis Rosenmontag zählen nicht mit.",
    "Die Tage vom 01.01.2027 bis 24.12.2026 zählen nicht mit.",
    "Der 24.12. und unsere Sondertage zählen nicht als Arbeitstage.",
    "Arbeitstage sind Montag, Dienstag und Freitag.",
    "Ausgenommen sind der 24. und der 31. Dezember.",
    "01/02/2027 is not counted as a working day.",
]


def test_a_definition_not_read_in_full_is_said_to_be_so() -> None:
    assert [text for text in UNREAD if "unread" not in read(ASKS + text)] == []


def test_another_period_s_definition_is_only_a_reason_to_check() -> None:
    days = "Der 24. und der 31. Dezember zählen nicht mit. "
    # right after another period; the one asked for follows
    text = f"Die Lieferung dauert 3 Arbeitstage. {days}Zahlen Sie binnen 8 Arbeitstagen."
    [definition] = found(text)
    assert [(period.amount, period.beside) for period in definition.periods] == [(3, True), (8, False)]
    # another kind of day than the period's
    assert read(ASKS + "Der 24. Dezember gilt nicht als Bankarbeitstag.") == "(far)"
    # far away in the letter
    assert read(ASKS + "Bitte lesen Sie alles. Es ist wichtig. Danke sehr. " + days) == ""
    assert (
        read(ASKS + "Bitte lesen Sie alles. Es ist wichtig. Danke sehr. Der 24.12. ist kein Arbeitstag.")
        == "(far)"
    )


def test_another_period_of_the_same_length_is_known_to_be_another() -> None:
    first = "Die Prüfung dauert 8 Arbeitstage; der 24. Dezember zählt nicht mit. "
    apart = "Wir melden uns danach. Bitte haben Sie Geduld. Vielen Dank dafür. "
    [definition] = found(first + apart + ASKS)
    assert [(period.beside, period.only) for period in definition.periods] == [(True, False), (None, False)]
    [definition] = day_definitions([page(first), (2, ASKS, [], "text")])
    assert [(period.beside, period.only) for period in definition.periods] == [(True, False), (None, False)]


@pytest.mark.parametrize(
    "asks",
    [
        "Antworten Sie binnen zwei Wochen. ",
        "Gegen diesen Bescheid können Sie binnen eines Monats Widerspruch erheben. ",
        "Antworten Sie binnen 10 Tagen. ",
        "Antworten Sie bis zum 07.01.2027. ",
    ],
)
def test_only_periods_in_working_days_are_defined(asks: str) -> None:
    assert found(asks + "Der 24. und der 31. Dezember zählen nicht mit.") == ()


# --------------------------------------------------------------------------------------------------
# The date a letter gets: whose days they are, and whether the letter means it
# --------------------------------------------------------------------------------------------------

#: What a letter of Fri 18 Dec 2026 asks for, in Hessen. Plainly counted: 21, 22, 23, 24, 28, 29, 30 December …
FORM = "Bitte schicken Sie uns das Formular binnen 7 Arbeitstagen zurück."
#: … and 19, 21, 22, 23, 24, 28, 29 December.
KEYS = "Bitte geben Sie die Schlüssel binnen 7 Werktagen ab."
PLAIN = {FORM: "2026-12-30", KEYS: "2026-12-29"}
#: The plain date with a request to check it, and without one.
CHECK, SURE = "medium", "high"


def dated(text: str, asks: str = FORM, amount: int = 7, day: str | None = None) -> tuple[str | None, str]:
    """The date and the confidence of the period of ``amount`` days that ``asks`` states in the letter ``text`` — or
    that many days before ``day``."""
    written = date(2026, 12, 1) if day else date(2026, 12, 18)
    spec = DateSpec(
        type="relative",
        amount=amount,
        unit="werktage" if "Werktag" in asks else "business_days",
        anchor="explicit_date" if day else "document_date",
        anchor_date=day,
        nature="declaration",
        text=asks,
    )
    receipt = compute_due(
        spec,
        RuleContext(
            today=written,
            document_date=written,
            region="HE",
            quote=asks,
            day_definitions=found(text),
        ),
    )
    return receipt.due_date, receipt.confidence


#: Definitions of another period than the one asked for, and whether the letter leaves that open.
ANOTHER_S = [
    # the sender's own time to answer, to deliver, to pay
    (
        FORM,
        "Wir prüfen es dann binnen 12 Arbeitstagen; die Tage vom 24.12. bis 02.01. werden nicht mitgezählt.",
        SURE,
    ),
    (
        FORM,
        "Das Paket ist nach 7 Arbeitstagen bei Ihnen, der 24. und der 31. Dezember zählen nicht mit.",
        SURE,
    ),
    (FORM, "Die Gutschrift folgt binnen 5 Bankarbeitstagen (ohne den 24. und 31. Dezember).", SURE),
    (FORM, "Die Gutschrift folgt binnen 5 Arbeitstagen, wobei Heiligabend nicht mitzählt.", SURE),
    (KEYS, "Die Kaution überweisen wir binnen 3 bis 4 Werktagen (Mo-Fr).", SURE),
    (KEYS, "Post beantworten wir binnen 2 Werktagen (Montag bis Freitag).", SURE),
    (KEYS, "Die Kaution folgt binnen 4 Werktagen, Samstage nicht mitgerechnet.", SURE),
    # … in the sentence between them
    (FORM, "Die Prüfung dauert 12 Arbeitstage. Der 24. und der 31. Dezember zählen nicht mit.", CHECK),
    (FORM, "Ihr Urlaub umfasst 28 Arbeitstage. Der 24. Dezember gilt nicht als Arbeitstag.", CHECK),
    (KEYS, "Die Prüfung dauert 4 Werktage. Samstage gelten nicht als Werktage.", CHECK),
    # … another kind of day, defined for its own period
    (
        FORM,
        "Zahlungen führt die Bank in 2 Geschäftstagen aus. Geschäftstage sind alle Tage außer Samstagen, Sonntagen, "
        "Feiertagen und dem 24. Dezember.",
        SURE,
    ),
    (FORM, "Geschäftstage sind alle Tage außer Samstagen, Sonntagen und dem 24. Dezember.", CHECK),
    # … another period by its name, another heading, two sentences on
    (FORM, "Auf die Zahlungsfrist wird der 24. Dezember nicht angerechnet.", CHECK),
    (FORM, "\n\nVersand\n\nDer 24. und der 31. Dezember gelten nicht als Arbeitstage.", CHECK),
    (FORM, "Unser Lager arbeitet dann nicht. Der 24. Dezember gilt nicht als Arbeitstag.", CHECK),
    # two periods in one sentence
    (
        FORM,
        "Es gelten 3 Arbeitstage für Fotos und 9 Arbeitstage für Belege; der 24.12. zählt nicht mit.",
        SURE,
    ),
]


@pytest.mark.parametrize(("asks", "says", "confidence"), ANOTHER_S)
def test_the_days_of_another_period_move_nothing(asks: str, says: str, confidence: str) -> None:
    assert dated(f"{asks} {says}", asks) == (PLAIN[asks], confidence)


def test_a_definition_before_the_period_counts_where_nothing_else_can_be_meant() -> None:
    says = "Der 24. und der 31. Dezember gelten nicht als Arbeitstage. "
    assert dated(says + FORM) == ("2027-01-04", SURE)
    assert dated("Guten Tag,\n\nSonntage zählen nicht als Arbeitstage. " + says + FORM) == (
        "2027-01-04",
        SURE,
    )
    # after something else in its paragraph, without a name, or in another paragraph
    assert dated("Ihr Urlaub steht im Vertrag. " + says + FORM) == (PLAIN[FORM], CHECK)
    assert dated("Der 24. und der 31. Dezember zählen nicht mit. " + FORM) == (PLAIN[FORM], CHECK)
    assert dated(says + "\n\n" + FORM) == (PLAIN[FORM], CHECK)
    assert dated("Sie haben 30 Arbeitstage Urlaub. " + says + FORM) == (PLAIN[FORM], CHECK)


def test_two_periods_in_one_sentence_leave_open_which_is_meant() -> None:
    both = "Schicken Sie das Formular binnen 7 Arbeitstagen, die Fotos binnen 9 Arbeitstagen; "
    assert dated(both + "der 24. Dezember zählt nicht mit.", both) == (PLAIN[FORM], CHECK)
    same = "Schicken Sie das Formular binnen 7 Arbeitstagen, dann kommt das Gerät binnen 7 Arbeitstagen, "
    assert dated(same + "wobei der 24. Dezember nicht mitzählt.", same) == (PLAIN[FORM], CHECK)


#: The same words where nothing denies or limits them: the period is counted so.
MEANT = [
    "Bitte beachten Sie, dass der 24. und der 31. Dezember nicht als Arbeitstage zählen.",
    "Wir weisen darauf hin, dass der 24. und der 31. Dezember nicht mitgezählt werden.",
    "Der 24. und der 31. Dezember sind nicht mitzurechnen.",
    "Der 24. und der 31. Dezember zählen nicht mit. Das Formular ist beigefügt.",
    "Der 24. und der 31. Dezember zählen nicht mit (gesetzliche Feiertage auch nicht).",
    "Der 24.12. (Heiligabend) und der 31.12. (Silvester) zählen nicht mit.",
    "Der 24. und der 31. Dezember zählen nicht mit. Samstage sind ebenfalls ausgenommen.",
    "Der 24. und der 31. Dezember zählen nicht mit. Dieses Blatt ist auch ohne Unterschrift gültig.",
    "Es zählen nicht der 24. und der 31. Dezember.",
    "Please note that 24 and 31 December are not working days.",
    "Auf die Frist werden der 24. und der 31. Dezember nicht angerechnet.",
    "Wegen unserer Betriebsferien am 24. und am 31. Dezember werden diese Tage nicht mitgezählt.",
    "Arbeitstage sind alle Tage außer Sonntagen, Samstagen und Feiertagen. Der 24. und der 31. Dezember zählen nicht mit.",
    "Sonn- und Feiertage zählen nicht mit. Der 24. und der 31. Dezember gelten nicht als Arbeitstage.",
]


@pytest.mark.parametrize("says", MEANT)
def test_a_definition_the_letter_means_is_counted(says: str) -> None:
    assert dated(f"{FORM} {says}") == ("2027-01-04", SURE)


@pytest.mark.parametrize(
    "asks",
    [
        "Schicken Sie uns binnen 7 Arbeitstagen das Formular zu.",
        "Sagen Sie uns binnen 7 Arbeitstagen, ob Sie das Gerät nehmen; für die Frist zählen",
        "Zahlen Sie binnen 7 Arbeitstagen und beachten Sie bitte, dass",
    ],
)
def test_a_definition_is_read_whatever_the_period_s_own_sentence_says(asks: str) -> None:
    days = "der 24. und der 31. Dezember"
    verb = "nicht mit." if asks.endswith("zählen") else "nicht mitzählen."
    text = f"{asks} {days} {verb}" if asks[-1] != "." else f"{asks} D{days[1:]} zählen nicht mit."
    assert dated(text, asks) == ("2027-01-04", SURE)


#: Sentences that take back what one of their clauses says, or say for what else it holds.
NOT_MEANT = [
    (FORM, "Sie schreiben, dass der 24. und der 31. Dezember nicht als Arbeitstage zählen.", CHECK),
    (FORM, "Es ist nicht so, dass der 24. und der 31. Dezember nicht als Arbeitstage zählen.", CHECK),
    (FORM, "Ihrem Wunsch, dass der 24. Dezember nicht mitzählt, können wir nicht folgen.", CHECK),
    (FORM, "Ihrem Wunsch, den 24. und den 31. Dezember nicht mitzurechnen, folgen wir nicht.", SURE),
    (FORM, "Dass der 24. und der 31. Dezember nicht mitzählen, trifft nicht zu.", CHECK),
    (FORM, "Der 24. und der 31. Dezember gelten nicht als Arbeitstage, jedenfalls bei Reparaturen.", CHECK),
    (FORM, "Der 24. und der 31. Dezember gelten nicht als Arbeitstage (nur bei Reparaturen).", CHECK),
    (FORM, "Der 24. und der 31. Dezember zählen nicht mit; das gilt nicht für diese Frist.", CHECK),
    (FORM, "Der 24. und der 31. Dezember zählen nicht mit. Das gilt nur bei Reparaturen.", CHECK),
    (FORM, "Der 24. und der 31. Dezember zählen nicht mit. Für das Formular gilt das nicht.", CHECK),
    (FORM, "Der 24. und der 31. Dezember zählen nicht mit. Das ist ein Irrtum.", CHECK),
    (FORM, "Der 24. und der 31. Dezember zählen nicht mit. Bei Ihrer Frist zählen sie aber.", CHECK),
    (FORM, "Der 24. und der 31. Dezember zählen nicht mit. Diese Angabe war falsch.", CHECK),
    (FORM, "Der 24. und der 31. Dezember zählen nicht mit. Ausnahme: Ihre Antwort.", CHECK),
    (FORM, "Der 24. und der 31. Dezember zählen nicht mit. Ihre Frist ist davon ausgenommen.", CHECK),
    (FORM, "Heiligabend und Silvester sind keine Arbeitstage, zählen aber mit.", CHECK),
    (FORM, "Heiligabend und Silvester sind keine Arbeitstage und werden mitgerechnet.", SURE),
    (FORM, "24 and 31 December are not holidays and count as working days.", SURE),
    (FORM, "Zählen der 24. und der 31. Dezember nicht als Arbeitstage? Doch.", CHECK),
    (FORM, "Es ist kein Arbeitstag ausgenommen, auch nicht der 24. Dezember.", SURE),
    (KEYS, "Viele meinen, als Werktage gelten Montag bis Freitag.", CHECK),
    (KEYS, "Der Samstag zählt nicht als Werktag, sagt das Amt.", CHECK),
    (KEYS, "Nicht der Sonntag, sondern der Samstag gilt nicht als Werktag.", CHECK),
]


@pytest.mark.parametrize(("asks", "says", "confidence"), NOT_MEANT)
def test_a_definition_the_sentence_denies_or_limits_moves_nothing(
    asks: str, says: str, confidence: str
) -> None:
    assert dated(f"{asks} {says}", asks) == (PLAIN[asks], confidence)


def test_what_stands_between_the_period_and_an_unnamed_definition_must_be_read() -> None:
    asks = "Zahlen Sie binnen 7 Arbeitstagen; das Gerät kommt danach; "
    assert dated(asks + "der 24. und der 31. Dezember zählen nicht mit.", asks) == (PLAIN[FORM], CHECK)
    named = "der 24. und der 31. Dezember zählen nicht als Arbeitstage."
    assert dated(asks + named, asks) == ("2027-01-04", SURE)


#: Lists that turn from the days left out to days that count.
COUNTED_AFTER_ALL = [
    (
        FORM,
        "Arbeitstage sind alle Tage außer Samstagen und Sonntagen, somit auch der 24. und der 31.12.",
        SURE,
    ),
    (FORM, "Arbeitstage sind Montag bis Freitag ohne Feiertage, auch der 24. und der 31. Dezember.", CHECK),
    (FORM, "Arbeitstage sind Montag bis Freitag außer Feiertagen einschließlich Heiligabend.", CHECK),
    (FORM, "Arbeitstage sind Montag bis Freitag außer Feiertagen, jedoch der 24. und der 31.12.", SURE),
    (KEYS, "Werktage sind alle Tage mit Ausnahme der Sonn- und Feiertage, also auch der Samstag.", SURE),
    (FORM, "Feiertage zählen nicht als Arbeitstage, aber der 24. Dezember.", SURE),
]


@pytest.mark.parametrize(("asks", "says", "confidence"), COUNTED_AFTER_ALL)
def test_days_a_letter_says_count_are_not_left_out(asks: str, says: str, confidence: str) -> None:
    assert dated(f"{asks} {says}", asks) == (PLAIN[asks], confidence)


def test_a_day_that_counts_ends_the_list_of_those_left_out() -> None:
    # 21, 22, 23, 28, 29, 30, 31 December: only the 24th is left out
    says = "Der 24. Dezember und Feiertage zählen nicht mit, aber der 31. Dezember."
    assert dated(f"{FORM} {says}") == ("2026-12-31", SURE)


#: What a bill, a benefit or a leave account doesn't count, and a sender who is away.
NOT_OF_THE_PERIOD = [
    ("Die Tage vom 21.12. bis 31.12. sind noch nicht mitgerechnet.", SURE),
    ("Die Tage vom 21.12. bis 31.12. wurden nicht berücksichtigt.", SURE),
    ("Die Zeit vom 21.12. bis 31.12. wird nicht angerechnet.", CHECK),
    ("Unser Laden ist vom 21.12. bis 31.12. geschlossen. Diese Tage bleiben unberücksichtigt.", CHECK),
    ("Rechnen Sie zwischen Heiligabend und dem 04.01. bitte nicht mit uns.", SURE),
    ("Am 24. und 31. Dezember zählen Sie bitte nicht auf uns.", SURE),
]


@pytest.mark.parametrize(("says", "confidence"), NOT_OF_THE_PERIOD)
def test_what_a_bill_or_an_absence_leaves_out_is_no_day_of_the_period(says: str, confidence: str) -> None:
    assert dated(f"{FORM} {says}") == (PLAIN[FORM], confidence)


@pytest.mark.parametrize(
    ("says", "expected"),
    [
        # 21, 22, 23 December, then 4, 5, 6, 7 January
        ("Die Tage vom 24.12.2026 bis ausschließlich 04.01.2027 zählen nicht mit.", ("2027-01-07", SURE)),
        ("Die Tage vom 24. bis ausschließlich 25. Dezember zählen nicht mit.", ("2026-12-31", SURE)),
        (
            "Wir haben vom 24.12. bis 03.01. geschlossen. Diese Tage zählen nicht mit. Ab dem 04.01. sind wir wieder da.",
            None,
        ),
        # open again on the last day named: which is it?
        (
            "Wir haben vom 24.12. bis 04.01. geschlossen. Diese Tage zählen nicht mit. Ab Montag, dem 04.01., sind wir wieder da.",
            ("2026-12-30", CHECK),
        ),
        (
            "Wir haben vom 24.12. bis 04.01. geschlossen und öffnen am 04.01. um 9 Uhr. Diese Tage zählen nicht mit.",
            ("2026-12-30", CHECK),
        ),
        ("The days from 24 December until 4 January are not counted.", ("2026-12-30", CHECK)),
        ("The days from 24 December until 3 January inclusive are not counted.", None),
        ("Die Tage vom 24.12. bis ausschließlich 24.12. zählen nicht mit.", ("2026-12-30", CHECK)),
    ],
)
def test_the_day_a_place_opens_again_is_not_left_out(says: str, expected: tuple[str, str] | None) -> None:
    assert dated(f"{FORM} {says}") == (expected or ("2027-01-07", SURE))


#: What says of the days only what holds anyway needs no check, though a place or a condition can't be read …
AS_ALWAYS = [
    "Arbeitstage sind alle Tage außer Samstagen, Sonntagen und den Feiertagen in Hessen.",
    "Samstage, Sonntage und die am Sitz der Bank geltenden Feiertage zählen nicht als Arbeitstage.",
    "Samstage gelten nicht als Arbeitstage, soweit nichts anderes vereinbart ist.",
    "Arbeitstage sind Montag bis Freitag, wie überall üblich.",
]


def test_a_definition_that_can_change_nothing_is_no_reason_to_check() -> None:
    assert {says: dated(f"{FORM} {says}") for says in AS_ALWAYS} == dict.fromkeys(
        AS_ALWAYS, (PLAIN[FORM], SURE)
    )
    # … a day it may name besides does, and so does Saturday where it counts
    more = "Samstage, Sonntage und unsere Inventurtage zählen nicht als Arbeitstage."
    assert dated(f"{FORM} {more}") == (PLAIN[FORM], CHECK)
    more = "Samstage gelten nicht als Arbeitstage, ebenso halten wir es mit Inventurtagen."
    assert dated(f"{FORM} {more}") == (PLAIN[FORM], CHECK)
    bavaria = "Samstage, Sonntage und Feiertage in Bayern gelten nicht als Werktage."
    assert dated(f"{KEYS} {bavaria}", KEYS) == (PLAIN[KEYS], CHECK)


def test_counted_back_a_definition_is_found_behind_brackets_and_short_words() -> None:
    # 30, 29, 28, 23, 22 December are the five days before 4 January 2027
    for asks, says in (
        ("Sagen Sie es uns 5 Arbeitstage vor dem 04.01.2027 zu.", "Der 24. und der 31.12. zählen nicht mit."),
        (
            "Sagen Sie spätestens 5 Arbeitstage vor dem 04.01.2027 ab.",
            "Der 24.12. (Heiligabend) und der 31.12. (Silvester) sind keine Arbeitstage.",
        ),
    ):
        assert dated(f"{asks} {says}", asks, -5, "2027-01-04") == ("2026-12-21", SURE)
        assert dated(asks, asks, -5, "2027-01-04") == ("2026-12-23", SURE)


@pytest.mark.parametrize(
    ("text", "periods"),
    [
        ("Antworten Sie binnen 6 Arbeitstagen (am 24. und 31. sind keine Arbeitstage).", [6]),
        ("Der 24. Dezember ist ein Arbeitstag. Antworten Sie an Werktagen.", []),
        ("Reichen Sie alles binnen zehn Werktagen ein (Werktage sind Montag bis Freitag).", [10]),
        ("Die Bank zahlt binnen eines Werktages aus; wir antworten am 3. Arbeitstag.", [1, 3]),
        ("Am 24.12. Arbeitstage", []),
    ],
)
def test_which_numbers_state_a_period_in_working_days(text: str, periods: list[int]) -> None:
    said = "Der 24.12. gilt nicht als Arbeitstag. Der 24.12. gilt nicht als Werktag. Der 24.12. gilt nicht als Bankarbeitstag."
    amounts = {period.amount for one in found(f"{text} {said}") for period in one.periods}
    assert sorted(amounts) == periods


def test_hidden_text_defines_nothing() -> None:
    hidden = Page(
        page=1,
        width=595,
        height=842,
        text_source="text",
        doc_id="doc_x",
        image_path="",
        text=ASKS,
        hidden="Der 24. Dezember zählt nicht mit.",
    )
    assert day_definitions([hidden]) == ()


def test_a_letter_laid_out_in_lines_is_read_across_them() -> None:
    text = (
        "Musterverein e. V.   Tel. 030 1234\n\nBitte antworten Sie binnen 8 Arbeits-\ntagen. Der 24. und der\n"
        "31. Dezember zählen\nnicht mit."
    )
    assert read(text) == "24.12. 31.12."


def test_the_words_shown_are_the_letter_s_own_cut_to_length() -> None:
    [short] = found(ASKS + "Hinweis: Der 24. und der 31. Dezember zählen nicht mit.")
    assert short.words == "Hinweis: Der 24. und der 31. Dezember zählen nicht mit"
    [long] = found(
        ASKS + "Nicht als Arbeitstage zählen " + ", ".join(f"der {d}.03.2027" for d in range(10, 30)) + "."
    )
    assert len(long.words) == 170 and long.words.endswith("…")


@pytest.mark.parametrize(
    "build",
    [
        lambda n: ASKS + "Der " + "24.12., " * n + "zählen nicht mit.",
        lambda n: (ASKS + "Der 24. Dezember zählt nicht mit. ") * n,
        lambda n: ASKS + "Der 24. Dezember zählt nicht mit. " * n,
        lambda n: ASKS + "(ohne 24.12. und " * n,
        lambda n: ASKS + "nicht " * n + "mitgezählt",
        lambda n: ASKS + "24./" * n,
        lambda n: ASKS + "aa-" * n + "schließtage",
        lambda n: ASKS + "1. und " * n,
        lambda n: ASKS + "x" * 6 * n + "\n \t" * n,
        lambda n: (ASKS + "Montag, außer 24.12., " * 40 + "\n\n") * (n // 40),
        lambda n: ASKS + "Samstage zählen nicht als Werktage. " * n,
        lambda n: ASKS + "ab dem 04.01. wieder " * n,
        lambda n: ASKS + "7 24.12. Arbeitstage " * n,
    ],
)
def test_a_hostile_page_takes_linear_time(build: object) -> None:
    assert callable(build)
    assert_linear(build, 1500, found)


def test_a_page_full_of_periods_defines_nothing() -> None:
    assert found((ASKS + "Der 24. Dezember zählt nicht mit. ") * 61) == ()


# --------------------------------------------------------------------------------------------------
# Through the pipeline, and when the letter's dates are recomputed
# --------------------------------------------------------------------------------------------------


def _letter(
    period: str, says: str, *, kind: str = "other", sender: str = "other", nature: str = "declaration"
) -> Letter:
    """An invented letter of Wed 16 Dec 2026 with a to-do whose sentence is ``period``."""
    return Letter(
        marker="Ihre Anmeldung RK-208",
        pages=(
            (
                "Ruderklub Beispielsee e. V. · Uferweg 4 · 12345 Musterstadt",
                "SPECIMEN",
                "Musterstadt, 16.12.2026",
                "Ihre Anmeldung RK-208",
                period,
                says,
            ),
        ),
        payload={
            "kind": kind,
            "area": "leisure",
            "title": "Registration",
            "sender": {"name": "Ruderklub Beispielsee e. V.", "kind": sender},
            "document_date": "2026-12-16",
            "summary": "The club asks for the form.",
            "explanation": "Send the form back.",
            "items": [
                {
                    "kind": "task",
                    "title": "Send the form back",
                    "date": {
                        "type": "relative",
                        "anchor": "document_date",
                        "amount": 7,
                        "unit": "business_days",
                        "nature": nature,
                        "text": "innerhalb von 7 Arbeitstagen ab Briefdatum",
                    },
                    "quote": period,
                }
            ],
        },
    )


PERIOD = "Senden Sie das Formular innerhalb von 7 Arbeitstagen ab Briefdatum zurück."
EVES = "Der 24. und der 31. Dezember zählen dabei nicht mit."


async def _filed(api: Api, letter: Letter) -> tuple[str, Item]:
    body = await api.upload(("anmeldung.pdf", letter.pdf()))
    await api.read_all()
    doc_id = body["documents"][0]["id"]
    return doc_id, _item(api, doc_id)


def _item(api: Api, doc_id: str) -> Item:
    [item] = [i for i in api.ctx.store.list_items(doc_id=doc_id) if i.origin == "extracted"]
    return item


def _router(letter: Letter) -> ApiRouter:
    router = ApiRouter()
    router.letters = (letter, *router.letters)
    router.payloads[letter.marker] = letter.extraction()
    return router


@pytest.fixture
def mid_december() -> object:
    clock.set_today("2026-12-17")
    yield
    clock.set_today(None)


async def test_the_letters_own_count_dates_the_to_do_and_stays_when_it_is_recomputed(
    data_dir: Path, mid_december: None
) -> None:
    letter = _letter(PERIOD, EVES)
    async with api_for(data_dir, router=_router(letter)) as api:
        doc_id, item = await _filed(api, letter)
        # 17, 18, 21, 22, 23, 28, 29 December: the 24th is left out
        assert item.due_date == "2026-12-29" and item.computation is not None
        [step] = [s for s in item.computation.steps if s.rule_id == "letter_counts_days"]
        assert "zählen dabei nicht mit" in step.label and "Thu 24 Dec 2026 is left out" in step.label
        assert any("Mon 28 Dec 2026: acting by then is on time" in w for w in item.computation.warnings)
        store = api.ctx.store
        document = store.get_document(doc_id)
        assert document is not None and document.party_id is not None

        # the person tells the sender's Land
        url = f"/api/parties/{document.party_id}"
        assert (await api.client.patch(url, json={"region": "NW"})).status_code == 200
        again = _item(api, doc_id)
        assert again.due_date == "2026-12-29" and again.computation is not None
        assert "letter_counts_days" in again.computation.rule_ids

        # … corrects the letter's date: a week later both days are left out
        patched = await api.client.patch(f"/api/documents/{doc_id}", json={"doc_date": "2026-12-23"})
        assert patched.status_code == 200
        moved = _item(api, doc_id)
        assert moved.due_date == "2027-01-07" and moved.computation is not None
        assert any("Thu 24 Dec and Thu 31 Dec 2026 are left out" in s.label for s in moved.computation.steps)

        # … and a to-do stored before this rule existed gets it when its dates are computed again
        store.update_item(item.id, due_date="2027-01-05", computation=None)
        document = store.get_document(doc_id)
        assert document is not None
        recompute_document_items(store, document, date(2026, 12, 23))
        assert _item(api, doc_id).due_date == "2027-01-07"


@pytest.mark.parametrize(
    ("says", "note"),
    [
        ("Unser Klubhaus ist vom 24.12. bis 01.01. geschlossen.", ""),
        ("Beiträge, die nach dem 24.12. eingehen, sind nicht berücksichtigt.", ""),
        ("Die Tage zwischen den Jahren zählen dabei nicht mit.", "we couldn't read all of it"),
        ("Die Zeit vom 01.12. bis 31.03. zählt dabei nicht mit.", "more than a month of days"),
        # of another period, of the days that count, of an account, denied, limited to something else
        ("Wir prüfen sie dann binnen 12 Arbeitstagen (ohne den 24. und 31. Dezember).", ""),
        ("Arbeitstage sind Montag bis Freitag außer Feiertagen, somit auch der 24. Dezember.", ""),
        ("Die Zeit vom 21.12. bis 31.12. wird nicht angerechnet.", "or not clearly about it"),
        ("Dass der 24. Dezember nicht mitzählt, trifft nicht zu.", "we couldn't read all of it"),
        ("Der 24. Dezember zählt nicht als Arbeitstag (nur bei Reparaturen).", "we couldn't read all of it"),
    ],
)
async def test_what_the_letter_does_not_plainly_say_never_makes_it_later(
    data_dir: Path, mid_december: None, says: str, note: str
) -> None:
    letter = _letter(PERIOD, says)
    async with api_for(data_dir, router=_router(letter)) as api:
        _, item = await _filed(api, letter)
        assert item.due_date == "2026-12-28" and item.computation is not None
        assert "letter_counts_days" not in item.computation.rule_ids
        noted = [w for w in item.computation.warnings if "The letter says how it counts its days" in w]
        assert len(noted) == bool(note) and all(note in w and "please check" in w for w in noted)
        assert item.computation.confidence == ("medium" if note else "high")


async def test_an_objection_is_never_counted_the_senders_way(data_dir: Path, mid_december: None) -> None:
    period = (
        "Gegen diese Entscheidung können Sie innerhalb von 7 Arbeitstagen ab Briefdatum Widerspruch einlegen."
    )
    letter = _letter(period, EVES, sender="authority", nature="objection")
    async with api_for(data_dir, router=_router(letter)) as api:
        _, item = await _filed(api, letter)
        assert item.computation is not None and item.due_date is not None and item.due_date <= "2026-12-28"
        assert "letter_counts_days" not in item.computation.rule_ids
        assert any("set by law or by a court" in w for w in item.computation.warnings)
