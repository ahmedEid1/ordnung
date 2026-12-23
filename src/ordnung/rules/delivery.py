"""Deemed delivery (*Bekanntgabefiktion*) of letters from German authorities.

Which law applies depends on the sender (``scope``):

* ``ao`` — tax offices and other tax authorities (§ 122 Abs. 2, 2a, § 122a Abs. 4 AO). The deemed day
  moves to the next working day if it is a Saturday, Sunday or holiday (§ 108 Abs. 3 AO,
  BFH IX R 68/98, AEAO zu § 108 Nr. 2).
* ``vwvfg`` — general authorities such as the immigration office (§ 41 Abs. 2, 2a VwVfG and the
  Länder VwVfGs). The deemed day does **not** move (prevailing case law); only the end of the
  following period shifts. A federal authority (*Bundesamt*, *Bundesanstalt* …) applies the federal
  VwVfG wherever it sits (§ 1 Abs. 1 Nr. 1 VwVfG); a Land's or a municipality's applies its Land's.
* ``sgbx`` — social authorities and statutory health insurers (§ 37 Abs. 2, 2a SGB X). No shift of
  the deemed day (BSG B 14 AS 12/09 R).

Since the PostModG, items posted from 1 January 2025 count as delivered on the 4th day after posting
(3rd day before). Earlier actual receipt never makes the date earlier — except an e-mailed decision of a
Brandenburg authority, which counts from the day it arrived (§ 7 VwVfGBbg); later actual receipt is
handled by the caller (:mod:`ordnung.rules.deadlines`), which keeps the earlier, safe date.
A Postzustellungsurkunde (yellow envelope) has no fiction at all: the date written on the envelope is
the delivery day, which callers pass as an explicit anchor date.

A letter that says itself that it counts as delivered on the 3rd day (``states_third_day``) is counted so,
whatever the law gives: the old rule still holds for an older matter in Baden-Württemberg, Bavaria and
Mecklenburg-Vorpommern and in Hessen, and elsewhere an old text is likely, but the earlier date is never late. The
4th day is kept for the caller's note.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from typing import Final, Literal

from ordnung.models import ComputationStep
from ordnung.rules import calendar_de, catalog
from ordnung.rules.explain import fmt_date, reason_phrase
from ordnung.rules.periods import add_months

DeliveryScope = Literal["ao", "vwvfg", "sgbx"]
DeliveryChannel = Literal["post", "electronic", "portal"]
#: Whether a letter says itself that it counts as delivered on the 3rd day after it was sent
#: (:func:`ordnung.ingest.stated_days.states_third_day`): however it was sent, or only by post or only electronically (a
#: portal too), when it states the 4th day for the other.
ThirdDayStated = bool | Literal["post", "electronic"]

#: First posting day under the 4-day rule (PostModG, Art. 97 § 1 Abs. 15 EGAO).
FOUR_DAY_RULE_FROM = date(2025, 1, 1)

_SCOPE_BY_PARTY_KIND: dict[str, DeliveryScope] = {
    "tax_office": "ao",
    "health_insurer": "sgbx",
    "immigration_office": "vwvfg",
    "authority": "vwvfg",
    "university": "vwvfg",
    "public_broadcaster": "vwvfg",
}

_SCOPE_LABEL: dict[DeliveryScope, str] = {
    "ao": "tax",
    "vwvfg": "general administrative",
    "sgbx": "social-law",
}

_RULE_BY_SCOPE_CHANNEL: dict[tuple[DeliveryScope, DeliveryChannel], str] = {
    ("ao", "post"): "ao_122_2_1",
    ("ao", "electronic"): "ao_122_2a",
    ("ao", "portal"): "ao_122a_4",
    ("vwvfg", "post"): "vwvfg_41_2",
    ("vwvfg", "electronic"): "vwvfg_41_2",
    ("vwvfg", "portal"): "vwvfg_41_2a",
    ("sgbx", "post"): "sgbx_37_2",
    ("sgbx", "electronic"): "sgbx_37_2",
    ("sgbx", "portal"): "sgbx_37_2a",
}

#: The provision on the 4th day, by the law a letter's delivery follows and the way it was sent, for a note that names
#: it (:func:`fourth_day_law`).
_FOURTH_DAY_LAW: Final[dict[tuple[DeliveryScope, DeliveryChannel], str]] = {
    ("ao", "post"): "§ 122 Abs. 2 AO",
    ("ao", "electronic"): "§ 122 Abs. 2a AO",
    ("ao", "portal"): "§ 122a Abs. 4 AO",
    ("sgbx", "post"): "§ 37 Abs. 2 SGB X",
    ("sgbx", "electronic"): "§ 37 Abs. 2 SGB X",
    ("sgbx", "portal"): "§ 37 Abs. 2a SGB X",
}

_ORDINAL = {3: "3rd", 4: "4th"}

#: Länder whose own law (or the federal VwVfG it refers to) counts the 4th day, from the first posting day. Checked
#: against the Länder gazettes on 4 Nov 2026 (docs/deadline-rules.md § 5): BY (Art. 41 BayVwVfG), NW (§ 41 VwVfG NRW;
#: § 97 keeps the old law only for a step begun before, and posting is the step), MV, BE (§ 1 VwVfG Bln, dynamic),
#: BB (§ 1 VwVfGBbg), NI (§ 1 NVwVfG), SN (§ 1 SächsVwVfZG, dynamic), SH (§ 110 Abs. 2 LVwG; Art. 2 Abs. 2 of the act
#: of 13 Dec 2024) and TH (§ 1 ThürVwVfG, dynamic, in force 1 Jan 2025) from 1 January 2025. HH from 14 May 2025
#: (HmbGVBl. Nr. 17 of 13 May 2025 S. 338; Art. 54 of its constitution). BW from 7 Feb 2025 (GBl. 2025 Nr. 8). HB, RP
#: and ST refer to the federal VwVfG "in der jeweils geltenden Fassung", from 1 January 2025; their gazettes could not
#: be reached. HB (§ 1 Abs. 1 BremVwVfG since 6 Apr 2024; Bürgerschaft Drs. 21/299) and ST (§ 1 Abs. 1 VwVfG LSA of
#: 18 Nov 2005; Landtag Drs. 4/1838, 4/2412) were checked against the Landtag record of the act as adopted; RP only
#: against the government's statement of § 1 Abs. 1 LVwVfG in its bill's reasoning (Landtag Drs. 14/2221, adopted
#: unanimously, GVBl. 2003 S. 155; mdi.rlp.de; Bremen's Drs. 21/299 names it), and its § 3 Abs. 1, which modifies
#: § 41 Abs. 2 Satz 1 VwVfG, was not read: it is taken to concern only "im Inland" (docs/deadline-rules.md § 5).
#: Before a Land's day its old law counts the 3rd day.
VWVFG_FOUR_DAY_FROM: dict[str, date] = {
    **dict.fromkeys(
        ("BY", "NW", "MV", "BE", "BB", "HB", "NI", "RP", "SN", "ST", "SH", "TH"), FOUR_DAY_RULE_FROM
    ),
    "HH": date(2025, 5, 14),
    "BW": date(2025, 2, 7),
}

#: Länder whose own law is confirmed to keep the 3rd day (§ 41 Abs. 2 HVwVfG, checked 4 Nov 2026).
VWVFG_THREE_DAYS: Final = frozenset({"HE"})

#: Länder whose authorities may count the 3rd day although federal law and every other Land count the 4th: Hessen
#: by its own law (:data:`VWVFG_THREE_DAYS`) and the Saarland, whose rule could not be read. An authority whose Land
#: isn't known gets the 4th day unless the letter shows a sign of one of them (:func:`resolve_delivery`).
MAY_COUNT_THREE_DAYS: Final = VWVFG_THREE_DAYS | {"SL"}
#: The first posting day on which every Land but those counts the 4th day: Hamburg's switch, the last.
ALL_SWITCHED: Final = max(VWVFG_FOUR_DAY_FROM.values())

#: Baden-Württemberg, Bavaria and Mecklenburg-Vorpommern keep the old law's 3rd day for a matter begun before their
#: switch and not finished (§ 102b LVwVfG, Art. 98 BayVwVfG, § 120a VwVfG M-V, checked 4 Nov 2026): the provision,
#: and the switch as a note writes it (its day is :data:`VWVFG_FOUR_DAY_FROM`'s).
VWVFG_OLD_PROCEDURES: Final[dict[str, tuple[str, str]]] = {
    "BW": ("§ 102b LVwVfG", "7 February 2025"),
    "BY": ("Art. 98 BayVwVfG", "1 January 2025"),
    "MV": ("§ 120a VwVfG M-V", "1 January 2025"),
}


#: Why a general authority's letter counts as delivered on the 3rd day although its Land may count the 4th: the
#: Saarland's rule could not be read (its act of 27 Aug 2025, Amtsbl. 2025 Nr. 38 S. 854), or the Land isn't known
#: and the letter shows a sign of Hessen or the Saarland (:data:`MAY_COUNT_THREE_DAYS`). Receipts carry it as a
#: warning, and :func:`ordnung.rules.deadlines.waits_for_sender_land` reads it back.
LAND_DAYS_UNCONFIRMED: Final = (
    "Some Länder may still use the 3-day rule for their authorities and we couldn't confirm this sender's, "
    "so we counted 3 days (the earlier date)."
)

#: How the note starts when a letter's own statement of the 3rd day was counted where the law counts the 4th or its rule
#: isn't confirmed (:func:`resolve_delivery`): the rest says why the 4th may count and names its later deadline
#: (:func:`ordnung.rules.deadlines._stated_third_day_note`).
THIRD_DAY_STATED: Final = (
    "The letter itself says it counts as delivered on the 3rd day after it was sent, so we counted that day."
)

#: How the note starts when a general authority's letter whose Land isn't known was counted with the 4th day, the
#: day of federal law and of every Land but Hessen and the Saarland (:func:`resolve_delivery`): the rest names the
#: deadline from the 3rd day, which counts there (:func:`ordnung.rules.deadlines.waits_for_sender_land` and the web
#: app read these words).
FOURTH_DAY_COUNTED: Final = (
    "We counted the 4th day after posting, as federal law and most Länder do, but couldn't confirm this "
    "authority's Land."
)

#: Why an e-mailed decision of an authority whose Land isn't known is counted from the day it was sent: the law first
#: (in Brandenburg it counts from the day it provably arrived, § 7 VwVfGBbg; elsewhere the 3rd or 4th day), then
#: Ordnung's earliest stand-in. Static, so the web app and waits_for_sender_land can match it.
LAND_EMAIL_UNCONFIRMED: Final = (
    "In Brandenburg an e-mailed decision counts from the day it arrived when that can be shown (§ 7 VwVfGBbg); "
    "elsewhere it counts as delivered on the 3rd or 4th day after sending. Without this sender's Land we counted from "
    "the day it was sent, or from the arrival day you entered."
)

#: Party kinds a reader may give a social-benefits agency: its name and remedy notice decide.
_REFINABLE_KINDS = frozenset({"authority", "university", "insurer", "company", "other"})

#: Senders that decide under the Social Code, so § 37 SGB X governs delivery (§ 1 SGB X; the benefits
#: of § 68 SGB I such as BAföG, Wohngeld, Elterngeld and Kinderzuschlag included). Letters and readers
#: usually call them just "authority". Statutory health insurers that go by their brand rather than
#: "Krankenkasse" are named for the largest ones (together most of the insured): the AOKs, Die Techniker
#: (TK), BARMER, DAK-Gesundheit, the IKKs and BKKs, KKH, hkk, HEK, SBK, VIACTIV, BIG direkt gesund,
#: mhplus, Knappschaft and SVLFG. The list is not complete: an unlisted one filed as an ``insurer`` or a
#: ``company`` counts as private, but a late arrival never makes its date later than an authority's
#: letter would count as delivered (:data:`MAY_BE_PUBLIC_KINDS`), so it errs early, never late.
_SOCIAL_SENDER = re.compile(
    r"jobcenter|agentur\s+f(?:ü|ue)r\s+arbeit|bundesanstalt\s+f(?:ü|ue)r\s+arbeit|arbeitsagentur|rentenversicherung|"
    r"pflegekasse|"
    r"krankenkasse|unfallkasse|berufsgenossenschaft|sozialamt|sozialhilfe|versorgungsamt|"
    r"bafög|bafoeg|ausbildungsförderung|wohngeld|elterngeld|"
    r"\bAOK\b|die\s+techniker\b|\bbarmer\b|\bDAK\b|\bIKK\b|\bBKK\b|\bKKH\b|\bhkk\b|viactiv|"
    r"\bBIG\s+direkt\b|\bmhplus\b|knappschaft|gesundheitskasse|ersatzkasse|\bSVLFG\b|"
    # short brands other firms share (TK Maxx, SBK Immobilien): only as the whole name or in brackets
    r"(?-i:^\s*(?:TK|HEK|SBK)\s*$|\((?:TK|HEK|SBK)\))",
    re.IGNORECASE,
)

#: A remedy notice that names the social courts or the Social Code.
_SOCIAL_REMEDY = re.compile(r"sozialgericht|\bSGG\b|\bSGB\b", re.IGNORECASE)

#: The Familienkasse decides child benefit under the EStG (tax law: *Einspruch*, AO) and under the
#: BKGG, e.g. Kinderzuschlag (social law: *Widerspruch*, SGB X); the remedy tells them apart.
_FAMILY_BENEFITS_OFFICE = re.compile(r"familienkasse", re.IGNORECASE)

#: Tax authorities a reader may file as a plain authority: a Finanzamt, customs (a Hauptzollamt, HZA, for the motor
#: vehicle tax; the Generalzolldirektion), the Bundeszentralamt für Steuern (BZSt), a town's or a church's Steueramt, a
#: Steuerverwaltung. They decide under tax law, so § 122 AO governs delivery (§ 1 Abs. 1 AO). Not a tax adviser or a
#: firm named for its tax work ("Steuerberatung", "Steuerverwaltungs-GmbH").
_TAX_AUTHORITY = re.compile(
    r"finanzamt|finanzkasse|zollamt|generalzolldirektion|bundeszentralamt\s+f(?:ü|ue)r\s+steuern|"
    r"steueramt|steuerverwaltung\b|(?-i:\b(?:HZA|BZSt)\b)",
    re.IGNORECASE,
)
#: The Realsteuern, Grundsteuer and Gewerbesteuer (§ 3 Abs. 2 AO): a municipality's notice of them follows §§ 108,
#: 122 AO (§ 1 Abs. 2 Nr. 3 AO), though its remedy is mostly a *Widerspruch* or a *Klage*. Not the
#: Grundsteuergesetz or the Gewerbesteuergesetz, which other notices cite, nor the tax office's
#: Gewerbesteuermessbescheid (the IHK's dues are measured by the Gewerbesteuer's base). Fees and other local taxes
#: under a Land KAG stay with the general authorities (docs/deadline-rules.md § 5, the earlier date).
_REALSTEUER = re.compile(r"(?:grund|gewerbe|real)steuer(?!gesetz|mess)", re.IGNORECASE)
#: A remedy notice under the AO: one naming the AO's provision on notification, the Einspruch or its period (§ 122,
#: § 122a, §§ 347, 348, § 355 to § 357 AO, or of the Abgabenordnung) or the finance court (FGO) — or the
#: Abgabenordnung itself, not as another provision's law (:func:`_under_ao`). Not another provision of the AO a notice
#: under a Land KAG may name (the late-payment surcharge of § 240 AO, "§ 240 der Abgabenordnung").
_TAX_REMEDY = re.compile(
    r"\b(?:122a?|34[78]|35[5-7])\b[^§\n]{0,20}(?:(?-i:\bAO\b)|abgabenordnung)|finanzgericht|(?-i:\bFGO\b)",
    re.IGNORECASE,
)
_ABGABENORDNUNG = re.compile(r"abgabenordnung", re.IGNORECASE)
#: A provision right before "Abgabenordnung" ("§ 240 der Abgabenordnung", "§ 233a Abs. 1 der Abgabenordnung"): only
#: the provisions :data:`_TAX_REMEDY` names make a notice one under the AO.
_PROVISION_BEFORE = re.compile(
    r"§+\s*\d+\w*(?:\s+(?:abs\.?|absatz|satz|s\.|nr\.?)\s*\d+\w*)*\s+(?:der\s+|des\s+)?$", re.IGNORECASE
)
#: A Realsteuer decided in the notice of a sender of the unknown kind ``other``: "Grundsteuerbescheid", "Festsetzung
#: der Grundsteuer B" — never a mention ("Die Grundsteuer wird anteilig umgelegt", a Hausverwaltung's).
_REALSTEUER_DECIDED = re.compile(
    r"(?:grund|gewerbe)steuer\w*bescheid|festsetzung\s+(?:der|von)\s+(?:grund|gewerbe)steuer"
    r"|(?:grund|gewerbe)steuer\w*\s+(?:wird|werden|wurde|wurden)\s+(?:\w+\s+){0,3}festgesetzt",
    re.IGNORECASE,
)


def _under_ao(notice: str) -> bool:
    """Whether a remedy notice is one under the AO (:data:`_TAX_REMEDY`), or names the Abgabenordnung other than as
    the law of a provision it cites ("Einspruch gemäß der Abgabenordnung", not "§ 240 der Abgabenordnung")."""
    return bool(_TAX_REMEDY.search(notice)) or any(
        not _PROVISION_BEFORE.search(notice[: match.start()]) for match in _ABGABENORDNUNG.finditer(notice)
    )


#: How a letter's heading decides a Realsteuer: "Bescheid über die Grundsteuer B für das Kalenderjahr 2027",
#: "Grundsteuerbescheid 2027", "Gewerbesteuerbescheid für 2026", "Festsetzung der Grundsteuer 2027" — from the start of
#: its line: a list's "- Grundsteuerbescheid 2026" is a paper the person sent.
_REALSTEUER_HEADING = re.compile(
    r"^\s*(?:\w*bescheid\s+über\s+(?:die\s+)?(?:festsetzung\s+der\s+)?(?:grund|gewerbe)steuer\b"
    r"|festsetzung\s+der\s+(?:grund|gewerbe)steuer\b|(?:grund|gewerbe)steuer-?bescheid\b)",
    re.IGNORECASE,
)
#: … not where it is another notice, by its day ("Grundsteuerbescheid vom 12.01.2026" — "vom 01.01. bis 31.12.2026" is
#: the tax's period), or a sentence ("Festsetzung der Grundsteuer erfolgt jährlich").
_ANOTHER_NOTICE = re.compile(
    r"\bvom\s+\d{1,2}\.\s*(?:\d{1,2}\.|[^\W\d_]+)\s*(?:\d{4})?(?!\s*(?:bis|-|–|\d))", re.IGNORECASE
)
_VERB = re.compile(
    r"\b(?:Sie|Ihnen|wir|wird|wurden?|werden|ist|sind|haben|hat|erfolgt|liegt|fehlt|beträgt)\b"
)
_SENTENCE = re.compile(rf"{_VERB.pattern}|[.,;:]\s*$")
#: What a municipality charges a fee for, by the service's name.
_SERVICES = (
    r"abfall|stra(?:ß|ss)enreinig|winterdienst|(?:ab|schmutz|niederschlags|regen)wasser|entwässer|kanalbenutz"
)
#: Fees, dues and other local taxes, which follow a Land's KAG, also by the service's name ("Müllabfuhr",
#: "Straßenreinigung") — named in the heading or decided beside the tax ("Abfallgebühren 148,60 €", "Hundesteuer
#: 96 €"), not a reminder's fee; and another decision's heading ("Hundesteuerbescheid …", "Bescheid über …"; a
#: letterhead's row "Bescheid vom" is none).
_FEES = re.compile(
    r"gebühr|abgabe|beitr[aä]g|\b(?!grund|gewerbe|real|jahres|gesamt)\w+steuer\b|müll(?!er)|" + _SERVICES,
    re.IGNORECASE,
)
_REMINDER_FEE = re.compile(r"mahn|säumnis|rücklast", re.IGNORECASE)
_AMOUNT = re.compile(r"\d,\d{2}\b|\d\s*(?:€|(?:eur|euro)\b)|(?:€|\beur)\s*\d", re.IGNORECASE)
_DECISION_HEADING = re.compile(
    r"^\s*(?!bescheid\s*(?:$|:|vom\b|-?\s*nr\b|-?\s*nummer|-?\s*datum))\w*(?:bescheid|festsetzung|heranziehung|veranlagung)\b",
    re.IGNORECASE,
)
#: A fee, a due or another local tax by its own name ("Abfallgebühren", "Grundbesitzabgaben", "Hundesteuerbescheid",
#: "Winterdienst", "Grundsteuer und Gebühren") — not the general words every notice of the Grundsteuer may hold: the
#: "öffentliche Abgaben" whose payment an objection doesn't stop, the "Abgabenordnung", an office for "Steuern und
#: Abgaben", the costs of an objection or a reminder, or a tax the tax office decides.
_OTHER_DUE = re.compile(
    r"\b(?!widerspruch|verfahren|mahn|säumnis|rücklast|zustell)\w+(?:gebühr(?:en)?|abgaben?|beitr(?:ag|ags|äge|ägen))\b"
    r"|(?:gebühren|abgaben|beitrags)-?bescheid"
    r"|\b(?!grund|gewerbe|real|jahres|gesamt|einkommen|körperschaft|umsatz|mehrwert|lohn)\w+steuer(?:bescheid\w*)?\b"
    r"|müll(?:abfuhr|entsorgung|beseitigung)?\b|"
    + _SERVICES
    + r"|(?:grund|gewerbe)steuer(?:\s+[ab])?(?:\s*[,/]|\s+und|\s+sowie)\s+(?:\w+\s+){0,2}(?:gebühr|abgabe|beitr[aä]g)",
    re.IGNORECASE,
)
_FEE_ROW = re.compile(r"^\s*gebühr(?:en)?\b", re.IGNORECASE)
#: What a notice sets in one sentence, up to its "fest": "setzen wir die Grundsteuer B und die Abfallgebühren wie folgt
#: fest", "die Grundsteuer B und die Abfallgebühren werden wie folgt festgesetzt".
_SETS = re.compile(
    r"(?:\bsetz(?:en\s+wir|e\s+ich)\b|(?:grund|gewerbe)steuer(?:\s+[ab])?(?:\s*,|\s+und|\s+sowie)\s)"
    r"(?:[^.;!?]|\.(?!\s+(?-i:[A-ZÄÖÜ]))){0,300}?\bfest(?:gesetzt)?\b",
    re.IGNORECASE,
)
#: Where a letter's own text starts: its greeting, to a woman or a man, in German or English, matched at the start of
#: a line without its indent. The one pattern for it: a copy that knew "Sehr geehrte" but not "Sehr geehrter" read a
#: letter to a man on into its text as if that were still its address block.
SALUTATION = re.compile(r"(?:sehr\s+geehrte[nrs]?|guten\s+tag|hallo|hello|liebe[rs]?|dear)\b", re.IGNORECASE)
#: How many lines a letter's head takes at most without one.
_HEAD_LINES = 40


def _head(lines: list[str]) -> list[str]:
    """The letter's lines above its salutation (:data:`SALUTATION`, :data:`_HEAD_LINES`)."""
    ends = (at for at, line in enumerate(lines) if SALUTATION.match(line.lstrip()))
    top = next(ends, min(len(lines), _HEAD_LINES))
    return lines[:top]


