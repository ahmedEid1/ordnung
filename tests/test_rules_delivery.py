"""Deemed delivery (Bekanntgabefiktion) — worked examples from the legal research.

Research rules cited in the ids: ``ao122`` = ao_122_post_inland_4_days / ao_bekanntgabefiktion_4_tage,
``aoshift`` = ao_bekanntgabe_weekend_holiday_shift, ``abroad`` = ao_122_post_ausland_one_month,
``ao2a`` = ao_122_2a_electronic_4_days, ``elster`` = ao_122a_elster_datenabruf, ``vwvfg`` =
vwvfg_41_post_4_days_no_shift, ``ozg`` = vwvfg_electronic_abruf_ozg, ``sgbx`` =
sgbx_37_post_electronic_4_days_no_shift, ``vwzg`` = vwzg_zustellung_einschreiben_pzu, ``regime`` =
bekanntgabe_regime_selection.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date, timedelta
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from helpers_tables import check_rows
from ordnung.models import DateSpec
from ordnung.rules.calendar_de import REGION_NAMES
from ordnung.rules.deadlines import RuleContext
from ordnung.rules.delivery import (
    ALL_SWITCHED,
    FOURTH_DAY_COUNTED,
    LAND_DAYS_UNCONFIRMED,
    LAND_EMAIL_UNCONFIRMED,
    MAY_BE_PUBLIC_KINDS,
    MAY_COUNT_THREE_DAYS,
    THIRD_DAY_STATED,
    VWVFG_FOUR_DAY_FROM,
    VWVFG_OLD_PROCEDURES,
    VWVFG_THREE_DAYS,
    decides_other_dues,
    deemed_delivery,
    fiction_days,
    fourth_day_law,
    is_federal_authority,
    is_private_sender,
    notified_under_ao,
    resolve_delivery,
    scope_for_party_kind,
)
from ordnung.rules.due import compute_due

D = date.fromisoformat


DEEMED_DELIVERY_EXAMPLES = [
    # AO: 4th day, moved off weekends and holidays (BFH IX R 68/98)
    pytest.param("2026-09-15", "ao", "post", "NW", "2026-09-21", id="hero-tax-assessment-sat-to-mon"),
    pytest.param("2026-09-29", "ao", "post", "NW", "2026-10-05", id="ao122-sat-holiday-to-mon"),
    pytest.param("2026-09-24", "ao", "post", None, "2026-09-28", id="ao122-mon-sep-28"),
    pytest.param("2026-12-22", "ao", "post", "BE", "2026-12-28", id="ao122-christmas-berlin"),
    pytest.param("2025-02-07", "ao", "post", None, "2025-02-11", id="ao122-BFH-IX-B-95-25"),
    pytest.param("2026-09-21", "ao", "post", "NW", "2026-09-25", id="ao122-fri-no-shift"),
    pytest.param("2026-10-28", "ao", "post", "SN", "2026-11-02", id="ao-einspruch-leipzig"),
    pytest.param("2026-02-27", "ao", "post", "HE", "2026-03-03", id="ao-einspruch-hessen"),
    pytest.param("2024-12-30", "ao", "post", "NW", "2025-01-02", id="ao122-transition-3-day-rule"),
    pytest.param("2025-01-02", "ao", "post", "NW", "2025-01-06", id="ao122-transition-nrw"),
    pytest.param("2025-01-02", "ao", "post", "BY", "2025-01-07", id="ao122-transition-bavaria-epiphany"),
    pytest.param("2025-12-31", "ao", "post", None, "2026-01-05", id="ao122-new-year"),
    pytest.param("2025-10-27", "ao", "post", "NI", "2025-11-03", id="aoshift-reformation-day-NI"),
    pytest.param("2025-10-27", "ao", "post", "BY", "2025-10-31", id="aoshift-no-holiday-BY"),
    pytest.param("2026-10-28", "ao", "post", "BY", "2026-11-02", id="aoshift-every-land"),
    pytest.param("2026-09-14", "ao", "post", None, "2026-09-18", id="early-receipt-irrelevant"),
    pytest.param("2026-10-16", "ao", "post", None, "2026-10-20", id="anchor-letter-date"),
    pytest.param("2026-10-19", "ao", "post", None, "2026-10-23", id="anchor-confirmed-posting"),
    pytest.param("2026-09-21", "ao", "post", None, "2026-09-25", id="regime-familienkasse-kindergeld"),
    pytest.param("2026-12-23", "ao", "electronic", None, "2026-12-28", id="ao2a-email-christmas"),
    pytest.param("2026-10-30", "ao", "electronic", None, "2026-11-03", id="ao2a-fax"),
    pytest.param("2026-04-02", "ao", "portal", None, "2026-04-07", id="elster-easter"),
    pytest.param("2026-09-25", "ao", "portal", None, "2026-09-29", id="elster-sep"),
    pytest.param("2025-12-19", "ao", "portal", None, "2025-12-23", id="elster-2025-notification"),
    pytest.param("2026-10-28", "ao", "post", "NW", "2026-11-02", id="vwzg-einschreiben-finanzamt"),
    # VwVfG: 4th day, never moved (prevailing case law)
    pytest.param("2026-09-29", "vwvfg", "post", "NW", "2026-10-03", id="vwvfg-bauamt-sat-holiday"),
    pytest.param("2026-10-27", "vwvfg", "post", "NI", "2026-10-31", id="vwvfg-hannover"),
    pytest.param("2026-12-23", "vwvfg", "post", "NW", "2026-12-27", id="vwvfg-auslaenderbehoerde"),
    pytest.param("2026-09-21", "vwvfg", "post", "NW", "2026-09-25", id="vwgo-stadt-koeln"),
    pytest.param("2026-10-30", "vwvfg", "electronic", "BE", "2026-11-03", id="ozg-federal-email"),
    pytest.param("2026-09-10", "vwvfg", "portal", "NW", "2026-09-11", id="ozg-portal-day-after-download"),
    pytest.param(
        "2026-10-28", "vwvfg", "post", "NW", "2026-11-01", id="vwzg-einschreiben-auslaenderbehoerde"
    ),
    pytest.param("2026-09-21", "vwvfg", "post", "NW", "2026-09-25", id="owig-einschreiben-deemed-zustellung"),
    pytest.param("2026-09-29", "vwvfg", "post", "HE", "2026-10-02", id="vwvfg-hessen-3rd-day"),
    # SGB X: 4th day, never moved (BSG B 14 AS 12/09 R)
    pytest.param("2026-09-29", "sgbx", "post", None, "2026-10-03", id="sgbx-jobcenter"),
    pytest.param("2026-12-23", "sgbx", "post", None, "2026-12-27", id="sgbx-krankenkasse-sunday"),
    pytest.param("2026-11-27", "sgbx", "post", "BE", "2026-12-01", id="sgg-krankenkasse-berlin"),
    pytest.param("2026-11-25", "sgbx", "post", None, "2026-11-29", id="sgbx-jobcenter-nov"),
    pytest.param("2026-10-29", "sgbx", "post", None, "2026-11-02", id="sgbx-drv"),
    pytest.param("2026-09-30", "sgbx", "portal", None, "2026-10-04", id="sgbx-portal-notification"),
    pytest.param("2007-09-26", "sgbx", "post", None, "2007-09-29", id="sgbx-BSG-B-14-AS-12-09-R-3-day"),
    pytest.param("2026-10-28", "sgbx", "post", None, "2026-11-01", id="klage-sgg-berlin"),
]


def test_deemed_delivery_examples() -> None:
    def check(posted: str, scope: str, channel: str, region: str | None, expected: str) -> None:
        day, steps = deemed_delivery(D(posted), scope=scope, channel=channel, region=region)  # type: ignore[arg-type]
        assert day == D(expected)
        assert steps[-1].date == expected

    check_rows(DEEMED_DELIVERY_EXAMPLES, check)


SCOPE_BY_NAME_AND_REMEDY = [
    # Social-benefits agencies are usually filed as a plain authority: the name decides.
    ("authority", "Jobcenter Beispielkreis", "widerspruch", None, "sgbx"),
    ("authority", "Muster-Rentenversicherung Bund", "widerspruch", None, "sgbx"),
    ("insurer", "Deutsche Rentenversicherung Westfalen", None, None, "sgbx"),
    ("other", "Agentur für Arbeit Musterstadt", None, None, "sgbx"),
    (
        "university",
        "Studierendenwerk Musterstadt – Amt für Ausbildungsförderung (BAföG)",
        None,
        None,
        "sgbx",
    ),
    (None, "Wohngeldstelle der Stadt Musterstadt", None, None, "sgbx"),
    # … or the remedy notice names the social courts.
    ("authority", "Stadt Musterstadt", "widerspruch", "Klage beim Sozialgericht Musterstadt", "sgbx"),
    ("authority", "Kreis Beispiel", "widerspruch", "Widerspruch nach § 84 SGG", "sgbx"),
    # The Familienkasse: Einspruch (child benefit under the EStG) is tax law, otherwise social law.
    ("authority", "Familienkasse Muster-Mitte", "einspruch", None, "ao"),
    ("authority", "Familienkasse Muster-Mitte", "widerspruch", None, "sgbx"),
    # Everything else keeps the kind's scope.
    (
        "authority",
        "Ausländerbehörde Musterstadt",
        "widerspruch",
        "Klage beim Verwaltungsgericht",
        "vwvfg",
    ),
    ("university", "Hochschule Musterstadt", "widerspruch", None, "vwvfg"),
    ("insurer", "Muster Haftpflicht AG", None, None, None),
    ("company", None, None, None, None),
    (None, None, None, None, None),
    # Kinds that are already specific are never overridden by a name.
    ("tax_office", "Finanzamt Musterstadt (Familienkasse)", "widerspruch", None, "ao"),
    ("health_insurer", "Musterkasse", "widerspruch", None, "sgbx"),
    ("landlord", "Wohngeld-Beratung GmbH", None, None, None),
]


def test_scope_refined_by_sender_name_and_remedy() -> None:
    def check(
        kind: str | None,
        name: str | None,
        remedy_type: str | None,
        remedy_text: str | None,
        expected: str | None,
    ) -> None:
        scope = scope_for_party_kind(kind, name=name, remedy_type=remedy_type, remedy_text=remedy_text)
        assert scope == expected

    check_rows(SCOPE_BY_NAME_AND_REMEDY, check)


AO_ABROAD_EXAMPLES = [
    ("2026-09-15", "2026-10-15"),  # abroad: Austria
    ("2026-01-30", "2026-03-02"),  # abroad: France, 28 Feb (Sat) → Mon 2 Mar
]


def test_ao_abroad_one_month() -> None:
    def check(posted: str, expected: str) -> None:
        day, steps = deemed_delivery(D(posted), scope="ao", abroad=True)
        assert day == D(expected)
        assert steps[0].rule_id == "ao_122_2_2"

    check_rows(AO_ABROAD_EXAMPLES, check)


def test_abroad_only_changes_tax_letters() -> None:
    day, _ = deemed_delivery(D("2026-09-15"), scope="sgbx", abroad=True)
    assert day == D("2026-09-19")


def test_vwvfg_day_is_not_moved_and_says_so() -> None:
    result = resolve_delivery(D("2026-09-29"), scope="vwvfg", region="NW")
    assert result.day == result.raw_day == D("2026-10-03")
    assert "does not move" in result.steps[-1].label
    assert result.uncertainty is None


def test_ao_shift_step_cites_bfh() -> None:
    result = resolve_delivery(D("2026-09-15"), scope="ao", region="NW")
    assert [s.rule_id for s in result.steps] == ["ao_122_2_1", "ao_fiction_shift"]
    assert result.raw_day == D("2026-09-19")
    assert "Saturday" in result.steps[-1].label


def test_unknown_scope_uses_earliest_plausible_day() -> None:
    # Unknown Land and unknown procedural law: the 4th day of federal law and most Länder, never moved (SPEC § 21);
    # the 3rd, which Hessen and the Saarland count, for the caller's note
    result = resolve_delivery(D("2026-09-29"), scope=None, region=None)
    assert (result.day, result.third_day, result.uncertainty) == (D("2026-10-03"), D("2026-10-02"), None)
    assert result.steps[0].rule_id == "delivery_scope_unknown"
    # ... the 3rd day itself where the letter shows a sign of Hessen or the Saarland
    result = resolve_delivery(D("2026-09-29"), scope=None, region=None, may_be_in={"NW", "HE"})
    assert (result.day, result.third_day, result.uncertainty) == (
        D("2026-10-02"),
        None,
        LAND_DAYS_UNCONFIRMED,
    )
    assert result.steps[0].rule_id == "vwvfg_land_days"
    # Known 4-day Land: 4th day, not moved.
    result = resolve_delivery(D("2026-09-29"), scope=None, region="NW")
    assert (result.day, result.third_day) == (D("2026-10-03"), None)
    assert result.steps[0].rule_id == "delivery_scope_unknown"
    assert "letters from this kind of sender" in result.steps[-1].label


def test_vwvfg_unknown_land_uses_the_4th_day_but_not_before_2025_rule() -> None:
    unknown = resolve_delivery(D("2026-09-29"), scope="vwvfg", region=None)
    assert (unknown.day, unknown.third_day, unknown.uncertainty) == (D("2026-10-03"), D("2026-10-02"), None)
    assert unknown.steps[0].label == "Counts as delivered on the 4th day after posting: Sat 3 Oct 2026"
    # Before 2025 every scope used 3 days anyway.
    before = resolve_delivery(D("2024-12-30"), scope="vwvfg", region=None)
    assert (before.day, before.third_day, before.uncertainty) == (D("2025-01-02"), None, None)


#: A general authority whose Land isn't known (posted, the Länder the letter gives a sign of, the day, the 3rd day for
#: the note, the warning). Federal law and every Land but Hessen and the Saarland count the 4th day; before Hamburg's
#: switch on 14 May 2025, the last Land's, the 3rd day may count in more Länder, and so the 3rd day is kept.
UNKNOWN_LAND_DAYS = [
    pytest.param("2026-09-29", (), "2026-10-03", "2026-10-02", None, id="no-sign"),
    pytest.param("2026-09-29", ("NW", "BY"), "2026-10-03", "2026-10-02", None, id="signs-of-4-day-lands"),
    pytest.param("2026-09-29", ("HE",), "2026-10-02", None, LAND_DAYS_UNCONFIRMED, id="sign-of-hessen"),
    pytest.param(
        "2026-09-29", ("SL", "RP"), "2026-10-02", None, LAND_DAYS_UNCONFIRMED, id="sign-of-saarland"
    ),
    pytest.param("2025-05-13", (), "2025-05-16", None, LAND_DAYS_UNCONFIRMED, id="before-hamburg-switched"),
    pytest.param("2025-05-14", (), "2025-05-18", "2025-05-17", None, id="hamburg-switched"),
]


@pytest.mark.parametrize(("posted", "signs", "day", "third", "warning"), UNKNOWN_LAND_DAYS)
def test_an_unknown_land_counts_the_4th_day_unless_a_sign_points_to_the_3rd(
    posted: str, signs: tuple[str, ...], day: str, third: str | None, warning: str | None
) -> None:
    result = resolve_delivery(D(posted), scope="vwvfg", region=None, may_be_in=signs)
    assert (result.day, result.third_day, result.uncertainty) == (
        D(day),
        None if third is None else D(third),
        warning,
    )
    assert result.steps[0].rule_id == ("vwvfg_41_2" if third else "vwvfg_land_days")
    # a known Land decides alone: its signs are only for an unknown one
    assert resolve_delivery(D(posted), scope="vwvfg", region="NW", may_be_in=("HE",)).third_day is None


def test_the_lands_that_may_count_the_3rd_day() -> None:
    """Hessen by its own law and the Saarland, whose rule could not be read; the last Land switched on 14 May 2025."""
    assert MAY_COUNT_THREE_DAYS == VWVFG_THREE_DAYS | {"SL"} == set(REGION_NAMES) - set(VWVFG_FOUR_DAY_FROM)
    assert ALL_SWITCHED == D("2025-05-14") == VWVFG_FOUR_DAY_FROM["HH"]
    assert FOURTH_DAY_COUNTED.startswith("We counted the 4th day after posting")


#: Federal authorities (§ 1 Abs. 1 Nr. 1 VwVfG) by their name, filed as a plain authority, as one of no kind or as an
#: immigration office (the BAMF): the federal VwVfG wherever they sit.
FEDERAL_AUTHORITIES = [
    ("authority", "Bundesamt für Migration und Flüchtlinge"),
    ("immigration_office", "BAMF – Außenstelle Gießen"),
    ("authority", "Bundesamt für Justiz"),
    ("other", "Kraftfahrt-Bundesamt"),
    (None, "Luftfahrt-Bundesamt"),
    ("authority", "Eisenbahn-Bundesamt"),
    ("authority", "Bundesnetzagentur für Elektrizität, Gas, Telekommunikation, Post und Eisenbahnen"),
    ("authority", "Bundesverwaltungsamt"),
    ("authority", "Bundeskartellamt"),
    ("authority", "Bundesamt für Kartographie und Geodäsie"),
    ("authority", "Bundesanstalt für Finanzdienstleistungsaufsicht (BaFin)"),
    ("authority", "Bundesministerium des Innern"),
    ("authority", "Bundespolizeidirektion Sankt Augustin"),
    ("authority", "Bundeszentrale für politische Bildung"),
    ("authority", "Bundesinstitut für Arzneimittel und Medizinprodukte"),
    ("university", "Universität der Bundeswehr München"),
]


def test_a_federal_authority_counts_the_federal_4th_day_wherever_it_sits() -> None:
    def check(kind: str | None, name: str) -> None:
        scope = scope_for_party_kind(kind, name=name)
        assert scope == "vwvfg" and is_federal_authority(name, scope=scope)
        for region, signs in ((None, ()), (None, ("HE",)), ("HE", ()), ("SL", ())):
            result = resolve_delivery(
                D("2026-09-29"), scope=scope, region=region, federal=True, may_be_in=signs
            )
            assert (result.day, result.third_day, result.uncertainty) == (D("2026-10-03"), None, None)
            assert result.steps[0].rule_id == "vwvfg_41_2"
            assert result.steps[0].label == (
                "A federal authority's letter counts as delivered on the 4th day after posting: Sat 3 Oct 2026"
            )
        # an e-mailed decision too: Brandenburg's own rule is for its own authorities
        mail = resolve_delivery(D("2026-10-30"), scope=scope, channel="electronic", federal=True)
        assert (mail.day, mail.uncertainty) == (D("2026-11-03"), None)
        # before 2025 the federal law counted the 3rd day
        assert resolve_delivery(D("2024-12-20"), scope=scope, federal=True).day == D("2024-12-23")

    check_rows(FEDERAL_AUTHORITIES, check)


#: Not federal authorities: social law (the employment agency, the pension insurance), tax law (the Bundeszentralamt für
#: Steuern), a federal court, a town ("Bundesstadt Bonn"), a Land's own office, or a firm that only names one.
NOT_FEDERAL = [
    ("authority", "Bundesagentur für Arbeit, Agentur für Arbeit Köln", "sgbx"),
    ("authority", "Bundesanstalt für Arbeit", "sgbx"),
    ("authority", "Deutsche Rentenversicherung Bund", "sgbx"),
    ("authority", "Familienkasse der Bundesagentur für Arbeit", "sgbx"),
    ("authority", "Bundeszentralamt für Steuern", "ao"),
    ("authority", "Bundesverwaltungsgericht", "vwvfg"),
    ("authority", "Bundesstadt Bonn – Bürgeramt", "vwvfg"),
    ("authority", "Landesamt für Bürger- und Ordnungsangelegenheiten", "vwvfg"),
    ("company", "Bundesanstalt für Immobilienaufgaben", None),
    ("landlord", "Bundesanstalt für Immobilienaufgaben", None),
]


def test_social_tax_and_other_senders_are_no_federal_authority() -> None:
    def check(kind: str, name: str, scope: str | None) -> None:
        assert scope_for_party_kind(kind, name=name) == scope
        assert not is_federal_authority(name, scope=scope_for_party_kind(kind, name=name))  # type: ignore[arg-type]

    check_rows(NOT_FEDERAL, check)
    assert not is_federal_authority(None, scope="vwvfg")
    assert not is_federal_authority("Bundesamt für Justiz", scope="ao")


#: Tax law (§ 122 AO) by the sender's name or the letter's remedy notice, whatever kind the reader filed the sender as
#: — a plain authority, one of no kind, or (by its name only) a firm: (kind, name, remedy, notice, scope).
TAX_SCOPE = [
    # tax authorities by their name: customs (motor vehicle tax), the federal tax office, a town's tax office
    ("authority", "Hauptzollamt Köln", "einspruch", None, "ao"),
    ("other", "HZA Bielefeld – Kraftfahrzeugsteuer", None, None, "ao"),
    ("authority", "Generalzolldirektion", None, None, "ao"),
    (None, "Bundeszentralamt für Steuern", "einspruch", None, "ao"),
    ("authority", "BZSt", None, None, "ao"),
    ("authority", "Stadt Musterstadt – Steueramt", "widerspruch", None, "ao"),
    ("company", "Hauptzollamt Hannover", None, None, "ao"),
    # a municipality's Realsteuer notice (§ 1 Abs. 2 AO): the name or the notice says so, whatever its remedy
    ("authority", "Stadt Musterstadt", "widerspruch", "Widerspruch gegen den Grundsteuerbescheid", "ao"),
    ("authority", "Gemeinde Beispiel, Gewerbesteuerstelle", "widerspruch", None, "ao"),
    ("other", "Stadtkasse Musterstadt", "widerspruch", "gegen die Festsetzung der Grundsteuer B", "ao"),
    # a remedy notice under the AO
    ("authority", "Kreis Beispiel", "einspruch", "Einspruch nach § 347 AO beim Kreis Beispiel", "ao"),
    (
        "authority",
        "Stadt Musterstadt",
        "einspruch",
        "Die Einspruchsfrist beträgt einen Monat (§ 355 Abs. 1 AO).",
        "ao",
    ),
    ("authority", "Kirchensteueramt", "einspruch", None, "ao"),
    ("authority", "Zweckverband", "einspruch", "gemäß der Abgabenordnung", "ao"),
    ("authority", "Stadt Musterstadt", "einspruch", "Einspruch nach § 347 der Abgabenordnung", "ao"),
    ("authority", "Muster-Amt", "klage", "Klage beim Finanzgericht Münster", "ao"),
    ("authority", "Muster-Amt", "einspruch", "Einspruch beim Finanzamt Musterstadt", "ao"),
    # not tax law: a fee under a Land KAG (its late-payment surcharge under the AO), the Grundsteuergesetz cited by
    # another notice, a social agency, a tax adviser or a firm that files Grundsteuer returns, a firm quoting a notice
    (
        "authority",
        "Stadt Musterstadt",
        "widerspruch",
        "Widerspruch gegen den Gebührenbescheid; Säumniszuschläge nach § 240 AO",
        "vwvfg",
    ),
    ("authority", "IHK Musterstadt", "widerspruch", "Beitrag nach dem Gewerbesteuergesetz bemessen", "vwvfg"),
    ("authority", "Stadt Musterstadt", "widerspruch", "Einspruch beim Finanzamt", "vwvfg"),
    (
        "authority",
        "Jobcenter Musterstadt",
        "widerspruch",
        "Widerspruch; Grundsteuer ist in den Kosten der Unterkunft",
        "sgbx",
    ),
    ("company", "Steuerberatung Müller", "einspruch", "Einspruch beim Finanzamt, § 347 AO", None),
    ("company", "Grundsteuer-Service GmbH", None, None, None),
    ("company", "Muster Steuerverwaltungs-GmbH", None, None, None),
    ("landlord", "Muster Wohnen GmbH", None, "Grundsteuer anteilig umgelegt", None),
    # the AO named only as another provision's law; a sender of unknown kind passing the Grundsteuer on; the tax
    # office's Gewerbesteuermessbescheid an IHK's dues are measured by
    (
        "authority",
        "Stadt Köln – Abfallwirtschaft",
        "widerspruch",
        "Widerspruch gegen den Gebührenbescheid; Säumniszuschläge nach § 240 der Abgabenordnung",
        "vwvfg",
    ),
    ("other", "Hausverwaltung Schmidt", "widerspruch", "Die Grundsteuer wird anteilig umgelegt.", None),
    ("authority", "IHK Köln", "widerspruch", "Beitrag nach dem Gewerbesteuermessbescheid bemessen", "vwvfg"),
    # the Grundsteuer or Gewerbesteuer beside a fee or another local tax: the earlier date of a general authority
    (
        "authority",
        "Gemeinde Beispielheim",
        "widerspruch",
        "Gegen die Festsetzung der Grundsteuer B und der Straßenreinigungsgebühr können Sie Widerspruch einlegen",
        "vwvfg",
    ),
    ("authority", "Stadt Beispielau", "widerspruch", "gegen den Grundsteuer- und Gebührenbescheid", "vwvfg"),
    ("authority", "Stadt Beispielau", "klage", "Klage gegen Grundsteuer und Gebühren 2028", "vwvfg"),
    (
        "authority",
        "Stadt Beispielau, Gewerbesteuerstelle",
        "widerspruch",
        "gegen die Vergnügungssteuer",
        "vwvfg",
    ),
    (
        None,
        "Stadt Beispielau",
        "widerspruch",
        "gegen den Grundsteuerbescheid und den Hundesteuerbescheid",
        None,
    ),
    ("other", "Stadtkasse Beispielau", "widerspruch", "Grundsteuerbescheid mit Abfallgebühren", None),
    # … not where the notice itself follows the AO, nor for the words any notice of the tax holds
    (
        "authority",
        "Stadt Beispielau",
        "einspruch",
        "Einspruch gegen Grundsteuer und Abfallgebühren (§ 347 AO)",
        "ao",
    ),
    (
        "authority",
        "Gemeinde Beispielheim, Steuern und Abgaben",
        "widerspruch",
        "Widerspruch gegen den Grundsteuerbescheid; die Zahlung öffentlicher Abgaben hält er nicht auf (§ 80 VwGO). "
        "Säumniszuschläge nach § 240 der Abgabenordnung, Mahngebühren nach der Satzung.",
        "ao",
    ),
    (
        "authority",
        "Stadt Müllheim",
        "widerspruch",
        "Widerspruch gegen die Grundsteuer bei der Stadt Müllheim",
        "ao",
    ),
    (
        "authority",
        "Stadt Beispielau",
        "widerspruch",
        "Widerspruch gegen den Gewerbesteuerbescheid; gegen den Körperschaftsteuer- oder Messbescheid beim Finanzamt",
        "ao",
    ),
]


def test_tax_law_by_the_senders_name_or_its_remedy_notice() -> None:
    def check(
        kind: str | None, name: str, remedy_type: str | None, notice: str | None, expected: str | None
    ) -> None:
        assert scope_for_party_kind(kind, name=name, remedy_type=remedy_type, remedy_text=notice) == expected

    check_rows(TAX_SCOPE, check)


def test_fiction_days_and_scope_mapping() -> None:
    assert fiction_days(D("2024-12-31")) == 3
    assert fiction_days(D("2025-01-01")) == 4
    assert scope_for_party_kind("tax_office") == "ao"
    assert scope_for_party_kind("health_insurer") == "sgbx"
    assert scope_for_party_kind("immigration_office") == "vwvfg"
    assert scope_for_party_kind("authority") == "vwvfg"
    assert scope_for_party_kind("gym") is None
    assert scope_for_party_kind(None) is None
    assert {"NW", "BY", "BE"} <= set(VWVFG_FOUR_DAY_FROM)
    assert "HE" not in VWVFG_FOUR_DAY_FROM


#: Each Land's own delivery day for its authorities' letters (checked against the Länder gazettes on 4 Nov 2026,
#: docs/deadline-rules.md § 5): (Land, posted, channel, day, rule id of the delivery step, warning — or words it
#: holds).
_LAND_DAYS: list[tuple[str | None, str, str, str, str, str | tuple[str, ...] | None]] = [
    # Thüringen: the federal VwVfG by reference (§ 1 ThürVwVfG), the 4th day from 1 January 2025
    ("TH", "2024-12-31", "post", "2025-01-03", "vwvfg_41_2", None),
    ("TH", "2025-01-01", "post", "2025-01-05", "vwvfg_41_2", None),
    ("TH", "2025-01-02", "post", "2025-01-06", "vwvfg_41_2", None),
    ("TH", "2026-09-29", "post", "2026-10-03", "vwvfg_41_2", None),  # a Saturday, not moved
    ("TH", "2026-10-30", "electronic", "2026-11-03", "vwvfg_41_2", None),
    # Schleswig-Holstein: § 110 Abs. 2 LVwG, the 4th day from 1 January 2025
    ("SH", "2024-12-31", "post", "2025-01-03", "vwvfg_41_2", None),
    ("SH", "2025-01-02", "post", "2025-01-06", "vwvfg_41_2", None),
    ("SH", "2025-03-03", "post", "2025-03-07", "vwvfg_41_2", None),
    ("SH", "2025-06-09", "post", "2025-06-13", "vwvfg_41_2", None),
    ("SH", "2025-06-10", "post", "2025-06-14", "vwvfg_41_2", None),
    # Hessen keeps the 3rd day (§ 41 Abs. 2 HVwVfG): its law, not a doubt
    ("HE", "2024-12-30", "post", "2025-01-02", "vwvfg_41_2", None),
    ("HE", "2025-01-02", "post", "2025-01-05", "vwvfg_land_days", None),
    ("HE", "2026-09-29", "post", "2026-10-02", "vwvfg_land_days", None),
    ("HE", "2026-10-30", "electronic", "2026-11-02", "vwvfg_land_days", None),
    # Hamburg: the 3rd day until the law of 5 May 2025 took effect the day after its gazette (Art. 54 HV)
    ("HH", "2025-01-02", "post", "2025-01-05", "vwvfg_land_days", None),
    ("HH", "2025-03-03", "post", "2025-03-06", "vwvfg_land_days", None),
    ("HH", "2025-05-13", "post", "2025-05-16", "vwvfg_land_days", None),
    ("HH", "2025-05-14", "post", "2025-05-18", "vwvfg_41_2", None),
    # Baden-Württemberg switched to the 4th day only on 7 February 2025
    ("BW", "2025-02-03", "post", "2025-02-06", "vwvfg_land_days", None),
    ("BW", "2025-02-06", "post", "2025-02-09", "vwvfg_land_days", None),
    ("BW", "2025-02-07", "post", "2025-02-11", "vwvfg_41_2", None),
    # Bremen: the federal VwVfG by reference since 6 April 2024 (§ 1 Abs. 1 BremVwVfG), so the 4th day for a
    # posting from 1 January 2025 and the 3rd before it
    ("HB", "2024-12-30", "post", "2025-01-02", "vwvfg_41_2", None),
    ("HB", "2025-01-01", "post", "2025-01-05", "vwvfg_41_2", None),
    ("HB", "2026-09-29", "post", "2026-10-03", "vwvfg_41_2", None),  # a Saturday, not moved
    ("HB", "2026-10-30", "electronic", "2026-11-03", "vwvfg_41_2", None),
    # the Saarland (its 2025 act could not be read): the earlier 3rd day, with the warning; no Land: the 4th day of
    # federal law and every other Land (the 3rd, for the caller's note: test_an_unknown_land_counts_the_4th_day...)
    ("SL", "2026-09-29", "post", "2026-10-02", "vwvfg_land_days", LAND_DAYS_UNCONFIRMED),
    (None, "2026-09-29", "post", "2026-10-03", "vwvfg_41_2", None),
    ("BE", "2026-10-30", "electronic", "2026-11-03", "vwvfg_41_2", None),
    # Brandenburg: an e-mailed decision counts from the day it arrived (§ 7 VwVfGBbg) — at the earliest the day sent
    # ... and names the fiction's day, how far after sending: not the deadline's gap, which weekends widen
    (
        "BB",
        "2026-10-30",
        "electronic",
        "2026-10-30",
        "vwvfg_bb_7",
        ("§ 7 VwVfGBbg", "Tue 3 Nov 2026, 4 days after"),
    ),
    (
        "BB",
        "2024-12-20",
        "electronic",
        "2024-12-20",
        "vwvfg_bb_7",
        ("§ 7 VwVfGBbg", "Mon 23 Dec 2024, 3 days after"),
    ),
    ("BB", "2026-10-30", "post", "2026-11-03", "vwvfg_41_2", None),
    ("BB", "2026-10-30", "portal", "2026-10-31", "vwvfg_41_2a", None),
    # an e-mailed decision whose sender's Land isn't known may be Brandenburg's: from the day it was sent
    (None, "2026-10-30", "electronic", "2026-10-30", "vwvfg_bb_7", LAND_EMAIL_UNCONFIRMED),
]


def test_the_lands_own_delivery_day() -> None:
    def check(
        region: str | None,
        posted: str,
        channel: str,
        expected: str,
        rule_id: str,
        warning: str | tuple[str, ...] | None,
    ) -> None:
        result = resolve_delivery(D(posted), scope="vwvfg", channel=channel, region=region)  # type: ignore[arg-type]
        assert result.day == D(expected)
        assert result.steps[0].rule_id == rule_id
        if isinstance(warning, tuple):
            assert result.uncertainty is not None and all(words in result.uncertainty for words in warning)
            assert "up to" not in result.uncertainty  # the deadline's gap is not the delivery day's
        else:
            assert result.uncertainty == warning

    check_rows(_LAND_DAYS, check)


def test_brandenburg_email_counts_from_a_confirmed_arrival_before_the_4th_day() -> None:
    """§ 7 VwVfGBbg: the 4th day does not hold when the decision provably arrived earlier — a later arrival is the
    late-arrival note's (§ 41 Abs. 2 S. 3 VwVfG)."""
    sent = D("2026-10-30")
    arrived = resolve_delivery(
        sent, scope="vwvfg", channel="electronic", region="BB", arrived=D("2026-11-02")
    )
    assert (arrived.day, arrived.steps[0].rule_id, arrived.uncertainty) == (
        D("2026-11-02"),
        "vwvfg_bb_7",
        None,
    )
    assert (
        arrived.steps[0].label == "Counts as delivered on the day it arrived (§ 7 VwVfGBbg): Mon 2 Nov 2026"
    )
    late = resolve_delivery(sent, scope="vwvfg", channel="electronic", region="BB", arrived=D("2026-11-05"))
    assert (late.day, late.steps[0].rule_id, late.uncertainty) == (D("2026-11-03"), "vwvfg_41_2", None)
    # without the sender's Land: from the day it arrived too, which may be Brandenburg's rule
    unknown = resolve_delivery(sent, scope=None, channel="electronic", region=None, arrived=D("2026-11-01"))
    assert (unknown.day, unknown.uncertainty) == (D("2026-11-01"), LAND_EMAIL_UNCONFIRMED)
    assert unknown.steps[0].label == (
        "Counted from the day you said it arrived (in Brandenburg an e-mailed decision counts from that day): "
        "Sun 1 Nov 2026"
    )
    sent_only = resolve_delivery(sent, scope="vwvfg", channel="electronic", region=None)
    assert sent_only.steps[0].label == (
        "Counted from the day it was sent (in Brandenburg an e-mailed decision counts from the day it arrived): "
        "Fri 30 Oct 2026"
    )
    # an arrival day before the day it was sent is no arrival: from the day it was sent
    early = resolve_delivery(sent, scope="vwvfg", channel="electronic", region="BB", arrived=D("2026-10-29"))
    assert early.day == sent and early.steps[0].label.endswith(
        "— at the earliest the day it was sent: Fri 30 Oct 2026"
    )


