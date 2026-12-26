"""The day a period counts from, written elsewhere in the letter (SPEC § 21, ``date_not_in_quote``).

A reading may count a period from a date its own sentence doesn't write: the letter's own date ("innerhalb von
sieben Werktagen nach dem Briefdatum"), a delivery two paragraphs up ("ab dem Tag der Sofalieferung"), a course's
start in the sentence before ("zwei Wochen vor Kursbeginn"). It is confirmed only when the letter writes that day
for the event the item's words count from — the only such day, or the one the words pick ("die letzte Ware") —
(:func:`ordnung.ingest.verify.anchor_written_for`, :func:`ordnung.ingest.plan.consistency_reasons`). Any other
day stays "Please check": one the letter doesn't write, writes for another event, plans, or writes beside another
day of the same event the words don't choose between.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from fixtures_llm import Letter
from helpers_tables import check_rows
from ordnung import clock
from ordnung.api.routes.dates import recompute_document_items
from ordnung.ingest.plan import consistency_reasons, needs_check, verify_extraction
from ordnung.ingest.verify import DATE_NOT_IN_QUOTE, anchor_written_for
from ordnung.models import DateSpec, DocumentExtraction, ExtractedItem, PeriodUnit
from test_api_support import ApiRouter, api_for

D = date.fromisoformat


def reading(
    quote: str,
    anchor_date: str,
    amount: int = 14,
    unit: PeriodUnit = "days",
    *,
    text: str = "",
    nature: str = "declaration",
) -> ExtractedItem:
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date=anchor_date,
        amount=amount,
        unit=unit,
        nature=nature,  # type: ignore[arg-type]
        text=text or quote,
    )
    return ExtractedItem(kind="deadline", title="To do", date=spec, quote=quote)


def _visit(lines: str, cancel: str) -> str:
    """An office's invitation of 9 Nov 2026 with ``lines`` about the appointment and a last sentence on cancelling."""
    return (
        "Stadt Beispielhausen · Bürgeramt · Am Rathaus 2 · 38100 Braunschweig        Braunschweig, 09.11.2026\n\n"
        "Ihr Ausweis ist noch bis zum 31.01.2027 gültig.\n\n"
        f"{lines}\n\n{cancel}\n"
    )


SAY_SO = "Falls Sie zum Termin nicht kommen können, sagen Sie bitte zwei Werktage vorher Bescheid."
VISIT = "Ihr Termin: Donnerstag, 03.12.2026, 9:15 Uhr, Zimmer 12"


def reasons(letter: str, item: ExtractedItem, letter_date: str | None = None) -> tuple[str, ...]:
    return consistency_reasons(
        item, [(1, letter, [], "text")], letter_date=D(letter_date) if letter_date else None
    )


# --------------------------------------------------------------------------------------------------
# The letters
# --------------------------------------------------------------------------------------------------

PARTIAL_DELIVERY = """\
Möbelhaus Birkenhain GmbH · Werkstraße 2 · 04109 Leipzig                    Leipzig, 10.02.2027

Lieferschein zur Restlieferung

Sehr geehrter Herr Feldmann,
heute, am 10.02.2027, haben wir Ihnen das Regal „Birke“ geliefert. Den Schreibtisch aus derselben
Bestellung vom 20.01.2027 hatten wir Ihnen bereits am 28.01.2027 geliefert.

Widerrufsbelehrung
Sie können Ihre Bestellung binnen vierzehn Tagen ohne Angabe von Gründen widerrufen. Die Frist beginnt an
dem Tag, an dem Sie die letzte Ware erhalten haben.
"""
WITHDRAW = "Sie können Ihre Bestellung binnen vierzehn Tagen ohne Angabe von Gründen widerrufen."
LAST_GOODS = "Die Frist beginnt an dem Tag, an dem Sie die letzte Ware erhalten haben."

