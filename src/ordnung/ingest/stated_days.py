"""The days a letter states for its own posting and delivery, found by code in its text.

**Posting** — "Zur Post gegeben am 14.05.2025", "Tag der Aufgabe zur Post 24.06.2025". A posted decision
counts as notified on the 4th day after it was *posted* (§ 122 Abs. 2 Nr. 1 AO, § 41 Abs. 2 VwVfG, § 37 Abs. 2
SGB X: "nach der Aufgabe zur Post"), not after the date printed on it. Without a stated posting day the
letter's date is the stand-in: the real posting day can only be the same or later. An authority that prints
the day it handed the letter to the post states that later day itself, and a deadline counted from its own
statement is the legal one (``docs/deadline-rules.md``, *Posting day*).

**Delivery** — "Zugestellt am 23.11.2026", "Zustellvermerk: am 23.11.2026 in den Briefkasten eingelegt",
"Durch Boten am 19.11.2026 um 10:20 Uhr in Ihren Briefkasten eingeworfen". A formally served court order's
periods run from its service (§ 692 Abs. 1 Nr. 3, § 339 Abs. 1 ZPO), a private declaration's from its arrival
(§ 130 BGB): the day the server wrote on the envelope, or the messenger on the letter, is that day. Without
one the letter's date is the stand-in (the earliest plausible start) and the to-do asks for the day on the
yellow envelope; a letter that states it needs no such question (``docs/deadline-rules.md``, *Delivery day*).

:func:`stated_posting_days` and :func:`stated_delivery_days` find such statements in code, on the letter's own
visible text (a photo's transcript), never in its hidden text. A posting day is a posting word as a label or in
a sentence, and one date right beside it —

* after it, with only "am", a colon or a weekday between, on its line or the next one (an info block's label
  over its value): "Zur Post gegeben am 14.05.2025", "Aufgabe zur Post" / "Samstag, 21.11.2026",
  "Tag der Aufgabe zur Post: 24.06.2025", "Versandt am" / "Samstag, 21.11.2026", "Absendetag 20.11.2026",
  "Date of posting: 3 March 2026";
* or before it, after "am": "Dieser Bescheid wurde am 02.01.2026 zur Post gegeben", "am 20.11.2026 abgesandt".

Never the rule a remedy notice explains ("am vierten Tag nach (der) Aufgabe zur Post", "nachdem der Bescheid zur
Post gegeben wurde", "nach dem Versand": no date beside it, and a posting word after "nach" is the rule's). A
company's shipment ("Ihre Bestellung wurde am … versandt") has no deemed delivery, so its date is never counted
from (:func:`ordnung.rules.deadlines.from_arrival`).

A delivery day is a delivery word — "zugestellt", "Zustellvermerk", "Zustell(ungs)datum", "Tag/Datum der
Zustellung", "Zustellung durch", "Einwurf in", or a letter box it was put in ("in Ihren Briefkasten
eingeworfen", "in den Hausbriefkasten eingelegt", "bei Ihnen eingeworfen") — in one cell of the page (a line, or
one column of a laid-out line) with exactly one date, written as the day it happened: after "am" (or "on"), a
colon, the delivery word itself, or alone ("22.02.2027 zugestellt"); or, for a label that ends its cell
("Zugestellt am"), the one date-only cell of the next line. Never the rule a remedy notice explains ("zwei Wochen
nach dem Tag der Zustellung", "seit Zustellung", "ab dem Tag, an dem Ihnen dieser Bescheid zugestellt wurde":
a delivery word after "nach", "seit", "ab", "binnen" or "innerhalb", or in a relative clause), a delivery
that is yet to come ("wird Ihnen am … zugestellt", "zugestellt werden"), nor another document's ("den Ihnen am
28.10.2026 zugestellten Mahnbescheid", "Der Mahnbescheid vom 16.10.2026 ist Ihnen zugestellt worden": the date
follows "vom", or the cell has a second date).

The engine counts from a found day only within a span after the letter's date — a posting day after it and at
most :data:`~ordnung.rules.deadlines.POSTING_DAY_SPAN` days later, a delivery day on it or at most
:data:`~ordnung.rules.deadlines.DELIVERY_DAY_SPAN` days later, which an earlier document's date never is — and
only when the reading names that day or none (:func:`ordnung.rules.deadlines.stated_posting_day`,
:func:`~ordnung.rules.deadlines.stated_delivery_day`): finding is code's, the date the period runs from is the
letter's own.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from datetime import date

from ordnung.ingest.normalize import fold_punctuation, join_hyphenated
from ordnung.ingest.verify import PageInput
from ordnung.ingest.written_dates import date_spans

_WEEKDAY = (
    r"(?:(?:montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|monday|tuesday|wednesday|thursday"
    r"|friday|saturday|sunday),?\s*)?"
)
#: Words that name the day a letter was handed to the post.
_CUE = re.compile(
    r"\b(?:(?:tag|datum)\s+der\s+)?(?:aufgabe\s+zur\s+post|postaufgabe)\b"
    r"|\bzur\s+post\s+(?:gegeben|aufgegeben)\b"
    r"|\b(?:absende|postausgangs?|versand)(?:tag|datum)\b|\btag\s+der\s+(?:absendung|versendung)\b"
    r"|\b(?:abgesandt|versandt|versendet)\b"
    r"|\bdate\s+of\s+posting\b|\b(?:date\s+)?posted(?:\s+on)?\b",
    re.IGNORECASE,
)
#: Between a posting word and its date: "am", "vom", a colon or a dash, a weekday, "den" — and at most one line
#: break (an info block's label over its value).
_BETWEEN_AFTER = re.compile(
    rf"^[ \t]*(?::|-|am|vom|on)?[ \t]*\n?[ \t]*(?:am|on)?[ \t]*{_WEEKDAY}(?:den[ \t]+)?$", re.IGNORECASE
)
#: Before a posting word, its date after "am": "wurde am 02.01.2026 zur Post gegeben".
_BETWEEN_BEFORE = re.compile(rf"\b(?:am|on)\s+{_WEEKDAY}(?:den\s+)?$", re.IGNORECASE)
#: A posting word after "nach" is the rule the notice explains ("am vierten Tag nach (der) Aufgabe zur Post").
_RULE_BEFORE = re.compile(r"\bnach(?:dem)?\s+(?:\w+\s+){0,4}$", re.IGNORECASE)
#: How far (characters) a date may stand from its posting word.
_REACH = 48
#: Where one column of a laid-out line ends and the next begins (three spaces or more, as in
#: :mod:`ordnung.ingest.gaps`): an info block beside the address field shares its lines.
_CELLS = re.compile(r"[ \t]{3,}")
#: What may follow a posting or delivery word that labels its value: nothing, "am", "vom", a colon or a dash.
_LABEL_TAIL = re.compile(r"^[ \t]*(?::|-|am|vom|on)?[ \t]*:?[ \t]*$", re.IGNORECASE)
#: What may stand before the one date of a value cell: "am", a weekday, "den".
_VALUE_HEAD = re.compile(rf"^(?:am|on)?\s*{_WEEKDAY}(?:den\s+)?$", re.IGNORECASE)

#: Words that name the day a letter was delivered: served ("zugestellt", a server's note, the day of service)
#: or put in the letter box.
_DELIVERY = re.compile(
    r"\bzugestellt\b"
    r"|\bzustell(?:ungs)?(?:vermerk|datum|tag)\b|\b(?:tag|datum)\s+der\s+zustellung\b|\bzustellung\s+durch\b"
    r"|\beinwurf\s+in\b"
    r"|\b(?:\w*briefkasten|bei\s+ihnen)\b[^.\n]{0,40}?\b(?:eingeworfen|eingelegt|gesteckt|abgelegt)\b",
    re.IGNORECASE,
)
#: A delivery word in the rule a remedy notice explains ("zwei Wochen nach dem Tag der Zustellung", "seit
#: Zustellung", "ab dem Tag, an dem Ihnen dieser Bescheid zugestellt wurde") — never "mit" ("Mit
#: Postzustellungsurkunde zugestellt am …" states the day).
_DELIVERY_RULE = re.compile(
    r"\b(?:nach|nachdem|seit|ab|binnen|innerhalb|an\s+dem|dem\s+tag)\b(?:\s+[\w,]+){0,6}\s*$", re.IGNORECASE
)
#: A delivery yet to come, or one that may happen: "wird Ihnen am … zugestellt", "zugestellt werden".
_DELIVERY_PENDING = re.compile(r"\b(?:wird|werden|würde|würden|soll|sollen|kann|können)\b", re.IGNORECASE)
#: Right before a delivery day: "am" or "on" (a weekday, "den"), a colon or a dash — or nothing.
_DELIVERY_DAY_HEAD = re.compile(rf"(?:\b(?:am|on)\s+|[:\-]\s*|^\s*){_WEEKDAY}(?:den\s+)?$", re.IGNORECASE)


def _visible(page: PageInput) -> str:
    """The page's visible text (a photo's transcript), never its hidden text."""
    return page[1] if isinstance(page, tuple) else page.text


def _text(page: PageInput) -> str:
    """The page's visible text, folded, with words split at line ends joined and one kind of line end."""
    return fold_punctuation(join_hyphenated(_visible(page) or "")).replace("\r\n", "\n").replace("\r", "\n")


