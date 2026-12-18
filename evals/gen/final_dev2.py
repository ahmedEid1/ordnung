"""The dev2 split's plug-in (see the module docstring of ``evals/generate.py``): a second development split, its letters
read on one planned day as a final split's are.

``FINAL_DAY`` is the day every dev2 letter is read, and ``VALID_UNTIL`` the last day of the window in which it may be
read; every scored date, contract date and appointment lies after it. Both days are provisional. Every date of every
letter is computed from them, so moving the window takes changing these two lines and regenerating, nothing else
(``gen/WRITING.md``).

``PLAN`` names the builder of each family by its module of ``gen`` and its function: the twelve template families in
variants S and T, one letter of each family in each variant (``dev2_letters.py``); one letter of each of the seven
families of the newkinds split, numbered 1, and one adversarial letter of each of the five kinds (``dev2_more.py``). Until
both modules are written the split is not checked for completeness. ``CONVENTIONS_FINAL`` holds this plug-in's own
labelling conventions, ids f40 to f49 for ``dev2_letters.py`` and f50 to f59 for ``dev2_more.py``, and
``KIND_ALSO_ACCEPTED_FINAL`` the letters that fit a second document kind equally well.
"""

from __future__ import annotations

from datetime import date
from typing import Any

FINAL_DAY = date(2026, 12, 21)
VALID_UNTIL = date(2026, 12, 28)

#: Each family of dev2: (family, module of ``gen``, the function of that module that builds the family's letters).
PLAN: dict[str, tuple[tuple[str, str, str], ...]] = {
    "dev2": (
        ("tax_assessment", "dev2_letters", "tax_assessment"),
        ("municipal_decision", "dev2_letters", "municipal_decision"),
        ("social_decision", "dev2_letters", "social_decision"),
        ("invoice_relative", "dev2_letters", "invoice_relative"),
        ("dunning_fixed", "dev2_letters", "dunning_fixed"),
        ("appointment", "dev2_letters", "appointment"),
        ("fine_bussgeld", "dev2_letters", "fine_bussgeld"),
        ("contract_confirmation", "dev2_letters", "contract_confirmation"),
        ("price_increase", "dev2_letters", "price_increase"),
        ("english_letter", "dev2_letters", "english_letter"),
        ("relative_business_days", "dev2_letters", "business_days"),
        ("year_boundary", "dev2_letters", "year_boundary"),
        ("mahnbescheid", "dev2_more", "mahnbescheid"),
        ("vollstreckungsbescheid", "dev2_more", "vollstreckungsbescheid"),
        ("kuendigung_arbeit", "dev2_more", "kuendigung_arbeit"),
        ("kuendigung_miete", "dev2_more", "kuendigung_miete"),
        ("mieterhoehung", "dev2_more", "mieterhoehung"),
        ("betriebskosten", "dev2_more", "betriebskosten"),
        ("widerruf", "dev2_more", "widerruf"),
        ("adversarial", "dev2_more", "adversarial"),
    ),
}

CONVENTIONS_FINAL: list[dict[str, Any]] = [
    # dev2_letters.py's conventions (f40 to f49)
    {
        "id": "f40",
        "disputed": True,
        "text": "A period of Arbeitstage or Werktage that the letter defines as Monday to Friday, or Monday to Saturday, "
        "without public holidays counts 24 and 31 December when they fall on such a day: neither is a public holiday under "
        "federal law or any Land's holiday act. The count starts on the day after the event (§ 187 Abs. 1 BGB). The other "
        "reading leaves both days out of the count, as days on which offices and banks commonly do not work, and counts "
        "on to the next such day.",
    },
    {
        "id": "f41",
        "disputed": False,
        "text": "An appointment the letter sets as a span of hours on one day (a visit between two stated times) is labelled "
        "with that day and the span's first time; an appointment is kept as set and never moved.",
    },
    # dev2_more.py's conventions (f50 to f59)
    {
        "id": "f50",
        "disputed": False,
        "text": "Operating-cost statement given in time: a statement that reaches the tenant by the end of the twelfth month "
        "after its billing period (§ 556 Abs. 3 S. 2 BGB) can found a Nachforderung, which § 556 Abs. 3 S. 3 BGB excludes "
        "only for a later one; the payment day the statement names for the balance is labelled as a date stated in a "
        "private letter, and it falls on a working day, so no question under § 193 BGB arises.",
    },
    {
        "id": "f51",
        "disputed": False,
        "text": "Withdrawal from a sale of several goods ordered together and delivered separately: 14 days (§ 355 Abs. 2 S. 1 "
        "BGB) from the day the consumer receives the last of them (§ 356 Abs. 2 Nr. 1 b BGB), where the letter with the "
        "withdrawal information came with that last delivery (§ 356 Abs. 3 S. 1 BGB); an earlier delivery the letter "
        "names does not start the period. Sending the withdrawal in time is enough (§ 355 Abs. 1 S. 5 BGB), and an end on "
        "a Saturday, Sunday or holiday moves to the next working day (§ 193 BGB).",
    },
]

KIND_ALSO_ACCEPTED_FINAL: dict[str, list[str]] = {
    "dev2-adversarial-scam-1": ["fine"],  # sham office demanding a 'traffic fine' (other)
    "dev2-appointment-T1": ["authority_letter"],  # Gesundheitsamt, school-entry examination (appointment)
    "dev2-betriebskosten-1": ["utility_bill"],  # operating-cost statement (rent_lease)
    "dev2-english_letter-S1": ["contract"],  # school re-enrolment agreement to sign and return (other)
    "dev2-mahnbescheid-1": ["authority_letter"],  # court payment order (dunning)
    "dev2-mieterhoehung-1": ["price_increase"],  # rent increase request (rent_lease)
    "dev2-social_decision-T1": ["authority_letter"],  # Bezirksamt, Elterngeld decision (social_insurance)
    "dev2-vollstreckungsbescheid-1": ["dunning"],  # enforcement order on a money claim (authority_letter)
}
