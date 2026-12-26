"""Letters where two of the things a letter says about its own dates meet: a wrong weekday on the day a period counts
from (``ingest.weekdays.start_slips``), the server's note, a posting day, the letter's own working days and 3rd day of
delivery, a second date for the same payment, and an arrival day the person enters. The date shown is the earliest that
can be right, the "Please check" is there when the letter leaves it open and not otherwise, and the calendar file, the
agenda and the letter to write say the same. All letters are invented."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from fixtures_llm import Letter
from helpers_docs import Line, make_pdf
from helpers_timing import assert_linear
from ordnung import clock
from ordnung.ingest.conflicts import CONFLICTING_DATES
from ordnung.ingest.plan import ComputedDate, compute_item, needs_check, rule_context, verify_extraction
from ordnung.ingest.verify import PageInput
from ordnung.ingest.weekdays import WeekdaySlip, moved_start, start_slips, written_days
from ordnung.models import DateSpec, Document, DocumentExtraction, Item
from ordnung.rules import RuleContext
from ordnung.secretary.brief import agenda_text, build_agenda
from test_api_support import Api, ApiRouter, api_for

BUFFER = 4


def page(text: str, source: str = "text") -> PageInput:
    return (1, text, [], source)  # type: ignore[return-value]


def reading(items: list[dict[str, Any]], **more: Any) -> DocumentExtraction:
    fields: dict[str, Any] = {
        "kind": "authority_letter",
        "title": "Letter",
        "summary": "s",
        "explanation": "e",
        "sender": {"name": "Stadt Beispielstadt", "kind": "authority"},
        "document_date": "2026-11-09",
        "items": items,
    }
    return DocumentExtraction.model_validate({**fields, **more})


def period(amount: int, unit: str, anchor: str, text: str, nature: str = "objection", **more: Any) -> Any:
    return {
        "type": "relative",
        "amount": amount,
        "unit": unit,
        "anchor": anchor,
        "nature": nature,
        "text": text,
        **more,
    }


def to_do(quote: str, spec: dict[str, Any], kind: str = "deadline", **more: Any) -> dict[str, Any]:
    return {"kind": kind, "title": "Answer the letter", "date": spec, "quote": quote, **more}


def computed(text: str, extraction: DocumentExtraction, today: date, received: str | None = None) -> Any:
    """The first to-do of a letter, as it is read: found on its page and dated in the letter's own context."""
    pages = [page(text)]
    [first, *_] = verify_extraction("doc_x", extraction, pages, check_reading=True, today=today).items
    document = Document.model_construct(id="doc_x", received_date=received, kind=extraction.kind)
    ctx = rule_context(None, document, extraction, today, pages=pages)
    return compute_item(first, ctx, postal_buffer_days=BUFFER)


def due(result: ComputedDate) -> tuple[str | None, bool]:
    return result.due_date, result.conflict


# --------------------------------------------------------------------------------------------------
# A weekday that does not fit the day a period counts from
# --------------------------------------------------------------------------------------------------

#: 9 Nov 2026 is a Monday, 12 Nov a Thursday.
SERVICE = "Gegen diesen Bescheid können Sie innerhalb von zwei Wochen nach Zustellung Einspruch einlegen."


def served(note: str, received: str | None = None) -> ComputedDate:
    text = f"Stadt Beispielstadt\nBeispielstadt, 09.11.2026\nBescheid\n{SERVICE}\n\n{note}\n"
    spec = period(2, "weeks", "receipt", "innerhalb von zwei Wochen nach Zustellung")
    return computed(text, reading([to_do(SERVICE, spec)]), date(2026, 11, 14), received)  # type: ignore[no-any-return]


