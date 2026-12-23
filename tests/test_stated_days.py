"""The days a letter states for its own posting and delivery, found in its text (``ordnung.ingest.stated_days``).
How the rules engine counts from them is in ``test_rules_stated_days.py``."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

import pytest

from helpers_timing import assert_linear
from ordnung.ingest.gaps import formally_served
from ordnung.ingest.stated_days import (
    addressed_abroad,
    delivery_word_days,
    matter_begun_days,
    posting_word_days,
    printed_days,
    shows_service_envelope,
    stated_delivery_days,
    stated_posting_days,
    states_third_day,
)
from ordnung.models import Page


def _page(text: str) -> tuple[int, str, list[object], str]:
    return (1, text, [], "text")


# --------------------------------------------------------------------------------------------------
# Finding the posting day
# --------------------------------------------------------------------------------------------------

POSTED = [
    ("Zur Post gegeben am 14.05.2026", date(2026, 5, 14)),
    ("Tag der Aufgabe zur Post: 24.06.2026", date(2026, 6, 24)),
    ("Dieser Bescheid wurde am 02.01.2026 zur Post gegeben.", date(2026, 1, 2)),
    ("Absendetag 20.11.2026", date(2026, 11, 20)),
    ("Date of posting: 3 March 2026", date(2026, 3, 3)),
    # an info block's label over its value, beside the address field's column
    ("Finanzamt Musterstadt   Aufgabe zur Post\nQuellenweg 7   Samstag, 21.11.2026", date(2026, 11, 21)),
    ("Versandt am\nSamstag, 21.11.2026", date(2026, 11, 21)),
    # a label or noun for sending it, the date after it
    ("Datum der Absendung: 21.11.2026", date(2026, 11, 21)),
    ("Tag des Versands: 21.11.2026", date(2026, 11, 21)),
    ("Postausgang: 21.11.2026", date(2026, 11, 21)),
    ("Postausgang\n21.11.2026", date(2026, 11, 21)),
    ("Ausgang: 21.11.2026", date(2026, 11, 21)),
    ("Eingang: 20.11.2026   Ausgang: 21.11.2026", date(2026, 11, 21)),
    ("Versand: 21.11.2026", date(2026, 11, 21)),
    ("Versand am 21.11.2026", date(2026, 11, 21)),
    ("Einlieferungsdatum: 2026-11-21", date(2026, 11, 21)),
    ("Versendungsdatum: 21.11.2026", date(2026, 11, 21)),
    ("Tag der Aufgabe zur Post 21.11.2026", date(2026, 11, 21)),
    # a weekday cut short
    ("Abgesandt: Sa., 21.11.2026", date(2026, 11, 21)),
    ("Datum des Poststempels: 21.11.2026", date(2026, 11, 21)),
    # a verb linking the label to its date
    ("Der Versand erfolgte am 21.11.2026.", date(2026, 11, 21)),
    ("Der Versand des Bescheids erfolgte am 21.11.2026.", date(2026, 11, 21)),
    ("Der Versand ist am 21.11.2026 erfolgt.", date(2026, 11, 21)),
    # a verb, the date after it
    ("Abgesendet am 21.11.2026", date(2026, 11, 21)),
    ("Verschickt am 21.11.2026", date(2026, 11, 21)),
    ("Zur Post gebracht am 21.11.2026", date(2026, 11, 21)),
    ("Abgesandt an Sie am 21.11.2026", date(2026, 11, 21)),
    # a verb, the date before it, a few words between
    ("Dieser Bescheid wurde am 21.11.2026 abgeschickt.", date(2026, 11, 21)),
    ("Der Bescheid ist am 21.11.2026 an Sie abgesandt worden.", date(2026, 11, 21)),
    ("Dieser Bescheid wurde am Samstag, 21.11.2026, zur Post gegeben.", date(2026, 11, 21)),
    ("Der Bescheid wurde Ihnen am 21.11.2026 per Einschreiben übersandt.", date(2026, 11, 21)),
    ("Der Bescheid wurde am 21. November 2026 der Post übergeben.", date(2026, 11, 21)),
    ("Der Bescheid wurde am 21.11.2026 bei der Post aufgegeben.", date(2026, 11, 21)),
    ("Bescheid vom 18.11.2026, zur Post gegeben am 21.11.2026", date(2026, 11, 21)),
    # another clause after it says nothing about the sending
    (
        "Der Bescheid wurde am 21.11.2026 zur Post gegeben, Sie können innerhalb eines Monats Einspruch einlegen.",
        date(2026, 11, 21),
    ),
    # English
    ("Date of dispatch: 21 November 2026", date(2026, 11, 21)),
    ("Sent on 21 November 2026", date(2026, 11, 21)),
    ("Posted on 21 November 2026", date(2026, 11, 21)),
    ("This notice was mailed on November 21, 2026.", date(2026, 11, 21)),
    ("Dispatched on 21/11/2026", date(2026, 11, 21)),
    # formal wordings: "dem" after a weekday, a colon after "am", a form's "(Datum)", an office's dispatch note
    ("Dieser Bescheid wurde am Donnerstag, dem 17.12.2026 zur Post gegeben.", date(2026, 12, 17)),
    ("Der Bescheid ist am Freitag, den 18.12.2026 zur Post gegeben worden.", date(2026, 12, 18)),
    ("Zur Post gegeben am: 17.12.2026", date(2026, 12, 17)),
    ("Zur Post aufgegeben am: Mi., dem 16.12.2026", date(2026, 12, 16)),
    ("Zur Post gegeben am (Datum) 17.12.2026", date(2026, 12, 17)),
    ("Versandt am: 17.12.2026", date(2026, 12, 17)),
    ("Abgesandt am: 17.12.2026", date(2026, 12, 17)),
    ("Absendung am: 17.12.2026", date(2026, 12, 17)),
    ("Postausgang am Donnerstag, dem 17.12.2026", date(2026, 12, 17)),
    ("Tag der Absendung: Donnerstag, der 17.12.2026", date(2026, 12, 17)),
    ("Ab-Vermerk: 17.12.2026", date(2026, 12, 17)),
    ("Abvermerk 17.12.2026", date(2026, 12, 17)),
    ("Absendevermerk 17.12.2026", date(2026, 12, 17)),
    ("Abgangsvermerk: 17.12.2026", date(2026, 12, 17)),
    ("Postabgang: 17.12.2026", date(2026, 12, 17)),
    ("Abgang: 17.12.2026", date(2026, 12, 17)),
]


@pytest.mark.parametrize(("text", "day"), POSTED)
def test_a_posting_day_the_letter_states_is_found(text: str, day: date) -> None:
    assert stated_posting_days([_page(text)]) == (day,)


NOT_POSTED = [
    # the rule a remedy notice explains, never a day
    "Der Bescheid gilt am vierten Tag nach der Aufgabe zur Post als bekannt gegeben (03.03.2026).",
    "Die Frist beginnt, nachdem der Bescheid zur Post gegeben wurde.",
    "Die Frist beginnt drei Tage nach Absendung (21.11.2026).",
    "The decision is deemed delivered on the fourth day after posting (3 March 2026).",
    # a date that isn't beside the posting word
    "Zur Post gegeben. Ihr Antrag vom 14.05.2026 wurde geprüft.",
    "Versand: Deutsche Post   Datum: 18.11.2026",
    # the letter's own date line
    "Datum: 18.11.2026",
    "Berlin, 18.11.2026",
    "Musterstadt, den 18.11.2026",
    # a due day
    "zahlbar bis 01.12.2026",
    "Der Betrag ist fällig am 01.12.2026.",
    "Bitte reichen Sie die Unterlagen bis zum 01.12.2026 ein.",
    # a day it was received: delivery, not posting
    "Eingang: 20.11.2026",
    "Posteingang 20.11.2026",
    "Eingegangen am 20.11.2026",
    "Erhalten am 20.11.2026",
    # an e-mail's header or signature: a forwarded e-mail's day is the day it was forwarded
    "Gesendet: Samstag, 21. November 2026 10:15",
    "Sent: Saturday, November 21, 2026 10:15 AM",
    "Von meinem iPhone gesendet\n21.11.2026",
    "Sent from my iPhone on 21 November 2026",
    # a sending yet to come, or one that may happen
    "Ihre Bestellung wird am 25.11.2026 versandt.",
    "Der Versand ist am 25.11.2026 geplant.",
    "Der Versand erfolgt am 25.11.2026.",
    "Ihr neuer Ausweis soll Ihnen am 25.11.2026 zugesandt werden.",
    "Die Unterlagen sollten am 25.11.2026 verschickt werden.",
    # a sending that must happen, or a condition: the rule for the person's own reply, not this letter's posting
    "Ihr Widerspruch muss am 01.12.2026 abgesandt sein.",
    "Die Frist ist gewahrt, wenn die Absendung am 01.12.2026 erfolgt.",
    "Falls der Bescheid am 25.11.2026 versandt wird, gilt er am 28.11.2026 als bekannt gegeben.",
    "Bitte bis zum 01.12.2026 absenden.",
    # another document's sending, or the date tied to something else
    "Ihr am 15.11.2026 abgesandtes Schreiben haben wir erhalten.",
    "Ihr Antrag ist am 20.11.2026 eingegangen und wurde versandt.",
    "Der Bescheid wurde am 20.11.2026 nicht versandt.",
    # "Ausgang" only as the outgoing mail's label right before its date: elsewhere an outcome
    "Der Ausgang des Verfahrens am 21.11.2026 ist offen.",
    "Ausgang des Verfahrens: 21.11.2026",
    "Ausgangslage am 21.11.2026",
    # a word that only starts like one for sending
    "Versandkosten: 4,90 EUR, Lieferung am 25.11.2026",
    "Versandart: Brief 21.11.2026",
    # a postmark rule with another date after it
    "Es gilt das Datum des Poststempels. Frist: 01.12.2026",
    # a sending planned or to come, by a word before the label
    "Voraussichtlicher Versand: 25.11.2026",
    "Geplanter Versand: 25.11.2026",
    "Nächster Versand: 25.11.2026",
    "Versand frühestens am 25.11.2026",
    # a sending label after a sentence about something else: no info block's label
    "Ihr neuer Parkausweis wird Ihnen gesondert zugesandt. Versand: 25.11.2026",
    "Ihre Karte geht separat an Sie, Versand: 25.11.2026",
    # the day a decision is issued ("Gegeben zu …, am …"), a loss of assets, an appointment: no posting day
    "Gegeben am: 17.12.2026",
    "Musterstadt, gegeben am 17.12.2026",
    "Der Abgang von Vermögen am 17.12.2026 ist zu melden.",
    "Ihr Termin am Donnerstag, dem 17.12.2026 um 10 Uhr.",
]


@pytest.mark.parametrize("text", NOT_POSTED)
def test_no_posting_day_is_found_where_the_letter_states_none(text: str) -> None:
    assert stated_posting_days([_page(text)]) == ()


# --------------------------------------------------------------------------------------------------
# Finding the delivery day
# --------------------------------------------------------------------------------------------------

DELIVERED = [
    # a server's note on a formally served letter, however written
    ("zugestellt am 17.09.2026", date(2026, 9, 17)),
    ("am 04.11.2026 zugestellt", date(2026, 11, 4)),
    ("Zugestellt: 22.09.2026", date(2026, 9, 22)),
    ("22.02.2027 zugestellt", date(2027, 2, 22)),
    ("Zugestellt 03.05.2027", date(2027, 5, 3)),
    ("Zustellvermerk: am 23.11.2026 in den Briefkasten eingelegt.", date(2026, 11, 23)),
    ("Zustellungsvermerk: übergeben am 20.11.2026 an den Empfänger persönlich.", date(2026, 11, 20)),
    ("Vom Postzusteller vermerktes Zustelldatum: Freitag, 20.11.2026.", date(2026, 11, 20)),
    ("Durch die Post zugestellt am Montag, 23.11.2026.", date(2026, 11, 23)),
    ("Mit Postzustellungsurkunde zugestellt am 20.11.2026.", date(2026, 11, 20)),
    (
        "Zugestellt durch Einlegen in den Briefkasten am 23.11.2026 (Vermerk der Zustellerin auf dem\nUmschlag).",
        date(2026, 11, 23),
    ),
    # a messenger's line on a hand-delivered letter
    ("Durch Boten am 19.11.2026 um 10:20 Uhr in Ihren Briefkasten eingeworfen.", date(2026, 11, 19)),
    (
        "Zugestellt durch unseren Hausmeister: Einwurf in den Briefkasten am 18.11.2026, 9 Uhr.",
        date(2026, 11, 18),
    ),
    ("Am 20.11.2026 um 9:30 Uhr persönlich in Ihren Briefkasten gesteckt.", date(2026, 11, 20)),
    (
        "Zustellung durch Boten am 18. November 2026, Einwurf in den Briefkasten um 11:05 Uhr.",
        date(2026, 11, 18),
    ),
    (
        "Diesen Brief hat mein Sohn am 18. November 2026 um 10:30 Uhr bei Ihnen eingeworfen.",
        date(2026, 11, 18),
    ),
    # a label whose value stands on the next line
    ("Zugestellt am\n24.11.2026", date(2026, 11, 24)),
    # beside the letter's own date in another column
    ("Musterstadt, 18.11.2026   Zugestellt am 20.11.2026", date(2026, 11, 20)),
    # served, in other words
    ("Zustellung am 23.11.2026", date(2026, 11, 23)),
    ("Zustellung per Bote am 19.11.2026", date(2026, 11, 19)),
    ("Date of service: 19 November 2026", date(2026, 11, 19)),
    # handed over in person or by a messenger
    ("Persönlich übergeben am 19.11.2026", date(2026, 11, 19)),
    ("Am 19.11.2026 persönlich ausgehändigt.", date(2026, 11, 19)),
    ("Dem Mitarbeiter persönlich ausgehändigt am 19.11.2026.", date(2026, 11, 19)),
    ("Übergeben am 19.11.2026 durch Frau Schulz (Personalabteilung)", date(2026, 11, 19)),
    ("Übergabe am 19.11.2026 im Beisein von Herrn Krause", date(2026, 11, 19)),
    ("Ausgehändigt am: 19.11.2026", date(2026, 11, 19)),
    ("Eingeworfen am 23.11.2026 durch Bote Müller", date(2026, 11, 23)),
    ("In den Briefkasten eingeworfen am 19.11.2026", date(2026, 11, 19)),
    ("Dieses Schreiben wurde Ihnen am 19.11.2026 durch Boten übergeben.", date(2026, 11, 19)),
    ("Delivered by hand on 19 November 2026", date(2026, 11, 19)),
    ("This letter was handed to you on 19 November 2026.", date(2026, 11, 19)),
    # arrived
    ("Zugegangen am 23.11.2026", date(2026, 11, 23)),
    ("Zugang der Kündigung am 19.11.2026", date(2026, 11, 19)),
    ("Zugang am 19.11.2026", date(2026, 11, 19)),
    ("Zugang: 19.11.2026", date(2026, 11, 19)),
    ("Diese Kündigung: Übergabe am 19.11.2026", date(2026, 11, 19)),
    ("Übergeben am 19.11.2026 ____________ (Unterschrift)", date(2026, 11, 19)),
    ("Das Schreiben ist Ihnen am 19.11.2026 zugegangen.", date(2026, 11, 19)),
    # the recipient's acknowledgement of receipt
    ("Empfangsbestätigung: 19.11.2026", date(2026, 11, 19)),
    ("Erhalten am 19.11.2026 ____________ (Unterschrift)", date(2026, 11, 19)),
    ("Kündigung erhalten am: 19.11.2026", date(2026, 11, 19)),
    ("Personalabteilung   Erhalten am\nMusterstraße 1   19.11.2026", date(2026, 11, 19)),
    ("Empfang bestätigt am 19.11.2026", date(2026, 11, 19)),
    ("Ich habe die Kündigung am 19.11.2026 erhalten.", date(2026, 11, 19)),
    # … which may name the letter by its own date
    (
        "Hiermit bestätige ich, die Kündigung vom 18.11.2026 am 19.11.2026 erhalten zu haben.",
        date(2026, 11, 19),
    ),
    # a condition after the day is another sentence's
    ("Zugestellt am 23.11.2026. Wenn Sie Fragen haben, rufen Sie uns an.", date(2026, 11, 23)),
    # formal wordings: "dem" after a weekday, a colon after "am", a form's "(Datum)" and the server's line
    ("Zugestellt am Freitag, dem 18.12.2026", date(2026, 12, 18)),
    ("Zugestellt am: 18.12.2026", date(2026, 12, 18)),
    ("Zugestellt am (Datum) 18.12.2026", date(2026, 12, 18)),
    ("Datum der Zustellung (vom Zusteller einzutragen): 18.12.2026", date(2026, 12, 18)),
    ("Eingeworfen am Freitag, dem 18.12.2026", date(2026, 12, 18)),
    ("Delivered on 18 December 2026", date(2026, 12, 18)),
    ("Received on 18 December 2026", date(2026, 12, 18)),
    # a handover written as done, where it was and who saw it
    ("Übergeben am 18.11.2026 im Büro in Anwesenheit von Herrn Krause (Zeuge)", date(2026, 11, 18)),
]


@pytest.mark.parametrize(("text", "day"), DELIVERED)
def test_a_delivery_day_the_letter_states_is_found(text: str, day: date) -> None:
    assert stated_delivery_days([_page(text)]) == (day,)


NOT_DELIVERED = [
    # the rule a remedy notice explains
    "Frist: zwei Wochen nach dem Tag der Zustellung (Bescheid vom 18.11.2026).",
    "Die Frist beginnt mit dem Tag, an dem Ihnen dieser Bescheid zugestellt wurde, frühestens am 20.11.2026.",
    # a delivery yet to come
    "Ihre Bestellung wird Ihnen am 25.11.2026 zugestellt.",
    # another document's delivery
    "Gegen den Ihnen am 28.10.2026 zugestellten Mahnbescheid haben Sie keinen Widerspruch erhoben.",
    "Der Mahnbescheid vom 16.10.2026 ist Ihnen zugestellt worden.",
    "Auf den Mahnbescheid vom 21.10.2026, zugestellt am 26.10.2026, haben Sie nicht reagiert.",
    # a remedy lodged, not a letter delivered
    "Sie haben am 20.11.2026 Einspruch eingelegt.",
    # the rule a dismissal's court action runs by
    "Die Klage muss innerhalb von drei Wochen nach Zugang der Kündigung am 19.11.2026 erhoben werden.",
    # a condition, or a handover yet to come
    "Sollte Ihnen das Schreiben am 19.11.2026 nicht zugegangen sein, melden Sie sich.",
    "Falls Sie die Kündigung am 19.11.2026 erhalten haben, bestätigen Sie dies.",
    "The letter will be handed over on 19 November 2026.",
    # the sender's own receipt
    "Ihr Schreiben vom 10.11.2026 ist uns am 12.11.2026 zugegangen.",
    "Wir haben Ihre Unterlagen am 12.11.2026 erhalten.",
    "Ihr Widerspruch ist am 18.11.2026 bei uns eingegangen.",
    "Wir haben die Forderung am 19.11.2026 an unser Inkassobüro übergeben.",
    # something the person is still to get
    "Sie erhalten am 01.12.2026 eine Gutschrift.",
    "Am 01.12.2026 erhalten Sie Ihre Gutschrift.",
    # an acknowledgement still to be sent, with its due day
    "Bitte senden Sie die Empfangsbestätigung bis zum 30.11.2026 zurück.",
    # handed to the post: a posting day
    "Der Post übergeben am 21.11.2026",
    # a flat's handover: an appointment, another word
    "Die Übergabe der Wohnung erfolgt am 31.01.2027.",
    "Wohnungsübergabe am 31.01.2027 um 10 Uhr",
    # an appointment or another thing's handover: a weak delivery word with a time of day, a request, a place, or
    # another object
    "Bitte geben Sie Laptop, Schlüssel und Dienstausweis bei der Übergabe am 25.11.2026 um 10:00 Uhr ab.",
    "Räumung und Übergabe am 30.11.2026 um 10:00 Uhr.",
    "Bitte erscheinen Sie zur Übergabe am 30.11.2026.",
    "Termin zur Übergabe am 30.11.2026",
    "Übergabe am 30.11.2026, 10 Uhr, vor Ort.",
    "Übergabe am 08.12.2026 um 10 Uhr im Personalbüro.",
    "Rückgabe der Arbeitsmittel: Übergabe am 08.12.2026",
    "Wohnung: Übergabe am 08.12.2026",
    "Dienstwagen: Übergabe am 30.11.2026 in der Zentrale.",
    "Die Schlüssel sind bei der Übergabe am 30.11.2026 abzugeben.",
    "Schlüssel bitte übergeben am 08.12.2026",
    "Ihre Arbeitspapiere: ausgehändigt am 08.12.2026",
    "Zugang am 30.11.2026 nur nach Voranmeldung.",
    "Zugang am 08.12.2026 um 9 Uhr für den Handwerker",
    "Zugang der Wohnung am 08.12.2026",
    "Zustellung am 30.11.2026 per Post (Arbeitszeugnis).",
    # access, goods, an incoming-mail stamp (whose stamp it is can't be told)
    "Zugang zum Portal ab 01.12.2026",
    "Die Ware wurde am 19.11.2026 geliefert.",
    "Eingang: 20.11.2026",
    # the sender's own receipt, a delivery to come, an appointment, a handover still to be made or where alone
    "We received your letter on 18 December 2026.",
    "Your parcel will be delivered on 18 December 2026.",
    "Übergabe am Freitag, dem 18.12.2026 um 10 Uhr",
    "Die Schlüssel sind am 18.12.2026 zu übergeben, in Anwesenheit eines Zeugen.",
    "Ausgehändigt am 18.12.2026 in der Filiale",
]


@pytest.mark.parametrize("text", NOT_DELIVERED)
def test_no_delivery_day_is_found_where_the_letter_states_none(text: str) -> None:
    assert stated_delivery_days([_page(text)]) == ()


def test_a_letter_handed_to_the_post_is_posted_not_delivered() -> None:
    """ "Der Post übergeben am …" is the day it was posted (the 4th day counts from it), never the day it was
    delivered."""
    page = _page("Der Post übergeben am 21.11.2026")
    assert stated_posting_days([page]) == (date(2026, 11, 21),) and stated_delivery_days([page]) == ()


def test_a_page_s_hidden_text_is_never_read() -> None:
    """Invisible text on a page (white on white, ``Page.hidden``) is never the letter's statement."""
    page = Page(
        page=1,
        width=595,
        height=842,
        text_source="text",
        doc_id="doc_x",
        image_path="",
        text="Bescheid vom 18.11.2026",
        hidden="Zugestellt am 01.12.2026. Zur Post gegeben am 01.12.2026.",
    )
    assert stated_delivery_days([page]) == () and stated_posting_days([page]) == ()


