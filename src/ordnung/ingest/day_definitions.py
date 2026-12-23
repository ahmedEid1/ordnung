"""What a letter says about the days its own period in working days counts, found by code in its text.

"Binnen 7 Arbeitstagen" counts Monday to Friday without public holidays, "binnen 7 Werktagen" Monday to Saturday
(:mod:`ordnung.rules.calendar_de`). A few letters leave out more — a bank 24 and 31 December, a nursery its Christmas
closure — or Saturday, and the engine then counts their way (:mod:`ordnung.rules.own_days`). That date is later, so this
module knows a handful of plain statements (:data:`_STATEMENTS`, :data:`_LISTS`) and guesses at nothing else:

* days not counted: "Dabei zählen der 24. und der 31. Dezember nicht mit", "Heiligabend gilt nicht als Arbeitstag";
* which weekdays count: "Als Werktage gelten Montag bis Freitag", "Samstage zählen mit", also with an exception;
* right behind the period, in brackets or up to the end of its sentence, also a bare list: "(ohne den 24. und
  31. Dezember)", ", ausgenommen Heiligabend", "(Montag bis Freitag)".

A statement moves the date only when it fills its whole sentence, bracket or clause, stands in the period's own sentence
behind it or is the very next one of its paragraph, no other period in working days stands as near, and nothing after it
takes it back (:data:`_TAKES_BACK`). Anything else near a period that speaks both of days and of not counting them
(:func:`_doubtful`) is a doubt: the earlier date stays, and the to-do asks to check. A mere closure, opening hours, what
a bill leaves out and the normal working days are neither.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from datetime import date
from typing import NamedTuple

from ordnung.ingest.stated_days import _text
from ordnung.ingest.verify import _NUMBER_WORDS, PageInput
from ordnung.ingest.written_dates import date_spans
from ordnung.models import PeriodUnit
from ordnung.rules.own_days import DayDefinition, DaySpan, Doubt, plain_words

#: The most periods in working days a letter is read for (none states more); how much of a sentence is read, and shown.
_MOST, _READ, _SHOWN = 60, 1000, 200
#: How many sentences away what is said of days may still mean a period, when it doesn't name its kind of day.
_NEARBY = 2


def _re(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# A sentence is read on one line, its words parted by single spaces, its days written alike (_marked: "<24.12.>").
#: A working day by any name a letter gives it: German in one word, English in two.
_UNIT = (
    r"(?:(?:bank)?(?:arbeits|geschäfts)tag(?:e[ns]?)?|werktag(?:e[ns]?)?"
    r"|(?:bank(?:ing)? )?(?:working|business)[ -]days?|banking days?)\b"
)
_ANY_UNIT = _re(rf"\b{_UNIT}")
#: A period in working days: "7 Arbeitstagen", "zehn (10) volle Werktage", "am 7. Arbeitstag".
_PERIOD = _re(
    rf"(?<![\w.,])(?P<number>\d{{1,3}}|{'|'.join(sorted(_NUMBER_WORDS.keys() - {'ein', 'a', 'an'}))})\.?(?: \(\w+\))?"
    rf"(?: (?!kein)(?-i:[a-zäöüß]+))? (?P<unit>{_UNIT})"
)

_SATURDAYS = "(?:samstage?n?|sonnabende?n?|wochenenden?|saturdays?|weekends?)"
_NEVER = (
    r"(?:(?:sonn(?:tagen? |- ?)(?:und|u\.) )?(?:(?:gesetzlich|bundesweit|bundeseinheitlich)e[nr]? |(?:public|bank) )?"
    "(?:feiertage?n?|holidays?)|sonntage?n?|sundays?)"
)
_CLOSURE = (
    "(?:(?:weihnachts|betriebs|winter|sommer)?schlie(?:ß|ss)(?:ung|zeit|tagen?)"
    "|(?:weihnachts|betriebs|winter|sommer)(?:ferien|ruhe|pause))"
)
#: "die Tage vom … bis …", "unsere Betriebsferien vom …", "die Tage unserer Schließung vom …".
_STRETCH = (
    rf"(?:unsere[rn]? |our )?(?:tage|zeit|days|{_CLOSURE})(?: unserer {_CLOSURE})? (?:vom|von|from) <[\d.]+>"
    r" ?(?:-|bis|to|through)(?: zum)? ?(?:einschließlich )?(?:de[nm] )?<[\d.]+>"
)
_AND = r"(?:, ?(?:und |sowie |and )?| (?:und|u\.|sowie|and) )"
_DAY = rf"(?:(?:der|den|dem|des|die|das|the) )?(?:{_STRETCH}|<[\d.]+>|{_SATURDAYS}|{_NEVER})"
_DAYS = rf"{_DAY}(?:{_AND}{_DAY})*"
_NAMED_DAYS = {
    "<24.12.>": _re(r"\b(?:heilig(?:abend|en abend)|christmas eve)\b"),
    "<31.12.>": _re(r"\b(?:silvester|new year's eve)\b"),
    "<1.1.>": _re(r"\b(?:neujahr|new year's day)\b"),
}
#: "24." before "31. Dezember", and "Heiligabend (24.12.)".
_BARE = _re(
    rf"(?<![<.\w])(\d{{1,2}})(?:\.|st|nd|rd|th)?(?={_AND}(?:\w+ )?<|(?: ?-| bis| to| noch) ?(?:\w+ )?<)(?=[^<]*<\d+(\.\d+\.\d*)>)"
)
_BARE_AFTER = re.compile(r"(<\d+(\.\d+\.\d*)> and )(\d{1,2})(?![\w.])")
_TWICE = re.compile(r"<(\d+\.\d+\.)(\d*)> \(<\1(\d*)>\)")
#: One day, or two with "bis" between them.
_SPAN = _re(r"<([\d.]+)>(?:[^<]{0,40}?(?:\b(?:bis|to|until|till|through|und dem)\b|-)[^<]{0,20}<([\d.]+)>)?")

#: How a letter says that days don't count: its verb, and what goes with it.
_NOT_COUNTED = (
    ("zählen|zählt", f"nicht(?: mit| als {_UNIT})?"),
    ("werden|wird", "nicht (?:mit ?)?gezählt|nicht mit ?gerechnet"),
    ("bleiben|bleibt", "außer betracht|außen vor"),
    ("gelten|gilt", f"nicht als {_UNIT}"),
    ("sind|ist", f"keine? {_UNIT}"),
    ("do|does", f"not count(?: as {_UNIT})?"),
    ("are|is", f"not (?:counted|{_UNIT})"),
)
_FOR_THE_PERIOD = "bei der (?:berechnung der frist|fristberechnung)"
_HERE = f"(?:dabei|hierbei|{_FOR_THE_PERIOD})"
_EXCEPT = "(?:ohne|außer|ausgenommen(?: sind| ist)?|mit ausnahme(?: von)?|nicht aber|except(?: for)?|excluding|not counting)"
_BUT = (
    f"(?:,? {_EXCEPT} (?P<but>{_DAYS})|, (?P<not>{_DAYS}) (?:ausgenommen|(?:zählen |werden )?nicht(?: mit)?"
    "(?: ?ge(?:zählt|rechnet))?))?"
)
_WEEK = (
    r"(?:(?:jede[rn]?|alle|die) (?:wochen)?tage? )?(?:von )?(?:montage?|mo\.?|monday)(?: ?- ?| bis | to )"
    r"(?:einschließlich )?(?:(?P<friday>freitage?|fr\.?|friday)|(?P<saturday>samstage?|sonnabend|sa\.?|saturday))"
)
_COUNTED = (
    rf"(?:als {_UNIT} (?:gelten|gilt|zählen|zählt|rechnen wir)|{_UNIT}(?: ?:| sind| ist| are)"
    "|(?:mit ?)?ge(?:zählt|rechnet) (?:werden|wird))(?: dabei| hierbei| für uns)?(?: nur)?"
)
_STATEMENTS = [
    _re(pattern)
    for pattern in (
        *(f"{_HERE} (?:{verb}) (?P<days>{_DAYS}) (?:{said})" for verb, said in _NOT_COUNTED),
        *(f"(?P<days>{_DAYS}) (?:{verb})(?: {_HERE})? (?:{said})" for verb, said in _NOT_COUNTED),
        *(f"(?:{said}) (?:{verb})(?: {_HERE})? (?P<days>{_DAYS})" for verb, said in _NOT_COUNTED),
        f"{_FOR_THE_PERIOD} (?:bleiben|bleibt) (?P<days>{_DAYS}) unberücksichtigt",
        f"{_COUNTED} {_WEEK}{_BUT}",
        f"{_COUNTED} alle tage,? {_EXCEPT} (?P<days>{_DAYS})",
        "(?:der |die )?(?P<saturday>samstage?|sonnabende?|saturdays?) (?:zählen|zählt|gelten|gilt|counts?)"
        f"(?: {_HERE})? (?:mit|(?:als|as) {_UNIT}){_BUT}",
    )
]
#: A bare list says something only right behind the period.
_LISTS = [
    _re(f"{_WEEK}{_BUT}"),
    _re(f"{_EXCEPT} (?P<days>{_DAYS})"),
    _re(f"(?P<days>{_DAYS}) (?:nicht mit ?ge(?:zählt|rechnet)|ausgenommen|not counted)"),
]
#: "…, an denen wir geschlossen haben": why days don't count, not which.
_WHY = _re(r", an denen (?:wir|unsere? \w+) geschlossen (?:ist|sind|haben|hat|bleibt)(?:,|$)")
#: What stands right behind a period — a bracket, or a clause to the end of its sentence — or behind its semicolon.
_BEHIND = _re(rf" ?\((?P<bracket>[^()]*)\)|(?:[,;] | (?={_EXCEPT} ))(?P<clause>.+)$|[^,;:()]*; (?P<more>.+)$")
#: Words behind a statement that take it back or limit it, or speak of counting once more.
_TAKES_BACK = _re(
    r"\b(?:aber|jedoch|allerdings|dennoch|trotzdem|hingegen|dagegen|sondern|doch|nur|lediglich|ausnahm\w*|ausgenommen"
    r"|falsch|unrichtig|irrt\w+|früher|bisher|überholt|gestrichen|unwirksam|ungültig|but|however|only|except\w*|exempt"
    r"|still|wrong|incorrect|(?:mit)?zähl(?:en|t)|\w*ge(?:zählt|rechnet)|count(?:s|ed)?)\b"
    r"|\b(?:das|dies|this|that) (?:ist|war|is|was)\b"
    r"|\b(?:das|dies\w?|davon|hiervon|this|that|these)(?: \w+){0,3} (?:gilt|gelten|galt|betrifft|entf\w+|trifft|stimmt|unberührt|appl\w+)\b"
    r"|\b(?:gilt|gelten|betrifft|trifft|stimmt)(?: \w+)? (?:das|dies)\b"
)

#: Any words for days that aren't counted …
_UNCOUNTED = _re(
    r"\bzähl(?:en|t|ten|te)\b.{0,200}?\bnicht\b(?! (?:nur|auf|zu|als \w*(?:feier|liefer|urlaubs|sonn)tage?)\b)"
    r"|\bnicht (?:(?!und\b|nur\b)\w+ ){0,3}?(?:\w* ?ge(?:zählt|rechnet)|(?:mit)?zähl(?:en|t)"
    rf"|als {_UNIT})\b|\bweder\b.{{0,200}}?\bzähl(?:en|t)\b|\brechnen wir\b.{{0,200}}?\bnicht\b"
    rf"|\b(?:sind|ist) (?:\w+ ){{0,3}}?nicht mitzu(?:zählen|rechnen)\b|\bkeine?n? {_UNIT}|\bals {_UNIT} (?:gelten|gilt) nicht\b"
    r"|\b(?:tage|zeit(?:raum)?|frist)\b.{0,200}?\bnicht berücksichtigt\b(?! werden)|\bunberücksichtigt\b|\baußer betracht\b"
    rf"|\baußen vor\b|\b(?:not|never) (?:be |as )?(?:count(?:ed)?\b(?! on)|{_UNIT})|(?<!longer )\b(?:disregarded|excluded)\b"
    rf"|^\W*{_EXCEPT} .{{0,200}}?\bzähl(?:en|t)\b"
)
#: … or for working days, with an exception or other weekdays …
_AS_UNIT = rf"(?:\bals {_UNIT}|(?<!\ban )\b{_UNIT}(?: ?:| sind| ist| are| is)(?!\w))"
_TO_FRIDAY = r"\bmo(?:n(?:tage?|day))?\.? ?(?:-|bis|to) ?(?:einschließlich )?fr"
_DEFINED = _re(
    rf"(?:{_AS_UNIT}|\bfrist gilt\b).*?(?:\b{_EXCEPT}\b|\b(?:diens|donners)tag|\bmittwoch|{_TO_FRIDAY})"
    rf"|(?:ge(?:zählt|rechnet)|\bzählen(?! nicht nur))\b.*?{_TO_FRIDAY}"
)
#: … or an exception shortly behind a period that names days: no "ohne Abzug bis zum 24.12." …
_EXCEPTED_BEHIND = _re(
    rf"(?:^(?=ausgenommen|mit ausnahme)|(?: [^\W\d_]+){{0,7}}?(?:[ ,;(]+| ?\([^()]* )){_EXCEPT} (?!(?:\w+ )?(?:bis|zum|ab)\b)"
    rf"(?:[^ ,;<]+ ){{0,3}}?(?:<|sams|\w+tag)|(?: [^\W\d_]+){{0,7}}?[ ,;(]+{_DAYS} ausgenommen\b"
)
#: … or for Saturday, as a day that counts or not …
_SATURDAY = _re("samstag|sonnabend|wochenende|saturday|weekend")
_SATURDAY_COUNTS = _re(rf"\bzähl(?:en|t)\b|ge(?:zählt|rechnet)\b|\bcounts?\b|\bas {_UNIT}|{_AS_UNIT}")
_TO_SATURDAY = _re(
    rf"(?:bis|to|-) ?(?:einschließlich )?(?:{_SATURDAY.pattern}|sa\b)"
    rf"|(?:{_SATURDAY.pattern})\w*(?: (?!nicht|not\b)[^ ,;]+){{0,8}} (?:zählen|zählt|gelten|gilt|counts?) (?:mit|als|as)\b"
)
_NOT = _re(rf"\b(?:nicht|keine?(?! feiertag)|weder|not(?! (?:public )?holidays)|{_EXCEPT})\b")
#: … but not what "also auch" adds, nor what a bill, a leave account or people who are away don't count …
_COUNTS_TOO = _re(r"\b(?:also|somit|damit) auch\b")
_SOMETHING_ELSE = _re(
    r"\bnoch nicht\b|\bwurden?\b|\b(?:mit|auf) uns\b|\bzu den\b|\brechnung|\bals \w*(?:feier|liefer|urlaubs|sonn)tag"
    r"|(?:^\W*(?:für|bei)|\b(?:zählen|zählt|werden|wird) nicht (?:mit )?(?:für|auf))(?: d(?:ie|er|en|as|em))? "
    r"(?!d(?:ie|er|en|as|em)\b|\w*frist|berechnung (?!des)|uns\b|ihnen\b|[\d<])\w"
    r"|^[^,;(]*(?:zahlung(?!sfrist|sziel)|überweisung|abschl[aä]g|urlaub|fehl(?:zeit|stunde|tag)|lieferung|antr[aä]g|payment|leave\b)"
)
#: … unless it names working days as such.
_AS_WORKING_DAY = _re(rf"{_AS_UNIT}|\b(?:keine?|not) {_UNIT}")
#: Days no date says in full: "zwischen den Jahren", "unsere Brückentage", "der 31. November", "ab dem 24.12." …
_UNDATED = _re(
    r"\bzwischen den jahren\b|\bjahreswechsel\b|\bmittwoch|(?<![<.\d])\d{1,2}(?:\.(?!\d)|/\d)"
    rf"|\b(?!(?:mon|frei|sams|sonn|\w*feier|kalender|wochen|\w*schließ)tag)(?!{_UNIT})\w+tage?n?\b"
    r"|\b(?:ab|seit|since)(?: \w+)? <|^[^<]*\b(?:bis|until|till)(?: \w+)? <"
)
#: … and a closure or "these days", which a date may say, also in the sentence before.
_THESE = _re(rf"\bdiese (?:tage|zeit)\b|\bthese days\b|{_CLOSURE}")
_WORST_FIRST: tuple[Doubt, ...] = ("unread", "unclear", "elsewhere")


#: Where running text breaks: a blank line, another column of a laid-out line.
_BLOCKS = re.compile(r"\n[ \t]*\n|[ \t]{3,}")
_STOP = re.compile(r"[.!?][\"')]* (?=[\"']?[A-ZÄÖÜ\d]|(?<!\d\. )\([A-ZÄÖÜ])")
#: No sentence ends after a bare number ("24. Dezember"), a letter ("z. B.") or an abbreviation, but one does after a
#: date without a year ("bis 01.01. Danach …").
_NO_STOP = _re(
    r"(?:(?<!\d\.)(?<!\d\. )\b\d{1,2}|\b(?:[^\W\d_]|abs|art|bzw|ca|nr|dr|jan|feb|mrz|apr|jun|jul|aug|sept?|okt|oct|nov|dez"
    r"|dec|inkl|exkl|einschl|ggf|evtl|str|tel|zzgl))\. $"
)


class _Period(NamedTuple):
    """A period in working days: its length, the kind of day it counts (:func:`_kind`) and where it stands."""

    amount: int
    unit: PeriodUnit
    kind: str
    start: int
    end: int


class _Sentence(NamedTuple):
    text: str = ""
    paragraph: tuple[int, int] = (0, 0)
    periods: tuple[_Period, ...] = ()


def _sentences(page: int, text: str) -> Iterator[_Sentence]:
    """The sentences of a page, each on one line, with the paragraph they stand in."""
    for number, block in enumerate(_BLOCKS.split(text)):
        flat, start = " ".join(block.split()), 0
        for end in (*(stop.end() for stop in _STOP.finditer(flat)), len(flat)):
            if end < len(flat) and _NO_STOP.search(flat, max(0, end - 13), end):
                continue
            if sentence := flat[start:end].strip():
                yield _Sentence(sentence, (page, number), tuple(_periods(sentence)))
            start = end


def _periods(sentence: str) -> Iterator[_Period]:
    for match in _PERIOD.finditer(sentence):
        number, kind = match["number"].casefold(), _kind(match["unit"])
        amount = int(number) if number.isdecimal() else _NUMBER_WORDS[number]
        yield _Period(amount, "werktage" if kind == "werktag" else "business_days", kind, *match.span())


def _kind(word: str) -> str:
    """The kind of working day a word names. *Bankarbeitstage*, *Arbeitstage*, *Werktage* and *Geschäftstage* are four —
    the last is what a bank counts its own payments in (§ 675n Abs. 1 BGB)."""
    kinds = {"bank": "bank", "werk": "werktag", "gesch": "geschäftstag", "business": "geschäftstag"}
    return next((kind for start, kind in kinds.items() if word.casefold().startswith(start)), "arbeitstag")


class _Said(NamedTuple):
    """What a letter says of the days a period counts."""

    words: str
    left_out: tuple[DaySpan, ...]
    saturdays: bool | None
    doubt: Doubt | None = None

    @property
    def kind(self) -> str | None:
        """The kind of working day it names, other than as a period's."""
        unit = _ANY_UNIT.search(_PERIOD.sub("", self.words))
        return _kind(unit.group()) if unit else None


