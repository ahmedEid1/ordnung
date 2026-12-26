"""compute_due end to end — every worked example from the legal research, plus the engine's policies.

Research rules cited in ids: ``ao355`` = ao_einspruch_steuerbescheid_1_monat, ``vwgo70`` =
vwgo_widerspruch_1_monat, ``sgg84`` = sgg_widerspruch_1_monat, ``rbb`` =
rechtsbehelfsbelehrung_fehlerhaft_1_jahr, ``owig67`` = owig_einspruch_bussgeldbescheid_2_wochen,
``stpo410`` = stpo_einspruch_strafbefehl_2_wochen, ``owig55`` = owig_anhoerungsbogen_keine_gesetzliche_frist,
``authority`` = behoerdlich_gesetzte_frist_und_termine, ``klage`` = klagefrist_nach_vorverfahren_1_monat,
``link`` = bekanntgabe_to_one_month_deadline_linkage, ``anchor`` = bekanntgabe_anchor_posting_date,
``early``/``late`` = bekanntgabe_early_receipt_irrelevant / bekanntgabe_late_or_non_receipt.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from helpers_tables import check_rows
from ordnung.models import ComputationReceipt, DateNature, DateSpec, Profile
from ordnung.rules.calendar_de import REGION_NAMES
from ordnung.rules.deadlines import (
    ASSUMED_RECEIPT_WARNING,
    DECLARATION_ARRIVAL_WARNING,
    DECLARATION_DATED_WARNING,
    NEEDS_ARRIVAL_WARNING,
    OLDER_MATTER_RULE,
    POSTAL_BUFFER_DAYS,
    PRIVATE_SENDER_DATED_WARNING,
    PRIVATE_SENDER_WARNING,
    RuleContext,
    from_arrival,
    older_matter_note,
    older_matter_switch,
    parse_date,
    period_problem,
    postal_buffer,
    sending_time_passed,
    statute_rule,
)
from ordnung.rules.delivery import FOURTH_DAY_COUNTED, LAND_DAYS_UNCONFIRMED
from ordnung.rules.due import compute_due, compute_one_year_fallback

D = date.fromisoformat
TODAY = D("2026-09-25")


def ctx(**kw: Any) -> RuleContext:
    kw.setdefault("today", TODAY)
    for key in ("today", "document_date", "received_date"):
        if isinstance(kw.get(key), str):
            kw[key] = D(kw[key])
    return RuleContext(**kw)


def notice_spec(**kw: Any) -> DateSpec:
    base: dict[str, Any] = {"type": "relative", "anchor": "deemed_delivery", "amount": 1, "unit": "months"}
    base.update({"delivery_rule": "de_admin_post", "nature": "objection"})
    base.update(kw)
    return DateSpec(**base)


# ------------------------------------------------------------------------------------ the hero case


def test_hero_tax_assessment() -> None:
    """Tax assessment posted Tue 15 Sep 2026 → delivered Sat 19 Sep → Mon 21 Sep → Einspruch Wed 21 Oct."""
    receipt = compute_due(
        notice_spec(legal_basis="§ 355 Abs. 1 AO"),
        ctx(region="NW", document_date="2026-09-15", delivery_scope="ao"),
    )
    assert receipt.due_date == "2026-10-21"
    assert receipt.summary == (
        "Letter dated Tue 15 Sep 2026 counts as delivered on Sat 19 Sep, moved to Mon 21 Sep; "
        "one month later is Wed 21 Oct 2026."
    )
    assert receipt.send_by == "2026-10-15"
    assert receipt.holiday_calendar == "Nordrhein-Westfalen"
    assert receipt.confidence == "high"
    assert receipt.warnings == []
    assert {"ao_122_2_1", "ao_fiction_shift", "ao_355", "ao_108_3", "bgb_187_1", "bgb_188"} <= set(
        receipt.rule_ids
    )
    assert all(step.citation for step in receipt.steps)


# ------------------------------------------------------------------------------ objection deadlines

OBJECTIONS = [
    # (id, document/posting date, scope, region, legal basis, expected due)
    ("ao355-posted-2026-09-21-NRW", "2026-09-21", "ao", "NW", "§ 355 AO", "2026-10-26"),
    ("ao355-leipzig", "2026-10-28", "ao", "SN", "§ 355 AO", "2026-12-02"),
    ("ao355-hessen-easter", "2026-02-27", "ao", "HE", "§ 355 AO", "2026-04-07"),
    ("ao122-posted-2026-09-29-NRW", "2026-09-29", "ao", "NW", "§ 355 AO", "2026-11-05"),
    ("ao122-posted-2026-09-24", "2026-09-24", "ao", "NW", "§ 355 AO", "2026-10-28"),
    ("ao122-berlin-christmas", "2026-12-22", "ao", "BE", "§ 355 AO", "2027-01-28"),
    ("aoshift-NI-2025", "2025-10-27", "ao", "NI", "§ 355 AO", "2025-12-03"),
    ("aoshift-BY-2025", "2025-10-27", "ao", "BY", "§ 355 AO", "2025-12-01"),
    ("anchor-letter-date", "2026-10-16", "ao", "NW", "§ 355 AO", "2026-11-20"),
    ("regime-grundsteuer-widerspruch", "2026-09-29", "ao", "NW", "§ 70 VwGO", "2026-11-05"),
    ("regime-kindergeld", "2026-09-21", "ao", "NW", "§ 355 AO", "2026-10-26"),
    ("klage-fgo-einspruchsentscheidung", "2026-09-29", "ao", "NW", "§ 47 FGO", "2026-11-05"),
    ("vwgo70-stadt-koeln", "2026-09-21", "vwvfg", "NW", "§ 70 VwGO", "2026-10-26"),
    ("vwgo70-nrw-klage-no-vorverfahren", "2026-09-29", "vwvfg", "NW", "§ 74 VwGO", "2026-11-03"),
    ("vwvfg-bauamt-no-fiction-shift", "2026-09-29", "vwvfg", "NW", "§ 70 VwGO", "2026-11-03"),
    ("vwvfg-hannover", "2026-10-27", "vwvfg", "NI", "§ 70 VwGO", "2026-11-30"),
    ("vwvfg-auslaenderbehoerde", "2026-12-23", "vwvfg", "NW", "§ 70 VwGO", "2027-01-27"),
    ("vwvfg-hessen-3rd-day", "2026-09-29", "vwvfg", "HE", "§ 70 VwGO", "2026-11-02"),
    ("sgg84-jobcenter", "2026-09-29", "sgbx", "NW", "§ 84 SGG", "2026-11-03"),
    ("sgg84-krankenkasse-berlin", "2026-11-27", "sgbx", "BE", "§ 84 SGG", "2027-01-04"),
    ("sgbx-krankenkasse-sunday", "2026-12-23", "sgbx", "NW", "§ 84 SGG", "2027-01-27"),
    ("sgbx-jobcenter-nov", "2026-11-25", "sgbx", "NW", "§ 84 SGG", "2026-12-29"),
    ("sgbx-drv", "2026-10-29", "sgbx", "NW", "§ 84 SGG", "2026-12-02"),
    ("klage-sgg-berlin", "2026-10-28", "sgbx", "BE", "§ 87 SGG", "2026-12-01"),
]


def test_objection_deadlines() -> None:
    def check(_id: str, doc: str, scope: str, region: str, basis: str, expected: str) -> None:
        context = ctx(region=region, recipient_region=region, document_date=doc, delivery_scope=scope)
        receipt = compute_due(notice_spec(legal_basis=basis), context)
        assert receipt.due_date == expected
        # Court actions (Klage) carry a "get advice" warning (SPEC § 21); everything else is certain — Hessen's
        # 3rd day too, which is its own law (§ 41 Abs. 2 HVwVfG).
        uncertain = "klage_1_month" in receipt.rule_ids
        assert receipt.confidence == ("medium" if uncertain else "high"), receipt.warnings

    check_rows(OBJECTIONS, check)


def test_vwvfg_no_shift_summary_mentions_it() -> None:
    receipt = compute_due(
        notice_spec(legal_basis="§ 70 VwGO"),
        ctx(region="NW", document_date="2026-09-29", delivery_scope="vwvfg"),
    )
    assert receipt.summary == (
        "Letter dated Tue 29 Sep 2026 counts as delivered on Sat 3 Oct (this day does not move for this kind "
        "of letter); one month later is Tue 3 Nov 2026."
    )
    assert "ao_fiction_shift" not in receipt.rule_ids
    assert "vwvfg_31_3" in receipt.rule_ids


def test_hessen_three_day_rule_is_its_law() -> None:
    receipt = compute_due(
        notice_spec(legal_basis="§ 70 VwGO"),
        ctx(region="HE", document_date="2026-09-29", delivery_scope="vwvfg"),
    )
    assert receipt.due_date == "2026-11-02"
    assert (receipt.confidence, receipt.warnings) == ("high", [])
    assert "vwvfg_land_days" in receipt.rule_ids


#: A Land authority's one-month objection period (§ 70 VwGO) from a letter posted (or e-mailed) on its date: (Land,
#: posted, how it was sent, due, confidence).
_LAND_DEADLINES = [
    ("TH", "2026-09-29", "de_admin_post", "2026-11-03", "high"),
    ("TH", "2025-01-02", "de_admin_post", "2025-02-06", "high"),
    ("SH", "2025-01-02", "de_admin_post", "2025-02-06", "high"),
    ("SH", "2025-03-03", "de_admin_post", "2025-04-07", "high"),
    ("HH", "2025-05-13", "de_admin_post", "2025-06-16", "high"),
    ("HE", "2026-09-29", "de_admin_post", "2026-11-02", "high"),
    ("HB", "2026-09-29", "de_admin_post", "2026-11-03", "high"),
    # posted before Bremen's switch, the 3rd day: Thu 2 Jan, a month on Sun 2 Feb
    ("HB", "2024-12-30", "de_admin_post", "2025-02-03", "high"),
    ("SL", "2026-09-29", "de_admin_post", "2026-11-02", "medium"),
    ("BB", "2026-10-30", "de_admin_electronic", "2026-11-30", "medium"),
    ("BB", "2026-10-30", "de_admin_post", "2026-12-03", "high"),
    (None, "2026-10-30", "de_admin_electronic", "2026-11-30", "medium"),
]


def test_a_lands_delivery_day_in_the_deadline() -> None:
    def check(region: str | None, posted: str, rule: str, expected: str, confidence: str) -> None:
        receipt = compute_due(
            notice_spec(legal_basis="§ 70 VwGO", delivery_rule=rule),
            ctx(region=region, document_date=posted, delivery_scope="vwvfg"),
        )
        assert (receipt.due_date, receipt.confidence) == (expected, confidence), receipt.warnings

    check_rows(_LAND_DEADLINES, check)


BRANDENBURG_EMAIL_ARRIVALS = [("2026-11-02", "2026-12-02", False), ("2026-11-05", "2026-12-03", True)]


def test_brandenburg_email_with_its_arrival_day() -> None:
    """An e-mailed decision of a Brandenburg authority counts from the day it arrived, before the 4th day
    (§ 7 VwVfGBbg); after it, the 4th day and the late-arrival note (§ 41 Abs. 2 S. 3 VwVfG)."""

    def check(arrived: str, expected: str, late: bool) -> None:
        receipt = compute_due(
            notice_spec(legal_basis="§ 70 VwGO", delivery_rule="de_admin_electronic"),
            ctx(
                today="2026-11-06",
                region="BB",
                document_date="2026-10-30",
                received_date=arrived,
                received_confirmed=True,
                delivery_scope="vwvfg",
            ),
        )
        assert (receipt.due_date, receipt.confidence) == (expected, "high"), receipt.warnings
        assert ("late_receipt" in receipt.rule_ids) is late
        assert ("vwvfg_bb_7" in receipt.rule_ids) is not late

    check_rows(BRANDENBURG_EMAIL_ARRIVALS, check)


#: The note on a date where a matter begun before the Land's switch keeps the 3rd day: how it starts.
_OLDER = "In {} a matter begun before"

#: How the note begins: the provision binds only the Land's own procedure law (a federal authority, or a
#: Widerspruchsbescheid served under the VwZG, has no such transition).
_MV_RULE = (
    "In Mecklenburg-Vorpommern a matter begun before 1 January 2025 keeps the old 3-day rule (§ 120a VwVfG M-V) "
    "when an authority of the Land or a municipality there decides it under the Land's own procedure law. If so, "
    "and this matter began earlier (you applied or were heard before that day), the letter counts as delivered on "
    "Fri 12 Dec 2025 and the deadline is Mon 12 Jan 2026"
)
#: ... and how it ends: the earlier deadline's own send-by date, counted as the receipt's (4 business days by post)
_MV_NOTE = _MV_RULE + ": it must arrive by then, so send it by Tue 6 Jan 2026."


OLDER_MATTER_EARLIER_DEADLINES = [
    pytest.param("MV", "2025-12-09", "2026-01-13", "medium", (_MV_NOTE,), id="MV"),
    pytest.param(
        "BW",
        "2025-02-07",
        "2025-03-11",
        "medium",
        ("Mon 10 Feb 2025", "Mon 10 Mar 2025", "send it by Tue 4 Mar 2025."),
        id="BW",
    ),
    pytest.param(
        "BY",
        "2026-02-10",
        "2026-03-16",
        "medium",
        ("Fri 13 Feb 2026", "Fri 13 Mar 2026", "send it by Mon 9 Mar 2026."),
        id="BY",
    ),
    # Easter: the 3rd day gives the same deadline
    pytest.param("BW", "2026-03-02", "2026-04-07", "high", None, id="BW-easter"),
    # before the switch the old law's 3rd day is counted anyway
    pytest.param("BW", "2025-02-06", "2025-03-10", "high", None, id="BW-old-law"),
    pytest.param("MV", "2024-12-31", "2025-02-03", "high", None, id="MV-old-law"),
    pytest.param("BY", "2024-12-31", "2025-02-03", "high", None, id="BY-old-law"),
    # without the Land: the 4th day, and a note naming the 3rd day's deadline (test_an_unknown_land_counts_the_4th_day…)
    pytest.param(None, "2025-12-09", "2026-01-13", "medium", None, id="no-land"),
]


def test_an_older_matter_in_bw_by_or_mv_names_the_earlier_deadline() -> None:
    def check(
        region: str | None, posted: str, expected: str, confidence: str, names: tuple[str, ...] | None
    ) -> None:
        receipt = compute_due(
            notice_spec(legal_basis="§ 70 VwGO"),
            ctx(today="2024-12-01", region=region, document_date=posted, delivery_scope="vwvfg"),
        )
        assert (receipt.due_date, receipt.confidence) == (expected, confidence), receipt.warnings
        notes = [w for w in receipt.warnings if region and w.startswith(_OLDER.format(REGION_NAMES[region]))]
        assert ("vwvfg_land_old_procedures" in receipt.rule_ids) is (names is not None)
        if names is None:
            assert notes == []
        else:
            assert len(notes) == 1 and all(name in notes[0] for name in names), notes

    check_rows(OLDER_MATTER_EARLIER_DEADLINES, check)


#: The note on a letter of an authority whose Land isn't known, counted with the 4th day: the deadline from the 3rd.
_FOURTH_NOTE = (
    f"{FOURTH_DAY_COUNTED} If it is in Hessen or the Saarland (or, for a matter begun before their switch to the 4th "
    "day, in Baden-Württemberg, Bayern or Mecklenburg-Vorpommern), the letter counts as delivered on Fri 12 Dec 2025 "
    "and the deadline is Mon 12 Jan 2026: it must arrive by then, so send it by Tue 6 Jan 2026."
)


def test_an_unknown_land_counts_the_4th_day_and_names_the_3rd_days_deadline() -> None:
    """Federal law and every Land but Hessen and the Saarland count the 4th day (§ 41 Abs. 2 VwVfG): without the
    sender's Land that day is counted, and a note names the deadline from the 3rd, which counts in those two, with
    its own send-by date — "please check" (``medium``), never ``high``."""
    spec = notice_spec(legal_basis="§ 70 VwGO")
    receipt = compute_due(spec, ctx(today="2025-12-10", document_date="2025-12-09", delivery_scope="vwvfg"))
    assert (receipt.due_date, receipt.confidence) == ("2026-01-13", "medium")
    assert receipt.warnings == [_FOURTH_NOTE]
    assert "vwvfg_land_days" in receipt.rule_ids and receipt.steps[1].rule_id == "vwvfg_41_2"
    # the sender's Land known: its own day, nothing to check
    for land, due in (("NW", "2026-01-13"), ("HE", "2026-01-12")):
        known = compute_due(
            spec, ctx(today="2025-12-10", region=land, document_date="2025-12-09", delivery_scope="vwvfg")
        )
        assert (known.due_date, known.confidence, known.warnings) == (due, "high", [])
    # the 3rd and the 4th day give the same deadline (Sun 8 Feb moves to Mon 9 Feb): no note
    same = compute_due(spec, ctx(today="2026-01-05", document_date="2026-01-05", delivery_scope="vwvfg"))
    assert (same.due_date, same.confidence, same.warnings) == ("2026-02-09", "high", [])
    # an unknown sender too: its own doubt, and this one
    unknown = compute_due(spec, ctx(today="2025-12-10", document_date="2025-12-09"))
    assert unknown.due_date == "2026-01-13" and _FOURTH_NOTE in unknown.warnings


LAND_SIGNS_KEEP_THE_3RD_DAY = [
    pytest.param({"sender_land_signs": frozenset({"HE"})}, id="sign-of-hessen"),
    pytest.param({"sender_land_signs": frozenset({"NW", "SL"})}, id="sign-of-saarland"),
    pytest.param({"recipient_region": "HE"}, id="the-person-lives-in-hessen"),
    pytest.param(
        {"recipient_region": "SL", "sender_land_signs": frozenset({"BY"})}, id="the-person-in-saarland"
    ),
]


@pytest.mark.parametrize("fields", LAND_SIGNS_KEEP_THE_3RD_DAY)
def test_a_sign_of_hessen_or_the_saarland_keeps_the_3rd_day(fields: dict[str, Any]) -> None:
    """A postcode or the name of Hessen or the Saarland on the letter, or the person's own Land, is a sign the authority
    may be there: without its Land the earlier 3rd day is kept, with the warning that the Land's rule isn't confirmed.
    A sign is never the sender's Land (ADR 0019): the holidays stay nationwide."""
    receipt = compute_due(
        notice_spec(legal_basis="§ 70 VwGO"),
        ctx(today="2025-12-10", document_date="2025-12-09", delivery_scope="vwvfg", **fields),
    )
    assert (receipt.due_date, receipt.confidence) == ("2026-01-12", "medium")
    assert receipt.warnings == [LAND_DAYS_UNCONFIRMED]
    assert receipt.holiday_calendar.startswith("Germany")


