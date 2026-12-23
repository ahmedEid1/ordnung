"""What a letter says about the days its own period counts, found by code in its text.

"Binnen 7 Arbeitstagen" counts Monday to Friday without public holidays, "binnen 7 Werktagen" Monday to Saturday
(:mod:`ordnung.rules.calendar_de`). Some letters say themselves which further days don't count: a bank whose
*Bankarbeitstage* leave out 24 and 31 December, a nursery or a company whose Christmas closure "is not counted", an
office for which Saturday is no *Werktag*. The engine then counts the period the letter's way
(:mod:`ordnung.rules.own_days`) — a later date, so only plain words that code reads **in full** move it.

:func:`day_definitions` looks at each sentence of the letter's visible text (a photo's transcript), never its hidden
text, and reads it word by word: every word of the sentence must be one it knows (:data:`_WORDS`), but for what states
the period (:func:`_open_words`). A clause is a definition when it

* says that days are not counted (:func:`_says`) — "zählen nicht (mit)", "zählen nicht als Arbeitstage", "werden
  nicht mitgezählt / mitgerechnet", "bleiben außer Betracht / außen vor", "gelten nicht als Werktage", "sind keine
  Bankarbeitstage"; "are not counted", "do not count as working days", "are not business days", "are disregarded". "Nicht
  angerechnet / berücksichtigt / eingerechnet" is what bills and leave accounts say too (:data:`_ALSO_OF_BILLS`): such a
  clause must name the period or its working days;
* takes them out of the days it counts — "ausgenommen", "außer", "mit Ausnahme", "ohne", "nicht aber"; "except",
  "excluding", "not counting" — right after the period ("binnen 5 Arbeitstagen (ohne den 24. und 31. Dezember)") or in
  a definition of its working days ("Arbeitstage sind Montag bis Freitag mit Ausnahme …") — up to where the list turns
  back to what counts ("…, also auch der Samstag": :func:`_up_to_a_turn`);
* or says which weekdays count: "Als Werktage gelten Montag bis Freitag", "Samstage zählen mit".

The days (:func:`_days`): single ones ("24. und 31. Dezember", "Heiligabend und Silvester", "24./31.12.",
"Rosenmontag"), stretches ("vom 24.12. bis (einschließlich) 01.01."), with a year or — every year — without one,
Saturdays and weekends; a closure "these days" point back to ("Unser Haus ist vom 24.12. bis 01.01. geschlossen. Diese
Tage zählen nicht mit."). The last day of a stretch is left out too, unless it is "bis ausschließlich" that day; "until"
and a day the place opens again (:func:`_opening_days`) leave it open. Sundays and public holidays never count anyway.

Nothing is a definition that doesn't say so in such words: a mere closure ("Unser Büro ist vom 24.12. bis 01.01.
geschlossen"), opening hours ("an allen Arbeitstagen außer am 24. Dezember erreichbar"), days that are no public
holiday ("Der 24. Dezember zählt nicht als Feiertag"), or anything else not counted — payments, days off, sick days
("Zahlungen nach dem 24.12. sind nicht berücksichtigt"): a noun code doesn't know. A clause that names working days or
the period but holds a word, a condition or a day code can't read ("zwischen den Jahren", "unsere Brückentage",
"sofern …"), one the rest of its sentence or the next may deny or limit ("Ihre Ansicht, dass …, teilen wir nicht", "(gilt
nur für den Versand)", "Dies gilt nicht für …") is kept as ``unread``: the period stays counted plainly, the earlier
date, and the to-do says so — unless what it says holds anyway (:meth:`_Found.matters`).

A definition is about one period, the nearest (:func:`_about`): the one it stands right behind, the one its own sentence
states, else the one in the sentence before, else — when it begins a paragraph and names the period or its kind of day —
the one in the next. "Die Lieferzeit beträgt 3 bis 5 Werktage (Mo-Fr)" says nothing of the time to pay. Where another may
be meant too it is a reason to check only. Periods the law sets are never counted a sender's way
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
#: How many sentences about days alone may stand between a definition and its period.
_BETWEEN = 3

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
        "unknown",
        r"noch\s+nicht|nicht\s+mehr|not\s+yet",
    ),  # "sind noch nicht berücksichtigt": of a bill, no count
    ("so", r"(?:also|somit|damit)\s+auch"),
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
    (
        "fill",
        r"zusätzlich\s+zu[mr]?|wir\s+(?:weisen|möchten)\s+(?:sie\s+)?darauf\s+hin(?:weisen)?|note\s+that",
    ),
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
        "mitzählt mitzählen mitrechnen mitzuzählen mitzurechnen counted",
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
        "berechnung zählung wegen während aufgrund the a an of on at our we us for only both each every all any also please note however "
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
    r"(?P<purpose>antwort|rückmelde|zahlungs|einreichungs|abgabe|einsende|vorlage)?frist(?:en|berechnung|lauf)?"
    r"|period|deadline"
)
#: Words for what isn't counted that a bill, a benefit or a leave account uses as well ("Die Tage vom 21.12. bis 31.12.
#: sind nicht berücksichtigt"): about a period only when they name it or its kind of day.
_ALSO_OF_BILLS = frozenset(
    ["angerechnet", "berücksichtigt", "eingerechnet", "einberechnet", "unberücksichtigt", "unbeachtet"]
)
#: "Der 24. Dezember ist nicht mitzuzählen" — without "ist" it is something asked for, or refused.
_TO_BE_COUNTED = frozenset(("mitzuzählen", "mitzurechnen"))
#: Words that turn a list of exceptions back to what counts ("alle Tage außer Sonntagen, auch der Samstag"), or may.
_MAY_TURN = frozenset(
    ["auch", "also", "ebenfalls", "ebenso", "aber", "jedoch", "allerdings", "zwar", "however"]
)
#: … and those that turn a list of days not counted.
_TURNS = frozenset(["aber", "jedoch", "allerdings", "zwar", "however"])
#: An unknown word that may be more days the letter leaves out: "Inventurtage", "Brauchtumsferien".
_MAY_BE_DAYS = re.compile(r"(?:tag(?:e[ns]?)?|days?|ferien|pause|ruhe|wochen?|weeks?)$", re.IGNORECASE)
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
#: What a sentence says of the one before it: "Dies gilt nicht für …", "Das ist falsch", "Für Ihre Antwort gilt das nicht".
_OF_THE_LAST = re.compile(
    r"^\W*dem\b|\b(?:falsch|unrichtig|unzutreffend|irrtum|irrtümlich|wrong|incorrect|untrue)\b"
    r"|\b(?:das|dies|this|that|these)\s+(?:ist|sind|is|are|does)\b"
    r"|\b(?:das|dies(?:e[rs]?)?|hiervon|davon|this|that|these)\b(?:\s+\w+){0,3}?\s+(?:gilt|gelten|trifft|betrifft|stimmt"
    r"|applies|apply)\b|\b(?:gilt|gelten|trifft|betrifft|stimmt)\s+(?:\w+\s+)?(?:das|dies)\b",
    re.IGNORECASE,
)
#: … or that it takes something back about a count: "Für diese Frist zählen sie aber mit".
_BUT = re.compile(
    r"\b(?:aber|jedoch|allerdings|dennoch|trotzdem|hingegen|dagegen|sondern|but|however|still)\b",
    re.IGNORECASE,
)
#: … or that something is exempt from it: "Ausnahme: Ihre Antwort", "Ihre Frist ist davon ausgenommen".
_EXEMPT = re.compile(r"\b(?:ausnahmen?|ausgenommen|exceptions?|exempt)\b", re.IGNORECASE)
_A_COUNT = re.compile(
    r"frist|zähl|rechn|arbeitstag|werktag|\b(?:count|period|deadline|working)", re.IGNORECASE
)
#: The day a place opens again, right before its date: "ab dem 04.01. sind wir wieder erreichbar".
_AGAIN = re.compile(r"\b(?:wieder|öffn\w*|geöffnet|erreichbar|again|back|re-?opens?|open)\b", re.IGNORECASE)
_FROM_THEN = re.compile(
    r"\b(?:ab|am|seit|from|on)\s+(?:de[mn]\s+)?(?:[^\W\d_]{2,10}tag,?\s+(?:de[mn]\s+)?|[^\W\d_]{3,6}day,?\s+)?$",
    re.IGNORECASE,
)
#: How a list goes on behind its verb: "…, ebenso der 24. und der 31. Dezember".
_GOES_ON = re.compile(r"(?:ebenso|ebenfalls|auch|sowie|und|as|and|also)\b", re.IGNORECASE)
#: Words that part a number from a word for working days: "Der 24. und 31. sind keine Arbeitstage".
_NOT_THE_NUMBER = frozenset(["kein", "keine", "keinen", "keinem", "keiner", "no", "not", "nicht"])
#: … and those before which "ein" is no number: "Der 24.12. ist ein Arbeitstag", "gilt als ein Werktag".
_NO_ONE = frozenset(["ist", "sind", "gilt", "gelten", "als", "is", "are", "as", "zählt", "zählen", "bleibt"])
#: What may stand between a period and an exception to it: from when it runs ("binnen 5 Arbeitstagen nach Zugang dieses
#: Schreibens, ausgenommen …"). Any other word may make it an exception to something else ("…, erreichbar täglich
#: außer …").
_FROM_WHEN = re.compile(
    r"\s*(?:(?:nach|ab|seit|from|after|of|following)(?:\s+[^\W\d_]+){1,6})?[\s,;(]*", re.IGNORECASE
)
#: A sentence's end, before a capital letter or a number: a full stop never ends one after a day's number ("24. Dezember"), a short
#: word ("z. B.") or an abbreviation (:func:`_ends_sentence`).
_STOP = re.compile(r"(?P<mark>[.!?])[\"')]*\s+(?=[\"'(*]?\s?(?-i:[A-ZÄÖÜ\d]))")
_WORD_BEFORE = re.compile(
    r"(?:[^\W\d_]{3,}|\d{3,}|[\"')]"
    # the short words a sentence does end with ("… senden Sie uns … zu.", "… sagen Sie … ab."): no "Nr.", "Dr.", "ca."
    r"|(?<!\w)(?:ab|an|da|es|so|um|zu|by|in|it|on|to|up|us))$"
)
_ABBREVIATION = re.compile(
    r"\b(?:abs|art|bzw|jan|feb|mrz|apr|jun|jul|aug|sep|sept|okt|oct|nov|dez|dec|inkl|exkl|einschl|ggf|evtl|str|tel|zzgl)$",
    re.IGNORECASE,
)
_HEADING = re.compile(r"\b(?:achtung|hinweis|wichtig|note)$", re.IGNORECASE)
#: Where running text breaks: a blank line, another column of a laid-out line.
_BLOCKS = re.compile(r"\n[ \t]*\n|[ \t]{3,}")
#: "24./31.12.", "24.12./31.12.": two days, which the dates' own pattern doesn't see joined.
_SLASHED = re.compile(r"(?<=\d\.)\s?/\s?(?=\d)")

#: "Bis ausschließlich 04.01.": up to the day before.
_EXCLUSIVE = frozenset(("ausschliesslich", "exklusive", "exkl"))

#: The kinds of token that are a day of the calendar.
_DAYISH = frozenset({"date", "number", "eve", "new_years_eve", "new_year", "moving"})
#: … or a day a definition may name at all.
_ITEMS = _DAYISH | {"weekday", "weekend", "sunday", "holiday", "closure"}
#: The kinds a clause that is only a list of days may hold.
_LIST = _ITEMS | {
    "and",
    "to",
    "from",
    "between",
    "including",
    "fill",
    "days",
    "vague",
    "into",
    "so",
    "before",
}
#: … or the days a place is closed.
_STRETCH = _DAYISH | {"from", "to", "and", "between", "including", "before", "fill", "into"}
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
    """A definition in a sentence. ``unread``: something about it can't be read — ``days_read``: but every day it names
    is. ``names`` is the kind of working day it names (:func:`_kind_of_day`), ``"period"`` when it names the period,
    ``"purpose"`` one by what it is for ("Zahlungsfrist"), or ``None``; ``back``: it points back to the sentence before;
    ``beside``: where it stands right behind a period; ``sure``: its words are only ever a period's
    (:data:`_ALSO_OF_BILLS`)."""

    words: str
    left_out: tuple[LeftOut, ...] = ()
    saturdays: bool | None = None
    unread: bool = False
    days_read: bool = True
    names: str | None = None
    back: bool = False
    beside: int | None = None
    sure: bool = True

    def matters(self, unit: PeriodUnit) -> bool:
        """Whether it can change how a period of ``unit`` counts: one read but for its limits, that says of Saturday
        what holds anyway, can't ("Samstage und Feiertage in Bayern gelten nicht als Arbeitstage")."""
        plain = self.saturdays in (None, unit == "werktage")
        return not (self.unread and self.days_read and plain and not self.left_out)


