"""How a payment is made: a transfer the person sends, money paid in person (card or cash on site), or
money that moves without them (a SEPA direct debit the sender collects, money coming in). Mirrored by
``web/src/lib/payments.ts`` and ``paysOnSite`` in ``web/src/features/document/item-meta.ts``.

Policy (ADR 0007):

* **A debit failed** (:func:`debit_failed`) when one clause says so as a fact: a *Rücklastschrift*;
  a debit (Lastschrift, Abbuchung, Einzug, debit, payment, Zahlung) returned, booked back, recalled,
  failed or bounced; "mangels Deckung", "nicht gedeckt", "konnte nicht eingezogen werden", "could
  not be debited". A clause that only warns of one says no such thing: a condition or what a
  returned debit costs (:data:`_WARNING`: *bei* opening the clause, *falls*, *sollte*, *wenn*,
  *sofern*, *im Fall*, *für jede*, *if*, *in case*, *should*, *each*, *every*, *kostet*, *Kosten*,
  *cost*) — the stock "Bei Rücklastschrift berechnen wir 3,00 € Gebühr" on a direct-debit bill.
  "Returned" without a debit beside it is anything returned ("the router must be returned").
* **A to-do is a direct debit** when its own words (title, action, description) name one —
  :data:`DEBIT_WORDS`, German or English — unless one of them says the debit failed (after one, the
  person transfers) or its action asks for a transfer (:func:`asks_for_transfer`).
* **An action asks for a transfer** when it names one its clause doesn't wave off outright ("no separate transfer is
  needed", "überweisen Sie nichts" — never with a condition: "transfer it if it was not debited"), or a standing order (*Dauerauftrag*) the person
  sets up or changes: their own transfer, every period ("Adjust your standing order to the new total
  rent unless you use direct debit"), so it gets a send-by day. A standing order its clause tells them
  to end, because the payee now collects, asks for none: an end word — cancel, stop, end, discontinue,
  delete, no longer, not … anymore, don't need (*löschen*, *kündigen*, *nicht mehr*: :data:`_ORDER_ENDED`)
  — at most three words from it and nearer to it than to a word of the debit (direct debit, collect,
  mandate, *Lastschrift*, *Einzug*: :data:`_ORDER_DEBIT`), so "set up a standing order, as we no longer
  collect by direct debit" sets one up. *Einstellen* ("Dauerauftrag einstellen", "stellen Sie ihn ein")
  is an end word too, unless its clause sets the order *auf* something ("stellen Sie ihn auf 670 € ein").
* **A letter's sentence speaks of a direct debit** (:func:`debit_in_sentence`) when it names one —
  the same words, a mandate's reference or the creditor's ID, the split verb "buchen … ab", or
  "einziehen" in a clause that names the account or the money ("von Ihrem Konto eingezogen", "ziehen
  den Betrag … ein"; moving in names neither: "sobald Sie eingezogen sind") — in a clause that doesn't
  say it failed, and none of its clauses asks for a transfer (a SEPA mandate offered as the
  alternative: "Sofern Sie nicht am Lastschriftverfahren teilnehmen, überweisen Sie …"). A failure
  cancels only the debit of its own clause: "…wird abgebucht; die letzte Lastschrift wurde
  zurückgegeben" still names a debit, and no GiroCode is the safe side. A transfer its own clause
  waves off ("eine Überweisung ist nicht nötig", "überweisen Sie nicht") asks for none.
* **A clause** ends at a comma, a full stop, ``;``, ``:``, ``!`` or ``?`` — not at the marks inside
  a number or a date ("29,90 €", "am 15.10. von Ihrem Konto"). An action's transfer is read up to a spaced dash
  too, and a negation about the debit waves off no transfer: "No direct debit – transfer €120" asks for one.
* **The reference to type** into a transfer (:func:`payment_reference`) is the letter's reference
  without a leading label word such as "Kassenzeichen": the payee's bookkeeping matches the number,
  and the label only takes room in the 140 characters.

"Einziehen" and "Einzug" are left out of the to-do's words (in a tenancy they are moving in), and so
are the mandate's reference and the creditor's ID (a letter asking for a transfer after the mandate
ended prints them too).

Limits: wording is matched, not understood — a sentence that names a debit in words these lists
don't know reads as a transfer; one that names a debit and a transfer in some other way reads as
a debit (no code; the safe side, SPEC §GiroCode). A warning worded without these markers ("Rück-
lastschriften: 3 €") reads as a failure; a real failure told only in a clause with one of them ("die
Lastschrift wurde zurückgegeben und verursacht Kosten") doesn't. An end word that near a standing
order ends it whatever the words between say ("you don't need to change your standing order").
"""

