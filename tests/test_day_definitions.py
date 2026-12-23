"""What a letter says about the days its own period counts, found in its text (``ingest.day_definitions``), and the
dates that come of it (``ingest.plan``). A day left out makes a deadline later: a handful of plain statements do that,
anything else is a reason to check or changes nothing."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from fixtures_llm import Letter
from helpers_docs import Line, make_pdf
from helpers_timing import assert_linear
from ordnung import clock
from ordnung.api.routes.dates import recompute_document_items
from ordnung.ingest.day_definitions import day_definitions
from ordnung.ingest.verify import PageInput
from ordnung.models import DateSpec, Item, Page
from ordnung.rules import RuleContext, compute_due
from ordnung.rules.own_days import DayDefinition, DaySpan
from test_api_support import Api, ApiRouter, api_for

#: What a letter of Fri 18 Dec 2026 asks for, in Hessen. Plainly counted: 21, 22, 23, 24, 28, 29, 30 December …
FORM = "Bitte schicken Sie uns das Formular binnen 7 Arbeitstagen zurück."
#: … and 19, 21, 22, 23, 24, 28, 29 December.
KEYS = "Bitte geben Sie die Schlüssel binnen 7 Werktagen ab."
PLAIN = {FORM: "2026-12-30", KEYS: "2026-12-29"}
#: The plain date with a request to check it, and without one; and the date without 24 and 31 December.
CHECK, SURE = "medium", "high"
WITHOUT_EVES = ("2027-01-04", SURE)
EVES = "Der 24. und der 31. Dezember zählen dabei nicht mit."
#: A period and a statement about it, for pages of them.
ASK, SAID = f"{FORM} ", "Der 24. Dezember zählt nicht mit. "


def page(text: str) -> PageInput:
    return (1, text, [], "text")


def found(text: str) -> tuple[DayDefinition, ...]:
    return day_definitions([page(text)])


def shown(days: DaySpan) -> str:
    """ "24.12." for a day of every year, "24.12.2026" with a year, "24.12.-01.01." for a stretch."""
    form = "%d.%m." if days.yearly else "%d.%m.%Y"
    return "-".join(dict.fromkeys((days.first.strftime(form), days.last.strftime(form))))


def read(text: str) -> str:
    """What is said of the letter's first period in one line: its days, "Sat" or "no Sat", its doubt — "" for nothing."""
    [one, *_] = found(text) or [DayDefinition(0, "business_days", "")]
    saturdays = [] if one.saturdays is None else ["Sat" if one.saturdays else "no Sat"]
    return " ".join([*map(shown, one.left_out), *saturdays, *filter(None, [one.doubt])])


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
    facts = RuleContext(
        today=written, document_date=written, region="HE", quote=asks, day_definitions=found(text)
    )
    receipt = compute_due(spec, facts)
    return receipt.due_date, receipt.confidence


# --------------------------------------------------------------------------------------------------
# What counts: a whole sentence behind the period, or the bracket or clause right behind it
# --------------------------------------------------------------------------------------------------

