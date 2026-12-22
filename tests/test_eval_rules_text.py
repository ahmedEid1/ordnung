"""The benchmark's rules-text prompt (``evals/prompts/rules_text.md``) tells the baseline the rules the engine applies.

The *LLM + rules text* condition must not lose by being told less than Ordnung's code knows. These tests tie the
prompt to the engine's own data: every statute the engine recognises in a letter's period, every deadline the law
adds or a letter rule computes, the Länder's delivery days, the regional holidays — and they recompute the prompt's
worked examples with the engine, so a rule changed in code fails here until the prompt says it too.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date, datetime, timedelta

import pytest
from evals.conditions import RULES_PROMPT, load_prompt

from ordnung.models import ContractTerms, DateSpec
from ordnung.rules import catalog, routing
from ordnung.rules.calendar_de import (
    REGION_NAMES,
    holiday_name,
    is_business_day,
    is_holiday,
    next_business_day,
)
from ordnung.rules.consumer import withdrawal_end
from ordnung.rules.contracts import ContractComputation, compute_contract, price_increase_window
from ordnung.rules.deadlines import _STATUTES, RuleContext
from ordnung.rules.delivery import (
    FOUR_DAY_RULE_FROM,
    MAY_COUNT_THREE_DAYS,
    VWVFG_FOUR_DAY_FROM,
    resolve_delivery,
)
from ordnung.rules.due import compute_due
from ordnung.rules.employment import registration_deadline
from ordnung.rules.explain import fmt_date
from ordnung.rules.periods import latest_receipt_for
from ordnung.rules.tenancy import consent_period, notice_objection_deadline

D = date.fromisoformat
#: The law names a citation in the prompt may end with (a citation must reach its own law before another's).
LAWS = (
    "BGB|ZPO|ArbGG|KSchG|TzBfG|SGB III|SGB X|SGB V|AO|VwVfG|HVwVfG|VwVfGBbg|VwGO|SGG|FGO|OWiG|StPO|VVG|TKG|EnWG|"
    "StromGVV|VwZG|EStG"
)
#: The prompt's name for each regional holiday (the calendar's German name).
HOLIDAY_LABELS = {
    "Heilige Drei Könige": "6 Jan",
    "Frauentag": "8 Mar",
    "Fronleichnam": "Corpus Christi",
    "Mariä Himmelfahrt": "15 Aug",
    "Weltkindertag": "20 Sep",
    "Reformationstag": "31 Oct",
    "Allerheiligen": "1 Nov",
    "Buß- und Bettag": "Buß- und Bettag",
}


@pytest.fixture(scope="module")
def prompt() -> str:
    """The prompt's text with every run of whitespace made one space (its lines are wrapped anywhere)."""
    return " ".join(load_prompt(RULES_PROMPT)[1].split())


def cites(text: str, paragraph: str, law: str) -> bool:
    """Whether ``text`` cites § ``paragraph`` of ``law`` ("§ 700 Abs. 1, § 339 Abs. 1 ZPO" cites both of the ZPO)."""
    other = rf"(?:(?!\b(?:{LAWS})\b)[^;()])"  # any character but a bracket, a semicolon or another law's name
    return re.search(rf"§\s*{re.escape(paragraph)}\b{other}{{0,30}}?\b{re.escape(law)}\b", text) is not None


def first_citation(rule_id: str) -> tuple[str, str]:
    """The paragraph and law of a catalog rule's first citation ("§ 692 Abs. 1 Nr. 3 ZPO" → 692, ZPO)."""
    first = catalog.citation(rule_id).split(";")[0].strip()
    paragraph = re.match(r"§§?\s*(\d+[a-z]?)", first)
    law = re.search(r"((?:SGB )?[A-Za-z]+)$", first)
    assert paragraph and law, first
    return paragraph.group(1), law.group(1)


def test_the_citation_check_keeps_each_law_to_its_own_paragraphs() -> None:
    assert cites("(§ 700 Abs. 1, § 339 Abs. 1 ZPO)", "700", "ZPO")
    assert cites("§§ 355, 356 BGB", "355", "BGB")
    assert not cites("§ 692 Abs. 1 Nr. 3 ZPO, § 46a ArbGG", "692", "ArbGG")
    assert not cites("§ 2 (see below) KSchG", "2", "KSchG")
    assert first_citation("sgb3_38") == ("38", "SGB III")


