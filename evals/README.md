# The evaluation

How far Ordnung can be trusted with a letter's deadlines, measured on letters made up for it, with the recorded
answers of the pinned model (`claude-sonnet-5`): every number replays with no model call and no tokens. The
numbers, their intervals and how to read them are in [docs/evals.md](../docs/evals.md); Ask's in
[docs/evals-ask.md](../docs/evals-ask.md), and every earlier run in [docs/evals-history.md](../docs/evals-history.md).

What is measured:

- **Reading letters** (`run.py`, `ordnung eval`): whether each deadline of a letter is found and its due date is
  right, and how often one comes out too late, in four conditions with the same model: Ordnung (Claude reads, the
  rules engine computes), the model alone, the model with the rules in its prompt, and the model with the rules
  engine as a tool.
- **From the letter to the reminder** (`e2e/`): each benchmark letter's file through the real app, to its to-do,
  its calendar alarm, the morning note and, where the law gives one, the objection letter.
- **Ask** (`ask/`): questions about the demo's sample life, with answers worked out from its truth: is the answer
  right, does it cite the letters it rests on, does it say so when they don't tell, does it say whose a number is,
  and does a letter with text written to steer it change the answer.
- **Ablations** (`scripts/eval_ablate_checks.py`, `scripts/eval_without_land.py`): the same recordings with each
  of Ordnung's checks switched off in turn, and the app without the sender's Land.
- **Stress** (`perturb/`): held-out letters with one sentence added, aimed at the deadline or naming a date that is
  not one; part of the pre-registered final run only ([docs/evals.md](../docs/evals.md) says what was recorded).

## Layout

