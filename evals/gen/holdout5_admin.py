"""Holdout5 split, families 1, 2, 3, 7 and 12: variants O, P, Q and R of the administrative acts.

Written for the plug-in's day (``final_h5.FINAL_DAY``) from the law and from how such letters are worded: new senders
and recipients (place and family names built on Muster/Beispiel and the name of a mineral or rock, a different one for
each sender and each person), new wording, layouts and amounts, and the authorities spread over the twelve Länder
whose rule on delivery ``evals/law/laender.txt`` holds, and over federal bodies that name no Land. Every date is
computed from ``FINAL_DAY``; none is written here (``gen/WRITING.md``). Every letter is dated and posted 6 to 2 days
before that day, every fine is served at most 5 days before it or on it, and every labelled date lies after
``VALID_UNTIL``.

Layouts: variant O opens the information block with the date and prints the Belehrung under a small heading on page 1;
variant P prints place and date ("den …") above the subject and the Belehrung on a page of its own; variant Q closes
the information block with the date and frames the Belehrung in a grey box; variant R names the date inside a longer
information block and runs the Belehrung in after the signature.

Posting and delivery vary: the letter's date, a posting day stated beside it (a Monday after a Thursday or Friday
letter, a Saturday from a central mail room), a Zustellung noted on the envelope, a tax decision posted abroad (§ 122 Abs. 2 Nr. 2 AO, :func:`abroad_notified`), and Land decisions that
count their Land's own day (the 3rd in Hessen and, for a procedure the letter says began before the Land's switch, in
Baden-Württemberg and Mecklenburg-Vorpommern). The posting days fall just before Christmas, so many fiction days and
period ends meet the holidays and the turn of the year.

The letter and service days are drawn with ``rng_for("holdout5", case_id)`` among the days that fit each scenario and
asserted next to the label worked out by hand (``check(item, hand)``, the hand date written as its distance from
``FINAL_DAY``). Each labelled item names the conventions its date rests on, and for a disputed one the dates under the
other reading, all worked out with :mod:`law`.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from . import law
from .common import (
    Case,
    dated_item,
    event_period_item,
    fixed_item,
    objection_item,
    spec,
    truth,
    undated_item,
    with_conventions,
)
from .families_admin import check, created
from .final_h5 import FINAL_DAY, VALID_UNTIL
from .law import Derivation, fmt
from .pdf import Block, Box, Envelope, H, Letter, Org, P, PageBreak, Person, Sign, Style, Table
from .text import bei, de, de_long, de_weekday, eur, eur_plain, iban, iban_grouped, rng_for

SPLIT = "holdout5"
#: The day the holdout5 letters take as today.
TODAY = FINAL_DAY
assert VALID_UNTIL > TODAY
#: The calendar years the letters name: that day's, the one before (tax years) and the one after.
YEAR = FINAL_DAY.year
LAST_YEAR = YEAR - 1
NEXT_YEAR = YEAR + 1


def on(days: int) -> date:
    """The day ``days`` after ``FINAL_DAY`` (before it, for a negative number)."""
    return FINAL_DAY + timedelta(days=days)


def iso(days: int) -> str:
    """``on(days)`` as the truth writes it: the hand-worked label of a check."""
    return on(days).isoformat()


#: The days an authority dates and posts a letter: the Thursday, Friday and Monday before ``FINAL_DAY``.
OFFICE_DAYS = (on(-6), on(-5), on(-2))
#: The Thursday and Friday alone, for a letter whose posting day is stated apart from its date.
EARLY_DAYS = (on(-6), on(-5))
#: A posting day a letter states apart from its date: the Saturday (a central mail room) or the Monday after.
SATURDAY, MONDAY = on(-4), on(-2)
assert [d.weekday() for d in (*OFFICE_DAYS, SATURDAY)] == [3, 4, 0, 5]
#: A fine with a two-week period served from this day on still has its end after ``VALID_UNTIL``.
assert on(-5) + timedelta(days=14) > VALID_UNTIL

STYLES = {
    "O": Style(body_pt=10.0, left=24, right=20, leading=1.36, para_gap=2.2, align="J", info_label_pt=7.2,
               info_value_pt=8.6, subject_pt=10.8),
    "P": Style(body_pt=10.2, left=22, right=22, leading=1.32, para_gap=2.0, align="L", info_label_pt=7.0,
               info_value_pt=8.5, subject_pt=11.0),
    "Q": Style(body_pt=9.8, left=25, right=19, leading=1.38, para_gap=2.3, align="J", info_label_pt=7.4,
               info_value_pt=8.8, subject_pt=10.6),
    "R": Style(body_pt=10.1, left=23, right=23, leading=1.30, para_gap=1.9, align="L", info_label_pt=7.1,
               info_value_pt=8.7, subject_pt=11.2),
}  # fmt: skip


def drawn(case_id: str, days: tuple[date, ...], expect: date) -> date:
    """The letter's day, drawn among ``days`` with the split's seed for ``case_id``; ``expect`` is the day the hand-worked
    label below it was computed from."""
    day = rng_for(SPLIT, case_id).choice(days)
    assert day == expect, (case_id, day, expect)
    return day


def authority(name: str, street: str, postcode: str, city: str, region: str | None, head: tuple[str, ...], *,
              phone: str, email: str, blz: str, account: str, kind: str = "authority", style: str = "authority",
              accent: tuple[int, int, int] = (30, 60, 120), bank: str = "Landeshauptkasse (Muster)", monogram: str = "",
              hours: tuple[str, ...] = (), legal: tuple[str, ...] = (), web: str = "") -> Org:  # fmt: skip
    """A public sender; ``region`` is the Land its letterhead names (None: it names none)."""
    return Org(name=name, kind=kind, street=street, postcode=postcode, city=city, region=region, head=head, phone=phone,
               email=email, web=web, bank=bank, iban=iban("DE", blz + account.zfill(10)), style=style, accent=accent,
               monogram=monogram, hours=hours, legal=legal)  # fmt: skip


def _case(case_id: str, family: str, variant: str, letter: Letter, t: dict[str, Any], region: str | None,
          key: list[str], *, photo: bool = False, notes: str = "", abroad: bool = False) -> Case:  # fmt: skip
    """A letter of the split; the recipient lives in the authority's Land unless the letter goes ``abroad``."""
    return Case(id=case_id, split=SPLIT, family=family, variant=variant, letter=letter, truth=t, today=TODAY,
                authority_region=region, recipient_region=None if abroad else region, key_phrases=key, photo=photo,
                notes=notes)  # fmt: skip


def num(n: int) -> str:
    """``46.880``: whole euros as a German table prints them."""
    return f"{n:,}".replace(",", ".")


def minus(text: str) -> str:
    return f"– {text}"


# --------------------------------------------------------------------------------------------------
# layouts: where the date and the Belehrung go
# --------------------------------------------------------------------------------------------------

Layout = tuple[list[tuple[str, str]], str | None, list[Block]]


def compose(variant: str, org: Org, d: date, refs: list[tuple[str, str]], body: list[Block], heading: str,
            belehrung: list[str], sign: Sign, *, extra: list[tuple[str, str]] | None = None,
            date_label: str = "Datum", pointer: str = "Die Belehrung über Ihren Rechtsbehelf steht auf Seite 2.") -> Layout:  # fmt: skip
    """The information block, the date line and the blocks of a decision in ``variant``'s layout."""
    more = list(extra or [])
    if variant == "O":
        tail: list[Block] = [H(heading, size=9.5), *(P(text, size=8.7) for text in belehrung), sign]
        return [("Datum", de(d)), *refs, *more], None, [*body, *tail]
    if variant == "P":
        tail = [
            P(pointer, size=9.0),
            sign,
            PageBreak(),
            H(heading, size=10.4),
            *(P(text, size=9.2) for text in belehrung),
        ]
        return [*refs, *more], f"{org.city}, den {de(d)}", [*body, *tail]
    if variant == "Q":
        return [*refs, *more, (date_label, de(d))], None, [*body, Box(lines=(heading, *belehrung)), sign]
    first, *rest = belehrung
    tail = [sign, P(f"**{heading}:** {first}", size=8.6), *(P(text, size=8.6) for text in rest)]
    return [*refs, (date_label, de(d)), *more], None, [*body, *tail]


# --------------------------------------------------------------------------------------------------
# conventions
# --------------------------------------------------------------------------------------------------

#: 24 and 31 December: a label there stays where it is (f02).
YEAR_END_DAYS = ((12, 24), (12, 31))


def year_end(due: date) -> list[str]:
    return ["f02"] if (due.month, due.day) in YEAR_END_DAYS else []


def label_of(item: dict[str, Any]) -> date:
    return date.fromisoformat(item["expected_due"])


def tag_plain(item: dict[str, Any], *ids: str) -> dict[str, Any]:
    """Tag an item whose conventions are none of them disputed."""
    return with_conventions(item, [*ids, *year_end(label_of(item))])


def remedy_end(
    posted: date, scope: str, region: str | None, *, began: date | None = None, moved: bool = False
) -> date:
    """The end of a one-month period after a posted decision counts as notified. ``moved`` takes the other reading of
    c03 for the fiction day: in tax law it stays where it falls; under SGB X and a Land's VwVfG it moves off a
    Saturday, Sunday or holiday. ``began`` is the day a Land decision's procedure began."""
    why = Derivation()
    if moved and scope == "ao":
        notified = law.deemed_delivery(posted, "sgbx", region, why)  # the same day count, left where it falls
    else:
        land = region if scope == "vwvfg" else None
        notified = law.deemed_delivery(posted, scope, region, why, land=land, procedure_began=began)
        if moved:
            notified = law.shift_to_working_day(notified, region, why, "§ 193 BGB applied to the fiction day")
    return law.period_end(notified, 1, "months", region, why, shift=True, shift_citation="§ 193 BGB")


def tag_remedy(item: dict[str, Any], *, posted: date, scope: str, region: str | None, letter_date: date | None = None,
               began: date | None = None, klage: bool = False, also: tuple[str, ...] = ()) -> dict[str, Any]:  # fmt: skip
    """Tag a period that runs from a posted decision's notification with its conventions and the dates under the other
    readings of the disputed ones: c02 (the letter's date, where a later posting day is stated), c03 (the fiction day
    moved or left; in BW, BY and MV the other day count for the procedure's start). c07 and c09 give no other date."""
    label = label_of(item)
    ids = [
        "c01",
        "c02",
        "c03",
        "c04",
        *(["c07"] if scope == "vwvfg" else []),
        *(["c09"] if klage else []),
        *also,
    ]
    others = {remedy_end(posted, scope, region, began=began, moved=True)}
    if letter_date is not None and letter_date != posted:
        others.add(remedy_end(letter_date, scope, region, began=began))
    switch = law.LAND_VWVFG_OLD_PROCEDURES.get(region or "") if scope == "vwvfg" else None
    if switch is not None and began is not None and began < switch:
        others.add(remedy_end(posted, scope, region))  # the start read as on or after the switch: the 4th day
    elif switch is not None and began is None:
        others.add(remedy_end(posted, scope, region, began=switch - timedelta(days=1)))
    return with_conventions(item, [*ids, *year_end(label)], sorted(d for d in others if d != label))


def tag_fine(item: dict[str, Any]) -> dict[str, Any]:
    """A fine's two weeks from the Zustellung day on the envelope (c03): the other reading of c03 is about the fiction
    day of a posted decision, which a formally served Bescheid does not have, so it gives no other date. c08 where the
    Land's holidays move the end."""
    sensitive = ["c08"] if item["region_sensitive"] else []
    return with_conventions(item, ["c01", "c03", "c04", *sensitive, *year_end(label_of(item))], [])


# --------------------------------------------------------------------------------------------------
# a rule law.py lacks: a tax decision posted abroad
# --------------------------------------------------------------------------------------------------


def abroad_notified(posted: date, region: str | None, why: Derivation) -> date:
    """The day a tax authority's written decision, posted to an addressee abroad, counts as notified.

    Legal basis: § 122 Abs. 2 Nr. 2 AO (one month after its posting, unless it did not arrive or arrived later), § 108
    Abs. 1 AO with §§ 187 Abs. 1, 188 Abs. 2, 3 BGB. These texts do not settle whether § 108 Abs. 3 AO moves this day
    off a Saturday, Sunday or holiday, so only a day that is a working day under every Land's holidays is dated
    (ValueError otherwise)."""
    day = law.add_months(posted, 1)
    why.add(
        f"Posted {fmt(posted)} to an addressee abroad; § 122 Abs. 2 Nr. 2 AO: notified one month after posting; § 108 "
        f"Abs. 1 AO with § 187 Abs. 1, § 188 Abs. 2 BGB → {fmt(day)}."
    )
    if not all(law.is_working_day(day, land) for land in (None, *law.LAENDER)):
        raise ValueError(f"{fmt(day)} is not a working day in every Land: not dated here")
    why.add(f"{fmt(day)} is a working day in every Land, so the question of moving it does not arise.")
    return day


def abroad_item(posted: date, region: str | None, title: str, hand: str) -> dict[str, Any]:
    """The Einspruch period of a tax decision posted abroad: one month (§ 355 Abs. 1 S. 1 AO) from the day
    :func:`abroad_notified` gives, its end moved off a Saturday, Sunday or holiday (§ 108 Abs. 3 AO)."""

    def calc(r: str | None) -> tuple[date, Derivation]:
        why = Derivation()
        notified = abroad_notified(posted, r, why)
        end = law.period_end(notified, 1, "months", r, why, shift=True, shift_citation="§ 108 Abs. 3 AO")
        return end, why

    item = dated_item(
        kind="deadline", nature="objection", title=title, calc=calc, region=region,
        spec=spec("relative", anchor="deemed_delivery", amount=1, unit="months", delivery_scope="ao", posted_on=posted,
                  shift=True),
        rule="Einspruch against a tax decision: one month after its Bekanntgabe (§ 355 Abs. 1 S. 1 AO); posted to an "
             "addressee abroad, it counts as notified one month after posting (§ 122 Abs. 2 Nr. 2 AO).",
        note="Posted abroad: the decision counts as notified one month after posting, not on the fourth day.",
    )  # fmt: skip
    return with_conventions(check(item, hand), ["c01", "c02", "c04", "f12"], [])


# --------------------------------------------------------------------------------------------------
# recipients (one per letter; each name used once)
# --------------------------------------------------------------------------------------------------

T_SN = Person("Konstanze Beispielaugit", "Glück-Auf-Straße 14", "09456", "Beispielgranitz")
T_TH = Person("Malte Musterkyanit", "Saalehang 22", "07646", "Musteropalroda")
T_NW = Person("Dirk und Anja Beispielcitrin", "Zechenring 8", "44879", "Beispielmarmorbeck")
T_BW = Person("Lea Mustersaphir", "Rebenweg 5", "72531", "Musterdolomitingen")
T_NL = Person(
    "Joost Beispielobsidiaan", "Voorbeeldstraat 21", "7511 KV", "Voorbeeldstad", country="NIEDERLANDE"
)
T_BE = Person("Tilmann Musterberyll", "Schreinerzeile 9", "10437", "Berlin")
T_HE = Person("Gerlinde und Horst Beispielkorund", "Lahnblick 2", "35619", "Beispieldiabasbach")
T_SH = Person(
    "Wiebke Musterfluorit", "Deichstraße 5", "25821", "Musterflintbüll", extra="Fotografie & Bildgestaltung"
)


# ==================================================================================================
# Family 1 — tax_assessment (AO: the fiction day moves off Sat/Sun/holidays; § 355 AO one month)
# ==================================================================================================


def _tax_belehrung(variant: str, org: Org, *, abroad: bool = False) -> tuple[str, list[str], str]:
    """The heading, the paragraphs and the key phrase of a tax decision's Belehrung in ``variant``."""
    if variant == "O":
        return (
            "Rechtsbehelfsbelehrung",
            [
                "Sind Sie mit diesem Bescheid nicht einverstanden, können Sie Einspruch einlegen. Ihr Einspruch muss "
                f"{bei(org.name)} binnen eines Monats nach der Bekanntgabe dieses Bescheids vorliegen; Sie können ihn "
                "schriftlich, elektronisch über ELSTER oder mündlich zur Niederschrift einlegen.",
                "Schicken wir Ihnen den Bescheid als einfachen Brief, gilt er am vierten Tag nach dem Tag als bekannt "
                "gegeben, an dem wir ihn zur Post gegeben haben – es sei denn, er erreicht Sie nachweislich später.",
            ],
            "binnen eines Monats nach der Bekanntgabe dieses Bescheids vorliegen",
        )
    if variant == "P":
        return (
            "Ihr Recht auf Einspruch",
            [
                "Gegen die Festsetzungen in diesem Bescheid steht Ihnen der Einspruch offen. Die Einspruchsfrist dauert einen "
                "Monat und beginnt mit Ablauf des Tages, an dem Ihnen der Bescheid bekannt gegeben worden ist.",
                "Versenden wir einen Bescheid mit der Post im Inland, gilt er am vierten Tag nach der Aufgabe zur Post als "
                "bekannt gegeben (§ 122 Abs. 2 Nr. 1 AO). Ist dieser Tag ein Samstag, Sonntag oder gesetzlicher Feiertag, "
                "tritt die Bekanntgabe erst am nächsten Tag ein, der keiner dieser Tage ist.",
                f"Bitte reichen Sie den Einspruch {bei(org.name)} ein, schriftlich, elektronisch oder zur Niederschrift an "
                "Amtsstelle. Eine Begründung erleichtert uns die Prüfung, ist aber nicht vorgeschrieben.",
            ],
            "Die Einspruchsfrist dauert einen Monat und beginnt mit Ablauf des Tages",
        )
    if variant == "Q":
        delivery = (
            "Bekanntgabe: Einen Bescheid, den wir mit der Post an eine Anschrift im Ausland schicken, behandeln wir als "
            "einen Monat nach der Aufgabe zur Post bekannt gegeben (§ 122 Abs. 2 Nr. 2 AO)."
            if abroad
            else "Bekanntgabe: Ein im Inland mit der Post versandter Bescheid gilt am vierten Tag nach Aufgabe zur Post "
            "als bekannt gegeben, sofern er nicht später zugeht."
        )
        return (
            "Rechtsbehelfsbelehrung",
            [
                f"Diesen Bescheid können Sie mit dem Einspruch anfechten, den Sie {bei(org.name)}, {org.street}, "
                f"{org.postcode} {org.city}, schriftlich, elektronisch oder zur Niederschrift einlegen. Frist: ein Monat ab "
                "Bekanntgabe.",
                delivery,
            ],
            "Frist: ein Monat ab Bekanntgabe.",
        )
    return (
        "Rechtsbehelf",
        [
            "Wer mit der Festsetzung nicht einverstanden ist, kann sie mit dem Einspruch anfechten. Dieser muss innerhalb "
            f"eines Monats seit Bekanntgabe {bei(org.name)} eingehen; er kann schriftlich, elektronisch oder zur Niederschrift "
            "erklärt werden. Als bekannt gegeben gilt ein per Post verschickter Bescheid am vierten Tag nach seiner Aufgabe "
            "zur Post.",
        ],
        "Dieser muss innerhalb eines Monats seit Bekanntgabe",
    )


