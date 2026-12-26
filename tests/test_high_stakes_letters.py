"""High-stakes letters end to end: reading → the kind code files → routed dates → the deadlines the
law adds → the "get advice" card, corrections of the kind and the arrival day, and re-reading.

The letters are SPECIMEN texts with the extraction a model would return. Most readings name no
``high_stakes_kind``, like every reading recorded before extraction prompt version 9, so their high-stakes
signals come from the model's ordinary reading (ADR 0002); the section on the kind the model names has
readings that name one (ADR 0010 point 5).
"""

from __future__ import annotations

import copy
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from itertools import count
from pathlib import Path
from typing import Any

import pytest

from fixtures_llm import Letter, Router
from helpers_tables import check_rows_async
from ordnung import clock
from ordnung.api.routes import documents
from ordnung.ingest import pipeline
from ordnung.ingest.plan import (
    KIND_CHOSEN,
    corrections,
    filed_kind,
    is_statement,
    late_statement_warning,
    needs_check,
    with_corrections,
)
from ordnung.models import DocumentExtraction, Item, Recurrence
from ordnung.rules import RuleContext
from ordnung.rules.advice import LATE_STATEMENT_WARNING, RENT_INCREASE_PAYMENT_WARNING
from ordnung.rules.deadlines import from_stated_delivery
from test_api_support import TODAY, Api, ApiRouter, api_for

MB_QUOTE = "Sie können binnen zwei Wochen seit der Zustellung dieses Bescheids Widerspruch erheben."
#: The warning every Mahnbescheid carries (§ 692 Abs. 1 Nr. 4 ZPO); a reading quotes it as a matter of course.
MB_WARNING = (
    "Nach Ablauf dieser Frist kann der Antragsteller einen Vollstreckungsbescheid erwirken und aus diesem "
    "die Zwangsvollstreckung betreiben."
)
MAHNBESCHEID = Letter(
    marker="Mahnbescheid",
    pages=(
        (
            "Amtsgericht Hagen - Zentrales Mahngericht - 58084 Hagen",
            "SPECIMEN",
            "Mahnbescheid vom 21.09.2026",
            "Geschäftsnummer: 26-1234567-0-8",
            "Antragsteller: Inkasso Nord GmbH, Hauptforderung 480,00 EUR",
            MB_QUOTE,
            MB_WARNING,
        ),
    ),
    payload={
        "kind": "authority_letter",
        "area": "money",
        "title": "Mahnbescheid (court payment order)",
        "sender": {"name": "Amtsgericht Hagen - Zentrales Mahngericht", "kind": "authority"},
        "document_date": "2026-09-21",
        "references": [{"label": "Geschäftsnummer", "value": "26-1234567-0-8"}],
        "summary": (
            "A court payment order for 480 EUR claimed by Inkasso Nord GmbH; without an objection the claimant "
            "can apply for an enforcement order (Vollstreckungsbescheid)."
        ),
        "key_facts": [{"label": "If you don't object", "value": "Enforcement order", "quote": MB_WARNING}],
        "explanation": "Pay or object within two weeks.",
        "items": [
            {
                "kind": "deadline",
                "title": "Object or pay",
                "date": {
                    "type": "relative",
                    "anchor": "receipt",
                    "amount": 2,
                    "unit": "weeks",
                    "nature": "objection",
                    "text": "binnen zwei Wochen seit der Zustellung dieses Bescheids",
                },
                "quote": MB_QUOTE,
            }
        ],
        "remedy": {"type": "widerspruch", "addressee": "Amtsgericht Hagen", "quote": MB_QUOTE},
        "urgency": "critical",
    },
)

LABOUR_QUOTE = "Sie können binnen einer Woche seit der Zustellung dieses Bescheids Widerspruch erheben."
#: A labour court's Mahnbescheid (an employer reclaiming pay): one week, § 46a Abs. 3 ArbGG.
LABOUR_MAHNBESCHEID = Letter(
    marker="Arbeitsgericht Berlin",
    pages=(
        (
            "Arbeitsgericht Berlin - Magdeburger Platz 1 - 10785 Berlin",
            "SPECIMEN",
            "Mahnbescheid vom 21.09.2026",
            "Antragsteller: Café Kranz GmbH, Rückzahlung Lohnvorschuss 900,00 EUR",
            LABOUR_QUOTE,
        ),
    ),
    payload={
        "kind": "authority_letter",
        "area": "work",
        "title": "Mahnbescheid (court payment order)",
        "sender": {"name": "Arbeitsgericht Berlin", "kind": "authority"},
        "document_date": "2026-09-21",
        "summary": "A labour court payment order for 900 EUR claimed by your former employer.",
        "explanation": "Pay or object.",
        "items": [
            {
                "kind": "deadline",
                "title": "Object or pay",
                "date": {
                    "type": "relative",
                    "anchor": "receipt",
                    "amount": 1,
                    "unit": "weeks",
                    "nature": "objection",
                    "text": "binnen einer Woche seit der Zustellung dieses Bescheids",
                },
                "quote": LABOUR_QUOTE,
            }
        ],
        "remedy": {"type": "widerspruch", "addressee": "Arbeitsgericht Berlin", "quote": LABOUR_QUOTE},
        "urgency": "critical",
    },
)

DISMISSAL_QUOTE = "hiermit kündigen wir das Arbeitsverhältnis fristgerecht zum 31.12.2026."
DISMISSAL = Letter(
    marker="Kündigung Arbeitsverhältnis",
    pages=(
        (
            "Café Kranz GmbH · Marktplatz 3 · 12345 Musterstadt",
            "SPECIMEN",
            "Musterstadt, 24.09.2026",
            "Kündigung Arbeitsverhältnis",
            "Sehr geehrte Frau Rivera,",
            DISMISSAL_QUOTE,
        ),
    ),
    payload={
        "kind": "employment",
        "area": "work",
        "title": "Dismissal by Café Kranz",
        "sender": {"name": "Café Kranz GmbH", "kind": "employer"},
        "document_date": "2026-09-24",
        "summary": "Your employer ends your job on 31 Dec 2026.",
        "explanation": "Your job ends.",
        "items": [],
        "change": {
            "type": "termination_by_provider",
            "effective_date": "2026-12-31",
            "quote": DISMISSAL_QUOTE,
        },
        "urgency": "high",
    },
)

STATEMENT_QUOTE = "Abrechnungszeitraum: 01.01.2025 - 31.12.2025"
STATEMENT = Letter(
    marker="Betriebskostenabrechnung",
    pages=(
        (
            "Wohnbau Muster GmbH",
            "SPECIMEN",
            "Betriebskostenabrechnung",
            STATEMENT_QUOTE,
            "Nachzahlung 120,00 EUR",
        ),
    ),
    payload={
        "kind": "utility_bill",
        "area": "home",
        "title": "Operating-cost statement 2025",
        "sender": {"name": "Wohnbau Muster GmbH", "kind": "landlord"},
        "document_date": "2026-09-10",
        "summary": "Betriebskostenabrechnung 2025 with a back-payment of 120 EUR.",
        "explanation": "Check it.",
        "items": [],
        "key_facts": [{"label": "Billing period", "value": "2025", "quote": STATEMENT_QUOTE}],
    },
)

LATE_PERIOD = "Abrechnungszeitraum: 01.01.2024 - 31.12.2024"
LATE_PAY = "Bitte überweisen Sie die Nachzahlung von 120,00 EUR bis zum 30.09.2026."
#: A statement for 2024 dated 10 Sep 2026: after the twelve months (31 Dec 2025), with a back-payment.
LATE_STATEMENT = Letter(
    marker="Abrechnungszeitraum: 01.01.2024",
    pages=(("Wohnbau Muster GmbH", "SPECIMEN", "Betriebskostenabrechnung", LATE_PERIOD, LATE_PAY),),
    payload={
        **STATEMENT.payload,
        "title": "Operating-cost statement 2024",
        "summary": "Betriebskostenabrechnung 2024 with a back-payment of 120 EUR.",
        "items": [
            {
                "kind": "payment",
                "title": "Pay the back-payment",
                "amount": 120.0,
                "date": {
                    "type": "fixed",
                    "date": "2026-09-30",
                    "nature": "payment",
                    "text": "bis zum 30.09.2026",
                },
                "quote": LATE_PAY,
            }
        ],
        "key_facts": [{"label": "Billing period", "value": "2024", "quote": LATE_PERIOD}],
    },
)

BAILIFF_QUOTE = (
    "Aus dem Vollstreckungsbescheid des Amtsgerichts Hünfeld vom 01.03.2026 fordere ich Sie auf, 612,34 EUR "
    "zu zahlen."
)
#: A bailiff's payment demand under the letterhead every bailiff uses: named after the court (§ 154 GVG).
BAILIFF = Letter(
    marker="DR II 1234/26",
    pages=(
        (
            "Gerichtsvollzieher bei dem Amtsgericht Frankfurt am Main",
            "SPECIMEN",
            "DR II 1234/26",
            BAILIFF_QUOTE,
        ),
    ),
    payload={
        "kind": "authority_letter",
        "area": "money",
        "title": "Payment demand from the bailiff",
        "sender": {"name": "Gerichtsvollzieher bei dem Amtsgericht Frankfurt am Main", "kind": "authority"},
        "document_date": "2026-09-22",
        "summary": "The bailiff demands 612.34 EUR based on an enforcement order (Vollstreckungsbescheid).",
        "key_facts": [
            {"label": "Title", "value": "Vollstreckungsbescheid AG Hünfeld", "quote": BAILIFF_QUOTE}
        ],
        "explanation": "Pay or contact the bailiff.",
        "items": [],
        "urgency": "high",
    },
)
CLAIMANT_QUOTE = "Der Antragsgegner hat gegen den Mahnbescheid vom 01.09.2026 Widerspruch erhoben."
#: The court's notice to the person as the claimant (a tenant chasing a deposit): the other side objected.
CLAIMANT = Letter(
    marker="Nachricht an den Antragsteller",
    pages=(
        (
            "Amtsgericht Coburg - Zentrales Mahngericht",
            "SPECIMEN",
            "Nachricht an den Antragsteller",
            CLAIMANT_QUOTE,
        ),
    ),
    payload={
        "kind": "authority_letter",
        "area": "money",
        "title": "Objection filed against your Mahnbescheid",
        "sender": {"name": "Amtsgericht Coburg - Zentrales Mahngericht", "kind": "authority"},
        "document_date": "2026-09-22",
        "summary": "The other side objected to the Mahnbescheid; pay the further fee to continue.",
        "key_facts": [{"label": "Objection", "value": "filed", "quote": CLAIMANT_QUOTE}],
        "explanation": "Decide whether to continue.",
        "items": [],
        "urgency": "normal",
    },
)
SEVERANCE_QUOTE = (
    "Lassen Sie die Frist für eine Kündigungsschutzklage verstreichen, zahlen wir Ihnen zum 31.12.2026 eine "
    "Abfindung."
)
#: A dismissal with a severance offer (§ 1a KSchG), which must mention the court action.
SEVERANCE = Letter(
    marker="Kündigung mit Abfindungsangebot",
    pages=(
        ("Café Kranz GmbH", "SPECIMEN", "Kündigung mit Abfindungsangebot", DISMISSAL_QUOTE, SEVERANCE_QUOTE),
    ),
    payload={
        **DISMISSAL.payload,
        "title": "Dismissal with a severance offer",
        "items": [
            {
                "kind": "payment",
                "title": "Severance payment (if you don't sue)",
                "date": {
                    "type": "fixed",
                    "date": "2026-12-31",
                    "nature": "payment",
                    "text": "zum 31.12.2026 eine Abfindung, wenn Sie keine Kündigungsschutzklage erheben",
                },
                "quote": SEVERANCE_QUOTE,
            }
        ],
    },
)


def _notice(marker: str, quote: str, end: str | None = "2027-03-31") -> Letter:
    """A landlord's notice ending the tenancy on ``end`` (31 Mar 2027), in the words of ``quote``."""
    return Letter(
        marker=marker,
        pages=(("Hausverwaltung Muster GmbH", "SPECIMEN", marker, quote),),
        payload={
            "kind": "rent_lease",
            "area": "home",
            "title": "Notice from your landlord",
            "sender": {"name": "Hausverwaltung Muster GmbH", "kind": "landlord"},
            "document_date": "2026-09-24",
            "summary": "Your landlord ends the tenancy.",
            "explanation": "Get advice.",
            "items": [],
            "change": {"type": "termination_by_provider", "effective_date": end, "quote": quote},
            "urgency": "high",
        },
    )


FRISTLOS = _notice(
    "Fristlose Kündigung",
    "hiermit kündigen wir das Mietverhältnis fristlos wegen Zahlungsverzugs.",
    end=None,
)
ARREARS_QUOTE = "Den Mietrückstand von 1.920,00 EUR zahlen Sie bitte bis zum 10.10.2026."
#: A notice without notice period that also asks for the arrears — paying them doesn't deal with the notice.
FRISTLOS_ARREARS = _notice(
    "Fristlose Kuendigung Rueckstand",
    f"hiermit kündigen wir das Mietverhältnis fristlos wegen Zahlungsverzugs. {ARREARS_QUOTE}",
    end=None,
)
FRISTLOS_ARREARS.payload["items"] = [
    {
        "kind": "payment",
        "title": "Pay the rent arrears",
        "amount": 1920.0,
        "direction": "out",
        "date": {"type": "fixed", "date": "2026-10-10", "nature": "payment", "text": "bis zum 10.10.2026"},
        "quote": ARREARS_QUOTE,
    }
]
HILFSWEISE = _notice(
    "Kündigung fristlos, hilfsweise fristgerecht",
    "hiermit kündigen wir das Mietverhältnis fristlos, hilfsweise fristgerecht zum 31.03.2027.",
)

