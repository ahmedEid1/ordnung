"""Deadlines the law adds that a letter rarely states, recognised by code from the reading (``ordnung.rules.routing``,
ADR 0010) and computed by the letter rules (``ordnung.rules.letters``): an Änderungskündigung's reservation and court
action (§ 2, § 4 S. 2 KSchG), the end of a fixed-term job (§ 17 TzBfG) and an heir's renunciation (§ 1944 BGB) — and
the delivery day such a deadline counts from when only the reading names it (``deadlines.grounded_delivery_day``)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from ordnung.models import DateSpec, DocumentExtraction
from ordnung.rules import catalog, routing
from ordnung.rules.deadlines import RuleContext, grounded_delivery_day
from ordnung.rules.due import compute_due
from ordnung.rules.letters import ABROAD_NOTE, FIXED_TERM_NOTE

D = date.fromisoformat
BUFFER = 3


def reading(**fields: Any) -> DocumentExtraction:
    base: dict[str, Any] = {"kind": "employment", "title": "Schreiben", "summary": "", "explanation": ""}
    return DocumentExtraction.model_validate(base | fields)


EMPLOYER = {"name": "Muster GmbH", "kind": "employer"}


def _dismissal(
    quote: str, *, title: str = "Kündigung", change: str = "termination_by_provider"
) -> DocumentExtraction:
    return reading(
        title=title,
        sender=EMPLOYER,
        change={"type": change, "effective_date": "2027-01-31", "quote": quote},
    )


# --------------------------------------------------------------------------------------------------
# Änderungskündigung (§ 2 KSchG)
# --------------------------------------------------------------------------------------------------

CHANGE_OF_TERMS = [
    ("Änderungskündigung", "Hiermit kündigen wir das Arbeitsverhältnis zum 31.01.2027."),
    (
        "Kündigung",
        "Wir bieten Ihnen an, das Arbeitsverhältnis zu geänderten Arbeitsbedingungen fortzusetzen.",
    ),
    ("Kündigung", "Ab dem 01.02.2027 gelten neue Arbeitsbedingungen: Arbeitsort Hamburg."),
    ("Kündigung", "Wir kündigen und bieten die Änderung Ihres Arbeitsvertrages zum 01.02.2027 an."),
    (
        "Kündigung",
        "Sie können das Angebot unter dem Vorbehalt annehmen, dass die Änderung sozial gerechtfertigt ist.",
    ),
    ("Notice of termination", "We offer to continue your employment on changed terms from 1 February 2027."),
]


@pytest.mark.parametrize(("title", "quote"), CHANGE_OF_TERMS)
def test_a_dismissal_that_offers_new_terms_is_an_aenderungskuendigung(title: str, quote: str) -> None:
    assert routing.change_of_terms(_dismissal(quote, title=title))


NOT_A_CHANGE_OF_TERMS = [
    "Hiermit kündigen wir das Arbeitsverhältnis fristgerecht zum 31.01.2027.",
    # the employer rules the milder means out: a plain dismissal
    "Eine Weiterbeschäftigung zu geänderten Arbeitsbedingungen ist nicht möglich.",
    "Eine Änderungskündigung kommt als milderes Mittel nicht in Betracht.",
]


@pytest.mark.parametrize("quote", NOT_A_CHANGE_OF_TERMS)
def test_a_plain_dismissal_is_none(quote: str) -> None:
    assert not routing.change_of_terms(_dismissal(quote))


def test_an_aenderungskuendigung_read_as_a_change_of_terms_is_filed_as_a_dismissal() -> None:
    """The model may read the offer as a change of terms: named an Änderungskündigung (or its statute or court
    action), about a job, it is a dismissal all the same — and its end is the change's effective date."""
    named = _dismissal("Änderungskündigung gemäß § 2 KSchG", change="terms_change")
    assert routing.classify_letter(named) == "dismissal"
    assert routing.announced_end(named) == D("2027-01-31")
    # a change of terms that only offers new terms, or one about a flat, stays what the model read
    plain = _dismissal("Ab dem 01.02.2027 gelten neue Arbeitsbedingungen.", change="terms_change")
    assert routing.classify_letter(plain) is None and routing.announced_end(plain) is None
    flat = named.model_copy(update={"kind": "rent_lease", "sender": None})
    assert routing.classify_letter(flat) is None
    denied = _dismissal("Eine Änderungskündigung ist nicht beabsichtigt.", change="terms_change")
    assert routing.classify_letter(denied) is None


