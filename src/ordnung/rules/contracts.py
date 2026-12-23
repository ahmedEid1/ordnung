"""Contract deadlines: when a cancellation must *arrive*, when to send it and when the contract ends.

``compute_contract`` dispatches on a :data:`~ordnung.models.ContractRegime` derived by code
(:func:`regime_for`) from the category, the other party's kind and the dates (SPEC § 21):

* ``bgb309_new`` — consumer contracts concluded from 1 March 2022 (§ 309 Nr. 9 BGB): first term ≤ 2
  years with ≤ 1 month's notice; afterwards indefinite, cancellable any day with ≤ 1 month's notice.
* ``bgb309_old`` — consumer contracts concluded before: first term ≤ 2 years, renewals ≤ 1 year,
  notice ≤ 3 months.
* ``tkg56`` — phone/internet (§ 56 TKG): after the minimum term, one month's notice any day.
* ``vvg11`` — insurance (§ 11 VVG): yearly renewal, 1–3 months' notice before the insurance year ends;
  terms over three years can be left at the end of year 3 and every later year with three months'
  notice (§ 11 Abs. 4 VVG).
* ``sgbv175`` — statutory health insurance (§ 175 Abs. 4 SGB V): 12-month lock-in, then to the end
  of the second month after the month of notice.
* ``stromgvv20`` — basic energy supply (§ 20 StromGVV/GasGVV): two weeks' notice any day.
* ``rent573c`` — tenant (§ 573c BGB): notice by the 3rd *Werktag* of a month ends the lease at the
  end of the month after next. Saturday counts as a Werktag (BGH VIII ZR 206/04); if the 3rd Werktag
  is a Saturday the Saturday is kept (the BGH left a § 193 BGB extension open — safety policy).
* ``employment622`` — employee (§ 622 BGB): four weeks to the 15th or the end of a month.
* ``bgb675h`` — a consumer's current account its terms say can be ended any time (§ 675h Abs. 1 BGB): without
  notice unless one was agreed, at most one month.
* ``as_written`` — anything else: the written terms, with low confidence. So are, with medium confidence, a parking
  space or garage let on its own whose contract states a notice (``own_let``: § 573c BGB protects tenants of a home;
  without a stated notice § 580a Abs. 1 Nr. 3 BGB gives the same dates as ``rent573c``) and an association's
  membership (``association``: its statutes count, § 39 BGB; § 309 BGB doesn't apply, § 310 Abs. 4 BGB).

Where a contract's own words leave two plans open — a garage that may be let with a home, a notice that names no end,
a year's end that may be the contract's own or an association's "Geschäftsjahr" of unknown end, a job's notice of less than four weeks that may no longer count — both are
computed, and the one whose notice must arrive first counts, with a warning that names the other's days
(:func:`_two_readings`, :func:`_compute_readings`, :func:`_plan_either_notice`). Where they tie leaving to a day of the
year or some year's end in words code doesn't understand in full (``notice_left_open``), every day they may mean is
planned (:func:`_earliest_left_open`), so a wording code doesn't know isn't taken for a later day.

Notice deadlines never move off weekends or holidays (BGH III ZR 172/04); ``safe_date`` is the last
business day on or before ``cancel_by``. ``cancel_by`` is the last day the cancellation must arrive
to reach ``earliest_exit``; it is ``None`` when the contract can be ended any day with a fixed notice
period (the exit then simply moves day by day). ``next_renewal`` is the day the contract continues
if nobody cancels in time — also for one that can be left only at the end of a year, which then runs on for a year;
``None`` means nothing locks you in.

``ContractTerms.renewal_term_months == 0`` means "continues indefinitely after the first term" (the
extraction prompt's convention): such a contract never ends by itself and, after its first term, can
be ended any day with its notice period.

A contract whose price is paid once and that states no term, renewal, end or notice (``paid_once``: a course, a trip, a
purchase) is no contract that runs on: ``bgb309_new`` and ``bgb309_old`` then give no dates (:func:`_one_off`) instead of
a right to cancel any day.

Four terms a notice period can't say (policies in :func:`_notice_day`, :func:`_ends_by_itself` and
:func:`_plan_employment`):

* ``notice_day`` — the contract's own month-end rule, "by the 10th of a month, to the end of that month".
  It is read for ``bgb309_new``, ``tkg56``, ``bgb309_old`` and ``as_written`` when the basis is the end
  of a month. The deadline is that day of the month the contract is to end in (the 29th–31st: a shorter
  month's last day); a notice period the contract states too applies as well, and the earlier deadline
  decides (the person's own notice terms replace the day: the API clears it when they are saved without
  one). The day asks for less than a month before the month's end; after a first term the law may allow
  one month from arrival instead, which a warning names when it would end the contract sooner. With an
  end date, the day means the contract needs notice (:func:`_ends_by_itself`); a first term still running
  is left by the day of its last month.
* ``notice_before_end`` — a fixed-term job whose contract lets it be ended earlier by ordinary notice
  (§ 15 Abs. 4 TzBfG): while its end date is ahead, the job is planned like an open-ended one, with at
  least § 622 Abs. 1 BGB's notice, and ends by itself on that date if the notice can't end it sooner.
  Read for a job only.
* ``notice_to`` — the notice runs to the end of a calendar quarter, half-year or year ("drei Monate zum Ende eines
  Kalendervierteljahres"), or of a business year by the month it ends in (``notice_to_month``): the contract ends on the first such day whose notice is still in time, never before a
  first term ends (:func:`_plan_calendar_ends`); a month's end or a ``notice_day`` the reading gives wins
  (:func:`_notice_end`), "any day" doesn't (:func:`_two_readings`). Read for ``as_written``, ``bgb309_old`` and
  ``employment622``, where a contract may ask that; the newer consumer rules allow a month's notice any day.
* ``notice_statutory`` — the contract names the statutory notice periods ("unter Einhaltung der gesetzlichen
  Kündigungsfristen (§ 622 BGB)", "Es gelten die gesetzlichen Kündigungsfristen"). Where a statute gives the
  person's period, that is the contract's period, as if it were stated: a job's four weeks to the 15th or the
  end of a month (§ 622 Abs. 1 BGB; the longer periods of Abs. 2 bind only the employer unless the contract
  extends them to the employee, Abs. 6 — after two years in the job, a warning says to check), a tenant's notice
  by the 3rd Werktag for the end of the month after next (§ 573c Abs. 1 BGB, which the lease rule applies
  anyway). There is then no "not found" warning, and a note says the contract names them
  (:data:`_STATUTORY_NOTE`). A period the contract states as a number wins. The consumer, phone and
  insurance rules only cap what a contract may ask (§ 309 Nr. 9 BGB, § 56 TKG, § 11 VVG): no statute gives
  those contracts a period of their own, so the term changes nothing there, and a missing period is assumed
  at the cap as before.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from datetime import date, timedelta
from itertools import chain, count
from typing import Final, Literal

from ordnung.contract_words import NoticeTo
from ordnung.models import (
    ComputationReceipt,
    Confidence,
    ContractCategory,
    ContractComputation,
    ContractRegime,
    ContractTerms,
    NoticeBasis,
    NoticeUnit,
)
from ordnung.rules import calendar_de, catalog
from ordnung.rules.deadlines import (
    POSTAL_BUFFER_DAYS,
    RuleContext,
    Trace,
    check_partial_holidays,
    check_regional_holidays,
    parse_date,
    plan_send_by,
)
from ordnung.rules.explain import (
    contract_closed_sentence,
    contract_exit_sentence,
    contract_fixed_end_sentence,
    contract_open_sentence,
    contract_term_sentence,
    fmt_date,
    fmt_period,
    month_name,
    notice_phrase,
    ordinal,
)
from ordnung.rules.periods import add_months, add_period, days_in_month, latest_receipt_for

SendChannelKind = Literal[
    "online_button", "email", "fax", "letter", "registered_letter", "in_person", "portal"
]

#: First conclusion day under the new § 309 Nr. 9 BGB (Art. 229 § 60 EGBGB).
NEW_CONSUMER_LAW_FROM: Final = date(2022, 3, 1)
#: Higher additional contributions from this day: an insurer that tells its members only later than the month before
#: can't hold a late switch against them (§ 175 Abs. 4 S. 7, 8 SGB V, in force since 18 Dec 2026).
LATE_NOTICE_KEEPS_SWITCH_FROM: Final = date(2027, 1, 1)

#: What a membership of an association may be read as (``ContractTerms.association``).
_ASSOCIATION_CATEGORIES = ("membership", "gym", "other")
_SAME_DAY_CHANNELS = ("email", "fax", "portal", "in_person")
_SIGNED_LETTER_CHANNELS = ("letter", "registered_letter", "in_person")

_REGIME_RULE: dict[ContractRegime, str] = {
    "bgb309_new": "bgb_309_9_new",
    "bgb309_old": "bgb_309_9_old",
    "tkg56": "tkg_56",
    "vvg11": "vvg_11",
    "sgbv175": "sgbv_175",
    "stromgvv20": "stromgvv_20",
    "rent573c": "bgb_573c",
    "employment622": "bgb_622",
    "bgb675h": "bgb_675h",
    "as_written": "contract_as_written",
}

_REGIME_NOTE: dict[ContractRegime, str] = {
    "bgb309_new": "After the first term the contract only continues indefinitely, and you can then cancel "
    "any day with at most one month's notice (§ 309 Nr. 9 BGB).",
    "bgb309_old": "For contracts from before March 2022, renewals of up to a year and notice of up to three "
    "months are allowed (§ 309 Nr. 9 BGB, old version).",
    "tkg56": "After the minimum term you can cancel any day with one month's notice, at no cost "
    "(§ 56 Abs. 3, 4 TKG).",
    "vvg11": "Insurance renews for at most a year at a time; notice must be 1–3 months before the insurance "
    "year ends (§ 11 VVG).",
    "sgbv175": "Switching insurer? Just join the new one: its notice to your current insurer replaces your "
    "own cancellation (§ 175 Abs. 2, 4 SGB V).",
    "stromgvv20": "Text form (e.g. email) is enough; you need a new supplier from the end date "
    "(§ 20 StromGVV/GasGVV).",
    "rent573c": "Notice on a flat needs a hand-signed letter; email or fax is not valid (§ 568 BGB).",
    "employment622": "Notice of employment needs a hand-signed letter; email is not valid (§ 623 BGB).",
    "bgb675h": "A current account can be closed any time; a notice period of more than a month is void "
    "(§ 675h Abs. 1 BGB). Move your standing orders and direct debits first — the bank must help you switch "
    "(§ 20 ZKG).",
    "as_written": "These dates follow the contract's own terms — please check them against the contract.",
}


@dataclass(frozen=True)
class Notice:
    """A notice period, e.g. one month or two weeks."""

    amount: int
    unit: NoticeUnit

    @property
    def text(self) -> str:
        """``one month``, ``2 weeks`` …"""
        return fmt_period(self.amount, self.unit)

    @property
    def phrase(self) -> str:
        """``one month's notice``, ``2 weeks' notice`` …"""
        return notice_phrase(self.text)

    def deadline(self, end: date) -> date:
        """Last day notice can arrive for the contract to end at the end of ``end``."""
        return latest_receipt_for(end, self.amount, self.unit)

    def exit_after(self, arrival: date) -> date:
        """Last day of the contract when notice arrives on ``arrival``."""
        return add_period(arrival, self.amount, self.unit)[0]


@dataclass(frozen=True)
class _ProbationNotice(Notice):
    """A job's written notice of less than four weeks while its probation period may still run (``until``, § 622
    Abs. 3 BGB): it counts for a notice that arrives by then, a later one needs four weeks (§ 622 Abs. 1 BGB)."""

    until: date

    @property
    def phrase(self) -> str:
        """``two weeks' notice (four weeks if it arrives after Wed 30 Sep 2026)``"""
        return f"{super().phrase} (four weeks if it arrives after {fmt_date(self.until)})"

    def deadline(self, end: date) -> date:
        """Last day notice can arrive: the written period's, or — after ``until`` — the four weeks', at least
        ``until`` itself."""
        return min(super().deadline(end), max(self.until, FOUR_WEEKS.deadline(end)))