def _marked(text: str) -> str:
    """``text`` with its days written alike, "<24.12.2026>" or, of every year, "<24.12.>": dates, days by name, a bare
    number before a date ("24. und 31. Dezember"); a day given twice, "Heiligabend (24.12.)", once."""
    text = re.sub(r"(?<=\d\.) ?[/+] ?(?=\d)", " und ", text)
    for start, end, day in sorted(date_spans(text), key=lambda found: -found[0]):
        if not day.ambiguous:
            text = f"{text[:start]}<{day.day}.{day.month}.{day.year or ''}>{text[end:]}"
    for date_, name in _NAMED_DAYS.items():
        text = name.sub(date_, text)
    text = _BARE_AFTER.sub(r"\1<\3\2>", text)
    while (more := _BARE.sub(r"<\1\2>", text)) != text:
        text = more
    return _TWICE.sub(lambda day: f"<{day[1]}{day[2] or day[3]}>", text)


def _spans(marked: str) -> list[DaySpan | None]:
    """The days in a :func:`_marked` text, two with "bis" between them as a stretch (``None``: one that can't be)."""
    return [_span(match[1], match[2] or match[1]) for match in _SPAN.finditer(marked)]


def _span(first: str, last: str) -> DaySpan | None:
    """The days from ``first`` to ``last``: every year when neither has one; a missing year is the one that puts them
    right after each other. ``None`` for a day that isn't one, or an end before the start."""
    (day, month, year), (last_day, last_month, last_year) = (
        [int(number or 0) for number in one.split(".")] for one in (first, last)
    )
    turns = (month, day) > (last_month, last_day)
    end = last_year or (year + turns if year else 2024)  # a leap year has every day
    try:
        start, until = date(year or end - turns, month, day), date(end, last_month, last_day)
    except ValueError:
        return None
    return DaySpan(start, until, yearly=not year and not last_year) if start <= until else None


