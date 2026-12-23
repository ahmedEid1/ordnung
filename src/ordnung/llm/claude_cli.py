"""Backend that drives the user's own, locally installed Claude Code CLI in headless mode.

Design notes
------------
* **Nothing sensitive on the command line.** The prompt and any attachments (page images, PDFs) are
  written to the CLI's stdin as one ``stream-json`` user message. argv only carries flags, so private
  letter text never shows up in ``ps`` and long documents cannot hit the kernel's 128 KiB per-argument
  limit.
* **A command line Windows starts.** Windows starts no command line longer than 32,766 characters (32,767
  with the null that ends it), and cmd.exe none longer than 8,191. npm installs Claude Code on Windows as ``claude.cmd``, a launcher cmd.exe
  runs, and every reading failed there with "The command line is too long": the answer's JSON schema alone
  (``--json-schema`` takes no file) makes a reading's command line about 9,400 characters. So the program
  npm's launcher starts is run instead (:func:`launch_command`), and the system prompt goes into a file in
  the call's own temporary folder, which the CLI reads with ``--system-prompt-file``: what stays on the
  line is the flags, the schema and Ask's ``--mcp-config``. A command line Windows still wouldn't start —
  every reading, through a batch file that isn't npm's launcher — is refused with what to do
  (:func:`command_line_problem`).
* **No file mentions.** Claude Code reads a file into the request for an "@" followed by a path (``@~/…``,
  ``@/…``, ``@name`` in its working folder) where the "@" starts the text or follows a space, ``--tools ""``
  or not. A letter or a question could so send any file the person can read; every "@" outside an e-mail
  address goes as the full-width "＠" (:func:`defuse_mentions`), which reads the same and which quote
  checks fold back to "@" (NFKC).
* **No tools unless asked.** Extraction and transcription run with ``--tools ""``: the model sees the
  document as content blocks and can do nothing but answer. Ask gets only Ordnung's read-only MCP tools.
  No call ever uses ``--dangerously-skip-permissions``.
* **The model** is decided in one place, :meth:`ClaudeCLIBackend.model_for`: ``ORDNUNG_CLAUDE_MODEL``
  (an override for every call while it is set, as ``ORDNUNG_CLAUDE_BIN`` picks the binary; nothing in
  the repo sets it), else the model the person chose (``AppSettings.model``,
  :data:`ordnung.llm.base.DEFAULT_MODEL` until changed — a pinned id, because an alias such as
  ``sonnet`` moves with releases; the demo recorder pins the default the same way), else the
  request's own (the doctor probe's; the benchmarks build their backend without a setting and send
  the run's model on each request).
* **Isolation.** ``--setting-sources ""`` ignores the user's hooks/settings, ``--strict-mcp-config``
  keeps the user's own MCP servers out, ``--system-prompt-file`` replaces the coding-assistant prompt, and
  ``--no-session-persistence`` keeps calls out of the user's history. Never ``--bare`` (it disables
  subscription login).
* **Structured output.** ``--json-schema`` makes the CLI validate the final answer; we read
  ``structured_output`` from the ``result`` event.
* **Errors are classified from the result object**, not the exit code.
* **Recent enough.** Before a backend first runs a ``claude`` it asks ``claude --version`` (zero
  tokens): one older than :data:`MIN_CLAUDE_VERSION` would reject flags every call passes, so it is
  refused with :class:`~ordnung.llm.base.ClaudeOutdated` (a letter then waits, as for a missing
  Claude). A version it can't read lets the call go ahead, as ``ordnung doctor`` only warns about it.
* Credentials are never touched — the CLI uses whatever login the user configured.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any, NamedTuple, TypeVar

from ordnung.llm.base import (
    INTERACTIVE_PURPOSES,
    ClaudeAuthError,
    ClaudeBadOutput,
    ClaudeExited,
    ClaudeNotInstalled,
    ClaudeOutdated,
    ClaudeRateLimited,
    ClaudeTimeout,
    LLMError,
    LLMRequest,
    LLMResponse,
    StreamEvent,
    ToolCall,
    Usage,
)

_RATE_LIMIT_RE = re.compile(
    r"rate.?limit|usage limit|limit reached|overloaded|too many requests|out of (extra )?usage", re.I
)
_AUTH_RE = re.compile(
    r"not logged in|invalid api key|please run /login|authentication|unauthori[sz]ed|oauth token", re.I
)
_RESET_RE = re.compile(r"reset[s]? (?:at|in)\s+([^.\n|]+)", re.I)
_STREAM_LIMIT = 32 * 1024 * 1024
_STDERR_KEEP = 64 * 1024  # only the end of stderr is ever shown
_EXIT_WAIT_S = 30.0  # how long an answered call may take to exit
_T = TypeVar("_T")
#: The oldest Claude Code Ordnung works with (``ordnung doctor`` and the app's status check hold it to the same).
MIN_CLAUDE_VERSION: tuple[int, int, int] = (2, 1, 0)
_VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")


class TransientError(LLMError):
    """A 5xx API error — worth retrying quickly (an overloaded API pauses like a rate limit)."""


def find_claude(binary: str | None = None) -> str | None:
    candidate = binary or os.environ.get("ORDNUNG_CLAUDE_BIN") or "claude"
    if os.path.sep in candidate:
        return candidate if Path(candidate).exists() else None
    return shutil.which(candidate)


#: The file a call's system prompt is written to, in the call's own temporary folder, which is the CLI's working
#: directory: ``--system-prompt-file`` names it relative to that folder, so the argv stays the same for every call.
SYSTEM_PROMPT_FILE = "system-prompt.md"

#: The longest command line Windows starts: through cmd.exe (a ``.cmd`` or ``.bat`` launcher), and for a program
#: (CreateProcess takes 32,767 characters with the null that ends them).
CMD_LIMIT = 8191
PROGRAM_LIMIT = 32766

#: The line of npm's Windows launcher (cmd-shim) that starts the program, whole: what comes before it (group 1),
#: and the program, relative to the launcher's folder (``"%dp0%\…"``, ``"%~dp0\…"`` in older ones), followed by
#: the launcher's own arguments and nothing else: ``"…" %*``.
_SHIM_PROGRAM_RE = re.compile(r'(.*?)"%~?dp0%?[\\/]*([^"%]+?\.(?:exe|cjs|mjs|js))"[ \t]*%\*', re.IGNORECASE)
#: What npm's launcher writes before the program, as :func:`_shim_line` gives it: nothing, or what starts Node.js
#: with an older package's script.
_SHIM_STARTS = frozenset(
    {
        "",
        '"%_prog%"',
        'endlocal & goto #_undefined_# 2>nul || title %comspec% & "%_prog%"',
        '"%~dp0\\node.exe"',
        "node",
    }
)
#: Every other line npm's launcher writes (cmd-shim 2.0 to 8), as :func:`_shim_line` gives it. A launcher with any
#: line not here, one that sets a variable of the person's own say, is not npm's and runs as it is.
_SHIM_LINES = frozenset(
    {
        "",
        "echo off",
        "goto start",
        ":find_dp0",
        "set dp0=%~dp0",
        "exit /b",
        "exit /b %errorlevel%",
        ":start",
        "setlocal",
        "endlocal",
        "call :find_dp0",
        'if exist "%dp0%\\node.exe" (',
        'if exist "%~dp0\\node.exe" (',
        'set "_prog=%dp0%\\node.exe"',
        'set "_prog=%~dp0\\node.exe"',
        'set "_prog=node"',
        "set pathext=%pathext:;.js;=;%",
        ") else (",
        ")",
    }
)
#: The folders of the package npm installs Claude Code from, which the program a launcher starts must be in.
_CLAUDE_PACKAGE = frozenset({"@anthropic-ai", "claude-code"})


def _is_launcher(binary: str) -> bool:
    """Whether ``binary`` is a batch file, which Windows runs through cmd.exe."""
    return Path(binary).suffix.lower() in (".cmd", ".bat")


def _shim_line(line: str) -> str:
    """A batch file's line as :data:`_SHIM_LINES` holds it: lower case, spaces collapsed, no "@" before it."""
    return " ".join(line.split()).removeprefix("@").lower()


