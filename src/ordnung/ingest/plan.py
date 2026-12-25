"""From a validated extraction to ledger rows: verify, compute, plan (SPEC § 8 stages 5–7, § 21).

* :func:`verify_extraction` grounds every quote on the page texts (text layer → ``verified``,
  AI transcript → ``model_read``, not found → ``unverified``) and checks each item's DateSpec and
  amount against its quote (:func:`~ordnung.ingest.verify.spec_consistency`); a recurring to-do's due
  day its quote doesn't name is grounded on the letter's sentence that states it (:func:`day_evidence`).
  With ``check_reading`` it also checks the reading itself against the letter's visible text, and files
  the one to-do an incomplete reading gets (:mod:`ordnung.ingest.gaps`).
* :func:`compute_item` runs the rules engine and lowers the confidence per the § 21 rubric using
  the grounding and consistency results, listing the reasons in the receipt's warnings.
* :func:`write_plan` upserts items by ``slot_key`` (never touching rows the person edited), deletes
  stale extracted items, files the deadlines the law adds to high-stakes letters
  (:func:`sync_rule_items`) and writes the document's facts, status and activity entry. Reading a letter
  again keeps what the person did: letter facts they corrected (:func:`corrections`) and to-dos they
  acted on (paid, snoozed, dismissed …) or that repeat, which move to the new reading's slot when it
  quotes their sentence differently; a recurring to-do never moves back on its schedule
  (:mod:`ordnung.recurrence`, point 6).

Verifying and planning describe what they decided on the ``trace`` span they are given (a step per
quote and per to-do, :mod:`ordnung.trace.facts`); without one they record nothing.
"""

from __future__ import annotations

import calendar
import hashlib
import re
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from types import MappingProxyType
from typing import Any, Literal, NamedTuple

from ordnung.clock import now_iso
from ordnung.db.store import Store
from ordnung.ingest.conflicts import (
    CONFLICTING_DATES,
    Rival,
    Statements,
    find_rivals,
    law_rivals,
    rival_due,
    rival_statements,
    settle,
    settle_law,
)
from ordnung.ingest.day_definitions import day_definitions
from ordnung.ingest.gaps import (
    CHECK_SLOT,
    DEADLINE_REACH,
    DEADLINE_SLOT,
    LETTER_DATE_SPAN,
    NOTICE_REACH,
    Check,
    RemedyNotice,
    check_item,
    check_reasons,
    dates_the_objection,
    deadline_items,
    deadline_slots,
    deadline_warning,
    envelope_start,
    formally_served,
    gap_warning,
    is_check_slot,
    notice_rival,
    remedy_notices,
    square_gap_warnings,
    start_variants,
)
from ordnung.ingest.gaps import needs_check as needs_check
from ordnung.ingest.link import LinkResult
from ordnung.ingest.normalize import normalise_with_map
from ordnung.ingest.second_date import compare, differs
from ordnung.ingest.stated_days import (
    addressed_abroad,
    delivery_word_days,
    matter_begun_days,
    posting_word_days,
    printed_days,
    stated_delivery_days,
    stated_posting_days,
    states_third_day,
)
from ordnung.ingest.verify import (
    AMOUNT_NOT_IN_QUOTE,
    DATE_NOT_IN_QUOTE,
    DATE_WITHOUT_YEAR,
    DAY_OF_MONTH_NOT_IN_QUOTE,
    END_DAY_NOT_IN_QUOTE,
    UNIT_PHRASES,
    WORKING_DAY_NOT_IN_QUOTE,
    DateMention,
    DueDay,
    PageInput,
    _iso_date,
    anchor_written_for,
    check_quote,
    counted_back,
    day_of_month_consistency,
    direction_reasons,
    grade_reading,
    ground_evidence,
    locate_quote,
    on_month_end,
    parse_amounts,
    parse_dates,
    payment_day_sentence,
    quote_unit,
    spec_consistency,
    working_day_consistency,
    wrongly_passed,
)
from ordnung.ingest.weekdays import (
    WeekdaySlip,
    WrittenDays,
    counts_from_day,
    find_slip,
    moved_start,
    settle_slip,
    settle_start,
    start_slips,
    written_days,
)
from ordnung.models import (
    DOCUMENT_KINDS,
    HIGH_STAKES_KINDS,
    ComputationReceipt,
    Contract,
    DateSpec,
    Document,
    DocumentExtraction,
    DocumentStatus,
    Evidence,
    ExtractedItem,
    Item,
    KeyFact,
    LetterKind,
    Party,
    PaymentDetails,
    Priority,
    Recurrence,
    Remedy,
    SecondDate,
)
from ordnung.payments import is_collected_or_incoming, pays_on_site
from ordnung.recurrence import (
    ROLLING_STATUSES,
    SCHEDULE_FIELDS,
    ItemContext,
    at_occurrence,
    first_scheduled,
    keeps_later_date,
    remembered,
    roll_forward,
    rule_day_of_month,
    rule_working_day,
    same_rule,
    same_schedule,
    settle_rents,
    with_rent_due,
)
from ordnung.rules import RuleContext, compute_due, is_private_sender, scope_for_party_kind
from ordnung.rules.advice import (
    LATE_STATEMENT_WARNING,
    RENT_INCREASE_PAYMENT_WARNING,
    statement_arrival,
    statement_late,
)
from ordnung.rules.deadlines import (
    from_stated_delivery,
    grounded_delivery_day,
    parse_date,
    postal_buffer,
    stated_delivery_day,
)
from ordnung.rules.delivery import decides_other_dues, is_federal_authority, notified_under_ao
from ordnung.rules.explain import fmt_date
from ordnung.rules.postcodes import land_signs
from ordnung.rules.routing import (
    UNSHORTENED,
    DerivedDeadline,
    DutyMatch,
    alternative_notice,
    announced_end,
    change_of_terms,
    derived_deadlines,
    duty_match,
    fixed_term_end,
    heir_by_will,
    is_court,
    is_labour_court,
    is_social_court,
    letter_kind,
    names_statement,
    notice_without_period,
    objection_dated,
    objection_excluded,
    probate_heir,
    termination_end,
)
from ordnung.secretary.scam import iban_from_page, iban_valid, invalid_iban_message, normalize_iban
from ordnung.trace import facts
from ordnung.trace.spans import NO_SPAN, Span

DueDateSource = Literal["computed", "fixed", "manual", "none"]

_KIND_NOUNS: dict[str, tuple[str, str]] = {
    "deadline": ("deadline", "deadlines"),
    "payment": ("payment", "payments"),
    "appointment": ("appointment", "appointments"),
    "task": ("task", "tasks"),
    "expiry": ("expiry date", "expiry dates"),
    "reminder": ("reminder", "reminders"),
    "milestone": ("milestone", "milestones"),
}


# --------------------------------------------------------------------------------------------------
# Verify
# --------------------------------------------------------------------------------------------------


def slot_key(kind: str, quote: str) -> str:
    """Stable identity of an item within its document: ``sha1(kind|normalised quote)``."""
    normalised, _ = normalise_with_map(quote)
    return hashlib.sha1(f"{kind}|{normalised}".encode(), usedforsecurity=False).hexdigest()


def slot_keys(items: Sequence[ExtractedItem]) -> list[str]:
    """Slot keys for a document's items; repeats of the same kind and quote get ``#2``, ``#3`` …"""
    seen: Counter[str] = Counter()
    keys = []
    for item in items:
        key = slot_key(item.kind, item.quote)
        seen[key] += 1
        keys.append(key if seen[key] == 1 else f"{key}#{seen[key]}")
    return keys


@dataclass(frozen=True)
class VerifiedItem:
    """An extracted item with its evidence and the problems found between its values and quote, and the
    sentence elsewhere in the letter that states its recurrence's due day when its quote doesn't
    (:func:`day_evidence`). ``rivals``: the letter's other statements that date the same obligation
    (:func:`~ordnung.ingest.conflicts.find_rivals`), for :func:`compute_item` to settle. ``notice``: for a to-do
    that dates the objection, the period the letter's own remedy notice gives
    (:func:`~ordnung.ingest.gaps.notice_rival`), a rival only when it ends weeks earlier. ``slip``: the weekday the
    letter writes beside the to-do's date, when the calendar says otherwise
    (:func:`~ordnung.ingest.weekdays.find_slip`), settled there too. ``start_slips``: the days the letter writes with a
    weekday that is not theirs (:func:`~ordnung.ingest.weekdays.start_slips`), one of which its period may count
    from."""

    item: ExtractedItem
    evidence: Evidence
    reasons: tuple[str, ...]
    slot_key: str
    rivals: tuple[Rival, ...] = ()
    day_evidence: Evidence | None = None
    notice: Rival | None = None
    slip: WeekdaySlip | None = None
    start_slips: tuple[WeekdaySlip, ...] = ()

    @property
    def all_evidence(self) -> list[Evidence]:
        """The to-do's evidence: its own sentence, then the one stating its due day (if any)."""
        return [self.evidence] if self.day_evidence is None else [self.evidence, self.day_evidence]

    @property
    def dated(self) -> bool:
        """Whether the item describes a date: fixed or relative, or the working day or day of the month its
        recurrence dates each month by (:func:`~ordnung.recurrence.rule_working_day`,
        :func:`~ordnung.recurrence.rule_day_of_month`, points 8 and 10)."""
        rule = self.item.recurrence
        return (
            self.item.date.type != "none"
            or rule_working_day(rule) is not None
            or rule_day_of_month(rule) is not None
        )

    @property
    def needs_check(self) -> bool:
        """A dated item whose quote was not found or does not state its values ("Please check") — and the
        to-do code files for an incomplete reading, dated or not (:data:`~ordnung.ingest.gaps.CHECK_SLOT`)."""
        dated = self.dated or self.slot_key == CHECK_SLOT
        return dated and (self.evidence.grounding == "unverified" or bool(self.reasons))


@dataclass
class Verification:
    """Grounding results for everything a document's extraction quotes."""

    items: list[VerifiedItem]
    key_facts: list[KeyFact]
    contract_evidence: list[Evidence]
    change_evidence: Evidence | None = None
    remedy_evidence: Evidence | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def needs_review(self) -> bool:
        """Whether the document must be shown as "Please check"."""
        return any(verified.needs_check for verified in self.items)


def _page_text(page: PageInput) -> str:
    if isinstance(page, tuple):
        return page[1]
    return page.text


def _stated_in_document(
    item: ExtractedItem, reason: str, pages: Sequence[PageInput], letter_date: date | None = None
) -> bool:
    """Whether a value missing from the item's own sentence is written elsewhere in the letter
    (e.g. the invoice total two lines above "payable within 14 days", a monthly debit's day in the letter's
    payment terms: :func:`day_evidence`, the day a period counts from: :func:`_anchor_written`), or is an
    occurrence of a schedule rather than a single stated date:
    of one its quote dates (:func:`_on_schedule`: "fällig am 15.11.2026" every 3 months is 15.02.2027, never
    15.12.2026), or any one when the quote dates none ("Abbuchung zum Monatsanfang": the month is the reading's,
    its day is checked as the recurrence's day of the month)."""
    if reason == DATE_NOT_IN_QUOTE and item.date.type == "relative":
        return _anchor_written(item, pages, letter_date)
    if reason in (WORKING_DAY_NOT_IN_QUOTE, DAY_OF_MONTH_NOT_IN_QUOTE):
        return day_evidence("", item, pages) is not None
    if reason == AMOUNT_NOT_IN_QUOTE and item.amount is not None:
        return any(
            abs(value - item.amount) < 0.005 for page in pages for value in parse_amounts(_page_text(page))
        )
    if reason in (DATE_NOT_IN_QUOTE, DATE_WITHOUT_YEAR) and item.date.type == "fixed":
        target = _iso_date(item.date.date)
        if target is None:
            return False
        rule = item.recurrence
        quoted = [mention for mention in parse_dates(item.quote) if not mention.ambiguous]
        if rule is not None and not quoted:
            return True  # "Abbuchung zum Monatsanfang": any occurrence, the day is checked on its own
        if rule is not None and any(_on_schedule(target, mention, rule) for mention in quoted):
            return True  # "fällig am 15.11.2026" every 3 months: 15.02.2027 is its next occurrence
        for page in pages:
            for mention in parse_dates(_page_text(page)):
                if mention.as_date() == target:
                    return True
    return False


_ELLIPSIS = re.compile(r"\s*(?:\.\.\.|…)\s*")


def _anchor_written(item: ExtractedItem, pages: Sequence[PageInput], letter_date: date | None) -> bool:
    """Whether the day a relative reading counts from (its ``explicit_date`` anchor), which its sentence doesn't
    write, is the day the letter writes for the event the item's words count from
    (:func:`~ordnung.ingest.verify.anchor_written_for`): "senden Sie es innerhalb von sieben Werktagen nach dem
    Briefdatum zurück" from the letter's date (``letter_date``, as read, when the letter writes it), "läuft die Frist
    ab dem Tag der Sofalieferung" from "mit der heutigen Lieferung am 17.12.2026" two paragraphs up. The item's
    words are its quote and the parts of its spec's words the letter writes (a reading's paraphrase names no
    event)."""
    anchor = _iso_date(item.date.anchor_date) if item.date.anchor == "explicit_date" else None
    if anchor is None:
        return False
    written = [
        piece for piece in _ELLIPSIS.split(item.date.text) if piece.strip() and locate_quote(piece, pages)
    ]
    texts = [_page_text(page) for page in pages]
    return anchor_written_for([item.quote, *written], anchor, texts, letter_date)


def _on_schedule(target: date, anchor: DateMention, rule: Recurrence) -> bool:
    """Whether ``target`` is an occurrence of ``rule``'s schedule from ``anchor``, a date the item's quote writes:
    a whole number of the rule's intervals on from it — a date without a year by its month, in any year — and
    on its day (or both on the last day of their months); on the rule's own day of the month, on or after the
    anchor (:mod:`ordnung.recurrence`, point 10); on any day of its month for a working day, which dates it
    there (point 8)."""
    if rule.unit in ("days", "weeks"):
        found = anchor.as_date()
        step = max(1, rule.interval) * (7 if rule.unit == "weeks" else 1)
        return found is not None and target >= found and (target - found).days % step == 0
    months = max(1, rule.interval) * (12 if rule.unit == "years" else 1)
    apart = target.month - anchor.month
    if anchor.year is not None:
        apart += (target.year - anchor.year) * 12
    if apart < 0 or apart % months:
        return False
    last = calendar.monthrange(target.year, target.month)[1]
    found = anchor.as_date()
    if rule.working_day is not None:
        return True
    if rule.day_of_month is not None:
        return target.day == min(rule.day_of_month, last) and (found is None or target >= found)
    return target.day == anchor.day or (target.day == last and on_month_end(anchor))


def first_date_written(item: ExtractedItem, pages: Sequence[PageInput]) -> date | None:
    """The reading's first date when its letter writes it: its fixed DateSpec's date, written with its year in
    the item's quote or on one of the letter's pages — the date the middle of each quarter it states must be
    (:func:`~ordnung.ingest.verify.mid_quarter_named`). ``None`` for a relative or undated reading, or a date
    the letter doesn't write (a month or two off its own due date: 15.12.2026 for a fee due 15.11.2026)."""
    first = _iso_date(item.date.date) if item.date.type == "fixed" else None
    if first is None:
        return None
    texts = [item.quote, *(_page_text(page) for page in pages)]
    written = any(
        not mention.ambiguous and mention.as_date() == first
        for text in texts
        for mention in parse_dates(text)
    )
    return first if written else None


