"""What a letter says about the days its own period in working days counts, found by code in its text.

"Binnen 7 Arbeitstagen" counts Monday to Friday without public holidays, "binnen 7 Werktagen" Monday to Saturday
(:mod:`ordnung.rules.calendar_de`). A few letters leave out more — a bank 24 and 31 December, a nursery its Christmas
closure — or Saturday, and the engine then counts their way (:mod:`ordnung.rules.own_days`). That date is later, so it
takes a plain statement (:data:`_STATEMENTS`, :data:`_LISTS`) that surely means the period (:func:`_of_sentence`):

* a whole sentence, the very next one of its paragraph, that names what it counts: the kind of working day ("Der 24.
  Dezember gilt nicht als Arbeitstag"), the weekdays ("Als Werktage gelten Montag bis Freitag; der 24. Dezember zählt
  nicht mit") or the period ("Bei der Berechnung der Frist …") — a letter also counts days of absence or of a contract;
* the bracket or the last clause right behind the period, also a bare list: "(ohne den 24. und 31. Dezember)",
  ", ausgenommen Heiligabend", "(Montag bis Freitag)".

Days that otherwise "zählen nicht mit" or are "keine Arbeitstage" near a period (:data:`_UNCLEAR`) are a doubt: the
earlier date stays, and the to-do asks to check. Every other sentence says nothing of the period: a closure, opening
hours, what a bill or a benefit leaves out, and any day with a preposition ("Post, die nach dem 24.12. eingeht, …"),
which says when something happens.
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
#: How many sentences away days that don't count may still mean a period, when no kind of working day is named.
_NEARBY = 2


def _re(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# A sentence is read on one line, its words parted by single spaces, its days written alike (_marked: "<24.12.>").
_UNIT = r"(?:(?:bank)?(?:arbeits|geschäfts)|werk)tag(?:e[ns]?)?\b"
_ANY_UNIT = _re(rf"\b{_UNIT}")
#: A period in working days: "7 Arbeitstagen", "zehn (10) volle Werktage", "am 7. Arbeitstag".
_PERIOD = _re(
    rf"(?<![\w.,])(?P<number>\d{{1,3}}|{'|'.join(sorted(_NUMBER_WORDS.keys() - {'ein', 'a', 'an'}))})\.?(?: \(\w+\))?"
    rf"(?: (?!kein)(?-i:[a-zäöüß]+))? (?P<unit>{_UNIT})"
)
#: Something else a sentence counts beside its period: "Ihre Fehltage", "zwei Wochen", "einen Monat".
_ELSE_COUNTED = _re(r"\b(?:\w*tagen?|\w*stunden|wochen?|monat(?:e[ns]?|s)?)\b")

_SATURDAYS = "(?:samstage?n?|sonnabende?n?|wochenenden?)"
_NEVER = (
    r"(?:(?:sonn(?:tagen? |- ?)(?:und|u\.) )?(?:(?:gesetzlich|bundesweit|bundeseinheitlich)e[nr]? )?feiertage?n?"
    "|sonntage?n?)"
)
_CLOSURE = (
    "(?:(?:weihnachts|betriebs|winter|sommer)?schlie(?:ß|ss)(?:ung|zeit|tagen?)"
    "|(?:weihnachts|betriebs|winter|sommer)(?:ferien|ruhe|pause))"
)
_TO = r" ?(?:-|bis)(?: zum)? ?(?:einschließlich )?(?:de[nm] )?"
_AND = r"(?:, ?(?:und |sowie )?| (?:und|u\.|sowie) )"
#: "der 24.12.", "die Tage vom … bis …", "unsere Betriebsferien vom …", "die Tage unserer Schließung vom …".
_DAY = (
    rf"(?:(?:der|den|dem|des|die|das) )?(?:(?:(?:unsere[rn]? )?(?:tage|zeit|{_CLOSURE})(?: unserer {_CLOSURE})? vo[mn] )?"
    rf"<[\d.]+>(?:{_TO}<[\d.]+>)?|(?:{_SATURDAYS}|{_NEVER})\b)"
)
_DAYS = rf"(?<!\w){_DAY}(?:{_AND}{_DAY})*"
_NAMED_DAYS = {
    "<24.12.>": _re(r"\bheilig(?:abend|en abend)\b"),
    "<31.12.>": _re(r"\bsilvester\b"),
    "<1.1.>": _re(r"\bneujahr\b"),
}
#: "24." before "31. Dezember", and "Heiligabend (24.12.)".
_BARE = _re(rf"(?<![<.\w])(\d{{1,2}})\.?(?=(?:{_AND}|{_TO})(?:\w+ )?<)(?=[^<]*<\d+(\.\d+\.\d*)>)")
_TWICE = re.compile(r"<(\d+\.\d+\.)(\d*)> \(<\1(\d*)>\)")
#: One day, or two with "bis" between them.
_SPAN = _re(rf"<([\d.]+)>(?:{_TO}<([\d.]+)>)?")

#: How a letter says that days don't count: its verb, and what goes with it.
_NOT_COUNTED = (
    ("zählen|zählt", f"nicht(?: mit| als {_UNIT})?"),
    ("werden|wird", "nicht (?:mit ?)?gezählt|nicht mit ?gerechnet"),
    ("bleiben|bleibt", "außen vor"),
    ("gelten|gilt", f"nicht als {_UNIT}"),
    ("sind|ist", f"keine? {_UNIT}"),
)
_FOR_THE_PERIOD = "bei der (?:berechnung der frist|fristberechnung)"
_EXCEPT = "(?:ohne|außer|ausgenommen(?: sind| ist)?|mit ausnahme(?: von)?)"
_WEEK = (
    r"(?:(?:jede[rn]?|alle|die) (?:wochen)?tage? )?(?:von )?(?:montage?|mo\.?)(?: ?- ?| bis )(?:einschließlich )?"
    r"(?:(?P<friday>freitage?|fr\.?)|(?P<saturday>samstage?|sonnabend|sa\.?))"
)
_COUNTED = (
    rf"(?:als {_UNIT} (?:gelten|gilt|zählen|zählt|rechnen wir)|{_UNIT}(?: ?:| sind| ist)"
    "|(?:mit ?)?ge(?:zählt|rechnet) werden)(?: nur)?"
)
_STATEMENTS = [
    _re(pattern)
    for pattern in (
        *(f"{_DAYS} (?:{verb})(?: dabei| hierbei)? (?:{said})" for verb, said in _NOT_COUNTED),
        *(f"(?:{said}) (?:{verb}) {_DAYS}" for verb, said in _NOT_COUNTED),
        f"{_FOR_THE_PERIOD} (?:zählen|zählt|werden|wird) {_DAYS} nicht mit(?: ?ge(?:zählt|rechnet))?",
        f"{_FOR_THE_PERIOD} (?:bleiben|bleibt) {_DAYS} (?:unberücksichtigt|außer betracht)",
        f"{_COUNTED} {_WEEK}(?:,? {_EXCEPT} {_DAYS})?",
        f"{_COUNTED} alle tage,? {_EXCEPT} {_DAYS}",
        f"(?:der |die )?(?P<saturday>samstage?|sonnabende?) (?:zählen|zählt|gelten|gilt) (?:mit|als {_UNIT})",
    )
]
#: A bare list says something only right behind the period.
_LISTS = [
    _re(f"{_WEEK}(?:,? {_EXCEPT} {_DAYS})?"),
    _re(f"{_EXCEPT} {_DAYS}"),
    _re(f"{_DAYS} (?:nicht mit ?ge(?:zählt|rechnet)|ausgenommen)"),
]
#: "…, an denen wir geschlossen haben": why days don't count, not which.
_WHY = _re(r", an denen (?:wir|unsere? \w+) geschlossen (?:ist|sind|haben|hat|bleibt)$")
#: What stands right behind a period — a bracket, or a clause to the end of its sentence — or behind its semicolon.
_BEHIND = _re(rf" ?\((?P<bracket>[^()]*)\)|(?:, | (?={_EXCEPT} ))(?P<clause>.+)$|[^;()]*; (?P<more>.+)$")
#: Words behind a statement that take it back or limit it, or speak of counting once more.
_TAKES_BACK = _re(
    r"\b(?:aber|jedoch|allerdings|dennoch|trotzdem|hingegen|dagegen|sondern|doch|nur|lediglich|ausnahm\w*|ausgenommen"
    r"|falsch|unrichtig|irrt\w+|früher|bisher|überholt|gestrichen|unwirksam|ungültig|(?:mit)?zähl(?:en|t)"
    r"|\w*ge(?:zählt|rechnet)|gilt|gelten|galt|betrifft|trifft|stimmt|(?:das|dies) (?:ist|war))\b"
)

#: A few words between the days and what is said of them, but not "sind noch nicht mitgerechnet" (a bill).
_WORDS = r"(?: (?!noch\b|nicht\b)[^\W\d_]+){0,4}?"
_NO = (
    rf"(?:nicht (?:mit ?(?:ge(?:zählt|rechnet)|zähl(?:en|t))\b|als {_UNIT})|keine? {_UNIT}|außen vor|außer betracht"
    r"|unberücksichtigt|(?:nicht mit|zähl(?:en|t)(?: dabei| hierbei)? nicht)(?=[.,;)]| \(| und\b|$))"
)
_WHEN = r"(?<!\w)(?:am|an|vom|von|zum|bis|ab|seit|nach|vor|zwischen|für)(?: zum| \w+schließlich)?(?: de[mn])?"
#: Days that don't count, or weekdays that do, in other words than a statement's: a doubt …
_UNCLEAR = [
    _re(pattern)
    for pattern in (
        rf"(?P<when>{_WHEN} )?(?P<days>{_DAYS}){_WORDS} {_NO}",
        rf"{_NO}(?: (?!{_WHEN}\b)[^\W\d_]+){{0,4}}?:? (?P<days>{_DAYS})",
        # "\0" is a period (_unclear)
        rf"(?:\0|\bals {_UNIT}|(?<!\ban )\b{_UNIT}(?: ?:| sind| ist))[^;]{{0,200}}?\b{_EXCEPT} (?P<days>{_DAYS})",
        rf"\b{_COUNTED}{_WORDS} {_WEEK}\b(?![, ]*(?:von )?\d)",  # but no opening hours
        rf"\b(?P<saturday>samstage?|sonnabende?){_WORDS} (?:(?:zählen|zählt){_WORDS} mit|mit ?ge(?:zählt|rechnet)|als {_UNIT})\b",
        # … also days no date says: "zwischen den Jahren", "diese Tage" of a closure
        rf"\b(?P<unread>diese (?:tage|zeit)|zwischen den jahren|jahreswechsel|brückentage|{_CLOSURE}){_WORDS} {_NO}",
    )
]

#: Where running text breaks: a blank line, another column of a laid-out line.
_BLOCKS = re.compile(r"\n[ \t]*\n|[ \t]{3,}")
_STOP = re.compile(r"[.!?][\"')]* (?=[\"']?[A-ZÄÖÜ\d]|(?<!\d\. )\([A-ZÄÖÜ])")
#: No sentence ends after a bare number ("24. Dezember"), a letter ("z. B.") or an abbreviation, but one does after a
#: date without a year ("bis 01.01. Danach …").
_NO_STOP = _re(
    r"(?:(?<!\d\.)(?<!\d\. )\b\d{1,2}|\b(?:[^\W\d_]|abs|art|bzw|ca|nr|dr|jan|feb|mrz|apr|jun|jul|aug|sept?|okt|nov|dez"
    r"|inkl|exkl|einschl|ggf|evtl|str|tel|zzgl))\. $"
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
        yield _Period(amount, "werktage" if kind == "werk" else "business_days", kind, *match.span())


def _kind(word: str) -> str:
    """The kind of working day a word names. *Bankarbeitstage*, *Arbeitstage*, *Werktage* and *Geschäftstage* are four —
    the last is what a bank counts its own payments in (§ 675n Abs. 1 BGB)."""
    return next(kind for kind in ("bank", "werk", "geschäft", "arbeit") if word.casefold().startswith(kind))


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
    while (more := _BARE.sub(r"<\1\2>", text)) != text:
        text = more
    return _TWICE.sub(lambda day: f"<{day[1]}{day[2] or day[3]}>", text)


def _spans(marked: str) -> tuple[DaySpan, ...] | None:
    """The days in a :func:`_marked` text, two with "bis" between them as a stretch; ``None`` when one can't be."""
    spans = [_span(match[1], match[2] or match[1]) for match in _SPAN.finditer(marked)]
    return None if None in spans else tuple(filter(None, spans))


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