# --------------------------------------------------------------------------------------------------
# Sentences and words
# --------------------------------------------------------------------------------------------------


def _sentences(text: str) -> list[tuple[int, str]]:
    """The sentences of a page, each on one line with the number of its paragraph (:data:`_STOP`, :data:`_BLOCKS`)."""
    found: list[tuple[int, str]] = []
    for number, block in enumerate(_BLOCKS.split(text)):
        flat = _SLASHED.sub(" / ", " ".join(block.split()))
        ends = {end for _, end, _ in date_spans(flat)}
        start = 0
        for stop in _STOP.finditer(flat):
            if _ends_sentence(flat, stop, ends):
                found.append((number, flat[start : stop.end()].strip()))
                start = stop.end()
        found.append((number, flat[start:].strip()))
    return [(number, sentence) for number, sentence in found if sentence]


def _ends_sentence(flat: str, stop: re.Match[str], date_ends: set[int]) -> bool:
    """Whether the mark at ``stop`` ends a sentence: after a date without a year ("… bis 01.01. Diese Tage …") unless a
    day's name or brackets follow ("24.12. Heiligabend", "24.12. (Heiligabend)"), else after a word, a longer number or a bracket; "Achtung!" belongs to
    what follows it."""
    before = flat[max(0, stop.start() - 12) : stop.start()]
    if stop["mark"] != ".":
        return _HEADING.search(before) is None
    if stop.end("mark") in date_ends:
        after = _TOKEN.match(flat, stop.end())
        return after is None or _kind(after)[0] not in _ITEMS | {"open"}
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
    …" begins a clause of its own. "Bis ausschließlich" ends a stretch the day before."""
    found: list[_Token] = []
    verbs = any(token.kind == "be" for token in tokens)
    for before, token, after in zip([None, *tokens], tokens, [*tokens[1:], None], strict=False):
        kind = token.kind
        if kind == "into" and before is not None and before.kind == "to":
            kind = "fill"
        elif kind == "period" and after is not None and after.kind in ("from", "between"):
            kind = "days"
        elif kind == "and" and after is not None and after.kind == "these":
            kind = "stop"
        elif before is not None and before.kind == "to" and token.text.casefold() in _EXCLUSIVE:
            kind = "before"
        elif token.text.casefold() in _TO_BE_COUNTED:
            kind = "counted" if verbs else "unknown"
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
    listed = {"number", "and", "comma", "to", "including", "before", *_NAMED}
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
    06.01."), "zwischen" two days (are they left out too?), "until" a day without "including" and a closure without its
    days can't be read."""
    named = _ITEMS | {"to", "and", "comma", "from", "between", "vague", "unit", "including", "before"}
    seq = [token for token in tokens if token.kind in named]
    inclusive = any(token.kind == "including" for token in seq)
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
                until = seq[index + 1].text.casefold() in ("until", "till") and not inclusive
                unread = unread or after == "and" or until
                end = index + 2
                while end < len(seq) and seq[end].kind in ("including", "from", "before"):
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
                if span is not None and seq[last - 1].kind == "before":
                    span = span.to_the_day_before()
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


