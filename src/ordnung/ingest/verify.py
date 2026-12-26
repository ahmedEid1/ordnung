"""Verification (SPEC §8 stage 5, §21): ground quotes on pages and check values against quotes.

* :func:`locate_quote` finds a model quote on the page texts — fuzzy (``partial_ratio`` ≥ 90 over
  normalised text) **and** exact for digits (every digit group of the quote must appear verbatim in
  the matched passage) — and maps the match back to highlight boxes on the page image.
* :func:`ground_evidence` turns that into :class:`~ordnung.models.Evidence` with a grounding level.
* :func:`spec_consistency` checks that a :class:`~ordnung.models.DateSpec` and an amount are
  actually stated by their quote (numbers, number words, units, explicit dates), and
  :func:`working_day_consistency` and :func:`day_of_month_consistency` that a recurrence's working day
  or day of the month is (:func:`working_days_named`, :func:`days_of_month_named`; a day stated as a
  schedule of dates counts: :func:`schedule_days_named`, and the middle of each quarter for a reading
  every three months from that middle: :func:`mid_quarter_named`);
  :func:`payment_day_sentence` finds the letter's one sentence stating a recurring payment's due day
  when its quote doesn't (:func:`payment_days_stated`).
* :func:`grade_reading` applies the § 21 confidence rubric's reading conditions to a date's receipt,
  and :func:`regrade` the same reading to the receipt of a schedule's next occurrence.
"""

from __future__ import annotations

import calendar
import functools
import itertools
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from rapidfuzz import fuzz

from ordnung.ingest.amounts import AmountMatch as AmountMatch
from ordnung.ingest.amounts import amount_matches as amount_matches
from ordnung.ingest.amounts import amount_mentions as amount_mentions
from ordnung.ingest.amounts import parse_amounts as parse_amounts
from ordnung.ingest.normalize import digit_tokens, fold_punctuation, join_hyphenated, normalise_with_map
from ordnung.ingest.text import PageText, Word
from ordnung.ingest.written_dates import MONTH_NUMBERS as MONTH_NUMBERS
from ordnung.ingest.written_dates import DateMention as DateMention
from ordnung.ingest.written_dates import date_spans as date_spans
from ordnung.ingest.written_dates import parse_dates as parse_dates
from ordnung.models import (
    LAST_WORKING_DAY,
    Box,
    ComputationReceipt,
    Confidence,
    DateSpec,
    Evidence,
    Grounding,
    Page,
    PeriodUnit,
    Recurrence,
)

MIN_SCORE = 90.0

# Reasons returned by spec_consistency (stable codes; the UI maps them to plain language).
AMBIGUOUS_DATE = "ambiguous_date"
DATE_WITHOUT_YEAR = "date_without_year"
DATE_NOT_IN_QUOTE = "date_not_in_quote"
PERIOD_NOT_IN_QUOTE = "period_not_in_quote"
AMOUNT_NOT_IN_QUOTE = "amount_not_in_quote"
INCOMPLETE_SPEC = "incomplete_spec"
# Returned by working_day_consistency: the reading's ``recurrence.working_day`` is not named by its quote.
WORKING_DAY_NOT_IN_QUOTE = "working_day_not_in_quote"
# Returned by day_of_month_consistency: the reading's ``recurrence.day_of_month`` is not named by its quote.
DAY_OF_MONTH_NOT_IN_QUOTE = "day_of_month_not_in_quote"
# Returned by spec_consistency: the day of the month a relative DateSpec ends on (``DateSpec.day_of_month``, "bis
# zum Ende des Folgemonats") is not named by its quote (:func:`month_ends_named`, :func:`days_of_month_named`).
END_DAY_NOT_IN_QUOTE = "end_day_not_in_quote"
# Returned by direction_reasons: the reading counts a period forward that its words count back ("zwei Wochen vor
# Kursbeginn"), so Ordnung counts it back (:func:`counted_back`) — one level lower, "Please check".
PERIOD_COUNTED_BACK = "period_counted_back"
# Returned by direction_reasons: the words leave open which way the period counts, or say the other way than the
# reading without a date to count back from — the date is the reading's, ``low`` and "Please check".
PERIOD_DIRECTION_UNCLEAR = "period_direction_unclear"
# The to-do code files for a reading that came back incomplete (ordnung.ingest.gaps): its date is Ordnung's,
# worked out from the letter's own words, never the reading's — always ``low`` and "Please check".
READING_INCOMPLETE = "reading_incomplete"
# The to-do code files for a fixed date the letter sets (pay by, send by) that the reading left out
# (ordnung.ingest.gaps.deadline_items): the letter's own date, but Ordnung's to-do — always ``low`` and "Please check".
DEADLINE_LEFT_OUT = "deadline_left_out"

PageInput = PageText | Page | tuple[int, str, Sequence[Word | Sequence[Any]], str]
"""A page to search: a :class:`PageText`, a stored :class:`~ordnung.models.Page`, or
``(page, text, words, source)`` (``words`` as :class:`Word` or ``[text, x0, y0, x1, y1]`` rows;
``source`` is ``text``, ``transcript`` or ``none``)."""

_GROUNDING: dict[str, Grounding] = {"text": "verified", "transcript": "model_read"}


@dataclass(frozen=True, slots=True)
class Located:
    """Where a quote was found: page, fuzzy score, character span in the page text, highlight boxes."""

    page: int
    score: float
    start: int
    end: int
    boxes: list[Box] = field(default_factory=list)
    source: str = "text"


@dataclass(frozen=True, slots=True)
class _Page:
    number: int
    text: str
    words: tuple[Word, ...]
    source: str


# --------------------------------------------------------------------------------------------------
# Locating quotes
# --------------------------------------------------------------------------------------------------


def locate_quote(quote: str, pages: Sequence[PageInput]) -> Located | None:
    """Find ``quote`` on the best-matching page, or ``None``.

    Accepted only if the fuzzy score is ≥ :data:`MIN_SCORE` **and** every digit group of the quote
    (``15.10.2026``, ``1.234,56`` …) appears verbatim in the matched passage.
    """
    return _search(quote, pages)[0]


def ground_evidence(doc_id: str, quote: str, pages: Sequence[PageInput]) -> Evidence:
    """Evidence for ``quote``: ``verified`` on a text page (with boxes), ``model_read`` on an AI
    transcript, ``unverified`` otherwise (the best fuzzy score is kept for diagnostics)."""
    return check_quote(doc_id, quote, pages)[0]


@dataclass(frozen=True, slots=True)
class QuoteCheck:
    """How a quote was looked for (the facts a trace keeps, never the quote): the best fuzzy score on
    any page, the number of digit groups the exact-digits rule checked, and whether a passage that
    scored at least :data:`MIN_SCORE` had them all (``None``: no passage scored that high)."""

    best_score: float
    digit_groups: int
    digits_matched: bool | None


def check_quote(doc_id: str, quote: str, pages: Sequence[PageInput]) -> tuple[Evidence, QuoteCheck]:
    """:func:`ground_evidence` and how the search went."""
    located, check = _search(quote, pages)
    if located is None:
        return Evidence(doc_id=doc_id, quote=quote, grounding="unverified", score=check.best_score), check
    grounding = _GROUNDING.get(located.source, "unverified")
    evidence = Evidence(
        doc_id=doc_id,
        page=located.page,
        quote=quote,
        grounding=grounding,
        score=located.score,
        boxes=located.boxes if grounding == "verified" else [],
    )
    return evidence, check


def _search(quote: str, pages: Sequence[PageInput]) -> tuple[Located | None, QuoteCheck]:
    """The located quote (or ``None``) and how the search went."""
    norm_quote, _ = normalise_with_map(quote)
    if not norm_quote:
        return None, QuoteCheck(0.0, 0, None)
    quote_digits = [token for token, _, _ in digit_tokens(norm_quote)]
    candidates = []
    for page in map(_coerce, pages):
        norm, offsets = _normalised(page.text)
        if len(norm) < len(norm_quote):
            continue
        alignment = fuzz.partial_ratio_alignment(norm_quote, norm)
        if alignment is not None:
            candidates.append((alignment.score, page, norm, offsets, alignment))
    best = round(max((c[0] for c in candidates), default=0.0), 1)
    digits_matched: bool | None = None
    for score, page, norm, offsets, alignment in sorted(candidates, key=lambda c: -c[0]):
        if score < MIN_SCORE:
            break
        digits_matched = _digits_present(quote_digits, norm, alignment.dest_start, alignment.dest_end)
        if digits_matched:
            start, end = offsets[alignment.dest_start], offsets[alignment.dest_end - 1] + 1
            located = Located(page.number, round(score, 1), start, end, _boxes(page, start, end), page.source)
            return located, QuoteCheck(best, len(quote_digits), True)
    return None, QuoteCheck(best, len(quote_digits), digits_matched)


def _coerce(page: PageInput) -> _Page:
    if isinstance(page, PageText):
        return _Page(page.page, page.text, tuple(page.words), page.source)
    if isinstance(page, Page):
        return _Page(page.page, page.text, tuple(Word.from_row(w) for w in page.words), page.text_source)
    number, text, words, source = page
    return _Page(number, text, tuple(w if isinstance(w, Word) else Word.from_row(w) for w in words), source)


@functools.lru_cache(maxsize=256)
def _normalised(text: str) -> tuple[str, tuple[int, ...]]:
    norm, offsets = normalise_with_map(text)
    return norm, tuple(offsets)


def _digits_present(quote_digits: list[str], norm: str, start: int, end: int) -> bool:
    """Exact-digits rule: each digit group of the quote is a whole digit group of the passage."""
    passage = {token for token, s, e in digit_tokens(norm) if s < end and e > start}
    return all(token in passage for token in quote_digits)


def _boxes(page: _Page, start: int, end: int) -> list[Box]:
    """Boxes of the words overlapping ``[start, end)``, merged per text line."""
    boxes: list[Box] = []
    previous_end: int | None = None
    for word, (w_start, w_end) in _word_spans(page.text, page.words):
        if w_end <= start or w_start >= end:
            continue
        if boxes and previous_end is not None and "\n" not in page.text[previous_end:w_start]:
            last = boxes[-1]
            boxes[-1] = Box(
                page=page.number,
                x0=min(last.x0, word.x0),
                y0=min(last.y0, word.y0),
                x1=max(last.x1, word.x1),
                y1=max(last.y1, word.y1),
            )
        else:
            boxes.append(Box(page=page.number, x0=word.x0, y0=word.y0, x1=word.x1, y1=word.y1))
        previous_end = w_end
    return boxes


def _word_spans(text: str, words: Sequence[Word]) -> list[tuple[Word, tuple[int, int]]]:
    """Character spans of the words in ``text`` (words are in reading order; unmatched are skipped)."""
    spans: list[tuple[Word, tuple[int, int]]] = []
    cursor = 0
    for word in words:
        index = text.find(word.text, cursor) if word.text else -1
        if index >= 0:
            cursor = index + len(word.text)
            spans.append((word, (index, cursor)))
    return spans


# --------------------------------------------------------------------------------------------------
# Parsing dates, amounts and periods
# --------------------------------------------------------------------------------------------------


_NUMBER_WORDS = {
    **dict.fromkeys(("ein", "eine", "einem", "einen", "eines", "einer", "one", "a", "an"), 1),
    **dict.fromkeys(("zwei", "two"), 2),
    **dict.fromkeys(("drei", "three"), 3),
    **dict.fromkeys(("vier", "four"), 4),
    **dict.fromkeys(("fünf", "fuenf", "five"), 5),
    **dict.fromkeys(("sechs", "six"), 6),
    **dict.fromkeys(("sieben", "seven"), 7),
    **dict.fromkeys(("acht", "eight"), 8),
    **dict.fromkeys(("neun", "nine"), 9),
    **dict.fromkeys(("zehn", "ten"), 10),
    **dict.fromkeys(("elf", "eleven"), 11),
    **dict.fromkeys(("zwölf", "zwoelf", "twelve"), 12),
    **dict.fromkeys(("vierzehn", "fourteen"), 14),
    **dict.fromkeys(("zwanzig", "twenty"), 20),
    **dict.fromkeys(("dreissig", "thirty"), 30),  # casefold("dreißig") == "dreissig"
}
_UNITS: dict[str, PeriodUnit] = {
    **dict.fromkeys(
        ("tag", "tage", "tagen", "tages", "kalendertag", "kalendertage", "kalendertagen"), "days"
    ),
    **dict.fromkeys(("day", "days"), "days"),
    **dict.fromkeys(("werktag", "werktage", "werktagen", "werktages"), "werktage"),
    **dict.fromkeys(
        (
            "arbeitstag",
            "arbeitstage",
            "arbeitstagen",
            "bankarbeitstag",
            "bankarbeitstage",
            "bankarbeitstagen",
        ),
        "business_days",
    ),
    **dict.fromkeys(("woche", "wochen", "week", "weeks"), "weeks"),
    **dict.fromkeys(("monat", "monate", "monaten", "monats", "month", "months"), "months"),
    **dict.fromkeys(("jahr", "jahre", "jahren", "jahres", "year", "years"), "years"),
}
_BUSINESS_QUALIFIERS = frozenset({"business", "working", "bank"})
_UNIT_QUALIFIERS = _BUSINESS_QUALIFIERS | {"calendar", "full", "volle", "vollen"}
_NUMBER_LOOKBACK = 3


