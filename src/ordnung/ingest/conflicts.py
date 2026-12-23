"""Two dates for one obligation: a letter that contradicts itself (SPEC § 8 stage 6, § 21).

A letter sometimes prints two different dates for the same thing: "binnen 14 Tagen nach dem
Rechnungsdatum" in the text and "Zahlbar bis" a week later in the payment box, or a tax notice
dated one day in its header and another in its first sentence ("Mit diesem Bescheid vom …"). The
reading takes one of them, and nothing in its own sentence tells that the letter says otherwise
elsewhere. This module checks, in code and on the letter's own text, every dated to-do for such a
second statement:

* :func:`find_rivals` (verify stage) looks in the page text for other deadline statements of the
  same nature as a to-do: for a payment, a date after "zahlbar bis", "fällig am", "bitte überweisen
  Sie … bis zum", "wir bitten um Zahlung bis", "bis … bezahlen", "Zahlungsziel:" or that label without its
  colon right before the date or on the line above it, :data:`_DUE_LABEL` (or before "… fällig",
  "… zu zahlen", "… auf unserem Konto") — never where the sender pays —, and a period after the
  invoice's date or its arrival ("binnen 14 Tagen nach Rechnungsdatum", "ab Ausstellung", never "nach Erhalt der
  Ware"), or on an invoice one without a start ("Zahlbar innerhalb von 14 Tagen", "Zahlbar 14 Tage netto": only with a
  word that asks for the payment at the period itself, :func:`_pays_within`, never the days for sending goods, booking
  a payment or a complaint), counted from its date and only where that is earlier — each read in its own sentence,
  without the table above it, whose rows end in a sum and no full stop (:func:`_blocks`); for an objection, a date
  after "Widerspruch / Einspruch / Klage … bis"; for a notice (a cancellation that must arrive) or a
  declaration (a form, documents, a statement or a consent to send), a date after a deadline word —
  "bis (zum)", "spätestens", "by", "no later than", "is due on", never a bare "zum" or "am" (a notice
  "zum 31.12." names the end it takes effect) — or a deadline label ("Abgabefrist:", "Einsendeschluss:"),
  with the nature's words on its label or in its sentence ("Kündigung", "kündigen"; "Unterlagen",
  "Fragebogen", "Stellungnahme", "einreichen", "zurücksenden", "form", "submit") and, without a label,
  the act it is the last day for ("einreichen", "vorlegen", "bei uns eingehen", "vorliegen", "submit",
  "be received"; for a notice the cancellation named before the date in its own clause, or "bis …
  kündigen") — never how long something lasts ("gilt bis", "ist bis … gültig", "läuft bis", "verlängert
  sich bis", "weiter beliefert", "continues until") or a relative clause's date ("Unterlagen, die bis …
  eingehen, bearbeiten wir noch …") — and a period after this letter's date or its arrival ("binnen 14
  Tagen nach Zugang dieses Schreibens", never "nach Erhalt unseres Schreibens vom …"); and, for any
  period counted from the letter, a date the letter gives for itself ("mit diesem Bescheid vom …", "mit
  Bescheid vom … entscheiden wir" or "… ordne ich an", "this letter dated …", and the first "Datum:" /
  "Date:" label of its first page's header, :func:`_header_date` — on the label's line or right under it on
  the page, never a "Datum" in its body, a table's, an event's or another decision's, nor a date that reads
  two ways).
  Only statements that plausibly concern the *same* obligation count:
  never a recurring to-do, money coming in, or a to-do with no date; never a statement whose sentence
  is the to-do's own quote (but its period is a second date when the date read is one the letter prints elsewhere:
  "innerhalb von 14 Tagen ab Rechnungsdatum" with the payment box's day), whose date is another to-do's, which names a
  different amount (an
  instalment), a kind of payment the to-do's sentence does not (instalments, a prepayment, a fee, a
  direct debit, a series: "die neuen Abschläge … erstmals am", "die nächste Vorauszahlung"), or —
  for an objection — another remedy (a Klage's date is not a Beschwerde's), for a declaration
  something else to send (the documents' date is not the questionnaire's; a to-do naming none has no
  rival), for a notice another right to cancel (a *Sonderkündigungsrecht* is not the ordinary notice),
  which is written in the past ("war fällig am …", "wurde"), or which is an early-payment discount
  (*Skonto*: paying after the discount date is not late — the net date is the obligation, so a discount
  date is never a second due date, whether the letter names it or only takes a few per cent or a smaller sum beside the
  date, :data:`_DISCOUNT_AFTER`, :func:`_another_sum`; words that refuse a discount, "ohne Abzug", "kein Skonto", name
  the full amount and hide nothing, also over a line's end: :data:`_NO_DISCOUNT`; and beside a discount the term the
  letter calls net is the obligation's, "10 Tage 2 % Skonto, 14 Tage netto", :func:`_net_beside_discount`) or, for a notice or a declaration, an optional earlier day
  ("möglichst bis", "wenn möglich", a bonus for answering early). The page's line breaks stay: a due
  word counts for a date only on the date's own
  label or in its sentence, never from another label ("Rechnungsdatum: …" above "Zahlbar bis: …"),
  and a remedy's sentence gives no payment period. Where the to-do's own sentence says the sender collects the money
  ("wird am 18.11.2026 abgebucht"), a term for those who transfer it is no second date (:func:`_collected`).
* :func:`settle` (compute stage) computes each such statement with the rules engine, as the to-do's
  own date is computed. A statement whose date is the to-do's, or a written date on or before the
  letter's own (the letter's date itself; a reminder repeats the original invoice's due date:
  history, not a second date — before the day it arrived, or today, when the letter's date was not
  read), is no conflict; nor is a payment's period that ends later than the to-do's date, or whose own sentence names
  that date as its last day ("innerhalb von 14 Tagen, spätestens bis zum 18.11.2026": :func:`_agrees`), or a printed
  day that is the to-do's own period's end before it moved off a weekend (§ 193 BGB, :func:`_same_end`); nor is a
  reminder's period "after the invoice date" (it counts from the old
  invoice's date, not the reminder's), a date before the letter's own date as read, or a date the letter
  gives for itself more than :data:`_LETTER_DATE_REACH` days from the one read (it is another's: an old
  invoice's, an offence's). When the letter does give another date, the to-do keeps the **earlier** one (the safe
  side: acting by it is on time whichever applies), its receipt names both dates and says why the
  earlier one was kept (rule ``conflicting_dates``), its confidence is ``low`` and it is marked
  "Please check" (its evidence is not ``value_consistent``: :func:`~ordnung.ingest.plan.needs_check`).
  A date the letter gives for itself that is later than the one read leaves the to-do's date as it is
  (it is already the earlier) but is named all the same: the letter contradicts itself.
* :func:`settle_law` does the same for the deadlines the law adds to a high-stakes letter
  (:func:`~ordnung.ingest.plan.sync_rule_items`): counted from the letter's date or its arrival, each is
  counted from every date the letter gives for itself (:func:`law_rivals`) and keeps the earliest.

The check reads code-side only (no model call) and adds dates only where the letter writes them. A weekday that does
not fit the date beside it is the same contradiction within one date: :mod:`~ordnung.ingest.weekdays`.
"""

from __future__ import annotations

import itertools
import re
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any, Literal

from ordnung.ingest.normalize import fold_punctuation, join_hyphenated, normalise_with_map
from ordnung.ingest.stated_days import stated_delivery_days
from ordnung.ingest.text import PageText, Word
from ordnung.ingest.verify import (
    PageInput,
    date_spans,
    grade_reading,
    parse_amounts,
    parse_periods,
)
from ordnung.models import (
    PAYMENT_DEMAND_KINDS,
    ComputationReceipt,
    ComputationStep,
    DateSpec,
    ExtractedItem,
    Grounding,
    Page,
)
from ordnung.rules import RuleContext, catalog, compute_due
from ordnung.rules.deadlines import parse_date
from ordnung.rules.delivery import SALUTATION
from ordnung.rules.explain import fmt_date

#: The rule a receipt cites when the letter gives two dates for the to-do (and the reason its evidence
#: is not value-consistent).
CONFLICTING_DATES = "conflicting_dates"

#: How far (characters, in the letter's flattened text) a deadline word may stand from its date.
_CUE_REACH = 90
_AFTER_REACH = 60
#: … and the words that write the date as the day the letter was served (:func:`_day_of_service`).
_SERVICE_REACH = 170
_SERVICE_WORD = re.compile(
    r"(?i:zustell|zugestellt|niederleg|niedergelegt|benachrichtigung|mitteilung|übergeben|ausgehändigt|briefkasten"
    r"|zugegangen|annahme)|\n\s*Am\b"
)
#: … unless the payment is due on that very day ("Zahlbar bei Zustellung", "fällig bei Übergabe").
_ON_DELIVERY = re.compile(r"\b(?:bei|mit)\s+(?:der\s+)?(?:zustellung|übergabe)\b", re.IGNORECASE)
#: How far (characters) before its date the header's "Datum" label may stand: a column's gap is wide.
_LABEL_REACH = 200
#: Characters around a statement in which an amount belongs to it.
_AMOUNT_REACH = 80
#: How much of a statement a warning quotes.
_QUOTE_CHARS = 90
_COUNTS = {2: "two", 3: "three"}
#: How many days a date the letter gives for itself may stand from the one read and still be its own.
_LETTER_DATE_REACH = 14