class _Group(NamedTuple):
    """The clauses between two semicolons, conjunctions or brackets, and what ``opens`` them: ``"open"`` and ``"close"``
    for brackets, ``"stop"``, or the conjunction."""

    clauses: tuple[_Clause, ...]
    opens: str


@lru_cache(maxsize=4)
def _groups(sentence: str) -> tuple[_Group, ...]:
    """The clauses of a sentence, in groups a semicolon, a conjunction ("wobei", "dass") or brackets end. Brackets with
    nothing but days are read where they stand ("Heiligabend (24.12.)"), unless they follow a kind of working day."""
    groups: list[tuple[list[_Token], bool, str]] = [([], False, "")]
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
            groups.append(([], of_unit, "open"))
        elif token.kind in ("stop", "clause", "close"):
            groups.append(([], False, token.text.casefold() if token.kind == "clause" else token.kind))
        else:
            groups[-1][0].append(token)
        index += 1
    return tuple(
        _Group(tuple(found), opens)
        for group, of_unit, opens in groups
        if (found := _split(sentence, group, of_unit))
    )


def _clauses(sentence: str) -> list[_Clause]:
    """All clauses of a sentence (:func:`_groups`)."""
    return [clause for group in _groups(sentence) for clause in group.clauses]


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
    if "not" in kinds and _somebody_else(clause):
        return None
    if "not" in kinds:
        at = kinds.index("not")
        rest = [*kinds[at + 1 :], "end", "end"]
        named = "unit" in kinds
        counts = (
            "counts" in kinds
            and (
                rest[0] in ("counts", "along", "end", "as", "into", "period")
                # "Es zählen nicht der 24. …" — never "are not holidays and count as working days"
                or (rest[0] in _ITEMS and "counts" in kinds[:at])
            )
        )
        counted = rest[0] == "counted" or (rest[0] == "period" and rest[1] == "counted")
        # "nicht als Arbeitstage", "are not working days" — never "das gilt nicht für Arbeitstage vom …"
        as_unit = named and (rest[0] == "as" or (rest[0] == "unit" and "be" in verbs))
        held = named and "as" in kinds and "holds" in kinds and rest[0] in ("holds", "end")
        borrowed = (
            not verbs
            and before is not None
            and before.has("counts", "counted", "holds", "be")
            and not (before.excepts or before.has("unknown", "not", "no"))
            and before.has("weekday", "weekend", "unit")
        ) or (  # "…, auch nicht der 24. Dezember"
            before is not None
            and _says(before, None) == "left out"
            and all(token.kind in _LIST or token.kind == "not" for token in clause.tokens)
        )
        return "left out" if counts or counted or as_unit or held or borrowed else None
    if "no" in kinds:
        # "Es ist kein Arbeitstag ausgenommen" leaves none out, nor "sind keine Arbeitstage und zählen mit"
        counted = "counted" in kinds or {"counts", "along"} <= set(kinds)
        denied = after[kinds.index("no")] == "unit" and verbs and not (clause.excepts or counted)
        return "left out" if denied else None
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