#: A reading's own words that a day is over ("has already passed as of today").
_SAYS_PASSED = re.compile(
    r"\b(?:has|have|is|are|already|likely)\s+(?:already\s+|likely\s+|now\s+)?(?:passed|expired|overdue|in\s+the\s+past)\b",
    re.IGNORECASE,
)


#: Whose day that is, right before it ("The payment deadline (", "The deadline stated in this letter of ", "The
#: registration deadline for the placement test (") …
_DAY_NAMED = re.compile(
    r"\b(?:deadline|due\s+date|date|day|time\s+limit|period|appointment|hearing)"
    r"(?:\s+(?:stated|given|named|set|printed|mentioned|in|by|the|this|your|letter|notice|for|payment|objection|reply)){0,6}"
    r"(?:\s*(?:\(|(?:of|on|until|by)\s+)?(?:the\s+)?|\s+for\s+(?:the|your|this)(?:\s+[^\W\d_]+){1,4}\s*\()$",
    re.IGNORECASE,
)
#: … and what may stand between it and the words that call it over ("3 May 2027) stated in the letter appears to have").
_TO_THE_VERB = re.compile(
    r"\)?\s+(?:(?:stated|given|named|set|printed|mentioned|in|by|the|this|letter|notice|appears?|seems?|to|likely)\s+){0,6}",
    re.IGNORECASE,
)
#: … or two days joined by "and" that a "both" takes up ("(9 May 2027 and 18 May 2027); both have already passed").
_BOTH = re.compile(r"\bboth(?:\s+(?:days|dates|deadlines))?(?:\s+(?:appear|seem)\s+to)?\s+$", re.IGNORECASE)


def wrongly_passed(warning: str, today: date) -> bool:
    """Whether the model's warning says of a day that it has passed although it is today or later ("The payment deadline
    (3 May 2027) has already passed", read on 20 April): comparing days is code's to do, and the to-do's own date says
    what is left.

    Only when that day is what the words call over (:data:`_DAY_NAMED`, right before the verb, or two days and
    :data:`_BOTH`), and every other day the warning writes is still to come: something else that is over stays said, whatever day stands beside it ("The
    discount period has passed, so pay by 15 January 2027"), as does a warning that names no day."""
    days = date_spans(warning)
    if any((day := mention.as_date()) is None or day < today for _, _, mention in days):
        return False
    verbs = [match.start() for match in _SAYS_PASSED.finditer(warning)]
    pairs = [
        after
        for (_, end, _), (start, after, _) in itertools.pairwise(days)
        if warning[end:start].strip() == "and"
    ]
    one = any(
        _DAY_NAMED.search(warning[:start]) and _TO_THE_VERB.fullmatch(warning, end, verb)
        for start, end, _ in days
        for verb in verbs
        if verb > end
    )
    both = any(_BOTH.search(warning, after, verb) for after in pairs for verb in verbs if verb > after)
    return (one or both) and not re.search(r"\b(?:whether|if)\b", warning[: verbs[-1]], re.IGNORECASE)


def parse_periods(text: str) -> list[tuple[int, PeriodUnit]]:
    """``(amount, unit)`` periods stated in ``text`` with digits or number words
    ("innerhalb eines Monats" → ``(1, "months")``, "within 5 business days" → ``(5, "business_days")``), and as
    the end of the n-th month, year or week (:data:`_ORDINAL_PERIOD`: "bis zum Ablauf des zwölften Monats nach
    Zugang" → ``(12, "months")``, as "des 12. Monats" is) — never of a calendar month ("des zweiten
    Kalendermonats" ends on that month's last day: :func:`month_ends_named`)."""
    folded = fold_punctuation(text)
    tokens = re.findall(r"[^\W_]+", folded.casefold())
    periods: list[tuple[int, PeriodUnit]] = [
        (_ORDINAL_WORDS[(match["nth"] or match["e_nth"]).casefold()], _ORDINAL_UNITS[unit.casefold()])
        for match in _ORDINAL_PERIOD.finditer(folded)
        for unit in (match["unit"] or match["e_unit"],)
    ]
    for index, token in enumerate(tokens):
        unit = _UNITS.get(token)
        if unit is None:
            continue
        before = index - 1
        if unit == "days" and before >= 0 and tokens[before] in _BUSINESS_QUALIFIERS:
            unit = "business_days"
        while before >= 0 and tokens[before] in _UNIT_QUALIFIERS:
            before -= 1
        amount = _nearest_number(tokens, before)
        if amount is not None:
            periods.append((amount, unit))
    return periods


def _nearest_number(tokens: list[str], index: int) -> int | None:
    for position in range(index, max(index - _NUMBER_LOOKBACK, -1), -1):
        token = tokens[position]
        if token.isdecimal():
            return int(token)
        if token in _NUMBER_WORDS:
            return _NUMBER_WORDS[token]
    return None


_ORDINAL_WORDS: dict[str, int] = {
    **dict.fromkeys(("erst", "first"), 1),
    **dict.fromkeys(("zweit", "second"), 2),
    **dict.fromkeys(("dritt", "third"), 3),
    **dict.fromkeys(("viert", "fourth"), 4),
    **dict.fromkeys(("fünft", "fuenft", "fifth"), 5),
    **dict.fromkeys(("sechst", "sixth"), 6),
    **dict.fromkeys(("siebent", "siebt", "seventh"), 7),
    **dict.fromkeys(("acht", "eighth"), 8),
    **dict.fromkeys(("neunt", "ninth"), 9),
    **dict.fromkeys(("zehnt", "tenth"), 10),
    **dict.fromkeys(("elft", "eleventh"), 11),
    **dict.fromkeys(("zwölft", "zwoelft", "twelfth"), 12),
}
_GERMAN_ORDINAL = "erst|zweit|dritt|viert|fünft|fuenft|sechst|siebent|siebt|acht|neunt|zehnt"
_ENGLISH_ORDINAL = "first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth"
# The n-th month a period ends in: up to the twelfth ("bis zum Ablauf des zwölften Monats nach Zugang").
_MONTH_ORDINAL = f"{_GERMAN_ORDINAL}|elft|zwölft|zwoelft"
_ENGLISH_MONTH_ORDINAL = f"{_ENGLISH_ORDINAL}|eleventh|twelfth"
_ORDINAL_UNITS: dict[str, PeriodUnit] = {
    "monats": "months",
    "jahres": "years",
    "woche": "weeks",
    "month": "months",
    "year": "years",
    "week": "weeks",
}
# A period stated as the end of its n-th month, year or week: "bis zum Ablauf des zwölften Monats nach Zugang"
# (§ 556 Abs. 3 S. 5 BGB), "zum Ende der zweiten Woche", "by the end of the twelfth month after receipt" — the
# same period as "zwölf Monate" (§ 188 Abs. 2 BGB). Never a calendar month's ("des zweiten Kalendermonats").
_ORDINAL_PERIOD = re.compile(
    rf"""\b(?:ablauf|ende|schluss)\s+(?:des|der)\s+(?P<nth>{_MONTH_ORDINAL})e[mnrs]?\s+(?P<unit>monats|jahres|woche)\b
      | \b(?:end|expiry)\s+of\s+the\s+(?P<e_nth>{_ENGLISH_MONTH_ORDINAL})\s+(?P<e_unit>month|year|week)\b""",
    re.IGNORECASE | re.VERBOSE,
)
_WORKING_DAY_PHRASE = re.compile(
    rf"""(?<![\w.,])
    (?: (?P<digits>10|[1-9])(?:\.|st|nd|rd|th)
      | (?P<german>{_GERMAN_ORDINAL})e[mnrs]?
      | (?P<english>{_ENGLISH_ORDINAL})
      | (?P<last>letzte[mnrs]?|last)
    )
    [\s)]*
    (?:werktag|(?:bank)?arbeitstag|(?:bank[\s-]+)?(?:working|business)[\s-]+day)""",
    re.IGNORECASE | re.VERBOSE,
)


def working_days_named(text: str) -> set[int]:
    """The working days (1–10, and -1 for the last) ``text`` names as an ordinal before *Werktag*,
    *Arbeitstag* (also *Bankarbeitstag*), "working day" or "business day" (also "bank working day"): a German
    ordinal word in any ending ("ersten" … "zehnten", "letzten"), digits with a full stop ("3. Werktag") or an
    English ordinal ("third", "3rd", "last"). "spätestens am dritten Werktag eines jeden Monats" → ``{3}``,
    "am letzten Bankarbeitstag des Monats" → ``{-1}``. A number of working days (a period: "innerhalb von 3
    Werktagen") names none, nor does a larger ordinal ("13. Werktag")."""
    named: set[int] = set()
    for match in _WORKING_DAY_PHRASE.finditer(fold_punctuation(text)):
        digits, word = match.group("digits"), match.group("german") or match.group("english")
        if match.group("last"):
            named.add(LAST_WORKING_DAY)
        else:
            named.add(int(digits) if digits else _ORDINAL_WORDS[word.casefold()])
    return named


_DAY_NUMBER = r"3[01]|[12]\d|0?[1-9]"
_EVERY_MONTH = r"(?:eines|des|jeden|jedes)\s+(?:jeden\s+)?(?:kalender)?monats"
_A_WORKING_DAY = r"\s*\)?\s*(?:werktag|(?:bank)?arbeitstag|(?:bank[\s-]+)?(?:working|business)[\s-]+day)"
_DAY_OF_MONTH_PHRASE = re.compile(
    rf"""(?<![\w.,])
    (?: (?:zum|am|bis|jeweils)\s+(?:(?:zum|am)\s+)?(?P<after>{_DAY_NUMBER})\.(?!\d)(?!{_A_WORKING_DAY})
      | (?P<before>{_DAY_NUMBER})\.\s*{_EVERY_MONTH}
      | (?P<english>{_DAY_NUMBER})(?:st|nd|rd|th)\b(?!{_A_WORKING_DAY})
      | (?P<start>monatsanfang|monatsbeginn|monatserste[mnr]?|(?:anfang|beginn|erste[mn]?(?:\s+tag)?)\s+{_EVERY_MONTH}
          |(?:start|beginning|first\s+day)\s+of\s+(?:each|every|the)\s+month)
      | (?P<middle>monatsmitte\b|mitte\s+{_EVERY_MONTH}|mid[\s-]*month\b|middle\s+of\s+(?:each|every|the)\s+month\b)
      | (?P<end>monatsende|monatsletzten|(?:ende|letzten\s+tag)\s+{_EVERY_MONTH}|zum\s+letzten\b(?!{_A_WORKING_DAY})
          |(?:end|last\s+day)\s+of\s+(?:each|every|the)\s+month)
    )""",
    re.IGNORECASE | re.VERBOSE,
)
# A month's start, middle and end in words are its 1st, 15th and last day (§ 192 BGB); the app dates a 31st
# on each month's last day (``Recurrence.day_of_month``).
_MONTH_START, _MONTH_MIDDLE, _MONTH_END = 1, 15, 31
# Words that make a month's start, middle or end a bound or a stretch of time, not the day ("ab Monatsanfang",
# "nach der Monatsmitte", "vor dem Monatsende", "um die Monatsmitte", "gegen Monatsende", "zwischen
# Monatsmitte und Monatsende", "after the middle of the month") — as digits name a day only after *zum*, *am*,
# *bis* or *jeweils*.
_BOUND_BEFORE = re.compile(
    r"""(?:\b(?:ab|nach|vor|seit|um|gegen|from|after|before|since|around|towards?)\s+
           (?:(?:der|dem|den|die|des|the)\s+)?
         |\b(?:zwischen|between)\s+(?:\S+\s+){0,6}?)$""",
    re.IGNORECASE | re.VERBOSE,
)


