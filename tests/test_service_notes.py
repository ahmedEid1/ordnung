"""The day a letter was formally served, as its server's note writes it (``ordnung.ingest.service_notes``, §§ 177-181
ZPO): found in the note's own words, never in a rule, a plan or another thing's handover; never a second due date; and
the start of the to-do code files for an incomplete reading. All letters are invented."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from helpers_timing import assert_linear
from ordnung.ingest.conflicts import letter_statements
from ordnung.ingest.gaps import CHECK_SLOT, start_variants, stated_start
from ordnung.ingest.plan import rule_context
from ordnung.ingest.service_notes import served_days
from ordnung.ingest.stated_days import delivery_word_days, stated_delivery_days
from ordnung.ingest.verify import PageInput
from ordnung.models import DateSpec, Document, DocumentExtraction, Page
from ordnung.rules import RuleContext, compute_due
from ordnung.rules.deadlines import from_stated_delivery
from test_reading_gaps import blank, page
from test_reading_gaps_known_limits import (
    BEKANNTGABE,
    NO_START,
    ZUSTELLUNG,
    computed,
    from_receipt,
    plain,
    served,
)

DAY = date(2026, 11, 12)


def _page(text: str) -> PageInput:
    return (1, text, [], "text")


# --------------------------------------------------------------------------------------------------
# The server's note
# --------------------------------------------------------------------------------------------------

SERVED = [
    # substituted service by name, in any order, with the provision, a time, a weekday, over a line's end
    "Ersatzzustellung am 12.11.2026",
    "Ersatzzustellung am Donnerstag, den 12.11.2026, 9:05 Uhr: In der Wohnung wurde niemand angetroffen.",
    "Ersatzzustellung nach § 178 Abs. 1 Nr. 2 ZPO am\nDonnerstag, 12. November 2026",
    "Ersatzzustellung (§ 180 ZPO) erfolgt am 12.11.2026 gegen 9 Uhr",
    "Ersatzzustellung durch Einlegen in den Hausbriefkasten am 12.11.2026",
    "Ersatzzustellung erfolgte ausweislich der Zustellungsurkunde am 12.11.2026",
    "Ersatzzustellung an Ihre Lebensgefährtin, Frau Dr. Ina Muster, am 12.11.2026",
    "Der Beschluss wurde am 12.11.2026 um 9.05 Uhr im Wege der Ersatzzustellung Ihrem Vater\nausgehändigt.",
    "Tag der Ersatzzustellung: 12.11.2026",
    # the service with how it was done, before the day or after it
    "Zustellung: am Do., 12.11.2026 durch Übergabe an die Empfängerin selbst",
    "Zustellung am 12.11.2026, 9:05 Uhr, durch Einlegen in den zum Geschäftsraum\ngehörenden Briefkasten",
    "Zustellung am 12.11.2026: Annahme verweigert, Sendung in der Wohnung zurückgelassen",
    "Art der Zustellung: Aushändigung an Ihren Sohn am 12.11.2026",
    "Die Zustellung ist durch Übergabe an eine in Ihrer Kanzlei beschäftigte Person am\n12.11.2026 erfolgt.",
    "Zugestellt durch Einwurf in den zur Wohnung gehörenden\nBriefkasten am 12.11.2026",
    # … or in the past tense about the document
    "Die Zustellung dieses Bescheides erfolgte am 12.11.2026.",
    "Die Zustellung des Urteils ist am 12.11.2026 bewirkt worden.",
    "Zustellung: am 12.11.2026",
    "Die Zustellung erfolgte am 12.11.2026.",
    # the document handed over to someone who may take it, put in the letter box, left behind (§§ 177-180 ZPO)
    "Das Schriftstück wurde am 12.11.2026 gegen 9 Uhr Ihrem Mitbewohner, Herrn Muster, übergeben.",
    "Am 12.11.2026 ist der Umschlag einer in Ihrem Haushalt lebenden Angehörigen\nausgehändigt worden.",
    "Ich habe die Ausfertigung am 12.11.2026 der Ehefrau des Schuldners übergeben.",
    "Weil niemand öffnete, wurde das Schriftstück am 12.11.2026 in den zur Wohnung gehörenden\nBriefkasten eingelegt.",
    "Übergeben am 12.11.2026 um 9:05 Uhr an den Ehemann der Adressatin",
    "Ausgehändigt an den Empfänger persönlich am 12.11.2026",
    # the deposit: the day its notice was left (§ 181 ZPO)
    "Niederlegung beim Amtsgericht. Der Benachrichtigungsschein über die Niederlegung wurde am 12.11.2026\n"
    "an der Wohnungstür angeheftet.",
    "Am 12.11.2026 haben wir eine Mitteilung über die Niederlegung in Ihren Briefkasten gelegt.",
    "Niederlegung bei der Postfiliale am Markt, Benachrichtigung am 12.11.2026",
    # the refusal (§ 179 ZPO)
    "Die Annahme des Schriftstücks wurde am 12.11.2026 ohne Grund verweigert; es wurde vor Ort zurückgelassen.",
    "Annahmeverweigerung am 12.11.2026, Schriftstück zurückgelassen (§ 179 ZPO)",
    # a label and its value: two cells, two lines, a column under its heading, with a time
    "Ersatzzustellung am   12.11.2026",
    "Ersatzzustellung am\nDonnerstag, 12.11.2026, 9:05 Uhr",
    "Zugestellt am:   12.11.2026, 9:05 Uhr",
    "Erlassen am   Ersatzzustellung am\n06.11.2026   12.11.2026",
    "Musterweg 3   Zustellung (§ 180 ZPO)\n12345 Musterstadt   12.11.2026",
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
    "Das Schriftstück gilt an dem Tag als zugestellt, an dem die Mitteilung über die Niederlegung abgegeben wurde.\n"
    "Stand: 12.11.2026",
    "Angenommen, das Schriftstück wurde am 12.11.2026 Ihrem Vater übergeben: Dann läuft die Frist ab diesem Tag.",
    # still to come, planned, tried, failed, a condition
    "Die Zustellung wird am 12.11.2026 durch Übergabe an Ihren Vertreter erfolgen.",
    "Voraussichtliche Zustellung am 12.11.2026 durch Einwurf in den Briefkasten",
    "Zustellversuch am 12.11.2026: Empfänger nicht angetroffen",
    "Ersatzzustellung am 12.11.2026 nicht möglich",
    "Zustellung am 12.11.2026 durch Übergabe an den Schuldner gescheitert",
    "Erfolglose Zustellung am 12.11.2026 durch Übergabe an den Empfänger",
    "Falls das Schriftstück am 12.11.2026 Ihrem Ehemann übergeben wurde, melden Sie sich.",
    "Der Bescheid soll am 12.11.2026 Ihrer Mutter übergeben worden sein.",
    "Das Schriftstück muss am 12.11.2026 in den Briefkasten des Gerichts eingelegt werden.",
    # another thing's delivery or handover, an appointment
    "Zustellung: am 12.11.2026 per Paketdienst",
    "Zustellung am 12.11.2026 zwischen 10:00 und 14:00 Uhr durch unseren Fahrer",
    "Zustellung der Gartenmöbel am 12.11.2026 durch Übergabe an Ihre Tochter",
    "Zustellung am 12.11.2026 per Einwurf-Einschreiben",
    "Versand   Zustellung\n09.11.2026   12.11.2026",
    "Zustellung   12.11.2026",
    "Die Schlüssel wurden am 12.11.2026 Ihrem Ehemann übergeben.",
    "Schlüssel: Übergeben am 12.11.2026 an Ihre Ehefrau",
    "Die Wohnung wurde am 12.11.2026 der Mieterin übergeben.",
    "Übergabe am 12.11.2026 an Ihre Mitarbeiterin (Laptop, Diensthandy)",
    "Übergabe am   12.11.2026, 10:00 Uhr",
    "Die Annahme der Ware wurde am 12.11.2026 verweigert. Wir berechnen Ihnen die Lieferung.",
    "Kosten der Zustellung am 12.11.2026: 3,50 EUR",
    # handed to the post, the sender's own people or a neighbour (no service under § 178 ZPO)
    "Das Schriftstück wurde am 12.11.2026 der Post zur Zustellung an Ihre Ehefrau übergeben.",
    "Ihr Schreiben wurde am 12.11.2026 unserem Mitarbeiter übergeben.",
    "Die Sendung wurde am 12.11.2026 Ihrer Nachbarin, Frau Muster, übergeben.",
    "Übergeben am 12.11.2026 an den Kurierdienst für Ihren Ehemann",
    # served on a party that may be the other side: each party's period runs from its own day
    "Zustellung am 12.11.2026 an den Kläger",
    "Das Urteil wurde am 12.11.2026 der Beklagten übergeben.",
    # the deposit itself, the pick-up, an office laid down
    "Niedergelegt am 12.11.2026 beim Amtsgericht Musterstadt",
    "Zustellung durch Niederlegung am 12.11.2026",
    "Ersatzzustellung durch Niederlegung am 12.11.2026",
    "Das Schriftstück wurde am 12.11.2026 bei der Postfiliale niedergelegt und Ihnen damit zugestellt.",
    "Sie haben das niedergelegte Schriftstück am 12.11.2026 abgeholt.",
    "Mitteilung über die Niederlegung des Mandats am 12.11.2026",
    # two days, the document's own date
    "Ersatzzustellung am 12.11.2026 oder am 13.11.2026",
    "Ersatzzustellung\nBescheid vom 12.11.2026",
    "Ersatzzustellung vom 12.11.2026",
]


@pytest.mark.parametrize("text", NOT_SERVED)
def test_no_day_of_service_where_no_note_names_one(text: str) -> None:
    assert stated_delivery_days([_page(text)]) == ()


def test_the_day_of_the_notice_counts_beside_the_day_of_the_deposit() -> None:
    """§ 181 Abs. 1 S. 4 ZPO: served when the notice was left, though the document was deposited a day later — and a
    reading that names the day of the deposit is not grounded by it, with the letter's date or without."""
    text = (
        "Niedergelegt am 13.11.2026 bei der Postfiliale am Markt. Die Benachrichtigung über die Niederlegung wurde am\n"
        "12.11.2026 in Ihren Briefkasten eingelegt."
    )
    assert served_days(text).deposited == {date(2026, 11, 13)}
    assert stated_delivery_days([_page(text)]) == (DAY,)
    assert delivery_word_days([_page(text)]) == {DAY}