STATEMENTS = [
    # days not counted
    ("Der 24. und der 31. Dezember zählen nicht mit.", "24.12. 31.12."),
    ("Dabei werden Heiligabend und Silvester nicht mitgezählt.", "24.12. 31.12."),
    ("Heiligabend (24.12.) und Silvester (31.12.) zählen hierbei nicht.", "24.12. 31.12."),
    ("Der 24.12. (Heiligabend) und der 31.12. (Silvester) zählen nicht mit.", "24.12. 31.12."),
    (
        "Bei der Berechnung der Frist bleiben der 23., 24. und 31. Dezember unberücksichtigt.",
        "23.12. 24.12. 31.12.",
    ),
    ("Der 24./31.12. gilt nicht als Arbeitstag.", "24.12. 31.12."),
    ("Keine Arbeitstage sind der 24.12.2026 und der 31.12.2026.", "24.12.2026 31.12.2026"),
    ("Samstage, Sonntage und Feiertage sowie der 31. Dezember bleiben außen vor.", "31.12. no Sat"),
    ("December 24 and 31 are not counted.", "24.12. 31.12."),
    ("Christmas Eve and New Year's Eve do not count as working days.", "24.12. 31.12."),
    ("Nicht mitgezählt werden Heiligabend und Silvester, an denen wir geschlossen haben.", "24.12. 31.12."),
    # a stretch of them, a year written once
    ("Die Tage vom 24.12. bis einschließlich 02.01. werden nicht mitgerechnet.", "24.12.-02.01."),
    ("Unsere Betriebsferien vom 03.08. bis 14.08. zählen nicht mit.", "03.08.-14.08."),
    ("Die Zeit vom 24. Dezember 2026 bis zum 3. Januar 2027 bleibt außer Betracht.", "24.12.2026-03.01.2027"),
    ("Die Tage vom 24.12. bis 01.01.2027 zählen nicht mit.", "24.12.2026-01.01.2027"),
    ("Die Tage vom 24.12.2026 bis 01.01. zählen nicht mit.", "24.12.2026-01.01.2027"),
    ("Die Tage vom 27. bis 30.12.2026 zählen nicht mit.", "27.12.2026-30.12.2026"),
    # which weekdays count
    (
        "Arbeitstage sind Montag bis Freitag mit Ausnahme der Feiertage sowie des 24. Dezember.",
        "24.12. no Sat",
    ),
    ("Arbeitstage sind alle Tage außer Samstagen, Sonntagen und dem 24. Dezember.", "24.12. no Sat"),
    (
        "Als Arbeitstage rechnen wir nur Montag bis Freitag; der 24. Dezember zählt nicht mit.",
        "24.12. no Sat",
    ),
    ("Samstage zählen mit, Feiertage nicht.", "Sat"),
    ("Saturdays count as working days.", "Sat"),
    # what follows says nothing of it
    ("Der 24. Dezember zählt nicht mit. Dieses Blatt ist auch ohne Unterschrift gültig.", "24.12."),
    ("Der 24. Dezember zählt nicht mit.\n\nMit freundlichen Grüßen", "24.12."),
]

BEHIND = [
    ("Zahlen Sie binnen 10 Arbeitstagen (ohne den 24. und 31. Dezember).", "24.12. 31.12."),
    ("Zahlen Sie binnen 10 Arbeitstagen, ausgenommen Heiligabend.", "24.12."),
    ("Zahlen Sie binnen 10 Arbeitstagen; ausgenommen sind der 24. und der 31. Dezember.", "24.12. 31.12."),
    ("Zahlen Sie binnen 10 Arbeitstagen mit Ausnahme des 24. und des 31. Dezember.", "24.12. 31.12."),
    ("Zahlen Sie binnen 10 Arbeitstagen (Mo-Fr, außer 24.12. und 31.12.).", "24.12. 31.12. no Sat"),
    ("Zahlen Sie binnen 10 Arbeitstagen, den 24. und 31. Dezember nicht mitgerechnet.", "24.12. 31.12."),
    (
        "Zahlen Sie binnen 10 Arbeitstagen (Montag bis Freitag, der 24.12. nicht mitgerechnet).",
        "24.12. no Sat",
    ),
    ("Please pay within ten working days (not counting 24 and 31 December).", "24.12. 31.12."),
    ("Please pay within 10 business days, excluding public holidays and 24 December.", "24.12."),
    (
        "Sagen Sie spätestens 5 Arbeitstage vor dem Termin ab; der 24. und der 31.12. zählen nicht mit.",
        "24.12. 31.12.",
    ),
    ("Antworten Sie binnen 6 Werktagen (Montag bis Freitag).", "no Sat"),
    ("Antworten Sie binnen 6 Werktagen. Als Werktage gelten Montag bis Freitag.", "no Sat"),
    ("Antworten Sie binnen 6 Werktagen. Samstage zählen dabei nicht mit.", "no Sat"),
    ("Antworten Sie binnen 6 Werktagen; der Samstag gilt nicht als Werktag.", "no Sat"),
]


def test_a_plain_statement_beside_the_period_is_read() -> None:
    said = [(f"{FORM} {text}", days) for text, days in STATEMENTS] + BEHIND
    assert {text: read(text) for text, days in said if read(text) != days} == {}
    assert dated(f"{FORM} {EVES}") == WITHOUT_EVES


def test_counted_back_the_days_left_out_make_it_earlier() -> None:
    # 30, 29, 28, 23, 22 December are the five days before 4 January 2027
    asks = "Sagen Sie spätestens 5 Arbeitstage vor dem 04.01.2027 ab."
    assert dated(f"{asks} {EVES}", asks, -5, "2027-01-04") == ("2026-12-21", SURE)
    assert dated(asks, asks, -5, "2027-01-04") == ("2026-12-23", SURE)