from __future__ import annotations

import re

from ordnung.models import ExtractedItem, Item

#: A direct debit in a to-do's words or a letter's sentence (German and English wording).
DEBIT_WORDS = re.compile(
    r"direct debit|automatic(?:\s+\w+)?\s+debit|debited|collected automatically|sufficient funds|lastschrift|bankeinzug|abbuch|abgebucht"
    r"|kontodeckung",
    re.I,
)
#: A debit only a letter's sentence names: the mandate's reference, the creditor's ID, the split verb
#: "buchen … ab" (its particle closing the clause: "Den Betrag buchen wir am 15.10. ab").
_SENTENCE_DEBIT = re.compile(
    r"mandatsreferenz|gläubiger-?id"
    r"|\b(?:buche|buchen|bucht)\b.{0,80}?\bab\b(?=\s*(?:[,;:!?()]|\.(?!\d)|$))",
    re.I | re.S,
)
#: "Einziehen" (collect — or move in), counted in a clause that names the account or the money.
_COLLECT = re.compile(
    r"eingezogen|einzuziehen|einzieh|\b(?:ziehe|ziehen|zieht)\b.{0,80}?\bein\s*(?:\(|$)", re.I | re.S
)
_ACCOUNT_OR_MONEY = re.compile(r"konto|account|betrag|beitrag|summe|forderung|gebühr|prämie|entgelt", re.I)
_TRANSFER_WORDS = re.compile(r"\btransfer|überweis", re.I)
#: A standing order (*Dauerauftrag*): the person's own transfer, every period (module policy).
_STANDING_ORDER = re.compile(r"standing\s+order|dauerauftr", re.I)
#: A word that ends a standing order near it (the payee now collects: module policy).
_ORDER_ENDED = re.compile(
    r"\b(?:cancel|stop|delet|remov|terminat|discontinu)\w*|\bend(?:ing)?\b(?!\s+of\b)|\bclose\b(?!\s+to\b)"
    r"|\bswitch(?:ed)?\s+off\b|\bno\s+longer\b|\bany\s?more\b|(?:\bno|\bnot|n['’]t)\s+need"
    r"|lösch|kündig|beend|aufheb|widerruf|nicht\s+mehr",
    re.I,
)
#: *Einstellen*, which ends a standing order unless its clause sets it *auf* something (module policy).
_ORDER_SET_OFF = re.compile(r"einstell|eingestellt|\b(?:stelle|stellen|stellt)\b.{0,80}?\bein\b", re.I | re.S)
_ORDER_SET_TO = re.compile(r"\bauf\b", re.I)
#: A word of the debit that an end word near a standing order may be about instead (module policy).
_ORDER_DEBIT = re.compile(
    r"debit|collect|mandat|lastschrift|abbuch|abgebucht|einzug|einzieh|eingezogen", re.I
)
#: How far from a standing order an end word ends it, in words between them (module policy).
_ORDER_REACH = 3
_WORD = re.compile(r"\w+")
_DEBIT_NOUN = r"(?:lastschrift|abbuchung|einzug|debit|payment|zahlung)"
_FAILED_VERB = r"(?:zurückgegeben|zurückgebucht|zurückgerufen|fehlgeschlagen|returned|bounced|failed)"
#: A debit that failed: the bank returned it, or it couldn't be collected (in one clause).
_FAILED_DEBIT = re.compile(
    r"rücklastschrift|mangels\s+deckung|nicht\s+gedeckt"
    r"|nicht\b.{0,40}?(?:eingelöst|eingezogen|abgebucht|einziehen|abbuchen|ausgeführt|durchgeführt)"
    r"|(?:abbuchung|lastschrift|einzug).{0,40}?nicht\s+möglich"
    r"|could\s+not\s+be\s+(?:collected|debited)"
    rf"|{_DEBIT_NOUN}.{{0,60}}?{_FAILED_VERB}|{_FAILED_VERB}.{{0,60}}?{_DEBIT_NOUN}",
    re.I | re.S,
)
#: A clause that only warns of a failed debit: a condition, or what one costs (module policy).
_WARNING = re.compile(
    r"^\s*bei\b|\b(?:falls|sollten?|wenn|sofern|im\s+falle?|für\s+jede\w*|if|in\s+case|should|each|every)\b"
    r"|kost(?:et|en)\b|\bcosts?\b",
    re.I,
)
#: Where a clause ends (module policy): not at a comma or full stop inside a number or a date.
_CLAUSE_END = re.compile(r"[;:!?]|(?<!\d),|,(?!\d)|(?<!\d)\.(?!\d)")
#: … and in an action the dash between two of them ("Not debited – transfer €120"), for its transfer.
_DASH = re.compile(r"\s[–—-]+\s")
_NEGATION = r"(?:nicht|nichts|kein\w*|not|no|never|\w+n['’]t)"
_TRANSFER = r"(?:überweis\w*|transfer\w*)"
#: A transfer its clause waves off: a negation up to three words before it or four after it.
_NO_TRANSFER = re.compile(
    rf"\b{_NEGATION}\b(?:\W+\w+){{0,3}}?\W+{_TRANSFER}|{_TRANSFER}(?:\W+\w+){{0,4}}?\W+{_NEGATION}\b",
    re.I,
)
#: The same in an action, more strictly (there it decides that nothing is to pay): right before the transfer, or as
#: "a transfer isn't needed" — never "don't forget to transfer", nor over a word of the debit, which it is then about
#: ("no direct debit yet so transfer €120"); in English also with the words that lead to it ("you don't need to make a
#: transfer") …
_DEBIT_WORD = r"(?:direct|debit|collect|mandat|lastschrift|bankeinzug|einzug|abbuch|abgebucht)"
_TRANSFER_WAVED_OFF = re.compile(
    rf"\b{_NEGATION}\b(?!\W+(?:forget|vergess\w*|later|später)\b)(?:\W+(?!{_DEBIT_WORD})\w+){{0,2}}?\W+{_TRANSFER}"
    rf"|\b{_NEGATION}\s+(?:need|have|required)\s+to\s+(?:make|do|send|arrange)\s+(?:an?\s+)?(?:(?:separate|manual|bank)\s+)?{_TRANSFER}"
    rf"|überweis\w*\s+sie\s+(?:bitte\s+)?(?:nicht|nichts|kein\w*)\b"
    rf"|{_TRANSFER}\s+(?:(?:is|are|ist|sind)\s+)?(?:not|nicht)\s+(?:needed|necessary|required|nötig|notwendig|erforderlich)\b",
    re.I,
)
#: … nor in a clause with a condition or a day before which not to ("transfer it if it was not debited").
_ONLY_THEN = re.compile(
    r"\b(?:if|unless|until|before|once|except|falls|wenn|sofern|sollten?|bevor|vor|erst|solange|außer)\b",
    re.I,
)
#: A label a letter prints before its reference (module policy).
_REFERENCE_LABEL = re.compile(
    r"^(?:kassenzeichen|aktenzeichen|az\.?|buchungszeichen|verwendungszweck|zahlungsreferenz"
    r"|referenz(?:nummer)?|reference|ref\.?|vorgang(?:snummer)?|beitragsnummer"
    r"|(?:rechnungs|kunden|vertrags|mitglieds|vorgangs)-?(?:nummer|nr\.?)|rechnung(?:\s+nr\.?)?"
    r"|(?:invoice|customer)(?:\s+(?:no\.?|number))?)(?:\s*[:#]\s*|\s+)",
    re.I,
)


