"""A weekday that does not fit its date: "Mittwoch, 21.05.2026", though 21 May 2026 is a Thursday (SPEC § 8 stage 6).

A letter that writes a weekday beside a date says the same day twice. When the calendar says they are two different
days, one of them is wrong — a date typed wrong, a weekday copied from last year's letter — and nothing on the letter
tells which. The reading takes the date, so a person who should have come on Wednesday would learn of it on Thursday.
This module checks, in code and on the letter's own text, the date of every to-do:

* :func:`find_slip` (verify stage) looks at the weekday right beside the to-do's date where its sentence stands: before
  it ("Mittwoch, den 21.05.2026", "Mi., 21.05.2026", "Wed 21 May 2026", "Wednesday" on the line or in the cell above)
  or after it ("21.05.2026 (Mittwoch)", "21 May 2026, a Wednesday"), in German or English, in full or cut short, with
  the date in any form :mod:`~ordnung.ingest.written_dates` reads. A weekday belongs to a date only when nothing but
  punctuation, an article or a "Datum:" label stands between them. Never

  - a date without its year (which year's calendar?) or one that reads two ways (03/05/2026);
  - a weekday of a list or a range ("Mo, Di", "Montag bis Mittwoch"), of a series ("jeden Mittwoch") or of opening
    hours ("Sprechzeiten: Mi" above the date, "21.05.2026, Mi 9-12 Uhr");
  - a weekday between two dates that fits the other one, or stands on the other one's line (a table of days);
  - a date elsewhere in the letter that is not the to-do's: its mismatch says nothing about this one. An appointment's
    own day may stand in its sentence without a weekday and in the block below with one: any place the letter writes
    that day counts for it;
  - a recurring to-do, money coming in, or a to-do whose sentence was not found on the page (an uncertain reading is
    "Please check" already).
* :func:`settle_slip` (compute stage) keeps the **earlier** of the date as printed and the nearest day that carries the
  printed weekday, as the app does for any two dates that disagree (:mod:`~ordnung.ingest.conflicts`; rule
  ``conflicting_dates``): the receipt says what the letter writes, which weekday the date really is and which day the
  weekday names, its confidence is ``low`` and the to-do is "Please check". Acting by the earlier day is on time for a
  payment or a deadline; for an appointment only the sender knows the day, so the note says to ask before the earlier
  one. A day on or before the letter's own date can't be meant: the next one with that weekday is named then. An
  appointment is never moved to a day already over (it would hide the one still to come).
* :func:`start_slips` and :func:`settle_start` do the same for the day a **period counts from** ("innerhalb von zwei
  Wochen ab Mittwoch, dem 21.05.2026", the server's note "Zugestellt am Mittwoch, den 21.05.2026", a posting day, the
  letter's own date, the end of a job): counted from the date as printed, the deadline would end up to three days late
  when the weekday is the right one. The whole letter is looked at once, whatever sentence a to-do quotes: a date it
  writes with the wrong weekday and nowhere with the right one. The letter's own date only on one line (opening hours
  stand above it). :func:`moved_start` gives the same facts with that day moved, the to-do is counted again, and a
  start that makes no difference to its date is never mentioned.

The rule only ever moves a date **earlier** than the one printed, so no wording in a letter can use it to push a
deadline back; the letter's hidden text is not read.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any

from ordnung.ingest.conflicts import (
    CONFLICTING_DATES,
    Settled,
    _history,
    _noun,
    _page_text,
    _step,
)
from ordnung.ingest.normalize import fold_punctuation
from ordnung.ingest.verify import PageInput, grade_reading, locate_quote
from ordnung.ingest.written_dates import DateMention, date_spans
from ordnung.models import ComputationReceipt, DateSpec, ExtractedItem, Grounding
from ordnung.rules import RuleContext, compute_due
from ordnung.rules.deadlines import parse_date
from ordnung.rules.explain import fmt_date, month_name

#: How a note that names two dates of the letter begins (:func:`~ordnung.ingest.conflicts.settle`).
_TWO_DATES = "The letter gives two dates"
_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
#: Weekday names in full, any case, by weekday (Monday = 0) …
_FULL = {
    **dict.fromkeys(("montag", "monday"), 0),
    **dict.fromkeys(("dienstag", "tuesday"), 1),
    **dict.fromkeys(("mittwoch", "wednesday"), 2),
    **dict.fromkeys(("donnerstag", "thursday"), 3),
    **dict.fromkeys(("freitag", "friday"), 4),
    **dict.fromkeys(("samstag", "sonnabend", "saturday"), 5),
    **dict.fromkeys(("sonntag", "sunday"), 6),
}
#: … and cut short, with a capital ("so", "do", "mi", "sat" and "sun" are words).
_SHORT = {
    **dict.fromkeys(("Mo", "Mon"), 0),
    **dict.fromkeys(("Di", "Tue", "Tues"), 1),
    **dict.fromkeys(("Mi", "Wed"), 2),
    **dict.fromkeys(("Do", "Thu", "Thur", "Thurs"), 3),
    **dict.fromkeys(("Fr", "Fri"), 4),
    **dict.fromkeys(("Sa", "Sat"), 5),
    **dict.fromkeys(("So", "Sun"), 6),
}
_SHORT_NAMES = "|".join(sorted((*_SHORT, *(name.upper() for name in _SHORT)), key=len, reverse=True))
#: A weekday's name on its own: never a holiday's ("Ostermontag", "Karfreitag") or a series' ("dienstags"), nor one end
#: of a range ("Mo-Fr"). A part of the day may hang on ("Dienstagvormittag").
_NAME = (
    rf"(?<![\w-])(?:(?i:(?:{'|'.join(_FULL)})(?:vormittag|nachmittag|mittag|morgen|abend)?)|(?:{_SHORT_NAMES})\b\.?)"
    r"(?![\w-])"
)
_WEEKDAY = re.compile(_NAME)
#: What may stand between a weekday and its date: at most one line's end or cell border, punctuation, an article, a
#: "Datum:" label ("Mittwoch, den 21.05.2026", "Wednesday the 21st of May 2026", "Mittwoch" over "21.05.2026",
#: "Tag: Mittwoch" over "Datum: 21.05.2026").
_SPACE = r"[^\S\n]*"
_JOIN = rf"{_SPACE}[,:|/(]?{_SPACE}(?:-{_SPACE})?\n?{_SPACE}[|(]?{_SPACE}"
_BEFORE = re.compile(rf"(?P<day>{_NAME})(?P<gap>{_JOIN}(?i:(?:den|dem|der|the|datum:?|date:?)\s{{1,3}})?)$")
_AFTER = re.compile(rf"^(?P<gap>{_JOIN}(?:an?\s|ein\s)?)(?P<day>{_NAME})")
#: After a weekday that follows its date, its cell or its part of the sentence ends, or a time of day comes: "21.05.2026
#: (Mi)", "21.05.2026, Mittwoch, 17:30 Uhr", never "21.05.2026, Mittwoch ist geschlossen" or "Mi 9-12 Uhr".
_ENDS = re.compile(
    rf"^{_SPACE}(?:$|[\n),.;|]|(?i:um|at|ab|gegen)\s+\d|\d{{1,2}}[:.]\d{{2}}(?!\d|{_SPACE}(?:-|(?i:bis|to)\b)))"
)
#: Two weekdays side by side are a list or a range.
_AND = r"[\s.,/&+|()-]{0,6}(?:(?i:und|bis|and|to|oder|or|sowie|through|until)\b[\s.]{0,3})?"
_LIST_BEFORE = re.compile(rf"{_NAME}{_AND}$")
_LIST_AFTER = re.compile(rf"^{_AND}{_NAME}")
#: A series' weekday, or a line that says when an office is open.
_SERIES = re.compile(r"(?i:\b(?:jede[nmrs]?|immer|jeweils|every|each|always)\s+(?:am\s+|on\s+)?)$")
_HOURS = re.compile(
    r"(?i:öffnungszeit|sprechzeit|sprechstunde|sprechtag|servicezeit|geöffnet|geschlossen|ruhetag|erreichbar|opening"
    r"|office\s+hours|\bhours\b|\bopen\b|\bclosed\b)"
)
#: How far around a date a weekday, and around the weekday what it belongs to, is looked for (characters).
_REACH = 48
_LINE_REACH = 160


@dataclass(frozen=True)
class WeekdaySlip:
    """A weekday the letter writes beside a date it does not fit: ``printed`` the date, ``weekday`` the day of the week
    written (Monday = 0), ``statement`` the letter's words, ``grounding`` how their page was read, ``one_line`` whether
    both stand on one line."""

    printed: date
    weekday: int
    statement: str
    grounding: Grounding = "verified"
    one_line: bool = True

    @property
    def before(self) -> date:
        """The last day with the printed weekday before the printed date."""
        return self.printed - timedelta(days=(self.printed.weekday() - self.weekday) % 7)

    @property
    def after(self) -> date:
        """The first day with the printed weekday after the printed date."""
        return self.before + timedelta(days=7)

    def nearest(self, ctx: RuleContext) -> date:
        """The day with the printed weekday nearest to the printed date — the next one when that day is on or before the
        letter's own date (:func:`~ordnung.ingest.conflicts._history`): no letter sets a day that is over."""
        first, second = sorted((self.before, self.after), key=lambda day: abs((day - self.printed).days))
        return second if _history(first, ctx) else first


