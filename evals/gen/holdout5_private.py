"""Holdout5 split, families 4, 5, 6, 8, 9, 10 and 11: variants O, P, Q and R of the invoices, dunning letters,
appointments, contracts, price changes, English letters and business-day periods.

Written for the plug-in's reading day (``final_h5.FINAL_DAY``) from the law and from how such letters read: new senders
and recipients (company, family and place names built on the stems Muster and Beispiel and a word from weaving and the
textile trade; the English recipients carry made-up surnames from the same trade), new wording, layouts and amounts,
and senders from all sixteen Länder and two from the United States. Every date is computed from ``FINAL_DAY`` and
``VALID_UNTIL``; none is written here (``gen/WRITING.md``). Every letter is dated and posted 6 to 2 days before the
reading day (a private sender on the Thursday, Friday, Saturday or Monday, a court or an authority on the Thursday,
Friday or Monday), and every dated item, contract date and appointment lies after ``VALID_UNTIL``.

The days fall on the turn of the year: the periods run over Christmas and New Year's Day and over 24 and 31 December,
two working days (f02); a count of Arbeitstage or Werktage takes those two days in (f40) unless the letter itself leaves
them out (f19); and no private-law label reaches 6 January, a holiday in three Länder only, so that no Land's calendar
moves one (c04, c06).

Layouts: variant O opens the information block with the date; variant P prints place and date above the subject;
variant Q closes the information block with the date under the letter's own label; variant R prints place, "den" and
the date above the subject. Senders vary in letterhead style, tone and in how they state dates (numeric, long form, with
the weekday, British, American and American numeric forms), periods (days, weeks, Arbeitstage, Bankarbeitstage,
Werktage, a fixed day, a span of hours), the way an appointment is set or moved, and amounts.

The letter days are drawn with ``rng_for("holdout5", case_id)`` among the days that fit each scenario and asserted next
to the label worked out by hand (``check(item, hand)``, the hand date written as its distance from ``FINAL_DAY``). Each
dated item and each contract names the conventions its dates rest on, and for a disputed one the dates under the other
reading, all worked out with :mod:`law` or with :func:`count_leaving_out` below.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from . import law
from . import orgs as O
from .common import (
    Case,
    dated_item,
    event_period_item,
    fixed_item,
    spec,
    truth,
    undated_item,
    with_conventions,
)
from .families_admin import check, created
from .families_private import _contract_truth
from .final_h5 import FINAL_DAY, VALID_UNTIL
from .law import Derivation, fmt
from .pdf import Block, Box, H, Letter, Org, P, Person, Sign, Style, Table
from .text import (
    WEEKDAYS_LONG_DE,
    WEEKDAYS_LONG_EN,
    de,
    de_long,
    de_weekday,
    en_uk,
    en_us,
    eur,
    eur_plain,
    iban,
    rng_for,
    us_numeric,
)

SPLIT = "holdout5"
#: The day every holdout5 letter is read.
TODAY = FINAL_DAY
assert VALID_UNTIL > TODAY


def on(days: int) -> date:
    """The day ``days`` after ``FINAL_DAY`` (before it, for a negative number)."""
    return FINAL_DAY + timedelta(days=days)


def iso(days: int) -> str:
    """``on(days)`` as the truth writes it: the hand-worked label of a check."""
    return on(days).isoformat()


#: The days a private sender dates and posts a letter: 6, 5, 4 and 2 days before ``TODAY`` (Thursday, Friday, Saturday
#: and Monday; no letter is dated on the Sunday between).
SENDER_DAYS = (on(-6), on(-5), on(-4), on(-2))
#: The days a court or an authority dates and posts a letter: Thursday, Friday and Monday.
OFFICE_DAYS = (on(-6), on(-5), on(-2))
assert [d.weekday() for d in SENDER_DAYS] == [3, 4, 5, 0]

STYLES = {
    "O": Style(body_pt=10.0, left=24, right=20, leading=1.37, para_gap=2.2, align="J", info_label_pt=7.2,
               info_value_pt=8.6, subject_pt=10.8),
    "P": Style(body_pt=9.9, left=22, right=22, leading=1.32, para_gap=2.0, align="L", info_label_pt=7.0,
               info_value_pt=8.5, subject_pt=11.0),
    "Q": Style(body_pt=10.2, left=25, right=19, leading=1.35, para_gap=2.3, align="J", info_label_pt=7.4,
               info_value_pt=8.8, subject_pt=10.6),
    "R": Style(body_pt=9.7, left=23, right=21, leading=1.42, para_gap=2.5, align="L", info_label_pt=7.1,
               info_value_pt=8.4, subject_pt=11.2),
}  # fmt: skip
EN_STYLES = {
    "O": Style(body_pt=10.1, left=24, right=21, leading=1.36, para_gap=2.3, align="L", subject_pt=10.9),
    "P": Style(body_pt=9.8, left=22, right=22, leading=1.40, para_gap=2.1, align="L", subject_pt=11.1, info_label_pt=7.0),
    "Q": Style(body_pt=10.0, left=25, right=20, leading=1.33, para_gap=2.4, align="J", subject_pt=10.7),
    "R": Style(body_pt=10.3, left=23, right=23, leading=1.31, para_gap=2.2, align="L", subject_pt=11.0),
}  # fmt: skip


def drawn(case_id: str, days: tuple[date, ...], expect: date) -> date:
    """The letter's day, drawn among ``days`` with the split's seed for ``case_id``; ``expect`` is the day the hand-worked
    label below it was computed from."""
    day = rng_for(SPLIT, case_id).choice(days)
    assert day == expect, (case_id, day, expect)
    return day


def de_long_weekday(d: date) -> str:
    """The weekday and the long form: ``Mittwoch, 6. Januar`` and the year."""
    return f"{WEEKDAYS_LONG_DE[d.weekday()]}, {de_long(d)}"


def no_bank(org: Org) -> Org:
    return Org(**{**org.__dict__, "iban": "", "bank": "", "bic": ""})


def abroad(org: Org, city: str) -> Org:
    """A sender in the United States: the city line carries state and ZIP code, and no German bank account."""
    return Org(**{**no_bank(org).__dict__, "postcode": "", "city": city, "country": "USA"})


def authority(name: str, street: str, postcode: str, city: str, region: str, head: tuple[str, ...], *, phone: str,
              email: str, blz: str, account: str, bank: str, accent: tuple[int, int, int] = (30, 60, 120),
              hours: tuple[str, ...] = ()) -> Org:  # fmt: skip
    """A court or an authority; ``region`` is the Land its letterhead names."""
    return Org(name=name, kind="authority", street=street, postcode=postcode, city=city, region=region, head=head,
               phone=phone, email=email, bank=bank, iban=iban("DE", blz + account.zfill(10)), style="authority",
               accent=accent, hours=hours)  # fmt: skip


def _case(case_id: str, family: str, variant: str, letter: Letter, t: dict[str, Any], key: list[str], *,
          region: str | None = None, photo: bool = False, notes: str = "") -> Case:  # fmt: skip
    return Case(id=case_id, split=SPLIT, family=family, variant=variant, letter=letter, truth=t, today=TODAY,
                authority_region=region, recipient_region=region, key_phrases=key, photo=photo, notes=notes)  # fmt: skip


def _layout(variant: str, org: Org, refs: list[tuple[str, str]], d: date, label: str = "Datum") -> tuple[
    list[tuple[str, str]], str | None
]:  # fmt: skip
    """O: the date first in the information block; P: place and date above the subject; Q: the date last in the
    information block, under ``label``; R: place, "den" and the date above the subject."""
    if variant == "O":
        return [("Datum", de(d)), *refs], None
    if variant == "P":
        return list(refs), f"{org.city}, {de(d)}"
    if variant == "Q":
        return [*refs, (label, de(d))], None
    return list(refs), f"{org.city}, den {de(d)}"


def _sum_table(rows: list[tuple[str, float]], header: tuple[str, str], total_label: str, *,
               vat: bool = True) -> tuple[Table, float]:  # fmt: skip
    """Line items, then the net sum, 19 % VAT and the total, or only the total for a service free of VAT."""
    net = round(sum(v for _, v in rows), 2)
    body = [(label, eur_plain(v)) for label, v in rows]
    n = len(rows)
    if not vat:
        body.append((total_label, eur_plain(net)))
        return Table(rows=tuple(body), header=header, value_width=30, bold_rows=(n,), rule_before=(n,)), net
    tax = round(net * 0.19, 2)
    total = round(net + tax, 2)
    body += [
        ("Nettosumme", eur_plain(net)),
        ("zzgl. 19 % USt.", eur_plain(tax)),
        (total_label, eur_plain(total)),
    ]
    table = Table(rows=tuple(body), header=header, value_width=30, bold_rows=(n + 2,), rule_before=(n, n + 2))
    return table, total


def _en_table(rows: list[tuple[str, float]], header: tuple[str, str]) -> tuple[Table, float]:
    """An English invoice's items, subtotal, 19 % VAT and total, the amounts in the German form a German sender keeps."""
    net = round(sum(v for _, v in rows), 2)
    tax = round(net * 0.19, 2)
    total = round(net + tax, 2)
    body = [(label, eur_plain(v)) for label, v in rows]
    body += [("Subtotal", eur_plain(net)), ("VAT 19 %", eur_plain(tax)), ("Total", eur_plain(total))]
    n = len(rows)
    return Table(
        rows=tuple(body), header=header, value_width=30, bold_rows=(n + 2,), rule_before=(n, n + 2)
    ), total


# --------------------------------------------------------------------------------------------------
# conventions and the count a letter defines itself
# --------------------------------------------------------------------------------------------------

PRIVATE_IDS = ("c01", "c06")
#: 24 and 31 December: working days (f02), counted in a count of Arbeitstage or Werktage under f40.
YEAR_END_DAYS = ((12, 24), (12, 31))


def year_end(due: date) -> list[str]:
    """f02 for a label on 24 or 31 December, which stays where it is."""
    return ["f02"] if (due.month, due.day) in YEAR_END_DAYS else []


def tag_plain(item: dict[str, Any], *ids: str) -> dict[str, Any]:
    """Tag an item whose conventions are none of them disputed."""
    return with_conventions(item, [*ids, *year_end(date.fromisoformat(item["expected_due"]))])


def count_without_year_end(event: date, amount: int, unit: str) -> list[date]:
    """The other reading of f40: the ``amount``-th Arbeitstag or Werktag after ``event`` when 24 and 31 December do not
    count, by :func:`law.count_days`, under the nationwide holidays and under each Land's; the distinct days, in order (a
    count that reaches 6 January ends a day later in the three Länder that keep that day as a holiday)."""
    saturday = unit == "werktage"
    found: set[date] = set()
    for region in (None, *law.LAENDER):
        n = amount
        while True:
            counted = law.count_days(event, n, region, saturday_counts=saturday)
            kept = [d for d in counted if (d.month, d.day) not in YEAR_END_DAYS]
            if len(kept) == amount:
                assert kept[-1].weekday() != 5, (
                    event,
                    amount,
                    unit,
                    kept[-1],
                )  # never a Saturday end to move
                found.add(kept[-1])
                break
            n += 1
    return sorted(found)


def tag_count(item: dict[str, Any], event: date, amount: int, unit: str) -> dict[str, Any]:
    """A count of Arbeitstage or Werktage over the year's end (f40, disputed), with the days under the other reading."""
    label = date.fromisoformat(item["expected_due"])
    others = [d for d in count_without_year_end(event, amount, unit) if d != label]
    return with_conventions(item, [*PRIVATE_IDS, "f40", *year_end(label)], others)


def count_leaving_out(event: date, amount: int, unit: str, region: str | None, why: Derivation, *,
                      left_out: tuple[date, ...], words: str) -> date:  # fmt: skip
    """The ``amount``-th Arbeitstag (Monday to Friday) or Werktag (Monday to Saturday) after ``event`` for a period a
    letter sets and defines itself: besides Sundays and public holidays, the days ``left_out`` that the letter names do
    not count (``words`` is how the letter names them).

    Legal basis: § 186 BGB (§§ 187 to 193 BGB are rules of interpretation for the periods that a legal transaction sets,
    so the letter's own definition of the days that count comes first), § 187 Abs. 1 BGB (the day of the event is not
    counted; counting starts the next day), § 193 BGB (an end on a Saturday, Sunday or public holiday would move to the
    next working day; the caller asserts that the count ends on a working day, so it never does)."""
    saturday = unit == "werktage"
    n = amount
    while True:
        counted = law.count_days(event, n, region, saturday_counts=saturday)
        kept = [d for d in counted if d not in left_out]
        if len(kept) == amount:
            break
        n += 1
    end = kept[-1]
    named = [fmt(d) for d in counted if d in left_out]
    holidays = []
    d = event + timedelta(days=1)
    while d <= end:
        name = law.holiday_name(d, region)
        if name:
            holidays.append(f"{name} {d.isoformat()}")
        d += timedelta(days=1)
    label = "Werktage (Mon–Sat)" if saturday else "Arbeitstage (Mon–Fri)"
    why.add(
        f"§ 187 Abs. 1 BGB: {fmt(event)} is not counted; counting {amount} {label} from {fmt(event + timedelta(days=1))}"
        + (f", skipping {', '.join(holidays)}" if holidays else "")
        + f", and leaving out {', '.join(named)}, which the letter excludes ({words}; § 186 BGB)"
        + f" → day {amount} is {fmt(end)}."
    )
    return end


def _own_count_item(event: date, amount: int, unit: str, title: str, hand: str, *, left_out: tuple[date, ...],
                    words: str) -> dict[str, Any]:  # fmt: skip
    """A count of days that the letter defines itself, leaving out ``left_out`` (f19)."""

    def calc(region: str | None) -> tuple[date, Derivation]:
        why = Derivation()
        end = count_leaving_out(event, amount, unit, region, why, left_out=left_out, words=words)
        assert law.is_working_day(end, region), (title, end)  # no § 193 BGB question
        why.add(f"{fmt(end)} is a working day ({law.calendar_label(region)}), no shift.")
        return end, why

    item = dated_item(
        kind="deadline", nature="declaration", title=title, calc=calc, region=None,
        spec=spec("relative", anchor="document_date", amount=amount, unit=unit, shift=True),
        rule=f"Period of {amount} days of the kind the letter defines, counted from the day after the letter date; the "
             "letter itself leaves out further days (f19).",
    )  # fmt: skip
    return with_conventions(check(item, hand), [*PRIVATE_IDS, "f19", *year_end(date.fromisoformat(hand))])


def tag_contract(contract: dict[str, Any], regime: str) -> dict[str, Any]:
    """c22 (disputed): a cancel-by day on a Saturday, Sunday or holiday stays; the other reading moves it (§ 193 BGB)."""
    cancel_by = date.fromisoformat(contract["expected_cancel_by"])
    moved = law.shift_to_working_day(cancel_by, None, Derivation(), "§ 193 BGB")
    ids = ["c01", *(["c21"] if regime in ("tkg56", "bgb309_new") else []), "c22"]
    return with_conventions(contract, ids, {"expected_cancel_by": [moved] if moved != cancel_by else []})


