"""A to-do's two dates, side by side: Ordnung's and the one Claude worked out on its own (ADR 0026,
:mod:`ordnung.ingest.second_check`).

* The same date: *Why this date?* says that both got it.
* Two dates: the earlier one is kept — acting by it is on time whichever is right — with ``low`` confidence, a warning
  that names both and Claude's reason, and rule ``second_check``; the to-do is "Please check". A date before the
  letter's own is no day to act by: Ordnung's is kept, and the to-do is still "Please check".
* Ordnung's date has changed since they were compared (the person said when the letter arrived, or where the sender
  is): Claude's no longer counts, but the doubt stays until the person answers — unless Ordnung now gets Claude's date.
"""

from __future__ import annotations

from typing import NamedTuple

from ordnung.models import ComputationReceipt, ComputationStep, DateSpec, SecondDate
from ordnung.rules import RuleContext, catalog, compute_due
from ordnung.rules.deadlines import parse_date
from ordnung.rules.explain import fmt_date

SECOND_CHECK = "second_check"
#: The steps that say when to send something: they belong to the date that is kept.
_SENDING = ("postal_buffer", "bgb_675s", "safe_date")


class Compared(NamedTuple):
    """The receipt to keep, Claude's date as compared with Ordnung's, and whether the two differ."""

    receipt: ComputationReceipt
    second: SecondDate
    doubted: bool


def differs(second: SecondDate | None) -> bool:
    """Whether Claude's date was another than Ordnung's when they were compared."""
    return second is not None and second.ours is not None and second.ours != second.date


def _step(label: str, day: str | None) -> ComputationStep:
    return ComputationStep(
        label=label, date=day, rule_id=SECOND_CHECK, citation=catalog.citation(SECOND_CHECK)
    )


def compare(
    receipt: ComputationReceipt,
    second: SecondDate,
    spec: DateSpec,
    ctx: RuleContext,
    *,
    postal_buffer_days: int,
    confirmed: bool = False,
) -> Compared:
    """Ordnung's ``receipt`` for a to-do (its date ``spec``, computed in ``ctx``) beside Claude's date (module
    docstring). ``confirmed``: the person checked the to-do, so an older doubt is settled."""
    ours, theirs = parse_date(receipt.due_date), parse_date(second.date)
    if ours is None or theirs is None:
        return Compared(receipt, second, False)
    if ours == theirs:
        agreed = _step(f"Claude worked the date out on its own too and got the same: {fmt_date(ours)}", None)
        return Compared(
            _with(receipt, steps=[*receipt.steps, agreed]),
            second.model_copy(update={"ours": receipt.due_date}),
            False,
        )
    before = parse_date(second.ours)
    if before is not None and before != ours:
        if before == theirs or confirmed:  # they agreed on the facts of that day, or the person settled it
            return Compared(receipt, second, False)
        note = (
            f"When Ordnung read this letter, Claude got {fmt_date(theirs)} for this and Ordnung {fmt_date(before)}. "
            "Ordnung's date has changed since, so check it against the letter."
        )
        return Compared(_with(receipt, warnings=[*receipt.warnings, note], confidence="low"), second, True)
    keeps_theirs = theirs < ours and (ctx.document_date is None or theirs >= ctx.document_date)
    kept, other = (theirs, ours) if keeps_theirs else (ours, theirs)
    why = f" {second.why}" if second.why else ""
    steps = [
        *(step for step in receipt.steps if not keeps_theirs or step.rule_id not in _SENDING),
        _step(f"Claude worked the date out on its own and got {fmt_date(theirs)}.{why}", second.date),
    ]
    reason = (
        "Claude's is before the letter was written"
        if kept > other
        else "ask the sender which day it is"
        if spec.nature == "appointment"
        else "acting by it is on time whichever is right"
    )
    steps.append(_step(f"The two differ: we keep {fmt_date(kept)} — {reason}", kept.isoformat()))
    update: dict[str, object] = {}
    if keeps_theirs:
        fixed = DateSpec(type="fixed", date=second.date, shift_rule="none", nature=spec.nature)
        own = compute_due(fixed, ctx, postal_buffer_days=postal_buffer_days)
        steps += [step for step in own.steps if step.rule_id in _SENDING]
        update = {"due_date": own.due_date, "send_by": own.send_by, "safe_date": own.safe_date}
    warning = (
        f"Ordnung counted {fmt_date(ours)}; Claude, working it out on its own, got {fmt_date(theirs)}.{why} "
        f"We keep {fmt_date(kept)} until you say which is right."
    )
    rule_ids = [rule for rule in receipt.rule_ids if not keeps_theirs or rule not in _SENDING]
    if keeps_theirs:
        rule_ids += [
            step.rule_id for step in steps if step.rule_id in _SENDING and step.rule_id not in rule_ids
        ]
    settled = _with(
        receipt,
        **update,
        steps=steps,
        rule_ids=[*rule_ids, SECOND_CHECK],
        warnings=[*receipt.warnings, warning],
        summary=f"{receipt.summary} Claude got {fmt_date(theirs)}; we keep {fmt_date(kept)}.".strip(),
        confidence="low",
    )
    return Compared(settled, second.model_copy(update={"ours": receipt.due_date}), True)


def _with(receipt: ComputationReceipt, **update: object) -> ComputationReceipt:
    return receipt.model_copy(update=update)
