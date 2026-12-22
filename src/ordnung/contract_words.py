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
  Jahresende gezahlt"). None where the sentences about notice name two ends, a month's end or a 15th, or where that
  period isn't the one the reading gives ("vier Wochen; nach fünf Jahren zwei Monate zum Quartalsende"). A year may
  be the calendar's ("Kalenderjahr", "31.12.": ``calendar_year``; "30.06." alone: ``mid_year``), most often is
  ("Jahresende", "Ende des Geschäftsjahres": ``year_end``) or may well be the contract's own ("zum Ablauf eines
  Jahres": ``year``).
* ``association`` — membership of an association ("e. V.", "Sportverein", "Satzung"): its statutes set how to
  leave (§ 39 BGB); the consumer rules on contract terms don't apply (§ 310 Abs. 4 BGB). Only a membership: a
  service an "e. V." sells (a home emergency call, a course) is an ordinary contract, so the other party's name
  counts only where the contract is read as a membership or its own words speak of one.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from typing import Final, Literal, TypedDict

NoticeTo = Literal["quarter", "half_year", "mid_year", "calendar_year", "year_end", "year"]


class OwnWords(TypedDict):
    """The terms this module reads, by their names in :class:`~ordnung.models.ContractTerms`."""

    own_let: bool
    own_let_unsure: bool
    notice_to: NoticeTo | None
    association: bool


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
    # an association's financial year is most often the calendar's too
    "year_end": rf"{_TO}(?:jahres(?:ende|schluss)|{_OF}geschäftsjahre?s)\b",
    "year": rf"{_TO_THE}\s+(?:(?:jeweiligen|nächsten)\s+)?{_OF}jahre?s\b|\b(?:to|at|for){_THE_END_OF}year\b",
    # a month's end or its middle: the notice's own basis then, never one of the ends above
    "month": rf"{_TO}(?:monats(?:ende|letzten|schluss|mitte)|{_OF}(?:\w+\s+)?\w*monats|(?:15|fünfzehnten|letzten|ultimo)\b\.?)"
    rf"|{_ENGLISH}(?:calendar\s+)?month\b|\b15th\b",
}
_ENDS: Final = {end: re.compile(words, re.IGNORECASE) for end, words in _END_WORDS.items()}
#: The same ends by their days, without a year: "zum 31.12. eines jeden Jahres", "zum 30.06. oder 31.12." …
_DAY = r"\d{1,2}\.\s?(?:\d{1,2}\.|märz\b|juni\b|september\b|dezember\b)(?!\s?\d)"
_DAYS = re.compile(
    rf"{_TO}{_DAY}(?:(?:\s*(?:,|/|und\b|oder\b))+\s*(?:zum\s+)?{_DAY})*(?!\s*(?:,|/|und\b|oder\b)\s*(?:zum\s+)?\d)"
    r"(?:\s+(?:eines\s+jeden|eines|des|jedes|jeden)\s+(?:(?:jeweiligen|laufenden)\s+)?(?:kalender)?jahres\b)?",
    re.IGNORECASE,
)
_DAY_IN_DAYS = re.compile(r"(\d{1,2})\.\s?(\d{1,2}|[^\W\d_]+)")
_MONTHS = {"märz": 3, "juni": 6, "september": 9, "dezember": 12}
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
#: … or it follows: "zum … kündbar", "zum … gekündigt werden".
_TO_LEAVE = re.compile(
    r"^\s*(?:(?:schriftlich|ordentlich|ganz|wieder|jederzeit|von\s+beiden\s+seiten)\s+)*(?:kündbar|gekündigt\s+werden|kündigen"
    r"|austreten|aus(?:zu)?scheiden)\b",
    re.IGNORECASE,
)
#: Where a clause ends: not at the full stop of "zum 15. eines Monats", "Nr. 3" or "e. V.".
_CLAUSE_END = re.compile(r"[;!?]|(?<!\d)(?<!\bNr)(?<!\b\w)\.\s", re.IGNORECASE)


def _length(period: re.Match[str]) -> tuple[int, str]:
    """The amount and unit of a :data:`_PERIOD`."""
    if period["unit"] is None:
        return (3 if period["quarter"] else 6), "months"
    number = period["number"].casefold()
    return (int(number) if number.isdigit() else _NUMBERS[number]), _UNITS[period["unit"].casefold()]