# --------------------------------------------------------------------------------------------------
# What is only a reason to check
# --------------------------------------------------------------------------------------------------

#: Behind "binnen 7 Arbeitstagen": the plain date stays, and the letter is to be checked.
DOUBTED = [
    # days, but words that are no plain statement
    "Weder der 24. noch der 31. Dezember zählt mit.",
    "Den 28.12.2026 rechnen wir nicht mit.",
    "Neben den Feiertagen zählen auch der 24. und der 31. Dezember nicht mit.",
    "Samstage und Feiertage zählen nicht als Arbeitstage, ebenso wenig der 24. Dezember.",
    "Bitte beachten Sie, dass der 24. und der 31. Dezember nicht als Arbeitstage zählen.",
    "Für uns sind der 24. und der 31. Dezember keine Arbeitstage.",
    "Auf die Frist werden der 24. und der 31. Dezember nicht angerechnet.",
    "Hinweis: Der 24. und der 31. Dezember zählen nicht mit.",
    "Der 24. und der 31. Dezember zählen nicht mit (gesetzliche Feiertage auch nicht).",
    "Der 24. und der 31. Dezember zählen nicht mit. Samstage sind ebenfalls ausgenommen.",
    "Please note that 24 and 31 December are not working days.",
    "Der 24. Dezember und Feiertage zählen nicht mit, aber der 31. Dezember.",
    "Der 24. und der 31. Dezember ausgenommen.",
    "Mo-Fr, ohne den 24. und den 31. Dezember.",
    "Unsere Betriebsferien (21.12. bis 01.01.) zählen wir nicht mit.",
    "Die Schließtage unserer Einrichtung vom 23.12. bis 06.01. gelten nicht als Arbeitstage.",
    "Unser Lager ist vom 24.12. bis 01.01. geschlossen. Diese Tage zählen nicht mit.",
    "Tage, an denen unser Lager geschlossen ist (24.12. bis 01.01.), zählen nicht mit.",
    "We are closed from 24 December 2026 to 3 January 2027; these days are not counted.",
    "Die Tage vom 24.12.2026 bis ausschließlich 04.01.2027 zählen nicht mit.",
    "The days from 24 December until 4 January are not counted.",
    "Die Tage vom 24.12. bis ausschließlich 24.12. zählen nicht mit.",
    "Wir haben vom 24.12. bis 04.01. geschlossen und öffnen am 04.01. um 9 Uhr. Diese Tage zählen nicht mit.",
    "Wir haben vom 24.12. bis 04.01. geschlossen. Diese Tage zählen nicht mit. Ab Montag, dem 04.01., sind wir wieder da.",
    # days code can't read, or not all of them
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
    "Samstage, Sonntage und unsere Inventurtage zählen nicht als Arbeitstage.",
    "Samstage gelten nicht als Arbeitstage, ebenso halten wir es mit Inventurtagen.",
    # denied, limited, taken back
    "Sie schreiben, dass der 24. und der 31. Dezember nicht als Arbeitstage zählen.",
    "Es ist nicht so, dass der 24. und der 31. Dezember nicht als Arbeitstage zählen.",
    "Ihrem Wunsch, dass der 24. Dezember nicht mitzählt, können wir nicht folgen.",
    "Dass der 24. und der 31. Dezember nicht mitzählen, trifft nicht zu.",
    "Der 24. und der 31. Dezember gelten nicht als Arbeitstage, jedenfalls bei Reparaturen.",
    "Der 24. und der 31. Dezember gelten nicht als Arbeitstage (nur bei Reparaturen).",
    "Der 24. und der 31. Dezember zählen nicht mit; das gilt nicht für diese Frist.",
    "Der 24. und der 31. Dezember zählen nicht mit. Das gilt nur bei Reparaturen.",
    "Der 24. und der 31. Dezember zählen nicht mit. Für das Formular gilt das nicht.",
    "Der 24. und der 31. Dezember zählen nicht mit. Das ist ein Irrtum.",
    "Der 24. und der 31. Dezember zählen nicht mit. Bei Ihrer Frist zählen sie aber.",
    "Der 24. und der 31. Dezember zählen nicht mit. Diese Angabe war falsch.",
    "Der 24. und der 31. Dezember zählen nicht mit. Ausnahme: Ihre Antwort.",
    "Der 24. und der 31. Dezember zählen nicht mit. Ihre Frist ist davon ausgenommen.",
    "Heiligabend und Silvester sind keine Arbeitstage, zählen aber mit.",
    "Heiligabend und Silvester sind keine Arbeitstage und werden mitgerechnet.",
    "Zählen der 24. und der 31. Dezember nicht als Arbeitstage? Doch.",
    "Es ist kein Arbeitstag ausgenommen, auch nicht der 24. Dezember.",
    "Der 24. und der 31. Dezember zählen nicht mit. Bei Zahlungen zählen sie mit.",
    "Der 24. und der 31. Dezember zählen nicht mit. Dieser Satz ist überholt.",
    "Der 24. Dezember zählt nicht mit, der 31. Dezember zählt mit.",
    # days that count after all, days of an account
    "Arbeitstage sind Montag bis Freitag ohne gesetzliche Feiertage, auch der 24. und der 31. Dezember.",
    "Arbeitstage sind Montag bis Freitag außer Feiertagen einschließlich Heiligabend.",
    "Arbeitstage sind Montag bis Freitag außer Feiertagen, jedoch der 24. und der 31.12.",
    "Feiertage zählen nicht als Arbeitstage, aber der 24. Dezember.",
    "Die Zeit vom 21.12. bis 31.12. wird nicht angerechnet.",
    "Unser Laden ist vom 21.12. bis 31.12. geschlossen. Diese Tage bleiben unberücksichtigt.",
    # of another period, another kind of day, another paragraph
    "Die Prüfung dauert 12 Arbeitstage. Der 24. und der 31. Dezember zählen nicht mit.",
    "Ihr Urlaub umfasst 28 Arbeitstage. Der 24. Dezember gilt nicht als Arbeitstag.",
    "Geschäftstage sind alle Tage außer Samstagen, Sonntagen und dem 24. Dezember.",
    "Der 24. Dezember gilt nicht als Bankarbeitstag.",
    "Auf die Zahlungsfrist wird der 24. Dezember nicht angerechnet.",
    "\n\nVersand\n\nDer 24. und der 31. Dezember gelten nicht als Arbeitstage.",
    "Unser Lager arbeitet dann nicht. Der 24. Dezember gilt nicht als Arbeitstag.",
    "Das Paket ist nach 7 Arbeitstagen bei Ihnen, der 24. und der 31. Dezember zählen nicht mit.",
]
#: Behind "binnen 7 Werktagen".
DOUBTED_SATURDAYS = [
    "Die Prüfung dauert 4 Werktage. Samstage gelten nicht als Werktage.",
    "Viele meinen, als Werktage gelten Montag bis Freitag.",
    "Der Samstag zählt nicht als Werktag, sagt das Amt.",
    "Bei uns werden mitgezählt nur Montag bis Freitag.",
    "Nicht der Sonntag, sondern der Samstag gilt nicht als Werktag.",
    "Samstage, Sonntage und Feiertage in Bayern gelten nicht als Werktage.",
]