def _statement(text: str, *, behind: bool = False, bracket: bool = False) -> _Said | None:
    """What ``text`` says when each of its parts between semicolons is a whole statement — or, right ``behind`` a
    period, a bare list —, else ``None``. It is a doubt when nothing in it, nor a ``bracket``, ties it to a period."""
    if len(text) > _READ:
        return None
    marked, saturdays, tied = _marked(text).rstrip(" .!"), set[bool](), bracket
    for part in marked.split(";"):
        whole = _WHY.sub("", part.strip())
        a_list = next(filter(None, (one.fullmatch(whole) for one in _LISTS * behind)), None)
        read = a_list or next(filter(None, (one.fullmatch(whole) for one in _STATEMENTS)), None)
        if read is None:
            return None
        said = read.groupdict()
        if said.get("saturday") or said.get("friday") or re.search(_SATURDAYS, whole, re.IGNORECASE):
            saturdays.add(bool(said.get("saturday")))
        tied = tied or bool(a_list or said.get("friday"))
    left_out = _spans(marked)
    if left_out is None or len(saturdays) > 1:
        return None
    tied = tied or bool(_ANY_UNIT.search(marked) or re.match(_FOR_THE_PERIOD, marked, re.IGNORECASE))
    return _Said(text, left_out, next(iter(saturdays), None), None if tied else "unclear")