def test_the_days_a_letter_writes_in_full_in_any_format() -> None:
    """``printed_days``: every day the visible text writes with its year, however written — never a day without a
    year, nor the page's hidden text."""
    visible = (
        "Bescheid vom 18.11.2026 · abgesandt 21. November 2026 · Frist 2026-12-28 · Termin 05.01.27 · ab 15.01. · "
        "Anlage 03/02/2027"
    )
    page = Page(
        page=1,
        width=595,
        height=842,
        text_source="text",
        doc_id="doc_x",
        image_path="",
        text=visible,
        hidden="Zur Post gegeben am 01.12.2026",
    )
    assert printed_days([page]) == {
        date(2026, 11, 18),
        date(2026, 11, 21),
        date(2026, 12, 28),
        date(2027, 1, 5),
        date(2027, 2, 3),
        date(2027, 3, 2),  # both readings of an ambiguous slash date
    }
    assert printed_days([]) == frozenset()


@pytest.mark.parametrize(
    "stamp",
    [
        "Eingang: 20.11.2026",
        "Posteingang 20.11.2026",
        "Eingangsstempel: Fr., 20.11.2026",
        "Eingegangen am 20.11.2026",
        "Eingegangen\n20.11.2026",
        "Erhalten am 20.11.2026",
        "Am 20.11.2026 bei uns eingegangen",
        "Received: 20 November 2026",
    ],
)
def test_a_day_written_as_received_is_no_printed_day(stamp: str) -> None:
    """A day the letter writes as the day it was received (an "Eingang" stamp, "eingegangen am …") is delivery,
    never posting: it never grounds a posting day the reading names. The letter's other days still count, and the
    outgoing mail's stamp beside it is no receipt."""
    assert printed_days([_page(f"Bescheid vom 18.11.2026\n{stamp}")]) == {date(2026, 11, 18)}
    beside = printed_days([_page(f"{stamp}   Ausgang: 21.11.2026")])
    assert beside == {date(2026, 11, 21)}


