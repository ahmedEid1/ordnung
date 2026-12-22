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
    ("Der Austritt ist zum Jahresende mit einer Frist von drei Monaten zu erklären.", "year_end"),
    ("Eine Kündigung ist zum Schluss eines Kalenderjahres möglich.", "calendar_year"),
    ("Kündigungsfrist: drei Monate zum Quartalsende", "quarter"),
    ("mit dreimonatiger Frist zum Ende eines Quartals kündbar", "quarter"),
    ("nur zum nächsten Quartalsende kündbar", "quarter"),
    # a year that isn't called the calendar year: the contract's own may be meant (the rules plan both)
    (
        "Das Abonnement verlängert sich um ein weiteres Jahr, wenn es nicht mit einer Frist von drei Monaten zum "
        "Ablauf eines Jahres gekündigt wird.",
        "year",
    ),
    ("Notice: three months to the end of the year", "year"),
    # the notice's period written another way, or right before its end
    ("Die Kündigungsfrist beträgt sechs (6) Wochen zum Quartalsende.", "quarter"),
    ("Kündbar mit einer Frist von einem Vierteljahr zum Ende eines Kalenderhalbjahres.", "half_year"),
    ("Der Austritt ist mit vierteljährlicher Frist zum Jahresende zulässig.", "year_end"),
    ("Kündbar mit einer Frist von einem halben Jahr zum Schluss eines Kalenderjahres.", "calendar_year"),
    ("Eine Kündigung muss sechs Wochen vor Ablauf des Kalenderjahres eingehen.", "calendar_year"),
    ("Notice must reach us six weeks prior to the end of a calendar quarter.", "quarter"),
    ("Kündbar mit sechs Wochen Frist zum Quartal.", "quarter"),
    # an association's financial year is most often the calendar's
    ("Der Austritt ist mit sechs Wochen Frist zum Ende des Geschäftsjahres zu erklären.", "year_end"),
    # an end by its days, without a year
    ("Der Austritt ist mit sechs Wochen Frist zum 31.12. eines jeden Jahres möglich.", "calendar_year"),
    ("Der Austritt ist mit sechs Wochen Frist zum 31. Dezember möglich.", "calendar_year"),
    ("Kündbar mit sechs Wochen Frist zum 30.06. oder zum 31.12.", "half_year"),
    ("Kündbar mit sechs Wochen Frist zum 31.3., 30.6., 30.9. und 31.12. eines Jahres.", "quarter"),
    ("Der Austritt ist mit sechs Wochen Frist zum 30. Juni möglich.", "mid_year"),
    # … an end in words comes first, whatever day stands beside it
    ("Kündbar mit sechs Wochen Frist zum Quartalsende, erstmals zum 31.12.", "quarter"),
    (
        "Der Beitrag ist zum 31.12. fällig, die Kündigungsfrist beträgt sechs Wochen zum Quartalsende.",
        "quarter",
    ),
    # … never other days, nor a day of one year
    ("Kündbar mit sechs Wochen Frist zum 31.03. oder 30.09.", None),
    ("Kündbar mit sechs Wochen Frist zum 30.06. oder 31.12.2028.", None),
    ("Kündbar mit sechs Wochen Frist zum 31. Dezember 2028.", None),
    # "vor …" bounds something else unless the period stands right before it
    ("Kündigungen vor Jahresende bearbeiten wir im Januar.", None),
    ("Kündbar mit sechs Wochen Frist zum Quartalsende, für Schüler auch vor Jahresende.", "quarter"),
    # a contract's own year, a month's end, a date, no notice at all
    ("Kündbar mit einem Monat Frist zum Ende des Vertragsjahres.", None),
    ("Kündbar mit einem Monat Frist zum Monatsende.", None),
    ("Kündbar mit einer Frist von drei Monaten zum 31.12.2027.", None),
    ("Die Rechnung kommt zum Ende eines Quartals.", None),
    # two ends in the sentences: neither
    ("Kündigung zum Quartalsende, für Schüler zum Jahresende.", None),
    # another thing's end beside the notice: leave, a price, a bonus, a payment
    (
        "Der Vertrag ist mit drei Monaten Frist zum Monatsende kündbar; Resturlaub ist bis zum Jahresende zu nehmen.",
        None,
    ),
    (
        "Kündigung jederzeit mit einer Frist von drei Monaten möglich. Der Aktionspreis gilt bis zum Jahresende.",
        None,
    ),
    ("Kündbar mit drei Monaten Frist, Preisgarantie bis Ende des Kalenderjahres.", None),
    ("Bei einer Kündigung zum Jahresende entfällt der Bonus.", None),
    ("Der Beitrag wird zum Quartalsende abgebucht, die Kündigungsfrist beträgt drei Monate.", None),
    ("Die Jahresprämie wird zum Jahresende gezahlt und entfällt bei Kündigung.", None),
    (
        "Preise ändern wir mit einer Frist von drei Monaten zum Quartalsende. Die Kündigungsfrist beträgt drei Monate.",
        None,
    ),
]


