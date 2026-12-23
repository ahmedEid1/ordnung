"""What a letter says about the days its own period counts, found by code in its text.

"Binnen 7 Arbeitstagen" counts Monday to Friday without public holidays, "binnen 7 Werktagen" Monday to Saturday
(:mod:`ordnung.rules.calendar_de`). Some letters say themselves which further days don't count: a bank whose
*Bankarbeitstage* leave out 24 and 31 December, a nursery or a company whose Christmas closure "is not counted", an
office for which Saturday is no *Werktag*. The engine then counts the period the letter's way
(:mod:`ordnung.rules.own_days`) — a later date, so only plain words that code reads **in full** move it.

:func:`day_definitions` looks at each sentence of the letter's visible text (a photo's transcript), never its hidden
text, and reads it word by word: every word of a clause must be one it knows (:data:`_WORDS`). A clause is a
definition when it

* says that days are not counted (:func:`_says`) — "zählen nicht (mit)", "zählen nicht als Arbeitstage", "werden
  nicht mitgezählt / mitgerechnet / berücksichtigt", "bleiben außer Betracht / außen vor / unberücksichtigt", "gelten
  nicht als Werktage", "sind keine Bankarbeitstage"; "are not counted", "do not count as working days", "are not
  business days", "are disregarded";
* takes them out of the days it counts — "ausgenommen", "außer", "mit Ausnahme", "ohne", "nicht aber"; "except",
  "excluding", "not counting" — right after the period ("binnen 5 Arbeitstagen (ohne den 24. und 31. Dezember)") or in
  a definition of its working days ("Arbeitstage sind Montag bis Freitag mit Ausnahme …");
* or says which weekdays count: "Als Werktage gelten Montag bis Freitag", "Samstage zählen mit".

The days (:func:`_days`): single ones ("24. und 31. Dezember", "Heiligabend und Silvester", "24./31.12.",
"Rosenmontag"), stretches ("vom 24.12. bis (einschließlich) 01.01."), with a year or — every year — without one,
Saturdays and weekends; a closure "these days" point back to ("Unser Haus ist vom 24.12. bis 01.01. geschlossen. Diese
Tage zählen nicht mit."). Sundays and public holidays never count anyway.

Nothing is a definition that doesn't say so in such words: a mere closure ("Unser Büro ist vom 24.12. bis 01.01.
geschlossen"), opening hours ("an allen Arbeitstagen außer am 24. Dezember erreichbar"), days that are no public
holiday ("Der 24. Dezember zählt nicht als Feiertag"), or anything else not counted — payments, days off, sick days
("Zahlungen nach dem 24.12. sind nicht berücksichtigt"): a noun code doesn't know. A clause that names working days or
the period but holds a word, a condition or a day code can't read ("zwischen den Jahren", "unsere Brückentage",
"sofern …") is kept as ``unread``: the period stays counted plainly, the earlier date, and the to-do says so.

A definition is about a period in working days in its own sentence or the one right before it; one that names the
period, or the period's own kind of day, also about one in the next sentence or two before (:func:`_about`). One
further away is kept too, as a reason to check only. Periods the law sets are never counted a sender's way
(:func:`ordnung.rules.deadlines._letters_count`).
"""

from __future__ import annotations

import itertools
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from functools import lru_cache
from typing import Literal, NamedTuple

from ordnung.ingest.stated_days import _text
from ordnung.ingest.verify import _NUMBER_WORDS, PageInput, parse_periods
from ordnung.ingest.written_dates import DateMention, date_spans
from ordnung.models import PeriodUnit
from ordnung.rules.own_days import DayDefinition, DaySpan, DefinedPeriod, LeftOut, MovingDay, plain_words

#: A working day by any name a letter gives it: German in one word, English in two.
_UNIT = r"(?:bank)?(?:arbeits|geschäfts)tag(?:e[ns]?)?|werktag(?:e[ns]?)?"
_ENGLISH_UNIT = r"(?:bank(?:ing)?\s+)?(?:working|business)[\s-]+days?|banking\s+days?"
_ANY_UNIT = re.compile(rf"\b(?:{_UNIT}|{_ENGLISH_UNIT})\b", re.IGNORECASE)
#: "Geschäftstage" are working days (§ 675n Abs. 1 BGB), a word :func:`~ordnung.ingest.verify.parse_periods` doesn't know.
_BUSINESS_DAY = re.compile(r"\b(?:bank)?geschäftstag|\bbanking(?=\s+day)", re.IGNORECASE)
#: The longest sentence read: a definition is a plain sentence, a list of thousands of dates is none.
_LONGEST_SENTENCE = 1200
#: The most periods in working days, and definitions, looked at in a letter: none states more.
_MOST = 60
#: How much of the letter's words the explanation shows.
_SHOWN = 170
#: How many sentences away a definition may stand that names neither the period nor its kind of day.
_NEARBY = 2

#: Words of several parts, read as one; what they mean is as in :data:`_WORDS`.
_PHRASES: tuple[tuple[str, str], ...] = (
    ("unit", _ENGLISH_UNIT),
    ("eve", r"heilig(?:er|en|em)\s+abend|christmas\s+eve"),
    ("new_years_eve", r"new\s+year'?s\s+eve"),
    ("new_year", r"new\s+year'?s\s+day"),
    (
        "holiday",
        r"(?:(?:[12]\.|ersten?|zweiten?)\s*(?:und|u\.|&)\s*)?(?:[12]\.|ersten?|zweiten?)\s*"
        r"(?:weihnachts|oster|pfingst)(?:feier)?tag(?:e[ns]?|s)?"
        r"|(?:public|bank|statutory|national|legal)\s+holidays?|christmas\s+day|boxing\s+day|good\s+friday"
        r"|(?:easter|whit)\s+monday",
    ),
    (
        "vague",
        r"nicht\s+nur|not\s+only|zwischen\s+den\s+jahren|z\.\s*b\.|zum\s+beispiel|u\.\s*a\.|e\.\s*g\.|for\s+example|such\s+as",
    ),
    ("condition", r"es\s+sei\s+denn|as\s+long\s+as"),
    ("counted", r"mit\s+ge(?:zählt|rechnet)"),
    ("out", r"außer\s+(?:betracht|ansatz|acht)|außen\s+vor"),
    (
        "except",
        r"mit\s+ausnahme|abgesehen\s+von|nicht\s+(?:jedoch|aber|hingegen)|with\s+the\s+exception|other\s+than"
        r"|apart\s+from|not\s+(?:including|counting)|but\s+not",
    ),
    ("and", r"as\s+well\s+as"),
    (
        "closure",
        r"(?:christmas|summer|winter|easter|annual|company|office)\s+(?:closure|shutdown|closing|break)"
        r"|[^\W\d_]{2,20}-schließ(?:tage?n?|zeit(?:en)?|ung(?:en)?)",
    ),
    ("fill", r"zusätzlich\s+zu[mr]?"),
)
_TOKEN = re.compile(
    "|".join(rf"(?P<{kind}>\b(?:{pattern})(?!\w))" for kind, pattern in _PHRASES)
    + r"|(?P<short_day>(?-i:\b(?:(?:Mo|Di|Mi|Do|Fr|Sa)\b\.?|So\.)))"
    + r"|(?P<number>\b\d{1,2}(?:\.(?!\d)|(?:st|nd|rd|th)\b)?(?!\d)|\d+)"
    + r"|(?P<word>[^\W\d_]+(?:'[^\W\d_]+)*)|(?P<mark>\S)",
    re.IGNORECASE,
)

