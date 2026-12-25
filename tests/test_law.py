"""Every date here was worked out from the statutes, not copied from the calculator."""

from datetime import date, timedelta

import pytest

from ordnung.law import RULES, STATES, Claim, LawError, Receipt, compute
from ordnung.law.calendar import add, before
from ordnung.law.rules import law


def receipt(
    rule: str, letter: str | None = None, event: str | None = None, arrived: str | None = None, **given
) -> Receipt:
    facts = {
        "letter_date": letter,
        "event_date": event,
        "period": None,
        "law": None,
        "counts_from": None,
        "state": None,
    }
    facts |= given
    if isinstance(facts["period"], tuple):
        facts["period"] = dict(zip(("amount", "unit"), facts["period"], strict=True))
    return compute(Claim.model_validate({"rule": rule, **facts}), date.fromisoformat(arrived) if arrived else None)


def authority(*args, rule="authority_objection", counts_from="posted_authority", **facts) -> Receipt:
    return receipt(rule, *args, counts_from=counts_from, **facts)


def due(*args, **facts) -> str:
    return str(receipt(*args, **facts).due)


# An authority's letter counts as delivered on the fourth day after posting


def test_tax_delivery_moves_off_a_weekend():
    # Tue 15 Sep + 4 = Sat 19 Sep, so Mon 21 Sep; one month later
    assert due("tax_objection", "2026-09-15") == "2026-10-21"


def test_other_authorities_delivery_does_not_move():
    assert str(authority("2026-09-15", state="NW").due) == "2026-10-19"
    assert due("social_objection", "2026-09-15") == "2026-10-19"


@pytest.mark.parametrize(
    ("posted", "state", "expected"),
    [
        ("2024-12-27", "NW", "2025-01-30"),  # posted in 2024: third day
        ("2025-01-02", "NW", "2025-02-06"),  # fourth day
        ("2025-02-04", "BW", "2025-03-07"),  # Baden-Württemberg changed on 7 February 2025
        ("2025-02-10", "BW", "2025-03-14"),
        ("2025-05-05", "HH", "2025-06-10"),  # Hamburg on 14 May 2025; 8 June is Whit Sunday
        ("2026-09-15", "HE", "2026-10-19"),  # Hesse keeps the third day: 18 Oct is a Sunday
        ("2026-09-14", "HE", "2026-10-19"),  # 17 Oct is a Saturday
        ("2026-09-08", "HE", "2026-10-12"),  # 11 Oct is a Sunday
        ("2026-09-07", "HE", "2026-10-12"),  # 10 Oct is a Saturday
        ("2026-09-04", "HE", "2026-10-07"),
        ("2026-09-04", "NW", "2026-10-08"),
    ],
)
def test_delivery_day_differs_between_states(posted, state, expected):
    assert str(authority(posted, state=state).due) == expected


def test_unknown_state_is_pointed_out():
    assert any("Hesse" in note for note in authority("2026-09-04").notes)
    assert not any("Hesse" in note for note in authority("2026-09-04", state="BE").notes)


def test_unknown_state_never_gives_a_later_date_than_the_real_one():
    for offset in range(0, 1100, 3):
        posted = str(date(2024, 12, 1) + timedelta(offset))
        unknown = authority(posted).due
        assert all(unknown <= authority(posted, state=state).due for state in STATES)
        back = {"event": posted, "period": (5, "business_days")}
        unknown = receipt("letter_period_before", **back).due
        assert all(unknown <= receipt("letter_period_before", state=state, **back).due for state in STATES)


def test_formal_service_counts_from_the_envelope():
    assert str(authority("2026-09-04", "2026-09-05", state="NW").due) == "2026-10-05"


@pytest.mark.parametrize("rule", ["authority_court_action", "tax_court_action", "social_objection"])
def test_formal_service_without_a_visible_day_counts_from_the_arrival(rule):
    unknown = authority("2026-09-07", rule=rule, counts_from="delivered")
    assert (str(unknown.due), unknown.depends_on_arrival) == ("2026-10-07", True)
    assert str(authority("2026-09-07", rule=rule, counts_from="delivered", arrived="2026-09-08").due) == "2026-10-08"


def test_delivery_depends_on_the_kind_of_decision():
    # Tue 15 Sep + 4 = Sat 19 Sep: only a town's tax notice moves to Mon 21 Sep. Hesse keeps three days for its own law
    assert str(authority("2026-09-15", counts_from="posted_tax", state="NW").due) == "2026-10-21"
    assert str(authority("2026-09-04", counts_from="posted_social", state="HE").due) == "2026-10-08"


