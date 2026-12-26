"""Dates of high-stakes letters that a plain period can't express (ADR 0002).

:mod:`ordnung.rules.routing` decides which dates come here; this module computes them into the same
receipts as :mod:`ordnung.rules.deadlines` (steps with citations, warnings, confidence):

=============  ==================================  ============================================  ===========================
Rule           Counts from                         Last day                                      Weekend or holiday
=============  ==================================  ============================================  ===========================
``sgb3_38``    the day the person learned the end  3 months before the end, or 3 days after      kept (registering online
               (the dismissal's arrival; a         learning it when less time is left            works any day)
               notice without notice period
               ends the job then)
``bgb_558b``   the day the request arrived         end of the 2nd calendar month after           next working day (§ 193 BGB)
               (the new rent: its first payment)   (the new rent: start of the 3rd month, or     (a payment: none)
                                                   the later start the letter names)
``bgb_574b``   the day the tenancy ends (a notice  2 months before (counted backwards)           never later; safe date
               too short for its period: the
               earliest end it can have, § 573c)
``bgb_355``    the contract, or the goods'         14 days later; sending in time is enough      next working day at the
               arrival                                                                            consumer's home (§ 193 BGB)
``kschg_2``    the Änderungskündigung's arrival    3 weeks later, or the end of a shorter        next working day (§ 193 BGB)
                                                   notice period (without notice period: the
                                                   day it arrived, *unverzüglich*)
``tzbfg_17``   the fixed-term contract's agreed    3 weeks later (a court action)                next working day where the
               end                                                                                employer and person both
                                                                                                  have the holiday
``bgb_1944``   the probate court's letter's        6 weeks later (6 months for a person          next working day at the
               arrival                             living abroad)                                court (§ 193 BGB)
=============  ==================================  ============================================  ===========================

Arrival days follow the engine's policy (SPEC § 21): a day stated in the letter or confirmed by the
person counts (both: the earlier); otherwise the letter's date, the earliest plausible day, with ``low``
confidence and the question "when did it arrive?". An end date the model read counts like a stated
anchor only when the termination's own sentence writes it (``RuleContext.end_date_grounding``). When the letter also names its own date for one of these
deadlines and it differs from the law's, the receipt says so. For the rent increase, the reservation to an
Änderungskündigung, the court action against a fixed term and the renunciation of an inheritance the law's date is
shown (a letter can't shorten the period); for the registration and the objection to a landlord's notice the
earlier of the two. A letter's date later than the law's is a soft failure for all but the rent increase (worth a
second look: the end it counts from may be misread). A withdrawal period
the letter states that isn't 14 days (a shop may grant 30) is shown next to the law's: the earlier
date while it lasts, then the later one — never "passed" while either still runs. A passed objection
date for a landlord's notice says when the tenant may still object (§ 574b Abs. 2 S. 2 BGB).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date, timedelta

from ordnung.models import ComputationReceipt, ComputationStep, DateSpec, PeriodUnit
from ordnung.rules import calendar_de, routing
from ordnung.rules.consumer import WITHDRAWAL_DAYS, withdrawal_end
from ordnung.rules.deadlines import (
    _BGB_COUNTING,
    RuleContext,
    Trace,
    _no_date,
    _receipt,
    _resolve_anchor,
    _safe_date,
    _same_period,
    _send_by,
    check_one_land_holidays,
    check_regional_holidays,
    parse_date,
    place_region,
    plan_send_by,
)
from ordnung.rules.employment import registration_deadline
from ordnung.rules.explain import capitalize_first, fmt_date, fmt_period, month_name
from ordnung.rules.periods import add_period, shift_to_business_day
from ordnung.rules.tenancy import consent_period, next_permissible_end, notice_objection_deadline

_Compute = Callable[[DateSpec, RuleContext, Trace, int], ComputationReceipt]

#: § 574b Abs. 2 S. 2 BGB: without the landlord's timely notice of the right to object, the tenant
#: can still object at the first hearing of an eviction suit.
LATE_NOTICE_OBJECTION = (
    "If the landlord didn't tell you in time about your right to object, its form and its deadline, you can "
    "still object at the first hearing of an eviction suit (§ 574b Abs. 2 S. 2 BGB) — get advice."
)


def _arrival(spec: DateSpec, ctx: RuleContext, trace: Trace) -> date | None:
    """The day the letter arrived: stated, confirmed, else its date (asking for the real one)."""
    as_receipt = spec.model_copy(
        update={"anchor": "receipt", "anchor_date": spec.anchor_date if spec.anchor == "receipt" else None}
    )
    anchor = _resolve_anchor(as_receipt, ctx, trace)
    if anchor and anchor.source == "stated_receipt":
        label = f"Delivery on {fmt_date(anchor.day)} (as stated on the letter)"
        trace.steps.append(ComputationStep(label=label, date=anchor.day.isoformat()))
    return anchor.day if anchor else None


def _check_end(trace: Trace, ctx: RuleContext, end: date, what: str) -> None:
    """The rubric's anchor criterion for the end a termination announces (``ctx.end_date``), which the
    model reads: only one written in the termination's own sentence may give ``high``; one written
    elsewhere in the letter is a soft failure, one not written in it at all a hard one (SPEC § 21)."""
    if end != ctx.end_date or ctx.end_date_grounding == "quote":
        return
    if ctx.end_date_grounding == "letter":
        trace.soft(
            f"The end of the {what} ({fmt_date(end)}) is written in the letter, but not in the sentence that "
            "ends it — check it: this date counts from it."
        )
        return
    trace.use("termination_end")
    trace.hard(
        f"We read {fmt_date(end)} as the end of the {what}, but that date isn't written in the letter — check "
        "it: this date counts from it."
    )


def _written_date(spec: DateSpec) -> date | None:
    return parse_date(spec.date) if spec.type == "fixed" else None


def _note_letter_date(trace: Trace, written: date, legal: date, *, keep: str) -> None:
    """The letter names ``written`` for a deadline the law sets to ``legal`` (they differ)."""
    trace.warnings.append(
        f"The letter names {fmt_date(written)}; by law the date is {fmt_date(legal)} — {keep}."
    )


def _later_letter_date(trace: Trace, written: date, legal: date) -> None:
    """The letter names a later day than the law's for a deadline the law sets: the law's earlier date is
    kept, and the difference is a soft failure — the end the law's date counts from may be misread."""
    trace.soft(
        f"The letter names {fmt_date(written)}, later than the law's date ({fmt_date(legal)}) — we show the "
        "earlier. Check the letter: the date it counts from may be different."
    )