#: No notice at all: a current account (§ 675h Abs. 1 BGB, :func:`_plan_payment_account`).
NO_NOTICE: Final = Notice(0, "days")
ONE_MONTH: Final = Notice(1, "months")
THREE_MONTHS: Final = Notice(3, "months")
TWO_WEEKS: Final = Notice(2, "weeks")
FOUR_WEEKS: Final = Notice(4, "weeks")
#: The longest probation period in which a job may be left with less than four weeks' notice (§ 622 Abs. 3 BGB).
PROBATION_MONTHS: Final = 6


@dataclass(frozen=True)
class DayOfMonth:
    """A contract's own month-end rule (``ContractTerms.notice_day``): a cancellation that arrives by ``day``
    of a month ends the contract at the end of that month ("bis zum 10. eines Monats zum Monatsende"). A
    notice period the contract states too (``notice``, as the regime limits it) applies as well: the earlier
    deadline decides."""

    day: int
    notice: Notice | None = None

    @property
    def text(self) -> str:
        """``the 10th of the month``; with a notice period too, ``10 days' notice by the 10th of the month``"""
        by_day = f"the {ordinal(self.day)} of the month"
        return f"{self.notice.phrase} by {by_day}" if self.notice else by_day

    @property
    def phrase(self) -> str:
        """``notice by the 10th of the month``, ``10 days' notice by the 10th of the month``"""
        return self.text if self.notice else f"notice by {self.text}"

    def deadline(self, end: date) -> date:
        """Last day notice can arrive for the contract to end at the end of ``end``: ``day`` of ``end``'s month,
        or of the month before when ``end`` comes first (the 29th–31st: a shorter month's last day) — or the
        notice period's deadline, when that comes first."""
        on = end.replace(day=min(self.day, days_in_month(end.year, end.month)))
        if on > end:
            before = end_of_month(end.year, end.month - 1)
            on = before.replace(day=min(self.day, before.day))
        return min(on, self.notice.deadline(end)) if self.notice else on


@dataclass
class _Plan:
    """What a regime planner found; ``compute_contract`` turns it into a ContractComputation."""

    kind: Literal["term", "open", "exit", "none"]
    earliest_exit: date | None = None
    cancel_by: date | None = None
    current_term_end: date | None = None
    next_renewal: date | None = None
    arrival: date | None = None
    notice: Notice | None = None
    missed: date | None = None
    renews: bool = True
    detail: str | None = None
    reason: str = ""
    #: A fixed-term job's end date: it ends by itself then if no notice ends it sooner.
    fixed_end: date | None = None


@dataclass(frozen=True)
class _DayOfYear:
    """A day of the year that a contract's words on leaving may mean (:func:`_earliest_left_open`): the day it ends
    (``ends``), or the last one to give notice by."""

    month: int
    day: int
    ends: bool

    def on(self, year: int) -> date:
        return date(year, self.month, min(self.day, days_in_month(year, self.month)))


@dataclass(frozen=True)
class _Inputs:
    terms: ContractTerms
    today: date
    region: str | None
    arrival: date
    start: date | None
    end: date | None
    origin: date | None
    named: _DayOfYear | None = None


def contract_origin(terms: ContractTerms) -> date | None:
    """Day the contract arose: ``concluded_date``, else ``start_date`` (``None`` if both are missing)."""
    return parse_date(terms.concluded_date) or parse_date(terms.start_date)


def regime_for(terms: ContractTerms) -> ContractRegime:
    """Which cancellation regime applies, derived by code from category, party kind and dates."""
    if terms.category == "rent":
        return "as_written" if terms.own_let and _written_notice(terms) is not None else "rent573c"
    if terms.category == "employment":
        return "employment622"
    if terms.category in ("energy", "gas") and terms.is_basic_supply:
        return "stromgvv20"
    if terms.category == "insurance":
        return "sgbv175" if terms.party_kind == "health_insurer" else "vvg11"
    if terms.category == "bank" and terms.is_consumer and terms.notice_basis == "any_time":
        # a current account ("jederzeit kündigen"): a payment services framework contract (§ 675h BGB) —
        # other bank contracts (savings, loans, deposits) follow their terms
        return "bgb675h"
    if not terms.is_consumer or terms.category == "bank":
        return "as_written"
    if terms.category in ("mobile", "internet"):
        return "tkg56"
    if terms.association and terms.category in _ASSOCIATION_CATEGORIES:
        return "as_written"
    origin = contract_origin(terms)
    if origin is None:
        return "as_written"
    return "bgb309_new" if origin >= NEW_CONSUMER_LAW_FROM and not _maybe_old(terms) else "bgb309_old"


def _maybe_old(terms: ContractTerms) -> bool:
    """A contract that started in the first half-year of the new law, whose conclusion date is missing and whose terms
    renew it for months, or renew it with a notice of more than a month: it may well have been concluded before
    1 March 2022, when those terms are valid. One that renews by the month with a month's notice asks nothing the new
    law forbids."""
    start = parse_date(terms.start_date)
    renewal = terms.renewal_term_months or 0
    written = _written_notice(terms)
    return (
        parse_date(terms.concluded_date) is None
        and renewal >= 1
        and (renewal > 1 or (written is not None and _longer_than_a_month(written)))
        and start is not None
        and NEW_CONSUMER_LAW_FROM <= start < add_months(NEW_CONSUMER_LAW_FROM, 6)
    )


def _longer_than_a_month(notice: Notice) -> bool:
    """More than a month whatever month it is counted in (31 days are none)."""
    return notice.amount > {"months": 1, "weeks": 4}.get(notice.unit, 31)


def term_end(start: date, months: int) -> date:
    """Last day of a term of ``months`` that starts at the beginning of ``start`` (§§ 187 II, 188 II BGB)."""
    return add_period(start, months, "months", mode="day_start")[0]


def end_of_month(year: int, month: int) -> date:
    """Last day of ``month`` in ``year``; months beyond 12 roll into the following years."""
    year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
    return date(year, month, days_in_month(year, month))


def third_werktag(year: int, month: int, region: str | None) -> date:
    """3rd *Werktag* (Mon–Sat, not a public holiday) of a month — the § 573c BGB grace period."""
    return calendar_de.add_werktage(date(year, month, 1) - timedelta(days=1), 3, region)


def _written_notice(terms: ContractTerms) -> Notice | None:
    if terms.notice_value is None or terms.notice_unit is None:
        return None
    return Notice(terms.notice_value, terms.notice_unit)


def _notice_day(terms: ContractTerms) -> DayOfMonth | None:
    """The contract's day of the month for notice, when its basis is the end of a month — with the notice
    period it states too, if any: both apply, so the earlier deadline decides. Neither wins over the other,
    since a misreading can put either in the other's place ("bis zum 10." read as 10 days' notice); the
    person's own notice terms replace the day in the data instead, unless they give one too
    (``api/routes/contracts.py``)."""
    if terms.notice_day is None or terms.notice_basis != "end_of_month":
        return None
    return DayOfMonth(terms.notice_day, _written_notice(terms))


def _notice_end(terms: ContractTerms) -> NoticeTo | None:
    """The calendar end the contract's notice runs to, unless the reading itself gives another day (a month's end, a
    day of the month): the words were found by code, and that basis is never the later one. One that says "any day"
    gives no day at all, so both then count (:func:`_two_readings`)."""
    if terms.notice_basis in ("any_time", "end_of_month") or terms.notice_day is not None:
        return None
    return terms.notice_to


def _shorter(a: Notice, b: Notice, reference: date) -> Notice:
    """The shorter of two notice periods (the one whose deadline for ``reference`` is later)."""
    return a if a.deadline(reference) >= b.deadline(reference) else b


#: Days by which a period of days or weeks may ask for more than the months the law allows and still mean the same
#: ("30 Tage" for a month: two days more before the end of February).
_NEARLY = timedelta(days=3)


def _nearly_equal(written: Notice, cap: Notice, reference: date) -> bool:
    """Whether a longer period of days or weeks means the months the law allows (:data:`_NEARLY`): the earlier of
    the two days is then shown, since the clause may well be valid."""
    return written.unit != "months" and cap.deadline(reference) - written.deadline(reference) <= _NEARLY


def _limit(
    trace: Trace, written: Notice, cap: Notice, reference: date, rule_id: str, *, term_end_day: bool
) -> Notice:
    """``written`` limited by the statutory maximum ``cap`` (with a warning when it is longer)."""
    notice = _shorter(written, cap, reference)
    if term_end_day and notice != written and _nearly_equal(written, cap, reference):
        trace.warnings.append(
            f"Your contract's {written.text} are a little longer here than the {cap.text} the law allows at most "
            f"({catalog.citation(rule_id)}: {fmt_date(cap.deadline(reference))}), so we used your contract's day, which "
            "is earlier."
        )
        return written
    if notice != written:
        advice = (
            f" Cancelling by {fmt_date(written.deadline(reference))}, as the contract says, avoids any argument."
            if term_end_day
            else ""
        )
        trace.warnings.append(
            f"Your contract asks for {notice_phrase(written.text)}, but the law allows at most {cap.text} "
            f"({catalog.citation(rule_id)}), so we used {cap.text}.{advice}"
        )
    return notice


#: The note on the dates of a contract that names the statutory notice periods (``notice_statutory``), for the
#: regimes where a statute gives the person's period (module policy).
_STATUTORY_NOTE: dict[ContractRegime, str] = {
    "employment622": "Your contract names the statutory notice periods: for you, four weeks to the 15th or the "
    "end of a month (§ 622 Abs. 1 BGB). The longer periods of § 622 Abs. 2 BGB bind only your employer, "
    "unless your contract extends them to you (§ 622 Abs. 6 BGB).",
    "rent573c": "Your lease names the statutory notice periods: as the tenant, notice by the 3rd working day of "
    "a month ends it at the end of the month after next (§ 573c Abs. 1 BGB). The longer periods for the "
    "landlord don't bind you.",
}