@pytest.mark.parametrize(
    ("rule", "laws"),
    [
        ("tax_objection", ["§ 122 (2) AO", "§ 355 (1) AO", "§ 108 (3) AO"]),
        ("tax_court_action", ["§ 122 (2) AO", "§ 47 (1) FGO", "§ 222 (2) ZPO"]),
        ("social_objection", ["§ 37 (2) SGB X", "§ 84 (1) SGG", "§ 26 (3) SGB X"]),
        ("social_court_action", ["§ 37 (2) SGB X", "§ 87 (1) SGG", "§ 64 (3) SGG"]),
        ("authority_objection", ["§ 41 (2) VwVfG or the state's own law", "§ 70 (1) VwGO", "§ 222 (2) ZPO"]),
        ("authority_court_action", ["§ 41 (2) VwVfG or the state's own law", "§ 74 (1) VwGO", "§ 222 (2) ZPO"]),
    ],
)
def test_the_law_shown_fits_the_remedy(rule, laws):
    # Sun 6 Sep + 4 = Thu 10 Sep; 10 Oct is a Saturday
    steps = authority("2026-09-06", rule=rule, state="NW").steps
    assert [step.law.name for step in steps if step.law] == laws
    assert str(steps[-1].day) == "2026-10-12"


def test_another_day_is_not_taken_for_the_delivery():
    with pytest.raises(LawError, match="letter_date null"):
        receipt("dismissal_court_action", "2026-12-10", "2026-12-24")  # the job's last day, two weeks' notice
    with pytest.raises(LawError, match="letter_date null"):
        authority("2026-12-10", "2027-03-31")
    assert due("enforcement_order_objection", event="2026-12-14") == "2026-12-28"  # served long after its date


def test_a_late_arrival_does_not_change_an_authoritys_deadline():
    late = receipt("tax_objection", "2026-09-15", arrived="2026-09-30")
    assert str(late.due) == "2026-10-21"
    assert not late.depends_on_arrival
    assert any("later than the law assumes" in note for note in late.notes)


# Other letters count from the day they arrived


def test_dismissal():
    # Fri 11 Dec + 3 weeks = New Year's Day, then the weekend
    known = receipt("dismissal_court_action", "2026-12-10", arrived="2026-12-11", state="BE")
    assert str(known.due) == "2027-01-04"
    assert [step.law.name for step in known.steps if step.law] == ["§ 4 KSchG", "§ 193 BGB"]


def test_unknown_arrival_counts_from_the_letters_date():
    unknown = receipt("dismissal_court_action", "2026-12-07")
    assert str(unknown.due) == "2026-12-28"
    assert unknown.depends_on_arrival


def test_no_date_at_all_asks_for_the_arrival():
    open_date = receipt("dismissal_court_action")
    assert open_date.due is None
    assert open_date.depends_on_arrival
    assert due("dismissal_court_action", arrived="2026-12-07") == "2026-12-28"


def test_court_papers_count_from_the_envelope_not_the_arrival():
    assert due("payment_order_objection", "2026-12-15", "2026-12-19", arrived="2026-12-23") == "2027-01-04"


def test_rent_increase_ends_with_the_second_month():
    assert due("rent_increase_consent", arrived="2026-01-15") == "2026-03-31"
    assert due("rent_increase_consent", arrived="2025-08-29", state="NI") == "2025-11-03"  # Reformation Day, weekend


def test_inheritance():
    assert due("inheritance_renunciation", arrived="2026-11-20") == "2027-01-04"


# Before the end of something


@pytest.mark.parametrize(("ends", "expected"), [("2027-10-31", "2027-08-31"), ("2027-04-30", "2027-02-28")])
def test_landlords_notice(ends, expected):
    assert due("landlord_notice_objection", event=ends) == expected


def test_registering_as_job_seeking():
    assert due("register_as_job_seeking", "2026-12-10", "2027-09-30") == "2027-06-30"
    assert due("register_as_job_seeking", "2026-12-10", "2027-12-31") == "2027-09-30"
    # Less than three months left: three days from the day the reader heard of it, also on a weekend
    assert due("register_as_job_seeking", "2026-12-10", "2027-01-31") == "2026-12-13"
    assert due("register_as_job_seeking", "2026-12-10", "2027-01-31", arrived="2026-12-14") == "2026-12-17"


