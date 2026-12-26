"""Deadlines the law adds that a letter rarely states, recognised by code from the reading (``ordnung.rules.routing``,
ADR 0010) and computed by the letter rules (``ordnung.rules.letters``): an Änderungskündigung's reservation and court
action (§ 2, § 4 S. 2 KSchG), the end of a fixed-term job (§ 17 TzBfG) and an heir's renunciation (§ 1944 BGB) — and
the delivery day such a deadline counts from when only the reading names it (``deadlines.grounded_delivery_day``)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from ordnung.models import DateSpec, DocumentExtraction, ExtractedChange
from ordnung.rules import catalog, routing
from ordnung.rules.deadlines import RuleContext, grounded_delivery_day
from ordnung.rules.due import compute_due
from ordnung.rules.letters import ABROAD_NOTE, FIXED_TERM_NOTE, LEARNED_EARLIER_NOTE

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
    action), about a job, it is a dismissal all the same — and its end is the day before the new terms apply (the
    change's effective date), or that date when the letter writes it as the end."""
    named = _dismissal("Änderungskündigung gemäß § 2 KSchG zum 31.01.2027", change="terms_change")
    assert routing.classify_letter(named) == "dismissal"
    assert routing.announced_end(named) == D("2027-01-31")
    starts = _dismissal(
        "Änderungskündigung: ab dem 01.02.2027 gelten neue Arbeitsbedingungen.", change="terms_change"
    )
    starts = starts.model_copy(
        update={"change": starts.change.model_copy(update={"effective_date": "2027-02-01"})}
    )
    assert routing.announced_end(starts) == D("2027-01-31")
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


def test_a_reservation_whose_notice_period_end_isn_t_read_is_please_check() -> None:
    """Without the end of the notice period ("fristgerecht zum nächstmöglichen Zeitpunkt"), three weeks after the
    arrival are shown — but a shorter notice period (a collective agreement's) would end the reservation's time
    first: the date may be late, so please check, never high."""
    receipt = compute_due(_reservation_spec(), _reservation_ctx(end_date=None), postal_buffer_days=BUFFER)
    assert receipt.due_date == "2026-12-10" and receipt.confidence == "medium"
    assert any("couldn't read when it ends" in warning for warning in receipt.warnings)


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
    (DateSpec(type="relative", nature="appointment", text="Ausschlagung"), "other", None),
    # the renunciation's words, but no court and no statute: a bank's or a creditor's request date
    (
        DateSpec(type="fixed", date="2026-12-15", nature="declaration", text="Ihre Ausschlagungserklärung"),
        "other",
        None,
    ),
    # "Vorbehalt" in a dismissal that isn't the reservation to new terms
    (
        DateSpec(
            type="fixed",
            date="2026-12-07",
            nature="declaration",
            text="Die Auszahlung der Abfindung steht unter dem Vorbehalt, dass Sie uns den Erhalt bestätigen.",
        ),
        "dismissal",
        None,
    ),
    (
        DateSpec(
            type="relative",
            nature="declaration",
            text="Vorbehalt, dass die Änderung sozial gerechtfertigt ist",
        ),
        "dismissal",
        "kschg_2",
    ),
]


@pytest.mark.parametrize(("spec", "letter", "rule"), ROUTED)
def test_a_letter_s_own_date_follows_the_rule_it_names(spec: DateSpec, letter: str, rule: str | None) -> None:
    assert routing.special_rule(spec, letter, authority=False) == rule


def test_a_renunciation_is_routed_by_its_words_only_in_a_court_s_letter() -> None:
    """A probate court's "Ausschlagungsfrist sechs Wochen" is § 1944 BGB's; a bank asking for the renunciation by its
    own date sets no such period — counted under the law, its earlier date would be replaced by one weeks later."""
    words = DateSpec(type="relative", nature="declaration", text="Ausschlagungsfrist sechs Wochen")
    assert routing.special_rule(words, "other", authority=True, court=True) == "bgb_1944"
    assert routing.special_rule(words, "other", authority=False) is None
    cited = DateSpec(type="fixed", date="2026-12-15", nature="declaration", legal_basis="§ 1944 BGB")
    assert routing.special_rule(cited, "other", authority=False) == "bgb_1944"
    assert routing.cites_statute("bgb_1944", cited) and not routing.cites_statute("bgb_1944", words)
    assert routing.cites_statute("sgb3_38", words)  # a rule without a statute to cite