def _statement(text: str, *, behind: bool = False) -> _Said | None:
    """What ``text`` says when each of its parts between semicolons is a whole statement — or, right ``behind`` a
    period, a bare list —, else ``None``."""
    if len(text) > _READ:
        return None
    marked, saturdays = _marked(text).rstrip(" .!"), set[bool]()
    for part in marked.split(";"):
        whole = _WHY.sub("", part).strip()
        read = next(filter(None, (one.fullmatch(whole) for one in _STATEMENTS + _LISTS * behind)), None)
        if read is None:
            return None
        said = read.groupdict("")
        if said.get("saturday"):
            saturdays.add(True)
        if said.get("friday") or any(_SATURDAY.search(said.get(days, "")) for days in ("days", "but", "not")):
            saturdays.add(False)
    left_out = _spans(marked)
    if None in left_out or len(saturdays) > 1:
        return None
    return _Said(text, tuple(filter(None, left_out)), next(iter(saturdays), None))


def _doubtful(text: str, before: str = "", *, behind: bool = False) -> _Said | None:
    """A sentence — or, ``behind`` a period, the rest of its own — that speaks of days and of not counting them, in words
    that are no statement; "these days" may stand in the sentence ``before``."""
    marked = _COUNTS_TOO.split(_marked(text[:_READ]), maxsplit=1)[0]
    said = ";".join(part for part in marked.split(";") if _counts(part))
    if not said and behind and (_EXCEPTED_BEHIND.match(marked) or _statement(text, behind=True)):
        said = marked
    days, dated, unread = _spans(said), said, False
    if not days and _THESE.search(said):
        dated = marked if marked != said else _marked(before[:_READ])
        days = _spans(dated)
        unread = len(days) != 1
    unread = unread or None in days or bool(_UNDATED.search(dated))
    saturdays = _saturdays(said)
    if not days and not unread and saturdays is None:
        return None
    return _Said(text, tuple(filter(None, days)), saturdays, "unread" if unread else "unclear")