@pytest.mark.parametrize(
    "note",
    [
        "Zugestellt am Mittwoch, 12.11.2026",
        "Ersatzzustellung am Mittwoch, den\n12.11.2026: Es wurde niemand angetroffen.",
        "Durch Boten am Mi., 12.11.2026 in Ihren Briefkasten eingeworfen.",
    ],
)
def test_a_service_note_with_another_day_s_weekday_counts_from_the_earlier_day(note: str) -> None:
    result = served(note)
    assert due(result) == ("2026-11-25", True)
    assert result.receipt is not None and result.receipt.confidence == "low"
    assert CONFLICTING_DATES in result.receipt.rule_ids
    [words] = [warning for warning in result.receipt.warnings if warning.startswith("The letter says")]
    assert "12 Nov 2026 is a Thursday" in words and "The nearest Wednesday is 11 Nov 2026" in words
    assert "Wed 25 Nov 2026" in words and "Thu 26 Nov 2026" in words and "please check" in words


def test_a_weekday_that_fits_or_that_only_a_day_before_the_letter_has_makes_nothing_earlier() -> None:
    fits = served("Zugestellt am Donnerstag, 12.11.2026")
    assert due(fits) == ("2026-11-26", False)
    # the Sunday before would be the 8th, a day before the letter: only the 15th can be meant
    later = served("Zugestellt am Sonntag, 12.11.2026")
    assert due(later) == ("2026-11-26", True)
    assert later.receipt is not None and "The nearest Sunday is 15 Nov 2026" in later.receipt.warnings[-1]


def test_the_envelope_s_date_entered_as_printed_settles_the_weekday() -> None:
    note = "Zugestellt am Mittwoch, 12.11.2026"
    assert due(served(note, "2026-11-12")) == ("2026-11-26", False)
    assert due(served(note, "2026-11-11")) == ("2026-11-25", False)
    assert due(served(note, "2026-11-13")) == (
        "2026-11-25",
        True,
    )  # the day it was opened: it settles nothing


def answer(asks: str, spec: dict[str, Any], *, dateline: str = "Musterstadt, 18.05.2026") -> ComputedDate:
    text = f"Muster Versicherung AG\n{dateline}\nIhr Vertrag\n{asks}\n"
    extraction = reading(
        [to_do(asks, spec)],
        kind="insurance",
        document_date="2026-05-18",
        sender={"name": "Muster Versicherung AG", "kind": "insurer"},
    )
    return computed(text, extraction, date(2026, 5, 19))  # type: ignore[no-any-return]


def test_a_named_start_and_the_letter_s_own_date_count_from_the_earlier_day_too() -> None:
    asks = "Bitte antworten Sie innerhalb von drei Wochen ab Mittwoch, dem 21.05.2026."
    named = period(3, "weeks", "explicit_date", "innerhalb von drei Wochen", "declaration")
    assert due(answer(asks, {**named, "anchor_date": "2026-05-21"})) == ("2026-06-10", True)
    right = asks.replace("Mittwoch", "Donnerstag")
    assert due(answer(right, {**named, "anchor_date": "2026-05-21"})) == ("2026-06-11", False)
    # an event before the letter: the nearest day, before or after
    event = "Bitte melden Sie den Schaden binnen drei Wochen nach dem Ereignis vom Dienstag, 06.05.2026."
    assert due(answer(event, {**named, "anchor_date": "2026-05-06"})) == ("2026-05-26", True)
    # the letter's own date (a Monday)
    asks = "Bitte antworten Sie innerhalb von drei Wochen ab dem Datum dieses Schreibens."
    own = period(3, "weeks", "document_date", "innerhalb von drei Wochen", "declaration")
    assert due(answer(asks, own, dateline="Musterstadt, Freitag, 18.05.2026")) == ("2026-06-05", True)
    assert due(answer(asks, own, dateline="Musterstadt, Montag, 18.05.2026")) == ("2026-06-08", False)
    # … never a weekday on the line above it: what stands over a date in a letterhead is often opening hours
    assert due(answer(asks, own, dateline="Freitag\n18.05.2026")) == ("2026-06-08", False)


