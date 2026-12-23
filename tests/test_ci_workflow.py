"""ci.yml and weekly.yml: what would go wrong without anything else failing. A check that may fail unseen, a recorded
split no gate replays, an end-to-end test no leg runs, a test that skips in CI where it must run, an audit that ignores
more than it says."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
import yaml
from evals import splits

from ordnung.doctor import native_install
from ordnung.llm.claude_cli import MIN_CLAUDE_VERSION, version_text

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
WEB = ROOT / "web"


def _jobs(name: str = "ci.yml") -> dict[str, Any]:
    return dict(yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))["jobs"])


def _script(job: dict[str, Any]) -> str:
    return "\n".join(step.get("run", "") for step in job["steps"])


@pytest.mark.parametrize("name", ["ci.yml", "weekly.yml"])
def test_no_check_may_fail_unseen(name: str) -> None:
    """release.yml releases only what CI passed: no job or step may fail and still count as passed."""
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    assert "continue-on-error" not in text and "|| true" not in text
    assert all("if" not in job for job in _jobs(name).values())


def test_only_a_pull_request_s_older_run_is_cancelled() -> None:
    """release.yml needs CI's run on main to have passed, and a cancelled run never has."""
    workflow = yaml.safe_load((WORKFLOWS / "ci.yml").read_text(encoding="utf-8"))
    assert workflow["concurrency"]["cancel-in-progress"] == "${{ github.event_name == 'pull_request' }}"


def test_the_only_third_party_action_runs_release_yml_s_commit() -> None:
    release = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
    (pinned,) = re.findall(r"uses: astral-sh/setup-uv@([0-9a-f]{40} # v\S+)", release)
    for name in ("ci.yml", "weekly.yml"):
        uses = set(re.findall(r"uses: (\S+@.+)", (WORKFLOWS / name).read_text(encoding="utf-8")))
        others = {use for use in uses if not use.startswith("actions/")}
        assert others == {f"astral-sh/setup-uv@{pinned}"}, name


def test_every_read_of_every_recorded_split_is_replayed_with_a_gate(tmp_path: Path) -> None:
    """The benchmark step, run with a stand-in for ``ordnung``, asks for every date right and none dangerously late on
    read 1 of each split the code was tuned on and on every read of the held-out ones (all but the letter set aside),
    and it fails as soon as one replay does."""
    (step,) = [s["run"] for s in _jobs()["benchmarks"]["steps"] if "ordnung eval" in s.get("run", "")]
    calls, fake = tmp_path / "calls", tmp_path / ".venv" / "bin" / "ordnung"
    fake.parent.mkdir(parents=True)
    fake.write_text(
        '#!/bin/sh\necho "$@" >> calls\ncase "$*" in *"$FAIL"*) exit 1;; esac\n', encoding="utf-8"
    )
    fake.chmod(0o755)

    def run(fail: str) -> int:
        command = ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", step]  # as GitHub runs a step
        return subprocess.run(command, cwd=tmp_path, env={**os.environ, "FAIL": fail}, check=False).returncode

    assert run("no such call") == 0
    gates = {}
    for line in calls.read_text(encoding="utf-8").splitlines():
        words = line.split()
        given = {word: words[at + 1] for at, word in enumerate(words[:-1]) if word.startswith("--")}
        assert given["--max-dangerous-late"] == "0", line
        key = (given.get("--split", "test"), int(given.get("--repeat", 1)))
        gates[key] = float(given["--min-accuracy"])
    expected = {(split.name, 1): 1.0 for split in splits.REGISTRY if not splits.is_final(split.name)}
    for read in (1, 2, 3):
        expected |= {("holdout5", read): 0.991, ("newkinds2", read): 1.0}
    assert gates == expected
    assert {split.name for split in splits.REGISTRY} == {name for name, _ in gates}
    for split in ("dev", "holdout4", "holdout5"):
        assert run(f"--split {split} ") != 0, split


def test_the_audit_ignores_one_flaw_only_while_no_pillow_fixes_it_and_nothing_here_uses_the_part() -> None:
    """CVE-2026-137940 is a crash in Pillow's ``ImageMath`` that no release fixes (23 Dec 2026): an audit red for it
    would hide the next flaw. The exception stands only for the version it was judged on, and while no code here uses
    that part."""
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert re.findall(r"--ignore-vuln[ =](\S+)", makefile) == ["CVE-2026-137940"]
    assert "make audit" in _script(_jobs()["audit"]) and "make audit" in _script(_jobs("weekly.yml")["audit"])
    pins = (ROOT / "constraints.txt").read_text(encoding="utf-8").splitlines()
    assert "pillow==13.0.0" in pins, (
        "a newer Pillow: take --ignore-vuln out of the Makefile if it fixes the flaw"
    )
    ours = [path for folder in ("src/ordnung", "evals", "scripts") for path in (ROOT / folder).rglob("*.py")]
    using = [path for path in ours if re.search(r"ImageMath|_imagingmath", path.read_text(encoding="utf-8"))]
    assert len(ours) > 100 and not using, f"ImageMath can crash on a crafted picture: {using}"