#: The web's contract card reads this warning's start (``NOTICE_ASSUMED`` in ``web/src/features/contracts/model.ts``)
#: to ask "Please check" and offer "Add notice period".
_MISSING_NOTICE = (
    "The contract's notice period wasn't found; we assumed the longest the law allows, which gives the "
    "earliest date."
)


def _capped_notice(trace: Trace, terms: ContractTerms, cap: Notice, reference: date, rule_id: str) -> Notice:
    """Written notice limited by a statutory maximum; the maximum when the contract states none."""
    written = _written_notice(terms)
    if written is None:
        trace.soft(_MISSING_NOTICE)
        return cap
    return _limit(trace, written, cap, reference, rule_id, term_end_day=True)


def _first_reachable(candidates: Iterator[tuple[date, date]], today: date) -> tuple[date, date]:
    """First ``(exit, deadline)`` pair whose deadline has not passed (candidates grow without bound)."""
    return next((exit_day, deadline) for exit_day, deadline in candidates if deadline >= today)


def _term_chain(first_end: date, renewal_months: int, notice: Notice) -> Iterator[tuple[date, date]]:
    end = first_end
    while True:
        yield end, notice.deadline(end)
        end = term_end(end + timedelta(days=1), renewal_months)


def _deadline_step(trace: Trace, exit_day: date, notice: Notice | DayOfMonth, deadline: date) -> None:
    trace.step(
        f"To end the contract on {fmt_date(exit_day)} with {notice.phrase}, it must arrive by {fmt_date(deadline)}",
        deadline,
        "bgb_188" if isinstance(notice, Notice) else "contract_as_written",
    )


def _plan_chain(
    trace: Trace, inp: _Inputs, first_end: date, renewal_months: int, notice: Notice, *, renews: bool
) -> _Plan:
    """Fixed terms that renew: the first term end whose notice deadline is still ahead."""
    exit_day, deadline = _first_reachable(_term_chain(first_end, renewal_months, notice), inp.today)
    current = next(end for end, _ in _term_chain(first_end, renewal_months, notice) if end >= inp.today)
    plan = _Plan(
        "term",
        earliest_exit=exit_day,
        cancel_by=deadline,
        current_term_end=current,
        next_renewal=current + timedelta(days=1),
        renews=renews,
    )
    if current != exit_day:
        plan.missed = notice.deadline(current)
        trace.step(
            f"The deadline for the term ending {fmt_date(current)} was {fmt_date(plan.missed)}",
            plan.missed,
            "notice_no_shift",
        )
    _deadline_step(trace, exit_day, notice, deadline)
    return plan


def _plan_open(trace: Trace, inp: _Inputs, notice: Notice, *, minimum_term_end: date | None = None) -> _Plan:
    """Contracts that can be ended any day with ``notice`` (counted from the expected arrival).

    With a ``minimum_term_end`` still running, the notice is counted from arrival (the consumer-friendly
    reading), but never ends on or before the minimum term's end; the provider-friendly reading —
    counting only after the minimum term — is shown as a warning (legal research verdict on § 56 TKG).
    """
    exit_day = notice.exit_after(inp.arrival)
    trace.step(
        f"If it arrives by {fmt_date(inp.arrival)}, the contract ends {notice.text} later, on {fmt_date(exit_day)}",
        exit_day,
        "bgb_188",
    )
    running = minimum_term_end if minimum_term_end and minimum_term_end >= inp.today else None
    if running is not None:
        after_term = notice.exit_after(running + timedelta(days=1))
        if exit_day <= running:
            trace.soft(
                f"Counted from arrival, the notice would end inside the minimum term, so we used "
                f"{fmt_date(after_term)} — get advice if an earlier end matters."
            )
            exit_day = after_term
        else:
            trace.warnings.append(
                f"Some providers count the notice only from the end of the minimum term; then the contract "
                f"would end on {fmt_date(after_term)}."
            )
    return _Plan(
        "open",
        earliest_exit=exit_day,
        arrival=inp.arrival,
        notice=notice,
        current_term_end=running,
        next_renewal=running + timedelta(days=1) if running else None,
    )


def _plan_month_ends(trace: Trace, inp: _Inputs, notice: Notice | DayOfMonth) -> _Plan:
    """Contracts that can be ended at the end of any month with ``notice`` (or by the contract's day of it)."""

    def candidates() -> Iterator[tuple[date, date]]:
        month = inp.today.month
        while True:
            end = end_of_month(inp.today.year, month)
            yield end, notice.deadline(end)
            month += 1

    exit_day, deadline = _first_reachable(candidates(), inp.today)
    _deadline_step(trace, exit_day, notice, deadline)
    detail = f"{notice.text}, as the contract says" if isinstance(notice, DayOfMonth) else None
    return _Plan("exit", earliest_exit=exit_day, cancel_by=deadline, detail=detail)


#: Every how many months such an end comes, the month of the first one in a year, and its name.
_CALENDAR_ENDS: Final[dict[NoticeTo, tuple[int, int, str]]] = {
    "quarter": (3, 3, "the end of a calendar quarter"),
    "half_year": (6, 6, "the end of a calendar half-year"),
    "mid_year": (12, 6, "30 June of a year"),
    "calendar_year": (12, 12, "the end of a calendar year"),
    "year_end": (12, 12, "the end of a calendar year"),
    "year": (12, 12, "the end of a calendar year"),
    "business_year": (12, 12, "the end of a calendar year"),
}


def _calendar_end(terms: ContractTerms, to: NoticeTo) -> tuple[int, int, str]:
    """The months between two such ends, the month of a year's first one, and its name: a business year's is the month
    its words give (``notice_to_month``), or the calendar year's where they give none."""
    if to != "business_year" or terms.notice_to_month is None:
        return _CALENDAR_ENDS[to]
    last = end_of_month(2027, terms.notice_to_month)
    return 12, last.month, f"the end of its business year ({last.day} {month_name(last)})"


def _plan_calendar_ends(
    trace: Trace, inp: _Inputs, notice: Notice, to: NoticeTo, first_end: date | None = None
) -> _Plan:
    """Contracts whose notice runs to the end of a calendar quarter, half-year or year (``notice_to``): the first
    such day whose notice can still arrive, none before the contract starts or its first term ends. A contract that can
    be left once a year runs on for a year from the day after (``next_renewal``); a job is no such decision."""
    months, first, whose = _calendar_end(inp.terms, to)
    if to == "business_year" and inp.terms.notice_to_month is None:
        trace.hard(
            "The contract's notice runs to the end of a business year (Geschäftsjahr), but we couldn't find when that "
            "year ends. We counted with the calendar year — please check it in the contract or its rules."
        )
    earliest = max(day for day in (inp.today, inp.start, first_end) if day is not None)

    def candidates() -> Iterator[tuple[date, date]]:
        month = next(month for month in range(first, 25, months) if month >= earliest.month)
        while True:
            end = end_of_month(earliest.year, month)
            if to == "business_year" and end.day == 29:
                end = end.replace(day=28)  # "endet am 28.02.": the earlier day in a leap year too
            yield end, notice.deadline(end)
            month += months

    exit_day, deadline = _first_reachable(candidates(), inp.today)
    trace.step(
        f"The contract can be ended at {whose}, with {notice.phrase}",
        None,
        "contract_as_written",
    )
    _deadline_step(trace, exit_day, notice, deadline)
    once_a_year = months == 12 and inp.terms.category != "employment"
    renewal = exit_day + timedelta(days=1) if once_a_year else None
    return _Plan("exit", earliest_exit=exit_day, cancel_by=deadline, next_renewal=renewal)


def _plan_day_of_year(
    trace: Trace, inp: _Inputs, notice: Notice, named: _DayOfYear, first_end: date | None
) -> _Plan:
    """One reading of a day the contract's words leave open: every year the contract can end on it (or the day before,
    where it is a month's first), or notice counts until it, for the first 31 December that leaves the notice period.
    Never before a first term ends: until then, notice counts until the last such day before its end."""
    earliest = max(day for day in (inp.today, inp.start, first_end) if day is not None)

    def candidates() -> Iterator[tuple[date, date]]:
        year = inp.today.year
        while True:
            day = named.on(year)
            if named.ends:
                before = day - timedelta(days=1)
                yield from ((end, notice.deadline(end)) for end in ([before, day] if day.day == 1 else [day]))
            else:
                yield next(end for y in count(year) if notice.deadline(end := date(y, 12, 31)) >= day), day
            year += 1

    pairs: Iterator[tuple[date, date]] = (pair for pair in candidates() if pair[0] >= earliest)
    if first_end is not None and not named.ends:
        last = notice.deadline(first_end)
        by = max(day for year in (last.year - 1, last.year) if (day := named.on(year)) <= last)
        pairs = chain([(first_end, by)], pairs)
    exit_day, deadline = _first_reachable(pairs, inp.today)
    if named.ends:
        _deadline_step(trace, exit_day, notice, deadline)
    else:
        trace.step(
            f"Read as the last day to give notice, {fmt_date(deadline)} is the day it must arrive by",
            deadline,
            "contract_as_written",
        )
    return _Plan(
        "exit", earliest_exit=exit_day, cancel_by=deadline, next_renewal=exit_day + timedelta(days=1)
    )


def _unknown(trace: Trace, reason: str) -> _Plan:
    trace.hard(reason)
    return _Plan("none", reason=reason)


# ---------------------------------------------------------------------------------------- regimes


def _initial_end(trace: Trace, inp: _Inputs, max_months: int | None) -> date | None:
    """End of the first term: the end date, else start + term (capped at ``max_months`` with a warning)."""
    months = inp.terms.initial_term_months
    if inp.end is not None:
        return inp.end
    if inp.start is None or months is None:
        return None
    if max_months is not None and months > max_months:
        trace.soft(
            f"A first term of {months} months is longer than the law allows ({max_months}); we used "
            f"{max_months} months, which gives the earlier date — get advice if it matters."
        )
        months = max_months
    end = term_end(inp.start, months)
    trace.step(f"The first term runs from {fmt_date(inp.start)} to {fmt_date(end)}", end, "bgb_187_2")
    return end


def _plan_first_term(
    trace: Trace,
    inp: _Inputs,
    first_end: date,
    notice: Notice | DayOfMonth,
    after: Callable[[date | None], _Plan],
) -> _Plan:
    """A first term ending ``first_end`` (left with ``notice``), then indefinite: ``after`` plans that part,
    given the first term's end while it still runs (its deadline has passed), else ``None``."""
    if first_end < inp.today:
        return after(None)
    deadline = notice.deadline(first_end)
    if deadline < inp.today:
        trace.step(
            f"The deadline to leave when the first term ends was {fmt_date(deadline)}",
            deadline,
            "notice_no_shift",
        )
        return after(first_end)
    _deadline_step(trace, first_end, notice, deadline)
    return _Plan(
        "term",
        earliest_exit=first_end,
        cancel_by=deadline,
        current_term_end=first_end,
        next_renewal=first_end + timedelta(days=1),
        renews=False,
    )


