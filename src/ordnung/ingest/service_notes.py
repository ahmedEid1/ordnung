"""The day a letter was formally served as its server's fuller note writes it (:func:`served_days`), and what a day
beside a delivery word may be instead of the day this letter came (:func:`may_be_another_s`).

Most notes are read by :mod:`ordnung.ingest.stated_days` ("Zugestellt am …", "Zustellung: am … durch …"). Three more are
read here, each only in its usual words; in any other the letter's date stays the start, the earlier one:

* substituted service by name (§ 178, § 180 ZPO): "Ersatzzustellung am Montag, den 14.12.2026: …", "Ersatzzustellung nach
  § 180 ZPO erfolgte am …", "Ersatzzustellung durch Einlegen in den Briefkasten am …";
* the written notice of a deposit: "Die Mitteilung über die Niederlegung wurde am … eingeworfen". The letter counts as
  served that day, not on the day of the deposit nor when it was picked up (§ 181 Abs. 1 S. 4 ZPO);
* this document handed to the person or to someone of their home or business (§§ 177, 178 ZPO): "Das Schriftstück wurde
  am … Ihrer Mitbewohnerin übergeben" — never one the sentence dates ("Der Bescheid vom … wurde am …"), which may be
  another, nor one handed to a person by name or to "dem Ehemann", who may be the other side's.
"""

from __future__ import annotations

import re
from datetime import date

from ordnung.ingest.written_dates import date_spans

#: A weekday before a date, written out or cut short with a full stop ("Samstag, 21.11.2026", "Sa., 21.11.2026").
WEEKDAY = (
    r"(?:(?:montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|monday|tuesday|wednesday|thursday"
    r"|friday|saturday|sunday|(?:mo|di|mi|do|fr|sa|so|mon|tue|wed|thu|fri|sat|sun)\.),?\s*)?"
)
#: "den" or "dem" before a date ("am Donnerstag, dem 17.12.2026"), or "der" in a label's value.
DAY_ARTICLE_S = r"(?:de[mnr]\s+)?"

#: How far (characters) from a day its words are read: a page of dates takes linear time.
_REACH = 170
_ON = rf"\s+am\s+{WEEKDAY}{DAY_ARTICLE_S}$"
#: A time of day after it ("um 10:40 Uhr", ", 10.40 Uhr").
_CLOCK = r"(?:[\s,]*(?:(?:um|gegen)\s+)?\d{1,2}(?:[:.]\d{2})?\s*uhr\b,?)?"
_LAW = r"(?:\s*\(?(?:(?:nach|gemäß|gem\.)\s+)?§[^:;!?\n]{1,40}?ZPO\)?)?"

#: "Ersatzzustellung" at the start of its line or column and what may stand between it and its day …
_SUBSTITUTED = re.compile(
    rf"(?:\n|[ \t]{{3}}|vermerk:)[ \t]*(?:(?:tag|datum)\s+der\s+)?ersatzzustellung{_LAW}(?:\s+erfolgte?)?"
    rf"(?:\s+durch\s+(?!niederlegung)[^.;:!?\d]{{1,80}}?)?(?::|\s+am:?)\s*(?:am\s+)?{WEEKDAY}{DAY_ARTICLE_S}$",
    re.IGNORECASE,
)
#: … and how the note goes on: never "… beginnt die Frist", "… nicht möglich".
_NOTE_GOES_ON = re.compile(
    r"[ \t]*(?:$|[\n:;,.(\-]|(?:um|gegen|durch|an|in|im|bei|nach|gemäß)\b)", re.IGNORECASE
)

#: The notice of a deposit, and how it was left.
_NOTICE = re.compile(
    rf"\b(?:mitteilung|benachrichtigung(?:s\w{{1,12}})?)(?:\s+(?:über|von)\s+(?:die|der)\s+niederlegung)?\s+wurde{_ON}",
    re.IGNORECASE,
)
_NOTICE_LEFT = re.compile(
    rf"{_CLOCK}[^.;:!?\d]{{0,80}}?\b(?:eingeworfen|eingelegt|angeheftet|angebracht|befestigt|hinterlassen|abgegeben)\b"
    r"(?!\s+(?:werden|sein)\b)",
    re.IGNORECASE,
)
#: That the letter's document was deposited at the post office or a court — never "die Arbeit niedergelegt", "im Vertrag
#: niedergelegt".
_DEPOSITED = re.compile(
    r"\b(?:durch|über\s+die)\s+niederlegung\b|\bniederlegung\s+(?:beim?\b|am\b|\d)"
    r"|(?<!arbeit )\bniedergelegt\s+(?:beim?|am)\b|\b(?:post\w{0,10}|amtsgericht)\b[^.;\n]{0,40}\bniedergelegt\b",
    re.IGNORECASE,
)
#: The words for a handover or a receipt: in a letter that was deposited, of the day it was picked up.
_PICKED_UP = re.compile(
    r"\b(?:übergeben|übergabe|ausgehändigt|überreicht|erhalten|empfangen|empfang)\b", re.IGNORECASE
)