SOFA_WITHDRAW = "Sie können Ihre Vertragserklärung innerhalb von 14 Tagen ab Erhalt der Ware widerrufen."


def sofa(line: str) -> str:
    """An order confirmation of 10 Dec 2026 that writes ``line`` about the delivery, with its withdrawal notice."""
    return (
        "Möbelhaus Sofa GmbH · Ringstraße 2 · 50667 Köln                              Köln, 10.12.2026\n\n"
        "Auftragsbestätigung\n\nVielen Dank für Ihre Bestellung des Sofas Modell Lindau.\n"
        f"{line}\n\n{SOFA_WITHDRAW}\n"
    )


COURSE = """\
Volkshochschule Rheinaue · Am Markt 1 · 50667 Köln                          Köln, 01.12.2026
Anmeldeschluss für Nachzügler: 15.12.2026

Ihre Anmeldung zum Kurs „Spanisch A1“
Der Kurs beginnt am Montag, 11.01.2027, um 18:00 Uhr in Raum 204.
Die Kursgebühr von 180,00 € überweisen Sie bitte spätestens zwei Wochen vor Kursbeginn.
"""
COURSE_FEE = "Die Kursgebühr von 180,00 € überweisen Sie bitte spätestens zwei Wochen vor Kursbeginn."

LEASE_END = """\
Hausverwaltung Lindenhof · Lindenallee 4 · 80331 München                    München, 20.03.2027

Ihre Kündigung vom 15.03.2027
Sehr geehrte Frau Albrecht,
wir bestätigen Ihre Kündigung. Das Mietverhältnis über die Wohnung Lindenallee 4, 2. OG, endet am
30.06.2027. Bitte vereinbaren Sie spätestens zwei Wochen vor dem Ende des Mietverhältnisses einen Termin
für die Wohnungsübergabe.
"""
HANDOVER = (
    "Bitte vereinbaren Sie spätestens zwei Wochen vor dem Ende des Mietverhältnisses einen Termin für die "
    "Wohnungsübergabe."
)

INVOICE = """\
Elektro Sonnfeld GmbH · Hafenstraße 9 · 20457 Hamburg                       Hamburg, 12.12.2026
Rechnung Nr. 2026-1187                                                      Rechnungsdatum: 10.12.2026

Für die Reparatur Ihrer Heizungssteuerung berechnen wir 236,81 €.
Zahlbar innerhalb von 14 Tagen nach Rechnungsdatum ohne Abzug.
"""
PAYABLE = "Zahlbar innerhalb von 14 Tagen nach Rechnungsdatum ohne Abzug."

PARKING = """\
Wohnungsgenossenschaft Talblick eG · Talweg 3 · 04179 Leipzig

                                                                            Leipzig, 18.12.2026
Ihr Tiefgaragenstellplatz
Zum 01.02.2027 wird der Stellplatz 17 frei. Senden Sie uns ein unterschriebenes Exemplar des Vertrags
innerhalb von sieben Werktagen nach dem Briefdatum zurück.
"""
RETURN_IT = (
    "Senden Sie uns ein unterschriebenes Exemplar des Vertrags innerhalb von sieben Werktagen nach dem "
    "Briefdatum zurück."
)

DOORSTEP = """\
Solarstrom Nordwerk AG · Kraftwerkstraße 4 · 47053 Duisburg                  Datum: 23.11.2026

Bestätigung Ihres Stromliefervertrags
Sehr geehrte Frau Kaya,
mit Ihrer Unterschrift vom 20.11.2026 haben Sie unseren Tarif „Nordstrom fix“ abgeschlossen.
Lieferbeginn: voraussichtlich 01.02.2027.
Widerrufsrecht: Sie haben das Recht, binnen vierzehn Tagen ab Vertragsschluss ohne Angabe von Gründen
diesen Vertrag zu widerrufen.
"""
DOORSTEP_WITHDRAW = (
    "Sie haben das Recht, binnen vierzehn Tagen ab Vertragsschluss ohne Angabe von Gründen diesen Vertrag zu "
    "widerrufen."
)