#: What a word means in a definition (case-folded). Any other is ``unknown``: the clause can't be read in full.
_WORDS: dict[str, str] = {
    word: kind
    for kind, words in {
        "and": "und u sowie oder bzw beziehungsweise noch and or nor",
        "to": "bis to through until till",
        "from": "vom von from",
        "between": "zwischen between",
        "including": "einschliesslich einschl inklusive inkl inclusive including",
        "not": "nicht not don't doesn't aren't isn't",
        "no": "kein keine keinen keiner no",
        "neither": "weder neither",
        "counted": "mitgezählt mitgerechnet eingerechnet einberechnet angerechnet gezählt gerechnet berücksichtigt "
        "mitzählen mitrechnen mitzuzählen mitzurechnen counted",
        "counts": "zählen zählt rechnen rechnet count counts",
        "along": "mit dazu hinzu",
        "holds": "gelten gilt verstehen considered treated deemed regarded",
        "be": "sind ist seien werden wird are is be will do does shall mean means",
        "stays": "bleiben bleibt lassen",
        "out": "unberücksichtigt unbeachtet excluded disregarded ignored",
        "except": "ausser ausgenommen ausgeschlossen ohne exklusive exkl except excluding without",
        "as": "als as",
        "into": "zu zum zur",
        "these": "diese dieser dieses diesen these this those",
        "days": "tag tage tagen tages kalendertag kalendertage kalendertagen wochentag wochentage wochentagen zeit "
        "zeitraum day days dates time",
        "weekend": "wochenende wochenenden weekend weekends",
        "sunday": "sonntag sonntage sonntagen sonntags sonn sonnund sunday sundays",
        "holiday": "feiertag feiertage feiertagen feiertags holiday holidays weihnachten ostern pfingsten karfreitag "
        "ostermontag pfingstmontag",
        "eve": "heiligabend heiligabends weihnachtsabend",
        "new_years_eve": "silvester silvesters silvestertag silvesterabend",
        "new_year": "neujahr neujahrs neujahrstag neujahrstages",
        "condition": "wenn falls sofern soweit solange vorausgesetzt if unless provided",
        "vague": "ab seit vor nach etwa insbesondere beispielsweise usw etc before after brückentag brückentage "
        "brückentagen jahreswechsel januar februar märz april mai juni juli august september oktober november dezember "
        "january february march june july october december",
        "clause": "wobei dass weil denn sondern whereby because",
        "fill": "der die das den dem des ein eine einer eines einen einem auch ebenfalls ebenso zudem ausserdem dabei "
        "hierbei hier hierfür dafür auf davon hiervon jedoch allerdings aber also zusätzlich ferner weitere weiteren "
        "übrigens ausdrücklich arbeitsfrei dienstfrei jeweils beide beiden beides alle allen jeder jeden jedes jede "
        "ganze ganzen gesamte gesamten wir uns bei beim für in im an am nur ausschliesslich lediglich zwar so wenig "
        "neben gesetzliche gesetzlichen gesetzlicher bundesweite bundesweiten bundeseinheitliche bundeseinheitlichen regionale regionalen unser "
        "unsere unserer unserem unseren unseres hinweis achtung wichtig bitte beachten sie es unter sinne jahr jahres "
        "berechnung zählung the a an of on at our we us for only both each every all any also please note however "
        "either towards toward their it they year "
        # whose days they are: "die Schließtage unserer Einrichtung"
        "bank betrieb betriebes betriebs büro büros einrichtung firma geschäftsstelle haus hauses kanzlei kindergarten "
        "kindergartens kita praxis schule unternehmen unternehmens verein vereins company office offices",
    }.items()
    for word in words.split()
}
_WEEKDAYS: dict[str, int] = {
    name: day
    for day, names in enumerate(
        (
            "montag monday mo",
            "dienstag tuesday di",
            "mittwoch wednesday mi",
            "donnerstag thursday do",
            "freitag friday fr",
            "samstag sonnabend saturday sa",
        )
    )
    for name in names.split()
}
_SATURDAY = 5
#: The days before Easter that offices in many towns keep closed though they are no public holiday: how far from Good
#: Friday.
_MOVING: dict[str, int] = {
    "weiberfastnacht": -50,
    "rosenmontag": -46,
    "faschingsdienstag": -45,
    "fastnachtsdienstag": -45,
    "veilchendienstag": -45,
    "gründonnerstag": -1,
}
_ENDING = re.compile(r"(?:e[ns]?|s)$")
#: The period by name. A remedy's or a notice's ("Widerspruchsfrist", "Kündigungsfrist") is none a sender counts its own
#: way: an unknown word.
_THE_PERIOD = re.compile(
    r"(?:(?:antwort|rückmelde|zahlungs|einreichungs|abgabe|einsende|vorlage)?frist(?:en|berechnung|lauf)?|period|deadline)"
)
#: A closure by name: "Weihnachtsschließung", "Schließzeit", "Betriebsferien", "Betriebsruhe", "closure" — never a
#: person's own "Urlaub" or "Ferien".
_CLOSURE = re.compile(
    r"\w{0,20}schliess(?:ung|ungen|zeit|zeiten|tage?n?|ungstagen?|ungszeit|ungszeiten|ungszeitraum)"
    r"|(?:betriebs|werks|weihnachts|winter|sommer)(?:ferien|ruhe|urlaubs?|pause)|closure|shutdown"
)
#: Words that say a place is closed, in the clause "these days" point back to.
_CLOSED = re.compile(r"\b(?:geschlossen|schließen|schließt|ruht|closed?|closes|shut)\b", re.IGNORECASE)
#: A relative clause: "…, an denen unsere Bank geschlossen ist", "…, on which our offices are closed".
_RELATIVE = re.compile(
    r"\s*(?:(?:an|in|bei|während)\s+(?:denen|dem|der|welche[mnr])\b(?!\s+(?:zeit|tage|zeitraum))"
    r"|(?:on|in|during)\s+which\b|when\b|where\b|wo\b)",
    re.IGNORECASE,
)
#: How a list goes on behind its verb: "…, ebenso der 24. und der 31. Dezember".
_GOES_ON = re.compile(r"(?:ebenso|ebenfalls|auch|sowie|und|as|and|also)\b", re.IGNORECASE)
#: What may stand between a period and an exception to it: from when it runs ("binnen 5 Arbeitstagen nach Zugang dieses
#: Schreibens, ausgenommen …"). Any other word may make it an exception to something else ("…, erreichbar täglich
#: außer …").
_FROM_WHEN = re.compile(
    r"\s*(?:(?:nach|ab|seit|from|after|of|following)(?:\s+[^\W\d_]+){1,6})?[\s,;(]*", re.IGNORECASE
)
#: A sentence's end, before a capital letter or a number: a full stop never ends one after a day's number ("24. Dezember"), a short
#: word ("z. B.") or an abbreviation (:func:`_ends_sentence`).
_STOP = re.compile(r"(?P<mark>[.!?])[\"')]*\s+(?=[\"'(*]?\s?(?-i:[A-ZÄÖÜ\d]))")
_WORD_BEFORE = re.compile(r"(?:[^\W\d_]{3,}|\d{3,}|[\"')])$")
_ABBREVIATION = re.compile(
    r"\b(?:abs|art|bzw|jan|feb|mrz|apr|jun|jul|aug|sep|sept|okt|oct|nov|dez|dec|inkl|exkl|einschl|ggf|evtl|str|tel|zzgl)$",
    re.IGNORECASE,
)
_HEADING = re.compile(r"\b(?:achtung|hinweis|wichtig|note)$", re.IGNORECASE)
#: Where running text breaks: a blank line, another column of a laid-out line.
_BLOCKS = re.compile(r"\n[ \t]*\n|[ \t]{3,}")
#: "24./31.12.", "24.12./31.12.": two days, which the dates' own pattern doesn't see joined.
_SLASHED = re.compile(r"(?<=\d\.)\s?/\s?(?=\d)")

