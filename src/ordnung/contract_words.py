"""What a contract's own words say that its read fields can't (the reading's schema has no field for it).

Read from the contract's name and the sentences quoted for it, by code, each time its terms are built
(:meth:`ordnung.models.Contract.terms`; the eval harness builds them the same way), so contracts filed before
gain them too:

* ``own_let`` — a parking space or garage let on its own: § 573c BGB protects tenants of a home, so the
  contract's own notice counts. Only where the name says so and neither name nor quotes speak of a home
  ("Wohnung mit Stellplatz" is a flat's lease).
* ``notice_to`` — the end the notice runs to: "zum Ende eines Kalendervierteljahres", "zum Quartalsende", "zum
  Jahresende". Only in a sentence about notice, and none where the sentences name two.
* ``association`` — membership of an association ("e. V.", "Sportverein", "Satzung"): its statutes set how to
  leave (§ 39 BGB); the consumer rules on contract terms don't apply (§ 310 Abs. 4 BGB).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Literal, TypedDict

NoticeTo = Literal["quarter", "half_year", "year"]


class OwnWords(TypedDict):
    """The terms this module reads, by their names in :class:`~ordnung.models.ContractTerms`."""

    own_let: bool
    notice_to: NoticeTo | None
    association: bool


_PARKING = re.compile(
    r"\w*(?:stell|park)pl(?:atz|ätze)\w*|\w*garage\w*|\bcarport\w*|\bparking\b|\bcar\s+park\b", re.IGNORECASE
)
_HOME = re.compile(
    r"\w*wohn(?:ung|raum|haus|heim|fläche|gemeinschaft)\w*|\w*zimmer\w*|\b(?:ein|zwei|mehr)familienhaus\w*"
    r"|\b(?:reihen|doppel)haus\w*|\bapp?artements?\b|\bapartments?\b|\bflats?\b|\b(?:bed)?rooms?\b|\bstudio\b|\bhome\b"
    r"|\bWG\b",
    re.IGNORECASE,
)
_ASSOCIATION = re.compile(
    r"\be\.\s?V\.|(?<!\w)(?:e\.?V)(?![\w.])|\b\w*verein(?:s|es)?\b|\bvereins(?:mitglied|satzung|beitrag|austritt)\w*"
    r"|\bsatzung(?:sgemäß)?\w*",
    re.IGNORECASE,
)
_NOTICE = re.compile(r"kündig|kuendig|austritt|austreten|\bnotice\b|cancel|terminat|\bfrist\b", re.IGNORECASE)
_NOTICE_TO: dict[NoticeTo, re.Pattern[str]] = {
    "quarter": re.compile(
        r"\b(?:zum|auf\s+das|auf\s+den)\s+(?:quartals(?:ende|schluss)|(?:ende|schluss|ablauf)\s+(?:eines|des|jedes|jeden|eines"
        r"\s+jeden)\s+(?:jeweiligen\s+|laufenden\s+)?(?:quartals|(?:kalender)?vierteljahre?s|kalenderquartals))"
        r"|\bto\s+the\s+end\s+of\s+(?:a|the|any|each|every)\s+(?:calendar\s+)?quarter\b",
        re.IGNORECASE,
    ),
    "half_year": re.compile(
        r"\b(?:zum|auf\s+das|auf\s+den)\s+(?:halbjahres(?:ende|schluss)|(?:ende|schluss|ablauf)\s+(?:eines|des|jedes|jeden|eines"
        r"\s+jeden)\s+(?:jeweiligen\s+|laufenden\s+)?(?:kalender)?halbjahre?s)"
        r"|\bto\s+the\s+end\s+of\s+(?:a|the|any|each|every)\s+(?:calendar\s+)?half[\s-]year\b",
        re.IGNORECASE,
    ),
    "year": re.compile(
        r"\b(?:zum|auf\s+das|auf\s+den)\s+(?:(?:kalender)?jahres(?:ende|schluss)|(?:ende|schluss|ablauf)\s+(?:eines|des|jedes|jeden"
        r"|eines\s+jeden)\s+(?:jeweiligen\s+|laufenden\s+)?(?:kalender)?jahre?s)"
        r"|\bto\s+the\s+end\s+of\s+(?:a|the|any|each|every)\s+calendar\s+year\b",
        re.IGNORECASE,
    ),
}


def _notice_to(quotes: Iterable[str]) -> NoticeTo | None:
    """The end the contract's notice runs to; ``None`` when its sentences name none, or two."""
    named = {
        end
        for quote in quotes
        if _NOTICE.search(quote)
        for end, pattern in _NOTICE_TO.items()
        if pattern.search(quote)
    }
    return named.pop() if len(named) == 1 else None


def own_words(name: str, quotes: Iterable[str], party: str | None = None) -> OwnWords:
    """What the contract's ``name`` and ``quotes`` (and the other party's name) say (module docstring)."""
    said = list(quotes)
    text = "\n".join((name, *said))
    return {
        "own_let": bool(_PARKING.search(name)) and not _HOME.search(text),
        "notice_to": _notice_to(said),
        "association": bool(_ASSOCIATION.search(f"{text}\n{party or ''}")),
    }