_PAYMENT_CUE = re.compile(
    r"\b(?:zahlbar|fällig\w*|zahlungsziel|zahlungstermin|zahlungsfrist|zahlen\s+sie|überweisen\s+sie"
    r"|begleichen\s+sie|zu\s+(?:zahlen|überweisen|begleichen)|payable|please\s+pay|to\s+be\s+paid"
    r"|(?:payment|amount|total|balance)\s+(?:is\s+)?due|due\s+date|pay(?:ment)?\s+(?:by|before|until|within))\b",
    re.IGNORECASE,
)
#: A payment's words after its date: "bis zum 15.05.2026 zu zahlen", "ist am 15.11.2026 fällig".
_PAYMENT_CUE_AFTER = re.compile(
    r"^\W*(?:\S+\s+){0,6}?(?:fällig|zu\s+zahlen|zu\s+überweisen|zu\s+begleichen|zahlbar)\b", re.IGNORECASE
)
_WEEKDAY = (
    r"(?:(?:montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonnabend|sonntag|monday|tuesday|wednesday|thursday"
    r"|friday|saturday|sunday|(?:mo|di|mi|do|fr|sa|so|mon|tue|wed|thu|fri|sat|sun)\b\.?),?\s*)?"
)
#: More words that ask the person to pay, as private letters put it: "die Rechnung bis … bezahlen", "Wir bitten um
#: Zahlung bis", "Wir erwarten Ihre Zahlung bis", "Bitte gleichen Sie den Betrag bis … aus", "Zahlungseingang bis" — never
#: in a clause about money the sender pays (:data:`_SENDER_PAYS`).
_PAYMENT_CUE_MORE = re.compile(
    r"\b(?:bezahlen|(?:be|aus)gleichen|auszugleichen|gleichen\s+sie|entrichten"
    r"|(?:um|ihre[rn]?)\s+(?:ihre\s+|die\s+)?(?:zahlung|überweisung|begleichung)|um\s+(?:den\s+)?ausgleich"
    r"|zahlungseingang|(?:zahlung|überweisung)\s+(?=bis\b|spätestens\b|innerhalb\b|binnen\b))\b",
    re.IGNORECASE,
)
#: … and after the last day to: "bis zum 19.02.2027 bezahlen", "… auf unserem Konto" (:data:`_UNTIL`).
_PAYMENT_CUE_AFTER_MORE = re.compile(
    r"^\W*(?:\S+\s+){0,6}?(?:(?:zu\s+)?entrichten|auszugleichen|(?:(?:be)?zahlen|überweisen|begleichen|ausgleichen)"
    r"(?!\s+sie\b)|auf\s+unser(?:em|er)?\s+\w*konto\b(?!\s+einge(?:hend|gangen)e))\b",
    re.IGNORECASE,
)
_UNTIL = re.compile(
    rf"\b(?:bis|spätestens)(?:\s+(?:zum|am|spätestens))*\s+{_WEEKDAY}(?:den\s+)?$", re.IGNORECASE
)
#: A clause about money the sender pays or gives back, not the person.
_SENDER_PAYS = re.compile(
    r"\bwir\s+(?:werden|überweisen|zahlen|erstatten)\b|\b(?:erstatt|rückerstatt|gutschrift|gutgeschrieben|auszahl|ausgezahlt"
    r"|zurück)\w*|\berhalten\s+sie\b|\bsie\s+erhalten\b",
    re.IGNORECASE,
)
_OBJECTION_CUE = re.compile(r"\b(?:widerspruch|einspruch|klage|objection|appeal)\w*", re.IGNORECASE)
#: The words just before a due date: "bis (zum)", "spätestens", "am", "by" … or a label's colon —
#: a weekday may stand between ("bis Freitag, 28.08.2026") — or a payment label without its colon, right before the
#: date on its line or alone on the line above it ("Zahlungsziel 15.05.2026", "Fälligkeitsdatum" over "15.05.2026"):
#: :data:`_DUE_LABEL`.
_DUE_PREPOSITION = re.compile(
    rf"(?:\b(?:bis|zum|spätestens|einschließlich|am|by|on|before|until)|:)\s*{_WEEKDAY}(?:den\s+)?$",
    re.IGNORECASE,
)
_DUE_LABEL = re.compile(
    r"(?:(?<![\w-])(?:fälligkeit(?:sdatum|stag|stermin)?|zahlungsziel|zahlungstermin|zahlungsfrist|(?:payment\s+)?due\s+date)"
    r"[ \t]+|(?:^|\n)(?:fälligkeit(?:sdatum|stag|stermin)?|zahlungsziel|zahlungstermin|zahlungsfrist|zahlbar\s+bis"
    r"|fällig\s+am|(?:payment\s+)?due\s+date|payable\s+by)\n)$",
    re.IGNORECASE,
)
#: The words just before the last day of a notice or a declaration: "bis (zum)", "spätestens (am)",
#: "by", "no later than", "is due on" — never a bare "zum" or "am" ("kündigen zum 31.12.2026" names the
#: end the notice takes effect, not the day it must arrive by) — or the colon of a label that names a
#: deadline ("Abgabefrist:", "Einsendeschluss:", "Deadline:"), not one that names a date ("Stand:").
_DEADLINE_PREPOSITION = re.compile(
    r"(?:\b(?:bis|spätestens|by|before|until)(?:\s+(?:zum|am|spätestens|einschließlich|bis))*"
    rf"|\b(?:no|not)\s+later\s+than|\bdue(?:\s+(?:on|by))?)\s*{_WEEKDAY}(?:den\s+)?$",
    re.IGNORECASE,
)
_DEADLINE_LABEL = re.compile(
    rf"(?:frist|einsendeschluss|abgabe|rückgabe|rücksendung|deadline|\bbis\b|spätestens)[^:\n]*:\s*{_WEEKDAY}$",
    re.IGNORECASE,
)
#: A notice: a cancellation or termination the person must send ("Kündigung", "kündigen", "cancel") —
#: never an announcement ("Ankündigung", "wie angekündigt").
_NOTICE_CUE = re.compile(r"\b(?!an(?:ge)?kündig)\w*kündig\w*|\bcancel\w*|\bterminat\w*", re.IGNORECASE)
#: The notice's own verb right after its date: "bis zum 31.08.2026 (schriftlich) kündigen", "… gekündigt
#: werden" — never one in another clause (", wenn Sie kündigen").
_NOTICE_VERB_AFTER = re.compile(
    r"^\s*(?:\w+\s+){0,2}?(?:zu\s+)?(?:ge)?kündig(?:en|t)\b|^\s*(?:\w+\s+){0,2}?(?:to\s+)?(?:cancel|terminate)\b",
    re.IGNORECASE,
)
#: The person's act a notice's or a declaration's date is the last day for: sending, handing in or
#: returning it, or its arriving ("einreichen", "vorlegen", "zurücksenden", "bei uns eingehen", "uns
#: vorliegen", "zugehen", "übermitteln", "submit", "return", "be received", "reach us") — or cancelling,
#: or exercising a right to.
_SENT = re.compile(
    r"\b(?:ein|nach)(?:zu|ge)?reich(?:en|t)\b|\breichen\s+sie\b|\bvor(?:zu|ge)?leg(?:en|t)\b|\blegen\s+sie\b"
    r"|\b(?:zurück|ein|zu)?(?:zu|ge)?(?:send|sand|schick)(?:en|et|t|e)?\b|\b(?:zurück|ab)(?:zu|ge)?geb(?:en|t)\b"
    r"|\bgeben\s+sie\b|\bübers(?:end|and)(?:en|t)?\b|\bübermitt(?:eln|elt|le)\b|\bein(?:zu|ge)?g(?:eh(?:en|t)|angen)\b"
    r"|\bvor(?:zu)?lieg(?:en|t)\b|\bzu(?:zu|ge)?g(?:eh(?:en|t)|angen)\b|\beintreff(?:en)?\b"
    r"|\bmit(?:zu|ge)?teil(?:en|t)\b|\bteilen\s+sie\b|\berteil(?:en|t)\b|\bhoch(?:zu|ge)?lad(?:en)?\b"
    r"|\b(?!an(?:ge)?kündig)\w*kündig(?:en|t|e)\b|\bausüb(?:en|t)\b|\bauszuüben\b|\bgeltend\b"
    r"|\bsubmi\w*|\breturn\w*|\bsend(?:s|ing)?\b|\bupload\w*|\breceived?\b|\breach(?:es)?\s+us\b|\barriv\w*"
    r"|\bcancel\b|\bterminate\b|\bexercis\w*",
    re.IGNORECASE,
)
#: Words of a validity, a term or a continuation: a date with one is how long something lasts ("gilt bis",
#: "ist bis … gültig", "läuft bis", "besteht bis", "verlängert sich bis", "weiter beliefert", "valid until",
#: "runs until", "continues until"), never the last day to send something.
_LASTS = re.compile(
    r"\b(?:gilt|gelten|gültig\w*|läuft|laufen|\w*laufzeit\w*|besteht|bestehen|verlänger\w*|garantier\w*"
    r"|weiter|fortgesetzt|fortbesteh\w*|befristet\w*|bleibt|bleiben|valid\w*|runs?|continues?|continued"
    r"|remains?|guarantee\w*|extend\w*|lasts?|in\s+force|in\s+kraft)\b",
    re.IGNORECASE,
)
#: A relative clause's start: "Unterlagen, die bis zum 15.09.2026 eingehen, bearbeiten wir noch …" names
#: which ones are handled first, not a deadline. The pronoun stands before a small word or a person ("die
#: bis", "die Sie"); an article stands before its noun (", die Unterlagen bis zum … einzureichen").
_RELATIVE_CLAUSE = re.compile(
    r"^\s*(?:(?:die|der|das|welche[rs]?)\s+(?:[a-zäöüß]\w*|Sie|Ihnen|Ihr|wir|uns)\b"
    r"|which\b|that\s+(?:is|are|arrive\w*|reach\w*|we|you)\b)"
)
#: A declaration: a form, documents or a statement to send, or the verbs that ask for one ("einreichen",
#: "zurücksenden", "submit", "return").
_DECLARATION_CUE = re.compile(
    r"\w*erklärung\w*|\w*fragebog\w*|\w*formular\w*|\bvordruck\w*|\bunterlagen\b|\w*nachweis\w*|\bbelege?\b"
    r"|\w*bescheinigung\w*|\bstellungnahme\w*|\w*anhörung\w*|\bäußer(?:n|ung\w*)\b|\bzustimmung\w*"
    r"|\beinwilligung\w*|\breichen\s+sie\b|\blegen\s+sie\b|\b(?:ein|nach)(?:zu|ge)?reich\w*"
    r"|\b(?:zurück|ein|zu)(?:zu|ge)?(?:send|sand|schick)\w*|\bzurück(?:zu|ge)?geb\w*|\bvor(?:zu|ge)?leg\w*"
    r"|\bübers(?:end|and)\w*"
    r"|\bdeclaration\w*|\bforms?\b|\bquestionnaire\w*|\bdocument(?:s|ation)?\b|\bsubmi\w*|\breturn(?:ed)?\b"
    r"|\bupload\w*|\bconsent\w*",
    re.IGNORECASE,
)
#: Words that make a notice's or a declaration's date optional — an earlier day that brings a benefit or
#: is only asked for if possible ("möglichst bis", "wenn Sie … bereits bis … einreichen, erhalten Sie"):
#: missing it is not late (as with *Skonto* for a payment), so it is never a second date.
_OPTIONAL = re.compile(
    r"\b(?:möglichst|nach\s+möglichkeit|wenn\s+möglich|gerne?|vorzugsweise|idealerweise|bereits|vorab"
    r"|frühzeitig|schon\s+jetzt|empfehl\w*|empfohl\w*|bonus|prämie\w*|vorteil\w*|rabatt|if\s+possible|ideally"
    r"|preferably|in\s+advance|early|earlier|already|recommend\w*|priority|vorrangig\w*|bevorzugt\w*)\b",
    re.IGNORECASE,
)
#: An early-payment discount: its date is not the due date.
_DISCOUNT = re.compile(r"skonto|discount|rabatt|nachlass|abzüglich|\babzug\b", re.IGNORECASE)
#: … but words that refuse one name the full amount, whose date is the due date — over a line's end too, and however
#: they are put: "ohne Abzug", "ohne jeden Abzug", "ohne Skontoabzug", "kein Skonto", "abzugsfrei", "Skonto wird nicht
#: gewährt", "without deduction".
_NO_DISCOUNT = re.compile(
    r"\b(?:ohne|kein(?:e|en|er|erlei)?)\s+(?:(?:jede[nrs]?|jegliche[nrs]?|weitere[nrs]?|sonstige[nr]?)\s+){0,2}"
    r"(?:abz[uü]ge?\s+von\s+)?(?:skonto(?:s|abz[uü]ge?n?)?|abz[uü]ge?n?|rabatte?|nachlass|nachlässe)\b"
    r"|\bskonto(?:abz[uü]ge?)?\s+(?:wird|werden|ist|sind|kann|können)\s+(?:\w+\s+){0,2}?nicht\b|\babzugsfrei\b"
    r"|\b(?:without|no)\s+(?:(?:any|further|early[\s-]payment|cash)\s+){0,2}(?:discounts?|deductions?)\b",
    re.IGNORECASE,
)
#: A share of the amount ("10 Tage ab Rechnungsdatum 2 %") is a discount's, once the tax is taken out (:data:`_WITH_EXTRA`).
_PERCENT = re.compile(r"\d\s*(?:%|prozent\b|per\s*cent\b)", re.IGNORECASE)
#: The words right beside a printed day that make it the discount's, also without its name or before a label's colon: a
#: share of a few per cent taken off ("Zahlungsziel 12.11.2026 2,00 %", "… abzgl. 2 %", "… mit 2 % Skonto: 346,36 EUR",
#: "2 % bei Zahlung bis …"), or money the person may keep ("… können Sie 7,07 EUR abziehen") — never a tax or an
#: interest rate, a share that opens a statement of its own ("2 % bei Zahlung bis …" on the next line), or what the
#: person deducts from a tax.
_FEW_PERCENT = r"(?<![\d.,])[1-9](?:[.,]\d{1,3})?\s*(?:%|prozent\b|per\s*cent\b)"
_DISCOUNT_AFTER = re.compile(
    r"^[\s:=(|-]{0,4}(?:(?:mit|abzgl\.?|abzüglich|unter|minus|less|with|\./\.)\s+)?(?:abzug\s+von\s+)?"
    rf"{_FEW_PERCENT}(?!\s*(?:\w*zins|verzug|säumnis|über\b|gesetzl|mwst|mehrwertst|ust\b|umsatzst|vat\b))"
    r"(?!\s+(?:skonto\s+)?(?:bei|bis|innerhalb|innert|binnen|if|for|within|by|until)\b)"
    r"|^\s*(?:mit|unter\s+abzug\s+von|with)\s+skonto\b"
    r"|^(?:(?!steuer)[^;:]){0,60}?\b(?:abziehen|abzuziehen)\b|^[^;:]{0,20}?\bziehen\s+sie\b[^;:]{0,40}?\bab\b",
    re.IGNORECASE,
)
_DISCOUNT_BEFORE = re.compile(rf"{_FEW_PERCENT}\s+(?:bei|für|for|if)\b[^\n;]{{0,40}}$", re.IGNORECASE)
#: A sum right after a statement on its line is what the statement is about ("Zahlbar bis 12.11.2026: 346,36 EUR") —
#: not one the tax, postage or a fee still comes on top of. Less than the amount owed by at most a tenth, it is the amount less a discount.
_SUM_BESIDE = re.compile(r"^[^\w\n]{0,4}(?:(?:€|eur|euro)\s*)?\d[\d.]*,\d{2}(?!\d)", re.IGNORECASE)
_MORE_ADDED = re.compile(
    r"zzgl|zuzüglich|\bnetto\b|\bplus\b|\+|mwst|\bust\b|steuer|\bvat\b|versand|porto|fracht|gebühr|\bshipping\b|\bfees?\b",
    re.IGNORECASE,
)
_DISCOUNTED_SHARE = 0.9
#: A statement about the past ("war fällig am …", "wurde … gesetzt"): history, not a date to meet.
_PAST = re.compile(r"\b(?:war|waren|wurde|wurden|hatte|hatten|was|were|had)\b", re.IGNORECASE)
#: A row of the table above the words that ask for the money ends with a sum ("19 % USt. 52,14", "Gesamt 119,00 EUR"):
#: no full stop stands after it, but what the next line says is a sentence of its own (:func:`_blocks`) — unless it goes
#: on in lower case or with the sum's currency.
_ROW_END = re.compile(r"\d[.,]\d{2}(?: ?(?:€|EUR|Euro))?\n(?![a-zäöüß(€]|EUR\b|Euro\b)")
#: … and one that only takes something off the price ("Treuerabatt 10,00 EUR", "abzüglich Anzahlung 50,00") offers no
#: discount for paying early: a row with *Skonto*, a payment or a day in it may.
_REDUCED_ROW = re.compile(
    r"^(?!.*(?:skonto|zahlung\b|zahlbar|\btage?n?\b|\bbis\b|\bpaid\b|payment|\bdays?\b))"
    r"(?=.*(?:rabatt|nachlass|abzüglich|\babz[uü]ge?\b|discount)).*\d[.,]\d{2}(?: ?(?:€|eur|euro))?$",
    re.IGNORECASE | re.MULTILINE,
)
_NUMBER = (
    r"\d{1,3}|eine[mnrs]?|ein|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|vierzehn|zwanzig"
    r"|dreißig|dreissig|one|two|three|four|five|six|seven|eight|nine|ten|fourteen|twenty|thirty"
)
_PERIOD_UNIT = (
    r"(?:kalender|bank)?(?:tag|tage|tagen|tages)|woche|wochen|monat|monate|monaten|monats"
    r"|(?:calendar\s+)?days?|weeks?|months?"
)
#: A payment's period: days, weeks or months, or working days ("binnen zehn Werktagen", "10 Arbeitstage"), its number
#: also in both ways ("14 (vierzehn) Tagen").
_PAYMENT_PERIOD = (
    rf"(?P<period>(?:{_NUMBER})\s+(?:\((?:{_NUMBER})\)\s+)?(?:\w*werktag\w*|\w*arbeitstag\w*|{_PERIOD_UNIT}))"
)
#: A payment period counted from the invoice's date or from its arrival, as the letter writes it ("ab Rechnungsdatum",
#: "netto nach Rechnungsstellung", "(ab Rechnungsdatum)", "nach Eingang der Rechnung", "from the date of this invoice")
#: — never from the arrival of the goods ("nach Erhalt der Ware").
_RELATIVE_PAYMENT = re.compile(
    rf"(?:\b(?:binnen|innerhalb(?:\s+von)?|within)\s+)?\b{_PAYMENT_PERIOD}\s+(?:(?:rein\s+)?net(?:to)?\s+)?"
    r"\(?(?:nach|ab|after|from|of)\s+(?:dem\s+|der\s+|the\s+)?"
    r"(?P<anchor>rechnungsdatum|rechnungsstellung|rechnungslegung|ausstellung(?:sdatum)?"
    r"|datum\s+(?:dieser|der)\s+rechnung|rechnungseingang|rechnungserhalt|rechnungszugang"
    r"|eingang\s+(?:der|dieser|unserer)\s+rechnung|erhalt|zugang"
    r"|date\s+of\s+(?:(?:this|the|our)\s+)?(?:letter|invoice)|invoice\s+date|receipt)\b"
    r"(?!\s+(?:de[rs]|ihrer|unserer|of\s+(?:the|your|our))\s+(?:\w*(?:ware|lieferung|leistung|bestellung)\w*|goods|deliver\w*|order)\b)",
    re.IGNORECASE,
)
#: … never one that goes on to name what it counts from ("14 Tage netto nach Lieferung").
_NAMES_NO_START = (
    r"(?!\s+(?:(?:rein\s+)?net(?:to)?\s+)?\(?(?:nach|ab|seit|vor|zum|nachdem|after|from|of|before|following|since)\b)"
    # … nor in a clause of its own, unless it is this invoice's arrival (", nachdem Sie diese Rechnung erhalten haben")
    r"(?!,\s+nachdem\b(?![^.,;]{0,40}\brechnung\b))"
)
#: One an invoice counts from nothing it names ("Zahlbar innerhalb von 14 Tagen", "Zahlungsziel: 14 Tage netto"): from
#: its own date, the earliest start — never one that goes on to name another ("… nach Lieferung").
_BARE_PAYMENT = re.compile(
    rf"\b(?:binnen|innerhalb(?:\s+von)?|within|zahlungsziel(?:\s+(?:von|beträgt|ist))?\s*:?|zahlungsfrist"
    rf"(?:\s+(?:von|beträgt|ist))?\s*:?)\s+{_PAYMENT_PERIOD}\b"
    rf"{_NAMES_NO_START}",
    re.IGNORECASE,
)
#: … or as net days, with no such word: "Zahlbar 14 Tage netto", "Zahlungsbedingungen: 14 Tage netto", "netto 30 Tage",
#: "net 30 days", "Zahlbar in 14 Tagen" — a trade term for the full amount, counted from the invoice's date.
_NET_DAYS = (
    # on one line ("Miete 30 Tage" above "Netto 274,40" is a table's), or wrapped before a lower-case "netto"
    re.compile(
        rf"\b{_PAYMENT_PERIOD}(?:[^\S\n]+|\n(?=(?-i:rein|net)))(?:rein\s+)?net(?:to)?\b{_NAMES_NO_START}",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\bnet(?:to)?[^\S\n]+(?:(?:in|innerhalb(?:\s+von)?|within)\s+)?{_PAYMENT_PERIOD}\b{_NAMES_NO_START}",
        re.IGNORECASE,
    ),
    re.compile(rf"\b(?:zahlbar|payable)\s+in\s+{_PAYMENT_PERIOD}\b{_NAMES_NO_START}", re.IGNORECASE),
)
#: … in a sentence that asks for the payment outright: no condition, no discount in other words, no failure to pay.
_CONDITION = re.compile(
    r"\b(?:wenn|falls|sofern|sollten?|bei|nicht|andernfalls|if|unless|not|spar(?:en|st|t))\b|%|\babzieh\w*|\babzuzieh\w*",
    re.IGNORECASE,
)
#: … and only with the words that ask for it right at the period, in its own part of the sentence: before it ("Zahlbar
#: innerhalb …", "Bitte überweisen Sie den Betrag innerhalb …", "um Zahlung binnen …") …
_AMOUNT_OF = r"(?:\s+(?:von|über|in\s+höhe\s+von))?\s+(?:€|eur|euro)?\s*\d[\d.,]*(?:\s*€|\s+(?:eur|euro)\b)?"
_ASKS_BEFORE = re.compile(
    r"\b(?:(?:zahlbar|fällig|payable|due|zu\s+(?:(?:be)?zahlen|überweisen|begleichen|entrichten))"
    rf"(?:,?\s+(?:ist|sind|is|sofort|rein|netto|ohne\s+abzug|jeweils|spätestens|bitte)){{0,3}}(?:{_AMOUNT_OF})?"
    r"|(?:(?:be)?zahlen|überweisen|begleichen|gleichen|entrichten)\s+Sie\b(?:\s+\S+){0,12}|(?:please|must|to)\s+pay\b(?:\s+\S+){0,12}"
    r"|(?:um|erwarten|erbitten)\s+(?:(?:Ihre|die|den|vollständige)\s+){0,2}(?:zahlung|überweisung|begleichung|ausgleich)"
    rf"(?:\s+(?:des|der)\s+\w+)?(?:{_AMOUNT_OF})?(?:\s+auf\s+\w+\s+\w*konto)?)\s*:?\s*$"
    r"|^\W*(?:ihre\s+)?(?:zahlung|überweisung|payment)(?:\s+bitte)?\s*:?\s*$",
    re.IGNORECASE,
)
#: … or after it ("innerhalb von 14 Tagen zu zahlen", "… auf unser Konto überweisen", "… netto").
_ASKS_AFTER = re.compile(
    r"^(?:\s+\S+){0,6}?\s+(?:zu\s+)?(?:(?:be)?zahlen|überweisen|begleichen|ausgleichen|auszugleichen|entrichten|zahlbar"
    r"|fällig|netto|payable|due)\b",
    re.IGNORECASE,
)
#: Something else done within the period: goods sent, a payment booked, a complaint made. After the last word of the
#: payment only: "Bitte prüfen Sie die Rechnung und zahlen Sie innerhalb …" asks for it.
_OTHER_ACT = re.compile(
    r"\b(?:(?:ver|zu(?:rück)?|ab)?send(?:en|et)|(?:ver)?schick(?:en|t)|(?:aus)?liefer(?:n|t)|(?:aus)?geliefert"
    r"|(?:lieferung|versand|zustellung|buchung)\s+erfolgt|verbuch(?:en|t)|buchen|gebucht|gutgeschrieben|mitteilen|mitzuteilen"
    r"|teilen\s+sie|meld(?:en|et)|beantrag(?:en|t)|widerrufen|reklam\w*|beanstand\w*"
    r"|einwendung\w*|geltend|umtausch\w*|rücksend\w*|prüfen"
    r"|ships?|shipped|delivers?|delivered|sends?|sent|returns?|returned)\b",
    re.IGNORECASE,
)
#: What follows when the money does not come within the period ("nicht innerhalb von 30 Tagen nach Zugang", "30 Tage nach
#: Rechnungsdatum in Verzug", § 286 Abs. 3 BGB): the day the default starts, no day to pay by.
#: — but "nicht später als 14 Tage nach Rechnungsdatum" is one, and so is a period to act in so that no default starts
#: ("Zur Vermeidung eines Zahlungsverzugs bitten wir um Überweisung innerhalb …", :data:`_AVOIDS`).
_NOT_BEFORE = re.compile(
    r"\b(?:nicht\s+(?!später\s+als\b)|not\s+(?!later\s+than\b))(?:\S+\s+){0,4}$", re.IGNORECASE
)
_IN_DEFAULT = re.compile(r"\b(?:zahlungs)?verzug\w*|\bin\s+default\b|\boverdue\b", re.IGNORECASE)
_AVOIDS = re.compile(
    r"\bvermeid\w*\s+(?:\w+\s+){0,3}?(?:zahlungs)?verzug\w*|\b(?:zahlungs)?verzug\w*\s+(?:zu\s+)?vermeid\w*"
    r"|\bnicht\s+in\s+(?:zahlungs)?verzug\b|\bavoid\w*\s+(?:\w+\s+){0,3}?(?:default|overdue)\b",
    re.IGNORECASE,
)
#: What "gilt" for a payment is its term, by its name ("Es gilt ein Zahlungsziel von 14 Tagen", "Als Zahlungsziel gelten
#: …", "Für Ihre Zahlung gilt eine Frist von …") — never how long something lasts (:data:`_LASTS`).
_TERM = r"zahlungs(?:ziel|frist|termin|bedingung|kondition)\w*"
_TERM_HOLDS = re.compile(
    rf"\b(?:gilt|gelten)\b(?=.{{0,80}}\b{_TERM})|\b(?:{_TERM}|zahlung(?:en)?):?\s+(?:es\s+)?(?:gilt|gelten)\b",
    re.IGNORECASE | re.DOTALL,
)
_NEXT_STATEMENT = re.compile(r"\n(?=(?:Fällig|Zahlbar|Zu zahlen|Payable|Payment|Due)\b)")
_SAVES = re.compile(r"\bspar(?:en|st|t)\b|\bsave\b", re.IGNORECASE)
#: A term of payment by its name, on the period's line or the one above it: "Zahlungsbedingungen: 14 Tage netto", "Zahlung
#: per Überweisung, 14 Tage netto", "Payment terms: net 30 days".
_TERMS = re.compile(
    r"\b(?:zahl(?:ung|bar)\w*|überweisung|konditionen|payment|payable|terms)\b", re.IGNORECASE
)
#: The words between a period and the day its own sentence gives as its last: "(bis 16.11.2026)", ", d. h. bis zum …",
#: "auf unser Konto, spätestens jedoch bis zum …" — never a label of its own ("Fällig am: …").
_LAST_DAY_SAID = re.compile(
    r"^(?:[^;:\n]{0,60}?(?:\b(?:spätestens|längstens|das\s+heißt|also|somit|at\s+the\s+latest)\b|\bd\.\s?h\.|\bi\.\s?e\.)"
    r"|[^;:\n(]{0,40}\(|[\s,=]{1,3}(?:bis|by)\b)"
    rf"(?:[\s,]*\b(?:jedoch|aber|bis|by|zum|am|den|spätestens|einschließlich)\b){{0,5}}[\s,]*{_WEEKDAY}(?:den\s+)?$",
    re.IGNORECASE,
)
#: How many days that day may lie after the period's own end and still be how the sender counts it (a day or two for
#: the post); further off, the sentence contradicts itself.
_LAST_DAY_REACH = 7
#: How much of the letter before and after a period is looked at for its own part of the sentence.
_PART_REACH = 400
#: … and where the words of one term end when a discount's stands beside it: at a comma, a line's end, a dash, "oder" —
#: but not where the line only broke ("30 Tage" over "netto", "ohne" over "Abzug": :data:`_LINE_GOES_ON`).
_TERM_ENDS = re.compile(
    r"(?<!\d),|,(?!\d)|[;\n/]|\s-+\s|\b(?:oder|bzw|sonst|ansonsten|danach|und|or|and|otherwise)\b",
    re.IGNORECASE,
)
_LINE_GOES_ON = re.compile(r"\n(?=[a-zäöü])|(?<=\bohne)\n")
_NET = re.compile(r"\bnet(?:to)?\b", re.IGNORECASE)
_SKONTO = re.compile(r"skonto", re.IGNORECASE)
#: How many lines down from the words that name the terms a term may stand ("Zahlungsbedingungen:" over a line each).
_TERM_LINES = 4
_PAYS = re.compile(r"\b\w*(?:zahl|überweis|begleich|fällig|entricht|pay|paid|due)\w*", re.IGNORECASE)
#: A request that names what is paid for ("Please pay for the goods delivered …"), with no second act beside it.
_PAY_FOR = re.compile(
    r"\b(?:(?:zahlen|überweisen|begleichen|entrichten)\s+Sie|please\s+(?:pay|transfer|settle))\b(?!.*\b(?:und|and|wir|we)\b)",
    re.IGNORECASE,
)
#: Where a part of a sentence ends: never at the comma inside an amount ("119,00 €"), nor before "spätestens" ("Zahlbar
#: sofort, spätestens innerhalb …"); an aside in brackets ("(inkl. MwSt.)") is no part of its own.
_PART_END = re.compile(r"(?:(?<!\d),|,(?!\d))(?!\s*spätestens\b)|[;()]|\s[–—-]+\s", re.IGNORECASE)
_ASIDE = re.compile(r"\([^()]*\)")
#: … and the tax or the postage an amount names with it is no words of its own either ("119,00 € inkl. 19 % MwSt.
#: innerhalb …"): its percentage is no discount's.
_EXTRA = r"(?:mwst|mehrwertsteuer|ust|umsatzsteuer|vat|versand(?:kosten)?|porto)\b\.?"
_WITH_EXTRA = re.compile(
    r",?\s*\b(?:(?:inkl|incl|einschl|zzgl)\b\.?|inklusive|einschließlich|zuzüglich|including|plus)\s*"
    r"(?:(?:der|des|gesetzliche[nr]?|gesetzl\.|ges\.|geltenden?|gültigen?|jeweils)\s+){0,4}"
    rf"(?:\d+(?:,\d+)?\s*%\s*)?(?:\d[\d.,]*\s*(?:€|eur|euro)\s*)?{_EXTRA}(?:\s*(?:und|and|&)\s+{_EXTRA})?"
    r"(?:\s*\(\s*\d+(?:,\d+)?\s*%\s*\))?",
    re.IGNORECASE,
)
#: … nor is the rate the amount is said to hold ("Der Endbetrag beinhaltet 19 % MwSt. und ist innerhalb …").
_TAX_NAME = r"(?:mwst|mehrwertsteuer|ust|umsatzsteuer|vat)\b\.?"
_TAX_RATE = re.compile(
    rf"(?<!\d)\d{{1,2}}(?:,\d{{1,2}})?\s*(?:%|prozent)\s*(?:(?:gesetzliche[rn]?|gesetzl\.|ges\.)\s*)?{_TAX_NAME}"
    rf"|\b{_TAX_NAME}\s*(?:(?:von|in\s+höhe\s+von)\s+|[:(]\s*)?\d{{1,2}}(?:,\d{{1,2}})?\s*(?:%|prozent\b)\)?",
    re.IGNORECASE,
)
_ARRIVAL_ANCHORS = (
    "rechnungseingang",
    "rechnungserhalt",
    "rechnungszugang",
    "eingang",
    "erhalt",
    "zugang",
    "receipt",
)
#: A notice's or a declaration's period counted from this letter's date or its arrival ("binnen 14 Tagen
#: nach Zugang dieses Schreibens", "within 10 business days of the date of this letter") — never from
#: another letter's ("nach Erhalt unseres Schreibens vom …").
_RELATIVE_LETTER = re.compile(
    rf"(?:\b(?:binnen|innerhalb(?:\s+von)?|within)\s+)?\b(?P<period>(?:{_NUMBER})\s+"
    rf"(?:(?:business|working)\s+days?|\w*werktag\w*|\w*arbeitstag\w*|{_PERIOD_UNIT}))(?:\s*\([^)]*\))?\s+"
    r"(?:nach|ab|after|from|of)\s+(?:dem\s+|the\s+)?"
    r"(?P<anchor>(?:zugang|erhalt|receipt)(?:\s+(?:of\s+)?(?:dieses|this)\s+(?:schreibens|briefes|letter))?"
    r"|datum\s+(?:dieses|des)\s+(?:schreibens|briefes)|briefdatum|date\s+of\s+(?:this|the)\s+letter)\b"
    r"(?!\s+(?:unsere[sr]?|ihre[sr]?|des|der|of|our|your|the)\b)",
    re.IGNORECASE,
)
_LETTER_ARRIVAL = ("zugang", "erhalt", "receipt")
#: The letter naming its own date: "(mit) diesem Bescheid vom …", "this letter dated …".
_SELF_DATE = re.compile(
    r"(?:\b(?:diese[mnrs]?|vorliegende[mnrs]?)\s+\w*(?:bescheid|schreiben|brief|mahnung|erinnerung"
    r"|aufforderung|mitteilung|festsetzung)|\bthis\s+(?:letter|notice|decision|assessment))\s+"
    r"(?:vom|dated|of)\s*$",
    re.IGNORECASE,
)
#: "mit Bescheid vom 16.03.2026 entscheiden wir …": the letter's own decision, in the present tense — by an office
#: ("wir") or by the head of an authority who signs for it ("ordne ich an", "setze ich … fest": a Landrat, a mayor).
_OWN_DECISION_BEFORE = re.compile(r"\bmit\s+(?:dem\s+)?(?:bescheid|schreiben)\s+vom\s*$", re.IGNORECASE)
_OWN_DECISION_AFTER = re.compile(
    r"^\s*(?:(?:entscheiden|setzen|lehnen|bewilligen|gewähren|fordern|erheben|stellen|teilen|ändern|heben"
    r"|erstatten|erlassen|bestätigen|ordnen|untersagen|erteilen|verfügen|widerrufen|genehmigen)\s+wir"
    r"|(?:entscheide|setze|lehne|bewillige|gewähre|fordere|erhebe|stelle|teile|ändere|hebe|erstatte|erlasse"
    r"|bestätige|ordne|untersage|erteile|verfüge|widerrufe|genehmige)\s+ich)\b",
    re.IGNORECASE,
)
#: Where a sentence ends: a full stop, "!", "?" or ";" before a capital letter or an opening quote …
_SENTENCE_END = re.compile(r"[.!?;]\s+(?=[A-ZÄÖÜ\"(])")
#: … also after "inkl." or "inkl. gesetzl." in a line that asks for the payment ("Bitte überweisen Sie 87,30 € (inkl.",
#: then "MwSt.) innerhalb von 10 Tagen.", "Wir bitten um Zahlung von …", "Zu zahlen sind …") or after "MwSt." before a
#: bracket ("inkl. 19 % MwSt. (19,00 €) innerhalb …"): the line is read whole too (:func:`letter_statements`).
#: The pattern scans the line once for each word that asks for payment, so only a sentence with such an end is searched
#: with it: a line of a thousand "Zahlbar bis: …" would take seconds.
_INCLUDING = r"\b(?:(?:inkl|incl|einschl|zzgl)\.(?:\s+(?:der\s+)?(?:gesetzl|ges)\.)?|(?P<tax>mwst|ust)\.)$"
_ENDS_INCLUDING = re.compile(_INCLUDING, re.IGNORECASE)
_ASKED_INCLUDING = re.compile(
    r"\b(?:(?:(?:be)?zahlen|überweisen|begleichen|entrichten)\s+Sie|please\s+pay|zahlbar"
    r"|zu\s+(?:(?:be)?zahlen|überweisen|begleichen|entrichten)"
    r"|(?:um|erwarten|erbitten)\s+(?:\w+\s+){0,2}(?:zahlung|überweisung|begleichung|ausgleich))\b[^\n]*"
    rf"{_INCLUDING}",
    re.IGNORECASE,
)
#: A label's colon ("Rechnungsdatum: …", "Total due: …"), not a time's ("10:00").
_LABEL_COLON = re.compile(r":(?=\s|$)")
#: Where a label's words start on a line ("… fällig. Hinweis:", "02.03.2026 · Zahlbar bis:").
_FIELD_BREAK = re.compile(r"[.!?;,]\s|[·|(]|\s[-–]\s")
#: Words that mark another obligation than a one-off payment: an instalment, an advance payment, a
#: fee, a direct debit, a series ("erstmals am …", "jeweils", "monatlich", "die nächste …"). A statement
#: with one the to-do's own sentence lacks dates something else (a utility's new instalments, a tax
#: prepayment, a first premium collected from the account).
_OTHER_OBLIGATION: dict[str, re.Pattern[str]] = {
    key: re.compile(pattern, re.IGNORECASE)
    for key, pattern in {
        "instalment": r"\babschl[aä]g\w*|\braten?\b|\w*ratenzahlung\w*|\bteil(?:zahlung|betr[aä]g)\w*"
        r"|\binstal+ments?\b|\b(?:folge|erst)(?:beitr[aä]g|rate)\w*",
        "advance": r"\bvorauszahlung\w*|\bprepayments?\b|\badvance\s+payments?\b",
        "fee": r"\w*gebühr\w*|\bfees?\b",
        "debit": r"\babgebucht\b|\babbuch\w*|\w*lastschrift\w*|\beingezogen\b|\beinzug\w*|\bdirect\s+debit\w*"
        r"|\bdebited\b",
        "series": r"\berstmal\w*|\bjeweils\b|\b(?:zu)?künftig\w*|\bnächste\w*|\bnext\b|\bthereafter\b"
        r"|\bsubsequent\w*|\beach\s+month\b|\bevery\s+month\b",
        "period": r"\w*monatlich\w*|\w*jährlich\w*|\bmonthly\b|\bquarterly\b|\bannual(?:ly)?\b|\byearly\b",
    }.items()
}
#: The to-do's own sentence says the sender collects the money ("wird am 18.11.2026 von Ihrem Konto abgebucht", "ziehen
#: wir … per Lastschrift ein"): the person transfers nothing by a day, so a term for those who do ("14 Tage netto",
#: "Fälligkeit 16.11.2026") is no second date for it — another day of collection is.
_COLLECTED = re.compile(
    r"\b(?:abgebucht|eingezogen|abbuchen|abbuchung\w*|\w*lastschrift\w*|(?:konto|bank)einzug\w*|debited|direct\s+debit)\b"
    r"|\b(?:wir\s+buchen|buchen\s+wir)\b[^;]{0,120}?\bab\b|\b(?:wir\s+ziehen|ziehen\s+wir)\b[^;]{0,120}?\bein\b",
    re.IGNORECASE,
)
#: … never a sentence that asks the person to pay, or says the collection does not happen, failed or is one of two ways.
_NOT_COLLECTED = re.compile(
    r"überweis|\bzahlen\b|\bbezahlen\b|begleich|entricht|\b(?:kein\w*|nicht|ohne|falls|sofern|sollten?|wenn|soweit|oder)\b"
    r"|zurück|rücklastschrift|geplatzt|fehlgeschlagen|\b(?:pay|transfer|if|unless|not|no|or)\b",
    re.IGNORECASE,
)
#: The remedy an objection statement names: a date for a Widerspruch is not one for a Klage.
_REMEDIES: dict[str, re.Pattern[str]] = {
    key: re.compile(pattern, re.IGNORECASE)
    for key, pattern in {
        "widerspruch": r"widerspr\w*",
        "einspruch": r"einspr\w*",
        "klage": r"\bklage\w*|\bklagen\b",
        "beschwerde": r"beschwerde\w*",
        "objection": r"\bobjection\w*|\bobject\b",
        "appeal": r"\bappeal\w*",
    }.items()
}
#: What a declaration asks for: a date for the documents is not one for a form or a statement.
_DECLARED: dict[str, re.Pattern[str]] = {
    key: re.compile(pattern, re.IGNORECASE)
    for key, pattern in {
        "documents": r"\bunterlagen\b|\bdokument\w*|\bbelege?\b|\w*nachweis\w*|\w*bescheinigung\w*|\w*auszüg\w*"
        r"|\w*abrechnungen\b|\bdocument(?:s|ation)?\b|\bproofs?\b|\bevidence\b|\bcertificates?\b|\breceipts\b",
        "form": r"\w*formular\w*|\bvordruck\w*|\w*fragebog\w*|\w*bogen\b|\bforms?\b|\bquestionnaire\w*",
        "declaration": r"\w*erklärung\w*|\bdeclarations?\b",
        "statement": r"\bstellungnahme\w*|\w*anhörung\w*|\bäußer(?:n|ung\w*)\b|\bstatement\b|\bcomments?\b",
        "consent": r"\bzustimm\w*|\bzustimmung\w*|\beinwillig\w*|\bconsent\w*",
    }.items()
}
#: Which notice: a date for a special right to cancel is not one for the ordinary notice.
_NOTICE_KINDS: dict[str, re.Pattern[str]] = {
    key: re.compile(pattern, re.IGNORECASE)
    for key, pattern in {
        "special": r"\w*sonderkündig\w*|\baußerordentlich\w*|\bfristlos\w*|\bspecial\b|\bextraordinar\w*",
        "ordinary": r"\bordentlich\w*|\bordinary\b",
    }.items()
}
#: The label of the letter's own date in its header: "Datum: 02.03.2026", "Date: 5 May 2026" — on its own,
#: never a compound ("Rechnungsdatum", "Due date", "Date of birth") nor another decision's ("Datum des
#: Bescheids" in a Widerspruchsbescheid is the decision it rules on).
_HEADER_LABEL = r"(?P<label>datum|date)"
#: The label with its date on the same line, after a colon or a column's gap ("Datum   22.09.2026").
_HEADER_SAME_LINE = re.compile(
    rf"(?:^|[·|]\s*|\s{{2,}}|\t){_HEADER_LABEL}(?:\s*:\s*|\s{{2,}}|\t){_WEEKDAY}$", re.IGNORECASE
)
#: The label ending its line, its date ending the next ("… 44135 Musterstadt   Datum" over "27.04.2026").
_HEADER_LINE_END = re.compile(rf"(?:^|[·|]\s*|\s{{2,}}|\t){_HEADER_LABEL}\s*:?\s*$", re.IGNORECASE)
#: Words before a date that make it another one than the letter's ("Ihr Schreiben vom …").
_ANOTHER_DATE = re.compile(r"\b(?:vom|seit|bis|ab|am|zum|from|of|dated|since|until)\s*$", re.IGNORECASE)
#: A table's row: cells split by "|", a tab, or more than one column gap.
_TABLE_ROW = re.compile(r"[|\t]|\S\s{2,}\S.*\S\s{2,}\S")
#: A line naming an event, whose date is the event's: an offence, an appointment, a time of day.
_EVENT = re.compile(
    r"\b(?:uhrzeit|tatzeit|tatort|tattag|termin\w*|appointment|time)\b|\b\d{1,2}:\d{2}\b", re.IGNORECASE
)
#: How far (a share of the page's height) a column's value may stand under its label.
_UNDER_REACH = 0.05
#: An appointment's block around a "Datum:" line: its heading above ("Ihr Termin:", or a short heading without its
#: colon: "Ihr Termin", "Einladung zum Gespräch"), its time below ("Uhrzeit: …").
_BLOCK_ABOVE = re.compile(
    r"\b(?:termin\w*|appointment|einladung|vorsprache|vorladung|wann)\b[^:]*:\s*$"
    # never an info block's rule for visits above the letter's own "Datum:" ("Termine nach Vereinbarung",
    # "Vorsprache nur mit Termin", "Terminvereinbarung unter 0123-4567", "Termin online buchen")
    r"|^\s*(?:(?:ihr|ihre|unser|unsere|your)\s+)?"
    # nor a department's name ("Terminvergabe", "Einladungsmanagement", "Terminservice", "Einladungsstelle")
    r"(?:termin(?!\w*(?:vereinbar|buch|vergabe|service|management|stelle|team|büro))\w*"
    r"|einladung(?!\w*(?:management|stelle|team|büro|service))\w*|vorladung\w*|vorsprache\w*|appointment\w*)"
    r"(?:\s+(?!(?:nach|nur|ohne|unter|online|telefonisch|bitte|by)\b|\w*(?:vereinbar|buch)|erwünscht|möglich"
    r"|required|only)[^\s:\d]+){0,3}\s*$",
    re.IGNORECASE,
)
_BLOCK_BELOW = re.compile(
    # never "Ort:" or "Raum:" alone: a sender's info block has them under its own "Datum:" line
    r"^\s*(?:uhrzeit|time|beginn)\b|^\s*(?:(?:zeit|um)\s*:?\s*)?\d{1,2}[:.]\d{2}\s*uhr\b",
    re.IGNORECASE,
)