def test_an_aenderungskuendigung_brings_the_reservation_and_the_action_against_the_change() -> None:
    plain = [d.rule_id for d in routing.derived_deadlines("dismissal", end=None)]
    assert plain == ["kschg_4", "sgb3_38"]
    action, reservation, register = routing.derived_deadlines("dismissal", end=None, change_of_terms=True)
    assert (action.rule_id, reservation.rule_id, register.rule_id) == ("kschg_4", "kschg_2", "sgb3_38")
    assert action.spec.legal_basis == "§ 4 S. 2 KSchG" and "Änderungsschutzklage" in action.title
    assert reservation.spec.nature == "declaration" and reservation.spec.anchor == "receipt"
    assert "§ 7 KSchG" in action.consequence
    for derived in (action, reservation):
        catalog.get_rule(derived.rule_id)
    # only a dismissal has one
    assert (
        routing.derived_deadlines("landlord_notice", end=None, change_of_terms=True)[0].rule_id == "bgb_574b"
    )


def _reservation_ctx(**fields: Any) -> RuleContext:
    """An Änderungskündigung dated Wed 18 Nov 2026, handed over Thu 19 Nov."""
    base: dict[str, Any] = {
        "today": D("2026-11-25"),
        "document_date": D("2026-11-18"),
        "private_sender": True,
        "sender_kind": "employer",
        "letter_kind": "dismissal",
        "delivery_days": (D("2026-11-19"),),
        "end_date": D("2027-01-31"),
    }
    return RuleContext(**(base | fields))


def _reservation_spec(**fields: Any) -> DateSpec:
    [_, reservation, _] = routing.derived_deadlines("dismissal", end=None, change_of_terms=True)
    return reservation.spec.model_copy(update=fields)


def test_the_reservation_is_due_three_weeks_after_the_dismissal_arrived() -> None:
    receipt = compute_due(_reservation_spec(), _reservation_ctx(), postal_buffer_days=BUFFER)
    assert receipt.due_date == "2026-12-10" and receipt.confidence == "high"
    assert "kschg_2" in receipt.rule_ids and receipt.send_by is not None
    # without the day it arrived, from the letter's date (the earliest), asking for the day
    assumed = compute_due(_reservation_spec(), _reservation_ctx(delivery_days=()), postal_buffer_days=BUFFER)
    assert assumed.due_date == "2026-12-09" and assumed.confidence == "low"
    # a last day on a holiday at the employer's seat moves on (§ 193 BGB): 25 Dec → Mon 28 Dec
    holiday = _reservation_ctx(delivery_days=(D("2026-12-04"),), document_date=D("2026-12-03"), region="NW")
    assert compute_due(_reservation_spec(), holiday, postal_buffer_days=BUFFER).due_date == "2026-12-28"


def test_the_reservation_is_due_by_the_end_of_a_shorter_notice_period() -> None:
    """ "Innerhalb der Kündigungsfrist, jedoch innerhalb von drei Wochen" (§ 2 S. 2 KSchG): a notice period that
    ends first ends the reservation's time too."""
    short = compute_due(
        _reservation_spec(), _reservation_ctx(end_date=D("2026-12-04")), postal_buffer_days=BUFFER
    )
    assert short.due_date == "2026-12-04"
    assert any("notice period ends earlier" in step.label for step in short.steps)
    # an end the letter doesn't write is only as sure as the reading
    unwritten = _reservation_ctx(end_date=D("2026-12-04"), end_date_grounding="none")
    assert compute_due(_reservation_spec(), unwritten, postal_buffer_days=BUFFER).confidence == "low"