@dataclass(frozen=True)
class _Place:
    """A place the letter writes a date in full, with the weekday beside it: ``None`` without one, ``fits`` when a
    weekday there is the date's own."""

    day: date
    page: int
    start: int
    end: int
    fits: bool
    slip: WeekdaySlip | None


# --------------------------------------------------------------------------------------------------
# Finding it (verify stage)
# --------------------------------------------------------------------------------------------------


def _number(name: str) -> int:
    """The weekday a name means (Monday = 0): in full by its first letters ("Dienstagabend"), or cut short."""
    plain = name.rstrip(".")
    short = _SHORT.get(plain.capitalize())
    if short is not None:
        return short
    folded = plain.casefold()
    return next(number for full, number in _FULL.items() if folded.startswith(full))


def _belongs(text: str, start: int, end: int, name: str, gap: str, *, before: bool) -> bool:
    """Whether the weekday ``name`` at ``text[start:end]`` is one day's, and the date's beside it (``before``: it stands
    before its date, else after): no list, range or series, no line of opening hours, and no other date it stands with —
    one it fits, one on its own line when ours is on another, or one just as near."""
    lead, rest = text[max(0, start - _REACH) : start], text[end : end + _REACH]
    if _LIST_BEFORE.search(lead) or _LIST_AFTER.search(rest) or _SERIES.search(lead):
        return False
    if _HOURS.search(text[max(0, start - _LINE_REACH) : start].rpartition("\n")[2]):
        return False
    if before:
        others = [
            (day, lead[to:])
            for _, to, day in _dated(lead)
            if re.fullmatch(rf"{_JOIN}(?:an?\s|ein\s)?", lead[to:])
        ]
    else:
        if "\n" in gap and not re.match(rf"{_SPACE}(?:\n|$)", text[end : end + _REACH]):
            return False  # on the next line it must stand alone: "21.05.2026" over "Mittwoch 9-12 Uhr"
        others = [
            (day, rest[:at])
            for at, _, day in _dated(rest)
            if re.fullmatch(rf"{_JOIN}(?i:(?:den|dem|der|the|datum:?|date:?)\s{{1,3}})?", rest[:at])
        ]
    ours = "\n" not in gap  # whether the weekday stands on its date's line
    for day, between in others:
        if day is None or day.weekday() == _number(name):
            return False  # the other date's own (or one without a year, which may be)
        theirs = "\n" not in between
        if theirs or (not ours and not before):
            return False  # as near to the other date; a cell between two others is the lower one's
    return True


