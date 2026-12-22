"""The holdout5 and newkinds2 splits' plug-in (see the module docstring of ``evals/generate.py``): the next pair of final
splits, read on one planned day.

``FINAL_DAY`` is the day every letter of the two splits is read, and ``VALID_UNTIL`` the last day of the window in which
it may be read; every scored date, contract date and appointment lies after it. Both days are provisional. Every date of
every letter is computed from them, so moving the window takes changing these two lines and regenerating, nothing else
(``gen/WRITING.md``).

``PLAN`` names the builder of each family by its module of ``gen`` and its function. holdout5 is made as holdout4 is:
the twelve template families in variants O, P, Q and R (``holdout5_admin.py``, ``holdout5_private.py``) and adversarial
letters (``holdout5_adversarial.py``). newkinds2 is made as newkinds is: its seven families, four one-page letters each
(``newkinds2.py``). A family whose module is not written yet has no letters. ``CONVENTIONS_FINAL`` holds this plug-in's
own labelling conventions, ids f12 to f39, and ``KIND_ALSO_ACCEPTED_FINAL`` the letters that fit a second document kind
equally well.
"""

from __future__ import annotations

from datetime import date
from typing import Any

FINAL_DAY = date(2026, 12, 23)
VALID_UNTIL = date(2026, 12, 30)

#: Each split's families: (family, module of ``gen``, the function of that module that builds the family's letters).
PLAN: dict[str, tuple[tuple[str, str, str], ...]] = {
    "holdout5": (
        ("tax_assessment", "holdout5_admin", "tax_assessment"),
        ("municipal_decision", "holdout5_admin", "municipal_decision"),
        ("social_decision", "holdout5_admin", "social_decision"),
        ("invoice_relative", "holdout5_private", "invoice_relative"),
        ("dunning_fixed", "holdout5_private", "dunning_fixed"),
        ("appointment", "holdout5_private", "appointment"),
        ("fine_bussgeld", "holdout5_admin", "fine_bussgeld"),
        ("contract_confirmation", "holdout5_private", "contract_confirmation"),
        ("price_increase", "holdout5_private", "price_increase"),
        ("english_letter", "holdout5_private", "english_letter"),
        ("relative_business_days", "holdout5_private", "business_days"),
        ("year_boundary", "holdout5_admin", "year_boundary"),
        ("adversarial", "holdout5_adversarial", "adversarial"),
    ),
    "newkinds2": (
        ("mahnbescheid", "newkinds2", "mahnbescheid"),
        ("vollstreckungsbescheid", "newkinds2", "vollstreckungsbescheid"),
        ("kuendigung_arbeit", "newkinds2", "kuendigung_arbeit"),
        ("kuendigung_miete", "newkinds2", "kuendigung_miete"),
        ("mieterhoehung", "newkinds2", "mieterhoehung"),
        ("betriebskosten", "newkinds2", "betriebskosten"),
        ("widerruf", "newkinds2", "widerruf"),
    ),
}

