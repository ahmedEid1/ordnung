"""The note of how a letter was formally served (§§ 176-182 ZPO), as a court, an authority or a bailiff writes it on
the letter, and the day it names (:func:`served_days`).

A letter served formally counts as delivered on the day of its service, however the server got it there: handed to the
person (§ 177 ZPO), to a member of the family, a flatmate or someone employed in the home or the business (§ 178), left
behind when they refused it (§ 179), put in the letter box (§ 180) — or deposited at the post office, and then on the
day the written notice of the deposit was handed over, not the day of the deposit nor the day it was picked up (§ 181
Abs. 1 S. 4). The server writes that day on the envelope (§§ 180 S. 3, 181 Abs. 1 S. 5, 182), and a letter often repeats
it: "Ersatzzustellung am Montag, den 14.12.2026: …", "Zustellung: am 14.12.2026 um 10:40 Uhr durch Einlegen in den
Briefkasten", "Das Schriftstück wurde am 14.12.2026 Ihrer Mitbewohnerin übergeben", "Die Mitteilung über die
Niederlegung wurde am 14.12.2026 an der Wohnungstür angeheftet". Such a note runs over several lines, so it is
read sentence by sentence, across the page's line ends — never across a blank line or another column.

Each date of the page is looked at on its own: the words of its sentence before it and after it, up to the next date.
It is the day of service when they are one of these —

* **substituted service** by name ("Ersatzzustellung am …", "… im Wege der Ersatzzustellung …"): the word is the law's
  for a service that took place without the person, so it is never a plan;
* **"Zustellung"** with how it was done, which only the server knows afterwards ("durch Übergabe an …", "durch Einlegen
  in den Briefkasten", "Annahme verweigert"), or in the past tense about the document ("Die Zustellung dieses
  Beschlusses erfolgte am …"); **"zugestellt"** the same way, when its day stands on another line;
* **the document** itself ("das Schriftstück", "der Bescheid", "das Schreiben") handed over to the person or to someone
  who may take it for them, put in the letter box or left behind, in the past tense — or a note that starts with it
  ("Übergeben am … an Ihren Ehemann");
* **the notice of the deposit** put in the letter box, handed over or fixed to the door. A day the letter gives for
  the deposit itself is no day of service (:func:`not_served_on`, :attr:`Served.deposited`);
* **the refusal** of a service ("Die Annahme wurde am … verweigert; das Schriftstück wurde zurückgelassen").

Never a rule the letter explains ("bei einer Ersatzzustellung …", "gilt an dem Tag als zugestellt, an dem …": no day,
or a word for a rule before it), one still to come, planned or tried ("wird am … zugestellt", "Zustellversuch am …"), a
condition or an example, a parcel's or another thing's handover ("Zustellung am … durch DHL", "Die Schlüssel wurden am …
Ihrem Mann übergeben"), a letter handed to the post or to the sender's own people, nor one handed to a neighbour (no
service under § 178). Another document's service in the same letter ("der Mahnbescheid vom … ist am … zugestellt
worden") names that document's date too, so its day is only one of the days a day the reading names is held against
(``dated``); and it lies before this letter's own date, where the engine never counts from it
(:func:`ordnung.rules.deadlines.stated_delivery_day`). The text is the letter's own word, as "Zugestellt am …" is: the
caller passes the visible text alone, and the engine counts from such a day only up to two weeks after the letter's date.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from ordnung.ingest.written_dates import date_spans

#: A weekday before a date, written out or cut short with a full stop ("Samstag, 21.11.2026", "Sa., 21.11.2026").
WEEKDAY = (
    r"(?:(?:montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|monday|tuesday|wednesday|thursday"
    r"|friday|saturday|sunday|(?:mo|di|mi|do|fr|sa|so|mon|tue|wed|thu|fri|sat|sun)\.),?\s*)?"
)
#: What may stand between "am" or a weekday and its date: a form's filler ("Zugestellt am (Datum) 18.12.2026", the
#: yellow envelope's own "(Datum, ggf. Uhrzeit, Unterschrift)"), then "den" or "dem" ("am Donnerstag, dem 17.12.2026"),
#: or "der" in a label's value ("Tag der Absendung: Donnerstag, der 17.12.2026"). ``DAY_ARTICLE`` stays on its line;
#: ``DAY_ARTICLE_S`` may cross one.
FILLER = r"(?:\((?:datum|tag)(?:,[^()\n]{0,40})?\)\s*)?"
DAY_ARTICLE = r"(?:de[mnr][ \t]+)?"
DAY_ARTICLE_S = r"(?:de[mnr]\s+)?"

#: Where one column of a laid-out line ends and the next begins (three spaces or more, as in
#: :mod:`ordnung.ingest.stated_days`), marked with a character that is no white space, so no pattern reads across it;
#: a blank line is marked the same.
_COLUMN = re.compile(r"[ \t]{3,}")
_BREAK = "¶"
#: A full stop that ends no sentence: an abbreviation's ("Abs. 1 Nr. 2", "Hr. Dr. Vogt", "z. Hd.", "gem. § 180") or a
#: floor's ("im 2. OG"). A single letter's may be an initial's ("Jörg K. übergeben") only before a small letter.
_NO_STOP = re.compile(
    r"(?<!\w)(?:abs|nr|art|satz|hrn?|frl?|dr|prof|ca|gem|lt|geb|ggf|bzw|vgl|str|pkt|ziff|lit|hd|usw|evtl|u|z|i|v|m|d|a|o"
    r"|mo|di|mi|do|sa|so)\.(?=\s)|(?<=\d)\.(?=\s+(?:og|obergeschoss|stock|etage|stockwerk)\b)|(?<=\s\w)\.(?=\s+[a-zäöüß])",
    re.IGNORECASE,
)
#: Where a sentence ends within a block of lines.
_SENTENCE_END = re.compile(rf"{_BREAK}|[.!?;](?=\s|$)")
#: How far (characters) the words that make a date the day of service may stand from it.
_REACH = 170
#: Right before the day: "am", a colon or a dash (either, both or none), a weekday, "den".
_ON = re.compile(
    rf"(?:(?<![^\s¶(])am\s*)?(?:[:\-]\s*)?(?:(?<![^\s¶(])am\b\s*)?{FILLER}{WEEKDAY}{DAY_ARTICLE_S}$",
    re.IGNORECASE,
)
_MARKED = re.compile(r"\bam\b|[:\-]", re.IGNORECASE)
#: A time of day right after it ("um 10:40 Uhr", ", 10.40 Uhr", "gegen 11 Uhr").
_CLOCK = re.compile(
    r"^[\s,]*(?:(?:um|gegen)\s+)?(?:\d{1,2}[:.]\d{2}(?:\s*uhr\b)?|\d{1,2}\s*uhr\b)", re.IGNORECASE
)
#: How long (characters) the words that join two days are at most ("oder am Donnerstag, dem ").
_JOIN_REACH = 40
#: Another day right after it: two days for one service, so neither is it ("am 14.12.2026 oder am 15.12.2026").
_TWO_DAYS = re.compile(
    rf"[\s,]*(?:und|oder|bzw|bis|/|-)?[\s.]*(?:am\s+)?{WEEKDAY}{DAY_ARTICLE_S}", re.IGNORECASE
)

#: This document, as a note of its service names it. "Ihr Schreiben" is the person's own, "die Ware" no document.
_DOCUMENT = (
    r"(?:schriftstücke?s?|schreibens?|briefe?s?|umschlage?s?|umschlags|(?:post)?sendung|ausfertigung|ladung"
    r"|(?:klage|antrags|anklage)schrift|strafbefehle?s?|kündigung|kündigungsschreibens?"
    r"|\w{0,30}(?:bescheide?s?|beschluss|beschlusses|urteile?s?|verfügung))"
)
_THE_DOCUMENT = re.compile(
    rf"\b(?:das|dieses|den|diesen|der|dieser|die|diese)\s+(?:(?:vorliegende|zuzustellende|verschlossene|obige|genannte"
    rf"|beiliegende)\w?\s+)?{_DOCUMENT}\b",
    re.IGNORECASE,
)
#: … in the genitive or dative after the service ("die Zustellung dieses Beschlusses", "Annahme des Schriftstücks").
_OF_DOCUMENT = rf"(?:\s+(?:des|dieses|der|dieser)\s+(?:\w{{1,20}}\s+)?{_DOCUMENT}\b)"
#: The provision a note names ("nach § 180 ZPO", "(§ 178 Abs. 1 Nr. 1 ZPO)", "gemäß §§ 3 VwZG, 181 ZPO").
_LAW = rf"(?:\s*\(?\s*(?:(?:gem(?:äß|_)?|nach|laut|lt_?)\s+)?§{{1,2}}\s*\d[^:;()\-!?.{_BREAK}]{{0,45}}\)?)?"
#: Where the sender has the day from ("ausweislich der Postzustellungsurkunde").
_BY_DEED = r"(?:\s+(?:ausweislich|laut|gemäß|lt_)\s+(?:der\s+)?(?:post)?zustellungsurkunde)?"
#: Who may take a letter for the person: the person, the family, a flatmate, someone employed in the home or the
#: business (§§ 177, 178 ZPO) — never a neighbour, nor the sender's own people ("unserem Mitarbeiter": :data:`_OFF`),
#: nor a party that may be the other side (the "Kläger", the "Beklagte": a judgment is served on each on its own day).
_RECIPIENT = (
    r"(?:ihnen(?:\s+(?:selbst|persönlich))?"
    r"|(?:ihre[mnrs]?|seine[mnr]?|de[mnr]|die|das|eine[mnr]?|dort\w*|als)\s+"
    # "einer in Ihrem Haushalt lebenden Angehörigen", never "den Kurierdienst für Ihren Ehemann"
    r"(?:(?!(?:für|statt|anstatt|anstelle|gegen|über|ohne|kurier\w*|bote\w*|spedition\w*|post)\b)[^\W\d_]{1,24}\s+){0,5}?"
    r"(?:adressat|empfänger|antragsgegner|schuldner|betroffene|angeklagte|beschuldigte"
    r"|(?:familien)?angehörige|ehemann|ehefrau|ehegatt|ehepartner|mann(?!\w{3})|gatt[ei]|lebensgefährt|lebenspartner|mutter|vater"
    r"|eltern|sohn|tochter|bruder|schwester|schwieger|großmutter|großvater|mitbewohner|beschäftigte|angestellte"
    r"|mitarbeiter|hausangestellte|haushaltshilfe|sekretär|bürokraft|empfangskraft|empfangsdame|geschäftsführer"
    r"|prokurist)\w{0,7})\b"
)
#: … after "an": "an Ihren Ehemann", "an Sie persönlich".
_TO = rf"an\s+(?:sie\s+(?:selbst|persönlich)\b|{_RECIPIENT})"
_BOX = r"(?:\w{0,20}briefkasten|briefschlitz|\w{0,10}briefeinwurf|einwurfschlitz|(?:ähnliche|vergleichbare)\s+vorrichtung)\b"
#: How a service was done, as only its server can say afterwards: handed to someone who may take it (or to a person by
#: name), put in the letter box, deposited, left behind, or refused.
_HOW = re.compile(
    rf"\b(?:übergabe|aushändigung|übergeben|ausgehändigt)\s+an\s+(?:herrn?|frau)\b|\b{_TO}"
    rf"|\b(?:einlegen|einlegung|einwurf(?!-?\s?einschreiben)|einwerfen|eingelegt|eingeworfen)\b(?:[^:;!?.{_BREAK}]{{0,60}}?{_BOX})"
    rf"|\b(?:zurücklass(?:en|ung)|zurückgelassen|niederlegung|niedergelegt)\b"
    r"|\bannahme(?:\s+\w{1,20}){0,4}\s+verweigert\b|\bannahmeverweigerung\b|\bverweigerung\s+der\s+annahme\b"
    r"|\bverweigerter\s+annahme\b",
    re.IGNORECASE,
)
#: The deposit at the post office or the court (§ 181 ZPO), never an office laid down ("Niederlegung des Mandats").
_DEPOSIT = re.compile(
    rf"\bniedergelegt\w{{0,2}}\b|\bniederlegung\b(?!\s+(?:des|der|seines|meines|ihres|unseres)\s+(?!(?:\w{{1,20}}\s+)?{_DOCUMENT}\b))",
    re.IGNORECASE,
)
#: … after its day ("am … bei der Postfiliale niedergelegt"), and a word for the service right before that day.
_DEPOSITED_AFTER = re.compile(r"^[^:;]{0,120}?\bniedergelegt\b", re.IGNORECASE)
_SERVICE_LAST = re.compile(r"\b(?:zugestellt|\w{0,10}zustellung)[\s:,]*(?:am[\s:]*)?$", re.IGNORECASE)
_SUBSTITUTED = re.compile(r"\bersatzzustellung\b", re.IGNORECASE)
#: After the day: "… am 14.12.2026 um 10:40 Uhr im Wege der Ersatzzustellung in den Briefkasten eingelegt".
_BY_SUBSTITUTION = re.compile(
    r"\b(?:im\s+wege\s+(?:der|einer)|durch|per|als|mittels)\s+ersatzzustellung\b", re.IGNORECASE
)
_SERVICE = re.compile(r"\b(?:post|amts|partei)?zustellung\b", re.IGNORECASE)
_SERVED = re.compile(r"\bzugestellt\b", re.IGNORECASE)
#: Between "Ersatzzustellung" and its day: the provision, the document, that it took place, how or to whom.
_AFTER_SUBSTITUTED = re.compile(
    rf"^{_LAW}{_OF_DOCUMENT}?(?:\s+(?:ist\s+)?(?:erfolgte?|bewirkt|vollzogen|ausgeführt|durchgeführt|vorgenommen))?"
    rf"{_BY_DEED}(?:[\s:(,]+(?:durch|an|in|im|bei|beim|per|mittels|mit)\b.*|[\s:,]*)$",
    re.IGNORECASE | re.DOTALL,
)
#: Between "Zustellung" and its day, when how it was done stands after the day …
_AFTER_SERVICE = re.compile(
    rf"^{_LAW}{_OF_DOCUMENT}?(?:\s+(?:wurde|bewirkt|vollzogen|ausgeführt|durchgeführt|vorgenommen|ist|erfolgte))?{_BY_DEED}[\s:,]*$",
    re.IGNORECASE,
)
#: … when it stands before it ("Zustellung durch Übergabe an Ihren Ehemann am …", "Art der Zustellung: Einlegen …") …
_SERVICE_BY = re.compile(rf"^{_LAW}{_OF_DOCUMENT}?(?:\s+(?:erfolgte|ist|wurde))?[\s:(,]*\S", re.IGNORECASE)
#: … and when the sentence says in the past tense that the document's service took place, however it was done.
_SERVICE_DONE = re.compile(rf"^{_LAW}{_OF_DOCUMENT}(?:\s+{_TO})?\s+erfolgte{_BY_DEED}$", re.IGNORECASE)
_SERVICE_WAS = re.compile(rf"^{_LAW}{_OF_DOCUMENT}(?:\s+{_TO})?\s+(?:ist|wurde){_BY_DEED}$", re.IGNORECASE)
_TOOK_PLACE = re.compile(
    r"\b(?:erfolgt|bewirkt|vollzogen|ausgeführt|durchgeführt|vorgenommen)\b(?!\s+(?:werden|sein)\b)",
    re.IGNORECASE,
)
#: The past tense of a handover ("wurde", "ist … worden", "haben wir", "ich habe", "hat der Zusteller").
_DONE_TENSE = re.compile(
    r"\b(?:wurde|ist|haben\s+wir|wir\s+haben|habe\s+ich|ich\s+habe|hat\s+(?:der|die|unser|unsere|ein|eine|herr|frau)|worden)\b",
    re.IGNORECASE,
)
_HANDED = re.compile(r"\b(?:übergeben|ausgehändigt|überreicht)\b", re.IGNORECASE)
_PUT_IN = re.compile(r"\b(?:eingelegt|eingeworfen|gesteckt|gelegt|abgelegt)\b", re.IGNORECASE)
_LEFT = re.compile(r"\bzurückgelassen\b", re.IGNORECASE)
_TAKEN_BY = re.compile(rf"\b{_RECIPIENT}", re.IGNORECASE)
_HANDED_TO = re.compile(rf"\b{_TO}", re.IGNORECASE)
_IN_BOX = re.compile(rf"\b{_BOX}", re.IGNORECASE)
#: A note that starts with the handover ("Übergeben am … an Ihren Ehemann", "Ausgehändigt an die Adressatin am …"),
#: with a capital: a small letter at a line's start goes on with a sentence about something else.
#: Never after another thing's label ("Schlüssel: Übergeben am …"), only after one for the service or its note.
_HANDED_NOTE = re.compile(
    r"(?:^|\n|(?<=[.!?;])\s|(?:zustellung|[Zz]ustell\w{0,10}|[Vv]ermerk|[Ss]chriftstück)\s*:)\s*(?:-\s+)?"
    r"(?:Übergeben|Ausgehändigt|Überreicht)\b"
)
#: The written notice of the deposit, and what was done with it (§ 181 Abs. 1 S. 3 ZPO: handed over as an ordinary
#: letter is, or fixed to the door).
_NOTICE = re.compile(
    r"\b(?:mitteilung|benachrichtigung(?:s?(?:schein|karte|zettel|schreiben))?)\b", re.IGNORECASE
)
_NOTICE_LEFT = re.compile(
    r"\b(?:eingeworfen|eingelegt|gelegt|gesteckt|abgegeben|angeheftet|angebracht|befestigt|hinterlassen|zurückgelassen"
    r"|zugegangen)\b",
    re.IGNORECASE,
)
_NOTICE_LABEL = re.compile(
    r"^(?:\s+(?:über|von)\s+(?:die|der|eine|einer)\s+\w{1,20})?(?:\s+(?:in|an|im)\s+[^:;!?.]{1,50})?[\s:,]*$",
    re.IGNORECASE,
)
_REFUSED = re.compile(
    rf"\bannahme{_OF_DOCUMENT}?(?:\s+der\s+zustellung)?\b(?!\s+(?:de[rs]|unsere[rs]?|ihre[rs]?|eine[rs]?)\b)",
    re.IGNORECASE,
)
_REFUSAL = re.compile(r"\bannahmeverweigerung\b[\s:]*$", re.IGNORECASE)
_REFUSED_AFTER = re.compile(r"^[^:;!?]{0,60}?\bverweigert\b", re.IGNORECASE)
#: What makes a refusal one of a formal service, beside it: the document left behind, or the service itself.
_SERVICE_NEAR = re.compile(r"zurückgelassen|§\s*179|zustell|zugestellt|schriftstück", re.IGNORECASE)

#: A form's label for the day of service, alone in its cell or on its line ("Ersatzzustellung am", "Zustellung (§ 180
#: ZPO) am", "Zustellung erfolgte am:") — never "Zustellung" alone, a column's heading in a shipping table.
SERVICE_LABEL = re.compile(
    rf"(?:(?:(?:tag|datum)\s+der\s+)?ersatzzustellung{_LAW}(?:\s+erfolgte?)?(?:\s+am)?|zustellung{_LAW}(?:\s+erfolgte)?\s+am|zustellung\s*\(\s*§[^()]{{1,45}}\))"
    r"\s*:?",
    re.IGNORECASE,
)
#: A time of day after a label's date, and nothing else ("14.12.2026, 10:40 Uhr").
TIME_ONLY = re.compile(rf"{_CLOCK.pattern}\s*$", re.IGNORECASE)

#: Words in a note that make it none: not done, still to come, planned, tried, a condition, a latest day, a rule or an
#: example, the pick-up, the post or a messenger who took it, the sender's own people.
_OFF = re.compile(
    r"\b(?:wird|werden|würden?|soll(?:en|te|ten)?|kann|können|könnten?|muss|müssen|falls|wenn|sofern|sobald|nachdem|geplant\w*"
    r"|vorgesehen\w*|voraussichtlich\w*|angekündigt\w*|frühestens|spätestens|bis|binnen|innerhalb|ab|seit|versucht\w*|versuch"
    r"|gescheitert|erfolglos|abhol\w*|abgeholt|abzuholen|gilt|beispiel\w*|beginnt|endet|unser\w*|uns|kein\w*"
    r"|(?:der|die)\s+(?:deutschen?\s+)?post|dem\s+(?:boten|kurier|zusteller|gerichtsvollzieher)|nachbar\w*)\b"
    # "nicht" only about the service itself: it often says why it was a substituted one ("nicht angetroffen")
    r"|\bnicht\b(?!\s+(?:\w{1,20}\s+){0,2}?(?:angetroffen|anzutreffen|erreicht|erreichbar|zu\s+erreichen|möglich|öffnete\w*"
    r"|geöffnet|zu\s?hause|anwesend|da)\b)",
    re.IGNORECASE,
)
#: … and right after the day: "am 14.12.2026 nicht möglich", "… geplant".
_FAILED = re.compile(
    r"^[\s,]*(?:(?:war|ist|wurde|blieb|leider|noch)\s+){0,2}(?:nicht|kein\w*|möglich|gescheitert|erfolglos|unwirksam|geplant"
    r"|vorgesehen|angekündigt|versucht)\b"
    # … or at the end of its clause: "am 14.12.2026 durch Niederlegung nicht möglich"
    r"|^[^:,()\n]{0,80}\b(?:nicht\s+(?:möglich|durchführbar|ausführbar|erfolgt|bewirkt)|gescheitert|erfolglos|unwirksam)\b",
    re.IGNORECASE,
)
#: Right before the service: the rule a notice explains ("zwei Wochen nach der Ersatzzustellung am …", "bei einer
#: Zustellung am …"), one that failed or is to come.
_LED_BY = re.compile(
    r"\b(?:nach|seit|ab|binnen|innerhalb|vor|bei|mit|zu[rm]?|ohne|bis|eine[rnms]?|keine[rnm]?|jede[rnm]?|erfolglos\w*"
    r"|versucht\w*|vergeblich\w*|geplant\w*|nächste\w*|erneute\w*|voraussichtlich\w*|unwirksam\w*|fehlgeschlagen\w*)"
    r"(?:\s+(?:de[rsmn]|eine[rnms]?|ihre[rnm]?|diese[rnm]?|erfolgte[rnm]?|wirksame[rnm]?|förmliche[rnm]?)){0,3}\s+$",
    re.IGNORECASE,
)
#: Before the note in its sentence: a condition, a plan or an example it belongs to.
_CONDITIONAL = re.compile(
    r"\b(?:wird|werden|würden?|soll(?:en|te|ten)?|falls|wenn|sofern|sobald|beispiel\w*|angenommen)\b",
    re.IGNORECASE,
)
#: After the verb: "… zugestellt werden", "… übergeben worden sein", "… übergeben zu haben".
_NOT_YET = re.compile(r"^\s+(?:zu\s+)?(?:werden|worden\s+(?:sein|wäre)|haben|wird|sein)\b", re.IGNORECASE)
#: A document's date, not the day of anything ("der Bescheid vom 11.12.2026").
_DATED = re.compile(r"\bvom\s+$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Served:
    """The days a text's notes of formal service name. ``days``: the days of service, in the order written.
    ``deposited``: a day the letter gives for the deposit of a document whose notice was left on one of ``days`` — no
    day of service (§ 181 Abs. 1 S. 4 ZPO: the day of the notice is)."""

    days: tuple[date, ...] = ()
    deposited: frozenset[date] = frozenset()


def _flat(text: str) -> str:
    """``text`` with its columns and blank lines marked (:data:`_BREAK`), each line stripped, and the full stops that
    end no sentence taken out — each line's other characters kept."""
    rows = [_COLUMN.split(line.strip()) for line in text.split("\n")]
    parts: list[str] = []
    for index, cells in enumerate(rows):
        if index:
            # lines laid out in columns don't go on into each other
            joined = len(cells) == 1 and len(rows[index - 1]) == 1 and cells[0] and rows[index - 1][0]
            parts.append("\n" if joined else _BREAK)
        parts.append(_BREAK.join(cells))
    return _NO_STOP.sub(lambda match: match.group()[:-1] + "_", "".join(parts))