def _due_day(item: ExtractedItem, first: date | None) -> DueDay | None:
    """The due day of the item's recurrence that its quote doesn't name: its working day, else the day of the
    month it dates each month by (``None`` when the quote names it, or there is none); ``first``: its first
    date as the letter writes it (:func:`first_date_written`)."""
    rule = item.recurrence
    working_day = rule.working_day if rule is not None else None
    if working_day_consistency(item.quote, working_day):
        return ("working_day", working_day) if working_day is not None else None
    day = rule_day_of_month(rule)
    if day_of_month_consistency(item.quote, day, rule, first):
        return ("day_of_month", day) if day is not None else None
    return None


def day_evidence(doc_id: str, item: ExtractedItem, pages: Sequence[PageInput]) -> Evidence | None:
    """Evidence for a recurring to-do's due day (working day or day of the month) its quote doesn't name: the
    letter's one sentence that states it as the day the payment is due
    (:func:`~ordnung.ingest.verify.payment_day_sentence`: "Zahlungsweise SEPA-Lastschrift, Abbuchung zum
    Monatsanfang" for "every month on the 1st"), grounded like any quote (``verified`` with boxes on a text
    page, ``model_read`` on a transcript). ``None`` when the quote names the day, the letter states no such
    day, another one or two different ones, or the sentence isn't found on the pages — the day then stays
    unconfirmed (``WORKING_DAY_NOT_IN_QUOTE`` / ``DAY_OF_MONTH_NOT_IN_QUOTE``)."""
    first = first_date_written(item, pages)
    due = _due_day(item, first)
    if due is None:
        return None
    texts = [_page_text(page) for page in pages]
    sentence = payment_day_sentence(texts, due, item.quote, item.recurrence, first)
    if sentence is None:
        return None
    evidence = ground_evidence(doc_id, sentence, pages)
    return None if evidence.grounding == "unverified" else evidence


def consistency_reasons(
    item: ExtractedItem, pages: Sequence[PageInput], *, letter_date: date | None = None
) -> tuple[str, ...]:
    """Why the item's quote doesn't state its DateSpec, amount, working day or day of the month — a date or
    amount written elsewhere in the letter excepted (the same grading when a letter is read and when its
    dates are recomputed), and the day a period counts from when the letter writes it for the event the item's
    words count from (:func:`_anchor_written`; ``letter_date``: the letter's own date, for "nach dem Briefdatum").

    A working day (``recurrence.working_day``) counts only when the quote names that ordinal
    (:func:`~ordnung.ingest.verify.working_day_consistency`); otherwise the reason is
    ``WORKING_DAY_NOT_IN_QUOTE``, and as with every reason the item's evidence is not
    ``value_consistent`` (the to-do is "Please check" and never shown as confirmed by the letter) and
    its receipt is one confidence level lower, with the reason's note (:func:`~ordnung.ingest.verify.
    grade_reading`), for every occurrence of its schedule (:func:`~ordnung.ingest.verify.regrade`). The
    working day still dates the to-do (:mod:`ordnung.recurrence`, point 8). A day of the month that dates it
    (``recurrence.day_of_month`` without a working day, point 10) is graded the same way
    (:func:`~ordnung.ingest.verify.day_of_month_consistency`, ``DAY_OF_MONTH_NOT_IN_QUOTE``) — named in words
    ("zur Monatsmitte" is the 15th), by dates that state it as the recurrence's schedule ("fällig jeweils am
    10.03., 10.06., 10.09. und 10.12.", "31.03., 30.06., 30.09. und 31.12." the last day, never a single start
    date: :func:`~ordnung.ingest.verify.schedule_days_named`), or as the middle of each quarter for a reading
    every three months whose fixed date is that middle and written in the letter ("in der Mitte eines
    Dreimonatszeitraums", the 15th: :func:`~ordnung.ingest.verify.mid_quarter_named`,
    :func:`first_date_written`). Either day counts as stated, too, when the letter's one sentence about when
    the payment is due states it (:func:`day_evidence`, which the to-do gets as its evidence).

    A relative period runs the way its words say (:func:`~ordnung.ingest.verify.direction_reasons`): one read
    forward that they count back from the date it names ("spätestens zwei Wochen vor Kursbeginn am 14.01.2027") is
    counted back (:func:`compute_item`) and ``PERIOD_COUNTED_BACK``, one level lower; one whose words leave the
    direction open is ``PERIOD_DIRECTION_UNCLEAR``, ``low``. The day of the month a period ends on
    (``DateSpec.day_of_month``, "bis zum Ende des Folgemonats") must be named by the quote, else
    ``END_DAY_NOT_IN_QUOTE`` (and the date is never later than without it: :func:`compute_item`)."""
    found: list[str] = []
    if item.date.type != "none" or item.amount is not None:
        found = spec_consistency(item.quote, item.date, item.amount)[1]
    found += direction_reasons(item.quote, item.date)
    working_day = item.recurrence.working_day if item.recurrence is not None else None
    found += working_day_consistency(item.quote, working_day)
    found += day_of_month_consistency(
        item.quote, rule_day_of_month(item.recurrence), item.recurrence, first_date_written(item, pages)
    )
    return tuple(reason for reason in found if not _stated_in_document(item, reason, pages, letter_date))


@dataclass(frozen=True)
class LetterScan:
    """What every to-do of a letter is held against, read from its whole text once (:func:`letter_scan`): the
    statements that may date its obligation too, the dates it writes with their weekdays, and those with another
    day's weekday."""

    statements: Statements
    days: WrittenDays
    starts: tuple[WeekdaySlip, ...]


def letter_scan(pages: Sequence[PageInput]) -> LetterScan:
    """The :class:`LetterScan` of a letter's pages."""
    days = written_days(pages)
    return LetterScan(rival_statements(pages), days, start_slips(days))


def _verify_item(
    doc_id: str,
    item: ExtractedItem,
    key: str,
    pages: Sequence[PageInput],
    *,
    others: Sequence[ExtractedItem],
    index: int,
    trace: Span,
    letter_date: date | None = None,
    scan: LetterScan | None = None,
) -> VerifiedItem:
    scan = letter_scan(pages) if scan is None else scan
    with trace.span("verify", "Quote", key=f"item:{key}") as step:
        evidence, check = check_quote(doc_id, item.quote, pages)
        reasons = consistency_reasons(item, pages, letter_date=letter_date)
        if is_check_slot(key):  # Ordnung's own to-do: graded as such (ordnung.ingest.gaps.check_reasons)
            reasons = check_reasons(reasons, key)
        evidence = evidence.model_copy(update={"value_consistent": not reasons})
        day = day_evidence(doc_id, item, pages)
        step.set(**facts.quote("item", evidence, check, index=index, reasons=reasons, slot_key=key))
    rivals = find_rivals(item, others, pages, scan.statements)
    return VerifiedItem(
        item=item,
        evidence=evidence,
        reasons=reasons,
        slot_key=key,
        rivals=rivals,
        day_evidence=day,
        slip=find_slip(item, pages, scan.days),
        start_slips=scan.starts,
    )


def _grounded(
    doc_id: str,
    quote: str,
    pages: Sequence[PageInput],
    *,
    target: facts.QuoteTarget,
    index: int,
    trace: Span,
) -> Evidence:
    with trace.span("verify", "Quote", key=f"{target}:{index}") as step:
        evidence, check = check_quote(doc_id, quote, pages)
        step.set(**facts.quote(target, evidence, check, index=index))
    return evidence


def _optional_evidence(
    doc_id: str, quote: str | None, pages: Sequence[PageInput], *, target: facts.QuoteTarget, trace: Span
) -> Evidence | None:
    if not quote or not quote.strip():
        return None
    return _grounded(doc_id, quote, pages, target=target, index=0, trace=trace)


def verify_extraction(
    doc_id: str,
    extraction: DocumentExtraction,
    pages: Sequence[PageInput],
    *,
    trace: Span = NO_SPAN,
    check_reading: bool = False,
    injected: bool = False,
    today: date | None = None,
    cross_check: Check | None = None,
) -> Verification:
    """Ground every quote of ``extraction`` on ``pages`` and collect "please check" warnings.

    With ``check_reading`` (the pipeline and the benchmark's Ordnung condition) the reading itself is checked
    against the letter's visible text: an implausibly empty one, or one that leaves out the objection deadline
    the letter's remedy notice states, gets one more to-do in slot :data:`~ordnung.ingest.gaps.CHECK_SLOT`
    (:func:`~ordnung.ingest.gaps.check_item`, graded ``READING_INCOMPLETE``: ``low`` and "Please check") and a
    warning that says why — and, for a court action the reading's remedy doesn't name, the "get advice"
    warning a Klage gets (:func:`remedy_warnings`). ``injected``: the letter carries text addressed to an AI
    (the to-do's action then says where to send the objection); ``today``: the day the letter arrived or is
    read (a start resting on one date long before it is none: :func:`~ordnung.ingest.gaps.check_item`).
    ``cross_check``: the check's "Read this letter yourself" for a first reading that a completeness re-ask's
    answer (``extraction``) replaced (:func:`ordnung.ingest.extract.cross_check`, ADR 0016) — filed in the same
    slot, graded the same, when the check files nothing for this reading; the re-ask's own warning says why.

    ``trace`` gets a ``verify`` step with one step per quote (:func:`ordnung.trace.facts.quote`); a reading
    found incomplete adds what was wrong and which to-do it got (:func:`ordnung.trace.facts.reading_check`).
    """
    letter_date = _iso_date(extraction.document_date)
    scan = letter_scan(pages)
    with trace.span("verify", "Check quotes", key="quotes", stage="verify") as step:
        items = [
            _verify_item(
                doc_id,
                item,
                key,
                pages,
                others=extraction.items,
                index=index,
                trace=step,
                letter_date=letter_date,
                scan=scan,
            )
            for index, (item, key) in enumerate(
                zip(extraction.items, slot_keys(extraction.items), strict=True)
            )
        ]
        verification = Verification(
            items=items,
            key_facts=[
                KeyFact(
                    label=fact.label,
                    value=fact.value,
                    evidence=_grounded(doc_id, fact.quote, pages, target="key_fact", index=index, trace=step),
                )
                for index, fact in enumerate(extraction.key_facts)
            ],
            contract_evidence=[
                _grounded(doc_id, quote, pages, target="contract", index=index, trace=step)
                for index, quote in enumerate(extraction.contract.quotes if extraction.contract else [])
            ],
            change_evidence=_optional_evidence(
                doc_id,
                extraction.change.quote if extraction.change else None,
                pages,
                target="change",
                trace=step,
            ),
            remedy_evidence=_optional_evidence(
                doc_id,
                extraction.remedy.quote if extraction.remedy else None,
                pages,
                target="remedy",
                trace=step,
            ),
        )
        if check_reading:
            items[:] = with_notice(items, extraction, pages)
        found = check_item(extraction, pages, injected=injected, today=today) if check_reading else None
        # the fixed dates the letter sets for the person that the reading left out (pay by, send by): one to-do each
        dropped = deadline_items(extraction, pages, today=today) if check_reading else []
        for key, item in zip(deadline_slots(dropped), dropped, strict=True):
            items.append(
                _verify_item(
                    doc_id,
                    item,
                    key,
                    pages,
                    others=extraction.items,
                    index=len(items),
                    trace=step,
                    letter_date=letter_date,
                    scan=scan,
                )
            )
        filed = found or (cross_check if check_reading else None)
        if filed is not None:
            items.append(
                _verify_item(
                    doc_id,
                    filed.item,
                    CHECK_SLOT,
                    pages,
                    others=extraction.items,
                    index=len(items),
                    trace=step,
                    letter_date=letter_date,
                    scan=scan,
                )
            )
        if found is not None:
            step.set(**facts.reading_check(found.gap, found.kind))
        verification.warnings = _verification_warnings(verification)
        if dropped:
            verification.warnings.append(deadline_warning(len(dropped)))
        if found is not None:
            verification.warnings.append(gap_warning(found.gap, found.kind, found.remedy))
            if found.remedy == "klage" and (extraction.remedy is None or extraction.remedy.type != "klage"):
                verification.warnings += remedy_warnings(Remedy(type="klage"))
        grounded = [
            # the placeholder "Read this letter yourself" quotes nothing: it is no quote looked for
            *(
                evidence
                for verified in items
                for evidence in verified.all_evidence
                if verified.slot_key != CHECK_SLOT or verified.item.quote
            ),
            *(fact.evidence for fact in verification.key_facts if fact.evidence is not None),
            *verification.contract_evidence,
            *(e for e in (verification.change_evidence, verification.remedy_evidence) if e is not None),
        ]
        step.set(
            **facts.verification(
                [evidence.grounding for evidence in grounded],
                sum(verified.needs_check for verified in items),
            )
        )
    return verification


def with_notice(
    items: Sequence[VerifiedItem],
    extraction: DocumentExtraction | None,
    pages: Sequence[PageInput],
    notices: Sequence[RemedyNotice] | None = None,
) -> list[VerifiedItem]:
    """The reading's to-dos, each one that dates the objection with the period the letter's own notice gives
    beside it (:attr:`VerifiedItem.notice`, :func:`~ordnung.ingest.gaps.notice_rival`) — never the to-do
    Ordnung files itself. One the person confirmed keeps it too: the date they confirmed was the earlier one,
    and a recompute never moves it later. ``notices``: the letter's remedy notices, when already found
    (:func:`~ordnung.ingest.gaps.remedy_notices`)."""
    if extraction is None:
        return list(items)
    notices = remedy_notices(pages) if notices is None else notices
    # every to-do that dates the objection, also one a letter rule counts back from a tenancy's end (the
    # rival only ever lowers its date)
    dating = [
        not is_check_slot(verified.slot_key) and dates_the_objection(verified.item, notices)
        for verified in items
    ]
    rival = notice_rival(extraction, pages, notices) if any(dating) else None
    if rival is None:
        return list(items)
    return [
        replace(verified, notice=rival) if date else verified
        for verified, date in zip(items, dating, strict=True)
    ]


def _verification_warnings(verification: Verification) -> list[str]:
    warnings = []
    # the to-do an incomplete reading gets has a warning of its own (ordnung.ingest.gaps.gap_warning)
    unchecked = sum(
        verified.needs_check for verified in verification.items if not is_check_slot(verified.slot_key)
    )
    if unchecked:
        dates = "1 date" if unchecked == 1 else f"{unchecked} dates"
        # no "Please check:" before it: the letter's page shows it under that heading
        warnings.append(f"{dates.capitalize()} could not be confirmed against the letter's text.")
    if verification.remedy_evidence and verification.remedy_evidence.grounding == "unverified":
        warnings.append(
            "We couldn't find the instructions on how to object (Rechtsbehelfsbelehrung) in the letter — please check them."
        )
    if verification.change_evidence and verification.change_evidence.grounding == "unverified":
        warnings.append("We couldn't find the announced change in the letter — please check it.")
    return warnings


# --------------------------------------------------------------------------------------------------
# Compute
# --------------------------------------------------------------------------------------------------


def remedy_text(remedy: Remedy | None) -> str:
    """The remedy notice's words (quote, addressee, period, form) for the delivery-scope check."""
    if remedy is None:
        return ""
    parts = (remedy.quote, remedy.addressee, remedy.period_text, remedy.form_text)
    return " ".join(part for part in parts if part)


def letter_under_ao(extraction: DocumentExtraction, pages: Sequence[PageInput]) -> bool | None:
    """Whether the letter's own words, or the law the reading names for an objection's period, put its notification
    under the AO (:func:`ordnung.rules.delivery.notified_under_ao`). ``False`` when they don't and the letter decides a
    fee or another local tax (:func:`ordnung.rules.delivery.decides_other_dues`): then a Grundsteuer its remedy notice
    names doesn't either. ``None`` when its words leave that open."""
    text = "\n".join(_page_text(page) for page in pages)
    bases = [
        item.date.legal_basis
        for item in extraction.items
        if item.date.nature == "objection" and item.date.legal_basis
    ]
    if notified_under_ao(text, bases, remedy_text=remedy_text(extraction.remedy)):
        return True
    return False if decides_other_dues(text) else None


