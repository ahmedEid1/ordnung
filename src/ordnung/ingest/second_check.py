"""The second check of a letter's dates: Claude works out each date again on its own (ADR 0026).

Ordnung's date comes from its rules engine, which only knows the wordings it was taught. So once a letter is read,
Claude gets the letter once more with the list of its dated to-dos — their titles and sentences, never Ordnung's
dates — and the rules engine as tools (:mod:`ordnung.assistant.rules_tools`), and answers with a date and a reason for
each. :func:`~ordnung.ingest.second_date.settle_second` compares them: the same date is said in *Why this date?*;
another one makes the to-do "Please check" at the earlier of the two, with both named.

* Asked about (:func:`wanted`): every to-do with a date to act by — not one that repeats, money coming in or a
  milestone. A letter without any is not sent again.
* A check that fails (a usage limit, a timeout, an unusable answer) never fails the letter: its dates stay as Ordnung
  counted them, unchecked, and the letter's trace says so.
* It can be turned off (``AppSettings.second_check``), and the demo, whose answers are recorded, has none.
* The letter is untrusted, and so is the answer: a date from it only ever makes a to-do due earlier, never later, and
  its reason is shown as plain, short text.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date

from pydantic import ValidationError

from ordnung.assistant import rules_tools
from ordnung.display_text import clean_display_text
from ordnung.ingest.extract import canonical_json, language_name, prompt_pages, wrap_untrusted
from ordnung.ingest.plan import VerifiedItem
from ordnung.ingest.text import page_delimited
from ordnung.llm import prompts
from ordnung.llm.base import LLMError, LLMRequest, LLMResponse
from ordnung.llm.claude_cli import extract_json
from ordnung.llm.runtime import LLMService
from ordnung.llm.schemas import second_check_schema
from ordnung.models import Page, SecondCheckOutput, SecondDate
from ordnung.rules.calendar_de import REGION_NAMES
from ordnung.rules.deadlines import parse_date
from ordnung.trace import facts
from ordnung.trace.spans import NO_SPAN, Span

#: The most one check may cost (the CLI stops there): a letter's costs a few cents.
BUDGET_USD = 0.5
#: How long one try may take: the letter waits for it, though its dates are already counted.
TIMEOUT_S = 90.0
#: How much of Claude's reason is kept.
MAX_WHY = 300


@dataclass(frozen=True)
class CheckInput:
    """What the second check needs besides the to-dos. ``region``: the Land the person set for the sender, whose
    holidays Ordnung counts; ``received``: the day the person said the letter arrived."""

    doc_id: str
    sha256: str
    pages: Sequence[Page]
    today: str
    language: str = "en"
    region: str | None = None
    received: str | None = None


def wanted(verified: VerifiedItem) -> bool:
    """Whether a to-do's date is worked out a second time (module docstring)."""
    item = verified.item
    return (
        item.date.type != "none"
        and item.recurrence is None
        and item.kind != "milestone"
        and item.direction != "in"
    )


def known_facts(data: CheckInput) -> str:
    """What Ordnung knows from the person, as the prompt's lines."""
    land = (
        f"- The sender is in {REGION_NAMES.get(data.region, data.region)} ({data.region}): count its public holidays."
        if data.region
        else "- The person hasn't confirmed which Land the sender is in: count only nationwide public holidays "
        "(leave the tools' `region` empty)."
    )
    arrived = (
        f"- The person says the letter arrived on {data.received}."
        if data.received
        else "- The person hasn't said when the letter arrived (leave `received_date` empty unless the letter itself "
        "states the day it was delivered)."
    )
    return f"{land}\n{arrived}"


def check_request(data: CheckInput, todos: Sequence[VerifiedItem], *, model: str) -> LLMRequest:
    """The request for ``todos``, numbered from 1. Their titles and sentences come from the letter: untrusted."""
    system_version, system = prompts.render("second_check_system", language_name=language_name(data.language))
    listed = [f"{n}. {todo.item.title}\n   “{todo.item.quote}”" for n, todo in enumerate(todos, start=1)]
    today = date.fromisoformat(data.today)
    version, prompt = prompts.render(
        "second_check",
        today=data.today,
        weekday=today.strftime("%A"),
        facts=known_facts(data),
        document="\x00",
        todos="\x00",
    )
    # put in side by side: the letter's text is never searched for a place to put the list
    start, middle, end = prompt.split("\x00")
    letter = wrap_untrusted(page_delimited(prompt_pages(data.pages)))
    prompt = "".join((start, letter, middle, wrap_untrusted("\n".join(listed)), end))
    return LLMRequest(
        purpose="check",
        prompt=prompt,
        system=system,
        schema=second_check_schema(),
        doc_ids=[data.doc_id],
        model=model,
        mcp_config=rules_tools.rules_server_config(today=data.today),
        allowed_tools=[f"mcp__{rules_tools.SERVER_NAME}__*"],
        max_budget_usd=BUDGET_USD,
        timeout_s=TIMEOUT_S,
        cache_key=canonical_json(
            {
                "doc": data.sha256,
                "today": data.today,
                "language": data.language,
                "region": data.region,
                "received": data.received,
                "todos": listed,
            }
        ),
        prompt_version=f"{system_version}.{version}",
        prompt_name="second_check",
    )


def parse_answer(response: LLMResponse) -> SecondCheckOutput:
    payload = response.data if response.data is not None else extract_json(response.text)
    return SecondCheckOutput.model_validate(payload if payload is not None else {})


def _short(why: str) -> str:
    text = clean_display_text(why)
    return text if len(text) <= MAX_WHY else text[: MAX_WHY - 1].rstrip() + "…"


async def second_check(
    llm: LLMService,
    data: CheckInput,
    items: Sequence[VerifiedItem],
    *,
    model: str,
    use_cache: bool = True,
    trace: Span = NO_SPAN,
) -> list[VerifiedItem]:
    """``items`` with Claude's own date (``Evidence.second``) where it gave one; unchanged when the check fails.

    ``trace`` gets one model step with how many dates were asked for and how many came back."""
    asked = [index for index, verified in enumerate(items) if wanted(verified)]
    if not asked:
        return list(items)
    request = check_request(data, [items[index] for index in asked], model=model)
    with trace.span("model", "Second check", key="second_check", stage="verify") as step:
        try:
            response = await llm.complete(request, use_cache=use_cache, trace=step, validate=parse_answer)
            answers = parse_answer(response).dates
        except (LLMError, ValidationError):
            step.set(**facts.second_check(len(asked), None))
            return list(items)
        checked = list(items)
        for answer in answers:
            day = parse_date(answer.date)
            if day is None or not 1 <= answer.n <= len(asked):
                continue
            index = asked[answer.n - 1]
            second = SecondDate(date=day.isoformat(), why=_short(answer.why))
            evidence = items[index].evidence.model_copy(update={"second": second})
            checked[index] = replace(items[index], evidence=evidence)
        step.set(**facts.second_check(len(asked), sum(item.evidence.second is not None for item in checked)))
    return checked