SIGNED_TODAY = """\
Wärmepumpenservice Elbtal GmbH · Billstraße 90 · 20539 Hamburg              Datum 20.11.2026

Sehr geehrter Herr Brandt,
Sie haben heute, am 20.11.2026, bei unserem Besuch in Ihrem Haus den Wartungsvertrag „Komfort“ für Ihre
Wärmepumpe unterschrieben. Die Wartung beginnt am 01.01.2027.
Sie können diesen Vertrag innerhalb von vierzehn Tagen widerrufen. Die Frist beginnt mit dem Tag, an dem der
Vertrag geschlossen wurde.
"""
SIGNED_WITHDRAW = (
    "Sie können diesen Vertrag innerhalb von vierzehn Tagen widerrufen. Die Frist beginnt mit dem Tag, an dem der "
    "Vertrag geschlossen wurde."
)

PLANNED = """\
Gartenmöbel Sonnwende GmbH · Am Hang 3 · 70173 Stuttgart                    Stuttgart, 05.01.2027
Ihre Bestellung vom 02.01.2027 wird voraussichtlich am 20.01.2027 geliefert.
Sie können den Kauf binnen 14 Tagen nach Erhalt der Ware widerrufen.
"""
AFTER_RECEIPT = "Sie können den Kauf binnen 14 Tagen nach Erhalt der Ware widerrufen."

ORDER_AND_DELIVERY = """\
Buchversand Lesezeit · Postfach 12 · 10115 Berlin                           Berlin, 05.12.2026
Ihre Bestellung vom 26.11.2026 haben wir am 03.12.2026 geliefert.
Sie können den Kauf binnen 14 Tagen nach Erhalt der Ware widerrufen.
"""

TWO_DELIVERIES = """\
Möbelhaus Birkenhain GmbH · Werkstraße 2 · 04109 Leipzig                    Leipzig, 10.02.2027
Heute haben wir Ihnen am 10.02.2027 das Regal geliefert. Am 28.01.2027 hatten wir Ihnen den Schreibtisch
geliefert.
Sie können den Kauf binnen 14 Tagen nach Erhalt der Ware widerrufen.
"""

ENGLISH = """\
Northwind Books Ltd · 1 Harbour Road · Bristol                               Date: 07 December 2026
Your order was delivered on 5 December 2026.
You may cancel within 14 days of delivery without giving a reason.
"""
CANCEL = "You may cancel within 14 days of delivery without giving a reason."

APPOINTMENT = """\
Praxis Dr. Weidner · Hauptstraße 5 · 69117 Heidelberg                       Heidelberg, 04.01.2027
Ihr Termin: Donnerstag, 21.01.2027, 10:30 Uhr.
Bitte sagen Sie spätestens drei Tage vor dem Termin ab, wenn Sie verhindert sind.
"""
CANCEL_VISIT = "Bitte sagen Sie spätestens drei Tage vor dem Termin ab, wenn Sie verhindert sind."

TODAY = """\
Sportverein Grünwiese e.V. · Platzweg 1 · 10115 Berlin                      Berlin, 03.02.2027
Bitte melden Sie Ihr Kind innerhalb von zehn Tagen ab heute für die Sommerfreizeit an.
"""
SIGN_UP = "Bitte melden Sie Ihr Kind innerhalb von zehn Tagen ab heute für die Sommerfreizeit an."


# --------------------------------------------------------------------------------------------------
# Correct readings: the letter writes the day for the event the words count from
# --------------------------------------------------------------------------------------------------