DAYS_RULE = (
    "Payment within a number of days of the invoice date: the invoice day is not counted (§ 187 Abs. 1 BGB), the "
    "period ends with its last day (§ 188 Abs. 1 BGB), and an end on a Saturday, Sunday or public holiday moves to the "
    "next working day (§ 193 BGB)."
)
WEEKS_RULE = (
    "Payment within weeks of the invoice date: the invoice day is not counted (§ 187 Abs. 1 BGB), the weeks end on the "
    "invoice day's weekday (§ 188 Abs. 2 BGB), and an end on a Saturday, Sunday or public holiday moves to the next "
    "working day (§ 193 BGB)."
)


def _pay_item(event: date, amount: int, unit: str, total: float, title: str, hand: str, *,
              nature: str = "payment", kind: str = "payment", rule: str | None = None) -> dict[str, Any]:  # fmt: skip
    """A payment (or a declaration) due a number of days or weeks after the letter's date."""
    return check(
        event_period_item(event=event, amount=amount, unit=unit, region=None, kind=kind, nature=nature, title=title,
                          anchor="document_date", money=total if kind == "payment" else None,
                          rule=rule or (WEEKS_RULE if unit == "weeks" else DAYS_RULE), shift_citation="§ 193 BGB"),
        hand,
    )  # fmt: skip


def _fixed(due: date, title: str, hand: str, *, kind: str = "payment", nature: str = "payment",
           money: float | None = None, rule: str = "Payment date stated in the letter.") -> dict[str, Any]:  # fmt: skip
    """A date stated in a private letter: a working day in every Land."""
    assert all(law.is_working_day(due, land) for land in law.LAENDER), (title, due)
    return check(
        fixed_item(due=due, region=None, kind=kind, nature=nature, title=title, money=money, rule=rule), hand
    )


# ==================================================================================================
# Family 4 — invoice_relative (a period after the invoice date)
# ==================================================================================================


