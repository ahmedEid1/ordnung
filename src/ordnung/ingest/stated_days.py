"""The days a letter states for its own posting and delivery, found by code in its text.

**Posting** — "Zur Post gegeben am 14.05.2025", "Tag der Aufgabe zur Post 24.06.2025", "Postausgang:
21.11.2026", "Der Bescheid ist am 21.11.2026 an Sie abgesandt worden". A posted decision counts as notified on the
4th day after it was *posted* (§ 122 Abs. 2 Nr. 1 AO, § 41 Abs. 2 VwVfG, § 37 Abs. 2 SGB X: "nach der Aufgabe zur
Post"), not after the date printed on it; an electronic one after it was *sent* ("nach der Absendung"). Without a
stated posting day the letter's date is the stand-in: the real posting day can only be the same or later. An
authority that prints the day it handed the letter to the post states that later day itself, and a deadline counted
from its own statement is the legal one (``docs/deadline-rules.md``, *Posting day*).

**Delivery** — "Zugestellt am 23.11.2026", "Zustellvermerk: am 23.11.2026 in den Briefkasten eingelegt",
"Durch Boten am 19.11.2026 um 10:20 Uhr in Ihren Briefkasten eingeworfen", "Persönlich übergeben am 19.11.2026",
"Erhalten am 19.11.2026 (Unterschrift)". A formally served court order's periods run from its service (§ 692 Abs. 1
Nr. 3, § 339 Abs. 1 ZPO), a private declaration's from its arrival (§ 130 BGB) — a dismissal handed over in person
arrives that day: the day the server wrote on the envelope, the messenger on the letter, or the recipient signed
for it, is that day. Without
one the letter's date is the stand-in (the earliest plausible start) and the to-do asks for the day on the
yellow envelope; a letter that states it needs no such question (``docs/deadline-rules.md``, *Delivery day*). The
server's fuller note of how it was served (substituted service, a handover to someone in the home, a deposit's notice, a
refusal: §§ 177-181 ZPO) is read by :mod:`ordnung.ingest.service_notes`.

:func:`stated_posting_days` and :func:`stated_delivery_days` find such statements in code, on the letter's own
visible text (a photo's transcript), never in its hidden text. A posting day is a word for sending the letter off
and one date right beside it, in the same sentence or as a label and its value. The words: handing it to the post
("zur Post gegeben / gebracht / aufgegeben", "der Post übergeben", "Aufgabe zur Post", "Postaufgabe",
"Einlieferung"), sending it ("absenden", "abgesandt", "Absendung", "Absendedatum", "versandt", "versendet",
"Versand", "verschickt", "abgeschickt", "übersandt", "zugesandt"), the outgoing mail ("Postausgang", "Ausgang",
"Postauslieferung", "Poststempel"), and in English "posted", "mailed", "dispatched", "sent on", "date of
dispatch". The date stands —

* after the word, with only "am", "vom", a colon, a dash, a weekday or "den" between, a verb that links them
  ("Der Versand erfolgte am …") or how it went ("an Sie", "per Post"), on its line or the next one (an info block's
  label over its value): "Zur Post gegeben am 14.05.2025", "Datum der Absendung: 21.11.2026", "Postausgang:
  21.11.2026", "Versandt am" / "Samstag, 21.11.2026", "Date of dispatch: 21 November 2026", "Sent on 21 November
  2026";
* or before a verb ("abgesandt", "zur Post gegeben", not a label such as "Versand"), after "am" or "on", with at
  most four words between: "Dieser Bescheid wurde am 21.11.2026 abgeschickt", "ist am 21.11.2026 an Sie abgesandt
  worden".

Never the rule a remedy notice explains ("am vierten Tag nach (der) Aufgabe zur Post", "nachdem der Bescheid zur
Post gegeben wurde", "nach dem Versand", "after posting": no date beside it, and a word after "nach", "seit", "ab",
"binnen", "innerhalb", "vor" or "after" is the rule's), a sending yet to come, that may or must happen, or a
condition ("wird am … versandt", "Der Versand ist am … geplant", "muss am … abgesandt sein", "wenn die Absendung am …
erfolgt"), another document's ("Ihr am 15.11.2026 abgesandtes Schreiben": an
attributive word, not a participle), words between the date and the verb that tie the date to something else
("am 20.11.2026 eingegangen und versandt"), nor a day the letter was received ("Eingang", "Posteingang",
"eingegangen am", "erhalten am": delivery, not posting), its own date line ("Datum: 18.11.2026", "Berlin,
18.11.2026"), a due day ("zahlbar bis", "fällig am") or an e-mail's header ("Gesendet: …", "Sent: …", "Von meinem
iPhone gesendet"): a forwarded e-mail's is the day it was forwarded. A company's shipment ("Ihre Bestellung wurde
am … versandt") has no deemed delivery, so its date is never counted from (:func:`ordnung.rules.deadlines.from_arrival`).

A delivery day is a delivery word in one cell of the page (a line, or one column of a laid-out line) with exactly
one date, written as the day it happened: after "am" (or "on"), a colon, the delivery word itself, or alone
("22.02.2027 zugestellt"); or, for a label that ends its cell ("Zugestellt am"), the one date-only cell of the
next line. The words:

* served: "zugestellt", "Zustellvermerk", "Zustell(ungs)datum", "Tag/Datum der Zustellung", "Zustellung durch",
  "Zustellung am / per / erfolgte am", "Zustellung:", "date of service", "served on";
* put in the letter box: "Einwurf in", "in Ihren Briefkasten eingeworfen", "in den Hausbriefkasten eingelegt",
  "bei Ihnen eingeworfen", "eingeworfen am";
* handed over: "persönlich übergeben / ausgehändigt / überreicht", "durch Boten", "per Bote", "Botenzustellung",
  "übergeben am", "ausgehändigt am", "Übergabe am" (the day right after "am": "Die Übergabe der Wohnung erfolgt
  am …" is an appointment, "Wohnungsübergabe am …" another word), "delivered by hand", "hand-delivered", "handed
  over", "handed to you";
* arrived: "zugegangen", "Zugang am …", "Zugang der Kündigung am …", "Zugang: …";
* the recipient's acknowledgement of receipt: "Erhalten am …", "Kündigung erhalten am …", "Empfang bestätigt am
  …", "Empfangsbestätigung: …", "Ich habe die Kündigung am … erhalten", "… am … erhalten zu haben" — a first-person
  acknowledgement may name the letter by its date too ("die Kündigung vom 18.11.2026 am 19.11.2026 erhalten").

Never the rule a remedy notice explains ("zwei Wochen nach dem Tag der Zustellung", "seit Zustellung", "ab dem
Tag, an dem Ihnen dieser Bescheid zugestellt wurde", "drei Wochen nach Zugang der Kündigung": a delivery word after
"nach", "seit", "ab", "binnen" or "innerhalb", or in a relative clause), a delivery that is yet to come or a
condition ("wird Ihnen am … zugestellt", "zugestellt werden", "Sollte Ihnen das Schreiben am … nicht zugegangen
sein", "will be handed over on …"), a last day or something still to be done ("… muss dem Landratsamt spätestens am …
zugegangen sein", "Übergeben Sie die Schlüssel am …": :func:`~ordnung.ingest.service_notes.not_served_on`, read with
the line above when its sentence goes on), the other side's service ("der Klägerin am … zugestellt"), the day a
deposited letter was collected, the date of another label under an empty one ("Zugestellt am:" over "Termin:   …"),
the sender's own receipt ("Ihr Schreiben ist uns am … zugegangen", "Wir haben
Ihre Unterlagen am … erhalten"), something the person is still to get ("Sie erhalten am … eine Gutschrift"), the
post ("der Post übergeben am …" is a posting day), nor another document's ("den Ihnen am 28.10.2026 zugestellten
Mahnbescheid", "Der Mahnbescheid vom 16.10.2026 ist Ihnen zugestellt worden": the date follows "vom", or the cell
has a second date). An "Eingang" stamp is no delivery day: printed on a letter's page it is the sender's stamp on
the person's earlier letter as often as the person's own on this one, and code can't tell the two apart, so the
letter's date stays the start — the earliest.

The engine counts from a found day only within a span after the letter's date — a posting day after it and at
most :data:`~ordnung.rules.deadlines.POSTING_DAY_SPAN` days later, a delivery day on it or at most
:data:`~ordnung.rules.deadlines.DELIVERY_DAY_SPAN` days later, which an earlier document's date never is — and
only when the reading names that day or none (:func:`ordnung.rules.deadlines.stated_posting_day`,
:func:`~ordnung.rules.deadlines.stated_delivery_day`): finding is code's, the date the period runs from is the
letter's own. :func:`printed_days` gives every day the letter's visible text writes in full, but one it writes as
the day it was received ("Eingang: …", "eingegangen am …"): a later posting day the reading names counts only when it
is one of them (``RuleContext.printed_days``), and so does a delivery day the reading names for a deadline the law
adds when code found none (:func:`ordnung.rules.deadlines.grounded_delivery_day`).

Three more things a letter says about its own delivery: :func:`matter_begun_days`, the days it gives for the start of
the matter it decides ("Ihr Antrag vom …": three Länder keep the old 3rd day for an older one), :func:`states_third_day`,
whether it says itself that it counts as delivered on the 3rd day after posting ("gilt am dritten Tag nach der Aufgabe
zur Post als bekannt gegeben"), and :func:`addressed_abroad`, the country its address block names (a tax letter sent
abroad counts a month after posting).
"""

from __future__ import annotations

import bisect
import itertools
import re
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from typing import Any, Literal, NamedTuple

from ordnung.ingest.normalize import fold_punctuation, join_hyphenated
from ordnung.ingest.service_notes import DAY_ARTICLE as _DAY_ARTICLE
from ordnung.ingest.service_notes import DAY_ARTICLE_S as _DAY_ARTICLE_S
from ordnung.ingest.service_notes import FILLER as _FILLER
from ordnung.ingest.service_notes import (
    SERVICE_LABEL,
    TIME_ONLY,
    Served,
    goes_on,
    not_served_on,
    served_days,
    with_sides,
)
from ordnung.ingest.service_notes import WEEKDAY as _WEEKDAY
from ordnung.ingest.verify import PageInput
from ordnung.ingest.written_dates import date_spans
from ordnung.rules.delivery import SALUTATION, ThirdDayStated
from ordnung.rules.postcodes import foreign_country

#: Verbs that say the letter was sent off — handed to the post, sent, mailed: the date may stand before them
#: ("wurde am 21.11.2026 abgeschickt") or after them ("Abgesendet am 21.11.2026"). Participles only: an attributive
#: form ("Ihr am 15.11.2026 abgesandtes Schreiben") is another document's. "sent" only before "on": "Sent:" heads an
#: e-mail, whose day may be the one it was forwarded on.
_SENT = (
    r"zur\s+post\s+(?:gegeben|gebracht|aufgegeben)|(?:der|an\s+die)\s+post\s+übergeben"
    r"|bei\s+der\s+post\s+(?:aufgegeben|eingeliefert)"
    r"|abgesandt|abgesendet|versandt|versendet|verschickt|abgeschickt|übersandt|übersendet|zugesandt|zugeschickt"
    r"|posted|mailed|dispatched|sent(?=\s+on\b)"
)
#: Labels and nouns for the same: the date stands after them ("Datum der Absendung: 21.11.2026", "Postausgang:
#: 21.11.2026", "Der Versand erfolgte am 21.11.2026") — also an office's dispatch note ("Ab-Vermerk: 17.12.2026",
#: "Absendevermerk", "Abgangsvermerk", "Postabgang: …").
_SENDING = (
    r"(?:tag|datum)\s+(?:der|des)\s+(?:absendung|versendung|versands?|einlieferung|postaufgabe|aufgabe\s+zur\s+post"
    r"|(?:post)?ausgangs?|poststempels?)"
    r"|aufgabe\s+zur\s+post|postaufgabe"
    r"|(?:absende|absendungs|versand|versendungs|(?:post)?ausgangs?|aufgabe|einlieferungs|abgangs)(?:tag|datum)"
    r"|absendung|versendung|versand|postausgang|postabgang|postauslieferung|einlieferung|poststempel"
    r"|(?:absende|absendungs|abgangs|versand|ab)-?vermerk"
    r"|date\s+of\s+(?:posting|dispatch|mailing|sending)|(?:posting|dispatch|mailing)\s+date"
    r"|date\s+(?:posted|sent|mailed|dispatched)"
)
#: Words that name the day a letter was sent off: a verb (``sent``), a label or noun (``label``), or the outgoing
#: mail's stamp, "Ausgang" or "Abgang" (``stamp``), which counts only as a label right before its date ("Ausgang:
#: 21.11.2026"): elsewhere it is an outcome, an exit or a loss ("der Ausgang des Verfahrens", "Abgang von
#: Vermögen"). "Eingang" is the incoming mail's stamp, a day the letter was received, never posted.
_CUE = re.compile(
    rf"\b(?:(?P<sent>{_SENT})|(?P<label>{_SENDING})|(?P<stamp>ausgang|abgang))\b", re.IGNORECASE
)
#: A verb that links a sending word to the date after it: "Der Versand erfolgte am …", "ist am … erfolgt". Never
#: "erfolgt" alone, which may be a sending yet to come ("Der Versand erfolgt am …").
_VERB = r"(?:ist|wurde|war)(?:\s+erfolgt)?|erfolgte"
#: How or to whom it went: "Abgesandt an Sie am …", "per Post".
_HOW = r"an\s+sie|an\s+ihre\s+anschrift|per\s+post|per\s+einschreiben|(?:mit|durch)\s+der?\s+post|to\s+you|by\s+post"
#: Between a sending word and its date: a colon or a dash; what was sent, before a verb ("Der Versand des Bescheids
#: erfolgte am …"); up to two verbs or ways it went; "am", "vom" or "on", a weekday, "den" — and at most one line
#: break (an info block's label over its value).
_BETWEEN_AFTER = re.compile(
    rf"^[ \t]*(?:[:\-][ \t]*)?(?:(?:des|der|dieses|dieser)[ \t]+[^\W\d_]+[ \t]+(?=(?:{_VERB})[ \t]))?"
    rf"(?:(?:{_VERB}|{_HOW})[ \t]+){{0,2}}(?:(?:am|vom|on)[ \t]*(?:[:\-][ \t]*)?)?\n?[ \t]*(?:(?:am|on)[ \t]+)?{_FILLER}"
    rf"{_WEEKDAY}{_DAY_ARTICLE}$",
    re.IGNORECASE,
)
#: Between the outgoing mail's stamp and its date: a colon, a dash, "am" or "vom" only ("Ausgang: 21.11.2026").
_STAMP_BETWEEN = re.compile(rf"^[ \t]*(?::|-|am|vom)?[ \t]*\n?[ \t]*{_WEEKDAY}$", re.IGNORECASE)
#: Before a sending verb, its date after "am" or "on": "wurde am 02.01.2026 zur Post gegeben".
_BETWEEN_BEFORE = re.compile(rf"\b(?:am|on)\s+{_WEEKDAY}{_DAY_ARTICLE_S}$", re.IGNORECASE)
#: Between such a date and the verb: a comma, then at most four words ("an Sie", "per Einschreiben") — none that
#: ties the date to something else ("am 20.11.2026 eingegangen und versandt", "am 20.11.2026 nicht versandt").
_WORDS_BETWEEN = re.compile(
    r"[ \t]*,?(?:\s+(?!(?:und|oder|sowie|bzw|aber|jedoch|nicht|kein|keine|eingegangen|eingang|erhalten|zugegangen"
    r"|zugestellt|bezahlt|gezahlt|überwiesen|fällig|zahlbar|and|or|not|received|paid|due)\b)[^\W\d_]+){0,4}\s+",
    re.IGNORECASE,
)
#: A sending word after "nach", "seit", "ab", "binnen", "innerhalb", "vor" or "after" is the rule the notice explains
#: ("am vierten Tag nach (der) Aufgabe zur Post", "drei Tage nach Absendung", "the fourth day after posting").
_RULE_BEFORE = re.compile(
    r"\b(?:nach(?:dem)?|seit|ab|binnen|innerhalb|vor|after|since|within|before)\s+(?:\w+\s+){0,4}$",
    re.IGNORECASE,
)
#: A sending yet to come, one that may happen or must happen, or a condition: "wird am … versandt", "soll … zur Post
#: gegeben werden", "Der Versand ist am … geplant", "Ihr Widerspruch muss am … abgesandt sein", "Die Frist ist
#: gewahrt, wenn die Absendung am … erfolgt" — and a word for a plan or the future before the sending word
#: ("Voraussichtlicher Versand: …", "Geplanter Versand", "Nächster Versand", "Versand frühestens am …").
_PENDING = re.compile(
    r"\b(?:wird|werden|würde|würden|soll|sollen|sollte|sollten|kann|können|muss|müssen|wenn|falls|sofern"
    r"|(?:geplant|vorgesehen|voraussichtlich|nächst|kommend|erwartet|künftig|zukünftig)\w*|frühestens|spätestens"
    r"|will|would|shall|should|must|if|unless|planned|scheduled|expected|next|upcoming|estimated)\b",
    re.IGNORECASE,
)
#: Where a label for sending ("Versand", "Postausgang", "Datum der Absendung") that a colon or a dash joins to its
#: date must stand: at the start of its line or column, or after a separator ("Bescheid vom 18.11.2026 · Versand:
#: 21.11.2026") — an info block's label, never one in a sentence about something else ("Ihr Ausweis wird gesondert
#: zugesandt. Versand: …").
_LABEL_START = re.compile(r"(?:^|[·•|;]|[ \t]{3,})[ \t]*$")
#: Where the clause before a sending word starts (a sentence's end, a semicolon, a blank line, another column of a
#: laid-out line) and where the one after it ends (a comma too: "…, Sie können Einspruch einlegen" is another clause).
_CLAUSE_START = re.compile(r"[.!?;](?=\s)|\n[ \t]*\n|[ \t]{3,}")
_CLAUSE_END = re.compile(r"[,;!?\n]|\.(?=\s|$)|[ \t]{3,}")
#: How far (characters) a date may stand from its posting word.
_REACH = 48
#: The longest clause (characters) read around a delivery word, longer than any a letter writes.
_CLAUSE_SPAN = 1000
#: Where one column of a laid-out line ends and the next begins (three spaces or more, as in
#: :mod:`ordnung.ingest.gaps`): an info block beside the address field shares its lines.
_CELLS = re.compile(r"[ \t]{3,}")
#: What may follow a posting or delivery word that labels its value: nothing, "am", "vom", a colon or a dash.
_LABEL_TAIL = re.compile(r"^[ \t]*(?::|-|am|vom|on)?[ \t]*:?[ \t]*$", re.IGNORECASE)
#: What may stand before the one date of a value cell: "am", a weekday, "den".
_VALUE_HEAD = re.compile(rf"^(?:am|on)?\s*{_FILLER}{_WEEKDAY}{_DAY_ARTICLE_S}$", re.IGNORECASE)