def test_a_law_s_date_routed_by_words_alone_over_an_earlier_letter_date_is_please_check() -> None:
    """A court's fixed date routed to § 1944 BGB by its words alone: the law's later date is shown, but the letter's
    earlier one may be for another step — please check, never high."""
    words = DateSpec(type="fixed", date="2026-12-15", nature="declaration", text="Erklärung zur Ausschlagung")
    by_will = _heir(delivery_days=(D("2026-11-20"),), heir_by_will=True)
    receipt = compute_due(words, by_will, postal_buffer_days=BUFFER)
    assert receipt.due_date == "2027-01-04" and receipt.confidence == "low"  # the court's note and this one
    assert any("by its words" in warning for warning in receipt.warnings)
    cited = words.model_copy(update={"legal_basis": "§ 1944 BGB"})
    assert not any(
        "by its words" in w for w in compute_due(cited, by_will, postal_buffer_days=BUFFER).warnings
    )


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


def test_the_end_of_a_job_is_the_day_before_the_first_day_without_it() -> None:
    """A change's effective date is the first day the new situation applies ("Ab dem 01.04.2027 besteht kein
    Arbeitsverhältnis mehr"): the job ends the day before, and the three weeks run from that end (§ 17 TzBfG) — a
    day late from the effective date. An end the quote writes as one ("endet mit Ablauf des 31.03.2027") is kept."""
    after = "Ab dem 01.04.2027 besteht kein befristetes Arbeitsverhältnis mehr; es wird nicht verlängert."
    change = {"type": "other", "effective_date": "2027-04-01", "quote": after}
    assert routing.fixed_term_end(_fixed_term(after, change=change)) == D("2027-03-31")
    both = "Ihr befristeter Arbeitsvertrag endet mit Ablauf des 01.04.2027 und wird nicht verlängert."
    change = {"type": "other", "effective_date": "2027-04-01", "quote": both}
    assert routing.fixed_term_end(_fixed_term(both, change=change)) == D("2027-04-01")
    # a termination's effective date is its end
    ended = routing.change_end(ExtractedChange(type="termination_by_provider", effective_date="2027-04-01"))
    assert ended == D("2027-04-01")
    assert routing.change_end(ExtractedChange(type="other")) is None


def test_the_claim_s_end_is_written_where_the_first_day_without_the_job_is() -> None:
    """The end the reading gives may be the day before the effective date the letter writes: that is written too."""
    receipt = compute_due(
        _claim(), _job(printed_days=frozenset({D("2027-04-01")})), postal_buffer_days=BUFFER
    )
    assert receipt.due_date == "2027-04-21" and receipt.confidence == "medium"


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


def test_naming_the_court_action_doesnt_extend_the_job() -> None:
    letter = _fixed_term(FIXED_TERM_ENDS[0])
    named = letter.model_copy(update={"summary": "You have three weeks for an Entfristungsklage."})
    assert routing.fixed_term_end(named) == D("2027-03-31")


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
    """An heir under a will the probate court announces: the six weeks don't start before its letter (§ 1944 Abs. 2
    S. 2 BGB), so they run from its arrival."""
    # from the letter's date until the day it arrived is known (Wed 18 Nov + 6 weeks = Wed 30 Dec)
    assumed = compute_due(_renounce(), _heir(heir_by_will=True), postal_buffer_days=BUFFER)
    assert assumed.due_date == "2026-12-30" and assumed.confidence == "low"
    assert ABROAD_NOTE in assumed.warnings and "bgb_1944" in assumed.rule_ids
    # from the day the letter states: Fri 20 Nov + 6 weeks = Fri 1 Jan (New Year) → Mon 4 Jan 2027 (§ 193 BGB)
    by_will = _heir(delivery_days=(D("2026-11-20"),), heir_by_will=True)
    stated = compute_due(_renounce(), by_will, postal_buffer_days=BUFFER)
    assert stated.due_date == "2027-01-04" and stated.confidence == "medium"  # a court's letter: never high
    assert stated.steps[0].label == "Delivery on Fri 20 Nov 2026 (as stated on the letter)"
    assert stated.steps[1].label.startswith("The probate court announced the will in its letter")
    assert LEARNED_EARLIER_NOTE not in stated.warnings
    # counted by the BGB, not the ZPO
    assert any(step.citation == "§ 187 Abs. 1 BGB" for step in stated.steps)
    regional = replace(by_will, region="BY")
    assert compute_due(_renounce(), regional, postal_buffer_days=BUFFER).due_date == "2027-01-04"


