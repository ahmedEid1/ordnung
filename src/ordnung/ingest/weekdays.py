"""A weekday that does not fit its date: "Mittwoch, 21.05.2026", though 21 May 2026 is a Thursday (SPEC § 8 stage 6).

A letter that writes a weekday beside a date says the same day twice. When the calendar says they are two different
days, one of them is wrong — a date typed wrong, a weekday copied from last year's letter — and nothing on the letter
tells which. The reading takes the date, so a person who should have come on Wednesday would learn of it on Thursday.
This module checks, in code and on the letter's own text, the date of every to-do:

* :func:`find_slip` (verify stage) looks at the weekday right beside the to-do's date where its sentence stands: before
  it ("Mittwoch, den 21.05.2026", "Mi., 21.05.2026", "Wed 21 May 2026") or after it ("21.05.2026 (Mittwoch)", "21 May
  2026, a Wednesday"), in German or English, in full or cut short, with the date in any form
  :mod:`~ordnung.ingest.written_dates` reads. Both stand on one line with nothing but punctuation or an article between
  them; only a sentence may break there ("am Mittwoch, dem" over "21.05.2026"). A weekday that ends the line above may
  be anything: the row before in a plan of treatments, a day of training, a patient's surname. A period the to-do counts
  from a day the letter names is checked by that day. Never

  - a date without its year (which year's calendar?) or one that reads two ways (03/05/2026);
  - a weekday of a list or a range ("Mo, Di", "Montag bis Mittwoch"), of a series ("jeden Mittwoch") or of opening
    hours ("21.05.2026, Mi 9-12 Uhr");
  - a word that may be a person's or a firm's name ("bei Frau Dr. Montag, 21.05.2026", "Eva Sonntag, 21.05.2026",
    "Muster SA": :func:`_named`);
  - a weekday between two dates (a row of days);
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
  appointment is never moved to a day already over (it would hide the one still to come), and one shown on the earlier
  day moves to the day printed once that is over (:func:`~ordnung.ingest.plan.settle_over_slips`, with the day's tick);
  a payment or a deadline whose earlier day is over says until when the date as printed leaves time. A printed date on
  or before the letter's own is history, unless the same day a year later fits the weekday: last year's number, typed
  by habit ("Donnerstag, den 14. Januar 2026" in January 2027). An appointment is shown on that day; a payment or a
  deadline keeps the date as read, and the note names the day that fits.
* A **period** is checked by the day it counts from ("innerhalb von zwei Wochen ab Mittwoch, dem 21.05.2026"): counted
  from the date as printed, the deadline would end up to three days late when the weekday is the right one. The two
  functions above do so for a day the to-do's own sentence names; :func:`start_slips` and :func:`settle_start` for a
  start the letter writes anywhere: the server's note "Zugestellt am Mittwoch, den 21.05.2026", a posting day, the
  letter's own date, the end of a job. The whole letter is looked at once, whatever sentence a to-do quotes: a date it
  writes with the wrong weekday and nowhere with the right one. :func:`moved_start` gives the same facts with that day
  moved, the to-do is counted again, and a start that makes no difference to its date is never mentioned.

The rule never moves a payment or a deadline later than the date printed, so no wording in a letter can use it to push
one back; the letter's hidden text is not read.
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
from ordnung.ingest.normalize import fold_punctuation, join_hyphenated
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
#: of a range ("Mo-Fr"). A part of the day may hang on ("Dienstagvormittag", "Dienstag früh").
_NAME = (
    rf"(?<![\w-])(?:(?i:(?:{'|'.join(_FULL)})(?: ?(?:vormittag|nachmittag|mittag|morgen|abend|früh))?)"
    rf"|(?:{_SHORT_NAMES})\b\.?)(?![\w-])"
)
#: What may stand between a weekday and its date: punctuation, a cell's border, an article. The line ends there only after
#: a comma or that article, where a sentence goes on.
_SPACE = r"[^\S\n]*"
_JOIN = rf"{_SPACE}(?:[:|/(\[·•-]{_SPACE}|,{_SPACE}\n?)?"
_TO_DATE = rf"{_JOIN}(?:(?i:den|dem|der|the|am|d\.)\s{{1,3}})?"
#: … and between a date and the weekday after it.
_TO_DAY = rf"{_JOIN}(?:an?\s|eine?m?\s|dem\s)?"
_BEFORE = re.compile(rf"(?P<day>{_NAME}){_TO_DATE}\Z")
_AFTER = re.compile(rf"^{_TO_DAY}(?P<day>{_NAME})")
#: After a weekday that follows its date, its cell or its part of the sentence ends, or a time of day comes: "21.05.2026
#: (Mi)", "21.05.2026, Mittwoch, 17:30 Uhr", never "21.05.2026, Mittwoch ist geschlossen" or "Mi 9-12 Uhr".
_ENDS = re.compile(
    rf"^{_SPACE}(?:$|[\n),.;|\]·•]|(?i:um|at|ab|gegen)\s+\d"
    rf"|\d{{1,2}}(?:[:.]\d{{2}}|\s?(?i:uhr))(?!\d|{_SPACE}(?:-|(?i:bis|to)\b)))"
)
#: Two weekdays side by side are a list or a range.
_AND = r"[\s.,/&+|()-]{0,6}(?:(?i:und|bis|auf|and|to|oder|or|sowie|through|until)\b[\s.]{0,3})?"
_LIST_BEFORE = re.compile(rf"{_NAME}{_AND}$")
_LIST_AFTER = re.compile(rf"^{_AND}{_NAME}")
#: A series' weekday, or the day a night ends on ("in der Nacht zum Freitag, 21.05.2026").
_SERIES = re.compile(
    r"(?i:\b(?:jede[nmrs]?|immer|jeweils|every|each|always)\s+(?:am\s+|on\s+)?|\bnacht\s+(?:zum|auf)\s+)$"
)
#: Montag, Freitag and Sonntag are surnames, SA is a company's form and SAT an abbreviation: right after a word with a
#: capital ("Frau Montag", "Petra Freitag", "Dr. med. Sonntag", "Beispielbau SA"), unless it opens the sentence ("Am
#: Freitag"), nobody can tell them from the day. Any other weekday's name is a person's only after a title ("Frau Do").
_ALSO_NAMES = ("montag", "freitag", "sonntag", "monday", "friday", "sunday")
_AFTER_A_WORD = re.compile(
    r"\b(?!(?i:am|bis|ab|vom|zum|den|der|on|by|until|from|this|next)\b)(?:[A-ZÄÖÜ][\w-]*\.?|\w+\.)[^\S\n]+\Z"
)
_AFTER_A_TITLE = re.compile(r"\b(?:Frau|Fr\.|Herrn?|Hr\.|Familie|Mrs?\.?|Ms\.?)[^\S\n]+\Z")
#: How far around a date a weekday, and around the weekday what it belongs to, is looked for (characters).
_REACH = 48
#: How far (days) after the letter's own date the same day a year on is still the one it means (:attr:`WeekdaySlip.year_on`).
_YEAR_REACH = 183


@dataclass(frozen=True)
class WeekdaySlip:
    """A weekday the letter writes beside a date it does not fit: ``printed`` the date, ``weekday`` the day of the week
    written (Monday = 0), ``statement`` the letter's words, ``grounding`` how their page was read."""

    printed: date
    weekday: int
    statement: str
    grounding: Grounding = "verified"

    @property
    def before(self) -> date:
        """The last day with the printed weekday before the printed date."""
        return self.printed - timedelta(days=(self.printed.weekday() - self.weekday) % 7)

    @property
    def after(self) -> date:
        """The first day with the printed weekday after the printed date."""
        return self.before + timedelta(days=7)

    @property
    def closest(self) -> date:
        """The day with the printed weekday nearest to the printed date."""
        return min(self.before, self.after, key=lambda day: abs((day - self.printed).days))

    @property
    def year_on(self) -> date | None:
        """The printed day a year later, when that day has the printed weekday: last year's number, typed by habit
        ("Donnerstag, den 14. Januar 2026" in a letter of January 2027)."""
        if (self.printed.month, self.printed.day) == (2, 29) or self.printed.year == date.max.year:
            return None
        later = self.printed.replace(year=self.printed.year + 1)
        return later if later.weekday() == self.weekday else None

    def nearest(self, ctx: RuleContext) -> date:
        """The :attr:`closest` day — the other one when it is on or before the letter's own date
        (:func:`~ordnung.ingest.conflicts._history`): no letter sets a day that is over."""
        first = self.closest
        return (self.after if first == self.before else self.before) if _history(first, ctx) else first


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


