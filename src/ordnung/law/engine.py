"""The calculator: from the facts of a letter to a date, with every step and the law behind it.

Where the facts leave more than one day possible, it takes the earliest: a date that is too early costs nothing.
"""

import re
from collections.abc import Callable
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from .calendar import STATES, State, Unit, add, before, day_off, next_working_day
from .rules import RULES, CountsFrom, Law, Period, Rule, RuleId, law


class LawError(ValueError):
    """The facts don't give a date; the message says what is wrong, for whoever supplied them."""


class ClaimPeriod(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    amount: int
    unit: Unit = Field(
        description="werktage: Monday to Saturday. business_days: Arbeitstage, Bankarbeitstage, Monday to Friday. "
        "end_of_month: the last day of the month that many months later ('Ende des Folgemonats': 1)."
    )


class Claim(BaseModel):
    """What a letter says about one deadline: the rule that applies and the facts it needs, never the date itself."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    rule: RuleId
    letter_date: date | None = Field(
        description="The date printed on the letter, or the day it says it was posted, if later."
    )
    event_date: date | None = Field(
        description="The other day the rule counts from, where the rule asks for one. For a letter that was formally "
        "served or handed over: the delivery day written on it or its envelope. Otherwise null."
    )
    period: ClaimPeriod | None = Field(
        description="Only for letter_period, letter_period_before, contract_notice and other_law."
    )
    law: str | None = Field(description="Only for other_law: the provision, such as '§ 66 (2) SGG'.")
    counts_from: CountsFrom | None = Field(
        description="For letter_period, other_law, authority_objection and authority_court_action; else only "
        "delivered, if an authority's decision was formally served. posted_*: 'nach Bekanntgabe'. delivered: 'nach "
        "Zugang/Erhalt/Zustellung'. event: the invoice date, the letter's date or another day (give event_date). "
        "back_from_event: counted backwards from event_date."
    )
    state: State | None = Field(
        description="The Land whose holidays count: the one the authority or court is in; for a payment to a company, "
        "the reader's; for any other letter from an employer, landlord or company, only a Land that both sides are in. "
        "Null if the letter doesn't show it."
    )


class Step(BaseModel):
    """One step of the calculation: what happened, the day it leads to, and the law that says so."""

    text: str
    day: date
    law: Law | None = None


class Receipt(BaseModel):
    """A deadline and how it came about."""

    due: date | None  #: None: the day the letter arrived is needed first
    steps: list[Step]
    notes: list[str]
    depends_on_arrival: bool  #: the day it arrived changes this date


def compute(claim: Claim, arrived_on: date | None = None) -> Receipt:
    """The deadline ``claim`` leads to; ``arrived_on``: the day the reader says the letter arrived."""
    return _Calculation(claim, arrived_on).run()


# When an authority's posted letter counts as delivered
_POSTED: dict[CountsFrom, Law] = {
    "posted_tax": law("§ 122 (2) AO"),
    "posted_social": law("§ 37 (2) SGB X"),
    "posted_authority": law("§ 41 (2) VwVfG or the state's own law"),
}

# How many days after posting an authority's letter counts as delivered: three until the end of 2024, then four.
# The states changed their own laws at different times, and Hesse keeps three. (Saarland's law couldn't be read:
# three, the earlier date.)
_FOUR_DAYS_FROM = date(2025, 1, 1)
_FOUR_DAYS_LATER: dict[State, date] = {"BW": date(2025, 2, 7), "HH": date(2025, 5, 14)}
_THREE_DAYS: set[State | None] = {"HE", "SL", None}  # None: the state isn't known

_LONGEST: dict[Unit, int] = {
    "days": 1100,
    "werktage": 800,
    "business_days": 800,
    "weeks": 160,
    "months": 36,
    "end_of_month": 36,
    "years": 3,
}


class _Calculation:
    def __init__(self, claim: Claim, arrived_on: date | None) -> None:
        self.claim, self.arrived_on = claim, arrived_on
        self.rule: Rule = RULES[claim.rule]
        self.law = self.rule.law
        self.steps: list[Step] = []
        self.notes: list[str] = []
        self.depends_on_arrival = False

    def run(self) -> Receipt:
        due = self._due()
        if self.rule.advice:
            self.notes.append(self.rule.advice)
        return Receipt(
            due=due,
            steps=self.steps,
            notes=self.notes,
            depends_on_arrival=self.depends_on_arrival,
        )

    def _due(self) -> date | None:
        if self.claim.rule == "printed_date":
            return self._step("Date printed in the letter", self._event())
        if self.claim.rule == "register_as_job_seeking":
            return self._register_as_job_seeking()
        counts_from = self.rule.counts_from
        if counts_from is None or (counts_from in _POSTED and self.claim.counts_from == "delivered"):
            counts_from = self.claim.counts_from
        if counts_from is None:
            raise LawError(f"{self.claim.rule} needs counts_from: what does the period count from?")
        if self.claim.rule == "other_law":
            if not re.search(r"\d", self.claim.law or ""):
                raise LawError("other_law needs law: the provision that sets the period.")
            self.law = law(self.claim.law or "")
        if counts_from in ("back_from_event", "back_from_end"):
            return self._backwards(starts=counts_from == "back_from_event")
        start: Callable[[], date | None] = {
            "posted_tax": self._deemed_delivery,
            "posted_social": self._deemed_delivery,
            "posted_authority": self._deemed_delivery,
            "delivered": lambda: self._delivery(self.claim.event_date),
            "event": lambda: self._step("The period starts after this day", self._event()),
        }[counts_from]
        self.counts_from = counts_from
        self._period()  # complains now, not only once the day of arrival is known
        day = start()
        return None if day is None else self._forwards(day)

    # where a period starts

    def _event(self) -> date:
        if self.claim.event_date is None:
            raise LawError(f"{self.claim.rule} needs event_date.")
        return self.claim.event_date

    def _deemed_delivery(self) -> date | None:
        """An authority's letter counts as delivered some days after posting, whenever it really arrived."""
        if self.claim.event_date:
            return self._delivery(self.claim.event_date)
        posted, state = self.claim.letter_date, self.claim.state
        if posted is None:
            raise LawError(f"{self.claim.rule} needs letter_date, the day the letter was posted.")
        self._step("Letter dated", posted)
        general = self.counts_from == "posted_authority"
        four_from = _FOUR_DAYS_LATER.get(state, _FOUR_DAYS_FROM) if general and state else _FOUR_DAYS_FROM
        days = 3 if posted < four_from or (general and state in _THREE_DAYS) else 4
        day = add(posted, days, "days", None)
        self._step(f"Counts as delivered on day {days} after posting", day, _POSTED[self.counts_from])
        if self.counts_from == "posted_tax":  # only tax law moves the day of delivery (BFH IX R 68/98)
            day = self._moved(day, law("§ 108 (3) AO"))
        elif general and state is None and posted >= _FOUR_DAYS_FROM:
            self.notes.append("The state isn't known, so this counts three days, as in Hesse. Mostly it is four.")
        if self.arrived_on and self.arrived_on > day:
            self.notes.append(
                "It arrived later than the law assumes. That can give you more time only if you can prove it, so "
                "keep to this date."
            )
        return day

    def _delivery(self, written: date | None) -> date | None:
        """The day a letter reached the reader: written on it, told by the reader, or at the earliest its own date."""
        if written:
            sent = self.claim.letter_date
            if sent and written >= add(sent, 14, "days", None):
                raise LawError(
                    "event_date is long after letter_date. If the letter says it was delivered that day, call again "
                    "with letter_date null; if event_date is another day, call again with event_date null."
                )
            return self._step("Delivered, as written on the letter", written)
        self.depends_on_arrival = True
        if self.arrived_on:
            return self._step("Arrived, as you said", self.arrived_on)
        if self.claim.letter_date:
            return self._step("Letter dated, so it can't have arrived earlier", self.claim.letter_date)
        self.notes.append("Enter the day the letter arrived to get the date.")
        return None

    # counting

    def _period(self) -> Period:
        given = self.claim.period
        period = self.rule.period or (Period(given.amount, given.unit) if given else None)
        if period is None:
            raise LawError(f"{self.claim.rule} needs period.")
        if not 0 <= period.amount <= _LONGEST[period.unit]:
            raise LawError(f"A period of {_words(period)} can't be right.")
        return period

    def _forwards(self, start: date) -> date:
        period = self._period()
        end = add(start, *period, self.claim.state)
        self._step(f"{_words(period)} later", end, self.law)
        if self.rule.lead:
            day = self._before(add(end, 1, "days", None), self.rule.lead)
            return self._step(f"{_words(self.rule.lead)} earlier, as it can take that long", day, self.rule.lead_law)
        due = self._moved(end, self.rule.moves) if self.rule.moves else end
        if due != end and self.claim.rule == "other_law":
            self.notes.append("Be ready before the weekend or holiday: a few laws don't move the last day.")
        return due

    def _backwards(self, *, starts: bool) -> date:
        event, period = self._event(), self._period()
        if period.unit == "end_of_month":
            raise LawError("end_of_month can't be counted backwards. Use months or days.")
        self._step("The event is on" if starts else "It ends on", event)
        day = self._before(event if starts else add(event, 1, "days", None), period)
        text = "The last day before" if starts else "The last day"
        return self._step(f"At least {_words(period)} before" if period.amount else text, day, self.law)

    def _before(self, start: date, period: Period) -> date:
        states = [self.claim.state] if self.claim.state else STATES
        return min(before(start, *period, state) for state in states)

    def _register_as_job_seeking(self) -> date | None:
        """Three months before the job ends; where that day had passed when the letter came, within three days."""
        self.depends_on_arrival = True
        learned = self.arrived_on or self.claim.letter_date
        if self.claim.event_date:
            by = self._backwards(starts=False)
            if learned is None or learned <= by:
                return by
            self.steps.clear()
        arrival = self._delivery(None)
        return arrival and self._step("Within 3 days", add(arrival, 3, "days", None), self.law)

    def _moved(self, day: date, source: Law) -> date:
        """A day on a weekend or public holiday moves to the next working day."""
        if off := day_off(day, self.claim.state):
            day = next_working_day(day, self.claim.state)
            self._step(f"Moved on: {off}", day, source)
        return day

    def _step(self, text: str, day: date, source: Law | None = None) -> date:
        self.steps.append(Step(text=text, day=day, law=source))
        return day


def _words(period: Period) -> str:
    amount, unit = period
    if unit == "end_of_month":
        return f"End of the month, {amount} month{'s' * (amount != 1)}"
    name = {"werktage": "working days", "business_days": "business days"}.get(unit, unit)
    return f"{amount} {name.removesuffix('s') if amount == 1 else name}"