def _decides(text: str, due: Callable[[str], object]) -> bool:
    """Whether a letter decides a ``due`` (a line's test): it gives one with its amount, on its line or the next one
    ("Hundesteuer für einen Hund", then "96,00 €" — not the Grundsteuer's, nor below a whole sentence), or sets one
    (:data:`_SETS`)."""
    lines = [line.strip() for line in text.splitlines() if line.strip() and not _REMINDER_FEE.search(line)]
    return any(
        due(line)
        and (
            _AMOUNT.search(line)
            or (
                _AMOUNT.search(below)
                and not _REALSTEUER.search(below)
                and not (line.endswith(".") and _VERB.search(line))
            )
        )
        for line, below in pairwise([*lines, ""])
    ) or any(due(said) for said in _SETS.findall(text))


def decides_other_dues(text: str) -> bool:
    """Whether a letter decides a fee, a due or another local tax by its own name (:data:`_OTHER_DUE`), alone or
    beside a Grundsteuer or Gewerbesteuer: its head names one, not in a sentence ("Bescheid über Grundbesitzabgaben",
    "Grundsteuer und Müllabfuhr 2027"), or it gives one with its amount ("Straßenreinigungsgebühr 41,60 €") or sets one
    (:func:`_decides`). Such dues follow the Land's KAG, so the earlier date counts for them
    (:func:`scope_for_party_kind`)."""
    lines = [line for line in text.splitlines() if not _REMINDER_FEE.search(line)]
    return any(_OTHER_DUE.search(line) and not _VERB.search(line) for line in _head(lines)) or _decides(
        text, lambda line: _OTHER_DUE.search(line) or _FEE_ROW.match(line)
    )


