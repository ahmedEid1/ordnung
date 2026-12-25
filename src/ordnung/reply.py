"""Writing back: a German letter from what the reader wants to say."""

import asyncio
from collections.abc import AsyncIterator
from datetime import date

from .claude import EFFORT, FALLBACK, MODEL, ClaudeError, client, readable_errors, system_prompt
from .documents import for_claude
from .reader import Reading


async def write_reply(pdf: bytes, reading: Reading, wish: str, language: str) -> AsyncIterator[str]:
    """The reply as it is written: the German letter, a line with ``---``, and what it says in ``language``."""
    request = (
        f"What the letter wants from me: {reading.summary}\n\n"
        f"What I want to write back: {wish}\n\n"
        f"Today is {date.today():%d.%m.%Y}. My language is {language}."
    )
    letter = await asyncio.to_thread(for_claude, pdf)
    with readable_errors():
        async with client().beta.messages.stream(
            model=MODEL,
            max_tokens=16_000,
            system=system_prompt("reply"),
            messages=[{"role": "user", "content": [*letter, {"type": "text", "text": request}]}],
            output_config={"effort": EFFORT},
            **FALLBACK,
        ) as stream:
            async for text in stream.text_stream:
                yield text
            message = await stream.get_final_message()
    if message.stop_reason != "end_turn":
        raise ClaudeError("Claude couldn't finish this letter. Please try again.")