def test_the_tests_that_skip_elsewhere_must_run_in_ci() -> None:
    """The samples' byte-for-byte check, the real Tesseract's tests and those that need Node skip where a library or a
    program is missing: in CI each has one job where that fails instead."""
    jobs = _jobs()
    assert jobs["slow"]["env"]["ORDNUNG_REQUIRE_SAMPLES"] == "1" and "pytest -m slow " in _script(
        jobs["slow"]
    )
    assert (
        jobs["backend"]["env"]["ORDNUNG_REQUIRE_TESSERACT"] == "${{ matrix.python == '3.12' && '1' || '' }}"
    )
    assert "tesseract-ocr-deu" in _script(jobs["backend"]) and "tesseract-ocr-deu" in _script(jobs["e2e"])
    (needs_node,) = [s for s in jobs["e2e"]["steps"] if "ORDNUNG_REQUIRE_MOCK_CHECK" in s.get("env", {})]
    assert test_every_end_to_end_test_runs_in_exactly_one_leg.__name__ in needs_node["run"]
    # the samples regenerate only with the libraries they were made with
    manifest = json.loads((ROOT / "src/ordnung/demo/samples/manifest.json").read_text(encoding="utf-8"))
    pins = (ROOT / "constraints.txt").read_text(encoding="utf-8").splitlines()
    for name in ("fpdf2", "fonttools", "pillow", "pypdfium2"):
        assert f"{name}=={manifest['generator']['environment'][name]}" in pins, name


def test_coverage_counts_branches_and_has_floors() -> None:
    coverage = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["coverage"]
    assert coverage["run"]["branch"] is True and 90 <= coverage["report"]["fail_under"] < 100
    jobs = _jobs()
    assert "--cov=ordnung" in [leg.get("options") for leg in jobs["backend"]["strategy"]["matrix"]["include"]]
    for package in ("sync", "phone"):
        (floor,) = re.findall(rf"/ordnung/{package}/\*' .*--fail-under=(\d+)", _script(jobs["backend"]))
        assert int(floor) >= 80, package
    assert "--cov=ordnung.rules --cov-branch" in _script(jobs["slow"])
    assert "--cov-fail-under=100" in _script(jobs["slow"])


def test_windows_and_macos_run_the_same_check() -> None:
    windows, macos = _jobs()["windows"], _jobs("weekly.yml")["macos"]
    assert (windows["runs-on"], macos["runs-on"]) == ("windows-latest", "macos-latest")
    assert windows["steps"] == macos["steps"] and "scripts/check_system.py" in _script(windows)


def test_the_weekly_run_installs_claude_code_as_the_guide_says() -> None:
    job = _jobs("weekly.yml")["claude-code"]
    assert job["strategy"]["matrix"]["claude"] == ["latest", version_text(MIN_CLAUDE_VERSION)]
    install = native_install("linux")
    assert f"`{install}`" in (ROOT / "docs/guide.md").read_text(encoding="utf-8")
    assert f"{install} -s ${{{{ matrix.claude }}}}" in _script(job)
    assert "secrets." not in json.dumps(job)


def test_a_hung_test_is_named_before_its_job_s_time_limit() -> None:
    options = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["pytest"]
    jobs = [*_jobs().values(), *_jobs("weekly.yml").values()]
    shortest = min(job["timeout-minutes"] for job in jobs if "pytest" in _script(job))
    assert options["ini_options"]["faulthandler_timeout"] == 600 < 60 * shortest


def _listed(group: str | None, *args: str) -> list[str]:
    """The tests Playwright lists for ``group`` (``None``: the whole run)."""
    env = {key: value for key, value in os.environ.items() if key not in ("E2E_GROUP", "CI")}
    command = [str(WEB / "node_modules" / ".bin" / "playwright"), "test", "--list", *args]
    listing = subprocess.run(
        command,
        cwd=WEB,
        capture_output=True,
        text=True,
        check=False,
        env={**env, "E2E_GROUP": group} if group else env,
    )
    assert listing.returncode == 0, listing.stderr or listing.stdout
    line = re.compile(r"^\s+\[[\w-]+\] › \S+:\d+:\d+ › ")
    return [text.strip() for text in listing.stdout.splitlines() if line.match(text)]


@pytest.mark.skipif(
    os.environ.get("ORDNUNG_REQUIRE_MOCK_CHECK") != "1"
    and (shutil.which("node") is None or not (WEB / "node_modules" / ".bin").exists()),
    reason="needs node and web/node_modules (npm ci in web/)",
)
def test_every_end_to_end_test_runs_in_exactly_one_leg() -> None:
    """The legs' tests (a group of web/e2e/env.ts and its ``--shard``) are the whole run's, each once, and every spec
    file is among them: one that no project takes would never run."""
    whole = _listed(None)
    listed = {line.split(" › ")[1].rsplit(":", 2)[0] for line in whole}
    on_disk = {path.relative_to(WEB / "e2e").as_posix() for path in (WEB / "e2e").rglob("*.spec.ts")}
    assert on_disk <= listed, "a spec file no project of playwright.config.ts takes never runs"
    seen: Counter[str] = Counter()
    for leg in _jobs()["e2e"]["strategy"]["matrix"]["include"]:
        seen.update(_listed(leg["group"], f"--shard={leg['shard']}"))
    assert [test for test, count in seen.items() if count > 1] == []
    assert sorted(seen) == sorted(whole), "a test runs in no leg"
