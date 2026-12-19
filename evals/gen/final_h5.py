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

CONVENTIONS_FINAL: list[dict[str, Any]] = []

KIND_ALSO_ACCEPTED_FINAL: dict[str, list[str]] = {}