def _somebody_else(clause: _Clause) -> bool:
    """Whether a clause says whom not to count *on*: "rechnen Sie vom 24.12. bis 01.01. nicht mit uns", "zählen Sie … nicht
    auf uns"."""
    at = next(index for index, token in enumerate(clause.tokens) if token.kind == "not")
    tail = clause.tokens[at + 1 :]
    preposition = bool(tail) and tail[0].text.casefold() in ("mit", "auf", "on")
    return preposition and len(tail) > 1 and all(token.kind == "fill" for token in tail[1:])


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
    """The kind of working day a letter names: "Bankarbeitstag", "Arbeitstag", "Werktag" and "Geschäftstag" are four — the
    last is what a bank counts its own payments in (§ 675n Abs. 1 BGB)."""
    word = text.casefold()
    kinds = {"bank": "bank", "werk": "werktag", "gesch": "geschäftstag", "business": "geschäftstag"}
    return next((kind for start, kind in kinds.items() if word.startswith(start)), "arbeitstag")


def _names(tokens: Iterable[_Token]) -> str | None:
    tokens = list(tokens)
    unit = next((token for token in tokens if token.kind == "unit"), None)
    if unit is not None:
        return _kind_of_day(unit.text)
    for token in tokens:
        if token.kind == "period" and (match := _THE_PERIOD.fullmatch(token.text.casefold())):
            return "purpose" if match["purpose"] else "period"
    return None


def _shown(sentence: str, tokens: Sequence[_Token], start: int | None = None) -> str:
    """The letter's words from the first to the last of ``tokens``, cut to a readable length."""
    first = min(token.start for token in tokens) if start is None else start
    text = sentence[first : max(token.end for token in tokens)].strip(" .,;(")
    return text if len(text) <= _SHOWN else text[: _SHOWN - 1].rstrip() + "…"