def _named(lead: str, name: str) -> bool:
    """Whether the weekday ``name`` right after ``lead`` may be a person's or a firm's name (:data:`_ALSO_NAMES`)."""
    also = name.casefold() in _ALSO_NAMES or name in ("SA", "SAT")
    return bool(_AFTER_A_TITLE.search(lead) or (also and _AFTER_A_WORD.search(lead)))


def _belongs(text: str, start: int, end: int, *, before: bool) -> bool:
    """Whether the weekday at ``text[start:end]`` is one day's, and the date's beside it (``before``: it stands before
    its date, else after): no list, range or series, nobody's name, and no other date on its other side."""
    lead, rest = text[max(0, start - _REACH) : start], text[end : end + _REACH]
    if _LIST_BEFORE.search(lead) or _LIST_AFTER.search(rest) or _SERIES.search(lead):
        return False
    if _named(lead, text[start:end]):
        return False
    if before:
        return not any(re.fullmatch(_TO_DAY, lead[to:]) for _, to, _ in date_spans(lead))
    return not any(re.fullmatch(_TO_DATE, rest[:at]) for at, _, _ in date_spans(rest))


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
        if whole and _belongs(text, at, to, before=True):
            found.append((_number(match["day"]), text[at:end]))
    match = _AFTER.search(text[end : end + _REACH])
    if match is not None:
        at, to = end + match.start("day"), end + match.end("day")
        if _ENDS.search(text[to : to + _REACH]) and _belongs(text, at, to, before=False):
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
            words = re.sub(r"\s+", " ", raw).strip(" ,|·•")
            words += ")" if "(" in words else "]" if "[" in words else ""
            slip = WeekdaySlip(day, number, words, grounding)
        places.append(_Place(day, page, start, end, fits, slip))
    return places