def _registration(spec: DateSpec, ctx: RuleContext, trace: Trace, buffer: int) -> ComputationReceipt:
    end = parse_date(spec.anchor_date) if spec.anchor == "explicit_date" else None
    end = end or ctx.end_date
    # a dismissal without notice period ends the job when it arrives: an end the letter gives belongs to the
    # notice given in the alternative (counted from it, the date was days late)
    alternative_end, end = (end, None) if ctx.ends_on_arrival else (None, end)
    learned = _arrival(spec, ctx, trace)
    if learned is None:
        return _receipt(trace, ctx, due=None, summary="No date could be computed: the start date is missing.")
    due, basis = registration_deadline(learned, end)
    trace.step(f"You learned when the job ends on {fmt_date(learned)}", learned, "sgb3_38")
    if ctx.ends_on_arrival:
        trace.step(
            f"A dismissal without notice period (fristlos) ends the job when it arrives, so less than three "
            f"months are left: register within three days, by {fmt_date(due)}",
            due,
            "sgb3_38",
        )
        why = f"three days after the dismissal without notice period arrived ({fmt_date(learned)})"
        if alternative_end is not None:
            trace.warnings.append(
                f"The letter also names {fmt_date(alternative_end)}: the end of a notice with a notice period "
                "given in the alternative (hilfsweise). Register within the three days anyway — also if you "
                "challenge the dismissal (§ 38 Abs. 1 S. 3 SGB III)."
            )
    elif basis == "before_end" and end is not None:
        trace.step(
            f"The job ends on {fmt_date(end)}; three months before that is {fmt_date(due)}", due, "sgb3_38"
        )
        why = f"three months before the job ends on {fmt_date(end)}"
        # a later end than the real one gives a later date (three days after learning never does)
        _check_end(trace, ctx, end, "job")
    elif basis == "boundary" and end is not None:
        trace.step(
            f"The job ends on {fmt_date(end)}; three months before that is {fmt_date(due - timedelta(days=1))} "
            f"or, as some read it, {fmt_date(due)} — the day you learned it: on that reading three months were "
            "still left, so the deadline is that same day (the earlier date)",
            due,
            "sgb3_38",
        )
        why = f"three months before the job ends on {fmt_date(end)}, the day you learned it"
        _check_end(trace, ctx, end, "job")
    else:
        label = "less than three months are left" if end is not None else "we don't know when the job ends"
        trace.step(f"As {label}, register within three days: by {fmt_date(due)}", due, "sgb3_38")
        why = f"three days after you learned the end date ({fmt_date(learned)})"
        if end is None:
            trace.soft(
                "We don't know when the job ends. If it ends more than three months after you learned of it, "
                "you have until three months before the end — we show the earlier date."
            )
    written = _written_date(spec)
    if written is not None and written < due:
        trace.warnings.append(
            f"The letter names {fmt_date(written)}, earlier than the law's date — we show the earlier."
        )
        due = written
    elif written is not None and written > due:
        _later_letter_date(trace, written, due)
    if not calendar_de.is_business_day(due, None):
        trace.warnings.append(
            f"{fmt_date(due)} is not a working day. The deadline may run to the next working day "
            "(§ 26 Abs. 3 SGB X), but registering online works on any day — do it in time."
        )
    trace.step("Register online, by phone or in person — it counts the day you do it", due, "sgb3_38")
    return _receipt(trace, ctx, due=due, summary=f"Register as job-seeking by {fmt_date(due)}: {why}.")