HILFSWEISE_NEXT = _notice(
    "Kündigung fristlos, hilfsweise zum nächstmöglichen Termin",
    "hiermit kündigen wir das Mietverhältnis fristlos, hilfsweise fristgerecht zum nächstmöglichen Termin.",
    end="2026-09-30",
)
#: An ordinary notice to the next possible date writes no end, and one only
#: called "außerordentlich" may have the statutory period (§ 573d BGB) — both keep the objection.
NEXT_POSSIBLE = _notice(
    "Kuendigung Eigenbedarf naechstmoeglich",
    "Hiermit kündigen wir das Mietverhältnis wegen Eigenbedarfs fristgerecht zum nächstmöglichen Termin.",
    end=None,
)
#: The same notice with the hint the law makes every notice carry (§ 568 Abs. 2
#: BGB), read as a period counted back from an end the notice doesn't give.
NEXT_POSSIBLE_HINT = Letter(
    marker="Kuendigung Eigenbedarf naechstmoeglich Hinweis",
    pages=(
        (
            *NEXT_POSSIBLE.pages[0][:2],
            "Kuendigung Eigenbedarf naechstmoeglich Hinweis",
            NEXT_POSSIBLE.pages[0][3],
            "Der Widerspruch muss uns spätestens zwei Monate vor der Beendigung des Mietverhältnisses zugehen.",
        ),
    ),
    payload={
        **NEXT_POSSIBLE.payload,
        "items": [
            {
                "kind": "deadline",
                "title": "Object to the notice",
                "date": {
                    "type": "relative",
                    "anchor": "explicit_date",
                    "amount": -2,
                    "unit": "months",
                    "nature": "objection",
                    "legal_basis": "§ 574b Abs. 2 BGB",
                    "text": "spätestens zwei Monate vor der Beendigung des Mietverhältnisses",
                },
                "quote": "Der Widerspruch muss uns spätestens zwei Monate vor der Beendigung des "
                "Mietverhältnisses zugehen.",
            }
        ],
    },
)
ONLY_EXTRAORDINARY = _notice(
    "Ausserordentliche Kuendigung",
    "Hiermit kündigen wir das Mietverhältnis außerordentlich.",
    end=None,
)
HILFSWEISE_NO_END = _notice(
    "Kuendigung nach 543 und 573",
    "hiermit kündigen wir das Mietverhältnis nach § 543 BGB, hilfsweise ordentlich nach § 573 BGB.",
    end=None,
)
#: A notice whose end date the model misread (the letter says 31.03.2027), and one that states it
#: only in the letter's heading, not in the sentence that gives notice.
MISREAD_END = _notice(
    "Kuendigung Wohnung Musterweg",
    "hiermit kündigen wir das Mietverhältnis fristgerecht zum 31.03.2027.",
    end="2027-05-31",
)
END_IN_HEADING = Letter(
    marker="Kuendigung zum Quartalsende",
    pages=(
        (
            "Hausverwaltung Muster GmbH",
            "SPECIMEN",
            "Kuendigung zum Quartalsende - Mietende 31.03.2027",
            "hiermit kündigen wir das Mietverhältnis fristgerecht zum nächstmöglichen Zeitpunkt.",
        ),
    ),
    payload={
        **MISREAD_END.payload,
        "change": {
            "type": "termination_by_provider",
            "effective_date": "2027-03-31",
            "quote": "hiermit kündigen wir das Mietverhältnis fristgerecht zum nächstmöglichen Zeitpunkt.",
        },
    },
)
#: … and a notice that names no day of its own, its end only in the heading.
PLAIN_END_IN_HEADING = Letter(
    marker="Kuendigung Mietende im Betreff",
    pages=(
        (
            "Hausverwaltung Muster GmbH",
            "SPECIMEN",
            "Kuendigung Mietende im Betreff - Mietende 31.03.2027",
            "hiermit kündigen wir das Mietverhältnis fristgerecht.",
        ),
    ),
    payload={
        **MISREAD_END.payload,
        "change": {
            "type": "termination_by_provider",
            "effective_date": "2027-03-31",
            "quote": "hiermit kündigen wir das Mietverhältnis fristgerecht.",
        },
    },
)
ON_TIME_NOTICE = _notice(
    "Ordentliche Kuendigung Eigenbedarf",
    "hiermit kündigen wir das Mietverhältnis wegen Eigenbedarfs fristgerecht zum 31.03.2027.",
)

MB_PAY_QUOTE = (
    "Es fordert Sie hiermit auf, innerhalb von zwei Wochen seit der Zustellung dieses Bescheids die behauptete "
    "Schuld zu begleichen oder dem Gericht mitzuteilen, ob Sie dem Anspruch widersprechen."
)
#: A Mahnbescheid whose reading has only a payment item: the official wording read as "pay".
MB_PAYMENT_ONLY = Letter(
    marker="Mahnbescheid Zahlungsaufforderung",
    pages=((*MAHNBESCHEID.pages[0], MB_PAY_QUOTE, "Mahnbescheid Zahlungsaufforderung"),),
    payload={
        **MAHNBESCHEID.payload,
        "items": [
            {
                "kind": "payment",
                "title": "Pay 480 EUR",
                "amount": 480.0,
                "date": {
                    "type": "relative",
                    "anchor": "receipt",
                    "amount": 2,
                    "unit": "weeks",
                    "nature": "payment",
                    "text": "innerhalb von zwei Wochen seit der Zustellung dieses Bescheids",
                },
                "quote": MB_PAY_QUOTE,
            }
        ],
    },
)

REMINDER_QUOTE = (
    "aus unserer Betriebskostenabrechnung 2023 vom 15.11.2024 ist noch eine Nachzahlung von 312,40 EUR offen."
)
REMINDER_PAY = "Bitte überweisen Sie den Betrag bis zum 05.10.2026."
#: A landlord's payment reminder about an old statement that arrived on time.
REMINDER = Letter(
    marker="Zahlungserinnerung Nachzahlung",
    pages=(
        (
            "Hausverwaltung Muster GmbH",
            "SPECIMEN",
            "Zahlungserinnerung Nachzahlung",
            REMINDER_QUOTE,
            REMINDER_PAY,
        ),
    ),
    payload={
        "kind": "dunning",
        "area": "home",
        "title": "Payment reminder: back-payment from the operating-cost statement 2023",
        "sender": {"name": "Hausverwaltung Muster GmbH", "kind": "landlord"},
        "document_date": "2026-09-20",
        "summary": "The Betriebskostenabrechnung 2023 of 15.11.2024 left a back-payment of 312.40 EUR unpaid.",
        "explanation": "Pay it.",
        "items": [
            {
                "kind": "payment",
                "title": "Pay the back-payment",
                "amount": 312.4,
                "date": {
                    "type": "fixed",
                    "date": "2026-10-05",
                    "nature": "payment",
                    "text": "bis zum 05.10.2026",
                },
                "quote": REMINDER_PAY,
            }
        ],
        "key_facts": [{"label": "Statement", "value": "2023, of 15.11.2024", "quote": REMINDER_QUOTE}],
    },
)

MIXED_CREDIT = "Ihr Guthaben aus der Heizkostenabrechnung von 85,00 EUR überweisen wir bis zum 30.09.2026."
MIXED_PREPAYMENT = "Vorauszahlung ab 01.10.2026 monatlich 210,00 EUR."
#: A late 2024 statement with a back-payment, a credit and the new monthly prepayment.
LATE_MIXED = Letter(
    marker="Abrechnung 2024 mit Guthaben",
    pages=(
        (
            "Wohnbau Muster GmbH",
            "SPECIMEN",
            "Abrechnung 2024 mit Guthaben",
            LATE_PERIOD,
            LATE_PAY,
            MIXED_CREDIT,
            MIXED_PREPAYMENT,
        ),
    ),
    payload={
        **LATE_STATEMENT.payload,
        "items": [
            *LATE_STATEMENT.payload["items"],
            {
                "kind": "payment",
                "title": "Credit from the heating statement",
                "amount": 85.0,
                "direction": "in",
                "date": {
                    "type": "fixed",
                    "date": "2026-09-30",
                    "nature": "payment",
                    "text": "bis zum 30.09.2026",
                },
                "quote": MIXED_CREDIT,
            },
            {
                "kind": "payment",
                "title": "New monthly prepayment",
                "amount": 210.0,
                "recurrence": {"interval": 1, "unit": "months"},
                "date": {"type": "fixed", "date": "2026-10-01", "nature": "payment", "text": "ab 01.10.2026"},
                "quote": MIXED_PREPAYMENT,
            },
        ],
    },
)

INCREASE_QUOTE = "Wir bitten Sie um Zustimmung zur Erhöhung der Miete auf die ortsübliche Vergleichsmiete."
INCREASE_PAY = "Neue monatliche Miete 670,00 EUR ab dem 01.12.2026."
#: A § 558 request whose reading has the new total as a recurring payment.
RENT_INCREASE = Letter(
    marker="Mieterhoehungsverlangen Musterweg",
    pages=(
        (
            "Hausverwaltung Muster GmbH",
            "SPECIMEN",
            "Mieterhoehungsverlangen Musterweg",
            INCREASE_QUOTE,
            INCREASE_PAY,
        ),
    ),
    payload={
        "kind": "rent_lease",
        "area": "home",
        "title": "Rent increase request",
        "sender": {"name": "Hausverwaltung Muster GmbH", "kind": "landlord"},
        "document_date": "2026-09-24",
        "summary": "Your landlord asks you to agree to a rent of 670 EUR.",
        "explanation": "Decide.",
        "items": [
            {
                "kind": "payment",
                "title": "New monthly rent",
                "amount": 670.0,
                "recurrence": {"interval": 1, "unit": "months"},
                "date": {
                    "type": "fixed",
                    "date": "2026-12-01",
                    "nature": "payment",
                    "text": "ab dem 01.12.2026",
                },
                "quote": INCREASE_PAY,
            }
        ],
        "change": {
            "type": "price_increase",
            "old_amount": 640.0,
            "new_amount": 670.0,
            "quote": INCREASE_QUOTE,
        },
    },
)

CURRENT_PAY = "Ihre derzeitige Miete von 640,00 EUR ist weiterhin zum 01.10.2026 fällig."
NEW_RENT_UNDATED = "Die neue Miete beträgt 670,00 EUR."
#: A § 558 request whose reading has the current rent as a payment next to an
#: undated new rent — only the new rent is "decide before you pay".
RENT_INCREASE_CURRENT = Letter(
    marker="Mieterhoehung mit laufender Miete",
    pages=(
        (
            "Hausverwaltung Muster GmbH",
            "SPECIMEN",
            "Mieterhoehung mit laufender Miete",
            INCREASE_QUOTE,
            CURRENT_PAY,
            NEW_RENT_UNDATED,
        ),
    ),
    payload={
        **RENT_INCREASE.payload,
        "items": [
            {
                "kind": "payment",
                "title": "Rent for October",
                "amount": 640.0,
                "date": {
                    "type": "fixed",
                    "date": "2026-10-01",
                    "nature": "payment",
                    "text": "zum 01.10.2026",
                },
                "quote": CURRENT_PAY,
            },
            {
                "kind": "payment",
                "title": "New monthly rent",
                "amount": 670.0,
                "date": {"type": "none", "nature": "payment", "text": ""},
                "quote": NEW_RENT_UNDATED,
            },
        ],
        "change": {**RENT_INCREASE.payload["change"], "effective_date": "2026-12-01"},
    },
)

#: An ordinary notice ending the tenancy five weeks after its date — the objection date
#: (31 Aug 2026) had passed when it was written.
SHORT_NOTICE = _notice(
    "Kuendigung zum Oktober",
    "hiermit kündigen wir das Mietverhältnis fristgerecht zum 31.10.2026.",
    end="2026-10-31",
)
#: An ordinary notice dated 25 Aug "zum 31.10.2026" — more than two months away,
#: but earlier than a notice arriving after the third working day of August can end the tenancy (30 Nov).
SHORT_PERIOD_NOTICE = Letter(
    marker="Kuendigung zu kurz",
    pages=(("Hausverwaltung Muster GmbH", "SPECIMEN", "Kuendigung zu kurz", "zum 31.10.2026"),),
    payload={
        **_notice(
            "x", "hiermit kündigen wir das Mietverhältnis fristgerecht zum 31.10.2026.", end="2026-10-31"
        ).payload,
        "document_date": "2026-08-25",
    },
)


OBJECTION_BY = "Ein Widerspruch muss uns bis spätestens 31.01.2027 in Textform zugehen."
#: A notice whose end the reading missed, but whose own objection date it read.
OBJECTION_DATE_ONLY = Letter(
    marker="Kuendigung mit Widerspruchsfrist",
    pages=(("Hausverwaltung Muster GmbH", "SPECIMEN", "Kuendigung mit Widerspruchsfrist", OBJECTION_BY),),
    payload={
        **_notice("x", "hiermit kündigen wir das Mietverhältnis fristgerecht.", end=None).payload,
        "items": [
            {
                "kind": "deadline",
                "title": "Object to the notice",
                "date": {
                    "type": "fixed",
                    "date": "2027-01-31",
                    "nature": "objection",
                    "text": "bis spätestens 31.01.2027",
                },
                "quote": OBJECTION_BY,
            }
        ],
    },
)
COURT_ASKS = "Sie erhalten Gelegenheit, binnen zwei Wochen nach Zustellung Stellung zu nehmen."
#: A court's letter that isn't an order: its period still runs from delivery (§ 180 ZPO).
COURT_REQUEST = Letter(
    marker="Aufforderung zur Stellungnahme",
    pages=(("Amtsgericht Musterstadt", "SPECIMEN", "Aufforderung zur Stellungnahme", COURT_ASKS),),
    payload={
        "kind": "authority_letter",
        "area": "money",
        "title": "Request for your comment",
        "sender": {"name": "Amtsgericht Musterstadt", "kind": "authority"},
        "document_date": "2026-09-21",
        "summary": "The court asks for your comment.",
        "explanation": "Answer in time.",
        "items": [
            {
                "kind": "deadline",
                "title": "Comment",
                "date": {
                    "type": "relative",
                    "anchor": "receipt",
                    "amount": 2,
                    "unit": "weeks",
                    "nature": "declaration",
                    "text": "binnen zwei Wochen nach Zustellung",
                },
                "quote": COURT_ASKS,
            }
        ],
    },
)

PUBLIC_DISMISSAL_QUOTE = "hiermit kündigen wir das Arbeitsverhältnis fristgerecht zum 31.03.2027."
PUBLIC_ACTION_QUOTE = "Klage muss innerhalb von drei Wochen nach Zugang der Kündigung erhoben werden."