def _decides_realsteuer(text: str) -> bool:
    """Whether the letter's own heading decides a Grundsteuer or Gewerbesteuer (:data:`_REALSTEUER_HEADING`), and
    nothing else is decided with it.

    The heading starts a block of the letter's head, above the salutation: never a line inside a paragraph, where a
    sentence was wrapped ("… außerdem der⏎Grundsteuerbescheid 2027 zu") or a list goes on, nor one that a list's
    "Es fehlen:" leads to. A fee, a due, another local tax or another decision named in the head from there on, another
    decision's heading above it, or such a due decided anywhere in the letter (:func:`_decides`): the Land's KAG may
    count, so the earlier date does."""
    lines = text.splitlines()
    head = _head(lines)
    for at, line in enumerate(head):
        if not _REALSTEUER_HEADING.match(line) or (at and head[at - 1].strip()):
            continue
        above = [before for before in head[:at] if before.strip()]
        if above and above[-1].rstrip().endswith((":", ",")):
            continue
        rest = head[at + 1 :]
        if _ANOTHER_NOTICE.search(" ".join((line, *rest[:1]))) or _SENTENCE.search(line):
            continue
        return not (
            _FEES.search(line)
            or any(_FEES.search(other) for other in rest)
            or any(
                _DECISION_HEADING.match(other) and not _REALSTEUER_HEADING.match(other)
                for other in (*above, *rest)
            )
            or _decides(text, _FEES.search)
        )
    return False


