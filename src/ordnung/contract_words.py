"""What a contract's own words say that its read fields can't (the reading's schema has no field for it).

Read from the contract's name and the sentences quoted for it, by code, each time its terms are built
(:meth:`ordnung.models.Contract.terms`; the eval harness builds them the same way), so contracts filed before
gain them too:

* ``own_let`` — a parking space or garage let on its own: § 573c BGB protects tenants of a home, so the
  contract's own notice counts. Only where the name is a parking space's and nothing else: "Wohnung mit
  Stellplatz" and "Haus mit Garage" are a home's lease, a street ("Garagenstraße 12") is no garage.
  ``own_let_unsure`` — the name has the parking space, but something else beside it (a street or a floor,
  "mit …"), or a quoted sentence speaks of a home: the engine then works out both and keeps the earlier date.
* ``notice_to`` — the end the notice runs to: "zum Ende eines Kalendervierteljahres", "zum Quartalsende", "zum
  Jahresende", or by its days ("zum 31.12. eines jeden Jahres", "zum 30.06. oder 31.12."). Only where a sentence
  joins it to the notice's own period ("drei Monate zum Quartalsende") or to leaving ("Der Austritt ist nur zum
  Jahresende möglich"), never "bis zum Jahresende" and nothing else that happens then ("Die Sonderzahlung wird zum
  Jahresende gezahlt"). One cancellation's day ("Ihre Kündigung zum 31.12. haben wir erhalten") doesn't count. Where
  the reading says "any day", an end counts that is joined to the period, follows "jederzeit" ("jederzeit zum
  Quartalsende kündbar") or is one the words allow leaving at ("Der Austritt ist zum 31.12. möglich", "nur zum 31.12.
  kündigen"), never one that a cancellation only names ("Kündigung zum Jahresende") or that they allow for a reason of
  its own ("Bei Umzug … zum Jahresende möglich"). None where the sentences about
  notice name two ends, a month's end or a 15th, or where that period isn't the one the reading gives ("vier Wochen;
  nach fünf Jahren zwei Monate zum Quartalsende"). A year may be the calendar's ("Kalenderjahr", "31.12.": ``calendar_year``; "30.06."
  alone: ``mid_year``), most often is ("Jahresende": ``year_end``) or may well be the contract's own ("zum Ablauf
  eines Jahres": ``year``). An association's "Geschäftsjahr" may end on any day: ``business_year``, with the last month
  of that year where a sentence of its own gives it (``notice_to_month``: "Das Geschäftsjahr endet am 30. Juni", "vom
  1. Juli bis zum 30. Juni"), and the calendar's where it says so ("Das Geschäftsjahr ist das Kalenderjahr",
  "Geschäftsjahres (31.12.)"), never a day that only stands beside it. It counts only where no sentence gives the notice
  another end.
  ``notice_to_term`` — the end of the contract's own term counts beside it, while notice to that is in time: a sentence
  about notice names it too ("drei Monate zum Ende der Mindestlaufzeit und danach drei Monate zum 31.12."), or the end
  above may be one cancellation's ("Ihre Kündigung zum Jahresende …", "Der Austritt ist zum 31.12. möglich").
* ``notice_left_open`` — the safety rule for every other wording: where a sentence ties leaving to a day of the year or to
  some year's end and isn't one of the few understood in full (:func:`_is_plain`: one end, the notice's own period, and
  words of a short list alone), the days it names as ``(month, day)``, with 31 December. Each may be the contract's end or
  the last day to give notice by; the rules plan them all, keep the earliest and name the others. A new wording needs no
  new pattern here: it is safe unless it is understood.
* ``association`` — membership of an association ("e. V.", "Sportverein", "Satzung"): its statutes set how to
  leave (§ 39 BGB); the consumer rules on contract terms don't apply (§ 310 Abs. 4 BGB). Only a membership: a
  service an "e. V." sells (a home emergency call, a course) is an ordinary contract, so the other party's name
  counts only where the contract is read as a membership or its own words speak of one.
* ``collective_agreement`` — its sentences name one ("Manteltarifvertrag", "tarifliche Kündigungsfrist", "TVöD"): it may
  allow a job's notice of less than four weeks (§ 622 Abs. 4 BGB).
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Iterable, Iterator
from typing import Final, Literal, NamedTuple, TypedDict

from ordnung.ingest.normalize import fold_punctuation, join_hyphenated

NoticeTo = Literal["quarter", "half_year", "mid_year", "calendar_year", "year_end", "year", "business_year"]


class OwnWords(TypedDict):
    """The terms this module reads, by their names in :class:`~ordnung.models.ContractTerms`."""

    own_let: bool
    own_let_unsure: bool
    notice_to: NoticeTo | None
    notice_to_month: int | None
    notice_to_term: bool
    notice_left_open: tuple[tuple[int, int], ...]
    association: bool
    collective_agreement: bool


# ------------------------------------------------------------------------------- a parking space let on its own

_PARKING = re.compile(
    r"\w*(?:stell|park)pl(?:atz|ätze)\w*|\w*garage\w*|\bcarport\w*|\bparking\b|\bcar\s+park\b", re.IGNORECASE
)
#: A street by its name ("Garagenstraße 12", "Lindenweg 4"), also one that is named after a garage — and "Musterdamm 3":
#: never a "Stellplatz 17", a "PKW-Stellplatz" or a "Garagenplatz 3".
_STREET = re.compile(
    r"(?<!\w)(?![\w.-]*(?:stell|park|garagen)platz\b)[\w.-]*(?:straße|strasse|str\.|str\b|weg|gasse|allee|chaussee|ufer|damm"
    r"|promenade|(?<=\w)(?:ring|platz|markt|steig|hof))(?!\w)(?:\s*\d+\s*[a-z]?\b)?|\b\w+\s+(?:street|road|lane|avenue)\b"
    r"|\b(?:am|an\s+der)\s+(?:(?:park|stell|garagen)platz|garagen?)\b(?:\s*\d+)?",
    re.IGNORECASE,
)
_HOME = re.compile(
    r"\w*wohn(?:ung|raum|haus|heim|fläche|gemeinschaft|einheit)\w*|\bwhg\b|(?-i:\bWE)\s*\d|\w*zimmer\w*|\b\w*häuschen\b"
    r"|\b(?:ein|zwei|mehr|reihen|doppel|ferien|land)?(?:familien)?haus(?:es|hälfte)?\b|\bhouses?\b|\bvilla\b|\bloft\b"
    r"|\bbungalow\b|\bmaison?ette\b|\bapp?artements?\b|\bapartments?\b|\bflats?\b|\b(?:bed)?rooms?\b|\bstudio\b|\bhome\b"
    r"|\bWG\b",
    re.IGNORECASE,
)
#: A house that only says where the parking space is ("Garage hinter dem Haus", "parking space behind the house",
#: "Haus 3, Stellplatz 12").
_AT_THE_HOUSE = re.compile(
    r"\b(?:am|an|im|in|vor|hinter|neben|beim|bei|unter|unterm|at|behind|beside|under|in\s+front\s+of|next\s+to)\s+"
    r"(?:(?:dem|der|the|our|your|unserem|ihrem)\s+)?(?:\w*haus(?:es)?|house)\b"
    r"|\bhaus\s+(?:nr\.?\s*)?\d+[a-z]?\b(?!\s+mit\b)",
    re.IGNORECASE,
)
#: … as one named after it does, or a flat's number ("Stellplatz 12, Haus 3", "Stellplatz in der Tiefgarage des Hauses
#: Lindenstraße 4", "Stellplatz 3 (WE 12)").
_ITS_HOUSE = re.compile(r"\b(?:haus(?:es)?|house|wohneinheit|whg|(?-i:WE)\s*\d+)\b", re.IGNORECASE)
#: Something else let with it, or a floor a flat is on ("2. OG links", "3rd floor" — not a car park's "2. UG").
_WITH = re.compile(
    r"\b(?:mit|samt|nebst|inkl|inklusive|einschließlich|incl|including|with|plus)\b|[+&]"
    r"|\b(?:OG|EG|DG|(?:ober|erd|dach)geschoss|etage|stock(?:werk)?|floor|storey)\b",
    re.IGNORECASE,
)

#: Words that make it part of another lease: "nur zusammen mit dem Mietverhältnis", "gehört zu", "part of the lease".
_PART_OF = re.compile(
    r"\bzusammen\s+mit\b|\bbestandteil\b|\bgehör(?:t|en)\s+zu|\bpart\s+of\b|\btogether\s+with\b",
    re.IGNORECASE,
)


def _let(name: str, quotes: Iterable[str]) -> tuple[bool, bool]:
    """``(own_let, own_let_unsure)`` of the module docstring."""
    placed = _AT_THE_HOUSE.sub(" ", _STREET.sub(" ", name))
    parking = _PARKING.search(placed)
    if parking is None:
        return False, False
    placed = placed[: parking.end()] + _ITS_HOUSE.sub(" ", placed[parking.end() :])
    if _HOME.search(placed):
        return False, False
    unsure = (
        placed != name
        or bool(_WITH.search(placed) or _PART_OF.search(placed))
        or any(_HOME.search(quote) or _PART_OF.search(quote) for quote in quotes)
    )
    return not unsure, unsure


# ------------------------------------------------------------------------------------- the end a notice runs to

#: "zum …", "auf das …", "auf den …" — never "bis zum …", which bounds something else …
_TO_THE = r"(?<!bis\s)\b(?:jeweils\s+)?(?:zum|auf\s+das|auf\s+den|per)"
#: … and "vor …", which counts only right after the notice's period ("drei Monate vor Jahresende": :func:`_belongs`).
_TO = rf"(?:{_TO_THE}|\bvor(?:\s+dem)?)\s+(?:(?:jeweiligen|nächsten)\s+)?"
_AHEAD_OF = re.compile(r"vor\b|before\b", re.IGNORECASE)
_OF = r"(?:ende|schluss|ablauf)\s+(?:eines\s+jeden|eines|des|jedes|jeden)\s+(?:(?:jeweiligen|laufenden)\s+)?"
_THE_END_OF = r"\s+the\s+end\s+of\s+(?:a|the|any|each|every)\s+"
_ENGLISH = rf"\b(?:to|at|for|before){_THE_END_OF}"
_END_WORDS: Final[dict[NoticeTo | Literal["month"], str]] = {
    "quarter": rf"{_TO}(?:quartal(?:s(?:ende|schluss))?|{_OF}(?:quartals|(?:kalender)?vierteljahre?s|kalenderquartals))\b"
    rf"|{_ENGLISH}(?:calendar\s+)?quarter\b",
    "half_year": rf"{_TO}(?:halbjahres(?:ende|schluss)|{_OF}(?:kalender)?halbjahre?s)\b"
    rf"|{_ENGLISH}(?:calendar\s+)?half[\s-]year\b",
    "calendar_year": rf"{_TO}(?:kalenderjahres(?:ende|schluss)|{_OF}kalenderjahre?s)\b|{_ENGLISH}calendar\s+year\b",
    "year_end": rf"{_TO}jahres(?:ende|schluss)\b",
    "year": rf"{_TO_THE}\s+(?:(?:jeweiligen|nächsten)\s+)?{_OF}jahre?s\b|\b(?:to|at|for){_THE_END_OF}year\b",
    # a month's end or its middle: the notice's own basis then, never one of the ends above
    "month": rf"{_TO}(?:monats(?:ende|letzten|schluss|mitte)|{_OF}(?:\w+\s+)?\w*monats|(?:15|fünfzehnten|letzten|ultimo)\b\.?)"
    rf"|{_ENGLISH}(?:calendar\s+)?month\b|\b15th\b",
}
_ENDS: Final = {end: re.compile(words, re.IGNORECASE) for end, words in _END_WORDS.items()}
#: The contract's own end as the notice's: "zum Ende der Mindestlaufzeit", "vor Ablauf der Vertragslaufzeit", "vor
#: Ablauf gekündigt".
_TERM_END = re.compile(
    rf"(?:{_TO_THE}|\bvor(?:\s+dem)?)\s+(?:(?:jeweiligen|nächsten)\s+)?(?:(?:ende|schluss|ablauf)\s+(?:der|des|dieser)\s+"
    r"(?:\w+\s+)?(?:\w*laufzeit|vertragsdauer|vertrage?s|vertragsjahres)"
    r"|(?:vertrags|laufzeit)ende)\b|\bvor\s+ablauf\b(?!\s+(?:de[rs]|diese[rs]|eine[rs]|von)\b)"
    r"|\b(?:to|at|before)\s+the\s+end\s+of\s+(?:the|its|each)\s+(?:\w+\s+){0,2}term\b",
    re.IGNORECASE,
)
#: The same ends by their days, without a year: "zum 31.12. eines jeden Jahres", "zum 30.06. bzw. 31.12." …
_DAY = r"\d{1,2}\.\s?(?:\d{1,2}\.|märz\b|juni\b|september\b|dezember\b)(?!\s?\d)"
_AND_DAY = r"(?:\s*(?:,|/|&|\b(?:und|oder|sowie|beziehungsweise|and|or)\b|\bbzw\b\.?|\bu\.))+\s*(?:zum\s+)?"
_DAYS = re.compile(
    rf"{_TO}{_DAY}(?:{_AND_DAY}{_DAY})*(?!{_AND_DAY}\d)"
    r"(?P<yearly>\s+(?:eines\s+jeden|eines|des|jedes|jeden)\s+(?:(?:jeweiligen|laufenden)\s+)?(?:kalender)?jahres\b)?",
    re.IGNORECASE,
)
_MONTHS: Final[dict[str, int]] = {
    "januar": 1,
    "februar": 2,
    "märz": 3,
    "april": 4,
    "mai": 5,
    "juni": 6,
    "juli": 7,
    "august": 8,
    "september": 9,
    "oktober": 10,
    "november": 11,
    "dezember": 12,
}
#: Any day without a year …
_BARE_DAY = re.compile(
    rf"(?<![\d.])(?:0?[1-9]|[12]\d|3[01])\.\s?(?:(?:0?[1-9]|1[0-2])\b(?!\.?\s?\d)|(?:{'|'.join(_MONTHS)})\b(?!\s\d))",
    re.IGNORECASE,
)
#: … and what makes it a bound: "und bis zum 30.09. zu erklären".
_UNTIL = re.compile(r"\bbis\s+(?:(?:spätestens|zum|am)\s+){0,2}$", re.IGNORECASE)
_DAY_IN_DAYS = re.compile(r"(\d{1,2})\.\s?(\d{1,2}|[^\W\d_]+)")
_LAST_DAYS: Final = {(calendar.monthrange(2027, month)[1], month) for month in range(1, 13)} | {(29, 2)}
_DAYS_OF: Final[dict[frozenset[tuple[int, int]], NoticeTo]] = {
    frozenset({(30, 6)}): "mid_year",
    frozenset({(31, 12)}): "calendar_year",
    frozenset({(30, 6), (31, 12)}): "half_year",
    frozenset({(31, 3), (30, 6), (30, 9), (31, 12)}): "quarter",
}

_NUMBERS: Final[dict[str, int]] = {
    word: number
    for number, words in {
        1: "ein eine einem einer einen eines a an one",
        2: "zwei two",
        3: "drei three",
        4: "vier four",
        5: "fünf five",
        6: "sechs six",
        7: "sieben seven",
        8: "acht eight",
        9: "neun nine",
        10: "zehn ten",
        12: "zwölf twelve",
        14: "vierzehn fourteen",
    }.items()
    for word in words.split()
}
_UNITS: Final[dict[str, str]] = {
    "tag": "days",
    "täg": "days",
    "day": "days",
    "woch": "weeks",
    "wöch": "weeks",
    "week": "weeks",
    "monat": "months",
    "month": "months",
}
#: The notice's own period: "drei Monate(n)", "drei (3) Monate", "6 Wochen", "dreimonatiger Frist", "three months'
#: notice" — or "ein Vierteljahr", "vierteljährliche Frist", "ein halbes Jahr".
_PERIOD = re.compile(
    rf"\b(?:(?P<number>\d{{1,3}}|{'|'.join(sorted(_NUMBERS, key=len, reverse=True))})(?:\s*\(\d{{1,3}}\))?"
    r"(?:\s+(?:volle[nr]?\s+|full\s+)?|-?)(?:kalender|calendar\s+)?(?P<unit>tag|täg|day|woch|wöch|week|monat|month)\w*"
    r"|(?:ein(?:e[mnrs])?\s+)?(?:(?P<quarter>vierteljahr\b|vierteljähr(?:ig|lich)\w*(?=\s+(?:kündigungs)?frist))"
    r"|(?:halbe[ns]\s+jahr\b|halbjähr(?:ig|lich)\w*(?=\s+(?:kündigungs)?frist))))",
    re.IGNORECASE,
)
#: The end of an association's year, which may be any month's …
_BUSINESS_YEAR = r"(?:geschäfts|vereins)jahr"
_BUSINESS_YEAR_END = re.compile(
    rf"(?P<to>{_TO})?(?:{_OF}{_BUSINESS_YEAR}e?s|\b{_BUSINESS_YEAR}es(?:ende|schluss))\b", re.IGNORECASE
)
#: … the calendar's where the contract says so: "Das Geschäftsjahr ist das Kalenderjahr", "(= Kalenderjahr)" …
_WHOSE = r"(?:\s+(?:de[rs]|unsere[rs])\s+\w+)?"
_CALENDAR_YEAR_S = r"\(\s*(?:=\s*)?(?:kalenderjahr|31\.\s?(?:12\.?|dezember))\s*\)"
_IS_CALENDAR_YEAR = re.compile(
    rf"{_BUSINESS_YEAR}(?:e?s(?:ende|schluss)?)?{_WHOSE}\s*{_CALENDAR_YEAR_S}|"
    rf"{_BUSINESS_YEAR}(?:e?s(?:ende|schluss)?)?{_WHOSE}"
    r"\s*(?:=|(?:ist|entspricht)\s+(?:das|dem))\s*kalenderjahr\b",
    re.IGNORECASE,
)
#: … or ending on the day a sentence about that year gives: "Geschäftsjahresende ist der 30.06.", "Das Geschäftsjahr endet
#: am 30. Juni", "Geschäftsjahr: 01.07. bis 30.06." — a day only beside it ("Geschäftsjahres (30.09.)") may be the last one
#: to give notice by (:func:`_left_open`) …
_ITS_DAY = rf"(?P<day>\d{{1,2}}\.\s?(?:\d{{1,2}}|{'|'.join(_MONTHS)})\b)"
_OF_A_YEAR = r"(?:\.?\s?\d{4})?(?:\.?\s+(?:eines|jeden|jedes|des)\s+(?:\w+\s+)?\w*jahre?s)?"
_OFTEN = r"(?:(?:jeweils|immer|stets|jedes\s+jahr|am|zum|mit|dem|den|der)\s+)"
_THAT_IS = rf"(?:{_OFTEN}|(?:also|somit)\s+)"
#: The year is what the sentence is about: "Das Geschäftsjahr endet …", "Geschäftsjahr: …" — not "Die Frist zum neuen
#: Geschäftsjahr endet am 30.09.", nor a club's first year, which may be a short one ("Das erste Geschäftsjahr endet …").
_THE_YEAR = (
    r"(?:(?:^|(?<=[.:;(]\s)|(?<=\())(?:(?:das|unser)\s+)?"
    r"|(?<!\bfür\s)(?<!\bauf\s)(?<!\bin\s)(?<!\bum\s)(?<!\büber\s)\b(?:das|unser)\s+)(?:(?:laufende|neue|jeweilige)\s+)?"
)
_YEAR_ENDS_ON = tuple(
    re.compile(words, re.IGNORECASE)
    for words in (
        rf"{_THE_YEAR}{_BUSINESS_YEAR}es(?:ende|schluss){_WHOSE}\s+ist\s+"
        rf"(?:(?:jeweils|immer|stets|am|der)\s+)+{_ITS_DAY}",
        rf"{_THE_YEAR}{_BUSINESS_YEAR}{_WHOSE}(?:\s+\d{{4}}(?:/\d+)?)?\s+endet\s+{_THAT_IS}+{_ITS_DAY}",
        rf"{_BUSINESS_YEAR}(?:es)?{_WHOSE}[^\w.;!?]*(?:\w+\s+){{0,3}}?(?:(?:vom|am|ab)\s+)?0?1\.\s?"
        rf"(?P<from>\d{{1,2}}\b|{'|'.join(_MONTHS)}){_OF_A_YEAR}\.?"
        rf"\s*(?:bis|und\s+endet|[-–])\s*{_THAT_IS}*{_ITS_DAY}",
    )
)
#: … or the day before it starts: "Das Geschäftsjahr beginnt am 1. Juli".
_YEAR_STARTS_ON = re.compile(
    rf"{_THE_YEAR}{_BUSINESS_YEAR}{_WHOSE}\s+(?:beginnt|startet)\s+{_THAT_IS}+{_ITS_DAY}", re.IGNORECASE
)
#: The words that may stand between that period and the end it runs to, in either order.
_JOIN = re.compile(
    r"(?:[\s,:()'’]|\b(?:frist|kündigungsfrist|notice|written|schriftlich\w*|in|textform|jeweils|stets|immer|nur|only|und"
    r"|zwar|mit|with|unter|einhaltung|einer|eines|einem|von|of|vorher|im|voraus|ordentlich|effective|ending|prior|is|given)\b)*",
    re.IGNORECASE,
)
#: Words of a clause about ending the contract — "angekündigt" (a price, a reading of the meters) is none.
_NOTICE = re.compile(
    r"(?<!an)(?<!ange)(?<!anzu)k(?:ü|ue)ndig|kündbar|austritt|austreten|\bnotice\b|cancel|terminat",
    re.IGNORECASE,
)
_PERIOD_LABEL = re.compile(r"\bfrist\b", re.IGNORECASE)
#: What else a clause may date "mit einer Frist von drei Monaten zum …": a price, a payment, a statement.
_OTHER_EVENT = re.compile(
    r"angekündigt|ankündig|abgebucht|abbuch|gezahlt|zahl(?:en|ung|bar)|fällig|preis|miete\b|beitr[aä]g|zins|abrechn|erhöh|änder",
    re.IGNORECASE,
)
#: Leaving itself is what happens at that end: "Der Austritt ist nur zum …", "Kündigung zum …", "kündbar zum …" …
_LEAVING_TO = re.compile(
    r"\b(?:kündigung(?:en)?|austritt|cancellation|termination|kündbar|terminable)(?:\s+(?:ist|sind|is|kann|can|be|nur|only"
    r"|jeweils|erstmals|möglich|zulässig|possible|(?:der\s+)?mitgliedschaft|(?:des\s+)?vertrage?s))*\s*$",
    re.IGNORECASE,
)
#: … never where something else happens on leaving ("bei Kündigung zum …") …
_ON_LEAVING = re.compile(r"\b(?:bei|nach|if|when|on|falls|wenn|sofern)\s+(?:\w+\s+){0,2}$", re.IGNORECASE)
#: … and maybe only the end of one cancellation, refused or received: "Eine Kündigung zum … ist leider nicht möglich",
#: "Ihre Kündigung zum … haben wir erhalten" (but "Ihre Kündigung ist nur zum … möglich" is a rule) …
_REFUSED = re.compile(r"^\s*(?:\w+\s+){0,3}?(?:nicht|not)\b", re.IGNORECASE)
_ONE_S_OWN = re.compile(r"\b(?:ihre[rn]?|your)\s+(?:\w+\s+)?$", re.IGNORECASE)
_POSSIBLE = re.compile(r"^\s*(?:(?:ist|is|nur|only)\s+)*(?:möglich|zulässig|possible)\b", re.IGNORECASE)
#: What the words allow for a reason of its own, not as the rule: "Bei Umzug ist eine Kündigung zum Jahresende möglich"
#: ("bei einer Frist von …" is none).
_FOR_A_REASON = re.compile(
    r"\b(?:bei|wegen|aufgrund|infolge|im\s+falle?|falls|wenn|sofern|nach\s+(?:einer|jeder)\s+\w*(?:erhöhung|änderung|anpassung)"
    r"|if|in\s+case\s+of)\b(?!\s+(?:\w+\s+){0,3}?(?:\w*frist|einhaltung)\b)",
    re.IGNORECASE,
)
_MAY = re.compile(
    r"\b(?:kündbar|terminable|nur|only|jeweils|erstmals|kann|can|möglich|zulässig|possible)\b", re.IGNORECASE
)
#: … or it follows: "zum … kündbar", "zum … gekündigt werden" — one cancellation again in "Sie können … zum … kündigen".
_TO_LEAVE = re.compile(
    r"^\s*(?:(?:schriftlich|ordentlich|ganz|wieder|jederzeit|von\s+beiden\s+seiten)\s+)*"
    r"(?:kündbar|gekündigt\s+werden|(?P<one>kündigen)|austreten|aus(?:zu)?scheiden)\b",
    re.IGNORECASE,
)
#: … unless the words before it make it a rule: "nur zum … kündigen", "Sie können Ihre Mitgliedschaft zum … kündigen",
#: "Mitglieder können zum … kündigen" ("jeweils" belongs to the end itself: :data:`_TO_THE`).
_ALLOWED = re.compile(
    r"\b(?<!nicht\s)(?:nur|stets)\s*$"
    r"|^\s*(?:sie\s+können|(?:(?:das|ein|jedes|alle|die)\s+)?mitglied(?:er)?\s+(?:können|kann))\s+"
    r"(?:(?:ihren?|seine|die|den|diesen)\s+(?:\w*mitgliedschaft|vertrag)\s+)?(?:(?:schriftlich|ordentlich|jederzeit)\s+)*$",
    re.IGNORECASE,
)
#: What a reading of "any day" may rest on where an end follows: "jederzeit zum Quartalsende kündbar".
_ANY_TIME = re.compile(r"\bjederzeit\s*$", re.IGNORECASE)
#: Where a clause ends: not at the full stop of "zum 15. eines Monats", "Nr. 3" or "e. V.", nor before one more day
#: ("zum 30.06. bzw. 31.12.").
_CLAUSE_END = re.compile(
    rf"(?:[;!?]|(?<!\d)(?<!\bNr)(?<!\b\w)\.\s)(?!\s*(?:zum\s+)?{_BARE_DAY.pattern})", re.IGNORECASE
)
#: Where the next sentence starts in such a clause: "… zum 31.12. Der Beitrag ist zum 01.04. fällig."
_NEXT_SENTENCE = re.compile(r"(?<=\d\.\d\d\.)\s(?=[A-ZÄÖÜ])(?!Oder\b|Und\b|Bzw\b)")


def _length(period: re.Match[str]) -> tuple[int, str]:
    """The amount and unit of a :data:`_PERIOD`."""
    if period["unit"] is None:
        return (3 if period["quarter"] else 6), "months"
    number = period["number"].casefold()
    return (int(number) if number.isdigit() else _NUMBERS[number]), _UNITS[period["unit"].casefold()]


class _End(NamedTuple):
    """An end a clause names, where, and whether it is one of every year or term by its own words — not a single day,
    which one cancellation may name ("Kündigung zum 31.12.")."""

    to: NoticeTo | Literal["month"]
    start: int
    stop: int
    rule: bool = True


def _ends_in_words(clause: str) -> Iterator[_End]:
    """The ends a clause names by their words (:data:`_ENDS`)."""
    for end, pattern in _ENDS.items():
        for match in pattern.finditer(clause):
            yield _End(end, match.start(), match.end())


def _ends_of_business_year(clause: str) -> Iterator[_End]:
    """The ends of an association's year that a clause names (:data:`_BUSINESS_YEAR_END`)."""
    for match in _BUSINESS_YEAR_END.finditer(clause):
        if match["to"]:
            yield _End("business_year", match.start(), match.end())