def test_the_prompt_is_a_newer_version_than_the_engine_s_last_check() -> None:
    version, body = load_prompt(RULES_PROMPT)
    assert int(version) >= 2
    stated = re.search(r"law as in force in (\w+) (\d{4})", body)
    assert stated is not None
    month = datetime.strptime(f"1 {stated.group(1)} {stated.group(2)}", "%d %B %Y").date()
    assert month >= D(catalog.LAST_CHECKED).replace(day=1)


@pytest.mark.parametrize(("pattern", "rule_id"), [(pattern, rule_id) for pattern, rule_id, _ in _STATUTES])
def test_the_prompt_names_every_statute_the_engine_recognises(
    prompt: str, pattern: re.Pattern[str], rule_id: str
) -> None:
    assert pattern.search(prompt), f"{rule_id}: {pattern.pattern}"


def _law_added_rules() -> list[str]:
    derived = {
        value.rule_id for value in vars(routing).values() if isinstance(value, routing.DerivedDeadline)
    }
    return sorted(derived | set(routing.LETTER_RULES))


@pytest.mark.parametrize("rule_id", _law_added_rules())
def test_the_prompt_names_every_deadline_the_law_adds_and_every_letter_rule(
    prompt: str, rule_id: str
) -> None:
    paragraph, law = first_citation(rule_id)
    assert cites(prompt, paragraph, law), f"{rule_id}: § {paragraph} {law}"


def test_the_prompt_names_each_land_s_delivery_day(prompt: str) -> None:
    listed = re.search(
        rf"the 4th day from {FOUR_DAY_RULE_FROM.day} Jan {FOUR_DAY_RULE_FROM.year} in ([A-Z, and]+);", prompt
    )
    assert listed is not None
    from_the_start = {land for land, start in VWVFG_FOUR_DAY_FROM.items() if start == FOUR_DAY_RULE_FROM}
    assert set(re.findall(r"[A-Z]{2}", listed.group(1))) == from_the_start
    for land, start in VWVFG_FOUR_DAY_FROM.items():
        if start != FOUR_DAY_RULE_FROM:
            assert f"in {land} from {start.day} {start:%b} {start.year}" in prompt
    for land in MAY_COUNT_THREE_DAYS:
        assert f"{REGION_NAMES[land]} the 3rd day" in prompt
    assert set(VWVFG_FOUR_DAY_FROM) | MAY_COUNT_THREE_DAYS == set(REGION_NAMES)


def test_the_prompt_lists_the_regional_holidays_of_the_calendar(prompt: str) -> None:
    # two years, so a holiday on a Sunday in one of them is still seen; Easter and Whit Sunday (Brandenburg) never
    # move a date and are left out
    days = [D("2026-01-01") + timedelta(days=i) for i in range(2 * 365)]
    calendar: dict[str, set[str]] = {}
    for land in REGION_NAMES:
        for day in days:
            name = holiday_name(day, land)
            if name == "Internationaler Frauentag":  # what the oldest supported holidays package calls it
                name = "Frauentag"
            if name and not is_holiday(day) and day.weekday() != 6:
                calendar.setdefault(name, set()).add(land)
    assert set(calendar) == set(HOLIDAY_LABELS)
    regional = re.search(r"Regional ones: (.*?)\. Holidays of only part", prompt)
    assert regional is not None
    listed = {
        label: set(re.findall(r"[A-Z]{2}", lands))
        for label, lands in re.findall(r"([^;]+?) \(([A-Z, ]+)\)", regional.group(1))
    }
    assert {label.strip(): lands for label, lands in listed.items()} == {
        HOLIDAY_LABELS[name]: lands for name, lands in calendar.items()
    }


def _third_working_day(month: date, region: str) -> date:
    """The rent's day (§ 556b BGB): the month's 3rd Monday-to-Friday day that is no holiday."""
    days = (month + timedelta(days=i) for i in range(31))
    return [day for day in days if is_business_day(day, region)][2]