def test_a_statutory_heir_may_have_learned_of_the_inheritance_before_the_court_s_letter() -> None:
    """A statutory heir's six weeks run from when they learned of the death and that they are heir (§ 1944 Abs. 2
    S. 1 BGB) — a child often knows that weeks before the probate court writes. The date from the court's letter
    may then be later than the law's: shown, but low, with a note that says so; the receipt never says they learned
    of it from the letter."""
    receipt = compute_due(_renounce(), _heir(delivery_days=(D("2026-11-20"),)), postal_buffer_days=BUFFER)
    assert receipt.due_date == "2027-01-04" and receipt.confidence == "low"
    assert LEARNED_EARLIER_NOTE in receipt.warnings
    assert [step.label for step in receipt.steps[:2]] == [
        "Delivery on Fri 20 Nov 2026 (as stated on the letter)",
        "Counted from the probate court's letter, which arrived on Fri 20 Nov 2026",
    ]
    assert not any("You learned of the inheritance" in step.label for step in receipt.steps)


@pytest.mark.parametrize(
    ("summary", "by_will"),
    [
        ("Testamentseröffnung: Das Testament der Erblasserin wurde am 10.11.2026 eröffnet.", True),
        ("Eröffnung der Verfügung von Todes wegen vom 01.03.2020; Sie sind als Erbin eingesetzt.", True),
        ("Sie sind aufgrund eines Erbvertrags Erbe.", True),
        ("Ein Testament liegt nicht vor; Sie kommen als gesetzliche Erbin (Tochter) in Betracht.", False),
        ("Sie kommen als gesetzlicher Erbe in Betracht.", False),
        ("You will receive the court's letter; you are a statutory heir.", False),
    ],
)
def test_an_heir_under_a_will_is_told_so_by_the_reading(summary: str, by_will: bool) -> None:
    extraction = reading(sender={"name": "Amtsgericht Musterstadt – Nachlassgericht –", "kind": "authority"},
                         summary=summary)  # fmt: skip
    assert routing.heir_by_will(extraction) is by_will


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
    """A letter dated Wed 18 Nov 2026 that writes Wed 18 and Fri 20 Nov beside a word for delivering it."""
    base: dict[str, Any] = {
        "today": D("2026-11-25"),
        "document_date": D("2026-11-18"),
        "delivery_word_days": frozenset({D("2026-11-18"), D("2026-11-20")}),
    }
    return RuleContext(**(base | fields))


GROUNDED = [
    # written on the letter beside a delivery word, in the span, the only one named
    ((D("2026-11-20"),), {}, D("2026-11-20")),
    # on the letter's date
    ((D("2026-11-18"),), {}, D("2026-11-18")),
    # not written on the letter: the model's alone
    ((D("2026-11-21"),), {}, None),
    # written, but not beside a word for delivering it (an appointment, a due day, papers sent later)
    ((D("2026-11-21"),), {"printed_days": frozenset({D("2026-11-21")})}, None),
    # before the letter's date, or too long after it
    ((D("2026-11-17"),), {"delivery_word_days": frozenset({D("2026-11-17")})}, None),
    ((D("2026-12-03"),), {"delivery_word_days": frozenset({D("2026-12-03")})}, None),
    # two days named: none settled
    ((D("2026-11-18"), D("2026-11-20")), {}, None),
    # code found two days of its own: the one the reading names among them
    ((D("2026-11-20"),), {"delivery_days": (D("2026-11-19"), D("2026-11-20"))}, D("2026-11-20")),
    # … but never another one
    ((D("2026-11-20"),), {"delivery_days": (D("2026-11-19"), D("2026-11-21"))}, None),
    # no letter's date to measure it by
    ((D("2026-11-20"),), {"document_date": None}, None),
    # a letter dated on the calendar's last day (a misread "9999"): no day past it, and no error
    ((date.max,), {"document_date": date.max, "delivery_word_days": frozenset({date.max})}, date.max),
    ((D("2026-11-20"),), {"document_date": date.max}, None),
]


@pytest.mark.parametrize(("read", "fields", "day"), GROUNDED)
def test_a_delivery_day_the_reading_names_counts_only_when_grounded(
    read: tuple[date, ...], fields: dict[str, Any], day: date | None
) -> None:
    assert grounded_delivery_day(read, _letter(**fields)) == day