def _month(name: str) -> int:
    return int(name) if name.isdigit() else _MONTHS[name.casefold()]


def _days_in(text: str) -> frozenset[tuple[int, int]]:
    return frozenset((int(day), _month(month)) for day, month in _DAY_IN_DAYS.findall(text))


def _ends_by_day(clause: str) -> Iterator[_End]:
    """The ends a clause names by their days (:data:`_DAYS_OF`) — none of them ("month") where it names another day
    beside them in words that join them some other way ("zum 30.06. (Sommer) oder 31.12. (Winter)")."""
    for match in _DAYS.finditer(clause):
        days = _days_in(match.group())
        others = (
            other
            for other in _BARE_DAY.finditer(clause)
            if not _NEXT_SENTENCE.search(clause, *sorted((match.start(), other.start())))
        )
        beside = any(
            _days_in(other.group()) - days and not _UNTIL.search(clause[: other.start()]) for other in others
        )
        if days in _DAYS_OF or beside:
            to = "month" if beside else _DAYS_OF[days]
            yield _End(to, match.start(), match.end(), rule=len(days) > 1 or match["yearly"] is not None)


def _business_year_ends_in(quotes: Iterable[str]) -> int | None:
    """The month at whose end an association's year ends by its own sentences; ``None`` where they don't say, say two, or
    name a day that is no month's last. A span that is no whole year is none of its own."""
    text = " ".join(". ".join(quotes).split())
    stated: set[int | None] = {12} if _IS_CALENDAR_YEAR.search(text) else set()
    for match in (match for pattern in _YEAR_ENDS_ON for match in pattern.finditer(text)):
        [(day, month)] = _days_in(match["day"])
        start = match.groupdict().get("from")
        if start is None or _month(start) == month % 12 + 1:
            stated.add(month if (day, month) in _LAST_DAYS else None)
    for match in _YEAR_STARTS_ON.finditer(text):
        for day, month in _days_in(match["day"]):
            stated.add((month - 2) % 12 + 1 if day == 1 and month in range(1, 13) else None)
    return stated.pop() if len(stated) == 1 else None