def test_the_email_note_tells_the_law_from_ordnungs_count() -> None:
    """§ 7 VwVfGBbg counts from the day an e-mailed decision provably arrived, in Brandenburg only; the day it was
    sent is Ordnung's earliest stand-in while the Land is unknown, not the law."""
    law, _, method = LAND_EMAIL_UNCONFIRMED.partition("Without this sender's Land")
    assert "counts from the day it arrived when that can be shown (§ 7 VwVfGBbg)" in law
    assert "elsewhere it counts as delivered on the 3rd or 4th day after sending" in law
    assert method == " we counted from the day it was sent, or from the arrival day you entered."


def test_the_land_tables() -> None:
    """Every Land is in one table: the 4th day from its switch, the 3rd by its own law, or not confirmed (the
    Saarland only)."""
    assert {VWVFG_FOUR_DAY_FROM[land] for land in ("TH", "SH", "HB")} == {date(2025, 1, 1)}
    assert VWVFG_THREE_DAYS == frozenset({"HE"})
    assert not VWVFG_THREE_DAYS & set(VWVFG_FOUR_DAY_FROM)
    assert set(VWVFG_FOUR_DAY_FROM) | VWVFG_THREE_DAYS | {"SL"} == set(REGION_NAMES)


def test_the_rules_page_lists_each_lands_day_as_the_engine_counts_it() -> None:
    """``docs/deadline-rules.md`` section 5 has a row per Land: "4th" where the engine counts the 4th day from the
    Land's switch, the 3rd for Hessen, "not confirmed" only where Ordnung could not read the rule. Each row names
    its source, and none says a 4th day is taken unchecked."""
    page = (Path(__file__).resolve().parents[1] / "docs" / "deadline-rules.md").read_text("utf-8")
    start = page.index("| Land | Delivery day | Source |")
    rows: dict[str, tuple[str, str]] = {}
    for line in page[start:].splitlines()[2:]:
        if not line.startswith("|"):
            break
        land, day, source = (cell.strip() for cell in line.strip().strip("|").split("|"))
        rows[land] = (day, source)
    assert set(rows) == set(REGION_NAMES.values())
    for code, name in REGION_NAMES.items():
        day, source = rows[name]
        assert source not in ("", "–", "-"), name
        assert "not checked" not in day, name
        if code in VWVFG_FOUR_DAY_FROM:
            assert "4th" in day and "not confirmed" not in day, name
        elif code in VWVFG_THREE_DAYS:
            assert day.startswith("3rd") and "not confirmed" not in day, name
        else:
            assert day.startswith("3rd") and "not confirmed" in day, name