#: The kinds of token that are a day of the calendar.
_DAYISH = frozenset({"date", "number", "eve", "new_years_eve", "new_year", "moving"})
#: … or a day a definition may name at all.
_ITEMS = _DAYISH | {"weekday", "weekend", "sunday", "holiday", "closure"}
#: The kinds a clause that is only a list of days may hold.
_LIST = _ITEMS | {"and", "to", "from", "between", "including", "fill", "days", "vague", "into"}
_NAMED: dict[str, tuple[int, int]] = {"eve": (12, 24), "new_years_eve": (12, 31), "new_year": (1, 1)}


@dataclass(frozen=True)
class _Token:
    kind: str
    text: str
    start: int
    end: int
    day: DateMention | None = None
    value: int = 0


class _Day(NamedTuple):
    month: int
    day: int
    year: int | None


@dataclass(frozen=True)
class _Days:
    """The days a clause names: those left out, whether it names Saturday (or a weekend), and whether it holds a day
    that can't be read."""

    left_out: tuple[LeftOut, ...] = ()
    saturday: bool = False
    unread: bool = False

    @property
    def any(self) -> bool:
        return bool(self.left_out) or self.saturday or self.unread


@dataclass(frozen=True)
class _Found:
    """A definition in a sentence: ``names`` is the kind of working day it names (:func:`_kind_of_day`), ``"period"``
    when it names the period, or ``None``; ``back``: it points back to the sentence before."""

    words: str
    left_out: tuple[LeftOut, ...] = ()
    saturdays: bool | None = None
    unread: bool = False
    names: str | None = None
    back: bool = False


# --------------------------------------------------------------------------------------------------
# Sentences and words
# --------------------------------------------------------------------------------------------------


def _sentences(text: str) -> list[str]:
    """The sentences of a page, each on one line (:data:`_STOP`, :data:`_BLOCKS`)."""
    found: list[str] = []
    for block in _BLOCKS.split(text):
        flat = _SLASHED.sub(" / ", " ".join(block.split()))
        ends = {end for _, end, _ in date_spans(flat)}
        start = 0
        for stop in _STOP.finditer(flat):
            if _ends_sentence(flat, stop, ends):
                found.append(flat[start : stop.end()].strip())
                start = stop.end()
        found.append(flat[start:].strip())
    return [sentence for sentence in found if sentence]


def _ends_sentence(flat: str, stop: re.Match[str], date_ends: set[int]) -> bool:
    """Whether the mark at ``stop`` ends a sentence: after a date without a year ("… bis 01.01. Diese Tage …") unless a
    day's name follows ("24.12. Heiligabend"), else after a word, a longer number or a bracket; "Achtung!" belongs to
    what follows it."""
    before = flat[max(0, stop.start() - 12) : stop.start()]
    if stop["mark"] != ".":
        return _HEADING.search(before) is None
    if stop.end("mark") in date_ends:
        after = _TOKEN.match(flat, stop.end())
        return after is None or _kind(after)[0] not in _ITEMS
    return bool(_WORD_BEFORE.search(before)) and not _ABBREVIATION.search(before)