#: A cell that names a date of its own ("Termin zur Verhandlung", "Frist bis", "Fällig am", "Rechnungsdatum", any label
#: with a colon), or the other side in a table of who was served when.
_DATE_LABEL = re.compile(
    r"(?::|\b(?:am|bis|zum|vom|ab|on|by|until)|datum|date)\s*$"
    r"|\b(?:termin|frist|fällig|fälligkeit|zahlbar|verhandlung|anhörung|sitzung|hearing|deadline|due"
    r"|(?:kläger|antragsteller|gläubiger)(?:in)?)\b",
    re.IGNORECASE,
)

#: This letter, as a delivery word may name it ("Zugang der Kündigung", "Diese Kündigung: Übergabe am …").
_THIS_LETTER = (
    r"(?:kündigung|kündigungsschreibens?|schreibens?|briefe?s?|bescheide?s?|beschlusses|beschluss|erklärung"
    r"|mitteilung|urkunde)"
)
#: Words that name the day a letter was delivered: served ("zugestellt", a server's note, the day of service,
#: "Zustellung am …"), put in the letter box, handed over in person or by a messenger ("persönlich übergeben",
#: "durch Boten", "übergeben am …"), arrived ("zugegangen", "Zugang am …"), the recipient's acknowledgement
#: ("Erhalten am …", "Ich habe … erhalten") — and in English "delivered by hand", "handed over", "served on".
#: The named groups need a second look (:func:`_delivery_cues`).
_DELIVERY = re.compile(
    r"\bzugestellt\b"
    r"|\bzustell(?:ungs)?(?:vermerk|datum|tag)\b|\b(?:tag|datum)\s+der\s+zustellung\b|\bzustellung\s+durch\b"
    r"|(?P<served>\bzustellung(?=\s*(?:[:\-]|am\b|erfolgte\b|per\b)))"
    r"|\beinwurf\s+in\b"
    r"|\b(?:\w*briefkasten|bei\s+ihnen)\b[^.\n]{0,40}?\b(?:eingeworfen|eingelegt|gesteckt|abgelegt)\b"
    r"|\b(?:persönlich|eigenhändig)\s+(?:übergeben|ausgehändigt|überreicht|zugestellt|eingeworfen)\b"
    r"|\b(?:durch|per|vom|mit)\s+(?:einen\s+|den\s+)?boten?\b|\bboten(?:zustellung|einwurf)\b"
    r"|(?P<handed>\b(?:übergeben|ausgehändigt|überreicht|eingeworfen)(?=\s+am\b)|\bübergabe(?=\s+am\b)"
    r"|\bdelivered(?=\s+on\b))"
    r"|(?P<arrived>\bzugegangen\b)"
    rf"|(?P<access>\bzugang(?:\s+(?:der|des|dieses|dieser)\s+{_THIS_LETTER})?(?=\s*(?:[:\-]|am\b)))"
    r"|(?P<ack>\berhalten\b|\bempfangen\b|\bempfang\b|\bempfangs(?:bestätigung|bekenntnis)\b"
    r"|\breceived(?=\s+on\b))"
    r"|\b(?:hand-delivered|delivered\s+(?:by\s+hand|personally|in\s+person|by\s+(?:a\s+)?messenger))\b"
    r"|\bhanded\s+(?:over|to\s+you)\b|\bserved\s+on\b|\bdate\s+of\s+service\b",
    re.IGNORECASE,
)
#: A delivery word in the rule a remedy notice explains ("zwei Wochen nach dem Tag der Zustellung", "seit
#: Zustellung", "ab dem Tag, an dem Ihnen dieser Bescheid zugestellt wurde") — never "mit" ("Mit
#: Postzustellungsurkunde zugestellt am …" states the day).
_DELIVERY_RULE = re.compile(
    r"\b(?:nach|nachdem|seit|ab|binnen|innerhalb|an\s+dem|dem\s+tag)\b(?:\s+[\w,]+){0,6}\s*$", re.IGNORECASE
)
#: A delivery yet to come, or one that may happen: "wird Ihnen am … zugestellt", "zugestellt werden".
_DELIVERY_PENDING = re.compile(
    r"\b(?:wird|werden|würde|würden|soll|sollen|kann|können|voraussichtlich\w*)\b", re.IGNORECASE
)
#: A condition or a delivery yet to come, written before the day: "Sollte Ihnen das Schreiben am … nicht
#: zugegangen sein", "Falls Sie es am … erhalten haben", "will be handed over on …".
_DELIVERY_CONDITION = re.compile(
    r"\b(?:sollte|sollten|falls|wenn|sofern|will|would|shall|to\s+be)\b", re.IGNORECASE
)
#: Delivery words that name an appointment or another thing's handover as often as this letter's delivery: the
#: nouns "Zustellung am …", "Übergabe am …", "Zugang am …" and "übergeben / ausgehändigt am …" without "persönlich"
#: ("bei der Übergabe am 25.11.2026 um 10:00 Uhr", "Wohnung: Übergabe am …", "Zugang am … nur nach Voranmeldung",
#: "Zustellung am … per Post (Arbeitszeugnis)"). Each counts only as a note of this letter's delivery
#: (:func:`_weak_head`, :func:`_weak_day`).
_WEAK = ("served", "handed", "access")
#: What may stand before a weak delivery word in its clause: nothing, or words that name this letter and how it
#: reached the person ("Diese Kündigung: Übergabe am …", "Das Schreiben wurde Ihnen übergeben am …").
_WEAK_HEAD = re.compile(
    rf"^(?:[\s:\-,(]|\b(?:die|der|das|des|dem|den|diese[mnrs]?|ihre?[mnrs]?|ihnen|{_THIS_LETTER}|original|wurde|ist"
    r"|war|hat|erfolgte|this|the|letter|notice|it|was|has|been|to\s+you)\b)*$",
    re.IGNORECASE,
)
#: What may follow the day of a weak delivery word in its clause: nothing, who handed the letter over or saw it
#: done ("durch Frau Schulz", "im Beisein von Herrn Krause", "an den Empfänger persönlich"), a signature line.
_WEAK_TAIL = re.compile(
    r"^[\s.,;:)]*(?:$|(?:durch|im\s+beisein|in\s+anwesenheit|in\s+gegenwart|an\s+(?:den|die)\s+(?:empfänger|mitarbeiter"
    r"|arbeitnehmer)\w*|persönlich|eigenhändig|per\s+boten?|gegen\s+(?:unterschrift|empfangsbekenntnis|quittung)"
    r"|\(?unterschrift)\b|_{2,})",
    re.IGNORECASE,
)
#: A handover written as done (a participle, not the noun "Übergabe"), and who saw it done: a witness.
_DONE = re.compile(r"übergeben|ausgehändigt|überreicht|eingeworfen", re.IGNORECASE)
_WITNESS = re.compile(
    r"\b(?:in\s+anwesenheit|im\s+beisein|in\s+gegenwart|zeugen?|zeugin|witness(?:ed)?)\b", re.IGNORECASE
)
#: Between a weak delivery word and its day: "am" (a weekday, "den"), a colon or a dash only, in either order
#: ("Zustellung am: …", "Zustellung: am …") — or "erfolgte am" ("Die Zustellung erfolgte am …").
_WEAK_BETWEEN = re.compile(
    rf"^\s*(?:erfolgte\s+(?=am\b))?(?:[:\-]\s*)?(?:(?:am|on)\b\s*)?(?:[:\-]\s*)?{_FILLER}{_WEEKDAY}{_DAY_ARTICLE_S}$",
    re.IGNORECASE,
)
#: A time of day: an appointment's ("um 10:00 Uhr", "10 Uhr", "10.30 Uhr", "14:00").
_CLOCK = re.compile(r"\b\d{1,2}(?:[:.]\d{2})?\s*uhr\b|\b\d{1,2}:\d{2}\b", re.IGNORECASE)
#: A handover, of a letter that was deposited at the post office: the day it was collected there.
_COLLECTED = re.compile(r"übergeben|ausgehändigt|überreicht|übergabe", re.IGNORECASE)
#: "übergeben am" after the post is a posting day ("der Post übergeben am …"), not a delivery day.
_TO_THE_POST = re.compile(r"\bpost\s*$", re.IGNORECASE)
#: The sender's own receipt of something, in the clause of an arrival or acknowledgement word: "Ihr Schreiben ist
#: uns am … zugegangen", "Wir haben Ihre Unterlagen am … erhalten" — never this letter's arrival.
_OURS = re.compile(r"\b(?:wir|uns|unser\w*|we|us|our)\b", re.IGNORECASE)
#: Where a cue's clause starts and ends within its cell (a comma never ends it: "Ich bestätige, die Kündigung am …
#: erhalten zu haben").
_CELL_CLAUSE_START = re.compile(r"[!?;]|\.(?=\s+[A-ZÄÖÜ][a-zäöüß])")
#: An acknowledgement by the recipient in the first person: "Ich habe die Kündigung am … erhalten", "… erhalten
#: zu haben", "Den Empfang bestätige ich".
_FIRST_PERSON = re.compile(r"\b(?:ich|mir|mich|me)\b|(?-i:\bI\b)", re.IGNORECASE)
_HAVING = re.compile(r"^\s*zu\s+haben\b", re.IGNORECASE)
#: "Sie erhalten am …", "erhalten Sie am …": something the person will get, never an acknowledgement.
_YOU_GET = re.compile(r"\b(?:sie|you)\s*$", re.IGNORECASE)
_GET_YOU = re.compile(r"^\s*sie\b", re.IGNORECASE)
#: A date that names a document ("die Kündigung vom 18.11.2026"), not the day it was received.
_DOCUMENT_DATE_BEFORE = re.compile(r"\b(?:vom|from|dated)\s+$", re.IGNORECASE)
#: Right before a delivery day: "am" or "on" (a weekday, "den"), a colon or a dash — or nothing.
_DELIVERY_DAY_HEAD = re.compile(
    rf"(?:\b(?:am|on)\s+|[:\-]\s*|^\s*){_FILLER}{_WEEKDAY}{_DAY_ARTICLE_S}$", re.IGNORECASE
)

#: A day the letter was received, written before its date: the incoming mail's stamp or a word for receiving it
#: ("Eingang: 20.11.2026", "Posteingang 20.11.2026", "Eingegangen am 20.11.2026", "Received: 20 November 2026"),
#: on its line or as a label over it.
_RECEIVED_BEFORE = re.compile(
    r"\b(?:(?:post)?eingang(?:s(?:datum|stempel|vermerk|tag))?|eingegangen|erhalten|zugegangen|received"
    rf"|date\s+received)[ \t]*(?::|-|am|vom|on)?[ \t]*:?[ \t]*\n?[ \t]*{_WEEKDAY}{_DAY_ARTICLE}$",
    re.IGNORECASE,
)
#: … or after it: "am 20.11.2026 bei uns eingegangen", "on 20 November 2026 received".
_RECEIVED_AFTER = re.compile(
    r"^[ \t]*,?[ \t]*(?:(?:bei|von)[ \t]+[^\W\d_]+[ \t]+)?(?:eingegangen|erhalten|zugegangen|received)\b",
    re.IGNORECASE,
)

#: Where a sentence of the running text ends: a full stop, "!", "?" or ";" before a space, a blank line, or another
#: column of a laid-out line (a date's own dots don't count: :func:`_masked`).
_SENTENCE_END = re.compile(r"[.!?;](?=\s)|\n[ \t]*\n|[ \t]{3,}")
#: A date tied to another event than sending or delivering the letter, by a word right before it: a due day, a
#: period's start or end, an appointment, another document's date ("bis", "fällig am", "Frist:", "Termin am", "vom",
#: "ab", "gültig ab").
_OTHER_BEFORE = re.compile(
    r"\b(?:bis|spätestens|fällig\w*|zahlbar|frist\w*|termin\w*|vom|ab|gültig\w*|seit|nach|vor|zum|until|by|due"
    r"|from|dated|since|after|before|abbuchung\w*|lastschrift\w*|einzug\w*|überweisung\w*|debit\w*)\b[^\d\n]{0,10}$",
    re.IGNORECASE,
)
#: … or by one right after it, which no date of its own follows: "also am 22.11.2026, als bekannt gegeben", "am
#: 01.12.2026 fällig" (not "am 21.11.2026, fällig am 01.12.2026": that is the second date's) — and, for a posting
#: day, the day it was delivered or received ("am 24.11.2026 zugestellt").
_OTHER_AFTER = re.compile(
    r"^[^\d.;!?\n]{0,30}?\b(?:bekannt\s*gegeben|bekanntgegeben|fällig|zahlbar|zu\s+zahlen|einzureichen|due"
    r"|ab(?:zu)?buchen|abgebucht|eingezogen|einziehen|überwiesen|debited|collected)\b"
    r"(?![^\d.;!?\n]{0,12}\d)",
    re.IGNORECASE,
)
_DELIVERED_BEFORE = re.compile(
    r"\b(?:zugestellt|zustellung|zugegangen|zugang|eingegangen|eingang|erhalten|übergeben|übergabe|received"
    r"|delivered)\b[^\d\n]{0,10}$",
    re.IGNORECASE,
)
_DELIVERED_AFTER = re.compile(
    r"^[^\d.;!?\n]{0,30}?\b(?:zugestellt|zugegangen|eingegangen|erhalten|received|delivered)\b"
    r"(?![^\d.;!?\n]{0,12}\d)",
    re.IGNORECASE,
)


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