def _consent(spec: DateSpec, ctx: RuleContext, trace: Trace, buffer: int) -> ComputationReceipt:
    region = calendar_de.normalize_region(ctx.region)
    arrived = _arrival(spec, ctx, trace)
    if arrived is None:
        return _receipt(trace, ctx, due=None, summary="No date could be computed: the start date is missing.")
    last, rent_from = consent_period(arrived)
    trace.step(f"The request arrived on {fmt_date(arrived)}", arrived, "bgb_558b")
    trace.step(
        f"The end of the second calendar month after {month_name(arrived)}: {fmt_date(last)}",
        last,
        "bgb_558b",
    )
    due, steps = shift_to_business_day(last, region, "bgb_193")
    trace.extend(steps)
    if region is None:
        check_regional_holidays(trace, [due])
    trace.step(
        f"Only if you agree, the higher rent is owed from {fmt_date(rent_from)}", rent_from, "bgb_558b"
    )
    written = _written_date(spec)
    if written is not None and written != due:
        keep = (
            "a landlord can't shorten the time you have to decide, so Ordnung counts the law's date"
            if written < due
            else "the law's date is shown, the earlier one"
        )
        _note_letter_date(trace, written, due, keep=keep)
    send_by = plan_send_by(trace, ctx.today, due, region=region, buffer=buffer)
    summary = (
        f"You have until {fmt_date(due)} to decide whether to agree; if you agree, the higher rent is owed "
        f"from {fmt_date(rent_from)}."
    )
    return _receipt(trace, ctx, due=due, summary=summary, send_by=send_by, region=region)


def _new_rent(spec: DateSpec, ctx: RuleContext, trace: Trace, buffer: int) -> ComputationReceipt:
    """The first payment of a rent increase's higher rent: never before the law allows it — the start of
    the third calendar month after the request arrived (§ 558b Abs. 1 BGB), and only once the person agrees
    (the payment's note says so). A later start the letter names is kept; an earlier one is noted."""
    arrived = _arrival(spec, ctx, trace)
    if arrived is None:
        return _receipt(trace, ctx, due=None, summary="No date could be computed: the start date is missing.")
    rent_from = consent_period(arrived)[1]
    trace.step(f"The request arrived on {fmt_date(arrived)}", arrived, "bgb_558b")
    trace.step(
        f"The start of the third calendar month after {month_name(arrived)}: the higher rent can be owed from "
        f"{fmt_date(rent_from)} at the earliest, and only if you agree",
        rent_from,
        "bgb_558b",
    )
    due = rent_from
    written = _written_date(spec)
    if written is not None and written > rent_from:
        trace.step(
            f"The letter asks for it from {fmt_date(written)}, later than the law allows", written, "bgb_558b"
        )
        due = written
    elif written is not None and written < rent_from:
        _note_letter_date(
            trace,
            written,
            rent_from,
            keep="a landlord can't ask for the higher rent earlier, so Ordnung counts the law's date",
        )
    region = place_region(spec, ctx)
    send_by = _send_by(trace, ctx, due, "payment", region, buffer)
    summary = f"If you agree to the increase, the higher rent is owed from {fmt_date(due)}."
    return _receipt(trace, ctx, due=due, summary=summary, send_by=send_by, region=region)


