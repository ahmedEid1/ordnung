"""The connection to the Claude API: one client, one model, readable errors, and what a call cost."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from importlib.resources import files
from typing import Any, Final, Literal, cast

import anthropic
from anthropic.types.beta import BetaTextBlockParam, BetaUsage
from pydantic import ValidationError

MODEL: Final = os.environ.get("ORDNUNG_MODEL", "claude-opus-5-6")
EFFORT: Final = cast(Literal["low", "medium", "high", "xhigh", "max"], os.environ.get("ORDNUNG_EFFORT", "medium"))

#: If a safety check declines a harmless letter, another Claude model answers within the same request.
FALLBACK: Final[dict[str, Any]] = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}

#: US dollars for a million tokens: input, output, cache write, cache read.
_PRICES = {"claude-opus-5-6": (4.0, 20.0, 5.0, 0.2), "claude-sonnet-5-6": (2.0, 10.0, 2.5, 0.1)}


class ClaudeError(RuntimeError):
    """Claude couldn't help; the message is for the reader."""


@cache
def client() -> anthropic.AsyncAnthropic:
    # Finds the sign-in itself: ANTHROPIC_API_KEY, or the profile that `ant auth login` leaves.
    found = anthropic.AsyncAnthropic()
    if not (found.api_key or found.auth_token or found.credentials):
        raise ClaudeError("Sign in to the Claude API first: run `ant auth login`, or set ANTHROPIC_API_KEY.")
    return found


def system_prompt(name: str) -> list[BetaTextBlockParam]:
    """The prompt in ``prompts/``, cached by the API: it is the same for every letter."""
    text = files("ordnung").joinpath("prompts", f"{name}.md").read_text(encoding="utf-8")
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def cost(usage: BetaUsage) -> float:
    """What a response cost, in US dollars; 0 for a model without a price here."""
    price = _PRICES.get(MODEL, (0.0, 0.0, 0.0, 0.0))
    tokens = (
        usage.input_tokens,
        usage.output_tokens,
        usage.cache_creation_input_tokens or 0,
        usage.cache_read_input_tokens or 0,
    )
    return sum(rate * count for rate, count in zip(price, tokens, strict=True)) / 1_000_000


@contextmanager
def readable_errors() -> Iterator[None]:
    """Turns the API's errors into messages the reader can act on. The client has already retried what it can."""
    try:
        yield
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
        raise ClaudeError(
            "The Claude API didn't accept your sign-in. Run `ant auth login` or check your key."
        ) from error
    except anthropic.RateLimitError as error:
        raise ClaudeError("Too many requests to the Claude API just now. Try again in a minute.") from error
    except (
        anthropic.BadRequestError,
        anthropic.PaymentRequiredError,
        anthropic.NotFoundError,
        anthropic.ContentTooLargeError,
    ) as error:
        raise ClaudeError(f"The Claude API refused this request: {error.message}") from error
    except anthropic.APIStatusError as error:
        raise ClaudeError("The Claude API has a problem right now. Try again in a few minutes.") from error
    except anthropic.APIConnectionError as error:
        raise ClaudeError("No connection to the Claude API. Check your internet connection.") from error
    except anthropic.AnthropicError as error:
        raise ClaudeError(f"Your sign-in to the Claude API doesn't work: {error}") from error
    except ValidationError as error:  # the answer broke off in the middle
        raise ClaudeError("Claude couldn't finish its answer. Please try again.") from error