def end_date_grounding(
    extraction: DocumentExtraction, pages: Sequence[PageInput], letter: str | None = None
) -> Literal["quote", "letter", "none"]:
    """Where the end a termination announces (:func:`~ordnung.rules.routing.termination_end`, read by the
    model) is written, as items' dates are checked (SPEC § 21): in the termination's own sentence, found
    on the page (``quote``); only elsewhere in the letter (``letter``); or nowhere in it (``none``: the
    model may have misread it, or worked it out from "gesetzliche Kündigungsfrist"). The termination's sentence is
    the change's quote, or — for a reading that leaves ``change`` empty — the contract or key-fact quote the end is
    read from (``letter``: the kind the letter is filed as, :func:`~ordnung.rules.routing.stated_end`). An end that
    is the day before a change's effective date (:func:`~ordnung.rules.routing.change_end`) is written where that
    date is. A reading without an end has nothing to ground (``quote``)."""
    end = termination_end(extraction, letter)
    if end is None:
        return "quote"

    def writes_end(text: str) -> bool:
        return any(mention.as_date() in end.written for mention in parse_dates(text))

    if writes_end(end.quote) and ground_evidence("", end.quote, pages).grounding != "unverified":
        return "quote"
    return "letter" if any(writes_end(_page_text(page)) for page in pages) else "none"


def termination_evidence(
    extraction: DocumentExtraction, verification: Verification, letter: str | None = None
) -> Evidence | None:
    """The evidence of the sentence the end a termination announces is read from
    (:func:`~ordnung.rules.routing.termination_end`): the change's quote, or the contract or key-fact quote of an
    end the reading left out of ``change`` — as the letter was checked (``verification``). A to-do that counts from
    an end the letter doesn't write shows it (:func:`sync_rule_items`)."""
    end = termination_end(extraction, letter)
    if end is None:
        return verification.change_evidence
    found = [
        verification.change_evidence,
        *verification.contract_evidence,
        *(fact.evidence for fact in verification.key_facts),
    ]
    return next(
        (evidence for evidence in found if evidence is not None and evidence.quote == end.quote),
        verification.change_evidence,
    )


def sender_land_signs(
    extraction: DocumentExtraction, party: Party | None, pages: Sequence[PageInput] = ()
) -> frozenset[str]:
    """The Länder the letter gives a sign its sender may be in (:func:`ordnung.rules.postcodes.land_signs`): the
    postcode in the reading's sender address (else the sender's stored one), the sender's name, e-mail and web
    address, and the postcodes and words in the letter's visible ``pages``. Never the sender's Land, which only the
    person sets (ADR 0019): only a reason to keep the earlier 3rd day for an authority whose Land isn't known
    (``RuleContext.sender_land_signs``)."""
    sender = extraction.sender
    return land_signs(
        (sender.address if sender else None) or (party.address if party else None),
        name=party.name if party else (sender.name if sender else None),
        email=(sender.email if sender else None) or (party.email if party else None),
        website=(sender.website if sender else None) or (party.website if party else None),
        visible_text="\n".join(_page_text(page) for page in pages),
    )


def rule_context(
    party: Party | None,
    document: Document,
    extraction: DocumentExtraction,
    today: date,
    *,
    recipient_region: str | None = None,
    country: str = "DE",
    filed_as: str | None = None,
    pages: Sequence[PageInput] = (),
) -> RuleContext:
    """Facts the rules engine needs besides the DateSpec (SPEC § 21).

    The holiday region is the sender's (``Party.region``; unknown → nationwide holidays only, the
    earlier date); ``recipient_region`` is where the person lives (``Profile.known_region``: only a
    Land they chose) and ``country`` their ``Profile.country`` (non-German → ``low`` confidence, as
    for contracts). The delivery scope follows the sender's kind, name and remedy notice (tax office, or
    a tax authority or a notice under the AO → AO, health insurer or social-benefits agency → SGB X,
    other authorities → VwVfG; see :func:`ordnung.rules.scope_for_party_kind`); a federal authority by its
    name counts the federal 4th day whatever its Land (:func:`ordnung.rules.delivery.is_federal_authority`),
    and the Länder the letter gives a sign of (:func:`sender_land_signs`) keep the 3rd day for an authority
    whose Land isn't known where one of them may count it; a sender of a private kind (a company, a landlord, a
    bank, an employer …) whose letter shows no administrative act has no deemed delivery at all
    (:func:`ordnung.rules.is_private_sender`: an Einspruch, Widerspruch or Klage counts only with a
    remedy notice naming an administrative route; for a kind a public body may be filed as, or a period
    whose own words name an administrative act, a late arrival never makes the date later than deemed
    delivery would, :func:`ordnung.rules.deadlines.may_be_public`). A received date on the document was
    entered by the person, so it counts as confirmed. ``filed_as`` is the letter's kind (default: the
    reading's, :func:`letter_kind`), which routes the dates of high-stakes letters; a termination's end
    date comes with it, graded against the letter's ``pages`` (:func:`end_date_grounding`; without pages
    it counts as not written). A court's letter is marked as one (and a labour court's), whatever kind it
    was filed as: its dates never use a delivery fiction and are never ``high``. A lease's payments are
    rent (``RuleContext.rent``, :mod:`ordnung.recurrence` point 8). The posting and delivery days the letter's
    ``pages`` state are found in code (:mod:`ordnung.ingest.stated_days`), and the days they write ground a later
    posting day the reading names (``RuleContext.printed_days``). So are the days the letter itself leaves out of its
    periods in working days (:mod:`ordnung.ingest.day_definitions`).
    """
    sender = extraction.sender
    kind = party.kind if party else (sender.kind if sender else None)
    name = party.name if party else (sender.name if sender else "")
    remedy = extraction.remedy
    remedy_type = remedy.type if remedy else None
    notice = remedy_text(remedy)
    scope = scope_for_party_kind(
        kind,
        name=name or None,
        remedy_type=remedy_type,
        remedy_text=notice,
        under_ao=letter_under_ao(extraction, pages),
    )
    return RuleContext(
        today=today,
        country=country,
        region=party.region if party else None,
        document_date=parse_date(extraction.document_date),
        received_date=parse_date(document.received_date),
        received_confirmed=document.received_date is not None,
        delivery_scope=scope,
        recipient_region=recipient_region,
        private_sender=is_private_sender(kind, scope=scope, remedy_type=remedy_type, remedy_text=notice),
        sender_kind=kind,
        letter_kind=filed_as or letter_kind(extraction),
        end_date=announced_end(extraction, filed_as or letter_kind(extraction)),
        end_date_grounding=end_date_grounding(extraction, pages, filed_as or letter_kind(extraction)),
        ends_on_arrival=(filed_as or letter_kind(extraction)) == "dismissal"
        and notice_without_period(extraction, parse_date(extraction.document_date)) is not None,
        court=is_court(name, kind),
        labour_court=is_labour_court(name, kind),
        social_court=is_social_court(name, kind),
        rent=(filed_as or letter_kind(extraction)) == "rent_lease",
        formal_service=formally_served(pages),
        posting_days=stated_posting_days(pages),
        printed_days=printed_days(pages),
        posting_word_days=posting_word_days(pages),
        delivery_days=stated_delivery_days(pages),
        delivery_word_days=delivery_word_days(pages),
        federal_authority=is_federal_authority(name, scope=scope),
        sender_land_signs=sender_land_signs(extraction, party, pages),
        heir_by_will=heir_by_will(extraction),
        matter_days=matter_begun_days(pages),
        states_third_day=states_third_day(pages),
        sent_abroad=addressed_abroad(pages, name),
        day_definitions=day_definitions(pages),
    )


def document_context(store: Store, document: Document, today: date) -> RuleContext | None:
    """The :func:`rule_context` of a letter that was read: its stored reading with the letter's date
    as stored (the person may have corrected it), its sender and the person's region and country;
    ``None`` for a letter without a reading."""
    extraction = store.get_extraction(document.id)
    if extraction is None:
        return None
    extraction = extraction.model_copy(update={"document_date": document.doc_date})
    party = store.get_party(document.party_id) if document.party_id else None
    profile = store.get_profile()
    return rule_context(
        party,
        document,
        extraction,
        today,
        recipient_region=profile.known_region,
        country=profile.country,
        filed_as=document.kind,
        pages=store.list_pages(document.id),
    )


def item_context(store: Store, item: Item, today: date) -> RuleContext:
    """The context of a to-do's dates: its letter's (:func:`document_context`), else nationwide
    holidays in the person's country (a to-do added by hand) — either way for this to-do
    (:func:`for_item`: one paid in person, collected or coming in gets no send-by day, and one linked
    to a rent contract belongs to a home's tenancy, ``RuleContext.rent``), and a rent that changes an
    earlier one keeps that one's due day (:func:`rent_context`)."""
    return rent_context(store, item, own_context(store, item, today))


def item_contexts() -> ItemContext:
    """:func:`item_context` for one pass over the ledger (a letter read, a to-do changed, a day's tick): each
    to-do's context, and its own without the due day a rent keeps, worked out once — point 9 of
    :mod:`ordnung.recurrence` compares every rent of a contract with the others
    (:func:`~ordnung.recurrence.remembered`)."""
    own = remembered(own_context)

    def context(store: Store, item: Item, today: date) -> RuleContext:
        return with_rent_due(store, item, own(store, item, today), own)

    return remembered(context)


def rent_context(store: Store, item: Item, ctx: RuleContext) -> RuleContext:
    """``ctx``, the context of ``item``'s dates, with the due day it keeps from the rent before it on its
    rent contract (``RuleContext.rent_due``, :mod:`ordnung.recurrence` point 9; unchanged for any other
    to-do)."""
    return with_rent_due(store, item, ctx, own_context)


def own_context(store: Store, item: Item, today: date) -> RuleContext:
    """:func:`item_context` without the due day a rent keeps from the rent before it (what point 9 of
    :mod:`ordnung.recurrence` compares rents in)."""
    document = store.get_document(item.doc_id) if item.doc_id else None
    found = document_context(store, document, today) if document is not None else None
    contract = store.get_contract(item.contract_id) if item.contract_id else None
    if found is not None and document is not None:
        note = rent_increase_note(document.kind, store.get_extraction(document.id))
        return for_item(found, item, note, contract)
    return for_item(RuleContext(today=today, country=store.get_profile().country), item, None, contract)


@dataclass(frozen=True)
class ComputedDate:
    """The rules engine's result for one item. ``conflict``: the letter gives the item another date
    too, or a weekday that does not fit its date or the day it counts from; the earlier one was kept
    (:func:`~ordnung.ingest.conflicts.settle`, :func:`~ordnung.ingest.weekdays.settle_slip`,
    :func:`~ordnung.ingest.weekdays.settle_start`) and the item is "Please check" (:func:`checked_evidence`).
    ``doubted``: so it is when Claude, working the date out on its own, got another one (``second``, as compared:
    :func:`~ordnung.ingest.second_date.compare`)."""

    receipt: ComputationReceipt | None
    due_date: str | None
    send_by: str | None
    source: DueDateSource
    conflict: bool = False
    #: The letter's own notice ended weeks before the reading's objection date and was set beside it
    #: (:attr:`VerifiedItem.notice`).
    notice: bool = False
    second: SecondDate | None = None
    doubted: bool = False


def grade_receipt(receipt: ComputationReceipt, verified: VerifiedItem) -> ComputationReceipt:
    """Apply the § 21 confidence rubric's reading conditions (quote located, quote stating the
    DateSpec: :func:`~ordnung.ingest.verify.grade_reading`) on top of the engine's own grade."""
    return grade_reading(receipt, verified.evidence.grounding, verified.reasons)


#: Words that make a period a time to wait, not one to act in: "frühestens nach Ablauf von drei Monaten", "nicht vor
#: Ablauf von …", "no earlier than …".
_EARLIEST = re.compile(
    r"\bfrüh(?:e)?stens\b|\bnicht\s+(?:vor|früher\s+als)\b|\b(?:at\s+the\s+)?earliest\b"
    r"|\bno[t]?\s+(?:before|earlier\s+than|sooner\s+than)\b",
    re.IGNORECASE,
)
#: … for a remedy of the person's, open from that day on: the action for a decision that is late (§ 75 VwGO), by its
#: name — "Untätigkeit" alone may be the person's own ("Bei weiterer Untätigkeit sperren wir Ihren Anschluss …") …
_LATE_DECISION = re.compile(
    r"untätigkeitsklage|§\s*75\s+(?:(?:abs\.|satz|s\.)\s*\d\s+)*vwgo|failure\s+to\s+(?:act|decide)",
    re.IGNORECASE,
)
#: … or, unless the other side's (:data:`_THEIR_ACT`), any action or application …
_OWN_RIGHT = re.compile(
    r"klage|\bklagen\b|antrag|anträge|beantrag|\baction\b|application|\bapply\b",
    re.IGNORECASE,
)
#: … never what the other side may do from then: "Klage werden wir … erheben", a court payment order, debt collection,
#: cut off, enforce, evict, tow away, end the contract. The person has to act before that day.
_THEIR_ACT = re.compile(
    r"sperr|unterbrech|unterbroch|abschalt|abgeschalt|abstell|abgestell|einstell|eingestell|vollstreck|pfänd|räum|abschlepp"
    r"|kündig|beitreib|verwert|versteiger|entzieh|entzug|ersatzvornahme|zwangs|disconnect|cut\s+off|power\s+cut|suspen[ds]"
    r"|enforc|evict|tow(?:ed|ing)?\b|terminat|seiz|repossess|mahnbescheid|mahnverfahren|inkasso|collection|abschieb|deport"
    r"|\b(?:werden|können|erheben|beantragen|stellen|reichen)\s+wir\b"
    r"|\bwir\s+(?:werden|können|erheben|beantragen|stellen|reichen)\b|\bwe\s+(?:may|will|can|shall)\b",
    re.IGNORECASE,
)


def only_opens(item: ExtractedItem) -> bool:
    """Whether a to-do is a milestone whose period only says from when a right or a remedy of the person's opens
    ("Eine Untätigkeitsklage wäre frühestens nach Ablauf von drei Monaten seit Einlegung zulässig", § 75 S. 2 VwGO):
    its words call it the earliest day (:data:`_EARLIEST`) and name such a remedy (:data:`_LATE_DECISION`,
    :data:`_OWN_RIGHT`). Nothing is due on that day, so it gets none — the engine's date, the earliest plausible end of
    a period to act in, would be too early for it. Only a milestone's: a payment or a declaration keeps its date — and
    so does the day from which the other side may act ("Die Unterbrechung erfolgt frühestens vier Wochen nach …", "Klage
    werden wir frühestens …", :data:`_THEIR_ACT`), or anything else that is only possible from then: the person has
    until then."""
    spec = item.date
    words = " ".join((item.title, spec.text or "", item.quote))
    return (
        item.kind == "milestone"
        and spec.type == "relative"
        and spec.nature == "other"
        and bool(_EARLIEST.search(spec.text or ""))
        and bool(_LATE_DECISION.search(words) or (_OWN_RIGHT.search(words) and not _THEIR_ACT.search(words)))
    )


