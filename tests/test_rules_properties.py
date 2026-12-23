"""Hypothesis property tests for the rules engine (SPEC § 18)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from unittest.mock import patch

from hypothesis import given
from hypothesis import strategies as st

from ordnung.models import ContractTerms, DateSpec
from ordnung.rules.calendar_de import (
    REGION_NAMES,
    add_business_days,
    is_business_day,
    is_holiday,
    next_business_day,
    previous_business_day,
)
from ordnung.rules.contracts import compute_contract
from ordnung.rules.deadlines import RuleContext
from ordnung.rules.delivery import (
    ALL_SWITCHED,
    FOURTH_DAY_COUNTED,
    THIRD_DAY_STATED,
    VWVFG_FOUR_DAY_FROM,
    VWVFG_OLD_PROCEDURES,
    deemed_delivery,
)
from ordnung.rules.due import compute_due
from ordnung.rules.explain import fmt_date
from ordnung.rules.periods import add_period, days_in_month, latest_receipt_for

dates = st.dates(min_value=date(2000, 1, 1), max_value=date(2060, 12, 31))
recent = st.dates(min_value=date(2025, 1, 1), max_value=date(2040, 12, 31))
regions = st.one_of(st.none(), st.sampled_from(sorted(REGION_NAMES)))
positive_units = st.sampled_from(["days", "weeks", "months", "years", "business_days", "werktage"])
scopes = st.sampled_from(["ao", "vwvfg", "sgbx"])
natures = st.sampled_from(["objection", "payment", "declaration", "notice", "appointment", "other"])


@given(dates, st.integers(min_value=0, max_value=120))
def test_month_periods_keep_the_day_or_clamp_to_month_end(start: date, months: int) -> None:
    end, _ = add_period(start, months, "months")
    assert (end.year * 12 + end.month) - (start.year * 12 + start.month) == months
    if end.day != start.day:
        assert end.day == days_in_month(end.year, end.month) < start.day


@given(dates, st.integers(min_value=1, max_value=120))
def test_day_start_month_periods_end_the_day_before_the_same_number(start: date, months: int) -> None:
    end, _ = add_period(start, months, "months", mode="day_start")
    event_end, _ = add_period(start, months, "months")
    assert end <= event_end
    assert end >= event_end - timedelta(days=1) or event_end.day == days_in_month(
        event_end.year, event_end.month
    )
    assert end > start


@given(dates, st.integers(min_value=0, max_value=36), st.sampled_from(["days", "weeks", "months"]))
def test_latest_receipt_is_the_last_day_that_fits(end: date, amount: int, unit: str) -> None:
    receipt = latest_receipt_for(end, amount, unit)  # type: ignore[arg-type]
    assert add_period(receipt, amount, unit)[0] <= end  # type: ignore[arg-type]
    if amount:
        assert add_period(receipt + timedelta(days=1), amount, unit)[0] > end  # type: ignore[arg-type]


@given(dates, regions)
def test_next_business_day_is_idempotent_and_never_a_weekend_or_holiday(
    day: date, region: str | None
) -> None:
    nxt = next_business_day(day, region)
    assert nxt >= day
    assert next_business_day(nxt, region) == nxt
    assert nxt.weekday() < 5 and not is_holiday(nxt, region)
    prev = previous_business_day(day, region)
    assert prev <= day and is_business_day(prev, region)


@given(dates, st.integers(min_value=-30, max_value=30), regions)
def test_add_business_days_lands_on_business_days(day: date, n: int, region: str | None) -> None:
    result = add_business_days(day, n, region)
    if n:
        assert is_business_day(result, region)
        assert (result > day) is (n > 0)


@given(recent, scopes, st.sampled_from(["post", "electronic", "portal"]), regions)
def test_deemed_delivery_is_at_least_four_days_after_posting_since_2025(
    posted: date, scope: str, channel: str, region: str | None
) -> None:
    day, steps = deemed_delivery(posted, scope=scope, channel=channel, region=region)  # type: ignore[arg-type]
    if scope == "vwvfg" and channel == "portal":
        assert day == posted + timedelta(days=1)  # day after download (§ 41 Abs. 2a VwVfG)
    elif scope == "vwvfg" and channel == "electronic" and region in (None, "BB"):
        assert day == posted  # the day it arrived, at the earliest the day it was sent (§ 7 VwVfGBbg)
    elif scope == "vwvfg" and region is None and posted < ALL_SWITCHED:
        assert day == posted + timedelta(
            days=3
        )  # an unknown Land before Hamburg, the last, switched: the 3rd day
    elif (
        scope == "vwvfg"
        and region is not None
        and (region not in VWVFG_FOUR_DAY_FROM or posted < VWVFG_FOUR_DAY_FROM[region])
    ):
        assert day == posted + timedelta(days=3)  # HE's own law, the unconfirmed SL, a Land before its switch
    else:
        assert day >= posted + timedelta(days=4)
    if scope == "ao":
        assert is_business_day(day, region)
    assert steps


@given(
    dates,
    st.integers(min_value=0, max_value=36),
    positive_units,
    natures,
    st.sampled_from(["auto", "none", "next_business_day"]),
    regions,
)
def test_compute_due_never_before_the_anchor_for_positive_periods(
    anchor: date, amount: int, unit: str, nature: str, shift_rule: str, region: str | None
) -> None:
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date=anchor.isoformat(),
        amount=amount,
        unit=unit,  # type: ignore[arg-type]
        nature=nature,  # type: ignore[arg-type]
        shift_rule=shift_rule,  # type: ignore[arg-type]
    )
    # The person lives in the sender's Land: a payment then shifts on the same holidays (§ 193 BGB uses
    # the payer's for money owed to a private creditor).
    receipt = compute_due(spec, RuleContext(today=anchor, region=region, recipient_region=region))
    assert receipt.due_date is not None
    due = date.fromisoformat(receipt.due_date)
    assert due >= anchor
    if receipt.safe_date:
        assert date.fromisoformat(receipt.safe_date) <= due
    if receipt.send_by:
        assert anchor <= date.fromisoformat(receipt.send_by) <= due
    if nature in ("objection", "payment", "declaration") and shift_rule != "none":
        assert is_business_day(due, region)


@given(recent, st.integers(min_value=1, max_value=36), positive_units, natures, regions)
def test_backward_periods_never_move_past_the_count(
    event: date, amount: int, unit: str, nature: str, region: str | None
) -> None:
    """The words "N before <event>" end on the backward count, never on a later day."""
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date=event.isoformat(),
        amount=-amount,
        unit=unit,  # type: ignore[arg-type]
        nature=nature,  # type: ignore[arg-type]
    )
    receipt = compute_due(spec, RuleContext(today=date(2024, 1, 1), region=region, recipient_region=region))
    assert receipt.due_date is not None
    inclusive_end = event if nature == "notice" else event - timedelta(days=1)
    counted = latest_receipt_for(inclusive_end, amount, unit, region)  # type: ignore[arg-type]
    if region is None and unit in ("business_days", "werktage"):
        # the Land unknown: the earliest any Land gives, never later than a Land's own count
        lands = [latest_receipt_for(inclusive_end, amount, unit, land) for land in REGION_NAMES]  # type: ignore[arg-type]
        assert receipt.due_date == min(counted, *lands).isoformat()
    else:
        assert receipt.due_date == counted.isoformat()
    if receipt.safe_date:
        assert receipt.safe_date <= receipt.due_date
        assert is_business_day(date.fromisoformat(receipt.safe_date), region)


@given(
    recent,
    st.integers(min_value=1, max_value=24),
    st.sampled_from([1, 15, 28, 31]),
    st.sampled_from(["", "{n} Monate vor Kursbeginn zum Monatsende", "{n} months before the start"]),
    natures,
    regions,
)
def test_backward_periods_to_a_day_of_the_month_never_move_past_the_count(
    event: date, amount: int, day: int, words: str, nature: str, region: str | None
) -> None:
    """ "N Monate vor <event> zum Monatsende": the day of the month on or before the backward count, never later —
    whatever the words, unless they name the month before the event's own month ("Ende des Vormonats")."""
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date=event.isoformat(),
        amount=-amount,
        unit="months",
        day_of_month=day,
        nature=nature,  # type: ignore[arg-type]
        text=words.format(n=amount),
    )
    receipt = compute_due(spec, RuleContext(today=date(2024, 1, 1), region=region, recipient_region=region))
    assert receipt.due_date is not None
    inclusive_end = event if nature == "notice" else event - timedelta(days=1)
    counted = latest_receipt_for(inclusive_end, amount, "months")
    due = date.fromisoformat(receipt.due_date)
    assert due <= counted
    assert due.day == min(day, days_in_month(due.year, due.month))
    assert (counted - due).days < 31  # the nearest such day: never a month too early
    if receipt.safe_date:
        assert receipt.safe_date <= receipt.due_date


