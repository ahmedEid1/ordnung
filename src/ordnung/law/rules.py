"""The deadlines German law sets, as data. A new rule is a new entry here, with its name in ``RuleId``.

Checked against the statutes on gesetze-im-internet.de on 23 December 2026.
"""

import re
from dataclasses import dataclass
from typing import Literal, NamedTuple, get_args

from .calendar import Unit

_BOOKS = {
    "AO": "ao_1977", "BEEG": "beeg", "BGB": "bgb", "EnWG": "enwg_2005", "FGO": "fgo", "KSchG": "kschg",
    "OWiG": "owig_1968", "SGB III": "sgb_3", "SGB X": "sgb_10", "SGG": "sgg", "StPO": "stpo", "TKG": "tkg_2021",
    "TzBfG": "tzbfg", "VVG": "vvg_2008", "VwGO": "vwgo", "VwVfG": "vwvfg", "WEG": "woeigg", "ZPO": "zpo",
}  # fmt: skip
# A section and the statute it belongs to, with nothing but its parts in between: "§ 122 (2) AO", "§§ 58 Abs. 2 VwGO"
# A state's own version ("VwVfG NRW") and a regulation ("VVG-InfoV") are other laws and get no link.
_CITATION = re.compile(rf"§\s?(\d+(?:\s?[a-z]\b(?![.)]))?)\b[\d\s,.()a-zAHNS]*?\s({'|'.join(_BOOKS)})\b(?!-|\s[A-Z])")


@dataclass(frozen=True)
class Law:
    """A section of a statute, and where to read it if the statute is in the list above."""

    name: str
    url: str | None


def law(name: str) -> Law:
    """``law("§ 122 (2) AO")``: the citation with its link to the official text."""
    found = _CITATION.search(name)
    if found is None:
        return Law(name, None)
    section = "".join(found[1].split())
    return Law(name, f"https://www.gesetze-im-internet.de/{_BOOKS[found[2]]}/__{section}.html")


_WEEKEND = law("§ 193 BGB")


class Period(NamedTuple):
    amount: int
    unit: Unit


CountsFrom = Literal[
    "posted_tax",  # an authority's letter, deemed delivered some days after posting; tax law
    "posted_social",  # … social law
    "posted_authority",  # … any other authority
    "delivered",  # the day it was formally served or reached the mailbox
    "event",  # another day the letter names
    "back_from_event",  # counted backwards: before an event starts
    "back_from_end",  # counted backwards: before the end of a contract's last day
]

RuleId = Literal[
    "tax_objection", "tax_court_action", "social_objection", "social_court_action", "authority_objection",
    "authority_court_action", "fine_objection", "penal_order_objection",
    "payment_order_objection", "enforcement_order_objection", "dismissal_court_action", "fixed_term_court_action",
    "register_as_job_seeking", "rent_increase_consent", "landlord_notice_objection", "service_charges_objection",
    "account_seized", "withdrawal", "inheritance_renunciation", "energy_price_exit", "phone_price_exit",
    "insurance_price_exit", "other_law", "printed_date", "letter_period", "letter_period_before", "contract_notice",
]  # fmt: skip


@dataclass(frozen=True)
class Rule:
    use: str  #: when to pick it; Claude reads this
    law: Law | None = None
    counts_from: CountsFrom | None = None  #: None: the letter decides
    period: Period | None = None  #: None: the letter decides
    moves: Law | None = _WEEKEND  #: why an end on a weekend or holiday moves on; None: it doesn't
    lead: Period | None = None  #: how long the other side may take, so that much earlier is the last day
    lead_law: Law | None = None
    advice: str | None = None


_ARRIVED = "What you send must have arrived by this day; the postmark doesn't count."
_COURT = "This is a court deadline: if you miss it, you usually lose the right. Get legal advice in time. " + _ARRIVED

