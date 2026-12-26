"""scripts/check_claude_flags.py: CI's weekly run installs the real Claude Code and checks, without signing in
and without spending tokens, that it still takes every flag Ordnung passes. Here a fake ``claude`` that reads
its options as Claude Code does stands in for it."""

from __future__ import annotations

import inspect
import json
import os
import re
import stat
import sys
from pathlib import Path

import pytest
from scripts import check_claude_flags
from scripts.check_claude_flags import CANARY, KEPT_BEFORE, MENTION_STARTS, main, mention_text, ordnung_argv

from helpers_tables import check_rows
from ordnung.llm.claude_cli import ClaudeCLIBackend, defuse_mentions

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the fake claude is a script with a shebang")

#: A fake ``claude``: ``--version`` and ``--help`` answer like Claude Code; otherwise an option it doesn't know
#: is refused as commander refuses it, a ``--system-prompt-file`` missing from its working folder fails as there,
#: and a call with known options fails for want of a sign-in — unless it has an API to send to
#: (``ANTHROPIC_BASE_URL``): then, as Claude Code does, it reads the file each mention in its message names (an "@"
#: at the start or after a space; with ``mentions="any"`` a full-width "＠" too, with ``"loose"`` an "@" after
#: anything, with ``"none"`` none) into the
#: request it sends there. Each call appends its arguments, environment and standard input to the log.
FAKE = """#!{python}
import json, os, re, sys, urllib.request
KNOWN = {known!r}
HIDDEN = {hidden!r}
MENTIONS = {mentions!r}
args = sys.argv[1:]
stdin = sys.stdin.read()
with open({log!r}, "a", encoding="utf-8") as log:
    log.write(json.dumps({{"argv": args, "env": dict(os.environ), "stdin": stdin}}) + "\\n")
if args == ["--version"]:
    print({version!r})
    sys.exit(0)
if args == ["--help"]:
    print("Usage: claude [options] [command] [prompt]\\n\\nOptions:")
    for flag in KNOWN:
        if flag not in HIDDEN:
            print(f"  {{flag}} <value>   what it does")
    sys.exit(0)
for arg in args:
    if arg.startswith("-") and arg not in KNOWN and {strict!r}:
        print(f"Error: unknown option '{{arg}}'", file=sys.stderr)
        sys.exit(1)
if "--system-prompt-file" in args:
    named = os.path.abspath(args[args.index("--system-prompt-file") + 1])
    if not os.path.isfile(named):
        print(f"Error: System prompt file not found: {{named}}", file=sys.stderr)
        sys.exit(1)
if os.environ.get("ANTHROPIC_BASE_URL") and stdin:
    text = json.loads(stdin)["message"]["content"][0]["text"]
    at = "[@\\uff20]" if MENTIONS == "any" else "@"
    before = "" if MENTIONS == "loose" else r"(?:^|(?<=\\s))"
    read = []
    for quoted, bare in ([] if MENTIONS == "none" else re.findall(rf'{{before}}{{at}}(?:"([^"]+)"|(\\S+))', text)):
        path = os.path.expanduser(quoted or bare)
        if os.path.isfile(path):
            read.append(open(path, encoding="utf-8").read())
    body = json.dumps({{"text": text, "read": read}}).encode()
    urllib.request.urlopen(os.environ["ANTHROPIC_BASE_URL"] + "/v1/messages", body).read()
    print('{{"type":"result","is_error":false,"result":"OK"}}')
    sys.exit(0)
print('{{"type":"result","is_error":true,"result":"Not logged in · Please run /login"}}')
sys.exit(1)
"""

#: Every flag Ordnung passes (as ``ClaudeCLIBackend.build_args`` writes them).
FLAGS = sorted(set(re.findall(r'"(--?[A-Za-z][\w-]*)"', inspect.getsource(ClaudeCLIBackend.build_args))))