@given(
    st.dates(),
    st.integers(min_value=-(10**9), max_value=10**9),
    st.sampled_from(["days", "weeks", "months", "years"]),
    natures,
)
def test_compute_due_never_raises(anchor: date, amount: int, unit: str, nature: str) -> None:
    """Any anchor and period gives a receipt; impossible ones give no date and low confidence."""
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date=anchor.isoformat(),
        amount=amount,
        unit=unit,  # type: ignore[arg-type]
        nature=nature,  # type: ignore[arg-type]
    )
    receipt = compute_due(spec, RuleContext(today=date(2026, 9, 25)))
    assert receipt.due_date is not None or receipt.confidence == "low"


@given(recent, scopes, regions, natures)
def test_compute_due_with_deemed_delivery_is_after_posting(
    posted: date, scope: str, region: str | None, nature: str
) -> None:
    spec = DateSpec(
        type="relative",
        anchor="deemed_delivery",
        amount=1,
        unit="months",
        delivery_rule="de_admin_post",
        nature=nature,  # type: ignore[arg-type]
    )
    receipt = compute_due(
        spec, RuleContext(today=posted, region=region, document_date=posted, delivery_scope=scope)
    )  # type: ignore[arg-type]
    assert receipt.due_date is not None
    assert date.fromisoformat(receipt.due_date) > posted + timedelta(days=28)