def _due(spec: dict[str, object] | DateSpec, **context: object) -> date:
    """The engine's date for a DateSpec (``spec``) in a context (``context``)."""
    context.setdefault("today", D("2026-09-25"))
    receipt = compute_due(DateSpec.model_validate(spec), RuleContext(**context))
    assert receipt.due_date is not None
    return D(receipt.due_date)


def _law(rule_id: str, letter: str, context: dict[str, object], **derived: object) -> date:
    """The engine's date for the deadline ``rule_id`` the law adds to a ``letter`` (as the pipeline files it:
    :func:`ordnung.rules.routing.derived_deadlines` with ``derived``), in a context (``context``)."""
    entries = routing.derived_deadlines(letter, **derived)
    return _due(next(entry.spec for entry in entries if entry.rule_id == rule_id), **context)


#: The contexts of the prompt's examples of deadlines the law adds: the day the letter states it was delivered.
_COURT_ORDER = {"court": True, "region": "NW", "letter_kind": "court_payment_order"}
_EMPLOYER = {"private_sender": True, "sender_kind": "employer", "region": "BE", "recipient_region": "BE"}
_DISMISSED = _EMPLOYER | {"letter_kind": "dismissal"}
_CHANGE = _DISMISSED | {"document_date": D("2026-11-18"), "delivery_days": (D("2026-11-19"),)}