def test_only_a_day_written_with_no_weekday_of_its_own_is_doubted() -> None:
    def slips(text: str, source: str = "text") -> tuple[WeekdaySlip, ...]:
        return start_slips(written_days([page(text, source)]))

    both = "Zugestellt am Mittwoch, 12.11.2026. Ihr Termin am Donnerstag, dem 12.11.2026, entfällt."
    assert slips(both) == ()
    [found] = slips("Mittwoch,\n12.11.2026\n\nZugestellt am Mittwoch, 12.11.2026", "vision")
    assert (found.printed, found.grounding) == (date(2026, 11, 12), "model_read")
    ctx = RuleContext(today=date(2026, 11, 14), document_date=date(2026, 11, 9))
    spec = DateSpec.model_validate(period(2, "weeks", "receipt", "zwei Wochen"))
    assert moved_start(spec, ctx, found) is None  # a day nothing counts from


def test_a_posting_day_and_the_end_of_a_job_move_the_same_way() -> None:
    slip = WeekdaySlip(date(2026, 11, 13), 3, "Donnerstag, 13.11.2026")  # a Friday
    spec = DateSpec.model_validate(period(1, "months", "deemed_delivery", "einen Monat"))
    ctx = RuleContext(
        today=date(2026, 11, 14),
        document_date=date(2026, 11, 9),
        posting_days=(date(2026, 11, 13), date(2026, 11, 30)),
        end_date=date(2026, 11, 13),
    )
    moved = moved_start(spec, ctx, slip)
    assert moved is not None
    assert moved[1].posting_days == (date(2026, 11, 12), date(2026, 11, 30))
    assert moved[1].end_date == moved[2] == date(2026, 11, 12)


def test_the_weekdays_of_a_hostile_line_are_read_once_in_linear_time() -> None:
    for unit in ("Zugestellt am Mittwoch, 12.11.2026 ", "Mittwoch Donnerstag 12.11.2026 ", "Mi 12.11.2026\n"):
        assert_linear(
            lambda n, unit=unit: unit * n, 500, lambda text: start_slips(written_days([page(text)]))
        )


# --------------------------------------------------------------------------------------------------
# A second to-do only for a date the reading left out
# --------------------------------------------------------------------------------------------------


def dates_filed(lines: list[str], spec: dict[str, Any], **more: Any) -> list[str | None]:
    """The dates of a letter's to-dos: its own, then those Ordnung adds from the letter's words."""
    text = "\n".join(["Muster Werke GmbH", "Musterstadt, 16.12.2026", "Ihre Unterlagen", *lines])
    fields = {"kind": "other", "sender": {"name": "Muster Werke GmbH", "kind": "company"}, **more}
    extraction = reading([to_do(lines[0], spec, "task")], document_date="2026-12-16", **fields)
    pages, today = [page(text)], date(2026, 12, 17)
    document = Document.model_construct(id="doc_x", received_date=None, kind=extraction.kind)
    ctx = rule_context(None, document, extraction, today, pages=pages)
    verified = verify_extraction("doc_x", extraction, pages, check_reading=True, today=today).items
    return [compute_item(item, ctx, postal_buffer_days=BUFFER).due_date for item in verified]


def test_the_last_day_of_a_period_the_letter_counts_its_own_way_gets_no_second_to_do() -> None:
    asks = "Bitte senden Sie uns die Erklärung innerhalb von 10 Arbeitstagen ab Briefdatum zurück."
    spec = period(10, "business_days", "document_date", "innerhalb von 10 Arbeitstagen", "declaration")
    closed = "Die Tage vom 24.12.2026 bis 06.01.2027 gelten nicht als Arbeitstage."
    last = "Bitte schicken Sie uns die Unterlagen bis spätestens 13.01.2027 zu."
    assert dates_filed([asks, closed, last], spec) == ["2027-01-13"]
    # without the letter's own count the period ends on 31 December: then the 13th is another date
    assert dates_filed([asks, last], spec) == ["2026-12-31", "2027-01-13"]
    # and a day the plain count would have hidden is shown: it is two weeks before the to-do's own
    early = "Bitte schicken Sie uns die Unterlagen bis spätestens 30.12.2026 zu."
    assert dates_filed([asks, closed, early], spec) == ["2027-01-13", "2026-12-30"]