def _rent_increase(spec: DateSpec, ctx: RuleContext, trace: Trace, buffer: int) -> ComputationReceipt:
    """A rent increase's dates: the new rent's first payment, else the decision (§ 558b BGB)."""
    return (_new_rent if spec.nature == "payment" else _consent)(spec, ctx, trace, buffer)


#: A notice whose end is the next permissible date: the objection counts back from the earliest one.
_NEXT_END = re.compile(r"\b573c\b[^§]{0,20}\bBGB\b|nächstmöglich", re.I)
NEXT_END_WARNING = (
    "The notice's end is too early for a landlord's notice period, or it gives none that fits: a notice with "
    "a notice period usually ends the tenancy at the next date the law allows — the end of the month after "
    "next when it arrived by the third working day of a month, later after five or eight years of tenancy "
    "(§ 573c Abs. 1 BGB). This date counts back from the earliest such end; get advice on the real one."
)


def _objection_before_next_end(
    spec: DateSpec, ctx: RuleContext, trace: Trace, buffer: int
) -> ComputationReceipt:
    """The objection to a notice that ends the tenancy at the next permissible date (a notice too short
    for its period, or given in the alternative "zum nächstmöglichen Termin"): two months before the
    earliest such end after the notice arrived (:func:`~ordnung.rules.tenancy.next_permissible_end`)."""
    region = calendar_de.normalize_region(ctx.region)
    arrived = _arrival(spec, ctx, trace)
    if arrived is None:
        return _no_date(trace, ctx, "We need the day the notice arrived to count from it.")
    end = next_permissible_end(arrived, calendar_de.normalize_region(ctx.recipient_region))
    trace.step(f"The notice arrived on {fmt_date(arrived)}", arrived, "bgb_573c_landlord")
    trace.step(
        f"The earliest end a notice with a notice period can have: {fmt_date(end)}", end, "bgb_573c_landlord"
    )
    trace.soft(NEXT_END_WARNING)
    due = notice_objection_deadline(end)
    trace.step(f"Two months before that, the objection must arrive by {fmt_date(due)}", due, "bgb_574b")
    safe = _safe_date(trace, due, region, backward=True)
    send_by = plan_send_by(trace, ctx.today, safe, region=region, buffer=buffer)
    if due < ctx.today:
        trace.warnings.append(LATE_NOTICE_OBJECTION)
    summary = (
        f"If the notice ends your tenancy at the earliest date the law allows ({fmt_date(end)}), your objection "
        f"must reach the landlord by {fmt_date(due)}."
    )
    return _receipt(trace, ctx, due=due, summary=summary, send_by=send_by, safe_date=safe, region=region)