def _dated(text: str) -> list[tuple[int, int, date | None]]:
    return [(start, end, mention.as_date()) for start, end, mention in date_spans(text)]


def _written(text: str, start: int, end: int) -> list[tuple[int, str]]:
    """The weekdays the text writes right beside the date at ``text[start:end]``, each with the words of both (as
    written, line ends included)."""
    found = []
    match = _BEFORE.search(text[max(0, start - _REACH) : start])
    if match is not None:
        at = max(0, start - _REACH) + match.start("day")
        to = at + len(match["day"])
        # cut off at the reach: a name must begin where it seems to
        whole = at == 0 or not re.match(r"[\w-]", text[at - 1])
        if whole and _belongs(text, at, to, match["day"], match["gap"], before=True):
            found.append((_number(match["day"]), text[at:end]))
    match = _AFTER.search(text[end : end + _REACH])
    if match is not None:
        at, to = end + match.start("day"), end + match.end("day")
        if _ENDS.search(text[to : to + _REACH]) and _belongs(
            text, at, to, match["day"], match["gap"], before=False
        ):
            found.append((_number(match["day"]), text[start:to]))
    return found


def _places(text: str, page: int, grounding: Grounding) -> list[_Place]:
    """Every date the page writes in full and one way, with the weekday beside it."""
    spans: dict[tuple[int, int], list[DateMention]] = {}
    for start, end, mention in date_spans(text):
        spans.setdefault((start, end), []).append(mention)
    places = []
    for (start, end), mentions in spans.items():
        day = mentions[0].as_date()
        if len(mentions) > 1 or day is None or mentions[0].ambiguous:
            continue
        written = _written(text, start, end)
        fits = any(number == day.weekday() for number, _ in written)
        slip = None
        if written and not fits:
            number, raw = written[0]
            words = re.sub(r"\s+", " ", raw).strip(" ,|") + (")" if "(" in raw else "")
            slip = WeekdaySlip(day, number, words, grounding, one_line="\n" not in raw)
        places.append(_Place(day, page, start, end, fits, slip))
    return places


