"""The day a letter was formally served, as its server's note writes it (``ordnung.ingest.service_notes``, §§ 177-181
ZPO): found in the note's usual words only, never in a rule, a plan or another's service; never a second due date. All
letters are invented."""

from __future__ import annotations

from datetime import date

import pytest

from helpers_timing import assert_linear
from ordnung.ingest.conflicts import letter_statements
from ordnung.ingest.gaps import CHECK_SLOT
from ordnung.ingest.plan import rule_context
from ordnung.ingest.stated_days import delivery_word_days, stated_delivery_days
from ordnung.ingest.verify import PageInput
from ordnung.models import ComputationReceipt, DateSpec, Document, DocumentExtraction, Page
from ordnung.rules import compute_due
from ordnung.rules.deadlines import from_stated_delivery
from test_reading_gaps import blank, page
from test_reading_gaps_known_limits import ZUSTELLUNG, computed, from_receipt, plain, served

DAY = date(2026, 11, 12)


def _page(text: str) -> PageInput:
    return (1, text, [], "text")


SERVED = [
    # substituted service by name, with the provision, a time, a weekday, over a line's end, as a label
    "Ersatzzustellung am 12.11.2026",
    "Ersatzzustellung am Donnerstag, den 12.11.2026, 9:05 Uhr: In der Wohnung wurde niemand angetroffen.",
    "Ersatzzustellung nach § 178 Abs. 1 Nr. 2 ZPO am\nDonnerstag, 12. November 2026",
    "Ersatzzustellung (§ 180 ZPO) erfolgt am 12.11.2026 gegen 9 Uhr",
    "Ersatzzustellung durch Einlegen in den Hausbriefkasten am 12.11.2026",
    "Tag der Ersatzzustellung: 12.11.2026",
    "Ersatzzustellung am   12.11.2026",
    "Bitte beachten Sie die Rückseite\nErsatzzustellung am 12.11.2026",
    "Ersatzzustellung am 12.11.2026\nIn dem Rechtsstreit der Klägerin Ina Muster gegen Sie",
    # the service with how it was done
    "Zustellung: am Do., 12.11.2026 durch Übergabe an die Empfängerin selbst",
    "Zustellung am 12.11.2026, 9:05 Uhr, durch Einlegen in den zum Geschäftsraum\ngehörenden Briefkasten",
    "Zugestellt am 12.11.2026 - Übergabe nicht möglich, in den Hausbriefkasten eingelegt",
    # this document handed over to someone who may take it (§§ 177, 178 ZPO)
    "Das Schriftstück wurde am 12.11.2026 gegen 9 Uhr Ihrem Mitbewohner, Herrn Muster, übergeben.",
    "Der Umschlag wurde Ihrer Mutter am 12.11.2026 ausgehändigt.",
    # served by a deposit: the day its notice was left (§ 181 ZPO), or the day the letter says it was served
    "Niederlegung beim Amtsgericht. Der Benachrichtigungsschein über die Niederlegung wurde am 12.11.2026\n"
    "an der Wohnungstür angeheftet.",
    "Der Bescheid wurde Ihnen am 12.11.2026 durch Niederlegung zugestellt.",
    "Zustellart: Niederlegung, Zustelldatum: 12.11.2026",
    # whoever's letter box, whoever saw it, whatever else the sentence says
    "Dieses Schreiben wurde am 12.11.2026 in den Hausbriefkasten des Arbeitnehmers eingeworfen.",
    "Das Kündigungsschreiben wurde am 12.11.2026 in den Briefkasten der Mieter eingeworfen.",
    "Dieses Schreiben wurde Ihnen am 12.11.2026 im Beisein der Mitarbeiterin Frau Muster persönlich übergeben.",
    "Dieses Schreiben wurde Ihnen am 12.11.2026 persönlich übergeben, bitte bestätigen Sie den Empfang.",
    "Dieses Schreiben wurde Ihnen am 12.11.2026 zusätzlich persönlich übergeben.",
    # the party that did not go to court is nearly always the reader
    "Das Urteil ist dem Beklagten am 12.11.2026 zugestellt worden.",
    "Auf Antrag der Gläubigerin wurde Ihnen das Schriftstück am 12.11.2026 persönlich übergeben.",
]


@pytest.mark.parametrize("text", SERVED)
def test_the_day_of_service_a_note_names_is_found(text: str) -> None:
    assert stated_delivery_days([_page(text)]) == (DAY,)
    assert DAY in delivery_word_days([_page(text)])