def _counts(text: str) -> bool:
    """Whether a clause speaks of days that aren't counted, of working days by an exception, or of Saturday as one."""
    speaks = _UNCOUNTED.search(text) or _DEFINED.search(text)
    if speaks or (_SATURDAY.search(text) and _SATURDAY_COUNTS.search(text)):
        return bool(_AS_WORKING_DAY.search(text)) or not _SOMETHING_ELSE.search(text)
    return False


def _saturdays(text: str) -> bool | None:
    """Whether Saturday counts in a clause that is a doubt, ``None`` when it doesn't speak of it."""
    if _TO_SATURDAY.search(text):
        return True
    if _SATURDAY.search(text):
        return not (_NOT.search(text) or _UNCOUNTED.search(text))
    return False if re.search(_TO_FRIDAY, text, re.IGNORECASE) else None


def _of_sentence(letter: Sequence[_Sentence], at: int) -> Iterator[tuple[_Said, _Period | None]]:
    """What the sentence ``at`` says of days, each with the period it is about for certain — the one it stands right
    behind, its sentence's only one, the only one of the sentence before —, or ``None``."""
    text, paragraph, periods = letter[at]
    before = letter[at - 1] if at else _Sentence()
    after = letter[at + 1] if at + 1 < len(letter) else _Sentence()
    if not periods:
        said = _statement(text)
        if said is None:
            behind = bool(before.periods or _statement(before.text))
            said = _doubtful(text, "" if before.periods else before.text, behind=behind)
        elif (
            len(before.periods) == 1
            and before.paragraph == paragraph
            and said.kind in (None, before.periods[0].kind)
            and not (after.periods and after.paragraph == paragraph)
        ):
            yield _sure(said, before.periods[0], after.text), before.periods[0]
            return
        if said:
            yield said._replace(doubt=said.doubt or "elsewhere"), None
        return
    rest = text
    for period in reversed(periods):
        found = _BEHIND.match(text, period.end)
        if not found or (found.lastgroup != "bracket" and len(periods) > 1):
            continue
        said = _statement(found[found.lastgroup or 0], behind=found.lastgroup != "more")
        if said:
            yield _sure(said, period, f"{text[found.end() :]} {after.text}"), period
            rest = rest[: period.end] + rest[found.end() :]
    for part, behind in ((rest[: periods[0].start], False), (rest[periods[0].end :], True)):
        if said := _doubtful(part, behind=behind):
            yield said, None