def _plan_month_day(trace: Trace, inp: _Inputs, day: DayOfMonth, rule_id: str) -> _Plan:
    """``bgb309_new`` and ``tkg56`` after the first term (or without one): the contract's own day of the month
    (with its notice period too, limited to one month).

    It asks for less than a month before the month's end, so its dates stand. Where the contract continued
    after a fixed first term, the law may instead let a cancellation end it one month after it arrives — not
    settled for a contract open-ended from the start — so the dates keep the contract's own rule, and a
    hedged warning names the end one month after arrival when that would come sooner."""
    plan = _plan_month_ends(trace, inp, day)
    sooner = ONE_MONTH.exit_after(inp.arrival)
    if plan.earliest_exit is not None and sooner < plan.earliest_exit:
        trace.warnings.append(
            f"If the contract continued after a fixed first term, the law may let a cancellation that arrives "
            f"by {fmt_date(inp.arrival)} end it one month later, on {fmt_date(sooner)} "
            f"({catalog.citation(rule_id)}); the contract's date avoids any argument."
        )
    return plan


def _plan_minimum_term(trace: Trace, inp: _Inputs, regime: ContractRegime) -> _Plan:
    """``bgb309_new`` and ``tkg56``: a first term, then indefinite with ≤ 1 month's notice any day — or at a
    month's end by the contract's own day of the month (:func:`_notice_day`, :func:`_plan_month_day`)."""
    old_contract = inp.origin is not None and inp.origin < NEW_CONSUMER_LAW_FROM
    cap, cap_rule = (THREE_MONTHS, "bgb_309_9_old") if old_contract else (ONE_MONTH, "bgb_309_9_new")
    rule_id = _REGIME_RULE[regime]
    if inp.terms.renewal_term_months:
        trace.warnings.append(
            f"The contract mentions renewals of {inp.terms.renewal_term_months} months; by law it only "
            f"continues indefinitely after the first term ({catalog.citation(rule_id)})."
        )
    written = _written_notice(inp.terms)
    day = _notice_day(inp.terms)
    if written is None and day is None:
        trace.soft(_MISSING_NOTICE)

    def after(running: date | None) -> _Plan:
        limited = (
            _limit(trace, written, ONE_MONTH, inp.today, rule_id, term_end_day=False) if written else None
        )
        if day is not None:  # a month whose day is still ahead ends after the first term: its day has passed
            return _plan_month_day(trace, inp, replace(day, notice=limited), rule_id)
        return _plan_open(trace, inp, limited or ONE_MONTH, minimum_term_end=running)

    first_end = _initial_end(trace, inp, 24)
    if first_end is None and inp.terms.initial_term_months:
        return _unknown(trace, "We need the start date to tell whether the minimum term is over.")
    if first_end is None and _term_unread(inp):
        return _unknown(
            trace,
            "The contract can be left at the end of its term, but its length wasn't found: add the minimum term or "
            "the end date.",
        )
    if first_end is None or first_end < inp.today:
        return after(None)
    _signed_earlier_note(trace, inp.terms, first_end)
    limited = _limit(trace, written, cap, first_end, cap_rule, term_end_day=True) if written else None
    if day is not None:
        return _plan_first_term(trace, inp, first_end, replace(day, notice=limited), after)
    return _plan_first_term(trace, inp, first_end, limited or cap, after)


def _signed_earlier_note(trace: Trace, terms: ContractTerms, first_end: date) -> None:
    """The first 24 months count from the day the contract was concluded, not from the day the service started
    (BGH, 08.01.2026, III ZR 8/25): said when that ends them a month or more before the company's own date, which
    stays the date shown. An extension counts from its own conclusion (BGH III ZR 61/24): the clear ones are left out
    (started after those 24 months, or ending later than 24 months after the start), the first words cover the rest."""
    signed, start = parse_date(terms.concluded_date), parse_date(terms.start_date)
    if signed is None or start is None or signed >= start:
        return
    limit = term_end(signed, 24)
    if start <= limit and add_months(limit, 1) <= first_end <= term_end(start, 24):
        trace.soft(
            "If you haven't extended this contract, its first 24 months count from the day you signed, not from the day "
            f"the service started (BGH III ZR 8/25), so they end on {fmt_date(limit)}. After that you can "
            "probably leave with one month's notice — get advice if the company insists on its later date."
        )


def _term_unread(inp: _Inputs) -> bool:
    """A notice "to the end of the term" (or by a day of the month never: that has its own basis) without the term:
    a first term may still run — at most two years from the start (§ 309 Nr. 9 lit. a BGB, § 56 Abs. 1 TKG), so an
    older contract is past it."""
    return inp.terms.notice_basis == "end_of_term" and (
        inp.start is None or term_end(inp.start, 24) >= inp.today
    )


def _renewing_notice(trace: Trace, inp: _Inputs, regime: ContractRegime, reference: date) -> Notice | None:
    if regime == "as_written":
        return _written_notice(inp.terms)
    return _capped_notice(trace, inp.terms, THREE_MONTHS, reference, _REGIME_RULE[regime])


def _insurance_first_end(trace: Trace, inp: _Inputs) -> tuple[date | None, bool]:
    """First insurance-year end for ``vvg11`` and whether it is the § 11 Abs. 4 VVG exit.

    A contract for more than three years (by its term or by its end date) can be left at the end of
    the third and every later year with three months' notice, so year 3 comes first. The start is
    derived from the end date and the term when only those are known.
    """
    months, start, end = inp.terms.initial_term_months, inp.start, inp.end
    if start is None and end is not None and months is not None:
        start = add_months(end + timedelta(days=1), -months)
    if start is not None and (
        (months is not None and months > 36) or (end is not None and end > term_end(start, 36))
    ):
        trace.warnings.append(
            "Insurance contracts longer than three years can be cancelled at the end of the third and every "
            "later year with three months' notice (§ 11 Abs. 4 VVG); the dates use that right."
        )
        third_year = term_end(start, 36)
        trace.step(f"The third insurance year ends {fmt_date(third_year)}", third_year, "vvg_11")
        return third_year, True
    if end is not None:
        return end, False
    if months is None:
        trace.soft("The insurance year wasn't found; we assumed it runs a year from the start date.")
        months = 12
    if start is None:
        return None, False
    first_end = term_end(start, months)
    trace.step(f"The first term runs from {fmt_date(start)} to {fmt_date(first_end)}", first_end, "bgb_187_2")
    return first_end, False


def _plan_payment_account(trace: Trace, inp: _Inputs) -> _Plan:
    """``bgb675h``: a current account can be ended any time — without notice unless one was agreed, and an
    agreed one counts for at most a month (§ 675h Abs. 1 BGB)."""
    written = _written_notice(inp.terms)
    if written is not None and written.amount > 0:
        return _plan_open(
            trace, inp, _limit(trace, written, ONE_MONTH, inp.today, "bgb_675h", term_end_day=False)
        )
    trace.step(
        f"A current account can be closed any time, without notice unless one was agreed: a cancellation that "
        f"arrives by {fmt_date(inp.arrival)} ends it then",
        inp.arrival,
        "bgb_675h",
    )
    return _Plan("open", earliest_exit=inp.arrival, arrival=inp.arrival, notice=NO_NOTICE)


def _plan_renewing_by_day(trace: Trace, inp: _Inputs, regime: ContractRegime, day: DayOfMonth) -> _Plan:
    """``bgb309_old`` and ``as_written`` by the contract's own day of the month (with its notice period too, as
    the regime limits it): at a month's end, once a first term still running has ended."""
    if day.notice is not None:
        day = replace(day, notice=_renewing_notice(trace, inp, regime, inp.today))
    first_end = _initial_end(trace, inp, 24 if regime == "bgb309_old" else None)
    if first_end is None or first_end < inp.today:
        return _plan_month_ends(trace, inp, day)
    # once the first term's deadline has passed, the next month end whose deadline is ahead lies beyond it
    return _plan_first_term(trace, inp, first_end, day, lambda _: _plan_month_ends(trace, inp, day))


def _plan_renewing(trace: Trace, inp: _Inputs, regime: ContractRegime) -> _Plan:
    """``bgb309_old``, ``vvg11`` and ``as_written``: fixed terms that renew."""
    terms = inp.terms
    to = _notice_end(terms)
    if inp.named is not None or (to is not None and regime != "vvg11"):
        notice = _renewing_notice(trace, inp, regime, inp.today)
        if notice is not None:
            first_end = _initial_end(trace, inp, {"bgb309_old": 24, "vvg11": 36}.get(regime))
            if inp.named is not None:
                return _plan_day_of_year(trace, inp, notice, inp.named, first_end)
            assert to is not None
            return _plan_calendar_ends(trace, inp, notice, to, first_end)
    if terms.notice_basis in ("any_time", "end_of_month") and regime != "vvg11":
        day = _notice_day(terms)
        if day is not None:
            return _plan_renewing_by_day(trace, inp, regime, day)
        notice = _renewing_notice(trace, inp, regime, inp.today)
        if notice is None:
            return _unknown(trace, "The contract's notice period is missing.")
        if terms.notice_basis == "any_time":
            return _plan_open(trace, inp, notice)
        return _plan_month_ends(trace, inp, notice)
    long_insurance = False
    if regime == "vvg11":
        first_end, long_insurance = _insurance_first_end(trace, inp)
    else:
        first_end = _initial_end(trace, inp, 24 if regime == "bgb309_old" else None)
    if first_end is None:
        return _unknown(trace, "We need the contract's start date and term to compute the deadline.")
    # § 11 Abs. 4 VVG: the exit after year 3 always takes three months' notice.
    notice = THREE_MONTHS if long_insurance else _renewing_notice(trace, inp, regime, first_end)
    if notice is None:
        return _unknown(trace, "The contract's notice period is missing.")
    renewal = 12 if long_insurance else terms.renewal_term_months
    if renewal == 0 and regime != "vvg11":
        return _plan_first_term(
            trace,
            inp,
            first_end,
            notice,
            lambda running: _plan_open(trace, inp, notice, minimum_term_end=running),
        )
    if regime == "as_written":
        if renewal is None:
            if notice.deadline(first_end) < inp.today:
                return _unknown(
                    trace, "The contract's renewal terms are missing, so the next deadline is unknown."
                )
            trace.warnings.append("We couldn't find how the contract continues after this term — check it.")
            return _plan_chain(trace, inp, first_end, 12, notice, renews=False)
        return _plan_chain(trace, inp, first_end, renewal, notice, renews=True)
    if renewal is None:
        trace.soft("The renewal period wasn't found; we assumed one year, the longest allowed.")
        renewal = 12
    elif renewal == 0:
        trace.soft(
            "The insurance continues indefinitely; it can then be cancelled for the end of each insurance "
            "period (§ 11 Abs. 2 VVG) — we assumed yearly periods (§ 12 VVG)."
        )
        renewal = 12
    elif renewal > 12:
        trace.soft(
            f"Renewals of {renewal} months are longer than the law allows (one year); we used one year — get "
            "advice if it matters."
        )
        renewal = 12
    return _plan_chain(trace, inp, first_end, renewal, notice, renews=True)


