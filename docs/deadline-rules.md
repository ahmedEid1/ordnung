# How Ordnung computes dates

Every rule Ordnung's engine applies to a date, with its source, for anyone who wants to check a date Ordnung
computed or change a rule.

> **Not legal advice.** This page describes the law as of **23 December 2026** (`LAST_CHECKED` in
> `src/ordnung/rules/catalog.py`). It was researched and cross-checked against the statutes and court
> decisions linked below, but it has **not been reviewed by a lawyer**. When a date really matters —
> a court case, a fine, your residence permit — get advice (Verbraucherzentrale, Studierendenwerk,
> Mieterverein, a lawyer).

**In one minute**

- **In doubt, the earliest plausible date:** when something is uncertain, the engine computes the earliest plausible
  date, lowers the confidence and says why ([§1](#1-safety-policy-and-confidence)).
- **Rules compute the date:** Claude returns what the letter says, and the rules engine turns it into a date with a
  receipt, "Why this date?" (below). Claude then works it out once more on its own; where it gets another one, you
  say which is right ([ADR 0026](decisions/0026-claude-dates-each-letter-a-second-time.md)).
- **A letter an authority posts counts as delivered on the 4th day after posting for most senders** (the 3rd if
  posted before 1 January 2025). Some states switched later, Hessen counts the 3rd and the Saarland may: for a state
  authority whose state it doesn't know, Ordnung counts the 4th and names the earlier deadline from the 3rd ("please
  check"), or counts the 3rd when the letter points to Hessen or the Saarland ([§5](#5-deemed-delivery-bekanntgabefiktion)).
- **A deadline that ends on a weekend or holiday usually moves to the next working day;** a notice period never
  does, and gets a safe date the working day before ([§4](#4-when-the-last-day-is-a-weekend-or-holiday)).
- **High-stakes letters, such as a court payment order or a dismissal,** are filed under their own kind by code,
  as several of them never state their most important deadline ([§7](#7-high-stakes-letters)).
- **Some things it deliberately does not compute,** such as whether a claim is time-barred
  ([§10](#10-what-ordnung-deliberately-does-not-compute)).

**Contents:** [1 Safety policy](#1-safety-policy-and-confidence) ·
[2 Holidays and working days](#2-calendar-holidays-business-days-and-werktage) ·
[3 Periods](#3-periods---187-188-bgb) · [4 Weekends and holidays](#4-when-the-last-day-is-a-weekend-or-holiday) ·
[5 Deemed delivery](#5-deemed-delivery-bekanntgabefiktion) ·
[6 Objections](#6-objections-and-other-statutory-deadlines) · [7 High-stakes letters](#7-high-stakes-letters) ·
[8 Contracts](#8-contracts) · [9 How to send it](#9-how-to-send-it) ·
[10 Not computed](#10-what-ordnung-deliberately-does-not-compute) · [11 Rule catalog](#11-rule-catalog)

Ordnung's promise is simple: **the language model reads, deterministic code computes.** When Claude
reads a letter it does not produce a deadline. It produces a `DateSpec` — *what the letter says*
("one month after delivery", "by 10.10.2026", "two weeks after the letter's date") together with the
sentence it came from. The rules engine in `src/ordnung/rules/` turns that into a date, and every
result comes with a receipt that answers **"Why this date?"**:

- `due_date` — the date, `send_by` — when to send it, `safe_date` — the working day to aim for when a
  notice deadline falls on a weekend;
- `summary` — one plain-English sentence, e.g. *"Letter dated Tue 15 Sep 2026 counts as delivered on
  Sat 19 Sep, moved to Mon 21 Sep; one month later is Wed 21 Oct 2026."*;
- `steps` — each step with its rule id and citation; `holiday_calendar` — which holidays were used;
- `confidence` and `warnings` — how sure the engine is, and why not more.

```mermaid
flowchart LR
  L[Letter] -->|Claude reads| S["DateSpec<br/>(anchor, period, nature, quote)"]
  S --> A[Anchor<br/>letter date · posting · receipt]
  A --> D[Deemed delivery<br/>§ 122 AO · § 41 VwVfG · § 37 SGB X]
  D --> P[Period<br/>§§ 187, 188 BGB]
  P --> H{Nature?}
  H -->|objection · payment · declaration| X[Move off weekend/holiday<br/>§ 193 BGB · § 108 AO · § 31 VwVfG]
  H -->|notice| N[Never moves<br/>+ safe date]
  H -->|appointment · other| K[Kept as is]
  X --> R[Receipt: date, send-by, steps, confidence]
  N --> R
  K --> R
```

Every worked example on this page is an executable test (`tests/test_rules_*.py`), and the engine is
covered 100 % by line and branch, plus Hypothesis property tests (month-end invariants, business
days never land on a holiday, deemed delivery ≥ posting + 4 days, send-by ≤ cancel-by …).

The benchmark's *LLM + rules text* baseline is given these rules condensed into one prompt,
[`evals/prompts/rules_text.md`](../evals/prompts/rules_text.md), so it is told every rule the engine applies.
A rule changed here is changed there too, with the prompt's `version` bumped
(`tests/test_eval_rules_text.py` checks that it names every statute, law-added deadline, Land and regional
holiday the engine knows, and recomputes its examples with the engine).
Its version 11 is the one the published run was read with, and its recorded answers belong to it, so what was added
since waits for the next recording: the 3rd delivery day a letter states for itself, the days a letter leaves out of its
own working days, a weekday that doesn't fit its date, more wordings for the day a letter was served, and the
changes of 23 December 2026.

---

## 1. Safety policy and confidence

**Missing a deadline is far worse than acting early.** Whenever something is uncertain, the engine
computes the **earliest plausible date**, lowers the confidence and says why. One exception is deliberate: an
authority whose Land is unknown is counted with the 4th day of federal law and of 14 of the 16 Länder, and the
earlier deadline from the 3rd day, which Hessen counts and the Saarland may, is named beside it, at lower confidence (row
below). Concretely:

| Uncertainty | What Ordnung does |
|---|---|
| Holiday region of the sender unknown | Uses only nationwide holidays: counted forward, a regional holiday could only make the deadline *later*. A period counted back in working days or *Werktage* ("fünf Arbeitstage vor dem Termin") is counted in every Land's calendar, and the **earliest** date any Land gives is shown: a holiday of some Länder among the days counted is no working day there (`medium`; the note names the holiday and the date with nationwide holidays only) — confirming the Land can only make it later. Up to this version the nationwide date was shown, a working day late where the holiday holds, with a warning only. The safe date of a deadline that never moves (a notice period, a date counted back in weeks or months) could still be *earlier* there: flagged (`medium`), "act a working day before it". |
| Payment to a company or person, payer's Land unknown | Uses only nationwide holidays (money is owed at the payer's home, §§ 269, 270 Abs. 4 BGB). |
| Posting day unknown | Uses the date printed on the letter (the real posting day can only be the same or later). |
| Letter arrived later than the deemed delivery day | Keeps the earlier deadline; shows the later one as "only if you can show it" (keep the envelope). Not for a tax decision in ELSTER from 2026: opening it later moves nothing (§ 122a Abs. 4 AO). |
| Letter says a later posting day than its date ("Zur Post gegeben am …", "Postausgang: …", "Der Bescheid ist am … an Sie abgesandt worden") | Counts from that day, which the letter states for itself — found in code on its own visible text beside a word for sending it, at most 14 days after its date, the only such day, and never one the reading contradicts; or named by the reading, written on the letter's visible text (not as the day it was received or delivered), at most 14 days after its date, where code found no posting day. A warning names the date counted from the letter's date ("acting by then is on time either way"). Otherwise keeps the letter's date, says why, and lowers the confidence (`medium`, "please check"): the later day may be the real one. |
| Reading names a posting day before the letter's date | Counts from it (the earlier day) but lowers the confidence (`medium`, "please check") unless the letter states that day itself: a letter is posted on its date or later. |
| Fixed objection, payment or declaration date on a Saturday, Sunday or holiday | Keeps the date as written (the earlier one; an authority may have set that very day) and says it may legally move to the next working day (`medium`, "please check"). Not for a day someone said never moves (`shift_rule: none`) nor a payment collected, paid in or paid on site: a note only. |
| Letter counts from "today" | Reads it as the letter's date, never the (later) day it is processed (`medium`). |
| Fine or penal order without the envelope date | Counts from the letter's date — no 4-day fiction, which could be later than a yellow-envelope delivery. |
| Period counted backwards ("one month before …") on a weekend/holiday | Never moves to a later day + a `safe_date` on the working day before. |
| Reading counts a period forward that the letter counts back ("spätestens zwei Wochen vor Kursbeginn am 14.01.2027" read as two weeks *after* 14.01.2027) | Counts it back from that date, the earlier day, when a word that counts back follows the period itself ("vor", "vorher", "zuvor", "before", "prior to", "in advance"); `medium`, "please check" (`period_counted_back`). Words that leave the direction open, or a period counted back with no date to count back from, keep the reading's date at `low` (`period_direction_unclear`). Section 3. |
| Reading ends a period on a day of its month ("bis zum Ende des Folgemonats") that the item's sentence doesn't name | Keeps the earlier of that day and the period's own end, `medium`, "please check" (`end_day_not_in_quote`). Section 3. |
| Reading counts a period from a day its own sentence doesn't write ("14 Tage nach Rechnungsdatum", "zwei Wochen vor Kursbeginn", "ab dem Tag der Lieferung", "den Termin … drei Werktage vorher") | Counts it as the letter's day when the letter writes it for that event elsewhere: the invoice's or the letter's own date (beside its label, or the letter's date as read when the letter prints it), a delivery, a contract's conclusion, an order, a start, an end or an appointment written beside its words — the only such day, or the one the words pick ("die letzte Ware": the latest). Any other day — one the letter doesn't write, writes for something else or as yet to come, or one of two the words don't choose between — `medium`, "please check" (`date_not_in_quote`). A delivery, conclusion or order is a day it happened: never one after the letter's date, one only promised ("Die Lieferung erfolgt am …") or a bound ("Lieferung bis spätestens …", "frühestens ab …") — the goods may come earlier, and the period with them. |
| Letter names days near its period in working days that don't count, but doesn't clearly mean this period ("Die Schließtage vom … bis … zählen nicht mit"), takes it back ("Dies gilt nicht für …"), or the law, a court or a contract may set the period | Keeps the earlier date of the two counts, quotes the letter's words and names the other date; `medium`, "please check" (section 2, "The letter's own count"). Nothing is said when both counts give the same date. Days that can't be told ("diese Tage", "zwischen den Jahren") or that are more than a month are noted only for a date counted back, which they could make earlier. |
| Implausible period (over 100 years) or a date at the end of the calendar | No date, `low` confidence, "please check" — never an error that stops the document. |
| Arrival day of a letter needed but not confirmed | Uses the letter's date and asks when it really arrived (`low` confidence). |
| Arrival day stated in the letter and a different one entered by the person | Uses the earlier of the two and names both (one soft failure) — for a court's letter too, whose stated day of service a later day entered never replaces. |
| End of a job or tenancy (read by the model) not written in the notice's own sentence | The deadlines counted from it (objection to a landlord's notice, registering three months before the job ends) are `medium` when the date is written elsewhere in the letter, `low` with "Please check" when it isn't written in the letter at all (`termination_end`). A reading that leaves the termination out (`change` empty) gets its end from the sentence that writes it — the contract's end or a key fact about the end, when its quote says the notice ends on that day ("kündigen wir … zum 31.05.2027", also with "hilfsweise zum nächstzulässigen Termin" after it; "endet er erst am …"), in a sentence that gives notice or names the end of the job or tenancy itself; the earliest when several do — graded the same way (`routing.stated_end`). Never for a notice without notice period, nor one "zum nächstmöglichen Termin" (`routing.to_next_end`, the change's effective date too: its end is the law's), nor a day the sentence only expects or bounds ("voraussichtlich am …", "spätestens am …", "geplant"), a fixed term's agreed end ("Ihr bis zum 31.12.2027 befristetes Arbeitsverhältnis kündigen wir …", "endet regulär am …"), an end given only in the alternative, or another thing's end ("Die Sozialbindung endet am …"): the deadlines then count from the letter's arrival or the earliest end the law allows, the earlier dates. |
| Kind of sender (procedural law) unknown | A general authority's day **without** the weekend shift (the row below for an unknown Land; portal: the day after it was made available); while the Land is unknown or Brandenburg, an e-mailed decision is counted from the day it was sent, the earliest it can count from (in Brandenburg it counts from the day it arrived when that can be shown, § 7 VwVfGBbg; elsewhere the 3rd or 4th day). |
| Land of a general authority (or of a sender of unknown kind) unknown | The **4th day**, the rule of federal law and of every Land but Hessen (§ 41 Abs. 2 HVwVfG: the 3rd) and the Saarland (not confirmed: the 3rd); when the 3rd day gives an earlier deadline, a warning names it with its own send-by date (`medium`, `vwvfg_land_days`). The **3rd day** itself (`medium`) when the letter shows a sign of Hessen or the Saarland — a postcode of theirs in the sender's address or after a town in the letter's text, their name, adjective, web domain or procedure act — or the person lives there; for a period counted backwards from the delivery day; and for a letter posted before 14 May 2025, when Hamburg, the last Land, switched. A sign never sets the sender's Land (ADR 0019). A federal authority by its name (*Bundesamt*, *Bundesanstalt*, a federal ministry …) counts the federal 4th day wherever it sits, with no doubt (§ 1 Abs. 1 Nr. 1 VwVfG). |
| A Baden-Württemberg, Bavarian or Mecklenburg-Vorpommern authority's letter after the switch (7 Feb / 1 Jan / 1 Jan 2025) | 4th day; under the Land's own procedure law (an authority of the Land or a municipality there) a matter begun before the switch keeps the 3rd (§ 102b LVwVfG, Art. 98 BayVwVfG, § 120a VwVfG M-V), which a letter rarely shows: when the 3rd day gives an earlier deadline, a warning names it and its own send-by date (`medium`, `vwvfg_land_old_procedures`). |
| … when the letter itself gives a day before the switch for the start of its matter ("Ihr Antrag vom …", "Ihre Bauvoranfrage vom …", "Ihr Widerspruch vom …", "… haben Sie … beantragt", "mit Schreiben vom … angehört", "Ihr Verfahren hat vor dem 1. Januar 2025 begonnen") | The **3rd day**; a warning names the day found and the deadline a newer matter's 4th day would give (`medium`, "please check"; nothing to check when both give the same deadline). |
| … or when it says itself that it counts as delivered on the 3rd day after posting ("gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben") | The **3rd day** too, with the same warning (none when it also gives a start before the switch and none after it); also when the Land isn't known (`medium`, as with a sign of Hessen). Under tax or social law, for a federal authority and in every other Land it is an old text and changes nothing. |
| Tax letter whose own address block names a country other than Germany | One month after posting (§ 122 Abs. 2 Nr. 2 AO), and a warning names the deadline of a letter posted in Germany (`medium`, "please check"). A country named anywhere else in the letter changes nothing, nor does one in the address block when a second address in Germany stands beside the sender's (an adviser's, the person's own). For a person whose profile names a German Land the domestic day counts, the earlier one, and the warning names the later deadline. |
| Letter without its own date that states one day it was delivered | A period from its arrival counts from that day (`medium`, "please check"); from none when it states two, or one still to come. |
| A milestone that only says when a court action or an application of the person's becomes possible ("frühestens nach Ablauf von drei Monaten", § 75 S. 2 VwGO) | No date: it is a time to wait, and the earliest plausible end of it would tell the person to act too early. The first day the other side may act ("die Sperrung erfolgt frühestens vier Wochen nach …", an eviction, an enforcement, their own court action, debt collection) keeps its date, and so does anything but a court action or an application that is possible only from then: the person has to act before it. |
| Letter from a company, landlord, bank, employer or other private sender | No deemed delivery — it is a rule for authorities' letters: a period from delivery runs from the day the letter arrived (§ 130 Abs. 1 BGB), the letter's date until the person says when (`low`); a period the letter counts from its own date or another date it names runs from that date, with no delivery days added and no question about the arrival day (`private_sender_no_delivery`). Whether the sender is an authority is read, not known (a municipal utility's Gebührenbescheid, a statutory health insurer filed as a company), so for a kind a public body may be filed as (company, insurer, utility, employer), and for any sender whose period names an administrative act in its own words (a *Bescheid*, its *Bekanntgabe* — in the spec's text or legal basis, or the item's quote), an arrival day after the day a letter usually counts as delivered never moves the date later: it runs from that earlier day (`medium`; from the arrival when both days give the same date), and a note says the date from arrival holds once the arrival is shown — for an authority's letter too (§ 41 Abs. 2 S. 3 VwVfG) — and that the deadline may still be open when only the earlier date has passed (`private_sender_late_arrival`). A gym's, landlord's or bank's letter whose words name no administrative act counts from the day it arrived. Words alone never bring deemed delivery back (a gym, too, writes "nach Bekanntgabe der Preiserhöhung"). A sender filed as private keeps the deemed delivery only when its letter names a remedy statute, or its *Einspruch*, *Widerspruch* or *Klage* notice names an administrative route (a *Bescheid* as the decision — "diesen Bescheid", a *Gebührenbescheid*, "Bescheid vom …", not "Bescheid geben" (let us know) —, its *Bekanntgabe*, an administrative, social or finance court); a Kündigungsschutzklage (§ 4 KSchG), a Widerspruch under the BGB or VVG, or a firm's own "Einspruch" window (a private parking operator's, say) does not. An unknown sender (kind `other`) keeps the deemed delivery. |
| A date counted back over a holiday of only part of a Land (15 August in Bavaria, Augsburg's 8 August, Fronleichnam in parts of Saxony and Thuringia) | The calendar never counts it (the community is unknown), so where it holds a send-by or safe date is a working day late: the warning names the holiday and where it holds (confidence unchanged). |
| Letter states the day it was delivered ("Zugestellt am …", "Ersatzzustellung am …", the server's note of how it was served; "am … in Ihren Briefkasten eingeworfen", a messenger's line) | A period from its arrival that the reading gives no day for — the deadlines the law adds always — counts from that day, found in code on the letter's own visible text: on its date or at most 14 days later, and the only such day. No question about the arrival day is left; a day the person enters that is earlier counts instead. |
| Reading names a delivery day (`anchor: receipt` with an `anchor_date`) | Counts from it only when the letter writes that date beside a word for delivering it (`stated_days.delivery_word_days`, below), on its date or at most 14 days later, and — when code found days of its own — one of them (`deadlines.read_delivery_day`, as `grounded_delivery_day` for the deadlines the law adds). Otherwise the day the letter states, else the letter's date asking for the arrival day (`low`), with a note naming the day read and why it wasn't counted (none when the day read is the letter's own date). The model may misread a date or name one the letter gives for something else — a due day, an appointment: counted from it, the date would be later than the law's. The rules tools count a delivery day their caller says the letter states (`RuleContext.told_delivery_day`). Up to this version any day on or after the letter's date counted, at `high`. |
| A letter served formally (a *Postzustellungsurkunde*: its header or a sentence says so, or a page shows the yellow envelope) read as counted from the day it would usually count as delivered, or from its date while its words count from service ("nach Zustellung", "nach Bekanntgabe") | Counts from the day it was served (§ 41 Abs. 5 VwVfG, § 3 VwZG with § 180 ZPO), never a 4th day: the date the envelope's note states, the envelope date entered, else the letter's date asking for it (`low`). One level lower (`medium`, "please check"): the reading said otherwise. A fine, a penal order or a court order (§ 67 OWiG, § 410 StPO, a ZPO order) read that way counts from the served day the letter states too. Up to this version such a reading counted from the letter's date at `high`, whatever day the envelope gave. |
| Reading says a period's end never moves (`shift_rule: none`) | For a period the law sets (a recognised statute — but a hearing's reply date, § 55 OWiG), a court's period or an authority's objection period, the end moves off a Saturday, Sunday or holiday all the same (§ 193 BGB, § 108 Abs. 3 AO, § 31 Abs. 3 S. 1 VwVfG, § 26 Abs. 3 S. 1 SGB X, § 222 Abs. 2 ZPO, § 43 Abs. 2 StPO): the law's date, `medium`, "please check". Any other period keeps the reading's earlier day. Section 4. |
| Reading gives a period no particular kind (`nature: other`) though its words name a remedy — its text, legal basis or the item's sentence: "Einspruch", "Widerspruch", "Klage", "sofortige Beschwerde", "Rechtsbehelf" (never a complaint, "Ihre Beschwerde vom …", nor "Anklage") | Counted as the objection's period it is: moved off a weekend or holiday by law, with a send-by date — `medium`, "please check", when that moves its end. |
| Reading counts a period from the letter's date though its words count it from the letter's arrival ("nach Zugang dieses Schreibens", "nach Erhalt", "ab Zustellung", "after receipt"; not "nach Rechnungsdatum", "ab dem Datum dieses Schreibens", "ab heute") | Keeps the letter's date, the earliest start, at `medium`, "please check": a later arrival makes the deadline later. On a formally served letter, the day it was served (two rows up). |
| Reading counts a period in another kind of day than its sentence ("innerhalb von 5 Werktagen" read as five working days Monday to Friday, "binnen 10 Arbeitstagen" read as calendar days) | Counted in the sentence's kind of day — when the sentence gives that number of days in exactly one other kind and not in the reading's — with a note naming both, one level lower (`period_not_in_quote`; `verify.quote_unit`). |
| Court order (Mahnbescheid, Vollstreckungsbescheid) without the envelope date | Counts from the order's own date and asks for the date on the yellow envelope (`low`) — unless the order states the day it was served (the row above); court deadlines are never `high`. Once the envelope date is entered it is the start, whatever anchor the period was read with — unless the letter states an earlier day of service or the reading names an earlier start of its own (a delivery day or an explicit start): then the earlier of the two, with a warning naming both. |
| Any other letter from a court (not filed as a court order) | No 4-day fiction (counts from the letter's date or the entered delivery day) and never `high`, whatever kind it was filed as. |
| Whether an operating-cost statement came too late | Resolved in the landlord's favour: called late only when it certainly arrived after the deadline (section 7). |
| Letter's period differs from the statute (e.g. "6 weeks" for a tax objection) | Computes both and uses the earlier date. |
| The letter gives two different dates for the same payment, objection, notice or declaration (a period in the text and another date in the payment box; "Unterlagen bis zum …" and "Abgabefrist: …"; two dates for the letter itself, including its header's "Datum:") | Keeps the earlier date, names both in a warning and says why in the receipt; `low`, "Please check" (`conflicting_dates`) — also when the date read is already the earlier, and for the deadlines the law adds (counted from the earlier of the letter's two dates). The letter's own date, a reminder repeating the original due date, a payment date next to an objection deadline or another kind of payment (instalments, a prepayment, a fee, a direct debit), another remedy's deadline, something else to send, another right to cancel, the end a notice takes effect ("zum 31.12."), how long something lasts ("gilt bis", "läuft bis", "verlängert sich bis"), the day the letter was served ("Ersatzzustellung am …" right under a line about the objection), an early-payment discount date (*Skonto*), an optional earlier day ("möglichst bis"), a table's or an event's "Datum", or a date for the letter more than 14 days from the one read is no conflict; no second date moves a date before the letter's own. A payment's statement may use other words ("innerhalb von 10 Tagen ab Ausstellung bezahlen", "bis zum … auf unserem Konto", "Wir bitten um Zahlung bis …"), never what the sender pays. A period without a start ("Zahlbar innerhalb von 10 Tagen", "Zahlbar 14 Tage netto") is one on an invoice only, counted from its date, and only when that is the earlier date. Words that refuse a discount ("ohne Abzug", "kein Skonto") name the full amount: its period or date counts like any other. Beside a discount only the term the letter calls net (or "ohne Abzug") counts ("10 Tage 2 % Skonto, 14 Tage netto": the 14 days), and a day with a few per cent right beside it is the discount's. No conflict either: a period that ends later than the date read; a printed day that is the period's own end before § 193 BGB moved it off a weekend ("30 Tage nach Rechnungsdatum" and "Fällig am" that Sunday); and, for an instalment or a sum the to-do's sentence says is collected ("wird am 18.11.2026 abgebucht"), general terms such as "14 Tage netto" or "Fälligkeit 16.11.2026". A term with its own start ("innerhalb von 14 Tagen nach Rechnungsdatum") counts beside a collection too: it may be the reader's, who pays by transfer. |
| Claude, working a to-do's date out on its own, gets another one than Ordnung ([ADR 0026](decisions/0026-claude-dates-each-letter-a-second-time.md)) | Keeps the earlier date, names both, `low`, "Please check" (`second_check`). Ordnung's stays when Claude's is before the letter's own or already over, and for an appointment. |
| The letter writes a weekday beside a to-do's date that is not that day's ("Mittwoch, 21.05.2026", a Thursday) | Keeps the earlier of the date as printed and the nearest day with that weekday, names the date's real weekday and that day, `low`, "Please check" (`conflicting_dates`; `ingest/weekdays.py`) — for an appointment with the advice to ask the sender before the earlier day, never moved to a day already over, and moved by the daily tick to the day printed once the weekday's day before it is over. A payment or a deadline whose earlier day is over keeps it, and the note says until when the date as printed leaves time. A day on or before the letter's own date can't be meant: the next one with that weekday is named. A printed date on or before the letter's own is history — but when the same day a year later fits the weekday, within 183 days of the letter ("Donnerstag, den 14. Januar 2026" in a letter of January 2027), an appointment is shown on that day and any other date stays as read, both `low`, "Please check", with the day that fits named. Only for a weekday on the date's own line. Not for a word that may be a name ("Frau Dr. Montag, 14.01.2027", "Eva Sonntag, 14.01.2027"), a date without its year or one that reads two ways, a weekday of a list, a series or opening hours ("Sprechzeiten: Mi"), another date's weekday, or a recurring to-do. |
| The letter writes the day a period counts from with a weekday that is not that day's ("innerhalb von zwei Wochen ab Mittwoch, dem 12.11.2026", a Thursday; "Zugestellt am Mittwoch, den 12.11.2026"; the posting day, a job's last day, or the letter's own date with the weekday on its line) | Counts from the printed day and from the nearest day with that weekday (never one before the letter's own date), keeps the earlier date and names both days, `low`, "Please check" (`conflicting_dates`) — also for the deadlines the law adds. Not when the letter also writes that day with its right weekday, when both days give the same date, or once the person entered the printed day as the day it arrived. |
| The letter offers an early-payment discount beside the full price (*Skonto*, "3 % Rabatt bei Zahlung bis zum …", "a 2 % discount if paid within 10 days") | The discount's date is a chance, never a due date: paying after it is not late. It is filed as a `reminder` of `low` priority with the discounted amount — never overdue, never in the month's payments, its date passing like an event's — and the full price of the same bill stays the payment owed, with its own date (`extract.with_discount_chances`; prompt version 14 asks for it). Only beside its own bill's full price: due later, and the discounted amount is the full price less a percentage the letter states (or, none stated, the smaller of two to-dos quoting one sentence) — never another invoice, the next instalment or a Skonto taken back. A Skonto the letter refuses, says has lapsed ("die Skontofrist ist abgelaufen", "nach Ablauf der Skontofrist") or takes back ("Den abgezogenen Skonto können wir nicht anerkennen") is no offer. A discount the reading files as the letter's only payment stays as read: the earlier date. |
| Notice period missing from a contract | Assumes the longest notice the law allows (earliest deadline). |
| Notice deadline on a weekend/holiday | No shift (BGH III ZR 172/04) + a `safe_date` on the working day before. |
| 3rd *Werktag* for a tenancy notice is a Saturday | Keeps the Saturday (see section 8). |

**Confidence rubric** (SPEC § 21). The engine judges the rule-related criteria; the ingest pipeline
further lowers confidence for quote problems (quote not found, digits not matching):

| Criterion | Fails when… | Weight |
|---|---|---|
| Anchor date stated in the document or confirmed by the user | anchor missing; arrival date assumed; a termination's end date not written in the letter | hard → `low` |
| Anchor date stated in the document | "today" read as the letter's date | soft |
| Rule known and its scope verified | unknown sender type; channel assumed; letter's period ≠ statute; the Land's rule not confirmed (SL, Land unknown); a BW/BY/MV matter that may have begun before the switch; an e-mailed decision without its Land; *Anhörungsbogen*; fine counted from the letter date; court action (*Klage*: "get advice") | soft |
| Holiday region known | region unknown **and** a regional holiday could change this result (counted forward: the days counted or the end; counted back: the days counted back or the safe date) | soft |

`high` only if every criterion holds; one soft failure → `medium`; two soft failures or any hard
failure → `low`. The reasons are listed in `warnings` in plain English.

---

## 2. Calendar: holidays, business days and *Werktage*

- **Business day** — Monday to Friday, not a public holiday. This is the "next working day" of every
  end-of-period shift rule, which all treat Saturday like Sunday.
- **Werktag** — Monday to Saturday, not a public holiday. Used where the law counts *Werktage*, such
  as the three-day grace period for a tenancy notice. In legal language Saturday **is** a Werktag
  (BGH VIII ZR 206/04) — except for paying rent, where the 3rd working day counts business days
  (BGH VIII ZR 129/09; section 8, "Paying rent").
- **The letter's own count.** Whoever sets a period in working days may say how it counts: §§ 187–193 BGB only
  interpret a period that doesn't (§ 186 BGB). The period is counted the letter's way, forward and backward
  (`letter_counts_days`), when a plain statement that code knows surely means it (`ordnung.ingest.day_definitions`):
  - the very next sentence of the paragraph, when it names the kind of working day ("Der 24. und der 31. Dezember
    gelten nicht als Arbeitstage"), the weekdays that count ("Als Werktage gelten Montag bis Freitag; …") or the period
    ("Bei der Berechnung der Frist …");
  - the bracket or the last clause right behind the period ("(ohne den 24. und 31. Dezember)", ", ausgenommen
    Heiligabend").

  The receipt quotes the letter, names the days left out, and names the earlier date a plain count gives.
  - Other days near the period that "zählen nicht mit" are only a reason to check, and the earlier date stays
    (section 1): a letter also counts days of absence, of a contract or of a repair. So is a statement beside a second
    period or another duration, about another kind of working day (*Arbeitstage*, *Werktage*, *Bankarbeitstage* and
    *Geschäftstage* are four), or followed by a sentence that takes it back or names its last day as the day of
    reopening.
  - A closure ("vom 24.12. bis 01.01. geschlossen"), opening hours, a slow office ("nicht mit einer Antwort
    gerechnet"), and whatever a bill or a benefit leaves out from, until or after a date say nothing about the period.
  - Only the sender's own period is counted so. One set by a law (named in the sentence or by the reading's
    `legal_basis`), a collective agreement, a court or another authority, and the time for a notice, a withdrawal, an
    objection or the rent never is.
- **Holidays** come from the [`holidays`](https://pypi.org/project/holidays/) package
  (`holidays.Germany(subdiv=…)`). The nine nationwide holidays always count. Regional ones (e.g.
  Fronleichnam, Allerheiligen, Reformationstag, Buß- und Bettag, Frauentag in Berlin) count **only
  when the region is known**. 24 and 31 December are **not** public holidays (BFH III B 135/17), nor
  is Rosenmontag. A period counted back in working days or *Werktage* while the region is unknown is
  counted in each Land's calendar, and the earliest date shown (section 1). Municipal holidays (Augsburg,
  Mariä Himmelfahrt in parts of Bavaria, Fronleichnam
  in parts of Saxony and Thuringia) are not used, which can only make a date counted forward earlier;
  a date counted back over one can come out a day late, so the engine names such a holiday where a
  send-by, safe or backward date passes it (`check_partial_holidays`; the app and the rules tools
  alike).
- **Whose holidays?** Those at the place where the declaration must be received — the seat of the
  authority, court or company (BAG 8 AZN 808/11, BGH VI ZA 27/11), i.e. `Party.region`. Only you set it,
  for each sender (*Which state is this sender in?* in its drawer); Ordnung may ask, from the postcode on
  their letter (*Is X in Bavaria?*, [ADR 0019](decisions/0019-a-sender-s-land-is-suggested-never-set.md)).
  Reading a letter never sets it, and section 5 describes what happens while it is unknown. A **payment**
  to a company or person is owed at the payer's home (§§ 269, 270 Abs. 4 BGB), so § 193 BGB uses the
  holidays where you live (`RuleContext.recipient_region`; research *zahlungsziel*); payments to an
  authority use the authority's seat. For a tax letter's deemed delivery day, a regional holiday
  counts only if it applies both where you live and where the tax office is (OFD Cottbus 2004); a
  holiday only where you live is flagged, one only at the tax office is not. `recipient_region` is
  the Land chosen during onboarding — before that it is unknown.
- Every receipt names the calendar it used: `Nordrhein-Westfalen` or
  `Germany (nationwide holidays only)`.

| Example (research rule *feiertage_massgeblicher_ort*) | Result |
|---|---|
| Period ends Thu 4 Jun 2026 (Fronleichnam), authority in Cologne (NW) | Fri 5 Jun 2026 |
| Same day, tax office in Hamburg | Thu 4 Jun 2026 (no holiday there) |
| Ends Mon 8 Mar 2027 (Frauentag), Jobcenter Berlin / Potsdam | Tue 9 Mar 2027 / Mon 8 Mar 2027 |
| Ends Wed 18 Nov 2026 (Buß- und Bettag), court in Leipzig / Munich | Thu 19 Nov 2026 / Wed 18 Nov 2026 |
| Invoice payable within 7 days of Thu 28 May 2026, payer in Stuttgart (BW) | Thu 4 Jun (Fronleichnam) → Fri 5 Jun 2026 |
| Invoice payable within 14 days of Mon 22 Feb 2027, company in Berlin, payer in NRW | Mon 8 Mar 2027 (Frauentag only in Berlin) |

---

## 3. Periods — §§ 187, 188 BGB

The same arithmetic applies to civil, tax (§ 108 Abs. 1 AO), administrative (§ 31 Abs. 1 VwVfG),
social (§ 26 Abs. 1 SGB X, § 64 SGG) and fine/criminal (§ 43 StPO) periods.
`add_period(start, amount, unit, mode=…)` supports two start modes:

- **`event`** (§ 187 Abs. 1 BGB) — the period starts with an event during a day (delivery, receipt,
  the letter's date). That day is **not** counted. Weeks, months and years end on the day with the
  same weekday name or day number as the event day (§ 188 Abs. 2 Alt. 1); if the last month has no
  such day, on its last day (§ 188 Abs. 3). There is **no end-of-month rule**.
- **`day_start`** (§ 187 Abs. 2 BGB) — the period starts at the beginning of a day, like a contract
  term "from 1 March". That day counts, and the period ends on the day **before** the matching day
  (§ 188 Abs. 2 Alt. 2).

Units: `days`, `weeks`, `months`, `years`, `business_days` (Mon–Fri), `werktage` (Mon–Sat).

| Start | Period | Mode | Last day | Source |
|---|---|---|---|---|
| Mon 21 Sep 2026 | 10 days | event | Thu 1 Oct 2026 | *fristende* |
| Tue 31 Mar 2026 | 1 month | event | Thu 30 Apr 2026 (§ 188 Abs. 3) | *fristende* |
| Thu 30 Apr 2026 | 1 month | event | Sat 30 May 2026 — not 31 May | SPEC § 21 |
| Sat 31 Jan 2026 | 1 month | event | Sat 28 Feb 2026 | *arithmetic* |
| Thu 29 Feb 2024 | 1 year | event | Fri 28 Feb 2025 | *rbb one year* |
| Thu 17 Sep 2026 | 2 weeks | event | Thu 1 Oct 2026 (same weekday, § 43 StPO) | *owig 67* |
| Fri 1 Mar 2024 | 24 months | day_start | Sat 28 Feb 2026 | SPEC § 21 |
| Fri 15 Nov 2024 | 24 months | day_start | Sat 14 Nov 2026 | *arithmetic* |
| Thu 1 Oct 2026 | 1 year | day_start | Thu 30 Sep 2027 | *fristbeginn* |
| Wed 1 Mar 2023 | 12 months | day_start | Thu 29 Feb 2024 | leap year |

**Backwards** ("notice of three months to 31 January"): the latest day a notice can arrive is the
latest day from which the forward period still fits (`latest_receipt_for`). A month-end needs the
previous month-end, which a naive "minus n months" gets wrong:

| Contract ends | Notice | Must arrive by |
|---|---|---|
| Thu 31 Dec 2026 | 3 months | Wed 30 Sep 2026 |
| Sun 31 Jan 2027 | 3 months | Sat 31 Oct 2026 — no shift to Monday |
| Wed 30 Jun 2027 | 3 months | Wed 31 Mar 2027 (not 30 Mar) |
| Sun 28 Feb 2027 | 3 months | Mon 30 Nov 2026 (not 28 Nov) |
| Sun 28 Feb 2027 | 1 month | Sun 31 Jan 2027 |

The same backward count is used for any deadline a letter states backwards ("pay one month before
the course starts on Tue 6 Oct 2026" → Sat 5 Sep 2026). § 193 BGB only extends periods that run
forward, so a backward deadline **never moves to a later day** (`backward_no_shift`): it stays on
Sat 5 Sep and gets a `safe_date` of Fri 4 Sep.

**Which way a period counts.** A reading gives a period counted back with a negative `amount` (the extraction
prompt asks for it: "spätestens zwei Wochen vor Kursbeginn am 14.01.2027" is −2 weeks from 14.01.2027). Before the
engine counts, the reading is checked against its own words — the spec's `text` and the item's quote
(`verify.period_directions`, `verify.direction_reasons`): a period of the same length followed right away by a
word that counts back ("vor", "vorher", "zuvor", "vorab", "früher", "im Voraus", "before", "prior to", "in
advance", "ahead of"; a bound such as "spätestens" or the period repeated in brackets may stand between) counts
back; one followed by "nach", "ab", "seit", "after", "from", "of" counts on. "vor" that governs no period changes
nothing: before the period ("vor Ablauf von zwei Wochen nach Zugang"), in another sentence ("innerhalb von 14
Tagen. Vor Ablauf der Frist …"), a comparison ("wie vorher vereinbart"), "vor allem", "vor Ort", the court or
authority something is lodged with ("Klage vor dem Sozialgericht"), or a separable verb's particle ("legen Sie
uns 14 Tage vor."). Then:

- read forward from a date it names (`explicit_date`) while its words count back → counted back from that date
  (`plan.compute_item`, `verify.counted_back`; the stored reading stays as read, so a recompute does the same):
  the earlier day, `medium`, "please check" (`period_counted_back`). Example: +2 weeks from Thu 14 Jan 2027 would
  be Thu 28 Jan; counted back it is Wed 30 Dec 2026.
- words that leave it open — counted back a few words on but not right after the period ("zwei Wochen und damit
  rechtzeitig vor Kursbeginn"), counted both ways, counted back with no date to count back from (a reading from
  the letter's date or its delivery), or a reading counted back that its words don't count back → the reading's
  date, `low`, "please check" (`period_direction_unclear`).
- a notice period **to an end** — "mit einer Frist von drei Monaten zum 31.03.2027", "3 Monate zum Ende der
  Vertragslaufzeit", "vier Wochen zum Monatsende", "three months' notice to the end of the term" — counts back from
  that end by definition (§§ 573c, 622, 309 Nr. 9 BGB): a backward reading agrees (no reason), a notice read
  forward from the end it names is counted back (`period_counted_back`); any other period "zum" an end is left as
  read.

**The end of a month.** A period that ends on a day of a month — "bis zum Ende des auf den Zugang folgenden
Monats", "Ende des Folgemonats", "am 15. des Folgemonats" — is read as its months and `DateSpec.day_of_month`
(31 is a month's last day, as for a recurrence). The engine counts the months as any period, then moves the
end to that day of the month it fell in: "the end of a month" is its last day, "the middle" its 15th (§ 192 BGB,
`bgb_192`), and a day the month lacks is its last day. Only then does a payment's, a declaration's or an
objection's end move off a weekend or holiday (§ 193 BGB and its siblings); a notice's never does. Counted
back to a month the words name, the months count from the event's own month, whatever day of it the event falls
on: "bis zum Ende des Monats vor Kursbeginn", "bis zum Ende des Vormonats", "zum Monatsende vor dem Umzug" (−1
month, day 31) from Thu 14 Jan 2027 is Thu 31 Dec 2026, and from Mon 1 Mar 2027 Sun 28 Feb 2027 — the month
before March, never January (a day before the event, then a month back, would land there). A length counted back
to a day of a month ("spätestens zwei Monate vor Kursbeginn zum Monatsende") is counted as any backward period
(§§ 187, 188 BGB by analogy), then takes that day of a month on or before the result — never later, which would
leave less than the length: two months before Thu 1 Apr 2027 by Sun 31 Jan 2027, one month before by Sun 28 Feb
2027. Which of the two the period is, the engine reads from the date's words and the item's quote
(`deadlines.month_before_named`); words that don't say give the earlier, `medium`, with a note naming the other.
It never moves.

| Start | Period | Day of the month | Last day |
|---|---|---|---|
| Fri 20 Nov 2026 (letter's date) | 1 month | 31 ("Ende des Folgemonats") | Thu 31 Dec 2026 |
| Fri 20 Nov 2026 | 1 month | 15 ("am 15. des Folgemonats") | Tue 15 Dec 2026 |
| Sat 31 Jan 2026 | 1 month | 31 | Sat 28 Feb 2026 → Mon 2 Mar 2026 for a payment |
| Mon 1 Mar 2027 (course start) | −1 month | 31 ("Ende des Vormonats") | Sun 28 Feb 2027 (not moved) |
| Thu 1 Apr 2027 (course start) | −2 months | 31 ("zwei Monate vor Kursbeginn zum Monatsende") | Sun 31 Jan 2027 (not moved) |

The item's quote must name that day with its months (`verify.month_ends_named`: "Ende des auf den Zugang folgenden
Monats" and "Ende des Folgemonats" are one month and the 31st, "Ende des dritten auf die Bekanntgabe folgenden
Kalendermonats", "Ablauf des dritten Kalendermonats" three, "zum Ende des übernächsten Monats" two, "bis zum
Ende des Monats" and "zum Monatsende" none, "by the end of the month following receipt" one; counted back, "Ende
des Vormonats", "Ende des Monats vor Kursbeginn", "zum Monatsende vor dem Umzug", "by the end of the month before
the move" one; "Ende des Monats nach Zugang" doesn't say which month), or name the period and the day apart
("innerhalb eines Monats zum Monatsende"). "Bis zum Ablauf des zwölften Monats nach Zugang" names no month's end:
a plain "Monat" counted to its "Ablauf" is a period of twelve months that ends on the day of the event's number
(§ 188 Abs. 2 BGB), the earlier date — only a *Kalendermonat*, the "übernächste" or the "folgende" month ends
with its last day. Otherwise the day is the reading's, not the letter's: the date is the
earlier of that day and the period's own end, `medium`, "please check" (`end_day_not_in_quote`). Where a statute
sets the period (a tax objection's month), a later day of the month in the letter doesn't lengthen it: the law's
end counts, with a warning (`medium`), as for any letter whose period differs from the statute's.

---

## 4. When the last day is a weekend or holiday

If the **end** of a period (never its start) is a Saturday, Sunday or public holiday, it moves to the
next working day — repeatedly, so shifts chain:

| Rule id | Citation | Used for |
|---|---|---|
| `bgb_193` | § 193 BGB | private declarations and payments (e.g. a 14-day withdrawal period) |
| `ao_108_3` | § 108 Abs. 3 AO | tax deadlines |
| `vwvfg_31_3` | § 31 Abs. 3 VwVfG; § 57 Abs. 2 VwGO with § 222 Abs. 2 ZPO | authorities, VwGO objections |
| `sgbx_26_3` | § 26 Abs. 3 SGB X; § 64 Abs. 3 SGG | social law |
| `stpo_43` | § 43 StPO with § 46 OWiG | fines and penal orders |

| Raw last day | Moves to | Why |
|---|---|---|
| Sat 28 Mar 2026 | Mon 30 Mar 2026 | Saturday |
| Fri 25 Dec 2026 | Mon 28 Dec 2026 | Christmas, Saturday, Sunday |
| Fri 3 Apr 2026 | Tue 7 Apr 2026 | Good Friday … Easter Monday |
| Fri 1 Jan 2027 | Mon 4 Jan 2027 | New Year |
| Thu 31 Dec 2026 | Thu 31 Dec 2026 | Silvester is not a holiday |

Which DateSpecs shift (`DateSpec.nature` and `shift_rule`):

| nature | Shift? |
|---|---|
| `objection`, `payment`, `declaration` | yes, unless `shift_rule == "none"` (an authority may expressly exclude it, § 31 Abs. 3 S. 2 VwVfG) — but a period the law sets, a court's period or an authority's objection period moves all the same, at `medium` (section 1) — and never for a period counted backwards (safe date instead) |
| `notice` | **never** — BGH III ZR 172/04: § 193 BGB does not apply to notice periods. A notice due on a Saturday must arrive by that Saturday; Ordnung adds `safe_date` = the working day before. |
| `appointment` | never — appointments keep their day (§ 108 Abs. 5 AO, § 31 Abs. 5 VwVfG) |
| `other` | only if `shift_rule == "next_business_day"` — or when its words name a remedy: then it is an `objection` (section 1) |

**Fixed dates** ("bis zum 10.10.2026") are used **as written**, and moved only when the DateSpec says
`shift_rule == "next_business_day"`. Deadlines *set by an authority* do move by law (§ 108 Abs. 3
AO, § 31 Abs. 3 S. 1 VwVfG, § 26 Abs. 3 S. 1 SGB X; example: "Belege bis zum 10.10.2026" → Mon 12 Oct 2026), and
so does a day a payment or a declaration is due on under private law (§ 193 BGB) — unless the authority named that
very day as the end, pointing to the rule (§ 31 Abs. 3 S. 2 VwVfG), or set a Termin, which holds on a weekend too
(§ 31 Abs. 5 VwVfG). When the DateSpec doesn't say which (`shift_rule == "auto"`), the receipt keeps the written
(earlier) date, warns that it may legally be later, and is one level less confident (`medium`, "please check":
`deadlines._fixed_on_a_day_off`). A day someone said never moves (`shift_rule == "none"`: the reading, a day the
person set, the letter's own day as code files it) and a payment nobody transfers by a deadline (collected by
direct debit, paid in, paid on site) keep the warning without the lower confidence. Earlier versions kept every
such date `high`, with only the warning. The receipt cites
`authority_deadline` (for that weekend date, or an appointment kept on its day) only when an authority
set the date (a sender with a delivery scope, not a court): never for a court's date (ZPO) or a private
sender's.

**A cancellation for an end date** ("denken Sie daran, dieses rechtzeitig zum 31.03.2027 zu kündigen",
"Kündigung zum 31.12.2026 möglich", "mit Wirkung zum …", "effective …") names the day the contract should
*end*, not the day the notice must arrive — unless its words say it must arrive then ("bis zum", "eingehen",
"vorliegen", "reach us"…). The letter doesn't say how long before that day the notice must arrive, so a
`notice` with such words counts back **one month**, the most a consumer contract concluded since March 2022
may ask (§ 309 Nr. 9 BGB, `bgb_309_9_new`), keeps that day (never moved later, safe date before a weekend) and
is `low` with a warning: the contract may ask less, and a flat, an insurance or an older contract up to three
months. Example: "rechtzeitig zum 31.03.2027" → must arrive by Sun 28 Feb 2027, safe date Fri 26 Feb, post by
Mon 22 Feb (before this rule it was filed as "must arrive by Wed 31 Mar", three weeks after the
Deutschlandticket's own deadline, the 10th of March).

---

## 5. Deemed delivery (*Bekanntgabefiktion*)

A letter from an authority legally "arrives" on a fixed day after it was posted, whatever day it
really landed in your letterbox. Since the Postrechtsmodernisierungsgesetz (PostModG) this is the
**4th day** after posting for items posted from **1 January 2025** (3rd day before). Which rule
applies depends on the sender (`RuleContext.delivery_scope`, derived by `scope_for_party_kind`
from the sender's kind and, for a sender filed as a plain *authority*, its name and the letter's
remedy notice: a job centre, the employment agency, pension, care or accident insurance, a statutory
health insurer (a *Krankenkasse*, or by the brand of one of the largest: AOK, Die Techniker/TK,
BARMER, DAK, IKK, BKK, KKH, hkk, HEK, SBK, VIACTIV, BIG direkt gesund, mhplus, Knappschaft — not a
complete list; an unlisted one filed as an insurer counts from its arrival, never later than deemed
delivery), social welfare, a BAföG, Wohngeld or Elterngeld office, or a notice naming the Sozialgericht
or the SGB means social law; the Familienkasse is tax law when the remedy is an *Einspruch*, social law
otherwise; a tax authority by its name — a Finanzamt, a Hauptzollamt (motor vehicle tax), the
Generalzolldirektion, the Bundeszentralamt für Steuern, a town's or a church's *Steueramt*, a *Steuerverwaltung* —
is tax law whatever it was filed as; and a sender that may be an authority (filed as one, or of no or an unknown
kind — never a firm, an insurer or a landlord) is tax law when its name or remedy notice names the Grundsteuer or the
Gewerbesteuer (§ 1 Abs. 2 Nr. 3 AO; not the tax office's *Gewerbesteuermessbescheid* an IHK's dues are measured by,
and for a sender of the unknown kind `other` only a notice that decides it — "Grundsteuerbescheid", "Festsetzung der
Grundsteuer" — never a Hausverwaltung passing it on), unless a fee, a due or another local tax is decided beside it
(`delivery.decides_other_dues`: its remedy notice or the head of the letter names one, "Grundsteuer und
Abfallgebühren", a line gives one with its amount there or on the next line, "Straßenreinigungsgebühr 41,60 €", or a
sentence sets one, "setzen wir die Grundsteuer B und die Abfallgebühren wie folgt fest"), whose earlier date then
counts; or its notice names the AO's provisions on notification or the Einspruch (§ 122, § 347, § 355 AO …, also "§ 347 der Abgabenordnung"), the *Abgabenordnung* as the remedy's law
("Einspruch gemäß der Abgabenordnung" — not as the law of another provision, "Säumniszuschläge nach § 240 der
Abgabenordnung") or the finance court, or an *Einspruch* to a tax authority; so is an authority's
letter that says so outside its remedy notice (`delivery.notified_under_ao`): § 122 or § 122a AO anywhere in it, or
its own heading, above the salutation, naming the Grundsteuer or Gewerbesteuer ("Bescheid über die Grundsteuer B") —
not a list's entry, a line inside a sentence or another notice "vom 12.01.2026", and never when the letter also
decides a fee, a due or another local tax (waste, street cleaning, a dog, a second home), whose earlier date then counts; a federal authority by its name keeps
the general scope but the federal 4th day, below):

| Scope | Senders | Rule | Weekend/holiday? |
|---|---|---|---|
| `ao` | tax office (`tax_office`), customs and other tax authorities by their name, Familienkasse for Kindergeld (EStG), a notice under the AO, municipal Grundsteuer and Gewerbesteuer notices (delivery under the AO, § 1 Abs. 2 Nr. 3 AO, but the remedy is *Widerspruch* or *Klage*) | § 122 Abs. 2 Nr. 1 AO; electronic § 122 Abs. 2a; ELSTER § 122a Abs. 4; abroad: one month (§ 122 Abs. 2 Nr. 2) | **moves** to the next working day (BFH IX R 68/98; AEAO zu § 108 Nr. 2) |
| `vwvfg` | general authorities: immigration office, city, university, broadcasting fee; federal authorities (BAMF, Bundesamt für Justiz, Kraftfahrt-Bundesamt, Bundesnetzagentur …), which apply the federal VwVfG wherever they sit (§ 1 Abs. 1 Nr. 1 VwVfG) | § 41 Abs. 2 VwVfG and the Länder VwVfGs; portal: day after download (§ 41 Abs. 2a) | **does not move** (OVG NRW 19 A 4216/99, Nds. OVG 4 LA 44/10) |
| `sgbx` | health insurer (`health_insurer`), job centre, pension fund | § 37 Abs. 2 SGB X; portal: 4th day after the notification (§ 37 Abs. 2a) | **does not move** (BSG B 14 AS 12/09 R) |
| unknown | — | 3rd/4th day as below | does not move (earliest plausible) |

Only the *end* of the following objection period moves in every scope.

**Channel** (`DateSpec.delivery_rule`): `de_admin_post` (letter), `de_admin_electronic` (e-mail,
4th day after sending) and `de_admin_portal` (made available for download: ELSTER, BundID or another
portal). A portal decision of a general authority — or of a sender whose law is unknown — counts as
delivered the day after download (§ 41 Abs. 2a VwVfG); unless the download day is known, Ordnung
takes the day it was made available as the earliest download. Tax portals use the 4th day after
provision (§ 122a Abs. 4 AO), whatever day the person opened it; for a couple with one address, provision in one
partner's account is enough for both unless one of them asked for paper (§ 122 Abs. 7 S. 2 AO). Social-law portals use the 4th day after the notification (§ 37 Abs. 2a SGB X).

**The Länder.** Authorities of a Land apply their own VwVfG or the federal one by reference; the gazettes were
checked on 4 Nov 2026, for Bremen and Sachsen-Anhalt, whose gazettes could not be reached, the Landtag's record of
the act as adopted, and for Rheinland-Pfalz, whose gazette could not be reached either, the government's statement
of its law in a bill the Landtag adopted (below).

| Land | Delivery day | Source |
|---|---|---|
| Baden-Württemberg | 4th day from 7 Feb 2025; a matter begun before keeps the 3rd (§ 102b) | §§ 41, 102b LVwVfG (GBl. 2025 Nr. 8), landesrecht-bw.de |
| Bayern | 4th from 1 Jan 2025; a matter begun before keeps the 3rd (Art. 98) | Art. 41 Abs. 2, Art. 98 BayVwVfG, last amended by the acts of 9 and 23 Dec 2024 (GVBl. 2024 S. 570, 599), gesetze-bayern.de |
| Berlin | 4th from 1 Jan 2025 (federal VwVfG "in der jeweils geltenden Fassung") | § 1 Gesetz über das Verfahren der Berliner Verwaltung, GVBl. 2016 Nr. 11 S. 218 |
| Brandenburg | 4th from 1 Jan 2025; an e-mailed decision: the day it arrived, if shown | §§ 1, 7 VwVfGBbg of 7 Jul 2009 (GVBl. I/09 Nr. 12 S. 262, 264), last amended by the act of 8 May 2018 (GVBl. I/18 Nr. 8 S. 4), bravors.brandenburg.de |
| Bremen | 4th from 1 Jan 2025 (federal VwVfG "in der jeweils geltenden Fassung") | § 1 Abs. 1 BremVwVfG (Brem.GBl. 2024 Nr. 27 S. 127; in force 6 Apr 2024); Bürgerschaft Drs. 21/299, adopted 13/14 Mar 2024 |
| Hamburg | 3rd; 4th from 14 May 2025 | 12. ÄndG HmbVwVfG of 5 May 2025, HmbGVBl. Nr. 17 of 13 May 2025 S. 338; Art. 54 Verfassung |
| Hessen | 3rd | § 41 Abs. 2 HVwVfG (GVBl. 2010 Nr. 3 S. 18, 32; 2018 Nr. 21 S. 570, 574, 575) |
| Mecklenburg-Vorpommern | 4th from 1 Jan 2025; a matter begun before keeps the 3rd (§ 120a) | Art. 1 Nr. 14, 34, Art. 4 of the act of 11 Dec 2024, GVOBl. 2024 Nr. 27 S. 617 |
| Niedersachsen | 4th from 1 Jan 2025 (federal VwVfG) | § 1 NVwVfG of 3 Dec 1976 (Nds. GVBl. S. 311), last amended by the act of 22 Sep 2022 (Nds. GVBl. S. 589), voris.wolterskluwer-online.de |
| Nordrhein-Westfalen | 4th from 1 Jan 2025 (§ 97: posting decides) | §§ 41, 97 VwVfG NRW (GV. NRW. 2024 S. 1184), recht.nrw.de |
| Rheinland-Pfalz | 4th from 1 Jan 2025 (federal VwVfG, dynamic reference, as the government's bill states it; § 3 Abs. 1 LVwVfG not read) | § 1 Abs. 1 LVwVfG as stated in the reasoning of Landtag RP Drs. 14/2221 (adopted unanimously, PlPr 14/51; GVBl. 2003 Nr. 11 S. 155); mdi.rlp.de; Bürgerschaft Bremen Drs. 21/299 |
| Saarland | 3rd (not confirmed, the cautious count: since 15 Oct 2025 its act probably refers to the federal VwVfG, the 4th day — so the bill and later commentary, but the act itself could not be read, last tried on 23 Dec 2026) | Gesetz vom 27.08.2025, Amtsbl. 2025 Nr. 38 S. 854 (Landtag Drs. 17/1587), not read: every Saarland host refused |
| Sachsen | 4th from 1 Jan 2025 (federal VwVfG "in der jeweils geltenden Fassung") | § 1 SächsVwVfZG, revosax.sachsen.de |
| Sachsen-Anhalt | 4th from 1 Jan 2025 (federal VwVfG "in der jeweils geltenden Fassung"; checked against the Landtag record) | § 1 Abs. 1 VwVfG LSA of 18 Nov 2005 (GVBl. LSA S. 698, 699); Landtag LSA Drs. 4/1838, 4/2412 |
| Schleswig-Holstein | 4th from 1 Jan 2025 | § 110 Abs. 2 LVwG; Art. 1 Nr. 2, Art. 2 Abs. 2 of the act of 13 Dec 2024, GVOBl. 2024 Nr. 15 S. 934, 936 |
| Thüringen | 4th from 1 Jan 2025 (federal VwVfG, dynamic); older periods under the old law (§ 8 Abs. 3) | §§ 1, 8 ThürVwVfG, Art. 90, GVBl. 2024 Nr. 9 S. 277, 278, 297 |

Before a Land's switch its old law counts the 3rd day. For the Saarland, whose act of 2025 could not be read,
Ordnung uses the **3rd day** with `medium` confidence (SPEC § 21). When the Land is unknown it counts the **4th
day**, the rule of the federal VwVfG and of every Land but Hessen (the Saarland's is not confirmed), and, when the 3rd day gives an
earlier deadline, a warning names that deadline with its own send-by date ("If it is in Hessen or the Saarland …",
`medium`, `vwvfg_land_days`): an unknown Land is far more often one of the fourteen, and counting the 3rd day made
their letters' deadlines a day early, or more around weekends and holidays. It keeps the **3rd day** (`medium`) when
the letter shows a sign of Hessen or the Saarland (`ordnung.rules.postcodes.land_signs`: a postcode GeoNames lists
there in the sender's address or after a town anywhere in the letter's visible text — the person's own address, a
court's —, a postcode GeoNames doesn't list, a Postfach's or a large customer's, by its first two digits (34–36 and
60–65 for Hessen, 66 for the Saarland: "Postfach 3920, 65029 Wiesbaden"), or the Land's name, adjective, web domain
or procedure act, HVwVfG or SVwVfG, or one of its larger towns — Wiesbaden, Frankfurt am Main, Darmstadt, Kassel,
Gießen, Offenbach, Saarbrücken, Saarlouis … — in the sender's name, e-mail, web address or the letter), or the
person lives there (an authority that writes to someone is most often of their own
Land); for a period counted backwards from the delivery day, where the later day would make the date later; and for
a letter posted before 14 May 2025, when Hamburg, the last Land, switched. A sign is only a reason to keep the earlier
date: it never sets the sender's Land or its holidays (ADR 0019). A federal authority — a *Bundesamt*, *Bundesanstalt*,
*Bundesinstitut*, federal ministry, the Bundesnetzagentur, Bundeskartellamt, Bundesverwaltungsamt, Bundespolizei … by
its name, not the employment agency or the pension insurance (social law) nor the Bundeszentralamt für Steuern (tax
law) — applies the federal VwVfG wherever it sits (§ 1 Abs. 1 Nr. 1 VwVfG): the 4th day for items posted from
1 January 2025, with no doubt about a Land (`is_federal_authority`). Bremen and
Sachsen-Anhalt apply the federal VwVfG "in der jeweils geltenden Fassung" (Bremen since 6 Apr 2024); their 4th day
rests on the bill as the Landtag adopted it and the vote, as their gazettes could not be reached. Rheinland-Pfalz's
rests on less. The act its Landtag adopted in 2003 (Drs. 14/2221, unanimously, PlPr 14/51) only changes the date of
the federal VwVfG its § 1 Abs. 1 cites; the words "in der jeweils geltenden Fassung" are in the government's
statement of § 1 Abs. 1 in the bill's reasoning, which the Land's Ministry of the Interior (mdi.rlp.de) and
Bremen's bill (Drs. 21/299, naming Rheinland-Pfalz among the Länder with such a reference law) bear out. § 3 Abs. 1
LVwVfG, which modifies § 41 Abs. 2 Satz 1 VwVfG, the sentence that sets the delivery day, was not read from an
official text; it is taken to concern only "im Inland", as do § 15 Satz 1 and § 16 Abs. 1 Nr. 3, which it names with
it. The evaluation's statute folder, which takes only a portal's or a gazette's text, holds none of the three
([`evals/law/SOURCES.md`](../evals/law/SOURCES.md)). A Sachsen-Anhalt authority's decision in an OZG mailbox counts
as delivered on the 4th day after it was made available (§ 2 Abs. 5 VwVfG LSA with § 9 Abs. 1 OZG); Ordnung counts
the day after, which is earlier, the safe side. In
Baden-Württemberg, Bavaria and Mecklenburg-Vorpommern a matter begun before the switch and not finished keeps the
old law's 3rd day (§ 102b LVwVfG, Art. 98 BayVwVfG, § 120a VwVfG M-V) — for a decision under the Land's own
procedure law, by an authority of the Land or a municipality there — which a letter rarely shows: Ordnung counts
the 4th day and, when the 3rd gives an earlier deadline, a warning names that deadline and its own send-by date,
counted as the receipt counts one (`medium`, `vwvfg_land_old_procedures`); the date itself doesn't move, so whoever
files on the date shown rather than posting by its send-by date can be late in an older matter Ordnung doesn't
recognise: by a day, or by more where a weekend follows. When the letter gives a day before the switch for its
matter's start — the application, the objection, the hearing — in words Ordnung knows (`stated_days.matter_begun_days`:
"Ihr Antrag vom …", "Sie haben am … einen Antrag auf … gestellt", "Ihr am … eingegangener Bauantrag", "legten Sie am …
Widerspruch ein") — it counts the **3rd day** itself, and the warning names the day it
found and a newer matter's deadline (`medium`): posted Wed 4 Nov 2026 in Bavaria on an application of 12 Aug 2024 →
Sat 7 Nov → Mon 7 Dec 2026 (a newer matter: Tue 8 Dec). "Ihr Verfahren hat vor dem 1. Januar 2025 begonnen" counts
as begun by the day before, and so does "Ihr Verfahren war am 1. Januar 2025 bereits anhängig". A rule for older matters
in general ("Für Verfahren, die vor dem … begonnen haben") or a condition does not say that this matter is one, and
another proceeding ("Ihr Asylverfahren", a divorce) or a child's birthday is not its start. Other wordings keep the 4th
day and the note. Where the person acts on the 4th day's date, the earlier deadline is said too: the calendar event
repeats the warning under when to post, the morning notification adds "(earlier for a matter begun before 1 January 2025)" and Today says "Worth a second look" beside
the date, as the letter's page does; their reminders still follow the 4th day's send-by date. A Brandenburg
authority's e-mailed decision counts from the day it arrived when that can be shown (§ 7 VwVfGBbg): Ordnung counts
from the day it was sent, the earliest it can have arrived, or from the arrival day you entered when that is before
the 4th day (`vwvfg_bb_7`); a later arrival keeps the 4th day and the late-arrival note.

**A letter that states the 3rd day itself.** Many letters still say that they count as delivered on the 3rd day after
posting ("gilt am dritten Tag nach der Aufgabe zur Post als bekannt gegeben"; `stated_days.states_third_day`). The day
follows from the law, not from the notice, so under tax and social law, for a federal authority and in a Land without a
rule for older matters such a sentence is an old text: Ordnung counts the law's day and says nothing. In
Baden-Württemberg, Bavaria and Mecklenburg-Vorpommern the sentence can be right, because an older matter keeps the 3rd
day: there Ordnung counts it, the earlier date, and the warning names the 4th day's deadline (`medium`, "please check"),
unless the letter also gives its matter's start, before the switch: then nothing is left to check. Until you set the
sender's Land, Ordnung counts the 3rd day too, as with a sign of Hessen (`medium`). An old rule told as over ("nicht
mehr am dritten Tag") is not read as such a statement. In a letter that states the 4th day too, neither is a
sentence about other letters ("für Verfahren, die vor dem … begonnen haben", one sent through a portal); when nothing
says which of the two holds, the 3rd day counts. So a decision that only explains why an old objection came late can get
the earlier date there. The assistant's rules tool has no page to read: it reads the sentence in the period's words
(`spec.text`).

In the app a sender's Land is unknown until you set it for that sender (*Which state is this sender in?*
in its drawer) or say Yes when Ordnung asks *Is X in Bavaria?* from the postcode on their letter: reading a
letter never sets it. Until then a Land authority's letter gets the 4th day with the note above, or the 3rd day where
the letter states it or points to Hessen or the Saarland (an e-mailed decision: the day it was sent), and nationwide holidays, at
lower confidence; *Is X in Hesse?* is asked when the postcode suggests one of those two and a date was counted with
the 4th day (`waits_for_sender_land`: until then it may be a day late). The benchmark gives Ordnung the Land the
letterhead prints. Replayed without it on 2026-12-06, while Ordnung still counted the 3rd day for every unknown Land,
Ordnung scored 85.7 % on the test split, 89.3 % on the holdout split and 85.7 % on the holdout2 split instead of
100 %, with no late date, and 100 % on each with the state the postcode on their letter suggests confirmed
([0.4.0's evals.md](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/docs/evals.md#64-the-app-as-it-ships-without-the-senders-land)). Counting the 4th day
removes the misses that came from the 3rd; those of regional holidays stay.

**Posting day.** The day the letter was handed to the post counts, not the printed date (§ 122 Abs. 2 Nr. 1 AO,
§ 41 Abs. 2 VwVfG, § 37 Abs. 2 SGB X: "nach der Aufgabe zur Post"; an electronic decision: "nach der Absendung")
— the printed date is the conservative stand-in while that day is unknown, because posting can only be the same day
or later. A letter that states its posting day itself gives the legal start, and Ordnung counts from it
(`ordnung.ingest.stated_days`, `stated_posting_day`):

- **Found in code.** A word for sending the letter off and one date beside it, in the same sentence or as a label
  and its value, on the letter's own visible text, never its hidden text. The words: handing it to the post ("zur
  Post gegeben / gebracht / aufgegeben", "der Post übergeben", "Aufgabe zur Post", "Einlieferung"), sending it
  ("abgesandt", "abgesendet", "Absendung", "Absendedatum", "versandt", "Versand", "verschickt", "abgeschickt",
  "übersandt"), the outgoing mail ("Postausgang", "Postabgang", "Ausgang", "Abgang", "Poststempel"), an office's
  dispatch note ("Ab-Vermerk", "Absendevermerk", "Abgangsvermerk"), and "posted", "mailed", "dispatched",
  "sent on", "date of dispatch". The date after the word ("Datum der Absendung: 21.11.2026", "Der Versand erfolgte
  am 21.11.2026", "Zur Post gegeben am: …", a form's "Zur Post gegeben am (Datum) …", "Tag der Absendung:
  Donnerstag, der …", an info block's "Aufgabe zur Post" over its date) or before a verb ("Der Bescheid ist am
  21.11.2026 an Sie abgesandt worden", "am Donnerstag, dem 17.12.2026 zur Post gegeben"). Never "Gegeben am …" alone,
  the day a decision is issued. Never the rule a remedy notice explains ("am vierten Tag nach der Aufgabe
  zur Post"), a sending yet to come, one that must happen or a condition ("wird am … versandt", "Der Versand
  erfolgt am …", "muss am … abgesandt sein", "wenn die Absendung am … erfolgt"), a planned or future one by a word
  before the label ("Voraussichtlicher Versand: …", "Geplanter Versand", "Nächster Versand", "Versand frühestens am
  …"), a sending label joined to its date by a colon that doesn't start its line or column (an info block's label
  does: "Ihr Ausweis wird gesondert zugesandt. Versand: …" is the card's), another document's ("Ihr am
  … abgesandtes Schreiben"), a day the letter was received ("Eingang", "eingegangen am", "erhalten am"), its own
  date line, a due day or an e-mail's header ("Gesendet: …", "Sent: …": a forwarded e-mail's is the day it was
  forwarded). The day must be after the letter's date and at most 14 days later (`POSTING_DAY_SPAN`), the only
  such day, and the reading must name that day, the letter's date or none.
- **Named by the reading.** A later posting day the reading names (`anchor_date`) counts when it is grounded:
  written on the letter's visible text beside a word for sending it — in the sentence of a sending word that isn't
  the rule's or one to come, with no word tying the day to another event ("bis", "fällig", "Frist", "Termin",
  "vom", "als bekannt gegeben", "zugestellt", a debit's "Abbuchung", "Lastschrift", "Einzug", "abgebucht") and no
  other date of the sentence nearer the word ("Versand: 16.12.2026, Abbuchung am 21.12.2026": the 16th) — in any
  format it uses (`stated_days.posting_word_days`,
  `RuleContext.posting_word_days`: "Der Bescheid wurde am Montag, dem 23.11.2026, von der Poststelle an Sie
  abgesandt"), never only as the day it counts as delivered ("gilt am vierten Tag nach der Aufgabe zur Post, also am
  22.11.2026, als bekannt gegeben": counted from it as posting, the 4th day would be added twice), a due day, an
  appointment, an e-mail's "Gesendet:" header or a day received, nor as the day the letter says it was delivered
  (`RuleContext.delivery_days`); at most 14 days after the letter's date, and code found no posting day at all, so
  nothing on the letter contradicts it. Counted from, but "please check" (`medium`,
  `deadlines._read_posting_counted`): code didn't find the day in a wording it knows. When code found a posting day,
  code's day wins: a reading naming another one leaves the letter's date as the start. Up to the version after
  0.5.0 any day the letter wrote anywhere grounded it, at `high`.

The receipt says "Letter sent … counts as delivered on …", and a warning names the date counted from the letter's
own date: acting by then is on time either way. A later posting day Ordnung can't count from — one the reading
names that isn't grounded, one more than 14 days after its date, two different days the letter states, or the
letter and its reading naming different days — leaves the letter's date as the start, never late, but the warning
saying so, and why, is a soft failure (`deadlines._later_posting_kept`): if the later day is the real one, the
legal deadline is later too, so the date is `medium`, "please check". A posting day the reading names *before*
the letter's date is counted from, the earlier, never-late day, but a letter is posted on its date or later: unless
the letter states that day itself, the day may be misread or another document's, and counted from the letter's
date the deadline would be later — `medium`, "please check", too (`deadlines._earlier_posting_counted`). Up to
version 0.5.0 Ordnung kept the letter's date even for a day the letter states
(an earlier legal-research verdict: never replace the anchor with a later date); a day the authority prints on the
letter itself is no estimate, so the verdict now covers only days the letter doesn't state. Earlier versions only
noted a later day the reading named, and counted from an earlier one silently: the date stayed `high`.

**Delivery day.** A formally served court order's periods run from its service (§ 692 Abs. 1 Nr. 3, § 339
Abs. 1 ZPO), a private declaration's from its arrival (§ 130 BGB) — a dismissal handed over in person arrives that
day. When the letter states that day — the server's note ("Zugestellt am 23.11.2026", "Zustellvermerk: am … in den
Briefkasten eingelegt", "Zustelldatum: …", "Zustellung am …"), the line a messenger adds ("Durch Boten am 19.11.2026
um 10:20 Uhr in Ihren Briefkasten eingeworfen", "Eingeworfen am … durch Bote …", "Zustellung per Bote am …"), a
handover's note ("Persönlich übergeben am …", "Am … persönlich ausgehändigt", "Übergabe am …", "Übergeben am … im
Büro in Anwesenheit von … (Zeuge)", "Delivered by hand on …", "Delivered on …", "Handed over on …"), the date the
server wrote on the yellow envelope a page shows ("Zugestellt am", "zugest." beside the date written by hand, on its
line or the line above or below, also when the page's text layer splits the note or the date: read from the words
as they are seen), formal wordings ("Zugestellt am Freitag, dem …", "Zugestellt am: …", "Zugestellt am (Datum) …",
"Datum der Zustellung (vom Zusteller einzutragen): …"), an arrival ("Zugegangen am …", "Zugang der Kündigung am …", "Zugang: …") or the recipient's
acknowledgement ("Erhalten am … (Unterschrift)", "Empfangsbestätigung: …", "Received on …", "Ich habe die Kündigung
vom 18.11.2026 am 19.11.2026 erhalten") — a period from its arrival whose reading gives no day counts from it (`stated_delivery_day`),
and the deadlines the law adds, which never have a day of their own, count from it too: a Mahnbescheid that states
its service day gets one objection to-do, not a second, earlier one from its printed date asking for the envelope's
date. The day is found in code on the letter's own visible text: on the letter's date or at most 14 days later
(`DELIVERY_DAY_SPAN`), the only such day, never the rule a notice explains ("zwei Wochen nach dem Tag der
Zustellung", "drei Wochen nach Zugang der Kündigung"), a delivery yet to come or a condition ("wird Ihnen am …
zugestellt", "Sollte Ihnen das Schreiben am … nicht zugegangen sein"), the sender's own receipt ("Ihr Schreiben ist
uns am … zugegangen", "Wir haben … am … erhalten"), something still to come ("Sie erhalten am … eine Gutschrift"),
the post ("der Post übergeben am …" is a posting day), a flat's handover ("Die Übergabe der Wohnung erfolgt am …"),
an appointment or another thing's handover — "Zustellung am", "Übergabe am", "Zugang am" and "übergeben / ausgehändigt
am" without "persönlich" name those as often as this letter's delivery, so they count only with the day right after
them, nothing before them in their clause but words for this letter ("Diese Kündigung: Übergabe am …"), no time of
day in the line, and nothing after the day but who handed it over or saw it done ("durch Frau Schulz", "im Beisein
von …", a signature line): never "bei der Übergabe am 25.11.2026 um 10:00 Uhr", "Termin zur Übergabe am …",
"Wohnung: Übergabe am …", "Ihre Arbeitspapiere: ausgehändigt am …", "Zugang am … nur nach Voranmeldung",
"Zustellung am … per Post (Arbeitszeugnis)" — or another document's ("der Ihnen am 28.10.2026 zugestellte Mahnbescheid", "Mahnbescheid vom …, zugestellt am …"). An
*Eingang* stamp is no delivery day: printed on a letter's page it is the sender's stamp on the person's earlier
letter as often as the person's own on this one, and code can't tell the two apart — the letter's date stays the
start, the earliest.

Nor is a day that may be something else's (`service_notes.may_be_another_s`): a last day ("… muss dem Landratsamt
spätestens am … zugegangen sein"), a delivery to the sender's or an office's own letter box, the day of a deposit
("niedergelegt am …"), and the service on the party that went to court or its lawyer ("der Klägerin am … zugestellt", "an
Klägervertreter am …"), since each party's period runs from its own service (§§ 339, 517 ZPO). "Beklagte" and
"Antragsgegner" are read as the letter's reader. Such a day never counts alone; before another day it keeps that one from
counting, because the letter may be either party's, and the letter's date stays the start, asking. An empty "Zugestellt
am:" takes no date that has a label of its own ("Frist bis   24.11.2026" on the next line), and a table with a day of
service for each name settles none.

Three fuller notes of a formal service are read too, each only in its usual words (`ingest/service_notes.py`):
substituted service by name ("Ersatzzustellung am …", "Ersatzzustellung nach § 180 ZPO erfolgte am …"); this document
handed to the person or to someone of their home or business (§§ 177, 178 ZPO: "Das Schriftstück wurde am … Ihrem
Mitbewohner übergeben" — never "dem Ehemann" alone, who may be the other side's); and the notice of a deposit at the post
office or the court ("Die Mitteilung über die Niederlegung wurde am … eingeworfen"), the day such a letter counts as
served (§ 181 ZPO). In a letter that was deposited no "ausgehändigt am …" or "erhalten am …" counts: that is the day it
was picked up. "Zustellung" may name how it was done, with a time of day ("Zustellung: am … um 9:05 Uhr durch Einlegen in
den Briefkasten"). In other words the letter's date stays the start, asking for the day on the envelope.

A day the reading names for a period of its own counts when the letter writes it as that day
(section 1, `read_delivery_day`: beside a delivery word, within 14 days of the letter's date, one of the days code
found when it found any — a looser reading than the finder's, which also takes a delivery that happened in running
text, the goods' included: "Unser Auslieferungsteam hat Ihnen heute, am 18.11.2026, den Esstisch geliefert", never
the sender's own receipt nor goods yet to come); a day the person enters counts when it is earlier (the earlier of
the two, as for any start the letter names).

The deadlines the law adds also count from a delivery day **only the reading names** — a period's arrival date, or
a key fact about this letter's delivery by its label ("Zugang der Kündigung", "Zugestellt am", "Zustellung",
"Persönlich übergeben", "Durch Boten", "Date of service", "Delivery of the dismissal"; never "Delivery of employment
reference", "Zustellung des Arbeitszeugnisses" or a bare "Zugang") — when code found none and it is grounded
(`grounded_delivery_day`): the letter writes that date beside a word for delivering it (`stated_days.
delivery_word_days`, `RuleContext.delivery_word_days`: in a line with a delivery word that isn't one of the weak ones
above, no delivery to come or condition, and no word tying the day to another document — "Die Kündigung vom
18.11.2026 wurde Ihnen am 19.11.2026 durch Boten überbracht", two dates the finder settles none of), it is on the
letter's date or at most 14 days later, and it is the only such day the reading names (when code found two days of
its own, it must be one of them). A day written only elsewhere — "Ihre Arbeitspapiere erhalten Sie am 10.12.2026 per
Post", an appointment — never grounds it. The model may misread a date or name one the letter gives for something else; counted from such a day, the
deadline would be later than the law's, so without that grounding the letter's date stays the start (`low`, asking
for the day).

**Early receipt changes nothing** (BFH X R 96/98; BSG B 14 AS 12/09 R) — except an e-mailed decision of a
Brandenburg authority, which counts from the day it arrived when that can be shown (§ 7 VwVfGBbg). **Late receipt** only helps
if you can show it (BFH VI R 18/22, VI R 6/23, IX B 95/25): Ordnung keeps the earlier deadline and
adds the later one as a warning. The exception is a tax decision made available in ELSTER from 2026: § 122a Abs. 4 AO
counts from the provision alone, so the note says that the later day moves nothing. A **pre-dated** letter (received before its printed date) is
counted from the day it arrived, with a hint that you may get more time (Wiedereinsetzung).

**Formal delivery.** With a yellow envelope (*Postzustellungsurkunde*) the date written on the
envelope is the delivery day — no 4-day rule. The reading passes it as the period's start, code finds it on a scan
of the envelope (the server's note beside the date written by hand), or the person enters it; a page that shows the
envelope ("Zustellungsumschlag", "Vom Zusteller auszufüllen", a "Zustellungsauftrag" beside "Förmliche Zustellung")
marks the letter as served formally, as its header would. A period of such a letter read as counted from the day it
would usually count as delivered, or from its date while its words count from service, runs from that day too
(section 1).
With *Einschreiben mit Rückschein* the date on the return receipt counts; with
*Übergabe-Einschreiben* the 4th day after posting (§ 4 Abs. 2 VwZG). A DateSpec cannot say which of
these a fine or penal order came by, so for § 67 OWiG and § 410 StPO the 4th-day fiction is never
applied: without the envelope date (`anchor="explicit_date"`/`"receipt"`) the two weeks are counted
from the letter's date, the earliest plausible start, with a warning to enter the envelope date. An *Einwurf-Einschreiben* is no
formal delivery: it is treated as an ordinary letter — unless the letter says it is meant as a
formal delivery, in which case the day it was put in your letterbox is used (the earlier, safe date).

| Posted | Sender (Land) | Delivered | Deadline (one month) | Source |
|---|---|---|---|---|
| **Tue 15 Sep 2026** | **tax office (NW)** | **Sat 19 Sep → Mon 21 Sep** | **Wed 21 Oct 2026** | hero case |
| Tue 29 Sep 2026 | tax office (NW) | Sat 3 Oct (holiday) → Mon 5 Oct | Thu 5 Nov 2026 | *ao 122* |
| Thu 24 Sep 2026 | tax office | Mon 28 Sep | Wed 28 Oct 2026 | *ao 122* |
| Tue 22 Dec 2026 | tax office (BE) | Sat 26 Dec → Mon 28 Dec | Thu 28 Jan 2027 | *ao 122* |
| Mon 21 Sep 2026 | tax office (NW) | Fri 25 Sep | Sun 25 Oct → Mon 26 Oct 2026 | *ao 355* |
| Fri 27 Feb 2026 | tax office (HE) | Tue 3 Mar | Fri 3 Apr (Good Friday) → Tue 7 Apr 2026 | *ao 355* |
| Mon 30 Dec 2024 | tax office | Thu 2 Jan 2025 (old 3-day rule) | — | *ao 122 transition* |
| Thu 2 Jan 2025 | tax office (NW / BY) | Mon 6 Jan / Tue 7 Jan (Epiphany in BY) | — | *ao 122 transition* |
| Mon 27 Oct 2025 | tax office (NI / BY) | Mon 3 Nov (Reformation Day in NI) / Fri 31 Oct | Wed 3 Dec / Mon 1 Dec 2025 | *ao shift* |
| Wed 23 Dec 2026 | tax office, e-mail | Sun 27 Dec → Mon 28 Dec | Thu 28 Jan 2027 | *ao 122 Abs. 2a* |
| Thu 2 Apr 2026 | ELSTER download | Mon 6 Apr (Easter Monday) → Tue 7 Apr | Thu 7 May 2026 | *elster* |
| Mon 14 Sep 2026 | authority portal (Bavaria), made available | Tue 15 Sep (day after the earliest download) | Thu 15 Oct 2026 | *vwvfg portal* |
| Tue 15 Sep 2026 | tax office, sent abroad | Thu 15 Oct | Sun 15 Nov → Mon 16 Nov 2026 | *ao abroad* |
| Tue 29 Sep 2026 | Bauamt (NW) | Sat 3 Oct — **not moved** | Tue 3 Nov 2026 | *vwvfg* |
| Tue 27 Oct 2026 | City of Hannover (NI) | Sat 31 Oct — not moved | Mon 30 Nov 2026 | *vwvfg* |
| Wed 23 Dec 2026 | immigration office (NW) | Sun 27 Dec — not moved | Wed 27 Jan 2027 | *vwvfg* |
| Tue 29 Sep 2026 | authority in Hessen | Fri 2 Oct (3rd day) | Mon 2 Nov 2026 | *vwvfg Hessen* |
| Tue 29 Sep 2026 | authority in Thüringen | Sat 3 Oct — not moved | Tue 3 Nov 2026 | § 1 ThürVwVfG |
| Mon 3 Mar 2025 | authority in Schleswig-Holstein | Fri 7 Mar | Mon 7 Apr 2025 | § 110 LVwG |
| Tue 9 Dec 2025 | authority in Mecklenburg-Vorpommern | Sat 13 Dec (a matter begun before 2025: Fri 12 Dec) | Tue 13 Jan 2026 (older matter: Mon 12 Jan) | § 120a VwVfG M-V |
| Fri 30 Oct 2026 | authority in Brandenburg, e-mail | Fri 30 Oct (the day it was sent, the earliest arrival) | Mon 30 Nov 2026 | § 7 VwVfGBbg |
| Tue 29 Sep 2026 | job centre | Sat 3 Oct — not moved | Tue 3 Nov 2026 | *sgg 84* |
| Fri 27 Nov 2026 | health insurer (BE) | Tue 1 Dec | Fri 1 Jan → Mon 4 Jan 2027 | *sgg 84* |
| Wed 26 Sep 2007 | social court letter (3-day era) | Sat 29 Sep 2007 | Mon 29 Oct 2007 | BSG B 14 AS 12/09 R |
| Mon 14 Sep 2026, arrived Wed 16 Sep | tax office | Fri 18 Sep (early arrival ignored) | Mon 19 Oct 2026 | *early receipt* |
| Mon 14 Sep 2026, arrived Tue 22 Sep | tax office | Fri 18 Sep | Mon 19 Oct 2026 (Thu 22 Oct only if late arrival is shown) | *late receipt* |
| dated Fri 16 Oct 2026, arrived Thu 15 Oct | tax office | counted from Thu 15 Oct | Mon 16 Nov 2026 | *pre-dated letter* |

---

## 6. Objections and other statutory deadlines

| Remedy | Period | Runs from | Citation | Rule id |
|---|---|---|---|---|
| Tax objection (*Einspruch*) | 1 month | deemed delivery | § 355 Abs. 1 AO | `ao_355` |
| Objection to an authority (*Widerspruch*) | 1 month | delivery | § 70 VwGO | `vwgo_70` |
| Objection in social law (*Widerspruch*) | 1 month (3 abroad) | delivery | § 84 SGG | `sgg_84` |
| Objection to a fine (*Einspruch gegen Bußgeldbescheid*) | 2 weeks | formal delivery (yellow envelope) | § 67 OWiG, § 43 StPO | `owig_67` |
| Objection to a penal order (*Strafbefehl*) | 2 weeks | formal delivery | § 410 StPO | `stpo_410` |
| Court action (*Klage*) | 1 month (SGG: 3 abroad) | delivery of the decision | § 74 VwGO, § 47 FGO, § 87 SGG | `klage_1_month` — "get advice" warning, at most `medium` |
| Hearing form (*Anhörungsbogen*) | **none** — the reply date is a request | — | § 55 OWiG | `owig_55` |
| Missing/wrong instructions (*Rechtsbehelfsbelehrung*) | 1 year | delivery | § 356 Abs. 2 AO, § 58 Abs. 2 VwGO, § 66 Abs. 2 SGG | `rbb_one_year` |

When a DateSpec names one of these statutes (`legal_basis`, e.g. "§ 355 Abs. 1 AO"), the engine
checks the letter's period against the statute and uses the earlier date if they differ. Three months
are accepted only where the law allows them (SGG remedies after delivery abroad, §§ 84, 87 SGG).

| Delivered | Remedy (seat) | Deadline | Source |
|---|---|---|---|
| Thu 17 Sep 2026 | fine (Bavaria) | Thu 1 Oct 2026 | *owig 67* |
| Sat 19 Sep 2026 (put in letterbox) | fine (NW) | Sat 3 Oct → Mon 5 Oct 2026 | *owig 67* |
| Fri 11 Dec 2026 | fine (Berlin) | Fri 25 Dec → Mon 28 Dec 2026 | *owig 67* |
| Übergabe-Einschreiben posted Mon 21 Sep 2026 | fine | delivered Fri 25 Sep → Fri 9 Oct 2026 (with that day as anchor); from the letter's date alone Ordnung shows Mon 5 Oct 2026 | *owig 67* |
| Wed 4 Nov 2026 | penal order, AG Dresden / AG München | Thu 19 Nov / Wed 18 Nov 2026 | *stpo 410* |
| Fri 18 Dec 2026 | penal order, AG Hamburg | Fri 1 Jan → Mon 4 Jan 2027 | *stpo 410* |
| Thu 10 Sep 2026 | tax objection against a VAT return filed that day | Sat 10 Oct → Mon 12 Oct 2026 | *ao 355* |
| Thu 15 Oct 2026 (abroad) | social-law objection, 3 months | Fri 15 Jan 2027 | *sgg 84* |
| Fri 16 Oct 2026 (yellow envelope) | court action, VG Frankfurt | Mon 16 Nov 2026 | *klage* |
| Mon 21 Sep 2026 | hearing form "reply within a week" | Mon 28 Sep 2026 — shown as a request, `medium` | *owig 55* |

**One-year fallback** (`compute_one_year_fallback`): only if the instructions on how to object were
missing or wrong. Whether they were is a legal judgement, so the result is always `low` confidence
and the app shows it only as a warning ("get advice"), never as the deadline:

| Delivered | Outer limit |
|---|---|
| Tue 7 Oct 2025 | Wed 7 Oct 2026 |
| Fri 31 Oct 2025 (Leipzig) | Sat 31 Oct → Mon 2 Nov 2026 |
| Thu 29 Feb 2024 | Fri 28 Feb 2025 |
| Fri 3 Oct 2025 (authority, not moved) | Sat 3 Oct → Mon 5 Oct 2026 |

**Payments.** A payment deadline moves off weekends like any declaration (§ 193 BGB). `send_by` for a
payment is **one bank business day** before the due date: a transfer reaches the payee's bank by the
end of the next business day (§ 675s Abs. 1 BGB), and banks do not process transfers on 24 and 31
December, which are skipped too (a payment due Mon 4 Jan 2027 should be ordered by Wed 30 Dec 2026). Consumers normally pay on time by ordering the transfer
by the due date (BGH VIII ZR 222/15), but tax payments count on the day of credit (§ 224 Abs. 2 AO).
Example: tax back payment on the hero letter — due Wed 21 Oct 2026, order the transfer by Tue 20 Oct.

### When the reading leaves the objection deadline out

A reading can come back without the deadline to object although the letter states it: almost blank (no
to-do, sender, letter date, key fact, reference, contract, change, payment or remedy), or without any to-do
that dates an objection on a letter whose visible text shows an administrative act, with a notice that
speaks of a remedy against that letter (not a later decision's, one already lodged, a direct debit's or one
the letter rules out). Code then reads the letter's own instructions on how to object (`ingest/gaps/`, SPEC
§ 8; no model call) and files **one** to-do, always `low` and "Please check". Its date is never later than
the letter allows when the letter's own date is read — but for an envelope date the person types for a letter
served with a *Postzustellungsurkunde* (below) — and ADR 0015 lists the planted layouts that can defeat this:

- **The period.** Every period a sentence naming a *Widerspruch*, *Einspruch*, *Klage*, an objection or an
  appeal states — and the sentence after it, when that names neither a remedy nor a payment ("Monatsfrist"
  is one month; words split across lines are joined). On a decision on a remedy (a Widerspruchsbescheid), a
  sentence that reports a remedy already lodged without offering one ("…, da er nicht innerhalb eines Monats …
  erhoben wurde") is none — never a condition ("…, wenn nicht innerhalb von zwei Wochen … Einspruch eingelegt
  worden ist", "Ist … kein Widerspruch erhoben worden, …", "die Frist ist gewahrt, wenn …"), and on any other
  letter every such sentence stays a notice. The one that **ends first** counts, counted in the
  calendar from the letter's date (from 1 Feb, one month ends on 1 Mar, 30 days on 3 Mar), so a planted
  longer period never makes the date later. It is dated only when it lasts from a week to a month — every
  domestic remedy period does (§ 70/§ 74 VwGO, § 355 AO, § 47 FGO, § 84/§ 87 SGG, § 67 OWiG, § 410 StPO,
  § 692 ZPO) — and when no notice holds a period that can't be read or dated (Werktage, years, "binnen
  eines Kalendermonats") or that counts back from an event ("spätestens zwei Monate vor Mietende"):
  otherwise the to-do has no date, to be found in the letter. A period shorter than a week (an attacker's
  "binnen eines Tages") never puts a date on Today.
- **The start.** The earliest date the letter gives for itself. Only dates of the letter's own kinds set
  it: the first page's "Datum:" or "Date:" (or a label of the letter's own date: Bescheid-, Brief-,
  Ausstellungs-, Erstellungs-, Bearbeitungsdatum, "Erstellt am"), "Place, (Freitag,) (den) date" among its
  header lines (also "Ort, Datum: Place, date", and beside "Ihr Zeichen:") whose place the page names after a
  postcode on the same line, or in a line above it — the same town shortened, with its river or its district
  ("Frankfurt a. M." for "60311 Frankfurt am Main", "Halle (Saale)", "Berlin-Mitte" for "Berlin", umlauts spelled
  out: "Muenchen"), never another word after it ("Frankfurt Hauptwache") —, DIN 5008's date line right under the
  recipient's address (a date alone — never with an appointment's time under it, though opening hours that say so
  or run Mo–Fr and a line naming its own date and time, "Meldeaufforderung zum … um 9:00 Uhr", are no
  appointment's — or such a place and date), a date alone on the page's first line when the header gives no other
  (a date the page names as its own at its foot, "Beispielhausen, den 06.11.2026" over the signature, lowers it and
  a date line's: either may be a received stamp), the reference line's value under a "Datum" column (never after a due word,
  never a payments table's or a "Stichtag" column's), "mit diesem Bescheid vom …", the decision the notice names
  right before "vom" ("Bescheid vom …", never "Antrag vom", "Ihr Schreiben vom" or "für die Zeit vom …") and the
  reading's date — never an appointment's "Datum:" ("Ihr Termin:", a heading "Ihr Termin" or "Einladung …" above
  it, "Uhrzeit:" under it; never an info block's rule for visits, "Termine nach Vereinbarung", nor a department's
  name, "Terminvergabe", above the letter's own "Datum:"). Any other date (another "…datum" such as "Einzugsdatum",
  "Stand:" in the header or on the date line — in the body, "Forderungsaufstellung, Stand: …", it is no date of the
  letter's at all —, a print or copy date, a date alone, a continuation page's, and a date named like the letter's own but of no own kind: a place
  the page names nowhere else, "Abholung am Schalter, …", "Sprechtag, Dienstag, …") is weak: it lowers the start
  within 14 days, never sets it, and is ignored when later. So while the letter's own date is unread, a planted
  later line or an appointment's starts nothing without the reading's date beside it. A date after the letter arrived
  is no start, and a Widerspruchsbescheid dated only by the decision it reshapes gets none. A notice about another
  decision ("Gegen den Gebührenbescheid …", or "Hiergegen …" / "dagegen" on a letter that never names itself a
  decision): the dates the letter gives a decision ("mit Gebührenbescheid vom …", "Schreiben vom …" — never the
  hearing before this one, "Mit Schreiben vom … haben wir Sie angehört") are weak, so one more than 14 days
  earlier leaves the to-do undated; on a letter that sends or reminds of that decision (a cover letter, a reminder:
  "Zahlungserinnerung", "die noch offen ist") and gives it no date, the to-do is undated (its period runs from that
  decision); otherwise it counts from the letter's own date. "… nach Bekanntgabe des Bescheides" beside "Gegen
  diesen Bescheid ist der Widerspruch gegeben." is this letter. When the strong dates are more
  than **14 days** apart one of them is another's (planted, an earlier decision's), so the to-do has no
  date rather than a wrong one; so does one date alone more than 60 days before the letter arrived. A letter
  giving no date at all counts from its date once the person enters it.
- **Delivery days.** Deemed delivery (§ 5: the 3rd or 4th day) is added only when every notice counts from
  notification (*Bekanntgabe*) and its period ends first from any start delivery can give; from a portal,
  the day after the earliest download. A notice from formal service or arrival, one naming no start, a
  letter served by *Postzustellungsurkunde*, or notices naming different starts count from the letter's
  date with no delivery days. A notice that writes the rule of deemed delivery out ("gilt … als bekannt gegeben"), or the sentence
  after it that starts the period with the notification, counts from notification although it also speaks of a consent to
  electronic *Zustellung* — never one whose own period runs "nach Zustellung". A sender filed as a company keeps that
  start and only loses the delivery days.
- **The yellow envelope.** A letter that says it is served with a *Postzustellungsurkunde* — a short line of
  its header ("Mit Postzustellungsurkunde", "Zustellung gegen PZU") or "Dieser Bescheid wird Ihnen mit
  Postzustellungsurkunde zugestellt", never another decision's service, a copy or a representative's ("Abschrift",
  "Original mit PZU an Ihren Bevollmächtigten", "nachrichtlich"), a negation ("nicht mit
  Postzustellungsurkunde"), a reference ("PZU-2026-0815") or a tip to send the objection by *Einschreiben mit
  Rückschein*; every notice counting from notification or service, and none naming an earlier decision unless it
  names this letter too or a decision on a remedy ("Gegen den Bescheid vom … in Gestalt dieses
  Widerspruchsbescheides …"; a reminder's "Gegen den Bescheid vom 27.10. …" counts from that one) — is served on the day
  the postman wrote on the envelope: handed over, put in the letterbox (§ 180 ZPO) or, deposited at the post
  office, the day the notice of the deposit was left (§ 181 ZPO), never the day it was picked up; § 3 VwZG
  applies §§ 177–182 ZPO, and a decision served so is notified then (§ 41 Abs. 5 VwVfG). Every to-do counted
  from its arrival cites `pzu` — also when the letter's own notice is set beside the reading's date — so the
  app asks "When was it delivered?" for the date on the yellow envelope ("not the day you picked it up or
  opened it"), with nothing filled in. Once entered, that date starts the to-do (and the notice set beside a
  reading's date) when it is after the letter's own date and within 14 days of it; a later one is no envelope date
  of this letter's (a pickup weeks later, a planted service line on a plain letter): the letter's date is kept and
  the receipt and the toast say so. When such a letter states the day it was served itself ("zugestellt am …" on a copy
  of the envelope), at most 7 days after its date, a to-do code files starts there and the app asks for no date; an
  earlier date entered counts before it. No deemed delivery days are added to a reading of such a letter. A pickup or
  opening day typed instead of the envelope's counts up to 14 days late — so does an arrival saved before this
  rule on such a letter, once it is planned again (ADR 0015).
- **Kept the safe side.** The start travels in the DateSpec (`anchor_date`). Recomputed, an earlier letter
  date the person enters, or (for a period from service or arrival) an earlier arrival, moves the to-do
  earlier; a later one never moves it later — but the envelope's date of a letter served with a
  *Postzustellungsurkunde*, within 14 days of its own, or the day of service it states (above). The person can set its date directly; confirming it ends
  "Please check". The letter rules for the model's readings (§ 574b BGB counting back from a tenancy's
  end) never apply to it.
- **Without a notice** the to-do is an undated "Read this letter yourself".
- **A reading that dates the objection later.** When the reading has its own objection to-do but its date
  is more than **7 days** after the period the notice gives, or its period is longer than the notice's,
  that period is set beside it as a second date (the "two different dates" rule of § 1: the earlier is
  kept, both are named, `low` and "Please check"), also when recomputed and once confirmed. The notice's
  date is decided on the letter's words alone: the live notices that can be dated, their own sentences'
  periods, the one ending first, counted from the date the first page names as its own (never the
  reading's date or kind), without the letter's kind, and from a confirmed arrival only for a period its
  own words count from service or arrival — or, on a letter served with a *Postzustellungsurkunde*, for one
  from notification too, within 14 days of the letter's date (on any other letter it keeps the letter's date:
  an arrival entered may be a pickup or a day saved later). On every recorded reading the two are 0 to 7 days apart (deemed delivery, a holiday, a
  weekend).

| Letter dated | Notice | Sender's Land | Delivered | Deadline |
|---|---|---|---|---|
| Fri 6 Nov 2026 | one month after notification | unknown (4th day, the app's case; the note names Hessen's 3rd) | Tue 10 Nov | **Thu 10 Dec 2026** (Wed 9 Dec in Hessen and the Saarland) |
| Fri 6 Nov 2026 | one month after notification | Hessen, or a sign of Hessen or the Saarland on the letter (3rd day) | Mon 9 Nov | **Wed 9 Dec 2026** |
| Fri 6 Nov 2026 | one month after notification | Hamburg (4th day) | Tue 10 Nov | **Thu 10 Dec 2026** |
| Fri 6 Nov 2026 | one month after formal service or arrival, or no start named | any | counted from the letter's date | Sun 6 Dec → **Mon 7 Dec 2026** |
| Fri 6 Nov 2026 | one month after notification, sender filed as a company | any | counted from the letter's date | Sun 6 Dec → **Mon 7 Dec 2026** |
| Mon 1 Feb 2027 | one month and 30 days after service | any | counted from the letter's date | **Mon 1 Mar 2027** (one month ends first) |
| Fri 6 Nov 2026, *Postzustellungsurkunde* | one month after notification | any | envelope not yet entered: the letter's date | Sun 6 Dec → **Mon 7 Dec 2026** |
| Fri 6 Nov 2026, *Postzustellungsurkunde* | one month after notification | any | envelope Mon 16 Nov | **Wed 16 Dec 2026** |
| Fri 6 Nov 2026, *Postzustellungsurkunde* | one month after notification | any | envelope Sat 21 Nov (more than 14 days on) | the letter's date: **Mon 7 Dec 2026** |

### When the reading leaves out a date the letter sets

A reading can keep the sender and still drop a fixed date the letter sets for the person to pay or send
something by. Code reads the letter's visible text for such dates (`ingest/gaps/dropped_dates.py`, `deadline_items`; no model
call) and files a to-do for each — at most three, the earliest — in slot `check:deadline#<date>-<nature>`
(one per date and kind, so reading the letter again never passes a to-do's status to another date), always `low`
and "Please check", titled "Check this date in the letter" and worded as a cross-check ("The letter names a payment
date on … that Claude's reading didn't list — check whether it applies to you before acting"); its Idea never offers
"Pay":

- **Strict wording only.** A full date with its year after a payment's label ("Zahlbar bis", "Fällig am:",
  "Fälligkeit:", "Zahlungsziel:", "Due date:"), or with a second-person or imperative verb ("Bitte überweisen
  Sie … bis zum …", "zahlen Sie … bis …", "… ist bis zum … zu zahlen", "… ist am … fällig", "Bitte reichen Sie …
  bis zum … ein", "senden Sie … bis … zurück", "… bis spätestens … vorzulegen / einzureichen", "please pay /
  submit / return … by …").
- **Never** in a sentence that names a remedy (the objection has its own check above), a condition ("Falls
  Sie …"), something past or already done ("war fällig", "bereits erhalten"), the sender's own act or a direct
  debit ("Wir buchen … ab", "Lastschrift", money paid out to the person), an appointment ("um 10:00 Uhr"), a
  discount or a preference ("Skonto", "möglichst"), a validity ("gilt bis", "läuft bis"), or an option the
  person may take ("Bei Interesse …", "Um am Bonusprogramm teilzunehmen, …", "Zur Auftragserteilung …", "… jederzeit
  widerrufen", a request right after a question offering one: "Sie möchten Ihren Vertrag nicht verlängern? Dann
  senden Sie …") — never a request with a reason ("Um über Ihren Antrag entscheiden zu können, reichen Sie … ein");
  never a period's end ("für den Zeitraum bis zum 31.12."); never the letter's own date or one before it (a
  reminder's old due day); never a period ("innerhalb von 14 Tagen").
- **Not owed by a label.** A payment's label, "fällig" or "… ist bis zum … zu zahlen" sets none on a letter that
  collects by direct debit (as `ordnung.payments` reads one: done, not offered, not failed, no transfer asked for),
  says its whole amount is paid or is a credit note ("bereits beglichen", "Status: bezahlt", "Bezahlt am … per
  PayPal", "Wir haben Ihre Zahlung erhalten", a heading "Gutschrift"), or pays money out ("Erstattung", "wird auf
  Ihr Konto überwiesen", "wird Ihrem Konto gutgeschrieben", "Wir überweisen den Betrag …") — never when the sentence
  denies it ("bisher nicht erhalten"), and the last two only when nothing is still owed ("Restbetrag",
  "Nachzahlung"); a "Bitte überweisen Sie … bis" still files one. Nor does the full price ("ohne Abzug", "netto")
  beside a reading's payment dated by its discount, nor a payment a reading's warning doubts (its account, payee or
  whether it is owed).
- **Only when the reading has none.** No dated to-do of the reading falls within 3 days of it, none quotes a
  sentence with that date (the reading read it: a date it misread there is the quote check's to flag), and no
  to-do of the reading has it as a second date already (a letter that gives one payment two dates: the
  reading's to-do keeps the earlier and names the later, § 1), nor is it a later occurrence of a recurring to-do
  of the reading (the very day only — a back payment a day off an advance's due day is its own; a recurring payment
  read without a date covers its day of the month once the letter lists two or more rows on it). Reading the letter
  again never files one that a to-do the person acted on covers (edited, paid, snoozed or dismissed, kept from an
  earlier reading; due within 3 days of it), and one the person acted on moves onto the new reading's to-do for
  that day (the very day first, then within 3 days).
- **Never overdue.** A date already past on the day the letter arrived (or was read) gets none.
- **Its date is the letter's own**, never moved to a working day (`shift_rule: none`) — never later than the
  letter says; its quote is the letter's line when its words there set it ("Zahlungsziel: 15.10.2026"), else its
  sentence; a warning says the reading left it out.
- **Not** for an almost blank reading (its own to-do already sends the person to the letter) or one whose
  warnings call the letter a scam (a payment it rightly left out is never brought back).

On every recorded reading (the four benchmark splits at the current and the old prompt, and the demo) it files
no to-do; with the readings' to-dos removed it finds 12 dates on the benchmark letters and each to-do comes
out on the labelled obligation's date (one, on a letter that gives a payment two dates, reads the later; the
two-dates rule of § 1 then keeps the earlier), none on a scam letter. Three more payments stay out because the
reading's own warning asks to check something before paying.
`python -m scripts.deadline_check_ablation --splits dev test holdout holdout2 --out <file>` replays that count
with no model call.

---

## 7. High-stakes letters

Some letters are rare but catastrophic when missed, and several of them never state their most
important deadline. Ordnung files these letters under their own kind **in code** (`rules/routing.py`, a
short written policy per ADR 0007, and ADR 0010 for why code assigns these kinds). Since extraction prompt
version 9 the model names the kind itself (`high_stakes_kind`); code weighs that against the kind it
reads from the rest of the reading (the table below):

- the model names none (every reading recorded before version 9): code's kind, as before;
- code reads a kind: code's, whether the model names the same one or another;
- only the model names one: the model's, unless the reading rules it out — a court order whose sender is
  clearly no court (read as a company, a landlord, a bank … under a name that names no court, or a bailiff
  or a court cashier) or that is a European order for payment; a dismissal or landlord's notice whose
  contract is of another category (a gym, a job ticket; a tenancy for a dismissal, a job for a landlord's
  notice); a rent increase of a kind that needs no consent (the vetoes in its row). The model's
  `operating_costs` is never filed: it makes a statement one on read, with the vetoes in its row.

A veto only takes the model's kind away when the reading says the letter is something else, so a court
named only in English, a court order read without its remedy or a termination the reading doesn't record
is filed under the kind the model names. The kind the person chose on the letter's page wins over both.

| Kind | Code reads it when the reading … | Its dates follow | Deadlines the law adds (filed as to-dos) | Card |
|---|---|---|---|---|
| `court_payment_order` (*Mahnbescheid*) | comes from a court (the sender's name is a kind of court — *Amtsgericht*, also *des Amtsgerichts*, *Zentrales Mahngericht*, *Verfassungsgerichtshof* — or abbreviates one before a place of a word or two, *AG Hagen*, *SG Berlin*, *VG Minden* — a federal court's needs no place, *BGH*, *BSG* —, from a sender read as an authority (or of no particular kind; a club "SG …" or "VG Wort" read so counts as a court, the safe side) — a recipient typed into a template letter, whose kind is unknown, only by the court's full name; never any word ending in "gericht", a company whose name starts like one — *LG Electronics Deutschland GmbH*, *OLG Immobilien* —, a bailiff — *Gerichtsvollzieher bei dem Amtsgericht …* — or a court cashier), asks the person to answer it as the respondent, and names the order (see below) | `zpo_692` (at a labour court `arbgg_46a`) | pay or object within two weeks (one week at a labour court) | get advice now |
| `enforcement_order` (*Vollstreckungsbescheid*) | comes from a court, names a Vollstreckungsbescheid, asks the person to answer it, and is one (see below) | `zpo_339` (at a labour court `arbgg_59`) | object within two weeks (one week at a labour court) | get advice now |
| `dismissal` | reports a termination by the other side about a job — what it ends is decided by the contract it names (an employment contract; any other category but "other", like a job ticket, is neither), then the letter's kind, and only then the sender's (an employer) — or a change of terms about a job that the reading names an *Änderungskündigung* (or § 2 KSchG, an *Änderungsschutzklage*), not negated | `kschg_4`, `sgb3_38`; an Änderungskündigung also `kschg_2` | court action within three weeks; register as job-seeking; an Änderungskündigung also the reservation within three weeks (see below) | get advice now |
| `landlord_notice` | reports a termination by the other side about a tenancy, in the same order (a rent contract, a tenancy letter, a landlord): an employer ending the lease of a company flat gives a landlord's notice, not a dismissal | `bgb_574b` | the objection, when the notice has a notice period (or gives one in the alternative): two months before its stated end — or before the earliest end the law allows (`bgb_573c_landlord`) when the stated end is too early for it or a notice in the alternative names none | tenants' association |
| `rent_increase` | reports a rent increase whose quoted German wording asks for consent (Zustimmung, Vergleichsmiete, Mietspiegel, § 558 BGB), unless the increase's own quote or the title names another kind of increase (graduated, index, prepayments, §§ 557a, 557b, 559, 560 BGB; a modernisation only when the increase's own quote doesn't ask for consent) or a quote says consent isn't needed — what happens *without* consent ("Sollten Sie Ihre Zustimmung nicht erteilen …"), the prepayment in the new total and a Mietspiegel feature ("Bad modernisiert", "nach der Modernisierung des Bades … zuzustimmen") never veto it | `bgb_558b` | decide on the consent | rent cap check |
| `operating_costs` | names an operating-cost statement in its title, or with a tenancy or a billing period (or the model names it one), isn't a reminder (a reminder about an old statement's back-payment quotes the statement without being it) and isn't from a utility or a public body — recognised on read only, because its dates don't depend on it | ordinary 12-month period | — | late-statement check |

Two more letters bring a deadline the law adds without a kind of their own — like an operating-cost statement, they
are recognised on read from the reading (`routing.fixed_term_end`, `routing.probate_heir`), whatever kind the letter
is filed as: **the end of a fixed-term job** (§ 17 TzBfG) and **a probate court's letter to an heir** (§ 1944 BGB),
both below. As for the kinds, a date of the letter's own computed under the same rule stands in for the law's to-do.

**Which court order a court's letter is.** A court writes many letters that name an order: to the
claimant (the other side objected, the order was served, a cost invoice, a request to fix the
application, the application was withdrawn), after an objection (the case is handed on:
*Abgabenachricht*), and during enforcement (a garnishment order, a suspension). A bailiff's letterhead
names the court too ("Gerichtsvollzieher bei dem Amtsgericht Frankfurt am Main"), and his letter quotes
the order he enforces. None of them starts a two-week period for the person. The policy has three
signals and **no list of exceptions** (ADR 0007: an earlier list of "later letter" wordings kept growing
and vetoed genuine orders whose reading said "you have not objected" or "served on you"):

1. **A court.** The sender is a court by name (above).
2. **Respondent.** The letter asks the person to answer the order: its reading states a *Widerspruch* or
   *Einspruch* remedy (from the *Rechtsbehelfsbelehrung*), or gives an objection date. A notice to the
   claimant, a bailiff's demand, an invoice or a garnishment order does neither.
3. **Which order.** The order the title names first (German, or "payment order" / "enforcement order");
   else, when the reading names an order, the remedy the letter states (*Widerspruch* → Mahnbescheid,
   *Einspruch* → Vollstreckungsbescheid, from the remedy or the objection date's own wording). Nothing
   else decides: every Mahnbescheid warns that a Vollstreckungsbescheid can follow (§ 692 Abs. 1 Nr. 4
   ZPO), and later letters quote the order they are about.

*Limitation:* a later letter whose reading nevertheless gives the person an objection date (or a
remedy), and whose title names the order, is filed as that order — the safe side for a two-week
*Notfrist*. The person changes the kind on the letter's page. A court order these signals don't
recognise — a court named only in English, a reading with no remedy and no objection date — is filed
under the kind the model names (above); only a sender that is clearly no court, or a European order for
payment, takes that kind away.

A debt collector threatening a Mahnbescheid is not a court, so its letter stays a payment reminder;
text in the model's own advice (`explanation`, `warnings`) never classifies a letter. A court order
about an invoice takes over its payment like a reminder does, so the invoice isn't shown to pay twice.
A letter the policy misses gets the kind the model names, else keeps the model's ordinary kind; the
person can set the kind on the letter's page ("What kind of letter is this?") whenever it is wrong, and
its dates and to-dos are recomputed at once. A kind
the person chose is kept when the letter is read again; a kind Ordnung chose is not, so a letter filed
before Ordnung knew these kinds gets its high-stakes kind the next time it is read.

**A court's other letters.** Whatever kind a court's letter is filed as — the policy may miss an order
(a reading with no remedy), or it is another court letter (a *Versäumnisurteil*, a hearing) — its dates
never get an authority's 4-day delivery fiction (they run from the letter's date, the earliest plausible
start, or the delivery day the person entered) and are never `high`: each carries a note that a court's
periods usually run from the date on the yellow envelope, and every period that doesn't count from a day
the letter names cites § 180 ZPO (`zpo_180`), so the letter's page asks "When was it delivered?" with no
date filled in — never "When did it arrive?" with today; its receipt counts from "the day it was
delivered", and its warnings ask for the date the postman wrote on the yellow envelope. A court's periods
are counted by §§ 187, 188 BGB through § 222 Abs. 1 ZPO — at a labour court through § 46 Abs. 2 ArbGG —
and their receipts cite them so, never the AO's or the VwVfG's counting rules; a social court (Sozialgericht,
LSG, BSG) counts under its own act, § 64 Abs. 1–3 SGG (`sgg_64`) — the same dates. A court in a place whose
name holds "kasse" (Kassel) is a court; only a cashier ("Gerichtskasse", "Landesjustizkasse") is not. The rules tools the
assistant can call (`compute_deadline`, ADR 0009) treat a sender they name as a court the same way: the
court order's kind from the remedy, the same start, the same question. A court's own period that the letter counts
from its own date ("binnen zwei Wochen ab dem Datum dieses Schreibens", "ab heute") is the exception: a
court may set another start than delivery (§ 221 ZPO), so it counts from the letter's date, the envelope
date entered never moves it later, and it doesn't cite § 180 ZPO. When the letter's date wasn't read, the
envelope date entered is the latest it can be dated, so the period counts from there (never from the day
Ordnung processed the letter), with a warning that the real deadline may be earlier — as for any letter
that counts from "today" without its date. A statute's period (a Mahnbescheid's, an enforcement order's)
always runs from delivery, whatever anchor it was read with.

**Labour courts** (`arbgg_46a`, `arbgg_59`; § 46a Abs. 1, 3, § 59 ArbGG). A labour court's (*Arbeitsgericht*)
Mahnbescheid gives **one week**, not two (§ 46a Abs. 3 ArbGG), and the objection to its enforcement order
is a one-week *Notfrist* (§ 59 S. 1 ArbGG with § 700 Abs. 1 ZPO). A court order whose sender is a labour
court is filed under the same kinds, but its dates, to-dos, card and sending advice use the week: the card
names the labour court's office, where the objection can be made for the record (§ 59 S. 2 ArbGG), and not
online-mahnantrag.de. A period the reading gives as two weeks is cut to the law's week with a note.
Example: delivered Tue 22 Sep 2026 → **Tue 29 Sep 2026**; an enforcement order delivered Sat 26 Sep 2026 →
Sat 3 Oct (German Unity Day) → **Mon 5 Oct 2026** ([§ 46a ArbGG](https://www.gesetze-im-internet.de/arbgg/__46a.html),
[§ 59 ArbGG](https://www.gesetze-im-internet.de/arbgg/__59.html)).

**Which rule a date follows.** A date follows the rule its legal basis or wording cites only if its
nature fits that rule: a registration is a declaration (an appointment "about your Arbeitsuchendmeldung"
or an authority's own fixed date is never re-dated as one, and the wording must say "arbeitsuchend
melden" or cite § 38 SGB III), the consent period takes declarations and objections (the date the higher
rent is owed from is a payment), the § 574b period takes objections only, and a withdrawal wording that
cites another law's withdrawal right (insurance, VVG) keeps its own period. The court rules only take
the dates they are about: the objection or court action, and for a Mahnbescheid paying instead — a
withdrawal takes declarations only (a cancellation "unabhängig von Ihrem Widerrufsrecht" or a payment
"30 Tage nach Ablauf der Widerrufsfrist" keeps its own rule) — a
labour-court hearing "in Sachen Kündigungsschutzklage" or a severance paid "if you don't sue" (§ 1a
KSchG) mentions the court action but doesn't follow it. A dismissal's own court action in three weeks (an
objection of three weeks or 21 days, or one whose wording names the court action — "Klage", "Arbeitsgericht",
§ 4 KSchG) follows § 4 KSchG like a cited one. A deadline the law adds is filed as a to-do
(`origin = "rule"`, one per rule) unless the letter has its own to-do for **the same duty** — one computed
under that rule (routed to it, or a period counted under it), or one whose nature fits the rule and whose
title, date wording or legal basis says what the law asks (register as job-seeking, a court action, the
reservation, the objection; `routing.duty_match`) — matched by what it asks, never by the rest of its sentence,
which may name another duty beside its own ("Einspruch beim Betriebsrat …; die Klagefrist bleibt unberührt").
A to-do whose words name another duty is never the law's: the objection to the works council within a week
(§ 3 KSchG, which doesn't extend the court action), registering as unemployed (*arbeitslos*, § 141 SGB III);
the fixed-term action is the court action ("Entfristungsklage", "Klage"), never a reply the employer asks for
about the fixed term. **One duty, one to-do:** when the letter's own date is the same, it stays as it is; when
it is earlier, it is kept and its receipt names the law's date — if it was counted under the rule, or names
the duty with a date of its own for a deadline a letter may shorten; an earlier period of its own (another
duty's, as the works council's week) or an earlier date for the consent to a rent increase, the reservation,
the fixed-term action or the renunciation (`routing.UNSHORTENED`, whose period a letter can't shorten) has the
law's to-do filed next to it. When the letter names no date for it or a later one, its to-do — the one counted
under the rule first — takes the law's date, with the letter's wording, the higher priority of the two and a
receipt that names the letter's own date ("we show the earlier"). A to-do the person changed, finished or
dismissed keeps its date, and the law's is filed next to it when it is later or missing; there it stays, also when
a new arrival day puts its date after that one's. The law's to-do has no quote to check, so it never makes a
letter "Please check". Rule to-dos are filed when the letter is read and when the person chooses its
kind; a changed region, postal buffer or arrival day only recomputes the ones that are left, so one the
person deleted stays deleted. One the person edited or confirmed keeps their text, note, priority and status and
follows the law's date then, unless they set or removed the date themselves; reading the letter again leaves it alone. With no to-do of the law's own left, the letter's
to-do that showed the law's date goes on following it then, also when the person snoozed, confirmed or edited it; a date set by hand never moves. Court deadlines — and every date on a court order, fixed or relative — are
**never `high`** confidence: each carries a "get advice" note, and without the envelope date also the
"when was it delivered?" question (`low`).

**Court payment order** (`zpo_692`, § 692 Abs. 1 Nr. 3, § 694 ZPO). Two weeks from delivery
(*Zustellung*): the date the postman wrote on the yellow envelope — also a Saturday, if that is when
it was put in the letterbox (§ 180 ZPO, `zpo_180`). No 4-day rule. Counted by §§ 187, 188 BGB and
moved off weekends and holidays at the court's seat (§ 222 ZPO, `zpo_222`). Without the envelope date
the order's own date is used (it can only be earlier); once the person enters it, it is the start even
when the reading counted the period from the order's date. A late objection still counts until the
enforcement order is issued (§ 694 Abs. 1 ZPO) — shown as a warning, never relied on.

| Delivered | Court | Deadline | Source |
|---|---|---|---|
| Thu 24 Sep 2026 (envelope) | AG Hagen (NW) | Thu 8 Oct 2026 | § 692 ZPO; [mahngerichte.de](https://www.mahngerichte.de/verfahrensueberblick/verfahrensablauf/widerspruch/) |
| Sat 19 Dec 2026 (letterbox) | AG Hagen | Sat 2 Jan → Mon 4 Jan 2027 | § 180, § 222 Abs. 2 ZPO |
| unknown; order dated Mon 21 Sep 2026 | AG Hagen | Mon 5 Oct 2026, `low`, "enter the envelope date" | SPEC § 21 |

**Enforcement order** (`zpo_339`, § 700 Abs. 1, § 339 Abs. 1 ZPO). Like a default judgment: it can
be enforced at once, and the objection (*Einspruch*) must reach the court within two weeks of delivery.
This *Notfrist* can't be extended. Example: delivered Sat 19 Sep 2026 in Berlin → Sat 3 Oct is German
Unity Day → **Mon 5 Oct 2026** ([Hessen courts](https://ordentliche-gerichtsbarkeit.hessen.de/themen-der-ordentlichen-gerichtsbarkeit/mahnverfahren/einspruch-gegen-einen-vollstreckungsbescheid)).

**Objecting for the record** (`zpo_129a`, § 129a Abs. 1, 3 ZPO). Any Amtsgericht's *Rechtsantragstelle*
can take down an objection to either order, but at a court other than the issuing one it only takes
effect when the record reaches the issuing court (§ 129a Abs. 3 S. 2 ZPO). The card, the sending
advice and the help link therefore recommend the issuing court's desk or a letter, and say to go to
another court early — by the send-by date, as for a letter.

**When the usual time to post has passed.** A letter that must *arrive* by its deadline is posted by the
send-by date (the postal buffer before it). Once that day has passed, the sending advice never says "post a
letter by" the last day — for a Notfrist a letter posted then arrives late (§§ 700 Abs. 1, 339 ZPO): it says a
letter posted today may arrive too late, ranks the allowed ways that reach the recipient the same day first
(fax of the signed letter, online, e-mail where text form is enough, in person) and recommends the first; the
letter page shows "Must arrive by", and the Today, inbox and timeline rows of the to-do say "Must arrive by"
its due date instead of "Send by" today.

**Dismissal: court action** (`kschg_4`, § 4 S. 1, § 7 KSchG). Three weeks from *receiving* the written
dismissal; afterwards the dismissal counts as valid. The end moves off weekends and holidays (§ 193 BGB).
The letter never states this deadline, so a dismissal always brings it as a to-do, with the "get
advice" card (union, employment lawyer, the labour court's *Rechtsantragstelle*). Ordnung never drafts
a court action. **From any employer** — a city, a university or a Land too: a dismissal is a declaration
under private law that takes effect when it arrives (§ 130 BGB), so an authority's delivery fiction never
applies to it, and the three weeks are counted by §§ 187, 188 BGB alone. It arrives when it is put in the
letterbox or handed over, even when the person is away or opens it later: the letter's page asks for that
day with no date filled in (never today, as for a landlord's notice, a rent increase or a statement) and
says so; until then the three weeks count from the letter's own date, the earliest possible. The action may be filed at the labour
court of the employer's seat or of the place of work (§ 48 Abs. 1a ArbGG), which may be in another Land: a
regional holiday moves the end only when it holds both at the employer's seat and where the person lives
(the place of work's stand-in) — a joint calendar of the two Länder, whose receipt names both and warns when
the end falls on a holiday only one of them has —, and with either Land unknown nationwide holidays only: the
earlier date, with the warning that a Land's holiday may make it later. Examples: received Mon 6 Jan 2025 → Mon 27 Jan 2025; received Fri 11 Dec 2026 (Berlin)
→ Fri 1 Jan → **Mon 4 Jan 2027** ([Arbeitsgericht Hamburg](https://justiz.hamburg.de/gerichte/arbeitsgericht-hamburg/informationen-merkblaetter-und-klagevordrucke-641146)).

**Registering as job-seeking** (`sgb3_38`, § 38 Abs. 1 SGB III). At the latest three months before the
job ends; when less than three months are left, within three days of learning the end date. "Three
months before" counts back from the last day (ends 30 Sep → by 30 Jun; ends 31 Dec → by 30 Sep; some
guides say 1 Oct — the earlier day is used; on that reading, someone who learns the end on 1 Oct still
had three months, so the deadline is that very day, earlier than three days later). The three days are not moved off a weekend: § 26 Abs. 3
SGB X may extend them, but registering online works on any day (the Agentur's phone line is open on
working days only), so Ordnung keeps the earlier date and says so. Without a known end date the three-day
rule is used (the earlier of the two). A dismissal without notice period (*fristlos*, also *außerordentlich*
with an ordinary notice given in the alternative) ends the job when it arrives: the three days count from
then, and an end the letter gives for the notice in the alternative is only noted (§ 38 Abs. 1 S. 2, 3 SGB III:
the duty holds even when the dismissal is challenged).
No postal buffer: it counts the day you register. A date the letter names that is earlier than the law's
is used; a later one is noted in the receipt next to the law's (earlier) date, which is kept, and the
date is no longer `high` — the end it counts from may be misread (the same holds for the objection to a
landlord's notice). The end of the job is the termination's effective
date as read — or, when the reading leaves the termination out, the end the dismissal's own sentence writes
(see the table of failure modes, `routing.stated_end`), so the registration of a job ending Thu 31 Dec 2026 is
due Wed 30 Sep 2026, never three days after the letter arrived ([Bundesagentur für Arbeit](https://www.arbeitsagentur.de/arbeitslos-arbeit-finden/arbeitslosengeld/ihre-schritte-wenn-sie-arbeitslos-werden/wie-sie-sich-arbeitsuchend-melden)).

| Learned | Job ends | Register by |
|---|---|---|
| Sat 2 May 2026 | Wed 30 Sep 2026 | Tue 30 Jun 2026 |
| Fri 25 Sep 2026 (dismissal) | Thu 31 Dec 2026 | Wed 30 Sep 2026 |
| Fri 25 Sep 2026 | Sat 31 Oct 2026 | Mon 28 Sep 2026 (three days) |
| Thu 1 Oct 2026 | Mon 30 Nov 2026 | Sun 4 Oct 2026 (kept; may run to Mon 5 Oct) |
| Thu 1 Oct 2026 | Thu 31 Dec 2026 | Thu 1 Oct 2026 (the day learned: the other reading of "three months before") |

Registering late can cost one week of unemployment benefit (*Sperrzeit*, § 159 Abs. 1 S. 2 Nr. 9, Abs. 6
SGB III; not with an important reason). Working students (*Werkstudenten*, § 27 Abs. 4 S. 1 Nr. 2 SGB III)
and mini-jobbers (§ 27 Abs. 2 SGB III) are usually not insured against unemployment, so they have no
benefit to lose; the to-do says so rather than guessing who is insured. It doesn't replace **registering as unemployed** (`sgb3_141`,
§ 141 Abs. 1, § 137 Abs. 1 SGB III): online or in person, at the latest on the first day without work (up
to three months before is allowed) — unemployment benefit is only paid from then. The dismissal card
says so next to the job-seeking to-do ([Bundesagentur für Arbeit](https://www.arbeitsagentur.de/arbeitslos-arbeit-finden/arbeitslosengeld/ihre-schritte-wenn-sie-arbeitslos-werden/wie-sie-sich-arbeitsuchend-melden):
"Die Arbeitsuchendmeldung ersetzt nicht die Arbeitslosmeldung"). **Apprentices** don't have to register when a company apprenticeship ends (§ 38 Abs. 1 S. 4
SGB III), and where their chamber has set up a conciliation board (*Schlichtungsausschuss*, § 111 Abs. 2
ArbGG) it must hear a dispute before the labour court. Ordnung can't tell an apprenticeship from a job,
so the to-do and the card say so instead of dropping the registration.

**Änderungskündigung** (`kschg_2`, `kschg_4`; § 2, § 4 S. 2, § 7 KSchG). A dismissal that offers to keep the
person on under changed terms ("Änderungskündigung", "Änderung der Arbeitsbedingungen", "neue Arbeitsbedingungen
ab …", "Fortsetzung zu geänderten Bedingungen", "Annahme unter Vorbehalt", "change of terms" — in a sentence of the
reading that isn't negated: a plain dismissal often says "Eine Weiterbeschäftigung zu geänderten Bedingungen ist
nicht möglich") gives two things to do. The employee may accept the new terms **under reservation** that the change
is socially justified, and keeps the job while the court checks it: the reservation must reach the employer within
the notice period, at the latest within three weeks after the dismissal arrived (§ 2 S. 2 KSchG) — so the end of a
notice period that comes first (the end the letter announces, checked like any end a date counts from), and for a
dismissal without notice period, which has none to run, without undue delay (*unverzüglich*, as the courts read
§ 2 KSchG): the day it arrived is shown, the earliest, as "please check". When the reading gives no end of the
notice period ("fristgerecht zum nächstmöglichen Zeitpunkt"), the three weeks are shown as "please check" (`medium`):
a shorter notice period, a collective agreement's, would end the reservation's time first. It is a declaration,
counted by §§ 187, 188 BGB and moved off a weekend or holiday at the employer's seat (§ 193 BGB). An employer can't
shorten the three weeks: a date of its own that is earlier is noted, the law's shown; a later one is "please check",
the law's kept. A date of the letter's own is routed here by § 2 KSchG, or in a dismissal by the reservation's own
words — accepting under reservation ("Annahme unter Vorbehalt", "unter dem Vorbehalt annehmen") or a "Vorbehalt"
said with the change ("… sozial gerechtfertigt", "Änderung der Arbeitsbedingungen"); never another reservation a
dismissal names ("Die Auszahlung der Abfindung steht unter dem Vorbehalt, dass …"). Routed by its words alone (no
statute), an earlier date of the letter's replaced by the law's is "please check": it may be for another step.
The **court action against the change** (*Änderungsschutzklage*, § 4 S. 2 KSchG) has the same three weeks as any
dismissal's (`kschg_4`); without it the change counts as justified and a reservation lapses (§ 7 KSchG). A letter
the reading records as a change of terms rather than a termination is filed as a dismissal when the reading names
it an Änderungskündigung (or its statute or court action); its end is the day before the change's effective date —
the first day of the new terms ("Ab dem 01.02.2027 gelten neue Arbeitsbedingungen": the old ones end Sun 31 Jan
2027) — unless the letter writes that date as the end ("zum 31.01.2027", "mit Ablauf des …"; `routing.change_end`),
and that end counts as written where the effective date is. Example:
handed over Thu 19 Nov 2026, ends 31 Jan 2027 → reservation and court action by **Thu 10 Dec 2026**
([§ 2 KSchG](https://www.gesetze-im-internet.de/kschg/__2.html)).

**The end of a fixed-term job** (`tzbfg_17`, § 17 S. 1 TzBfG; § 7 KSchG). A court action claiming that a fixed term
is invalid (*Entfristungsklage*) must reach the labour court within **three weeks after the agreed end** of the
contract; it may be filed before. Code recognises the letter from the reading: it is about a job (its kind, its
sender's or its contract's), a sentence names its fixed term ending ("Ihr befristeter Arbeitsvertrag endet am …",
"Befristung", "Nichtverlängerung", "wird nicht verlängert", "läuft … aus", "fixed-term", "will not be renewed")
together with the contract — never its probation —, and no sentence that isn't negated says the job goes on
(extended, made permanent, taken on) or gives notice (a fixed-term job ended by notice is a dismissal: its court
action runs from the notice's arrival, § 4 KSchG). The end is the change's (its effective date when the letter writes
it as the end — "endet am", "mit Ablauf des", "läuft am … aus" —, else the day before: "Ab dem 01.04.2027 besteht kein
Arbeitsverhältnis mehr" ends it on Wed 31 Mar 2027) or the contract's end date — the earlier when both are read; an
end is written in the letter when it, or the day after it, is. Counted and moved as § 4 KSchG's three weeks (§§ 187, 188, 193 BGB; a holiday
counts only where it holds both at the employer's seat and where the person lives, § 48 Abs. 1a ArbGG). A court
action: never `high`; an end the letter doesn't write is `low` and "Please check" (`termination_end`). Example: ends
Wed 31 Mar 2027 → **Wed 21 Apr 2027** ([§ 17 TzBfG](https://www.gesetze-im-internet.de/tzbfg/__17.html)).

**Rent increase request** (`bgb_558b`, § 558b Abs. 1, 2 BGB). The tenant may decide until the end of
the second calendar month after the month the request arrived (arrived 15 January → until 31 March); only
with consent is the higher rent owed, from the start of the third month. So a payment to-do the model
reads from the request (the new total, often recurring) says in its receipt that the higher rent is only
owed once the tenant agrees, that paying it can count as agreeing, and to decide first if they haven't
agreed yet (citing `bgb_558b`; the receipt keeps it, so it says what holds either way), and the verdict
doesn't lead with "Pay" for it ("Decide before you pay"). Its first payment is never due before the law
allows it: the start of the third month after the request arrived (`bgb_558b`); a later start the letter names
is kept, an earlier one is noted next to the law's date. The assistant's money summary lists such a payment
apart ("decide before paying", never in the totals), and an answer citing it carries the same note, written by
code (ADR 0008). Once the person closed the consent decision's
to-do — done or dismissed only says they decided, not which way — it still doesn't: "Only if you agreed to
the increase: the higher rent is due from this date. If you didn't, keep paying your current rent". The
letter is then handled (the recurring new rent never carries its deadline). Consent is a declaration within a period, so a last day on a weekend or
holiday moves to the next working day (§ 193 BGB). A date the landlord names is shown next to the
law's: an earlier one can't shorten the period, a later one is noted and the law's (earlier) date is
kept. The card checks the **rent cap** (`bgb_558_3`, § 558 Abs. 3 BGB) from
the old and new amounts the model read: more than 20 % within three years is not allowed, more than
15 % not in the many cities with the lower cap. The caps are limits in euros, so the amounts are compared
exactly, in cents (800 → 920.30 € is 15.04 %: above 15 %); the percentage is only rounded for display
(two decimals near a cap), and a card above a cap names the highest rent it allows. The cap counts from the rent three years ago and
without operating costs, so a result within the cap is only "as far as these amounts show".

| Request arrived | Decide by | Higher rent from | Source |
|---|---|---|---|
| Thu 15 Jan 2026 | Tue 31 Mar 2026 | Wed 1 Apr 2026 | [Mieterverein zu Hamburg](https://mieterschutz-hamburg.de/rat-und-tipps/mieterhoehung) |
| Fri 15 May 2026 | Fri 31 Jul 2026 | Sat 1 Aug 2026 | [mietrecht.org](https://www.mietrecht.org/mieterhoehung/frist-zustimmung-mieterhoehung/) |
| Fri 29 Aug 2025, landlord in NI | Fri 31 Oct (Reformation Day) → Mon 3 Nov 2025 | Sat 1 Nov 2025 | § 193 BGB |

**Objecting to the landlord's notice** (`bgb_574b`, §§ 574, 574b BGB). If moving out would be a
hardship, the tenant can object and ask to stay; the objection must reach the landlord **at the latest
two months before the tenancy ends**, counted backwards, never moved to a later day (a safe date on the
working day before). Since the *Bürokratieentlastungsgesetz IV* (1 Jan 2025) text form is enough; a
signed letter by Einwurf-Einschreiben, or handed over with a witness, is easier to prove. If the landlord didn't point out the
right to object, its form and its deadline in time (§ 568 Abs. 2 BGB), it can still be raised at the
first hearing of an eviction suit (§ 574b Abs. 2 S. 2) — the card says so, and so does the receipt once
the date has passed; the date shown is never moved for it. A notice without notice period gets no
objection to-do: the hardship objection doesn't apply to it (§ 574 Abs. 1 S. 2 BGB); the card says so,
the composer refuses the objection letter with the same words, and both point to advice and, for rent
arrears, to paying them in time (§ 569 Abs. 3 Nr. 2 BGB). The objection is excluded **whenever the landlord
had grounds** for a notice without notice period — also against an ordinary notice given in the
alternative for the same reasons, and a payment within the grace period doesn't revive it (BGH,
01.07.2020, [VIII ZR 323/18](https://dejure.org/dienste/vernetzung/rechtsprechung?Gericht=BGH&Datum=01.07.2020&Aktenzeichen=VIII+ZR+323/18)).
Ordnung still keeps the to-do and the letter for a notice given in the alternative (the grounds may not
have existed — the safe side), and the card, the ordinary card's step and the objection letter's note say
when it is excluded: "Object in time anyway if you think those grounds didn't exist, and get advice at
once." A notice counts as one only when **its own
quote or the title** says so (*fristlos*, "ohne Einhaltung einer Kündigungsfrist") — never the model's summary
or another quote, which may mention a *fristlose Kündigung* the landlord only reserves. A statute alone (§ 543
or § 569 BGB; § 626 BGB for a job) makes it only *probably* one: a citation is named in a reservation, a threat
or a refusal as often as in the notice itself, and any reservation in its sentence ("Eine fristlose Kündigung
nach § 543 BGB behalten wir uns vor") makes it none. A refusal is no notice either: "von einer fristlosen
Kündigung sehen wir ab", "verzichten wir", "wir wären … berechtigt". A notice only called *außerordentlich* ("außerordentliche Kündigung", "kündigen … außerordentlich";
never the adverb of something else, "wegen Ihres außerordentlich störenden Verhaltens") is only *probably*
one: a special termination with the statutory period is called extraordinary too (§ 573d BGB), so its
objection to-do and letter are kept and its card says "This may be a notice without notice period". The
notice itself must not be called ordinary (*ordentlich*, *fristgerecht*, *fristgemäß* before any notice given
in the alternative), and the wording must not be negated — before it ("keine fristlose Kündigung") or at the
end of its clause ("eine fristlose Kündigung ist damit nicht verbunden", "… sprechen wir nicht aus") —,
only reserved (a reservation of the notice itself: "eine fristlose Kündigung behalten wir uns vor", "…
vor, fristlos zu kündigen" — not "wir kündigen fristlos und behalten uns weitere Ansprüche vor") or given
"mit der gesetzlichen Frist" or "mit gesetzlicher (Kündigungs-)Frist" (as § 573d BGB is headed; in the
title also "with statutory notice", "statutory period") — a special termination (§ 573d, § 575a BGB, § 57a
ZVG, § 111 InsO, § 564 BGB) which the objection applies to (§ 574 Abs. 1 BGB, § 575a Abs. 2 BGB), even
without an end date ("zum nächstmöglichen Zeitpunkt"). The statutory period counts only when it is said of
the notice itself: not denied in its sentence ("Termination without statutory notice"), and not after
*hilfsweise* (or *vorsorglich/zugleich … ordentlich*, "gilt sie als ordentliche Kündigung", "in eine
ordentliche Kündigung umgedeutet", "alternatively") — the usual arrears notice "fristlos wegen
Zahlungsverzugs, hilfsweise ordentlich unter Einhaltung der gesetzlichen Kündigungsfrist" stays a notice
without notice period — and
the tenancy ends within two months of the letter (or no end is stated). When unsure it is an ordinary
notice: the to-do stays, and the card says the objection doesn't apply to a notice without notice period. A notice without
notice period that also gives notice with one in the alternative (*hilfsweise fristgemäß*, in its own
quote or the title — never the model's summary) keeps the to-do and the letter: the objection applies to
that notice. Whether a to-do carries the notice is read from the to-dos themselves: one computed under
§ 574b BGB — the law's, or the letter's own objection date, even when the reading missed the end. When
none does — a notice without notice period, or one whose end wasn't read — its card is urgent and comes
first, and the verdict says "get advice now", never "nothing to do". **A notice too short for its period**
— an ordinary notice ending less than two months after its date, so the objection date counted from that
end had passed when it was written, or ending before the earliest end a notice that arrived when it did can
have (dated 25 Aug "zum 31.10.", arriving after the third working day of August: 30 Nov at the earliest) —
usually ends the tenancy at the next permissible date instead. Its
objection to-do (`bgb_573c_landlord`; `low` until the arrival day is entered) counts back two months from the
**earliest end a landlord's ordinary notice can have** (§ 573c Abs. 1 S. 1 BGB): the end of the month after
next when the notice arrived by the third working day of a month (*Werktag*: Saturday counts, BGH VIII ZR
206/04), else a month later. Each doubt makes that end earlier: a Saturday third day runs on to the next
working day (§ 193 BGB, as some courts hold), and without the tenant's Land a holiday of any Land is no
working day; after five and eight years of tenancy the period is longer (S. 2), which only makes the end
later. The card is urgent and says both readings: if the stated end is right, the objection date had passed
before the letter was written, so the objection can still be raised at the first hearing of an eviction suit
(§ 574b Abs. 2 S. 2 BGB); if the notice is too short, the objection is due two months before the next
permissible end and may still be open. For a notice that is short only for its period, the card says that the
date counted from the stated end may have passed while the one from the next permissible end is still open.
A notice given in the alternative (*hilfsweise fristgemäß*) that names
no end of its own (none read, or the immediate one) gets the same to-do, and its card says which end it
counts from — never the immediate one. So does **any other notice whose end wasn't read** ("fristgerecht zum
nächstmöglichen Termin", or an end the reading missed): the real end can only be later than the earliest
one, which only makes the objection's date later.

| Notice arrived | Earliest end | Objection by | Source |
|---|---|---|---|
| Tue 4 Aug 2026 (Sat 1 Aug counts: 1, 3, 4 Aug) | Sat 31 Oct 2026 | Mon 31 Aug 2026 | § 573c Abs. 1 BGB; BGH VIII ZR 206/04 |
| Tue 6 Oct 2026 (Sat 3 Oct is a holiday: 1, 2, 5 Oct) | Sun 31 Jan 2027 | Mon 30 Nov 2026 | § 573c Abs. 1 BGB |
| Mon 5 Apr 2027 (the third, Sat 3 Apr, runs on to Monday) | Wed 30 Jun 2027 | Fri 30 Apr 2027 | § 193 BGB |

Once the person has closed every to-do that carries a high-stakes letter's legal deadline
(done or dismissed: objected, went to court, registered) — the law's to-dos and those whose receipt cites
a rule of the letter's card, never another to-do of the letter nor a recurring one (it moves on when
done) — its card is no longer urgent and says so (`advice.handled`: "You've closed the to-dos that carry
this letter's deadline"), stops asking for the delivery day and offers no letter to draft, and the verdict
says the letter is filed. A landlord's notice that no to-do carries (above) is not filed by its to-dos:
paying the arrears a notice without notice period demands doesn't deal with it. Its card is `closable`
instead: "I've dealt with this" (had advice, moved out, settled) files it — stored as the letter's tag
`dealt-with`, undone with "Not dealt with yet"; nothing is closed for the person (ADR 0006). Paying the
arrears in time — all rent due by then and the compensation for use after the notice (§ 546a Abs. 1 BGB),
or a public body such as the Jobcenter or Sozialamt undertaking to pay it — undoes only the notice without
notice period, not if that already happened within two years (§ 569 Abs. 3 Nr. 2 BGB), and under current
law never a notice with a notice period given as well (BGH, 19.09.2018, VIII ZR 231/17 and VIII ZR 261/17)
— the card, the ordinary card's step and the composer's refusal say so. The pending *Mietrecht II* bill
would change that last part ([Pending changes](#pending-changes)). **Only
for a home**: a garage, parking space or business premises let on its own follows § 578 BGB, without the
hardship objection; the to-do, the card and the catalog say so, as Ordnung can't tell them from the
letter. **Not for every tenancy** (`bgb_549`, § 549
Abs. 2, 3 BGB): a flat let only for temporary use and a furnished room in the flat the landlord lives
in have no hardship objection (§§ 574–575) and no consent procedure for rent increases (§§ 557–561);
a student hall has no consent procedure either. Ordnung can't tell these from the letter, so the to-do,
the cards and the catalog say so and point to a tenants' association. Examples: ends Sun 31 Oct 2027 → by Tue 31 Aug 2027; ends Fri 30 Apr 2027 → by **Sun 28 Feb
2027**, safe date Fri 26 Feb ([Deutscher Mieterbund](https://mieterbund.de/app/uploads/2025/02/4-Siegmund-Vortrag-Kuendigungswiderspruch-und-Fortsetzung.pdf)).

**Operating-cost statement** (`bgb_556_3`, § 556 Abs. 3, 4 BGB). The statement must reach the tenant by
the end of the twelfth month after the billing period; after that a back-payment is no longer owed
unless the landlord was not responsible for the delay (a credit stays the tenant's). The tenant's
objections are due twelve months after it arrived (§ 556 Abs. 3 S. 5 BGB; later ones are excluded unless the
delay wasn't the tenant's fault, S. 6), and the tenant may inspect the receipts. Ordnung files that deadline as
a to-do the law adds (`bgb_556_3`, "Check the operating-cost statement (objections)") on every letter it
recognises as a statement (one the letter only announces — "erhalten Sie spätestens Ende 2028", a meter read for it
— is none: the twelve months start with the statement; a sentence that asks for money or names a sum of it is about one
that came): twelve months from the delivery day the letter states, else from its date (`low`,
until the person enters the arrival day), and from the statement's own date when a later letter about it
dates it with its year (the arrival rule below). A to-do of the letter's own that names § 556 Abs. 3 BGB or
the objections stands in for it. The card's check is written so that it never wrongly says
"you don't owe it":

* **The billing period** is read from the letter's text (and the reading's title): every date range in it
  that ended before the statement arrived — in figures ("01.07.2024 – 30.06.2025"), in words ("vom 1. Januar
  2025 bis 31. Dezember 2025"), as ISO dates or months ("Januar bis Dezember 2025", "01/2025 – 12/2025") —
  and every billing year ("Abrechnungsjahr 2024", "Abrechnungszeitraum 2023/2024",
  "Betriebskostenabrechnung für das Jahr 2025", "Operating-cost statement 2025"), taken to end on
  31 December of its last year. The **latest** end wins, because a later end only makes the deadline later;
  a billing year gives way only to a range that says which months it covers — one the letter calls its
  billing period that ends in the year or later, or a split year's own months ("2023/2024": 01.07.2023 –
  30.06.2024) — never to another range that ends earlier in it (a cost item's service period: the later end
  is the landlord's reading). A bare "Zeitraum" is a cost item's service period ("Gebäudeversicherung,
  Zeitraum: 01.04.2024 – 31.03.2025"), never the billing period's label — only right after the statement's
  own name ("Heizkostenabrechnung\nZeitraum: …"), and even then it never makes a named billing year end
  earlier. The tenant's own time in the flat ("Nutzungszeitraum", "Mietdauer … (Auszug)", "Mietende" on the
  next line) is never the billing period, even when the letter labels it so: a tenant who moved out mid-year
  gets the landlord's period all the same, so such a range decides at most "probably". A range with the
  tenant's own range written beside it ("Abrechnungszeitraum 01.01.–31.12.2025 · Ihr Nutzungszeitraum
  01.10.–31.12.2025", as most statements do) is not the tenant's: the marker labels its own dates. A date
  near the ends of the calendar (a misread year such as 9999) claims nothing. The previous year's comparison (next to "Vorjahr", "Vergleich"; a heating statement must show
  it, § 6a Abs. 3 S. 1 Nr. 5 HeizkostenV) never decides: when it is the latest range found, the
  statement's own period was missed and nothing is claimed.
* The later reading of "end of the twelfth month" is used, and the deadline moves off weekends and
  holidays in the landlord's favour (with *any* Land's holiday when the tenant's is unknown).
* A statement is called late only when it certainly arrived after the deadline — its own date after the
  deadline, or a confirmed arrival day after it — **and** the range is one the letter calls its billing
  period ("Abrechnungszeitraum", "Abrechnung für den Zeitraum vom …", "Abrechnungsjahr 2023/2024 (…)"). From any
  other range or a billing year alone it is at most "probably too late — check the billing period".
* "On time" is only said without "probably" when the weekend/holiday shift (whose use here is disputed)
  and an unknown Land didn't decide it.
* **The arrival** is the day the person entered, else the letter's own date — unless the text dates *the
  statement whose billing period it names* (the period the card checks) before the letter's date, after
  that period ended:
  * with that period's year ("aus unserer Betriebskostenabrechnung 2023 vom 15.11.2024"), the letter is a
    later one about it (a reminder, a reply to objections, a correction), and the statement's own date
    counts, never confirmed;
  * with no year ("zu Ihren Einwendungen gegen unsere Abrechnung vom 15.11.2024", "Anlage:
    Heizkostenabrechnung der Techem vom 20.03.2025") it is ambiguous: a later letter about that statement
    (which often repeats the billing period, "Abrechnungszeitraum 01.01.2023 bis 31.12.2023") or the
    statement itself dating something it encloses. The day this letter arrived counts, but the statement
    is **never called late when that earlier date would make it on time**: the card says both readings
    ("Too late only if this letter is the statement itself") without urgency, and the back-payment gets no
    warning. When both readings say late, it is late;
  * another year's statement ("das Guthaben aus der Abrechnung 2023 vom 10.11.2024" in the 2024 statement)
    never counts.
  Missed: an enclosure dated with the statement's own year ("Heizkostenabrechnung 2024 der Techem vom …")
  counts as the statement's date, so a late statement reads as "probably on time" — the landlord's side,
  which the policy allows. A reminder (read as `dunning`) is never recognised as a statement at all.
* When the card says "too late" or "probably too late", the letter's back-payment to-dos carry the same
  warning in their receipt ("may not be owed … check before you pay", citing `bgb_556_3`), the card is
  urgent and comes first, and the verdict no longer leads with "Pay". Only money the person pays once:
  never a credit (it stays the tenant's) nor the new monthly prepayment (it is owed). Nothing is dismissed:
  the landlord may not be responsible for the delay (ADR 0006).

| Billing period ends | Statement arrived | Deadline | Result | Source |
|---|---|---|---|---|
| Tue 31 Dec 2024 | Fri 2 Jan 2026 (confirmed) | Wed 31 Dec 2025 | too late: back-payment probably not owed | [Verbraucherzentrale Brandenburg](https://www.verbraucherzentrale-brandenburg.de/pressemeldungen/energie/verspaetete-betriebskostenabrechnung-91939) |
| Wed 31 Dec 2025 | dated Tue 15 Dec 2026 | Thu 31 Dec 2026 | "probably on time — tell us when it arrived" | § 556 Abs. 3 BGB |
| Thu 31 Oct 2024 | Mon 3 Nov 2025, Land unknown | Fri 31 Oct → Mon 3 Nov 2025 | probably on time (only by the shift) | § 193 BGB |
| Sun 30 Jun 2024 ("Abrechnungsjahr 2023/2024 (01.07.2023 bis 30.06.2024)") | Mon 10 Mar 2025 (confirmed) | Mon 30 Jun 2025 | on time | § 556 Abs. 3 S. 2 BGB |
| "Abrechnungszeitraum 2024" (previous year 01.01.–31.12.2023 also named) | Mon 10 Feb 2025 (confirmed) | Wed 31 Dec 2025 | probably on time | § 556 Abs. 3 S. 2 BGB |
| Wed 31 Dec 2025 ("für den Zeitraum vom 1. Januar 2025 bis 31. Dezember 2025", previous year in figures next to it) | Thu 10 Sep 2026 (confirmed) | Thu 31 Dec 2026 | on time | § 556 Abs. 3 S. 2 BGB; § 6a HeizkostenV |

**Renouncing an inheritance** (`bgb_1944`, § 1944 Abs. 1–3 BGB; §§ 1943, 1945 BGB). An heir can renounce (*Ausschlagung*) within **six
weeks** of learning of the inheritance and the reason they are called (Abs. 2 S. 1) — for a will or a contract of
inheritance not before the probate court has announced it (S. 2), so in practice from the arrival of its letter —,
**six months** when the
deceased's last residence was only abroad or the heir was abroad when the period began (Abs. 3). After it the heir
has accepted, debts included (§ 1943 BGB). The renunciation is declared at the probate court for the record or in
a declaration a notary certifies (§ 1945 BGB) and must reach the court in time. A letter brings the to-do when its
sender is a court that is a probate court by its name or the reading's words (*Nachlassgericht*, *Nachlasssache*)
and the reading names an inheritance (an heir, a will opened — "Eröffnung einer Verfügung von Todes wegen",
*Testamentseröffnung* —, the order of succession, the *Ausschlagung*); a probate court's letter that only asks
about an inheritance gets it too — offering the deadline when it isn't needed is the safe side. It counts from the
delivery day the letter states, else from the letter's date (`low`, asking for the arrival day), by §§ 187, 188 BGB,
moved off a weekend or holiday at the court's seat (§ 193 BGB) — a court's letter, so never `high`. Only an heir the
reading shows to be one under a will or contract of inheritance the court announces (`routing.heir_by_will`:
"Testamentseröffnung", "Verfügung von Todes wegen", "Erbvertrag", in a sentence that isn't negated;
`RuleContext.heir_by_will`) has that start for sure. A statutory heir ("Ein Testament liegt nicht vor; Sie kommen als
gesetzliche Erbin in Betracht") may have learned of the death and that there is no will weeks before the court
writes — then the six weeks began then and the date shown is late: it is `low`, and a note says so and asks
(`letters.LEARNED_EARLIER_NOTE`); the receipt never says the heir learned of it from the letter. A date of the
letter's own is routed here by § 1944 BGB as its legal basis, or by the renunciation's words in a court's letter —
never a bank's or creditor's request for "Ihre Ausschlagungserklärung" by its own date. Six months for
a person who lives abroad (their profile's country); otherwise six weeks with a note when six months apply, and a
period the letter itself gives as six months is noted next to it as "please check" (the six weeks kept). Example:
delivered Fri 20 Nov 2026 → Fri 1 Jan (New Year) → **Mon 4 Jan 2027**
([§ 1944 BGB](https://www.gesetze-im-internet.de/bgb/__1944.html)).

**Withdrawal** (`bgb_355`, `bgb_356_4`, `bgb_356a`; §§ 355, 356, 356a BGB). A contract concluded online,
by phone or at the door can be withdrawn within 14 days; for goods the days start when they arrive.
A last day on a weekend or holiday moves to the next working day at the consumer's home (§ 193 BGB),
and **sending in time is enough** (§ 355 Abs. 1 S. 5 BGB), so the send-by date is the deadline itself.
Since 19 June 2026 contracts made online must offer a withdrawal button (§ 356a BGB); it doesn't exist
for contracts made at the door or by phone, so the sending advice recommends e-mail and lists the
button as one channel. Without proper instructions the 14 days don't start (§ 356 Abs. 3 S. 1 BGB) and
the right ends at the latest "zwölf Monate und 14 Tage" later (§ 356 Abs. 4 S. 1 BGB; for insurance, loans and
other financial services that end may not apply, § 356 Abs. 4 S. 2, § 356b Abs. 2 BGB, § 8 Abs. 4 S. 3 VVG): twelve months
after the regular period would have ended (Art. 10 Abs. 1 Directive 2011/83/EU); the German wording can
also be read as "12 months, then 14 days", which differs by a day or two around month ends — the earlier
date is used. A letter's wording routes here only when it cites §§ 355/356 BGB or names a
*Widerrufsfrist/-recht/-belehrung*, the date is a declaration (the withdrawal itself), the sender is not
an authority or a court (their *Widerruf* is a revocation) and no other law's withdrawal right is cited
(insurance: § 8, § 152 VVG). A period the letter states that isn't 14 days — also in working days
(*14 Werktage*) — is shown next to the law's: a shop may grant more (30 days) and some contracts
have a longer period by law (life insurance: 30 days, § 152 VVG), a shorter one doesn't count against the
consumer. The earlier date is shown while it lasts, then the later one, so a
right that still runs is never called "passed". The same holds for the withdrawal letter when the person
ticks "I was never told about my right to withdraw": whether instructions were proper is a legal
judgement (they are often in the terms or the order e-mail), so while the 14 days run they stay the
send-by date and the twelve months and 14 days are only a note; only once the 14 days have passed does
the longer period become the date, with "get advice if you're unsure".
Consumer loans and purchases on credit can be withdrawn too, also when signed in a shop; since 20 November 2026 most
interest-free pay-later offers as well (§§ 495, 506 BGB; older contracts keep the old law, Art. 229 § 71 EGBGB). Ordnung
counts the 14 days only: the period may start later (§ 356b BGB) or last as long as the shop's own right of return
(§ 358 Abs. 2a BGB).

| Start | Deadline | Source |
|---|---|---|
| Doorstep subscription, Sat 12 Sep 2026 | Sat 26 Sep → Mon 28 Sep 2026 | [Verbraucherzentrale](https://www.verbraucherzentrale.de/wissen/vertraege-reklamation/kundenrechte/fristen-dschungel-der-termine-10387): "am Montag zwei Wochen später" |
| Goods received Wed 16 Dec 2026 | Wed 30 Dec 2026 | § 356 Abs. 2 BGB |
| Goods received 1 Mar 2025, no instructions | 15 Mar 2026 | § 356 Abs. 4 BGB |
| Goods received 16 Feb 2024, no instructions | 1 Mar 2025 (the other reading: 2 Mar) | Art. 10 Directive 2011/83/EU |

**Old claims** (`bgb_195`, §§ 195, 199, 214 BGB). A court order's card says which claims *may* be
time-barred (three years from the end of the year they arose: on 26 Sep 2026, claims from 2022 or
earlier) — never that one *is*: the period can be paused (§ 204 BGB), and only a court decides once
the person raises it.

Every example here is a test (`tests/golden/letter_cases.json`, with the sources quoted; the earliest ends
and the boundary registration in `tests/test_rules_letters.py`) and the rules
have Hypothesis properties (consent periods end on a month end; the objection is the last day two months
still fit; court deadlines end on a working day; no date on a court order, fixed or relative, is ever
`high`; a statement is called late only when it certainly is).

---

## 8. Contracts

`compute_contract(terms, ctx, channel=…)` first derives a **regime** from the contract's category,
the other party's kind and its dates (`regime_for`), then computes:

- `current_term_end` — end of the term running today;
- `cancel_by` — last day the cancellation must **arrive** to reach `earliest_exit` (never moved off
  weekends); `None` when the contract can be ended any day with a fixed notice period;
- `safe_date` — last business day on or before `cancel_by`;
- `send_by` — by channel: online cancellation button → `cancel_by` itself (it counts the moment you
  confirm it with "jetzt kündigen", § 312k BGB); e-mail, fax, portal, in person → `safe_date`; letter → 4 business days
  before `safe_date`. Never before today;
- `next_renewal` — the day it continues if nobody cancels in time (`None` = nothing locks you in);
- `earliest_exit` — when it ends if you act today;
- `summary`, `notes` (with citations), `steps`, `rule_ids`, `warnings`, `confidence`.

Contract terms run from the start of their first day (`day_start` mode). Written notice periods are
capped at the statutory maximum where one exists; if the contract asks for more, the receipt says
so and shows the contract's own (earlier) date as a way to avoid an argument.

`renewal_term_months = 0` means "continues indefinitely after the first term" (the extraction's
convention): such a contract never "ends by itself"; after its first term it can be ended any day
with its notice period (insurance: at the end of each insurance year, § 11 Abs. 2, § 12 VVG). Zero or
negative terms and notice periods are misreadings and treated as missing; values over 100 years are
ignored with `low` confidence. If the usual sending time has passed, `send_by` is today and the last
step says so.

Terms a notice period can't say:

- **The contract's own day of the month** (`notice_day`: "Die Kündigung muss bis zum 10. eines Monats zum
  Ende dieses Monats bei uns eingehen"). Read under `bgb309_new`, `tkg56`, `bgb309_old` and `as_written`
  when the notice basis is the end of a month. The cancellation must arrive by that day of the month the
  contract is to end in (the 29th–31st: a shorter month's last day; a first term that ends before the day:
  the day of the month before), never moved off a weekend. A notice period read with it applies as well
  (limited as a period alone would be) and the earlier deadline decides — neither wins, since a misreading
  can put either in the other's place (prompt 9 read this very clause as "10 days' notice"). The card's
  notice edit corrects the day with the period ("Must arrive by day __ of the month"); notice terms the
  person saves without one replace it: the API clears it (an Undo puts it back). A first term still
  running is left by the day of its last month, and an end date with a day needs notice (it never
  "ends by itself"). The day asks for less than a month before the month's end. After a fixed first term,
  § 309 Nr. 9 BGB and § 56 Abs. 3 TKG may instead let a cancellation end the contract one month after it
  arrives (not settled for a contract open-ended from the start): the dates keep the contract's rule, and
  a warning names the earlier end, hedged, when a cancellation sent now would reach it. Days outside 1–31
  are misreadings, treated as missing. *Limitation:* other month-end forms ("zum Ende des Folgemonats",
  "bis zum 15. zum Ende des übernächsten Monats") are not read; their notice is assumed as for a missing
  period.
- **A fixed-term job its contract lets be ended earlier by ordinary notice** (`notice_before_end`: "Nach
  Ablauf der Probezeit kann das Arbeitsverhältnis … ordentlich gekündigt werden", § 15 Abs. 4 TzBfG). A
  fixed-term job ends with its time (§ 15 Abs. 1 TzBfG). A notice period read alone doesn't set the flag,
  since it may be the probation clause's (§ 622 Abs. 3 BGB); but a notice period the contract agrees for
  the time after probation ("nach Ablauf der Probezeit gilt die gesetzliche Kündigungsfrist") is itself the
  § 15 Abs. 4 agreement (BAG, 4 Aug 2011, 6 AZR 436/10). *Limitation:* the extraction prompt names only a
  clause that says the job may be ended after probation, so a reading may leave the flag unset for one
  that only gives the period; the card's notice edit sets it. Without the flag a job with an end date
  simply ends then. With it, and while the end date is ahead, the
  job is planned like an open-ended one (four weeks to the 15th or the end of a month, or the longer written
  period), with § 622 Abs. 1 BGB as the floor (below), also in its first six months and for notice to any day: the
  dates use at least four weeks to the 15th or the end of a month, with a warning. If
  that notice ends it before the end date, those are its dates and `current_term_end` is the end date it
  otherwise ends on by itself; if not, the end date decides, explained by the fixed term alone. Read for a
  job only: a flat let's fixed term is § 575 BGB's question (above). A misreading either way is corrected
  on the card's notice edit ("Can be ended early by notice").
- **A job's notice of less than four weeks** ("Die Kündigungsfrist beträgt zwei Wochen") is usually the probation
  clause's (§ 622 Abs. 3 BGB: six months at most), and after probation a contract can rarely agree less than the four
  weeks of § 622 Abs. 1 BGB (Abs. 4, 5: a collective agreement, temporary help for up to three months). So in a job with
  no end date it counts while the probation period may still run: the last day for the notice is within six months of
  the job's start (else of the day the contract was concluded) — a later one is the four weeks' day. After them the dates
  use four weeks to the 15th or the end of a month (or to the quarter's or year's end the contract names). A warning says
  which was used and why; the confidence stays.
- **… when the letter leaves open whether it still counts.** No start is known (none is given, or only a day of signing
  six months to two years ago: the job may have begun later), or the contract names a collective agreement
  (`contract_words.own_words`: "Manteltarifvertrag", "tarifliche Kündigungsfrist", "TVöD"). Then both notices are
  planned, the one that must arrive first counts, at `medium`, and a warning gives the other's days
  (`_plan_either_notice`). A signing two years ago or more counts as a job long begun. In a fixed-term job the four weeks
  always count.
- **The end of a calendar quarter, half-year or year** (`notice_to`: "sechs Wochen zum Quartalsende", "drei Monate zum
  Ende eines Kalenderhalbjahres", "zum Jahresende", also by its days without a year: "zum 31.12. eines jeden Jahres",
  "zum 30.06. bzw. 31.12.", "zum 30.06."). The extraction schema has no field for it, so code reads it from
  the contract's quoted notice sentence (`contract_words.own_words`), only when it names one such end and joins it to
  the notice's own period or to leaving — not the end of a holiday, a bonus or a price, nor the longer period of a later
  year ("nach fünf Jahren zwei Monate zum Ende eines Kalendervierteljahres"), nor the one day a dismissal or
  one cancellation names ("Ihre Kündigung zum 31.12. haben wir erhalten"); a reading that says a month's end wins, and so does a notice the person entered on the
  card. Where it says any day, an end joined to the period ("jederzeit mit drei Monaten Frist zum Quartalsende"),
  right after "jederzeit" ("jederzeit zum Quartalsende kündbar") or at which the words allow leaving ("Der Austritt ist
  zum 31.12. möglich", "nur zum 31.12. kündigen", not "bei Umzug … zum 31.12. möglich") counts and a warning names the other reading. The
  contract then ends on the first such day whose notice can still arrive, never before its first term ends. Read under
  `as_written`, `bgb309_old` and `employment622`, where a contract may ask that.
- **An end that may be the contract's own.** "Zum Ablauf eines Jahres", or "zum Jahresende" or "zum Quartalsende" on a
  contract whose terms end on another day, may mean the calendar's end or its own term's: both are planned, the one
  whose notice must arrive first counts, at `low`, and a warning gives the other's days. So too when the sentence names
  the end of the contract's own term beside the calendar's (`notice_to_term`: "drei Monate zum Ende der Mindestlaufzeit
  und danach drei Monate zum 31.12."), or joins it only to leaving, in words that may be about one cancellation ("Ihre
  Kündigung zum Jahresende haben wir erhalten", "Der Austritt ist zum 31.12. möglich", "Mitglieder können nur zum 31.12.
  kündigen", "Sie können Ihre Mitgliedschaft zum 31.12. kündigen"), while notice to the term's end
  can still arrive.
- **Words on leaving that aren't plainly understood leave every day open** (`notice_left_open`,
  `contracts._earliest_left_open`). Code understands a few sentences in full: one end, the notice's own period and a
  short list of words, nothing else ("Der Austritt ist mit einer Frist von drei Monaten zum Jahresende möglich",
  `contract_words._is_plain`), and one that only says when the club's year ends. Any other sentence that ties leaving to
  a day of the year or to some year's end ("Er ist nur zum Jahresende zulässig", "Geschäftsjahres (31.03.)", "Stichtag
  ist der 30.09.", "bis Ende September") is not guessed at: the plan read from it, the end of the contract's own term,
  the calendar year's end and each day those sentences name are all planned, each day both as the contract's end and as
  the last day to give notice by. The earliest still ahead counts, at `low`, and a warning names the others, also that
  the contract can be left on any day, where that was read. A year that begins on a day ends the day before; a day to give
  notice by counts for the end of a first term too, from the last such day before it.
  - *A year's end* is any word with a year in it that isn't on the short list of others ("Jahresbeitrag", "pro Kalenderjahr",
    "von Jahr zu Jahr", "für die Dauer eines Jahres"), so "Jahresultimo" and "Jahreswende" are one. A school year, a
    semester or a season without a day of its own may end on the days most of them do (`_ENDS_OF_OTHERS`).
  - *A sentence without a word of leaving* counts where it leans on one that has it ("Er muss bis Ende August vorliegen"),
    says what may be or has to be done by then, or speaks of the contract or a year (`_LEANS`), not where something of its
    own happens then ("Das Studio ist am 31. Dezember geschlossen"). One that starts with a fee, a price or a statement
    needs a word of leaving or of the contract's end ("Beitragsfälligkeit und Vertragsablauf: 1. Januar").
  - *Nothing new* is a sentence that only gives the end of the contract's own year as it was read ("Hauptfälligkeit:
    10.04." on an insurance from 10 April), and any day on a contract that was read to end by its date, unless its words
    say that it goes on or ask for a notice: it ends by itself.
  - *A date with its year* counts as a last day to give notice right after "bis" or "spätestens" ("Kündigung spätestens bis
    30.09.2026"), not as how long the contract runs or can't be left, nor for a price rise's one-off right.
  - *A feast or the holidays* that name a last day ("bis Michaeli", "bis Pfingsten", "vor den Sommerferien") count by the
    earliest day they can fall on (`_FEASTS`), so a year's own day may be some weeks later than shown.
  - *Known gaps:* a day in words that name no day, month or year at all ("bis zum Trainingsbeginn") is not read, and the
    plan can be months later than it says, with no warning.

  Read under `as_written`, `bgb309_old` and `vvg11`, whose own year may be the calendar's ("Kündbar mit einem Monat
  Frist zum Ende des Kalenderjahres", "Hauptfälligkeit ist der 1. Januar"); not where the law lets a contract end every
  month or on any day, whatever its words say (a job, a flat, a phone or a newer consumer contract), nor without a known
  notice period, which gives no day at all.
- **A contract that can be left once a year is a decision.** Missing the day costs a year, whether or not a renewal is
  stated: `next_renewal` is the day after the end, so the brief, the calendar and Ideas show it. Not for a job, nor for a
  quarter's or a half-year's end.
- **The end of an association's *Geschäftsjahr*** ("drei Monate zum Ende des Geschäftsjahres"), which may be any
  month's. Where the contract's own words give it, that day counts (`notice_to` "business_year" with
  `notice_to_month`): "Das Geschäftsjahr endet am 30. Juni", "vom 1. Juli bis zum 30. Juni",
  "beginnt am 1. Juli"; and the calendar year's end where they make it that ("Das Geschäftsjahr ist das Kalenderjahr",
  "Geschäftsjahres (31.12.)"). The day to give notice by is none ("Die Kündigung zum Geschäftsjahresende ist zum 30.09.
  zu erklären"), nor is a fee's, a first year's or what comes after the year ("nach Ende des Geschäftsjahres (31.03.)").
  A day that stands only beside that end ("Geschäftsjahres (30.06.)") may be that end or the last day to give notice for
  another: it is left open, as above. Where no word gives it, the calendar year and the contract's own term are both
  planned, the one whose notice must arrive first counts, at `low`, and a warning gives the other's days; without a term of its own the
  calendar year counts, at `low`, with a warning that this is a guess. Read only where no sentence gives the notice
  another end, and for a job only where the words give the day (else § 622 BGB's days stay).
- **The statutory notice periods the contract names** (`notice_statutory`: "unter Einhaltung der
  gesetzlichen Kündigungsfristen (§ 622 BGB)", "Es gelten die gesetzlichen Kündigungsfristen"; migration
  0005). Where a statute gives the person's period, that is the contract's period, as if it were stated:
  an employee's four weeks to the 15th or the end of a month (§ 622 Abs. 1 BGB — the longer periods of
  § 622 Abs. 2 BGB bind only the employer, unless the contract extends them to the employee, which § 622
  Abs. 6 BGB allows and a contract often does in the same clause: after two years in the job, when Abs. 2
  gives longer periods, a warning says to check), a tenant's notice by the 3rd Werktag for the end of the month
  after next (§ 573c Abs. 1 BGB, which the lease rule applies anyway; the longer periods of Abs. 1 S. 2 bind
  only the landlord). No "No notice period found" warning then, the confidence of a stated period, and a
  note that the contract names the statutory periods. A period the contract states as a number wins. The
  consumer, phone and insurance rules only cap what a contract may ask (§ 309 Nr. 9 BGB, § 56 TKG, § 11
  VVG): no statute gives those contracts a period of their own, so there the term changes nothing and a
  missing period is assumed at the cap, as before. A job that ends by itself gets no note. The card's
  notice edit sets or clears it ("The contract names the statutory notice periods").

| Regime | Applies to | Rule |
|---|---|---|
| `bgb309_new` | consumer contracts concluded from 1 Mar 2022 (streaming, gym, energy …) | first term ≤ 2 years from the day it was signed, notice ≤ 1 month before its end; afterwards indefinite, cancellable any day with ≤ 1 month (§ 309 Nr. 9 BGB, Art. 229 § 60 EGBGB) — or by the contract's own day of the month for that month's end (`notice_day`). Fixed renewals in such contracts are invalid. |
| `bgb309_old` | consumer contracts concluded before 1 Mar 2022 | first term ≤ 2 years (a longer one is capped, `medium`), renewals ≤ 1 year, notice ≤ 3 months before the end of each term |
| `tkg56` | phone and internet | first term ≤ 24 months from the day it was signed; afterwards one month's notice any day, also for old contracts (§ 56 Abs. 1, 3 TKG) |
| `vvg11` | insurance (not statutory health) | renews for ≤ 1 year; notice 1–3 months before the end of the insurance year; contracts > 3 years (by term or end date) can be cancelled at the end of year 3 and every later year with **three** months' notice, whatever shorter notice the contract has (§ 11 Abs. 4 VVG) |
| `sgbv175` | statutory health insurance | 12-month lock-in, then to the end of the second month after the month of notice — always a month end, so a lock-in ending mid-month is left at the end of that month; switching = just join the new insurer (§ 175 SGB V) |
| `stromgvv20` | basic energy supply (*Grundversorgung*) | two weeks' notice any day, text form (§ 20 StromGVV/GasGVV) |
| `rent573c` | tenant of a flat | notice by the 3rd *Werktag* of a month → end of the month after next (§ 573c BGB); hand-signed letter (§ 568 BGB); a fixed-term lease ends by itself only with a written reason (§ 575 BGB), and one lived in past its end may continue (§ 545 BGB) |
| `employment622` | employee | four weeks to the 15th or the end of a month, or the longer written period (§ 622 BGB; a shorter one only in a job's first six months, or beside the four weeks where that is open, above) — also when the contract names the statutory periods (`notice_statutory`); hand-signed letter (§ 623 BGB); fixed-term contracts simply end — unless the contract allows ordinary notice before the end (§ 15 Abs. 4 TzBfG, `notice_before_end`: that notice while it ends the job sooner) — and one worked on past its end with the employer's knowledge may continue (§ 15 Abs. 6 TzBfG) |
| `bgb675h` | a consumer's current account its terms say can be ended any time (*jederzeit kündigen*) | any time, without notice unless one was agreed; an agreed notice counts for at most one month (§ 675h Abs. 1 BGB) |
| `as_written` | other bank contracts, business contracts, anything unknown | the contract's own terms, `low` confidence |
| `as_written` | a parking space or garage let on its own whose contract states a notice; the membership of an association (*e. V.*, its *Satzung*) — not a service an *e. V.* sells, such as a home emergency call | the contract's or the statutes' own terms, `medium`: § 573c BGB protects tenants of a home (without a stated notice § 580a Abs. 1 Nr. 3 BGB gives a flat's dates; a notice that names no end it runs to takes the earlier of a month's end and those dates, once no first term holds the contract; let with a home, or perhaps so — "Haus mit Garage" —, the earlier of both rules, `low`), and § 309 Nr. 9 BGB doesn't bind an association's statutes (§ 39 BGB, § 310 Abs. 4 BGB) |

What is missing or ends by itself:

- **The day of signing.** Without it a consumer contract is dated by its start. One that started from 1 March to
  31 August 2022 and renews for months — by the month only when its notice is longer than one — may have been signed before the law changed: the older rules (`bgb309_old`) then
  give the earlier date, at `low`, asking when it was signed.
- **A first term that starts after the signing.** The 24 months count from the day the contract was concluded (BGH,
  08.01.2026, III ZR 8/25). When the company's own end lies a month or more later (fibre signed in March, switched on
  in September), a warning names the earlier end; the date shown stays the company's (`medium`).
- **The term a notice runs to the end of.** "Einen Monat zum Ende der Laufzeit" without the term gives no date while a
  first term may still run (two years from the start, or no start known): the card asks for the term.
- **30 days for a month.** A contract's 30 days that end up to 3 days before the month the law allows (before the end of
  February) keep the contract's earlier day, with a warning.
- **Paid once.** A course, a trip or a purchase whose letter names a price paid once and no term, renewal or notice has
  no cancellation date: the right to cancel any day is for contracts that run on.

**Tenancy: which days are *Werktage*?** The BGH held that Saturday **counts** as a Werktag in the
three-day grace period of § 573c BGB (BGH, 27.4.2005, VIII ZR 206/04 — we read the decision). It
expressly left open whether the period extends to Monday when the 3rd Werktag itself is a Saturday
(some courts say yes). Ordnung keeps the Saturday as `cancel_by` (earliest plausible) and says so.

**Paying rent** (`bgb_556b`, § 556b Abs. 1 BGB) is a different rule: rent is due in advance, at the
latest by the 3rd working day of each month, and here Saturday does **not** count (BGH
VIII ZR 129/09). A monthly payment due by a working day ("spätestens am dritten Werktag eines jeden
Monats": `Recurrence.working_day`, which the extraction schema carries — one the item's quote doesn't
name is graded one confidence level lower and marked "Please check") is dated in every month by
counting that many working days from the month's first — Monday to Friday without holidays for rent
(a payment on a lease or under a rent contract), *Werktage* otherwise — so the rent runs Mon 5 Oct
(3 Oct is a holiday), Wed 4 Nov, Thu 3 Dec 2026 and Tue 7 Apr 2026 after Easter, never on the day of
the month the first one fell on (`recurrence.py`, point 8). The last working day (-1: a salary
"spätestens am letzten Bankarbeitstag des Monats") is the month's last Monday to Friday that is no public
holiday and no bank closing day (24 and 31 December): Wed 30 Sep, Fri 30 Oct, Wed 30 Dec 2026 — of the
readings of "working day" the earlier, as counting Saturdays is for the Nth. The first month is the month of the date
the rules engine gives the letter's date (a rent increase's new rent: never before § 558b BGB allows
it), else the current one — or the month the tenancy starts, if that is later; a rent increase's new
rent without a date gets no schedule, and one dated keeps its note that it is only owed once agreed. A
lease's monthly rent the lease leaves without a day gets the law's 3rd working day, one confidence
level lower (`medium` at most) and with a warning to check the lease: a lease may agree an earlier day
("bis zum 1."), so this default can be late — the warning says so, and a date the person gives
replaces it for every month (a later one says so on its receipt). Only the lease's own rent gets it,
never a payment under the rent contract on another letter (a rent increase's new or current rent, a
statement's new total rent or prepayment). Such a later rent on the same rent contract replaces the
earlier one from the month it starts when it restates the whole rent — its letter's old amount is the
earlier rent's ("bisher 640,00 €"), or its amount is at least that (a rent increase's new rent only once
agreed) — and keeps its due day — the lease's working day, the law's 3rd, or its day of the month — unless
its own words give a working day, so a statement's new total rent "ab dem 01.11.2026" is due Wed 4 Nov
2026, not Sun 1 Nov (`recurrence.py`, point 9). A payment that is only part of the rent — a statement's
new prepayment alone (§ 560 Abs. 4 BGB: the base rent stays owed), a heating advance, an instalment —
runs beside the rent with its own date.

**A day of the month** ("zum 1. eines Monats", "jeweils zum 15.", "Abbuchung zum Monatsanfang":
`Recurrence.day_of_month`; a month's middle is its 15th, "zur Monatsmitte" (§ 192 BGB); a day past a month's
end is its last day, so "zum Monatsende" is 31) dates a
recurring payment on that day in every month, moved as its date says (a payment on a Sunday is kept as
written, with the note that it may move to Monday). Its first occurrence is the first such day on or after
the date the letter gives, else its letter's date, else — when the letter is read or its dates recomputed
— its contract's start; the current one follows as the days pass (`recurrence.py`, point 10). Nothing
else starts it: with no date at all it stays undated until the person gives it one. Read so, the demo's
gym fee ("zum 1. eines Monats", letter of 2 Jan 2025) is due Thu 1 Oct 2026 (Mon 28 Sep 2026), and so is
its Deutschlandticket ("Abbuchung zum Monatsanfang"). A lease that names a day of the month is dated by it, never by the law's 3rd working
day, and a later rent keeps that day; a later rent's own day of the month (often just the day it starts
on) doesn't replace the lease's due day. One the item's quote doesn't name dates it one confidence level
lower, marked "Please check".

Worked examples (demo persona Sam, today = Fri 25 Sep 2026, region NW, letter by post):

| Contract | Regime | Result |
|---|---|---|
| Phone: started 15 Nov 2024, 24 months, 1 month's notice | `tkg56` | term ends Sat 14 Nov 2026; **cancel by Wed 14 Oct 2026**; post by Thu 8 Oct |
| Same, cancellation arrives Tue 20 Oct 2026 | `tkg56` | too late for 14 Nov; ends Fri 20 Nov 2026 (month to month) |
| Gym: concluded 2 Jan 2025, from 15 Jan 2025, 12 months, 1 month any time | `bgb309_new` | indefinite since 15 Jan 2026; letter arriving Thu 1 Oct → ends Sun 1 Nov 2026 (button today → Sun 25 Oct) |
| Liability insurance from 1 Dec 2023, insurance year Dec–Nov, 3 months | `vvg11` | deadline was Mon 31 Aug 2026 → renews Tue 1 Dec 2026; next: **cancel by Tue 31 Aug 2027** to leave Tue 30 Nov 2027 |
| Insurance from 1 Jan 2024 for 5 years, 1 month's notice (today 1 Sep 2026) | `vvg11` | end of year 3: **cancel by Wed 30 Sep 2026** (three months) to leave Thu 31 Dec 2026 |
| Gym concluded 1 Oct 2021 for 30 months, then yearly, 3 months (today 1 May 2026) | `bgb309_old` | first term capped at 24 months (30 Sep 2023) → cancel by Tue 30 Jun 2026 to leave Wed 30 Sep 2026 |
| Statutory health insurance, member since 1 Oct 2024 | `sgbv175` | notice by Wed 30 Sep 2026 → ends Mon 30 Nov 2026 |
| Statutory health insurance, member since 15 Jun 2026 | `sgbv175` | bound until 14 Jun 2027 → notice by Fri 30 Apr 2027 → ends Wed 30 Jun 2027 |
| Basic electricity supply, notice arrives Tue 29 Sep 2026 | `stromgvv20` | ends Tue 13 Oct 2026 |
| Flat (tenant), October 2026 | `rent573c` | 3rd Werktag = Mon 5 Oct (Sat 3 Oct is a holiday) → ends Thu 31 Dec 2026; post the signed letter by Tue 29 Sep |
| Flat, notice arrives Tue 6 Oct 2026 | `rent573c` | next month: by Wed 4 Nov → ends Sun 31 Jan 2027 |
| Flat, April 2026 | `rent573c` | 3rd Werktag = **Sat 4 Apr** (Good Friday skipped) → ends Tue 30 Jun 2026; safe date Thu 2 Apr |
| Werkstudent job ending 31 Mar 2027, no notice clause | `employment622` | ends by itself — no cancellation needed |
| Same, "nach Ablauf der Probezeit … ordentlich gekündigt werden" (no period of its own) | `employment622` | four weeks to the end of October: **arrive by Sat 3 Oct 2026** (German Unity Day, kept; safe date Fri 2 Oct; post the signed letter by Mon 28 Sep) → ends Sat 31 Oct 2026; otherwise it ends by itself on Wed 31 Mar 2027 (`medium`: the statutory four weeks) |
| Same, "… unter Einhaltung der gesetzlichen Kündigungsfristen (§ 622 BGB) …" (`notice_statutory`) | `employment622` | the same dates, `high`: the contract names the four weeks |
| Job since 1 May 2021 with no end date, "zwei Wochen" (today 2 Dec 2026) | `employment622` | four weeks, not two: **arrive by Thu 3 Dec 2026** → ends Thu 31 Dec 2026 |
| Job with no start and no end date, "zwei Wochen zum Monatsende" (today 10 Dec 2026) | `employment622` | both notices planned: **arrive by Thu 17 Dec 2026** → ends Thu 31 Dec 2026 (`medium`; four weeks: by Fri 18 Dec → ends Fri 15 Jan 2027) |
| Job since 1 Sep 2026 with no end date, "zwei Wochen" (today 5 Oct 2026) | `employment622` | its first six months: arrive by Sat 17 Oct 2026 → ends Sat 31 Oct 2026 |
| Deutschlandticket from 1 Jan 2026, "bis zum 10. eines Monats zum Ende dieses Monats" | `bgb309_new` | 10 Sep has passed: **arrive by Sat 10 Oct 2026** (safe date Fri 9 Oct; post by Mon 5 Oct) → ends Sat 31 Oct 2026; arriving on the 11th, it ends Mon 30 Nov |
| Current account, "jederzeit kündigen", no notice period | `bgb675h` | a letter posted today arrives Thu 1 Oct → the account ends then |
| Magazine from 1 Jan 2021, yearly renewal, 3 months | `bgb309_old` | cancel by Wed 30 Sep 2026 for 31 Dec 2026, else Fri 31 Dec 2027 |
| Gym from 1 Jun 2021, 24 months then yearly, 3 months | `bgb309_old` | term ends Mon 31 May 2027; cancel by **Sun 28 Feb 2027** (no shift); safe Fri 26 Feb; post by Mon 22 Feb |
| Garage let on its own, "sechs Wochen zum Ende eines Quartals" | `as_written` | cancel by **Thu 19 Nov 2026** to leave Thu 31 Dec 2026 (`medium`) |
| Sports club (*e. V.*), "drei Monate zum Jahresende" | `as_written` | cancel by **Wed 30 Sep 2026** to leave Thu 31 Dec 2026 (`medium`) |
| Business contract from 1 May 2021, yearly renewal, "drei Monate zum Ablauf eines Jahres" | `as_written` | cancel by **Wed 30 Sep 2026** to leave Thu 31 Dec 2026 (`low`: by the contract's own year, Sun 31 Jan 2027 for Fri 30 Apr 2027) |
| Gym from 1 May 2022, yearly renewal, 3 months, day of signing unknown | `bgb309_old` | cancel by **Sun 31 Jan 2027** to leave Fri 30 Apr 2027 (`low`: signed from 1 Mar 2022, any day with a month's notice) |
| Streaming, first term ends Tue 1 Dec 2026, 1 month | `bgb309_new` | cancel by Sun 1 Nov 2026 — button until Sunday midnight, letter by Mon 26 Oct |
| DSL from 2019, cancellation arrives Mon 5 Oct 2026 | `tkg56` | ends Thu 5 Nov 2026 |

**Price increases** (`price_increase_window`) — special cancellation rights become "Ideas":

| Contract | Rule | Last day the cancellation must arrive | Example |
|---|---|---|---|
| Electricity/gas | § 41 Abs. 5 EnWG (households must be told ≥ 1 month ahead) | the day before the new price applies (BNetzA) | increase Tue 1 Dec 2026 → by Mon 30 Nov 2026 |
| Basic supply | § 5 Abs. 2, 3 StromGVV (announced ≥ 6 weeks ahead, only on the 1st of a month) | the day before | increase Fri 1 Jan 2027 (announce by Thu 19 Nov 2026) → by Thu 31 Dec 2026 |
| Phone/internet | § 57 Abs. 1, 2 TKG (told 1–2 months ahead) | 3 months after you were told; before the change if you want the new price never to apply | told Thu 15 Oct, change Tue 1 Dec 2026 → until Fri 15 Jan 2027 (by Mon 30 Nov to avoid the new price) |
| Insurance | § 40 VVG | 1 month after you were told (the arrival day you confirmed, else the letter's date) | told Fri 20 Nov 2026 → by Sun 20 Dec 2026 (safe Fri 18 Dec) |
| Statutory health insurance | § 175 Abs. 4 S. 6 SGB V (only when the *Zusatzbeitrag* rate rises: the letter's old and new rate must be read as numbers; a contribution that rises with income opens no right) | end of the month the higher contribution is first charged | from 1 Jan 2027 → Sun 31 Jan 2027 |
| Anything else | — | no statutory special right (`low`) | — |

Late notices are flagged (the increase may not be valid yet — object, and cancel in time anyway). A health insurer that
first tells its members in the month of the increase or later can't hold a late switch against them (§ 175 Abs. 4 S. 7–9
SGB V, since 18 Dec 2026): for increases from January 2027 a warning says so and the date stays the month's end; a letter
that arrives after that day gets no date.
Not detectable from a letter and therefore not computed: unchanged pass-through of a VAT change or of
lower regulated price components (no special right, § 41 Abs. 6 EnWG; the electricity tax cut of 2027 lowers the prices
in letters sent before 1 Jan 2027 by law, § 118 Abs. 55 EnWG, so the extra cost shown may be too high) and increases under the
pass-through clause of a fixed-price electricity contract (§ 41a Abs. 4 EnWG, since 23 Dec 2025).
Windows are not moved off weekends; `safe_date` gives the working day before.

---

## 9. How to send it

`send_guidance(kind, contract_category=…, party_kind=…, due=…)` ranks channels and states the form:

| Letter | Form | Channels (recommended first) |
|---|---|---|
| Cancellation of a consumer contract | text form — e-mail, fax or letter; no signature (§ 309 Nr. 13 BGB) | ranked by proof: online cancellation button (§ 312k BGB; not required for insurers and banks), Einwurf-Einschreiben, fax, e-mail, letter |
| Tenancy notice | hand-signed letter by every tenant, or with the missing tenants' original written authorisation (§ 568, § 174 BGB); a qualified e-signature is valid but harder to prove | Einwurf-Einschreiben, in person with a witness, letter — **not** e-mail, fax or button |
| Employment notice | hand-signed letter (§ 623 BGB) | as for tenancy |
| Switching health insurer | — | join the new insurer; it notifies the old one (§ 175 SGB V) |
| Tax objection | in writing or electronically, or in person (§ 357 AO) | ELSTER, fax, e-mail, Einwurf-Einschreiben, letter, in person |
| Objection to a fine (*Bußgeldbescheid*), a tax office's too | signed, in writing or for the record — plain e-mail is **not** enough (§ 67 OWiG; a court's penal order: § 410 StPO); a coercive fine (*Zwangsgeld*: a Widerspruch, a period of months or another law named) follows its sender's row | Einwurf-Einschreiben, fax of the signed letter, in person, letter, the authority's own ID-based portal |
| Other objections | signed, in writing or for the record — plain e-mail is **not** enough (§ 70 VwGO, § 84 SGG) | Einwurf-Einschreiben, fax of the signed letter, in person, letter, the authority's own ID-based portal |
| General reply | none | e-mail, portal, letter, fax |
| Objection to a court payment order (`zpo_692`) | in writing to the court, best on the enclosed form; no reasons needed; **not by e-mail** (§ 694, § 692 Abs. 1 Nr. 5 ZPO) | signed form by Einwurf-Einschreiben, online-mahnantrag.de (ID card or barcode print-out), a *Rechtsantragstelle* (`zpo_129a`: at another court than the issuing one it only counts once the record arrives there — go early), fax of the signed form, letter |
| Objection to an enforcement order (`zpo_339`) | in writing to the court; not by e-mail (§ 700, § 340 ZPO) | signed letter by Einwurf-Einschreiben, *Rechtsantragstelle* (as above, § 129a Abs. 3 S. 2 ZPO), fax, letter; an objection doesn't stop enforcement by itself |
| Objection to a labour court's order (`arbgg_46a`, `arbgg_59`) | within **one week**, in writing to the labour court or for the record at its office (§ 46a Abs. 3, § 59 S. 2 ArbGG); not by e-mail | signed form or letter by Einwurf-Einschreiben, the labour court's office, fax, letter — not online-mahnantrag.de |
| Tenant's objection to a landlord's notice (`bgb_574b`) | text form since 2025 (§ 574b Abs. 1 BGB) | signed letter by Einwurf-Einschreiben, in person with a witness, e-mail, letter |
| Withdrawal (`bgb_355`) | any clear statement; **sending it in time is enough** (§ 355 Abs. 1 S. 5 BGB), so send-by = the deadline | e-mail, the withdrawal button (`bgb_356a`, since 19 Jun 2026, only for contracts made online), Einwurf-Einschreiben, fax, letter |
| Deferral of a tax payment (`ao_222`) | no form (§ 222 AO); until agreed, the full amount stays due | ELSTER, fax, e-mail, letter |
| Defect notice to the landlord (`bgb_536c`) | no form, but keep proof: the rent is reduced while the defect lasts, and if the landlord didn't know of it you can lose that for the time they couldn't repair it (§ 536c Abs. 2 BGB) | Einwurf-Einschreiben, e-mail, in person, letter |
| Reply to a rent increase request (`bgb_558b`) | none, but make consent provable; consent to part of the increase is possible, and paying the higher rent can count as consent | Einwurf-Einschreiben, e-mail, in person, letter |
| Receipts inspection, reply to an operating-cost statement (`bgb_556_3`) | none; objections must reach the landlord within twelve months of receiving the statement (§ 556 Abs. 3 S. 5 BGB) | Einwurf-Einschreiben, e-mail, in person, letter |
| More time, instalments, data access (Art. 15 GDPR), deposit, new address | none | ranked by proof, as for a general reply; an extension only counts once confirmed — statutory deadlines can't be extended by asking, so more time against a court order or a dismissal is refused, and so are instalments offered to a court (the claimant agrees them) |
| Any other letter to a court (sender's name ends a word in "gericht", no bailiff or cashier) | in writing | signed letter, fax of the signed letter, the court's *Rechtsantragstelle* — **never plain e-mail** |
| An objection, reply or request for more time to a recipient typed in as a court's abbreviation before a place ("AG Hagen", "LG Köln"; `may_be_court`) | in writing, if it is a court | the court's channels, signed letter first; e-mail last, "Not valid if this is a court … Fine for a company whose name only starts like one" ("LG Electronics" can't be told apart) — other letters (a withdrawal) keep their own channels |

For an Einwurf-Einschreiben keep the posting receipt and request the delivery record
(*Auslieferungsbeleg*): the online tracking status alone is no proof (BAG 2 AZR 68/24), and the delivery record is
evidence but not certain proof — the BAG did not accept it for the scan procedure Deutsche Post used until mid-2026
(2 AZR 184/25), and no court has ruled on the new one. If much depends on it, hand the letter over with a witness.
`must_arrive_by` is the due date; `send_by` is when to post a letter: 4 business days before the last
business day on or before the due date. The post must deliver 95 % of letters by the 3rd and 99 %
by the 4th working day after posting (§ 18 PostG); Ordnung counts Mon–Fri and from the safe date,
which is slightly more cautious than counting Saturday deliveries.

---

### Pending changes

Changes to the law that are on their way and would change a rule or its copy. They are listed in code
(`PENDING_CHANGES` in `src/ordnung/rules/catalog.py`, next to `LAST_CHECKED`) and re-checked whenever
`LAST_CHECKED` is updated; until they are in force, Ordnung says what holds "under current law".

| Change | Status (23 Dec 2026) | What to update | Source |
|---|---|---|---|
| *Mietrecht II* (BT-Drs. 21/6807), new § 573 Abs. 4 BGB: paying the arrears within the grace period also undoes an **ordinary** notice for arrears, once per tenancy, with an exception for landlords of few flats; and § 549 Abs. 2 Nr. 1 BGB: a let counts as temporary only for a special need of up to six months (`bgb_574b`, `bgb_549`) | passed by the Bundestag on 17 Dec 2026 (BT-Drs. 21/9936); the Bundesrat has not decided yet; reported to apply to notices given after it enters into force, the short lets a few months later | `ARREARS_CURE` by the day of the notice (the card's fact, the ordinary card's step, the composer's refusal), `_SHORT_LET`, `_NOTICE_OBJECTION` and the landlord's notice above | [Bundestag](https://www.bundestag.de/dokumente/textarchiv/2026/kw51-de-mietrecht-1245302) |
| Mecklenburg-Vorpommern's new § 41 Abs. 2 (Art. 1 Nr. 14 of the act of 8 Jul 2026, GVOBl. 2026 Nr. 21): a decision made available for download counts as delivered on the day it is downloaded, at the latest the 4th day after it was made available | promulgated 21 Jul 2026; in force only with the federal Gesetz zur Fortentwicklung des Verwaltungsverfahrensgesetzes (Art. 95 Abs. 5), which has not passed (next row) | count an MV portal decision from the day it was made available, not the day after (`vwvfg_41_2a`) | [Landtag M-V](https://www.dokumentation.landtag-mv.de/parldok/dokument/72069) |
| Federal § 41 VwVfG (that act, BR-Drs. 755/26): a decision in an electronic mailbox counts from the mailbox's receipt confirmation, at the latest the 4th day after it was made available; post sent abroad one month after posting | adopted by the federal cabinet on 9 Dec 2026; before the Bundesrat (opinion due 29 Jan 2027) | count a portal decision from the day it was made available, also in the Länder whose law refers to the federal one (`vwvfg_41_2a`, `vwvfg_41_2`, `vwvfg_land_days`) | [BMI](https://www.bmi.bund.de/SharedDocs/gesetzgebungsverfahren/DE/VII1/fortentwicklung-VwVfG.html) |
| Objections by plain e-mail: an electronic document meets a written form unless a law says otherwise (new § 3a Abs. 2 VwVfG, to which § 70 VwGO refers); and the 7th VwGO amendment (BT-Drs. 21/7824) allows them where the authority has opened that way (§ 70 VwGO, § 84 SGG) | § 3a: promulgated 9 Jul 2026 (BGBl. 2026 I Nr. 199), in force 1 Jul 2027; the bill: first reading on 25 Sep 2026, not passed | "a plain e-mail is not enough" in `vwgo_70`, `rules/send.py` and § 9 (also `sgg_84`) | [BT-Drs. 21/7824](https://dserver.bundestag.de/btd/21/078/2107824.pdf) |
| § 141 Abs. 1a SGB III: registering as unemployed only counts if you prove who you are by the 7th day after your job ended, or after you registered if that was later | promulgated 22 Dec 2026 (BGBl. 2026 I Nr. 411); in force 1 Jan 2028 | `sgb3_141`, the dismissal card's step and `JOB_AGENCY` | [BGBl.](https://www.recht.bund.de/bgbl/1/2026/411/VO.html) |
| § 242b SGB V: 2.5 percentage points more for members with a co-insured spouse — no higher *Zusatzbeitrag*, so no special right to switch | promulgated (BGBl. 2026 I Nr. 228 and Nr. 383); in force 1 Jan 2028 | `zusatzbeitrag_raised`, before the letters of autumn 2027 (`sgbv_175_4_zb`) | [buzer.de](https://www.buzer.de/gesetz/17857/a347440.htm) |
| Employment-law bill (BT-Drs. 21/10013), § 14 TzBfG: a fixed term without a reason for up to four years (hired until the end of 2030), and agreed in text form | government bill of 21 Dec 2026, not passed | `_FIXED_TERM_CLAIM`: "in writing", "longer than two years" (`tzbfg_17`) | [BT-Drs. 21/10013](https://dserver.bundestag.de/btd/21/100/2110013.pdf) |

Also to look at next time; no rule is known to change: the telecoms act amendment (BT-Drs. 21/8277, passed by the
Bundestag on 17 Dec 2026, its §§ 56, 57 not read), the EU Payment Services Regulation (adopted by the Parliament on
15 Dec 2026; transfer days and a bank account's notice) and Saxony's opposition bill for replacement holidays
(Drs. 8/5111).

How this was checked on 23 December 2026: the federal paragraphs were read in buzer.de's consolidated text, with every
amending act since July 2026, as Gesetze im Internet could not be reached. Court decisions, bills and the law of the
Länder were checked by web search only; the rows of § 5 are still those of 4 November 2026.

One Länder rule that needs no change: § 97 VwVfG NRW keeps the old law for a step begun before 1 Jan 2025, and posting is the step, so the posting day decides, as in Ordnung (4 Nov 2026). Two that need no change either, read on 4 Nov 2026: Schleswig-Holstein's portal rules. A decision downloaded from an authority's portal counts as delivered the day after the download (§ 110 Abs. 2a LVwG, as the federal § 41 Abs. 2a VwVfG), and one in an OZG mailbox on the 3rd or the 4th day after it was made available (§ 110 Abs. 2b S. 4, S. 3 before 31 Dec 2024: Art. 1 Nr. 9 of the act of 16 Mar 2022, GVOBl. 2022 S. 286–287, the 3rd day; Art. 1 Nr. 5 of the act of 13 Dec 2024, GVOBl. 2024 S. 935, in force on 31 Dec 2024, puts two first sentences on consent only in place of Satz 1, so the day's sentence becomes Satz 4; Art. 1 Nr. 2, S. 934, in force on 1 Jan 2025, makes "dritten" "vierten" but names the sentence by its old number, Satz 3, so it may miss it). Ordnung's day after provision is the same or earlier either way.

## 10. What Ordnung deliberately does not compute

| Not computed | Why |
|---|---|
| A legal deadline for a hearing form (*Anhörungsbogen*) | There is none (§ 55 OWiG). The reply date is shown as a request with `medium` confidence; the binding two weeks start only with a formal fine notice. |
| Drafting a court action against a dismissal (*Kündigungsschutzklage*, *Änderungsschutzklage*) or a fixed term (*Entfristungsklage*) | Ordnung files its three-week deadline with a "get advice" note; the action itself belongs with a union, a lawyer or the labour court's *Rechtsantragstelle*. |
| Rent increases that need no consent (graduated or index rent, modernisation, §§ 557a, 557b, 559 BGB) | Not consent requests, so no consent period; they keep the model's kind. |
| Whether a claim *is* time-barred, or a statement's lateness was the landlord's fault | Legal judgements: shown as "may be" / "probably", with advice. |
| Court actions (*Klage*) as a remedy card | Court proceedings need advice; the app shows a "get advice" warning and never drafts them. If a letter states the court deadline as an item, the engine computes it so it is not missed, but always with the "get advice" warning and at most `medium` confidence (`klage_1_month`). |
| The one-year period for missing instructions as *the* deadline | Whether instructions are wrong is a legal judgement — shown only as a warning. |
| Wiedereinsetzung, extensions (§ 109 AO), limitation of prosecution (§ 26 Abs. 3 StVG, 6 months since 1 Jul 2026) | Discretionary or disputed; never something to rely on. |
| Work-day limits for students (§ 16b Abs. 3 AufenthG: 140 days, weekly counting) | Needs complete work records and lecture periods; replaced by a static info card with links (SPEC § 21). |
| Residence permit extension deadlines beyond "apply before the expiry date" (§ 81 Abs. 4 AufenthG) | The expiry date is used as written; how early to apply is office practice, shown as reminders. |
| Several formal deliveries (e.g. to you and your lawyer, § 51 Abs. 4 OWiG, § 37 Abs. 2 StPO) | Ordnung uses the delivery you know about — the earlier, safe date. |
| Whether a Baden-Württemberg, Bavarian or Mecklenburg-Vorpommern matter began before the switch (§ 102b LVwVfG, Art. 98 BayVwVfG, § 120a VwVfG M-V) | Computed only when the letter gives the day in words Ordnung knows (its application, objection or hearing), or says itself that the 3rd day counts (§ 5); otherwise the 4th day is counted and the earlier deadline named. |
| The number of instalments of a payment plan ("in sechs Raten") | A series ends only with the last month its sentence names ("die letzte im November 2026"): paid then, it is done. A last change of the amount ("letztmals zum 01.01.2027 angepasst"), a payment already made ("Ihre letzte Zahlung") or the last one of an old amount or from an old account ("letztmals am 01.12.2026, ab Januar 2027 buchen wir 36,00 € ab") ends nothing. |
| Municipal fee notices under a Land KAG (which may follow the AO shift) | Treated as general authority letters — no shift, the earlier date, also for fees decided beside a Grundsteuer. Only the Realsteuern (Grundsteuer, Gewerbesteuer) alone, whose notices § 1 Abs. 2 Nr. 3 AO puts under § 122 AO, and a notice that names the AO's notification or Einspruch, are counted with the AO's shift (§ 5). |
| Late-payment surcharges (§ 240 AO, 3-day grace period), default interest (§ 288 BGB) | Money consequences, not deadlines; the grace period is never used for planning. |
| Energy move-out cancellation (§ 41b Abs. 5 EnWG), early telecom extensions (BGH III ZR 61/24), missing cancellation buttons (§ 312k Abs. 6) | Need facts a letter rarely contains; flagged for review instead. |
| District heating and water supply (AVBFernwärmeV/AVBWasserV: up to 10-year terms, 9 months' notice, written form) | Not a contract category in Ordnung. Filed as an energy contract, the consumer caps would not hold — the receipt's notes say so; check the contract. |
| Landlord notice periods, collective agreements | Not in the persona's scope; the contract's written terms apply. A job's contract that names a collective agreement keeps its notice under four weeks beside the law's (§ 8). |
| How long a probation period really lasts | Not read from the contract: a job's notice shorter than four weeks counts in its first six months, the longest the law allows (§ 622 Abs. 3 BGB), and a warning says so; where the start isn't known, both notices are planned (§ 8). |
| Foreign law | German rules only; other countries get `low` confidence. |

---

## 11. Rule catalog

Every receipt step cites one of these rule ids (`catalog.RULES`, served at `/api/rules`; a test
enforces that every id used by the engine exists here). Settings → "How dates are computed" lists
them under the topics of `catalog.TOPIC_STARTS` (counting periods, delivery, objections and court
action, contracts, sending and form, price increases).

| Id | Title | Citation | In force from | Link |
|---|---|---|---|---|
| `bgb_187_1` | The day of the event is not counted | § 187 Abs. 1 BGB; § 108 Abs. 1 AO; § 31 Abs. 1 VwVfG; § 26 Abs. 1 SGB X | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__187.html) |
| `bgb_187_2` | Periods that start at the beginning of a day | § 187 Abs. 2 BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__187.html) |
| `bgb_188` / `bgb_188_3` | When a period ends / shorter months | § 188 BGB; § 43 StPO; § 64 Abs. 2 SGG | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__188.html) |
| `bgb_192` | Start, middle and end of a month | § 192 BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__192.html) |
| `bgb_193` | Weekend and holiday shift | § 193 BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__193.html) |
| `ao_108_3` | Shift (tax) | § 108 Abs. 3 AO | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/ao_1977/__108.html) |
| `vwvfg_31_3` | Shift (authorities) | § 31 Abs. 3 VwVfG | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/vwvfg/__31.html) |
| `sgbx_26_3` | Shift (social law) | § 26 Abs. 3 SGB X; § 64 Abs. 3 SGG | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/sgb_10/__26.html) |
| `stpo_43` | Week periods (fines, penal orders) | § 43 StPO | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/stpo/__43.html) |
| `holidays_place` | Which public holidays count | § 193 BGB; §§ 269, 270 Abs. 4 BGB; BAG 8 AZN 808/11 | — | [bundesarbeitsgericht.de](https://www.bundesarbeitsgericht.de/entscheidung/8-azn-808-11/) |
| `unit_werktage` | Saturday is a Werktag | BGH VIII ZR 206/04 | — | [dejure.org](https://dejure.org/dienste/vernetzung/rechtsprechung?Gericht=BGH&Datum=27.04.2005&Aktenzeichen=VIII+ZR+206/04) |
| `letter_counts_days` | Days the letter leaves out of its own count | § 186 BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__186.html) |
| `notice_no_shift` | Notice periods never move | BGH III ZR 172/04 | — | [dejure.org](https://dejure.org/dienste/vernetzung/rechtsprechung?Gericht=BGH&Datum=17.02.2005&Aktenzeichen=III+ZR+172/04) |
| `backward_no_shift` | Periods counted backwards never move later | § 193 BGB; safety policy | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__193.html) |
| `authority_deadline` | Deadlines and appointments set by an authority | § 108 AO; § 31 VwVfG; § 26 SGB X | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/vwvfg/__31.html) |
| `ao_122_2_1` | Tax letters: 4th day | § 122 Abs. 2 Nr. 1 AO; Art. 97 § 1 Abs. 15 EGAO | 2025-01-01 | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/ao_1977/__122.html) |
| `ao_122_2_2` / `ao_122_2a` / `ao_122a_4` | Abroad / electronic / ELSTER | § 122 Abs. 2 Nr. 2, Abs. 2a, § 122a Abs. 4 AO | 2025-01-01 | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/ao_1977/__122a.html) |
| `ao_fiction_shift` | Tax delivery day moves off weekends | BFH IX R 68/98; AEAO zu § 108 Nr. 2 | — | [dejure.org](https://dejure.org/dienste/vernetzung/rechtsprechung?Gericht=BFH&Datum=14.10.2003&Aktenzeichen=IX+R+68/98) |
| `vwvfg_41_2` / `vwvfg_41_2a` / `vwvfg_land_days` | Authorities: 4th day, no shift / portal / Länder | § 41 Abs. 2, 2a VwVfG and Länder VwVfGs | 2025-01-01 | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/vwvfg/__41.html) |
| `vwvfg_land_old_procedures` | Baden-Württemberg, Bavaria, Mecklenburg-Vorpommern: the 3rd day for a matter begun before the switch (counted when the letter gives that day or itself states the 3rd day, else a note, section 5) | § 102b LVwVfG; Art. 98 BayVwVfG; § 120a VwVfG M-V | 2025-01-01 (BW: 2025-02-07) | [landesrecht-bw.de](https://www.landesrecht-bw.de/perma?d=jlr-NNLBW00007E83), [gesetze-bayern.de](https://www.gesetze-bayern.de/Content/Document/BayVwVfG-98), [dokumentation.landtag-mv.de](https://www.dokumentation.landtag-mv.de/parldok/dokument/63481) |
| `vwvfg_bb_7` | Brandenburg: an e-mailed decision counts from the day it arrived (section 5) | § 7 VwVfGBbg; § 41 Abs. 2 S. 2 VwVfG | — | [bravors.brandenburg.de](https://bravors.brandenburg.de/gesetze/vwvfgbbg) |
| `sgbx_37_2` / `sgbx_37_2a` | Social law: 4th day, no shift / portal | § 37 Abs. 2, 2a SGB X; BSG B 14 AS 12/09 R | 2025-01-01 | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/sgb_10/__37.html) |
| `posting_day`, `early_receipt`, `late_receipt`, `pzu`, `delivery_scope_unknown`, `private_sender_arrival`, `private_sender_late_arrival`, `private_sender_no_delivery` | Posting day, early/late arrival, yellow envelope, unknown sender, private sender (from arrival; a late arrival no later than deemed delivery; from the date it names) | § 122 AO; § 41 VwVfG; § 37 SGB X; BFH X R 96/98; BFH VI R 18/22; § 3 VwZG; §§ 130, 187 BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/vwzg_2005/__3.html) |
| `ao_355`, `vwgo_70`, `sgg_84`, `owig_67`, `stpo_410`, `klage_1_month`, `owig_55`, `rbb_one_year` | Remedies (section 6) | see section 6 | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/ao_1977/__355.html) |
| `bgb_309_9_new` / `bgb_309_9_old` | Consumer contracts | § 309 Nr. 9 BGB; Art. 229 § 60 EGBGB | 2022-03-01 | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__309.html) |
| `tkg_56` / `tkg_57` | Telecom term / price changes | §§ 56, 57 TKG | 2021-12-01 | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/tkg_2021/__56.html) |
| `vvg_11` / `vvg_40` | Insurance term / premium increases | §§ 11, 40 VVG | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/vvg_2008/__11.html) |
| `sgbv_175` / `sgbv_175_4_zb` | Statutory health insurance / contribution increase | § 175 Abs. 4 SGB V | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/sgb_5/__175.html) |
| `stromgvv_20`, `enwg_41_5`, `stromgvv_5_3` | Basic supply; energy price changes (basic supply also § 5 StromGVV/GasGVV) | § 20 StromGVV; § 41 Abs. 5 EnWG; § 5 Abs. 2, 3 StromGVV | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/enwg_2005/__41.html) |
| `bgb_573c`, `bgb_573c_landlord`, `bgb_568` | Tenancy notice (a tenant's; a landlord's earliest end) and its form | §§ 573c, 568 BGB; BGH VIII ZR 206/04 | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__573c.html) |
| `bgb_675h` | Current accounts: cancel any time | § 675h Abs. 1 BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__675h.html) |
| `bgb_622`, `bgb_623`, `fixed_term` | Employment notice, form, fixed terms | §§ 622, 623, 620 BGB; § 15 TzBfG | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__622.html) |
| `bgb_130`, `bgb_312k`, `bgb_309_13`, `ao_357` | Arrival, cancellation button, text form, tax objection form | § 130, § 312k, § 309 Nr. 13 BGB; § 357 AO | `bgb_312k` 2022-07-01 | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__312k.html) |
| `bgb_675s` | Bank transfer time | § 675s Abs. 1 BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__675s.html) |
| `zpo_180`, `zpo_222` | Court letters count from delivery; court deadline shift | § 180 ZPO; § 222 ZPO | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/zpo/__222.html) |
| `sgg_64` | A social court's periods: counting and shift | § 64 Abs. 1–3 SGG | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/sgg/__64.html) |
| `zpo_129a` | Objections for the record at any Amtsgericht; effect only on arrival at the issuing court | § 129a Abs. 1, 3 ZPO | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/zpo/__129a.html) |
| `zpo_692`, `zpo_339` | Court payment order; enforcement order (section 7) | § 692 Abs. 1 Nr. 3, § 694 ZPO; § 700 Abs. 1, § 339 Abs. 1 ZPO | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/zpo/__692.html) |
| `bgb_195` | Old claims may be time-barred | §§ 195, 199 Abs. 1, 214 BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__199.html) |
| `arbgg_46a` | A labour court's payment order: one week to object | § 46a Abs. 1, 3 ArbGG; § 692 Abs. 1 Nr. 3 ZPO | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/arbgg/__46a.html) |
| `arbgg_59` | A labour court's enforcement order: one-week Notfrist, objection for the record | § 59 ArbGG; § 700 Abs. 1 ZPO | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/arbgg/__59.html) |
| `kschg_4`, `sgb3_38` | Dismissal: court action; registering as job-seeking | § 4 S. 1, § 7 KSchG; § 38 Abs. 1, § 159 Abs. 1 S. 2 Nr. 9 SGB III | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/kschg/__4.html) |
| `kschg_2` | Änderungskündigung: the reservation (and the court action against the change, `kschg_4`) | § 2, § 4 S. 2, § 7 KSchG | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/kschg/__2.html) |
| `tzbfg_17` | Fixed-term job: three weeks after its end to challenge the fixed term | § 17 TzBfG; § 7 KSchG | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/tzbfg/__17.html) |
| `bgb_1944` | Inheritance: six weeks (six months abroad) to renounce it | § 1944 Abs. 1–3 BGB; §§ 1943, 1945 BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__1944.html) |
| `sgb3_141` | Registering as unemployed, at the latest on the first day without work | §§ 137, 141 SGB III | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/sgb_3/__141.html) |
| `bgb_558b`, `bgb_558_3` | Rent increase request; rent cap | § 558b Abs. 1, 2 BGB; § 558 Abs. 1, 3 BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__558b.html) |
| `bgb_574b` | Objecting to a landlord's notice | §§ 574, 574b BGB | 2025-01-01 (text form) | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__574b.html) |
| `bgb_549` | Short lets and furnished rooms in the landlord's flat: no hardship objection, no consent procedure | § 549 Abs. 2, 3 BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__549.html) |
| `bgb_556_3`, `bgb_536c` | Operating-cost statements; reporting defects | § 556 Abs. 3, 4 BGB; § 536c BGB | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__556.html) |
| `bgb_556b` | Rent is due by the 3rd working day of the month (Saturday doesn't count) | § 556b Abs. 1 BGB; BGH VIII ZR 129/09 | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__556b.html) |
| `bgb_355`, `bgb_356_4`, `bgb_356a` | Withdrawal: 14 days; without instructions; withdrawal button | § 355, § 356 Abs. 2–4 BGB; Art. 10 RL 2011/83/EU; § 356a BGB | `bgb_356a` 2026-06-19 | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/__355.html) |
| `ao_222` | Tax payment deferral (Stundung) | § 222 AO | — | [gesetze-im-internet.de](https://www.gesetze-im-internet.de/ao_1977/__222.html) |
| `date_as_written`, `safe_date`, `postal_buffer`, `contract_as_written`, `unit_business_days`, `termination_end`, `conflicting_dates`, `second_check` | Ordnung's own policies | — | — | — |

---

*Law as of 23 December 2026. Not legal advice. Not reviewed by a lawyer.* If you find a mistake,
please open an issue with the statute or decision — every rule here is a unit test, so a correction
is one test away.