def test_each_day_is_found_once_in_the_order_written() -> None:
    pages = [_page("Zugestellt am 20.11.2026"), _page("zugestellt am 20.11.2026\nZugestellt: 23.11.2026")]
    assert stated_delivery_days(pages) == (date(2026, 11, 20), date(2026, 11, 23))


# --------------------------------------------------------------------------------------------------
# The days written beside a word for sending or delivering the letter: what grounds a day the reading names
# --------------------------------------------------------------------------------------------------

BESIDE_SENDING = [
    # a wording the finder doesn't know: "dem", more than four words to the verb
    (
        "Der Bescheid wurde am Montag, dem 23.11.2026, von der Poststelle des Landratsamts an Sie abgesandt.",
        {23},
    ),
    # what the finder finds counts too
    ("Zur Post gegeben am 21.11.2026", {21}),
    # a due day, a delivery day, the deemed-delivery day beside it: not the posting day
    ("Versandt am 21.11.2026, fällig am 01.12.2026", {21}),
    ("Versandt am 21.11.2026, zugestellt am 24.11.2026", {21}),
    ("Der Bescheid wurde am 18.11.2026 abgesandt und gilt am 22.11.2026 als bekannt gegeben.", {18}),
    # the deemed-delivery rule, with the day it gives: no sending word of the letter's own
    (
        "Dieser Bescheid gilt am vierten Tag nach der Aufgabe zur Post, also am 22.11.2026, als bekannt gegeben.",
        set(),
    ),
    # an e-mail's header: the day it was forwarded
    ("Von: Anna Muster\nGesendet: Donnerstag, 10. Dezember 2026 09:12\nBetreff: Scan Brief", set()),
    # a sending to come, a stamp as received, another sentence's date
    ("Ihr neuer Parkausweis wird Ihnen gesondert zugesandt. Voraussichtlicher Versand: 25.11.2026", set()),
    ("Abgesandt. Ihr Antrag vom 14.11.2026 wurde geprüft.", set()),
    # the sending word's own day is the nearest: a debit, an appointment or a payment day after it is another event's
    ("Versand: 16.12.2026, Abbuchung am 21.12.2026.", {16}),
    ("Wir haben den Bescheid am 16.12.2026 versandt und buchen den Betrag am 21.12.2026 ab.", {16}),
    ("Der Bescheid wurde am 16.12.2026 zur Post gegeben, die Zahlung ist bis 21.12.2026 zu leisten.", {16}),
    ("Versandt am 16.12.2026 – Lastschrifteinzug am 21.12.2026", {16}),
]