def _ends_in_words(clause: str) -> Iterator[tuple[NoticeTo | Literal["month"], int, int]]:
    """The ends a clause names by their words (:data:`_ENDS`), and where."""
    for end, pattern in _ENDS.items():
        for match in pattern.finditer(clause):
            yield end, match.start(), match.end()


def _ends_by_day(clause: str) -> Iterator[tuple[NoticeTo | Literal["month"], int, int]]:
    """The ends a clause names by their days (:data:`_DAYS_OF`), and where."""
    for match in _DAYS.finditer(clause):
        days = frozenset(
            (int(day), int(month) if month.isdigit() else _MONTHS[month.casefold()])
            for day, month in _DAY_IN_DAYS.findall(match.group())
        )
        if days in _DAYS_OF:
            yield _DAYS_OF[days], match.start(), match.end()


def _belongs(clause: str, start: int, end: int, notice: tuple[int, str] | None) -> bool | None:
    """Whether the end named at ``clause[start:end]`` is the notice's: joined to its period, or to leaving itself
    (never "vor …", which only a period right before it makes the notice's).
    ``None`` when it is joined to a period that isn't the contract's ("nach fünf Jahren zwei Monate zum …")."""
    ahead = bool(_AHEAD_OF.match(clause, start))
    for period in _PERIOD.finditer(clause):
        before, after = period.end() <= start, period.start() >= end and not ahead
        between = clause[period.end() : start] if before else clause[end : period.start()]
        if (before or after) and _JOIN.fullmatch(between):
            return notice in (None, _length(period)) or None
    if ahead:
        return False
    leaving = _LEAVING_TO.search(clause[:start])
    if leaving is not None:
        return not _ON_LEAVING.search(clause[: leaving.start()])
    return bool(_TO_LEAVE.match(clause[end:]))


def _notice_to(quotes: Iterable[str], notice: tuple[int, str] | None, *, job: bool) -> NoticeTo | None:
    """The end the contract's notice runs to; ``None`` when its sentences name none, two, or another period's. An end
    in words comes first ("zum Quartalsende, erstmals zum 31.12."); by days only where no sentence has one. A
    ``job``'s one day may be a dismissal's own ("kündigen wir … zum 30.06."): it says nothing."""
    about = [
        clause
        for quote in quotes
        if _NOTICE.search(quote) or _PERIOD_LABEL.search(quote)
        for clause in _CLAUSE_END.split(" ".join(quote.split()))
        if _NOTICE.search(clause) or not _OTHER_EVENT.search(clause)
    ]
    for ends in (_ends_in_words, _ends_by_day):
        named: set[NoticeTo | Literal["month"]] = set()
        found = False
        for clause in about:
            about_notice = bool(_NOTICE.search(clause))
            for end, start, stop in ends(clause):
                own = _belongs(clause, start, stop, notice)
                if own or (about_notice and not _AHEAD_OF.match(clause, start)):
                    named.add(end)
                if own is None and about_notice:
                    return None
                found = found or bool(own)
        if named:
            [end, *others] = named
            single = ends is _ends_by_day and end in ("mid_year", "calendar_year")
            return end if found and not others and end != "month" and not (job and single) else None
    return None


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


def own_words(
    name: str,
    quotes: Iterable[str],
    party: str | None = None,
    *,
    category: str | None = None,
    notice: tuple[int | None, str | None] = (None, None),
) -> OwnWords:
    """What the contract's ``name`` and ``quotes`` (and the other party's name) say (module docstring); ``category``
    and ``notice`` (its period: amount and unit) are what was read for it."""
    said = list(quotes)
    text = "\n".join((name, *said))
    own, unsure = _let(name, said)
    amount, unit = notice
    member = category in _MEMBER_CATEGORIES or bool(_MEMBERSHIP.search(text))
    return {
        "own_let": own,
        "own_let_unsure": unsure,
        "notice_to": _notice_to(
            said, (amount, unit) if amount and unit else None, job=category == "employment"
        ),
        "association": member and bool(_ASSOCIATION.search(f"{text}\n{party or ''}")),
    }
