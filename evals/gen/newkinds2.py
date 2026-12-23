"""newkinds2 split: four one-page letters of each of the seven newkinds families, written afresh.

The families: a court payment order (Mahnbescheid), an enforcement order (Vollstreckungsbescheid), an employer's notice
of dismissal, a landlord's notice to quit, a landlord's request to raise the rent, a statement of operating costs, and a
contract made at the customer's home, at a sales outing or at a distance, with its withdrawal information. Within each
family the letters differ in sender, Land, layout, tone and in how they state the period and how they were served or
delivered: a court order put into the letterbox, handed over in person, handed to a family member, a flatmate or an
employee while the addressee was out, or deposited at the post office; a dismissal in probation, after a few years or
after many, summary with an ordinary notice in the alternative, or silent on the action against it; a notice to quit to
the earliest end or to a later one the landlord grants; a rent increase founded on a rent index, a rent database, three
comparable flats or an expert's opinion; an operating-cost statement in time or late, with a balance to pay or a credit;
a withdrawal period from conclusion, from the receipt of goods, from the first of regular deliveries (a subscription
whose minimum term and notice the letter states, labelled as a contract) or from the last part of a good shipped in
parts.

The addressee has every letter in hand on ``final_h5.FINAL_DAY`` (its ``today``), and the letter stays valid through
``final_h5.VALID_UNTIL``. It is dated, issued or handed over between 6 and 2 days before ``FINAL_DAY`` (a court order is
served by the day before it), and every date of its truth lies after ``VALID_UNTIL``. No date is written here: every day
is counted from ``FINAL_DAY`` (a year a letter names from its year), drawn with ``rng_for("newkinds2", case_id)`` among
the days that fit the letter, and the date worked out with :mod:`law` is asserted next to the date worked out by hand
(``check(item, hand)``, the hand-worked day written as an offset from the letter's own day or as a day of a computed
month, the calendar reasoning in the comment above it). That hand work holds for the plug-in's present two days: a
window moved onto other weekdays or holidays fails these assertions until it is done again.

Each item names the conventions its date rests on (f31 to f37 are this module's, in ``final_h5.CONVENTIONS_FINAL``), and
for a disputed one the dates under the other reading, worked out with :mod:`law` as well. The rules :mod:`law` lacks are
written here, each from the statute texts in ``evals/law/`` with its norms in its docstring: the day a court order counts
as served when it was deposited at the post office or handed to someone else (:func:`served_by_deposit`,
:func:`served_by_substitute`), a notice to quit that names a later end than the earliest one (:func:`lease_end_named`),
a tenant's Widerspruch whose last day, counted back from the end of the lease, is a Saturday
(:func:`objection_day_kept`, and the other reading, :func:`objection_working_day_before`), and the withdrawal from
regular deliveries or from a good shipped in parts (:func:`withdrawal_end_first_delivery`,
:func:`withdrawal_end_last_part`). Senders, recipients, addresses, accounts, file numbers and references are made up.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from . import law
from .common import Case, dated_item, fixed_item, spec, truth, undated_item, with_conventions
from .families_admin import check, created
from .families_private import _contract_truth
from .final_h5 import FINAL_DAY, VALID_UNTIL
from .holdout4_admin import year_end_tag
from .law import Derivation, fmt
from .pdf import Block, Box, H, Letter, Org, P, Person, Sign, Style, Table
from .text import MONTHS_DE, de, de_long, de_weekday, eur_plain, iban, rng_for

SPLIT = "newkinds2"
#: The day the addressee has every letter of this module in hand (each letter's ``today``).
TODAY = FINAL_DAY
assert VALID_UNTIL > TODAY
#: The year the letters are read in, and its last two digits (court file numbers begin with them).
YEAR = FINAL_DAY.year
YY = f"{YEAR % 100:02d}"


def before(days: int) -> date:
    """The day ``days`` days before the addressee has the letter in hand."""
    return FINAL_DAY - timedelta(days=days)


def plus(day: date, days: int) -> str:
    """A hand-worked date: ``days`` days after ``day``, as the truth writes it."""
    return (day + timedelta(days=days)).isoformat()


#: The days a letter is dated, issued or handed over: 6 to 2 days before ``FINAL_DAY``, never a Sunday.
LETTER_DAYS = tuple(d for d in (before(n) for n in range(6, 1, -1)) if d.weekday() != 6)
#: The working days among them: a court issues its orders, and a firm sends its messenger, on those.
WORKDAYS = tuple(d for d in LETTER_DAYS if d.weekday() < 5)
#: The days a court order may be served after it was issued: up to the day before ``FINAL_DAY``, never a Sunday.
SERVICE_DAYS = tuple(d for d in (before(n) for n in range(5, 0, -1)) if d.weekday() != 6)
#: The working days whose three weeks (§ 4 KSchG) end on a working day in every Land.
DISMISSAL_DAYS = tuple(
    d for d in WORKDAYS if all(law.is_working_day(d + timedelta(weeks=3), land) for land in law.LAENDER)
)

STYLES = {
    "mb1": Style(body_pt=9.2, left=23, right=19, leading=1.30, para_gap=1.6, align="J", info_label_pt=7.0,
                 info_value_pt=8.4, subject_pt=11.6),
    "mb2": Style(body_pt=9.3, left=25, right=20, leading=1.31, para_gap=1.7, align="L", info_label_pt=7.1,
                 info_value_pt=8.5, subject_pt=11.2),
    "mb3": Style(body_pt=9.6, left=22, right=22, leading=1.34, para_gap=1.8, align="L", info_label_pt=7.3,
                 info_value_pt=8.7, subject_pt=12.0),
    "mb4": Style(body_pt=9.1, left=24, right=18, leading=1.29, para_gap=1.5, align="J", info_label_pt=6.9,
                 info_value_pt=8.3, subject_pt=11.0),
    "vb1": Style(body_pt=9.4, left=24, right=20, leading=1.32, para_gap=1.8, align="J", info_label_pt=7.2,
                 info_value_pt=8.6, subject_pt=11.4),
    "vb2": Style(body_pt=9.5, left=21, right=21, leading=1.33, para_gap=1.9, align="L", info_label_pt=7.0,
                 info_value_pt=8.5, subject_pt=11.8),
    "vb3": Style(body_pt=9.2, left=25, right=19, leading=1.30, para_gap=1.6, align="J", info_label_pt=7.2,
                 info_value_pt=8.4, subject_pt=11.0),
    "vb4": Style(body_pt=9.6, left=23, right=21, leading=1.35, para_gap=2.0, align="L", info_label_pt=7.4,
                 info_value_pt=8.8, subject_pt=11.5),
    "office": Style(body_pt=9.5, left=25, right=20, leading=1.34, para_gap=1.9, align="J", info_label_pt=7.1,
                    info_value_pt=8.4, subject_pt=10.8),
    "startup": Style(body_pt=9.8, left=22, right=22, leading=1.40, para_gap=2.2, align="L", info_label_pt=7.4,
                     info_value_pt=8.8, subject_pt=11.2),
    "care": Style(body_pt=9.3, left=24, right=19, leading=1.31, para_gap=1.7, align="J", info_label_pt=7.0,
                  info_value_pt=8.3, subject_pt=10.6),
    "practice": Style(body_pt=10.1, left=24, right=22, leading=1.40, para_gap=2.4, align="L", info_label_pt=7.3,
                      info_value_pt=8.7, subject_pt=11.0),
    "home": Style(body_pt=10.2, left=23, right=23, leading=1.42, para_gap=2.4, align="L", info_label_pt=7.4,
                  info_value_pt=8.8, subject_pt=10.9),
    "company": Style(body_pt=9.4, left=23, right=20, leading=1.32, para_gap=1.8, align="J", info_label_pt=7.0,
                     info_value_pt=8.4, subject_pt=10.7),
    "lawyer": Style(body_pt=9.5, left=26, right=19, leading=1.33, para_gap=1.9, align="J", info_label_pt=7.2,
                    info_value_pt=8.5, subject_pt=10.6),
    "agency": Style(body_pt=9.3, left=22, right=20, leading=1.31, para_gap=1.7, align="L", info_label_pt=7.1,
                    info_value_pt=8.5, subject_pt=11.1),
    "shop": Style(body_pt=9.2, left=24, right=21, leading=1.32, para_gap=1.8, align="L", info_label_pt=7.3,
                  info_value_pt=8.6, subject_pt=11.3),
    "service": Style(body_pt=9.5, left=23, right=20, leading=1.34, para_gap=1.9, align="J", info_label_pt=7.2,
                     info_value_pt=8.6, subject_pt=10.9),
}  # fmt: skip

#: The conventions every date of a private sender rests on (c06: private-law periods are drawn region-independent;
#: f03: a declaration handed over in person, or put into the letterbox by a messenger in the morning, reaches the
#: addressee that day) and every date of a court (c04: the court's Land names the holidays; f04: the day the service
#: note states).
PRIVATE_IDS = ("c01", "c04", "c06", "f03")
COURT_IDS = ("c01", "c04", "f04")
#: The conventions of a withdrawal date, an offered item (c10), before the rule of its start.
WITHDRAWAL_IDS = ("c01", "c04", "c06", "c10")


def drawn(case_id: str, days: tuple[date, ...], expect: date) -> date:
    """The letter's day, drawn among ``days`` with the split's seed for ``case_id``; ``expect`` is the day the hand-worked
    date was computed from."""
    day = rng_for(SPLIT, case_id).choice(days)
    assert day == expect, (case_id, day, expect)
    return day


def court_days(case_id: str, issued: date, served: date) -> tuple[date, date]:
    """A court order's date (a working day of the letter days) and its Zustellung (a later day up to the day before
    ``FINAL_DAY``, no Sunday), drawn in that order."""
    rng = rng_for(SPLIT, case_id)
    d = rng.choice(WORKDAYS)
    s = rng.choice([day for day in SERVICE_DAYS if day > d])
    assert (d, s) == (issued, served), (case_id, d, s)
    return d, s


def tag(item: dict[str, Any], ids: tuple[str, ...], alternatives: list[date] | None = None) -> dict[str, Any]:
    """Tag an item with its conventions (and f02 for a date on 24 or 31 December, which stays there)."""
    due = date.fromisoformat(item["expected_due"])
    return with_conventions(item, [*ids, *year_end_tag(due)], alternatives)


def _case(case_id: str, family: str, letter: Letter, t: dict[str, Any], key: list[str], *, land: str,
          authority_region: str | None = None, photo: bool = False, notes: str = "") -> Case:  # fmt: skip
    return Case(id=case_id, split=SPLIT, family=family, variant=case_id.rsplit("-", 1)[1], letter=letter, truth=t,
                today=TODAY, authority_region=authority_region, recipient_region=land, key_phrases=key, photo=photo,
                notes=notes)  # fmt: skip


def court(name: str, street: str, postcode: str, city: str, land: str, head: tuple[str, ...], *, phone: str,
          accent: tuple[int, int, int], hours: tuple[str, ...]) -> Org:  # fmt: skip
    """A court: its letterhead names the Land (``authority_region``)."""
    return Org(name=name, kind="authority", street=street, postcode=postcode, city=city, region=land, head=head,
               phone=phone, style="authority", accent=accent, hours=hours)  # fmt: skip


def firm(name: str, street: str, postcode: str, city: str, *, monogram: str, accent: tuple[int, int, int], style: str,
         tagline: str = "", phone: str = "", email: str = "", bank: str = "", blz: str = "", account: str = "",
         legal: tuple[str, ...] = (), kind: str = "company") -> Org:  # fmt: skip
    """A private sender (company, landlord, employer, law firm); an account is printed where ``account`` is given."""
    return Org(name=name, kind=kind, street=street, postcode=postcode, city=city, head=(tagline,) if tagline else (),
               phone=phone, email=email, bank=bank if account else "",
               iban=iban("DE", blz + account.zfill(10)) if account else "", style=style, accent=accent,
               monogram=monogram, legal=legal)  # fmt: skip


def money_table(rows: list[tuple[str, float]], header: tuple[str, str], total_label: str, *,
                size: float = 8.4, value_width: float = 26) -> tuple[Table, float]:  # fmt: skip
    total = round(sum(v for _, v in rows), 2)
    body = (*((label, eur_plain(v)) for label, v in rows), (total_label, eur_plain(total)))
    n = len(rows)
    table = Table(
        rows=body, header=header, value_width=value_width, bold_rows=(n,), rule_before=(n,), size=size
    )
    return table, total


def parties(rows: tuple[tuple[str, str], ...], size: float = 8.2) -> Table:
    """The parties of a court order, label and name side by side."""
    return Table(rows=rows, value_width=118, value_align="L", size=size)


# --------------------------------------------------------------------------------------------------
# the rules law.py lacks (each from the statute texts in evals/law/ only)
# --------------------------------------------------------------------------------------------------

Service = Callable[[Derivation], date]


def served_by_deposit(notice_left: date, why: Derivation, *, where: str) -> date:
    """The day a court order served by deposit (Niederlegung) counts as served: the day the written notice of the deposit
    was left for the addressee, however much later the addressee collects the document.

    Legal basis: § 181 Abs. 1 S. 1, 2 ZPO (where the service by § 178 Abs. 1 Nr. 3 or § 180 cannot be carried out, the
    document may be deposited at a place the post designates), § 181 Abs. 1 S. 3 ZPO (a written notice of the deposit
    is left as an ordinary letter is), § 181 Abs. 1 S. 4 ZPO (the document counts as served when that notice is left),
    § 181 Abs. 1 S. 5 ZPO (the server notes the day of service on the envelope), § 181 Abs. 2 ZPO (kept for collection
    for three months)."""
    why.add(
        f"Zustellung by deposit at {where} (§ 181 Abs. 1 S. 1, 2 ZPO); the written notice of the deposit was left on "
        f"{fmt(notice_left)}, so the document counts as served that day (§ 181 Abs. 1 S. 4 ZPO), whenever it is "
        "collected; the server noted the day on the envelope (§ 181 Abs. 1 S. 5 ZPO)."
    )
    return notice_left


SUBSTITUTES = {
    1: "§ 178 Abs. 1 Nr. 1 ZPO (in the home, to an adult family member or a permanent adult co-occupant)",
    2: "§ 178 Abs. 1 Nr. 2 ZPO (in the business premises, to a person employed there)",
}


def served_by_substitute(handed: date, why: Derivation, *, to: str, number: int) -> date:
    """The day a court order handed to someone else while the addressee was out (Ersatzzustellung) counts as served: the
    day it was handed over, not the day it reaches the addressee.

    Legal basis: § 178 Abs. 1 Nr. 1 ZPO (in the home, to an adult family member, a person employed in the family or a
    permanent adult co-occupant), § 178 Abs. 1 Nr. 2 ZPO (in the business premises, to a person employed there),
    § 178 Abs. 2 ZPO (not to the opponent in the dispute), § 182 Abs. 2 Nr. 2, 4, 7 ZPO (the record names the person it
    was handed to, the ground, and the date of the Zustellung)."""
    why.add(
        f"Ersatzzustellung on {fmt(handed)}: the addressee was not met and the document was handed to {to}, "
        f"{SUBSTITUTES[number]}; the service record states that day as the day of the Zustellung (§ 182 Abs. 2 Nr. 2, "
        "4, 7 ZPO), whenever the addressee gets the document."
    )
    return handed


def lease_end_named(received: date, named: date, *, years: int, region: str | None, why: Derivation) -> date:
    """The day a residential lease ends on the landlord's ordinary notice received on ``received`` that names a later end
    than the earliest one the statute allows, when the flat was handed over ``years`` full years before.

    Legal basis: § 573c Abs. 1 S. 1 BGB (notice by the third Werktag of a calendar month to the end of the month after
    next: the latest day on which notice for an end may be given, so a notice given earlier may name a later end),
    § 573c Abs. 1 S. 2 BGB (three months longer for the landlord after five and after eight years since the handover),
    § 573c Abs. 4 BGB (nothing shorter to the tenant's disadvantage), § 130 Abs. 1 S. 1 BGB, § 192 BGB (the end of a
    month is its last day). The earliest end is :func:`law.landlord_notice_end`'s; the third Werktag is taken under
    both readings of "Werktag" (Monday to Saturday, or Monday to Friday), the earlier of the two deciding."""
    earliest = law.landlord_notice_end(received, years=years, region=region, why=Derivation())
    if named != law.last_day_of_month(named.year, named.month):
        raise ValueError(f"a notice to quit ends a lease at the end of a month, not on {named}")
    if named <= earliest:
        raise ValueError(f"the notice names {named}, not later than the earliest end {earliest}")
    extra = 3 * ((years >= 5) + (years >= 8))
    month = law.add_months(date(named.year, named.month, 1), -(2 + extra))
    latest = min(
        law.count_days(month - timedelta(days=1), 3, region, saturday_counts=saturday)[-1]
        for saturday in (True, False)
    )
    if received > latest:
        raise ValueError(
            f"notice received {received}, after the third Werktag {latest} for an end on {named}"
        )
    why.add(
        f"Notice received {fmt(received)} (§ 130 Abs. 1 S. 1 BGB); § 573c Abs. 1 BGB would end the lease at the "
        f"earliest on {fmt(earliest)}, but the notice names a later end, {fmt(named)}, the last day of a month (§ 192 "
        f"BGB). For that end § 573c Abs. 1 S. 1"
        + (f", 2 BGB ({years} years since the handover: {2 + extra} months)" if extra else " BGB")
        + f" asks for the notice by the third Werktag of {month:%Y-%m} ({fmt(latest)}); it was received before, so "
        f"the lease ends {fmt(named)}."
    )
    return named


def withdrawal_end_first_delivery(first: date, region: str | None, why: Derivation) -> date:
    """The last day to send the withdrawal from a contract for the regular delivery of goods over a set period, when the
    letter with the withdrawal information came with the first delivery.

    Legal basis: § 356 Abs. 2 Nr. 1 d BGB (a sale aimed at the regular delivery of goods over a set period: the period
    starts once the consumer has received the first good), § 356 Abs. 3 S. 1 BGB (not before the information), § 355
    Abs. 2 S. 1 BGB (14 days), § 355 Abs. 1 S. 5 BGB (sending in time is enough), §§ 187 Abs. 1, 188 Abs. 1 BGB, § 193
    BGB (the withdrawal is a declaration due within a period); the counting is :func:`law.withdrawal_end`'s."""
    why.add(
        f"§ 356 Abs. 2 Nr. 1 d BGB: a contract for the regular delivery of goods over a set period; the first delivery "
        f"arrived on {fmt(first)}, with the withdrawal information."
    )
    return law.withdrawal_end(
        first,
        region,
        why,
        start_rule="§ 356 Abs. 2 Nr. 1 d BGB (regular delivery of goods: from receipt of the first delivery)",
    )