#: (what, the engine's date, where the prompt writes it: ``{full}`` "Wed 21 Oct 2026", ``{date}`` "21 Oct 2026",
#: ``{day}`` "21 Oct", ``{short}`` "Wed 21 Oct").
EXAMPLES: list[tuple[str, date, str]] = [
    (
        "tax office: the 4th day moved, one month",
        _due(
            {
                "type": "relative",
                "anchor": "deemed_delivery",
                "amount": 1,
                "unit": "months",
                "nature": "objection",
            },
            region="NW",
            document_date=D("2026-09-15"),
            delivery_scope="ao",
        ),
        "objection period ends {full}",
    ),
    (
        "a city: the 4th day kept",
        resolve_delivery(D("2026-09-15"), scope="vwvfg", region="NW").day,
        "a city in NRW → delivered {full} (not moved)",
    ),
    (
        "Ende des Folgemonats",
        _due(
            {
                "type": "relative",
                "anchor": "explicit_date",
                "anchor_date": "2026-11-20",
                "amount": 1,
                "unit": "months",
                "day_of_month": 31,
                "nature": "payment",
            },
            region="NW",
        ),
        '"Ende des Folgemonats" → {full}',
    ),
    (
        "Ende des Vormonats",
        _due(
            {
                "type": "relative",
                "anchor": "explicit_date",
                "anchor_date": "2027-03-01",
                "amount": -1,
                "unit": "months",
                "day_of_month": 31,
                "nature": "declaration",
                "text": "bis zum Ende des Vormonats",
            },
            region="NW",
        ),
        '"Ende des Vormonats" → {full} (not moved)',
    ),
    *(
        (
            f"{words}: the month's end on or before the count",
            _due(
                {
                    "type": "relative",
                    "anchor": "explicit_date",
                    "anchor_date": "2027-04-01",
                    "amount": months,
                    "unit": "months",
                    "day_of_month": 31,
                    "nature": "declaration",
                    "text": f"spätestens {words} vor Kursbeginn zum Monatsende",
                },
                region="NW",
            ),
            written,
        )
        for words, months, written in (
            ("zwei Monate", -2, "Before Thu 1 Apr 2027: by {full}"),
            ("einen Monat", -1, "(one month before: {full})"),
        )
    ),
    (
        "counted back in Arbeitstage, the Land unknown: the earliest Land",
        _due(
            {
                "type": "relative",
                "anchor": "explicit_date",
                "anchor_date": "2027-11-03",
                "amount": -5,
                "unit": "business_days",
                "nature": "declaration",
            },
            today=D("2027-09-25"),
        ),
        "five Arbeitstage before Wed 3 Nov 2027 → {full}, as where 1 Nov is a holiday",
    ),
    ("counted back two weeks", latest_receipt_for(D("2027-01-13"), 2, "weeks"), "Thu 14 Jan 2027 → {full}"),
    ("counted back one month", latest_receipt_for(D("2026-10-05"), 1, "months"), "Tue 6 Oct 2026 → {full}"),
    ("notice to a term's end", latest_receipt_for(D("2027-06-30"), 3, "months"), "months' notice → {date}"),
    ("notice to February's end", latest_receipt_for(D("2027-02-28"), 3, "months"), "28 Feb 2027 → {date}"),
    ("shifts chain", next_business_day(D("2026-12-25"), "NW"), "Fri 25 Dec 2026 → {short}"),
    ("cancel 'zum 31.03.2027'", latest_receipt_for(D("2027-03-31"), 1, "months"), "Nr. 9 BGB) → {full}"),
    (
        "court payment order",
        _law(
            "zpo_692",
            "court_payment_order",
            _COURT_ORDER | {"document_date": D("2026-12-18"), "delivery_days": (D("2026-12-19"),)},
            end=None,
        ),
        "Sat 2 Jan → {full}",
    ),
    (
        "dismissal in Berlin",
        _law(
            "kschg_4",
            "dismissal",
            _DISMISSED | {"document_date": D("2026-12-11"), "delivery_days": (D("2026-12-11"),)},
            end=None,
        ),
        "in Berlin → Fri 1 Jan → {full}",
    ),
    *(
        (
            f"Änderungskündigung: {rule_id}",
            _law(
                rule_id,
                "dismissal",
                _CHANGE | {"end_date": D("2027-01-31")},
                end=D("2027-01-31"),
                change_of_terms=True,
            ),
            "both by {full}",
        )
        for rule_id in ("kschg_4", "kschg_2")
    ),
    (
        "fixed-term job",
        _law(
            "tzbfg_17",
            "employment",
            _EMPLOYER | {"document_date": D("2026-11-18"), "printed_days": frozenset({D("2027-03-31")})},
            end=None,
            fixed_term=D("2027-03-31"),
        ),
        "Wed 31 Mar 2027 → {full}",
    ),
    (
        "renunciation",
        _law(
            "bgb_1944",
            "authority_letter",
            {
                "court": True,
                "region": "NW",
                "document_date": D("2026-11-18"),
                "delivery_days": (D("2026-11-20"),),
            },
            end=None,
            probate=True,
        ),
        "Fri 20 Nov 2026 → Fri 1 Jan → {full}",
    ),
    ("withdrawal", next_business_day(withdrawal_end(D("2026-09-12")), "NW"), "Sat 26 Sep → {full}"),
    ("landlord's notice, October", notice_objection_deadline(D("2027-10-31")), "Sun 31 Oct 2027 → {full}"),
    ("landlord's notice, April", notice_objection_deadline(D("2027-04-30")), "Fri 30 Apr 2027 → {full}"),
    ("rent increase", consent_period(D("2026-01-15"))[0], "arrived 15 Jan 2026 → {full}"),
    ("rent increase: the higher rent", consent_period(D("2026-01-15"))[1], "third month ({date})"),
    (
        "rent increase in NI",
        next_business_day(consent_period(D("2025-08-29"))[0], "NI"),
        "Fri 31 Oct → {full}",
    ),
    (
        "registration, ends 30 Sep",
        registration_deadline(D("2026-05-02"), D("2026-09-30"))[0],
        "ends 30 Sep → {day}",
    ),
    (
        "registration, ends 31 Dec",
        registration_deadline(D("2026-09-01"), D("2026-12-31"))[0],
        "ends 31 Dec → {day}",
    ),
    (
        "registration, learned the day after",
        registration_deadline(D("2026-10-01"), D("2026-12-31"))[0],
        "learned {day}): that very day",
    ),
    ("rent in October", _third_working_day(D("2026-10-01"), "NW"), "BGH VIII ZR 129/09): {short},"),
    ("rent in November", _third_working_day(D("2026-11-01"), "NW"), "Mon 5 Oct, {full}."),
]


@pytest.mark.parametrize(
    ("computed", "written"), [(c, w) for _, c, w in EXAMPLES], ids=[e[0] for e in EXAMPLES]
)
def test_the_prompt_s_examples_are_what_the_engine_computes(
    prompt: str, computed: date, written: str
) -> None:
    day = f"{computed.day} {computed:%b}"
    expected = written.format(
        full=fmt_date(computed), date=f"{day} {computed.year}", day=day, short=fmt_date(computed, year=False)
    )
    assert expected in prompt


