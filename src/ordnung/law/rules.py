"""The deadlines German law sets, as data. A new rule is a new entry here, with its name in ``RuleId``.

Checked against the statutes on gesetze-im-internet.de on 23 December 2026.
"""

import re
from dataclasses import dataclass
from typing import Literal, NamedTuple, get_args

from .calendar import Unit

_BOOKS = {
    "AO": "ao_1977", "BGB": "bgb", "EnWG": "enwg_2005", "FGO": "fgo", "KSchG": "kschg", "OWiG": "owig_1968",
    "SGB III": "sgb_3", "SGB X": "sgb_10", "SGG": "sgg", "StPO": "stpo", "TKG": "tkg_2021", "TzBfG": "tzbfg",
    "VVG": "vvg_2008", "VwGO": "vwgo", "VwVfG": "vwvfg", "ZPO": "zpo",
}  # fmt: skip


@dataclass(frozen=True)
class Law:
    """A section of a statute, and where to read it."""

    name: str
    url: str


def law(name: str) -> Law:
    """``law("§ 122 (2) AO")``: the citation with its link to the official text."""
    found = re.fullmatch(r"§ (\d+[a-z]?)(?: \([\da-z]+\))? (.+)", name)
    if found is None:
        raise ValueError(f"not a citation: {name}")
    section, book = found.groups()
    return Law(name, f"https://www.gesetze-im-internet.de/{_BOOKS[book]}/__{section}.html")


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
    "tax_objection", "tax_court_action", "town_tax_objection", "social_objection", "social_court_action",
    "benefit_objection", "authority_objection", "authority_court_action", "fine_objection", "penal_order_objection",
    "payment_order_objection", "enforcement_order_objection", "dismissal_court_action", "fixed_term_court_action",
    "register_as_job_seeking", "rent_increase_consent", "landlord_notice_objection", "service_charges_objection",
    "withdrawal", "inheritance_renunciation", "energy_price_exit", "phone_price_exit", "insurance_price_exit",
    "printed_date", "letter_period", "letter_period_before", "contract_notice",
]  # fmt: skip


@dataclass(frozen=True)
class Rule:
    title: str
    use: str  #: when to pick it; Claude reads this
    law: Law | None = None
    counts_from: CountsFrom | None = None  #: None: the letter decides
    period: Period | None = None  #: None: the letter decides
    moves: Law | None = _WEEKEND  #: why an end on a weekend or holiday moves on; None: it doesn't
    advice: str | None = None


_COURT = "This is a court deadline. If you miss it, you usually lose the right. Get legal advice in time."