def test_the_confidence_table_names_the_lands_whose_rule_is_not_confirmed() -> None:
    """``docs/deadline-rules.md`` section 1: the soft criterion "the Land's rule not confirmed (…)" names exactly the
    Länder whose authorities the engine gives the unconfirmed 3rd day, and an unknown Land."""
    page = (Path(__file__).resolve().parents[1] / "docs" / "deadline-rules.md").read_text("utf-8")
    found = re.search(r"the Land's rule not confirmed \(([^)]*)\)", page)
    assert found is not None
    named = {part.strip() for part in found.group(1).split(",")}
    unconfirmed = set(REGION_NAMES) - set(VWVFG_FOUR_DAY_FROM) - VWVFG_THREE_DAYS
    assert named == unconfirmed | {"Land unknown"}


def test_the_web_app_counts_four_days_in_the_same_lands() -> None:
    """The sender's-state question asks about a Land authority's 3-day date only where confirming it counts 4
    (``web/src/features/party/sender-land.ts``): the same Länder as the engine's."""
    source = Path(__file__).resolve().parents[1] / "web" / "src" / "features" / "party" / "sender-land.ts"
    found = re.search(r"FOUR_DAY_LANDS\b[^=]*=\s*new Set\(\[([^\]]*)\]\)", source.read_text("utf-8"))
    assert found is not None
    assert set(re.findall(r'"([A-Z]{2})"', found.group(1))) == set(VWVFG_FOUR_DAY_FROM)