Nature = Literal["payment", "objection", "notice", "declaration"]
_NEW_NATURES = ("notice", "declaration")


@dataclass(frozen=True)
class Rival:
    """Another statement in the letter that dates a to-do's obligation: ``spec`` is what it says (a
    date, or a period and what it counts from), ``statement`` the letter's words, ``grounding`` how
    the page it stands on was read (a text layer: ``verified``; an AI transcript: ``model_read``).
    ``letter_date``: the statement is a date the letter gives for *itself*; ``spec`` is then the
    to-do's own, to be counted from that date instead of the letter's date as read. ``quote``: the page's
    own words to show as evidence, when ``statement`` joins words from two lines (default: it)."""

    spec: DateSpec
    statement: str
    grounding: Grounding = "verified"
    letter_date: date | None = None
    quote: str = ""
    #: The letter's own remedy notice set beside a reading's objection date (``gaps.notice_rival``), counted
    #: from the date the letter's first page names: computed without the letter's kind (no letter rule), and
    #: never left out as a reminder's or as before the reading's date.
    notice: bool = False
    #: That notice counts from formal service or arrival (a confirmed arrival is its start).
    served: bool = False
    #: An invoice's payment period without a start of its own (:data:`_BARE_PAYMENT`): counted from the letter's date,
    #: the earliest start, so it only counts where it gives the earlier date, and on an invoice alone.
    bare: bool = False
    #: The last day the period's own sentence names ("innerhalb von 14 Tagen, spätestens bis zum 18.11.2026"): where
    #: the to-do has that day, the period is no second date (:data:`_LAST_DAY_REACH`).
    until: date | None = None

    @property
    def evidence(self) -> str:
        """The page's words this statement stands on."""
        return self.quote or self.statement