def counts_from_day(spec: DateSpec) -> bool:
    """Whether a period is counted from a day the letter names."""
    return spec.type == "relative" and spec.anchor == "explicit_date"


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
        folded = fold_punctuation(join_hyphenated(raw))  # "Diens-" over "tag" is one word
        text = "\n".join(line.strip() for line in folded.splitlines() if line.strip())
        texts.append(text)
        places += _places(text, number, grounding)
    return WrittenDays(tuple(texts), tuple(places))


def start_slips(written: WrittenDays) -> tuple[WeekdaySlip, ...]:
    """Every day the letter writes with a weekday that does not fit it, and nowhere with its own, each once and in the
    letter's order: a period that counts from one is counted from the earlier of the two days (:func:`settle_start`)."""
    fitting = {place.day for place in written.places if place.fits}
    slips: dict[date, WeekdaySlip] = {}
    for place in written.places:
        if place.slip is not None and place.day not in fitting:
            slips.setdefault(place.day, place.slip)
    return tuple(slips.values())


def find_slip(
    item: ExtractedItem, pages: Sequence[PageInput], written: WrittenDays | None = None
) -> WeekdaySlip | None:
    """The weekday that does not fit the to-do's date, where its sentence stands on the page (``None``: none is written
    there, or it fits) — for an appointment, where the letter writes its day elsewhere when the sentence names no
    weekday; and where the sentence doesn't write the date at all, in the place that does.

    A period the to-do counts from a day its sentence names ("binnen 14 Tagen nach dem Besichtigungstermin am Dienstag,
    den 14.01.2027") is checked by that day.

    A reading may have settled it already ("Wednesday, 21 May 2026" read as Wednesday the 20th or the 27th, or as the
    same day a year on): a date the letter writes nowhere, that is the printed weekday's day before or after the date in
    its sentence, is that date's. ``written``: the letter's dates, when already read (:func:`written_days`)."""
    day = parse_date(item.date.date) if item.date.type == "fixed" else None
    if counts_from_day(item.date):
        day = parse_date(item.date.anchor_date)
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
        settled = [slip for slip in slips if day in (slip.before, slip.after, slip.year_on)]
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