def _pending(text: str, start: int, end: int) -> bool:
    """Whether the sending word at ``text[start:end]`` names a sending yet to come or one that may happen: a word
    for that (:data:`_PENDING`) in its clause, before it or after it (:data:`_CLAUSE_START`, :data:`_CLAUSE_END`)."""
    head = text[max(0, start - _REACH) : start]
    head = head[max((match.end() for match in _CLAUSE_START.finditer(head)), default=0) :]
    tail = text[end : end + _REACH]
    stop = _CLAUSE_END.search(tail)
    return bool(_PENDING.search(f"{head} {text[start:end]} {tail[: stop.start() if stop else None]}"))


def _in_sentences(text: str) -> list[date]:
    """Posting days written beside their sending word in the running text: after it ("Zur Post gegeben am
    14.05.2025", "Der Versand erfolgte am 21.11.2026", the label's value on the next line when nothing else stands
    there) or before a verb ("wurde am 02.01.2026 zur Post gegeben", "ist am 21.11.2026 an Sie abgesandt worden")."""
    spans = [(start, end, day) for start, end, mention in date_spans(text) if (day := mention.as_date())]
    found: list[date] = []
    for cue in _CUE.finditer(text):
        if _RULE_BEFORE.search(text[max(0, cue.start() - _REACH) : cue.start()]) or _pending(
            text, cue.start(), cue.end()
        ):
            continue
        after = [
            day
            for start, _, day in spans
            if cue.end() <= start <= cue.end() + _REACH
            and (_STAMP_BETWEEN if cue["stamp"] else _BETWEEN_AFTER).match(between := text[cue.end() : start])
            and not (
                cue["label"] and between.lstrip(" \t")[:1] in (":", "-") and not _starts_label(text, cue)
            )
        ]
        before = [
            day
            for start, end, day in spans
            if cue["sent"]
            and cue.start() - _REACH <= end <= cue.start()
            and _WORDS_BETWEEN.fullmatch(text[end : cue.start()])
            and _BETWEEN_BEFORE.search(text[max(0, start - _REACH) : start])
        ]
        found.extend(after[:1] or before[-1:])
    return found


def _starts_label(text: str, cue: re.Match[str]) -> bool:
    """Whether a sending label joined to its date by a colon or a dash starts its line or column, or follows a
    separator (:data:`_LABEL_START`)."""
    return bool(_LABEL_START.search(text[text.rfind("\n", 0, cue.start()) + 1 : cue.start()]))


def _posting_label(cell: str) -> bool:
    """Whether a cell ends in a posting word that labels its value ("Aufgabe zur Post", "Versandt am")."""
    return any(
        _LABEL_TAIL.match(cell[cue.end() :]) and not _RULE_BEFORE.search(cell[: cue.start()])
        for cue in _CUE.finditer(cell)
    )


def _clause(cell: str, cue: re.Match[str]) -> tuple[str, str]:
    """The words of ``cue``'s clause in its cell before it and after it (a sentence's end or a semicolon ends
    it; a comma doesn't), at most :data:`_CLAUSE_SPAN` characters each way: a line of thousands of cues takes linear
    time."""
    head = cell[max(0, cue.start() - _CLAUSE_SPAN) : cue.start()]
    head = head[max((match.end() for match in _CELL_CLAUSE_START.finditer(head)), default=0) :]
    tail = cell[cue.end() : cue.end() + _CLAUSE_SPAN]
    stop = _CELL_CLAUSE_START.search(tail)
    return head, tail[: stop.start() if stop else None]


def _acknowledges(cell: str, cue: re.Match[str]) -> bool:
    """Whether a receipt word ("erhalten", "Empfang") is the recipient's acknowledgement of this letter: in the
    first person ("Ich habe die Kündigung am … erhalten", "… erhalten zu haben"), or a label that starts its cell
    or follows one word there ("Erhalten am …", "Kündigung erhalten am …", "Empfang bestätigt am …",
    "Empfangsbestätigung: …") — never "Sie erhalten am …" or "erhalten Sie am …", something still to come."""
    head, tail = _clause(cell, cue)
    if _YOU_GET.search(head) or _GET_YOU.match(tail):
        return False
    return bool(_FIRST_PERSON.search(head) or _HAVING.match(tail) or len(head.split()) <= 1)


def _delivery_cues(cell: str, lead: int = 0, *, deposit: bool = False) -> list[re.Match[str]]:
    """The delivery words in one cell — after its first ``lead`` characters, the words of the line above that go on
    into it (:func:`_led`) — that state this letter's own delivery: never the rule a remedy notice
    explains (:data:`_DELIVERY_RULE`); "übergeben am" never after the post ("der Post übergeben am …" is a posting
    day); a handover or a receipt never of a letter that was deposited (``deposit``: that is the day it was collected,
    § 181 Abs. 1 S. 4 ZPO, :data:`_COLLECTED`); an arrival or a receipt word never in a clause about the sender's own
    receipt ("ist uns am … zugegangen", "haben wir am … erhalten"); and a receipt word only as the recipient's
    acknowledgement (:func:`_acknowledges`).
    An "Eingang" stamp is never one: on a letter's page it is the sender's stamp on the person's earlier letter as
    often as the person's own, and the two can't be told apart — the letter's date stays the start (the earliest)."""
    cues = []
    for cue in _DELIVERY.finditer(cell, lead):
        before = cell[max(0, cue.start() - _REACH) : cue.start()]
        if _DELIVERY_RULE.search(before) or (cue["handed"] and _TO_THE_POST.search(before)):
            continue
        if deposit and (cue["ack"] or _COLLECTED.search(cue.group())):
            continue
        head, tail = _clause(cell, cue)
        if _weak(cue) and not _WEAK_HEAD.match(head):
            continue
        if (cue["arrived"] or cue["access"] or cue["ack"]) and (
            _OURS.search(f"{head} {tail}") or (cue["ack"] and not _acknowledges(cell, cue))
        ):
            continue
        cues.append(cue)
    return cues


def _weak(cue: re.Match[str]) -> bool:
    """Whether a delivery word may as well name an appointment or another thing's handover (:data:`_WEAK`)."""
    return any(cue[group] for group in _WEAK)


def _weak_day(cell: str, cues: Sequence[re.Match[str]], start: int, end: int) -> bool:
    """Whether the day at ``cell[start:end]`` is the one a weak delivery word states as this letter's delivery: right
    after it (:data:`_WEAK_BETWEEN`: "Übergabe am …", "Zugang: …"), with no time of day in the cell (an appointment's:
    "Übergabe am 25.11.2026 um 10:00 Uhr") and nothing after it in its clause but who handed it over or saw it done
    (:data:`_WEAK_TAIL`) — never "Zugang am … nur nach Voranmeldung", "Übergabe am … in der Zentrale". A handover
    written as done ("Übergeben am …", "Ausgehändigt am …": :data:`_DONE`) may name where too, when its clause names
    who saw it (:data:`_WITNESS`: "Übergeben am 18.11.2026 im Büro in Anwesenheit von Herrn Krause (Zeuge)")."""
    if _CLOCK.search(cell):
        return False
    tail = cell[end:]
    stop = _CELL_CLAUSE_START.search(tail)
    clause = tail[: stop.start() if stop else None]
    right = [cue for cue in cues if cue.end() <= start and _WEAK_BETWEEN.match(cell[cue.end() : start])]
    witnessed = any(_DONE.fullmatch(cue.group()) for cue in right) and bool(_WITNESS.search(clause))
    return bool(right) and (bool(_WEAK_TAIL.match(clause)) or witnessed)


def _delivery_label(cell: str, *, deposit: bool = False) -> bool:
    """Whether a cell ends in a delivery word that labels its value ("Zugestellt am", "Zustelldatum:")."""
    return any(_LABEL_TAIL.match(cell[cue.end() :]) for cue in _delivery_cues(cell, deposit=deposit))


def _in_info_block(text: str, label: Callable[[str], bool]) -> list[date]:
    """Days an info block gives as a label and its value, where the laid-out page puts other columns on the
    same lines: the label ends its cell (``label``), and the value is the next cell on its line ("Aufgabe zur
    Post   21.11.2026") or, when that line has none, the one cell of the next line that holds only a date
    ("Aufgabe zur Post" over "Quellenweg 7   Samstag, 21.11.2026") and has no label of its own beside it
    ("Zugestellt am:" over "Frist bis   21.11.2026": :func:`_another_s`)."""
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
                under = _CELLS.split(following.strip())
                values = [(place, day) for place, other in enumerate(under) if (day := _value(other))]
                if len(values) == 1 and not _another_s(cells, at, under, values[0][0]):
                    value = values[0][1]
            if value is not None:
                found.append(value)
    return found


def _another_s(row: Sequence[str], label: int, below: Sequence[str], value: int) -> bool:
    """Whether the date in ``below[value]``, on the line under the label ``row[label]``, belongs to another label: the
    cell before it is one, or names the other side (:data:`_DATE_LABEL`), or holds any words but an address's under a
    label that stands alone; or ``row`` has as many columns, and the date stands under another of them, or more, and
    another label among them the date may stand under."""
    if value and _DATE_LABEL.search(below[value - 1]):
        return True
    if len(row) == len(below) and value != label:
        return True
    if len(row) < len(below):
        return value > 0 and not re.search(r"\d", below[value - 1])
    others = [cell for at, cell in enumerate(row) if at != label]
    return len(row) > len(below) and any(_DATE_LABEL.search(cell) for cell in others)


def _timed_value(cell: str) -> date | None:
    """The date a cell holds with nothing else but a weekday and a time of day ("Montag, 14.12.2026, 10:40 Uhr")."""
    cell = cell.strip()
    end = max((end for _, end, _ in date_spans(cell)), default=0)
    return _value(cell[:end]) if end == len(cell) or TIME_ONLY.match(cell[end:]) else None


def _in_service_block(text: str) -> list[date]:
    """Days an info block or a form gives as the value of a label for the letter's service — a delivery word that isn't
    weak ("Zugestellt am", "Tag der Zustellung"), or the service itself
    (:data:`~ordnung.ingest.service_notes.SERVICE_LABEL`: "Ersatzzustellung am") —, with the server's time of day beside
    it or not: the next cell of its line, or the cell right under it, in a next line of as many cells ("Erlassen am
    Ersatzzustellung am" over "11.12.2026   14.12.2026") — never one with a label of its own beside it (an empty
    "Zugestellt am:" over "Termin:   17.11.2026, 10:00 Uhr"), nor a lone date under two columns, which may be the other
    one's: a server fills the field in on the envelope, so on the letter it is often empty. The dates further down the
    label's column count too: a table of the parties, each served on its own day, settles none."""
    rows = [_CELLS.split(line.strip()) for line in text.split("\n")]
    found: list[date] = []
    for index, row in enumerate(rows):
        below = rows[index + 1] if index + 1 < len(rows) else []
        for at, cell in enumerate(row):
            if not _names_service(cell):
                continue
            day = _timed_value(row[at + 1]) if at + 1 < len(row) else None
            if day is None and len(below) == len(row) and not _another_s(row, at, below, at):
                day = _timed_value(below[at])
                for lower in rows[index + 2 :] if day is not None else ():
                    if len(lower) != len(row) or (further := _timed_value(lower[at])) is None:
                        break
                    found.append(further)
            if day is not None:
                found.append(day)
    return found


def _names_service(cell: str) -> bool:
    """Whether a cell is a label for the day of the letter's service (:func:`_in_service_block`)."""
    return bool(SERVICE_LABEL.fullmatch(cell)) or any(
        not _weak(cue) and _LABEL_TAIL.match(cell[cue.end() :]) for cue in _delivery_cues(cell)
    )


def _delivered_in(cell: str, lead: str = "", *, deposit: bool = False) -> date | None:
    """The delivery day one cell states (see the module), else ``None``. ``lead``: the words of the line above that go
    on into it (:func:`_led`) — no day is read from them, but what they say of the cell's holds ("… muss dem Amt
    spätestens" over "am 20.11.2026 zugegangen sein"); ``deposit``: as for :func:`_delivery_cues`."""
    said, at = (f"{lead} {cell}", len(lead) + 1) if lead else (cell, 0)
    cues = _delivery_cues(said, at, deposit=deposit)
    if not cues or _DELIVERY_PENDING.search(said):
        return None
    spans = [(start + at, end + at, mention) for start, end, mention in date_spans(cell)]
    if any(cue["ack"] and _FIRST_PERSON.search(_clause(said, cue)[0]) for cue in cues):
        # "Ich habe die Kündigung vom 18.11.2026 am 19.11.2026 erhalten": the first date names the letter itself
        spans = [span for span in spans if not _DOCUMENT_DATE_BEFORE.search(said[at : span[0]])]
    days = {day for _, _, mention in spans if (day := mention.as_date())}
    if len(days) != 1 or len({(start, end) for start, end, _ in spans}) != 1:
        return None
    start, end, _ = spans[0]
    if _DELIVERY_CONDITION.search(said[:end]) or not_served_on(said, start, end):
        return None
    if all(_weak(cue) for cue in cues):
        return days.pop() if _weak_day(said, cues, start, end) else None
    beside = any(cue.end() <= start and not said[cue.end() : start].strip() for cue in cues)
    if not (beside or _DELIVERY_DAY_HEAD.search(said[at:start])):
        return None
    return days.pop()


def _led(above: str, line: str) -> str:
    """The words of the line ``above`` that go on into ``line``, from their sentence's start: when ``line`` starts with a
    small letter or ``above`` ends in the middle of a phrase (:func:`~ordnung.ingest.service_notes.goes_on`), both one
    column wide — else none: a label's or a heading's line stands alone."""
    if not goes_on(above, line) or _CELLS.search(above) or _CELLS.search(line):
        return ""
    return above[max((match.end() for match in _CELL_CLAUSE_START.finditer(above)), default=0) :].strip()


def _led_cells(text: str) -> list[tuple[str, str]]:
    """The cells of a page's lines (a line, or one column of a laid-out line), each with the words of the line above
    that go on into it (:func:`_led`)."""
    lines = [line.strip() for line in text.split("\n")]
    return [
        (_led(above, line), cell)
        for above, line in itertools.pairwise(["", *lines])
        for cell in _CELLS.split(line)
    ]


def _delivered(text: str, *, deposit: bool = False) -> list[date]:
    """Delivery days written beside their delivery word, one cell at a time (see the module), each line with the words
    of the line above that go on into it (:func:`_led`)."""
    return [
        day
        for lead, cell in _led_cells(text)
        if (day := _delivered_in(cell, lead, deposit=deposit)) is not None
    ]