def _kind(match: re.Match[str]) -> tuple[str, int]:
    """What a token means, and a weekday's or a moving day's number."""
    kind = match.lastgroup or "mark"
    word = match.group().casefold()
    if kind == "mark":
        marks = {
            ",": "comma",
            ";": "stop",
            "!": "stop",
            ":": "colon",
            "(": "open",
            ")": "close",
            "=": "be",
            "-": "dash",
        }
        return ("and" if word in "/&+" else "skip" if word in ".\"'*" else marks.get(word, "unknown")), 0
    if kind == "short_day":
        name = word.rstrip(".")
        return ("sunday", 0) if name == "so" else ("weekday", _WEEKDAYS[name])
    if kind != "word":
        return kind, 0
    stem = _ENDING.sub("", word)
    if word in _WORDS:
        return _WORDS[word], 0
    if stem in _WEEKDAYS and len(stem) > 2:
        return "weekday", _WEEKDAYS[stem]
    if stem in _MOVING:
        return "moving", _MOVING[stem]
    if re.fullmatch(_UNIT, word):
        return "unit", 0
    if _THE_PERIOD.fullmatch(word):
        return "period", 0
    return ("closure" if _CLOSURE.fullmatch(word) else "unknown"), 0


def _tokens(sentence: str) -> list[_Token]:
    """The words, dates and marks of a sentence with what each means. A weekday right before a date belongs to it
    ("Donnerstag, den 24.12."); a dash between two days or weekdays is "bis", one after half a word ("Sonn- und
    Feiertage") nothing, any other a comma."""
    spans: dict[tuple[int, int], list[DateMention]] = {}
    for start, end, mention in date_spans(sentence):
        spans.setdefault((start, end), []).append(mention)
    found: list[_Token] = []
    at = 0
    for (start, end), mentions in [*sorted(spans.items()), ((len(sentence), len(sentence)), [])]:
        for match in _TOKEN.finditer(sentence, at, start):
            kind, value = _kind(match)
            if kind != "skip":
                found.append(_Token(kind, match.group(), match.start(), match.end(), None, value))
        if len(mentions) == 1:
            found.append(_Token("date", sentence[start:end], start, end, mentions[0]))
        elif mentions:  # "03/01/2027": the day and the month can't be told apart
            found.append(_Token("vague", sentence[start:end], start, end))
        at = end
    return _with_dashes(sentence, _without_weekdays_of_dates(_in_context(found)))


def _in_context(tokens: list[_Token]) -> list[_Token]:
    """Words the next one, or the one before, gives another meaning: "bis zum 01.01." says nothing of what the days
    count as, "the period from 24 December" is a stretch of days and no deadline, and "… geschlossen und diese Tage
    …" begins a clause of its own."""
    found: list[_Token] = []
    for before, token, after in zip([None, *tokens], tokens, [*tokens[1:], None], strict=False):
        kind = token.kind
        if kind == "into" and before is not None and before.kind == "to":
            kind = "fill"
        elif kind == "period" and after is not None and after.kind in ("from", "between"):
            kind = "days"
        elif kind == "and" and after is not None and after.kind == "these":
            kind = "stop"
        found.append(replace(token, kind=kind))
    return found


def _without_weekdays_of_dates(tokens: list[_Token]) -> list[_Token]:
    kept: list[_Token] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        # "Montag bis Freitag, der 24.12. …" ends a stretch of weekdays instead
        stretch = index > 1 and [part.kind for part in tokens[index - 2 : index]] == ["weekday", "to"]
        plural = re.search(r"(?:e|en|days)$", token.text, re.IGNORECASE)
        if token.kind == "weekday" and not stretch and not plural:
            after = index + 1
            if after < len(tokens) and tokens[after].kind == "comma":
                after += 1
            if after < len(tokens) and tokens[after].text.casefold() in ("den", "dem", "der"):
                after += 1
            if after < len(tokens) and tokens[after].kind == "date":
                index = after
                continue
        kept.append(token)
        index += 1
    return kept


def _with_dashes(sentence: str, tokens: list[_Token]) -> list[_Token]:
    joined = _DAYISH | {"weekday"}
    found: list[_Token] = []
    for index, token in enumerate(tokens):
        if token.kind != "dash":
            found.append(token)
            continue
        between = 0 < index < len(tokens) - 1
        if between and tokens[index - 1].kind in joined and tokens[index + 1].kind in joined:
            found.append(replace(token, kind="to"))
        elif token.start == 0 or sentence[token.start - 1] == " ":
            found.append(replace(token, kind="comma"))
    return found


# --------------------------------------------------------------------------------------------------
# The days a clause names
# --------------------------------------------------------------------------------------------------


def _day_at(tokens: Sequence[_Token], index: int) -> _Day | None:
    """The day of the calendar at ``index``: a date, a day by name — or a day's number that shares the month (and the
    year) of the date its list ends with ("24. und 31. Dezember", "vom 24. bis 26.12.2026") or, in English, began with
    ("December 24 and 31")."""
    token = tokens[index]
    if token.day is not None:
        return _Day(token.day.month, token.day.day, token.day.year)
    if token.kind in _NAMED:
        return _Day(*_NAMED[token.kind], None)
    listed = {"number", "and", "comma", "to", *_NAMED}
    for steps in (range(index + 1, len(tokens)), range(index - 1, -1, -1)):
        for other in steps:
            found = tokens[other].day
            if found is not None:
                return _Day(found.month, int(re.match(r"\d+", token.text)[0]), found.year)  # type: ignore[index]
            if tokens[other].kind not in listed:
                break
    return None


def _span(first: _Day | None, last: _Day | None) -> DaySpan | None:
    """The days from ``first`` to ``last``: every year when neither has one; a missing year is the one that puts
    them right after each other. ``None`` when a day can't be read, isn't one, or the end lies before the start."""
    if first is None or last is None:
        return None
    turns = first[:2] > last[:2]
    if first.year is None and last.year is None:
        years = (2023, 2024) if turns else (2024, 2024)  # any years, the second a leap year (29 February)
    elif first.year is None:
        years = ((last.year or 0) - turns, last.year or 0)
    else:
        years = (first.year, first.year + turns if last.year is None else last.year)
    try:
        start, end = date(years[0], first.month, first.day), date(years[1], last.month, last.day)
    except ValueError:
        return None
    return DaySpan(start, end, first.year is None and last.year is None) if start <= end else None