def _joined_to(
    clause: str, start: int, end: int, notice: tuple[int, str] | None
) -> Literal["period", "leaving", "allowed", "cancellation", "another"] | None:
    """What the end named at ``clause[start:end]`` is joined to: the notice's ``period``, one that isn't the contract's
    (``another``: "nach fünf Jahren zwei Monate zum …"), ``leaving`` itself, also as what a member is ``allowed`` ("nur
    zum … kündigen"), maybe only one ``cancellation`` ("Ihre Kündigung zum …") — or none of them (``None``), as "vor …"
    is but right after a period."""
    ahead = bool(_AHEAD_OF.match(clause, start))
    for period in _PERIOD.finditer(clause):
        before, after = period.end() <= start, period.start() >= end and not ahead
        between = clause[period.end() : start] if before else clause[end : period.start()]
        if (before or after) and _JOIN.fullmatch(between):
            return "period" if notice in (None, _length(period)) else "another"
    if ahead:
        return None
    leaving, rest = _LEAVING_TO.search(clause[:start]), clause[end:]
    if leaving is None:
        to_leave = _TO_LEAVE.match(rest)
        if to_leave is None or not to_leave["one"]:
            return None if to_leave is None else "leaving"
        allowed = _ALLOWED.search(clause[:start]) or clause.casefold().startswith("jeweils", start)
        return "allowed" if allowed else "cancellation"
    said = clause[: leaving.start()]
    if _ON_LEAVING.search(said):
        return None
    one = _REFUSED.match(rest) or (_ONE_S_OWN.search(said) and not _POSSIBLE.match(rest))
    return "cancellation" if one else "leaving"


