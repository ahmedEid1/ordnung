"""The request lock (``requests.lock.json`` beside the recordings, ``evals/harness.py``).

A replay key holds what identifies a request's *input* (the letter's hash, today, the prompt versions), not every
byte the model reads: a change to how the page text is laid out, say, leaves every key as it was, and a replay would
serve the old answers to a request that is no longer sent. The lock maps each recording's key to a hash of
everything the ``claude`` CLI gets (system, prompt, schema, model, tools, MCP server, allowed tools, budget and the
attachments' bytes), so a replay of a request that changed under the same key fails and names what changed.
"""

from __future__ import annotations

import asyncio
import dataclasses
import functools
import json
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from evals import conditions, harness
from evals import run as eval_run
from evals.records import Entry

from helpers_tables import check_rows
from ordnung.assistant.mcp_server import server_config
from ordnung.assistant.rules_tools import rules_server_config
from ordnung.llm.base import Attachment, LLMRequest
from ordnung.llm.fake import FakeBackend
from test_evals_run import IDS, Responder, make_config

TEXT_LETTER = "dev-tax_assessment-A1"


@functools.cache
def _responder() -> Responder:
    """One fake model for the module's runs: its only state is a cache of the letters' texts."""
    return Responder()


@pytest.fixture(scope="module", autouse=True)
def _letters_prepared_once(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Each letter's pages are rendered and read once per module: the runs here hold what the lock records and
    refuses, not the rendering, and the same bytes make the same requests."""
    prepared: dict[tuple[str, str, Path], conditions.PreparedDocument] = {}
    real = eval_run.prepare_document

    def prepare(entry: Entry, dataset_dir: Path, work_dir: Path) -> conditions.PreparedDocument:
        key = (entry.id, entry.sha256, Path(dataset_dir))
        if key not in prepared:
            prepared[key] = real(entry, dataset_dir, tmp_path_factory.mktemp("pages"))
        return dataclasses.replace(prepared[key], entry=entry)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(eval_run, "prepare_document", prepare)
        yield


def _request(tmp_path: Path, **overrides: Any) -> LLMRequest:
    page = tmp_path / "page.jpg"
    if not page.exists():
        page.write_bytes(b"\xff\xd8 a page")
    values: dict[str, Any] = {
        "purpose": "eval_baseline",
        "prompt": "the prompt",
        "system": "the system prompt",
        "schema": {"type": "object"},
        "attachments": [Attachment(path=page, media_type="image/jpeg")],
        "doc_ids": [TEXT_LETTER],
        "cache_key": "doc|today",
        "prompt_version": "llm_only.s3",
    }
    values.update(overrides)
    return LLMRequest(**values)


def _root(tmp_path: Path) -> Path:
    return tmp_path / "recorded" / eval_run.DEFAULT_MODEL


def _lock(tmp_path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((_root(tmp_path) / harness.LOCK_FILE).read_text(encoding="utf-8"))
    return data


def _with_a_page_header(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every text letter's pages are laid out with one more line: the keys stay, the requests change."""
    original = conditions.page_delimited

    def delimited(pages: Any) -> str:
        return "Pages follow.\n" + original(pages)

    monkeypatch.setattr(conditions, "page_delimited", delimited)
    monkeypatch.setattr("ordnung.ingest.extract.page_delimited", delimited)


# --------------------------------------------------------------------------------------------------
# What the hash covers
# --------------------------------------------------------------------------------------------------


def test_the_hash_covers_what_the_cli_is_sent_and_nothing_else(tmp_path: Path) -> None:
    base = _request(tmp_path)
    digest = harness.request_sha256(base)
    fields = harness.request_fields(base)
    assert set(fields) == {
        "model",
        "system",
        "prompt",
        "schema",
        "tools",
        "mcp",
        "allowed_tools",
        "budget",
        "attachments",
    }
    never_sent = [
        {"cache_key": "another key"},
        {"prompt_version": "llm_only.s4"},
        {"timeout_s": 5.0},
        {"doc_ids": ["another-letter"]},
        {"prompt_name": "named"},
    ]
    for change in never_sent:
        assert harness.request_sha256(base.model_copy(update=change)) == digest, change
    sent = {
        "prompt": {"prompt": "another prompt"},
        "system": {"system": "another system prompt"},
        "schema": {"schema_": {"type": "array"}},
        "model": {"model": "another-model"},
        "tools": {"tools": ["Read"]},
        "allowed_tools": {"allowed_tools": ["mcp__x__*"]},
        "budget": {"max_budget_usd": 2.0},
        "mcp": {"mcp_config": {"mcpServers": {"x": {"command": "x"}}}},
    }
    for field, change in sent.items():
        changed = base.model_copy(update=change)
        assert harness.request_sha256(changed) != digest, field
        after = harness.request_fields(changed)
        assert [name for name in fields if fields[name] != after[name]] == [field]
    (tmp_path / "page.jpg").write_bytes(b"\xff\xd8 another page")
    assert harness.request_sha256(base) != digest
    assert harness.request_fields(base)["attachments"] != fields["attachments"]


def test_the_mcp_server_s_interpreter_and_data_folder_are_not_part_of_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    here = _request(tmp_path, mcp_config=rules_server_config(today="2026-10-01"))
    monkeypatch.setattr(sys, "executable", "/elsewhere/bin/python3")
    there = _request(tmp_path, mcp_config=rules_server_config(today="2026-10-01"))
    assert here.mcp_config != there.mcp_config
    assert harness.request_sha256(here) == harness.request_sha256(there)
    other_day = _request(tmp_path, mcp_config=rules_server_config(today="2026-10-02"))
    assert harness.request_sha256(other_day) != harness.request_sha256(there)

    one = _request(tmp_path, mcp_config=server_config(tmp_path / "one", rules_tools=False))
    two = _request(tmp_path, mcp_config=server_config(tmp_path / "two", rules_tools=False))
    assert harness.request_sha256(one) == harness.request_sha256(two)
    masked = _request(
        tmp_path, mcp_config=server_config(tmp_path / "two", rules_tools=False, masked_numbers=True)
    )
    assert harness.request_sha256(masked) != harness.request_sha256(two)


#: Interpreters a recording or a replay may run under: a venv on Linux, macOS and Windows, CI's toolcache, a Nix
#: wrapper, a launcher whose name says nothing. Each starts the same MCP server (``<interpreter> -m ordnung mcp``).
INTERPRETERS = (
    "/home/user/new-project/.venv/bin/python",
    "/tmp/claude-0/scratch/ev-int/.venv/bin/python3.11",
    "/Users/sam/src/ordnung/.venv/bin/python3",
    "C:\\Users\\sam\\ordnung\\.venv\\Scripts\\python.exe",
    "/opt/hostedtoolcache/Python/3.11.14/x64/bin/python3",
    "/nix/store/0abc-python3-3.11.14/bin/.python3.11-wrapped",
    "/usr/local/bin/py",
)


def test_two_venvs_give_the_same_lock_entry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The rules-tool condition's ``--mcp-config`` starts the server with ``sys.executable``, and Ask's with it too:
    a path of the machine and the venv, in what the CLI gets but in no replay key. The lock's entry (its content hash
    and every part's hash) is the same whichever interpreter made it, so a lock built on one machine checks on
    another (E2's recording found it: its request dumps differed in every rules-tool cell between two venvs)."""

    def check(interpreter: str) -> None:
        monkeypatch.setattr(sys, "executable", INTERPRETERS[0])
        here = [
            _request(tmp_path, mcp_config=rules_server_config(today="2026-10-01")),
            _request(tmp_path, purpose="ask", mcp_config=server_config(tmp_path / "one", rules_tools=False)),
        ]
        monkeypatch.setattr(sys, "executable", interpreter)
        there = [
            _request(tmp_path, mcp_config=rules_server_config(today="2026-10-01")),
            _request(tmp_path, purpose="ask", mcp_config=server_config(tmp_path / "two", rules_tools=False)),
        ]
        for one, two in zip(here, there, strict=True):
            assert one.mcp_config != two.mcp_config
            assert harness.lock_entry(one) == harness.lock_entry(two)
            assert harness.lock_entry(one, repeat=2) == harness.lock_entry(two, repeat=2)
            assert harness.request_content(one) == harness.request_content(two)

    check_rows(INTERPRETERS[1:], check)


def test_a_server_that_is_not_python_keeps_its_command(tmp_path: Path) -> None:
    """Only the interpreter that starts a module (``<interpreter> -m …``) is set aside: another server's command is
    what the model is given, and a change to it is a change to the request."""
    npx = {"mcpServers": {"x": {"command": "npx", "args": ["some-server"]}}}
    uvx = {"mcpServers": {"x": {"command": "uvx", "args": ["some-server"]}}}
    assert harness.normalized_mcp(npx) == npx
    assert harness.lock_entry(_request(tmp_path, mcp_config=npx)) != harness.lock_entry(
        _request(tmp_path, mcp_config=uvx)
    )


# --------------------------------------------------------------------------------------------------
# Recording and replaying with a lock
# --------------------------------------------------------------------------------------------------


async def test_a_live_recording_locks_every_request_it_records(tmp_path: Path) -> None:
    fake = FakeBackend(_responder())
    assert (await eval_run.run_benchmark(make_config(tmp_path, live=True, live_backend=fake))).ok
    root = _root(tmp_path)
    cassettes = {f"{p.parent.name}/{p.stem}" for p in root.rglob("*.json") if p.parent != root}
    lock = _lock(tmp_path)
    assert set(lock) == cassettes and len(lock) == len(fake.calls)
    for entry in lock.values():
        assert entry["docs"] and entry["docs"][0] in IDS
        assert len(entry["content"]) == 32 and list(harness.entry_fields(entry)) == list(harness.FIELDS)
        assert "repeat" not in entry and "of" not in entry
    replay = await eval_run.run_benchmark(make_config(tmp_path, results_dir=tmp_path / "replay"))
    assert replay.ok


async def test_a_request_that_changed_under_its_key_is_a_stale_recording(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeBackend(_responder())
    live = make_config(tmp_path, ids=[TEXT_LETTER], conditions=["llm_only"], live=True)
    live.live_backend = fake
    assert (await eval_run.run_benchmark(live)).ok
    _with_a_page_header(monkeypatch)

    args = ["--split", "dev", "--ids", TEXT_LETTER, "--conditions", "llm_only", "--quiet"]
    args += ["--recorded-dir", str(tmp_path / "recorded"), "--results-dir", str(tmp_path / "replay")]
    assert await _cli([*args, "--date", "2026-10-29", "--resamples", "20"]) == 1
    err = capsys.readouterr().err
    assert "stale recording" in err and "eval_baseline" in err and TEXT_LETTER in err
    assert "differs from requests.lock.json in: prompt" in err
    assert "1 request(s) differ from" in err and "python -m evals.harness diff-requests" in err
    assert "no recorded response" not in err  # not a missing recording: the gate never leaves it out
    assert not list((tmp_path / "replay").glob("*.json"))

    # a replay-first live run never records the changed request over the old answer
    calls = len(fake.calls)
    again = make_config(tmp_path, ids=[TEXT_LETTER], conditions=["llm_only"], live=True, resume=False)
    again.live_backend = fake
    outcome = await eval_run.run_benchmark(again)
    assert not outcome.ok or outcome.runs[0].errors
    assert len(fake.calls) == calls

    # --refresh records it anew, on purpose, and locks the new request
    fresh = make_config(
        tmp_path,
        ids=[TEXT_LETTER],
        conditions=["llm_only"],
        live=True,
        refresh=True,
        resume=False,
    )
    fresh.live_backend = fake
    assert (await eval_run.run_benchmark(fresh)).ok
    assert len(fake.calls) == calls + 1
    assert await _cli([*args, "--date", "2026-10-30", "--resamples", "20"]) == 0


async def test_a_recording_the_lock_does_not_know_is_refused(tmp_path: Path) -> None:
    ids = [TEXT_LETTER]
    live = make_config(tmp_path, ids=ids, conditions=["llm_only"], live=True)
    live.live_backend = FakeBackend(_responder())
    assert (await eval_run.run_benchmark(live)).ok
    lock_path = _root(tmp_path) / harness.LOCK_FILE
    (key,) = _lock(tmp_path)
    lock_path.write_text("{}\n", encoding="utf-8")
    replay = make_config(tmp_path, ids=ids, conditions=["llm_only"], results_dir=tmp_path / "r")
    outcome = await eval_run.run_benchmark(replay)
    (error,) = outcome.runs[0].errors
    assert "not in requests.lock.json" in (error.error or "") and key in (error.error or "")

    # without a lock file (a scratch recording made before the lock existed) nothing is checked
    lock_path.unlink()
    assert (await eval_run.run_benchmark(replay)).ok


def test_diff_names_what_changed() -> None:
    def entry(**fields: str) -> dict[str, Any]:
        base = dict.fromkeys(("model", "system", "prompt", "schema", "attachments"), "0" * 8)
        base.update(fields)
        return {"purpose": "extract", "docs": ["a"], "content": "c" * 32, "fields": base}

    old = {"extract/aaa": entry(), "extract/bbb": entry(), "eval_baseline/ccc": entry()}
    new = {
        "extract/aaa": {**entry(prompt="1" * 8, system="2" * 8), "content": "d" * 32},
        "extract/ddd": entry(),
        "eval_baseline/ccc": entry(),
    }
    diff = harness.diff_locks(old, new)
    assert diff.changed == {"extract/aaa": ["prompt", "system"]}
    assert diff.missing == ["extract/bbb"] and diff.new == ["extract/ddd"]
    assert not diff.clean
    text = "\n".join(diff.lines())
    assert "1 request(s) changed under the same key" in text and "extract: prompt 1, system 1" in text
    assert harness.diff_locks(old, old).clean


async def test_diff_requests_against_a_ref(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "recorded"
    live = make_config(tmp_path, ids=[TEXT_LETTER], live=True)
    live.live_backend = FakeBackend(_responder())
    assert (await eval_run.run_benchmark(live)).ok
    committed = (_root(tmp_path) / harness.LOCK_FILE).read_text(encoding="utf-8")
    asked: list[tuple[str, str]] = []

    def lock_at(ref: str, path: Path) -> str:
        asked.append((ref, str(path)))
        return committed

    monkeypatch.setattr(harness, "_lock_at", lock_at)
    args = ["diff-requests", "some-ref", "--recorded-dir", str(root), "--split", "dev", "--ids", TEXT_LETTER]
    assert await _main(args) == 0
    assert asked and asked[0][0] == "some-ref"
    assert "no request changed" in capsys.readouterr().out
    _with_a_page_header(monkeypatch)
    assert await _main(args) == 1
    out = capsys.readouterr().out
    assert (
        "changed under the same key" in out
        and "eval_baseline: prompt 3" in out
        and "extract: prompt 1" in out
    )


def test_the_lock_check_replays_a_final_read_recorded_on_two_days(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A final read whose units were recorded on two days: the capture gives each letter its unit's day from the day
    index, so every request it makes is one the lock holds, unchanged."""
    from test_harness_final_run import SPLIT, final_split, record_two_days

    manifest = final_split(tmp_path)
    record_two_days(tmp_path, monkeypatch, manifest)
    capsys.readouterr()
    recorded = tmp_path / "recorded"
    args = [
        "lock-requests",
        "--check",
        "--recorded-dir",
        str(recorded),
        "--split",
        SPLIT,
        "--manifest",
        str(manifest),
    ]
    assert harness.main(args) == 0
    assert "no request changed" in capsys.readouterr().out
    captured = harness.capture_requests(recorded, splits=[SPLIT], manifest=manifest)
    assert captured.keys() == harness.RequestLock(_root(tmp_path) / harness.LOCK_FILE).entries.keys()


def test_a_final_read_recorded_part_of_the_way_is_checked_by_its_letters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A final read committed part of the way (a checkpoint) is no recorded split yet: the check of every recorded
    split leaves it out, so the letters still to be recorded fail nothing, and the letters recorded are checked by
    name (``--ids``). Once the read is whole, the split is recorded."""
    from evals import splits

    from test_harness_final_run import D1, D2, SPLIT, FinalResponder, _at, final_split, letters, run, stand_in

    manifest = final_split(tmp_path)
    first, second, _ = letters(manifest)
    stand_in(monkeypatch, FakeBackend(FinalResponder(manifest)))
    _at(monkeypatch, D1)
    assert run(tmp_path, manifest, "--live", "--today", D1.isoformat(), "--ids", first, second) == 0
    recorded = tmp_path / "recorded"
    assert splits.recorded(recorded, manifest=manifest) == ()
    capsys.readouterr()
    common = ["lock-requests", "--check", "--recorded-dir", str(recorded), "--manifest", str(manifest)]
    assert harness.main(common) == 0
    assert "(0 request(s))" in capsys.readouterr().out
    assert harness.main([*common, "--ids", first, second]) == 0
    out = capsys.readouterr().out
    assert "no request changed" in out and "(0 request(s))" not in out
    _at(monkeypatch, D2)
    assert run(tmp_path, manifest, "--live", "--today", D2.isoformat()) == 0
    assert splits.recorded(recorded, manifest=manifest) == (SPLIT,)


def _retired_split(tmp_path: Path) -> Path:
    """Two text letters of the dev split copied as letters of the retired holdout4 in ``tmp_path/dataset``: the same
    bytes, truth and days, new ids. The manifest's path."""
    raw = json.loads(eval_run.MANIFEST_PATH.read_text(encoding="utf-8"))
    by_id = {entry["id"]: entry for entry in raw["entries"]}
    dataset = tmp_path / "dataset"
    entries = []
    for number, source in enumerate((TEXT_LETTER, "dev-invoice_relative-A1"), 1):
        entry = dict(by_id[source])
        entry.update(id=f"holdout4-{entry['family']}-K{number}", split="holdout4", variant="K")
        target = dataset / entry["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(eval_run.DATASET_DIR / entry["file"], target)
        entries.append(entry)
    path = dataset / "manifest.json"
    head = {key: value for key, value in raw.items() if key != "entries"}
    path.write_text(json.dumps({**head, "entries": entries}), encoding="utf-8")
    return path


def test_the_lock_check_replays_a_retired_split_with_ordnung_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A retired split is recorded again in the open on its letters' own days, Ordnung alone (its baselines are not
    recorded again): the check of every recorded split replays it with Ordnung alone, so no baseline is missed, and
    every request it makes is one the lock holds."""
    from evals import splits

    from test_harness_final_run import FinalResponder, stand_in

    manifest = _retired_split(tmp_path)
    stand_in(monkeypatch, FakeBackend(FinalResponder(manifest)))
    recorded = tmp_path / "recorded"
    record = [
        "--live", "--split", "holdout4", "--allow-another-today", "--manifest", str(manifest),
        "--recorded-dir", str(recorded), "--results-dir", str(tmp_path / "results"),
        "--recorder-lock", str(tmp_path / "recording.lock"), "--quiet", "--resamples", "50",
    ]  # fmt: skip
    assert eval_run.run_cli(record) == 0
    lock = harness.RequestLock(_root(tmp_path) / harness.LOCK_FILE).entries
    assert lock and {key.split("/")[0] for key in lock} == {"extract"}  # Ordnung's reading alone
    assert splits.recorded(recorded, manifest=manifest) == ("holdout4",)
    capsys.readouterr()
    check = ["lock-requests", "--check", "--recorded-dir", str(recorded), "--manifest", str(manifest)]
    assert harness.main(check) == 0
    out = capsys.readouterr().out
    assert "no request changed" in out and f"({len(lock)} request(s))" in out
    assert harness.capture_requests(recorded, manifest=manifest).keys() == lock.keys()


async def _main(args: list[str]) -> int:
    """``python -m evals.harness`` from an async test (it runs its own event loop)."""
    return await asyncio.to_thread(harness.main, args)


async def _cli(args: list[str]) -> int:
    """``python -m evals.run`` from an async test (it runs its own event loop)."""
    return await asyncio.to_thread(eval_run.run_cli, args)


# --------------------------------------------------------------------------------------------------
# The committed lock (every recorded split)
# --------------------------------------------------------------------------------------------------


@pytest.mark.slow
def test_every_replayed_request_matches_the_committed_lock(capsys: pytest.CaptureFixture[str]) -> None:
    assert harness.main(["lock-requests", "--check"]) == 0, capsys.readouterr().out


@pytest.mark.slow
def test_a_page_layout_change_is_caught_on_every_letter_read_as_text(monkeypatch: pytest.MonkeyPatch) -> None:
    _with_a_page_header(monkeypatch)
    current = harness.capture_requests(harness.RECORDED_DIR)
    diff = harness.diff_locks(harness.RequestLock(harness.lock_path(harness.RECORDED_DIR)).entries, current)
    assert not diff.new
    # the recordings of earlier prompt versions stay beside the present ones (each split was recorded again since), and
    # no replay asks for them: at the prompt versions sent now, every locked request is still made
    sent = {_recorded_prompt_version(key) for key in current}
    assert [key for key in diff.missing if _recorded_prompt_version(key) in sent] == []
    by_purpose: dict[str, int] = {}
    for key in diff.changed:
        by_purpose[key.split("/")[0]] = by_purpose.get(key.split("/")[0], 0) + 1
    assert by_purpose == harness_expected_drift()
    assert all(fields == ["prompt"] for fields in diff.changed.values())


def _recorded_prompt_version(key: str) -> str:
    """The prompt version (and condition, a baseline's) the recording of a locked request was made at."""
    recording = harness.lock_path(harness.RECORDED_DIR).parent / f"{key}.json"
    return str(json.loads(recording.read_text(encoding="utf-8"))["request"]["prompt_version"])


def harness_expected_drift() -> dict[str, int]:
    """Every extraction (photos too: the transcript is laid out as pages): the 638 letters' and the three re-asks. And
    every baseline but the photos', on the splits recorded in every condition: three each for the 112 text letters of
    dev, test and dev2 and the 132 of holdout5 and newkinds2."""
    return {"extract": 638 + 3, "eval_baseline": 3 * (112 + 132)}