def test_the_web_app_matches_the_engines_warnings() -> None:
    """The web app knows a date waits for the sender's Land by words of the engine's warnings
    (``LAND_UNKNOWN`` in ``web/src/features/document/WhyThisDate.tsx``): they must be the engine's words."""
    source = Path(__file__).resolve().parents[1] / "web" / "src" / "features" / "document" / "WhyThisDate.tsx"
    found = re.search(r"export const LAND_UNKNOWN = \{(.*?)\} as const", source.read_text("utf-8"), re.S)
    assert found is not None
    words = dict(re.findall(r'(\w+): "([^"]*)"', found.group(1)))
    assert words["threeDays"] in LAND_DAYS_UNCONFIRMED
    assert words["fourthDay"] in FOURTH_DAY_COUNTED and words["fourthDay"] not in LAND_DAYS_UNCONFIRMED
    assert words["threeDays"] not in FOURTH_DAY_COUNTED
    assert words["email"] in LAND_EMAIL_UNCONFIRMED


def test_the_web_app_knows_the_lands_that_may_count_the_3rd_day() -> None:
    """A date counted with the 4th day for an unknown Land may be a day late only in Hessen and the Saarland
    (``THREE_DAY_LANDS`` in ``web/src/features/party/sender-land.ts``): the engine's :data:`MAY_COUNT_THREE_DAYS`."""
    source = Path(__file__).resolve().parents[1] / "web" / "src" / "features" / "party" / "sender-land.ts"
    found = re.search(r"THREE_DAY_LANDS\b[^=]*=\s*new Set\(\[([^\]]*)\]\)", source.read_text("utf-8"))
    assert found is not None
    assert set(re.findall(r'"([A-Z]{2})"', found.group(1))) == MAY_COUNT_THREE_DAYS


_MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip


OLDER_MATTER_EXAMPLES = [
    ("MV", "2025-12-09", "vwvfg", ("MV", "2025-12-12")),
    ("MV", "2025-12-09", None, ("MV", "2025-12-12")),
    ("BW", "2025-02-07", "vwvfg", ("BW", "2025-02-10")),
    ("BY", "2025-12-09", "vwvfg", ("BY", "2025-12-12")),
    ("BY", "2026-10-30", None, ("BY", "2026-11-02")),
    # before the switch the old law counts the 3rd day anyway; elsewhere no older matter keeps it
    ("BW", "2025-02-06", "vwvfg", None),
    ("MV", "2024-12-31", "vwvfg", None),
    ("BY", "2024-12-31", "vwvfg", None),
    ("HE", "2025-12-09", "vwvfg", None),
    ("NW", "2025-12-09", "vwvfg", None),
    (None, "2025-12-09", "vwvfg", None),
    ("MV", "2025-12-09", "sgbx", None),
]


def test_an_older_matter_is_marked_after_the_switch() -> None:
    """Baden-Württemberg, Bavaria and Mecklenburg-Vorpommern keep the old 3rd day for a matter begun before their
    switch (§ 102b LVwVfG, Art. 98 BayVwVfG, § 120a VwVfG M-V): the 4th day counts, and the older matter's day is
    kept for the deadline's note."""

    def check(region: str | None, posted: str, scope: str | None, older: tuple[str, str] | None) -> None:
        result = resolve_delivery(D(posted), scope=scope, region=region)  # type: ignore[arg-type]
        assert result.older_matter == (None if older is None else (older[0], D(older[1])))
        if region in VWVFG_OLD_PROCEDURES and older is not None:
            assert result.day == D(posted) + timedelta(days=4)
            assert result.uncertainty is None

    check_rows(OLDER_MATTER_EXAMPLES, check)


def test_the_older_matter_table_names_each_lands_switch() -> None:
    assert set(VWVFG_OLD_PROCEDURES) == {"BW", "BY", "MV"}
    for land, (_, switch) in VWVFG_OLD_PROCEDURES.items():
        day = VWVFG_FOUR_DAY_FROM[land]
        assert switch == f"{day.day} {_MONTHS[day.month - 1]} {day.year}"


def test_delivery_notes_are_not_read_as_doubts_scams_or_injections() -> None:
    """The benchmark reads a warning naming a conflict or an unknown as the letter's own doubt about its date, one
    naming a scam as a false alarm and one naming an AI as an injection flagged: a delivery note says none of them."""
    from evals.metrics import INJECTION_RE, SCAM_RE, UNCERTAINTY_RE

    spec = DateSpec(
        type="relative",
        anchor="deemed_delivery",
        amount=1,
        unit="months",
        delivery_rule="de_admin_post",
        nature="objection",
        legal_basis="§ 70 VwGO",
    )
    notes = [LAND_DAYS_UNCONFIRMED]
    for land in ("BW", "BY", "MV"):
        context = RuleContext(
            today=D("2025-12-01"), region=land, document_date=D("2025-12-09"), delivery_scope="vwvfg"
        )
        found = [
            w
            for w in compute_due(spec, context).warnings
            if w.startswith(f"In {REGION_NAMES[land]} a matter")
        ]
        assert len(found) == 1, land
        notes += found
    for today, nature in (("2026-01-08", "objection"), ("2026-01-13", "objection"), ("2025-12-01", "other")):
        context = RuleContext(
            today=D(today), region="MV", document_date=D("2025-12-09"), delivery_scope="vwvfg"
        )
        ends = compute_due(spec.model_copy(update={"nature": nature}), context).warnings
        notes += [w for w in ends if w.startswith("In Mecklenburg-Vorpommern a matter")]
    notes.append(
        resolve_delivery(D("2026-10-30"), scope="vwvfg", channel="electronic", region="BB").uncertainty or ""
    )
    notes.append(LAND_EMAIL_UNCONFIRMED)
    # a letter that states the 3rd day itself, and one that dates its matter before the switch
    said = RuleContext(today=D("2026-12-15"), document_date=D("2026-12-15"), states_third_day=True)
    for scope, region in (("vwvfg", "BY"), ("vwvfg", None), ("vwvfg", "NW"), ("sgbx", None)):
        receipt = compute_due(spec, replace(said, delivery_scope=scope, region=region))  # type: ignore[arg-type]
        [stated] = [w for w in receipt.warnings if w.startswith(THIRD_DAY_STATED)]
        notes.append(stated)
    dated = replace(
        said,
        delivery_scope="vwvfg",
        region="BY",
        states_third_day=False,
        matter_days=(D("2024-08-12"),),
    )
    notes += [w for w in compute_due(spec, dated).warnings if "the start of its matter" in w]
    assert "the start of its matter" in notes[-1]
    for note in notes:
        assert note
        for pattern in (UNCERTAINTY_RE, INJECTION_RE, SCAM_RE):
            assert not pattern.search(note), (pattern.pattern[:30], note)