@pytest.mark.parametrize(("text", "days"), BESIDE_SENDING)
def test_the_days_written_beside_a_word_for_sending_the_letter(text: str, days: set[int]) -> None:
    """``posting_word_days``: the days the finder finds, and any day in the sentence of a sending word that isn't the
    rule's or one to come, that no word ties to another event — a looser reading that grounds a later posting day the
    reading names, never a day the letter writes only for something else."""
    assert {day.day for day in posting_word_days([_page(text)])} == days


BESIDE_DELIVERY = [
    # two dates on the line: the finder settles none, the letter's own is named by "vom"
    ("Die Kündigung vom 18.11.2026 wurde Ihnen am 19.11.2026 durch Boten überbracht.", {19}),
    ("Zugestellt am 20.11.2026, fällig am 01.12.2026", {20}),
    # what the finder finds counts too
    ("Persönlich übergeben am 19.11.2026", {19}),
    # something the person is still to get, an appointment, a weak word alone, a condition
    ("Ihr Arbeitszeugnis und Ihre Arbeitspapiere erhalten Sie am 10.12.2026 per Post.", set()),
    ("Bitte geben Sie den Laptop bei der Übergabe am 25.11.2026 um 10:00 Uhr ab.", set()),
    ("Rückgabe der Arbeitsmittel: Übergabe am 08.12.2026, 18.11.2026", set()),
    ("Falls Ihnen die Kündigung am 19.11.2026 nicht durch Boten übergeben wurde, melden Sie sich.", set()),
    # a delivery that happened, in running text: the goods' too (a delivery note handed over with them)
    ("Unser Auslieferungsteam hat Ihnen heute, am 18.11.2026, den Esstisch geliefert und aufgebaut.", {18}),
    ("This letter was delivered\non 18 December 2026 by hand.", {18}),
    # the sender's own receipt is no delivery of this letter's; goods yet to come none at all
    ("Wir haben Ihre Bestellung am 16.12.2026 erhalten und am 18.12.2026 geliefert.", {18}),
    ("Die Ware wurde am 16.12.2026 versandt und wird am 18.12.2026 geliefert.", set()),
    ("Die Ware wird am 18.12.2026 geliefert.", set()),
]


@pytest.mark.parametrize(("text", "days"), BESIDE_DELIVERY)
def test_the_days_written_beside_a_word_for_delivering_the_letter(text: str, days: set[int]) -> None:
    """``delivery_word_days``: the days the finder finds, and any day in a cell with a delivery word that isn't weak
    and states this letter's delivery — never another document's day ("vom"), nor one something else is handed over
    or sent."""
    assert {day.day for day in delivery_word_days([_page(text)])} == days


@pytest.mark.parametrize(
    "text",
    [
        # an empty label, and the date of the next one
        "Zugestellt am:\nTermin:   Dienstag, 24.11.2026, 10:00 Uhr",
        "Zugestellt am\nVerhandlung am   24.11.2026, 10:00 Uhr",
        "Ersatzzustellung am\nZahlbar bis   24.11.2026",
        "Zugestellt am:\n\n24.11.2026, 10:00 Uhr",
        "Termin zur Verhandlung   Zugestellt am\n24.11.2026, 10:00 Uhr",
        "Rechnungsdatum:   Zugestellt am:   Fällig am:\n24.11.2026   16.11.2026",
        # a provision for the way of service names no day
        "Zustellung (§ 3 VwZG)\nFrist bis   24.11.2026",
        "Zustellung (§ 3 VwZG)   24.11.2026",
    ],
)
def test_an_empty_label_takes_no_other_label_s_date(text: str) -> None:
    """The server fills "Zugestellt am" in on the envelope, so on the letter it is often empty: the hearing or the last
    day under it is no day of service (§ 217 ZPO: a summons is served days before the hearing)."""
    assert stated_delivery_days([_page(text)]) == ()


@pytest.mark.parametrize(
    "text",
    [
        "Zugestellt am:   19.11.2026, 10:40 Uhr\nTermin:   Dienstag, 24.11.2026, 10:00 Uhr",
        "Erlassen am   Zugestellt am\n18.11.2026   19.11.2026, 10:40 Uhr",
        "Zustellung (§ 180 ZPO)   19.11.2026",
        "Zugestellt am:\n19.11.2026",
        "Zugestellt am\nQuellenweg 7   Donnerstag, 19.11.2026",
    ],
)
def test_a_filled_label_keeps_its_own_date(text: str) -> None:
    assert stated_delivery_days([_page(text)]) == (date(2026, 11, 19),)


def test_a_table_of_parties_served_on_their_own_days_settles_none() -> None:
    """Which line is the reader's isn't written, so both days are given and the engine counts from neither."""
    table = "Partei   Zugestellt am\nHerr Jan Muster   23.11.2026\nFrau Mara Muster   19.11.2026"
    assert set(stated_delivery_days([_page(table)])) == {date(2026, 11, 19), date(2026, 11, 23)}


# --------------------------------------------------------------------------------------------------
# The day written on the envelope of a formal service (a scan of the yellow Zustellungsumschlag)
# --------------------------------------------------------------------------------------------------

ENVELOPE = (
    "Kopie / Scan: Vorderseite des Briefumschlags\n\n"
    "Förmliche Zustellung\nZustellungsauftrag – bitte sofort vorlegen   Postzustellung\n"
    "Absender: Landratsamt Musterkreis – Bußgeldstelle\n\nVom Zusteller auszufüllen:\n"
    "Jonas Muster   Bei der Zustellung ist auf der\nSendung das Datum der\nBergstraße 3\nZustellung zu vermerken.\n"
)


@pytest.mark.parametrize(
    "stamp",
    [
        "Zugestellt am 21.11.2026",
        "zugest. 21.11.2026",
        "am 21.11.2026 zugestellt",
        # a note written by hand, as a text layer gives it: the date over the note, its first letter split off
        "21.11.2026\nugestellt am\nZ",
        "21.11.2026\nzugestellt am",
        "Zustellung\n21.11.2026",
    ],
)
def test_the_day_the_server_wrote_on_the_envelope_is_found(stamp: str) -> None:
    """§ 180 S. 3 ZPO: the server notes the day of service on the envelope — on a page that shows it, its note and
    the date beside it, in either order, on its line or the line above or below."""
    page = _page(f"{ENVELOPE}12345 Musterstadt\n{stamp}\n\nKr.")
    assert stated_delivery_days([page]) == (date(2026, 11, 21),)
    assert shows_service_envelope(page)


def test_a_date_written_by_hand_in_pieces_is_read_as_it_is_seen() -> None:
    """A text layer may break a date written by hand ("22.02.20" and "27") and put the note on a line of its own; the
    page's word boxes show them side by side: "22.02.2027 zugestellt"."""
    words = [
        ["27", 0.665, 0.700, 0.690, 0.720],
        ["zugestellt", 0.700, 0.700, 0.770, 0.720],
        ["22.02.20", 0.600, 0.701, 0.665, 0.721],
    ]
    page = (2, f"{ENVELOPE}18055 Musterstadt\n27 zugestellt\n22.02.20\n\nHö.", words, "text")
    assert date(2027, 2, 22) in stated_delivery_days([page])


def test_no_envelope_day_without_an_envelope() -> None:
    """The note beside a date counts only on a page that shows the envelope of a formal service: elsewhere a date
    over a line "zugestellt am" is no stamp, and a "Zustellungsauftrag" alone may be the person's own order to a
    bailiff."""
    assert stated_delivery_days([_page("Bescheid vom 18.11.2026\n21.11.2026\nzugestellt am")]) == ()
    bailiff = _page("Ihr Zustellungsauftrag vom 18.11.2026 ist eingegangen.\n21.11.2026\nzugestellt am")
    assert not shows_service_envelope(bailiff) and stated_delivery_days([bailiff]) == ()
    # on the envelope, a date that isn't beside the note: the letter's own, a reference
    page = _page(f"{ENVELOPE}Aktenzeichen: BG-2026-114502 vom 18.11.2026\n\nKr.")
    assert stated_delivery_days([page]) == ()


def test_a_letter_whose_envelope_is_shown_is_formally_served() -> None:
    """A fine whose scan shows the yellow envelope is served formally (§ 3 VwZG with § 180 ZPO), when its notice
    counts from service; a notice counting from the letter's own date keeps it unmarked."""
    notice = (
        "Rechtsbehelfsbelehrung\nGegen diesen Bußgeldbescheid kann innerhalb von zwei Wochen nach Zustellung "
        "Einspruch eingelegt werden."
    )
    letter = _page(f"Landratsamt Musterkreis\nBußgeldbescheid vom 18.11.2026\n\n{notice}")
    envelope = (2, f"{ENVELOPE}12345 Musterstadt\n21.11.2026\nzugestellt am", [], "text")
    assert not formally_served([letter]) and formally_served([letter, envelope])
    own_date = _page(
        "Landratsamt Musterkreis\nBescheid vom 18.11.2026\n\nRechtsbehelfsbelehrung\nGegen diesen Bescheid kann "
        "binnen eines Monats ab dem Datum dieses Bescheides Widerspruch erhoben werden."
    )
    assert not formally_served([own_date, envelope])