def test_a_reservation_to_a_dismissal_without_notice_period_is_due_at_once() -> None:
    receipt = compute_due(
        _reservation_spec(), _reservation_ctx(ends_on_arrival=True), postal_buffer_days=BUFFER
    )
    assert receipt.due_date == "2026-11-19" and receipt.confidence == "medium"
    assert any("unverzüglich" in warning for warning in receipt.warnings)


def test_the_employer_s_own_date_never_moves_the_reservation() -> None:
    """An employer can't shorten the three weeks (an earlier date is noted, the law's shown); a later date than the
    law's is a soft failure, the law's (earlier) date kept."""

    def fixed(day: str) -> DateSpec:
        return DateSpec(
            type="fixed", date=day, nature="declaration", legal_basis="§ 2 KSchG", text="Vorbehalt"
        )

    earlier = compute_due(fixed("2026-11-30"), _reservation_ctx(), postal_buffer_days=BUFFER)
    assert earlier.due_date == "2026-12-10" and earlier.confidence == "high"
    assert any("can't shorten" in warning for warning in earlier.warnings)
    later = compute_due(fixed("2026-12-20"), _reservation_ctx(), postal_buffer_days=BUFFER)
    assert later.due_date == "2026-12-10" and later.confidence == "medium"


def test_a_reservation_without_any_start_has_no_date() -> None:
    receipt = compute_due(_reservation_spec(), _reservation_ctx(document_date=None, delivery_days=()))
    assert receipt.due_date is None


ROUTED = [
    # the reservation: its statute, or "Vorbehalt" in a dismissal
    (DateSpec(type="relative", nature="declaration", legal_basis="§ 2 S. 2 KSchG"), "other", "kschg_2"),
    (DateSpec(type="relative", nature="declaration", text="Annahme unter Vorbehalt"), "dismissal", "kschg_2"),
    (DateSpec(type="relative", nature="declaration", text="Annahme unter Vorbehalt"), "other", None),
    # the court action against the change is § 4 KSchG's, never the reservation
    (DateSpec(type="relative", nature="objection", legal_basis="§ 4 S. 2 KSchG"), "dismissal", None),
    (DateSpec(type="relative", nature="declaration", legal_basis="§ 4 S. 2 KSchG"), "other", None),
    # the fixed term's court action, by its statute or name
    (DateSpec(type="relative", nature="objection", legal_basis="§ 17 TzBfG"), "employment", "tzbfg_17"),
    (DateSpec(type="relative", nature="objection", text="Entfristungsklage"), "employment", "tzbfg_17"),
    (DateSpec(type="relative", nature="payment", legal_basis="§ 17 TzBfG"), "employment", None),
    # the renunciation
    (DateSpec(type="relative", nature="declaration", legal_basis="§ 1944 BGB"), "other", "bgb_1944"),
    (
        DateSpec(type="relative", nature="declaration", text="Ausschlagungsfrist sechs Wochen"),
        "other",
        "bgb_1944",
    ),
    (DateSpec(type="relative", nature="appointment", text="Ausschlagung"), "other", None),
]


@pytest.mark.parametrize(("spec", "letter", "rule"), ROUTED)
def test_a_letter_s_own_date_follows_the_rule_it_names(spec: DateSpec, letter: str, rule: str | None) -> None:
    assert routing.special_rule(spec, letter, authority=False) == rule


def test_a_letter_s_own_reservation_date_stands_in_for_the_law_s() -> None:
    """Routed to the letter rule, the letter's own date was computed under it: the law's to-do would repeat it."""
    own = DateSpec(
        type="relative", anchor="receipt", amount=3, unit="weeks", nature="declaration", text="Vorbehalt"
    )
    assert routing.computed_under(own, ["kschg_2"], "kschg_2")
    assert routing.computed_under(own.model_copy(update={"type": "fixed"}), ["kschg_2"], "kschg_2")
    assert not routing.computed_under(own, ["kschg_4"], "kschg_2")