def test_the_prompt_s_notice_to_a_quarter_s_end_is_what_the_engine_computes(prompt: str) -> None:
    garage = ContractTerms(
        category="rent", own_let=True, start_date="2024-01-01", notice_value=6, notice_unit="weeks"
    ).model_copy(update={"notice_to": "quarter"})
    result = compute_contract(garage, RuleContext(today=D("2026-09-25")))
    assert result.cancel_by is not None and result.earliest_exit is not None
    end = D(result.earliest_exit)
    written = f"cancel by {fmt_date(D(result.cancel_by))} for {end.day} {end:%b} {end.year}"
    assert written in " ".join(prompt.split())
    # a year's end that may be the contract's own: the earlier of both (below: which other ends may be, which can't)
    yearly = ContractTerms(
        category="other",
        is_consumer=False,
        start_date="2021-05-01",
        initial_term_months=12,
        renewal_term_months=12,
        notice_value=3,
        notice_unit="months",
        notice_to="year",
    )
    result = compute_contract(yearly, RuleContext(today=D("2026-12-22")))
    assert result.cancel_by is not None and result.earliest_exit is not None and result.confidence == "low"
    end = D(result.earliest_exit)
    written = f"on 22 Dec 2026: cancel by {fmt_date(D(result.cancel_by))} for {end.day} {end:%b} {end.year}"
    assert written in " ".join(prompt.split())


def _contract(today: str = "2026-12-22", **terms: object) -> ContractComputation:
    """The engine's dates on ``today`` for a contract as written, from 1 May 2021, with three months' notice."""
    base: dict[str, object] = {"category": "other", "is_consumer": False, "notice_unit": "months"}
    base |= {"start_date": "2021-05-01", "notice_value": 3}
    return compute_contract(ContractTerms.model_validate(base | terms), RuleContext(today=D(today)))


def test_the_prompt_says_which_ends_may_be_the_contract_s_own(prompt: str) -> None:
    """The engine's second plan (:func:`ordnung.rules.contracts._two_readings`), end by end."""

    def open_between_two(**terms: object) -> bool:
        plan = _contract(**terms)
        both = any("or to the end of its own term" in warning for warning in plan.warnings)
        assert not both or plan.confidence == "low"
        return both

    renewed = {"initial_term_months": 12, "renewal_term_months": 12}
    assert '"zum Ablauf eines Jahres", "zum Jahresende" and, when it renews for months, ' in prompt
    assert '"zum Quartalsende", a half-year\'s end or "zum 30.06. oder 31.12.": the earlier of both' in prompt
    for end, always in (("year", True), ("year_end", True), ("quarter", False), ("half_year", False)):
        assert open_between_two(notice_to=end, **renewed)
        assert open_between_two(notice_to=end, initial_term_months=12) is always
    assert "one printed day or the calendar year" in prompt and "means that day only" in prompt
    for end in ("mid_year", "calendar_year"):
        assert not open_between_two(notice_to=end, **renewed)
    # the words name the first term's end too
    assert (
        "while a first term whose end the words name too" in prompt and "can still be left in time" in prompt
    )
    first = {"notice_to": "calendar_year", "notice_to_term": True, "initial_term_months": 24}
    assert open_between_two(**first, start_date="2025-09-01")
    assert not open_between_two(**first)  # over since 2023


def _job(today: str = "2026-12-22", **terms: object) -> str | None:
    """The engine's last day for notice on ``today`` in a job whose contract says two weeks to a month's end."""
    two_weeks = {"notice_value": 2, "notice_unit": "weeks", "notice_basis": "end_of_month"}
    return _contract(today, **{"category": "employment", "start_date": None, **two_weeks, **terms}).cancel_by


