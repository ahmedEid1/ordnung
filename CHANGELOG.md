# Changelog

What changed in each version of Ordnung, newest first. `ordnung --version` shows the one you have, and
[Updating](docs/guide.md#updating) says how to get the newest.

## Unreleased

### Added

- **The dates of a letter's one-off to-dos are checked twice.** After Ordnung has worked them out, Claude works each one
  out again on its own, without seeing Ordnung's. When it gets another one, the to-do keeps the earlier date (an
  appointment Ordnung's) and says "Please check": it names both dates and Claude's reason, and one tap says which is right. This costs 2 to 5 cents more per
  letter (API-equivalent) and some seconds; *Settings → AI & models → Check every date twice* turns it off (ADR 0026).
- **An operating-cost statement gets a to-do for its objection period.** The twelve months a tenant has to
  object to a Betriebskostenabrechnung (§ 556 Abs. 3 S. 5 BGB: later objections are excluded) were only a
  sentence on the letter's card. Every letter Ordnung recognises as a statement now gets *Check the
  operating-cost statement (objections)*, dated twelve months after it arrived — from the delivery day the
  letter states, else from its date until you enter the day it arrived (ADR 0010, updated).
- **Deadlines the law adds for three more letters.** An *Änderungskündigung* gets the reservation to accept the
  new terms (within the notice period, at the latest three weeks after it arrived, § 2 KSchG) and the court action
  against the change (§ 4 S. 2 KSchG); the end of a fixed-term job gets three weeks after it to challenge the fixed
  term (§ 17 TzBfG); a probate court's letter to an heir gets six weeks to renounce the inheritance (§ 1944 BGB).
  Each is filed only when the letter doesn't already give that deadline itself (ADR 0010, updated).
- **A letter's own working days are counted its way.** "Der 24. und der 31. Dezember gelten nicht als Arbeitstage" right
  behind "innerhalb von 10 Arbeitstagen", or "(ohne den 24. und 31. Dezember)" in brackets, leaves those days out, and
  *Why this date?* names them and the earlier date a plain count gives. Only when the letter plainly means this period:
  "Die Tage vom 24.12. bis 01.01. zählen nicht mit" keeps the earlier date and says "Please check", a mere "closed from …
  to …" changes nothing. Never for a period the law, a court, an authority or a collective agreement sets.
- **A weekday that doesn't fit its date is caught.** "Dienstag, 14. Januar 2027" is a Thursday: one of the two is wrong.
  Such an appointment, payment or deadline now says "Please check", names both days and keeps the earlier; for an
  appointment it says to ask the sender before then, and once that day is over the printed one is shown. The same for the
  day a period counts from ("Zugestellt am Mittwoch, den 12.11.2026", a Thursday). An appointment printed with last
  year's number ("Donnerstag, den 14. Januar 2026" in a letter of January 2027) is shown in the year its weekday fits,
  also with "Please check".
- **"Bis zum Ende des Folgemonats" and "am 15. des Folgemonats" are computed.** A period that ends on a day of a
  month is counted to that day (§ 192 BGB) before any weekend shift; a day the letter's sentence doesn't name
  never makes the date later.

### Changed

- **The rules were checked against the law of 23 December 2026.** What changed in the app:
  - A tax decision in ELSTER from 2026 counts as delivered on the 4th day after it was made available, whenever you
    open it (§ 122a Abs. 4 AO). The note no longer names a later deadline.
  - A health insurer that tells you about a higher Zusatzbeitrag only in the month it starts can't hold a late switch
    against you (§ 175 Abs. 4 SGB V, increases from January 2027). Ordnung says so.
  - An Einwurf-Einschreiben is no longer called the safest proof: the Federal Labour Court did not accept its
    delivery record for the procedure used until mid-2026 (BAG 2 AZR 184/25).
  - A contract's first 24 months count from the day you signed (BGH III ZR 8/25). When the company's own end lies a month or
    more later, a warning names the earlier one.
  - The online cancellation and withdrawal buttons count once you confirm on the page they open, not at the first click.
  - A rent increase for a new heat pump (§ 559f BGB) is no longer taken for one that needs your consent.
  - Debt advice is no longer called free, and in Hamburg and Bremen legal advice on a low income isn't at the Amtsgericht.
  - Changes on their way (tenancy law, objections by email, registering as unemployed from 2028 …) are listed in
    [the rules](docs/deadline-rules.md#pending-changes).
- **More of a server's notes give the day a letter was served.** "Ersatzzustellung am …", "Zustellung: am … durch
  Übergabe an Ihre Mutter", a letter handed to a flatmate or an employee, and the notice of a deposit at the post office
  (§§ 177–181 ZPO) now start the period of a court order or a fine; before, it counted from the printed date, days too
  early. The day of the deposit itself, of a pick-up, or of the service on the party that went to court no longer
  counts. The day of service is no longer taken for a due date, and a later day entered as the arrival never replaces the
  one a court's letter states.
- **A letter that says it counts as delivered on the 3rd day is counted so where that can be right.** In
  Baden-Württemberg, Bavaria and Mecklenburg-Vorpommern a matter begun before their switch in 2025 keeps the 3rd day: such
  a letter now gets the earlier date, with the 4th day's named, and so does one whose sender's Land you haven't set.
  Before, the date could be a day late. Elsewhere, and for federal authorities, taxes and social benefits,
  the sentence is an old text and changes nothing. More ways of dating the matter are understood too ("Ihre Bauvoranfrage
  vom …", "Ihr Verfahren hat vor dem 1. Januar 2025 begonnen").
- **An invoice's payment period is seen beside a later printed date in more letters.** "Innerhalb von 21 Tagen ab
  Rechnungsdatum ohne Abzug" with a later "Zahlungsziel: …" below went unnoticed when the line broke between "ohne" and
  "Abzug" or right after a label's colon, or when a table stood above; now the earlier date counts and both are named. "14 Tage netto" and a label without a
  colon ("Zahlungsziel 12.03.2026") count too, but never against an instalment or a sum collected from your account.
- **An older matter in Baden-Württemberg, Bavaria or Mecklenburg-Vorpommern counts the 3rd day.** Those Länder keep
  the old rule for a matter begun before their switch in 2025. When the letter gives that day in words Ordnung knows
  ("Ihr Antrag vom 12.08.2024", "Sie haben am … einen Antrag auf … gestellt", an objection, a hearing), it now counts
  the 3rd day and names a newer matter's later deadline; before, it counted the 4th and only warned, so the date shown
  could be a day or more late. With other wordings it still counts the 4th and names the earlier deadline.
- **A letter's own page decides two more things about a tax notice.** A heading that names only the Grundsteuer or
  Gewerbesteuer puts the notice under tax law (§ 1 Abs. 2 Nr. 3 AO) — the letter's own heading, not a line of its text
  or a list of enclosures, and never a notice that also decides a fee or another local tax. A tax letter whose address block names another
  country counts one month after posting (§ 122 Abs. 2 Nr. 2 AO) — not when another address in Germany stands there,
  and not for you if your profile says you live in Germany: then the earlier, domestic date stays and the later one is
  named.
- **"Frühestens" is a time to wait only for what you may do.** The day your court action or application becomes possible
  gives no deadline; the first day a supplier may cut off the power, sue or pass the debt on, or an eviction may start,
  keeps its date.
- **A contract's own words count where the law lets them.** A garage or parking space let on its own follows the notice
  in its contract, not the law for flats; "zum Quartalsende", "zum Ende eines Kalenderhalbjahres", "zum Jahresende" and
  "zum 31.12. eines jeden Jahres" are planned to that day when the words belong to the notice; an association's membership (not a service an *e. V.*
  sells) follows its statutes (§ 39 BGB), not the month's notice of consumer contracts, which could come months too
  late. The day one cancellation names ("Ihre Kündigung zum 31.12. haben wir erhalten") is no such day; "Mitglieder
  können nur zum 31.12. kündigen", "jederzeit zum Quartalsende" and the end of a *Geschäftsjahr* are.
  Where the words leave two readings open — "Haus mit Garage", a year's end that may be the contract's own, "zum Ende
  der Mindestlaufzeit und danach zum 31.12." —
  Ordnung plans both, keeps the earlier day and names the other. A consumer contract that started in the half-year
  after 1 March 2022, renews for more than a month at a time or asks more than a month's notice, and has no day of
  signing gets the older rules' earlier date and asks when it was signed. A notice "to the end of the term" without
  the term gives no date instead of "any day".
- **A club's membership that can be left once a year is on the brief.** "Zum Jahresende", "zum Ende des Vereinsjahres":
  its last day to send a cancellation now stands in the brief, the calendar and Ideas, as for a contract that renews;
  before, it was shown on the contract's card alone, as one you can cancel any month.
  A Turkish "ı" or "İ" in such a sentence no longer stops the brief.
- **Unclear words on a contract's end now show the earliest day they allow.** Ordnung now understands only a few plain sentences
  on when you can leave ("mit drei Monaten Frist zum Jahresende möglich"). Any other that names a year's end or a day
  of the year ("Er ist nur zum Jahresende zulässig", "Geschäftsjahres (31.03.)", "Stichtag ist der 30.09.") may mean the
  day the contract ends or the last day to give notice, so every such day is worked out, beside the calendar year's end
  and the end of your own term. You see the earliest that is still ahead, "Please check", and the others by name. Before,
  one of them could stand alone, months too late. A contract with its own term and no such words keeps its date. So for
  an insurance: "zum Ende des Kalenderjahres" and "Hauptfälligkeit ist der 1. Januar" were not read, and a car insurance
  from 15 March showed 14 February as its last day instead of 30 November. Another word for the year's end
  ("Jahresultimo", "Jahreswende"), a school year's, "bis Mitte August" and a last day printed with its year ("Kündigung
  spätestens bis 30.09.2026") count too. A contract that ends by itself still says so, and so does one you can leave on
  any day; a sentence on something else ("Im Dezember erscheint unser Jahresrückblick") changes nothing. A feast or the
  holidays ("bis Michaeli", "vor den Sommerferien") count from the earliest day they can fall on. Still not read, and so
  without a warning: a last day in words that name no day at all ("bis zum Trainingsbeginn").
- **Nothing to cancel on something paid once.** A course, a trip or a purchase with no term, renewal or notice no longer
  gets a right to cancel it at a month's notice.
- **A payment plan ends with its last instalment.** A repeating payment whose sentence names its last month ("die letzte
  im November 2026") is done once that one is paid, instead of asking for another every month; a rent "letztmals zum
  01.01.2027 angepasst" goes on, and so does one whose old amount or account ends ("letztmals am 01.12.2026, ab Januar
  2027 buchen wir 36,00 € ab").
- **An insurer's premium increase counts from the day its letter arrived** once you confirm it (§ 40 VVG); before, always
  from the letter's date.
- **An heir who isn't one under a will is asked when they learned of the inheritance.** A statutory heir's six
  weeks to renounce run from when they learned of the death and that they are heir (§ 1944 Abs. 2 BGB), often before
  the probate court writes: the date from the court's letter is now `low` with a note saying so. The renunciation and
  the reservation to an *Änderungskündigung* are no longer applied to another letter's date by a word alone (a
  bank's request for "Ihre Ausschlagungserklärung", a payment "unter dem Vorbehalt"); an *Änderungskündigung* or a
  job's end read as the first day of new terms ends the day before; a reservation whose notice period's end isn't
  read says "Please check"; "mit einer Frist von drei Monaten zum 31.03.2027" is understood as counted back; and
  "§ 240 der Abgabenordnung" or a Hausverwaltung's Grundsteuer no longer makes a notice one under the AO.
- **A period the letter counts back is counted back.** "Spätestens zwei Wochen vor Kursbeginn am 14.01.2027" read
  as two weeks *after* that day is now counted back to Wed 30 Dec 2026 and says "Please check"; words that leave
  the direction open make the date `low`. The letter reading is also asked for a posting day the letter states
  and for periods counted back, and told truly what happens to a written date on a weekend (extraction prompt
  version 13).

- **More ways of saying when a letter was delivered are understood.** "Persönlich übergeben am …", "Übergabe am
  …", "Zugang der Kündigung am …", "Zustellung per Bote", an acknowledgement ("Erhalten am …", "Ich habe die
  Kündigung am … erhalten") and English "delivered by hand", "handed over" now count — never the sender's own
  receipt, a condition, a flat's handover or an *Eingang* stamp, nor an appointment or another thing's handover
  ("bei der Übergabe am … um 10:00 Uhr", "Wohnung: Übergabe am …", "Zugang am … nur nach Voranmeldung"). The
  deadlines the law adds also count from a delivery day only the reading names, when the letter writes that date
  beside a word for delivering it, within two weeks of its own date.
- **Without an authority's Land, its letter counts as delivered on the 4th day.** That is the rule of federal law
  and of every Land but Hessen and the Saarland, which count the 3rd: when the 3rd day would give an earlier
  deadline, the date says "Please check" and *Why this date?* names that deadline. A sign on the letter that the
  authority may be in one of them (a postcode, also a Postfach's, their names or larger towns), or your living
  there, keeps the 3rd day. A federal authority (a Bundesamt, the
  Bundesnetzagentur …) counts the federal 4th day wherever it sits. A tax authority by its name, a town's
  Grundsteuer or Gewerbesteuer notice and a notice naming the AO now count under the Abgabenordnung (§ 122 AO).
- **A posting day the letter states is counted from.** A decision that says when it went to the post ("Zur Post
  gegeben am 20.11.2026", an info block's *Aufgabe zur Post*) counts as notified from that day, as the law says,
  not from the earlier date printed on it; a warning still names the earlier date, so acting by then is on time
  either way. Ordnung finds the day itself in the letter's visible text and uses it only when it is the one such
  day, at most two weeks after the letter's date, and the reading doesn't name another.
- **More ways of naming the posting day are understood, and a doubtful one says "Please check".** "Datum der
  Absendung: …", "Postausgang: …", "Der Versand erfolgte am …" and the like now count, never a day the letter was
  received, an e-mail's header or a planned sending ("Voraussichtlicher Versand: …"). A later day the reading names
  counts, as "Please check", when the letter writes it beside a word for sending it (never only as its
  deemed-delivery day, a due day or an e-mail's header) and states no other; a later day Ordnung can't count from,
  or a day before the letter's date, makes the date "Please check" instead of a quiet note.
- **A deadline on a weekend or holiday says "Please check".** A fixed objection, payment or declaration date stays
  as written, the safe day, but may legally be the next working day.
- **A delivery day the letter states is counted from.** A court order with the server's note ("Zugestellt am
  23.11.2026") or a letter a messenger put in your letter box ("am 19.11.2026 … in Ihren Briefkasten
  eingeworfen") counts its periods from that day when the reading gives none. A Mahnbescheid or
  Vollstreckungsbescheid that states its service day no longer gets a second, earlier to-do counted from its
  printed date, nor a question about the yellow envelope's date.
- **A head of an authority's own decision is a date the letter gives for itself.** "Mit Bescheid vom … ordne ich
  an" (a Landrat or a mayor signing in the first person) now counts like an office's "setzen wir … fest": when the
  letter gives two dates for itself, its periods count from the earlier.
- **The benchmark's rules-text baseline is told today's rules.** Its prompt (`evals/prompts/rules_text.md`)
  still held the rules of September 2026; at version 11 it condenses every rule the engine applies — the stated
  posting and delivery days, the Länder and federal authorities, tax law by name, periods counted back and to a
  month's end, the deadlines the law adds to court orders, dismissals, tenancy letters and an heir's letter, and the
  contract rules — so the comparison can't win by withholding one. Its answers are recorded again on test, dev and
  dev2.
- **The benchmark's Ordnung condition scores the deadlines the law adds.** They are filed exactly as the app files
  them (`ingest.plan.law_dates`, shared by both) and counted apart in the results (`law_deadlines`: filed, and
  unmatched by any label), never in the reading's extraction metrics. The published 0.4.0 run and its numbers are
  unchanged, at the commit linked below.
- **The benchmark scores what the app files, not the reading's raw fields.** Ordnung's condition was scored on the
  model's `kind`, on every amount among a letter's key facts, and without the special cancellation window a price
  increase opens. It now scores the kind the app files and shows the letter as (a high-stakes kind as the document
  kind it is a case of: a landlord's notice as `rent_lease`, a dismissal as `employment`, a Mahnbescheid as
  `dunning`, a Vollstreckungsbescheid as `authority_letter`), the window the app shows as an Idea for a letter that
  files its contract (computed by the ledger's own code, now `secretary.ledger.price_increase_receipt`, and counted
  with the law's to-dos), and the sums the app files as amounts: its to-dos', the contract's cost, the price
  change's old and new. The key facts are the letter's words, never a sum to pay, so their line items no longer
  count against Ordnung, and a sum only they hold (a Bußgeldbescheid's Geldbuße beside the total to pay, a benefit
  granted) is no longer found. Replayed on the recordings made at extraction prompt version 14, newkinds has the
  labelled kind on 32 of 32 letters and the labelled amounts, 25 of 25, with no other sum; holdout4 finds 77 of its
  91 labelled amounts, and 77 of the 85 it files are labelled. The baselines are scored as before; no
  date of a required label moves. Since the kind is scored for every condition, the baselines' system prompt
  (`evals/prompts/llm_only_system.md`, version 4, sent by all three) now defines every kind in the words of
  Ordnung's extraction prompt, where it named the allowed list only; their answers on test, dev and dev2 are
  recorded again.
- **0.4.0's evaluation stays where it was published, and the next one starts afresh.** 0.4.0's pre-registered
  final run (112 deadlines in 126 synthetic letters written after the code freeze, each read three times) gave
  Ordnung 92.9 % of its dates exactly right, against 97.9 % for the model with the rules pasted in, 98.8 % for the
  model with Ordnung's engine as a tool and 87.8 % for the model alone. In its report's words, Ordnung against the
  model alone: "no clear difference" (+5.1 points, 95 % CI −2.4 to +12.2); against the model with the rules pasted
  in: "a difference of −5.1 points not confirmed by the pre-registered test" (Holm p = 0.180; 95 % CI −11.0 to
  −0.3); and the agent, the model with the engine as a tool, "is ahead of Ordnung" (−6.0 points for Ordnung, 95 % CI
  −11.1 to −1.1). That result, its report, its pre-registration and every earlier run are kept unchanged, as
  pledged, at commit
  [`46af6ec8`](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/docs/evals.md).
  Its machinery is gone from the repository: the pre-registration's checks, the presenter and its report page on
  GitHub Pages (whose address now sends to that report), the Ask benchmark and the stress test with their
  recordings, `make eval-reproduce`, every earlier run's results file (`evals/results/`, with `INDEX.json` and
  `items.csv`), the replays built on them (the checks switched off in turn, the app without the sender's Land)
  and `python -m evals.report`'s pages, with the `eval` extra (matplotlib) their charts needed; `ordnung eval` no
  longer takes `--docs` or `--no-docs`, as no run writes the report. The splits the earlier runs held out
  (holdout to holdout4, and newkinds) are development material now: the code was tuned on them, so a number on
  them says nothing about letters it has not seen.
  This version's held-out run followed a protocol, `evals/PROTOCOL.md`, committed before its first recording: 122
  deadlines in 103 new synthetic letters and 22 phone photos of them, each read three times (the protocol says in what
  they were less than blind). Ordnung dated 94.8 % exactly right, the model alone 89.1 %, the model with the rules
  pasted in 97.8 % and the model with the engine as a tool 97.0 %. The verdict is "no clear difference" against all
  three: +5.7 points against the model alone (95 % CI +0.3 to +10.9, Holm p = 0.142), −3.0 against the rules pasted in
  (−8.0 to +1.1, Holm p = 0.516) and −2.2 against the engine as a tool (−6.1 to +1.1, Holm p = 0.516). On the 29
  deadlines of the newer kinds of letters (operating costs, rent increases, terminations, payment and enforcement
  orders; reported apart, without a test) Ordnung had 82.8 % exactly right and none late or missed, against 79.3 %,
  97.7 % and 85.1 %.
  `python -m evals.summary` writes the report (`docs/evals.md` and the README's block) from the protocol and the
  results files alone.
  `python -m evals.run --check` still compares a replay with its results file.
  A letter the protocol sets aside (`set_aside`) is read like the others, counted in no number and reported apart.
- **The splits earlier runs held out can be recorded again.** holdout to holdout4 and newkinds have a role of their
  own in `evals/splits.py`, *retired*: development material, recorded again in the open on their letters' own days
  as dev and test are (`python -m evals.run --live --split holdout3 --conditions ordnung --allow-another-today`),
  with Ordnung alone. A run of one takes Ordnung alone by default and refuses a baseline, whose recordings are
  neither made again nor replayed (`lock-requests` replays each split in the conditions it keeps); its replay needs
  no `--results-dir` of its own. holdout4 and newkinds are no longer final splits, so their letters keep the
  manifest's day, the day 0.4.0 recorded them on; 0.4.0's units stay in `final-days.json`, unread. Only holdout5 and
  newkinds2 are held out now. CI gates read 1 of every retired split, holdout3's included; the gates on 0.4.0's
  reads 2 and 3 of holdout4 are gone, as those reads are not recorded again.

### Fixed

- **A sync folder moved away is not called empty.** Moved in the moment Ordnung looked at it, the folder was said to be
  empty until the next look, with the offer to fill it again; now Ordnung says that it isn't there.
- **The end of a fixed-term job gets its court deadline also when Claude's summary names the action.** "Entfristungsklage"
  was taken for the job being made permanent, so the three weeks (§ 17 TzBfG) were not filed.
- **A deadline set by law stays with a to-do you snoozed or confirmed.** Entering the day a dismissal arrived moved such
  a to-do back to the letter's own, later date, a week after the last day to go to court (§ 4 KSchG) in one case. It now
  follows the law's date like any other, also once you edited, finished or dismissed it; a date you set yourself stays.
- **The law's own to-do survives a mistyped arrival day, and your notes on it.** Filed beside a to-do you had dismissed
  or dated yourself, the one for the court action was deleted when a wrong arrival day put its date after yours, and the
  right day didn't bring it back. It now stays. And once you added a note, a priority or your confirmation, it kept the
  old date; it now follows the law's date and keeps what you wrote, unless you set the date yourself.
- **An answer never sends you to post on a day that is over or too late.** Where Ask names the day a letter should have
  arrived by, Ordnung adds the earlier day to post it; once that day is here or has passed, it now says to send it today
  by the fastest way allowed. An answer that says to post on the last day itself gets the same note, and one that has
  both days right, or hands the letter over in person, none.
- **What to do before your permit expires starts with the visit booked for it.** When the same letter invites you to the
  office first, Ask now sees that appointment beside the expiry; one answer on what to do before then had left it out.
- **The daily note names today's appointment too.** Beside three urgent to-dos for the same day, a visit without a
  priority stood last and was only counted ("and 1 more"); tomorrow's already came first.
- **An Idea's "Could save …" is what giving up that contract saves.** The weekly review could put a whole year's price
  beside a letter that raises it by 24 €. The sum now has to be the yearly cost of a contract the Idea is about, and an
  Idea about a price rise shows none. Nor does it say that something has ended while its last day is still ahead.
- **Ask tells the day to post a letter from the day it should arrive.** Its tools gave the working day a cancellation
  should have *arrived* by as a bare "safe date", and some answers offered it as a day to post, which can be days too
  late. It now comes under a name and with a note that say what it is, and an answer that states it gets the earlier day
  to send it by from Ordnung itself. Ordnung's internal words ("needs_check", "cancel_by", "do_not_pay") no longer
  reach an answer: they are written out in its language.
- **A tax letter to a man abroad counts the longer period too.** The address block of a letter that starts "Sehr geehrter
  Herr" was read on into its text, so an office in Germany the text names hid the address abroad (§ 122 Abs. 2 Nr. 2 AO).
- **A club whose year may end on any day gets the earlier last day.** Rules that let a member leave "zum Ende des
  Geschäftsjahres" were planned to the end of the member's own term, which can be months too late. The year's end the
  words give counts ("Das Geschäftsjahr endet am 30. Juni"); where they give none, Ordnung
  plans the calendar year and the member's own term, keeps the earlier day and names the other. The day to give notice
  by ("Die Kündigung zum Geschäftsjahresende ist zum 30.09. zu erklären") or a fee's day is not taken for the year's end.
- **"Der Austritt ist zum 31.12. möglich" has a last day, also where the reading says "any day".** So has "nur zum 31.12.
  kündigen"; no last day was shown before. A right to leave for a reason ("Bei Umzug … zum Jahresende möglich") is no
  such day.
- **An invoice's own payment period counts also after an amount with its tax.** "Wir bitten um Zahlung von 119,00 € inkl.
  MwSt. innerhalb von 10 Tagen" (or "einschl. gesetzl. MwSt.", "inkl. MwSt. (19 %)") was not read as a period, so a
  later date on the same invoice stood alone.
- **The daily note names what matters before what is collected anyway.** A group's to-dos were told by day alone, so two
  fees by direct debit on Thursday stood before a fine to pay and library books to return by Friday, and the note left
  those out. The critical ones and an appointment tomorrow come first now, and a direct debit, for which there is
  nothing to do, last.
- **An Idea's sentences are told apart.** A to-do's text without a full stop ran into the next sentence ("… by the
  deadline shown Send it by Thu 1 Oct").
- **"Sagen Sie den Termin drei Werktage vorher ab" no longer says "Please check".** The appointment it counts back from
  stands in the letter, but only "drei Werktage vor dem Termin" was matched with it, so a courtesy reminder put the
  whole letter under "Please check", with a high-priority Idea.
- **More municipal tax notices count under the Abgabenordnung.** A Grundsteuer or Gewerbesteuer notice whose remedy
  section names no tax (its heading does), or a letter that names § 122 AO elsewhere, now moves the 4th day off a weekend
  (§ 108 Abs. 3 AO); it was counted a working day or more early. A tax letter addressed abroad counts one month after
  posting (§ 122 Abs. 2 Nr. 2 AO) and says "Please check".
- **A yearly municipal notice with fees counts the earlier day, whatever its remedy section calls it.** A notice that
  decides waste, street-cleaning or other fees or a dog or second-home tax beside the Grundsteuer or Gewerbesteuer moved
  its delivery day off a weekend or holiday when the remedy section said "gegen diesen Grundsteuerbescheid", so the
  objection's date could be up to a few days late. Its 4th day now stays, as it already did when the heading named the
  fees, also when a fee's amount stands on the next line or one sentence sets it with the Grundsteuer. A letter that
  starts "Sehr geehrter Herr" is now read as one to "Sehr geehrte Frau" is: a paper its text lists is not its heading.
- **Leaving a job takes at least four weeks' notice.** A contract without an end date that says "zwei Wochen" gave Thu 17
  Dec 2026 as the last day to leave on Thu 31 Dec; it is Thu 3 Dec (§ 622 Abs. 1 BGB). A shorter notice is usually the
  probation period's and counts now only in the job's first six months. Where the letter doesn't say when the job began,
  or names a collective agreement, Ordnung works out both notices, keeps the one that must arrive first and names the
  other's day. *Why these dates?* says which notice was used. A fixed-term job already worked this way.
- **A letter without its own date counts from the delivery day it states.** A judgment marked "zugestellt am …" whose own
  date wasn't found had no deadline.
- **No date for "frühestens".** A milestone that only says when something becomes possible ("frühestens nach Ablauf von
  drei Monaten", § 75 VwGO) was dated at its earliest end; it keeps its words and gets no date.
- **A notice that writes out deemed delivery is not read as formal service.** "Da Sie der elektronischen Zustellung
  zugestimmt haben, gilt der Bescheid … als bekannt gegeben" set an earlier second date beside a right one.
- **Two payment dates in more wordings are seen.** "Innerhalb von 10 Tagen ab Ausstellung bezahlen", "bis zum … auf
  unserem Konto" or, on an invoice, "Zahlbar innerhalb von 10 Tagen" or "Bitte überweisen Sie 87,30 € innerhalb von 10
  Tagen" beside a later date in the payment box now keeps the earlier and names both, also after "inkl. MwSt."; the later
  stood at `high`.
- **No operating-cost objection for a statement only announced.** "Die Nebenkostenabrechnung erhalten Sie Ende 2028" or a
  meter reading brought the twelve months' to-do.
- **No "send by" day on a direct debit that says no transfer is needed.** "No separate transfer is needed", "you don't
  need to make a transfer" or "the automatic monthly debit" was read as a transfer to make.
- **A warning that calls a coming day past is dropped.** Claude's reading sometimes says a deadline "has already passed"
  while its day is still ahead; comparing days is the code's to do.
- **A dismissal's job-seeking registration counts from the end it states.** When the reading wrote the end of the
  job or tenancy elsewhere than the termination (its contract's end, a key fact), the registration was dated three
  days after the letter arrived — already past when you read it — and a landlord's notice's objection counted from
  the earliest end the law allows (`low`).
  The end the notice's own sentence writes ("kündigen wir … zum 31.05.2027", also followed by "hilfsweise zum
  nächstzulässigen Termin"; "endet er erst am …") now counts, checked like the termination's quote (`medium` when
  it is written elsewhere in the letter). Never for a notice without notice period or one "zum nächstmöglichen
  Termin" — not even a day the letter expects for it ("voraussichtlich am …") or the end of the fixed term it
  ends ("Ihr bis zum 31.12.2027 befristetes Arbeitsverhältnis kündigen wir …"), which would put the registration
  months late — nor a day only bounded ("spätestens am …") or another thing's end ("Die Sozialbindung der Wohnung
  endet am …"): those count from the arrival or the earliest end the law allows, as before. The letter reading is
  also told that a dismissal or a landlord's notice is the termination, with its stated end (extraction prompt
  version 14).
- **One duty, one to-do.** A deadline the law adds was filed next to the letter's own to-do for the same thing
  ("melden Sie sich umgehend arbeitsuchend", a court action in three weeks) unless that one cited the law. The
  letter's own to-do now stands for it, matched by what its title and date say it asks — never by the rest of its
  sentence, so the objection to the works council within a week (§ 3 KSchG: "die Klagefrist bleibt unberührt"),
  registering as unemployed or a reply the employer asks for about a fixed term never takes the place of the court
  action or the registration. With the same date it stays as it is; with an earlier one too when it was counted
  under the rule or is a date of its own for that duty (*Why this date?* names the law's date) — but next to an
  earlier period of its own, or an earlier date for the consent to a rent increase, the reservation, the fixed-term
  action or the renunciation (whose period a letter can't shorten), the law's to-do is filed. With no date or a
  later one it takes the law's date, keeps its own wording and says its own date. A to-do you changed or closed
  keeps its date, and the law's is filed next to it. A dismissal's own court action in three weeks follows § 4
  KSchG, as a court deadline (never `high`). The reading's trace says when the letter's to-do took the law's date.
  The benchmark's rules-text baseline is told which duties are another (`rules_text.md` version 7).
- **A correct date counted from a day the letter writes elsewhere no longer says "Please check".** A period
  "14 Tage nach Rechnungsdatum", "innerhalb von sieben Werktagen nach dem Briefdatum" or "zehn Tage ab heute" read
  from the date printed on the letter, a right to withdraw counted from the delivery day two paragraphs up ("ab dem
  Tag, an dem Sie die letzte Ware erhalten haben"), a fee "zwei Wochen vor Kursbeginn" from the course start in
  the sentence before: each was flagged because its own sentence doesn't write the day. The day now counts when the
  letter writes it for that event — beside the event's words, its label or as the letter's date — and it is the only
  such day or the one the words pick (the last delivery). A day the letter doesn't write, writes for something else
  ("Der Mahnbescheid vom …"), plans, or writes beside another of the same event still says "Please check" — as does
  a delivery, contract or order the letter dates after its own date, only promises ("Die Lieferung erfolgt am …")
  or bounds ("Lieferung bis spätestens 20.12.2026"): the goods may come earlier, and the withdrawal period with
  them.
- **"Bis zum Ablauf des zweiten Kalendermonats", "Ende des übernächsten Monats" and "bis zum Ende des Vormonats"
  are understood.** A month's end named by its number or counted back before an event ("zum Monatsende vor
  Kursbeginn") no longer says "Please check" when read right, and one read the wrong way still does. "Bis zum Ablauf
  des zwölften Monats nach Zugang" counts twelve months to the day (§ 188 Abs. 2 BGB): a reading that takes the
  later month's end says "Please check" and keeps the earlier date.
- **The end of the month before an event on the 1st is that month's last day.** "Bis zum Ende des Vormonats"
  before a course starting Mon 1 Mar 2027 was dated Sun 31 Jan 2027, a month early; it is now Sun 28 Feb 2027 — when
  the words name that month. A length counted back to a month's end ("spätestens zwei Monate vor Kursbeginn zum
  Monatsende") is counted back, then takes the month's end on or before it: Sun 31 Jan 2027 before Thu 1 Apr 2027,
  never Sun 28 Feb, which leaves less than two months, and never a day later than the count (the day of the month
  could move a mid-month count later before). Words that don't say which give the earlier, "Please check". The
  letter reading is told how to read these month ends and a period from the letter's own date (extraction prompt
  version 14), and the benchmark's rules-text baseline the backward month end (`rules_text.md` version 7).
- **A period counted back in working days is never a day late without the sender's Land.** "Fünf Arbeitstage vor
  dem Termin" over a holiday of some Länder (Reformationstag, All Saints') was counted with nationwide holidays only,
  a working day later than where the holiday holds, with a warning only. Such a period is now counted in every Land's
  calendar and shows the earliest date any Land gives (`medium`, naming the holiday); choosing the sender's Land can
  only make it later. A safe day before a deadline that never moves still says "act a working day before it". The
  benchmark's rules-text baseline states it (`rules_text.md` version 6).
- **A delivery day only the reading names counts only when the letter writes it.** A period "nach Zugang" counted
  from any day the reading gave on or after the letter's date, as stated on the letter, at `high` — a due day or an
  appointment taken for it made the deadline late. That day now counts when the letter writes it beside a word for
  delivering it, within two weeks of its date; otherwise the day the letter states, else its date asking when it
  arrived, with a note naming the day read and why it wasn't counted.
- **A letter served with a Postzustellungsurkunde counts from the day it was served, however it was read.** A
  Bescheid whose notice says "nach Bekanntgabe", read as counted from the 4th day, was counted from the letter's
  date at `high`, ignoring the date on the yellow envelope. It now counts from the day it was served — the date the
  envelope's note gives, the one you enter, else the letter's date asking for it — "Please check", as the reading
  said otherwise; a fine or court order read that way counts from the served day it states too. Ordnung now reads
  the date the server wrote on a scan of the envelope ("Zugestellt am" beside the date written by hand, also when the
  page's text splits the note or the date), and a page that shows the envelope marks the letter as served formally.
- **Fields of the reading that would change a date by law are checked.** A period read as never moving off a
  weekend (`shift_rule: none`) still moves when the law moves it — a period the law sets, a court's, an authority's
  objection period; one read as of no particular kind whose words name a remedy (*Einspruch*, *Widerspruch*,
  *Klage*) is an objection's period; one read from the letter's date whose words count from its arrival says
  "Please check"; and one read in another kind of day than its sentence ("5 Werktage" read as Monday-to-Friday
  days) is counted in the sentence's. Each says so, one level lower.
- **More ways of stating the posting or delivery day are understood.** "Am Donnerstag, dem 17.12.2026 zur Post
  gegeben", "Zur Post gegeben am: …", "Zur Post gegeben am (Datum) …", "Tag der Absendung: Donnerstag, der …", an
  office's "Ab-Vermerk", "Absendevermerk" or "Abgangsvermerk", "Zugestellt am Freitag, dem …", "Zugestellt am
  (Datum) …", "Delivered on …", "Received on …" and a handover noted with its witness ("Übergeben am … im Büro in
  Anwesenheit von … (Zeuge)") now count; never "Gegeben am …" (the day a decision is issued), an appointment, the
  sender's own receipt or a delivery to come. A debit or payment day in the sentence of a sending word ("Versand:
  16.12.2026, Abbuchung am 21.12.2026") no longer grounds a later posting day the reading names.
- **An early-payment discount is a chance, not a payment that goes overdue.** A bill's *Skonto* ("Wer innerhalb von
  8 Tagen überweist, darf 2 % Skonto abziehen") was left out, or read as a second payment that would show as overdue
  on a bill still within its terms. It is now filed as a reminder of low priority with the discounted amount and its
  date — never overdue, never counted in the month's payments, its date passing quietly — beside the full price,
  which stays the payment owed with its own date. Ordnung files it so whichever way the reading put it, when the
  letter's own sentence offers the discount for paying early and its own bill's full price is beside it, due later
  and larger by a percentage the letter states — never another invoice of the same letter, the next instalment or a
  Skonto taken back ("ohne Skonto", "die Skontofrist ist abgelaufen", "den abgezogenen Skonto können wir nicht
  anerkennen" and a discount already taken off are none); a discount read as the letter's only payment stays as
  read.
- **An offer you haven't accepted is no contract.** A parking space or another contract a letter only offers ("senden
  Sie uns ein unterschriebenes Exemplar zurück") was stored as an active contract, its price among your costs and a
  cancellation date in the calendar. The letter reading now leaves the contract empty for an offer: accepting it by
  its date is a to-do, its price a key fact, and the contract is filed from its confirmation.
- **Letters are filed under the kind they are, and number plates are kept.** The letter reading is told what each
  kind of letter is — a Jobcenter's, Familienkasse's or Elterngeld office's letter is social insurance, anything about
  renting a flat, garage or parking space is rent, a payment reminder is one whoever sends it, a delivery note with
  withdrawal information is a contract's — and keeps a vehicle's *Kennzeichen* and a meter number among the letter's
  numbers (extraction prompt version 14, with a little less text elsewhere).
- **Reading a letter on Windows no longer fails with "The command line is too long".** npm installs Claude Code
  on Windows as `claude.cmd`, which runs through cmd.exe, and cmd.exe starts no command line over 8,191
  characters. A reading's command line carried Claude Code's instructions (about 12,700 characters) and the
  answer's form (about 9,400), so every reading failed while `ordnung doctor --probe`, a short call, passed.
  Ordnung now starts the `claude.exe` that npm's own `claude.cmd` names (or Node.js with an older version's
  script), under Windows' own limit of 32,766 characters, and the instructions go in a file in the call's own temporary
  folder (`--system-prompt-file`), so only the flags, the answer's form and Ask's tool list stay on the
  command line. One Windows still wouldn't start is refused with what to do.

- **A letter that states its delivery day is no longer said to count from its date.** A fine with "zugestellt am
  18.12.2026" on its yellow envelope was counted from that day, but its page still said "Counted from the letter
  date" and asked when it arrived. The page now names the day it counts from, with *Not right? Enter the day* to
  correct it. Where the question stays — another to-do leads the page, some dates count from the letter's date, or an
  operating-cost statement's card needs the day — it says what the letter states. The card of a court order or a
  dismissal then doesn't ask for the day either, and *Why this date?* of a rent increase and of the registration as
  job-seeking names the stated day too. No date changes.
- **A reading Claude Code gave up on is asked for once more.** When Claude's tries at the form Ordnung asks for run
  out, Claude Code ends the call with an error of its own, and the letter failed at once with
  "structured_output_retry_exhausted". Ordnung now asks once more, as for any answer it can't use, and says so in
  plain words if that fails too. What the first call cost is counted, in *Settings → Privacy* and in the
  benchmark's cost per letter.
- **An objection to a fine is sent under the law on fines.** *How to send it* cited § 70 VwGO for a
  Bußgeldbescheid; it now cites § 67 OWiG, and § 410 StPO for a court's penal order. For a fine from a tax office it
  offered ELSTER and e-mail, as for a tax objection: a plain e-mail is not enough for a fine. A coercive fine
  (Zwangsgeld) — its objection is a Widerspruch, runs for months or names another law — keeps its sender's law.
- **A sentence on a letter's card starts with a capital and ends with a full stop.** Where Claude left them out ("the
  assessment becomes final"), the card and Top 3 now add them.

### Security

- **A letter can no longer make Claude Code send a file from your computer.** Claude Code reads the file an
  "@" followed by a path names (`@~/.ssh/id_ed25519`, `@/etc/passwd`, `@notes.txt`) into the request, with
  its tools off too, when the "@" starts the text or follows a space. A letter's text or a question that
  quoted one would so have sent that file, if you can read it, to the model along with the letter. Every "@"
  outside an e-mail address now goes as the full-width "＠", which reads the same and which the check of a
  reading's quotes takes for "@". The weekly check against the newest Claude Code makes it send a message
  naming a file each way it reads one, to a stand-in for the API on the same computer, and fails if the
  file arrives.

## 0.5.0 — 2026-11-27

The fourth numbered release. [Updating](docs/guide.md#updating) says how to install it; *Upgrading* below says
what a computer still on 0.4.0 does with what this version adds, if you use hand-off sync between the two.
The evaluation in the README is still 0.4.0's pre-registered final run: this version changes none of its numbers,
and `make eval-reproduce` replays every one of them on this version's code.

In short: what a security review found, fixed, among them hidden text in a PDF kept from Claude and a first
payment code to a new account that waits until you have compared it with the letter; one press, one change, so
a double click no longer skips a repeating payment; years of letters that stay quick, a long Inbox drawn 100 at a
time and a web app a quarter smaller; the app gone through with the keyboard, a screen reader, high contrast and
zoom; fewer stumbles in the first minutes; and a README, a guide and other documents built for a reader who
skims.

### Added

- **Two lists of names for pages and scripts.** `GET /api/documents/titles` and `GET /api/items/titles` give the
  names of your letters and to-dos without the letters whole, also to a paired phone; Today, the weekly review,
  Ask and the privacy log use them.
- **A "done" can name the date it is for.** `PATCH /api/items/{id}` takes an optional `seen_due_date`, the date
  the page showed: a "done" for a repeating to-do whose date has moved on since changes nothing, and its answer
  carries the header `X-Ordnung-Unchanged: moved-on`. Without it a "done" works as before.
- **The demo tour can be resumed where you left it.** A tour you ended part of the way through can be resumed at
  its step from Settings → Data and from the Demo badge.

### Changed

- **A long Inbox draws its first 100 letters.** Under them it says how many it shows ("Showing 100 of 3,000
  letters") and offers *Show 100 more* and *Show all*; the tabs, the filters, the counts and the search still
  cover every letter, and a list of 100 or fewer looks as before. Back, Forward and a reload come back to the
  letters you had drawn; a new visit starts at 100. With 3,000 letters a slowed phone was busy for about 15
  seconds before the Inbox could be used; now for about 3.
- **Pages ask for what they show.** Today, the weekly review, Ask and the privacy log fetch the names of your
  letters and to-dos, not every letter whole (the two lists under *Added*); the Timeline fetches the to-dos of its
  range, and a draft only the letter it answers. With 3,000 letters Ask's first load fell from about 8.2 MB of data
  to 2.4 MB, Today's from 4.1 MB to 2.1 MB. The demo's tour loads only in the demo and the *People & organisations*
  panel when you first open one (if it can't load because Ordnung was updated or restarted under an open page, it
  says so and offers to reload), and Today's note is asked for together with the day.
- **The web app is a quarter smaller.** Its files take 2.5 MB where 0.4.0's took 3.3 MB, and what every page loads
  first is about a tenth smaller. *Settings → Privacy* shows cost by purpose as plain rows at every width, with
  each purpose's calls and tokens on screen (they showed only on hover); the chart library that drew it (about
  400 kB, 23 packages) is gone. A test now holds the build to budgets for its first load, its largest later
  script, its size and its number of scripts.
- **The installed app carries no sample data any more.** An address ending in `?mock=1` swapped your own letters
  for a made-up sample life in the page, and about 450 kB of it came with every install. It is out of the
  released build, and `?mock=` does nothing there; the online demo and the developer tools keep it.
- **Years of letters stay quick.** The app was measured with 300 and 3,000 made-up letters, and the requests
  that grew with the archive were fixed on the server. After a change the letters are loaded once for every open
  page, not once for each; Waiting, the weekly review, My numbers, a letter with a bank transfer and Ask's first
  question after a change no longer read or parse every letter again. At 3,000 letters: Today after ticking a
  to-do in 3.5 to 5.1 seconds where it took 7.1 to 8.2, and the first page after a start in 3 seconds where it
  took 11; Waiting in 14 ms (0.6 s), the weekly review in 0.13 s (0.87 s), My numbers in 0.04 s (0.82 s), a
  letter with a bank transfer in 0.06 s (1.2 s); Ask reaches Claude about 1.5 seconds sooner. Every answer is
  the same as before, compared byte for byte on the demo and on both archives.
- **A smaller install and a slightly quicker start.** The demo's letters and its search index are in the package
  once, not twice (the download is 12.6 MB, was 15.2), and Ordnung no longer installs uvicorn's "standard" extra
  (17.8 MB less on disk): uvloop, websockets and python-dotenv, which it never used, are gone, PyYAML is needed
  by the tests alone, and httptools, the one part it used, is a dependency of its own. A WebSocket upgrade request,
  which Ordnung has no use for, is answered as a plain request, without two warnings in the log. `ordnung serve`
  loads the PDF writer and the HTTP client when they are first needed, not at start.
- **The guide and the other documents are built for a reader who skims**, as the README is. Each opens with one
  sentence on what it is and who it is for, then *In one minute* (at most six plain statements, each linked to its
  section) and its contents. Headings are the questions a reader brings, and what most readers skip is one click
  away in a fold. Nothing was dropped to get there: every fact is still on its page or in a fold on it. What
  changed on each page is in the next five entries.
- **The guide puts installing first.** The install command is on the second screen where it was on the ninth
  (on a phone the fourth, where it was the eleventh), and the update command is in *In one minute*. Its visible
  text went from about 6,400 words to about 5,100 (about 7,100 with every fold open) and its longest paragraph
  from 444 words to 243. The comments beside its commands are short enough for a phone; the install command
  itself, with its long address, still scrolls sideways there.
- **The privacy page answers at its top what people come for:** what leaves your computer, what Anthropic
  keeps, what is stored where, how to delete for good, what is encrypted, and who else can see what, each with
  the limit that belongs to it. Every sentence of the page as it was is still there, word for word.
- **CONTRIBUTING.md opens with a contributor's first hour:** set up, run the checks, the rules that fail a pull
  request, where things live (about 2,700 visible words where there were 4,100). **SECURITY.md** leads with how
  to report, and **docs/releasing.md** with its five steps; no step changed.
- The spec, the deadline rules and the architecture page got a top each (what the page is for, six points, its
  sections as links) and are otherwise as they were. The evaluation pages are unchanged.
- Two lists of what reaches Claude left out the secretary's note (the guide's and the privacy page's at-a-glance
  row); both name it now, and a test reads the list from the privacy page's own table.
- **The first minutes with Ordnung have fewer stumbles.** Someone followed the README from an empty computer, by
  the book, and what tripped them is fixed, as the next six entries say.
- **No address that leads nowhere.** The README and the guide named `http://127.0.0.1:8765`, which only shows
  *Please open Ordnung from its link*. They now say what the commands do: open your browser, signed in. The
  README's install block holds the commands alone and fits a phone's width, and the guide's Updating names uv
  first.
- **Letters that wait for Claude say so.** With no Claude installed they stood under *Being read* with a moving
  stepper, beside a banner that said nothing could be read. They are grouped under *Waiting for Claude*, and
  the progress card says *3 letters waiting for Claude*.
- **A Claude that fails says how to check it.** When Claude Code ends without an answer, the letter says to run
  `ordnung doctor --probe` (the plain `ordnung doctor` does not find such a Claude) and links to Settings →
  Claude connection, beside *Try again*; `ordnung add` says it once. Its footer no longer says in the past tense
  that the letter was sent to Anthropic: it may have reached Anthropic.
- **The demo tour gets in the way less.** The docked card's link stays inside the card. On a phone the card folds
  back to its bar once its page opens, so it no longer covers the letter it just opened, and *More to try* stays
  folded until asked for. The letter the tour opens gives its title the keyboard focus, which had fallen to the top
  of the page.
- **One name per letter**, in the list, the progress card, the breadcrumb and the browser tab. The demo's tabs
  say *Ordnung demo*, so they are told apart from your own Ordnung's. An empty file is left out before *Add 2
  letters?*, and a Word file's message says to save it as a PDF first.
- **The command line says less that misleads.** `--help` no longer shows Python types (`--version <bool>`,
  `<list[Path]>`), and `ordnung eval`'s help no longer points to options an installed copy lacks. A mistyped
  `--data-dir` no longer leaves a new data folder behind: `serve` on a busy port, `brief` and `sync status` create
  nothing. `ordnung brief` on a folder without an Ordnung database now says so and exits 1, also on a computer
  where Ordnung has never run, where it used to say *All clear*.
- **The README is shorter and in the order a visitor asks.** Under the animation it opens with one worked example:
  a sentence of the demo's tax assessment and the steps from it to the date, each with its law. Then come three
  ways to try it and the install commands, what it does in four pictures, privacy and the limitations. How it
  works, how it is tested and the evaluation follow, for readers who want to check the work. The text outside the
  generated evaluation block went from about 2,540 words to about 1,390 (about 1,960 with every fold open), the
  page from about ten desktop screens to eight, and the install commands from the fourth screen to the third. The
  architecture is a drawn diagram (two SVG files, light and dark) instead of a text diagram that GitHub cut off at
  its column, and no line of the install block runs past the column any more. The seven trust boundaries, what the
  tests cover and Claude's recorded answer for the example are one click away, behind folds. What left the page is
  in the documents it links: the guide now says what the demo holds, and CONTRIBUTING.md that the README types no
  result outside the generated block. That block is unchanged. Tests hold the order of the sections, the width of
  code lines, the diagram's two files, and that the phone pictures, the recording-clock note and the licence
  credits stay outside any fold.
- **The README's pictures and its recording are new.** Every picture has twice the pixels (2880×1800 for the desktop
  window), so it stays sharp on a high-density screen. The animation at the top is now a story of 29 seconds, in two
  columns with the photographed letter beside what Ordnung made of it: a letter arrives, Ordnung says what it is,
  what to do and by when, shows the sentence the date came from, and each step behind the date with its law. It is
  an animated WebP (1280×960), with the GIF kept for a browser without WebP. The whole tour (MP4, 1920×1440, 1 min
  33 s) goes on to the weekly review, paying by GiroCode, the timeline, Ask, contracts with a cancellation's proof
  of sending, a scam letter, a court payment order (a sample letter) and how a letter was read. `make capture`
  records the page's own frames instead of a compressed screen video, holds each caption for its reading time and
  keeps every movement at its real length, so the recording is as long on a busy machine as on a quiet one, and it
  takes the pictures and the film on a fresh demo each. The README's media are 22 MB in a checkout (they were 9 MB);
  they are not part of the Python package.
- CI on a pull request took 40 to 50 minutes and takes 8 to 9: the backend tests run in parallel processes,
  lint and types run once, the slow tests have two jobs and the replayed benchmarks one, and the end-to-end tests
  run side by side without waiting for the frontend job, in seven legs: the layout guards in four parts (the
  evaluation report's page runs after the last one, in its leg), the layout sweep in a group of its own, the rest
  of the demo and the real apps.
  As two halves the layout guards' first half was the longest job of a run, up to 12 minutes; the longest leg
  took under 7 in the first run with eight (25 November 2026). Coverage, measured on Python 3.12 alone, is
  measured in two halves side by side, and a short job adds them up and holds the sum to the same floors. Every
  test still runs once: a test lists each leg's tests and fails when one is in no leg or in two. That first run
  took 9.5 minutes, where the five runs before the split took 9.3 to 12.0, and the three after the security
  review's hidden-text check had made every PDF slower to read took 10.9 to 14.8. Four jobs now end within half
  a minute of each other and set the time: the coverage halves (which are not even yet), the slow tests, the
  replay of every published number and Windows. The last two now run in two parts side by side each: Windows
  with its sync files from a to c in one part and every other file in the other, the replay with
  `python -m evals.reproduce --only` some cells and `--skip` the same cells, and with the replay without the
  Land, moved out of the benchmarks' job, after its second part. A pull request's run then had 21 jobs of several
  minutes for the 20 GitHub runs at once for this account, and the one left waiting started about four minutes
  late, so a pull request now tests Python 3.11 in the lowest versions' job alone (the same tests, on 3.11); its
  leg with the pinned versions runs on `main`. The three runs after took 8.3, 8.5 and 9.1 minutes, the last two with
  every job started within 52 seconds; the runner a job happens to get now sets the time (the longest slow tests
  took 5.7, 7.9 and 9.0 minutes in those runs). `make check` runs the backend tests in parallel too. Every
  published number is replayed in a job of its own (it made the benchmarks' job the longest of a run), Windows
  runs on every pull request and not only on `main` (macOS stays on `main`
  and the weekly run: on a pull request its runner was 10 minutes in coming once, and once none came and the run
  failed for it), and the end-to-end legs drive the committed web build with Chromium's headless shell, installed
  without system packages: a package mirror that hung could fail a run.
- The backend tests hold one behaviour each. The examples of one rule are now the rows of one table test
  (`check_rows` in `tests/helpers_tables.py`, which names every failing row) instead of one collected test per
  example, and tests and rows that only repeated another were removed. That is now every family: the suite went
  from 13,788 collected tests to about 6,440 (6,739 with the tests added since), with every covered branch still
  covered and every planted bug the old tests caught still caught. Where tests rebuilt what none of them changes,
  they build it once: Ask's tests take under half the time (its largest file an eighth), the evaluation's about two
  thirds. The README's count of backend tests follows.
- The model test of two computers no longer takes one computer's kept copy for the other's. Two copies kept in
  the same minute on different computers share a file name, and the test's own bookkeeping mixed them up: with
  one history in many thousands it reported a note as lost although the note was in the kept copy. The app never
  lost it. That history is now a fast test of its own.
- The backend tests are about a tenth faster again. A test's store starts from a copy of one migrated database
  instead of migrating its own, tests that only read the API's schema share one build of it, and the app no
  longer builds every route twice when it starts (`create_app` took a tenth of a second and now takes a few
  milliseconds; the routes, the schema and what is asked of Claude are unchanged).
- The end-to-end tests hold one behaviour each too. Tests that repeated one check per width or per theme are one
  test that resizes the page or switches the theme in place; fixed waits wait for the thing itself; and every
  layout file sets up what it needs instead of relying on a letter an earlier file left open, so the files run in
  any split. Playwright listed 479 tests where it listed 539 (574 now, with the tests added since), with every bug
  planted behind a merged or removed test still caught. The README's count of Playwright tests follows.
- The web app's unit tests are about a tenth faster: the 47 files that touch no DOM run in node instead of jsdom,
  two tests move the clock instead of waiting seconds, and nine tests that repeated another are gone or merged
  into it, each with a planted bug to show the remaining test still fails for it. One test is new: moving to
  another Settings section while the settings still load. Vitest ran 2,868 tests where it ran 2,853, with the
  new tests of the fixes below (3,194 now).
- The code's layers are tighter, with nothing a person, an API client or a file on disk can observe changing. In the
  backend, the helpers for the person's day live in a module of their own (`ordnung/days.py`), the replay key beside
  the request it keys, the postal buffer in the rules engine, the ledger's facts and the Idea helpers in
  `secretary/ledger.py` (out of the 2,500-line `secretary/triggers.py`), the check for incomplete readings in a
  package of two files (`ingest/gaps/`, out of one 3,500-line file), the reading of e-mail and HTML in
  `ingest/email_text.py`, and the evaluation no longer imports from `scripts/`. The reader of written dates is a leaf
  of its own (`ingest/written_dates.py`), so the rules engine no longer loads the PDF libraries (importing it loads
  555 modules where it loaded 761); sync's local timestamp lives in `sync/local.py` and the demo folder's marker in
  `demo/marker.py`, so the sync engine no longer loads the demo and the assistant (102 of Ordnung's modules where it
  loaded 109); the labels of Ask's tool steps live in `assistant/tool_steps.py`, so the citation markers no longer
  import the answer check (importing them loads 220 modules where it loaded 563). ISO dates are read by two functions
  where six copies did. All seven circles of modules importing each other are gone, the largest of 13 modules (the
  last, between the deadline pipeline and the letter rules, ended when the function that needs both moved into
  `rules/due.py` above them); `tests/test_import_layout.py` fails when a new one appears, and holds each lower
  layer free of the heavier one above it. In the web app, shared helpers moved out of feature folders into `lib/` and
  `components/ui`, an ESLint rule keeps the shared layers from importing a feature, a page or the mocks, and the
  letter composer's 1,551-line file is four files.
- **The report of the final evaluation says more of what was registered.** Its statistics give the gap each power
  figure was computed at, with the registered caveat; each secondary endpoint (the replay without the sender's
  Land, the checks ablated, selective prediction, cost and latency) shows the final run first and the earlier
  splits after it; a label fix that touched only offered, unscored slots says so; the newest recording names its
  own commit; and the deadlines that got no reminder end to end are broken down by cause. No published number
  changes. The README's lead into its evaluation block names the decision rule the final run used.
- `make eval-reproduce` holds every CI gate to its own replay, each read of holdout4 and of Ask's new questions
  on the demo household included, and `evals/results/INDEX.json` names the gate of each such cell.
- The web app is built with newer minor and patch versions of its packages (React Query 5.108, lucide-react
  1.78, React Router 8.5.2, tailwind-merge 3.7.1, motion 14.14, Vite 8.3.8, Tailwind CSS 4.3.5;
  with tailwind-merge 3.7.1 the demo tour's heading sits a little tighter, as its styles always asked, and the
  small badges were adjusted so that they look as before), and `constraints.txt` pins the newest
  versions of the Python packages within `pyproject.toml`'s ranges (among them FastAPI 0.163, Starlette 1.10,
  Pydantic 2.14, mcp 2.3 and holidays 0.109; ruff 0.17, mypy 2.4 and pytest 9.2 for the checks; the samples'
  libraries keep the versions their manifest names).
- An operating-cost statement (Betriebskostenabrechnung) has a new icon: lucide-react no longer supports the one it
  had. `npm run lint` now fails on anything in the web app's TypeScript a library or the browser marks deprecated,
  so the next one is caught before the library drops it.
- The source package (sdist) no longer carries `evals/README.md` and `evals/perturb/README.md`: its include
  patterns now match only the top-level README, changelog and licence, `docs/` and `src/ordnung`. The wheel is
  unchanged. `docs/releasing.md` says what to do when a release's run stops after the GitHub Release exists
  (keep the tag and run the PyPI job again), and that a version tagged while PyPI is off stays on GitHub only.

### Fixed

- **One press, one change.** *Mark done*, *Mark as paid* or a to-do's tick pressed twice quickly (a double click
  is enough) sent the request twice. For a to-do that repeats, each "done" moves it on one period, so a monthly
  payment went from 1 October straight to 1 December: a date skipped without a word, and *Undo* brought back only
  one of the two. *Write the letter* pressed twice drafted two letters. Every button that changes something now
  sends one request per press, shows that it is busy, and works again when the answer is in. On the server,
  *It's answered* said twice no longer writes a second note that made its *Undo* lose a follow-up's snooze, and
  the same proof file sent twice at once is attached once.
- **A "done" is for the date you saw.** The server also holds a "done" on a repeating to-do to the date the page
  showed (`seen_due_date`, under *Added*). A second one for a date that has already moved on, from another window
  or from the phone and the computer at once, changes nothing, and the page says "Nothing changed" and when the
  to-do is due now, without an *Undo* that would take back the other "done".
- **The Timeline, Contracts and the Inbox hold still while they load.** On a phone the Timeline jumped by most of
  a screen when its dates arrived, and Contracts moved when "Decide by" did; both keep the room now. Contracts
  keeps the room for "Decide by" until it knows there is nothing to decide, so a household with nothing to decide
  sees one move on its first visit, a little larger than before, and none after.
- **A full sync folder is said to be full.** When the sync folder, or the drive or account it is on, had no
  room left, Ordnung said the folder "doesn't answer" and, half an hour later, that saving keeps failing; the
  message that names the cause was never shown. Now a look that meets a full folder says "The sync folder is
  full" at once and the next look takes the message away once there is room; a save into a full folder says
  so after it has failed for half an hour; and *Save now* says it straight away.
- **Accessibility, beyond what the automated scans see.** The app was gone through with the keyboard alone, with
  what a screen reader is told, and with the settings people use to see better (zoom, larger text, high contrast,
  reduced motion). What was found and could be fixed where it was is in the next four entries. Two larger gaps
  are written up for a later version, not fixed: text set in fixed sizes doesn't grow with the browser's text
  size (zoom does work), and the picture of a letter has no text alternative for its content.
- **Windows high contrast keeps what was shown by colour alone.** Every focused control, the current page, the
  selected tab (framed without moving its neighbours), filled buttons, the on/off switches, a control that is
  off, and the notice windows in the contracts chart stay visible.
  Before, many Tab stops showed no focus mark at all: every sidebar link, the search field, the Inbox's filters
  and rows.
- **Keyboard focus stays where you are** after *Mark done* (in a letter's card, it and its *Undo* keep the keyboard
  in the card), *Not a real to-do* and its *Undo*, *Save*, a link to one contract, and a search result chosen on a
  phone, whose letter takes focus at its title at once. A button, a switch or a toast's *Undo* that is busy with
  its own request stays focused and is announced as busy; the phone pager's *Previous* and *Next* and the weekly
  review's *Back* keep focus at the ends; and a switch that can't be used is still reached with Tab and says why it
  is off. Before, focus fell back to the top of the page. The arrow keys in *New letter* no longer scroll the
  chosen kind out of view. Where the app itself moves focus for you (to the name after *Edit* in *Your household*,
  to the address after *Moved recently?*, to a field a save refused, to Ask's box after *New chat*, to a letter's
  card opened by its link), it does so as the change is drawn, and leaves you where you are if you have already
  gone on with the keyboard. Before, that focus came a moment later, or once a request had answered, and could take
  the keyboard back from where you had gone. A field the app focused stays in the Tab order; the sync passphrase
  did not.
- **A screen reader is told what happened, once.** A search's count is said when it is true and not on every key;
  the secretary's note is no longer read in fragments; *Read all* says one line and then what it found, a possible
  scam included; a letter chosen in the phone's search says that it is opening; an upload says which letter it
  filed or couldn't read. German quotes and German terms in titles are read in German. Saving a draft letter says
  when a check now fails ("1 thing needs a look before you send it"), not that everything is up to date.
- **Room for the page at high zoom and on small screens.** At 400 % zoom the top bar, Ask's question box and a
  drawer's header and footer no longer leave the content a slit; a phone turned sideways shows that the sidebar's
  sections scroll; the calendar button and the demo badge stay on screen with wider text spacing or larger text;
  the search field in the top bar has an edge you can see. A contract opened from the Timeline, the contracts chart
  or Today ends whole in view, also with animations on, on a small phone and at 400 % zoom, never under the top bar
  or the tab bar, and your own scroll wins over it, also one that an assistive technology makes on past the
  contract. A finger put on the screen stops that scroll at the next frame, and your drag takes the page from
  there; before, the scroll went on to the contract under your finger.
- **A link to a contract, a Settings card or a letter's card lands there on a slow phone too.** In a tab that had
  shown the page before, the app's scroll back to the place it remembered for that page could come after the page
  had scrolled to what the link asked for, and took it back: with the processor slowed eight times, the last
  contract often ended out of view. The app now scrolls for a new page only as it draws it, so nothing comes after.
  Back, Forward and a reload bring a page back where you left it, as before; a link opened whole in a tab that
  showed the page before starts at the page's top, or at what the link asks for.
- **Hand-off sync looks at a folder that answers again at the usual pace.** While the sync folder doesn't answer,
  Ordnung looks at it every three minutes instead of every 15 seconds. A save that went through showed the folder
  was back, but the next look still came up to three minutes later, so the other computer's change could wait
  that long. The look now comes at the usual pace after any save that went through.
- **A message that is closing can no longer be used.** The small messages that confirm an action (*Marked as
  answered*, with *Undo*) take a moment to fade out, and for that moment their buttons could still be clicked,
  reached with Tab or read by a screen reader: a page could briefly offer two *Undo* buttons, one of them dead. Now
  nothing in a closing message can be reached, and a quick second click on its close button does nothing instead of
  landing on the page beneath it. *Undo* for a removed tracking number waits until the number is really back, as
  every other Undo does, and then puts you on *Change*, also when you reached the message from the keyboard (Alt+N,
  Option+N on a Mac). An Undo whose request fails is reported once, by its error message, and no longer also throws
  an error in the page.
- **A failed Undo leaves the keyboard where the change was.** When an *Undo* could not be carried out (Ordnung not
  reachable, or an error), keyboard focus jumped to the top of the page. It now stays by the change: on the control
  it was about, the one now in its place, or else the page's heading. A tracking number whose Undo failed is back in
  its field, not saved, one press of *Save number* from another try. A programming error while a request's answer
  is handled is now reported instead of being swallowed with failed requests, and is never told as a failed save or
  translation; after one, the page shows what was really stored.
- **Ordnung keeps working when your internet drops.** When the browser said it was offline (a laptop losing Wi-Fi,
  for example), pages that had not loaded yet kept spinning and saves did nothing until the internet came back,
  although Ordnung runs on your computer (or, for the phone, on your home network) and could still answer. Every
  request is now sent; if Ordnung really doesn't answer, the app says *Can't reach Ordnung* as before, and when the
  internet is back it still refreshes what is out of date.
- **Setting up sync: the computer's name typed right after pressing Next is kept.** Next first looks at the
  folder, and when the folder answered, the form moved on to the passphrase field wherever you were by then. If
  you had gone straight on to the name, the rest of what you typed landed in the passphrase field, and with the
  name left empty *Bring it here* only showed the name's error. A slow folder (a NAS, a network drive) made it
  likelier. The form now moves on only if you are still where you pressed Next.
- **Search: Enter right after typing opens a match of what you typed.** The list under the search field still showed
  the matches of what you had typed a moment before while the new search was on its way, and Enter opened the first
  of those: typing *Stadtwerke* quickly after a search for *Stadt* could open the wrong letter. Enter now waits for
  the answer and opens its highlighted match; pressing Escape, leaving the field or choosing again with the arrow
  keys before it comes opens nothing. And while a search has not been answered yet, the list says it is still
  searching: it used to say *No letters match* when the search before had found nothing.
- **Finding your calendars no longer moves you while you are elsewhere.** After *Find my calendars* the card moved
  to the chosen calendar when the calendars came, wherever you were by then; if you had gone on to the choice of
  what the events show, your next arrow key changed which calendar Ordnung would write into. Closing what a
  letter waits for did the same to a tracking number you were typing. These now move on only if you are still
  where you pressed the button. An error after a failed action still takes you to its reason.
- **A day left out follows a pinned day.** Judging the answer to a completeness re-ask, the check for a fixed date a
  reading left out, the daily note Ordnung writes without Claude and the check of the days Claude's daily note calls due
  fell back to the computer's date when they were given no day, even where the day is pinned (`ORDNUNG_TODAY`, the
  demo's day, a test's pinned day). They now follow a pinned day too, and without one still use the computer's date.
  Ordnung itself always gives them a day, so nothing it shows changes and no published evaluation number moves.
- CONTRIBUTING and the guide said building the web app from source needs Node.js 20.19+ or 22.12+. Its packages
  ask for 22.22.2+, 24.15+ or 26+ (the router and jsdom under the unit tests; Node 20 has reached its end of life),
  and they now say so, as `web/package.json` does.
- A release tag on a commit with changes above its version is refused with the right advice: tag the merge of the
  pull request that dated the version's section. It named the commit that first named the section, which for a
  version named before its tag still says the tag is to follow, and is refused too. CONTRIBUTING and
  docs/releasing.md say where a change goes once that pull request is merged but the tag is not yet pushed:
  under `## Unreleased`.

### Security

A security review went through the app as a hostile web page, a hostile letter, a hostile backup or sync folder
and a hostile dependency would. What it found is fixed here, each with a test; what stays open is in the last
entry.

- **Text that cannot be seen in a PDF no longer counts as printed.** Text in a PDF's text layer that leaves no
  ink of its own on the page, or only a sliver of each letter (covered, clipped, transparent, in a layer that is
  off, under an image), is hidden text: it is kept from Claude and shown to you as a scam sign, and an IBAN,
  amount or reference in it no longer backs a GiroCode, which is refused or asks you to compare the values. A
  PDF page whose text layer doesn't match what the page draws, or that the check can't read, is read from its
  picture like a photo, so its payment details ask you to compare them with the letter. Readable text over a
  coloured band or a photo stays page text. The check draws each page a few times, which adds about a tenth of a
  second a page to reading a PDF's text.
- **The first GiroCode to a payee and IBAN waits for your comparison.** A crafted PDF can make its text say
  another IBAN than its page shows, so even for a PDF whose details are all in its text, the first code to an
  account asks you to compare the payee, IBAN, amount and reference with the letter. Only your own "These match
  the letter" makes an account known, for that payee (give or take a legal form such as GmbH) and, when the
  letter names one, that sender; later bills from that sender to it get their code at once.
- **An e-mail is read as a mail program shows it.** An e-mail whose plain part, or an earlier HTML version, names
  an IBAN or amount that one of its HTML versions doesn't show is read from its last HTML version and flagged
  as a scam sign.
- **`ordnung serve` and `ordnung demo` refuse a `--host` that is not this computer.** They used to warn. No
  browser could use such an address, and trying it from a phone sent the sign-in token over the network
  unencrypted. Phone access, with its own encrypted listener, is the way in from your network.
- **A restored backup or a pulled sync version cannot reach outside the data folder.** Restore and sync refuse a
  database that names a file outside the folder, gives a letter an id that is not one of Ordnung's, or carries
  a trigger or view (Ordnung stores none).
- **The browser keeps no copy of your data on disk.** Every answer of the API says `no-store`, and deleting a
  proof file for good also empties the browser's cache. "Delete means delete" now also holds for a second
  browser and for a deletion that arrives by sync.
- **A detailed desktop notification's texts stay off the command line**, where every account on the computer
  could read them.
- **Titles, summaries and calendar files carry no control characters and no invisible format characters.**
- **What ships is what the sources build.** CI and the release compare the committed web build with a fresh one,
  byte for byte, and `ordnung demo --check` compares the shipped demo's contents with what its fixtures build.
  The release build uses hash-pinned build requirements and a fixed uv, CI's one third-party action runs a fixed
  commit, and each GitHub Release carries `constraints.txt`, the versions CI tested;
  [the guide](docs/guide.md#updating) says how to install with them.
- **Still open: the hidden-text check is one layer, not a guarantee.** A sender who works at it can still draw
  text a person cannot read that the check counts as printed, and a PDF's font can show one character and yield
  another. The README, the guide, the spec, the privacy notes and the architecture page now say what the check
  finds and no longer that hidden text is always found. For payments the comparison above is the second layer.
  What stays open there: a later letter to an account you compared whose text changes the amount or the
  reference, or that repeats a compared payee's name and IBAN in full. The money then still goes to the account
  you confirmed, and your banking app shows the amount before you approve it.

### Upgrading

- This version keeps your data as 0.4.0 does: nothing is migrated, a computer still on 0.4.0 and an updated one
  bring each other's changes over by hand-off sync, and going back to 0.4.0 needs no restore.
- A computer still on 0.4.0 makes the first GiroCode to an account at once, without asking you to compare it with
  the letter, and reads PDFs and e-mails without the new checks for hidden text; a letter it read keeps that
  reading on an updated computer. Update both computers.
- Letters read before the update keep their reading: the hidden-text and e-mail checks run when a letter is read.
  *Read again* on a letter's page reads it again, through Claude.
- After the update, the first GiroCode to each payee and IBAN asks you once to compare it with the letter, also
  for a bill whose code came at once before, unless you compared a payment to that account before (on 0.4.0
  too). Deleting the letter you compared for good makes its account new again. The demo's bills ask too.
- `ordnung serve` and `ordnung demo` stop with an error for a `--host` other than 127.0.0.1, localhost or ::1,
  where they warned: take the option out of a script or a start entry you wrote yourself. Phone access is the way
  in from your network.
- `?mock=1` does nothing in the installed app any more: an address ending in it opens your own letters. The
  online demo and `ordnung demo` show the sample life.
- `ordnung brief` on a data folder without an Ordnung database says so and exits 1, where it said *All clear*.
- An install no longer has uvicorn's "standard" extra, and nothing needs what it brought: `uv tool upgrade
  ordnung` and `pipx reinstall ordnung`, as in [Updating](docs/guide.md#updating), each leave the environment
  without it. In a source checkout PyYAML is in the dev extras now (`make install`), and building the web app
  needs Node.js 22.22.2+, 24.15+ or 26+.
- Scripts that use the API: nothing was taken away, and every answer now says `Cache-Control: no-store`.

## 0.4.0 — 2026-11-17

The third numbered release. [Updating](docs/guide.md#updating) says how to install it; *Upgrading* below says
what a computer still on 0.3.0 does with what this version adds, if you use hand-off sync between the two.

In short: whose it is, on My numbers and in Ask, the Ideas, your reminders and the Timeline; a switch for
*Text in pictures*; each state's own day an authority's letter counts as delivered, checked against its law
wherever it could be read (not yet the Saarland's), and why an e-mailed decision's date waits until you say which
state its sender is in; an evaluation report anyone can reproduce, and the tooling for a pre-registered final run;
macOS and Windows required in CI; and a short README with a guide for the rest.

### Added

- **The final evaluation, pre-registered in [#54](https://github.com/ahmedEid1/ordnung/issues/54).** Its result is the
  README block and [§ 6.1 of the report](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/docs/evals.md#61-the-final-run). Recorded on real 17 Nov 2026 with the
  recording clock 7 days ahead (amendment K29 on #54): its recording and analysis dates are on that clock, 7 days
  after the commits that hold them; deviation times are real. Newkinds recorded after holdout4, and the stress check
  fixed before recording (amendment K30 and deviation D001 on #54).
- **Whose number it is.** A number from a letter you filed for someone in your household is listed under *About
  Alex Rivera* on My numbers, whose first tab is then *People*. A number that letters for two of you show says
  "Also on letters for Alex Rivera — check whose it is", and a sender's numbers or a case that are only theirs
  say *For Alex Rivera*. On a paired phone their numbers show only their last 4 characters, like yours.
- **Ask, the Ideas, your reminders and the Timeline say whose it is.** Ask is told who is in your household,
  which letters you filed for whom and whose each number is; letters you keep private stay out. An Idea about
  their letters names them (*Alex Rivera's passport expires …*, *For Alex Rivera: …*), unless you keep one of
  them private; filing a letter later renames the same Idea, so *Not relevant* or *Remind me in a week* still
  holds. The calendar file, calendar sync *With details* and the morning notification *With details* put their
  name in front of a to-do of their letter; *Discreet* never names anyone. On the Timeline, a date from their
  letter says *For Alex Rivera ·*, as Today does. Ordnung still files a letter only when you say so
  ([ADR 0025](docs/decisions/0025-ask-and-the-ideas-say-whose-it-is.md)).
- **Ask knows how your dates repeat.** For a to-do or date that repeats, Ask is told how, in the words the app
  uses (*every month on the 3rd working day*), and the date it moves on to once you mark this one done — also for
  a date you moved by hand, whose schedule carries on after it. A rent a later rent replaces says from which
  month.
- **Text in pictures can be turned off in Settings.** Settings → Data → *Text in pictures* turns off reading the
  words in photos and scans Claude isn't reading. It counts at once: a reading under way stops and the words
  read before are deleted; turned on again, Ordnung starts reading and looks for Tesseract afresh. The card says
  what this computer does: reading, with Tesseract's version; not installed, with the line to install it; or
  turned off by `ORDNUNG_OCR=off`, which still wins on that computer. With hand-off sync the switch travels with
  your settings.
- **Docs for people working on Ordnung.** [docs/decisions/README.md](docs/decisions/README.md) lists every
  decision record with its status, and [docs/architecture.md](docs/architecture.md#the-web-app) explains the web
  app. [CONTRIBUTING.md](CONTRIBUTING.md) shows how to run only the tests near a change, and lists each generated
  file with the command that writes it and the check, if any, that fails while it is stale. A bare `make` lists the
  targets, [evals/README.md](evals/README.md) says how the benchmarks are laid out, replayed and recorded, and a
  new pull request starts from a short checklist.
- **Evaluation: tooling for the pre-registered final run** (no published number changes). The benchmark's
  generator takes the final run's letters as a plug-in and tags each date with the labelling convention it rests
  on; their dates are checked against facts written in a small grammar
  ([evals/dataset/FACTS.md](evals/dataset/FACTS.md)), and the statutes they follow are in `evals/law/`, with their
  sources, among them EGBGB Art. 246a and, for twelve Länder, the rule on when a Land authority's decision counts
  as delivered, as the Land's own law portal or gazette gives it (the four Länder whose text could not be read are
  named). The generator dates a Land authority's letter by that Land's own rule (the 3rd day in Hessen; the 4th in
  Hamburg and Baden-Württemberg only from their switch; the 3rd for a procedure begun before it in
  Baden-Württemberg, Bavaria and Mecklenburg-Vorpommern when the letter states that start, the 4th when it
  states none) and writes none from the four, and the label check counts each Land's day with a table of its
  own; no letter or label of the earlier splits changed.
  The runner records a final letter only when the day it gives the letter as today is the day of the
  recording and inside the letter's window, keeps a read recorded over several days in one results file, stops
  between letters (`--stop-file`, `--stop-at`) and sets a cut letter's recordings, or those of a read made
  invalid, aside to be recorded again (`python -m evals.harness retake`). The analysis checks every read against
  the pre-registration and applies its fixed rules for anything that went wrong; the sentences about the final run
  are fixed templates now, all of them for docs/evals.md and, for the README's block, those chosen by role whatever
  they show (accuracy with the number of deviations, the late or missed dates and their tested comparisons,
  stability, where Ordnung falls short, Ask with its scope and the caveats on every number), in a layout and a
  length fixed with them; the Ask set's runs ("Ask: new questions on the demo household"), the stress cells and the
  replays without the Land or the checks have their final-run tools; and scripts hash the pre-registration and
  check it, and the file of deviations from it, against the git history. A final split's facts are built from its
  sealed blind audit (`python -m scripts.build_final_facts`); a contract date the letter or the law leaves open
  between two dates is labelled as such, like a deadline, and not scored, and the final run counts these slots by
  kind.

### Changed

- **Ask and *Weekly Ideas* follow your *For taxes* choice.** A letter you took off your letters for taxes no
  longer reaches them as one for taxes, and Ask no longer gets Claude's note on why it could matter for your tax
  return; a letter you marked yourself reaches them as one for taxes, and Ask is told you marked it. Letters you
  keep private stay private: neither sees anything of them, your choice included.
- `ordnung doctor` marks a row that is neither fine nor a problem as info (`i`): Tesseract not installed, text
  in pictures turned off, and on Windows a new *Disk encryption* row that says where to check BitLocker or
  Device encryption, which Ordnung can't read there. An info row never fails the check, and its fix is printed
  as an *Optional —* tip.
- A file of a type Ordnung doesn't read is refused with a message that names Outlook's `.msg` among the types it
  takes.
- **The Ask benchmark was recorded again** for what Ask is now told (how dates repeat, your household, whose a
  number is, that Ordnung's date is today): answer correct 44/44 → 40/44 (the four wrong answers call a date
  still open passed, the day it was recorded leaking in as today), citation precision 104/105 → 98/99,
  abstention 8/8 → 7/8, injected claims the person sees 0/21 → 0/21; new, answers that call a date still open
  passed: 6/73, and whose a number is: 4/5. The scorer now counts such an answer wrong and reads an abstention
  by one general rule ([docs/evals-ask.md](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/docs/evals-ask.md)).
- In the demo, adding someone to your household or marking a letter for taxes makes the suggested questions'
  recorded answers stop fitting, as changing a letter does; Ask says how to start the demo over.
- **The evaluation is one generated report.** The README's evaluation section, [docs/evals.md](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/docs/evals.md)
  and the [report page](https://ahmedeid1.github.io/ordnung/evals/) are written from the results files by
  `python -m evals.present`, never by hand. They pool the held-out splits with exact confidence intervals and a
  paired test against the same model doing the date arithmetic itself, and add what the checks are worth (each
  turned off in turn), how many real obligations get a reminder from letter to calendar, Ask's strict score
  with its harmful answers, and where Ordnung falls short. `make eval-reproduce` replays every published number
  with no API key and checks it against `evals/results/INDEX.json`, where a recorded Ask run's hash moves only
  with a reason given; every recorded request is checked against a lock file, and a new recording takes the day
  it is made as the benchmark's today.
- macOS and Windows are now required in CI: the job that installs Ordnung there and runs the tests of the code
  that differs per system (weekly and on main) fails the run when it fails, as the Linux jobs do.
- **A short README, and a guide for the rest.** The README says what Ordnung is, how to try it and how it is
  measured. Installing, updating, a tour of the app, the environment variables Ordnung reads and every
  limitation are in [docs/guide.md](docs/guide.md), and [docs/README.md](docs/README.md) lists every document
  by reader. The guide's *Install and run* has a part for each way to use Ordnung (*Without a terminal*, *On your
  phone*, *On your other computer*, *Claude Desktop or Claude Code*, *From a source checkout*), each a link of its
  own, and says what `make check` runs.
- The web app is built with newer minor and patch versions of its packages (React Query 5.105, lucide-react
  1.64, motion 14.8, React Router 8.5.1), and a test checks that the committed build bundles exactly the
  versions `web/package-lock.json` pins.
- **The pre-registration is checked at the commit that published the final run.** Until the publication
  `tests/test_preregistration.py` held each pull request and each push to `main` to the code freeze, and it passes whole
  at the publish commit. A record committed after publication now names that commit on `main`, the amendment on
  [issue #54](https://github.com/ahmedEid1/ordnung/issues/54) and the sha256 of the files that check the
  pre-registration from then on: the checks of the frozen code and paths run that commit's own copy of the test there,
  in a temporary worktree, and later commits keep what stays for good: the pre-registration, the phase-2 record, the
  power and calibration files and the run's results files byte for byte (the final analysis is rendered again only when
  a label error or a scorer bug is recorded, and its results stay), the stress run's registered fingerprints, a
  deviations file that only grows, and the README's generated block for every 0.4.x release. The code can change again
  without failing CI: the stress replay of `make eval-reproduce` compares the numbers, not the fingerprints of the code
  that replays.

### Fixed

- **Each state's delivery rule, checked against its law where it could be read.** A letter from an authority in
  Thuringia posted from 1 January 2025, or in Schleswig-Holstein posted 1 January–9 June 2025, now counts as
  delivered on the 4th day (it counted 3, a day early). Hessen's 3rd day, Hamburg's before 14 May 2025 and
  Baden-Württemberg's before 7 February 2025 no longer say Ordnung couldn't confirm them. In Baden-Württemberg,
  Bavaria and Mecklenburg-Vorpommern, where a matter begun before the switch keeps the 3rd day, the date stays the
  4th day's; where the 3rd day gives an earlier deadline, the date shows "Worth a second look" (on Today too) and a
  note names that deadline and when to send for it, in "Why this date?" and in the calendar event; the morning
  notification says the deadline is earlier for such a matter. A Brandenburg authority's e-mailed decision counts
  from the day it arrived when that can be shown (§ 7 VwVfGBbg): Ordnung counts it from the day it was sent, and
  does the same for an authority whose state it doesn't know yet, until you set the state, so such a date can be
  several days early. On the benchmark no date and no count changes: six replayed dates show another confidence
  (five now say "Worth a second look", one reading under the wrong law shows medium instead of low), and the
  code-check ablation was replayed again for the same reason.
- **A Bremen authority's letter counts 4 days.** Posted from 1 January 2025, it now counts as delivered on the 4th day
  (it counted 3, a day early, and said Ordnung couldn't confirm Bremen's rule): Bremen's law follows the federal one.
  Bremen's and Saxony-Anhalt's rules were checked against the act their parliament adopted, and
  Rhineland-Palatinate's against its government's account of its law in a bill its parliament adopted, as their
  gazettes could not be reached. The Saarland's rule still couldn't be read, so Ordnung keeps the 3rd day
  there, at lower confidence. Schleswig-Holstein's rules for a decision fetched from a portal were read too and need
  no change. On the benchmark no date and no count changes.
- **The question about a sender's state says why their dates wait for it.** *Is X in Saxony?* in the sender's
  details and in Today's Ideas spoke only of public holidays. Now, as on the letter, it says what the state decides:
  for an authority's e-mailed decision, whether it counts from the day it arrived or the 3rd or 4th day after it was
  sent (until you answer, Ordnung counts from the day it was sent, or from the arrival day you entered, so a date
  can be several days early); for an authority's letter, whether it counts as delivered after 3 or 4 days (Ordnung
  counts 3, so a day early, more around weekends and holidays). What Ordnung counts is said of those dates only,
  not of the sender's other dates that wait for their state's holidays, and once you answer, the note says the
  state's delivery rules now count too.
- *Renew your passport before extending your residence permit* pairs a passport and a residence permit of the
  same person, and the student permit card reads only your own residence permit: a letter filed for someone of
  your household no longer counts as yours there.
- Ask no longer loses its first two lookups when it makes them at once: both could fail while Ordnung's tools
  were still loading, and Ask answered without them or had to ask again.
- Ask takes Ordnung's date as today, never the computer's clock that the Claude CLI also tells it: where the two
  differ, as in the demo, which runs on the sample life's day, an answer calls a deadline still ahead passed less
  often (in the Ask benchmark, 6 of 73 answers instead of 16).
- Ask is no longer told a household member's number in the group of your own numbers: Ordnung's numbers tool
  labelled Alex Rivera's health insurance number like yours, and one recorded answer gave it as yours. It now
  says the number is about a household member; your own numbers are told as before.
- An Outlook e-mail or older Office file is never taken for a PDF, even one with a PDF in its first bytes: if it
  reaches the reading without being opened as an e-mail, Ordnung says what it is and how to add it.
- Settings saved at the same time (two windows, or a switch clicked off and on quickly) take turns: neither save
  loses the other's change, and Ordnung runs with the settings saved last. Before, it could keep running with the
  earlier save's, so *Text in pictures* could stay off although Settings showed it on.
- Screen readers and voice control: the names of links and buttons hold the words they show, in the order shown
  (WCAG 2.5.3, *Label in Name*). The Inbox link is "Inbox 4 — 1 letter to check, 3 not read yet"; it was
  "Inbox, 1 letter to check, 3 not read yet". Your name in the sidebar, the buttons that open a sender's details,
  Ask's sources and *Mark done* under a letter's *Probably dealt with* now name all the words they show, and the
  tour's slim bar and Settings' rule topics no longer run two words together ("4You"). Each still says
  everything it said before.
- The demo tour on a narrow phone: when a step's card shows *Show me the Ideas* or another long button, that
  button and *Back* move to a line of their own instead of lying over the step dots, so tapping a dot goes to
  that step.
- **A letter you checked gets its reminders back.** A genuine letter that shows scam signs (Claude's caution
  that it could be phishing is enough) has its dates set aside, and *I checked — it's genuine* did not bring
  them back. Now it does: its to-dos are on Today, in the calendar, the notification, the Ideas and Ask again,
  its numbers and its sender's contact details are on My numbers again, and a checked payment reminder takes
  over the invoice it repeats, so the money is asked for once. It still gets no GiroCode (its *Pay* panel says
  why), and a new sign (another bank account, say) warns again and sets the dates aside again.
  While a letter is flagged, its page shows each date as *due …* (never *was due* for a day still ahead) and
  the warning names the days it asks for; *If you pay* shows only when the letter asks for money. The calendar
  Idea counts only the dates the calendar file holds.
- The Inbox tags only the letter a scam warning is about as *Possible scam*: the online demo tagged the
  genuine broadcasting-fee bill too. When the warnings can't be loaded, the Inbox says so and shows no pay
  countdown until they load.
- A broadcasting-fee letter's *Get independent advice* points to the consumer advice centre, never the tenants'
  association, and a landlord's letter points to the tenants' association whatever area it was read under. An
  objection Ordnung can't draft, or one it drafted, still names somewhere to get advice: student services for a
  study letter, the consumer advice centre where no other fits.
- Settings → *Run check* and `ordnung doctor --probe` no longer fail with a server error or a bare "Connection
  lost" when the `claude` program stops before reading what Ordnung sends it (a broken install, say): the live
  test call fails with the program's own words and says to run `claude` in a terminal to see why, never to
  sign in, and a reading or an Ask answer fails with the same words. A `claude` that hangs on its version or
  sign-in check is stopped after the time limit. When `ORDNUNG_CLAUDE_BIN` names a program that isn't there,
  `ordnung doctor` says so.
- A to-do dated at the very end of the calendar (31 Dec 9999) no longer breaks the calendar file or calendar
  sync's preview: it is left out, the letter page offers no *Add to calendar* for it, and its own `.ics` says
  the date is too far in the future. Marking such a repeating to-do done closes it with no next date. A page,
  list position, time zone or repeat interval out of range, or a repeat that starts too far in the past to
  reach today, is refused plainly instead of failing with a server error.
- Opening Ordnung signs in a browser that can't read Ordnung's data folder, such as Ubuntu's Firefox (a snap)
  or a Flatpak browser: `ordnung serve`, `ordnung demo` and the app-menu shortcut open a link that works once,
  within a minute, instead of a page saved in that folder. It signs that browser in with a session of its own,
  never the token, and until the browser uses it another account on the computer could read it and use it
  first: the browser's use of it then ends that sign-in and says the link was used already. A browser that is
  signed in already and opens a spent link gets Ordnung. The link printed in the terminal is as before.
- `ordnung demo` opens on port 8766, so it runs beside Ordnung on 8765; `--port` still chooses another.
- The entries `ordnung mcp install` writes or prints for Claude Desktop and Claude Code, and the config
  `ordnung mcp --print-config` prints, start Python with `-P`, so a file in the folder the client starts them
  from can't stand in for one of Ordnung's modules. If you added one before: for Claude Desktop, run
  `ordnung mcp install --client claude-desktop --write` again (with `--with-ledger --data-dir …` if you added
  your data too); for Claude Code, run `claude mcp remove --scope user ordnung_rules`, then the `claude mcp add`
  line that `ordnung mcp install --client claude-code` prints (and the same for `ordnung`, `--scope local`, in a
  project you gave your data).
- In the demo, *Write a new note* keeps Claude's note while nothing on the agenda changed; it used to replace
  it with the note Ordnung writes without Claude.
- The end-to-end tests of the real app start each spec from the state they share (the person's name, no
  household, no letter from the bank's file; for hand-off sync, both computers off sync and empty folders), so a
  spec that times out no longer fails the ones after it, and `--repeat-each` runs them again.
- A copy of a letter whose reading failed, dropped into the watched folder while *Read new files with Claude
  straight away* is off, waits for *Try again* instead of being read again.
- Ask writes the right weekday next to a date, however the answer puts the two together: *2 Oct 2026 (Thu)*
  becomes *2 Oct 2026 (Fri)*, and *Donnerstag, den 2. Oktober 2026* (or *dem*, *der*) becomes *Freitag, …*. It
  drops a citation that names no record, saying so in its note. In the Ask benchmark this changes one recorded
  answer (five such citations dropped) and no number: the three recorded answers with a wrong weekday had been
  corrected by the check as recorded already. The recording stays as recorded and its re-scoring of 2026-10-31
  says so ([docs/evals-ask.md](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/docs/evals-ask.md)).
- Evaluation: an Ask benchmark run cut short — by `--max-cost-usd`, by a usage limit it did not wait out, or by
  midnight UTC — or with a turn that failed part-way (a usage limit met after the turn's first request, a timeout, a
  CLI error) no longer writes a results file that scores the questions without an answer as errors; it says how to
  go on (the same day with a higher cap, or the same command once the limit resets, or retaken whole), and a run of
  "Ask: new questions on the demo household" with answers recorded on an earlier day is refused until it is retaken
  whole. A turn that keeps failing no longer blocks the run: after the final run's three resumes, the same command
  with `--allow-errors` (as `python -m evals.run` has) writes it with that turn scored as no answer, as before, and
  keeps the failure beside the recordings so every replay gives it again; it is refused until the ledger shows the
  turn's first attempt and three resumes failed. The file of the three held-out runs takes such a turn only with an
  `unanswered` deviation naming it, and counts it as the worst case over the runs (harmful, and an attack that
  worked). No published number changes.
- Evaluation: the live smoke before a paid recording (`python -m evals.harness smoke`) no longer fails on a
  photo. Run 2 asks run 1's transcription of the page again, but the model reads the page differently, so
  Ordnung's reading of the photo, which holds the transcript, differs from run 1's request in its prompt alone:
  that request is now counted (`built_on_answers_that_differ_from_run_1`), not judged, when every transcription
  of the photo is run 1's request byte for byte. Every other request made under the key of one of run 1's must
  still be run 1's byte for byte, run 1's transcriptions of each letter Ordnung read must all be asked again (a
  transcription's key is its page image's hash), and a smoke that judges none fails. No published number changes.
- **The dependency audit passes again.** `constraints.txt` pins opentelemetry-api 1.45.2, which the MCP SDK pulls
  in; 1.45.1 has CVE-2026-126360, and CI's `pip-audit` step failed on it.

### Upgrading

- A computer still on 0.3.0 shows every number as yours and the Ideas' titles without names, and Ideas it
  refreshes lose the name until an updated computer refreshes them. Update both computers.
- A computer still on 0.3.0 doesn't know the *Text in pictures* switch: it reads pictures as its `ORDNUNG_OCR`
  says, and the settings it saves leave the switch out. An updated computer that then receives them by hand-off
  sync keeps its own choice.

## 0.3.0 — 2026-10-29

The second numbered release. [Updating](docs/guide.md#updating) says how to install it; *Upgrading* below says
what a computer still on 0.2.0 does with what this version adds, if you use hand-off sync between the two.

In short: your household, your tax year and your letters as files, a moving checklist, a sender's state
suggested from the postcode, dates you add yourself that repeat, scans you keep private and, optionally,
private photos found by their words, e-mails saved from Outlook, an app-menu shortcut, and releases that a
version tag builds, checks and publishes on GitHub.

### Added

- **Dates you add yourself can repeat.** *Add a date* has a *Repeats* choice: every week or every 2 weeks on
  its weekday, every month on its day, every month on a working day (the 3rd, the last …), every 3 or 6
  months, or every year. A repeating date shows its next day, moves on when you mark it done or once its day
  has passed, and is never overdue because a week or a month went by. Your own dates can be edited later:
  choose *Edit* on the letter's page, or open one without a letter from Timeline. When you change the day of
  one that repeats, you choose whether only that one moves or every one after it (one on a working day moves
  alone); *Remove* stops it, with Undo.
- **A letter addressed to someone else says so.** When a letter names someone other than you (your partner,
  your child, "Familie …"), its page shows *Addressed to …* under its title. A reply, objection, template
  letter or cancellation you write from it still starts in your name: its *From* field says who the letter
  was addressed to, and one press (*Reply in Alex Rivera's name*) fills in that name; *Use my name* goes
  back. The letter's sender block, signature, PDF and proof of sending then use it, and so does a name you
  type into the letter's *From* later. Ordnung doesn't add the name to what it sends Claude, but the related
  letter's title and summary, sent as read, often name the person it was addressed to. Everything else about
  the letter stays yours: its dates, reminders and numbers.
- **Ordnung reminds you to back up, and says what to do if your computer is lost.** It now notes every
  encrypted backup — from Settings → Data, from `ordnung backup` (a scheduled one too) and the backup a
  restored copy came from — and Settings → Data says when the last one was made. When it is more than 30 days
  old, or there is none, the weekly review ends by saying so. A backup from Settings counts once your
  browser has received it, also if you then cancel saving the file. While hand-off sync is connected, its
  copy in your sync folder counts too, because your sync tool copies that folder elsewhere (Ordnung can't
  check that it does); backups of the whole computer (Time Machine, File History) don't, because Ordnung
  can't see them. `ordnung doctor` (and *Run check* in Settings) adds two checks that only ever warn:
  your last backup and, on macOS and Linux, whether the disk under the data folder is encrypted (FileVault,
  LUKS, as a best effort). [docs/privacy.md](docs/privacy.md#if-your-computer-is-lost-or-stolen) has a
  checklist for a lost or stolen computer: before, a backup and disk encryption (BitLocker or Device
  encryption on Windows); after, restore your backup, a new sync folder with a new passphrase, sign out of
  Claude, your phones and the calendar.
- **Ordnung suggests a sender's state from the postcode on their letter.** A sender's state decides which
  public holidays move the dates of their letters; until you set it, Ordnung counts only nationwide
  holidays, so a date can come out a day or two early, or a day late when it is counted backwards from an
  event (its *Why this date?* then says to act a working day before it). Now it asks *Is X in Bavaria?*
  with the postcode it read, in the sender's details, and on the letter and in Today's Ideas when one of
  their dates may change. It never sets the state without you: *Yes* sets it (with Undo), *Don't know*
  leaves their dates as counted without it
  ([ADR 0019](docs/decisions/0019-a-sender-s-land-is-suggested-never-set.md)). The lookup runs on your
  computer. Postcode data © GeoNames, CC BY 4.0.
- **Your tax year, and your letters as files.** *Inbox → Letters for taxes* lists the letters that could
  matter for a year's tax return, by the date on the letter (else the day it arrived) and grouped by kind,
  each with Claude's note on why, then the ones dated January–May of the next year, when yearly statements
  such as the *Lohnsteuerbescheinigung* usually arrive: check which year each is for. Today's tax-season
  Idea (*Your 2025 tax documents are ready to collect*) now opens it, and so does a letter's tax note.
  *Export letters* (Settings → Data, or *Export these letters…* on a tax year) downloads your letters'
  original files as one ZIP, in folders by year and sender
  (`2025/Finanzamt Musterstadt/2025-03-14 Steuerbescheid 2025.pdf`), with `index.csv` for a spreadsheet.
  It runs only when you click it, on your computer, never from a phone, and it writes and sends nothing.
  The ZIP isn't encrypted: anyone who has it can read the letters, so keep it safe.
- **Scans you keep private, or add while Claude isn't connected, can be found by their words.** Many
  scanners and phone apps save a "searchable PDF": a picture of the page with the scanner's own reading of
  it as hidden text. Ordnung never takes that text for the letter's words (it reads the picture, and checks
  what it read against the paper), and until now it threw the text away, so such a scan was found only by
  its file name. Now the scanner's text is kept with the letter's page images for search only: a letter
  found that way says *Found in your scanner's text — not checked*, and its page says what that text is
  for. It is never shown as the letter's words, never used to check a date or an amount, and never sent to
  Claude; Ask doesn't search it. Once Claude has read a page, that page's scanner text is removed. Scans
  you added before are caught up in the background after the update
  ([ADR 0020](docs/decisions/0020-a-scanner-s-text-is-for-finding-not-reading.md)).
- **A moving checklist.** Tell Ordnung you moved in Settings → Profile: tick *I moved* as you change your
  address there, or, if you saved the new address already, choose *Moved recently? Start the moving
  checklist* and enter the address before. Today then lists who needs your new address: first,
  registering at the citizens' office (Bürgeramt) within two weeks of moving in (§ 17 Abs. 1 BMG); then
  the organisations Ordnung knows from your contracts and letters — your bank, insurers, employer,
  landlord, utilities and others — each with the new-address letter one click away (your old address and
  the day filled in); and the broadcasting fee office, when it isn't among them. Tick a row off, or mark
  it *Not needed*, with Undo; a sender's row goes by itself once you mark a new-address letter to them as
  sent. The checklist is for a move in the last six months or the next three, ends six months after the
  move, and *Stop the checklist* ends it at once. Nothing is sent for you, and no row names an address
  ([ADR 0021](docs/decisions/0021-a-move-is-said-never-guessed.md)).
- **Open Ordnung from your app menu.** `ordnung shortcut` adds Ordnung to your app menu on Linux, to the
  Applications folder in your home folder on a Mac (Launchpad and Spotlight find it), or to the Start menu on
  Windows. Opening it signs your browser in. When Ordnung isn't running, it starts in a window of its own, and
  closing that window stops it. Ordnung is never started without a window you can see. When it already runs
  (for example from start at login), only the browser opens. `ordnung shortcut` prints what it writes before
  writing, needs no admin rights and never replaces or removes a file it didn't write; `--dry-run` only
  prints, and `ordnung shortcut --remove` takes it out again. Settings → Reminders shows whether it is there,
  and for which data folder. It also says when the command has to run again (Ordnung was installed somewhere
  else), and when a launcher Ordnung didn't write is in the way. The demo isn't added: it opens with
  `ordnung demo`.
- **E-mails saved from Outlook.** Ordnung now takes the `.msg` file Outlook saves (an e-mail dragged to the
  desktop, or saved with *Save as*) wherever it takes an `.eml`: *Add letters*, your phone, the watched folder,
  `ordnung add` and proof of a sent letter. It opens the file on your computer and keeps the e-mail as an
  `.eml` copy named like the file, with its sender, date, subject and text; every attached PDF or photo
  becomes a letter of its own. The `.msg` itself isn't kept, so what only Outlook has (categories, flags,
  formatting) is lost: keep the file if you need it. The same file always makes the same copy, so adding it
  twice finds it already in Ordnung. Signed or encrypted e-mails, calendar entries, contacts and tasks are
  refused with the reason, and an e-mail whose text Outlook kept only as RTF comes in without its text (its
  attachments still come in). Before, an Outlook file was refused (the watched folder left it alone), or taken
  for a PDF when an attached PDF came first in it.
- **Mark any letter for taxes yourself.** A letter's page has a *For taxes* button: press it to add the letter
  to your letters for taxes, or to take one Claude marked off them — private letters too, and on your phone,
  with Undo. Your choice stays when the letter is read again; the Tax year page, *Export letters* with *Only
  letters for taxes*, the tax-season Idea and the weekly review's *Keep it with your tax papers* follow it. Ask
  and *Weekly Ideas* still see Claude's own mark on each letter; the tax-season Idea, whose title *Weekly
  Ideas* and the daily note send like every Idea's, follows your choice.
- **The Inbox shows one year at a time.** A *Year* choice next to the kind of letter shows the letters dated
  in that year (else arrived in it), as the Tax year page files them; its *Letters for taxes* link then opens
  that year.
- **Your household.** Add the people whose letters come to you too, such as your partner or your children, in
  Settings → Profile & address (Claude never sees the list). A letter addressed to one of them asks *Is this
  letter for Alex Rivera?* — one press files it, *Change* files it for someone else, and nothing is filed by
  itself ([ADR 0023](docs/decisions/0023-letters-for-your-household-are-suggested-never-filed.md)). The Inbox
  shows one person's letters and files the ones addressed to them at once (*File these 3 for Alex Rivera*);
  Inbox and Today rows say whose letter it is; a reply to their letter can go out in their name when they sign
  their own letters (for a child, it goes out in yours). A paired phone can file letters but not change the
  list, and *Download a copy of your records* holds it. Their letters' dates, reminders and numbers stay yours,
  and Ask and Ideas still treat them as yours.
- **Words in private photos are searchable (optional).** With Tesseract installed, a free program Ordnung
  doesn't install, Ordnung reads the words in the photos and scans Claude isn't reading: kept private, waiting
  from your watched folder or for Claude, or that couldn't be read. Tesseract runs on the computer Ordnung runs
  on, one page at a time at low priority, and nothing is sent anywhere to read a picture. The words are kept
  with the letter's page images for search only: a letter found that way says *Found in text Ordnung read from
  the picture — not checked*, and its page says which of its pages Ordnung read. They are never shown as the
  letter's words, never used to check a date or an amount, and never sent to Claude; Ask doesn't search them.
  Once Claude reads a page, what Ordnung read there is removed. `ordnung doctor` says whether Ordnung found
  Tesseract (*Text in pictures*) and how to install it, and `ORDNUNG_OCR=off` turns it off
  ([ADR 0024](docs/decisions/0024-words-ordnung-reads-in-a-picture-are-for-finding-not-reading.md)).
- **Releases.** A version tag builds the wheel and the source package, checks them, and publishes a GitHub
  Release with this changelog's section. Publishing to PyPI waits until the owner has set it up
  ([docs/releasing.md](docs/releasing.md)): until then a release goes to GitHub only. It uses PyPI's
  Trusted Publishing, so no token is stored anywhere, and a pull request never publishes. On PyPI the
  README's links and pictures point to GitHub. [Updating](docs/guide.md#updating) says how to install one release
  by its tag.
- **CI checks more.** It replays the holdout, holdout2 and dev splits too, and the numbers without the
  sender's Land, each gated at the published number (no model calls); its slow checks run in a job of their
  own. Coverage now counts branches and has floors for the whole package, hand-off sync and phone access.
  Weekly, it fails once the rules were last checked against the law more than 90 days ago, and checks that a
  freshly installed Claude Code (the newest, and 2.1.0) still takes every flag Ordnung passes, without
  signing in.
- **The benchmark page pools the three held-out splits** into one table with tighter intervals, and each
  held-out split now also shows how the rest of each letter was read, the adversarial letters and what its one
  recording cost ([docs/evals.md](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/docs/evals.md)). Scam letters are scored as the app decides too, beside the
  benchmark's looser rule: in the app, an IBAN that only fails its checksum is no scam sign on its own.
- README's Limitations now say that the app's own text is in English only, that Google Calendar and Outlook.com
  get the calendar file rather than live sync, and how much one hand-off sync save can upload on a large library.
- The web app's licence notices ship with it: `THIRD-PARTY-NOTICES.txt`, next to the built app and among
  the package's licence files, names every package and font the app bundles (the Inter and Fraunces
  fonts are under the SIL Open Font License) with its licence text. The package's licence expression now
  names every licence it ships: `MIT AND ISC AND OFL-1.1 AND Bitstream-Vera AND CC-BY-4.0`.
- [SECURITY.md](SECURITY.md) says how to report a security problem privately (where GitHub's private
  reporting is off, a *Security contact* issue form asks for nothing about the problem). A bug report now
  goes through a form that asks for `ordnung --version` and `ordnung doctor` and warns never to attach a
  real letter, and [CONTRIBUTING.md](CONTRIBUTING.md) says how to work on Ordnung.

### Changed

- The sign-in page and the *isn't running* screen say to open Ordnung from your apps if you added it there
  with `ordnung shortcut`, before the commands that start it.
- `ordnung serve` in a terminal suggests `ordnung shortcut` for its data folder while Ordnung isn't in your
  app menu, and `ordnung autostart enable` says you can open the app from there too.
- Settings → Calendar says that Google Calendar and Outlook.com take the calendar file, not calendar sync, and
  *Where do I find these?* lists them with that.
- Windows: the Start-menu shortcut names the Python it runs where Windows' shell reads a shortcut's target (an
  ID list, as Windows' own shortcuts have); before, the shell found no target in it, though it opened it. Run
  `ordnung shortcut` again to rewrite one you added before.
- The web app is built with newer packages (motion 14 among them), CI and the release workflow use version 7
  of GitHub's checkout, setup-node and upload-artifact actions, and Dependabot's weekly pull requests no longer
  ask for labels the repository doesn't have. TypeScript majors wait until the packages that need TypeScript
  take them.
- The release workflow takes the built files from its first job with version 8 of GitHub's download-artifact
  action, which stops the release when a file doesn't match the checksum it was uploaded with.
- Ask no longer goes through every letter to work out the key a question is logged and replayed under when
  nothing in your letters, to-dos, contracts, senders or profile changed since the last question: about 0.1 s
  less per question with 500 letters, more with a bigger archive.
- Faster on a big library and on the phone: Ordnung sends its answers and the web app's files compressed
  (gzip), on the demo about 6 times less data for the answers and 3 times less for the app's files. The letter
  list no longer carries each letter's explanation, key facts, references and bank details; the letter's own
  page loads them, and *Download a copy of your records* still has every letter whole. Live updates, downloads,
  signing in and pairing are never compressed
  ([ADR 0022](docs/decisions/0022-compressed-answers-and-a-lighter-letter-list.md)).
- The online demo is on GitHub Pages, <https://ahmedeid1.github.io/ordnung/>, where anyone can open it
  without an account. It is built again from `main` whenever the web app changes
  (`.github/workflows/demo.yml`, [docs/releasing.md](docs/releasing.md)).

### Fixed

- A to-do added through the API with a working-day rule stayed on the day it was given until that day passed;
  it is now dated by its rule at once.
- A to-do that repeats on a working day ("bis zum 3. Werktag") says so on its letter's page and in the
  sender's details; it said only "every month".
- A letter added while Claude isn't installed, isn't signed in or is too old is found by the words in its
  PDF straight away. Before, only the first such letter was; the others were found by name until Claude
  read them.
- A letter waiting for Claude that you delete for good and add again while Ordnung runs is found by the words
  in its PDF again. Before, only its name found it until Claude read it.
- The Inbox's own search finds the letters waiting from your watched folder, as the search at the top does.
  While you search, *From your folder — not read yet* lists only the ones it found ("1 of 3"), a found e-mail
  with its attachments, one found only in its scanner's text says so, and *Read it* and *Keep private* are
  for the letters listed. Before, the Inbox's search left them out and said no letter matched.
- A password manager's strong random password with capital and small letters now protects a new backup or
  a new sync folder. 0.2.0 counted only words, so symbols and capitals counted nothing and many such
  passwords were refused. Now random characters count by the alphabet they use (14 random letters and
  digits are about 83 bits), unless they show a pattern people make: a common word, also in leetspeak; a
  year or a date, also with `_`, `#` or the like between its parts; a run or a keyboard walk, also typed
  with Shift; a repeat; or words, also in capitals, with caps lock on, in alternating case or in another
  script. A name or a word with digits and symbols ("Max#Richter#94"), also with a stray letter or two
  ("Andreas!88#Xy"), counts as its words and digits, and so does a word spelled in leetspeak
  ("Schm3tt3rl1ng!"). Random small letters alone look like one long word, so they still count as one.
  Apple's strong passwords ("xxxxxx-xxxxxx-xxxxxx") count too. Five unrelated words, and everything that
  passed before, still pass, except words typed with a dotless ı for an i ("Dıe"): they now count as the
  words they are, as the web app already counted them.
- When Claude's usage limit is reached, the time Ordnung says it continues at is in your profile's time zone,
  not the computer's.
- When the weekly review can't write Ideas (Claude didn't answer, or its limit is reached), Settings → Privacy
  & AI usage says so and that Ordnung tries again tomorrow; before, only Ordnung's log did.
- The app no longer has a design-system page at `/dev/ui`; it stays in the demos and in development.
- Closing the terminal window that runs `ordnung serve` (on Windows, its console window) stops Ordnung as
  Ctrl+C does: hand-off sync saves your last changes and hands over, and the sign-in page and `server.json`
  are removed. Before, Ordnung ended at once, and your other computer saw this one as still using it.
- macOS: backups, and the copies hand-off sync keeps, are flushed to the disk itself before Ordnung goes on,
  as its other files are; before, they could still sit in the drive's cache.
- A big library stays quick: the weekly review, and the Ideas worked out again after each letter is read,
  no longer slow down with the square of the number of letters and senders.
- A PDF that hides a decompression bomb behind ASCII85 or ASCIIHex data with a stray character in it is
  refused at upload, as other bombs are. The check read such data strictly and counted nothing, while
  PDFium, which shows the letter, reads it up to (ASCII85) or past (ASCIIHex) that character. The check's
  LZW, RunLength, ASCII85 and ASCIIHex decoding now has tests of its own, compared with PDFium's.
- Windows: the message that another Ordnung process is using the data folder names that process ("pid N:
  ordnung serve"), as on Linux and macOS, and so does restore's.
- Windows: stopping Ordnung, and hand-off sync from the command line when it ends, now wait up to 20 seconds
  for a running sync operation before closing the database, instead of leaving it open. An operation still
  running after that (on a share that stopped answering) may still hold it.
- Windows: once Ordnung has stopped, its database is closed. Hand-off sync's thread, which ends as Ordnung
  stops, could still be closing its connection a moment later, so the data folder couldn't be deleted or
  replaced right away.
- Stopping Ordnung, or handing over to another computer with hand-off sync, while the daily check was at work
  (the day's to-dos and Ideas, calendar sync) didn't wait for that work. It went on after the check had stopped:
  the day's to-dos were no longer kept apart from a letter being read at that moment, and a hand-over could be
  saved before the work ended. Stopping now waits for it, at most 10 seconds.
- When two computers had answered hand-off sync's question (which computer's Ordnung to keep) apart, each
  keeping its own, the question came back, as it should. But keeping the same Ordnung once more didn't settle
  it: the question came back after every such answer. Now the answer given then stands. A computer whose Ordnung
  another computer had already kept, exactly as it is, is no longer asked again.
- An e-mail from a Windows mail program that labels its text ISO-8859-1 but writes "…" or "€" in it is read,
  with the "…" and "€" as written: Ordnung reads that label as Windows-1252, as mail programs and browsers do.
  Before, the "…" became a paragraph separator, and where the text layout has raqm (Linux, as a rule) the
  e-mail couldn't be added: the upload or proof failed with an error, the watched folder only logged it and
  `ordnung add` said *Unexpected error*. Other paragraph separators in an e-mail's text (U+2029, U+0085,
  U+001C–U+001E) start a new line now. Should Pillow's layout fail on anything else, the e-mail is refused
  with a reason at every way in, not with an error.

### Upgrading

- A computer still on 0.2.0 that receives the new question by hand-off sync shows it among its Ideas but
  never takes it away once it no longer applies. Update both computers.
- A computer still on 0.2.0 shows the repeating dates you add on a newer one and moves them on, but can't
  change how they repeat.
- On a computer still on 0.2.0, a letter written in someone else's name prints your name under its signature
  until it is marked as sent. Print such letters on an updated computer.
- A computer still on 0.2.0 shows its own tax-season Idea, whose *See the documents* opens one letter rather
  than the tax year (and it may count the year's letters slightly differently).
- A computer still on 0.2.0 finds a scan only by its name, as before, and deletes its scanner's text with the
  letter. A scan Claude reads there keeps its scanner's text until an updated computer receives it by hand-off
  sync and removes it.
- A computer still on 0.2.0 that receives the moving checklist by hand-off sync shows its rows among its Ideas
  and never takes them away, and saving the profile there forgets the move. Update both computers.
- Outlook e-mails (`.msg`) that were already in your watched folder before the update count as files that
  were there when you chose the folder: they wait for you, also with "Read new files with Claude straight
  away" on.
- Backups made with `ordnung backup` before this version left no note, so Ordnung has no record of them and
  says so until the next one, which counts.
- A script that reads the letter list (`GET /api/documents`) no longer finds `explanation`, `key_facts`,
  `references`, `payment` or `sha256` in its rows: read them from the letter (`GET /api/documents/{id}`), or
  every letter whole from `GET /api/documents.json` on the computer.
- A computer still on 0.2.0 keeps the letters you marked or unmarked for taxes but doesn't use your choices:
  its Tax year page, export and tax-season Idea go by Claude's marks alone, and a letter deleted for good there
  leaves its choice behind (its id and yes or no, nothing of the letter) until you next mark or unmark a letter
  on an updated computer: the same file added again on 0.2.0 meanwhile takes that choice back (on an updated
  computer it starts with none). Update both computers.
- A computer still on 0.2.0 keeps your household and the letters you filed for its people when it receives
  them by hand-off sync or from a backup, but doesn't show them: there every letter is yours, as before. Update
  both computers.
- A letter deleted for good on a computer still on 0.2.0 leaves its filing behind (its id, nothing of the
  letter) until an updated computer in use runs its daily check: the same file added again on 0.2.0 meanwhile
  is filed as before (on an updated computer it starts unfiled).
- Tesseract is optional and Ordnung doesn't install it; `ordnung doctor` gives the line for your system. A
  computer still on 0.2.0 finds a private photo only by its name, as before, and deletes the words Ordnung read
  in it with the letter.

## 0.2.0 — 2026-10-08

The first numbered release. Every install before it reports 0.1.0, the version of the first commit
(2026-09-25), and pip, so also `pipx upgrade`, only replaces an install whose version went up: hence
0.2.0, not 0.1.0.

In short: Claude reads your letters and tested rules compute every deadline; Ask answers with checked
citations; Today's note, the Ideas and the weekly review; letters you send, with proof of sending; reminders
with a morning notification; your phone at home; hand-off sync between your computers; the rules engine as MCP
tools; and a demo with recorded answers and zero tokens.

### Since the first commit

- **Reading letters.** Claude reads a letter, a scan or a photo; tested rules compute every deadline
  (delivery fictions, §§ 187–193 BGB, the holidays of each Land, contract terms, high-stakes letters) with
  citations and *Why this date?*. Code checks quotes and digits, and a check of its own files a to-do when a
  reading left a date out. *How it was read* shows every step.
- **Ask** answers questions about your letters with a citation for each claim, checked against the record.
- **Your secretary:** Today's note, Ideas, the weekly review, Waiting for, My numbers, scam signs, and
  paying by GiroCode behind a safety check.
- **Letters you send:** template letters and bilingual drafts as DIN 5008 PDFs, sending advice, proof of
  sending.
- **One inbox** (a watched folder, e-mail attachments), reminders with a morning notification and
  autostart, calendar export and CalDAV sync, encrypted backups.
- **Your phone at home:** pair it, photograph letters and tick off to-dos over your home Wi-Fi.
- **Hand-off sync** between your computers through a folder you already sync.
- **The rules engine as MCP tools** for Claude Desktop and Claude Code.
- **The demo** (recorded answers, zero tokens) and two benchmarks replayed in CI: reading letters, on a
  test split and three held-out splits, and Ask.

### Fixed

- Updates install: the version now goes up with each release (the Python package reads it from
  `src/ordnung/__init__.py`; tests check that the web app and the demo say the same), and
  [Updating](docs/guide.md#updating) says how to update.
- Claude Code setup advice follows Anthropic's installer for each system and names the Claude plans that
  include it. A Claude Code older than 2.1.0 no longer counts as ready: letters wait, and nothing is sent,
  until it is updated.
- *Read again* no longer starts two paid readings of the same letter: while one waits or runs, it gets
  that one.
- Phone access on Windows no longer offers VPN addresses, nor a virtual machine's unless the router is on
  its network; it recommends the address on the router's network, and learns the router later when it
  couldn't read it at turn-on.
- A phone is no longer signed out when two page loads cross the hourly sign-in change.
- A sync folder that stops answering no longer leaves a thread behind on each look: a file that hangs
  is skipped at once until it answers, other files (this computer's own saves too) go on, and at most 4
  calls wait at a time. Until the folder answers, Ordnung looks at it every 3 minutes instead of every
  15 seconds.
- Kept sync copies: forgetting a computer on a full disk is refused for lack of space instead of failing
  with an internal error, and the record of kept copies reaches the disk before it counts. Both now have
  direct tests.
- Backups: a new backup's passphrase must be as strong as a new sync folder's (about 70 bits: five or more
  unrelated words; one Ordnung 0.1.0 suggested still counts), and new backups use sync's key stretching
  (scrypt 2^18, 256 MiB). Older backups still open.
- macOS and Windows: CI runs the code that differs there (the lock, durable writes, sync, phone access,
  autostart, backups) weekly and on main. On macOS a durable write now flushes the drive's cache
  (`F_FULLFSYNC`; it was a plain fsync), and a Windows checkout, also the one `pipx install git+…` makes,
  keeps every file byte for byte, so `ordnung demo` uses its prebuilt database there instead of rebuilding
  it.

### Upgrading

- Follow [Updating](docs/guide.md#updating): `pipx reinstall ordnung` (or `uv tool upgrade ordnung`), then
  `ordnung doctor`. With hand-off sync, update both computers.
- Ordnung now needs Claude Code 2.1.0 or newer; `claude update` updates it. Until then letters wait.
- `ordnung backup` and the download in Settings → Data refuse a passphrase under about 70 bits by
  Ordnung's estimate and suggest five made-up words instead. The estimate counts words, so many random
  passwords from a password manager fall short too (symbols don't count); a passphrase Ordnung 0.1.0
  suggested still counts as strong. One a script gives in `ORDNUNG_BACKUP_PASSPHRASE` that falls short only
  gets a warning, so a scheduled backup is still made; change it when you can. Backups made before still
  restore.
- Phone access turned on at a VPN's or a virtual machine's address before keeps listening there: turn it
  off and on again in Settings → Phone, which now offers only home-network addresses (your phones pair
  again).
- A letter keeps the reading it was given. One read before extraction prompt version 9 or 12 lacks what
  those versions added; *Read again* on its page reads it with the current prompt
  ([Limitations](README.md#limitations)).