@dataclass(frozen=True)
class _Statement:
    """``window``: the text around the statement in which an amount belongs to it; ``context``: the words
    that stand with its date (not past a label or another date), in which a word marking another
    obligation or a remedy counts."""

    spec: DateSpec
    phrase: str
    window: str
    grounding: Grounding
    letter_date: date | None = None
    context: str = ""
    quote: str = ""
    bare: bool = False
    #: The payment statement's line up to its end, and what stands right after it there (:data:`_SUM_BESIDE`).
    line: str = ""
    beside: str = ""
    #: The day the period's own sentence names as its last (:data:`_LAST_DAY_SAID`).
    until: date | None = None


# --------------------------------------------------------------------------------------------------
# Finding the letter's statements (verify stage)
# --------------------------------------------------------------------------------------------------


def _page_text(page: PageInput) -> tuple[str, Grounding]:
    if isinstance(page, PageText):
        return page.text, "verified" if page.source == "text" else "model_read"
    if isinstance(page, Page):
        return page.text, "verified" if page.text_source == "text" else "model_read"
    return page[1], "verified" if page[3] == "text" else "model_read"


def _clauses(text: str) -> list[tuple[str, list[tuple[int, int, date]]]]:
    """The letter's text folded into sentences, each with its dated mentions (dates without a year are
    left out: they can't be compared). The line breaks stay (a label's line is its own:
    :func:`_label_before`); a full stop inside a date ("30. Juni") never ends a sentence."""
    lines = (re.sub(r"\s+", " ", line).strip() for line in fold_punctuation(text).splitlines())
    flat = "\n".join(line for line in lines if line)
    spans = [(start, end, found) for start, end, m in date_spans(flat) if (found := m.as_date()) is not None]
    inside = [(start, end) for start, end, _ in spans]
    cuts = [0]
    for match in _SENTENCE_END.finditer(flat):
        if not any(start <= match.start() < end for start, end in inside):
            cuts.append(match.start() + 1)
    cuts.append(len(flat))
    clauses = []
    for lo, hi in itertools.pairwise(cuts):
        clause = flat[lo:hi]
        local = [(s - lo, e - lo, d) for s, e, d in spans if lo <= s and e <= hi]
        clauses.append((clause, local))
    return clauses