def _listed(clauses: Sequence[_Clause], at: int, step: int) -> tuple[list[_Token], bool]:
    """The days a clause's list goes on with beside it, before (``step`` -1) or after it — with a last part that says more
    of its days ("… und gesetzlichen Feiertagen in Bayern") —, and whether the list runs into words that are no list."""
    found: list[_Token] = []
    index = at + step

    def longer(clause: _Clause) -> list[_Token]:
        comma = _Token("comma", ",", clause.tokens[0].start, clause.tokens[0].start)
        return [*clause.tokens, comma, *found] if step < 0 else [*found, comma, *clause.tokens]

    while 0 <= index < len(clauses):
        clause = clauses[index]
        if clause.relative:
            index += step
            continue
        if clause.weekdays:  # "Montag bis Freitag, der 24. Dezember nicht mitgerechnet": the days that count
            return found, False
        if step > 0 and any(token.text.casefold() in _TURNS for token in clause.tokens):
            return found, True  # "Sonntage zählen nicht mit, aber der 24. Dezember"
        if not clause.lists or clause.excepts:
            edge = clause.core[-1 if step < 0 else 0].kind if clause.core else ""
            if (
                edge not in _ITEMS
                or not clause.has("unknown")
                or clause.has("not", "counted", "counts", "holds")
            ):
                return found, False
            says = clause.has("be", "stays") or clause.excepts
            return found if says else longer(clause), says
        found = longer(clause)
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
        if not _is_closed(sentence, clause):
            continue
        runs: list[list[_Token]] = [[]]
        before = "start"
        opened = True
        for token in clause.tokens:
            if token.kind in _STRETCH:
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


def _definitions(sentence: str, before: str = "", after: str = "") -> list[_Found]:
    """What one sentence says about the days a period counts; ``before`` is the sentence it follows, ``after`` the one
    behind it, which may take it back ("Dies gilt nicht für …")."""
    if len(sentence) > _LONGEST_SENTENCE:
        return []
    groups = _groups(sentence)
    found: list[_Found] = []
    passed: list[_Clause] = []
    after = after[:_LONGEST_SENTENCE]
    taken_back = bool(
        _OF_THE_LAST.search(after)
        or (_BUT.search(after) and _A_COUNT.search(after))
        or (_EXEMPT.search(after) and not any(clause.has(*_ITEMS) for clause in _clauses(after)))
    )
    for number, (clauses, _) in enumerate(groups):
        for at, clause in enumerate(clauses):
            one: _Found | None = None
            if clause.excepts:
                one = _exception(sentence, before, [*passed, *clauses[:at]], clauses, at)
            elif (says := _says(clause, clauses[at - 1] if at else None)) == "left out":
                one = _not_counted(sentence, before, [*passed, *clauses[:at]], clauses, at)
            elif says == "counted" and not clause.has("unknown", "condition"):
                counted, unread = _saturdays_counted(clause.tokens)
                words = _shown(sentence, clause.tokens)
                beside = clause.tokens[0].start if clause.of_unit else None
                names = _names(clause.tokens)
                one = _Found(words, (), counted, unread, not unread, names, beside=beside)
            if one is None:
                continue
            open_words = _open_words(sentence, groups, number, clause)
            if open_words is not None or taken_back:
                days = any(_MAY_BE_DAYS.search(word) for word in open_words or ())
                one = replace(one, unread=True, days_read=(one.days_read or not one.unread) and not days)
            found.append(one)
        passed += clauses
    return found


def _open_words(sentence: str, groups: Sequence[_Group], number: int, said: _Clause) -> list[str] | None:
    """Whether the rest of the sentence may deny or limit what the clause ``said`` says in group ``number`` — "Ihre Ansicht,
    dass der Samstag nicht als Werktag gilt, teilen wir nicht", "… (gilt nur für den Versand)": ``None`` when it can't, else
    its words code doesn't know. All of it must be read, but for relative clauses, the closure "diese Tage" point back
    to, and what states the period itself: the clauses up to there and those a semicolon parts from the definition —
    any further one ("…; die Lieferung erfolgt danach; …") only when that names its kind of day —, and, for brackets
    behind the period, what follows them."""
    start = said.tokens[0].start
    named = said.has("unit", "period")
    stated = max((period.end for period in _stated(sentence) if period.end <= start), default=None)
    opens = groups[number].opens
    if opens == "sondern" or sentence.rstrip(" \"')*").endswith("?"):
        return []
    reads: list[Sequence[_Token]] = []
    limits = False
    for at, group in enumerate(groups):
        if at > number and group.opens == "close" and opens == "open" and stated is not None:
            break
        for clause in group.clauses:
            tokens: Sequence[_Token] = clause.tokens
            if clause is said or clause.relative:
                continue
            if tokens[0].start > start:
                limits = limits or (clause.has("holds") and not clause.has("unit", *_ITEMS))
            elif stated is not None and opens == "dass" and at == number - 1 and clause is group.clauses[-1]:
                tokens = [token for token in tokens if token.start >= stated]
            elif (
                stated is not None
                and (
                    tokens[0].start < stated
                    or (at < number and (group.clauses[0].tokens[0].start < stated or named))
                )
            ) or (_is_closed(sentence, clause) and said.has("these", "closure", "days")):
                continue
            reads.append(tokens)
    for tokens in reads:
        kinds = {token.kind for token in tokens}
        denies = bool(kinds & {"not", "no", "neither", "except"}) and not kinds & {"unit", *_ITEMS}
        # "…, zählen aber mit": of the same days
        counts = bool(kinds & {"counts", "counted"}) and not kinds & {"not", "no", "neither", "unit", *_ITEMS}
        limits = limits or denies or (counts and tokens[0].start > start)
        limits = limits or bool(kinds & {"unknown", "condition"})
    if not limits:
        return None
    return [token.text for tokens in reads for token in tokens if token.kind == "unknown"]