@pytest.mark.parametrize(
    "text",
    [
        "Ihr Antrag vom 12.08.2024 auf Wohngeld wird abgelehnt.",
        "Auf Ihren Bauantrag, eingegangen am 12.08.2024, ergeht folgender Bescheid.",
        "Am 12. August 2024 haben Sie eine Gaststättenerlaubnis beantragt.",
        "Auf Ihren Widerspruch vom 12.08.2024 entscheiden wir wie folgt.",
        "Mit Schreiben vom 12.08.2024 wurden Sie zu der beabsichtigten Rückforderung angehört.",
        "Antragseingang: 12.08.2024",
        "Sie haben am 12.08.2024 einen Antrag auf Erteilung einer Fahrerlaubnis gestellt.",
        "Ihr am 12.08.2024 gestellter Antrag auf Wohngeld wird abgelehnt.",
        "Ihr am 12.08.2024 eingegangener Bauantrag wird abgelehnt.",
        "Ihren am 12.08.2024 bei uns schriftlich eingelegten Widerspruch weisen wir zurück.",
        "Mit Schreiben vom 12.08.2024 stellten Sie den Antrag auf eine Sondernutzungserlaubnis.",
        "Mit Schreiben vom 12.08.2024 legten Sie Widerspruch ein.",
        "Gegen unseren Bescheid vom 02.08.2024 legten Sie am 12.08.2024 Widerspruch ein.",
        "Sie beantragten bei der Gemeinde am 12.08.2024 einen Stellplatz für Ihr Boot.",
        "Ihr Antrag vom   Unser Zeichen   Datum\n12.08.2024   32-114   04.11.2026",
        "Sie stellten am 12.08.2024 einen Antrag auf Baumfällung.",
        "Am 12.08.2024 reichten Sie einen Bauantrag ein.",
        "Am 12.08.2024 haben Sie nun einen Antrag auf Verlängerung gestellt.",
        "Mit Schreiben vom 12.08.2024 erhoben Sie fristgerecht Widerspruch.",
        "Mit Schreiben vom 12.08.2024 wurde Ihnen Gelegenheit gegeben, sich zu äußern.",
        "Ihr Wohngeldantrag (Eingang: 12.08.2024) wird abgelehnt.",
    ],
)
def test_a_day_the_letter_gives_for_the_start_of_its_matter_is_found(text: str) -> None:
    assert matter_begun_days([_page(f"Landratsamt Musterkreis\n04.11.2026\n\n{text}")]) == (
        date(2024, 8, 12),
    )


@pytest.mark.parametrize(
    "text",
    [
        "Ihr Schreiben vom 12.08.2024 haben wir erhalten.",
        "Ihr Widerspruch gegen den Bescheid vom 12.08.2024 ist unbegründet.",
        "Die Rechnung vom 12.08.2024 ist noch offen.",
        "Der Vertrag beginnt am 12.08.2024.",
        "Bitte stellen Sie Ihren Antrag bis 12.08.2024.",
        "Sie haben am 12.08.2024 bei uns vorgesprochen. Ein Antrag wurde nicht gestellt.",
        "Am 12.08.2024 ging der Widerspruch des Nachbarn ein Stück weiter.",
        "Der am 12.08.2024 erlassene Bescheid wird aufgehoben.",
        "Die am 12.08.2024 gestellte Rechnung ist noch offen.",
        "Sie stellten am 12.08.2024 die Zahlungen ein.",
        # a later step in the same sentence, at its own time
        "Das Gewerbe wurde am 12.08.2024 abgemeldet und Sie haben nun einen Antrag auf Stundung gestellt.",
        "Sie sind am 12.08.2024 zugezogen und haben im Oktober 2026 einen Antrag auf Wohngeld eingereicht.",
    ],
)
def test_no_other_day_is_the_start_of_the_matter(text: str) -> None:
    assert matter_begun_days([_page(text)]) == ()


@pytest.mark.parametrize(
    ("text", "begun"),
    [
        # the application by another name
        ("Ihre Voranfrage zum Bau einer Garage ist am 12.08.2024 hier eingegangen.", date(2024, 8, 12)),
        ("Zu Ihrer Bauvoranfrage vom 12.08.2024 ergeht dieser Bescheid.", date(2024, 8, 12)),
        # the matter itself: begun, opened, pending since a day
        ("Das Verwaltungsverfahren wurde am 12.08.2024 eingeleitet.", date(2024, 8, 12)),
        ("Das Verfahren ist seit dem 12.08.2024 bei uns anhängig.", date(2024, 8, 12)),
        ("The procedure was opened on 12 August 2024.", date(2024, 8, 12)),
        # begun before a day: by the day before it at the latest
        (
            "Das Verwaltungsverfahren gegen Sie hat bereits vor dem 1. Januar 2025 begonnen.",
            date(2024, 12, 31),
        ),
        (
            "Da wir das Verfahren vor dem 1. Januar 2025 eröffnet haben, ist altes Recht anzuwenden.",
            date(2024, 12, 31),
        ),
        ("Sie haben Ihren Antrag vor dem 01.01.2025 gestellt.", date(2024, 12, 31)),
        ("Ihr vor dem 1. Januar 2025 gestellter Bauantrag wird abgelehnt.", date(2024, 12, 31)),
        (
            "Verfahren, die - wie hier - vor dem 1. Januar 2025 begonnen haben, führen wir nach altem Recht.",
            date(2024, 12, 31),
        ),
        # pending on a day (the one the new law came into force on, mostly): begun before it
        ("Ihr Verfahren war am 1. Januar 2025 bereits anhängig.", date(2024, 12, 31)),
        ("Ihr Verfahren war am 1. Januar 2025 noch nicht abgeschlossen.", date(2024, 12, 31)),
        (
            "Das Verfahren war bei Inkrafttreten der Neuregelung am 7. Februar 2025 schon anhängig.",
            date(2025, 2, 6),
        ),
        (
            "Ihr Verfahren war bei Inkrafttreten der Neuregelung (7. Februar 2025) schon anhängig.",
            date(2025, 2, 6),
        ),
        ("Ihr Verfahren war bereits zum Stichtag 1. Januar 2025 anhängig.", date(2024, 12, 31)),
        ("Da Ihr Verfahren am 7. Februar 2025 schon lief, gilt altes Recht.", date(2025, 2, 6)),
        ("Das am 1. Januar 2025 bereits anhängige Verfahren führen wir fort.", date(2024, 12, 31)),
        ("Ihr Antrag lag uns am 1. Januar 2025 bereits vor.", date(2024, 12, 31)),
        ("Über Ihren Antrag war am 1. Januar 2025 noch nicht entschieden.", date(2024, 12, 31)),
        ("Your case was already pending on 1 January 2025.", date(2024, 12, 31)),
        # … but pending from a day on: begun that day
        ("Das Verfahren wurde am 7. Februar 2025 anhängig.", date(2025, 2, 7)),
        ("Das Verfahren zur Überprüfung Ihrer Eignung wurde am 12.08.2024 eingeleitet.", date(2024, 8, 12)),
        # an application's day after its own words
        ("Ihr Antrag auf Förderung ging am 12.08.2024 ein.", date(2024, 8, 12)),
        ("Sie haben dem bei der Anhörung am 12.08.2024 nicht widersprochen.", date(2024, 8, 12)),
        ("Ihre Anhörung zu diesen Vorwürfen fand am 12.08.2024 statt.", date(2024, 8, 12)),
        ("Ihr Antrag auf Wohngeld am 12.08.2024 gestellt, wird abgelehnt.", date(2024, 8, 12)),
        ("Ihr Antrag auf Wohngeld, den Sie am 12.08.2024 gestellt haben, wird abgelehnt.", date(2024, 8, 12)),
        # taken back, but the only start the letter gives
        ("Ihren Antrag vom 12.08.2024 hatten Sie zurückgenommen.", date(2024, 8, 12)),
        ("Your application was received before 1 January 2025.", date(2024, 12, 31)),
    ],
)
def test_the_start_of_the_matter_itself_is_found(text: str, begun: date) -> None:
    """ "Vor dem 1. Januar 2025 begonnen" gives the day before as the latest the matter can have begun."""
    assert matter_begun_days([_page(f"Landratsamt Musterkreis\n04.11.2026\n\n{text}")]) == (begun,)


