"""Which days a letter's own period in working days counts, when the letter itself says so (§ 186 BGB).

Working days are Monday to Friday, *Werktage* Monday to Saturday, both without public holidays
(:mod:`ordnung.rules.calendar_de`); 24 and 31 December count. That is how a period is read when the letter says no
more: the law's rules for counting interpret a period, they don't forbid whoever sets it to say how it counts
(§ 186 BGB). A bank whose *Bankarbeitstage* leave out Heiligabend and Silvester, a nursery whose Christmas closure "is
not counted", an office for which Saturday is no *Werktag* gives the person the longer period it writes.

:mod:`ordnung.ingest.day_definitions` reads what the letter says about each of its periods (:class:`DayDefinition`);
:func:`own_days` picks the one a to-do quotes. Leaving days out moves the end of a period later, so any **doubt**
(:data:`Doubt`) keeps whatever gives the earlier date (:func:`counted_with`): :mod:`ordnung.rules.deadlines` then says
so and asks the person to check.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from typing import Final, Literal

from ordnung.models import PeriodUnit

#: The days a definition may leave out of a year and still be believed: a month. Christmas and a summer closure
#: together stay below it; a letter that leaves out more is misread, or sets out to make a real deadline look far off.
MOST_LEFT_OUT: Final = 31

#: Why what a letter says may not move a date later: it holds a day code can't read (``unread``); its days are read, but
#: not its words in full (``unclear``); it is read, but not clearly about this period (``elsewhere``); it leaves out more
#: than a month (``too_many``); the law, a court or an agreement may set the period, which a sender can't count its own
#: way (``law``, :mod:`ordnung.rules.deadlines`).
Doubt = Literal["unread", "unclear", "elsewhere", "too_many", "law"]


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

    def covers(self, day: date) -> bool:
        """Whether ``day`` is one of them."""
        if not self.yearly:
            return self.first <= day <= self.last
        at = (day.month, day.day)
        first, last = (self.first.month, self.first.day), (self.last.month, self.last.day)
        return first <= at <= last if self.first.year == self.last.year else at >= first or at <= last


@dataclass(frozen=True)
class DayDefinition:
    """A period in working days a letter states — its length and its ``sentence`` (:func:`plain_words`) — and what the
    letter says about the days it counts: the days ``left_out``, whether ``saturdays`` count (``None``: it doesn't
    say), in the letter's own ``words`` (empty when it says nothing of this period)."""

    amount: int
    unit: PeriodUnit
    sentence: str
    words: str = ""
    left_out: tuple[DaySpan, ...] = ()
    saturdays: bool | None = None
    doubt: Doubt | None = None


def plain_words(text: str) -> str:
    """A sentence as its words alone, folded, so that a quote is found in it whatever its quotes, dashes and line
    ends look like."""
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def own_days(
    definitions: Iterable[DayDefinition], amount: int, unit: PeriodUnit, quote: str | None
) -> DayDefinition | None:
    """What the letter says about the days a period of ``amount`` ``unit`` counts, else ``None``: the letter's only
    period of this length, or the one whose sentence holds the to-do's ``quote`` or stands in it. A quote that fits two
    of which the letter says different things is a doubt."""
    words = plain_words(quote or "")
    if not words:
        return None
    same = [one for one in definitions if (one.amount, one.unit) == (abs(amount), unit)]
    if len(same) > 1:
        same = [one for one in same if words in one.sentence or one.sentence in words]
    own = next((one for one in same if one.words), None)
    if own is None:
        return None
    if len({(one.left_out, one.saturdays, one.doubt) for one in same}) > 1:
        own = replace(own, doubt=own.doubt or "elsewhere")
    if sum(days.length for days in own.left_out) > MOST_LEFT_OUT:
        own = replace(own, doubt="too_many")
    return own


def counted_with(
    own: DayDefinition, unit: PeriodUnit, *, backward: bool
) -> tuple[PeriodUnit, tuple[DaySpan, ...]]:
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