def _days(tokens: Iterable[_Token]) -> _Days:
    """The days a clause's words name. Weekdays other than Saturday, an open stretch ("ab dem 24.12.", "bis
    06.01."), "zwischen" two days (are they left out too?) and a closure without its days can't be read."""
    named = _ITEMS | {"to", "and", "comma", "from", "between", "vague", "unit", "including"}
    seq = [token for token in tokens if token.kind in named]
    left_out: list[LeftOut] = []
    saturday = unread = False
    index = 0
    while index < len(seq):
        kind = seq[index].kind
        after = seq[index + 1].kind if index + 1 < len(seq) else ""
        end = index + 1
        if kind == "number" and after == "unit":  # "in der Frist von 5 Arbeitstagen"
            index += 2
            continue
        if kind in _DAYISH:
            stretch = after == "to" or (after == "and" and index > 0 and seq[index - 1].kind == "between")
            if stretch:
                unread = unread or after == "and"
                end = index + 2
                while end < len(seq) and seq[end].kind in ("including", "from"):
                    end += 1
            if kind == "moving":
                left_out.append(MovingDay(seq[index].value))
                unread = unread or stretch
            else:
                last = end if stretch else index
                span = (
                    _span(_day_at(seq, index), _day_at(seq, last))
                    if last < len(seq) and seq[last].kind in _DAYISH - {"moving"}
                    else None
                )
                left_out += [span] if span is not None else []
                unread = unread or span is None
                end = last + 1
        elif kind == "weekday":
            saturday = saturday or seq[index].value == _SATURDAY
            unread = unread or seq[index].value != _SATURDAY
            end += after == "to" and index + 2 < len(seq) and seq[index + 2].kind == "sunday"
        elif kind == "weekend":
            saturday = True
        elif kind == "closure":
            before = seq[index - 1].kind if index else ""
            named_by = seq[index + 2].kind if after == "comma" and index + 2 < len(seq) else after
            unread = unread or not (named_by in _DAYISH | {"from"} or before in _DAYISH)
        elif kind in ("to", "vague"):
            unread = True
        index = end
    return _Days(tuple(dict.fromkeys(left_out)), saturday, unread)


# --------------------------------------------------------------------------------------------------
# What a clause says
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Clause:
    """The words between two commas. ``excepts``: what follows an "ausgenommen", "außer", "ohne" in it, or — when
    nothing does — what stands before it ("der 24. und der 31. Dezember ausgenommen"); ``at`` is where that word
    stands."""

    tokens: tuple[_Token, ...]
    excepts: bool = False
    at: int = 0
    relative: bool = False
    #: the brackets right after a period: "5 Arbeitstagen (Montag bis Freitag)" — no opening hours
    of_unit: bool = False

    def has(self, *kinds: str) -> bool:
        return any(token.kind in kinds for token in self.tokens)

    @property
    def lists(self) -> bool:
        """Whether it is only a list of days, a part of the clause beside it."""
        return not self.relative and self.has(*_ITEMS) and all(token.kind in _LIST for token in self.tokens)

    @property
    def weekdays(self) -> bool:
        """Whether it names a stretch of weekdays: "Montag bis Freitag"."""
        kinds = [token.kind for token in self.tokens]
        return any(pair == ("weekday", "to") for pair in itertools.pairwise(kinds))

    @property
    def opening_hours(self) -> bool:
        """Whether it says what happens *on* working days, not which they are: "An Werktagen: Montag bis Freitag"."""
        pairs = itertools.pairwise(self.tokens)
        return any(a.text.casefold() in ("an", "am", "on", "at") and b.kind == "unit" for a, b in pairs)

    @property
    def core(self) -> list[_Token]:
        """Its words without articles, "Tage" and the like."""
        return [token for token in self.tokens if token.kind not in ("fill", "days")]


@lru_cache(maxsize=4)
def _clauses(sentence: str) -> tuple[tuple[_Clause, ...], ...]:
    """The clauses of a sentence, in groups a semicolon, a conjunction ("wobei", "dass") or brackets end. Brackets with
    nothing but days are read where they stand ("Heiligabend (24.12.)"), unless they follow a kind of working day."""
    groups: list[tuple[list[_Token], bool]] = [([], False)]
    tokens = _tokens(sentence)
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.kind == "open":
            close = next((at for at in range(index, len(tokens)) if tokens[at].kind == "close"), len(tokens))
            inner = tokens[index + 1 : close]
            of_unit = tokens[index - 1].kind == "unit" if index else False
            of_unit = of_unit and _right_after_period(sentence, token.start)
            if not of_unit and all(part.kind in _LIST | {"comma"} for part in inner):
                groups[-1][0].extend(inner)
                index = close + 1
                continue
            groups.append(([], of_unit))
        elif token.kind in ("stop", "clause", "close"):
            groups.append(([], False))
        else:
            groups[-1][0].append(token)
        index += 1
    return tuple(tuple(found) for group, of_unit in groups if (found := _split(sentence, group, of_unit)))


def _split(sentence: str, tokens: list[_Token], of_unit: bool) -> list[_Clause]:
    """A group's clauses: at its commas, and before an "außer" that days follow ("Montag bis Freitag mit Ausnahme des
    24. Dezember")."""
    found: list[_Clause] = []
    parts: list[list[_Token]] = [[]]
    for index, token in enumerate(tokens):
        if token.kind == "comma":
            parts.append([])
            continue
        kind = token.kind
        if kind == "colon":  # "Arbeitstage: Montag bis Freitag" defines them, "Hinweis: …" says nothing
            kind = "be" if index and tokens[index - 1].kind == "unit" else "fill"
        parts[-1].append(replace(token, kind=kind))
    for part in _with_verbs(parts):
        cut = next((at for at, token in enumerate(part) if token.kind == "except"), None)
        relative = bool(_RELATIVE.match(sentence, part[0].start))
        if cut is None:
            found.append(_Clause(tuple(part), relative=relative, of_unit=of_unit))
            continue
        before, after = part[:cut], part[cut + 1 :]
        if any(token.kind in _ITEMS for token in after):
            if before:
                found.append(_Clause(tuple(before), relative=relative, of_unit=of_unit))
            found.append(_Clause(tuple(after), True, part[cut].start, of_unit=of_unit))
        else:
            found.append(_Clause(tuple([*before, *after]), True, part[0].start, relative, of_unit))
    return found