def _may_leave(clause: str, start: int, stop: int) -> bool:
    """Whether the words say that one may leave at the end named at ``clause[start:stop]`` ("Der Austritt ist zum …
    möglich", "nur zum … kündbar"), and don't only name a cancellation's day ("Bestätigung der Kündigung zum …") or
    allow it for a reason (:data:`_FOR_A_REASON`)."""
    said, rest = _LEAVING_TO.search(clause[:start]), clause[stop:]
    if _FOR_A_REASON.search(clause[:start]):
        return False
    return bool(_POSSIBLE.match(rest) or _TO_LEAVE.match(rest) or (said and _MAY.search(said.group())))


def _with_calendar_year(quotes: Iterable[str]) -> list[str]:
    """``quotes`` with a business year's end called the calendar year's."""
    end = re.compile(rf"{_BUSINESS_YEAR_END.pattern}(?:\s*{_CALENDAR_YEAR_S})?", re.IGNORECASE)
    return [end.sub(lambda found: f"{found['to'] or ''}Jahresende", quote) for quote in quotes]


def _notice_to(
    quotes: Iterable[str], notice: tuple[int, str] | None, *, job: bool, dated: bool, any_day: bool
) -> tuple[NoticeTo | None, bool]:
    """The end the contract's notice runs to and whether the contract's own term's end counts too (``notice_to``,
    ``notice_to_term``); no end when its sentences name none, two, or another period's. An end in words comes first
    ("zum Quartalsende, erstmals zum 31.12."), then one by its days, then a business year's. A ``job``'s one day may be a
    dismissal's own ("kündigen wir … zum 30.06."): it says nothing, as one cancellation's never does, nor does a business
    year whose end isn't ``dated``. Where the reading says ``any_day``, an end counts that is joined to the notice's
    period, that follows "jederzeit" ("jederzeit zum Quartalsende kündbar"), or that the words allow leaving at
    (:func:`_may_leave`)."""
    nothing = None, False
    about = [
        clause
        for quote in quotes
        if _NOTICE.search(quote) or _PERIOD_LABEL.search(quote)
        for clause in _CLAUSE_END.split(" ".join(quote.split()))
        if _NOTICE.search(clause) or not _OTHER_EVENT.search(clause)
    ]
    to_term = any(
        _TERM_END.search(sentence) and (_NOTICE.search(sentence) or _PERIOD_LABEL.search(sentence))
        for clause in about
        for sentence in _NEXT_SENTENCE.split(clause)
    )
    another_s = False
    for ends in _EVERY_END:
        if another_s and ends is _ends_by_day:
            continue  # an end in words that isn't the notice's own: no day counts instead of it
        named: set[NoticeTo | Literal["month"]] = set()
        found = False
        for clause in about:
            about_notice = bool(_NOTICE.search(clause))
            for end, start, stop, rule in ends(clause):
                to = _joined_to(clause, start, stop, notice)
                if to == "another" and about_notice:
                    return nothing
                leaving = to in ("leaving", "allowed") or (to == "cancellation" and rule)
                allowed = to == "allowed" or (to == "leaving" and _may_leave(clause, start, stop))
                own = to == "period" or (
                    leaving and (not any_day or allowed or bool(_ANY_TIME.search(clause[:start])))
                )
                if own or (about_notice and not _AHEAD_OF.match(clause, start)):
                    named.add(end)
                found = found or own
                to_term = to_term or (
                    own and (to in ("allowed", "cancellation") or (to == "leaving" and not rule))
                )
        if named:
            [end, *others] = named
            single = ends is _ends_by_day and end in ("mid_year", "calendar_year")
            unread = end == "business_year" and not dated
            if found and not others and end != "month" and not (job and (single or unread)):
                return end, to_term
            if found:
                return nothing
            another_s = True
    return nothing