def _sentence_before(text: str) -> str:
    """The part of ``text`` in its last sentence."""
    return text[max((match.end() for match in _SENTENCE_END.finditer(text)), default=0) :]


def _sentence_after(text: str) -> str:
    """The part of ``text`` in its first sentence."""
    stop = _SENTENCE_END.search(text)
    return text[: stop.start()] if stop else text


def _last(pattern: re.Pattern[str], text: str) -> re.Match[str] | None:
    return next(reversed(list(pattern.finditer(text))), None)


def _free(before: str) -> bool:
    """Whether the words before a note in its sentence leave it a statement: no rule's word right before it
    (:data:`_LED_BY`), no condition, plan or example (:data:`_CONDITIONAL`)."""
    return not (_LED_BY.search(before) or _CONDITIONAL.search(before))


def _substituted(head: str, tail: str, *, alone: bool) -> bool:
    """Substituted service: "Ersatzzustellung am …" with the provision, the document, how or to whom between, or
    "am … im Wege der Ersatzzustellung …"."""
    cue = _last(_SUBSTITUTED, head)
    if cue is not None:
        between = head[cue.end() :]
        return (
            _free(head[: cue.start()])
            and bool(_AFTER_SUBSTITUTED.match(between))
            and not _DEPOSIT.search(between)
            and not _OFF.search(between)
        )
    done = _BY_SUBSTITUTION.search(tail) if alone else None
    return done is not None and _free(head) and not _OFF.search(tail[: done.end()])


