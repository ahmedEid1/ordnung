"""Which days a letter's own period in working days counts, when the letter itself says so (§ 186 BGB).

Working days are Monday to Friday, *Werktage* Monday to Saturday, both without public holidays
(:mod:`ordnung.rules.calendar_de`); 24 and 31 December count. That is how a period is read when the letter says no
more: the law's rules for counting interpret a period, they don't forbid whoever sets it to say how it counts
(§ 186 BGB). A bank whose *Bankarbeitstage* leave out Heiligabend and Silvester, a nursery whose Christmas closure "is
not counted", an office for which Saturday is no *Werktag* gives the person the longer period it writes.

:mod:`ordnung.ingest.day_definitions` finds such a definition in the letter's visible text; here is what it says
(:class:`DayDefinition`) and which of them is about a period (:func:`own_days`). Leaving days out moves the end of a
period later, so a **doubt** — a definition not read in full, one that stands elsewhere in the letter, one that leaves
out more than a month (:data:`MOST_LEFT_OUT`) — keeps whatever gives the earlier date (:func:`counted_with`):
:mod:`ordnung.rules.deadlines` then says so and asks the person to check.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Final, Literal, NamedTuple

from ordnung.models import PeriodUnit
from ordnung.rules import calendar_de

#: The days a definition may leave out of a year and still be believed: a month. Christmas and a summer closure
#: together stay below it; a letter that leaves out more is misread, or sets out to make a real deadline look far off.
MOST_LEFT_OUT: Final = 31


@dataclass(frozen=True)
class DaySpan:
    """A day, or a stretch of days, a letter leaves out of its count, both ends included: in the year the letter
    writes, or — ``yearly``, written without one — in every year, also over its turn ("24.12. bis 01.01.": ``last``
    then lies in the year after ``first``)."""

    first: date
    last: date
    yearly: bool = False

    @property
    def length(self) -> int:
        """How many days it is long."""
        return (self.last - self.first).days + 1

    def to_the_day_before(self) -> DaySpan | None:
        """The same days without the last one ("bis ausschließlich 04.01."), ``None`` when none is left."""
        return replace(self, last=self.last - timedelta(days=1)) if self.last > self.first else None

    def covers(self, day: date) -> bool:
        """Whether ``day`` is one of them."""
        if not self.yearly:
            return self.first <= day <= self.last
        at = (day.month, day.day)
        first, last = (self.first.month, self.first.day), (self.last.month, self.last.day)
        return first <= at <= last if self.first.year == self.last.year else at >= first or at <= last


@dataclass(frozen=True)
class MovingDay:
    """A day of each year that moves with Easter and is no public holiday ("Rosenmontag"): so many days after Good
    Friday (``offset``, negative before it)."""

    offset: int

    @property
    def length(self) -> int:
        """One day."""
        return 1

    def covers(self, day: date) -> bool:
        """Whether ``day`` is that day of its year."""
        return day == calendar_de.good_friday(day.year) + timedelta(days=self.offset)


LeftOut = DaySpan | MovingDay


@dataclass(frozen=True)
class DefinedPeriod:
    """A period in working days a definition may be about: its length and the sentence that states it
    (:func:`plain_words`). ``beside``: the definition stands in that sentence or right beside it, so it is about this
    period (``False``: only elsewhere in the letter; ``None``: it isn't about it, but another period of this length is —
    a quote that fits both is certainly about neither). ``only``: the letter states a period of this length nowhere
    else."""

    amount: int
    unit: PeriodUnit
    sentence: str
    beside: bool | None
    only: bool


@dataclass(frozen=True)
class DayDefinition:
    """What a letter says about the days its period counts: the days ``left_out``, whether ``saturdays`` count
    (``None``: it doesn't say) and the letter's own ``words``. ``unread``: it names days, or a condition, that code
    couldn't read — ``days_read``: but every day it names was read, so that when these change nothing, nothing can."""

    words: str
    periods: tuple[DefinedPeriod, ...]
    left_out: tuple[LeftOut, ...] = ()
    saturdays: bool | None = None
    unread: bool = False
    days_read: bool = False


#: Why a definition may not move a date later: its days not read (``unread``) or only its other words (``unclear``), not
#: beside the period, more than a month of days — or a period the law sets or a court, which the sender can't count its own
#: way (:mod:`ordnung.rules.deadlines`).
Doubt = Literal["unread", "unclear", "elsewhere", "too_many", "law"]


class OwnDays(NamedTuple):
    """What the letter says about the days one of its periods counts (:func:`own_days`)."""

    words: str
    left_out: tuple[LeftOut, ...]
    saturdays: bool | None
    doubt: Doubt | None = None


def plain_words(text: str) -> str:
    """A sentence as its words alone, folded, so that a quote is found in it whatever its quotes, dashes and line
    ends look like."""
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def own_days(
    definitions: Iterable[DayDefinition], amount: int, unit: PeriodUnit, quote: str | None
) -> OwnDays | None:
    """What the letter says about the days a period of ``amount`` ``unit`` counts, else ``None``: the definitions
    that are about the period its to-do quotes (``quote``) — whose sentence holds the quote or stands in it, or the
    only one of this length in the letter — taken together. One right beside the period settles it; one elsewhere in
    the letter is a doubt, as are two that say the opposite of each other."""
    words = plain_words(quote or "")
    if unit not in ("business_days", "werktage") or not words:
        return None
    beside: list[DayDefinition] = []
    elsewhere: list[DayDefinition] = []
    for definition in definitions:
        about = [
            period
            for period in definition.periods
            if (period.amount, period.unit) == (abs(amount), unit)
            and (period.only or words in period.sentence or period.sentence in words)
        ]
        if any(period.beside is not None for period in about):
            (beside if all(period.beside for period in about) else elsewhere).append(definition)
    found = beside or elsewhere
    if not found:
        return None
    left_out = tuple(dict.fromkeys(days for definition in found for days in definition.left_out))
    saturdays = {definition.saturdays for definition in found} - {None}
    doubt: Doubt | None = None
    if sum(days.length for days in left_out) > MOST_LEFT_OUT:
        doubt = "too_many"
    elif len(saturdays) > 1 or any(one.unread and not one.days_read for one in found):
        doubt = "unread"
    elif any(definition.unread for definition in found):
        doubt = "unclear"
    elif not beside:
        doubt = "elsewhere"
    said = dict.fromkeys(definition.words for definition in found)
    return OwnDays(
        " … ".join(one for one in said if not any(one in other and one != other for other in said)),
        left_out,
        saturdays.pop() if len(saturdays) == 1 else None,
        doubt,
    )


def counted_with(own: OwnDays, unit: PeriodUnit, *, backward: bool) -> tuple[PeriodUnit, tuple[LeftOut, ...]]:
    """The unit and the days left out a period is counted with. Without a doubt, all the letter says: Saturday
    counted or not makes ``werktage`` of ``business_days`` or the other way round. In doubt only what makes the date
    earlier: counted forward a Saturday more, counted ``backward`` days or Saturdays left out — never a month of
    them."""
    saturdays, left_out = own.saturdays, own.left_out
    if own.doubt is not None:
        saturdays = saturdays if saturdays is not backward else None
        left_out = left_out if backward and own.doubt != "too_many" else ()
    if saturdays is not None:
        unit = "werktage" if saturdays else "business_days"
    return unit, left_out