NOT_SERVED = [
    # a rule, an example
    "Bei einer Ersatzzustellung am 12.11.2026 beginnt die Frist an diesem Tag.",
    "Zwei Wochen nach der Ersatzzustellung am 12.11.2026 wird der Beschluss rechtskräftig.",
    "Beispiel: Ersatzzustellung am 12.11.2026, Ende der Frist am 26.11.2026",
    "Angenommen, das Schriftstück wurde am 12.11.2026 Ihrem Vater übergeben: Dann läuft die Frist ab diesem Tag.",
    # still to come, tried, a condition
    "Die Zustellung wird am 12.11.2026 durch Übergabe an Ihren Vertreter erfolgen.",
    "Voraussichtliche Zustellung am 12.11.2026 durch Einwurf in den Briefkasten",
    "Ersatzzustellung am 12.11.2026 nicht möglich",
    "Falls das Schriftstück am 12.11.2026 Ihrem Ehemann übergeben wurde, melden Sie sich.",
    # another thing's delivery or handover
    "Zustellung: am 12.11.2026",
    "Zustellung: am 12.11.2026 per Paketdienst",
    "Zustellung am 12.11.2026 zwischen 10:00 und 14:00 Uhr durch unseren Fahrer",
    "Zustellung   12.11.2026",
    "Die Schlüssel wurden am 12.11.2026 Ihrem Ehemann übergeben.",
    "Ihr Schreiben wurde am 12.11.2026 unserem Mitarbeiter übergeben.",
    # a table of an order or an appointment, whose heading names a delivery
    "Bestellt am       Rechnung vom      Voraussichtliches Zustelldatum\n04.11.2026        06.11.2026        12.11.2026",
    "Artikel        Zustellung am\nSofa Linea     12.11.2026, 10-14 Uhr",
    "Anreise       Empfang       Abendessen\n11.11.2026    12.11.2026    12.11.2026",
    # the deposit itself, the pick-up
    "Niedergelegt am 12.11.2026 beim Amtsgericht Musterstadt",
    "Zustellung durch Niederlegung am 12.11.2026",
    "Ersatzzustellung durch Niederlegung am 12.11.2026",
    "Sie haben das niedergelegte Schriftstück am 12.11.2026 abgeholt.",
    "Mitteilung über die Niederlegung des Mandats am 12.11.2026",
    # two days, the document's own date
    "Ersatzzustellung am 12.11.2026 oder am 13.11.2026",
    "Der Kostenbescheid vom 02.11.2026 wurde am 12.11.2026 Ihrer Ehefrau übergeben.",
]
SOMETHING_ELSE = [
    # a last day
    "Die Belege müssen dem Bürgeramt spätestens am 12.11.2026 zugegangen sein.",
    "Die Belege müssen dem Bürgeramt am 12.11.2026 zugegangen sein.",
    "Die Belege müssen dem Bürgeramt spätestens\nam 12.11.2026 zugegangen sein.",
    # an office's letter box
    "Das Schreiben wurde am 12.11.2026 in den Briefkasten der Hausverwaltung eingeworfen.",
    "Das Schreiben wurde am 12.11.2026 in unseren Briefkasten eingeworfen.",
    # the party that went to court, a person who may be of either side
    "Das Urteil ist der Klägerin am 12.11.2026 zugestellt worden.",
    "Zugestellt an Klägervertreter am 12.11.2026",
    "Zugestellt am 12.11.2026 um 9.05 Uhr an die Prozessbevollmächtigte der Klägerin",
    "Das Urteil wurde am 12.11.2026 dem Geschäftsführer der Klägerin übergeben.",
    "Der Beschluss wurde am 12.11.2026 dem Ehemann übergeben.",
]


@pytest.mark.parametrize("text", NOT_SERVED + SOMETHING_ELSE)
def test_no_day_of_service_where_no_note_names_one(text: str) -> None:
    assert stated_delivery_days([_page(text)]) == ()


@pytest.mark.parametrize("text", SOMETHING_ELSE)
def test_such_a_day_bears_out_no_reading_that_names_it(text: str) -> None:
    assert delivery_word_days([_page(text)]) == frozenset()