CONFIRMED: list[Any] = [
    pytest.param(
        _visit(VISIT, SAY_SO),
        reading(SAY_SO, "2026-12-03", -2, "werktage", nature="other"),
        None,
        id="two working days before the appointment the sentence names first",
    ),
    pytest.param(
        COURSE.replace(COURSE_FEE, "Sagen Sie uns zum Kursbeginn zwei Wochen im Voraus Bescheid."),
        reading("Sagen Sie uns zum Kursbeginn zwei Wochen im Voraus Bescheid.", "2027-01-11", -2, "weeks"),
        None,
        id="two weeks ahead of the start the sentence names first",
    ),
    pytest.param(
        PARTIAL_DELIVERY,
        reading(WITHDRAW, "2027-02-10", text=f"{WITHDRAW} … {LAST_GOODS}"),
        None,
        id="the last of two deliveries, the words pick it",
    ),
    pytest.param(
        COURSE,
        reading(COURSE_FEE, "2027-01-11", -2, "weeks", nature="payment"),
        None,
        id="the course's start",
    ),
    pytest.param(LEASE_END, reading(HANDOVER, "2027-06-30", -2, "weeks"), None, id="the tenancy's end"),
    pytest.param(
        LEASE_END.replace("endet am\n30.06.2027", "kündigen wir zum 30.06.2027"),
        reading(HANDOVER, "2027-06-30", -2, "weeks"),
        None,
        id="the end a notice is given to",
    ),
    pytest.param(
        INVOICE, reading(PAYABLE, "2026-12-10", nature="payment"), "2026-12-12", id="the invoice date"
    ),
    pytest.param(
        PARKING, reading(RETURN_IT, "2026-12-18", 7, "werktage"), "2026-12-18", id="the letter's date"
    ),
    pytest.param(
        PARKING.replace("Leipzig, 18.12.2026", "Datum: 18.12.2026"),
        reading(RETURN_IT, "2026-12-18", 7, "werktage"),
        None,
        id="the letter's date, by its label",
    ),
    pytest.param(
        DOORSTEP, reading(DOORSTEP_WITHDRAW, "2026-11-20"), "2026-11-23", id="signed on the doorstep"
    ),
    pytest.param(SIGNED_TODAY, reading(SIGNED_WITHDRAW, "2026-11-20"), "2026-11-20", id="signed today"),
    pytest.param(ORDER_AND_DELIVERY, reading(AFTER_RECEIPT, "2026-12-03"), "2026-12-05", id="delivered"),
    pytest.param(ENGLISH, reading(CANCEL, "2026-12-05"), "2026-12-07", id="delivered on, English"),
    pytest.param(APPOINTMENT, reading(CANCEL_VISIT, "2027-01-21", -3), "2027-01-04", id="the appointment"),
    pytest.param(TODAY, reading(SIGN_UP, "2027-02-03", 10), "2027-02-03", id="ab heute"),
]


def test_a_day_the_letter_writes_for_the_event_is_no_longer_flagged() -> None:
    def check(letter: str, item: ExtractedItem, letter_date: str | None) -> None:
        assert reasons(letter, item, letter_date) == ()

    check_rows(CONFIRMED, check)


# --------------------------------------------------------------------------------------------------
# Wrong readings: still "Please check"
# --------------------------------------------------------------------------------------------------