def shim_program(shim: Path) -> list[str] | None:
    """The command that runs Claude Code without npm's Windows launcher ``shim``, without cmd.exe: the
    ``claude.exe`` it starts, or Node.js (the ``node.exe`` beside it, else the one on PATH) with an older
    package's script. ``None`` for any other batch file, a person's own wrapper (whose settings would be lost)
    included: only a ``claude.cmd`` whose every line is one npm writes (:data:`_SHIM_LINES`), and which starts one
    program of the @anthropic-ai/claude-code package with the launcher's arguments and nothing else
    (``"%dp0%\\…\\claude.exe" %*``), is looked through, and only when that program is there."""
    if shim.name.lower() != "claude.cmd":
        return None
    try:
        text = shim.read_bytes().decode("utf-8", "replace")
    except OSError:
        return None
    named: set[str] = set()
    for line in text.splitlines():
        found = _SHIM_PROGRAM_RE.fullmatch(line.strip())
        if found and _shim_line(found[1]) in _SHIM_STARTS:
            named.add(found[2])
        elif _shim_line(line) not in _SHIM_LINES:
            return None
    if len(named) != 1:
        return None
    parts = [part for part in re.split(r"[\\/]+", named.pop()) if part]
    program = shim.parent.joinpath(*parts)
    inside = {part.lower() for part in parts} >= _CLAUDE_PACKAGE and not {".", ".."} & set(parts)
    if not inside or not program.is_file():
        return None
    if program.suffix.lower() == ".exe":
        return [str(program)]
    # a program, never a script: the launcher took .JS out of PATHEXT for the same reason
    beside = shim.parent / "node.exe"
    node = str(beside) if beside.is_file() else shutil.which("node.exe")
    return [node, str(program)] if node else None


