# The evaluation

How far Ordnung can be trusted with a letter's deadlines, measured on letters made up for it, with the recorded
answers of the pinned model (`claude-sonnet-5`): every number replays with no model call and no tokens. The report
is [docs/evals.md](../docs/evals.md), which `python -m evals.summary` writes from the protocol and the results files
alone. This version's held-out run followed a protocol, `PROTOCOL.md` in this folder, committed before its first
recording.

0.4.0's pre-registered final run, with its pre-registration, its report, its results files, the Ask benchmark, the
stress cells and the replays built on those files (the checks switched off in turn, the app without the sender's
Land), is kept unchanged at commit
[`46af6ec8`](https://github.com/ahmedEid1/ordnung/tree/46af6ec8b5684d811309e6f595baa23e667b349b/evals). The splits
it and the earlier runs held out (`holdout` to `holdout4`, and `newkinds`) are development material now: the code
was tuned on them, so a number on them says nothing about letters it has not seen. They are *retired* (`splits.py`):
recorded again in the open on their letters' own days, as `dev` and `test` are, with Ordnung alone; their baselines
are neither recorded again nor replayed.

`holdout5` and `newkinds2`, this version's held-out pair, were unseen when they were read and are not any more: the
causes of Ordnung's misses on them have been fixed since. The published result was read before that and stands; CI's
replay of the six reads with today's code guards the fixes and is no result. A new number needs new letters.

What is measured:

- **Reading letters** (`run.py`, `ordnung eval`): whether each deadline of a letter is found and its due date is
  right, and how often one comes out too late, in four conditions with the same model: Ordnung (Claude reads, the
  rules engine computes), the model alone, the model with the rules in its prompt, and the model with the rules
  engine as a tool.
- **From the letter to the reminder** (`e2e/`): each benchmark letter's file through the real app, to its to-do,
  its calendar alarm, the morning note and, where the law gives one, the objection letter.

## Layout

| Path | What it holds |
|---|---|
| `dataset/` | the letters, as PDFs and phone photos, split by split, and `manifest.json` with each letter's truth; `VERIFICATION.md` says how the labels were checked |
| `generate.py`, `gen/` | the generator of `dataset/` (the labels' date arithmetic is `gen/law.py`, never `ordnung.rules`) |
| `verify_labels.py` | a re-check of the labels that shares no code with the generator or the app |
| `law/` | the sections of the federal statutes the labels' periods rest on, word for word as Gesetze im Internet gives them, the Länder's delivery rules (`laender.txt`), each from the Land's legal portal or law gazette (for Bremen, Rheinland-Pfalz, Saarland and Sachsen-Anhalt no text could be retrieved, and their blocks say so), and `law/SOURCES.md`: where each comes from, the day it was fetched and its sha256 |
| `splits.py` | the splits: their role (and so the conditions each keeps), their letters' variants, and which are recorded yet (those the request lock names a letter of; a final split once its first read is whole) |
| `conditions.py`, `prompts/` | the four conditions, and the prompts of the three that are not Ordnung's pipeline (Ordnung's own are in `src/ordnung/llm/prompts/`) |
| `sender_land.py` | the replay of Ordnung without the sender's Land, as the app runs until the person sets it: the end-to-end run's parity reference |
| `run.py`, `records.py`, `metrics.py`, `report.py` | the runner, the manifest's and the answers' types, the scoring, and the results files (with `--check`'s comparison of a replay and a results file) |
| `stats.py`, `summary.py` | the statistics, and the report: `docs/evals.md`, its chart and the README block, from the protocol's block and `results/` alone |
| `harness.py` | recording: a cost cap, waiting through a usage limit, repeats, one recorder at a time, the ledger and the request lock |
| `e2e/` | the run through the real app |
| `recorded/` | the recorded answers, in `recorded/claude-sonnet-5/` by what each call is for; beside them `prompts.lock.json` and `requests.lock.json` |
| `results` | the results files of live runs, the report's input (the folder is made by the first run that writes one) |

## Replay (no model call, no tokens)

```bash
.venv/bin/ordnung eval --results-dir /tmp/ordnung-replay                    # the test split, all four conditions
.venv/bin/ordnung eval --split holdout3 --results-dir /tmp/ordnung-replay   # any other split (a retired one: Ordnung alone)
.venv/bin/python -m evals.summary --check                                   # the report and the README block, against the protocol and the results files
```

The two benchmark replays write their results file into a folder of their own, and a prediction cache into
cache/ there. Without `--results-dir`, `ordnung eval` (and `make eval`) writes
`results/<today>-claude-sonnet-5-test.json` into the checkout: a throwaway replay, to delete and never to commit. A
final split's replay is never written beside its recording, so it needs `--results-dir`. CI's gates are these
commands with thresholds, which write no results file (CONTRIBUTING.md, *Checks*).

Whether a change needs new recordings (each says which request changed, if one did):

```bash
.venv/bin/python -m evals.harness lock-requests --check          # every recorded split, against recorded/claude-sonnet-5/requests.lock.json
.venv/bin/python -m evals.harness diff-requests                  # which requests changed since the lock at HEAD (or at a commit you name), and in which part
```

## Record (costs tokens)

Recording calls Claude with your own account, and it is never part of an ordinary change: *Recording, when it is
time* in [CONTRIBUTING.md](../CONTRIBUTING.md#benchmarks-and-recorded-answers) says when, and how (a virtual
environment of the checkout's own, `ORDNUNG_CLAUDE_MODEL` unset, one recorder at a time). A held-out run is recorded
only as its protocol says. These are the commands, for then:

```bash
.venv/bin/python -m evals.run --live --split test --allow-another-today   # the test split's answers again (its letters keep their own days)
.venv/bin/python -m evals.run --live --split dev --allow-another-today    # the dev split's
.venv/bin/python -m evals.run --live --split holdout3 --conditions ordnung --allow-another-today --results-dir /tmp/ordnung-retired   # a retired split's, Ordnung alone (its results file outside the checkout)
CLAUDE_CODE_DISABLE_CURRENT_DATE=1 ORDNUNG_RECORD=1 .venv/bin/ordnung demo --live --rebuild --no-serve   # the demo's answers, without the computer's date beside the demo's own
.venv/bin/python -m evals.harness ledger                                  # what the live runs it logged cost
.venv/bin/python -m evals.harness unlock                                  # free the recorder lock a recorder that is no longer running left
.venv/bin/python -m evals.harness smoke --scratch /tmp/ordnung-smoke      # before a paid recording: a few dev letters again, into a folder thrown away (calls the model)
```

Right after, replay what you recorded and check that nothing is stale or missing.

The controls of a recorded read, which the protocol's commands use:

- **`--repeat N`**: the Nth read of the same letters, recorded and replayed under keys of its own; its results file
  ends in `-rN`. `--ids` takes only the letters named, and `--recorded-dir` another folder of recordings.
- **A unit at a time.** A unit is one letter in one read, with all its conditions. On a final split, when a unit
  completes, its day and the `claude` version go into the day index beside the recordings, `final-days.json`, so a
  read may span several days.
- **`--today YYYY-MM-DD`.** On `evals.run --live` (a final split only): the day the new units are recorded on, which
  is their today; it must be the UTC day and inside the letters' window. A replay takes no `--today`: it reads each
  letter's day from the day index, and so do `--check` and the request lock's capture.
- **`--stop-file PATH` and `--stop-at HH:MM`** (UTC), with `--live`: no new unit starts once the file exists or the
  clock has passed that time; the units under way finish, and the run exits 4. The same command goes on where it
  stopped, on another day with that day's `--today`. A unit begun on an earlier day and not complete is refused,
  with its ids, until it is retaken.
- **`--max-cost-usd USD`**, with `--live`: no new call starts once the step has cost that much, counting what its
  ledger says earlier runs of it spent.
- **`--allow-errors`**, with `--live`: writes what is still without an answer scored as no answer (a unit whose
  conditions all ran, kept in the day index as not complete), and every replay and `--check` gives it the same
  failure again, with no call. A unit cut short (budget, usage limit, midnight, stop file) is never written, with it
  or without it.
- **`--check FILE`.** Replay, then exit 1 unless the replay gives what FILE, a live results file, holds: it writes
  no results file and names what differs on stdout.
- **`python -m evals.harness retake`** moves an incomplete unit's recordings aside with their request-lock entries
  (`--split`, `--repeat`, `--ids`), so it is recorded again whole, and prints each recording's path, sha256, outcome
  and cost; a retaken unit leaves the day index. With `--whole-read` instead of `--ids` it sets aside every unit of a
  final split's read, complete ones too, for a read that has to be recorded again whole inside its window (its
  results file is set aside by hand).

```bash
.venv/bin/python -m evals.run --split holdout5 --repeat 2 --check evals/results/<date>-claude-sonnet-5-holdout5-r2.json   # a read against its live file
.venv/bin/python -m evals.harness retake --split holdout5 --repeat 2 --ids <letter-id> --to /tmp/retakes                      # an incomplete unit
.venv/bin/python -m evals.harness retake --split holdout5 --repeat 2 --whole-read --to /tmp/retakes                           # a whole read, to record it again
```

## Where results go

- A live run writes its answers into `recorded/`, each under a key made from what was sent
  ([ADR 0004](../docs/decisions/0004-replay-fixtures-and-deterministic-ids.md)), its requests into
  `requests.lock.json`, and a line per call into the `ledger.jsonl` beside them.
- Its results file goes into the `results` folder here, named `<date>-claude-sonnet-5-<split>.json` (a repeat ends
  in `-rN`).
- `python -m evals.summary --write` renders the report from the protocol and the results files of the splits it
  names: no number in a doc is typed by hand.