#: The AO's provisions on notification named anywhere in a letter: "Maßgeblich für die Bekanntgabe ist § 122 Abs. 2 Nr. 1
#: der Abgabenordnung", "(§ 122a Abs. 4 AO)".
_AO_NOTIFICATION = re.compile(r"§+\s*122a?\b[^§;!?]{0,40}?(?:(?-i:\bAO\b)|\babgabenordnung\b)", re.IGNORECASE)


def notified_under_ao(text: str, legal_bases: Iterable[str] = (), *, remedy_text: str = "") -> bool:
    """Whether an authority's letter itself says that the AO governs its notification, whatever part of its remedy
    section the reading quotes: its ``text`` names § 122 or § 122a AO (:data:`_AO_NOTIFICATION`) or its heading decides
    a Realsteuer (:func:`_decides_realsteuer`; § 1 Abs. 2 Nr. 3 AO) and its remedy notice (``remedy_text``) names no
    other due (:data:`_OTHER_DUE`), or the law the reading names for an objection's period (``legal_bases``) is the
    AO's (:func:`_under_ao`)."""
    return (
        bool(_AO_NOTIFICATION.search(text))
        or (_decides_realsteuer(text) and not _OTHER_DUE.search(remedy_text))
        or any(_under_ao(basis) for basis in legal_bases)
    )