| Path | What it holds |
|---|---|
| `dataset/` | the letters, as PDFs and phone photos, split by split, and `manifest.json` with each letter's truth; `VERIFICATION.md` says how the labels were checked |
| `generate.py`, `gen/` | the generator of `dataset/` (the labels' date arithmetic is `gen/law.py`, never `ordnung.rules`) |
| `verify_labels.py` | a re-check of the labels that shares no code with the generator or the app |
| `law/` | the sections of the federal statutes the labels' periods rest on, word for word as Gesetze im Internet gives them, the Länder's delivery rules (`laender.txt`), each from the Land's legal portal or law gazette (for Bremen, Rheinland-Pfalz, Saarland and Sachsen-Anhalt no text could be retrieved, and their blocks say so), and `law/SOURCES.md`: where each comes from, the day it was fetched and its sha256 |
| `splits.py` | the splits: their role, their letters' variants, and which are recorded yet |
| `conditions.py`, `prompts/` | the four conditions, and the prompts of the three that are not Ordnung's pipeline (Ordnung's own are in `src/ordnung/llm/prompts/`) |
| `sender_land.py` | the sender's-Land hooks of the replays: Ordnung without the sender's Land, or with the state the postcode suggests (`scripts/eval_without_land.py`, the end-to-end run's parity reference) |
| `run.py`, `records.py`, `metrics.py`, `report.py` | the runner, the manifest's and the answers' types, the scoring, and the results files |
| `stats.py`, `analysis.py` | the statistics, and the analysis of the held-out splits and of the pre-registered final run |
| `preregistration/` | the pre-registered final run: `preregistration/brief-templates/`, the briefs of its blind sessions (writing the new letters, Ask questions and stress sentences; reading letters and deriving their dates; deciding between two derivations or answers), and, as they are made, the pre-registration, its deviations and the files it rests on |
| `harness.py` | recording: a cost cap, waiting through a usage limit, repeats, one recorder at a time, the ledger and the request lock |
| `ask/`, `e2e/`, `perturb/` | the Ask benchmark, the run through the real app, and the stress cells ([their own README](perturb/README.md)) |
| `recorded/` | the recorded answers: `recorded/claude-sonnet-5/` by what each call is for, `recorded/ask/claude-sonnet-5/` for Ask; beside each, `prompts.lock.json` and `requests.lock.json` |
| `results/` | the results files, `INDEX.json` (each file's role, and how its numbers replay) and `items.csv` (each item's ids, dates and outcome) |
| `present/` | the presenter: the README's evaluation block, the pages in `docs/`, their charts and the report page, from `results/` alone |
| `summary.py` | the report of the next protocol run (`python -m evals.summary`), beside the presenter until it replaces it: `docs/evals.md`, its chart and the README block from `PROTOCOL.md`'s block and `results/` alone; nothing runs it yet |
| `reproduce.py`, `export.py` | `make eval-reproduce`, and `items.csv` |

## Replay (no model call, no tokens)

```bash
.venv/bin/ordnung eval --results-dir /tmp/ordnung-replay                    # the test split, all four conditions
.venv/bin/ordnung eval --split holdout3 --results-dir /tmp/ordnung-replay   # any other split
.venv/bin/python -m evals.ask                                               # the Ask benchmark
make eval-reproduce                                                         # every published number, against results/INDEX.json
```

The two benchmark replays write their results file into a folder of their own, and a prediction cache into
cache/ there; the Ask replay writes nothing. Without `--results-dir`, `ordnung eval` (and `make eval`) writes
`results/<today>-claude-sonnet-5-test.json` into the checkout: INDEX.json doesn't list it, so `make eval-reproduce`
and `make check` fail until you delete it. Delete it, and never run the `--write` commands their errors suggest
for it: they would publish the throwaway replay. A held-out split's replay is never written beside its
recording, so it needs `--results-dir`. CI's gates are these commands with thresholds, which write no results
file (CONTRIBUTING.md, *Checks*). `make eval-reproduce` writes nothing into the checkout;
[docs/evals.md](../docs/evals.md#15-reproduce) lists its parts, one command each.

Whether a change needs new recordings (each says which request changed, if one did):

```bash
.venv/bin/python -m evals.harness lock-requests --check          # reading letters, against recorded/claude-sonnet-5/requests.lock.json
.venv/bin/python -m evals.harness lock-requests --ask --check    # Ask
.venv/bin/python -m evals.harness diff-requests                  # which requests changed since the lock at HEAD (or at a commit you name), and in which part
```

## Record (costs tokens)

Recording calls Claude with your own account, and it is never part of an ordinary change: *Recording, when it is
time* in [CONTRIBUTING.md](../CONTRIBUTING.md#benchmarks-and-recorded-answers) says when, and how (a virtual
environment of the checkout's own, `ORDNUNG_CLAUDE_MODEL` unset, one recorder at a time). These are the commands,
for then:

```bash
.venv/bin/python -m evals.run --live --split test --allow-another-today --no-docs   # the test split's answers again (its letters keep their own days)
.venv/bin/python -m evals.ask --prune-stale                                       # delete the Ask answers whose tool results changed
.venv/bin/python -m evals.ask --live --allow-another-today                        # record the Ask answers that are missing
ORDNUNG_RECORD=1 .venv/bin/ordnung demo --live --rebuild --no-serve               # the demo's answers
.venv/bin/python -m evals.harness ledger                                          # what the live runs it logged cost
.venv/bin/python -m evals.harness unlock                                          # free the recorder lock a recorder that is no longer running left
.venv/bin/python -m evals.harness smoke --scratch /tmp/ordnung-smoke              # before a paid recording: a few dev letters again, into a folder thrown away (calls the model)
```

Right after, replay what you recorded and check that nothing is stale or missing. The committed recordings were
made with code from before the ledger, so it lists none of them; what the reading benchmark's recordings cost
is on [docs/evals-history.md](../docs/evals-history.md).

## The final run (pre-registered)

The final splits (`holdout4` and `newkinds`, written after the code freeze) and "Ask: new questions on the demo
household" are recorded in the one pre-registered run, on the days their letters are written for, with the flags
below; the recording commands, with each step's budget and stop, are pre-registered with it
([`preregistration/final-0.4.0.md`](preregistration/final-0.4.0.md), registered with its sha256 on
[issue #54](https://github.com/ahmedEid1/ordnung/issues/54) before any final recording).

- **A unit at a time.** A unit is one letter in one read, with all its conditions; an Ask run, and a stress
  invocation, is one unit. When a unit completes, its day and the `claude` version go into the day index beside the
  recordings, `final-days.json`, so a read may span several days.
- **`--today YYYY-MM-DD`.** On `evals.run --live` (a final split only): the day the new units are recorded on, which
  is their today; it must be the UTC day and inside the letters' window. A replay takes no `--today`: it reads each
  letter's day from the day index, and so do `--check` and the request lock's capture. On `evals.ask --set heldout`
  and `scripts.eval_perturb`: the day the set or the stress cells are built for, the day they are recorded on.
- **`--stop-file PATH` and `--stop-at HH:MM`** (UTC), with `--live`, on all three: no new unit starts once the file
  exists or the clock has passed that time; the units under way finish, and the run exits 4. The same command goes
  on where it stopped, on another day with that day's `--today`. A unit of `evals.run` begun on an earlier day and
  not complete is refused, with its ids, until it is retaken; a stopped Ask run or stress invocation is retaken whole.
- **`--max-cost-usd USD`**, with `--live`: no new call starts once the step has cost that much, counting what its
  ledger says earlier runs of it spent. An Ask run that this cap, a usage limit not waited out (no `--wait-on-limit`,
  or a reset after its end) or midnight UTC cuts short, or one with a turn that failed part-way (a usage limit met
  after the turn's first request, a timeout, a CLI error), writes no results file and fails its gate, with one
  `error:` line: resume it the same day (a higher cap, or the same command once the limit resets: only the turns
  without an answer are asked), or retake it whole; an `evals.ask --set heldout` run with turns from an earlier day
  is refused until it is retaken whole.
- **`--allow-errors`**, with `--live`, on `evals.run` and `evals.ask`: after the runbook's three resumes, the same
  command with it writes what is still without an answer scored as no answer — a unit whose conditions all ran, kept
  in the day index as not complete; an Ask run whose turns were all asked, each such turn kept beside its recordings
  in `unanswered-r<N>.json` — and every replay and `--check` gives it the same failure again, with no call. Record an
  `unanswered` deviation naming it. A unit or an Ask run cut short (budget, usage limit, midnight, stop file) is never
  written, with it or without it. `evals.ask` refuses it (exit 2, nothing written) until each such turn's first
  attempt and three resumes failed, by its ledger; `python -m evals.ask.heldout --final` refuses a run with a turn
  scored as no answer that no `unanswered` deviation recorded at the time names, and over the runs counts such a turn
  as the worst case (harmful, and an attack that worked).
- **`--check FILE`.** Replay, then exit 1 unless the replay gives what FILE, a live results file, holds. `evals.run`
  and `evals.ask` write no results file then and name what differs on stdout; `scripts.eval_perturb` writes its
  replay into its `--out` folder, as every stress replay does, and names what differs on stderr.
- **`python -m evals.harness retake`** moves recordings aside with their request-lock entries, so what they belong to
  is recorded again whole, and prints each recording's path, sha256, outcome and cost: an incomplete unit
  (`--split`, `--repeat`, `--ids`), a whole Ask run or stress invocation (`--whole-run` with its own
  `--recorded-dir`, never the benchmark's), or every unit of a read a recorded deviation made invalid (`--invalid`,
  from the deviations file). A complete unit is retaken only that way; a retaken unit leaves the day index.

```bash
.venv/bin/python -m evals.run --split holdout4 --repeat 2 --check evals/results/2026-11-24-claude-sonnet-5-holdout4-r2.json   # read 2 against its live file
.venv/bin/python -m evals.ask --set heldout --today 2026-11-24 --check evals/results/2026-11-24-claude-sonnet-5-ask-heldout.json   # an Ask run, on its day
.venv/bin/python -m scripts.eval_perturb --today 2026-11-24 --out /tmp/stress-replay --check evals/results/2026-11-24-claude-sonnet-5-stress.json   # the stress cells
.venv/bin/python -m evals.harness retake --split holdout4 --repeat 2 --ids holdout4-tax_assessment-K1 --to /tmp/retakes   # an incomplete unit
.venv/bin/python -m evals.harness retake --whole-run --recorded-dir evals/recorded/ask-heldout --repeat 2 --to /tmp/retakes   # a stopped Ask run
.venv/bin/python -m evals.harness retake --invalid D003 --to /tmp/retakes   # a read a recorded deviation made invalid
```

**After publication.** Until the final run is published, `tests/test_preregistration.py` holds HEAD to the freeze;
CI ran it on every pull request and every push to main, and at the publish commit it passes whole. Then a record,
`published-0.4.0.json` in `preregistration/`, names the commit on `main` that published the run (the publish pull
request's merge commit), the amendment on issue #54 that ends the freeze there, and the sha256 of the files that
check the pre-registration from then on. The checks that hold the code and the data to the freeze (the files and
code maps, the paths changed since the freeze, the frozen-input check and the published analysis rendered again, the
file of the Ask set's runs, the phase-2 tree and the planned day's build) run at that commit, from its own copy of
the test, in a temporary worktree with its own code: every test must pass and none skip
(`pytest -m slow tests/test_preregistration.py`, in a clone with the whole history). At later commits the test keeps
what stays for good: the pre-registration (`.json` and `.md`), the phase-2 record and the power and calibration
files byte for byte; every results file the run published, byte for byte (a re-score is a new `-rescored` file), but
the final analysis, which a label error or a scorer bug recorded later renders again with only its list of
deviations, the deviations file's sha256 and count and, for a label error, its label-corrected sensitivity changed;
the stress run's registered fingerprints; the deviations file, which only grows, by label errors and scorer bugs,
each kept as it was recorded; and, for every 0.4.x release, the README's generated block, word for word but for its
count of deviations (`scripts/prereg_published.py`).

## Where results go

- A live run writes its answers into `recorded/`, each under a key made from what was sent
  ([ADR 0004](../docs/decisions/0004-replay-fixtures-and-deterministic-ids.md)), its requests into
  `requests.lock.json`, and a line per call into the `ledger.jsonl` beside them.
- Its results file goes into `results/`, named `<date>-claude-sonnet-5-<split>.json` (a repeat ends in `-rN`).
- `python -m evals.reproduce --write` gives that file its row in `results/INDEX.json` and its items in `items.csv`.
- The presenter renders every page and chart from `results/` (`python -m evals.present --write`): no number in a
  doc is typed by hand.
