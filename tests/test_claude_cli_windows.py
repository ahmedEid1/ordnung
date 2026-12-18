"""How ``claude`` is started on Windows, where a command line has a length limit: npm's ``claude.cmd`` launcher is
bypassed for the program it starts, the system prompt goes in a file, and a command line Windows won't start is
refused with what to do. Platform-independent: each function takes the platform to decide for."""

from __future__ import annotations

import asyncio
import functools
import json
import subprocess
from pathlib import Path

import pytest

from helpers_tables import check_rows
from ordnung.ingest.normalize import normalise_with_map
from ordnung.llm import claude_cli
from ordnung.llm.base import LLMRequest
from ordnung.llm.claude_cli import (
    CMD_LIMIT,
    PROGRAM_LIMIT,
    SYSTEM_PROMPT_FILE,
    ClaudeCLIBackend,
    build_user_message,
    command_line_problem,
    defuse_mentions,
    launch_command,
    shim_program,
    write_call_files,
)
from ordnung.llm.prompts import render
from ordnung.llm.schemas import extraction_schema

#: What npm (cmd-shim 4 to 8) writes for Claude Code today, whose package's program is bin/claude.exe.
EXE_SHIM = r"""@ECHO off
GOTO start
:find_dp0
SET dp0=%~dp0
EXIT /b
:start
SETLOCAL
CALL :find_dp0
"%dp0%\node_modules\@anthropic-ai\claude-code\bin\claude.exe"   %*
"""

#: Each launcher npm has written for a program, newest first: cmd-shim 4 to 8 (npm 7 and later), 3 (npm 6), 2.
EXE_SHIMS = {
    "cmd-shim 4-8": EXE_SHIM,
    "cmd-shim 3": r"""@ECHO off
SETLOCAL
CALL :find_dp0
"%dp0%\node_modules\@anthropic-ai\claude-code\bin\claude.exe"   %*
ENDLOCAL
EXIT /b %errorlevel%
:find_dp0
SET dp0=%~dp0
EXIT /b
""",
    "cmd-shim 2": r"""@"%~dp0\node_modules\@anthropic-ai\claude-code\bin\claude.exe"   %*
""",
}

#: Each launcher it wrote while the package's program was a Node.js script: cmd-shim 4 to 8, 3, 2.1 and 2.0, which
#: names node.exe first and the script after it.
JS_SHIMS = {
    "cmd-shim 4-8": r"""@ECHO off
GOTO start
:find_dp0
SET dp0=%~dp0
EXIT /b
:start
SETLOCAL
CALL :find_dp0

IF EXIST "%dp0%\node.exe" (
  SET "_prog=%dp0%\node.exe"
) ELSE (
  SET "_prog=node"
  SET PATHEXT=%PATHEXT:;.JS;=;%
)

endLocal & goto #_undefined_# 2>NUL || title %COMSPEC% & "%_prog%"  "%dp0%\node_modules\@anthropic-ai\claude-code\cli.js" %*
""",
    "cmd-shim 3": r"""@ECHO off
SETLOCAL
CALL :find_dp0

IF EXIST "%dp0%\node.exe" (
  SET "_prog=%dp0%\node.exe"
) ELSE (
  SET "_prog=node"
  SET PATHEXT=%PATHEXT:;.JS;=;%
)

"%_prog%"  "%dp0%\node_modules\@anthropic-ai\claude-code\cli.js" %*
ENDLOCAL
EXIT /b %errorlevel%
:find_dp0
SET dp0=%~dp0
EXIT /b
""",
    "cmd-shim 2.1": r"""@SETLOCAL

@IF EXIST "%~dp0\node.exe" (
  @SET "_prog=%~dp0\node.exe"
) ELSE (
  @SET "_prog=node"
  @SET PATHEXT=%PATHEXT:;.JS;=;%
)

"%_prog%"  "%~dp0\node_modules\@anthropic-ai\claude-code\cli.js" %*
@ENDLOCAL
""",
    "cmd-shim 2.0": r"""@IF EXIST "%~dp0\node.exe" (
  "%~dp0\node.exe"  "%~dp0\node_modules\@anthropic-ai\claude-code\cli.js" %*
) ELSE (
  @SETLOCAL
  @SET PATHEXT=%PATHEXT:;.JS;=;%
  node  "%~dp0\node_modules\@anthropic-ai\claude-code\cli.js" %*
)""",
}

PACKAGE = ("node_modules", "@anthropic-ai", "claude-code")