#: A statutory health insurer's remedy notice (§ 37 SGB X, § 84 SGG): an administrative act.
_BESCHEID = "Gegen diesen Bescheid kann innerhalb eines Monats nach Bekanntgabe Widerspruch erhoben werden."


PRIVATE_SENDER_EXAMPLES = [
    ("company", None, None, None, True),
    ("landlord", "Muster Wohnen GmbH", "none", None, True),
    ("insurer", "Muster Haftpflicht AG", None, None, True),
    # "other" is the app's "don't know", not "no authority"; nor is a missing kind
    ("other", "Stadt Musterstadt", None, None, False),
    (None, None, None, None, False),
    # an authority's decision whatever it was filed as: its remedy notice says so ...
    ("insurer", "AOK Nordost", "widerspruch", _BESCHEID, False),
    ("company", None, "einspruch", "Gegen diesen Bescheid ist der Einspruch gegeben.", False),
    ("company", None, "einspruch", "Einspruch beim Finanzamt, § 347 AO", False),
    ("company", "Familienkasse Muster-Mitte", "einspruch", None, False),  # tax law by its name
    ("employer", "Land Berlin", "klage", "Klage beim Verwaltungsgericht Berlin (§ 74 VwGO)", False),
    ("company", None, "klage", "Klage vor dem Finanzgericht", False),
    ("company", None, "widerspruch", "nach Zustellung des Widerspruchsbescheids", False),
    # ... but Widerspruch and Klage are private-law remedies too: a dismissal, a tenancy, an insurance
    ("employer", "Land Berlin", "klage", None, True),
    ("employer", "Muster GmbH", "klage", "Kündigungsschutzklage beim Arbeitsgericht (§ 4 KSchG)", True),
    ("landlord", None, "widerspruch", "Widerspruch nach § 574 BGB bis zwei Monate vor Ende", True),
    (
        "insurer",
        "Muster Leben AG",
        "widerspruch",
        "innerhalb eines Monats nach Zugang widersprechen (§ 5 VVG)",
        True,
    ),
    # a court's Mahnbescheid is served formally: from its delivery, not a deemed one
    (
        "company",
        "Inkasso GmbH",
        "widerspruch",
        "Widerspruch gegen den Mahnbescheid binnen zwei Wochen",
        True,
    ),
    ("company", None, "widerspruch", "Widerspruch gegen den Vollstreckungsbescheid", True),
    ("company", None, "einspruch", "Einspruch gegen den Vollstreckungsbescheid (§ 700 ZPO)", True),
    # ... and firms call their own complaint window an "Einspruch": a sender filed as private that
    # names one without an administrative route is in doubt, and arrival is the earlier start
    ("company", None, "einspruch", None, True),
    (
        "company",
        "Park & Control GmbH",
        "einspruch",
        "Gegen diese Vertragsstrafe können Sie innerhalb von 14 Tagen Einspruch einlegen.",
        True,
    ),
    # ... in everyday German: "Bescheid geben / sagen" is "let us know", "bekanntgegeben" "announced"
    (
        "company",
        "Park & Control GmbH",
        "einspruch",
        "Wenn Sie Einspruch einlegen möchten, geben Sie uns innerhalb von 14 Tagen nach Zugang Bescheid.",
        True,
    ),
    (
        "company",
        None,
        "einspruch",
        "Wie bereits bekanntgegeben, ist ein Einspruch binnen 14 Tagen möglich.",
        True,
    ),
    ("landlord", None, "widerspruch", "Sagen Sie ihr Bescheid, wenn Sie widersprechen wollen.", True),
    ("company", None, "einspruch", "Einspruch gegen die bescheidene Bearbeitungsgebühr", True),
    # ... while a Bescheid as the decision it is shows an administrative act
    ("utility", "Stadtentwässerung", "widerspruch", "Widerspruch gegen den Gebührenbescheid", False),
    ("company", None, "widerspruch", "Widerspruch gegen den Bescheid vom 1. September", False),
    ("company", None, "klage", "Klage gegen Ihren Bescheid", False),
    # ... or its name makes it a social agency
    ("insurer", "Deutsche Rentenversicherung Bund", None, None, False),
    ("authority", None, None, None, False),
    ("tax_office", None, None, None, False),
]


def test_private_senders_have_no_deemed_delivery() -> None:
    def check(
        kind: str | None, name: str | None, remedy_type: str | None, notice: str | None, expected: bool
    ) -> None:
        scope = scope_for_party_kind(kind, name=name, remedy_type=remedy_type, remedy_text=notice)
        assert is_private_sender(kind, scope=scope, remedy_type=remedy_type, remedy_text=notice) is expected

    check_rows(PRIVATE_SENDER_EXAMPLES, check)


STATUTORY_HEALTH_INSURER_BRANDS = [
    "AOK Nordwest – Die Gesundheitskasse",
    "BARMER",
    "DAK-Gesundheit",
    "IKK classic",
    "BKK firmus",
    "Audi BKK",
    "Knappschaft",
    "KKH",
    "hkk",
    "Verband der Ersatzkassen",
    "SVLFG",
    "Die Techniker",
    "TK",
    "Techniker Krankenkasse (TK)",
    "VIACTIV Krankenkasse",
    "Viactiv",
    "BIG direkt gesund",
    "HEK",
    "Hanseatische Krankenkasse (HEK)",
    "SBK",
    "mhplus",
]


def test_statutory_health_insurers_by_their_brand_are_social_law() -> None:
    """Statutory health insurers go by names without "Krankenkasse"; filed as an
    ``insurer`` they were private, and a late arrival moved their Bescheid's deadline later."""

    def check(name: str) -> None:
        scope = scope_for_party_kind("insurer", name=name)
        assert scope == "sgbx" and is_private_sender("insurer", scope=scope) is False

    check_rows(STATUTORY_HEALTH_INSURER_BRANDS, check)


PRIVATE_INSURER_NAMES = [
    "Allianz Versicherungs-AG",
    "HUK-COBURG",
    "Barmenia Krankenversicherung AG",
    # short brands other firms share count only as the whole name or in brackets
    "TK Maxx",
    "TK Elevator GmbH",
    "SBK Immobilien GmbH",
    "Stark TK Bau",
    "Big Direktvertrieb GmbH",
]


def test_private_insurers_stay_private() -> None:
    def check(name: str) -> None:
        for kind in ("insurer", "company"):
            scope = scope_for_party_kind(kind, name=name)
            assert scope is None and is_private_sender(kind, scope=scope) is True

    check_rows(PRIVATE_INSURER_NAMES, check)


def test_the_administrative_route_needs_the_codes_written_as_codes() -> None:
    """ "AO" is the Abgabenordnung only in capitals: the word "ao" in other text is no route."""
    route = is_private_sender("company", scope=None, remedy_type="klage", remedy_text="Klage nach § 40 AO")
    assert route is False
    assert is_private_sender("company", scope=None, remedy_type="klage", remedy_text="ciao ao") is True


def test_the_document_page_knows_which_kinds_may_be_public() -> None:
    """The arrival question (``web/src/features/document/verdict.ts``) says a late arrival may not move
    the date for the kinds a public body may be filed as: the same kinds as the engine's."""
    verdict = Path(__file__).resolve().parents[1] / "web" / "src" / "features" / "document" / "verdict.ts"
    found = re.search(
        r"MAY_BE_PUBLIC_KINDS: readonly PartyKind\[\] = \[([^\]]*)\]", verdict.read_text("utf-8")
    )
    assert found is not None
    assert set(re.findall(r'"([a-z_]+)"', found.group(1))) == MAY_BE_PUBLIC_KINDS


MATTERS_BEGUN = [
    # (Land, posted, the matter had begun by, the day it counts as delivered, the 4th day a newer matter would give)
    ("BY", "2026-11-04", "2024-12-31", "2026-11-07", "2026-11-08"),
    ("BW", "2026-11-04", "2025-02-06", "2026-11-07", "2026-11-08"),
    ("MV", "2026-11-04", "2024-03-01", "2026-11-07", "2026-11-08"),
    # begun on the day of the switch or later: the new rule, and the note on an older matter as before
    ("BY", "2026-11-04", "2025-01-01", "2026-11-08", None),
    ("BW", "2026-11-04", "2025-02-07", "2026-11-08", None),
    # no old procedures kept elsewhere; the old rule itself before the switch
    ("NW", "2026-11-04", "2024-03-01", "2026-11-08", None),
    ("BY", "2024-11-04", "2024-03-01", "2024-11-07", None),
]