def test_the_prompt_says_when_a_job_s_notice_under_four_weeks_counts(prompt: str) -> None:
    assert "counts only for a notice that arrives in the job's first six months (§ 622 Abs. 3 BGB)" in prompt
    assert _job(start_date="2026-08-01") == "2027-01-17"  # until 31 Jan 2027: two weeks to that day
    assert "after them the four weeks do" in prompt
    assert _job(start_date="2026-07-01") == "2027-01-03"  # until 31 Dec 2026: four weeks to 31 Jan
    assert _job(start_date="2021-05-01") == "2027-01-03"
    # where that is open, both: the prompt's own example, and the two other cases it names
    assert "on 10 Dec 2026: by Thu 17 Dec 2026 for 31 Dec 2026" in prompt
    assert "with four weeks by Fri 18 Dec 2026 for 15 Jan 2027" in prompt
    assert "a signing day six months to two years old" in prompt and "(Abs. 4)" in prompt
    tenth = "2026-12-10"
    assert _job(tenth) == _job(tenth, concluded_date="2026-05-20") == "2026-12-17"
    assert _job(tenth, start_date="2021-05-01", collective_agreement=True) == "2026-12-17"
    assert _job(tenth, start_date="2021-05-01") == _job(tenth, concluded_date="2024-12-10") == "2026-12-18"


@pytest.mark.parametrize(
    ("told", "computed", "expected"),
    [
        # each stands for a rule version 9 left out or told differently, with the engine's date for a case of it
        (
            'counted "nach Zugang", "nach Erhalt" or "nach Zustellung" of its letter instead of "nach Bekanntgabe": '
            "no 3rd or 4th day",
            lambda: _due(
                {
                    "type": "relative",
                    "anchor": "receipt",
                    "amount": 2,
                    "unit": "weeks",
                    "nature": "declaration",
                },
                region="NW",
                document_date=D("2026-09-07"),
                delivery_scope="vwvfg",
            ),
            "2026-09-21",
        ),
        (
            "24 and 31 December are working days, also in a period of Bankarbeitstage",
            lambda: _due(
                {
                    "type": "relative",
                    "anchor": "explicit_date",
                    "anchor_date": "2026-12-18",
                    "amount": 5,
                    "unit": "business_days",
                    "nature": "payment",
                    "text": "innerhalb von 5 Bankarbeitstagen",
                },
                region="NW",
            ),
            "2026-12-28",
        ),
        (
            "nationwide holidays only — not the person's Land",
            lambda: _due(
                {
                    "type": "relative",
                    "anchor": "document_date",
                    "amount": 2,
                    "unit": "weeks",
                    "nature": "objection",
                },
                document_date=D("2026-12-23"),
                delivery_scope="vwvfg",
                recipient_region="BY",
            ),
            "2027-01-06",
        ),
        (
            "A last day to withdraw the letter prints with § 355 BGB moves under § 193 BGB too",
            lambda: _due(
                {
                    "type": "fixed",
                    "date": "2026-09-26",
                    "nature": "declaration",
                    "legal_basis": "§ 355 BGB",
                    "text": "bis zum 26.09.2026 widerrufen",
                },
                today=D("2026-09-15"),
                document_date=D("2026-09-12"),
                private_sender=True,
            ),
            "2026-09-28",
        ),
        (
            "When the 14 days have passed but a longer period the letter grants still runs",
            lambda: _due(
                {
                    "type": "relative",
                    "anchor": "explicit_date",
                    "anchor_date": "2026-12-01",
                    "amount": 30,
                    "unit": "days",
                    "nature": "declaration",
                    "legal_basis": "§ 355 BGB",
                    "text": "binnen 30 Tagen ab dem 01.12.2026 widerrufen",
                },
                today=D("2026-12-22"),
                document_date=D("2026-12-01"),
                private_sender=True,
            ),
            "2026-12-31",
        ),
        (
            "a landlord's earlier date for the rent-increase consent goes in `warnings` instead",
            lambda: _due(
                {
                    "type": "fixed",
                    "date": "2027-01-15",
                    "nature": "declaration",
                    "legal_basis": "§ 558b BGB",
                    "text": "Zustimmung zur Mieterhöhung bis zum 15.01.2027",
                },
                today=D("2026-12-22"),
                document_date=D("2026-12-15"),
                letter_kind="rent_increase",
                private_sender=True,
                region="NW",
            ),
            "2027-03-01",
        ),
        (
            'No end stated ("zum nächstmöglichen Termin"): within three days of receiving the letter',
            lambda: _law("sgb3_38", "dismissal", _DISMISSED | {"document_date": D("2026-09-21")}, end=None),
            "2026-09-24",
        ),
        (
            "when an ordinary notice is given in the alternative",
            lambda: _law(
                "bgb_574b",
                "landlord_notice",
                {"private_sender": True, "sender_kind": "landlord", "end_date": D("2027-03-31")},
                end=D("2027-03-31"),
                alternative=True,
            ),
            "2027-01-31",
        ),
        (
            "names the statement's own date: count from that earlier date",
            lambda: _law(
                "bgb_556_3",
                "operating_costs",
                {"private_sender": True, "document_date": D("2026-12-15"), "region": "NW"},
                end=None,
                statement_date=D("2026-10-09"),
            ),
            "2027-10-11",
        ),
        (
            "A contract whose start the letter doesn't give runs from the day it was concluded",
            lambda: _contract(start_date=None, concluded_date="2026-05-01", initial_term_months=12).cancel_by,
            "2027-01-31",
        ),
        (
            "`cancel_by` is the day for the next term end that can still be reached",
            lambda: (
                _contract(start_date="2026-02-01", initial_term_months=12, renewal_term_months=12).cancel_by
            ),
            "2027-10-31",
        ),
        (
            "`current_term_end` stays the running term's last day",
            lambda: (
                _contract(
                    start_date="2026-02-01", initial_term_months=12, renewal_term_months=12
                ).current_term_end
            ),
            "2027-01-31",
        ),
        *(
            (
                "when that was one to two months before the change; told later or earlier than that, the day before",
                lambda told=told, change=change: (
                    price_increase_window(
                        D(change), "mobile", None, RuleContext(today=D("2026-12-22"), document_date=D(told))
                    ).due_date
                ),
                by,
            )
            for told, change, by in (
                ("2026-11-20", "2027-01-01", "2027-02-20"),
                ("2026-12-15", "2027-01-01", "2026-12-31"),
                ("2026-12-10", "2027-03-01", "2027-02-28"),
            )
        ),
    ],
)
def test_the_prompt_tells_the_rules_version_9_left_out(
    prompt: str, told: str, computed: Callable[[], date | str | None], expected: str
) -> None:
    assert told in prompt
    assert str(computed()) == expected