def test_a_federal_authority_counts_the_4th_day_without_a_doubt_about_its_land() -> None:
    """The federal VwVfG counts the 4th day wherever a federal authority sits (§ 1 Abs. 1 Nr. 1, § 41 Abs. 2 VwVfG):
    no note, whatever the letter shows of a Land."""
    for fields in (
        {},
        {"sender_land_signs": frozenset({"HE"})},
        {"recipient_region": "SL"},
        {"region": "HE"},
    ):
        receipt = compute_due(
            notice_spec(legal_basis="§ 70 VwGO"),
            ctx(
                today="2025-12-10",
                document_date="2025-12-09",
                delivery_scope="vwvfg",
                federal_authority=True,
                **fields,
            ),
        )
        assert (receipt.due_date, receipt.confidence, receipt.warnings) == ("2026-01-13", "high", []), fields
        assert receipt.steps[1].label.startswith(
            "A federal authority's letter counts as delivered on the 4th day"
        )


def test_a_period_counted_back_from_the_delivery_day_keeps_the_3rd_day() -> None:
    """Counted backwards, a later delivery day makes the date later: without the Land the 3rd day is kept."""
    spec = notice_spec(amount=-1, unit="weeks", nature="declaration")
    receipt = compute_due(spec, ctx(today="2025-12-01", document_date="2025-12-09", delivery_scope="vwvfg"))
    assert receipt.due_date == "2025-12-04" and LAND_DAYS_UNCONFIRMED in receipt.warnings
    assert not any(warning.startswith(FOURTH_DAY_COUNTED) for warning in receipt.warnings)


OLDER_MATTER_SEND_BY_ENDINGS = [
    # the receipt's own send-by for the later date is Wed 7 Jan: a day short of the earlier deadline
    ("2025-12-01", "objection", ": it must arrive by then, so send it by Tue 6 Jan 2026."),
    # a bank transfer needs one bank business day, as on the receipt
    ("2025-12-01", "payment", ": it must arrive by then, so send it by Fri 9 Jan 2026."),
    # past the earlier send-by day, as the receipt says once its own has passed
    (
        "2026-01-08",
        "objection",
        ": it must arrive by then, so send it today by the fastest channel allowed (online, fax or in person).",
    ),
    ("2026-01-13", "objection", ", which has already passed."),
    # nothing to send: no send-by date on the receipt either
    ("2025-12-01", "other", ": act by then to be safe."),
]


def test_an_older_matter_s_note_says_when_to_send() -> None:
    """The earlier deadline is the day it must arrive: the note gives its own send-by date, the way the receipt
    counts one for the later date, so posting on the receipt's send-by day is never a day short."""

    def check(today: str, nature: str, ending: str) -> None:
        receipt = compute_due(
            notice_spec(legal_basis="§ 70 VwGO", nature=nature),
            ctx(today=today, region="MV", document_date="2025-12-09", delivery_scope="vwvfg"),
        )
        assert receipt.due_date == "2026-01-13"
        assert _MV_RULE + ending in receipt.warnings, receipt.warnings

    check_rows(OLDER_MATTER_SEND_BY_ENDINGS, check)


def test_an_older_matter_s_note_counts_the_period_the_deadline_uses() -> None:
    """When the law's shorter period replaces the letter's, the older matter's deadline runs with the law's
    too: the note names it (and the date is one level less confident than with the period warning alone)."""
    receipt = compute_due(
        notice_spec(legal_basis="§ 70 VwGO", amount=2),
        ctx(today="2024-12-01", region="BW", document_date="2025-02-07", delivery_scope="vwvfg"),
    )
    assert (receipt.due_date, receipt.confidence) == ("2025-03-11", "low"), receipt.warnings
    assert "vwvfg_land_old_procedures" in receipt.rule_ids
    notes = [w for w in receipt.warnings if w.startswith(_OLDER.format("Baden-Württemberg"))]
    assert len(notes) == 1 and "Mon 10 Feb 2025" in notes[0] and "the deadline is Mon 10 Mar 2025" in notes[0]


OLDER_MATTER_SWITCH_DAYS = [
    ("MV", "2025-12-09", "1 January 2025"),
    ("BW", "2025-02-07", "7 February 2025"),
    ("BY", "2026-02-10", "1 January 2025"),
]


def test_an_older_matter_s_note_is_found_by_its_rule() -> None:
    """The calendar file, the morning notification and the web app's Today find the note by its rule id (the web
    app reads the same id): the note itself and the Land's switch day; none on a receipt without the rule, or whose
    rule's note isn't there (never another warning instead)."""

    def check(region: str, posted: str, switch: str) -> None:
        receipt = compute_due(
            notice_spec(legal_basis="§ 70 VwGO"),
            ctx(today="2024-12-01", region=region, document_date=posted, delivery_scope="vwvfg"),
        )
        note = older_matter_note(receipt)
        assert OLDER_MATTER_RULE in receipt.rule_ids
        assert (
            note is not None
            and note in receipt.warnings
            and note.startswith(_OLDER.format(REGION_NAMES[region]))
        )
        assert older_matter_switch(receipt) == switch
        other = [w for w in receipt.warnings if w != note] + ["The letter's period is longer than the law's."]
        without = receipt.model_copy(update={"warnings": other})
        assert older_matter_note(without) is None and older_matter_switch(without) is None
        plain = compute_due(
            notice_spec(legal_basis="§ 70 VwGO"),
            ctx(today="2024-12-01", region="NW", document_date=posted, delivery_scope="vwvfg"),
        )
        assert OLDER_MATTER_RULE not in plain.rule_ids
        assert older_matter_note(plain) is None and older_matter_switch(plain) is None
        assert older_matter_note(None) is None and older_matter_switch(None) is None
        web = Path(__file__).resolve().parents[1] / "web" / "src" / "features" / "today" / "selection.ts"
        assert f'OLDER_MATTER_RULE = "{OLDER_MATTER_RULE}"' in web.read_text(encoding="utf-8")

    check_rows(OLDER_MATTER_SWITCH_DAYS, check)


def test_an_older_matter_s_note_only_on_a_period_counted_forward() -> None:
    receipt = compute_due(
        notice_spec(legal_basis=None, amount=-1, nature="notice"),
        ctx(today="2024-12-01", region="MV", document_date="2025-12-09", delivery_scope="vwvfg"),
    )
    assert receipt.due_date is not None
    assert "vwvfg_land_old_procedures" not in receipt.rule_ids
    assert not any(w.startswith(_OLDER.format("Mecklenburg-Vorpommern")) for w in receipt.warnings)


EXPLICIT_EVENT_DEADLINES = [
    pytest.param("2026-09-07", 1, "months", "NW", "§ 355 AO", "2026-10-07", id="fristbeginn-bekanntgabe-mon"),
    pytest.param("2026-10-31", 1, "months", "HE", "§ 70 VwGO", "2026-11-30", id="vwgo70-pzu-saturday"),
    pytest.param("2026-10-12", 1, "months", "NW", "§ 70 VwGO", "2026-11-12", id="vwzg-pzu-envelope"),
    pytest.param("2026-10-15", 1, "months", "NW", "§ 70 VwGO", "2026-11-16", id="vwzg-rueckschein"),
    pytest.param("2026-10-16", 1, "months", "HE", "§ 74 VwGO", "2026-11-16", id="klage-vg-frankfurt-pzu"),
    pytest.param("2026-09-10", 1, "months", "NW", "§ 355 AO", "2026-10-12", id="ao355-steueranmeldung"),
    pytest.param("2026-10-15", 3, "months", "NW", "§ 84 SGG", "2027-01-15", id="sgg84-abroad-3-months"),
    pytest.param("2026-10-03", 1, "months", "NW", "§ 70 VwGO", "2026-11-03", id="link-sat-oct-3"),
    pytest.param("2025-10-31", 1, "months", "BY", "§ 355 AO", "2025-12-01", id="link-bavaria"),
    pytest.param("2026-09-18", 1, "months", "NW", "§ 355 AO", "2026-10-19", id="link-fri-sep-18"),
    pytest.param("2026-09-17", 2, "weeks", "BY", "§ 67 OWiG", "2026-10-01", id="owig67-thursday"),
    pytest.param(
        "2026-09-19", 2, "weeks", "NW", "§ 67 OWiG", "2026-10-05", id="owig67-substitute-delivery-sat"
    ),
    pytest.param("2026-12-11", 2, "weeks", "BE", "§ 67 OWiG", "2026-12-28", id="owig67-christmas"),
    pytest.param(
        "2026-10-16", 2, "weeks", "NI", "§ 67 OWiG", "2026-10-30", id="owig55-later-bussgeldbescheid"
    ),
    pytest.param("2026-09-23", 2, "weeks", "BW", "§ 410 StPO", "2026-10-07", id="stpo410-stuttgart"),
    pytest.param(
        "2026-11-04", 2, "weeks", "SN", "§ 410 StPO", "2026-11-19", id="stpo410-dresden-buss-und-bettag"
    ),
    pytest.param("2026-11-04", 2, "weeks", "BY", "§ 410 StPO", "2026-11-18", id="stpo410-muenchen"),
    pytest.param("2026-10-17", 2, "weeks", "NI", "§ 410 StPO", "2026-11-02", id="stpo410-hannover-saturday"),
    pytest.param("2026-12-18", 2, "weeks", "HH", "§ 410 StPO", "2027-01-04", id="stpo410-hamburg-new-year"),
    pytest.param("2026-09-28", 2, "weeks", "NW", None, "2026-10-12", id="authority-two-weeks-hearing"),
    pytest.param("2026-10-17", 14, "days", "NW", None, "2026-11-02", id="widerruf-193-applies"),
    pytest.param("2026-09-21", 10, "days", "NW", None, "2026-10-01", id="fristende-10-days"),
]


def test_explicit_event_deadlines() -> None:
    def check(event: str, amount: int, unit: str, region: str, basis: str | None, expected: str) -> None:
        spec = DateSpec(
            type="relative",
            anchor="explicit_date",
            anchor_date=event,
            amount=amount,
            unit=unit,  # type: ignore[arg-type]
            nature="objection" if basis else "declaration",
            legal_basis=basis,
        )
        receipt = compute_due(spec, ctx(region=region))
        assert receipt.due_date == expected
        klage = "klage_1_month" in receipt.rule_ids
        assert receipt.confidence == ("medium" if klage else "high"), receipt.warnings

    check_rows(EXPLICIT_EVENT_DEADLINES, check)


def test_owig_week_period_uses_stpo_43() -> None:
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2026-09-19",
        amount=2,
        unit="weeks",
        nature="objection",
        legal_basis="§ 67 Abs. 1 OWiG",
    )
    receipt = compute_due(spec, ctx(region="NW"))
    assert "stpo_43" in receipt.rule_ids and "owig_67" in receipt.rule_ids
    assert receipt.summary == (
        "Two weeks after Sat 19 Sep 2026 is Sat 3 Oct 2026, a public holiday, Tag der Deutschen Einheit, "
        "so the deadline moves to Mon 5 Oct 2026."
    )


def test_fine_sent_by_uebergabe_einschreiben() -> None:
    """owig67: Übergabe-Einschreiben posted Mon 21 Sep 2026 → delivered Fri 25 Sep → Fri 9 Oct 2026.

    A DateSpec cannot tell an Übergabe-Einschreiben (4th day, § 4 Abs. 2 VwZG) from a yellow envelope or
    a Rückschein, which are usually delivered earlier. So the 4th-day fiction is not applied to fines:
    counted from the letter's date the deadline is Mon 5 Oct, the earliest plausible date (research
    correction: "Einschreiben = 4th day could give a later date than the true Zustellung").
    """
    spec = notice_spec(amount=2, unit="weeks", legal_basis="§ 67 OWiG")
    receipt = compute_due(spec, ctx(region="NW", document_date="2026-09-21", delivery_scope="vwvfg"))
    assert receipt.due_date == "2026-10-05"
    assert receipt.confidence == "medium"  # counted from the letter's date, not the envelope
    assert receipt.summary == "Two weeks after the letter's date (Mon 21 Sep 2026) is Mon 5 Oct 2026."
    assert "vwvfg_41_2" not in receipt.rule_ids
    assert not any(step.rule_id in ("vwvfg_41_2", "vwvfg_land_days") for step in receipt.steps)
    assert any("Übergabe-Einschreiben the 4th day" in w and "yellow envelope" in w for w in receipt.warnings)
    # With the envelope date as an explicit anchor the week period runs from it (§ 43 StPO).
    served = compute_due(
        DateSpec(**{**spec.model_dump(), "anchor": "explicit_date", "anchor_date": "2026-09-25"}),
        ctx(region="NW", document_date="2026-09-21", delivery_scope="vwvfg"),
    )
    assert served.due_date == "2026-10-09" and served.confidence == "high"


def test_owig_counted_from_letter_date_warns() -> None:
    spec = DateSpec(
        type="relative",
        anchor="document_date",
        amount=2,
        unit="weeks",
        nature="objection",
        legal_basis="§ 67 OWiG",
    )
    receipt = compute_due(spec, ctx(region="NW", document_date="2026-09-17"))
    assert receipt.due_date == "2026-10-01"
    assert receipt.confidence == "medium"
    assert any("yellow envelope" in w for w in receipt.warnings)


# --------------------------------------------------------------------------- receipt & anchors


def test_early_receipt_is_irrelevant() -> None:
    """early: Finanzamt posted Mon 14 Sep, found Wed 16 Sep → Bekanntgabe Fri 18 Sep → Mon 19 Oct."""
    receipt = compute_due(
        notice_spec(legal_basis="§ 355 AO"),
        ctx(
            region="NW",
            document_date="2026-09-14",
            received_date="2026-09-16",
            received_confirmed=True,
            delivery_scope="ao",
        ),
    )
    assert receipt.due_date == "2026-10-19"
    assert "early_receipt" in receipt.rule_ids
    assert receipt.confidence == "high"


def test_bsg_three_day_era_early_receipt() -> None:
    """early/sgbx: posted Wed 26 Sep 2007, received Fri 28 Sep → Sat 29 Sep → Klage Mon 29 Oct 2007."""
    receipt = compute_due(
        notice_spec(legal_basis="§ 87 SGG"),
        ctx(
            today=D("2007-09-28"),
            document_date="2007-09-26",
            received_date="2007-09-28",
            received_confirmed=True,
            delivery_scope="sgbx",
            region="NW",
        ),
    )
    assert receipt.due_date == "2007-10-29"


def test_pre_dated_letter_counts_from_arrival() -> None:
    """early: dated Fri 16 Oct but received Thu 15 Oct → safe Bekanntgabe 15 Oct → Mon 16 Nov."""
    receipt = compute_due(
        notice_spec(legal_basis="§ 355 AO"),
        ctx(
            region="NW",
            document_date="2026-10-16",
            received_date="2026-10-15",
            received_confirmed=True,
            delivery_scope="ao",
        ),
    )
    assert receipt.due_date == "2026-11-16"
    assert receipt.confidence == "medium"
    assert receipt.summary.startswith("The letter arrived on Thu 15 Oct, before its printed date")


LATE_RECEIPTS = [
    pytest.param("2026-09-14", "2026-09-22", "ao", "2026-10-19", "Thu 22 Oct 2026", id="late-imprint"),
    pytest.param(
        "2026-09-21",
        "2026-09-28",
        "vwvfg",
        "2026-10-26",
        "Wed 28 Oct 2026",
        id="vwvfg-koeln-late-receipt",
    ),
    pytest.param(
        "2026-10-16", "2026-11-04", "ao", "2026-11-20", "Fri 4 Dec 2026", id="anchor-received-weeks-later"
    ),
]


def test_late_receipt_keeps_safe_date_and_notes_alternative() -> None:
    def check(doc: str, received: str, scope: str, expected: str, alternative: str) -> None:
        receipt = compute_due(
            notice_spec(legal_basis="§ 355 AO" if scope == "ao" else "§ 70 VwGO"),
            ctx(
                region="NW",
                document_date=doc,
                received_date=received,
                received_confirmed=True,
                delivery_scope=scope,
                today=D("2026-09-14"),
            ),
        )
        assert receipt.due_date == expected
        assert "late_receipt" in receipt.rule_ids
        assert any(alternative in w for w in receipt.warnings)

    check_rows(LATE_RECEIPTS, check)


def test_opening_a_tax_decision_in_elster_later_moves_nothing_since_2026() -> None:
    """§ 122a Abs. 4 AO counts from the provision alone; for a decision of 2025 the later day could still count."""

    def elster(provided: str, opened: str, today: str, **kw: Any) -> ComputationReceipt:
        return compute_due(
            notice_spec(**{"legal_basis": "§ 355 AO", "delivery_rule": "de_admin_portal", **kw}),
            ctx(
                region="NW",
                document_date=provided,
                received_date=opened,
                received_confirmed=True,
                delivery_scope="ao",
                today=D(today),
            ),
        )

    running = elster("2027-01-11", "2027-02-03", "2027-02-05")
    assert running.due_date == "2027-02-15" and "late_receipt" not in running.rule_ids
    [note] = [w for w in running.warnings if "You told us" in w]
    assert (
        "That doesn't move this deadline if the decision was put in ELSTER" in note and "Mar 2027" not in note
    )
    assert "If it came by post, a later arrival you can show" in note and "§ 110 AO" not in note
    passed = elster("2027-01-11", "2027-02-03", "2027-02-16")
    assert passed.due_date == "2027-02-15" and any("Wiedereinsetzung, § 110 AO" in w for w in passed.warnings)
    payment = elster("2027-01-11", "2027-02-03", "2027-02-16", nature="payment", legal_basis=None)
    assert any("That doesn't move" in w for w in payment.warnings)  # no objection to accept late
    assert not any("§ 110 AO" in w for w in payment.warnings)
    before = elster("2025-12-01", "2025-12-29", "2025-12-30")
    assert "late_receipt" in before.rule_ids and any("instead" in w for w in before.warnings)


def test_late_receipt_without_shift() -> None:
    spec = notice_spec(nature="other", legal_basis=None)
    receipt = compute_due(
        spec,
        ctx(
            region="NW",
            document_date="2026-09-14",
            received_date="2026-10-01",
            received_confirmed=True,
            delivery_scope="ao",
        ),
    )
    assert receipt.due_date == "2026-10-18"  # Fri 18 Sep + 1 month, a Sunday: no shift for "other"
    assert any("Sun 1 Nov 2026 instead" in w for w in receipt.warnings)