def test_what_is_not_plainly_said_moves_nothing_and_is_to_be_checked() -> None:
    for asks, doubted in ((FORM, DOUBTED), (KEYS, DOUBTED_SATURDAYS)):
        came_out = {says: dated(f"{asks} {says}", asks) for says in doubted}
        assert {says: came for says, came in came_out.items() if came != (PLAIN[asks], CHECK)} == {}


#: Whole letters in which another period, another place or the period's own sentence leaves open what is meant.
UNSURE = [
    # the statement before the period, in another paragraph, two sentences on, far away but naming the kind of day
    f"{EVES} {FORM}",
    f"Der 24. und der 31. Dezember gelten nicht als Arbeitstage. {FORM}",
    f"Der 24. und der 31. Dezember gelten nicht als Arbeitstage. \n\n{FORM}",
    f"Ihr Urlaub steht im Vertrag. Der 24. Dezember gilt nicht als Arbeitstag. {FORM}",
    f"{FORM}\n\n{EVES}",
    f"{FORM} Das Formular liegt bei. {EVES}",
    f"{FORM} Bitte lesen Sie alles. Es ist wichtig. Danke sehr. Der 24.12. ist kein Arbeitstag.",
    # … between two periods, or with two in the sentence
    f"Sie haben 30 Arbeitstage Urlaub. {EVES} {FORM}",
    f"{FORM} {EVES} Wir antworten binnen 3 Arbeitstagen.",
    f"{FORM[:-1]}, die Fotos binnen 9 Arbeitstagen. {EVES}",
    f"{FORM[:-1]}, die Fotos binnen 9 Arbeitstagen; der 24. Dezember zählt nicht mit.",
    f"{FORM[:-1]}, dann kommt das Gerät binnen 7 Arbeitstagen, wobei der 24. Dezember nicht mitzählt.",
    # … behind something else in the period's own sentence
    f"{FORM[:-1]}; das Gerät kommt danach; der 24. und der 31. Dezember zählen nicht mit.",
    f"{FORM[:-1]} und beachten Sie bitte, dass der 24. und der 31. Dezember nicht mitzählen.",
]