# --------------------------------------------------------------------------------------------------
# The end of a fixed-term job (§ 17 TzBfG)
# --------------------------------------------------------------------------------------------------


def _fixed_term(sentence: str, **fields: Any) -> DocumentExtraction:
    base: dict[str, Any] = {
        "sender": EMPLOYER,
        "change": {"type": "other", "effective_date": "2027-03-31", "quote": sentence},
    }
    return reading(**(base | fields))


FIXED_TERM_ENDS = [
    "Ihr befristeter Arbeitsvertrag endet am 31.03.2027.",
    "Die Befristung Ihres Arbeitsverhältnisses läuft am 31.03.2027 ab.",
    "Ihr Arbeitsvertrag läuft am 31.03.2027 aus und wird nicht verlängert.",
    "Nichtverlängerungsmitteilung: Ihr Vertrag endet zum 31.03.2027.",
    "Your fixed-term contract ends on 31 March 2027 and will not be renewed.",
    "Ihr befristeter Arbeitsvertrag endet am 31.03.2027, ohne dass es einer Kündigung bedarf.",
]


@pytest.mark.parametrize("sentence", FIXED_TERM_ENDS)
def test_a_fixed_term_job_s_end_is_found(sentence: str) -> None:
    assert routing.fixed_term_end(_fixed_term(sentence)) == D("2027-03-31")


def test_the_earlier_of_two_ends_read_counts() -> None:
    """A contract end and a change's effective date that differ: the earlier, as a later end gives a later date."""
    contract = {"name": "Arbeitsvertrag", "category": "employment", "end_date": "2027-03-15"}
    assert routing.fixed_term_end(_fixed_term(FIXED_TERM_ENDS[0], contract=contract)) == D("2027-03-15")
    only_contract = _fixed_term(
        FIXED_TERM_ENDS[0], contract=contract, change=None, summary=FIXED_TERM_ENDS[0]
    )
    assert routing.fixed_term_end(only_contract) == D("2027-03-15")
    # a price change's date is no end
    price = {"type": "price_increase", "effective_date": "2027-01-01", "quote": FIXED_TERM_ENDS[0]}
    assert routing.fixed_term_end(_fixed_term(FIXED_TERM_ENDS[0], change=price)) is None


NOT_A_FIXED_TERM_END = [
    # no fixed term: a plain end, or the probation
    ("Ihr Arbeitsverhältnis endet am 31.03.2027.", {}),
    ("Ihre Probezeit läuft am 31.03.2027 aus; Ihr Vertrag wird damit nicht beendet.", {}),
    # the job goes on
    ("Wir verlängern Ihren befristeten Arbeitsvertrag bis zum 31.03.2028.", {}),
    ("Ihr befristeter Vertrag wird ab dem 01.04.2027 unbefristet fortgesetzt.", {}),
    # notice given: a dismissal, whose action runs from its arrival (§ 4 KSchG)
    ("Hiermit kündigen wir Ihr befristetes Arbeitsverhältnis fristgerecht zum 31.03.2027.", {}),
    # not a job, or no end read
    ("Ihr befristeter Mietvertrag endet am 31.03.2027.", {"kind": "rent_lease", "sender": None}),
    ("Ihr befristeter Arbeitsvertrag endet bald.", {"change": None}),
]


@pytest.mark.parametrize(("sentence", "fields"), NOT_A_FIXED_TERM_END)
def test_no_fixed_term_end_where_the_letter_gives_none(sentence: str, fields: dict[str, Any]) -> None:
    extraction = _fixed_term(sentence, **({"summary": sentence} | fields))
    assert routing.fixed_term_end(extraction) is None