def launch_command(binary: str, *, platform: str = sys.platform) -> list[str]:
    """The command that starts ``binary``, the ``claude`` :func:`find_claude` found. On Windows npm installs Claude
    Code as ``claude.cmd``, a launcher cmd.exe runs; cmd.exe takes no command line over 8,191 characters (a
    reading's is about 9,400) and reads the quotes, ``%``, ``&`` and ``|`` in a JSON schema its own way, so the
    program the launcher starts is run instead (:func:`shim_program`). Anything else, a batch file that isn't
    npm's launcher and a launcher whose program isn't there included, runs as it is."""
    if platform == "win32" and _is_launcher(binary):
        return shim_program(Path(binary)) or [binary]
    return [binary]


def command_line_problem(args: Sequence[str], *, platform: str = sys.platform) -> str | None:
    """Why Windows won't start ``args`` — its command line is longer than cmd.exe takes for a launcher, or than
    Windows takes for a program — with what to do; ``None`` when it will (and on every other system)."""
    if platform != "win32":
        return None
    length = len(subprocess.list2cmdline(list(args)))
    launcher = _is_launcher(args[0])
    limit = CMD_LIMIT if launcher else PROGRAM_LIMIT
    if length <= limit:
        return None
    where = f"the launcher {Path(args[0]).name}, which cmd.exe runs," if launcher else "Windows"
    return (
        f"Claude Code can't be started for this request: its command line is {length:,} characters long, and "
        f"{where} takes at most {limit:,}. Install Claude Code with “irm https://claude.ai/install.ps1 | iex” in "
        "PowerShell, or point ORDNUNG_CLAUDE_BIN at claude.exe, then try again."
    )


#: An "@" Claude Code may read as a file mention: any "@" but one inside an e-mail address, after a letter, a digit
#: or another character an address's local part may hold. Claude Code reads one at the start of the text or after
#: any space (U+00A0, U+3000 and U+FEFF included, checked against 2.1.352); every other "@" outside an address goes
#: too, so a new kind of space or a change in Claude Code can't make one a mention.
_MENTION_RE = re.compile(r"(?<![\w.!#$%&'*+/=?^`{|}~-])@")
#: What a mention's "@" becomes: the full-width at sign, which Claude Code doesn't read as a mention and NFKC folds
#: back to "@", so a quote the model copies with it still matches the page (:mod:`ordnung.ingest.normalize`).
FULLWIDTH_AT = "\uff20"


def defuse_mentions(text: str) -> str:
    """``text`` with every "@" Claude Code could read as a file mention written as "＠" (:data:`_MENTION_RE`)."""
    return _MENTION_RE.sub(FULLWIDTH_AT, text)