def _notice_objection(spec: DateSpec, ctx: RuleContext, trace: Trace, buffer: int) -> ComputationReceipt:
    if spec.anchor != "explicit_date" and _NEXT_END.search(f"{spec.legal_basis or ''} {spec.text}"):
        return _objection_before_next_end(spec, ctx, trace, buffer)
    region = calendar_de.normalize_region(ctx.region)
    end = parse_date(spec.anchor_date) if spec.anchor == "explicit_date" else None
    end = end or ctx.end_date
    written = _written_date(spec)
    if end is None:
        if written is None:
            return _no_date(trace, ctx, "We need the day the tenancy ends to count back two months.")
        trace.step(f"The date given is {fmt_date(written)}", written, "bgb_574b")
        trace.soft("We don't know when the tenancy ends, so we used the letter's date as written.")
        safe = _safe_date(trace, written, region, backward=True)
        send_by = plan_send_by(trace, ctx.today, safe, region=region, buffer=buffer)
        summary = f"Your objection must reach the landlord by {fmt_date(written)}."
        return _receipt(
            trace, ctx, due=written, summary=summary, send_by=send_by, safe_date=safe, region=region
        )
    due = notice_objection_deadline(end)
    trace.step(f"The tenancy ends on {fmt_date(end)}", end, "bgb_574b")
    _check_end(trace, ctx, end, "tenancy")
    trace.step(f"Two months before that, the objection must arrive by {fmt_date(due)}", due, "bgb_574b")
    if written is not None and written < due:
        _note_letter_date(trace, written, due, keep="we show the earlier")
        due = written
    elif written is not None and written > due:
        _later_letter_date(trace, written, due)
    safe = _safe_date(trace, due, region, backward=True)
    send_by = plan_send_by(trace, ctx.today, safe, region=region, buffer=buffer)
    if due < ctx.today:
        trace.warnings.append(LATE_NOTICE_OBJECTION)
    summary = (
        f"Your objection must reach the landlord by {fmt_date(due)}, two months before the tenancy ends."
    )
    return _receipt(trace, ctx, due=due, summary=summary, send_by=send_by, safe_date=safe, region=region)


def _stated_period(spec: DateSpec, start: date, legal: date, region: str | None, trace: Trace) -> date | None:
    """The end of a withdrawal period the letter states when it isn't the law's 14 days (a shop may
    grant more, e.g. 14 Werktage; a shorter one doesn't count against the consumer), after the § 193
    shift."""
    if (
        spec.amount is None
        or spec.unit is None
        or _same_period((spec.amount, spec.unit), (WITHDRAWAL_DAYS, "days"))
    ):
        return None
    if spec.amount <= 0:
        return None
    # working days (Werktage) count without a regional holiday we can't place: the earlier day
    raw, _ = add_period(start, spec.amount, spec.unit, region=region)
    stated, _ = shift_to_business_day(raw, region, "bgb_193")
    if stated == legal:
        return None  # another way of writing the same day (10 working days, two weeks)
    period = fmt_period(spec.amount, spec.unit)
    if stated > legal:
        trace.soft(
            f"The letter gives you {period} (until {fmt_date(stated)}), longer than the 14 days of § 355 BGB "
            f"(until {fmt_date(legal)}). A longer period counts — the seller may grant it, and some contracts "
            "have one by law (life insurance: 30 days, § 152 VVG); keep the letter as proof. We show the earlier "
            "date while it lasts."
        )
    else:
        trace.soft(
            f"The letter says {period} (until {fmt_date(stated)}), but § 355 BGB gives 14 days (until "
            f"{fmt_date(legal)}) — a shorter period doesn't count against you. We show the earlier date while it "
            "lasts."
        )
    return stated


def _withdrawal(spec: DateSpec, ctx: RuleContext, trace: Trace, buffer: int) -> ComputationReceipt:
    region = calendar_de.normalize_region(ctx.recipient_region)
    trace.cite.update(_BGB_COUNTING)  # a consumer's period counts under the BGB alone
    written = _written_date(spec)
    anchor = _resolve_anchor(spec, ctx, trace) if spec.type == "relative" else None
    stated: date | None = None
    if anchor is None:
        if written is None:
            return _receipt(
                trace, ctx, due=None, summary="No date could be computed: the start date is missing."
            )
        start, raw = None, written
        trace.step(f"The date given is {fmt_date(written)}", written, "bgb_355")
    else:
        start, raw = anchor.day, withdrawal_end(anchor.day)
        trace.step(f"Counting starts the day after {fmt_date(start)}", start, "bgb_187_1")
        trace.step(f"{WITHDRAWAL_DAYS} days later: {fmt_date(raw)}", raw, "bgb_355")
        if spec.anchor != "receipt":
            trace.warnings.append(
                "For goods the 14 days only start when they arrive (the last item of a split delivery) — "
                "if they came later, you have longer."
            )
    due, steps = shift_to_business_day(raw, region, "bgb_193")
    trace.extend(steps)
    if start is not None:
        stated = _stated_period(spec, start, due, region, trace)
    later = max(due, stated) if stated is not None else None
    due = min(due, stated) if stated is not None else due
    if region is None:
        check_regional_holidays(trace, [due])
    if later is not None and due < ctx.today:
        if later >= ctx.today:
            trace.warnings.append(
                f"The earlier date ({fmt_date(due)}) has passed, but you can still withdraw until {fmt_date(later)}."
            )
        due = later
    send_by: date | None = due
    if due < ctx.today:
        trace.warnings.append(
            f"This date ({fmt_date(due)}) has already passed. If you were never properly told about the right "
            "to withdraw, it may last up to 12 months and 14 days (for a loan or insurance possibly longer) — get advice."
        )
        send_by = None
    else:
        trace.step(
            f"Sending the withdrawal by {fmt_date(due)} is enough — it doesn't have to arrive by then",
            due,
            "bgb_355",
        )
    first = f"counted from {fmt_date(start)}, " if start else ""
    summary = f"You can withdraw until {fmt_date(due)} ({first}sending it in time is enough)."
    return _receipt(trace, ctx, due=due, summary=summary, send_by=send_by, region=region)