def test_unconfirmed_received_date_is_ignored() -> None:
    receipt = compute_due(
        notice_spec(legal_basis="§ 355 AO"),
        ctx(region="NW", document_date="2026-09-14", received_date="2026-09-22", delivery_scope="ao"),
    )
    assert receipt.due_date == "2026-10-19"
    assert "late_receipt" not in receipt.rule_ids


def test_a_later_posting_date_the_letter_doesnt_write_is_please_check() -> None:
    """anchor: the reading says the letter was posted Mon 19 Oct (dated Fri 16 Oct). Research: Fri 23 Oct → Mon 23
    Nov; the verdict keeps the letter's date as the posting day while the later one is not grounded — here no page
    text writes it — and the later day may be the real one: one level less confident, please check."""
    receipt = compute_due(
        notice_spec(anchor_date="2026-10-19", legal_basis="§ 355 AO"),
        ctx(region="NW", document_date="2026-10-16", delivery_scope="ao"),
    )
    assert receipt.due_date == "2026-11-20"
    assert any("Mon 19 Oct 2026 as the posting day" in w for w in receipt.warnings)
    assert any("wasn't found in the letter's text" in w for w in receipt.warnings)
    assert receipt.confidence == "medium"
    # written on the letter's visible text, but not as its posting day (a due day, its deemed-delivery day, an
    # e-mail's header): still the letter's date
    printed = compute_due(
        notice_spec(anchor_date="2026-10-19", legal_basis="§ 355 AO"),
        ctx(
            region="NW",
            document_date="2026-10-16",
            delivery_scope="ao",
            printed_days=frozenset({D("2026-10-19")}),
        ),
    )
    assert printed.due_date == "2026-11-20" and printed.confidence == "medium"
    assert any("beside a word for sending it" in w for w in printed.warnings)
    # written beside a word for sending it: counted from it, the research's date — but code didn't find it as a
    # posting day in a wording it knows, so "please check"
    beside = compute_due(
        notice_spec(anchor_date="2026-10-19", legal_basis="§ 355 AO"),
        ctx(
            region="NW",
            document_date="2026-10-16",
            delivery_scope="ao",
            posting_word_days=frozenset({D("2026-10-19")}),
        ),
    )
    assert beside.due_date == "2026-11-23"
    assert beside.confidence == "medium"
    assert any("the posting day as read from the letter" in w for w in beside.warnings)


def test_earlier_posting_date_is_used() -> None:
    receipt = compute_due(
        notice_spec(anchor_date="2026-10-19", legal_basis="§ 355 AO"),
        ctx(region="NW", document_date="2026-10-20", delivery_scope="ao"),
    )
    assert receipt.due_date == "2026-11-23"
    assert receipt.summary.startswith("Letter sent Mon 19 Oct 2026 counts as delivered on Fri 23 Oct")
    # a letter is posted on its date or later: the earlier day may be misread, so please check
    assert receipt.confidence == "medium"
    assert any("before its date (Tue 20 Oct 2026)" in w for w in receipt.warnings)
    # without the letter's date nothing contradicts it
    posted_only = compute_due(notice_spec(anchor_date="2026-10-19"), ctx(region="NW", delivery_scope="ao"))
    assert posted_only.due_date == "2026-11-23"
    assert not any("as the posting day" in w for w in posted_only.warnings)


def test_tax_fiction_day_needs_holiday_at_both_places() -> None:
    """feiertage verdict: the fiction day moves for a regional holiday only if it applies at both places.
    Posted Thu 28 Oct 2027 → Mon 1 Nov 2027 (Allerheiligen in NW)."""
    both = compute_due(
        notice_spec(legal_basis="§ 355 AO"),
        ctx(
            today=D("2027-10-28"),
            region="NW",
            recipient_region="NW",
            document_date="2027-10-28",
            delivery_scope="ao",
        ),
    )
    assert both.due_date == "2027-12-02"  # delivered Tue 2 Nov
    assert both.confidence == "high"
    unknown = compute_due(
        notice_spec(legal_basis="§ 355 AO"),
        ctx(today=D("2027-10-28"), region="NW", document_date="2027-10-28", delivery_scope="ao"),
    )
    assert unknown.due_date == "2027-12-01"  # delivered Mon 1 Nov (earlier, safe)
    assert unknown.confidence == "medium"
    assert any("if you live in the same Land" in w for w in unknown.warnings)


def test_bfh_vi_r_18_22_three_day_era() -> None:
    """late: posted Fri 15 Jun 2018 → Mon 18 Jun → Einspruch deadline Wed 18 Jul 2018."""
    receipt = compute_due(
        notice_spec(legal_basis="§ 355 AO"),
        ctx(today=D("2018-06-15"), document_date="2018-06-15", delivery_scope="ao", region="NW"),
    )
    assert receipt.due_date == "2018-07-18"


def test_bfh_ix_b_95_25_without_rebuttal() -> None:
    """ao: Bescheid posted Fri 7 Feb 2025 → Tue 11 Feb → Klagefrist Tue 11 Mar 2025 without rebuttal."""
    receipt = compute_due(
        notice_spec(legal_basis="§ 47 FGO"),
        ctx(today=D("2025-02-07"), document_date="2025-02-07", delivery_scope="ao", region="NW"),
    )
    assert receipt.due_date == "2025-03-11"


#: An authority's letter sent electronically: (letter's date, scope, region, legal basis, today or None for TODAY,
#: due, a rule the receipt must cite or None).
ELECTRONIC_DELIVERIES = [
    # elster: made available Fri 25 Sep 2026 → Tue 29 Sep → Thu 29 Oct; Thu 2 Apr 2026 → Tue 7 Apr → Thu 7 May
    ("2026-09-25", "ao", "NW", "§ 355 AO", "2026-04-01", "2026-10-29", None),
    ("2026-04-02", "ao", "NW", "§ 355 AO", "2026-04-01", "2026-05-07", None),
    # ozg: federal authority e-mails Fri 30 Oct 2026 → Tue 3 Nov → Thu 3 Dec
    ("2026-10-30", "vwvfg", "BE", "§ 70 VwGO", None, "2026-12-03", None),
    # ao2a: Einspruchsentscheidung e-mailed Wed 23 Dec 2026 → Mon 28 Dec → Klage Thu 28 Jan 2027
    ("2026-12-23", "ao", "NW", "§ 47 FGO", None, "2027-01-28", "ao_122_2a"),
]


def test_elster_and_federal_email_examples() -> None:
    def check(
        doc: str, scope: str, region: str, basis: str, today: str | None, expected: str, rule: str | None
    ) -> None:
        on = {"today": D(today)} if today else {}
        receipt = compute_due(
            notice_spec(delivery_rule="de_admin_electronic", legal_basis=basis),
            ctx(document_date=doc, delivery_scope=scope, region=region, **on),
        )
        assert receipt.due_date == expected
        if rule is not None:
            assert rule in receipt.rule_ids

    check_rows(ELECTRONIC_DELIVERIES, check)


def test_a_period_from_receipt_counts_from_the_confirmed_arrival_or_falls_back() -> None:
    spec = DateSpec(type="relative", anchor="receipt", amount=14, unit="days", nature="payment")
    # a confirmed arrival day: counted from it
    receipt = compute_due(
        spec,
        ctx(region="NW", document_date="2026-09-10", received_date="2026-09-14", received_confirmed=True),
    )
    assert receipt.due_date == "2026-09-28"
    assert receipt.confidence == "high"
    assert receipt.summary == "14 days after the day you received it (Mon 14 Sep 2026) is Mon 28 Sep 2026."
    # an unconfirmed arrival day: counted from the letter's date, and said so
    receipt = compute_due(spec, ctx(region="NW", document_date="2026-09-10", received_date="2026-09-14"))
    assert receipt.due_date == "2026-09-24"
    assert receipt.confidence == "low"
    assert ASSUMED_RECEIPT_WARNING in receipt.warnings
    # no date at all: no due date
    receipt = compute_due(spec, ctx(region="NW"))
    assert receipt.due_date is None
    assert receipt.confidence == "low"


MISSING_INPUTS = [
    (DateSpec(type="relative", anchor="document_date", amount=1, unit="months"), {}),
    (
        DateSpec(
            type="relative",
            anchor="deemed_delivery",
            amount=1,
            unit="months",
            delivery_rule="de_admin_post",
        ),
        {},
    ),
    (DateSpec(type="relative", anchor="explicit_date", anchor_date="soon", amount=1, unit="months"), {}),
    (DateSpec(type="relative", amount=1, unit="months"), {}),
    (DateSpec(type="relative", anchor="document_date", unit="months"), {"document_date": "2026-09-01"}),
    (DateSpec(type="fixed", date="31.10.2026"), {}),
]
MISSING_INPUT_IDS = [
    "no-document-date",
    "no-posting-date",
    "unreadable-anchor",
    "no-anchor-no-date",
    "no-amount",
    "bad-fixed-date",
]


def test_missing_inputs_give_no_date_and_low_confidence() -> None:
    def check(spec: DateSpec, context: dict[str, Any]) -> None:
        receipt = compute_due(spec, ctx(**context))
        assert receipt.due_date is None
        assert receipt.confidence == "low"
        assert receipt.warnings
        assert receipt.summary.startswith("No date could be computed")

    check_rows(
        [pytest.param(*row, id=name) for row, name in zip(MISSING_INPUTS, MISSING_INPUT_IDS, strict=True)],
        check,
    )


def test_missing_anchor_counts_from_document_date() -> None:
    spec = DateSpec(type="relative", amount=14, unit="days", nature="payment")
    receipt = compute_due(spec, ctx(region="NW", document_date="2026-09-10"))
    assert receipt.due_date == "2026-09-24"
    assert receipt.confidence == "medium"


def test_today_anchor() -> None:
    spec = DateSpec(type="relative", anchor="today", amount=2, unit="weeks", nature="other")
    receipt = compute_due(spec, ctx(region="NW"))
    assert receipt.due_date == "2026-10-09"
    assert receipt.send_by is None
    assert receipt.summary == "Two weeks after today (Fri 25 Sep 2026) is Fri 9 Oct 2026."


def test_deemed_delivery_without_rule_assumes_post_and_unknown_scope() -> None:
    spec = DateSpec(type="relative", anchor="deemed_delivery", amount=1, unit="months", nature="objection")
    receipt = compute_due(spec, ctx(region="NW", document_date="2026-09-15"))
    # Unknown sender: 4th day (NW confirmed), never moved → Sat 19 Sep → Mon 19 Oct.
    assert receipt.due_date == "2026-10-19"
    assert receipt.confidence == "low"  # two soft reasons: channel assumed, law unknown
    assert len(receipt.warnings) == 2


def test_delivery_rule_on_document_date_anchor() -> None:
    spec = DateSpec(
        type="relative",
        anchor="document_date",
        amount=1,
        unit="months",
        delivery_rule="de_admin_post",
        nature="objection",
    )
    receipt = compute_due(spec, ctx(region="NW", document_date="2026-09-15", delivery_scope="ao"))
    assert receipt.due_date == "2026-10-21"


# ----------------------------------------------------------------------- statutes & confidence


def test_statute_mismatch_uses_earlier_date() -> None:
    receipt = compute_due(
        notice_spec(amount=6, unit="weeks", legal_basis="§ 355 AO"),
        ctx(region="NW", document_date="2026-09-15", delivery_scope="ao"),
    )
    assert receipt.due_date == "2026-10-21"  # one month (statutory) is earlier than six weeks
    assert receipt.confidence == "medium"
    assert any("the law (§ 355 Abs. 1 AO; § 357 AO) gives one month" in w for w in receipt.warnings)
    # the other way round: the letter's shorter period is kept
    receipt = compute_due(
        notice_spec(amount=2, unit="weeks", legal_basis="§ 355 AO"),
        ctx(region="NW", document_date="2026-09-15", delivery_scope="ao"),
    )
    assert receipt.due_date == "2026-10-05"  # Mon 21 Sep + 2 weeks, earlier than the statute
    assert receipt.confidence == "medium"


def test_three_months_only_accepted_where_the_law_allows_it() -> None:
    """linkage verdict: three months only for SGG remedies after delivery abroad."""
    base = {
        "type": "relative",
        "anchor": "explicit_date",
        "anchor_date": "2026-10-15",
        "amount": 3,
        "unit": "months",
        "nature": "objection",
    }
    sgg = compute_due(DateSpec(**base, legal_basis="§ 84 SGG"), ctx(region="NW"))
    assert sgg.due_date == "2027-01-15" and sgg.confidence == "high"
    klage = compute_due(DateSpec(**base, legal_basis="§ 87 SGG"), ctx(region="NW"))
    assert klage.due_date == "2027-01-15" and klage.confidence == "medium"  # get-advice warning
    vwgo = compute_due(DateSpec(**base, legal_basis="§ 74 VwGO"), ctx(region="NW"))
    assert vwgo.due_date == "2026-11-16" and vwgo.confidence == "low"  # period ≠ statute, and a Klage


def test_fourteen_days_equals_two_weeks_for_owig() -> None:
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2026-09-17",
        amount=14,
        unit="days",
        nature="objection",
        legal_basis="§ 67 OWiG",
    )
    receipt = compute_due(spec, ctx(region="BY"))
    assert receipt.due_date == "2026-10-01"
    assert receipt.confidence == "high"


STATUTE_NAMES = [
    ("§ 355 Abs. 1 AO", "ao_355"),
    ("§70 VwGO", "vwgo_70"),
    ("§ 84 Abs. 1 SGG", "sgg_84"),
    ("§ 67 OWiG", "owig_67"),
    ("§ 55 OWiG", "owig_55"),
    ("Anhörungsbogen", "owig_55"),
    ("§ 410 StPO", "stpo_410"),
    ("§ 74 VwGO", "klage_1_month"),
    ("§ 87 Abs. 1 SGG", "klage_1_month"),
    ("§ 193 BGB", None),
]


def test_statute_recognition() -> None:
    def check(text: str, rule: str | None) -> None:
        assert statute_rule(DateSpec(type="relative", legal_basis=text)) == rule

    check_rows(STATUTE_NAMES, check)


def test_anhoerungsbogen_is_a_soft_deadline() -> None:
    """owig55: dated Mon 21 Sep 2026, 'within one week' → soft reminder Mon 28 Sep, medium confidence."""
    spec = DateSpec(
        type="relative",
        anchor="document_date",
        amount=1,
        unit="weeks",
        nature="declaration",
        legal_basis="§ 55 OWiG",
    )
    receipt = compute_due(spec, ctx(region="NW", document_date="2026-09-21"))
    assert receipt.due_date == "2026-09-28"
    assert receipt.confidence == "medium"
    assert "owig_55" in receipt.rule_ids
    assert any("not a legal deadline" in w for w in receipt.warnings)


def test_region_unknown_lowers_confidence_only_when_it_matters() -> None:
    # Fronleichnam (Thu 4 Jun 2026) is a holiday in some Länder: region matters.
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2026-05-04",
        amount=1,
        unit="months",
        nature="objection",
    )
    receipt = compute_due(spec, ctx())
    assert receipt.due_date == "2026-06-04"
    assert receipt.confidence == "medium"
    assert receipt.holiday_calendar == "Germany (nationwide holidays only)"
    # No regional holiday nearby: region does not matter.
    spec = spec.model_copy(update={"anchor_date": "2026-09-01"})
    assert compute_due(spec, ctx()).confidence == "high"


def test_region_unknown_business_days_and_ao_fiction() -> None:
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2026-05-29",
        amount=5,
        unit="business_days",
        nature="other",
    )
    receipt = compute_due(spec, ctx())
    assert receipt.due_date == "2026-06-05"  # 1, 2, 3, 4 (Fronleichnam ignored), 5 Jun
    assert receipt.confidence == "medium"
    # AO fiction day on a regional holiday (Allerheiligen falls on Sunday in 2026 → use 2027: Mon 1 Nov).
    receipt = compute_due(
        notice_spec(legal_basis="§ 355 AO"),
        ctx(today=D("2027-10-25"), document_date="2027-10-28", delivery_scope="ao"),
    )
    assert receipt.due_date == "2027-12-01"
    assert receipt.confidence == "medium"
    assert len([w for w in receipt.warnings if "Holiday region unknown" in w]) == 1


def test_foreign_country_is_low_confidence() -> None:
    spec = DateSpec(type="fixed", date="2026-10-15", nature="payment")
    receipt = compute_due(spec, ctx(country="AT"))
    assert receipt.due_date == "2026-10-15"
    assert receipt.confidence == "low"


# ------------------------------------------------------------------------------- fixed dates


def test_type_none() -> None:
    receipt = compute_due(DateSpec(type="none"), ctx())
    assert receipt.due_date is None
    assert receipt.summary == "This letter doesn't set a date."


def test_tax_payment_one_business_day_early() -> None:
    """money_tax: income tax back payment, notice posted Tue 15 Sep 2026 → due Wed 21 Oct; order by Tue 20 Oct."""
    receipt = compute_due(
        notice_spec(nature="payment", legal_basis="§ 36 Abs. 4 EStG"),
        ctx(region="NW", document_date="2026-09-15", delivery_scope="ao"),
    )
    assert receipt.due_date == "2026-10-21"
    assert receipt.send_by == "2026-10-20"


def test_payment_send_by_skips_bank_closing_days() -> None:
    """money_tax verdict: banks don't process transfers on 24 and 31 December."""
    receipt = compute_due(DateSpec(type="fixed", date="2027-01-04", nature="payment"), ctx(region="NW"))
    assert receipt.send_by == "2026-12-30"
    letter = compute_due(DateSpec(type="fixed", date="2027-01-04", nature="declaration"), ctx(region="NW"))
    assert letter.send_by == "2026-12-28"  # 31, 30, 29, 28 Dec: post still counts those days


def test_fixed_date_as_written() -> None:
    receipt = compute_due(DateSpec(type="fixed", date="2026-10-15", nature="payment"), ctx(region="NW"))
    assert receipt.due_date == "2026-10-15"
    assert receipt.send_by == "2026-10-14"  # one business day for a bank transfer (§ 675s BGB)
    assert "bgb_675s" in receipt.rule_ids
    assert receipt.summary == "The date given is Thu 15 Oct 2026."