def sentences(text: str) -> list[str]:
    """The letter's text folded into sentences (:func:`_clauses`, without their dates): whitespace runs
    collapsed, its line breaks kept, a full stop inside a date never ending one."""
    return [clause for clause, _ in _clauses(text)]


def _label_before(before: str) -> str:
    """The words before a date that are its own. On a label's line ("Zahlbar bis: 16.03.2026") the line
    itself, from the label before it on that line if any ("Fälligkeit: sofort, Datum: 02.03.2026" gives
    "sofort, Datum:"); otherwise the words back to the last label of an earlier line, never into it
    ("Gesamtbetrag fällig: 120,00 EUR" above "Datum: 02.03.2026": that "fällig" is the total's)."""
    line = before.rfind("\n") + 1
    colons = [m.start() for m in _LABEL_COLON.finditer(before)]
    own = [c for c in colons if c >= line]
    if own:
        return before[own[-2] + 1 :] if len(own) > 1 else before[line:]
    earlier = [c for c in colons if c < line]
    return before[earlier[-1] + 1 :] if earlier else before


def _label_after(after: str) -> str:
    """The words after a date that are its own: up to the next label, never into its words ("… 16.03.2026
    zu zahlen", but not the "Zahlbar bis:" after "Rechnungsdatum: 02.03.2026", on the next line or the
    same one)."""
    colon = _LABEL_COLON.search(after)
    if colon is None:
        return after
    line = after.rfind("\n", 0, colon.start())
    if line >= 0:
        return after[:line]
    breaks = list(_FIELD_BREAK.finditer(after, 0, colon.start()))
    return after[: breaks[-1].start()] if breaks else ""


def _new_nature(text: str) -> Nature | None:
    """A notice's or a declaration's words in ``text`` — neither when it names both, or a payment's or an
    objection's (whose statements are read as theirs)."""
    if _PAYMENT_CUE.search(text) or _OBJECTION_CUE.search(text) or re.search(r"zahlung|überweis", text, re.I):
        return None
    notice, declaration = bool(_NOTICE_CUE.search(text)), bool(_DECLARATION_CUE.search(text))
    if notice == declaration:
        return None
    return "notice" if notice else "declaration"


def _deadline(clause: str, start: int, end: int, before: str, after: str) -> tuple[Nature, str] | None:
    """The notice or the declaration a date is the last day of ("Kündigung … bis spätestens 30.09.2026",
    "Bitte reichen Sie die Unterlagen bis zum 15.03.2026 ein", "Abgabefrist: 31.07.2026", "must be received
    by"), with the words that say so: a deadline word just before it (never a bare "zum"/"am", nor a label
    that names no deadline), the nature's words on its label or in its sentence, and — unless a label names
    the deadline — the person's act it is the last day for (:data:`_SENT`: sending, handing in, its
    arriving; cancelling). For a notice the cancellation is named before the date in its own clause, or by
    the verb right after it ("bis zum 31.08.2026 kündigen"): "Der Schutz besteht bis …, wenn Sie kündigen"
    is no deadline. Never a date of how long something lasts in its own clause ("gilt bis", "ist bis …
    gültig", "läuft bis", "verlängert sich bis", "weiter beliefert", "continues until": :data:`_LASTS`),
    a relative clause's ("Unterlagen, die bis … eingehen, bearbeiten wir noch …"), one written in the past,
    or an optional one ("möglichst bis", "wenn Sie … bereits bis …, erhalten Sie")."""
    label = _DEADLINE_LABEL.search(before)
    strict = _DEADLINE_PREPOSITION.search(before) or label
    if strict is None:
        return None
    nature = _new_nature(before + after)
    if nature is None:
        return None
    clauses = re.split(r"[,;]", before)
    own_before = clauses[-1]  # the date's own clause: before it …
    own_after = re.split(r"[,;.!?]", after)[0]  # … and after it
    if _LASTS.search(f"{own_before} {own_after}"):
        return None
    if len(clauses) > 1 and _RELATIVE_CLAUSE.match(own_before):
        return None  # "Unterlagen, die bis … eingehen, …" (at a sentence's start "Die" is an article)
    if label is None and not _SENT.search(f"{before} {own_after}"):
        return None
    cue = _NOTICE_CUE if nature == "notice" else _DECLARATION_CUE
    if nature == "notice" and not cue.search(own_before) and not _NOTICE_VERB_AFTER.match(after):
        return None
    found = list(cue.finditer(before))
    head = min(found[-1].start(), strict.start()) if found else strict.start()
    tail = cue.search(after)
    said = before[head:] + clause[start:end] + (after[: tail.end()] if tail and not found else "")
    words = before + after
    if _PAST.search(said + after[:30]) or _OPTIONAL.search(words) or _discounted(words):
        return None
    return nature, said.strip()


def _day_of_service(phrase: str, words: str, day: date) -> bool:
    """Whether a date after a due word is the day the letter was served or delivered ("Hinweise zum Widerspruch
    auf der Rückseite" with "Ersatzzustellung am 14.12.2026: …" on the next line, no full stop between): the day a
    period starts from, never one something is due on. Only when the words between the due word and the date
    (``phrase``) name the service, or the date starts a sentence of its own there — "Zahlbar am 14.12.2026, Zustellung
    durch Boten" stays a due day — and the words around it, up to its neighbours, state it as that day
    (:func:`~ordnung.ingest.stated_days.stated_delivery_days`), which a last day's or a request's words never do
    ("Widerspruch nach Zustellung, spätestens am …", "Übergeben Sie den Betrag am … an …")."""
    if not _SERVICE_WORD.search(phrase) or _ON_DELIVERY.search(phrase):
        return False
    return day in stated_delivery_days([(1, words, [], "text")])


def _explicit(clause: str, dates: list[tuple[int, int, date]], grounding: Grounding) -> list[_Statement]:
    """Dates the clause sets for a payment, an objection, a notice or a declaration ("Zahlbar bis:
    16.02.2026", "Widerspruch … bis zum 12.05.2026", :func:`_deadline`): a due word on the date's own label
    or in its sentence — never one of another label or beyond another date."""
    found = []
    for index, (start, end, day) in enumerate(dates):
        lo = dates[index - 1][1] if index > 0 else 0
        hi = dates[index + 1][0] if index + 1 < len(dates) else len(clause)
        before = _label_before(clause[max(lo, start - _CUE_REACH) : start])
        after = _label_after(clause[end : min(hi, end + _AFTER_REACH)])
        nature: Nature | None = None
        cue = None
        phrase = ""
        if _DUE_PREPOSITION.search(before) or _due_label(clause, start, end):
            asked = not _SENDER_PAYS.search(before + after)
            payment = list(_PAYMENT_CUE.finditer(before)) or (
                list(_PAYMENT_CUE_MORE.finditer(before)) if asked else []
            )
            objection = list(_OBJECTION_CUE.finditer(before))
            if payment:
                nature, cue = "payment", payment[-1].start()
            elif _PAYMENT_CUE_AFTER.search(after) or (
                asked and _UNTIL.search(before) and _PAYMENT_CUE_AFTER_MORE.search(after)
            ):
                nature, cue = "payment", len(before)
            elif objection:
                nature, cue = "objection", objection[-1].start()
        if nature is not None and cue is not None:
            said = (before[cue:] if cue < len(before) else before[-40:]) + clause[start:end] + after[:30]
            if _PAST.search(said) or _discounted(before + after):
                continue
            if nature == "payment" and (
                _DISCOUNT_AFTER.match(clause[end : min(hi, end + _AFTER_REACH)])
                or _DISCOUNT_BEFORE.search(before)
            ):
                continue
            phrase = (before[cue:] + clause[start:end]).strip()
        elif (deadline := _deadline(clause, start, end, before, after)) is not None:
            nature, phrase = deadline
        else:
            continue
        around = clause[max(lo, start - _SERVICE_REACH) : min(hi, end + _SERVICE_REACH)]
        if _day_of_service(phrase, around, day):
            continue
        spec = DateSpec(type="fixed", date=day.isoformat(), nature=nature, shift_rule="auto", text=phrase)
        window = clause[max(0, start - _AMOUNT_REACH) : end + _AMOUNT_REACH]
        near = before if nature != "payment" else before[_table_above(before) :]
        found.append(
            _Statement(
                spec,
                phrase,
                window,
                grounding,
                context=near + clause[start:end] + after,
                line=_line_before(clause, start) + clause[start:end],
                beside=_line_after(clause, end),
            )
        )
    return found