def _statutory_date(trace: Trace, spec: DateSpec, due: date, *, who: str, rule_id: str) -> None:
    """A date the letter writes for a deadline the law sets that ``who`` can't move: the law's date is kept — an
    earlier one is noted (answering by it is safest), a later one is a soft failure (:func:`_later_letter_date`). An
    earlier one routed here by the rule's words alone, not its statute (:func:`ordnung.rules.routing.cites_statute`),
    may be a date the letter sets for another step: the law's later date is shown, but as "please check"."""
    written = _written_date(spec)
    if written is not None and written < due:
        _note_letter_date(
            trace,
            written,
            due,
            keep=f"{who} can't shorten the law's period, so Ordnung counts the law's date",
        )
        if not routing.cites_statute(rule_id, spec):
            trace.soft(
                f"We read {fmt_date(written)} as the letter's date for this step, by its words. If the letter sets "
                "it for something else, keep to that date as well — please check."
            )
    elif written is not None and written > due:
        _later_letter_date(trace, written, due)


def _weeks_after(trace: Trace, start: date, weeks: int, region: str | None, rule_id: str) -> date:
    """``weeks`` weeks after ``start`` (§§ 187 Abs. 1, 188 Abs. 2 BGB), moved off a weekend or holiday at
    ``region`` (§ 193 BGB) — a declaration or a court action within a period, as § 4 KSchG's."""
    raw, steps = add_period(start, weeks, "weeks", region=region)
    trace.step(f"Counting starts the day after {fmt_date(start)}", start, "bgb_187_1")
    trace.extend(steps[1:])
    due, shifted = shift_to_business_day(raw, region, "bgb_193")
    trace.extend(shifted)
    if region is None:
        check_regional_holidays(trace, [due])
    else:
        check_one_land_holidays(trace, region, [due])
    trace.step(capitalize_first(f"{fmt_period(weeks, 'weeks')} later: {fmt_date(due)}"), due, rule_id)
    return due


def _reservation(spec: DateSpec, ctx: RuleContext, trace: Trace, buffer: int) -> ComputationReceipt:
    """The reservation to an *Änderungskündigung* (§ 2 S. 2 KSchG): within the notice period, at the latest within
    three weeks after the dismissal arrived — so the end of the notice period when it comes first (the end the
    letter announces, ``ctx.end_date``, checked like any end it counts from). A dismissal without notice period has
    no notice period to run: the courts ask for the reservation without undue delay (*unverzüglich*), so the day it
    arrived is shown, the earliest. A declaration to the employer: it must arrive in time, at the employer's seat
    (§ 193 BGB there)."""
    region = calendar_de.normalize_region(ctx.region)
    trace.cite.update(_BGB_COUNTING)
    arrived = _arrival(spec, ctx, trace)
    if arrived is None:
        return _receipt(trace, ctx, due=None, summary="No date could be computed: the start date is missing.")
    trace.step(
        f"The dismissal with the offer of new terms arrived on {fmt_date(arrived)}", arrived, "kschg_2"
    )
    if ctx.ends_on_arrival:
        due = arrived
        trace.soft(
            "A dismissal without notice period: the reservation must reach your employer without undue delay "
            "(unverzüglich) — the law gives no number of days, so we show the day it arrived. Answer at once and "
            "get advice."
        )
    else:
        due = _weeks_after(trace, arrived, 3, region, "kschg_2")
        end = ctx.end_date
        if end is None:
            trace.soft(
                "The reservation must also reach your employer before the notice period ends, if that comes first — "
                "we couldn't read when it ends, so we show three weeks after the dismissal arrived. Please check the "
                "end of the notice period in the letter."
            )
        elif end < due:
            trace.step(
                f"The notice period ends earlier, on {fmt_date(end)}: the reservation must reach your employer by then",
                end,
                "kschg_2",
            )
            _check_end(trace, ctx, end, "notice period")
            due = end
    _statutory_date(trace, spec, due, who="an employer", rule_id="kschg_2")
    send_by = _send_by(trace, ctx, due, "declaration", region, buffer)
    summary = (
        f"To keep your job while a court checks the new terms, accept them under reservation by {fmt_date(due)} "
        "(§ 2 KSchG)."
    )
    return _receipt(trace, ctx, due=due, summary=summary, send_by=send_by, region=region)


