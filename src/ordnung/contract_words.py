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
  of that year where a sentence gives it (``notice_to_month``: "Geschäftsjahres (30.06.)", "Das Geschäftsjahr endet am
  30. Juni", "vom 1. Juli bis zum 30. Juni"), and the calendar's where it says so ("Das Geschäftsjahr ist das
  Kalenderjahr", "Geschäftsjahres (31.12.)"), never the day to give notice by ("Die Kündigung zum Geschäftsjahresende
  ist zum 30.09. zu erklären") or a fee's. It counts only where no sentence gives the notice another end.
  ``notice_to_month_unsure`` — only a day beside that end says so ("vier Wochen vor Ende des Geschäftsjahres (30.11.)"):
  it may be the last day to give notice for 31 December instead, and the engine plans both where that is near.
  ``notice_to_term`` — the end of the contract's own term counts beside it, while notice to that is in time: a sentence
  about notice names it too ("drei Monate zum Ende der Mindestlaufzeit und danach drei Monate zum 31.12."), or the end
  above may be one cancellation's ("Ihre Kündigung zum Jahresende …", "Der Austritt ist zum 31.12. möglich") — or a
  club's sentence on leaving names that end in words the patterns here don't join to leaving ("Austritte nimmt der
  Vorstand nur zum Jahresende an"): the rules then keep the earlier day and name the other.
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
    notice_to_month_unsure: bool
    notice_to_term: bool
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
_IS_CALENDAR_YEAR = re.compile(
    rf"{_BUSINESS_YEAR}(?:e?s(?:ende|schluss)?)?{_WHOSE}"
    r"(?:\s*\((?:\s*=)?|\s*(?:=|(?:ist|entspricht)\s+(?:das|dem)))\s*kalenderjahr\b",
    re.IGNORECASE,
)
#: … or ending on the day it gives: right beside that end, "zum Ende des Geschäftsjahres (30.06.)" (a bracket that holds
#: the day alone: "(30.04. fällig)" is a fee's) or "…, also zum 30. Juni" where only what :data:`_LEAVES_AT` names
#: follows; "Geschäftsjahresende ist der 30.06.", "Das Geschäftsjahr endet am 30. Juni", "Geschäftsjahr: 01.07. bis
#: 30.06." — never the day by which to give notice ("Die Kündigung zum Geschäftsjahresende ist zum 30.09. zu erklären") …
_ITS_DAY = rf"(?P<day>\d{{1,2}}\.\s?(?:\d{{1,2}}|{'|'.join(_MONTHS)})\b)"
_OF_A_YEAR = r"(?:\.?\s?\d{4})?(?:\.?\s+(?:eines|jeden|jedes|des)\s+(?:\w+\s+)?\w*jahre?s)?"
_OFTEN = r"(?:(?:jeweils|immer|stets|jedes\s+jahr|am|zum|mit|dem|den|der)\s+)"
_THAT_IS = rf"(?:{_OFTEN}|(?:also|somit)\s+)"
_ITS_END = (
    r"(?<!\bnach\s)(?<!\bnach\sdem\s)"
    rf"(?:\b(?:ende|\w*schluss|ablauf)\s+(?:de[rs]|eines|jede[ns]|unseres)\s+(?:\w+\s+)?{_BUSINESS_YEAR}e?s"
    rf"|{_BUSINESS_YEAR}es(?:ende|schluss)){_WHOSE}"
)
_LEAVES_AT = (
    r"(?=[.,;)\s]*(?:$|(?-i:[A-ZÄÖÜ])|(?:(?:nur|mit|unter|bei)\s+(?:\w+\s+){0,8}?)?"
    r"(?:möglich|zulässig|kündbar|wirksam|erfolgen|gekündigt\s+werden|kündigen|austreten|ausscheiden)\b(?!\s+zu\b)"
    r"|(?:mit|unter)\s+(?:\w+\s+){1,5}?\w*frist\s*(?:[.,;)]|$)))"
)
#: The year is what the sentence is about: "Das Geschäftsjahr endet …", "Geschäftsjahr: …" — not "Die Frist zum neuen
#: Geschäftsjahr endet am 30.09.", nor a club's first year, which may be a short one ("Das erste Geschäftsjahr endet …").
_THE_YEAR = (
    r"(?:(?:^|(?<=[.:;(]\s)|(?<=\())(?:(?:das|unser)\s+)?"
    r"|(?<!\bfür\s)(?<!\bauf\s)(?<!\bin\s)(?<!\bum\s)(?<!\büber\s)\b(?:das|unser)\s+)(?:(?:laufende|neue|jeweilige)\s+)?"
)
#: A day that stands only beside that year's end: it may be the one to give notice by ("vier Wochen vor Ende des
#: Geschäftsjahres (30.11.)"), so the rules engine plans both where the two days are near each other.
_BESIDE_ITS_END = tuple(
    re.compile(words, re.IGNORECASE)
    for words in (
        rf"(?:{_ITS_END}|{_BUSINESS_YEAR}{_WHOSE})\s*\(\s*(?:=\s*)?{_OFTEN}*{_ITS_DAY}{_OF_A_YEAR}\.?\s*\)",
        rf"{_ITS_END}(?:,?\s+|\s*\(\s*){_THAT_IS}+{_ITS_DAY}{_OF_A_YEAR}{_LEAVES_AT}",
    )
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
    r"angekündigt|ankündig|abgebucht|abbuch|gezahlt|zahl(?:en|ung|bar)|fällig|preis|miete\b|beitr[aä]g|abrechn|erhöh|änder",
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
#: Words of a club's sentence on leaving, whatever their grammar ("Die Mitgliedschaft kann nur zum Jahresende beendet
#: werden") …
_ENDING_IT = re.compile(rf"{_NOTICE.pattern}|\bbeend", re.IGNORECASE)
#: … and what makes the end in it no rule: a letter on this person's own cancellation.
_ITS_OWN_LETTER = re.compile(
    r"\b(?:ihre[rn]?|your)\s+(?:\w+\s+)?(?:kündigung|austritt|cancellation)", re.IGNORECASE
)
_ONLY = re.compile(r"\b(?:nur|only|ausschließlich|lediglich|erst)\b", re.IGNORECASE)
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


def _business_year_ends_in(quotes: Iterable[str]) -> tuple[int | None, bool]:
    """The month at whose end an association's year ends by its own sentences, and whether only a day beside that end
    says so (:data:`_BESIDE_ITS_END`); no month where they don't say, say two, or name a day that is no month's last.
    A span that is no whole year is none of its own."""
    text = " ".join(". ".join(quotes).split())
    stated: set[int | None] = {12} if _IS_CALENDAR_YEAR.search(text) else set()
    beside: set[int | None] = set()
    for patterns, months in ((_YEAR_ENDS_ON, stated), (_BESIDE_ITS_END, beside)):
        for match in (match for pattern in patterns for match in pattern.finditer(text)):
            [(day, month)] = _days_in(match["day"])
            start = match.groupdict().get("from")
            if start is None or _month(start) == month % 12 + 1:
                months.add(month if (day, month) in _LAST_DAYS else None)
    for match in _YEAR_STARTS_ON.finditer(text):
        for day, month in _days_in(match["day"]):
            stated.add((month - 2) % 12 + 1 if day == 1 and month in range(1, 13) else None)
    months = stated | beside
    return (months.pop(), not stated) if len(months) == 1 else (None, False)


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


def _may_be_a_rule(clause: str, start: int, stop: int) -> bool:
    """Whether a club's clause on leaving that names an end at ``clause[start:stop]`` may say when a member can leave,
    in words :func:`_joined_to` doesn't know: not where something else happens then or on leaving, not one person's own
    cancellation — nor what is allowed for a reason, without an "only"."""
    before = clause[:start]
    leaving = _LEAVING_TO.search(before)
    if (
        not _ENDING_IT.search(clause)
        or _OTHER_EVENT.search(clause)
        or _ITS_OWN_LETTER.search(clause)
        or _REFUSED.match(clause[stop:])
        or (leaving and _ON_LEAVING.search(clause[: leaving.start()]))
    ):
        return False
    return not _FOR_A_REASON.search(before) or bool(_ONLY.search(before))


def _notice_to(
    quotes: Iterable[str], notice: tuple[int, str] | None, *, job: bool, club: bool, any_day: bool
) -> tuple[NoticeTo | None, int | None, bool, bool]:
    """The end the contract's notice runs to, the month a business year ends in and whether only a day beside that end
    says so, and whether the contract's own term's end counts too (``notice_to``, ``notice_to_month``,
    ``notice_to_month_unsure``, ``notice_to_term``); no end when its sentences name none, two, or another period's. An end in words comes first ("zum Quartalsende, erstmals zum 31.12."), then one by its days, then
    a business year's. A ``job``'s one day may be a dismissal's own ("kündigen wir … zum 30.06."): it says nothing, as
    one cancellation's never does, nor does a business year whose end isn't given. Where the reading says ``any_day``,
    an end counts that is joined to the notice's period, that follows "jederzeit" ("jederzeit zum Quartalsende kündbar"),
    or that the words allow leaving at (:func:`_may_leave`). A ``club``'s one end that no such words join to leaving
    ("Der Austritt aus dem Verein ist nur zum Jahresende möglich") counts beside its term's (:func:`_may_be_a_rule`)."""
    nothing = None, None, False, False
    quotes = list(quotes)
    month, unsure = _business_year_ends_in(quotes)
    if month == 12:
        quotes = [
            _BUSINESS_YEAR_END.sub(lambda end: f"{end['to'] or ''}Jahresende", quote) for quote in quotes
        ]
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
    perhaps: set[NoticeTo | Literal["month"]] = set()
    for ends in (_ends_in_words, _ends_by_day, _ends_of_business_year):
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
                if (
                    club
                    and (to is None or _ONLY.search(clause[:start]))
                    and _may_be_a_rule(clause, start, stop)
                ):
                    perhaps.add(end)
                to_term = to_term or (
                    own and (to in ("allowed", "cancellation") or (to == "leaving" and not rule))
                )
        if named:
            [end, *others] = named
            single = ends is _ends_by_day and end in ("mid_year", "calendar_year")
            unread = end == "business_year" and month is None
            if found and not others and end != "month" and not (job and (single or unread)):
                of_its_own = end == "business_year"
                return end, month if of_its_own else None, unsure and of_its_own, to_term
            if found:
                return nothing
            another_s = True
    if len(perhaps) == 1:
        [end] = perhaps
        if end != "month":
            of_its_own = end == "business_year"
            return end, month if of_its_own else None, unsure and of_its_own, True
    return nothing


# ----------------------------------------------------------------------------------- an association's membership

_ASSOCIATION = re.compile(
    r"\be\.\s?V\.|(?<!\w)(?:e\.?V)(?![\w.])|\b\w*verein(?:s|es)?\b|\bvereins(?:mitglied|satzung|beitrag|austritt)\w*"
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
    to, month, month_unsure, to_term = _notice_to(
        said,
        (amount, unit) if amount and unit else None,
        job=category == "employment",
        club=association,
        any_day=basis == "any_time",
    )
    return {
        "own_let": own,
        "own_let_unsure": unsure,
        "notice_to": to,
        "notice_to_month": month,
        "notice_to_month_unsure": month_unsure,
        "notice_to_term": to_term,
        "association": association,
        "collective_agreement": bool(_COLLECTIVE.search(text)),
    }
