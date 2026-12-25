<h1><img src="web/public/logo.svg" width="34" align="top" alt=""> Ordnung</h1>

**Drop in a German letter. See what it wants, by when, and why, in your own language. Then answer it in German.**

Official letters in Germany come with deadlines, and the date is often not printed: "within one month of notification". Which day that is depends on the kind of authority, the day of posting, the weekday and the holidays of the state. Miss it, and you may lose a right for good.

<img src="docs/screenshot.webp" width="820" alt="A speeding fine on the left with the sentence about the objection marked in yellow. On the right what it means in English and the last day to object, 7 January 2027, worked out in three steps: delivered on 23 December, two weeks later is 6 January, moved on because of Epiphany.">

<sub>A made-up letter, read by Claude. It is dated 17 December, but the envelope says the 23rd, and 6 January is a holiday in Bavaria.</sub>

## The idea: Claude never writes a date

A language model reads a letter well, and it mostly counts well too. But you can't check its date, and when you learn something new, such as the day the letter really arrived, you have to ask again and trust it again. So the work is split:

```mermaid
flowchart LR
    L["Letter<br/>PDF or photos"] --> C["<b>Claude</b> reads<br/>which rule applies,<br/>which facts are printed"]
    C -- "deadline(rule, facts)" --> K["<b>Calculator</b><br/>27 rules as data,<br/>16 state calendars"]
    K -- "date, steps, law" --> C
    C --> P["<b>Page</b><br/>what to do, by when,<br/>the quote behind it"]
    P -- "it arrived on Tuesday" --> K
    P -- "ask for instalments" --> R["<b>Claude</b> writes<br/>the German reply"]
```

- **Every date can be checked.** The page shows each step, the law behind it (with a link if it is one of the usual statutes), and the sentence of the letter it rests on, marked in the letter itself if it is a PDF with text.
- **When it is unclear, the earlier date wins.** Too early costs nothing; too late can cost the case.
- **Facts are stored, dates aren't.** Enter the day a letter arrived and every date is worked out again at once, without asking Claude.
- **A letter can't give orders.** While reading, Claude has a single tool, and all it can do is calculate.

## Are the dates right?

Tried once on 30 letters that played no part in building it, with 37 dates to find:

| | dates right | too late |
|---|---|---|
| Ordnung | 36 of 37 | 0 |
| The same model without the calculator | 37 of 37 | 0 |

So the calculator doesn't make Claude more accurate. It makes the date something you can check, correct and rely on to stay the same. The one miss was two days early: for a bill that mixes property tax with another local tax, Ordnung takes the earlier of two possible days.

<sub>The letters are made up, and the right dates come from two separate Claude sessions that had to agree, not from a lawyer. An earlier set of 24 new letters went 25 of 29 against 27 of 29 (two of its dates were corrected later); the rules were improved after that, and again after this one. The current version gets 111 of 113 dates on all 103 letters, but most of those helped to improve it; its two misses are too early. The letters and the reasoning behind each required date are in [`evals/`](evals).</sub>

## Run it

You need [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org) 22.12 or newer, and a [Claude Console](https://platform.claude.com) account.

```bash
git clone --branch v2 https://github.com/ahmedEid1/ordnung
cd ordnung
npm --prefix web ci
npm --prefix web run build
ant auth login
uv run ordnung
```

`ant auth login` signs you in with your browser; it needs the [`ant` command](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart). You can set `ANTHROPIC_API_KEY` instead.

Letters are kept in one file on your computer (`~/.ordnung/letters.db`) and sent to nobody but the Claude API. The default model needs an organization with 30-day data retention; `ORDNUNG_MODEL` picks another one.

## The code

| | |
|---|---|
| [`law/rules.py`](src/ordnung/law/rules.py) | The law as a table. A new rule is a new entry. |
| [`law/engine.py`](src/ordnung/law/engine.py) | From a rule and its facts to a date with its steps. No AI, no I/O. |
| [`reader.py`](src/ordnung/reader.py) | One conversation with Claude: the letter, the calculator as a tool, a typed answer. |
| [`reply.py`](src/ordnung/reply.py) | The German answer, streamed. |
| [`app.py`](src/ordnung/app.py), [`store.py`](src/ordnung/store.py) | A small web server and one SQLite table. |
| [`web/`](web/src) | Two pages in React, no UI library. |

`uv run pytest` runs the tests without a key. `uv run evals/run.py` reads the 103 test letters with Claude and counts the right dates; that costs about $5.

Ordnung explains letters. It is no substitute for legal advice.