def _plan_health(trace: Trace, inp: _Inputs) -> _Plan:
    """``sgbv175``: 12-month lock-in, then the end of the second month after the month of notice."""
    lock_in = term_end(inp.start, 12) if inp.start else None
    if lock_in is None:
        trace.soft("The membership start wasn't found; the 12-month minimum membership may still apply.")
    else:
        trace.step(f"The 12-month minimum membership ends {fmt_date(lock_in)}", lock_in, "sgbv_175")

    def exit_for(month: int) -> date:
        # Membership ends at a month end; during the lock-in, at the end of the month it ends in.
        month_end = end_of_month(inp.today.year, month + 2)
        if lock_in is None or month_end >= lock_in:
            return month_end
        return end_of_month(lock_in.year, lock_in.month)

    month = inp.today.month
    exit_day = exit_for(month)
    while exit_for(month + 1) == exit_day:
        month += 1
    deadline = end_of_month(inp.today.year, month)
    trace.step(
        f"Notice given by {fmt_date(deadline)} ends the membership on {fmt_date(exit_day)}",
        exit_day,
        "sgbv_175",
    )
    return _Plan("exit", earliest_exit=exit_day, cancel_by=deadline)


def _plan_rent(trace: Trace, inp: _Inputs) -> _Plan:
    """``rent573c``: notice by the 3rd Werktag of a month → end of the month after next."""

    def candidates() -> Iterator[tuple[date, date]]:
        month = inp.today.month
        while True:
            first = end_of_month(inp.today.year, month).replace(day=1)
            yield end_of_month(inp.today.year, month + 2), third_werktag(first.year, first.month, inp.region)
            month += 1

    exit_day, deadline = _first_reachable(candidates(), inp.today)
    if inp.region is None:
        check_regional_holidays(trace, [deadline.replace(day=d) for d in range(1, deadline.day + 1)])
    trace.step(
        f"3rd working day (Mon–Sat) of {month_name(deadline)} {deadline.year}: {fmt_date(deadline)}",
        deadline,
        "unit_werktage",
    )
    trace.step(f"Notice received by then ends the lease on {fmt_date(exit_day)}", exit_day, "bgb_573c")
    if deadline.weekday() == 5:
        trace.warnings.append(
            f"The 3rd working day is a Saturday ({fmt_date(deadline)}). Some courts would accept the next "
            "Monday (§ 193 BGB), but the Federal Court of Justice left this open (VIII ZR 206/04), so we "
            "keep the Saturday."
        )
    if _written_notice(inp.terms) is not None:
        trace.warnings.append(
            "A tenant's notice period can't be longer than the law's (§ 573c Abs. 4 BGB), so we used the "
            "statutory one. Check your lease for an agreed minimum term (Kündigungsverzicht)."
        )
    return _Plan(
        "exit",
        earliest_exit=exit_day,
        cancel_by=deadline,
        detail=f"the 3rd working day of {month_name(deadline)}",
    )


def _plan_employment(trace: Trace, inp: _Inputs) -> _Plan:
    """``employment622``: four weeks to the 15th or the end of a month, or the longer written period.

    § 622 Abs. 1 BGB is the floor: a notice period shorter than four weeks is usually the probation period's
    (§ 622 Abs. 3 BGB), and after it a contract can rarely agree less (§ 622 Abs. 4, 5 BGB). So the notice is then
    four weeks, to the 15th or the end of a month (or to the quarter's, half-year's or year's end the contract
    names) — with a warning. In an open-ended job the written period counts for a notice that arrives in the first six
    months (:class:`_ProbationNotice`), counted from the start, else from the day of signing. Later, where neither a
    start nor a signing two years ago says that they are over, or the contract names a collective agreement (§ 622
    Abs. 4 BGB), both are planned (:func:`_plan_either_notice`). Before a fixed term's
    end (``notice_before_end``, :func:`_ends_by_itself`) the floor always counts, and notice to any day is taken for
    the probation clause's too: a longer period then runs to the 15th or the end of a month (only the end of a month
    when the contract says so).
    A contract that names the statutory periods (``notice_statutory``) states those four weeks: no warning —
    unless the job has lasted two years when notice sent today arrives: the longer periods of § 622 Abs. 2 BGB
    then bind the employer, and bind the employee too if the contract extends them (§ 622 Abs. 6 BGB allows
    it, often in the same clause), so a warning says to check."""
    notice = _written_notice(inp.terms)
    if notice is None:
        if not inp.terms.notice_statutory:
            trace.soft(
                "No notice period found; we used the statutory four weeks (§ 622 Abs. 1 BGB) — check your "
                "contract or collective agreement for a longer one."
            )
        elif inp.start is not None and add_months(inp.start, 24) <= inp.arrival:
            trace.soft(
                "You have been in this job for two years or more, so the longer statutory periods of § 622 "
                "Abs. 2 BGB bind your employer — and you too if your contract extends them to you (§ 622 Abs. 6 "
                "BGB): check your contract. We used the four weeks."
            )
        notice = FOUR_WEEKS
    basis = inp.terms.notice_basis
    reference = inp.end or inp.today
    shorter = notice.deadline(reference) > FOUR_WEEKS.deadline(reference)
    probation = term_end(inp.start, PROBATION_MONTHS) if shorter and inp.start is not None else None
    if inp.end is not None:  # before a fixed term's end: § 622 Abs. 1 BGB at least
        if shorter or basis == "any_time":
            trace.warnings.append(
                "Before the fixed term's end we used at least four weeks' notice to the 15th or the end of a "
                "month (§ 622 Abs. 1 BGB): a shorter notice, or notice to any day, is usually the probation "
                "period's (§ 622 Abs. 3 BGB), and after it a contract can rarely agree less (§ 622 Abs. 4, 5 BGB)."
            )
            notice, basis = (FOUR_WEEKS if shorter else notice), None
    # notice to any day is counted from its arrival; to a set day, the deadline itself heeds the probation's end
    elif probation is not None and (inp.arrival if basis == "any_time" else inp.today) <= probation:
        plan = _employment_days(trace, inp, _ProbationNotice(notice.amount, notice.unit, probation), basis)
        if plan.cancel_by is not None and plan.cancel_by > probation:
            trace.warnings.append(
                f"We used four weeks' notice (§ 622 Abs. 1 BGB): the contract's notice of {notice.text} counts only if "
                f"it arrives in the job's first six months (§ 622 Abs. 3 BGB), here until {fmt_date(probation)}."
            )
        else:
            trace.warnings.append(
                f"We used the contract's {notice.text}: less than four weeks' notice is allowed in an agreed "
                f"probation period, for six months at most (§ 622 Abs. 3 BGB), here until {fmt_date(probation)}. If "
                "yours ends sooner, a later notice takes at least four weeks (§ 622 Abs. 1 BGB)."
            )
        return plan
    elif shorter:
        started = parse_date(inp.terms.start_date) is not None or (
            inp.start is not None and add_months(inp.start, 24) <= inp.today
        )
        if not started or inp.terms.collective_agreement:
            return _plan_either_notice(trace, inp, notice, basis)
        trace.warnings.append(
            f"We used four weeks' notice (§ 622 Abs. 1 BGB), not the contract's {notice.text}: a shorter notice is "
            "usually the probation period's, six months at most (§ 622 Abs. 3 BGB), and after it a contract can "
            "rarely agree less (§ 622 Abs. 4, 5 BGB)."
        )
        notice, basis = FOUR_WEEKS, None
    return _employment_days(trace, inp, notice, basis)


def _plan_either_notice(trace: Trace, inp: _Inputs, notice: Notice, basis: NoticeBasis | None) -> _Plan:
    """A job whose letter leaves open whether the contract's ``notice`` of less than four weeks counts: planned with it
    and with four weeks, the one that must arrive first counts (four weeks, where the contract's runs to any day and has
    no last day), and a warning names the other's day."""
    own = _employment_days(Trace(), inp, notice, basis)
    four = _employment_days(Trace(), inp, FOUR_WEEKS, None)
    if own.cancel_by is not None and four.cancel_by is not None and own.cancel_by < four.cancel_by:
        used, unused, other = notice, FOUR_WEEKS, four
    else:
        used, unused, other, basis = FOUR_WEEKS, notice, own, None
    by = other.cancel_by or inp.arrival
    trace.soft(
        f"We used {used.phrase} to be on the safe side: less than four weeks' notice counts only in a job's first six "
        "months, or where a collective agreement allows it (§ 622 Abs. 1, 3, 4 BGB), and we can't tell whether it does "
        "here. With "
        f"{unused.text}, notice that arrives by {fmt_date(by)} ends the job on {fmt_date(other.earliest_exit or by)}."
    )
    return _employment_days(trace, inp, used, basis)


def _employment_days(trace: Trace, inp: _Inputs, notice: Notice, basis: NoticeBasis | None) -> _Plan:
    """A job's days with ``notice``: to the end the contract names, else to the 15th or the end of a month."""
    to = _notice_end(inp.terms)
    if to is not None and _written_notice(inp.terms) is not None and inp.end is None:
        return _plan_calendar_ends(trace, inp, notice, to)
    if basis == "any_time":
        return _plan_open(trace, inp, notice)
    if basis == "end_of_month":
        return _plan_month_ends(trace, inp, notice)

    def candidates() -> Iterator[tuple[date, date]]:
        month = inp.today.month
        while True:
            month_end = end_of_month(inp.today.year, month)
            for exit_day in (month_end.replace(day=15), month_end):
                yield exit_day, notice.deadline(exit_day)
            month += 1

    exit_day, deadline = _first_reachable(candidates(), inp.today)
    _deadline_step(trace, exit_day, notice, deadline)
    return _Plan("exit", earliest_exit=exit_day, cancel_by=deadline)


def _plan_regime(trace: Trace, inp: _Inputs, regime: ContractRegime) -> _Plan:
    if regime in ("bgb309_new", "tkg56"):
        return _plan_minimum_term(trace, inp, regime)
    if regime == "sgbv175":
        return _plan_health(trace, inp)
    if regime == "stromgvv20":
        return _plan_open(trace, inp, TWO_WEEKS)
    if regime == "rent573c":
        return _plan_rent(trace, inp)
    if regime == "employment622":
        return _plan_employment(trace, inp)
    if regime == "bgb675h":
        return _plan_payment_account(trace, inp)
    return _plan_renewing(trace, inp, regime)


# ---------------------------------------------------------------------------------------- output