def test_another_documents_service_only_grounds_a_day_the_reading_names() -> None:
    """A sentence that dates the document it is about may tell of another one: such a day is never the letter's own
    stated day, only one a reading's day is held against."""
    text = "Der Kostenbescheid vom 02.11.2026 wurde am 12.11.2026 Ihrer Ehefrau übergeben."
    assert stated_delivery_days([_page(text)]) == ()
    assert DAY in delivery_word_days([_page(text)])


def test_two_different_days_of_service_are_both_reported() -> None:
    """… so the engine settles on neither and keeps the letter's date."""
    text = "Ersatzzustellung am 12.11.2026.\n\nDas Schriftstück wurde am 10.11.2026 Ihrem Vater übergeben."
    assert set(stated_delivery_days([_page(text)])) == {DAY, date(2026, 11, 10)}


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


# --------------------------------------------------------------------------------------------------
# A day beside the same words that is something else: counted from it, a deadline would come out too late
# --------------------------------------------------------------------------------------------------

SOMETHING_ELSE = {
    "a request": [
        "Übergeben Sie Diensthandy und Zugangskarte am 12.11.2026 an die Mitarbeiterin im Personalbüro.",
        "Übergeben Sie den ausgefüllten Bogen am Donnerstag, 12.11.2026, an den Mitarbeiter am Empfang.",
        "Händigen Sie das Schreiben am 12.11.2026 Ihrem Sohn aus.",
        "Bitte das Schreiben am 12.11.2026 persönlich übergeben",
    ],
    "still to be done": [
        "Der Umschlag mit den Chipkarten ist am 12.11.2026 der Mitarbeiterin am Empfang zu übergeben.",
        "Das Schreiben ist am 12.11.2026 Ihren Eltern auszuhändigen.",
        "Rückgabe der Chipkarten am 12.11.2026 durch Einwurf in den Briefkasten der Verwaltung",
        "Der Betrag ist zahlbar bei\nZustellung am 12.11.2026.",
        "Das Original erhalten Sie am 12.11.2026 per Boten.",
        "Die Zustellung erfolgt am 12.11.2026 durch Einwurf in Ihren Briefkasten.",
    ],
    "a last day": [
        "Die Belege müssen dem Bürgeramt spätestens am 12.11.2026 zugegangen sein.",
        "Die Belege müssen dem Bürgeramt am 12.11.2026 zugegangen sein.",
        "Die Belege müssen dem Bürgeramt spätestens\nam 12.11.2026 zugegangen sein.",
        "Ihr Widerspruch muss zwei Wochen nach Zustellung, spätestens am 12.11.2026, bei uns eingeworfen sein.",
        "Geben Sie die Belege spätestens am 12.11.2026 durch Einwurf in den Hausbriefkasten des Bürgeramts ab.",
        "Letzter Tag der Zustellung: 12.11.2026",
    ],
    "another letter box, a second copy": [
        "Das Schreiben wurde am 12.11.2026 in den Briefkasten der Hausverwaltung eingeworfen.",
        "Das Schreiben wurde am 12.11.2026 in unseren Briefkasten eingeworfen.",
        "Der Bescheid wurde am 12.11.2026 Ihrer Tochter nochmals ausgehändigt.",
        "Eine Kopie dieses Schreibens geht Ihnen am 12.11.2026 zusätzlich per Boten zu.",
    ],
    "the other side": [
        "Das Urteil wurde am 12.11.2026 dem Geschäftsführer der Klägerin übergeben.",
        "Der Beschluss wurde am 12.11.2026 dem Ehemann der Antragstellerin ausgehändigt.",
        "Der Beschluss wurde am 12.11.2026 der Mutter des Kindes übergeben.",
        "Der Beschluss wurde am 12.11.2026 dem Ehemann übergeben.",
        "Die Ausfertigung wurde am 12.11.2026 der Mitarbeiterin des Jugendamts ausgehändigt.",
        "Das Urteil ist der Klägerin am 12.11.2026 zugestellt worden.",
        "Zustellung am 12.11.2026 durch Übergabe an Frau Rechtsanwältin Muster für die Klägerin",
        "Ersatzzustellung am 12.11.2026 beim Kläger",
        # in a family court's order the letter may be the applicant's
        "Beschluss in der Familiensache\n\nDer Beschluss wurde am 12.11.2026 der Antragsgegnerin übergeben.",
    ],
    "it failed": [
        "Zustellung am 12.11.2026 durch Übergabe an den Adressaten blieb ohne Erfolg.",
        "Zustellung am 12.11.2026: niemand angetroffen, Einlegen in den Briefkasten nicht möglich.",
    ],
}