def test_the_day_of_the_notice_counts_beside_the_day_of_the_deposit() -> None:
    """§ 181 Abs. 1 S. 4 ZPO: served when the notice was left, though the document was deposited a day later."""
    text = (
        "Niedergelegt am 13.11.2026 bei der Postfiliale am Markt. Die Benachrichtigung über die Niederlegung wurde am\n"
        "12.11.2026 in Ihren Briefkasten eingelegt."
    )
    assert stated_delivery_days([_page(text)]) == (DAY,)
    assert delivery_word_days([_page(text)]) == {DAY}


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("Zustellung durch Niederlegung am 12.11.2026 bei der Postfiliale\nAusgehändigt am 16.11.2026", ()),
        ("Niederlegung 12.11.2026\nErhalten am 16.11.2026", ()),
        (
            "Eine Mitteilung über die Niederlegung wurde am 12.11.2026 hinterlassen.\n"
            "Das Schriftstück wurde Ihnen am 16.11.2026 persönlich ausgehändigt.",
            (DAY,),
        ),
    ],
)
def test_a_deposited_letter_was_not_served_on_the_day_it_was_collected(
    text: str, days: tuple[date, ...]
) -> None:
    """… whenever the person fetched it, on another page of the letter either."""
    first, _, last = text.partition("\n")
    for pages in ([_page(text)], [_page(first), (2, last, [], "text")]):
        assert stated_delivery_days(pages) == days
        assert date(2026, 11, 16) not in delivery_word_days(pages)


@pytest.mark.parametrize(
    ("text", "days"),
    [
        # the reader's earlier day counts, the claimant's later one never does …
        ("an Klägervertreter am 18.11.2026\nZugestellt an Beklagten am 12.11.2026", {12}),
        ("Zugestellt an die Klägerin am 18.11.2026\nZugestellt an den Beklagten am 12.11.2026", {12}),
        # … and with the claimant's earlier the letter may be either's: both are given, the engine counts from neither
        ("Zugestellt an die Klägerin am 10.11.2026\nZugestellt an den Beklagten am 12.11.2026", {10, 12}),
        ("Partei   Zugestellt am\nHerr Jan Muster   23.11.2026\nFrau Mara Muster   19.11.2026", {19, 23}),
        # two notes, or a note beside another word for the service
        (
            "Ersatzzustellung am 12.11.2026.\n\nDas Schriftstück wurde am 10.11.2026 Ihrem Vater übergeben.",
            {10, 12},
        ),
        (
            "Ihnen zugestellt am 10.11.2026, erneut am 11.11.2026.\nErsatzzustellung am 16.11.2026",
            {10, 11, 16},
        ),
    ],
)
def test_a_day_left_out_never_leaves_a_later_one_to_count_from(text: str, days: set[int]) -> None:
    assert set(stated_delivery_days([_page(text)])) == {date(2026, 11, day) for day in days}


@pytest.mark.parametrize(
    "text",
    [
        "Zugestellt an Beklagten am 12.11.2026 und an Klägervertreter am 18.11.2026",
        "Zugestellt am 18.11.2026 an den Kläger, am 12.11.2026 an den Beklagten.",
    ],
)
def test_of_both_parties_days_in_one_line_only_the_reader_s_bears_out_a_reading(text: str) -> None:
    assert stated_delivery_days([_page(text)]) == ()
    assert delivery_word_days([_page(text)]) == {DAY}


def test_a_note_in_a_page_s_hidden_text_is_never_read() -> None:
    page_with_hidden = Page(
        page=1,
        width=595,
        height=842,
        text_source="text",
        doc_id="doc_x",
        image_path="",
        text="Beschluss",
        hidden="Ersatzzustellung am 12.11.2026",
    )
    assert stated_delivery_days([page_with_hidden]) == ()


@pytest.mark.slow  # times its own growth (helpers_timing): a wall-clock ratio
@pytest.mark.parametrize(
    "unit",
    [
        "Ersatzzustellung am 12.11.2026 ",
        "Widerspruch Zustellung am 12.11.2026 ",
        "Der Bescheid vom 02.11.2026 wurde am 12.11.2026 ",
        "Das Schreiben wurde Ihrer in der Wohnung am 12.11.2026 ",
        "Mitteilung über die Niederlegung am 12.11.2026 ",
        "Zugestellt am   ",
        "an Ihren in der Wohnung ",
        "Ersatzzustellung (§ 1 a",
        "\n",
        "Zugestellt am 12.11.2026 der Mutter der ",
        "zugestellt am 12.11.2026, am 13.11.2026 ",
        "spätestens am\n",
        "wurde durch Niederlegung ",
        "Zugestellt am\n12.11.2026\n",
        "Zugestellt am\nHerr Muster   12.11.2026\n",
        "Zugestellt am   12.11.2026\n",
        "12.11.2026 der Briefkasten Einwurf ",
        "ab" + " " * 40,
        "Zustellung am Montag, den 16.11.2026 zugestellt durch Übergabe ",
    ],
)
def test_a_page_full_of_notes_takes_linear_time(unit: str) -> None:
    def read(text: str) -> None:
        delivery_word_days([_page(text)])  # stated_delivery_days among them

    assert_linear(lambda size: unit * size, 400, read)