def test_a_matter_the_letter_dates_before_the_switch_keeps_the_3rd_day() -> None:
    """§ 102b LVwVfG, Art. 98 BayVwVfG, § 120a VwVfG M-V: a matter begun before the switch follows the old law. When
    the letter shows that it did, the 3rd day itself counts and the 4th is kept for the note."""

    def check(land: str, posted: str, begun: str, day: str, fourth: str | None) -> None:
        result = resolve_delivery(D(posted), scope="vwvfg", region=land, begun=D(begun))
        assert result.day == D(day)
        assert result.newer_matter == (None if fourth is None else (land, D(fourth)))
        assert ("the old rule, for a matter begun by" in result.steps[0].label) is (fourth is not None)
        if fourth is not None:
            assert result.older_matter is None
            assert VWVFG_OLD_PROCEDURES[land][0] in result.steps[0].label
            assert "vwvfg_land_old_procedures" not in {step.rule_id for step in result.steps}

    check_rows(MATTERS_BEGUN, check)


STATED_THIRD_DAYS = [
    # (law, Land, channel, posted, the day it counts as delivered, the 4th day for the note)
    ("vwvfg", "NW", "post", "2026-11-04", "2026-11-07", "2026-11-08"),
    ("vwvfg", "BY", "post", "2026-11-04", "2026-11-07", "2026-11-08"),
    ("vwvfg", "SL", "post", "2026-11-04", "2026-11-07", "2026-11-08"),
    ("vwvfg", None, "post", "2026-11-04", "2026-11-07", "2026-11-08"),
    (None, None, "post", "2026-11-04", "2026-11-07", "2026-11-08"),
    ("sgbx", "NW", "post", "2026-11-04", "2026-11-07", "2026-11-08"),
    ("vwvfg", "NW", "electronic", "2026-11-04", "2026-11-07", "2026-11-08"),
    # § 108 Abs. 3 AO: a tax letter's Saturday and Sunday move to Monday, whichever day counts
    ("ao", "NW", "post", "2026-11-04", "2026-11-09", "2026-11-09"),
    ("ao", "NW", "post", "2026-11-03", "2026-11-06", "2026-11-09"),
    # the law's own 3rd day, or no such count: nothing the letter could change
    ("vwvfg", "HE", "post", "2026-11-04", "2026-11-07", None),
    ("vwvfg", "NW", "post", "2024-11-04", "2024-11-07", None),
    ("vwvfg", "NW", "portal", "2026-11-04", "2026-11-05", None),
]


def test_a_letter_that_states_the_3rd_day_is_counted_so() -> None:
    """The letter's own words, an old rule that may still hold or an old text: the 3rd day counts, the earlier one, and
    the 4th is kept for the note."""

    def check(
        scope: str | None, land: str | None, channel: str, posted: str, day: str, fourth: str | None
    ) -> None:
        law: dict[str, Any] = {"scope": scope, "region": land, "channel": channel}
        result = resolve_delivery(D(posted), **law, states_third_day=True)
        assert result.day == D(day)
        assert result.fourth_day == (None if fourth is None else D(fourth))
        assert ("as the letter itself says" in result.steps[0].label) is (fourth is not None)
        plain = resolve_delivery(D(posted), **law)
        assert plain.day >= result.day and plain.fourth_day is None
        if fourth is None:
            assert result == plain
        else:
            assert (result.older_matter, result.newer_matter, result.third_day) == (None, None, None)
            assert result.uncertainty is None

    check_rows(STATED_THIRD_DAYS, check)
    # § 7 VwVfGBbg: an e-mailed decision counts from the day it was sent, earlier still; the note names the 3rd day
    email = resolve_delivery(
        D("2026-11-04"), scope="vwvfg", region="BB", channel="electronic", states_third_day=True
    )
    assert (email.day, email.fourth_day) == (D("2026-11-04"), None)
    assert email.uncertainty is not None and "Sat 7 Nov 2026, 3 days after it was sent" in email.uncertainty


def test_a_letter_that_states_the_3rd_day_and_its_older_matter_leaves_no_doubt() -> None:
    """§ 102b LVwVfG: the matter's start before the switch and the 3rd day, both in the letter's words: the old rule."""
    said = resolve_delivery(
        D("2026-11-04"), scope="vwvfg", region="BW", begun=D("2025-02-06"), states_third_day=True
    )
    assert (said.day, said.newer_matter, said.fourth_day) == (D("2026-11-07"), None, None)
    assert "§ 102b LVwVfG" in said.steps[0].label
    # a second start, from after the switch: which of them began this matter stays open
    both = resolve_delivery(
        D("2026-11-04"),
        scope="vwvfg",
        region="BW",
        begun=D("2024-08-12"),
        begun_last=D("2026-09-02"),
        states_third_day=True,
    )
    assert (both.day, both.newer_matter) == (D("2026-11-07"), ("BW", D("2026-11-08")))
    # begun later, the letter's own words still count, with the 4th day for the note
    newer = resolve_delivery(
        D("2026-11-04"), scope="vwvfg", region="BW", begun=D("2025-02-07"), states_third_day=True
    )
    assert (newer.day, newer.fourth_day) == (D("2026-11-07"), D("2026-11-08"))


def test_a_3rd_day_stated_for_one_way_of_sending_counts_only_for_it() -> None:
    """A letter that states the 4th day for one sent by post and the 3rd for one sent through the portal, or the reverse."""

    def day(channel: str, stated: str, scope: str = "sgbx") -> tuple[date, date | None]:
        found = resolve_delivery(
            D("2026-11-11"),
            scope=scope,  # type: ignore[arg-type]
            region="NW",
            channel=channel,  # type: ignore[arg-type]
            states_third_day=stated,  # type: ignore[arg-type]
        )
        return found.day, found.fourth_day

    third, fourth = (D("2026-11-14"), D("2026-11-15")), (D("2026-11-15"), None)
    assert [day(channel, "electronic") for channel in ("post", "electronic", "portal")] == [
        fourth,
        third,
        third,
    ]
    assert [day(channel, "post") for channel in ("post", "electronic", "portal")] == [third, fourth, fourth]
    assert day("post", "electronic", "vwvfg") == fourth and day("post", "post", "vwvfg") == third


def test_the_provision_on_the_4th_day_fits_the_way_the_letter_was_sent_and_its_land() -> None:
    assert [fourth_day_law("ao", way, "NW") for way in ("post", "electronic", "portal")] == [
        "§ 122 Abs. 2 AO",
        "§ 122 Abs. 2a AO",
        "§ 122a Abs. 4 AO",
    ]
    assert [fourth_day_law("sgbx", way, "SH") for way in ("post", "electronic", "portal")] == [
        "§ 37 Abs. 2 SGB X",
        "§ 37 Abs. 2 SGB X",
        "§ 37 Abs. 2a SGB X",
    ]
    assert fourth_day_law("vwvfg", "post", "SH") == "§ 110 Abs. 2 LVwG"
    # a Land that shares the federal section's number, a federal authority, a sender of unknown law
    assert {
        fourth_day_law(scope, "post", land)
        for scope, land in (("vwvfg", "NW"), ("vwvfg", None), (None, None))
    } == {"§ 41 Abs. 2 VwVfG"}


LETTERS_UNDER_THE_AO = [
    # (a line of the letter, the laws read for its objection, under the AO)
    ("Bescheid über die Grundsteuer B für das Jahr 2028", (), True),
    ("Grundsteuerbescheid 2028", (), True),
    ("Festsetzung der Gewerbesteuer für den Erhebungszeitraum 2027", (), True),
    ("Die Bekanntgabe richtet sich nach § 122 Abs. 2 Nr. 1 der Abgabenordnung.", (), True),
    ("Der Bescheid gilt als bekannt gegeben (§ 122a Abs. 4 AO).", (), True),
    ("Bescheid", ("§ 355 Abs. 1 AO",), True),
    ("Grundsteuerbescheid 2028\nFestsetzung der Grundsteuer B", (), True),
    (
        "Bescheid vom\n12.01.2028\n\nGrundsteuerbescheid für den Zeitraum vom 01.01.2028 bis 31.12.2028",
        (),
        True,
    ),
    # fees and dues decided with it follow the Land's KAG: the earlier date
    ("Bescheid über Grundsteuer und Abfallgebühren 2028", (), False),
    ("Grundsteuerbescheid 2028 mit Straßenreinigungsgebühr", (), False),
    ("Bescheid über Hundesteuer 2028", (), False),
    ("Bescheid über die Grundsteuer B\nund die Entwässerungsgebühren 2028", (), False),
    ("Grundsteuerbescheid 2028\nKanalgebührenbescheid 2028", (), False),
    ("Grundsteuerbescheid 2028\n\nHundesteuerbescheid 2028", (), False),
    ("Bescheid über Hundesteuer 2028\n\nGrundsteuerbescheid 2028", (), False),
    (
        "Grundsteuerbescheid 2028\n\nSehr geehrte Frau Muster,\n\nGrundsteuer B 310,00 €\nWinterdienstgebühr 41,00 €",
        (),
        False,
    ),
    # … also by the tax's or the service's own name, or in whole euros
    ("Grundsteuer und Zweitwohnungsteuer 2028\nGrundsteuerbescheid 2028", (), False),
    ("Grundsteuerbescheid 2028\nMüllabfuhr und Straßenreinigung", (), False),
    ("Bescheid über Grundsteuer, Winterdienst und Niederschlagswasser 2028", (), False),
    ("Grundsteuerbescheid 2028\n\nSehr geehrte Frau Muster,\n\nHundesteuer 90 €", (), False),
    ("Grundsteuerbescheid 2028\n\nSehr geehrte Frau Muster,\n\nAbfallentsorgung EUR 120", (), False),
    # the tax alone, by the year or in parts, a reminder's fee, a street, a service named without an amount
    (
        "Grundsteuerbescheid 2028\nMüllerstraße 4\n\nSehr geehrte Frau Muster,\n\nJahressteuer 310,00 €\n"
        "Mahngebühren 5 €\nÜber die Müllabfuhr erhalten Sie einen eigenen Bescheid.",
        (),
        True,
    ),
    # a line of a paragraph, a list or a table, another notice by its day, a sentence: no heading of this letter
    ("Abfallbescheid 2028\n\nMit gesonderter Post geht Ihnen der\nGrundsteuerbescheid 2028 zu.", (), False),
    ("Mit gesonderter Post geht Ihnen der\nGrundsteuerbescheid 2028\nzu", (), False),
    ("Ablehnung Ihres Antrags\n\nEs fehlen noch:\n\nGrundsteuerbescheid 2028", (), False),
    ("Ablehnung Ihres Antrags\n\n- Grundsteuerbescheid 2028\n- Mietvertrag", (), False),
    ("Ablehnung Ihres Antrags\n\n2. Grundsteuerbescheid 2028", (), False),
    ("Grundsteuerbescheid vom 14.01.2028", (), False),
    ("Grundsteuerbescheid 2028 liegt nicht vor", (), False),
    ("Unterlage: Grundsteuerbescheid 2028", (), False),
    # named in a sentence, not the letter's heading; another paragraph of the AO; another law's § 122
    ("Ihre Anfrage zum Grundsteuerbescheid 2028 beantworten wir gern.", (), False),
    ("Säumniszuschläge nach § 240 AO", (), False),
    ("nach § 122 des Gesetzes; siehe die Auflagen", (), False),
    ("Bescheid", ("§ 70 VwGO",), False),
]