def _unclear(text: str) -> _Said | None:
    """What ``text`` says of days that don't count, or weekdays that do, in words that are no statement."""
    marked = _PERIOD.sub("\0", _marked(text[:_READ]))
    found = [match.groupdict() for pattern in _UNCLEAR for match in pattern.finditer(marked)]
    found = [said for said in found if not said.get("when")]
    if not found:
        return None
    days = " ".join(said.get("days") or "" for said in found)
    saturdays = {bool(said.get("saturday")) for said in found if said.get("saturday") or said.get("friday")}
    if re.search(_SATURDAYS, days, re.IGNORECASE):
        saturdays.add(False)
    return _Said(
        text,
        _spans(days) or (),
        saturdays.pop() if len(saturdays) == 1 else None,
        "unread" if any(said.get("unread") for said in found) else "unclear",
    )


def _of_sentence(letter: Sequence[_Sentence], at: int) -> Iterator[tuple[_Said, _Period | None]]:
    """What the sentence ``at`` says of days, each with the period it means — the one it stands right behind, or the only
    one before it when neither another period nor anything else counted stands as near —, or ``None``."""
    text, paragraph, periods = letter[at]
    after = " ".join(one.text for one in letter[at + 1 : at + 3])
    if not periods:
        said = _statement(text)
        near = [one for one in letter[max(0, at - 2) : at + 2] if one.paragraph == paragraph]
        before = letter[at - 1] if at else _Sentence()
        if said and before.periods and sum((one.periods for one in near), ()) == before.periods[:1]:
            [period] = before.periods
            yield _sure(said, period, before.text, after), period
        elif said := said or _unclear(text):
            yield said._replace(doubt=said.doubt or "unclear"), None
        return
    rest = text
    for period in reversed(periods):
        found = _BEHIND.match(text, period.end)
        if not found or (found.lastgroup != "bracket" and len(periods) > 1):
            continue
        bracket, more = found.lastgroup == "bracket", found.lastgroup == "more"
        if said := _statement(found[found.lastgroup or 0], behind=not more, bracket=bracket):
            beside, behind = text[: found.start()], text[found.end() :]
            yield _sure(said, period, f"{beside} {behind}", f"{behind} {after}"), period
            rest = rest[: period.end] + rest[found.end() :]
    if said := _unclear(rest):
        yield said, None