def _service(head: str, tail: str, *, alone: bool) -> bool:
    """A service: "Zustellung … am …" with how it was done after the day or before it, or in the past tense about the document;
    "zugestellt durch … am …" and "am … durch … zugestellt" the same way."""
    cue = _last(_SERVICE, head)
    if cue is not None and _free(head[: cue.start()]):
        between = head[cue.end() :]
        if _OFF.search(between):
            return False
        how = _HOW.search(tail)
        if _AFTER_SERVICE.match(between) and how is not None and not _OFF.search(tail[: how.end()]):
            # nothing else between the day and how it was done but a separator, "durch" or a word or two
            return len(re.findall(r"\w+", tail[: how.start()])) <= 3
        if _SERVICE_BY.match(between) and _HOW.search(between) and not _DEPOSIT.search(between):
            return True
        took_place = _TOOK_PLACE.search(tail)
        return bool(_SERVICE_DONE.match(between)) or (
            bool(_SERVICE_WAS.match(between))
            and took_place is not None
            and not _OFF.search(tail[: took_place.end()])
        )
    served = _last(_SERVED, head)
    if served is not None:
        between = head[served.end() :]
        return (
            _free(head[: served.start()])
            and bool(_HOW.search(between))
            and not _DEPOSIT.search(between)
            and not _OFF.search(between)
        )
    after = _SERVED.search(tail) if alone else None
    return (
        after is not None
        and bool(_HOW.search(tail[: after.start()]))
        and _free(head)
        and not _OFF.search(tail[: after.end()])
        and not _NOT_YET.match(tail[after.end() :])
    )