def _value(cell: str) -> date | None:
    """The date a cell holds and nothing else but a weekday ("Samstag, 21.11.2026"), else ``None``."""
    cell = cell.strip()
    spans = date_spans(cell)
    days = {mention.as_date() for _, _, mention in spans}
    if len(days) != 1 or len({(start, end) for start, end, _ in spans}) != 1:
        return None
    start, end, _ = spans[0]
    return days.pop() if end == len(cell) and _VALUE_HEAD.match(cell[:start]) else None


def _in_sentences(text: str) -> list[date]:
    """Posting days written beside their posting word in the running text: after it ("Zur Post gegeben am
    14.05.2025", the label's value on the next line when nothing else stands there) or before it ("wurde am
    02.01.2026 zur Post gegeben")."""
    spans = [(start, end, day) for start, end, mention in date_spans(text) if (day := mention.as_date())]
    found: list[date] = []
    for cue in _CUE.finditer(text):
        if _RULE_BEFORE.search(text[max(0, cue.start() - _REACH) : cue.start()]):
            continue
        after = [
            day
            for start, _, day in spans
            if cue.end() <= start <= cue.end() + _REACH and _BETWEEN_AFTER.match(text[cue.end() : start])
        ]
        before = [
            day
            for start, end, day in spans
            if cue.start() - _REACH <= end <= cue.start()
            and not text[end : cue.start()].strip()
            and _BETWEEN_BEFORE.search(text[max(0, start - _REACH) : start])
        ]
        found.extend(after[:1] or before[-1:])
    return found