#: Federal authorities (*Bundesbehörden*): a Bundesamt (the Bundesamt für Migration und Flüchtlinge, für Justiz, für
#: Kartographie …, the Kraftfahrt-, Luftfahrt-, Eisenbahn- and Umweltbundesamt), a Bundesanstalt, a Bundesinstitut, a
#: Bundesstelle, a federal ministry, the Bundesverwaltungsamt, the Bundeskartellamt, the Bundesnetzagentur, the
#: Bundespolizei, the Bundeswehr's offices, a Bundeszentrale, the Bundeskriminalamt; or one of their usual
#: abbreviations. They apply the federal VwVfG (§ 1 Abs. 1 Nr. 1 VwVfG), whose § 41 Abs. 2 counts the 4th day for items
#: posted from 1 January 2025, in whatever Land they sit. The Bundesagentur für Arbeit and the Deutsche
#: Rentenversicherung Bund decide under social law (:data:`_SOCIAL_SENDER`), the Bundeszentralamt für Steuern under
#: tax law (:data:`_TAX_AUTHORITY`): both are checked first. Not a federal court (a *Bundesgericht*, the
#: Bundesfinanzhof), which serves its letters formally, nor the "Bundesstadt Bonn", a town.
_FEDERAL_AUTHORITY = re.compile(
    r"bundesamt|bundesanstalt|bundesministerium|bundesverwaltungsamt|bundeskartellamt|bundesnetzagentur|"
    r"bundespolizei|bundeswehr|bundeszentrale\b|bundeskriminalamt|bundesinstitut|bundesstelle\b|"
    r"(?-i:\b(?:BAMF|BAFA|BNetzA|BaFin|BfJ|KBA)\b)",
    re.IGNORECASE,
)

#: Party kinds that are never a German authority. ``other`` (the kind of an unknown sender) is not
#: one of them, nor are the kinds with a delivery law.
PRIVATE_KINDS: frozenset[str] = frozenset(
    {
        "insurer",
        "bank",
        "landlord",
        "employer",
        "utility",
        "telecom",
        "retailer",
        "doctor",
        "gym",
        "transport",
        "person",
        "company",
    }
)

#: Private kinds a public body may be filed as: a municipal utility (a Stadtwerk's or Zweckverband's
#: Gebührenbescheid), a statutory insurer whose name gives no sign, a civil servant's Dienstherr as an
#: ``employer``, any ``company``. For them that the sender is no authority is only inferred, so a late
#: arrival never makes a date later than deemed delivery would (``private_sender_late_arrival``,
#: :func:`ordnung.rules.deadlines.may_be_public`). A gym, a landlord, a bank or a shop issues no
#: Bescheid: its letter counts from the day it arrived, unless the period's own words name one.
MAY_BE_PUBLIC_KINDS: frozenset[str] = frozenset({"company", "insurer", "utility", "employer"})

#: *Einspruch*, *Widerspruch* and *Klage* lie against an administrative act (a tax office or a statutory
#: health insurer filed as ``company`` or ``insurer``) but also in private law: a tenant's Widerspruch
#: (§ 574 BGB), an insurance contract's (§ 5 VVG), the Kündigungsschutzklage against an employer
#: (§ 4 KSchG), the Einspruch against a court's Vollstreckungsbescheid (§ 700 ZPO) — and firms such as
#: private parking operators call their own complaint window an "Einspruch". A sender filed as private
#: that names one is in doubt: it shows an authority's decision only with a remedy notice that says so
#: (:data:`_ADMINISTRATIVE_ROUTE`); otherwise the period runs from arrival — for a sender of a kind a
#: public body may be filed as (:data:`MAY_BE_PUBLIC_KINDS`), never later than an authority's letter
#: would count as delivered: the earlier start in either reading.
_ROUTE_REMEDIES = frozenset({"einspruch", "widerspruch", "klage"})
#: Words that show an administrative act: an administrative, social or finance court or the codes they
#: apply, a *Bekanntgabe* or a *Verwaltungsakt*, or a *Bescheid* as the decision it names — a compound
#: (*Gebührenbescheid*, *Widerspruchsbescheid*; not a court's Mahn- or Vollstreckungsbescheid), "diesen
#: Bescheid", "Ihren Bescheid", "Bescheid vom …". Not the everyday "Bescheid geben / sagen / wissen" (let
#: someone know) or "wie bereits bekanntgegeben" (as announced), which any firm writes. Private law says
#: *Zugang*, and its courts are the Amts-, Land- and Arbeitsgericht.
_ADMINISTRATIVE_ROUTE = re.compile(
    r"verwaltungsgericht|sozialgericht|finanzgericht|(?-i:\b(?:VwGO|SGG|FGO|AO|SGB|VwVfG)\b)|"
    r"(?<=\w)(?<!mahn)(?<!vollstreckungs)(?<!un)bescheid(?:e?s|en?)?\b|"
    r"(?:\b(?:diese[nmrs]?|den|der|dem|des)|(?-i:\bIhr(?:e[nmrs])?))\s+bescheid(?:e?s|e)?\b|"
    r"\bbescheid(?:e?s)?\s+vom\b|bekanntgabe|verwaltungsakt",
    re.IGNORECASE,
)