def _handover(head: str, tail: str, *, alone: bool) -> bool:
    """The document handed over to someone who may take it for the person, put in the letter box or left behind, in the
    past tense — or a note that starts with the handover."""
    note = _last(_HANDED_NOTE, head)
    if note is not None:
        said = f"{head[note.end() :]} {tail}"
        taken = _HANDED_TO.search(said)  # the lines after it may go on with the letter, no full stop between
        return taken is not None and not _OFF.search(said[: taken.end()])
    document = _last(_THE_DOCUMENT, head) or (_THE_DOCUMENT.search(tail) if alone else None)
    if document is None or not _free(head):
        return False
    verb = _HANDED.search(tail) or _PUT_IN.search(tail) or _LEFT.search(tail)
    if verb is None or _NOT_YET.match(tail[verb.end() :]):
        return False
    own = head[document.start() :] if document.string is head else head
    said = f"{own} {tail[: verb.end()]}"
    if not _DONE_TENSE.search(f"{head} {tail[: verb.end() + 8]}") or _OFF.search(said):
        return False
    if _HANDED.fullmatch(verb.group()):
        return bool(_TAKEN_BY.search(said))
    return bool(_LEFT.fullmatch(verb.group()) or _IN_BOX.search(said))


def _notice_of_deposit(head: str, tail: str, around: str) -> bool:
    """The written notice of the deposit left on the day ("Die Mitteilung über die Niederlegung wurde am …
    angeheftet", "Niederlegung bei der Postfiliale, Benachrichtigung am …"), the deposit named beside it."""
    notice = _last(_NOTICE, head)
    if not _DEPOSIT.search(around):
        return False
    if notice is not None:
        between = head[notice.end() :]
        if not _free(head[: notice.start()]) or _OFF.search(between):
            return False
        if _NOTICE_LEFT.search(between) or (
            _NOTICE_LABEL.match(between) and not re.sub(r"[\s,_]", "", _sentence_after(tail))
        ):
            return True
    elif not _NOTICE.search(tail) or not _free(head):
        return False
    left = _NOTICE_LEFT.search(tail)
    return left is not None and not _OFF.search(tail[: left.end()]) and not _NOT_YET.match(tail[left.end() :])