def _posting_label(cell: str) -> bool:
    """Whether a cell ends in a posting word that labels its value ("Aufgabe zur Post", "Versandt am")."""
    return any(
        _LABEL_TAIL.match(cell[cue.end() :]) and not _RULE_BEFORE.search(cell[: cue.start()])
        for cue in _CUE.finditer(cell)
    )


def _delivery_label(cell: str) -> bool:
    """Whether a cell ends in a delivery word that labels its value ("Zugestellt am", "Zustelldatum:")."""
    return any(
        _LABEL_TAIL.match(cell[cue.end() :]) and not _DELIVERY_RULE.search(cell[: cue.start()])
        for cue in _DELIVERY.finditer(cell)
    )


def _in_info_block(text: str, label: Callable[[str], bool]) -> list[date]:
    """Days an info block gives as a label and its value, where the laid-out page puts other columns on the
    same lines: the label ends its cell (``label``), and the value is the next cell on its line ("Aufgabe zur
    Post   21.11.2026") or, when that line has none, the one cell of the next line that holds only a date
    ("Aufgabe zur Post" over "Quellenweg 7   Samstag, 21.11.2026")."""
    lines = text.split("\n")
    found: list[date] = []
    for index, line in enumerate(lines):
        cells = _CELLS.split(line.strip())
        for at, cell in enumerate(cells):
            if not label(cell):
                continue
            value = _value(cells[at + 1]) if at + 1 < len(cells) else None
            if value is None and at + 1 == len(cells):
                following = next((other for other in lines[index + 1 :] if other.strip()), "")
                values = [day for other in _CELLS.split(following.strip()) if (day := _value(other))]
                value = values[0] if len(values) == 1 else None
            if value is not None:
                found.append(value)
    return found


def _delivered_in(cell: str) -> date | None:
    """The delivery day one cell states (see the module), else ``None``."""
    cues = [
        cue
        for cue in _DELIVERY.finditer(cell)
        if not _DELIVERY_RULE.search(cell[max(0, cue.start() - _REACH) : cue.start()])
    ]
    if not cues or _DELIVERY_PENDING.search(cell):
        return None
    spans = date_spans(cell)
    days = {day for _, _, mention in spans if (day := mention.as_date())}
    if len(days) != 1 or len({(start, end) for start, end, _ in spans}) != 1:
        return None
    start, _, _ = spans[0]
    beside = any(cue.end() <= start and not cell[cue.end() : start].strip() for cue in cues)
    if not (beside or _DELIVERY_DAY_HEAD.search(cell[:start])):
        return None
    return days.pop()


def _delivered(text: str) -> list[date]:
    """Delivery days written beside their delivery word, one cell at a time (see the module)."""
    return [
        day
        for line in text.split("\n")
        for cell in _CELLS.split(line.strip())
        if (day := _delivered_in(cell)) is not None
    ]


def _unique(found: Sequence[date]) -> tuple[date, ...]:
    return tuple(dict.fromkeys(found))


def stated_posting_days(pages: Sequence[PageInput]) -> tuple[date, ...]:
    """The posting days the letter states for itself, in the order they are written, each once (see the module)."""
    found: list[date] = []
    for page in pages:
        text = _text(page)
        found += [*_in_sentences(text), *_in_info_block(text, _posting_label)]
    return _unique(found)


def stated_delivery_days(pages: Sequence[PageInput]) -> tuple[date, ...]:
    """The delivery days the letter states for itself, in the order they are written, each once (see the
    module)."""
    found: list[date] = []
    for page in pages:
        text = _text(page)
        found += [*_delivered(text), *_in_info_block(text, _delivery_label)]
    return _unique(found)