def compute_item(verified: VerifiedItem, ctx: RuleContext, *, postal_buffer_days: int) -> ComputedDate:
    """Due date, send-by date and receipt of one item (no receipt for undated items, nor for a milestone whose period
    only says from when something becomes possible: :func:`only_opens`).

    The item's quote — its whole sentence, where the spec's ``text`` holds only the date expression —
    is the period's own words too (``RuleContext.quote``): for a sender filed as private, one naming an
    administrative act keeps a late arrival from moving the date later, as the spec's words do
    (:func:`ordnung.rules.deadlines.may_be_public`); it never brings deemed delivery back.

    The to-do code files for an incomplete reading (:data:`~ordnung.ingest.gaps.CHECK_SLOT`) gets the earliest
    date of its own start and every earlier one the letter's dates as stored allow
    (:func:`~ordnung.ingest.gaps.start_variants`), so neither a corrected letter date nor an arrival day can
    move it later, and a note when the letter's own date is earlier than the one stored.

    A period its words count back that the reading counts forward is counted back
    (:func:`~ordnung.ingest.verify.counted_back`: the stored reading stays as read, so a recompute does the same),
    and one its quote counts in another kind of day (Werktage, Arbeitstage, calendar days) in the quote's
    (:func:`~ordnung.ingest.verify.quote_unit`, with a note);
    a day of the month the period ends on that its quote doesn't name (``END_DAY_NOT_IN_QUOTE``) never makes the
    date later than the period's own end (:func:`_without_unnamed_day`).

    A period that counts from a day the letter writes with another day's weekday (:attr:`VerifiedItem.start_slips`) is
    counted from both days, and the earlier date is kept (:func:`~ordnung.ingest.weekdays.settle_start`).

    Last, the date is compared with the one Claude worked out on its own, if it did
    (:func:`~ordnung.ingest.second_date.compare`).
    """
    computed = _ordnungs_date(verified, ctx, postal_buffer_days=postal_buffer_days)
    second = verified.evidence.second
    if second is None or computed.receipt is None or computed.due_date is None:
        return computed
    receipt, second, doubted = compare(
        computed.receipt,
        second,
        "appointment" if verified.item.kind == "appointment" else verified.item.date.nature,
        ctx,
        postal_buffer_days=postal_buffer_days,
    )
    source = computed.source if receipt.due_date == computed.due_date else "computed"
    return replace(
        computed,
        receipt=receipt,
        due_date=receipt.due_date,
        send_by=receipt.send_by,
        source=source,
        second=second,
        doubted=doubted,
    )


def _ordnungs_date(verified: VerifiedItem, ctx: RuleContext, *, postal_buffer_days: int) -> ComputedDate:
    """:func:`compute_item` before Claude's own date is set beside it."""
    computed = _computed_item(verified, ctx, postal_buffer_days=postal_buffer_days)
    named = verified.slip.printed if verified.slip and counts_from_day(verified.item.date) else None
    for slip in verified.start_slips:
        if slip.printed == named:  # its own sentence's start, settled with it (settle_slip)
            continue
        moved = moved_start(verified.item.date, ctx, slip) if computed.receipt is not None else None
        if moved is None:
            continue
        spec, moved_ctx, day = moved
        item = verified.item.model_copy(update={"date": spec})
        other = _computed_item(replace(verified, item=item), moved_ctx, postal_buffer_days=postal_buffer_days)
        assert computed.receipt is not None
        settled = other.receipt and settle_start(computed.receipt, other.receipt, slip, day)
        if settled:
            kept = computed if settled.due_date == computed.due_date else other
            computed = replace(
                kept, receipt=settled, due_date=settled.due_date, send_by=settled.send_by, conflict=True
            )
    return computed


def _computed_item(verified: VerifiedItem, ctx: RuleContext, *, postal_buffer_days: int) -> ComputedDate:
    """:func:`compute_item` with every start as the letter prints it."""
    read = counted_back(verified.item.date, verified.item.quote)
    spec = quote_unit(read, verified.item.quote)
    if spec.type == "none" or only_opens(verified.item):
        return ComputedDate(receipt=None, due_date=None, send_by=None, source="none")
    ctx = replace(ctx, quote=verified.item.quote)
    if verified.slot_key == CHECK_SLOT:
        receipt = _check_receipt(verified, ctx, postal_buffer_days=postal_buffer_days)
    else:
        receipt = grade_receipt(compute_due(spec, ctx, postal_buffer_days=postal_buffer_days), verified)
        if spec.unit != read.unit and spec.unit is not None and read.unit is not None:
            note = (
                f"Counted in {UNIT_PHRASES[spec.unit]}, as the letter's sentence says — it was read as "
                f"{UNIT_PHRASES[read.unit]}."
            )
            receipt = receipt.model_copy(update={"warnings": [*receipt.warnings, note]})
        if END_DAY_NOT_IN_QUOTE in verified.reasons:
            receipt = _without_unnamed_day(
                receipt, spec, verified, ctx, postal_buffer_days=postal_buffer_days
            )
    fixed = spec.type == "fixed"
    notice = _notice_beside(verified, receipt, ctx, postal_buffer_days=postal_buffer_days)
    settled = settle(
        receipt, verified.item, (*verified.rivals, *notice), ctx, postal_buffer_days=postal_buffer_days
    )
    if settled is not None:
        served = "pzu" in receipt.rule_ids and "pzu" not in settled.receipt.rule_ids
        receipt, fixed = settled.receipt, settled.fixed
        # still the letter served with the yellow envelope: say what became of a date entered too late
        if served:
            words = _envelope_words(None, ctx, ctx.document_date)
            far = [words] if _too_far(ctx, ctx.document_date) and stated_delivery_day(ctx) is None else []
            receipt = receipt.model_copy(
                update={"rule_ids": [*receipt.rule_ids, "pzu"], "warnings": [*receipt.warnings, *far]}
            )
    slipped = (
        settle_slip(
            receipt,
            verified.item.model_copy(update={"date": spec}),
            verified.slip,
            ctx,
            postal_buffer_days=postal_buffer_days,
            receipt_fixed=fixed,
            confirmed=verified.evidence.grounding == "user",
        )
        if verified.slip is not None
        else None
    )
    if slipped is not None:
        receipt, fixed = slipped.receipt, slipped.fixed
    source: DueDateSource = "none" if receipt.due_date is None else ("fixed" if fixed else "computed")
    return ComputedDate(
        receipt=receipt,
        due_date=receipt.due_date,
        send_by=receipt.send_by,
        source=source,
        conflict=settled is not None or slipped is not None,
        notice=bool(notice) and settled is not None,
    )


#: How long after the day it shows an appointment's other day may still come: the two lie less than a week apart.
_SLIP_REACH = timedelta(days=7)


def settle_over_slips(store: Store, today: date, context: ItemContext) -> int:
    """The day's tick for appointments whose weekday does not fit their date (:func:`~ordnung.ingest.weekdays.settle_slip`):
    one shown on the earlier of the two days moves to the day printed once that day is over, as it would if the letter
    were read today — else nothing would show it on the day it may still be. Never one the person confirmed, dated or
    closed; ``context`` gives each to-do's context (:func:`item_contexts`). Returns how many moved."""
    buffer = postal_buffer(store.get_profile())
    moved = 0
    just_over = store.list_items(
        kind="appointment",
        status=ROLLING_STATUSES,
        from_date=today - _SLIP_REACH,
        to_date=today - timedelta(days=1),
        include_undated=False,
    )
    for item in just_over:
        if item.computation is None or CONFLICTING_DATES not in item.computation.rule_ids:
            continue
        if item.due_date_source == "manual" or item.grounding == "user" or item.recurrence is not None:
            continue
        if item.date_spec is None or item.doc_id is None or not item.evidence:
            continue
        pages, ctx = store.list_pages(item.doc_id), context(store, item, today)
        quote = item.evidence[0].quote
        read = ExtractedItem(kind=item.kind, title=item.title, date=item.date_spec, quote=quote)
        verified = VerifiedItem(
            item=read,
            evidence=item.evidence[0],
            reasons=consistency_reasons(read, pages, letter_date=ctx.document_date),
            slot_key=item.slot_key or item.id,
            slip=find_slip(read, pages),
        )
        computed = compute_item(verified, ctx, postal_buffer_days=buffer)
        if verified.slip is None or computed.due_date in (None, item.due_date):
            continue
        store.update_item(
            item.id,
            due_date=computed.due_date,
            send_by=computed.send_by,
            computation=computed.receipt,
            due_date_source=computed.source,
            evidence=[checked_evidence(verified, computed), *item.evidence[1:]],
        )
        moved += 1
    return moved


def _without_unnamed_day(
    receipt: ComputationReceipt,
    spec: DateSpec,
    verified: VerifiedItem,
    ctx: RuleContext,
    *,
    postal_buffer_days: int,
) -> ComputationReceipt:
    """The receipt of a period that ends on a day of its month the item's quote doesn't name: the reading's day
    ("Ende des Folgemonats" read from "innerhalb eines Monats") is no grounded later date, so when the period's own
    end is earlier, that end counts — graded the same (``END_DAY_NOT_IN_QUOTE``), with a note naming the later day."""
    plain = grade_receipt(
        compute_due(
            spec.model_copy(update={"day_of_month": None}), ctx, postal_buffer_days=postal_buffer_days
        ),
        verified,
    )
    if plain.due_date is None or receipt.due_date is None or plain.due_date >= receipt.due_date:
        return receipt
    note = (
        f"Read as ending on {fmt_date(date.fromisoformat(receipt.due_date))}, a day of the month the letter's "
        "sentence doesn't name: we show the earlier date the period itself ends on."
    )
    return plain.model_copy(update={"warnings": [*plain.warnings, note]})


def _notice_beside(
    verified: VerifiedItem, receipt: ComputationReceipt, ctx: RuleContext, *, postal_buffer_days: int
) -> tuple[Rival, ...]:
    """The letter's own notice as a rival of the reading's objection date (:attr:`VerifiedItem.notice`) when,
    counted in the same context from its earliest start, it ends more than
    :data:`~ordnung.ingest.gaps.NOTICE_REACH` days earlier, or the reading's period is longer than the notice's
    (:func:`_longer_period`) — :func:`~ordnung.ingest.conflicts.settle` then keeps it, the earlier. Counted
    without the letter's kind: no letter rule meant for a model's reading (§ 574b BGB, § 558b BGB) applies to it.
    A notice from service starts on a confirmed later arrival (:func:`_served_on_arrival`)."""
    notice, own = verified.notice, parse_date(receipt.due_date)
    if notice is None or own is None:
        return ()
    served = _served_on_arrival(notice, ctx)
    start = parse_date(served.spec.anchor_date)
    # from a confirmed later arrival: that start alone (an earlier one would undo what the person said)
    variants = [(served.spec, ctx)] if served is not notice else start_variants(notice.spec, ctx)
    notice = served
    # the earliest the notice gives from every start the letter's dates as stored allow (a corrected letter
    # date, an arrival before it: gaps.start_variants) near the letter's own — never a reading's date weeks
    # earlier, which would give a passed date — counted without the letter's kind
    found = [
        (early, candidate)
        for spec, variant in variants
        if _near(parse_date(spec.anchor_date), start)
        and (early := rival_due(candidate := replace(notice, spec=spec), own, variant, postal_buffer_days))
        is not None
    ]
    if not found:
        return ()
    early, candidate = min(found, key=lambda pick: pick[0])
    if early >= own:
        return ()  # the reading's own date is the earlier
    if (own - early).days > NOTICE_REACH or _longer_period(
        verified, candidate, early, ctx, postal_buffer_days
    ):
        return (candidate,)
    return ()


def _near(day: date | None, start: date | None) -> bool:
    """Whether a start for the notice is within :data:`~ordnung.ingest.gaps.LETTER_DATE_SPAN` days of the
    letter's own (a corrected letter date, an arrival a few days early)."""
    return day is not None and start is not None and abs((day - start).days) <= LETTER_DATE_SPAN


#: A period from formal service or arrival (not from notification).
_FROM_SERVICE = re.compile(r"zustell\w*|zugestellt|\bzugang\b|zugegangen|\berhalt\b", re.IGNORECASE)


def _served_on_arrival(notice: Rival, ctx: RuleContext) -> Rival:
    """A notice counted from service or arrival starts on the day the person confirmed the letter arrived
    (the yellow envelope's date), as the reading's own does, when that is after the letter's date: only the
    person sets a confirmed arrival, so the notice never overrides it. On a letter served with a
    Postzustellungsurkunde (``ctx.formal_service``: the app asked for the date on the envelope) a notice from
    notification starts there too, within :data:`~ordnung.ingest.gaps.LETTER_DATE_SPAN` days of the letter's date
    (:func:`~ordnung.ingest.gaps.envelope_start`); on any other letter a notice from notification keeps the
    letter's date — an arrival entered may be a pickup or a day saved weeks later."""
    start = parse_date(notice.spec.anchor_date)
    arrived = ctx.received_date if ctx.received_confirmed else None
    envelope = envelope_start(notice.spec, ctx)
    if (
        notice.spec.delivery_rule != "none"
        or start is None
        or arrived is None
        or arrived <= start
        or not (notice.served or _FROM_SERVICE.search(notice.statement) or envelope is not None)
    ):
        return notice
    return replace(notice, spec=notice.spec.model_copy(update={"anchor_date": arrived.isoformat()}))


def _longer_period(
    verified: VerifiedItem, notice: Rival, early: date, ctx: RuleContext, postal_buffer_days: int
) -> bool:
    """The reading's own period, counted from the notice's start as the notice counts, ends after the notice's
    date: a longer period than the letter states (the reach is only for a start or delivery days read
    differently)."""
    spec = verified.item.date
    if spec.type != "relative" or not spec.amount or spec.unit not in ("days", "weeks", "months"):
        return False
    same = notice.spec.model_copy(update={"amount": spec.amount, "unit": spec.unit})
    plain = replace(ctx, letter_kind=None, quote=notice.statement)
    found = parse_date(compute_due(same, plain, postal_buffer_days=postal_buffer_days).due_date)
    return found is not None and found > early


def _check_receipt(
    verified: VerifiedItem, ctx: RuleContext, *, postal_buffer_days: int
) -> ComputationReceipt:
    """The receipt of the code-made to-do (:func:`compute_item`): the earliest of its start variants."""
    spec = verified.item.date
    receipts = [
        grade_receipt(compute_due(variant, variant_ctx, postal_buffer_days=postal_buffer_days), verified)
        for variant, variant_ctx in start_variants(spec, ctx)
    ]
    dated = [receipt for receipt in receipts if receipt.due_date is not None]
    receipt = min(dated, key=lambda found: found.due_date or "") if dated else receipts[0]
    written = parse_date(spec.anchor_date) if spec.anchor == "explicit_date" else None
    stored = ctx.document_date
    if from_stated_delivery(receipt):
        return receipt  # the letter's own day of service: the receipt says so
    envelope = envelope_start(spec, ctx)
    if ctx.formal_service and spec.type == "relative" and spec.delivery_rule == "none":
        receipt = _envelope_note(receipt, envelope, ctx, written)
    if envelope is None and written is not None and stored is not None and written < stored:
        note = (
            f"The letter gives {fmt_date(written)} for itself, earlier than the date stored for it "
            f"({fmt_date(stored)}), so we count from {fmt_date(written)} to be safe — change this to-do's date "
            "if the letter says otherwise."
        )
        receipt = receipt.model_copy(update={"warnings": [*receipt.warnings, note]})
    return receipt


def _envelope_note(
    receipt: ComputationReceipt, envelope: date | None, ctx: RuleContext, written: date | None
) -> ComputationReceipt:
    """The code-made to-do's receipt on a letter served with a Postzustellungsurkunde
    (:func:`~ordnung.ingest.gaps.formally_served`): it cites ``pzu``, so the app asks for the date on the yellow
    envelope ("When was it delivered?"), and says what it counts from — that date once entered
    (:func:`~ordnung.ingest.gaps.envelope_start`), else the letter's own date, the earliest it can be."""
    note = _envelope_words(envelope, ctx, written)
    rule_ids = receipt.rule_ids if "pzu" in receipt.rule_ids else [*receipt.rule_ids, "pzu"]
    return receipt.model_copy(update={"rule_ids": rule_ids, "warnings": [*receipt.warnings, note]})