#: A page that shows the envelope of a formal service (the yellow Zustellungsumschlag of a Postzustellungsurkunde):
#: its name, the server's instructions ("Vom Zusteller auszufüllen", "Bei der Zustellung ist auf der Sendung das Datum
#: der Zustellung zu vermerken"), or its order to the postal service ("Zustellungsauftrag") beside its heading
#: ("Förmliche Zustellung", "Postzustellung") — never a "Zustellungsauftrag" alone, which may be the person's own
#: order to a bailiff.
SERVICE_ENVELOPE = re.compile(
    r"\bzustellungsumschlag\b|\bvom\s+zusteller\s+auszufüllen\b"
    r"|\bdatum\s+der\s+zustellung\s+(?:ist\s+)?(?:auf\s+der\s+sendung\s+)?zu\s+vermerken\b"
    r"|\bzustellungsauftrag\b.{0,80}?\b(?:förmliche\s+zustellung|postzustellung)\b"
    r"|\b(?:förmliche\s+zustellung|postzustellung)\b.{0,80}?\bzustellungsauftrag\b",
    re.IGNORECASE,
)
#: The server's note on such an envelope, beside the date written by hand: "Zugestellt am", "zugest.", "Zust.",
#: "Zustellung" — also with its first letter split off by the page's text layer ("ugestellt am" under a lone "Z"), or
#: its last ("zugestell" beside "t").
_STAMP_WORD = r"(?:z?ugestellt|zugestell|zugest\.?|zust\.?|zustellung|zustell(?:ungs)?datum)"
#: A cell that holds the note and its one date, in either order ("Zugestellt am 21.11.2026", "am 04.11.2026
#: zugestellt", "zugest. 21.11.2026"): what remains once the date is taken out.
_STAMP_REST = re.compile(rf"(?:am\s+)?{_STAMP_WORD}(?:\s+am)?|am\s+{_STAMP_WORD}", re.IGNORECASE)
#: A line that holds the note alone, its date on the line above or below ("21.11.2026" over "ugestellt am").
_STAMP_LABEL = re.compile(rf"\s*{_STAMP_WORD}(?:\s+am)?\s*:?\s*", re.IGNORECASE)
#: Such a date line: the date alone, after "am", a colon or a stray letter of the note ("t 24.11.2026").
_STAMP_VALUE_HEAD = re.compile(r"\s*(?:am|[^\w\s]|[^\W\d_])?\s*", re.IGNORECASE)
#: How far apart (a share of the page's width) two pieces of a line are another cell of it: an envelope's address
#: field and its server's note share their lines.
_CELL_GAP = 0.03


def shows_service_envelope(page: PageInput) -> bool:
    """Whether the page shows the envelope of a formal service (:data:`SERVICE_ENVELOPE`) in its visible text."""
    return bool(SERVICE_ENVELOPE.search(" ".join(_text(page).split())))


def _stamp_day(cell: str) -> date | None:
    """The day a cell of an envelope gives as the server's note and its date (:data:`_STAMP_REST`), else ``None``."""
    spans = date_spans(cell)
    days = {day for _, _, mention in spans if (day := mention.as_date())}
    if len(days) != 1 or len({(start, end) for start, end, _ in spans}) != 1:
        return None
    start, end, _ = spans[0]
    rest = " ".join(f"{cell[:start]} {cell[end:]}".replace(":", " ").replace("-", " ").split())
    return days.pop() if _STAMP_REST.fullmatch(rest) else None


def _stamp_value(line: str) -> date | None:
    """The one date a line of an envelope holds alone (:data:`_STAMP_VALUE_HEAD`), else ``None``."""
    spans = date_spans(line)
    days = {day for _, _, mention in spans if (day := mention.as_date())}
    if len(days) != 1 or len({(start, end) for start, end, _ in spans}) != 1:
        return None
    start, end, _ = spans[0]
    return days.pop() if _STAMP_VALUE_HEAD.fullmatch(line[:start]) and not line[end:].strip(" .") else None


def _page_words(page: PageInput) -> list[tuple[str, float, float, float, float]]:
    """The page's word boxes ``(text, x0, y0, x1, y1)``, relative to the page (none for a photo's transcript)."""
    if isinstance(page, tuple):
        rows: Sequence[Any] = page[2]
    else:
        rows = page.words
    words = []
    for row in rows:
        text, x0, y0, x1, y1 = (row.text, row.x0, row.y0, row.x1, row.y1) if hasattr(row, "x0") else row
        words.append((fold_punctuation(str(text)), float(x0), float(y0), float(x1), float(y1)))
    return words


def _visual_cells(words: Sequence[tuple[str, float, float, float, float]]) -> list[str]:
    """The page's lines as they are seen, from its word boxes: words whose boxes share most of their height stand on
    one line, read left to right; pieces whose boxes touch or overlap are one word ("17.04.20" and "25" of a date
    written by hand, "Z" and "ugestellt"), and a wide gap starts another cell (:data:`_CELL_GAP`). A text layer may
    put a hand-written note's pieces on lines of their own, out of order."""
    lines: list[list[tuple[str, float, float, float, float]]] = []
    for word in sorted(words, key=lambda word: (word[2] + word[4]) / 2):
        for line in lines:
            top, bottom = min(other[2] for other in line), max(other[4] for other in line)
            overlap = min(bottom, word[4]) - max(top, word[2])
            if overlap >= 0.5 * min(bottom - top, word[4] - word[2]):
                line.append(word)
                break
        else:
            lines.append([word])
    cells: list[str] = []
    for line in lines:
        cell, right = "", None
        for text, x0, _, x1, _ in sorted(line, key=lambda word: word[1]):
            if right is None:
                cell = text
            elif x0 - right > _CELL_GAP:
                cells.append(cell)
                cell = text
            else:
                cell += text if x0 <= right else f" {text}"
            right = x1 if right is None else max(right, x1)
        cells.append(cell)
    return cells