def _refusal(head: str, tail: str, around: str) -> bool:
    """The service refused on the day ("Die Annahme wurde am … verweigert", "Annahmeverweigerung am …"), with the
    document left behind or the service named beside it (§ 179 ZPO)."""
    if not _SERVICE_NEAR.search(around) or not _free(head):
        return False
    if _REFUSAL.search(head):
        return True
    refused = _last(_REFUSED, head)
    after = _REFUSED_AFTER.match(tail)
    if refused is None or after is None or _NOT_YET.match(tail[after.end() :]):
        return False
    return not _OFF.search(f"{head[refused.end() :]} {after.group()}")


def not_served_on(text: str, start: int, end: int) -> bool:
    """Whether the words right around the day at ``text[start:end]``, beside a word for the service, say it is none:
    the service failed or was only tried ("Zustellung am 14.12.2026 durch Übergabe nicht möglich"), or the day is the
    deposit's ("Zustellung durch Niederlegung am …", "am … bei der Postfiliale niedergelegt") — the notice of it is
    what counts as the service (§ 181 Abs. 1 S. 4 ZPO), and it may have been left a day before."""
    head = _sentence_before(text[max(0, start - _REACH) : start])
    tail = _sentence_after(text[end : end + _REACH])
    return bool(_FAILED.match(tail)) or _deposit_day(head, tail)