@dataclass(frozen=True)
class WrittenDays:
    """A letter's pages folded (``texts``) and every date they write in full (``places``), read once for all its
    to-dos (:func:`written_days`)."""

    texts: tuple[str, ...]
    places: tuple[_Place, ...]


def written_days(pages: Sequence[PageInput]) -> WrittenDays:
    """Every date the letter writes in full, with the weekday beside it (:func:`_places`)."""
    texts: list[str] = []
    places: list[_Place] = []
    for number, page in enumerate(pages):
        raw, grounding = _page_text(page)
        text = "\n".join(line.strip() for line in fold_punctuation(raw).splitlines() if line.strip())
        texts.append(text)
        places += _places(text, number, grounding)
    return WrittenDays(tuple(texts), tuple(places))


def start_slips(written: WrittenDays) -> tuple[WeekdaySlip, ...]:
    """Every day the letter writes with a weekday that does not fit it, and nowhere with its own, each once and in the
    letter's order: a period that counts from one is counted from the earlier of the two days (:func:`settle_start`)."""
    fitting = {place.day for place in written.places if place.fits}
    slips: dict[date, WeekdaySlip] = {}
    for place in written.places:
        if place.slip is None or place.day in fitting:
            continue
        seen = slips.get(place.day)
        if seen is None or (place.slip.one_line and not seen.one_line):
            slips[place.day] = place.slip
    return tuple(slips.values())


def find_slip(
    item: ExtractedItem, pages: Sequence[PageInput], written: WrittenDays | None = None
) -> WeekdaySlip | None:
    """The weekday that does not fit the to-do's date, where its sentence stands on the page (``None``: none is written
    there, or it fits) — for an appointment, where the letter writes its day elsewhere when the sentence names no
    weekday; and where the sentence doesn't write the date at all, in the place that does.

    A reading may have settled it already ("Wednesday, 21 May 2026" read as Wednesday the 20th or the 27th): a date the
    letter writes nowhere, that is the printed weekday's day before or after the date in its sentence, is that date's.
    ``written``: the letter's dates, when already read (:func:`written_days`)."""
    day = parse_date(item.date.date) if item.date.type == "fixed" else None
    if day is None or item.recurrence is not None or item.direction == "in" or not item.quote.strip():
        return None
    written = written_days(pages) if written is None else written
    texts, places = written.texts, written.places
    if all(place.slip is None for place in places):
        return None
    located = locate_quote(item.quote, [(number, text, [], "text") for number, text in enumerate(texts)])
    if located is None:
        return None
    text = texts[located.page]
    lo, hi = text.rfind("\n", 0, located.start) + 1, text.find("\n", located.end)
    hi = hi if hi >= 0 else len(text)
    own = [place for place in places if place.page == located.page and place.start < hi and place.end > lo]
    here = [place for place in places if place.day == day]
    if not here:
        slips = [place.slip for place in own if place.slip is not None]
        settled = [slip for slip in slips if day in (slip.before, slip.after)]
        return settled[0] if len(settled) == 1 else None
    mine = [place for place in own if place.day == day]
    if any(place.fits or place.slip is not None for place in mine):
        return next((place.slip for place in mine if place.slip is not None), None)
    if mine and item.kind != "appointment":
        return None
    if any(place.fits for place in here):
        return None
    return next((place.slip for place in here if place.slip is not None), None)