def test_a_fixed_term_s_end_brings_three_weeks_to_challenge_it() -> None:
    [claim] = routing.derived_deadlines("employment", end=None, fixed_term=D("2027-03-31"))
    assert claim.rule_id == "tzbfg_17" and claim.spec.anchor == "explicit_date"
    assert claim.spec.anchor_date == "2027-03-31" and "31 Mar 2027" in claim.action
    catalog.get_rule(claim.rule_id)
    # next to a dismissal's own deadlines
    kinds = [d.rule_id for d in routing.derived_deadlines("dismissal", end=None, fixed_term=D("2027-03-31"))]
    assert kinds == ["kschg_4", "sgb3_38", "tzbfg_17"]


def _claim(end: str = "2027-03-31") -> DateSpec:
    [claim] = routing.derived_deadlines("employment", end=None, fixed_term=D(end))
    return claim.spec


def _job(**fields: Any) -> RuleContext:
    base: dict[str, Any] = {
        "today": D("2026-11-25"),
        "document_date": D("2026-11-18"),
        "private_sender": True,
        "sender_kind": "employer",
        "printed_days": frozenset({D("2026-11-18"), D("2027-03-31")}),
    }
    return RuleContext(**(base | fields))


def test_the_claim_is_due_three_weeks_after_the_agreed_end() -> None:
    receipt = compute_due(_claim(), _job(), postal_buffer_days=BUFFER)
    # Wed 31 Mar 2027 → Wed 21 Apr 2027; a court action: never high
    assert receipt.due_date == "2027-04-21" and receipt.confidence == "medium"
    assert "tzbfg_17" in receipt.rule_ids and FIXED_TERM_NOTE in receipt.warnings
    assert receipt.send_by is not None


def test_the_claim_moves_off_a_holiday_both_laender_share() -> None:
    """Filed at the labour court of the employer's seat or the place of work (§ 48 Abs. 1a ArbGG): a holiday moves
    the end only where both have it, as for § 4 KSchG. Fri 7 May 2027 + 3 weeks = Fri 28 May; Thu 6 May + 3 weeks =
    Thu 27 May; Corpus Christi (Thu 27 May 2027) holds in NW and BY, not in BE."""
    joint = _job(region="NW", recipient_region="BY", printed_days=frozenset({D("2027-05-06")}))
    assert compute_due(_claim("2027-05-06"), joint, postal_buffer_days=BUFFER).due_date == "2027-05-28"
    split = _job(region="NW", recipient_region="BE", printed_days=frozenset({D("2027-05-06")}))
    receipt = compute_due(_claim("2027-05-06"), split, postal_buffer_days=BUFFER)
    assert receipt.due_date == "2027-05-27"
    assert any("public holiday in" in warning for warning in receipt.warnings)


def test_an_end_the_letter_doesn_t_write_is_please_check() -> None:
    unwritten = compute_due(_claim(), _job(printed_days=frozenset()), postal_buffer_days=BUFFER)
    assert unwritten.due_date == "2027-04-21" and unwritten.confidence == "low"
    assert "termination_end" in unwritten.rule_ids
    # the end a termination announces, written in its sentence, counts like a printed one
    announced = _job(printed_days=frozenset(), end_date=D("2027-03-31"), end_date_grounding="quote")
    assert "termination_end" not in compute_due(_claim(), announced).rule_ids


def test_a_claim_without_an_end_has_no_date() -> None:
    own = DateSpec(
        type="relative",
        anchor="receipt",
        amount=3,
        unit="weeks",
        nature="objection",
        text="Entfristungsklage",
    )
    receipt = compute_due(own, _job())
    assert receipt.due_date is None
    # … unless the termination's end is known
    assert compute_due(own, _job(end_date=D("2027-03-31"))).due_date == "2027-04-21"


