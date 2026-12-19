"""An early-payment discount (*Skonto*) is a chance the person may take, never a payment that goes overdue.

The reading files it as its own ``reminder`` of ``low`` priority (extraction prompt version 14); code files it so
whichever way the model put it (:func:`ordnung.ingest.extract.with_discount_chances`), when the to-do's own sentence
offers a discount for paying early and the full price is beside it. The full price stays the payment owed.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from fixtures_llm import Letter
from helpers_tables import check_rows
from ordnung import clock
from ordnung.ingest.extract import offers_early_discount, parse_extraction, with_discount_chances
from ordnung.ingest.plan import needs_check
from ordnung.models import DateSpec, DocumentExtraction, ExtractedItem, ItemKind
from ordnung.secretary.brief import build_agenda
from ordnung.secretary.ledger import is_overdue
from test_api_support import ApiRouter, api_for

# --------------------------------------------------------------------------------------------------
# Which sentences offer a discount for paying early
# --------------------------------------------------------------------------------------------------

OFFERS = [
    # Skonto by name, in the ways invoices write it
    pytest.param("Bei Zahlung innerhalb von 10 Tagen gewähren wir 2 % Skonto.", id="gewaehren-skonto"),
    pytest.param(
        "Zahlbar innerhalb von 14 Tagen abzüglich 3 % Skonto oder 30 Tage netto.", id="skonto-or-net"
    ),
    pytest.param("Skontofrist: 7 Tage (2 %)", id="skontofrist-label"),
    pytest.param("Bei Zahlungseingang bis 16.10.2026 können Sie 3 % Skonto abziehen.", id="skonto-abziehen"),
    pytest.param("Zahlbar bis 31.01.2027 ohne Abzug, bis 15.01.2027 mit 2 % Skonto.", id="net-and-skonto"),
    pytest.param("Der Skontobetrag von 980,00 € gilt bei Zahlung bis zum 12.03.2027.", id="skontobetrag"),
    # another word for a discount, with a percentage and the condition of paying early
    pytest.param("Bei Zahlung bis zum 15.10.2026 gewähren wir 3 % Rabatt.", id="rabatt-bei-zahlung-bis"),
    pytest.param(
        "Wenn Sie den Jahresbeitrag bis zum 31.01.2027 überweisen, erhalten Sie 5 Prozent Nachlass.",
        id="nachlass-wenn-sie-bis",
    ),
    pytest.param("A 2% discount applies if paid within 10 days of the invoice date.", id="english-if-paid"),
    pytest.param("Early payment discount: 3% for payment within 7 days.", id="english-early-payment"),
]
NO_OFFERS = [
    pytest.param("Der Betrag ist ohne Abzug fällig 30 Tage nach Rechnungsdatum.", id="ohne-abzug"),
    pytest.param("Zahlbar bis 31.10.2026 ohne Skonto.", id="ohne-skonto"),
    pytest.param("Ein Skontoabzug ist nicht zulässig.", id="skonto-nicht-zulaessig"),
    pytest.param("Skonto wird nicht gewährt.", id="skonto-nicht-gewaehrt"),
    pytest.param(
        "Bitte überweisen Sie den Betrag bis zum 15.10.2026 auf Ihr Vertragskonto.", id="vertragskonto"
    ),
    pytest.param(
        "Der Rückstand auf Ihrem Beitragskonto ist bis zum 01.12.2026 zu zahlen.", id="beitragskonto"
    ),
    pytest.param(
        "Rechnungsbetrag abzüglich 10 % Rabatt: 450,00 €, zahlbar bis 31.10.2026.", id="rabatt-taken-off"
    ),
    pytest.param("Wir gewähren Ihnen einen Nachlass von 50 € auf die Reparatur.", id="nachlass-no-condition"),
    pytest.param(
        "Die Gerichtskosten sind aus dem Nachlass zu zahlen, wenn Sie bis zum 01.03.2027 nicht ausschlagen.",
        id="nachlass-estate",
    ),
    pytest.param(
        "Payment is due within 30 days; no early payment discount is granted.", id="english-no-discount"
    ),
    # a Skonto that has lapsed or is taken back
    pytest.param(
        "Rechnung Nr. 4711 über 480,00 € – die Skontofrist ist abgelaufen, bitte zahlen Sie den vollen Betrag.",
        id="skontofrist-abgelaufen",
    ),
    pytest.param(
        "Der Skontozeitraum ist bereits verstrichen; zahlbar bis 08.01.2027.", id="skonto-verstrichen"
    ),
    pytest.param(
        "Den von Ihnen abgezogenen Skonto in Höhe von 24,00 € können wir nicht anerkennen, da Ihre Zahlung nach "
        "Ablauf der Skontofrist einging.",
        id="skonto-taken-back",
    ),
    pytest.param("Ihre Zahlung ging außerhalb der Skontofrist ein.", id="ausserhalb-der-skontofrist"),
    pytest.param("The early payment discount has expired; please pay the full amount.", id="english-expired"),
]


def test_a_sentence_that_offers_a_discount_for_paying_early_is_recognised() -> None:
    def check(quote: str) -> None:
        assert offers_early_discount(quote)

    check_rows(OFFERS, check)


def test_a_sentence_that_refuses_or_already_took_a_discount_offers_none() -> None:
    def check(quote: str) -> None:
        assert not offers_early_discount(quote)

    check_rows(NO_OFFERS, check)


# --------------------------------------------------------------------------------------------------
# Which to-dos are filed as the chance
# --------------------------------------------------------------------------------------------------

NET = "Der Rechnungsbetrag von 1.000,00 € ist zahlbar bis zum 31.01.2027 ohne Abzug."
HEAT_PUMP_NET_RELATIVE = "Der Betrag von 2.380,00 € ist ohne Abzug fällig 30 Tage nach Rechnungsdatum."
HEAT_PUMP_SKONTO_RELATIVE = (
    "Wer innerhalb von 10 Tagen nach Rechnungsdatum überweist, darf 3 % Skonto abziehen."
)
ONE_SENTENCE = "Zahlbar bis 31.01.2027: 1.000,00 €, mit Skonto bis 15.01.2027: 980,00 €."
INVOICE_2 = "Rechnung 2026-121 über 1.200,00 EUR ist zahlbar bis zum 14.01.2027, bei Zahlung bis zum 25.12.2026 mit 2 % Skonto."
SKONTO = "Bei Zahlung bis zum 15.01.2027 gewähren wir 2 % Skonto, Sie zahlen dann nur 980,00 €."
SHARED = "Zahlbar innerhalb von 14 Tagen abzüglich 2 % Skonto oder innerhalb von 30 Tagen netto."


def item(
    quote: str,
    amount: float | None,
    *,
    kind: ItemKind = "payment",
    on: str = "2027-01-31",
    nature: str = "payment",
    relative: int | None = None,
    **fields: Any,
) -> ExtractedItem:
    spec = (
        DateSpec(type="fixed", date=on, nature=nature, text=quote)  # type: ignore[arg-type]
        if relative is None
        else DateSpec(
            type="relative",
            anchor="document_date",
            amount=relative,
            unit="days",
            nature="payment",
            text=quote,
        )
    )
    given: dict[str, Any] = {"currency": "EUR", "direction": "out", **fields}
    return ExtractedItem(kind=kind, title="Pay the invoice", date=spec, amount=amount, quote=quote, **given)


def reading(*items: ExtractedItem) -> DocumentExtraction:
    return DocumentExtraction(kind="invoice", title="Invoice", summary="", explanation="", items=list(items))


def filed(*items: ExtractedItem) -> list[tuple[str, str]]:
    return [(i.kind, i.priority) for i in with_discount_chances(reading(*items)).items]


CHANCES = [
    pytest.param(
        (item(NET, 1000.0), item(SKONTO, 980.0, on="2027-01-15")),
        [("payment", "normal"), ("reminder", "low")],
        id="two-sentences",
    ),
    pytest.param(
        (item(SKONTO, 980.0, on="2027-01-15"), item(NET, 1000.0)),
        [("reminder", "low"), ("payment", "normal")],
        id="discount-read-first",
    ),
    pytest.param(
        (item(SHARED, 1000.0), item(SHARED, 980.0, on="2027-01-15")),
        [("payment", "normal"), ("reminder", "low")],
        id="one-sentence-for-both",
    ),
    pytest.param(
        (item(NET, 1000.0), item(SKONTO, None, on="2027-01-15")),
        [("payment", "normal"), ("reminder", "low")],
        id="discount-amount-unread",
    ),
    pytest.param(
        (item(NET, None), item(SKONTO, 980.0, on="2027-01-15")),
        [("payment", "normal"), ("reminder", "low")],
        id="full-amount-unread",
    ),
    pytest.param(
        (item(NET, 1000.0), item(SKONTO, 980.0, kind="deadline", on="2027-01-15")),
        [("payment", "normal"), ("reminder", "low")],
        id="discount-read-as-deadline",
    ),
    pytest.param(
        (item(NET, 1000.0), item(SKONTO, 980.0, kind="reminder", on="2027-01-15", priority="normal")),
        [("payment", "normal"), ("reminder", "low")],
        id="reminder-read-as-normal",
    ),
    pytest.param(
        (
            item(NET, 1000.0),
            item(SKONTO, 980.0, on="2027-01-15"),
            item("Bei Zahlung bis zum 08.01.2027 gewähren wir sogar 3 % Skonto.", 970.0, on="2027-01-08"),
        ),
        [("payment", "normal"), ("reminder", "low"), ("reminder", "low")],
        id="two-discount-steps",
    ),
    pytest.param(
        (
            item(
                "Rechnung 2026-118 über 4.800,00 EUR ist zahlbar bis zum 14.01.2027 ohne Abzug.",
                4800.0,
                on="2027-01-14",
            ),
            item(INVOICE_2, 1200.0, on="2027-01-14"),
            item(INVOICE_2, 1176.0, on="2026-12-25"),
        ),
        [("payment", "normal"), ("payment", "normal"), ("reminder", "low")],
        id="two-invoices-the-discount-of-its-own",
    ),
    pytest.param(
        (
            item(HEAT_PUMP_NET_RELATIVE, 2380.0, relative=30),
            item(HEAT_PUMP_SKONTO_RELATIVE, 2308.6, relative=10),
        ),
        [("payment", "normal"), ("reminder", "low")],
        id="periods-from-the-invoice-date",
    ),
    pytest.param(
        (item(ONE_SENTENCE, None), item(ONE_SENTENCE, None, on="2027-01-15")),
        [("payment", "normal"), ("reminder", "low")],
        id="one-sentence-no-percentage",
    ),
]


STAYS = [
    pytest.param((item(SKONTO, 980.0, on="2027-01-15"),), id="the-only-payment"),
    pytest.param((item(SHARED, None), item(SHARED, None, on="2027-01-15")), id="no-amounts-one-sentence"),
    pytest.param((item(SHARED, None), item(SHARED, 980.0, on="2027-01-15")), id="one-amount-one-sentence"),
    pytest.param(
        (item(SHARED, 980.0, on="2027-01-15"), item(SHARED, None)), id="one-amount-one-sentence-first"
    ),
    pytest.param((item(NET, 1000.0), item(SKONTO, 1000.0, on="2027-01-15")), id="same-amount"),
    pytest.param((item(NET, 900.0), item(SKONTO, 980.0, on="2027-01-15")), id="discount-larger"),
    pytest.param(
        (item(NET, 1000.0), item("Zahlbar bis 15.01.2027 ohne Skonto.", 500.0, on="2027-01-15")),
        id="skonto-refused",
    ),
    pytest.param(
        (
            item(
                "Die erste Rate von 500,00 € ist bis zum 15.01.2027 auf Ihr Vertragskonto zu zahlen.", 500.0
            ),
            item(NET, 1000.0),
        ),
        id="instalment-to-vertragskonto",
    ),
    pytest.param(
        (item(NET, 1000.0), item(SKONTO, 980.0, on="2027-01-15", direction="in")),
        id="money-coming-in",
    ),
    pytest.param(
        (item(NET, 1000.0), item(SKONTO, 980.0, kind="appointment", on="2027-01-15")),
        id="an-appointment",
    ),
    pytest.param(
        (item(NET, 1000.0), item(SKONTO, 980.0, kind="deadline", on="2027-01-15", nature="declaration")),
        id="not-a-payment-date",
    ),
    pytest.param(
        (
            item(NET, 1000.0, recurrence={"interval": 1, "unit": "months"}),
            item(SKONTO, 980.0, on="2027-01-15"),
        ),
        id="beside-a-recurring-payment",
    ),
    # another bill of the same letter: its own net date and full price, though it offers a Skonto
    pytest.param(
        (
            item(
                "Rechnung 2026-118 über 4.800,00 EUR ist zahlbar bis zum 14.01.2027 ohne Abzug.",
                4800.0,
                on="2027-01-14",
            ),
            item(INVOICE_2, 1200.0, on="2027-01-14"),
            item(INVOICE_2, 1176.0, kind="reminder", on="2026-12-25", priority="low"),
        ),
        id="two-invoices",
    ),
    pytest.param(
        (
            item(
                "Rechnung 2026-118 über 4.800,00 EUR ist zahlbar bis zum 14.01.2027 ohne Abzug.",
                4800.0,
                on="2027-01-14",
            ),
            item(INVOICE_2, 1200.0, on="2027-01-14"),
        ),
        id="two-invoices-skonto-unread",
    ),
    pytest.param(
        (
            item(
                "Der 1. Abschlag in Höhe von 3.000,00 € ist bis zum 15.01.2027 zu zahlen; bei Zahlung innerhalb von 8 Tagen gewähren wir 2 % Skonto.",
                3000.0,
                on="2027-01-15",
            ),
            item(
                "Der 2. Abschlag in Höhe von 5.000,00 € ist bis zum 15.02.2027 zu zahlen.",
                5000.0,
                on="2027-02-15",
            ),
        ),
        id="instalments",
    ),
    pytest.param(
        (
            item(
                "Den von Ihnen abgezogenen Skonto in Höhe von 24,00 € können wir nicht anerkennen. Bitte überweisen Sie den Differenzbetrag von 24,00 € bis zum 08.01.2027.",
                24.0,
                on="2027-01-08",
            ),
            item("Rechnung 2026-130 über 1.190,00 € zahlbar bis 31.01.2027.", 1190.0),
        ),
        id="skonto-taken-back",
    ),
    pytest.param(
        (
            item("Bei Zahlung bis zum 31.01.2027 gewähren wir 2 % Skonto.", 980.0),
            item(NET, 1000.0),
        ),
        id="discount-not-earlier",
    ),
    pytest.param(
        (
            item(NET, 1000.0),
            item("Bei Zahlung bis zum 15.01.2027 gewähren wir Skonto.", 500.0, on="2027-01-15"),
        ),
        id="no-percentage-other-sentence",
    ),
]


def test_a_discount_beside_its_full_price_is_filed_as_a_low_reminder() -> None:
    """Its date, amount and words stay as read; only its kind and priority say what it is. The full price stays the
    payment, whichever comes first and however the reading put the discount."""

    def check(items: tuple[ExtractedItem, ...], expected: list[tuple[str, str]]) -> None:
        assert filed(*items) == expected
        after = with_discount_chances(reading(*items)).items
        for before, now in zip(items, after, strict=True):
            assert (now.date, now.amount, now.quote, now.title) == (
                before.date,
                before.amount,
                before.quote,
                before.title,
            )

    check_rows(CHANCES, check)


def test_a_discount_without_its_full_price_beside_it_stays_as_read() -> None:
    """The only payment of a letter is never made optional, and nothing that isn't plainly the discounted price
    of a one-off payment beside it is touched: the reading comes back unchanged."""

    def check(items: tuple[ExtractedItem, ...]) -> None:
        given = reading(*items)
        assert with_discount_chances(given) is given

    check_rows(STAYS, check)


def test_a_reading_that_already_files_the_chance_is_kept_as_it_is() -> None:
    given = reading(item(NET, 1000.0), item(SKONTO, 980.0, kind="reminder", on="2027-01-15", priority="low"))
    assert with_discount_chances(given) is given


def test_every_answer_is_parsed_with_its_discount_as_a_chance() -> None:
    payload = reading(item(NET, 1000.0), item(SKONTO, 980.0, on="2027-01-15")).model_dump()
    assert [(i.kind, i.priority) for i in parse_extraction(payload, "").items] == [
        ("payment", "normal"),
        ("reminder", "low"),
    ]


# --------------------------------------------------------------------------------------------------
# In the app: the full price is owed, the discount passes quietly
# --------------------------------------------------------------------------------------------------

HEAT_PUMP_NET = "Der Betrag von 2.380,00 € ist ohne Abzug fällig 30 Tage nach Rechnungsdatum."
HEAT_PUMP_SKONTO = (
    "Wer innerhalb von 10 Tagen nach Rechnungsdatum überweist, darf 3 % Skonto abziehen und zahlt 2.308,60 €."
)

HEAT_PUMP_LETTER = Letter(
    marker="Wärmepumpenwartung",
    pages=(
        (
            "Heizung Sanitär Musterhausen GmbH · Rohrweg 4 · 34117 Musterhausen",
            "SPECIMEN",
            "Rechnungsdatum: 04.01.2027",
            "Rechnungsnummer: HS-2027-0042",
            "Rechnung: Wärmepumpenwartung und Austausch Umwälzpumpe",
            "Sehr geehrte Frau Rivera,",
            "Der Betrag von 2.380,00 € ist ohne Abzug fällig 30 Tage nach Rechnungsdatum.",
            "Wer innerhalb von 10 Tagen nach Rechnungsdatum überweist, darf 3 % Skonto",
            "abziehen und zahlt 2.308,60 €.",
        ),
    ),
    payload={
        "kind": "invoice",
        "area": "home",
        "title": "Invoice for heat pump service",
        "language": "de",
        "sender": {"name": "Heizung Sanitär Musterhausen GmbH", "kind": "company"},
        "document_date": "2027-01-04",
        "references": [{"label": "Rechnungsnummer", "value": "HS-2027-0042"}],
        "summary": "An invoice for €2,380.00, due 30 days after the invoice date; 3 % off within 10 days.",
        "explanation": "Pay the invoice by the deadline shown, or earlier to use the discount.",
        "items": [
            {
                "kind": "payment",
                "title": "Pay the invoice",
                "date": {
                    "type": "relative",
                    "anchor": "document_date",
                    "amount": 30,
                    "unit": "days",
                    "nature": "payment",
                    "text": "ohne Abzug fällig 30 Tage nach Rechnungsdatum",
                },
                "amount": 2380.0,
                "currency": "EUR",
                "direction": "out",
                "quote": HEAT_PUMP_NET,
            },
            {
                # read as a second payment, as the model did before the prompt asked for a reminder
                "kind": "payment",
                "title": "Optional: pay early with 3 % discount (Skonto)",
                "date": {
                    "type": "relative",
                    "anchor": "document_date",
                    "amount": 10,
                    "unit": "days",
                    "nature": "payment",
                    "text": "innerhalb von 10 Tagen nach Rechnungsdatum",
                },
                "amount": 2308.6,
                "currency": "EUR",
                "direction": "out",
                "quote": HEAT_PUMP_SKONTO,
            },
        ],
        "urgency": "normal",
    },
)


async def test_the_discount_s_date_passes_while_the_full_price_stays_owed(data_dir: Path) -> None:
    """Read from the letter: the full price is the payment, dated 30 days after the invoice date; the discount a
    low reminder dated 10 days after it. Once the discount's day has passed it is never overdue, nor counted in the
    month's payments — the full price is, until its own day passes."""
    router = ApiRouter()
    router.letters = (HEAT_PUMP_LETTER, *router.letters)
    router.payloads[HEAT_PUMP_LETTER.marker] = HEAT_PUMP_LETTER.extraction()
    clock.set_today("2027-01-05")
    try:
        async with api_for(data_dir, router=router) as api:
            body = await api.upload(("rechnung.pdf", HEAT_PUMP_LETTER.pdf()))
            await api.read_all()
            doc_id = body["documents"][0]["id"]
            store = api.ctx.store
            items = {i.kind: i for i in store.list_items(doc_id=doc_id) if i.origin == "extracted"}
            assert set(items) == {"payment", "reminder"}
            full, chance = items["payment"], items["reminder"]
            assert (full.due_date, full.amount, full.priority) == ("2027-02-03", 2380.0, "normal")
            assert (chance.due_date, chance.amount, chance.priority) == ("2027-01-14", 2308.6, "low")
            # both dates are the letter's, found in it: nothing to check, the letter is filed
            assert not needs_check(full) and not needs_check(chance)
            document = store.get_document(doc_id)
            assert document is not None and document.status == "processed"

            after_discount = date(2027, 1, 20)
            assert not is_overdue(chance, after_discount)
            assert not is_overdue(full, after_discount)
            assert is_overdue(full, date(2027, 2, 10))
            assert not is_overdue(chance, date(2027, 2, 10))

            agenda = build_agenda(store, after_discount)
            assert [entry.title for entry in agenda.payments_this_month] == []
            assert [entry.title for entry in agenda.overdue] == []
            february = build_agenda(store, date(2027, 2, 1))
            assert [entry.amount for entry in february.payments_this_month] == [2380.0]
    finally:
        clock.set_today(None)