def _write_launcher(launcher: Path, text: str, newline: str = "\r\n") -> None:
    """Write ``text`` as the batch file ``launcher`` with the line ends npm writes (bytes: Windows would turn a text
    file's "\n" into "\r\n" itself)."""
    launcher.write_bytes(text.replace("\n", newline).encode("utf-8"))


def _npm_prefix(tmp_path: Path, shim: str, *program: str) -> Path:
    """An npm prefix folder with the launcher ``claude.cmd`` (text ``shim``) and the file ``program`` beside it."""
    prefix = tmp_path / "npm"
    (prefix / Path(*program)).parent.mkdir(parents=True, exist_ok=True)
    (prefix / Path(*program)).write_bytes(b"MZ")
    launcher = prefix / "claude.cmd"
    _write_launcher(launcher, shim)
    return launcher


@pytest.mark.parametrize("shim", EXE_SHIMS.values(), ids=EXE_SHIMS.keys())
def test_npm_s_launcher_is_bypassed_for_the_claude_exe_it_starts(tmp_path: Path, shim: str) -> None:
    """The case that failed: npm's ``claude.cmd`` ran Claude Code through cmd.exe, which starts no command line
    over 8,191 characters. The ``claude.exe`` it names is started instead, whichever npm wrote the launcher."""
    launcher = _npm_prefix(tmp_path, shim, *PACKAGE, "bin", "claude.exe")
    exe = launcher.parent.joinpath(*PACKAGE, "bin", "claude.exe")
    assert launch_command(str(launcher), platform="win32") == [str(exe)]
    assert claude_cli._is_launcher(r"C:\npm\CLAUDE.CMD") and claude_cli._is_launcher("claude.bat")
    # anywhere else a .cmd is nothing special, and on Windows a program runs as it is
    assert launch_command(str(launcher), platform="linux") == [str(launcher)]
    assert launch_command(str(exe), platform="win32") == [str(exe)]