def tax_assessment() -> list[Case]:
    cases: list[Case] = []

    def make(case_id: str, variant: str, org: Org, person: Person, salutation: str, d: date, *, subject: str,
             refs: list[tuple[str, str]], body: list[Block], items: list[dict[str, Any]], amounts: list[float],
             sign: Sign, extra: list[tuple[str, str]] | None = None, date_label: str = "Datum",
             more_keys: list[str] | None = None, abroad: bool = False, notes: str = "") -> Case:  # fmt: skip
        heading, belehrung, key = _tax_belehrung(variant, org, abroad=abroad)
        info, date_line, blocks = compose(variant, org, d, refs, body, heading, belehrung, sign, extra=extra,
                                          date_label=date_label,
                                          pointer="Wie Sie Einspruch einlegen können, lesen Sie auf der zweiten Seite.")  # fmt: skip
        letter = Letter(org=org, recipient=person, info=info, subject=subject, salutation=salutation,
                        date_line=date_line, blocks=blocks, style=STYLES[variant], created=created(d),
                        running_ref=" ".join(refs[0]))  # fmt: skip
        return _case(
            case_id, "tax_assessment", variant, letter,
            truth(kind="tax_assessment", sender=org.name, document_date=d, references=refs, amounts=amounts,
                  remedy="einspruch", items=items),
            org.region, [de(d), refs[0][1], key, *(more_keys or [])], abroad=abroad, notes=notes,
        )  # fmt: skip

    def remedy(case_id: str, posted: date, region: str | None, title: str, hand: str) -> dict[str, Any]:
        item = check(
            objection_item(posted=posted, scope="ao", remedy="einspruch", region=region, title=title), hand
        )
        return tag_remedy(item, posted=posted, scope="ao", region=region)

    # O1 — SN, a balance to pay. Posted Thu (−6) → day 4 = Mon (−2) → one month → Thu (+29). The Finanzamt prints the
    # payment day it set: the same Thursday (+29), a working day in Sachsen.
    o1 = "holdout5-tax_assessment-O1"
    d = drawn(o1, OFFICE_DAYS, on(-6))
    org = authority("Finanzamt Beispielgranitz", "Am Bergamt 3", "09456", "Beispielgranitz", "SN",
                    ("Freistaat Sachsen", "Steuerverwaltung · Arbeitnehmerveranlagung"), phone="03733 555 61-0",
                    email="poststelle@fa-beispielgranitz.sachsen.example", blz="87000000", account="6100200",
                    bank="Landeshauptkasse Sachsen (Muster)", accent=(0, 100, 70),
                    hours=("Servicezentrum:", "Mo, Mi 8–15 Uhr", "Di, Do 8–18 Uhr", "Fr 8–12 Uhr"))  # fmt: skip
    stnr = "227/261/40915"
    pay_due = on(29)
    pay = check(
        fixed_item(due=pay_due, region="SN", kind="payment", nature="payment", money=533.0,
                   title=f"Einkommensteuer {LAST_YEAR} nachzahlen",
                   rule="Payment day the Finanzamt printed in the assessment (§ 36 Abs. 4 EStG)."),
        iso(29),
    )  # fmt: skip
    table = Table(
        rows=(
            ("Einkünfte aus nichtselbständiger Arbeit", num(46_880)),
            ("abzüglich Werbungskosten", minus(num(3_214))),
            ("abzüglich Sonderausgaben", minus(num(5_938))),
            ("zu versteuerndes Einkommen", num(37_728)),
            ("Einkommensteuer", eur_plain(6_291)),
            ("Solidaritätszuschlag", "0,00"),
            ("abzüglich einbehaltene Lohnsteuer", minus(eur_plain(5_758))),
            ("verbleibende Zahlung", eur_plain(533)),
        ),
        header=(f"Festsetzung {LAST_YEAR}", "Euro"), value_width=32, bold_rows=(3, 7), rule_before=(3, 4, 7),
    )  # fmt: skip
    cases.append(make(
        o1, "O", org, T_SN, "Sehr geehrte Frau Beispielaugit,", d,
        subject=f"Bescheid für {LAST_YEAR} über Einkommensteuer und Solidaritätszuschlag",
        refs=[("Steuernummer", stnr)], extra=[("Auskunft erteilt", "Herr Pöschmann, Zi. 214")],
        body=[
            P(f"Ihre Erklärung zur Einkommensteuer {LAST_YEAR} haben wir ausgewertet. Die Steuer wird wie folgt "
              "festgesetzt:"),
            table,
            P(f"Den verbleibenden Betrag von **{eur(533)}** überweisen Sie bitte bis zum **{de(pay_due)}** an die "
              f"{org.bank}, IBAN {iban_grouped(org.iban)}; als Verwendungszweck genügt Ihre Steuernummer. Wer später "
              "zahlt, muss mit Säumniszuschlägen rechnen."),
            H("Erläuterungen", size=9.6),
            P("Die Entfernung zu Ihrer ersten Tätigkeitsstätte haben wir mit 15 statt 19 Kilometern angesetzt; "
              "maßgebend ist die kürzeste Straßenverbindung.", size=9.0),
            P("Für die Reparatur Ihrer Heizungsanlage ist die Steuerermäßigung für Handwerkerleistungen mit 20 % der in "
              "der Rechnung ausgewiesenen Arbeitskosten berücksichtigt.", size=9.0),
        ],
        items=[remedy(o1, d, "SN", f"Einspruchsfrist Einkommensteuerbescheid {LAST_YEAR}", iso(29)),
               tag_plain(pay, "c01", "c04")],
        amounts=[533.0], sign=Sign("Mit freundlichen Grüßen", ("Ihr Finanzamt Beispielgranitz",)),
        more_keys=[de(pay_due)],
    ))  # fmt: skip

    # O2 — TH, Grunderwerbsteuer due one month after Bekanntgabe. Posted Fri (−5) → day 4 = Tue (−1) → one month →
    # Fri (+30), for the Einspruch and for the payment (f13).
    o2 = "holdout5-tax_assessment-O2"
    d = drawn(o2, OFFICE_DAYS, on(-5))
    org = authority("Finanzamt Musteropalroda", "Holzlandstraße 11", "07646", "Musteropalroda", "TH",
                    ("Freistaat Thüringen", "Steuerverwaltung · Grunderwerbsteuerstelle"), phone="036428 555 80",
                    email="grunderwerbsteuer@fa-musteropalroda.thueringen.example", blz="82050000", account="8040300",
                    bank="Landeshauptkasse Thüringen (Muster)", style="band", accent=(150, 30, 40))  # fmt: skip
    az = "GrESt 162/2611/04473"
    contract = on(-40)
    land_tax = check(
        objection_item(posted=d, scope="ao", remedy="einspruch", region="TH", kind="payment", nature="payment",
                       money=9_300.0, title="Grunderwerbsteuer zahlen",
                       rule="Due one month after the decision's Bekanntgabe, as the decision states (§ 15 S. 1 GrEStG); "
                            "counted from the deemed delivery of § 122 Abs. 2 Nr. 1 AO like the Einspruch period "
                            "(§ 108 Abs. 1 AO)."),
        iso(30),
    )  # fmt: skip
    cases.append(make(
        o2, "O", org, T_TH, "Sehr geehrter Herr Musterkyanit,", d, subject="Grunderwerbsteuerbescheid",
        refs=[("Aktenzeichen", az)], extra=[("Bearbeitung", "Frau Kießling")],
        body=[
            P(f"auf Grund des Kaufvertrags vom {de(contract)}, beurkundet von der Notarin Dr. Ilse Beispielandalusit in "
              "Musteropalroda, über das Grundstück Flurstück 211/7 der Gemarkung Musteropalroda setzen wir gegen Sie "
              "Grunderwerbsteuer fest:"),
            Table(rows=(("Gegenleistung (§ 9 Abs. 1 Nr. 1 GrEStG)", "186.000,00"), ("Steuersatz", "5,0 %"),
                        ("Grunderwerbsteuer", "9.300,00")),
                  header=("Berechnung", "Euro"), value_width=32, bold_rows=(2,), rule_before=(2,)),
            P(f"Die Steuer von **{eur(9_300)}** wird einen Monat nach der Bekanntgabe dieses Bescheids fällig (§ 15 "
              f"Satz 1 GrEStG). Bitte überweisen Sie sie rechtzeitig an die {org.bank}, IBAN {iban_grouped(org.iban)}, "
              "unter Angabe des Aktenzeichens."),
            P("Sobald die Steuer bezahlt ist, erhält das Grundbuchamt von uns die Unbedenklichkeitsbescheinigung; erst "
              "danach kann es Sie als Eigentümer eintragen.", size=9.2),
        ],
        items=[remedy(o2, d, "TH", "Einspruchsfrist Grunderwerbsteuerbescheid", iso(30)),
               tag_remedy(land_tax, posted=d, scope="ao", region="TH", also=("f13",))],
        amounts=[9_300.0], sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Kießling")),
        more_keys=["wird einen Monat nach der Bekanntgabe dieses Bescheids fällig"],
    ))  # fmt: skip

    # P1 — NW, joint assessment with a refund. Posted Mon (−2) → day 4 = Fri (+2), 1. Weihnachtstag → Sat (+3), 2.
    # Weihnachtstag → Sun → Mon (+5) (§ 108 Abs. 3 AO) → one month → Thu (+36). Left on the holiday: Mon (+33).
    p1 = "holdout5-tax_assessment-P1"
    d = drawn(p1, OFFICE_DAYS, on(-2))
    org = authority("Finanzamt Beispielmarmorbeck", "Zechenplatz 1", "44879", "Beispielmarmorbeck", "NW",
                    ("Land Nordrhein-Westfalen", "Finanzverwaltung · Veranlagungsbezirk 31"), phone="0234 555 912-0",
                    email="service@fa-beispielmarmorbeck.nrw.example", blz="30050000", account="3119000",
                    bank="Landeskasse Nordrhein-Westfalen (Muster)", style="logo", monogram="FB", accent=(0, 90, 60))  # fmt: skip
    own_iban = iban("DE", "43050000" + "0045118207")
    cases.append(make(
        p1, "P", org, T_NW, "Sehr geehrte Frau Beispielcitrin, sehr geehrter Herr Beispielcitrin,", d,
        subject=f"Bescheid für {LAST_YEAR} über Einkommensteuer – Zusammenveranlagung",
        refs=[("Steuernummer", "331/5120/4471")], extra=[("Ihre Ansprechpartnerin", "Frau Przybylla")],
        body=[
            P(f"wir haben Sie für {LAST_YEAR} wie beantragt zusammen veranlagt. Aus Ihren Angaben und den Meldungen Ihrer "
              "Arbeitgeber ergibt sich folgende Berechnung:"),
            Table(rows=(("Einkünfte Ehemann (nichtselbständige Arbeit)", num(52_410)),
                        ("Einkünfte Ehefrau (nichtselbständige Arbeit)", num(23_880)),
                        ("abzüglich Sonderausgaben", minus(num(12_312))),
                        ("zu versteuerndes Einkommen", num(63_978)),
                        ("Einkommensteuer (Splittingtarif)", eur_plain(10_614)),
                        ("abzüglich Lohnsteuer beider Ehegatten", minus(eur_plain(11_776))),
                        ("Erstattung", eur_plain(1_162))),
                  header=("", "Euro"), value_width=30, bold_rows=(3, 6), rule_before=(3, 6)),
            P(f"Die Erstattung von **{eur(1_162)}** überweisen wir in den nächsten Tagen auf Ihr Konto "
              f"{iban_grouped(own_iban)}."),
            P("Die Aufwendungen für die Betreuung Ihrer Tochter Merle in der Offenen Ganztagsschule haben wir zu zwei "
              "Dritteln als Sonderausgaben berücksichtigt. Der Vergleich von Kindergeld und Freibeträgen für Kinder "
              "ergab, dass das Kindergeld für Sie günstiger ist.", size=9.2),
        ],
        items=[remedy(p1, d, "NW", f"Einspruchsfrist Einkommensteuerbescheid {LAST_YEAR}", iso(36))],
        amounts=[1_162.0], sign=Sign("Freundliche Grüße", ("Ihr Finanzamt Beispielmarmorbeck",)),
        notes="Day 4 after posting is 1. Weihnachtstag; the AO moves it past the second holiday and the weekend.",
    ))  # fmt: skip

    # P2 — BW, Schenkungsteuer with a payment day. Posted Mon (−2) → day 4 = Fri (+2), a holiday → Mon (+5) → Thu (+36);
    # left on the holiday: Mon (+33). The Finanzamt sets the payment for Mon (+40), a working day in Baden-Württemberg.
    p2 = "holdout5-tax_assessment-P2"
    d = drawn(p2, OFFICE_DAYS, on(-2))
    org = authority("Finanzamt Musterdolomitingen", "Albtorplatz 4", "72531", "Musterdolomitingen", "BW",
                    ("Land Baden-Württemberg", "Steuerverwaltung · Erbschaft- und Schenkungsteuerstelle"),
                    phone="07381 555 30-0", email="poststelle@fa-musterdolomitingen.bwl.example", blz="60050000",
                    account="3010700", bank="Landesoberkasse Baden-Württemberg (Muster)", style="minimal",
                    accent=(150, 110, 0))  # fmt: skip
    gift_day, pay_due = on(-162), on(40)
    gift_tax = check(
        fixed_item(due=pay_due, region="BW", kind="payment", nature="payment", money=3_750.0,
                   title="Schenkungsteuer zahlen", rule="Payment day the Finanzamt set in the decision as a calendar date."),
        iso(40),
    )  # fmt: skip
    cases.append(make(
        p2, "P", org, T_BW, "Sehr geehrte Frau Mustersaphir,", d, subject="Bescheid über Schenkungsteuer",
        refs=[("Steuernummer", "71088/33604")], extra=[("Sachgebiet", "ErbSt/SchenkSt 2")],
        body=[
            P(f"Ihre Tante, Frau Irmtraud Beispielaxinit, hat Ihnen am {de(gift_day)} einen Geldbetrag von 45.000 € "
              "geschenkt. Für diesen Erwerb setzen wir Schenkungsteuer fest:"),
            Table(rows=(("Wert der Zuwendung", num(45_000)), ("persönlicher Freibetrag (Steuerklasse II)", minus(num(20_000))),
                        ("steuerpflichtiger Erwerb", num(25_000)), ("Steuersatz", "15 %"),
                        ("Schenkungsteuer", eur_plain(3_750))),
                  header=("Ermittlung", "Euro"), value_width=30, bold_rows=(4,), rule_before=(2, 4)),
            P(f"Bitte zahlen Sie die Schenkungsteuer von **{eur(3_750)}** bis zum **{de(pay_due)}** an die {org.bank}, "
              f"IBAN {iban_grouped(org.iban)}. Maßgeblich ist der Tag, an dem der Betrag unserem Konto gutgeschrieben "
              "wird."),
            P("Ihre Tante haftet als Schenkerin neben Ihnen für die Steuer; wir nehmen sie nur in Anspruch, wenn die "
              "Steuer bei Ihnen nicht beigetrieben werden kann.", size=9.2),
        ],
        items=[remedy(p2, d, "BW", "Einspruchsfrist Schenkungsteuerbescheid", iso(36)), tag_plain(gift_tax, "c01", "c04")],
        amounts=[3_750.0], sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Hägele")), more_keys=[de(pay_due)],
        notes="Day 4 after posting is 1. Weihnachtstag; the AO moves it to the Monday after the holidays.",
    ))  # fmt: skip

    # Q1 — NI, posted abroad (Netherlands). Posted Mon (−2) → notified one month later, Thu (+29), a working day in every
    # Land (f12) → one month → Sun (+60) → Mon (+61) (§ 108 Abs. 3 AO).
    q1 = "holdout5-tax_assessment-Q1"
    d = drawn(q1, (on(-5), on(-2)), on(-2))
    org = authority("Finanzamt Musterbimsfehn", "Kanalstraße 30", "26789", "Musterbimsfehn", "NI",
                    ("Land Niedersachsen", "Steuerverwaltung · Beschränkte Steuerpflicht"), phone="+49 4955 555 18-0",
                    email="poststelle@fa-musterbimsfehn.niedersachsen.example", blz="25050000", account="1840100",
                    bank="Niedersächsische Landeskasse (Muster)", style="authority", accent=(170, 20, 30))  # fmt: skip
    nl_iban = iban("NL", "VBNK0417288391")
    cases.append(make(
        q1, "Q", org, T_NL, "Sehr geehrter Herr Beispielobsidiaan,", d,
        subject=f"Bescheid für {LAST_YEAR} über Einkommensteuer (beschränkte Steuerpflicht)",
        refs=[("Steuernummer", "58/214/07719")], extra=[("Telefon", "+49 4955 555 18-27")], date_label="Bescheiddatum",
        body=[
            P(f"Sie haben in Deutschland keinen Wohnsitz, beziehen aber Einkünfte aus der Vermietung Ihrer Wohnung Am "
              f"Hafenbecken 4 in Musterbimsfehn. Für {LAST_YEAR} setzen wir die Einkommensteuer wie folgt fest:"),
            Table(rows=(("Einkünfte aus Vermietung und Verpachtung", num(5_628)),
                        ("Einkommensteuer (§ 50 Abs. 1 EStG)", eur_plain(1_351)),
                        ("abzüglich geleistete Vorauszahlungen", minus(eur_plain(1_763))),
                        ("Erstattung", eur_plain(412))),
                  header=("", "Euro"), value_width=30, bold_rows=(3,), rule_before=(3,)),
            P(f"Den Erstattungsbetrag von **{eur(412)}** überweisen wir auf Ihr Konto {iban_grouped(nl_iban)}. "
              "Vorauszahlungen für die folgenden Jahre setzen wir in einem gesonderten Bescheid fest."),
        ],
        items=[abroad_item(d, "NI", f"Einspruchsfrist Einkommensteuerbescheid {LAST_YEAR}", iso(61))],
        amounts=[412.0], sign=Sign("Mit freundlichen Grüßen", ("Finanzamt Musterbimsfehn",)), abroad=True,
        more_keys=["einen Monat nach der Aufgabe zur Post bekannt gegeben"],
        notes="The addressee lives in the Netherlands: § 122 Abs. 2 Nr. 2 AO dates the notification one month after "
              "posting (f12).",
    ))  # fmt: skip

    # Q2 — BE, amended assessment for an earlier year. Posted Fri (−5) → day 4 = Tue (−1) → Fri (+30).
    q2 = "holdout5-tax_assessment-Q2"
    d = drawn(q2, OFFICE_DAYS, on(-5))
    org = authority("Finanzamt Musterglimmerberg", "Glimmerberger Damm 12", "12681", "Berlin", "BE",
                    ("Land Berlin", "Steuerverwaltung"), phone="030 555 2417-0",
                    email="poststelle@fa-musterglimmerberg.berlin.example", blz="10050000", account="2417500",
                    bank="Landeshauptkasse Berlin (Muster)", style="band", accent=(180, 30, 40))  # fmt: skip
    first, notice = on(-540), on(-33)
    cases.append(make(
        q2, "Q", org, T_BE, "Sehr geehrter Herr Musterberyll,", d,
        subject=f"Geänderter Bescheid für {YEAR - 3} über Einkommensteuer",
        refs=[("Steuernummer", "35/412/60871")], extra=[("Zimmer", "3.118")], date_label="Datum des Bescheids",
        body=[
            P(f"dieser Bescheid ändert den Einkommensteuerbescheid vom {de(first)} nach § 175 Abs. 1 Satz 1 Nr. 1 AO. "
              f"Das für Ihre Grundstücksgemeinschaft zuständige Finanzamt hat die Einkünfte aus der Vermietung des "
              f"Hauses Lindenallee 3 mit Bescheid vom {de(notice)} neu festgestellt; Ihr Anteil sinkt dadurch."),
            Table(rows=(("Anteil an den Einkünften aus Vermietung – bisher", num(3_410)),
                        ("Anteil an den Einkünften aus Vermietung – neu", num(2_660)),
                        ("Einkommensteuer – bisher festgesetzt", eur_plain(13_884)),
                        ("Einkommensteuer – neu", eur_plain(13_632)),
                        ("Erstattung", eur_plain(252))),
                  header=("Änderung", "Euro"), value_width=30, bold_rows=(4,), rule_before=(2, 4)),
            P(f"Den Unterschied von **{eur(252)}** erstatten wir Ihnen. Zinsen setzen wir nicht fest, weil sie unter "
              "10 € liegen."),
        ],
        items=[remedy(q2, d, "BE", f"Einspruchsfrist geänderter Einkommensteuerbescheid {YEAR - 3}", iso(30))],
        amounts=[252.0], sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Piątkowski")),
    ))  # fmt: skip

    # R1 — HE, pensioners; the Günstigerprüfung refunds the capital-gains tax. Posted Thu (−6) → day 4 = Mon (−2) → Thu
    # (+29).
    r1 = "holdout5-tax_assessment-R1"
    d = drawn(r1, OFFICE_DAYS, on(-6))
    org = authority("Finanzamt Beispieldiabasbach", "Basaltweg 1", "35619", "Beispieldiabasbach", "HE",
                    ("Land Hessen", "Hessische Steuerverwaltung"), phone="06441 555 70-0",
                    email="poststelle@fa-beispieldiabasbach.hessen.example", blz="50050000", account="7030200",
                    bank="Landeshauptkasse Hessen (Muster)", style="logo", monogram="FD", accent=(160, 20, 30))  # fmt: skip
    cases.append(make(
        r1, "R", org, T_HE, "Sehr geehrte Frau Beispielkorund, sehr geehrter Herr Beispielkorund,", d,
        subject=f"Einkommensteuerbescheid {LAST_YEAR} mit Günstigerprüfung für Kapitalerträge",
        refs=[("Steuernummer", "016 838 51924")], extra=[("Ansprechpartnerin", "Frau Ochs"), ("Durchwahl", "-312")],
        body=[
            P(f"Ihre gemeinsame Einkommensteuer für {LAST_YEAR} beträgt 0 €. Ihre Renten und die Zinsen aus Ihrem "
              "Sparbrief liegen zusammen unter dem Grundfreibetrag für Ehegatten. Deshalb erhalten Sie die "
              "Kapitalertragsteuer zurück, die Ihre Bank einbehalten hat:"),
            Table(rows=(("Renten (Besteuerungsanteil)", num(24_906)), ("Einkünfte aus Kapitalvermögen", num(412)),
                        ("abzüglich Kranken- und Pflegeversicherungsbeiträge", minus(num(4_388))),
                        ("zu versteuerndes Einkommen", num(20_930)), ("festgesetzte Einkommensteuer", "0,00"),
                        ("anzurechnende Kapitalertragsteuer", minus(eur_plain(103))), ("Erstattung", eur_plain(103))),
                  header=("", "Euro"), value_width=30, bold_rows=(3, 6), rule_before=(3, 6)),
            P(f"Die **{eur(103)}** überweisen wir auf Ihr gemeinsames Konto. Eine Steuererklärung für die folgenden "
              "Jahre müssen Sie nur abgeben, wenn wir Sie dazu auffordern."),
        ],
        items=[remedy(r1, d, "HE", f"Einspruchsfrist Einkommensteuerbescheid {LAST_YEAR}", iso(29))],
        amounts=[103.0], sign=Sign("Mit freundlichen Grüßen", ("Ihr Finanzamt",)),
    ))  # fmt: skip

    # R2 — SH, VAT assessment deviating from the return. Posted Fri (−5) → day 4 = Tue (−1) → Fri (+30).
    r2 = "holdout5-tax_assessment-R2"
    d = drawn(r2, OFFICE_DAYS, on(-5))
    org = authority("Finanzamt Musterflintbüll", "Marktstraße 17", "25821", "Musterflintbüll", "SH",
                    ("Land Schleswig-Holstein", "Steuerverwaltung · Umsatzsteuer"), phone="04671 555 33-0",
                    email="poststelle@fa-musterflintbuell.sh.example", blz="21750000", account="3300800",
                    bank="Landeskasse Schleswig-Holstein (Muster)", style="authority", accent=(0, 70, 130))  # fmt: skip
    cases.append(make(
        r2, "R", org, T_SH, "Sehr geehrte Frau Musterfluorit,", d,
        subject=f"Bescheid für {YEAR - 2} über Umsatzsteuer",
        refs=[("Steuernummer", "18 290 77314")], extra=[("Sachbearbeiter", "Herr Jessen")],
        body=[
            P(f"abweichend von Ihrer Umsatzsteuererklärung für {YEAR - 2} haben wir die Vorsteuer aus den Kosten Ihres "
              "Firmenwagens nur zu 70 % abgezogen: Nach Ihrem Fahrtenbuch entfallen 30 % der Fahrten auf private "
              "Zwecke."),
            Table(rows=(("Umsätze zum Steuersatz von 19 %", num(48_320)), ("Umsatzsteuer", "9.180,80"),
                        ("abziehbare Vorsteuerbeträge", minus("3.906,20")), (f"Umsatzsteuer {YEAR - 2}", "5.274,60"),
                        ("geleistete Vorauszahlungen", minus("6.479,20")), ("Erstattung", "1.204,60")),
                  header=("", "Euro"), value_width=30, bold_rows=(3, 5), rule_before=(3, 5)),
            P(f"Die Erstattung von **{eur(1_204.60)}** verrechnen wir nicht; sie geht in den nächsten Tagen auf Ihrem "
              "Geschäftskonto ein."),
        ],
        items=[remedy(r2, d, "SH", f"Einspruchsfrist Umsatzsteuerbescheid {YEAR - 2}", iso(30))],
        amounts=[1_204.60], sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Jessen")),
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 2 — municipal_decision (a Land authority: its Land's own delivery day, no shift; Widerspruch or Klage)
# ==================================================================================================

M_HE = Person("Esra Beispielmagnetit", "Am Lindenhof 4", "35325", "Beispielgranatfeld")
M_NW = Person("Marek Musterspinell", "Hohlweg 19", "58553", "Beispielturmalinscheid")
M_BW = Person("Rüdiger Beispielbaryt", "Kelterweg 12", "74388", "Beispieltalkheim")
M_BE = Person("Svea Musteraragonit", "Pappelzeile 3", "10405", "Berlin")
M_SN = Person("Jörg Beispielcalcit", "Talsperrenweg 6", "01778", "Beispielzinnwald")
M_MV = Person("Holger Musterazurit", "Seeufer 3", "17489", "Beispielbernsteinhagen")
M_NI = Person("Kevin Beispielcuprit", "Moorkamp 11", "26188", "Musterapatitstede")
M_BB = Person("Mihail Musterzinnober", "Kiefernring 7", "16928", "Beispielfeldspatow")


def _land_belehrung(variant: str, remedy: str, org: Org, *, day_word: str, provision: str, court: str = "",
                    older: str = "") -> tuple[str, list[str], str]:  # fmt: skip
    """The heading, the paragraphs and the key phrase of a Land decision's Belehrung; ``older`` explains, for a procedure
    begun before the Land's switch, why the earlier day counts."""
    where = f"{org.street}, {org.postcode} {org.city}"
    posting = (f"Wird der Bescheid mit einfachem Brief übersandt, gilt er am {day_word} Tag nach der Aufgabe zur Post als "
               f"bekannt gegeben ({provision}).{(' ' + older) if older else ''}")  # fmt: skip
    if variant == "O" and remedy == "klage":
        return (
            "Rechtsbehelfsbelehrung",
            [
                f"Innerhalb eines Monats nach Bekanntgabe dieses Bescheids kann Klage beim {court} erhoben werden. Die Klage "
                "ist schriftlich oder zur Niederschrift des Urkundsbeamten der Geschäftsstelle zu erheben; ein Vorverfahren "
                "findet nicht statt.",
                posting,
            ],
            "Innerhalb eines Monats nach Bekanntgabe dieses Bescheids kann Klage",
        )
    if variant == "O":
        return (
            "Rechtsbehelfsbelehrung",
            [
                "Gegen diesen Bescheid kann innerhalb eines Monats, nachdem er Ihnen bekannt gegeben worden ist, Widerspruch "
                f"erhoben werden. Der Widerspruch ist schriftlich oder zur Niederschrift {bei(org.name)} ({where}) einzulegen.",
                posting,
            ],
            "nachdem er Ihnen bekannt gegeben worden ist, Widerspruch erhoben werden",
        )
    if variant == "P":
        return (
            "Belehrung über den Rechtsbehelf",
            [
                "Gegen die vorstehende Entscheidung ist der Widerspruch statthaft. Erheben Sie ihn bitte binnen eines Monats "
                f"ab Bekanntgabe schriftlich oder zur Niederschrift {bei(org.name)}, {where}.",
                posting,
            ],
            "Erheben Sie ihn bitte binnen eines Monats ab Bekanntgabe",
        )
    if variant == "Q":
        return (
            "Rechtsbehelfsbelehrung",
            [
                f"Widerspruch: innerhalb eines Monats nach Bekanntgabe, schriftlich oder zur Niederschrift {bei(org.name)}, "
                f"{where}.",
                posting,
            ],
            "Widerspruch: innerhalb eines Monats nach Bekanntgabe",
        )
    if remedy == "klage":
        return (
            "Rechtsbehelfsbelehrung",
            [
                f"Diesen Bescheid können Sie mit der Klage vor dem {court} anfechten. Die Klage muss innerhalb eines Monats "
                "nach Bekanntgabe des Bescheids erhoben werden, und zwar schriftlich oder zur Niederschrift der "
                "Geschäftsstelle; ein Widerspruch ist hier nicht vorgesehen.",
                posting,
            ],
            "Die Klage muss innerhalb eines Monats nach Bekanntgabe des Bescheids erhoben werden",
        )
    return (
        "Rechtsbehelfsbelehrung",
        [
            "Diesen Bescheid können Sie mit dem Widerspruch anfechten. Der Widerspruch muss innerhalb eines Monats nach "
            f"Bekanntgabe des Bescheids {bei(org.name)} erhoben werden, schriftlich oder zur Niederschrift ({where}).",
            posting,
        ],
        "Der Widerspruch muss innerhalb eines Monats nach Bekanntgabe des Bescheids",
    )


def municipal_decision() -> list[Case]:
    cases: list[Case] = []

    def make(case_id: str, variant: str, org: Org, person: Person, salutation: str, posted: date, remedy: str, *,
             subject: str, ref: tuple[str, str], body: list[Block], hand: str, sign: Sign, provision: str,
             day_word: str = "vierten", court: str = "", began: date | None = None, older: str = "",
             extra_items: list[dict[str, Any]] | None = None, optional: list[dict[str, Any]] | None = None,
             amounts: list[float] | None = None, kind: str = "authority_letter", more_keys: list[str] | None = None,
             extra: list[tuple[str, str]] | None = None, photo: bool = False, notes: str = "") -> Case:  # fmt: skip
        klage = remedy == "klage"
        item = check(
            objection_item(posted=posted, scope="vwvfg", remedy=remedy, region=org.region, procedure_began=began,
                           title="Klagefrist" if klage else "Widerspruchsfrist",
                           note="No Vorverfahren: the label is the end of the Klage period." if klage else None),
            hand,
        )  # fmt: skip
        item = tag_remedy(item, posted=posted, scope="vwvfg", region=org.region, began=began, klage=klage)
        heading, belehrung, key = _land_belehrung(variant, remedy, org, day_word=day_word, provision=provision,
                                                  court=court, older=older)  # fmt: skip
        info, date_line, blocks = compose(variant, org, posted, [ref], body, heading, belehrung, sign, extra=extra,
                                          date_label="Bescheiddatum")  # fmt: skip
        letter = Letter(org=org, recipient=person, info=info, subject=subject, salutation=salutation,
                        date_line=date_line, blocks=blocks, style=STYLES[variant], created=created(posted),
                        running_ref=" ".join(ref))  # fmt: skip
        return _case(
            case_id, "municipal_decision", variant, letter,
            truth(kind=kind, sender=org.name, document_date=posted, references=[ref], amounts=amounts or [],
                  remedy=remedy, items=[item, *(extra_items or [])], optional_items=optional),
            org.region, [de(posted), ref[1], key, *(more_keys or [])], photo=photo, notes=notes,
        )  # fmt: skip

    # O1 — HE (photo): Hessen counts the 3rd day. Posted Fri (−5) → day 3 = Mon (−2) → one month → Thu (+29).
    o1 = "holdout5-municipal_decision-O1"
    posted = drawn(o1, OFFICE_DAYS, on(-5))
    org = authority("Kreisausschuss des Landkreises Beispielgranatfeld", "Granatring 1", "35325", "Beispielgranatfeld",
                    "HE", ("Land Hessen · Landkreis Beispielgranatfeld", "Fachdienst Schule – Schülerbeförderung"),
                    phone="06641 555 47-0", email="schuelerbefoerderung@lk-beispielgranatfeld.example",
                    blz="51350025", account="4700200", style="band", accent=(150, 25, 35))  # fmt: skip
    cases.append(make(
        o1, "O", org, M_HE, "Sehr geehrte Frau Beispielmagnetit,", posted, "widerspruch",
        subject="Schülerbeförderung Ihres Sohnes Deniz zur Gesamtschule – Ablehnung der Kostenübernahme",
        ref=("Aktenzeichen", "40.3-SB-1126/26"),
        body=[
            P("Sie haben beantragt, dass der Landkreis die Kosten der Schülerjahreskarte für Ihren Sohn Deniz (Klasse 7) "
              "übernimmt. Diesen Antrag lehnen wir ab."),
            P("Ab der Jahrgangsstufe 5 trägt der Schulträger die Beförderungskosten nur, wenn der kürzeste zumutbare "
              "Fußweg zur Schule länger als drei Kilometer ist (§ 161 des Hessischen Schulgesetzes). Der Weg von Ihrer "
              "Wohnung zur Gesamtschule ist 2,7 Kilometer lang und führt über beleuchtete Gehwege; eine besondere "
              "Gefahr besteht dort nicht."),
        ],
        hand=iso(29), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Reinhardt")), day_word="dritten",
        provision="§ 41 Abs. 2 Satz 1 HVwVfG", photo=True,
        notes="Hessen counts the third day after posting (§ 41 Abs. 2 HVwVfG).",
    ))  # fmt: skip

    # O2 — NW, Klage (no Vorverfahren). Posted Thu (−6) → day 4 = Mon (−2) → Thu (+29). The order to keep the dog
    # leashed and muzzled applies "ab sofort", a continuing duty with no end: no date.
    o2 = "holdout5-municipal_decision-O2"
    posted = drawn(o2, OFFICE_DAYS, on(-6))
    org = authority("Stadt Beispielturmalinscheid", "Rathausplatz 2", "58553", "Beispielturmalinscheid", "NW",
                    ("Land Nordrhein-Westfalen · Stadt Beispielturmalinscheid", "Der Bürgermeister – Ordnungsamt"),
                    phone="02351 555 66-0", email="ordnungsamt@beispielturmalinscheid.example", blz="45850005",
                    account="6600400", style="logo", monogram="BT", accent=(0, 95, 75))  # fmt: skip
    notified = law.deemed_delivery(posted, "vwvfg", "NW", Derivation(), land="NW")
    assert notified == on(-2)
    leash = with_conventions(
        undated_item(
            kind="task", nature="other",
            title="Hund „Bruno“ außerhalb des eingefriedeten Grundstücks an höchstens 2 m langer Leine und mit Maulkorb "
                  "führen",
            spec=spec("relative", anchor="receipt"),
            derivation=f"The order applies 'ab sofort' as a continuing duty and names no day. It takes effect on "
                       f"Bekanntgabe (deemed {fmt(notified)}, § 41 Abs. 2 S. 1 VwVfG NRW) and has no end, so there is no "
                       "due date.",
        ),
        ["c11"],
    )  # fmt: skip
    cases.append(make(
        o2, "O", org, M_NW, "Sehr geehrter Herr Musterspinell,", posted, "klage",
        subject="Ordnungsverfügung nach dem Landeshundegesetz NRW – Ihr Hund „Bruno“",
        ref=("Aktenzeichen", "32.4-LHundG-0771/26"),
        body=[
            P("hiermit stelle ich fest, dass Ihr Hund „Bruno“ (Rüde, Schäferhund-Mischling) ein gefährlicher Hund im Sinne "
              "von § 3 Abs. 3 des Landeshundegesetzes NRW ist. Außerhalb Ihres eingefriedeten Grundstücks ist er ab "
              "sofort an einer höchstens zwei Meter langen Leine zu führen und muss einen Maulkorb tragen."),
            P(f"Gründe: Am {de(on(-58))} hat „Bruno“ auf dem Wanderparkplatz am Sonnenhang einen angeleinten Terrier "
              "gebissen, der tierärztlich versorgt werden musste. Ihre Stellungnahme aus der Anhörung habe ich "
              "berücksichtigt; sie ändert nichts daran, dass ein Hund, der ohne Anlass einen anderen Hund gebissen hat, "
              "als gefährlich gilt."),
        ],
        hand=iso(29), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Wiegand")),
        provision="§ 41 Abs. 2 Satz 1 VwVfG NRW",
        court="Verwaltungsgericht Beispielsanidin, Gerichtsplatz 1, 59821 Beispielsanidin", extra_items=[leash],
        notes="Nordrhein-Westfalen: a Klage, no Widerspruch (c09).",
    ))  # fmt: skip

    # P1 — BW, a procedure the letter says began before the Land's switch: the 3rd day (§ 102b LVwVfG). Posted Thu (−6)
    # → day 3 = Sun (−3), not moved → one month → Wed (+28). Read as a later procedure (4th day) or with the fiction day
    # moved: Mon (−2) → Thu (+29).
    p1 = "holdout5-municipal_decision-P1"
    posted = drawn(p1, EARLY_DAYS, on(-6))
    began = on(-701)
    switch = law.LAND_VWVFG_OLD_PROCEDURES["BW"]
    assert began < switch
    org = authority("Landratsamt Beispieltalkheim", "Kreishausstraße 9", "74388", "Beispieltalkheim", "BW",
                    ("Land Baden-Württemberg · Landratsamt Beispieltalkheim", "Baurechtsamt"), phone="07131 555 94-0",
                    email="baurecht@lra-beispieltalkheim.example", blz="62050000", account="9400100",
                    style="authority", accent=(170, 120, 0))  # fmt: skip
    cases.append(make(
        p1, "P", org, M_BW, "Sehr geehrter Herr Beispielbaryt,", posted, "widerspruch",
        subject="Bauvoranfrage: Wohnhaus mit zwei Wohnungen auf Flst. Nr. 1186/4, Gemarkung Unterdorf – Ablehnung",
        ref=("Aktenzeichen", "BRA 2025/0148-VA"),
        body=[
            P(f"Ihre Bauvoranfrage ist am {de(began)} bei der Gemeinde Beispieltalkheim eingegangen. Auf Ihren Wunsch "
              "haben wir das Verfahren ruhen lassen, bis der Gemeinderat über die Änderung des Bebauungsplans "
              "„Kelterwiesen“ entschieden hat."),
            P(f"Der Gemeinderat hat die Änderung in seiner Sitzung vom {de(on(-35))} abgelehnt. Nach dem geltenden "
              "Bebauungsplan ist auf Ihrem Grundstück nur ein Einzelhaus mit einer Wohnung und einer Grundfläche von "
              "höchstens 120 m² zulässig. Ihr Vorhaben überschreitet die Grundfläche um 46 m². Eine Befreiung nach § 31 "
              "Abs. 2 BauGB würde die Grundzüge der Planung berühren und scheidet aus."),
            P("Die Bauvoranfrage wird deshalb abgelehnt. Die Gebühr für diese Entscheidung setzen wir in einem eigenen "
              "Bescheid fest."),
        ],
        hand=iso(28), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Dipl.-Ing. Schäufele"), signature=True),
        day_word="dritten", provision="§ 41 Abs. 2 Satz 1 LVwVfG", began=began,
        older=(f"Ihr Verfahren hat vor dem {de_long(switch)} begonnen; nach § 102b LVwVfG gilt für es noch die bis dahin "
               "geltende Fassung des Gesetzes."),
        notes="The letter states when the procedure began, before Baden-Württemberg's switch: the third day (c03).",
    ))  # fmt: skip

    # P2 — BE, with a day to stop the holiday letting. Posted Fri (−5) → day 4 = Tue (−1) → Fri (+30). The order sets
    # Fri (+65), a working day in Berlin.
    p2 = "holdout5-municipal_decision-P2"
    posted = drawn(p2, OFFICE_DAYS, on(-5))
    stop = on(65)
    org = authority("Bezirksamt Beispielchalcedon von Berlin", "Chalcedonplatz 1", "10407", "Berlin", "BE",
                    ("Land Berlin · Bezirksamt Beispielchalcedon", "Abteilung Stadtentwicklung – Wohnungsamt"),
                    phone="030 555 4410-0", email="zweckentfremdung@ba-beispielchalcedon.berlin.example",
                    blz="10050000", account="4410300", bank="Landeshauptkasse Berlin (Muster)", style="minimal",
                    accent=(190, 30, 45))  # fmt: skip
    task = check(
        fixed_item(due=stop, region="BE", kind="task", nature="other", title="Vermietung an Feriengäste einstellen",
                   rule="Compliance day the authority set as a calendar date."),
        iso(65),
    )  # fmt: skip
    cases.append(make(
        p2, "P", org, M_BE, "Sehr geehrte Frau Musteraragonit,", posted, "widerspruch",
        subject="Zweckentfremdung von Wohnraum, Pappelzeile 3, Seitenflügel 2. OG links – Versagung und Anordnung",
        ref=("Geschäftszeichen", "WoA 21-ZwE-3307/26"),
        body=[
            P("Ihren Antrag, die oben genannte Wohnung weiterhin als Ferienwohnung an wechselnde Gäste vermieten zu dürfen, "
              "lehne ich ab."),
            P(f"Zugleich ordne ich an, dass Sie die Vermietung an Feriengäste **bis zum {de(stop)}** einstellen und die "
              "Wohnung wieder zu Wohnzwecken nutzen oder vermieten. Kommen Sie dem nicht nach, wird ein Zwangsgeld von "
              "5.000 € fällig; dieses Zwangsgeld drohe ich hiermit an."),
            P("Begründung: Sie wohnen nicht in dem Gebäude, und die Wohnung dient seit mindestens zwei Jahren "
              "ausschließlich der Kurzzeitvermietung über Internetportale. Ein Grund, die Zweckentfremdung zu genehmigen, "
              "liegt nicht vor; Ihr wirtschaftliches Interesse wiegt nicht schwerer als das öffentliche Interesse daran, "
              "Wohnraum zu erhalten."),
        ],
        hand=iso(30), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Brennecke")),
        provision="§ 1 Abs. 1 des Gesetzes über das Verfahren der Berliner Verwaltung mit § 41 Abs. 2 Satz 1 VwVfG",
        extra_items=[tag_plain(task, "c01", "c04")], more_keys=[de(stop)],
    ))  # fmt: skip

    # Q1 — SN (photo). Posted Thu (−6) → day 4 = Mon (−2) → Thu (+29).
    q1 = "holdout5-municipal_decision-Q1"
    posted = drawn(q1, OFFICE_DAYS, on(-6))
    org = authority("Landratsamt Beispielzinnwald", "Schlossberg 2", "01778", "Beispielzinnwald", "SN",
                    ("Freistaat Sachsen · Landkreis Beispielzinnwald", "Kreisforstamt – Untere Forstbehörde"),
                    phone="03504 555 28-0", email="forst@lra-beispielzinnwald.sachsen.example", blz="85050300",
                    account="2800500", style="logo", monogram="LZ", accent=(30, 100, 50))  # fmt: skip
    cases.append(make(
        q1, "Q", org, M_SN, "Sehr geehrter Herr Beispielcalcit,", posted, "widerspruch",
        subject="Antrag auf Genehmigung zum Befahren des Waldweges „Alte Floßstraße“ – Ablehnung",
        ref=("Aktenzeichen", "KFA-431.12-0907/26"),
        body=[
            P("Sie möchten den Waldweg „Alte Floßstraße“ mit Ihrem Pkw befahren, um Ihr Wochenendgrundstück am Floßgraben "
              "zu erreichen. Diese Genehmigung erteile ich nicht."),
            P("Kraftfahrzeuge dürfen im Wald nur mit Erlaubnis fahren, und eine Ausnahme setzt ein besonderes Bedürfnis "
              "voraus. Ihr Grundstück erreichen Sie vom öffentlichen Parkplatz an der Floßmühle zu Fuß in etwa 600 "
              "Metern; schwere Lasten können Sie nach Absprache mit dem Revierförster anliefern lassen."),
        ],
        hand=iso(29), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Fritzsche, Kreisforstamt")),
        provision="§ 1 SächsVwVfZG mit § 41 Abs. 2 Satz 1 VwVfG", photo=True,
    ))  # fmt: skip

    # Q2 — MV, a procedure begun with a hearing before the Land's switch: the 3rd day (§ 120a VwVfG M-V). Posted Thu (−6)
    # → day 3 = Sun (−3) → Wed (+28); as a later procedure or with the fiction day moved: Thu (+29). Removal by Fri
    # (+128).
    q2 = "holdout5-municipal_decision-Q2"
    posted = drawn(q2, OFFICE_DAYS, on(-6))
    began, removal = on(-771), on(128)
    switch = law.LAND_VWVFG_OLD_PROCEDURES["MV"]
    assert began < switch
    org = authority("Landkreis Beispielbernsteinhagen", "Am Bollwerk 4", "17489", "Beispielbernsteinhagen", "MV",
                    ("Land Mecklenburg-Vorpommern · Der Landrat", "Untere Bauaufsichtsbehörde"), phone="03834 555 87-0",
                    email="bauaufsicht@lk-beispielbernsteinhagen.example", blz="15050500", account="8700600",
                    style="band", accent=(0, 85, 140))  # fmt: skip
    task = check(
        fixed_item(due=removal, region="MV", kind="task", nature="other", title="Bootssteg mit Überdachung zurückbauen",
                   rule="Compliance day the authority set as a calendar date."),
        iso(128),
    )  # fmt: skip
    cases.append(make(
        q2, "Q", org, M_MV, "Sehr geehrter Herr Musterazurit,", posted, "widerspruch",
        subject="Beseitigungsanordnung – überdachter Bootssteg am Ostufer, Flurstück 84/2, Flur 3",
        ref=("Aktenzeichen", "63-BA-2024/1189"),
        body=[
            P(f"mit unserem Anhörungsschreiben vom {de(began)} haben wir das Verfahren wegen des ohne Genehmigung "
              "errichteten, überdachten Bootsstegs an Ihrem Grundstück eingeleitet. Nach Auswertung Ihrer Stellungnahme "
              "und der Ortsbesichtigung ergeht folgender Bescheid:"),
            P(f"1. Sie haben den Bootssteg einschließlich der Überdachung **bis zum {de(removal)}** vollständig "
              "zurückzubauen und die Bauteile vom Grundstück zu entfernen.", indent=4),
            P("2. Erfüllen Sie diese Pflicht nicht rechtzeitig, wird ein Zwangsgeld von 1.500 € festgesetzt.", indent=4),
            P("Gründe: Der Steg ist 14 Meter lang und fest überdacht; er bedarf deshalb einer Genehmigung, die nicht "
              "erteilt werden kann, weil er im Gewässerschutzstreifen liegt. Die Frist lässt Ihnen Zeit, den Rückbau vor "
              "der Brutzeit im Röhricht mit einer Fachfirma abzustimmen."),
        ],
        hand=iso(28), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Lüdtke")), day_word="dritten",
        provision="§ 41 Abs. 2 Satz 1 VwVfG M-V", began=began,
        older=(f"Weil dieses Verfahren vor dem {de_long(switch)} eingeleitet wurde, gilt nach § 120a VwVfG M-V noch die "
               "frühere Fassung dieser Vorschrift."),
        extra_items=[tag_plain(task, "c01", "c04")], more_keys=[de(removal)],
        notes="The letter states when the procedure began, before Mecklenburg-Vorpommern's switch: the third day (c03).",
    ))  # fmt: skip

    # R1 — NI, Klage. Posted Mon (−2) → day 4 = Fri (+2), 1. Weihnachtstag, not moved → one month → Mon (+33). With the
    # fiction day moved: Mon (+5) → Thu (+36). The licence is to be handed in without delay: no date.
    r1 = "holdout5-municipal_decision-R1"
    posted = drawn(r1, OFFICE_DAYS, on(-2))
    org = authority("Landkreis Musterapatitstede", "Am Kreishaus 1", "26188", "Musterapatitstede", "NI",
                    ("Land Niedersachsen · Landkreis Musterapatitstede", "Straßenverkehrsamt – Fahrerlaubnisbehörde"),
                    phone="04486 555 36-0", email="fuehrerschein@lk-musterapatitstede.example", blz="28050100",
                    account="3600700", style="authority", accent=(20, 90, 60))  # fmt: skip
    hand_in = with_conventions(
        undated_item(
            kind="task", nature="other", title="Führerschein abliefern",
            spec=spec("relative", anchor="receipt"),
            derivation="The letter asks for the licence 'unverzüglich' (without undue delay) and names no day.",
        ),
        ["c11"],
    )  # fmt: skip
    cases.append(make(
        r1, "R", org, M_NI, "Sehr geehrter Herr Beispielcuprit,", posted, "klage",
        subject="Entziehung Ihrer Fahrerlaubnis der Klassen B, AM und L", ref=("Aktenzeichen", "FE-36.2-8812/26"),
        body=[
            P("die Ihnen erteilte Fahrerlaubnis der Klassen B, AM und L wird entzogen. Die sofortige Vollziehung dieser "
              "Entscheidung wird angeordnet."),
            P(f"Gründe: Am {de(on(-131))} wurden Sie als Fahrer eines Pkw mit einer Blutalkoholkonzentration von 1,74 "
              f"Promille angetroffen. Wir haben Sie deshalb aufgefordert, bis zum {de(on(-23))} das Gutachten einer "
              "amtlich anerkannten Begutachtungsstelle für Fahreignung vorzulegen. Das Gutachten liegt uns nicht vor. "
              "Wer ein zu Recht gefordertes Gutachten nicht beibringt, dessen fehlende Eignung darf die Behörde "
              "annehmen (§ 11 Abs. 8 FeV)."),
            P("Bis Ihre Eignung geklärt ist, gefährden Sie mit jeder Fahrt andere Verkehrsteilnehmer; deshalb kann nicht "
              "abgewartet werden, bis der Bescheid unanfechtbar ist. Ihren Führerschein haben Sie unverzüglich bei uns "
              "abzuliefern."),
        ],
        hand=iso(33), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Ohlendorf")),
        provision="§ 1 Abs. 1 NVwVfG mit § 41 Abs. 2 Satz 1 VwVfG",
        court="Verwaltungsgericht Musternatrolith, Am Schlossgraben 6, 26122 Musternatrolith",
        extra_items=[hand_in], extra=[("Telefon", "04486 555 36-14")],
        notes="Day 4 after posting is 1. Weihnachtstag; outside tax law it does not move.",
    ))  # fmt: skip

    # R2 — BB, a residence permit decision with an appointment to collect the card. Posted Thu (−6) → day 4 = Mon (−2) →
    # Thu (+29). Appointment Tue (+20), 10:30.
    r2 = "holdout5-municipal_decision-R2"
    posted = drawn(r2, OFFICE_DAYS, on(-6))
    pickup = on(20)
    org = authority("Landkreis Beispielfeldspatow", "Platz der Einheit 5", "16928", "Beispielfeldspatow", "BB",
                    ("Land Brandenburg · Landkreis Beispielfeldspatow", "Ausländerbehörde"), phone="03395 555 52-0",
                    email="auslaenderbehoerde@lk-beispielfeldspatow.example", blz="16050000", account="5200800",
                    style="logo", monogram="LF", accent=(160, 30, 40))  # fmt: skip
    visit = with_conventions(
        check(
            fixed_item(due=pickup, region="BB", kind="appointment", nature="appointment", title="Aufenthaltstitel abholen",
                       rule="Appointment the authority set.", time="10:30", money=93.0, appointment=True),
            iso(20),
        ),
        ["c01"],
    )  # fmt: skip
    cases.append(make(
        r2, "R", org, M_BB, "Sehr geehrter Herr Musterzinnober,", posted, "widerspruch",
        subject="Niederlassungserlaubnis – Ablehnung; Verlängerung Ihrer Aufenthaltserlaubnis",
        ref=("Aktenzeichen", "ABH-3.21-40917"), kind="residence_permit",
        body=[
            P("1. Ihren Antrag auf Erteilung einer Niederlassungserlaubnis lehne ich ab.", indent=4),
            P("2. Ihre Aufenthaltserlaubnis zur Beschäftigung als Fachkraft verlängere ich um zwei Jahre.", indent=4),
            P("Gründe: Eine Niederlassungserlaubnis für Fachkräfte setzt unter anderem voraus, dass Sie mindestens 36 "
              "Monate Pflichtbeiträge zur gesetzlichen Rentenversicherung gezahlt haben. Nach Ihrem Versicherungsverlauf "
              "sind es bisher 31 Monate. Die Voraussetzungen für die Verlängerung der Aufenthaltserlaubnis liegen vor."),
            P(f"Ihren neuen elektronischen Aufenthaltstitel können Sie am **{de_weekday(pickup)} um 10:30 Uhr** in "
              f"unserer Dienststelle, Zimmer 1.14, abholen. Bringen Sie bitte Ihren Reisepass und die Gebühr von "
              f"{eur(93)} mit; Sie können auch mit Karte zahlen."),
        ],
        hand=iso(29), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Paschke")),
        provision="§ 1 Abs. 1 VwVfGBbg mit § 41 Abs. 2 Satz 1 VwVfG", extra_items=[visit], amounts=[93.0],
        more_keys=[de(pickup)],
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 3 — social_decision (SGB X: the fourth day, no shift; one month)
# ==================================================================================================

S_GEN = Person("Waltraud Beispielaquamarin", "Kurparkstraße 21", "61348", "Musterspessartin")
S_BY = Person("Johanna Musterjadeit", "Kirchplatz 9", "84543", "Musterachatkirchen")
S_GEN2 = Person("Ingeborg Beispiellapis", "Am Steinbruch 7", "57072", "Beispielhalden")
S_SH = Person("Dennis Musterpegmatit", "Fördeblick 14", "24340", "Musteronyxförde")
S_HH = Person("Paul Beispielphonolith", "Kranichstieg 8", "22145", "Hamburg")
S_SN = Person("Sabine und Ralf Mustertrachyt", "Lindenauer Weg 30", "04720", "Beispielserpentinau")
S_GEN3 = Person("Elfriede Beispielepidot", "Wiesengrund 2", "34613", "Musterschwalmtal")
S_TH = Person("Luca Musterrhodonit", "Am Campus 4", "07743", "Beispielmalachit", extra="Wohnheim, Zimmer 312")

#: The rule of a benefit that the administrative courts hear: Widerspruch under the VwGO, notification under SGB X.
VWGO_SHIFT = "§ 57 Abs. 2 VwGO with § 222 Abs. 2 ZPO; § 26 Abs. 3 SGB X"


def _sgb_belehrung(variant: str, org: Org, *, at: str) -> tuple[str, list[str], str]:
    """The heading, the paragraphs and the key phrase of a social-law decision's Belehrung; ``at`` names the office."""
    where = f"{org.name}, {org.street}, {org.postcode} {org.city}"
    if variant == "O":
        return (
            "Rechtsbehelfsbelehrung",
            [
                "Möchten Sie diese Entscheidung überprüfen lassen, können Sie Widerspruch einlegen. Das ist innerhalb eines "
                "Monats möglich, nachdem Ihnen dieser Bescheid bekannt gegeben worden ist; der Widerspruch ist schriftlich "
                f"oder zur Niederschrift an folgende Stelle zu richten: {where}.",
                "Verschicken wir den Bescheid als Brief, ist er am vierten Tag nach der Übergabe an die Post bekannt gegeben "
                "(§ 37 Abs. 2 SGB X).",
            ],
            "Das ist innerhalb eines Monats möglich, nachdem Ihnen dieser Bescheid bekannt gegeben worden ist",
        )
    if variant == "P":
        return (
            "Rechtsbehelfsbelehrung",
            [
                "Gegen diesen Bescheid kann jede Person, die er betrifft, Widerspruch erheben. Die Frist beträgt einen Monat; "
                "sie beginnt mit der Bekanntgabe des Bescheids. Den Widerspruch können Sie schriftlich oder zur Niederschrift "
                f"{at} einlegen ({where}).",
                "Für die Bekanntgabe gilt: Ein im Inland mit der Post übermittelter Bescheid gilt am vierten Tag nach der "
                "Aufgabe zur Post als bekannt gegeben, außer er ist später oder gar nicht zugegangen.",
            ],
            "Die Frist beträgt einen Monat; sie beginnt mit der Bekanntgabe des Bescheids.",
        )
    if variant == "Q":
        return (
            "Rechtsbehelfsbelehrung",
            [
                f"Widerspruch kann binnen eines Monats nach Bekanntgabe erhoben werden – schriftlich oder zur Niederschrift "
                f"bei: {where}.",
                "Ein per Post versandter Bescheid gilt am vierten Tag nach Aufgabe zur Post als bekannt gegeben.",
            ],
            "Widerspruch kann binnen eines Monats nach Bekanntgabe erhoben werden",
        )
    return (
        "Rechtsbehelfsbelehrung",
        [
            f"Diese Entscheidung können Sie mit dem Widerspruch anfechten. Er ist innerhalb eines Monats ab Bekanntgabe {at} "
            "einzulegen, schriftlich oder zur Niederschrift.",
            "Bei Versand durch die Post gilt der Bescheid am vierten Tag nach der Aufgabe zur Post als bekannt gegeben.",
        ],
        "Er ist innerhalb eines Monats ab Bekanntgabe",
    )


def social_decision() -> list[Case]:
    cases: list[Case] = []

    def make(case_id: str, variant: str, org: Org, person: Person, salutation: str, posted: date, kind: str, *,
             subject: str, refs: list[tuple[str, str]], body: list[Block], hand: str, sign: Sign, at: str,
             amounts: list[float] | None = None, extra_items: list[dict[str, Any]] | None = None,
             more_keys: list[str] | None = None, rule: str | None = None, shift_citation: str | None = None,
             extra: list[tuple[str, str]] | None = None, date_label: str = "Datum", photo: bool = False,
             notes: str = "") -> Case:  # fmt: skip
        item = check(
            objection_item(posted=posted, scope="sgbx", remedy="widerspruch", region=org.region, title="Widerspruchsfrist",
                           rule=rule, shift_citation=shift_citation),
            hand,
        )  # fmt: skip
        item = tag_remedy(item, posted=posted, scope="sgbx", region=org.region)
        heading, belehrung, key = _sgb_belehrung(variant, org, at=at)
        info, date_line, blocks = compose(variant, org, posted, refs, body, heading, belehrung, sign, extra=extra,
                                          date_label=date_label,
                                          pointer="Wie Sie Widerspruch einlegen können, steht auf der Rückseite.")  # fmt: skip
        letter = Letter(org=org, recipient=person, info=info, subject=subject, salutation=salutation,
                        date_line=date_line, blocks=blocks, style=STYLES[variant], created=created(posted),
                        running_ref=" ".join(refs[0]))  # fmt: skip
        return _case(
            case_id, "social_decision", variant, letter,
            truth(kind=kind, sender=org.name, document_date=posted, references=refs, amounts=amounts or [],
                  remedy="widerspruch", items=[item, *(extra_items or [])]),
            org.region, [de(posted), refs[0][1], key, *(more_keys or [])], photo=photo, notes=notes,
        )  # fmt: skip

    # O1 — Krankenkasse, Land unknown (photo). Posted Thu (−6) → day 4 = Mon (−2) → Thu (+29).
    o1 = "holdout5-social_decision-O1"
    posted = drawn(o1, OFFICE_DAYS, on(-6))
    org = authority("BKK Musterspessartin", "Am Kurpark 5", "61348", "Musterspessartin", None,
                    ("Betriebskrankenkasse (Musterausgabe)", "Team Hilfsmittel"), phone="06172 555 90-0",
                    email="hilfsmittel@bkk-musterspessartin.example", blz="50050201", account="9000300",
                    kind="health_insurer", style="logo", monogram="BM", accent=(0, 105, 120),
                    legal=("Körperschaft des öffentlichen Rechts",))  # fmt: skip
    cases.append(make(
        o1, "O", org, S_GEN, "Sehr geehrte Frau Beispielaquamarin,", posted, "health_insurance",
        subject="Ihre Versorgung mit Hörgeräten – Kosten über dem Festbetrag", refs=[("Versichertennummer", "S204411873")],
        body=[
            P(f"für Ihre beiden neuen Hörgeräte übernehmen wir den Festbetrag von **{eur(1_494.20)}**. Ihr Hörakustiker "
              "rechnet ihn direkt mit uns ab."),
            P("Die Mehrkosten für die von Ihnen gewählten Geräte mit Akku und App-Steuerung übernehmen wir nicht. Nach dem "
              "Anpassbericht verstehen Sie mit dem aufzahlungsfreien Gerät im Sprachtest ebenso gut; die höheren Kosten "
              "entfallen auf Komfortfunktionen, die wir nach § 33 SGB V nicht bezahlen dürfen."),
        ],
        hand=iso(29), sign=Sign("Mit freundlichen Grüßen", ("Ihre BKK Musterspessartin",)), at="bei uns",
        amounts=[1_494.20], photo=True,
    ))  # fmt: skip

    # O2 — Elterngeldstelle, BY, with a day to send the income papers. Posted Fri (−5) → day 4 = Tue (−1) → Fri (+30).
    # Papers by Fri (+51), a working day in Bayern.
    o2 = "holdout5-social_decision-O2"
    posted = drawn(o2, OFFICE_DAYS, on(-5))
    born, submit = on(-74), on(51)
    org = authority("Familienamt Musterachatkirchen", "Marktplatz 6", "84543", "Musterachatkirchen", "BY",
                    ("Freistaat Bayern", "Elterngeldstelle"), phone="08631 555 72-0",
                    email="elterngeld@familienamt-musterachatkirchen.bayern.example", blz="70050000", account="7200900",
                    bank="Staatsoberkasse Bayern (Muster)", style="authority", accent=(0, 100, 170))  # fmt: skip
    task = check(
        fixed_item(due=submit, region="BY", kind="task", nature="declaration",
                   title="Einkommensnachweise für das Elterngeld einreichen",
                   rule="Submission day the authority set as a calendar date."),
        iso(51),
    )  # fmt: skip
    cases.append(make(
        o2, "O", org, S_BY, "Sehr geehrte Frau Musterjadeit,", posted, "social_insurance",
        subject="Elterngeld für Ihre Tochter Frieda – vorläufige Bewilligung", refs=[("Aktenzeichen", "EG-26-118604")],
        extra=[("Sachbearbeitung", "Herr Kirchmayr")],
        body=[
            P(f"für Ihre am {de(born)} geborene Tochter Frieda bewilligen wir Ihnen Basiselterngeld für den 1. bis 12. "
              f"Lebensmonat in Höhe von **{eur(1_318.40)}** monatlich."),
            P("Neben Ihrem Gehalt hatten Sie im Bemessungszeitraum Einkünfte aus selbständiger Arbeit, über die noch kein "
              "Steuerbescheid vorliegt. Die Bewilligung ist deshalb vorläufig (§ 8 Abs. 3 BEEG)."),
            P(f"Bitte senden Sie uns **bis zum {de(submit)}** Ihren Einkommensteuerbescheid für {LAST_YEAR} oder, wenn er "
              f"bis dahin nicht vorliegt, Ihre Einnahmenüberschussrechnung für {LAST_YEAR}. Danach entscheiden wir "
              "abschließend; zu viel gezahltes Elterngeld wäre zu erstatten."),
        ],
        hand=iso(30), sign=Sign("Mit freundlichen Grüßen", ("Ihre Elterngeldstelle",)), at="beim Familienamt",
        amounts=[1_318.40], extra_items=[tag_plain(task, "c01", "c04")], more_keys=[de(submit)],
    ))  # fmt: skip

    # P1 — Rentenversicherung, Land unknown, with a repayment day. Posted Fri (−5) → day 4 = Tue (−1) → Fri (+30).
    # Repayment by Mon (+54).
    p1 = "holdout5-social_decision-P1"
    posted = drawn(p1, OFFICE_DAYS, on(-5))
    repay = on(54)
    org = authority("Rentenversicherung Musterjaspis-Süd", "Jaspisallee 40", "57074", "Beispielhalden", None,
                    ("Gesetzliche Rentenversicherung (Musterausgabe)", "Renten an Hinterbliebene"), phone="0271 555 60-0",
                    email="hinterbliebene@rv-musterjaspis.example", blz="46050000", account="6000400",
                    bank="Bundeskasse (Muster)", style="band", accent=(0, 70, 140),
                    legal=("Körperschaft des öffentlichen Rechts",))  # fmt: skip
    pay = check(
        fixed_item(due=repay, region=None, kind="payment", nature="payment", money=1_070.30,
                   title="Überzahlte Witwenrente zurückzahlen", rule="Repayment day the insurer set as a calendar date."),
        iso(54),
    )  # fmt: skip
    cases.append(make(
        p1, "P", org, S_GEN2, "Sehr geehrte Frau Beispiellapis,", posted, "social_insurance",
        subject="Ihre große Witwenrente – Neuberechnung und Rückforderung",
        refs=[("Versicherungsnummer", "65 110457 B 228")], extra=[("Rentenzeichen", "WR-04")],
        body=[
            P(f"Ihr Arbeitgeber hat uns Ihr Arbeitsentgelt für {YEAR} gemeldet. Es ist höher als das Einkommen, das wir "
              f"bisher auf Ihre Witwenrente angerechnet haben. Ab dem {de(date(YEAR, 7, 1))} mindert sich Ihre Rente "
              f"deshalb um {eur(214.06)} monatlich; ab der Zahlung für Dezember erhalten Sie **{eur(902.18)}**."),
            P(f"Den bisherigen Bescheid heben wir insoweit auf (§ 48 Abs. 1 SGB X). Für Juli bis November {YEAR} haben "
              f"wir Ihnen zusammen **{eur(1_070.30)}** zu viel gezahlt; diesen Betrag fordern wir zurück (§ 50 Abs. 1 "
              "SGB X)."),
            P(f"Bitte überweisen Sie den Betrag **bis zum {de(repay)}** auf unser Konto IBAN {iban_grouped(org.iban)} und "
              "geben Sie Ihre Versicherungsnummer an. Können Sie ihn nicht auf einmal zahlen, rufen Sie uns an; eine "
              "Ratenzahlung ist möglich."),
        ],
        hand=iso(30), sign=Sign("Mit freundlichen Grüßen", ("Ihre Rentenversicherung",)), at="bei uns",
        amounts=[1_070.30, 902.18], extra_items=[tag_plain(pay, "c01", "c04")], more_keys=[de(repay)],
    ))  # fmt: skip

    # P2 — Jobcenter, SH. Posted Thu (−6) → day 4 = Mon (−2) → Thu (+29).
    p2 = "holdout5-social_decision-P2"
    posted = drawn(p2, OFFICE_DAYS, on(-6))
    org = authority("Jobcenter Musteronyxförde", "Hafenspeicher 2", "24340", "Musteronyxförde", "SH",
                    ("Land Schleswig-Holstein · Kreis Musteronyxförde", "Jobcenter – Leistungen nach dem SGB II"),
                    phone="04351 555 21-0", email="leistung@jobcenter-musteronyxfoerde.example", blz="21050000",
                    account="2100700", style="minimal", accent=(0, 80, 130))  # fmt: skip
    rent_day = date(YEAR, 12, 1)
    cases.append(make(
        p2, "P", org, S_SH, "Sehr geehrter Herr Musterpegmatit,", posted, "social_insurance",
        subject=f"Änderungsbescheid – Bedarf für Unterkunft und Heizung ab {de(rent_day)}",
        refs=[("BG-Nummer", "21304//0088172")], extra=[("Team", "Leistung 3")],
        body=[
            P(f"Ihr Vermieter hat die Grundmiete Ihrer Wohnung zum {de(rent_day)} um 38,00 € erhöht. Die neue "
              "Bruttokaltmiete von 512,00 € liegt innerhalb der Grenze, die wir für einen Ein-Personen-Haushalt als "
              "angemessen ansehen; wir berücksichtigen sie deshalb vollständig."),
            P(f"Ihr monatlicher Anspruch auf Leistungen nach dem SGB II steigt ab Dezember {YEAR} auf **{eur(1_004)}**. "
              f"Den Unterschiedsbetrag von {eur(38)} für Dezember überweisen wir in den nächsten Tagen."),
        ],
        hand=iso(29), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Feddersen")), at="beim Jobcenter",
        amounts=[1_004.0, 38.0],
    ))  # fmt: skip

    # Q1 — Versorgungsamt, HH (photo). Posted Fri (−5) → day 4 = Tue (−1) → Fri (+30).
    q1 = "holdout5-social_decision-Q1"
    posted = drawn(q1, OFFICE_DAYS, on(-5))
    org = authority("Versorgungsamt Beispieltopasfleth", "Topasfleet 12", "22145", "Hamburg", "HH",
                    ("Freie und Hansestadt Hamburg", "Versorgungsamt – Schwerbehindertenrecht"), phone="040 555 963-0",
                    email="schwerbehindertenrecht@versorgungsamt-beispieltopasfleth.hamburg.example", blz="20050000",
                    account="9630100", style="band", accent=(170, 25, 40))  # fmt: skip
    cases.append(make(
        q1, "Q", org, S_HH, "Sehr geehrter Herr Beispielphonolith,", posted, "social_insurance",
        subject="Feststellung des Grades der Behinderung", refs=[("Aktenzeichen", "VA-SB 74 0512 6")],
        date_label="Bescheid vom",
        body=[
            P("auf Ihren Antrag stellen wir bei Ihnen einen Grad der Behinderung (GdB) von **40** fest. Wir haben "
              "berücksichtigt:"),
            P("– Funktionsbehinderung der Wirbelsäule nach Bandscheibenschaden (Einzel-GdB 30)", indent=4, gap=0.6),
            P("– Schwerhörigkeit beidseitig mit Hörgeräten (Einzel-GdB 20)", indent=4),
            P("Schwerbehindert ist, wessen GdB wenigstens 50 beträgt; das ist bei Ihnen nicht der Fall. Bei der Agentur "
              "für Arbeit können Sie beantragen, schwerbehinderten Menschen gleichgestellt zu werden."),
        ],
        hand=iso(30), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Lammerding")), at="beim Versorgungsamt",
        photo=True,
    ))  # fmt: skip

    # Q2 — Wohngeld, SN: the administrative courts hear it, SGB X dates the notification. Posted Thu (−6) → day 4 = Mon
    # (−2) → Thu (+29).
    q2 = "holdout5-social_decision-Q2"
    posted = drawn(q2, OFFICE_DAYS, on(-6))
    org = authority("Stadt Beispielserpentinau", "Markt 1", "04720", "Beispielserpentinau", "SN",
                    ("Freistaat Sachsen · Stadt Beispielserpentinau", "Wohngeldbehörde"), phone="03431 555 31-0",
                    email="wohngeld@beispielserpentinau.sachsen.example", blz="86050000", account="3100200",
                    style="logo", monogram="SB", accent=(0, 110, 60))  # fmt: skip
    start, end = date(YEAR, 12, 1), date(NEXT_YEAR, 11, 30)
    cases.append(make(
        q2, "Q", org, S_SN, "Sehr geehrte Frau Mustertrachyt, sehr geehrter Herr Mustertrachyt,", posted,
        "social_insurance", subject=f"Wohngeld (Mietzuschuss) für die Zeit vom {de(start)} bis {de(end)}",
        refs=[("Wohngeldnummer", "WG 4720-26-1133")], date_label="Datum des Bescheids",
        body=[
            P(f"auf Ihren Antrag vom {de(on(-55))} bewilligen wir Ihnen für den genannten Zeitraum Wohngeld von "
              f"**{eur(318)}** monatlich."),
            P("Berücksichtigt sind vier Haushaltsmitglieder, eine Bruttokaltmiete von 845,00 €, das Einkommen aus der "
              "Beschäftigung von Herrn Mustertrachyt und das Elterngeld von Frau Mustertrachyt. Das Wohngeld überweisen "
              "wir jeweils zum Monatsanfang im Voraus."),
        ],
        hand=iso(29), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Kühnel")), at="bei der Wohngeldbehörde",
        amounts=[318.0],
        rule="Widerspruch against a Wohngeld decision: one month after its Bekanntgabe (§ 70 Abs. 1 VwGO). Wohngeld is a "
             "benefit under the SGB (§ 68 Nr. 10 SGB I), so the posted decision is notified on the day § 37 Abs. 2 SGB X "
             "gives.",
        shift_citation=VWGO_SHIFT,
    ))  # fmt: skip

    # R1 — Pflegekasse, Land unknown. Posted Mon (−2) → day 4 = Fri (+2), 1. Weihnachtstag, not moved → one month → Mon
    # (+33). With the fiction day moved: Mon (+5) → Thu (+36).
    r1 = "holdout5-social_decision-R1"
    posted = drawn(r1, OFFICE_DAYS, on(-2))
    org = authority("Pflegekasse bei der Beispielgabbro Ersatzkasse", "Gabbroweg 3", "34613", "Musterschwalmtal", None,
                    ("Soziale Pflegeversicherung (Musterausgabe)", "Leistungen bei Pflegebedürftigkeit"),
                    phone="0800 555 4477", email="pflege@beispielgabbro-ek.example", blz="52050000", account="4477000",
                    kind="health_insurer", style="authority", accent=(90, 40, 110),
                    legal=("Körperschaft des öffentlichen Rechts",))  # fmt: skip
    cases.append(make(
        r1, "R", org, S_GEN3, "Sehr geehrte Frau Beispielepidot,", posted, "health_insurance",
        subject="Ihr Antrag auf einen höheren Pflegegrad", refs=[("Versichertennummer", "E730264195")],
        extra=[("Ihr Kontakt", "Pflegeberatung, 0800 555 4477")],
        body=[
            P(f"nach dem Gutachten des Medizinischen Dienstes vom {de(on(-27))} bleibt es bei **Pflegegrad 2**. Die "
              "Gutachterin hat bei ihrem Hausbesuch 41,25 gewichtete Punkte ermittelt; für Pflegegrad 3 sind mindestens "
              "47,5 Punkte nötig."),
            P(f"Ihr Pflegegeld von {eur(347)} monatlich zahlen wir unverändert weiter. Das Gutachten legen wir bei. Ändert "
              "sich Ihr Zustand, können Sie jederzeit einen neuen Antrag stellen."),
        ],
        hand=iso(33), sign=Sign("Freundliche Grüße", ("Ihre Pflegekasse",)), at="bei der Pflegekasse", amounts=[347.0],
        notes="Day 4 after posting is 1. Weihnachtstag; outside tax law it does not move.",
    ))  # fmt: skip

    # R2 — BAföG, TH: the administrative courts hear it, SGB X dates the notification. Posted Fri (−5) → day 4 = Tue (−1)
    # → Fri (+30).
    r2 = "holdout5-social_decision-R2"
    posted = drawn(r2, OFFICE_DAYS, on(-5))
    org = authority("Amt für Ausbildungsförderung Beispielmalachit", "Mensaplatz 1", "07743", "Beispielmalachit", "TH",
                    ("Freistaat Thüringen · Studierendenwerk Beispielmalachit", "Amt für Ausbildungsförderung"),
                    phone="03641 555 18-0", email="bafoeg@stw-beispielmalachit.example", blz="82050000",
                    account="1800900", style="band", accent=(30, 90, 140))  # fmt: skip
    cases.append(make(
        r2, "R", org, S_TH, "Sehr geehrter Herr Musterrhodonit,", posted, "social_insurance",
        subject=f"Ausbildungsförderung nach dem BAföG – Bewilligungszeitraum Oktober {YEAR} bis September {NEXT_YEAR}",
        refs=[("Förderungsnummer", "418 26 07731")], extra=[("Sachbearbeiterin", "Frau Grabowski")],
        body=[
            P("für Ihr Bachelorstudium Werkstoffwissenschaft an der Hochschule Beispielmalachit bewilligen wir Ihnen für "
              f"den genannten Zeitraum Ausbildungsförderung von **{eur(612)}** monatlich."),
            P("Ihr Bedarf beträgt 992,00 € (Grundbedarf 475,00 €, Wohnen 380,00 €, Zuschläge zur Kranken- und "
              "Pflegeversicherung 137,00 €). Darauf rechnen wir das Einkommen Ihrer Eltern mit 380,00 € an. Die Hälfte "
              "erhalten Sie als Zuschuss, die andere Hälfte als zinsloses Staatsdarlehen."),
            P(f"Die Beträge für Oktober bis Dezember {YEAR} zahlen wir in den nächsten Tagen nach."),
        ],
        hand=iso(30), sign=Sign("Mit freundlichen Grüßen", ("Ihr BAföG-Amt",)), at="beim Amt für Ausbildungsförderung",
        amounts=[612.0],
        rule="Widerspruch against a BAföG decision: one month after its Bekanntgabe (§ 70 Abs. 1 VwGO). Ausbildungsförderung "
             "is a benefit under the SGB (§ 68 Nr. 1 SGB I), so the posted decision is notified on the day § 37 Abs. 2 "
             "SGB X gives.",
        shift_citation=VWGO_SHIFT,
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 4 — fine_bussgeld (OWiG: Einspruch two weeks after Zustellung, § 67 Abs. 1 OWiG, § 43 StPO)
# ==================================================================================================

F_BY = Person("Florian Beispieldiorit", "Mühlbachweg 11", "86152", "Beispielzirkonach")
F_NW = Person("Nadine Musterbiotit", "Siepenstraße 48", "58095", "Musterhämatitsiepen")
F_SN = Person("Tom Beispieltitanit", "Talstraße 3a", "09496", "Musterporphyrtal")
F_HE = Person("Sandra Mustermagnesit", "Rosengasse 17", "35390", "Beispielsmaragdhof")
F_BE = Person("Viktor Beispielkaolin", "Andraditstraße 62", "10247", "Berlin")
F_BW = Person("Heike Musterhornblende", "Im Wiesental 5", "79312", "Musterpyritzell")
F_NI = Person("Arne Beispielolivin", "Moorweg 23", "27404", "Beispielrubinstedt")
F_TH = Person("Yasemin Mustergips", "Anger 8", "99084", "Beispielamethystleben")

#: Zustellung by Postzustellungsurkunde on a day after the Bescheid's date; Sunday (−3) left out.
SERVICE_DAYS = tuple(n for n in range(-6, 1) if n != -3)


def _fine_days(case_id: str, letters: tuple[date, ...], served: tuple[date, ...] | None, letter: date,
               service: date) -> tuple[date, date]:  # fmt: skip
    """The Bescheid's date, then the Zustellung day (a later day up to ``TODAY``), drawn in that order."""
    rng = rng_for(SPLIT, case_id)
    d = rng.choice(letters)
    s = rng.choice(served if served is not None else tuple(on(n) for n in SERVICE_DAYS if on(n) > d))
    assert (d, s) == (letter, service), (case_id, d, s)
    return d, s


def _fine_belehrung(variant: str, org: Org) -> tuple[list[Block], str]:
    """The Belehrung of a Bußgeldbescheid in the variant's layout, and its key phrase."""
    if variant == "O":
        return [
            H("Rechtsbehelfsbelehrung", size=9.6),
            P(
                "Dieser Bußgeldbescheid lässt sich mit dem Einspruch anfechten. Er muss binnen zwei Wochen nach der Zustellung "
                f"schriftlich oder zur Niederschrift {bei(org.name)} eingelegt werden. Versäumen Sie das, wird der "
                "Bescheid rechtskräftig und kann vollstreckt werden.",
                size=8.7,
            ),
        ], "Er muss binnen zwei Wochen nach der Zustellung"
    if variant == "P":
        return [
            H("Belehrung über den Einspruch", size=9.6),
            P(
                "Die Einspruchsfrist beträgt zwei Wochen; sie beginnt mit dem Tag der Zustellung dieses Bescheids. Richten "
                f"Sie Ihren Einspruch schriftlich an {org.name}, {org.street}, {org.postcode} {org.city}, oder erklären Sie "
                "ihn dort zur Niederschrift.",
                size=8.7,
            ),
            P(
                "Auf einen Einspruch hin kann die Behörde den Bescheid zurücknehmen oder die Sache an die "
                "Staatsanwaltschaft abgeben; danach entscheidet das Amtsgericht.",
                size=8.7,
            ),
        ], "Die Einspruchsfrist beträgt zwei Wochen; sie beginnt mit dem Tag der Zustellung"
    if variant == "Q":
        return [
            Box(
                lines=(
                    "Rechtsbehelfsbelehrung",
                    f"Einspruch: binnen zwei Wochen ab Zustellung, schriftlich oder zur Niederschrift {bei(org.name)}.",
                    "Ohne fristgerechten Einspruch wird der Bescheid rechtskräftig und vollstreckbar.",
                )
            ),
        ], "Einspruch: binnen zwei Wochen ab Zustellung"
    return [
        P(
            "**Rechtsbehelfsbelehrung:** Sie können innerhalb von zwei Wochen nach Zustellung Einspruch einlegen. Er ist "
            f"{bei(org.name)} schriftlich oder zur Niederschrift einzulegen. Das Amtsgericht kann über einen Einspruch "
            "durch Beschluss entscheiden, wenn weder Sie noch die Staatsanwaltschaft dem widersprechen.",
            size=8.7,
        ),
    ], "innerhalb von zwei Wochen nach Zustellung Einspruch einlegen"


def fine_bussgeld() -> list[Case]:
    cases: list[Case] = []

    def make(case_id: str, variant: str, org: Org, person: Person, salutation: str, letter_date: date, served: date,
             subject_extra: str, facts: tuple[tuple[str, str], ...], charge: str, rules: str, fine: float, hand: str,
             az: str, initials: str, *, plate: str = "", register: str = "", notes: str = "") -> Case:  # fmt: skip
        objection = check(
            event_period_item(
                event=served, amount=2, unit="weeks", region=org.region, kind="deadline", nature="objection",
                title="Einspruch gegen den Bußgeldbescheid", anchor="explicit_date",
                rule="Einspruch against a Bußgeldbescheid: two weeks after its Zustellung (§ 67 Abs. 1 OWiG), served "
                     "with a Postzustellungsurkunde on the day the carrier noted on the envelope; counted under § 43 StPO "
                     "with § 46 Abs. 1 OWiG.",
                shift_citation="§ 43 Abs. 2 StPO i.V.m. § 46 Abs. 1 OWiG",
            ),
            hand,
        )  # fmt: skip
        fee, costs = max(25.0, round(fine * 0.05, 2)), 3.50
        total = round(fine + fee + costs, 2)
        payment = undated_item(
            kind="payment", nature="payment", title="Geldbuße mit Gebühr und Auslagen zahlen", amount=total,
            spec=spec("relative", anchor="explicit_date", amount=2, unit="weeks", shift=True),
            derivation="Due two weeks after the Bescheid becomes final; when that is depends on whether an Einspruch "
                       "is lodged, so no single day can be given.",
        )  # fmt: skip
        refs = [("Aktenzeichen", az), *([("Kennzeichen", plate)] if plate else [])]
        table = Table(rows=(("Geldbuße", eur_plain(fine)), ("Gebühr nach § 107 Abs. 1 OWiG", eur_plain(fee)),
                            ("Auslagen (Zustellung)", eur_plain(costs)), ("Zu zahlen insgesamt", eur_plain(total))),
                      header=("Festsetzung", "Euro"), bold_rows=(3,), rule_before=(3,), value_width=30)  # fmt: skip
        pay = (f"Zahlen Sie den Gesamtbetrag erst, wenn der Bescheid rechtskräftig ist, und dann innerhalb von zwei "
               f"Wochen auf das Konto IBAN {iban_grouped(org.iban)} unter Angabe des Aktenzeichens.")  # fmt: skip
        belehrung, key = _fine_belehrung(variant, org)
        facts_table = Table(rows=facts, header=("Tatvorwurf", ""), value_width=116, value_align="L", size=8.6)
        if variant == "O":
            info, date_line = [("Datum", de(letter_date)), *refs], None
            blocks: list[Block] = [facts_table, P(charge), P(f"Bußgeldvorschriften: {rules}", size=8.4), table,
                                   P(" ".join(x for x in (register, pay) if x)), *belehrung]  # fmt: skip
        elif variant == "P":
            info, date_line = list(refs), f"{org.city}, den {de(letter_date)}"
            blocks = [P(salutation), P(charge), facts_table, P(f"Angewendete Vorschriften: {rules}", size=8.4), table,
                      P(pay), *([P(register)] if register else []), *belehrung]  # fmt: skip
        elif variant == "Q":
            info, date_line = [*refs, ("Erlassen am", de(letter_date))], None
            blocks = [facts_table, P(f"Vorwurf: {charge}"), P(f"Rechtsgrundlagen: {rules}", size=8.4), table,
                      P(" ".join(x for x in (register, pay) if x)), *belehrung]  # fmt: skip
        else:
            info, date_line = [*refs, ("Bescheid vom", de(letter_date))], None
            blocks = [P(salutation), P(charge), facts_table, P(f"Vorschriften: {rules}", size=8.4), table,
                      P(" ".join(x for x in (register, pay) if x)), *belehrung]  # fmt: skip
        blocks.append(Envelope(sender=org.name, recipient=person, reference=az, note=f"zugestellt am {de(served)}",
                               initials=initials))  # fmt: skip
        letter = Letter(org=org, recipient=person, info=info, subject="Bußgeldbescheid", date_line=date_line,
                        subject_extra=(subject_extra,), blocks=blocks, style=STYLES[variant],
                        created=created(letter_date), running_ref=f"Az. {az}")  # fmt: skip
        return _case(
            case_id, "fine_bussgeld", variant, letter,
            truth(kind="fine", sender=org.name, document_date=letter_date, references=refs, amounts=[total, fine],
                  remedy="einspruch", items=[tag_fine(objection)], optional_items=[payment]),
            org.region, [de(letter_date), key, de(served), az],
            notes=notes or "The Zustellung day is on the envelope on the last page; the Bescheid's own date is earlier.",
        )  # fmt: skip

    def office(name: str, street: str, postcode: str, city: str, region: str, head: tuple[str, ...], blz: str,
               account: str, mail: str, style: str, accent: tuple[int, int, int]) -> Org:  # fmt: skip
        return authority(name, street, postcode, city, region, head, phone=f"0800 555 {account[:4]}",
                         email=f"bussgeld@{mail}.example", blz=blz, account=account, style=style, accent=accent)  # fmt: skip

    # O1 — BY: Bescheid Thu (−6), served Wed (0) → two weeks → Wed (+14) is Heilige Drei Könige in Bayern → Thu (+15).
    o1 = "holdout5-fine_bussgeld-O1"
    d, s = _fine_days(o1, OFFICE_DAYS, None, on(-6), on(0))
    cases.append(make(
        o1, "O", office("Zentrale Bußgeldstelle Beispielzirkonach", "Zirkonring 2", "86150", "Beispielzirkonach", "BY",
                        ("Freistaat Bayern", "Zentrale Bußgeldstelle"), "72050000", "8615000",
                        "zbs-beispielzirkonach.bayern", "authority", (0, 90, 160)),
        F_BY, "Sehr geehrter Herr Beispieldiorit,", d, s, "wegen einer Verkehrsordnungswidrigkeit (§ 65 OWiG)",
        (("Tatzeit", f"{de(on(-40))}, 16:48 Uhr"), ("Tatort", "Beispielzirkonach, Staatsstraße 2035, Ortsausgang Nord"),
         ("Fahrzeug", "A-FD 2718, Pkw")),
        "Sie haben außerhalb geschlossener Ortschaften die zulässige Höchstgeschwindigkeit von 100 km/h um 31 km/h "
        "überschritten. Die Messung erfolgte mit einem geeichten Lasermessgerät; Toleranz ist abgezogen.",
        "§§ 3 Abs. 3, 49 StVO; § 24 Abs. 1, 3 Nr. 5 StVG; Nr. 11.3.6 BKat", 180.0, iso(15), "ZBS-26.4471.093", "Hb.",
        plate="A-FD 2718", register="Der Verstoß wird mit einem Punkt im Fahreignungsregister eingetragen.",
        notes="Served on the last day of the drawing window; two weeks later is a holiday in Bayern only.",
    ))  # fmt: skip

    # O2 — NW: dog off the lead; Bescheid Mon (−2), served Wed (0) → Wed (+14).
    o2 = "holdout5-fine_bussgeld-O2"
    d, s = _fine_days(o2, OFFICE_DAYS, None, on(-2), on(0))
    cases.append(make(
        o2, "O", office("Stadt Musterhämatitsiepen", "Rathausplatz 4", "58095", "Musterhämatitsiepen", "NW",
                        ("Stadt Musterhämatitsiepen", "Ordnungsamt – Bußgeldstelle"), "45050001", "5809500",
                        "musterhaematitsiepen", "logo", (150, 30, 30)),
        F_NW, "Sehr geehrte Frau Musterbiotit,", d, s, "wegen einer Ordnungswidrigkeit nach dem Landeshundegesetz",
        (("Tatzeit", f"{de(on(-58))}, 08:15 Uhr"), ("Tatort", "Musterhämatitsiepen, Kinderspielplatz Am Siepen"),
         ("Hund", "Rhodesian Ridgeback, Rüde, Chip-Nr. 276 0981 4402 117")),
        "Sie haben Ihren großen Hund auf einem Kinderspielplatz frei laufen lassen, obwohl dort Hunde nicht mitgeführt "
        "werden dürfen. Ein Mitarbeiter des Ordnungsdienstes hat Sie angetroffen und angehört.",
        "§ 2 Abs. 3, § 20 Abs. 1 Nr. 3 Landeshundegesetz NRW; §§ 17, 35 OWiG", 100.0, iso(14), "32.1-OW 6610/26", "Kw.",
    ))  # fmt: skip

    # P1 — SN: phone on a bicycle; Bescheid Fri (−5), served Tue (−1) → Tue (+13).
    p1 = "holdout5-fine_bussgeld-P1"
    d, s = _fine_days(p1, OFFICE_DAYS, None, on(-5), on(-1))
    cases.append(make(
        p1, "P", office("Landratsamt Musterporphyrtal", "Porphyrstraße 1", "09496", "Musterporphyrtal", "SN",
                        ("Freistaat Sachsen · Landkreis Musterporphyrtal", "Bußgeldbehörde"), "87050000", "9496000",
                        "lra-musterporphyrtal.sachsen", "band", (0, 110, 70)),
        F_SN, "Sehr geehrter Herr Beispieltitanit,", d, s, "wegen einer Verkehrsordnungswidrigkeit (§ 65 OWiG)",
        (("Tatzeit", f"{de(on(-35))}, 17:30 Uhr"), ("Tatort", "Musterporphyrtal, Bahnhofstraße / Ecke Talweg"),
         ("Fahrzeug", "Fahrrad")),
        "Sie haben als Radfahrer ein Mobiltelefon in der Hand gehalten und benutzt.",
        "§§ 23 Abs. 1a, 49 StVO; § 24 Abs. 1 StVG; Nr. 246.3 BKat", 55.0, iso(13), "BG 2026/71904", "Fi.",
        register="Eine Eintragung im Fahreignungsregister erfolgt nicht.",
    ))  # fmt: skip

    # P2 — HE: too close behind; Bescheid Thu (−6), served Sat (−4) → two weeks → Sat (+10) → Mon (+12).
    p2 = "holdout5-fine_bussgeld-P2"
    d, s = _fine_days(p2, (on(-6),), (on(-5), SATURDAY), on(-6), SATURDAY)
    cases.append(make(
        p2, "P", office("Regierungspräsidium Beispielsmaragdhof", "Smaragdweg 20", "35390", "Beispielsmaragdhof", "HE",
                        ("Land Hessen", "Regierungspräsidium Beispielsmaragdhof – Zentrale Bußgeldstelle"), "50050000",
                        "3539000", "rp-beispielsmaragdhof.hessen", "authority", (0, 60, 120)),
        F_HE, "Sehr geehrte Frau Mustermagnesit,", d, s, "wegen einer Verkehrsordnungswidrigkeit (§ 65 OWiG)",
        (("Tatzeit", f"{de(on(-33))}, 10:05 Uhr"), ("Tatort", "BAB 5, km 471,2, Fahrtrichtung Süd"),
         ("Fahrzeug", "GI-SM 914, Pkw"), ("Geschwindigkeit", "113 km/h")),
        "Sie haben bei einer Geschwindigkeit von mehr als 100 km/h den erforderlichen Abstand zum vorausfahrenden "
        "Fahrzeug nicht eingehalten; er betrug weniger als drei Zehntel des halben Tachowertes.",
        "§§ 4 Abs. 1, 49 StVO; § 24 Abs. 1 StVG; Nr. 12.6.3 BKat", 240.0, iso(12), "RPS-BG 504.338.21", "Ah.",
        plate="GI-SM 914", register="Im Fahreignungsregister wird der Verstoß mit einem Punkt vermerkt.",
        notes="Served on a Saturday; two weeks later is again a Saturday, so the end moves to Monday.",
    ))  # fmt: skip

    # Q1 — BE: misuse of flats as holiday lets; Bescheid Mon (−2), served Tue (−1) → Tue (+13).
    q1 = "holdout5-fine_bussgeld-Q1"
    d, s = _fine_days(q1, OFFICE_DAYS, None, on(-2), on(-1))
    cases.append(make(
        q1, "Q", office("Bezirksamt Musterandradit von Berlin", "Andraditplatz 1", "10247", "Berlin", "BE",
                        ("Land Berlin · Bezirksamt Musterandradit", "Wohnungsaufsicht – Bußgeldstelle"), "10050000",
                        "1024700", "ba-musterandradit.berlin", "minimal", (190, 20, 40)),
        F_BE, "Sehr geehrter Herr Beispielkaolin,", d, s, "wegen Zweckentfremdung von Wohnraum",
        (("Zeitraum", f"Mai bis August {YEAR}"), ("Ort", "Andraditstraße 62, Vorderhaus, 3. OG links"),
         ("Art", "Vermietung als Ferienwohnung an wechselnde Gäste")),
        "Sie haben die Wohnung ohne Genehmigung über ein Internetportal tageweise an Feriengäste vermietet und damit "
        "Wohnraum zweckentfremdet.",
        "§§ 1, 2 Abs. 1 Nr. 1, 7 Abs. 1 Zweckentfremdungsverbot-Gesetz Berlin; § 17 OWiG", 2_500.0, iso(13),
        "ZwVb 41-0877/26", "Sz.",
    ))  # fmt: skip

    # Q2 — BW: waste dumped in the woods; Bescheid Thu (−6), served Wed (0) → Wed (+14) is Heilige Drei Könige in
    # Baden-Württemberg → Thu (+15).
    q2 = "holdout5-fine_bussgeld-Q2"
    d, s = _fine_days(q2, OFFICE_DAYS, (on(-1), on(0)), on(-6), on(0))
    cases.append(make(
        q2, "Q", office("Landratsamt Musterpyritzell", "Pyritplatz 3", "79312", "Musterpyritzell", "BW",
                        ("Land Baden-Württemberg · Landkreis Musterpyritzell", "Amt für Abfallrecht – Bußgeldstelle"),
                        "66050000", "7931200", "lra-musterpyritzell.bw", "logo", (140, 100, 0)),
        F_BW, "Sehr geehrte Frau Musterhornblende,", d, s, "wegen einer Ordnungswidrigkeit nach dem Kreislaufwirtschaftsgesetz",
        (("Feststellung", f"{de(on(-55))}, Forstweg hinter dem Sportplatz Musterpyritzell"),
         ("Abfall", "zwei Autoreifen, ein Kühlschrank, Bauschutt"), ("Hinweis", "Adressaufkleber in einem Karton")),
        "Sie haben Abfälle außerhalb einer dafür zugelassenen Anlage im Wald abgelagert. Die Abfälle wurden auf Ihre "
        "Kosten beseitigt; darüber erhalten Sie einen eigenen Bescheid.",
        "§§ 28 Abs. 1, 69 Abs. 1 Nr. 2 KrWG; § 17 OWiG", 300.0, iso(15), "AbfR 26-0412-OW", "Mü.",
        notes="Two weeks after the Zustellung is a holiday in Baden-Württemberg only.",
    ))  # fmt: skip

    # R1 — NI: load not secured; Bescheid Thu (−6), served Fri (−5) → two weeks → Fri (+9), Neujahr → Mon (+12).
    r1 = "holdout5-fine_bussgeld-R1"
    d, s = _fine_days(r1, (on(-6),), (on(-5),), on(-6), on(-5))
    cases.append(make(
        r1, "R", office("Landkreis Beispielrubinstedt", "Am Kreishaus 1", "27404", "Beispielrubinstedt", "NI",
                        ("Land Niedersachsen · Landkreis Beispielrubinstedt", "Straßenverkehrsamt – Bußgeldstelle"),
                        "29050000", "2740400", "lk-beispielrubinstedt", "band", (0, 100, 60)),
        F_NI, "Sehr geehrter Herr Beispielolivin,", d, s, "wegen einer Verkehrsordnungswidrigkeit (§ 65 OWiG)",
        (("Tatzeit", f"{de(on(-27))}, 13:20 Uhr"), ("Tatort", "Beispielrubinstedt, B 71, Parkplatz Moorkate"),
         ("Fahrzeug", "ROW-AO 77, Transporter mit Anhänger")),
        "Bei einer Kontrolle war die Ladung Ihres Anhängers – mehrere Gitterboxen mit Brennholz – nicht gegen "
        "Verrutschen gesichert; Spanngurte fehlten.",
        "§§ 22 Abs. 1, 49 StVO; § 24 Abs. 1 StVG; Nr. 102.1 BKat", 60.0, iso(12), "StVA-OWi 3/26/19244", "Lo.",
        plate="ROW-AO 77", register="Der Verstoß wird mit einem Punkt im Fahreignungsregister eingetragen.",
    ))  # fmt: skip

    # R2 — TH: registration duty; Bescheid Thu (−6), served Mon (−2) → Mon (+12).
    r2 = "holdout5-fine_bussgeld-R2"
    d, s = _fine_days(r2, OFFICE_DAYS, None, on(-6), on(-2))
    cases.append(make(
        r2, "R", office("Stadt Beispielamethystleben", "Fischmarkt 2", "99084", "Beispielamethystleben", "TH",
                        ("Freistaat Thüringen · Stadt Beispielamethystleben", "Bürgeramt – Bußgeldstelle"), "82050001",
                        "9908400", "beispielamethystleben.thueringen", "minimal", (90, 50, 140)),
        F_TH, "Sehr geehrte Frau Mustergips,", d, s, "wegen einer Ordnungswidrigkeit nach dem Bundesmeldegesetz",
        (("Einzug", de(on(-131))), ("Anmeldung", de(on(-23))), ("Wohnung", "Anger 8, 99084 Beispielamethystleben")),
        "Sie haben sich nach dem Einzug in Ihre Wohnung nicht innerhalb von zwei Wochen bei der Meldebehörde angemeldet, "
        "sondern erst mehrere Monate später.",
        "§§ 17 Abs. 1, 54 Abs. 2 Nr. 1 BMG; § 17 OWiG", 40.0, iso(12), "BA-OWi 7731/26", "Ri.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 12 — year_boundary (decisions that take effect at the turn of the year; periods over the holidays)
# ==================================================================================================

Y_GEN = Person("Carsten Beispielbauxit", "Lerchenfeld 16", "45663", "Musterperidot")
Y_GEN2 = Person("Nele Musterkarneol", "Brunnenstraße 37", "31785", "Beispielprehnit")
Y_GEN3 = Person("Kerstin Beispielvesuvian", "Ahornring 4", "15711", "Musteramphibol")
Y_GEN4 = Person("Benedikt Mustersodalith", "Seeuferweg 9", "88214", "Musterandesit")
Y_GEN5 = Person("Friederike Beispiellabradorit", "Schulgasse 12", "26122", "Beispielcoelestin")
Y_GEN6 = Person("Mehmet Musterhessonit", "Gartenstadtweg 51", "44147", "Musterchrysolith")
Y_MV = Person("Ole Beispielsiderit", "Hafenstraße 27", "18055", "Musterkreidenitz")
Y_BE = Person("Aylin Musterlazulith", "Nephritstraße 88", "12043", "Berlin")
Y_GEN7 = Person("Jasper Beispielkunzit", "Atelierhof 3", "50823", "Beispielrutil")
Y_NW = Person("Reinhard Musterdravit", "Im Kamp 19", "48653", "Beispielanatas")

#: The info-block label of a posting day the letter states apart from its date, by layout.
POSTING_LABEL = {"O": "Aufgabe zur Post", "P": "Versandtag", "Q": "Postausgang", "R": "Zur Post gegeben"}


def _year_belehrung(variant: str, scope: str, org: Org, at: str, stated: bool) -> tuple[str, list[str], str]:
    """The heading, paragraphs and key phrase of the Belehrung of a decision under the AO or SGB X."""
    word = "Einspruch" if scope == "ao" else "Widerspruch"
    forms = (
        "schriftlich, elektronisch oder zur Niederschrift"
        if scope == "ao"
        else "schriftlich oder zur Niederschrift"
    )
    where = f"{org.name}, {org.street}, {org.postcode} {org.city}"
    if variant == "O":
        day = "dem oben angegebenen Tag der Aufgabe zur Post" if stated else "seiner Aufgabe zur Post"
        return (
            "Rechtsbehelfsbelehrung",
            [
                f"Gegen diesen Bescheid ist der {word} gegeben; er ist binnen eines Monats nach Bekanntgabe {at} {forms} "
                "einzulegen.",
                f"Mit der Post übermittelt, gilt der Bescheid am vierten Tag nach {day} als bekannt gegeben.",
            ],
            "er ist binnen eines Monats nach Bekanntgabe",
        )
    if variant == "P":
        day = "dem Versandtag, den wir oben im Bescheid nennen" if stated else "seiner Aufgabe zur Post"
        return (
            "Ihr Recht auf " + word,
            [
                f"Sie können gegen diesen Bescheid {word} erheben. Dafür haben Sie einen Monat Zeit, gerechnet ab der "
                "Bekanntgabe des Bescheids.",
                f"Den {word} richten Sie {forms.replace('zur Niederschrift', 'mündlich zur Niederschrift')} an: {where}.",
                f"Ist der Bescheid mit der Post gekommen, gilt er am vierten Tag nach {day} als bekannt gegeben.",
            ],
            "Dafür haben Sie einen Monat Zeit, gerechnet ab der Bekanntgabe des Bescheids.",
        )
    if variant == "Q":
        return (
            "Rechtsbehelfsbelehrung",
            [
                f"{word} ist zulässig binnen eines Monats ab Bekanntgabe, {forms} {at}.",
                "Bekanntgabe bei Versand mit der Post: am vierten Tag nach dem Tag der Aufgabe zur Post.",
            ],
            f"{word} ist zulässig binnen eines Monats ab Bekanntgabe",
        )
    day = "dem oben vermerkten Versandtag" if stated else "dem Versand"
    return (
        "Rechtsbehelfsbelehrung",
        [
            f"Gegen die Entscheidung ist innerhalb eines Monats nach ihrer Bekanntgabe der {word} zulässig, {forms} {at}.",
            f"Ein Bescheid, den wir mit der Post schicken, gilt am vierten Tag nach {day} als bekannt gegeben.",
        ],
        f"innerhalb eines Monats nach ihrer Bekanntgabe der {word} zulässig",
    )


def year_boundary() -> list[Case]:
    cases: list[Case] = []

    def make(case_id: str, variant: str, org: Org, person: Person, salutation: str, letter_date: date, posted: date,
             scope: str, kind: str, *, subject: str, refs: list[tuple[str, str]], body: list[Block], hand: str,
             sign: Sign, amounts: list[float] | None = None, at: str | None = None,
             extra_items: list[dict[str, Any]] | None = None, optional: list[dict[str, Any]] | None = None,
             more_keys: list[str] | None = None, extra: list[tuple[str, str]] | None = None, photo: bool = False,
             notes: str = "") -> Case:  # fmt: skip
        remedy = "einspruch" if scope == "ao" else "widerspruch"
        item = check(
            objection_item(posted=posted, scope=scope, remedy=remedy, region=org.region,
                           title="Einspruchsfrist" if scope == "ao" else "Widerspruchsfrist"),
            hand,
        )  # fmt: skip
        item = tag_remedy(item, posted=posted, scope=scope, region=org.region, letter_date=letter_date)
        stated = posted != letter_date
        heading, belehrung, key = _year_belehrung(variant, scope, org, at or bei(org.name), stated)
        more = [*(extra or []), *([(POSTING_LABEL[variant], de_weekday(posted))] if stated else [])]
        info, date_line, blocks = compose(variant, org, letter_date, refs, body, heading, belehrung, sign, extra=more,
                                          date_label="Bescheid vom",
                                          pointer=f"Wie Sie {remedy.capitalize()} einlegen, lesen Sie auf Seite 2.")  # fmt: skip
        letter = Letter(org=org, recipient=person, info=info, subject=subject, salutation=salutation,
                        date_line=date_line, blocks=blocks, style=STYLES[variant], created=created(letter_date),
                        running_ref=" ".join(refs[0]))  # fmt: skip
        return _case(
            case_id, "year_boundary", variant, letter,
            truth(kind=kind, sender=org.name, document_date=letter_date, references=refs, amounts=amounts or [],
                  remedy=remedy, items=[item, *(extra_items or [])], optional_items=optional),
            org.region, [de(letter_date), key, *([de(posted)] if stated else []), *(more_keys or [])], photo=photo,
            notes=notes,
        )  # fmt: skip

    new_year = date(NEXT_YEAR, 1, 1)

    # O1 — Familienkasse (Kindergeld, EStG → AO), Land unknown. Bescheid Fri (−5), posted Mon (−2) as stated → day 4 =
    # Fri (+2), 1. Weihnachtstag → moved to Mon (+5) (§ 122 Abs. 2 Nr. 1 with § 108 Abs. 3 AO) → Thu (+36). Not moved:
    # Mon (+33); from the Bescheid's date: Tue (−1) → Fri (+30).
    o1 = "holdout5-year_boundary-O1"
    d = drawn(o1, EARLY_DAYS, on(-5))
    org = authority("Familienkasse Musterperidot", "Peridotallee 30", "45663", "Musterperidot", None,
                    ("Familienkasse (Musterausgabe)", "Kindergeld nach dem Einkommensteuergesetz"), phone="0800 555 4663",
                    email="familienkasse-musterperidot@arbeitsagentur.example", blz="36050000", account="4566300",
                    bank="Bundeskasse (Muster)", style="band", accent=(150, 20, 40))  # fmt: skip
    cases.append(make(
        o1, "O", org, Y_GEN, "Sehr geehrter Herr Beispielbauxit,", d, MONDAY, "ao", "social_insurance",
        subject=f"Kindergeld für Ihre Tochter Mila – Aufhebung ab Januar {NEXT_YEAR}",
        refs=[("Kindergeldnummer", "412FK880317")],
        body=[
            P(f"Ihre Tochter Mila hat uns mitgeteilt, dass sie ihre Ausbildung zur Mediengestalterin am "
              f"{de(date(YEAR, 12, 18))} mit der Abschlussprüfung beendet und ab {de(new_year)} eine unbefristete "
              "Vollzeitstelle antritt."),
            P(f"Für ein Kind über 18 Jahre, das keine Ausbildung mehr macht und erwerbstätig ist, besteht kein Anspruch auf "
              f"Kindergeld (§ 32 Abs. 4 EStG). Wir heben die Festsetzung deshalb ab Januar {NEXT_YEAR} auf. "
              f"Für Dezember {YEAR} erhalten Sie die {eur(259)} noch in voller Höhe."),
            P("Der Bescheid wurde maschinell erstellt und wird nicht unterschrieben. Wir schicken ihn erst nach dem "
              "Wochenende zur Post; maßgeblich für die Bekanntgabe ist der oben genannte Tag der Aufgabe zur Post."),
        ],
        hand=iso(36), sign=Sign("Mit freundlichen Grüßen", ("Ihre Familienkasse",)), amounts=[259.0],
        notes="Day 4 after the stated posting is 1. Weihnachtstag; the tax code moves it to the next working day.",
    ))  # fmt: skip

    # O2 — IKK (SGB X), Land unknown (photo). Posted Thu (−6) → day 4 = Mon (−2) → Thu (+29). Contract by Thu (+8).
    o2 = "holdout5-year_boundary-O2"
    d = drawn(o2, OFFICE_DAYS, on(-6))
    send_by = on(8)
    org = authority("IKK Beispielprehnit", "Handwerkerhof 8", "31785", "Beispielprehnit", None,
                    ("Innungskrankenkasse (Musterausgabe)", "Mitglieder und Familienversicherung"),
                    phone="05151 555 77-0", email="familie@ikk-beispielprehnit.example", blz="25450110",
                    account="7785000", kind="health_insurer", style="logo", monogram="IB", accent=(0, 85, 150),
                    legal=("Körperschaft des öffentlichen Rechts",))  # fmt: skip
    task = check(
        fixed_item(due=send_by, region=None, kind="task", nature="declaration",
                   title="Kopie des Ausbildungsvertrags an die IKK schicken",
                   rule="Submission day the insurer set as a calendar date."),
        iso(8),
    )  # fmt: skip
    cases.append(make(
        o2, "O", org, Y_GEN2, "Sehr geehrte Frau Musterkarneol,", d, d, "sgbx", "health_insurance",
        subject="Ende der Familienversicherung Ihres Sohnes Finn", refs=[("Versichertennummer", "K118402736")],
        body=[
            P(f"Ihr Sohn Finn beginnt am {de(new_year)} eine Ausbildung zum Zimmerer. Als Auszubildender ist er dann "
              "selbst versicherungspflichtig (§ 5 Abs. 1 Nr. 1 SGB V); die Familienversicherung über Sie endet deshalb "
              f"mit dem {de(date(YEAR, 12, 31))} (§ 10 Abs. 1 SGB V)."),
            P(f"Damit wir Finn nahtlos als eigenes Mitglied führen können, schicken Sie uns bitte **bis zum "
              f"{de(send_by)}** eine Kopie seines Ausbildungsvertrags. Seine Gesundheitskarte bleibt gültig."),
        ],
        hand=iso(29), sign=Sign("Freundliche Grüße", ("Ihre IKK Beispielprehnit",)),
        extra_items=[tag_plain(task, "c01", "c04")], more_keys=[de(send_by)], photo=True,
    ))  # fmt: skip

    # O3 — Zentrale Zulagenstelle (Altersvorsorgezulage, EStG → AO), Land unknown. Bescheid Fri (−5), posted Sat (−4)
    # as stated → day 4 = Wed (0) → one month → Sat (+31) → Mon (+33). From the Bescheid's date: Tue (−1) → Fri (+30).
    o3 = "holdout5-year_boundary-O3"
    d = drawn(o3, EARLY_DAYS, on(-5))
    org = authority("Zentrale Zulagenstelle Musteramphibol", "Amphibolring 1", "15711", "Musteramphibol", None,
                    ("Zentrale Zulagenstelle für Altersvermögen (Musterausgabe)",), phone="03375 555 01-0",
                    email="zulagen@zfa-musteramphibol.example", blz="10050001", account="1571100",
                    bank="Bundeskasse (Muster)", style="minimal", accent=(40, 70, 110))  # fmt: skip
    cases.append(make(
        o3, "O", org, Y_GEN3, "Sehr geehrte Frau Beispielvesuvian,", d, SATURDAY, "ao", "tax_letter",
        subject=f"Festsetzung und Rückforderung der Altersvorsorgezulage für das Beitragsjahr {YEAR - 2}",
        refs=[("Zulagenummer", "150871V330"), ("Vertragsnummer", "RV-4471-208")],
        body=[
            P(f"für das Beitragsjahr {YEAR - 2} wurde Ihrem Altersvorsorgevertrag eine Kinderzulage für Ihren Sohn "
              "gutgeschrieben. Nach den Daten der Familienkasse stand Ihnen in diesem Jahr für ihn nur für sieben Monate "
              "Kindergeld zu; die Zulage ist entsprechend zu kürzen."),
            P(f"Wir setzen die Zulage neu fest und fordern **{eur(61.25)}** zurück (§ 90 Abs. 3 EStG). Den Betrag buchen "
              "wir über Ihren Anbieter von Ihrem Vertrag ab; Sie müssen nichts überweisen."),
            P("Dieser Bescheid wird über unsere zentrale Poststelle versandt; den Tag der Aufgabe zur Post finden Sie oben."),
        ],
        hand=iso(33), sign=Sign("Mit freundlichen Grüßen", ("Ihre Zulagenstelle",)), amounts=[61.25],
    ))  # fmt: skip

    # P1 — Hauptzollamt (Kfz-Steuer → AO), Land unknown. Posted Fri (−5) → day 4 = Tue (−1) → Fri (+30).
    p1 = "holdout5-year_boundary-P1"
    d = drawn(p1, OFFICE_DAYS, on(-5))
    org = authority("Hauptzollamt Musterandesit", "Zollstraße 2", "88214", "Musterandesit", None,
                    ("Bundesfinanzverwaltung (Musterausgabe)", "Kraftfahrzeugsteuer"), phone="0751 555 90-0",
                    email="kraftst@hza-musterandesit.example", blz="60050101", account="8821400",
                    bank="Bundeskasse (Muster)", style="authority", accent=(0, 75, 60))  # fmt: skip
    cases.append(make(
        p1, "P", org, Y_GEN4, "Sehr geehrter Herr Mustersodalith,", d, d, "ao", "tax_letter",
        subject=f"Kraftfahrzeugsteuerbescheid für den Wohnanhänger RV-BS 61 ab {de(new_year)}",
        refs=[("Steuernummer", "KFZ 8821/40/55107")], extra=[("Kennzeichen", "RV-BS 61")],
        body=[
            P(f"Sie haben das Saisonkennzeichen Ihres Wohnanhängers in ein ganzjähriges Kennzeichen umschreiben lassen. Ab "
              f"{de(new_year)} setzen wir die Kraftfahrzeugsteuer deshalb für das ganze Jahr fest."),
            Table(rows=(("Zulässiges Gesamtgewicht", "1.800 kg"), ("Steuersatz je angefangene 200 kg", "7,46 €"),
                        ("Jahressteuer", eur(67.14))), header=("Berechnung (§ 9 Abs. 1 Nr. 3 KraftStG)", ""),
                  value_width=40),
            P("Die Jahressteuer buchen wir wie bisher mit dem SEPA-Lastschriftmandat von Ihrem Konto ab; den "
              "Abbuchungstag teilen wir Ihnen mit der Abbuchungsankündigung mit."),
        ],
        hand=iso(30), sign=Sign("Mit freundlichen Grüßen", ("Ihr Hauptzollamt",)), amounts=[67.14],
    ))  # fmt: skip

    # P2 — Rentenversicherung (SGB X), Land unknown. Bescheid Thu (−6), posted Mon (−2) as stated → day 4 = Fri (+2),
    # 1. Weihnachtstag, not moved → Mon (+33). Moved: Mon (+5) → Thu (+36); from the Bescheid's date: Mon (−2) → Thu (+29).
    # Each contribution falls due on the fifteenth of the following month; January's day is printed: Mon (+54).
    p2 = "holdout5-year_boundary-P2"
    d = drawn(p2, EARLY_DAYS, on(-6))
    first_due = date(NEXT_YEAR, 2, 15)
    contribution = check(
        fixed_item(due=first_due, region=None, kind="payment", nature="payment",
                   title=f"Monatsbeitrag Januar {NEXT_YEAR} zahlen", money=735.63,
                   rule="Due day of the first monthly contribution, printed in the decision: each contribution falls "
                        "due on the fifteenth of the month after the month it is paid for."),
        iso(54),
    )  # fmt: skip
    org = authority("Rentenversicherung Beispielcoelestin", "Coelestinplatz 5", "26122", "Beispielcoelestin", None,
                    ("Gesetzliche Rentenversicherung (Musterausgabe)", "Versicherungspflicht Selbständiger"),
                    phone="0441 555 26-0", email="selbstaendige@rv-beispielcoelestin.example", blz="28050100",
                    account="2612200", bank="Bundeskasse (Muster)", style="band", accent=(0, 60, 130),
                    legal=("Körperschaft des öffentlichen Rechts",))  # fmt: skip
    cases.append(make(
        p2, "P", org, Y_GEN5, "Sehr geehrte Frau Beispiellabradorit,", d, MONDAY, "sgbx", "social_insurance",
        subject=f"Versicherungspflicht als selbständige Lehrerin ab {de(new_year)}",
        refs=[("Versicherungsnummer", "23 140392 L 604")],
        body=[
            P(f"Sie unterrichten seit Herbst als selbständige Musiklehrerin und beschäftigen keine Arbeitnehmer. Damit sind "
              f"Sie ab {de(new_year)} in der Rentenversicherung pflichtversichert (§ 2 S. 1 Nr. 1 SGB VI)."),
            P(f"Ihren Beitrag berechnen wir aus dem Arbeitseinkommen, das Sie uns genannt haben. Ab Januar {NEXT_YEAR} "
              f"zahlen Sie monatlich **{eur(735.63)}**. Jeder Monatsbeitrag wird am Fünfzehnten des Monats fällig, der "
              f"auf den Beitragsmonat folgt; den Beitrag für Januar zahlen Sie also bis zum **{de_long(first_due)}**. "
              "Ein Lastschriftmandat liegt bei."),
            P("Den Bescheid haben wir am Donnerstag gefertigt und schicken ihn mit der Post am folgenden Montag ab; "
              "diesen Versandtag nennen wir oben."),
        ],
        hand=iso(33), sign=Sign("Mit freundlichen Grüßen", ("Ihre Rentenversicherung",)), amounts=[735.63],
        extra_items=[tag_plain(contribution, "c01", "c04")], more_keys=[de_long(first_due)],
        notes="Day 4 after the stated posting is 1. Weihnachtstag; outside tax law it does not move.",
    ))  # fmt: skip

    # P3 — Agentur für Arbeit (SGB X), Land unknown. Posted Fri (−5) → day 4 = Tue (−1) → Fri (+30).
    p3 = "holdout5-year_boundary-P3"
    d = drawn(p3, OFFICE_DAYS, on(-5))
    start = on(12)
    org = authority("Agentur für Arbeit Musterchrysolith", "Chrysolithweg 2", "44147", "Musterchrysolith", None,
                    ("Bundesagentur für Arbeit (Musterausgabe)", "Arbeitslosengeld"), phone="0800 555 4414",
                    email="musterchrysolith.alg@arbeitsagentur.example", blz="44050000", account="4414700",
                    bank="Bundeskasse (Muster)", style="minimal", accent=(170, 20, 30))  # fmt: skip
    cases.append(make(
        p3, "P", org, Y_GEN6, "Sehr geehrter Herr Musterhessonit,", d, d, "sgbx", "social_insurance",
        subject=f"Aufhebung der Bewilligung von Arbeitslosengeld ab {de(start)}",
        refs=[("Kundennummer", "441D730295")], extra=[("Ihr Zeichen", "Arbeitsaufnahme")],
        body=[
            P(f"Sie haben uns mitgeteilt, dass Sie ab {de_weekday(start)} als Lagerlogistiker bei einer Spedition "
              "arbeiten. Herzlichen Glückwunsch zur neuen Stelle!"),
            P(f"Mit der Aufnahme der Beschäftigung endet Ihre Arbeitslosigkeit. Wir heben die Bewilligung des "
              f"Arbeitslosengeldes deshalb ab {de(start)} auf (§ 48 Abs. 1 SGB X). Bis einschließlich zum Vortag zahlen "
              f"wir Ihnen weiter {eur(58.31)} täglich."),
        ],
        hand=iso(30), sign=Sign("Mit freundlichen Grüßen", ("Ihre Agentur für Arbeit",)), amounts=[58.31],
    ))  # fmt: skip

    # Q1 — Finanzamt (Lohnsteuer-Freibetrag → AO), MV. Posted Mon (−2) → day 4 = Fri (+2), 1. Weihnachtstag → moved to
    # Mon (+5) → Thu (+36). Not moved: Mon (+33).
    # The letter states the duty to file a return for the next year (§ 46 Abs. 2 Nr. 4 EStG) and names no day; the
    # filing deadline (§ 149 AO) is not among the statute texts: no date.
    q1 = "holdout5-year_boundary-Q1"
    d = drawn(q1, OFFICE_DAYS, on(-2))
    declaration = with_conventions(
        undated_item(
            kind="task", nature="declaration", title=f"Einkommensteuererklärung {NEXT_YEAR} abgeben",
            spec=spec("relative", anchor="explicit_date"),
            derivation=f"The letter states the duty that follows from the entered Freibetrag (§ 46 Abs. 2 Nr. 4 EStG) "
                       f"to file a return for {NEXT_YEAR} after that year ends, and names no day; the filing deadline "
                       "(§ 149 AO) is not among the statute texts, so there is no date.",
        ),
        ["c11"],
    )  # fmt: skip
    org = authority("Finanzamt Musterkreidenitz", "Kreideufer 10", "18055", "Musterkreidenitz", "MV",
                    ("Land Mecklenburg-Vorpommern", "Finanzamt Musterkreidenitz"), phone="0381 555 18-0",
                    email="poststelle@fa-musterkreidenitz.mv.example", blz="13050000", account="1805500",
                    kind="tax_office", style="authority", accent=(0, 70, 140))  # fmt: skip
    cases.append(make(
        q1, "Q", org, Y_MV, "Sehr geehrter Herr Beispielsiderit,", d, d, "ao", "tax_letter",
        subject=f"Bescheid über die Lohnsteuer-Ermäßigung {NEXT_YEAR}", refs=[("Steuernummer", "079/233/40418")],
        extra=[("Steuer-ID", "58 204 917 336")],
        body=[
            P(f"auf Ihren Antrag tragen wir für das Kalenderjahr {NEXT_YEAR} einen Freibetrag von **{eur(3_120)}** "
              f"jährlich ({eur(260)} monatlich) als Lohnsteuerabzugsmerkmal ein."),
            P("Berücksichtigt haben wir Ihre Fahrten zur Arbeitsstätte (68 km einfache Entfernung, 210 Arbeitstage), "
              "soweit sie den Arbeitnehmer-Pauschbetrag übersteigen, und die Kosten Ihrer doppelten Haushaltsführung. Ihr "
              "Arbeitgeber ruft den Freibetrag ab Januar elektronisch ab."),
            P("Wer einen Freibetrag eintragen lässt, muss nach Ablauf des Jahres eine Einkommensteuererklärung abgeben."),
        ],
        hand=iso(36), sign=Sign("Mit freundlichen Grüßen", ("Ihr Finanzamt",)), amounts=[3_120.0, 260.0],
        extra_items=[declaration],
    ))  # fmt: skip

    # Q2 — Jobcenter (SGB II, SGB X), BE (photo). Posted Fri (−5) → day 4 = Tue (−1) → Fri (+30).
    q2 = "holdout5-year_boundary-Q2"
    d = drawn(q2, OFFICE_DAYS, on(-5))
    org = authority("Jobcenter Berlin Beispielnephrit", "Nephritstraße 2", "12043", "Berlin", "BE",
                    ("Land Berlin · Jobcenter Beispielnephrit", "Leistungen nach dem SGB II"), phone="030 555 812-0",
                    email="leistung@jobcenter-beispielnephrit.berlin.example", blz="10050002", account="1204300",
                    style="band", accent=(160, 30, 30))  # fmt: skip
    cases.append(make(
        q2, "Q", org, Y_BE, "Sehr geehrte Frau Musterlazulith,", d, d, "sgbx", "social_insurance",
        subject=f"Weiterbewilligung für Januar bis Dezember {NEXT_YEAR}", refs=[("BG-Nummer", "96402//0120558")],
        body=[
            P(f"auf Ihren Weiterbewilligungsantrag bewilligen wir Ihnen und Ihren beiden Kindern Leistungen nach dem SGB II "
              f"für die Zeit vom {de(new_year)} bis {de(date(NEXT_YEAR, 12, 31))}."),
            P(f"Ab Januar beträgt der Gesamtanspruch Ihrer Bedarfsgemeinschaft **{eur(1_487.50)}** monatlich. Darin sind "
              "Ihre Miete, die Heizkosten und die neuen Regelbedarfe enthalten; Kindergeld und Unterhaltsvorschuss haben "
              "wir angerechnet. Die Berechnung finden Sie in der Anlage."),
        ],
        hand=iso(30), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Karadağ")), amounts=[1_487.50], photo=True,
    ))  # fmt: skip

    # R1 — Künstlersozialkasse (SGB X), Land unknown. Posted Mon (−2) → day 4 = Fri (+2), not moved → Mon (+33).
    # Moved: Mon (+5) → Thu (+36). January's share is due by the fifth of the following month, printed: Fri (+44).
    r1 = "holdout5-year_boundary-R1"
    d = drawn(r1, OFFICE_DAYS, on(-2))
    first_share = date(NEXT_YEAR, 2, 5)
    share = check(
        fixed_item(due=first_share, region=None, kind="payment", nature="payment",
                   title=f"Beitragsanteil Januar {NEXT_YEAR} zahlen", money=312.84,
                   rule="Due day of the first monthly share, printed in the decision: each share is due by the fifth of "
                        "the following month."),
        iso(44),
    )  # fmt: skip
    org = authority("Künstlersozialkasse Beispielrutil", "Rutilweg 6", "50823", "Beispielrutil", None,
                    ("Künstlersozialversicherung (Musterausgabe)",), phone="0221 555 37-0",
                    email="versicherte@ksk-beispielrutil.example", blz="37050198", account="5082300",
                    bank="Bundeskasse (Muster)", style="logo", monogram="KB", accent=(110, 40, 100))  # fmt: skip
    cases.append(make(
        r1, "R", org, Y_GEN7, "Sehr geehrter Herr Beispielkunzit,", d, d, "sgbx", "social_insurance",
        subject=f"Ihre Beiträge ab Januar {NEXT_YEAR}", refs=[("Versichertennummer", "KS-31 2207 4418")],
        extra=[("Bearbeitung", "Gruppe Bildende Kunst")],
        body=[
            P(f"Sie haben uns Ihr voraussichtliches Arbeitseinkommen als Illustrator für {NEXT_YEAR} mit 28.400,00 € "
              "gemeldet. Danach berechnen wir Ihren Anteil an den Beiträgen zur Kranken-, Pflege- und Rentenversicherung "
              "neu."),
            P(f"Ab Januar {NEXT_YEAR} zahlen Sie monatlich **{eur(312.84)}**, jeweils bis zum Fünften des Folgemonats; "
              f"den Anteil für Januar überweisen Sie also bis zum {de(first_share)}. Ändert sich Ihr Einkommen im Laufe "
              "des Jahres deutlich, teilen Sie uns das bitte mit."),
        ],
        hand=iso(33), sign=Sign("Mit freundlichen Grüßen", ("Ihre Künstlersozialkasse",)), amounts=[312.84],
        at="bei der Künstlersozialkasse Beispielrutil", extra_items=[tag_plain(share, "c01", "c04")],
        more_keys=[de(first_share)],
        notes="Day 4 after posting is 1. Weihnachtstag; outside tax law it does not move.",
    ))  # fmt: skip

    # R2 — Kreis (Schwerbehindertenrecht, SGB X), NW. Bescheid Thu (−6), posted Sat (−4) as stated → day 4 = Wed (0) →
    # Sat (+31) → Mon (+33). From the Bescheid's date: Mon (−2) → Thu (+29). The card goes back once the decision is
    # binding: no single day (optional, as the fines' payments after Rechtskraft).
    r2 = "holdout5-year_boundary-R2"
    d = drawn(r2, EARLY_DAYS, on(-6))
    card = with_conventions(
        undated_item(
            kind="task", nature="other", title="Schwerbehindertenausweis zurückgeben",
            spec=spec("relative", anchor="explicit_date"),
            derivation="The letter asks for the card back once the decision has become binding and names no day; when "
                       "that is depends on whether a Widerspruch is lodged, so no single day can be given.",
        ),
        ["c10", "c11"],
        [],
    )  # fmt: skip
    org = authority("Kreis Beispielanatas", "Kreishausplatz 1", "48653", "Beispielanatas", "NW",
                    ("Land Nordrhein-Westfalen · Kreis Beispielanatas", "Schwerbehindertenrecht"), phone="02541 555 18-0",
                    email="sb-recht@kreis-beispielanatas.nrw.example", blz="40050150", account="4865300",
                    style="authority", accent=(0, 95, 70))  # fmt: skip
    cases.append(make(
        r2, "R", org, Y_NW, "Sehr geehrter Herr Musterdravit,", d, SATURDAY, "sgbx", "social_insurance",
        subject=f"Neufeststellung des Grades der Behinderung ab {de(new_year)}", refs=[("Aktenzeichen", "50.3-SB 33 918")],
        body=[
            P("nach Ihrer Hüftoperation hat sich Ihr Gesundheitszustand deutlich gebessert. Das zeigen die Berichte der "
              "Reha-Klinik und Ihres Orthopäden, die wir bei der Nachprüfung eingeholt haben."),
            P(f"Ab {de(new_year)} stellen wir bei Ihnen einen Grad der Behinderung von **30** fest (bisher 50). Den "
              "bisherigen Bescheid heben wir insoweit auf (§ 48 Abs. 1 SGB X). Sobald dieser Bescheid bindend ist, "
              "senden Sie uns bitte Ihren Schwerbehindertenausweis zurück."),
            P("Unsere Post wird zentral im Kreishaus abgefertigt; der Bescheid geht erst am Samstag hinaus."),
        ],
        hand=iso(33), sign=Sign("Mit freundlichen Grüßen", ("Im Auftrag", "Hölscher")), optional=[card],
    ))  # fmt: skip
    return cases