def _public_dismissal(marker: str, date_spec: dict[str, Any]) -> Letter:
    """A city's dismissal of its employee, read as an authority's letter (§ 4 KSchG)."""
    return Letter(
        marker=marker,
        pages=(
            (
                "Stadt Musterstadt - Personalamt",
                "SPECIMEN",
                marker,
                PUBLIC_DISMISSAL_QUOTE,
                PUBLIC_ACTION_QUOTE,
            ),
        ),
        payload={
            "kind": "employment",
            "area": "work",
            "title": "Dismissal by the city",
            "sender": {"name": "Stadt Musterstadt - Personalamt", "kind": "authority"},
            "document_date": "2026-09-21",
            "summary": "The city ends your job on 31 Mar 2027.",
            "explanation": "Get advice.",
            "contract": {"name": "Arbeitsvertrag", "category": "employment"},
            "items": [
                {
                    "kind": "deadline",
                    "title": "Kündigungsschutzklage",
                    "date": {"nature": "objection", "legal_basis": "§ 4 KSchG", **date_spec},
                    "quote": PUBLIC_ACTION_QUOTE,
                }
            ],
            "change": {
                "type": "termination_by_provider",
                "effective_date": "2027-03-31",
                "quote": PUBLIC_DISMISSAL_QUOTE,
            },
            "urgency": "high",
        },
    )


PUBLIC_DISMISSAL = _public_dismissal(
    "Kuendigung Personalamt",
    {
        "type": "relative",
        "anchor": "deemed_delivery",
        "delivery_rule": "de_admin_post",
        "amount": 3,
        "unit": "weeks",
        "text": "innerhalb von drei Wochen nach Zugang der Kündigung",
    },
)
#: The same, read as counting from a later start the reading names: the law's own date must still show.
PUBLIC_DISMISSAL_LATER = _public_dismissal(
    "Kuendigung Personalamt zugestellt",
    {
        "type": "relative",
        "anchor": "explicit_date",
        "anchor_date": "2026-09-28",
        "amount": 3,
        "unit": "weeks",
        "text": "innerhalb von drei Wochen nach Zugang der Kündigung",
    },
)

#: A dismissal whose reading leaves ``change`` empty — as the model does for most dismissals — and writes the end
#: into the contract and a key fact; its own to-dos ask to register "umgehend" (no date) and for the court action in
#: three weeks without naming the KSchG.
LEFT_OUT_NOTICE = "Hiermit kündigen wir Ihr Arbeitsverhältnis ordentlich zum 31.03.2027."
LEFT_OUT_REGISTER = "Bitte melden Sie sich umgehend bei der Agentur für Arbeit arbeitsuchend."
LEFT_OUT_ACTION = "Eine Klage muss innerhalb von drei Wochen nach Zugang erhoben werden."
DISMISSAL_END_ELSEWHERE = Letter(
    marker="Kuendigung Lagerlogistik Hafen",
    pages=(
        (
            "Lagerlogistik Hafen GmbH · Kaistraße 4 · 20457 Hamburg",
            "SPECIMEN",
            "Hamburg, 23.09.2026",
            "Kuendigung Lagerlogistik Hafen",
            "Persönlich übergeben am 24.09.2026 im Personalbüro.",
            LEFT_OUT_NOTICE,
            LEFT_OUT_REGISTER,
            LEFT_OUT_ACTION,
        ),
    ),
    payload={
        "kind": "employment",
        "high_stakes_kind": "dismissal",
        "area": "work",
        "title": "Dismissal by Lagerlogistik Hafen",
        "sender": {"name": "Lagerlogistik Hafen GmbH", "kind": "employer"},
        "document_date": "2026-09-23",
        "summary": "Your employer ends your job on 31 Mar 2027.",
        "explanation": "Register as job-seeking and get advice.",
        "contract": {
            "name": "Arbeitsvertrag",
            "category": "employment",
            "end_date": "2027-03-31",
            "quotes": [LEFT_OUT_NOTICE],
        },
        "key_facts": [
            {"label": "Termination date (Kündigung zum)", "value": "31.03.2027", "quote": LEFT_OUT_NOTICE},
        ],
        "items": [
            {
                "kind": "deadline",
                "title": "File a lawsuit against the dismissal",
                "date": {
                    "type": "relative",
                    "anchor": "receipt",
                    "anchor_date": "2026-09-24",
                    "amount": 3,
                    "unit": "weeks",
                    "nature": "objection",
                    "text": "innerhalb von drei Wochen nach Zugang",
                },
                "quote": LEFT_OUT_ACTION,
            },
            {
                "kind": "task",
                "title": "Register as job-seeking with the Agentur für Arbeit",
                "date": {"type": "none", "nature": "declaration", "text": "umgehend"},
                "quote": LEFT_OUT_REGISTER,
            },
        ],
        "change": None,
        "urgency": "high",
    },
)

EARLY_PAY = "Neue monatliche Miete 670,00 EUR ab dem 01.11.2026."
#: A § 558 request that names an earlier start than the law allows (1 Dec).
RENT_INCREASE_EARLY = Letter(
    marker="Mieterhoehungsverlangen Lindenweg",
    pages=(
        (
            "Hausverwaltung Muster GmbH",
            "SPECIMEN",
            "Mieterhoehungsverlangen Lindenweg",
            INCREASE_QUOTE,
            EARLY_PAY,
        ),
    ),
    payload={
        **RENT_INCREASE.payload,
        "items": [
            {
                **RENT_INCREASE.payload["items"][0],
                "date": {
                    "type": "fixed",
                    "date": "2026-11-01",
                    "nature": "payment",
                    "text": "ab dem 01.11.2026",
                },
                "quote": EARLY_PAY,
            }
        ],
    },
)

#: Routed by the first marker found: the letters that quote another's marker come first.
LETTERS = (
    RENT_INCREASE_EARLY,
    PUBLIC_DISMISSAL_LATER,
    PUBLIC_DISMISSAL,
    FRISTLOS_ARREARS,
    REMINDER,
    LATE_MIXED,
    DISMISSAL_END_ELSEWHERE,
    RENT_INCREASE,
    RENT_INCREASE_CURRENT,
    SHORT_NOTICE,
    SHORT_PERIOD_NOTICE,
    OBJECTION_DATE_ONLY,
    COURT_REQUEST,
    LATE_STATEMENT,
    MB_PAYMENT_ONLY,
    MISREAD_END,
    END_IN_HEADING,
    PLAIN_END_IN_HEADING,
    ON_TIME_NOTICE,
    BAILIFF,
    CLAIMANT,
    SEVERANCE,
    LABOUR_MAHNBESCHEID,
    MAHNBESCHEID,
    DISMISSAL,
    STATEMENT,
    HILFSWEISE_NEXT,
    HILFSWEISE_NO_END,
    HILFSWEISE,
    FRISTLOS,
    NEXT_POSSIBLE_HINT,  # before the notice whose marker starts its own
    NEXT_POSSIBLE,
    ONLY_EXTRAORDINARY,
)


@pytest.fixture(autouse=True)
def pinned_today() -> Iterator[None]:
    clock.set_today(TODAY)
    yield
    clock.set_today(None)


def _router() -> ApiRouter:
    router = ApiRouter()
    Router.__init__(router, letters=LETTERS)
    return router


async def _read(api: Api, letter: Letter) -> str:
    body = await api.upload((f"{letter.marker}.pdf", letter.pdf()))
    await api.read_all()
    return str(body["documents"][0]["id"])


def _by_origin(api: Api, doc_id: str) -> dict[str, list[Item]]:
    found: dict[str, list[Item]] = {}
    for item in api.ctx.store.list_items(doc_id=doc_id):
        found.setdefault(item.origin, []).append(item)
    return found


async def test_a_court_payment_order_is_filed_routed_and_carries_the_advice_card(data_dir: Path) -> None:
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, MAHNBESCHEID)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "court_payment_order"
        [objection] = detail["items"]  # the letter's own deadline follows the court rule: no duplicate
        assert objection["origin"] == "extracted"
        assert (
            objection["due_date"] == "2026-10-05"
        )  # from the letter's date until the envelope date is known
        assert "zpo_692" in objection["computation"]["rule_ids"]
        assert objection["computation"]["confidence"] == "low"
        advice = detail["advice"]
        assert advice["kind"] == "court_payment_order" and advice["urgent"] is True
        assert advice["help"][0]["name"].startswith("Rechtsantragstelle")
        assert any(
            "may be time-barred" in fact["title"].lower() or "may be time-barred" in fact["text"]
            for fact in advice["facts"]
        )

        # the envelope date: two weeks from Thu 24 Sep
        response = await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-24"})
        assert response.status_code == 200
        [objection_item] = api.ctx.store.list_items(doc_id=doc_id)
        assert objection_item.due_date == "2026-10-08"
        assert objection_item.computation is not None and objection_item.computation.confidence == "medium"

        filtered = (await api.client.get("/api/documents", params={"kind": "court_payment_order"})).json()
        assert [doc["id"] for doc in filtered] == [doc_id]


#: The same order with the server's note on it ("Zugestellt am …"): the day it was served.
SERVED_MAHNBESCHEID = replace(
    MAHNBESCHEID,
    marker="Zugestellt am 24.09.2026",
    pages=(
        (
            *MAHNBESCHEID.pages[0][:4],
            "Zugestellt am 24.09.2026 (Vermerk der Zustellerin auf dem Umschlag).",
            *MAHNBESCHEID.pages[0][4:],
        ),
    ),
)


@pytest.mark.parametrize("read_its_deadline", [True, False], ids=["its-own-to-do", "the-law-s-to-do"])
async def test_a_court_order_that_states_its_service_day_counts_from_it(
    data_dir: Path, read_its_deadline: bool
) -> None:
    """The server's note on the letter is the day the two weeks run from (§ 692 Abs. 1 Nr. 3 ZPO) — for the
    reading's own to-do and the law's alike: neither asks for the envelope's date, and no earlier to-do counted
    from the letter's date is filed beside the letter's own."""
    letter = SERVED_MAHNBESCHEID
    if not read_its_deadline:
        letter = replace(letter, payload={**letter.payload, "items": []})
    async with api_for(data_dir, router=_router_for(letter)) as api:
        doc_id = await _read(api, letter)
        [objection] = api.ctx.store.list_items(doc_id=doc_id)
        assert objection.origin == ("extracted" if read_its_deadline else "rule")
        assert objection.computation is not None
        assert (objection.due_date, objection.computation.confidence) == ("2026-10-08", "medium")
        assert "Thu 24 Sep 2026 (as stated on the letter)" in objection.computation.summary
        assert not any("yellow envelope" in warning for warning in objection.computation.warnings)
        # the card doesn't send the person to a question the page no longer asks
        card = (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]
        assert card["steps"][0].startswith("The period counts from the delivery date the letter states")
        # a date the person sets is no day the letter states: the card asks for the envelope's again
        await api.client.patch(f"/api/items/{objection.id}", json={"due_date": "2026-10-07"})
        card = (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]
        assert card["steps"][0].startswith("Find the delivery date on the yellow envelope")


DELIVERED_DISMISSAL = replace(
    DISMISSAL,
    marker="Durch Boten am 25.09.2026",
    pages=(
        (
            *DISMISSAL.pages[0][:3],
            "Durch Boten am 25.09.2026 um 10:20 Uhr in Ihren Briefkasten eingeworfen.",
            *DISMISSAL.pages[0][3:],
        ),
    ),
)


async def test_a_dismissal_that_states_its_delivery_day_counts_every_date_from_it(data_dir: Path) -> None:
    """The three weeks for the court action and the registration as job-seeking alike: both receipts name the day, so
    the page doesn't say they count from the letter's date, and the card doesn't ask for the day."""
    async with api_for(data_dir, router=_router_for(DELIVERED_DISMISSAL)) as api:
        doc_id = await _read(api, DELIVERED_DISMISSAL)
        items = [item for item in api.ctx.store.list_items(doc_id=doc_id) if item.computation is not None]
        assert {rule for item in items for rule in item.computation.rule_ids} >= {"kschg_4", "sgb3_38"}
        assert all(from_stated_delivery(item.computation) for item in items)
        card = (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]
        assert card["steps"][0].startswith("The three weeks count from the delivery day the letter states")


async def test_a_labour_courts_payment_order_gives_one_week(data_dir: Path) -> None:
    """§ 46a Abs. 3 ArbGG: one week, not the two weeks of § 692 ZPO — in the dates, the card and the
    sending advice."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, LABOUR_MAHNBESCHEID)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "court_payment_order"
        [objection] = detail["items"]  # counted under the labour court's rule: no second to-do
        assert objection["due_date"] == "2026-09-28" and objection["computation"]["confidence"] == "low"
        assert "arbgg_46a" in objection["computation"]["rule_ids"]
        assert not any("two weeks" in w for w in objection["computation"]["warnings"])
        advice = detail["advice"]
        assert advice["urgent"] and "one week" in advice["title"]
        assert all("online-mahnantrag" not in link["url"] for link in advice["help"])
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-23"})
        [item] = api.ctx.store.list_items(doc_id=doc_id)
        assert item.due_date == "2026-09-30"


async def test_correcting_the_kind_reroutes_the_dates(data_dir: Path) -> None:
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, MAHNBESCHEID)
        response = await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "authority_letter"})
        assert response.status_code == 200
        [item] = api.ctx.store.list_items(doc_id=doc_id)
        assert item.computation is not None and "zpo_692" not in item.computation.rule_ids
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["advice"] is None

        activity = (await api.client.get("/api/activity")).json()
        assert any(
            entry["kind"] == "document.kind" and entry["data"]["kind"] == "authority_letter"
            for entry in activity
        )

        # re-reading keeps the person's correction, although it is the model's own kind
        await api.client.post(f"/api/documents/{doc_id}/reprocess")
        await api.read_all()
        assert (api.ctx.store.get_document(doc_id) or pytest.fail()).kind == "authority_letter"


async def test_a_kind_chosen_while_the_letter_is_read_again_is_kept(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The person files the letter as another kind after a re-read took its snapshot of
    the letter and before it commits. The commit reads the letter again (under the ledger lock), sees the
    chosen kind and its "kind chosen" entry, and keeps both."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, MAHNBESCHEID)
        real_commit = pipeline.commit_ledger

        def patched_in_between(store: Any, data: Any, **kwargs: Any) -> Any:
            assert data.document.kind == "court_payment_order"  # the re-read's snapshot
            documents._patch(store, doc_id, {"kind": "authority_letter"}, None, date.fromisoformat(TODAY))
            return real_commit(store, data, **kwargs)

        monkeypatch.setattr(pipeline, "commit_ledger", patched_in_between)
        await api.client.post(f"/api/documents/{doc_id}/reprocess")
        await api.read_all()
        assert (api.ctx.store.get_document(doc_id) or pytest.fail()).kind == "authority_letter"
        assert all(item.origin != "rule" for item in api.ctx.store.list_items(doc_id=doc_id))


async def test_choosing_a_kind_writes_it_and_its_entry_together_under_the_ledger_lock(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The kind and the "kind chosen" entry are written in one transaction under the ledger lock, before
    the dates are recomputed: no re-read can commit in between and file the letter under code's kind."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, MAHNBESCHEID)
        lock = pipeline.ledger_lock()
        real_apply, real_recompute = documents._apply_patch, documents.recompute_document_items
        seen: list[str] = []

        def apply_patch(store: Any, doc: str, changes: dict[str, object]) -> Any:
            assert lock.locked()
            seen.append("patch")
            return real_apply(store, doc, changes)

        def recompute(store: Any, document: Any, today: Any, **kw: Any) -> Any:
            chosen = store.last_activity("document", doc_id, [KIND_CHOSEN])
            assert chosen is not None and chosen.data["kind"] == "authority_letter"
            seen.append("recompute")
            return real_recompute(store, document, today, **kw)

        monkeypatch.setattr(documents, "_apply_patch", apply_patch)
        monkeypatch.setattr(documents, "recompute_document_items", recompute)
        response = await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "authority_letter"})
        assert response.status_code == 200 and seen == ["patch", "recompute"]


async def test_a_letter_filed_before_ordnung_knew_its_kind_gets_it_when_read_again(data_dir: Path) -> None:
    """An older Ordnung filed a Mahnbescheid under the model's kind. That is no correction by the
    person, so "Read again" files it as a court order with its card and its rule to-do."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, MAHNBESCHEID)
        api.ctx.store.update_document(doc_id, kind="authority_letter")  # as an older version stored it
        await api.client.post(f"/api/documents/{doc_id}/reprocess")
        await api.read_all()
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "court_payment_order"
        assert detail["advice"] is not None and detail["advice"]["urgent"]