def test_a_payment_made_in_person_gets_no_send_by() -> None:
    """The residence permit's fee, paid by girocard at the appointment, carried a bank
    transfer's send-by day (§ 675s BGB). Paid in person, the due day is the day."""
    spec = DateSpec(type="fixed", date="2026-10-14", time="10:30", nature="payment")
    receipt = compute_due(spec, replace(ctx(region="NW"), in_person=True))
    assert (receipt.due_date, receipt.send_by) == ("2026-10-14", None)
    assert "bgb_675s" not in receipt.rule_ids
    assert receipt.summary == "The date given is Wed 14 Oct 2026."
    # a period counted to a payment made in person has no transfer day either
    relative = notice_spec(nature="payment")
    counted = compute_due(relative, replace(ctx(region="NW", document_date="2026-09-15"), in_person=True))
    assert counted.due_date is not None and counted.send_by is None
    # a deadline to declare something keeps its posting day: only the transfer's is left out
    letter = DateSpec(type="fixed", date="2026-10-14", nature="declaration")
    assert compute_due(letter, replace(ctx(region="NW"), in_person=True)).send_by is not None


def test_a_collected_payment_gets_no_send_by() -> None:
    """A direct debit (or money coming in) got a bank transfer's send-by day. The
    sender collects it — nothing to transfer ahead, so no send-by day and no § 675s BGB step."""
    spec = DateSpec(type="fixed", date="2026-10-01", nature="payment")
    receipt = compute_due(spec, replace(ctx(region="NW"), collected=True))
    assert (receipt.due_date, receipt.send_by) == ("2026-10-01", None)
    assert "bgb_675s" not in receipt.rule_ids
    assert compute_due(spec, ctx(region="NW")).send_by == "2026-09-30"


# the Deutschlandticket's sentence on the university's re-registration letter
_UNI = "Falls Sie ein Deutschlandticket im Abonnement besitzen, denken Sie bitte daran, dieses rechtzeitig zum 31.03.2027 zu kündigen."


def test_a_notice_for_a_named_end_is_not_a_receive_by_date() -> None:
    """The words "rechtzeitig zum 31.03.2027 zu kündigen" name the day the subscription
    should END; it was filed as "must arrive by Wed 31 Mar 2027" with high confidence, three weeks after the
    contract's real deadline (the 10th). The engine counts back one month — the most a consumer contract may
    ask (§ 309 Nr. 9 BGB) —, never moves that day later and says to check the contract (low)."""
    spec = DateSpec(
        type="fixed", date="2027-03-31", nature="notice", text="rechtzeitig zum 31.03.2027", shift_rule="none"
    )
    receipt = compute_due(spec, replace(ctx(today=D("2026-09-28")), quote=_UNI))
    assert receipt.due_date == "2027-02-28"  # one month before 31 Mar (§ 188 BGB counted back)
    assert receipt.safe_date == "2027-02-26"  # a Sunday: notice deadlines never move later
    assert receipt.send_by == "2027-02-22"
    assert receipt.confidence == "low"
    assert receipt.warnings[0].startswith(
        "The letter gives the day the contract should end (Wed 31 Mar 2027), not the day your cancellation"
    )
    assert "up to three months" in receipt.warnings[0]
    assert {"date_as_written", "bgb_309_9_new", "notice_no_shift", "safe_date"} <= set(receipt.rule_ids)
    assert receipt.summary.startswith(
        "To end the contract on Wed 31 Mar 2027, the cancellation must arrive by"
    )
    # the day before the end: the end is always later than the day it must arrive
    assert D(receipt.due_date) < D(spec.date or "")
    # region unknown: a regional holiday could make the day before it earlier; with the region, it's known
    nw = compute_due(spec, replace(ctx(today=D("2026-09-28"), region="NW"), quote=_UNI))
    assert nw.due_date == "2027-02-28" and nw.holiday_calendar == "Nordrhein-Westfalen"


NOTICE_WORDS = [
    ("rechtzeitig zum 31.03.2027", _UNI, True),
    ("zum 31.12.2026", "Eine Kündigung ist zum 31.12.2026 möglich.", True),
    ("zum Ablauf des 31.12.2026", "Sie können zum Ablauf des 31.12.2026 kündigen.", True),
    ("mit Wirkung zum 31.12.2026", None, True),
    ("effective 31 March 2027", "Please cancel effective 31 March 2027.", True),
    # the day the notice must arrive, whatever else the sentence says
    ("bis zum 31.03.2027", "Die Kündigung muss bis zum 31.03.2027 bei uns eingehen.", False),
    ("zum 30.09.2026", "Ihre Kündigung muss uns spätestens zum 30.09.2026 vorliegen.", False),
    ("zum 30.09.2026", "Die Kündigung muss zum 30.09.2026 bei uns sein.", False),
    ("31 March 2027", "Your cancellation must reach us by 31 March 2027.", False),
    ("31.08.2026", "Kündigen Sie bis spätestens 31.08.2026.", False),
]


def test_which_notice_words_name_an_end() -> None:
    def check(text: str, quote: str | None, end: bool) -> None:
        spec = DateSpec(type="fixed", date="2027-03-31", nature="notice", text=text, shift_rule="none")
        receipt = compute_due(spec, replace(ctx(today=D("2026-09-28")), quote=quote))
        assert (receipt.due_date != "2027-03-31") is end
        assert (receipt.confidence == "low") is end

    check_rows(NOTICE_WORDS, check)


def test_only_a_notice_names_an_end() -> None:
    """A payment "zum 01.10." is due that day: only a cancellation is counted back from an end."""
    spec = DateSpec(type="fixed", date="2026-10-01", nature="payment", text="zum 01.10.2026")
    assert compute_due(spec, ctx(region="NW")).due_date == "2026-10-01"


def test_fixed_authority_deadline_shift_only_when_asked() -> None:
    """authority: 'Belege bis zum 10.10.2026' → Mon 12 Oct 2026 (§ 108 Abs. 3 AO)."""
    spec = DateSpec(type="fixed", date="2026-10-10", nature="declaration", shift_rule="next_business_day")
    receipt = compute_due(spec, ctx(region="NW", delivery_scope="ao"))
    assert receipt.due_date == "2026-10-12"
    assert "ao_108_3" in receipt.rule_ids
    assert (
        receipt.summary
        == "The date given is Sat 10 Oct 2026, a Saturday, so the deadline moves to Mon 12 Oct 2026."
    )
    # With the default shift rule the date stays as written and a warning explains the possible shift: the safe,
    # earlier date, but the legal one may be later, so please check (medium).
    receipt = compute_due(
        spec.model_copy(update={"shift_rule": "auto"}), ctx(region="NW", delivery_scope="ao")
    )
    assert receipt.due_date == "2026-10-10"
    assert any("may legally move to Mon 12 Oct 2026" in w for w in receipt.warnings)
    assert "authority_deadline" in receipt.rule_ids
    assert receipt.confidence == "medium"


def test_a_private_senders_weekend_date_is_kept_without_citing_an_authoritys_law() -> None:
    """A payment to a private sender due Sat 10 Oct 2026 stays as written with the same warning, but its
    receipt cites no authority's procedure law (§ 108 AO, § 31 VwVfG, § 26 SGB X)."""
    spec = DateSpec(type="fixed", date="2026-10-10", nature="payment")
    receipt = compute_due(spec, ctx(region="NW"))
    assert receipt.due_date == "2026-10-10"
    assert any("may legally move to Mon 12 Oct 2026" in w for w in receipt.warnings)
    assert "authority_deadline" not in receipt.rule_ids
    assert receipt.confidence == "medium"  # § 193 BGB may move it: please check


@pytest.mark.parametrize("nature", ["objection", "payment", "declaration"])
def test_a_fixed_deadline_on_a_day_off_is_kept_but_please_check(nature: DateNature) -> None:
    """A fixed objection, payment or declaration date on a Saturday, Sunday or holiday stays as written — the
    earlier, safe date, and an authority may have set that very day (§ 31 Abs. 3 S. 2 VwVfG) — but the law may move
    it to the next working day (§ 108 Abs. 3 AO, § 31 Abs. 3 VwVfG, § 193 BGB): one soft failure, medium."""
    saturday, christmas = ("2026-12-12", "Mon 14 Dec 2026"), ("2026-12-25", "Mon 28 Dec 2026")
    for day, later in (saturday, christmas):
        spec = DateSpec(type="fixed", date=day, nature=nature)
        receipt = compute_due(spec, ctx(region="NW", delivery_scope="vwvfg"))
        assert receipt.due_date == day
        assert receipt.confidence == "medium"
        assert any(f"may legally move to {later}" in w for w in receipt.warnings)
    # on a working day nothing is in doubt
    weekday = compute_due(DateSpec(type="fixed", date="2026-12-11", nature=nature), ctx(region="NW"))
    assert weekday.confidence == "high"


def test_a_day_off_nobody_leaves_open_stays_high() -> None:
    """A payment the sender collects by direct debit, one paid in, or one paid on site is no deadline the person
    meets by sending; a day someone said never moves (``shift_rule: none``: the reading, a day the person set) is
    not left open. Its weekend day keeps the note but not the soft failure."""
    spec = DateSpec(type="fixed", date="2026-12-12", nature="payment")
    for flags in ({"collected": True}, {"in_person": True}):
        receipt = compute_due(spec, ctx(region="NW", **flags))
        assert receipt.due_date == "2026-12-12"
        assert any("may legally move to Mon 14 Dec 2026" in w for w in receipt.warnings)
        assert receipt.confidence == "high"
    kept = compute_due(
        spec.model_copy(update={"shift_rule": "none"}), ctx(region="NW", delivery_scope="vwvfg")
    )
    assert kept.due_date == "2026-12-12" and kept.confidence == "high"
    assert any("may legally move to Mon 14 Dec 2026" in w for w in kept.warnings)


def test_appointments_and_notices_on_a_day_off_are_unchanged() -> None:
    """An appointment keeps its day (§ 31 Abs. 5 VwVfG) and a notice never moves (BGH III ZR 172/04): neither is in
    doubt on a weekend, so neither is a soft failure."""
    appointment = compute_due(
        DateSpec(type="fixed", date="2026-12-12", nature="appointment"),
        ctx(region="NW", delivery_scope="vwvfg"),
    )
    assert appointment.due_date == "2026-12-12" and appointment.confidence == "high"
    notice = compute_due(
        DateSpec(type="fixed", date="2026-12-12", nature="notice", text="bis zum 12.12.2026"),
        ctx(region="NW"),
    )
    assert (
        notice.due_date == "2026-12-12" and notice.safe_date == "2026-12-11" and notice.confidence == "high"
    )


def test_fixed_shift_without_scope_and_region() -> None:
    spec = DateSpec(type="fixed", date="2026-06-03", nature="payment", shift_rule="next_business_day")
    receipt = compute_due(spec, ctx())
    assert receipt.due_date == "2026-06-03"
    assert "bgb_193" in receipt.rule_ids
    spec = DateSpec(type="fixed", date="2026-06-04", nature="payment", shift_rule="next_business_day")
    assert compute_due(spec, ctx()).confidence == "medium"  # Fronleichnam somewhere


def test_fixed_date_expressly_not_shifted() -> None:
    """authority: 'Die Frist endet am Samstag, 10.10.2026; § 31 Abs. 3 VwVfG findet keine Anwendung'."""
    spec = DateSpec(type="fixed", date="2026-10-10", nature="declaration", shift_rule="none")
    receipt = compute_due(spec, ctx(region="NW", delivery_scope="vwvfg"))
    assert receipt.due_date == "2026-10-10"


def test_appointments_never_shift() -> None:
    """authority: summons for Sat 10 Oct 2026 10:00 stays on Saturday. Its receipt cites the authority's
    procedure law (Termine keep their day) only for an authority, never for a court or a private sender."""
    spec = DateSpec(
        type="fixed", date="2026-10-10", time="10:00", nature="appointment", shift_rule="next_business_day"
    )
    receipt = compute_due(spec, ctx(region="NW"))
    assert receipt.due_date == "2026-10-10"
    assert receipt.send_by is None
    assert "authority_deadline" not in receipt.rule_ids
    assert "authority_deadline" in compute_due(spec, ctx(region="NW", delivery_scope="vwvfg")).rule_ids
    court = compute_due(spec, ctx(region="NW", delivery_scope="vwvfg", court=True))
    assert court.due_date == "2026-10-10" and "authority_deadline" not in court.rule_ids


def test_fixed_other_nature_on_weekend_is_kept() -> None:
    receipt = compute_due(DateSpec(type="fixed", date="2026-10-10", nature="other"), ctx(region="NW"))
    assert receipt.due_date == "2026-10-10"
    assert receipt.warnings == []


def test_fixed_notice_on_weekend_gets_safe_date() -> None:
    """bgb_193_nicht: contract ends 31 Jan 2027, 3 months → notice by Sat 31 Oct 2026, no shift."""
    spec = DateSpec(type="fixed", date="2026-10-31", nature="notice")
    receipt = compute_due(spec, ctx(region="NW"))
    assert receipt.due_date == "2026-10-31"
    assert receipt.safe_date == "2026-10-30"
    assert receipt.send_by == "2026-10-26"
    assert "notice_no_shift" in receipt.rule_ids
    assert receipt.summary == (
        "The notice must arrive by Sat 31 Oct 2026, a Saturday; notice deadlines don't move, so aim for Fri 30 Oct 2026."
    )


# --------------------------------------------------------------------------- notice & backwards


def test_relative_notice_backwards_from_contract_end() -> None:
    """bgb_193_nicht: 'three months to the end of the term (31.01.2027)' → Sat 31 Oct 2026."""
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2027-01-31",
        amount=-3,
        unit="months",
        nature="notice",
    )
    receipt = compute_due(spec, ctx(region="NW"))
    assert receipt.due_date == "2026-10-31"
    assert receipt.safe_date == "2026-10-30"
    assert receipt.summary.startswith("Three months before Sun 31 Jan 2027 is Sat 31 Oct 2026, a Saturday")
    # a notice never shifts, even if asked to
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2027-01-31",
        amount=-3,
        unit="months",
        nature="notice",
        shift_rule="next_business_day",
    )
    receipt = compute_due(spec, ctx(region="NW"))
    assert receipt.due_date == "2026-10-31"
    assert receipt.safe_date == "2026-10-30"


def test_relative_deadline_expressly_not_shifted() -> None:
    """authority: § 31 Abs. 3 S. 2 VwVfG lets an authority exclude the shift (shift_rule "none")."""
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2026-09-26",
        amount=2,
        unit="weeks",
        nature="declaration",
        shift_rule="none",
    )
    receipt = compute_due(spec, ctx(region="NW", delivery_scope="vwvfg"))
    assert receipt.due_date == "2026-10-10"  # a Saturday, kept


def test_relative_backwards_before_an_appointment() -> None:
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2026-10-15",
        amount=-14,
        unit="days",
        nature="other",
    )
    receipt = compute_due(spec, ctx(region="NW"))
    assert receipt.due_date == "2026-09-30"  # the full 14 days must lie before the appointment day


def test_notice_period_forward_on_business_day() -> None:
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2026-09-29",
        amount=2,
        unit="weeks",
        nature="notice",
    )
    receipt = compute_due(spec, ctx(region="NW"))
    assert receipt.due_date == receipt.safe_date == "2026-10-13"


# --------------------------------------------------------------------------------- send-by


def test_send_by_clamped_to_today_with_warning() -> None:
    spec = DateSpec(type="fixed", date="2026-09-28", nature="declaration")
    receipt = compute_due(spec, ctx(region="NW"))
    assert receipt.send_by == "2026-09-25"
    assert any("usual sending time has passed" in w for w in receipt.warnings)
    assert sending_time_passed(receipt)


def test_only_a_passed_sending_time_makes_the_due_date_the_one_that_counts() -> None:
    in_time = compute_due(DateSpec(type="fixed", date="2026-10-21", nature="objection"), ctx(region="NW"))
    assert in_time.send_by == "2026-10-15"
    assert not sending_time_passed(in_time)
    assert not sending_time_passed(None)


def test_send_by_none_when_date_has_passed() -> None:
    spec = DateSpec(type="fixed", date="2026-09-01", nature="payment")
    receipt = compute_due(spec, ctx(region="NW"))
    assert receipt.send_by is None
    assert any("has already passed" in w for w in receipt.warnings)


def test_custom_postal_buffer() -> None:
    spec = DateSpec(type="fixed", date="2026-10-21", nature="objection")
    assert compute_due(spec, ctx(region="NW"), postal_buffer_days=2).send_by == "2026-10-19"
    assert postal_buffer(Profile(postal_buffer_days=2)) == POSTAL_BUFFER_DAYS
    assert postal_buffer(Profile(postal_buffer_days=6)) == 6


# ------------------------------------------------------------------------- one-year fallback


ONE_YEAR_FALLBACKS = [
    pytest.param("2025-10-07", "NW", "2026-10-07", id="rbb-steuerbescheid"),
    pytest.param("2025-10-31", "SN", "2026-11-02", id="rbb-leipzig-saturday"),
    pytest.param("2024-02-29", "NW", "2025-02-28", id="rbb-leap-day"),
    pytest.param("2025-10-03", "NW", "2026-10-05", id="rbb-vwvfg-holiday-fiction"),
]


def test_one_year_fallback() -> None:
    def check(event: str, region: str, expected: str) -> None:
        spec = DateSpec(
            type="relative",
            anchor="explicit_date",
            anchor_date=event,
            amount=1,
            unit="months",
            nature="objection",
            legal_basis="§ 355 AO",
        )
        receipt = compute_one_year_fallback(spec, ctx(region=region, today=D(event)))
        assert receipt.due_date == expected
        assert receipt.confidence == "low"
        assert "rbb_one_year" in receipt.rule_ids
        assert receipt.warnings[0].startswith("Only if the instructions on how to object")
        assert receipt.summary.startswith("If the instructions on how to object were missing or wrong: ")

    check_rows(ONE_YEAR_FALLBACKS, check)


def test_one_year_fallback_from_deemed_delivery() -> None:
    receipt = compute_one_year_fallback(
        notice_spec(), ctx(region="NW", document_date="2026-09-15", delivery_scope="ao")
    )
    assert receipt.due_date == "2027-09-21"


def test_one_year_fallback_without_anchor() -> None:
    receipt = compute_one_year_fallback(notice_spec(), ctx(region="NW", delivery_scope="ao"))
    assert receipt.due_date is None
    assert receipt.summary.startswith("No date could be computed")


def test_parse_date() -> None:
    assert parse_date("2026-10-21") == D("2026-10-21")
    assert parse_date("2026-10-21T10:00:00") == D("2026-10-21")
    assert parse_date("21.10.2026") is None
    assert parse_date(None) is None