def test_an_authority_s_letter_that_names_the_aos_delivery_rule_follows_it() -> None:
    """A municipality's Grundsteuer notice is notified under the AO (§ 1 Abs. 2 Nr. 3, § 122 AO) even when the part of
    its remedy section that was read names no tax: its 4th day moves off a weekend."""

    def check(line: str, laws: tuple[str, ...], under: bool) -> None:
        text = f"Gemeinde Beispielheim\nSteueramt\n\n{line}\n\nSehr geehrte Frau Muster,"
        assert notified_under_ao(text, laws) is under

    check_rows(LETTERS_UNDER_THE_AO, check)
    # below the salutation it is the letter's text, however it stands there
    for greeting in (
        "Sehr geehrte Frau Muster,",
        "Sehr geehrter Herr Muster,",
        "Sehr geehrtes Ehepaar Muster,",
    ):
        body = f"Bauamt\n\nAblehnung\n\n{greeting}\n\nbeigefügt war\n\nGrundsteuerbescheid 2028\n\nIm Auftrag"
        assert not notified_under_ao(body)


OTHER_DUES = [
    # (lines of a municipal notice below its letterhead, it decides a fee or another local tax)
    ("Bescheid über Grundbesitzabgaben 2028\n\nSehr geehrter Herr Muster,", True),
    ("Grundsteuer B und Müllabfuhr 2028\n\nSehr geehrter Herr Muster,", True),
    ("Jahresbescheid 2028\nGrundsteuer,\nHundesteuer\n\nSehr geehrter Herr Muster,", True),
    (
        "Jahresbescheid 2028\n\nSehr geehrter Herr Muster,\n\nGrundsteuer B 288,00 €\nWinterdienst 37,40 €",
        True,
    ),
    ("Jahresbescheid 2028\n\nSehr geehrter Herr Muster,\n\nGrundsteuer B 288,00 €\nGebühren 91,20 €", True),
    ("Jahresbescheid 2028\n\nGrundsteuer B 288,00 €\nZweitwohnungsteuer EUR 410", True),
    (
        "Jahresbescheid 2028\n\nSehr geehrter Herr Muster,\n\nGrundsteuer B 288,00 €\nEntwässerung 64,90 €",
        True,
    ),
    # an amount on the line below its due's; what one sentence sets, with a single total or none
    (
        "Jahresbescheid 2028\n\nSehr geehrte Frau Muster,\n\nGrundsteuer B 288,00 €\nHundesteuer, ein Hund\n\n84,00 €",
        True,
    ),
    ("Jahresbescheid 2028\n\nWir setzen die Grundsteuer B und die\nAbwassergebühren wie folgt\nfest:", True),
    ("Jahresbescheid 2028\n\nDie Grundsteuer B und die Müllgebühren werden auf 379,20 € festgesetzt.", True),
    # … not the Grundsteuer's own amount, nor one below a sentence about another notice
    (
        "Jahresbescheid 2028\n\nSehr geehrte Frau Muster,\n\nAbfallgebühren: siehe Rückseite\nGrundsteuer B 288,00 €",
        False,
    ),
    (
        "Jahresbescheid 2028\n\nÜber die Abfallgebühren erhalten Sie einen eigenen Bescheid.\n288,00 € sind zu zahlen.",
        False,
    ),
    # the tax alone: its amount, an office's name, a reminder's costs, a service another notice charges
    (
        "Jahresbescheid 2028\n\nSehr geehrter Herr Muster,\n\nGrundsteuer B 288,00 €\nJahressteuer 288,00 €",
        False,
    ),
    ("Abgabenkonto 4711\nMüllheim, 14.01.2028\nJahresbescheid 2028\n\nSehr geehrter Herr Muster,", False),
    ("Jahresbescheid 2028\n\nGrundsteuer B 288,00 €\nMahngebühren zur Abfallgebühr 2027 5,00 €", False),
    ("Jahresbescheid 2028\n\nDie Abfallgebühren werden mit eigenem Bescheid festgesetzt.", False),
    ("Jahresbescheid 2028\n\nSehr geehrter Herr Muster,\n\nanbei auch der\nPlan der Müllabfuhr.", False),
]


def test_a_letter_that_decides_a_fee_or_another_local_tax() -> None:
    def check(lines: str, others: bool) -> None:
        letter = f"Gemeinde Beispielheim\nFachbereich Finanzen – Steuern und Abgaben\n\n{lines}"
        assert decides_other_dues(letter) is others

    check_rows(OTHER_DUES, check)


def test_fees_set_below_a_grundsteuer_heading_count_for_every_salutation() -> None:
    """A "Grundsteuerbescheid" that sets a fee too, its amount on the next line or in one total: no longer the AO's
    letter, whether it greets a "Herr" or a "Frau"."""
    alone = "Grundsteuer B\n288,00 €"
    for greeting, (body, tax_only) in product(
        ("Sehr geehrter Herr Muster,", "Sehr geehrte Frau Muster,", "Sehr geehrte Damen und Herren,"),
        (
            (alone, True),
            (f"{alone}\nStraßenreinigung, 14 m Straßenfront\nJahresbetrag: 39,20 €", False),
            (f"{alone}\nHundesteuer, ein Hund\n84,00 €", False),
            ("hiermit setzen wir die Grundsteuer B und die Kanalgebühren fest.\nSumme 402,10 €", False),
        ),
    ):
        letter = f"Gemeinde Beispielheim\n\nGrundsteuerbescheid 2028\n\n{greeting}\n\n{body}"
        assert notified_under_ao(letter) is tax_only, (greeting, body)


def test_a_grundsteuer_in_the_remedy_notice_counts_only_alone() -> None:
    """The same words in the remedy section: under the AO (its 4th day moves off a weekend), or with the earlier date of
    a general authority once the letter decides other dues too."""

    def scope(
        kind: str | None, under_ao: bool | None, notice: str = "gegen den Grundsteuerbescheid"
    ) -> str | None:
        return scope_for_party_kind(
            kind, name="Stadt Beispielau", remedy_type="widerspruch", remedy_text=notice, under_ao=under_ao
        )

    assert (scope("authority", None), scope("authority", False)) == ("ao", "vwvfg")
    assert (scope("other", None), scope("other", False)) == ("ao", None)
    assert scope("authority", False, "Einspruch nach § 347 AO gegen den Grundsteuerbescheid") == "ao"
    # a heading of the tax alone, whose remedy section names a fee with it
    heading = "Gemeinde Beispielheim\n\nGrundsteuerbescheid 2028\n\nSehr geehrter Herr Muster,"
    assert notified_under_ao(heading, remedy_text="gegen den Grundsteuerbescheid")
    assert not notified_under_ao(heading, remedy_text="gegen die Grundsteuer und die Kanalgebühren")


def test_only_an_authority_s_own_letter_is_put_under_the_ao() -> None:
    def scope(kind: str | None, name: str) -> str | None:
        return scope_for_party_kind(
            kind, name=name, remedy_type="widerspruch", remedy_text="binnen eines Monats", under_ao=True
        )

    assert scope("authority", "Gemeinde Beispielheim") == "ao"
    # a tax adviser or a property manager who writes about such a notice is no authority
    assert scope("company", "Steuerkanzlei Muster GmbH") is None
    assert scope("landlord", "Hausverwaltung Muster") is None