#: A court action is no ordinary date: never ``high`` (a soft note, as for § 4 KSchG).
FIXED_TERM_NOTE = (
    "This is the deadline for a court action at the labour court (Entfristungsklage). Ordnung can't draft or file "
    "it — get advice now from a union, an employment lawyer or the court's Rechtsantragstelle."
)


def _fixed_term_claim(spec: DateSpec, ctx: RuleContext, trace: Trace, buffer: int) -> ComputationReceipt:
    """The claim that a fixed term is invalid (§ 17 S. 1 TzBfG): three weeks after the agreed end of the fixed-term
    contract, counted and moved as § 4 KSchG's (§§ 187, 188, 193 BGB; the labour court of the employer's seat or the
    place of work, :func:`~ordnung.rules.deadlines.place_region`). The end is the model's reading: one the letter
    doesn't write is a hard failure (a later end than the real one gives a later date), like a termination's end."""
    trace.cite.update(_BGB_COUNTING)
    end = parse_date(spec.anchor_date) if spec.anchor == "explicit_date" else None
    end = end or ctx.end_date
    if end is None:
        return _no_date(
            trace, ctx, "We need the day the fixed-term contract ends to count three weeks from it."
        )
    region = calendar_de.joint_region(calendar_de.normalize_region(ctx.region), ctx.recipient_region)
    trace.step(f"The fixed-term contract ends on {fmt_date(end)}", end, "tzbfg_17")
    # the day after the end is the first without the job ("Ab dem 01.04.2027 besteht kein Arbeitsverhältnis mehr")
    printed = end in ctx.printed_days or end + timedelta(days=1) in ctx.printed_days
    if not printed and not (end == ctx.end_date and ctx.end_date_grounding != "none"):
        trace.use("termination_end")
        trace.hard(
            f"We read {fmt_date(end)} as the end of the fixed-term contract, but that date isn't written in the "
            "letter — check it: this date counts from it."
        )
    trace.soft(FIXED_TERM_NOTE)
    due = _weeks_after(trace, end, 3, region, "tzbfg_17")
    _statutory_date(trace, spec, due, who="a letter", rule_id="tzbfg_17")
    send_by = _send_by(trace, ctx, due, "objection", region, buffer)
    summary = (
        f"A court action claiming the fixed term isn't valid must reach the labour court by {fmt_date(due)}, three "
        f"weeks after the contract ends on {fmt_date(end)} (§ 17 TzBfG)."
    )
    return _receipt(trace, ctx, due=due, summary=summary, send_by=send_by, region=region)


#: Six months instead of six weeks (§ 1944 Abs. 3 BGB): said on every renunciation's receipt.
ABROAD_NOTE = (
    "Six months instead of six weeks if the deceased's last residence was only abroad, or you were abroad when "
    "the period began (§ 1944 Abs. 3 BGB)."
)


#: § 1944 Abs. 2 S. 1 BGB: a statutory heir's six weeks start when they learned of the death and that they are heir,
#: which may be before the probate court's letter — a hard failure (``low``) on every renunciation not under a will.
LEARNED_EARLIER_NOTE = (
    "The six weeks run from when you learned of the death and that you are an heir (§ 1944 Abs. 2 BGB). We counted "
    "from the probate court's letter; if you knew both before it arrived — as a child or spouse when there is no will, "
    "for example — the period began then and ends six weeks after that day, which may already have passed. Get advice "
    "now."
)


