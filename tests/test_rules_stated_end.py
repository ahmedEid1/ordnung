"""The end a dismissal or a landlord's notice announces, wherever the reading puts it (``routing.termination_end``),
and the one to-do per duty when the letter asks for what a deadline the law adds asks (``routing.does_duty``).

The model leaves ``change`` empty for most dismissals and landlord's notices and writes their end into the contract's
end date or a key fact. The deadlines counted from the end — registering as job-seeking (§ 38 SGB III), the hardship
objection (§ 574b BGB), the reservation's cap (§ 2 S. 2 KSchG) — then counted as if no end were stated: the
registration three days after the letter arrived, often already past. The end counts wherever it is, but only as the
termination's own sentence writes it.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from ordnung.models import DateSpec, DocumentExtraction, ExtractedChange
from ordnung.rules import routing
from ordnung.rules.deadlines import RuleContext
from ordnung.rules.due import compute_due

D = date.fromisoformat


def reading(**fields: Any) -> DocumentExtraction:
    base: dict[str, Any] = {
        "kind": "employment",
        "high_stakes_kind": "dismissal",
        "title": "Kündigung",
        "summary": "",
        "explanation": "",
        "sender": {"name": "Muster Logistik GmbH", "kind": "employer"},
        "document_date": "2026-11-18",
    }
    return DocumentExtraction.model_validate(base | fields)


def contract(end: str | None, *quotes: str, category: str = "employment") -> dict[str, Any]:
    return {"name": "Arbeitsvertrag", "category": category, "end_date": end, "quotes": list(quotes)}


def fact(label: str, value: str, quote: str) -> dict[str, str]:
    return {"label": label, "value": value, "quote": quote}


def notice(**fields: Any) -> DocumentExtraction:
    return reading(
        kind="rent_lease",
        high_stakes_kind="landlord_notice",
        sender={"name": "Hausverwaltung Muster", "kind": "landlord"},
        **fields,
    )


# --------------------------------------------------------------------------------------------------
# the end the termination's own sentence writes
# --------------------------------------------------------------------------------------------------

#: How dismissals and landlord's notices write their end, as a contract quote: (quote, the contract's end date,
#: the end that counts).
WRITTEN_ENDS = [
    (
        "Hiermit kündigen wir das mit Ihnen bestehende Arbeitsverhältnis ordentlich und fristgerecht zum 30.06.2027.",
        "2027-06-30",
    ),
    ("Das Arbeitsverhältnis endet somit mit Ablauf des 31.07.2027.", "2027-07-31"),
    ("Wir kündigen das Arbeitsverhältnis zum Ablauf des 30.09.2027.", "2027-09-30"),
    (
        "Wegen der Wohndauer von mehr als acht Jahren endet das Mietverhältnis erst am 31.10.2027.",
        "2027-10-31",
    ),
    (
        "hiermit kündige ich das Mietverhältnis über die Wohnung im 2. Obergeschoss links ordentlich zum 28.02.2027.",
        "2027-02-28",
    ),
    ("Die Kündigung wird zum 31.05.2027 wirksam.", "2027-05-31"),
    ("Your employment with us will end on 31.05.2027.", "2027-05-31"),
    # another day in a later sentence: the end's own sentence decides
    (
        "Wir kündigen das Arbeitsverhältnis zum 31.05.2027. Ihr Resturlaub ist bis zum 30.04.2027 zu nehmen.",
        "2027-05-31",
    ),
    # the notice's own end, with the next permissible one only in the alternative after it (the standard form)
    (
        "Hiermit kündigen wir das seit dem 01.04.2013 bestehende Arbeitsverhältnis ordentlich und fristgerecht zum "
        "31.05.2027, hilfsweise zum nächstzulässigen Termin.",
        "2027-05-31",
    ),
    (
        "Wir kündigen das Mietverhältnis über die Wohnung fristgerecht zum 30.09.2027, hilfsweise zum "
        "nächstmöglichen Zeitpunkt.",
        "2027-09-30",
    ),
    (
        "Hiermit kündigen wir das Arbeitsverhältnis zum 30.04.2027; sollte die Kündigung diesen Termin nicht "
        "wahren, gilt sie zum nächstzulässigen Termin.",
        "2027-04-30",
    ),
    # a fixed-term job ended by notice: the notice's own day
    ("Hiermit kündigen wir Ihr befristetes Arbeitsverhältnis ordentlich zum 31.03.2027.", "2027-03-31"),
    ("Das Mietverhältnis über den Stellplatz endet damit am 31.03.2027.", "2027-03-31"),
]


@pytest.mark.parametrize(("quote", "end"), WRITTEN_ENDS)
def test_the_end_a_contract_quote_writes_counts_when_the_reading_records_no_change(
    quote: str, end: str
) -> None:
    dismissal = reading(contract=contract(end, "Sie sind seit dem 01.03.2015 bei uns beschäftigt.", quote))
    found = routing.termination_end(dismissal)
    assert found == routing.AnnouncedEnd(D(end), quote, frozenset({D(end)}))
    assert routing.announced_end(dismissal) == D(end)


#: Ends a contract quote names that are no end the notice states: (quote, the contract's end date).
NOT_WRITTEN_ENDS = [
    # worked out by the model: the sentence gives the period only
    ("Wir kündigen das Arbeitsverhältnis unter Einhaltung der gesetzlichen Kündigungsfrist.", "2027-03-31"),
    # the day is written, but not as an end
    ("Sie sind seit dem 01.03.2015 bei uns beschäftigt; wir kündigen Ihnen.", "2015-03-01"),
    # written as an end, but no sentence that ends the job
    ("Ihr Resturlaub ist bis zum 31.03.2027 zu nehmen.", "2027-03-31"),
    # a guess at the next permissible end
    (
        "Wir kündigen das Mietverhältnis zum nächstmöglichen Termin, voraussichtlich zum 31.08.2027.",
        "2027-08-31",
    ),
    # the end of a notice given in the alternative
    ("Hilfsweise kündigen wir das Arbeitsverhältnis ordentlich zum 31.05.2027.", "2027-05-31"),
    # a fixed term's later end in the notice's own sentence
    (
        "Ihr bis zum 31.12.2027 befristetes Arbeitsverhältnis kündigen wir ordentlich zum 31.03.2027.",
        "2027-12-31",
    ),
    # a fixed term's agreed end, not the notice's: an ordinary notice ends the job earlier (§ 15 Abs. 4 TzBfG)
    (
        "Ihr bis zum 31.12.2027 befristetes Arbeitsverhältnis kündigen wir hiermit ordentlich und fristgerecht.",
        "2027-12-31",
    ),
    ("Ihr befristetes Arbeitsverhältnis endet regulär am 31.12.2027.", "2027-12-31"),
    ("Das Arbeitsverhältnis ist bis zum 31.12.2027 befristet, wir kündigen es fristgerecht.", "2027-12-31"),
    ("Das Arbeitsverhältnis ist befristet bis zum 31.12.2027; wir kündigen es ordentlich.", "2027-12-31"),
    ("Your fixed-term contract ends on 31.12.2027.", "2027-12-31"),
    # the later of two ends one sentence gives: the earlier counts
    (
        "Wir kündigen den Mietvertrag über die Wohnung zum 31.01.2027 und den über den Stellplatz zum 28.02.2027.",
        "2027-02-28",
    ),
    # a day only expected, bounded or planned
    ("Das Mietverhältnis endet damit voraussichtlich am 30.09.2027.", "2027-09-30"),
    ("Wir kündigen das Mietverhältnis wegen Eigenbedarfs; es endet spätestens am 30.09.2027.", "2027-09-30"),
    ("Wir kündigen das Mietverhältnis, da der Abriss des Gebäudes zum 30.06.2027 geplant ist.", "2027-06-30"),
    ("Your tenancy is expected to end on 30.09.2027.", "2027-09-30"),
    # another thing's end
    ("Wir kündigen das Mietverhältnis. Die Sozialbindung der Wohnung endet am 31.12.2028.", "2028-12-31"),
    ("Der Untermietvertrag Ihres Mitbewohners endet am 30.06.2027.", "2027-06-30"),
]


@pytest.mark.parametrize(("quote", "end"), NOT_WRITTEN_ENDS)
def test_an_end_the_sentence_doesn_t_write_as_the_notice_s_never_counts(quote: str, end: str) -> None:
    """Without a stated end the deadlines count as before: the registration from the letter's arrival, the
    objection from the earliest end the law allows — the earlier dates."""
    assert routing.termination_end(reading(contract=contract(end, quote))) is None


#: Readings that give the notice "zum nächstmöglichen Termin" somewhere and a day elsewhere: (the contract's end and
#: quotes, the key facts) — no end is stated, whatever day the reading has.
TO_THE_NEXT_END = [
    pytest.param(
        contract("2027-12-31", "Ihr befristetes Arbeitsverhältnis endet am 31.12.2027.",
                 "Hiermit kündigen wir das Arbeitsverhältnis ordentlich zum nächstmöglichen Termin."),
        [],
        id="a fixed term's end beside a notice to the next end",
    ),
    pytest.param(
        contract("2027-09-30", "Hiermit kündigen wir das Mietverhältnis fristgerecht zum nächstmöglichen Termin. "
                 "Das Mietverhältnis endet damit nach unserer Berechnung am 30.09.2027.", category="rent"),
        [],
        id="the landlord's own count in the next sentence",
    ),
    pytest.param(
        contract("2027-06-30", "Das Arbeitsverhältnis endet am 30.06.2027."),
        [fact("Kündigungstermin", "nächstmöglicher Termin", "Wir kündigen zum nächstmöglichen Zeitpunkt.")],
        id="a key fact says it",
    ),
    pytest.param(
        None,
        [fact("End of employment", "31.03.2027", "We terminate your employment to the next possible date; it "
              "ends on 31.03.2027.")],
        id="in English",
    ),
]  # fmt: skip


@pytest.mark.parametrize(("terms", "facts"), TO_THE_NEXT_END)
def test_a_notice_to_the_next_permissible_end_states_none(
    terms: dict[str, Any] | None, facts: list[dict[str, str]]
) -> None:
    """A notice "zum nächstmöglichen Termin" ends the job or tenancy at the law's date: a day the letter adds or
    names elsewhere (a fixed term's end, the landlord's own count) is no end it states — the registration counts
    from the arrival, the objection from the earliest end the law allows (the earlier dates)."""
    dismissal = reading(contract=terms, key_facts=facts)
    assert routing.to_next_end(dismissal)
    assert routing.termination_end(dismissal) is None


def test_a_next_end_only_in_the_alternative_or_another_sentence_s_is_no_notice_to_it() -> None:
    quote = "Wir kündigen das Arbeitsverhältnis zum 31.05.2027, hilfsweise zum nächstzulässigen Termin."
    assert not routing.to_next_end(reading(contract=contract("2027-05-31", quote)))
    handover = fact(
        "Übergabe",
        "nächstmöglicher Zeitpunkt",
        "Bitte vereinbaren Sie zum nächstmöglichen Zeitpunkt einen Termin.",
    )
    tenancy = notice(
        contract=contract("2027-08-31", "Wir kündigen das Mietverhältnis zum 31.08.2027.", category="rent"),
        key_facts=[handover],
    )
    assert not routing.to_next_end(tenancy) and routing.announced_end(tenancy) == D("2027-08-31")


#: A termination the reading records with a day its quote gives only as the next permissible end's, or only hedged:
#: (the change's quote, its effective date, the end that counts — ``None``: none stated).
CHANGES = [
    pytest.param(
        "Hiermit kündigen wir das Mietverhältnis zum nächstmöglichen Termin, das ist nach unserer Berechnung der "
        "30.09.2027.", "2027-09-30", None, id="the next permissible end, counted by the landlord",
    ),
    pytest.param(
        "Wir kündigen das Mietverhältnis wegen Eigenbedarfs. Es endet voraussichtlich am 30.09.2027.", "2027-09-30",
        None, id="only expected",
    ),
    pytest.param(
        "Hiermit kündigen wir das Arbeitsverhältnis ordentlich und fristgerecht zum 31.05.2027, hilfsweise zum "
        "nächstzulässigen Termin.", "2027-05-31", "2027-05-31", id="the notice's own, the next end in the alternative",
    ),
    pytest.param(
        "Wir kündigen das Mietverhältnis fristgerecht.", "2027-03-31", "2027-03-31",
        id="not written: graded as before",
    ),
]  # fmt: skip


@pytest.mark.parametrize(("quote", "effective", "end"), CHANGES)
def test_the_change_s_day_counts_only_as_the_notice_states_it(
    quote: str, effective: str, end: str | None
) -> None:
    change = {"type": "termination_by_provider", "effective_date": effective, "quote": quote}
    found = routing.termination_end(notice(change=change))
    assert (found.day if found else None) == (D(end) if end else None)


def test_the_fixed_term_s_end_gives_way_to_the_notice_s_own() -> None:
    quote = "Ihr bis zum 31.12.2027 befristetes Arbeitsverhältnis kündigen wir ordentlich zum 31.03.2027."
    dismissal = reading(
        contract=contract("2027-12-31", quote),
        key_facts=[fact("Termination date (Kündigung zum)", "31.03.2027", quote)],
    )
    assert routing.announced_end(dismissal) == D("2027-03-31")


#: Key facts about the end: (label, value, quote, the end that counts — ``None``: not the end).
END_FACTS = [
    ("Termination date (Kündigung zum)", "31.01.2027", "Wir kündigen das Arbeitsverhältnis zum 31.01.2027.", "2027-01-31"),
    ("Last day of employment (fristgerecht zum)", "28.02.2027", "Hiermit kündigen wir fristgerecht zum 28.02.2027.", "2027-02-28"),
    ("Ende des Arbeitsverhältnisses", "31.07.2027", "Das Arbeitsverhältnis endet mit Ablauf des 31.07.2027.", "2027-07-31"),
    ("Kündigungstermin", "30.06.2027", "Hiermit kündigen wir ordentlich zum 30.06.2027.", "2027-06-30"),
    # about another day, though the quote names the notice
    ("Deadline for objection (Widerspruch bis zum)", "31.12.2026", "Sie können der Kündigung bis zum 31.12.2026 widersprechen.", None),
    ("Zugang der Kündigung", "20.11.2026", "Die Kündigung ist Ihnen am 20.11.2026 zugegangen.", None),
    ("End of probation (Ende der Probezeit)", "31.01.2027", "Die Probezeit endet am 31.01.2027.", None),
    ("Employment start date", "01.03.2015", "Wir kündigen Ihr seit dem 01.03.2015 bestehendes Arbeitsverhältnis.", None),
    # no end in the label, two days in the value, a value that is no date
    ("Reason for termination", "31.01.2027", "Wir kündigen das Arbeitsverhältnis zum 31.01.2027.", None),
    ("Termination date", "31.01.2027 oder 28.02.2027", "Wir kündigen zum 31.01.2027.", None),
    ("Termination date", "Ende Januar", "Wir kündigen zum Ende Januar.", None),
    ("Termination date", "zum 31.01.", "Wir kündigen zum 31.01.", None),  # no year: no day
]  # fmt: skip


@pytest.mark.parametrize(("label", "value", "quote", "end"), END_FACTS)
def test_a_key_fact_about_the_end_counts_with_its_quote(
    label: str, value: str, quote: str, end: str | None
) -> None:
    found = routing.termination_end(reading(key_facts=[fact(label, value, quote)]))
    assert (found.day if found else None) == (D(end) if end else None)


def test_the_earliest_end_read_counts() -> None:
    """A contract end and a key fact that both write an end: the earlier, as a later end gives later deadlines."""
    dismissal = reading(
        contract=contract("2027-06-30", "Wir kündigen das Arbeitsverhältnis zum 30.06.2027."),
        key_facts=[fact("End of employment", "31.05.2027", "Das Arbeitsverhältnis endet am 31.05.2027.")],
    )
    assert routing.announced_end(dismissal) == D("2027-05-31")


@pytest.mark.parametrize(
    "fields",
    [
        {"title": "Fristlose Kündigung"},
        {"summary": "Ihr Arbeitgeber kündigt außerordentlich und fristlos, hilfsweise zum 31.05.2027."},
        {"title": "Kündigung nach § 626 BGB"},
    ],
)
def test_a_notice_without_notice_period_never_takes_an_end_from_elsewhere(fields: dict[str, str]) -> None:
    """A dismissal without notice period ends the job on arrival: an end written elsewhere belongs to the notice
    given in the alternative, so none is taken — the registration counts from the arrival."""
    quote = "Wir kündigen das Arbeitsverhältnis zum 31.05.2027."
    assert routing.termination_end(reading(contract=contract("2027-05-31", quote), **fields)) is None


def test_only_a_dismissal_or_a_landlord_s_notice_takes_its_end_from_elsewhere() -> None:
    quote = "Wir kündigen den Vertrag zum 31.05.2027."
    gym = reading(
        kind="contract", high_stakes_kind=None, contract=contract("2027-05-31", quote, category="other")
    )
    assert routing.termination_end(gym) is None
    # the kind the letter is filed as decides (the person's choice)
    assert routing.announced_end(gym, "dismissal") == D("2027-05-31")
    assert routing.announced_end(reading(contract=contract("2027-05-31", quote)), "employment") is None
    tenancy = notice(
        key_facts=[fact("End of tenancy", "31.08.2027", "Das Mietverhältnis endet am 31.08.2027.")]
    )
    assert routing.announced_end(tenancy) == D("2027-08-31")


def test_the_change_the_reading_records_decides_first() -> None:
    quote = "Hiermit kündigen wir das Arbeitsverhältnis zum 31.03.2027."
    change = {"type": "termination_by_provider", "effective_date": "2027-03-31", "quote": quote}
    other = contract("2027-06-30", "Das Arbeitsverhältnis endet am 30.06.2027.")
    found = routing.termination_end(reading(change=change, contract=other))
    assert found == routing.AnnouncedEnd(D("2027-03-31"), quote, frozenset({D("2027-03-31")}))
    # an Änderungskündigung's end is the day before its new terms: written where the effective date is
    terms = (
        "Ab dem 01.02.2027 gelten neue Arbeitsbedingungen; wir sprechen hiermit eine Änderungskündigung aus."
    )
    found = routing.termination_end(
        reading(change={"type": "terms_change", "effective_date": "2027-02-01", "quote": terms})
    )
    assert found == routing.AnnouncedEnd(
        D("2027-01-31"), terms, frozenset({D("2027-01-31"), D("2027-02-01")})
    )
    # a termination recorded without its day: the end written elsewhere
    undated = {"type": "termination_by_provider", "effective_date": None, "quote": quote}
    assert routing.announced_end(reading(change=undated, contract=other)) == D("2027-06-30")


def test_an_end_written_with_a_few_words_between_is_an_end() -> None:
    """``change_end``: a change whose quote writes its effective date as the end keeps that day ("endet … am")."""
    for quote in (
        "Das bisherige Arbeitsverhältnis endet damit am 31.03.2027.",
        "Die alten Bedingungen gelten bis zum Ablauf des 31.03.2027.",
        "Die alten Bedingungen gelten zum Ablauf des 31.03.2027 nicht mehr.",
    ):
        change = ExtractedChange(type="terms_change", effective_date="2027-03-31", quote=quote)
        assert routing.change_end(change) == D("2027-03-31")
    far = ExtractedChange(
        type="terms_change",
        effective_date="2027-04-01",
        quote="Die Probezeit endet nach sechs Monaten, und ab 01.04.2027 gelten neue Bedingungen.",
    )
    assert routing.change_end(far) == D("2027-03-31")


@pytest.mark.parametrize(
    ("terms", "due", "confidence"),
    [
        pytest.param(
            contract(
                "2027-05-31",
                "kündigen wir das seit dem 01.04.2013 bestehende Arbeitsverhältnis ordentlich und fristgerecht zum "
                "31.05.2027, hilfsweise zum nächstzulässigen Termin.",
            ),
            "2027-02-28",
            "high",
            id="the stated end with the next end in the alternative: three months before it",
        ),
        pytest.param(
            contract(
                "2027-12-31",
                "Ihr bis zum 31.12.2027 befristetes Arbeitsverhältnis kündigen wir hiermit ordentlich und fristgerecht.",
            ),
            "2026-12-21",
            "medium",
            id="a fixed term's end is none: three days from the arrival",
        ),
    ],
)
def test_the_registration_counts_from_the_end_the_notice_states_and_only_that(
    terms: dict[str, Any], due: str, confidence: str
) -> None:
    """§ 38 Abs. 1 SGB III: three months before the end the notice states (dev2's dismissal, 2027-02-28 — the
    three-day date had already passed); a fixed term's agreed end the notice doesn't end on is no such end: an
    ordinary notice ends the job within the § 622 BGB periods, so less than three months may be left and the three
    days count (medium, "We don't know when the job ends")."""
    dismissal = reading(contract=terms, document_date="2026-12-14")
    ctx = RuleContext(
        today=D("2026-12-18"),
        document_date=D("2026-12-14"),
        received_date=D("2026-12-18"),
        received_confirmed=True,
        letter_kind="dismissal",
        end_date=routing.announced_end(dismissal),
    )
    [register] = [
        entry
        for entry in routing.derived_deadlines("dismissal", end=ctx.end_date)
        if entry.rule_id == "sgb3_38"
    ]
    receipt = compute_due(register.spec, ctx, postal_buffer_days=3)
    assert (receipt.due_date, receipt.confidence) == (due, confidence)


def test_the_registration_counts_three_months_back_from_the_stated_end() -> None:
    """The dismissal that wrote its end only into the contract: three months before the end, not three days after
    it arrived (§ 38 Abs. 1 S. 1 SGB III)."""
    quote = "Hiermit kündigen wir Ihr Arbeitsverhältnis fristgerecht zum 31.05.2027."
    dismissal = reading(contract=contract("2027-05-31", quote))
    ctx = RuleContext(
        today=D("2026-12-21"),
        document_date=D("2026-12-14"),
        received_date=D("2026-12-17"),
        received_confirmed=True,
        letter_kind="dismissal",
        end_date=routing.announced_end(dismissal),
    )
    [register] = [
        entry
        for entry in routing.derived_deadlines("dismissal", end=ctx.end_date)
        if entry.rule_id == "sgb3_38"
    ]
    receipt = compute_due(register.spec, ctx, postal_buffer_days=3)
    assert receipt.due_date == "2027-02-28" and receipt.confidence == "high"


# --------------------------------------------------------------------------------------------------
# one duty, one to-do
# --------------------------------------------------------------------------------------------------


def spec(**fields: Any) -> DateSpec:
    return DateSpec.model_validate({"type": "none", "nature": "declaration"} | fields)


THREE_WEEKS = {"type": "relative", "anchor": "receipt", "amount": 3, "unit": "weeks", "nature": "objection"}

#: The letter's own to-dos and whether each asks for what the law's deadline asks: (rule, its DateSpec, its
#: receipt's rule ids, its wording, the same duty).
DUTIES = [
    ("sgb3_38", spec(text="umgehend"), [], "Register as job-seeking\nBitte melden Sie sich umgehend bei der Agentur für Arbeit arbeitsuchend.", True),
    ("sgb3_38", spec(text="unverzüglich"), [], "Register as a jobseeker with the employment agency", True),
    ("sgb3_38", spec(type="fixed", date="2027-05-31"), [], "Register as unemployed (arbeitslos melden) by the first day without work", False),
    ("sgb3_38", spec(nature="other"), [], "Register as job-seeking", False),
    ("kschg_4", spec(**THREE_WEEKS, text="innerhalb von drei Wochen, nachdem Ihnen dieses Schreiben zugegangen ist"), ["bgb_187_1"], "File a lawsuit against the dismissal", True),
    ("kschg_4", spec(nature="objection"), [], "Klage beim Arbeitsgericht erheben", True),
    ("kschg_4", spec(nature="objection"), ["kschg_4"], "Decide about it", True),  # dated by the law already
    # another duty that mentions the court action
    ("kschg_4", spec(type="fixed", date="2026-12-01"), [], "Sign the settlement (Abwicklungsvertrag): you waive the Klage", False),
    ("kschg_4", spec(type="fixed", date="2027-03-31", nature="payment"), [], "Severance if you don't sue (§ 1a KSchG Klage)", False),
    ("bgb_556_3", spec(type="relative", anchor="receipt", amount=12, unit="months", nature="objection", text="Zeit bis zum Ablauf des zwölften Monats, nachdem Ihnen diese Abrechnung zugegangen ist"), [], "Check the statement", True),
    ("bgb_556_3", spec(type="relative", anchor="receipt", amount=1, unit="years", nature="declaration"), [], "Respond", True),
    ("bgb_556_3", spec(nature="objection"), [], "Einwände gegen die Abrechnung schriftlich mitteilen", True),
    ("bgb_556_3", spec(type="fixed", date="2026-12-15", nature="payment"), [], "Pay the Nachzahlung; objections don't delay it", False),
    ("bgb_574b", spec(nature="objection"), [], "Object to the notice (Widerspruch, Härte)", True),
    ("bgb_1944", spec(), [], "Decide whether to renounce the inheritance (Ausschlagung)", True),
    ("zpo_692", spec(nature="objection"), [], "Widerspruch einlegen", True),
    ("zpo_339", spec(nature="objection"), [], "Einspruch einlegen", True),
    ("bgb_355", spec(), [], "Withdraw from the contract", False),  # no duty the law adds to a letter
    # another duty its words name: the works council's objection (§ 3 KSchG), registering as unemployed (§ 141 SGB III)
    ("kschg_4", spec(**(THREE_WEEKS | {"amount": 1}), legal_basis="§ 3 KSchG", text="binnen einer Woche nach Zugang"), [], "Einspruch beim Betriebsrat einlegen", False),
    ("kschg_4", spec(nature="objection", text="binnen einer Woche Einspruch beim Betriebsrat; die Frist für die Kündigungsschutzklage bleibt unberührt"), ["kschg_4"], "Object to the works council", False),
    ("kschg_4", spec(nature="objection"), [], "Object to the dismissal at the works council (Betriebsrat)", False),
    ("sgb3_38", spec(type="fixed", date="2027-06-01", text="spätestens am ersten Tag der Arbeitslosigkeit"), [], "Register as unemployed (arbeitslos melden)", False),
    ("sgb3_38", spec(text="arbeitslos und arbeitsuchend melden"), [], "Register with the Agentur für Arbeit", True),
    # the fixed-term action is the court action, never a reply the employer asks for about the fixed term
    ("tzbfg_17", spec(type="fixed", date="2027-01-15", nature="objection", text="Sollten Sie die Befristung für unwirksam halten, teilen Sie uns dies bitte bis zum 15.01.2027 mit."), [], "Tell the employer if you think the fixed term is invalid", False),
    ("tzbfg_17", spec(nature="objection"), [], "File an Entfristungsklage at the labour court", True),
    ("tzbfg_17", spec(nature="objection", legal_basis="§ 17 TzBfG"), [], "Get advice", True),
]  # fmt: skip


@pytest.mark.parametrize(("rule_id", "own", "rule_ids", "wording", "same"), DUTIES)
def test_a_to_do_does_the_law_s_duty_by_its_rule_its_nature_and_its_words(
    rule_id: str, own: DateSpec, rule_ids: list[str], wording: str, same: bool
) -> None:
    assert routing.does_duty(own, rule_ids, wording, rule_id) is same


def test_a_to_do_computed_under_the_rule_does_its_duty_whatever_its_words() -> None:
    routed = spec(type="relative", anchor="receipt", amount=3, unit="weeks", legal_basis="§ 38 SGB III")
    assert routing.does_duty(routed, ["sgb3_38"], "", "sgb3_38")


def test_how_a_to_do_does_the_duty_decides_whether_its_earlier_date_stands() -> None:
    """``"rule"``: counted under the rule (or an operating-cost statement's twelve months) — its date is the law's
    own count; ``"words"``: its receipt cites the rule or its title, date wording or legal basis names the duty."""
    routed = spec(type="relative", anchor="receipt", amount=3, unit="weeks", legal_basis="§ 38 SGB III")
    assert routing.duty_match(routed, ["sgb3_38"], "", "sgb3_38") == "rule"
    twelve = spec(type="relative", anchor="receipt", amount=12, unit="months", nature="objection")
    assert routing.duty_match(twelve, [], "Check the statement", "bgb_556_3") == "rule"
    cited = spec(type="fixed", date="2026-12-10", nature="objection")
    assert routing.duty_match(cited, ["kschg_4"], "Decide", "kschg_4") == "words"
    assert routing.duty_match(spec(nature="objection"), [], "Klage erheben", "kschg_4") == "words"
    assert routing.duty_match(spec(), [], "Pay the rent", "kschg_4") is None
    assert routing.duty_match(spec(nature="objection"), [], "Decide", "kschg_4") is None
    # a deadline the engine doesn't name a duty for: only by its rule
    assert routing.duty_match(spec(nature="objection"), ["other"], "Widerspruch", "other") == "words"
    assert routing.duty_match(spec(nature="objection"), [], "Widerspruch", "other") is None
    assert set(routing.UNSHORTENED) == {"bgb_558b", "kschg_2", "tzbfg_17", "bgb_1944"}


#: A dismissal's objection is the court action when its words or its three weeks say so.
COURT_ACTIONS = [
    (THREE_WEEKS | {"text": "binnen drei Wochen nach Zugang dieses Schreibens"}, "kschg_4"),
    (THREE_WEEKS | {"amount": 21, "unit": "days", "text": "21 Tage"}, "kschg_4"),
    (
        {"type": "fixed", "date": "2026-12-10", "nature": "objection", "text": "Klage bis zum 10.12.2026"},
        "kschg_4",
    ),
    # the works council's objection within a week (§ 3 KSchG), a declaration, an undated one
    (THREE_WEEKS | {"amount": 1, "text": "Einspruch beim Betriebsrat binnen einer Woche"}, None),
    (
        THREE_WEEKS
        | {"amount": 1, "legal_basis": "§ 3 KSchG", "text": "binnen einer Woche; die Klagefrist bleibt"},
        None,
    ),
    (THREE_WEEKS | {"text": "binnen drei Wochen Einspruch beim Betriebsrat"}, None),
    (THREE_WEEKS | {"nature": "declaration", "text": "binnen drei Wochen"}, None),
    ({"type": "none", "nature": "objection", "text": "Klage"}, None),
]


@pytest.mark.parametrize(("fields", "rule"), COURT_ACTIONS)
def test_a_dismissal_s_court_action_follows_the_kschg_whatever_its_words(
    fields: dict[str, Any], rule: str | None
) -> None:
    own = DateSpec.model_validate(fields)
    assert routing.kind_statute("dismissal", own) == rule
    assert routing.kind_statute("landlord_notice", own) is None