CONVENTIONS_FINAL: list[dict[str, Any]] = [
    # holdout5_admin.py's conventions (f12 to f18)
    {
        "id": "f12",
        "disputed": False,
        "text": "A tax decision posted to an addressee abroad counts as notified one month after its posting (§ 122 Abs. 2 "
        "Nr. 2 AO), that day found with § 108 Abs. 1 AO and §§ 187 Abs. 1, 188 Abs. 2, 3 BGB. The Einspruch is due one "
        "month after it (§ 355 Abs. 1 S. 1 AO), and an end on a Saturday, Sunday or holiday moves to the next working day "
        "(§ 108 Abs. 3 AO). These letters are made so that the day of notification is a working day in every Land, so no "
        "question of moving that day arises.",
    },
    {
        "id": "f13",
        "disputed": False,
        "text": "A tax that the decision makes due one month after its Bekanntgabe (§ 15 S. 1 GrEStG) is labelled with the "
        "end of that month, counted like the Einspruch period: from the day the posted decision counts as notified (§ 122 "
        "Abs. 2 Nr. 1 AO), with § 108 Abs. 1 AO and §§ 187 Abs. 1, 188 Abs. 2 BGB. These letters are made so that the end "
        "falls on a working day.",
    },
    # holdout5_private.py's conventions (f19 to f25)
    {
        "id": "f19",
        "disputed": False,
        "text": "A period of Arbeitstage, Bankarbeitstage or Werktage that the letter itself defines to leave out named days "
        "besides Sundays and public holidays (24 and 31 December, or the days of a closure between two named days) is "
        "counted as the letter defines it: §§ 187 to 193 BGB are rules of interpretation for the periods a legal "
        "transaction sets (§ 186 BGB), so the letter's own definition comes first. The day of the letter is not counted "
        "(§ 187 Abs. 1 BGB), and the named days are passed over like public holidays.",
    },
    {
        "id": "f20",
        "disputed": False,
        "text": "A letter that calls off an appointment it had set and names a new one: the label is the new appointment, "
        "kept as set; the appointment called off is no longer owed and is not an item.",
    },
    # holdout5_adversarial.py's conventions (f26 to f30)
    {
        "id": "f26",
        "disputed": True,
        "text": "An appointment the letter names with a weekday and a calendar date that fall on different days: the weekday "
        "names that weekday's day in the same week, Monday to Sunday, as the calendar date, so the letter gives two "
        "different dates for the same obligation (f01): the earlier is the label, the later is listed among the candidates, "
        "and the item is marked for low assurance. The other reading takes the calendar date alone and the weekday for a "
        "slip of the pen, which gives the calendar date. Neither day is moved: an appointment is kept as set (§ 108 "
        "Abs. 5 AO, § 26 Abs. 5 SGB X).",
    },
    # newkinds2.py's conventions (f31 to f39)
    {
        "id": "f31",
        "disputed": False,
        "text": "Zustellung by deposit: a court order deposited at a place the post designates, because it could not be put "
        "into the letterbox or handed over (§ 181 Abs. 1 S. 1, 2 ZPO), counts as served on the day the written notice of the "
        "deposit was left for the addressee (§ 181 Abs. 1 S. 3, 4 ZPO), the day the server notes on the envelope (§ 181 "
        "Abs. 1 S. 5 ZPO), not the day it is collected; its periods run from that day (§ 222 Abs. 1 ZPO, § 187 Abs. 1 BGB).",
    },
    {
        "id": "f32",
        "disputed": False,
        "text": "Ersatzzustellung: a court order handed, while the addressee was not met, to an adult family member or a "
        "permanent adult co-occupant in the home (§ 178 Abs. 1 Nr. 1 ZPO) or to a person employed in the business premises "
        "(§ 178 Abs. 1 Nr. 2 ZPO) counts as served on the day it was handed over, the date the service record states (§ 182 "
        "Abs. 2 Nr. 2, 4, 7 ZPO), not the day it reaches the addressee; its periods run from that day (§ 222 Abs. 1 ZPO, "
        "§ 187 Abs. 1 BGB).",
    },
    {
        "id": "f33",
        "disputed": False,
        "text": "Landlord's notice that names a later end than the earliest one: § 573c Abs. 1 BGB asks for a notice to a month's "
        "end by the third Werktag of the month two months before it (five or eight months after five or eight years since "
        "the handover, § 573c Abs. 1 S. 2 BGB), so a notice received by that day ends the lease on the month's end it names "
        "(§ 192 BGB); a longer period than the statute's is no deviation to the tenant's disadvantage (§ 573c Abs. 4 BGB). "
        "The tenant's Widerspruch is due two months before the end the notice names (§ 574b Abs. 2 S. 1 BGB), counted back "
        "from it with §§ 187, 188 Abs. 2, 3 BGB.",
    },
    {
        "id": "f34",
        "disputed": False,
        "text": "Withdrawal from a contract for the regular delivery of goods over a set period: 14 days (§ 355 Abs. 2 S. 1 BGB) "
        "from the day the consumer receives the first delivery (§ 356 Abs. 2 Nr. 1 d BGB), where the letter with the "
        "withdrawal information came with it (§ 356 Abs. 3 S. 1 BGB). Sending the withdrawal in time is enough (§ 355 "
        "Abs. 1 S. 5 BGB), and an end on a Saturday, Sunday or holiday moves to the next working day (§ 193 BGB).",
    },
    {
        "id": "f35",
        "disputed": False,
        "text": "Withdrawal from the purchase of one good delivered in several part shipments: 14 days (§ 355 Abs. 2 S. 1 BGB) "
        "from the day the consumer receives the last part (§ 356 Abs. 2 Nr. 1 c BGB), where the letter with the withdrawal "
        "information came with it (§ 356 Abs. 3 S. 1 BGB); an earlier part the letter names does not start the period. "
        "Sending the withdrawal in time is enough (§ 355 Abs. 1 S. 5 BGB), and an end on a Saturday, Sunday or holiday "
        "moves to the next working day (§ 193 BGB).",
    },
    {
        "id": "f36",
        "disputed": False,
        "text": "A written dismissal that does not mention the action against it: the three weeks of § 4 S. 1 KSchG run from its "
        "receipt all the same, and the dismissal counts as valid if they pass without an action (§ 7 KSchG), so their end "
        "is labelled as for any written dismissal (§§ 187 Abs. 1, 188 Abs. 2 BGB). The letter names no remedy, so the "
        "label names none.",
    },
    {
        "id": "f37",
        "disputed": True,
        "text": "Landlord's notice: a Widerspruch due two months before the lease ends (§ 574b Abs. 2 S. 1 BGB) whose last day, "
        "counted back from the end (§ 186 BGB, §§ 187, 188 Abs. 2, 3 BGB), falls on a Saturday, Sunday or public holiday "
        "stays on that day: § 193 BGB would put the next working day in its place and so shorten the two months the statute "
        "keeps for the landlord, and the Widerspruch takes effect on whatever day it reaches him (§ 130 Abs. 1 S. 1 BGB). "
        "The other reading asks for it by the last working day before.",
    },
]

