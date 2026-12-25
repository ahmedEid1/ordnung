<p align="center"><img src="docs/assets/logo.svg" width="72" height="72" alt=""></p>

<h1 align="center">Ordnung</h1>

<p align="center"><b>A private secretary for the paperwork of life in Germany.</b><br>
  Claude reads your letters; tested code works out each deadline and shows the law behind it. Ordnung
  reminds you before things matter, drafts the replies and runs on your own computer.</p>

<p align="center"><a href="https://ahmedeid1.github.io/ordnung/"><b>Open the online demo</b></a> (nothing to install) · <a href="docs/assets/demo.mp4">Watch the whole tour (MP4, 1 min 32 s)</a> · <a href="#install-and-run">Install</a></p>

<p align="center"><picture><source type="image/webp" srcset="docs/assets/demo.webp"><img src="docs/assets/demo.gif" width="880" alt="Ordnung demo: a photographed tax assessment arrives as new mail and is read; Ordnung says what it is, what to do and by when, shows the sentence the objection deadline came from, and each legal step behind the date"></picture><br>
  <sub>The court order in the video (not in the animation) is a sample letter written for the online demo, not one Claude read; its date and advice card come from the rules engine.</sub></p>

## The model reads, code computes

A German letter rarely gives its deadline as a date. It says *„Die Frist für die Einlegung des Einspruchs beträgt
einen Monat.“* One month from when? Claude quotes the sentence; Ordnung's rules engine works out the day and shows
the law behind each step:

> Letter dated **Tue 15 Sep** → counts as delivered on the 4th day, a Saturday (§ 122 (2) no. 1 AO) → moved to
> **Mon 21 Sep** (§ 108 (3) AO) → one month later, the deadline: **Wed 21 Oct** (§§ 187, 188 BGB).

From a city office the same sentence gives **Mon 19 Oct**: § 41 VwVfG does not move delivery off a Saturday.
Ordnung reminds you in time. It never pays, sends or cancels anything for you.

## What it does

<table><tr>
<td width="50%" valign="top"><img src="docs/assets/document.png" alt="A photographed tax assessment with the objection sentence highlighted"><br><b>Every letter:</b> what to do, by when, and the sentence it came from.</td>
<td width="50%" valign="top"><img src="docs/assets/today.png" alt="The Today page: a secretary's note on what is due, and the three things that matter this week"><br><b>Today:</b> what matters this week.</td>
</tr><tr>
<td valign="top"><img src="docs/assets/pay.png" alt="A heating cost back payment with its GiroCode, ready to scan with a banking app"><br><b>Pay by scan:</b> a GiroCode for your banking app.</td>
<td valign="top"><img src="docs/assets/scam.png" alt="A letter demanding payment within 48 hours, flagged as a likely scam: don't pay, check with the real sender first"><br><b>Scams flagged:</b> don't pay, check first.</td>
</tr></table>

- **Ask about your letters:** every date and amount in an answer is checked against the record it cites.
- **Helps you reply:** drafts, letters in the German layout (DIN 5008), proof of sending.
- **Optional:** your phone over your home Wi-Fi, your other computer through your own sync folder (encrypted);
  tested in emulation and with a simulated sync tool, not yet on physical phones or two physical computers.

## Install and run

You need Git, Python 3.11 or newer, and [uv](https://docs.astral.sh/uv/) or pipx:

```bash
uv tool install git+https://github.com/ahmedEid1/ordnung
# or: pipx install git+https://github.com/ahmedEid1/ordnung
ordnung demo
ordnung serve
```

- **Free:** `ordnung demo` opens a sample life in fictional Musterstadt: 25 letters, with three unopened letters in
  *New mail*. Its model answers are recordings of real runs: no Claude account needed.
- **Your own letters:** `ordnung serve`, with Claude Code 2.1.0 or newer and a paid Claude plan or an Anthropic
  Console account. Each command opens your browser, signed in.

Setting up Claude Code, updating and every command: [the guide](docs/guide.md#install-and-run).

## Privacy

**Your files and your database stay on this computer. When Claude reads a letter, that letter's text or image is
sent to Anthropic through your own Claude account** (Claude Code, the Claude program you installed and signed in
to). Ordnung has no server, no telemetry and never sees your credentials. Phone access, calendar sync and sync
between your computers stay off until you turn them on.
[What each feature sends](docs/privacy.md#what-is-sent-to-claude-per-feature), and
[what to do](docs/privacy.md#if-your-computer-is-lost-or-stolen) if your computer is lost or stolen.

## How it works

```mermaid
flowchart TB
  subgraph reads["1 · Claude reads"]
    direction LR
    IN["<b>Your letters</b><br>PDF · photo · e-mail<br>watched folder"]
    ING["<b>Ingest</b><br>text or page images<br>hidden-text check"]
    LLM["<b>Claude</b><br>your own Claude Code<br>no tools · JSON schema"]
    IN --> ING --> LLM
  end
  subgraph computes["2 · Code computes"]
    direction LR
    VER["<b>Verify</b><br>quote found on the page<br>grounding level"]
    RUL["<b>Rules engine</b><br>delivery · periods · holidays<br>deadlines the law adds"]
    DB[("<b>SQLite</b><br>on your computer")]
    VER --> RUL --> DB
  end
  subgraph decides["3 · You decide"]
    direction LR
    UI["<b>Web app</b>, 127.0.0.1<br>CLI · calendar · MCP server<br>phone on home Wi-Fi"]
    ASK["<b>Ask</b>: Claude on<br>read-only MCP tools<br>every value checked"]
    UI <--> ASK
  end
  reads --> computes --> decides
```

A letter is untrusted data, read with no tools: rules compute the date, then Claude works it out once more with
Ordnung's date calculator. Where the two differ, or a date has no sentence in the letter, it is marked *Please check*. Python (FastAPI, SQLite) and a React web app; Ordnung handles no API key, the model runs in
your own Claude Code ([ADR 0001](docs/decisions/0001-claude-cli-as-the-model-runtime.md)).

## Evaluation

<!-- evals:begin: generated by `python -m evals.summary`; do not edit -->
<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/eval-readme-dark.svg"><img src="docs/assets/eval-readme-light.svg" width="480" alt="Dot plot of deadlines dated exactly right on holdout5: 122 deadlines in 103 synthetic letters and 22 phone photos of them, each read three times; the mean over reads with its 95 % interval over letter clusters, on an axis from 80 % to 100 %. Ordnung 94.8 % (95 % CI 89.8–98.6); LLM only 89.1 % (95 % CI 84.7–93.1); LLM + rules text 97.8 % (95 % CI 95.3–99.7); LLM + rules tool 97.0 % (95 % CI 94.3–99.1)."></picture><br>
<a href="docs/evals.md">How it was measured, every number and its limits →</a></p>
<!-- evals:end -->

## Limitations

**Not legal advice:** Ordnung is not a law firm, and its deadlines are estimates with their reasoning shown, from
rules researched against statutes and case law but not reviewed by a lawyer; court deadlines always come with a "get
advice" warning. **Built for Germany:** other countries' letters are filed, their dates taken as written. The app's
own text is in English, and the demo's organisations, people and letters are fictional, marked SPECIMEN.
[Every limitation](docs/guide.md#limitations).

## Documentation

[Guide](docs/guide.md) · [Deadline rules](docs/deadline-rules.md) · [Evaluation report](docs/evals.md) ·
[Architecture](docs/architecture.md) · [Privacy](docs/privacy.md) · [Contributing](CONTRIBUTING.md) ·
[Changelog](CHANGELOG.md) · [All documents](docs/README.md) · [Licences](docs/README.md#licences)