def _starts(ctx: RuleContext) -> date:
    """The letter's own date — or, when it is not known, the day it arrived (or today)."""
    return ctx.document_date or ctx.received_date or ctx.today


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
    with the letter's other dates (:func:`~ordnung.ingest.conflicts.settle`): an earlier one it kept stays; ``item``'s
    date is the one it was computed from. A period counted from the printed day is counted from the earlier one.

    ``None`` when the to-do has no date, or the printed one can't be one to meet (on or before the letter's own) — unless
    the same day a year on fits the weekday (:attr:`WeekdaySlip.year_on`), within :data:`_YEAR_REACH` days of the letter:
    an appointment is shown on that day then, any other date stays as read, and the note names both.

    ``receipt_fixed``: that receipt's date is one the letter writes (not a period the engine counted).
    ``confirmed``: the person confirmed the date shown; an appointment they confirmed keeps it once it is over too."""
    own = parse_date(receipt.due_date)
    if own is None:
        return None
    printed, counts = slip.printed, counts_from_day(item.date)
    appointment = not counts and (item.kind == "appointment" or item.date.nature == "appointment")
    last_year = not counts and _history(printed, ctx)
    near = slip.year_on if last_year else slip.closest if counts else slip.nearest(ctx)
    if near is None or (last_year and not 0 < (near - _starts(ctx)).days <= _YEAR_REACH):
        return None
    # an appointment's earlier day has passed: shown, it would hide the one still to come
    over = appointment and not last_year and not confirmed and near < min(printed, ctx.today)
    day = None if last_year and not appointment else near if last_year else min(near, printed)
    day = printed if over else day
    name = _DAYS[slip.weekday]
    kept, written = receipt, True
    field = "anchor_date" if counts else "date"
    if day is not None and day.isoformat() != getattr(item.date, field):
        counted = compute_due(
            item.date.model_copy(update={field: day.isoformat()}), ctx, postal_buffer_days=postal_buffer_days
        )
        due = parse_date(counted.due_date)
        if due is not None and (due < own or over or last_year):
            written = day == printed and not counts
            if day != printed:
                on_day = "The same day a year later" if last_year else f"The {name} nearest to the date given"
                named = _step(f"{on_day} is {fmt_date(day)}", day)
                rest = counted.steps if counts else counted.steps[1:]
                summary = counted.summary if counts else f"{on_day} is {fmt_date(due)}."
                counted = counted.model_copy(update={"steps": [named, *rest], "summary": summary})
            kept = grade_reading(counted, slip.grounding, ())
    due = parse_date(kept.due_date) or own
    # the day the date as printed gives, or the one the year may mean: still ahead of a day kept that is over?
    ahead = near if last_year else own if counts else printed
    open_yet = not appointment and due < ctx.today <= ahead
    # counted from one of the two days — unless an earlier date of the letter's, already settled, was kept
    counted_from = counts and (kept is not receipt or CONFLICTING_DATES not in receipt.rule_ids)
    asks, why = _words(
        _Shown(near, day or due, due, ahead),
        _noun(item),
        last_year,
        over,
        appointment,
        open_yet,
        counted_from,
    )
    says = f"The letter says {name}, but {_plain(printed)} is a {_DAYS[printed.weekday()]}"
    lead = _step(f"{says} (“{slip.statement}”)", printed)
    nearest = (
        f"That day was over before the letter was written; a year later, {_plain(near)} is a {name}."
        if last_year
        else f"The nearest {name} is {_plain(near)}."
    )
    photo = " The page was read by AI, so look at the photo too." if slip.grounding == "model_read" else ""
    # that the day kept has passed is said beside the day that may still count; the letter's other dates for the same
    # thing, already named when they were settled, stay named
    passed = f"This date ({fmt_date(due)}) has already passed."
    warnings = [note for note in kept.warnings if not (open_yet and note == passed)]
    warnings += [note for note in receipt.warnings if note not in warnings and note.startswith(_TWO_DATES)]
    return Settled(
        kept.model_copy(
            update={
                "steps": [lead, *kept.steps, _step(why, due)],
                "rule_ids": list(dict.fromkeys([*kept.rule_ids, CONFLICTING_DATES])),
                "warnings": [*warnings, f"{says} (“{slip.statement}”). {nearest} {asks}{photo}"],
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
    or posting the letter states, the end of a job or tenancy, or the letter's own date. A start on or after the letter's date can't be meant before it: the next day with that weekday is
    named then. A day of service the person entered as printed (the date on the envelope) is settled."""
    printed, written = slip.printed, ctx.document_date
    settled = ctx.received_confirmed and ctx.received_date == printed
    changes: dict[str, Any] = {}
    delivered = printed in ctx.delivery_days or printed in ctx.delivery_word_days
    posted = printed in ctx.posting_days or printed in ctx.posting_word_days
    named = spec.type == "relative" and parse_date(spec.anchor_date) == printed
    own = printed == written and not (delivered or posted)
    earliest = written if written is not None and printed >= written and not own else date.min
    day = slip.closest if slip.closest >= earliest else slip.after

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


