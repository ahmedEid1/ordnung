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

CONVENTIONS_FINAL: list[dict[str, Any]] = []

KIND_ALSO_ACCEPTED_FINAL: dict[str, list[str]] = {}