def _too_far(ctx: RuleContext, own: date | None) -> bool:
    """Whether the date the person entered is more than :data:`~ordnung.ingest.gaps.LETTER_DATE_SPAN` days after the
    letter's own date ``own``: no envelope date of this letter's (:func:`~ordnung.ingest.gaps.envelope_start`)."""
    arrived = ctx.received_date if ctx.received_confirmed else None
    return arrived is not None and own is not None and arrived > own + timedelta(days=LETTER_DATE_SPAN)


def _envelope_words(envelope: date | None, ctx: RuleContext, written: date | None) -> str:
    """What a to-do on a letter served with a Postzustellungsurkunde counts from: the envelope's date entered, the
    letter's own date when the date entered is no envelope date of this letter (:func:`~ordnung.ingest.gaps.envelope_start`:
    not after the letter's date, or more than :data:`~ordnung.ingest.gaps.LETTER_DATE_SPAN` days on), or until one
    is entered."""
    arrived = ctx.received_date if ctx.received_confirmed else None
    days = [day for day in (written, ctx.document_date) if day is not None]
    own = min(days) if days else None
    if envelope is not None:
        note = (
            f"This letter was served with a yellow envelope (Postzustellungsurkunde): the period runs from "
            f"{fmt_date(envelope)}, the date on the envelope you entered."
        )
    elif arrived is not None and own is not None and _too_far(ctx, own):
        note = (
            f"This letter was served with a yellow envelope (Postzustellungsurkunde). The date you entered, "
            f"{fmt_date(arrived)}, is more than {LETTER_DATE_SPAN} days after the letter's own date, so we still count "
            f"from the letter's date ({fmt_date(own)}), the earliest it can be — if the envelope really shows "
            f"{fmt_date(arrived)}, change this to-do's date."
        )
    elif arrived is not None:
        note = (
            f"This letter was served with a yellow envelope (Postzustellungsurkunde). The date you entered, "
            f"{fmt_date(arrived)}, is not after the letter's own date, so we count from the letter's date."
        )
    else:
        note = (
            "This letter was served with a yellow envelope (Postzustellungsurkunde): the period runs from the date "
            "the postman wrote on the envelope. Until you enter it, we count from the letter's own date, the "
            "earliest it can be."
        )
    return note


def checked_evidence(verified: VerifiedItem, computed: ComputedDate) -> Evidence:
    """The item's evidence as stored: not ``value_consistent`` when the letter gives the item two dates
    (``computed.conflict``: another date, or a weekday that is another day's) — its quote states only one of
    them, so the to-do is "Please check" (:func:`needs_check`) — nor when Claude got another date
    (``computed.doubted``); a new fact that gives Ordnung Claude's date ends that doubt."""
    evidence = verified.evidence
    if computed.second is not None:
        settled = differs(evidence.second) and not differs(computed.second)
        consistent = not verified.reasons if settled else evidence.value_consistent
        evidence = evidence.model_copy(update={"second": computed.second, "value_consistent": consistent})
    if computed.conflict or computed.doubted:
        evidence = evidence.model_copy(update={"value_consistent": False})
    return evidence


def is_statement(kind: str | None, extraction: DocumentExtraction | None, *, chosen: bool = False) -> bool:
    """Whether a letter is an operating-cost statement: filed as one, or — as its dates don't depend on its
    kind — recognised from its reading when it isn't filed as another high-stakes kind or as a reminder
    (:func:`~ordnung.rules.routing.names_statement`: the model names it one, ``operating_costs``, or the
    reading names one; only the statement itself, never a reminder about an old statement's back-payment),
    and the person didn't choose its kind (``chosen``: a letter they filed as a utility bill is one — the
    recognition used to override their choice)."""
    if kind == "operating_costs":
        return True
    return (
        not chosen
        and kind not in (*HIGH_STAKES_KINDS, "dunning")
        and extraction is not None
        and names_statement(extraction)
    )


def kind_chosen(store: Store, document: Document) -> bool:
    """Whether the person chose the letter's kind as it is filed (its newest :data:`KIND_CHOSEN` entry)."""
    entry = store.last_activity("document", document.id, [KIND_CHOSEN])
    return entry is not None and entry.data.get("kind") == document.kind


def statement_date(extraction: DocumentExtraction | None, text: str, ctx: RuleContext) -> date | None:
    """The date of the operating-cost statement a later letter is about, when its text dates it before the
    letter with the statement's billing year (:func:`~ordnung.rules.advice.statement_arrival`: the earliest it
    can have arrived), else ``None`` — the letter is the statement, and it counts from its own arrival."""
    body = f"{extraction.title if extraction else ''}\n{text}"
    received = ctx.received_date if ctx.received_confirmed and ctx.received_date else ctx.document_date
    arrived = statement_arrival(body, received, ctx.received_confirmed, ctx.document_date).arrived
    return arrived if arrived is not None and arrived != received else None


def late_statement_warning(statement: bool, title: str | None, text: str, ctx: RuleContext) -> str | None:
    """The warning an operating-cost statement's back-payment carries when the letter's card calls it too
    late (:func:`~ordnung.rules.advice.statement_late`, from the same arrival day, Land and text — the
    statement's own date when the text dates it before the letter, :func:`~ordnung.rules.advice.
    statement_arrival`): it may not be owed (§ 556 Abs. 3 S. 3 BGB). The to-do stays open — the landlord
    may not be responsible for the delay, and nothing is ever dismissed for the person (ADR 0006)."""
    if not statement:
        return None
    body = f"{title or ''}\n{text}"
    received = ctx.received_date if ctx.received_confirmed and ctx.received_date else ctx.document_date
    arrival = statement_arrival(body, received, ctx.received_confirmed, ctx.document_date)
    late = statement_late(body, arrival.arrived, arrival.confirmed, ctx.recipient_region, named=arrival.named)
    return LATE_STATEMENT_WARNING if late else None


@dataclass(frozen=True)
class PaymentNote:
    """A warning a letter's outgoing payment to-dos carry in their receipt, with the rule it cites.
    ``recurring``: recurring payments carry it too (a rent increase's new rent), not only one-off ones (a
    late statement's back-payment — never the new monthly prepayment). ``current``: the rent before the
    increase and ``starts`` the day it takes effect, as read — a payment of the current rent, or one due
    before the increase, is owed as ever and never carries the note."""

    warning: str
    rule_id: str
    recurring: bool
    current: float | None = None
    starts: date | None = None

    def is_current(self, item: ExtractedItem | Item) -> bool:
        """Whether a payment is the rent as it is now, not the increase: the current rent's amount, or a date
        the letter writes before the increase takes effect."""
        amount = item.amount
        if (
            self.current is not None
            and amount is not None
            and round(amount * 100) == round(self.current * 100)
        ):
            return True
        spec = item.date if isinstance(item, ExtractedItem) else item.date_spec
        written = parse_date(spec.date) if spec is not None and spec.type == "fixed" else None
        return self.starts is not None and written is not None and written < self.starts

    def applies(self, item: ExtractedItem | Item) -> bool:
        """Whether a payment the person makes (never a credit) carries the note: a recurring one only when
        the note says so, never the current rent (:meth:`is_current`)."""
        if item.kind != "payment" or item.direction == "in":
            return False
        if item.recurrence is not None and not self.recurring:
            return False
        return not self.is_current(item)


def rent_increase_note(kind: str | None, extraction: DocumentExtraction | None) -> PaymentNote | None:
    """A rent increase's :class:`PaymentNote`: its new rent is only owed once the person agrees (§ 558b Abs.
    1 BGB) — with the current rent and the day the increase takes effect, as read."""
    if kind != "rent_increase":
        return None
    change = extraction.change if extraction is not None else None
    return PaymentNote(
        RENT_INCREASE_PAYMENT_WARNING,
        "bgb_558b",
        recurring=True,
        current=change.old_amount if change is not None else None,
        starts=parse_date(change.effective_date) if change is not None else None,
    )


def _rent_contract(contract: Contract | None) -> bool:
    """Whether a to-do's contract is the tenancy of a home: its payments are rent (§ 556b Abs. 1 BGB)."""
    return contract is not None and contract.category == "rent"


def for_item(
    ctx: RuleContext, item: ExtractedItem | Item, note: PaymentNote | None, contract: Contract | None = None
) -> RuleContext:
    """The context a to-do's date is computed in: a rent increase's current rent (:meth:`PaymentNote.
    is_current`) is owed as ever, so it is never re-dated to the new rent's earliest day (§ 558b Abs. 1 BGB)
    — it is computed like a payment on any other letter. A payment made in person
    (:func:`~ordnung.payments.pays_on_site`) gets no bank transfer's send-by day, nor
    does one nobody transfers: a direct debit the sender collects, or money coming in
    (:func:`~ordnung.payments.is_collected_or_incoming`). A to-do linked to a rent
    ``contract`` belongs to a home's tenancy, as one on a lease does (``RuleContext.rent``: its payments are
    rent, :mod:`ordnung.recurrence` point 8)."""
    if _rent_contract(contract):
        ctx = replace(ctx, rent=True)
    if pays_on_site(item):
        ctx = replace(ctx, in_person=True)
    if is_collected_or_incoming(item):
        ctx = replace(ctx, collected=True)
    if note is not None and note.rule_id == "bgb_558b" and item.kind == "payment" and note.is_current(item):
        return replace(ctx, letter_kind=None)
    return ctx


#: The summary of the receipt an undated payment gets for its note (it has no date of its own).
UNDATED_NOTE_SUMMARY = "The letter gives no date for this payment."


def payment_note(
    kind: str | None,
    extraction: DocumentExtraction | None,
    title: str | None,
    text: str,
    ctx: RuleContext,
    *,
    chosen: bool = False,
) -> PaymentNote | None:
    """The note a letter's payments carry: a rent increase's new rent is only owed once the person
    agrees (§ 558b Abs. 1 BGB); a late statement's back-payment may not be owed
    (:func:`late_statement_warning`; ``chosen``: the person chose the letter's kind, :func:`is_statement`)."""
    if kind == "rent_increase":
        return rent_increase_note(kind, extraction)
    warning = late_statement_warning(is_statement(kind, extraction, chosen=chosen), title, text, ctx)
    return PaymentNote(warning, "bgb_556_3", recurring=False) if warning else None


def with_payment_note(
    computed: ComputedDate, item: ExtractedItem | Item, note: PaymentNote | None
) -> ComputedDate:
    """A payment's receipt with its letter's :class:`PaymentNote` and its rule, when it applies
    (:meth:`PaymentNote.applies`). A payment without a date gets a receipt for the note alone — the page
    and Ask read the note from the receipt, so an undated new rent is never shown as owed."""
    if note is None or not note.applies(item):
        return computed
    receipt = computed.receipt or ComputationReceipt(due_date=None, summary=UNDATED_NOTE_SUMMARY)
    return replace(computed, receipt=noted_receipt(receipt, note.warning, note.rule_id))


def noted_receipt(receipt: ComputationReceipt, warning: str, rule_id: str) -> ComputationReceipt:
    """``receipt`` with a payment note and the rule it cites (each once)."""
    rule_ids = receipt.rule_ids if rule_id in receipt.rule_ids else [*receipt.rule_ids, rule_id]
    warnings = receipt.warnings if warning in receipt.warnings else [*receipt.warnings, warning]
    return receipt.model_copy(update={"warnings": warnings, "rule_ids": rule_ids})


#: The payment notes a receipt can carry, with the rule each cites (:func:`payment_note`).
PAYMENT_NOTES: dict[str, str] = {
    RENT_INCREASE_PAYMENT_WARNING: "bgb_558b",
    LATE_STATEMENT_WARNING: "bgb_556_3",
}


def kept_payment_note(
    previous: ComputationReceipt | None, receipt: ComputationReceipt | None
) -> ComputationReceipt | None:
    """A payment's new receipt (a date the person set, or none) with the payment note its previous one
    carried: setting the new rent's date by hand never makes it owed."""
    notes = [warning for warning in (previous.warnings if previous else []) if warning in PAYMENT_NOTES]
    if not notes:
        return receipt
    kept = receipt or ComputationReceipt(due_date=None, summary=UNDATED_NOTE_SUMMARY)
    for warning in notes:
        kept = noted_receipt(kept, warning, PAYMENT_NOTES[warning])
    return kept


def first_dated(
    item: Item,
    ctx: RuleContext,
    *,
    postal_buffer_days: int,
    starts: str | None,
    reasons: Sequence[str] = (),
) -> Item | None:
    """:func:`~ordnung.recurrence.first_scheduled` (a to-do dated by its working day when its letter is read
    or its dates are recomputed) with the payment note its receipt carried (:func:`kept_payment_note`): a
    rent increase's new rent dated so is still only owed once the person agrees (§ 558b Abs. 1 BGB)."""
    first = first_scheduled(item, ctx, postal_buffer_days=postal_buffer_days, starts=starts, reasons=reasons)
    if first is None:
        return None
    return first.model_copy(update={"computation": kept_payment_note(item.computation, first.computation)})


def remedy_warnings(remedy: Remedy | None) -> list[str]:
    """Warning cards for remedies Ordnung cannot help with (§ 21 "Remedies & letters")."""
    if remedy is None:
        return []
    if remedy.type == "klage":
        return [
            "This decision can only be challenged in court (Klage) — get advice (e.g. a Verbraucherzentrale) in time."
        ]
    if remedy.type == "unclear":
        return [
            "The instructions on how to object are unclear — get advice. If they are missing or wrong, a "
            "one-year period may apply (§ 356 Abs. 2 AO, § 58 Abs. 2 VwGO, § 66 Abs. 2 SGG)."
        ]
    return []


# --------------------------------------------------------------------------------------------------
# Plan (write)
# --------------------------------------------------------------------------------------------------


@dataclass
class PlanResult:
    """The written document and its extracted items."""

    document: Document
    items: list[Item]


#: A sentence about an IBAN's check digits ("does not pass the standard IBAN checksum").
_IBAN_CHECK_CLAIM = re.compile(
    r"\biban\b.*(?:check ?sum|check digits?|prüfsumme|prüfziffer|mod(?:ulo)?[ -]?97)"
    r"|(?:check ?sum|check digits?|prüfsumme|prüfziffer).*\biban\b",
    re.I | re.S,
)
#: Words that make such a sentence a claim that the check fails.
_NEGATIVE = re.compile(
    r"n't\b|\b(?:not|fails?|failed|failing|invalid|wrong|incorrect|ungültig|falsch|nicht)\b", re.I
)
#: Where a warning's sentences end: a full stop, then a capital letter or an opening quote or bracket.
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ„“\"(])")


def square_iban_claims(warnings: Sequence[str], payment: PaymentDetails | None) -> list[str]:
    """The model's warnings with its claims about the payment IBAN's check digits squared with Ordnung's
    own check (``payment.iban_valid``, ISO 13616; ADR 0002: code checks digits, the model reads).

    Policy ("does not pass the standard IBAN checksum" was stored for a valid IBAN):
    a sentence that speaks of an IBAN's checksum or check digits is dropped when the check contradicts it —
    it says the check fails and the IBAN passes, or the IBAN fails —; a warning left without sentences is
    dropped. When the IBAN fails, Ordnung says so in its own words, once (:func:`invalid_iban_message`, as
    the payment check does). Without an IBAN there is nothing to check, and the warnings stay as read. The
    web squares warnings stored before this the same way (``squareIbanClaims``).
    """
    if payment is None or not payment.iban or payment.iban_valid is None:
        return list(warnings)
    valid = payment.iban_valid
    kept: list[str] = []
    dropped = False
    for warning in warnings:
        sentences = _SENTENCE_BREAK.split(warning.strip())
        left = [
            s for s in sentences if not (_IBAN_CHECK_CLAIM.search(s) and (not valid or _NEGATIVE.search(s)))
        ]
        dropped = dropped or len(left) < len(sentences)
        if left:
            kept.append(" ".join(left))
    if dropped and not valid:
        kept.append(invalid_iban_message(payment.iban))
    return kept