def _envelope_days(page: PageInput) -> list[date]:
    """The day the server wrote on the envelope of a formal service a page shows (:func:`shows_service_envelope`):
    a cell with the note and its date (:func:`_stamp_day`) — in the page's lines as they are seen, rebuilt from its
    word boxes (:func:`_visual_cells`), or in its text —, or a line with the note alone and the date alone on the line
    right above or below it, as a text layer may give a note written by hand ("21.11.2026" over "ugestellt am").
    § 180 S. 3 ZPO: the server notes the day of service on the envelope."""
    if not shows_service_envelope(page):
        return []
    text = _text(page)
    lines = text.split("\n")
    cells = [cell for line in lines for cell in _CELLS.split(line.strip())] + _visual_cells(_page_words(page))
    found = [day for cell in cells if (day := _stamp_day(cell)) is not None]
    for index, line in enumerate(lines):
        if not _STAMP_LABEL.fullmatch(line):
            continue
        beside = {
            day
            for other in (
                lines[index - 1] if index else "",
                lines[index + 1] if index + 1 < len(lines) else "",
            )
            if (day := _stamp_value(other)) is not None
        }
        if len(beside) == 1:
            found.append(beside.pop())
    return found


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
    module). A day it gives for depositing the document is none beside the day the notice of the deposit was left
    (:attr:`~ordnung.ingest.service_notes.Served.deposited`), and a letter that was deposited was collected on the day
    it was handed over or received, not served (:attr:`~ordnung.ingest.service_notes.Served.deposit`). A line with two
    dates settles none by itself (:func:`_delivered_in`): when the server's note is one of them, the others it writes
    beside a delivery word count as days too, and the engine settles on none."""
    texts = [with_sides(_text(page)) for page in pages]
    served = [served_days(text) for text in texts]
    deposit = any(note.deposit for note in served)
    dropped = _not_service(served)
    found: list[date] = []
    for page, text, note in zip(pages, texts, served, strict=True):
        found += [
            *_delivered(text, deposit=deposit),
            *_in_info_block(text, lambda cell: _delivery_label(cell, deposit=deposit)),
            *_in_service_block(text),
            *note.days,
            *(day for _, cell in _led_cells(text) for day in _beside_note(cell, note.days, deposit=deposit)),
            *_envelope_days(page),
        ]
    return _unique([day for day in found if day not in dropped])


def _not_service(served: Sequence[Served]) -> set[date]:
    """The days the notes on a letter's pages give for something else than its service: the deposit's, and, once a page
    says it was deposited, the day it was handed over (:class:`~ordnung.ingest.service_notes.Served`)."""
    dropped = {day for note in served for day in note.deposited}
    if any(note.deposit for note in served):
        served_on = {day for note in served for day in note.days if day not in note.handed}
        dropped |= {day for note in served for day in note.handed} - served_on
    return dropped


def _beside_note(cell: str, noted: Sequence[date], *, deposit: bool) -> set[date]:
    """The other days a cell gives for a delivery (:func:`_beside_delivery_in_sentence`) when a note of formal service in
    it gives one of ``noted``: "Ihnen zugestellt am 11.11.2026, am 16.11.2026 Ihrer Tochter übergeben"."""
    if not noted:
        return set()
    days = {day for _, _, mention in date_spans(cell) if (day := mention.as_date())}
    if len(days) < 2 or days.isdisjoint(noted):
        return set()
    return {
        day
        for sentence in _sentences(cell)
        for day in _beside_delivery_in_sentence(sentence, deposit=deposit) - set(noted)
    }


def _received(text: str, start: int, end: int) -> bool:
    """Whether the date at ``text[start:end]`` is written as the day the letter was received (an "Eingang" stamp,
    "eingegangen am …", "am … bei uns eingegangen"): delivery, never posting."""
    return bool(
        _RECEIVED_BEFORE.search(text[max(0, start - _REACH) : start])
        or _RECEIVED_AFTER.match(text[end : end + _REACH])
    )


def printed_days(pages: Sequence[PageInput]) -> frozenset[date]:
    """Every day the letter's visible text writes in full, in any format it uses ("21.11.2026", "21.11.26",
    "21. November 2026", "2026-11-21" …; both readings of an ambiguous "03/05/2026"), never its hidden text nor a day
    it writes as the day it was received (:func:`_received`: an "Eingang" stamp is delivery, never posting): a later
    posting day the reading names counts only when it is one of them (``RuleContext.printed_days``,
    :func:`ordnung.rules.deadlines.stated_posting_day`)."""
    return frozenset(
        day
        for page in pages
        for text in (_text(page),)
        for start, end, mention in date_spans(text)
        if (day := mention.as_date()) and not _received(text, start, end)
    )


def _masked(text: str, spans: Sequence[tuple[int, int, date]]) -> str:
    """``text`` with its dates' characters blanked, so that a date's own dots ("21. November 2026") end no
    sentence."""
    chars = list(text)
    for start, end, _ in spans:
        chars[start:end] = "0" * (end - start)
    return "".join(chars)


def _beside_sending(text: str) -> set[date]:
    """The days written in the sentence of a word for sending the letter off, at most two reaches from it — a
    sending word that isn't the rule a notice explains nor a sending yet to come (as :func:`_in_sentences`), and a
    day no word ties to another event or to its delivery (:data:`_OTHER_BEFORE`, :data:`_OTHER_AFTER`,
    :data:`_DELIVERED_BEFORE`, :data:`_DELIVERED_AFTER`: a due day, a debit, an appointment) nor writes as received
    (:func:`_received`), and no other date of the sentence nearer the word: the sending word's own date is the nearest
    one ("Versand: 16.12.2026, Abbuchung am 21.12.2026", "am 16.12.2026 versandt und buchen den Betrag am 21.12.2026
    ab" — the second is the debit's)."""
    spans = [(start, end, day) for start, end, mention in date_spans(text) if (day := mention.as_date())]
    masked = _masked(text, spans)
    found: set[date] = set()
    for cue in _CUE.finditer(text):
        if (
            cue["stamp"]
            or _RULE_BEFORE.search(text[max(0, cue.start() - _REACH) : cue.start()])
            or _pending(text, cue.start(), cue.end())
        ):
            continue
        low = max((end.end() for end in _SENTENCE_END.finditer(masked, 0, cue.start())), default=0)
        stop = _SENTENCE_END.search(masked, cue.end())
        high = stop.start() if stop else len(text)
        nearest = min(
            (
                max(start - cue.end(), cue.start() - end)
                for start, end, _ in spans
                if low <= start and end <= high
            ),
            default=0,
        )
        found |= {
            day
            for start, end, day in spans
            if low <= start
            and end <= high
            and max(start - cue.end(), cue.start() - end) <= min(2 * _REACH, nearest)
            and not _OTHER_BEFORE.search(text[low:start])
            and not _DELIVERED_BEFORE.search(text[low:start])
            and not _OTHER_AFTER.match(text[end:high])
            and not _DELIVERED_AFTER.match(text[end:high])
            and not _received(text, start, end)
        }
    return found


def posting_word_days(pages: Sequence[PageInput]) -> frozenset[date]:
    """Every day the letter's visible text writes as a day it was sent off: the days :func:`stated_posting_days`
    finds, and — a looser reading — any day in the sentence of a word for sending it (:func:`_beside_sending`: "Der
    Bescheid wurde am Montag, dem 23.11.2026, von der Poststelle an Sie abgesandt"). A later posting day the
    reading names counts only when it is one of them (``RuleContext.posting_word_days``,
    :func:`ordnung.rules.deadlines.stated_posting_day`): never a day the letter writes only elsewhere — its
    deemed-delivery day ("gilt … am 22.11.2026 als bekannt gegeben"), a due day, an appointment, an e-mail's header."""
    found = set(stated_posting_days(pages))
    for page in pages:
        found |= _beside_sending(_text(page))
    return frozenset(found)


def _beside_delivery(cell: str, lead: str = "", *, deposit: bool = False) -> set[date]:
    """The days one cell (after its ``lead``, as for :func:`_delivered_in`) writes beside a delivery word that states
    this letter's delivery and isn't weak (:func:`_delivery_cues`, :func:`_weak`), with no delivery yet to come or
    condition in the cell, and no word tying the day to another event or document (:data:`_OTHER_BEFORE`,
    :data:`_OTHER_AFTER`: "die Kündigung vom 18.11.2026")."""
    said, at = (f"{lead} {cell}", len(lead) + 1) if lead else (cell, 0)
    cues = [cue for cue in _delivery_cues(said, at, deposit=deposit) if not _weak(cue)]
    if not cues or _DELIVERY_PENDING.search(said) or _DELIVERY_CONDITION.search(said):
        return set()
    return {
        day
        for start, end, mention in date_spans(cell)
        if (day := mention.as_date())
        and not _OTHER_BEFORE.search(said[max(at, start + at - 2 * _REACH) : start + at])
        and not _OTHER_AFTER.match(said[end + at : end + at + 2 * _REACH])
        and not not_served_on(said, start + at, end + at)
    }


#: Goods delivered, in the past ("Unser Auslieferungsteam hat Ihnen heute, am 18.11.2026, den Tisch geliefert", "Die
#: Ware wurde am … ausgeliefert"): the day a withdrawal period runs from (§ 356 Abs. 2 Nr. 1 BGB), which a delivery
#: note handed over with the goods writes as its own.
_GOODS_DELIVERED = re.compile(r"\b(?:geliefert|ausgeliefert|angeliefert|delivered)\b", re.IGNORECASE)
_DONE_TENSE = re.compile(
    r"\b(?:hat|haben|hatte|hatten|wurde|wurden|ist|sind|war|waren|has|have|had|was|were)\b", re.IGNORECASE
)
#: How many delivery words on each side of a day may be the nearest one (two kinds of them may overlap).
_AROUND = 3
#: Right before a day a sentence names as the day it happened: "am", "on", "heute, am".
_ON_DAY = re.compile(rf"\b(?:am|on)\s+{_WEEKDAY}{_DAY_ARTICLE_S}$", re.IGNORECASE)


def _beside_delivery_in_sentence(sentence: str, *, deposit: bool = False) -> set[date]:
    """The days one sentence of the running text (its lines joined) writes as the day of a delivery that happened:
    a delivery word that isn't weak (:func:`_delivery_cues`) or goods delivered in the past (:data:`_GOODS_DELIVERED`
    with :data:`_DONE_TENSE`), no delivery yet to come, planned or conditional in it (:data:`_DELIVERY_PENDING`,
    :data:`_DELIVERY_CONDITION`, :data:`_PENDING`), and the day after "am" or "on" (:data:`_ON_DAY`) with no word
    tying it to another event or document (:data:`_OTHER_BEFORE`, :data:`_OTHER_AFTER`) — and whose nearest delivery
    word is such a one: never a day the sender's own receipt names ("Wir haben Ihre Bestellung am … erhalten und am …
    geliefert": only the second)."""
    cues = [cue for cue in _delivery_cues(sentence, deposit=deposit) if not _weak(cue)]
    goods = list(_GOODS_DELIVERED.finditer(sentence)) if _DONE_TENSE.search(sentence) else []
    if not (cues or goods) or any(
        pattern.search(sentence) for pattern in (_DELIVERY_PENDING, _DELIVERY_CONDITION, _PENDING)
    ):
        return set()
    counted = {(word.start(), word.end()) for word in [*cues, *goods]}
    # a delivery word before one of the goods where both are as near
    words = sorted(
        (word.start(), word.end(), rank)
        for rank, kind in enumerate((_DELIVERY.finditer(sentence), goods))
        for word in kind
    )
    found = set()
    for start, end, mention in date_spans(sentence):
        day = mention.as_date()
        before = sentence[max(0, start - 2 * _REACH) : start]
        if (
            day is None
            or not _ON_DAY.search(before)
            or _OTHER_BEFORE.search(before)
            or _OTHER_AFTER.match(sentence[end : end + 2 * _REACH])
            or not_served_on(sentence, start, end)
        ):
            continue
        # one of the few words around the day: a page in one sentence takes linear time
        at = bisect.bisect_left(words, (start, start))
        nearest = min(
            words[max(0, at - _AROUND) : at + _AROUND],
            key=lambda word: (max(word[0] - end, start - word[1]), word[2]),
        )
        if nearest[:2] in counted:
            found.add(day)
    return found


def _sentences(text: str) -> list[str]:
    """The sentences of a page's running text, each with its lines joined (:data:`_SENTENCE_END`; a date's own dots
    end none)."""
    masked = _masked(text, [(start, end, date.min) for start, end, _ in date_spans(text)])
    bounds = [0, *(match.end() for match in _SENTENCE_END.finditer(masked)), len(text)]
    return [" ".join(text[low:high].split()) for low, high in itertools.pairwise(bounds) if high > low]


def delivery_word_days(pages: Sequence[PageInput]) -> frozenset[date]:
    """Every day the letter's visible text writes as the day it was delivered: the days :func:`stated_delivery_days`
    finds, and — a looser reading — any day in a cell with a delivery word that isn't weak (:func:`_beside_delivery`:
    "Die Kündigung vom 18.11.2026 wurde Ihnen am 19.11.2026 durch Boten überbracht"), or after "am" in a sentence of
    a delivery that happened, the goods' too (:func:`_beside_delivery_in_sentence`: "Unser Auslieferungsteam hat
    Ihnen heute, am 18.11.2026, den Esstisch geliefert"). A delivery day the reading names counts only when it is one
    of them (``RuleContext.delivery_word_days``: :func:`ordnung.rules.deadlines.read_delivery_day`,
    :func:`ordnung.rules.deadlines.grounded_delivery_day`): never a day something else is handed over or sent
    ("Ihre Arbeitspapiere erhalten Sie am 10.12.2026 per Post", "Übergabe am … um 10 Uhr")."""
    texts = [with_sides(_text(page)) for page in pages]
    served = [served_days(text, dated=True) for text in texts]
    deposit = any(note.deposit for note in served)
    found = {*stated_delivery_days(pages), *(day for note in served for day in note.days)} - _not_service(
        served
    )
    for text in texts:
        found |= {
            day for lead, cell in _led_cells(text) for day in _beside_delivery(cell, lead, deposit=deposit)
        }
        found |= {
            day
            for sentence in _sentences(text)
            for day in _beside_delivery_in_sentence(sentence, deposit=deposit)
        }
    return frozenset(found)


#: What a person or an authority starts an administrative matter with, as the letter that decides it names it: an
#: application (also a compound, "Bauantrag", a preliminary one, "Bauvoranfrage", or by its older name, "Baugesuch"),
#: an objection, a hearing.
_MATTER = (
    r"(?:\w*(?:antrag(?:s|es|e)?|voranfrage|gesuch(?:s|es)?)|widerspruch(?:s|es)?|anhörung(?:sschreibens?)?)"
)
#: Before the day such a step was taken: "Ihr Antrag vom", "Ihrem Antrag auf Erteilung einer Baugenehmigung vom", "Ihr
#: Antrag, den Sie am",
#: "Antrag, eingegangen am", "Eingang Ihres Antrags am", "Antragseingang:", "Antragstellung am", "Anhörung vom" — never
#: over another document ("Widerspruch gegen den Bescheid vom …": the day is the decision's).
_MATTER_BEFORE = re.compile(
    rf"\b(?:{_MATTER}(?:,(?=\s+(?:der|den|das)\s))?(?:\s+(?!(?:gegen|vom|bis)\b)(?!\w*(?:bescheid|rechnung|vertrag|beschluss|urteil))[\w.,§/-]+){{0,8}}?"
    r",?\s+(?:vom|(?:(?:ist|wurde|hier|bei\s+uns)\s+)*(?:eingegangen\s+)?am)"
    rf"|eingang\s+(?:ihres|des)\s+{_MATTER}\s*(?:am|vom|:)"
    r"|antrags?(?:eingang|datum|stellung)\s*(?:am|vom|:)"
    rf"|{_MATTER}\s+\((?:eingang|eingegangen)(?:\s+am)?\s*:?"
    r"|(?:Sie\s+beantragten|beantragten\s+Sie)(?:\s+(?!bis\b)[^\W\d]+){0,6}?\s+am)\s*$",
    re.IGNORECASE,
)
#: … and after it, for a day after "am" or "Schreiben vom": "Am 14.09.2024 haben Sie … beantragt", "Sie haben am
#: 14.09.2024 einen Antrag auf … gestellt", "Ihr am 14.09.2024 gestellter Antrag", "Mit Schreiben vom 02.10.2024 wurden
#: Sie … angehört", "… legten Sie Widerspruch ein", "… erhoben Sie Widerspruch", "am 02.12.2024 Widerspruch eingelegt".
_MATTER_AFTER = re.compile(
    r"^(?:[^.!?;]{0,160}?\b(?:beantragt(?:en)?|\w*(?:antrag|anträge|voranfrage|gesuch)\b[^.!?;]{0,160}?\b(?:gestellt|eingereicht)"
    r"|(?:stellten|reichten)\s+Sie\b[^.!?;]{0,80}?\b\w*(?:antrag|voranfrage|gesuch)"
    r"|erhoben\s+Sie\s+(?:[^\W\d]+\s+){0,3}?widerspruch|angehört"
    r"|gelegenheit\s+(?:zur\s+(?:stellungnahme|äußerung)|gegeben)"
    r"|widerspruch\s+(?:[^\W\d]+\s+){0,4}?(?:eingelegt|erhoben|ein(?=\s*(?:[.!?;,]|und\b|$))))\b"
    r"|\s*(?:bei\s+uns\s+|hier\s+)?(?:schriftlich\s+|elektronisch\s+)?(?:ein)?(?:gestellt|gegangen|gereicht|gelegt|erhoben)e[nrms]?\s+"
    rf"(?:[^\W\d]+\s+){{0,2}}?{_MATTER}\b)",
    re.IGNORECASE,
)
_MATTER_DAY = re.compile(r"\b(?:am|(?:schreiben|e-mail|mail)\s+vom)\s+$", re.IGNORECASE)
#: "am" after an application's words may be another thing's day. Never right after an article ("für Ihr am 14.02.2023
#: geborenes Kind", "der am … gekauften Wohnung"; a relative clause's "der" follows a comma), a birth or a death ("Max, geb.
#: am"), nor before "noch nicht gestellt" …
_OF_A_THING = re.compile(
    r"(?:^|[^,\s]\s+)(?:der|die|das|den|dem|des|eine?[mnrs]?|ihre?[mnrs]?|seine?[mnrs]?|unsere?[mnrs]?|deren|dessen)\s+am\s+$"
    r"|\b(?:geb\.?|geboren\w*|gestorben\w*|verstorben\w*)\s+am\s+$",
    re.IGNORECASE,
)
_NOT_YET = re.compile(
    r"^\s*(?:noch\s+nicht\b|nicht\s+(?:gestellt|eingereicht|eingegangen|eingelegt|erhoben)\b)", re.IGNORECASE
)
#: … and after another noun ("Antrag auf Eintragung der Eheschließung am") only with the application's filing after the day
#: ("Antrag auf Wohngeld am 12.08.2024 gestellt").
_NOUN_ON = re.compile(r"\b(?!(?:Sie|Wir|Uns)\b)[A-ZÄÖÜ][^\W\d_]*\s+am\s+$")
_MATTER_ON = re.compile(rf"\b(?:{_MATTER}|antrags?(?:eingang|datum|stellung))\s+am\s+$", re.IGNORECASE)
_FILED_AFTER = re.compile(
    r"^[^.;,]{0,80}?\b(?:gestellt|eingereicht|eingegangen|eingelegt|erhoben|ein(?=\s*(?:[.!?;,]|$)))\b",
    re.IGNORECASE,
)
#: … nor the first day of a time applied for ("Ihr Antrag auf Wohngeld vom 01.09.2024 bis 31.08.2025"): what stands
#: between it and the next day.
_UNTIL = re.compile(r"\s*(?:bis(?:\s+(?:zum|einschließlich))?|-)\s*", re.IGNORECASE)
#: An application the person had taken back ("Ihre Bauvoranfrage vom … hatten Sie zurückgenommen"): the start of this
#: matter only when the letter gives no other.
_HAD = re.compile(r"\b(?:hatten?|war(?:en)?)\b", re.IGNORECASE)
_WITHDRAWN = re.compile(r"\bzurück(?:genommen|gezogen)\b", re.IGNORECASE)
#: … never over a step the sentence sets at a later time ("… am 12.05.2023 entzogen und Sie haben nun einen Antrag …",
#: "… und im Oktober 2026 einen Antrag …": after the Länder switched in 2025).
_LATER_STEP = re.compile(
    r"\bund\s+(?:[^\W\d]+\s+){0,2}(?:(?:nun|nunmehr|jetzt)\b|im\s+[^\W\d]+\s+20(?:2[5-9]|[3-9]\d)\b)",
    re.IGNORECASE,
)
#: The same with the subject first: "Sie stellten am 14.09.2024 einen Antrag", "Sie erhoben am 02.12.2024 Widerspruch".
_YOU_STARTED = re.compile(r"\bSie\s+(?:stellten|reichten|erhoben)\s+am\s+$", re.IGNORECASE)
_A_MATTER_NEXT = re.compile(rf"^\s*(?:[^\W\d]+\s+){{0,3}}?{_MATTER}\b", re.IGNORECASE)
#: The matter by its own name, as this letter's: "Ihr Verfahren", "dieses Verwaltungsverfahren", "das Verfahren", "this
#: procedure" — never Verfahren in general ("Für Verfahren, die …"), nor a court's, a prosecutor's or an insolvency's, one
#: that makes a plan or a law ("das Bebauungsplanverfahren"), nor another person's ("das Verfahren Ihres Nachbarn").
_PROCEEDING = (
    r"(?:(?!(?:insolvenz|straf|ermittlungs|klage|gerichts|mahn|bußgeld|vergabe|eil|disziplinar|normenkontroll|gesetzgebungs"
    r"|raumordnungs|bebauungsplan|bauleitplan|flächennutzungsplan|planaufstellungs)\w*)\w*verfahren)"
)
_THIS_MATTER = (
    r"\b(?:ihr(?:e[mns]|es)?|dies(?:es|em)|das|dem|unser(?:e[mns]|es)?|(?:im\s+)?vorliegende[mns]?|your|this|the)\s+"
    r"(?:(?:vorliegende|hiesige|laufende|genannte|administrative)[mns]?\s+)?"
    rf"(?:{_PROCEEDING}|procedure|proceedings|case)"
    r"(?!\s+(?:gegen\s+)?(?:ihre[nrs]?|de[nrs]|eine[nrs]?)\s+(?:nachbar|mieter|vermieter|mitbewerber|konkurrent|dritte|andere))"
)
_BEGUN = (
    r"(?:begonnen|eingeleitet|eröffnet|anhängig|in\s+gang\s+gesetzt|began|begun|started|opened|initiated)"
)
#: Words between the matter, its day and the verb, none of which turns the statement round ("hat nicht vor dem … begonnen",
#: "erst nach dem …").
_PLAIN_WORDS = r"(?:(?!(?:nicht|nach|erst|keine?|not|after|only)\b)[^\W\d_]+\s+)"
#: A bound before a day: "vor dem 7. Februar 2025", "vor Inkrafttreten der Neufassung am 7. Februar 2025" (or "(7. Februar
#: 2025)"). The matter began the day before at the latest.
_BEFORE_DAY = (
    r"(?:(?:vor|before)\s+(?:dem\s+)?"
    r"|vor\s+(?:(?:der|dem|deren|dessen)\s+)?(?:in-?kraft-?treten|änderung|neufassung|neuregelung|umstellung)\s+"
    r"(?:[^\W\d_]+\s+){0,5}?(?:(?:am|zum|vom)\s+|\(\s*))"
)
#: "wie hier", "wie im vorliegenden Fall", "as in your case": what a rule in general says holds for this matter.
_LIKE_THIS = (
    r"\b(?<!nicht\s)(?<!not\s)(?:wie|as)\s+(?:auch\s+)?(?:hier|vorliegend|ihres|here|in\s+(?:your|this)\s+case"
    r"|(?:im|in|bei)\s+(?:(?:dem|diesem|ihrem|vorliegenden|hiesigen|konkreten)\s+)*(?:ihnen|\w*fall\w*|\w*verfahren|\w*antrag))\b"
)
#: The day the matter itself began, before that day: "Ihr Verfahren hat vor dem …", "Weil dieses Verfahren am …", "Das
#: Verfahren ist seit dem …", "Ihr bereits vor dem … (begonnenes Verfahren)", "Da Sie Ihren Antrag vor dem …", "Verfahren,
#: die - wie hier - vor dem …"; or the day it was pending on ("Ihr Verfahren war am …", "… zum Stichtag …": :data:`_ONGOING`).
_MATTER_ITSELF = re.compile(
    rf"(?:{_THIS_MATTER}(?:,\s+(?:das|welches|which|that))?\s+{_PLAIN_WORDS}{{0,9}}?"
    r"|(?P<whose>\b(?:ihr(?:e[mns]|es)?|dies(?:es|em)|das|dem|im|your)\s+(?:(?:bereits|schon|noch)\s+)?)"
    rf"|\b(?:ihr(?:e[mns]?)?|your)\s+(?:{_MATTER}|application)\s+{_PLAIN_WORDS}{{0,6}}?"
    rf"|{_LIKE_THIS}\s*[-,)]*\s*(?:(?:bereits|schon|noch)\s+)?)"
    rf"(?:(?P<before>{_BEFORE_DAY})|(?P<since>seit(?:\s+dem)?\s+|since\s+)|(?P<on>(?:am|on)\s+)"
    r"|(?:(?:zum|am)\s+(?:stichtag\s*,?\s*)?(?:dem\s+)?|\(\s*(?:am\s+)?))$",
    re.IGNORECASE,
)
#: … and after it, its beginning: "… begonnen", "… eingeleitet wurde", "… anhängig", "… bei uns gestellt haben", "…
#: eingegangen", or before its name, where only "Ihr" or "das" stands before the day (:data:`_BEGUN_MATTER`: "… begonnenes
#: Verfahren", "… gestellter Antrag") — or the verb stands before the day ("Ihr Verfahren begann vor dem …").
_BEGUN_MATTER = (
    rf"(?:{_BEGUN}e[mnrs]?\s+{_PROCEEDING}"
    rf"|(?:gestellt|eingereicht|eingegangen|eingelegt)e[mnrs]?\s+(?:[^\W\d_]+\s+){{0,2}}?{_MATTER})"
)
_BEGUN_ON = (
    rf"(?:{_BEGUN_MATTER}|{_BEGUN}|gestellt|eingereicht|eingegangen|eingelegt|submitted|received|filed)"
)
_MATTER_ITSELF_AFTER = re.compile(rf"^[\s,)]*{_PLAIN_WORDS}{{0,4}}?{_BEGUN_ON}\b", re.IGNORECASE)
_MATTER_NAMED_AFTER = re.compile(rf"^[\s,)]*{_PLAIN_WORDS}{{0,5}}?{_BEGUN_MATTER}\b", re.IGNORECASE)
_MATTER_BEGAN = re.compile(
    r"\b(?:begann|läuft|began|started|was\s+(?:opened|initiated|started|submitted|received|filed))\s+(?:[^\W\d_]+\s+){0,8}$",
    re.IGNORECASE,
)
#: … or that it was already going on that day, so it began before it: "… war am 1. Januar 2025 bereits anhängig", "… lief am
#: … schon", "… am … noch nicht abgeschlossen". An authority says so of the day the new law came into force to say that the
#: old one holds. Never "wurde am … anhängig", its first day.
_ONGOING = re.compile(
    rf"^[\s,)]*{_PLAIN_WORDS}{{0,3}}?(?:(?:bereits|schon|noch|already|still)\s+{_PLAIN_WORDS}{{0,4}}?"
    rf"(?:{_BEGUN_ON}|lief|laufend|vorlag|vor(?=\s*(?:[.!?;,]|$))|im\s+gang\w*|pending|open)\b"
    r"|(?:noch\s+)?nicht\s+(?:[^\W\d_]+\s+){0,3}?(?:abgeschlossen|beendet|entschieden|beschieden|erledigt)\b)",
    re.IGNORECASE,
)
_PENDING_ON = re.compile(r"^\s*\)?\s*(?:anhängig|pending)\b(?!\s+(?:geworden|gemacht)\b)", re.IGNORECASE)
_PENDING_BEFORE = re.compile(r"\b(?:anhängig|lief|pending)\s+(?:[^\W\d_]+\s+){0,4}\(?\s*$", re.IGNORECASE)
_BECAME = re.compile(r"\b(?:wurde|became)\b", re.IGNORECASE)
#: … never a rule that leaves open whether this matter is one of those: "Wenn Ihr Verfahren vor dem … begonnen hat", "Hat
#: Ihr Verfahren vor dem … begonnen, gilt …", "§ 102b setzt voraus, dass das Verfahren vor dem … begonnen wurde", "Dazu
#: müsste das Verfahren vor dem … begonnen haben" — nor one the next sentence says does not hold ("Das ist hier nicht der
#: Fall").
_MATTER_OPEN = re.compile(
    r"\b(?:wenn|falls|sofern|soweit|ob|if|whether|unless|muss|müssen|müssten?|hätten?|wären?|must)\b[^,]*$"
    r"|(?-i:\b(?:Hat|Haben|Ist|Sind|Wurden?|War|Waren|Sollten?|Has|Have|Had|Was|Were|Did)\b)[^,]*$"
    r"|\bsetz(?:t|en|te)\s+(?:[^\W\d_]+\s+){0,4}?voraus\b|\bvoraus(?:setzung|gesetzt)\b|\brequires?\s+that\b",
    re.IGNORECASE,
)
_MATTER_OPEN_AFTER = re.compile(r"^[^.;,]{0,80}?\b(?:muss|müssen|müssten?|hätten?|wären?)\b", re.IGNORECASE)
_NOT_SO = re.compile(
    r"^\s*(?:(?:das|dies|so|this|that)\s+(?:ist|war|is)\s+(?:[^\W\d_]+\s+){0,6}?(?:nicht|not)\s+(?:der\s+fall|so|the\s+case)"
    r"|(?:das|dies)\s+trifft\s+(?:[^\W\d_]+\s+){0,6}?nicht\s+zu)\b",
    re.IGNORECASE,
)
#: How far (characters) from a day the words that make it the start of a matter are read: a sentence of a thousand days
#: is read once, not once for each.
_MATTER_REACH = 400
#: A form's label over or beside such a day, alone in its cell: "Ihr Antrag vom", "Antrag vom", "Antragsdatum".
_MATTER_LABEL = re.compile(
    rf"(?:(?:ihre?[mns]?|der|zum)\s+)?(?:{_MATTER}\s+(?:vom|eingegangen\s+am)|antrags?(?:eingang|datum))\s*:?",
    re.IGNORECASE,
)


def _matter_itself(head: str, tail: str, following: str, day: date) -> date | None:
    """The day by which the matter had begun, when the words before (``head``) and after (``tail``) a ``day`` say that
    this letter's own matter began on it, or before it (:data:`_BEFORE_DAY`, :data:`_ONGOING`: then the day before), else
    ``None``. ``following``: the next sentence, which may deny it (:data:`_NOT_SO`)."""
    said = _MATTER_ITSELF.search(head)
    if said is None or (said["whose"] and not _MATTER_NAMED_AFTER.match(tail)):
        return None
    if _MATTER_OPEN_AFTER.search(tail) or _NOT_SO.search(following):
        return None
    if _MATTER_OPEN.search(head) and not re.match(_LIKE_THIS, said.group(), re.IGNORECASE):
        return None
    begins = _MATTER_ITSELF_AFTER.match(tail) or _MATTER_BEGAN.search(head)
    if said["before"]:
        return day - timedelta(days=1) if begins else None
    if not said["since"] and (
        _ONGOING.match(tail)
        or ((_PENDING_ON.match(tail) or _PENDING_BEFORE.search(head)) and not _BECAME.search(said.group()))
    ):
        return day - timedelta(days=1)
    return day if begins and (said["since"] or said["on"]) else None


def _step_taken(head: str, tail: str) -> bool:
    """Whether the day between ``head`` and ``tail`` is the day of a step that began a matter (:data:`_MATTER_BEFORE`),
    and not of something in the words of the application (:data:`_OF_A_THING`)."""
    named = _MATTER_BEFORE.search(head)
    if named is None:
        return False
    if not head.rstrip().lower().endswith("am"):
        return True
    if _OF_A_THING.search(head) or _NOT_YET.match(tail):
        return False
    if _NOUN_ON.search(head) is None or _MATTER_ON.search(head) or "beantragten" in named.group().lower():
        return True
    return _FILED_AFTER.match(tail) is not None


def matter_begun_days(pages: Sequence[PageInput]) -> tuple[date, ...]:
    """The days the letter gives for a step that began the matter it decides, each once: an application ("Ihr Antrag
    vom 14.09.2024", "Am 14.09.2024 haben Sie … beantragt", a form's column "Ihr Antrag vom" over its date), an
    objection ("Auf Ihren Widerspruch vom …") or a hearing ("Anhörung vom …", "mit Schreiben vom … angehört") — or the
    matter itself ("Das Verfahren wurde am … eingeleitet"); one it says began before a day ("Das Verfahren begann vor dem
    1. Januar 2025") or was pending on it ("Ihr Verfahren war am 1. Januar 2025 bereits anhängig") began the day before
    that at the latest (:func:`_matter_itself`). An application the person had taken back counts only when the letter
    gives no other start.

    Baden-Württemberg, Bavaria and Mecklenburg-Vorpommern keep the old law, and its 3rd day of delivery, for a matter
    begun before they moved to the 4th (§ 102b LVwVfG, Art. 98 BayVwVfG, § 120a VwVfG M-V): the engine reads only a day
    before that switch from here (``RuleContext.matter_days``), and only to keep the earlier date. Such a day found for
    another matter makes a date a day early, never late."""
    found: list[date] = []
    withdrawn: list[date] = []
    for page in pages:
        text = _text(page)
        for sentence, following in itertools.pairwise([*_sentences(text), ""]):
            spans = date_spans(sentence)
            for at, (start, end, mention) in enumerate(spans):
                day = mention.as_date()
                if day is None:
                    continue
                head, tail = (
                    sentence[max(0, start - _MATTER_REACH) : start],
                    sentence[end : end + _MATTER_REACH],
                )
                if at + 1 < len(spans) and _UNTIL.fullmatch(sentence, end, max(end, spans[at + 1][0])):
                    continue  # the first day of a time applied for
                begun = _matter_itself(head, tail, following, day)
                after = _MATTER_AFTER.match(tail) if _MATTER_DAY.search(head) else None
                if begun is None and (
                    _step_taken(head, tail)
                    or (after is not None and not _LATER_STEP.search(after.group()))
                    or (_YOU_STARTED.search(head) and _A_MATTER_NEXT.match(tail))
                ):
                    begun = day
                if begun is not None:
                    taken_back = _WITHDRAWN.search(tail) and _HAD.search(f"{head} {tail}")
                    (withdrawn if taken_back else found).append(begun)
        rows = [_CELLS.split(line.strip()) for line in text.split("\n") if line.strip()]
        for row, below in itertools.pairwise([*rows, []]):
            for at, cell in enumerate(row):
                if _MATTER_LABEL.fullmatch(cell):
                    values = [
                        _value(cells[index])
                        for cells, index in ((row, at + 1), (below, at))
                        if index < len(cells)
                    ]
                    found += [day for day in values if day][:1]
    return _unique(found or withdrawn)


#: What a letter counts its delivery from: its posting ("Aufgabe zur Post", also "der Aufgabe dieses Bescheids zur Post",
#: "Übergabe an die Deutsche Post AG"), or an electronic one's sending ("Absendung"), or the day of either ("Versanddatum").
_SENDING_OFF = (
    r"(?:(?:aufgabe|einlieferung|übergabe)\s+(?:de[sr]\s+[^\W\d_]+\s+|diese[sr]\s+[^\W\d_]+\s+)?"
    r"(?:(?:zur|bei\s+der)\s+post|an\s+(?:die|den|das|einen?)\s+(?:(?:deutsche[nr]?|beauftragten?)\s+)?(?:post|zustell|brief)\w*)"
    r"|postaufgabe|absendung|absendens?|versendung|(?:post)?versand(?:e?s)?|versendens?|übersendung|zusendung|übermittlung"
    r"|(?:post)?ausgangs?|poststempels?"
    r"|(?:versand|versendungs|absende|absendungs|aufgabe|postaufgabe|einlieferungs|(?:post)?ausgangs)(?:datums?|tag(?:e?s)?))\b"
)
#: … or the letter's own date, the stand-in for it: "nach dem Datum dieses Bescheides", "nach dem Bescheiddatum".
_OWN_DATE = (
    r"(?:(?:ausstellungs)?datum\s+(?:diese[rs]|de[rs]|ihre[rs])\s+(?:vorliegenden\s+)?"
    r"\w*(?:bescheid|schreiben|brief|verfügung|entscheidung|mitteilung)\w*|(?:bescheid|brief|ausstellungs)datum"
    r"|(?:oben\s*(?:genannten|stehenden|angegebenen)|umseitigen)\s+datum)\b"
)


def _day_after(digit: str, ordinal: str, number: str, english: str, english_number: str) -> re.Pattern[str]:
    """A day counted from the letter's posting or sending, by its ordinal and its number: "am dritten Tag nach der Aufgabe
    zur Post", "mit dem dritten Tage nach Absendung", "am 3.Tag, nachdem er zur Post gegeben wurde", "drei (3) Tage nach dem
    Tag der Aufgabe zur Post", "drei Tage ab dem Versanddatum", "am dritten auf die Aufgabe zur Post folgenden Tag", "on
    the third day after it was posted", "three days after the date of posting"; ``own``: from the letter's own date;
    ``then``: "am dritten Tag danach", where the words before name the posting. Never Werktage (another count), nor "am
    dritten, seit 2025 am vierten Tag nach …"."""
    both = rf"(?:\s*\(\s*(?:{number}|{english_number}|{digit})\s*\))?"  # "drei (3) Tage"
    return re.compile(
        rf"\b(?:(?:{ordinal}n?(?:\s*\(\s*{digit}\.\s*\))?\s+|{digit}\.\s*)(?:kalender)?tag(?:es?)?"
        rf"|(?:{number}|{digit}){both}\s+(?:kalender)?tagen?)(?:\s*,)?\s+"
        rf"(?:(?:nach|ab|seit)\s+(?:[^\W\d_]+\s+){{0,5}}?(?:{_SENDING_OFF}|(?P<own>{_OWN_DATE}))"
        rf"|(?:nachdem|an\s+dem)\s+(?:[^\W\d_]+\s+){{0,6}}?(?:{_SENT})\b|der\s+auf\s+(?:die|den)\s+{_SENDING_OFF}"
        r"|(?P<then>danach|darauf|später)\b)"
        rf"|\b(?:{ordinal}n|{digit}\.)\s+(?:auf\s+(?:die|den)|der|dem)\s+(?:tag\s+der\s+)?{_SENDING_OFF}\s+folgenden\s+(?:kalender)?tage?\b"
        rf"|\b(?:(?:{english})\s+(?:calendar\s+)?day|(?:{english_number}|{digit}){both}\s+(?:calendar\s+)?days)\s+"
        r"(?:after|following|from)\s+(?:[^\W\d_]+\s+){0,6}?"
        r"(?:posting|posted|mailing|mailed|dispatch|dispatched|sending|sent|post"
        r"|(?P<own_en>date\s+of\s+(?:this|the)\s+(?:letter|decision|notice)))\b",
        re.IGNORECASE,
    )


#: The 3rd day after it, or three days — and the 4th, which a letter may state for one way of sending while an old text of
#: it still states the 3rd for another (:func:`states_third_day`).
_THIRD_DAY = _day_after("3", "dritte", "drei", "third|3rd", "three")
_FOURTH_DAY = _day_after("4", "vierte", "vier", "fourth|4th", "four")
#: The old rule by its name, "Es gilt die Drei-Tage-Fiktion", "die dreitägige Bekanntgabefiktion bleibt maßgeblich", "die
#: Fiktion des dritten Tages"; a "Drei-Tage-Regel" only in a sentence on notification (:data:`_NOTIFIED`): there is one for
#: sick notes too.
_THIRD_DAY_NAMED = re.compile(
    r"\b(?:(?:drei|3)-?tages?-?(?:(?:bekanntgabe|zugangs|zustell(?:ungs)?)-?)?(?:fiktion|regel(?:ung)?|vermutung)"
    r"|dreitägigen?\s+(?:(?:bekanntgabe|zugangs|zustell(?:ungs)?)-?)?(?:fiktion|vermutung)"
    r"|(?:(?:bekanntgabe|zugangs|zustell(?:ungs)?)-?)?(?:fiktion|vermutung)\s+(?:von\s+(?:drei|3)\s+tagen|des\s+(?:dritten\s+|3\.\s*)tag(?:e?s)?))\b",
    re.IGNORECASE,
)
_APPLIES = re.compile(
    r"\b(?:gilt|gelten|(?:ver)?bleib(?:t|en)|find(?:et|en)|greift|anzuwenden|anwendbar|maßgeblich|maßgebend)\b",
    re.IGNORECASE,
)
#: What that day is, in the same sentence: the day of notification ("als bekannt gegeben", "die Bekanntgabe"), or, with a
#: word for counting as (:data:`_COUNTS_AS`), of service, arrival or receipt ("gilt … als zugestellt", "is deemed
#: delivered"); or the day the period begins ("Die Widerspruchsfrist beginnt …"). Without one it is another thing's day
#: ("Drei Tage nach Absendung Ihrer Unterlagen erhalten Sie …").
_TOLD = re.compile(r"\bbekannt\s*(?:gegeben|gemacht)|bekanntgabe", re.IGNORECASE)
_NOTIFIED = re.compile(
    rf"{_TOLD.pattern}|\b\w*frist\w*\b[^.;]{{0,120}}?\b(?:beginnt|läuft|begonnen)\b|\bbeginnt\b[^.;]{{0,80}}?frist",
    re.IGNORECASE,
)
_DELIVERED_THEN = re.compile(
    r"\b(?:zugestellt|zustellung|zugegangen|zugang|eingegangen|erhalten|empfangen|bewirkt|delivered|delivery|served|service"
    r"|notified|notification|received|receipt)\b",
    re.IGNORECASE,
)
_COUNTS_AS = re.compile(
    r"\b(?:gilt|gelten|gelte|anzusehen|angesehen|vermutet|fingiert|deemed|considered|regarded|presumed|counts?\s+as"
    r"|treated\s+as)\b",
    re.IGNORECASE,
)
#: Where the sentence around it ends: a full stop before a capital, never an abbreviation's ("§ 41 Abs. 2", "a. F.", "gem.
#: Art. 41"), a semicolon, a blank line, another column, the notice's heading ("Rechtsbehelfsbelehrung" on its line, or with a colon). A
#: date's dots are masked first (:func:`_masked`).
_STATEMENT_END = re.compile(
    r"(?<![\s(.][^\W\d_])(?<!\bAbs)(?<!\bNr)(?<!\bArt)(?<!\bgem)(?<!\bvgl)(?<!\bbzw)(?<!\bggf)(?<!\bsog)"
    r"[.!?]\s+(?=[\"(]?[A-ZÄÖÜ])|;|\n[ \t]*\n|[ \t]{3,}"
    r"|\b(?i:(?:rechtsbehelfs|rechtsmittel|widerspruchs|klage)?belehrung|hinweise?)[ \t]*:?[ \t]*\n"
    r"|\b(?i:(?:rechtsbehelfs|rechtsmittel|widerspruchs|klage)belehrung)[ \t]*:"
)
#: … and where the next one still belongs to its paragraph: after a full stop or a semicolon, with no blank line.
_NEXT_BESIDE = re.compile(r"(?:[.!?](?!\s*\n[ \t]*\n)|;)\s*")
#: How far (characters) from the statement its sentence is read, before it and after it — and as far again its neighbours.
_STATEMENT_REACH = 400
#: A day of the time in which the 3rd day was the law everywhere (posted by 31 December 2024) and one of 2025, when the
#: Länder switched, as :func:`_marked` writes them; and either, or a month or a year of that time.
_OLD_DAY, _DAY_2025 = "olddate", "switchdate"
_BY_THEN = (
    r"\b(?:bis|vor|before|until|up\s+to)\s+(?:(?:zum|dem|einschließlich|the|end|of|ende|anfang)\s+)*"
    rf"(?:{_OLD_DAY}|{_DAY_2025}|(?:[^\W\d_]{{3,9}}\s+)?20(?:[01]\d|2[0-5]))\b"
)
_SENT_OFF = r"(?:zur\s+post\s+\w+|aufgegeben\w*|(?:ab|ver|über|zu)(?:ge)?(?:sandt|sendet|schickt)\w*|posted|mailed|dispatched|sent)"
#: "wie bisher", "wie schon früher", "as before": the old rule goes on ("gilt wie bisher am dritten Tag"), unless a word
#: turns it round ("statt wie bisher am dritten Tag"). One word in :func:`_marked` text.
_AS_BEFORE = re.compile(
    r"\b(?:wie|as)\s+(?:(?:schon|auch|bereits|immer|noch)\s+)*(?:bisher|bislang|früher|vormals|zuvor|previously|before|formerly)\b",
    re.IGNORECASE,
)
#: The statement is none of this letter's: right before it, a word that takes it back or calls it past ("nicht mehr am",
#: "statt wie bisher am", "früher: am"; never "wie bisher am", nor "nach bisher geltendem Recht am") or a time that has gone
#: ("bis 31.12.2024: am") …
_TAKEN_BACK = re.compile(
    r"\b(?:nicht|statt|anstatt|anstelle|stelle|anders\s+als|not|no\s+longer|instead\s+of|unlike"
    r"|bisher|bislang|früher|vormals|previously|formerly)\b:?"
    r"(?:[\s,]+(?:asbefore|mehr|wie|bisher|bislang|früher|schon|bereits|als|am|mit|der|dem|den|des|von|on|the|as|to|be|have|been"
    r"|deemed|considered|delivered|served|notified|received)\b)*[\s,]*$"
    rf"|{_BY_THEN}\s*[:,)]?\s*(?:(?:war|galt|gilt|es|am|der|mit|dem|den|on|the)\s+)*$",
    re.IGNORECASE,
)
#: … a rule for letters posted by then ("bei Aufgabe zur Post bis 31.12.2024", "vor dem 1. Januar 2025 versandte
#: Bescheide"; never the application the person sent then) …
_POSTED_BY_THEN = re.compile(
    rf"{_BY_THEN}\s+(?:(?!\w*(?:fassung|recht|gesetz|geltend|gültig|verfahren|antrag))[^\W\d_]+\s+){{0,3}}?{_SENT_OFF}\b"
    rf"|(?:{_SENDING_OFF}|\b(?:{_SENT_OFF}|bescheide|letters|decisions))\s+(?:[^\W\d_]+\s+){{0,2}}?{_BY_THEN}",
    re.IGNORECASE,
)
_STEP_SENT = re.compile(rf"\b(?:{_MATTER}|\w*anträge|unterlagen|application)\b", re.IGNORECASE)
_ONLY_BY_THEN = re.compile(
    rf"^\s*[(,]?\s*(?:(?:gilt|gelten|nur|noch|lediglich|only|applies)\s+)*{_BY_THEN}"
    r"(?!\s+(?:[^\W\d_]+\s+){0,2}?(?:geltend|gültig|maßgeb|anwendbar))",
    re.IGNORECASE,
)
#: … and the 4th day since ("seit dem 1. Januar 2025 am vierten Tag"), unless the sentence turns that down ("da die seit dem
#: 7. Februar 2025 geltende Fiktion des vierten Tages auf Ihr Verfahren nicht anzuwenden ist") …
_FOURTH_SINCE = re.compile(
    rf"\b(?:seit|ab|since|from)\s+(?:dem\s+)?(?:{_OLD_DAY}|{_DAY_2025}|20\d\d)\s+(?:[^\W\d_]+\s+){{0,4}}?(?:vierten?|fourth)\b",
    re.IGNORECASE,
)
_DENIAL_BEFORE = re.compile(r"\b(?:nicht|statt|anstatt|kein\w*|not)\b[^.;]{0,60}$", re.IGNORECASE)
_NOT_APPLIED = re.compile(
    r"\bkeine\s+(?:[^\W\d_]+\s+)?anwendung\b|\bno\s+longer\s+(?:appl\w+|valid|in\s+force)\b"
    r"|\bnicht\s+(?:[^\W\d_]+\s+){0,2}?"
    r"(?:anzuwenden|anwendbar|anwendung|angewend\w+|angewandt|gilt|gelten|maßgeb\w+|einschlägig|greift)\b"
    r"|\b(?:gilt|gelten|greift|appl(?:y|ies))\s+(?:[^\W\d_]+\s+){0,6}?(?:nicht|not)\b(?!\s*,?\s*(?:wenn|falls|soweit|sofern|if)\b)",
    re.IGNORECASE,
)
#: … a rule the sentence quotes to say it is over ("Die Regel, dass … am dritten Tag …, gilt nicht mehr"), and the rule's name
#: with a word that takes it back before it ("statt der bisherigen Drei-Tage-Fiktion", "keine Drei-Tage-Fiktion") or after
#: it ("Die Drei-Tage-Fiktion gilt nicht mehr", "… wurde zum 1. Januar 2025 abgeschafft") — not the new rule taken back ("…, da
#: die Neuregelung auf Ihr Verfahren nicht anzuwenden ist") …
_RULE_THAT = re.compile(
    r"\b(?:\w*regel\w*|\w*fiktion|\w*vermutung|vorschrift|rule|provision)\b[^.;]{0,40}?\b(?:dass|wonach|nach\s+der|that)\b",
    re.IGNORECASE,
)
_OVER = re.compile(
    r"\b(?:überholt|aufgehoben|abgeschafft|abgelöst|ersetzt|verlängert|erweitert|ausgedehnt|entfallen|weggefallen)\b",
    re.IGNORECASE,
)
_BECAUSE = re.compile(r"\b(?:weil|da|denn|nachdem|bevor|obwohl|because|since)\b", re.IGNORECASE)
_GOES_ON = re.compile(
    r"\b(?:gilt|bleibt)\b[^.;]*\b(?:weiter(?:hin)?|noch|fort)\b|\bweiterhin\s+gilt\b", re.IGNORECASE
)
_NEW_RULE = re.compile(r"\b(?:neu\w*|geändert\w*|änderung\w*|viert\w*|vier-?\w*|new|fourth)\b", re.IGNORECASE)
_NAME_TAKEN_BACK = re.compile(
    r"\b(?:nicht|statt|anstatt|anstelle|stelle|kein\w*|ohne|abweichend\s+von|anders\s+als|ersetzt|löst|verlängert|galt)\b"
    r"(?:\s+(?:asbefore|mehr|nach|mit|bei|von|noch|nun|jetzt|auf|der|die|dem|den|des|eine[rn]?|bisherigen?|früheren?|alten?"
    r"|ehemaligen?|vormaligen?|sogenannten?|gesetzlichen?)\b)*\s*$",
    re.IGNORECASE,
)
#: … told in the past, as an earlier decision's delivery is ("galt der Bescheid … am dritten Tag"), or of a decision dated or
#: posted then ("Der Ausgangsbescheid vom 05.12.2024 gilt …"; never this decision itself, "Dieser Bescheid ersetzt den vom
#: … und gilt …"), or with the day it gave ("also am 08.12.2024") …
_WAS = re.compile(r"\bgalt(?:en)?\b|\b(?:was|were)\s+(?:deemed|considered)\b", re.IGNORECASE)
_WAS_ON = re.compile(r"\b(?:war(?:en)?|wurden?)\b[^,;:]*$", re.IGNORECASE)
_IS = re.compile(
    r"\b(?:gilt|gelten|ist|sind|(?:ver)?bleib(?:t|en)|find(?:et|en)|greift|erfolgt|beginnt|is|are)\b",
    re.IGNORECASE,
)
_DECISION = r"\w*(?:bescheid|verfügung|entscheidung|anordnung|beschluss|decision)(?:e?s)?"
_EARLIER_DECISION = re.compile(rf"\b{_DECISION}\s+(?:vom|of|dated)\s+{_OLD_DAY}\b", re.IGNORECASE)
_SENT_THEN = re.compile(rf"\b{_OLD_DAY}\s+(?:[^\W\d_]+\s+){{0,10}}?{_SENT_OFF}", re.IGNORECASE)
_THIS_DECISION = re.compile(
    rf"\b(?:dies(?:e[rs]?|em)|(?:der|die|das)\s+vorliegende|this)\s+(?:{_DECISION}|\w*schreiben|verwaltungsakt|letter|notice)\b",
    re.IGNORECASE,
)
_GAVE_DAY = re.compile(
    r"^\s*[,(]?\s*(?:(?:also|mithin|somit|demnach|hier|das\s+ist|dies\s+ist|that\s+is)\s*,?\s*)*"
    rf"(?:(?:am|der|den|dem|on)\s+)?{_OLD_DAY}\b",
    re.IGNORECASE,
)
#: … as the reasons do that reject an objection as late: beside the statement, the earlier decision's posting then ("Der
#: Bescheid vom 05.12.2024 wurde am selben Tag zur Post gegeben. Er gilt …"), the end of its period ("Die Widerspruchsfrist
#: endete daher am 08.01.2025") or the objection that came too late ("Ihr Widerspruch ist daher verspätet"; never one that
#: failed for another reason, "… ist daher unbegründet") …
_PERIOD_OVER = re.compile(
    r"\b(?:(?:widerspruchs|rechtsbehelfs|rechtsmittel|einspruchs|klage|monats)frist"
    r"|frist\s+(?:für\s+(?:den|die)|zur\s+\w+\s+(?:des|der|eines|einer)|des|der)\s+\w*(?:widerspruch|einspruch|klage)\w*)"
    r"(?:\s+(?!(?:beginnt|beträgt|läuft|endet)\b)[^\s.;,]+){0,10}?"
    r"\s+(?:endete|lief|begann|war|wurde|ist\s+(?:[^\W\d_]+\s+){0,6}?(?:abgelaufen|verstrichen|versäumt))\b"
    r"|\bihr\s+[^.;,]{0,60}?\b(?:widerspruch|einspruch)\s+(?:(?:vom|am)\s+\w+\s+)?"
    r"(?:(?:ist|war|ging)\s+(?:[^\W\d_]+\s+){0,4}?(?:verspätet|verfristet|zu\s+spät|nicht\s+(?:fristgerecht|fristgemäß|rechtzeitig))"
    r"|(?:ist|war|ging)\s+(?:[^\W\d_]+\s+){0,3}?erst\s+[^.;,]{0,40}?\b(?:ein|eingegangen))\b",
    re.IGNORECASE,
)
#: … the person's own letter ("Ihr Widerspruch gilt am dritten Tag nach …") …
_THEIR_THING = (
    r"(?:widerspruch|einspruch|kündigung|schreiben|antrag|klage|brief|antwort|unterlagen|erklärung)"
)
_PERSONS_LETTER = re.compile(
    rf"\bihre?\s+(?:[^\W\d_]+\s+){{0,2}}?{_THEIR_THING}\s+(?:gilt|gelten)\b|\b(?:gilt|gelten)\s+ihre?\s+{_THEIR_THING}\b",
    re.IGNORECASE,
)
#: … the day it arrived, in a clause of its own ("auch wenn er Ihnen bereits drei Tage nach der Aufgabe zur Post zugegangen
#: ist") …
_THOUGH = re.compile(
    r"\b(?:wenn|falls|sofern|soweit|obwohl|obgleich|ob|denn|although|though|if|unless)\b[^,;:]*$",
    re.IGNORECASE,
)
_ARRIVED = re.compile(
    r"^[^,;:]*?\b(?:zugegangen|zugeht|zuging|eingegangen|eingeht|eingetroffen|angekommen|erhalten|erreicht\w*|received|arrived|reached)\b",
    re.IGNORECASE,
)
#: … or a rule for matters begun by then, in general ("Für Verfahren, die vor dem … begonnen haben, gilt …") or on a
#: condition ("Wurde Ihr Antrag vor dem … gestellt, gilt …", "Bei Antragstellung vor dem … gilt …"), that leaves open whether
#: this one is: the 4th day and the note on an older matter stay (:func:`ordnung.rules.deadlines._older_matter_note`).
#: Never the condition that the letter is posted ("Versenden wir den Bescheid mit der Post, gilt er …"), nor a rule that says
#: it holds here (:data:`_HOLDS_HERE`).
_ANY_MATTER = re.compile(
    r"\b(?:für|bei|in|for)\s+(?:(?:alle\w*|sämtliche\w*|solche\w*|diejenigen|denjenigen|die|den|all|those)\s+)*"
    r"(?:\w*verfahren|\w*anträgen?|\w*fällen?|proceedings|procedures|cases|applications)\s*,?\s*(?:die|in\s+denen|deren|that|which|begun)\b"
    r"|\b(?:für|bei|in)\s+(?:(?:alle\w*|bereits|schon|noch)\s+)*(?:vor|bis)\s+[^.;,]{0,60}?"
    r"\b(?:begonnenen?|eingeleiteten?|eröffneten?|anhängigen?|gestellten?|eingereichten?|eingegangenen?)\s+(?:\w*verfahren|\w*anträgen?)\b",
    re.IGNORECASE,
)
_IF_BEGUN = re.compile(
    r"(?:\b(?:wenn|falls|sofern|soweit|if|where|provided)\b|(?-i:\b(?:Hat|Haben|Ist|Sind|Wurden?|War|Waren|Sollten?|Has|Was|Did)\b))"
    r"[^.;,]{0,120}?\b(?:\w*verfahren|\w*antrag|\w*anträge|procedure|proceedings|application)\b[^.;,]{0,120}?"
    r"\b(?:vor|bis|before)\b"
    r"|\bbei\s+(?:(?:einer|einem|der|dem|ihrer)\s+)?(?:antrag(?:stellung|s?eingang)|verfahrensbeginn|(?:eingang|stellung)\s+des\s+antrags"
    r"|(?:beginn|einleitung)\s+des\s+verfahrens)\b[^.;,]{0,60}?\b(?:vor|bis)\b",
    re.IGNORECASE,
)
_FOR_YOURS = re.compile(
    r"\b(?:für|auf|in|bei)\s+(?:ihr(?:e[mn]?)?|dieses|diesem)\s+(?:[^\W\d_]+\s+)?(?:\w*verfahren|\w*antrag|fall|angelegenheit)\b",
    re.IGNORECASE,
)
_HOLDS_HERE = re.compile(
    rf"{_LIKE_THIS}"
    r"|\b(?:wozu|darunter|(?:zu|unter)\s+den(?:en|jenigen))\s+(?:(?:auch|hier|fällt|zählt|gehört)\s+)*ihr\w*\b(?![^.;]{0,60}\bnicht\b)"
    r"|\b(?:also|somit|mithin|daher|damit|folglich|so)\s+auch\s+(?:(?:für|auf|in|bei)\s+)?(?:ihr\w*|hier|vorliegend)\b",
    re.IGNORECASE,
)
_SO_HERE = re.compile(
    r"^\s*(?:(?:das|dies|so)\s+(?:ist|war|liegt)\s+(?:(?:hier|auch|vorliegend|in|im|bei|ihrem|diesem|vorliegenden|\w*fall|\w*verfahren|ihnen)\s+)*"
    r"(?:der\s+fall|so)|(?:das|dies)\s+trifft\s+(?:(?:hier|auch|auf|für|ihr\w*|dieses|\w*verfahren|\w*antrag)\s+)*zu|(?:das|dies|so)\s+gilt\s+"
    r"(?:(?:also|somit|daher|auch|damit)\s+)*(?:hier|für\s+ihr\w*))\b",
    re.IGNORECASE,
)
#: How the letter was sent, by the statement's words: by post, or electronically (a portal's notification too).
_BY_POST = re.compile(r"post|mail(?:ing|ed)|brief|zustell", re.IGNORECASE)
_ELECTRONICALLY = re.compile(
    r"elektronisch|electronic|\bportal|\w*portal\b|e-?mail|online|benachrichtigung|bereitstellung|bereitgestellt|\babruf",
    re.IGNORECASE,
)
_WAYS: frozenset[Literal["post", "electronic"]] = frozenset({"post", "electronic"})


class _Around(NamedTuple):
    """The words around a statement: its sentence ``before`` it and ``after`` it, and the sentences ``previous`` and
    ``following`` it in the same paragraph, their days marked (:func:`_marked`)."""

    before: str
    after: str
    previous: str
    following: str

    @property
    def sentence(self) -> str:
        return f"{self.before} … {self.after}"

    @property
    def clause(self) -> tuple[str, str]:
        """The clause the statement stands in, before it and after it: to the next comma or colon."""
        return re.split(r"[,:]", self.before)[-1], re.split(r"[,:]", self.after)[0]


def _marked(piece: str) -> str:
    """``piece`` with its written days as one word each, by their time: :data:`_OLD_DAY` to the end of 2024,
    :data:`_DAY_2025` in 2025, "newdate" after it (and for a day without a year), and "wie bisher" as one
    (:data:`_AS_BEFORE`)."""
    out, at = [], 0
    for start, end, mention in date_spans(piece):
        if start < at:
            continue  # an ambiguous day's second reading, at the same place
        day = mention.as_date()
        era = _OLD_DAY if day and day.year < 2025 else _DAY_2025 if day and day.year == 2025 else "newdate"
        out += [piece[at:start], era]
        at = end
    return _AS_BEFORE.sub("asbefore", "".join([*out, piece[at:]]))


def _around(text: str, masked: str, start: int, end: int) -> _Around:
    """The words around ``text[start:end]`` (:data:`_STATEMENT_END`, looked for in ``masked``), at most
    :data:`_STATEMENT_REACH` characters of each sentence."""
    floor = max(0, start - _STATEMENT_REACH)
    ends = list(_STATEMENT_END.finditer(masked, floor, start))
    low = ends[-1].end() if ends else floor
    previous = ""
    if ends and _NEXT_BESIDE.fullmatch(ends[-1].group()):
        first = max(0, ends[-1].start() - _STATEMENT_REACH)
        starts = [match.end() for match in _STATEMENT_END.finditer(masked, first, ends[-1].start())]
        previous = text[max(starts, default=first) : ends[-1].start()]
    high = min(len(text), end + _STATEMENT_REACH)
    stop = _STATEMENT_END.search(masked, end, high)
    following = ""
    if stop and _NEXT_BESIDE.fullmatch(stop.group()):
        last = min(len(text), stop.end() + _STATEMENT_REACH)
        then = _STATEMENT_END.search(masked, stop.end(), last)
        following = text[stop.end() : then.start() if then else last]
    after = text[end : stop.start() if stop else high]
    return _Around(*(_marked(piece) for piece in (text[low:start], after, previous, following)))


def _fourth_since(after: str) -> bool:
    """Whether the words after a statement of the 3rd day say that the 4th holds since a day (:data:`_FOURTH_SINCE`)."""
    return any(
        not _DENIAL_BEFORE.search(after[: since.start()]) and not _NOT_APPLIED.search(after[since.start() :])
        for since in _FOURTH_SINCE.finditer(after)
    )


def _posted_by_then(words: str) -> bool:
    """Whether the words around a statement limit it to letters posted by a day that has gone (:data:`_POSTED_BY_THEN`)."""
    return any(
        not _STEP_SENT.search(re.split(r"[,:]", words[: posted.start()])[-1])
        for posted in _POSTED_BY_THEN.finditer(words)
    )


def _sent_then(words: str) -> bool:
    """Whether ``words`` tell of a decision posted in the time of the old rule (:data:`_SENT_THEN`): "Der Bescheid vom
    05.12.2024 wurde am selben Tag abgesandt", "Er wurde am 05.12.2024 zur Post gegeben" — not the person's application."""
    for sent in _SENT_THEN.finditer(words):
        clause = re.split(r"[,:]", words[: sent.start()])[-1]
        decision = re.search(rf"\b{_DECISION}\b", clause, re.IGNORECASE) or "zur post" in sent.group().lower()
        if decision and not _STEP_SENT.search(clause):
            return True
    return False


def _told_in_the_past(said: _Around) -> bool:
    """Whether the clause of the statement, or its sentence where that has no word for now, tells of a time that has
    gone: "Früher galt ein Bescheid am dritten Tag …, jetzt gilt …", "Der Bescheid wurde am dritten Tag … bekannt gegeben"."""
    clause = " … ".join(said.clause)
    if (_WAS.search(clause) or _WAS_ON.search(said.clause[0])) and not _IS.search(clause):
        return True
    return bool(_WAS.search(said.sentence) and not _IS.search(said.sentence))


def _of_another(said: _Around) -> bool:
    """Whether the words around a statement take it back, limit it to other letters or tell of another one's delivery:
    see the patterns above."""
    before, after, sentence = said.before, said.after, said.sentence
    yours = _FOR_YOURS.search(before)
    in_general = _ANY_MATTER.search(sentence) and not (yours and "viert" not in before[yours.end() :])
    if (in_general or _IF_BEGUN.search(before)) and not (
        _HOLDS_HERE.search(sentence) or _SO_HERE.search(said.following)
    ):
        return True
    if (
        _EARLIER_DECISION.search(sentence)
        or any(_sent_then(words) for words in (sentence, said.previous, said.following))
        or any(_PERIOD_OVER.search(words) for words in (after, said.following))
    ) and not _THIS_DECISION.search(sentence):
        return True
    counted = _COUNTS_AS.search(" … ".join(said.clause)) or _TOLD.search(" … ".join(said.clause))
    return bool(
        _TAKEN_BACK.search(before)
        or _posted_by_then(before)
        or _posted_by_then(after)
        or _ONLY_BY_THEN.match(after)
        or _fourth_since(after)
        or (_RULE_THAT.search(before) and _is_over(after))
        or _told_in_the_past(said)
        or _GAVE_DAY.match(after)
        or _PERSONS_LETTER.search(sentence)
        or (not counted and _THOUGH.search(before) and _ARRIVED.match(after))
    )


def _is_over(after: str) -> bool:
    """Whether the words after a rule say that it is over (:data:`_OVER`) or doesn't apply (:data:`_NOT_APPLIED`), and not
    that a new one doesn't."""
    over, off = _OVER.search(after), _NOT_APPLIED.search(after)
    goes_on = _FOR_YOURS.search(after) and _GOES_ON.search(after)
    return bool(
        (over and not goes_on and not _BECAUSE.search(after[: over.start()]))
        or (off and not _NEW_RULE.search(after[: off.start()]))
    )


def _ways(statement: str, sentence: str) -> frozenset[Literal["post", "electronic"]]:
    """The ways of sending a statement is for, by its own words, else its sentence's: a letter by post, one sent
    electronically, or both when it doesn't say."""
    if _BY_POST.search(statement):
        return frozenset({"post"})
    return frozenset({"electronic"}) if _ELECTRONICALLY.search(f"{statement} {sentence}") else _WAYS


def _stated(text: str, masked: str, pattern: re.Pattern[str]) -> set[Literal["post", "electronic"]]:
    """The ways of sending for which ``text`` states the day of ``pattern`` as this letter's delivery."""
    found: set[Literal["post", "electronic"]] = set()
    for said in pattern.finditer(text):
        around = _around(text, masked, said.start(), said.end())
        words = f"{around.before} {around.after}"
        own = said["own"] or said["own_en"]
        if said["then"] and not re.search(rf"{_SENDING_OFF}|{_SENT}", around.before, re.IGNORECASE):
            continue
        told = _TOLD if own else _NOTIFIED
        if not (told.search(words) or (_DELIVERED_THEN.search(words) and _COUNTS_AS.search(words))):
            continue
        if not _of_another(around):
            found |= _ways(said.group(), words)
    return found


def _names_third_day(text: str, masked: str) -> bool:
    """Whether ``text`` says that the old rule applies, by its name (:data:`_THIRD_DAY_NAMED`)."""
    for named in _THIRD_DAY_NAMED.finditer(text):
        around = _around(text, masked, named.start(), named.end())
        if (
            (_NOTIFIED.search(around.sentence) or "fiktion" in named.group().lower())
            and _APPLIES.search(around.sentence)
            and not _NAME_TAKEN_BACK.search(around.before)
            and not _is_over(around.after)
            and not _of_another(around)
        ):
            return True
    return False


def states_third_day(pages: Sequence[PageInput]) -> ThirdDayStated:
    """Whether the letter says itself that it counts as delivered on the 3rd day after it was posted or sent
    (:data:`_THIRD_DAY`): "Ein mit der Post versandter Bescheid gilt am dritten Tag nach der Aufgabe zur Post als bekannt
    gegeben", "Die Bekanntgabe gilt mit dem dritten Tage nach Absendung als bewirkt", "Es gilt die
    Drei-Tage-Fiktion", "This decision is deemed delivered on the third day after posting" — in its visible text, never its
    hidden text. ``"post"`` or ``"electronic"`` when it says so only for a letter sent that way, and states the 4th day for
    the other ("… am vierten Tag nach der Aufgabe zur Post …, bei Bereitstellung im Portal am dritten Tag nach Absendung der
    Benachrichtigung …").

    The law counts the 4th day since 2025, but not everywhere nor for every matter (Hessen; an older matter in
    Baden-Württemberg, Bavaria or Mecklenburg-Vorpommern), and an office may still print its old text: the engine counts
    the day the letter names (``RuleContext.states_third_day``), the earlier one. So such a sentence only ever makes a date
    earlier, whoever wrote it. A letter that states the 4th day alone changes nothing: where Ordnung counts the 3rd by the
    law of a Land, a sentence on the letter never makes the date later.

    Never a sentence about another letter, or one that leaves open whether it holds for this one (:func:`_of_another`)."""
    third: set[Literal["post", "electronic"]] = set()
    fourth: set[Literal["post", "electronic"]] = set()
    for page in pages:
        text = _text(page)
        masked = _masked(text, [(start, end, date.min) for start, end, _ in date_spans(text)])
        third |= _WAYS if _names_third_day(text, masked) else _stated(text, masked, _THIRD_DAY)
        fourth |= _stated(text, masked, _FOURTH_DAY)
    if not third:
        return False
    counted = third | (_WAYS - fourth)
    if counted == _WAYS:
        return True
    return "post" if "post" in counted else "electronic"


#: An address in Germany by its five-digit postcode and town, wherever it stands in a line: "50667 Köln",
#: "D-50667 Köln", "DE 50667 Köln", "Postfach 11 20, 50667 Köln".
_GERMAN_TOWN = re.compile(r"(?<![\w/.-])(?:DE?[ -]{0,3})?\d{5} +(?=[^\W\d_]{2})")
#: A Postfach with its postcode and town alone on a line: "Postfach 11 20, 12340 Musterstadt".
_POSTFACH_TOWN = re.compile(r"^postfach\b[\d\s]*,\s*\d{5} +(?P<town>[^\d,]+)$", re.IGNORECASE)
#: A line of an address abroad that holds a postcode ("28013 Madrid", "1012 AB Amsterdam", "London SW1A 1AA").
_FOREIGN_TOWN = re.compile(r"(?=.*\d)(?=.*[^\W\d_]{2})")
#: A person's line under a letterhead's name: what follows is the recipient's address, not the sender's.
_PERSON_LINE = re.compile(
    r"^(?:herrn?|frau|familie|firma|an\s+(?:herrn?|frau|familie|die\s+firma)|c/o|z\.\s?hd\.?|zu\s+händen)\b",
    re.IGNORECASE,
)
#: A line that says whose address follows, never the letter's own address block: "Kind:", "Wohnsitz:", "für",
#: "betrifft", "Ihr Mandant".
_ADDRESS_LABEL = re.compile(
    r":\s*$|^(?:für|for|betrifft|betreff|betr\.?|wegen|gegen|mandant\w*|ihre?\s+mandant\w*|steuerpflichtige\w*|kind"
    r"|wohnsitz|wohnhaft\b.*|zustellungsbevollmächtigte\w*)$",
    re.IGNORECASE,
)
#: How many lines from the top an address block and the letterhead take at most, when no salutation ends them.
_HEAD_LINES = 40


def addressed_abroad(pages: Sequence[PageInput], sender: str | None = None) -> str | None:
    """The country other than Germany the letter's own address block names (its English name), else ``None``.

    The block stands on the first page above the salutation: at least three lines without a blank one between them,
    the last a country alone on its line ("SPANIEN"; never a table's "Österreich   1.240 EUR"), the one before it a town
    with its postcode, and no line that says whose address it is ("Kind:", "für": :data:`_ADDRESS_LABEL`). Only when no
    address in Germany stands there but the sender's own (:func:`_own_towns`): a letter that names a person abroad but
    goes to an adviser or a relative in Germany is not sent abroad, and the shorter domestic period is the earlier one.
    """
    if not pages:
        return None
    lines = [line.strip() for line in _text(pages[0]).split("\n")[:_HEAD_LINES]]
    top = next((at for at, line in enumerate(lines) if SALUTATION.match(line)), len(lines))
    blocks = [list(rows) for filled, rows in itertools.groupby(lines[:top], key=bool) if filled]
    countries: list[str] = []
    before = ""
    for block in blocks:
        abroad: set[int] = set()
        for at, line in enumerate(block):
            country = foreign_country(line)
            if country is None or at < 2 or not _FOREIGN_TOWN.match(block[at - 1]):
                continue
            abroad.add(at - 1)  # "28013 Madrid" is no town in Germany
            if any(_ADDRESS_LABEL.search(label) for label in (before, *block[:at])):
                return None
            countries.append(country)
        own = _own_towns(block, sender)
        for at, line in enumerate(block):
            towns = 0 if at in abroad else len(_GERMAN_TOWN.findall(line))
            if towns > (at in own):
                return None
        before = block[-1]
    return countries[0] if len(countries) == 1 else None


def _own_towns(block: list[str], sender: str | None) -> tuple[int, ...]:
    """The lines of a block with the sender's own town: the first with a German postcode from the line that names the
    ``sender`` on ("Finanzamt Musterstadt⏎Steuerstraße 1⏎12345 Musterstadt", a return address on one line), unless a
    person's line stands between ("Finanzamt Musterstadt⏎Frau Mira Muster⏎Hauptstr. 5⏎12345 Musterstadt") — and the
    same town again right under it with a Postfach's own postcode ("Postfach 11 20, 12340 Musterstadt")."""
    name = " ".join((sender or "").casefold().split())
    if not name:
        return ()
    start = next((at for at, line in enumerate(block) if name in " ".join(line.casefold().split())), None)
    if start is None:
        return ()
    for at in range(start, len(block)):
        if at > start and _PERSON_LINE.match(block[at]):
            return ()
        if _GERMAN_TOWN.search(block[at]):
            box = at + 1 < len(block) and _POSTFACH_TOWN.match(block[at + 1])
            same = box and box["town"].casefold() == _GERMAN_TOWN.split(block[at])[-1].strip().casefold()
            return (at, at + 1) if same else (at,)
    return ()