def test_the_end_a_notice_runs_to() -> None:
    def check(quote: str, end: str | None) -> None:
        assert own_words("Vertrag", ["Der Beitrag ist monatlich fällig.", quote])["notice_to"] == end

    check_rows(NOTICE_ENDS, check)


def test_a_job_s_single_day_may_be_a_dismissal_s_own() -> None:
    """ "kündigen wir … zum 30.06." names the day one job ends; two or four days, or a year's end in words, are terms."""
    quote = "Hiermit kündigen wir das Arbeitsverhältnis mit einer Frist von sechs Wochen zum 30.06."
    assert own_words("Arbeitsvertrag", [quote], category="employment")["notice_to"] is None
    both = "Beide Seiten können mit sechs Wochen Frist zum 30.06. und 31.12. kündigen."
    assert own_words("Arbeitsvertrag", [both], category="employment")["notice_to"] == "half_year"


def test_a_notice_period_in_words_is_compared_with_the_one_read() -> None:
    for quote, notice in (
        ("Kündbar mit einer Frist von einem Vierteljahr zum Jahresende.", (3, "months")),
        ("Kündbar mit einer Frist von einem halben Jahr zum Jahresende.", (6, "months")),
        ("Kündbar mit halbjährlicher Kündigungsfrist zum Jahresende.", (6, "months")),
    ):
        assert own_words("Vertrag", [quote], notice=notice)["notice_to"] == "year_end", quote
        assert own_words("Vertrag", [quote], notice=(4, "weeks"))["notice_to"] is None, quote


def test_the_end_of_another_period_than_the_contract_s_is_not_its_notice_s() -> None:
    """A longer period "nach fünf Jahren" runs to a quarter's end; the one that applies runs to the 15th or a month's."""
    longer = "Nach fünf Jahren beträgt die Kündigungsfrist zwei Monate zum Ende eines Kalendervierteljahres."
    for quotes in (
        ["Die Kündigungsfrist beträgt vier Wochen.", longer],
        ["Die Kündigungsfrist beträgt vier Wochen zum 15. oder zum Ende eines Kalendermonats.", longer],
        [longer],
    ):
        assert own_words("Arbeitsvertrag", quotes, notice=(4, "weeks"))["notice_to"] is None
    assert own_words("Arbeitsvertrag", [longer], notice=(2, "months"))["notice_to"] == "quarter"