def _with_verbs(parts: list[list[_Token]]) -> list[list[_Token]]:
    """The parts between commas, with a list's own commas undone where its verb stands before its first day and the
    rest of it behind the last ("Dabei bleiben der 23., 24. und 31. Dezember unberücksichtigt")."""
    joined: list[list[_Token]] = []
    for part in filter(None, parts):
        last = joined[-1] if joined else []
        ahead, behind = _Clause(tuple(last)), _Clause(tuple(part))
        if (
            ahead.has("be", "stays", "counts", "holds")
            and not ahead.has("except")
            and ahead.core[-1].kind in _ITEMS
            and behind.core
            and behind.core[0].kind in _ITEMS
            and _says(ahead, None) is None
        ):
            last.append(_Token("comma", ",", part[0].start, part[0].start))
            last.extend(part)
        else:
            joined.append(part)
    return joined


def _says(clause: _Clause, before: _Clause | None) -> Literal["left out", "counted"] | None:
    """Whether a clause says of its days that they are not counted, or that they are — else ``None``. "Als" or "zu"
    must name the kind of working day or the period: what doesn't count as a holiday or a day of leave is none of
    the period's days. "…, Sonn- und Feiertage nicht" borrows its verb from the clause ``before``."""
    core = clause.core
    kinds = [token.kind for token in core]
    after = [*kinds[1:], "end"]
    for kind, following in zip(kinds, after, strict=False):
        if kind == "as" and following not in ("unit", "period"):
            return None
        if kind == "into" and following not in ("unit", "period", "end"):
            return None
    verbs = {"counts", "counted", "holds", "be", "stays"} & set(kinds)
    if "not" in kinds:
        at = kinds.index("not")
        rest = [*kinds[at + 1 :], "end", "end"]
        named = "unit" in kinds
        counts = "counts" in kinds and (
            rest[0] in ("counts", "along", "end", "as", "into", "period") or rest[0] in _ITEMS
        )
        counted = rest[0] == "counted" or (rest[0] == "period" and rest[1] == "counted")
        # "nicht als Arbeitstage", "are not working days" — never "das gilt nicht für Arbeitstage vom …"
        as_unit = named and (rest[0] == "as" or (rest[0] == "unit" and "be" in verbs))
        held = named and "as" in kinds and "holds" in kinds and rest[0] in ("holds", "end")
        borrowed = (
            not verbs
            and before is not None
            and before.has("counts", "counted", "holds", "be")
            and not before.has("unknown", "not")
            and before.has("weekday", "weekend", "unit")
        ) or (  # "…, auch nicht der 24. Dezember"
            before is not None
            and _says(before, None) == "left out"
            and all(token.kind in _LIST or token.kind == "not" for token in clause.tokens)
        )
        return "left out" if counts or counted or as_unit or held or borrowed else None
    if "no" in kinds:
        return "left out" if after[kinds.index("no")] == "unit" and verbs else None
    if "neither" in kinds:
        return "left out" if {"counts", "counted", "holds"} & verbs else None
    if "out" in kinds:
        return "left out" if {"stays", "be"} & verbs else None
    weekdays = "weekday" in kinds or "weekend" in kinds
    defines = "unit" in kinds and bool(verbs)
    counts = "counted" in kinds or ("counts" in kinds and ("along" in kinds or "to" in kinds))
    if weekdays and (defines or counts or (clause.of_unit and clause.lists)):
        return "counted" if not clause.opening_hours else None
    return None


def _defines_unit(clause: _Clause) -> bool:
    """Whether a clause says what the letter's working days are ("Arbeitstage sind Montag bis Freitag", "Als Werktage
    gelten alle Tage")."""
    if clause.of_unit and clause.lists:
        return True
    return (
        clause.has("unit")
        and clause.has("be", "holds", "counts", "counted")
        and not clause.has("unknown", "not")
    )


def _saturdays_counted(tokens: Iterable[_Token]) -> tuple[bool | None, bool]:
    """Whether Saturday counts by a clause that says which weekdays do, and whether it can't be read: Monday to Friday
    or to Saturday, or Saturday by name — never fewer days."""
    days = [token for token in tokens if token.kind in ("weekday", "to", "sunday", "weekend")]
    kinds = [token.kind for token in days]
    if kinds == ["weekday", "to", "weekday"] and days[0].value == 0 and days[2].value >= _SATURDAY - 1:
        return days[2].value == _SATURDAY, False
    if "to" not in kinds and all(token.kind != "weekday" or token.value == _SATURDAY for token in days):
        return True, False
    return None, True


# --------------------------------------------------------------------------------------------------
# Definitions
# --------------------------------------------------------------------------------------------------


def _kind_of_day(text: str) -> str:
    """The kind of working day a letter names: "Bankarbeitstag", "Arbeitstag" and "Werktag" are three."""
    word = text.casefold()
    return "bank" if word.startswith("bank") else "werktag" if word.startswith("werk") else "arbeitstag"


def _names(tokens: Iterable[_Token]) -> str | None:
    tokens = list(tokens)
    unit = next((token for token in tokens if token.kind == "unit"), None)
    if unit is not None:
        return _kind_of_day(unit.text)
    return "period" if any(token.kind == "period" for token in tokens) else None


def _shown(sentence: str, tokens: Sequence[_Token], start: int | None = None) -> str:
    """The letter's words from the first to the last of ``tokens``, cut to a readable length."""
    first = min(token.start for token in tokens) if start is None else start
    text = sentence[first : max(token.end for token in tokens)].strip(" .,;(")
    return text if len(text) <= _SHOWN else text[: _SHOWN - 1].rstrip() + "…"


def _listed(clauses: Sequence[_Clause], at: int, step: int) -> tuple[list[_Token], bool]:
    """The days a clause's list goes on with beside it, before (``step`` -1) or after it, and whether the list runs into
    words that are no list ("Lieferzeit: Samstage, Sonntage und der 24.12. …")."""
    found: list[_Token] = []
    index = at + step
    while 0 <= index < len(clauses):
        clause = clauses[index]
        if clause.relative:
            index += step
            continue
        if clause.weekdays:  # "Montag bis Freitag, der 24. Dezember nicht mitgerechnet": the days that count
            return found, False
        if not clause.lists or clause.excepts:
            edge = clause.core[-1 if step < 0 else 0].kind if clause.core else ""
            runs_on = edge in _ITEMS and not clause.has("not", "counted", "counts", "holds")
            return found, runs_on and clause.has("unknown")
        comma = _Token("comma", ",", clause.tokens[0].start, clause.tokens[0].start)
        found = [*clause.tokens, comma, *found] if step < 0 else [*found, comma, *clause.tokens]
        index += step
    return found, False


