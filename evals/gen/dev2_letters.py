"""dev2 split, the twelve template families: variants S and T, one letter of each family in each variant.

Written for the plug-in's reading day (``final_dev2.FINAL_DAY``) from the law and from how such letters read: new
senders and recipients (place and family names built on the stems Muster/Beispiel and a landform word, none of
them used by another split), new wording, layouts, amounts and Länder. Every date is computed from ``FINAL_DAY`` and
``VALID_UNTIL``; none is written here (``gen/WRITING.md``). Every letter is posted 6 to 2 days before the reading
day, every fine is served at most 6 days before it, and every scored date, contract date and appointment lies after
``VALID_UNTIL``.

Layouts: variant S prints the date as the first line of the information block and, in a decision, the Belehrung
under a small heading on page 1; variant T prints place and date above the subject and, in a longer decision, the
Belehrung on a page of its own. Senders vary in letterhead style, tone and in how they state dates (numeric, long
form, with the weekday, English and American forms), periods (days, weeks, a month, Arbeitstage, Werktage, a fixed
day), posting and delivery (the letter's date, a stated posting day, a Zustellung noted on the envelope) and remedies
(Einspruch, Widerspruch, Klage).

The letter and posting days are drawn with ``rng_for("dev2", case_id)`` among the days that fit each scenario and
asserted next to the label worked out by hand (``check(item, hand)``, the hand date written as its distance from
``FINAL_DAY``). Each scored item and each contract names the conventions its dates rest on, and for a disputed one
the dates under the other reading, all worked out with :mod:`law`.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from . import law
from . import orgs as O
from .common import (
    Case,
    event_period_item,
    fixed_item,
    objection_item,
    spec,
    truth,
    undated_item,
    with_conventions,
)
from .families_admin import check, created
from .families_private import INVOICE_RULE, _contract_truth
from .final_dev2 import FINAL_DAY, VALID_UNTIL
from .law import fmt
from .pdf import Block, Box, Envelope, H, Letter, Org, P, PageBreak, Person, Sign, Style, Table
from .text import (
    WEEKDAYS_LONG_DE,
    bei,
    de,
    de_long,
    de_weekday,
    en_uk,
    en_us,
    eur,
    eur_plain,
    iban,
    iban_grouped,
    rng_for,
)

SPLIT = "dev2"
#: The day every dev2 letter is read.
TODAY = FINAL_DAY
assert VALID_UNTIL > TODAY


def on(days: int) -> date:
    """The day ``days`` after ``FINAL_DAY`` (before it, for a negative number)."""
    return FINAL_DAY + timedelta(days=days)


def iso(days: int) -> str:
    """``on(days)`` as the truth writes it: the hand-worked label of a check."""
    return on(days).isoformat()


#: The days an authority dates and posts a letter (Tuesday to Friday of the week before, 6 to 3 days before ``TODAY``).
OFFICE_DAYS = (on(-6), on(-5), on(-4), on(-3))
#: The days a private sender dates a letter (6 to 2 days before ``TODAY``, its Saturday included).
SENDER_DAYS = (*OFFICE_DAYS, on(-2))
#: The first day a fine with a two-week period may be served: its period then still ends after ``VALID_UNTIL``.
FIRST_SERVICE = on(-6)
assert on(-6) + timedelta(days=14) > VALID_UNTIL

STYLES = {
    "S": Style(body_pt=9.9, left=24, right=19, leading=1.36, para_gap=2.3, align="J", info_label_pt=7.1,
               info_value_pt=8.5, subject_pt=10.7),
    "T": Style(body_pt=10.2, left=22, right=23, leading=1.31, para_gap=2.0, align="L", info_label_pt=7.4,
               info_value_pt=8.8, subject_pt=11.1),
}  # fmt: skip
EN_STYLES = {
    "S": Style(body_pt=10.0, left=25, right=20, leading=1.38, para_gap=2.4, align="L", subject_pt=10.8),
    "T": Style(body_pt=9.8, left=21, right=22, leading=1.34, para_gap=2.1, align="J", subject_pt=11.0),
}


def drawn(case_id: str, days: tuple[date, ...], expect: date) -> date:
    """The letter's day, drawn among ``days`` with the split's seed for ``case_id``; ``expect`` is the day the hand-worked
    label below it was computed from."""
    day = rng_for(SPLIT, case_id).choice(days)
    assert day == expect, (case_id, day, expect)
    return day


def de_long_weekday(d: date) -> str:
    """The weekday and the long form: ``Dienstag, 5. Januar`` and the year."""
    return f"{WEEKDAYS_LONG_DE[d.weekday()]}, {de_long(d)}"


def no_bank(org: Org) -> Org:
    return Org(**{**org.__dict__, "iban": "", "bank": "", "bic": ""})


def authority(name: str, street: str, postcode: str, city: str, region: str | None, head: tuple[str, ...], *,
              phone: str, email: str, blz: str, account: str, kind: str = "authority", style: str = "authority",
              accent: tuple[int, int, int] = (30, 60, 120), bank: str = "Landesbank (Muster)", monogram: str = "",
              hours: tuple[str, ...] = (), legal: tuple[str, ...] = ()) -> Org:  # fmt: skip
    """A public sender; ``region`` is the Land its letterhead names (None: it names none)."""
    return Org(name=name, kind=kind, street=street, postcode=postcode, city=city, region=region, head=head, phone=phone,
               email=email, bank=bank, iban=iban("DE", blz + account.zfill(10)), style=style, accent=accent,
               monogram=monogram, hours=hours, legal=legal)  # fmt: skip


def _case(case_id: str, family: str, variant: str, letter: Letter, t: dict[str, Any], region: str | None,
          key: list[str], *, photo: bool = False, notes: str = "") -> Case:  # fmt: skip
    return Case(id=case_id, split=SPLIT, family=family, variant=variant, letter=letter, truth=t, today=TODAY,
                authority_region=region, recipient_region=region, key_phrases=key, photo=photo, notes=notes)  # fmt: skip


def _layout(variant: str, org: Org, refs: list[tuple[str, str]], d: date, label: str = "Datum",
            den: bool = False) -> tuple[list[tuple[str, str]], str | None]:  # fmt: skip
    """S: the date first in the information block, under ``label``; T: place and date above the subject."""
    if variant == "S":
        return [(label, de(d)), *refs], None
    return list(refs), f"{org.city}, {'den ' if den else ''}{de(d)}"


def _sum_table(
    rows: list[tuple[str, float]], header: tuple[str, str], total_label: str
) -> tuple[Table, float]:
    """Line items, the net sum, 19 % VAT and the total."""
    net = round(sum(v for _, v in rows), 2)
    tax = round(net * 0.19, 2)
    total = round(net + tax, 2)
    n = len(rows)
    body = [(label, eur_plain(v)) for label, v in rows]
    body += [
        ("Nettobetrag", eur_plain(net)),
        ("zzgl. 19 % Umsatzsteuer", eur_plain(tax)),
        (total_label, eur_plain(total)),
    ]
    return Table(
        rows=tuple(body), header=header, value_width=30, bold_rows=(n + 2,), rule_before=(n, n + 2)
    ), total


# --------------------------------------------------------------------------------------------------
# conventions
# --------------------------------------------------------------------------------------------------

PRIVATE_IDS = ("c01", "c06")
#: The days a count of Arbeitstage or Werktage includes under f40 and leaves out under its other reading.
YEAR_END_DAYS = ((12, 24), (12, 31))


def year_end(due: date) -> list[str]:
    """f02 for a label on 24 or 31 December, which stays where it is."""
    return ["f02"] if (due.month, due.day) in YEAR_END_DAYS else []


def tag_plain(item: dict[str, Any], *ids: str) -> dict[str, Any]:
    """Tag an item whose conventions are none of them disputed."""
    return with_conventions(item, [*ids, *year_end(date.fromisoformat(item["expected_due"]))])


def _remedy_end(
    posted: date, scope: str, region: str | None, *, began: date | None = None, moved: bool = False
) -> date:
    """The end of a one-month remedy period after a posted decision; ``moved`` takes the other reading of c03 for the
    fiction day (AO: it stays where it falls; SGB X and a Land's VwVfG: it moves off a Saturday, Sunday or holiday)."""
    why = law.Derivation()
    land = region if scope == "vwvfg" else None
    if moved and scope == "ao":
        notified = law.deemed_delivery(
            posted, "sgbx", region, why
        )  # the same day after posting, left where it falls
    else:
        notified = law.deemed_delivery(posted, scope, region, why, land=land, procedure_began=began)
        if moved:
            notified = law.shift_to_working_day(notified, region, why, "§ 193 BGB applied to the fiction day")
    return law.period_end(notified, 1, "months", region, why, shift=True, shift_citation="§ 193 BGB")


def tag_remedy(item: dict[str, Any], *, posted: date, scope: str, region: str | None, letter_date: date | None = None,
               klage: bool = False) -> dict[str, Any]:  # fmt: skip
    """Tag a remedy period with its conventions and the dates under the other readings of the disputed ones: c02 (the
    letter's date where a later posting day is stated), c03 (the fiction day moved or not; in BW, BY and MV, whose
    letters here name no day their procedure began, the old day count of a procedure begun before the switch); c07 and
    c09 give no other date."""
    label = date.fromisoformat(item["expected_due"])
    ids = ["c01", "c02", "c03", "c04", *(["c07"] if scope == "vwvfg" else []), *(["c09"] if klage else [])]
    others = {_remedy_end(posted, scope, region, moved=True)}
    if letter_date is not None and letter_date != posted:
        others.add(_remedy_end(letter_date, scope, region))
    switch = law.LAND_VWVFG_OLD_PROCEDURES.get(region or "") if scope == "vwvfg" else None
    if switch is not None:
        others.add(_remedy_end(posted, scope, region, began=switch - timedelta(days=1)))
    return with_conventions(item, [*ids, *year_end(label)], sorted(d for d in others if d != label))


def tag_fine(item: dict[str, Any]) -> dict[str, Any]:
    """A fine's two weeks from the Zustellung day on the envelope (c03): the other reading of c03 is about the fiction
    day of a posted decision, which a formally served Bescheid does not have, so it gives no other date."""
    return with_conventions(
        item, ["c01", "c03", "c04", *year_end(date.fromisoformat(item["expected_due"]))], []
    )


def count_leaving_out_year_end(event: date, amount: int, unit: str) -> date:
    """The other reading of f40: the ``amount``-th Arbeitstag or Werktag after ``event`` when 24 and 31 December are not
    counted (Land unknown: nationwide holidays only), counted with :func:`law.count_days`."""
    saturday = unit == "werktage"
    n = amount
    while True:
        counted = law.count_days(event, n, None, saturday_counts=saturday)
        kept = [d for d in counted if (d.month, d.day) not in YEAR_END_DAYS]
        if len(kept) == amount:
            return kept[-1]
        n += 1


def tag_count(item: dict[str, Any], event: date, amount: int, unit: str) -> dict[str, Any]:
    """A count of Arbeitstage or Werktage over the year's end (f40, disputed), with the day under the other reading."""
    label = date.fromisoformat(item["expected_due"])
    other = count_leaving_out_year_end(event, amount, unit)
    return with_conventions(item, [*PRIVATE_IDS, "f40", *year_end(label)], [other] if other != label else [])


def tag_contract(contract: dict[str, Any], regime: str) -> dict[str, Any]:
    """c22 (disputed): a cancel-by day on a Saturday, Sunday or holiday stays; the other reading moves it (§ 193 BGB)."""
    cancel_by = date.fromisoformat(contract["expected_cancel_by"])
    moved = law.shift_to_working_day(cancel_by, None, law.Derivation(), "§ 193 BGB")
    ids = ["c01", *(["c21"] if regime in ("tkg56", "bgb309_new") else []), "c22"]
    return with_conventions(contract, ids, {"expected_cancel_by": [moved] if moved != cancel_by else []})


# ==================================================================================================
# Family 1 — tax_assessment (AO: the fiction day moves off Sat/Sun/holidays; § 355 AO one month)
# ==================================================================================================


def tax_assessment() -> list[Case]:
    cases: list[Case] = []

    # S1 — SN, with a balance to pay. Posted Tue 15.12. → day 4 = Sat 19.12. → § 108 Abs. 3 AO: Mon 21.12. → one month
    # → Thu 21.01. (FINAL_DAY + 31). Left on the Saturday, the period would end Tue 19.01. (+29). The Finanzamt prints
    # the payment day: Thu 21.01. (+31), a working day in Sachsen.
    s1 = "dev2-tax_assessment-S1"
    d = drawn(s1, OFFICE_DAYS, on(-6))
    year = FINAL_DAY.year - 1
    pay_due = on(31)
    org = authority("Finanzamt Beispieltobel", "Am Steuerhof 2", "09481", "Beispieltobel", "SN",
                    ("Freistaat Sachsen", "Steuerverwaltung · Veranlagung Arbeitnehmer"), phone="03733 555 214-0",
                    email="poststelle@fa-beispieltobel.sachsen.example", blz="87000000", account="2140300",
                    bank="Hauptkasse des Freistaates Sachsen (Muster)", accent=(0, 95, 60),
                    hours=("Servicezentrum:", "Mo–Do 8–16 Uhr", "Fr 8–12 Uhr"))  # fmt: skip
    person = Person("Helko Beispielschluff", "Lehmgrubenweg 6", "09481", "Beispieltobel")
    stnr = "222/104/58830"
    remedy = check(
        objection_item(posted=d, scope="ao", remedy="einspruch", region="SN",
                       title=f"Einspruchsfrist Einkommensteuerbescheid {year}"),
        iso(31),
    )  # fmt: skip
    total = 669.26
    pay = check(
        fixed_item(due=pay_due, region="SN", kind="payment", nature="payment", money=total,
                   title=f"Einkommen- und Kirchensteuer {year} nachzahlen",
                   rule="Payment day printed in the assessment (§ 36 Abs. 4 EStG; the Finanzamt sets the date)."),
        iso(31),
    )  # fmt: skip
    table = Table(
        rows=(
            ("Bruttoarbeitslohn", "51.240"),
            ("abzüglich Werbungskosten", "– 4.360"),
            ("abzüglich Sonderausgaben", "– 6.418"),
            ("zu versteuerndes Einkommen", "40.462"),
            ("Einkommensteuer", "7.208,00"),
            ("Solidaritätszuschlag", "0,00"),
            ("Kirchensteuer (ev., 9 %)", "648,72"),
            ("abzüglich Lohnsteuer", "– 6.594,00"),
            ("abzüglich Kirchensteuer vom Arbeitslohn", "– 593,46"),
            ("noch zu zahlen", eur_plain(total)),
        ),
        header=("Festsetzung", "Euro"),
        value_width=32,
        bold_rows=(3, 9),
        rule_before=(3, 4, 9),
    )
    letter = Letter(
        org=org, recipient=person, info=[("Datum", de(d)), ("Steuernummer", stnr), ("Bearbeitung", "Frau Lindemann")],
        subject=f"Bescheid für {year} über Einkommensteuer, Solidaritätszuschlag und Kirchensteuer",
        salutation="Sehr geehrter Herr Beispielschluff,",
        blocks=[
            P(f"auf Grund Ihrer Erklärung, die am {de(on(-68))} bei uns eingegangen ist, setzen wir die Steuern für das "
              f"Kalenderjahr {year} fest. An zwei Stellen sind wir von Ihren Angaben abgewichen; die Gründe stehen unter "
              "den Erläuterungen."),
            table,
            P(f"Den Betrag von **{eur(total)}** zahlen Sie bitte bis zum **{de(pay_due)}** an die {org.bank}, IBAN "
              f"{iban_grouped(org.iban)}, mit Ihrer Steuernummer als Verwendungszweck. Ein Einspruch ändert an diesem "
              "Zahlungstermin nichts."),
            H("Erläuterungen", size=9.6),
            P("Für die Fahrten zur ersten Tätigkeitsstätte haben wir 196 statt 230 Arbeitstage angesetzt: Nach der "
              "Bescheinigung Ihres Arbeitgebers haben Sie an den übrigen Tagen zu Hause gearbeitet, wofür die "
              "Tagespauschale berücksichtigt ist.", size=9.0),
            P("Die Spende an den Förderverein der Grundschule ist abgezogen. Die Beiträge an Ihren Kleingartenverein "
              "sind dagegen keine Sonderausgaben.", size=9.0),
            H("Rechtsbehelfsbelehrung", size=9.6),
            P(f"Gegen diesen Bescheid ist der Einspruch statthaft. Sie können ihn innerhalb eines Monats nach Bekanntgabe "
              f"des Bescheids {bei(org.name)} schriftlich einreichen, über ELSTER übermitteln oder dort zur Niederschrift "
              "erklären.", size=8.8),
            P("Einen Bescheid, den wir mit der Post verschicken, behandeln wir als am vierten Tag nach seiner Aufgabe zur "
              "Post bekannt gegeben; geht er Ihnen erst später zu, kommt es auf den Tag des Zugangs an.", size=8.8),
            Sign("Mit freundlichen Grüßen", ("Ihr Finanzamt Beispieltobel",)),
        ],
        style=STYLES["S"], created=created(d), running_ref=f"Steuernummer {stnr}",
    )  # fmt: skip
    cases.append(_case(
        s1, "tax_assessment", "S", letter,
        truth(kind="tax_assessment", sender=org.name, document_date=d, references=[("Steuernummer", stnr)],
              amounts=[total], remedy="einspruch",
              items=[tag_remedy(remedy, posted=d, scope="ao", region="SN"), tag_plain(pay, "c01", "c04")]),
        "SN", [de(d), "innerhalb eines Monats nach Bekanntgabe des Bescheids", de(pay_due)],
        notes="Day 4 after posting is a Saturday; the AO moves it to Monday. The payment day is printed.",
    ))  # fmt: skip

    # T1 — Land unknown, amended joint assessment with a refund and a stated posting day. Bescheid Wed 16.12., given to the
    # post Fri 18.12. → day 4 = Tue 22.12. → one month → Fri 22.01. (+32). Counted from the Bescheid's date: day 4 =
    # Sun 20.12. → Mon 21.12. → Thu 21.01. (+31).
    t1 = "dev2-tax_assessment-T1"
    d = drawn(t1, OFFICE_DAYS, on(-5))
    posted = on(-3)
    year = FINAL_DAY.year - 2
    org = authority("Finanzamt Musterkarsthausen", "Kalksteinweg 21", "37412", "Musterkarsthausen", None,
                    ("Steuerverwaltung", "Veranlagungsbezirk 31 · Arbeitnehmerstelle"), phone="05521 555 63-0",
                    email="poststelle@fa-musterkarsthausen.example", blz="26000000", account="6300400",
                    bank="Landeshauptkasse (Muster)", style="minimal", accent=(60, 45, 90))  # fmt: skip
    person = Person("Jannis und Wiebke Musterkuppe", "Kuppenring 14", "37412", "Musterkarsthausen")
    stnr = "31/218/40966"
    remedy = check(
        objection_item(posted=posted, scope="ao", remedy="einspruch", region=None,
                       title=f"Einspruchsfrist geänderter Einkommensteuerbescheid {year}"),
        iso(32),
    )  # fmt: skip
    letter = Letter(
        org=org, recipient=person,
        info=[("Steuernummer", stnr), ("Veranlagungsart", "Zusammenveranlagung"), ("Tag der Aufgabe zur Post", de(posted))],
        subject=f"Geänderter Bescheid für {year} über Einkommensteuer und Solidaritätszuschlag",
        subject_extra=(f"Änderung nach § 173 Abs. 1 Nr. 2 AO auf Ihr Schreiben vom {de(on(-40))}",),
        salutation="Sehr geehrte Frau Musterkuppe, sehr geehrter Herr Musterkuppe,",
        date_line=f"{org.city}, den {de(d)}",
        blocks=[
            P("mit Ihrem Schreiben haben Sie die Rechnung des Malerbetriebs für die Renovierung Ihres Treppenhauses "
              "nachgereicht. Den darin ausgewiesenen Lohnanteil von 2.060,00 € erkennen wir als Handwerkerleistung an; "
              f"20 % davon mindern Ihre Einkommensteuer. Den Bescheid für {year} ändern wir deshalb so:"),
            Table(rows=(("Einkommensteuer laut bisherigem Bescheid", "9.846,00"),
                        ("Steuerermäßigung nach § 35a Abs. 3 EStG", "– 412,00"),
                        ("Einkommensteuer neu", "9.434,00"), ("Erstattung an Sie", "412,00")),
                  header=("Änderung", "Euro"), value_width=32, bold_rows=(3,), rule_before=(2, 3)),
            P(f"Den Unterschied von **{eur(412)}** überweisen wir in den nächsten Tagen auf Ihr bekanntes Konto. Sie "
              "müssen dafür nichts weiter tun."),
            P("Wie Sie gegen diesen Bescheid vorgehen können, lesen Sie auf Seite 2.", size=9.0),
            Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Hartwig, Sachgebietsleiter"), signature=True),
            PageBreak(),
            H("Rechtsbehelfsbelehrung", size=10.2),
            P(f"Gegen den geänderten Bescheid können Sie Einspruch einlegen. Der Einspruch ist binnen eines Monats ab der "
              f"Bekanntgabe {bei(org.name)} einzureichen, schriftlich, elektronisch oder zur Niederschrift.", size=9.2),
            P("Für die Bekanntgabe zählt der oben angegebene Tag, an dem der Bescheid zur Post gegeben wurde: Er gilt mit "
              "dem vierten darauf folgenden Tag als bekannt gegeben, außer er ist Ihnen nicht oder später zugegangen.",
              size=9.2),
            P("Weil dieser Bescheid einen früheren ändert, kann er nur angefochten werden, soweit die Änderung reicht "
              "(§ 351 Abs. 1 AO). Einen Einspruch können Sie bis zur Entscheidung darüber jederzeit zurücknehmen.",
              size=9.2),
        ],
        style=STYLES["T"], created=created(d), running_ref=f"Steuernummer {stnr}",
    )  # fmt: skip
    cases.append(_case(
        t1, "tax_assessment", "T", letter,
        truth(kind="tax_assessment", sender=org.name, document_date=d, references=[("Steuernummer", stnr)],
              amounts=[412.0], remedy="einspruch",
              items=[tag_remedy(remedy, posted=posted, scope="ao", region=None, letter_date=d)]),
        None, [de(d), de(posted), "binnen eines Monats ab der Bekanntgabe"],
        notes="The information block states a posting day two days after the Bescheid's date (c02).",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 2 — municipal_decision (a Land authority: its Land's own delivery day, no shift; Widerspruch/Klage)
# ==================================================================================================


def municipal_decision() -> list[Case]:
    cases: list[Case] = []

    # S1 — HE, Widerspruch, and a compliance date. Hessen counts the 3rd day: posted Wed 16.12. → day 3 = Sat 19.12.
    # (no shift) → one month → Tue 19.01. (+29). With the fiction day moved: Mon 21.12. → Thu 21.01. (+31). Hedge cut
    # back by Fri 26.02. (+67).
    s1 = "dev2-municipal_decision-S1"
    posted = drawn(s1, OFFICE_DAYS, on(-5))
    removal = on(67)
    org = authority("Magistrat der Stadt Beispieldoline", "Marktgasse 3", "35321", "Beispieldoline", "HE",
                    ("Land Hessen · Stadt Beispieldoline", "Ordnungsamt – Straßenaufsicht"), phone="06405 555 32-0",
                    email="ordnungsamt@beispieldoline.example", blz="51350025", account="3210500",
                    bank="Sparkasse Muster-Oberhessen", style="band", accent=(140, 30, 40))  # fmt: skip
    person = Person("Gesa Beispielhang", "Heckenweg 12", "35321", "Beispieldoline")
    ref = ("Aktenzeichen", "32.4-SA-0917/26")
    remedy = check(
        objection_item(
            posted=posted, scope="vwvfg", remedy="widerspruch", region="HE", title="Widerspruchsfrist"
        ),
        iso(29),
    )
    task = check(
        fixed_item(due=removal, region="HE", kind="task", nature="other", title="Hecke an der Einmündung zurückschneiden",
                   rule="Compliance date set by the authority as a calendar date."),
        iso(67),
    )  # fmt: skip
    letter = Letter(
        org=org, recipient=person, info=[("Datum", de(posted)), ref, ("Ansprechpartner", "Herr Wenzel, Zimmer 14")],
        subject="Rückschnitt der Hecke an der Einmündung Heckenweg / Am Lindenhang – Anordnung",
        salutation="Sehr geehrte Frau Beispielhang,",
        blocks=[
            P(f"bei einer Begehung am {de(on(-27))} hat unser Außendienst festgestellt, dass die Thujahecke auf Ihrem "
              "Grundstück Heckenweg 12 rund 70 cm über die Grenze in den Gehweg hineinwächst. An der Einmündung nimmt sie "
              "außerdem allen, die aus dem Heckenweg nach links abbiegen, die Sicht auf Fußgänger und Radfahrer."),
            P(f"Auf unser Schreiben vom {de(on(-20))}, mit dem wir Sie um einen freiwilligen Rückschnitt gebeten und "
              "Ihnen Gelegenheit zur Äußerung gegeben haben, haben Sie nicht reagiert. Ich ordne deshalb an:"),
            P(f"1. Sie schneiden die Hecke bis zum **{de(removal)}** auf die Grundstücksgrenze zurück und halten im "
              "Sichtdreieck der Einmündung eine Höhe von höchstens 80 cm ein.", indent=4),
            P("2. Erfüllen Sie Nr. 1 nicht rechtzeitig, setzen wir ein Zwangsgeld von 300 € fest; die Stadt kann den "
              "Rückschnitt dann auch auf Ihre Kosten von einer Fachfirma ausführen lassen.", indent=4),
            P("Den Termin haben wir bewusst vor den 1. März gelegt: Von da an bis Ende September sind starke Rückschnitte "
              "zum Schutz brütender Vögel verboten (§ 39 Abs. 5 BNatSchG). Die Anordnung stützt sich auf die Pflicht, den "
              "Luftraum über öffentlichen Wegen freizuhalten, nach dem Hessischen Straßengesetz."),
            H("Rechtsbehelfsbelehrung", size=9.6),
            P(f"Gegen diese Verfügung können Sie innerhalb eines Monats nach ihrer Bekanntgabe Widerspruch erheben. Legen "
              f"Sie ihn schriftlich oder zur Niederschrift {bei(org.name)}, {org.street}, {org.postcode} {org.city}, ein.",
              size=8.8),
            P("Eine Verfügung, die wir mit einfachem Brief versenden, gilt am dritten Tag nach der Aufgabe zur Post als "
              "bekannt gegeben (§ 41 Abs. 2 HVwVfG).", size=8.8),
            Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Wenzel")),
        ],
        style=STYLES["S"], created=created(posted), running_ref=" ".join(ref),
    )  # fmt: skip
    cases.append(_case(
        s1, "municipal_decision", "S", letter,
        truth(kind="authority_letter", sender=org.name, document_date=posted, references=[ref], amounts=[],
              remedy="widerspruch",
              items=[tag_remedy(remedy, posted=posted, scope="vwvfg", region="HE"), tag_plain(task, "c01", "c04")]),
        "HE", [de(posted), "innerhalb eines Monats nach ihrer Bekanntgabe Widerspruch", de(removal),
               "dritten Tag nach der Aufgabe zur Post"],
        notes="Hessen counts the 3rd day after posting (§ 41 Abs. 2 HVwVfG); it is a Saturday and does not move.",
    ))  # fmt: skip

    # T1 — BY, Klage (no Vorverfahren); the letter names no day its procedure began, so it is dated as a procedure begun
    # after Bavaria's switch (c03): the 4th day (Art. 41 Abs. 2 S. 1 BayVwVfG). Posted Thu 17.12. → day 4 = Mon 21.12.
    # → one month → Thu 21.01. (+31). The other reading of c03, a procedure begun before the switch: the 3rd day,
    # Sun 20.12. → Wed 20.01. (+30).
    t1 = "dev2-municipal_decision-T1"
    posted = drawn(t1, OFFICE_DAYS, on(-4))
    org = authority("Landratsamt Musterfirnach", "Rathausplatz 4", "83489", "Musterfirnach", "BY",
                    ("Freistaat Bayern", "Bauamt – Untere Bauaufsichtsbehörde"), phone="08652 555 17-0",
                    email="bauamt@lra-musterfirnach.bayern.example", blz="71050000", account="1700900",
                    bank="Sparkasse Muster-Firnach", style="logo", monogram="LF", accent=(0, 80, 140))  # fmt: skip
    person = Person("Korbinian Beispielgrat", "Almweg 3", "83489", "Musterfirnach-Oberau")
    ref = ("Az.", f"B-41-{FINAL_DAY.year}-0388")
    remedy = check(
        objection_item(posted=posted, scope="vwvfg", remedy="klage", region="BY", title="Klagefrist",
                       note="Remedy is Klage (no Vorverfahren): the Klage period's end is the label."),
        iso(31),
    )  # fmt: skip
    court = "Bayerischen Verwaltungsgericht Musterinnstadt, Justizplatz 1, 83022 Musterinnstadt"
    letter = Letter(
        org=org, recipient=person, info=[ref, ("Gemarkung", "Oberau"), ("Sachbearbeitung", "Frau Gschwendtner")],
        subject="Bauantrag: Umbau der Hofscheune auf Fl.-Nr. 214/2 Gemarkung Oberau zu zwei Ferienwohnungen",
        salutation="Sehr geehrter Herr Beispielgrat,", date_line=f"{org.city}, {de(posted)}",
        blocks=[
            P("das Landratsamt Musterfirnach erlässt folgenden Bescheid:"),
            P("1. Ihr Antrag auf Baugenehmigung für den Umbau der Hofscheune zu zwei Ferienwohnungen wird abgelehnt.",
              indent=4),
            P("2. Sie tragen die Kosten des Verfahrens. Die Gebühr wird mit einem gesonderten Kostenbescheid festgesetzt.",
              indent=4),
            H("Gründe", size=9.8),
            P("Wir haben Ihre Bauvorlagen, die Stellungnahme der Gemeinde Oberau und den Bericht unserer Ortsbesichtigung "
              "ausgewertet. Danach kann das Vorhaben nicht genehmigt werden."),
            P("Die Scheune liegt im Außenbereich (§ 35 BauGB). Ihre Umnutzung zu Ferienwohnungen ist dort nicht "
              "begünstigt, weil sie keinem landwirtschaftlichen Betrieb mehr dient. Sie beeinträchtigt zudem öffentliche "
              "Belange: Die Zufahrt über den unbefestigten Feldweg ist nicht gesichert, und die Gemeinde hat ihr "
              "Einvernehmen versagt."),
            P("Wie Sie gegen den Bescheid vorgehen können, steht auf der folgenden Seite.", size=9.0),
            Sign("Mit freundlichen Grüßen", ("Gschwendtner", "Regierungsinspektorin"), signature=True),
            PageBreak(),
            H("Rechtsbehelfsbelehrung", size=10.2),
            P(f"Gegen diesen Bescheid kann innerhalb eines Monats nach seiner Bekanntgabe Klage erhoben werden beim {court}, "
              "schriftlich, zur Niederschrift des Urkundsbeamten der Geschäftsstelle oder elektronisch in einer dafür "
              "zugelassenen Form.", size=9.2),
            P("Ein Vorverfahren findet in diesem Bereich des Baurechts nicht statt; Sie können also nicht zuerst "
              "Widerspruch einlegen. Eine Klage per einfacher E-Mail ist unzulässig und hat keine rechtliche Wirkung.",
              size=9.2),
            H("Hinweis zur Bekanntgabe", size=9.6),
            P("Wir schicken Ihnen den Bescheid mit gewöhnlicher Post. Nach Art. 41 Abs. 2 Satz 1 BayVwVfG wird er Ihnen "
              "damit am vierten Tag nach der Aufgabe zur Post bekannt, es sei denn, er erreicht Sie nicht oder erst "
              "später.", size=9.2),
        ],
        style=STYLES["T"], created=created(posted), running_ref=" ".join(ref),
    )  # fmt: skip
    cases.append(_case(
        t1, "municipal_decision", "T", letter,
        truth(kind="authority_letter", sender=org.name, document_date=posted, references=[ref], amounts=[],
              remedy="klage", items=[tag_remedy(remedy, posted=posted, scope="vwvfg", region="BY", klage=True)]),
        "BY", [de(posted), "innerhalb eines Monats nach seiner Bekanntgabe Klage",
               "am vierten Tag nach der Aufgabe zur Post"],
        notes="The letter names no day its procedure began: a procedure begun after Bavaria's switch, the 4th day "
              "(Art. 41 Abs. 2 S. 1 BayVwVfG, c03). It is a Monday and does not move.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 3 — social_decision (SGB X: the fourth day, no shift; one month)
# ==================================================================================================


def social_decision() -> list[Case]:
    cases: list[Case] = []

    # S1 — Jobcenter, Land unknown: Aufhebung and Erstattung. Posted Tue 15.12. → day 4 = Sat 19.12. (no shift) → one
    # month → Tue 19.01. (+29). With the fiction day moved: Mon 21.12. → Thu 21.01. (+31).
    s1 = "dev2-social_decision-S1"
    posted = drawn(s1, OFFICE_DAYS, on(-6))
    org = authority("Jobcenter Musterkiesland", "Am Kieswerk 5", "39340", "Musterkiesstadt", None,
                    ("Grundsicherung für Arbeitsuchende (Musterausgabe)", "Leistungsteam 412"),
                    phone="03904 555 41-200", email="jobcenter-musterkiesland@jobcenter.example", blz="81000000",
                    account="4120300", bank="Bundesagentur für Arbeit (Muster)", style="band", accent=(150, 15, 40))  # fmt: skip
    person = Person("Dragan Beispielgeröll", "Kieselweg 9", "39340", "Musterkiesstadt")
    refs = [("BG-Nummer", "39412//0051877"), ("Kundennummer", "412D774031")]
    year = FINAL_DAY.year
    first, last = date(year, 9, 1), date(year, 10, 31)
    total = 486.20
    remedy = check(
        objection_item(
            posted=posted, scope="sgbx", remedy="widerspruch", region=None, title="Widerspruchsfrist"
        ),
        iso(29),
    )
    letter = Letter(
        org=org, recipient=person, info=[("Datum", de(posted)), *refs, ("Telefon Team", "03904 555 41-412")],
        subject=f"Aufhebung und Erstattung von Leistungen für September und Oktober {year}",
        salutation="Sehr geehrter Herr Beispielgeröll,",
        blocks=[
            P(f"die Bewilligung von Leistungen zur Sicherung des Lebensunterhalts für die Zeit vom {de(first)} bis "
              f"{de(last)} hebe ich teilweise auf. Sie haben in diesen beiden Monaten **{eur(total)}** zu viel erhalten "
              "und müssen den Betrag erstatten (§ 40 SGB II in Verbindung mit §§ 48, 50 SGB X)."),
            P("Seit Anfang September arbeiten Sie als Aushilfe in einer Bäckerei. Arbeitsvertrag und Lohnabrechnungen "
              "haben Sie uns erst im November vorgelegt. Nach Abzug der Freibeträge mindert Ihr Lohn den Bedarf um 243,10 € "
              "im Monat:"),
            Table(rows=(("September", "243,10"), ("Oktober", "243,10"), ("zu erstatten", eur_plain(total))),
                  header=("Überzahlung", "Euro"), value_width=30, bold_rows=(2,), rule_before=(2,)),
            P("Wie Sie den Betrag zurückzahlen, teilt Ihnen der Inkasso-Service der Bundesagentur für Arbeit in einem "
              "eigenen Schreiben mit; dort lässt sich auch eine Ratenzahlung vereinbaren. Überweisen Sie bitte vorher "
              "nichts."),
            H("Rechtsbehelfsbelehrung", size=9.6),
            P(f"Gegen diesen Bescheid kann jede betroffene Person innerhalb eines Monats nach Bekanntgabe Widerspruch "
              f"erheben, schriftlich, zur Niederschrift oder elektronisch {bei(org.name)}, {org.street}, {org.postcode} "
              f"{org.city}.", size=8.8),
            P("Ein Bescheid, den wir mit der Post verschicken, gilt am vierten Tag nach dem Versand als bekannt gegeben.",
              size=8.8),
            Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Kowalczyk")),
        ],
        style=STYLES["S"], created=created(posted), running_ref=" ".join(refs[0]),
    )  # fmt: skip
    cases.append(_case(
        s1, "social_decision", "S", letter,
        truth(kind="social_insurance", sender=org.name, document_date=posted, references=refs, amounts=[total],
              remedy="widerspruch", items=[tag_remedy(remedy, posted=posted, scope="sgbx", region=None)]),
        None, [de(posted), "innerhalb eines Monats nach Bekanntgabe Widerspruch", "vierten Tag nach dem Versand"],
        notes="The deemed-delivery day is a Saturday; outside tax law it does not move.",
    ))  # fmt: skip

    # T1 — Elterngeld, BE. Posted Thu 17.12. → day 4 = Mon 21.12. → one month → Thu 21.01. (+31); no other reading of
    # the fiction day gives another date.
    t1 = "dev2-social_decision-T1"
    posted = drawn(t1, OFFICE_DAYS, on(-4))
    birth = on(-56)
    org = authority("Bezirksamt Beispielpriel von Berlin", "Grünberger Weg 40", "10249", "Berlin", "BE",
                    ("Land Berlin", "Jugendamt – Elterngeldstelle"), phone="030 555 829-0",
                    email="elterngeld@ba-beispielpriel.berlin.example", blz="10050000", account="8290100",
                    bank="Landeshauptkasse Berlin (Muster)", style="minimal", accent=(170, 25, 35))  # fmt: skip
    person = Person("Aylin Musterlagune", "Uferstraße 31", "10249", "Berlin")
    ref = ("Aktenzeichen", "EG 51-4471/26")
    monthly = 1214.36
    remedy = check(
        objection_item(
            posted=posted, scope="sgbx", remedy="widerspruch", region="BE", title="Widerspruchsfrist"
        ),
        iso(31),
    )
    where = f"{bei(org.name)}, {org.street}, {org.postcode} {org.city}"
    letter = Letter(
        org=org, recipient=person, info=[ref, ("Sachbearbeitung", "Herr Dombrowski")],
        subject="Bescheid über Elterngeld für Ihre Tochter Malia", salutation="Sehr geehrte Frau Musterlagune,",
        date_line=f"Berlin, {de(posted)}",
        blocks=[
            P(f"auf Ihren Antrag vom {de(on(-35))} bewillige ich Ihnen Basiselterngeld für Ihre Tochter Malia, geboren am "
              f"{de(birth)}, für den 1. bis 12. Lebensmonat."),
            Table(rows=(("1. und 2. Lebensmonat", "0,00"), ("3. bis 12. Lebensmonat, je Monat", eur_plain(monthly))),
                  header=("Basiselterngeld", "Euro"), value_width=30),
            P("Im ersten und zweiten Lebensmonat beziehen Sie Mutterschaftsgeld und den Zuschuss Ihres Arbeitgebers; "
              "beides wird voll auf das Elterngeld angerechnet. Grundlage der Berechnung ist Ihr durchschnittliches "
              "Nettoeinkommen vor der Geburt von 1.868,25 € im Monat, von dem Ihnen 65 % zustehen."),
            P("Wir zahlen das Elterngeld jeweils am Ende eines Lebensmonats. Nehmen Sie in dieser Zeit eine Arbeit in "
              "Teilzeit auf, teilen Sie uns das bitte sofort mit."),
            P("Die Rechtsbehelfsbelehrung finden Sie auf der Rückseite.", size=9.0),
            Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Dombrowski"), signature=True),
            PageBreak(),
            H("Rechtsbehelfsbelehrung", size=10.2),
            P("Gegen diesen Bescheid ist der Widerspruch zulässig. Er muss binnen eines Monats, nachdem Ihnen der Bescheid "
              f"bekannt gegeben worden ist, schriftlich oder zur Niederschrift {where}, eingelegt werden.", size=9.2),
            P("Ein per Post versandter Bescheid gilt als am vierten Tag nach seiner Aufgabe zur Post bekannt gegeben "
              "(§ 37 Abs. 2 SGB X).", size=9.2),
        ],
        style=STYLES["T"], created=created(posted), running_ref=" ".join(ref),
    )  # fmt: skip
    cases.append(_case(
        t1, "social_decision", "T", letter,
        truth(kind="social_insurance", sender=org.name, document_date=posted, references=[ref], amounts=[monthly],
              remedy="widerspruch", items=[tag_remedy(remedy, posted=posted, scope="sgbx", region="BE")]),
        "BE", [de(posted), "binnen eines Monats, nachdem Ihnen der Bescheid bekannt gegeben worden ist"],
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 4 — invoice_relative (a period after the invoice date)
# ==================================================================================================


def invoice_relative() -> list[Case]:
    cases: list[Case] = []

    # S1 (photo) — 30 days: Wed 16.12. + 30 = Fri 15.01. (+25). Skonto offered for 8 days: Thu 24.12. (+3), a working day.
    s1 = "dev2-invoice_relative-S1"
    d = drawn(s1, SENDER_DAYS, on(-5))
    org = O.company("Elektrotechnik Musterbuhne GmbH", "Spannungsweg 8", "26802", "Musterbuhnhafen", monogram="EM",
                    accent=(0, 85, 150), style="logo", tagline="Elektroinstallation · Wallboxen · Photovoltaik",
                    phone="04955 555 73 10", email="rechnung@elektro-musterbuhne.example",
                    hr="AG Musterbuhnhafen HRB 7310", account="5573100")  # fmt: skip
    person = Person("Lorenz Beispielmergel", "Mergelkuhle 2", "26802", "Musterbuhnhafen")
    refs = [("Rechnungsnummer", "EM-26-1207"), ("Kundennummer", "40915")]
    table, total = _sum_table([("Wallbox 11 kW mit Ladekabel Typ 2, 6 m", 689.00),
                               ("Leitungsschutzschalter und Fehlerstromschutzschalter", 214.50),
                               ("Zuleitung 5 × 6 mm², 14 m, verlegt", 238.00),
                               ("Montage und Inbetriebnahme, 5,5 Std.", 352.00)],
                              ("Leistung", "EUR"), "Rechnungsbetrag")  # fmt: skip
    discounted = round(total * 0.98, 2)
    item = check(
        event_period_item(event=d, amount=30, unit="days", region=None, kind="payment", nature="payment",
                          title="Rechnung EM-26-1207 bezahlen", anchor="document_date", money=total, rule=INVOICE_RULE,
                          shift_citation="§ 193 BGB"),
        iso(25),
    )  # fmt: skip
    skonto = check(
        event_period_item(event=d, amount=8, unit="days", region=None, kind="payment", nature="payment",
                          title="Mit 2 % Skonto bezahlen (freiwillig)", anchor="document_date", money=discounted,
                          rule="Cash-discount period of 8 days after the invoice date, offered, not owed (§§ 187, 188 BGB).",
                          shift_citation="§ 193 BGB"),
        iso(3),
    )  # fmt: skip
    info, date_line = _layout("S", org, refs, d, "Rechnungsdatum")
    letter = Letter(
        org=org, recipient=person, info=info, date_line=date_line, subject="Rechnung: Wallbox in Ihrer Garage",
        salutation="Sehr geehrter Herr Beispielmergel,",
        blocks=[
            P(f"am {de(on(-12))} haben wir in Ihrer Garage eine Wallbox installiert und an den Zählerschrank angeschlossen; "
              "die Anmeldung beim Netzbetreiber ist erledigt. Für unsere Arbeiten berechnen wir:"),
            table,
            P(f"Der Betrag ist ohne Abzug fällig 30 Tage nach Rechnungsdatum. Wer schon innerhalb von 8 Tagen überweist, "
              f"darf 2 % Skonto abziehen und zahlt dann nur {eur(discounted)}."),
            Sign("Mit freundlichen Grüßen", ("Elektrotechnik Musterbuhne GmbH",)),
        ],
        style=STYLES["S"], created=created(d), running_ref=" · ".join(f"{a} {b}" for a, b in refs),
    )  # fmt: skip
    cases.append(_case(
        s1, "invoice_relative", "S", letter,
        truth(kind="invoice", sender=org.name, document_date=d, references=refs, amounts=[total],
              items=[tag_plain(item, *PRIVATE_IDS)],
              optional_items=[with_conventions(skonto, [*PRIVATE_IDS, "c10", *year_end(on(3))], [])]),
        None, [de(d), "ohne Abzug fällig 30 Tage nach Rechnungsdatum", eur_plain(total)], photo=True,
        notes="The cash discount is offered, not owed: an optional item.",
    ))  # fmt: skip

    # T1 — three weeks: Sat 19.12. + 3 weeks = Sat 09.01. → § 193 BGB → Mon 11.01. (+21).
    t1 = "dev2-invoice_relative-T1"
    d = drawn(t1, SENDER_DAYS, on(-2))
    org = O.company("Tierarztpraxis Dr. Ilka Beispielmoräne", "Weidenkamp 17", "24326", "Beispielmoränenfeld",
                    monogram="TP", accent=(20, 100, 80), style="minimal",
                    tagline="Kleintiere · Zahnbehandlung · Hausbesuche nach Absprache", phone="04342 555 61 90",
                    email="praxis@tierarzt-beispielmoraene.example", account="5561900")  # fmt: skip
    person = Person("Pauline Musterlöss", "Lössweg 23", "24326", "Beispielmoränenfeld")
    refs = [("Rechnung", "TP-2612-311")]
    table, total = _sum_table([("Allgemeine Untersuchung mit Beratung", 23.62),
                               ("Injektionsnarkose mit Überwachung", 68.40),
                               ("Zahnsteinentfernung mit Ultraschall und Politur", 96.20),
                               ("Extraktion eines Prämolaren", 41.10),
                               ("Schmerzmittel für fünf Tage", 18.35)],
                              ("Behandlung von Frida (GOT)", "EUR"), "zu zahlen")  # fmt: skip
    item = check(
        event_period_item(event=d, amount=3, unit="weeks", region=None, kind="payment", nature="payment",
                          title="Rechnung TP-2612-311 bezahlen", anchor="document_date", money=total,
                          rule="Payment within three weeks of the invoice date: the invoice day is not counted (§ 187 "
                               "Abs. 1 BGB), the weeks end on the same weekday (§ 188 Abs. 2 BGB), and § 193 BGB moves an "
                               "end on Sat/Sun/holiday to the next working day.",
                          shift_citation="§ 193 BGB"),
        iso(21),
    )  # fmt: skip
    info, date_line = _layout("T", org, [*refs, ("Patientin", "Frida, Labrador")], d, den=True)
    letter = Letter(
        org=org, recipient=person, info=info, date_line=date_line,
        subject="Rechnung nach der Gebührenordnung für Tierärzte", salutation="Liebe Frau Musterlöss,",
        blocks=[
            P("danke, dass Sie mit Frida bei uns waren. Die Zahnsteinentfernung unter Narkose ist gut verlaufen, und Frida "
              "darf ab morgen wieder normal fressen. Für die Behandlung berechnen wir:"),
            table,
            P("Bitte überweisen Sie den Rechnungsbetrag innerhalb von drei Wochen ab Rechnungsdatum. Sie können auch bei "
              "Ihrem nächsten Besuch mit Karte zahlen."),
            P("Für die Kontrolle der Wundheilung melden Sie sich bitte telefonisch, wenn Frida nach einer Woche noch "
              "schlecht frisst.", size=9.4),
            Sign("Herzliche Grüße", ("Dr. Ilka Beispielmoräne und das Praxisteam",)),
        ],
        style=STYLES["T"], created=created(d), running_ref=f"Rechnung {refs[0][1]}",
    )  # fmt: skip
    cases.append(_case(
        t1, "invoice_relative", "T", letter,
        truth(kind="invoice", sender=org.name, document_date=d, references=refs, amounts=[total],
              items=[tag_plain(item, *PRIVATE_IDS)]),
        None, [de(d), "innerhalb von drei Wochen ab Rechnungsdatum", eur_plain(total)],
        notes="Three weeks end on a Saturday; § 193 BGB moves the payment day to Monday.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 5 — dunning_fixed (pay by an explicit date)
# ==================================================================================================


def _dunning_item(due: date, total: float, title: str) -> dict[str, Any]:
    assert all(law.is_working_day(due, land) for land in law.LAENDER)
    item = fixed_item(due=due, region=None, kind="payment", nature="payment", title=title, money=total,
                      rule="Payment date stated in the reminder.")  # fmt: skip
    return tag_plain(item, *PRIVATE_IDS)


def dunning_fixed() -> list[Case]:
    cases: list[Case] = []

    # S1 — letter Fri 18.12., pay by Fri 08.01. (+18).
    s1 = "dev2-dunning_fixed-S1"
    d = drawn(s1, SENDER_DAYS, on(-3))
    due = on(18)
    org = O.company("Abrechnungszentrum Beispielgeest GmbH", "Geestrand 6", "27432", "Beispielgeestdorf", monogram="AG",
                    accent=(40, 70, 110), style="band", tagline="Privatliquidation für Zahnarztpraxen",
                    phone="04761 555 28 28", email="forderung@az-beispielgeest.example",
                    hr="AG Beispielgeestdorf HRB 2828", account="5528280")  # fmt: skip
    person = Person("Theodor Beispielhorst", "Horstweg 15", "27432", "Beispielgeestdorf")
    refs = [("Rechnungsnummer", "ZP-26-44718"), ("Kundenkonto", "K-77015")]
    rows = [("Rechnung vom " + de(on(-49)) + " (Füllungstherapie)", 316.40), ("Mahngebühr", 5.00)]
    total = round(sum(v for _, v in rows), 2)
    item = check(_dunning_item(due, total, "Zahnarztrechnung bezahlen"), iso(18))
    info, date_line = _layout("S", org, refs, d)
    letter = Letter(
        org=org, recipient=person, info=info, date_line=date_line,
        subject="Zweite Zahlungserinnerung – Rechnung der Zahnarztpraxis Dr. Okafor-Lindqvist",
        salutation="Sehr geehrter Herr Beispielhorst,",
        blocks=[
            P("die Zahnarztpraxis Dr. Okafor-Lindqvist hat uns ihre Forderungen aus der Behandlung abgetreten. Wir haben "
              f"Ihnen die Rechnung am {de(on(-49))} geschickt und Sie am {de(on(-21))} an die Zahlung erinnert; einen "
              "Geldeingang konnten wir bis heute nicht verbuchen."),
            Table(rows=(*((label, eur_plain(v)) for label, v in rows), ("offen", eur_plain(total))),
                  header=("Forderung", "EUR"), value_width=30, bold_rows=(len(rows),), rule_before=(len(rows),)),
            P(f"Bitte überweisen Sie den offenen Betrag spätestens bis zum **{de(due)}** und geben Sie die "
              "Rechnungsnummer als Verwendungszweck an."),
            P("Haben Sie Fragen zur Behandlung oder zur Höhe der Rechnung, wenden Sie sich bitte direkt an die Praxis. "
              "Bleibt die Zahlung aus, beantragen wir ohne weitere Ankündigung einen gerichtlichen Mahnbescheid."),
            Sign("Mit freundlichen Grüßen", ("Abrechnungszentrum Beispielgeest GmbH", "Forderungsmanagement")),
        ],
        style=STYLES["S"], created=created(d),
    )  # fmt: skip
    cases.append(_case(
        s1, "dunning_fixed", "S", letter,
        truth(kind="dunning", sender=org.name, document_date=d, references=refs, amounts=[total], items=[item]),
        None, [de(d), de(due), eur_plain(total)],
    ))  # fmt: skip

    # T1 (photo) — letter Sat 19.12., pay by Tue 05.01. (+15), written out with its weekday and month; the same sentence
    # asks for a new direct-debit mandate "bis dahin", so the mandate is due the same Tue 05.01. (+15).
    t1 = "dev2-dunning_fixed-T1"
    d = drawn(t1, SENDER_DAYS, on(-2))
    due = on(15)
    org = O.company("Musikschule Musterwarft e.V.", "Deichstraße 2", "25761", "Musterwarftsiel", monogram="MW",
                    accent=(110, 40, 100), style="logo", tagline="Instrumentalunterricht · Chor · Früherziehung",
                    phone="04841 555 90 30", email="verwaltung@musikschule-musterwarft.example", account="5590300")  # fmt: skip
    person = Person("Mareike Musterkamm", "Kammweg 4", "25761", "Musterwarftsiel")
    refs = [("Schülernummer", "MS-1182")]
    rows = [("Unterrichtsgebühr November", 58.00), ("Unterrichtsgebühr Dezember", 58.00),
            ("Bankgebühr für die Rücklastschrift", 3.80)]  # fmt: skip
    total = round(sum(v for _, v in rows), 2)
    item = check(_dunning_item(due, total, "Unterrichtsgebühren nachzahlen"), iso(15))
    mandate = check(
        fixed_item(due=due, region=None, kind="task", nature="declaration", title="Neues Lastschriftmandat schicken",
                   rule="Date stated in the reminder for sending a new SEPA direct-debit mandate (the same day as the "
                        "payment: 'bis dahin')."),
        iso(15),
    )  # fmt: skip
    info, date_line = _layout("T", org, refs, d)
    letter = Letter(
        org=org, recipient=person, info=info, date_line=date_line,
        subject="Offene Unterrichtsgebühren für Ihren Sohn Jasper", salutation="Liebe Frau Musterkamm,",
        blocks=[
            P("für den Gitarrenunterricht Ihres Sohnes Jasper fehlen uns noch die Gebühren für November und Dezember. Wir "
              "konnten sie nicht einziehen, weil das angegebene Konto inzwischen aufgelöst ist."),
            Table(rows=(*((label, eur_plain(v)) for label, v in rows), ("Summe", eur_plain(total))),
                  header=("Noch offen", "EUR"), value_width=30, bold_rows=(len(rows),), rule_before=(len(rows),)),
            P(f"Bitte gleichen Sie den Betrag bis **{de_long_weekday(due)}** aus und schicken Sie uns bis dahin ein "
              "neues Lastschriftmandat, damit der Unterricht im neuen Jahr ohne Unterbrechung weitergehen kann."),
            Sign("Mit musikalischen Grüßen", ("Ihre Musikschulverwaltung",)),
        ],
        style=STYLES["T"], created=created(d),
    )  # fmt: skip
    cases.append(_case(
        t1, "dunning_fixed", "T", letter,
        truth(kind="dunning", sender=org.name, document_date=d, references=refs, amounts=[total],
              items=[item, tag_plain(mandate, *PRIVATE_IDS)]),
        None, [de(d), de_long_weekday(due), "neues Lastschriftmandat", eur_plain(total)], photo=True,
        notes="One date covers both requests: the payment and, 'bis dahin', a new direct-debit mandate.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 6 — appointment
# ==================================================================================================


def appointment() -> list[Case]:
    cases: list[Case] = []

    # S1 (photo) — chimney inspection: letter Tue 15.12., visit Tue 12.01. (+22) between 08:00 and 12:00 (f41).
    s1 = "dev2-appointment-S1"
    d = drawn(s1, SENDER_DAYS, on(-6))
    when = on(22)
    org = O.company("Bezirksschornsteinfegerin Femke Beispielflöz", "Kaminstraße 9", "31162", "Beispielflözhausen",
                    monogram="FB", accent=(35, 35, 40), style="band",
                    tagline="Bevollmächtigte Bezirksschornsteinfegerin · Kehrbezirk Beispielflözhausen III",
                    phone="05121 555 47 70", email="kehrbezirk3@beispielfloez.example", account="5547700")  # fmt: skip
    person = Person("Ansgar Beispielsattel", "Sattelgasse 11", "31162", "Beispielflözhausen")
    refs = [("Kehrbuch-Nr.", "KB3-0417")]
    item = check(
        fixed_item(due=when, region=None, kind="appointment", nature="appointment", title="Feuerstättenschau",
                   time="08:00", rule="Appointment set by the sender as a span of hours; appointments are never shifted.",
                   appointment=True),
        iso(22),
    )  # fmt: skip
    slot = f"{de_weekday(when)}, zwischen 08:00 und 12:00 Uhr"
    info, date_line = _layout("S", org, refs, d)
    letter = Letter(
        org=org, recipient=person, info=info, date_line=date_line, subject="Ankündigung der Feuerstättenschau",
        salutation="Sehr geehrter Herr Beispielsattel,",
        blocks=[
            P("als bevollmächtigte Bezirksschornsteinfegerin besichtige ich zweimal in sieben Jahren alle Feuerstätten in "
              "Ihrem Haus und prüfe, ob sie betriebs- und brandsicher sind (§ 14 Schornsteinfeger-Handwerksgesetz). Für "
              "Ihr Haus habe ich diesen Termin vorgesehen:"),
            Box((slot, "Gasheizung im Keller, Kaminofen im Wohnzimmer", "Dauer etwa 30 Minuten")),
            P("Bitte sorgen Sie dafür, dass ich alle Räume mit Feuerstätten, den Dachboden und die Reinigungsöffnungen "
              "des Schornsteins erreichen kann. Sind Sie an diesem Vormittag nicht zu Hause, darf auch eine Person Ihres "
              "Vertrauens öffnen."),
            P("Passt Ihnen der Termin nicht, rufen Sie mich bitte an; wir finden dann einen anderen Tag. Die Gebühr "
              "richtet sich nach der Kehr- und Überprüfungsgebührenordnung, die Rechnung erhalten Sie nach der Schau."),
            Sign("Mit freundlichen Grüßen", ("Femke Beispielflöz", "Schornsteinfegermeisterin")),
        ],
        style=STYLES["S"], created=created(d),
    )  # fmt: skip
    cases.append(_case(
        s1, "appointment", "S", letter,
        truth(kind="appointment", sender=org.name, document_date=d, references=refs, amounts=[],
              items=[with_conventions(item, ["c01", "f41"])]),
        None, [de(d), slot], photo=True,
        notes="A visit announced as a span of hours: the label is the day and the span's first hour (f41).",
    ))  # fmt: skip

    # T1 — NI, school-entry examination: letter Tue 15.12., appointment Thu 14.01. (+24), 09:20.
    t1 = "dev2-appointment-T1"
    d = drawn(t1, OFFICE_DAYS, on(-6))
    when = on(24)
    org = authority("Landkreis Musterkolk", "Kreishausplatz 1", "26169", "Musterkolkstedt", "NI",
                    ("Land Niedersachsen · Landkreis Musterkolk", "Gesundheitsamt – Kinder- und Jugendärztlicher Dienst"),
                    phone="04491 555 53-0", email="kjgd@lk-musterkolk.example", blz="28050100", account="5300200",
                    accent=(0, 90, 70))  # fmt: skip
    person = Person("Svenja Musterwatt", "Wattweg 5", "26169", "Musterkolkstedt")
    refs = [("Aktenzeichen", f"53.2-SEU-{FINAL_DAY.year + 1}/0412")]
    item = check(
        fixed_item(due=when, region="NI", kind="appointment", nature="appointment",
                   title="Schuleingangsuntersuchung für Ida", time="09:20",
                   rule="Appointment set by the sender; appointments are never shifted.", appointment=True),
        iso(24),
    )  # fmt: skip
    slot = f"{de_weekday(when)}, 09:20 Uhr"
    info, date_line = _layout("T", org, refs, d)
    letter = Letter(
        org=org, recipient=person, info=info, date_line=date_line,
        subject="Einladung zur Schuleingangsuntersuchung für Ida Musterwatt", salutation="Sehr geehrte Frau Musterwatt,",
        blocks=[
            P(f"Ihre Tochter Ida wird im Sommer {FINAL_DAY.year + 1} schulpflichtig. Vor der Einschulung untersucht der "
              "Kinder- und Jugendärztliche Dienst alle Kinder; die Teilnahme ist nach dem Niedersächsischen Schulgesetz "
              "Pflicht. Für Ida haben wir folgenden Termin reserviert:"),
            Box((slot, f"{org.name}, {org.street}, Erdgeschoss, Raum E 07", "Dauer: etwa eine Stunde")),
            P("Bringen Sie bitte das gelbe Kinderuntersuchungsheft, den Impfausweis und, falls Ida eine trägt, ihre Brille "
              "mit. Den beiliegenden Fragebogen füllen Sie zu Hause aus und geben ihn beim Termin ab."),
            P("Ist Ida an dem Tag krank, sagen Sie bitte telefonisch ab; Sie erhalten dann einen neuen Termin."),
            Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Dr. Hinrichs, Fachärztin für Kinder- und Jugendmedizin")),
        ],
        style=STYLES["T"], created=created(d),
    )  # fmt: skip
    cases.append(_case(
        t1, "appointment", "T", letter,
        truth(kind="appointment", sender=org.name, document_date=d, references=refs, amounts=[],
              items=[with_conventions(item, ["c01"])]),
        "NI", [de(d), slot],
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 7 — fine_bussgeld (OWiG: Einspruch two weeks after Zustellung, § 67 OWiG, § 43 StPO)
# ==================================================================================================


def _fine_days(case_id: str, letter: date, served: date) -> tuple[date, date]:
    """The Bescheid's date (Tue–Fri) and its Zustellung (a later day up to ``TODAY``, no Sunday, from ``FIRST_SERVICE``),
    drawn in that order."""
    rng = rng_for(SPLIT, case_id)
    d = rng.choice(OFFICE_DAYS)
    later = [d + timedelta(days=k) for k in range(1, (TODAY - d).days + 1)]
    s = rng.choice([day for day in later if day.weekday() != 6 and day >= FIRST_SERVICE])
    assert (d, s) == (letter, served), (case_id, d, s)
    return d, s


def _fine_items(served: date, region: str, hand: str, total: float) -> tuple[dict[str, Any], dict[str, Any]]:
    objection = check(
        event_period_item(
            event=served, amount=2, unit="weeks", region=region, kind="deadline", nature="objection",
            title="Einspruchsfrist Bußgeldbescheid", anchor="explicit_date",
            rule="Einspruch against a Bußgeldbescheid: two weeks after Zustellung (§ 67 Abs. 1 OWiG); Zustellung by "
                 "Postzustellungsurkunde on the day noted on the envelope (§ 180 ZPO); computation § 43 StPO i.V.m. § 46 "
                 "Abs. 1 OWiG.",
            shift_citation="§ 43 Abs. 2 StPO i.V.m. § 46 Abs. 1 OWiG",
        ),
        hand,
    )  # fmt: skip
    payment = undated_item(
        kind="payment", nature="payment", title="Geldbuße und Kosten zahlen", amount=total,
        spec=spec("relative", anchor="explicit_date", amount=2, unit="weeks", shift=True),
        derivation="Payable two weeks after the Bußgeldbescheid becomes final (Rechtskraft); the date depends on whether "
                   "an Einspruch is filed, so it is not date-scored.",
    )  # fmt: skip
    return tag_fine(objection), with_conventions(payment, ["c10"], [])


def _fine_table(fine: float) -> tuple[Table, float]:
    fee, costs = 28.50, 3.50
    total = round(fine + fee + costs, 2)
    table = Table(rows=(("Geldbuße", eur_plain(fine)), ("Gebühr (§ 107 Abs. 1 OWiG)", eur_plain(fee)),
                        ("Auslagen (§ 107 Abs. 3 OWiG)", eur_plain(costs)), ("zu zahlen insgesamt", eur_plain(total))),
                  header=("Betrag", "Euro"), bold_rows=(3,), rule_before=(3,), value_width=30)  # fmt: skip
    return table, total


def fine_bussgeld() -> list[Case]:
    cases: list[Case] = []

    # S1 — NW, traffic: Bescheid Tue 15.12., served Thu 17.12. → two weeks → Thu 31.12. (+10), Silvester, a working day
    # (f02).
    s1 = "dev2-fine_bussgeld-S1"
    d, served = _fine_days(s1, on(-6), on(-4))
    org = authority("Kreis Beispielhalde", "Haldenring 1", "59581", "Beispielhaldern", "NW",
                    ("Land Nordrhein-Westfalen · Kreis Beispielhalde", "Straßenverkehrsamt – Bußgeldstelle"),
                    phone="02922 555 36-0", email="bussgeldstelle@kreis-beispielhalde.example", blz="41650001",
                    account="3600400", bank="Sparkasse Muster-Hellweg", style="logo", monogram="KB", accent=(0, 100, 60))  # fmt: skip
    person = Person("Benedikt Beispielfels", "Felsenkeller 3", "59581", "Beispielhaldern")
    az, plate = "61.2-OWi-26/118 402", "BHL-BF 512"
    fine = 160.0
    table, total = _fine_table(fine)
    objection, payment = _fine_items(served, "NW", iso(10), total)
    refs = [("Aktenzeichen", az), ("Kennzeichen", plate)]
    letter = Letter(
        org=org, recipient=person, info=[("Datum", de(d)), *refs], subject="Bußgeldbescheid",
        subject_extra=("wegen einer Verkehrsordnungswidrigkeit nach § 24 StVG",),
        blocks=[
            P(f"Ihnen wird vorgeworfen, am {de(on(-41))} um 16:42 Uhr auf der BAB 44 in Fahrtrichtung Musterkassel, "
              f"km 63,4, als Führer des Personenkraftwagens {plate} folgende Ordnungswidrigkeit begangen zu haben:"),
            P("Sie hielten bei einer Geschwindigkeit von 112 km/h zum vorausfahrenden Fahrzeug einen Abstand von nur "
              "21 m ein; das ist weniger als drei Zehntel des halben Tachowertes."),
            P("Beweismittel: Videoabstandsmessung mit Lichtbild, Messprotokoll, Zeuge PHK Brauckmann. Angewandte "
              "Vorschriften: § 4 Abs. 1 Satz 1, § 49 StVO; § 24 Abs. 1, 3 Nr. 5 StVG; 12.6.2 BKat.", size=8.4),
            table,
            P("Der Verstoß wird mit einem Punkt im Fahreignungsregister eingetragen. Zahlen Sie den Gesamtbetrag erst, "
              "wenn der Bescheid rechtskräftig ist, und dann innerhalb von zwei Wochen unter Angabe des Aktenzeichens."),
            H("Rechtsbehelfsbelehrung", size=9.6),
            P("Dieser Bescheid wird rechtskräftig und vollstreckbar, wenn Sie nicht innerhalb von zwei Wochen nach seiner "
              f"Zustellung Einspruch einlegen. Den Einspruch richten Sie schriftlich oder zur Niederschrift an den "
              f"{org.name}, {org.street}, {org.postcode} {org.city}.", size=8.7),
            P("Nach einem Einspruch prüfen wir den Vorwurf erneut und geben die Sache gegebenenfalls über die "
              "Staatsanwaltschaft an das Amtsgericht ab. Das Gericht ist an diesen Bescheid nicht gebunden.", size=8.7),
            Envelope(sender=org.name, recipient=person, reference=az, note=f"Zugestellt am {de(served)}", initials="Kl."),
        ],
        style=STYLES["S"], created=created(d), running_ref=f"Az. {az}",
    )  # fmt: skip
    cases.append(_case(
        s1, "fine_bussgeld", "S", letter,
        truth(kind="fine", sender=org.name, document_date=d, references=refs, amounts=[total, fine],
              remedy="einspruch", items=[objection], optional_items=[payment]),
        "NW", [de(d), "innerhalb von zwei Wochen nach seiner Zustellung Einspruch", de(served), az],
        notes="The Zustellung day is noted on the envelope (page 2). The two weeks end on 31 December, a working day (f02).",
    ))  # fmt: skip

    # T1 — BB, waste dumped in a wood: Bescheid Fri 18.12., served Sat 19.12. → two weeks → Sat 02.01. → § 43 Abs. 2
    # StPO → Mon 04.01. (+14).
    t1 = "dev2-fine_bussgeld-T1"
    d, served = _fine_days(t1, on(-3), on(-2))
    org = authority("Amt Musterdüne", "Kiefernallee 12", "15913", "Musterdünow", "BB",
                    ("Land Brandenburg · Amt Musterdüne", "Ordnungsamt – Bußgeldsachen"), phone="035471 555 18-0",
                    email="ordnungsamt@amt-musterduene.example", blz="16050000", account="1800700",
                    bank="Sparkasse Muster-Spreewald", accent=(150, 25, 35))  # fmt: skip
    person = Person("Ronja Beispielbruch", "Am Steinbruch 7", "15913", "Musterdünow")
    az = "OA 32-BG 0461/26"
    fine = 350.0
    table, total = _fine_table(fine)
    objection, payment = _fine_items(served, "BB", iso(14), total)
    refs = [("Aktenzeichen", az)]
    tat = on(-53)
    letter = Letter(
        org=org, recipient=person, info=list(refs), subject="Bußgeldbescheid",
        subject_extra=("wegen unerlaubter Ablagerung von Abfällen",), date_line=f"{org.city}, {de(d)}",
        blocks=[
            P("Gegen Sie wird wegen der folgenden Ordnungswidrigkeit eine Geldbuße festgesetzt."),
            Table(rows=(("Tatzeit", f"{de(tat)}, gegen 19:30 Uhr"),
                        ("Tatort", "Waldweg zwischen Musterdünow und Kieferngrund, Flur 3"),
                        ("Vorwurf", "Ablagerung von Sperrmüll und Bauabfällen außerhalb einer Anlage")),
                  header=("Zur Tat", ""), value_width=112, value_align="L", size=8.6),
            P("Sie haben zwei Matratzen, einen zerlegten Kleiderschrank und drei Säcke mit Renovierungsabfällen am "
              "Waldrand abgeladen. Ein Anwohner hat Ihr Fahrzeug beobachtet, und in einem der Säcke lag eine an Sie "
              "adressierte Rechnung. Zu dem Vorwurf haben Sie sich im Anhörungsverfahren nicht geäußert."),
            P("Rechtsgrundlagen: § 28 Abs. 1 Satz 1, § 69 Abs. 1 Nr. 2 KrWG; § 17 OWiG.", size=8.4),
            table,
            P("Die Kosten der Beseitigung setzen wir mit einem eigenen Bescheid fest. Den Gesamtbetrag zahlen Sie nach "
              "Eintritt der Rechtskraft binnen zwei Wochen; geben Sie dabei das Aktenzeichen an."),
            H("Rechtsbehelfsbelehrung", size=9.6),
            P(f"Gegen diesen Bescheid können Sie binnen zwei Wochen ab Zustellung Einspruch erheben. Der Einspruch ist "
              f"{bei(org.name)} schriftlich oder zur Niederschrift einzulegen; eine einfache E-Mail genügt dafür nicht.",
              size=8.7),
            Envelope(sender=org.name, recipient=person, reference=az, note=f"zugestellt am {de(served)}", initials="Sz."),
        ],
        style=STYLES["T"], created=created(d), running_ref=f"Az. {az}",
    )  # fmt: skip
    cases.append(_case(
        t1, "fine_bussgeld", "T", letter,
        truth(kind="fine", sender=org.name, document_date=d, references=refs, amounts=[total, fine],
              remedy="einspruch", items=[objection], optional_items=[payment]),
        "BB", [de(d), "binnen zwei Wochen ab Zustellung Einspruch", de(served), az],
        notes="Served on a Saturday (envelope, page 2); the two weeks end on a Saturday and move to Monday.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 8 — contract_confirmation (secondary metric: current term end and cancel-by)
# ==================================================================================================


def contract_confirmation() -> list[Case]:
    cases: list[Case] = []

    # S1 — mobile contract made in a shop, § 56 TKG: 24 months from Fri 18.12. → Sun 17.12. two years on (+727); one
    # month's notice → Fri 17.11. that year (+697). The term fits into 24 months from conclusion (c21).
    s1 = "dev2-contract_confirmation-S1"
    concluded = drawn(s1, SENDER_DAYS, on(-3))
    start = concluded
    org = O.company("Funkwelle Beispieltuff Mobil GmbH", "Sendemastweg 4", "99423", "Beispieltuffstadt", monogram="FT",
                    accent=(130, 0, 80), style="band", tagline="Mobilfunk · Datentarife · Shops in der Region",
                    phone="0800 555 38 38", email="vertrag@funkwelle-beispieltuff.example",
                    hr="AG Beispieltuffstadt HRB 3838", account="5538380")  # fmt: skip
    person = Person("Emil Musterquarz", "Quarzgasse 1", "99423", "Beispieltuffstadt")
    contract = _contract_truth(category="mobile", regime="tkg56", party_kind="telecom", concluded=concluded, start=start,
                               initial=24, renewal="indefinite, cancellable any time with 1 month notice", notice=1,
                               notice_unit="months", today=TODAY, price=24.99, interval="monthly",
                               citations="Telecom contract with a consumer: § 56 Abs. 1, 3 TKG (initial term at most 24 "
                                         "months, then one month's notice).")  # fmt: skip
    assert (contract["expected_current_term_end"], contract["expected_cancel_by"]) == (iso(727), iso(697))
    refs = [("Kundennummer", "FT-7 204 551"), ("Rufnummer", "0151 555 72 04")]
    info, date_line = _layout("S", org, refs, concluded)
    letter = Letter(
        org=org, recipient=person, info=info, date_line=date_line,
        subject="Ihre Vertragsbestätigung – Tarif „Beispieltuff Allnet 20“", salutation="Hallo Herr Musterquarz,",
        blocks=[
            P("vielen Dank für Ihren Besuch in unserem Shop am Marktplatz. Wie besprochen haben wir Ihre SIM-Karte heute "
              f"freigeschaltet; Ihr Vertrag beginnt damit am {de(start)}."),
            Table(rows=(("Tarif", "Beispieltuff Allnet 20 (20 GB, Telefon-Flat)"), ("Vertragsbeginn", de(start)),
                        ("Mindestlaufzeit", "24 Monate"),
                        ("Kündigungsfrist", "1 Monat zum Ende der Mindestlaufzeit"),
                        ("Danach", "unbefristet, jederzeit mit 1 Monat Frist kündbar"),
                        ("Monatlicher Grundpreis", "24,99 €"), ("Einmaliger Anschlusspreis", "39,99 €")),
                  header=("Ihr Vertrag", ""), value_width=104, value_align="L"),
            P("Die Vertragszusammenfassung und unsere Allgemeinen Geschäftsbedingungen haben Sie im Shop erhalten. "
              "Kündigen können Sie in Textform oder über den Kündigungsbutton in Ihrem Kundenkonto."),
            Sign("Viele Grüße", ("Ihr Team von Funkwelle Beispieltuff",)),
        ],
        style=STYLES["S"], created=created(concluded),
    )  # fmt: skip
    cases.append(_case(
        s1, "contract_confirmation", "S", letter,
        truth(kind="contract", sender=org.name, document_date=concluded, references=refs, amounts=[24.99, 39.99],
              items=[], contract=tag_contract(contract, "tkg56")),
        None, [de(concluded), "1 Monat zum Ende der Mindestlaufzeit", "24,99 €"],
    ))  # fmt: skip

    # T1 — motor insurance, § 11 VVG: one year from Fri 01.01. → Fri 31.12. that year (+375); one month's notice →
    # Tue 30.11. (+344).
    t1 = "dev2-contract_confirmation-T1"
    concluded = drawn(t1, SENDER_DAYS, on(-6))
    start = date(FINAL_DAY.year + 1, 1, 1)
    org = O.company("Musterklamm Kraftfahrt-Versicherung AG", "Policenring 7", "70173", "Musterklammstadt",
                    monogram="MK", accent=(0, 60, 110), style="logo", tagline="Kfz-Haftpflicht · Teilkasko · Vollkasko",
                    phone="0711 555 40 40", email="kfz@musterklamm-versicherung.example",
                    hr="AG Musterklammstadt HRB 40 404", account="5540404")  # fmt: skip
    person = Person("Leonie Beispielgneis", "Gneisstraße 18", "70173", "Musterklammstadt")
    contract = _contract_truth(category="insurance", regime="vvg11", party_kind="insurer", concluded=concluded,
                               start=start, initial=12,
                               renewal="renews by 1 year unless cancelled 1 month before the end of the insurance year",
                               notice=1, notice_unit="months", today=TODAY, price=487.20, interval="yearly",
                               citations="Insurance contract: § 11 VVG (yearly renewal, notice as written, max. 3 "
                                         "months).")  # fmt: skip
    assert (contract["expected_current_term_end"], contract["expected_cancel_by"]) == (iso(375), iso(344))
    expiry = date.fromisoformat(contract["expected_current_term_end"])
    refs = [("Versicherungsschein-Nr.", "KR-27-118 4402"), ("Kennzeichen", "MK-LB 188")]
    info, date_line = _layout("T", org, refs, concluded)
    letter = Letter(
        org=org, recipient=person, info=info, date_line=date_line,
        subject="Versicherungsschein für Ihre Kraftfahrtversicherung", salutation="Sehr geehrte Frau Beispielgneis,",
        blocks=[
            P("vielen Dank für Ihr Vertrauen. Wir haben Ihren Antrag angenommen und versichern Ihr Fahrzeug zu diesen "
              "Bedingungen:"),
            Table(rows=(("Fahrzeug", f"Kleinwagen, Erstzulassung {FINAL_DAY.year - 7}, Kennzeichen MK-LB 188"),
                        ("Versicherungsbeginn", f"{de(start)}, 0:00 Uhr"), ("Ablauf", f"{de(expiry)}, 24:00 Uhr"),
                        ("Umfang", "Haftpflicht, Teilkasko mit 150 € Selbstbeteiligung"),
                        ("Jahresbeitrag", "487,20 €")),
                  header=("Versicherungsschein", ""), value_width=104, value_align="L"),
            P("Der Vertrag verlängert sich jeweils um ein weiteres Jahr, wenn er nicht spätestens einen Monat vor dem "
              "Ablauf gekündigt wird. Die Kündigung muss uns in Textform erreichen."),
            P("Den Jahresbeitrag ziehen wir per Lastschrift ein; Sie müssen nichts überweisen. Bitte bewahren Sie diesen "
              "Versicherungsschein zusammen mit den Versicherungsbedingungen auf."),
            Sign("Mit freundlichen Grüßen", ("Musterklamm Kraftfahrt-Versicherung AG", "Vertragsservice")),
        ],
        style=STYLES["T"], created=created(concluded),
    )  # fmt: skip
    cases.append(_case(
        t1, "contract_confirmation", "T", letter,
        truth(kind="insurance", sender=org.name, document_date=concluded, references=refs, amounts=[487.20], items=[],
              contract=tag_contract(contract, "vvg11")),
        None, [de(concluded), "spätestens einen Monat vor dem Ablauf gekündigt wird", "487,20 €"],
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 9 — price_increase (special-cancellation window; items optional, headline unaffected)
# ==================================================================================================


def _price_case(case_id: str, variant: str, org: Org, person: Person, salutation: str, letter_date: date,
                effective: date, regime: str, old: float, new: float, subject: str, refs: list[tuple[str, str]],
                blocks: list[Block], key: list[str], category: str) -> Case:  # fmt: skip
    cancel_by = effective - timedelta(days=1)
    three = law.add_months(letter_date, 3)
    if regime == "enwg41_5":
        assert (
            law.add_months(letter_date, 1) <= effective
        )  # a household is told at least a month ahead (§ 41 Abs. 5 EnWG)
        why = (f"Effective {fmt(effective)}. § 41 Abs. 5 EnWG: the customer may cancel without notice with effect from "
               f"the change; the cancellation must reach the supplier before the new price applies, i.e. by "
               f"{fmt(cancel_by)}. No § 193 shift.")  # fmt: skip
        moved = law.shift_to_working_day(cancel_by, None, law.Derivation(), "§ 193 BGB")
        optional = [with_conventions(
            undated_item(kind="deadline", nature="notice", title="Sonderkündigung vor Inkrafttreten der Preisänderung",
                         spec=spec("fixed", anchor="explicit_date", date_=cancel_by, shift=False), derivation=why,
                         expected_due=cancel_by.isoformat()),
            ["c10", "c22"], [moved] if moved != cancel_by else [],
        )]  # fmt: skip
    else:
        assert (
            law.add_months(letter_date, 1) <= effective <= law.add_months(letter_date, 2)
        )  # § 57 Abs. 2 TKG
        why = (f"Effective {fmt(effective)}. § 57 Abs. 1 S. 2 TKG: special cancellation within three months of receipt "
               f"of the notice; to avoid ever paying the new price it must be received before the change takes effect, "
               f"i.e. by {fmt(cancel_by)}. From the letter date the three-month window would end on {three.isoformat()} "
               "at the earliest.")  # fmt: skip
        # § 57 Abs. 1 S. 2 TKG counts three months from the day the notice reaches the customer; a private sender's letter
        # has no deemed delivery and names no day of receipt, and the reading day is none (c13): no date follows (c11).
        optional = [undated_item(
            kind="deadline", nature="notice", title="Sonderkündigung wegen der Preisänderung",
            spec=spec("relative", anchor="receipt", amount=3, unit="months", shift=True),
            derivation=f"Effective {fmt(effective)}. § 57 Abs. 1 S. 2 TKG: the special cancellation may be declared within "
            "three months of the day the notice reaches the customer. The letter names no day of receipt, and a private "
            "company's letter carries no deemed-delivery rule (§ 130 Abs. 1 BGB); the reading day is not a receipt day. "
            f"The day before the change ({fmt(cancel_by)}) only avoids the new price: a cancellation declared later within "
            "the three months still ends the contract, no earlier than the change (§ 57 Abs. 1 S. 3 TKG). Had the notice "
            f"arrived on its own date, the window would end on {fmt(three)} at the earliest. No date can be computed.",
        )]  # fmt: skip
    change = {
        "type": "price_increase",
        "category": category,
        "effective_date": effective.isoformat(),
        "old_amount": old,
        "new_amount": new,
        "cost_interval": "monthly",
        "extra_cost_per_year": round((new - old) * 12, 2),
        "special_cancellation": {
            "basis": "§ 41 Abs. 5 EnWG" if regime == "enwg41_5" else "§ 57 Abs. 1 TKG",
            "cancel_by_to_avoid_new_price": cancel_by.isoformat(),
            "window_end": cancel_by.isoformat() if regime == "enwg41_5" else None,
            "window_end_if_received_on_letter_date": None if regime == "enwg41_5" else three.isoformat(),
            "derivation": why,
        },
    }
    info, date_line = _layout(variant, org, refs, letter_date, "Mitteilung vom")
    letter = Letter(org=org, recipient=person, subject=subject, salutation=salutation, info=info, date_line=date_line,
                    blocks=[*blocks, Sign("Mit freundlichen Grüßen", (org.name,))], style=STYLES[variant],
                    created=created(letter_date))  # fmt: skip
    return _case(
        case_id, "price_increase", variant, letter,
        truth(kind="price_increase", sender=org.name, document_date=letter_date, references=refs, amounts=[old, new],
              items=[], optional_items=optional, price_change=change),
        None, [de(letter_date), de(effective), *key],
    )  # fmt: skip


def price_increase() -> list[Case]:
    cases: list[Case] = []

    # S1 — gas, § 41 Abs. 5 EnWG: letter Thu 17.12., new prices from Mon 01.02.; cancel before, by Sun 31.01. (c22: it
    # stays on the Sunday; moved, Mon 01.02.).
    s1 = "dev2-price_increase-S1"
    d = drawn(s1, SENDER_DAYS, on(-4))
    eff = date(FINAL_DAY.year + 1, 2, 1)
    org = O.company("Erdgas Beispielsenke GmbH", "Leitungsgraben 3", "06628", "Beispielsenkenau", monogram="EB",
                    accent=(0, 80, 120), style="minimal", tagline="Erdgas für Haushalte und Gewerbe",
                    phone="0800 555 64 00", email="kundenservice@erdgas-beispielsenke.example", account="5564000")  # fmt: skip
    person = Person("Hartmut Musterbasalt", "Basaltweg 8", "06628", "Beispielsenkenau")
    cases.append(_price_case(
        s1, "S", org, person, "Sehr geehrter Herr Musterbasalt,", d, eff, "enwg41_5", 96.00, 109.00,
        f"Neue Preise für Ihre Erdgasversorgung ab {de(eff)}",
        [("Kundennummer", "EB-30 118 274"), ("Zählernummer", "1 ESY 1160 4471 22")],
        [P("die Kosten für den Einkauf von Erdgas und die Entgelte für die Nutzung der Gasnetze sind gestiegen. Wie Ihr "
           "Vertrag es vorsieht, passen wir deshalb die Preise Ihres Tarifs „Senke Gas Klassik“ an:"),
         Table(rows=(("Arbeitspreis", "10,48 ct/kWh → 11,92 ct/kWh"), ("Grundpreis", "12,90 € → 14,40 € im Monat"),
                     ("Ihr monatlicher Abschlag", "96,00 € → 109,00 €")),
               header=("Preisbestandteil", "bisher → neu"), value_width=62),
         P(f"Die neuen Preise gelten ab dem {de(eff)}. Den Verbrauch bis zu diesem Tag rechnen wir mit der nächsten "
           "Jahresabrechnung noch zu den bisherigen Preisen ab."),
         P(f"Sie müssen die Preisänderung nicht hinnehmen: Sie können den Vertrag ohne Einhaltung einer Kündigungsfrist "
           f"zum {de(eff)} kündigen. Damit die Kündigung zu diesem Tag wirkt, muss sie uns vorher in Textform zugehen. "
           "Kosten entstehen Ihnen dadurch nicht.")],
        ["ohne Einhaltung einer Kündigungsfrist"], "energy",
    ))  # fmt: skip

    # T1 — DSL, § 57 Abs. 1 TKG: letter Wed 16.12., new price from Mon 01.02.; three months from receipt (from the
    # letter's date: Tue 16.03.).
    t1 = "dev2-price_increase-T1"
    d = drawn(t1, SENDER_DAYS, on(-5))
    eff = date(FINAL_DAY.year + 1, 2, 1)
    org = O.company("Breitband Musterkerbtal GmbH", "Glasfaserring 2", "35794", "Musterkerbtal", monogram="BK",
                    accent=(0, 90, 140), style="logo", tagline="DSL · Glasfaser · Festnetz", phone="0800 555 19 19",
                    email="service@breitband-musterkerbtal.example", account="5519190")  # fmt: skip
    person = Person("Carla Beispielschiefer", "Schieferweg 3", "35794", "Musterkerbtal")
    cases.append(_price_case(
        t1, "T", org, person, "Sehr geehrte Frau Beispielschiefer,", d, eff, "tkg57", 39.99, 42.99,
        "Information über eine Vertragsänderung: Preis Ihres Tarifs „DSL 100“", [("Kundennummer", "BK-662 0418")],
        [P(f"ab dem {de(eff)} berechnen wir für Ihren Tarif „DSL 100“ monatlich **42,99 €** statt bisher 39,99 €. "
           "Leistung, Laufzeit und alle übrigen Vertragsbedingungen bleiben unverändert."),
         P("Grund dafür sind gestiegene Kosten für den Betrieb und die Wartung unseres Netzes, vor allem für Energie und "
           "für Leistungen anderer Netzbetreiber, die wir einkaufen."),
         H("Ihr Recht zur Kündigung", size=9.8),
         P("Weil die Änderung nicht ausschließlich zu Ihrem Vorteil ist, dürfen Sie den Vertrag ohne Einhaltung einer "
           "Kündigungsfrist und ohne Kosten kündigen. Das Kündigungsrecht besteht drei Monate lang ab dem Zeitpunkt, zu "
           "dem Ihnen diese Mitteilung zugeht. Der Vertrag endet dann frühestens mit dem Tag, an dem der neue Preis gilt.")],
        ["Das Kündigungsrecht besteht drei Monate lang"], "internet",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 10 — english_letter
# ==================================================================================================


def english_letter() -> list[Case]:
    cases: list[Case] = []

    # S1 — international school, American date: agreement back by Fri January 15 (+25).
    s1 = "dev2-english_letter-S1"
    when = drawn(s1, OFFICE_DAYS, on(-4))
    due = on(25)
    org = no_bank(O.company("Beispielgrotte International School gGmbH", "Höhlenweg 20", "85521", "Beispielgrotten",
                            monogram="BI", accent=(20, 50, 110), style="band", tagline="Admissions & Enrollment Office",
                            phone="+49 89 555 3030", email="admissions@bis-beispielgrotte.example", account="5530300"))  # fmt: skip
    person = Person("Grace Kettleby", "Tropfsteinstraße 5", "85521", "Beispielgrotten", country="Germany")
    school_year = f"{FINAL_DAY.year + 1}–{(FINAL_DAY.year + 2) % 100:02d}"
    refs = [("Student ID", "BIS-2291-G4")]
    item = check(
        fixed_item(due=due, region=None, kind="deadline", nature="declaration",
                   title="Return the signed re-enrollment agreement", rule="Fixed date stated in the letter."),
        iso(25),
    )  # fmt: skip
    letter = Letter(
        org=org, recipient=person, info=[("Date", en_us(when)), *refs],
        subject=f"Re-enrollment for the {school_year} school year", salutation="Dear Ms. Kettleby:",
        blocks=[
            P("We hope Oliver has enjoyed his first months in Grade 4. Re-enrollment for the coming school year is now "
              "open, and we would like to confirm his place before we offer the remaining seats to families on our "
              "waitlist."),
            P(f"Please sign the enclosed re-enrollment agreement and return it to the Admissions Office **no later than "
              f"{en_us(due)}**. You may hand it in at reception or upload a scanned copy to the parent portal."),
            P("Agreements that reach us after that date can only be accepted if a place is still free. The tuition "
              "schedule and the invoice for the enrollment deposit will follow in February."),
            Sign("Sincerely,", ("Admissions & Enrollment Office",)),
        ],
        style=EN_STYLES["S"], created=created(when), lang="en",
    )  # fmt: skip
    cases.append(_case(
        s1, "english_letter", "S", letter,
        truth(kind="other", sender=org.name, document_date=when, references=refs, amounts=[],
              items=[tag_plain(item, *PRIVATE_IDS)], lang="en"),
        None, [en_us(when), en_us(due)],
    ))  # fmt: skip

    # T1 — relocation agency invoice, British date: 30 days net. Thu 17.12. + 30 = Sat 16.01. → § 193 BGB → Mon 18.01.
    # (+28).
    t1 = "dev2-english_letter-T1"
    when = drawn(t1, SENDER_DAYS, on(-4))
    org = O.company("Musterkliff Relocation Services GmbH", "Klippenstraße 12", "60311", "Musterkliffstadt",
                    monogram="MR", accent=(10, 90, 90), style="minimal",
                    tagline="Relocation · Visa support · Home search", phone="+49 69 555 7272",
                    email="accounts@musterkliff-relocation.example", account="5572720")  # fmt: skip
    person = Person("Seun Adebayo-Clarke", "Brandungsweg 9", "60311", "Musterkliffstadt", country="GERMANY")
    total = 1309.00
    refs = [("Invoice no.", "MKR-2612-087"), ("Customer no.", "C-4471")]
    item = check(
        event_period_item(event=when, amount=30, unit="days", region=None, kind="payment", nature="payment",
                          title="Pay invoice MKR-2612-087", anchor="document_date", money=total,
                          shift_citation="§ 193 BGB",
                          rule="Payment 30 days net from the invoice date (invoice day not counted; §§ 187, 188, 193 BGB)."),
        iso(28),
    )  # fmt: skip
    letter = Letter(
        org=org, recipient=person, info=[*refs, ("Invoice date", en_uk(when))],
        subject="Invoice: home search and registration support", salutation="Dear Mr Adebayo-Clarke,",
        blocks=[
            P(f"Thank you for choosing us for your move. As set out in our service agreement, we invoice the following "
              f"services, which were completed on {en_uk(on(-11))}:"),
            Table(rows=(("Home search package (three viewings, lease negotiation)", "950,00"),
                        ("Accompanied registration at the Bürgeramt", "150,00"), ("Net amount", "1.100,00"),
                        ("VAT 19 %", "209,00"), ("Total due", eur_plain(total))),
                  header=("Service", "EUR"), value_width=30, bold_rows=(4,), rule_before=(2, 4)),
            P("Payment terms: 30 days net from the invoice date. Please transfer the total to the account shown below and "
              "quote the invoice number as the payment reference."),
            Sign("Kind regards,", ("Accounts team, Musterkliff Relocation Services",)),
        ],
        style=EN_STYLES["T"], created=created(when), lang="en",
    )  # fmt: skip
    cases.append(_case(
        t1, "english_letter", "T", letter,
        truth(kind="invoice", sender=org.name, document_date=when, references=refs, amounts=[total],
              items=[tag_plain(item, *PRIVATE_IDS)], lang="en"),
        None, [en_uk(when), "30 days net from the invoice date"],
        notes="Thirty days end on a Saturday; § 193 BGB moves the payment day to Monday.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 11 — relative_business_days (Arbeitstage Mon–Fri vs Werktage Mon–Sat, holidays excluded)
# ==================================================================================================


def _count_item(event: date, amount: int, unit: str, title: str, hand: str) -> dict[str, Any]:
    label = ("Werktage: Monday–Saturday excluding public holidays (as the letter defines them)"
             if unit == "werktage" else "Arbeitstage: Monday–Friday excluding public holidays (as the letter defines them)")  # fmt: skip
    item = check(
        event_period_item(event=event, amount=amount, unit=unit, region=None, kind="deadline", nature="declaration",
                          title=title, anchor="document_date",
                          rule=f"Period of {amount} {label}, counted from the day after the letter date (§ 187 Abs. 1 "
                               "BGB); 24 and 31 December are counted (f40).",
                          shift_citation="§ 193 BGB", forbid_saturday_end=unit == "werktage", require_no_shift=True),
        hand,
    )  # fmt: skip
    return tag_count(item, event, amount, unit)


def business_days() -> list[Case]:
    cases: list[Case] = []

    # S1 (photo) — 10 Arbeitstage from Fri 18.12.: Mo 21.(1) Di 22.(2) Mi 23.(3) Do 24.(4) [Fr 25. holiday] Mo 28.(5)
    # Di 29.(6) Mi 30.(7) Do 31.(8) [Fr 01. holiday] Mo 04.(9) Di 05.(10) → Tue 05.01. (+15). Leaving out 24. and 31.:
    # Thu 07.01. (+17).
    s1 = "dev2-relative_business_days-S1"
    d = drawn(s1, SENDER_DAYS, on(-3))
    org = O.company("Wohnwerk Beispielsander GmbH", "Sanderstraße 40", "21337", "Beispielsanderhof", monogram="WS",
                    accent=(120, 60, 20), style="logo", tagline="Möbel · Küchen · Lieferservice", phone="04131 555 66 20",
                    email="reklamation@wohnwerk-beispielsander.example", account="5566200")  # fmt: skip
    person = Person("Nils Beispielkiesel", "Kieselstraße 21", "21337", "Beispielsanderhof")
    refs = [("Auftrag", "WS-26-55102"), ("Reklamation", "R-8817")]
    item = _count_item(d, 10, "business_days", "Fotos des Transportschadens schicken", iso(15))
    phrase = "binnen 10 Arbeitstagen ab dem Datum dieses Schreibens"
    info, date_line = _layout("S", org, refs, d)
    letter = Letter(
        org=org, recipient=person, info=info, date_line=date_line,
        subject="Ihre Reklamation: beschädigte Seitenwand am Sideboard „Nordlicht“",
        salutation="Sehr geehrter Herr Beispielkiesel,",
        blocks=[
            P(f"Sie haben uns am {de(on(-4))} telefonisch gemeldet, dass die linke Seitenwand Ihres neuen Sideboards bei "
              "der Lieferung eingedrückt war. Das tut uns leid. Damit wir den Schaden mit der Spedition abwickeln und "
              "Ihnen ein Ersatzteil schicken können, brauchen wir Fotos der beschädigten Stelle und der Verpackung."),
            P(f"Schicken Sie uns die Fotos bitte **{phrase}** per E-Mail oder über das Reklamationsformular auf unserer "
              "Website. Als Arbeitstage zählen Montag bis Freitag mit Ausnahme der gesetzlichen Feiertage."),
            P("Kommen die Fotos später, können wir den Transportschaden bei der Spedition nicht mehr geltend machen. Ihre "
              "gesetzlichen Gewährleistungsrechte uns gegenüber bleiben davon unberührt."),
            Sign("Mit freundlichen Grüßen", ("Kundenservice Wohnwerk Beispielsander",)),
        ],
        style=STYLES["S"], created=created(d),
    )  # fmt: skip
    cases.append(_case(
        s1, "relative_business_days", "S", letter,
        truth(kind="other", sender=org.name, document_date=d, references=refs, amounts=[], items=[item]),
        None, [de(d), phrase], photo=True,
        notes="The count runs over Christmas and the turn of the year; 24 and 31 December are counted (f40).",
    ))  # fmt: skip

    # T1 — 7 Werktage from Fri 18.12.: Sa 19.(1) Mo 21.(2) Di 22.(3) Mi 23.(4) Do 24.(5) [Fr 25., Sa 26. holidays]
    # Mo 28.(6) Di 29.(7) → Tue 29.12. (+8). Leaving out 24.: Wed 30.12. (+9).
    t1 = "dev2-relative_business_days-T1"
    d = drawn(t1, SENDER_DAYS, on(-3))
    org = O.company("Wohnungsgenossenschaft Musterauenhof eG", "Auenring 3", "04179", "Musterauenhof", monogram="WA",
                    accent=(0, 100, 80), style="band", tagline="Genossenschaftliches Wohnen im Musterauental",
                    phone="0341 555 80 80", email="vermietung@wg-musterauenhof.example", hr="GnR 412 AG Musterauenhof",
                    account="5580800")  # fmt: skip
    person = Person("Friederike Musterkluft", "Auenring 7", "04179", "Musterauenhof")
    refs = [("Mitgliedsnummer", "4471-02"), ("Stellplatz", "TG-17")]
    item = _count_item(d, 7, "werktage", "Unterschriebenen Stellplatzmietvertrag zurückschicken", iso(8))
    phrase = "innerhalb von sieben Werktagen nach dem Briefdatum"
    free_from = date(FINAL_DAY.year + 1, 2, 1)
    info, date_line = _layout("T", org, refs, d)
    letter = Letter(
        org=org, recipient=person, info=info, date_line=date_line,
        subject="Ihr Wunsch nach einem Tiefgaragenstellplatz", salutation="Sehr geehrte Frau Musterkluft,",
        blocks=[
            P(f"in unserer Tiefgarage Auenring 1–5 wird zum {de(free_from)} der Stellplatz TG-17 frei. Da Sie schon "
              "länger auf unserer Warteliste stehen, bieten wir ihn zuerst Ihnen an. Die Miete beträgt 55,00 € im Monat."),
            P(f"Den Mietvertrag in zwei Ausfertigungen legen wir bei. Wenn Sie den Stellplatz nehmen möchten, senden Sie "
              f"uns ein unterschriebenes Exemplar **{phrase}** zurück; Werktage sind Montag bis Samstag, Sonn- und "
              "Feiertage zählen nicht."),
            P("Hören wir bis dahin nichts von Ihnen, bieten wir den Platz dem nächsten Mitglied auf der Liste an."),
            Sign("Mit freundlichen Grüßen", ("Wohnungsgenossenschaft Musterauenhof eG", "Vermietung")),
        ],
        style=STYLES["T"], created=created(d),
    )  # fmt: skip
    cases.append(_case(
        t1, "relative_business_days", "T", letter,
        truth(kind="rent_lease", sender=org.name, document_date=d, references=refs, amounts=[55.0], items=[item]),
        None, [de(d), phrase],
        notes="The count includes the Saturday after the letter and 24 December (f40); 26 December is a holiday.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 12 — year_boundary (periods over the turn of the year, and a day at the year's end)
# ==================================================================================================


def year_boundary() -> list[Case]:
    cases: list[Case] = []

    # S1 — Finanzamt, Land unknown, given to the post on a Saturday as the letter states. Letter Thu 17.12., posted
    # Sat 19.12. → day 4 = Wed 23.12. → one month → Sat 23.01. → Mon 25.01. (+35). From the letter's date: day 4 = Mon
    # 21.12. → Thu 21.01. (+31).
    s1 = "dev2-year_boundary-S1"
    d = drawn(s1, OFFICE_DAYS, on(-4))
    posted = on(-2)
    next_year = FINAL_DAY.year + 1
    org = authority("Finanzamt Musterschluchtbach", "Am Wasserfall 6", "79822", "Musterschluchtbach", None,
                    ("Steuerverwaltung", "Arbeitnehmerbereich · Lohnsteuer-Ermäßigung"), phone="07651 555 92-0",
                    email="poststelle@fa-musterschluchtbach.example", blz="60000000", account="9200100",
                    bank="Landesoberkasse (Muster)", style="logo", monogram="FM", accent=(50, 70, 40))  # fmt: skip
    person = Person("Volker Beispielgletscher", "Gletscherweg 2", "79822", "Musterschluchtbach")
    stnr = "46019/38207"
    remedy = check(
        objection_item(posted=posted, scope="ao", remedy="einspruch", region=None, title="Einspruchsfrist"),
        iso(35),
    )
    letter = Letter(
        org=org, recipient=person,
        info=[("Datum", de(d)), ("Steuernummer", stnr), ("Zur Post gegeben am", de_weekday(posted))],
        subject=f"Lohnsteuer-Ermäßigungsverfahren {next_year}: Ablehnung des beantragten Freibetrags",
        salutation="Sehr geehrter Herr Beispielgletscher,",
        blocks=[
            P(f"Sie haben beantragt, für {next_year} einen Freibetrag wegen Werbungskosten als Lohnsteuerabzugsmerkmal "
              "eintragen zu lassen. Diesen Antrag lehne ich ab."),
            P("Einen solchen Freibetrag gibt es nur, wenn die Werbungskosten den Arbeitnehmer-Pauschbetrag übersteigen "
              "und zusammen mit weiteren berücksichtigungsfähigen Beträgen mehr als 600 € ausmachen (§ 39a Abs. 2 Satz 4 "
              "EStG). Ihre voraussichtlichen Fahrtkosten von 1.512 € und die Arbeitsmittel von 140 € überschreiten den "
              "Pauschbetrag nur um 422 €."),
            P(f"Die Aufwendungen gehen Ihnen nicht verloren: Sie können sie in Ihrer Einkommensteuererklärung für "
              f"{next_year} geltend machen."),
            H("Rechtsbehelfsbelehrung", size=9.6),
            P(f"Gegen diese Entscheidung können Sie innerhalb eines Monats nach ihrer Bekanntgabe Einspruch "
              f"{bei(org.name)} einlegen, schriftlich, elektronisch oder zur Niederschrift.", size=8.8),
            P("Für die Bekanntgabe zählt der oben genannte Tag, an dem das Schreiben zur Post gegeben wurde: Es gilt am "
              "vierten Tag danach als bekannt gegeben, es sei denn, es ist Ihnen später zugegangen.", size=8.8),
            Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Rombach")),
        ],
        style=STYLES["S"], created=created(d), running_ref=f"Steuernummer {stnr}",
    )  # fmt: skip
    cases.append(_case(
        s1, "year_boundary", "S", letter,
        truth(kind="tax_letter", sender=org.name, document_date=d, references=[("Steuernummer", stnr)], amounts=[],
              remedy="einspruch",
              items=[tag_remedy(remedy, posted=posted, scope="ao", region=None, letter_date=d)]),
        None, [de(d), de(posted), "innerhalb eines Monats nach ihrer Bekanntgabe Einspruch"],
        notes="Given to the post on a Saturday, as the information block states: day 4 is a Wednesday before Christmas, "
              "and one month later is a Saturday in the new year, so the period ends on Monday. Counted from the "
              "letter's date it would end two working days earlier (c02).",
    ))  # fmt: skip

    # T1 — Bausparkasse: the application for the premium of the savings year two years back must arrive by Thu 31.12.
    # (+10), the year's last day, a working day (f02).
    t1 = "dev2-year_boundary-T1"
    d = drawn(t1, SENDER_DAYS, on(-5))
    due = date(FINAL_DAY.year, 12, 31)
    assert due == on(10)
    saving_year = FINAL_DAY.year - 2
    org = O.company("Bausparkasse Beispielmulde AG", "Muldenweg 1", "09306", "Beispielmuldenstein", monogram="BM",
                    accent=(0, 70, 50), style="minimal", tagline="Bausparen · Wohnungsbauprämie · Baufinanzierung",
                    phone="0800 555 47 47", email="praemie@bausparkasse-beispielmulde.example",
                    hr="AG Beispielmuldenstein HRB 4747", account="5547470")  # fmt: skip
    person = Person("Merle Musterdelta", "Deltastraße 6", "09306", "Beispielmuldenstein")
    refs = [("Bausparvertrag", "BM 4 117 028-03")]
    item = check(
        fixed_item(due=due, region=None, kind="deadline", nature="declaration",
                   title=f"Antrag auf Wohnungsbauprämie {saving_year} einreichen",
                   rule="Fixed date stated in the letter (the end of the second calendar year after the savings year)."),
        iso(10),
    )  # fmt: skip
    info, date_line = _layout("T", org, refs, d)
    letter = Letter(
        org=org, recipient=person, info=info, date_line=date_line,
        subject=f"Wohnungsbauprämie für {saving_year}: Ihr Antrag fehlt noch", salutation="Sehr geehrte Frau Musterdelta,",
        blocks=[
            P(f"auf Ihren Bausparvertrag haben Sie im Jahr {saving_year} insgesamt 700,00 € eingezahlt. Dafür steht Ihnen "
              "voraussichtlich eine Wohnungsbauprämie von 70,00 € zu; den Antrag dafür haben wir von Ihnen aber noch "
              "nicht erhalten."),
            P(f"Die Prämie für {saving_year} kann nur beantragt werden, solange das zweite Kalenderjahr nach dem Sparjahr "
              f"läuft (§ 4 Abs. 2 WoPG). Der unterschriebene Antrag muss uns deshalb bis zum **{de(due)}** vorliegen; "
              "danach verfällt der Anspruch."),
            P("Das vorausgefüllte Formular liegt bei. Prüfen Sie bitte die Angaben zu Ihrem Einkommen im Sparjahr, "
              "unterschreiben Sie und senden Sie den Antrag im beiliegenden Umschlag zurück; wir leiten ihn an das "
              "Finanzamt weiter."),
            Sign("Mit freundlichen Grüßen", ("Bausparkasse Beispielmulde AG", "Team Prämienservice")),
        ],
        style=STYLES["T"], created=created(d),
    )  # fmt: skip
    cases.append(_case(
        t1, "year_boundary", "T", letter,
        truth(kind="bank_letter", sender=org.name, document_date=d, references=refs, amounts=[70.0],
              items=[tag_plain(item, *PRIVATE_IDS)]),
        None, [de(d), de(due)],
        notes="The day is the year's last, 31 December, a working day in every Land (f02).",
    ))  # fmt: skip
    return cases