def test_a_delivery_date_stated_on_the_letter_is_the_anchor_for_a_fine() -> None:
    """Dev-benchmark regression: 'zugestellt am 17.09.2026' on a Bußgeldbescheid starts the two weeks."""
    from datetime import date

    from ordnung.models import DateSpec
    from ordnung.rules import RuleContext, compute_due

    spec = DateSpec(
        type="relative",
        anchor="receipt",
        anchor_date="2026-09-17",
        amount=2,
        unit="weeks",
        nature="objection",
        legal_basis="§ 67 Abs. 1 OWiG",
        text="innerhalb von zwei Wochen nach Zustellung",
    )
    # the page writes it beside a delivery word ("Zugestellt am 17.09.2026" in the server's hand)
    ctx = RuleContext(
        today=date(2026, 9, 20),
        document_date=date(2026, 9, 14),
        delivery_word_days=frozenset({date(2026, 9, 17)}),
    )
    receipt = compute_due(spec, ctx)
    assert receipt.due_date == "2026-10-01"
    assert "as stated on the letter" in receipt.summary
    # a stated date earlier than the letter itself can't be a delivery date: fall back to the safe start
    earlier = spec.model_copy(update={"anchor_date": "2026-09-10"})
    assert compute_due(earlier, ctx).due_date == "2026-09-28"
    # a day only the reading names, that the page doesn't write as one: the safe start too, and the person is asked
    unwritten = compute_due(spec, RuleContext(today=date(2026, 9, 20), document_date=date(2026, 9, 14)))
    assert unwritten.due_date == "2026-09-28" and unwritten.confidence == "low"
    assert any("names Thu 17 Sep 2026 as the day it was delivered" in w for w in unwritten.warnings)


# ------------------------------------------------------------------ private senders: no deemed delivery


def test_a_private_senders_letter_counts_from_its_arrival() -> None:
    """Deemed delivery is a rule for authorities: a company's "14 days after delivery" runs from the day
    the letter arrived (§ 130 BGB) — the letter's date until the person says when, never 3 days later."""
    spec = notice_spec(amount=14, unit="days", nature="payment")
    company = compute_due(spec, ctx(document_date="2026-09-01", private_sender=True))
    assert company.due_date == "2026-09-15" and company.confidence == "low"  # not Fri 18 Sep
    assert "posting_day" not in company.rule_ids and "private_sender_arrival" in company.rule_ids
    assert company.warnings[:2] == [PRIVATE_SENDER_WARNING, ASSUMED_RECEIPT_WARNING]
    assert company.steps[0].label == (
        "Not an authority's letter, so no delivery days: the period runs from the letter's date (Tue 1 Sep 2026)"
    )
    arrived = compute_due(
        spec,
        ctx(
            document_date="2026-09-01",
            received_date="2026-09-04",
            received_confirmed=True,
            private_sender=True,
        ),
    )
    assert arrived.due_date == "2026-09-18" and arrived.confidence == "high"
    assert "the day you received it (Fri 4 Sep 2026)" in arrived.steps[0].label
    # the same letter from an unknown sender keeps deemed delivery: without the Land the 4th day (Sat 5 Sep), so
    # Sat 19 Sep moves to Mon 21 Sep, and a note names Fri 18 Sep, the deadline in Hessen and the Saarland
    unknown = compute_due(spec, ctx(document_date="2026-09-01"))
    assert unknown.due_date == "2026-09-21"
    assert any("the deadline is Fri 18 Sep 2026" in w for w in unknown.warnings)


PRIVATE_SENDER_ARRIVALS = [None, "2026-09-16"]


def test_a_private_senders_period_from_a_date_it_gives_never_claims_to_count_from_arrival() -> None:
    """The words "14 days from the invoice date" read with a delivery rule. The rule goes and the
    invoice date stays, so the receipt must not say the period runs from arrival, nor carry the rule id
    that makes the app ask for the arrival day — an answer it would then ignore."""

    def check(received: str | None) -> None:
        spec = DateSpec(
            type="relative",
            anchor="document_date",
            amount=14,
            unit="days",
            delivery_rule="de_admin_post",
            nature="payment",
            text="Bitte zahlen Sie innerhalb von 14 Tagen ab Rechnungsdatum.",
        )
        arrival = {"received_date": received, "received_confirmed": True} if received else {}
        receipt = compute_due(
            spec, ctx(today="2026-09-20", document_date="2026-09-14", private_sender=True, **arrival)
        )
        assert receipt.due_date == "2026-09-28" and receipt.confidence == "high"
        assert receipt.warnings == [PRIVATE_SENDER_DATED_WARNING]
        assert (
            "private_sender_no_delivery" in receipt.rule_ids
            and "private_sender_arrival" not in receipt.rule_ids
        )
        assert receipt.steps[0].label == (
            "Not an authority's letter, so no delivery days: the period runs from the letter's date (Mon 14 Sep 2026)"
        )
        assert receipt.steps[0].citation == "§ 187 Abs. 1 BGB"
        # a period from another date the letter names: that date, whenever the letter arrived
        named = spec.model_copy(update={"anchor": "explicit_date", "anchor_date": "2026-09-10"})
        other = compute_due(
            named, ctx(today="2026-09-20", document_date="2026-09-14", private_sender=True, **arrival)
        )
        assert other.due_date == "2026-09-24" and other.warnings == [PRIVATE_SENDER_DATED_WARNING]
        assert other.steps[0].rule_id == "private_sender_no_delivery"

    check_rows(PRIVATE_SENDER_ARRIVALS, check)


def test_a_remedy_statute_keeps_deemed_delivery_for_a_sender_filed_as_private() -> None:
    """A letter naming § 70 VwGO is an authority's decision, whatever its sender was filed as."""
    spec = notice_spec(legal_basis="§ 70 VwGO")
    receipt = compute_due(spec, ctx(document_date="2026-09-01", private_sender=True))
    assert "posting_day" in receipt.rule_ids and PRIVATE_SENDER_WARNING not in receipt.warnings
    assert from_arrival(spec, ctx(private_sender=True)) is spec


def test_from_arrival_leaves_other_specs_alone() -> None:
    private = ctx(private_sender=True)
    for spec in (
        DateSpec(type="fixed", date="2026-10-01", delivery_rule="de_admin_post", anchor="document_date"),
        DateSpec(type="relative", anchor="receipt", amount=14, unit="days"),
        DateSpec(type="relative", anchor="document_date", amount=14, unit="days"),
        notice_spec(),  # not a private sender
    ):
        context = ctx() if spec.anchor == "deemed_delivery" else private
        assert from_arrival(spec, context) is spec
    missing = compute_due(notice_spec(), ctx(private_sender=True))  # no date to count from at all
    assert missing.due_date is None and PRIVATE_SENDER_WARNING in missing.warnings


def test_a_private_senders_letter_without_a_date_still_asks_for_the_arrival_day() -> None:
    """The engine needs the arrival day, and the app asks for it by the rule id
    ``private_sender_arrival`` — which must be there even when no date could be computed."""
    spec = notice_spec(amount=4, unit="weeks")
    receipt = compute_due(spec, ctx(today="2026-09-26", private_sender=True))
    assert receipt.due_date is None and receipt.confidence == "low"
    assert receipt.warnings == [PRIVATE_SENDER_WARNING, NEEDS_ARRIVAL_WARNING]
    assert receipt.rule_ids == ["private_sender_arrival"]
    assert [(step.rule_id, step.date) for step in receipt.steps] == [("private_sender_arrival", None)]
    assert receipt.steps[0].citation == "§ 130 Abs. 1 BGB"


def test_the_periods_own_words_never_bring_deemed_delivery_back() -> None:
    """Words that may name an administrative act are no proof — a gym writes "nach
    Bekanntgabe der Preiserhöhung", an employer's certificate cites "§ 312 Abs. 1 SGB III". A sender filed
    as private keeps counting from the day it arrived, the earliest plausible start: deemed delivery
    would make these dates 3 days late (Mon 19 Oct)."""
    arrived = {"received_date": D("2026-10-02"), "received_confirmed": True}
    gym = notice_spec(
        amount=2,
        unit="weeks",
        nature="declaration",
        delivery_rule="none",
        text="innerhalb von zwei Wochen nach Bekanntgabe der Preiserhöhung",
    )
    context = ctx(today="2026-10-05", document_date="2026-10-01", private_sender=True, sender_kind="gym")
    assert from_arrival(gym, context) is not gym
    receipt = compute_due(gym, replace(context, **arrived))
    assert receipt.due_date == "2026-10-16" and receipt.warnings == [PRIVATE_SENDER_WARNING]
    assert receipt.steps[0].rule_id == "private_sender_arrival"
    assert not {"posting_day", "early_receipt"} & set(receipt.rule_ids)
    assert compute_due(gym, context).due_date == "2026-10-15"  # the letter's date until it is given
    # (§ 38 Abs. 1 SGB III itself is routed to the job-seeking registration's own rule, rules.letters)
    employer = gym.model_copy(
        update={"legal_basis": "§ 312 Abs. 1 SGB III", "text": "innerhalb von zwei Wochen"}
    )
    certificate = compute_due(employer, replace(context, sender_kind="employer", **arrived))
    assert certificate.due_date == "2026-10-16" and "private_sender_arrival" in certificate.rule_ids
    # a remedy statute is more than a word: it names the authority's own procedure, which keeps its rule
    statute = notice_spec(legal_basis="§ 70 VwGO")
    assert from_arrival(statute, context) is statute


def test_the_private_sender_rule_and_the_court_rules_meet() -> None:
    """Integration of the private-sender rule (a company's letter counts from arrival) with the court
    rules: a court's letter, and a court order filed by its kind, is never re-anchored as a private
    sender's, even from a sender filed under a private kind — its periods run from formal service
    (§ 180 ZPO). A private-law period a private sender's letter names — the Kündigungsschutzklage's
    three weeks from the dismissal's receipt (§ 4 S. 1 KSchG) — still runs from arrival, never 3 days
    late from a delivery fiction."""
    spec = notice_spec(amount=2, unit="weeks")
    company = ctx(today="2026-09-28", document_date="2026-09-23", private_sender=True, sender_kind="company")
    assert from_arrival(spec, company) is not spec
    assert from_arrival(spec, replace(company, court=True)) is spec
    assert from_arrival(spec, replace(company, letter_kind="court_payment_order")) is spec
    court = compute_due(spec, replace(company, court=True))
    assert "private_sender_arrival" not in court.rule_ids and "zpo_180" in court.rule_ids
    kschg = notice_spec(amount=3, unit="weeks", legal_basis="§ 4 KSchG")
    employer = ctx(
        today="2026-09-26", document_date="2026-09-01", private_sender=True, sender_kind="employer"
    )
    counted = from_arrival(kschg, employer)
    assert counted is not kschg and counted.anchor == "receipt"
    dismissal = compute_due(kschg, employer)
    assert dismissal.due_date == "2026-09-22" and {"kschg_4", "private_sender_arrival"} <= set(
        dismissal.rule_ids
    )
    # from a public employer too, and never "not an authority's letter"
    city = ctx(today="2026-09-26", document_date="2026-09-01", sender_kind="authority")
    public = compute_due(kschg, city)
    assert public.due_date == "2026-09-22" and DECLARATION_ARRIVAL_WARNING in public.warnings
    assert public.steps[0].label.startswith("A dismissal takes effect when it arrives, whoever sends it")
    assert not any(
        "not an authority" in text for text in (*public.warnings, *(s.label for s in public.steps))
    )
    dated = compute_due(kschg.model_copy(update={"anchor": "document_date"}), city)
    assert DECLARATION_DATED_WARNING in dated.warnings
    missing = compute_due(kschg, ctx(today="2026-09-26", sender_kind="authority"))
    assert missing.due_date is None and missing.steps[0].label.startswith("A dismissal takes effect")


BESCHEID_WORDS = [
    ("Die Gebühr ist innerhalb eines Monats nach Bekanntgabe dieses Bescheides zu zahlen.", None),
    (
        "innerhalb eines Monats",
        "Gegen den Gebührenbescheid vom 1. September kann Widerspruch erhoben werden.",
    ),
]


def test_words_naming_a_bescheid_keep_a_late_arrival_from_moving_the_date() -> None:
    """A municipal office's Gebührenbescheid filed under a kind no public body goes by (a ``landlord``):
    it counts from the day it arrived, but its words — the spec's, or the sentence it was read from
    (``quote``) — show it may be an authority's, so an arrival after the day it would usually count as
    delivered does not make the date later (Mon 5 Oct, not Wed 14 Oct)."""

    def check(words: str, quote: str | None) -> None:
        spec = notice_spec(nature="payment", text=words)
        late = ctx(
            today="2026-09-20",
            document_date="2026-09-01",
            received_date="2026-09-14",
            received_confirmed=True,
            region="NW",
            private_sender=True,
            sender_kind="landlord",
            quote=quote,
        )
        receipt = compute_due(spec, late)
        assert receipt.due_date == "2026-10-05"  # usually delivered Sat 5 Sep (4th day, NW)
        assert "private_sender_late_arrival" in receipt.rule_ids and "posting_day" not in receipt.rule_ids
        # arriving by then, it counts from the day it arrived: the earlier start
        early = compute_due(spec, replace(late, received_date=D("2026-09-02")))
        assert early.due_date == "2026-10-02" and "private_sender_arrival" in early.rule_ids
        # without such words a landlord's letter counts from the day it arrived, however late
        plain = compute_due(
            notice_spec(nature="payment", text="innerhalb eines Monats"), replace(late, quote=None)
        )
        assert plain.due_date == "2026-10-14" and "private_sender_late_arrival" not in plain.rule_ids

    check_rows(BESCHEID_WORDS, check)


def _late(received: str, **kw: Any) -> RuleContext:
    kw.setdefault("document_date", "2026-09-14")
    return ctx(today="2026-10-01", received_date=received, received_confirmed=True, private_sender=True, **kw)


def test_a_private_senders_late_arrival_never_makes_the_date_later() -> None:
    """Whether a sender is an authority is read, not known (a statutory insurer or a
    municipal utility filed as ``company``). An arrival after the day an authority's letter would count as
    delivered must not move the date past the deemed-delivery one; the note gives the date from arrival."""
    spec = notice_spec(amount=14, unit="days", text="Einspruch innerhalb von 14 Tagen")
    authority = compute_due(spec, ctx(today="2026-10-01", document_date="2026-09-14"))
    assert authority.due_date == "2026-10-02"  # delivered Fri 18 Sep (4th day, the Land unknown)
    late = compute_due(spec, _late("2026-09-25"))
    assert late.due_date == authority.due_date and late.confidence == "medium"
    assert "private_sender_late_arrival" in late.rule_ids and "late_receipt" not in late.rule_ids
    # one step, in place of "runs from the day you received it" — the period does not run from there
    assert "private_sender_arrival" not in late.rule_ids
    assert late.steps[0].label == (
        "It arrived on Fri 25 Sep 2026, later than a letter dated Mon 14 Sep 2026 usually counts as "
        "delivered (Fri 18 Sep 2026): we count from that earlier, safe day"
    )
    assert late.steps[0].date == "2026-09-18"
    assert late.summary.startswith("14 days after the day it would usually count as delivered (Fri 18 Sep")
    # the law counts a later arrival for an authority's letter too, once it is shown (§ 41 Abs. 2 S. 3
    # VwVfG): the note says so instead of "the period runs from the day the letter arrived"
    assert late.warnings[0] == (
        "You told us it arrived on Fri 25 Sep 2026, later than a letter dated Mon 14 Sep 2026 usually counts "
        "as delivered (Fri 18 Sep 2026). If you can show that (keep the envelope), the deadline may be Fri 9 "
        "Oct 2026, whether or not the sender is an authority; we show the earlier, safe date."
    )
    assert PRIVATE_SENDER_WARNING not in late.warnings
    # a posting day the letter states is named as such
    posted = compute_due(spec.model_copy(update={"anchor_date": "2026-09-11"}), _late("2026-09-25"))
    assert posted.steps[0].label.startswith(
        "It arrived on Fri 25 Sep 2026, later than a letter posted on Fri 11"
    )
    # arriving by the deemed day, the letter counts from the day it arrived: the earlier start
    for received, due in (("2026-09-15", "2026-09-29"), ("2026-09-18", "2026-10-02")):
        early = compute_due(spec, _late(received))
        assert early.due_date == due and "private_sender_late_arrival" not in early.rule_ids
    # a Land counting the 3rd day gives the authority's letter a day less, and so the cap: Hessen confirmed, or
    # a sign of Hessen or the Saarland while the Land isn't known (the person's own Land is one)
    for sign in ({"region": "HE"}, {"sender_land_signs": frozenset({"SL"})}, {"recipient_region": "HE"}):
        assert compute_due(spec, _late("2026-09-25", **sign)).due_date == "2026-10-01", sign
    # without the letter's date there is no deemed day to compare with: the arrival day it is
    undated = compute_due(spec, _late("2026-09-25", document_date=None))
    assert undated.due_date == "2026-10-09" and "private_sender_late_arrival" not in undated.rule_ids
    # a period counted back from delivery is capped too, with no date from arrival to name
    back = compute_due(spec.model_copy(update={"amount": -3}), _late("2026-09-25"))
    assert "private_sender_late_arrival" in back.rule_ids and back.confidence == "medium"
    assert any(
        "the deadline may be later, whether or not the sender is an authority" in w for w in back.warnings
    )
    # a company, insurer, utility or employer may be a public body filed so: capped too
    assert compute_due(spec, _late("2026-09-25", sender_kind="company")).due_date == "2026-10-02"
    # a gym, a landlord or a bank issues no Bescheid: its letter counts from the day it arrived
    for kind in ("gym", "landlord", "bank"):
        plain = compute_due(spec, _late("2026-09-25", sender_kind=kind))
        assert plain.due_date == "2026-10-09" and "private_sender_late_arrival" not in plain.rule_ids
    # a notice deadline does not move off a weekend, from the arrival day either (Sat 10 Oct)
    notice = compute_due(spec.model_copy(update={"nature": "notice"}), _late("2026-09-26"))
    assert any("the deadline may be Sat 10 Oct 2026, whether" in w for w in notice.warnings)


