"""What a contract's own words say beyond its read fields (:mod:`ordnung.contract_words`)."""

from __future__ import annotations

from typing import Any

from helpers_tables import check_rows
from ordnung.contract_words import own_words
from ordnung.models import Contract, Evidence

NOTICE_ENDS = [
    ("Die Kündigungsfrist beträgt sechs Wochen zum Quartalsende.", "quarter"),
    ("Kündbar mit drei Monaten Frist zum Ende eines jeden Kalendervierteljahres.", "quarter"),
    ("Either side may give three months' notice to the end of a calendar quarter.", "quarter"),
    (
        "Der Austritt ist mit einer Frist von einem Monat zum Ende des Kalenderhalbjahres möglich.",
        "half_year",
    ),
    ("Der Austritt ist zum Jahresende mit einer Frist von drei Monaten zu erklären.", "year"),
    ("Eine Kündigung ist zum Schluss eines Kalenderjahres möglich.", "year"),
    # a contract's own year, a month's end, a date, no notice at all
    ("Kündbar mit einem Monat Frist zum Ende des Vertragsjahres.", None),
    ("Kündbar mit einem Monat Frist zum Monatsende.", None),
    ("Kündbar mit einer Frist von drei Monaten zum 31.12.2027.", None),
    ("Die Rechnung kommt zum Ende eines Quartals.", None),
    # two ends in the sentences: neither
    ("Kündigung zum Quartalsende, für Schüler zum Jahresende.", None),
]


def test_the_end_a_notice_runs_to() -> None:
    def check(quote: str, end: str | None) -> None:
        assert own_words("Vertrag", ["Der Beitrag ist monatlich fällig.", quote])["notice_to"] == end

    check_rows(NOTICE_ENDS, check)


LETS = [
    ("Mietvertrag Garage Nr. 12", ["Die Garage wird ab 1. Mai 2027 vermietet."], True),
    ("Tiefgaragenstellplatz 4", [], True),
    ("Underground parking space", [], True),
    # with a home: a flat's lease
    ("Mietvertrag Wohnung mit Stellplatz", [], False),
    ("Garage und Stellplatz", ["Sie gehören zur Mietwohnung im 2. Stock."], False),
    # named only in a sentence: it may be the flat's
    ("Mietvertrag Musterweg 3", ["Für den Stellplatz zahlen Sie 40 Euro."], False),
    ("Mietvertrag Musterweg 3", [], False),
]


def test_a_parking_space_let_on_its_own() -> None:
    def check(name: str, quotes: list[str], own: bool) -> None:
        assert own_words(name, quotes)["own_let"] is own

    check_rows(LETS, check)


ASSOCIATIONS = [
    ("Mitgliedschaft Turnverein Musterstadt", [], None, True),
    ("Mitgliedschaft", ["Der Austritt richtet sich nach § 6 der Satzung."], None, True),
    ("Mitgliedschaft Schwimmen", [], "SC Musterstadt 1920 e. V.", True),
    ("Mitgliedschaft Schwimmen", [], "SC Musterstadt 1920 e.V.", True),
    ("Mitgliedschaft Fitness", ["Wie vereinbart beginnt der Vertrag am 1. Mai."], "FitMuster GmbH", False),
    ("Servicevereinbarung", [], "Ev. Klinik Musterstadt", False),
]


def test_an_association_s_membership() -> None:
    def check(name: str, quotes: list[str], party: str | None, found: bool) -> None:
        assert own_words(name, quotes, party)["association"] is found

    check_rows(ASSOCIATIONS, check)


def _contract(quote: str, grounding: str = "verified", **fields: Any) -> Contract:
    return Contract.model_validate(
        {
            "id": "con_x",
            "name": "Garage 7",
            "category": "rent",
            "evidence": [Evidence(doc_id="doc_x", quote=quote, grounding=grounding)],  # type: ignore[arg-type]
            "created_at": "2026-09-01T00:00:00Z",
            "updated_at": "2026-09-01T00:00:00Z",
            **fields,
        }
    )


def test_a_stored_contract_gives_its_words_to_the_rules() -> None:
    """A contract filed before gains them too: they are read from its name and quotes each time its dates are worked
    out. The notice terms the person entered on the card win over the letter's sentence."""
    quote = "Kündbar mit einer Frist von drei Monaten zum Quartalsende."
    terms = _contract(quote, cost_interval="once").terms("landlord", "Garagen Muster e. K.")
    assert terms.own_let and terms.notice_to == "quarter" and terms.paid_once and not terms.association
    entered = _contract(quote, grounding="user", cost_interval="monthly").terms()
    assert entered.own_let and entered.notice_to is None and not entered.paid_once


def test_the_benchmark_builds_a_reading_s_terms_as_the_app_does() -> None:
    from evals.conditions import contract_terms

    from ordnung.models import DocumentExtraction, ExtractedContract, ExtractedParty

    quote = "Der Austritt ist mit drei Monaten Frist zum Jahresende möglich."
    fields: dict[str, Any] = {"category": "membership", "cost_interval": "yearly", "notice_value": 3}
    reading = DocumentExtraction(
        kind="contract",
        title="Mitgliedschaft",
        summary="s",
        explanation="e",
        sender=ExtractedParty(name="Ruderclub Musterstadt e. V.", kind="other"),
        contract=ExtractedContract(name="Mitgliedschaft Rudern", quotes=[quote], **fields),
    )
    stored = _contract(quote, name="Mitgliedschaft Rudern", **{**fields, "category": "membership"})
    built = contract_terms(reading)
    assert built == stored.terms("other", "Ruderclub Musterstadt e. V.")
    assert built is not None and built.association and built.notice_to == "year"