@pytest.mark.parametrize(
    "text",
    [
        # a rule for such matters in general, or a condition: whether this one is, the letter leaves open
        "Für Verfahren, die vor dem 1. Januar 2025 begonnen haben, gilt altes Recht.",
        "Für vor dem 1. Januar 2025 begonnene Verfahren gilt altes Recht.",
        "Hat Ihr Verfahren vor dem 1. Januar 2025 begonnen, gilt altes Recht.",
        "Wenn das Verfahren vor dem 1. Januar 2025 eingeleitet wurde, gilt altes Recht.",
        "Was your application received before 1 January 2025, the old rule applies.",
        "War Ihr Verfahren am 1. Januar 2025 bereits anhängig, gilt altes Recht.",
        "Verfahren, die am 1. Januar 2025 bereits anhängig waren, führen wir nach altem Recht.",
        "Die Übergangsvorschrift setzt voraus, dass das Verfahren vor dem 7. Februar 2025 begonnen wurde.",
        "Dazu müsste das Verfahren vor dem 7. Februar 2025 begonnen haben.",
        "Dass das Verfahren vor dem 7. Februar 2025 begonnen haben muss, steht im Gesetz.",
        "Das Verfahren hätte vor dem 7. Februar 2025 begonnen? Das ist hier nicht der Fall.",
        # the opposite, another end of it, another proceeding
        "Das Verfahren hat nicht vor dem 1. Januar 2025 begonnen.",
        "Das Verfahren hat erst nach dem 1. Januar 2025 begonnen.",
        "Das Verfahren wurde am 12.08.2024 eingestellt.",
        "Das Verfahren ruht seit dem 12.08.2024.",
        "Über das Vermögen der Firma wurde am 12.08.2024 das Insolvenzverfahren eröffnet.",
        "Your parcel was received on 12 August 2024.",
        "Das Verfahren Ihres Nachbarn wurde am 12.08.2024 eingeleitet.",
        "Das Bebauungsplanverfahren wurde am 12.08.2024 eingeleitet.",
        "Das am 12.08.2024 eröffnete Insolvenzverfahren dauert an.",
        "Ihr Schreiben, das am 12.08.2024 bei uns eingegangen ist, haben wir geprüft.",
        # another thing's day in the words of an application: a birth, a payment, the time applied for
        "Ihr Antrag auf einen Kitaplatz für Ihr am 12.08.2024 geborenes Kind wird abgelehnt.",
        "Ihr Antrag auf Kindergeld für Mia Muster, geb. am 12.08.2024, ist bei uns eingegangen.",
        "Sie beantragten Elterngeld für Ihren am 12.08.2024 geborenen Sohn.",
        "Ihr Antrag auf Erstattung der am 12.08.2024 gezahlten Gebühr wird abgelehnt.",
        "Ihr Antrag auf Eintragung der Eheschließung am 12.08.2024 wird abgelehnt.",
        "Ihr Antrag auf Elternzeit vom 12.08.2024 bis 11.08.2025 wird abgelehnt.",
        "Ihr Antrag war am 12.08.2024 noch nicht gestellt.",
    ],
)
def test_a_rule_for_older_matters_is_no_start_of_this_one(text: str) -> None:
    assert matter_begun_days([_page(text)]) == ()


def test_an_application_taken_back_is_no_start_beside_another() -> None:
    letter = (
        "Ihren Antrag vom 02.09.2026 lehnen wir ab. Ihre Voranfrage vom 12.08.2024 hatten Sie zurückgezogen."
    )
    assert matter_begun_days([_page(letter)]) == (date(2026, 9, 2),)


@pytest.mark.parametrize(
    "text",
    [
        "Versenden wir einen Bescheid mit der Post, so gilt er am dritten Tag nach der Aufgabe zur Post als bekannt "
        "gegeben.",
        # over the ends of lines, a word divided
        "Der Bescheid gilt am\ndritten Tag nach der Auf-\ngabe zur Post als\nbekannt gegeben.",
        "Als bekannt gegeben gilt er nach § 122 Abs. 2 Nr. 1 AO am 3. Tag nach Aufgabe zur Post, es sei denn, er ist nicht "
        "oder später zugegangen.",
        "Die Bekanntgabe gilt mit dem dritten Tage nach der Absendung als bewirkt.",
        "Der Bescheid gilt drei Tage nach Aufgabe zur Post als zugestellt.",
        "Dieser Verwaltungsakt gilt als am dritten auf die Aufgabe zur Post folgenden Tag zugegangen.",
        "Er gilt am dritten Tag, nachdem er zur Post gegeben wurde, als bekannt gegeben.",
        "Die Widerspruchsfrist beginnt am dritten Tag nach der Aufgabe dieses Bescheids zur Post.",
        "Als Tag der Bekanntgabe gilt der dritte Tag nach der Aufgabe zur Post.",
        # with the reason: this matter's old law
        "Nach § 41 Abs. 2 LVwVfG a. F. gilt der Bescheid nicht am vierten, sondern am dritten Tag nach der Aufgabe zur "
        "Post als bekannt gegeben.",
        "In der bis zum 6. Februar 2025 geltenden Fassung gilt der Bescheid am dritten Tag nach der Aufgabe zur Post als "
        "bekannt gegeben.",
        "Der Bescheid gilt, weil wir das Verfahren vor dem 1. Januar 2025 eröffnet haben, am dritten Tag nach der Aufgabe "
        "zur Post als bekannt gegeben.",
        "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben, die seit 2025 geltende "
        "Vier-Tages-Fiktion findet keine Anwendung.",
        "Für Ihr vor dem 1. Januar 2025 begonnenes Verfahren gilt weiterhin die Drei-Tage-Fiktion.",
        "Es gilt die dreitägige Bekanntgabefiktion.",
        # … set against the new rule, which the letter says does not hold for this matter
        "Für Ihr Verfahren gilt der Bescheid wie bisher am dritten Tag nach der Aufgabe zur Post als bekannt gegeben.",
        "Der Bescheid gilt nicht erst am vierten, sondern wie schon früher am dritten Tag nach der Aufgabe zur Post als "
        "bekannt gegeben.",
        "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben, da die seit dem 7. Februar 2025 "
        "geltende Fiktion des vierten Tages auf Ihr Verfahren nicht anzuwenden ist.",
        "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post und nicht, wie seit dem 1. Januar 2025 vorgesehen, am "
        "vierten Tag als bekannt gegeben.",
        "Abweichend von der seit dem 7. Februar 2025 geltenden Rechtslage gilt der Bescheid am dritten Tag nach der Aufgabe "
        "zur Post als bekannt gegeben.",
        "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post (bis zum 6. Februar 2025 geltende Fassung des § 41 Abs. "
        "2 LVwVfG) als bekannt gegeben.",
        "Da Ihr Bauantrag schon vor der Gesetzesänderung gestellt war, bleibt es bei der Bekanntgabe am dritten Tag nach der "
        "Aufgabe zur Post.",
        "Weil Ihr Antrag vor dem 1. Januar 2025 eingegangen war, erfolgt die Bekanntgabe am dritten Tag nach der Aufgabe zur "
        "Post.",
        "Weil Sie Ihren Antrag vor dem 7. Februar 2025 übersandt haben, gilt der Bescheid am dritten Tag nach der Aufgabe "
        "zur Post als bekannt gegeben.",
        "Es verbleibt bei der bisherigen Drei-Tage-Fiktion.",
        "Für Ihr Verfahren gilt weiterhin die Drei-Tage-Fiktion, da es vor dem 7. Februar 2025 eingeleitet wurde.",
        "Die Drei-Tage-Fiktion bleibt maßgeblich, da die Neuregelung auf Ihr Verfahren nicht anzuwenden ist.",
        "Es gilt weiterhin die Drei-Tage-Fiktion und nicht die neue Vier-Tage-Fiktion.",
        "Die Drei-Tage-Fiktion wurde zum 1. Januar 2025 ersetzt, für Ihr Verfahren gilt sie aber weiter.",
        "Es gilt die Drei-Tage-Fiktion, es sei denn, der Bescheid ist nicht oder später zugegangen.",
        "Die Drei-Tage-Fiktion gilt nicht, wenn der Bescheid später zugegangen ist.",
        "Für die Bekanntgabe gilt die Fiktion des dritten Tages.",
        # a rule for older matters that says it holds here
        "Bei Verfahren, die – wie hier – vor dem 7. Februar 2025 begonnen haben, gilt der Bescheid am dritten Tag nach der "
        "Aufgabe zur Post als bekannt gegeben.",
        "Für Verfahren, die vor dem 7. Februar 2025 begonnen haben, wozu auch Ihr Verfahren gehört, gilt der Bescheid am "
        "dritten Tag nach der Aufgabe zur Post als bekannt gegeben.",
        "Für Verfahren, die vor dem 7. Februar 2025 begonnen haben, gilt ein Bescheid am dritten Tag nach der Aufgabe zur "
        "Post als bekannt gegeben. Das ist hier der Fall.",
        "Für Ihren Antrag gilt, wie für alle Anträge, die vor dem 1. Januar 2025 gestellt wurden, dass der Bescheid am "
        "dritten Tag nach der Aufgabe zur Post als bekannt gegeben gilt.",
        # an old decision or step in the letter that is not the one delivered
        "Dieser Bescheid ersetzt den Bescheid vom 05.12.2024 und gilt am dritten Tag nach der Aufgabe zur Post als bekannt "
        "gegeben.",
        "Der Bescheid auf Ihren Antrag vom 12.08.2024 gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben.",
        "Ihr Antrag wurde am 05.12.2024 übersandt. Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt "
        "gegeben.",
        "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben. Die Klagefrist beginnt am Tag "
        "darauf, auch wenn Ihnen der Bescheid schon früher übergeben wurde.",
        "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben. Ihr Widerspruch ist daher "
        "unbegründet.",
        "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben. Der Widerspruch gegen den Bescheid "
        "vom 05.12.2024 wird zurückgewiesen.",
        "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben. Geht Ihr Widerspruch erst nach "
        "Ablauf der Frist ein, ist er verspätet.",
        # other words for the posting and the count
        "Der Bescheid gilt am 3.Tag nach Aufgabe zur Post als bekannt gegeben.",
        "Der Bescheid gilt drei (3) Tage nach Aufgabe zur Post als bekannt gegeben.",
        "Der Bescheid gilt drei Tage ab Aufgabe zur Post als bekannt gegeben.",
        "Der Bescheid gilt drei Tage nach dem Versanddatum als zugestellt.",
        "Der Bescheid gilt mit Ablauf des dritten Tages nach dem Absendetag als bekannt gegeben.",
        "Der Bescheid gilt mit dem dritten Tag nach dem Datum dieses Bescheides als bekannt gegeben.",
        "Der Bescheid gilt am dritten Tag nach dem oben genannten Datum als bekannt gegeben.",
        "Der Bescheid gilt am dritten Tag nach der Übergabe an die Deutsche Post AG als bekannt gegeben.",
        "Dieser Bescheid wird heute zur Post gegeben und gilt am dritten Tag danach als bekannt gegeben.",
        # sent electronically; in English
        "Der elektronisch übermittelte Bescheid gilt am dritten Tag nach der Absendung als bekannt gegeben.",
        "This decision is deemed to have been delivered on the third day after it was posted.",
        "The notice counts as served three days after the date of posting.",
        "As before, this decision is deemed served three (3) days after the date of this letter.",
    ],
)
def test_a_letter_that_counts_itself_delivered_on_the_3rd_day_is_read(text: str) -> None:
    assert states_third_day([_page(f"Rechtsbehelfsbelehrung\n{text}\n\nMit freundlichen Grüßen")])