def days_of_month_named(text: str, rule: Recurrence | None = None, first: date | None = None) -> set[int]:
    """The days of the month (1–31) ``text`` names: digits with a full stop after *zum*, *am*, *bis* or
    *jeweils* ("jeweils zum 15.", "zum 1. eines Monats") or before *eines/des/jeden Monats*, an English
    ordinal ("the 1st"), and the start (1), middle (15) or end (31, a month's last day) of a month in words, as
    § 192 BGB reads them ("Monatsanfang", "zum Monatsersten", "am ersten Tag eines Monats", "zur Monatsmitte",
    "Mitte des Monats", "mid-month", "zum Monatsende", "zum Letzten", "end of the month") — never after a word
    that makes it a bound or a stretch of time ("ab Monatsanfang", "nach der Monatsmitte", "vor dem
    Monatsende", "zwischen Monatsmitte und Monatsende"). A date ("am 15.10.2026") names none, nor does a working
    day ("zum 3. Werktag") — but with ``rule`` (the recurrence the day is read for) a day its dates state as a
    schedule does (:func:`schedule_days_named`), and with ``first`` (the reading's first date, as its letter
    writes it) the middle of each quarter or three-month period (:func:`mid_quarter_named`)."""
    named: set[int] = set()
    plain = fold_punctuation(text)
    for match in _DAY_OF_MONTH_PHRASE.finditer(plain):
        digits = match.group("after") or match.group("before") or match.group("english")
        if digits:
            named.add(int(digits))
        elif _BOUND_BEFORE.search(plain, 0, match.start()):
            continue
        elif match.group("start"):
            named.add(_MONTH_START)
        elif match.group("middle"):
            named.add(_MONTH_MIDDLE)
        else:
            named.add(_MONTH_END)
    return named | _rule_days_named(text, rule, first)


def _rule_days_named(text: str, rule: Recurrence | None, first: date | None) -> set[int]:
    """The days ``text`` names only for its reading — ``rule``, its recurrence, and ``first``, its first date:
    as a schedule of dates (:func:`schedule_days_named`) or as the middle of each quarter
    (:func:`mid_quarter_named`)."""
    return schedule_days_named(text, rule) | mid_quarter_named(text, rule, first)


# The middle of each quarter ("zur Quartalsmitte", "Mitte des Quartals", "Mitte eines jeden
# Kalendervierteljahres", "mid-quarter", "the middle of each quarter") or of each three-month period ("in der
# Mitte eines Dreimonatszeitraums", § 7 Abs. 3 RBStV; "Mitte eines Zeitraums von drei Monaten", "Mitte eines
# dreimonatigen Zeitraums", "Mitte eines 3-Monats-Zeitraums", "the middle of each 3-month period").
_MID_QUARTER_PHRASE = re.compile(
    r"""(?<![\w.,])
    (?: (?P<quarter>quartalsmitte\b
          |mitte\s+(?:eines|des|jeden|jedes)\s+(?:(?:jeden|jeweiligen)\s+)?(?:kalender)?(?:quartals|vierteljahr(?:e)?s)\b
          |mid[\s-]*quarter\b|middle\s+of\s+(?:each|every|the|a)\s+(?:calendar\s+)?quarter\b)
      | (?P<period>mitte\s+(?:eines|des|jeden|jedes)\s+(?:(?:jeden|jeweiligen)\s+)?
            (?:(?:drei|3)[\s-]*monats[\s-]*zeitraum(?:e)?s|(?:drei|3)[\s-]*monatigen\s+zeitraum(?:e)?s
              |zeitraum(?:e)?s\s+von\s+(?:drei|3)\s+monaten)\b
          |middle\s+of\s+(?:each|every|the|a)\s+(?:three|3)[\s-]*months?\s+period\b)
    )""",
    re.IGNORECASE | re.VERBOSE,
)


def mid_quarter_named(text: str, rule: Recurrence | None, first: date | None) -> set[int]:
    """The 15th, when ``text`` puts the payment in the middle of each quarter or three-month period ("in der
    Mitte eines Dreimonatszeitraums", "zur Quartalsmitte", "mid-quarter": :data:`_MID_QUARTER_PHRASE`) and
    the reading is a recurrence every three months (``rule``) whose first date (``first``) is that middle: the
    15th of February, May, August or November for a quarter, the 15th of any month for a three-month period.
    Else none — another interval, another first date, or none.

    ``first`` must be a date the letter itself writes (its caller checks: a date the item's quote or a page
    states, :func:`~ordnung.ingest.plan.first_date_written`): the phrase says the payment falls in the middle of
    a period, not which months make the periods, so only the letter's own due date anchors the month — a
    reading that moves it by a month or two (15.10. or 15.12. for a fee due 15.11.2026) is a 15th, too, and
    stays to be checked. A relative or undated reading has no such date.

    Why the 15th: a period of three months from the 1st of a month has its middle one and a half months on,
    and half a month is 15 days counted last (§ 189 BGB, which § 186 BGB applies to the dates of laws and
    contracts), so the middle is the end of the 15th of its second month — the middle of that month, too
    (§ 192 BGB). § 7 Abs. 3 RBStV has the broadcasting fee paid "in der Mitte eines Dreimonatszeitraums";
    its periods start on the 1st of the month the duty to pay begins (§ 7 Abs. 1 RBStV) and run from there,
    not by the calendar, so the Beitragsservice collects on the 15th of the middle month of each one (15
    February, May, August and November for a duty from January) and any 15th can be such a middle. A quarter
    (*Quartal*, *Vierteljahr*) is the calendar's, January to March and so on, so its middle is the 15th of
    February, May, August or November only. A first date off the 15th, or for a quarter a 15th in another
    month (15 January is in a quarter's first month), is no middle the phrase states and stays to be checked."""
    if _interval_months(rule) != 3 or first is None or first.day != _MONTH_MIDDLE:
        return set()
    for match in _MID_QUARTER_PHRASE.finditer(fold_punctuation(text)):
        if match.group("period") or first.month % 3 == 2:
            return {_MONTH_MIDDLE}
    return set()


_ON_THE = r"\s+(?:(?:am|zum|bis|on|by)\s+)?(?:(?:dem|den|the)\s+)?$"
# Wording that makes the date right after it recur ("fällig jeweils am 15.11.2026", "every quarter on 15
# November 2026", "every three months on …"; never "each form by …") …
_RECURS_FROM = re.compile(
    rf"""(?:\bjeweils
          |\b(?:each|every)\s+
             (?:(?:calendar|billing|payment|instal+ment|other|two|three|four|six|\d{{1,2}})\s+)?
             (?:months?|quarters?|weeks?|periods?|half[\s-]years?)\s+(?:on|by))
        {_ON_THE}""",
    re.IGNORECASE | re.VERBOSE,
)
# … or recur every year, before it ("jährlich zum 01.12.2026", "each year on 1 December 2026") or after it
# ("01.12.2026 eines jeden Jahres", "1 December 2026 of each year").
_YEARLY_FROM = re.compile(
    rf"(?:\b(?:all)?j(?:ä|ae)hrlich|\bannually|\byearly|\b(?:each|every)\s+year(?:\s+(?:on|by))?){_ON_THE}",
    re.IGNORECASE,
)
_YEARLY_UNTIL = re.compile(
    r"""\s*(?:(?:eines|des)\s+)?(?:jeden|jedes)\s+(?:kalender)?jahres\b
       |\s*(?:of\s+)?(?:each|every)\s+year\b
       |\s*(?:all)?j(?:ä|ae)hrlich\b""",
    re.IGNORECASE | re.VERBOSE,
)
# Due wording right before a date ("Hauptfälligkeit 01.12.", "zahlbar zum 01.12.", "due on 1 December") or
# right after it ("zum 01.12. fällig"): what a date without a year needs to be a yearly due day.
_DUE_BEFORE = re.compile(
    r"""(?:f(?:ä|ae)llig(?:keit)?|zahlbar|zu\s+zahlen|abgebucht|eingezogen
         |\bdue|\bpayable|\bdebited|\bcollected)
        \s*:?\s+(?:(?:jeweils|immer|stets|spätestens|am|zum|bis|on|by|the|dem|den)\s+){0,3}$""",
    re.IGNORECASE | re.VERBOSE,
)
_DUE_AFTER = re.compile(
    r"\s+(?:[^\W\d_]+\s+)?(?:f(?:ä|ae)llig|zahlbar|zu\s+zahlen|abgebucht|eingezogen|due|payable)\b",
    re.IGNORECASE,
)
# The words a marker below may have between it and its date ("erstmals jeweils am", "Beginn: den").
_THEN = r"\s*:?\s+(?:(?:jeweils|am|zum|ab|mit|vom|on|from|the|dem|den)\s+){0,3}$"
# A date the schedule starts from, never its day ("ab dem 01.11.2026", "from 1 November 2026", "beginning 1
# November 2026", "mit Wirkung zum 01.11.2026", "Der Vertrag beginnt am 01.11.", "Versicherungsbeginn:
# 01.11.2026", "erstmals am 01.12.2026", "die erste Rate ist am 01.12.2026", "first payment on …").
_STARTS_FROM = re.compile(
    rf"""(?:\bab|\bvom|\bseit|\bbeginnend|\bmit\s+wirkung\s+(?:zum|vom|ab)
         |\bbeginn(?:t|en)?|\bbegann|[^\W\d_]+beginn|\berstmal(?:s|ig)|\bzum\s+ersten\s+mal
         |\b(?:erste[mnrs]?|first)(?:\s+[^\W\d_]+){{0,3}}
         |\bfrom|\bstart(?:s|ed|ing)?|\bbegin(?:s|ning)?|\bcommenc(?:es|ed|ing)|\bas\s+(?:of|from)
         |\beffective(?:\s+date)?|\bwith\s+effect\s+(?:from|on)|\bstart\s+date)
       {_THEN}""",
    re.IGNORECASE | re.VERBOSE,
)
# A date that dates a letter, an invoice or a state, ends something, or is a notice date or a reference day — no
# due day ("Rechnungsdatum 15.10.2026", "Schreiben vom 01.10.2026", "Stand 01.11.2026", "endet am 01.11.2028",
# "Vertragsende 01.11.", "kündbar zum 31.03.", "Kündigungstermine: 31.03.", "zu den Stichtagen 31.03."); a
# month's, quarter's or year's end is a calendar day, which may well be due ("zum Quartalsende am 31.03.").
_NOT_DUE = re.compile(
    rf"""(?:\b(?!f(?:ä|ae)lligkeits|zahlungs|abbuchungs|buchungs|einzugs|lastschrift|termin)[^\W\d_]*datum
         |\bdatiert|\bstand|\bschreiben|\brechnung|\bbrief
         |\b[^\W\d_]*k(?:ü|ue)ndig[^\W\d_]*|\b[^\W\d_]*k(?:ü|ue)ndbar|\b[^\W\d_]*stichtag[^\W\d_]*
         |\bcancel[^\W\d_]*
         |\bende[nt]?|\bendete|\b(?!(?:halb)?(?:monats|quartals|vierteljahres|jahres)ende)[^\W\d_]+ende
         |\bablauf|\bbis\s+(?:zum\s+)?ende
         |\b(?:letter|invoice|issue|document)\s+date|\bdated|\bletter|\bas\s+at
         |\bends?|\bending|\bexpir(?:es|y|ing)|\bvalid\s+(?:until|to|through))
       {_THEN}""",
    re.IGNORECASE | re.VERBOSE,
)
# A clause or section number, which reads like a date without a year ("Ziffer 1.3.", "Nr. 1.1.", "§ 2.1.").
_CLAUSE = re.compile(
    r"""(?:§|\b(?:ziffer|ziff|nr|nummer|no|abschnitt|abschn|abs|absatz|punkt|pkt|klausel|tarif|artikel|art
        |kapitel|anlage|position|pos|section|sec|clause|item|chapter|paragraph|para|version))\.?\s*$""",
    re.IGNORECASE | re.VERBOSE,
)
# Between the two dates of a period ("Versicherungsjahr 01.12. – 30.11.", "vom 01.01.2026 bis 31.12.2026"); a
# dash joins a period's two dates only, three or more dates a dash joins are a list.
_UNTIL = re.compile(r"\s*(?:bis(?:\s+(?:zum|einschlie(?:ß|ss)lich))?|to|until|through)\s*", re.IGNORECASE)
_DASH = re.compile(r"\s*-\s*")
# Between two dates of one list ("10.03., 10.06., 10.09. und 10.12.", "am 01.12.2026 und am 01.12.2027").
_LISTED = re.compile(r"\s*(?:(?:[,;/&-]|und|and|sowie)\s*)+(?:(?:am|zum|on|the|dem|den)\s+)*", re.IGNORECASE)
# Wording a list of two dates needs before it to be a schedule ("Die Raten sind am …", "Abbuchung am …"), and a
# list of month ends on different days ("Die Abschläge sind am 31.03., 30.06., …"); a notice date is none
# ("Kündigungstermine").
_SCHEDULE_WORDS = re.compile(
    r"""f(?:ä|ae)llig|zahlbar|zu\s+zahlen|zahlung|(?<!kündigungs)(?<!kuendigungs)termin
        |\b(?:teil|monats|quartals|jahres)?rat(?:e|en)\b
        |abbuch|abgebucht|eingezogen|lastschrift|abschl(?:a|ä|ae)g
        |\bdue\b|payable|\binstal+ments?\b|\bpayments?\b|\bdebit""",
    re.IGNORECASE | re.VERBOSE,
)