FLAGGED: list[Any] = [
    pytest.param(
        _visit(VISIT, SAY_SO),
        reading(SAY_SO, "2027-01-31", -2, "werktage", nature="other"),
        None,
        id="the card's last day for the appointment",
    ),
    pytest.param(
        _visit(f"{VISIT}\nOder Termin: Dienstag, 08.12.2026, 14:00 Uhr", SAY_SO),
        reading(SAY_SO, "2026-12-03", -2, "werktage", nature="other"),
        None,
        id="one of two appointments the words don't choose between",
    ),
    pytest.param(
        _visit(VISIT, "Melden Sie sich bitte zwei Werktage vorher. Der Termin dauert zehn Minuten."),
        reading("Melden Sie sich bitte zwei Werktage vorher.", "2026-12-03", -2, "werktage", nature="other"),
        None,
        id="before something the sentence doesn't name",
    ),
    pytest.param(
        PARTIAL_DELIVERY,
        reading(WITHDRAW, "2027-01-28", text=f"{WITHDRAW} … {LAST_GOODS}"),
        None,
        id="the first of two deliveries, the words pick the last",
    ),
    pytest.param(
        PARTIAL_DELIVERY,
        reading(WITHDRAW, "2027-01-20", text=f"{WITHDRAW} … {LAST_GOODS}"),
        None,
        id="the order's date for a delivery",
    ),
    pytest.param(
        PARTIAL_DELIVERY,
        reading(WITHDRAW, "2027-02-10", text="ab Erhalt der letzten Ware"),
        None,
        id="the event only in the reading's paraphrase",
    ),
    pytest.param(PARTIAL_DELIVERY, reading(WITHDRAW, "2027-02-10"), None, id="no event named"),
    pytest.param(
        COURSE,
        reading(COURSE_FEE, "2026-12-15", -2, "weeks", nature="payment"),
        None,
        id="another day the letter writes",
    ),
    pytest.param(
        COURSE, reading(COURSE_FEE, "2027-01-12", -2, "weeks", nature="payment"), None, id="a day not written"
    ),
    pytest.param(
        LEASE_END, reading(HANDOVER, "2027-03-15", -2, "weeks"), None, id="the notice's own date for the end"
    ),
    pytest.param(
        INVOICE,
        reading(PAYABLE, "2026-12-12", nature="payment"),
        "2026-12-12",
        id="the letter's date, not the invoice's",
    ),
    pytest.param(
        PARKING,
        reading(RETURN_IT, "2026-12-19", 7, "werktage"),
        "2026-12-18",
        id="a day after the letter's date",
    ),
    pytest.param(
        PARKING, reading(RETURN_IT, "2027-02-01", 7, "werktage"), "2026-12-18", id="the parking space's start"
    ),
    pytest.param(
        PARKING,
        reading(RETURN_IT, "2026-12-18", 7, "werktage"),
        None,
        id="the letter's date unknown, no label",
    ),
    pytest.param(
        PARKING.replace("18.12.2026", "17.12.2026"),
        reading(RETURN_IT, "2026-12-18", 7, "werktage"),
        "2026-12-18",
        id="a letter's date the letter doesn't write",
    ),
    pytest.param(
        DOORSTEP,
        reading(DOORSTEP_WITHDRAW, "2026-11-23"),
        "2026-11-23",
        id="the confirmation's date, not the signing",
    ),
    pytest.param(PLANNED, reading(AFTER_RECEIPT, "2027-01-20"), "2027-01-05", id="a planned delivery"),
    pytest.param(
        ORDER_AND_DELIVERY,
        reading(AFTER_RECEIPT, "2026-11-26"),
        "2026-12-05",
        id="the order's day, not delivery",
    ),
    pytest.param(
        TWO_DELIVERIES, reading(AFTER_RECEIPT, "2027-02-10"), "2027-02-10", id="two deliveries, none picked"
    ),
    pytest.param(
        APPOINTMENT,
        reading(CANCEL_VISIT, "2027-01-04", -3),
        "2027-01-04",
        id="the letter's date for the visit",
    ),
    # a delivery the letter only bounds or promises, or dates after its own date: the goods may come earlier
    pytest.param(
        sofa("Lieferung bis spätestens 20.12.2026."), reading(SOFA_WITHDRAW, "2026-12-20"), "2026-12-10",
        id="a latest delivery day",
    ),
    pytest.param(
        sofa("Die Lieferung erfolgt am 20.12.2026."), reading(SOFA_WITHDRAW, "2026-12-20"), "2026-12-10",
        id="a delivery promised",
    ),
    pytest.param(
        sofa("Die Lieferung erfolgt am 20.12.2026."), reading(SOFA_WITHDRAW, "2026-12-20"), None,
        id="a delivery promised, the letter's date unknown",
    ),
    pytest.param(
        sofa("Ihre Ware erhalten Sie am 20.12.2026."), reading(SOFA_WITHDRAW, "2026-12-20"), "2026-12-10",
        id="after the letter's date",
    ),
    pytest.param(
        sofa("Lieferung frühestens ab dem 20.12.2026."), reading(SOFA_WITHDRAW, "2026-12-20"), None,
        id="an earliest delivery day",
    ),
    pytest.param(
        sofa("Delivery by 20 December 2026."), reading(SOFA_WITHDRAW, "2026-12-20"), None,
        id="a latest delivery day, English",
    ),
]  # fmt: skip


