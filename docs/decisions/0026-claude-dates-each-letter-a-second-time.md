# ADR 0026 — Claude dates each letter a second time

**Status:** accepted · **Date:** 2026-12-25

## Context
In the [benchmark](../evals.md) Claude with Ordnung's rules engine as a tool got more dates right than Ordnung
itself. Ordnung has Claude describe a date and counts it in code, and the code only knows the wordings it was taught:
a letter that contradicts itself, a weekday that isn't the date's, a service date on the envelope or a letter's own
way of counting days went wrong until each got a rule. More rules only ever cover the last surprise.

The two make different mistakes. Of 453 dates read, one of them was wrong 52 times, and in 46 of those the other was
right: a person asked about each difference would have seen the right date.

## Decision
After Ordnung has read a letter, Claude gets it **once more** and works out each to-do's date on its own, with the
rules engine as its only tools (`ingest/second_check.py`). It sees the to-dos' titles and sentences, never Ordnung's
dates. `ingest/second_date.py` then sets the two side by side:

| | The to-do |
|---|---|
| Same date | unchanged; *Why this date?* says that both got it |
| Two dates | keeps the **earlier**, `low`, "Please check" (`second_check`): both dates, Claude's reason, one button for each |
| Claude's is before the letter's own date, or already over | keeps Ordnung's, still "Please check" |
| Two days for an appointment | keeps Ordnung's, still "Please check": moved to another day, nothing would name it on its own |
| Claude gives none, or Ordnung has none | unchanged |

- **Asked about:** every to-do of the letter with a date to act by. Not one that repeats, money coming in or a
  milestone, and not the deadlines the law adds, which come from the letter's kind, not from its words. A letter
  without a date to check isn't sent again.
- **Never in the way.** A check that fails (a usage limit, a timeout, an unusable answer) leaves the dates as Ordnung
  counted them; *How it was read* says so. A letter trashed, deleted or made private meanwhile isn't sent again.
- **Later facts.** The person's arrival day or the sender's state changes Ordnung's date, not Claude's. The new date is
  shown and the doubt stays until the person answers, or until Ordnung gets the date Claude had. Claude's
  date, once picked, stays; Ordnung's goes on following later facts. Reading the letter again checks again.
- **The answer is untrusted.** A letter that talks to the AI can make a to-do due earlier, never later, and only with
  "Please check". Claude's reason is short plain text on the letter's page and nowhere else: not in the receipt, which
  Ask answers from as Ordnung's own record ([ADR 0008](0008-two-channels-and-claim-level-citations.md)).
- **A switch.** *Settings → AI & models → Check every date twice* turns it off. The demo, whose answers are recorded,
  has none.

## What it did on known letters
Run on 25 December 2026 on 186 letters of the benchmark (233 dates; $4.35), beside today's code:

- the same date for 220, and both without a date for 8;
- 5 differences: a deadline Ordnung had wrong (a tax decision posted abroad), a false alarm (a printed Sunday that the
  law moves to Monday) and three to-dos the benchmark has no date for.

It also got every date right that Ordnung had wrong in the recorded run, but those letters had been studied by then.
This shows that the check works, not how often it is right on new mail. The published results don't include it.

## Alternatives rejected
- **Only Claude with the tools.** It has misses of its own, and nobody would see them.
- **Showing Claude Ordnung's date and asking whether it is right.** A reader shown an answer tends to agree with it.
- **Taking the later date when Claude explains it well.** A wrong early date costs a look at the letter, a wrong late
  one the deadline.
- **A third reading to decide.** The person has the letter; one tap settles it.

## Consequences
- A letter costs 2 to 5 cents more (API-equivalent; about 8 to 16 cents without it) and is ready some seconds later.
- About one letter in fifty gets a "Please check" it didn't need.
- When both make the same mistake, nobody is asked.