#: Every way a clause names an end, in the order in which they count.
_EVERY_END: Final = (_ends_in_words, _ends_by_day, _ends_of_business_year)

# ------------------------------------------------------------------------------- words that leave the day open

#: Words of leaving, or of the notice for it: a sentence with one is about it, whatever else happens then …
_LEAVES = re.compile(
    rf"{_NOTICE.pattern}|\bbeend|endigung|\bendet\b|verl[aä]ss|ausscheid|ausschied"
    r"|abmeld|hauptfällig|\b(?:auf|los)?lös(?:en|ung|bar)|\bfrist|\bleav|\bquit|withdraw|\bresign|\bend(?:ed|s)?\b"
    r"|\b(?:nur|only|ausschließlich|lediglich|erst)\b",
    re.IGNORECASE,
)
#: … and one that starts with something else is not: "Den Beitrag buchen wir zum 1. April ab" (but "Er wird zum 30. Juni
#: wirksam, bis dahin ist der Beitrag zu zahlen").
_ABOUT_ANOTHER = re.compile(rf"\W*(?:\w+\W+){{0,3}}\w*(?:{_OTHER_EVENT.pattern})", re.IGNORECASE)
#: Months by their names, German and English, and shortened beside a day ("30. Sept.") — "may" alone is a verb.
_ANY_MONTH: Final = _MONTHS | {
    "january": 1,
    "february": 2,
    "march": 3,
    "june": 6,
    "july": 7,
    "october": 10,
    "december": 12,
}
_SHORT_MONTH: Final = {
    "may": 5,
    "mär": 3,
    "mrz": 3,
    "mar": 3,
    "sept": 9,
    "okt": 10,
    "oct": 10,
    "dez": 12,
    "dec": 12,
} | {name[:3]: month for name, month in _MONTHS.items() if name not in ("märz", "mai", "oktober", "dezember")}
_MONTH_NAMES = "|".join(sorted(_ANY_MONTH, key=len, reverse=True))
_SHORT_NAMES = "|".join(sorted(_SHORT_MONTH, key=len, reverse=True))
#: A day of the year in any of its forms: "30.09.", "30/09", "30. September", "30 Sept.", "September 30th" — or a month
#: alone ("Ende September", "zum ersten Juli").
_ANY_DAY = re.compile(
    rf"(?<![\d./])(?P<day>\d{{1,2}})(?:(?:\.\s?|/(?=\d\d\b))(?P<month>\d{{1,2}})\b|(?:\.|st|nd|rd|th)?\s*(?:of\s+)?(?:(?P<name>{_MONTH_NAMES})s?\b"
    rf"|(?P<short>{_SHORT_NAMES})\b))(?P<year>\.?\s?\d{{4}}|\.\s?\d{{2}}\b)?"
    rf"|\b(?P<first>{_MONTH_NAMES})s?\b(?:\s+(?P<its>\d{{1,2}})(?:st|nd|rd|th)?\b)?(?P<of>,?\s+\d{{4}})?",
    re.IGNORECASE,
)
#: What only starts on such a day: "ab Januar", "seit dem 1. Mai".
_STARTS_ON = re.compile(rf"\b(?:ab|seit|from|since)\s+(?:dem\s+)?(?:{_ANY_DAY.pattern})", re.IGNORECASE)
#: A year or a part of one by its name ("Jahresende", "Vereinsjahr", "Quartal", "Saison") …
_SOME_YEAR = re.compile(
    r"\b\w*(?:j[aä]hr|quart(?:al|er)|saison|season|spielzeit|semester|trimester|silvester)\w*|\byear\w*",
    re.IGNORECASE,
)
#: … but not a number of them, what is paid or bought for one, or the contract's own: "ein weiteres Jahr", "nach Ablauf
#: eines Jahres", "zwei Jahren", "Jahresbeitrag", "Vertragsjahr".
_OWN_YEAR = re.compile(
    r"\b(?:ein(?:em|er)?|\d+|zwölf|erste[nrs]?|zweite[nrs]?|dritte[nrs]?|weitere[nrs]?|one|first|further|another)\s+"
    r"(?:(?:weitere[ns]?|volle[ns]?|ganze[ns]?|halbe[ns]?|further|full|more)\s+)?(?:jahr(?:es)?|years?)\b"
    r"|\bnach\s+(?:ablauf\s+)?eines\s+(?:vollen\s+)?jahres\b|\bjahr\s+\d{4}\b|\b(?:jahren?|years|yearly)\b"
    r"|(?:€|\beuro?|\d)\s*(?:pro|je|im|per|a)\s+(?:jahr|year)\b|(?<!einmal\s)\bjährlich\w*|\b\w*jährig\w*"
    r"|\b(?:jahres|quartals)(?!ende|schluss|ablauf|wechsel|mitte|anfang|beginn|letzten)\w+"
    r"|\b(?:vertrags|versicherungs|mitglieds|mitgliedschafts|miet|abo|abonnements?|lebens|laufzeit|bezugs)jahr\w*"
    r"|\b(?:contract|insurance|membership)\s+year\w*",
    re.IGNORECASE,
)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