async def test_a_dismissal_gets_the_deadlines_the_law_adds(data_dir: Path) -> None:
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, DISMISSAL)
        document = api.ctx.store.get_document(doc_id)
        assert document is not None and document.kind == "dismissal"
        assert document.status == "processed"  # a deadline set by law has no quote to check
        rules = {item.slot_key: item for item in _by_origin(api, doc_id)["rule"]}
        court, register = rules["rule:kschg_4"], rules["rule:sgb3_38"]
        assert (
            court.due_date == "2026-10-15" and court.priority == "critical"
        )  # 3 weeks from the letter's date
        assert court.computation is not None and court.computation.confidence == "low"
        assert register.due_date == "2026-09-30"  # three months before 31 Dec
        assert not needs_check(court) and court.grounding == "model_read" and court.evidence == []
        assert court.date_spec is not None and court.date_spec.anchor == "receipt"

        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["advice"]["kind"] == "dismissal" and detail["advice"]["urgent"]

        # the person confirms the arrival: the rule to-dos follow
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-25"})
        court_after = api.ctx.store.get_item(court.id)
        assert court_after is not None and court_after.due_date == "2026-10-16"
        assert court_after.computation is not None and court_after.computation.confidence == "medium"


async def test_a_public_employers_dismissal_counts_from_its_arrival(data_dir: Path) -> None:
    """A dismissal is a private-law declaration that takes effect on receipt (§ 130 BGB, § 4
    S. 1 KSchG), from a city as from a company — never with the VwVfG's delivery fiction (15 Oct, and the
    law's to-do suppressed behind it), but three weeks from the letter's date until it arrived: 12 Oct."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, PUBLIC_DISMISSAL)
        assert api.ctx.store.get_document(doc_id).kind == "dismissal"  # type: ignore[union-attr]
        found = _by_origin(api, doc_id)
        [action] = found["extracted"]
        assert action.due_date == "2026-10-12"
        assert action.computation is not None and "posting_day" not in action.computation.rule_ids
        assert {item.slot_key for item in found["rule"]} == {"rule:sgb3_38"}  # the letter's own to-do is it


async def test_the_laws_date_is_kept_when_the_letters_own_date_is_later(data_dir: Path) -> None:
    """A letter's own date computed under the rule never hides the law's date when it is later (here read from a
    later start) — and the duty is filed once: the letter's own to-do takes the earlier, law's date, and says which
    date its own wording gave."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, PUBLIC_DISMISSAL_LATER)
        found = _by_origin(api, doc_id)
        [action] = found["extracted"]
        assert action.due_date == "2026-10-12" and action.computation is not None
        assert "kschg_4" in action.computation.rule_ids
        assert any("19 Oct 2026" in note and "earlier" in note for note in action.computation.warnings)
        assert {item.slot_key for item in found.get("rule", [])} == {"rule:sgb3_38"}


@pytest.mark.parametrize(
    "act",
    [
        {"status": "snoozed", "snoozed_until": "2026-09-28"},
        {"status": "done"},
        {"status": "dismissed"},
        {"title": "Zur Anwältin gehen", "priority": "low"},
        "confirm",
    ],
)
async def test_a_to_do_that_stands_for_the_laws_deadline_does_so_after_the_person_acted_on_it(
    data_dir: Path, act: dict[str, str] | str
) -> None:
    """A new arrival day moves the law's date (12 Oct) by a day, also for a to-do the person snoozed, confirmed, edited
    or closed: it never falls back to the later date the letter's own wording gave (19 Oct), and nothing else the
    person set is changed. The to-do goes on being the duty's only one."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, PUBLIC_DISMISSAL_LATER)
        [action] = _by_origin(api, doc_id)["extracted"]
        if act == "confirm":
            answer = await api.client.post(f"/api/items/{action.id}/confirm")
        else:
            answer = await api.client.patch(f"/api/items/{action.id}", json=act)
        assert answer.status_code == 200
        acted = api.ctx.store.get_item(action.id)
        assert acted is not None
        for received, due in (("2026-09-22", "2026-10-13"), ("2026-09-23", "2026-10-14")):
            await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": received})
            found = _by_origin(api, doc_id)
            [action] = found["extracted"]
            assert action.due_date == due and action.computation is not None
            assert (action.send_by, action.computation.due_date) == (action.computation.send_by, due)
            for name in ("status", "title", "priority", "action", "consequence", "grounding"):
                assert getattr(action, name) == getattr(acted, name), name
            assert {item.slot_key for item in found["rule"]} == {"rule:sgb3_38"}


def _dated_19_october(*titles: str) -> Letter:
    """The same dismissal, its to-dos dated "bis zum 19.10.2026" and only their titles saying what they are for."""
    payload = copy.deepcopy(PUBLIC_DISMISSAL_LATER.payload)
    day = {"type": "fixed", "date": "2026-10-19", "nature": "objection", "text": "bis zum 19.10.2026"}
    payload["items"] = [
        {"kind": kind, "title": title, "date": day, "quote": PUBLIC_ACTION_QUOTE}
        for kind, title in zip(("deadline", "task"), titles, strict=False)
    ]
    marker = f"{PUBLIC_DISMISSAL_LATER.marker} (19.10.)"
    pages = tuple(
        tuple(marker if line == PUBLIC_DISMISSAL_LATER.marker else line for line in page)
        for page in PUBLIC_DISMISSAL_LATER.pages
    )
    return replace(PUBLIC_DISMISSAL_LATER, marker=marker, pages=pages, payload=payload)


@pytest.mark.parametrize(
    "act",
    [
        {"status": "snoozed", "snoozed_until": "2026-09-28"},
        {"title": "Zur Anwältin gehen"},
        {"status": "done"},
    ],
)
async def test_an_arrival_day_corrected_twice_ends_at_the_laws_date(
    data_dir: Path, act: dict[str, str]
) -> None:
    """Typed wrong (30 Sep), the law's date is after the letter's own (19 Oct), which then counts. Put right, the law's
    counts again — also when nothing but the title it was read with said what the to-do is for."""
    letter = _dated_19_october("Kündigungsschutzklage")
    async with api_for(data_dir, router=_router_for(letter)) as api:
        doc_id = await _read(api, letter)
        [action] = _by_origin(api, doc_id)["extracted"]
        await api.client.patch(f"/api/items/{action.id}", json=act)
        shown = []
        for received in ("2026-09-22", "2026-09-30", "2026-09-22"):
            await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": received})
            [action] = _by_origin(api, doc_id)["extracted"]
            shown.append(action.due_date)
        assert shown == ["2026-10-13", "2026-10-19", "2026-10-13"]


@pytest.mark.parametrize("dismissed", [0, 1])
async def test_the_laws_date_goes_to_the_open_to_do_not_to_one_dismissed(
    data_dir: Path, dismissed: int
) -> None:
    letter = _dated_19_october(
        "Klage beim Arbeitsgericht erheben", "Kündigungsschutzklage: Anwalt beauftragen"
    )
    async with api_for(data_dir, router=_router_for(letter)) as api:
        doc_id = await _read(api, letter)
        items = _by_origin(api, doc_id)["extracted"]
        gone, kept = items[dismissed], items[1 - dismissed]
        await api.client.patch(f"/api/items/{gone.id}", json={"status": "dismissed"})
        await api.client.patch(
            f"/api/items/{kept.id}", json={"status": "snoozed", "snoozed_until": "2026-09-28"}
        )
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-22"})
        after = api.ctx.store.get_item(kept.id)
        assert after is not None and after.due_date == "2026-10-13"


@pytest.mark.parametrize("titles", [(0, 1), (1, 0)])
async def test_the_laws_date_stays_with_the_to_do_that_showed_it(
    data_dir: Path, titles: tuple[int, int]
) -> None:
    """Of two for the same deadline, the confirmed one keeps the law's date, whichever the letter names first."""
    names = ("Kündigungsschutzklage erheben", "Klage beim Arbeitsgericht: Anwalt beauftragen")
    letter = _dated_19_october(*(names[index] for index in titles))
    async with api_for(data_dir, router=_router_for(letter)) as api:
        doc_id = await _read(api, letter)
        [shows] = [item for item in _by_origin(api, doc_id)["extracted"] if item.due_date == "2026-10-12"]
        await api.client.post(f"/api/items/{shows.id}/confirm")
        await api.client.put("/api/profile", json={"postal_buffer_days": 6})
        dates = {item.id: item.due_date for item in _by_origin(api, doc_id)["extracted"]}
        assert dates.pop(shows.id) == "2026-10-12" and list(dates.values()) == ["2026-10-19"]


async def test_the_laws_date_never_moves_to_a_snoozed_to_do_that_didnt_show_it(data_dir: Path) -> None:
    """The snoozed one's own month counts from the arrival, so its date moves too: that doesn't make it the law's."""
    letter = _dated_19_october(
        "Klage beim Arbeitsgericht erheben", "Kündigungsschutzklage: Anwalt beauftragen"
    )
    letter.payload["items"][0]["date"] = {
        "type": "relative",
        "anchor": "receipt",
        "amount": 1,
        "unit": "months",
        "nature": "objection",
        "text": "innerhalb eines Monats nach Zugang",
    }
    letter.payload["items"][1]["date"] |= {"date": "2026-10-26", "text": "bis zum 26.10.2026"}
    async with api_for(data_dir, router=_router_for(letter)) as api:
        doc_id = await _read(api, letter)
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "other"})
        [month] = [i for i in _by_origin(api, doc_id)["extracted"] if i.title.startswith("Klage beim")]
        snooze = {"status": "snoozed", "snoozed_until": "2026-09-30"}
        await api.client.patch(f"/api/items/{month.id}", json=snooze)
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "dismissal"})
        shown = []
        for received in (None, "2026-09-22"):
            await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": received})
            [item] = [i for i in _by_origin(api, doc_id)["extracted"] if i.id != month.id]
            shown.append(item.due_date)
        assert shown == ["2026-10-12", "2026-10-13"]


@pytest.mark.parametrize("title", ["Decide whether to sue against the dismissal", "Zur Anwältin gehen"])
async def test_the_laws_date_stays_when_a_new_reading_calls_the_to_do_something_else(
    data_dir: Path, title: str
) -> None:
    """Read again, Claude words the title without naming the duty: the edited to-do still stands for the deadline."""
    letter = _dated_19_october("Decide whether to sue against the dismissal")
    router = _router_for(letter)
    async with api_for(data_dir, router=router) as api:
        doc_id = await _read(api, letter)
        [action] = _by_origin(api, doc_id)["extracted"]
        await api.client.patch(f"/api/items/{action.id}", json={"title": title, "priority": "high"})
        router.payloads[letter.marker]["items"][0]["title"] = (
            "Decide whether to challenge the dismissal in court"
        )
        await api.client.post(f"/api/documents/{doc_id}/reprocess")
        await api.read_all()
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-22"})
        [action] = _by_origin(api, doc_id)["extracted"]
        assert (action.due_date, action.title) == ("2026-10-13", title)


async def test_the_new_rent_never_takes_the_date_to_consent_by(data_dir: Path) -> None:
    """Both cite § 558b BGB, but the rent is a payment: with the law's to-do deleted, its date goes to nobody."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, RENT_INCREASE)
        for law in _by_origin(api, doc_id)["rule"]:
            await api.client.delete(f"/api/items/{law.id}")
        shown = []
        for received in ("2026-10-20", "2026-09-28"):
            await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": received})
            shown += [item.due_date for item in _by_origin(api, doc_id)["extracted"] if "rent" in item.title]
        assert shown == ["2027-01-01", "2027-01-01"]  # by law; a repeating to-do never moves back


async def test_a_letter_said_to_be_a_dismissal_later_gets_the_laws_to_do_beside_one_acted_on(
    data_dir: Path,
) -> None:
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, PUBLIC_DISMISSAL_LATER)
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "other"})
        [action] = _by_origin(api, doc_id)["extracted"]
        assert action.due_date == "2026-10-19"
        await api.client.patch(f"/api/items/{action.id}", json={"status": "dismissed"})
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "dismissal"})
        for received, due in ((None, "2026-10-12"), ("2026-09-22", "2026-10-13")):
            if received:
                await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": received})
            [law] = [item for item in _by_origin(api, doc_id)["rule"] if item.slot_key == "rule:kschg_4"]
            assert (law.due_date, law.status) == (due, "open")


async def test_a_confirmed_to_do_with_only_the_laws_date_keeps_one(data_dir: Path) -> None:
    """ "Melden Sie sich umgehend arbeitsuchend" gives no date: the to-do has the law's (§ 38 SGB III), and still has it
    when a new arrival day comes after the person confirmed it."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, DISMISSAL_END_ELSEWHERE)
        [item] = [item for item in _by_origin(api, doc_id)["extracted"] if "job-seeking" in item.title]
        assert item.due_date == "2026-12-31"
        assert (await api.client.post(f"/api/items/{item.id}/confirm")).status_code == 200
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-22"})
        after = api.ctx.store.get_item(item.id)
        assert after is not None and after.due_date == "2026-12-31"