_LEVEL = {"low": 0, "medium": 1, "high": 2}


@given(
    st.dates(min_value=date(2024, 12, 1), max_value=date(2040, 12, 31)),
    st.sampled_from(sorted(VWVFG_OLD_PROCEDURES)),
    st.sampled_from(["vwvfg", None]),
    st.sampled_from(["de_admin_post", "de_admin_electronic"]),
    st.integers(min_value=-12, max_value=36).filter(bool),
    positive_units,
    natures,
    st.sampled_from([None, "§ 70 VwGO", "§ 74 VwGO"]),
)
def test_an_older_matter_never_moves_a_date(
    posted: date,
    land: str,
    scope: str | None,
    rule: str,
    amount: int,
    unit: str,
    nature: str,
    basis: str | None,
) -> None:
    """In Baden-Württemberg, Bavaria and Mecklenburg-Vorpommern a matter begun before the switch keeps the 3rd day,
    which a letter rarely shows (docs/deadline-rules.md § 5): its note may name the earlier deadline, but every date
    and step is the one Ordnung gives without that rule. The note and its rule are all it adds — exactly when the
    old law's 3rd day (the Land's switch pushed past the posting day) gives an earlier date, which it names."""
    spec = DateSpec(
        type="relative",
        anchor="deemed_delivery",
        amount=amount,
        unit=unit,  # type: ignore[arg-type]
        delivery_rule=rule,  # type: ignore[arg-type]
        nature=nature,  # type: ignore[arg-type]
        legal_basis=basis,
    )
    context = RuleContext(
        today=posted, region=land, recipient_region=land, document_date=posted, delivery_scope=scope
    )  # type: ignore[arg-type]
    receipt = compute_due(spec, context)
    with patch.dict(VWVFG_OLD_PROCEDURES, clear=True):
        plain = compute_due(spec, context)
    with patch.dict(VWVFG_FOUR_DAY_FROM, {land: posted + timedelta(days=1)}):
        old_law = compute_due(spec, context)
    earlier = (
        plain.due_date is not None
        and old_law.due_date is not None
        and amount > 0
        and old_law.due_date < plain.due_date
    )
    assert ("vwvfg_land_old_procedures" in receipt.rule_ids) is earlier
    if earlier:
        assert old_law.due_date is not None
        named = f"the deadline is {fmt_date(date.fromisoformat(old_law.due_date))}"
        assert any(named in warning for warning in receipt.warnings), (named, receipt.warnings)
    kept = {"warnings", "rule_ids", "confidence"}
    assert receipt.model_dump(exclude=kept) == plain.model_dump(exclude=kept)
    older = "vwvfg_land_old_procedures"
    noted = older in receipt.rule_ids
    assert [rule_id for rule_id in receipt.rule_ids if rule_id != older] == plain.rule_ids
    added = [warning for warning in receipt.warnings if warning not in plain.warnings]
    assert [warning for warning in receipt.warnings if warning in plain.warnings] == plain.warnings
    assert len(added) == int(noted)
    if noted:
        assert amount > 0 and added[0].startswith(f"In {REGION_NAMES[land]} a matter begun before")
        assert _LEVEL[receipt.confidence] == max(_LEVEL[plain.confidence] - 1, 0)
    else:
        assert receipt.confidence == plain.confidence