def _is_closed(sentence: str, clause: _Clause) -> bool:
    """Whether a clause says a place is closed, with the days it is ("Unser Haus ist vom 24.12. bis 01.01. geschlossen")."""
    text = sentence[clause.tokens[0].start : clause.tokens[-1].end]
    return clause.has("date") and (clause.has("closure") or _CLOSED.search(text) is not None)


def _days_read(days: _Days, tokens: Sequence[_Token]) -> bool:
    """Whether every day a clause's list names is read, though not all its words: those unknown stand beside a day they
    say more of ("Feiertage in Bayern"), none may be days of their own ("und unsere Inventurtage")."""
    if days.unread:
        return False
    parts: list[list[_Token]] = [[]]
    for token in tokens:
        if token.kind in ("and", "comma"):
            parts.append([])
        else:
            parts[-1].append(token)
    unknown = [part for part in parts if any(token.kind == "unknown" for token in part)]
    return all(any(token.kind in _ITEMS for token in part) for part in unknown) and not any(
        _MAY_BE_DAYS.search(token.text) for part in unknown for token in part if token.kind == "unknown"
    )


def _not_counted(
    sentence: str, before: str, passed: list[_Clause], clauses: Sequence[_Clause], at: int
) -> _Found | None:
    """A clause that says days are not counted (:func:`_says`): the days it names, with the list it belongs to, or the
    closure it points back to."""
    clause = clauses[at]
    tokens, broken = _with_list(clauses, at)
    names = _names(clause.tokens)
    unknown = [token for token in tokens if token.kind == "unknown"]
    bills = any(token.text.casefold() in _ALSO_OF_BILLS for token in clause.tokens)
    if unknown or broken:
        # something else that isn't counted — a noun code doesn't know — unless it is about working days or the period
        nouns = broken or any(token.text[:1].isupper() for token in unknown)
        german = any(token.text.casefold() == "nicht" for token in clause.tokens)
        if names is None and (nouns or bills or not german):
            return None
    days = _days(tokens)
    words, back = _shown(sentence, tokens), False
    if not any(token.kind in _ITEMS - {"closure"} for token in tokens):
        after = clauses[at + 1 : at + 2]
        source = _closure_days(sentence, after if after and after[0].relative else [])
        source = source or _closure_days(sentence, passed)
        if source is not None:
            words = _shown(sentence, tokens, min(source[1], tokens[0].start))
        elif clause.has("these", "closure") and before and len(before) <= _LONGEST_SENTENCE:
            source = _closure_days(before, _clauses(before))
            back = source is not None or bool(clause.has("these") and _CLOSED.search(before))
            if source is not None:
                words = _cut(f"{before[source[1] :]} {words}")
        if source is not None:
            days = source[0]
        elif back or (_CLOSED.search(sentence) and clause.has("these", "days")):
            days = _Days(unread=True)  # days the letter doesn't name
    if not days.any:
        return None
    condition = any(part.has("condition") for part in clauses)
    excepted = any(part.excepts for part in clauses[at + 1 :])
    start = clause.tokens[0].start
    # "binnen 7 Arbeitstagen (Samstage nicht mitgerechnet)", "…, den 24. Dezember nicht eingerechnet"
    behind = clause.of_unit or (
        not clause.has("be", "stays", "counts", "holds") and _right_after_period(sentence, start)
    )
    return _Found(
        words,
        days.left_out,
        False if days.saturday else None,
        days.unread or bool(unknown) or broken or condition or excepted,
        not broken and _days_read(days, tokens),
        names,
        back,
        start if behind else None,
        names is not None or behind or not bills,
    )


def _cut(text: str) -> str:
    return text if len(text) <= _SHOWN else text[: _SHOWN - 1].rstrip() + "…"


def _exception(
    sentence: str, before: str, passed: list[_Clause], clauses: Sequence[_Clause], at: int
) -> _Found | None:
    """An "ausgenommen", "außer" or "ohne": it leaves its days out of a period only right after one, in a definition of
    the letter's working days, or by naming either. After a definition of what is *not* counted it is read as not
    understood ("Samstage zählen nicht mit, außer am …")."""
    clause = clauses[at]
    listed, broken = _with_list(clauses, at)
    tokens, turned = _up_to_a_turn(listed, clause.at)
    days = _days(tokens)
    if not (days.left_out or days.saturday or clause.has("closure", "vague")):
        return None  # only Sundays and holidays, or no day at all ("ohne weitere Mahnung")
    unknown = broken or any(token.kind == "unknown" for token in tokens)
    names = _names(clause.tokens)
    counts = clause.has("counts", "counted") and not clause.has("not")
    defining = _defining(passed)
    beside = None
    start = clause.at
    if defining is not None:
        names = names or _names(defining.tokens)
        start = min(start, defining.tokens[0].start)
        beside = start if defining.of_unit else None
    elif _right_after_period(sentence, clause.at):
        beside = clause.at
    else:
        if any(part.has("unknown") for part in passed) or (unknown and names is None):
            return None  # an exception to something else: "erreichbar täglich außer …"
        if names is None and not counts:
            defining = _defining(_clauses(before)) if before else None
            if defining is not None:
                names = _names(defining.tokens)
            elif _stated(before):
                # "Ausgenommen sind der 24. und der 31. Dezember." after a sentence with a period: of what?
                days = replace(days, unread=True)
            else:
                return None
    negated = clause.has("not") or any(_says(part, None) == "left out" for part in passed)
    condition = any(part.has("condition") for part in clauses)
    words = _shown(sentence, listed, min(start, *(token.start for token in tokens)))
    return _Found(
        words,
        days.left_out,
        False if days.saturday else None,
        days.unread or unknown or negated or condition or turned,
        not (broken or negated) and _days_read(days, tokens),
        names,
        beside=beside,
    )