async def test_a_date_the_person_set_stays_when_the_laws_date_moves(data_dir: Path) -> None:
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, PUBLIC_DISMISSAL_LATER)
        [action] = _by_origin(api, doc_id)["extracted"]
        for mine in ("2026-10-09", "2026-10-20"):
            await api.client.patch(f"/api/items/{action.id}", json={"due_date": mine})
            await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-22"})
            [action] = _by_origin(api, doc_id)["extracted"]
            assert (action.due_date, action.due_date_source) == (mine, "manual")


async def test_a_dismissal_s_end_read_outside_the_change_dates_its_one_registration_to_do(
    data_dir: Path,
) -> None:
    """The reading left ``change`` empty and wrote the end into the contract: the registration counts three months
    back from that end (§ 38 SGB III: Thu 31 Dec 2026), not three days after the letter arrived. Each duty is filed
    once: the letter's own "melden Sie sich umgehend" takes the law's date, and its court action in three weeks is
    the law's (§ 4 KSchG) — no to-do of the law's next to them. Confirming another arrival day recomputes both; the
    registration is recomputed from its own reading first (no date) and takes the law's date again: it is reported
    once, as it ends up."""
    from ordnung.api.routes.dates import recompute_document_items

    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, DISMISSAL_END_ELSEWHERE)
        found = _by_origin(api, doc_id)
        assert "rule" not in found
        by_title = {item.title: item for item in found["extracted"]}
        register = by_title["Register as job-seeking with the Agentur für Arbeit"]
        action = by_title["File a lawsuit against the dismissal"]
        assert register.due_date == "2026-12-31" and register.computation is not None
        assert "sgb3_38" in register.computation.rule_ids and register.computation.confidence == "high"
        assert register.priority == "high" and register.action and "Register online" in register.action
        assert not needs_check(register)
        assert action.due_date == "2026-10-15" and action.computation is not None
        assert "kschg_4" in action.computation.rule_ids
        # the reading's trace says why the law filed neither
        spans = (await api.client.get(f"/api/documents/{doc_id}/trace")).json()["spans"]
        outcomes = {
            span["key"].rpartition(":")[2]: span["attributes"]["reason"]
            for span in spans
            if ":law:" in span["key"]
        }
        assert outcomes == {"kschg_4": "covered", "sgb3_38": "answered"}

        store = api.ctx.store
        document = store.get_document(doc_id)
        assert document is not None
        changed = recompute_document_items(
            store, store.update_document(doc_id, received_date="2026-09-25"), date(2026, 9, 25)
        )
        assert sorted(item.title for item in changed) == sorted(by_title)  # each once
        assert {item.title: item.due_date for item in changed} == {
            "File a lawsuit against the dismissal": "2026-10-15",  # the earlier of the two days
            "Register as job-seeking with the Agentur für Arbeit": "2026-12-31",
        }
        again = store.get_item(register.id)
        assert again is not None and again.due_date == "2026-12-31" and again.computation is not None
        assert "sgb3_38" in again.computation.rule_ids
        assert "rule" not in _by_origin(api, doc_id)


async def test_rule_to_dos_survive_re_reading_and_leave_when_the_kind_is_corrected(data_dir: Path) -> None:
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, DISMISSAL)
        rules = {item.slot_key: item for item in _by_origin(api, doc_id)["rule"]}
        api.ctx.store.update_item(rules["rule:sgb3_38"].id, status="done")

        await api.client.post(f"/api/documents/{doc_id}/reprocess")
        await api.read_all()
        again = {item.slot_key: item for item in _by_origin(api, doc_id)["rule"]}
        assert {item.id for item in again.values()} == {item.id for item in rules.values()}
        assert again["rule:sgb3_38"].status == "done"

        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "employment"})
        left = _by_origin(api, doc_id).get("rule", [])
        assert [item.slot_key for item in left] == ["rule:sgb3_38"]  # done: kept; open: removed


COURT_ORDER_MENTIONS = [pytest.param(BAILIFF, id="bailiff"), pytest.param(CLAIMANT, id="claimant")]


async def test_letters_that_only_name_a_court_order_are_not_one(data_dir: Path) -> None:
    """A bailiff's letter (headed with the court's name) and the court's notice to the claimant name an
    order without asking the person to answer it: no court order, no two-week to-do, no urgent card."""

    async def check(folder: Path, letter: Letter) -> None:
        async with api_for(folder, router=_router()) as api:
            doc_id = await _read(api, letter)
            detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
            assert detail["document"]["kind"] == "authority_letter"
            assert detail["items"] == [] and detail["advice"] is None

    # each row reads its letter in a data folder of its own, awaited in turn
    folders = (data_dir / str(number) for number in count())
    await check_rows_async(COURT_ORDER_MENTIONS, lambda *row: check(next(folders), *row))


async def test_an_item_that_only_mentions_the_court_action_leaves_its_to_do(data_dir: Path) -> None:
    """The severance a § 1a KSchG dismissal offers names the court action; it is a payment, not the
    three-week deadline, so the law's to-do for the court action is still filed."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, SEVERANCE)
        found = _by_origin(api, doc_id)
        assert {item.slot_key for item in found["rule"]} == {"rule:kschg_4", "rule:sgb3_38"}
        [severance] = found["extracted"]
        assert severance.computation is not None and "kschg_4" not in severance.computation.rule_ids
        assert not any("court action" in warning for warning in severance.computation.warnings)


async def _receive(api: Any, doc_id: str, slot: str, *days: str) -> list[tuple[str, str | None]]:
    """The status and date of the law's own to-do ``slot`` after each arrival day the person enters."""
    shown = []
    for day in days:
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": day})
        shown += [
            (i.status, i.due_date) for i in _by_origin(api, doc_id).get("rule", []) if i.slot_key == slot
        ]
    return shown


@pytest.mark.parametrize(
    "act",
    [
        {"status": "dismissed"},
        {"status": "done"},
        {"due_date": "2026-10-20"},
        {"status": "snoozed", "snoozed_until": "2026-09-28"},
    ],
)
async def test_the_laws_own_to_do_outlives_a_mistyped_arrival_day(
    data_dir: Path, act: dict[str, str]
) -> None:
    """Filed beside a to-do the person acted on, the law's own stays when a mistyped arrival day puts its date after
    that one's: the day put right, the court action still has its open to-do."""
    letter = _dated_19_october("Kündigungsschutzklage")
    async with api_for(data_dir, router=_router_for(letter)) as api:
        doc_id = await _read(api, letter)
        [action] = _by_origin(api, doc_id)["extracted"]
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "other"})
        await api.client.patch(f"/api/items/{action.id}", json=act)
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "dismissal"})
        assert await _receive(api, doc_id, "rule:kschg_4", "2026-09-30", "2026-09-22") == [
            ("open", "2026-10-21"),
            ("open", "2026-10-13"),
        ]
        # read again while the day is wrong: nothing is lost then either
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-30"})
        await api.client.post(f"/api/documents/{doc_id}/reprocess")
        await api.read_all()
        assert await _receive(api, doc_id, "rule:kschg_4", "2026-09-22") == [("open", "2026-10-13")]


@pytest.mark.parametrize(
    "act",
    [
        {"description": "Termin bei der Anwältin am Montag"},
        {"title": "Zur Anwältin gehen", "priority": "low"},
        {"description": "Bis Freitag überlegen", "status": "snoozed", "snoozed_until": "2026-09-28"},
        "confirm",
    ],
)
async def test_the_laws_own_to_do_follows_its_date_after_the_person_edited_it(
    data_dir: Path, act: dict[str, str] | str
) -> None:
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, DISMISSAL)
        [court] = [item for item in _by_origin(api, doc_id)["rule"] if item.slot_key == "rule:kschg_4"]
        await _receive(api, doc_id, "rule:kschg_4", "2026-10-02")
        if act == "confirm":
            answer = await api.client.post(f"/api/items/{court.id}/confirm")
        else:
            answer = await api.client.patch(f"/api/items/{court.id}", json=act)
        assert answer.status_code == 200
        edited = api.ctx.store.get_item(court.id)
        assert edited is not None and edited.due_date == "2026-10-23"
        answer = await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-24"})
        after = api.ctx.store.get_item(court.id)
        assert after is not None and after.computation is not None
        assert (after.due_date, after.computation.due_date) == ("2026-10-15", "2026-10-15")
        assert after.send_by == after.computation.send_by
        for name in ("status", "title", "description", "priority", "action", "consequence", "grounding"):
            assert getattr(after, name) == getattr(edited, name), name


async def test_a_confirmed_objection_to_a_notice_follows_the_laws_date(data_dir: Path) -> None:
    """The end the law allows, and with it the last day to object, moves with the arrival day (§ 573c Abs. 1 BGB)."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, NEXT_POSSIBLE)
        [objection] = _by_origin(api, doc_id)["rule"]
        shown = await _receive(api, doc_id, "rule:bgb_574b", "2026-10-12")
        assert (await api.client.post(f"/api/items/{objection.id}/confirm")).status_code == 200
        shown += await _receive(api, doc_id, "rule:bgb_574b", "2026-09-28")
        assert shown == [("open", "2026-11-30"), ("open", "2026-10-31")]


async def test_a_confirmed_to_do_of_the_laws_own_stays_confirmed(data_dir: Path) -> None:
    """ "Please check", as the letter doesn't write the end it counts back from: once confirmed, a new arrival day
    doesn't ask again."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, MISREAD_END)
        [objection] = _by_origin(api, doc_id)["rule"]
        assert needs_check(objection)
        assert (await api.client.post(f"/api/items/{objection.id}/confirm")).status_code == 200
        await _receive(api, doc_id, "rule:bgb_574b", "2026-09-28")
        [objection] = _by_origin(api, doc_id)["rule"]
        assert not needs_check(objection)
        document = api.ctx.store.get_document(doc_id)
        assert document is not None and document.status == "processed"


@pytest.mark.parametrize("mine", ["2026-10-09", None])
async def test_a_date_the_person_gave_the_laws_own_to_do_stays(data_dir: Path, mine: str | None) -> None:
    """Set or removed by hand, it stays as they left it."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, DISMISSAL)
        [court] = [item for item in _by_origin(api, doc_id)["rule"] if item.slot_key == "rule:kschg_4"]
        await api.client.patch(f"/api/items/{court.id}", json={"due_date": mine})
        shown = await _receive(api, doc_id, "rule:kschg_4", "2026-10-02", "2026-09-24")
        assert shown == [("open", mine)] * 2


async def test_the_laws_own_to_do_says_what_its_date_counts_from_after_an_edit(data_dir: Path) -> None:
    """A notice that arrived too late ends the tenancy later: the to-do's text goes with its new date."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, ON_TIME_NOTICE)
        [objection] = _by_origin(api, doc_id)["rule"]
        assert "31 Mar 2027" in (objection.action or "")
        await api.client.patch(f"/api/items/{objection.id}", json={"description": "Mieterverein fragen"})
        await _receive(api, doc_id, "rule:bgb_574b", "2027-01-10")
        [objection] = _by_origin(api, doc_id)["rule"]
        assert (objection.due_date, objection.description) == ("2027-02-28", "Mieterverein fragen")
        assert "31 Mar 2027" not in (objection.action or "")


async def test_a_confirmed_to_do_of_the_laws_own_never_moves_with_a_new_reading(data_dir: Path) -> None:
    """Read again, the letter's end or date may be misread or missed: what the person confirmed stays, and a date is
    never lost."""
    letter = copy.deepcopy(ON_TIME_NOTICE)
    router = _router_for(letter)
    async with api_for(data_dir, router=router) as api:
        doc_id = await _read(api, letter)
        [objection] = _by_origin(api, doc_id)["rule"]
        assert objection.due_date == "2027-01-31"
        await api.client.post(f"/api/items/{objection.id}/confirm")
        router.payloads[letter.marker]["change"]["effective_date"] = "2027-05-31"
        await api.client.post(f"/api/documents/{doc_id}/reprocess")
        await api.read_all()
        assert [item.due_date for item in _by_origin(api, doc_id)["rule"]] == ["2027-01-31"]


async def test_an_edited_to_do_of_the_laws_own_keeps_its_date_when_the_law_gives_none(data_dir: Path) -> None:
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, DISMISSAL)
        [court] = [item for item in _by_origin(api, doc_id)["rule"] if item.slot_key == "rule:kschg_4"]
        await api.client.patch(f"/api/items/{court.id}", json={"description": "Anwältin fragen"})
        await api.client.patch(f"/api/documents/{doc_id}", json={"doc_date": None})
        after = api.ctx.store.get_item(court.id)
        assert after is not None and after.due_date == "2026-10-15"


async def test_the_laws_date_goes_to_the_letters_to_do_once_the_laws_own_is_dismissed(data_dir: Path) -> None:
    """Of two for one deadline the person keeps the letter's: it follows the law's date, also once confirmed."""
    letter = _dated_19_october("Kündigungsschutzklage")
    async with api_for(data_dir, router=_router_for(letter)) as api:
        doc_id = await _read(api, letter)
        [action] = _by_origin(api, doc_id)["extracted"]
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "other"})
        await api.client.patch(f"/api/items/{action.id}", json={"status": "dismissed"})
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "dismissal"})
        [law] = [item for item in _by_origin(api, doc_id)["rule"] if item.slot_key == "rule:kschg_4"]
        await api.client.patch(f"/api/items/{law.id}", json={"status": "dismissed"})
        await api.client.patch(f"/api/items/{action.id}", json={"status": "open"})
        await api.client.post(f"/api/items/{action.id}/confirm")
        shown = []
        for received in ("2026-09-22", "2026-09-23"):
            await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": received})
            [action] = _by_origin(api, doc_id)["extracted"]
            shown.append((action.status, action.due_date))
        assert shown == [("open", "2026-10-13"), ("open", "2026-10-14")]