def schedule_days_named(text: str, rule: Recurrence | None) -> set[int]:
    """The days of the month ``text`` states as the schedule of a recurrence every ``rule.interval`` months
    or years (none for a rule in days or weeks, or without one):

    * the day of three or more of its dates that fit the rule's interval — a whole number of intervals
      apart ("fällig jeweils am 10.03., 10.06., 10.09. und 10.12." every 3 months → 10; a year's dates
      without a year by their month) — or of two such dates one list joins after schedule or due wording
      ("Die Raten sind am 15.02.2027 und 15.08.2027 zu zahlen", "Abbuchung am 01.12.2026 und am 01.12.2027");
    * the day of a date without a year for a rule of a year or more, with due wording beside it
      ("Hauptfälligkeit 01.12.", "Der Jahresbeitrag ist zum 01.12. fällig", "due on 1 December");
    * the day of a date that wording makes recur ("jeweils am 15.11.2026", "every quarter on 15 November
      2026"), every year for a rule of a year or more ("jährlich zum 01.12.2026", "each year on 1 December
      2026", "01.12.2026 eines jeden Jahres").

    The dates one list joins ("10.03., 10.06., 10.09. und 10.12.") count for the day the whole list states
    (:func:`_list_day`): the day all of them are on, or the 31st — each month's last day — when each is on
    the last day of its month though not all on one day, with schedule or due wording before or due wording
    after it ("Abschläge fällig am 31.03., 30.06., 30.09. und 31.12." every 3 months → 31; never "Der Vertrag
    ist zum 31.03., 30.06., 30.09. oder 31.12. kündbar"). Every date of a list must fit: a list with a date on
    another day ("15.01., 15.04., 16.07. und 15.10.", also debit dates a weekend moved: "15.01.2029,
    16.04.2029, …") or off the rule's interval states another schedule than the reading's, and none of its
    dates counts; nor does any after wording that dates a letter, ends something or gives notice or reference
    days ("Die Abrechnungszeiträume enden am 31.03., 30.06., 30.09. und 31.12.", "Stichtage").

    A date the schedule starts from counts for none ("ab dem 01.11.2026", "from 1 November 2026", "beginning
    1 November 2026", "beginnt am", "Versicherungsbeginn", "erstmals", "first … on"): a single start date is
    never the recurring day. Nor does a date on its own ("fällig am 15.11.2026"), an ambiguous one
    (03/05/2026), one that dates a letter or an invoice or ends something ("Rechnungsdatum", "Stand", "endet
    am", "Vertragsende"), a clause number ("Ziffer 1.3.") or one that begins or ends a period
    ("Versicherungsjahr 01.12. – 30.11.")."""
    months = _interval_months(rule)
    if months is None:
        return set()
    plain = fold_punctuation(text)
    placed = date_spans(plain)
    spans = sorted({(start, end) for start, end, _ in placed})
    no_dates = _period_edges(plain, spans) | _clause_numbers(plain, spans)
    dates = [
        (start, end, mention)
        for start, end, mention in placed
        if not mention.ambiguous and (start, end) not in no_dates and not _STARTS_FROM.search(plain, 0, start)
    ]
    lists: list[list[tuple[int, int, DateMention]]] = []
    last_end = -1
    for start, end, mention in sorted(dates, key=lambda placed_date: placed_date[0]):
        if lists and _LISTED.fullmatch(plain, last_end, start):
            lists[-1].append((start, end, mention))
        else:
            lists.append([(start, end, mention)])
        last_end = end
    stated: list[tuple[list[tuple[int, int, DateMention]], int]] = []
    for group in lists:
        mentions = [mention for _, _, mention in group]
        day = _list_day(mentions, months)
        # Wording that dates a letter or ends something speaks for the whole list after it: "Die
        # Abrechnungszeiträume enden am 31.03., 30.06., 30.09. und 31.12." gives no due date at all.
        if day is None or _NOT_DUE.search(plain, 0, group[0][0]):
            continue
        # Month ends on different days are a schedule only as one ("Die Abschläge sind am …", "… fällig"),
        # never as notice dates or reference days ("Der Vertrag ist zum 31.03., 30.06., … kündbar").
        if len({mention.day for mention in mentions}) > 1 and not (
            _SCHEDULE_WORDS.search(plain, 0, group[0][0])
            or _DUE_BEFORE.search(plain, 0, group[0][0])
            or _DUE_AFTER.match(plain, group[-1][1])
        ):
            continue
        stated.append((group, day))
    yearly = months % 12 == 0
    named = {
        day
        for group, day in stated
        for start, end, mention in group
        if _RECURS_FROM.search(plain, 0, start)
        or (
            yearly
            and (
                (
                    mention.year is None
                    and (_DUE_BEFORE.search(plain, 0, start) or _DUE_AFTER.match(plain, end))
                )
                or _YEARLY_FROM.search(plain, 0, start)
                or _YEARLY_UNTIL.match(plain, end)
            )
        )
    }
    for day in {day for _, day in stated} - named:
        steps = _interval_steps(
            [mention for group, on in stated if on == day for _, _, mention in group], months
        )
        listed = any(
            on == day
            and len(_interval_steps([mention for _, _, mention in group], months)) >= 2
            and _SCHEDULE_WORDS.search(plain, 0, group[0][0])
            for group, on in stated
        )
        if len(steps) >= 3 or (len(steps) == 2 and listed):
            named.add(day)
    return named


def _list_day(mentions: Sequence[DateMention], months: int) -> int | None:
    """The day of the month the dates of one list (or a date on its own) state for a rule every ``months``
    months: the day all of them are on, or the 31st — each month's last day — when each is on the last day
    of its month (:func:`on_month_end`) though not all on one day; ``None`` for a list with a date on another
    day, or whose dates are no whole number of ``months`` apart (:func:`_interval_steps`). Dates all on the
    30th that end their months ("30.06. und 30.09.") state the 30th only: the 31st would be another day in
    March and December, which they don't show."""
    if not _interval_steps(mentions, months):
        return None
    days = {mention.day for mention in mentions}
    if len(days) == 1:
        return days.pop()
    return _MONTH_END if all(on_month_end(mention) for mention in mentions) else None


def on_month_end(mention: DateMention) -> bool:
    """Whether a date is on the last day of its month: in its year, or — without one — in every year, which a
    date in February never is (28.02. is its last day in three years of four, 29.02. in the fourth)."""
    if mention.year is None:
        # A common year: every month but February has the same length in every year.
        return mention.month != 2 and mention.day == calendar.monthrange(2001, mention.month)[1]
    return mention.day == calendar.monthrange(mention.year, mention.month)[1]


def _period_edges(plain: str, spans: Sequence[tuple[int, int]]) -> set[tuple[int, int]]:
    """The spans of ``spans`` (dates in ``plain``, in order) that begin or end a period: two dates *bis*,
    *to* or *until* joins ("vom 01.01.2026 bis 31.12.2026"), or exactly two a dash joins ("01.12. – 30.11.";
    a chain of three or more dashed dates is a list, "10.03.2026 – 10.06.2026 – 10.09.2026")."""
    pairs = list(itertools.pairwise(spans))
    dashed = [bool(_DASH.fullmatch(plain, first[1], second[0])) for first, second in pairs]
    return {
        edge
        for index, (first, second) in enumerate(pairs)
        if _UNTIL.fullmatch(plain, first[1], second[0])
        or (
            dashed[index]
            and not (index > 0 and dashed[index - 1])
            and not (index + 1 < len(pairs) and dashed[index + 1])
        )
        for edge in (first, second)
    }


def _clause_numbers(plain: str, spans: Sequence[tuple[int, int]]) -> set[tuple[int, int]]:
    """The spans of ``spans`` (dates in ``plain``, in order) that are clause or section numbers: after a
    clause word ("Ziffer 1.3.", "§ 2.1."), and the ones a list joins to it ("Ziffer 1.3., 1.6. und 1.9.")."""
    clauses: set[tuple[int, int]] = set()
    for index, span in enumerate(spans):
        joined = (
            index > 0
            and spans[index - 1] in clauses
            and _LISTED.fullmatch(plain, spans[index - 1][1], span[0])
        )
        if joined or _CLAUSE.search(plain, 0, span[0]):
            clauses.add(span)
    return clauses


def _interval_months(rule: Recurrence | None) -> int | None:
    """A rule's interval in months (every year is 12), ``None`` for a rule in days or weeks, or none."""
    if rule is None or rule.unit in ("days", "weeks"):
        return None
    return max(1, rule.interval) * (12 if rule.unit == "years" else 1)


def _interval_steps(mentions: Sequence[DateMention], months: int) -> list[int]:
    """The different months of ``mentions`` (by year and month, or — when one has no year — by month
    alone: "10.03., 10.06., 10.09. und 10.12."), when each is a whole number of ``months`` after the one
    before; else none."""
    if any(mention.year is None for mention in mentions):
        steps = sorted({mention.month for mention in mentions})
    else:
        steps = sorted(
            {mention.year * 12 + mention.month for mention in mentions if mention.year is not None}
        )
    if all((later - earlier) % months == 0 for earlier, later in itertools.pairwise(steps)):
        return steps
    return []


# --------------------------------------------------------------------------------------------------
# A recurring payment's due day stated elsewhere in its letter
# --------------------------------------------------------------------------------------------------

DueDay = tuple[Literal["working_day", "day_of_month"], int]
"""A recurring payment's due day: ``("working_day", 3)`` (the 3rd working day, -1 the last) or
``("day_of_month", 1)`` (the 1st, 31 a month's last day)."""

# Words of paying a sum when it falls due — paying, debiting, collecting, falling due — matched as whole words
# or word parts that only paying has: "Zahlung", "zahlbar", "zu zahlen" but not "Anzahl"; "Abbuchung",
# "abgebucht", "Lastschrift(einzug)", "eingezogen" but not "Einzug" alone (moving in); "überweisen", "fällig",
# "zu leisten", "entrichten"; "pay", "payable", "paid", "debit", "due", "collected", "transfer". A sum's name
# alone is none ("Beitrag", "Betrag", "Miete", "Abschlag", "rent", "instalment": "Den neuen Rechnungsbetrag
# teilen wir Ihnen jeweils zur Monatsmitte mit" says when a letter comes, not when a payment is due).
_PAYMENT_WORDS = re.compile(
    r"zahl(?:ung|bar|en\b|e\b|st\b|t\b|te\b|ten\b)|abbuch|abgebucht|lastschrift|einzugserm|eingezogen"
    r"|einzuziehen|einziehen|überweis|ueberweis|fällig|faellig|\bzu\s+leisten\b|entricht"
    r"|\bpay(?:s|ing|ments?|able)?\b|\bpaid\b|\bdebit|\bdue\b(?!\s+to\b)|\bcollect(?:s|ed|ion)?\b|\btransfer",
    re.IGNORECASE,
)
# A day that is no payment's due day, though a payment word is near: a notice period or an objection
# ("Die Kündigung muss bis zum 10. eines Monats …"), late fees from a day on ("Mahngebühren werden ab dem 15.
# fällig"), or a contract's start, end or term ("Ihr Vertrag endet zum Monatsende, der Beitrag …").
_NOT_A_PAYMENT = re.compile(
    r"kündig|kuendig|widerruf|widersp|einspruch|cancel|terminat|notice|withdraw|objection"
    r"|mahn|verzug|säumnis|saeumnis|\blate\b|overdue|arrear|penalt|\bab\s+(?:dem|den)\b|\b(?:from|after)\s+the\b"
    r"|\bendet\b|\benden\b|beginnt|vertragsende|vertragsbeginn|laufzeit|gültig|gueltig|in\s+kraft"
    r"|\bends\b|\bbegins\b|\bstarts\b|\bexpir|\bcommenc|\bterm\b|\beffective\b",
    re.IGNORECASE,
)
_MONTH_NAME = (
    r"januar|january|jan|februar|february|feb|märz|maerz|march|mär|mrz|mar|april|apr|mai|may|juni|june|jun"
    r"|juli|july|jul|august|aug|september|sept|sep|oktober|october|okt|oct|november|nov|dezember|december|dez|dec"
)
_NAMED_DATE = re.compile(
    rf"""(?<![\w.,])(?:{_DAY_NUMBER})(?:\.|st|nd|rd|th)?\s*(?:of\s+)?(?:{_MONTH_NAME})\b\.?
      | \b(?:{_MONTH_NAME})\.?\s+(?:{_DAY_NUMBER})(?:st|nd|rd|th)?\b""",
    re.IGNORECASE | re.VERBOSE,
)
# Where a line breaks inside a phrase ("… bis zum" / "10. eines Monats …", "am 3." / "Werktag …", "am
# dritten" / "Werktag …").
_CUT_PHRASE = re.compile(
    rf"""(?:\b(?:zum|am|bis|jeweils|spätestens|des|eines|jeden|jedes|dem|den|der|zur|the|on|by|of
            |(?:{_GERMAN_ORDINAL}|letzt)e[mnrs]?|{_ENGLISH_ORDINAL}|last)|\d\.)$""",
    re.IGNORECASE | re.VERBOSE,
)
# A line that goes on with the day's noun ("… am 3." / "Werktag", "… zum 15. eines" / "Monats").
_GOES_ON = re.compile(r"(?:werktag|(?:bank)?arbeitstag|monat)", re.IGNORECASE)
_RUNS_ON = re.compile(r"[a-zäöüß0-9(]")
# A word hyphenated across the break ("Monats-" / "anfang"), joined as the quote grounding joins it.
_HYPHENATED = re.compile(r"[^\W\d_]-$")
_SENTENCE_END = re.compile(r"(?<=[^\d\s][.!?])\s+(?=[\"(]?[A-ZÄÖÜ])")