LETS = [
    ("Mietvertrag Garage Nr. 12", ["Die Garage wird ab 1. Mai 2027 vermietet."], "own"),
    ("Tiefgaragenstellplatz 4", [], "own"),
    ("Underground parking space", [], "own"),
    ("Stellplatz im 2. UG, Parkhaus Mitte", [], "own"),
    # written with a hyphen, or a place for a garage: no street's name
    ("Mietvertrag Kfz-Stellplatz 9", [], "own"),
    ("Außen-Stellplatz Nr. 21", [], "own"),
    ("Mietvertrag Garagenplatz 5", [], "own"),
    # at a house by its number or its street: where it is, not what is let — but not sure
    ("Stellplatz 8, Haus 2", [], "unsure"),
    ("Haus 2, Stellplatz 8", [], "unsure"),
    ("Stellplatz 8 (WE 14)", [], "unsure"),
    ("Garage zu Whg. 6", [], "unsure"),
    ("Tiefgaragenplatz des Hauses Birkenweg 11", [], "unsure"),
    # with a home: a flat's or a house's lease
    ("Mietvertrag Wohnung mit Stellplatz", [], "home"),
    ("Mietvertrag Haus mit Garage, Lindenweg 4", [], "home"),
    ("Einfamilienhaus mit Garage", [], "home"),
    ("Rental agreement: house with garage", [], "home"),
    ("Mietvertrag Whg. 6 mit Garage", [], "home"),
    ("Wohneinheit 4 und Stellplatz", [], "home"),
    ("Mietvertrag WE 12, Stellplatz 3", [], "home"),
    # a street's name is no parking space
    ("Mietvertrag Garagenstraße 12, 2. OG links", [], "home"),
    ("Mietvertrag Am Parkplatz 3", [], "home"),
    # named with an address, with something else or beside a home: not sure (the rules plan both)
    ("Garage hinter dem Haus Lindenweg 4", [], "unsure"),
    ("Garage, Lindenweg 4", [], "unsure"),
    ("Lindenstr. 4 incl. garage", [], "unsure"),
    ("Garage und Stellplatz", ["Sie gehören zur Mietwohnung im 2. Stock."], "unsure"),
    ("Stellplatz 7", ["Der Stellplatz ist Bestandteil des Mietvertrags vom 1. Mai 2024."], "unsure"),
    # named only in a sentence: it may be the flat's
    ("Mietvertrag Musterweg 3", ["Für den Stellplatz zahlen Sie 40 Euro."], "home"),
    ("Mietvertrag Musterweg 3", [], "home"),
]


def test_a_parking_space_let_on_its_own() -> None:
    def check(name: str, quotes: list[str], let: str) -> None:
        words = own_words(name, quotes)
        assert (words["own_let"], words["own_let_unsure"]) == (let == "own", let == "unsure")

    check_rows(LETS, check)


ASSOCIATIONS = [
    # (name, sentences, the other side, the contract's category, an association's membership)
    ("Mitgliedschaft Turnverein Musterstadt", [], None, None, True),
    ("Mitgliedschaft", ["Der Austritt richtet sich nach § 6 der Satzung."], None, None, True),
    ("Mitgliedschaft Schwimmen", [], "SC Musterstadt 1920 e. V.", None, True),
    ("Mitgliedschaft Schwimmen", [], "SC Musterstadt 1920 e.V.", None, True),
    ("Rudern", [], "Ruderclub Musterstadt e. V.", "membership", True),
    ("Rudern", [], "Ruderclub Musterstadt e. V.", "gym", True),
    (
        "Mitgliedschaft Fitness",
        ["Wie vereinbart beginnt der Vertrag am 1. Mai."],
        "FitMuster GmbH",
        "gym",
        False,
    ),
    ("Servicevereinbarung", [], "Ev. Klinik Musterstadt", None, False),
    # a service an association sells is no membership: the consumer rules count
    ("Hausnotruf Basis", [], "Hilfsdienst Musterstadt e. V.", "other", False),
    ("Hausnotruf Basis", ["Kündbar mit drei Monaten Frist."], "Hilfsdienst Musterstadt e. V.", None, False),
]


def test_an_association_s_membership() -> None:
    def check(name: str, quotes: list[str], party: str | None, category: str | None, found: bool) -> None:
        assert own_words(name, quotes, party, category=category)["association"] is found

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
    # the period it was filed with tells its own notice from the longer one after years
    longer = "Nach fünf Jahren beträgt die Kündigungsfrist zwei Monate zum Ende eines Kalendervierteljahres."
    job = {"name": "Arbeitsvertrag", "category": "employment"}
    assert _contract(longer, notice_value=4, notice_unit="weeks", **job).terms().notice_to is None
    assert _contract(longer, notice_value=2, notice_unit="months", **job).terms().notice_to == "quarter"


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
    assert built is not None and built.association and built.notice_to == "year_end"
