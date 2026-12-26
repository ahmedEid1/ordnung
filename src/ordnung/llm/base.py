"""LLM abstraction. Every model call in Ordnung goes through an :class:`LLMBackend`.

Backends:
* ``ClaudeCLIBackend`` — runs the user's own ``claude`` CLI in headless mode (``claude -p``).
* ``ReplayBackend`` / ``RecordingBackend`` — recorded fixtures for demo mode and CI.
* ``FakeBackend`` — programmable responses for unit tests.
"""

from __future__ import annotations

import hashlib
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

LLMPurpose = Literal[
    "transcribe", "extract", "check", "review", "brief", "ask", "draft", "eval_baseline", "doctor", "test"
]
INTERACTIVE_PURPOSES: frozenset[str] = frozenset({"ask", "draft", "brief", "doctor"})


class Attachment(BaseModel):
    """A file sent to the model as a content block (image or PDF) — never via a tool."""

    path: Path
    media_type: Literal["image/jpeg", "image/png", "image/webp", "image/gif", "application/pdf"]


#: The model every call runs on unless the person chose another (``AppSettings.model``, Settings →
#: Claude connection): a pinned id, because an alias such as ``sonnet`` moves with releases while the
#: demo's and the benchmarks' recordings were made with one model. ``ORDNUNG_CLAUDE_MODEL`` overrides
#: both for every call (:meth:`ordnung.llm.claude_cli.ClaudeCLIBackend.model_for` is the one place that
#: decides).
DEFAULT_MODEL = "claude-sonnet-5"


class LLMRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, arbitrary_types_allowed=True)

    purpose: LLMPurpose
    prompt: str
    system: str
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")
    attachments: list[Attachment] = Field(default_factory=list)
    doc_ids: list[str] = Field(default_factory=list)  # accounting: which documents this call carries
    model: str = DEFAULT_MODEL
    tools: list[str] = Field(default_factory=list)
    mcp_config: dict[str, Any] | None = None
    allowed_tools: list[str] = Field(default_factory=list)
    timeout_s: float = 240.0
    cache_key: str | None = None
    max_budget_usd: float | None = None
    prompt_version: str = "1"
    #: the prompt template the call is built from, for the usage log (default: the purpose)
    prompt_name: str | None = None


def request_key(req: LLMRequest) -> str:
    """Stable key for cache + replay. Callers set ``cache_key`` to identify the *input*."""
    basis = req.cache_key if req.cache_key is not None else req.prompt
    raw = f"{req.purpose}|{req.prompt_version}|{req.model}|{basis}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    cost_usd: float = 0.0
    duration_ms: int = 0
    turns: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(**{name: getattr(self, name) + getattr(other, name) for name in Usage.model_fields})


class ToolCall(BaseModel):
    """One tool call the model made while answering: the tool, its arguments and the result text."""

    name: str
    input: dict[str, Any] = Field(default_factory=dict)
    result: str | None = None


class LLMResponse(BaseModel):
    text: str = ""
    data: dict[str, Any] | None = None
    usage: Usage = Field(default_factory=Usage)
    model: str = ""
    cache_hit: bool = False
    backend: str = ""
    #: The tool calls of a ``complete`` call, in order (empty without tools; ``stream`` yields them as events).
    tool_calls: list[ToolCall] = Field(default_factory=list)
    #: The usage-log row of the call that returned this answer (set by ``LLMService``; never stored in
    #: the cache or a recording).
    call_id: int | None = Field(default=None, exclude=True)


class StreamEvent(BaseModel):
    type: Literal["text", "tool_use", "tool_result", "done", "error"]
    text: str | None = None
    name: str | None = None
    input: dict[str, Any] | None = None
    response: LLMResponse | None = None
    error: str | None = None
    #: Pairs a ``tool_result`` with its ``tool_use``: parallel calls may answer out of order.
    tool_use_id: str | None = None


class LLMError(RuntimeError):
    """Base class for model-call failures (message is user-presentable)."""


class ClaudeNotInstalled(LLMError):
    pass


class ClaudeOutdated(ClaudeNotInstalled):
    """The installed Claude Code is older than Ordnung needs: like a missing one, it is never called."""


class ClaudeAuthError(LLMError):
    pass


class ClaudeRateLimited(LLMError):
    def __init__(self, message: str, reset_at: str | None = None) -> None:
        super().__init__(message)
        self.reset_at = reset_at


class ClaudeTimeout(LLMError):
    pass


class ClaudeBadOutput(LLMError):
    """Claude gave no answer in the form asked for. ``usage``: what the attempts used all the same (empty when the
    backend doesn't say)."""

    def __init__(self, message: str, usage: Usage | None = None) -> None:
        super().__init__(message)
        self.usage = usage or Usage()


#: What to do when the ``claude`` program ended without an answer (:class:`ClaudeExited`): the end of the letter's
#: failure, where the letter's page also links Settings → Claude connection, and the command line's hint. ``--probe``:
#: such a ``claude`` answers ``--version``, so only the live call finds it. Only for that failure: the probe spends a
#: call, and the other Claude problems (not installed, not signed in, the usage limit) show in the plain check.
CHECK_CLAUDE = "Run `ordnung doctor --probe` to check Claude."
#: The hint for any other Claude problem: the plain, zero-token ``ordnung doctor`` shows it and how to fix it.
CHECK_CLAUDE_SETUP = "Run `ordnung doctor` to check Claude."


class ClaudeExited(LLMError):
    """The ``claude`` program ended without an answer (a broken install that dies at start, say); the message is
    what it wrote on stderr. Not a sign-in or a model problem: those come as an answer."""


class ReplayMiss(LLMError):
    pass


@runtime_checkable
class LLMBackend(Protocol):
    name: str

    async def complete(self, req: LLMRequest) -> LLMResponse: ...

    def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]: ...