def test_a_late_arrival_note_says_when_the_later_date_may_still_be_open() -> None:
    """A company's letter dated Tue 1 Sep arrived Fri 25 Sep; on Thu 1 Oct the date
    shown (Mon 21 Sep, from the usual delivery day) has passed, the one from arrival (Fri 9 Oct) has
    not. The note must not let a probably live deadline read as missed."""
    spec = notice_spec(amount=14, unit="days")
    open_ = compute_due(spec, _late("2026-09-25", document_date="2026-09-01", sender_kind="company"))
    assert open_.due_date == "2026-09-21" and open_.confidence == "medium"
    assert open_.warnings[0].endswith(
        "we show the earlier, safe date. The earlier date has passed, the later one has not: the deadline "
        "may still be open."
    )
    assert "This date (Mon 21 Sep 2026) has already passed." in open_.warnings
    # both passed, or neither: nothing to add
    for today in ("2026-10-10", "2026-09-17"):
        received = "2026-09-17" if today == "2026-09-17" else "2026-09-25"
        context = replace(_late(received, document_date="2026-09-01"), today=D(today))
        assert not any("may still be open" in w for w in compute_due(spec, context).warnings)
    # an authority's letter shown to have arrived late says the same
    authority = ctx(
        today="2026-10-01", document_date="2026-09-01", received_date="2026-09-25", received_confirmed=True
    )
    assert any(
        w.startswith("You told us it arrived on Fri 25 Sep 2026")
        and w.endswith("the deadline may still be open.")
        for w in compute_due(spec, authority).warnings
    )


def test_a_late_arrival_giving_the_same_date_counts_from_the_arrival() -> None:
    """A company's payment letter dated Tue 1 Sep (NW) usually counts as delivered on
    Sat 5 Sep; it arrived Mon 7 Sep. 14 days from either day end on Mon 21 Sep (Sat 19 Sep moves), so
    there is nothing to cap: it counts from the arrival as any private sender's letter, with no note
    that the deadline "may be" the date already shown and no confidence lost."""
    spec = notice_spec(amount=14, unit="days", nature="payment")
    context = _late("2026-09-07", document_date="2026-09-01", sender_kind="company", region="NW")
    same = compute_due(spec, context)
    assert (same.due_date, same.confidence) == ("2026-09-21", "high")
    assert same.steps[0].rule_id == "private_sender_arrival"
    assert "private_sender_late_arrival" not in same.rule_ids
    assert same.summary == "14 days after the day you received it (Mon 7 Sep 2026) is Mon 21 Sep 2026."
    assert PRIVATE_SENDER_WARNING in same.warnings and not any("may be" in w for w in same.warnings)
    # the same as a gym's letter, which is never capped
    gym = compute_due(spec, replace(context, sender_kind="gym"))
    assert (gym.due_date, gym.confidence, gym.warnings) == (same.due_date, "high", same.warnings)
    # a day later the dates differ (Mon 21 Sep, Tue 22 Sep): capped, with the note
    later = compute_due(spec, replace(context, received_date=D("2026-09-08")))
    assert (later.due_date, later.confidence) == ("2026-09-21", "medium")
    assert "private_sender_late_arrival" in later.rule_ids
    assert any("the deadline may be Tue 22 Sep 2026, whether" in w for w in later.warnings)
    # a utility's one-month objection dated Tue 27 Jan, arrived Sat 31 Jan: Mon 2 Mar either way
    utility = compute_due(
        notice_spec(),
        replace(
            _late("2026-01-31", document_date="2026-01-27", sender_kind="utility"), today=D("2026-02-05")
        ),
    )
    assert (utility.due_date, utility.confidence) == ("2026-03-02", "high")
    assert "private_sender_late_arrival" not in utility.rule_ids
    # a period counted back gives no date from arrival to compare with: capped as before
    back = compute_due(spec.model_copy(update={"amount": -3}), context)
    assert "private_sender_late_arrival" in back.rule_ids


def test_an_authoritys_late_arrival_giving_the_same_date_needs_no_note() -> None:
    """A VwVfG letter dated Tue 1 Sep (NW) counts as delivered on Sat 5 Sep; it arrived Mon 7 Sep. 14
    days from either day end on Mon 21 Sep: no note that it "may be Mon 21 Sep instead"."""
    spec = notice_spec(amount=14, unit="days", legal_basis=None)
    context = ctx(
        region="NW",
        document_date="2026-09-01",
        received_date="2026-09-07",
        received_confirmed=True,
        delivery_scope="vwvfg",
        today=D("2026-09-10"),
    )
    same = compute_due(spec, context)
    assert same.due_date == "2026-09-21" and same.confidence == "high"
    assert "late_receipt" not in same.rule_ids and not any("instead" in w for w in same.warnings)
    later = compute_due(spec, replace(context, received_date=D("2026-09-08")))
    assert later.due_date == "2026-09-21" and "late_receipt" in later.rule_ids
    assert any("the deadline may be Tue 22 Sep 2026 instead" in w for w in later.warnings)


SENDING_CHANNELS = [
    ("de_admin_post", "posted on"),
    ("de_admin_electronic", "sent on"),
    ("de_admin_portal", "made available on"),
]


def test_a_capped_start_names_how_the_letter_was_sent() -> None:
    """A stated posting day reads by channel: a letter is posted, sent electronically, or made
    available in a portal (where it usually counts as delivered the day after); its own date is its date."""

    def check(rule: str, sent: str) -> None:
        spec = notice_spec(amount=14, unit="days", delivery_rule=rule, anchor_date="2026-09-01")
        late = compute_due(spec, _late("2026-09-10", document_date=None, sender_kind="company"))
        deemed = "Wed 2 Sep 2026" if rule == "de_admin_portal" else "Sat 5 Sep 2026"
        assert late.steps[0].label == (
            f"It arrived on Thu 10 Sep 2026, later than a letter {sent} Tue 1 Sep 2026 usually counts as "
            f"delivered ({deemed}): we count from that earlier, safe day"
        )
        dated = compute_due(
            spec.model_copy(update={"anchor_date": None}),
            _late("2026-09-10", document_date="2026-09-01", sender_kind="company"),
        )
        assert dated.steps[0].label.startswith(
            "It arrived on Thu 10 Sep 2026, later than a letter dated Tue 1"
        )

    check_rows(SENDING_CHANNELS, check)


def test_period_problem_says_why_nothing_was_computed() -> None:
    """The rules tools ask it before reporting an arrival day: an unreadable period computes nothing."""
    assert period_problem(notice_spec()) is None
    assert period_problem(notice_spec(amount=None)) == "The length of the period could not be read."
    assert period_problem(notice_spec(amount=200, unit="years")) == (
        "A period of 200 years can't be right — please check the letter."
    )
    receipt = compute_due(notice_spec(amount=None), ctx(document_date="2026-09-01", private_sender=True))
    assert (
        receipt.due_date is None and receipt.rule_ids == [] and PRIVATE_SENDER_WARNING not in receipt.warnings
    )


# ------------------------------------------- region unknown: dates counted back take the earliest Land


def test_a_backward_count_over_a_regional_holiday_takes_the_earliest_land() -> None:
    """5 working days before Wed 5 Nov 2025 is Tue 28 Oct with nationwide holidays — but Mon 27 Oct in
    the nine Länder where Fri 31 Oct is Reformationstag (and in the five where Sat 1 Nov is All Saints', no working
    day anyway). With the Land unknown the date is the earliest any Land gives, never a day late there."""
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2025-11-05",
        amount=-5,
        unit="business_days",
        nature="declaration",
    )
    unknown = compute_due(spec, ctx(today=D("2025-10-01")))
    assert unknown.due_date == "2025-10-27" and unknown.confidence == "medium"
    assert unknown.warnings == [
        "Holiday region unknown — counted back, Fri 31 Oct 2025 is a public holiday in some Länder (e.g. "
        "Brandenburg, Bremen, Hamburg), which makes the date earlier there: we show Mon 27 Oct 2025, the earliest "
        "any Land gives (with nationwide holidays only, Tue 28 Oct 2025)."
    ]
    assert "Mon 27 Oct 2025" in unknown.summary
    lower_saxony = compute_due(spec, ctx(today=D("2025-10-01"), region="NI"))
    assert lower_saxony.due_date == "2025-10-27" and lower_saxony.confidence == "high"
    # Werktage count Saturdays: the holiday still counts; a span without one is not flagged
    werktage = compute_due(spec.model_copy(update={"unit": "werktage"}), ctx(today=D("2025-10-01")))
    assert werktage.confidence == "medium"
    # two holidays of one Land in the span (Saxony: Reformationstag on a Saturday, a Werktag, and Buß- und
    # Bettag): two Werktage earlier there than anywhere else, and the note names both
    saxony = spec.model_copy(update={"anchor_date": "2026-11-23", "amount": -20, "unit": "werktage"})
    both = compute_due(saxony, ctx(today=D("2026-09-25")))
    assert (
        both.due_date == "2026-10-27" == compute_due(saxony, ctx(today=D("2026-09-25"), region="SN")).due_date
    )
    assert both.warnings == [
        "Holiday region unknown — counted back, Sat 31 Oct 2026 and Wed 18 Nov 2026 are public holidays in some "
        "Länder (e.g. Sachsen), which makes the date earlier there: we show Tue 27 Oct 2026, the earliest any Land "
        "gives (with nationwide holidays only, Thu 29 Oct 2026)."
    ]
    quiet = compute_due(spec.model_copy(update={"anchor_date": "2025-09-20"}), ctx(today=D("2025-08-01")))
    assert quiet.confidence == "high" and quiet.warnings == []


def test_a_safe_date_on_a_regional_holiday_is_flagged_earlier() -> None:
    """A notice deadline never moves: on Reformationstag its safe date is the Thursday before there."""
    fixed = compute_due(
        DateSpec(type="fixed", date="2025-10-31", nature="notice"), ctx(today=D("2025-10-01"))
    )
    assert fixed.safe_date == "2025-10-31" and fixed.confidence == "medium"
    assert "where the deadline would be earlier" in fixed.warnings[0]
    assert (
        compute_due(
            DateSpec(type="fixed", date="2025-10-31", nature="notice"),
            ctx(today=D("2025-10-01"), region="NW"),
        ).warnings
        == []
    )  # not a holiday there
    backward = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2025-12-01",
        amount=-1,
        unit="months",
        nature="payment",
    )
    receipt = compute_due(backward, ctx(today=D("2025-10-01")))  # one month before: Fri 31 Oct
    assert receipt.due_date == "2025-10-31" and receipt.confidence == "medium"
    assert "where the deadline would be earlier" in receipt.warnings[0]


# ------------------------------------------------------------------------------ partial holidays

_MUNICH = (
    "a public holiday only in the communities of Bayern with more Catholic than Protestant residents (as the "
    "Landesamt für Statistik lists them; Munich among them), which is not counted here. Where it holds, "
)


def _partial(receipt: Any, name: str) -> list[str]:
    return [w for w in receipt.warnings if name in w]


def test_a_partial_holiday_a_date_is_counted_back_over_is_named_in_the_app_too() -> None:
    """A gym's notice deadline on Tue 15 Aug 2028 in Bavaria. The calendar counts only a
    whole Land's holidays; in Munich that day is one, so the safe date there is a working day earlier.
    The engine says so (the app and the rules tools alike); the Land's calendar stays the rule."""
    notice = DateSpec(type="fixed", date="2028-08-15", nature="notice")
    gym = compute_due(notice, ctx(today=D("2028-07-01"), region="BY", private_sender=True))
    assert (gym.due_date, gym.safe_date, gym.confidence) == ("2028-08-15", "2028-08-15", "high")
    assert _partial(gym, "Mariä Himmelfahrt") == [
        f"Tue 15 Aug 2028 is Mariä Himmelfahrt, {_MUNICH}this deadline does not move off it, so the safe "
        "date is a working day earlier: act a working day before it to be safe."
    ]
    assert compute_due(notice, ctx(today=D("2028-07-01"), region="NW")).warnings == []
    # a payment to a company: the payer's Land decides, and its send-by date is counted back over it
    payment = DateSpec(type="fixed", date="2025-08-18", nature="payment")
    bavaria = compute_due(payment, ctx(today=D("2025-08-01"), recipient_region="BY", private_sender=True))
    assert (bavaria.due_date, bavaria.send_by) == ("2025-08-18", "2025-08-15")
    assert _partial(bavaria, "Mariä Himmelfahrt") == [
        f"Fri 15 Aug 2025 is Mariä Himmelfahrt, {_MUNICH}the send-by or safe date, counted back over it, is "
        "a working day earlier: act a working day before it to be safe."
    ]
    augsburg = compute_due(
        payment.model_copy(update={"date": "2025-08-11"}), ctx(today=D("2025-08-01"), recipient_region="BY")
    )
    assert _partial(augsburg, "Friedensfest") == [
        "Fri 8 Aug 2025 is Augsburger Hohes Friedensfest, a public holiday only in the city of Augsburg "
        "(Bayern), which is not counted here. Where it holds, the send-by or safe date, counted back over it, "
        "is a working day earlier: act a working day before it to be safe."
    ]
    # a due date on one that moves to the next working day is only later there
    moving = DateSpec(type="fixed", date="2026-06-04", nature="objection", shift_rule="next_business_day")
    saxony = compute_due(moving, ctx(today=D("2026-05-01"), region="SN"))
    assert _partial(saxony, "Fronleichnam") == [
        "Thu 4 Jun 2026 is Fronleichnam, a public holiday only in some communities of the Sorbian area of "
        "Sachsen, which is not counted here. Where it holds, the due date moves to the next working day; the "
        "date shown is the earlier one."
    ]
    thuringia = compute_due(
        DateSpec(type="relative", anchor="document_date", amount=3, unit="days", nature="payment"),
        ctx(today=D("2026-05-01"), region="TH", document_date="2026-06-01", delivery_scope="vwvfg"),
    )
    assert thuringia.due_date == "2026-06-04" and _partial(thuringia, "Fronleichnam")
    # a date that neither moves nor has a safe date is not moved by it
    other = DateSpec(type="fixed", date="2025-08-15", nature="other")
    assert compute_due(other, ctx(today=D("2025-07-01"), region="BY")).warnings == []


def test_a_period_counted_back_over_a_partial_holiday_is_named() -> None:
    """5 working days before Wed 20 Aug 2025 is Tue 12 Aug, but Mon 11 Aug where 15 Aug is a holiday; 3
    Werktage before Tue 18 Aug 2026 pass Saturday 15 Aug, which is a Werktag only where it is no holiday."""
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2025-08-20",
        amount=-5,
        unit="business_days",
        nature="declaration",
    )
    receipt = compute_due(spec, ctx(today=D("2025-07-01"), region="BY"))
    assert receipt.due_date == "2025-08-12"
    assert _partial(receipt, "Mariä Himmelfahrt") == [
        f"Fri 15 Aug 2025 is Mariä Himmelfahrt, {_MUNICH}this date, counted backwards over it, is a working "
        "day earlier: act a working day before it to be safe."
    ]
    werktage = spec.model_copy(
        update={"anchor_date": "2026-08-18", "amount": -3, "unit": "werktage", "nature": "other"}
    )
    saturday = compute_due(werktage, ctx(today=D("2026-07-01"), region="BY"))
    assert saturday.due_date == "2026-08-13"
    assert _partial(saturday, "Sat 15 Aug 2026 is Mariä Himmelfahrt")
    # a count that ends on the holiday itself does not pass over it
    ends_on_it = werktage.model_copy(update={"anchor_date": "2025-08-19", "amount": -2})
    on_it = compute_due(ends_on_it, ctx(today=D("2025-07-01"), region="BY"))
    assert on_it.due_date == "2025-08-15" and not _partial(on_it, "Mariä Himmelfahrt")
    # counted back in months, no working day is skipped: nothing to name
    months = spec.model_copy(update={"amount": -1, "unit": "months", "nature": "other"})
    assert not _partial(compute_due(months, ctx(today=D("2025-06-01"), region="BY")), "Mariä Himmelfahrt")


def test_the_partial_holiday_check_stays_inside_the_calendar() -> None:
    """Counting back from 1 Jan 1 raised OverflowError in the rules tools."""
    first = compute_due(DateSpec(type="fixed", date="0001-01-01", nature="notice"), ctx(region="BY"))
    assert first.due_date == "0001-01-01"
    last = DateSpec(type="fixed", date="9999-12-31", nature="objection", shift_rule="next_business_day")
    assert compute_due(last, ctx(region="SN")).due_date == "9999-12-31"


# --------------------------------------------------------------------------------------------------
# A letter served with a Postzustellungsurkunde (RuleContext.formal_service, ingest.gaps.formally_served)
# --------------------------------------------------------------------------------------------------


def test_a_period_from_arrival_on_a_letter_served_with_a_pzu_runs_from_the_envelope_date() -> None:
    """Cited as ``pzu`` (the app asks for the date on the yellow envelope); from the letter's date until it is
    entered, then from it."""
    spec = DateSpec(type="relative", amount=1, unit="months", anchor="receipt", nature="objection")
    served = ctx(today=date(2026, 11, 25), document_date=date(2026, 11, 6), formal_service=True)
    receipt = compute_due(spec, served)
    assert "pzu" in receipt.rule_ids and receipt.due_date == "2026-12-07"
    entered = compute_due(spec, replace(served, received_date=date(2026, 11, 10), received_confirmed=True))
    assert entered.due_date == "2026-12-10" and "pzu" in entered.rule_ids


PZU_SPECS = [
    DateSpec(
        type="relative",
        amount=1,
        unit="months",
        anchor="deemed_delivery",
        delivery_rule="de_admin_post",
        shift_rule="auto",
        nature="objection",
    ),
    DateSpec(
        type="relative",
        amount=1,
        unit="months",
        anchor="document_date",
        delivery_rule="de_admin_post",
        shift_rule="auto",
        nature="objection",
    ),
]
PZU_SPEC_IDS = ["deemed", "document-date"]


def test_a_letter_served_with_a_pzu_gets_no_delivery_days() -> None:
    """Served formally, it is notified on the day it is served (§ 41 Abs. 5 VwVfG): a reading's deemed delivery
    never moves its date past the letter's own (Fri 6 Nov 2026: one month is Sun 6 Dec → Mon 7 Dec)."""

    def check(spec: DateSpec) -> None:
        served = ctx(today=date(2026, 11, 25), document_date=date(2026, 11, 6), formal_service=True)
        assert compute_due(spec, served).due_date == "2026-12-07"
        assert compute_due(spec, replace(served, formal_service=False)).due_date > "2026-12-07"

    check_rows([pytest.param(row, id=name) for row, name in zip(PZU_SPECS, PZU_SPEC_IDS, strict=True)], check)


