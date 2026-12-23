"""A weekday that does not fit the date beside it: "Mittwoch, 21.05.2026", a Thursday
(:mod:`ordnung.ingest.weekdays`, SPEC § 8 stage 6)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

from fixtures_llm import Letter
from helpers_tables import check_rows
from helpers_timing import assert_linear
from ordnung import clock
from ordnung.ingest.conflicts import CONFLICTING_DATES
from ordnung.ingest.plan import (
    ComputedDate,
    VerifiedItem,
    checked_evidence,
    compute_item,
    needs_check,
    verify_extraction,
)
from ordnung.ingest.weekdays import WeekdaySlip, find_slip
from ordnung.models import DocumentExtraction, ExtractedItem
from ordnung.rules import RuleContext
from test_api_support import ApiRouter, api_for

#: The letter's own date (a Monday). 20 May 2026 is a Wednesday, 21 May 2026 a Thursday.
LETTER = date(2026, 5, 4)
PRINTED = "2026-05-21"


def dated(quote: str, day: str = PRINTED, *, kind: str = "appointment", **more: Any) -> ExtractedItem:
    nature = "declaration" if kind == "deadline" else kind
    spec = {"type": "fixed", "date": day, "nature": nature, "text": quote, **more.pop("spec", {})}
    return ExtractedItem.model_validate({"kind": kind, "title": "t", "date": spec, "quote": quote, **more})


def page(lines: str) -> str:
    return f"Musikschule Beispiel\nMusterstadt, 04.05.2026\nEinladung\nLiebe Eltern,\n{lines}\nMit freundlichen Grüßen\n"


def slip(lines: str, item: ExtractedItem | None = None) -> WeekdaySlip | None:
    return find_slip(item or dated(lines), [(1, page(lines), [], "text")])


def read(text: str, item: ExtractedItem, source: str = "text") -> VerifiedItem:
    reading = DocumentExtraction(kind="other", title="Letter", summary="s", explanation="e", items=[item])
    return verify_extraction("doc_x", reading, [(1, text, [], source)]).items[0]


def school(letter: date = LETTER, today: date | None = None) -> RuleContext:
    return RuleContext(
        today=today or letter, document_date=letter, private_sender=True, sender_kind="company"
    )


def settled(lines: str, item: ExtractedItem | None = None, ctx: RuleContext | None = None) -> ComputedDate:
    verified = read(page(lines), item or dated(lines))
    return compute_item(verified, ctx or school(), postal_buffer_days=3)


def note(result: ComputedDate) -> str:
    assert result.receipt is not None
    [words] = [warning for warning in result.receipt.warnings if warning.startswith("The letter says ")]
    return words


# --------------------------------------------------------------------------------------------------
# Finding it
# --------------------------------------------------------------------------------------------------

SLIPS = [
    "Das Vorspiel ist am Mittwoch, den 21.05.2026, um 17:30 Uhr.",
    "Vorspiel: Mi., 21.05.2026, 17:30 Uhr",
    "Vorspiel: Mi 21.05.26",
    "MITTWOCH 21.05.2026",
    "Mittwochnachmittag, 21.05.2026",
    "Mittwoch, 21. Mai 2026",
    "Mittwoch, 2026-05-21",
    "Mittwoch, 21/05/2026",
    "Wednesday, May 21, 2026",
    "Your lesson\nWed 21 May 2026 at 17:30",
    "The concert is on Wednesday the 21st of May 2026.",
    # the weekday after its date
    "21.05.2026 (Mittwoch), 17:30 Uhr",
    "21. Mai 2026, Mittwoch",
    "21 May 2026, a Wednesday",
    # the next cell, or the next line
    "Mi | 21.05.2026 | 17:30",
    "Mittwoch\n21.05.2026\n17:30 Uhr",
    "21.05.2026\nMittwoch\n17:30 Uhr",
    "Tag: Mittwoch\nDatum: 21.05.2026",
    "Bitte kommen Sie am Mittwoch, dem\n21. Mai 2026, in den Saal.",
]

NO_SLIPS = [
    # the weekday fits
    "Donnerstag, 21.05.2026",
    "Do., 21.05.2026",
    "Thursday, 21 May 2026",
    "21.05.2026 (Do)",
    # opening hours, on the line or above it
    "Öffnungszeiten Mi 9-12 Uhr, 21.05.2026",
    "Sprechzeiten: Mi\n21.05.2026",
    "21.05.2026, Mi 9-12 Uhr geöffnet",
    "21.05.2026\nMi 9-12 Uhr",
    "21.05.2026, Mittwoch ist unser Büro geschlossen",
    # a list, a range, a series
    "Mi, Fr 21.05.2026",
    "Montag bis Mittwoch 21.05.2026",
    "Mo-Mi 21.05.2026",
    "jeden Mittwoch 21.05.2026",
    "am 21.05.2026, Montag und Dienstag sind frei",
    # no year, so no calendar to hold it against
    "Mittwoch, 21.05.",
    # another date's weekday: in a table of days, or between two dates
    "Mittwoch, 20.05.2026\nDonnerstag, 21.05.2026",
    "20.05.2026 Mittwoch\n21.05.2026 Donnerstag",
    "Mittwoch, 20.05.2026, 21.05.2026",
    "Vorspiel 21.05.2026\nMittwoch, 27.05.2026 Sommerfest",
    # holidays and words that only look like a weekday
    "Gründonnerstag, 21.05.2026",
    "so 21.05.2026",
    # words between them: the weekday is not said of that date
    "Mittwoch um 17:30 Uhr, 21.05.2026",
]


def test_a_weekday_that_is_not_its_date_s_is_found_in_every_form() -> None:
    def check(lines: str) -> None:
        found = slip(lines)
        assert found is not None
        assert (found.printed, found.weekday) == (date(2026, 5, 21), 2)

    check_rows(SLIPS, check)


def test_a_weekday_that_fits_or_belongs_to_something_else_is_none() -> None:
    assert len(NO_SLIPS) >= len(SLIPS)

    def check(lines: str) -> None:
        assert slip(lines) is None

    check_rows(NO_SLIPS, check)


def test_a_date_that_reads_two_ways_is_held_against_no_calendar() -> None:
    # 03/04/2026 is Fri 3 April or Wed 4 March: neither a Tuesday, but which day is meant nobody can say
    assert slip("Tuesday, 03/04/2026", dated("Tuesday, 03/04/2026", "2026-04-03")) is None


def test_a_mismatch_beside_another_date_flags_nothing() -> None:
    """The newsletter's other day is wrong, the to-do's is not — nor is the letter's own date a to-do's."""
    lines = "Bitte melden Sie sich bis zum 15.05.2026 an.\nDas Fest ist am Mittwoch, den 21.05.2026."
    signup = dated("Bitte melden Sie sich bis zum 15.05.2026 an.", "2026-05-15", kind="deadline")
    assert slip(lines, signup) is None
    assert settled(lines, signup).conflict is False
    head = "Freitag, 04.05.2026\nBitte melden Sie sich bis zum 15.05.2026 an."
    assert slip(head, signup) is None


def test_an_appointment_s_day_written_elsewhere_counts_a_payment_s_does_not() -> None:
    lines = "Wir laden Sie zum 21.05.2026 ein.\nTermin\nMittwoch, 21.05.2026, 17:30 Uhr"
    sentence = "Wir laden Sie zum 21.05.2026 ein."
    assert slip(lines, dated(sentence)) is not None
    assert slip(lines, dated(sentence, kind="deadline")) is None
    # one place that has it right settles it
    assert slip(f"{lines}\nBis Donnerstag, 21.05.2026!", dated(sentence)) is None


def test_a_to_do_without_one_day_of_its_own_is_not_checked() -> None:
    lines = "Mittwoch, 21.05.2026"
    weekly = {"freq": "weekly", "interval": 1}

    def check(item: ExtractedItem) -> None:
        assert slip(lines, item) is None

    check_rows(
        [
            dated(lines, recurrence=weekly),
            dated(lines, kind="payment", direction="in"),
            dated("Der Text steht so nicht im Brief, 21.05.2026"),
            dated(lines, spec={"type": "none", "date": None}),
        ],
        check,
    )


# --------------------------------------------------------------------------------------------------
# Settling it
# --------------------------------------------------------------------------------------------------


def test_the_earlier_day_counts_and_the_note_names_both_and_asks_the_sender() -> None:
    lines = "Das Vorspiel ist am Mittwoch, den 21.05.2026, um 17:30 Uhr."
    verified = read(page(lines), dated(lines, spec={"time": "17:30"}))
    result = compute_item(verified, school(), postal_buffer_days=3)
    assert (result.due_date, result.conflict, result.source) == ("2026-05-20", True, "computed")
    assert not checked_evidence(verified, result).value_consistent
    receipt = result.receipt
    assert receipt is not None and receipt.confidence == "low"
    assert CONFLICTING_DATES in receipt.rule_ids
    assert note(result) == (
        "The letter says Wednesday, but 21 May 2026 is a Thursday (“Mittwoch, den 21.05.2026”). The nearest Wednesday "
        "is 20 May 2026. We show the earlier day, Wed 20 May 2026 — please ask the sender before then which day is right."
    )
    assert receipt.steps[0].date == PRINTED and receipt.steps[-1].date == "2026-05-20"


def test_the_printed_date_stays_when_the_weekday_names_a_later_day() -> None:
    result = settled("Vorspiel am Freitag, 21.05.2026")
    assert (result.due_date, result.conflict, result.source) == (PRINTED, True, "fixed")
    assert "The nearest Friday is 22 May 2026. We show the earlier day, Thu 21 May 2026" in note(result)


def test_a_payment_or_a_deadline_keeps_the_earlier_day_and_asks_which_applies() -> None:
    def check(kind: str) -> None:
        lines = "Bitte erledigen Sie das bis Mittwoch, den 21.05.2026."
        result = settled(lines, dated(lines, kind=kind))
        assert (result.due_date, result.conflict) == ("2026-05-20", True)
        assert note(result).endswith(
            "We use the earlier day, Wed 20 May 2026 — please check which date applies."
        )

    check_rows(["payment", "deadline"], check)


def test_no_day_on_or_before_the_letter_s_own_date_is_named() -> None:
    """Written on Wed 20 May 2026 for "Mittwoch, 21.05.2026": the Wednesday it means can only be the next."""
    lines = "Vorspiel am Mittwoch, 21.05.2026"
    result = settled(lines, ctx=school(date(2026, 5, 20)))
    assert (result.due_date, result.conflict) == (PRINTED, True)
    assert "The nearest Wednesday is 27 May 2026" in note(result)


def test_an_appointment_is_not_moved_to_a_day_already_over() -> None:
    lines = "Vorspiel am Mittwoch, 21.05.2026"
    result = settled(lines, ctx=school(today=date(2026, 5, 21)))
    assert (result.due_date, result.conflict) == (PRINTED, True)
    assert "20 May 2026 is over, so we show Thu 21 May 2026" in note(result)
    # a payment's earlier day is still the day to have paid by
    paid = settled(lines, dated(lines, kind="payment"), school(today=date(2026, 5, 21)))
    assert paid.due_date == "2026-05-20"


def test_no_wording_makes_a_date_later_than_the_one_printed() -> None:
    names = ("Montag", "Dienstag", "Mittwoch", "Freitag", "Samstag", "Sonntag")

    def check(name: str) -> None:
        lines = f"Bitte zahlen Sie bis {name}, 21.05.2026."
        result = settled(lines, dated(lines, kind="payment"))
        assert result.conflict and result.due_date is not None and result.due_date <= PRINTED

    check_rows(names, check)


def test_a_reading_that_took_the_weekday_s_day_is_named_the_same_way() -> None:
    """The model may settle it silently: "Mittwoch, 21.05.2026" read as Wednesday the 20th or the 27th. The later one
    would be a week late."""
    lines = "Vorspiel am Mittwoch, 21.05.2026"

    def check(day: str, due: str) -> None:
        result = settled(lines, dated(lines, day))
        assert (result.due_date, result.conflict) == (due, True)
        assert note(result).startswith("The letter says Wednesday, but 21 May 2026 is a Thursday")

    check_rows([("2026-05-20", "2026-05-20"), ("2026-05-27", "2026-05-20")], check)


def test_a_second_due_date_and_a_wrong_weekday_keep_the_earliest_and_name_both() -> None:
    text = (
        "Polsterei Muster\nMusterstadt, 04.05.2026\nRechnung Nr. PM-208\nZahlbar bis Mittwoch, 21.05.2026\n"
        "Zahlungsziel: 18.05.2026\n"
    )
    own = dated("Zahlbar bis Mittwoch, 21.05.2026", kind="payment")
    result = compute_item(read(text, own), replace(school(), letter_kind="invoice"), postal_buffer_days=3)
    assert (result.due_date, result.conflict) == ("2026-05-18", True)
    assert result.receipt is not None
    assert any(w.startswith("The letter gives two dates") for w in result.receipt.warnings)
    assert "The letter says Wednesday" in note(result)


def test_a_page_read_by_ai_says_to_look_at_the_photo() -> None:
    lines = "Vorspiel am Mittwoch, 21.05.2026"
    verified = read(page(lines), dated(lines), "claude")
    result = compute_item(verified, school(), postal_buffer_days=3)
    assert result.conflict and note(result).endswith("look at the photo too.")


def test_a_hostile_line_of_weekdays_and_dates_is_read_in_linear_time() -> None:
    own = dated("Mittwoch, 21.05.2026")
    builds = (
        lambda n: "Mittwoch, 21.05.2026 " * n,
        lambda n: "Mo, Mi 21.05.2026\n" * n,
        lambda n: "Mittwoch, 21.05.2026 " + "Mittwoch " * n,
        lambda n: "Mittwoch, 21.05.2026\nMittwoch" + " " * n + "21.05.2026",
        lambda n: "Mittwoch, 21.05.2026\nMittwoch" + "\n" * n + "21.05.2026",
        lambda n: "Mittwoch, 21.05.2026 " + "(Mi" * n,
    )

    def check(index: int) -> None:
        assert_linear(builds[index], 500, lambda text: find_slip(own, [(1, text, [], "text")]))

    check_rows(range(len(builds)), check)


# --------------------------------------------------------------------------------------------------
# Through the pipeline, when the letter's dates are recomputed, and once the person confirmed the day
# --------------------------------------------------------------------------------------------------

RECITAL = Letter(
    marker="Vorspielabend MB-208",
    pages=(
        (
            "Musikschule Beispiel · Notenweg 3 · 12345 Musterstadt",
            "SPECIMEN",
            "Musterstadt, 04.05.2026",
            "Einladung zum Vorspielabend MB-208",
            "Das Vorspiel ist am Mittwoch, den 21.05.2026, um 17:30 Uhr.",
        ),
    ),
    payload={
        "kind": "appointment",
        "area": "other",
        "title": "Recital",
        "sender": {"name": "Musikschule Beispiel", "kind": "company"},
        "document_date": "2026-05-04",
        "summary": "The music school invites you to a recital.",
        "explanation": "Come to the recital.",
        "items": [
            {
                "kind": "appointment",
                "title": "Go to the recital",
                "date": {
                    "type": "fixed",
                    "date": PRINTED,
                    "time": "17:30",
                    "nature": "appointment",
                    "text": "Mittwoch, den 21.05.2026, um 17:30 Uhr",
                },
                "quote": "Das Vorspiel ist am Mittwoch, den 21.05.2026, um 17:30 Uhr.",
            }
        ],
    },
)


async def test_a_recompute_keeps_the_earlier_day_and_a_confirmed_day_stays(data_dir: Path) -> None:
    router = ApiRouter()
    router.letters = (RECITAL, *router.letters)
    router.payloads[RECITAL.marker] = RECITAL.extraction()
    clock.set_today("2026-05-06")
    try:
        async with api_for(data_dir, router=router) as api:
            body = await api.upload(("vorspiel.pdf", RECITAL.pdf()))
            await api.read_all()
            doc_id = body["documents"][0]["id"]
            store = api.ctx.store

            def recital() -> Any:
                [stored] = [i for i in store.list_items(doc_id=doc_id) if i.kind == "appointment"]
                return stored

            stored = recital()
            assert (stored.due_date, stored.due_time) == ("2026-05-20", "17:30")
            assert needs_check(stored)

            # another arrival day recomputes the letter's dates: the earlier day stays, still "Please check"
            async def arrived(day: str) -> None:
                sent = await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": day})
                assert sent.status_code == 200

            await arrived("2026-05-05")
            assert recital().due_date == "2026-05-20" and needs_check(recital())

            # confirmed as shown: the same day after the next recompute, and nothing left to check
            confirmed = await api.client.post(f"/api/items/{stored.id}/confirm")
            assert confirmed.status_code == 200
            await arrived("2026-05-06")
            assert recital().due_date == "2026-05-20" and not needs_check(recital())

            # the sender said the date is right: the day the person set stays theirs
            changed = await api.client.patch(f"/api/items/{stored.id}", json={"due_date": PRINTED})
            assert changed.status_code == 200
            await arrived("2026-05-05")
            assert recital().due_date == PRINTED and not needs_check(recital())
    finally:
        clock.set_today(None)