RULES: dict[RuleId, Rule] = {
    # Decisions of authorities: one month from the day the letter counts as delivered
    "tax_objection": Rule(
        "Objection to a tax decision",
        "Einspruch against a decision under tax law: Finanzamt, Hauptzollamt, Familienkasse for Kindergeld.",
        law("§ 355 (1) AO"),
        "posted_tax",
        Period(1, "months"),
    ),
    "tax_court_action": Rule(
        "Court action in a tax matter",
        "Klage to the Finanzgericht, after an Einspruchsentscheidung.",
        law("§ 47 (1) FGO"),
        "posted_tax",
        Period(1, "months"),
        advice=_COURT,
    ),
    "town_tax_objection": Rule(
        "Objection to property or trade tax",
        "Widerspruch against a town's Grundsteuerbescheid or Gewerbesteuerbescheid that decides nothing else.",
        law("§ 70 (1) VwGO"),
        "posted_tax",
        Period(1, "months"),
    ),
    "social_objection": Rule(
        "Objection to a social-law decision",
        "Widerspruch against a Krankenkasse, Jobcenter, Agentur für Arbeit, pension, care or accident insurance, "
        "Sozialamt, Versorgungsamt, Elterngeldstelle, or the Familienkasse for Kinderzuschlag.",
        law("§ 84 (1) SGG"),
        "posted_social",
        Period(1, "months"),
    ),
    "social_court_action": Rule(
        "Court action in a social-law matter",
        "Klage to the Sozialgericht, usually after a Widerspruchsbescheid.",
        law("§ 87 (1) SGG"),
        "posted_social",
        Period(1, "months"),
        advice=_COURT,
    ),
    "benefit_objection": Rule(
        "Objection to a decision on BAföG or housing benefit",
        "Widerspruch against a decision on BAföG, Wohngeld or Unterhaltsvorschuss, or of a Jugendamt.",
        law("§ 70 (1) VwGO"),
        "posted_social",
        Period(1, "months"),
    ),
    "authority_objection": Rule(
        "Objection to an authority's decision",
        "Widerspruch against any other authority: city, district, immigration office, university, broadcasting fee "
        "(Rundfunkbeitrag), municipal fees and other local taxes.",
        law("§ 70 (1) VwGO"),
        "posted_authority",
        Period(1, "months"),
    ),
    "authority_court_action": Rule(
        "Court action against an authority",
        "Klage to the Verwaltungsgericht, with or without a Widerspruchsbescheid before.",
        law("§ 74 (1) VwGO"),
        "posted_authority",
        Period(1, "months"),
        advice=_COURT,
    ),
    # Formally served papers: from the date on the yellow envelope
    "fine_objection": Rule(
        "Objection to a fine",
        "Einspruch against a Bußgeldbescheid. Not for an Anhörung (hearing form), which sets no legal deadline.",
        law("§ 67 (1) OWiG"),
        "delivered",
        Period(2, "weeks"),
        moves=law("§ 43 (2) StPO"),
    ),
    "penal_order_objection": Rule(
        "Objection to a penal order",
        "Einspruch against a Strafbefehl.",
        law("§ 410 (1) StPO"),
        "delivered",
        Period(2, "weeks"),
        moves=law("§ 43 (2) StPO"),
        advice=_COURT,
    ),
    "payment_order_objection": Rule(
        "Objection to a court payment order",
        "Widerspruch against a Mahnbescheid from an Amtsgericht (a labour court's: letter_period, one week).",
        law("§ 692 (1) ZPO"),
        "delivered",
        Period(2, "weeks"),
        moves=law("§ 222 (2) ZPO"),
        advice="Even a claim you don't owe becomes enforceable if nobody objects. The form came with the letter.",
    ),
    "enforcement_order_objection": Rule(
        "Objection to an enforcement order",
        "Einspruch against a Vollstreckungsbescheid from an Amtsgericht (a labour court's: letter_period, one week).",
        law("§ 339 (1) ZPO"),
        "delivered",
        Period(2, "weeks"),
        moves=law("§ 222 (2) ZPO"),
        advice=_COURT,
    ),
    # Work
    "dismissal_court_action": Rule(
        "Court action against a dismissal",
        "Any Kündigung of the reader's job by the employer, also with an offer of changed terms, even if the letter "
        "names no deadline.",
        law("§ 4 KSchG"),
        "delivered",
        Period(3, "weeks"),
        advice=_COURT,
    ),
    "fixed_term_court_action": Rule(
        "Court action against the end of a fixed-term job",
        "The employer says a fixed-term job ends or won't be renewed, even if the letter names no deadline. "
        "event_date: the job's last day.",
        law("§ 17 TzBfG"),
        "event",
        Period(3, "weeks"),
        advice=_COURT,
    ),
    "register_as_job_seeking": Rule(
        "Register as job-seeking",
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
        "Decide on a rent increase",
        "The landlord asks for consent (Zustimmung) to a higher rent, § 558 BGB, Mietspiegel. Not for index or "
        "graduated rents, modernisation or service charges.",
        law("§ 558b (2) BGB"),
        "delivered",
        Period(2, "end_of_month"),
        advice="You may agree, agree in part, or not answer. Without your consent the rent doesn't rise by itself.",
    ),
    "landlord_notice_objection": Rule(
        "Hardship objection to the landlord's notice",
        "The landlord gives the tenant ordinary notice (Kündigung), even if the letter doesn't mention an objection. "
        "event_date: the tenancy's last day.",
        law("§ 574b (2) BGB"),
        "back_from_end",
        Period(2, "months"),
        moves=None,
        advice="Your objection must have arrived by this day, in writing. A tenants' association can help.",
    ),
    "service_charges_objection": Rule(
        "Objections to the service charge statement",
        "The tenant received a Betriebskostenabrechnung or Nebenkostenabrechnung (optional for the reader).",
        law("§ 556 (3) BGB"),
        "delivered",
        Period(12, "months"),
    ),
    # Contracts and family
    "withdrawal": Rule(
        "Withdraw from a contract",
        "Widerruf of a contract made online, by phone or at the door. event_date: the day of the contract, or the "
        "day the goods arrived.",
        law("§ 355 (2) BGB"),
        "event",
        Period(14, "days"),
        advice="Sending your withdrawal by this day is enough.",
    ),
    "inheritance_renunciation": Rule(
        "Renounce an inheritance",
        "A probate court (Nachlassgericht) tells the reader they are an heir.",
        law("§ 1944 (1) BGB"),
        "delivered",
        Period(6, "weeks"),
        advice="The six weeks may have begun earlier: on the day you learned that you inherit. " + _COURT,
    ),
    "energy_price_exit": Rule(
        "Cancel because of the energy price increase",
        "An electricity or gas supplier raises its price (optional for the reader). event_date: the first day of "
        "the new price.",
        law("§ 41 (5) EnWG"),
        "back_from_event",
        Period(0, "days"),
        moves=None,
    ),
    "phone_price_exit": Rule(
        "Cancel because of the phone or internet price increase",
        "A phone, mobile or internet provider raises its price or changes the contract (optional for the reader).",
        law("§ 57 (1) TKG"),
        "delivered",
        Period(3, "months"),
        moves=None,
    ),
    "insurance_price_exit": Rule(
        "Cancel because of the insurance price increase",
        "A private insurer raises the premium without more cover (optional for the reader).",
        law("§ 40 (1) VVG"),
        "delivered",
        Period(1, "months"),
        moves=None,
    ),
    # What the letter itself says
    "printed_date": Rule(
        "Date in the letter",
        "The letter prints the calendar date itself: a payment date, an appointment, a reply date. event_date: "
        "that date.",
        moves=None,
    ),
    "letter_period": Rule(
        "Period in the letter",
        "The letter gives a period instead of a date ('within 14 days of the invoice date', 'innerhalb von zwei "
        "Wochen nach Zugang') and no rule above fits. Give period and counts_from.",
        law("§ 188 BGB"),
    ),
    "letter_period_before": Rule(
        "Period before an event",
        "The letter counts back from an event ('at least two weeks before the course starts'). Give period; "
        "event_date: the day of the event.",
        law("§ 188 BGB"),
        "back_from_event",
        moves=None,
    ),
    "contract_notice": Rule(
        "Last day to cancel the contract",
        "The last day a cancellation must arrive to end a contract at the end of its term (optional for the "
        "reader). Give the notice period as period; event_date: the term's last day.",
        law("§ 130 (1) BGB"),
        "back_from_end",
        moves=None,
    ),
}

if set(RULES) != set(get_args(RuleId)):
    raise RuntimeError("RULES and RuleId name different rules")