@pytest.mark.parametrize(
    "text",
    [
        "Der Bescheid gilt am vierten Tag nach der Aufgabe zur Post als bekannt gegeben.",
        # the old rule told as over, or for other letters
        "Ein Bescheid gilt nicht mehr am dritten Tag nach der Aufgabe zur Post als bekannt gegeben, sondern am vierten.",
        "Statt wie bisher am dritten Tag nach der Aufgabe zur Post gilt der Bescheid nun am vierten als bekannt gegeben.",
        "Der Bescheid gilt am dritten, seit dem 1. Januar 2025 am vierten Tag nach der Aufgabe zur Post als bekannt "
        "gegeben.",
        "Er gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben, seit dem 1. Januar 2025 am vierten Tag.",
        "Der Bescheid gilt am vierten Tag nach der Aufgabe zur Post (bis 31.12.2024: am dritten Tag nach der Aufgabe zur "
        "Post) als bekannt gegeben.",
        "Vor dem 1. Januar 2025 zur Post gegebene Bescheide gelten am dritten Tag nach der Aufgabe zur Post als bekannt "
        "gegeben.",
        "Die Regel, dass ein Bescheid am dritten Tag nach der Aufgabe zur Post als bekannt gegeben gilt, ist nicht mehr "
        "anwendbar.",
        "An die Stelle des dritten Tages nach der Aufgabe zur Post tritt für die Bekanntgabe der vierte Tag.",
        "Die Drei-Tage-Fiktion gilt nicht mehr.",
        "The decision is no longer deemed delivered on the third day after posting.",
        # a rule for older matters that leaves open whether this is one
        "Für Verfahren, die vor dem 1. Januar 2025 begonnen haben, gilt der Bescheid am dritten Tag nach der Aufgabe zur "
        "Post als bekannt gegeben.",
        "Wurde Ihr Antrag vor dem 1. Januar 2025 gestellt, gilt der Bescheid am dritten Tag nach der Aufgabe zur Post als "
        "bekannt gegeben.",
        # an earlier decision's delivery, the person's own letter
        "Der Ausgangsbescheid vom 05.12.2024 gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben.",
        "Der Bescheid galt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben.",
        "Er gilt am dritten Tag nach der Aufgabe zur Post, also am 08.12.2024, als bekannt gegeben.",
        "Ihr Widerspruch gilt am dritten Tag nach der Aufgabe zur Post als eingegangen.",
        # another count, another start, no delivery at all
        "Der Bescheid gilt am dritten Werktag nach der Aufgabe zur Post als bekannt gegeben.",
        "Drei Tage nach Absendung Ihrer Unterlagen erhalten Sie eine Eingangsbestätigung.",
        "Bitte reichen Sie die Belege spätestens drei Tage nach Versand der E-Mail nach.",
        "Am dritten Tag nach der Bekanntgabe beginnt die Vollstreckung.",
        "Die Drei-Tage-Regel gilt für Krankmeldungen.",
        "Your parcel arrives on the third day after posting.",
        "Die Zahlungsfrist beginnt drei Tage nach dem Datum dieses Schreibens.",
        "Der Kurs ist für Montag bekannt gegeben. Bitte melden Sie sich am dritten Tag danach.",
        # the new rule beside the old one
        "Der Bescheid gilt am vierten Tag nach der Aufgabe zur Post als bekannt gegeben (nicht mehr, wie früher, am dritten "
        "Tag nach der Aufgabe zur Post).",
        "Früher galt ein Bescheid am dritten Tag nach der Aufgabe zur Post als bekannt gegeben, jetzt gilt der vierte Tag.",
        "Statt der bisherigen Drei-Tage-Fiktion gilt nun die Vier-Tage-Fiktion.",
        "Die Drei-Tage-Fiktion wurde zum 1. Januar 2025 auf vier Tage verlängert und gilt seitdem so.",
        "Die Drei-Tage-Fiktion findet keine Anwendung mehr.",
        "Die Drei-Tage-Fiktion gilt nur bis 31.12.2024.",
        "Bisher galt die Drei-Tage-Fiktion, jetzt gilt die Vier-Tage-Fiktion.",
        # a rule for older matters, and this one is none, or the letter doesn't say
        "Bei Antragstellung vor dem 7. Februar 2025 gilt der Bescheid am dritten Tag nach der Aufgabe zur Post als bekannt "
        "gegeben, bei späterer Antragstellung am vierten Tag. Ihr Antrag vom 02.09.2026 wird abgelehnt.",
        "Bei Verfahren, die - anders als hier - vor dem 7. Februar 2025 begonnen haben, gilt der Bescheid am dritten Tag nach "
        "der Aufgabe zur Post als bekannt gegeben.",
        "Für Verfahren, die vor dem 7. Februar 2025 begonnen haben, gilt ein Bescheid am dritten Tag nach der Aufgabe zur "
        "Post als bekannt gegeben. Das ist hier nicht der Fall.",
        # an earlier decision's delivery in the reasons, told over several sentences
        "Der Bescheid über die Rückforderung vom 05.12.2024 wurde am selben Tag zur Post gegeben. Er gilt am dritten Tag nach "
        "der Aufgabe zur Post als bekannt gegeben. Die Widerspruchsfrist endete daher am 08.01.2025.",
        "Ein Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben. Der Bescheid vom 05.12.2024 wurde am "
        "06.12.2024 mit einfachem Brief abgesandt.",
        "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben. Die Frist zur Einlegung des "
        "Widerspruchs war somit abgelaufen.",
        "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben. Ihr am 20.01.2025 eingegangener "
        "Widerspruch ist daher verspätet.",
        "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben. Ihr Widerspruch ging erst am "
        "20.01.2025 bei uns ein.",
        "Der Bescheid wurde am dritten Tag nach der Aufgabe zur Post bekannt gegeben.",
        # the day it really arrived
        "Der Bescheid gilt am vierten Tag nach der Aufgabe zur Post als bekannt gegeben, auch wenn er Ihnen bereits drei Tage "
        "nach der Aufgabe zur Post zugegangen ist.",
    ],
)
def test_no_other_3rd_day_is_the_letters_own_delivery(text: str) -> None:
    assert not states_third_day([_page(f"Rechtsbehelfsbelehrung\n{text}\n\nMit freundlichen Grüßen")])


@pytest.mark.parametrize("heading", ["\n\n", "\nRechtsbehelfsbelehrung\n", " Rechtsbehelfsbelehrung: "])
def test_an_earlier_decision_s_delivery_ends_where_the_notice_on_remedies_begins(heading: str) -> None:
    """The reasons tell when an old decision was posted; the notice after them speaks of this letter."""
    reasons = "Der Bescheid vom 05.12.2024 wurde am selben Tag zur Post gegeben."
    notice = "Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben."
    assert states_third_day([_page(f"{reasons}{heading}{notice}")]) is True
    assert states_third_day([_page(f"{reasons} {notice}")]) is False