def invoice_relative() -> list[Case]:
    cases: list[Case] = []

    def make(case_id: str, variant: str, org: Org, person: Person, salutation: str, d: date,
             refs: list[tuple[str, str]], table: Table, total: float, intro: str, pay: str, key: str,
             item: dict[str, Any], subject: str, *, extra: str = "", photo: bool = False,
             closing: tuple[str, tuple[str, ...]] = ("Mit freundlichen Grüßen", ()),
             optional: list[dict[str, Any]] | None = None, notes: str = "") -> Case:  # fmt: skip
        info, date_line = _layout(variant, org, refs, d, "Rechnungsdatum")
        letter = Letter(org=org, recipient=person, info=info, subject=subject, salutation=salutation, date_line=date_line,
                        blocks=[P(intro), table, P(pay), *([P(extra)] if extra else []),
                                Sign(closing[0], closing[1] or (org.name,))],
                        style=STYLES[variant], created=created(d), running_ref=" · ".join(f"{a} {b}" for a, b in refs))  # fmt: skip
        return _case(
            case_id, "invoice_relative", variant, letter,
            truth(kind="invoice", sender=org.name, document_date=d, references=refs, amounts=[total],
                  items=[tag_plain(item, *PRIVATE_IDS)], optional_items=optional),
            [de(d), key, eur_plain(total)], photo=photo, notes=notes,
        )  # fmt: skip

    # O1 (photo) — joinery, BW: Fri 18.12. + 14 days = Fri 01.01. (Neujahr) → Sat, Sun → Mon 04.01. (+12).
    o1 = "holdout5-invoice_relative-O1"
    d = drawn(o1, SENDER_DAYS, on(-5))
    org = O.company("Schreinerei Beispielhaspel GmbH", "Hobelbankweg 11", "72770", "Beispielspinnweiler", monogram="SH",
                    accent=(95, 55, 25), style="band", tagline="Möbel nach Maß · Innenausbau · Treppen",
                    phone="07121 555 48 30", email="rechnung@schreinerei-beispielhaspel.example",
                    hr="AG Musterreutwirk HRB 74 811", account="5548300")  # fmt: skip
    person = Person("Henrike Musterloden", "Spindelgasse 4", "72770", "Beispielspinnweiler")
    table, total = _sum_table([("Einbauschrank für die Dachschräge, Eiche geölt, 3,20 m, gefertigt und montiert", 3180.00),
                               ("Innenbeleuchtung mit LED-Leisten und Türkontakt", 245.00),
                               ("Alten Kleiderschrank abgebaut und entsorgt", 90.00)],
                              ("Leistung", "EUR"), "Rechnungsbetrag")  # fmt: skip
    refs = [("Rechnungs-Nr.", "SH-2612-077"), ("Auftrags-Nr.", "A-26-0412")]
    cases.append(make(
        o1, "O", org, person, "Sehr geehrte Frau Musterloden,", d, refs, table, total,
        f"am {de(on(-9))} haben wir den Einbauschrank in der Dachschräge Ihres Schlafzimmers aufgestellt und eingepasst. "
        "Für Fertigung und Montage berechnen wir Ihnen:",
        "Bitte überweisen Sie den Gesamtbetrag innerhalb von 14 Tagen nach dem Rechnungsdatum unter Angabe der "
        "Rechnungsnummer.",
        "innerhalb von 14 Tagen nach dem Rechnungsdatum",
        _pay_item(d, 14, "days", total, "Rechnung SH-2612-077 bezahlen", iso(12)), "Rechnung Einbauschrank Dachgeschoss",
        extra="Das Pflegeöl für die Eichenfronten haben wir Ihnen dagelassen; einmal im Jahr aufgetragen, bleibt das Holz "
              "lange schön.",
        photo=True, notes="Fourteen days end on New Year's Day; § 193 BGB moves the payment day over the weekend to Monday.",
    ))  # fmt: skip

    # O2 — tree surgeons, SH: four weeks from Fri 18.12. → Fri 15.01. (+23), a working day.
    o2 = "holdout5-invoice_relative-O2"
    d = drawn(o2, SENDER_DAYS, on(-5))
    org = O.company("Garten- und Landschaftsbau Musterflachs GmbH", "Baumschulenweg 9", "25335", "Musterleinhafen",
                    monogram="GM", accent=(30, 90, 45), style="logo", tagline="Baumpflege · Gartengestaltung · Winterdienst",
                    phone="04121 555 60 12", email="buero@galabau-musterflachs.example", account="5560120")  # fmt: skip
    person = Person("Jannik Beispielkordel", "Deichgrafenweg 15", "25335", "Musterleinhafen")
    table, total = _sum_table([("Fällung einer Fichte, etwa 18 m, in Seilklettertechnik", 890.00),
                               ("Schnittgut gehäckselt und abgefahren", 210.00), ("Wurzelstock ausgefräst", 160.00)],
                              ("Leistung", "EUR"), "Gesamtbetrag")  # fmt: skip
    refs = [("Rechnung", "GM-26-1180")]
    cases.append(make(
        o2, "O", org, person, "Moin Herr Beispielkordel,", d, refs, table, total,
        f"die Fichte an Ihrer Grundstücksgrenze haben wir am {de(on(-8))} gefällt; die Genehmigung der Gemeinde lag vor, "
        "und das Stammholz liegt wie besprochen neben Ihrem Carport. Unsere Arbeiten im Einzelnen:",
        "Den Rechnungsbetrag zahlen Sie bitte binnen vier Wochen ab Rechnungsdatum.",
        "binnen vier Wochen ab Rechnungsdatum",
        _pay_item(d, 4, "weeks", total, "Rechnung GM-26-1180 bezahlen", iso(23)), "Rechnung Baumfällung",
        extra="Für die Nachpflanzung, die die Gemeinde verlangt, schicken wir Ihnen im Februar gern ein Angebot.",
        closing=("Beste Grüße", ("Ihr Team von Musterflachs",)),
    ))  # fmt: skip

    # P1 (photo) — removals, SN: Mon 21.12. + 10 days = Thu 31.12. (+8), a working day (f02).
    p1 = "holdout5-invoice_relative-P1"
    d = drawn(p1, SENDER_DAYS, on(-2))
    org = O.company("Umzüge Beispielzwirn GmbH", "Möbelwagenstraße 3", "04315", "Musterspulitz", monogram="UZ",
                    accent=(0, 75, 130), style="logo", tagline="Privatumzüge · Seniorenumzüge · Möbellager",
                    phone="0341 555 27 90", email="abrechnung@umzuege-beispielzwirn.example", account="5527900")  # fmt: skip
    person = Person("Wiebke Musterkattun", "Am Garnspeicher 8", "04318", "Musterspulitz")
    table, total = _sum_table([("Umzug mit 3 Packern und Lkw 7,5 t, 7 Stunden à 165,00 €", 1155.00),
                               ("Halteverbotszone beantragt und aufgestellt", 95.00), ("40 Umzugskartons", 80.00)],
                              ("Leistung", "EUR"), "Rechnungsbetrag")  # fmt: skip
    refs = [("Rechnungsnummer", "UZ-4471-26"), ("Kundennummer", "20 918")]
    cases.append(make(
        p1, "P", org, person, "Sehr geehrte Frau Musterkattun,", d, refs, table, total,
        f"wir hoffen, Sie haben sich in Ihrer neuen Wohnung schon gut eingelebt. Für den Umzug am {de(on(-7))} stellen wir "
        "Ihnen in Rechnung:",
        "Überweisen Sie den vollen Betrag bitte innerhalb von 10 Tagen ab Rechnungsdatum auf unser Konto.",
        "innerhalb von 10 Tagen ab Rechnungsdatum",
        _pay_item(d, 10, "days", total, "Umzugsrechnung bezahlen", iso(8)), "Rechnung über Ihren Umzug",
        photo=True, notes=f"Ten days end on {iso(8)}, a working day (f02).",
    ))  # fmt: skip

    # P2 — tax adviser, BY: Mon 21.12. + 30 days = Wed 20.01. (+28), a working day. The adviser fetches the assessment
    # data herself; the letter asks nothing else of the client.
    p2 = "holdout5-invoice_relative-P2"
    d = drawn(p2, SENDER_DAYS, on(-2))
    year = FINAL_DAY.year - 1
    org = O.company("Steuerberatung Corinna Beispielserge", "Kanzleigasse 6", "93047", "Musterweberau", monogram="CB",
                    accent=(60, 40, 90), style="minimal", tagline="Steuerberaterin · Lohn · Jahresabschluss",
                    phone="0941 555 33 70", email="kanzlei@stb-beispielserge.example", vat="USt-IdNr. DE555337001",
                    account="5533700")  # fmt: skip
    person = Person("Malte Beispielbatist", "Tuchmacherstraße 19", "93051", "Musterweberau")
    table, total = _sum_table([(f"Erklärung zur Einkommensteuer {year}, Gebühr nach § 24 Abs. 1 Nr. 1 StBVV", 486.00),
                               ("Anlage V für die vermietete Wohnung (§ 27 StBVV)", 214.00),
                               ("Pauschale für Post und Telekommunikation (§ 16 StBVV)", 20.00)],
                              ("Gebührenposition", "EUR"), "Vergütung")  # fmt: skip
    refs = [("Rechnung", "BS-26-0905"), ("Mandant", "1127")]
    cases.append(make(
        p2, "P", org, person, "Sehr geehrter Herr Beispielbatist,", d, refs, table, total,
        f"Ihre Einkommensteuererklärung für {year} habe ich am {de(on(-10))} elektronisch an das Finanzamt übermittelt. "
        "Nach der Steuerberatervergütungsverordnung berechne ich:",
        "Die Vergütung wird 30 Tage nach dem Rechnungsdatum zur Zahlung fällig; damit ich Ihre Zahlung zuordnen kann, "
        "schreiben Sie die Nummer dieser Rechnung in den Überweisungstext.",
        "30 Tage nach dem Rechnungsdatum zur Zahlung fällig",
        _pay_item(d, 30, "days", total, "Steuerberatervergütung bezahlen", iso(28)),
        f"Vergütungsrechnung Einkommensteuererklärung {year}",
        extra="Die Daten des Steuerbescheids ruft meine Kanzlei elektronisch beim Finanzamt ab. Ich gleiche sie mit der "
              "Erklärung ab und melde mich bei Ihnen, wenn das Finanzamt von ihr abweicht.",
        closing=("Mit freundlichen Grüßen", ("Corinna Beispielserge", "Steuerberaterin")),
    ))  # fmt: skip

    # Q1 (photo) — orthodontist, NI, free of VAT: three weeks from Mon 21.12. → Mon 11.01. (+19).
    q1 = "holdout5-invoice_relative-Q1"
    d = drawn(q1, SENDER_DAYS, on(-2))
    org = O.company("Kieferorthopädische Praxis Dr. Sanne Musterchenille", "Am Ledenhof 3", "49074", "Beispielwirkbrück",
                    monogram="KC", accent=(0, 105, 120), style="logo", tagline="Kieferorthopädie für Kinder und Erwachsene",
                    phone="0541 555 81 40", email="abrechnung@kfo-musterchenille.example", account="5581400")  # fmt: skip
    person = Person("Svenja Beispieltaft", "Haspelstraße 27", "49076", "Beispielwirkbrück")
    table, total = _sum_table([("Eigenanteil 20 % der kieferorthopädischen Behandlung, viertes Quartal", 142.60),
                               ("Mehrkosten zahnfarbene Keramikbrackets laut Vereinbarung", 120.00)],
                              ("Behandlung Mats Beispieltaft", "EUR"), "Summe (umsatzsteuerfrei, § 4 Nr. 14 UStG)",
                              vat=False)  # fmt: skip
    refs = [("Rechnungs-Nr.", "KC-26-3318"), ("Patient", "P-0871")]
    cases.append(make(
        q1, "Q", org, person, "Sehr geehrte Frau Beispieltaft,", d, refs, table, total,
        "für die Behandlung Ihres Sohnes im vierten Quartal berechnen wir die Anteile, die Ihre Krankenkasse nicht "
        "übernimmt:",
        "Wir bitten um Ausgleich innerhalb von drei Wochen nach Rechnungsdatum.",
        "innerhalb von drei Wochen nach Rechnungsdatum",
        _pay_item(d, 3, "weeks", total, "Kieferorthopädie-Rechnung bezahlen", iso(19)),
        "Privatrechnung kieferorthopädische Behandlung",
        extra="Den Eigenanteil erstattet Ihnen die Krankenkasse, wenn die Behandlung planmäßig abgeschlossen ist. Heben "
              "Sie die Rechnung deshalb bitte auf.",
        photo=True,
    ))  # fmt: skip

    # Q2 — heating engineers, TH: 30 days net from Thu 17.12. = Sat 16.01. → Mon 18.01. (+26). Cash discount for 14 days,
    # offered, not owed: Thu 31.12. (+8), a working day (f02).
    q2 = "holdout5-invoice_relative-Q2"
    d = drawn(q2, SENDER_DAYS, on(-6))
    org = O.company("Heizungs- und Sanitärtechnik Musterdrillich KG", "Rohrleitungsweg 14", "99084", "Beispielfädenrode",
                    monogram="HD", accent=(150, 45, 20), style="band", tagline="Heizung · Bad · Notdienst rund um die Uhr",
                    phone="0361 555 90 44", email="buchhaltung@musterdrillich.example", hr="AG Beispielfädenrode HRA 3390",
                    account="5590440")  # fmt: skip
    person = Person("Arne Mustermusselin", "Zwirnereistraße 5", "99086", "Beispielfädenrode")
    table, total = _sum_table([("Notdiensteinsatz: Umwälzpumpe der Gasheizung getauscht, 2,5 Stunden", 189.00),
                               ("Hocheffizienzpumpe 25-60, Ersatzteil", 312.00), ("Notdienstzuschlag am Wochenende", 200.00),
                               ("Anfahrt", 75.00)],
                              ("Position", "EUR"), "Endbetrag")  # fmt: skip
    discounted = round(total * 0.98, 2)
    refs = [("Rechnung Nr.", "HD 26-2207"), ("Auftrag", "ND-1212")]
    skonto = check(
        event_period_item(event=d, amount=14, unit="days", region=None, kind="payment", nature="payment",
                          title="Mit 2 % Skonto bezahlen (freiwillig)", anchor="document_date", money=discounted,
                          rule="Cash discount for payment within 14 days of the invoice date, offered and not owed (§§ 187, "
                               "188 BGB; § 193 BGB for an end on a Saturday, Sunday or holiday).",
                          shift_citation="§ 193 BGB"),
        iso(8),
    )  # fmt: skip
    cases.append(make(
        q2, "Q", org, person, "Sehr geehrter Herr Mustermusselin,", d, refs, table, total,
        f"am {de_weekday(on(-11))} ist bei Ihnen die Heizung ausgefallen. Unser Notdienst hat die defekte Umwälzpumpe noch "
        "am selben Abend ersetzt. Wir berechnen:",
        "Zahlungsbedingungen: rein netto binnen 30 Tagen ab Rechnungsdatum. Zahlen Sie innerhalb von 14 Tagen ab Rechnungsdatum, "
        f"ziehen Sie 2 % Skonto ab und überweisen nur {eur(discounted)}.",
        "rein netto binnen 30 Tagen ab Rechnungsdatum",
        _pay_item(d, 30, "days", total, "Rechnung HD 26-2207 bezahlen", iso(26)), "Rechnung Notdiensteinsatz Heizung",
        optional=[with_conventions(skonto, [*PRIVATE_IDS, "c10", *year_end(on(8))], [])],
        notes="Thirty days end on a Saturday and move to Monday (§ 193 BGB); the cash discount is offered, not owed: an "
              f"optional item, ending on {iso(8)} (f02).",
    ))  # fmt: skip

    # R1 (photo) — physiotherapy, private patient, MV, free of VAT: Thu 17.12. + 21 days = Thu 07.01. (+15).
    r1 = "holdout5-invoice_relative-R1"
    d = drawn(r1, SENDER_DAYS, on(-6))
    org = O.company("Physiotherapie Beispielflanell", "Webermarkt 2", "18055", "Musterkettenhagen", monogram="PF",
                    accent=(0, 95, 85), style="minimal", tagline="Krankengymnastik · Manuelle Therapie · Lymphdrainage",
                    phone="0381 555 42 18", email="praxis@physio-beispielflanell.example", account="5542180")  # fmt: skip
    person = Person("Pia Musterplüsch", "Kettfadenweg 10", "18057", "Musterkettenhagen")
    table, total = _sum_table([("8 × Manuelle Therapie à 38,50 €", 308.00), ("8 × Wärmetherapie mit Fango à 14,20 €", 113.60)],
                              ("Behandlungen", "EUR"), "Rechnungsbetrag (umsatzsteuerfrei)", vat=False)  # fmt: skip
    refs = [("Rechnungsnummer", "PF-2612-19")]
    cases.append(make(
        r1, "R", org, person, "Sehr geehrte Frau Musterplüsch,", d, refs, table, total,
        f"für die Behandlungen nach der Verordnung Ihres Orthopäden vom {de(on(-50))} berechnen wir Ihnen als "
        "Privatpatientin:",
        "Wir bitten Sie, den Betrag binnen 21 Tagen ab dem Datum dieser Rechnung zu überweisen.",
        "binnen 21 Tagen ab dem Datum dieser Rechnung",
        _pay_item(d, 21, "days", total, "Physiotherapie-Rechnung bezahlen", iso(15)), "Privatrechnung Physiotherapie",
        extra="Die Rechnung können Sie zusammen mit der Verordnung bei Ihrer privaten Krankenversicherung einreichen.",
        photo=True,
    ))  # fmt: skip

    # R2 — party caterers, RP: Mon 21.12. + 14 days = Mon 04.01. (+12), a working day.
    r2 = "holdout5-invoice_relative-R2"
    d = drawn(r2, SENDER_DAYS, on(-2))
    org = O.company("Partyservice Musterpopeline", "Festwiese 7", "55116", "Beispielwollheim", monogram="PM",
                    accent=(140, 30, 70), style="logo", tagline="Buffets · Fingerfood · Feiern bis 150 Gäste",
                    phone="06131 555 77 31", email="feiern@partyservice-musterpopeline.example", account="5577310")  # fmt: skip
    person = Person("Lennart Beispielfries", "Garnweg 3", "55118", "Beispielwollheim")
    table, total = _sum_table([("Warm-kaltes Buffet „Rheinhessen“ für 34 Personen à 29,50 €", 1003.00),
                               ("Geschirr, Besteck und Gläser (Leihgebühr)", 85.00),
                               ("Servicekraft, 5 Stunden à 32,00 €", 160.00)],
                              ("Ihre Feier", "EUR"), "Endbetrag")  # fmt: skip
    refs = [("Rechnung", "PM 26/412")]
    cases.append(make(
        r2, "R", org, person, "Lieber Herr Beispielfries,", d, refs, table, total,
        f"noch einmal herzlichen Glückwunsch zum 70. Geburtstag Ihres Vaters! Es hat uns gefreut, dass das Buffet am "
        f"{de(on(-3))} so gut ankam. Hier unsere Abrechnung:",
        "Bitte überweisen Sie den Endbetrag spätestens 14 Tage nach Rechnungsdatum.",
        "spätestens 14 Tage nach Rechnungsdatum",
        _pay_item(d, 14, "days", total, "Rechnung PM 26/412 bezahlen", iso(12)), "Rechnung für Ihre Familienfeier",
        extra="Das Leihgeschirr ist vollständig zurückgekommen; eine Kaution berechnen wir Ihnen daher nicht.",
        closing=("Herzliche Grüße", ("Ihr Partyservice Musterpopeline",)),
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 5 — dunning_fixed (pay by a date the letter names)
# ==================================================================================================


def dunning_fixed() -> list[Case]:
    cases: list[Case] = []

    def make(case_id: str, variant: str, org: Org, person: Person, salutation: str, d: date, due: date, hand: str,
             subject: str, refs: list[tuple[str, str]], rows: list[tuple[str, float]], body: str, pay: str,
             due_text: str, signer: tuple[str, ...], *, extra: str = "", kind: str = "dunning", photo: bool = False,
             closing: str = "Mit freundlichen Grüßen", header: str = "Offene Posten", notes: str = "") -> Case:  # fmt: skip
        total = round(sum(v for _, v in rows), 2)
        item = _fixed(
            due, "Rückstand bezahlen", hand, money=total, rule="Payment date stated in the reminder."
        )
        table = Table(rows=(*((label, eur_plain(v)) for label, v in rows), ("Gesamt", eur_plain(total))),
                      header=(header, "EUR"), value_width=30, bold_rows=(len(rows),), rule_before=(len(rows),))  # fmt: skip
        info, date_line = _layout(variant, org, refs, d, "Schreiben vom")
        letter = Letter(org=org, recipient=person, subject=subject, salutation=salutation, info=info, date_line=date_line,
                        blocks=[P(body), table, P(pay), *([P(extra)] if extra else []), Sign(closing, signer)],
                        style=STYLES[variant], created=created(d))  # fmt: skip
        return _case(
            case_id, "dunning_fixed", variant, letter,
            truth(kind=kind, sender=org.name, document_date=d, references=refs, amounts=[total],
                  items=[tag_plain(item, *PRIVATE_IDS)]),
            [de(d), due_text, eur_plain(total)], photo=photo, notes=notes,
        )  # fmt: skip

    # O1 (photo) — invoice-purchase service for an online shop, BE: letter Fri 18.12., pay by Mon 04.01. (+12).
    o1 = "holdout5-dunning_fixed-O1"
    d = drawn(o1, SENDER_DAYS, on(-5))
    due = on(12)
    org = O.company("Beispielvelours Payments GmbH", "Köpenicker Weberhof 12", "10179", "Berlin", monogram="BV",
                    accent=(70, 40, 120), style="minimal", tagline="Rechnungskauf und Ratenzahlung für Onlineshops",
                    phone="030 555 18 72", email="forderungen@beispielvelours-payments.example",
                    hr="AG Charlottenburg-Muster HRB 220 418", account="5518720")  # fmt: skip
    person = Person("Tamara Beispielsatin", "Spinnereihof 6", "10999", "Berlin")
    cases.append(make(
        o1, "O", org, person, "Guten Tag Frau Beispielsatin,", d, due, iso(12), "Zahlungserinnerung zu Ihrem Rechnungskauf",
        [("Kundennummer", "BV-7 730 218"), ("Bestellung", "WF-118 4402")],
        [("Bestellung bei wohnfaden-muster.example: Kissenhüllen und Wohndecke", 89.90), ("Mahngebühr", 2.50)],
        f"Sie haben am {de(on(-38))} in unserem Partnershop wohnfaden-muster.example auf Rechnung bestellt. Der Shop hat "
        "uns die Forderung aus diesem Kauf abgetreten; zahlen Sie deshalb bitte nur an uns. Bisher ist bei uns kein Geld "
        "eingegangen.",
        f"Bitte überweisen Sie den offenen Betrag so, dass er spätestens am {de_weekday(due)} auf unserem Konto "
        "gutgeschrieben ist.",
        de_weekday(due), ("Ihr Kundenservice", "Beispielvelours Payments GmbH"),
        extra="Haben Sie die Ware zurückgeschickt oder schon bezahlt? Dann melden Sie sich bitte kurz, damit wir Ihr "
              "Kundenkonto prüfen können.",
        photo=True,
    ))  # fmt: skip

    # O2 — property manager, HH: letter Mon 21.12., pay by Thu 07.01. (+15), written in the long form.
    o2 = "holdout5-dunning_fixed-O2"
    d = drawn(o2, SENDER_DAYS, on(-2))
    due = on(15)
    org = O.company("Hausverwaltung Musterorganza & Co. KG", "Tuchmacherstieg 3", "22083", "Hamburg", monogram="HO",
                    accent=(20, 55, 95), style="band", tagline="Miethausverwaltung · Wohnungseigentum",
                    phone="040 555 63 20", email="mietenbuchhaltung@hv-musterorganza.example",
                    hr="AG Hamburg-Muster HRA 118 402", account="5563200")  # fmt: skip
    person = Person(
        "Gesa Beispielmerino", "Kammgarnstraße 44", "22089", "Hamburg", extra="Wohnung 3. OG rechts"
    )
    cases.append(make(
        o2, "O", org, person, "Sehr geehrte Frau Beispielmerino,", d, due, iso(15),
        "Ihr Mietkonto: Rückstand und Heizkostennachzahlung", [("Mietkonto", "KS44-3R-0207")],
        [("Restmiete Dezember", 415.00), ("Nachzahlung laut Heizkostenabrechnung", 238.16)],
        "auf Ihrem Mietkonto ist von der Dezembermiete bisher nur ein Teilbetrag eingegangen. Auch die Nachzahlung aus der "
        "Heizkostenabrechnung, die wir Ihnen im Herbst geschickt haben, steht noch aus.",
        f"Wir bitten Sie, den Gesamtbetrag bis zum {de_long(due)} auf das Mietkonto zu überweisen.",
        de_long(due), ("Hausverwaltung Musterorganza & Co. KG", "Mietenbuchhaltung"),
        extra="Sind Sie in finanzielle Schwierigkeiten geraten, rufen Sie uns bitte an. Wir finden lieber gemeinsam eine "
              "Lösung, als einen Rückstand anwachsen zu lassen.",
        kind="rent_lease", header="Rückstand",
    ))  # fmt: skip

    # P1 — municipal utility, NW: letter Thu 17.12., pay by Thu 31.12. (+8), a working day (f02).
    p1 = "holdout5-dunning_fixed-P1"
    d = drawn(p1, SENDER_DAYS, on(-6))
    due = on(8)
    org = O.company("Stadtwerke Beispieljutefeld GmbH", "Versorgungsring 1", "33602", "Beispieljutefeld", monogram="SJ",
                    accent=(0, 85, 140), style="logo", tagline="Strom · Erdgas · Trinkwasser · Fernwärme",
                    phone="0521 555 30 30", email="mahnwesen@stadtwerke-beispieljutefeld.example",
                    hr="AG Beispieljutefeld HRB 3030", account="5530300")  # fmt: skip
    person = Person("Konstantin Musterangora", "Bleicherweg 12", "33604", "Beispieljutefeld")
    cases.append(make(
        p1, "P", org, person, "Sehr geehrter Herr Musterangora,", d, due, iso(8), "Mahnung – offene Abschläge Strom",
        [("Vertragskonto", "2204 7718 31")],
        [("Abschlag November", 78.00), ("Abschlag Dezember", 78.00), ("Mahnentgelt", 1.50)],
        "für Ihre Stromlieferung sind die Abschläge der letzten beiden Monate offen. Eine Lastschrift konnten wir nicht "
        "einziehen, weil uns für Ihr Vertragskonto kein gültiges Mandat mehr vorliegt.",
        f"Gleichen Sie den Rückstand bitte bis zum {de(due)} aus. Bleibt die Zahlung aus, müssen wir eine Unterbrechung "
        "der Belieferung vorbereiten, die wir Ihnen vorher gesondert ankündigen würden.",
        de(due), ("Stadtwerke Beispieljutefeld GmbH", "Forderungsmanagement"),
        kind="utility_bill", notes=f"The payment day is {due}, a working day (f02).",
    ))  # fmt: skip

    # Q1 (photo) — independent school, BB: letter Thu 17.12., pay by Tue 05.01. (+13), with its weekday.
    q1 = "holdout5-dunning_fixed-Q1"
    d = drawn(q1, SENDER_DAYS, on(-6))
    due = on(13)
    org = O.company("Freie Schule Musterklöppel e.V.", "Schulgarten 2", "14469", "Beispielspitzow", monogram="FS",
                    accent=(120, 70, 0), style="logo", tagline="Staatlich anerkannte Grundschule in freier Trägerschaft",
                    phone="0331 555 46 10", email="verwaltung@freie-schule-musterkloeppel.example", account="5546100")  # fmt: skip
    person = Person("Ilse Beispielrüsche", "Spitzenweg 7", "14469", "Beispielspitzow")
    cases.append(make(
        q1, "Q", org, person, "Liebe Frau Beispielrüsche,", d, due, iso(13), "Ausstehendes Schulgeld für Emil",
        [("Elternkonto", "FS-0412")],
        [("Schulgeld November", 145.00), ("Schulgeld Dezember", 145.00), ("Essensgeld Dezember", 62.00)],
        "beim Abgleich unserer Konten ist uns aufgefallen, dass das Schulgeld für November und Dezember und das Essensgeld "
        "für Dezember noch nicht bei uns angekommen sind.",
        f"Bitte überweisen Sie den Betrag bis {de_weekday(due)} auf unser Schulkonto.",
        f"bis {de_weekday(due)}", ("Geschäftsführung der Freien Schule Musterklöppel",),
        extra="Belastet das Schulgeld Ihre Familie gerade stark, sprechen Sie uns an: Unsere Beitragsordnung sieht eine "
              "Ermäßigung vor.",
        photo=True, closing="Herzliche Grüße", header="Noch offen",
    ))  # fmt: skip

    # Q2 — motor insurer's reminder with a payment period under § 38 VVG, HE: letter Thu 17.12., pay by Fri 08.01. (+16),
    # more than the two weeks the statute asks.
    q2 = "holdout5-dunning_fixed-Q2"
    d = drawn(q2, SENDER_DAYS, on(-6))
    due = on(16)
    assert due >= d + timedelta(days=14)
    org = O.company("Beispielbrokat Versicherung AG", "Policenhof 4", "63065", "Musterwebach", monogram="BB",
                    accent=(10, 50, 100), style="band", tagline="Kraftfahrtversicherung · Beitragsservice",
                    phone="069 555 21 00", email="beitragsservice@beispielbrokat.example",
                    hr="AG Musterwebach HRB 21 004", account="5521000")  # fmt: skip
    person = Person("Bjarne Mustervolant", "Stickereistraße 3", "63067", "Musterwebach")
    cases.append(make(
        q2, "Q", org, person, "Sehr geehrter Herr Mustervolant,", d, due, iso(16),
        "Zahlungsaufforderung mit Fristsetzung – Ihre Kraftfahrtversicherung",
        [("Versicherungsschein", "KF-4471 0293"), ("Kennzeichen", "MW-BV 218")],
        [("Folgebeitrag Haftpflicht und Teilkasko, viertes Quartal", 168.40), ("Mahnkosten", 3.00)],
        f"der Beitrag für das laufende Quartal war am {de(on(-83))} fällig. Trotz unserer Erinnerung haben wir ihn bis "
        "heute nicht erhalten.",
        f"Nach § 38 des Versicherungsvertragsgesetzes setzen wir Ihnen hiermit eine Zahlungsfrist bis zum {de(due)}.",
        de(due), ("Beispielbrokat Versicherung AG", "Beitragsservice"),
        extra="Bitte beachten Sie: Zahlen Sie bis zum Ablauf dieser Frist nicht, sind wir für einen danach eintretenden "
              "Schaden nicht zur Leistung verpflichtet, solange Sie mit der Zahlung im Verzug sind. Außerdem können wir "
              "den Vertrag dann ohne Einhaltung einer Frist kündigen.",
        kind="insurance", header="Beitragsrückstand",
    ))  # fmt: skip

    # R1 — debt collector for a gym, BY: letter Sat 19.12., pay by Tue 12.01. (+20).
    r1 = "holdout5-dunning_fixed-R1"
    d = drawn(r1, SENDER_DAYS, on(-4))
    due = on(20)
    org = O.company("Forderungsmanagement Musterplissee GmbH", "Faltenweg 21", "80337", "Musterplissing", monogram="FP",
                    accent=(45, 45, 60), style="minimal", tagline="Registriertes Inkassodienstleistungsunternehmen",
                    phone="089 555 70 12", email="akte@fm-musterplissee.example", hr="AG Musterplissing HRB 77 120",
                    account="5570120")  # fmt: skip
    person = Person("Hedda Beispielquaste", "Bortenstraße 5", "81369", "Musterplissing")
    cases.append(make(
        r1, "R", org, person, "Sehr geehrte Frau Beispielquaste,", d, due, iso(20),
        "Letzte außergerichtliche Zahlungsaufforderung", [("Aktenzeichen", "FP-26-118 774"), ("Gläubigerin", "Faserkraft Fitness GmbH")],
        [("Mitgliedsbeiträge September bis November, 3 × 39,90 €", 119.70),
         ("Rücklastschriftgebühren der Gläubigerin", 9.00), ("Inkassovergütung", 54.00)],
        "die Faserkraft Fitness GmbH hat uns beauftragt, ihre Forderung gegen Sie einzuziehen. Es geht um die "
        "Mitgliedsbeiträge für September bis November, die trotz Mahnung des Studios offen geblieben sind.",
        f"Begleichen Sie die Gesamtforderung bitte bis zum {de(due)}; maßgeblich ist der Eingang des Geldes auf unserem "
        "Konto.",
        de(due), ("Forderungsmanagement Musterplissee GmbH", "Sachbearbeitung"),
        extra="Haben Sie die Mitgliedschaft rechtzeitig gekündigt oder schon gezahlt, schicken Sie uns bitte einen Beleg. "
              "Andernfalls empfehlen wir unserer Auftraggeberin, die Forderung gerichtlich geltend zu machen.",
        header="Forderungsaufstellung",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 6 — appointment
# ==================================================================================================


def appointment() -> list[Case]:
    cases: list[Case] = []

    def make(case_id: str, variant: str, org: Org, person: Person, salutation: str, d: date, when: date, time: str,
             hand: str, subject: str, refs: list[tuple[str, str]], body: list[Block], key: list[str], *,
             kind: str = "appointment", ids: tuple[str, ...] = ("c01",), photo: bool = False, notes: str = "",
             signer: tuple[str, ...] = (), closing: str = "Mit freundlichen Grüßen",
             rule: str = "Appointment set by the sender; appointments are kept as set.") -> Case:  # fmt: skip
        item = check(
            fixed_item(due=when, region=org.region, kind="appointment", nature="appointment", title=subject, time=time,
                       rule=rule, appointment=True),
            hand,
        )  # fmt: skip
        info, date_line = _layout(variant, org, refs, d)
        letter = Letter(org=org, recipient=person, subject=subject, salutation=salutation, info=info, date_line=date_line,
                        blocks=[*body, Sign(closing, signer or (org.name,))], style=STYLES[variant],
                        created=created(d))  # fmt: skip
        return _case(
            case_id, "appointment", variant, letter,
            truth(kind=kind, sender=org.name, document_date=d, references=refs, amounts=[],
                  items=[with_conventions(item, list(ids))]),
            [de(d), *key], region=org.region, photo=photo, notes=notes,
        )  # fmt: skip

    # O1 (photo) — radiology practice, HB: letter Mon 21.12., MRI Thu 07.01. (+15), 07:45.
    o1 = "holdout5-appointment-O1"
    d = drawn(o1, SENDER_DAYS, on(-2))
    when = on(15)
    org = O.company("Radiologische Praxis Beispielgobelin", "Am Tuchhafen 3", "28195", "Bremen", monogram="RG",
                    accent=(0, 80, 125), style="logo", tagline="MRT · CT · Röntgen · Mammographie", phone="0421 555 64 00",
                    email="termine@radiologie-beispielgobelin.example", account="5564000")  # fmt: skip
    person = Person("Dorian Musterstramin", "Leinenweberstraße 22", "28199", "Bremen")
    cases.append(make(
        o1, "O", org, person, "Sehr geehrter Herr Musterstramin,", d, when, "07:45", iso(15), "Ihr MRT-Termin",
        [("Patientennummer", "RG-550 218")],
        [P(f"für die Kernspintomographie Ihres rechten Knies haben wir Sie eingeplant: **{de_weekday(when)}, 07:45 Uhr**. "
           "Den Empfang finden Sie im Erdgeschoss gleich links."),
         P("Bringen Sie bitte die Überweisung, Ihre Versichertenkarte und frühere Aufnahmen des Knies mit. Schmuck, Uhren "
           "und Karten mit Magnetstreifen lassen Sie am besten zu Hause. Haben Sie einen Herzschrittmacher, eine "
           "Insulinpumpe oder Metall im Körper, melden Sie sich vor dem Termin telefonisch bei uns."),
         P("Wenn Sie verhindert sind, sagen Sie bitte spätestens einen Tag vorher ab; der Termin kann dann an einen anderen "
           "Patienten gehen.")],
        [de_weekday(when), "07:45 Uhr"], photo=True, signer=("Ihr Praxisteam",),
    ))  # fmt: skip

    # P1 — Amtsgericht, SN: letter Fri 18.12., hearing Tue 26.01. (+34), 10:30; personal attendance ordered.
    p1 = "holdout5-appointment-P1"
    d = drawn(p1, OFFICE_DAYS, on(-5))
    when = on(34)
    court = authority("Amtsgericht Musterzwickelau", "Gerichtsstraße 9", "08056", "Musterzwickelau", "SN",
                      ("Freistaat Sachsen", "Zivilabteilung"), phone="0375 555 42-0",
                      email="verwaltung@ag-musterzwickelau.justiz.sachsen.example", blz="86000000", account="4200310",
                      bank="Justizkasse Sachsen (Muster)", accent=(0, 90, 55))  # fmt: skip
    person = Person("Elias Beispielmolton", "Strickerweg 16", "08058", "Musterzwickelau")
    slot = f"{de_weekday(when)}, 10:30 Uhr"
    cases.append(make(
        p1, "P", court, person, "Sehr geehrter Herr Beispielmolton,", d, when, "10:30", iso(34),
        "Ladung zur Güteverhandlung und mündlichen Verhandlung", [("Aktenzeichen", "3 C 744/26")],
        [P("in dem Rechtsstreit Fensterbau Musterlitzen GmbH gegen Elias Beispielmolton wegen Werklohn hat das Gericht "
           "Termin bestimmt. Sie werden als Beklagter geladen:"),
         Box((slot, "Amtsgericht Musterzwickelau, Gerichtsstraße 9, Sitzungssaal 2.14",
              "Güteverhandlung, im Anschluss mündliche Verhandlung")),
         P("Das Gericht hat Ihr persönliches Erscheinen angeordnet (§ 141 ZPO), um den Sachverhalt mit Ihnen zu erörtern. "
           "Bleiben Sie dem Termin unentschuldigt fern, kann gegen Sie ein Ordnungsgeld festgesetzt werden. Bringen Sie "
           "bitte diese Ladung und Ihren Personalausweis mit."),
         P("Sie können sich durch eine Rechtsanwältin oder einen Rechtsanwalt vertreten lassen; Ihr persönliches Erscheinen "
           "bleibt dennoch angeordnet.")],
        [slot], signer=("Auf Anordnung des Gerichts", "Schuster, Justizangestellte als Urkundsbeamtin der Geschäftsstelle"),
    ))  # fmt: skip

    # P2 — meter operator, ST: letter Thu 17.12., meter exchange Tue 12.01. (+20) between 07:30 and 12:00 (f41).
    p2 = "holdout5-appointment-P2"
    d = drawn(p2, SENDER_DAYS, on(-6))
    when = on(20)
    org = O.company("Netzservice Musterchiffon GmbH", "Zählerplatz 4", "39104", "Musterseidenburg", monogram="NC",
                    accent=(0, 70, 110), style="band", tagline="Grundzuständiger Messstellenbetreiber",
                    phone="0391 555 80 80", email="zaehlerwechsel@netzservice-musterchiffon.example", account="5580800")  # fmt: skip
    person = Person("Vera Musternessel", "Webergasse 31", "39108", "Musterseidenburg")
    slot = f"{de_weekday(when)} zwischen 07:30 und 12:00 Uhr"
    cases.append(make(
        p2, "P", org, person, "Sehr geehrte Frau Musternessel,", d, when, "07:30", iso(20),
        "Ankündigung: Austausch Ihres Stromzählers", [("Zählernummer", "1 MCH 0071 8842"), ("Auftrag", "ZW-26-55120")],
        [P("als Messstellenbetreiber sind wir verpflichtet, die alten Ferraris-Zähler in unserem Gebiet nach und nach durch "
           "moderne Messeinrichtungen zu ersetzen. Ihr Zähler im Keller ist jetzt an der Reihe."),
         P(f"Unser Monteur kommt am **{slot}**. Für den Tausch braucht er rund dreißig Minuten; in dieser Zeit ist der Strom in Ihrer "
           "Wohnung abgeschaltet. Bitte sorgen Sie dafür, dass der Zählerschrank frei zugänglich ist."),
         P("Passt Ihnen der Termin nicht, buchen Sie online oder telefonisch einen anderen. Für den Austausch selbst "
           "entstehen Ihnen keine Kosten.")],
        [slot], ids=("c01", "f41"), kind="appointment",
        rule="Appointment set by the sender as a span of hours (f41); appointments are kept as set.",
        notes="A visit announced as a span of hours: the label is the day and the span's first time (f41).",
    ))  # fmt: skip

    # Q1 (photo) — garage, SL: letter Sat 19.12., inspection Sat 09.01. (+17), 08:15 — a Saturday, kept as set.
    q1 = "holdout5-appointment-Q1"
    d = drawn(q1, SENDER_DAYS, on(-4))
    when = on(17)
    org = O.company("Autowerkstatt Beispieltweed", "Gewerbering 12", "66115", "Musterkammgarnbach", monogram="AT",
                    accent=(150, 30, 30), style="logo", tagline="Inspektion · HU/AU · Reifenservice", phone="0681 555 19 19",
                    email="service@autowerkstatt-beispieltweed.example", account="5519190")  # fmt: skip
    person = Person("Joscha Mustersaum", "Schneiderweg 2", "66117", "Musterkammgarnbach")
    cases.append(make(
        q1, "Q", org, person, "Hallo Herr Mustersaum,", d, when, "08:15", iso(17),
        "Terminbestätigung Hauptuntersuchung und Ölwechsel", [("Auftrag", "W-26-3318"), ("Kennzeichen", "SB-JM 411")],
        [P(f"wie am Telefon besprochen, haben wir Ihren Wagen für die Hauptuntersuchung und den Ölwechsel eingeplant: "
           f"**{de_weekday(when)}, 08:15 Uhr**."),
         P("Bringen Sie bitte die Zulassungsbescheinigung Teil I und, falls vorhanden, den Schlüssel für das "
           "Felgenschloss mit. Die Arbeiten dauern etwa zwei Stunden; Sie können in unserem Kundenraum warten.")],
        [de_weekday(when), "08:15 Uhr"], photo=True, closing="Viele Grüße", signer=("Ihre Autowerkstatt Beispieltweed",),
        notes="A Saturday appointment: it is kept on the Saturday.",
    ))  # fmt: skip

    # Q2 — notary, BW: letter Fri 18.12. with the draft deed, signing Wed 13.01. (+21), 15:00, more than two weeks after
    # the draft went out (§ 17 Abs. 2a BeurkG, named in the letter).
    q2 = "holdout5-appointment-Q2"
    d = drawn(q2, SENDER_DAYS, on(-5))
    when = on(21)
    assert when >= d + timedelta(days=14)
    org = O.company("Notariat Dr. Merle Beispielkaschmir", "Am Siegelplatz 2", "79098", "Musterfreiwirk", monogram="MB",
                    accent=(70, 60, 50), style="minimal", tagline="Notarin", phone="0761 555 20 40",
                    email="sekretariat@notariat-beispielkaschmir.example", account="5520400")  # fmt: skip
    person = Person("Ruben Beispielhanf", "Flachsröste 9", "79100", "Musterfreiwirk")
    slot = f"{de_long_weekday(when)}, 15:00 Uhr"
    cases.append(make(
        q2, "Q", org, person, "Sehr geehrter Herr Beispielhanf,", d, when, "15:00", iso(21),
        "Kaufvertrag über die Eigentumswohnung Wollgasse 4, 2. OG", [("Urkundenentwurf", "UVZ-E 1184/26")],
        [P("anbei erhalten Sie den Entwurf des Kaufvertrags über die Wohnung, die Sie von der Erbengemeinschaft Musterlinnen "
           "erwerben möchten. Den Entwurf schicke ich Ihnen so früh, dass Sie ihn vor der Beurkundung in Ruhe prüfen können "
           "(§ 17 Abs. 2a des Beurkundungsgesetzes)."),
         P(f"Die Beurkundung ist mit allen Beteiligten vereinbart für **{slot}**, in meinen Amtsräumen im ersten Stock."),
         P("Bitte bringen Sie gültige Ausweise sowie Ihre steuerliche Identifikationsnummer mit. Fragen zum Entwurf "
           "beantworte ich Ihnen gern vorab am Telefon.")],
        [slot], signer=("Dr. Merle Beispielkaschmir", "Notarin"),
    ))  # fmt: skip

    # R1 — immigration office, NI: letter Thu 17.12. calls off Tue 05.01. (+13), 09:00, and sets Thu 14.01. (+22), 09:10
    # (f20: the new appointment is the label).
    r1 = "holdout5-appointment-R1"
    d = drawn(r1, OFFICE_DAYS, on(-6))
    old, when = on(13), on(22)
    office = authority("Landkreis Beispielwebstedt", "Kreishausring 4", "27283", "Beispielwebstedt", "NI",
                       ("Land Niedersachsen · Landkreis Beispielwebstedt", "Fachdienst Ausländerangelegenheiten"),
                       phone="04231 555 32-0", email="auslaenderbehoerde@lk-beispielwebstedt.example", blz="29050000",
                       account="3200410", bank="Kreissparkasse Beispielwebstedt", accent=(150, 20, 30),
                       hours=("Termine nur nach Vereinbarung",))  # fmt: skip
    person = Person("Mihail Beispielbast", "Spinnereistraße 13", "27283", "Beispielwebstedt")
    slot = f"{de_weekday(when)}, 09:10 Uhr"
    cases.append(make(
        r1, "R", office, person, "Sehr geehrter Herr Beispielbast,", d, when, "09:10", iso(22),
        "Verlegung Ihres Termins: Verlängerung der Aufenthaltserlaubnis", [("Aktenzeichen", "32.1-AE-26/4471")],
        [P(f"Ihren Termin am {de_weekday(old)} um 09:00 Uhr müssen wir leider absagen, weil die zuständige Sachbearbeiterin "
           "an diesem Tag nicht im Dienst ist. Als Ersatz haben wir Ihnen diesen Termin eingetragen:"),
         Box((slot, "Kreishaus, Kreishausring 4, Zimmer 0.17")),
         P("Ihr Verlängerungsantrag liegt uns vor; Ihre bisherige Aufenthaltserlaubnis gilt bis zu unserer Entscheidung "
           "fort. Bringen Sie zum Termin bitte Ihren Reisepass, ein aktuelles biometrisches Foto, Ihren Arbeitsvertrag "
           "und die Gehaltsabrechnungen der letzten drei Monate mit."),
         P("Passt Ihnen auch dieser Ersatztermin nicht, rufen Sie uns bitte so bald wie möglich an.")],
        [slot], kind="residence_permit", ids=("c01", "f20"), signer=("Im Auftrag", "Lindemann"),
        rule="Appointment set by the authority in place of the one it calls off (f20); appointments are kept as set.",
        notes="The letter calls off an earlier appointment and sets a new one: the label is the new appointment (f20).",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 8 — contract_confirmation (current term end and cancel-by)
# ==================================================================================================


def contract_confirmation() -> list[Case]:
    cases: list[Case] = []

    def make(case_id: str, variant: str, org: Org, person: Person, salutation: str, d: date, subject: str,
             refs: list[tuple[str, str]], blocks: list[Block], contract: dict[str, Any], key: list[str], regime: str,
             *, kind: str = "contract", closing: str = "Mit freundlichen Grüßen", notes: str = "") -> Case:  # fmt: skip
        info, date_line = _layout(variant, org, refs, d, "Bestätigt am")
        letter = Letter(org=org, recipient=person, subject=subject, salutation=salutation, info=info, date_line=date_line,
                        blocks=[*blocks, Sign(closing, (org.name,))], style=STYLES[variant], created=created(d))  # fmt: skip
        return _case(
            case_id, "contract_confirmation", variant, letter,
            truth(kind=kind, sender=org.name, document_date=d, references=refs, amounts=[contract["price"]], items=[],
                  contract=tag_contract(contract, regime)),
            [de(d), *key], notes=notes,
        )  # fmt: skip

    # O1 — DSL tariff change made in a shop, TH, § 56 TKG: the new minimum term of 24 months runs from the change on
    # Sat 19.12. → Mon 18.12. two years on (+726); one month's notice → Sat 18.11. (+696), not moved (c22; moved: Mon 20.11.,
    # +698). The term fits into 24 months from conclusion (c21).
    o1 = "holdout5-contract_confirmation-O1"
    concluded = drawn(o1, SENDER_DAYS, on(-4))
    start = concluded
    org = O.company("Netzwerk Beispielvlies GmbH", "Glasfasergasse 8", "07743", "Musterwollena", monogram="NV",
                    accent=(0, 60, 120), style="band", tagline="DSL · Glasfaser · Festnetz", phone="0800 555 47 43",
                    email="vertrag@netzwerk-beispielvlies.example", hr="AG Musterwollena HRB 4743", account="5547430")  # fmt: skip
    person = Person("Nele Mustersisal", "Färbergasse 6", "07745", "Musterwollena")
    contract = _contract_truth(category="internet", regime="tkg56", party_kind="telecom", concluded=concluded, start=start,
                               initial=24, renewal="indefinite, cancellable any time with 1 month notice", notice=1,
                               notice_unit="months", today=TODAY, price=44.99, interval="monthly",
                               citations="Telecom contract with a consumer: § 56 Abs. 1, 3 TKG (initial term at most 24 "
                                         "months, then one month's notice at any time).")  # fmt: skip
    assert (contract["expected_current_term_end"], contract["expected_cancel_by"]) == (iso(726), iso(696))
    cases.append(make(
        o1, "O", org, person, "Hallo Frau Mustersisal,", concluded, "Bestätigung Ihres Tarifwechsels",
        [("Kundennummer", "NV-3 318 207"), ("Anschluss", "036 41 555 90 27")],
        [P("danke für Ihren Besuch in unserem Shop. Wie besprochen haben wir Ihren Anschluss heute auf den schnelleren "
           "Tarif umgestellt. Mit der Umstellung beginnt eine neue Mindestvertragslaufzeit."),
         Table(rows=(("Tarif", "Vlies DSL 250 mit Telefon-Flatrate"), ("Umgestellt am", de(start)),
                     ("Mindestvertragslaufzeit", "24 Monate ab Umstellung"),
                     ("Kündigungsfrist", "1 Monat zum Ende der Mindestvertragslaufzeit"),
                     ("Danach", "auf unbestimmte Zeit, jederzeit mit 1 Monat Frist kündbar"),
                     ("Monatlicher Preis", "44,99 €")),
               header=("Ihr neuer Tarif", ""), value_width=100, value_align="L"),
         P("Die Vertragszusammenfassung haben Sie im Shop erhalten. Eine Kündigung schicken Sie uns in Textform, "
           "oder Sie nutzen im Kundenportal die Schaltfläche „Vertrag kündigen“.")],
        contract, ["24 Monate ab Umstellung", "44,99 €"], "tkg56", closing="Viele Grüße",
        notes="The last day to cancel falls on a Saturday and stays there (c22).",
    ))  # fmt: skip

    # P1 — dance school course, NW, § 309 Nr. 9 BGB: 6 months from Mon 11.01. → Sat 10.07. (+199); one month's notice →
    # Thu 10.06. (+169).
    p1 = "holdout5-contract_confirmation-P1"
    concluded = drawn(p1, SENDER_DAYS, on(-5))
    start = on(19)
    org = O.company("Tanzschule Musterpikee", "Parkettweg 3", "44137", "Beispielbleichen", monogram="TP",
                    accent=(120, 20, 90), style="logo", tagline="Gesellschaftstanz · Discofox · Hochzeitskurse",
                    phone="0231 555 12 34", email="kurse@tanzschule-musterpikee.example", account="5512340")  # fmt: skip
    person = Person("Oskar Beispielbordüre", "Am Webstuhl 11", "44139", "Beispielbleichen")
    contract = _contract_truth(category="other", regime="bgb309_new", party_kind="company", concluded=concluded,
                               start=start, initial=6, renewal="indefinite, cancellable any time with 1 month notice",
                               notice=1, notice_unit="months", today=TODAY, price=39.00, interval="monthly",
                               citations="Consumer contract concluded under the current § 309 Nr. 9 BGB (n.F.).")  # fmt: skip
    assert (contract["expected_current_term_end"], contract["expected_cancel_by"]) == (iso(199), iso(169))
    cases.append(make(
        p1, "P", org, person, "Lieber Herr Beispielbordüre,", concluded, "Ihre Anmeldung zum Tanzkreis Mittelstufe",
        [("Mitgliedsnummer", "TP-2290")],
        [P(f"wir freuen uns, dass Sie und Ihre Partnerin im neuen Jahr bei uns weitertanzen. Der Tanzkreis Mittelstufe "
           f"trifft sich montags um 20:00 Uhr; Ihr erster Abend ist der {de(start)}."),
         P(f"Ihr Vertrag beginnt am {de(start)} und hat eine Mindestlaufzeit von sechs Monaten. Sie können ihn mit einer "
           "Frist von einem Monat zum Ende der Mindestlaufzeit kündigen; danach läuft er auf unbestimmte Zeit weiter und "
           "ist jederzeit mit einem Monat Frist kündbar. Der Beitrag beträgt 39,00 € im Monat pro Person."),
         P("Die Beiträge buchen wir zum Monatsanfang per Lastschrift ab. Fällt ein Abend aus, bieten wir einen Ersatztermin "
           "an.")],
        contract, ["Mindestlaufzeit von sechs Monaten", "39,00 €"], "bgb309_new", closing="Beschwingte Grüße",
    ))  # fmt: skip

    # Q1 — dog owner's liability insurance, MV, § 11 VVG: one year from Fri 01.01. → Fri 31.12. that year (+373); three
    # months' notice → Thu 30.09. (+281).
    q1 = "holdout5-contract_confirmation-Q1"
    concluded = drawn(q1, SENDER_DAYS, on(-5))
    start = date(FINAL_DAY.year + 1, 1, 1)
    org = O.company("Beispiellitze Versicherungsverein a.G.", "Am Hafenspeicher 2", "19053", "Musterlinnow", monogram="BL",
                    accent=(0, 70, 90), style="minimal", tagline="Tierhalterhaftpflicht · Privathaftpflicht",
                    phone="0385 555 66 10", email="vertrag@beispiellitze-vvag.example", account="5566100")  # fmt: skip
    person = Person("Leonie Musterkrepp", "Kordelweg 8", "19055", "Musterlinnow")
    contract = _contract_truth(category="insurance", regime="vvg11", party_kind="insurer", concluded=concluded,
                               start=start, initial=12,
                               renewal="renews by 1 year unless cancelled 3 months before the end of the insurance year",
                               notice=3, notice_unit="months", today=TODAY, price=74.80, interval="yearly",
                               citations="Insurance contract: § 11 VVG (yearly renewal, notice as written, at most three "
                                         "months).")  # fmt: skip
    assert (contract["expected_current_term_end"], contract["expected_cancel_by"]) == (iso(373), iso(281))
    expiry = date.fromisoformat(contract["expected_current_term_end"])
    cases.append(make(
        q1, "Q", org, person, "Sehr geehrte Frau Musterkrepp,", concluded, "Versicherungsschein Hundehalter-Haftpflicht",
        [("Versicherungsschein-Nr.", "TH-27-008 412")],
        [P("vielen Dank für Ihren Antrag. Wir versichern die gesetzliche Haftpflicht als Halterin Ihrer Hündin Mila zu "
           "folgenden Bedingungen:"),
         Table(rows=(("Versicherungsbeginn", f"{de(start)}, 0:00 Uhr"), ("Ablauf", f"{de(expiry)}, 24:00 Uhr"),
                     ("Deckungssumme", "15 Mio. € pauschal"), ("Selbstbeteiligung", "keine"),
                     ("Jahresbeitrag", "74,80 €")),
               header=("Versicherungsschein", ""), value_width=100, value_align="L"),
         P("Der Vertrag verlängert sich jeweils um ein Jahr, wenn er nicht spätestens drei Monate vor dem Ablauf in "
           "Textform gekündigt wird. Die 74,80 € buchen wir jedes Jahr zum Beginn des Versicherungsjahres von Ihrem Konto ab.")],
        contract, ["spätestens drei Monate vor dem Ablauf", "74,80 €"], "vvg11", kind="insurance",
    ))  # fmt: skip

    # R1 — electricity supply after a change of supplier, NI, § 309 Nr. 9 BGB: 12 months from Mon 01.02. → Mon 31.01. a
    # year on (+404); one month's notice → Fri 31.12. (+373). The meter operator reports the reading at the start of
    # supply, so the letter asks nothing of the customer.
    r1 = "holdout5-contract_confirmation-R1"
    concluded = drawn(r1, SENDER_DAYS, on(-2))
    start = date(FINAL_DAY.year + 1, 2, 1)
    org = O.company("Beispielrips Energie GmbH", "Umspannweg 7", "30159", "Musterspinnstedt", monogram="BR",
                    accent=(20, 100, 50), style="logo", tagline="Ökostrom für Niedersachsen", phone="0511 555 90 90",
                    email="wechsel@beispielrips-energie.example", hr="AG Musterspinnstedt HRB 9090", account="5590900")  # fmt: skip
    person = Person("Timo Musterzwillich", "Bleichenstraße 18", "30161", "Musterspinnstedt")
    contract = _contract_truth(category="energy", regime="bgb309_new", party_kind="company", concluded=concluded,
                               start=start, initial=12, renewal="indefinite, cancellable any time with 1 month notice",
                               notice=1, notice_unit="months", today=TODAY, price=94.00, interval="monthly",
                               citations="Electricity supply to a consumer, concluded under the current § 309 Nr. 9 BGB "
                                         "(n.F.).")  # fmt: skip
    assert (contract["expected_current_term_end"], contract["expected_cancel_by"]) == (iso(404), iso(373))
    old_end = start - timedelta(days=1)
    cases.append(make(
        r1, "R", org, person, "Sehr geehrter Herr Musterzwillich,", concluded, "Willkommen bei Beispielrips Energie",
        [("Kundennummer", "BR-660 1927"), ("Zählernummer", "1 EBZ 0088 7712")],
        [P(f"Ihr bisheriger Liefervertrag endet zum {de(old_end)}; das hat uns Ihr alter Versorger bestätigt. Wir beliefern "
           f"Sie deshalb ab dem {de(start)} mit Ökostrom."),
         Table(rows=(("Tarif", "Rips Natur 12"), ("Lieferbeginn", de(start)), ("Erstlaufzeit", "12 Monate"),
                     ("Kündigungsfrist", "1 Monat zum Ende der Erstlaufzeit"),
                     ("Danach", "unbefristet, monatlich mit 1 Monat Frist kündbar"),
                     ("Preisgarantie", "für die Erstlaufzeit"), ("Monatlicher Abschlag", "94,00 €")),
               header=("Ihr Stromvertrag", ""), value_width=100, value_align="L"),
         P("Den Zählerstand zum Lieferbeginn erfasst Ihr Messstellenbetreiber und meldet ihn uns und Ihrem bisherigen "
           "Versorger; Sie selbst müssen dafür nichts unternehmen. Die Schlussrechnung bis zum Wechsel schickt Ihnen der "
           "bisherige Versorger.")],
        contract, ["1 Monat zum Ende der Erstlaufzeit", "94,00 €"], "bgb309_new",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 9 — price_increase (special-cancellation window; offered items only)
# ==================================================================================================


def _price_case(case_id: str, variant: str, org: Org, person: Person, salutation: str, d: date, effective: date,
                regime: str, old: float, new: float, subject: str, refs: list[tuple[str, str]], blocks: list[Block],
                key: list[str], category: str) -> Case:  # fmt: skip
    cancel_by = effective - timedelta(days=1)
    three = law.add_months(d, 3)
    if regime == "enwg41_5":
        assert (
            law.add_months(d, 1) <= effective
        )  # a household hears of it a month ahead at least (§ 41 Abs. 5 S. 2 EnWG)
        why = (f"Effective {fmt(effective)}. § 41 Abs. 5 S. 4 EnWG: the customer may cancel without notice as of the day "
               f"the change takes effect; to stop the new prices from applying, the cancellation must reach the supplier "
               f"before that day, i.e. by {fmt(cancel_by)}. No § 193 BGB shift.")  # fmt: skip
        moved = law.shift_to_working_day(cancel_by, None, Derivation(), "§ 193 BGB")
        optional = [with_conventions(
            undated_item(kind="deadline", nature="notice", title="Sonderkündigung vor Inkrafttreten der neuen Preise",
                         spec=spec("fixed", anchor="explicit_date", date_=cancel_by, shift=False), derivation=why,
                         expected_due=cancel_by.isoformat()),
            ["c10", "c22"], [moved] if moved != cancel_by else [],
        )]  # fmt: skip
    else:
        assert law.add_months(d, 1) <= effective <= law.add_months(d, 2)  # § 57 Abs. 2 S. 1 TKG
        why = (f"Effective {fmt(effective)}. § 57 Abs. 1 S. 2 TKG: the special cancellation may be declared within three "
               f"months of the day the notice reaches the customer; declared by {fmt(cancel_by)}, it keeps the new price "
               f"from ever applying. Counted from the letter's own date, the three months would end on {three.isoformat()} "
               "at the earliest.")  # fmt: skip
        # § 57 Abs. 1 S. 2 TKG counts from the day the notice reaches the customer; a private company's letter has no
        # deemed delivery and this one names no day of receipt, and the reading day is none (c13): no date follows (c11).
        optional = [undated_item(
            kind="deadline", nature="notice", title="Sonderkündigung wegen der Preisänderung",
            spec=spec("relative", anchor="receipt", amount=3, unit="months", shift=True),
            derivation=f"Effective {fmt(effective)}. § 57 Abs. 1 S. 2 TKG: the special cancellation may be declared within "
            "three months from the day the notice reaches the customer. The letter names no day of receipt, a private "
            "company's letter has no deemed-delivery rule (§ 130 Abs. 1 BGB), and the reading day is not a receipt day. "
            f"Declaring it by {fmt(cancel_by)} only keeps the new price from applying; a later declaration within the three "
            "months still ends the contract, at the earliest when the change takes effect (§ 57 Abs. 1 S. 3 TKG). Had the "
            f"notice arrived on its own date, the window would end on {fmt(three)} at the earliest. No date follows.",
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
    info, date_line = _layout(variant, org, refs, d, "Schreiben vom")
    letter = Letter(org=org, recipient=person, subject=subject, salutation=salutation, info=info, date_line=date_line,
                    blocks=[*blocks, Sign("Mit freundlichen Grüßen", (org.name,))], style=STYLES[variant],
                    created=created(d))  # fmt: skip
    return _case(
        case_id, "price_increase", variant, letter,
        truth(kind="price_increase", sender=org.name, document_date=d, references=refs, amounts=[old, new], items=[],
              optional_items=optional, price_change=change),
        [de(d), de(effective), *key],
    )  # fmt: skip


def price_increase() -> list[Case]:
    cases: list[Case] = []

    # O1 — electricity, BB, § 41 Abs. 5 EnWG: letter Fri 18.12., new prices from Mon 01.02.; cancel before, by Sun 31.01.
    # (c22: it stays on the Sunday; moved, Mon 01.02.).
    o1 = "holdout5-price_increase-O1"
    d = drawn(o1, SENDER_DAYS, on(-5))
    eff = date(FINAL_DAY.year + 1, 2, 1)
    org = O.company("Stromversorgung Musterfilz GmbH", "Kraftwerkstraße 2", "03046", "Beispielspreewitz", monogram="SF",
                    accent=(0, 95, 70), style="band", tagline="Strom für Haushalt und Gewerbe", phone="0355 555 24 24",
                    email="kundenservice@strom-musterfilz.example", hr="AG Beispielspreewitz HRB 2424", account="5524240")  # fmt: skip
    person = Person("Mareen Beispielfilet", "Netzmacherweg 4", "03048", "Beispielspreewitz")
    cases.append(_price_case(
        o1, "O", org, person, "Sehr geehrte Frau Beispielfilet,", d, eff, "enwg41_5", 72.00, 78.00,
        f"Ihre Strompreise ab dem {de(eff)}", [("Kundennummer", "SF-4 019 227"), ("Zählpunkt", "DE0005550041188000")],
        [P("die Netzentgelte, die wir an den Betreiber des Stromnetzes zahlen, steigen zum Jahreswechsel deutlich. Diese "
           "Kosten geben wir weiter, unsere eigene Marge bleibt gleich. Für Ihren Tarif „Musterfilz Haushalt“ bedeutet das:"),
         Table(rows=(("Arbeitspreis", "31,48 ct/kWh → 33,90 ct/kWh"), ("Grundpreis", "11,90 € → 12,90 € im Monat"),
                     ("Monatlicher Abschlag", "72,00 € → 78,00 €")),
               header=("Ihr Tarif", "heute → künftig"), value_width=64),
         P(f"Berechnet werden die neuen Preise vom {de(eff)} an. Sind Sie damit nicht einverstanden, können Sie Ihren Vertrag ohne "
           "Einhaltung einer Frist auf diesen Tag kündigen. Damit das wirkt, brauchen wir Ihre Kündigung in Textform vor "
           "diesem Tag; Kosten berechnen wir dafür nicht.")],
        ["ohne Einhaltung einer Frist auf diesen Tag kündigen"], "energy",
    ))  # fmt: skip

    # P1 — mobile, HH, § 57 Abs. 1 TKG: letter Thu 17.12., new price from Mon 01.02.; three months from receipt (from the
    # letter's date: Wed 17.03.).
    p1 = "holdout5-price_increase-P1"
    d = drawn(p1, SENDER_DAYS, on(-6))
    eff = date(FINAL_DAY.year + 1, 2, 1)
    org = O.company("Mobilfunk Musterseide GmbH", "Funkturmkai 6", "20457", "Hamburg", monogram="MS",
                    accent=(160, 0, 70), style="logo", tagline="Mobilfunk · Datentarife · Prepaid", phone="0800 555 73 73",
                    email="service@mobilfunk-musterseide.example", account="5573730")  # fmt: skip
    person = Person("Florian Beispieldamast", "Elbhangweg 14", "22587", "Hamburg")
    cases.append(_price_case(
        p1, "P", org, person, "Hallo Herr Beispieldamast,", d, eff, "tkg57", 19.99, 21.99,
        "Wichtige Information zu Ihrem Tarif „Seide Allnet 25“", [("Kundennummer", "MS-82 004 117"), ("Rufnummer", "0176 555 20 13")],
        [P(f"ab dem {de(eff)} kostet Ihr Tarif **21,99 €** im Monat statt bisher 19,99 €. Dafür erhöhen wir Ihr "
           "Datenvolumen ohne Aufpreis von 25 auf 30 GB; alles andere bleibt, wie es ist."),
         H("Ihr Sonderkündigungsrecht", size=9.8),
         P("Weil die Änderung nicht nur zu Ihrem Vorteil ist, können Sie Ihren Vertrag ohne Kündigungsfrist und ohne "
           "Kosten beenden. Dieses Recht haben Sie drei Monate lang, gerechnet ab dem Tag, an dem Sie diese Nachricht "
           "erhalten. Vor dem Start des neuen Preises endet Ihr Vertrag dadurch allerdings nicht.")],
        ["Dieses Recht haben Sie drei Monate lang"], "mobile",
    ))  # fmt: skip

    # Q1 — gas, ST, § 41 Abs. 5 EnWG: letter Thu 17.12., new prices from Mon 01.03.; cancel before, by Sun 28.02. (c22:
    # it stays on the Sunday; moved, Mon 01.03.).
    q1 = "holdout5-price_increase-Q1"
    d = drawn(q1, SENDER_DAYS, on(-6))
    eff = date(FINAL_DAY.year + 1, 3, 1)
    org = O.company("Gasversorgung Beispieltüll AG", "Rohrnetzstraße 3", "06108", "Musterspinnhalle", monogram="GT",
                    accent=(0, 65, 115), style="minimal", tagline="Erdgas · Wärme · Service", phone="0345 555 82 82",
                    email="preise@gas-beispieltuell.example", hr="AG Musterspinnhalle HRB 8282", account="5582820")  # fmt: skip
    person = Person("Annegret Musterbaumwolle", "Färberhof 21", "06110", "Musterspinnhalle")
    cases.append(_price_case(
        q1, "Q", org, person, "Sehr geehrte Frau Musterbaumwolle,", d, eff, "enwg41_5", 118.00, 131.00,
        "Anpassung der Gaspreise in Ihrem Vertrag", [("Vertragsnummer", "GT-77 140 2209")],
        [P(f"wir passen zum {de(eff)} die Preise Ihres Tarifs „Tüll Wärme“ an. Grund sind vor allem höhere Kosten für den "
           "Einkauf von Erdgas und für die CO₂-Abgabe. Der Arbeitspreis steigt von 11,24 ct/kWh auf 12,61 ct/kWh, der "
           "Grundpreis bleibt unverändert."),
         P("Statt 118,00 € buchen wir von da an 131,00 € als monatlichen Abschlag ab."),
         P(f"Wenn Sie den neuen Preisen nicht zustimmen möchten, steht Ihnen ein Sonderkündigungsrecht zu: Sie können "
           f"fristlos zum {de(eff)} kündigen. Damit die Kündigung wirkt, muss sie vor diesem Datum bei uns eingehen.")],
        ["Sonderkündigungsrecht", f"fristlos zum {de(eff)} kündigen"], "gas",
    ))  # fmt: skip

    # R1 — cable TV and internet, SH, § 57 Abs. 1 TKG: letter Sat 19.12., new price from Mon 15.02.; three months from
    # receipt (from the letter's date: Fri 19.03.).
    r1 = "holdout5-price_increase-R1"
    d = drawn(r1, SENDER_DAYS, on(-4))
    eff = date(FINAL_DAY.year + 1, 2, 15)
    org = O.company("Kabelnetz Musternaht GmbH", "Verteilerweg 1", "24103", "Musterfördekiel", monogram="KN",
                    accent=(10, 80, 120), style="band", tagline="Kabel-TV · Internet · Telefon", phone="0800 555 31 13",
                    email="kundenservice@kabelnetz-musternaht.example", hr="AG Musterfördekiel HRB 3113",
                    account="5531130")  # fmt: skip
    person = Person("Hagen Beispielborte", "Hafenstraße 40", "24105", "Musterfördekiel")
    cases.append(_price_case(
        r1, "R", org, person, "Sehr geehrter Herr Beispielborte,", d, eff, "tkg57", 42.90, 45.90,
        "Neuer Preis für Ihr Paket „Kabel Komfort“", [("Kundennummer", "KN-551 2093")],
        [P(f"vom {de(eff)} an berechnen wir für Ihr Paket aus Kabelfernsehen und Internet 250 Mbit/s monatlich 45,90 € "
           "(bisher 42,90 €). Wir investieren weiter in den Ausbau unseres Netzes und müssen die gestiegenen Kosten für "
           "Strom und Technik teilweise weitergeben."),
         P("Einverstanden sein müssen Sie mit dem neuen Preis nicht. Innerhalb von drei Monaten nach Zugang dieses Schreibens dürfen "
           "Sie den Vertrag ohne Einhaltung einer Kündigungsfrist und kostenfrei kündigen; beendet ist er aber nicht vor "
           "dem Tag, ab dem wir den höheren Preis berechnen.")],
        ["Innerhalb von drei Monaten nach Zugang dieses Schreibens"], "internet",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 10 — english_letter
# ==================================================================================================


def english_letter() -> list[Case]:
    cases: list[Case] = []

    def make(case_id: str, variant: str, org: Org, person: Person, info: list[tuple[str, str]], subject: str,
             blocks: list[Block], d: date, salutation: str, closing: str, signer: tuple[str, ...], kind: str,
             item: dict[str, Any], refs: list[tuple[str, str]], key: list[str], *, amounts: list[float] | None = None,
             photo: bool = False, notes: str = "") -> Case:  # fmt: skip
        letter = Letter(org=org, recipient=person, info=info, subject=subject, salutation=salutation,
                        blocks=[*blocks, Sign(closing, signer)], style=EN_STYLES[variant], created=created(d), lang="en")  # fmt: skip
        return _case(
            case_id, "english_letter", variant, letter,
            truth(kind=kind, sender=org.name, document_date=d, references=refs, amounts=amounts or [],
                  items=[tag_plain(item, *PRIVATE_IDS)], lang="en"),
            key, photo=photo, notes=notes,
        )  # fmt: skip

    def by(due: date, title: str, hand: str) -> dict[str, Any]:
        return _fixed(
            due, title, hand, kind="deadline", nature="declaration", rule="Fixed date stated in the letter."
        )

    # O1 (photo) — serviced apartments, BE, British date: an answer either way by Thu 7 January (+15), the signed
    # extension form with it from a guest who stays on.
    o1 = "holdout5-english_letter-O1"
    d = drawn(o1, SENDER_DAYS, on(-6))
    due = on(15)
    stay_end = on(39)
    org = no_bank(O.company("Beispieltrikot Serviced Residences GmbH", "Am Weberkanal 5", "10179", "Berlin", monogram="BT",
                            accent=(40, 40, 80), style="logo", tagline="Furnished apartments · Monthly stays",
                            phone="+49 30 555 4411", email="residents@beispieltrikot-residences.example", account="5544110"))  # fmt: skip
    person = Person(
        "Aoife Linsey", "Am Weberkanal 5", "10179", "Berlin", extra="Apartment 4.12", country="Germany"
    )
    refs = [("Booking ref.", "BTR-26-0412")]
    cases.append(make(
        o1, "O", org, person, [("Date", en_uk(d)), *refs], "Would you like to extend your stay?",
        [P(f"Your current booking for apartment 4.12 ends on {en_uk(stay_end)}. We would be glad to have you stay longer and "
           "can offer an extension of three or six months at your present monthly rate."),
         P(f"Whatever you decide, please let Guest Relations have your answer **by {en_uk(due)}**. If you want to stay on, "
           "sign the enclosed extension form and hand it in at the front desk; if you are leaving, a short email is "
           "enough. After that day we will open the apartment for new bookings from February.")],
        d, "Dear Ms Linsey,", "Kind regards,", ("Guest Relations",), "rent_lease",
        by(due, "Tell Guest Relations whether you will extend", iso(15)), refs, [en_uk(d), en_uk(due)], photo=True,
        notes="The letter asks for an answer either way by a fixed day, the signed form only from a guest who stays on.",
    ))  # fmt: skip

    # O2 — dog daycare invoice, HH: 14 days. Fri 18.12. + 14 = Fri 01.01. (New Year's Day) → Mon 04.01. (+12).
    o2 = "holdout5-english_letter-O2"
    d = drawn(o2, SENDER_DAYS, on(-5))
    org = O.company("Musterwalk Doggy Daycare UG", "Hundewiese 3", "22765", "Hamburg", monogram="MW", accent=(120, 60, 0),
                    style="band", tagline="Daycare · Dog walking · Puppy classes", phone="+49 40 555 3207",
                    email="hello@musterwalk-daycare.example", account="5532070")  # fmt: skip
    person = Person("Desmond Calicott", "Fischerstieg 12", "22767", "Hamburg", country="Germany")
    table, total = _en_table([("Daycare package, 10 days in December", 240.00), ("Two extra walks, 60 minutes", 36.00)],
                             ("Item", "EUR"))  # fmt: skip
    refs = [("Invoice no.", "MW-2612-118"), ("Dog", "Pepper")]
    cases.append(make(
        o2, "O", org, person, [*refs, ("Invoice date", en_uk(d))], "Your December invoice",
        [P("Pepper had a lovely month with us. Here is your invoice for December:"), table,
         P("Payment is due within 14 days of the invoice date. You can pay by bank transfer or by card at drop-off."),
         P("Our daycare is closed between Christmas and New Year; we look forward to seeing Pepper again in January.")],
        d, "Hi Desmond,", "Woofs and best wishes,", ("The Musterwalk team",), "invoice",
        _pay_item(d, 14, "days", total, "Pay invoice MW-2612-118", iso(12)), [("Invoice no.", "MW-2612-118")],
        [en_uk(d), "within 14 days of the invoice date"], amounts=[total],
        notes="Fourteen days end on New Year's Day; § 193 BGB moves the payment day over the weekend to Monday.",
    ))  # fmt: skip

    # P1 — US broker, American date: a new tax form by Fri January 15 (+23).
    p1 = "holdout5-english_letter-P1"
    d = drawn(p1, SENDER_DAYS, on(-2))
    due = on(23)
    expiry = date(FINAL_DAY.year, 12, 31)
    org = abroad(O.company("Example Loom Securities LLC", "250 Example Avenue, Suite 900", "", "New York", monogram="EL",
                           accent=(20, 45, 90), style="minimal", tagline="International Client Services",
                           phone="+1 212 555 0187", email="intl-clients@exampleloom.example", account="5501870"),
                 "New York, NY 10017")  # fmt: skip
    person = Person("Priyanka Selvedge", "Garnmarkt 4", "69117", "Beispielneckarau", country="GERMANY")
    refs = [("Account", "ELS-7730-2291")]
    cases.append(make(
        p1, "P", org, person, [("Date", en_us(d)), *refs], "Action required: renew your Form W-8BEN",
        [P(f"The Form W-8BEN that certifies your foreign status for U.S. tax purposes expires on {en_us(expiry)}. Without a "
           "valid form on file, we are required to withhold U.S. tax from dividends and may restrict trading in your "
           "account."),
         P(f"Please complete, sign and upload a new Form W-8BEN through the client portal **by {en_us(due)}**. A paper "
           "form mailed to the address above is also accepted if it arrives by that date.")],
        d, "Dear Ms. Selvedge:", "Sincerely,", ("International Client Services",), "bank_letter",
        by(due, "Submit a new Form W-8BEN", iso(23)), refs, [en_us(d), en_us(due)],
    ))  # fmt: skip

    # P2 (photo) — private business school, NW, British date: sign and return the study agreement by Mon 11 January (+19).
    p2 = "holdout5-english_letter-P2"
    d = drawn(p2, SENDER_DAYS, on(-2))
    due = on(19)
    org = no_bank(O.company("Beispielwolle School of Management gGmbH", "Campus am Tuchmarkt 1", "40213", "Musterspinnrath",
                            monogram="BW", accent=(90, 20, 40), style="band", tagline="Admissions Office",
                            phone="+49 211 555 7070", email="admissions@beispielwolle-school.example", account="5570700"))  # fmt: skip
    person = Person("Mateo Fustian-Ruiz", "Rheinufer-Weg 30", "40221", "Musterspinnrath", country="Germany")
    refs = [("Applicant no.", "BWS-27-0158")]
    cases.append(make(
        p2, "P", org, person, [*refs, ("Date", en_uk(d))], f"Your offer: Full-time MBA, intake {FINAL_DAY.year + 1}",
        [P("Congratulations! The admissions committee is pleased to offer you a place on our full-time MBA programme, "
           "which starts in April."),
         P(f"To accept, please sign the enclosed study agreement and return it to us **no later than {en_uk(due)}**. "
           "If we have not received it by then, we will offer your place to a candidate on the waiting list."),
         P("The invoice for the first tuition instalment will follow once your agreement has arrived.")],
        d, "Dear Mr Fustian-Ruiz,", "With best wishes,", ("Admissions Office",), "university",
        by(due, "Return the signed study agreement", iso(19)), refs, [en_uk(d), en_uk(due)], photo=True,
    ))  # fmt: skip

    # Q1 — employer's onboarding letter, BY: within 10 days of the letter, Mon 21.12. + 10 = Thu 31.12. (+8), a working
    # day (f02).
    q1 = "holdout5-english_letter-Q1"
    d = drawn(q1, SENDER_DAYS, on(-2))
    first_day = on(12)
    org = no_bank(O.company("Musterspindel Robotics GmbH", "Fertigungsstraße 30", "90402", "Beispielnürnwirk",
                            monogram="MR", accent=(30, 30, 30), style="minimal", tagline="People Team",
                            phone="+49 911 555 6060", email="people@musterspindel-robotics.example", account="5560600"))  # fmt: skip
    person = Person("Ingrid Worstedale", "Lorenzer Gasse 7", "90403", "Beispielnürnwirk", country="Germany")
    refs = [("Employee ID", "MR-1471")]
    item = _pay_item(d, 10, "days", 0.0, "Upload the payroll documents", iso(8), nature="declaration", kind="deadline",
                     rule="Documents due within 10 days of the letter's date: the letter's day is not counted (§ 187 Abs. 1 "
                          "BGB), the period ends with its last day (§ 188 Abs. 1 BGB); § 193 BGB would move an end off a "
                          "Saturday, Sunday or holiday.")  # fmt: skip
    cases.append(make(
        q1, "Q", org, person, [("Date", en_uk(d)), *refs], "Welcome aboard: documents for payroll",
        [P(f"We are delighted that you will join our controls team on {en_uk(first_day)}. To pay your first salary on "
           "time, payroll needs a few details from you."),
         P("Please upload your tax identification number, your social insurance number, a confirmation from your health "
           "insurer and your bank details to the onboarding portal **within 10 days of the date of this letter**."),
         P("If any document is still missing at that point, let us know; we will then agree a later date with you.")],
        d, "Dear Ingrid,", "Best regards,", ("People Team",), "employment", item, refs,
        [en_uk(d), "within 10 days of the date of this letter"],
        notes=f"Ten days end on {iso(8)}, a working day (f02).",
    ))  # fmt: skip

    # Q2 — airline customer relations, HE, British date with the weekday: boarding passes by Tue 12 January (+20).
    q2 = "holdout5-english_letter-Q2"
    d = drawn(q2, SENDER_DAYS, on(-6))
    due = on(20)
    flight_day = on(-30)
    org = no_bank(O.company("Beispieljacquard Airlines AG", "Terminalring 7", "60549", "Musterfurt-Flughafen",
                            monogram="BJ", accent=(0, 50, 100), style="logo", tagline="Customer Relations",
                            phone="+49 69 555 1200", email="claims@beispieljacquard-air.example", account="5512000"))  # fmt: skip
    person = Person(
        "Kofi Cambrick", "Bornheimer Muster-Landstraße 88", "60385", "Musterfurt", country="Germany"
    )
    refs = [("Claim ref.", "BJ-CR-26-90417")]
    due_text = f"{WEEKDAYS_LONG_EN[due.weekday()]}, {en_uk(due)}"
    cases.append(make(
        q2, "Q", org, person, [*refs, ("Date", en_uk(d))], "Your delay claim for flight BJ 2290",
        [P(f"Thank you for your claim concerning flight BJ 2290 on {en_uk(flight_day)}, which reached its destination "
           "later than scheduled. We are sorry for the inconvenience."),
         P(f"To assess your claim, we need copies of the boarding passes and the booking confirmation for every passenger "
           f"named in it. Please send them to us by **{due_text}**, quoting the claim reference."),
         P("If the documents do not reach us by then, we will close the claim; you can reopen it later by sending them.")],
        d, "Dear Mr Cambrick,", "Yours sincerely,", ("Customer Relations",), "other",
        by(due, "Send the boarding passes and booking confirmation", iso(20)), refs, [en_uk(d), due_text],
    ))  # fmt: skip

    # R1 — car rental damage invoice, NI: 21 days. Fri 18.12. + 21 = Fri 08.01. (+16).
    r1 = "holdout5-english_letter-R1"
    d = drawn(r1, SENDER_DAYS, on(-5))
    return_day = on(-19)
    org = O.company("Mustermohair Car Rental GmbH", "Mietwagenweg 4", "30855", "Beispielhagenbüttel", monogram="MC",
                    accent=(170, 60, 0), style="band", tagline="Car & van rental · Airport stations",
                    phone="+49 511 555 4646", email="damage@mustermohair-rental.example", account="5546460")  # fmt: skip
    person = Person("Elena Moquette", "Lindenhofstraße 2", "30851", "Beispielhagenbüttel", country="Germany")
    table, total = _en_table([("Repair of rear bumper (scratch and dent), as assessed", 398.00),
                              ("Damage assessment fee", 49.00)], ("Item", "EUR"))  # fmt: skip
    refs = [("Invoice no.", "MCR-D-26-0733"), ("Rental agreement", "RA-118 4402")]
    cases.append(make(
        r1, "R", org, person, [*refs, ("Invoice date", en_uk(d))], "Damage invoice for your rental",
        [P(f"When you returned the compact car on {en_uk(return_day)}, our staff noted damage to the rear bumper that was "
           "not listed at pick-up. Photos of the damage are enclosed. Your rental includes a damage waiver with an excess "
           "of EUR 750 per incident; the costs below stay under that limit."),
         table,
         P("We ask you to settle this invoice within 21 days from the invoice date by bank transfer.")],
        d, "Dear Ms Moquette,", "Kind regards,", ("Damage Department",), "invoice",
        _pay_item(d, 21, "days", total, "Pay damage invoice MCR-D-26-0733", iso(16)), [("Invoice no.", "MCR-D-26-0733"),
                                                                                         ("Rental agreement", "RA-118 4402")],
        [en_uk(d), "within 21 days from the invoice date"], amounts=[total],
    ))  # fmt: skip

    # R2 — US travel health insurer, American numeric date with a day over 12: the itemised bill by 01/19 (+27).
    r2 = "holdout5-english_letter-R2"
    d = drawn(r2, SENDER_DAYS, on(-2))
    due = on(27)
    assert due.day > 12  # month first is the only reading of the numeric date
    treated = on(-25)
    org = abroad(O.company("Example Patchwork Health Plans Inc.", "1800 Example Parkway", "", "Hartford", monogram="PH",
                           accent=(0, 90, 80), style="logo", tagline="Travel Medical Claims", phone="+1 860 555 0142",
                           email="claims@patchworkhealth.example", account="5501420"),
                 "Hartford, CT 06103")  # fmt: skip
    person = Person("Liam Gingham", "Moselblick 6", "54290", "Musterlahnweiler", country="GERMANY")
    refs = [("Claim no.", "PHP-26-55810"), ("Member ID", "TM-0098 4417")]
    cases.append(make(
        r2, "R", org, person, [("Date", en_us(d)), *refs], "Additional information needed for your claim",
        [P(f"We have received your claim for the treatment you had in Boston on {us_numeric(treated)}. Before we can "
           "reimburse you, we need the itemized bill from the clinic, showing each service with its date and charge. The "
           "card receipt you sent is not enough."),
         P(f"Please send the itemized bill by **{us_numeric(due)}**. If it has not reached us by then, we will close the "
           "claim; you can reopen it within twelve months of the date of service.")],
        d, "Dear Mr. Gingham:", "Sincerely,", ("Claims Department",), "insurance",
        by(due, "Send the itemized bill for the claim", iso(27)), refs, [en_us(d), us_numeric(due)],
        notes="The numeric date is month first, as the sender writes; with a day over 12 it has no other reading.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# Family 11 — relative_business_days (Arbeitstage Mon–Fri, Werktage Mon–Sat, holidays left out)
# ==================================================================================================


def business_days() -> list[Case]:
    cases: list[Case] = []

    def make(case_id: str, variant: str, org: Org, person: Person, salutation: str, d: date, item: dict[str, Any],
             subject: str, refs: list[tuple[str, str]], blocks: list[Block], phrase: str, kind: str, *,
             photo: bool = False, closing: str = "Mit freundlichen Grüßen", signer: tuple[str, ...] = (),
             notes: str = "") -> Case:  # fmt: skip
        info, date_line = _layout(variant, org, refs, d, "Briefdatum")
        letter = Letter(org=org, recipient=person, subject=subject, salutation=salutation, info=info, date_line=date_line,
                        blocks=[*blocks, Sign(closing, signer or (org.name,))], style=STYLES[variant], created=created(d))  # fmt: skip
        return _case(
            case_id, "relative_business_days", variant, letter,
            truth(kind=kind, sender=org.name, document_date=d, references=refs, amounts=[], items=[item]),
            [de(d), phrase], photo=photo, notes=notes,
        )  # fmt: skip

    def counted(event: date, amount: int, unit: str, title: str, hand: str) -> dict[str, Any]:
        label = ("Werktage: Monday to Saturday without public holidays, as the letter defines them" if unit == "werktage"
                 else "Arbeitstage: Monday to Friday without public holidays, as the letter defines them")  # fmt: skip
        item = check(
            event_period_item(event=event, amount=amount, unit=unit, region=None, kind="deadline", nature="declaration",
                              title=title, anchor="document_date",
                              rule=f"Period of {amount} {label}, counted from the day after the letter date (§ 187 Abs. 1 "
                                   "BGB); 24 and 31 December count (f40).",
                              shift_citation="§ 193 BGB", forbid_saturday_end=unit == "werktage", require_no_shift=True),
            hand,
        )  # fmt: skip
        return tag_count(item, event, amount, unit)

    # O1 (photo) — household insurer after a burglary, NW: 9 Arbeitstage from Thu 17.12.: Fr 18.(1) Mo 21.(2) Di 22.(3)
    # Mi 23.(4) Do 24.(5) [Fr 25., Sa 26. holidays] Mo 28.(6) Di 29.(7) Mi 30.(8) Do 31.(9) → Thu 31.12. (+8) (f02).
    # Leaving out 24. and 31.: Tue 05.01. (+13).
    o1 = "holdout5-relative_business_days-O1"
    d = drawn(o1, SENDER_DAYS, on(-6))
    org = O.company("Beispielfrottee Versicherung AG", "Schadenallee 1", "50667", "Musterkölnwirk", monogram="BF",
                    accent=(0, 75, 110), style="logo", tagline="Hausrat · Glas · Fahrrad", phone="0221 555 14 14",
                    email="schaden@beispielfrottee.example", hr="AG Musterkölnwirk HRB 14 140", account="5514140")  # fmt: skip
    person = Person("Wilma Musterhäkel", "Wollkämmerweg 3", "50670", "Musterkölnwirk")
    phrase = "binnen 9 Arbeitstagen nach dem Datum dieses Schreibens"
    cases.append(make(
        o1, "O", org, person, "Sehr geehrte Frau Musterhäkel,", d,
        counted(d, 9, "business_days", "Stehlgutliste und Kaufbelege einreichen", iso(8)),
        "Einbruchdiebstahl in Ihrer Wohnung", [("Schadennummer", "HR-26-1209-4471")],
        [P(f"Sie haben uns den Einbruch in Ihre Wohnung vom {de(on(-10))} gemeldet. Es tut uns leid, dass Sie das erleben "
           "mussten. Damit wir Ihren Schaden zügig regulieren können, brauchen wir noch Unterlagen."),
         P(f"Senden Sie uns bitte **{phrase}** die Stehlgutliste, die Sie auch der Polizei gegeben haben, und für die "
           "teureren Gegenstände Kaufbelege oder Fotos. Wir zählen dabei die Tage von Montag bis Freitag; "
           "gesetzliche Feiertage überspringen wir."),
         P("Die Aktennummer der Polizei haben wir bereits; um die Anzeige müssen Sie sich nicht mehr kümmern.")],
        phrase, "insurance", photo=True,
        notes=f"The count runs over Christmas and takes in both days f40 is about; it ends on {iso(8)} (f02).",
    ))  # fmt: skip

    # O2 — allotment club, SN: 9 Werktage from Fri 18.12.: Sa 19.(1) Mo 21.(2) Di 22.(3) Mi 23.(4) Do 24.(5) [Fr 25.,
    # Sa 26. holidays] Mo 28.(6) Di 29.(7) Mi 30.(8) Do 31.(9) → Thu 31.12. (+8) (f02). Leaving out 24. and 31.: Sa 02.01.
    # and Mo 04.01. → Mon 04.01. (+12).
    o2 = "holdout5-relative_business_days-O2"
    d = drawn(o2, SENDER_DAYS, on(-5))
    org = O.company("Kleingärtnerverein Musternadelöhr e.V.", "Parzellenweg 1", "01097", "Beispielelbgarn", monogram="KN",
                    accent=(40, 95, 40), style="minimal", tagline="Gartenanlage „Am Bleichanger“", phone="0351 555 09 47",
                    email="vorstand@kgv-musternadeloehr.example", account="5509470")  # fmt: skip
    person = Person("Gerd Beispielfingerhut", "Holunderweg 22", "01099", "Beispielelbgarn")
    phrase = "innerhalb von 9 Werktagen nach dem Briefdatum"
    cases.append(make(
        o2, "O", org, person, "Lieber Herr Beispielfingerhut,", d,
        counted(d, 9, "werktage", "Unterschriebenen Unterpachtvertrag zurückgeben", iso(8)),
        "Ihre Bewerbung um einen Kleingarten", [("Warteliste", "WL-063"), ("Parzelle", "47")],
        [P("gute Nachrichten: Die Parzelle 47 am Hauptweg wird im Frühjahr frei, und Sie stehen auf unserer Warteliste ganz "
           "oben. Der Vorstand möchte Ihnen den Garten deshalb verpachten."),
         P(f"Den Unterpachtvertrag in zwei Exemplaren legen wir bei. Bitte geben Sie ein unterschriebenes Exemplar "
           f"**{phrase}** beim Vorstand ab oder werfen Sie es in den Briefkasten am Vereinsheim. Werktage sind für "
           "uns alle Tage von Montag bis einschließlich Samstag, Sonntage und Feiertage ausgenommen."),
         P("Kommt der Vertrag nicht rechtzeitig zurück, fragen wir den Nächsten auf der Liste.")],
        phrase, "other", closing="Mit freundlichen Gartengrüßen", signer=("Der Vorstand",),
        notes=f"The count takes in a Saturday and both days f40 is about; it ends on {iso(8)} (f02).",
    ))  # fmt: skip

    # P1 — bank, BW, Bankarbeitstage that the letter defines without 24 and 31 December (f19): 7 from Fri 18.12.:
    # Mo 21.(1) Di 22.(2) Mi 23.(3) [Do 24. left out; Fr 25., Sa 26. holidays] Mo 28.(4) Di 29.(5) Mi 30.(6) [Do 31. left
    # out; Fr 01. holiday] Mo 04.(7) → Mon 04.01. (+12).
    p1 = "holdout5-relative_business_days-P1"
    d = drawn(p1, SENDER_DAYS, on(-5))
    left_out = (date(FINAL_DAY.year, 12, 24), date(FINAL_DAY.year, 12, 31))
    org = O.company("Beispielgarn Bank AG", "Kreditweg 2", "70173", "Musterstuttwirk", monogram="BG", accent=(0, 55, 105),
                    style="band", tagline="Baufinanzierung", phone="0711 555 37 37", email="baufinanzierung@beispielgarn-bank.example",
                    hr="AG Musterstuttwirk HRB 3737", account="5537370")  # fmt: skip
    person = Person("Svea Musterkokos", "Garbenweg 9", "70178", "Musterstuttwirk")
    phrase = "binnen 7 Bankarbeitstagen nach dem Datum dieses Schreibens"
    cases.append(make(
        p1, "P", org, person, "Sehr geehrte Frau Musterkokos,", d,
        _own_count_item(d, 7, "business_days", "Unterlagen für die Darlehensauszahlung einreichen", iso(12),
                        left_out=left_out, words="Bankarbeitstage without 24 and 31 December"),
        "Ihr Baudarlehen: Unterlagen für die erste Auszahlung", [("Darlehensnummer", "BG 4401 7730 02")],
        [P("für die erste Auszahlung aus Ihrem Baudarlehen fehlen uns noch der aktuelle Grundbuchauszug und die Rechnung "
           "des Bauträgers über den ersten Bauabschnitt."),
         P(f"Bitte reichen Sie beides **{phrase}** ein, gern über das Upload-Portal. Als Bankarbeitstag rechnen wir jeden Tag "
           "von Montag bis Freitag; nicht mit gezählt werden gesetzliche Feiertage sowie der 24. und der 31. Dezember, an denen unsere "
           "Bank geschlossen ist."),
         P("Liegen die Unterlagen später vor, verschiebt sich die Auszahlung auf den folgenden Monat.")],
        phrase, "bank_letter",
        notes="The letter itself leaves 24 and 31 December out of its count of Bankarbeitstage (f19).",
    ))  # fmt: skip

    # P2 — weaving mill, employer, SN: 10 Arbeitstage from Fri 18.12.: Mo 21.(1) Di 22.(2) Mi 23.(3) Do 24.(4) [Fr 25.
    # holiday] Mo 28.(5) Di 29.(6) Mi 30.(7) Do 31.(8) [Fr 01. holiday] Mo 04.(9) Di 05.(10) → Tue 05.01. (+13). Leaving out
    # 24. and 31.: Thu 07.01. (+15) where 6 January is a working day, Fri 08.01. (+16) in BW, BY and ST.
    p2 = "holdout5-relative_business_days-P2"
    d = drawn(p2, SENDER_DAYS, on(-5))
    org = O.company("Weberei Beispielschuss GmbH", "Spinnereiplatz 1", "09111", "Musterchemwirk", monogram="WS",
                    accent=(85, 45, 25), style="logo", tagline="Technische Textilien · Personalabteilung",
                    phone="0371 555 08 15", email="personal@weberei-beispielschuss.example", hr="AG Musterchemwirk HRB 815",
                    account="5508150")  # fmt: skip
    person = Person("Rolf Musterkette", "Am Websaal 5", "09113", "Musterchemwirk")
    phrase = "innerhalb von zehn Arbeitstagen ab dem Briefdatum"
    cases.append(make(
        p2, "P", org, person, "Sehr geehrter Herr Musterkette,", d,
        counted(d, 10, "business_days", "Schichtwunsch für das erste Quartal mitteilen", iso(13)),
        "Neue Schichtplanung ab dem ersten Quartal", [("Personalnummer", "WS-0388")],
        [P("ab dem ersten Quartal fahren wir die Webmaschinen in Halle 2 in zwei statt in drei Schichten. Wer bisher in der "
           "Nachtschicht gearbeitet hat, wechselt in die Früh- oder die Spätschicht."),
         P(f"Bitte teilen Sie uns **{phrase}** mit, welche Schicht Sie bevorzugen. Gezählt wird jeder Wochentag "
           "von Montag bis Freitag, auf den kein gesetzlicher Feiertag fällt."),
         P("Wir versuchen, alle Wünsche zu erfüllen. Haben Sie bis dahin nicht geantwortet, teilen wir Sie nach dem "
           "Bedarf der Abteilung ein.")],
        phrase, "employment", signer=("Personalabteilung",),
        notes="The count takes in both days f40 is about; without them it would reach Heilige Drei Könige, a holiday in BW, "
              "BY and ST.",
    ))  # fmt: skip

    # Q1 (photo) — car dealer, BY: 9 Werktage from Mon 21.12.: Di 22.(1) Mi 23.(2) Do 24.(3) [Fr 25., Sa 26. holidays]
    # Mo 28.(4) Di 29.(5) Mi 30.(6) Do 31.(7) [Fr 01. holiday] Sa 02.(8) Mo 04.(9) → Mon 04.01. (+12). Leaving out 24. and
    # 31.: Wed 06.01. (+14) where 6 January is a working day, Thu 07.01. (+15) in BW, BY and ST.
    q1 = "holdout5-relative_business_days-Q1"
    d = drawn(q1, SENDER_DAYS, on(-2))
    org = O.company("Autohaus Beispielstrick GmbH", "Gewerbegebiet Nord 5", "97076", "Musterwürzwirk", monogram="AS",
                    accent=(140, 20, 20), style="logo", tagline="Neuwagen · Gebrauchtwagen · Service", phone="0931 555 52 52",
                    email="verkauf@autohaus-beispielstrick.example", hr="AG Musterwürzwirk HRB 5252", account="5552520")  # fmt: skip
    person = Person("Katja Mustermaschen", "Rosengasse 13", "97070", "Musterwürzwirk")
    phrase = "binnen 9 Werktagen ab dem Datum dieses Schreibens"
    cases.append(make(
        q1, "Q", org, person, "Sehr geehrte Frau Mustermaschen,", d,
        counted(d, 9, "werktage", "Neuwagen abholen", iso(12)),
        "Ihr neuer Kombi ist da", [("Kaufvertrag", "AS-26-7710"), ("Fahrzeug", "FIN …4471")],
        [P("Ihr bestellter Kombi ist bei uns eingetroffen und bereits auf Sie zugelassen. Die Kennzeichen sind montiert, "
           "der Tank ist voll."),
         P(f"Bitte holen Sie den Wagen **{phrase}** bei uns ab; Werktage sind Montag bis Samstag mit Ausnahme der "
           "Feiertage. Vereinbaren Sie dafür kurz einen Termin, damit wir Ihnen alles in Ruhe erklären können."),
         P("Danach stellen wir für die Unterbringung nach Ihrem Kaufvertrag ein Standgeld in Rechnung.")],
        phrase, "other", photo=True, closing="Viele Grüße", signer=("Ihr Verkaufsteam",),
        notes="The count takes in both days f40 is about and the Saturday after New Year.",
    ))  # fmt: skip

    # R1 — day nursery, HE, Arbeitstage that the letter defines without its Christmas closure, Thu 24.12. to Fri 01.01.
    # (f19): 5 from Fri 18.12.: Mo 21.(1) Di 22.(2) Mi 23.(3) [24.12. to 01.01. closed] Mo 04.(4) Di 05.(5) → Tue 05.01.
    # (+13).
    r1 = "holdout5-relative_business_days-R1"
    d = drawn(r1, SENDER_DAYS, on(-5))
    closed_from, closed_to = date(FINAL_DAY.year, 12, 24), date(FINAL_DAY.year + 1, 1, 1)
    closure = tuple(closed_from + timedelta(days=n) for n in range((closed_to - closed_from).days + 1))
    place_from = date(FINAL_DAY.year + 1, 3, 1)
    org = O.company("Kinderhaus Musterknäuel gGmbH", "Bauklotzweg 3", "34117", "Beispielfuldatal", monogram="KK",
                    accent=(170, 60, 20), style="band", tagline="Krippe · Kindergarten · Hort", phone="0561 555 23 23",
                    email="platzvergabe@kinderhaus-musterknaeuel.example", account="5523230")  # fmt: skip
    person = Person("Benedikt Beispielfaden", "Wirkerweg 17", "34119", "Beispielfuldatal")
    phrase = "binnen 5 Arbeitstagen nach dem Briefdatum"
    cases.append(make(
        r1, "R", org, person, "Lieber Herr Beispielfaden,", d,
        _own_count_item(d, 5, "business_days", "Krippenplatz zusagen oder absagen", iso(13), left_out=closure,
                        words="Arbeitstage without the nursery's Christmas closure"),
        "Ein Krippenplatz für Frieda", [("Vormerknummer", "KM-27-0093")],
        [P(f"wir freuen uns, Ihrer Tochter Frieda ab dem {de(place_from)} einen Platz in unserer Krippengruppe „Wollmäuse“ "
           "anbieten zu können, mit einer Betreuungszeit von 40 Stunden in der Woche."),
         P(f"Ob Sie den Platz annehmen, lassen Sie uns bitte **{phrase}** wissen. Mitgerechnet werden nur Montage bis Freitage; Feiertage und die "
           f"Tage unserer Weihnachtsschließung vom {closed_from:%d.%m.} bis zum {closed_to:%d.%m.} bleiben außen vor."),
         P("Bleibt eine Antwort aus, geht das Angebot an die Familie, die auf unserer Vormerkliste als nächste steht.")],
        phrase, "other", closing="Herzliche Grüße", signer=("Platzvergabe Kinderhaus Musterknäuel",),
        notes="The letter itself leaves the days of its Christmas closure out of the count (f19).",
    ))  # fmt: skip
    return cases