RULES: dict[RuleId, Rule] = {
    # Decisions of authorities: one month from the day the letter counts as delivered
    "tax_objection": Rule(
        "Einspruch against a decision under tax law: Finanzamt, Hauptzollamt, Familienkasse for Kindergeld.",
        law("§ 355 (1) AO"),
        "posted_tax",
        Period(1, "months"),
        moves=law("§ 108 (3) AO"),
        advice=_ARRIVED,
    ),
    "tax_court_action": Rule(
        "Klage to the Finanzgericht, after an Einspruchsentscheidung.",
        law("§ 47 (1) FGO"),
        "posted_tax",
        Period(1, "months"),
        moves=law("§ 222 (2) ZPO"),
        advice=_COURT,
    ),
    "social_objection": Rule(
        "Widerspruch against a Krankenkasse, Jobcenter, Agentur für Arbeit, pension, care or accident insurance, "
        "Sozialamt, Versorgungsamt, Elterngeldstelle, or the Familienkasse for Kinderzuschlag.",
        law("§ 84 (1) SGG"),
        "posted_social",
        Period(1, "months"),
        moves=law("§ 26 (3) SGB X"),
        advice=_ARRIVED,
    ),
    "social_court_action": Rule(
        "Klage to the Sozialgericht, usually after a Widerspruchsbescheid.",
        law("§ 87 (1) SGG"),
        "posted_social",
        Period(1, "months"),
        moves=law("§ 64 (3) SGG"),
        advice=_COURT,
    ),
    "authority_objection": Rule(
        "Widerspruch against any other authority. counts_from: posted_tax for a town's Grundsteuerbescheid or "
        "Gewerbesteuerbescheid that decides nothing else; posted_social for BAföG, Wohngeld, Unterhaltsvorschuss or a "
        "Jugendamt; posted_authority for all others, such as city, district, immigration office, university, "
        "broadcasting fee (Rundfunkbeitrag), municipal fees and other local taxes.",
        law("§ 70 (1) VwGO"),
        period=Period(1, "months"),
        moves=law("§ 222 (2) ZPO"),
        advice=_ARRIVED,
    ),
    "authority_court_action": Rule(
        "Klage to the Verwaltungsgericht. counts_from: delivered if the letter is a Widerspruchsbescheid, which is "
        "always formally served; otherwise as for authority_objection.",
        law("§ 74 (1) VwGO"),
        period=Period(1, "months"),
        moves=law("§ 222 (2) ZPO"),
        advice=_COURT,
    ),
    # Formally served papers: from the date on the yellow envelope
    "fine_objection": Rule(
        "Einspruch against a Bußgeldbescheid. Not for an Anhörung (hearing form), which sets no legal deadline.",
        law("§ 67 (1) OWiG"),
        "delivered",
        Period(2, "weeks"),
        moves=law("§ 43 (2) StPO"),
        advice=_ARRIVED,
    ),
    "penal_order_objection": Rule(
        "Einspruch against a Strafbefehl.",
        law("§ 410 (1) StPO"),
        "delivered",
        Period(2, "weeks"),
        moves=law("§ 43 (2) StPO"),
        advice=_COURT,
    ),
    "payment_order_objection": Rule(
        "Widerspruch against a Mahnbescheid from an Amtsgericht (a labour court's: letter_period, one week).",
        law("§ 692 (1) ZPO"),
        "delivered",
        Period(2, "weeks"),
        moves=law("§ 222 (2) ZPO"),
        advice="Even a claim you don't owe becomes enforceable if nobody objects. The form came with the letter. "
        + _ARRIVED,
    ),
    "enforcement_order_objection": Rule(
        "Einspruch against a Vollstreckungsbescheid from an Amtsgericht (a labour court's: letter_period, one week).",
        law("§ 339 (1) ZPO"),
        "delivered",
        Period(2, "weeks"),
        moves=law("§ 222 (2) ZPO"),
        advice=_COURT,
    ),
    # Work
    "dismissal_court_action": Rule(
        "Any Kündigung of the reader's job by the employer, also with an offer of changed terms, even if the letter "
        "names no deadline.",
        law("§ 4 KSchG"),
        "delivered",
        Period(3, "weeks"),
        advice=_COURT,
    ),
    "fixed_term_court_action": Rule(
        "The employer says a fixed-term job ends or won't be renewed, even if the letter names no deadline. "
        "event_date: the job's last day.",
        law("§ 17 TzBfG"),
        "event",
        Period(3, "weeks"),
        advice=_COURT,
    ),
    "register_as_job_seeking": Rule(
        "Every dismissal and every fixed-term job that ends: registering with the Agentur für Arbeit, even if the "
        "letter doesn't mention it. event_date: the job's last day.",
        law("§ 38 (1) SGB III"),
        "back_from_end",
        Period(3, "months"),
        moves=None,
        advice="Registering late can cost a week of unemployment benefit. Online or by phone is enough.",
    ),
    # Home
    "rent_increase_consent": Rule(
        "The landlord asks for consent (Zustimmung) to a higher rent, § 558 BGB, Mietspiegel. Not for index or "
        "graduated rents, modernisation or service charges.",
        law("§ 558b (2) BGB"),
        "delivered",
        Period(2, "end_of_month"),
        advice="You may agree, agree in part, or not answer. Without your consent the rent doesn't rise by itself.",
    ),
    "landlord_notice_objection": Rule(
        "The landlord gives the tenant ordinary notice (Kündigung), even if the letter doesn't mention an objection. "
        "event_date: the tenancy's last day.",
        law("§ 574b (2) BGB"),
        "back_from_end",
        Period(2, "months"),
        moves=None,
        advice="Your objection must have arrived by this day, in writing. A tenants' association can help.",
    ),
    "service_charges_objection": Rule(
        "The tenant received a Betriebskostenabrechnung or Nebenkostenabrechnung (optional for the reader).",
        law("§ 556 (3) BGB"),
        "delivered",
        Period(12, "months"),
        advice=_ARRIVED,
    ),
    # Money, contracts and family
    "account_seized": Rule(
        "A bank says the reader's account is seized (Pfändung), even if the letter names no deadline: until then, "
        "turning it into a P-Konto also protects the money already on it. event_date: the day the bank was served, "
        "if the letter prints it. If not, don't call this: the action is to ask the bank today, without a deadline.",
        law("§ 899 (1) ZPO"),
        "event",
        Period(1, "months"),
        moves=None,
        lead=Period(4, "business_days"),
        lead_law=law("§ 850k (2) ZPO"),
        advice="Ask the bank today. Until the account is changed, you can't use the money.",
    ),
    "withdrawal": Rule(
        "Widerruf of a contract made online, by phone or at the door. event_date: the day of the contract, or the "
        "day the goods arrived.",
        law("§ 355 (2) BGB"),
        "event",
        Period(14, "days"),
        advice="Sending your withdrawal by this day is enough.",
    ),
    "inheritance_renunciation": Rule(
        "A probate court (Nachlassgericht) tells the reader they are an heir.",
        law("§ 1944 (1) BGB"),
        "delivered",
        Period(6, "weeks"),
        advice="The six weeks may have begun earlier: on the day you learned that you inherit. The court must have "
        "your declaration by this day.",
    ),
    "energy_price_exit": Rule(
        "An electricity or gas supplier raises its price (optional for the reader). event_date: the first day of "
        "the new price.",
        law("§ 41 (5) EnWG"),
        "back_from_event",
        Period(0, "days"),
        moves=None,
        advice=_ARRIVED,
    ),
    "phone_price_exit": Rule(
        "A phone, mobile or internet provider raises its price or changes the contract (optional for the reader).",
        law("§ 57 (1) TKG"),
        "delivered",
        Period(3, "months"),
        moves=None,
        advice=_ARRIVED,
    ),
    "insurance_price_exit": Rule(
        "A private insurer raises the premium without more cover (optional for the reader).",
        law("§ 40 (1) VVG"),
        "delivered",
        Period(1, "months"),
        moves=None,
        advice=_ARRIVED,
    ),
    "other_law": Rule(
        "A period set by a law that no rule above covers. Give law, period and counts_from.",
        advice="Ordnung has no rule for this one: Claude named the law and the period, and only the counting is "
        "checked. Read the law or ask for advice before you rely on the date.",
    ),
    # What the letter itself says
    "printed_date": Rule(
        "The letter prints the calendar date itself: a payment date, an appointment, a reply date. event_date: "
        "that date.",
        moves=None,
    ),
    "letter_period": Rule(
        "The letter gives a period instead of a date ('within 14 days of the invoice date', 'innerhalb von zwei "
        "Wochen nach Zugang') and no rule above fits. Give period and counts_from.",
        law("§ 188 BGB"),
    ),
    "letter_period_before": Rule(
        "The letter counts back from an event ('at least two weeks before the course starts'). Give period. "
        "'a day before at the latest' means the day before, so 0 days. event_date: the day of the event.",
        law("§ 188 BGB"),
        "back_from_event",
        moves=None,
    ),
    "contract_notice": Rule(
        "The last day a cancellation must arrive to end a contract at the end of its term (optional for the "
        "reader). Give the notice period as period; event_date: the term's last day.",
        law("§ 130 (1) BGB"),
        "back_from_end",
        moves=None,
        advice=_ARRIVED,
    ),
}

if set(RULES) != set(get_args(RuleId)):
    raise RuntimeError("RULES and RuleId name different rules")