def _clauses(text: str) -> list[str]:
    return _CLAUSE_END.split(text)


def _clause_failed(clause: str) -> bool:
    return bool(_FAILED_DEBIT.search(clause)) and not _WARNING.search(clause)


def debit_failed(text: str) -> bool:
    """``text`` says a direct debit failed — returned by the bank, or not collected — as a fact, not
    as a warning (module policy)."""
    return any(_clause_failed(clause) for clause in _clauses(text))


def _description(item: Item | ExtractedItem) -> str | None:
    """A stored to-do's description (a reading's to-do has none yet)."""
    return item.description if isinstance(item, Item) else None


def _words_between(words: list[re.Match[str]], first: re.Match[str], second: re.Match[str]) -> int:
    """How many of the clause's ``words`` lie between two matches (0 when they touch or share a word)."""

    def span(match: re.Match[str]) -> tuple[int, int]:
        touched = [
            i for i, word in enumerate(words) if word.end() > match.start() and word.start() < match.end()
        ]
        return touched[0], touched[-1]

    (first_start, first_end), (second_start, second_end) = span(first), span(second)
    return max(0, second_start - first_end - 1, first_start - second_end - 1)


def _order_ended(clause: str) -> bool:
    """The clause tells the person to end a standing order it names (policy): an end word at most
    :data:`_ORDER_REACH` words from it, and nearer to it than to any word of the debit."""
    words = list(_WORD.finditer(clause))
    orders, debits = list(_STANDING_ORDER.finditer(clause)), list(_ORDER_DEBIT.finditer(clause))
    ends = list(_ORDER_ENDED.finditer(clause))
    if not _ORDER_SET_TO.search(clause):
        ends += _ORDER_SET_OFF.finditer(clause)
    for end in ends:
        to_order = min((_words_between(words, end, order) for order in orders), default=None)
        to_debit = min((_words_between(words, end, debit) for debit in debits), default=None)
        if to_order is not None and to_order <= _ORDER_REACH and (to_debit is None or to_order < to_debit):
            return True
    return False


