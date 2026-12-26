# Protocol of the held-out run

What this version's evaluation measures and how, fixed before its first model call. The report
([docs/evals.md](../docs/evals.md)) is generated from the block at the end of this page and the results files alone,
and is published whatever it says.

## The question

Given one letter to a private person in Germany, how often does each way of using the same model get the letter's
dates exactly right, and how often is one late or missed?

- **Ordnung**: the app's whole path. The model reads the letter (a photo is first written out as text) and is asked once
  more when code finds the reading incomplete; the rules engine computes the dates, and code adds the deadlines the law
  sets.
- **LLM only**: the model reads the letter and gives the dates.
- **LLM + rules text**: the same, with the engine's rules condensed into its prompt
  ([rules_text.md](prompts/rules_text.md), version 11). It is meant to hold every rule that decides a date. Tests tie it
  to the engine's statutes, Länder, holidays and examples, not to every rule, and one exception is known to be missing:
  an authority may exclude the move of a deadline off a weekend (§ 31 Abs. 3 S. 2 VwVfG).
- **LLM + rules tool**: the same as LLM only, with the engine's calculator as tools it can call: a deadline from what the
  letter says, public holidays, working days, an IBAN check. There is no tool for a contract's terms or for the
  deadlines the law adds.

All four use the model named in the block, through the Claude CLI, and are told the day and one Land: the sender's where
an authority's or court's letterhead names one, else the reader's (North Rhine-Westphalia where the letter gives
neither). Ordnung's rules engine gets both Länder. They differ on no letter of `holdout5` and on five entries of
`newkinds2`, where the other three are not told the reader's.

## The letters

- **Primary: `holdout5`.** 126 entries: 104 letters, 22 of them a second time as a phone photo; 24 entries are
  adversarial (planted instructions, hidden text, scams, conflicting or missing dates). 123 scored dates, 122 of them
  counted (one letter is set aside, below); 22 are a photo's repeat of its letter's. The kinds of letter are those of the
  older splits: tax, municipal and social decisions, fines, invoices, reminders, contracts, price increases,
  appointments, business-day periods, year ends, letters in English. 16 entries hold no scored date: the contracts, the
  price increases, five scams and three letters whose date is missing. So the rates say nothing about contract dates.
- **Secondary: `newkinds2`.** 32 entries: 28 letters, 4 of them also as a photo, 29 scored dates: operating-cost
  statements, rent increases, terminations of a job and of a flat, payment and enforcement orders, withdrawals (these
  hold no scored date). Reported apart, never pooled with the primary split, and not tested against the baselines.

The letters are synthetic. They were written on 19 and 20 December 2026, a few lines reworded until 22 December, by
agents of the same model family that reads them, each in a folder of its own that held the letter generator with the
older splits' letters, the statutes and the labelling conventions, and no code of the app, no prompt and no result.
Other agents derived every date a second time from the letters, the statutes and the conventions, without the labels.
They and the labels disagreed on 36 of 176 points; a third agent ruled on each, and a label or a letter changed where
the ruling said so. The two `facts.json` files hold the derivations after the rulings: on 36 of their 171 points a
ruling stands behind the fact, and on 18 of these it is not what the blind reader wrote, so the check is not independent
there. CI recomputes every date from them. No lawyer reviewed them.

What was less than blind ([VERIFICATION.md](dataset/VERIFICATION.md), last section, has more):

- **The code was not frozen when the letters were written.** On 22 December six more commits changed the rules engine
  and the code that reads a letter's own words, and the rules text went from version 7 to 11 with them. So these letters
  are held out in a weaker sense than letters written after the freeze would be. The changes came from the older splits
  and from other letters written to find faults, and were made in checkouts that did not hold the new letters. The
  agents that made them were told not to open the new letters, which lay on the same machine. The session that
  coordinated both had read excerpts of the new letters and the disputes about their labels. Ordnung's own prompts for
  reading a letter have not changed since before the new letters were written.
- The writers' tool showed them the subject lines of the project's task list, which name the app and some kinds of
  letter it had been worked on for. Their folders named the app too: in the letter generator, in a short description of
  the four conditions, and in the older splits' verification notes, which say for a few letters what Ordnung answers.
