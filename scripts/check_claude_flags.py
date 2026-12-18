"""Check that the installed Claude Code still takes every flag Ordnung passes it, without signing in and without
spending tokens (CI's weekly run, after installing Claude Code the way the README says).

Ordnung runs ``claude -p`` with the argument list ``ClaudeCLIBackend.build_args`` writes, and refuses a Claude
Code older than ``MIN_CLAUDE_VERSION``. This script fails when

1. ``claude --version`` names no version, or one older than that;
2. Claude Code refuses an option of the argument list Ordnung writes for a call that uses every option (Ask's
   allowed tools, MCP server and budget, a reading's JSON schema, partial messages). It runs with an empty
   standard input, a fresh home folder and none of the variables that sign Claude Code in, so it has nothing
   to send and no account to send it with: it stops at the sign-in, or earlier, at an option it can't read;
3. the same list with one made-up flag (:data:`CANARY`) isn't refused, so a quiet answer to the real list
   proves nothing (checked only when the real list drew no refusal: Claude Code stops at the first option
   it can't read, so it never reaches the made-up one);
4. Claude Code can't read the system prompt file the list names (it is written where Claude Code runs, as for
   a call);
5. a message Ordnung builds reads a file it names (:func:`mention_check`): Claude Code reads a file into the
   request for an "@" followed by a path, and Ordnung defuses every such "@" in a letter's text or a question.
   Claude Code is pointed at a server of the script's own on 127.0.0.1 with a made-up key, so it sends the
   request there, and nowhere else, with no account. The same message sent as written must carry the file (a
   warning if it doesn't: this Claude Code reads no mention, and the check proves less), and a request must
   arrive at all.

A flag that ``claude --help`` no longer lists is only a warning (a flag can be hidden and still work);
``--system-prompt-file``, which it names only inside another flag's text, isn't looked for. The files the
argument list names (the system prompt) are written where it runs, as for a call.

Run it from the repository root::

    .venv/bin/python -m scripts.check_claude_flags [--claude PATH]
"""

from __future__ import annotations

import argparse
import contextlib
import http.server
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from collections.abc import Sequence
from pathlib import Path

from ordnung.assistant.ask import ALLOWED_TOOLS, MAX_BUDGET_USD
from ordnung.assistant.mcp_server import server_config
from ordnung.llm.base import LLMRequest
from ordnung.llm.claude_cli import (
    MIN_CLAUDE_VERSION,
    ClaudeCLIBackend,
    build_user_message,
    find_claude,
    parse_version,
    version_text,
    write_call_files,
)

CANARY = "--ordnung-made-up-flag"
#: Flags Claude Code takes but its ``--help`` lists only inside another flag's text ("--system-prompt[-file]").
UNLISTED = frozenset({"--system-prompt-file"})
TIMEOUT_S = 120
#: How Claude Code (commander) says it can't read its arguments.
_REFUSED_RE = re.compile(
    r"error: (?:unknown option|option '|too many arguments|missing required argument)", re.I
)
_TROUBLE_RE = re.compile(r"unknown|invalid|unrecognized|not supported", re.I)
#: How Claude Code says it can't read the file ``--system-prompt-file`` names ("System prompt file not found: …").
_PROMPT_FILE_RE = re.compile(r"system prompt file", re.I)
#: The text of the file the mention check's messages name; it must never reach the server.
SECRET = "ORDNUNG-MENTION-CHECK-SECRET"
SECRET_FILE = "mention-secret.txt"
#: Every character Claude Code 2.1.352 reads a mention after (any space): the check names the file after each.
MENTION_STARTS = (" ", "\n", "\t", "\u00a0", "\u3000", "\ufeff")
#: What may come before an "@" Ordnung leaves as it is, one of an e-mail address (a letter, a digit or another
#: character its local part may hold): a Claude Code that read a mention after one of them fails the check.
KEPT_BEFORE = ("x", "ü", "7", "_", *".!#$%&'*+/=?^`{|}~-")
#: The environment variables kept for Claude Code: none that sign it in.
_KEPT = ("PATH", "LANG", "LC_ALL", "TMPDIR")