#: The few sentences understood in full are made of one end, the notice's own period and these words alone …
_PLAIN_WORDS: Final = frozenset(
    _words(
        "der die das den dem des ein eine einer eines einem einen beide beiden beider seiten parteien von aus mit unter und in "
        "durch bei ihr ihre ihren ihrer sie man kann können ist sind beträgt wird werden muss möglich zulässig wirksam erfolgen "
        "kündigung kündigungen kündigungsfrist kündbar kündigen gekündigt frist einhaltung austritt austreten ordentlich "
        "ordentliche ordentlichen vertrag vertrags vertrages mitgliedschaft mitglied mitglieder mitglieds verein vereins "
        "abonnement abo stellplatz garage carport jederzeit nur jeweils stets schriftlich schriftliche textform danach dann "
        "either party side may can must be is the this a an of by with at any time in writing give given giving notice contract "
        "agreement membership cancel cancelled cancellation terminate terminated termination possible only then s to"
    )
)
#: … and, where the period stands right at that end, the words for giving it: "zum Jahresende mit einer Frist von drei
#: Monaten zu erklären". Alone they may say by when ("Der Austritt ist zum Jahresende zu erklären").
_GIVING_WORDS: Final = _PLAIN_WORDS | frozenset(
    _words("zu erklären erklärt eingehen vorliegen mitteilen reach us prior")
)
#: What such a sentence may start with: "Der Vertrag verlängert sich um ein weiteres Jahr, wenn er nicht …".
_RENEWS_UNLESS = re.compile(
    r"^\s*(?:(?:der|die|das)\s+)?\w+\s+verlängert\s+sich\s+(?:(?:automatisch|stillschweigend|jeweils|danach)\s+)*um\s+"
    r"(?:(?:jeweils|weitere|ein|zwölf|12)\s+)+(?:weitere[sn]?\s+)?(?:jahr|monate),?\s+(?:wenn|sofern|falls)\s+(?:er|sie|es)\s+nicht\b",
    re.IGNORECASE,
)
#: … or say when an association's year ends, and nothing else.
_SAYS_ITS_YEAR = re.compile(
    rf"\W*(?:(?:das|unser)\s+)?{_BUSINESS_YEAR}(?:es(?:ende|schluss))?{_WHOSE}(?:\s+\d{{4}}(?:/\d+)?)?\s*(?:ist|entspricht|endet"
    r"|beginnt|läuft|geht|dauert|:)\s*(?:(?:jeweils|immer|stets|am|vom|der|das|dem|mit|jedes\s+jahr|kalenderjahr|bis|zum|und"
    rf"|endet|eines\s+(?:jeden\s+)?jahres|des\s+(?:folge|nächsten\s+)jahres|{_ANY_DAY.pattern.replace('(?P<', '(?P<_')})\W*)+",
    re.IGNORECASE,
)