@given(
    st.dates(min_value=date(2024, 12, 1), max_value=date(2040, 12, 31)),
    regions,
    st.sampled_from(["ao", "vwvfg", "sgbx", None]),
    st.sampled_from(["de_admin_post", "de_admin_electronic", "de_admin_portal"]),
    st.integers(min_value=-12, max_value=36).filter(bool),
    positive_units,
    natures,
    st.sampled_from([(), (date(2024, 8, 12),), (date(2026, 1, 5),)]),
)
def test_a_letter_that_states_the_3rd_day_never_gets_a_later_date(
    posted: date,
    land: str | None,
    scope: str | None,
    rule: str,
    amount: int,
    unit: str,
    nature: str,
    matter_days: tuple[date, ...],
) -> None:
    """A letter's text is untrusted: its own statement of the 3rd day only ever makes the date and the send-by date
    earlier, under any law, and the date it had without the statement is then named."""
    spec = DateSpec(
        type="relative",
        anchor="deemed_delivery",
        amount=amount,
        unit=unit,  # type: ignore[arg-type]
        delivery_rule=rule,  # type: ignore[arg-type]
        nature=nature,  # type: ignore[arg-type]
    )
    context = RuleContext(
        today=posted,
        region=land,
        recipient_region=land,
        document_date=posted,
        delivery_scope=scope,  # type: ignore[arg-type]
        matter_days=matter_days,
    )
    plain, said = compute_due(spec, context), compute_due(spec, replace(context, states_third_day=True))
    assert plain.due_date is not None and said.due_date is not None
    assert said.due_date <= plain.due_date
    assert (said.send_by or said.due_date) <= (plain.send_by or plain.due_date)
    noted = [warning for warning in said.warnings if warning.startswith(THIRD_DAY_STATED)]
    if said.due_date < plain.due_date:
        assert len(noted) == 1 and said.confidence != "high"
        assert amount < 0 or fmt_date(date.fromisoformat(plain.due_date)) in noted[0]