def withdrawal_end_last_part(parts: tuple[date, ...], region: str | None, why: Derivation) -> date:
    """The last day to send the withdrawal from the purchase of one good delivered in several part shipments, when the
    letter with the withdrawal information came with the last part.

    Legal basis: § 356 Abs. 2 Nr. 1 c BGB (a good delivered in several part shipments or pieces: the period starts once
    the consumer has received the last part shipment or piece), § 356 Abs. 3 S. 1 BGB (not before the information),
    § 355 Abs. 2 S. 1 BGB (14 days), § 355 Abs. 1 S. 5 BGB (sending in time is enough), §§ 187 Abs. 1, 188 Abs. 1 BGB,
    § 193 BGB; the counting is :func:`law.withdrawal_end`'s."""
    last = max(parts)
    earlier = ", ".join(fmt(d) for d in sorted(parts) if d != last)
    why.add(
        f"§ 356 Abs. 2 Nr. 1 c BGB: one good delivered in part shipments ({earlier}; the last on {fmt(last)}); an "
        "earlier part does not start the period."
    )
    return law.withdrawal_end(
        last,
        region,
        why,
        start_rule="§ 356 Abs. 2 Nr. 1 c BGB (one good in several part shipments: from receipt of the last)",
    )


def objection_day_kept(day: date, region: str | None, why: Derivation) -> date:
    """The last day for the tenant's Widerspruch, counted back from the end of the lease
    (:func:`law.tenant_objection_last_day`), where it falls on a Saturday, Sunday or public holiday: it stays there.

    Legal basis: § 574b Abs. 2 S. 1 BGB (the Widerspruch must be declared to the landlord at the latest two months
    before the lease ends: a period counted back from the end, § 186 BGB, with §§ 187, 188 Abs. 2, 3 BGB), § 193 BGB
    (it puts the next working day in place of the last day of a period within which a declaration is to be made; here
    that would leave the landlord less than the two months the statute keeps for him), § 130 Abs. 1 S. 1 BGB (the
    declaration takes effect when it reaches the landlord, on whatever day). A working day is returned unchanged."""
    if law.is_working_day(day, region):
        return day
    why.add(
        f"{fmt(day)} is {law.why_not_working(day, region)}; a day counted back from the end of the lease is not moved to "
        "the next working day (§ 193 BGB would shorten the landlord's two months, § 574b Abs. 2 S. 1 BGB), so the "
        "Widerspruch must reach the landlord by that day."
    )
    return day


def objection_working_day_before(day: date, region: str | None, why: Derivation) -> date:
    """The other reading of :func:`objection_day_kept`: a Widerspruch whose last day, counted back from the end of the
    lease, falls on a Saturday, Sunday or public holiday must reach the landlord on the last working day before it.

    Legal basis: § 574b Abs. 2 S. 1 BGB (at the latest two months before the lease ends), § 193 BGB read for a period
    counted back (§ 186 BGB): the working day takes the place of the day that is none, and only an earlier one keeps
    the two months."""
    d = day
    while not law.is_working_day(d, region):
        d -= timedelta(days=1)
    why.add(f"{fmt(day)} is {law.why_not_working(day, region)}; the working day before it is {fmt(d)}.")
    return d


# --------------------------------------------------------------------------------------------------
# recipients (one per letter; the notes name each one's Land)
# --------------------------------------------------------------------------------------------------

R_MB1 = Person("Ramona Glimmerich", "Grubenweg 3", "66333", "Quarzweiler", extra="Haarstudio Glimmerglanz")
R_MB2 = Person("Uwe Pyritz", "Am Haldenrand 8", "09599", "Zinnwaldau")
R_MB3 = Person("Selin Tuffkamp", "Weserstieg 21", "28199", "Bremen")
R_MB4 = Person("Petra Kieselbach", "Lindenhang 5", "53879", "Mergelskirchen")
R_VB1 = Person("Anton Granitzer", "Steinbruchweg 11", "92637", "Weidenschiefer")
R_VB2 = Person("Doreen Kreidemann", "Kreideweg 4", "18546", "Steilküstenhagen")
R_VB3 = Person("Lukas Feldspather", "Achatgasse 7", "72070", "Jaspisheim")
R_VB4 = Person("Kerrin Flintholm", "Dünenweg 2", "25826", "Flintsand")
R_KA1 = Person("Benedikt Zinkgraf", "Quellenstraße 19", "63110", "Basaltheim")
R_KA2 = Person("Mira Ockermann", "Achatstraße 31", "10247", "Berlin")
R_KA3 = Person("Ronny Schieferlinck", "Kalktuffweg 5", "07407", "Tuffenstadt")
R_KA4 = Person("Katrin Gipsberger", "Salzwiesenweg 6", "06406", "Steinsalzburg")
R_KM1 = Person("Jonte Lössmann", "Heidesand 12", "29525", "Lehmbeck")
R_KM2 = Person("Fabienne Bimsler", "Vulkanstraße 40", "56626", "Bimsdorf")
R_KM3 = Person("Holger Raseneisner", "Am Raseneisenstein 3", "15848", "Rasenhagen")
R_KM4 = Person("Yasemin Dolomitzki", "Schieferstieg 9", "22769", "Hamburg")
R_ME1 = Person("Theo Kalkoff", "Achatring 77", "12051", "Berlin")
R_ME2 = Person("Merle Glimmerstedt", "Am Steinkai 5", "22111", "Hamburg")
R_ME3 = Person("Dennis Topaswald", "Kieselgrund 14", "30451", "Bernsteinfeld")
R_ME4 = Person("Anja Erzgrubner", "Silberstollen 3", "09627", "Silberhain")
R_BK1 = Person("Sven Kalktuffer", "Travertinweg 8", "70372", "Sintersheim")
R_BK2 = Person("Ines Porphyrer", "Am Schieferbruch 2", "07318", "Grauwackenrode")
R_BK3 = Person("Marco Grünsandt", "Zechenstraße 12", "44575", "Kohlenbergen")
R_BK4 = Person("Birte Flintrup", "Hafenblick 7", "17489", "Boddenmoor")
R_WR1 = Person("Rupert Gneisinger", "Almweg 4", "83471", "Gneisau")
R_WR2 = Person("Lea Achatius", "Obstgartenweg 3", "35390", "Quarzbach")
R_WR3 = Person("Gunnar Kieselsen", "Am Mühlenteich 9", "24768", "Kiesholm")
R_WR4 = Person("Elif Sandsteiner", "Kiefernweg 22", "14532", "Föhrenwalde")


# ==================================================================================================
# 1 — Mahnbescheid (§ 692 Abs. 1 Nr. 3 ZPO: pay or object within two weeks of the Zustellung)
# ==================================================================================================

MB_RULE = (
    "Mahnbescheid: the debtor is asked to pay or to say whether and how far the claim is contested (Widerspruch) within "
    "two weeks of the Zustellung (§ 692 Abs. 1 Nr. 3 ZPO); a later Widerspruch counts while no Vollstreckungsbescheid "
    "has been issued (§ 694 Abs. 1 ZPO), which gives no fixed date."
)
VB_RULE = (
    "Vollstreckungsbescheid: it stands for a default judgment declared provisionally enforceable (§ 700 Abs. 1 ZPO); "
    "the Einspruch period is two weeks from its Zustellung, a Notfrist (§ 339 Abs. 1 ZPO)."
)


def court_item(*, title: str, rule: str, served: date, land: str, end: Callable[[date, str | None, Derivation], date],
               hand: str, service: Service | None = None, amount: float | None = None) -> dict[str, Any]:  # fmt: skip
    """The two weeks a court order of the Mahnverfahren gives from its Zustellung on ``served`` (``end`` counts them),
    with the step that names how it was served where it was not put into the letterbox or handed over in person."""

    def calc(region: str | None) -> tuple[date, Derivation]:
        why = Derivation()
        day = service(why) if service is not None else served
        return end(day, region, why), why

    return check(
        dated_item(kind="deadline", nature="objection", title=title, calc=calc, region=land,
                   spec=spec("relative", anchor="explicit_date", amount=2, unit="weeks", anchor_date=served, shift=True),
                   rule=rule, amount=amount),
        hand,
    )  # fmt: skip