@pytest.mark.parametrize(
    "printed", [" Zahlungsziel: ", " Zahlungsziel:\n", "\n\nZahlungsziel: ", "\n\nBitte zahlen Sie bis zum "]
)
def test_a_printed_last_day_before_the_letter_s_own_count_ends_keeps_the_earlier_and_asks(
    printed: str,
) -> None:
    asks = "Bitte überweisen Sie 200,00 EUR innerhalb von 10 Werktagen (Montag bis Freitag)."
    spec = period(10, "werktage", "document_date", "innerhalb von 10 Werktagen", "payment")
    text = f"Muster Möbel GmbH\nMusterstadt, 15.12.2026\nRechnung\n{asks}{printed}29.12.2026.\n"
    fields = {"kind": "invoice", "sender": {"name": "Muster Möbel GmbH", "kind": "company"}}
    extraction = reading([to_do(asks, spec, "payment")], document_date="2026-12-15", **fields)
    assert due(computed(text, extraction, date(2026, 12, 16))) == ("2026-12-29", True)


def test_the_last_day_of_a_period_from_a_stated_delivery_gets_no_second_to_do() -> None:
    asks = "Bitte senden Sie uns die Erklärung innerhalb von zwei Wochen nach Zugang zurück."
    spec = period(2, "weeks", "receipt", "innerhalb von zwei Wochen nach Zugang", "declaration")
    note = "Durch Boten am 28.12.2026 in Ihren Briefkasten eingeworfen."
    last = "Bitte schicken Sie uns die Unterlagen bis spätestens 11.01.2027 zu."
    assert dates_filed([asks, last, note], spec) == ["2027-01-11"]


# --------------------------------------------------------------------------------------------------
# In the app
# --------------------------------------------------------------------------------------------------


class _Lines(Letter):
    """A letter whose lines stand close, as in a real one (a paragraph is not one line each)."""

    def pdf(self) -> bytes:
        return make_pdf(
            [
                [Line(40, 60 + 12 * row, text, size=9) for row, text in enumerate(lines) if text]
                for lines in self.pages
            ]
        )


def filed(lines: list[str], extraction: DocumentExtraction) -> Letter:
    payload = extraction.model_dump(mode="json", exclude_defaults=True)
    return _Lines(
        marker="REF-7788", pages=(tuple([*lines[:2], "Zeichen REF-7788", *lines[2:]]),), payload=payload
    )


async def run(
    data_dir: Path, letter: Letter, today: str, steps: Callable[[Api, str], Awaitable[None]]
) -> None:
    router = ApiRouter()
    router.letters = (letter, *router.letters)
    router.payloads[letter.marker] = letter.extraction()
    clock.set_today(today)
    try:
        async with api_for(data_dir, router=router) as api:
            body = await api.upload(("letter.pdf", letter.pdf()))
            await api.read_all()
            await steps(api, body["documents"][0]["id"])
    finally:
        clock.set_today(None)


async def agrees(api: Api, doc_id: str) -> Item:
    """The letter's one to-do, once its page, its calendar file, the whole calendar and the agenda of the morning
    brief (its due or its send-by day) all give its date, and its receipt ends on it."""
    [item] = api.ctx.store.list_items(doc_id=doc_id)
    assert item.due_date is not None and item.computation is not None
    assert (item.computation.due_date, item.computation.send_by) == (item.due_date, item.send_by)
    shown = (await api.client.get(f"/api/documents/{doc_id}")).json()["items"]
    assert [(row["due_date"], row["send_by"]) for row in shown] == [(item.due_date, item.send_by)]
    starts = f"DTSTART;VALUE=DATE:{item.due_date.replace('-', '')}"
    assert starts in (await api.client.get(f"/api/items/{item.id}.ics")).text
    assert starts in (await api.client.get("/api/calendar.ics")).text
    agenda = agenda_text(build_agenda(api.ctx.store, clock.today()))
    days = [date.fromisoformat(day) for day in (item.due_date, item.send_by) if day is not None]
    assert any(f"{day.day} {day:%b}" in agenda for day in days), agenda
    return item