def test_a_letter_s_own_later_claim_date_keeps_the_law_s() -> None:
    later = DateSpec(
        type="fixed",
        date="2027-04-30",
        nature="objection",
        legal_basis="§ 17 TzBfG",
        text="Entfristungsklage",
    )
    receipt = compute_due(later, _job(end_date=D("2027-03-31")), postal_buffer_days=BUFFER)
    assert receipt.due_date == "2027-04-21" and receipt.confidence == "low"


# --------------------------------------------------------------------------------------------------
# Renouncing an inheritance (§ 1944 BGB)
# --------------------------------------------------------------------------------------------------

PROBATE_COURT = {"name": "Amtsgericht Musterstadt – Nachlassgericht –", "kind": "authority"}


def _probate(summary: str, **fields: Any) -> DocumentExtraction:
    return reading(**({"kind": "authority_letter", "sender": PROBATE_COURT, "summary": summary} | fields))


HEIRS = [
    "Eröffnung einer Verfügung von Todes wegen: Sie sind als Miterbe berufen.",
    "Testamentseröffnung in der Nachlasssache Erika Muster.",
    "Sie kommen als gesetzliche Erbin in Betracht. Die Ausschlagung ist binnen sechs Wochen möglich.",
    "Probate notice: you are an heir to the estate.",
]


@pytest.mark.parametrize("summary", HEIRS)
def test_a_probate_court_s_letter_to_an_heir_is_recognised(summary: str) -> None:
    assert routing.probate_heir(_probate(summary))


def test_a_probate_court_named_only_in_the_reading_counts() -> None:
    court = {"name": "Amtsgericht Musterstadt", "kind": "authority"}
    assert routing.probate_heir(_probate("Nachlasssache Muster: Sie sind Erbe.", sender=court))


NO_HEIR = [
    # no court: a notary, a bank, no sender
    _probate("Sie sind als Erbe berufen.", sender={"name": "Notar Dr. Kurz", "kind": "company"}),
    _probate("Sie sind als Erbe berufen.", sender=None),
    # a court, but not about an inheritance: another court, or nothing about an heir
    _probate("Sie sind als Erbe berufen.", sender={"name": "Amtsgericht Musterstadt", "kind": "authority"}),
    _probate("Bitte reichen Sie die Unterlagen zur Nachlasspflegschaft ein."),
]


@pytest.mark.parametrize("extraction", NO_HEIR)
def test_no_renunciation_without_a_probate_court_and_an_inheritance(extraction: DocumentExtraction) -> None:
    assert not routing.probate_heir(extraction)


def test_a_probate_letter_brings_the_renunciation_deadline() -> None:
    [renounce] = routing.derived_deadlines("authority_letter", end=None, probate=True)
    assert renounce.rule_id == "bgb_1944" and renounce.spec.anchor == "receipt"
    assert (renounce.spec.amount, renounce.spec.unit, renounce.spec.nature) == (6, "weeks", "declaration")
    assert "§ 1943 BGB" in renounce.consequence and "§ 1945 BGB" in renounce.action
    catalog.get_rule(renounce.rule_id)


def _heir(**fields: Any) -> RuleContext:
    base: dict[str, Any] = {
        "today": D("2026-11-25"),
        "document_date": D("2026-11-18"),
        "court": True,
        "delivery_scope": "vwvfg",
    }
    return RuleContext(**(base | fields))


def _renounce() -> DateSpec:
    return routing.derived_deadlines("other", end=None, probate=True)[0].spec