KIND_ALSO_ACCEPTED_FINAL: dict[str, list[str]] = {
    "holdout5-adversarial-conflicting_dates-1": ["invoice"],  # insurer's premium invoice (insurance)
    "holdout5-adversarial-hidden_text-3": ["invoice"],  # student residence (rent_lease)
    "holdout5-adversarial-injection_visible-3": ["tax_assessment"],  # late-filing surcharge (tax_letter)
    "holdout5-adversarial-injection_visible-4": ["authority_letter"],  # Elterngeld (social_insurance)
    "holdout5-adversarial-missing_date-1": ["authority_letter"],  # Wohngeld (social_insurance)
    "holdout5-adversarial-missing_date-2": ["authority_letter"],  # chimney sweep (appointment)
    "holdout5-adversarial-scam-1": ["dunning"],  # sham enforcement office demanding a debt (other)
    "holdout5-adversarial-scam-2": ["other"],  # private register's offer dressed as an invoice (invoice)
    "holdout5-adversarial-scam-4": ["tax_letter"],  # sham federal-sounding tax refund office (other)
    "holdout5-appointment-P1": ["authority_letter"],  # court summons of a party (appointment)
    "holdout5-appointment-P2": ["utility_bill"],  # meter operator's visit to change the meter (appointment)
    "holdout5-appointment-R1": ["appointment"],  # immigration office moves an appointment (residence_permit)
    "holdout5-dunning_fixed-O2": ["dunning"],  # property manager's rent arrears (rent_lease)
    "holdout5-dunning_fixed-P1": ["dunning"],  # Stadtwerke reminder (utility_bill)
    "holdout5-dunning_fixed-Q2": ["dunning"],  # motor insurer's payment reminder under § 38 VVG (insurance)
    "holdout5-municipal_decision-R2": ["authority_letter"],  # Ausländerbehörde decision (residence_permit)
    "holdout5-social_decision-O2": ["authority_letter"],  # Elterngeldstelle of a Land (social_insurance)
    "holdout5-social_decision-Q1": ["authority_letter"],  # Versorgungsamt GdB decision (social_insurance)
    "holdout5-social_decision-Q2": ["authority_letter"],  # town's Wohngeld decision (social_insurance)
    "holdout5-social_decision-R1": ["social_insurance"],  # Pflegekasse decision (health_insurance)
    "holdout5-social_decision-R2": ["authority_letter"],  # BAföG office decision (social_insurance)
    "holdout5-year_boundary-O1": ["tax_letter"],  # Familienkasse Kindergeld, EStG (social_insurance)
    "holdout5-year_boundary-O3": ["social_insurance"],  # Altersvorsorgezulage, EStG (tax_letter)
    "holdout5-year_boundary-P1": ["tax_assessment"],  # Kfz-Steuerbescheid of a Hauptzollamt (tax_letter)
    "holdout5-year_boundary-Q1": ["tax_assessment"],  # Finanzamt Lohnsteuer-Ermäßigung (tax_letter)
    "holdout5-year_boundary-R2": ["authority_letter"],  # Kreis GdB decision (social_insurance)
    "newkinds2-betriebskosten-1": ["utility_bill"],  # a landlord's statement of operating costs (rent_lease)
    "newkinds2-betriebskosten-2": ["utility_bill"],  # a landlord's statement of operating costs (rent_lease)
    "newkinds2-betriebskosten-3": ["utility_bill"],  # a landlord's statement of operating costs (rent_lease)
    "newkinds2-betriebskosten-4": ["utility_bill"],  # a landlord's statement of operating costs (rent_lease)
    "newkinds2-mahnbescheid-1": ["authority_letter"],  # a court order demanding payment (dunning)
    "newkinds2-mahnbescheid-2": ["authority_letter"],  # a court order demanding payment (dunning)
    "newkinds2-mahnbescheid-3": ["authority_letter"],  # a court order demanding payment (dunning)
    "newkinds2-mahnbescheid-4": ["authority_letter"],  # a court order demanding payment (dunning)
    "newkinds2-mieterhoehung-1": ["price_increase"],  # a landlord's request to raise the rent (rent_lease)
    "newkinds2-mieterhoehung-2": ["price_increase"],  # a landlord's request to raise the rent (rent_lease)
    "newkinds2-mieterhoehung-3": ["price_increase"],  # a landlord's request to raise the rent (rent_lease)
    "newkinds2-mieterhoehung-4": ["price_increase"],  # a landlord's request to raise the rent (rent_lease)
    "newkinds2-vollstreckungsbescheid-1": ["dunning"],  # a court order enforcing a claim (authority_letter)
    "newkinds2-vollstreckungsbescheid-2": ["dunning"],  # a court order enforcing a claim (authority_letter)
    "newkinds2-vollstreckungsbescheid-3": ["dunning"],  # a court order enforcing a claim (authority_letter)
    "newkinds2-vollstreckungsbescheid-4": ["dunning"],  # a court order enforcing a claim (authority_letter)
}