async def test_a_deleted_rule_to_do_stays_deleted_until_the_kind_is_chosen(data_dir: Path) -> None:
    """The person already registered as job-seeking and deleted that to-do: a changed region, postal
    buffer or arrival day recomputes the rule to-dos that are left, and never files it again."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, DISMISSAL)
        rules = {item.slot_key: item for item in _by_origin(api, doc_id)["rule"]}
        register, court = rules["rule:sgb3_38"], rules["rule:kschg_4"]
        assert (await api.client.delete(f"/api/items/{register.id}")).status_code == 204

        assert (await api.client.put("/api/profile", json={"region": "BE"})).status_code == 200
        assert (await api.client.put("/api/profile", json={"postal_buffer_days": 2})).status_code == 200
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-25"})
        assert api.ctx.store.get_item(register.id) is None
        court_after = api.ctx.store.get_item(court.id)
        assert court_after is not None and court_after.due_date == "2026-10-16"  # still recomputed

        # choosing the kind is an explicit request to file the letter's deadlines again
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "employment"})
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "dismissal"})
        assert api.ctx.store.get_item(register.id) is not None


async def test_a_chosen_kind_reroutes_even_with_an_unconfirmed_arrival_day(data_dir: Path) -> None:
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, MAHNBESCHEID)
        response = await api.client.patch(
            f"/api/documents/{doc_id}", json={"kind": "authority_letter", "received_confirmed": False}
        )
        assert response.status_code == 200
        [item] = api.ctx.store.list_items(doc_id=doc_id)
        assert item.computation is not None and "zpo_692" not in item.computation.rule_ids
        activity = (await api.client.get("/api/activity")).json()
        assert any(entry["kind"] == "document.kind" for entry in activity)


NOTICES_WITHOUT_NOTICE_PERIOD = [
    pytest.param(FRISTLOS, False, id="fristlos"),
    pytest.param(HILFSWEISE, True, id="hilfsweise"),
]


async def test_a_notice_without_notice_period_gets_no_hardship_objection(data_dir: Path) -> None:
    """The hardship objection doesn't apply to a notice without notice period (§ 574 Abs. 1 S. 2 BGB):
    no to-do and no letter to draft — unless it also gives notice with a notice period (hilfsweise)."""

    async def check(folder: Path, letter: Letter, objection: bool) -> None:
        async with api_for(folder, router=_router()) as api:
            doc_id = await _read(api, letter)
            detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
            assert detail["document"]["kind"] == "landlord_notice"
            advice = detail["advice"]
            assert advice["facts"][0]["title"].startswith("This reads as a notice without notice period")
            assert advice["draft"] == ("objection" if objection else None)
            rules = [item["due_date"] for item in detail["items"] if item["origin"] == "rule"]
            assert rules == (["2027-01-31"] if objection else [])  # two months before 31 Mar 2027
            if not objection:
                # the composer refuses the hardship objection the card doesn't offer (§ 574 Abs. 1 S. 2 BGB)
                refused = await api.client.post("/api/drafts", json={"kind": "objection", "doc_id": doc_id})
                assert refused.status_code == 422
                assert (
                    "doesn't apply" in refused.json()["detail"]
                    and "§ 569 Abs. 3 Nr. 2" in refused.json()["detail"]
                )

    # each row reads its letter in a data folder of its own, awaited in turn
    folders = (data_dir / str(number) for number in count())
    await check_rows_async(NOTICES_WITHOUT_NOTICE_PERIOD, lambda *row: check(next(folders), *row))


NOTICES_WITHOUT_AN_END = [
    pytest.param(NEXT_POSSIBLE, id="next-possible"),
    pytest.param(ONLY_EXTRAORDINARY, id="außerordentlich"),
]


async def test_a_notice_without_an_end_or_only_extraordinary_keeps_its_objection(data_dir: Path) -> None:
    """A notice "zum nächstmöglichen Termin" got no objection to-do (its card asked
    for an end the notice doesn't write), and "außerordentlich" alone lost the to-do and the letter. The
    objection counts back from the earliest end (arrived 24 Sep 2026: 31 Dec 2026, objection by 31 Oct)."""

    async def check(folder: Path, letter: Letter) -> None:
        async with api_for(folder, router=_router()) as api:
            doc_id = await _read(api, letter)
            detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
            assert detail["document"]["kind"] == "landlord_notice"
            [rule] = [item for item in detail["items"] if item["origin"] == "rule"]
            assert rule["due_date"] == "2026-10-31" and "bgb_573c_landlord" in rule["computation"]["rule_ids"]
            advice = detail["advice"]
            assert advice["draft"] == "objection"
            assert not any("there is no to-do" in step for step in advice["steps"])
            if letter is ONLY_EXTRAORDINARY:
                assert advice["facts"][0]["title"] == "This may be a notice without notice period"
            else:
                assert advice["facts"] == [] and not advice["urgent"]
            drafted = await api.client.post("/api/drafts", json={"kind": "objection", "doc_id": doc_id})
            assert drafted.status_code != 422, drafted.text

    # each row reads its letter in a data folder of its own, awaited in turn
    folders = (data_dir / str(number) for number in count())
    await check_rows_async(NOTICES_WITHOUT_AN_END, lambda *row: check(next(folders), *row))


async def test_the_statutory_objection_hint_without_an_end_keeps_the_laws_objection(data_dir: Path) -> None:
    """The hint every notice carries ("spätestens zwei Monate vor der Beendigung"),
    read as a period from an end the notice doesn't give, counted as the letter's own objection date and
    removed the law's — a notice "zum nächstmöglichen Termin" was left with no dated objection to-do at all."""
    from ordnung.ingest.plan import law_deadlines
    from ordnung.rules import RuleContext

    reading = DocumentExtraction.model_validate(NEXT_POSSIBLE_HINT.payload)
    [derived] = law_deadlines("landlord_notice", reading, RuleContext(today=date(2026, 9, 28)))
    assert derived.rule_id == "bgb_574b" and "nächstmöglichen" in derived.spec.text
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, NEXT_POSSIBLE_HINT)
        by_origin = _by_origin(api, doc_id)
        # its own date needs the end of the tenancy: the one objection to-do takes the law's, from the earliest end
        [own] = by_origin["extracted"]
        assert "rule" not in by_origin
        assert own.due_date == "2026-10-31" and own.computation is not None
        assert "bgb_573c_landlord" in own.computation.rule_ids
        assert any("gives no date" in note for note in own.computation.warnings)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["advice"]["draft"] == "objection"


async def test_a_statement_filed_by_the_person_as_its_stored_kind_loses_its_card(data_dir: Path) -> None:
    """A statement recognised on read (stored as a utility bill) kept its card and
    its "may not be owed" note when the person chose "Utility bill" — the kind it is stored as, so nothing
    was recorded or worked out again."""
    from ordnung.ingest.plan import KIND_CHOSEN

    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, LATE_STATEMENT)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "utility_bill" and detail["advice"]["kind"] == "operating_costs"
        response = await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "utility_bill"})
        assert response.status_code == 200
        after = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert after["advice"] is None
        [payment] = after["items"]
        assert LATE_STATEMENT_WARNING not in payment["computation"]["warnings"]
        assert api.ctx.store.last_activity("document", doc_id, [KIND_CHOSEN]) is not None
        # filing it as a statement brings both back
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "operating_costs"})
        again = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert again["advice"]["kind"] == "operating_costs"
        assert LATE_STATEMENT_WARNING in again["items"][0]["computation"]["warnings"]


async def test_a_payment_order_read_as_pay_still_gets_pay_or_object(data_dir: Path) -> None:
    """A court order's payment date is only half of what it asks: the law's "pay or object" to-do is
    filed next to it, so the to-do lists never frame it like a dunning letter."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, MB_PAYMENT_ONLY)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "court_payment_order"
        by_origin = _by_origin(api, doc_id)
        [payment] = by_origin["extracted"]
        [objection] = by_origin["rule"]
        assert payment.kind == "payment" and payment.due_date == "2026-10-05"
        assert objection.title.startswith("Pay or object") and objection.due_date == "2026-10-05"


OBJECTION_END_DATES = [
    # the end is written in the notice's sentence
    pytest.param(ON_TIME_NOTICE, "2027-01-31", "high", False, id="stated"),
    # only in the heading: worth a second look
    pytest.param(PLAIN_END_IN_HEADING, "2027-01-31", "medium", False, id="elsewhere"),
    # a notice "zum nächstmöglichen Zeitpunkt" states no end, whatever day the heading or the reading gives: the
    # objection counts back from the earliest end the law allows (§ 573c Abs. 1 BGB), the earlier date — it has
    # passed, and the card says the objection may still be raised at the first hearing
    pytest.param(END_IN_HEADING, "2026-10-31", "low", False, id="the next permissible end"),
    # the letter says 31.03.2027: "Please check"
    pytest.param(MISREAD_END, "2027-03-31", "low", True, id="misread"),
]


async def test_the_objection_to_a_notice_is_only_as_sure_as_the_end_date_it_counts_from(
    data_dir: Path,
) -> None:
    """§ 574b Abs. 2 BGB counts back from the end the model read; nothing else in the letter states the
    objection date, so the end date is checked against the letter like an item's date (SPEC § 21)."""

    async def check(folder: Path, letter: Letter, due: str, confidence: str, check: bool) -> None:
        async with api_for(folder, router=_router()) as api:
            doc_id = await _read(api, letter)
            detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
            assert detail["document"]["kind"] == "landlord_notice"
            [objection] = _by_origin(api, doc_id)["rule"]
            assert objection.computation is not None
            assert objection.due_date == due and objection.computation.confidence == confidence
            assert needs_check(objection) is check
            assert (detail["document"]["status"] == "needs_review") is check
            if check:
                assert any("isn't written in the letter" in w for w in objection.computation.warnings)
                [evidence] = objection.evidence
                assert "31.03.2027" in evidence.quote and not evidence.value_consistent
                # confirming the date (or setting it by hand) settles it, as for any "Please check"
                response = await api.client.post(f"/api/items/{objection.id}/confirm")
                assert response.status_code == 200
                doc = (await api.client.get(f"/api/documents/{doc_id}")).json()["document"]
                assert doc["status"] == "processed"

    # each row reads its letter in a data folder of its own, awaited in turn
    folders = (data_dir / str(number) for number in count())
    await check_rows_async(OBJECTION_END_DATES, lambda *row: check(next(folders), *row))


