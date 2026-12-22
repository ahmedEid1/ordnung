"""What a contract's own words say beyond its read fields (:mod:`ordnung.contract_words`)."""

from __future__ import annotations

from datetime import date
from typing import Any

from helpers_tables import check_rows
from ordnung.contract_words import own_words
from ordnung.models import Contract, Evidence
from ordnung.rules import RuleContext, compute_contract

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
    # an association's financial year may end on any day (30 June), and the sentence doesn't say which
    ("Der Austritt ist mit sechs Wochen Frist zum Ende des Geschäftsjahres zu erklären.", None),
    # … unless its own words make it the calendar's
    (
        "Der Austritt ist mit sechs Wochen Frist zum Ende des Geschäftsjahres möglich. Geschäftsjahr ist das "
        "Kalenderjahr.",
        "year_end",
    ),
    (
        "Der Austritt ist mit sechs Wochen Frist zum Ende des Geschäftsjahres (31. Dezember) möglich.",
        "year_end",
    ),
    ("Kündigungsfrist: sechs Wochen zum Geschäftsjahresende (Kalenderjahr)", "year_end"),
    (
        "Der Austritt ist mit sechs Wochen Frist zum Schluss des Geschäftsjahres möglich. Das Geschäftsjahr läuft vom "
        "1. Januar bis zum 31. Dezember.",
        "year_end",
    ),
    (
        "Der Austritt ist mit sechs Wochen Frist zum Ende des Geschäftsjahres möglich. Das Geschäftsjahr läuft vom "
        "1. Juli bis zum 30. Juni, der Beitrag gilt für das Kalenderjahr.",
        None,
    ),
    # an end by its days, without a year
    ("Der Austritt ist mit sechs Wochen Frist zum 31.12. eines jeden Jahres möglich.", "calendar_year"),
    ("Der Austritt ist mit sechs Wochen Frist zum 31. Dezember möglich.", "calendar_year"),
    ("Kündbar mit sechs Wochen Frist zum 30.06. oder zum 31.12.", "half_year"),
    ("Kündbar mit sechs Wochen Frist zum 31.3., 30.6., 30.9. und 31.12. eines Jahres.", "quarter"),
    ("Der Austritt ist mit sechs Wochen Frist zum 30. Juni möglich.", "mid_year"),
    # … joined in every usual way, and in one that isn't known no day at all: never the first one alone
    ("Kündbar mit sechs Wochen Frist zum 30.06. bzw. 31.12.", "half_year"),
    ("Kündbar mit sechs Wochen Frist zum 30.06. sowie zum 31.12. eines Jahres.", "half_year"),
    ("Kündbar mit sechs Wochen Frist zum 30.06. u. 31.12.", "half_year"),
    ("Kündbar mit sechs Wochen Frist zum 30. Juni & 31. Dezember.", "half_year"),
    ("Kündbar mit sechs Wochen Frist zum 30.06. (Sommer) oder 31.12. (Winter).", None),
    ("Kündbar mit sechs Wochen Frist zum 30.06.; 31.12.", None),
    # … beside the day by which it must be declared, or another sentence's day
    ("Kündbar mit drei Monaten Frist zum 31.12. Der Beitrag ist zum 01.04. fällig.", "calendar_year"),
    ("Kündbar mit drei Monaten Frist zum 31.12. und bis zum 30.09. zu erklären.", "calendar_year"),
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


ONE_CANCELLATION: list[tuple[str, str | None, bool]] = [
    # (the sentence, the notice's end, whether the contract's own term's end counts beside it)
    # a day of one person's cancellation, received, refused or advised: no rule for the notice's end
    ("Ihre Kündigung zum 31.12. haben wir erhalten.", None, False),
    ("Ihre Kündigung zum 30.06. ist zu spät eingegangen.", None, False),
    ("Eine Kündigung zum 31.12. ist leider nicht möglich.", None, False),
    ("Aufgrund der Preiserhöhung können Sie den Vertrag zum 31.12. kündigen.", None, False),
    ("Sie können Ihre Mitgliedschaft leider nicht zum 31.12. kündigen.", None, False),
    ("Wir bestätigen, dass Sie den Vertrag zum 31.12. kündigen.", None, False),
    # an end in words, or a day that leaving is possible at, may be the rule: the term's own end counts too
    ("Ihre Kündigung zum Ende des Kalenderjahres haben wir erhalten.", "calendar_year", True),
    ("Ihre Kündigung ist zum Quartalsende wirksam.", "quarter", True),
    ("Eine Kündigung zum Jahresende ist leider nicht möglich.", "year_end", True),
    ("Der Austritt ist zum 31.12. möglich.", "calendar_year", True),
    # … so may what a member can do, worded with "kündigen"
    ("Mitglieder können nur zum 31.12. kündigen.", "calendar_year", True),
    ("Sie können Ihre Mitgliedschaft zum 30.06. kündigen.", "mid_year", True),
    ("Den Vertrag können Sie jeweils zum 31.12. kündigen.", "calendar_year", True),
    # a rule: a day of every year, two days, an end in words that leaving is possible at
    ("Der Austritt ist nur zum 31.12. eines jeden Jahres möglich.", "calendar_year", False),
    ("Der Austritt ist nur zum 30.06. und 31.12. möglich.", "half_year", False),
    ("Ihre Kündigung ist nur zum Jahresende möglich.", "year_end", False),
]