def shows_administrative_act(text: str | None) -> bool:
    """Whether ``text`` (a remedy notice, a period's own sentence) names an administrative route
    (:data:`_ADMINISTRATIVE_ROUTE`). A remedy notice that does makes an *Einspruch*, *Widerspruch* or
    *Klage* an authority's (:func:`is_private_sender`); a period's own words only show that the sender
    may be one (:func:`ordnung.rules.deadlines.may_be_public`) — a firm too may write "Bekanntgabe"."""
    return bool(text and _ADMINISTRATIVE_ROUTE.search(text))


def scope_for_party_kind(
    kind: str | None,
    *,
    name: str | None = None,
    remedy_type: str | None = None,
    remedy_text: str | None = None,
    under_ao: bool | None = None,
) -> DeliveryScope | None:
    """Delivery scope for a sender (``Party.kind``, ``Party.name``), or ``None`` if not an authority.

    ``tax_office`` → ``ao``; ``health_insurer`` → ``sgbx``; ``immigration_office``, ``authority``,
    ``university`` and ``public_broadcaster`` → ``vwvfg``. A sender filed as an ``authority`` (or a
    ``university``, ``insurer``, ``company``, ``other``) is refined by its name and the letter's remedy
    notice, in this order:
    the Familienkasse → ``ao`` when the remedy is an *Einspruch*, otherwise ``sgbx``; job centres, pension,
    care and accident insurance, statutory health insurers (a "Krankenkasse", or by their brand: AOK, Die
    Techniker, BARMER, DAK, IKK, BKK …), social welfare and the § 68 SGB I benefit offices, or a notice
    naming the Sozialgericht or the SGB → ``sgbx``; a tax authority by its name (a Finanzamt, a Hauptzollamt,
    the Bundeszentralamt für Steuern, a town's Steueramt: :data:`_TAX_AUTHORITY`) → ``ao``. A sender that may
    be an authority (an ``authority``, ``university`` or ``other`` one, or one of no kind) is refined
    further: a Grundsteuer or Gewerbesteuer in its name or notice (:data:`_REALSTEUER`, § 1 Abs. 2 AO; for an
    ``other`` sender only one the notice decides, :data:`_REALSTEUER_DECIDED` — a Hausverwaltung passes the
    Grundsteuer on), a notice under the AO (§ 347 or § 355 AO or of the Abgabenordnung, the Abgabenordnung as the
    remedy's law, the finance court: :func:`_under_ao`), an ``authority``'s letter that itself puts its notification
    under the AO (``under_ao``: :func:`notified_under_ao`) or an *Einspruch* to a tax authority → ``ao``; a federal
    authority (:data:`_FEDERAL_AUTHORITY`) → ``vwvfg``.
    A Grundsteuer or Gewerbesteuer in the name or the notice doesn't count where a fee, a due or another local tax is
    decided beside it — the notice names one (:data:`_OTHER_DUE`), or the letter decides one (``under_ao`` is ``False``,
    not ``None``: :func:`decides_other_dues`): the Land's KAG may govern, so the earlier date of a general authority does.
    A sender filed as an ``insurer`` or a ``company`` is not made an authority by a notice it quotes (a tax
    adviser's letter naming the Einspruch to the Finanzamt), a Grundsteuer in its name (a firm that files
    Grundsteuer returns) nor a federal name (the Bundesanstalt für Immobilienaufgaben letting a flat under
    private law).
    """
    if kind in _REFINABLE_KINDS or kind is None:
        sender = name or ""
        notice = remedy_text or ""
        if _FAMILY_BENEFITS_OFFICE.search(sender):
            return "ao" if remedy_type == "einspruch" else "sgbx"
        if _SOCIAL_SENDER.search(sender) or _SOCIAL_REMEDY.search(notice):
            return "sgbx"
        if _TAX_AUTHORITY.search(sender):
            return "ao"
        if kind not in PRIVATE_KINDS:
            realsteuer = _REALSTEUER.search(sender) or (
                _REALSTEUER if kind in ("authority", None) else _REALSTEUER_DECIDED
            ).search(notice)
            if (
                (realsteuer and under_ao is not False and not _OTHER_DUE.search(notice))
                or _under_ao(notice)
                or (under_ao and kind == "authority")
                or (remedy_type == "einspruch" and _TAX_AUTHORITY.search(notice))
            ):
                return "ao"
            if _FEDERAL_AUTHORITY.search(sender):
                return "vwvfg"
    return _SCOPE_BY_PARTY_KIND.get(kind) if kind else None


def is_federal_authority(name: str | None, *, scope: DeliveryScope | None) -> bool:
    """Whether a sender is a federal authority, whose letters follow the federal VwVfG wherever it sits (§ 1 Abs. 1
    Nr. 1 VwVfG): a general authority (``scope`` ``vwvfg``, :func:`scope_for_party_kind`) whose ``name`` names one
    (:data:`_FEDERAL_AUTHORITY`). Its letter counts as delivered on the 4th day from 1 January 2025, with no
    doubt about a Land (:func:`resolve_delivery`)."""
    return scope == "vwvfg" and bool(name and _FEDERAL_AUTHORITY.search(name))


def is_private_sender(
    kind: str | None,
    *,
    scope: DeliveryScope | None,
    remedy_type: str | None = None,
    remedy_text: str | None = None,
) -> bool:
    """Whether a letter's sender is known not to be a German authority, so no deemed delivery applies.

    Deemed delivery (§ 122 AO, § 41 VwVfG, § 37 SGB X) is a rule for authorities' letters; a letter
    from a company, a landlord, a bank or an employer takes effect when it arrives (§ 130 Abs. 1 BGB).
    True only for a :data:`PRIVATE_KINDS` sender that ``scope`` (:func:`scope_for_party_kind`, from
    its kind, name and remedy notice) does not make an authority and whose letter shows no
    administrative act: it names an *Einspruch*, *Widerspruch* or *Klage* only without a remedy
    notice (``remedy_text``) naming an administrative route — an employer's letter naming the
    Kündigungsschutzklage, or a parking firm's "Einspruch" window, stays private. An unknown sender
    (``None``, ``other``) is not known to be private: it keeps the earliest plausible deemed delivery.
    A period whose own words show an administrative act still counts from arrival, but a late arrival
    never makes its date later than deemed delivery would (:func:`ordnung.rules.deadlines.may_be_public`).
    """
    if scope is not None or kind not in PRIVATE_KINDS:
        return False
    return remedy_type not in _ROUTE_REMEDIES or not shows_administrative_act(remedy_text)