def _fake(
    tmp_path: Path,
    *,
    known: list[str] = FLAGS,
    hidden: tuple[str, ...] = (),
    version: str = "2.1.5 (Claude Code)",
    strict: bool = True,
    mentions: str = "read",
) -> tuple[Path, Path]:
    log = tmp_path / "calls.jsonl"
    path = tmp_path / "claude"
    script = FAKE.format(
        python=sys.executable,
        known=known,
        hidden=hidden,
        version=version,
        strict=strict,
        mentions=mentions,
        log=str(log),
    )
    path.write_text(script, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path, log


def _calls(log: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def test_the_checked_call_passes_every_flag_ordnung_passes(tmp_path: Path) -> None:
    """The argument list is the backend's own, for a call that uses every option: a new flag in
    ``build_args`` is checked too."""
    assert {"-p", "--json-schema", "--mcp-config", "--max-budget-usd", "--include-partial-messages"} <= set(
        FLAGS
    )
    claude, _ = _fake(tmp_path)
    argv = ordnung_argv(str(claude), tmp_path / "data")
    assert argv[0] == str(claude)
    assert sorted({arg for arg in argv[1:] if arg.startswith("-")}) == FLAGS


def test_a_claude_that_takes_every_flag_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    claude, log = _fake(tmp_path)
    assert main(["--claude", str(claude)]) == 0
    out = capsys.readouterr().out
    assert "Claude Code 2.1.5 takes every flag Ordnung passes and reads no file a message names" in out
    called = [call["argv"] for call in _calls(log)]
    assert ["--version"] in called and ["--help"] in called
    assert any(CANARY in args for args in called)  # the made-up flag was refused, so the real ones were read


def test_a_flag_claude_no_longer_takes_fails_the_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    claude, _ = _fake(tmp_path, known=[flag for flag in FLAGS if flag != "--max-budget-usd"])
    assert main(["--claude", str(claude)]) == 1
    printed = capsys.readouterr()
    assert "Error: unknown option '--max-budget-usd'" in printed.out + printed.err
    # Claude Code stops at the first option it can't read, so the made-up flag after them is never read:
    # that is no second problem (the log blamed Claude Code for taking any option)
    assert CANARY not in printed.err
    assert printed.err.count("error: ") == 1


def test_a_claude_given_by_a_relative_path_is_checked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A relative ``--claude`` was started from the fresh home folder, where it
    isn't, and the check ended in a traceback."""
    claude, _ = _fake(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert main(["--claude", os.path.join(".", claude.name)]) == 0
    assert "takes every flag Ordnung passes" in capsys.readouterr().out


def test_a_claude_that_can_t_be_started_fails_the_check_with_a_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    claude, _ = _fake(tmp_path)
    claude.chmod(0o644)
    assert main(["--claude", str(claude)]) == 1
    assert "could not start" in capsys.readouterr().err


def test_a_claude_that_never_refuses_an_option_fails_the_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Were unknown options taken in silence, a quiet answer would prove nothing."""
    claude, _ = _fake(tmp_path, strict=False)
    assert main(["--claude", str(claude)]) == 1
    assert f"didn't refuse the made-up flag {CANARY}" in capsys.readouterr().err


TOO_OLD_OR_UNREADABLE_VERSIONS = ["2.0.99 (Claude Code)", "Claude Code"]


def test_a_claude_older_than_ordnung_needs_or_without_a_version_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def check(version: str) -> None:
        claude, _ = _fake(tmp_path, version=version)
        assert main(["--claude", str(claude)]) == 1
        assert "2.1.0" in capsys.readouterr().err

    check_rows(TOO_OLD_OR_UNREADABLE_VERSIONS, check)


def test_a_flag_missing_from_help_is_only_a_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    claude, _ = _fake(tmp_path, hidden=("--strict-mcp-config",))
    assert main(["--claude", str(claude)]) == 0
    assert "warning: claude --help no longer lists --strict-mcp-config" in capsys.readouterr().out


def test_claude_runs_signed_out_with_nothing_to_send(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No credentials reach it (a fresh home folder, none of the variables that sign Claude Code in) and its
    standard input is empty, so no prompt can reach a model; the mention check's calls send their message only
    to the check's own server on 127.0.0.1, with a made-up key."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-not-a-key")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "not-a-token")
    claude, log = _fake(tmp_path)
    assert main(["--claude", str(claude)]) == 0
    calls = _calls(log)
    mentions = [
        call for call in calls if isinstance(call["env"], dict) and "ANTHROPIC_BASE_URL" in call["env"]
    ]
    assert len(mentions) == 2
    for call in calls:
        env = call["env"]
        assert isinstance(env, dict)
        assert "CLAUDE_CODE_OAUTH_TOKEN" not in env
        assert env["HOME"] != os.environ.get("HOME")
        if call in mentions:
            assert env["ANTHROPIC_BASE_URL"].startswith("http://127.0.0.1:")
            assert env["ANTHROPIC_API_KEY"] == "sk-ant-ordnung-mention-check"
        else:
            assert "ANTHROPIC_API_KEY" not in env and call["stdin"] == ""


def test_the_system_prompt_file_is_written_where_claude_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The argument list names the system prompt's file, relative to where Claude Code runs, so the check
    writes it there, as a call does; without it Claude Code fails ("System prompt file not found"), and that is a
    problem, not a pass. Claude Code's --help names the flag only inside another's text: no warning for that."""
    claude, _ = _fake(tmp_path, hidden=("--system-prompt-file",))
    assert main(["--claude", str(claude)]) == 0
    assert "--system-prompt-file" not in capsys.readouterr().out
    monkeypatch.setattr(check_claude_flags, "write_call_files", lambda request, folder: None)
    assert main(["--claude", str(claude)]) == 1
    assert "System prompt file not found" in capsys.readouterr().err


MENTION_OUTCOMES = [
    # how Claude Code reads mentions, whether the check passes, what it says
    ("read", 0, "reads no file a message names"),
    ("any", 1, "read a file a message names although Ordnung defused its mentions"),
    ("loose", 1, "it reads a mention where Ordnung leaves the"),
    ("none", 0, 'read no file a message names with an "@", so the mention check proves less'),
]


def test_the_mention_check_catches_a_claude_that_reads_a_defused_mention(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The message Ordnung builds must send no file it names, and the same message as written must (else the
    check only warns that it proves less): a Claude Code that read the full-width "＠" too, or an "@" in an
    e-mail address, fails the check."""

    def check(mentions: str, exit_code: int, said: str) -> None:
        claude, _ = _fake(tmp_path / mentions, mentions=mentions)
        assert main(["--claude", str(claude)]) == exit_code
        printed = capsys.readouterr()
        assert said in printed.out + printed.err

    for row in MENTION_OUTCOMES:
        (tmp_path / row[0]).mkdir()
    check_rows(MENTION_OUTCOMES, check)


def test_the_mention_text_names_the_file_every_way_claude_code_reads_one() -> None:
    """At the start, after every kind of space Claude Code reads one after, and in quotes; Ordnung's message
    has none of them left. And after each character Ordnung leaves an "@" after, which it keeps."""
    paths = ["~/secret.txt", "/abs/secret.txt"]
    text = mention_text(paths)
    assert text.startswith("@~/secret.txt")
    for start in MENTION_STARTS:
        assert f"{start}@/abs/secret.txt" in text
    assert ' @"~/secret.txt"' in text
    defused = defuse_mentions(text)
    for before in KEPT_BEFORE:
        assert f"Anlage{before}@/abs/secret.txt" in defused, before
    assert defused.count("@") == len(KEPT_BEFORE) * len(paths)


def test_no_claude_fails_the_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--claude", str(tmp_path / "missing" / "claude")]) == 1
    assert "not found" in capsys.readouterr().err