def payment_details(payment: PaymentDetails | None, page_text: str = "") -> PaymentDetails | None:
    """Payment details with the IBAN normalised and its checksum result.

    An IBAN whose checksum fails is looked up in the letter's text: when the page prints a valid IBAN
    that is almost the same, the model misread it and the printed one is kept (code reads digits
    exactly; SPEC § 21 grounding).
    """
    if payment is None:
        return None
    if not payment.iban:
        return payment.model_copy(update={"iban": None, "iban_valid": None})
    iban = normalize_iban(payment.iban)
    if not iban_valid(iban):
        iban = iban_from_page(iban, page_text) or iban
    return payment.model_copy(update={"iban": iban, "iban_valid": iban_valid(iban)})


#: Letter facts the person can correct (``PATCH /api/documents/{id}``) → the extraction's field.
CORRECTABLE_FIELDS: dict[str, str] = {
    "title": "title",
    "kind": "kind",
    "area": "area",
    "doc_date": "document_date",
}


def _read_facts(extraction: DocumentExtraction) -> dict[str, Any]:
    """The letter facts as :func:`write_plan` stores them from a reading (its kind as code files it)."""
    doc_date = parse_date(extraction.document_date)
    return {
        "title": extraction.title,
        "kind": letter_kind(extraction),
        "area": extraction.area,
        "doc_date": doc_date.isoformat() if doc_date else None,
    }


#: The activity entry that records a kind the person chose for a letter (``data["kind"]``).
KIND_CHOSEN = "document.kind"


def corrections(
    document: Document, previous: DocumentExtraction | None, *, chosen_kind: str | None = None
) -> dict[str, Any]:
    """The letter facts the person corrected: those that differ from the model's last reading (its
    kind as code files it).

    The kind is a correction only when the person chose it (``chosen_kind``, from the
    :data:`KIND_CHOSEN` activity entry) or when it is none of the kinds code may have filed: not the
    kind code files the reading as, not the model's own kind and not a high-stakes kind (which only code,
    checking the one the model names, or the person's choice assigns). A letter filed by an older Ordnung
    under the model's kind (a Mahnbescheid as ``dunning``) therefore gets its high-stakes kind when it is
    read again, one an older Ordnung filed as a court order that the policy no longer recognises gets the
    model's kind back, and a kind the person picked on the letter's page — even the model's own — is kept.
    """
    if previous is None:
        return {}
    found = {
        name: getattr(document, name)
        for name, value in _read_facts(previous).items()
        if getattr(document, name) != value
    }
    if (
        "kind" in found
        and document.kind != chosen_kind
        and (document.kind == previous.kind or document.kind in HIGH_STAKES_KINDS)
    ):
        del found["kind"]
    return found


def with_corrections(extraction: DocumentExtraction, corrected: dict[str, Any]) -> DocumentExtraction:
    """The reading with the person's corrections applied (what dates, links and the letter use).

    The reading keeps the model's vocabulary: a high-stakes kind, which only code or the person's choice
    files, stays out of its ``kind`` (see :func:`filed_kind`).
    """
    update = {
        CORRECTABLE_FIELDS[name]: value
        for name, value in corrected.items()
        if name != "kind" or value in DOCUMENT_KINDS
    }
    return extraction.model_copy(update=update) if update else extraction


def filed_kind(reading: DocumentExtraction, corrected: dict[str, Any]) -> LetterKind:
    """The kind a letter is filed as: the person's correction, else the kind code reads from it."""
    kind: LetterKind = corrected.get("kind") or letter_kind(reading)
    return kind


def _item_fields(
    verified: VerifiedItem,
    computed: ComputedDate,
    extraction: DocumentExtraction,
    links: LinkResult,
    today: date,
) -> dict[str, Any]:
    item = verified.item
    return {
        "kind": item.kind,
        "title": item.title,
        "action": item.action,
        "consequence": item.consequence,
        "due_date": computed.due_date,
        "due_time": item.date.time,
        "send_by": computed.send_by,
        "date_spec": item.date,
        "computation": computed.receipt,
        "amount": item.amount,
        "currency": item.currency,
        "direction": item.direction,
        "recurrence": item.recurrence,
        "priority": item.priority,
        "area": extraction.area,
        "party_id": links.party.id if links.party else None,
        "case_id": links.case.id if links.case else None,
        "contract_id": links.contract.id if links.contract else None,
        # its own quote (checked for a second date), then the sentence stating its due day, if any
        "evidence": [checked_evidence(verified, computed), *verified.all_evidence[1:]],
        "grounding": verified.evidence.grounding,
        "due_date_source": computed.source,
        "origin": "extracted",
        "location": item.location,
        "filed_on": today.isoformat(),
    }


def _date_key(spec: DateSpec) -> dict[str, Any]:
    """What a DateSpec says about the date, without the wording it was read from."""
    return spec.model_dump(exclude={"text", "legal_basis"})


def _same_obligation(item: Item, verified: VerifiedItem, *, same_amount: bool) -> bool:
    """A stored to-do and a new reading describe the same obligation: same kind, amount and date spec,
    or for a recurring one the same schedule (:func:`~ordnung.recurrence.same_schedule`: the rule and
    first occurrence) with any amount unless ``same_amount`` (reading the letter again corrects a
    misread amount). A recurring to-do the person edited also matches a reading of its rule that gives
    no date (the letter leaves it undated; the person gave it its first occurrence) — also with a day of
    the month its own rule doesn't have (read before prompt 12 gave one). An undated to-do without an
    amount can't be told apart from another one, so it never matches."""
    new = verified.item
    if (new.date.type == "none" and new.amount is None) or item.kind != new.kind or item.date_spec is None:
        return False
    if item.amount == new.amount and _date_key(item.date_spec) == _date_key(new.date):
        return True
    if same_amount and item.amount != new.amount:
        return False
    if same_schedule(item, new.recurrence, new.date):
        return True
    if not item.user_modified or new.date.type != "none":
        return False
    rule = new.recurrence
    if rule is not None and rule_day_of_month(item.recurrence) is None:
        rule = rule.model_copy(update={"day_of_month": None})
    return same_rule(item.recurrence, rule)


def carry_over(store: Store, doc_id: str, verification: Verification) -> int:
    """Move to-dos the person acted on (status changed or edited) and recurring ones to the new
    reading's slot when it quotes their sentence differently, so "paid" or "snoozed" survives reading
    the letter again and a recurring to-do stays at the occurrence it has reached.

    A recurring to-do matches a reading of its schedule whatever amount it reads, but readings with
    its amount are matched first (two payments of one schedule keep theirs).

    Returns the number of to-dos moved.
    """
    return len(_carry_over(store, doc_id, verification))


def _carry_over(store: Store, doc_id: str, verification: Verification) -> set[str]:
    """:func:`carry_over`, returning the new slots the moved to-dos took."""
    new_keys = {verified.slot_key for verified in verification.items}
    stored = [item for item in store.list_items(doc_id=doc_id) if item.origin == "extracted"]
    taken = {item.slot_key for item in stored}
    acted = [
        item
        for item in stored
        if item.slot_key not in new_keys
        and (item.status != "open" or item.user_modified or item.recurrence is not None)
    ]
    # never into the slot of code's to-do for a date the reading left out: one the person acted on stays the reading's
    # (that to-do is dropped instead, :func:`_covered_deadlines`)
    unmatched = [
        verified
        for verified in verification.items
        if verified.slot_key not in taken and not _deadline_check(verified.slot_key)
    ]
    moved: set[str] = set()
    for same_amount in (True, False):
        for verified in list(unmatched):
            match = next(
                (item for item in acted if _same_obligation(item, verified, same_amount=same_amount)), None
            )
            if match is not None:
                store.update_item(match.id, slot_key=verified.slot_key)
                acted.remove(match)
                unmatched.remove(verified)
                moved.add(verified.slot_key)
    # code's to-do for a date a reading left out that the person acted on (paid, edited): the new reading's to-do of
    # its kind for that date takes it over, so "paid" survives (it has no amount) — the very day first, then within
    # DEADLINE_REACH days (never a "done" moved onto a neighbouring payment while one on its day is there)
    for reach in (0, DEADLINE_REACH):
        for verified in list(unmatched):
            new = verified.item
            day = parse_date(new.date.date) if new.date.type == "fixed" else None
            match = next(
                (
                    item
                    for item in acted
                    if day is not None
                    and _deadline_check(item.slot_key)
                    and item.kind == new.kind
                    and (other := parse_date(item.due_date)) is not None
                    and abs((day - other).days) <= reach
                ),
                None,
            )
            if match is not None:
                store.update_item(match.id, slot_key=verified.slot_key)
                acted.remove(match)
                unmatched.remove(verified)
                moved.add(verified.slot_key)
    return moved


def write_items(
    store: Store,
    doc_id: str,
    verification: Verification,
    computed: Sequence[ComputedDate],
    extraction: DocumentExtraction,
    links: LinkResult,
    *,
    today: date,
    ctx: RuleContext,
    postal_buffer_days: int,
    trace: Span = NO_SPAN,
) -> list[Item]:
    """Upsert the document's items by slot (after :func:`carry_over`) and delete its stale extracted
    ones — never those the person acted on. ``today`` is the day the items are filed; ``computed``
    was computed in ``ctx`` with ``postal_buffer_days``.

    A recurring to-do keeps its stored occurrence when it is later than the new reading's (the
    schedule's first occurrence) and the schedule is the same
    (:func:`~ordnung.recurrence.keeps_later_date`): reading the letter again never moves it backwards.
    That occurrence is dated and graded by the new reading (:func:`~ordnung.recurrence.at_occurrence`).
    Any other one whose rule has a working day starts at its schedule's first occurrence, with its
    payment note (:func:`first_dated`, point 8). Each to-do's dates are those of its own context
    (:func:`for_item`, with the letter's contract), and a rent that changes an earlier one on its rent
    contract keeps that one's due day (:func:`rent_context`, point 9).

    ``trace`` gets one step per to-do saying what was done with it and why
    (:func:`ordnung.trace.facts.planned`), and the number of stale to-dos removed.
    """
    moved = _carry_over(store, doc_id, verification)
    covered = _covered_deadlines(store, doc_id, verification)
    stored = {item.slot_key: item for item in store.list_items(doc_id=doc_id)}
    note = rent_increase_note(ctx.letter_kind, extraction)
    items = []
    for index, (verified, result) in enumerate(zip(verification.items, computed, strict=True)):
        if verified.slot_key in covered:
            continue
        with trace.span("plan", "To-do", key=f"item:{verified.slot_key}") as step:
            fields = _item_fields(verified, result, extraction, links, today)
            existing = stored.get(verified.slot_key)
            new = verified.item
            # the reading as the to-do it becomes: a rent keeps the due day of the rent before it (point 9)
            unsaved = {"id": "", "status": "open", "created_at": "", "updated_at": "", **fields}
            becomes = existing.model_copy(update=fields) if existing else Item.model_construct(**unsaved)
            item_ctx = rent_context(store, becomes, for_item(ctx, new, note, links.contract))
            action: facts.PlanAction = "created" if existing is None else "updated"
            if existing is not None and keeps_later_date(
                existing, new.recurrence, new.date, result.due_date, item_ctx
            ):
                reading = existing.model_copy(update=fields)
                kept = at_occurrence(
                    reading,
                    existing.due_date,
                    item_ctx,
                    postal_buffer_days=postal_buffer_days,
                    reasons=verified.reasons,
                )
                fields |= {name: getattr(kept or existing, name) for name in SCHEDULE_FIELDS}
                action = "kept_later_date"
            if existing is not None and existing.user_modified:
                action = "kept_edited"  # upsert_item_by_slot leaves a to-do the person edited as it is
            item = store.upsert_item_by_slot(doc_id, verified.slot_key, **fields)
            if action in ("created", "updated"):
                starts = links.contract.start_date if links.contract else None
                first = first_dated(
                    item,
                    item_ctx,
                    postal_buffer_days=postal_buffer_days,
                    starts=starts,
                    reasons=verified.reasons,
                )
                if first is not None:
                    item = store.update_item(
                        item.id, **{name: getattr(first, name) for name in SCHEDULE_FIELDS}
                    )
            step.set(**facts.planned(action, item, index=index, moved=verified.slot_key in moved))
        items.append(item)
    removed = store.delete_stale_extracted_items(
        doc_id, [verified.slot_key for verified in verification.items if verified.slot_key not in covered]
    )
    trace.set(removed=removed)
    if covered:
        trace.set(covered=sorted(covered))
    return items


def _deadline_check(slot: str | None) -> bool:
    """The slot of code's to-do for a date the reading left out (:data:`~ordnung.ingest.gaps.DEADLINE_SLOT`, ``#<date>-<nature>``)."""
    return (slot or "").split("#")[0] == DEADLINE_SLOT


def _covered_deadlines(store: Store, doc_id: str, verification: Verification) -> set[str]:
    """The slots of code's to-dos for dates the reading left out (:func:`~ordnung.ingest.gaps.deadline_items`) that a
    to-do of the letter's the person acted on already covers: one an earlier reading had that the person edited,
    paid, snoozed or dismissed — kept although this reading leaves it out — due within
    :data:`~ordnung.ingest.gaps.DEADLINE_REACH` days of it. Reading the letter again never files that obligation a
    second time."""
    if not any(_deadline_check(verified.slot_key) for verified in verification.items):
        return set()
    new_keys = {verified.slot_key for verified in verification.items}
    kept = [
        day
        for item in store.list_items(doc_id=doc_id)
        if item.origin == "extracted"
        and item.slot_key not in new_keys
        and (item.status != "open" or item.user_modified)
        and (day := parse_date(item.due_date)) is not None
    ]
    covered: set[str] = set()
    for verified in verification.items:
        day = parse_date(verified.item.date.date) if _deadline_check(verified.slot_key) else None
        if day is not None and any(abs((day - other).days) <= DEADLINE_REACH for other in kept):
            covered.add(verified.slot_key)
    return covered


#: Slot of a deadline the law adds to a letter: one per rule (:func:`sync_rule_items`).
RULE_SLOT_PREFIX = "rule:"
#: The rule a receipt cites when it counts from an end date the letter doesn't write.
END_NOT_WRITTEN = "termination_end"


def _rule_item_fields(
    derived: DerivedDeadline,
    receipt: ComputationReceipt,
    *,
    document: Document,
    today: date,
    evidence: list[Evidence],
) -> dict[str, Any]:
    return {
        "kind": "deadline",
        "title": derived.title,
        "action": derived.action,
        "consequence": derived.consequence,
        "due_date": receipt.due_date,
        "send_by": receipt.send_by,
        "date_spec": derived.spec,
        "computation": receipt,
        "priority": derived.priority,
        "area": document.area or "other",
        "party_id": document.party_id,
        "case_id": document.case_id,
        "evidence": evidence,
        # the letter's kind is Claude's reading; the date is the law's (nothing in the letter to quote)
        "grounding": "model_read",
        "due_date_source": "computed" if receipt.due_date else "none",
        "origin": "rule",
        "filed_on": today.isoformat(),
    }