NOTICE = "Gegen diesen Bescheid können Sie innerhalb eines Monats nach Zustellung Widerspruch erheben."
ENVELOPE = filed(
    [
        "Stadt Beispielstadt, Ordnungsamt",
        "Beispielstadt, 09.11.2026",
        "Postzustellungsurkunde",
        "Bescheid",
        "Sehr geehrte Frau Rivera,",
        "Ihr Antrag wird abgelehnt.",
        "Rechtsbehelfsbelehrung",
        NOTICE,
        "Der Widerspruch ist bei der Stadt Beispielstadt einzulegen.",
        "Ersatzzustellung am Mittwoch, den 12.11.2026: Es wurde niemand angetroffen.",
    ],
    reading(
        [to_do(NOTICE, period(1, "months", "receipt", "innerhalb eines Monats nach Zustellung"))],
        sender={"name": "Stadt Beispielstadt, Ordnungsamt", "kind": "authority"},
        remedy={"type": "widerspruch", "quote": NOTICE, "addressee": "Stadt Beispielstadt"},
    ),
)


async def test_every_surface_gives_the_date_of_a_slipped_service_note_through_every_change(
    data_dir: Path,
) -> None:
    async def steps(api: Api, doc_id: str) -> None:
        async def change(path: str, **fields: Any) -> Item:
            sent = await api.client.patch(path, json=fields)
            assert sent.status_code == 200, sent.text
            return await agrees(api, doc_id)

        async def written() -> str:
            draft = await api.client.post("/api/drafts", json={"kind": "objection", "doc_id": doc_id})
            assert draft.status_code == 201, draft.text
            return str(draft.json())

        letter = f"/api/documents/{doc_id}"
        read = await agrees(api, doc_id)
        assert (read.due_date, needs_check(read)) == ("2026-12-11", True)
        assert "Fri 11 Dec 2026" in await written()
        party = api.ctx.store.get_document(doc_id)
        assert party is not None
        assert (await change(f"/api/parties/{party.party_id}", region="NW")).due_date == "2026-12-11"
        assert (await change(letter, received_date="2026-11-14")).due_date == "2026-12-11"
        # the envelope's date as printed: a month from the 12th ends on a Saturday
        assert (await change(letter, received_date="2026-11-12")).due_date == "2026-12-14"
        assert "Mon 14 Dec 2026" in await written()
        assert (await change(letter, received_date=None)).due_date == "2026-12-11"
        assert (await change(letter, doc_date="2026-11-10")).due_date == "2026-12-11"
        assert (await api.client.post(f"/api/items/{read.id}/confirm")).status_code == 200
        confirmed = await change(letter, doc_date="2026-11-09")
        assert (confirmed.due_date, needs_check(confirmed)) == ("2026-12-11", False)
        edited = await change(f"/api/items/{read.id}", due_date="2026-12-10")
        assert (edited.due_date, edited.due_date_source) == ("2026-12-10", "manual")
        assert (await change(f"/api/items/{read.id}", due_date="2026-12-11")).due_date == "2026-12-11"

    await run(data_dir, ENVELOPE, "2026-12-05", steps)


async def test_a_deadline_the_law_adds_counts_from_the_earlier_day_and_asks(data_dir: Path) -> None:
    ends = "Hiermit kündigen wir das Arbeitsverhältnis ordentlich zum 31.12.2026."
    dismissal = filed(
        [
            "Muster Werke GmbH",
            "Musterstadt, 09.11.2026",
            "Kündigung",
            "Sehr geehrte Frau Rivera,",
            ends,
            "Durch Boten am Mittwoch, 12.11.2026 in Ihren Briefkasten eingeworfen.",
        ],
        reading(
            [],
            kind="employment",
            high_stakes_kind="dismissal",
            sender={"name": "Muster Werke GmbH", "kind": "employer"},
            change={"type": "termination_by_provider", "effective_date": "2026-12-31", "quote": ends},
        ),
    )

    async def steps(api: Api, doc_id: str) -> None:
        def action() -> Item:
            [item] = [i for i in api.ctx.store.list_items(doc_id=doc_id) if i.slot_key == "rule:kschg_4"]
            return item

        assert (action().due_date, needs_check(action())) == ("2026-12-02", True)
        assert [evidence.quote for evidence in action().evidence] == ["Mittwoch, 12.11.2026"]
        sent = await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-11-12"})
        assert sent.status_code == 200
        assert (action().due_date, needs_check(action())) == ("2026-12-03", False)

    await run(data_dir, dismissal, "2026-11-14", steps)