def ordnung_request(data_dir: Path) -> LLMRequest:
    """A request that uses every option Ordnung passes."""
    return LLMRequest.model_validate(
        {
            "purpose": "test",
            "prompt": "",
            "system": "Check the flags.",
            "schema": {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
            "tools": [],
            "allowed_tools": ALLOWED_TOOLS,
            "mcp_config": server_config(data_dir, rules_tools=False),
            "max_budget_usd": MAX_BUDGET_USD,
        }
    )


def ordnung_argv(binary: str, data_dir: Path) -> list[str]:
    """The argument list Ordnung writes for a call that uses every option it passes."""
    return ClaudeCLIBackend(binary=binary).build_args(ordnung_request(data_dir), partial=True)


def _flags(argv: Sequence[str]) -> list[str]:
    return sorted({arg for arg in argv[1:] if arg.startswith("-")})


def refusals(output: str, flags: Sequence[str]) -> list[str]:
    """The lines of Claude Code's output that refuse its arguments, or name one of ``flags`` with an error."""
    long_flags = [flag for flag in flags if flag.startswith("--")]
    return [
        line.strip()
        for line in output.splitlines()
        if _REFUSED_RE.search(line)
        or _PROMPT_FILE_RE.search(line)
        or (_TROUBLE_RE.search(line) and any(flag in line for flag in long_flags))
    ]


def _run(argv: Sequence[str], home: Path) -> str:
    """Claude Code's output for ``argv``: signed out, with nothing on its standard input."""
    env = {name: os.environ[name] for name in _KEPT if name in os.environ}
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"), DISABLE_AUTOUPDATER="1")
    env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
    try:
        done = subprocess.run(
            list(argv),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            cwd=home,
            timeout=TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return f"error: {Path(argv[0]).name} did not finish within {TIMEOUT_S} s"
    except OSError as exc:
        return f"error: could not start {argv[0]}: {exc.strerror or exc}"
    return done.stdout + done.stderr


#: A minimal streamed answer, as the API gives one, so Claude Code ends its call after one request.
_ANSWER = (
    (
        "message_start",
        {
            "type": "message_start",
            "message": {
                "id": "msg_check",
                "type": "message",
                "role": "assistant",
                "model": "check",
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        },
    ),
    (
        "content_block_start",
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    ),
    (
        "content_block_delta",
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "OK"}},
    ),
    ("content_block_stop", {"type": "content_block_stop", "index": 0}),
    (
        "message_delta",
        {
            "type": "message_delta",
            "delta": {"stop_reason": "end_turn", "stop_sequence": None},
            "usage": {"output_tokens": 1},
        },
    ),
    ("message_stop", {"type": "message_stop"}),
)


class _Server(http.server.ThreadingHTTPServer):
    """A stand-in for the API on 127.0.0.1 that keeps the body of every request and answers "OK"."""

    def __init__(self) -> None:
        self.bodies: list[bytes] = []
        self.lock = threading.Lock()
        super().__init__(("127.0.0.1", 0), _Handler)


class _Handler(http.server.BaseHTTPRequestHandler):
    server: _Server

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        with self.server.lock:
            self.server.bodies.append(body)
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for name, data in _ANSWER:
            self.wfile.write(f"event: {name}\ndata: {json.dumps(data)}\n\n".encode())

    def do_GET(self) -> None:
        self.send_response(404)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        pass


def mention_text(paths: Sequence[str]) -> str:
    """A letter's text naming a file at each of ``paths`` every way Claude Code reads a mention: at the start,
    after each of :data:`MENTION_STARTS`, and in quotes; and after each of :data:`KEPT_BEFORE` too, where
    Claude Code reads none today and Ordnung leaves the "@" as it is."""
    lines = [f"@{paths[0]} Anlage"]
    for path in paths:
        lines += [f"Anlage{start}@{path}" for start in MENTION_STARTS]
        lines.append(f'Anlage @"{path}"')
        lines += [f"Anlage{before}@{path}" for before in KEPT_BEFORE]
    return "\n".join(lines)


def _send(argv: Sequence[str], line: str, folder: Path, home: Path) -> list[bytes]:
    """The request bodies Claude Code sends for the stream-json ``line`` to a server of our own, signed in with a
    made-up key only that server sees."""
    with _Server() as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        env = {name: os.environ[name] for name in _KEPT if name in os.environ}
        env.update(
            HOME=str(home),
            XDG_CONFIG_HOME=str(home / ".config"),
            DISABLE_AUTOUPDATER="1",
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
            ANTHROPIC_BASE_URL=f"http://127.0.0.1:{server.server_address[1]}",
            ANTHROPIC_API_KEY="sk-ant-ordnung-mention-check",
        )
        with contextlib.suppress(subprocess.TimeoutExpired, OSError):
            subprocess.run(
                list(argv),
                input=line,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                cwd=folder,
                timeout=TIMEOUT_S,
                check=False,
            )
        server.shutdown()
        thread.join()
        with server.lock:
            return list(server.bodies)


def mention_check(binary: str, work: Path) -> tuple[list[str], list[str]]:
    """``(problems, warnings)``: whether a message Ordnung builds makes Claude Code read a file it names. A file
    holding :data:`SECRET` is named from the home folder, by its whole path and in the working folder; the message
    as Ordnung sends it must reach the server without it, and the same message sent as written with it."""
    home, folder = work / "mention-home", work / "mention-folder"
    for place in (home, folder):
        place.mkdir()
        (place / SECRET_FILE).write_text(SECRET, encoding="utf-8")
    request = LLMRequest(
        purpose="test",
        prompt=mention_text((f"~/{SECRET_FILE}", str(home / SECRET_FILE), SECRET_FILE)),
        system="Answer OK.",
    )
    write_call_files(request, folder)
    argv = ClaudeCLIBackend(binary=binary).build_args(request)
    defused = _send(argv, build_user_message(request)[0], folder, home)
    raw = {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": request.prompt}]}}
    written = _send(argv, json.dumps(raw, ensure_ascii=False) + "\n", folder, home)
    secret = SECRET.encode()
    if not defused or not written:
        return [
            "Claude Code sent no request to the check's own server, so the mention check proves nothing"
        ], []
    if any(secret in body for body in defused):
        return [
            "Claude Code read a file a message names although Ordnung defused its mentions: it reads a mention "
            'where Ordnung leaves the "@" (claude_cli._MENTION_RE) or a full-width "＠"'
        ], []
    if not any(secret in body for body in written):
        return [], ['Claude Code read no file a message names with an "@", so the mention check proves less']
    return [], []


def check(binary: str) -> tuple[list[str], list[str], str]:
    """``(problems, warnings, version)`` for the Claude Code at ``binary``."""
    problems: list[str] = []
    warnings: list[str] = []
    with tempfile.TemporaryDirectory(prefix="ordnung-claude-flags-") as work:
        home = Path(work) / "home"
        home.mkdir()
        printed = _run([binary, "--version"], home).strip()
        found = parse_version(printed)
        if printed.startswith("error: could not start"):
            return [printed.removeprefix("error: ")], warnings, printed
        if found is None or found < MIN_CLAUDE_VERSION:
            problems.append(
                f"claude --version printed {printed!r}: Ordnung needs {version_text(MIN_CLAUDE_VERSION)} or newer"
            )
        argv = ordnung_argv(binary, Path(work) / "data")
        write_call_files(ordnung_request(Path(work) / "data"), home)  # the files argv names, where it runs
        flags = _flags(argv)
        refused = refusals(_run(argv, home), flags)
        problems += [f"Claude Code refused Ordnung's arguments: {line}" for line in refused]
        # Claude Code stops at the first option it can't read: only a list it took reaches the made-up flag
        canary = [] if refused else refusals(_run([*argv, CANARY], home), [CANARY])
        if not refused and not any(CANARY in line for line in canary):
            problems.append(
                f"Claude Code didn't refuse the made-up flag {CANARY}, so its answer proves nothing"
            )
        listed = _run([binary, "--help"], home)
        for flag in flags:
            if flag in UNLISTED:
                continue
            if not re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", listed):
                warnings.append(f"claude --help no longer lists {flag}")
        mention_problems, mention_warnings = mention_check(binary, Path(work))
        problems += mention_problems
        warnings += mention_warnings
    return problems, warnings, version_text(found) if found else printed


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.check_claude_flags", description=__doc__)
    parser.add_argument(
        "--claude", help="the claude to check (default: ORDNUNG_CLAUDE_BIN, else the one on PATH)"
    )
    args = parser.parse_args(argv)
    binary = find_claude(args.claude)
    if binary is None:
        print(f"error: claude not found ({args.claude or 'ORDNUNG_CLAUDE_BIN or PATH'})", file=sys.stderr)
        return 1
    problems, warnings, version = check(str(Path(binary).absolute()))  # it runs in a folder of its own
    for warning in warnings:
        print(f"warning: {warning}")
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(
        f"Claude Code {version} takes every flag Ordnung passes and reads no file a message names ({binary})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