# --------------------------------------------------------------------------------------------------
# Settling it (compute stage)
# --------------------------------------------------------------------------------------------------


def _plain(day: date) -> str:
    """A date without its weekday ("21 May 2026"), for a sentence that names the weekday itself."""
    return f"{day.day} {month_name(day)[:3]} {day.year}"


def settle_slip(
    receipt: ComputationReceipt,
    item: ExtractedItem,
    slip: WeekdaySlip,
    ctx: RuleContext,
    *,
    postal_buffer_days: int,
    receipt_fixed: bool = True,
    confirmed: bool = False,
) -> Settled | None:
    """The to-do's receipt when the letter's weekday does not fit its date: the earlier of the date as printed and the
    nearest day with that weekday, with the steps that say so, a warning naming the date's real weekday and the
    weekday's day, rule ``conflicting_dates`` and ``low`` confidence. ``receipt`` is the to-do's own, already settled
    with the letter's other dates (:func:`~ordnung.ingest.conflicts.settle`): an earlier one it kept stays. ``None``
    when it has no date, or the printed one can't be one to meet (on or before the letter's own).

    ``receipt_fixed``: that receipt's date is one the letter writes (not a period the engine counted).
    ``confirmed``: the person confirmed the date shown; an appointment they confirmed keeps it once it is over too."""
    own = parse_date(receipt.due_date)
    if own is None or _history(slip.printed, ctx):
        return None
    near, printed = slip.nearest(ctx), slip.printed
    name, noun = _DAYS[slip.weekday], _noun(item)
    says = f"The letter says {name}, but {_plain(printed)} is a {_DAYS[printed.weekday()]}"
    day = min(near, printed)
    appointment = item.kind == "appointment" or item.date.nature == "appointment"
    over = appointment and not confirmed and near < ctx.today <= printed
    if over:
        day = printed  # the earlier day has passed: shown, it would hide the one still to come
    kept, written = receipt, True
    if day.isoformat() != item.date.date:
        counted = compute_due(
            item.date.model_copy(update={"date": day.isoformat()}), ctx, postal_buffer_days=postal_buffer_days
        )
        due = parse_date(counted.due_date)
        if due is not None and due < own:
            written = day == printed
            first, *rest = counted.steps
            named = first if written else _step(f"The {name} nearest to that date is {fmt_date(day)}", day)
            summary = (
                counted.summary if written else f"The {name} nearest to the date given is {fmt_date(due)}."
            )
            counted = counted.model_copy(update={"steps": [named, *rest], "summary": summary})
            kept = grade_reading(counted, slip.grounding, ())
    due = parse_date(kept.due_date) or own
    if over:
        asks = (
            f"{_plain(near)} is over, so we show {fmt_date(due)} — please ask the sender which day is right."
        )
        why = f"One of the two is wrong, and {fmt_date(near)} is over: we keep the date as printed, {fmt_date(due)}"
    elif appointment:
        asks = f"We show the earlier day, {fmt_date(due)} — please ask the sender before then which day is right."
        why = f"One of the two is wrong: we keep the earlier day, {fmt_date(due)}, until the sender says which is meant"
    else:
        asks = f"We use the earlier day, {fmt_date(due)} — please check which date applies."
        why = (
            f"One of the two is wrong: we keep the earlier day for this {noun}, {fmt_date(due)} — acting by it is on "
            "time whichever is meant"
        )
    photo = " The page was read by AI, so look at the photo too." if slip.grounding == "model_read" else ""
    warning = f"{says} (“{slip.statement}”). The nearest {name} is {_plain(near)}. {asks}{photo}"
    # the letter's other dates for the same thing, already named when they were settled, stay named
    named_before = [
        note for note in receipt.warnings if note not in kept.warnings and note.startswith(_TWO_DATES)
    ]
    lead = _step(f"{says} (“{slip.statement}”)", slip.printed)
    return Settled(
        kept.model_copy(
            update={
                "steps": [lead, *kept.steps, _step(why, due)],
                "rule_ids": list(dict.fromkeys([*kept.rule_ids, CONFLICTING_DATES])),
                "warnings": [*kept.warnings, *named_before, warning],
                "summary": f"{kept.summary} {says}: one of the two is wrong.".strip(),
                "confidence": "low",
            }
        ),
        receipt_fixed and written,
    )