async def test_an_operating_cost_statement_keeps_its_kind_and_gets_its_card_on_read(data_dir: Path) -> None:
    """Recognised on read, not filed: its card, and the objection period the law gives (§ 556 Abs. 3 S. 5 BGB),
    twelve months from its arrival — from the letter's date until the person enters it, ``low``."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, STATEMENT)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "utility_bill"
        [objection] = _by_origin(api, doc_id)["rule"]
        assert [item["id"] for item in detail["items"]] == [objection.id]
        assert objection.computation is not None and objection.date_spec is not None
        assert (objection.due_date, objection.computation.confidence) == ("2027-09-10", "low")
        assert objection.date_spec.nature == "objection" and objection.slot_key == "rule:bgb_556_3"
        assert "can no longer object" in (objection.consequence or "")
        advice = detail["advice"]
        assert advice["kind"] == "operating_costs" and not advice["urgent"]
        assert advice["facts"][0]["title"] == "Probably on time"
        # the arrival the person enters moves it
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-14"})
        [objection] = _by_origin(api, doc_id)["rule"]
        assert objection.computation is not None
        assert (objection.due_date, objection.computation.confidence) == ("2027-09-14", "high")


async def test_a_late_statements_back_payment_says_it_may_not_be_owed(data_dir: Path) -> None:
    """The card says the statement came too late; its "Pay" to-do says so too (and the
    card comes first), but stays open — the landlord may not be responsible for the delay (ADR 0006)."""
    from ordnung.assistant.mcp_server import DECIDE_BEFORE_PAYING, LedgerTools

    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, LATE_STATEMENT)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        advice = detail["advice"]
        assert advice["kind"] == "operating_costs" and advice["urgent"]
        assert advice["facts"][0]["title"] == "This statement came too late"
        assert advice["steps"][0].startswith("Don't pay a back-payment before")
        [payment] = [item for item in detail["items"] if item["kind"] == "payment"]
        assert payment["status"] == "open" and payment["due_date"] == "2026-09-30"
        assert LATE_STATEMENT_WARNING in payment["computation"]["warnings"]
        assert "bgb_556_3" in payment["computation"]["rule_ids"]
        # Ask lists the back payment apart, with its note, and leaves it out of the totals
        record = LedgerTools(api.ctx.store, today=date(2026, 9, 25)).money_summary().record
        [decide] = record[DECIDE_BEFORE_PAYING]
        assert decide["id"] == payment["id"] and decide["payment_note"] == LATE_STATEMENT_WARNING
        assert all(row["id"] != payment["id"] for row in record["upcoming_payments"])
        assert record["due_this_month"] == 0
        # a recompute (the arrival day entered) keeps the warning, once
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-12"})
        item = api.ctx.store.get_item(payment["id"])
        assert item is not None and item.computation is not None
        assert item.computation.warnings.count(LATE_STATEMENT_WARNING) == 1
        assert item.computation.rule_ids.count("bgb_556_3") == 1


def test_only_a_statement_the_card_calls_late_warns_its_payments() -> None:
    text = "Betriebskostenabrechnung\nAbrechnungszeitraum: 01.01.2025 - 31.12.2025"
    on_time = RuleContext(today=date(2026, 9, 25), document_date=date(2026, 9, 10))
    assert late_statement_warning(True, "Operating-cost statement", text, on_time) is None
    late = RuleContext(today=date(2027, 1, 20), document_date=date(2027, 1, 15))
    assert late_statement_warning(True, "Operating-cost statement", text, late) == LATE_STATEMENT_WARNING
    assert late_statement_warning(False, "Operating-cost statement", text, late) is None  # not a statement
    # an arrival the person entered counts, like on the card
    entered = RuleContext(
        today=date(2027, 1, 20),
        document_date=date(2026, 12, 20),
        received_date=date(2027, 1, 5),
        received_confirmed=True,
    )
    assert late_statement_warning(True, None, text, entered) == LATE_STATEMENT_WARNING
    assert late_statement_warning(True, None, text, replace(entered, received_confirmed=False)) is None
    # an earlier date of another year's statement doesn't replace the arrival entered
    last_years = f"{text}\nDas Guthaben aus der Abrechnung 2024 vom 10.11.2025 wurde erstattet."
    assert late_statement_warning(True, None, last_years, entered) == LATE_STATEMENT_WARNING
    # a date without its year may be the statement a later letter is about (a reply that
    # repeats the period) or an enclosure's: ambiguous, so the back-payment is never warned about when that
    # date would make the statement on time — the card says both readings
    enclosing = f"{text}\nAnlage: Heizkostenabrechnung der Techem vom 20.03.2026"
    assert late_statement_warning(True, None, enclosing, entered) is None
    reply = f"{text}\nzu Ihren Einwendungen gegen unsere Abrechnung vom 20.11.2026 nehmen wir Stellung."
    assert late_statement_warning(True, None, reply, entered) is None
    assert is_statement("operating_costs", None) and not is_statement("dismissal", _reading(STATEMENT))
    assert is_statement("utility_bill", _reading(STATEMENT)) and not is_statement("utility_bill", None)


# ------------------------------------------------------------------------------------ corrections


def _reading(letter: Letter, **update: Any) -> DocumentExtraction:
    payload = copy.deepcopy(letter.payload)
    payload.update(update)
    return DocumentExtraction.model_validate(payload)


def test_the_filed_kind_is_the_persons_correction_else_the_kind_code_reads() -> None:
    reading = _reading(MAHNBESCHEID)
    assert filed_kind(reading, {}) == "court_payment_order"
    assert filed_kind(reading, {"kind": "dunning"}) == "dunning"
    # a high-stakes correction stays out of the reading (which keeps the model's vocabulary)
    assert with_corrections(reading, {"kind": "enforcement_order"}).kind == "authority_letter"
    assert with_corrections(reading, {"kind": "dunning"}).kind == "dunning"
    assert with_corrections(reading, {}) is reading


def test_a_kind_the_person_chose_is_a_correction() -> None:
    from ordnung.models import Document

    reading = _reading(MAHNBESCHEID)
    base = {
        "id": "doc_x",
        "sha256": "x",
        "filename": "x.pdf",
        "mime": "application/pdf",
        "created_at": "",
        "updated_at": "",
    }
    filed = Document(
        **base, kind="court_payment_order", title=reading.title, area="money", doc_date="2026-09-21"
    )
    assert corrections(filed, reading) == {}
    # the person's choice wins, even when it is the model's own kind
    for chosen in ("dunning", "authority_letter"):
        kind_set = filed.model_copy(update={"kind": chosen})
        assert corrections(kind_set, reading, chosen_kind=chosen) == {"kind": chosen}
    # a kind that is neither Ordnung's nor the model's was set by the person (an older API call)
    assert corrections(filed.model_copy(update={"kind": "dunning"}), reading) == {"kind": "dunning"}
    # the model's own kind, filed by an older Ordnung, is no correction: reading again reclassifies
    old = filed.model_copy(update={"kind": "authority_letter"})
    assert corrections(old, reading) == {}
    assert corrections(old, reading, chosen_kind="dismissal") == {}  # an earlier choice, since changed
    # a high-stakes kind an older Ordnung filed, which the policy no longer gives the reading, isn't the
    # person's: reading again files the reading's kind (unless the person chose it)
    dunning = reading.model_copy(update={"kind": "dunning", "sender": None, "remedy": None})
    assert corrections(filed, dunning) == {}
    assert corrections(filed, dunning, chosen_kind="court_payment_order") == {"kind": "court_payment_order"}


# ------------------------------------------------ the kind the model names (extraction prompt version 9)


#: The Mahnbescheid with its court's name read in English: code doesn't recognise the court by name (an
#: accepted miss of ADR 0010), but the model names the kind itself.
ENGLISH_COURT_ORDER = Letter(
    marker="26-7654321-0-1",
    pages=(
        (
            "Amtsgericht Hagen - Zentrales Mahngericht - 58084 Hagen",
            "SPECIMEN",
            "Mahnbescheid vom 21.09.2026",
            "Geschäftsnummer: 26-7654321-0-1",
            MB_QUOTE,
            MB_WARNING,
        ),
    ),
    payload={
        **MAHNBESCHEID.payload,
        "sender": {"name": "Local Court of Hagen - Central Dunning Court", "kind": "authority"},
        "references": [{"label": "Geschäftsnummer", "value": "26-7654321-0-1"}],
        "remedy": {"type": "widerspruch", "addressee": "Local Court of Hagen", "quote": MB_QUOTE},
        "high_stakes_kind": "court_payment_order",
    },
)
MODEL_STATEMENT_QUOTE = "Abrechnung über die Nebenkosten für das Jahr 2025"
#: A landlord's statement whose reading code's words don't recognise; the model names it one.
MODEL_STATEMENT = Letter(
    marker=MODEL_STATEMENT_QUOTE,
    pages=(("Wohnbau Muster GmbH", "SPECIMEN", MODEL_STATEMENT_QUOTE, "Nachzahlung 120,00 EUR"),),
    payload={
        **STATEMENT.payload,
        "title": "Annual utility cost settlement 2025",
        "summary": "The landlord's settlement of the utility costs for 2025, with a back-payment of 120 EUR.",
        "key_facts": [{"label": "Billing year", "value": "2025", "quote": MODEL_STATEMENT_QUOTE}],
        "high_stakes_kind": "operating_costs",
    },
)


def _router_for(*letters: Letter) -> ApiRouter:
    router = ApiRouter()
    Router.__init__(router, letters=letters)
    return router


def test_the_kind_the_person_chose_wins_over_the_kind_the_model_names() -> None:
    english = _reading(ENGLISH_COURT_ORDER)
    assert filed_kind(_reading(ENGLISH_COURT_ORDER, high_stakes_kind=None), {}) == "authority_letter"
    assert filed_kind(english, {}) == "court_payment_order"
    assert filed_kind(english, {"kind": "authority_letter"}) == "authority_letter"
    # code's kind wins a disagreement
    assert (
        filed_kind(_reading(MAHNBESCHEID, high_stakes_kind="enforcement_order"), {}) == "court_payment_order"
    )
    # a statement the model names counts on read, never against a kind the person chose
    statement = _reading(MODEL_STATEMENT)
    assert not is_statement("utility_bill", _reading(MODEL_STATEMENT, high_stakes_kind=None))
    assert is_statement("utility_bill", statement)
    assert not is_statement("utility_bill", statement, chosen=True)
    assert not is_statement("dunning", statement) and not is_statement("landlord_notice", statement)


async def test_a_court_order_the_model_names_is_filed_as_one_until_the_person_changes_it(
    data_dir: Path,
) -> None:
    """ADR 0010 point 5: the model names the letter a court payment order, and nothing in the reading rules
    it out, so it is filed as one although code doesn't know the court's English name — its date follows
    the court rule and it gets the card. The kind the person chooses wins, also when it is read again."""
    async with api_for(data_dir, router=_router_for(ENGLISH_COURT_ORDER)) as api:
        doc_id = await _read(api, ENGLISH_COURT_ORDER)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "court_payment_order"
        [objection] = detail["items"]
        assert "zpo_692" in objection["computation"]["rule_ids"]
        assert detail["advice"]["kind"] == "court_payment_order"

        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "authority_letter"})
        assert (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"] is None
        await api.client.post(f"/api/documents/{doc_id}/reprocess")
        await api.read_all()
        assert (api.ctx.store.get_document(doc_id) or pytest.fail()).kind == "authority_letter"


async def test_a_statement_the_model_names_gets_its_card_unless_the_person_chose_its_kind(
    data_dir: Path,
) -> None:
    router = _router_for(MODEL_STATEMENT)
    async with api_for(data_dir, router=router) as api:
        doc_id = await _read(api, MODEL_STATEMENT)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "utility_bill"  # recognised on read, never filed
        assert detail["advice"]["kind"] == "operating_costs"

        # the same reading without the model's kind: its words alone don't make it a statement
        router.payloads[MODEL_STATEMENT.marker]["high_stakes_kind"] = None
        await api.client.post(f"/api/documents/{doc_id}/reprocess")
        await api.read_all()
        assert (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"] is None

        router.payloads[MODEL_STATEMENT.marker]["high_stakes_kind"] = "operating_costs"
        await api.client.post(f"/api/documents/{doc_id}/reprocess")
        await api.read_all()
        assert (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"][
            "kind"
        ] == "operating_costs"
        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "utility_bill"})
        assert (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"] is None


# ---------------------------------------------------- statements, rent increases and notices, through the app


async def test_a_reminder_about_an_old_statement_is_no_late_statement(data_dir: Path) -> None:
    """A landlord's payment reminder dated 20 Sep 2026 names its 2023 statement of 15 Nov 2024.
    It stays a reminder: no statement card, and its back-payment is never "may not be owed". Filed as a
    statement by the person, the card counts from the statement's own date — on time."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, REMINDER)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "dunning" and detail["advice"] is None
        [payment] = detail["items"]
        assert LATE_STATEMENT_WARNING not in payment["computation"]["warnings"]
        assert "bgb_556_3" not in payment["computation"]["rule_ids"]

        await api.client.patch(f"/api/documents/{doc_id}", json={"kind": "operating_costs"})
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-22"})
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        advice = detail["advice"]
        assert advice["kind"] == "operating_costs" and not advice["urgent"]
        assert advice["facts"][0]["title"] == "Probably on time"
        [payment] = [item for item in detail["items"] if item["kind"] == "payment"]
        assert LATE_STATEMENT_WARNING not in payment["computation"]["warnings"]
        # its objection period counts from the statement's own date, not the reminder's arrival: long passed
        [objection] = _by_origin(api, doc_id)["rule"]
        assert objection.date_spec is not None and objection.date_spec.anchor_date == "2024-11-15"
        assert objection.due_date == "2025-11-17"  # Sat 15 Nov 2025 → Monday (§ 193 BGB)


async def test_only_the_back_payment_of_a_late_statement_may_not_be_owed(data_dir: Path) -> None:
    """The credit comes back to the person and the new monthly prepayment is owed: neither
    carries the late-statement warning; the one-off back-payment does."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, LATE_MIXED)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["advice"]["kind"] == "operating_costs" and detail["advice"]["urgent"]
        by_title = {item["title"]: item["computation"] for item in detail["items"]}
        assert LATE_STATEMENT_WARNING in by_title["Pay the back-payment"]["warnings"]
        for title in ("Credit from the heating statement", "New monthly prepayment"):
            assert LATE_STATEMENT_WARNING not in by_title[title]["warnings"]
            assert "bgb_556_3" not in by_title[title]["rule_ids"]
        # a recompute keeps it that way
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-12"})
        for item in api.ctx.store.list_items(doc_id=doc_id):
            assert item.computation is not None
            warned = LATE_STATEMENT_WARNING in item.computation.warnings
            assert warned is (item.title == "Pay the back-payment")


async def test_a_rent_increases_new_rent_is_only_owed_once_agreed(data_dir: Path) -> None:
    """The model reads the new total as a recurring payment; its to-do says the higher rent
    is only owed after consent (§ 558b Abs. 1 BGB), next to the law's decision to-do."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, RENT_INCREASE)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "rent_increase"
        by_origin = _by_origin(api, doc_id)
        [payment] = by_origin["extracted"]
        assert payment.computation is not None
        assert RENT_INCREASE_PAYMENT_WARNING in payment.computation.warnings
        assert "bgb_558b" in payment.computation.rule_ids
        [decision] = by_origin["rule"]
        assert decision.title.startswith("Decide whether to agree")
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-09-25"})
        after = api.ctx.store.get_item(payment.id)
        assert after is not None and after.computation is not None
        assert after.computation.warnings.count(RENT_INCREASE_PAYMENT_WARNING) == 1


async def test_a_rent_increases_new_rent_is_never_due_before_the_law_allows(data_dir: Path) -> None:
    """The words "ab dem 01.11.2026" in a request of 24 Sep: by law the higher rent can only be owed from
    1 Dec (§ 558b Abs. 1 BGB) — and from 1 Jan once the person says it arrived on 2 Oct."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, RENT_INCREASE_EARLY)
        [payment] = _by_origin(api, doc_id)["extracted"]
        assert payment.due_date == "2026-12-01" and payment.computation is not None
        assert payment.computation.confidence != "high"
        assert any("The letter names Sun 1 Nov 2026" in w for w in payment.computation.warnings)
        assert RENT_INCREASE_PAYMENT_WARNING in payment.computation.warnings
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-10-02"})
        after = api.ctx.store.get_item(payment.id)
        assert after is not None and after.due_date == "2027-01-01"
        [decision] = _by_origin(api, doc_id)["rule"]
        assert decision.due_date == "2026-12-31"


async def test_a_rent_increases_new_rent_by_its_working_day_starts_when_the_law_allows(
    data_dir: Path,
) -> None:
    """The recurrence policy's point 8 (ordnung.recurrence): the new rent of a request of 24 Sep "ab dem 01.11.2026", paid by the
    3rd working day of each month (set on the stored to-do of a request read without it, and the letter's
    dates are recomputed). Its schedule starts in the month § 558b Abs. 1 BGB allows (Thu 3 Dec,
    not Wed 4 Nov), and dated by its working day it keeps the note that it is only owed once the person
    agrees: Ask still lists it to decide on before paying."""
    from ordnung.assistant.mcp_server import DECIDE_BEFORE_PAYING, LedgerTools

    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, RENT_INCREASE_EARLY)
        [payment] = _by_origin(api, doc_id)["extracted"]
        api.ctx.store.update_item(payment.id, recurrence=Recurrence(working_day=3))
        chosen = await api.client.put("/api/profile", json={"region": "BY", "onboarded": True})
        assert chosen.status_code == 200, chosen.text
        after = api.ctx.store.get_item(payment.id)
        assert after is not None and after.due_date == "2026-12-03" and after.computation is not None
        assert RENT_INCREASE_PAYMENT_WARNING in after.computation.warnings
        assert "bgb_558b" in after.computation.rule_ids
        record = LedgerTools(api.ctx.store, today=date(2026, 11, 20)).money_summary().record
        assert [row["id"] for row in record[DECIDE_BEFORE_PAYING]] == [payment.id]
        assert all(row["id"] != payment.id for row in record["upcoming_payments"])


async def test_a_notice_whose_objection_date_had_passed_is_urgent_and_says_why(data_dir: Path) -> None:
    """The words "fristgerecht zum 31.10.2026" in a letter of 24 Sep 2026 — the objection date had
    passed before it was written. A notice this short usually ends the tenancy at the next
    permissible date (31 Dec 2026 at the earliest, § 573c Abs. 1 BGB), so the objection may still be open:
    a low-confidence to-do counts back from it (31 Oct), and the card says both readings, urgently."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, SHORT_NOTICE)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "landlord_notice"
        [objection] = detail["items"]
        assert objection["origin"] == "rule" and objection["due_date"] == "2026-10-31"
        assert objection["computation"]["confidence"] == "low"
        assert "bgb_573c_landlord" in objection["computation"]["rule_ids"]
        advice = detail["advice"]
        assert advice["urgent"]
        assert advice["steps"][0].startswith("Your tenancy would end less than two months after this letter")
        assert "If that end is right" in advice["steps"][0] and "may still be open" in advice["steps"][0]
        # the person confirms the arrival: a notice received by the third working day ends a month earlier
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-10-02"})
        after = api.ctx.store.get_item(objection["id"])
        assert after is not None and after.due_date == "2026-10-31" and after.computation is not None
        assert after.computation.confidence == "medium"
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-10-06"})
        later = api.ctx.store.get_item(objection["id"])
        assert later is not None and later.due_date == "2026-11-30"