def _up_to_a_turn(tokens: list[_Token], at: int) -> tuple[list[_Token], bool]:
    """The days behind an "außer" up to where the letter turns back to what counts ("alle Tage außer Sonntagen, also auch der
    Samstag"), and whether it may turn at a word that says less ("auch der Samstag", "einschließlich des 24. Dezember")."""
    turned = False
    before = ""
    for index, token in enumerate(tokens):
        if token.start < at:
            continue
        if token.kind == "so":
            return tokens[:index], turned
        ahead = next((other.kind for other in tokens[index + 1 :] if other.kind not in ("fill", "days")), "")
        turned = turned or token.text.casefold() in _MAY_TURN
        turned = turned or (token.kind == "including" and before != "to" and ahead in _ITEMS)
        before = token.kind if token.kind != "fill" else before
    return tokens, turned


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
    ends = [period.end for period in _stated(sentence) if period.end <= at]
    return bool(ends) and _FROM_WHEN.fullmatch(sentence, ends[-1], at) is not None


# --------------------------------------------------------------------------------------------------
# The periods they are about
# --------------------------------------------------------------------------------------------------


class _Stated(NamedTuple):
    """A period in working days a sentence states, by which kind of them (:func:`_kind_of_day`), and where it ends there."""

    amount: int
    unit: PeriodUnit
    kind: str
    end: int

    @property
    def length(self) -> tuple[int, PeriodUnit]:
        return self.amount, self.unit


@lru_cache(maxsize=4)
def _stated(sentence: str) -> tuple[_Stated, ...]:
    """The periods in working days a sentence states: the number of :func:`~ordnung.ingest.verify.parse_periods` before
    each word for such a day, back to a date, a bracket, a semicolon or the last such word — "Der 24.12. ist kein
    Arbeitstag" and "… reichen Sie ein (Werktage sind …)" state none (:func:`_a_number`)."""
    found: list[_Stated] = []
    units = list(_ANY_UNIT.finditer(sentence))
    ends = [end for _, end, _ in date_spans(sentence)] if units else []
    since = date = 0
    for unit in units:
        while date < len(ends) and ends[date] <= unit.start():
            since = max(since, ends[date])
            date += 1
        since = max(since, *(sentence.rfind(mark, since, unit.start()) + 1 for mark in "(;:"))
        text = sentence[since : unit.end()]
        text = _BUSINESS_DAY.sub(lambda word: "business" if word.group().isascii() else "arbeitstag", text)
        said = [period for period in parse_periods(text) if period[1] in ("business_days", "werktage")]
        if said and _a_number(sentence[since : unit.start()], unit.group()):
            found.append(_Stated(*said[-1], _kind_of_day(unit.group()), unit.end()))
        since = unit.end()
    return tuple(found)


def _a_number(text: str, unit: str) -> bool:
    """Whether the number in the ``text`` before a word for working days (``unit``) counts them."""
    words = re.findall(r"[^\W_]+", text.casefold())[-8:]
    at = max((at for at, word in enumerate(words) if word.isdecimal() or word in _NUMBER_WORDS), default=None)
    if at is None or _NOT_THE_NUMBER.intersection(words[at + 1 :]):
        return False
    if words[at].isdecimal() or _NUMBER_WORDS[words[at]] > 1:
        return True
    german = re.fullmatch(_UNIT, unit, re.IGNORECASE) is not None
    return not (german and words[at] in ("a", "an")) and not _NO_ONE.intersection(words[max(0, at - 3) : at])


class _Sentence(NamedTuple):
    """A sentence of a page: its paragraph, the periods in working days it states and what it defines."""

    text: str
    paragraph: int
    states: tuple[_Stated, ...]
    defines: list[_Found]