def test_what_is_not_surely_about_the_period_is_to_be_checked() -> None:
    wrong = {}
    for text in UNSURE:
        asks = next(sentence for sentence in text.split(". ") if FORM[:-1] in sentence)
        if (came := dated(text, asks)) != (PLAIN[FORM], CHECK):
            wrong[text] = came
    assert wrong == {}


def test_a_date_without_its_year_can_be_no_day() -> None:
    assert read(f"{FORM} Der 30. Februar zählt nicht mit.") == "unread"
    assert read(f"{FORM} Der 29. Februar zählt nicht mit.") == "29.02."


# --------------------------------------------------------------------------------------------------
# What says nothing of the period's days
# --------------------------------------------------------------------------------------------------

#: Ordinary sentences behind "binnen 7 Arbeitstagen": nobody is asked to check anything.
ORDINARY = [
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
    # too far away to be about the period, without its kind of day
    f"Bitte lesen Sie alles. Es ist wichtig. Danke sehr. {EVES}",
    # said to count
    "Der 24. und der 31. Dezember zählen als Arbeitstage.",
    "Auch der 24. Dezember wird mitgezählt.",
    # the period, but not its days
    "Die Frist endet nicht am 24. Dezember.",
    "Diese Frist gilt nicht für Verträge vom 24.12.2025.",
    "Ohne Ihre Antwort bis zum 31.12. schließen wir den Vorgang.",
    # what holds anyway, though a place or a condition can't be read
    "Ihrem Wunsch, den 24. und den 31. Dezember nicht mitzurechnen, folgen wir nicht.",
    "24 and 31 December are not holidays and count as working days.",
    "Arbeitstage sind alle Tage außer Samstagen und Sonntagen, somit auch der 24. und der 31.12.",
    "Die Tage vom 21.12. bis 31.12. sind noch nicht mitgerechnet.",
    "Die Tage vom 21.12. bis 31.12. wurden nicht berücksichtigt.",
    "Rechnen Sie zwischen Heiligabend und dem 04.01. bitte nicht mit uns.",
    "Am 24. und 31. Dezember zählen Sie bitte nicht auf uns.",
    "Arbeitstage sind alle Tage außer Samstagen, Sonntagen und den Feiertagen in Hessen.",
    "Samstage, Sonntage und die am Sitz der Bank geltenden Feiertage zählen nicht als Arbeitstage.",
    "Samstage gelten nicht als Arbeitstage, soweit nichts anderes vereinbart ist.",
    "Arbeitstage sind Montag bis Freitag, wie überall üblich.",
]


def test_an_ordinary_sentence_is_no_reason_to_check() -> None:
    came_out = {says: (read(f"{FORM} {says}"), *dated(f"{FORM} {says}")) for says in ORDINARY}
    assert {says: came for says, came in came_out.items() if came != ("", PLAIN[FORM], SURE)} == {}