@pytest.mark.parametrize("text", [text for texts in SOMETHING_ELSE.values() for text in texts])
def test_a_day_beside_a_delivery_word_that_is_something_else_is_no_day_of_service(text: str) -> None:
    assert stated_delivery_days([_page(text)]) == ()
    assert delivery_word_days([_page(text)]) == frozenset()  # nor for a reading that names it


STILL_SERVED = [
    # the reason for a substituted service is no failure
    "Zugestellt am 12.11.2026 - Übergabe nicht möglich, in den Hausbriefkasten eingelegt",
    "Zugestellt am 12.11.2026 durch Einwurf, da persönliche Übergabe nicht möglich",
    # served by a deposit: the sender has the day from the deed of service, which names the notice's
    "Der Bescheid wurde Ihnen durch Niederlegung am 12.11.2026 zugestellt.",
    "Der Bescheid wurde Ihnen am 12.11.2026 durch Niederlegung zugestellt.",
    "Zugestellt durch Niederlegung am 12.11.2026",
    "Zustellart: Niederlegung, Zustelldatum: 12.11.2026",
    "Eine Mitteilung über die Niederlegung wurde am 12.11.2026 an der Wohnungstür angeheftet.",
    # what another line asks for is none of the note's
    "Bitte beachten Sie die Rückseite\nErsatzzustellung am 12.11.2026",
    "Ersatzzustellung am 12.11.2026\nDer Einspruch ist binnen zwei Wochen einzulegen.",
    "Ersatzzustellung am 12.11.2026\nIn dem Rechtsstreit der Klägerin Ina Muster gegen Sie",
    # the reader, whatever the sentence names beside
    "Auf Antrag der Gläubigerin wurde Ihnen das Schriftstück am 12.11.2026 persönlich übergeben.",
    "Dieses Schreiben erhalten Sie am 12.11.2026 durch Boten.",
    "Übergeben am 12.11.2026 an Ihre Mutter",
    "Mahnbescheid\n\nDas Schriftstück wurde am 12.11.2026 der Antragsgegnerin übergeben.",
]