def test_a_served_letter_read_as_deemed_delivery_counts_from_the_day_it_was_served() -> None:
    """A Bescheid served with a Postzustellungsurkunde whose notice says "nach Bekanntgabe" invites a deemed-delivery
    reading; its period still runs from the day it was served (§ 41 Abs. 5 VwVfG, § 3 VwZG with § 180 ZPO): the day
    the envelope's note states, the envelope date the person entered, else the letter's date asking for it — one
    level lower, as the reading said otherwise. Fri 6 Nov 2026, served Tue 10 Nov: one month → Thu 10 Dec."""
    spec = DateSpec(
        type="relative",
        amount=1,
        unit="months",
        anchor="deemed_delivery",
        delivery_rule="de_admin_post",
        nature="objection",
        legal_basis="§ 70 VwGO",
        text="innerhalb eines Monats nach Bekanntgabe",
    )
    served = ctx(
        today=date(2026, 11, 25), document_date=date(2026, 11, 6), formal_service=True, delivery_scope="vwvfg"
    )
    stated = compute_due(spec, replace(served, delivery_days=(date(2026, 11, 10),)))
    assert stated.due_date == "2026-12-10" and stated.confidence == "medium" and "pzu" in stated.rule_ids
    assert stated.warnings[0].startswith(
        "Read as counted from the day it would usually count as delivered, but the letter is served formally"
    )
    assert "as stated on the letter" in stated.summary
    entered = compute_due(spec, replace(served, received_date=date(2026, 11, 10), received_confirmed=True))
    assert entered.due_date == "2026-12-10" and entered.confidence == "medium"
    # nothing known: the letter's date, the earliest start, and the question for the envelope date
    unknown = compute_due(spec, served)
    assert unknown.due_date == "2026-12-07" and unknown.confidence == "low"
    assert any("yellow envelope" in w and "tell us" in w for w in unknown.warnings)
    # read from the letter's date though its words count from service: the same
    dated = spec.model_copy(
        update={
            "anchor": "document_date",
            "delivery_rule": "none",
            "text": "binnen eines Monats nach Zustellung",
        }
    )
    from_service = compute_due(dated, replace(served, delivery_days=(date(2026, 11, 10),)))
    assert from_service.due_date == "2026-12-10" and from_service.confidence == "medium"
    assert from_service.warnings[0].startswith(
        "Read as counted from the letter's date, but the letter is served"
    )
    # a period the letter counts from its own date stays there
    own = dated.model_copy(update={"text": "binnen eines Monats ab dem Datum dieses Bescheides"})
    kept = compute_due(own, replace(served, delivery_days=(date(2026, 11, 10),)))
    assert kept.due_date == "2026-12-07" and kept.warnings == []
    # without formal service the 4th day counts, as read
    assert compute_due(spec, replace(served, formal_service=False)).due_date == "2026-12-10"


def test_a_fine_read_from_the_letter_s_date_counts_from_the_day_it_states_it_was_served() -> None:
    """A fine runs from formal service (§ 67 OWiG) whatever the letter's other signs: read as counted from the day it
    would usually count as delivered or from the letter's date, it counts from the day the envelope's note states —
    "please check", as the reading said otherwise. Mon 14 Sep 2026, served Thu 17 Sep: two weeks → Thu 1 Oct."""
    for anchor, how in (
        ("deemed_delivery", "the day it would usually count as delivered"),
        ("document_date", "the letter's date"),
    ):
        spec = DateSpec(
            type="relative",
            amount=2,
            unit="weeks",
            anchor=anchor,
            delivery_rule="de_admin_post" if anchor == "deemed_delivery" else "none",
            nature="objection",
            legal_basis="§ 67 OWiG",
            text="innerhalb von zwei Wochen nach Zustellung",
        )
        base = ctx(today=D("2026-09-20"), document_date=D("2026-09-14"), region="NW")
        stated = compute_due(spec, replace(base, delivery_days=(D("2026-09-17"),)))
        assert stated.due_date == "2026-10-01" and stated.confidence == "medium", anchor
        assert stated.warnings[0] == (
            f"Read as counted from {how}, but the letter states the day it was served (Thu 17 Sep 2026): its period "
            "runs from that day. We count from it — please check it."
        )
        # an earlier envelope date the person entered counts, with a word on both
        entered = compute_due(
            spec,
            replace(
                base, delivery_days=(D("2026-09-17"),), received_date=D("2026-09-16"), received_confirmed=True
            ),
        )
        assert entered.due_date == "2026-09-30", anchor
        # nothing stated: the letter's date, the earliest start
        assert compute_due(spec, base).due_date == "2026-09-28", anchor


def test_a_later_day_entered_never_moves_a_court_letter_s_stated_day_of_service() -> None:
    """A payment order states that it was served on Thu 12 Nov 2026 and the reading names no day. A later arrival the
    person enters (the day it was picked up or opened) used to replace the stated day without a word: 30 Nov, four
    days late. The earlier of the two counts, both named."""
    spec = DateSpec(
        type="relative", amount=2, unit="weeks", anchor="receipt", nature="objection", legal_basis="§ 692 ZPO"
    )
    order = ctx(
        today=D("2026-11-16"),
        document_date=D("2026-11-09"),
        court=True,
        letter_kind="court_payment_order",
        delivery_days=(D("2026-11-12"),),
        region="NW",
    )

    def entered(day: str) -> RuleContext:
        return replace(order, received_date=D(day), received_confirmed=True)

    assert compute_due(spec, order).due_date == "2026-11-26"
    later = compute_due(spec, entered("2026-11-14"))
    assert later.due_date == "2026-11-26"
    assert any("12 Nov 2026" in note and "14 Nov 2026" in note for note in later.warnings)
    same = compute_due(spec, entered("2026-11-12"))
    assert same.due_date == "2026-11-26" and not any("two" in note for note in same.warnings)
    assert compute_due(spec, entered("2026-11-11")).due_date == "2026-11-25"


def test_a_delivery_day_only_the_reading_names_counts_when_the_letter_writes_it() -> None:
    """A period from arrival counts from the day the reading names only when the page writes it as that day (beside
    a word for delivering it, on the letter's date or at most 14 days later): else from the day the letter states,
    or its date — never from a due day or an appointment the model took for it, which would make the date late."""
    spec = DateSpec(
        type="relative",
        amount=2,
        unit="weeks",
        anchor="receipt",
        anchor_date="2026-12-21",
        nature="objection",
        text="binnen zwei Wochen nach Zugang",
    )
    base = ctx(today=D("2026-12-19"), document_date=D("2026-12-15"), private_sender=True, region="NW")
    written = compute_due(spec, replace(base, delivery_word_days=frozenset({D("2026-12-21")})))
    assert written.due_date == "2027-01-04" and written.confidence == "high"
    unwritten = compute_due(spec, base)
    assert unwritten.due_date == "2026-12-29" and unwritten.confidence == "low"
    assert unwritten.warnings[0] == (
        "The letter as read names Mon 21 Dec 2026 as the day it was delivered, but that date wasn't found in the "
        "letter's text beside a word for delivering it. We count from the letter's date (Tue 15 Dec 2026) to be safe "
        "— please check the day it arrived."
    )
    # the letter's own date read as its delivery day: unstated, as the date's own warning says — no second word
    dated = compute_due(spec.model_copy(update={"anchor_date": "2026-12-15"}), base)
    assert dated.due_date == "2026-12-29" and dated.confidence == "low"
    assert dated.warnings == [ASSUMED_RECEIPT_WARNING]
    # a day the envelope's note gives in another year (a year written in two digits) is no day this letter states
    misread = compute_due(spec, replace(base, delivery_days=(D("2020-12-21"),)))
    assert misread.due_date == "2026-12-29" and "wasn't found in the letter's text" in misread.warnings[0]
    # written beside a delivery word, but more than 14 days after the letter's date: no delivery day of this letter's
    far = spec.model_copy(update={"anchor_date": "2027-01-31"})
    later = compute_due(far, replace(base, delivery_word_days=frozenset({D("2027-01-31")})))
    assert later.due_date == "2026-12-29" and later.confidence == "low"
    assert "more than 14 days after the letter's date (Tue 15 Dec 2026)" in later.warnings[0]
    # without the letter's date: a day written beside a delivery word, or one the letter states
    undated = replace(base, document_date=None)
    assert (
        compute_due(spec, replace(undated, delivery_word_days=frozenset({D("2026-12-21")}))).due_date
        == "2027-01-04"
    )
    assert compute_due(spec, replace(undated, delivery_days=(D("2026-12-21"),))).due_date == "2027-01-04"
    assert compute_due(spec, undated).due_date is None
    # a day a caller who read the letter says it states (the assistant's tool): counted, on the letter's date or later
    told = compute_due(far, replace(base, today=D("2027-02-01"), told_delivery_day=D("2027-01-31")))
    assert told.due_date == "2027-02-15"
    early = far.model_copy(update={"anchor_date": "2026-12-10"})
    assert compute_due(early, replace(base, told_delivery_day=D("2026-12-10"))).due_date == "2026-12-29"


def test_the_law_moves_an_end_the_reading_says_never_moves() -> None:
    """§ 31 Abs. 3 VwVfG, § 108 Abs. 3 AO, § 26 Abs. 3 SGB X, § 222 Abs. 2 ZPO and § 193 BGB move the end of an
    authority's objection period, a court's period and a period the law sets off a weekend or holiday, whatever
    ``shift_rule`` the reading gives: one month from Thu 24 Sep 2026 is Sat 24 Oct → Mon 26 Oct, "please check"."""
    spec = DateSpec(
        type="relative",
        amount=1,
        unit="months",
        anchor="explicit_date",
        anchor_date="2026-09-24",
        nature="objection",
        shift_rule="none",
        text="Widerspruch innerhalb eines Monats",
    )
    authority = compute_due(spec, ctx(region="NW", delivery_scope="vwvfg"))
    assert authority.due_date == "2026-10-26" and authority.confidence == "medium"
    assert authority.warnings == [
        "Read as never moving off a weekend or holiday, but the law moves the end of this period to the next working "
        "day (§ 31 Abs. 3 VwVfG; § 57 Abs. 2 VwGO with § 222 Abs. 2 ZPO). We show the law's date — please check."
    ]
    statute = compute_due(spec.model_copy(update={"legal_basis": "§ 355 AO"}), ctx(region="NW"))
    assert statute.due_date == "2026-10-26" and statute.confidence == "medium"
    court = compute_due(spec.model_copy(update={"nature": "payment"}), ctx(region="NW", court=True))
    assert court.due_date == "2026-10-26"
    # a hearing's reply date is a request (§ 55 OWiG), a company's declaration date as read: kept, the earlier
    hearing = spec.model_copy(update={"legal_basis": "§ 55 OWiG", "nature": "declaration"})
    assert compute_due(hearing, ctx(region="NW", delivery_scope="vwvfg")).due_date == "2026-10-24"
    company = spec.model_copy(update={"nature": "declaration"})
    kept = compute_due(company, ctx(region="NW", private_sender=True))
    assert kept.due_date == "2026-10-24" and kept.confidence == "high"
    # an end on a working day moves nowhere: no word
    weekday = compute_due(
        spec.model_copy(update={"anchor_date": "2026-09-30"}), ctx(region="NW", delivery_scope="vwvfg")
    )
    assert weekday.due_date == "2026-10-30" and weekday.warnings == []


def test_a_period_of_no_kind_whose_words_name_a_remedy_is_an_objection_s() -> None:
    """Read as of no particular kind (``nature: other``, which never moves) though its words name a remedy: the
    objection's period, which the law moves off a weekend — with a word, one level lower. Words that name none, or a
    complaint ("Ihre Beschwerde vom …"), keep it as read."""
    spec = DateSpec(
        type="relative",
        amount=1,
        unit="months",
        anchor="explicit_date",
        anchor_date="2026-09-24",
        nature="other",
        text="innerhalb eines Monats",
    )
    authority = ctx(region="NW", delivery_scope="vwvfg")
    quoted = replace(
        authority, quote="Gegen diesen Bescheid kann innerhalb eines Monats Widerspruch erhoben werden."
    )
    moved = compute_due(spec, quoted)
    assert moved.due_date == "2026-10-26" and moved.confidence == "medium"
    assert moved.warnings == [
        "Read as a date of no particular kind, but its words name a remedy (an objection or a court action), whose "
        "deadline moves off a weekend or holiday by law: we show the moved date — please check."
    ]
    by_basis = compute_due(spec.model_copy(update={"legal_basis": "Klage (§ 74 VwGO)"}), authority)
    assert by_basis.due_date == "2026-10-26"
    for quote in (
        "Bitte reichen Sie die Unterlagen innerhalb eines Monats nach.",
        "Ihre Beschwerde vom 03.09.2026 haben wir erhalten; bitte senden Sie uns innerhalb eines Monats die Belege.",
    ):
        kept = compute_due(spec, replace(authority, quote=quote))
        assert kept.due_date == "2026-10-24" and kept.warnings == [], quote
    # on a working day nothing moves, and nothing is said
    weekday = compute_due(spec.model_copy(update={"anchor_date": "2026-09-30"}), quoted)
    assert weekday.due_date == "2026-10-30" and weekday.warnings == []


def test_a_period_read_from_the_letter_s_date_whose_words_count_from_its_arrival_is_please_check() -> None:
    """Read as counted from the letter's date though its words count from its arrival ("nach Erhalt dieses
    Schreibens", "after receipt"): the letter's date is kept — the earliest start — but the date is "please check",
    as a later arrival makes it later. Words that count from the letter's own date ("nach Rechnungsdatum") are
    as read."""
    spec = DateSpec(
        type="relative",
        amount=14,
        unit="days",
        anchor="document_date",
        nature="payment",
        text="innerhalb von 14 Tagen nach Erhalt dieses Schreibens",
    )
    company = ctx(
        today=D("2026-11-20"),
        document_date=D("2026-11-16"),
        private_sender=True,
        recipient_region="NW",
        sender_kind="company",
    )
    note = (
        "Read as counted from the letter's date, but its words count the period from its delivery. We keep the "
        "letter's date, the earliest start — if it arrived later, the deadline is later too. Please check."
    )
    flagged = compute_due(spec, company)
    assert flagged.due_date == "2026-11-30" and flagged.confidence == "medium" and flagged.warnings == [note]
    by_quote = compute_due(
        spec.model_copy(update={"text": None}),
        replace(company, quote="Please pay within 14 days after receipt of this letter."),
    )
    assert by_quote.warnings == [note]
    for text in (
        "14 Tage nach Rechnungsdatum",
        "binnen 14 Tagen ab dem Datum dieses Schreibens, nach Erhalt",
        "14 Tage",
    ):
        plain = compute_due(spec.model_copy(update={"text": text}), company)
        assert plain.due_date == "2026-11-30" and plain.warnings == [], text


# ------------------------------------------------------------------- a period to a day of the month


def month_end_spec(**kw: Any) -> DateSpec:
    """A payment due "bis zum Ende des Folgemonats" from the letter's date (a company's letter)."""
    base: dict[str, Any] = {"type": "relative", "anchor": "document_date", "amount": 1, "unit": "months"}
    base.update({"day_of_month": 31, "nature": "payment", "text": "bis zum Ende des Folgemonats"})
    base.update(kw)
    return DateSpec(**base)


def private(**kw: Any) -> RuleContext:
    kw.setdefault("today", "2026-11-24")
    kw.setdefault("sender_kind", "company")
    return ctx(private_sender=True, recipient_region="NW", **kw)


MONTH_DAY_ENDS = [
    # the letter's date, period, day of the month → the last day (§ 192 BGB), then the shift (§ 193 BGB)
    pytest.param("2026-11-20", 1, 31, "2026-12-31", id="end of the following month"),
    pytest.param("2026-11-20", 1, 15, "2026-12-15", id="15th of the following month, before the month's day"),
    pytest.param("2026-01-31", 1, 31, "2026-03-02", id="Sat 28 Feb is the month's end, moved to Monday"),
    pytest.param("2026-11-20", 0, 31, "2026-11-30", id="end of this month"),
    pytest.param("2026-12-03", 2, 30, "2027-03-01", id="a day February lacks: Sun 28 Feb, moved to Monday"),
]


def test_a_period_to_a_day_of_the_month_ends_there() -> None:
    """ "bis zum Ende des Folgemonats", "am 15. des Folgemonats": the period is counted, then its end moves to that
    day of its month — the end of a month is its last day (§ 192 BGB) — and only then off a weekend or holiday."""

    def check(letter: str, months: int, day: int, expected: str) -> None:
        receipt = compute_due(month_end_spec(amount=months, day_of_month=day), private(document_date=letter))
        assert (receipt.due_date, receipt.confidence) == (expected, "high"), receipt.warnings
        assert "bgb_192" in receipt.rule_ids

    check_rows(MONTH_DAY_ENDS, check)


def test_a_period_to_a_day_of_the_month_says_so_in_its_steps_and_summary() -> None:
    receipt = compute_due(month_end_spec(), private(document_date="2026-11-20", region="NW"))
    assert [step.label for step in receipt.steps[:3]] == [
        "Counting starts the day after Fri 20 Nov 2026",
        "One month later: Sun 20 Dec 2026",
        "To the end of that month: Thu 31 Dec 2026",
    ]
    assert receipt.steps[2].citation == "§ 192 BGB"
    assert receipt.summary == (
        "One month after the letter's date (Fri 20 Nov 2026), to the end of that month, is Thu 31 Dec 2026."
    )
    fifteenth = compute_due(month_end_spec(day_of_month=15), private(document_date="2026-11-20", region="NW"))
    assert fifteenth.steps[2].label == "To the 15th of that month: Tue 15 Dec 2026"


def test_a_period_counted_back_to_a_day_of_the_month() -> None:
    """ "bis zum Ende des Monats vor Kursbeginn am 14.01.2027": one month back, then that month's end — the day
    never moves (a period counted back never ends later), so a safe date stands before a weekend."""
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2027-01-14",
        amount=-1,
        unit="months",
        day_of_month=31,
        nature="payment",
        text="bis zum Ende des Monats vor Kursbeginn",
    )
    receipt = compute_due(spec, private(region="NW"))
    assert (receipt.due_date, receipt.confidence) == ("2026-12-31", "high")
    assert receipt.summary.startswith(
        "One month before Thu 14 Jan 2027, to the end of that month, is Thu 31 Dec"
    )
    weekend = compute_due(spec.model_copy(update={"anchor_date": "2026-11-10"}), private(region="NW"))
    assert (weekend.due_date, weekend.safe_date) == ("2026-10-31", "2026-10-30")  # Sat 31 Oct, kept