def write_call_files(req: LLMRequest, folder: Path) -> None:
    """Write the files :meth:`ClaudeCLIBackend.build_args` names into ``folder``, the folder the CLI runs in: the
    system prompt, byte for byte (no newline is translated)."""
    (folder / SYSTEM_PROMPT_FILE).write_bytes(req.system.encode("utf-8"))


def parse_version(text: str | None) -> tuple[int, int, int] | None:
    """``(major, minor, patch)`` from ``claude --version`` output such as ``2.1.3 (Claude Code)``."""
    match = _VERSION_RE.search(text or "")
    if match is None:
        return None
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch


def version_text(version: tuple[int, int, int]) -> str:
    """``(2, 1, 0)`` → ``2.1.0``."""
    return ".".join(str(part) for part in version)


def too_old(raw: str | None) -> tuple[int, int, int] | None:
    """The version ``claude --version`` printed when it is older than :data:`MIN_CLAUDE_VERSION`; ``None``
    when it is recent enough or names no version."""
    found = parse_version(raw)
    return found if found is not None and found < MIN_CLAUDE_VERSION else None


def outdated_message(found: tuple[int, int, int]) -> str:
    """What the app says of a Claude Code older than Ordnung needs: the version needed and the update command."""
    return (
        f"Claude Code {version_text(found)} is too old: Ordnung needs {version_text(MIN_CLAUDE_VERSION)} or "
        "newer. Run “claude update” in a terminal to update it."
    )