def _sentences(text: str) -> list[str]:
    """A page's sentences on one line each: a line joins the one before when the sentence runs on (it
    starts in lower case, with a digit or a bracket after a line without a full stop), the break falls
    inside a phrase (after "zum", "3." or "dritten", or before "Werktag" or "Monats") or inside a hyphenated
    word ("Monats-" / "anfang" is "Monatsanfang"); a blank line ends a paragraph; sentences end at a full
    stop, question or exclamation mark before a capital (never after a digit: "am 3. Werktag")."""
    lines: list[str] = []
    joins = False
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            joins = False
            continue
        last = lines[-1] if lines and joins else None
        if last is not None and _HYPHENATED.search(last) and line[0].islower():
            lines[-1] = f"{last[:-1]}{line}"
        elif last is not None and (
            _CUT_PHRASE.search(last)
            or (last[-1] not in ".!?:" and (_RUNS_ON.match(line) or _GOES_ON.match(line)))
        ):
            lines[-1] = f"{last} {line}"
        else:
            lines.append(line)
        joins = True
    return [sentence for line in lines for sentence in _SENTENCE_END.split(line) if sentence]


def due_days_named(text: str, rule: Recurrence | None = None, first: date | None = None) -> set[DueDay]:
    """The due days ``text`` names: its working days (:func:`working_days_named`) and days of the month
    (:func:`days_of_month_named`, with ``rule`` and ``first`` those it states for that reading: a schedule of
    dates, the middle of each quarter)."""
    return {("working_day", day) for day in working_days_named(text)} | {
        ("day_of_month", day) for day in days_of_month_named(text, rule, first)
    }


def payment_days_stated(
    text: str, rule: Recurrence | None = None, first: date | None = None
) -> list[tuple[str, set[DueDay]]]:
    """The sentences of a page's ``text`` that state the day a recurring payment is due, each with the days
    it states: a sentence about paying a sum when it falls due ("zu zahlen", "zahlbar", "Abbuchung",
    "Lastschrift", "eingezogen", "fällig", "debit", "due" …, never a sum's name alone: "Beitrag", "Miete") that
    names a working day or a day of the month (:func:`due_days_named`: "Abbuchung zum Monatsanfang", "jeweils
    zum 15.", "zur Monatsmitte", "am 3. Werktag eines jeden Monats") — not a date with a month name ("am 1.
    Oktober") unless its dates state the day as a schedule of ``rule``, the payment's recurrence
    (:func:`schedule_days_named`: "Hauptfälligkeit 01.12. eines jeden Jahres" every year), or the middle of
    each quarter for that recurrence and ``first``, its first date as the letter writes it
    (:func:`mid_quarter_named`: "in der Mitte eines Dreimonatszeitraums" every 3 months from a 15th) — and no
    sentence about a notice period, a cancellation or an objection ("Die Kündigung muss bis zum 10. eines
    Monats eingehen")."""
    stated: list[tuple[str, set[DueDay]]] = []
    for sentence in _sentences(text):
        folded = fold_punctuation(sentence)
        if not _PAYMENT_WORDS.search(folded) or _NOT_A_PAYMENT.search(folded):
            continue
        read: set[DueDay] = {("day_of_month", day) for day in _rule_days_named(folded, rule, first)}
        days = due_days_named(_NAMED_DATE.sub(" ", folded)) | read
        if days:
            stated.append((sentence, days))
    return stated


def payment_day_sentence(
    texts: Sequence[str],
    due: DueDay,
    quote: str = "",
    rule: Recurrence | None = None,
    first: date | None = None,
) -> str | None:
    """The sentence of a letter (``texts``: its pages' text) stating ``due`` as the day a recurring payment is
    due, when that is the only such day the letter states (:func:`payment_days_stated`, read for ``rule``, the
    payment's recurrence, and ``first``, its first date as the letter writes it) and ``quote`` (the to-do's own
    sentence) names no other; else ``None`` — no such day, another one, or two different ones."""
    if due_days_named(quote, rule, first) - {due}:
        return None
    stated = [found for text in texts for found in payment_days_stated(text, rule, first)]
    if not stated or set().union(*(days for _, days in stated)) != {due}:
        return None
    return stated[0][0]


# --------------------------------------------------------------------------------------------------
# Which way a period counts, and the day of the month it ends on
# --------------------------------------------------------------------------------------------------

_PERIOD_MENTION = re.compile(
    r"(?<![\w.,])(?P<number>\d+|"
    + "|".join(sorted(map(re.escape, _NUMBER_WORDS), key=len, reverse=True))
    + r")(?:\s+(?:\(\w+\)|"
    + "|".join(sorted(_UNIT_QUALIFIERS))
    + r")){0,2}\s+(?P<unit>"
    + "|".join(sorted(map(re.escape, _UNITS), key=len, reverse=True))
    + r")\b",
    re.IGNORECASE,
)
# What may stand between a period and the word that says which way it runs: a comma, the period again in brackets
# ("zwei Wochen (14 Tage) vor", read from either), and a word that bounds it ("spätestens", "at least").
_BETWEEN = (
    r"^\s*\)?\s*(?:\([^()]{0,40}\)\s*)?,?\s*"
    r"(?:(?:spätestens|mindestens|jeweils|noch|bereits|rechtzeitig|also|at\s+least|at\s+the\s+latest"
    r"|no\s+later\s+than|not\s+later\s+than)\s+)?"
)
# "vor" that counts back: not a separable verb's particle at a clause's end ("legen Sie 14 Tage vor."), not "vor
# allem" or "vor Ort", and not the court or authority where something is lodged ("vor dem Sozialgericht").
_BACK_WORD = (
    r"(?:vor\b(?!\s*(?:[.;:!?,)]|$|allem\b|ort\b"
    r"|(?:(?:dem|der|einem|einer)\s+(?:(?:örtlich|[^\W\d_]+(?:en|em|er|es))\s+){0,2}?)?\w*(?:gericht|behörde|kammer|amt)\b))"
    r"|vorher\b|zuvor\b|vorab\b|früher\b|frueher\b|im\s+voraus\b|bevor\b"
    r"|before\b(?!\s+(?:the\s+|an?\s+)?(?:\w+\s+){0,2}(?:court|tribunal|authority|agency)\b)"
    r"|beforehand\b|earlier\b|prior\s+to\b|in\s+advance\b|ahead\s+of\b)"
)
_COUNTS_BACK = re.compile(_BETWEEN + _BACK_WORD, re.IGNORECASE)
_COUNTS_ON = re.compile(
    _BETWEEN + r"(?:nach\b|ab\b|seit\b|später\b|spaeter\b|nachdem\b|im\s+anschluss|after\b|from\b|of\b"
    r"|following\b|later\b|since\b)",
    re.IGNORECASE,
)
# A notice period "to" an end: "mit einer Frist von drei Monaten zum 31.03.2027", "3 Monate zum Monatsende",
# "three months' notice to the end of the term" — counted back from that end by definition (§§ 573c, 622 BGB).
_COUNTS_TO_END = re.compile(
    _BETWEEN
    + r"(?:zum\s+(?:\d|ende\b|ablauf\b|schluss\b|ultimo\b|letzten\b|(?:monats|quartals|jahres|halbjahres"
    r"|kalendermonats|kalenderjahres|vertrags|laufzeit)\w*)|['’]?s?\s*notice\s+(?:to|at|for)\s+the\s+end\b)",
    re.IGNORECASE,
)
# A word that counts back a few words after the period, before a comma ends its clause, but not right after it
# ("zwei Wochen und damit rechtzeitig vor Kursbeginn") — never a comparison ("wie vorher vereinbart", "as before").
_BACK_NEARBY = re.compile(
    r"^[^.;:!?,\n]{0,60}?(?<!\bwie\s)(?<!\bas\s)\b" + _BACK_WORD,
    re.IGNORECASE,
)
_NEARBY_WORDS = 5  # the words looked at after a period: a "vor" among its first four, and the word after it

Direction = Literal["back", "on", "nearby", "to_end"]


def period_directions(text: str, amount: int, unit: PeriodUnit) -> set[Direction]:
    """Which way ``text`` counts the period ``abs(amount)`` ``unit`` (equal periods alike: 2 weeks ≡ 14 days):
    ``back`` when a word that counts back follows it right away ("zwei Wochen vor Kursbeginn", "spätestens 14 Tage
    vorher", "zwei Wochen (14 Tage) vor", "two weeks before", "7 days prior to", "in advance"), ``on`` when one that
    counts on does ("14 Tage nach Zugang", "ab Rechnungsdatum", "within 14 days of"), ``nearby`` when a word that
    counts back stands a few words after it in its clause ("zwei Wochen und damit rechtzeitig vor Kursbeginn"),
    ``to_end`` for a notice period to an end ("mit einer Frist von drei Monaten zum 31.03.2027", "3 Monate zum
    Monatsende", "three months' notice to the end of the term"), which counts back from that end.

    "vor" that governs no period is none of these: before the period ("vor Ablauf von zwei Wochen nach Zugang"),
    in another clause or sentence ("innerhalb von 14 Tagen ein, damit wir vor Ablauf …", "innerhalb von 14 Tagen.
    Vor Ablauf der Frist …"), a comparison ("wie vorher vereinbart"), "vor allem", "vor Ort", the court or
    authority something is lodged with ("innerhalb eines Monats Klage vor dem Sozialgericht", "vor Gericht"), or a
    separable verb's particle at a clause's end ("legen Sie uns 14 Tage vor.")."""
    plain = fold_punctuation(text)
    wanted = _canonical_period(abs(amount), unit)
    found: set[Direction] = set()
    for match in _PERIOD_MENTION.finditer(plain):
        number, word = match.group("number").casefold(), match.group("unit").casefold()
        count = int(number) if number.isdecimal() else _NUMBER_WORDS[number]
        if _canonical_period(count, _UNITS[word]) != wanted:
            continue
        rest = plain[match.end() :]
        if _COUNTS_BACK.match(rest):
            found.add("back")
        elif _COUNTS_TO_END.match(rest):
            found.add("to_end")
        elif _COUNTS_ON.match(rest):
            found.add("on")
        elif _BACK_NEARBY.match(" ".join(rest.split()[:_NEARBY_WORDS])):
            found.add("nearby")
    return found


def _direction(spec: DateSpec, quote: str) -> Literal["flip", "unclear"] | None:
    """What the words of a relative spec (its ``text`` and its item's quote) say of its direction against its
    amount: ``flip`` for a period they count back that the reading counts forward from a date it names
    (``explicit_date``); ``unclear`` when they count it both ways or leave it open, count it back with no date to
    count back from, or the reading counts back what they don't; ``None`` when they agree or say nothing. A notice
    period to an end (``to_end``: "Frist von drei Monaten zum 31.03.2027") counts back too: it agrees with a backward
    reading, and turns a notice read forward from the date it names; other dates "zum" an end are left as read."""
    if spec.type != "relative" or spec.amount is None or spec.unit is None or spec.amount == 0:
        return None
    words = f"{spec.text}\n{quote}"
    found = period_directions(words, spec.amount, spec.unit)
    if spec.day_of_month is not None and _ends_back(words, spec.amount, spec.unit):
        found.add("back")  # "bis zum Ende des Vormonats": the month before the event, counted back
    if "to_end" in found and "on" not in found and not found & {"back", "nearby"}:
        if spec.amount < 0:
            return None
        return "flip" if spec.nature == "notice" and spec.anchor == "explicit_date" else None
    found.discard("to_end")
    back = "back" in found and "on" not in found
    if spec.amount < 0:
        return None if back else "unclear"
    if back:
        return "flip" if spec.anchor == "explicit_date" else "unclear"
    # both ways at once, or only a word a few words on: open (a word right after the period decides alone)
    return "unclear" if "back" in found or found == {"nearby"} else None