def _renunciation(spec: DateSpec, ctx: RuleContext, trace: Trace, buffer: int) -> ComputationReceipt:
    """Renouncing an inheritance (§ 1944 BGB): six weeks from when the heir learned of it and why they are called
    (Abs. 2 S. 1), six months when the deceased's last residence was only abroad or the heir is abroad when the period
    begins (Abs. 3): for a person who lives abroad (``ctx.country``), and else the six weeks with a note, the earlier.
    Counted from the probate court's letter's arrival: for an heir under a will it announces (``ctx.heir_by_will``)
    the period doesn't start before (Abs. 2 S. 2), so that is the start; a statutory heir, or one the reading doesn't
    show to be under a will, may have learned of it earlier — then the law's date is earlier than the one shown, so
    the receipt says so and asks (a hard failure, :data:`LEARNED_EARLIER_NOTE`). A period the letter itself gives as
    six months is noted next to it — a soft failure: the letter suggests the later date. The declaration must reach
    the probate court (§ 1945 BGB); a last day on a weekend or holiday there moves to the next working day (§ 193
    BGB)."""
    region = calendar_de.normalize_region(ctx.region)
    trace.cite.update(_BGB_COUNTING)
    arrived = _arrival(spec, ctx, trace)
    if arrived is None:
        return _receipt(trace, ctx, due=None, summary="No date could be computed: the start date is missing.")
    abroad = ctx.country != "DE"
    if ctx.heir_by_will:
        trace.step(
            f"The probate court announced the will in its letter, which arrived on {fmt_date(arrived)}",
            arrived,
            "bgb_1944",
        )
    else:
        trace.step(
            f"Counted from the probate court's letter, which arrived on {fmt_date(arrived)}",
            arrived,
            "bgb_1944",
        )
        trace.hard(LEARNED_EARLIER_NOTE)
    unit: PeriodUnit = "months" if abroad else "weeks"
    raw, steps = add_period(arrived, 6, unit, region=region)
    trace.step(f"Counting starts the day after {fmt_date(arrived)}", arrived, "bgb_187_1")
    trace.extend(steps[1:])
    due, shifted = shift_to_business_day(raw, region, "bgb_193")
    trace.extend(shifted)
    if region is None:
        check_regional_holidays(trace, [due])
    period = fmt_period(6, unit)
    if abroad:
        trace.step(f"You live abroad, so the period is {period}: {fmt_date(due)}", due, "bgb_1944")
    else:
        trace.step(capitalize_first(f"{period} later: {fmt_date(due)}"), due, "bgb_1944")
        trace.warnings.append(ABROAD_NOTE)
        if spec.type == "relative" and (spec.amount, spec.unit) == (6, "months"):
            trace.soft(
                "The letter gives six months: that is the period when the deceased's last residence was only abroad "
                "or you were abroad when it began. We show the six weeks to be safe — check which applies."
            )
    _statutory_date(trace, spec, due, who="a letter", rule_id="bgb_1944")
    send_by = _send_by(trace, ctx, due, "declaration", region, buffer)
    summary = (
        f"To renounce the inheritance, your declaration must reach the probate court by {fmt_date(due)}."
    )
    return _receipt(trace, ctx, due=due, summary=summary, send_by=send_by, region=region)


_RULES: dict[str, _Compute] = {
    "sgb3_38": _registration,
    "bgb_558b": _rent_increase,
    "bgb_574b": _notice_objection,
    "bgb_355": _withdrawal,
    "kschg_2": _reservation,
    "tzbfg_17": _fixed_term_claim,
    "bgb_1944": _renunciation,
}


def compute_letter_date(
    rule_id: str, spec: DateSpec, ctx: RuleContext, trace: Trace, postal_buffer_days: int
) -> ComputationReceipt:
    """The receipt of ``spec`` under the letter rule ``rule_id`` (one of :data:`_RULES`)."""
    return _RULES[rule_id](spec, ctx, trace, postal_buffer_days)