def extract_json(text: str) -> dict[str, Any] | None:
    """Best-effort: parse a JSON object from free text (fenced or bare)."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        value = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def usage_from(result: dict[str, Any]) -> Usage:
    u = result.get("usage") or {}
    return Usage(
        input_tokens=int(u.get("input_tokens") or 0),
        output_tokens=int(u.get("output_tokens") or 0),
        cache_read_tokens=int(u.get("cache_read_input_tokens") or 0),
        cache_creation_tokens=int(u.get("cache_creation_input_tokens") or 0),
        cost_usd=float(result.get("total_cost_usd") or 0.0),
        duration_ms=int(result.get("duration_ms") or 0),
        turns=int(result.get("num_turns") or 0),
    )


def served_model(result: dict[str, Any], fallback: str) -> str:
    usage = result.get("modelUsage") or {}
    if isinstance(usage, dict) and usage:
        return str(next(iter(usage.keys())))
    return fallback


#: What a call that asked for a form and got none says, on the letter's page too.
NO_FORM = "Claude's answer wasn't in the form Ordnung asked for. Please try again."


def classify_result(result: dict[str, Any], stderr: str = "") -> LLMError | None:
    """Map a CLI ``result`` event to an error, or ``None`` if it succeeded."""
    status = result.get("api_error_status")
    subtype = str(result.get("subtype") or "")
    if not result.get("is_error") and subtype in ("", "success") and status in (None, 200):
        return None
    text = " ".join(str(x) for x in (result.get("result"), result.get("terminal_reason"), stderr) if x)
    if status in (401, 403) or _AUTH_RE.search(text):
        return ClaudeAuthError(
            "Claude Code is not signed in (or the key is invalid). Run “claude” once in a terminal and sign in."
        )
    if status == 429 or _RATE_LIMIT_RE.search(text):
        m = _RESET_RE.search(text)
        return ClaudeRateLimited(
            "Your Claude usage limit or a rate limit was reached. Ordnung will continue when it resets.",
            reset_at=m.group(1).strip() if m else None,
        )
    if isinstance(status, int) and status >= 500:
        return TransientError(f"Claude API error {status}")
    if subtype == "error_max_budget_usd":
        return LLMError("This request hit its cost cap and was stopped.")
    if subtype == "error_max_turns":
        return LLMError("The assistant needed too many steps and was stopped.")
    if subtype == "error_max_structured_output_retries":  # the CLI's own tries at the form ran out
        return ClaudeBadOutput(NO_FORM)
    return LLMError((text or subtype or "claude reported an error").strip()[:500])


def build_user_message(req: LLMRequest) -> tuple[str, int]:
    """Return the stream-json line for stdin and the number of bytes of content it carries. The prompt's file
    mentions are defused (:func:`defuse_mentions`): it holds a letter's text, a question, a draft's notes."""
    prompt = defuse_mentions(req.prompt)
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    nbytes = len(prompt.encode("utf-8"))
    for att in req.attachments:
        data = Path(att.path).read_bytes()
        nbytes += len(data)
        block_type = "document" if att.media_type == "application/pdf" else "image"
        content.append(
            {
                "type": block_type,
                "source": {
                    "type": "base64",
                    "media_type": att.media_type,
                    "data": base64.b64encode(data).decode("ascii"),
                },
            }
        )
    msg = {"type": "user", "message": {"role": "user", "content": content}}
    return json.dumps(msg, ensure_ascii=False) + "\n", nbytes


def _tail(text: str, n: int = 600) -> str:
    return text.strip()[-n:]


def translate(msg: dict[str, Any]) -> list[StreamEvent]:
    """Translate one CLI stream-json event into zero or more :class:`StreamEvent`s."""
    kind = msg.get("type")
    if kind == "stream_event":
        ev = msg.get("event") or {}
        if ev.get("type") == "content_block_delta":
            delta = ev.get("delta") or {}
            if delta.get("type") == "text_delta" and delta.get("text"):
                return [StreamEvent(type="text", text=delta["text"])]
        return []
    if kind == "assistant":
        out = []
        for block in (msg.get("message") or {}).get("content") or []:
            if block.get("type") == "tool_use" and block.get("name") != "StructuredOutput":
                out.append(
                    StreamEvent(
                        type="tool_use",
                        name=block.get("name"),
                        input=block.get("input"),
                        tool_use_id=block.get("id"),
                    )
                )
        return out
    if kind == "user":
        out = []
        content = (msg.get("message") or {}).get("content") or []
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    body = block.get("content")
                    if isinstance(body, list):
                        body = "".join(c.get("text", "") for c in body if isinstance(c, dict))
                    # whole, as the model read it: Ask checks its answer against this text (ADR 0008),
                    # and Ordnung's MCP tools keep each result within channels.RESULT_BUDGET themselves
                    out.append(
                        StreamEvent(type="tool_result", text=str(body), tool_use_id=block.get("tool_use_id"))
                    )
        return out
    return []


class ToolTrace:
    """Pairs ``tool_use`` and ``tool_result`` events into :class:`ToolCall` objects, in call order.

    A result belongs to the call with its ``tool_use_id``: parallel calls may answer out of order.
    A result for a call that is not traced (the CLI's own ``StructuredOutput`` tool) is dropped.
    Events without ids (fakes, older recordings) pair with the oldest call still waiting.
    """

    def __init__(self) -> None:
        self.calls: list[ToolCall] = []
        self._by_id: dict[str, int] = {}

    def add(self, ev: StreamEvent) -> None:
        if ev.type == "tool_use":
            if ev.tool_use_id:
                self._by_id[ev.tool_use_id] = len(self.calls)
            self.calls.append(ToolCall(name=ev.name or "", input=dict(ev.input or {})))
        elif ev.type == "tool_result":
            if ev.tool_use_id:
                index = self._by_id.pop(ev.tool_use_id, None)
            else:
                index = next((i for i, call in enumerate(self.calls) if call.result is None), None)
            if index is not None:
                self.calls[index].result = ev.text


class ClaudeCLIBackend:
    """Runs ``claude -p`` as a subprocess. Safe to share across tasks.

    Two lanes keep the app responsive: interactive purposes (ask, draft, brief…) never wait behind a
    bulk import (transcribe/extract/review).
    """

    name = "claude"

    def __init__(
        self,
        binary: str | None = None,
        concurrency: int = 2,
        interactive_concurrency: int = 1,
        max_retries: int = 2,
        model_setting: Callable[[], str | None] | None = None,
    ) -> None:
        #: The ``claude`` asked for (``None``: ``ORDNUNG_CLAUDE_BIN``, else the one on PATH), looked for again
        #: while it is not found, so one installed while Ordnung runs is used without a restart.
        self._wanted = binary
        self.binary = find_claude(binary)
        #: The ``claude`` whose version was found recent enough (asked again for any other).
        self._recent: str | None = None
        self._background = asyncio.Semaphore(max(1, concurrency))
        self._interactive = asyncio.Semaphore(max(1, interactive_concurrency))
        self.max_retries = max_retries
        #: Reads the model the person chose (``AppSettings.model``) when a call is made, so a new
        #: choice counts from the next call; ``None`` where there is no setting (the doctor probe,
        #: the benchmarks).
        self.model_setting = model_setting

    def model_for(self, req: LLMRequest) -> str:
        """The model this call runs on: ``ORDNUNG_CLAUDE_MODEL``, else the person's setting, else
        the request's own (see the module notes)."""
        chosen = self.model_setting() if self.model_setting is not None else None
        return os.environ.get("ORDNUNG_CLAUDE_MODEL") or chosen or req.model

    def _lane(self, req: LLMRequest) -> asyncio.Semaphore:
        return self._interactive if req.purpose in INTERACTIVE_PURPOSES else self._background

    def _require_binary(self) -> str:
        if not self.binary:
            self.binary = find_claude(self._wanted)
        if not self.binary:
            raise ClaudeNotInstalled(
                "The “claude” command was not found. Install Claude Code (https://claude.com/claude-code), "
                "sign in by running “claude” once, then try again."
            )
        return self.binary

    async def _require_recent(self) -> None:
        """Refuse a ``claude`` older than :data:`MIN_CLAUDE_VERSION` before it is asked anything."""
        binary = self._require_binary()
        if binary == self._recent:
            return
        found = too_old(await version(binary))
        if found is not None:
            raise ClaudeOutdated(outdated_message(found))
        self._recent = binary

    def build_args(self, req: LLMRequest, *, partial: bool = False, model: str | None = None) -> list[str]:
        """argv for ``req``; ``model`` is the one :meth:`model_for` decided (a run decides it once). It runs in a
        folder :func:`write_call_files` has written the system prompt into."""
        args = [
            *launch_command(self._require_binary()),
            "-p",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--verbose",
            "--model",
            model or self.model_for(req),
            "--no-session-persistence",
            "--setting-sources",
            "",
            "--strict-mcp-config",
            "--system-prompt-file",
            SYSTEM_PROMPT_FILE,  # written into the call's folder by write_call_files
            "--tools",
            ",".join(req.tools),
        ]
        if partial:
            args.append("--include-partial-messages")
        if req.allowed_tools:
            args += ["--allowedTools", ",".join(req.allowed_tools)]
        if req.schema_:
            args += ["--json-schema", json.dumps(req.schema_, separators=(",", ":"))]
        if req.mcp_config:
            args += ["--mcp-config", json.dumps(req.mcp_config)]
        if req.max_budget_usd:
            args += ["--max-budget-usd", f"{req.max_budget_usd:.2f}"]
        return args

    async def complete(self, req: LLMRequest) -> LLMResponse:
        attempt = 0
        bad: ClaudeBadOutput | None = None  # the first answer without the form asked for: retried once
        while True:
            try:
                async with self._lane(req):
                    response = await self._complete_once(req)
                if bad is not None:
                    response.usage = bad.usage + response.usage
                return response
            except (TransientError, ClaudeTimeout):
                attempt += 1
                if attempt > self.max_retries:
                    raise
                await asyncio.sleep(min(20.0, 2.0 * 2 ** (attempt - 1)))
            except ClaudeBadOutput as exc:
                if bad is not None:
                    exc.usage = bad.usage + exc.usage
                    raise
                bad = exc

    async def _complete_once(self, req: LLMRequest) -> LLMResponse:
        final: LLMResponse | None = None
        calls = ToolTrace()
        async for ev in self._run(req, partial=False):
            if ev.type == "done":
                final = ev.response
            else:
                calls.add(ev)
        if final is None:  # pragma: no cover - _run always ends with done or raises
            raise LLMError("Claude ended without a result")
        final.tool_calls = calls.calls
        return final

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        async with self._lane(req):
            try:
                async for ev in self._run(req, partial=True):
                    yield ev
            except LLMError as exc:
                yield StreamEvent(type="error", error=str(exc))

    async def _run(self, req: LLMRequest, *, partial: bool) -> AsyncIterator[StreamEvent]:
        """Spawn the CLI, feed stdin, translate stdout events. Ends with a ``done`` event or raises."""
        await self._require_recent()
        model = self.model_for(req)  # decided once: the argv and the answer name the same model
        args = self.build_args(req, partial=partial, model=model)
        problem = command_line_problem(args)
        if problem is not None:
            raise LLMError(problem)
        line, _nbytes = build_user_message(req)
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="ordnung-llm-") as cwd:
            write_call_files(req, Path(cwd))
            try:
                proc = await asyncio.create_subprocess_exec(
                    *args,
                    cwd=cwd,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    limit=_STREAM_LIMIT,
                    start_new_session=True,  # own process group → we can kill MCP children too
                )
            except OSError as exc:  # moved, uninstalled or not executable since it was found
                self.binary = None  # looked for again on the next call
                raise ClaudeNotInstalled(
                    f"The “claude” command could not be started ({exc.strerror or exc}). Install Claude Code "
                    "again (https://claude.com/claude-code) or check that “claude” runs in a terminal, then "
                    "try again."
                ) from exc
            assert proc.stdin is not None and proc.stdout is not None and proc.stderr is not None
            stderr_task = asyncio.create_task(_read_tail(proc.stderr, _STDERR_KEEP))
            result: dict[str, Any] | None = None
            deadline = started + req.timeout_s
            try:
                try:
                    proc.stdin.write(line.encode("utf-8"))
                    await _within(req.timeout_s, proc.stdin.drain())
                except TimeoutError as exc:
                    raise ClaudeTimeout(
                        f"Claude did not read the request within {int(req.timeout_s)} s"
                    ) from exc
                except (BrokenPipeError, ConnectionResetError):
                    pass  # it exited (or closed its input) unread: its exit and stderr below say why
                proc.stdin.close()
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise ClaudeTimeout(f"Claude did not answer within {int(req.timeout_s)} s")
                    try:
                        raw = await _within(remaining, proc.stdout.readline())
                    except TimeoutError as exc:
                        raise ClaudeTimeout(f"Claude did not answer within {int(req.timeout_s)} s") from exc
                    except ValueError:  # a line over _STREAM_LIMIT (dropped by the reader): skip it
                        continue
                    if not raw:
                        break
                    try:
                        msg = json.loads(raw)
                    except ValueError:  # not JSON (or not UTF-8): a stray line, not an event
                        continue
                    if not isinstance(msg, dict):
                        continue
                    if msg.get("type") == "result":
                        result = msg
                        continue
                    for ev in translate(msg):
                        yield ev
                try:
                    await _within(_EXIT_WAIT_S, proc.wait())
                except TimeoutError as exc:
                    raise ClaudeTimeout("Claude did not exit after answering") from exc
                _kill_group(proc)  # MCP servers it started must not outlive it
            except BaseException:
                await _kill(proc)
                stderr_task.cancel()
                raise
            stderr = (await stderr_task).decode("utf-8", "replace")

        if result is None:
            raise ClaudeExited(_tail(stderr) or "Claude exited without an answer")
        usage = usage_from(result)
        if not usage.duration_ms:
            usage.duration_ms = int((time.monotonic() - started) * 1000)
        err = classify_result(result, _tail(stderr))
        if isinstance(err, ClaudeBadOutput):
            err.usage = usage
        if err is not None:
            raise err
        text = str(result.get("result") or "")
        data: dict[str, Any] | None = None
        if req.schema_ is not None:
            so = result.get("structured_output")
            data = so if isinstance(so, dict) else extract_json(text)
            if data is None:
                raise ClaudeBadOutput(NO_FORM, usage)
        yield StreamEvent(
            type="done",
            response=LLMResponse(
                text=text,
                data=data,
                usage=usage,
                # the model that answered; the one the call named when the CLI doesn't say
                model=served_model(result, model),
                backend=self.name,
            ),
        )