@given(
    st.dates(min_value=date(2025, 5, 14), max_value=date(2040, 12, 31)),
    st.sampled_from(["vwvfg", None]),
    st.integers(min_value=-12, max_value=36).filter(bool),
    positive_units,
    natures,
)
def test_the_4th_day_without_the_land_names_the_3rd_days_earlier_deadline(
    posted: date, scope: str | None, amount: int, unit: str, nature: str
) -> None:
    """An authority's letter whose Land isn't known counts the 4th day, the rule of federal law and every Land but
    Hessen and the Saarland (docs/deadline-rules.md § 5). Its date is the 4th day's; a note names the deadline the
    3rd day gives — the date with a sign of either Land on the letter — exactly when that is earlier, one level less
    confident; with such a sign the 3rd day is counted itself."""
    spec = DateSpec(
        type="relative",
        anchor="deemed_delivery",
        amount=amount,
        unit=unit,  # type: ignore[arg-type]
        delivery_rule="de_admin_post",
        nature=nature,  # type: ignore[arg-type]
    )
    context = RuleContext(today=posted, document_date=posted, delivery_scope=scope)  # type: ignore[arg-type]
    receipt = compute_due(spec, context)
    third = compute_due(spec, replace(context, sender_land_signs=frozenset({"HE"})))
    assert receipt.due_date is not None and third.due_date is not None
    assert third.due_date <= receipt.due_date
    notes = [warning for warning in receipt.warnings if warning.startswith(FOURTH_DAY_COUNTED)]
    earlier = third.due_date < receipt.due_date
    assert len(notes) == int(earlier) and earlier <= (amount > 0)
    if earlier:
        assert f"the deadline is {fmt_date(date.fromisoformat(third.due_date))}" in notes[0]
        assert receipt.confidence != "high" and "vwvfg_land_days" in receipt.rule_ids
    assert not any(warning.startswith(FOURTH_DAY_COUNTED) for warning in third.warnings)


contract_terms = st.builds(
    ContractTerms,
    category=st.sampled_from(
        [
            "mobile",
            "internet",
            "energy",
            "gas",
            "insurance",
            "gym",
            "streaming",
            "rent",
            "employment",
            "bank",
            "other",
        ]
    ),
    party_kind=st.sampled_from([None, "insurer", "health_insurer", "telecom", "landlord"]),
    concluded_date=st.one_of(st.none(), dates.map(date.isoformat)),
    start_date=st.one_of(st.none(), dates.map(date.isoformat)),
    initial_term_months=st.one_of(st.none(), st.integers(min_value=-1, max_value=48)),
    renewal_term_months=st.one_of(st.none(), st.integers(min_value=-1, max_value=24)),
    notice_value=st.one_of(st.none(), st.integers(min_value=-1, max_value=6)),
    notice_unit=st.one_of(st.none(), st.sampled_from(["days", "weeks", "months"])),
    notice_basis=st.one_of(st.none(), st.sampled_from(["end_of_term", "any_time", "end_of_month"])),
    notice_day=st.one_of(st.none(), st.integers(min_value=-1, max_value=33)),
    notice_before_end=st.booleans(),
    notice_statutory=st.booleans(),
    end_date=st.one_of(st.none(), dates.map(date.isoformat)),
    is_consumer=st.booleans(),
    is_basic_supply=st.booleans(),
    status=st.sampled_from(["active", "active", "active", "cancelled", "ended"]),
)


@given(
    contract_terms,
    dates,
    regions,
    st.sampled_from(["letter", "registered_letter", "email", "fax", "portal", "in_person", "online_button"]),
)
def test_contract_dates_are_consistent(
    terms: ContractTerms, today: date, region: str | None, channel: str
) -> None:
    result = compute_contract(terms, RuleContext(today=today, region=region), channel=channel)  # type: ignore[arg-type]
    assert result.summary
    if result.cancel_by:
        cancel_by = date.fromisoformat(result.cancel_by)
        assert cancel_by >= today
        assert result.send_by is not None and result.safe_date is not None
        assert today <= date.fromisoformat(result.send_by) <= cancel_by
        assert date.fromisoformat(result.safe_date) <= cancel_by
        assert result.earliest_exit is not None and date.fromisoformat(result.earliest_exit) >= cancel_by
    if result.earliest_exit and terms.status == "active" and result.cancel_by is None and result.next_renewal:
        assert date.fromisoformat(result.earliest_exit) > today