def _ends_back(text: str, amount: int, unit: PeriodUnit) -> bool:
    """Whether ``text`` names the end of a month so many months (``abs(amount)`` ``unit``) back from the event the
    period comes before (:func:`month_ends_named`: "bis zum Ende des Vormonats", "zum Monatsende vor Kursbeginn",
    "bis zum 15. des vorangehenden Monats")."""
    months, counted = _canonical_period(abs(amount), unit)
    return counted == "months" and any(named == -months for named, _ in month_ends_named(text))


def counted_back(spec: DateSpec, quote: str) -> DateSpec:
    """``spec`` as the rules engine counts it: a period its words count back that the reading counts forward from a
    date it names ("spätestens zwei Wochen vor Kursbeginn am 14.01.2027" read as +2 weeks from 14.01.2027) gets a
    negative amount — counted back, it never ends later than the letter's day (§ 193 BGB extends only a period
    that runs forward). Graded by :func:`direction_reasons` (``PERIOD_COUNTED_BACK``)."""
    if _direction(spec, quote) != "flip":
        return spec
    return spec.model_copy(update={"amount": -(spec.amount or 0)})


#: The kinds of day a period may be counted in, which a reading may mix up: calendar days, working days (Monday to
#: Friday: "Arbeitstage", "business days") and Werktage (Monday to Saturday).
_DAY_UNITS: tuple[PeriodUnit, ...] = ("days", "business_days", "werktage")
UNIT_PHRASES: dict[PeriodUnit, str] = {
    "days": "calendar days",
    "business_days": "working days (Monday to Friday)",
    "werktage": "Werktage (Monday to Saturday)",
}


def quote_unit(spec: DateSpec, quote: str) -> DateSpec:
    """``spec`` as the rules engine counts it: a period of days its quote counts in another kind of day than the
    reading ("innerhalb von 5 Werktagen" read as 5 business days, "binnen 10 Arbeitstagen" read as 10 days) is
    counted in the quote's — the letter's own words: never the later end of a misread unit, and the law's when the
    letter's is later. Only when the quote states that number of days in exactly one other kind and not in the
    reading's (:func:`parse_periods`); graded as the period not stated (``PERIOD_NOT_IN_QUOTE``, one level lower)."""
    if spec.type != "relative" or spec.amount is None or spec.unit not in _DAY_UNITS:
        return spec
    stated = {_canonical_period(n, u) for n, u in parse_periods(quote)}
    amount = abs(spec.amount)
    if (amount, spec.unit) in stated:
        return spec
    others = [unit for unit in _DAY_UNITS if unit != spec.unit and (amount, unit) in stated]
    return spec.model_copy(update={"unit": others[0]}) if len(others) == 1 else spec


def direction_reasons(quote: str, spec: DateSpec) -> list[str]:
    """Whether a relative spec runs the way its words say (:func:`period_directions` over its ``text`` and
    ``quote``): ``[PERIOD_COUNTED_BACK]`` when Ordnung counts it back instead of forward (:func:`counted_back`), one
    level lower; ``[PERIOD_DIRECTION_UNCLEAR]`` when the words leave the direction open or say the other way
    without a date to count back from (the reading's date, ``low``); ``[]`` otherwise."""
    found = _direction(spec, quote)
    if found == "flip":
        return [PERIOD_COUNTED_BACK]
    return [PERIOD_DIRECTION_UNCLEAR] if found == "unclear" else []


_DAY_IN_A_MONTH = (
    r"(?:(?P<end>ende|schluss|ultimo|letzten\s+tag)|(?P<lapse>ablauf)|(?P<middle>mitte)"
    r"|(?P<start>anfang|beginn|ersten\s+tag)"
    rf"|(?P<digits>{_DAY_NUMBER})\.(?:\s*tag)?|(?P<word>{_GERMAN_ORDINAL})e[mnrs]?\s+tag)"
)
# "vor" after a month that names the event it comes before ("bis zum Ende des Monats vor Kursbeginn"): not a separable
# verb's particle at a clause's end ("legen Sie es bis Ende des Monats vor."), "vor Ort", "vor allem", nor the court
# or authority something is lodged with (as :data:`_BACK_WORD`).
_BEFORE_EVENT = (
    r"\s+vor\b(?!\s*(?:[.;:!?,)]|$)|\s+(?:allem|ort)\b"
    r"|\s+(?:(?:dem|der|einem|einer)\s+)?\w*(?:gericht|behörde|kammer|amt)\b)"
)
_MONTH_END_PHRASE = re.compile(
    rf"""(?<![\w.])
    (?: {_DAY_IN_A_MONTH}\s+(?:des|eines|dieses)\s+
        (?:(?P<nth>{_MONTH_ORDINAL})e[mnrs]?\s+|(?P<nth_digits>\d{{1,2}})\.\s*)?
        (?:auf\s+(?:[^\W\d_]+\s+){{1,4}}?)?
        (?:(?P<next>folgenden|nächsten|naechsten|kommenden)|(?P<after_next>übernächsten|uebernaechsten)
          |(?P<prev>vorangegangenen|vorangehenden|vorhergehenden|vorherigen|vorigen)
          |laufenden|jeweiligen|gleichen|selben|betreffenden)?\s*
        (?:(?P<following>folgemonats)|(?P<previous>vormonats)|(?P<calendar>kalender)?monats)\b
        (?P<follows>,?\s+(?:der|welcher)\s+auf\s+(?:[^\W\d_]+\s+){{1,4}}?folgt)?
        (?:(?P<open>\s+(?:nach|ab|seit)\b)|(?P<before>{_BEFORE_EVENT}))?
      | (?P<english>(?P<e_end>end|last\s+day)|(?P<e_middle>middle)|(?P<e_start>beginning|start|first\s+day)
          |(?P<e_digits>{_DAY_NUMBER})(?:st|nd|rd|th))
        \s+of\s+(?:the\s+)?(?:(?P<e_nth>{_ENGLISH_MONTH_ORDINAL})\s+)?
        (?:(?P<e_next>following|next|subsequent)|(?P<e_prev>previous|preceding|prior)|current|same)?\s*
        (?:calendar\s+)?month\b
        (?:(?P<e_after>\s+(?:following|after)\b)|(?P<e_before>\s+(?:before|preceding|prior\s+to)\b))?
      | (?P<monatsende>monatsende|monatsletzten)(?P<m_before>{_BEFORE_EVENT})?
    )""",
    re.IGNORECASE | re.VERBOSE,
)
# The words that count a month end on from the period's start, or back from the event it comes before.
_MONTHS_ON = ("next", "following", "follows", "e_next", "e_after")
_MONTHS_BACK = ("prev", "previous", "before", "e_prev", "e_before", "m_before")


def _named_day(match: re.Match[str]) -> int:
    if match.group("end") or match.group("lapse") or match.group("e_end") or match.group("monatsende"):
        return _MONTH_END
    if match.group("middle") or match.group("e_middle"):
        return _MONTH_MIDDLE
    if match.group("start") or match.group("e_start"):
        return _MONTH_START
    digits = match.group("digits") or match.group("e_digits")
    return int(digits) if digits else _ORDINAL_WORDS[match.group("word").casefold()]


def _months_on(match: re.Match[str]) -> int | None:
    """How many months on the month a period ends in is (negative: back, before the event it comes before);
    ``None`` when the words don't say which month, or name a period rather than a month's end: "bis zum Ablauf
    des zwölften Monats nach Zugang" (a plain month, no calendar month and no following one) is twelve months,
    ending on the day of the same number (§ 188 Abs. 2 BGB: :func:`parse_periods`), not on the twelfth month's
    last day — the earlier day the law counts."""
    back = any(match.group(name) for name in _MONTHS_BACK)
    nth = match.group("nth") or match.group("e_nth")
    count = _ORDINAL_WORDS[nth.casefold()] if nth else None
    if count is None and match.group("nth_digits"):
        count = int(match.group("nth_digits"))
    if count is not None:
        named_month = match.group("calendar") or any(
            match.group(name) for name in ("next", "after_next", "following", "follows", "prev", "previous")
        )
        if match.group("lapse") and not named_month:
            return None
        return -count if back else count
    if match.group("after_next"):
        return 2
    if any(match.group(name) for name in _MONTHS_ON):
        return 1
    if back:
        return -1
    return None if match.group("open") else 0


def month_ends_named(text: str) -> set[tuple[int, int]]:
    """The ``(months, day)`` ``text`` names as the end of a period: so many months on from its start, then that day
    of the month (a month's end is 31, its last day; its middle 15, its start 1: § 192 BGB) — "bis zum Ende des auf
    den Zugang folgenden Monats" and "Ende des Folgemonats" are ``(1, 31)``, "am 15. des Folgemonats" ``(1, 15)``,
    "zum Ende des dritten auf die Bekanntgabe folgenden Kalendermonats" ``(3, 31)``, "bis zum Ablauf des zweiten
    Kalendermonats nach dem Zugang" and "bis zum Ablauf des übernächsten Monats" ``(2, 31)``, "bis zum Ende des
    Monats" and "zum Monatsende" ``(0, 31)``, "by the end of the month following receipt" ``(1, 31)``. Months
    counted back from the event the period comes before are negative: "bis zum Ende des Vormonats", "zum
    Monatsende vor Kursbeginn" and "bis zum Ende des Monats vor dem Umzug" are ``(-1, 31)``, "am 15. des
    vorangehenden Monats" ``(-1, 15)``, "by the end of the previous month" ``(-1, 31)``. "Ende des Monats nach
    Zugang" names none: it doesn't say which month; nor does "bis zum Ablauf des zwölften Monats nach Zugang",
    a period of twelve months (:func:`_months_on`)."""
    named: set[tuple[int, int]] = set()
    for match in _MONTH_END_PHRASE.finditer(fold_punctuation(text)):
        months = _months_on(match)
        if months is not None:
            named.add((months, _named_day(match)))
    return named


def _end_day_reasons(
    quote: str, signed: tuple[int, PeriodUnit], day: int, stated: set[tuple[int, PeriodUnit]]
) -> list[str]:
    """The reasons for a relative spec's period (``signed``, canonical: :func:`_canonical_period`, negative when
    counted back) that ends on ``day`` of its month (``DateSpec.day_of_month``): none when its quote names its months
    and that day together, the same way (:func:`month_ends_named`: "bis zum Ende des Vormonats" is one month back,
    day 31); else the period's length must be stated as any other (``stated``: the quote's periods) or by those
    words — which way it runs is :func:`direction_reasons`' — and the day named (:func:`month_ends_named`,
    :func:`days_of_month_named`)."""
    named = month_ends_named(quote)
    if signed[1] == "months" and (signed[0], day) in named:
        return []
    months = {(abs(count), "months") for count, _ in named}
    period = (abs(signed[0]), signed[1])
    reasons = [] if period in stated | months else [PERIOD_NOT_IN_QUOTE]
    if day not in {named_day for _, named_day in named} | days_of_month_named(quote):
        reasons.append(END_DAY_NOT_IN_QUOTE)
    return reasons


# --------------------------------------------------------------------------------------------------
# The day a period counts from, written elsewhere in the letter
# --------------------------------------------------------------------------------------------------