def _sure(said: _Said, period: _Period, beside: str, behind: str) -> _Said:
    """A statement about ``period``: in doubt when it names another kind of day, when the period's sentence counts
    something else ``beside`` it, or when what stands ``behind`` takes it back or names its last day again ("Ab dem
    04.01. sind wir wieder da")."""
    named = {(day.first.month, day.first.day) for day in _spans(_marked(behind[:_READ])) or ()}
    again = any((one.last.month, one.last.day) in named for one in said.left_out)
    sure = said.kind in (None, period.kind) and not _ELSE_COUNTED.search(_PERIOD.sub("", beside))
    return said if sure and not again and not _TAKES_BACK.search(behind) else said._replace(doubt="unclear")


def day_definitions(pages: Sequence[PageInput]) -> tuple[DayDefinition, ...]:
    """The periods in working days the letter's visible text states, each with what the letter says of the days it
    counts — nothing for a letter that says nothing of them.

    What is not surely about one period is a doubt for each it may mean: any counted in the kind of day it names or, when
    there is none near, those of its own sentence, else those up to :data:`_NEARBY` sentences away."""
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
        reach = 0 if sentence.periods else _NEARBY
        for said, owner in _of_sentence(letter, at):
            anyone = owner is None and said.kind not in near
            for (where, period), found in zip(stated, about, strict=True):
                if period is owner:
                    found.append(said)
                elif said.kind == period.kind or (anyone and abs(where - at) <= reach):
                    found.append(said._replace(doubt=said.doubt or "unclear"))
    definitions = [
        _definition(letter[at].text, period, found) for (at, period), found in zip(stated, about, strict=True)
    ]
    return tuple(definitions) if any(one.words for one in definitions) else ()


def _definition(sentence: str, period: _Period, said: list[_Said]) -> DayDefinition:
    """What is said of one period, taken together: a doubt about any of it that could change the count is one about all."""
    usual = (None, period.unit == "werktage")
    said = [one for one in said if one.doubt == "unread" or one.left_out or one.saturdays not in usual]
    saturdays = {one.saturdays for one in said} - {None}
    doubts = {one.doubt for one in said} - {None} | ({"unclear"} if len(saturdays) > 1 else set())
    words = " … ".join(dict.fromkeys(one.words.strip(" .,;()") for one in said))
    return DayDefinition(
        period.amount,
        period.unit,
        plain_words(sentence),
        words if len(words) <= _SHOWN else words[: _SHOWN - 1].rstrip() + "…",
        tuple(dict.fromkeys(days for one in said for days in one.left_out)),
        saturdays.pop() if len(saturdays) == 1 else None,
        "unread" if "unread" in doubts else "unclear" if doubts else None,
    )