def test_a_delivery_the_letter_writes_as_done_by_its_date_is_still_confirmed() -> None:
    """The guard against a delivery yet to come leaves a delivery the letter writes as done alone: on its own date
    ("Die Ware wurde Ihnen heute, am 10.12.2026, geliefert") or a day before it."""
    for line in ("Die Ware wurde Ihnen heute, am 10.12.2026, geliefert.", "Geliefert am 08.12.2026."):
        day = "2026-12-10" if "10.12" in line else "2026-12-08"
        assert reasons(sofa(line), reading(SOFA_WITHDRAW, day), "2026-12-10") == ()


def test_a_day_the_letter_does_not_write_for_the_event_stays_flagged() -> None:
    def check(letter: str, item: ExtractedItem, letter_date: str | None) -> None:
        assert reasons(letter, item, letter_date) == (DATE_NOT_IN_QUOTE,)

    check_rows(FLAGGED, check)


def test_the_check_reads_only_the_words_and_days_it_is_given() -> None:
    """:func:`anchor_written_for` on plain texts: the events the words count from, the days the letter writes."""
    texts = [PARTIAL_DELIVERY]
    assert anchor_written_for([LAST_GOODS], D("2027-02-10"), texts, None)
    assert not anchor_written_for([LAST_GOODS], D("2027-01-28"), texts, None)
    first = LAST_GOODS.replace("letzte", "erste")
    assert anchor_written_for([first], D("2027-01-28"), texts, None)  # "die erste Ware": the earliest
    assert not anchor_written_for([first], D("2027-02-10"), texts, None)
    assert not anchor_written_for([], D("2027-02-10"), texts, None)  # no words, no event
    assert not anchor_written_for([LAST_GOODS], D("2027-02-10"), [], None)  # no letter, no day


# --------------------------------------------------------------------------------------------------
# Through the plan: the to-do's grade
# --------------------------------------------------------------------------------------------------


def test_a_period_from_the_letter_s_date_is_high_and_needs_no_check() -> None:
    """ "innerhalb von sieben Werktagen nach dem Briefdatum" read from the letter's date as a date it names: the
    letter writes that date as its own, so the to-do is graded as any other — no "Please check"."""
    item = reading(RETURN_IT, "2026-12-18", 7, "werktage")
    extraction = DocumentExtraction(
        kind="other", title="Parking", summary="s", explanation="e", document_date="2026-12-18", items=[item]
    )
    verification = verify_extraction("doc_p", extraction, [(1, PARKING, [], "text")])
    [verified] = verification.items
    assert verified.reasons == () and not verified.needs_check and not verification.needs_review
    assert verified.evidence.value_consistent
    # the same reading of a letter read as dated a day earlier: still "Please check"
    earlier = extraction.model_copy(update={"document_date": "2026-12-17"})
    [unsure] = verify_extraction("doc_p", earlier, [(1, PARKING, [], "text")]).items
    assert unsure.reasons == (DATE_NOT_IN_QUOTE,) and unsure.needs_check