# The events a period counts from, as an item's words name them after the word that counts from them ("vierzehn
# Tage ab dem Tag der Lieferung", "zwei Wochen vor Kursbeginn") and as a letter writes them beside the day they
# happened ("mit der Lieferung am 17.12.2026", "Kursbeginn: 14.01.2027", "Das Mietverhältnis endet am 30.06.2027").
_EVENT_WORDS: dict[str, str] = {
    "delivery": (
        r"\w*lieferung|geliefert|liefertag|lieferdatum|zugestellt|\w*zustell\w*|zugang|zugegangen|erhalt|erhalts"
        r"|erhalten|empfang|empfangen|ankunft|angekommen|eingetroffen|eintreffen|übergabe|übergeben|ausgehändigt"
        r"|aushändigung|einwurf|eingeworfen|eingelegt|(?<!post\s)gebracht|delivery|delivered|receipt|received"
        r"|arrival|arrived"
    ),
    # the contract's conclusion: "ab Vertragsschluss", "mit dem Tag, an dem der Vertrag geschlossen wurde"
    "conclusion": (
        r"\w*vertragsschlus\w*|\w*vertragsabschlus\w*|abschluss|abgeschlossen|geschlossen|unterschrieben|unterzeichnet"
        r"|unterschrift|unterzeichnung|vertragsdatum|conclu\w*|signed|signing"
    ),
    "order": r"bestell\w*|kaufdatum|auftragsdatum|order|ordered|orders|purchased?",
    "start": (
        r"\w*beginn|beginnt|begonnen|beginnend|\w*start|startet|anfang|\w*antritt|einzug|inkrafttreten|in\s+kraft"
        r"|begins?|beginning|starts?|commence\w*"
    ),
    "end": (
        r"ende|(?:vertrags|miet|arbeits|beschäftigungs|dienst|laufzeit|kurs|leasing|versicherungs|ausbildungs)ende"
        r"|endet|enden|beendet|beendigung|\w*ablauf|ausläuft|auszug|kündig\w*|gekündigt|ends?|ending|expires?|expiry"
        r"|terminat\w*"
    ),
    "appointment": (
        r"termin|termine|termins|(?:gerichts|verhandlungs|untersuchungs|behandlungs|besichtigungs|beratungs|gesprächs"
        r"|anhörungs|impf|arzt|vorstellungs|abhol|übergabe)termin\w*|veranstaltung\w*|sitzung\w*|verhandlung\w*"
        r"|untersuchung\w*|besichtigung\w*|umzug\w*|appointment\w*|meeting\w*|hearing\w*"
    ),
    # the letter's own date ("nach dem Briefdatum", "ab heute", "within 14 days of the date of this letter")
    "letter": (
        r"briefdatum|ausstellungsdatum|datum\s+(?:dieses|des|unseres)\s+(?:schreibens|briefes|bescheides?)"
        r"|heute|heutigen\s+(?:tag|datum)|date\s+of\s+(?:this|the|our)\s+(?:letter|notice)|letter\s+date|today"
    ),
    # an invoice's date ("14 Tage nach Rechnungsdatum", "within 14 days of the invoice date")
    "invoice": (
        r"rechnungsdatum|rechnungsstellung|datum\s+(?:dieser|der|unserer)\s+rechnung|invoice\s+date"
        r"|date\s+of\s+(?:this|the|our)\s+invoice"
    ),
}
_EVENTS = {
    event: re.compile(rf"(?<![^\W\d_])(?:{words})(?![^\W\d_])", re.IGNORECASE)
    for event, words in _EVENT_WORDS.items()
}
# Events that have happened when a period starts from them: a delivery, conclusion or order the letter writes as yet
# to come or planned ("wird am 20.01.2027 geliefert", "Lieferung voraussichtlich am …") is no day it happened.
_HAPPENED = frozenset({"delivery", "conclusion", "order"})
_PENDING_EVENT = re.compile(
    r"\b(?:wird|werden|würde|würden|soll|sollen|voraussichtlich|geplant\w*|erwartet\w*|will|shall|expected"
    r"|planned|scheduled)\b",
    re.IGNORECASE,
)
# … nor a day only a bound or a promise of it ("Lieferung bis spätestens 20.12.2026", "frühestens ab dem …", "delivered
# by 20 December 2026", "Die Lieferung erfolgt am 20.12.2026", "kommt am …"): the event may come on another day.
_BOUND_OR_PROMISE = re.compile(
    r"\b(?:bis|spätestens|frühestens|innerhalb|binnen|ab|nach|vor|until|by|before|after|from|no\s+later\s+than)"
    r"\s+(?:(?:zum|zur|dem|den|spätestens|frühestens|einschließlich|the)\s+)*$"
    r"|\b(?:erfolgt|erfolgen|kommt|kommen)\s+(?:\S+\s+){0,2}?$",
    re.IGNORECASE,
)
# The day of another document, not the day an end comes ("Ihre Kündigung vom 15.11.2026"): never the end's day.
_DOCUMENT_DAY = re.compile(r"\b(?:vom|from|dated|seit|ab)\s*$", re.IGNORECASE)
# A day that belongs to the word right before it ("Ihre Bestellung vom 26.11.2026", "Der Mahnbescheid vom
# 16.10.2026 ist Ihnen zugestellt worden", "your order dated 26 November 2026"): that word's event, no other.
_OWNED = re.compile(r"(?<![^\W\d_])([^\W\d_]+)\s+(?:vom|dated)\s*$", re.IGNORECASE)
# The labels beside a letter's or invoice's own date on its page: "Datum: 18.12.2026", "Rechnungsdatum 10.12.2026".
_DATE_LABELS = {
    "letter": re.compile(r"(?<![^\W\d_])(?:datum|briefdatum|ausstellungsdatum|date)\s*:?\s*$", re.IGNORECASE),
    "invoice": re.compile(
        r"(?<![^\W\d_])(?:rechnungsdatum|datum\s+der\s+rechnung|invoice\s+date)\s*:?\s*$", re.IGNORECASE
    ),
}
# A word that counts a period from an event, which its next words name ("ab dem Tag der Sofalieferung", "Die Frist
# beginnt an dem Tag, an dem Sie die letzte Ware erhalten haben").
_COUNTED_FROM = re.compile(
    r"\b(?:nach|ab|seit|vor|mit|beginnt|beginnen|läuft|laufen|from|after|before|following|since|of|begins|runs)\b",
    re.IGNORECASE,
)
# One that counts back to an event its sentence has already named, which is yet to come ("Können Sie den Termin nicht
# wahrnehmen, sagen Sie ihn bitte drei Werktage vorher ab") — no comparison ("wie vorher").
_COUNTED_BACK_TO = re.compile(
    r"\b(?<!wie\s)(?:vorher|zuvor|davor|vorab|im\s+voraus|beforehand|in\s+advance)\b", re.IGNORECASE
)
_TO_COME = ("appointment", "start")
_COUNTED_FROM_REACH = 80  # the characters after it looked at for the event's word, within its sentence
# The words that pick one of several such days: "ab dem Tag, an dem die letzte Ware … angekommen ist".
_PICK_LAST = re.compile(r"\b(?:letzte[mnrs]?|last|final)\b", re.IGNORECASE)
_PICK_FIRST = re.compile(r"\b(?:erste[mnrs]?|first)\b", re.IGNORECASE)
_BESIDE = 40  # the characters that may stand between an event's word and the day the letter writes beside it
_WORDS_END = re.compile(r"[.;:!?](?=\s|$)")
# Where a letter's text breaks: a column gap or a blank line (a cell barrier); a sentence's end before the next
# sentence's capital (not "Nr. 4", "z. B. die"); a short line that ends no sentence (a heading, a subject line:
# "Kündigung des Mietverhältnisses"), never one that runs on (",", ":", "-").
_GAP = re.compile(r"[ \t]{3,}|\n[ \t]*\n")
_BREAK = re.compile(r"\||[.;!?](?=\s+[\"„(]?[A-ZÄÖÜ]|\s*\||\s*$)|(?<=[^\n,:;-])\n")
_SHORT_LINE = 60
# A day written in a sentence's words, not as a line's date ("Berlin, 05.01.2027"): "am 20.11.2026", "Ihre
# Bestellung vom 26.11.2026", "am Freitag, dem 18.12.2026", "on 5 December 2026".
_IN_WORDS = re.compile(r"\b(?:am|vom|zum|on)\s+(?:[^\W\d_]+,?\s+){0,2}$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class _Counted:
    """An event an item's words count a period from, and which of several days of it they pick, if any."""

    event: str
    pick: Literal["last", "first"] | None


@dataclass(frozen=True, slots=True)
class _Written:
    """A day a letter writes with a year, the words right before and after it (:func:`_written`), its sentence, and
    whether it is the only day that sentence writes, in its words (:data:`_IN_WORDS`)."""

    day: date
    before: str
    after: str
    sentence: str
    alone: bool


def _events_counted_from(words: Sequence[str]) -> set[_Counted]:
    """The events ``words`` (an item's quote, its spec's words the letter writes) count a period from: an event's word
    in the sentence a few words after a word that counts from it ("nach dem Briefdatum", "ab dem Tag der
    Sofalieferung", "vor Kursbeginn", "of the invoice date"), or an appointment's or a start's before one that counts
    back to it ("Können Sie den Termin nicht wahrnehmen, … drei Werktage vorher")."""

    def named(said: str, events: Iterable[str]) -> set[_Counted]:
        pick: Literal["last", "first"] | None = (
            "last" if _PICK_LAST.search(said) else "first" if _PICK_FIRST.search(said) else None
        )
        return {_Counted(event, pick) for event in events if _EVENTS[event].search(said)}

    found: set[_Counted] = set()
    for text in words:
        folded = fold_punctuation(text)
        for counted in _COUNTED_FROM.finditer(folded):
            window = folded[counted.end() : counted.end() + _COUNTED_FROM_REACH]
            stop = _WORDS_END.search(window)
            found |= named(window[: stop.start()] if stop else window, _EVENTS)
        for back in _COUNTED_BACK_TO.finditer(folded):
            found |= named(_WORDS_END.split(folded[: back.start()])[-1], _TO_COME)
    return found


def _flow(text: str) -> str:
    """A page's text with a column gap or a blank line as a barrier ("|"), its lines kept."""
    return _GAP.sub(" | ", fold_punctuation(join_hyphenated(text).replace("\r\n", "\n").replace("\r", "\n")))


def _written(texts: Sequence[str]) -> list[_Written]:
    """Every day the letter's ``texts`` write with a year (not an ambiguous "03/05/2026"): the words right before it
    and right after it on its line — at most :data:`_BESIDE` characters, within its cell and sentence, never past
    another date — and its sentence (within its cell), and whether it is that sentence's only day, written in its
    words (:data:`_IN_WORDS`: never a line's own date, "Berlin, 05.01.2027", before the next line's words)."""
    found: list[_Written] = []
    for text in texts:
        flow = _flow(text)
        spans = [span for span in date_spans(flow) if not span[2].ambiguous and span[2].year is not None]
        masked = list(flow)
        for span_start, span_end, _ in spans:
            masked[span_start:span_end] = "0" * (span_end - span_start)
        plain = "".join(masked)  # a date's own dots end no sentence
        breaks = [
            stop
            for stop in _BREAK.finditer(plain)
            if stop.group() != "\n" or _short_line(plain, stop.start())
        ]
        for index, (start, end, mention) in enumerate(spans):
            day = mention.as_date()
            if day is None:
                continue
            opens = max((stop.end() for stop in breaks if stop.end() <= start), default=0)
            closes = next((stop.start() for stop in breaks if stop.start() >= end), len(flow))
            sentence = (opens, closes)
            alone = sum(sentence[0] <= other < sentence[1] for other, _, _ in spans) == 1
            low = max(start - _BESIDE, opens, spans[index - 1][1] if index else 0)
            line_end = flow.find("\n", end)
            high = min(
                end + _BESIDE,
                sentence[1],
                spans[index + 1][0] if index + 1 < len(spans) else len(flow),
                line_end if line_end >= 0 else len(flow),
            )
            before = flow[low:start]
            alone = alone and bool(_IN_WORDS.search(before))
            found.append(_Written(day, before, flow[end:high], flow[sentence[0] : sentence[1]], alone))
    return found


def _short_line(text: str, newline: int) -> bool:
    """Whether the line that ends at ``newline`` is short: a heading or a subject line, no wrapped sentence's."""
    return newline - (text.rfind("\n", 0, newline) + 1) < _SHORT_LINE


def _for_event(event: str, written: _Written, letter_date: date | None = None) -> bool:
    """Whether the letter writes ``written`` as the day of ``event``: an event's word right beside it, or anywhere in
    its sentence when it is the only day there ("Sie haben heute, am 20.11.2026, … den Wartungsvertrag
    unterschrieben"); a day that belongs to the word before it only for that word's event (:data:`_OWNED`: "Der
    Mahnbescheid vom 16.10.2026 ist Ihnen zugestellt worden" is no delivery day); never a day yet to come of an
    event that must have happened (:data:`_HAPPENED`: written as to come, :data:`_PENDING_EVENT`; after the letter's
    own date, ``letter_date``, as read; or only as a bound or a promise, :data:`_BOUND_OR_PROMISE`: "Lieferung bis
    spätestens 20.12.2026", "Die Lieferung erfolgt am …"), nor an end's day written as another document's ("Ihre
    Kündigung vom 15.11.2026")."""
    pattern = _EVENTS[event]
    if event in _HAPPENED and (
        _PENDING_EVENT.search(written.sentence)
        or (letter_date is not None and written.day > letter_date)
        or _BOUND_OR_PROMISE.search(written.before)
    ):
        return False
    if event == "end" and _DOCUMENT_DAY.search(written.before):
        return False
    owner = _OWNED.search(written.before)
    if owner is not None:
        return bool(pattern.search(owner.group(1)))
    beside = bool(pattern.search(written.before) or pattern.search(written.after))
    return beside or (written.alone and bool(pattern.search(written.sentence)))


def _event_days(event: str, texts: Sequence[str], letter_date: date | None) -> set[date]:
    """The days the letter writes for ``event`` (:func:`_for_event`: one that must have happened never after the
    letter's date, ``letter_date``, as read), or — for the letter's own date or its invoice's — beside its label, else
    the letter's date when the letter writes it."""
    written = _written(texts)
    if event not in ("letter", "invoice"):
        return {found.day for found in written if _for_event(event, found, letter_date)}
    own = (
        {letter_date}
        if letter_date is not None and letter_date in {found.day for found in written}
        else set()
    )
    labelled = {found.day for found in written if _DATE_LABELS[event].search(found.before)}
    return (labelled or own) if event == "invoice" else (own or labelled)


def anchor_written_for(
    words: Sequence[str], anchor: date, texts: Sequence[str], letter_date: date | None
) -> bool:
    """Whether the day a period counts from (an ``explicit_date`` anchor its item's sentence doesn't write) is the day
    the letter writes for the event its words count from — ``words``: the item's quote and its spec's words the letter
    writes; ``texts``: the letter's visible text; ``letter_date``: the letter's own date as read.

    The words name the event after a word that counts from it (:func:`_events_counted_from`): a delivery ("ab dem
    Tag der Sofalieferung", "nach Erhalt der Ware"), the contract's conclusion ("ab Vertragsschluss"), an order, a
    start ("vor Kursbeginn"), an end ("vor dem Ende des Mietverhältnisses"), an appointment ("vor dem Termin", or "den
    Termin … drei Werktage vorher"), or the letter's own date ("nach dem Briefdatum", "nach Rechnungsdatum"). The
    letter must write the day for that event (:func:`_for_event`: "mit der heutigen Lieferung am 17.12.2026", "Der Kurs
    beginnt am 14.01.2027"), or — the letter's own date — as its date ("Musterauenhof, 18.12.2026" read as the letter's
    date) or beside its label ("Rechnungsdatum: 10.12.2026"). It must be the only day the letter writes for that event, or the one the words
    pick ("die letzte Ware": the latest of two deliveries, "the first": the earliest). Any other day — one the letter
    doesn't write, writes for something else, or writes for the same event beside another the words don't choose
    between — stays unconfirmed (``DATE_NOT_IN_QUOTE``)."""
    for counted in _events_counted_from(words):
        days = _event_days(counted.event, texts, letter_date)
        if anchor not in days:
            continue
        picked = max(days) if counted.pick == "last" else min(days) if counted.pick == "first" else None
        if len(days) == 1 or anchor == picked:
            return True
    return False


# --------------------------------------------------------------------------------------------------
# Spec consistency
# --------------------------------------------------------------------------------------------------


def spec_consistency(quote: str, spec: DateSpec, amount: float | None) -> tuple[bool, list[str]]:
    """Whether a DateSpec (and an item amount) is stated by its quote — SPEC §21.

    * fixed: ``spec.date`` must be a date written in the quote (a date without year is flagged);
    * relative: amount + unit must be written in the quote (digits or number words; 2 weeks ≡ 14
      days, 1 year ≡ 12 months; ``Werktage`` is ``werktage``, not ``business_days``); an explicit
      anchor date must be written in the quote;
    * an item amount must appear in the quote;
    * ambiguous numeric dates (03/05/2026) are always flagged.

    Returns ``(ok, reasons)``; ``ok`` is ``True`` iff ``reasons`` is empty.
    """
    mentions = parse_dates(quote)
    reasons: list[str] = []
    if any(m.ambiguous for m in mentions):
        reasons.append(AMBIGUOUS_DATE)
    if spec.type == "fixed":
        reasons.extend(_fixed_reasons(spec, mentions))
    elif spec.type == "relative":
        reasons.extend(_relative_reasons(quote, spec, mentions))
    if amount is not None and not any(abs(value - amount) < 0.005 for value in parse_amounts(quote)):
        reasons.append(AMOUNT_NOT_IN_QUOTE)
    return not reasons, reasons


def _fixed_reasons(spec: DateSpec, mentions: list[DateMention]) -> list[str]:
    target = _iso_date(spec.date)
    if target is None:
        return [INCOMPLETE_SPEC]
    if any(m.as_date() == target for m in mentions):
        return []
    yearless = [m for m in mentions if m.year is None]
    reasons = [DATE_WITHOUT_YEAR] if yearless else []
    if not any((m.day, m.month) == (target.day, target.month) for m in yearless):
        reasons.append(DATE_NOT_IN_QUOTE)
    return reasons


def _relative_reasons(quote: str, spec: DateSpec, mentions: list[DateMention]) -> list[str]:
    if spec.amount is None or spec.unit is None:
        return [INCOMPLETE_SPEC]
    stated = {_canonical_period(n, u) for n, u in parse_periods(quote)}
    # a period counted back is stated by its length ("zwei Wochen vor …" for -2 weeks)
    period = _canonical_period(abs(spec.amount), spec.unit)
    if spec.day_of_month is not None:
        reasons = _end_day_reasons(
            quote, _canonical_period(spec.amount, spec.unit), spec.day_of_month, stated
        )
    else:
        reasons = [] if period in stated else [PERIOD_NOT_IN_QUOTE]
    if spec.anchor == "explicit_date":
        anchor = _iso_date(spec.anchor_date)
        if anchor is None or not any(m.as_date() == anchor for m in mentions):
            reasons.append(DATE_NOT_IN_QUOTE)
    return reasons


def working_day_consistency(quote: str, working_day: int | None) -> list[str]:
    """Whether a recurrence's working day (``Recurrence.working_day``, "spätestens am dritten Werktag eines
    jeden Monats" is 3) is stated by its item's quote: ``[WORKING_DAY_NOT_IN_QUOTE]`` unless the quote names
    that ordinal (:func:`working_days_named`); ``[]`` for a recurrence without one. Only the quote counts
    here: the working day is the reading's claim about that sentence (the letter's one sentence stating
    when the payment is due can still vouch for it: :func:`payment_day_sentence`)."""
    if working_day is None or working_day in working_days_named(quote):
        return []
    return [WORKING_DAY_NOT_IN_QUOTE]


def day_of_month_consistency(
    quote: str, day: int | None, rule: Recurrence | None = None, first: date | None = None
) -> list[str]:
    """Whether a recurrence's day of the month (``Recurrence.day_of_month``, "zum 1. eines Monats" is 1) is
    stated by its item's quote: ``[DAY_OF_MONTH_NOT_IN_QUOTE]`` unless the quote names that day
    (:func:`days_of_month_named`), in words ("zur Monatsmitte" is 15) or — for ``rule``, the recurrence — as a
    schedule of dates ("fällig jeweils am 10.03., 10.06., 10.09. und 10.12." every 3 months, "31.03., 30.06.,
    30.09. und 31.12." the 31st: :func:`schedule_days_named`; never a single start date, "ab dem 01.11.2026"),
    or as the middle of each quarter for a reading every 3 months whose first date ``first`` — one its letter
    writes — is that middle (:func:`mid_quarter_named`); ``[]`` for a recurrence without one. Only the quote
    counts, as for a working day (:func:`working_day_consistency`)."""
    if day is None or day in days_of_month_named(quote, rule, first):
        return []
    return [DAY_OF_MONTH_NOT_IN_QUOTE]


def _canonical_period(amount: int, unit: PeriodUnit) -> tuple[int, PeriodUnit]:
    """Equal periods in one form: weeks → days (§ 188 Abs. 2 BGB ends both on the same weekday),
    years → months."""
    if unit == "weeks":
        return amount * 7, "days"
    if unit == "years":
        return amount * 12, "months"
    return amount, unit


def _iso_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


# --------------------------------------------------------------------------------------------------
# How well a date was read (§ 21 confidence rubric)
# --------------------------------------------------------------------------------------------------

REASON_TEXT: dict[str, str] = {
    AMBIGUOUS_DATE: "The date in the letter can be read two ways (day/month) — please check it.",
    DATE_WITHOUT_YEAR: "The letter gives this date without a year — please check the year.",
    DATE_NOT_IN_QUOTE: "This date doesn't appear in the sentence it was taken from — please check it.",
    PERIOD_NOT_IN_QUOTE: "The period (e.g. “one month”) doesn't appear in the sentence it was taken from — please check it.",
    AMOUNT_NOT_IN_QUOTE: "The amount doesn't appear in the sentence it was taken from — please check it.",
    INCOMPLETE_SPEC: "Part of the date description is missing — please check it.",
    WORKING_DAY_NOT_IN_QUOTE: "The working day (e.g. “the 3rd working day”) doesn't appear in the sentence it was taken from — please check it.",
    DAY_OF_MONTH_NOT_IN_QUOTE: "The day of the month (e.g. “on the 1st of each month”) doesn't appear in the sentence it was taken from — please check it.",
    END_DAY_NOT_IN_QUOTE: "The day of the month the period ends on (e.g. “the end of the following month”) doesn't appear in the sentence it was taken from — please check it.",
    PERIOD_COUNTED_BACK: "The letter counts this period back from its date (“… before”), so Ordnung counted it back, to the earlier date — please check it.",
    PERIOD_DIRECTION_UNCLEAR: "It isn't clear whether the letter counts this period forward or back from its date — please check the date against the letter.",
    READING_INCOMPLETE: "Ordnung took this deadline from the letter's own instructions on how to object, because Claude's reading left it out — check it against the letter.",
    DEADLINE_LEFT_OUT: "Ordnung took this date from the letter's own words, because Claude's reading left it out — check it against the letter.",
}
#: The note an incomplete reading's to-do carried before (it said "worked this date out"
#: also when no date could be worked out), as receipts already stored say it.
_EARLIER_READING_INCOMPLETE = "Ordnung worked this date out from the letter's own instructions on how to object, because Claude's reading left the deadline out — check it against the letter."
UNVERIFIED_NOTE = "We couldn't find this sentence in the letter — please check the date against the letter."
MODEL_READ_NOTE = "This was read by AI from a photo or scan — compare the date with the paper letter."
_GROUNDING_NOTES: dict[Grounding, str] = {"unverified": UNVERIFIED_NOTE, "model_read": MODEL_READ_NOTE}
_NOTED_REASONS = {text: reason for reason, text in REASON_TEXT.items()} | {
    _EARLIER_READING_INCOMPLETE: READING_INCOMPLETE
}
_FAILURES: dict[Confidence, int] = {"high": 0, "medium": 1, "low": 2}
#: Reasons that make a date ``low`` on their own (:func:`grade_reading`).
_LOW_REASONS = frozenset({AMBIGUOUS_DATE, READING_INCOMPLETE, DEADLINE_LEFT_OUT, PERIOD_DIRECTION_UNCLEAR})


def grade_reading(
    receipt: ComputationReceipt, grounding: Grounding, reasons: Sequence[str]
) -> ComputationReceipt:
    """Apply the § 21 confidence rubric's reading conditions on top of the engine's own grade.

    Each failed condition (quote not located in the page text, quote not stating the DateSpec, the
    amount, the working day or the day of the month, a period counted back against the reading:
    any ``reasons``) lowers the confidence one level; an ambiguous numeric date makes it ``low``, and so do a
    period whose words leave open which way it counts (:data:`PERIOD_DIRECTION_UNCLEAR`) and a date Ordnung worked
    out itself because the reading left it out (:data:`READING_INCOMPLETE`, :mod:`ordnung.ingest.gaps`) — however
    sure the engine is of a period with an explicit start. Reasons are added to the receipt's warnings
    (:data:`REASON_TEXT`).
    """
    failures = _FAILURES[receipt.confidence]
    notes: list[str] = []
    if grounding in _GROUNDING_NOTES:
        failures += 1
        notes.append(_GROUNDING_NOTES[grounding])
    if reasons:
        failures += 1
        notes.extend(REASON_TEXT.get(reason, reason) for reason in reasons)
    if any(reason in _LOW_REASONS for reason in reasons):
        failures = max(failures, 2)
    confidence: Confidence = "high" if failures == 0 else "medium" if failures == 1 else "low"
    return receipt.model_copy(update={"confidence": confidence, "warnings": [*receipt.warnings, *notes]})


def regrade(receipt: ComputationReceipt, graded: ComputationReceipt | None) -> ComputationReceipt:
    """``receipt`` graded by the reading ``graded`` was graded by, as the notes :func:`grade_reading`
    added to it say: the next occurrence of a schedule is read from the same sentence. Nothing else
    of ``graded`` carries over (not the confidence or warnings its own date had)."""
    notes = graded.warnings if graded is not None else []
    grounding: Grounding = next(
        (found for found, note in _GROUNDING_NOTES.items() if note in notes), "verified"
    )
    reasons = [_NOTED_REASONS[note] for note in notes if note in _NOTED_REASONS]
    return grade_reading(receipt, grounding, reasons)