def test_fixed_term_job():
    assert due("fixed_term_court_action", "2026-12-10", "2027-03-31") == "2027-04-21"


@pytest.mark.parametrize(
    ("ends", "expected"), [("2027-06-30", "2027-03-31"), ("2027-02-28", "2026-11-30"), ("2026-12-31", "2026-09-30")]
)
def test_contract_notice(ends, expected):
    assert due("contract_notice", event=ends, period=(3, "months")) == expected


def test_counting_back_from_an_event():
    # The full period lies in between: the 14 days before 7 May start on 23 April, so 22 April is the last day
    assert due("letter_period_before", event="2027-05-07", period=(14, "days")) == "2027-04-22"
    assert due("letter_period_before", event="2027-01-14", period=(2, "weeks")) == "2026-12-30"
    assert due("letter_period_before", event="2026-10-06", period=(1, "months")) == "2026-09-05"
    assert due("letter_period_before", event="2027-02-28", period=(1, "months")) == "2027-01-27"
    assert due("letter_period_before", event="2026-10-06", period=(0, "days")) == "2026-10-05"
    assert due("energy_price_exit", event="2027-01-01") == "2026-12-31"


@pytest.mark.parametrize(
    ("event", "period", "expected"),
    [
        ("2027-02-24", (1, "business_days"), "2027-02-22"),  # Tuesday lies in between
        ("2027-02-23", (1, "business_days"), "2027-02-19"),  # Monday does, and the last day is no Sunday
        ("2027-02-23", (1, "werktage"), "2027-02-20"),
        ("2027-03-30", (1, "business_days"), "2027-03-24"),  # Easter: Thursday 25 March lies in between
        ("2026-12-29", (2, "business_days"), "2026-12-22"),  # 28 and 23 December do, but many banks rest on the 24th
    ],
)
def test_counting_back_in_working_days(event, period, expected):
    assert due("letter_period_before", event=event, period=period, state="NW") == expected


def test_a_holiday_that_only_some_towns_have_never_makes_a_date_later():
    # 15 August is one in Munich, but not in all of Bavaria
    assert due("letter_period_before", event="2028-08-17", period=(3, "werktage"), state="BY") == "2028-08-11"
    facts = {"event": "2028-08-14", "period": (1, "werktage"), "counts_from": "event"}
    assert due("letter_period", state="BY", **facts) == "2028-08-15"


# What the letter says itself


def test_printed_date_never_moves():
    assert due("printed_date", "2026-12-10", "2026-12-26") == "2026-12-26"


@pytest.mark.parametrize(
    ("period", "start", "expected"),
    [
        ((14, "days"), "2026-09-12", "2026-09-28"),  # 26 Sep is a Saturday
        ((1, "months"), "2026-03-31", "2026-04-30"),  # no 31 April
        ((1, "end_of_month"), "2026-11-20", "2026-12-31"),
        ((3, "werktage"), "2026-12-23", "2026-12-29"),  # 24, 28, 29: Christmas and Sunday don't count
        ((3, "business_days"), "2026-12-23", "2026-12-29"),
        ((3, "werktage"), "2026-09-10", "2026-09-14"),  # Saturday counts
        ((3, "business_days"), "2026-09-10", "2026-09-15"),  # Saturday doesn't
    ],
)
def test_period_in_the_letter(period, start, expected):
    assert due("letter_period", event=start, period=period, counts_from="event") == expected


def test_a_seized_account():
    # Served on the bank on Tue 12 Jan: changed by Fri 12 Feb, and the bank has until the fourth business day
    assert due("account_seized", "2027-01-13", "2027-01-12") == "2027-02-08"
    assert due("account_seized", "2027-01-15", "2027-01-14") == "2027-02-08"  # Sunday 14 Feb doesn't move
    assert due("account_seized", "2026-11-25", "2026-11-24") == "2026-12-17"  # many banks rest on 24 December