def fiction_days(posted: date) -> int:
    """4 for items posted from 1 January 2025 (PostModG), 3 before."""
    return 4 if posted >= FOUR_DAY_RULE_FROM else 3


@dataclass(frozen=True)
class Delivery:
    """Result of :func:`resolve_delivery`: the deemed delivery day and how it was found."""

    day: date
    raw_day: date
    steps: list[ComputationStep]
    uncertainty: str | None = None
    #: In BW, BY and MV after their switch: the Land and the day a letter of an older matter counts as delivered.
    older_matter: tuple[str, date] | None = None
    #: … and when the letter shows that its matter began before the switch, so that day itself was counted: the Land
    #: and the 4th day, which counts if the matter began later.
    newer_matter: tuple[str, date] | None = None
    #: A general authority's letter whose Land isn't known, counted with the 4th day (:func:`resolve_delivery`): the
    #: 3rd day, on which it counts as delivered if the authority is in Hessen or the Saarland.
    third_day: date | None = None
    #: The letter itself says that the 3rd day counts and it was counted, where the law counts the 4th or the sender's
    #: Land may (:func:`resolve_delivery`): the 4th day, for the note.
    fourth_day: date | None = None


def _brandenburg_email(
    posted: date, fiction: date, arrived: date | None, land: str | None
) -> tuple[str, str | None]:
    """The step label, and the note when the arrival day isn't known, for an e-mailed decision of a Brandenburg
    authority, which counts from the day it arrived (§ 7 VwVfGBbg): at the earliest the day it was sent. Without the
    sender's Land (``land`` None) it may be one: counted the same way, with :data:`LAND_EMAIL_UNCONFIRMED`."""
    told = arrived is not None and arrived >= posted
    if land is None:
        if told:
            label = "Counted from the day you said it arrived (in Brandenburg an e-mailed decision counts from that day)"
        else:
            label = "Counted from the day it was sent (in Brandenburg an e-mailed decision counts from the day it arrived)"
        return f"{label}: {fmt_date(max(arrived or posted, posted))}", LAND_EMAIL_UNCONFIRMED
    if arrived is not None and arrived >= posted:
        return f"Counts as delivered on the day it arrived (§ 7 VwVfGBbg): {fmt_date(arrived)}", None
    label = (
        "Counts as delivered on the day it arrived (§ 7 VwVfGBbg) — at the earliest the day it was sent: "
        f"{fmt_date(posted)}"
    )
    if arrived is not None:
        return label, None
    return label, (
        "In Brandenburg an e-mailed decision counts from the day it arrived when that can be shown (§ 7 VwVfGBbg), "
        f"so we counted from the day it was sent, {fmt_date(posted)}, the earliest it can have arrived. If the "
        f"authority can't show when it arrived, it counts as delivered on {fmt_date(fiction)}, "
        f"{(fiction - posted).days} days after it was sent, and the deadline may be later too."
    )


def fourth_day_law(scope: DeliveryScope | None, channel: DeliveryChannel, land: str | None) -> str:
    """The provision by which a letter counts as delivered on the 4th day: the tax or the social law's for the way it was
    sent, else a general authority's — Schleswig-Holstein's own (§ 110 Abs. 2 LVwG) for ``land`` SH (pass no Land for a
    federal authority), § 41 Abs. 2 of the federal VwVfG or its Land's."""
    if scope in ("ao", "sgbx"):
        return _FOURTH_DAY_LAW[(scope, channel)]
    return "§ 110 Abs. 2 LVwG" if land == "SH" else "§ 41 Abs. 2 VwVfG"


def _step(label: str, d: date, rule_id: str) -> ComputationStep:
    return ComputationStep(
        label=label, date=d.isoformat(), rule_id=rule_id, citation=catalog.citation(rule_id)
    )