async def _within(seconds: float, awaitable: Awaitable[_T]) -> _T:
    """``asyncio.wait_for``, but a cancel is never lost: on Python 3.11 ``wait_for`` drops one that
    lands just as the awaited read completes (CPython gh-86296), and a stopped call would run on."""
    async with asyncio.timeout(seconds):
        return await awaitable


async def _read_tail(stream: asyncio.StreamReader, keep: int) -> bytes:
    """Read ``stream`` to its end (so the child never blocks on a full pipe), keeping the last bytes."""
    tail = b""
    while chunk := await stream.read(65536):
        tail = (tail + chunk)[-keep:]
    return tail


def _kill_group(proc: asyncio.subprocess.Process) -> None:
    """Kill the process group ``claude`` leads (its MCP server included) — POSIX only."""
    if os.name == "posix":
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)


async def _kill_tree_windows(pid: int) -> None:
    """``taskkill /T``: Windows has no process groups to signal, so end the process tree by id."""
    with contextlib.suppress(OSError):
        killer = await asyncio.create_subprocess_exec(
            "taskkill",
            "/F",
            "/T",
            "/PID",
            str(pid),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(killer.wait(), timeout=10)


async def _kill(proc: asyncio.subprocess.Process) -> None:
    """Stop ``claude`` and everything it started, on any platform (never masking the original error)."""
    if proc.returncode is None:
        if os.name == "posix":
            _kill_group(proc)
        else:
            await _kill_tree_windows(proc.pid)
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
    with contextlib.suppress(Exception):
        await proc.wait()


async def _short_run(args: list[str], timeout_s: float) -> bytes | None:
    """What a zero-token CLI command (``--version``, ``auth status``) printed; ``None`` when it can't start or
    doesn't finish in time — then it is killed and waited for, never left running. Its input is the null
    device, so it never reads the terminal Ordnung was started from."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,  # its own process group, as for a model call: _kill ends what it started
        )
    except OSError:
        return None
    try:
        out, _ = await _within(timeout_s, proc.communicate())
    except TimeoutError:
        await _kill(proc)
        return None
    except BaseException:  # the caller was cancelled: none is left running either
        await _kill(proc)
        raise
    return out


async def run_cli_json(args: list[str], timeout_s: float = 20) -> dict[str, Any] | None:
    """Run a short CLI command that prints JSON (e.g. ``claude auth status``)."""
    out = await _short_run(args, timeout_s)
    if out is None:
        return None
    try:
        value = json.loads(out.decode("utf-8", "replace"))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


async def version(binary: str | None = None, timeout_s: float = 15) -> str | None:
    path = find_claude(binary)
    if not path:
        return None
    out = await _short_run([*launch_command(path), "--version"], timeout_s)
    return (out.decode().strip() or None) if out is not None else None


async def auth_status(binary: str | None = None) -> dict[str, Any] | None:
    """Zero-token login check via ``claude auth status`` (JSON)."""
    path = find_claude(binary)
    if not path:
        return None
    return await run_cli_json([*launch_command(path), "auth", "status"])


class ProbeResult(NamedTuple):
    """What :func:`probe` found: whether Claude answered, its reply (or the error), the model it ran on, and
    whether the program ended without answering (:class:`~ordnung.llm.base.ClaudeExited`)."""

    ok: bool
    text: str
    model: str
    exited: bool = False


async def probe(binary: str | None = None, timeout_s: float = 60, *, model: str | None = None) -> ProbeResult:
    """One tiny live call (``ordnung doctor --probe``, Settings' "Run check") on ``model`` — the one
    the person chose, so a name Claude Code refuses fails here and not on the next letter — else
    ``haiku`` (``ORDNUNG_CLAUDE_MODEL`` wins over both, as for every call)."""
    backend = ClaudeCLIBackend(binary=binary, concurrency=1, max_retries=0)
    request = LLMRequest(
        purpose="doctor",
        prompt="Reply with exactly: OK",
        system="You are a health check. Reply with exactly: OK",
        model=model or "haiku",
        timeout_s=timeout_s,
    )
    ran_on = backend.model_for(request)
    try:
        resp = await backend.complete(request)
    except LLMError as exc:
        return ProbeResult(False, str(exc), ran_on, isinstance(exc, ClaudeExited))
    return ProbeResult("OK" in resp.text.upper(), resp.text.strip()[:80], ran_on)