def law_deadlines(
    kind: str | None,
    extraction: DocumentExtraction | None,
    ctx: RuleContext,
    *,
    text: str = "",
    chosen: bool = False,
) -> list[DerivedDeadline]:
    """The deadlines the law adds to a letter of ``kind`` (:func:`ordnung.rules.routing.derived_deadlines`)
    with the facts its reading gives: the end a termination announces, the letter's date and arrival (a
    notice too short for its period, :func:`~ordnung.rules.routing.short_notice`), whether the
    hardship objection is out of the question (:func:`~ordnung.rules.routing.objection_excluded`), whether
    the notice is given in the alternative and whether the letter gives an objection date of its own that
    can be computed without the end (:func:`~ordnung.rules.routing.objection_dated`).

    An operating-cost statement (:func:`is_statement`: filed as one, or recognised from its reading unless the
    person chose another kind, ``chosen``) gets its objection period, from the statement's own date when the
    letter's ``text`` dates it before the letter with its year — a later letter about it
    (:func:`~ordnung.rules.advice.statement_arrival`, as its card counts).

    Whatever the kind, the reading may show a dismissal that offers new terms
    (:func:`~ordnung.rules.routing.change_of_terms`), a fixed-term job's end
    (:func:`~ordnung.rules.routing.fixed_term_end`) or a probate court's letter to an heir
    (:func:`~ordnung.rules.routing.probate_heir`), each with its deadline. A deadline that counts from the letter's
    arrival counts from the delivery day the letter states (the engine finds it, ``RuleContext.delivery_days``), else
    from one the reading names when the letter writes it (:func:`reading_delivery_days`,
    :func:`~ordnung.rules.deadlines.grounded_delivery_day`): it is written into the deadline's own start."""
    if is_statement(kind, extraction, chosen=chosen):
        derived = derived_deadlines(
            "operating_costs", end=None, statement_date=statement_date(extraction, text, ctx)
        )
    else:
        derived = derived_deadlines(
            kind,
            end=ctx.end_date,
            letter_date=ctx.document_date,
            arrived=ctx.received_date if ctx.received_confirmed else None,
            region=ctx.recipient_region,
            labour_court=ctx.labour_court,
            extraordinary=extraction is not None and objection_excluded(extraction, ctx.document_date),
            alternative=extraction is not None and alternative_notice(extraction),
            dated=extraction is not None and any(objection_dated(item.date) for item in extraction.items),
            change_of_terms=extraction is not None and change_of_terms(extraction),
            fixed_term=fixed_term_end(extraction) if extraction is not None else None,
            probate=extraction is not None and probate_heir(extraction),
        )
    if extraction is None or stated_delivery_day(ctx) is not None:
        return derived
    day = grounded_delivery_day(reading_delivery_days(extraction), ctx)
    if day is None:
        return derived
    return [
        replace(entry, spec=entry.spec.model_copy(update={"anchor_date": day.isoformat()}))
        if entry.spec.anchor == "receipt" and entry.spec.anchor_date is None
        else entry
        for entry in derived
    ]


#: This letter, as a key fact's label may name it ("Zugang der Kündigung", "Delivery of the dismissal").
_THIS_LETTER = (
    r"(?:kündigung|kündigungsschreibens?|schreibens?|briefe?s?|bescheide?s?|beschlusses|erklärung|letter|dismissal"
    r"|notice|termination)"
)
#: A key fact about the letter's own delivery, by its label: "Zugestellt am", "Zustellung", "Zugang der
#: Kündigung", "Persönlich übergeben", "Durch Boten", "Date of service", "Delivered by hand", "Delivery of the
#: dismissal" — never another thing's ("Zustellung des Arbeitszeugnisses", "Delivery of employment reference"),
#: access ("Zugang zum Portal"), an "Eingang" stamp or a flat's handover.
_DELIVERY_FACT = re.compile(
    rf"\bzugestellt\b|\bzustell(?:ung|datum|tag|vermerk)\w*\b(?!\s+(?:der|des|von|vom|ihre[rs]?)\s+(?!{_THIS_LETTER}))"
    rf"|\bzugang\s+(?:der|des|dieser|dieses)\s+{_THIS_LETTER}|\bzugegangen\b"
    r"|persönlich\s+(?:übergeben|ausgehändigt|überreicht)|\b(?:durch|per)\s+boten?\b"
    r"|\bdate\s+of\s+service\b|\bserved\s+on\b|\bhand-delivered\b|\bdelivered\s+(?:by\s+hand|personally|in\s+person)"
    rf"|\bdelivery\s+of\s+(?:the|this)\s+{_THIS_LETTER}\b|\b{_THIS_LETTER}\s+(?:delivered|served|handed\s+over)\b",
    re.IGNORECASE,
)


def reading_delivery_days(extraction: DocumentExtraction) -> tuple[date, ...]:
    """The days the reading gives for the letter's arrival, each once: a period's ``receipt`` anchor date, and
    the one date of a key fact about its delivery (:data:`_DELIVERY_FACT`). The model's reading: a deadline the law
    adds counts from one only when it is grounded (:func:`~ordnung.rules.deadlines.grounded_delivery_day`: the letter
    writes it beside a word for delivering it)."""
    days = [parse_date(item.date.anchor_date) for item in extraction.items if item.date.anchor == "receipt"]
    for fact in extraction.key_facts:
        written = {mention.as_date() for mention in parse_dates(fact.value)}
        if _DELIVERY_FACT.search(fact.label) and len(written) == 1:
            days.append(written.pop())
    return tuple(dict.fromkeys(day for day in days if day is not None))


def sync_rule_items(
    store: Store,
    document: Document,
    derived: Sequence[DerivedDeadline],
    ctx: RuleContext,
    *,
    today: date,
    postal_buffer_days: int,
    create: bool = True,
    end_evidence: Evidence | None = None,
    before: Mapping[str, Item] | None = None,
    trace: Span = NO_SPAN,
) -> list[Item]:
    """File the deadlines the law adds to a high-stakes letter as to-dos (``origin="rule"``).

    One duty, one to-do (:func:`law_dates`): a deadline is left out when one of the letter's own to-dos asks for
    the same (:func:`~ordnung.rules.routing.duty_match`, by its rule, nature and the words of its title and date).
    That to-do keeps its date when it is the law's or an earlier one that stands in for it (counted under the rule,
    or a date of its own for a deadline a letter may shorten), and says the law's when it is earlier; one without a
    date or with a later one takes the law's date, receipt and priority (and its action and consequence where it has
    none), and says which date its own wording gave (:meth:`LawDate.own_receipt`) — never hidden behind a later one
    (the earliest plausible date, SPEC § 21). One the person acted on (edited, done, dismissed, snoozed) is never
    changed: the law's own to-do is then filed next to it when its date is later or missing, as it is next to an
    earlier one that doesn't stand in for it, and stays there (:attr:`OwnDate.beside`) — but for a recompute, which files none: it takes the law's date then
    (:func:`_recounted`, ``before``: the to-dos until then), and nothing else of it changes. Dates come straight from the rules engine: there is no quote
    to grade — except the end a termination announces, which the model read: a to-do that
    counts from an end the letter doesn't write (the engine cites ``termination_end``, ``low``) gets the
    termination's sentence (``end_evidence``) as evidence that doesn't state its value, so it is marked
    "Please check" (:func:`needs_check`). When the letter gives two dates for itself (its stored pages:
    :func:`~ordnung.ingest.conflicts.law_rivals`), a deadline counted from its date or its arrival is counted
    from each and keeps the earlier (:func:`~ordnung.ingest.conflicts.settle_law`: a step says why, a warning
    names both, ``low``); its evidence is the letter's other date, not stating its value, so it is "Please
    check" too. So is one that counts from a day the letter writes with another day's weekday
    (:func:`~ordnung.ingest.weekdays.settle_start`). Rule to-dos the letter no longer has (its kind was
    corrected) are deleted unless the person acted on them; one the person edited is kept, and in a recompute follows
    the law's date (:func:`_follow_the_law`). With ``create``
    false (a recompute after the region, buffer or arrival day changed) only the rule to-dos that still
    exist are updated: one the person deleted stays deleted — only reading the letter or choosing its
    kind files it again. Returns the letter's rule to-dos.

    ``trace`` gets one ``rules`` step per deadline the law adds (:func:`ordnung.trace.facts.law_deadline`:
    filed, or why not) and the number of rule to-dos removed.
    """
    items = store.list_items(doc_id=document.id)
    mine = [item for item in items if item.origin == "extracted" and item.date_spec is not None]
    filed_rules = {
        (item.slot_key or "").removeprefix(RULE_SLOT_PREFIX)
        for item in items
        if item.origin == "rule" and item.status != "dismissed"
    }
    own = (
        [own_date(item) for item in mine]
        if create
        else _recounted(store, document, mine, derived, filed_rules, before or {})
    )
    # the law's own to-do stays beside one the person acted on, whichever of the two dates is earlier now
    own = [entry if entry.open else entry._replace(beside=filed_rules) for entry in own]
    pages = store.list_pages(document.id) if derived else []
    laws = law_dates(derived, own, ctx, pages, postal_buffer_days=postal_buffer_days)
    for law in laws:
        if law.own is not None:
            _answer_for_the_law(store, mine[law.own], law, ctx, postal_buffer_days=postal_buffer_days)
    receipts = {law.entry.rule_id: law.receipt for law in laws}
    # per rule that counts from the letter's date: the other dates the letter gives for itself — and the day it counts
    # from, when the letter writes it with another day's weekday
    two_dates = {
        law.entry.rule_id: [
            ground_evidence(document.id, words, pages).model_copy(update={"value_consistent": False})
            for words in (
                *(rival.evidence for rival in law.rivals),
                *(slip.statement for slip in law.slips),
            )
        ]
        for law in laws
        if law.rivals or law.slips
    }
    wanted = [law.entry for law in laws if law.wanted]
    answered = {law.entry.rule_id for law in laws if law.redated}
    slots = {RULE_SLOT_PREFIX + entry.rule_id for entry in wanted}
    on_file: dict[str | None, Item] = {}
    removed = 0
    for item in items:
        if item.origin != "rule":
            continue
        if item.slot_key not in slots and _untouched(item):
            store.delete_item(item.id)
            removed += 1
        else:
            on_file[item.slot_key] = item
    filed = []
    for entry in derived:
        slot = RULE_SLOT_PREFIX + entry.rule_id
        receipt = receipts[entry.rule_id]
        with trace.span("rules", "Deadline the law adds", key=f"law:{entry.rule_id}") as step:
            kept = on_file.get(slot)
            files = entry in wanted and (create or kept is not None)
            reason = (
                "filed"
                if files
                else "deleted_by_you"
                if entry in wanted
                else "answered"
                if entry.rule_id in answered
                else "covered"
            )
            step.set(**facts.law_deadline(entry.rule_id, receipt, filed=files, reason=reason))
            if not files and kept is None:
                continue
            evidence = []
            if END_NOT_WRITTEN in receipt.rule_ids:
                quote = end_evidence or Evidence(doc_id=document.id, quote="", grounding="unverified")
                evidence = [quote.model_copy(update={"value_consistent": False})]
            evidence += two_dates.get(entry.rule_id, [])
            fields = _rule_item_fields(entry, receipt, document=document, today=today, evidence=evidence)
            if before is not None and kept is not None and kept.user_modified:
                item = _follow_the_law(store, kept, fields)
            else:
                item = store.upsert_item_by_slot(document.id, slot, **fields)
            if files:
                step.set(item_id=item.id)
                filed.append(item)
    if removed:
        trace.set(rule_removed=removed)
    return filed


def _follow_the_law(store: Store, item: Item, fields: Mapping[str, Any]) -> Item:
    """The law's own to-do in a recompute, after the person edited or confirmed it: their title, note, priority and
    status stay, its date is the law's (``fields``) — not when they set or removed the date themselves, made it repeat,
    or the law gives none now. What they confirmed stays confirmed."""
    own = item.due_date_source == "manual" or item.computation is None or item.recurrence is not None
    if own or fields["due_date"] is None:
        return item
    evidence = () if item.grounding == "user" else ("evidence",)
    names = (*SCHEDULE_FIELDS, "date_spec", "action", "consequence", *evidence)
    changed = {name: fields[name] for name in names if getattr(item, name) != fields[name]}
    return store.update_item(item.id, **changed) if changed else item


class OwnDate(NamedTuple):
    """One of the letter's own to-dos as :func:`law_dates` weighs it against the deadlines the law adds: its DateSpec,
    its receipt's rule ids, its due date, its wording (its title: what it asks the person to do,
    :func:`~ordnung.rules.routing.duty_match`) and whether it may take the law's date (``open``: the person hasn't
    acted on it — edited, done, dismissed or snoozed it). ``picked``: its date is Claude's, which the person said is
    right. ``ranks``: in a recompute, the deadlines it may take the date of although they acted on it, by rule: the
    lowest first, 0 when it showed that date until now and keeps it (:func:`_recounted`); of two, an open one.
    ``beside``: the deadlines it never answers for, by rule: they have a to-do of the law's own next to it."""

    spec: DateSpec
    rule_ids: Sequence[str]
    due: str | None
    wording: str = ""
    open: bool = True
    picked: bool = False
    ranks: Mapping[str, int] = MappingProxyType({})
    beside: Collection[str] = ()


def own_date(item: Item) -> OwnDate:
    """A stored to-do of the letter's own as :func:`law_dates` weighs it: its title (never its quote or its
    action, whose sentences may name another duty beside its own), open for the law's date while the person hasn't
    acted on it. Its date is Ordnung's, also where Claude's earlier one is kept (not where the person picked that):
    the law's date is weighed against the letter's own wording."""
    second = item.evidence[0].second if item.evidence else None
    claudes = second is not None and item.due_date == second.date
    picked = claudes and item.due_date_source == "manual"
    due = second.ours if second is not None and claudes and not picked else item.due_date
    return OwnDate(
        item.date_spec or DateSpec(type="none"),
        item.computation.rule_ids if item.computation is not None else [],
        due,
        item.title,
        _untouched(item),
        picked,
    )


def _untouched(item: Item) -> bool:
    return item.status == "open" and not item.user_modified


def _recounted(
    store: Store,
    document: Document,
    mine: Sequence[Item],
    derived: Sequence[DerivedDeadline],
    filed_rules: Collection[str],
    before: Mapping[str, Item],
) -> list[OwnDate]:
    """The letter's own to-dos (``mine``) for a recompute, which has just counted them from their own wording
    (``before``: as they were until then) and files no to-do that is missing. So that a deadline without a to-do of
    the law's own isn't lost, one the person acted on may take its date too when it asks for it by its title or the
    title it was read with. The one that showed the law's date until now comes first (:attr:`OwnDate.ranks`), then an
    untouched one, one they acted on, and last a closed one. Never one whose date they set."""
    unfiled = [entry for entry in derived if entry.rule_id not in filed_rules]
    extraction = store.get_extraction(document.id) if unfiled else None
    read = extraction.items if extraction is not None else []
    titles = dict(zip(slot_keys(read), (item.title for item in read), strict=True))
    own = []
    for item in mine:
        counted, was = own_date(item), before.get(item.id)
        ranks = {}
        for entry in unfiled if item.due_date_source != "manual" else ():
            rule_id = entry.rule_id
            showed = was is not None and _shows_the_law(was.computation, entry)
            if showed or any(
                duty_match(counted.spec, counted.rule_ids, title, rule_id)
                for title in (item.title, titles.get(item.slot_key or "", ""))
            ):
                closed = item.status not in ROLLING_STATUSES
                ranks[rule_id] = 3 if closed else 0 if showed else 1 if counted.open else 2
        own.append(counted._replace(ranks=ranks))
    return own


_PRIORITIES: tuple[Priority, ...] = ("low", "normal", "high", "critical")