def _arrival(today: date, channel: SendChannelKind, region: str | None, buffer: int) -> date:
    """When a cancellation sent today is expected to arrive."""
    if channel == "online_button":
        return today
    if channel in _SAME_DAY_CHANNELS:
        return calendar_de.next_business_day(today, region)
    return calendar_de.add_business_days(today, buffer, region)


def _send_by(
    trace: Trace,
    cancel_by: date,
    safe: date,
    channel: SendChannelKind,
    region: str | None,
    buffer: int,
    *,
    today: date,
    late_advice: str,
) -> date:
    """When to send the cancellation; never before ``today`` (the step always shows the final date)."""
    if channel == "online_button":
        send_by, rule_id = cancel_by, "bgb_312k"
        label = (
            f"An online cancellation counts the moment you confirm it ('jetzt kündigen', § 312k BGB): do it by "
            f"{fmt_date(cancel_by)}"
        )
    elif channel in _SAME_DAY_CHANNELS:
        send_by, rule_id = safe, "postal_buffer"
        label = f"Send it by {fmt_date(safe)}, during business hours"
    else:
        send_by, rule_id = calendar_de.add_business_days(safe, -buffer, region), "postal_buffer"
        label = f"Post it by {fmt_date(send_by)} to allow {buffer} business days for delivery"
    if send_by < today:
        trace.warnings.append(f"The usual sending time has passed — {late_advice} today.")
        send_by = today
        label = f"The usual sending time has passed: send it today, {fmt_date(today)}"
    trace.step(label, send_by, rule_id)
    return send_by


def _summary(plan: _Plan, send_by: date | None) -> str:
    sentence = _plan_sentence(plan, send_by)
    if plan.fixed_end is None:
        return sentence
    return f"{sentence} If you don't give notice, it ends by itself on {fmt_date(plan.fixed_end)}."


def _plan_sentence(plan: _Plan, send_by: date | None) -> str:
    if plan.kind == "term" and plan.earliest_exit and plan.cancel_by:
        return contract_term_sentence(
            plan.earliest_exit,
            plan.cancel_by,
            send_by,
            renews=plan.renews,
            missed=plan.missed,
            renewal=plan.next_renewal,
        )
    if plan.kind == "open" and plan.notice == NO_NOTICE and plan.earliest_exit and plan.arrival:
        return (
            f"You can cancel any time, without notice (§ 675h Abs. 1 BGB): if your cancellation arrives by "
            f"{fmt_date(plan.arrival)}, the account ends then."
        )
    if plan.kind == "open" and plan.notice and plan.earliest_exit and plan.arrival:
        return contract_open_sentence(
            plan.notice.text, plan.earliest_exit, plan.arrival, minimum_term_end=plan.current_term_end
        )
    if plan.kind == "exit" and plan.earliest_exit and plan.cancel_by:
        return contract_exit_sentence(plan.earliest_exit, plan.cancel_by, send_by, plan.detail)
    return f"We couldn't compute a cancellation date: {plan.reason[0].lower()}{plan.reason[1:]}"


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


#: Longest plausible term (100 years) and notice period per unit; longer values are misreadings.
MAX_TERM_MONTHS: Final = 1_200
MAX_NOTICE: Final[dict[NoticeUnit, int]] = {"days": 36_525, "weeks": 5_218, "months": 1_200}
_NUMBER_LABELS = {
    "initial_term_months": "minimum term (months)",
    "renewal_term_months": "renewal term (months)",
    "notice_value": "notice period",
    "notice_day": "day of the month for notice",
}


def _without_implausible_numbers(trace: Trace, terms: ContractTerms) -> ContractTerms:
    """Treat misread terms and notice periods as missing.

    Zero or negative values are dropped silently (the regime then assumes the statutory worst case),
    except ``renewal_term_months == 0``, which means "continues indefinitely". Values beyond 100 years
    (a day of the month beyond the 31st) are dropped with a hard warning, so they can neither crash the
    date arithmetic nor look reliable.
    """
    bad: dict[str, None] = {}
    for name, label in _NUMBER_LABELS.items():
        value = getattr(terms, name)
        if value is None:
            continue
        floor = 0 if name == "renewal_term_months" else 1
        if name == "notice_value":
            cap = MAX_NOTICE[terms.notice_unit or "days"]
        else:
            cap = 31 if name == "notice_day" else MAX_TERM_MONTHS
        if value < floor:
            bad[name] = None
        elif value > cap:
            bad[name] = None
            trace.hard(
                f"The contract's {label} ({value}) can't be right, so we ignored it — please check it."
            )
    return terms.model_copy(update=bad) if bad else terms


def _ends_by_itself(terms: ContractTerms, regime: ContractRegime, *, past: bool) -> bool:
    """A contract with an end date ends by itself unless its terms say it renews or needs notice (a notice
    period, or a day of the month for it: :func:`_notice_day`).

    A flat let always does here (the summary says it may still need notice). A job does too (§ 15 Abs. 1
    TzBfG) unless its contract lets it be ended earlier by ordinary notice (``notice_before_end``, § 15 Abs.
    4 TzBfG) and its end date is still ahead: it is then planned like an open-ended job whose notice must end
    it before that date (``past``: the end date has passed). A notice period read alone doesn't set it, as
    it may be the probation clause's (§ 622 Abs. 3 BGB); one agreed for the time after probation is the § 15
    Abs. 4 agreement (BAG 6 AZR 436/10), the flag's (read, or set on the card)."""
    if regime == "rent573c":
        return True
    if regime == "employment622":
        return past or not terms.notice_before_end
    return terms.renewal_term_months is None and terms.notice_value is None and _notice_day(terms) is None


#: The summary of a contract paid once that states nothing to cancel (:func:`_one_off`).
_ONE_OFF = (
    "Paid once, with no term, renewal or notice period in the letter: nothing to cancel by a date. Whether you can still "
    "withdraw, and what that costs, is in the provider's terms."
)


def _one_off(terms: ContractTerms, regime: ContractRegime) -> bool:
    """A course, a trip or a purchase: paid once, and no word of a term, a renewal, an end or a notice — the consumer
    rules' right to cancel any day (§ 309 Nr. 9 BGB) is for contracts that run on."""
    return (
        regime in ("bgb309_new", "bgb309_old")
        and terms.paid_once
        and terms.initial_term_months is None
        and terms.renewal_term_months is None
        and terms.notice_value is None
        and terms.notice_basis is None
        and terms.notice_day is None
        and not terms.notice_statutory
    )


def compute_contract(
    terms: ContractTerms,
    ctx: RuleContext,
    *,
    postal_buffer_days: int = POSTAL_BUFFER_DAYS,
    channel: SendChannelKind = "letter",
) -> ContractComputation:
    """Cancellation deadline, send-by date and earliest exit for a contract (relative to ``ctx.today``).

    ``channel`` is how the person plans to cancel: a letter must be posted ``postal_buffer_days``
    business days before the safe date; email, fax, portal or in person must arrive on a business
    day (the safe date); an online cancellation counts the moment it is confirmed (§ 312k BGB),
    so it works up to ``cancel_by`` itself. Rent and employment notices always need a signed letter.
    ``ctx.region`` is the holiday region of the other party (``None`` → nationwide holidays only).
    Misread numbers or dates never raise: the result then has no dates and ``low`` confidence.
    """
    try:
        plan = _compute_readings(terms, ctx, postal_buffer_days, channel)
        return _earliest_left_open(plan, terms, ctx, postal_buffer_days, channel)
    except (OverflowError, ValueError):  # dates near the ends of the calendar
        reason = "The contract's dates are out of range — please check them."
        return ContractComputation(
            regime=regime_for(terms),
            summary=f"We couldn't compute a cancellation date: {reason[0].lower()}{reason[1:]}",
            warnings=[reason],
            confidence="low",
        )


@dataclass(frozen=True)
class _TwoReadings:
    """Two ways to read a contract whose own words leave it open (:func:`_two_readings`)."""

    one: ContractTerms
    other: ContractTerms
    why: str
    confidence: Confidence = "low"


def _two_readings(terms: ContractTerms, today: date) -> _TwoReadings | None:
    """What code found in the contract's words (:mod:`ordnung.contract_words`) and where they leave two plans open:

    * a parking space or garage named with something else, or beside a home (``own_let_unsure``): its own notice (to a
      month's end where the next point leaves it open), or a flat's (§ 573c BGB);
    * a garage's notice period without the end it runs to ("Die Kündigungsfrist beträgt drei Monate"), once no term
      runs (:func:`_runs_on`): to a month's end, or on the law's days (§ 580a Abs. 1 Nr. 3 BGB, the same as a flat's);
    * notice "any day" by the reading, to a quarter's, a half-year's or a year's end by the words joined to its period
      ("jederzeit mit einer Frist von drei Monaten zum Quartalsende"): that end, or none;
    * notice to a year's end that isn't called the calendar year's, on a contract whose own years end on another day:
      the calendar year's end, or the contract year's (so too to the end of a business year the words don't date: the
      calendar year's, or the end of the contract's own term) — and to a quarter's or a half-year's end on one that renews
      for months: that day, or the end of the term it renewed for;
    * notice to such an end whose sentences name the contract's own term's end too (``notice_to_term``: "drei Monate zum
      Ende der Mindestlaufzeit und danach drei Monate zum 31.12."), while that end can still be reached
      (:func:`_term_in_reach`): either."""
    notice = _written_notice(terms)
    if notice is None:
        return None
    if terms.category == "rent" and (terms.own_let or terms.own_let_unsure):
        placed = terms.notice_basis in ("any_time", "end_of_month") or _notice_end(terms) is not None
        open_end = not placed and _runs_on(terms, notice, today)
        to_month_end = {"notice_basis": "end_of_month", "end_date": None} if open_end else {}
        own = terms.model_copy(update={"own_let": True, "own_let_unsure": False, **to_month_end})
        flat = terms.model_copy(update={"own_let": False, "own_let_unsure": False})
        if terms.own_let_unsure:
            return _TwoReadings(
                own,
                flat,
                "We couldn't tell whether this parking space or garage is let on its own (then its contract's notice "
                "counts) or with a home (then the law's for flats does)",
            )
        if open_end:
            return _TwoReadings(
                own,
                flat.model_copy(update={"notice_value": None, "notice_unit": None, "end_date": None}),
                "The contract states a notice period but not the day it runs to: the end of a month, or the law's days "
                "(§ 580a Abs. 1 Nr. 3 BGB)",
                "medium",
            )
    regime = regime_for(terms)
    if regime not in ("as_written", "bgb309_old", "employment622"):
        return None
    bound = regime == "employment622" and terms.end_date is not None
    if terms.notice_basis == "any_time" and terms.notice_to is not None and not bound:
        return _TwoReadings(
            terms.model_copy(update={"notice_basis": None}),
            terms.model_copy(update={"notice_to": None}),
            f"The contract's notice may run to {_calendar_end(terms, terms.notice_to)[2]} or to any day",
            "medium",
        )
    to = _notice_end(terms)
    if to is None or terms.category == "employment":
        return None
    named = terms.notice_to_term and _term_in_reach(terms, notice, today)
    undated = to == "business_year" and terms.notice_to_month is None
    if terms.category == "rent" and not (named or undated):
        return None
    years = undated or to in ("year_end", "year")
    first_end = _own_year_end(terms, always=to == "year") if years else None
    whole_years = not (terms.renewal_term_months or 12) % 12
    if years and (first_end is None or ((first_end.month, first_end.day) == (12, 31) and whole_years)):
        return None
    one_day = to in ("mid_year", "calendar_year", "business_year")
    if not (years or named) and (one_day or not terms.renewal_term_months):
        return None
    own_terms: dict[str, object] = {"notice_to": None, "notice_basis": "end_of_term"}
    if years:
        own_terms["renewal_term_months"] = terms.renewal_term_months or 12
        if terms.end_date is None:
            own_terms["initial_term_months"] = terms.initial_term_months or 12
    return _TwoReadings(
        terms.model_copy(
            update={"notice_to": "calendar_year", "notice_to_term": False}
            if years
            else {"renewal_term_months": 0, "notice_to_term": False}
        ),
        terms.model_copy(update=own_terms),
        "The contract's notice runs to the end of a business year (Geschäftsjahr), and we couldn't find when that year "
        "ends: with the calendar year, or with the contract's own term"
        if undated
        else f"The contract's notice may run to {_calendar_end(terms, to)[2]} or to the end of its own term",
    )