def _sentences(quotes: Iterable[str]) -> Iterator[str]:
    for quote in quotes:
        for clause in _CLAUSE_END.split(" ".join(quote.split())):
            yield from _NEXT_SENTENCE.split(clause)


def _names_a_year(sentence: str) -> bool:
    """Whether it names some year's end or a part of a year, not only a number of them or the contract's own."""
    return bool(_SOME_YEAR.search(_OWN_YEAR.sub(" ", _PERIOD.sub(" ", sentence))))


def _days_named(sentence: str) -> Iterator[tuple[int, int]]:
    """The days of the year a sentence names as ``(month, day)``: a month alone by its first and its last, a day with its
    year only beside a year's name ("Vereinsjahr: 01.07.2026 bis 30.06.2027") — and a quarter's or a half-year's ends."""
    for found in _ANY_DAY.finditer(sentence):
        name = (found["name"] or found["short"] or found["first"] or found["month"]).casefold()
        month = int(name) if name.isdigit() else (_ANY_MONTH | _SHORT_MONTH)[name]
        dated = found["year"] or found["of"]
        if month not in range(1, 13) or (dated and not _names_a_year(sentence)):
            continue
        last = calendar.monthrange(2028, month)[1]
        day = found["day"] or found["its"]
        yield from ((month, min(max(int(on), 1), last)) for on in ([day] if day else ["1", str(last)]))
    if re.search(r"quart|viertelj", sentence, re.IGNORECASE):
        yield from ((3, 31), (6, 30), (9, 30))
    elif re.search(r"halbj|half", sentence, re.IGNORECASE):
        yield 6, 30