def _answer_for_the_law(
    store: Store, item: Item, law: LawDate, ctx: RuleContext, *, postal_buffer_days: int
) -> None:
    """Make the letter's own to-do the one to-do for a deadline the law adds (:func:`law_dates`): the law's date,
    receipt and priority when it takes the law's date (``redated``), its action and consequence where it has none,
    and "Please check" exactly when the law's own to-do would be (its first evidence then doesn't state the date), or
    when Claude, working the date out on its own, got another one than the law's
    (:func:`~ordnung.ingest.second_date.compare`); else only the law's date in its receipt when its own is earlier.
    One the person acted on is left as it is, but for the law's date where it is to take that (:attr:`OwnDate.ranks`)."""
    receipt = law.own_receipt(item.computation)
    if not law.redated:
        if _untouched(item) and receipt is not None and receipt != item.computation:
            store.update_item(item.id, computation=receipt)
        return
    assert receipt is not None  # a to-do takes the law's date only when the law gives one
    entry = law.entry
    first = item.evidence[0] if item.evidence else None
    doubted = False
    if first is not None and first.second is not None:
        second = first.second
        if (
            second.ours == law.own_due
        ):  # just compared with the letter's own wording: Ordnung's date is the law's
            second = second.model_copy(update={"ours": None})
        receipt, second, doubted = compare(
            receipt, second, entry.spec.nature, ctx, postal_buffer_days=postal_buffer_days
        )
        first = first.model_copy(update={"second": second})
    fields: dict[str, Any] = {
        "due_date": receipt.due_date,
        "send_by": receipt.send_by,
        "computation": receipt,
        "due_date_source": "computed",
    }
    if _untouched(item):
        fields |= {
            "priority": max(item.priority, entry.priority, key=_PRIORITIES.index),
            "action": item.action or entry.action,
            "consequence": item.consequence or entry.consequence,
        }
    if first is not None:
        first = first.model_copy(update={"value_consistent": not law.needs_check and not doubted})
        fields["evidence"] = [first, *item.evidence[1:]]
    if any(getattr(item, name) != value for name, value in fields.items()):
        store.update_item(item.id, **fields)


@dataclass(frozen=True)
class LawDate:
    """A deadline the law adds to a letter, computed (:func:`law_dates`): its ``receipt``; ``rivals``, the other
    dates the letter gives for itself when it was counted from each and the earlier kept
    (:func:`~ordnung.ingest.conflicts.settle_law`; empty otherwise); and whether it is ``wanted`` — filed as a to-do
    of its own, as no to-do of the letter's own asks for the same (``own``: the index of the one that does,
    :func:`~ordnung.rules.routing.duty_match`). That one is the duty's only to-do: it keeps its own date when that is
    the law's or earlier (``own_due``), and takes the law's date when it has none or a later one (``redated``)."""

    entry: DerivedDeadline
    receipt: ComputationReceipt
    rivals: tuple[Rival, ...]
    wanted: bool
    own: int | None = None
    redated: bool = False
    own_due: str | None = None
    #: The days it counts from that the letter writes with another day's weekday, when that changes its date
    #: (:func:`~ordnung.ingest.weekdays.settle_start`).
    slips: tuple[WeekdaySlip, ...] = ()

    @property
    def needs_check(self) -> bool:
        """Its to-do is "Please check": it counts from an end the letter doesn't write, from the earlier of the
        letter's two dates, or from a day whose weekday is another day's (:func:`sync_rule_items` gives each evidence
        that doesn't state its value)."""
        return END_NOT_WRITTEN in self.receipt.rule_ids or bool(self.rivals or self.slips)

    def own_receipt(self, receipt: ComputationReceipt | None) -> ComputationReceipt | None:
        """The receipt of the letter's own to-do for this duty (``receipt``: as it was computed): the law's when it
        takes the law's date, saying which date the letter's own reading gave; its own when it keeps an earlier date
        than the law's, saying the law's — the date the to-do doesn't show is never dropped silently. ``None`` when
        nothing changes."""
        law = parse_date(self.receipt.due_date)
        basis = self.entry.spec.legal_basis or "the law"
        if self.redated and law is not None:
            mine = parse_date(self.own_due)
            only, earlier = _law_shown(self.entry)
            note = (
                f"The letter gives no date for this; {fmt_date(law)} {only}"
                if mine is None
                else f"The letter's own wording gives {fmt_date(mine)} for this; by law the date is "
                f"{fmt_date(law)} {earlier}"
            )
            return self.receipt.model_copy(update={"warnings": [*self.receipt.warnings, note]})
        mine = parse_date(self.own_due)
        if receipt is None or self.own is None or law is None or mine is None or mine >= law:
            return None
        note = f"By law the date is {fmt_date(law)} ({basis}); the letter's earlier date is kept."
        if any(fmt_date(law) in warning for warning in receipt.warnings):
            return None  # its own rule already compared the two (a letter rule's receipt)
        return receipt.model_copy(update={"warnings": [*receipt.warnings, note]})


def _law_shown(entry: DerivedDeadline) -> tuple[str, str]:
    """How the receipt of a to-do that takes the law's date ends its note about it (:meth:`LawDate.own_receipt`):
    where the letter gives none, and where its own is later."""
    basis = entry.spec.legal_basis or "the law"
    return f"is the law's date ({basis}).", f"({basis}) — we show the earlier."


def _shows_the_law(receipt: ComputationReceipt | None, entry: DerivedDeadline) -> bool:
    """Whether one of the letter's own to-dos shows the date of a deadline the law adds: its receipt says so."""
    return receipt is not None and any(note.endswith(_law_shown(entry)) for note in receipt.warnings)


def law_dates(
    derived: Sequence[DerivedDeadline],
    own: Sequence[OwnDate],
    ctx: RuleContext,
    pages: Sequence[PageInput],
    *,
    postal_buffer_days: int,
) -> list[LawDate]:
    """The deadlines the law adds to a letter (``derived``: :func:`law_deadlines`), computed as
    :func:`sync_rule_items` files them, without a store — the benchmark's Ordnung condition scores the same: each
    counted by the rules engine, and from each date the letter gives for itself when it gives two
    (:func:`~ordnung.ingest.conflicts.settle_law`) and from both days when the letter writes the one it counts from
    with another day's weekday (:func:`~ordnung.ingest.weekdays.settle_start`).

    One duty, one to-do (policy 3): when one of the letter's own to-dos (``own``) asks for what a deadline asks
    (:func:`~ordnung.rules.routing.duty_match`: by its rule, its nature and the words of its title and date — not
    by whether it cites the statute), that to-do is the duty's, and the law's is not filed (``wanted`` false). Where
    the two dates agree, it is the law's date with the reading's own wording. Where they differ the earlier is kept
    and the to-do says so (:meth:`LawDate.own_receipt`): an own to-do due before the law's date keeps it when it was
    counted under the rule, or names the duty by a date of its own (not a period of its own, which is another duty's:
    the works council's week) for a deadline a letter may shorten (:func:`_stands_in`); one without a date or with a
    later one takes the law's (``redated``, the one counted under the rule first, else the first) — unless the person
    acted on it, which keeps it as it is; the law's to-do is then filed next to it, as it is next to an own to-do
    with an earlier date that doesn't stand in for it. In a recompute, the one that showed the law's date until now
    keeps it, whatever else stands in for the deadline (:attr:`OwnDate.ranks`). Each own to-do answers for one
    deadline at most, the earliest that is not later than the law's first."""
    laws = []
    taken: set[int] = set()
    scan = letter_scan(pages if derived else [])
    for entry in derived:
        rivals = law_rivals(entry.spec, pages, scan.statements)
        receipt, settled = _law_receipt(entry.spec, rivals, ctx, postal_buffer_days)
        others = tuple(rival for rival in rivals if rival.letter_date != ctx.document_date) if settled else ()
        slipped = []
        for slip in scan.starts:
            moved = moved_start(entry.spec, ctx, slip)
            if moved is None:
                continue
            spec, moved_ctx, day = moved
            other, _ = _law_receipt(spec, rivals, moved_ctx, postal_buffer_days)
            found = settle_start(receipt, other, slip, day)
            if found is not None:
                receipt = found
                slipped.append(slip)
        matches: dict[int, DutyMatch] = {}
        for index, mine in enumerate(own):
            if index in taken or entry.rule_id in mine.beside:
                continue
            how = duty_match(mine.spec, mine.rule_ids, mine.wording, entry.rule_id)
            if how is None and entry.rule_id in mine.ranks:
                how = "words"
            if how is not None:
                matches[index] = how
        covering = sorted(
            (index for index, how in matches.items() if _stands_in(own[index], how, receipt.due_date, entry)),
            key=lambda index: own[index].due or "",
        )
        redatable = sorted(
            (
                index
                for index in matches
                if (own[index].open or entry.rule_id in own[index].ranks)
                and _later_than_the_law(own[index].due, receipt.due_date)
            ),
            key=lambda index: (
                own[index].ranks.get(entry.rule_id, 1),
                not own[index].open,
                matches[index] != "rule",
                index,
            ),
        )
        keeps = bool(redatable) and own[redatable[0]].ranks.get(entry.rule_id) == 0
        if covering and not keeps:
            taken.add(covering[0])
            law = LawDate(entry, receipt, others, False, covering[0], False, own[covering[0]].due)
        elif redatable:
            taken.add(redatable[0])
            law = LawDate(entry, receipt, others, False, redatable[0], True, own[redatable[0]].due)
        else:
            law = LawDate(entry, receipt, others, True)
        laws.append(replace(law, slips=tuple(slipped)))
    return laws


def _law_receipt(
    spec: DateSpec, rivals: Sequence[Rival], ctx: RuleContext, postal_buffer_days: int
) -> tuple[ComputationReceipt, bool]:
    """The receipt of a deadline the law adds, and whether it was counted from each of the dates the letter gives for
    itself (:func:`~ordnung.ingest.conflicts.settle_law`)."""
    receipt = compute_due(spec, ctx, postal_buffer_days=postal_buffer_days)
    settled = settle_law(receipt, spec, rivals, ctx, postal_buffer_days=postal_buffer_days)
    return (receipt, False) if settled is None else (settled.receipt, True)


def _stands_in(own: OwnDate, how: DutyMatch, law: str | None, entry: DerivedDeadline) -> bool:
    """Whether the letter's own to-do for a duty (``how`` it does it: :func:`~ordnung.rules.routing.duty_match`)
    stands in for the law's to-do with its own date: it is the law's date or earlier, and it was counted under the
    rule, is the law's date, was picked by the person where Claude got another one, or — for a deadline a letter may shorten, not one of
    :data:`~ordnung.rules.routing.UNSHORTENED` — names the duty with a date of its own ("bis zum 20.12.2026
    arbeitsuchend melden"), not a period of its own: a period the rule didn't count is another duty's (the works
    council's week, § 3 KSchG), and the law's to-do is filed beside it."""
    if _later_than_the_law(own.due, law):
        return False
    if how == "rule" or own.due == law or own.picked:
        return True
    return entry.rule_id not in UNSHORTENED and own.spec.type == "fixed"


def _later_than_the_law(own: str | None, law: str | None) -> bool:
    """Whether a letter's own date for a deadline the law adds is later than the law's (or missing)."""
    return law is not None and (own is None or own > law)


def activity_message(title: str, items: Sequence[Item], party_name: str | None) -> str:
    """``Read "Tax assessment 2025" · 1 deadline, 1 payment · linked to Finanzamt Musterstadt``."""
    counts = Counter(item.kind for item in items)
    parts = [
        f"{count} {_KIND_NOUNS[kind][0] if count == 1 else _KIND_NOUNS[kind][1]}"
        for kind, count in sorted(counts.items(), key=lambda entry: list(_KIND_NOUNS).index(entry[0]))
    ]
    message = f"Read “{title}” · {', '.join(parts) if parts else 'no dates'}"
    return f"{message} · linked to {party_name}" if party_name else message


def unique(values: Sequence[str]) -> list[str]:
    """``values`` without repeats or empty strings, first occurrence kept."""
    return list(dict.fromkeys(value for value in values if value and value.strip()))


def write_plan(
    store: Store,
    *,
    document: Document,
    extraction: DocumentExtraction,
    verification: Verification,
    computed: Sequence[ComputedDate],
    links: LinkResult,
    warnings: Sequence[str],
    text_mode: Literal["text", "vision"],
    hidden_text: bool,
    full_text: str,
    today: date,
    ctx: RuleContext,
    postal_buffer_days: int,
    model_reading: DocumentExtraction | None = None,
    kind: LetterKind | None = None,
    derived: Sequence[DerivedDeadline] = (),
    trace: Span = NO_SPAN,
) -> PlanResult:
    """Write items, document facts and status, re-index search and log the activity entry.

    ``extraction`` is the reading with the person's corrections applied (:func:`with_corrections`);
    ``model_reading`` is the model's own, stored as the letter's extraction (default: ``extraction``)
    so later readings can still tell which facts the person corrected. ``kind`` is the kind the letter
    is filed as (:func:`filed_kind`; default: the reading's) and ``derived`` the deadlines the law adds
    to it (:func:`sync_rule_items`). ``today`` is the person's day; ``computed`` was computed in
    ``ctx`` with ``postal_buffer_days``. ``trace`` gets the ``plan`` step (:func:`write_items`,
    :func:`sync_rule_items`) with the status the letter ends with.
    """
    with trace.span("plan", "Plan to-dos", key="plan", stage="plan") as step:
        items = write_items(
            store,
            document.id,
            verification,
            computed,
            extraction,
            links,
            today=today,
            ctx=ctx,
            postal_buffer_days=postal_buffer_days,
            trace=step,
        )
        rule_items = sync_rule_items(
            store,
            document.model_copy(
                update={
                    "area": extraction.area,
                    "party_id": links.party.id if links.party else None,
                    "case_id": links.case.id if links.case else None,
                }
            ),
            derived,
            ctx,
            today=today,
            postal_buffer_days=postal_buffer_days,
            end_evidence=termination_evidence(extraction, verification, kind or letter_kind(extraction)),
            trace=step,
        )
    # an own to-do may have taken the date of a deadline the law adds (sync_rule_items): as stored
    items = [*(store.get_item(item.id) or item for item in items), *rule_items]
    # the stored to-dos decide: one the person confirmed, paid or dismissed was kept and needs no check
    stored = store.list_items(doc_id=document.id)
    unsure = any(needs_check(item) for item in stored)
    status: DocumentStatus = "needs_review" if unsure else "processed"
    step.set(status=status, needs_check=sum(needs_check(item) for item in items))
    stamp = now_iso()
    doc_date = parse_date(extraction.document_date)
    payment = payment_details(extraction.payment, full_text)
    read_warnings = [warning for warning in extraction.warnings if not wrongly_passed(warning, today)]
    updated = store.update_document(
        document.id,
        kind=kind or letter_kind(extraction),
        area=extraction.area,
        title=extraction.title,
        summary=extraction.summary,
        explanation=extraction.explanation,
        language=extraction.language,
        doc_date=doc_date.isoformat() if doc_date else None,
        party_id=links.party.id if links.party else None,
        case_id=links.case.id if links.case else None,
        urgency=extraction.urgency,
        text_mode=text_mode,
        key_facts=verification.key_facts,
        references=extraction.references,
        # "Read again" after the person confirmed, dated or dismissed Ordnung's own to-do: its warning stays gone
        warnings=square_gap_warnings(
            unique([*square_iban_claims(read_warnings, payment), *warnings]), stored
        ),
        tax_relevant=extraction.tax_relevant,
        tax_note=extraction.tax_note,
        remedy=extraction.remedy,
        payment=payment,
        hidden_text=hidden_text,
        status=status,
        error=None,
        ai_processed_at=stamp,
        processed_at=stamp,
        extraction=model_reading or extraction,
        text=full_text,
    )
    if any(item.recurrence for item in items):  # in the letter's context, now that it is stored
        contexts = item_contexts()
        roll_forward(store, today, contexts)
        # a later rent replaces the one it changes, and keeps its due day (ordnung.recurrence, point 9)
        settle_rents(store, today, contexts, contract_ids=[item.contract_id for item in items])
        items = [store.get_item(item.id) or item for item in items]
        step.set(rolled_forward=True)
    store.reindex_document(document.id)
    store.log_activity(
        "document.processed",
        activity_message(extraction.title, items, links.party.name if links.party else None),
        ref_type="document",
        ref_id=document.id,
        data={
            "status": status,
            "items": len(items),
            "party_id": links.party.id if links.party else None,
            "case_id": links.case.id if links.case else None,
        },
    )
    return PlanResult(document=updated, items=items)