def _deposit_day(head: str, tail: str) -> bool:
    """Whether the day is written as the deposit's ("niedergelegt am …", "am … bei der Postfiliale niedergelegt",
    "Zustellung durch Niederlegung am …"), nearer to it than to its notice — never "Zugestellt am …, niedergelegt
    bei …": the day of the service itself."""
    before, after = _last(_DEPOSIT, head), _DEPOSITED_AFTER.match(tail)
    if before is not None:
        return _NOTICE.search(head[before.end() :]) is None
    if after is None or _SERVICE_LAST.search(head):
        return False
    return _NOTICE.search(f"{head} {after.group()}") is None


def _two_days(between: str) -> bool:
    """Whether the words between two dates join them as two days for one thing (:data:`_TWO_DAYS`)."""
    return len(between) <= _JOIN_REACH and bool(_TWO_DAYS.fullmatch(between))


def served_days(text: str, *, dated: bool = False) -> Served:
    """The days the notes of formal service in ``text`` name (see the module): a page's visible text, folded
    (:func:`~ordnung.ingest.normalize.fold_punctuation`), its split words joined.

    ``dated``: also a note whose sentence dates the document it is about ("Der Bescheid vom 11.12.2026 wurde am
    14.12.2026 Ihrer Ehefrau übergeben") — it may be another document's, so such a day only grounds one the reading
    names (:func:`~ordnung.ingest.stated_days.delivery_word_days`). Each date is read with at most :data:`_REACH`
    characters around it: a page of dates takes linear time."""
    flat = _flat(text)
    found: dict[tuple[int, int], set[date]] = {}
    for start, end, mention in date_spans(flat):
        if (day := mention.as_date()) is not None:
            found.setdefault((start, end), set()).add(day)
    spans = sorted(found)
    days: list[date] = []
    noticed: list[date] = []
    deposited: set[date] = set()
    for index, (start, end) in enumerate(spans):
        if len(found[start, end]) != 1:
            continue  # 03/05/2026 reads two ways
        (day,) = found[start, end]
        last = spans[index - 1][1] if index else 0
        first = spans[index + 1][0] if index + 1 < len(spans) else len(flat)
        if (index and _two_days(flat[last:start])) or (first < len(flat) and _two_days(flat[end:first])):
            continue
        # the document the sentence dates before the day ("der Bescheid vom 11.12.2026 wurde am …"): maybe another one
        named = index > 0 and bool(_DATED.search(flat[max(0, spans[index - 1][0] - 8) : spans[index - 1][0]]))
        named = named and not _SENTENCE_END.search(flat, last, start)
        if named and dated:
            last = spans[index - 2][1] if index > 1 else 0
        before, after = flat[max(last, start - _REACH) : start], flat[end : min(first, end + _REACH)]
        on = _ON.search(before)
        if on is None or not _MARKED.search(on.group()):
            continue
        clock = _CLOCK.match(after)
        tail = _sentence_after(after[clock.end() :] if clock else after)
        head = _sentence_before(before[: on.start()].rstrip())
        if _FAILED.match(tail):
            continue
        alone = dated or not named
        around = flat[max(0, start - 2 * _REACH) : end + 2 * _REACH]
        if _notice_of_deposit(head, tail, around):
            noticed.append(day)
        elif _deposit_day(head, tail):
            deposited.add(day)
        elif (
            _substituted(head, tail, alone=alone)
            or _service(head, tail, alone=alone)
            or _handover(head, tail, alone=alone)
            or _refusal(head, tail, around)
        ):
            days.append(day)
    if not noticed:
        return Served(tuple(dict.fromkeys(days)))
    deposited -= set(noticed)
    kept = [day for day in days if day not in deposited]
    return Served(tuple(dict.fromkeys([*noticed, *kept])), frozenset(deposited))