#: Who may take the letter, tied to the person it is addressed to: "Ihnen", "Ihrem im Haushalt lebenden Sohn", "der
#: Adressatin".
_TAKER = (
    r"(?:(?-i:Ihnen)(?:\s+(?:selbst|persönlich))?|de[mr]\s+(?:adressat|empfänger)(?:en|in)?"
    r"|(?-i:Ihre[mr])\s+(?:[^\W\d_]{1,24}\s+){0,5}?(?:(?:familien)?angehörige|ehe(?:mann|frau|gatt|partner)|mann|frau"
    r"|lebens(?:gefährt|partner)|mutter|vater|eltern|sohn|tochter|bruder|schwester|mitbewohner|mitarbeiter|beschäftigte"
    r"|angestellte)(?:e?[nr]|in)?)\b"
)
_HANDED = re.compile(
    r"(?<!\w)(?-i:Das|Dieses|Der|Dieser|Die|Diese)\s+(?:schriftstück|umschlag|brief|kündigung|ladung"
    rf"|\w{{0,30}}(?:schreiben|bescheid|beschluss|urteil|verfügung))\s+(?:wurde|ist)(?:\s+(?P<taker>{_TAKER}))?{_ON}",
    re.IGNORECASE,
)
_HANDED_OVER = re.compile(
    rf"{_CLOCK}\s*(?:(?P<taker>{_TAKER})(?:,[^,.;:!?\d]{{1,60}},)?\s+)?(?:persönlich\s+)?"
    r"(?:übergeben|ausgehändigt|überreicht)\b(?!\s+(?:werden|worden\s+sein)\b)",
    re.IGNORECASE,
)

_BOX = r"\b(?:\w{0,20}briefkasten|briefschlitz|\w{0,10}briefeinwurf)"
#: A last day right before the date; something still to be there by it, right after it.
_LAST_DAY = re.compile(
    rf"\b(?:bis|spätestens)(?:\s+(?:bis|spätestens|zum|am))*[\s:]*{WEEKDAY}{DAY_ARTICLE_S}$", re.IGNORECASE
)
_TO_BE_THERE = re.compile(
    r"[^.;:!?]{0,120}?\b(?:zugestellt|zugegangen|übergeben|ausgehändigt|eingeworfen|eingelegt)\s+(?:worden\s+)?sein\b",
    re.IGNORECASE,
)
#: The sender's own letter box or an office's; the service on the party that went to court, or on its lawyer ("dem
#: Klägervertreter"), whose day is not the other party's (§§ 339, 517 ZPO). "Beklagte" and "Antragsgegner" are nearly
#: always the reader.
_OTHER_BOX = re.compile(
    rf"\bunsere[mnrs]?\s+(?:\w{{1,20}}\s+)?{_BOX}"
    rf"|{_BOX}\s+de[rs]\s+(?:\w{{1,20}}\s+)?\w{{0,20}}(?:(?:rathaus|amt|gericht)(?:e?s)?|behörde|verwaltung)\b",
    re.IGNORECASE,
)
_CLAIMANT = re.compile(
    r"(?<!antrag )(?<!auftrag )(?<!betreiben )\b(?:(?:an|für)(?:\s+(?:den|die|das))?|de[mr])\s+(?:\w{1,20}\s+)?"
    r"(?:kläger|antragsteller|gläubiger)",
    re.IGNORECASE,
)
_READER = re.compile(r"\bIhnen\b|\ban\s+Sie\b|\b(?i:beklagte|antragsgegner|schuldner)")
#: Where the next date starts ("12.11.", "12. November"; no time of day, "9.05 Uhr").
_NEXT_DATE = re.compile(r"\d{1,2}\.\s?(?:\d{1,2}\.|[A-ZÄ][a-zä]{2})")
#: The day of a deposit, unless the words before it call it the day of the service or of the notice.
_DEPOSIT_DAY = re.compile(r"\bniedergelegt\b|\bzustellung\s+durch\s+niederlegung\b", re.IGNORECASE)
_SERVED = re.compile(
    r"\b(?:zugestellt|zustell(?:ungs)?(?:datum|tag)|mitteilung|benachrichtigung\w{0,12})\b", re.IGNORECASE
)


def served_days(text: str) -> list[date]:
    """The days the server's notes in a page's visible ``text`` name (see the module)."""
    text = "\n" + text
    deposited = _DEPOSITED.search(text) is not None
    found = []
    for start, end, mention in date_spans(text):
        day = mention.as_date()
        head, tail = text[max(0, start - _REACH) : start], text[end : end + _REACH]
        handed, over = _HANDED.search(head), _HANDED_OVER.match(tail)
        if day is not None and (
            (_SUBSTITUTED.search(head) and _NOTE_GOES_ON.match(tail))
            or (deposited and _NOTICE.search(head) and _NOTICE_LEFT.match(tail))
            or (handed and over and (handed["taker"] or over["taker"]))
        ):
            found.append(day)
    return found


def without_pick_up(texts: list[str]) -> list[str]:
    """A letter's pages with the words for a handover or a receipt read as "picked up" when it was deposited: that day is
    never the day it was served (§ 181 Abs. 1 S. 4 ZPO)."""
    if not any(_DEPOSITED.search(text) for text in texts):
        return texts
    return [_PICKED_UP.sub("abgeholt", text) for text in texts]


def may_be_another_s(cell: str, start: int, end: int, above: str = "") -> bool:
    """Whether the day at ``cell[start:end]``, beside a delivery word, may be something else than the day this letter
    came: a last day (``above``: the line above, which may end in "spätestens"), a delivery to an office or to the
    party that went to court, or the day of a deposit."""
    head, tail = cell[max(0, start - _REACH) : start], cell[end : end + _REACH]
    said = f"{head} {tail}"
    beside = f"{_NEXT_DATE.split(head)[-1]} {_NEXT_DATE.split(tail)[0]}"  # up to another party's date
    return bool(
        _LAST_DAY.search(f"{above[-_REACH:]} {head}")
        or _TO_BE_THERE.match(tail)
        or _OTHER_BOX.search(said)
        or (_CLAIMANT.search(beside) and not _READER.search(beside))
        or (_DEPOSIT_DAY.search(said) and not _SERVED.search(head))
    )