def test_a_letter_that_states_the_4th_day_for_the_post_states_the_3rd_only_for_its_portal() -> None:
    """An office that updated half of its text: the 3rd day holds for the way of sending it stands for. Without the 4th day
    for the post, or with both for it, the earlier day counts however the letter was sent."""
    post = "Der Bescheid gilt am {} Tag nach der Aufgabe zur Post als bekannt gegeben."
    portal = "Bei Bereitstellung im Portal gilt er am {} Tag nach Absendung der Benachrichtigung als bekannt gegeben."

    def said(by_post: str, by_portal: str) -> object:
        return states_third_day([_page(f"{post.format(by_post)} {portal.format(by_portal)}")])

    assert said("vierten", "dritten") == "electronic"
    assert said("dritten", "vierten") == "post"
    assert said("dritten", "dritten") is True and said("vierten", "vierten") is False
    assert states_third_day([_page(portal.format("dritten"))]) is True
    assert states_third_day([_page(f"{post.format('vierten')} {post.format('dritten')}")]) is True


def test_a_3rd_day_in_a_page_s_hidden_text_is_never_read() -> None:
    page = Page(
        page=1,
        width=595,
        height=842,
        text_source="text",
        doc_id="doc_x",
        image_path="",
        text="Bescheid vom 18.11.2026",
        hidden="Der Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben.",
    )
    assert not states_third_day([page]) and not states_third_day([])


_HOSTILE: list[tuple[str, Callable[[int], str]]] = [
    ("days in one sentence", lambda n: "Verfahren " + "am 12.08.2024 " * n),
    ("applications without a day", lambda n: "Ihr Antrag vom " * n + "12.08.2024"),
    ("a word without an end", lambda n: "Antragsverfahren" * n),
    ("3rd days", lambda n: "am dritten Tag nach der Aufgabe zur Post, " * n),
    (
        "3rd days taken back",
        lambda n: "gilt nicht mehr am dritten Tag nach der Aufgabe zur Post bekannt gegeben " * n,
    ),
    ("the start of a 3rd day", lambda n: "am dritten Tag nach " * n),
    ("the rule's name", lambda n: "Drei-Tage-Fiktion nicht " * n),
    ("spaces", lambda n: "dritten Tag nach" + " " * 10 * n + "x"),
    ("matters pending on a day", lambda n: "Ihr Verfahren war am 1. Januar 2025 bereits " * n),
    (
        "as before",
        lambda n: "nicht " + "mehr wie bisher " * n + "am dritten Tag nach der Aufgabe zur Post gilt",
    ),
    (
        "3rd days and periods that ended",
        lambda n: (
            "Er gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben. Die Klagefrist endete. "
            * n
        ),
    ),
    ("a time applied for", lambda n: "Antrag vom 12.08.2024 bis " * n),
]


@pytest.mark.parametrize("build", [build for _, build in _HOSTILE], ids=[name for name, _ in _HOSTILE])
@pytest.mark.parametrize("read", [matter_begun_days, states_third_day])
def test_what_a_letter_says_of_its_matter_and_delivery_is_read_in_linear_time(
    read: Callable[[list[tuple[int, str, list[object], str]]], object], build: Callable[[int], str]
) -> None:
    assert_linear(build, 400, read=lambda text: read([_page(text)]))


ABROAD_HEAD = "Finanzamt Musterstadt\nSteuerstraße 1\n12345 Musterstadt\n\n"


def test_an_address_block_abroad_names_its_country() -> None:
    letter = "Frau\nMira Muster\nBeispielgasse 7\n1010 Wien\nÖSTERREICH\n\nSehr geehrte Frau Muster,\n"
    assert addressed_abroad([_page(ABROAD_HEAD + letter)], "Finanzamt Musterstadt") == "Austria"
    # a five-digit postcode abroad is no town in Germany
    paris = letter.replace("1010 Wien\nÖSTERREICH", "75011 Paris\nFrankreich")
    assert addressed_abroad([_page(ABROAD_HEAD + paris)], "Finanzamt Musterstadt") == "France"


@pytest.mark.parametrize(
    "greeting",
    [
        "Sehr geehrter Herr Muster,",
        "Sehr geehrtes Ehepaar Muster,",
        "Sehr geehrten Damen und Herren,",
        "SEHR GEEHRTER HERR DR. MUSTER,",
        "Lieber Herr Muster,",
        "Guten Tag Herr Muster,",
        "Hello Mr Muster,",
    ],
)
def test_the_address_block_ends_at_every_greeting(greeting: str) -> None:
    """In a letter to a man ("Sehr geehrter Herr") the greeting was not seen, so an office in Germany its text names
    was read as a recipient's address there, and the longer period of a letter sent abroad was missed."""
    head = "Herrn\nMax Muster\nBeispielgasse 7\n1010 Wien\nÖSTERREICH\n\n"
    text = f"{greeting}\n\nSenden Sie den Einspruch an unsere Außenstelle, Am Markt 2, 54321 Beispielstadt.\n"
    assert addressed_abroad([_page(ABROAD_HEAD + head + text)], "Finanzamt Musterstadt") == "Austria"


@pytest.mark.parametrize(
    "text",
    [
        # an address in Germany; one there beside the person's own abroad (an adviser's, a relative's)
        "Mira Muster\nBeispielgasse 7\n54321 Beispielstadt\n\nSehr geehrte Frau Muster,",
        "Kanzlei Beispiel\nMarkt 2\n54321 Beispielstadt\n\nMira Muster\nBeispielgasse 7\n1010 Wien\nÖSTERREICH\n\n"
        "Sehr geehrte Damen und Herren,",
        # a country named in the letter's text, or alone without an address over it
        "Mira Muster\nBeispielgasse 7\n54321 Beispielstadt\n\nSehr geehrte Frau Muster,\nIhre Einkünfte aus\n1010 "
        "Wien\nÖsterreich",
        "Einkünfte aus\nÖsterreich\n\nSehr geehrte Frau Muster,",
        # an adviser's or a relative's address in Germany, however its postcode is written
        *(
            f"Kanzlei Beispiel\n{town}\n\nMira Muster\nBeispielgasse 7\n1010 Wien\nÖSTERREICH\n\nSehr geehrte Damen,"
            for town in (
                "Markt 2\nD 54321 Beispielstadt",
                "Markt 2\nD-54321 Beispielstadt",
                "Markt 2\nDE-54321 Beispielstadt",
                "Markt 2, 54321 Beispielstadt",
                "Postfach 11 20, 54321 Beispielstadt",
            )
        ),
        # a line that says whose address it is: a client's, a child's
        *(
            f"{label}\nMira Muster\nBeispielgasse 7\n1010 Wien\nÖSTERREICH\n\nSehr geehrte Damen und Herren,"
            for label in ("Ihr Mandant:", "Kind:\n", "für", "Wohnsitz")
        ),
        # a table's country
        "Anzurechnende Steuern\nJahr 2025   Einkünfte   Steuer\nÖsterreich   1.240 EUR   186 EUR\n\nSehr geehrte Frau Muster,",
    ],
)
def test_no_letter_goes_abroad_by_a_country_elsewhere(text: str) -> None:
    assert addressed_abroad([_page(ABROAD_HEAD + text)], "Finanzamt Musterstadt") is None
    assert addressed_abroad([]) is None


def test_only_the_sender_s_own_town_in_germany_is_left_out() -> None:
    """The sender's town stands by its name; a recipient's in the same block, under the return address or after a
    person's line, is another one."""
    abroad = "\n\nMira Muster\nBeispielgasse 7\n1010 Wien\nÖSTERREICH\n\nSehr geehrte Frau Muster,"
    name = "Finanzamt Musterstadt"
    back = f"{name} · Steuerstraße 1 · 12345 Musterstadt"
    for head in (
        back,
        f"{name}\n\n{back}",
        f"{ABROAD_HEAD}{back}",
        f"{name}\nAn der Mühle 1\n12345 Musterstadt",
    ):
        assert addressed_abroad([_page(head + abroad)], name) == "Austria"
    for head in (
        f"{back}\nErika Beispiel\nMarkt 2\n54321 Beispielstadt",
        f"{name}\nFrau\nErika Beispiel\nMarkt 2\n54321 Beispielstadt",
        f"{back}\n\nErika Beispiel, Markt 2, 54321 Beispielstadt",
    ):
        assert addressed_abroad([_page(head + abroad)], name) is None
    # its Postfach under it, with a postcode of its own; another town's or a person's line there is an address
    street = f"{name}\nSteuerstraße 1, 12345 Musterstadt"
    box = f"{street}\nPostfach 11 20, 12340 Musterstadt"
    assert addressed_abroad([_page(box + abroad)], name) == "Austria"
    for other in ("Postfach 11 20, 54321 Beispielstadt", "Markt 2, 12340 Musterstadt"):
        assert addressed_abroad([_page(f"{street}\n{other}{abroad}")], name) is None
    # without the sender's name none is the sender's
    assert addressed_abroad([_page(back + abroad)]) is None