@dataclass(frozen=True)
class _Shown:
    """The days a slip's note names: ``near`` the weekday's, ``day`` the one kept (or counted from), ``due`` the to-do's
    date, ``ahead`` what the date as printed — or a year later — gives."""

    near: date
    day: date
    due: date
    ahead: date


def _words(
    shown: _Shown, noun: str, last_year: bool, over: bool, appointment: bool, open_yet: bool, counts: bool
) -> tuple[str, str]:
    """What the warning asks and what the last step says about the day kept."""
    due = fmt_date(shown.due)
    if last_year and appointment:
        return (
            f"We show {due} — please ask the sender which day is right.",
            f"The year looks like last year's: we show {due} until the sender says which day is meant",
        )
    if last_year:
        year = f"The year looks like last year's, so {fmt_date(shown.near)} may be meant"
        act = " Act by then" if open_yet else " We keep the date as read"
        return f"{year}.{act} — please check which date applies.", f"{year}: we keep the date as read, {due}"
    if over:
        return (
            f"{_plain(shown.near)} is over, so we show {due} — please ask the sender which day is right.",
            f"One of the two is wrong, and {fmt_date(shown.near)} is over: we keep the date as printed, {due}",
        )
    if appointment:
        return (
            f"We show the earlier day, {due} — please ask the sender before then which day is right.",
            f"One of the two is wrong: we keep the earlier day, {due}, until the sender says which is meant",
        )
    if open_yet:
        time = f"by the date as printed there is time until {fmt_date(shown.ahead)}: act today"
        return (
            f"The earlier day, {due}, is over, but {time} — it may still be on time — and check which date applies.",
            f"One of the two is wrong: we keep the earlier day for this {noun}, {due}. It is over, but {time}",
        )
    if counts:
        day = fmt_date(shown.day)
        return (
            f"We count from the earlier day, {day} — please check which date applies.",
            f"One of the two is wrong: we count this {noun} from the earlier day, {day} — acting by it is on time "
            "whichever is meant",
        )
    return (
        f"We use the earlier day, {due} — please check which date applies.",
        f"One of the two is wrong: we keep the earlier day for this {noun}, {due} — acting by it is on time whichever "
        "is meant",
    )