# --------------------------------------------------------------------------------------------------
# A day of service is never a second due date
# --------------------------------------------------------------------------------------------------


def _due_days(text: str) -> list[str | None]:
    return [statement.spec.date for statement in letter_statements([_page(text)]) if statement.spec.date]


NO_DUE_DAY = [
    "Hinweise zum Einspruch stehen auf der Rückseite\nErsatzzustellung am Donnerstag, 12.11.2026: niemand angetroffen.",
    "Zahlen Sie den Betrag oder erheben Sie Widerspruch\nZustellung: am 12.11.2026 durch Übergabe an die Schuldnerin",
    "Betrag fällig\nZugestellt am: 12.11.2026",
]
STILL_A_DUE_DAY = [
    "Legen Sie den Widerspruch spätestens am 12.11.2026 ein",
    "Widerspruch nach Zustellung, spätestens am 12.11.2026",
    "Widerspruch, zwei Wochen ab Zustellung: 12.11.2026",
    "Der Widerspruch muss bis 12.11.2026 in den Briefkasten des Gerichts eingelegt sein",
    "Zahlbar am 12.11.2026, Zustellung durch Boten",
    "Zahlbar bei Übergabe am 12.11.2026",
    "Zahlbar bis 12.11.2026\nZugestellt am 12.11.2026",
    "Ihr Widerspruch muss nach Zustellung dieses Bescheids spätestens am 12.11.2026 der Behörde zugegangen sein.",
    "Der Widerspruch ist nach der Zustellung einzulegen und muss dem Bürgeramt spätestens am 12.11.2026 zugegangen sein.",
    "Der Betrag von 35,00 EUR ist zahlbar bei\nZustellung am 12.11.2026.",
    "Zahlbar bei Zustellung\nZustellung am 12.11.2026",
    "Bitte zahlen Sie die Kaution von 300,00 EUR in bar\n"
    "Übergeben Sie den Betrag am 12.11.2026 an die Mitarbeiterin der Hausverwaltung.",
]


@pytest.mark.parametrize("text", NO_DUE_DAY)
def test_the_day_of_service_under_a_line_about_the_remedy_is_no_due_date(text: str) -> None:
    assert _due_days(text) == []


@pytest.mark.parametrize("text", STILL_A_DUE_DAY)
def test_a_last_day_near_words_for_the_service_stays_a_due_date(text: str) -> None:
    assert _due_days(text) == ["2026-11-12"]


# --------------------------------------------------------------------------------------------------
# Counting from it
# --------------------------------------------------------------------------------------------------


def _court_objection(*lines: str, anchor: str = "receipt", arrived: str | None = None) -> ComputationReceipt:
    """The two weeks to object to a court's letter of Fri 6 Nov 2026, computed as the app does."""
    reading = DocumentExtraction.model_validate(
        {
            "kind": "authority_letter",
            "title": "Court letter",
            "summary": "s",
            "explanation": "e",
            "sender": {"name": "Amtsgericht Musterhafen", "kind": "authority"},
            "document_date": "2026-11-06",
        }
    )
    document = Document(
        id="doc_x",
        filename="x.pdf",
        mime="application/pdf",
        sha256="0" * 64,
        received_date=arrived,
        created_at="2026-11-19T09:00:00Z",
        updated_at="2026-11-19T09:00:00Z",
    )
    pages = [page("Amtsgericht Musterhafen", "Datum: 06.11.2026", *lines)]
    ctx = rule_context(
        None, document, reading, date(2026, 11, 19), filed_as="court_payment_order", pages=pages
    )
    spec = DateSpec.model_validate(
        {"type": "relative", "amount": 2, "unit": "weeks", "anchor": anchor, "nature": "objection"}
    )
    return compute_due(spec, ctx)


@pytest.mark.parametrize("anchor", ["receipt", "deemed_delivery", "document_date"])
def test_a_payment_order_counts_from_the_note_whatever_the_reading_counts_from(anchor: str) -> None:
    """Dated Fri 6 Nov 2026, served Thu 12 Nov: two weeks end on Thu 26 Nov (§ 692 Abs. 1 Nr. 3 ZPO), not on the 20th."""
    note = "Ersatzzustellung am Donnerstag, 12.11.2026: Übergabe an Ihren Vater"
    receipt = _court_objection("Mahnbescheid", note, anchor=anchor)
    assert receipt.due_date == "2026-11-26"
    assert from_stated_delivery(receipt)  # so the app does not ask for the date on the envelope