async def test_a_notice_too_short_for_its_period_keeps_the_objection_that_is_still_open(
    data_dir: Path,
) -> None:
    """Only the stated end's objection (Mon 31 Aug, passed) was filed and the card
    said it had passed, though the objection from the end such a notice usually has (30 Nov) is open until
    30 Sep. The to-do counts back from that end, and the card says why, urgently."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, SHORT_PERIOD_NOTICE)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "landlord_notice"
        [objection] = detail["items"]
        assert objection["origin"] == "rule" and objection["due_date"] == "2026-09-30"
        assert "bgb_573c_landlord" in objection["computation"]["rule_ids"]
        advice = detail["advice"]
        assert advice["urgent"]
        assert advice["steps"][0].startswith("Your tenancy would end earlier than a landlord's notice")
        # it arrived on 28 Aug: the same earliest end
        await api.client.patch(f"/api/documents/{doc_id}", json={"received_date": "2026-08-28"})
        after = api.ctx.store.get_item(objection["id"])
        assert after is not None and after.due_date == "2026-09-30"


async def test_a_notice_without_period_given_hilfsweise_without_an_end_gets_an_objection_date(
    data_dir: Path,
) -> None:
    """The words "fristlos, hilfsweise fristgerecht zum nächstmöglichen Termin" read with the immediate
    end (or none): no objection to-do at all, and the card only said "object in time anyway". The objection
    to the notice given in the alternative counts back from the earliest end it can have (31 Dec: 31 Oct)."""
    async with api_for(data_dir, router=_router()) as api:
        for letter in (HILFSWEISE_NEXT, HILFSWEISE_NO_END):
            doc_id = await _read(api, letter)
            detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
            assert detail["document"]["kind"] == "landlord_notice"
            [objection] = detail["items"]
            assert objection["due_date"] == "2026-10-31" and objection["computation"]["confidence"] == "low"
            advice = detail["advice"]
            assert advice["urgent"] and advice["draft"] == "objection"
            assert "names no end of its own" in advice["facts"][0]["text"]


async def test_the_letters_own_objection_date_carries_the_notice(data_dir: Path) -> None:
    """The reading missed the end, but read the letter's own objection date: that to-do
    carries the notice, so the card neither claims there is none nor is urgent."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, OBJECTION_DATE_ONLY)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "landlord_notice"
        [objection] = detail["items"]
        assert objection["due_date"] == "2027-01-31" and "bgb_574b" in objection["computation"]["rule_ids"]
        advice = detail["advice"]
        assert not advice["urgent"]
        assert not any("there is no to-do" in step for step in advice["steps"])
        # once the person marks it done, it is still the objection's to-do: the card stays calm
        await api.client.patch(f"/api/items/{objection['id']}", json={"status": "done"})
        assert not (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]["urgent"]


SETTLING_CARDS = [pytest.param(MAHNBESCHEID, id="mahnbescheid"), pytest.param(DISMISSAL, id="dismissal")]


async def test_a_card_settles_once_the_person_closed_every_to_do(data_dir: Path) -> None:
    """After the person objected (or went to court and registered) and marked the to-dos
    done, the card is no longer urgent; it comes back when a to-do is reopened."""

    async def check(folder: Path, letter: Letter) -> None:
        async with api_for(folder, router=_router()) as api:
            doc_id = await _read(api, letter)
            items = api.ctx.store.list_items(doc_id=doc_id)
            assert items and (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]["urgent"]
            for item in items:
                response = await api.client.patch(f"/api/items/{item.id}", json={"status": "done"})
                assert response.status_code == 200
            settled = (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]
            assert not settled["urgent"] and settled["handled"]
            # it doesn't ask for the delivery day any more
            assert not any(
                step.startswith(("Find the delivery date", "Enter the day")) for step in settled["steps"]
            )
            await api.client.patch(f"/api/items/{items[0].id}", json={"status": "open"})
            reopened = (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]
            assert reopened["urgent"] and not reopened["handled"]

    # each row reads its letter in a data folder of its own, awaited in turn
    folders = (data_dir / str(number) for number in count())
    await check_rows_async(SETTLING_CARDS, lambda *row: check(next(folders), *row))


async def test_paying_the_arrears_doesnt_settle_a_notice_without_notice_period(data_dir: Path) -> None:
    """The arrears a notice without notice period demands are no to-do that carries the
    notice: paying them (§ 569 Abs. 3 Nr. 2 BGB can undo it, but not always) never files the letter away —
    its card stays urgent and the verdict keeps saying "get advice now"."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, FRISTLOS_ARREARS)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "landlord_notice" and detail["advice"]["urgent"]
        [arrears] = detail["items"]
        assert arrears["kind"] == "payment" and arrears["origin"] == "extracted"
        response = await api.client.patch(f"/api/items/{arrears['id']}", json={"status": "done"})
        assert response.status_code == 200
        advice = (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]
        assert advice["urgent"] and not advice["handled"]
        assert advice["facts"][0]["title"].startswith("This reads as a notice without notice period")
        # only the person can close it ("I've dealt with this" on the card: a tag), and undo it
        assert advice["closable"]
        response = await api.client.patch(
            f"/api/documents/{doc_id}", json={"tags": [documents.DEALT_WITH_TAG]}
        )
        assert response.status_code == 200
        dealt = (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]
        assert dealt["handled"] and not dealt["urgent"] and dealt["closable"]
        await api.client.patch(f"/api/documents/{doc_id}", json={"tags": []})
        assert (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]["urgent"]


async def test_another_to_do_of_a_dismissal_doesnt_settle_it(data_dir: Path) -> None:
    """Only the to-dos that carry the letter's legal deadline settle it: closing another one
    (returning the keys) doesn't, closing those does even while the other stays open."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, DISMISSAL)
        other = api.ctx.store.add_item(
            kind="task", title="Return the keys", doc_id=doc_id, origin="manual", status="done"
        )
        assert (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]["urgent"]
        api.ctx.store.update_item(other.id, status="open")
        for item in _by_origin(api, doc_id)["rule"]:
            await api.client.patch(f"/api/items/{item.id}", json={"status": "done"})
        advice = (await api.client.get(f"/api/documents/{doc_id}")).json()["advice"]
        assert advice["handled"] and not advice["urgent"]


async def test_any_court_letter_asks_for_the_delivery_date(data_dir: Path) -> None:
    """A court's letter that isn't an order runs from delivery too: its receipt cites
    § 180 ZPO, so the page asks "when was it delivered?" with no date filled in."""
    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, COURT_REQUEST)
        detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
        assert detail["document"]["kind"] == "authority_letter"
        [request] = detail["items"]
        assert "zpo_180" in request["computation"]["rule_ids"]
        assert request["computation"]["confidence"] == "low"


DATE_FIELDS_9999 = ["doc_date", "received_date"]


async def test_a_statement_dated_9999_is_saved_not_an_error(data_dir: Path) -> None:
    """Filing a letter as an operating-cost statement with a date of 31 Dec 9999 made PATCH
    answer 500 (the statement's twelve months ran past the calendar)."""

    async def check(folder: Path, field: str) -> None:
        async with api_for(folder, router=_router()) as api:
            doc_id = await _read(api, LATE_STATEMENT)
            response = await api.client.patch(
                f"/api/documents/{doc_id}", json={"kind": "operating_costs", field: "9999-12-31"}
            )
            assert response.status_code == 200
            detail = (await api.client.get(f"/api/documents/{doc_id}")).json()
            assert detail["advice"]["kind"] == "operating_costs"

    # each row reads its letter in a data folder of its own, awaited in turn
    folders = (data_dir / str(number) for number in count())
    await check_rows_async(DATE_FIELDS_9999, lambda *row: check(next(folders), *row))


async def test_ask_never_presents_a_rent_increases_new_rent_as_just_another_payment(data_dir: Path) -> None:
    """The new rent is only owed once the person agrees (§ 558b Abs. 1 BGB). Ask's
    money_summary listed it under upcoming_payments like any payment, counted it in due_this_month, and the
    check passed "Your next payment is the new rent …" as checked with no word of that. Now its record carries
    the app's note, money_summary lists it apart and leaves it out of the totals, and the check repeats the
    note under an answer that cites it."""
    from ordnung.assistant.ask import check_turn
    from ordnung.assistant.mcp_server import DECIDE_BEFORE_PAYING, LedgerTools, render_result

    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, RENT_INCREASE)
        [payment] = _by_origin(api, doc_id)["extracted"]
        tools = LedgerTools(api.ctx.store, today=date(2026, 12, 1))
        summary = tools.money_summary()
        record = summary.record
        assert all(row["id"] != payment.id for row in record["upcoming_payments"])
        [decide] = record[DECIDE_BEFORE_PAYING]
        assert decide["id"] == payment.id and decide["payment_note"] == RENT_INCREASE_PAYMENT_WARNING
        assert record["due_this_month"] == 0
        items = tools.list_items().record["items"]
        assert (
            next(row for row in items if row["id"] == payment.id)["payment_note"]
            == RENT_INCREASE_PAYMENT_WARNING
        )
        result = render_result(summary)
        answer = f"Your next payment is the new rent of 670.00 € on Tue 1 Dec 2026 [item:{payment.id}]."
        checked = check_turn(
            api.ctx.store, answer, [result], question="What do I have to pay next?", today=date(2026, 12, 1)
        )
        assert checked.body.startswith("Your next payment is the new rent of 670.00 €")  # the values hold
        assert checked.note is not None and "only owed once you agree to the increase" in checked.note
        assert "§ 558b Abs. 1 BGB" in checked.note
        german = check_turn(
            api.ctx.store,
            f"Ihre nächste Zahlung ist die neue Miete von 670,00 € am 01.12.2026 [item:{payment.id}].",
            [result],
            question="Was muss ich als Nächstes zahlen?",
            today=date(2026, 12, 1),
        )
        assert german.note is not None and "erst geschuldet, wenn Sie der Erhöhung zustimmen" in german.note
        # an answer about something else says nothing about it
        other = check_turn(
            api.ctx.store,
            "Nothing else is due.",
            [result],
            question="Anything else?",
            today=date(2026, 12, 1),
        )
        assert other.note is None


async def test_only_the_new_rent_carries_the_note_dated_or_not(data_dir: Path) -> None:
    """The current rent got the "decide before you pay" note (holding it back
    risks arrears, § 543 Abs. 2 Nr. 3 BGB), and an undated new rent got none, so Ask listed it as an ordinary
    payment without a due date."""
    from ordnung.assistant.mcp_server import DECIDE_BEFORE_PAYING, LedgerTools

    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, RENT_INCREASE_CURRENT)
        payments = {item.title: item for item in _by_origin(api, doc_id)["extracted"]}
        current, new = payments["Rent for October"], payments["New monthly rent"]
        assert current.computation is not None
        assert RENT_INCREASE_PAYMENT_WARNING not in current.computation.warnings
        assert new.due_date is None and new.computation is not None
        assert new.computation.warnings == [RENT_INCREASE_PAYMENT_WARNING]
        assert "bgb_558b" in new.computation.rule_ids
        record = LedgerTools(api.ctx.store, today=date(2026, 9, 26)).money_summary().record
        assert [row["id"] for row in record[DECIDE_BEFORE_PAYING]] == [new.id]
        assert all(row["id"] != new.id for row in record["payments_without_due_date"])
        # the current rent is owed on its own day, never re-dated to the new rent's (§ 558b Abs. 1 BGB)
        assert current.due_date == "2026-10-01" and "bgb_558b" not in current.computation.rule_ids
        assert any(row["id"] == current.id for row in record["upcoming_payments"])


async def test_a_hand_set_date_keeps_the_new_rents_note(data_dir: Path) -> None:
    """Setting the new rent's due date by hand replaced its receipt, so Ask
    counted the not-yet-agreed rent as due this month, without the note."""
    from ordnung.assistant.mcp_server import DECIDE_BEFORE_PAYING, LedgerTools

    async with api_for(data_dir, router=_router()) as api:
        doc_id = await _read(api, RENT_INCREASE)
        [payment] = _by_origin(api, doc_id)["extracted"]
        response = await api.client.patch(f"/api/items/{payment.id}", json={"due_date": "2026-10-05"})
        assert response.status_code == 200
        after = api.ctx.store.get_item(payment.id)
        assert after is not None and after.due_date_source == "manual" and after.computation is not None
        assert RENT_INCREASE_PAYMENT_WARNING in after.computation.warnings
        record = LedgerTools(api.ctx.store, today=date(2026, 10, 1)).money_summary().record
        assert record["due_this_month"] == 0
        assert [row["id"] for row in record[DECIDE_BEFORE_PAYING]] == [payment.id]
        # clearing the date keeps it too
        await api.client.patch(f"/api/items/{payment.id}", json={"due_date": None})
        cleared = api.ctx.store.get_item(payment.id)
        assert cleared is not None and cleared.computation is not None
        assert cleared.computation.warnings == [RENT_INCREASE_PAYMENT_WARNING]