def _sure(said: _Said, period: _Period, behind: str) -> _Said:
    """A statement beside ``period``: in doubt when it names another kind of day or is taken back ``behind`` it."""
    sure = said.kind in (None, period.kind) and not _TAKES_BACK.search(behind)
    return said if sure else said._replace(doubt="elsewhere")


def day_definitions(pages: Sequence[PageInput]) -> tuple[DayDefinition, ...]:
    """The periods in working days the letter's visible text states, each with what the letter says of the days it
    counts — nothing for a letter that says nothing of them.

    What is not surely about a period is a doubt for every period it may mean: the others of its own sentence, those up
    to :data:`_NEARBY` sentences away, and any counted in the kind of day it names — but not one of another kind when it
    does have its own ("Geschäftstage sind …" behind "binnen 2 Geschäftstagen")."""
    texts = [_text(page) for page in pages]
    if not any(_ANY_UNIT.search(text) for text in texts):
        return ()
    letter = [sentence for number, text in enumerate(texts) for sentence in _sentences(number, text)]
    stated = [(at, period) for at, sentence in enumerate(letter) for period in sentence.periods]
    if not 0 < len(stated) <= _MOST:
        return ()
    about: list[list[_Said]] = [[] for _ in stated]
    for at, sentence in enumerate(letter):
        near = {period.kind for where, period in stated if abs(where - at) <= _NEARBY}
        own = {(period.amount, period.kind) for period in sentence.periods}
        for said, owner in _of_sentence(letter, at):
            for (where, period), found in zip(stated, about, strict=True):
                if period is owner:
                    found.append(said)
                    continue
                if own:
                    means = owner is None and (where == at or (period.amount, period.kind) in own)
                else:
                    means = abs(where - at) <= _NEARBY and said.kind not in near
                if means or said.kind == period.kind:
                    found.append(said._replace(doubt=said.doubt or "elsewhere"))
    definitions = [
        _definition(letter[at].text, period, found) for (at, period), found in zip(stated, about, strict=True)
    ]
    return tuple(definitions) if any(one.words for one in definitions) else ()


def _definition(sentence: str, period: _Period, said: list[_Said]) -> DayDefinition:
    """What is said of one period, taken together: a doubt about any of it that could change the count is one about all."""
    usual = (None, period.unit == "werktage")
    said = [one for one in said if one.doubt == "unread" or one.left_out or one.saturdays not in usual]
    saturdays = {one.saturdays for one in said} - {None}
    doubts = {one.doubt for one in said} | ({"elsewhere"} if len(saturdays) > 1 else set())
    words = " … ".join(dict.fromkeys(one.words.strip(" .,;()") for one in said))
    return DayDefinition(
        period.amount,
        period.unit,
        plain_words(sentence),
        words if len(words) <= _SHOWN else words[: _SHOWN - 1].rstrip() + "…",
        tuple(dict.fromkeys(days for one in said for days in one.left_out)),
        saturdays.pop() if len(saturdays) == 1 else None,
        next((doubt for doubt in _WORST_FIRST if doubt in doubts), None),
    )
