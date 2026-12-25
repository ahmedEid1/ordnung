"""Working days, public holidays and adding periods to dates (§§ 187, 188, 193 BGB)."""

from calendar import monthrange
from datetime import date, timedelta
from functools import cache
from typing import Literal, get_args

import holidays

State = Literal["BW", "BY", "BE", "BB", "HB", "HH", "HE", "MV", "NI", "NW", "RP", "SL", "SN", "ST", "SH", "TH"]
STATES: tuple[State, ...] = get_args(State)
Unit = Literal["days", "weeks", "months", "years", "werktage", "business_days", "end_of_month"]

SATURDAY, SUNDAY = 5, 6


@cache
def _calendar(state: State | None, categories: tuple[str, ...] = ("public",)) -> holidays.HolidayBase:
    # Without a state only the nationwide holidays count.
    return holidays.country_holidays("DE", subdiv=state, language="en_US", categories=categories)


def holiday(day: date, state: State | None) -> str | None:
    """The public holiday on ``day`` in ``state``, if there is one."""
    return _calendar(state).get(day)


def day_off(day: date, state: State | None) -> str | None:
    """Why nothing can fall due on ``day``: the holiday's name, "Saturday" or "Sunday"."""
    name = holiday(day, state)
    if name is None and day.weekday() >= SATURDAY:
        name = f"{day:%A}"
    return name


def next_working_day(day: date, state: State | None) -> date:
    while day_off(day, state):
        day += timedelta(days=1)
    return day


def _works(day: date, unit: Unit, state: State | None) -> bool:
    """*Werktage* are Monday to Saturday, business days Monday to Friday, both without public holidays."""
    return day.weekday() <= (SATURDAY if unit == "werktage" else SATURDAY - 1) and not holiday(day, state)


def _works_everywhere(day: date, unit: Unit, state: State | None) -> bool:
    """Leaves out holidays that only some towns of the state have, and the two days on which many banks rest."""
    bank_holiday = unit == "business_days" and day.month == 12 and day.day in (24, 31)
    return _works(day, unit, state) and not bank_holiday and day not in _calendar(state, ("public", "catholic"))


def _last_of_month(year: int, month: int) -> int:
    return monthrange(year, month)[1]


def _add_months(day: date, months: int) -> date:
    """The day with the same number, or the month's last day when it has none (§ 188 (3) BGB)."""
    year, month0 = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month0 + 1, min(day.day, _last_of_month(year, month0 + 1)))


def add(day: date, amount: int, unit: Unit, state: State | None) -> date:
    """The day a period of ``amount`` ``unit`` ends that was set off by an event on ``day``.

    The event's own day isn't counted (§ 187 (1) BGB). ``end_of_month`` is the last day of the month ``amount``
    months later.
    """
    match unit:
        case "days":
            return day + timedelta(days=amount)
        case "weeks":
            return day + timedelta(weeks=amount)
        case "months":
            return _add_months(day, amount)
        case "years":
            return _add_months(day, 12 * amount)
        case "end_of_month":
            later = _add_months(day.replace(day=1), amount)
            return later.replace(day=_last_of_month(later.year, later.month))
        case "werktage" | "business_days":
            while amount:
                day += timedelta(days=1)
                amount -= _works(day, unit, state)
            return day


def before(start: date, amount: int, unit: Unit, state: State | None) -> date:
    """The last day after which a full period still lies before ``start`` begins (§§ 187, 188 BGB backwards).

    A day that may not count as a working day is skipped here: counting back, that is the earlier and safe answer.
    """
    if unit in ("werktage", "business_days"):
        amount += 1  # the last day is itself a working day
        while amount:
            start -= timedelta(days=1)
            amount -= _works_everywhere(start, unit, state)
        return start
    return add(start, -amount, unit, state) - timedelta(days=1)