@pytest.mark.parametrize("text", STILL_SERVED)
def test_the_words_around_a_note_don_t_take_its_day_away(text: str) -> None:
    assert stated_delivery_days([_page(text)]) == (DAY,)


COLLECTED = date(2026, 11, 16)


@pytest.mark.parametrize(
    ("text", "days"),
    [
        # only the deposit's own day beside it: the letter's date stays the start
        ("Zustellung durch Niederlegung am 12.11.2026 bei der Postfiliale\nAusgehändigt am 16.11.2026", ()),
        (
            "Niedergelegt am 12.11.2026 bei der Postagentur.\n"
            "Das Schriftstück wurde am 16.11.2026 der Empfängerin ausgehändigt.",
            (),
        ),
        ("Niederlegung 12.11.2026\nErhalten am 16.11.2026", ()),
        (
            "Eine Mitteilung über die Niederlegung wurde am 12.11.2026 hinterlassen. "
            "Das Schriftstück wurde Ihnen am 16.11.2026 persönlich ausgehändigt.",
            (DAY,),
        ),
        ("Zugestellt durch Niederlegung am 12.11.2026\nErhalten am 16.11.2026", (DAY,)),
        # the rule a notice explains deposits nothing
        (
            "Bei Zustellung durch Niederlegung beginnt die Frist mit der Mitteilung.\n"
            "Übergeben am 12.11.2026 an Ihren Ehemann",
            (DAY,),
        ),
    ],
)
def test_a_deposited_letter_was_not_served_on_the_day_it_was_collected(
    text: str, days: tuple[date, ...]
) -> None:
    """§ 181 Abs. 1 S. 4 ZPO: the day the notice was left counts, whenever the person fetched the letter — and no
    reading that names the later day is borne out by it, on another page of the letter either."""
    assert stated_delivery_days([_page(text)]) == days
    assert COLLECTED not in delivery_word_days([_page(text)])
    first, _, last = text.partition("\n")
    if last:
        assert COLLECTED not in delivery_word_days([_page(first), (2, last, [], "text")])