def _with_list(clauses: Sequence[_Clause], at: int) -> tuple[list[_Token], bool]:
    """A clause's words with the rest of the list of days it begins or ends with."""
    clause = clauses[at]
    core = clause.core
    if not core:
        return list(clause.tokens), False
    before: list[_Token] = []
    after: list[_Token] = []
    broken_before = broken_after = False
    behind = clause.excepts and clause.at < clause.tokens[0].start  # "außer …": its days follow
    if not behind and (core[0].kind in _ITEMS or not clause.has(*_ITEMS)):
        before, broken_before = _listed(clauses, at, -1)
    goes_on = at + 1 < len(clauses) and _GOES_ON.match(clauses[at + 1].tokens[0].text) is not None
    if core[-1].kind in _ITEMS or goes_on or not (before or clause.has(*_ITEMS)):
        after, broken_after = _listed(clauses, at, 1)
    return [*before, *clause.tokens, *after], broken_before or broken_after


def _closure_days(sentence: str, clauses: Iterable[_Clause]) -> tuple[_Days, int] | None:
    """The days a place is closed by the last clause that says so with its days ("Unser Haus ist vom 24.12. bis 01.01.
    geschlossen") and where that clause starts, ``None`` when none does: one day, list or stretch — with a second one,
    or after a word such as "ab", it can't be told which are meant."""
    for clause in reversed(list(clauses)):
        text = sentence[clause.tokens[0].start : clause.tokens[-1].end]
        if not clause.has("date") or not (_CLOSED.search(text) or clause.has("closure")):
            continue
        runs: list[list[_Token]] = [[]]
        before = "start"
        opened = True
        for token in clause.tokens:
            if token.kind in _DAYISH | {"from", "to", "and", "between", "including", "fill", "into"}:
                if not any(part.kind in _DAYISH for part in runs[-1]) and token.kind in _DAYISH:
                    opened = opened and before != "unknown"
                runs[-1].append(token)
            else:
                runs.append([])
            before = token.kind if token.kind != "fill" else before
        dated = [run for run in runs if any(token.kind == "date" for token in run)]
        found = _days(dated[-1])
        unread = found.unread or len(dated) > 1 or not opened
        return replace(found, unread=unread), clause.tokens[0].start
    return None


def _definitions(sentence: str, before: str) -> list[_Found]:
    """What one sentence says about the days a period counts; ``before`` is the sentence it follows."""
    if len(sentence) > _LONGEST_SENTENCE:
        return []
    groups = _clauses(sentence)
    found: list[_Found] = []
    passed: list[_Clause] = []
    for clauses in groups:
        for at, clause in enumerate(clauses):
            if clause.excepts:
                found += _exception(sentence, before, [*passed, *clauses[:at]], clauses, at)
            elif (says := _says(clause, clauses[at - 1] if at else None)) == "left out":
                found += _not_counted(sentence, before, [*passed, *clauses[:at]], clauses, at)
            elif says == "counted" and not clause.has("unknown", "condition"):
                counted, unread = _saturdays_counted(clause.tokens)
                words = _shown(sentence, clause.tokens)
                found.append(_Found(words, (), counted, unread, _names(clause.tokens) or _of_unit(clause)))
        passed += clauses
    return found


def _of_unit(clause: _Clause) -> str | None:
    return "period" if clause.of_unit else None


def _not_counted(
    sentence: str, before: str, passed: list[_Clause], clauses: Sequence[_Clause], at: int
) -> list[_Found]:
    """A clause that says days are not counted (:func:`_says`): the days it names, with the list it belongs to, or the
    closure it points back to."""
    clause = clauses[at]
    tokens, broken = _with_list(clauses, at)
    names = _names(clause.tokens)
    unknown = [token for token in tokens if token.kind == "unknown"]
    if unknown or broken:
        # something else that isn't counted — a noun code doesn't know — unless it is about working days or the period
        nouns = broken or any(token.text[:1].isupper() for token in unknown)
        german = any(token.text.casefold() == "nicht" for token in clause.tokens)
        if names is None and (nouns or not german):
            return []
    days = _days(tokens)
    words, back = _shown(sentence, tokens), False
    if not any(token.kind in _ITEMS - {"closure"} for token in tokens):
        after = clauses[at + 1 : at + 2]
        source = _closure_days(sentence, after if after and after[0].relative else [])
        source = source or _closure_days(sentence, passed)
        if source is not None:
            words = _shown(sentence, tokens, min(source[1], tokens[0].start))
        elif clause.has("these", "closure") and before and len(before) <= _LONGEST_SENTENCE:
            source = _closure_days(before, [part for group in _clauses(before) for part in group])
            back = source is not None or bool(clause.has("these") and _CLOSED.search(before))
            if source is not None:
                words = _cut(f"{before[source[1] :]} {words}")
        if source is not None:
            days = source[0]
        elif back or (_CLOSED.search(sentence) and clause.has("these", "days")):
            days = _Days(unread=True)  # days the letter doesn't name
    condition = any(part.has("condition") for part in clauses)
    excepted = any(part.excepts for part in clauses[at + 1 :])
    unread = days.unread or bool(unknown) or broken or condition or excepted
    if not days.any:
        return []
    return [_Found(words, days.left_out, False if days.saturday else None, unread, names, back)]


def _cut(text: str) -> str:
    return text if len(text) <= _SHOWN else text[: _SHOWN - 1].rstrip() + "…"