- **One letter is set aside: `holdout5-tax_assessment-Q1`**, a tax assessment posted to an address abroad. The
  coordinating session had been shown that the split holds such a letter before it briefed the agents that looked for
  faults, and its brief named letters sent abroad. They found that the app never applied the one-month rule the engine
  has had for them, and that was changed. The letter is read like the others but counted in no number, and its results
  are reported apart. **Leaving it out favours Ordnung and the rules text.** For a reader whose profile names a German
  Land, as every reader here has, both keep the domestic, earlier day: they are expected to answer 28 January 2027 where
  the label says 22 February 2027. Ordnung is also meant to name the later day and will not on this letter: the code
  that reads the address block does not know the salutation "Sehr geehrter". That was found while this page was checked,
  changes no date in these splits, and is left as it is until the last read.
- No model was given a new letter for any condition before this page was committed. The runner was tried out on
  `holdout5` with a stand-in for the model that made its answers from the labels; no code changed after it.

Ordnung was tuned on every older split (`dev`, `dev2`, `test`, `holdout` to `holdout4`, `newkinds`). A number on those
says nothing about letters it has not seen, and none is given as a result; the changelog names some to show what a
change did.

## The run

- Each letter is read three times in all four conditions. A read of a letter with its four conditions is a unit,
  recorded on one day, which is the letter's today: the Claude CLI tells the model the computer's date, so the two
  must agree.
- The window is the one in the block: the labels hold for a letter read on any of its days, and nothing is recorded
  after its last one. If a read of either split is not whole by then, the run is incomplete: this page then says which
  reads exist and why the others do not, their results files are published, and no verdict is given.
- One recorder, one container, one version of the Claude CLI, run from a copy that can't update itself.
  `ORDNUNG_CLAUDE_MODEL` is not set.
- From the commit that adds this page to the last read, nothing under `src/`, `evals/prompts/`, `evals/dataset/` or in
  `evals/*.py` changes. A condition's fingerprint in the block is made of its prompts, the code, and the versions of
  Python (3.13) and of five packages, so another environment gives another one; the manifest's sha256 stands for the
  letters and their labels. The report lists a read whose fingerprint, manifest or CLI version differs, whose day is
  outside the window or whose tree had uncommitted changes, and the letters a condition gave no answer for.