def _about(found: _Found, at: int, page: Sequence[_Sentence]) -> dict[tuple[int, _Stated], bool]:
    """The periods of a page a definition in its sentence ``at`` may be about, by their sentence: ``True`` for the one it
    stands beside, ``False`` for a reason to check only.

    A definition is about the nearest period: the one it stands right behind ("binnen 2 Werktagen (Mo-Fr)"), the one its
    own sentence states, else the one in the sentence before — other definitions, and the closure "diese Tage" point back
    to, may stand between —, else, when it names the period or its kind of day and begins its paragraph, the one in the
    next. A sentence with two periods, one named by its purpose ("die Zahlungsfrist") or another kind of day leaves open
    which is meant; so do periods up to :data:`_NEARBY` sentences away, and any of the kind of day it names. A period
    another one stands between is none of its own: "Wir antworten binnen 10 Arbeitstagen (ohne den 24. Dezember)"."""
    where, own = _nearest(found, at, page)
    here = bool(own) and where == at
    about: dict[tuple[int, _Stated], bool] = {}
    for number, sentence in enumerate(page):
        for period in sentence.states:
            same_kind = found.names in (None, "period", "purpose", period.kind)
            if period in own and number == where:
                sure = found.sure and len(own) == 1 and (here or found.names != "purpose")
                about[number, period] = sure and same_kind
            elif found.beside is not None or (here and number == at):
                continue
            elif here:
                lengths = {other.length for other in own}
                if found.names == period.kind or (found.names == "period" and period.length in lengths):
                    about[number, period] = False
            elif found.names == period.kind or (
                abs(number - at) <= _NEARBY and (same_kind or not any(found.names == p.kind for p in own))
            ):
                about[number, period] = False
    return about


def _nearest(found: _Found, at: int, page: Sequence[_Sentence]) -> tuple[int, Sequence[_Stated]]:
    """The sentence with the period nearest to a definition in the sentence ``at``, and its periods (:func:`_about`)."""
    if page[at].states:
        behind = [
            period for period in page[at].states if found.beside is not None and period.end <= found.beside
        ]
        return at, behind[-1:] or page[at].states

    def passes(number: int) -> bool:
        """Whether a sentence is about days only, as "Sonn- und Feiertage zählen nicht mit" is."""
        text, _, states, defines = page[number]
        clauses = _clauses(text) if len(text) <= _LONGEST_SENTENCE and not states else []
        days = any(clause.has("unit", *_ITEMS) for clause in clauses)
        return not states and (
            bool(defines) or (days and not any(clause.has("unknown") for clause in clauses))
        )

    before = at - 1
    if found.back and not page[before].states:
        before -= 1
    while before >= max(0, at - _BETWEEN) and passes(before):
        before -= 1
    if before >= 0 and page[before].states:
        return before, page[before].states
    begins = before < 0 or page[before].paragraph != page[at].paragraph
    after = at + 1
    while after < min(len(page), at + _BETWEEN) and passes(after):
        after += 1
    if (
        begins
        and found.names is not None
        and after < len(page)
        and page[after].paragraph == page[at].paragraph
    ):
        return after, page[after].states
    return at, ()


def _opening_days(sentences: Iterable[str]) -> set[tuple[int, int]]:
    """The days of the year the letter says a place opens again ("ab dem 04.01. sind wir wieder erreichbar")."""
    return {
        (day.month, day.day)
        for sentence in sentences
        if _AGAIN.search(sentence)
        for start, _, day in date_spans(sentence)
        if _FROM_THEN.search(sentence[max(0, start - 40) : start])
    }


def _read(sentences: list[tuple[int, str]], room: int) -> list[_Sentence]:
    """A page's sentences with what they state and define: ``room`` definitions at most."""
    opening = _opening_days(sentence for _, sentence in sentences)
    texts = ["", *(sentence for _, sentence in sentences), ""]
    page: list[_Sentence] = []
    for at, (paragraph, sentence) in enumerate(sentences):
        defines = _definitions(sentence, texts[at], texts[at + 2])[:room] if room else []
        room -= len(defines)
        for index, found in enumerate(defines):
            ends = [days.last for days in found.left_out if isinstance(days, DaySpan) and days.length > 1]
            if any((last.month, last.day) in opening for last in ends):
                defines[index] = replace(found, unread=True, days_read=False)
        page.append(_Sentence(sentence, paragraph, _stated(sentence), defines))
    return page


def day_definitions(pages: Sequence[PageInput]) -> tuple[DayDefinition, ...]:
    """What the letter's visible text says about the days its periods in working days count, each with the periods it
    may be about (:func:`_about`) and the others of the same length — nothing for a letter without such a period."""
    texts = [_sentences(text) for page in pages if _ANY_UNIT.search(text := _text(page))]
    if not 0 < sum(len(_stated(sentence)) for text in texts for _, sentence in text) <= _MOST:
        return ()
    letter: list[list[_Sentence]] = []
    room = _MOST
    for sentences in texts:
        letter.append(_read(sentences, room))
        room -= sum(len(sentence.defines) for sentence in letter[-1])
    periods = [
        (number, at, period, words)
        for number, page in enumerate(letter)
        for at, sentence in enumerate(page)
        if sentence.states and (words := plain_words(sentence.text))
        for period in sentence.states
    ]
    stated = Counter(period.length for _, _, period, _ in periods)
    found: list[DayDefinition] = []
    for number, page in enumerate(letter):
        for at, sentence in enumerate(page):
            for one in sentence.defines:
                about = {
                    (number, *of): beside
                    for of, beside in _about(one, at, page).items()
                    if one.matters(of[1].unit)
                }
                lengths = {period.length for _, _, period in about}
                defined = tuple(
                    DefinedPeriod(
                        *period.length, words, about.get((on, line, period)), stated[period.length] == 1
                    )
                    for on, line, period, words in periods
                    if period.length in lengths
                )
                if defined:
                    said = (one.words, defined, one.left_out, one.saturdays)
                    found.append(DayDefinition(*said, one.unread, one.unread and one.days_read))
    return tuple(dict.fromkeys(found))