def _line_before(clause: str, start: int) -> str:
    """What stands before ``start`` on its line."""
    return clause[max(0, start - _PART_REACH) : start].rpartition("\n")[2]


def _line_after(clause: str, end: int) -> str:
    """What stands after ``end`` on its line."""
    return clause[end : end + _AMOUNT_REACH].partition("\n")[0]


def _discounted(text: str) -> bool:
    """Whether ``text`` speaks of a discount for paying early: a discount's word that is not refused ("ohne Abzug",
    "ohne Skonto", :data:`_NO_DISCOUNT`) and stands in no row that only takes something off the price
    (:data:`_REDUCED_ROW`)."""
    if not _DISCOUNT.search(text):
        return False
    return bool(_DISCOUNT.search(_NO_DISCOUNT.sub(" ", _REDUCED_ROW.sub("", text))))


def _blocks(clause: str) -> list[tuple[int, int]]:
    """Where the clause's own sentences stand in it: the rows of a table end with a sum and no full stop, so the words
    that ask for the money below them would be read as one sentence with every row — a tax rate, a price reduction, work
    that was done (:data:`_ROW_END`)."""
    ends = [match.end() for match in _ROW_END.finditer(clause)]
    return list(itertools.pairwise([0, *ends, len(clause)]))


def _row_above(clause: str, start: int) -> int:
    """Where the line right above ``start`` begins: the row a payment's words stand under is theirs ("1. Rate 50,00
    EUR"), the table's rows above it are not ("abzüglich Abschläge 581,00 EUR" above "Gesamtbetrag 119,00 EUR")."""
    return clause.rfind("\n", 0, max(0, start - 1)) + 1


def _table_above(before: str) -> int:
    """Where the words before a payment's date stop being the table's above it: the row they stand under begins there."""
    rows = [match.end() for match in _ROW_END.finditer(before)]
    return _row_above(before, rows[-1]) if rows else 0


def _due_label(clause: str, start: int, end: int) -> bool:
    """Whether the date at ``clause[start:end]`` is the value of a payment label written without a colon
    (:data:`_DUE_LABEL`): right after it on its line, or alone on the line below the label alone on its — never in a row
    of labels above a row of values, whose first date may be another label's."""
    label = _DUE_LABEL.search(clause[max(0, start - _CUE_REACH) : start])
    if label is None:
        return False
    return not label.group().endswith("\n") or end == len(clause) or clause[end] in "\n"


def _without_tax(text: str) -> str:
    """``text`` without the tax or the postage an amount names with it (:data:`_WITH_EXTRA`, :data:`_TAX_RATE`)."""
    return _TAX_RATE.sub(" ", _WITH_EXTRA.sub("", text))


def _pays_within(clause: str, period: re.Match[str], block: int, *, bare: bool) -> bool:
    """Whether the payment is what happens within ``period``, by its own part of the sentence (up to a comma or a
    dash, from ``block``, its sentence's start): nothing else is done in it before the period ("Nach Zahlungseingang
    versenden wir die Ware innerhalb von 3 Werktagen") — unless a period that names its start is asked for all the same
    ("Please pay for the goods delivered within 14 days of the invoice date") —, no share of the amount is taken off
    ("10 Tage ab Rechnungsdatum 2 %"), it is not the period after which the person is in default, and a period without a
    start (``bare``) stands right at the words that ask for the payment, or is a term of payment by its name ("14 Tage
    netto" after "Zahlungsbedingungen:")."""
    lead = clause[max(block, period.start() - _PART_REACH) : period.start()]
    before = _PART_END.split(_without_tax(_ASIDE.sub("", lead)))[-1]
    rest = _without_tax(clause[period.end() : period.end() + _PART_REACH])
    # a capital "Fällig" or "Zahlbar" on the next line starts a statement of its own, as a label does
    after = _NEXT_STATEMENT.split(_PART_END.split(_label_after(rest), maxsplit=1)[0], maxsplit=1)[0]
    if any(_PERCENT.search(part) or _IN_DEFAULT.search(_AVOIDS.sub(" ", part)) for part in (before, after)):
        return False
    if _NOT_BEFORE.search(before) or _LASTS.search(_TERM_HOLDS.sub(" ", before + period.group())):
        return False  # … nor how long something lasts ("Die Garantie gilt 14 Tage ab Zugang")
    paid = [match.end() for match in _PAYS.finditer(before)]
    if _OTHER_ACT.search(before, paid[-1] if paid else 0) and (bare or not _PAY_FOR.search(before)):
        return False
    if not bare:
        return True
    if period.group().casefold().startswith(("zahl", "payable")) or _ASKS_BEFORE.search(before):
        return True
    if period.re in _NET_DAYS and _TERMS.search("\n".join(lead.split("\n")[-2:])):
        return True
    asked = _ASKS_AFTER.search(after)
    return asked is not None and not _OTHER_ACT.search(asked.group())


def _net_beside_discount(clause: str, period: re.Match[str], block: int) -> bool:
    """Whether ``period`` is the full amount's term in a sentence that offers a discount too ("10 Tage 2 % Skonto, 14
    Tage netto", "… mit 2 % Skonto, innerhalb von 14 Tagen ohne Abzug"): its own part, up to the next comma, line or
    "oder" (:data:`_TERM_ENDS`), calls it net or refuses the discount, and takes nothing off."""
    lead = "\n".join(
        clause[max(block, period.start() - _PART_REACH) : period.start()].split("\n")[-_TERM_LINES:]
    )
    rest = clause[period.end() : period.end() + _PART_REACH]
    before = _TERM_ENDS.split(lead)[-1]
    own = before + period.group() + _TERM_ENDS.split(_LINE_GOES_ON.sub(" ", rest), maxsplit=1)[0]
    if not (_NET.search(own) or _NO_DISCOUNT.search(own)):
        return False
    own = _without_tax(_NO_DISCOUNT.sub(" ", own))
    if _DISCOUNT.search(own) or _CONDITION.search(own) or _LASTS.search(before) or _OTHER_ACT.search(before):
        return False
    return any(pattern.search(lead) for pattern in (_PAYS, _TERMS, _SKONTO)) or bool(
        _SKONTO.search(rest[:_CUE_REACH])
    )


def _unconditional(clause: str, period: re.Match[str], block: tuple[int, int]) -> bool:
    """Whether a period without a start stands in a sentence that asks for the payment outright: no condition, no
    failure to pay, nothing the sender pays (:data:`_CONDITION`, :data:`_SENDER_PAYS`). A label's value ends with its
    line ("Zahlungsziel: 14 Tage netto" above "Bei Zahlung bitte angeben: …")."""
    lo, hi = max(block[0], period.start() - _PART_REACH), min(block[1], period.end() + _PART_REACH)
    line = max(lo, clause.rfind("\n", lo, period.start()) + 1)
    ends = clause.find("\n", period.end(), hi)
    if ends >= 0 and _LABEL_COLON.search(clause, line, period.end()) and not clause[ends + 1].islower():
        lo, hi = line, ends
    own = _without_tax(_NO_DISCOUNT.sub(" ", clause[lo:hi]))
    return not _CONDITION.search(own) and not _SENDER_PAYS.search(own)


def _relative(clause: str, dates: list[tuple[int, int, date]], grounding: Grounding) -> list[_Statement]:
    """Payment periods the clause counts from the invoice's date or its arrival ("binnen 14 Tagen nach
    dem Rechnungsdatum", "Zahlungsziel: 7 Tage nach Rechnungsdatum") — and those it counts from nothing it names
    ("Zahlbar innerhalb von 14 Tagen", :data:`_BARE_PAYMENT`; "Zahlbar 14 Tage netto", :data:`_NET_DAYS`), marked
    ``bare``. Each is read in its own sentence, never one with the table above it (:func:`_blocks`); where that sentence
    offers a discount too, only the term it calls net counts (:func:`_net_beside_discount`)."""
    asked = _PAYMENT_CUE_MORE.search(clause) and not _SENDER_PAYS.search(clause)
    if not (
        _PAYMENT_CUE.search(clause)
        or asked
        or re.search(r"zahlung|überweis|payment|\bnetto?\b", clause, re.IGNORECASE)
    ):
        return []
    discount = _discounted(clause)
    if _OBJECTION_CUE.search(clause):
        return []  # a remedy's period ("Widerspruch … nach Zugang; die Zahlungspflicht bleibt"), not a payment's
    found = []
    for lo, hi in _blocks(clause):
        if _PAST.search(clause, lo, hi) or _SAVES.search(clause, lo, hi):
            continue
        matches = [
            (match, match.group("anchor").casefold()) for match in _RELATIVE_PAYMENT.finditer(clause, lo, hi)
        ]
        matches += [
            (match, "")
            for pattern in (_BARE_PAYMENT, *_NET_DAYS)
            for match in pattern.finditer(clause, lo, hi)
        ]
        above = _row_above(clause, lo)
        offered = bool(matches) and (discount or bool(_PERCENT.search(_without_tax(clause[lo:hi]))))
        for match, anchor in matches:
            # beside a discount only the term the letter calls net counts, never the discount's own
            net = offered and _net_beside_discount(clause, match, lo)
            if not net and (
                discount
                or (not anchor and not _unconditional(clause, match, (lo, hi)))
                or not _pays_within(clause, match, lo, bare=not anchor)
            ):
                continue
            periods = parse_periods(re.sub(r"\([^)]*\)", "", match.group("period")))
            if len(periods) != 1:
                continue
            amount, unit = periods[0]
            spec = DateSpec(
                type="relative",
                anchor="receipt" if anchor.startswith(_ARRIVAL_ANCHORS) else "document_date",
                amount=amount,
                unit=unit,
                nature="payment",
                shift_rule="auto",
                text=match.group().strip(),
            )
            window = clause[max(0, match.start() - _AMOUNT_REACH) : match.end() + _AMOUNT_REACH]
            context = (
                _label_before(clause[max(above, match.start() - _CUE_REACH) : match.start()])
                + match.group()
                + _label_after(clause[match.end() : match.end() + _AFTER_REACH])
            )
            found.append(
                _Statement(
                    spec,
                    match.group().strip(),
                    window,
                    grounding,
                    context=context,
                    bare=not anchor,
                    line=_line_before(clause, match.start()) + match.group(),
                    beside=_line_after(clause, match.end()),
                    until=_last_day_said(clause, match.end(), dates),
                )
            )
    return found


def _last_day_said(clause: str, end: int, dates: list[tuple[int, int, date]]) -> date | None:
    """The day the sentence of a period that ends at ``end`` names as its last ("innerhalb von 14 Tagen, spätestens bis
    zum 18.11.2026", "14 Tage netto (bis 16.11.2026)"): the next date, with words between that say so
    (:data:`_LAST_DAY_SAID`)."""
    at = bisect_left(dates, end, key=lambda found: found[0])
    if at == len(dates) or dates[at][0] - end > _CUE_REACH:
        return None
    start, _, day = dates[at]
    return day if _LAST_DAY_SAID.match(clause[end:start]) else None


def _relative_deadline(clause: str, grounding: Grounding) -> list[_Statement]:
    """Notice and declaration periods the clause counts from this letter's date or its arrival ("Bitte
    reichen Sie die Unterlagen binnen 14 Tagen nach Zugang dieses Schreibens ein") — with the person's act
    they are the last days for, never how long something lasts ("gilt drei Monate nach Zugang")."""
    nature = _new_nature(clause)
    if nature is None or _PAST.search(clause) or _OPTIONAL.search(clause) or _discounted(clause):
        return []
    if _LASTS.search(clause) or not _SENT.search(clause):
        return []
    found = []
    for match in _RELATIVE_LETTER.finditer(clause):
        periods = parse_periods(match.group("period"))
        if len(periods) != 1:
            continue
        amount, unit = periods[0]
        anchor = match.group("anchor").casefold().split()[0]
        spec = DateSpec(
            type="relative",
            anchor="receipt" if anchor in _LETTER_ARRIVAL else "document_date",
            amount=amount,
            unit=unit,
            nature=nature,
            shift_rule="auto",
            text=match.group().strip(),
        )
        window = clause[max(0, match.start() - _AMOUNT_REACH) : match.end() + _AMOUNT_REACH]
        found.append(_Statement(spec, match.group().strip(), window, grounding, context=clause))
    return found


def _letter_dates(clause: str, dates: list[tuple[int, int, date]], grounding: Grounding) -> list[_Statement]:
    """Dates the letter gives for itself ("Mit diesem Bescheid vom 06.04.2027 setzen wir …")."""
    found = []
    for start, end, day in dates:
        before = clause[max(0, start - _CUE_REACH) : start]
        cue = _SELF_DATE.search(before)
        if cue is None and _OWN_DECISION_AFTER.match(clause[end:]):
            cue = _OWN_DECISION_BEFORE.search(before)
        if cue is None:
            continue
        phrase = (before[cue.start() :] + clause[start:end]).strip()
        found.append(
            _Statement(DateSpec(type="none", text=phrase), phrase, clause, grounding, letter_date=day)
        )
    return found


