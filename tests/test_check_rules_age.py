"""scripts/check_rules_age.py: CI's weekly run fails, with a warning, once the rules were last checked against the
law more than 90 days ago, and names the pending changes to re-check."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from scripts.check_rules_age import MAX_AGE_DAYS, main, stale_warning

from ordnung.rules.catalog import LAST_CHECKED, PENDING_CHANGES, RULES, PendingChange

CHECKED = date.fromisoformat(LAST_CHECKED)


def test_the_rules_are_stale_only_after_ninety_days(capsys: pytest.CaptureFixture[str]) -> None:
    assert MAX_AGE_DAYS == 90
    assert main(["--today", (CHECKED + timedelta(days=90)).isoformat()]) == 0
    assert f"last checked on {LAST_CHECKED}, 90 days ago" in capsys.readouterr().out
    assert main(["--today", (CHECKED + timedelta(days=91)).isoformat()]) == 1
    printed = capsys.readouterr()
    assert printed.out.startswith("::warning title=Rules not re-checked::The rules were last checked")
    assert f"on {LAST_CHECKED}, 91 days ago (more than 90)" in printed.out
    for change in PENDING_CHANGES:  # each one named, with the rules it touches
        assert change.change in printed.err and ", ".join(change.rule_ids) in printed.err


def test_the_warning_says_what_to_update_for_each_pending_change() -> None:
    change = PendingChange(
        change="A new rule on notice periods",
        status="In committee",
        rule_ids=("bgb_573c", "bgb_574b"),
        update="the notice cards",
        source="https://example.org",
    )
    warning = stale_warning(date(2026, 1, 1), date(2026, 6, 1), [change])
    assert warning == (
        "The rules were last checked against the law on 2026-01-01, 151 days ago (more than 90): re-check them "
        "and docs/deadline-rules.md, then update LAST_CHECKED in src/ordnung/rules/catalog.py.\n"
        "Pending changes to re-check:\n"
        "- A new rule on notice periods. Status as of 2026-01-01: In committee. Rules: bgb_573c, bgb_574b. "
        "What to update: the notice cards."
    )
    assert stale_warning(date(2026, 1, 1), date(2026, 6, 1), []) == warning.split("\n", 1)[0]
    assert stale_warning(date(2026, 1, 1), date(2026, 3, 31), [change]) is None


def test_every_pending_change_names_real_rules_and_a_source() -> None:
    for change in PENDING_CHANGES:
        assert change.rule_ids and all(rule_id in RULES for rule_id in change.rule_ids), change.change
        assert change.source.startswith("https://"), change.change


def test_mecklenburg_vorpommerns_portal_rule_is_pending() -> None:
    """Mecklenburg-Vorpommern's new § 41 Abs. 2 (promulgated 21 Jul 2026, in force only with a federal act that has
    not passed) counts a portal decision from the day it is downloaded: Ordnung's day after provision would then be a
    day late, so it is on the re-check list with the portal rule it touches."""
    [portal] = [change for change in PENDING_CHANGES if "Mecklenburg-Vorpommern" in change.change]
    assert "GVOBl. 2026 Nr. 21" in portal.change and portal.rule_ids == ("vwvfg_41_2a",)
    assert "has not passed" in portal.status and "from the day it was made available" in portal.update
    assert portal.source == "https://www.dokumentation.landtag-mv.de/parldok/dokument/72069"
