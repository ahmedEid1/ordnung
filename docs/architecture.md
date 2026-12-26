# Architecture

How Ordnung's pieces fit together and why, for someone reading or changing its code.

Ordnung is a single Python package (`ordnung`) that serves a React single-page app on
`127.0.0.1`, keeps everything in one SQLite file, and talks to Claude only through the user's own
`claude` CLI. Optionally, the same process serves the same app to phones the person paired, on a
second listener on the home network (HTTPS, off until turned on), and hands Ordnung over between the
person's computers through an encrypted copy in a folder their own sync tool keeps in step (off until set
up; one computer in use at a time).

**In one minute**

- **One process:** FastAPI runs the API, the ingest worker, the daily tick and the folder watcher on one asyncio loop
  ([concurrency model](#concurrency-model)).
- **The model is the `claude` CLI in headless mode,** with no SDK keys
  ([components](#components-and-trust-boundaries)).
- **Letters are untrusted input:** each boundary, from a document to the model to your banking app, has its defence
  ([trust boundaries](#components-and-trust-boundaries)).
- **Every reading is kept as a trace** of what Claude was asked and what code decided
  ([observability](#observability-how-a-letter-was-read)).
- **Ask only reads:** read-only MCP tools on a `query_only` connection ([asking a question](#asking-a-question)).
- **Phone access and hand-off sync are optional,** off until turned on or set up
  ([hand-off sync](#moving-between-computers-hand-off-sync)).

**Contents:** [Components and trust boundaries](#components-and-trust-boundaries) ·
[Reading a letter](#reading-a-letter) · [The watched folder](#the-watched-folder) ·
[Observability](#observability-how-a-letter-was-read) · [Asking a question](#asking-a-question) ·
[My numbers and the weekly session](#my-numbers-and-the-weekly-session) ·
[The rules engine for other Claude clients](#the-rules-engine-for-other-claude-clients) ·
[Paying a bill](#paying-a-bill-the-girocode) ·
[While the browser is closed](#while-the-browser-is-closed-reminders-and-backups) ·
[Hand-off sync](#moving-between-computers-hand-off-sync) · [The web app](#the-web-app) ·
[Data model](#data-model-simplified) · [Concurrency model](#concurrency-model) · [Testing strategy](#testing-strategy)

## Components and trust boundaries

```mermaid
flowchart LR
  subgraph untrusted["Untrusted input"]
    L["Letters · PDFs · phone photos · .eml · .msg"]
    WF["Watched folder<br/>(scanner, downloads)"]
  end

  subgraph local["Your computer (127.0.0.1)"]
    UI["React app<br/>(Vite · Tailwind)"]
    CLI["CLI (Typer)"]
    API["FastAPI<br/>token · same-origin · CSP"]
    subgraph core["ordnung core"]
      FW["Folder watcher<br/>read-only · files wait for you"]
      ING["Ingest pipeline<br/>intake (+ e-mail attachments) → text/transcribe<br/>→ extract → verify → compute → link → plan"]
      RUL["Rules engine<br/>(pure, 100% tested)<br/>+ high-stakes letter routing<br/>+ postcode table (GeoNames)"]
      SEC["Secretary<br/>triggers · review · brief · daily tick"]
      ASK["Ask (agent loop)"]
      DRF["Letters<br/>templates · checks · DIN 5008 PDF"]
      ICS["Calendar (.ics)"]
      SYN["Hand-off sync<br/>agent · gate · engine"]
    end
    DB[("SQLite<br/>WAL · FTS5 · trigram")]
    FS[("files/ · derived/")]
    MCP["Ordnung MCP server (--ledger-only)<br/>read-only ledger tools, no rules tools"]
  end

  subgraph account["Your Claude account"]
    CC["claude -p<br/>(your install & login)"]
  end

  subgraph home["Your home network (optional)"]
    PH["Paired phone's browser<br/>HTTPS · device cookie"]
  end

  subgraph synced["Your sync tool's folder (optional)"]
    SF["Sync folder<br/>(Nextcloud · Syncthing · Dropbox · …)<br/>ciphertext only · keyed names"]
  end

  L --> API
  WF -->|"listed and read only"| FW
  FW --> ING
  UI <-->|REST + SSE| API
  PH <-->|"phone listener · gate · allow-list"| API
  CLI --> API
  API --> ING & SEC & ASK & DRF & ICS
  ING --> RUL
  SEC --> RUL
  DRF --> RUL
  ING & SEC & DRF & ICS <--> DB
  ING <--> FS
  ING -->|"stdin: text or page images<br/>--tools '' · --json-schema"| CC
  SEC -->|"agenda / snapshot"| CC
  DRF -->|"context for free text + translation"| CC
  ASK -->|"question · only mcp__ordnung__* tools"| CC
  CC -->|tool calls| MCP
  MCP -->|"query_only"| DB
  SYN <--> DB & FS
  SYN <-->|"sealed objects, one head per computer<br/>passphrase only in the OS keyring"| SF
```

**Where each part lives**

| Part | Where | What it does |
|---|---|---|
| Rules engine | [`src/ordnung/rules/`](../src/ordnung/rules) | Pure functions: delivery fictions, §§ 187–193 BGB, holidays, contract terms, high-stakes letters, send-by dates, receipts with citations; the state a postcode suggests ([`rules/postcodes.py`](../src/ordnung/rules/postcodes.py), GeoNames data, [ADR 0019](decisions/0019-a-sender-s-land-is-suggested-never-set.md)) |
| Pipeline | [`src/ordnung/ingest/`](../src/ordnung/ingest) | Text layer or photo transcription, extraction to a schema, quote and digit verification, linking to parties, threads and contracts |
| Ledger | [`src/ordnung/db/`](../src/ordnung/db) | SQLite (WAL, FTS5 + trigram), migrations, delete-means-delete |
| Secretary | [`src/ordnung/secretary/`](../src/ordnung/secretary) | Today's note, Ideas and their triggers, scam signs, the GiroCode policy, the weekly review, Waiting for |
| Ask and MCP | [`src/ordnung/assistant/`](../src/ordnung/assistant) | Read-only MCP server with two channels, the claim check, the rules tools for other clients |
| Letters | [`src/ordnung/drafts/`](../src/ordnung/drafts) | Fixed legal templates, bilingual drafts, DIN 5008 PDFs, sending advice, proof of sending |
| Web app | [`web/`](../web) | React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query; API types generated from OpenAPI |
| Phone access | [`src/ordnung/phone/`](../src/ordnung/phone) | Optional second listener on your home network: its certificates, pairing, paired phones' sign-ins and the allow-list of what a phone may do ([ADR 0017](decisions/0017-phone-access-over-the-home-network.md)) |
| Hand-off sync | [`src/ordnung/sync/`](../src/ordnung/sync) | Optional: the encrypted folder format, versions that count the person's changes, the decision of who is in use, save and take-over with a journal, kept copies, the standing-by gate ([ADR 0018](decisions/0018-hand-off-sync-through-a-folder-you-already-sync.md)) |

The model runtime is the `claude` CLI in headless mode (stream-json in and out, JSON-schema output,
no SDK keys: [ADR 0001](decisions/0001-claude-cli-as-the-model-runtime.md)). Every call runs on the
default model, or the one chosen under Settings → Claude connection; `ORDNUNG_CLAUDE_MODEL` overrides both
for every call. The demo records with the default model; the benchmarks record with the model of the run
(`--model`), on a backend without the setting.

**Trust boundaries**

| Boundary | Defence |
|---|---|
| Document → model | Documents are untrusted: hidden text that Ordnung finds removed (white on a light ground, tiny, off-page, drawn invisibly, or leaving no ink of its own on the page rendered with and without its text — covered, transparent, clipped away, in a layer that is off, or only a sliver of each glyph left showing —, a text object that overlaps another judged on its own, on a turned page too; one layer, not a guarantee: a sender who works at it can still hide text from this check; a character the renderer draws nowhere is hidden, and a page with many such, or one the check fails on, is read from its picture; an e-mail's plain part that names an IBAN or amount one of its HTML parts doesn't show is hidden, and the last HTML part is read; a scan's invisible OCR layer is never the page's text — the page is read from its picture, and the OCR text is kept apart for the person's letter search only, [ADR 0020](decisions/0020-a-scanner-s-text-is-for-finding-not-reading.md), as are the words Ordnung reads in a picture with Tesseract, [ADR 0024](decisions/0024-words-ordnung-reads-in-a-picture-are-for-finding-not-reading.md)), content wrapped in `<untrusted_document>`, every "@" Claude Code could take for a file mention sent as "＠" (it reads the file an `@path` names into the request, tools or not), **no tools** during reading (the second check of the dates has the rules engine's calculator and nothing else), output forced through a JSON schema |
| Model → ledger | Schema validation, quote grounding with exact digits, `spec_consistency`, deterministic date computation, confidence rubric → "Please check"; high-stakes letter kinds (court orders, a dismissal …) are filed by a written code policy: the kind code reads from the reading wins, and the kind the model names is dropped when the reading rules it out (ADR 0010), and court deadlines — every date on a court's letter, whatever kind it is filed as — are never `high` and never use a delivery fiction |
| Model → user | Ideas and letters are suggestions; nothing is sent, paid, closed or deleted without a click; letters use fixed legal templates; a sender's state is only suggested, from the postcode on their letter, and set when the person says Yes ([ADR 0019](decisions/0019-a-sender-s-land-is-suggested-never-set.md)); a move exists only once the person says they moved (in Settings → Profile), and its checklist only lists who needs the new address ([ADR 0021](decisions/0021-a-move-is-said-never-guessed.md)); a letter is filed for someone of the person's household only when they press (*Yes*, *Change*, *File these N*, or *Add* with *Also file this letter* left ticked), never by a reading, the daily check or sync ([ADR 0023](decisions/0023-letters-for-your-household-are-suggested-never-filed.md)); the letters' originals leave as a ZIP only when the person clicks *Download ZIP* on the computer |
| Ledger → banking app | A GiroCode (EPC-QR) only pre-fills a transfer the person confirms with their TAN. Code decides, by a written policy (`secretary/girocode_gate.py`), which payment gets one: a transfer still to make (no debit named in its sentence), not one of several, no scam signs (nor its IBAN on another letter with them), every value grounded in the text layer (or known for the sender) — a value read from a photo, or an amount the person changed, waits until the person compares the exact details with the paper letter, and so does the first payment to a payee and IBAN, however well grounded (a text layer can say what the page doesn't show). The QR is drawn in the browser; the payload never leaves the machine — except to a paired phone, which shows the same block in its own browser over phone access and can save the code as a picture for its banking app (drawn on the phone, never sent anywhere else) |
| Agent → data | Ask only has read-only MCP tools on a `query_only` connection. Every tool result has two channels: Ordnung's record (`<ordnung_record>`: ids, statuses, due and send-by dates, rules-engine dates, verified amounts, totals, code-written receipts, a rent contract's rent in force and the next rent that replaces it) and the letters' text by record id (`<untrusted_document>`: titles, summaries, names, quotes, page text, unverified amounts); `<` and `>` are escaped in both. A tool keeps each result within a size budget by leaving out rows, so the model and the check read the same whole result — the CLI backend never shortens the check's copy ([ADR 0008](decisions/0008-two-channels-and-claim-level-citations.md)). Ask's server is `--ledger-only`: the ledger-free rules tools are not among its tools, and a result of any tool that is not one of Ordnung's ledger tools is never evidence for the check ([ADR 0011](decisions/0011-ask-keeps-to-the-ledger.md)) |
| Agent → user | Citations must name records from a record part of the same turn. The answer's words are never streamed: the person sees the tool trace (which tools ran, the words searched for with every word of a value the check reads — any word with a digit, a part of a month — shown as "…", the date range looked at) and a "writing" line until the check is done, and nothing of an answer that stops or fails before it. The answer is read as it will be shown (its bidirectional formatting characters removed first); each date, time or amount must be in the record part of a record its sentence cites (a payment the app says to decide on before paying — a rent increase's new rent, a late statement's back-payment — carries that note in the record, and the check repeats it under an answer that cites it); a sentence without a citation of its own may state a value of a record the answer cites, and the check then adds that record's citation — when the values belong to one record, never a record with scam signs the person hasn't checked; overview totals only in a sentence without a citation of its own; a cited record's unverified amount or the person's own words are shown quoted as unconfirmed; every other value is left out — one the cited letter's text holds as "[date only in the letter]", whatever the sentence's wording — and never shown within its sentence (the edit keeps the sentence's full stop and citation), and a § nobody vouches for removes its sentence, with a note in the answer's language that only the check writes, that says only what is true of every case it covers, and that travels in its own field with its label. The prompt (`ask_system`, since version 6) says the same, so the model does not state a letter's value in the first place. Every date form the web formats inside an answer is read by the check (one shared list, tested on both sides), the placeholders the check writes are one list the web marks, the month words that keep a day line from being a list item are one list, the web shows a line starting with a day as written (never renumbered), and a run of digit groups shaped like a date that is none is never supported, nor is a day, a word and a year in a language whose month names the check does not know (Ask answers in the question's language; joined by spaces, marks or none, in any order), a month and year of another offered language, another calendar's date, `31/12`, an amount in another currency or with another language's scale word, a clock time moved by words or a day in words; a law cited in words is checked like a §, and the model can never write the note's label (look-alike letters and soft line breaks included). The check fails closed: an answer it cannot read ends in an error and is not shown; a number no amount can be is unreadable, never an exception. Measured in 0.4.0 by the Ask benchmark ([kept at commit `46af6ec8`](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/docs/evals-ask.md)); `ordnung demo --check` answers every recorded tool call of the demo's Ask again and fails when the tools' output changed |
| Other clients → Ordnung | `ordnung mcp --rules-only` serves only the rules tools: no data folder is opened, results are computed from the arguments alone. The full server gives a client the same read-only ledger Ask has; `ordnung mcp install` prints before it writes and never clobbers a client's config |
| Watched folder → Ordnung | Only files directly in the folder with a type Ordnung reads; symbolic links never followed (`O_NOFOLLOW`), sub-folders not entered, partial and temporary files ignored; at most 50 MB + 1 byte read, then the upload checks below. The folder is never written to. A new file is **held** — private and read on this computer only, never sent to a model — until the person answers in the Inbox (`ingest/held.py`), unless they turned on reading new files at once |
| E-mail → attachments | Each attached PDF or photo (decided by its bytes) passes the upload checks below as a document of its own, at most 10 per e-mail, with the e-mail's privacy choice; pictures inside the e-mail are skipped, other types listed, a forwarded e-mail or an attached Outlook or older Office file (an OLE file) never opened (`ingest/attachments.py`) |
| Outlook file → e-mail | An OLE file (an Outlook `.msg`) becomes an `.eml` copy before intake looks at its bytes, at every way in (`ingest/outlook.py`): olefile reads it from a `BytesIO` (short `bytes` would be taken for a path), every defect from `DEFECT_INCORRECT` up is an error, and size, directory entries (counted before olefile builds them), bytes read, attachments, recipients and header lengths are capped, with a tree too deep for the parser refused as damaged; only e-mails are opened; nine headers are copied, never `Content-*`, `Received` or `X-*`; the copy then passes the upload checks below |
| Upload → machine | Checked before anything decodes it: PDF stream expansion (an encrypted PDF's measured decrypted), image pixels and text pages are capped; a refused upload leaves no file behind; the text layer is read on a pdfminer document that gives up after 1000 lookups answering with another reference, so a PDF whose objects refer to themselves can't hang a reading (its pages are transcribed instead); the data folder is private to the account (`0700`, files `0600`) |
| Browser → server | Loopback only (`serve` and `demo` refuse a `--host` other than `127.0.0.1`, `localhost` or `::1`, because this listener is plain HTTP and takes the session token; the Host must be `localhost`, `127.0.0.1` or `[::1]`), session token cookie (the browser is opened with a one-time sign-in link, never with the token on a command line: its code, an HMAC of an expiry and a nonce keyed with the token, signs in once within 60 s and only on a top-level page load, never under `/api`, with a browser session of its own instead of the token; until the browser uses it, another account that reads the browser's command line can use it first, so the server keeps the used codes in memory and a code's second use ends the session its first use made), `X-Ordnung-Client` header on writes, an API body without a stated length refused (411), Fetch-Metadata/Origin checks, strict CSP, side-effect-free GETs (three bounded exceptions: `health?probe=1`, "Run check", makes one tiny live model call, at most once a minute; `health` itself, when its Claude status is stale, checks Claude again (no model call), uses a `claude` found on PATH from then on and, once Claude is ready, lets the letters waiting for it be read; and downloading a drafted letter's PDF — or a sent letter's Nachweis — records its SHA-256 among the last 200, so the watched folder never takes the download for a letter received — the fingerprint must be of the exact bytes handed out, which depend on the profile at download time). Any unexpected server error is a JSON `500`: `{detail: a plain sentence, code: "internal_error", error: the exception's class name}`. The error's message is never sent, because it may quote a letter |
| Process → OS | Documents and user prompts never on argv (stdin only; argv carries flags, the answer's JSON schema and Ask's MCP config; the fixed system prompt is a file in the call's own temporary folder, `--system-prompt-file`), on Windows npm's `claude.cmd` looked through for the `claude.exe` it starts, so cmd.exe's 8,191-character limit never applies, own process group killed on timeout, `--setting-sources ""`, `--strict-mcp-config`, `--no-session-persistence`. The desktop notification's texts (letters' titles in *full* mode) reach `notify-send` as separate arguments (a *full* note's go over the session bus instead, and only its count is ever an argument), `osascript` and PowerShell in environment variables of a fixed script — never a shell line; markup is escaped, control and bidi characters removed. The start-at-login entry is a file Ordnung writes (quoted per format, a line break refused) and discards the server's standard output, so the session token never reaches a journal. The app-menu shortcut is a file Ordnung writes too (quoted per format, its `.lnk` bytes by Ordnung's own code, a line break refused); the server it starts prints the sign-in link only in its own terminal window |
| Ordnung → your calendar provider (opt-in) | Nothing is sent until a calendar is connected; `https://` (or `http://` to this computer's loopback address), TLS verified, no redirects followed to another host; discreet by default (dates, times and alarms — no titles, names or amounts); only resources Ordnung created are replaced or deleted; the app password lives in the OS keyring (a backend that doesn't keep passwords safely — `null`, `keyrings.alt`, priority below 1 — is refused), never in `ordnung.db`, a log or an answer, and the keyring is read only to connect, send a change, check once a day that Ordnung's events are still there, or disconnect (never to show Settings); the keyring account is bound to the data folder's connection, so a restored copy of the data never reads or deletes the original's password and starts with syncing paused; "Delete everything" removes Ordnung's events (unless another computer of hand-off sync sends to the same calendar) and the password first; a server's XML is size-capped and read without a DTD |
| Phone → Ordnung (home network, opt-in) | A second uvicorn server in the same process (`phone/access.py`), bound to one home-network IPv4 address of the computer, never `0.0.0.0`; its requests are tagged by the listener (an ASGI scope key no client can set) and go to `api/phone_gate.py` instead of the computer's checks, which stay as they are. HTTPS with a server certificate from a local authority name-constrained to that one address (`IPAddress(<address>/32)` and the reserved DNS name `invalid`), keys in `<data>/phone/`, never in the database or a backup; exact `https://<address>:<port>` Host; clients only from the bound address's subnet (interfaces from `ifaddr`; tunnels and VPNs never offered, containers' and virtual machines' networks only when the router is on them); paused when the router's fingerprint changes. A device cookie per phone (`__Host-ordnung_phone_<port>`: Secure, HttpOnly, SameSite=Strict; only its SHA-256 stored, rotated at most hourly with reuse detection); the session token, a bearer header and `?token=` mean nothing there, and the device cookie means nothing on the computer's listener. An allow-list of operations (`phone/scope.py`, published as `x-ordnung-phone` in OpenAPI) is checked before routing — an unclassified route is refused — and computer-only handlers check the tag again (`require_computer`); `Origin` required on every change, Fetch-Metadata and `X-Ordnung-Client` as on the computer, `no-store` on every API answer, CORP and a Permissions-Policy on every answer; hourly limits per phone for Ask, the other model actions and the letters it adds; what a phone changes is attributed to it in the privacy log (`phone/actor.py`), and its own numbers are masked (`phone/mask.py`) ([ADR 0017](decisions/0017-phone-access-over-the-home-network.md)) |
| Wi-Fi neighbours → phone listener | Before pairing only the pairing page (`/pair`), the build's own files (`assets/`, the icon — never `build-info.json`) and `POST /api/phone/pair` pass; the pairing request must state a length of at most 1 KiB, a GET or HEAD may carry no body, a body without a length (`Transfer-Encoding`) is refused on every request and every body is counted as it arrives, so nothing large is read before sign-in; paths with `.`/`..` segments, `//` or `\` get 400. Pairing: a 50-bit code in the URL fragment, once, for 10 minutes, kept in memory as a hash; the same answer for a wrong, expired or missing code; 5 wrong tries per device, 100 in all, then the code is cancelled; at most 10 pairing requests a minute per address and 60 in all; a code that comes back after it paired removes that phone too. At most 128 connections at once; refusals logged as counts per minute, never a code, token, cookie or fragment |
| Ordnung → sync folder (opt-in) | Only ciphertext is written: AES-256-GCM STREAM chunks under HKDF subkeys of a random vault key that scrypt of the passphrase wraps (N = 2^18, r = 8: 256 MiB) in a 92-byte key file with no plaintext field; every name is a keyed hash (no dates, ids, file types or computer names), every size padded (Padmé); a computer writes only its own head, its own temporary files and write-once objects named by their content (whose bytes are the same whoever writes them, so a sync tool never makes a conflict copy of one); names that aren't Ordnung's are ignored and never deleted. The passphrase lives in the OS keyring (the same refusals as calendar sync) and is never in the folder, the database, `sync/state.json`, a log, an answer or a backup. What reaches the provider: how many files, roughly how large, how many computers, when things change, and from bursts of new objects roughly how many letters and pages are added ([ADR 0018](decisions/0018-hand-off-sync-through-a-folder-you-already-sync.md)) |
| Sync folder → data folder | Untrusted until authenticated: an object counts only after it authenticated against its name, kind and vault and matched its expected SHA-256 — a short, placeholder (dataless, online-only) or unreadable file is "not arrived yet", never applied and never called damage; a replayed or rolled-back head is ignored by its `written` counter; a head may claim another computer's person changes only up to that computer's published number; manifests and buckets are capped and every path goes through the backup's name policy; a newer format or schema is refused before anything changes; a database carrying the demo's keys is refused. A version is staged and verified outside the live data, then applied all or nothing under a journal with writes fenced; the person's data is replaced only when the incoming version contains every person change it has, or the person chose (a kept copy first) |
| Backup file → data folder | Authenticated encryption end to end (header MAC, AES-256-GCM chunks bound to the header, their order and the last one), a newer format refused before any key is derived, scrypt costs capped when read (at most 256 MiB of memory, p ≤ 2); the archive extracted under a name policy (regular files in three folders only) into a staging folder, read to its authenticated end and checked against its manifest before it replaces anything; a folder with data is moved aside, never deleted ([ADR 0013](decisions/0013-backups-and-reminders-outside-the-browser.md)) |

## Reading a letter

```mermaid
sequenceDiagram
  autonumber
  participant U as You
  participant A as API / worker
  participant T as text & verify
  participant C as claude -p
  participant R as rules engine
  participant D as SQLite

  U->>A: drop letter (PDF or photos)
  A->>A: intake — sniff, normalise, combine photos, hash → doc_<sha>
  A->>T: render pages, text layer + word boxes, hidden-text scan
  alt page has no text layer (photo/scan)
    A->>C: transcribe page image (stdin, no tools)
    C-->>A: verbatim text  → stored as transcript
  end
  A->>C: extract (page text in <untrusted_document>, JSON schema)
  C-->>A: DocumentExtraction with DateSpecs + verbatim quotes
  A->>T: ground every quote (fuzzy ≥ 90 + exact digits) → boxes, grounding level
  A->>C: work out each to-do's date again, on its own (rules tools only)
  C-->>A: a second date and a reason — another one than the engine's makes the to-do "Please check"
  A->>R: classify the letter (court order, dismissal, tenancy …) from the reading
  A->>R: compute_due / compute_contract (RuleContext: today, region, delivery scope, letter kind)
  R-->>A: due date · send-by · receipt (steps, citations, confidence) + deadlines the law adds
  A->>D: link party/thread/contract, upsert to-dos by slot, reindex — one transaction
  A->>A: triggers → Ideas (reconciled) · SSE events to the UI
```

Every stage updates the durable `jobs` queue and publishes `job.progress` events, which drive the
live stepper in the UI. Rate limits pause the whole worker until the reset time instead of failing
documents, and Claude not installed, not signed in or too old pauses it until a status check sees Claude ready
(the letters wait as *Waiting for Claude*, and a page opened meanwhile is told of the pause when it
connects; a call that never started carried no letter); a restart resumes queued work.

## The watched folder

```mermaid
flowchart LR
  F[("Watched folder")] -->|"watchfiles + a listing every 60 s"| W["FolderWatcher<br/>settled 2 s · once per file"]
  W -->|"add_file(hold=True), source=folder"| I["intake<br/>(+ e-mail attachments, held too)"]
  I --> Q["worker: text layer only<br/>no model call"] --> H["held<br/>Inbox: From your folder"]
  H -->|"Read these N"| R["queued → read like an upload"]
  H -->|"Keep private"| P["private, processed"]
  P -->|"Undo"| H
```

The watcher runs in the server's lifespan while a folder is set, restarts when the setting changes
and pauses for *Delete everything* (`ingest/watcher.py`; policy in its docstring). It remembers each
file by a hash of folder, name, size and modification time while the file is there — once its pickup
is over, never halfway — so nothing is picked up twice: not after a restart, not after its letter was
deleted. With `inbox_auto_read` files that arrive later skip the waiting; the files that were in the
folder when it was chosen (or chosen again, after *Stop watching*) always wait, and a copy of a waiting file never answers for it (only an
upload or the CLI does, `answer_held`). A held letter stays held whatever happens to its local job.
Refused files and folder problems go to the activity log; `GET /api/folder` reports the state, how
many letters wait and the last files it brought in; Today and the Inbox's count say how many wait.

An e-mail's attachments thread by their own references first (a payment reminder joins its
invoice's thread) and only fall back to the e-mail's thread; a bill that repeats its e-mail's payment
takes it over on read (`Ledger.is_covered_by_attachment`; a bill Ordnung already had counts, from
the e-mail's recorded listing), like a payment reminder takes over its invoice's — and only while no
reminder took the bill's own payment over, so the two relations never hide each other's payment.

## Observability: how a letter was read

Every reading of a letter — on arrival or read again — is kept as a **trace**: a tree of spans
(`ordnung/trace`, migration 0003) that says what Claude was asked and what code decided. The letter's
page shows it in the **How it was read** tab; `ordnung trace <doc> --otel` exports it for any
OpenTelemetry viewer.

```mermaid
flowchart LR
  run["run · Read letter<br/>reading, trigger, result"]
  run --> ocr["ocr · Text layer<br/>pages, words, hidden text"]
  run --> tr["ocr · Transcribe (parallel)"] --> p1["model · Page 1 …"]
  run --> ex["model · Extract"] -.->|"repair_of"| rep["model · Extract · repair"]
  ex -.->|"repair_of"| cmp["model · Extract · complete"]
  run --> q["verify · Check quotes"] --> q1["verify · Quote per item, key fact …<br/>grounding, score, digit groups"]
  run --> snd["link · Sender<br/>decision, candidates + scores"]
  run --> d["rules · Compute dates"] --> d1["rules · Date<br/>DateSpec structure → due, send-by, rule ids"]
  run --> l["link · Thread & contract<br/>payment check, thread, contract, reminder"]
  run --> pl["plan · Plan to-dos"] --> pl1["plan · To-do<br/>created · updated · kept_edited · kept_later_date"]
  ex & rep & p1 -.->|"span_id"| calls[("llm_calls<br/>tokens, cost, latency, key,<br/>prompt + version, outcome")]
```

- **Explicit, never in the way.** The pipeline creates one `Tracer` per reading and passes spans
  down as a `trace` argument; every function defaults to `NO_SPAN`, which records nothing and reads
  no clock. Spans live in memory until the reading ends — done, failed, paused by a rate limit
  or stopped — and are then stored in one insert; storing never raises (a trace that can't be
  written is logged and dropped).
- **One number per reading.** `start_trace` reserves the reading's number in one transaction (its
  root span is stored as `running` and shown nowhere; the worker's startup recovery marks one left by
  a killed process `stopped`), and a measured reading's trace id is random — so a reading whose trace
  was lost, or two readings of one letter at once, never share a number or each other's calls. How a
  reading ended is a code (`done`, `failed` with its kind, `paused`, `stopped`); the view turns it
  into a sentence, so no error message (which may quote the model) is kept. A letter keeps its newest
  five readings that ran to the end and its newest interrupted attempt while it is within them, and
  "Compare" defaults to the newest earlier reading that was done.
- **Model calls join by id.** `LLMService` writes one `llm_calls` row per call (never the prompt or
  the answer) with its replay/cache key, prompt name and version, the model the CLI says answered,
  job, stage and span, and an `outcome` decided by one policy (`ok`, `invalid` → a repair follows,
  `repaired`, `failed`); a repair's row names the call it retried (`repair_of`), and so does the
  completeness re-ask's the call it completes (ADR 0016) — which the reading's repair count leaves out.
- **No letter text.** A span holds counts, codes, scores, the dates Ordnung computed and the ids of
  the records it used — the written vocabulary is `trace/facts.py`. The view looks the records up
  when the trace is shown (a to-do's title, a sender's name), so a deleted record keeps its id and
  loses its label. Key facts have no stable identity, so only the newest reading names them.
- **Stable keys, comparable readings.** A span's key is its path (`run/verify:quotes/verify:item:<slot>`),
  the same in every reading; ids hash the trace id and the key. "Compare with reading N"
  (`trace/compare.py`) lists what a later reading *decided* differently (a date, a grounding, a
  model call's outcome, the sender it linked) — never timings.
- **Deterministic demo.** In the demo (`recorded` timing) no clock is read: a reading starts at a
  fixed time on the demo's day and is laid out from the recorded model latencies (steps of code take
  no time; parallel pages start together, ordered by key), so `ordnung demo --check` rebuilds the
  same spans.
- **OpenTelemetry.** `trace/otel.py` writes OTLP/JSON: model steps are `CLIENT` spans named
  `chat <model>` with `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`,
  `gen_ai.response.model`, `gen_ai.prompt.name`, `gen_ai.usage.input_tokens` (the whole prompt,
  prompt-cache tokens included), `gen_ai.usage.cache_read.input_tokens`,
  `gen_ai.usage.cache_creation.input_tokens` and `…output_tokens`; everything else is under
  `ordnung.*`. Every record id in the file (many are hashes of a file, a name or a sentence) is
  replaced by an HMAC with a key made for that export — a rule's public id (`zpo_692`) stays — and a
  sender's other candidates keep only their scores.
- **Time waiting for Claude** is the union of the model steps' intervals, so the pages of a photo,
  read at the same time, count once.

## Asking a question

```mermaid
sequenceDiagram
  participant U as You
  participant S as Ask service
  participant C as claude -p
  participant M as MCP (read-only)
  U->>S: "When can I cancel my phone contract?"
  S->>C: question + system prompt (tools: the ledger tools only, --ledger-only; budget cap, timeout)
  loop agent loop
    C->>M: search / get_document / list_contracts / explain_date
    M-->>C: <ordnung_record> ids, dates, verified amounts + <untrusted_document> letter text by id
  end
  S-->>U: tool trace, then "writing…" (no words of the answer yet)
  C-->>S: answer with [contract:…] [doc:…] citations
  S->>S: citations: exist + in a record part of this turn, else stripped
  S->>S: each date, time or amount: in a cited record's record part? (no citation of its own: a cited record's, whose citation is added) else unverified amount / person's words (quoted)? else left out
  S-->>U: checked answer + note + citation chips (SSE)
```

The check is a written policy (`assistant/support.py`): deterministic, linear in the answer and the
tool results (each value is looked up in hash maps of the cited records, and no pattern rescans a
run of brackets, digits or spaces; tests time one 88 KB sentence and 40,000-character bracket runs), and run
in a worker thread so a long answer never blocks the server.

The replay key carries a hash of everything Ask's tools can read (the ledger fingerprint). It is worked out
once per state of the ledger and kept per store and thread while no letter, page, to-do, contract, sender,
case, the profile, a *For taxes* choice or the household changed (`Store.ledger_token`): temporary triggers,
which live only in the open connection and never in the database file, count this connection's writes to those
tables and rows, and another connection's commit or a schema change counts as a change too. The value is the
same either way, and the tests work it out again wherever it was kept. `LEDGER_META_KEYS` (the profile, the
*For taxes* choices and the household) are the `meta` rows Ask's fingerprint reads and the ledger token watches;
a ledger with neither a choice nor a household hashes as it did before Ask read them, so the answers recorded
then still replay ([ADR 0025](decisions/0025-ask-and-the-ideas-say-whose-it-is.md)).

## My numbers and the weekly session

Two read models over the same ledger snapshot, both written policies (ADR 0007) and both read-only
apart from two `meta` moments:

- **My numbers** (`ordnung/numbers.py`, pure; `views.my_numbers`, `GET /api/numbers`). Each number a
  live letter without scam signs shows — its references, the sender's identifiers in its stored reading,
  its payment IBAN — is classified by value shape, then label words, then context (a Steuernummer is
  yours only from a tax office; an "Ausweisnummer" is an ID card only from an authority), grouped into
  About you, identity documents, call sheets and open cases, and tested with its public check-digit
  algorithm. Whose a letter is (`household.filed`) decides whose its numbers are: a letter filed for someone of
  the household puts its numbers and documents under that person (`NumbersPage.household`, read by
  `views.my_numbers` from `Ledger.household_filed`), and the page says which call-sheet numbers and cases are
  only one person's (`filed_for`) and which numbers several people's letters show (`also_for`); the label rule
  still comes first, and the addressee is never read. Ask reads it through `get_my_numbers` (one organisation or
  one section when asked, bounded by its own row caps), values in the letter-text channel (ADR 0008).
- **The weekly session** (`ordnung/secretary/week.py`; `views.weekly_session`, `GET /api/week`) arranges
  `build_agenda`, the money summary, drafts and to-dos as seven steps (and *Act now* first when
  something is overdue or due today; a snoozed to-do is listed where its date puts it) and how it ends —
  overdue, things to do today, or the next day to act (`deadlines`, ranked); `POST
  /api/week/done|dismiss` store the moment (`day|timestamp`) that the prompt policy and "new since your
  last session" read. Its *Post and keep proof* step reads a sent letter's proofs the way its proof
  overview does (`drafts.proof.missing`), its *Waiting for* step is the Waiting for page
  (`secretary.waiting.waiting_for`), and the rows it counts as overdue carry `overdue`. The facts both
  read models share with the Ideas and Ask live in `secretary/ledger.py`: `action_day`, `is_overdue`,
  `paid_at_appointment` (a fee paid on site is no transfer), `unconfirmed_reason` (a date not confirmed
  against its letter, until "The date looks right"), `Ledger.is_set_aside` (a letter with scam signs, an
  invoice a payment reminder took over, an e-mail's payment its attached bill repeats — never counted,
  listed, exported to the calendar or synced) and the identity documents' renewal windows. Every
  `Ledger` built while the database stays the same shares one load of its rows (`_RowsCache`, checked
  with `Store.commit_stamp`: `PRAGMA data_version` and the schema version on a read-only connection of
  the store's own, which every API thread compares alike, so after a change the first thread loads the
  rows once and the others take them; the rows are read on that connection too, in the same read
  transaction as the stamp, so they are never older than the stamp they are kept under; reads inside a
  transaction are loaded afresh and not kept): the
  letters (also by sender, which the scam checks read instead of one query per letter), to-dos,
  contracts and parties, and, once worked out, each letter's scam signs and reading. So a page's
  requests load the letters once.
- **The static demo** gets both from the same code: `scripts/gen_mock_numbers.py` files the mock world
  (`web/scripts/mock-world.mjs`) in a throw-away ledger and writes `web/src/mocks/data/numbers.ts`; the
  mock handlers (`web/src/mocks/numbers.ts`) only follow the visitor's changes (the session ends on the
  first of the ranked days to act still open). CI's end-to-end job
  (the one with both toolchains) checks the file is up to date (`tests/test_mock_numbers.py`).

## The rules engine for other Claude clients

The same engine that dates letters in the app is served as MCP tools that need no ledger
(`ordnung/assistant/rules_tools.py`): `compute_deadline` takes what a letter says — the extractor's
`DateSpec`, validated strictly — plus the letter's date, sender and region, and returns the date
with its receipt (steps, rule ids, citations, warnings, confidence, and hints that name a missing
argument); `german_holidays`, `add_working_days` and `check_iban` expose the calendar and the IBAN
check. Every result says it is information, not legal advice.

```mermaid
flowchart LR
  subgraph client["Claude Desktop · Claude Code"]
    M["the model reads the letter"]
  end
  subgraph rules["ordnung mcp --rules-only"]
    T["compute_deadline · german_holidays<br/>add_working_days · check_iban"] --> R["Rules engine<br/>(ordnung.rules)"]
  end
  M -->|"DateSpec + letter date + sender"| T
  T -->|"date + receipt + citations"| M
```

- `ordnung mcp --rules-only` opens no data folder, so nothing personal is exposed (a `--data-dir`
  given with it is refused, not ignored); the full `ordnung mcp --data-dir D` serves the rules tools
  next to the ledger tools. Ask's own server leaves them out (`--ledger-only`, the server in the
  diagram above): Ask quotes stored receipts and never computes a date. A rules tool's date is
  computed by code, but from a `DateSpec` the model passed — possibly read from an injected letter —
  and it has no record to cite, so it can never be Ordnung's answer under Ask's claim-level check;
  the check reads only the ledger tools' results ([ADR 0011](decisions/0011-ask-keeps-to-the-ledger.md)).
- A model, not a person, passes the facts here, so the tools check them: an arrival day — or a
  delivery day the letter states — after today is refused, an implausible one lowers confidence, a
  letter dated after today is flagged, and a result is always for the server's today — a caller's
  `today` far from it only adds that day's view (the benchmark's server, started with
  `rules_server_config(today=…)`, ignores it). Whether a sender has deemed delivery at all is the
  engine's rule, so the tools and the app agree (a company's letter counts from its arrival; for a
  kind a public body may be filed as, or a period whose own words name an administrative act, a late
  arrival never makes the date later than counting from the day a letter usually counts as delivered;
  a court is a court by its name, whatever kind the model passed it as: formal service, never a delivery
  fiction or `high`, one week at a labour court), and so
  is the warning about a holiday of only part of a Land (15 August in Bavaria) that a date is counted
  back over. A stated posting or delivery day without the letter's date cannot be checked, so the
  result says so and asks for it. Warnings are in the tools' voice (no "tell us"); what to pass is a
  hint. Next to the ledger, a letter in the ledger keeps its stored date: the full server's
  instructions say so.
- `ordnung mcp install --client claude-desktop|claude-code` adds the rules tools unless the ledger
  is asked for (`--with-ledger`, with the privacy warning first); it prints the entry and the file
  it belongs in, and `--write` merges only Ordnung's entry, backs the file up and refuses a file it
  cannot parse (`ordnung/assistant/mcp_install.py`, policy in its docstring). Installing the rules
  tools where the full server already is says so, and `--remove-ledger` takes that entry out.
- The benchmark's fourth condition runs exactly this server next to the *LLM only* prompt, to
  measure an agent with a calculator against the fixed pipeline ([evals](evals.md)).

## Paying a bill: the GiroCode

`GET /api/documents/{id}` carries one GiroCode per payment to-do, worked out on read
([ADR 0012](decisions/0012-girocode-only-for-grounded-transfers.md)): the gate
(`secretary/girocode_gate.py`) gathers the facts — the to-do's status and evidence, where the IBAN and
reference are printed (`pages.text_source`: the text layer is `verified`, an AI transcription
`model_read`), the sender's other letters, the letter's scam signs and payment reminders — and a pure
`decide()` returns either the EPC069-12 payload (`girocode.py`, pure) or a reason. "These match the
letter" (`POST /api/items/{id}/girocode/confirm`) is refused unless the gate is waiting for exactly
that comparison and the posted values are the current ones; it is stored as a `payment.checked`
activity entry naming the letter (`data.doc_id`, so deleting the letter deletes it even after the
to-do is gone). The same entries are the accounts' history: the first code to a payee and IBAN waits
for a comparison until an entry names that IBAN under that payee, from the same sender when both letters
have one (`compared_accounts()`, `known_account()`), so the history goes with its letters, and there is no migration and no change to the model-facing `PaymentDetails` schema (which would
invalidate the recorded model answers). A refusal — and a failed "Read the letter again", whose
mutation is silent for the same reason — shows in the GiroCode block (not a toast, which waits behind a
phone's sheet or covers a popover's footer), scrolled clear of the panel's sticky footer, with focus
back on its button once the answer is rendered; a refusal refetches the letter; `item.updated` events
refetch letters too, so a code follows an amount changed elsewhere. Whether a payment is a transfer at
all is `ordnung/payments.py`'s written wording policy, which the whole app shares (Today, the triggers,
the party view) and `web/src/lib/payments.ts` mirrors for the to-do's words. The web app draws the QR with `uqr` (level M, version ≤ 13,
quiet zone of four modules), dark on white in both themes. The static demo's codes are generated from
the same gate and builder (`scripts/gen_mock_girocodes.py`; a test keeps them current).

## While the browser is closed: reminders and backups

A secretary that only speaks while its tab is open doesn't do the job, and for a local-first app
the backup is the person's only copy. Both work without the browser and without a model.

```mermaid
flowchart LR
  subgraph login["At login"]
    AS["systemd user unit · LaunchAgent · Startup .cmd<br/>(written by ordnung autostart enable)"]
  end
  subgraph menu["From the app menu"]
    SC["ordnung.desktop · Ordnung.app · Ordnung.lnk<br/>(written by ordnung shortcut)"]
  end
  AS -->|"python -m ordnung serve --no-browser"| SRV["ordnung serve"]
  SC -->|"python -m ordnung serve --from-shortcut<br/>in a terminal window (none: exit 3, nothing started)"| SRV
  SRV --> TICK["Daily tick<br/>(every 15 min)"]
  TICK -->|"build_agenda (code, no model)"| NOTE["notify/desktop.py<br/>discreet: a count · full: 3 things"]
  NOTE -->|"argv / env, never a shell"| OS["notify-send · osascript · PowerShell toast"]
  TICK -->|"only what changed (opt-in)"| CAL["calendar/caldav.py<br/>the .ics events, discreet by default"]
  CAL -->|"https PUT/DELETE, password from the OS keyring"| DAV["your CalDAV calendar"]
  DB[("ordnung.db + files/ derived/ drafts/")] --> BK["backup/ — snapshot in memory → tar →<br/>AES-256-GCM chunks (key: scrypt)"]
  BK --> FILE["one .ordnung-backup file"]
  FILE -->|"ordnung restore: verify all, then swap"| DB2[("a data folder")]
```

- **The notification** is the agenda's words, not a model's: `notify/desktop.py` counts what ends
  today, what is overdue and what is due within 7 days and, in *full* mode, lists the first three —
  today's first. The tick wakes up for it at the chosen time (or a minute after start-up, when the
  desktop may still be starting), retries one the system couldn't show at its next checks (three a
  day at most) and keeps the last failure for Settings; a missing tool shows nothing. The web app's
  preview and test use the same functions (`GET /api/reminders/desktop`, `POST …/test`).
- **Start at login** (`autostart.py`) writes one entry and runs nothing; `status` reads it back
  (which folder it starts, whether it is current) for the CLI and for Settings.
- **The app-menu shortcut** (`shortcut.py`) writes one launcher and runs nothing; its `.lnk` is written
  byte by byte in the shell link format, with the target as an ID list Windows reads, without any Windows
  API. The launcher runs `serve --from-shortcut`, which never starts Ordnung unseen: it opens a running
  Ordnung in the browser, or starts
  it in a terminal window that is Ordnung (closing it stops Ordnung), or exits with 3 when there is no
  window. `state` reads the launcher back (which folder it opens, whether it runs this installation, and
  whether it is Ordnung's own) for Settings, without drawing an icon.
- **Calendar sync** (`calendar/caldav.py`, opt-in) puts the calendar file's events into the
  person's own CalDAV calendar — discreet by default — and keeps them current from the same tick:
  it remembers a digest per event it sent, so an unchanged ledger sends nothing (and reads no
  password) and a finished to-do's event is removed; once a day it asks which of its own events
  are still there and puts back missing ones. The password is in the OS keyring
  (`calendar/secrets.py`), under an account bound to this data folder's connection: a restored
  backup starts detached (`backup/restore.py` → `caldav.detached`). While a calendar is connected the "import the calendar file" Idea stays
  quiet, and "Delete everything" (`api/routes/data.py`) clears the calendar and the keyring first,
  holding calendar sync's lock so no running sync writes its record back (the events stay when another
  computer of hand-off sync sends to the same calendar). With hand-off sync, what was sent travels with
  the data under a hashed target, so a computer taking over doesn't send an event twice.
- **The backup** (`backup/`) is a pull-based stream (`BackupStream`, one step per file): the CLI
  writes it to a file atomically, the API sends it as the HTTP response while it is made. Restore is
  all or nothing (`backup/restore.py`). The format and its policies are in
  [ADR 0013](decisions/0013-backups-and-reminders-outside-the-browser.md).
- **The backup reminder** (`backup/reminder.py`, a written policy) works out on read the newest copy kept
  elsewhere: the privacy-log row of a backup made here (the web download, and `ordnung backup`, which writes
  its row with plain SQLite and never into a newer database), the row a restore writes with the backup's own
  date, or hand-off sync's last save while this computer saves into the folder or stands by.
  `GET /api/backup` returns it (`BackupInfo.last_copy`); `GET /api/week` and `POST /api/week/done|dismiss`
  add it (`WeeklySession.backup`) only when it is time — letters, not the demo, no copy within 30 days —
  while `views.weekly_session` stays as it is. Both rows stay on their computer
  (`sync.LOCAL_ACTIVITY_KINDS`), and the reminder is never an Idea, so the daily note and the weekly Ideas
  review send the model nothing new. `ordnung doctor` adds two rows that only warn: `backup`, and
  `disk_encryption` (`encryption.py`: `fdesetup` on macOS, `findmnt` and `lsblk` on Linux, argument lists
  with a timeout; no row on other systems: on Windows, Microsoft documents BitLocker's status only through
  interfaces that need administrator rights).

## Moving between computers: hand-off sync

People with a laptop and a desktop want one Ordnung on both, and most already run a file-sync tool. Such a
tool delivers late, out of order and in pieces, keeps conflict copies, and sees everything it carries.
So Ordnung is **in use on one computer at a time**, writes only ciphertext into the synced folder, never
merges records, and never replaces the person's data unless the incoming copy provably holds every change
of theirs — or they chose, and a kept copy was written first
([ADR 0018](decisions/0018-hand-off-sync-through-a-folder-you-already-sync.md); policy in
`ordnung/sync/__init__.py`).

```mermaid
sequenceDiagram
  autonumber
  participant L as Laptop (in use)
  participant F as Sync folder (both copies, kept in step by the sync tool)
  participant D as Desktop (standing by)

  Note over L: a person's change bumps the person counter in its own transaction
  L->>L: snapshot in memory → scrub what stays on this computer → digest
  L->>F: objects the folder lacks (sealed, content-named, fsynced)
  L->>F: manifest, then its head (the rename is the commit point)
  F-->>D: delivered late, in any order, maybe in pieces
  D->>F: scan: decrypt every head; verify each new object as it arrives
  D->>D: "Use Ordnung here": decide (pure) → wait until everything has arrived
  D->>D: stage + verify outside the live data (writes still allowed)
  D->>D: fence writes · drain background work · decide again
  D->>D: kept copy (only if the person's data would be lost) → journal
  D->>D: place files → replace the database in one transaction → prune
  D->>F: claim: epoch + 1 in its own head (nothing else uploaded)
  F-->>L: the laptop sees the higher epoch and stands by
```

| | What decides it |
|---|---|
| **Who is in use** (the lease) | The head with the highest `(epoch, computer id)`. "Use Ordnung here" claims epoch + 1. Silence never ends a lease, and taking over is always allowed: content decisions never depend on it |
| **Whose content is newer** (lineage) | Each version records the ranges of person numbers it contains, per computer, and the ranges a choice dropped. `behind` = the other version covers this one; `ahead` = this one covers the other; otherwise **diverged** — a person change on each side: the person is asked once which computer's Ordnung to keep (two answers given apart are asked about once more, and the answer given then stands: the changes it keeps again are numbered anew). Background work never makes a version newer, so it never causes a question |
| **A change that arrives late** | Brought in quietly when the incoming version contains everything the local data has; asked about otherwise; never dropped |
| **Clocks** | Never compared between computers. Timers are each computer's monotonic clock; wall-clock times are only shown, labelled with whose clock |
| **A local database that went back in time** | Counters raised to what the folder shows at start; a database older than this computer's last save is a rollback: a kept copy, then that save brought back |

The engine (`sync/engine.py`) is blocking and shared by the server's agent and the CLI; `sync/decide.py`
is pure. Every file-system call into the folder and the data folder goes through an injectable `FsOps`,
which is how the crash, power-cut and sync-tool tests reach every byte and every rename.

## The web app

The app in `web/` is React and TypeScript, built with Vite; `ordnung serve` serves the build committed in
`src/ordnung/web/dist` (`make build-web`), so an install needs no Node.

- **Layout.** `web/src/app/` is the shell: the routes (`web/src/app/router.tsx`), the providers, the query client and
  the screens for an error or a server that isn't running. `web/src/pages/` has one component per route,
  `web/src/features/` the parts of the screens by subject (`web/src/features/today/`, `web/src/features/document/`, …),
  and `web/src/components/ui/` the shared pieces, most of them shown on one page at `/dev/ui`. `web/src/lib/`,
  `web/src/api/` and `web/src/components/ui/` never import a feature, a page or the shell, and only
  `web/src/main.tsx` loads `web/src/mocks/` (`web/eslint.config.js`).
- **Data.** `web/src/api/endpoints.ts` has one typed function per route. Their paths, parameters and answers come from
  `web/src/api/schema.d.ts`, which `make openapi` generates from the FastAPI app through `web/openapi.json`, so a
  route the backend renames fails `tsc`. Components read through the TanStack Query hooks of
  `web/src/api/hooks.ts`, keyed by `qk`; a change refreshes what it affects (`invalidateLedger` for anything in the
  ledger). Every request is tried even while the browser says it is offline, since Ordnung runs on the computer or the
  home network (`networkMode: "always"` in `web/src/app/queryClient.ts`); coming back online refetches what is
  stale. One `EventSource` on `/api/events` (`web/src/api/sse.ts`, `useEventsConnection` in the shell) refreshes the
  same keys when the server reports a change, and everything ledger-related after a reconnect.
- **Mocks.** `web/src/mocks/` answers `/api/*` in the browser (`createMockServer` in `web/src/mocks/server.ts`),
  in memory, from a sample life of the same person written by hand in `web/src/mocks/data/`: not the recorded
  demo's data, with letters and amounts of its own, as the app's banner says. Vitest tests that need the API run
  against it (`web/src/test/mockFetch.ts`), and a build with `VITE_STATIC_DEMO=1` uses it always, with hash routes:
  that is the online demo (`.github/workflows/demo.yml`). Only builds that carry it can turn it on with `?mock=1`: the
  dev server, Vitest and a `VITE_MOCKS=1` build (the capture script's). The released build leaves it out, so
  `?mock=` means nothing there (`__ORDNUNG_MOCKS__` in `web/vite.config.ts`; `tests/test_web_build.py` checks the
  committed build). Where its letters need what
  Ordnung's own code computes (a court order's dates, advice, GiroCodes, My numbers), the data is generated by that
  code (`scripts/gen_mock_high_stakes.py`, `scripts/gen_mock_advice.py`, `scripts/gen_mock_girocodes.py`,
  `scripts/gen_mock_numbers.py`).
- **Contract.** `web/src/api/contract.test.ts` calls every function of `web/src/api/endpoints.ts` against the mocks and
  checks each request and each mock answer against `web/openapi.json`, strictly: a mock that adds or drops a field
  fails, and so do an API operation the web app doesn't use (unless it is listed as not needed) and a function of
  `web/src/api/endpoints.ts` or a hook of `web/src/api/hooks.ts` that only a test calls.
- **End to end.** `web/playwright.config.ts` runs its projects in order, in one worker: first those against
  `ordnung demo` (the tour, every page, the layout sweep, the layout guards and a few more), one on the evaluation
  report's page, then `real-app` (`web/e2e/real-app-*.spec.ts`) against `ordnung serve` with the fake `claude` of
  `tests/fake_claude.py`. `E2E_GROUP` (`web/e2e/env.ts`) runs one group of those projects, in the same order, on
  fresh servers of its own; CI runs the groups side by side. `web/scripts/ui-audit.mjs` (`make ui-audit`) screenshots every state in its catalog at five
  widths in both themes and probes each capture (sideways scrolling, clipped text, small or covered targets, focus;
  axe at two of the widths).

## Data model (simplified)

```mermaid
erDiagram
  PARTY ||--o{ DOCUMENT : sends
  PARTY ||--o{ CONTRACT : "has"
  PARTY ||--o{ CASE : "threads"
  CASE ||--o{ DOCUMENT : groups
  DOCUMENT ||--o{ PAGE : has
  DOCUMENT ||--o{ ITEM : "creates (slot_key)"
  CONTRACT ||--o{ ITEM : "milestones"
  ITEM }o--o{ SUGGESTION : "referenced by"
  DOCUMENT ||--o{ DRAFT : "answered by"
  DRAFT ||--o{ PROOF : "proof of sending"
  PROOF }o--|| DOCUMENT : "file (source=proof, private)"
  PARTY ||--o{ CALL_NOTE : "phone calls"
  CASE ||--o{ CALL_NOTE : "in thread"
  DRAFT {
    string status "draft|final|sent"
    string tracking_number "checked S10 / online stamp / 12 digits"
    json sent_profile "sender as the PDF showed it when sent"
    date answered_on "the person's word"
    string answer_doc_id "the letter they named"
  }
  PROOF {
    string kind "posting_receipt|delivery_record|..."
    date on_date "the day it shows (optional)"
  }
  CALL_NOTE {
    date called_on
    string promise
    date promise_due "waited for"
  }
  DOCUMENT ||--o{ TRACE_SPAN : "read as (per reading)"
  DOCUMENT {
    string id "doc_ + sha256"
    string kind
    json remedy
    json payment
    bool hidden_text
  }
  ITEM {
    string kind "deadline|payment|appointment|task|expiry"
    date due_date
    date send_by
    json date_spec "what the letter says"
    json computation "receipt: steps, citations, confidence"
    json evidence "quote, page, boxes, grounding"
    bool user_modified
  }
  CONTRACT {
    string regime "bgb309_new|tkg56|vvg11|..."
    json computed "term end, cancel_by, send_by, safe date"
  }
```

IDs are content-derived (`doc_` from the file hash, `itm_` from document + slot, `pty_` from the
normalised name), so re-processing is idempotent and recorded demo outputs stay valid.

**After a letter is sent** (SPEC § 11): `drafts/tracking.py` checks tracking numbers,
`drafts/proof.py` is the written policy (what each proof shows, what is missing, the timeline, what
counts as an answer), `drafts/sent.py` stores proofs and makes the Nachweis (`drafts/pdf.py`
`render_nachweis`), `secretary/waiting.py` works out *Waiting for* on read and `secretary/calls.py`
keeps call notes. Proof files are documents with `source="proof"` and *Keep private* on: the Store
leaves them out of letter lists and counts in SQL, and the ledger never sees them. Whether a file
already in Ordnung was given to a model is `Store.given_to_model` (it was read, a logged call that
started — one whose CLI never started carried nothing —, a cached answer or a transcribed page), never
the document's status — the letter page's *Not sent to Claude* reads it too; removing a proof deletes
its file for good
([ADR 0014](decisions/0014-proof-files-are-deleted-for-good.md)).

**Who a letter is for** (`secretary/addressee.py`, a written policy) is worked out on read for the letter's
page (`DocumentDetail.addressed_to`) from the addressee its stored reading names, and shown only when that
isn't the profile's person; `Document`, the letter list and what Ask reads stay as they are. A letter can go
out in that name when the person chooses it (`POST /api/drafts` `sender_name`): its sender block, signature,
PDF author and Nachweis use it, `drafts.sent_profile` keeps it (only the name until the letter is sent), and
code never adds it to the draft request, so the draft's cache key is unchanged (the related letter's title
and summary, sent as read, often name the person or the addressee).

**Your household** (`secretary/household.py`, a written policy;
[ADR 0023](decisions/0023-letters-for-your-household-are-suggested-never-filed.md)) builds on it. The person
lists the people whose letters come to them too in one `meta` row (`household`: the people with `hhm_` ids,
whether each signs, and letter id → person or `"me"`), edited in Settings through `PUT /api/household`
(computer-only, from the list's `version`) and filed through `PATCH /api/household`, each in one `Store.tx()`.
The letter's page (`LetterDetail.household`, a `LetterFor`) and `GET /api/household` work out on read who
each letter is for: its filing, else the one person its addressee names alone by step 1's comparison
(`addressee.names_alone`; the household's view reads every addressee with `Store.recipient_names()`, in one
query). Only the person's press files a letter; a removed person's filings and a letter in the trash stay
dormant, a purge removes the letter's filing in its transaction, and the daily check drops filings of letters
deleted on a computer still on 0.2.0. Writes publish
`profile.updated` (the events are listed in `models.py`) and refresh the Ideas. `Document` and the profile stay as
they are, and nothing of the household reaches a prompt or a draft request. Since
[ADR 0025](decisions/0025-ask-and-the-ideas-say-whose-it-is.md), whose a letter is (`household.filed`: a link to
someone still in the list, the letter outside the trash; `Ledger.household_filed` per Ledger) is said where the
person sees it and where Ask reads it: My numbers groups the numbers by person, Ask's tools read the household
only through `household.ask_view` and `Ledger.household_filed`, the rule Ideas name the person
(`triggers.named`), and the calendar file, *With details* calendar sync and the *With details* notification put
the name in front of a to-do; dates and to-dos stay the person's to act on. The Inbox's *Whose letters* choice,
the person tags on Inbox and Today rows and the Timeline's *For Alex Rivera ·* are the web app's
(`features/household/`, `features/timeline/`); the composer offers a person's name, as typed in Settings, for a
letter filed for someone who signs.

**A scanner's text** (the invisible text of a "searchable PDF") is kept apart from everything a reading uses
([ADR 0020](decisions/0020-a-scanner-s-text-is-for-finding-not-reading.md)). The text stage returns it beside
the pages (`ingest/text.py` `read_pdf_text` → `PdfText.scan_text`; `PageText` has no field for it, and
`extract_pdf_pages`, the benchmark's input, returns the pages as before) and keeps it in
`derived/<doc>/scan-text.json` (`db/scan_text.py`, the file format; only `db/store.py` imports it). The letter
search (`GET /api/documents?q=`) ORs in the letters `Store.scan_text_matches` finds on pages without text of
their own (`list_documents(also_ids=…)`; the default leaves the list as it was) and builds `DocumentRow`
rows with `found_in` in the route — the store keeps returning `Document`, so Ask's ledger fingerprint is
unchanged. `Store.search` (Ask's), the FTS tables, `pages`, prompts and the evidence checks never read the file.
It lives with the page images, so hand-off sync and backups carry it and deleting the letter deletes it; the
worker reads a waiting letter's own text at once (never one Claude has read: its pages keep Claude's words),
catches up older scans in the background, and keeps only the scanner text of pages without text of their own.

**Text in pictures** (optional, [ADR 0024](decisions/0024-words-ordnung-reads-in-a-picture-are-for-finding-not-reading.md))
gives the photos and scans Claude isn't reading (kept private or held, waiting for Claude, failed) the same kind
of search-only text, read by Tesseract, a program the person installs. `ingest/ocr.py` is the engine: `find` looks
for a usable Tesseract (4.1 or newer, with German and/or English; the `PATH` first, skipping empty, `.` and
relative entries so the current folder never counts, then each system's install folders), `page_picture` draws
one page as a grayscale PNG (intake's bounded decoder for a photo, PDFium under its lock for a PDF; at most
2400 px and 300 dpi, never enlarged), and `recognise` runs Tesseract on it with a fixed argument list and no
shell, the PNG on stdin, one thread at low priority in a private temporary folder, polled every 0.25 s and
killed after 120 s or when the worker stops. Only `ingest/worker.py` and `doctor.py` import it. The worker's
loop waits 30 seconds after the worker starts, as the scanner text's catch-up does, looks for Tesseract once (one
installed later counts from the next start, or once the switch is turned on again), then reads one page at a time,
newest letter first; it is woken
when a reading ends (`_job_finished`) and looks again every five minutes, and a page Tesseract fails on waits
for the next start. The store keeps the words in `derived/<doc>/picture-text.json` (`db/scan_text.py`'s
format, `name=PICTURE_NAME`; the store alone reads and writes it): `picture_text_due` lists the pages,
`write_picture_text` checks again in a transaction that Claude still isn't reading the letter and the page still
has no text of its own or a scanner's, `picture_text_matches` and
`picture_text_pages` serve the letter routes (`found_in="picture_text"`, `LetterDetail.picture_text_pages`,
both route-local), and `forget_scan_text_once_read`, which the text stage calls after Claude's reading, removes a
page's picture text too. It is off when the person turns it off in Settings → Data (`AppSettings.read_picture_text`,
which travels with hand-off sync) or `ORDNUNG_OCR=off` (`config.ocr_turned_off`, read on every call) says so, and
the variable wins (`config.picture_text_off`): Tesseract isn't started, the routes ignore the file at once, and the
worker removes every such file when it starts (`forget_all_picture_text`). A save of the switch tells the worker
(`IngestWorker.picture_text_changed`, under a lock, so saves made together leave one loop): off stops the reading
under way, ends the loop and removes the files; on starts the loop at once and looks for Tesseract afresh.
`Health.picture_text` (`doctor.picture_text_status`) is the card's line. `ordnung doctor`'s *Text in pictures* row looks for
Tesseract again on each run. No database row is written, so Ask's fingerprint, the ledger token and the
benchmark's inputs stay as they were.

**Export letters** (`letters_zip.py`, `GET /api/documents.zip` in `api/routes/export.py`) is a pure read: one
snapshot of the letters (`plan`), then a pull-based ZIP stream (`LettersZip`, one chunk of one file in memory,
ZIP64 when the sizes need it) with names made safe per part (`safe_component`) and `index.csv` guarded against
spreadsheet formulas. It writes nothing — not even a privacy-log row, so it needs no place in hand-off sync's
fence — and is computer-only (`NEVER_ON_PHONE`, and `require_computer` in the route). The web app's export
dialog counts with the same rules (`web/src/features/export/selection.ts`; both test suites read
`selection-cases.json`). The **tax year** page and the tax-season Idea file a letter by `ledger.letter_day`
(the date printed on it, else the day it arrived), which no table stores; the Inbox's year choice files letters
the same way, in the browser.

**For taxes** is the person's own choice over Claude's mark: `secretary/tax_choice.py`'s `for_taxes` decides
(the choice if there is one, else `Document.tax_relevant`). A reading writes `tax_relevant`, so *Read again*
would overwrite a choice kept there; the choices are a `meta` row instead (`tax_choices`, letter id →
`true`/`false`, no row while there are none), not a column: no migration, so a computer still on 0.2.0 keeps
taking synced versions and backups, and `Document`, which Ask's fingerprint hashes, stays as it is.
`PATCH /api/documents/{id}` with `tax_choice` writes it (`Store.set_tax_choice`, one transaction) without
touching the letter's row, then refreshes the Ideas; the letter's page (`LetterDetail`), the list's rows and
the records copy (`LetterRecord`) carry it. The Tax year page, the export dialog and `letters_zip`, the
tax-season Idea and the weekly session's "Keep it with your tax papers" follow `for_taxes` (the web app's
`forTaxes`, held to it by `selection-cases.json`). `Ledger.tax_choices` is read lazily: of Ask's tools only
`get_document` reads it, and so does the weekly review's snapshot. Ask's `get_document` and the weekly review's
snapshot for *Weekly Ideas* follow it too, for the letters they may read
([ADR 0025](decisions/0025-ask-and-the-ideas-say-whose-it-is.md)); the tax-season Idea, whose title is among the
snapshot's open Ideas, follows the choice.

**The moving checklist** (`secretary/moving.py`, the `moved_house` Idea rule) runs only once the person has
said they moved: `Profile.moved_on` and `Profile.old_address` are two keys of the profile JSON, set through
`PUT /api/profile` (a day in the last six months or the next three), whose change refreshes the Ideas
([ADR 0021](decisions/0021-a-move-is-said-never-guessed.md)). It reads the ledger's shared rows and the sent
letters once per run, and its rows are ordinary Ideas — ticked through `PATCH /api/suggestions/{id}`, gone
when their fingerprint (which holds the move's day) is no longer produced — so it adds no route, column or
migration. Today shows them as their own card, and the web app's `ideaHref` sends a row's *Write the letter*
to the new-address letter to that organisation.

**Migrations** (`db/migrate.py`): numbered SQL files — 0001 the v1 schema, 0002 proof of sending and
call notes, 0003 reading traces, 0004 a contract's notice day and a fixed-term job's early notice, 0005
the statutory notice periods a contract names, numbered without a gap when they ship — applied once each and recorded
in `schema_migrations`, so work merged in any order (a lower number after a higher one) still reaches
every database. A ledger that records a different migration under one of the numbers (a development
build from before a renumbering) is refused with the reason, never migrated on a guess.

## Concurrency model

- **One process.** FastAPI (uvicorn) runs the API, the ingest worker, the daily tick and the folder
  watcher on one asyncio loop; CPU-heavy work (PDF text, rendering, listing and reading the watched
  folder) runs in threads (`asyncio.to_thread`); `watchfiles` waits for changes in its own thread.
  `ordnung serve` runs uvicorn on the plain asyncio loop, not uvloop: uvloop runs Python in the child
  it forks to start `claude`, where closing the other threads' SQLite connections could freeze the
  server.
- **Up to two listeners on that loop.** With phone access on, `phone/access.py` runs a second
  `uvicorn.Server` for the same app object on the same loop (HTTPS, one home-network address, at most
  128 connections). It is started with `startup()` and stopped with `shutdown()` — never `serve()` or
  `run()`, which would install their own SIGINT and SIGTERM handlers and let sse-starlette's
  process-wide shutdown watcher bind to it — and sse-starlette's `AppStatus.should_exit` is never set
  (it would end the computer's streams too). Its lifespan is off, so there is still one worker, one
  tick and one folder watcher; the computer listener's lifespan stops phone access first. Starting and
  stopping are serialised under one lock; certificates, address discovery and the record are worked on
  in threads, and the record has one writer, so a "last used" write can never bring back a phone removed
  meanwhile. Removing a phone or turning phone access off cancels only that phone's live streams
  (`/api/events`, Ask) and tells an upload still arriving that the client went away; every other
  request finishes, because cancelling one that waits inside the ledger lock would let a second writer
  in while its thread still writes. A request is in flight from the gate's first check (so a stop waits
  for it), and one that isn't a stream runs shielded from the listener's own stop, which cancels what
  outlasts its wait.
- **Compressed answers** (`api/compress.py`,
  [ADR 0022](decisions/0022-compressed-answers-and-a-lighter-letter-list.md)). Ordnung's own ASGI middleware is
  the outermost middleware on both listeners (then the security checks or the phone's gate, then sync's gate),
  so it sees every header they and the routes add, and they keep seeing plain messages. It decides on an
  answer's start: only a `200` JSON answer to a `GET` that takes gzip, without a cookie, a download's or a
  file's headers, is held until its body shows that gzip is worth it; anything else, a live stream first of
  all, passes at once. A body from 128 KiB is compressed in a thread (`asyncio.to_thread`). The web app's text
  files are gzipped once and kept in memory, per file and version. Starlette's `GZipMiddleware` isn't used: at
  the oldest Starlette Ordnung supports, it compresses 206 answers and files and holds a stream's headers back.
- **SQLite:** one connection per thread, WAL, `BEGIN IMMEDIATE` write transactions (re-entrant via
  savepoints). Linking + planning for a document happen in one transaction under a ledger lock, so
  two letters from the same new sender can't create duplicate parties.
- **Model calls:** two lanes — *interactive* (Ask, letters, brief) never waits behind *background*
  (transcribe, extract, review) — each bounded by a semaphore.
- **CLI + server:** if a server is running for the data directory, the CLI talks to its API;
  otherwise it takes an exclusive data-dir lock and runs in-process.
- **In use or standing by** (hand-off sync, opt-in). The sync agent (`sync/agent.py`, an `ApiState` field)
  serialises every sync operation under one lock and runs the folder's blocking work in one thread of its
  own, with a timeout on every folder operation, so a hung network share never holds up the event loop. On
  a standing-by computer the worker, the tick, the folder watcher and calendar sync are stopped, and the
  gate (`sync/gate.py`, a pure ASGI middleware inside `SecurityMiddleware`, so both listeners pass it)
  refuses every write before a handler runs. Replacing the data is two-phase: the version is staged with
  writes allowed; then the gate fences writes and waits for the requests already admitted on both listeners,
  background work stops and its threads (readings, triggers, calendar runs, renders — one drainable
  executor) drain, the decision is taken again, and only then the database is replaced through SQLite's
  backup API in one transaction under the ledger lock, while open read-only readers (`--with-ledger`
  MCP clients) keep their old snapshot. `ordnung sync` without a server holds the data-dir lock for an
  in-process take-over. Every person write bumps the person counter in its own transaction (`PERSON_WRITE`,
  a context variable set by the gate, the watched folder and the CLI), so a save counts exactly what its
  snapshot holds.

## Testing strategy

| Layer | How it is tested |
|---|---|
| Tests | Backend tests, including Hypothesis property tests of the rules engine, a fake `claude` executable for the CLI layer and API contract tests; Vitest tests; Playwright tests over the real demo and the real app with a fake Claude (and an emulated phone paired over HTTPS, and a second real app taking Ordnung over through a simulated sync tool), with axe accessibility checks in light and dark mode |
| Rules engine | Worked examples from verified legal research (with sources), external golden cases, Hypothesis property tests, branch coverage |
| Text & verification | Generated PDFs (rotated pages, CropBox offsets, hidden text, scans), exact-digit and consistency rules |
| Store | CRUD round-trips, search escaping, idempotent upserts, purge-on-delete, concurrency, migrations |
| Pipeline & services | `FakeBackend` scripted model outputs end-to-end through the real pipeline |
| Watched folder & attachments | A real temporary folder with short timings: settling, ignored files, symlinks, once-only pickup across restarts and deletions, held by default, auto-read, restarts, a missing folder, the folder left untouched; crafted e-mails for the attachment policy, and e-mailed bills end to end (one thread, limits, privacy inherited) |
| Outlook files | A compound-file writer and `.msg` builder in the tests, so no binary sample is needed: round trips, the same copy from the same file, headers, texts, attachments, every refusal, hostile files within time and memory limits and a Hypothesis fuzz (`tests/test_outlook.py`); every way in, and a `.msg` holding a PDF no longer called a broken PDF (`tests/test_outlook_intake.py`); one fictional `.msg` written by `scripts/make_msg_fixture.py` for the real app |
| Compressed answers and the letter list | Each rule of the compression middleware on both listeners' harnesses: JSON compressed; streams, downloads, files, range requests, cookies, writes and small answers not; `Vary` (`tests/test_compress.py`); on the real app, scripts and JSON gzipped, `/api/events` starting at once, a PDF range request answered 206 and downloads byte for byte (`web/e2e/real-app-compression.spec.ts`). The list's rows checked against `Document` minus the five fields, the strict mock contract refusing any of them, a size budget at 400 letters, and every screen that lists letters shown from the lighter rows with the records copy keeping each letter's explanation (`web/e2e/letter-list-rows.spec.ts`) |
| For taxes and the household | The two `meta` rows in the store: set, clear, an unchanged value writing nothing, an unreadable row, a purge dropping the letter from both and the trash keeping both (`tests/test_store_choices.py`); the person's choice over Claude's mark, kept through *Read again* both ways with Claude asked byte for byte the same, and Ask's `get_document`, the weekly review, the fingerprint and the ledger token following it only when there is one (`tests/test_tax_choice.py`); the household's policy (`tests/test_household.py`) and API (`tests/test_api_household.py`), held to the static demo's port by shared vectors (`tests/test_household_vectors.py` reads `web/src/mocks/householdVectors.json`); the For taxes toggle, its toast and Undo at phone and desktop widths with axe (`web/e2e/tax-toggle-layout.spec.ts`); on the real app, a letter marked on its page going into the tax ZIP and Undo taking it out (`web/e2e/real-app-export.spec.ts`), and a letter filed for someone, with Undo, leaving no trace once deleted for good (`web/e2e/real-app-household.spec.ts`). Whose it is (ADR 0025): the rule, `ask_view` and `Ledger.household_filed` (`tests/test_household_whose.py`); My numbers per person, the page as before without a household (`tests/test_numbers_household.py`, `web/e2e/numbers-household-layout.spec.ts`); Ask's tools, byte for byte as before without a household or a choice, with the texts stored at the base (`tests/test_mcp_server.py`, `tests/data/ask_tools_at_e2_base.json`); the Ideas renamed in place and refreshed on household writes (`tests/test_household_ideas.py`, `tests/test_triggers.py`) |
| Text in pictures | The engine against a fake Tesseract (`tests/fake_tesseract.py`, run through `Tesseract.launcher`, so on macOS and Windows too): where it is looked for on each system, versions and languages, one thread at low priority, the private temporary folder, the time limit and the stop killing it, errors that never carry what it printed, and the page pictures; the installed Tesseract reading a scan and a photo where CI installs it (`tests/test_ocr.py`); which letters are due, the search and the letter's page, the words going once Claude reads a page, and the off switch (`tests/test_picture_text.py`); Ask, its fingerprint and the demo never seeing them (`tests/test_picture_text_ask.py`); the worker's loop, wake and stop (`tests/test_worker_pictures.py`); the doctor's row on each system (`tests/test_doctor_pictures.py`); the Settings switch, the variable winning and the worker turned off and on, quickly too, leaving one loop (`tests/test_picture_text_switch.py`, `web/e2e/settings-picture-text-layout.spec.ts`, `web/e2e/real-app-picture-switch.spec.ts`), and the setting kept through a pull from 0.3.0 (`tests/test_sync_scrub.py`); on the real app with a real Tesseract, a photo kept private found by its words, marked not checked and never shown (`web/e2e/real-app-pictures.spec.ts`), its photo drawn by `scripts/make_photo_fixture.py` and checked by `tests/test_photo_fixture.py` |
| Traces | The tracer's keys, ids and layouts; the span tree of a text letter and a photo letter through the pipeline; the repair link and outcomes; that no letter text reaches a span; delete-means-delete; the API, the comparison, `ordnung trace` and the OTLP export; migration 0003 on an empty database and the demo's |
| CLI subprocess layer | A fake `claude` executable replaying captured CLI outputs (errors, timeouts, huge lines); weekly, the real Claude Code, installed fresh and never signed in, must take every flag Ordnung passes and send no file a defused "@" names to a local stand-in for the API (`scripts/check_claude_flags.py`) |
| Demo | `ordnung demo --check`: rebuild twice with strict replay → zero misses, identical dumps, all references resolve |
| Web app | Vitest units; Playwright over the real demo (tour, pages, layout guards) with axe accessibility checks in light and dark mode, and a layout sweep of every page and key state at 320–1920 px (`web/e2e/layout-sweep.spec.ts`) with the UI audit's probes (`make ui-audit` runs the full audit: screenshots of every state at five widths in both themes); and a `real-app` project against `ordnung serve` with a fake `claude` (`web/e2e/real-app-*.spec.ts`: what the demo can't show, such as a letter you add being read and its date reaching the calendar file, or a letter deleted for good being gone) |
| UI audit | A UI audit harness ([`web/scripts/ui-audit.mjs`](../web/scripts/ui-audit.mjs)) screenshots every screen and state at five widths from 320 to 1920 px in both themes and probes for sideways scrolling, text cut off, small or covered targets, invisible focus and axe (WCAG 2.2 AA) violations. A layout sweep of every page and key state ([`web/e2e/layout-sweep.spec.ts`](../web/e2e/layout-sweep.spec.ts)) runs its layout probes and axe in CI; hand-off sync's standing-by screen, which only two real computers show, is checked at 320 px in their story ([`web/e2e/real-app-sync.spec.ts`](../web/e2e/real-app-sync.spec.ts)) |
| Model quality | The benchmark in [evals](evals.md), recomputed deterministically in CI from recorded outputs, with a gate on each replayed split |
| MCP tools and install | In-memory MCP client and a real stdio handshake (`python -m ordnung mcp --rules-only`); config merge, backup and refusal in temporary home folders |
| Ask | Unit tests of the two channels and the claim policy (incl. injected dates and ids), and the demo's recorded answers replayed by `ordnung demo --check`; 0.4.0's Ask benchmark is [kept at commit `46af6ec8`](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/docs/evals-ask.md) |
| Backup and restore | Byte-for-byte round trips with equal row counts (a seeded ledger and the whole demo life), every byte flipped, chunks cut, swapped, appended or taken from another backup, hostile header parameters, a Hypothesis round-trip-and-flip property, hostile archives inside validly encrypted files (`..`, absolute names, links, duplicates, extras, a damaged or newer database), and the restore policy (free folder, `--force` moves aside, a held lock, a failed swap); a write only in the WAL; every file written through a binary descriptor, and a restored file whose size on disk differs refused; links named, not silently skipped |
| Reminders outside the browser | Notification text in both modes from seeded agendas (discreet never names a title, party or amount), argv/env per system with hostile titles, the once-a-day policy and the tick; autostart entries per system written into temporary home folders, quoting of awkward paths, status and removal; app-menu launchers per system written into temporary home folders (the `.desktop` `Exec` quoting, the Mac bundle's scripts, the `.lnk` bytes read back by a parser in the tests), the mark that keeps a launcher Ordnung didn't write, and `serve --from-shortcut` without a terminal starting nothing |
| Phone access | The allow-list against the app's OpenAPI operations (every operation classified, `NEVER_ON_PHONE` kept apart, the `x-ordnung-phone` marks); the gate over ASGI with a phone's client address and Host (home network, exact Host, Fetch-Metadata and `Origin`, dot segments, body limits before and after sign-in — a chunked or oversized pairing request refused after reading at most 1 KiB —, the session token meaning nothing there, every computer-only operation refused, per-phone limits, attribution, and removal during a write inside the ledger lock letting no second writer in); the certificates with the `cryptography` verifier and OpenSSL (the authority accepts its one address and refuses the router's, another network's and any name); pairing (one answer for every wrong code, tries per device and in all, a reused code, check words, platform labels); interface choice without tunnels and the client check; masking; and the real listener on a loopback address next to the computer's, with real TLS and sockets (one lifespan, signal handlers and sse-starlette untouched, removal ending a stream at once, turning off within the graceful stop, a busy port and a missing address as problems) — not marked slow, so the lowest-versions job runs it on uvicorn's floor. Playwright pairs an emulated phone (Chromium with a phone's viewport and touch, HTTPS with the certificate warning accepted) with the real app, uses it, checks its refusals, removes it and turns phone access off (`web/e2e/real-app-phone.spec.ts`); no test runs on a physical phone |
| Hand-off sync | Pure units for the format (sealing and opening at every chunk boundary, `sealed_size` and Padmé golden values, every byte tampered, names keyed per folder), the lineage algebra and every decision row, with generated histories; a crash at every byte and every file operation of save, pull and claim, and a power cut that drops every unsynced write (`CrashingFs`, `PowerCutFs`), each followed by a restart that must find both sides usable; a sync-tool simulator delivering late, out of order, in pieces, rolled back, with conflict copies and online-only placeholders; a Hypothesis model of two computers (person and background edits, saves, take-overs, choices, crashes, clock jumps) in which no person change is ever lost; a subprocess killed during the database apply (`slow`); the gate over every API route on a standing-by server, phone listener included; the status reading no secret. Playwright runs the story with two real `ordnung serve` processes on one machine, a file-backed test keyring and a played sync tool (`web/e2e/real-app-sync.spec.ts`: set up, join, stand by, take over, a choice, a kept copy, no readable byte in either copy of the folder). Not yet run against a real Nextcloud, Syncthing or iCloud Drive folder on two physical computers |
| Calendar sync | A small fake CalDAV server (in-process and on a loopback socket) that checks the password, one event per resource and UID conflicts: discreet events never carry a title, name or amount; only changed events are sent, only Ordnung's own removed; discovery (well-known, principal, calendar home, another https host); every refusal (password, not a calendar, tasks only, redirects, DTDs, oversized answers, TLS, the network); the pause after a refused password; the password never in the data folder; the keyring adapter with an in-memory backend; events deleted from the calendar put back by the daily check; a backup restored next to the original, or on a new computer after the old one was wiped; addresses in a server's answer that can't be read |
| CI gates | ruff, mypy (strict, on the package, the benchmark code and the scripts), ESLint, `tsc`, the backend tests on Python 3.11, 3.12, 3.13 and 3.14 (3.11 with the lowest supported versions, the others with the versions pinned in constraints.txt; weekly, 3.14 with the newest), Vitest on Node 22, line and branch coverage floors (100 % for the rules engine; the whole package, hand-off sync and phone access each a little under what they measure), `ordnung demo --check`, the benchmark of reading letters replayed with no model calls at its numbers on the test and dev splits and on read 1 of each split earlier runs held out (holdout to holdout4 and newkinds, retired: Ordnung alone), the evaluation's README block, report and chart checked against the protocol and the results files (`python -m evals.summary --check`), the end-to-end suite over the demo and the real app, the built wheel installed and run, a dependency audit (pip-audit, npm audit), a check that the committed web build matches its sources, the wheel and the tests of the code that differs per system on Windows, and, weekly (`weekly.yml`), the same on macOS, that the rules were checked against the law in the last 90 days, and that Claude Code, installed fresh (the newest, and 2.1.0), still takes every flag Ordnung passes |