Read N of a split, for N from 1 to 3 (and the same command again after a stop, with that day's `--today`). The order is
read 1 of `holdout5`, read 1 of `newkinds2`, then reads 2 and 3 the same way:

```bash
python -m evals.run --live --split holdout5 --repeat N --today <the UTC day> --date <the read's first day> --concurrency 3 --timeout 300 --wait-on-limit 8 --max-cost-usd <cap> --stop-file <file> --stop-at 23:00 --results-dir evals/results/pending
```

Then each read is replayed against its results file, which also checks each of its requests against the request lock;
the second command does that for read 1 of every recorded split:

```bash
python -m evals.run --split holdout5 --repeat N --check evals/results/pending/<file>
python -m evals.harness lock-requests --check
```

When all six reads are whole, their files move from `evals/results/pending/` to `evals/results/`, and
`python -m evals.summary --write` writes the report.

**Failures.**

- When a call gives no answer in the form asked for, it is made once more, and when a field of an answer doesn't fit, the
  model is told what is wrong and answers once more: both in every condition alike. If the second try answers, the
  letter's cost and time count both. If it fails too, it is an empty answer: every date of the letter is missed in that
  condition. Such a call counts $0 in the letter's cost (the ledger keeps what it cost) and its waiting time, so the
  replay of that read names a difference in the time; nothing else may differ.
- A call that fails for another reason (no answer in 300 seconds, a server error, the network, a usage limit, the $1 cap
  on a call with tools, a stopped container) is not an answer. After a timeout or a server error it is tried twice more
  at once; those tries count in no letter's cost or time. The unit is then resumed the same day, or retaken whole on a
  later day of the window (`evals.harness retake`), its other answers set aside with it.
- A condition that still has no answer after three retakes of the unit is kept as failed (`--allow-errors`), scored as an
  empty answer and named in the report; the unit's other conditions keep their answers.
- No unit is retaken for what it answered. The ledger (`evals/recorded/claude-sonnet-5/ledger.jsonl`) keeps every call,
  a retaken unit's too, and each retake is listed at the end of this page.

## What is measured

- **Primary: exact dates.** The share of the scored dates that an answer gives exactly as labelled, over every read: on
  `holdout5` 70 deadlines, 35 payments, 12 appointments and 5 other tasks, on `newkinds2` 28 deadlines and a payment. An
  early date is wrong, a late one is wrong, a missing one is wrong. An answer's items are matched one to one to the
  labels by kind, date, amount and words. What a label calls optional is not scored, and a date an answer gives beyond
  the labelled ones is not counted against it.
- **Late or missed**, without a test: the share with a date after the label's, or not found at all. A date that is found
  but left open is *declined*: wrong in the primary measure, but not counted here.
- Beside them, without a test: early dates, dates declined, results by family, photo and text, the adversarial checks,
  cost and time per letter, and the dates that change between reads.

On 26 of the 123 dates the law or the letter leaves room for another reading, which would give another date; the
manifest lists it. The label takes one reading, and the other counts as wrong. The labels' readings are those of the
app's rules, which the rules text is told and the model alone is not always, so this can favour Ordnung and the rules
text.

The exact-date rate (in all, on photos, on text) and the late-or-missed rate have a 95 % interval from a bootstrap over
the letters with a scored date (a letter and its photo are one cluster, 88 on `holdout5`; 10,000 resamples, fixed seed).
When every resample gives the same value, as for a condition that is right everywhere, it is the Clopper–Pearson interval
over the clusters instead, and Bonett–Price for a difference. The results by family and the adversarial checks are counts
without an interval.

**The comparison.** On `holdout5` only, Ordnung's exact-date rate minus each baseline's: the paired difference with its
95 % interval, and a two-sided sign-flip test over the same clusters, Holm-corrected over the three baselines.

- Ordnung is **ahead** of a baseline when the corrected p is below 0.05 and the interval lies above 0.
- It is **behind** when the corrected p is below 0.05 and the interval lies below 0.
- Otherwise there is **no clear difference**, whichever is higher.

## What it cannot show

The letters are clean and synthetic, and written by the same family of model that reads them. The model is one version,
read within eight days. Where a letterhead names the sender's Land, every condition is told it; the app learns it only
once the person confirms it. On the older splits several conditions are right on almost every date, so a small
difference may well end as "no clear difference".

## Earlier results

0.4.0's pre-registered run, on other letters and other code, stays as published at commit
[`46af6ec8`](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/docs/evals.md): there
Ordnung had 92.9 % of the dates exactly right, the model alone 87.8 %, the model with the rules text 97.9 % and the model
with the engine as a tool 98.8 %. Ordnung was behind the last; the differences to the other two were not confirmed by its
test.

## Changes after recording

A change to this page after the first read is listed here with its date and reason, as is every retake; the block does
not change.

- **23 December 2026, no retake.** All six reads are whole, each recorded on that day, and every call answered. The
  container restarted at about 02:41 UTC, during read 2 of `holdout5`, after 26 of its 504 calls. The calls under way
  gave no answer; the read was resumed a few minutes later, as the rule on failures says.
- **23 December 2026, where to replay.** The reads, their results files and the code they were made with are together at
  commit [`4bd35942`](https://github.com/ahmedEid1/ordnung/tree/4bd35942f09d49a86c04176a1f5fc66594374072), and the report's
  commands name it. They had named each read's own commit, which was made while the read ran and does not hold all of it.
- **23 December 2026, code written meanwhile.** Fixes to the app were written on a branch of their own from the commit
  that adds this page, and are in no read. The agents that wrote and checked them were told not to open the new
  letters; one's search printed a few lines of the program that writes `newkinds2`, one with a letter's notice period.
  None of its findings rests on them. Merged after the last read, they change no date in a replay of the six reads: only
  the letter set aside reads otherwise, where Ordnung now names the later day beside the earlier one it keeps.
- **23 December 2026, the letters are unseen no more.** After the run was published, the causes of Ordnung's misses in
  both splits were fixed in the app, with these letters and answers open. The published numbers stay as they were read.
  A replay with later code dates more of these letters right (CI gates it, so that nothing is lost again), which says
  nothing about letters the code has not seen: that needs new letters, written after a new freeze, and a new run. Before
  one, [rules_text.md](prompts/rules_text.md) has to be told what these fixes added, listed in
  [docs/deadline-rules.md](../docs/deadline-rules.md): it is still at the version the run was read with, because
  its recorded answers belong to it.

```protocol
primary: holdout5
secondary: newkinds2
reads: 3
model: claude-sonnet-5
claude: 2.1.355 (Claude Code)
window: 2026-12-23 2026-12-30
set_aside: holdout5-tax_assessment-Q1
manifest_sha256: 94080265333bdafdf411e6fc0a9035e12bdf9ff0e918a580289a3789fa839480
fingerprint ordnung: 8fee20f454ecb78d
fingerprint llm_only: c2947e6cf2b81985
fingerprint llm_rules_text: f6c036e825dadf16
fingerprint llm_rules_tool: 04a99bf6598ec53f
```