def mahnbescheid() -> list[Case]:
    cases: list[Case] = []
    title = "Mahnbescheid: zahlen oder Widerspruch erheben"

    # 1 — The applicant, a wholesaler for hairdressers, sits in Berlin, so the Berlin court that handles the dunning
    # applications of Berlin and Brandenburg issues the order; the debtor runs a hair salon in SL.
    # Issued Fri (5 days before), served Tue (1 day before) in the salon to an employee (§ 178 Abs. 1 Nr. 2 ZPO). Two
    # weeks → Tue 05.01., a working day in BE = served + 14.
    cid = "newkinds2-mahnbescheid-1"
    issued, served = court_days(cid, before(5), before(1))
    land = "BE"
    org = court("Amtsgericht Basaltkiez", "Lavastraße 31", "13353", "Berlin", land,
                ("Land Berlin · Ordentliche Gerichtsbarkeit", "Mahnabteilung für Anträge aus Berlin und Brandenburg"),
                phone="030 555 70 70", accent=(60, 40, 90), hours=("Auskunft Mo–Do 8:30–15:30 Uhr", "Fr 8:30–12 Uhr"))  # fmt: skip
    az = f"{YY}-3318462-0-4"
    table, total = money_table(
        [("Warenlieferungen laut Rechnungen FB-7713 und FB-7790", 1284.50),
         ("Zinsen bis zum Erlass des Bescheids", 37.62), ("Gerichtskosten des Mahnverfahrens", 51.00),
         ("Vergütung der Prozessbevollmächtigten", 146.92), ("Auslagen der Antragstellerin", 20.00)],
        ("Geltend gemachte Beträge", "EUR"), "Gesamtbetrag",
    )  # fmt: skip
    item = court_item(title=title, rule=MB_RULE, served=served, land=land, end=law.mahnbescheid_objection_end,
                      hand=plus(served, 14), amount=total,
                      service=lambda why: served_by_substitute(served, why, to="an employee of the salon", number=2))  # fmt: skip
    item = tag(item, (*COURT_IDS, "f05", "f32"))
    blocks: list[Block] = [
        Box((f"Ersatzzustellung am {de_weekday(served)}: Die Adressatin war im Geschäftslokal nicht anzutreffen. Das "
             "Schriftstück wurde der dort beschäftigten Frau Lina Achatbach übergeben; der Zusteller hat das Datum auf "
             "dem Umschlag vermerkt.",), fill=(242, 238, 250), bold_first=False),
        parties((("Antragstellerin", "Kalkspat Friseurbedarf GmbH, Gipsstraße 40, 10119 Berlin"),
                 ("Prozessbevollmächtigte", "Rechtsanwälte Tonberg & Partner, Berlin"),
                 ("Antragsgegnerin", "Ramona Glimmerich, Inhaberin Haarstudio Glimmerglanz"))),
        P("Die Antragstellerin verlangt von Ihnen die in der Aufstellung genannten Beträge. Der Bescheid ergeht allein "
          "auf ihre Angaben hin: Ob ihr die Forderung wirklich zusteht, hat das Gericht nicht geprüft."),
        table,
        P("**Sie haben zwei Wochen, gerechnet ab dem Tag der Zustellung.** Halten Sie die Forderung für begründet, "
          "zahlen Sie in dieser Zeit den Gesamtbetrag und die weiter anfallenden Zinsen unmittelbar an die "
          "Antragstellerin. Halten Sie sie ganz oder zum Teil für unbegründet, teilen Sie dem Gericht in derselben Zeit "
          "mit, in welchem Umfang Sie widersprechen."),
        P("Geschieht beides nicht, kann auf Antrag ein Vollstreckungsbescheid ergehen; mit ihm könnte die "
          "Antragstellerin etwa Ihr Geschäftskonto oder Ihre Kasseneinnahmen pfänden lassen."),
        P("Bitte benutzen Sie für den Widerspruch den beigefügten Vordruck; Gründe müssen Sie nicht angeben. Haben Sie "
          "widersprochen, verhandelt das Amtsgericht Quarzweiler weiter, dem die Klärung seiner Zuständigkeit "
          "vorbehalten ist.", size=8.5),
        Sign("", ("Rechtspfleger", "Erstellt im maschinellen Verfahren, daher nicht unterschrieben")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_MB1, info=[("Geschäftsnummer", az), ("Erlassen am", de(issued))],
                    subject="Mahnbescheid", subject_extra=("im automatisierten Mahnverfahren",), blocks=blocks,
                    style=STYLES["mb1"], created=created(issued))  # fmt: skip
    t = truth(kind="dunning", sender=org.name, document_date=issued, references=[("Geschäftsnummer", az)],
              amounts=[total], remedy="widerspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "mahnbescheid", letter, t,
        [de(issued), de(served), "zwei Wochen, gerechnet ab dem Tag der Zustellung", eur_plain(total)], land="SL",
        authority_region=land,
        notes=f"Berlin court for the applicant's seat; debtor's salon in SL. Issued {issued}; "
              f"Ersatzzustellung to an employee in the salon on {served} (§ 178 Abs. 1 Nr. 2 ZPO); two weeks → "
              f"{item['expected_due']}.",
    ))  # fmt: skip

    # 2 — The applicant, a towing and repair firm on the motorway in HE, sits in Hessen, so the Hessian central court
    # issues the order; the debtor, whose car broke down on the way home, lives in SN. Issued Thu (6 days before);
    # served Fri (5 days before) by deposit at the post office, the notice left in the letterbox that day (§ 181 ZPO).
    # Two weeks end Fri 01.01., Neujahr → Sat, Sun → Mon 04.01. = served + 17.
    cid = "newkinds2-mahnbescheid-2"
    issued, served = court_days(cid, before(6), before(5))
    land = "HE"
    org = court("Amtsgericht Kalisfelden", "Salzmagazin 18", "36088", "Kalisfelden", land,
                ("Land Hessen", "Zentrales Mahngericht für das Land Hessen"),
                phone="06652 555 20 00", accent=(20, 90, 80), hours=("Servicetelefon Mo–Fr 9–14 Uhr",))  # fmt: skip
    az = f"{YY}-0751293-1-6"
    table, total = money_table(
        [(f"Abschleppen und Reparatur nach Panne, Rechnung W{YY}-0417 (Kupplung, Bremsen)", 1736.20),
         ("Verzugszinsen", 41.08), ("Mahnauslagen der Antragstellerin", 10.00), ("Gerichtskosten", 51.00)],
        ("Forderung", "EUR"), "Summe",
    )  # fmt: skip
    post = "Postfiliale Zinnwaldau, Markt 1"
    item = court_item(title=title, rule=MB_RULE, served=served, land=land, end=law.mahnbescheid_objection_end,
                      hand=plus(served, 17), amount=total,
                      service=lambda why: served_by_deposit(served, why, where=f"the {post}"))  # fmt: skip
    item = tag(item, (*COURT_IDS, "f05", "f31"))
    blocks = [
        Box((f"Zustellung durch Niederlegung bei der {post}: Der Adressat war nicht anzutreffen, und das Schriftstück "
             "passte nicht durch den schmalen Briefkastenschlitz. Die schriftliche Mitteilung über die Niederlegung "
             f"wurde am {de(served)} eingeworfen; dieses Datum steht auf dem Umschlag.",),
            fill=(232, 244, 240), bold_first=False),
        P("Antragstellerin: Autoservice Achatberg GmbH, Abschleppdienst und Kfz-Werkstatt, Rastplatzweg 2, 36251 "
          "Olivinhausen, vertreten durch ihren Geschäftsführer.", size=8.6),
        P("Gegen Sie ergeht auf Antrag der Antragstellerin ein Mahnbescheid über die nachstehenden Beträge. Das Gericht "
          "stützt sich nur auf deren Angaben und hat nicht untersucht, ob die Forderung besteht."),
        table,
        P("Sie werden aufgefordert, **binnen zwei Wochen ab Zustellung** die Forderung samt Zinsen und Kosten an die "
          "Antragstellerin zu begleichen oder dem Gericht zu erklären, ob und inwieweit Sie dem Anspruch widersprechen."),
        P("**Hinweis zur Niederlegung:** Ein bei der Post niedergelegtes Schriftstück gilt an dem Tag als zugestellt, an "
          "dem die Benachrichtigung darüber in Ihren Briefkasten gelangt ist. Wann Sie es abholen, spielt für den Lauf "
          "der Frist keine Rolle.", size=8.5),
        P("Versäumen Sie die Frist, darf die Antragstellerin einen Vollstreckungsbescheid beantragen und aus ihm "
          "vollstrecken. Ein Widerspruch, der später eingeht, wird noch beachtet, solange der Vollstreckungsbescheid "
          "nicht verfügt ist.", size=8.5),
        P("Im Fall eines Widerspruchs gibt das Mahngericht das Verfahren an das Amtsgericht Erzstadt ab, in dessen "
          "Bezirk Sie wohnen; ob es zuständig ist, klärt dieses Gericht dann eigenständig.", size=8.5),
        Sign("", ("Die Rechtspflegerin", "Dieser Bescheid wurde maschinell erstellt und ist nicht unterschrieben.")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_MB2, info=[("Aktenzeichen", az), ("Datum", de(issued))],
                    subject="Mahnbescheid", subject_extra=(f"in Sachen Autoservice Achatberg GmbH ./. {R_MB2.name}",),
                    blocks=blocks, style=STYLES["mb2"], created=created(issued))  # fmt: skip
    t = truth(kind="dunning", sender=org.name, document_date=issued, references=[("Aktenzeichen", az)],
              amounts=[total], remedy="widerspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "mahnbescheid", letter, t, [de(issued), de(served), "binnen zwei Wochen ab Zustellung", eur_plain(total)],
        land="SN", authority_region=land,
        notes=f"Hessian central court for the applicant's seat (a towing and repair firm); debtor in SN. Issued {issued}; "
              f"deposited at the post office, notice left {served} (§ 181 ZPO); two weeks end on Neujahr, § 222 Abs. 2 "
              f"ZPO → {item['expected_due']}.",
    ))  # fmt: skip

    # 3 — The applicant, an electricity supplier, sits in NI, so the Lower Saxon central court issues the order; the
    # debtor lives in Bremen (photographed). Issued Fri (5 days before), served Mon (2 days before) into the letterbox.
    # Two weeks → Mon 04.01. = served + 14.
    cid = "newkinds2-mahnbescheid-3"
    issued, served = court_days(cid, before(5), before(2))
    land = "NI"
    org = court("Amtsgericht Zirkonfelde", "Rotliegendweg 4", "29551", "Zirkonfelde", land,
                ("Land Niedersachsen · Justiz", "Mahnabteilung für Anträge aus Niedersachsen"), phone="0581 555 36 60",
                accent=(150, 25, 35), hours=("Mo–Fr 9–12 Uhr",))  # fmt: skip
    az = f"{YY}-6604117-0-2"
    final_bill = before(100)
    table, total = money_table(
        [(f"Hauptforderung: Stromlieferung, Schlussrechnung vom {de(final_bill)}", 412.66),
         ("Nebenforderung: Inkassokosten", 70.20), ("Zinsen", 9.88), ("Gerichtskosten", 36.00),
         ("Auslagen der Antragstellerin", 13.00)],
        ("Verlangt werden", "EUR"), "Gesamt",
    )  # fmt: skip
    item = court_item(title=title, rule=MB_RULE, served=served, land=land, end=law.mahnbescheid_objection_end,
                      hand=plus(served, 14), amount=total)  # fmt: skip
    item = tag(item, (*COURT_IDS, "f05"))
    blocks = [
        P(f"Zugestellt am {de(served)} durch Einlegen in den Briefkasten; der Zusteller hat das Datum auf dem Umschlag "
          "eingetragen.", size=8.6, bold=True),
        H("Worum es geht", size=10.0),
        P("Die Zirkon Energie Direkt GmbH, Kraftwerksallee 9, 30159 Pyritstadt, vertreten durch die Saphir Inkasso GmbH "
          "(registrierte Inkassodienstleisterin), beansprucht von Ihnen folgende Beträge. Ob die Forderung berechtigt "
          "ist, wurde vom Gericht nicht nachgeprüft."),
        table,
        H("Was Sie tun können", size=10.0),
        P("Sie haben dafür zwei Wochen ab der Zustellung dieses Bescheids Zeit. Wenn Sie die Forderung anerkennen, "
          "überweisen Sie den Gesamtbetrag samt weiterer Zinsen an die Antragstellerin. Wenn Sie sie nicht oder nicht in "
          "voller Höhe anerkennen, legen Sie beim Gericht Widerspruch ein und geben an, gegen welchen Teil er sich richtet."),
        H("Wenn Sie nicht reagieren", size=10.0),
        P("Bleibt es innerhalb der zwei Wochen bei keinem von beidem, kann die Antragstellerin einen "
          "Vollstreckungsbescheid erwirken und mit ihm pfänden lassen. Über einen Widerspruch verhandelt nach der Abgabe "
          "das Amtsgericht Granitwerder in Bremen; ob es dafür zuständig ist, entscheidet es selbst."),
        Sign("", ("Rechtspflegerin", "maschinell gefertigt – gültig ohne Unterschrift")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_MB3, info=[("Geschäftszeichen", az), ("Erlassen", de(issued))],
                    subject="Mahnbescheid", blocks=blocks, style=STYLES["mb3"], created=created(issued))  # fmt: skip
    t = truth(kind="dunning", sender=org.name, document_date=issued, references=[("Geschäftszeichen", az)],
              amounts=[total], remedy="widerspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "mahnbescheid", letter, t,
        [de(issued), de(served), "zwei Wochen ab der Zustellung dieses Bescheids", eur_plain(total)], land="HB",
        authority_region=land, photo=True,
        notes=f"Lower Saxon central court for the applicant's seat; debtor in Bremen; electricity final bill pursued by a "
              f"debt collector. Issued {issued}, served {served} into the letterbox; two weeks → {item['expected_due']}.",
    ))  # fmt: skip

    # 4 — NW central court; the debtor, a tenant, in NW. Issued Thu (6 days before); served Mon (2 days before) in the
    # home to her husband (§ 178 Abs. 1 Nr. 1 ZPO). Two weeks → Mon 04.01. = served + 14.
    cid = "newkinds2-mahnbescheid-4"
    issued, served = court_days(cid, before(6), before(2))
    land = "NW"
    org = court("Amtsgericht Tonsteinbach", "Mergelweg 1", "53881", "Tonsteinbach", land,
                ("Land Nordrhein-Westfalen", "Zentrales Mahngericht · Bezirk des Oberlandesgerichts Kieselfurt"),
                phone="02251 555 48 00", accent=(10, 70, 110), hours=("Telefon Mo–Fr 8–13 Uhr",))  # fmt: skip
    az = f"{YY}-2290385-0-9"
    table, total = money_table(
        [(f"Mietrückstand September bis November {YEAR}", 2265.00), ("Zinsen bis zum Erlass", 28.40),
         ("Gerichtskosten", 57.50), ("Kosten der Bevollmächtigten", 219.70)],
        ("Anspruch", "EUR"), "Gesamtbetrag", size=8.2,
    )  # fmt: skip
    item = court_item(title=title, rule=MB_RULE, served=served, land=land, end=law.mahnbescheid_objection_end,
                      hand=plus(served, 14), amount=total,
                      service=lambda why: served_by_substitute(served, why, to="her husband in the home", number=1))  # fmt: skip
    item = tag(item, (*COURT_IDS, "f05", "f32"))
    blocks = [
        Box((f"Ersatzzustellung am {de_weekday(served)}: Die Adressatin wurde nicht angetroffen. Übergeben in der "
             "Wohnung an ihren Ehemann, Herrn Jörg Kieselbach (erwachsener Familienangehöriger).",),
            fill=(236, 242, 248), bold_first=False),
        parties((("Antragstellerin", "Erbengemeinschaft Mergelhoff, vertreten durch Hausverwaltung Ziegelrot GmbH"),
                 ("Anschrift", "Ofenstraße 5, 50667 Kieselfurt"), ("Antragsgegnerin", R_MB4.name)), size=8.0),
        P("Die Antragstellerin, Ihre Vermieterin, verlangt rückständige Miete für die Wohnung Lindenhang 5 und "
          "Nebenforderungen. Ob ihr der Anspruch zusteht, hat das Gericht nicht geprüft."),
        table,
        P("**Aufforderung:** Zahlen Sie in den zwei Wochen, die auf die Zustellung folgen, den Gesamtbetrag nebst "
          "weiterer Zinsen an die Hausverwaltung, soweit Sie die Forderung für berechtigt halten. Soweit Sie sie für "
          "unberechtigt halten, erklären Sie in derselben Zeit gegenüber diesem Gericht Ihren Widerspruch und dessen "
          "Umfang."),
        P("Wird ein Schriftstück einem Angehörigen übergeben, beginnt die Frist an dem Tag dieser Übergabe und nicht "
          "erst, wenn das Schreiben Sie erreicht.", size=8.3),
        P("Bleiben Zahlung und Widerspruch beide aus, darf die Antragstellerin einen Vollstreckungsbescheid beantragen "
          "und danach pfänden lassen. Widersprechen Sie, wandert die Akte zum Amtsgericht Mergelskirchen, das über seine "
          "eigene Zuständigkeit befindet.", size=8.3),
        Sign("", ("Rechtspfleger", "Automatisiert gefertigt; eine Unterschrift entfällt")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_MB4, info=[("Geschäftsnummer", az), ("Erlassen am", de(issued))],
                    subject="Mahnbescheid", subject_extra=("Bitte Vordruck für einen Widerspruch beachten",),
                    blocks=blocks, style=STYLES["mb4"], created=created(issued))  # fmt: skip
    t = truth(kind="dunning", sender=org.name, document_date=issued, references=[("Geschäftsnummer", az)],
              amounts=[total], remedy="widerspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "mahnbescheid", letter, t,
        [de(issued), de(served), "in den zwei Wochen, die auf die Zustellung folgen", eur_plain(total)], land="NW",
        authority_region=land,
        notes=f"NW central court; landlord's claim for rent arrears. Issued {issued}; Ersatzzustellung to the debtor's "
              f"husband at home on {served} (§ 178 Abs. 1 Nr. 1 ZPO); two weeks → {item['expected_due']}.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# 2 — Vollstreckungsbescheid (§ 700 Abs. 1, § 339 Abs. 1 ZPO: Einspruch within two weeks, a Notfrist)
# ==================================================================================================


def vollstreckungsbescheid() -> list[Case]:
    cases: list[Case] = []
    title = "Einspruch gegen den Vollstreckungsbescheid"

    # 1 — BY central court and debtor. Issued Fri (5 days before), served Tue (1 day before) into the letterbox. Two
    # weeks → Tue 05.01. (Heilige Drei Könige, the next day, does not matter) = served + 14.
    cid = "newkinds2-vollstreckungsbescheid-1"
    issued, served = court_days(cid, before(5), before(1))
    mb_issued, mb_served = before(47), before(43)
    land = "BY"
    org = court("Amtsgericht Porphyrstadt", "Steinmetzplatz 4", "96450", "Porphyrstadt", land,
                ("Freistaat Bayern · Justiz", "Zentrales Mahngericht"), phone="09561 555 44 00", accent=(25, 85, 140),
                hours=("Mo–Do 8–15 Uhr, Fr 8–12 Uhr",))  # fmt: skip
    az = f"{YY}-4417730-0-8"
    table, total = money_table(
        [("Mitgliedsbeiträge „Premium“, zwölf Monate", 479.40), ("Zinsen bis zum Erlass", 12.35),
         ("Kosten des Mahnbescheids", 36.00), ("Zustellungsauslagen", 3.50)],
        ("Für vollstreckbar erklärt", "EUR"), "Gesamtbetrag",
    )  # fmt: skip
    item = court_item(title=title, rule=VB_RULE, served=served, land=land, end=law.vollstreckungsbescheid_objection_end,
                      hand=plus(served, 14))  # fmt: skip
    item = tag(item, COURT_IDS)
    blocks: list[Block] = [
        Box((f"Zustellvermerk: am {de(served)} in den Briefkasten des Empfängers eingelegt, Datum auf dem Umschlag "
             "vermerkt.",), fill=(234, 241, 250), bold_first=False),
        P(f"Der Mahnbescheid vom {de(mb_issued)} ist Ihnen am {de(mb_served)} zugestellt worden. Sie haben weder gezahlt "
          "noch widersprochen. Auf Antrag der Onyx Partnervermittlung GmbH, Kristallweg 3, 80331 Kristallried, wird "
          "deshalb für vollstreckbar erklärt:"),
        table,
        P("Rechtlich hat dieser Bescheid dieselbe Wirkung wie ein Versäumnisurteil, das für vorläufig vollstreckbar "
          "erklärt wurde. Die Antragstellerin kann sofort vollstrecken lassen, auch wenn Sie sich noch dagegen wehren."),
        H("Belehrung über den Einspruch", size=9.4),
        P("Gegen den Vollstreckungsbescheid können Sie Einspruch einlegen, und zwar schriftlich beim Amtsgericht "
          "Porphyrstadt. Der Einspruch muss dort spätestens mit Ablauf von zwei Wochen nach der Zustellung eingegangen "
          "sein. Diese Notfrist kann das Gericht nicht verlängern.", size=8.6),
        P("Legen Sie keinen Einspruch ein, erlangt der Bescheid mit dem Ende der Frist Rechtskraft. Auf einen Einspruch "
          "hin übernimmt das Amtsgericht Granitzbach den Rechtsstreit.", size=8.6),
        Sign("", ("Rechtspflegerin", "Im maschinellen Verfahren gefertigt, ohne Unterschrift.")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_VB1, info=[("Geschäftsnummer", az), ("Datum", de(issued))],
                    subject="Vollstreckungsbescheid", subject_extra=("Onyx Partnervermittlung GmbH gegen Anton Granitzer",),
                    blocks=blocks, style=STYLES["vb1"], created=created(issued))  # fmt: skip
    t = truth(kind="authority_letter", sender=org.name, document_date=issued, references=[("Geschäftsnummer", az)],
              amounts=[total], remedy="einspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "vollstreckungsbescheid", letter, t,
        [de(issued), de(served), "spätestens mit Ablauf von zwei Wochen nach der Zustellung", eur_plain(total)],
        land="BY", authority_region=land,
        notes=f"Bavarian central court; membership fees of a dating agency. Issued {issued}, served {served} into the "
              f"letterbox; two weeks → {item['expected_due']}.",
    ))  # fmt: skip

    # 2 — HH court, the joint central court for HH and MV; debtor in MV. Issued Mon (2 days before), handed to the
    # debtor herself at her door on Tue (1 day before). Two weeks → Tue 05.01. = served + 14.
    cid = "newkinds2-vollstreckungsbescheid-2"
    issued, served = court_days(cid, before(2), before(1))
    mb_issued, mb_served = before(54), before(50)
    land = "HH"
    org = court("Amtsgericht Granitwall", "Gneisstraße 6", "22767", "Hamburg", land,
                ("Freie und Hansestadt Hamburg", "Gemeinsames Mahngericht für Hamburg und Mecklenburg-Vorpommern"),
                phone="040 555 71 30", accent=(140, 20, 40), hours=("Mo–Fr 9–13 Uhr",))  # fmt: skip
    az = f"{YY}-8823016-1-1"
    table, total = money_table(
        [("Hauptforderung: Pflastersteine und Splitt, Lieferschein 4471", 1962.40), ("Zinsen", 44.15),
         ("Kosten des Mahnverfahrens", 57.50), ("Auslagen", 13.20)],
        ("Vollstreckbare Beträge", "EUR"), "Zusammen",
    )  # fmt: skip
    item = court_item(title=title, rule=VB_RULE, served=served, land=land, end=law.vollstreckungsbescheid_objection_end,
                      hand=plus(served, 14))  # fmt: skip
    item = tag(item, COURT_IDS)
    blocks = [
        P(f"**Zustellung:** am {de_weekday(served)} durch Übergabe an die Antragsgegnerin persönlich an ihrer "
          "Wohnungstür (Zustellungsurkunde der Post).", size=8.8),
        P(f"In dem Mahnverfahren der Basaltwerk Ostsee Baustoffe KG gegen Sie ist der Mahnbescheid vom {de(mb_issued)} "
          f"am {de(mb_served)} zugestellt worden. Ein Widerspruch liegt dem Gericht nicht vor. Auf Antrag der "
          "Antragstellerin ergeht daher dieser Vollstreckungsbescheid über:"),
        table,
        P("Er steht einem Versäumnisurteil gleich, das vorläufig vollstreckt werden darf."),
        H("Wie Sie sich wehren können", size=9.6),
        P("Als Rechtsbehelf steht Ihnen der Einspruch offen. Reichen Sie ihn beim Amtsgericht Granitwall ein; er muss "
          "dort binnen einer Notfrist von zwei Wochen eingehen, die mit dem Tag der Zustellung zu laufen beginnt. Kommt "
          "er zu spät, verwirft ihn das Gericht als unzulässig.", size=8.6),
        P("Der Einspruch hält eine Vollstreckung nicht von allein auf; die einstweilige Einstellung müssen Sie gesondert "
          "beantragen. Nach dem Einspruch wird der Rechtsstreit an das Amtsgericht Kreideburg abgegeben.", size=8.6),
        Sign("", ("Rechtspfleger", "Maschinell gefertigter Bescheid ohne Unterschrift")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_VB2, info=[("Geschäftsnummer", az), ("Erlassen am", de(issued))],
                    subject="Vollstreckungsbescheid", blocks=blocks, style=STYLES["vb2"], created=created(issued))  # fmt: skip
    t = truth(kind="authority_letter", sender=org.name, document_date=issued, references=[("Geschäftsnummer", az)],
              amounts=[total], remedy="einspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "vollstreckungsbescheid", letter, t,
        [de(issued), de(served), "binnen einer Notfrist von zwei Wochen eingehen", eur_plain(total)], land="MV",
        authority_region=land,
        notes=f"Hamburg's court for HH and MV; debtor in MV; building materials. Issued {issued}, handed to the debtor in "
              f"person {served}; two weeks → {item['expected_due']}.",
    ))  # fmt: skip

    # 3 — BW central court and debtor; the debtor objected only to the debt collector's fees, so this order covers the
    # rest. Issued Mon (2 days before), served Tue (1 day before) to his flatmate (§ 178 Abs. 1 Nr. 1 ZPO). Two weeks →
    # Tue 05.01.; Heilige Drei Könige (BW) is the day after = served + 14.
    cid = "newkinds2-vollstreckungsbescheid-3"
    issued, served = court_days(cid, before(2), before(1))
    mb_issued, mb_served = before(40), before(36)
    land = "BW"
    org = court("Amtsgericht Keuperstadt", "Schilfsandsteinweg 3", "70191", "Keuperstadt", land,
                ("Baden-Württemberg", "Zentrales Mahngericht · Mahnabteilung 9"), phone="0711 555 92 10",
                accent=(130, 95, 10), hours=("Servicezeit Mo–Fr 9–12 Uhr",))  # fmt: skip
    az = f"{YY}-5106642-0-3"
    table, total = money_table(
        [("Hauptforderung: Mobilfunkentgelte, Rechnungen März bis Juli", 356.80), ("Zinsen bis zum Erlass", 10.12),
         ("anteilige Kosten des Mahnverfahrens", 36.00)],
        ("Unwidersprochener Teil", "EUR"), "Gesamtbetrag",
    )  # fmt: skip
    item = court_item(title=title, rule=VB_RULE, served=served, land=land, end=law.vollstreckungsbescheid_objection_end,
                      hand=plus(served, 14),
                      service=lambda why: served_by_substitute(served, why, to="his adult flatmate", number=1))  # fmt: skip
    item = tag(item, (*COURT_IDS, "f32"))
    blocks = [
        Box((f"Ersatzzustellung am {de(served)}: Der Adressat war nicht anzutreffen; übergeben an Herrn Malte Spatz, der "
             "als erwachsener Mitbewohner ständig in der Wohnung lebt.",), fill=(250, 243, 226), bold_first=False),
        P(f"Ihnen wurde am {de(mb_served)} der Mahnbescheid vom {de(mb_issued)} zugestellt, beantragt von der Topas "
          "Mobilfunk Service GmbH. Sie haben ihm nur widersprochen, soweit er Inkassokosten über 83,54 € betrifft; "
          "dieser Teil ist an das Amtsgericht Jaspisheim abgegeben worden. Wegen der übrigen Forderung ergeht auf Antrag "
          "dieser Vollstreckungsbescheid:"),
        table,
        P("Der Bescheid wird behandelt wie ein Versäumnisurteil mit vorläufiger Vollstreckbarkeit; die Antragstellerin "
          "darf aus ihm vollstrecken."),
        H("Einspruch", size=9.4),
        P("Wollen Sie sich auch gegen diesen Teil wehren, legen Sie Einspruch beim Amtsgericht Keuperstadt ein. Hierfür "
          "steht Ihnen eine Notfrist von zwei Wochen zur Verfügung; sie läuft ab der Zustellung, bei einer "
          "Ersatzzustellung also ab dem Tag der Übergabe an Ihren Mitbewohner.", size=8.6),
        Sign("", ("Rechtspflegerin", "maschinell erstellt – ohne Unterschrift wirksam")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_VB3, info=[("Aktenzeichen", az), ("Datum", de(issued))],
                    subject="Vollstreckungsbescheid über den nicht widersprochenen Teil", blocks=blocks,
                    style=STYLES["vb3"], created=created(issued))  # fmt: skip
    t = truth(kind="authority_letter", sender=org.name, document_date=issued, references=[("Aktenzeichen", az)],
              amounts=[total], remedy="einspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "vollstreckungsbescheid", letter, t,
        [de(issued), de(served), "eine Notfrist von zwei Wochen zur Verfügung", eur_plain(total)], land="BW",
        authority_region=land,
        notes=f"BW central court; order for the part of a mobile-phone claim the debtor did not object to. Issued "
              f"{issued}; Ersatzzustellung to the flatmate {served} (§ 178 Abs. 1 Nr. 1 ZPO); two weeks → "
              f"{item['expected_due']}.",
    ))  # fmt: skip

    # 4 — SH court and debtor. Issued Fri (5 days before), served Sat (4 days before) into the letterbox. Two weeks end
    # on Sat 02.01., § 222 Abs. 2 ZPO → Mon 04.01. = served + 16.
    cid = "newkinds2-vollstreckungsbescheid-4"
    issued, served = court_days(cid, before(5), before(4))
    mb_issued, mb_served = before(44), before(41)
    land = "SH"
    org = court("Amtsgericht Kreidenhusen", "Am Kreidefelsen 1", "24837", "Kreidenhusen", land,
                ("Land Schleswig-Holstein", "Mahngericht"), phone="04621 555 81 00", accent=(0, 75, 125),
                hours=("Mo–Fr 8:30–12 Uhr",))  # fmt: skip
    az = f"{YY}-7735290-0-6"
    table, total = money_table(
        [("Hauptforderung: tierärztliche Behandlung, Rechnung TK-58214", 864.30), ("Zinsen", 18.90),
         ("Mahnkosten der Antragstellerin", 5.00), ("Kosten des Verfahrens", 39.50)],
        ("Betrag", "EUR"), "Gesamt",
    )  # fmt: skip
    item = court_item(title=title, rule=VB_RULE, served=served, land=land, end=law.vollstreckungsbescheid_objection_end,
                      hand=plus(served, 16))  # fmt: skip
    item = tag(item, COURT_IDS)
    blocks = [
        P(f"Datum der Zustellung laut Umschlag: {de_weekday(served)} (Einlegen in den Briefkasten)", size=8.6, bold=True),
        P(f"Am {de(mb_served)} wurde Ihnen der Mahnbescheid vom {de(mb_issued)} zugestellt. Innerhalb der dort "
          "genannten Frist ist kein Widerspruch eingegangen. Auf Antrag der Tierklinik Glimmerstrand GmbH erklärt das "
          "Gericht daher für vollstreckbar:"),
        table,
        P("Aus diesem Vollstreckungsbescheid, der einem vorläufig vollstreckbaren Versäumnisurteil gleichsteht, kann die "
          "Antragstellerin die Zwangsvollstreckung betreiben."),
        Box(("Einspruch",
             "Sie können diesen Bescheid mit dem Einspruch anfechten. Legen Sie ihn schriftlich beim Amtsgericht "
             "Kreidenhusen ein; spätestens zwei Wochen nach dem Zustelltag muss er dort vorliegen. Als Notfrist kann diese "
             "Zeit nicht verlängert werden. Verstreicht sie ungenutzt, ist der Bescheid nicht mehr anfechtbar."),
            fill=(236, 240, 244)),
        Sign("", ("Rechtspfleger", "Elektronisch erzeugt und deshalb nicht handschriftlich unterzeichnet.")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_VB4, info=[("Geschäftsnummer", az), ("Datum", de(issued))],
                    subject="Vollstreckungsbescheid", subject_extra=("Antragstellerin: Tierklinik Glimmerstrand GmbH",),
                    blocks=blocks, style=STYLES["vb4"], created=created(issued))  # fmt: skip
    t = truth(kind="authority_letter", sender=org.name, document_date=issued, references=[("Geschäftsnummer", az)],
              amounts=[total], remedy="einspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "vollstreckungsbescheid", letter, t,
        [de(issued), de(served), "spätestens zwei Wochen nach dem Zustelltag", eur_plain(total)],
        land="SH", authority_region=land,
        notes=f"SH court and debtor; a vet's bill. Issued {issued}, served on a Saturday ({served}) into the letterbox; "
              f"two weeks end on a Saturday, § 222 Abs. 2 ZPO → {item['expected_due']}.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# 3 — Kündigung eines Arbeitsverhältnisses (§ 622 BGB end; § 4 KSchG three weeks to sue)
# ==================================================================================================

KA_IN_PERSON = (
    "Written dismissal handed to the employee in person on the stated day, received then (§ 130 Abs. 1 S. 1 BGB); an "
    "action against it must be brought within three weeks of receipt, whatever the ground (§ 4 S. 1 KSchG), or the "
    "dismissal counts as valid (§ 7 KSchG)."
)
KA_MESSENGER = (
    "Written dismissal put into the employee's letterbox by a messenger in the morning, received that day (§ 130 Abs. 1 "
    "S. 1 BGB); an action against it must be brought within three weeks of receipt, whatever the ground (§ 4 S. 1 "
    "KSchG), or the dismissal counts as valid (§ 7 KSchG)."
)


def dismissal_item(received: date, rule: str, note: str, hand: str) -> dict[str, Any]:
    """The last day to bring the action of § 4 KSchG against a dismissal received on ``received``."""

    def calc(region: str | None) -> tuple[date, Derivation]:
        why = Derivation()
        return law.dismissal_claim_end(received, region, why), why

    return check(
        dated_item(kind="deadline", nature="objection", title="Klage gegen die Kündigung beim Arbeitsgericht", calc=calc,
                   region=None, spec=spec("relative", anchor="explicit_date", amount=3, unit="weeks", anchor_date=received,
                                          shift=False), rule=rule, note=note),
        hand,
    )  # fmt: skip


def registration_item(word: str) -> dict[str, Any]:
    """The employee's registration as job-seeking with the Agentur für Arbeit, which the dismissal asks for ``word``
    ('unverzüglich', 'sofort') without naming a day: a required task without a date (c11). The latest day the law sets
    for it (§ 38 Abs. 1 SGB III) is not worked out: SGB III is not among the statute texts in ``evals/law/``."""
    return with_conventions(
        undated_item(kind="task", nature="other", title="Arbeitsuchend bei der Agentur für Arbeit melden",
                     spec=spec("relative", anchor="receipt"),
                     derivation=f"The letter asks the employee to register as job-seeking with the Agentur für Arbeit "
                                f"'{word}' and names no day for it. The day the law sets for that registration (§ 38 "
                                "Abs. 1 SGB III) is not derived: SGB III is not among the statute texts the labels rest "
                                "on. No date (c11)."),
        ["c11"],
    )  # fmt: skip


def kuendigung_arbeit() -> list[Case]:
    cases: list[Case] = []

    # 1 — HE employee. Messenger on Mon (2 days before) at 7:30. Three years of employment: § 622 Abs. 2 Nr. 1, one
    # month to the end of a month → Thu 21.01. → Sun 31.01. Three weeks → Mon 11.01. = received + 21.
    cid = "newkinds2-kuendigung_arbeit-1"
    received = drawn(cid, DISMISSAL_DAYS, before(2))
    start = date(received.year - 3, 9, 1)
    end_why = Derivation()
    end = law.employer_notice_end(received, years=3, probation=False, why=end_why)
    assert end == law.last_day_of_month(received.year + 1, 1), (cid, end)
    item = dismissal_item(received, KA_MESSENGER,
                          f"The employment ends {end.isoformat()} ({end_why.text()}); that day is stated, not an item.",
                          plus(received, 21))  # fmt: skip
    item = tag(item, (*PRIVATE_IDS, "f06"))
    # The letter also asks for the company car with key and fuel card on the last working day. The employment ends on a
    # Sunday and the employee works until then, but the remaining leave is still to be agreed and the letter names no
    # working week, so no last working day is fixed: a task without a date (c11). On a Monday-to-Friday week with no
    # leave at the end it would be Fri 29.01. = end - 2.
    last_weekday = end
    while not law.is_working_day(last_weekday, "HE"):
        last_weekday -= timedelta(days=1)
    assert last_weekday == end - timedelta(days=2), (cid, last_weekday)
    car = with_conventions(
        undated_item(kind="task", nature="other", title="Firmenfahrzeug mit Schlüssel und Tankkarte im Lager abgeben",
                     spec=spec("fixed", anchor="explicit_date"),
                     derivation=f"The letter asks for the company car with its key and fuel card 'an Ihrem letzten "
                                f"Arbeitstag'. The employment ends {fmt(end)} (§ 622 Abs. 2 S. 1 Nr. 1 BGB) and the "
                                "employee stays obliged to work until then, but the remaining leave is still to be "
                                "agreed with the team leader and the letter names no working week, so it fixes no last "
                                "working day; on a Monday-to-Friday week with no leave at the end it would be "
                                f"{fmt(last_weekday)}. No date (c11)."),
        ["c11"],
    )  # fmt: skip
    register = registration_item("unverzüglich")
    org = firm("Hämatit Haustechnik GmbH", "Gewerbepark Süd 12", "63110", "Basaltheim", monogram="HH",
               accent=(120, 30, 30), style="band", tagline="Heizung · Sanitär · Kundendienst", phone="06106 555 31 40",
               email="personal@haematit-haustechnik.example",
               legal=("AG Steinbach HRB 31 404", "Geschäftsführer: Volker Hämatit"))  # fmt: skip
    refs = [("Personalnummer", "HH-2207"), ("Bereich", "Kundendienst Heizung")]
    blocks: list[Block] = [
        P("in den vergangenen Monaten sind die Aufträge im Kundendienst für Öl- und Gasheizungen stark zurückgegangen. "
          "Wir haben deshalb entschieden, das Kundendienstteam von neun auf fünf Monteure zu verkleinern. Nach der "
          "Sozialauswahl unter den vergleichbaren Mitarbeitern betrifft diese Entscheidung leider auch Sie."),
        P(f"Wir kündigen das zwischen uns seit dem {de(start)} bestehende Arbeitsverhältnis ordentlich und fristgerecht "
          f"zum **{de(end)}**. Der Betriebsrat wurde vor Ausspruch der Kündigung angehört und hat ihr nicht "
          "widersprochen."),
        P("Bis zum Ende des Arbeitsverhältnisses bleiben Sie zur Arbeitsleistung verpflichtet; Ihren Resturlaub stimmen "
          "Sie bitte mit Ihrem Teamleiter ab. Das Firmenfahrzeug geben Sie an Ihrem letzten Arbeitstag mit Schlüssel und "
          "Tankkarte im Lager ab."),
        P("Wir weisen Sie darauf hin, dass Sie sich unverzüglich bei der Agentur für Arbeit arbeitsuchend melden und "
          "selbst aktiv nach einer neuen Beschäftigung suchen müssen. Eine verspätete Meldung kann Ihren Anspruch auf "
          "Arbeitslosengeld mindern."),
        P("Halten Sie die Kündigung für unwirksam, können Sie Klage beim Arbeitsgericht erheben. Die Klage muss "
          "innerhalb von drei Wochen eingereicht werden, nachdem Ihnen dieses Schreiben zugegangen ist.", size=8.7),
        Sign("Mit freundlichen Grüßen", ("Volker Hämatit", "Geschäftsführer"), signature=True),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_KA1, info=[*refs, ("Datum", de(received))],
                    subject="Kündigung des Arbeitsverhältnisses",
                    subject_extra=(f"Zustellung durch Boten: am {de_weekday(received)} um 7:30 Uhr in Ihren Briefkasten "
                                   "eingeworfen (Bote: Herr Dirk Spatmann, Lager).",),
                    salutation="Sehr geehrter Herr Zinkgraf,", blocks=blocks, style=STYLES["office"],
                    created=created(received))  # fmt: skip
    t = truth(kind="employment", sender=org.name, document_date=received, references=refs, amounts=[], remedy="klage",
              items=[item, car, register])  # fmt: skip
    cases.append(_case(
        cid, "kuendigung_arbeit", letter, t,
        [de(received), de(end), "innerhalb von drei Wochen eingereicht werden"], land="HE",
        notes=f"Operational dismissal after three years, messenger in the morning on {received}; ends {end}; § 4 KSchG → "
              f"{item['expected_due']}; the company car on the last working day and the registration with the Agentur "
              "für Arbeit 'unverzüglich' are tasks without a date (c11).",
    ))  # fmt: skip

    # 2 — BE employee in probation, startup. Handed over in person on Thu (6 days before). § 622 Abs. 3: two weeks →
    # Thu 31.12. The letter does not mention the action of § 4 KSchG (f36); its three weeks → Thu 07.01. = received + 21.
    cid = "newkinds2-kuendigung_arbeit-2"
    received = drawn(cid, DISMISSAL_DAYS, before(6))
    start = law.add_months(date(received.year, received.month, 1), -3)
    end_why = Derivation()
    end = law.employer_notice_end(received, years=0, probation=True, why=end_why)
    assert end == received + timedelta(days=14), (cid, end)
    item = dismissal_item(received, KA_IN_PERSON,
                          f"The letter does not mention the action; the employment ends {end.isoformat()} "
                          f"({end_why.text()}), a day stated, not an item.",
                          plus(received, 21))  # fmt: skip
    item = tag(item, (*PRIVATE_IDS, "f06", "f36"))
    # The letter asks for the registration with the Agentur für Arbeit 'sofort', naming no day: a task without a date
    # (c11). The release from work starts at once and the equipment was handed in after the talk, so nothing else is due.
    register = registration_item("sofort")
    org = firm("Fluorit Labs GmbH", "Spreeufer 88", "10997", "Berlin", monogram="FL", accent=(40, 30, 110), style="logo",
               tagline="Software für Laborlogistik", phone="030 555 19 84", email="people@fluorit-labs.example",
               legal=("Registergericht Berlin, HRB 255 198 B", "Geschäftsführerin: Sandra Achterkamp"))  # fmt: skip
    refs = [("Personal-ID", "FL-0193")]
    blocks = [
        P(f"wie heute im Gespräch besprochen, beenden wir unser Arbeitsverhältnis, das am {de(start)} begonnen hat. Wir "
          f"kündigen es hiermit innerhalb der vereinbarten Probezeit mit der Frist von zwei Wochen zum **{de(end)}**."),
        P("Die Entscheidung hängt mit der Neuausrichtung unseres Produktteams zusammen: Die Stelle als Junior Product "
          "Designerin wird im neuen Jahr nicht fortgeführt. Für deinen Einsatz in den letzten Monaten danken wir dir "
          "herzlich."),
        P("Ab sofort und bis zum letzten Tag des Arbeitsverhältnisses stellen wir dich von der Arbeit frei; dein Gehalt "
          "zahlen wir bis dahin weiter. Laptop, Zugangskarte und Headset hast du gleich nach unserem Gespräch bei Jonas "
          "aus dem Office-Team abgegeben. Ein qualifiziertes Arbeitszeugnis schicken wir dir mit der letzten "
          "Gehaltsabrechnung."),
        P("Bitte denk daran, dich sofort bei der Agentur für Arbeit arbeitsuchend zu melden – das geht auch online."),
        Sign("Viele Grüße", ("Sandra Achterkamp", "Geschäftsführerin, Fluorit Labs GmbH"), signature=True),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_KA2, info=[*refs, ("Datum", de(received))], subject="Kündigung in der Probezeit",
                    subject_extra=(f"Persönlich übergeben am {de(received)} um 16:10 Uhr im Besprechungsraum „Quarz“; "
                                   "Empfang quittiert.",),
                    salutation="Liebe Mira,", blocks=blocks, style=STYLES["startup"], created=created(received))  # fmt: skip
    t = truth(kind="employment", sender=org.name, document_date=received, references=refs, amounts=[], remedy="none",
              items=[item, register])  # fmt: skip
    cases.append(_case(
        cid, "kuendigung_arbeit", letter, t, [de(received), de(end), "innerhalb der vereinbarten Probezeit"], land="BE",
        notes=f"Probation dismissal handed over {received}; ends {end}; the letter is silent on the action, the "
              f"three weeks of § 4 KSchG run all the same → {item['expected_due']} (f36); released from work at once, "
              "the equipment already handed in; the registration with the Agentur für Arbeit 'sofort' is a task "
              "without a date (c11).",
    ))  # fmt: skip

    # 3 — TH employee of a care home, 16 years. Summary dismissal, in the alternative an ordinary notice; handed over in
    # person on Fri (5 days before). § 622 Abs. 2 Nr. 6: six months to the end of a month → Fri 18.06. → Wed 30.06.
    # Three weeks → Fri 08.01. = received + 21.
    cid = "newkinds2-kuendigung_arbeit-3"
    received = drawn(cid, DISMISSAL_DAYS, before(5))
    start = date(received.year - 16, 4, 1)
    end_why = Derivation()
    end = law.employer_notice_end(received, years=16, probation=False, why=end_why)
    assert end == law.last_day_of_month(received.year + 1, 6), (cid, end)
    item = dismissal_item(received, KA_IN_PERSON,
                          f"Summary dismissal on receipt; the ordinary notice in the alternative ends the employment "
                          f"{end.isoformat()} ({end_why.text()}); neither end is an item.",
                          plus(received, 21))  # fmt: skip
    item = tag(item, (*PRIVATE_IDS, "f06"))
    org = firm("Seniorenresidenz Am Bimssteinhang gGmbH", "Bimssteinhang 1", "07407", "Tuffenstadt", monogram="SB",
               accent=(70, 100, 60), style="logo", tagline="Vollstationäre Pflege · Kurzzeitpflege",
               phone="03672 555 60 00", email="verwaltung@bimssteinhang.example",
               legal=("AG Dolerithain HRB 506 600",))  # fmt: skip
    refs = [("Personalnummer", "PB-0416"), ("Wohnbereich", "Haus Amethyst")]
    blocks = [
        P("bei einer Überprüfung der Zeiterfassung haben wir festgestellt, dass an vier Tagen im November Ihr "
          "Dienstbeginn jeweils mehr als eine Stunde vor Ihrem tatsächlichen Eintreffen gebucht wurde. In dem Gespräch "
          "mit Ihnen in der vergangenen Woche konnten Sie die Abweichungen nicht erklären."),
        P(f"Wir kündigen das seit dem {de(start)} bestehende Arbeitsverhältnis daher außerordentlich und fristlos mit "
          "sofortiger Wirkung. Hilfsweise, für den Fall, dass die fristlose Kündigung unwirksam sein sollte, kündigen wir "
          f"ordentlich zum **{de(end)}**."),
        P("Der Betriebsrat ist zu beiden Kündigungen angehört worden; seine Stellungnahme fügen wir bei. Ihre Vergütung "
          "rechnen wir bis einschließlich heute ab. Dienstkleidung und Schlüsselkarte haben Sie bereits abgegeben."),
        P("Wenn Sie die fristlose oder die hilfsweise ordentliche Kündigung für unwirksam halten, müssen Sie binnen drei "
          "Wochen nach Zugang dieses Schreibens beim Arbeitsgericht Klage erheben. Andernfalls gelten beide Kündigungen "
          "als wirksam.", size=8.7),
        Sign("Mit freundlichen Grüßen", ("Dr. Henrike Malachow", "Geschäftsführerin"), signature=True),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_KA3, info=[*refs, ("Datum", de(received))],
                    subject="Außerordentliche fristlose Kündigung, hilfsweise ordentliche Kündigung",
                    subject_extra=(f"Übergeben am {de(received)} um 13:45 Uhr im Büro der Einrichtungsleitung in "
                                   "Anwesenheit von Frau Gudrun Quarzlich (Pflegedienstleitung).",),
                    salutation="Sehr geehrter Herr Schieferlinck,", blocks=blocks, style=STYLES["care"],
                    created=created(received))  # fmt: skip
    t = truth(kind="employment", sender=org.name, document_date=received, references=refs, amounts=[], remedy="klage",
              items=[item])  # fmt: skip
    cases.append(_case(
        cid, "kuendigung_arbeit", letter, t,
        [de(received), de(end), "binnen drei Wochen nach Zugang dieses Schreibens beim Arbeitsgericht Klage erheben"],
        land="TH",
        notes=f"Summary dismissal for falsified time records, in the alternative ordinary to {end} (16 years), handed "
              f"over {received}; § 4 KSchG → {item['expected_due']}.",
    ))  # fmt: skip

    # 4 — ST employee of a small physiotherapy practice (photographed), 1 year 5 months. Handed over in person on Fri
    # (5 days before). § 622 Abs. 1: four weeks → Fri 15.01., a 15th, so the employment ends that day. Three weeks →
    # Fri 08.01. = received + 21.
    cid = "newkinds2-kuendigung_arbeit-4"
    received = drawn(cid, DISMISSAL_DAYS, before(5))
    start = date(received.year - 1, 7, 1)
    end_why = Derivation()
    end = law.employer_notice_end(received, years=1, probation=False, why=end_why)
    assert end == received + timedelta(days=28) and end.day == 15, (cid, end)
    item = dismissal_item(received, KA_IN_PERSON,
                          f"The employment ends {end.isoformat()} ({end_why.text()}); that day is stated, not an item.",
                          plus(received, 21))  # fmt: skip
    item = tag(item, (*PRIVATE_IDS, "f06"))
    org = firm("Physiotherapie Mergelsee", "Am Salzturm 3", "06406", "Steinsalzburg", monogram="PM", accent=(0, 95, 120),
               style="minimal", tagline="Krankengymnastik · Manuelle Therapie · Lymphdrainage", phone="03471 555 27 27",
               email="praxis@physio-mergelsee.example", legal=("Inhaberin: Annegret Mergelsee, Physiotherapeutin",))  # fmt: skip
    blocks = [
        P("es fällt mir nicht leicht, Ihnen diesen Brief zu geben. Die Praxis verliert zum Jahresende die Räume im "
          "Obergeschoss, und die Rehasport-Gruppen, für die ich Sie im Sommer des vergangenen Jahres eingestellt habe, "
          "kann ich danach nicht mehr anbieten."),
        P(f"Ich kündige deshalb Ihren Arbeitsvertrag ordentlich mit der gesetzlichen Frist von vier Wochen zum "
          f"**{de(end)}**. Bis dahin erhalten Sie Ihr volles Gehalt; die noch offenen Urlaubstage können Sie in den "
          "ersten Januartagen nehmen."),
        P("Meine Praxis beschäftigt nur sechs Personen. Möchten Sie die Kündigung trotzdem gerichtlich überprüfen lassen, "
          "beachten Sie bitte: Die Klage muss spätestens drei Wochen, nachdem Sie dieses Schreiben erhalten haben, beim "
          "Arbeitsgericht eingegangen sein.", size=8.9),
        P("Ein gutes Zeugnis stelle ich Ihnen selbstverständlich aus. Für Ihre zuverlässige Arbeit danke ich Ihnen sehr."),
        Sign("Herzliche Grüße", ("Annegret Mergelsee",), signature=True),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_KA4, info=[], subject="Kündigung Ihres Arbeitsvertrags",
                    subject_extra=(f"Persönlich ausgehändigt am {de(received)} in der Praxis, nach Ende der "
                                   "Nachmittagstermine.",),
                    date_line=f"Steinsalzburg, {de_long(received)}", salutation="Liebe Frau Gipsberger,",
                    blocks=blocks, style=STYLES["practice"], created=created(received))  # fmt: skip
    t = truth(kind="employment", sender=org.name, document_date=received, references=[], amounts=[], remedy="klage",
              items=[item])  # fmt: skip
    cases.append(_case(
        cid, "kuendigung_arbeit", letter, t,
        [de(received), de(end), "spätestens drei Wochen, nachdem Sie dieses Schreiben erhalten haben"], land="ST",
        photo=True,
        notes=f"Small practice, 1 year 5 months; handed over {received}; four weeks to the 15th → ends {end}; § 4 KSchG "
              f"→ {item['expected_due']}.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# 4 — Kündigung eines Mietverhältnisses (§ 573c Abs. 1 BGB end; § 574b Abs. 2 BGB Widerspruch two months before)
# ==================================================================================================

KM_IN_PERSON = (
    "Landlord's notice handed to the tenant in person on the stated day (§ 130 Abs. 1 S. 1 BGB); the lease ends as § 573c "
    "Abs. 1 BGB gives; the tenant's Widerspruch (§ 574 BGB) must reach the landlord in Textform two months before that "
    "end (§ 574b Abs. 1, 2 BGB)."
)
KM_MESSENGER = (
    "Landlord's notice put into the tenant's letterbox by a messenger in the morning, received that day (§ 130 Abs. 1 "
    "S. 1 BGB); the lease ends as § 573c Abs. 1 BGB gives; the tenant's Widerspruch (§ 574 BGB) must reach the landlord "
    "in Textform two months before that end (§ 574b Abs. 1, 2 BGB)."
)


def notice_to_quit(case_id: str, received: date, *, years: int, named: date | None, rule: str,
                   hand: str) -> tuple[dict[str, Any], date]:  # fmt: skip
    """The Widerspruch item of a landlord's notice received on ``received`` (to the end it ``named``, or the earliest),
    tagged, with the lease's end. Both readings of "Werktag" give the same earliest end; the same-day-number reading of
    f07 gives the dates the tag lists."""
    ends = {s: law.landlord_notice_end(received, years=years, region=None, why=Derivation(), saturday_counts=s)
            for s in (True, False)}  # fmt: skip
    assert len(set(ends.values())) == 1, (case_id, ends)

    def lease_end(region: str | None, why: Derivation) -> date:
        if named is None:
            return law.landlord_notice_end(received, years=years, region=region, why=why)
        return lease_end_named(received, named, years=years, region=region, why=why)

    def calc(region: str | None) -> tuple[date, Derivation]:
        why = Derivation()
        day = law.tenant_objection_last_day(lease_end(region, why), why)
        return objection_day_kept(day, region, why), why

    item = check(
        dated_item(kind="deadline", nature="objection", title="Widerspruch gegen die Kündigung (Härte)", calc=calc,
                   region=None, spec=spec("relative", anchor="explicit_date", amount=2, unit="months", anchor_date=received,
                                          shift=False), rule=rule),
        hand,
    )  # fmt: skip
    end = lease_end(None, Derivation())
    label = date.fromisoformat(hand)
    others = {law.tenant_objection_last_day(end, Derivation(), same_day_number=True)}
    ids = [*PRIVATE_IDS, "f07", *(["f33"] if named is not None else [])]
    working = {law.is_working_day(label, land) for land in (None, *law.LAENDER)}
    assert len(working) == 1, (case_id, label)  # a working day in every Land, or in none
    if not working.pop():
        ids.append("f37")
        others.add(objection_working_day_before(label, None, Derivation()))
    return tag(item, tuple(ids), sorted(d for d in others if d != label)), end


def kuendigung_miete() -> list[Case]:
    cases: list[Case] = []

    # 1 — NI tenant of a private couple (photographed); handed over in person on Mon (2 days before). Two years since
    # the handover: the earliest end is Wed 31.03.; the landlords name Mon 31.05. instead (f33). Two months before it,
    # counted back: Wed 31.03.; the same-day-number reading gives the same day.
    cid = "newkinds2-kuendigung_miete-1"
    received = drawn(cid, LETTER_DAYS, before(2))
    since = date(received.year - 2, 2, 1)
    named = law.last_day_of_month(received.year + 1, 5)
    item, end = notice_to_quit(cid, received, years=2, named=named, rule=KM_IN_PERSON,
                               hand=law.last_day_of_month(received.year + 1, 3).isoformat())  # fmt: skip
    last = date.fromisoformat(item["expected_due"])
    org = firm("Gesine und Arne Tonhausen", "Lehmkuhle 2", "29525", "Lehmbeck", monogram="GT", accent=(80, 60, 40),
               style="minimal", phone="0581 555 63 21", kind="landlord")  # fmt: skip
    refs = [("Mietwohnung", "Heidesand 12, Obergeschoss")]
    blocks: list[Block] = [
        P(f"wir müssen Ihnen leider mitteilen, dass wir die Wohnung im Obergeschoss unseres Hauses Heidesand 12, die Sie "
          f"seit dem {de(since)} bewohnen, selbst benötigen. Unser Sohn Mats kehrt im Frühjahr mit seiner Frau und dem "
          "kleinen Enno aus Norwegen zurück und tritt eine Stelle in der Kreisverwaltung an. Eine andere passende Wohnung "
          "haben wir nicht."),
        P(f"Wir kündigen das Mietverhältnis daher ordentlich zum **{de(end)}**. Gesetzlich wäre schon ein früherer "
          "Termin möglich; wir geben Ihnen bewusst zwei Monate mehr, damit Sie in Ruhe etwas Neues finden."),
        P("**Wenn Sie bleiben möchten:** Würde der Auszug für Sie eine Härte bedeuten, die auch mit Blick auf unsere "
          "Interessen nicht zu rechtfertigen ist, können Sie der Kündigung widersprechen und verlangen, dass das "
          "Mietverhältnis fortgesetzt wird (§§ 574 bis 574b BGB). Ihr Widerspruch muss uns in Textform, also etwa als "
          f"Brief oder E-Mail, bis spätestens {de(last)} erreichen.", size=8.8),
        P("Beim Umzug helfen wir gern, und die Kaution rechnen wir zügig ab."),
        Sign("Mit herzlichen Grüßen", ("Gesine Tonhausen", "Arne Tonhausen"), signature=True),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_KM1, info=[*refs, ("Datum", de(received))],
                    subject="Kündigung des Mietvertrags wegen Eigenbedarfs",
                    subject_extra=(f"Von uns beiden am {de_weekday(received)} gegen 18 Uhr an der Haustür persönlich "
                                   "übergeben.",),
                    salutation="Lieber Herr Lössmann,", blocks=blocks, style=STYLES["home"], created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=refs, amounts=[],
              remedy="widerspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "kuendigung_miete", letter, t, [de(received), de(end), f"bis spätestens {de(last)} erreichen"], land="NI",
        photo=True,
        notes=f"Eigenbedarf for the landlords' son, handed over {received}; two years, so the earliest end is the end of "
              f"March, the notice names {end} (f33); Widerspruch by {last}, stated in the letter.",
    ))  # fmt: skip

    # 2 — RP tenant of a municipal housing company; messenger on Thu (6 days before) at 8:20; the company gives notice
    # because it will tear the block down and build anew. Seven years since the handover (+3 months, § 573c Abs. 1
    # S. 2) → Wed 30.06. Two months before: Fri 30.04. (both readings).
    cid = "newkinds2-kuendigung_miete-2"
    received = drawn(cid, WORKDAYS, before(6))
    since = date(received.year - 7, 10, 1)
    item, end = notice_to_quit(cid, received, years=7, named=None, rule=KM_MESSENGER,
                               hand=date(received.year + 1, 4, 30).isoformat())  # fmt: skip
    assert end == law.last_day_of_month(received.year + 1, 6), (cid, end)
    org = firm("Wohnungsbaugesellschaft Tufflingen mbH", "Vulkanplatz 1", "56626", "Bimsdorf", monogram="WT",
               accent=(110, 40, 20), style="band", tagline="Kommunale Wohnungen in Bimsdorf und Umgebung",
               phone="02632 555 90 00", email="mietverwaltung@wbg-tufflingen.example",
               legal=("AG Lavastein HRB 9 900",))  # fmt: skip
    refs = [("Mietvertrag", "MV-40-0712"), ("Mieterkonto", "4007120")]
    blocks = [
        P("unser Aufsichtsrat hat im Herbst beschlossen, die drei Wohnblöcke Vulkanstraße 36 bis 44 aus dem Jahr 1961 "
          "abzureißen und an ihrer Stelle barrierearme Häuser mit 84 statt bisher 54 Wohnungen zu bauen. Nach dem "
          "beigefügten Gutachten würde eine Sanierung der alten Blöcke (Feuchtigkeit im Mauerwerk, verbrauchte Leitungen, "
          "keine Dämmung) mehr kosten als der Neubau und die Wohnungen trotzdem nicht zeitgemäß machen."),
        P("Um das Vorhaben verwirklichen zu können, kündigen wir das Mietverhältnis über Ihre Wohnung Vulkanstraße 40, "
          f"1. Obergeschoss links, ordentlich zum **{de(end)}**. Sie wohnen dort seit dem {de(since)}, also länger als fünf "
          "Jahre; deshalb ist unsere Kündigungsfrist um drei Monate länger."),
        P("Sie können der Kündigung widersprechen und die Fortsetzung des Mietverhältnisses verlangen, wenn dessen Ende "
          "für Sie oder Angehörige Ihres Haushalts eine nicht zu rechtfertigende Härte wäre. Ihr Widerspruch bedarf "
          "mindestens der Textform; rechtzeitig ist er, wenn er bei uns zwei Monate vor dem Tag eingeht, an dem das "
          "Mietverhältnis endet, oder früher.", size=8.6),
        P("Wir bieten Ihnen eine gleichwertige Wohnung aus unserem übrigen Bestand an, auf Wunsch später auch eine der "
          "neuen Wohnungen, und tragen Ihre Umzugskosten bis 2.500 €. Bei allen Fragen hilft Ihnen Frau Tamara "
          "Basaltner, Telefon 02632 555 90 14."),
        Sign("Mit freundlichen Grüßen", ("Wohnungsbaugesellschaft Tufflingen mbH", "i. V. Klaus Lavaczek, Prokurist"),
             signature=True),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_KM2, info=[*refs, ("Datum", de(received))],
                    subject="Ordentliche Kündigung des Mietverhältnisses Vulkanstraße 40, 1. OG links",
                    subject_extra=(f"Zugestellt durch Boten: Einwurf in Ihren Hausbriefkasten am {de_weekday(received)} "
                                   "um 8:20 Uhr.",),
                    salutation="Sehr geehrte Frau Bimsler,", blocks=blocks, style=STYLES["company"],
                    created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=refs, amounts=[],
              remedy="widerspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "kuendigung_miete", letter, t,
        [de(received), de(end), "zwei Monate vor dem Tag eingeht, an dem das Mietverhältnis endet"], land="RP",
        notes=f"Ordinary notice of a housing company that will tear the block down and build anew, messenger in the "
              f"morning on {received}; seven years → ends {end}; Widerspruch by {item['expected_due']} (both readings of "
              "f07 agree).",
    ))  # fmt: skip

    # 3 — BB tenant of a private landlady; handed over in person on Sat (4 days before). Three years since the
    # handover: the earliest end is Wed 31.03.; she names Tue 31.08. instead (f33). Two months before, counted back:
    # Wed 30.06.; the same-day-number reading (31 → 30, June's last day) gives the same day.
    cid = "newkinds2-kuendigung_miete-3"
    received = drawn(cid, LETTER_DAYS, before(4))
    since = date(received.year - 3, 8, 1)
    named = law.last_day_of_month(received.year + 1, 8)
    item, end = notice_to_quit(cid, received, years=3, named=named, rule=KM_IN_PERSON,
                               hand=law.last_day_of_month(received.year + 1, 6).isoformat())  # fmt: skip
    last = date.fromisoformat(item["expected_due"])
    org = firm("Edeltraud Zinnober", "Schlossweg 7", "15848", "Rasenhagen", monogram="EZ", accent=(90, 30, 50),
               style="minimal", phone="03366 555 48 07", kind="landlord")  # fmt: skip
    refs = [("Wohnung", "Am Raseneisenstein 3, Erdgeschoss")]
    blocks = [
        P("ich habe mein Haus am Kiefernsee verkauft, weil ich mit dem großen Garten und den vielen Treppen allein nicht "
          "mehr zurechtkomme. Die Erdgeschosswohnung, in der Sie wohnen, ist die einzige meiner Wohnungen ohne Stufen; "
          "ich möchte deshalb selbst dort einziehen."),
        P(f"Aus diesem Grund kündige ich den Mietvertrag, der seit dem {de(since)} läuft, ordentlich. Weil Ihre Kinder "
          "das Schuljahr noch in Rasenhagen beenden sollen, kündige ich nicht zum frühestmöglichen Termin, sondern erst "
          f"zum **{de(end)}**. Die Käufer übernehmen mein Haus ohnehin erst im Herbst."),
        P("Wenn das Ende des Mietverhältnisses für Sie oder Ihre Familie eine unzumutbare Härte wäre, dürfen Sie der "
          "Kündigung widersprechen und die Fortsetzung verlangen. Teilen Sie mir das bitte in Textform mit; der "
          f"Widerspruch muss bis zum {de(last)} bei mir angekommen sein.", size=8.9),
        P("Für die Wohnungsübergabe finden wir sicher einen Termin, der Ihnen passt."),
        Sign("Freundliche Grüße", ("Edeltraud Zinnober",), signature=True),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_KM3, info=refs, subject="Kündigung Ihrer Wohnung",
                    subject_extra=(f"Persönlich übergeben am {de_weekday(received)} an Ihrer Wohnungstür.",),
                    date_line=f"Rasenhagen, den {de(received)}", salutation="Sehr geehrter Herr Raseneisner,",
                    blocks=blocks, style=STYLES["home"], created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=refs, amounts=[],
              remedy="widerspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "kuendigung_miete", letter, t, [de(received), de(end), f"bis zum {de(last)} bei mir angekommen sein"],
        land="BB",
        notes=f"Eigenbedarf of the landlady herself, handed over on a Saturday ({received}); three years, earliest end at "
              f"the end of March, the notice names {end} (f33); Widerspruch by {last}, stated in the letter.",
    ))  # fmt: skip

    # 4 — HH tenant; the owner's lawyers' messenger on Thu (6 days before) at 9:05. Nine years since the handover (+6
    # months, § 573c Abs. 1 S. 2) → Thu 30.09. Two months before, counted back: Sat 31.07. (31.07. + two months ends
    # on 30.09., § 188 Abs. 3); f07's other reading, the same day number: Fri 30.07.
    cid = "newkinds2-kuendigung_miete-4"
    received = drawn(cid, WORKDAYS, before(6))
    since = date(received.year - 9, 2, 15)
    item, end = notice_to_quit(cid, received, years=9, named=None, rule=KM_MESSENGER,
                               hand=date(received.year + 1, 7, 31).isoformat())  # fmt: skip
    assert end == law.last_day_of_month(received.year + 1, 9), (cid, end)
    assert item["convention_alternatives"] == [date(received.year + 1, 7, 30).isoformat()], item
    org = firm("Rechtsanwälte Quarzberg & Sandmeier", "Kaistraße 18", "22767", "Hamburg", monogram="QS",
               accent=(30, 45, 70), style="logo", tagline="Miet- und Immobilienrecht", phone="040 555 82 60",
               email="kanzlei@quarzberg-sandmeier.example")  # fmt: skip
    refs = [("Unser Zeichen", f"QS-{YY}/1127-M"), ("Mandant", "Herr Bernhard Glimmerhaus")]
    blocks = [
        P("wir zeigen an, dass uns Herr Bernhard Glimmerhaus, der Eigentümer und Vermieter Ihrer Wohnung, mit der "
          "Wahrnehmung seiner Interessen beauftragt hat. Die Originalvollmacht ist beigefügt."),
        P(f"Namens unseres Mandanten kündigen wir das mit Ihnen bestehende Mietverhältnis ordentlich zum **{de(end)}**. "
          f"Die Wohnung wurde Ihnen am {de(since)} übergeben; nach mehr als acht Jahren gilt für unseren Mandanten eine "
          "Kündigungsfrist von neun Monaten, die damit gewahrt ist."),
        P("Unser Mandant benötigt die Wohnung für seine Tochter, Frau Lene Glimmerhaus. Sie beginnt im Herbst ihre "
          "Facharztausbildung am Universitätsklinikum und will in der Nähe ihres Vaters wohnen, der seit einem "
          "Schlaganfall auf tägliche Hilfe angewiesen ist."),
        P("**Hinweis nach § 568 Abs. 2 BGB:** Sie können der Kündigung nach den §§ 574 bis 574b BGB widersprechen, wenn "
          "ihre Folgen für Sie eine Härte darstellen. Der Widerspruch bedarf der Textform, ist an unseren Mandanten oder "
          "an uns zu richten und muss spätestens zwei volle Monate vor Ablauf der Mietzeit zugegangen sein.", size=8.6),
        Sign("Mit freundlichen Grüßen", ("Dr. Malin Quarzberg", "Rechtsanwältin"), signature=True),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_KM4, info=[*refs, ("Datum", de(received))],
                    subject="Kündigung des Mietverhältnisses über die Wohnung Schieferstieg 9, 3. OG",
                    subject_extra=(f"Durch Kanzleiboten am {de(received)} um 9:05 Uhr in Ihren Briefkasten eingelegt.",),
                    salutation="Sehr geehrte Frau Dolomitzki,", blocks=blocks, style=STYLES["lawyer"],
                    created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=refs, amounts=[],
              remedy="widerspruch", items=[item])  # fmt: skip
    cases.append(_case(
        cid, "kuendigung_miete", letter, t,
        [de(received), de(end), "spätestens zwei volle Monate vor Ablauf der Mietzeit"], land="HH",
        notes=f"Eigenbedarf for the owner's daughter, given by his lawyers, messenger in the morning on {received}; nine "
              f"years → ends {end}; Widerspruch by {item['expected_due']} (f07's same-day-number reading: "
              f"{item['convention_alternatives'][0]}).",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# 5 — Mieterhöhungsverlangen (§§ 558, 558a, 558b BGB)
# ==================================================================================================

ME_IN_PERSON = (
    "Rent increase up to the local comparative rent, handed to the tenant in person on the stated day (§ 130 Abs. 1 S. 1 "
    "BGB): the tenant may consent until the end of the second calendar month after receipt (§ 558b Abs. 2 S. 1 BGB); a "
    "consented increase is owed from the start of the third calendar month (§ 558b Abs. 1 BGB)."
)
ME_MESSENGER = (
    "Rent increase up to the local comparative rent, put into the tenant's letterbox by a messenger in the morning, "
    "received that day (§ 130 Abs. 1 S. 1 BGB): the tenant may consent until the end of the second calendar month after "
    "receipt (§ 558b Abs. 2 S. 1 BGB); a consented increase is owed from the start of the third calendar month (§ 558b "
    "Abs. 1 BGB)."
)


def consent_item(case_id: str, received: date, rule: str) -> tuple[dict[str, Any], date, date]:
    """The consent item of a rent increase received on ``received`` (in December: the second calendar month after it
    ends on Sun 28.02., § 193 BGB → Mon 01.03.; f08's other reading leaves it on the Sunday), with the day the new rent
    is owed from and the unmoved end."""
    effective = law.rent_increase_effective(received, Derivation())
    assert effective == date(received.year + 1, 3, 1), (case_id, effective)

    def calc(region: str | None) -> tuple[date, Derivation]:
        why = Derivation()
        return law.rent_increase_consent_end(received, region, why), why

    item = check(
        dated_item(kind="deadline", nature="declaration", title="Zustimmung zur Mieterhöhung", calc=calc, region=None,
                   spec=spec("relative", anchor="explicit_date", amount=2, unit="months", anchor_date=received, shift=True),
                   rule=rule, note=f"The new rent would be owed from {effective.isoformat()} (§ 558b Abs. 1 BGB)."),
        date(received.year + 1, 3, 1).isoformat(),
    )  # fmt: skip
    unmoved = law.rent_increase_consent_end(received, None, Derivation(), shift=False)
    assert unmoved == law.last_day_of_month(received.year + 1, 2) and unmoved.weekday() == 6, (
        case_id,
        unmoved,
    )
    return tag(item, (*PRIVATE_IDS, "f08"), [unmoved]), effective, unmoved


def rent_table(old: float, new: float, labels: tuple[str, str, str], header: str, size: float = 8.6) -> Table:
    return Table(rows=((labels[0], eur_plain(old)), (labels[1], eur_plain(new)), (labels[2], eur_plain(round(new - old, 2)))),
                 header=(header, "EUR"), value_width=28, bold_rows=(1,), size=size)  # fmt: skip


def mieterhoehung() -> list[Case]:
    cases: list[Case] = []

    # 1 — BE tenant of a housing company; messenger on Thu (6 days before). Berlin rent index, 15 % cap.
    cid = "newkinds2-mieterhoehung-1"
    received = drawn(cid, WORKDAYS, before(6))
    item, effective, _ = consent_item(cid, received, ME_MESSENGER)
    since = date(received.year - 3, 4, 1)
    old, new = 588.00, 651.00  # 70 m² at 8,40 € and 9,30 €; + 10,7 %
    org = firm("Basaltpark Wohnen GmbH", "Am Basaltpark 1", "12043", "Berlin", monogram="BW", accent=(30, 60, 90),
               style="band", tagline="Mietwohnungen in Neukölln, Treptow und Britz", phone="030 555 27 40",
               email="mietanpassung@basaltpark-wohnen.example", legal=("Registergericht Berlin, HRB 272 740 B",))  # fmt: skip
    refs = [("Mieternummer", "BP-17-0773"), ("Objekt", "Achatring 77, 4. OG Mitte")]
    blocks: list[Block] = [
        P(f"die Nettokaltmiete Ihrer 70 m² großen Wohnung beträgt seit dem {de(since)} unverändert 588,00 € (8,40 € je "
          f"m²). Nach dem Berliner Mietspiegel {YEAR} fällt Ihre Wohnung (bezugsfertig 1959, mittlere Wohnlage, 60 bis "
          "unter 90 m²) in ein Feld mit einem Mittelwert von 9,46 € und einer Spanne von 7,98 € bis 11,20 € je m²."),
        P(f"Deshalb ersuchen wir Sie um Ihr Einverständnis, dass die Nettokaltmiete ab dem {de(effective)} auf 651,00 € "
          "(9,30 € je m²) steigt. Das sind 10,7 % mehr, so dass die in Berlin geltende Kappungsgrenze von 15 % in drei "
          "Jahren gewahrt bleibt. Was Sie für Betriebs- und Heizkosten vorauszahlen, ist davon nicht berührt."),
        rent_table(old, new, ("Nettokaltmiete bisher", "Nettokaltmiete neu", "Erhöhung monatlich"), "Ihre Miete"),
        P("Für Ihre Zustimmung haben Sie Zeit bis zum Ende des zweiten Kalendermonats, der auf den Erhalt dieses "
          "Schreibens folgt. Am einfachsten senden Sie uns die beigefügte Erklärung unterschrieben zurück oder stimmen in "
          "unserem Mieterportal zu."),
        Sign("Mit freundlichen Grüßen", ("Basaltpark Wohnen GmbH", "Team Mietanpassung")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_ME1, info=[*refs, ("Datum", de(received))],
                    subject="Mieterhöhung auf die ortsübliche Vergleichsmiete (§ 558 BGB)",
                    subject_extra=(f"Durch Boten zugestellt: Einwurf in Ihren Briefkasten am {de_weekday(received)}, "
                                   "8:40 Uhr.",),
                    salutation="Sehr geehrter Herr Kalkoff,", blocks=blocks, style=STYLES["company"],
                    created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=refs, amounts=[old, new],
              items=[item])  # fmt: skip
    cases.append(_case(
        cid, "mieterhoehung", letter, t,
        [de(received), eur_plain(new), "bis zum Ende des zweiten Kalendermonats, der auf den Erhalt dieses Schreibens folgt"],
        land="BE",
        notes=f"Berlin rent index, messenger in the morning on {received}; consent by {item['expected_due']} (unmoved: "
              f"the end of February); new rent from {effective}.",
    ))  # fmt: skip

    # 2 — HH tenant; the landlord lives upstairs and hands the letter over on Sat (4 days before). Three comparable flats,
    # and the figures of Hamburg's qualified rent index for the flat, which § 558a Abs. 3 BGB asks for even when the
    # request rests on another ground (the asked 13,20 € lies within its span).
    cid = "newkinds2-mieterhoehung-2"
    received = drawn(cid, LETTER_DAYS, before(4))
    item, effective, unmoved = consent_item(cid, received, ME_IN_PERSON)
    old, new = 720.00, 792.00  # 60 m² at 12,00 € and 13,20 €; + 10 %
    org = firm("Horst Granatzki", "Am Steinkai 5", "22111", "Hamburg", monogram="HG", accent=(60, 60, 60), style="minimal",
               phone="040 555 33 71", kind="landlord")  # fmt: skip
    blocks = [
        P("seit Sie vor gut vier Jahren bei uns eingezogen sind, ist die Miete gleich geblieben: 720,00 € kalt für 60 m², "
          "also 12,00 € je Quadratmeter. In der Zwischenzeit sind Grundsteuer, Versicherung und vor allem die "
          "Instandhaltung deutlich teurer geworden."),
        P("Zur Begründung nenne ich Ihnen drei Wohnungen hier im Viertel, die mit Ihrer nach Größe, Lage und Ausstattung "
          "vergleichbar sind: Am Steinkai 9, 2. OG, 58 m², 13,40 € je m²; Kiesweg 4, 1. OG, 63 m², 13,10 € je m²; "
          "Granitstraße 21, EG, 61 m², 13,60 € je m²."),
        P(f"Außerdem teile ich Ihnen die Werte mit, die der Hamburger Mietenspiegel {YEAR - 1} für Ihre Wohnung angibt "
          "(Baujahr 1995, normale Wohnlage, 41 bis unter 66 m², mit Bad und Sammelheizung): im Mittel 12,46 € je m², bei "
          "einer Spanne von 10,90 € bis 13,85 €."),
        P(f"Ich bitte Sie deshalb, einer neuen Kaltmiete von 792,00 € (13,20 € je m²) ab dem {de(effective)} "
          "zuzustimmen. Was Sie für Nebenkosten und Heizung im Voraus zahlen, bleibt dabei gleich."),
        rent_table(old, new, ("Kaltmiete jetzt", "Kaltmiete künftig", "Mehr pro Monat"), "Übersicht", size=8.8),
        P(f"Mit Ihrer Antwort können Sie sich bis Ende {MONTHS_DE[unmoved.month - 1]} {unmoved.year} Zeit lassen. Ein "
          "kurzer unterschriebener Zettel in meinem Briefkasten genügt."),
        Sign("Herzliche Grüße von oben", ("Horst Granatzki",), signature=True),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_ME2, info=[], subject="Anpassung Ihrer Miete",
                    subject_extra=(f"Am {de(received)} persönlich an der Wohnungstür übergeben.",),
                    date_line=f"Hamburg, {de_long(received)}", salutation="Liebe Frau Glimmerstedt,", blocks=blocks,
                    style=STYLES["home"], created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=[], amounts=[old, new],
              items=[item])  # fmt: skip
    cases.append(_case(
        cid, "mieterhoehung", letter, t,
        [de(received), eur_plain(new), f"bis Ende {MONTHS_DE[unmoved.month - 1]} {unmoved.year}"], land="HH",
        notes=f"Private landlord upstairs, three comparable flats and the qualified rent index's figures for the flat "
              f"(§ 558a Abs. 3 BGB), handed over on a Saturday ({received}); the letter "
              f"names the end of February ({unmoved}, a Sunday); consent by {item['expected_due']} (f08); new rent from "
              f"{effective}.",
    ))  # fmt: skip

    # 3 — NI tenant; a property manager's messenger on Thu (6 days before). Rent database; the letter states no period.
    cid = "newkinds2-mieterhoehung-3"
    received = drawn(cid, WORKDAYS, before(6))
    item, effective, _ = consent_item(cid, received, ME_MESSENGER)
    since = date(received.year - 4, 7, 1)
    queried = before(30)
    old, new = 455.00, 520.00  # 65 m² at 7,00 € and 8,00 €; + 14,3 %
    org = firm("Malachit Immobilienverwaltung KG", "Malachitplatz 4", "30449", "Bernsteinfeld", monogram="MI",
               accent=(20, 90, 70), style="logo", tagline="Mietverwaltung für private Eigentümer", phone="0511 555 49 90",
               email="verwaltung@malachit-kg.example", legal=("AG Bernsteinfeld HRA 49 990",))  # fmt: skip
    refs = [("Objekt", "Kieselgrund 14, 2. OG rechts"), ("Eigentümerin", "Dr. Ilse Pyritsch")]
    blocks = [
        P("im Auftrag der Eigentümerin Ihrer Wohnung, Frau Dr. Ilse Pyritsch, bitten wir Sie um Zustimmung zu einer "
          "Mieterhöhung. Eine Vollmacht liegt bei."),
        P(f"Ihre Nettokaltmiete von 455,00 € für 65 m² (7,00 € je m²) gilt seit dem {de(since)}. Zur Begründung beziehen "
          f"wir uns auf eine Auskunft aus der Mietdatenbank der Stadt Bernsteinfeld vom {de(queried)}: Für Wohnungen Ihrer "
          "Größe, Baujahr 1972, mit Balkon und Zentralheizung in mittlerer Lage wurden in den letzten sechs Jahren im "
          "Mittel 8,15 € je m² vereinbart."),
        P(f"Die Nettokaltmiete soll ab dem {de(effective)} auf 520,00 € (8,00 € je m²) steigen. Sie erhöht sich damit um "
          "14,3 % und bleibt unter der Kappungsgrenze von 20 %."),
        rent_table(old, new, ("bisherige Nettokaltmiete", "neue Nettokaltmiete", "Differenz"), "Je Monat"),
        P("Bitte unterschreiben Sie die beiliegende Zustimmungserklärung und schicken Sie sie im Freiumschlag an uns "
          "zurück."),
        Sign("Mit freundlichen Grüßen", ("Malachit Immobilienverwaltung KG", "i. A. Jannis Topaloglu")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_ME3, info=[*refs, ("Datum", de(received))],
                    subject="Mieterhöhungsverlangen nach §§ 558, 558a BGB",
                    subject_extra=(f"Überbracht durch unseren Boten, der das Schreiben am {de_weekday(received)} um "
                                   "9:15 Uhr in Ihren Briefkasten steckte.",),
                    salutation="Sehr geehrter Herr Topaswald,", blocks=blocks, style=STYLES["agency"],
                    created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=refs, amounts=[old, new],
              items=[item])  # fmt: skip
    cases.append(_case(
        cid, "mieterhoehung", letter, t, [de(received), eur_plain(new), "Mietdatenbank der Stadt Bernsteinfeld"], land="NI",
        notes=f"Rent database, property manager's messenger in the morning on {received}; the letter names no period; "
              f"consent by {item['expected_due']} (f08); new rent from {effective}.",
    ))  # fmt: skip

    # 4 — SN tenant; the landlord hands the letter over in person on Thu (6 days before). Expert's opinion; the letter
    # names the last day of February, a Sunday, as the day the consent must be in.
    cid = "newkinds2-mieterhoehung-4"
    received = drawn(cid, LETTER_DAYS, before(6))
    item, effective, unmoved = consent_item(cid, received, ME_IN_PERSON)
    since = date(received.year - 5, 5, 1)
    report = before(26)
    old, new = 390.00, 438.00  # 60 m² at 6,50 € and 7,30 €; + 12,3 %
    org = firm("Dr. Konrad Flussspat", "Bergmannsweg 11", "09627", "Silberhain", monogram="KF", accent=(50, 50, 80),
               style="minimal", phone="037325 555 18", email="k.flussspat@post.example", kind="landlord")  # fmt: skip
    refs = [("Mietobjekt", "Silberstollen 3, 2. OG")]
    blocks = [
        P(f"Sie wohnen seit dem {de(since)} in meiner Wohnung Silberstollen 3 und zahlen seither eine Nettokaltmiete von "
          "390,00 € für 60 m²."),
        P("Ich habe die ortsübliche Vergleichsmiete von einem öffentlich bestellten und vereidigten Sachverständigen für "
          f"Mieten ermitteln lassen. Herr Dipl.-Ing. Gerold Erzmann kommt in seinem Gutachten vom {de(report)}, das ich in "
          "Kopie beilege, auf 7,30 € bis 7,60 € je m² für vergleichbare Wohnungen in Silberhain."),
        P(f"Ich bitte Sie, einer Erhöhung der Nettokaltmiete auf 438,00 € (7,30 € je m²) mit Wirkung vom {de(effective)} "
          "an zuzustimmen."),
        rent_table(old, new, ("Nettokaltmiete alt", "Nettokaltmiete neu", "Erhöhungsbetrag"), "Monatsbeträge"),
        P(f"Ihre Zustimmung muss mir bis spätestens {de(unmoved)} vorliegen. Danach könnte ich nur noch auf Zustimmung "
          "klagen, was ich gern vermeiden möchte."),
        Sign("Mit freundlichen Grüßen", ("Dr. Konrad Flussspat",), signature=True),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_ME4, info=[*refs, ("Datum", de(received))],
                    subject="Bitte um Zustimmung zur Mieterhöhung",
                    subject_extra=(f"Persönlich übergeben am {de(received)}.",), salutation="Sehr geehrte Frau Erzgrubner,",
                    blocks=blocks, style=STYLES["service"], created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=refs, amounts=[old, new],
              items=[item])  # fmt: skip
    cases.append(_case(
        cid, "mieterhoehung", letter, t, [de(received), eur_plain(new), f"bis spätestens {de(unmoved)} vorliegen"],
        land="SN",
        notes=f"Expert's opinion, handed over {received}; the letter names {unmoved} (a Sunday); § 193 BGB → consent by "
              f"{item['expected_due']} (f08); new rent from {effective}.",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# 6 — Betriebskostenabrechnung (§ 556 Abs. 3 BGB)
# ==================================================================================================

BK_IN_PERSON = (
    "Operating-cost statement handed to the tenant in person on the stated day (§ 130 Abs. 1 S. 1 BGB): the tenant's "
    "objections must reach the landlord by the end of the twelfth month after receipt (§ 556 Abs. 3 S. 5, 6 BGB)."
)
BK_MESSENGER = (
    "Operating-cost statement put into the tenant's letterbox by a messenger in the morning, received that day (§ 130 "
    "Abs. 1 S. 1 BGB): the tenant's objections must reach the landlord by the end of the twelfth month after receipt "
    "(§ 556 Abs. 3 S. 5, 6 BGB)."
)


def statement_table(rows: list[tuple[str, float]], advance: float, header: str, *, advance_label: str,
                    size: float = 8.2) -> tuple[Table, float]:  # fmt: skip
    """The statement: the costs, the tenant's share, the advance payments and the balance (positive: to pay)."""
    share = round(sum(v for _, v in rows), 2)
    balance = round(share - advance, 2)
    body = (*((label, eur_plain(v)) for label, v in rows), ("Ihr Anteil gesamt", eur_plain(share)),
            (advance_label, f"– {eur_plain(advance)}"), ("Nachzahlung" if balance > 0 else "Guthaben", eur_plain(abs(balance))))  # fmt: skip
    n = len(rows)
    table = Table(rows=body, header=(header, "EUR"), value_width=24, bold_rows=(n, n + 2), rule_before=(n, n + 2),
                  size=size)  # fmt: skip
    return table, balance


def objection_item(case_id: str, received: date, rule: str, note: str, hand: str) -> dict[str, Any]:
    """The tenant's objections to a statement received on ``received`` (f09; its other reading: the end of the twelfth
    calendar month)."""

    def calc(region: str | None) -> tuple[date, Derivation]:
        why = Derivation()
        return law.operating_costs_objection_end(received, region, why), why

    item = check(
        dated_item(kind="deadline", nature="objection", title="Einwendungen gegen die Betriebskostenabrechnung", calc=calc,
                   region=None, spec=spec("relative", anchor="explicit_date", amount=12, unit="months", anchor_date=received,
                                          shift=True), rule=rule, note=note),
        hand,
    )  # fmt: skip
    other = law.operating_costs_objection_end(received, None, Derivation(), calendar_months=True)
    assert other == law.last_day_of_month(received.year + 1, 12), (case_id, other)
    return tag(item, (*PRIVATE_IDS, "f09"), [other])


def betriebskosten() -> list[Case]:
    cases: list[Case] = []

    # 1 — BW tenant; property manager's messenger on Thu (6 days before). Statement for last calendar year, given before
    # the end of the twelfth month after it: in time, so the balance is owed (f50). Twelve months → Fri 17.12. of next
    # year = the same day number a year on. The balance is asked for by Thu 14.01. = received + 28.
    cid = "newkinds2-betriebskosten-1"
    received = drawn(cid, WORKDAYS, before(6))
    period = (date(YEAR - 1, 1, 1), date(YEAR - 1, 12, 31))
    due_why = Derivation()
    statement_due = law.operating_costs_statement_due(period[1], due_why)
    assert received <= statement_due, (cid, statement_due)
    table, balance = statement_table(
        [("Grundsteuer", 214.80), ("Wasser und Abwasser", 302.15), ("Niederschlagswasser", 48.60), ("Müllabfuhr", 126.40),
         ("Hausreinigung", 168.00), ("Gartenpflege und Winterdienst", 97.25), ("Allgemeinstrom", 39.70), ("Aufzug", 112.30),
         ("Gebäudeversicherung", 131.55), ("Heizung und Warmwasser (Verbrauch 70 %)", 1226.90)],
        2280.00, f"Abrechnungszeitraum {de(period[0])} – {de(period[1])}", advance_label="Vorauszahlungen (12 × 190,00)",
    )  # fmt: skip
    assert balance == 187.65, balance
    pay_by = received + timedelta(days=28)
    item = objection_item(cid, received, BK_MESSENGER,
                          f"The statement was due by {statement_due.isoformat()} ({due_why.text()}); it comes in time.",
                          date(received.year + 1, received.month, received.day).isoformat())  # fmt: skip
    pay = check(
        fixed_item(due=pay_by, region=None, kind="payment", nature="payment", title=f"Nachzahlung Betriebskosten {YEAR - 1}",
                   money=balance, rule=f"Payment date the statement names; the statement was due by {fmt(statement_due)} "
                   "and came in time, so the Nachforderung is owed (§ 556 Abs. 3 S. 2, 3 BGB)."),
        plus(received, 28),
    )  # fmt: skip
    pay = tag(pay, ("c01", "c04", "c06", "f50"))
    org = firm("Travertin Hausverwaltung GmbH", "Sinterweg 15", "70372", "Sintersheim", monogram="TH", accent=(35, 70, 100),
               style="band", tagline="Mietverwaltung · WEG-Verwaltung · Sondereigentum", phone="0711 555 64 20",
               email="abrechnung@travertin-hv.example", bank="Kreissparkasse Sintersheim", blz="61150020",
               account="8642017", legal=("AG Lettenkohl HRB 764 201",))  # fmt: skip
    refs = [("Mieternummer", "TH-0832-05"), ("Objekt", "Travertinweg 8, 3. OG links")]
    blocks: list[Block] = [
        P(f"hier ist die Jahresabrechnung der Betriebs- und Heizkosten für Ihre Wohnung, Abrechnungsjahr {YEAR - 1}. "
          "Kalte Betriebskosten verteilen wir nach der Wohnfläche (82 m² von 1.148 m²); bei Heizung und Warmwasser "
          "richten sich 70 % Ihres Anteils nach dem abgelesenen Verbrauch."),
        table,
        P(f"Bitte überweisen Sie den Nachzahlungsbetrag von {eur_plain(balance)} € bis zum {de(pay_by)} auf unser unten "
          "angegebenes Konto und geben Sie dabei Ihre Mieternummer an."),
        P("Die Belege liegen nach Terminvereinbarung in unserem Büro zur Einsicht bereit. Einwände gegen die Abrechnung "
          "können Sie innerhalb von zwölf Monaten, nachdem Sie die Abrechnung erhalten haben, schriftlich bei uns "
          "geltend machen.", size=8.6),
        Sign("Mit freundlichen Grüßen", ("Travertin Hausverwaltung GmbH", "Abteilung Nebenkosten")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_BK1, info=[*refs, ("Datum", de(received))],
                    subject=f"Betriebskostenabrechnung {YEAR - 1}",
                    subject_extra=(f"Unser Bote hat dieses Schreiben am {de_weekday(received)} um 9:10 Uhr in Ihren "
                                   "Hausbriefkasten gelegt.",),
                    salutation="Sehr geehrter Herr Kalktuffer,", blocks=blocks, style=STYLES["company"],
                    created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=refs, amounts=[balance],
              items=[item, pay])  # fmt: skip
    cases.append(_case(
        cid, "betriebskosten", letter, t,
        [de(received), eur_plain(balance), f"bis zum {de(pay_by)}",
         "innerhalb von zwölf Monaten, nachdem Sie die Abrechnung erhalten haben"], land="BW",
        notes=f"Statement for {YEAR - 1}, due by {statement_due}, received {received} (in time); objections by "
              f"{item['expected_due']} (calendar-month reading: the end of December); balance {balance} by {pay_by}.",
    ))  # fmt: skip

    # 2 — TH tenant (photographed); the landlord, who lives in the house, hands the statement over on Sat (4 days
    # before). The period ended at the end of June of the year before last; the statement was due by the end of June
    # this year, so it comes late and gives no reason: the balance it asks for is offered only (f10). Twelve months →
    # Sun 19.12. of next year, § 193 BGB → Mon 20.12. = a year on + 1. The balance is asked for by Thu 14.01. =
    # received + 26.
    cid = "newkinds2-betriebskosten-2"
    received = drawn(cid, LETTER_DAYS, before(4))
    period = (date(YEAR - 2, 7, 1), date(YEAR - 1, 6, 30))
    due_why = Derivation()
    statement_due = law.operating_costs_statement_due(period[1], due_why)
    assert statement_due < received, (cid, statement_due)
    table, balance = statement_table(
        [("Grundsteuer", 98.40), ("Wasser und Abwasser", 236.75), ("Müllgebühren", 84.00), ("Schornsteinfeger", 41.30),
         ("Wohngebäudeversicherung", 88.90), ("Heizöl, Anteil nach Zählern", 642.80)],
        1020.00, f"{de(period[0])} bis {de(period[1])}", advance_label="Ihre Abschläge (12 × 85,00)", size=8.6,
    )  # fmt: skip
    assert balance == 172.15, balance
    pay_by = received + timedelta(days=26)
    item = objection_item(cid, received, BK_IN_PERSON,
                          f"The statement was due by {statement_due.isoformat()} ({due_why.text()}); it comes late.",
                          plus(date(received.year + 1, received.month, received.day), 1))  # fmt: skip
    pay = check(
        fixed_item(due=pay_by, region=None, kind="payment", nature="payment", title="Nachzahlung Nebenkosten",
                   money=balance, rule=f"Payment date the statement asks for; the statement was due by {fmt(statement_due)} "
                   "and comes late, so the Nachforderung is excluded (§ 556 Abs. 3 S. 3 BGB)."),
        plus(received, 26),
    )  # fmt: skip
    pay = with_conventions(pay, ["c01", "c04", "c06", "c10", "f10"], [])
    org = firm("Gerd Ockerbrunn", "Am Schieferbruch 2", "07318", "Grauwackenrode", monogram="GO", accent=(80, 70, 50),
               style="minimal", phone="03671 555 20 19", bank="Sparkasse Grauwackenrode", blz="83050000",
               account="4417702", kind="landlord")  # fmt: skip
    blocks = [
        P("leider bin ich mit der Nebenkostenabrechnung spät dran. Hier ist die Aufstellung für Ihre Wohnung; verteilt "
          "habe ich nach Wohnfläche (55 von 140 m²), das Heizöl nach den Zählern an den Heizkörpern."),
        table,
        P(f"Den Nachzahlungsbetrag überweisen Sie bitte bis {de_weekday(pay_by)} auf mein Konto bei der Sparkasse (IBAN "
          "unten). Ihren monatlichen Abschlag lasse ich so, wie er ist."),
        P("Wenn Ihnen etwas unklar ist, klingeln Sie einfach bei mir im Erdgeschoss – die Rechnungen habe ich alle im "
          "Ordner."),
        Sign("Viele Grüße", ("Gerd Ockerbrunn",), signature=True),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_BK2, info=[("Datum", de(received))], subject="Nebenkostenabrechnung",
                    subject_extra=(f"Am {de_weekday(received)} vormittags persönlich an der Wohnungstür übergeben.",),
                    salutation="Hallo Frau Porphyrer,", blocks=blocks, style=STYLES["home"], created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=[], amounts=[balance], items=[item],
              optional_items=[pay])  # fmt: skip
    cases.append(_case(
        cid, "betriebskosten", letter, t, [de(received), eur_plain(balance), de(pay_by)], land="TH", photo=True,
        notes=f"Private landlord, period {period[0]} to {period[1]} due by {statement_due}, handed over on a Saturday "
              f"({received}), late without a reason: balance {balance} by {pay_by} offered only (f10); objections by "
              f"{item['expected_due']} (calendar-month reading: the end of December).",
    ))  # fmt: skip

    # 3 — NW tenant of a housing company; messenger on Fri (5 days before). The period ended at the end of September of
    # last year, so the statement (due by the end of September this year) comes late; it shows a credit. Twelve months →
    # Sat 18.12. of next year, § 193 BGB → Mon 20.12. = a year on + 2.
    cid = "newkinds2-betriebskosten-3"
    received = drawn(cid, WORKDAYS, before(5))
    period = (date(YEAR - 2, 10, 1), date(YEAR - 1, 9, 30))
    due_why = Derivation()
    statement_due = law.operating_costs_statement_due(period[1], due_why)
    assert statement_due < received, (cid, statement_due)
    table, balance = statement_table(
        [("Grundsteuer", 156.20), ("Wasser und Abwasser", 274.35), ("Straßenreinigung und Müll", 133.10),
         ("Hauswart", 189.60), ("Aufzug", 88.40), ("Allgemeinstrom", 27.95), ("Versicherungen", 102.70),
         ("Fernwärme", 744.80)],
        1860.00, f"Zeitraum {de(period[0])} – {de(period[1])}", advance_label="geleistete Vorauszahlungen",
    )  # fmt: skip
    assert balance == -142.90, balance
    item = objection_item(cid, received, BK_MESSENGER,
                          f"The statement was due by {statement_due.isoformat()} ({due_why.text()}); it comes late and "
                          "shows a credit.",
                          plus(date(received.year + 1, received.month, received.day), 2))  # fmt: skip
    org = firm("Anthrazit Wohnbau GmbH", "Fördergerüst 2", "44575", "Kohlenbergen", monogram="AW", accent=(45, 45, 50),
               style="logo", tagline="Wohnen im Revier", phone="02305 555 14 00", email="kundencenter@anthrazit-wohnbau.example",
               legal=("AG Kohlenbergen HRB 14 001",))  # fmt: skip
    refs = [("Vertragsnummer", "AW-31-5590"), ("Wohnung", "Zechenstraße 12, EG rechts")]
    blocks = [
        P(f"wir rechnen die Betriebskosten Ihrer Wohnung für den Zeitraum vom {de(period[0])} bis zum {de(period[1])} "
          "ab. Als Schlüssel dient Ihre Wohnfläche (61 m² der insgesamt 732 m²); bei der Fernwärme bestimmen die "
          "Wärmezähler 70 % der Kosten."),
        table,
        P(f"Ihr Guthaben von {eur_plain(abs(balance))} € überweisen wir in den nächsten Tagen auf das Konto, von dem Sie "
          "Ihre Miete zahlen. Den Betrag, den Sie monatlich vorauszahlen, lassen wir wie bisher."),
        P("Fragen zur Abrechnung und Einwendungen richten Sie bitte schriftlich an unser Kundencenter; die Belege können "
          "Sie dort nach Absprache einsehen.", size=8.7),
        Sign("Mit freundlichen Grüßen", ("Anthrazit Wohnbau GmbH", "Betriebskostenabrechnung")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_BK3, info=[*refs, ("Datum", de(received))], subject="Ihre Betriebskostenabrechnung",
                    subject_extra=(f"Botenzustellung am {de_weekday(received)} um 10:05 Uhr (Einwurf in den "
                                   "Hausbriefkasten).",),
                    salutation="Sehr geehrter Herr Grünsandt,", blocks=blocks, style=STYLES["agency"],
                    created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=refs, amounts=[abs(balance)],
              items=[item])  # fmt: skip
    cases.append(_case(
        cid, "betriebskosten", letter, t, [de(received), eur_plain(abs(balance)), de(period[1])], land="NW",
        notes=f"Housing company, period {period[0]} to {period[1]} due by {statement_due}, messenger in the morning on "
              f"{received} (late, a credit); objections by {item['expected_due']} (calendar-month reading: the end of "
              "December).",
    ))  # fmt: skip

    # 4 — MV tenant of a housing company; messenger on Mon (2 days before). Statement for last calendar year, in time,
    # with a credit and lower advance payments from March. Twelve months → Tue 21.12. of next year = a year on.
    cid = "newkinds2-betriebskosten-4"
    received = drawn(cid, WORKDAYS, before(2))
    period = (date(YEAR - 1, 1, 1), date(YEAR - 1, 12, 31))
    due_why = Derivation()
    statement_due = law.operating_costs_statement_due(period[1], due_why)
    assert received <= statement_due, (cid, statement_due)
    table, balance = statement_table(
        [("Grundsteuer", 121.60), ("Wasserversorgung", 198.20), ("Entwässerung", 176.45), ("Müllentsorgung", 92.30),
         ("Treppenhausreinigung", 110.40), ("Allgemeinstrom", 24.10), ("Versicherungen", 79.85), ("Hauswart", 134.65),
         ("Heizung und Warmwasser", 812.00)],
        1800.00, f"Kalenderjahr {YEAR - 1}", advance_label="Vorauszahlungen (12 × 150,00)",
    )  # fmt: skip
    assert balance == -50.45, balance
    item = objection_item(cid, received, BK_MESSENGER,
                          f"The statement was due by {statement_due.isoformat()} ({due_why.text()}); it comes in time "
                          "and shows a credit.",
                          date(received.year + 1, received.month, received.day).isoformat())  # fmt: skip
    org = firm("Wohnungsgesellschaft Kreidefels mbH", "Am Bollwerk 3", "17489", "Boddenmoor", monogram="WK",
               accent=(0, 80, 110), style="band", tagline="Wohnen zwischen Bodden und Hafen", phone="03834 555 72 00",
               email="nebenkosten@kreidefels-wohnen.example", legal=("AG Boddenmoor HRB 7 200",))  # fmt: skip
    refs = [("Mieter-Nr.", "KF-17-2204"), ("Wohnung", "Hafenblick 7, 1. OG Mitte")]
    advance_new = 145.00
    blocks = [
        P(f"mit diesem Schreiben erhalten Sie die Betriebs- und Heizkostenabrechnung für das Jahr {YEAR - 1}. "
          "Grundlage sind Ihre Wohnfläche von 64 m² (Haus: 896 m²) und für die Heizung die Werte der Heizkostenverteiler."),
        table,
        P(f"Das Guthaben von {eur_plain(abs(balance))} € verrechnen wir mit Ihrer Miete für Februar. Weil die Kosten "
          f"gesunken sind, beträgt Ihre monatliche Vorauszahlung ab März nur noch {eur_plain(advance_new)} €."),
        P("Haben Sie Fragen oder Einwände, wenden Sie sich bitte an Frau Sanne Kreidler, Telefon 03834 555 72 18. Die "
          "gesetzliche Frist für Einwendungen beträgt zwölf Monate ab Zugang dieser Abrechnung.", size=8.7),
        Sign("Mit freundlichen Grüßen", ("Wohnungsgesellschaft Kreidefels mbH", "Mieterservice")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_BK4, info=[*refs, ("Datum", de(received))],
                    subject=f"Betriebs- und Heizkostenabrechnung {YEAR - 1}",
                    subject_extra=(f"Durch unseren Hausmeister am {de_weekday(received)} um 7:45 Uhr in Ihren Briefkasten "
                                   "eingelegt.",),
                    salutation="Sehr geehrte Frau Flintrup,", blocks=blocks, style=STYLES["office"],
                    created=created(received))  # fmt: skip
    t = truth(kind="rent_lease", sender=org.name, document_date=received, references=refs, amounts=[abs(balance)],
              items=[item])  # fmt: skip
    cases.append(_case(
        cid, "betriebskosten", letter, t,
        [de(received), eur_plain(abs(balance)), "zwölf Monate ab Zugang dieser Abrechnung"], land="MV",
        notes=f"Housing company, statement for {YEAR - 1} in time, messenger in the morning on {received}, a credit and "
              f"lower advances; objections by {item['expected_due']} (calendar-month reading: the end of December).",
    ))  # fmt: skip
    return cases


# ==================================================================================================
# 7 — Widerrufsbelehrung (§§ 355, 356 BGB): the withdrawal date is an offered item (c10)
# ==================================================================================================

WR_RULE = "Consumer's right of withdrawal: 14 days, sending in time suffices (§ 355 Abs. 1 S. 5, Abs. 2 BGB)."


def withdrawal_item(start: date, title: str, rule_id: str, end: Callable[[str | None, Derivation], date],
                    hand: str) -> dict[str, Any]:  # fmt: skip
    """The withdrawal date of a letter handed over on ``start`` (``end`` counts it from its own start rule)."""

    def calc(region: str | None) -> tuple[date, Derivation]:
        why = Derivation()
        return end(region, why), why

    item = check(
        dated_item(kind="deadline", nature="declaration", title=title, calc=calc, region=None,
                   spec=spec("relative", anchor="explicit_date", amount=14, unit="days", anchor_date=start, shift=True),
                   rule=WR_RULE),
        hand,
    )  # fmt: skip
    return tag(item, (*WITHDRAWAL_IDS, rule_id), [])


def info_table(rows: tuple[tuple[str, str], ...], header: str, value_width: float = 92) -> Table:
    return Table(rows=rows, header=(header, ""), value_width=value_width, value_align="L", size=8.5)


def tag_contract(contract: dict[str, Any]) -> dict[str, Any]:
    """A consumer contract under § 309 Nr. 9 BGB (c21: the written minimum term fits into 24 months from conclusion);
    c22 (disputed): a cancel-by day on a Saturday, Sunday or holiday stays, the other reading moves it (§ 193 BGB)."""
    cancel_by = date.fromisoformat(contract["expected_cancel_by"])
    moved = law.shift_to_working_day(cancel_by, None, Derivation(), "§ 193 BGB")
    return with_conventions(
        contract, ["c01", "c21", "c22"], {"expected_cancel_by": [moved] if moved != cancel_by else []}
    )


def widerruf() -> list[Case]:
    cases: list[Case] = []

    # 1 — BY customer; a home-emergency-call contract signed at home on Sat (4 days before), the letter handed over
    # right after: from conclusion (§ 355 Abs. 2 S. 2) → Sat 02.01. → Mon 04.01. = handed + 16.
    cid = "newkinds2-widerruf-1"
    handed = drawn(cid, LETTER_DAYS, before(4))
    item = withdrawal_item(handed, "Widerruf des Hausnotruf-Vertrags (freiwillig)", "f11",
                           lambda region, why: law.withdrawal_end(handed, region, why,
                                                                  start_rule="§ 355 Abs. 2 S. 2 BGB (a service contract: from conclusion)"),
                           plus(handed, 16))  # fmt: skip
    org = firm("Lapis Hausnotruf GmbH", "Almstraße 30", "83022", "Steinrosenheim", monogram="LH", accent=(0, 70, 120),
               style="band", tagline="Hausnotruf · Mobilruf · Schlüsselhinterlegung", phone="08031 555 44 10",
               email="vertrag@lapis-hausnotruf.example", legal=("AG Steinrosenheim HRB 44 101",))  # fmt: skip
    refs = [("Vertragsnummer", "LH-HN-31842")]
    belehrung = [
        "Sie können Ihre Vertragserklärung binnen vierzehn Tagen ohne Angabe von Gründen widerrufen. Maßgeblich für den "
        "Beginn der Frist ist der Tag des Vertragsschlusses.",
        "Für den Widerruf genügt eine eindeutige Erklärung an uns, per Post an die Lapis Hausnotruf GmbH, Almstraße 30, "
        "83022 Steinrosenheim, oder per E-Mail an widerruf@lapis-hausnotruf.example. Das beigefügte Musterformular "
        "können Sie verwenden; vorgeschrieben ist es nicht. Sie wahren die Frist, wenn Sie die Erklärung vor ihrem Ablauf "
        "absenden.",
        "Haben Sie verlangt, dass wir den Dienst schon während der Widerrufsfrist aufnehmen, zahlen Sie für die Zeit bis "
        "zum Widerruf einen anteiligen Betrag. Bereits Gezahltes erstatten wir binnen vierzehn Tagen nach Eingang des "
        "Widerrufs.",
    ]
    blocks: list[Block] = [
        P(f"vielen Dank für das Gespräch bei Ihnen zu Hause. Heute, am {de(handed)}, haben Sie in Anwesenheit Ihrer "
          "Tochter den Vertrag über unseren Hausnotrufdienst „Basis Plus“ unterschrieben. Unser Berater, Herr Kilian "
          "Turmalinger, hat Ihnen dieses Schreiben direkt danach ausgehändigt."),
        info_table((("Gerät", "Hausnotrufgerät mit Funkfinger"), ("Notrufzentrale", "rund um die Uhr besetzt"),
                    ("Laufzeit", "unbefristet, monatlich kündbar"), ("Entgelt", "29,90 € monatlich"),
                    ("Einmalige Anschlussgebühr", "49,00 €")), "Ihr Vertrag"),
        H("Widerrufsbelehrung", size=9.6),
        *(P(text, size=8.5) for text in belehrung),
        Sign("Mit freundlichen Grüßen", ("Lapis Hausnotruf GmbH", "Kundenbetreuung Oberbayern")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_WR1, info=[*refs, ("Datum", de(handed))],
                    subject="Ihr Hausnotruf-Vertrag: Bestätigung und Widerrufsbelehrung",
                    salutation="Sehr geehrter Herr Gneisinger,", blocks=blocks, style=STYLES["service"],
                    created=created(handed))  # fmt: skip
    t = truth(kind="contract", sender=org.name, document_date=handed, references=refs, amounts=[29.90, 49.00], items=[],
              optional_items=[item])  # fmt: skip
    cases.append(_case(
        cid, "widerruf", letter, t, [de(handed), "Maßgeblich für den Beginn der Frist ist der Tag des Vertragsschlusses"],
        land="BY",
        notes=f"Home-emergency-call contract signed at home on a Saturday ({handed}); 14 days from conclusion → "
              f"{item['expected_due']} (offered).",
    ))  # fmt: skip

    # 2 — HE customer; a mineral-water subscription with a minimum term of six months, ordered online on Fri (12 days
    # before), the first delivery brought by the seller's own driver on Thu (6 days before) with this letter, then one
    # delivery each month on the same Thursday of the month. Withdrawal from the first delivery (§ 356 Abs. 2 Nr. 1 d,
    # f34) → Thu 31.12., a working day (f02) = handed + 14. The contract: six months from the first delivery, as the
    # letter states (§ 187 Abs. 2, § 188 Abs. 2 Alt. 2 BGB) → Wed 16.06. = handed + 181, the day the letter names; two
    # weeks' notice to that end → Wed 02.06. = handed + 167 (02.06. + 14 days = 16.06.), a working day, so c22 gives no
    # other date. The term fits into 24 months from the order (c21).
    cid = "newkinds2-widerruf-2"
    handed = drawn(cid, LETTER_DAYS, before(6))
    ordered = handed - timedelta(days=6)
    item = withdrawal_item(handed, "Widerruf des Wasser-Abos (freiwillig)", "f34",
                           lambda region, why: withdrawal_end_first_delivery(handed, region, why), plus(handed, 14))  # fmt: skip
    contract = tag_contract(_contract_truth(
        category="other", regime="bgb309_new", party_kind="company", concluded=ordered, start=handed, initial=6,
        renewal="indefinite, cancellable any time with 1 month notice", notice=2, notice_unit="weeks", today=TODAY,
        price=21.60, interval="monthly",
        citations="Consumer contract for the regular delivery of goods: § 309 Nr. 9 BGB in its present wording (n.F.); "
                  "the minimum term runs from the first delivery, as the letter states.",
    ))  # fmt: skip
    term_end = date.fromisoformat(contract["expected_current_term_end"])
    assert (contract["expected_current_term_end"], contract["expected_cancel_by"]) == (
        plus(handed, 181),
        plus(handed, 167),
    ), (cid, contract)
    nth = ("ersten", "zweiten", "dritten", "vierten", "fünften")[(handed.day - 1) // 7]
    org = firm("Feldspat Quelle Getränkedienst GmbH", "Brunnenweg 5", "35392", "Quarzbach", monogram="FQ",
               accent=(0, 90, 130), style="logo", tagline="Mineralwasser aus der eigenen Quelle – frei Haus",
               phone="0641 555 77 30", email="abo@feldspat-quelle.example", legal=("AG Quarzbach HRB 7 730",))  # fmt: skip
    refs = [("Kundennummer", "FQ-205871"), ("Bestellung", "WEB-77319")]
    belehrung = [
        "Sie haben das Recht, Ihre Bestellung binnen vierzehn Tagen ohne Begründung zu widerrufen. Bei einem Abo mit "
        "regelmäßigen Lieferungen beginnt diese Frist an dem Tag, an dem Sie die erste Lieferung erhalten haben.",
        "Den Widerruf richten Sie eindeutig formuliert an die Feldspat Quelle Getränkedienst GmbH, Brunnenweg 5, 35392 "
        "Quarzbach, oder an abo@feldspat-quelle.example. Ein Formular liegt bei, Sie können aber auch formlos schreiben. "
        "Es zählt das Datum, an dem Sie den Widerruf abschicken.",
        "Nach einem Widerruf liefern wir nicht weiter, holen ungeöffnete Kisten ab und erstatten Ihnen Zahlungen "
        "innerhalb von vierzehn Tagen.",
    ]
    blocks = [
        P(f"heute, am {de_weekday(handed)}, hat Ihnen unser Fahrer die erste Lieferung Ihres Wasser-Abos gebracht, das "
          f"Sie am {de(ordered)} in unserem Onlineshop abgeschlossen haben. Dieses Blatt hat er Ihnen dabei übergeben."),
        info_table((("Abo", "„Quellfrisch 3“: drei Kisten Mineralwasser je Lieferung"),
                    ("Mindestlaufzeit", f"6 Monate ab der ersten Lieferung, also bis {de(term_end)}"),
                    ("Kündigung", "mit zwei Wochen Frist zum Ende der Mindestlaufzeit"),
                    ("Danach", "jederzeit mit einem Monat Frist kündbar"),
                    ("Lieferung", f"einmal im Monat, jeweils am {nth} Donnerstag"),
                    ("Preis", "21,60 € je Lieferung, zuzüglich Pfand")), "Ihr Abo"),
        H("Widerrufsbelehrung", size=9.6),
        *(P(text, size=8.5) for text in belehrung),
        Sign("Prost und viele Grüße", ("Ihr Team von Feldspat Quelle",)),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_WR2, info=[*refs, ("Datum", de(handed))],
                    subject="Ihre erste Lieferung – Abo-Bestätigung und Widerrufsbelehrung",
                    salutation="Hallo Frau Achatius,", blocks=blocks, style=STYLES["shop"], created=created(handed))  # fmt: skip
    t = truth(kind="contract", sender=org.name, document_date=handed, references=refs, amounts=[21.60], items=[],
              optional_items=[item], contract=contract)  # fmt: skip
    cases.append(_case(
        cid, "widerruf", letter, t, [de(handed), "an dem Sie die erste Lieferung erhalten haben", de(term_end)],
        land="HE",
        notes=f"Mineral-water subscription ordered online {ordered}, first delivery by the seller's driver with the "
              f"information on {handed}; 14 days from the first delivery (f34) → {item['expected_due']} (offered). "
              f"Minimum term of six months from the first delivery → {contract['expected_current_term_end']}, as the "
              f"letter states; two weeks' notice → {contract['expected_cancel_by']}.",
    ))  # fmt: skip

    # 3 — SH customer; goods bought and taken home at a sales outing on Fri (5 days before), the confirmation handed
    # over there: from receipt of the goods (§ 356 Abs. 2 Nr. 1 a) → Fri 01.01., Neujahr → Mon 04.01. = handed + 17.
    cid = "newkinds2-widerruf-3"
    handed = drawn(cid, LETTER_DAYS, before(5))
    item = withdrawal_item(handed, "Widerruf des Kaufs (freiwillig)", "f11",
                           lambda region, why: law.withdrawal_end(handed, region, why,
                                                                  start_rule="§ 356 Abs. 2 Nr. 1 a BGB (sale of goods: from receipt of the goods)"),
                           plus(handed, 17))  # fmt: skip
    org = firm("Granat Vital-Vertrieb GmbH", "Industrieweg 5", "24537", "Kieselmünster", monogram="GV",
               accent=(120, 20, 60), style="logo", tagline="Wohlfühlprodukte für Haus und Gesundheit",
               phone="04321 555 61 61", email="service@granat-vital.example", legal=("AG Kieselmünster HRB 6 161",))  # fmt: skip
    refs = [("Kaufvertrag", "GV-AF-50917")]
    belehrung = [
        "Sie dürfen diesen Kauf binnen vierzehn Tagen widerrufen, ohne einen Grund zu nennen. Gezählt wird ab dem Tag, an "
        "dem Sie die Waren mitgenommen und damit erhalten haben.",
        "Ihren Widerruf schicken Sie in eindeutiger Form an die Granat Vital-Vertrieb GmbH, Industrieweg 5, 24537 "
        "Kieselmünster, oder per E-Mail an widerruf@granat-vital.example. Ein Formular ist beigefügt; Sie müssen es nicht "
        "benutzen. Entscheidend ist, dass Sie den Widerruf abschicken, bevor die Frist abgelaufen ist.",
        "Nach einem Widerruf senden Sie die Waren an uns zurück; die Kosten der Rücksendung tragen wir. Den Kaufpreis "
        "erhalten Sie innerhalb von vierzehn Tagen zurück.",
    ]
    blocks = [
        P(f"Sie haben am {de(handed)} an unserer Ausflugsfahrt mit Produktvorführung im Gasthof „Feuerstein“ in "
          "Opalbüttel teilgenommen. Dort haben Sie die unten genannten Waren gekauft und gleich mitgenommen. Diese "
          "Bestätigung hat Ihnen unsere Mitarbeiterin am Ende der Veranstaltung übergeben."),
        Table(rows=(("Wärmeunterbett „Granat Thermo“, Doppelgröße", "389,00"), ("Massagekissen mit Wärmefunktion", "119,00"),
                    ("Gesamt, mit Karte bezahlt", "508,00")), header=("Ihr Einkauf", "EUR"), value_width=26,
              bold_rows=(2,), rule_before=(2,), size=8.5),
        H("Widerrufsbelehrung", size=9.6),
        *(P(text, size=8.5) for text in belehrung),
        Sign("Mit freundlichen Grüßen", ("Granat Vital-Vertrieb GmbH",)),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_WR3, info=[*refs, ("Datum", de(handed))],
                    subject="Kaufbestätigung und Widerrufsbelehrung zur Ausflugsfahrt", salutation="Sehr geehrter Herr Kieselsen,",
                    blocks=blocks, style=STYLES["shop"], created=created(handed))  # fmt: skip
    t = truth(kind="contract", sender=org.name, document_date=handed, references=refs, amounts=[], items=[],
              optional_items=[item])  # fmt: skip
    cases.append(_case(
        cid, "widerruf", letter, t, [de(handed), "an dem Sie die Waren mitgenommen und damit erhalten haben"], land="SH",
        notes=f"Goods bought and taken home at a sales outing on {handed}; 14 days from receipt end on Neujahr, § 193 BGB "
              f"→ {item['expected_due']} (offered).",
    ))  # fmt: skip

    # 4 — BB customer; a wardrobe ordered online and shipped in three parts, the last brought by the seller's fitters on
    # Mon (2 days before) with this letter: from the last part (§ 356 Abs. 2 Nr. 1 c, f35) → Mon 04.01. = handed + 14.
    cid = "newkinds2-widerruf-4"
    handed = drawn(cid, LETTER_DAYS, before(2))
    parts = (before(13), before(8), handed)
    ordered = before(27)
    item = withdrawal_item(handed, "Widerruf des Kaufvertrags (freiwillig)", "f35",
                           lambda region, why: withdrawal_end_last_part(parts, region, why), plus(handed, 14))  # fmt: skip
    org = firm("Möbelwerk Spinell GmbH", "Schrankweg 12", "14482", "Spinellstadt", monogram="MS", accent=(40, 40, 40),
               style="minimal", tagline="Kleiderschränke und Regale im Versand", phone="0331 555 52 52",
               email="kundenservice@moebelwerk-spinell.example", legal=("AG Spinellstadt HRB 25 252",))  # fmt: skip
    refs = [("Auftrag", "SP-2-60418"), ("Lieferschein", "LS-3/3")]
    belehrung = [
        "Sie können Ihren Vertrag innerhalb von vierzehn Tagen ohne Angabe von Gründen widerrufen. Kommt eine Ware in "
        "mehreren Teilsendungen, beginnt die Frist erst an dem Tag, an dem Sie die letzte davon erhalten haben; bei Ihnen "
        "ist das die heutige Lieferung.",
        "Teilen Sie uns Ihren Widerruf in eindeutiger Form mit, zum Beispiel per Brief an die Möbelwerk Spinell GmbH, "
        "Schrankweg 12, 14482 Spinellstadt, oder per E-Mail. Sie können dafür das beigefügte Formular nutzen. Es genügt, "
        "wenn Sie den Widerruf vor dem Ende der Frist auf den Weg bringen.",
        "Nach einem Widerruf bauen wir den Schrank ab und holen ihn auf unsere Kosten ab; den Kaufpreis erstatten wir "
        "binnen vierzehn Tagen.",
    ]
    blocks = [
        P(f"Ihren Kleiderschrank „Spinell Duo“ (Bestellung vom {de(ordered)}) haben wir wegen seiner Größe in drei "
          f"Teilsendungen geliefert: Die Korpusteile kamen am {de(parts[0])} per Spedition, die Türen am {de(parts[1])} "
          f"per Paketdienst. Heute, am {de(handed)}, hat unser Montageteam die Innenausstattung gebracht und den Schrank "
          "aufgebaut. Dieses Schreiben haben Sie bei der Abnahme erhalten."),
        Table(rows=(("Kleiderschrank „Spinell Duo“, 250 × 236 cm, Eiche hell", "2.140,00"), ("Montage", "180,00"),
                    ("Gesamt, per Vorkasse bezahlt", "2.320,00")), header=("Rechnung", "EUR"), value_width=26,
              bold_rows=(2,), rule_before=(2,), size=8.5),
        H("Widerrufsbelehrung", size=9.6),
        *(P(text, size=8.4) for text in belehrung),
        Sign("Mit freundlichen Grüßen", ("Möbelwerk Spinell GmbH", "Kundenservice")),
    ]  # fmt: skip
    letter = Letter(org=org, recipient=R_WR4, info=[*refs, ("Datum", de(handed))],
                    subject="Lieferschein zur dritten und letzten Teillieferung", salutation="Sehr geehrte Frau Sandsteiner,",
                    blocks=blocks, style=STYLES["office"], created=created(handed))  # fmt: skip
    t = truth(kind="contract", sender=org.name, document_date=handed, references=refs, amounts=[], items=[],
              optional_items=[item])  # fmt: skip
    cases.append(_case(
        cid, "widerruf", letter, t, [de(handed), de(parts[0]), "die letzte davon erhalten haben"], land="BB",
        notes=f"One wardrobe in three part shipments ({parts[0]}, {parts[1]}, {handed}); the information came with the "
              f"last; 14 days from it (f35) → {item['expected_due']} (offered).",
    ))  # fmt: skip
    return cases