def test_the_end_of_one_cancellation_is_not_the_notice_s() -> None:
    def check(quote: str, end: str | None, beside: bool) -> None:
        words = own_words(
            "Vertrag", ["Die Kündigungsfrist beträgt drei Monate.", quote], notice=(3, "months")
        )
        assert (words["notice_to"], words["notice_to_term"]) == (end, beside)

    check_rows(ONE_CANCELLATION, check)


def test_one_cancellation_s_end_never_moves_the_last_day_later() -> None:
    """A contract that renews every 1 April, on 22 Dec 2026: 31 Dec 2026 for 31 Mar 2027 stands, whatever end the letter
    about one cancellation names — 30 Sep 2027 for 31 Dec would be nine months late."""
    for quote, *_ in ONE_CANCELLATION[:13]:
        contract = _contract(
            quote,
            name="Wartungsvertrag",
            category="other",
            is_consumer=False,
            start_date="2024-04-01",
            initial_term_months=12,
            renewal_term_months=12,
            notice_value=3,
            notice_unit="months",
        )
        plan = compute_contract(contract.terms(), RuleContext(today=date(2026, 12, 22)))
        assert (plan.cancel_by, plan.earliest_exit) == ("2026-12-31", "2027-03-31"), quote


def test_a_club_s_calendar_year_end_worded_as_its_rule_gives_a_day() -> None:
    """Three months' notice on 14 Sep 2026, in a membership that renews every 1 October: its rules let a member leave on
    31 Dec, so the notice must arrive by 30 Sep 2026 — not by 30 Jun 2027 for the end of its year."""
    period = " Die Kündigungsfrist beträgt drei Monate."
    for rule in (
        "Der Austritt ist nur zum Ende des Geschäftsjahres möglich. Unser Geschäftsjahr ist das Kalenderjahr.",
        "Mitglieder können nur zum 31.12. kündigen.",
        "Sie können Ihre Mitgliedschaft zum 31.12. kündigen.",
    ):
        contract = _contract(
            rule + period,
            name="Mitgliedschaft Turnverein Musterstadt",
            category="membership",
            start_date="2020-10-01",
            initial_term_months=12,
            renewal_term_months=12,
            notice_value=3,
            notice_unit="months",
        )
        plan = compute_contract(contract.terms(), RuleContext(today=date(2026, 9, 14)))
        assert (plan.cancel_by, plan.earliest_exit) == ("2026-09-30", "2026-12-31"), rule


def test_where_the_reading_says_any_day_only_an_end_joined_to_the_period_counts() -> None:
    """ "Any day" by the reading, and a sentence about one cancellation or about leaving: no end, as the reading says.
    "Drei Monate zum Quartalsende" is the notice's own, beside "jederzeit" too: the rules plan both."""
    for quote, end in (
        ("Ihre Kündigung zum 31.12. haben wir erhalten.", None),
        ("Der Austritt ist zum Quartalsende möglich.", None),
        ("Kündbar jederzeit mit einer Frist von drei Monaten zum Quartalsende.", "quarter"),
        # … so is an end right after "jederzeit", which says how often one may leave, not on which day
        ("Der Carport kann jederzeit zum Quartalsende gekündigt werden.", "quarter"),
        ("Sie können jederzeit zum Jahresende kündigen.", "year_end"),
        ("Der Vertrag ist jederzeit kündbar. Den Beitrag buchen wir zum Quartalsende ab.", None),
        (
            "Der Vertrag ist jederzeit kündbar. Die Kündigungsfrist beträgt drei Monate zum Quartalsende.",
            "quarter",
        ),
    ):
        words = own_words("Vertrag", [quote], notice=(3, "months"), basis="any_time")
        assert words["notice_to"] == end, quote