@pytest.mark.parametrize(
    "rule",
    [
        # each stands for one rule of the engine a letter's words switch on, so the baseline must be told it
        "count the 3rd day and name the 4th day's later deadline",  # Delivery.newer_matter
        "the letter's own address block names another country",  # RuleContext.sent_abroad
        "lives in a German Land, count the 4th day and name the later deadline",  # deadlines._lives_in_germany
        "call it that tax's Bescheid or Festsetzung",  # delivery._decides_realsteuer, scope_for_party_kind
        "no fee, no other local tax (Hundesteuer, Zweitwohnungsteuer), no other decision",  # … nothing beside it
        "§ 122 AO named anywhere in an authority's letter",  # delivery.notified_under_ao
        "On a letter without a date of its own, the one delivery day it states counts too",  # stated_delivery_day
        "is a time to wait, not a deadline",  # plan.only_opens
        "the first day the other side may act",  # plan._THEIR_ACT
        "nor for one the letter only announces",  # routing.names_statement
        "a parking space or garage let on its own",  # ContractTerms.own_let
        "without a stated notice a flat's dates",  # contracts.regime_for
        "names no end it runs to: the earlier of a month's end and a flat's dates",  # contracts._two_readings
        "perhaps let with a home: the earlier of both rules",  # ContractTerms.own_let_unsure
        "association's membership (its statutes count",  # ContractTerms.association
        "31 Aug 2022 and renews for months",  # contracts._maybe_old
        'Notice "zum Ende der Laufzeit" while the term isn\'t stated',  # contracts._term_unread
        "a notice in days or weeks whose day is at most three days before the law's",  # contracts._nearly_equal
        "paid once, with no term, renewal or notice stated: no cancellation date",  # contracts._one_off
        "counts from the invoice date and conflicts only when earlier",  # conflicts, a period without a start
    ],
)
def test_the_prompt_tells_every_rule_the_letter_s_own_words_switch_on(prompt: str, rule: str) -> None:
    assert rule in " ".join(prompt.split())