@pytest.mark.slow  # times its own growth (helpers_timing): a wall-clock ratio
@pytest.mark.parametrize(
    "unit",
    [
        "Ersatzzustellung am 12.11.2026 ",
        "Widerspruch Zustellung am 12.11.2026 ",
        "Der Bescheid vom 02.11.2026 wurde am 12.11.2026 ",
        "Mitteilung über die Niederlegung am 12.11.2026 ",
        "Zugestellt am   ",
        "an Ihren in der Wohnung ",
        "Ersatzzustellung (§ 1 a",
        "\n",
        "Übergeben Sie das Schreiben am 12.11.2026 an die ",
        "Zugestellt am 12.11.2026 der Mutter der ",
        "zugestellt am 12.11.2026, am 13.11.2026 ",
        "spätestens am\n",
        "wurde durch Niederlegung ",
        "Zugestellt am\n12.11.2026\n",
        "Zugestellt am   12.11.2026\n",
        "12.11.2026 der Briefkasten Einwurf ",
        "ab" + " " * 40,
    ],
)
def test_a_page_full_of_notes_takes_linear_time(unit: str) -> None:
    def read(text: str) -> None:
        delivery_word_days([_page(text)])  # stated_delivery_days among them

    assert_linear(lambda size: unit * size, 400, read)