def moved_start(
    spec: DateSpec, ctx: RuleContext, slip: WeekdaySlip
) -> tuple[DateSpec, RuleContext, date] | None:
    """The same DateSpec and context with every start that is the slip's printed date moved to the nearest day with the
    printed weekday, and that day — ``None`` when no start is that date: the start the reading names, a day of service
    or posting the letter states, the end of a job or tenancy, or the letter's own date (only when the weekday stands
    on its line). A start on or after the letter's date can't be meant before it: the next day with that weekday is
    named then. A day of service the person entered as printed (the date on the envelope) is settled."""
    printed, written = slip.printed, ctx.document_date
    settled = ctx.received_confirmed and ctx.received_date == printed
    changes: dict[str, Any] = {}
    delivered = printed in ctx.delivery_days or printed in ctx.delivery_word_days
    posted = printed in ctx.posting_days or printed in ctx.posting_word_days
    named = spec.type == "relative" and parse_date(spec.anchor_date) == printed
    own = printed == written and not (delivered or posted)
    if own and not slip.one_line:
        return None
    earliest = written if written is not None and printed >= written and not own else date.min
    day = min(
        (day for day in (slip.before, slip.after) if day >= earliest),
        key=lambda other: abs((other - printed).days),
    )

    def moved(days: tuple[date, ...]) -> tuple[date, ...]:
        return tuple(day if other == printed else other for other in days)

    if own:
        changes["document_date"] = day
    if delivered and not settled:
        changes["delivery_days"] = moved(ctx.delivery_days)
        changes["delivery_word_days"] = ctx.delivery_word_days | {day}
    if posted:
        changes["posting_days"] = moved(ctx.posting_days)
        changes["posting_word_days"] = ctx.posting_word_days | {day}
    if printed == ctx.end_date:
        changes["end_date"] = day
    if named and not (settled and spec.anchor == "receipt"):
        spec = spec.model_copy(update={"anchor_date": day.isoformat()})
    elif not changes:
        return None
    return spec, replace(ctx, **changes), day


def settle_start(
    printed: ComputationReceipt, moved: ComputationReceipt, slip: WeekdaySlip, day: date
) -> ComputationReceipt | None:
    """The receipt of a date that counts from a day whose weekday does not fit it: ``printed``, counted from the date
    as printed, or ``moved``, from ``day``, the nearest with that weekday (:func:`moved_start`) — the earlier, with a
    step and a warning that name both, rule ``conflicting_dates`` and ``low`` confidence. ``None`` when both give the
    same date, or one gives none."""
    own, other = parse_date(printed.due_date), parse_date(moved.due_date)
    if own is None or other is None or own == other:
        return None
    kept, start = (moved, day) if other < own else (printed, slip.printed)
    name = _DAYS[slip.weekday]
    says = f"The letter says {name}, but {_plain(slip.printed)} is a {_DAYS[slip.printed.weekday()]}"
    photo = " The page was read by AI, so look at the photo too." if slip.grounding == "model_read" else ""
    warning = (
        f"{says} (“{slip.statement}”), and this date counts from that day. The nearest {name} is {_plain(day)}. We "
        f"count from {fmt_date(start)}, which gives the earlier date, {fmt_date(min(own, other))}; from "
        f"{fmt_date(day if start == slip.printed else slip.printed)} it would be {fmt_date(max(own, other))} — please "
        f"check which day is right.{photo}"
    )
    return kept.model_copy(
        update={
            "steps": [_step(f"{says} (“{slip.statement}”)", slip.printed), *kept.steps],
            "rule_ids": list(dict.fromkeys([*kept.rule_ids, CONFLICTING_DATES])),
            "warnings": [*kept.warnings, warning],
            "summary": f"{kept.summary} {says}: one of the two is wrong.".strip(),
            "confidence": "low",
        }
    )