BACK_TO_A_MONTH_DAY = [
    # the event, the months counted back, the day of the month, nature, the words → the day: the month that many
    # months before the event's own month, then that day of it — wherever in its month the event falls
    pytest.param(
        "2027-03-01", -1, 31, "declaration", "bis zum Ende des Vormonats", "2027-02-28",
        id="Ende des Vormonats, an event on the 1st",
    ),
    pytest.param("2027-03-01", -1, 15, "payment", "am 15. des Vormonats", "2027-02-15", id="the 15th of the month before"),
    pytest.param(
        "2027-02-01", -1, 31, "other", "zum Monatsende vor Kursbeginn", "2027-01-31",
        id="a course from the 1st: January's end",
    ),
    pytest.param(
        "2027-03-01", -2, 31, "objection", "zum Ende des vorvorigen Monats", "2027-01-31", id="two months back"
    ),
    pytest.param(
        "2027-03-31", -1, 31, "declaration", "bis zum Ende des vorangehenden Monats", "2027-02-28",
        id="an event on its month's last day",
    ),
    pytest.param(
        "2027-03-15", -1, 31, "payment", "spätestens zum Ende des Monats vor dem Umzug", "2027-02-28",
        id="an event in mid-month",
    ),
    pytest.param("2027-03-01", -1, 31, "notice", "zum Ende des Vormonats", "2027-02-28", id="a notice, as before"),
    pytest.param(
        "2027-01-01", -1, 31, "declaration", "by the end of the previous month", "2026-12-31",
        id="into the year before",
    ),
]  # fmt: skip


def test_a_period_counted_back_to_a_day_of_the_month_lies_in_the_month_before_the_event_s() -> None:
    """ "bis zum Ende des Vormonats", "am 15. des Monats vor dem Umzug": the month that many months before the event's
    own month, then that day of it. Never counted from the day before an event on the 1st, which would land a month
    early (Sun 31 Jan for a course that starts Mon 1 Mar); the day never moves later (counted back)."""

    def check(event: str, months: int, day: int, nature: str, words: str, expected: str) -> None:
        spec = DateSpec(
            type="relative",
            anchor="explicit_date",
            anchor_date=event,
            amount=months,
            unit="months",
            day_of_month=day,
            nature=nature,  # type: ignore[arg-type]
            text=words,
        )
        receipt = compute_due(spec, private(region="NW"))
        assert (receipt.due_date, receipt.confidence) == (expected, "high"), receipt.warnings
        assert "bgb_192" in receipt.rule_ids

    check_rows(BACK_TO_A_MONTH_DAY, check)


#: Periods counted back by their length, to a day of a month ("zwei Monate vor Kursbeginn zum Monatsende"): that day of
#: the month on or before the last day the period allows — never later (§§ 187, 188 BGB by analogy): the event, the
#: months counted back, the day of the month, the words → the day.
COUNTED_BACK_TO_A_MONTH_DAY = [
    pytest.param("2027-04-01", -2, 31, "spätestens zwei Monate vor Kursbeginn zum Monatsende", "2027-01-31", id="two months before the 1st"),
    pytest.param("2027-04-01", -1, 31, "spätestens einen Monat vor Kursbeginn zum Monatsende", "2027-02-28", id="one month before the 1st"),
    pytest.param("2027-04-15", -2, 31, "zwei Monate vor Beginn der Maßnahme zum Monatsende", "2027-01-31", id="mid-month: the end before the count"),
    pytest.param("2027-05-01", -1, 31, "einen Monat vor dem Umzug zum Monatsende", "2027-03-31", id="the count ends on a month's end"),
    pytest.param("2027-04-30", -1, 31, "einen Monat vor dem Umzug zum Monatsende", "2027-02-28", id="a month back from the 30th: by 29 Mar"),
    pytest.param("2027-06-10", -3, 15, "drei Monate vor Vertragsbeginn zum 15. eines Monats", "2027-02-15", id="the 15th on or before"),
    pytest.param("2027-07-01", -1, 1, "1 Monat vor Kursbeginn zum Monatsersten", "2027-05-01", id="the 1st: by 31 May, so 1 May"),
    pytest.param("2028-04-01", -1, 31, "one year before the start, at the end of a month", "2027-03-31", id="years"),
]  # fmt: skip


def test_a_period_counted_back_by_its_length_ends_on_the_month_day_on_or_before_it() -> None:
    """ "spätestens zwei Monate vor Kursbeginn zum Monatsende" before a course on Thu 1 Apr 2027: two months back from
    the day before it is Sun 31 Jan 2027, at a month's end Sun 31 Jan — never Sun 28 Feb, which leaves less than two
    months. The words count the months; nothing is unclear."""

    def check(event: str, months: int, day: int, words: str, expected: str) -> None:
        unit = "years" if "year" in words else "months"
        spec = DateSpec(
            type="relative",
            anchor="explicit_date",
            anchor_date=event,
            amount=months,
            unit=unit,  # type: ignore[arg-type]
            day_of_month=day,
            nature="declaration",
            text=words,
        )
        receipt = compute_due(spec, private(region="NW"))
        assert (receipt.due_date, receipt.confidence) == (expected, "high"), receipt.warnings
        assert "bgb_192" in receipt.rule_ids

    check_rows(COUNTED_BACK_TO_A_MONTH_DAY, check)


def test_a_month_day_counted_back_without_words_takes_the_earlier_reading_and_says_so() -> None:
    """A spec without words can't say whether it is "the end of the month before" or "a month before, at a month's
    end": the earlier date (counted by its length) with a soft note naming the other — medium, "Please check"."""
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2027-03-01",
        amount=-1,
        unit="months",
        day_of_month=31,
        nature="declaration",
    )
    receipt = compute_due(spec, private(region="NW"))
    assert (receipt.due_date, receipt.confidence) == ("2027-01-31", "medium")
    assert any("the end of February 2027 (Sun 28 Feb 2027)" in warning for warning in receipt.warnings)
    # where both readings give the same day, nothing is unclear
    same = compute_due(spec.model_copy(update={"anchor_date": "2027-03-31"}), private(region="NW"))
    assert (same.due_date, same.confidence) == ("2027-02-28", "high")


def test_a_period_counted_back_to_a_day_of_the_month_says_which_month() -> None:
    spec = DateSpec(
        type="relative",
        anchor="explicit_date",
        anchor_date="2027-03-01",
        amount=-1,
        unit="months",
        day_of_month=31,
        nature="declaration",
        text="bis zum Ende des Vormonats",
    )
    receipt = compute_due(spec, private(region="NW"))
    assert [step.label for step in receipt.steps[:2]] == [
        "One month before Mon 1 Mar 2027: February 2027",
        "To the end of that month: Sun 28 Feb 2027",
    ]
    assert receipt.steps[0].citation == "§ 192 BGB"
    assert receipt.summary.startswith(
        "One month before Mon 1 Mar 2027, to the end of that month, is Sun 28 Feb 2027, a Sunday;"
    )
    assert (receipt.due_date, receipt.safe_date) == ("2027-02-28", "2027-02-26")  # kept; aim for Fri 26 Feb
    # a year back: the event's month a year earlier, to its end
    year = compute_due(
        spec.model_copy(update={"unit": "years", "text": "bis zum Ende des Vorjahresmonats"}),
        private(region="NW"),
    )
    assert year.due_date == "2026-03-31"


def test_a_statute_s_period_never_ends_later_for_a_day_of_the_month() -> None:
    """A tax objection's month (§ 355 AO) read "bis zum Ende des Folgemonats": the law's end counts — the letter
    can't lengthen the statutory period — with a warning (``medium``). A day of the month before the law's end
    is the letter's earlier date, with the same warning."""
    tax = ctx(region="NW", document_date="2026-11-18", delivery_scope="ao", today="2026-11-24")
    spec = notice_spec(legal_basis="§ 355 Abs. 1 AO", day_of_month=31)
    receipt = compute_due(spec, tax)
    assert (receipt.due_date, receipt.confidence) == ("2026-12-23", "medium")
    assert receipt.summary.endswith("one month later is Wed 23 Dec 2026.")
    assert receipt.warnings[0] == (
        "The letter says one month, to the end of that month, but the law (§ 355 Abs. 1 AO; § 357 AO) gives one "
        "month — please check. We use the earlier of the two dates."
    )
    assert [step.rule_id for step in receipt.steps[5:7]] == ["bgb_192", "ao_355"]
    earlier = compute_due(spec.model_copy(update={"day_of_month": 15}), tax)
    assert (earlier.due_date, earlier.confidence) == ("2026-12-15", "medium")
    assert "to the 15th of that month" in earlier.summary
    # the letter's period differs too: both are named, the earlier end counts
    weeks = compute_due(spec.model_copy(update={"amount": 6, "unit": "weeks", "day_of_month": 31}), tax)
    assert weeks.due_date == "2026-12-23"
    assert weeks.warnings[0].startswith("The letter says six weeks, to the end of that month, but the law")


def test_notes_on_another_delivery_day_count_to_the_same_day_of_the_month() -> None:
    """The notes that name the date from another delivery day count to the letter's day of the month too: an
    authority of unknown Land counted with the 4th day, whose 3rd day ends the period in the same month, has no
    earlier deadline to name; nor has an arrival a day later."""
    spec = notice_spec(legal_basis=None, nature="payment", day_of_month=31)  # "bis Ende des Folgemonats"
    receipt = compute_due(spec, ctx(today="2025-12-02", document_date="2025-12-01", delivery_scope="vwvfg"))
    # the 4th day (Fri 5 Dec) and the 3rd (Thu 4 Dec) both end on Sat 31 Jan, moved to Mon 2 Feb
    assert (receipt.due_date, receipt.confidence) == ("2026-02-02", "high")
    assert not any(warning.startswith(FOURTH_DAY_COUNTED) for warning in receipt.warnings)
    other = notice_spec(nature="other", legal_basis=None, day_of_month=31)
    arrived = ctx(
        region="NW",
        document_date="2026-09-14",
        received_date="2026-09-21",
        received_confirmed=True,
        delivery_scope="ao",
    )
    later = compute_due(other, arrived)
    assert later.due_date == "2026-10-31" and "late_receipt" not in later.rule_ids


# ------------------------------------------------ what the letter itself says of its matter, address and delivery


def test_a_matter_the_letter_dates_before_the_switch_counts_the_3rd_day_and_names_the_4ths_deadline() -> None:
    """Bavaria: posted Tue 3 Nov 2026, the application of 12 Aug 2024 → delivered Fri 6 Nov (3rd day) → Mon 7 Dec
    (Sun 6 Dec moves); a newer matter's 4th day, Sat 7 Nov, gives the same Monday: nothing to check."""
    spec = notice_spec(legal_basis="§ 70 VwGO")

    def receipt(posted: str, *days: str, region: str = "BY") -> Any:
        return compute_due(
            spec,
            ctx(
                today=posted,
                region=region,
                document_date=posted,
                delivery_scope="vwvfg",
                matter_days=tuple(D(day) for day in days),
            ),
        )

    same = receipt("2026-11-03", "2024-08-12")
    assert same.due_date == "2026-12-07"
    assert not any("the start of its matter" in warning for warning in same.warnings)
    # posted Wed 4 Nov: 3rd day Sat 7 Nov → Mon 7 Dec; 4th day Sun 8 Nov → Tue 8 Dec
    older = receipt("2026-11-04", "2026-10-01", "2024-08-12")
    assert (older.due_date, older.confidence) == ("2026-12-07", "medium")
    [note] = [warning for warning in older.warnings if "the start of its matter" in warning]
    assert "Mon 12 Aug 2024" in note and "Bayern" in note and "Art. 98 BayVwVfG" in note
    assert "Sun 8 Nov 2026" in note and "Tue 8 Dec 2026" in note
    assert (
        "vwvfg_land_old_procedures" not in older.rule_ids
    )  # its own day is counted: no earlier deadline to name
    # begun after the switch, or in a Land that keeps no old procedures: the 4th day
    assert receipt("2026-11-04", "2025-08-12").due_date == "2026-12-08"
    assert receipt("2026-11-04", "2024-08-12", region="NW").due_date == "2026-12-08"


def test_a_letter_that_states_the_3rd_day_counts_it_only_where_the_law_may_say_the_same() -> None:
    """Posted Wed 11 Nov 2026: the 3rd day, Sat 14 Nov, gives Mon 14 Dec, the 4th, Sun 15 Nov, gives Tue 15 Dec — under the
    AO Mon 16 Nov and Wed 16 Dec. Where the 4th day is the law's without a doubt, an old text changes nothing: the right
    date, nothing to check."""
    spec = notice_spec(legal_basis="§ 70 VwGO")

    def receipt(says: bool = True, **given: Any) -> Any:
        base: dict[str, Any] = {"delivery_scope": "vwvfg", "states_third_day": says, **given}
        return compute_due(spec, ctx(today="2026-11-11", document_date="2026-11-11", **base))

    for given, due in (
        ({"region": "NW"}, "2026-12-15"),
        ({"region": "NW", "delivery_scope": "sgbx"}, "2026-12-15"),
        ({"region": "NW", "delivery_scope": "ao"}, "2026-12-16"),
        ({"region": "BY", "federal_authority": True}, "2026-12-15"),
    ):
        old_text = receipt(**given)
        assert (old_text.due_date, old_text.confidence, old_text.warnings) == (due, "high", []), given
        assert old_text == receipt(says=False, **given)
    # Mecklenburg-Vorpommern keeps the 3rd day for an older matter: the earlier date, the later one named
    older = receipt(region="MV")
    assert (older.due_date, older.confidence) == ("2026-12-14", "medium")
    [note] = older.warnings
    assert "names the 3rd day" in note and "§ 120a VwVfG M-V" in note
    assert "Sun 15 Nov 2026" in note and "Tue 15 Dec 2026" in note and "please check" in note
    # a start the letter gives from after the switch settles nothing; one from before it, alone, leaves nothing to check
    assert receipt(region="MV", matter_days=(D("2026-09-02"),)).warnings == [note]
    both = receipt(region="MV", matter_days=(D("2024-08-12"), D("2026-09-02")))
    assert (both.due_date, both.confidence) == ("2026-12-14", "medium")
    assert "the start of its matter on Mon 12 Aug 2024" in both.warnings[0]
    sure = receipt(region="MV", matter_days=(D("2024-08-12"),))
    assert (sure.due_date, sure.confidence, sure.warnings) == ("2026-12-14", "high", [])
    # the Land isn't known: the earlier date, and the app asks for the Land
    unknown = receipt()
    assert (unknown.due_date, unknown.warnings) == ("2026-12-14", [LAND_DAYS_UNCONFIRMED])


def test_an_arrival_on_the_4th_day_needs_no_proof_where_the_4th_day_counts() -> None:
    """Posted Tue 3 Feb 2026 with an old text, in the box on Sat 7 Feb, the 4th day: the date stands, and nothing asks for
    an envelope. In Bavaria the 3rd day was counted, and the note says so, not that the law does."""
    spec = notice_spec(legal_basis="§ 70 VwGO")

    def told(**given: Any) -> Any:
        letter = ctx(today="2026-02-10", document_date="2026-02-03", states_third_day=True, **given)
        return compute_due(spec, replace(letter, received_date=D("2026-02-07"), received_confirmed=True))

    for scope in ("vwvfg", "sgbx"):
        right = told(delivery_scope=scope, region="NW")
        assert (right.due_date, right.confidence, right.warnings) == ("2026-03-09", "high", [])
    kept = told(delivery_scope="vwvfg", region="BY")
    assert kept.due_date == "2026-03-06"
    assert any("after the day we counted it as delivered (Fri 6 Feb 2026)" in note for note in kept.warnings)
    assert not any("legally counts as delivered" in note for note in kept.warnings)


def test_a_tax_letter_addressed_abroad_counts_a_month_after_posting() -> None:
    """§ 122 Abs. 2 Nr. 2 AO: posted Tue 9 Mar 2027 to Vienna → delivered Fri 9 Apr → Mon 10 May (Sun 9 May moves).
    At home it would be Mon 15 Mar (Sat 13 moves) → Thu 15 Apr: the note names that day."""
    spec = notice_spec(legal_basis="§ 355 Abs. 1 AO")
    base: dict[str, Any] = {"today": "2027-03-20", "region": "NW", "document_date": "2027-03-09"}
    abroad = compute_due(spec, ctx(**base, delivery_scope="ao", sent_abroad="Austria"))
    assert (abroad.due_date, abroad.confidence) == ("2027-05-10", "medium")
    [note] = [warning for warning in abroad.warnings if "addressed to Austria" in warning]
    assert "Thu 15 Apr 2027" in note and "please check the address" in note
    assert compute_due(spec, ctx(**base, delivery_scope="ao")).due_date == "2027-04-15"
    # a person who lives in a German Land by their profile: the domestic day counts, the note names the later one
    for land in ("NW", "BY"):
        home = compute_due(
            spec, ctx(**base, delivery_scope="ao", sent_abroad="Austria", recipient_region=land)
        )
        assert (home.due_date, home.confidence) == ("2027-04-15", "medium")
        [note] = [warning for warning in home.warnings if "addressed to Austria" in warning]
        assert "Mon 10 May 2027" in note and "We kept the earlier date" in note
    moved = ctx(**base, delivery_scope="ao", sent_abroad="Austria", recipient_region="NW", country="AT")
    assert compute_due(spec, moved).due_date == "2027-05-10"
    # counted back from the delivery day, the domestic day is the earlier one: nothing to say
    before = notice_spec(amount=-3, unit="days", nature="other")
    counted_back = compute_due(before, ctx(**base, delivery_scope="ao", sent_abroad="Austria"))
    assert counted_back.due_date == "2027-03-11"
    assert counted_back == compute_due(before, ctx(**base, delivery_scope="ao"))
    # only a letter by post, and only under the AO (§ 41 Abs. 2 VwVfG has no other rule for it here)
    online = spec.model_copy(update={"delivery_rule": "de_admin_portal"})
    for other in (
        compute_due(online, ctx(**base, delivery_scope="ao", sent_abroad="Austria")),
        compute_due(spec, ctx(**base, delivery_scope="vwvfg", sent_abroad="Austria")),
    ):
        assert not any("addressed to" in warning for warning in other.warnings)
        assert other.due_date is not None and other.due_date < "2027-04-20"


def test_a_letter_without_its_own_date_counts_from_the_one_delivery_day_it_states() -> None:
    """A judgment whose date wasn't read, "zugestellt am 08.02.2027": two weeks from that day, "please check" — never
    from one of two such days, nor from one still to come."""
    spec = DateSpec(type="relative", anchor="receipt", amount=2, unit="weeks", nature="objection")

    def due(*days: str) -> Any:
        return compute_due(spec, ctx(today="2027-02-12", delivery_days=tuple(D(day) for day in days)))

    one = due("2027-02-08")
    assert (one.due_date, one.confidence) == ("2027-02-22", "medium")
    assert any("own date is missing" in warning and "Mon 8 Feb 2027" in warning for warning in one.warnings)
    assert due("2027-02-08", "2027-02-09").due_date is None
    assert due("2027-02-15").due_date is None
    assert due().due_date is None