@pytest.mark.slow  # times its own growth (helpers_timing): a wall-clock ratio
def test_a_line_full_of_days_beside_delivery_words_takes_linear_time() -> None:
    """Each day looks only at the words right before it and at the delivery words next to it, not at the whole line."""

    def read(text: str) -> None:
        delivery_word_days([_page(text)])

    assert_linear(
        lambda size: "Zustellung am Montag, den 16.11.2026 zugestellt durch Übergabe " * size, 400, read
    )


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
# Counting from it: a court's order, and the to-do code files for an incomplete reading
# --------------------------------------------------------------------------------------------------

ORDER = (
    "Amtsgericht Musterhafen",
    "Frau Mara Probe",
    "Datum: 06.11.2026",
    "Mahnbescheid",
    "Hinweise zum Widerspruch stehen auf der Rückseite",
    "Ersatzzustellung am Donnerstag, 12.11.2026: Übergabe an Ihren Vater",
)


@pytest.mark.parametrize("anchor", ["receipt", "deemed_delivery", "document_date"])
def test_a_payment_order_counts_from_the_note_whatever_the_reading_counts_from(anchor: str) -> None:
    """Dated Fri 6 Nov 2026, served Thu 12 Nov: two weeks end on Thu 26 Nov (§ 692 Abs. 1 Nr. 3 ZPO), not on the 20th."""
    reading = DocumentExtraction.model_validate(
        {
            "kind": "authority_letter",
            "title": "Payment order",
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
        created_at="2026-11-13T09:00:00Z",
        updated_at="2026-11-13T09:00:00Z",
    )
    ctx = rule_context(
        None, document, reading, date(2026, 11, 13), filed_as="court_payment_order", pages=[page(*ORDER)]
    )
    spec = DateSpec.model_validate(
        {
            "type": "relative",
            "amount": 2,
            "unit": "weeks",
            "anchor": anchor,
            "anchor_date": "2026-11-12" if anchor == "receipt" else None,
            "nature": "objection",
            "legal_basis": "§ 692 ZPO",
        }
    )
    receipt = compute_due(spec, ctx)
    assert receipt.due_date == "2026-11-26"
    assert from_stated_delivery(receipt)


def _check(pages: list[PageInput], arrived: str | None = None) -> Any:
    """The to-do code files for an almost blank reading of the letter, computed as the app does."""
    [(verified, result)] = computed(blank(), pages, arrived)
    assert verified.slot_key == CHECK_SLOT
    return result


FROM_LETTER = "2026-12-07"  # a month from Fri 6 Nov 2026 is Sun 6 Dec
FROM_SERVICE = "2026-12-14"  # a month from Thu 12 Nov is Sat 12 Dec
STAMP = page("Kopie des Umschlags", "zugestellt am 12.11.2026")


@pytest.mark.parametrize("notice", [ZUSTELLUNG, BEKANNTGABE])
def test_the_check_on_a_served_letter_counts_from_the_day_the_letter_states(notice: str) -> None:
    result = _check([served(notice), STAMP])
    assert result.due_date == FROM_SERVICE
    assert from_stated_delivery(result.receipt)  # so the app does not ask for the date on the envelope
    [note] = [warning for warning in result.receipt.warnings if "yellow envelope" in warning]
    assert "Thu 12 Nov 2026" in note and "Until you enter it" not in note


def test_the_check_on_another_letter_counts_from_it_when_its_notice_counts_from_service() -> None:
    assert _check([plain(ZUSTELLUNG), STAMP]).due_date == FROM_SERVICE


@pytest.mark.parametrize(
    "pages",
    [
        [plain(NO_START), STAMP],  # the notice names no start
        [served(ZUSTELLUNG)],  # no day stated
        [served(ZUSTELLUNG), page("zugestellt am 24.11.2026")],  # more than two weeks after the letter's date
        [served(ZUSTELLUNG), page("zugestellt am 02.11.2026")],  # before it: another document's
        [served(ZUSTELLUNG), STAMP, page("zugestellt am 10.11.2026")],  # two days
        [served(ZUSTELLUNG), page("Die Zustellung wird am 12.11.2026 erfolgen.")],  # still to come
    ],
    ids=["no-start", "unstated", "too-late", "before", "two-days", "to-come"],
)
def test_the_check_keeps_the_letter_s_date_when_no_one_day_of_service_is_stated(
    pages: list[PageInput],
) -> None:
    assert _check(pages).due_date == FROM_LETTER


@pytest.mark.parametrize(
    ("arrived", "due"),
    [
        ("2026-11-10", "2026-12-10"),  # the earlier day the person entered
        ("2026-11-14", FROM_SERVICE),  # the earlier day the letter states
        ("2026-11-30", FROM_SERVICE),
        ("2026-11-06", FROM_LETTER),
    ],
)
def test_the_earlier_of_the_stated_and_the_entered_day_counts(arrived: str, due: str) -> None:
    result = _check([served(ZUSTELLUNG), STAMP], arrived)
    assert result.due_date == due
    assert not any("we still count from the letter's date" in warning for warning in result.receipt.warnings)


def test_the_letter_s_notice_counts_from_the_stated_day_beside_the_reading_s_own_date() -> None:
    """Served Wed 18 Nov, twelve days after the letter's date: the notice set beside the reading's date starts on that
    day too, so the two agree — it would end eleven days earlier from the letter's date and be called a second date."""
    [(_verified, result)] = computed(
        from_receipt(ZUSTELLUNG), [plain(ZUSTELLUNG), page("zugestellt am 18.11.2026")], None
    )
    assert (result.due_date, result.conflict) == ("2026-12-18", False)


def _spec(text: str = ZUSTELLUNG, **changes: Any) -> DateSpec:
    fields = {
        "type": "relative",
        "anchor": "explicit_date",
        "anchor_date": "2026-11-06",
        "amount": 1,
        "unit": "months",
        "delivery_rule": "none",
        "nature": "objection",
        "text": text,
    }
    return DateSpec.model_validate({**fields, **changes})


def test_the_stated_start_only_for_a_period_from_service() -> None:
    ctx = RuleContext(today=date(2026, 11, 25), delivery_days=(DAY,), formal_service=True)
    other = RuleContext(today=date(2026, 11, 25), delivery_days=(DAY,))
    assert stated_start(_spec(), ctx) == stated_start(_spec(), other) == DAY
    assert stated_start(_spec(BEKANNTGABE), ctx) == DAY
    assert stated_start(_spec(BEKANNTGABE), other) is None  # deemed delivery's
    assert (
        stated_start(_spec("Widerspruch innerhalb eines Monats ab dem Datum dieses Bescheids"), other) is None
    )
    assert stated_start(_spec(delivery_rule="de_admin_post"), ctx) is None
    assert stated_start(_spec(anchor="document_date", anchor_date=None), ctx) is None
    assert stated_start(DateSpec(type="none"), ctx) is None


def test_the_span_counts_from_the_earliest_date_the_letter_has() -> None:
    """The person corrected the letter's date to an earlier one: a day of service more than two weeks after that is
    none, and the earlier letter date counts."""
    ctx = RuleContext(
        today=date(2026, 11, 25), document_date=date(2026, 10, 28), delivery_days=(DAY,), formal_service=True
    )
    assert stated_start(_spec(), ctx) is None
    assert "2026-10-28" in {spec.anchor_date for spec, _ in start_variants(_spec(), ctx)}


# --------------------------------------------------------------------------------------------------
# The other side's service, a last day and an empty label never move a deadline
# --------------------------------------------------------------------------------------------------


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