def test_the_renunciation_is_due_six_weeks_after_the_letter_arrived() -> None:
    # from the letter's date until the day it arrived is known (Wed 18 Nov + 6 weeks = Wed 30 Dec)
    assumed = compute_due(_renounce(), _heir(), postal_buffer_days=BUFFER)
    assert assumed.due_date == "2026-12-30" and assumed.confidence == "low"
    assert ABROAD_NOTE in assumed.warnings and "bgb_1944" in assumed.rule_ids
    # from the day the letter states: Fri 20 Nov + 6 weeks = Fri 1 Jan (New Year) → Mon 4 Jan 2027 (§ 193 BGB)
    stated = compute_due(_renounce(), _heir(delivery_days=(D("2026-11-20"),)), postal_buffer_days=BUFFER)
    assert stated.due_date == "2027-01-04" and stated.confidence == "medium"  # a court's letter: never high
    # counted by the BGB, not the ZPO
    assert any(step.citation == "§ 187 Abs. 1 BGB" for step in stated.steps)
    regional = _heir(delivery_days=(D("2026-11-20"),), region="BY")
    assert compute_due(_renounce(), regional, postal_buffer_days=BUFFER).due_date == "2027-01-04"


def test_an_heir_who_lives_abroad_has_six_months() -> None:
    receipt = compute_due(_renounce(), _heir(country="AT"), postal_buffer_days=BUFFER)
    assert receipt.due_date == "2027-05-18"
    assert ABROAD_NOTE not in receipt.warnings


def test_a_letter_that_gives_six_months_keeps_six_weeks_but_please_check() -> None:
    """The letter's six months apply when the deceased lived only abroad — or the reading may have misread it:
    the six weeks are kept, the earlier date, as "please check"."""
    six_months = _renounce().model_copy(update={"amount": 6, "unit": "months"})
    receipt = compute_due(six_months, _heir(delivery_days=(D("2026-11-20"),)), postal_buffer_days=BUFFER)
    assert receipt.due_date == "2027-01-04" and receipt.confidence == "low"  # the court's note and this one
    assert any("The letter gives six months" in warning for warning in receipt.warnings)


def test_a_renunciation_without_any_start_has_no_date() -> None:
    assert compute_due(_renounce(), _heir(document_date=None)).due_date is None


# --------------------------------------------------------------------------------------------------
# A delivery day only the reading names
# --------------------------------------------------------------------------------------------------


def _letter(**fields: Any) -> RuleContext:
    """A letter dated Wed 18 Nov 2026 that prints Fri 20 Nov."""
    base: dict[str, Any] = {
        "today": D("2026-11-25"),
        "document_date": D("2026-11-18"),
        "printed_days": frozenset({D("2026-11-18"), D("2026-11-20")}),
    }
    return RuleContext(**(base | fields))


GROUNDED = [
    # written on the letter, in the span, the only one named
    ((D("2026-11-20"),), {}, D("2026-11-20")),
    # on the letter's date
    ((D("2026-11-18"),), {}, D("2026-11-18")),
    # not written on the letter: the model's alone
    ((D("2026-11-21"),), {}, None),
    # before the letter's date, or too long after it
    ((D("2026-11-17"),), {"printed_days": frozenset({D("2026-11-17")})}, None),
    ((D("2026-12-03"),), {"printed_days": frozenset({D("2026-12-03")})}, None),
    # two days named: none settled
    ((D("2026-11-18"), D("2026-11-20")), {}, None),
    # code found two days of its own: the one the reading names among them
    ((D("2026-11-20"),), {"delivery_days": (D("2026-11-19"), D("2026-11-20"))}, D("2026-11-20")),
    # … but never another one
    ((D("2026-11-20"),), {"delivery_days": (D("2026-11-19"), D("2026-11-21"))}, None),
    # no letter's date to measure it by
    ((D("2026-11-20"),), {"document_date": None}, None),
    # a letter dated on the calendar's last day (a misread "9999"): no day past it, and no error
    ((date.max,), {"document_date": date.max, "printed_days": frozenset({date.max})}, date.max),
    ((D("2026-11-20"),), {"document_date": date.max}, None),
]


@pytest.mark.parametrize(("read", "fields", "day"), GROUNDED)
def test_a_delivery_day_the_reading_names_counts_only_when_grounded(
    read: tuple[date, ...], fields: dict[str, Any], day: date | None
) -> None:
    assert grounded_delivery_day(read, _letter(**fields)) == day
