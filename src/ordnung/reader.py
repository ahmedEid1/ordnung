"""Reading a letter: Claude says what it means and which rule applies; the calculator works out each date."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import date
from typing import Any, Literal

from anthropic import beta_async_tool
from anthropic.lib.tools import ToolError
from anthropic.types.beta import BetaContentBlockParam
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .claude import EFFORT, FALLBACK, MODEL, ClaudeError, client, cost, readable_errors, system_prompt
from .documents import for_claude, has_date, page_texts
from .law import RULES, Claim, LawError, Receipt, compute

OnDeadline = Callable[[Receipt], Awaitable[None]]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Action(_Strict):
    title: str = Field(description="What to do, as a short command: 'Pay the back tax'.")
    detail: str = Field(description="One or two sentences: how, and what happens otherwise.")
    kind: Literal["pay", "object", "reply", "send_documents", "attend", "cancel", "other"]
    optional: bool
    deadline: str | None = Field(description="The id the deadline tool returned, or null if there is no deadline.")
    quote: str


class Payment(_Strict):
    amount: float
    currency: str
    recipient: str
    iban: str | None
    reference: str | None = Field(description="What to write as the payment reference (Verwendungszweck).")


class Reading(_Strict):
    """Claude's answer."""

    sender: str
    title: str = Field(description="What kind of letter this is, in a few words: 'Tax assessment for 2025'.")
    letter_date: date | None
    summary: str
    actions: list[Action]
    payment: Payment | None
    warnings: list[str]
    reply_ideas: list[str]


class Result(BaseModel):
    """A reading together with the facts behind its deadlines, by id. The dates themselves are never stored."""

    reading: Reading
    claims: dict[str, Claim]
    cost: float


_TOOL = "Works out one deadline under German law and returns its date, the steps and an id.\n\nRules:\n" + "\n".join(
    f"- {name}: {rule.use}" for name, rule in RULES.items()
)


async def read(
    pdf: bytes, *, language: str = "English", arrived_on: date | None = None, on_deadline: OnDeadline | None = None
) -> Result:
    """What the letter says and wants, explained in ``language``. ``on_deadline`` hears of each date as it is found."""
    texts = await asyncio.to_thread(page_texts, pdf)
    claims: dict[str, Claim] = {}

    async def deadline(**facts: Any) -> str:
        try:
            claim = Claim.model_validate(facts)
            receipt = compute(claim, arrived_on)
            if receipt.due and claim.letter_date and receipt.due < claim.letter_date:
                raise LawError(f"This gives {receipt.due}, before the letter was written. Check the dates.")
        except (LawError, ValidationError) as error:
            raise ToolError(str(error)) from error
        name = f"d{len(claims) + 1}"
        claims[name] = claim
        steps = [f"{step.day}: {step.text}" for step in receipt.steps]
        answer = {"id": name, "due": receipt.due and str(receipt.due), "steps": steps, "notes": receipt.notes}
        printed = claim.event_date
        if any(texts) and printed and not has_date(texts, printed):
            answer["check"] = f"{printed} isn't printed in the letter. Make sure it follows from what is."
        if on_deadline:
            await on_deadline(receipt)
        return json.dumps(answer, ensure_ascii=False)

    question: list[BetaContentBlockParam] = [
        *await asyncio.to_thread(for_claude, pdf),
        {"type": "text", "text": f"Explain this letter to me. Write in {language}."},
    ]
    spent = 0.0
    with readable_errors():
        runner = client().beta.messages.tool_runner(
            model=MODEL,
            max_tokens=16_000,
            system=system_prompt("read"),
            tools=[beta_async_tool(deadline, description=_TOOL, input_schema=Claim, strict=True)],
            messages=[{"role": "user", "content": question}],
            output_config={"effort": EFFORT},
            output_format=Reading,
            cache_control={"type": "ephemeral"},
            max_iterations=6,
            thread=False,  # a message thread may skip the fallback
            **FALLBACK,
        )
        async for message in runner:
            spent += cost(message.usage)
    if message.stop_reason != "end_turn" or message.parsed_output is None:
        raise ClaudeError(f"Claude couldn't finish reading this letter ({message.stop_reason}). Please try again.")
    reading = message.parsed_output
    for action in reading.actions:
        if action.deadline not in claims:
            action.deadline = None
    return Result(reading=reading, claims=claims, cost=spent)