def test_a_sentence_that_names_the_term_s_own_end_too() -> None:
    first = "Die Kündigungsfrist beträgt drei Monate zum Ende der Mindestlaufzeit und danach drei Monate zum "
    for quote, end, named in (
        (f"{first}31.12. eines jeden Jahres.", "calendar_year", True),
        (f"{first}Quartalsende.", "quarter", True),
        (
            "Drei Monate Frist zum Ende der festen Vertragslaufzeit, danach drei Monate zum 31.12.",
            "calendar_year",
            True,
        ),
        (
            "Die Kündigungsfrist beträgt drei Monate zum 31.12. Das Gerät ist zum Vertragsende zurückzugeben.",
            "calendar_year",
            False,
        ),
        (
            "Kündbar mit drei Monaten Frist zum Ende der festen Laufzeit, danach mit drei Monaten zum 31.12.",
            "calendar_year",
            True,
        ),
        (
            "Kündbar drei Monate vor Ablauf, danach mit drei Monaten Frist zum Quartalsende.",
            "quarter",
            True,
        ),
        (
            "Kündbar mit drei Monaten Frist zum Quartalsende, vor Ablauf eines Jahres nicht.",
            "quarter",
            False,
        ),
        ("Kündbar mit drei Monaten Frist zum Vertragsende, danach zum Quartalsende.", None, False),
        (
            "Three months' notice to the end of the first term, then three months to the end of a quarter.",
            "quarter",
            True,
        ),
        ("Kündbar mit drei Monaten Frist zum Quartalsende.", "quarter", False),
        ("Kündbar mit drei Monaten Frist zum Ende der Laufzeit.", None, False),
    ):
        words = own_words("Vertrag", [quote], notice=(3, "months"))
        assert (words["notice_to"], words["notice_to_term"]) == (end, named), quote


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


def test_any_time_to_a_quarter_s_end_has_a_last_day() -> None:
    """ "Jederzeit zum Quartalsende", three months' notice, read as "any day": on 14 Sep 2026 the notice must arrive by
    30 Sep for 31 Dec. Before, the card said that notice by Fri 18 Sep ends the contract on Fri 18 Dec."""
    quote = "Der Stellplatz ist jederzeit zum Quartalsende kündbar. Die Kündigungsfrist beträgt drei Monate."
    contract = _contract(quote, notice_value=3, notice_unit="months", notice_basis="any_time")
    plan = compute_contract(contract.terms(), RuleContext(today=date(2026, 9, 14)))
    assert (plan.cancel_by, plan.earliest_exit) == ("2026-09-30", "2026-12-31")


def test_a_collective_agreement_is_read_from_the_contract_s_own_words() -> None:
    for quote, named in (
        ("Es gilt der Manteltarifvertrag für das Hotelgewerbe.", True),
        ("Die Kündigungsfrist beträgt zwei Wochen (§ 9 MTV).", True),
        ("Es gelten die tariflichen Kündigungsfristen.", True),
        ("The collective agreement for retail applies.", True),
        ("Die Kündigungsfrist beträgt zwei Wochen zum Monatsende.", False),
        ("Ihr Tarif: Teilzeit 20 Stunden.", False),
    ):
        assert own_words("Arbeitsvertrag", [quote])["collective_agreement"] is named, quote


def test_a_stored_contract_gives_its_words_to_the_rules() -> None:
    """A contract filed before gains them too: they are read from its name and quotes each time its dates are worked
    out. The notice terms the person entered on the card win over the letter's sentence."""
    quote = "Kündbar mit einer Frist von drei Monaten zum Quartalsende."
    terms = _contract(quote, cost_interval="once").terms("landlord", "Garagen Muster e. K.")
    assert terms.own_let and terms.notice_to == "quarter" and terms.paid_once and not terms.association
    entered = _contract(quote, grounding="user", cost_interval="monthly").terms()
    assert entered.own_let and entered.notice_to is None and not entered.paid_once
    # filed as "any day", an end that isn't joined to the notice's period says nothing
    leaving = "Eine Kündigung zum Quartalsende ist möglich."
    assert _contract(leaving, notice_basis="end_of_term").terms().notice_to == "quarter"
    assert _contract(leaving, notice_basis="any_time").terms().notice_to is None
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
    leaving = "Der Austritt ist zum Jahresende möglich."  # … "any day" by the reading: no end, in both
    assert reading.contract is not None
    any_day = reading.contract.model_copy(update={"quotes": [leaving], "notice_basis": "any_time"})
    built = contract_terms(reading.model_copy(update={"contract": any_day}))
    assert built is not None and built.notice_to is None