def _term_in_reach(terms: ContractTerms, notice: Notice, today: date) -> bool:
    """Whether a contract can still be left at the end of a term of its own: it renews for months, or notice to the end
    of its first term is in time."""
    if terms.renewal_term_months:
        return True
    first_end = _own_year_end(terms, always=False)
    return first_end is not None and notice.deadline(first_end) >= today


def _runs_on(terms: ContractTerms, notice: Notice, today: date) -> bool:
    """Whether no term binds a contract any more: none is stated, or notice to the end of its first one would be too
    late, and no renewal is ("für mindestens ein Jahr, danach auf unbestimmte Zeit"). One with an end date runs on only
    where it says so."""
    if terms.renewal_term_months or (terms.end_date is not None and terms.renewal_term_months is None):
        return False
    if terms.end_date is None and not terms.initial_term_months:
        return True
    first_end = _own_year_end(terms, always=False)
    return first_end is not None and notice.deadline(first_end) < today


def _own_year_end(terms: ContractTerms, *, always: bool) -> date | None:
    """The day a contract's own year or first term ends: its end date, else counted from its start by its first term
    (a year when only its renewal is stated, or, with ``always``, when nothing is). ``None`` when nothing gives one."""
    end = parse_date(terms.end_date)
    start = parse_date(terms.start_date) or parse_date(terms.concluded_date)
    if end is not None:
        return end
    if start is None or not (always or terms.initial_term_months or terms.renewal_term_months):
        return None
    return term_end(start, terms.initial_term_months or 12)


def _compute_readings(
    terms: ContractTerms, ctx: RuleContext, postal_buffer_days: int, channel: SendChannelKind
) -> ContractComputation:
    """The contract's dates — by both plans where its words leave two open (:func:`_two_readings`): the one whose
    notice must arrive first counts, less sure, and a warning names the other's day."""
    misread = Trace()
    readings = _two_readings(_without_implausible_numbers(misread, terms), ctx.today)
    if readings is None:
        return _compute_contract(terms, ctx, postal_buffer_days, channel)
    one, other = (
        _compute_readings(reading, ctx, postal_buffer_days, channel)
        for reading in (readings.one, readings.other)
    )
    first, second = sorted((one, other), key=lambda plan: plan.cancel_by or "9999")
    if first.cancel_by is None or (first.cancel_by, first.earliest_exit) == (
        second.cancel_by,
        second.earliest_exit,
    ):
        return _with_warnings(first, misread.warnings, misread.confidence)
    note = f"{readings.why}. We used the earlier day — please check your contract."
    if second.cancel_by is not None and second.earliest_exit is not None:
        by, leaving = date.fromisoformat(second.cancel_by), date.fromisoformat(second.earliest_exit)
        note = (
            f"{readings.why}. We used the earlier day; read the other way, notice must arrive by {fmt_date(by)} to "
            f"leave on {fmt_date(leaving)} — please check your contract."
        )
    level = min(readings.confidence, misread.confidence, key=_LEVELS.index)
    return _with_warnings(first, [*misread.warnings, note], level)


def _earliest_left_open(
    plan: ContractComputation, terms: ContractTerms, ctx: RuleContext, buffer: int, channel: SendChannelKind
) -> ContractComputation:
    """The safety rule for words on leaving that name a day of the year or some year's end and aren't one of the few
    sentences code understands in full (``notice_left_open``): every day they may mean is planned — ``plan``, the end of
    the contract's own term, the calendar year's end and each day they name, both as the day the contract ends and as the
    last one to give notice by. The earliest still ahead counts, at ``low``, and a warning names the others — also that
    the contract can be left on any day, where that was read."""
    regime = regime_for(terms)
    if (
        not terms.notice_left_open
        or regime not in ("as_written", "bgb309_old", "vvg11")
        or terms.status != "active"
    ):
        return plan
    read = _without_implausible_numbers(Trace(), terms)
    own_term = {
        "notice_to": None,
        "notice_basis": "end_of_term",
        "renewal_term_months": read.renewal_term_months or 12,
        "initial_term_months": read.initial_term_months or (None if read.end_date else 12),
    }
    plans = [plan]
    if _own_year_end(read, always=False) is not None:
        plans.append(_compute_contract(read.model_copy(update=own_term), ctx, buffer, channel))
    for month, day in sorted({(12, 31), *terms.notice_left_open}):
        for ends in (True, False):
            plans.append(_compute_contract(terms, ctx, buffer, channel, _DayOfYear(month, day, ends)))
    days = {one.cancel_by: one for one in reversed(plans) if one.cancel_by is not None}
    if not days:
        return plan
    first = days.pop(min(days))
    said = " ".join(first.warnings)
    others = [
        f"by {by} to leave on {fmt_date(date.fromisoformat(other.earliest_exit))}"
        for by, other in ((fmt_date(date.fromisoformat(day)), days[day]) for day in sorted(days))
        if other.earliest_exit is not None and f"arrive by {by}" not in said
    ]
    ways = [f"notice must arrive {', or '.join(others)}"] if others else []
    if plan.cancel_by is None and plan.earliest_exit is not None:
        exit_day = fmt_date(date.fromisoformat(plan.earliest_exit))
        ways.append(f"you can leave on any day with notice, the first being {exit_day}")
    note = (
        "The contract's words on when you can leave can be read in more than one way. We used the earliest day; read other "
        f"ways, {', or '.join(ways)} — please check your contract."
    )
    return _with_warnings(first, [note] if ways else [], "low")


_LEVELS: Final[tuple[Confidence, ...]] = ("low", "medium", "high")


def _with_warnings(
    plan: ContractComputation, warnings: list[str], at_most: Confidence
) -> ContractComputation:
    return plan.model_copy(
        update={
            "warnings": [*plan.warnings, *warnings],
            "confidence": min(plan.confidence, at_most, key=_LEVELS.index),
        }
    )


def _compute_contract(
    terms: ContractTerms,
    ctx: RuleContext,
    postal_buffer_days: int,
    channel: SendChannelKind,
    named: _DayOfYear | None = None,
) -> ContractComputation:
    trace = Trace()
    region = calendar_de.normalize_region(ctx.region)
    terms = _without_implausible_numbers(trace, terms)
    regime = regime_for(terms)
    rule_id = _REGIME_RULE[regime]
    trace.step(f"Rules that apply: {catalog.get_rule(rule_id).title}", None, rule_id)
    end = parse_date(terms.end_date)
    if (
        terms.concluded_date is None
        and terms.start_date
        and not (_maybe_old(terms) or _one_off(terms, regime))
        and regime in ("bgb309_new", "bgb309_old", "tkg56")
    ):
        trace.soft("The contract date is missing; we used the start date to decide which rules apply.")
    if _maybe_old(terms) and regime == "bgb309_old":
        trace.hard(
            "The day you signed the contract is missing. It started soon after the law changed on 1 March 2022; signed "
            "before that day, its longer renewals and notice are valid. We used those older rules, which give the "
            "earlier date — tell us when you signed."
        )
    if regime == "as_written":
        if terms.category == "rent":
            trace.soft(
                "A parking space or garage let on its own is no home, so the notice in its contract counts, not the law's "
                "for flats — please check it against the contract."
            )
        elif terms.association and terms.is_consumer and terms.category in _ASSOCIATION_CATEGORIES:
            trace.soft(
                "An association's statutes say how a member can leave (§ 39 BGB); the consumer rules on contract terms "
                "don't apply (§ 310 Abs. 4 BGB) — please check the date against the statutes."
            )
        else:
            trace.hard(
                "No special consumer rule applies that we know of, so we used the contract's own terms."
            )
    if ctx.country != "DE":
        trace.hard(f"Ordnung only knows German rules; this contract was treated as German ({ctx.country}).")
    if regime in ("rent573c", "employment622") and channel not in _SIGNED_LETTER_CHANNELS:
        trace.warnings.append("This notice needs a hand-signed letter, so the dates assume a letter by post.")
        channel = "letter"
    notes = [
        _REGIME_NOTE[regime],
        "Cancellations count when they arrive, not when they are sent (§ 130 BGB).",
    ]
    if terms.category in ("energy", "gas") and regime in ("bgb309_new", "bgb309_old"):
        notes.append(
            "For electricity and gas contracts these consumer rules apply where the terms are worse than basic "
            "supply (§ 310 Abs. 2 BGB) — minimum terms and renewals usually are. District heating is different "
            "(AVBFernwärmeV: up to 9 months' notice): if this is heating, check the contract."
        )

    def result(
        summary: str, plan: _Plan | None = None, send_by: date | None = None, safe: date | None = None
    ) -> ContractComputation:
        return ContractComputation(
            regime=regime,
            current_term_end=_iso((plan.current_term_end or plan.fixed_end) if plan else end),
            cancel_by=_iso(plan.cancel_by if plan else None),
            send_by=_iso(send_by),
            safe_date=_iso(safe),
            next_renewal=_iso(plan.next_renewal if plan else None),
            earliest_exit=_iso(plan.earliest_exit if plan else end),
            summary=summary,
            notes=notes,
            steps=trace.steps,
            rule_ids=trace.rule_ids,
            warnings=trace.warnings,
            confidence=trace.confidence,
        )

    if terms.status != "active":
        if end is None:
            trace.hard("The end date of the cancelled contract is unknown.")
        return result(contract_closed_sentence(terms.status, end))
    if end is not None and _ends_by_itself(terms, regime, past=end < ctx.today):
        trace.step(f"Fixed term: it ends on {fmt_date(end)}", end, "fixed_term")
        return result(contract_fixed_end_sentence(end, past=end < ctx.today, regime=regime))
    if _one_off(terms, regime):
        return result(_ONE_OFF)
    if terms.notice_statutory and regime in _STATUTORY_NOTE and _written_notice(terms) is None:
        notes.insert(1, _STATUTORY_NOTE[regime])

    inp = _Inputs(
        terms=terms,
        today=ctx.today,
        region=region,
        arrival=_arrival(ctx.today, channel, region, postal_buffer_days),
        start=parse_date(terms.start_date) or parse_date(terms.concluded_date),
        end=end,
        origin=contract_origin(terms),
        named=named,
    )
    fixed_end = end if regime == "employment622" else None  # notice_before_end (:func:`_ends_by_itself`)
    if fixed_end is not None:
        # would the notice end it sooner? (asked on a scratch trace: if not, only the fixed term explains it)
        sooner = _plan_regime(Trace(), inp, regime).earliest_exit
        if sooner is None or sooner >= fixed_end:
            trace.step(
                f"Fixed term: notice can't end it sooner, so it ends on {fmt_date(fixed_end)}",
                fixed_end,
                "fixed_term",
            )
            return result(contract_fixed_end_sentence(fixed_end, past=False, regime=regime))
    plan = _plan_regime(trace, inp, regime)
    if fixed_end is not None:
        trace.step(
            f"If you don't give notice, it ends by itself on {fmt_date(fixed_end)}", fixed_end, "fixed_term"
        )
        plan.fixed_end = fixed_end
    if plan.cancel_by is None:
        return result(_summary(plan, None), plan)
    safe = calendar_de.previous_business_day(plan.cancel_by, region)
    if safe != plan.cancel_by:
        trace.step(f"Safe date: make sure it arrives by {fmt_date(safe)}", safe, "safe_date")
    fastest = (
        "hand the signed letter over in person (with a witness) or by messenger"
        if regime in ("rent573c", "employment622")
        else "use the fastest channel allowed (online button, email, fax or in person)"
    )
    send_by = _send_by(
        trace, plan.cancel_by, safe, channel, region, postal_buffer_days, today=ctx.today, late_advice=fastest
    )
    check_partial_holidays(trace, region, plan.cancel_by, send_by=send_by, safe=safe)
    return result(_summary(plan, send_by), plan, send_by, safe)