@pytest.mark.parametrize("shim", JS_SHIMS.values(), ids=JS_SHIMS.keys())
def test_a_launcher_of_a_script_runs_node_with_it(
    tmp_path: Path, shim: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A launcher of an older package's Node.js script: the ``node.exe`` beside it, else the ``node.exe`` on PATH
    (a program: never a ``node.js`` the default PATHEXT would find first, which the launcher keeps out), runs the
    script it names (cmd-shim 2.0 names node.exe first); without Node.js the launcher runs as it is."""
    launcher = _npm_prefix(tmp_path, shim, *PACKAGE, "cli.js")
    script = str(launcher.parent.joinpath(*PACKAGE, "cli.js"))
    asked: list[str] = []

    def which(name: str) -> str:
        asked.append(name)
        return r"C:\Program Files\nodejs\node.exe"

    monkeypatch.setattr(claude_cli.shutil, "which", which)
    assert launch_command(str(launcher), platform="win32") == [r"C:\Program Files\nodejs\node.exe", script]
    assert asked == ["node.exe"]
    (launcher.parent / "node.exe").write_bytes(b"MZ")
    assert launch_command(str(launcher), platform="win32") == [str(launcher.parent / "node.exe"), script]
    (launcher.parent / "node.exe").unlink()
    monkeypatch.setattr(claude_cli.shutil, "which", lambda name: None)
    assert launch_command(str(launcher), platform="win32") == [str(launcher)]


def test_only_npm_s_own_launcher_is_bypassed(tmp_path: Path) -> None:
    """Nothing else is bypassed, so a person's own wrapper keeps what it sets: a batch file of another name, a
    claude.cmd with a line npm doesn't write (one that sets a variable, one after the program), one that passes
    arguments of its own, one that starts a program of another package or of none, or two programs, one whose
    program isn't there and one that can't be read all run as they are."""
    launcher = _npm_prefix(tmp_path, EXE_SHIM, *PACKAGE, "bin", "claude.exe")
    exe = launcher.parent.joinpath(*PACKAGE, "bin", "claude.exe")
    wrapper = launcher.with_name("my-claude.cmd")
    _write_launcher(wrapper, EXE_SHIM)
    assert launch_command(str(wrapper), platform="win32") == [str(wrapper)]

    def as_launcher(text: str, newline: str = "\r\n") -> list[str]:
        _write_launcher(launcher, text, newline)
        return launch_command(str(launcher), platform="win32")

    program_line = '"%dp0%\\node_modules\\@anthropic-ai\\claude-code\\bin\\claude.exe"   %*'
    for own in (
        "SET HTTPS_PROXY=http://proxy.example:8080",
        "set CLAUDE_CONFIG_DIR=D:\\claude",
        "cd /d D:\\work",
    ):
        assert as_launcher(EXE_SHIM.replace(program_line, f"{own}\n{program_line}")) == [str(launcher)], own
    assert as_launcher(EXE_SHIM + "echo done\n") == [str(launcher)]
    assert as_launcher(EXE_SHIM.replace("   %*", " --model opus %*")) == [str(launcher)]
    assert as_launcher(EXE_SHIM.replace("   %*", " %* --verbose")) == [str(launcher)]
    assert as_launcher(EXE_SHIM.replace("   %*", " %* & echo done")) == [str(launcher)]
    assert as_launcher(EXE_SHIM + program_line.replace("claude.exe", "other.exe") + "\n") == [str(launcher)]
    outside = launcher.parent / "other.exe"
    outside.write_bytes(b"MZ")
    escaping = program_line.replace("bin\\claude.exe", "..\\..\\..\\other.exe")
    assert as_launcher(EXE_SHIM.replace(program_line, escaping)) == [str(launcher)]
    elsewhere = launcher.parent / "tools" / "claude.exe"
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(b"MZ")
    assert as_launcher('@echo off\n"%~dp0\\tools\\claude.exe" %*\n') == [str(launcher)]
    assert as_launcher("@echo off\nclaude-wrapper.exe %*\n") == [str(launcher)]
    exe.unlink()
    assert as_launcher(EXE_SHIM) == [str(launcher)]
    assert shim_program(tmp_path / "missing" / "claude.cmd") is None
    # npm's own, with its program there: copied with other line ends too, and with its folder written %DP0%
    exe.write_bytes(b"MZ")
    for newline in ("\r\n", "\n", "\r\r\n"):
        assert as_launcher(EXE_SHIM, newline) == [str(exe)], repr(newline)
    assert as_launcher(EXE_SHIM.replace("%dp0%", "%DP0%")) == [str(exe)]


def test_a_reading_through_npm_s_launcher_starts_claude_exe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What makes a reading start: without the prompt, its command line (the escaped schema) is still longer than
    cmd.exe takes, so the backend, version and sign-in checks start the claude.exe behind npm's launcher; through a
    batch file that can't be bypassed, every reading is refused with what to do."""
    launcher = _npm_prefix(tmp_path, EXE_SHIM, *PACKAGE, "bin", "claude.exe")
    exe = str(launcher.parent.joinpath(*PACKAGE, "bin", "claude.exe"))
    monkeypatch.setattr(claude_cli, "launch_command", functools.partial(launch_command, platform="win32"))
    _, system = render("extract_system", language_name="German")
    request = LLMRequest(purpose="extract", prompt="(the letter)", system=system, schema=extraction_schema())
    args = ClaudeCLIBackend(binary=str(launcher)).build_args(request)
    assert args[0] == exe and command_line_problem(args, platform="win32") is None
    through_cmd = [str(launcher), *args[1:]]
    assert len(subprocess.list2cmdline(through_cmd)) > CMD_LIMIT
    assert command_line_problem(through_cmd, platform="win32") is not None

    started: list[list[str]] = []

    async def short_run(args: list[str], timeout_s: float) -> bytes:
        started.append(args)
        return b"2.1.352 (Claude Code)" if args[-1] == "--version" else b"{}"

    monkeypatch.setattr(claude_cli, "_short_run", short_run)
    assert asyncio.run(claude_cli.version(str(launcher))) == "2.1.352 (Claude Code)"
    asyncio.run(claude_cli.auth_status(str(launcher)))
    assert started == [[exe, "--version"], [exe, "auth", "status"]]


def test_a_command_line_windows_wont_start_is_refused_with_what_to_do() -> None:
    """cmd.exe starts a launcher's command line of at most 8,191 characters, Windows a program's of at most
    32,766 (32,767 with the null that ends it); a longer one is refused before anything starts, saying how to get
    Claude Code's own program."""
    short = ["claude.cmd", "-p", "x" * 100]
    assert command_line_problem(short, platform="win32") is None
    at_limit = ["claude.cmd", "x" * (CMD_LIMIT - len("claude.cmd "))]
    assert len(subprocess.list2cmdline(at_limit)) == CMD_LIMIT
    assert command_line_problem(at_limit, platform="win32") is None
    over = [*at_limit[:1], at_limit[1] + "x"]
    problem = command_line_problem(over, platform="win32")
    assert problem is not None
    assert (
        "8,192 characters long" in problem
        and "claude.cmd, which cmd.exe runs, takes at most 8,191" in problem
    )
    assert "irm https://claude.ai/install.ps1 | iex" in problem and "ORDNUNG_CLAUDE_BIN" in problem
    program = [r"C:\Tools\claude.exe", "y" * (PROGRAM_LIMIT - len(r"C:\Tools\claude.exe "))]
    assert len(subprocess.list2cmdline(program)) == PROGRAM_LIMIT == 32766
    assert command_line_problem(program, platform="win32") is None
    longer = [*program[:1], program[1] + "y"]
    assert "32,767 characters long, and Windows takes at most 32,766" in (
        command_line_problem(longer, platform="win32") or ""
    )
    assert command_line_problem([r"C:\Tools\claude.exe", "y" * 9000], platform="win32") is None
    # other systems have no such limit to check (Linux's is 128 KiB per argument)
    assert command_line_problem(over, platform="linux") is None
    assert command_line_problem(over, platform="darwin") is None


def test_a_reading_s_command_line_fits_windows(tmp_path: Path) -> None:
    """A reading started as a program: its system prompt (about 12,700 characters) is a file, not on the command
    line, which keeps the flags and the answer's schema, well inside what Windows starts for a program."""
    exe = tmp_path / "claude.exe"
    exe.write_bytes(b"MZ")
    _, system = render("extract_system", language_name="German")
    request = LLMRequest(purpose="extract", prompt="(the letter)", system=system, schema=extraction_schema())
    args = ClaudeCLIBackend(binary=str(exe)).build_args(request)
    assert system not in args
    assert args[args.index("--system-prompt-file") + 1] == SYSTEM_PROMPT_FILE
    assert command_line_problem(args, platform="win32") is None
    assert len(subprocess.list2cmdline(args)) < PROGRAM_LIMIT // 2
    # with the prompt on it, as before, it was two thirds of the most Windows starts
    at = args.index("--system-prompt-file")
    before = [*args[:at], "--system-prompt", system, *args[at + 2 :]]
    assert len(subprocess.list2cmdline(before)) > 2 * len(subprocess.list2cmdline(args))


def test_the_system_prompt_file_is_the_prompt_byte_for_byte(tmp_path: Path) -> None:
    """Written as UTF-8 bytes, so Windows translates no newline and no character is lost."""
    request = LLMRequest(
        purpose="extract", prompt="", system="Zeile 1\nÄnderung: 100 % & mehr | „so“\r\nEnde"
    )
    write_call_files(request, tmp_path)
    assert (tmp_path / SYSTEM_PROMPT_FILE).read_bytes() == request.system.encode("utf-8")


MENTIONS = [
    # what the text says, what Claude Code gets
    ("Anlage @~/.ssh/id_rsa", "Anlage ＠~/.ssh/id_rsa"),
    ("@C:/Users/me/.claude/.credentials.json", "＠C:/Users/me/.claude/.credentials.json"),
    ("Zeile\n@notes.txt", "Zeile\n＠notes.txt"),
    ("a\t@b c\u00a0@d e\u3000@f g\ufeff@h", "a\t＠b c\u00a0＠d e\u3000＠f g\ufeff＠h"),
    ('siehe @"~/Meine Dateien/x.txt"', 'siehe ＠"~/Meine Dateien/x.txt"'),
    ("(@stadtwerke) [@x] <@y> :@z", "(＠stadtwerke) [＠x] <＠y> :＠z"),
    # an e-mail address keeps its "@": Claude Code reads none in one
    (
        "info@stadt-musterstadt.de, a.b+c_d@x.org, jörg@münchen.de",
        "info@stadt-musterstadt.de, a.b+c_d@x.org, jörg@münchen.de",
    ),
    ("o'neil@x.ie / 1@2", "o'neil@x.ie / 1@2"),
]


def test_a_file_mention_in_the_text_reaches_claude_code_defused() -> None:
    """Claude Code reads a file into the request for an "@" and a path at the start or after a space, even with
    no tools; a letter could so send any file the person can read. Every "@" outside an e-mail address goes as "＠",
    which it doesn't read, in the message the backend writes."""

    def check(text: str, sent: str) -> None:
        assert defuse_mentions(text) == sent
        line, nbytes = build_user_message(LLMRequest(purpose="extract", prompt=text, system="x"))
        assert json.loads(line)["message"]["content"][0]["text"] == sent and nbytes == len(sent.encode())

    check_rows(MENTIONS, check)


def test_a_quote_copied_with_the_defused_mention_still_matches_the_page() -> None:
    """The quote check folds "＠" back to "@" (NFKC), so a quote the model copies from the defused text matches."""
    assert (
        normalise_with_map("Ihre Anlage ＠stadtwerke")[0] == normalise_with_map("Ihre Anlage @stadtwerke")[0]
    )
