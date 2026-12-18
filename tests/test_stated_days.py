"""The days a letter states for its own posting and delivery, found in its text (``ordnung.ingest.stated_days``).
How the rules engine counts from them is in ``test_rules_stated_days.py``."""

from __future__ import annotations

from datetime import date

import pytest

from ordnung.ingest.stated_days import stated_delivery_days, stated_posting_days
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
]


@pytest.mark.parametrize(("text", "day"), POSTED)
def test_a_posting_day_the_letter_states_is_found(text: str, day: date) -> None:
    assert stated_posting_days([_page(text)]) == (day,)


NOT_POSTED = [
    # the rule a remedy notice explains, never a day
    "Der Bescheid gilt am vierten Tag nach der Aufgabe zur Post als bekannt gegeben (03.03.2026).",
    "Die Frist beginnt, nachdem der Bescheid zur Post gegeben wurde.",
    # a date that isn't beside the posting word
    "Zur Post gegeben. Ihr Antrag vom 14.05.2026 wurde geprüft.",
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
]


@pytest.mark.parametrize("text", NOT_DELIVERED)
def test_no_delivery_day_is_found_where_the_letter_states_none(text: str) -> None:
    assert stated_delivery_days([_page(text)]) == ()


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


def test_each_day_is_found_once_in_the_order_written() -> None:
    pages = [_page("Zugestellt am 20.11.2026"), _page("zugestellt am 20.11.2026\nZugestellt: 23.11.2026")]
    assert stated_delivery_days(pages) == (date(2026, 11, 20), date(2026, 11, 23))