def _is_plain(sentence: str, to: NoticeTo, notice: tuple[int, str] | None) -> bool:
    """Whether a sentence on leaving is one of the few understood in full: the notice runs to one end, ``to``, and every
    other word is among :data:`_PLAIN_WORDS`."""
    named = [end for ends in _EVERY_END for end in ends(sentence)]
    if not named or {end.to for end in named} != {to}:
        return False
    joined = {_joined_to(sentence, end.start, end.stop, notice) for end in named}
    right_before = {period.end() for period in _PERIOD.finditer(sentence)}
    if any(
        _AHEAD_OF.match(sentence, end.start) and len(sentence[: end.start].rstrip()) not in right_before
        for end in named
    ):
        return False  # "mit sechs Wochen Frist vor dem 30. Juni zu erklären": by that day, or six weeks before it
    rest = _RENEWS_UNLESS.sub(" ", sentence)
    for words in (
        *(sentence[end.start : end.stop] for end in named),
        *(m.group() for m in _TERM_END.finditer(sentence)),
    ):
        rest = rest.replace(words, " ")
    rest = _PERIOD.sub(lambda own: " " if notice in (None, _length(own)) else own.group(), rest)
    known = _GIVING_WORDS if joined == {"period"} else _PLAIN_WORDS
    return joined <= {"period", "leaving", "allowed"} and all(word in known for word in _words(rest))


def _left_open(
    quotes: Iterable[str], to: NoticeTo | None, notice: tuple[int, str] | None, *, year_ends_in: int | None
) -> tuple[tuple[int, int], ...]:
    """The days the notice may run to, or have to be there by, where the quotes tie leaving to a day of the year or to
    some year's end in words that aren't plainly understood: none where every such sentence is (:func:`_is_plain`, or one
    that only says when the business year ends) and they agree on ``to``, the end read. The calendar year's end is always
    one of them."""

    def tied(sentence: str) -> bool:
        """About leaving, or about nothing else that is known — and about the year itself where its end isn't."""
        year = _names_a_year(sentence)
        if _LEAVES.search(sentence):
            return year or any(_days_named(sentence))
        if (
            to == "business_year"
            and year_ends_in is None
            and re.search(_BUSINESS_YEAR, sentence, re.IGNORECASE)
        ):
            return True
        return not _ABOUT_ANOTHER.match(sentence) and (
            year or any(_days_named(_STARTS_ON.sub(" ", sentence)))
        )

    def says_its_year(sentence: str) -> bool:
        if year_ends_in is None or not (to == "business_year" or year_ends_in == 12):
            return False
        its = {
            (year_ends_in % 12 + 1, 1),
            *((month, day) for day, month in _LAST_DAYS if month == year_ends_in),
        }
        return bool(_SAYS_ITS_YEAR.fullmatch(sentence)) and its.issuperset(_days_named(sentence))

    about = [sentence for sentence in _sentences(quotes) if tied(sentence)]
    if to and all(says_its_year(sentence) or _is_plain(sentence, to, notice) for sentence in about):
        return ()
    return (
        tuple(sorted({(12, 31), *(day for sentence in about for day in _days_named(sentence))}))
        if about
        else ()
    )


# ----------------------------------------------------------------------------------- an association's membership

_ASSOCIATION = re.compile(
    r"\be\.\s?V\.|(?<!\w)(?:e\.?V)(?![\w.])|\b\w*verein(?:s|es)?\b|\bvereins(?:mitglied|satzung|beitrag|austritt|jahr)\w*"
    r"|\bsatzung(?:sgemäß)?\w*",
    re.IGNORECASE,
)
_MEMBERSHIP = re.compile(
    r"mitgliedschaft|vereinsmitglied|mitglieds(?:beitrag|beiträge|vertrag|antrag|ausweis)|\bmembership\b|\bsatzung"
    r"|\baustritt|\baustreten\b",
    re.IGNORECASE,
)
_MEMBER_CATEGORIES = ("membership", "gym")
_COLLECTIVE = re.compile(
    r"tarif(?:vertr|lich|werk)|\bcollective\s+(?:\w+\s+)?agreement|(?-i:\b(?:TVöD|TV-[A-ZL]|[BMR]R?TV\b))",
    re.IGNORECASE,
)


def _plain(text: str) -> str:
    """``text`` as these patterns are written: words a line break splits joined, umlauts in one character, and "ı" and
    "İ" (a Turkish text, a bad scan) as the "i" that a pattern which ignores case takes them for."""
    return fold_punctuation(join_hyphenated(text)).replace("ı", "i").replace("İ", "I")


def own_words(
    name: str,
    quotes: Iterable[str],
    party: str | None = None,
    *,
    category: str | None = None,
    notice: tuple[int | None, str | None] = (None, None),
    basis: str | None = None,
) -> OwnWords:
    """What the contract's ``name`` and ``quotes`` (and the other party's name) say (module docstring); ``category``,
    ``notice`` (its period: amount and unit) and ``basis`` (the day it runs to) are what was read for it."""
    name, said = _plain(name), [_plain(quote) for quote in quotes]
    text = "\n".join((name, *said))
    own, unsure = _let(name, said)
    amount, unit = notice
    member = category in _MEMBER_CATEGORIES or bool(_MEMBERSHIP.search(text))
    association = member and bool(_ASSOCIATION.search(f"{text}\n{party or ''}"))
    period = (amount, unit) if amount and unit else None
    month = _business_year_ends_in(said)
    if month == 12:
        said = _with_calendar_year(said)
    to, to_term = _notice_to(
        said, period, job=category == "employment", dated=month is not None, any_day=basis == "any_time"
    )
    return {
        "own_let": own,
        "own_let_unsure": unsure,
        "notice_to": to,
        "notice_to_month": month if to == "business_year" else None,
        "notice_to_term": to_term,
        # an insurance's rules read no end from its words, only its own year (§ 11 VVG): any other is open
        "notice_left_open": _left_open(
            said, None if category == "insurance" else to, period, year_ends_in=month
        ),
        "association": association,
        "collective_agreement": bool(_COLLECTIVE.search(text)),
    }