def _one_date(line: str, start: int, end: int) -> date | None:
    """The date written at ``line[start:end]`` — ``None`` when its day and month could be read either way
    (03/05/2026)."""
    days = {found for s, e, m in date_spans(line) if (s, e) == (start, end) and (found := m.as_date())}
    return days.pop() if len(days) == 1 else None


def _header(lines: list[str]) -> list[str]:
    """The lines of a letter's header: those before its salutation ("Sehr geehrte …", "Dear …") — without
    one, those before its first sentence or its first table (a row of cells: an invoice's number and date)."""
    for index, line in enumerate(lines):
        if SALUTATION.match(line.strip()):
            return lines[:index]
    for index, line in enumerate(lines):
        if (
            _SENTENCE_END.search(line)
            or (line.rstrip().endswith(".") and len(line.split()) >= 4)
            or _TABLE_ROW.search(line)
        ):
            return lines[:index]
    return lines


def header(lines: list[str]) -> list[str]:
    """The lines of a letter's header (:func:`_header`): those before its salutation, else before its first
    sentence or table."""
    return _header(lines)


Box = tuple[str, float, float, float, float]


def _page_words(page: PageInput) -> list[Box]:
    """The page's words with their boxes (``text, x0, y0, x1, y1``; none for a transcript)."""
    words: Sequence[Any] = page.words if isinstance(page, PageText | Page) else page[2]
    boxes: list[Box] = []
    for word in words:
        if isinstance(word, Word):
            boxes.append((word.text, word.x0, word.y0, word.x1, word.y1))
        elif len(word) >= 5:
            boxes.append((str(word[0]), float(word[1]), float(word[2]), float(word[3]), float(word[4])))
    return boxes


def _under(words: list[Box], value: str) -> bool:
    """Whether the date ``value`` stands on the page right under a "Datum" / "Date" label — a column's
    value, not another column's."""
    labels = [box for box in words if fold_punctuation(box[0]).strip(":").casefold() in ("datum", "date")]
    token = value.split()[0].strip(".,;")
    values = [box for box in words if fold_punctuation(box[0]).strip(".,;") == token]
    return any(
        label[2] < found[2] < label[4] + _UNDER_REACH and min(label[3], found[3]) > max(label[1], found[1])
        for label in labels
        for found in values
    )


def _header_date(
    text: str, words: list[Box], grounding: Grounding, *, blocks: bool = True
) -> list[_Statement]:
    """The date the letter's header gives for it: the first "Datum:" / "Date:" label of its first page's
    header (:func:`_header`), with its date after it on the same line ("Datum: 02.03.2026", "Datum
    22.09.2026") or under it on the next (a column's label above its value: on the page, right under the
    label; without word boxes, the label and the date each alone on their line) — the only date on that
    line, ending it, and one that reads one way. Never a table's row or a line naming an event ("Tatort",
    "Uhrzeit", "Termin"), nor a date after "vom" ("Ihr Schreiben vom …"): an old invoice's, an offence's or
    an appointment's date is not the letter's."""
    lines = _header(fold_punctuation(text).splitlines())
    for index, line in enumerate(lines):
        for start, end, _ in date_spans(line):
            # near the date only: a line of thousands of dates is searched once, not once per date
            label = _HEADER_SAME_LINE.search(line, max(0, start - _LABEL_REACH), start)
            if label is None:
                continue
            day = _one_date(line, start, end)
            above = lines[index - 1] if index else ""
            below = lines[index + 1] if index + 1 < len(lines) else ""
            if (
                day is None
                or "|" in line
                or _EVENT.search(line)
                or (blocks and (_BLOCK_ABOVE.search(above) or _BLOCK_BELOW.search(below)))
            ):
                return []  # an appointment's block ("Ihr Termin:" / "Datum: …" / "Uhrzeit: …")
            phrase = re.sub(r"\s+", " ", line[label.start("label") : end]).strip()
            return [_Statement(DateSpec(type="none", text=phrase), phrase, line, grounding, letter_date=day)]
        label = _HEADER_LINE_END.search(line)
        if label is None or index + 1 >= len(lines):
            continue
        following = lines[index + 1].rstrip()
        spans = {(start, end) for start, end, _ in date_spans(following)}
        if len(spans) != 1 or _TABLE_ROW.search(line) or _EVENT.search(f"{line} {following}"):
            return []
        [(start, end)] = spans
        day = _one_date(following, start, end)
        if end != len(following) or day is None or _ANOTHER_DATE.search(following[:start]):
            return []  # not its value, or another date's ("Ihr Schreiben vom 15.02.2026")
        value = following[start:end]
        if words and not _under(words, value):
            return []  # under another column
        alone = line.strip().rstrip(":").strip() == label.group("label") and following.strip() == value
        if not words and not alone:
            return []  # without the page's word boxes: only a label and a date each alone on its line
        phrase = f"{label.group('label')} {value}"
        quote = re.sub(r"\s+", " ", following).strip()  # the page's own words, for the evidence
        statement = _Statement(
            DateSpec(type="none", text=phrase), phrase, following, grounding, letter_date=day, quote=quote
        )
        return [statement]
    return []


def letter_statements(pages: Sequence[PageInput], *, blocks: bool = True) -> list[_Statement]:
    """Every deadline statement :func:`find_rivals` can read in the letter, and the dates it gives for
    itself (in its text, and in its first page's header: :func:`_header_date`). ``blocks``: a "Datum:" line in
    an appointment's block ("Uhrzeit: …" under it) is no date of the letter's — for its start; a rival only
    ever lowers a date, so it keeps that line (a print time under the letter's own date)."""
    found: list[_Statement] = []
    for index, page in enumerate(pages):
        text, grounding = _page_text(page)
        if index == 0:
            found += _header_date(text, _page_words(page), grounding, blocks=blocks)
        clauses = _clauses(join_hyphenated(text))  # "Rechnungs-" over "datum" is one word
        for clause, dates in clauses:
            found += _explicit(clause, dates, grounding)
            found += _relative(clause, dates, grounding)
            found += _relative_deadline(clause, grounding)
            found += _letter_dates(clause, dates, grounding)
        for at, (clause, _) in enumerate(clauses):
            asked = _ASKED_INCLUDING.search(clause) if _ENDS_INCLUDING.search(clause) else None
            whole, dated = "", []
            for rest, dates in clauses[at + 1 : at + 3]:  # "… inkl.", "MwSt.", "(19 %) innerhalb …"
                if asked is None or (asked["tax"] and not rest.lstrip().startswith("(")):
                    break
                moved = len(asked.group())
                whole = asked.group() + rest
                dated += [(start + moved, end + moved, day) for start, end, day in dates]
                asked = _ASKED_INCLUDING.match(whole)
            if whole:
                found += _explicit(whole, dated, grounding)
                found += _relative(whole, dated, grounding)
    return found


def _nature(item: ExtractedItem) -> Nature | None:
    if item.date.nature == "objection":
        return "objection"
    if item.kind == "payment" or item.date.nature == "payment":
        return "payment"
    if item.date.nature == "notice":
        return "notice"
    if item.date.nature == "declaration":
        return "declaration"
    return None


def _normalised(text: str) -> str:
    return normalise_with_map(text)[0]


def _is_own(statement: _Statement, quote: str) -> bool:
    """Whether the statement is the to-do's own sentence (its quote, normalised once by the caller, says it: a quote
    of a long line is never normalised again per statement)."""
    phrase = _normalised(statement.phrase)
    return bool(phrase) and phrase in quote


def _found(patterns: dict[str, re.Pattern[str]], text: str) -> set[str]:
    return {key for key, pattern in patterns.items() if pattern.search(text)}


def _own_words(item: ExtractedItem) -> str:
    return f"{item.quote} {item.date.text or ''}"


def _another_sum(statement: _Statement, amount: float) -> bool:
    """Whether the sum right after a payment statement on its line (:data:`_SUM_BESIDE`) says it is about other money
    than the to-do's ``amount``, wherever that stands near: the amount less a discount ("Zahlbar bis 12.11.2026: 346,36
    EUR" of 353,43 EUR), or the price of days no word asks to pay within ("Miete Rüttelplatte 3 Tage netto 90,00")."""
    if not _SUM_BESIDE.match(statement.beside) or _MORE_ADDED.search(statement.beside):
        return False
    beside = parse_amounts(statement.beside)
    if not beside or any(abs(a - amount) < 0.005 for a in beside):
        return False
    asked = _PAYS.search(statement.line) or _TERMS.search(statement.line)
    return _DISCOUNTED_SHARE * amount <= beside[0] < amount or (statement.bare and not asked)


def _collected(words: str) -> bool:
    """Whether ``words`` say that the sender collects the money (:data:`_COLLECTED`)."""
    return bool(_COLLECTED.search(words)) and not _NOT_COLLECTED.search(words)


def _other_obligation(statement: _Statement, item: ExtractedItem, others: Sequence[ExtractedItem]) -> bool:
    """Whether the statement dates another to-do of the letter (its date or its period), names an
    amount that is not the to-do's (an instalment, a fee) or a kind of obligation the to-do's own
    sentence does not ("die neuen Abschläge … erstmals am", "die nächste Vorauszahlung ist fällig am"),
    or — for an objection — another remedy than the to-do's (a Klage's date is not a Beschwerde's), for a
    declaration something else to send (the documents' date is not the questionnaire's), for a notice
    another right to cancel (a special right's date is not the ordinary notice's)."""
    if _found(_OTHER_OBLIGATION, statement.context) - _found(_OTHER_OBLIGATION, _own_words(item)):
        return True
    own = f"{_own_words(item)} {item.title}"
    if statement.spec.nature == "objection":
        remedies = _found(_REMEDIES, own)
        if not remedies & _found(_REMEDIES, statement.context):
            return True  # another remedy, or the to-do names none: whether it is the same can't be told
    declared = _found(_DECLARED, statement.context)
    if statement.spec.nature == "declaration" and not _found(_DECLARED, own) & declared:
        # something else to send, or the to-do names nothing: whether it is the same can't be told
        return True
    if statement.spec.nature == "notice" and _found(_NOTICE_KINDS, own) != _found(
        _NOTICE_KINDS, statement.context
    ):
        return True
    spec = statement.spec
    for other in others:
        if other is item or other.date.type == "none":
            continue
        if spec.type == "fixed" and other.date.type == "fixed" and other.date.date == spec.date:
            return True
        if (
            spec.type == "relative"
            and other.date.type == "relative"
            and (other.date.amount, other.date.unit) == (spec.amount, spec.unit)
        ):
            return True
    if item.amount is None:
        return False
    amounts = parse_amounts(statement.window)
    if amounts and all(abs(a - item.amount) >= 0.005 for a in amounts):
        return True
    return _another_sum(statement, item.amount)


def _rival(statement: _Statement) -> Rival:
    return Rival(
        statement.spec, statement.phrase, statement.grounding, bare=statement.bare, until=statement.until
    )


#: What :func:`rival_statements` found in a letter, for :func:`find_rivals` of each of its to-dos.
Statements = Sequence[_Statement]


def rival_statements(pages: Sequence[PageInput]) -> Statements:
    """The letter's statements :func:`find_rivals` looks through (:func:`letter_statements`): read once for all the
    to-dos of a letter, as a long one takes a second."""
    return letter_statements(pages, blocks=False)


def find_rivals(
    item: ExtractedItem,
    others: Sequence[ExtractedItem],
    pages: Sequence[PageInput],
    statements: Statements | None = None,
) -> tuple[Rival, ...]:
    """The letter's other statements that date the same obligation as ``item`` (see the module
    docstring); ``others`` are the reading's to-dos, ``item`` among them. Found in the text alone: whether
    a statement's date differs from the to-do's is for :func:`settle` to say. ``statements``: the letter's, when
    already read (:func:`rival_statements`)."""
    if item.date.type == "none" or item.recurrence is not None or item.direction == "in":
        return ()
    nature = _nature(item)
    if _discounted(item.quote):
        return ()  # its sentence speaks of a discount: which date is the discount's is the reading's to tell
    if nature in _NEW_NATURES and _OPTIONAL.search(item.quote):
        # an optional earlier day ("möglichst bis"): which date must be met is the reading's to tell
        nature = None
    rivals: list[Rival] = []
    quote: str | None = None  # the to-do's quote, normalised once it is needed
    # a period in the to-do's own sentence is a second date only when the date read is another place's: the sentence
    # says "innerhalb von 14 Tagen ab Rechnungsdatum", the date is the payment box's ("Zahlungsziel: 20.03.2026")
    periods: list[_Statement] = []
    elsewhere = False
    collected = nature == "payment" and _collected(_own_words(item))
    for statement in rival_statements(pages) if statements is None else statements:
        if statement.letter_date is not None:
            if item.date.type == "relative":
                rivals.append(
                    Rival(
                        item.date,
                        statement.phrase,
                        statement.grounding,
                        statement.letter_date,
                        statement.quote,
                    )
                )
            continue
        if nature is None or statement.spec.nature != nature:
            continue
        if quote is None:
            quote = _normalised(item.quote)
        if _is_own(statement, quote):
            if statement.spec.type == "relative" and item.date.type == "fixed":
                periods.append(statement)
            continue
        if statement.spec.type == "fixed" and statement.spec.date == item.date.date:
            elsewhere = True
        if collected and not _collected(statement.line + statement.beside):
            continue
        if _other_obligation(statement, item, others):
            continue
        rivals.append(_rival(statement))
    if elsewhere:
        rivals += [_rival(own) for own in periods]
    unique = {(rival.spec.model_dump_json(), rival.statement, rival.letter_date): rival for rival in rivals}
    return tuple(unique.values())


