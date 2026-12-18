"""How ``claude`` is started on Windows, where a command line has a length limit: npm's ``claude.cmd`` launcher is
bypassed for the program it starts, the system prompt goes in a file, and a command line Windows won't start is
refused with what to do. Platform-independent: each function takes the platform to decide for."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from ordnung.llm import claude_cli
from ordnung.llm.base import LLMRequest
from ordnung.llm.claude_cli import (
    CMD_LIMIT,
    PROGRAM_LIMIT,
    SYSTEM_PROMPT_FILE,
    ClaudeCLIBackend,
    command_line_problem,
    launch_command,
    shim_program,
    write_call_files,
)
from ordnung.llm.prompts import render
from ordnung.llm.schemas import extraction_schema

#: What npm (cmd-shim) writes for Claude Code today, whose package's program is bin/claude.exe.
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

#: What it wrote while the package's program was a Node.js script.
JS_SHIM = r"""@ECHO off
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
"""

#: An older npm's, which names node.exe first and the script after it.
OLD_JS_SHIM = r"""@IF EXIST "%~dp0\node.exe" (
  "%~dp0\node.exe"  "%~dp0\node_modules\@anthropic-ai\claude-code\cli.js" %*
) ELSE (
  @SETLOCAL
  @SET PATHEXT=%PATHEXT:;.JS;=;%
  node  "%~dp0\node_modules\@anthropic-ai\claude-code\cli.js" %*
)
"""

PACKAGE = ("node_modules", "@anthropic-ai", "claude-code")


def _npm_prefix(tmp_path: Path, shim: str, *program: str) -> Path:
    """An npm prefix folder with the launcher ``claude.cmd`` (text ``shim``) and the file ``program`` beside it."""
    prefix = tmp_path / "npm"
    (prefix / Path(*program)).parent.mkdir(parents=True, exist_ok=True)
    (prefix / Path(*program)).write_bytes(b"MZ")
    launcher = prefix / "claude.cmd"
    launcher.write_text(shim, encoding="utf-8")
    return launcher


def test_npm_s_launcher_is_bypassed_for_the_claude_exe_it_starts(tmp_path: Path) -> None:
    """The case that failed: npm's ``claude.cmd`` ran Claude Code through cmd.exe, which starts no command line
    over 8,191 characters. The ``claude.exe`` it names is started instead."""
    launcher = _npm_prefix(tmp_path, EXE_SHIM, *PACKAGE, "bin", "claude.exe")
    exe = launcher.parent.joinpath(*PACKAGE, "bin", "claude.exe")
    assert launch_command(str(launcher), platform="win32") == [str(exe)]
    assert claude_cli._is_launcher(r"C:\npm\CLAUDE.CMD") and claude_cli._is_launcher("claude.bat")
    # anywhere else a .cmd is nothing special, and on Windows a program runs as it is
    assert launch_command(str(launcher), platform="linux") == [str(launcher)]
    assert launch_command(str(exe), platform="win32") == [str(exe)]


@pytest.mark.parametrize("shim", [JS_SHIM, OLD_JS_SHIM], ids=["cmd-shim", "older"])
def test_a_launcher_of_a_script_runs_node_with_it(
    tmp_path: Path, shim: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A launcher of a Node.js script: the ``node.exe`` beside it, else the one on PATH, runs the script it names
    (the last program it names: an older one names node.exe first); without Node.js the launcher runs as it is."""
    launcher = _npm_prefix(tmp_path, shim, *PACKAGE, "cli.js")
    script = str(launcher.parent.joinpath(*PACKAGE, "cli.js"))
    monkeypatch.setattr(claude_cli.shutil, "which", lambda name: r"C:\Program Files\nodejs\node.exe")
    assert launch_command(str(launcher), platform="win32") == [r"C:\Program Files\nodejs\node.exe", script]
    (launcher.parent / "node.exe").write_bytes(b"MZ")
    assert launch_command(str(launcher), platform="win32") == [str(launcher.parent / "node.exe"), script]
    (launcher.parent / "node.exe").unlink()
    monkeypatch.setattr(claude_cli.shutil, "which", lambda name: None)
    assert launch_command(str(launcher), platform="win32") == [str(launcher)]


def test_a_launcher_whose_program_is_not_there_runs_as_it_is(tmp_path: Path) -> None:
    """Nothing is started that isn't there: a launcher naming a missing program, one naming none, and one that
    can't be read run as they are — unless npm's own claude.exe is beside it."""
    launcher = _npm_prefix(tmp_path, EXE_SHIM, "elsewhere.txt")
    assert launch_command(str(launcher), platform="win32") == [str(launcher)]
    other = launcher.with_name("other.bat")
    other.write_text("@echo off\r\nclaude-wrapper.exe %*\r\n", encoding="utf-8")
    assert shim_program(other) is None
    assert launch_command(str(other), platform="win32") == [str(other)]
    assert shim_program(tmp_path / "missing.cmd") is None
    exe = launcher.parent.joinpath(*PACKAGE, "bin", "claude.exe")
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    assert launch_command(str(other), platform="win32") == [str(exe)]


def test_a_command_line_windows_wont_start_is_refused_with_what_to_do() -> None:
    """cmd.exe starts a launcher's command line of at most 8,191 characters, Windows a program's of at most
    32,767; a longer one is refused before anything starts, saying how to get Claude Code's own program."""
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
    program = [r"C:\Tools\claude.exe", "y" * PROGRAM_LIMIT]
    assert "Windows takes at most 32,767" in (command_line_problem(program, platform="win32") or "")
    assert command_line_problem([r"C:\Tools\claude.exe", "y" * 9000], platform="win32") is None
    # other systems have no such limit to check (Linux's is 128 KiB per argument)
    assert command_line_problem(over, platform="linux") is None
    assert command_line_problem(over, platform="darwin") is None


def test_a_reading_s_command_line_fits_windows(tmp_path: Path) -> None:
    """The reading that failed: its system prompt (about 12,700 characters) is no longer on the command line, which
    keeps only the answer's schema and short flags, well inside what Windows starts for a program."""
    exe = tmp_path / "claude.exe"
    exe.write_bytes(b"MZ")
    _, system = render("extract_system", language_name="German")
    request = LLMRequest(purpose="extract", prompt="(the letter)", system=system, schema=extraction_schema())
    args = ClaudeCLIBackend(binary=str(exe)).build_args(request)
    assert system not in args
    assert args[args.index("--system-prompt-file") + 1] == SYSTEM_PROMPT_FILE
    assert command_line_problem(args, platform="win32") is None
    assert len(subprocess.list2cmdline(args)) < PROGRAM_LIMIT // 2
    # with the prompt on the command line, as before, it was past what cmd.exe starts
    before = [*args[: args.index("--system-prompt-file")], "--system-prompt", system]
    assert len(subprocess.list2cmdline(before)) > CMD_LIMIT


def test_the_system_prompt_file_is_the_prompt_byte_for_byte(tmp_path: Path) -> None:
    """Written as UTF-8 bytes, so Windows translates no newline and no character is lost."""
    request = LLMRequest(
        purpose="extract", prompt="", system="Zeile 1\nÄnderung: 100 % & mehr | „so“\r\nEnde"
    )
    write_call_files(request, tmp_path)
    assert (tmp_path / SYSTEM_PROMPT_FILE).read_bytes() == request.system.encode("utf-8")