def asks_for_transfer(action: str | None) -> bool:
    """A to-do's ``action`` asks the person to transfer the money: it names a transfer its clause doesn't wave off
    ("no separate transfer is needed"), or a standing order they set up or change — not one its clause tells
    them to end (policy)."""
    return any(
        any(_TRANSFER_WORDS.search(part) and not _transfer_waved_off(part) for part in _DASH.split(clause))
        or (_STANDING_ORDER.search(clause) and not _order_ended(clause))
        for clause in _clauses(action or "")
    )


def _transfer_waved_off(clause: str) -> bool:
    return bool(_TRANSFER_WAVED_OFF.search(clause)) and not _ONLY_THEN.search(clause)


def is_direct_debit(item: Item | ExtractedItem) -> bool:
    """The sender collects this payment itself (SEPA direct debit): nothing to transfer (policy)."""
    parts = [part for part in (item.title, item.action, _description(item)) if part]
    return (
        any(DEBIT_WORDS.search(part) for part in parts)
        and not any(debit_failed(part) for part in parts)
        and not asks_for_transfer(item.action)
    )


def is_collected_or_incoming(item: Item | ExtractedItem) -> bool:
    """A payment the person doesn't make: a direct debit the sender collects, or money coming in."""
    return item.kind == "payment" and (item.direction == "in" or is_direct_debit(item))


#: Paid in person — at the appointment, the service desk or a machine, by card or in cash (as
#: ``ON_SITE`` in ``web/src/features/document/item-meta.ts``).
_ON_SITE_WORDS = re.compile(
    r"\bon[ -]site\b|\bat the appointment\b|\bat the (?:service )?(?:desk|counter)\b|\bpayment machine\b"
    r"|\bgirocard\b|\bEC[ -]card\b|\bcash\b|\bvor Ort\b|\bin bar\b|\bbar (?:be)?zahlen\b|\bEC-Karte\b"
    r"|\bam (?:Kassen|Zahl)automaten\b|\ban der Kasse\b",
    re.I,
)


def pays_on_site(item: Item | ExtractedItem) -> bool:
    """A payment made in person (card or cash at the appointment, the desk, a machine), not by bank
    transfer: its "send by" — a transfer's day (§ 675s BGB) — means nothing, the due day is the day. A
    to-do as read (``ExtractedItem``) is judged by the same words, so its dates are computed without a
    send-by day (``RuleContext.in_person``)."""
    if item.kind != "payment" or item.direction == "in" or is_direct_debit(item):
        return False
    how = " ".join(part for part in (item.action, _description(item)) if part)
    return bool(_ON_SITE_WORDS.search(how)) and not asks_for_transfer(item.action)


def debit_in_sentence(sentence: str) -> bool:
    """``sentence`` (a letter's words) says the sender collects the money by direct debit (policy): a
    debit named in a clause that doesn't say it failed, and no transfer asked for."""
    if any(
        _TRANSFER_WORDS.search(clause) and not _NO_TRANSFER.search(clause) for clause in _clauses(sentence)
    ):
        return False
    starts = [0] + [end.end() for end in _CLAUSE_END.finditer(sentence)]
    ends = [end.start() for end in _CLAUSE_END.finditer(sentence)] + [len(sentence)]
    spans = list(zip(starts, ends, strict=True))

    def clause_at(position: int) -> str:
        start, end = next(span for span in reversed(spans) if span[0] <= position)
        return sentence[start:end]

    named = [
        clause_at(match.start())
        for pattern in (DEBIT_WORDS, _SENTENCE_DEBIT)
        for match in pattern.finditer(sentence)
    ]
    named += [
        sentence[start:end]
        for start, end in spans
        if _COLLECT.search(sentence[start:end]) and _ACCOUNT_OR_MONEY.search(sentence[start:end])
    ]
    return any(not _clause_failed(clause) for clause in named)


def payment_reference(reference: str) -> str:
    """``reference`` without leading label words ("Kassenzeichen: 5126 0184 5122" → "5126 0184 5122");
    unchanged when no digit would be left."""
    value = reference.strip()
    while match := _REFERENCE_LABEL.match(value):
        rest = value[match.end() :].strip()
        if not any(char.isdigit() for char in rest):
            break
        value = rest
    return value