def resolve_delivery(
    posted: date,
    *,
    scope: DeliveryScope | None,
    channel: DeliveryChannel = "post",
    region: str | None = None,
    abroad: bool = False,
    arrived: date | None = None,
    federal: bool = False,
    may_be_in: Collection[str] = (),
    begun: date | None = None,
    begun_last: date | None = None,
    states_third_day: ThirdDayStated = False,
) -> Delivery:
    """Deemed delivery day with explanation steps; ``scope=None`` means the sender type is unknown.

    For an unknown scope the conservative variant is used: the day is not moved off weekends. A federal
    authority's letter (``federal``, :func:`is_federal_authority`) counts the federal VwVfG's day, the 4th from
    1 January 2025, whatever its Land (§ 1 Abs. 1 Nr. 1, § 41 Abs. 2 VwVfG). For other general authorities (and
    unknown senders) the Land's own day counts: the 4th from its switch (:data:`VWVFG_FOUR_DAY_FROM`), the 3rd
    before it and in Hessen (:data:`VWVFG_THREE_DAYS`); for the Saarland the earlier 3rd day, and ``uncertainty``
    says why (SPEC § 21). For an unknown Land the 4th day, the rule of federal law and of every Land but Hessen and
    the Saarland, and ``third_day`` gives the 3rd, which counts there (the caller's note says so); but the 3rd day
    itself, with ``uncertainty``, when the letter gives a sign that the authority may be in one of them
    (``may_be_in``: Länder codes, such as :func:`ordnung.rules.postcodes.land_signs` reads, and the person's own
    Land) or it was posted before Hamburg, the last Land to switch, counted the 4th (:data:`ALL_SWITCHED`). In
    Baden-Württemberg, Bavaria and Mecklenburg-Vorpommern after their switch the 4th day counts, and
    ``older_matter`` gives the 3rd, which a matter begun before the switch keeps (:data:`VWVFG_OLD_PROCEDURES`) —
    and the 3rd day itself counts, ``newer_matter`` giving the 4th, when the letter gives a day its matter had
    ``begun`` by (an application's, a hearing's or an objection's:
    :func:`ordnung.ingest.stated_days.matter_begun_days`) before that switch.
    ``states_third_day``: the letter itself says it counts as delivered on the 3rd day after posting
    (:func:`ordnung.ingest.stated_days.states_third_day`): that day counts wherever the 4th would, under any law —
    never later than the letter's own words — and ``fourth_day`` gives the 4th for the note; where the law's own 3rd day
    counts, for a matter the letter dates before its Land's switch too, the letter only confirms it (no doubt is left) —
    unless the letter also gives a start from after the switch (``begun_last``, the latest): then which of them began this
    matter stays open. Said only for one way of sending (``"post"``, ``"electronic"``), it counts only for that ``channel``.
    A letter that states the 4th day where the 3rd counts changes nothing: it is never a reason for a later date. Portal
    provision (``channel="portal"``) by a general authority or an unknown sender counts from the day
    after download (§ 41 Abs. 2a VwVfG), taking ``posted`` — the day it was made available — as the
    earliest download; tax (§ 122a Abs. 4 AO) and social-law portals (§ 37 Abs. 2a SGB X) use the 4th day.
    ``region`` is the sender's Land for general authorities; for tax letters it decides which
    holidays move the deemed day (pass it only when it applies at the recipient's place too). An e-mailed
    decision of a Brandenburg authority counts from the day it arrived (§ 7 VwVfGBbg): ``arrived``, the day the
    person confirmed, when it is before the 4th day, else the day it was sent, with a note that says so — and so
    does one whose authority's Land isn't known (:data:`LAND_EMAIL_UNCONFIRMED`).
    """
    uncertainty: str | None = None
    older: tuple[str, date] | None = None
    newer: tuple[str, date] | None = None
    by_law = ""
    third: date | None = None
    fourth: date | None = None
    federal = federal and scope == "vwvfg"
    if scope == "ao" and abroad:
        raw = add_months(posted, 1)
        rule_id = "ao_122_2_2"
        label = f"Sent abroad: counts as delivered one month after posting, on {fmt_date(raw)}"
    elif scope in ("vwvfg", None) and channel == "portal":
        # § 41 Abs. 2a VwVfG: the day after download; the earliest download is the day of provision.
        raw = posted + timedelta(days=1)
        rule_id = "vwvfg_41_2a"
        label = f"Counts as delivered the day after it was downloaded — at the earliest {fmt_date(raw)}"
    else:
        days = fiction_days(posted)
        rule_id = _RULE_BY_SCOPE_CHANNEL[(scope, channel)] if scope else "delivery_scope_unknown"
        land = calendar_de.normalize_region(region)
        land_from = VWVFG_FOUR_DAY_FROM.get(land or "")
        if days == 4 and scope in (None, "vwvfg") and not federal:
            if land in VWVFG_THREE_DAYS or (land_from is not None and posted < land_from):
                days, rule_id = 3, "vwvfg_land_days"  # the Land's own law: HE; HH and BW before their day
            elif land is None and posted >= ALL_SWITCHED and not MAY_COUNT_THREE_DAYS & set(may_be_in):
                third = posted + timedelta(days=3)  # counted: the 4th; for the note: HE's and SL's 3rd
            elif land_from is None:
                # SL; or the Land unknown, and a sign of HE or SL, or posted before HH's switch
                days, rule_id, uncertainty = 3, "vwvfg_land_days", LAND_DAYS_UNCONFIRMED
            elif land in VWVFG_OLD_PROCEDURES:
                if begun is not None and begun < land_from:  # a matter begun before: the old law's day
                    newer = (land, posted + timedelta(days=4))
                    days, rule_id = 3, "vwvfg_land_days"
                    by_law = f" (the old rule, for a matter begun by {fmt_date(begun)}: {VWVFG_OLD_PROCEDURES[land][0]})"
                else:
                    older = (land, posted + timedelta(days=3))
        stated = states_third_day in (True, "post" if channel == "post" else "electronic")
        if stated and (days == 4 or uncertainty is not None):
            # the letter's own words: the 3rd day, the earlier one, under any law; the note names the 4th's deadline
            fourth, older, third, uncertainty = posted + timedelta(days=4), None, None, None
            days, by_law = 3, " (as the letter itself says)"
            if scope in (None, "vwvfg") and not federal:
                rule_id = "vwvfg_land_days"
        elif stated and (begun_last is None or land_from is None or begun_last < land_from):
            newer = None  # the day the letter gives for the start of its matter, and its own words: no doubt is left
        raw = posted + timedelta(days=days)
        what = {"post": "posting", "electronic": "sending", "portal": "being made available"}[channel]
        whose = "A federal authority's letter counts" if federal else "Counts"
        label = f"{whose} as delivered on the {_ORDINAL[days]} day after {what}{by_law}: {fmt_date(raw)}"
        # § 7 VwVfGBbg: an e-mailed decision that arrived before the 4th day counts from the day it arrived — and
        # without the sender's Land it may be Brandenburg's
        earliest = posted if arrived is None else max(arrived, posted)
        brandenburg = land in (None, "BB") and not federal
        if scope in (None, "vwvfg") and channel == "electronic" and brandenburg and earliest < raw:
            label, uncertainty = _brandenburg_email(posted, raw, arrived, land)
            raw, rule_id, third, fourth = earliest, "vwvfg_bb_7", None, None
    steps = [_step(label, raw, rule_id)]
    if scope == "ao":
        day = calendar_de.next_business_day(raw, region)
        if day != raw:
            why = reason_phrase(calendar_de.day_kind(raw, region))
            steps.append(
                _step(
                    f"{fmt_date(raw)} is {why}, so delivery moves to {fmt_date(day)}",
                    day,
                    "ao_fiction_shift",
                )
            )
        moved = calendar_de.next_business_day(fourth, region) if fourth else None
        return Delivery(day=day, raw_day=raw, steps=steps, fourth_day=moved)
    if not calendar_de.is_business_day(raw, region):
        kind = f"{_SCOPE_LABEL[scope]} letters" if scope else "letters from this kind of sender"
        steps.append(
            _step(
                f"For {kind} this day does not move, even though it is "
                f"{reason_phrase(calendar_de.day_kind(raw, region))}",
                raw,
                rule_id,
            )
        )
    return Delivery(
        day=raw,
        raw_day=raw,
        steps=steps,
        uncertainty=uncertainty,
        older_matter=older,
        newer_matter=newer,
        third_day=third,
        fourth_day=fourth,
    )


def deemed_delivery(
    posted: date,
    *,
    scope: DeliveryScope,
    channel: DeliveryChannel = "post",
    region: str | None = None,
    abroad: bool = False,
) -> tuple[date, list[ComputationStep]]:
    """Day a letter from an authority legally counts as delivered, with explanation steps.

    ``posted`` is the day it was posted, sent or made available (the letter's date is the
    conservative stand-in). ``region`` is the recipient's Land for the tax-law weekend/holiday shift
    (``None`` → nationwide holidays only). ``abroad`` only changes tax letters (one month,
    § 122 Abs. 2 Nr. 2 AO); for other senders there is no statutory rule for letters sent abroad, so
    the domestic count is used as an estimate.
    """
    result = resolve_delivery(posted, scope=scope, channel=channel, region=region, abroad=abroad)
    return result.day, result.steps