def test_a_courtesy_about_the_appointment_is_no_reason_to_check_the_letter() -> None:
    """ "Können Sie nicht kommen, sagen Sie bitte zwei Werktage vorher Bescheid" counts back from the appointment the
    letter writes two lines up: before, this one low-priority reminder put the whole letter under "Please check"."""
    item = reading(SAY_SO, "2026-12-03", -2, "werktage", nature="other")
    extraction = DocumentExtraction(
        kind="appointment",
        title="ID card",
        summary="s",
        explanation="e",
        document_date="2026-11-09",
        items=[item],
    )
    verification = verify_extraction("doc_v", extraction, [(1, _visit(VISIT, SAY_SO), [], "text")])
    assert not verification.needs_review and verification.items[0].evidence.value_consistent


PARKING_LETTER = Letter(
    marker="Ihr Tiefgaragenstellplatz 17",
    pages=(
        (
            "Wohnungsgenossenschaft Talblick eG · Talweg 3 · 04179 Leipzig",
            "SPECIMEN",
            "Leipzig, 18.12.2026",
            "Ihr Tiefgaragenstellplatz 17",
            "Zum 01.02.2027 wird der Stellplatz 17 frei. Senden Sie uns ein unterschriebenes Exemplar des",
            "Vertrags innerhalb von sieben Werktagen nach dem Briefdatum zurück.",
        ),
    ),
    payload={
        "kind": "other",
        "area": "home",
        "title": "Parking space offer",
        "sender": {"name": "Wohnungsgenossenschaft Talblick eG", "kind": "landlord"},
        "document_date": "2026-12-18",
        "summary": "Talblick offers you parking space 17.",
        "explanation": "Send the signed contract back.",
        "items": [
            {
                "kind": "deadline",
                "title": "Send the signed parking contract back",
                "date": {
                    "type": "relative",
                    "anchor": "explicit_date",
                    "anchor_date": "2026-12-18",
                    "amount": 7,
                    "unit": "werktage",
                    "nature": "declaration",
                    "text": "innerhalb von sieben Werktagen nach dem Briefdatum",
                },
                "quote": (
                    "Senden Sie uns ein unterschriebenes Exemplar des Vertrags innerhalb von sieben Werktagen "
                    "nach dem Briefdatum zurück."
                ),
            }
        ],
    },
)


async def test_the_letter_s_date_as_stored_confirms_a_period_from_it_when_dates_are_recomputed(
    data_dir: Path,
) -> None:
    """Recomputing the dates grades the to-do with the letter's date as stored: the date the letter prints
    confirms "nach dem Briefdatum" (the grade stays high); a date the person corrects to one the letter doesn't
    print does not (the grade drops a level)."""
    router = ApiRouter()
    router.letters = (PARKING_LETTER, *router.letters)
    router.payloads[PARKING_LETTER.marker] = PARKING_LETTER.extraction()
    clock.set_today("2026-12-19")
    try:
        async with api_for(data_dir, router=router) as api:
            body = await api.upload(("stellplatz.pdf", PARKING_LETTER.pdf()))
            await api.read_all()
            doc_id = body["documents"][0]["id"]
            store = api.ctx.store
            [stored] = [i for i in store.list_items(doc_id=doc_id) if i.origin == "extracted"]
            assert stored.computation is not None and stored.computation.confidence == "high"
            assert not needs_check(stored)

            document = store.get_document(doc_id)
            assert document is not None
            recompute_document_items(store, document, date(2026, 12, 19))
            again = store.get_item(stored.id)
            assert again is not None and not needs_check(again)
            assert again.computation is not None and again.computation.confidence == "high"

            # the letter's date corrected to a day it doesn't print: the anchor is no longer the letter's date
            patched = await api.client.patch(f"/api/documents/{doc_id}", json={"doc_date": "2026-12-17"})
            assert patched.status_code == 200
            unsure = store.get_item(stored.id)
            assert unsure is not None and unsure.computation is not None
            assert unsure.computation.confidence == "medium"
    finally:
        clock.set_today(None)