def law_rivals(
    spec: DateSpec, pages: Sequence[PageInput], statements: Statements | None = None
) -> tuple[Rival, ...]:
    """For a deadline the law adds to the letter (``spec``, :func:`~ordnung.ingest.plan.sync_rule_items`):
    the dates the letter gives for itself, each to count it from (:func:`settle_law`). ``statements``: as for
    :func:`find_rivals`."""
    rivals = {
        (statement.phrase, statement.letter_date): Rival(
            spec, statement.phrase, statement.grounding, statement.letter_date, statement.quote
        )
        for statement in (rival_statements(pages) if statements is None else statements)
        if statement.letter_date is not None
    }
    return tuple(rivals.values())


# --------------------------------------------------------------------------------------------------
# Settling the dates (compute stage)
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Settled:
    """A to-do's receipt after :func:`settle`: the earlier date kept, both named. ``fixed``: the date
    kept is one the letter writes (not a period the engine counted)."""

    receipt: ComputationReceipt
    fixed: bool


@dataclass(frozen=True)
class _Candidate:
    due: date
    receipt: ComputationReceipt
    statement: str
    fixed: bool
    rival: Rival | None = None


def _short(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= _QUOTE_CHARS else text[: _QUOTE_CHARS - 1].rstrip() + "…"


def _said(item: ExtractedItem, due: date, rivals: Sequence[Rival]) -> str:
    """The letter's words for the to-do's own date: its date's words or its sentence — or, when those don't write the
    day read, the statement elsewhere in the letter that does ("Zahlungsziel: 20.03.2026")."""
    words = item.date.text or item.quote
    if item.date.type != "fixed" or any(
        day.as_date() == due for *_, day in date_spans(fold_punctuation(words))
    ):
        return words
    return next((rival.statement for rival in rivals if parse_date(rival.spec.date) == due), words)


def _noun(item: ExtractedItem) -> str:
    return {"payment": "payment", "deadline": "deadline", "appointment": "appointment"}.get(item.kind, "date")


def _history(written: date, ctx: RuleContext) -> bool:
    """Whether a date the letter writes can't be a second date to meet: on or before the letter's own
    date (the letter's date itself, or a reminder's original due date) — or, when the letter's date is
    not known, before the day it arrived (or today)."""
    if ctx.document_date is not None:
        return written <= ctx.document_date
    return written < (ctx.received_date or ctx.today)


def _agrees(rival: Rival, due: date, own: date) -> bool:
    """Whether a payment's period that ends on ``due`` says nothing against ``own``, the to-do's date. It ends later:
    its end moves off a weekend (§ 193 BGB) where a printed day doesn't, it may count from the invoice's arrival, or it
    is another thing's (a guarantee), and the date kept is the earlier one anyway. Or its own sentence names that day as
    its last ("innerhalb von 14 Tagen, spätestens bis zum 18.11.2026")."""
    if rival.spec.type != "relative" or rival.spec.nature != "payment" or rival.letter_date is not None:
        return False
    return due > own or (rival.until == own and (own - due).days <= _LAST_DAY_REACH)


def _rival_candidate(rival: Rival, own: date, ctx: RuleContext, postal_buffer_days: int) -> _Candidate | None:
    """The date a rival statement gives, computed as the to-do's own is — ``None`` when it gives the
    same date, none, a written date that is history (:func:`_history`), or a date before the letter's own
    as read. A date the letter gives for itself counts only near the one read (:data:`_LETTER_DATE_REACH`):
    a letter is not dated weeks apart — such a date is another's (an old invoice's, the decision a
    Widerspruchsbescheid rules on)."""
    if rival.letter_date is not None:
        if ctx.document_date is None or rival.letter_date == ctx.document_date:
            return None
        if abs((rival.letter_date - ctx.document_date).days) > _LETTER_DATE_REACH:
            return None
        counted = replace(ctx, document_date=rival.letter_date)
    elif rival.notice:
        counted = replace(ctx, quote=rival.statement, letter_kind=None)
    else:
        if rival.spec.type == "relative" and ctx.letter_kind in PAYMENT_DEMAND_KINDS:
            return None  # a reminder's "14 Tage nach Rechnungsdatum" counts from the old invoice's date
        if rival.bare and ctx.letter_kind != "invoice":
            return None
        written = parse_date(rival.spec.date)
        if written is not None and _history(written, ctx):
            return None
        counted = replace(ctx, quote=rival.statement)
    receipt = grade_reading(
        compute_due(rival.spec, counted, postal_buffer_days=postal_buffer_days), rival.grounding, ()
    )
    due = parse_date(receipt.due_date)
    if due is None or due == own or _agrees(rival, due, own):
        return None
    if not rival.notice and ctx.document_date is not None and due < ctx.document_date:
        return None
    return _Candidate(due, receipt, rival.statement, rival.spec.type == "fixed", rival)


def _same_end(item: ExtractedItem, found: _Candidate, ctx: RuleContext, postal_buffer_days: int) -> bool:
    """Whether a day the letter prints for a payment is the very day the to-do's own period ends on, before that end
    moved to the next working day (§ 193 BGB): "30 Tage nach Rechnungsdatum" beside "Fällig am: 01.11.2026", a
    Sunday, says the same thing twice."""
    if not found.fixed or item.date.type != "relative" or _nature(item) != "payment":
        return False
    ended = compute_due(
        item.date.model_copy(update={"shift_rule": "none"}), ctx, postal_buffer_days=postal_buffer_days
    )
    return parse_date(ended.due_date) == found.due


def rival_due(rival: Rival, own: date, ctx: RuleContext, postal_buffer_days: int) -> date | None:
    """The date ``rival`` gives, computed as :func:`settle` computes it (``None`` when it gives none, the same
    date as ``own``, or one :func:`settle` leaves out)."""
    found = _rival_candidate(rival, own, ctx, postal_buffer_days)
    return found.due if found is not None else None


def _warning(noun: str, own: _Candidate, other: _Candidate, kept: date, ctx: RuleContext) -> str:
    """The warning naming both dates, the earlier first."""
    rival = other.rival
    first, second = sorted((own, other), key=lambda candidate: candidate.due)
    if rival is not None and rival.letter_date is not None and ctx.document_date is not None:
        early, late = sorted((ctx.document_date, rival.letter_date))
        return (
            f"The letter gives two dates for itself: {fmt_date(early)} and {fmt_date(late)} "
            f"(“{_short(rival.statement)}”), so this {noun} is {fmt_date(first.due)} or {fmt_date(second.due)}. "
            + (
                f"We use the earlier one, {fmt_date(kept)} — please check which date applies."
                if kept >= first.due
                # a third date found (the letter's own notice) is earlier than both
                else f"We use the earliest of the dates found, {fmt_date(kept)} — please check which date applies."
            )
        )
    if rival is not None and rival.notice:
        return (
            f"Claude's reading and the letter's own instructions on how to object give two dates for this "
            f"{noun}: {fmt_date(first.due)} (“{_short(first.statement)}”) and {fmt_date(second.due)} "
            f"(“{_short(second.statement)}”). We use the earlier one, {fmt_date(kept)} — please check which date "
            "applies."
        )
    return (
        f"The letter gives two dates for this {noun}: {fmt_date(first.due)} (“{_short(first.statement)}”) "
        f"and {fmt_date(second.due)} (“{_short(second.statement)}”). We use the earlier one, {fmt_date(kept)} "
        "— please check which date applies."
    )


def _step(label: str, day: date | None) -> ComputationStep:
    return ComputationStep(
        label=label,
        date=day.isoformat() if day else None,
        rule_id=CONFLICTING_DATES,
        citation=catalog.citation(CONFLICTING_DATES),
    )


def _lead_step(candidate: _Candidate) -> ComputationStep | None:
    """The step before a rival's own computation, saying where in the letter it comes from."""
    rival = candidate.rival
    if rival is None:
        return None
    if rival.letter_date is not None:
        return _step(
            f"The letter also gives {fmt_date(rival.letter_date)} as its own date (“{_short(rival.statement)}”) "
            "— counted from that date:",
            rival.letter_date,
        )
    return _step(f"The letter also says “{_short(rival.statement)}”:", None)


def _other_step(noun: str, candidate: _Candidate, kept: _Candidate, ctx: RuleContext) -> ComputationStep:
    """The step naming a date the letter gives that is not the one kept."""
    rival = candidate.rival
    if rival is None:  # the to-do's own date, as read
        if (
            kept.rival is not None and kept.rival.notice
        ):  # beside the letter's own notice: the reading's, not the letter's
            return _step(
                f"Claude's reading gives {fmt_date(candidate.due)} (“{_short(candidate.statement)}”)",
                candidate.due,
            )
        if kept.rival is not None and kept.rival.letter_date is not None and ctx.document_date is not None:
            return _step(
                f"Counted from {fmt_date(ctx.document_date)}, the letter's date as read: {fmt_date(candidate.due)}",
                candidate.due,
            )
        return _step(
            f"The date as read from the letter is {fmt_date(candidate.due)} (“{_short(candidate.statement)}”)",
            candidate.due,
        )
    if rival.letter_date is not None:
        return _step(
            f"Counted from {fmt_date(rival.letter_date)}, the date the letter also gives for itself "
            f"(“{_short(rival.statement)}”): {fmt_date(candidate.due)}",
            candidate.due,
        )
    return _step(
        f"The letter also gives {fmt_date(candidate.due)} for this {noun} (“{_short(candidate.statement)}”)",
        candidate.due,
    )


def settle_law(
    receipt: ComputationReceipt,
    spec: DateSpec,
    rivals: Sequence[Rival],
    ctx: RuleContext,
    *,
    postal_buffer_days: int,
) -> Settled | None:
    """:func:`settle` for a deadline the law adds to the letter (``spec``, its ``receipt`` computed in
    ``ctx``) when the letter gives two dates for itself (``rivals``: :func:`law_rivals`): counted from each,
    the earlier date is kept — the law counts it from the letter's date or its arrival, so acting by the
    earlier is on time whichever date the letter really has."""
    item = ExtractedItem(kind="deadline", title="", date=spec, quote="")
    return settle(receipt, item, rivals, ctx, postal_buffer_days=postal_buffer_days, law=True)


def settle(
    receipt: ComputationReceipt,
    item: ExtractedItem,
    rivals: Sequence[Rival],
    ctx: RuleContext,
    *,
    postal_buffer_days: int,
    law: bool = False,
) -> Settled | None:
    """The to-do's receipt when the letter gives it another date (``None`` when it gives none): the
    earliest of the dates kept, with the engine's steps for it, a step per other date and one saying
    why the earlier one is kept, a warning naming both dates, rule ``conflicting_dates`` and ``low``
    confidence. ``receipt`` is the to-do's own (graded), computed in ``ctx``; ``law``: a deadline the
    law adds (:func:`settle_law`)."""
    own_due = parse_date(receipt.due_date)
    if own_due is None or not rivals:
        return None
    own = _Candidate(own_due, receipt, _said(item, own_due, rivals), item.date.type == "fixed")
    others: list[_Candidate] = []
    for rival in rivals:
        found = _rival_candidate(rival, own_due, ctx, postal_buffer_days)
        if found is not None and _same_end(item, found, ctx, postal_buffer_days):
            continue
        if found is not None and all(found.due != seen.due for seen in others):
            others.append(found)
    if not others:
        return None
    noun = _noun(item)
    kept = min([own, *others], key=lambda candidate: candidate.due)
    dates = len({own.due, *(other.due for other in others)})
    count = _COUNTS.get(dates, str(dates))
    lead = _lead_step(kept)
    own_dates = {ctx.document_date, *(other.rival.letter_date for other in others if other.rival is not None)}
    # the letter's own notice set beside the reading's date: the other date is the reading's, not the letter's
    noticed = any(other.rival is not None and other.rival.notice for other in others)
    source = (
        "Claude's reading and the letter's own instructions on how to object give"
        if noticed
        else "The letter gives"
    )
    why = (
        f"The law counts this deadline from the letter's date or its arrival, and the letter gives "
        f"{_COUNTS.get(len(own_dates), str(len(own_dates)))} dates for itself: we keep the earliest, "
        f"{fmt_date(kept.due)} — acting by it is on time whichever date the letter really has"
        if law
        else f"{source} {count} different dates for this {noun}: we keep the earliest, "
        f"{fmt_date(kept.due)} — acting by it is on time whichever date applies"
    )
    steps = [
        *([lead] if lead is not None else []),
        *kept.receipt.steps,
        *(_other_step(noun, other, kept, ctx) for other in [own, *others] if other is not kept),
        _step(why, kept.due),
    ]
    warnings = [_warning(noun, own, other, kept.due, ctx) for other in others]
    later = ", ".join(fmt_date(c.due) for c in sorted([own, *others], key=lambda c: c.due) if c is not kept)
    also = (
        "Claude's reading also gives"
        if noticed and len(others) == 1 and kept is not own
        else "The letter also gives"
    )
    summary = f"{kept.receipt.summary} {also} {later}; this is the earlier date.".strip()
    rule_ids = [
        *kept.receipt.rule_ids,
        *([] if CONFLICTING_DATES in kept.receipt.rule_ids else [CONFLICTING_DATES]),
    ]
    settled = kept.receipt.model_copy(
        update={
            "steps": steps,
            "rule_ids": rule_ids,
            "warnings": [*kept.receipt.warnings, *warnings],
            "summary": summary,
            "confidence": "low",
        }
    )
    return Settled(settled, kept.fixed)