@pytest.mark.parametrize(
    ("lines", "arrived", "expected"),
    [
        # each party's two weeks run from its own service (§ 339 Abs. 1 ZPO): Thu 12 Nov, never the claimant's Wed 18 Nov
        (
            ("Zugestellt an Klägervertreter am 18.11.2026", "Zugestellt an Beklagten am 12.11.2026"),
            None,
            ("2026-11-26", "medium"),
        ),
        # the claimant's day alone settles nothing: the letter's date, asking — or the day the person entered
        (("Zugestellt an Klägervertreter am 10.11.2026",), None, ("2026-11-20", "low")),
        (("Zugestellt an Klägervertreter am 10.11.2026",), "2026-11-12", ("2026-11-26", "medium")),
    ],
)
def test_a_judgment_counts_from_the_reader_s_own_service(
    lines: tuple[str, ...], arrived: str | None, expected: tuple[str, str]
) -> None:
    receipt = _court_objection("Versäumnisurteil", *lines, arrived=arrived)
    assert (receipt.due_date, receipt.confidence) == expected


FROM_LETTER = "2026-12-07"  # a month from Fri 6 Nov 2026 is Sun 6 Dec
STAMP = page("Kopie des Umschlags", "zugestellt am 11.11.2026")


@pytest.mark.parametrize(
    ("pages", "arrived", "due"),
    [
        ([served(ZUSTELLUNG), STAMP], None, "2026-12-11"),  # a month from Wed 11 Nov 2026
        ([served(ZUSTELLUNG), STAMP], "2026-11-14", "2026-12-11"),  # the earlier of the two days counts
        ([served(ZUSTELLUNG), STAMP], "2026-11-10", "2026-12-10"),
        # not served by a yellow envelope, two days, more than a week after the letter's date
        ([plain(ZUSTELLUNG), STAMP], None, FROM_LETTER),
        ([served(ZUSTELLUNG), STAMP, page("zugestellt am 10.11.2026")], None, FROM_LETTER),
        ([served(ZUSTELLUNG), page("zugestellt am 16.11.2026")], None, FROM_LETTER),
    ],
)
def test_the_check_on_a_formally_served_letter_starts_on_the_day_of_service_it_states(
    pages: list[PageInput], arrived: str | None, due: str
) -> None:
    [(verified, result)] = computed(blank(), pages, arrived)
    assert (verified.slot_key, result.due_date) == (CHECK_SLOT, due)
    assert result.receipt.confidence == "low"


@pytest.mark.parametrize(
    "line",
    [
        "Die Belege müssen dem Bürgeramt spätestens am 20.11.2026 zugegangen sein.",
        "Übergeben Sie die Chipkarte am 20.11.2026 an die Mitarbeiterin am Empfang.",
        "Das Urteil wurde am 16.11.2026 dem Geschäftsführer der Klägerin übergeben.",
        "Zugestellt am:\nTermin:   Dienstag, 17.11.2026, 10:00 Uhr",
    ],
)
def test_a_period_from_arrival_keeps_the_letter_s_date_beside_such_a_day(line: str) -> None:
    [(_, result)] = computed(from_receipt(ZUSTELLUNG), [plain(line, "", ZUSTELLUNG)], None)
    assert (result.due_date, result.receipt.confidence) == (FROM_LETTER, "low")
    assert not from_stated_delivery(result.receipt)  # so the app asks when the letter came


@pytest.mark.parametrize("line", ["Übergabe am 16.11.2026", "Empfang am 19.11.2026"])
def test_a_line_about_a_flat_or_a_reception_never_moves_the_deadline_unseen(line: str) -> None:
    """Such a line reads like the note of a delivery: the notice counted from the letter's date stands against it."""
    [(_, result)] = computed(from_receipt(ZUSTELLUNG), [plain(line, "", ZUSTELLUNG)], None)
    assert (result.due_date, result.receipt.confidence, result.conflict) == (FROM_LETTER, "low", True)


@pytest.mark.parametrize(
    "line",
    [
        "Ihnen zugestellt am 10.11.2026, der Beschluss wurde am 16.11.2026 der Mutter des Kindes übergeben.",
        "Zugestellt am 10.11.2026 durch Einlegen in den Briefkasten. "
        "Der Bescheid wurde am 16.11.2026 Ihrer Tochter nochmals ausgehändigt.",
    ],
)
def test_the_reading_s_own_day_stands_beside_the_other_side_s_later_one(line: str) -> None:
    reading = from_receipt(ZUSTELLUNG)
    spec = reading.items[0].date
    assert spec is not None
    spec.anchor_date = "2026-11-10"
    [(_, result)] = computed(reading, [plain(ZUSTELLUNG, "", line)], None)
    assert result.due_date == "2026-12-10"  # a month from Tue 10 Nov 2026