def _exception(
    sentence: str, before: str, passed: list[_Clause], clauses: Sequence[_Clause], at: int
) -> list[_Found]:
    """An "ausgenommen", "außer" or "ohne": it leaves its days out of a period only right after one, in a definition of
    the letter's working days, or by naming either. After a definition of what is *not* counted it is read as not
    understood ("Samstage zählen nicht mit, außer am …")."""
    clause = clauses[at]
    tokens, broken = _with_list(clauses, at)
    days = _days(tokens)
    if not (days.left_out or days.saturday or clause.has("closure", "vague")):
        return []  # only Sundays and holidays, or no day at all ("ohne weitere Mahnung")
    unknown = broken or any(token.kind == "unknown" for token in tokens)
    names = _names(clause.tokens)
    counts = clause.has("counts", "counted") and not clause.has("not")
    defining = _defining(passed)
    start = clause.at
    if defining is not None:
        names = names or _names(defining.tokens) or _of_unit(defining)
        start = min(start, defining.tokens[0].start)
    elif not _right_after_period(sentence, clause.at):
        if any(part.has("unknown") for part in passed) or (unknown and names is None):
            return []  # an exception to something else: "erreichbar täglich außer …"
        if names is None and not counts:
            earlier = [part for group in _clauses(before) for part in group] if before else []
            defining = _defining(earlier)
            if defining is not None:
                names = _names(defining.tokens)
            elif _periods([before]):
                # "Ausgenommen sind der 24. und der 31. Dezember." after a sentence with a period: of what?
                days = replace(days, unread=True)
            else:
                return []
    negated = clause.has("not") or any(_says(part, None) == "left out" for part in passed)
    unread = days.unread or unknown or negated or any(part.has("condition") for part in clauses)
    start = min(start, *(token.start for token in tokens))
    words = _shown(sentence, tokens, start)
    return [_Found(words, days.left_out, False if days.saturday else None, unread, names)]


def _defining(clauses: Sequence[_Clause]) -> _Clause | None:
    """The definition of working days (:func:`_defines_unit`) an exception right behind ``clauses`` belongs to: only
    lists of days, relative clauses and other exceptions stand between them."""
    for clause in reversed(clauses):
        if _defines_unit(clause):
            return clause
        if clause.core and not (clause.lists or clause.relative or clause.excepts):
            return None
    return None


def _right_after_period(sentence: str, at: int) -> bool:
    """Whether a period in working days stands right before ``at`` (:data:`_FROM_WHEN`)."""
    units = [match for match in _ANY_UNIT.finditer(sentence, 0, at)]
    if not units or not _FROM_WHEN.fullmatch(sentence, units[-1].end(), at):
        return False
    words = re.findall(r"[^\W_]+", sentence[: units[-1].start()].casefold())[-3:]
    # "an" is a number word in English only: "an allen Werktagen außer samstags" is no period
    return any(word.isdecimal() or (word in _NUMBER_WORDS and word not in ("a", "an")) for word in words)


# --------------------------------------------------------------------------------------------------
# The periods they are about
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Stated:
    """A period in working days and the sentence that states it."""

    amount: int
    unit: PeriodUnit
    page: int
    at: int
    words: str
    kinds: frozenset[str]

    @property
    def length(self) -> tuple[int, PeriodUnit]:
        return self.amount, self.unit


def _without_dates(sentence: str) -> str:
    """A sentence without its dates: "der 24.12. ist kein Arbeitstag" states no period of twelve."""
    kept: list[str] = []
    at = 0
    for start, end, _ in date_spans(sentence):
        kept.append(sentence[at:start])
        at = end
    return " … ".join([*kept, sentence[at:]])


def _periods(sentences: Sequence[str], page: int = 0) -> list[_Stated]:
    """The periods in working days the sentences state (:func:`~ordnung.ingest.verify.parse_periods`)."""
    found: list[_Stated] = []
    for at, sentence in enumerate(sentences):
        units = _ANY_UNIT.findall(sentence)
        if not units:
            continue
        text = _without_dates(sentence)
        text = _BUSINESS_DAY.sub(lambda unit: "business" if unit.group().isascii() else "arbeitstag", text)
        kinds = frozenset(map(_kind_of_day, units))
        found += [
            _Stated(amount, unit, page, at, plain_words(sentence), kinds)
            for amount, unit in dict.fromkeys(parse_periods(text))
            if unit in ("business_days", "werktage")
        ]
        if len(found) > _MOST:
            return []
    return found


def _about(found: _Found, at: int, period: _Stated) -> bool | None:
    """Whether a definition in the sentence ``at`` stands beside a period (``True``), only elsewhere in the letter
    (``False``: a reason to check) or is not about it (``None``). Beside: in its sentence or the next one — the
    sentence of the closure it points back to is its own —, or naming the period or its kind of day also in the one
    before or the second after. A definition of another kind of day is no more than a reason to check."""
    first = at - found.back
    distance = 0 if first <= period.at <= at else first - period.at if period.at < first else at - period.at
    named = found.names == "period" or found.names in period.kinds
    if found.names is None or named:
        if distance in (0, 1) or (named and distance in (-1, 2)):
            return True
        return False if found.names in period.kinds or abs(distance) <= _NEARBY else None
    return False if abs(distance) <= _NEARBY else None


def day_definitions(pages: Sequence[PageInput]) -> tuple[DayDefinition, ...]:
    """What the letter's visible text says about the days its periods in working days count, each with the periods it
    may be about (:func:`_about`) and the others of the same length — nothing for a letter without such a period."""
    texts = [text for page in pages if _ANY_UNIT.search(text := _text(page))]
    letter = [_sentences(text) for text in texts]
    periods = [period for page, sentences in enumerate(letter) for period in _periods(sentences, page)]
    stated = Counter(period.length for period in periods)
    if len(periods) > _MOST:
        return ()
    said = (
        (page, at, definition)
        for page, sentences in enumerate(letter)
        for at, sentence in enumerate(sentences if periods else ())
        for definition in _definitions(sentence, sentences[at - 1] if at else "")
    )
    found: list[DayDefinition] = []
    for page, at, definition in itertools.islice(said, _MOST):
        about = {
            period: _about(definition, at, period) if period.page == page else None for period in periods
        }
        lengths = {period.length for period, beside in about.items() if beside is not None}
        defined = tuple(
            DefinedPeriod(*period.length, period.words, beside, stated[period.length] == 1)
            for period, beside in about.items()
            if period.length in lengths
        )
        if defined:
            found.append(
                DayDefinition(
                    definition.words, defined, definition.left_out, definition.saturdays, definition.unread
                )
            )
    return tuple(dict.fromkeys(found))