# ---------------------------------------------------------------------------------------- price increases


def _window_receipt(
    trace: Trace,
    ctx: RuleContext,
    *,
    due: date | None,
    summary: str,
    buffer: int,
    region: str | None,
) -> ComputationReceipt:
    safe = send_by = None
    if due is not None:
        safe = calendar_de.previous_business_day(due, region)
        if safe != due:
            trace.step(f"Safe date: make sure it arrives by {fmt_date(safe)}", safe, "safe_date")
        send_by = plan_send_by(trace, ctx.today, due, region=region, buffer=buffer)
        check_partial_holidays(trace, region, due, send_by=send_by, safe=safe)
    return ComputationReceipt(
        due_date=_iso(due),
        send_by=_iso(send_by),
        safe_date=_iso(safe),
        holiday_calendar=calendar_de.holiday_calendar_label(ctx.region),
        summary=summary,
        steps=trace.steps,
        rule_ids=trace.rule_ids,
        warnings=trace.warnings,
        confidence=trace.confidence,
    )


def _told_on(trace: Trace, notified_on: date | None, ctx: RuleContext) -> date | None:
    if notified_on is not None:
        return notified_on
    if ctx.document_date is not None:
        trace.soft(
            "We assumed you received the notice on the date printed on it, the earliest possible day — "
            "tell us when it arrived."
        )
    return ctx.document_date


def price_increase_window(
    effective_date: date,
    category: ContractCategory,
    notified_on: date | None,
    ctx: RuleContext,
    *,
    is_basic_supply: bool = False,
    party_kind: str | None = None,
    postal_buffer_days: int = POSTAL_BUFFER_DAYS,
) -> ComputationReceipt:
    """Special cancellation right after a price increase: the last day the cancellation must arrive.

    * energy/gas (§ 41 Abs. 5 EnWG; basic supply § 5 Abs. 3 StromGVV/GasGVV): cancel without notice
      effective when the new price applies; it must arrive the day before (BNetzA).
    * phone/internet (§ 57 Abs. 1, 2 TKG): within three months after you were told (if you were told
      one to two months ahead); the contract ends at the earliest when the change takes effect.
    * insurance (§ 40 VVG): within one month after you were told; statutory health insurance
      (§ 175 Abs. 4 SGB V): until the end of the month for which the higher contribution is charged.
    * other contracts: no statutory special right (``due_date`` is ``None``).

    ``notified_on`` is the day the notice arrived (``None`` → the letter's date from ``ctx``, the
    earliest possible day). Deadlines are not moved off weekends; ``safe_date`` is the business day
    before when needed, and ``send_by`` allows ``postal_buffer_days`` for a letter.
    """
    trace = Trace()
    region = calendar_de.normalize_region(ctx.region)
    day_before = effective_date - timedelta(days=1)
    if category in ("energy", "gas"):
        told = notified_on or ctx.document_date
        trace.step(
            f"The new price applies from {fmt_date(effective_date)}; a cancellation that arrives by "
            f"{fmt_date(day_before)} ends the contract before it",
            day_before,
            "enwg_41_5",
        )
        if is_basic_supply:  # the StromGVV/GasGVV apply to basic supply only
            trace.use("stromgvv_5_3")
            if effective_date.day != 1:
                trace.soft(
                    "In basic supply, price changes only take effect on the 1st of a month (§ 5 Abs. 2 StromGVV)."
                )
            latest = latest_receipt_for(day_before, 6, "weeks")
            if told is not None and told > latest:
                how = "only just" if told == latest + timedelta(days=1) else "less than"
                trace.warnings.append(
                    f"The change was announced {how} six weeks ahead (latest day: {fmt_date(latest)}, § 5 Abs. 2 "
                    "StromGVV) — it may not be valid yet. Object to it, and cancel in time to be safe."
                )
        elif told is not None and told > latest_receipt_for(day_before, 1, "months"):
            trace.warnings.append(
                "You were told less than a month ahead (§ 41 Abs. 5 EnWG), so the increase may not be valid. "
                "Object to it, and cancel in time to be safe."
            )
        summary = (
            f"The price goes up on {fmt_date(effective_date)}: cancel without notice so it arrives by "
            f"{fmt_date(day_before)}, and the new price never applies."
        )
        return _window_receipt(
            trace, ctx, due=day_before, summary=summary, buffer=postal_buffer_days, region=region
        )
    if category in ("mobile", "internet"):
        told = _told_on(trace, notified_on, ctx)
        if told is None:
            trace.hard("We don't know when you were told about the change.")
            return _window_receipt(
                trace,
                ctx,
                due=day_before,
                summary=f"Cancel so it arrives by {fmt_date(day_before)}, before the change applies.",
                buffer=postal_buffer_days,
                region=region,
            )
        timely = add_months(effective_date, -2) <= told <= latest_receipt_for(day_before, 1, "months")
        if not timely:
            trace.soft(
                "You weren't told one to two months before the change (§ 57 Abs. 2 TKG), so the three-month "
                "window may not have started and the change may not be valid — object, and cancel before it "
                "applies to be safe."
            )
            trace.step(f"Cancel so it arrives by {fmt_date(day_before)}", day_before, "tkg_57")
            summary = (
                f"Cancel without notice so it arrives by {fmt_date(day_before)}, before the change applies."
            )
            return _window_receipt(
                trace, ctx, due=day_before, summary=summary, buffer=postal_buffer_days, region=region
            )
        window_end, _ = add_period(told, 3, "months")
        trace.step(
            f"You were told on {fmt_date(told)}; you can cancel without notice for three months, until "
            f"{fmt_date(window_end)}",
            window_end,
            "tkg_57",
        )
        trace.step(
            f"If it arrives by {fmt_date(day_before)}, the new terms never apply", day_before, "tkg_57"
        )
        summary = (
            f"You can cancel without notice until {fmt_date(window_end)} (three months after you were told); "
            f"if it arrives by {fmt_date(day_before)}, the new price never applies."
        )
        return _window_receipt(
            trace, ctx, due=window_end, summary=summary, buffer=postal_buffer_days, region=region
        )
    if category == "insurance" and party_kind == "health_insurer":
        month_end = end_of_month(effective_date.year, effective_date.month)
        trace.step(
            f"The higher contribution applies from {fmt_date(effective_date)}; you can switch until the end of "
            f"that month, {fmt_date(month_end)}",
            month_end,
            "sgbv_175_4_zb",
        )
        told = notified_on or ctx.document_date
        month_start = effective_date.replace(day=1)
        if effective_date >= LATE_NOTICE_KEEPS_SWITCH_FROM and told is not None and told >= month_start:
            trace.warnings.append(
                f"Your insurer had to tell you by {fmt_date(month_start - timedelta(days=1))}. If this letter was the "
                f"first to tell you, switching after {fmt_date(month_end)} still counts as in time (§ 175 Abs. 4 "
                "S. 7, 8 SGB V)."
            )
        summary = (
            f"Because the contribution goes up on {fmt_date(effective_date)}, you can switch health insurer until "
            f"{fmt_date(month_end)} — join the new one and it tells your current insurer."
        )
        return _window_receipt(
            trace, ctx, due=month_end, summary=summary, buffer=postal_buffer_days, region=region
        )
    if category == "insurance":
        told = _told_on(trace, notified_on, ctx)
        if told is None:
            trace.hard("We don't know when you were told about the increase.")
            return _window_receipt(
                trace,
                ctx,
                due=None,
                summary="Tell us when the notice arrived: you have one month from then to cancel.",
                buffer=postal_buffer_days,
                region=region,
            )
        if told > latest_receipt_for(day_before, 1, "months"):
            trace.warnings.append(
                "The notice arrived less than a month before the increase (§ 40 Abs. 1 VVG) — ask the insurer "
                "when it really takes effect."
            )
        window_end, _ = add_period(told, 1, "months")
        trace.step(
            f"You were told on {fmt_date(told)}; you can cancel within one month, until {fmt_date(window_end)}",
            window_end,
            "vvg_40",
        )
        summary = (
            f"You can cancel within one month of being told, so it must arrive by {fmt_date(window_end)}; the "
            f"contract then ends when the higher premium would start ({fmt_date(effective_date)})."
        )
        return _window_receipt(
            trace, ctx, due=window_end, summary=summary, buffer=postal_buffer_days, region=region
        )
    trace.hard(
        "There's no statutory right to cancel after a price increase for this kind of contract. A price rise "
        "usually needs a valid clause in your terms or your consent — you can object to it."
    )
    return _window_receipt(
        trace,
        ctx,
        due=None,
        summary="No special cancellation right applies; your normal notice options still do.",
        buffer=postal_buffer_days,
        region=region,
    )