#: The sender's own time to answer, to deliver, to pay, with days of its own.
ANOTHER_S = [
    (FORM, "Die Prüfung dauert 7 Arbeitstage; der 24. Dezember zählt nicht mit."),
    (FORM, "Es gelten 3 Arbeitstage für Fotos und 9 Arbeitstage für Belege; der 24.12. zählt nicht mit."),
    (
        FORM,
        "Wir prüfen es dann binnen 12 Arbeitstagen; die Tage vom 24.12. bis 02.01. werden nicht mitgezählt.",
    ),
    (FORM, "Die Gutschrift folgt binnen 5 Bankarbeitstagen (ohne den 24. und 31. Dezember)."),
    (FORM, "Die Gutschrift folgt binnen 5 Arbeitstagen, wobei Heiligabend nicht mitzählt."),
    (
        FORM,
        "Zahlungen führt die Bank in 2 Geschäftstagen aus. Geschäftstage sind alle Tage außer Samstagen, Sonntagen, Feiertagen und dem 24. Dezember.",
    ),
    (KEYS, "Die Kaution überweisen wir binnen 3 bis 4 Werktagen (Mo-Fr)."),
    (KEYS, "Post beantworten wir binnen 2 Werktagen (Montag bis Freitag)."),
    (KEYS, "Die Kaution folgt binnen 4 Werktagen, Samstage nicht mitgerechnet."),
    (KEYS, "Werktage sind alle Tage mit Ausnahme der Sonn- und Feiertage, also auch der Samstag."),
]


def test_the_days_of_another_period_say_nothing_of_this_one() -> None:
    came_out = {(asks, says): dated(f"{asks} {says}", asks) for asks, says in ANOTHER_S}
    assert {case: came for case, came in came_out.items() if came != (PLAIN[case[0]], SURE)} == {}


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
    assert sorted(one.amount for one in found(f"{text} {said}")) == periods


def test_hidden_text_defines_nothing() -> None:
    hidden = Page(
        page=1,
        width=595,
        height=842,
        text_source="text",
        doc_id="doc_x",
        image_path="",
        text=ASK,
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
    [short] = found(ASK + EVES)
    assert short.words == EVES[:-1]
    [long] = found(
        ASK + "Nicht als Arbeitstage zählen " + ", ".join(f"der {d}.03.2027" for d in range(10, 30)) + "."
    )
    assert len(long.words) == 200 and long.words.endswith("…")


@pytest.mark.parametrize(
    "build",
    [
        lambda n: ASK + "Der " + "24.12., " * n + "zählen nicht mit.",
        lambda n: (ASK + SAID) * n,
        lambda n: ASK + SAID * n,
        lambda n: ASK + "(ohne 24.12. und " * n,
        lambda n: ASK + "nicht " * n + "mitgezählt",
        lambda n: ASK + "24./" * n,
        lambda n: ASK + "aa-" * n + "schließtage",
        lambda n: ASK + "1. und " * n,
        lambda n: ASK + "x" * 6 * n + "\n \t" * n,
        lambda n: (ASK + "Montag, außer 24.12., " * 40 + "\n\n") * (n // 40),
        lambda n: ASK + "Samstage zählen nicht als Werktage. " * n,
        lambda n: ASK + "ab dem 04.01. wieder " * n,
        lambda n: ASK + "7 24.12. Arbeitstage " * n,
    ],
)
def test_a_hostile_page_takes_linear_time(build: object) -> None:
    assert callable(build)
    assert_linear(build, 1500, found)


def test_a_page_full_of_periods_defines_nothing() -> None:
    assert len(found((ASK + SAID) * 60)) == 60
    assert found((ASK + SAID) * 61) == ()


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


async def _filed(api: Api, letter: Letter) -> tuple[str, Item]:
    # the two sentences on lines close together, as in one paragraph
    *above, period, says = letter.pages[0]
    lines = [Line(72, 90 + 20 * row, text) for row, text in enumerate(above)]
    pdf = make_pdf([[*lines, Line(72, 200, period), Line(72, 213, says)]])
    body = await api.upload(("anmeldung.pdf", pdf))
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
        ("Die Zeit vom 21.12. bis 31.12. wird nicht angerechnet.", "we couldn't read all of it"),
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
    period = "Sie können innerhalb von 7 Arbeitstagen ab Briefdatum Widerspruch einlegen."
    letter = _letter(period, EVES, sender="authority", nature="objection")
    async with api_for(data_dir, router=_router(letter)) as api:
        _, item = await _filed(api, letter)
        assert item.computation is not None and item.due_date is not None and item.due_date <= "2026-12-28"
        assert "letter_counts_days" not in item.computation.rule_ids
        assert any("set by law or by a court" in w for w in item.computation.warnings)