@pytest.mark.parametrize(
    ("cited", "url"),
    [
        ("§ 66 (2) SGG", "https://www.gesetze-im-internet.de/sgg/__66.html"),
        ("§§ 58, 70 Abs. 2 Satz 1 VwGO", "https://www.gesetze-im-internet.de/vwgo/__58.html"),
        ("§ 569 (3) Nr. 2 BGB", "https://www.gesetze-im-internet.de/bgb/__569.html"),
        ("§ 12 SächsKAG, § 122 AO", "https://www.gesetze-im-internet.de/ao_1977/__122.html"),
        ("§ 312 g Abs. 1 BGB", "https://www.gesetze-im-internet.de/bgb/__312g.html"),
        ("§ 12 SächsKAG", None),
        ("§ 41 (2) VwVfG NRW", None),
        ("§ 1 VVG-InfoV", None),
        ("Art. 246 EGBGB", None),
    ],
)
def test_a_law_that_claude_names(cited, url):
    # Thu 14 Jan + 4 = Mon 18 Jan 2027; a year later is a Tuesday
    facts = {"law": cited, "period": (1, "years"), "counts_from": "posted_social"}
    found = receipt("other_law", "2027-01-14", **facts)
    assert str(found.due) == "2028-01-18"
    assert (found.steps[-1].law.name, found.steps[-1].law.url) == (cited, url)
    assert "Claude named the law" in found.notes[-1]


def test_a_law_that_may_not_move_the_last_day():
    facts = {"law": "§ 45 WEG", "counts_from": "event", "period": (1, "months")}
    assert "Be ready before the weekend" in receipt("other_law", event="2027-03-18", **facts).notes[0]
    assert len(receipt("other_law", event="2027-03-19", **facts).notes) == 1


def test_every_rule_links_its_law():
    laws = [found for rule in RULES.values() for found in (rule.law, rule.moves, rule.lead_law) if found]
    assert all(found.url for found in laws)
    assert law("§ 122 (2) AO").url == "https://www.gesetze-im-internet.de/ao_1977/__122.html"


# What can go wrong


@pytest.mark.parametrize(
    ("rule", "facts"),
    [
        ("tax_objection", {}),
        ("authority_objection", {"letter": "2026-09-01"}),
        ("printed_date", {}),
        ("fixed_term_court_action", {}),
        ("letter_period", {"letter": "2026-09-01", "period": (2, "weeks")}),
        ("letter_period", {"letter": "2026-09-01", "counts_from": "delivered"}),
        ("letter_period", {"counts_from": "delivered"}),  # not only once the day of arrival is known
        ("letter_period", {"letter": "2026-09-01", "counts_from": "delivered", "period": (9000, "days")}),
        ("letter_period", {"letter": "2026-09-01", "counts_from": "delivered", "period": (-3, "days")}),
        ("contract_notice", {"event": "2026-12-31"}),
        ("letter_period_before", {"event": "2026-12-31", "period": (1, "end_of_month")}),
        ("account_seized", {"letter": "2026-09-01"}),
        ("other_law", {"letter": "2026-09-01", "counts_from": "delivered", "period": (1, "months")}),
        ("other_law", {"letter": "2026-09-01", "counts_from": "delivered", "period": (1, "months"), "law": "maybe"}),
    ],
)
def test_missing_facts_are_an_error(rule, facts):
    with pytest.raises(LawError):
        receipt(rule, **facts)


@pytest.mark.parametrize("rule", RULES)
def test_a_later_arrival_never_gives_an_earlier_date(rule):
    """And a claim that once gave a date never fails later, whatever arrival day the reader enters."""
    facts = {"letter": "2026-09-01", "event": "2027-03-31", "period": (3, "weeks"), "counts_from": "delivered"}
    facts |= {"law": "§ 517 ZPO"}
    if RULES[rule].counts_from not in ("event", "back_from_event", "back_from_end") and rule != "printed_date":
        facts["event"] = None
    days = [date(2026, 8, 20) + timedelta(days) for days in range(0, 400, 7)]
    dates = [receipt(rule, arrived=str(day), **facts).due for day in days]
    assert None not in dates
    if rule != "register_as_job_seeking":  # three months before, or three days after hearing of it
        assert dates == sorted(dates)


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("unit", ["werktage", "business_days"])
def test_counting_back_leaves_that_many_working_days(state, unit):
    def works(day):
        return add(day - timedelta(1), 1, unit, state) == day

    for offset in range(0, 366, 3):
        start = date(2026, 1, 1) + timedelta(offset)
        last = before(start, 5, unit, state)
        between = [last + timedelta(days) for days in range(1, (start - last).days)]
        assert works(last)
        assert 5 <= sum(map(works, between)) <= 7  # more only around a day that may not count