PAY = "Bitte überweisen Sie den Betrag innerhalb von 7 Bankarbeitstagen ab Rechnungsdatum."
OWN_DAYS = "Der 24. und der 31. Dezember gelten nicht als Bankarbeitstage."


@pytest.mark.parametrize(
    ("printed", "says", "due_date", "asks"),
    [
        ("29.12.2026", OWN_DAYS, "2026-12-29", False),  # the box gives the day the letter's own count gives
        ("05.01.2027", OWN_DAYS, "2026-12-29", True),  # two dates: the earlier, counted the letter's way
        ("29.12.2026", "", "2026-12-28", True),  # without its own count the box is a day later
    ],
)
async def test_a_second_payment_date_is_counted_as_the_letter_counts(
    data_dir: Path, printed: str, says: str, due_date: str, asks: bool
) -> None:
    box = f"Zahlungsziel: {printed}"
    day, month, year = printed.split(".")
    spec = {"type": "fixed", "date": f"{year}-{month}-{day}", "nature": "payment", "text": box}
    invoice = filed(
        ["Stadtwerk Kunstbedarf GmbH", "Musterstadt, 16.12.2026", "Rechnung über 240,00 EUR", PAY, says, box],
        reading(
            [to_do(box, spec, "payment", amount=240.0, direction="out")],
            kind="invoice",
            document_date="2026-12-16",
            sender={"name": "Stadtwerk Kunstbedarf GmbH", "kind": "company"},
        ),
    )

    async def steps(api: Api, doc_id: str) -> None:
        item = await agrees(api, doc_id)
        assert (item.due_date, needs_check(item)) == (due_date, asks)

    await run(data_dir, invoice, "2026-12-23", steps)


async def test_a_third_day_a_posting_day_and_an_arrival_keep_the_letter_s_earlier_day(data_dir: Path) -> None:
    notice = "Gegen diesen Bescheid können Sie innerhalb eines Monats nach Bekanntgabe Widerspruch einlegen."
    letter = filed(
        [
            "Stadt Beispielstadt, Ordnungsamt",
            "Beispielstadt, 09.11.2026",
            "Zur Post gegeben am 12.11.2026",
            "Bescheid",
            "Rechtsbehelfsbelehrung",
            notice,
            "Ein mit der Post versandter Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt",
            "gegeben.",
        ],
        reading(
            [
                to_do(
                    notice,
                    period(
                        1,
                        "months",
                        "deemed_delivery",
                        "innerhalb eines Monats nach Bekanntgabe",
                        delivery_rule="de_admin_post",
                    ),
                )
            ],
            sender={"name": "Stadt Beispielstadt, Ordnungsamt", "kind": "authority"},
        ),
    )

    async def steps(api: Api, doc_id: str) -> None:
        # posted on the 12th, delivered on the 15th — whenever the person says it came, until they say in which Land the town
        # is: in Nordrhein-Westfalen the 4th day counts, whatever an old text says
        assert (await agrees(api, doc_id)).due_date == "2026-12-15"
        for day in ("2026-11-13", "2026-11-15", "2026-11-20", None):
            sent = await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": day})
            assert sent.status_code == 200
            assert (await agrees(api, doc_id)).due_date == "2026-12-15"
        document = api.ctx.store.get_document(doc_id)
        assert document is not None
        for land, due in (("NW", "2026-12-16"), ("HE", "2026-12-15"), ("BY", "2026-12-15")):
            sent = await api.client.patch(f"/api/parties/{document.party_id}", json={"region": land})
            assert sent.status_code == 200
            assert (await agrees(api, doc_id)).due_date == due

    await run(data_dir, letter, "2026-12-09", steps)
