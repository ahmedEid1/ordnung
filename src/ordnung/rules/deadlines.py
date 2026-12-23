"""Turn a :class:`~ordnung.models.DateSpec` (what a letter says) into a concrete, explained date.

Pipeline for relative dates: anchor → optional deemed delivery → period arithmetic (§§ 187, 188 BGB)
→ weekend/holiday shift for objection, payment and declaration deadlines (§ 193 BGB and siblings) →
safe date for notice deadlines (which never shift, BGH III ZR 172/04) → send-by date. Periods
counted backwards ("one month before …") never shift either; they get a safe date too.

Safety policy (SPEC § 21): when something is uncertain the engine computes the *earliest plausible*
date, lowers the confidence and says why in ``warnings``. The engine judges the rule-related part of
the confidence rubric: anchor present and stated/confirmed, rule known, holiday region known where a
regional holiday could change the result. The pipeline downgrades further for quote problems.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Final, Literal, NamedTuple

from ordnung.models import (
    ComputationReceipt,
    ComputationStep,
    Confidence,
    DateNature,
    DateSpec,
    PeriodUnit,
    Profile,
)
from ordnung.rules import calendar_de, catalog, routing
from ordnung.rules.delivery import (
    FOUR_DAY_RULE_FROM,
    FOURTH_DAY_COUNTED,
    LAND_DAYS_UNCONFIRMED,
    LAND_EMAIL_UNCONFIRMED,
    MAY_BE_PUBLIC_KINDS,
    MAY_COUNT_THREE_DAYS,
    THIRD_DAY_STATED,
    VWVFG_FOUR_DAY_FROM,
    VWVFG_OLD_PROCEDURES,
    DeliveryChannel,
    DeliveryScope,
    ThirdDayStated,
    fourth_day_law,
    resolve_delivery,
    shows_administrative_act,
)
from ordnung.rules.explain import (
    capitalize_first,
    delivery_clause,
    due_sentence,
    end_clause,
    fmt_date,
    fmt_period,
    month_name,
    notice_phrase,
    ordinal,
    reason_phrase,
)
from ordnung.rules.own_days import DayDefinition, DaySpan, Doubt, counted_with, own_days
from ordnung.rules.periods import (
    add_months,
    add_period,
    days_in_month,
    latest_receipt_for,
    shift_to_business_day,
)

#: Default business days allowed for a letter to arrive (SPEC § 21).
POSTAL_BUFFER_DAYS: Final = 4
#: How many days after the letter's date a posting day the letter states may be and still be counted from
#: (:func:`stated_posting_day`): a later one is no posting day of this letter's, or a misread date.
POSTING_DAY_SPAN: Final = 14
#: How many days after the letter's date a delivery day the letter states may be and still be counted from
#: (:func:`stated_delivery_day`): an earlier one is another document's, a much later one a misread date.
DELIVERY_DAY_SPAN: Final = 14


def postal_buffer(profile: Profile) -> int:
    """Business days a letter needs: the person's setting, never less than the §21 default."""
    return max(profile.postal_buffer_days, POSTAL_BUFFER_DAYS)


#: Business days a bank transfer may take to reach the payee's bank (§ 675s Abs. 1 BGB).
PAYMENT_BUFFER_DAYS: Final = 1
#: Longest plausible period per unit (100 years); anything longer is a misreading, not a deadline.
MAX_PERIOD: Final[dict[PeriodUnit, int]] = {
    "days": 36_525,
    "weeks": 5_218,
    "months": 1_200,
    "years": 100,
    "business_days": 26_100,
    "werktage": 31_300,
}

ASSUMED_RECEIPT_WARNING: Final = (
    "We assumed the letter arrived on the date printed on it — tell us when it actually arrived."
)
NEEDS_ARRIVAL_WARNING: Final = "We need the day the letter arrived — tell us when it actually arrived."
#: A letter served formally (a court's, a fine's): one date, "delivered" — the date on the yellow envelope.
ASSUMED_DELIVERY_WARNING: Final = (
    "We assumed the letter was delivered on the date printed on it — tell us the delivery date the postman "
    "wrote on the yellow envelope."
)
NEEDS_DELIVERY_WARNING: Final = (
    "We need the day the letter was delivered — the date the postman wrote on the yellow envelope."
)
#: How a receipt names a delivery day the letter itself states, in its summary ("two weeks after delivery on
#: Fri 18 Dec 2026 (as stated on the letter)", :class:`_Anchor`) or, for a rule with a summary of its own, in a step
#: (:mod:`ordnung.rules.letters`). The letter page reads the same words (``web/src/features/document/verdict.ts``; a test
#: keeps the two equal).
STATED_DELIVERY: Final = re.compile(r"\b[Dd]elivery on ([^()]+) \(as stated on the letter\)")
PRIVATE_SENDER_WARNING: Final = (
    "No delivery days were added: the rule that a letter counts as delivered a few days after posting "
    "is only for authorities' letters, and this sender is not an authority. The period runs from the "
    "day the letter arrived."
)
#: A private sender's period counted from the letter's own date or another date it names, read with a
#: delivery rule: the rule goes, the date stays — the arrival day plays no part, so it is not asked for.
PRIVATE_SENDER_DATED_WARNING: Final = (
    "No delivery days were added: the rule that a letter counts as delivered a few days after posting "
    "is only for authorities' letters, and this sender is not an authority. The period runs from the "
    "date the letter gives, not from the day it arrived."
)
#: A private-law period (:data:`_PRIVATE_LAW_STATUTES`) runs from arrival whoever sent the letter — a public
#: employer's dismissal too: it is no administrative act (the step and warning said
#: "this sender is not an authority" of a city's Personalamt).
DECLARATION_ARRIVAL_WARNING: Final = (
    "No delivery days were added: a dismissal takes effect when it arrives, whoever sends it — a public "
    "employer's too, since it is no administrative act (§ 130 Abs. 1 BGB, § 4 S. 1 KSchG). The period runs "
    "from the day the letter arrived."
)
DECLARATION_DATED_WARNING: Final = (
    "No delivery days were added: a dismissal takes effect when it arrives, whoever sends it — a public "
    "employer's too, since it is no administrative act (§ 130 Abs. 1 BGB). The period runs from the date the "
    "letter gives, not from the day it arrived."
)
_DECLARATION_STEP = "A dismissal takes effect when it arrives, whoever sends it (§ 130 Abs. 1 BGB)"
_PRIVATE_STEP = "Not an authority's letter, so no delivery days"
#: The words that mark a warning's situation, shared with the rules tools, whose hints name the argument
#: that would settle it (``ordnung.assistant.rules_tools.deadline_hints``): reword them here, not there.
REGION_UNKNOWN: Final = "Holiday region unknown"
#: How a receipt starts its warning when the usual time to post has passed (:func:`plan_send_by`): the send-by
#: date is then today, and a letter posted today may arrive too late — the app says "must arrive by" instead
#: (views, the Today and inbox rows: ``web/src/features/today/selection.ts`` reads the same words).
SENDING_TIME_PASSED: Final = "The usual sending time has passed"
REGION_EARLIER: Final = "where the deadline would be earlier"
HOME_HOLIDAY: Final = "is a public holiday where you live"
#: A joint calendar's rule (:func:`check_one_land_holidays`).
ONE_LAND_HOLIDAY: Final = "Only a holiday both Länder have counts"
TAX_OFFICE_HOLIDAY: Final = "is a public holiday where the tax office is"
#: Words for the app's person (who answers the app); the rules tools put them in their own voice.
TOLD_ARRIVAL: Final = "You told us it arrived on"
ENTER_ENVELOPE_DATE: Final = "enter the envelope date for the exact deadline"
#: The rule a receipt cites when its note names an older matter's earlier deadline (:func:`_older_matter_note`):
#: the date stays the 4th day's, and the calendar file, the morning notification and the web app's Today
#: (``web/src/features/today/selection.ts`` reads the same id) say there is an earlier one where the person acts.
OLDER_MATTER_RULE: Final = "vwvfg_land_old_procedures"
#: How that note names the matter, before the Land's switch day ("In Bayern a matter begun before 1 January 2025 …").
OLDER_MATTER: Final = "a matter begun before"


#: Why confirming a sender's Land may change a date (:func:`waits_for_sender_land`).
LandWaitReason = Literal["earlier", "email", "days", "holiday"]
#: The reasons, the strongest first (as the web app's ``landWait`` reads them): counted backwards, or counted with
#: the 4th day where the Land may count the 3rd, a date may be a day late; an e-mailed decision counted from the day
#: it was sent may be several days early; a Land authority's letter counted with 3 days, a day early; a regional
#: holiday, a day or two early.
LAND_WAIT_REASONS: Final[tuple[LandWaitReason, ...]] = ("earlier", "email", "days", "holiday")


class LandWait(NamedTuple):
    """What confirming a sender's Land may do to one date (:func:`waits_for_sender_land`)."""

    waits: bool
    """Confirming the Land may change the date."""
    may_be_late: bool
    """Until the Land is confirmed it may be a day late: counted backwards, or with the 4th day."""
    reason: LandWaitReason | None = None
    """Why it waits, the strongest of its warnings (:data:`LAND_WAIT_REASONS`); ``None`` when it doesn't."""


def waits_for_sender_land(warnings: Iterable[str], region: str) -> LandWait:
    """Whether confirming ``region`` (a Land code) as the sender's Land may change a date, and why, read from its
    receipt's warnings, which the engine wrote without the Land.

    A regional holiday it couldn't place (:data:`REGION_UNKNOWN`) may move the date; a date counted back to that
    may not move (:data:`REGION_EARLIER`: the safe day before a deadline that never moves) may then be a day late. A
    period counted back in working days is counted in every Land's calendar, its earliest date shown
    (:func:`_earliest_counted_back`): confirming the Land only makes it later. The 3-day delivery rule
    (:data:`~ordnung.rules.delivery.LAND_DAYS_UNCONFIRMED`) changes only for a Land whose authorities use the
    4th day (:data:`~ordnung.rules.delivery.VWVFG_FOUR_DAY_FROM`): for HE (the 3rd day by its own law) and SL,
    confirming changes nothing. The 4th day counted for an unknown Land
    (:data:`~ordnung.rules.delivery.FOURTH_DAY_COUNTED`) changes only for HE and SL
    (:data:`~ordnung.rules.delivery.MAY_COUNT_THREE_DAYS`), and earlier: until then the date may be a day late
    (``earlier``, as a date counted backwards). An e-mailed decision counted from the day it was sent
    (:data:`~ordnung.rules.delivery.LAND_EMAIL_UNCONFIRMED`) waits for every Land but Brandenburg. "May": the
    holiday in a warning need not be one in ``region``.
    """
    found: set[LandWaitReason] = set()
    for warning in warnings:
        if REGION_EARLIER in warning or (
            warning.startswith(FOURTH_DAY_COUNTED) and region in MAY_COUNT_THREE_DAYS
        ):
            found.add("earlier")
        if warning == LAND_EMAIL_UNCONFIRMED and region != "BB":
            found.add("email")
        if warning == LAND_DAYS_UNCONFIRMED and region in VWVFG_FOUR_DAY_FROM:
            found.add("days")
        if warning.startswith(REGION_UNKNOWN):
            found.add("holiday")
    reason = next((reason for reason in LAND_WAIT_REASONS if reason in found), None)
    return LandWait(reason is not None, reason == "earlier", reason)


#: A notice whose written date is the day the contract should END, not the day the notice must arrive
#: ("rechtzeitig zum 31.03.2027 zu kündigen" was filed as "must arrive by 31 Mar"):
#: its words say "zum <date>" ("rechtzeitig zum …", "zum Ablauf des …"), "mit Wirkung zum", "effective" or
#: "with effect from" — and nothing in them says the notice must arrive by then (:data:`_ARRIVAL_WORDS`).
_END_WORDS = re.compile(
    r"\bzum\s+(?:Ablauf\s+(?:des|vom)\s+|Ende\s+(?:des|vom)\s+)?\d|\bmit\s+Wirkung\s+(?:zum|ab)\b"
    r"|\beffective\b|\bwith\s+effect\s+from\b",
    re.I,
)
_ARRIVAL_WORDS = re.compile(
    r"\bbis\s+(?:spätestens\s+)?zum\b|\beingeh|\beingang|\bzugeh|\bzugang|\bvorlieg|\berreich|\beintreff"
    r"|\bbei\s+(?:uns|ihnen|Ihnen|dem|der)\s+(?:sein|ein)|\breach|\breceiv|\barriv",
    re.I,
)
#: Words that count a period from the letter's delivery — its notification, service, arrival or receipt ("nach
#: Bekanntgabe", "ab Zustellung", "nach Zugang dieses Schreibens", "nach Erhalt", "after receipt") — and that count
#: it from the letter's own date instead ("ab dem Datum dieses Schreibens", "nach Rechnungsdatum", "ab heute"):
#: :func:`counts_from_delivery`.
_FROM_DELIVERY = re.compile(
    r"\b(?:nach|ab|seit|mit|von|binnen)\s+(?:(?:der|dem|des|ihrer|seiner|dieser|diesem|deren|dessen)\s+)?"
    r"(?:\w+\s+){0,2}?\w*(?:bekanntgabe|zustellung|zugang|erhalt|empfang)\b"
    r"|\bnachdem\b[^.;]{0,60}\b(?:bekannt\s*gegeben|bekanntgegeben|zugestellt|zugegangen|erhalten)\b"
    r"|\b(?:after|from|of|following)\s+(?:the\s+)?(?:date\s+of\s+)?(?:its\s+)?(?:receipt|delivery|service|notification)\b",
    re.I,
)
_FROM_OWN_DATE = re.compile(
    r"\b(?:brief|rechnungs|ausstellungs|bescheid|schreibens|beleg)datum\b"
    r"|\bdatum\s+(?:dieses|dieser|des\s+(?:schreibens|bescheid\w*|briefe?s|rechnung)|der\s+rechnung|vom)\b"
    r"|\bab\s+heute\b|\bdate\s+of\s+(?:this|the)\s+(?:letter|invoice|notice)\b|\b(?:invoice|letter)\s+date\b"
    r"|\bfrom\s+today\b",
    re.I,
)
#: Words that name a remedy against a decision: "Einspruch", "Widerspruch", a court action ("Klage", "Anfechtungsklage",
#: "Kündigungsschutzklage" — never "Anklage" or "Beklagte"), "sofortige Beschwerde" or one to lodge ("Beschwerde
#: einlegen"), "Rechtsbehelf", "Rechtsmittel", "objection", "appeal": a period read as of no nature (``other``) whose
#: words name one is an objection's (:func:`_remedy_nature`). A complaint ("Ihre Beschwerde vom …") is none.
_REMEDY_WORDS = re.compile(
    r"\b(?:einspruch|widerspruch|rechtsbehelf|rechtsmittel|objection|appeal)\w*|\bklage\w*|\b\w+(?<!an)klage\b"
    r"|\bsofortige\s+beschwerde\b|\bbeschwerde\s+(?:\w+\s+){0,3}?(?:einlegen|einzulegen|erheben|zu\s+erheben)\b",
    re.I,
)
#: The notice assumed for a contract's end the letter names, when that is all it names: one month, the most
#: a consumer contract concluded since 1 March 2022 may ask (§ 309 Nr. 9 BGB).
END_NOTICE: Final[tuple[int, PeriodUnit]] = (1, "months")
#: How such a receipt's warning starts (the rest names the end and the longer periods).
NOTICE_FOR_END: Final = "The letter gives the day the contract should end"
_SHIFTING_NATURES = ("objection", "payment", "declaration")
_SEND_BY_NATURES = ("objection", "payment", "declaration", "notice")
#: Court orders under the ZPO (and at a labour court, § 46a ArbGG): delivered by the court (§ 180 ZPO),
#: shifted by § 222 Abs. 2 ZPO.
_CIVIL_COURT = ("zpo_692", "zpo_339", "arbgg_46a", "arbgg_59")
#: Statutes whose period runs from formal service (yellow envelope), not from a delivery fiction.
_FORMAL_SERVICE = ("owig_67", "stpo_410", *_CIVIL_COURT)
#: Anchors that name the letter's own date ("ab dem Datum dieses Schreibens", "ab heute"): a court's own
#: period counted from one doesn't run from delivery (§ 221 ZPO lets the court set another start).
_OWN_DATE_ANCHORS = ("document_date", "today")
#: A labour court's orders have one week, not two (§ 46a Abs. 3, § 59 S. 1 ArbGG).
_LABOUR_COURT_RULES = {"zpo_692": "arbgg_46a", "zpo_339": "arbgg_59"}
_CHANNEL_BY_RULE: dict[str, DeliveryChannel] = {
    "de_admin_electronic": "electronic",
    "de_admin_portal": "portal",
}

_ONE_MONTH: tuple[tuple[int, PeriodUnit], ...] = ((1, "months"),)
_ONE_OR_THREE_MONTHS: tuple[tuple[int, PeriodUnit], ...] = ((1, "months"), (3, "months"))
_ONE_WEEK: tuple[tuple[int, PeriodUnit], ...] = ((1, "weeks"),)
_TWO_WEEKS: tuple[tuple[int, PeriodUnit], ...] = ((2, "weeks"),)
_THREE_WEEKS: tuple[tuple[int, PeriodUnit], ...] = ((3, "weeks"),)

# Statutes recognised in DateSpec.legal_basis / text, with their statutory periods (first = the usual
# one; the SGG gives three months when delivered abroad). A DateSpec whose period matches none of them
# is also computed with the usual one, and the earlier date wins.
_STATUTES: list[tuple[re.Pattern[str], str, tuple[tuple[int, PeriodUnit], ...]]] = [
    (re.compile(r"\b355\b[^§]{0,20}\bAO\b", re.I), "ao_355", _ONE_MONTH),
    (re.compile(r"\b70\b[^§]{0,20}\bVwGO\b", re.I), "vwgo_70", _ONE_MONTH),
    (re.compile(r"\b84\b[^§]{0,20}\bSGG\b", re.I), "sgg_84", _ONE_OR_THREE_MONTHS),
    (re.compile(r"\b67\b[^§]{0,20}\bOWiG\b", re.I), "owig_67", _TWO_WEEKS),
    (re.compile(r"\b55\b[^§]{0,20}\bOWiG\b|Anhörungsbogen", re.I), "owig_55", ()),
    (re.compile(r"\b410\b[^§]{0,20}\bStPO\b", re.I), "stpo_410", _TWO_WEEKS),
    (re.compile(r"\b87\b[^§]{0,20}\bSGG\b", re.I), "klage_1_month", _ONE_OR_THREE_MONTHS),
    (re.compile(r"\b74\b[^§]{0,20}\bVwGO\b|\b47\b[^§]{0,20}\bFGO\b", re.I), "klage_1_month", _ONE_MONTH),
    (re.compile(r"\b46a\b[^§]{0,20}\bArbGG\b", re.I), "arbgg_46a", _ONE_WEEK),
    (re.compile(r"\b59\b[^§]{0,20}\bArbGG\b", re.I), "arbgg_59", _ONE_WEEK),
    (re.compile(r"\b69[24]\b[^§]{0,20}\bZPO\b", re.I), "zpo_692", _TWO_WEEKS),
    (re.compile(r"\b(?:339|700)\b[^§]{0,20}\bZPO\b", re.I), "zpo_339", _TWO_WEEKS),
    (re.compile(r"\b4\b[^§]{0,20}\bKSchG\b|Kündigungsschutzklage", re.I), "kschg_4", _THREE_WEEKS),
]
_STATUTE_PERIODS = {rule_id: periods for _, rule_id, periods in _STATUTES}
#: Statutes whose periods run from a letter's arrival (§ 130 BGB) whoever sent it: the three weeks for a
#: Kündigungsschutzklage run from the dismissal's receipt (§ 4 S. 1 KSchG) — a public employer's too —,
#: never from a delivery fiction (:func:`from_arrival`).
_PRIVATE_LAW_STATUTES = ("kschg_4",)
#: The court rules only bind the dates they are about: the objection or court action (and, for a
#: Mahnbescheid, paying instead). A hearing or a severance payment whose wording mentions the court
#: action doesn't follow them.
_STATUTE_NATURES: dict[str, tuple[DateNature, ...]] = {
    "zpo_692": ("objection", "payment", "declaration"),
    "zpo_339": ("objection", "declaration"),
    "arbgg_46a": ("objection", "payment", "declaration"),
    "arbgg_59": ("objection", "declaration"),
    "kschg_4": ("objection", "declaration"),
}
#: How a court's period is counted (its receipt cited the counting rules of the AO, the
#: VwVfG, the StPO and the SGG): § 222 Abs. 1 ZPO points to §§ 187, 188 BGB — at a labour court through
#: § 46 Abs. 2 ArbGG. A Kündigungsschutzklage's three weeks are a period of substantive law: the BGB's alone.
_COURT_COUNTING = {
    "bgb_187_1": "§ 222 Abs. 1 ZPO; § 187 Abs. 1 BGB",
    "bgb_188": "§ 222 Abs. 1 ZPO; § 188 Abs. 1, 2 BGB",
}
_LABOUR_COURT_COUNTING = {
    rule: f"§ 46 Abs. 2 ArbGG; {citation}" for rule, citation in _COURT_COUNTING.items()
}
#: A social court counts under its own act (§ 64 Abs. 1–3 SGG), not § 222 ZPO — the same dates, the right
#: citation.
_SOCIAL_COURT_COUNTING = {"bgb_187_1": "§ 64 Abs. 1 SGG", "bgb_188": "§ 64 Abs. 2 SGG"}
_BGB_COUNTING = {"bgb_187_1": "§ 187 Abs. 1 BGB", "bgb_188": "§ 188 Abs. 1, 2 BGB"}
_SHIFT_RULE_BY_SCOPE: dict[DeliveryScope, str] = {
    "ao": "ao_108_3",
    "vwvfg": "vwvfg_31_3",
    "sgbx": "sgbx_26_3",
}


@dataclass(frozen=True, kw_only=True)
class RentDue:
    """The day a rent was due by before a later rent on the same contract changed it (:mod:`ordnung.recurrence`,
    point 9): the working day its months are dated by (``by_law``: the law's, § 556b Abs. 1 BGB, because its
    lease names no day), else its ``day`` of the month; ``source`` says whose day it is ("the lease's due
    day")."""

    working_day: int | None = None
    day: int | None = None
    by_law: bool = False
    source: str = "the current rent's due day"


@dataclass(frozen=True, kw_only=True)
class RuleContext:
    """Facts outside the DateSpec that a computation needs.

    ``region`` is the holiday region (Land code) of the place where the declaration must be received
    (``Party.region``); ``None`` means only nationwide holidays are used. ``document_date`` is the
    date printed on the letter; ``received_date`` counts only when ``received_confirmed`` is true.
    ``delivery_scope`` comes from the sender's party kind
    (:func:`ordnung.rules.delivery.scope_for_party_kind`). ``recipient_region`` is the Land where the
    person lives (``Profile.region``, only once they chose it): a tax letter's deemed delivery day only
    moves for a regional holiday when it applies at both places (legal research verdict, OFD Cottbus
    2004), and a payment to a private creditor uses the payer's holidays, because money is owed at the
    debtor's home (§§ 269, 270 Abs. 4, 193 BGB; research ``bgb_271_286_2_zahlungsziel_rechnung``).
    ``private_sender`` says the sender is known not to be an authority
    (:func:`ordnung.rules.delivery.is_private_sender`): its letter has no deemed delivery, so a period
    from delivery runs from the day it arrived, and one from a date the letter gives runs from that
    date (:func:`from_arrival`). ``sender_kind`` is the sender's party kind and ``quote`` the sentence
    the period was read from (an item's quote, which may say more than the spec's ``text``): for a kind
    a public body may be filed as (:data:`ordnung.rules.delivery.MAY_BE_PUBLIC_KINDS`), an unknown one,
    or a period whose words name an administrative act, a private sender's late arrival never makes the
    date later than deemed delivery would (``private_sender_late_arrival``).
    ``letter_kind`` is the letter's kind (``Document.kind``), which routes the dates of high-stakes
    letters (:mod:`ordnung.rules.routing`); ``end_date`` is the end of the job or tenancy a termination
    announces. ``court``: the sender is a court (:func:`ordnung.rules.routing.is_court`) — its periods
    run from formal service, never from a delivery fiction (unless the letter counts its own period from
    its own date, which a court may set, § 221 ZPO), and none of its dates is ``high``, whatever kind the
    letter was filed as. ``labour_court``: a labour court, whose orders give one week, not two
    (§ 46a Abs. 3, § 59 ArbGG); ``social_court``: a social court, whose periods count under § 64 SGG.
    ``end_date_grounding``: where ``end_date`` is written — in the
    termination's own sentence (``quote``, also for an end the caller knows), only elsewhere in the letter
    (``letter``: one soft failure) or nowhere in it (``none``: the model's reading alone, like an assumed
    anchor — ``low``); the letter rules that count from the end apply it (:mod:`ordnung.rules.letters`).
    ``ends_on_arrival``: the termination is one without notice period (a dismissal *fristlos*,
    :func:`ordnung.rules.routing.notice_without_period`), so the job ends when it arrives; an end the reading
    gives is that of a notice given in the alternative, which § 38 Abs. 1 SGB III doesn't count from.
    ``in_person``: the payment is made in person — by card or in cash at the appointment, the desk or a
    machine (:func:`ordnung.payments.pays_on_site`) —, so it gets no send-by date: a bank transfer's day
    (§ 675s BGB) means nothing there, the due day is the day. ``collected``: nobody
    transfers it — the sender collects it by direct debit, or the money comes in
    (:func:`ordnung.payments.is_collected_or_incoming`) —, so it gets no send-by date either: the due day is
    the day it is collected or paid in (a direct debit got a transfer's "send by").
    ``rent``: the to-do belongs to the tenancy of a home — its letter is a lease or its contract a rent
    contract (:func:`ordnung.ingest.plan.for_item`) —, so its payments are rent: § 556b Abs. 1 BGB counts
    their working days Monday to Friday (BGH VIII ZR 129/09), and one paid every month that the lease itself
    gives no day is due by the third (:mod:`ordnung.recurrence`, point 8). ``rent_due``: the to-do is a rent
    that changes an earlier one on the same rent contract, and keeps the day that one was due by
    (:class:`RentDue`, :mod:`ordnung.recurrence` point 9); no rule here reads it. ``formal_service``: the letter
    says it is served on the person with a Postzustellungsurkunde (the yellow envelope, § 3 VwZG with §§ 177–182
    ZPO; :func:`ordnung.ingest.gaps.formally_served`): a period from its arrival runs from the date the postman
    wrote on the envelope, so the receipt cites ``pzu`` and the app asks for that date ("When was it delivered?"),
    never for the day the person opened it or picked it up. ``posting_days``: the days the letter itself states
    it was posted ("Zur Post gegeben am …", "Tag der Aufgabe zur Post …"), found in code on its own text
    (:func:`ordnung.ingest.stated_days.stated_posting_days`): deemed delivery counts from such a day
    (:func:`stated_posting_day`), not from the letter's date. ``printed_days``: every day the letter's visible text
    writes in full (:func:`ordnung.ingest.stated_days.printed_days`): an end the reading names for a fixed-term job
    is checked against them. ``posting_word_days``: every day the visible text writes beside a word for sending the
    letter off (:func:`ordnung.ingest.stated_days.posting_word_days`): a later posting day the reading names counts
    only when it is one of them (:func:`stated_posting_day`). ``delivery_days``: the days the letter itself
    states it was delivered ("Zugestellt am …", "am … in Ihren Briefkasten eingeworfen"), found the same way
    (:func:`ordnung.ingest.stated_days.stated_delivery_days`): a period from its arrival whose reading names no
    day counts from such a day (:func:`stated_delivery_day`), not from the letter's date. ``delivery_word_days``: every
    day the visible text writes beside a word for delivering it (:func:`ordnung.ingest.stated_days.delivery_word_days`):
    a delivery day the reading names counts only when it is one of them (:func:`read_delivery_day`; for a deadline
    the law adds, :func:`grounded_delivery_day`). ``told_delivery_day``: a delivery day a caller who read the letter
    itself says it states — the assistant's tool, which never sees the page (:mod:`ordnung.assistant.rules_tools`), and
    a reading's checks that compare its dates as read: a period from arrival whose reading names that day counts from
    it, on the letter's date or later. ``federal_authority``: the
    sender is a federal authority (:func:`ordnung.rules.delivery.is_federal_authority`), whose letters count the
    federal VwVfG's day whatever its Land. ``sender_land_signs``: the Länder the letter gives a sign its sender may be
    in (:func:`ordnung.rules.postcodes.land_signs`) — never the sender's Land, which only the person sets (ADR 0019),
    only a reason to keep an earlier date: an authority whose Land isn't known counts the 3rd day, not the 4th, when
    one of them, or the person's own Land (``recipient_region``), may count it
    (:data:`ordnung.rules.delivery.MAY_COUNT_THREE_DAYS`). ``heir_by_will``: a probate court's letter calls the
    person heir under a will or a contract of inheritance it announces (:func:`ordnung.rules.routing.heir_by_will`):
    the six weeks to renounce start from its letter (§ 1944 Abs. 2 S. 2 BGB); without it they may have started
    earlier, when the person learned of the death (:func:`ordnung.rules.letters._renunciation`). ``matter_days``: the
    days the letter gives for the start of the matter it decides ("Ihr Antrag vom …", "Ihr Widerspruch vom …",
    "Anhörung vom …"; :func:`ordnung.ingest.stated_days.matter_begun_days`): in Baden-Württemberg, Bavaria and
    Mecklenburg-Vorpommern one before the Land's switch keeps the 3rd day (:func:`_newer_matter_note`).
    ``states_third_day``: the letter itself says it counts as delivered on the 3rd day after posting, or only for one way
    of sending it (:func:`ordnung.ingest.stated_days.states_third_day`), which then counts whatever the law gives, the earlier date
    (:func:`_stated_third_day_note`). ``sent_abroad``: the letter's own address block names a country other than Germany
    (:func:`ordnung.ingest.stated_days.addressed_abroad`): a tax letter counts as delivered one month after posting
    (§ 122 Abs. 2 Nr. 2 AO) — unless the person lives in a German Land by their own profile (``recipient_region``):
    then the domestic day, the earlier one, counts and a note names the later (:func:`_abroad_note`).
    ``day_definitions``: what the letter itself says about the days its periods in working days count ("der 24. und der
    31. Dezember gelten nicht als Arbeitstage"), found in code on its own text
    (:func:`ordnung.ingest.day_definitions.day_definitions`): such a period is counted the letter's way
    (:func:`_letters_count`), never one the law or a court sets.
    """

    today: date
    country: str = "DE"
    region: str | None = None
    document_date: date | None = None
    received_date: date | None = None
    received_confirmed: bool = False
    delivery_scope: DeliveryScope | None = None
    recipient_region: str | None = None
    private_sender: bool = False
    sender_kind: str | None = None
    quote: str | None = None
    letter_kind: str | None = None
    end_date: date | None = None
    court: bool = False
    labour_court: bool = False
    social_court: bool = False
    end_date_grounding: Literal["quote", "letter", "none"] = "quote"
    ends_on_arrival: bool = False
    in_person: bool = False
    collected: bool = False
    rent: bool = False
    rent_due: RentDue | None = None
    formal_service: bool = False
    posting_days: tuple[date, ...] = ()
    printed_days: frozenset[date] = frozenset()
    posting_word_days: frozenset[date] = frozenset()
    delivery_days: tuple[date, ...] = ()
    delivery_word_days: frozenset[date] = frozenset()
    told_delivery_day: date | None = None
    federal_authority: bool = False
    sender_land_signs: frozenset[str] = frozenset()
    heir_by_will: bool = False
    matter_days: tuple[date, ...] = ()
    states_third_day: ThirdDayStated = False
    sent_abroad: str | None = None
    day_definitions: tuple[DayDefinition, ...] = ()


@dataclass
class Trace:
    """Collects steps, rule ids, warnings and confidence reasons for one computation.

    Shared by the rules modules; ``soft`` failures lower confidence one level each (two → low),
    a ``hard`` failure makes it low (SPEC § 21 rubric).
    """

    steps: list[ComputationStep] = field(default_factory=list)
    rule_ids: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    soft_failures: int = 0
    hard_failure: bool = False
    region_flagged: bool = False
    #: In BW, BY and MV after their switch: the Land and the day a letter of an older matter counts as delivered
    #: (:attr:`ordnung.rules.delivery.Delivery.older_matter`), for :func:`_older_matter_note`.
    older_matter: tuple[str, date] | None = None
    #: … and when that day was counted, for a matter the letter dates before the switch: the Land and the 4th day
    #: (:attr:`ordnung.rules.delivery.Delivery.newer_matter`), for :func:`_newer_matter_note`.
    newer_matter: tuple[str, date] | None = None
    #: A tax letter addressed abroad: the other day it may count as delivered (posted to an address in Germany, or
    #: abroad for a person who lives in a German Land), for :func:`_abroad_note`.
    other_place: date | None = None
    #: An authority whose Land isn't known, counted with the 4th day: the 3rd, which counts in Hessen and the Saarland
    #: (:attr:`ordnung.rules.delivery.Delivery.third_day`), for :func:`_third_day_note`.
    third_day: date | None = None
    #: The letter's own 3rd day was counted: the 4th, which the law or the sender's Land may count
    #: (:attr:`ordnung.rules.delivery.Delivery.fourth_day`), for :func:`_stated_third_day_note`.
    fourth_day: date | None = None
    #: A step's citation by the procedure its deadline follows, where the catalog's names several (a court's
    #: period is counted under § 222 ZPO, not the AO or the VwVfG: :data:`_COURT_COUNTING`).
    cite: dict[str, str] = field(default_factory=dict)

    def step(self, label: str, d: date | None, rule_id: str) -> None:
        self.steps.append(
            ComputationStep(
                label=label,
                date=d.isoformat() if d else None,
                rule_id=rule_id,
                citation=self.cite.get(rule_id) or catalog.citation(rule_id),
            )
        )
        self.use(rule_id)

    def extend(self, steps: list[ComputationStep]) -> None:
        self.steps.extend(
            step.model_copy(update={"citation": self.cite[step.rule_id]})
            if step.rule_id in self.cite
            else step
            for step in steps
        )
        for rule_id in [s.rule_id for s in steps if s.rule_id]:
            self.use(rule_id)

    def use(self, rule_id: str) -> None:
        """Record that ``rule_id`` was applied (it must exist in the catalog)."""
        catalog.get_rule(rule_id)
        if rule_id not in self.rule_ids:
            self.rule_ids.append(rule_id)

    def soft(self, warning: str) -> None:
        self.soft_failures += 1
        self.warnings.append(warning)

    def hard(self, warning: str) -> None:
        self.hard_failure = True
        self.warnings.append(warning)

    @property
    def confidence(self) -> Confidence:
        if self.hard_failure or self.soft_failures >= 2:
            return "low"
        return "medium" if self.soft_failures == 1 else "high"


@dataclass(frozen=True)
class _Anchor:
    day: date
    source: Literal[
        "document_date",
        "posted",
        "stated_posting",
        "explicit",
        "receipt",
        "stated_receipt",
        "today",
        "deemed",
    ]
    #: the letter was served formally: its arrival is "the day it was delivered" (the envelope's date)
    served: bool = False

    @property
    def phrase(self) -> str:
        """How the anchor reads after "one month after …"."""
        return {
            "document_date": f"the letter's date ({fmt_date(self.day)})",
            "posted": f"posting on {fmt_date(self.day)}",
            "stated_posting": f"posting on {fmt_date(self.day)} (as stated on the letter)",
            "explicit": fmt_date(self.day),
            "receipt": f"the day it was delivered ({fmt_date(self.day)})"
            if self.served
            else f"the day you received it ({fmt_date(self.day)})",
            "stated_receipt": f"delivery on {fmt_date(self.day)} (as stated on the letter)",
            "today": f"today ({fmt_date(self.day)})",
            "deemed": f"the day it would usually count as delivered ({fmt_date(self.day)})",
        }[self.source]

    @property
    def subject(self) -> str:
        """How the anchor reads as the subject of "… counts as delivered on …"."""
        return (
            f"Letter dated {fmt_date(self.day)}"
            if self.source == "document_date"
            else f"Letter sent {fmt_date(self.day)}"
        )


def parse_date(value: str | None) -> date | None:
    """Parse an ISO ``YYYY-MM-DD`` string; ``None`` for missing or invalid values."""
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _statute(
    spec: DateSpec, letter_kind: str | None = None, *, labour_court: bool = False
) -> tuple[str, tuple[tuple[int, PeriodUnit], ...]] | None:
    """The statute the DateSpec cites, else the one its kind of letter gives it (court orders); a court
    rule only for a date of a nature it binds (:data:`_STATUTE_NATURES`). At a labour court an order's
    ZPO rule is the ArbGG's one-week rule (§ 46a Abs. 3, § 59 ArbGG)."""
    haystack = f"{spec.legal_basis or ''} {spec.text}"
    found = next(
        (
            (rule_id, periods)
            for pattern, rule_id, periods in _STATUTES
            if pattern.search(haystack) and spec.nature in _STATUTE_NATURES.get(rule_id, (spec.nature,))
        ),
        None,
    )
    by_kind = routing.kind_statute(letter_kind, spec) if found is None else None
    if by_kind is not None:
        found = by_kind, _STATUTE_PERIODS[by_kind]
    if found is not None and labour_court and found[0] in _LABOUR_COURT_RULES:
        rule_id = _LABOUR_COURT_RULES[found[0]]
        return rule_id, _STATUTE_PERIODS[rule_id]
    return found


def statute_rule(spec: DateSpec) -> str | None:
    """Catalog rule id of the statute named in ``spec.legal_basis`` or ``spec.text``, if recognised."""
    match = _statute(spec)
    return match[0] if match else None


def _same_period(a: tuple[int, PeriodUnit], b: tuple[int, PeriodUnit]) -> bool:
    def in_days(amount: int, unit: PeriodUnit) -> int | None:
        return {"days": amount, "weeks": amount * 7}.get(unit)

    days_a = in_days(*a)
    return a == b or (days_a is not None and days_a == in_days(*b))


def check_regional_holidays(trace: Trace, days: Iterable[date], *, later: bool = True) -> None:
    """Lower confidence (once) if a regional holiday on one of ``days`` could move a date.

    Only used when the holiday region is unknown: nationwide holidays were used. Counted forward,
    that can only give an earlier date, but the person should know the real one may be later. Counted
    backwards (the safe date of a deadline that never moves, a period before an event in weeks or months), a
    regional holiday makes the real date *earlier* (``later=False``): the date shown may then be a day late. A period
    counted back in working days takes the earliest Land's date instead (:func:`_earliest_counted_back`).
    """
    if trace.region_flagged:
        return
    for d in days:
        lands = calendar_de.regional_holiday_lands(d)
        if lands:
            trace.region_flagged = True
            names = ", ".join(calendar_de.REGION_NAMES[code] for code in lands[:3])
            where = (
                "where the deadline would be later"
                if later
                else f"{REGION_EARLIER} — act a working day before it to be safe"
            )
            trace.soft(
                f"{REGION_UNKNOWN} — {fmt_date(d)} is a public holiday in some Länder (e.g. {names}), "
                f"{where}. We used nationwide holidays only."
            )
            return


def check_partial_holidays(
    trace: Trace,
    region: str | None,
    due: date,
    *,
    send_by: date | None = None,
    safe: date | None = None,
    moves: bool = False,
    counted_back_from: date | None = None,
    werktage: bool = False,
) -> None:
    """Warn about each holiday of only part of ``region`` that could move a date shown.

    The calendar does not count those holidays (:func:`ordnung.rules.calendar_de.partial_holidays`):
    where one holds, a date counted back over it is a working day earlier — the date shown a day
    late. That is a send-by or safe date counted back from ``due``, a period counted backwards in
    working days from ``counted_back_from`` (``werktage`` for Werktage), and the safe date of a
    deadline on one (it never moves). A due date on one that ``moves`` to the next working day is
    only later there. Each warning names the holiday, where it holds and which date it moves; the
    confidence stays, as the Land's calendar is the rule and the warning says how to be safe.
    """
    # the spans exclude ``due`` by filtering, not by date arithmetic, which fails at the calendar's ends
    back = [day for day in (send_by, safe) if day is not None]
    for day, name in calendar_de.partial_holidays(region, min(back, default=due), due):
        if day < due:
            _partial_holiday(trace, day, name, region, "the send-by or safe date, counted back over it, is")
    if counted_back_from is not None:
        for day, name in calendar_de.partial_holidays(region, due, counted_back_from, werktage=werktage):
            if day > due:
                _partial_holiday(trace, day, name, region, "this date, counted backwards over it, is")
    for day, name in calendar_de.partial_holidays(region, due, due):
        if safe is not None:
            _partial_holiday(
                trace, day, name, region, "this deadline does not move off it, so the safe date is"
            )
        elif moves:
            _partial_holiday(trace, day, name, region, None)


def _partial_holiday(trace: Trace, day: date, name: str, region: str | None, earlier: str | None) -> None:
    """One partial-holiday warning: ``earlier`` names the date that is a working day earlier there,
    ``None`` says the due date moves a working day later there."""
    place = calendar_de.partial_holiday_place(region, name)
    start = f"{fmt_date(day)} is {name}, a public holiday only in {place}, which is not counted here. Where it holds, "
    if earlier is None:
        trace.warnings.append(
            start + "the due date moves to the next working day; the date shown is the earlier one."
        )
    else:
        trace.warnings.append(
            start + f"{earlier} a working day earlier: act a working day before it to be safe."
        )


def place_region(spec: DateSpec, ctx: RuleContext) -> str | None:
    """Holiday region of the place where the deadline is met (SPEC § 21 "Holidays").

    The sender's (``ctx.region``: the authority's or company's seat), except for a payment to a
    private creditor: money is owed at the debtor's home (§§ 269, 270 Abs. 4 BGB), so § 193 BGB uses
    the payer's holidays (``ctx.recipient_region``; unknown → nationwide only, the earlier date). A
    Kündigungsschutzklage may be filed at the labour court of the employer's seat or of the place of work
    (§ 48 Abs. 1a ArbGG), which may be in another Land: a regional holiday counts only where it holds at
    the employer's seat and where the person lives (the place of work's stand-in) — the joint calendar of
    both Länder (:func:`~ordnung.rules.calendar_de.joint_region`; two different
    Länder gave nationwide holidays and "Holiday region unknown") —, and with either unknown nationwide
    holidays only: the earlier date, with the warning that a Land's holiday may make it later.
    """
    if spec.nature == "payment" and ctx.delivery_scope is None:
        return calendar_de.normalize_region(ctx.recipient_region)
    region = calendar_de.normalize_region(ctx.region)
    statute = _statute(spec, ctx.letter_kind, labour_court=ctx.labour_court)
    if statute is not None and statute[0] == "kschg_4":
        return calendar_de.joint_region(region, ctx.recipient_region)
    return region


def check_one_land_holidays(trace: Trace, region: str | None, days: Iterable[date]) -> None:
    """Warn (once) when one of ``days`` is a holiday in only one Land of a joint calendar
    (:func:`~ordnung.rules.calendar_de.joint_region`): it doesn't count, and the date shown is the earlier
    one."""
    lands = calendar_de.joint_lands(region)
    if len(lands) != 2:
        return
    for d in days:
        held = [land for land in lands if calendar_de.is_holiday(d, land)]
        if len(held) == 1:
            other = next(land for land in lands if land not in held)
            trace.warnings.append(
                f"{fmt_date(d)} is a public holiday in {calendar_de.REGION_NAMES[held[0]]} but not in "
                f"{calendar_de.REGION_NAMES[other]}. {ONE_LAND_HOLIDAY}: the court action can be filed in "
                "either Land (§ 48 Abs. 1a ArbGG), so the date shown is the earlier one."
            )
            return


def _receipt(
    trace: Trace,
    ctx: RuleContext,
    *,
    due: date | None,
    summary: str,
    send_by: date | None = None,
    safe_date: date | None = None,
    region: str | None = None,
) -> ComputationReceipt:
    return ComputationReceipt(
        due_date=due.isoformat() if due else None,
        send_by=send_by.isoformat() if send_by else None,
        safe_date=safe_date.isoformat() if safe_date else None,
        holiday_calendar=calendar_de.holiday_calendar_label(region),
        summary=summary,
        steps=trace.steps,
        rule_ids=trace.rule_ids,
        warnings=trace.warnings,
        confidence=trace.confidence,
    )


def _no_date(trace: Trace, ctx: RuleContext, reason: str) -> ComputationReceipt:
    trace.hard(reason)
    return _receipt(
        trace,
        ctx,
        due=None,
        summary=f"No date could be computed: {reason[0].lower()}{reason[1:]}",
        region=ctx.region,
    )


def older_matter_note(receipt: ComputationReceipt | None) -> str | None:
    """The note of a receipt that names an older matter's earlier deadline and its own send-by date
    (:func:`_older_matter_note`), word for word; ``None`` without one."""
    if receipt is None or OLDER_MATTER_RULE not in receipt.rule_ids:
        return None
    return next((warning for warning in receipt.warnings if OLDER_MATTER in warning), None)


def older_matter_switch(receipt: ComputationReceipt | None) -> str | None:
    """The Land's switch day that note names ("1 January 2025"): a matter begun before it has the earlier deadline."""
    note = older_matter_note(receipt)
    if note is None:
        return None
    return next(
        (switch for _, switch in VWVFG_OLD_PROCEDURES.values() if f"{OLDER_MATTER} {switch}" in note), None
    )


def sending_time_passed(receipt: ComputationReceipt | None) -> bool:
    """Whether a receipt's send-by date is only "today" because the usual time to post has passed
    (:func:`plan_send_by`): a letter posted today may arrive too late, so the date that counts is the due date."""
    return receipt is not None and any(w.startswith(SENDING_TIME_PASSED) for w in receipt.warnings)


def plan_send_by(
    trace: Trace,
    today: date,
    must_arrive_by: date,
    *,
    region: str | None,
    buffer: int,
    what: str = "a letter",
    rule_id: str = "postal_buffer",
    bank: bool = False,
) -> date | None:
    """Latest day to send something so it arrives by ``must_arrive_by``.

    Counts ``buffer`` business days back from the last business day on or before
    ``must_arrive_by`` (so weekend deadlines are treated like the Friday before); with ``bank=True``
    bank business days, which also skip 24 and 31 December. Never earlier than ``today`` (with a
    warning when the usual time has passed); ``None`` if the date itself has passed.
    """
    if must_arrive_by < today:
        trace.warnings.append(f"This date ({fmt_date(must_arrive_by)}) has already passed.")
        return None
    counts = calendar_de.is_bank_business_day if bank else calendar_de.is_business_day
    send_by, remaining = must_arrive_by, buffer
    while not counts(send_by, region):
        send_by -= timedelta(days=1)
    while remaining:
        send_by -= timedelta(days=1)
        if counts(send_by, region):
            remaining -= 1
    if send_by < today:
        trace.warnings.append(
            f"{SENDING_TIME_PASSED} — send it today, by the fastest channel allowed (online, fax or in person)."
        )
        send_by = today
    days = "business day" if buffer == 1 else "business days"
    trace.step(f"Send by {fmt_date(send_by)} to allow {buffer} {days} for {what} to arrive", send_by, rule_id)
    return send_by


def _send_by(
    trace: Trace, ctx: RuleContext, due: date, nature: str, region: str | None, postal_buffer_days: int
) -> date | None:
    if nature == "payment":
        if ctx.in_person or ctx.collected:  # paid on the day, collected or paid in: nothing to transfer ahead
            return None
        return plan_send_by(
            trace,
            ctx.today,
            due,
            region=region,
            buffer=PAYMENT_BUFFER_DAYS,
            what="a bank transfer",
            rule_id="bgb_675s",
            bank=True,
        )
    return plan_send_by(trace, ctx.today, due, region=region, buffer=postal_buffer_days)


def _safe_date(trace: Trace, due: date, region: str | None, *, backward: bool = False) -> date:
    """The working day on or before a deadline that never moves (notice periods, backward periods)."""
    safe = calendar_de.previous_business_day(due, region)
    if safe != due:
        why = reason_phrase(calendar_de.day_kind(due, region))
        if backward:
            label, rule_id = "a period counted backwards never moves to a later day", "backward_no_shift"
        else:
            label, rule_id = "notice deadlines never move to the next working day", "notice_no_shift"
        trace.step(f"{fmt_date(due)} is {why}, but {label}", due, rule_id)
        trace.step(f"Safe date: make sure it arrives by {fmt_date(safe)}", safe, "safe_date")
    return safe


def _end_clause(
    raw: date, final: date, region: str | None, *, safe: date | None = None, backward: bool = False
) -> str:
    why = reason_phrase(calendar_de.day_kind(raw, region))
    if backward:
        return end_clause(raw, final, why, safe=safe, kept="deadlines counted backwards don't move")
    return end_clause(raw, final, why, safe=safe)


def _shift_rule_id(ctx: RuleContext, statute: str | None) -> str:
    if statute in ("owig_67", "stpo_410"):
        return "stpo_43"
    if ctx.court and statute is None and ctx.social_court:
        return "sgg_64"
    if statute in _CIVIL_COURT or (ctx.court and statute is None):
        return "zpo_222"
    if statute == "kschg_4":
        return "bgb_193"
    return _SHIFT_RULE_BY_SCOPE[ctx.delivery_scope] if ctx.delivery_scope else "bgb_193"


def _cite_authority(trace: Trace, ctx: RuleContext) -> None:
    """An authority's date: its procedure law keeps an appointment and would move a weekend deadline
    (§ 108 AO, § 31 VwVfG, § 26 SGB X) — not a court's (ZPO) nor a private sender's."""
    if ctx.delivery_scope is not None and not ctx.court:
        trace.use("authority_deadline")


def _shift_applies(spec: DateSpec) -> bool:
    if spec.nature in ("notice", "appointment"):
        return False
    if spec.nature in _SHIFTING_NATURES:
        return spec.shift_rule != "none"
    return spec.shift_rule == "next_business_day"


def _compute_fixed(
    spec: DateSpec, ctx: RuleContext, trace: Trace, postal_buffer_days: int
) -> ComputationReceipt:
    region = place_region(spec, ctx)
    written = parse_date(spec.date)
    if written is None:
        return _no_date(trace, ctx, "The date in the letter could not be read.")
    if spec.nature == "notice" and names_end(spec.text, ctx.quote):
        return _compute_notice_for_end(ctx, trace, written, region, postal_buffer_days)
    trace.step(f"The date given is {fmt_date(written)}", written, "date_as_written")
    due, safe, moves = written, None, False
    if spec.nature == "notice":
        safe = _safe_date(trace, written, region)
        if region is None:
            check_regional_holidays(trace, [written], later=False)
    elif spec.nature == "appointment":
        _cite_authority(trace, ctx)
    elif spec.shift_rule == "next_business_day":
        due, steps = shift_to_business_day(written, region, _shift_rule_id(ctx, statute_rule(spec)))
        trace.extend(steps)
        moves = True
        if region is None:
            check_regional_holidays(trace, [due])
    elif spec.nature in _SHIFTING_NATURES and not calendar_de.is_business_day(written, region):
        _fixed_on_a_day_off(spec, ctx, trace, written, region)
    send_by = (
        _send_by(trace, ctx, due, spec.nature, region, postal_buffer_days)
        if spec.nature in _SEND_BY_NATURES
        else None
    )
    check_partial_holidays(trace, region, due, send_by=send_by, safe=safe, moves=moves)
    if spec.nature == "notice":
        summary = f"The notice must arrive by {_end_clause(written, written, region, safe=safe)}."
    else:
        summary = f"The date given is {_end_clause(written, due, region)}."
    return _receipt(trace, ctx, due=due, summary=summary, send_by=send_by, safe_date=safe, region=region)


def _fixed_on_a_day_off(
    spec: DateSpec, ctx: RuleContext, trace: Trace, written: date, region: str | None
) -> None:
    """A fixed objection, payment or declaration date on a Saturday, Sunday or holiday that isn't moved: kept as
    written, with a note that it may legally be a working day later.

    A day an authority set as a deadline's end moves to the next working day by law (§ 108 Abs. 3 AO, § 31 Abs. 3
    S. 1 VwVfG, § 26 Abs. 3 S. 1 SGB X), and so does a day a payment or a declaration is due on under private law
    (§ 193 BGB) — unless the authority named that very day as the end, pointing to the rule (§ 31 Abs. 3 S. 2
    VwVfG, § 26 Abs. 3 S. 2 SGB X), or set a Termin, which holds on a weekend too (§ 31 Abs. 5 VwVfG, § 108 Abs. 5
    AO). The letter's words decide which, so the written day stays: the earlier, safe date. While the reading left
    it open (``shift_rule: auto``) the legal date may be later, so it is a soft failure — please check, not
    ``high``. Only a note, as before:

    * a day someone said never moves (``shift_rule: none``): the reading, the person who set it, or code filing the
      letter's own day (:mod:`ordnung.ingest.gaps.dropped_dates`);
    * a payment nobody transfers by a deadline — collected by direct debit, paid in, or paid on site
      (``ctx.collected``, ``ctx.in_person``).
    """
    later = calendar_de.next_business_day(written, region)
    open_to_check = spec.shift_rule == "auto" and not (ctx.collected or ctx.in_person)
    note = trace.soft if open_to_check else trace.warnings.append
    note(
        f"{fmt_date(written)} is not a working day. If this deadline was set by an authority or is a "
        f"payment or declaration deadline, it may legally move to {fmt_date(later)}; we keep the "
        "date as written to be safe."
    )
    _cite_authority(trace, ctx)


def names_end(*texts: str | None) -> bool:
    """Whether a notice's words name its date as the day the contract should end ("rechtzeitig zum
    31.03.2027 kündigen", "mit Wirkung zum …", "effective …"), not the day the notice must arrive: some
    end wording (:data:`_END_WORDS`) and no arrival wording ("bis zum", "eingehen", "vorliegen", "reach",
    "receive" …: :data:`_ARRIVAL_WORDS`) in the date's text or its sentence."""
    words = " ".join(text for text in texts if text)
    return bool(_END_WORDS.search(words)) and not _ARRIVAL_WORDS.search(words)


def _compute_notice_for_end(
    ctx: RuleContext, trace: Trace, end: date, region: str | None, postal_buffer_days: int
) -> ComputationReceipt:
    """A notice for the end of a contract the letter names (:func:`names_end`): the letter doesn't say how
    long before that day the notice must arrive, so Ordnung counts back :data:`END_NOTICE` (one month, the
    most a consumer contract concluded since March 2022 may ask, § 309 Nr. 9 BGB) and marks the date ``low``
    (Please check) with a warning naming the longer periods — a flat, an insurance or an older contract may
    ask up to three months. The contract's own notice period, if shorter, gives a later day (policy)."""
    amount, unit = END_NOTICE
    trace.step(f"The letter names {fmt_date(end)} as the day the contract should end", end, "date_as_written")
    arrive_by = latest_receipt_for(end, amount, unit)
    trace.step(
        f"With {notice_phrase(fmt_period(amount, unit))}, the most a consumer contract may ask, the "
        f"cancellation must arrive by {fmt_date(arrive_by)}",
        arrive_by,
        "bgb_309_9_new",
    )
    trace.hard(
        f"{NOTICE_FOR_END} ({fmt_date(end)}), not the day your cancellation must arrive. We assumed "
        f"{notice_phrase(fmt_period(amount, unit))}, the most a consumer contract may ask (§ 309 Nr. 9 BGB) — "
        "check the contract's notice period: it may be shorter, and a flat, an insurance or a contract from "
        "before March 2022 may ask up to three months."
    )
    safe = _safe_date(trace, arrive_by, region)
    if region is None:
        check_regional_holidays(trace, [arrive_by], later=False)
    send_by = _send_by(trace, ctx, safe, "notice", region, postal_buffer_days)
    check_partial_holidays(trace, region, arrive_by, send_by=send_by, safe=safe, moves=False)
    summary = (
        f"To end the contract on {fmt_date(end)}, the cancellation must arrive by "
        f"{_end_clause(arrive_by, arrive_by, region, safe=safe)}."
    )
    return _receipt(
        trace, ctx, due=arrive_by, summary=summary, send_by=send_by, safe_date=safe, region=region
    )


def stated_posting_day(read: date | None, ctx: RuleContext) -> date | None:
    """The posting day a deemed delivery counts from when the letter states one later than its date.

    The law counts from the day the letter was handed to the post (§ 122 Abs. 2 Nr. 1 AO, § 41 Abs. 2 VwVfG,
    § 37 Abs. 2 SGB X), and the letter's date stands in for it only while that day is unknown: it can only be
    the same or later. A day the letter states for itself is that day, when it is after the letter's date and at
    most :data:`POSTING_DAY_SPAN` days later (:func:`_in_posting_span`):

    * a day code found beside a sending word (``ctx.posting_days``, ``ordnung.ingest.stated_days``), when the reading
      (``read``: the spec's ``anchor_date``) names that day, the letter's date or none — code's day wins;
    * else the later day the reading names, when it is grounded (:func:`_why_not_grounded`): the letter writes it
      beside a word for sending it, and code found no posting day at all, so nothing on the letter contradicts it —
      counted from, but "please check" (:func:`_read_posting_counted`): code didn't find it in a wording it knows.

    A reading naming another later day than the one found, a later day that isn't grounded, two different days
    found, or no letter's date: ``None``, and the engine keeps the letter's date, one level less confident
    (:func:`_resolve_anchor`, :func:`_later_posting_kept`).
    """
    written = ctx.document_date
    if written is None:
        return None
    found = {day for day in ctx.posting_days if _in_posting_span(day, written)}
    if read is not None and read != written:
        grounded = not ctx.posting_days and not _why_not_grounded(read, written, ctx)
        return read if read in found or grounded else None
    return found.pop() if len(found) == 1 else None


def _in_posting_span(day: date, written: date) -> bool:
    """Whether ``day`` may be the posting day of a letter dated ``written``: after it, at most
    :data:`POSTING_DAY_SPAN` days later — a later one is no posting day of this letter's, or a misread date."""
    return written < day <= written + timedelta(days=POSTING_DAY_SPAN)


def _why_not_grounded(read: date, written: date, ctx: RuleContext) -> str:
    """Why the later posting day a reading names can't be counted from, or ``""`` when it can. It must be in the
    span (:func:`_in_posting_span`), written on the letter's visible text beside a word for sending it
    (``ctx.posting_word_days``: never only as the day it counts as delivered, a due day, an appointment, an e-mail's
    header or a day stamped as received), and not the day the letter says it was delivered (``ctx.delivery_days``).
    The reading may misread a date or name one the letter gives for something else; a day the letter writes as its
    posting day is the letter's, not the model's."""
    if not _in_posting_span(read, written):
        return f"that is more than {POSTING_DAY_SPAN} days after it"
    if read in ctx.delivery_days:
        return "the letter gives that as the day it was delivered"
    if read not in ctx.posting_word_days:
        return "that date wasn't found in the letter's text beside a word for sending it"
    return ""


def _read_posting_counted(day: date, ctx: RuleContext, trace: Trace) -> None:
    """A soft failure when deemed delivery counts from a later posting day only the reading names
    (:func:`stated_posting_day`): the letter writes it beside a word for sending it, but in a wording code doesn't
    know as a posting day (``ctx.posting_days``). Counted from it, the date may be later than counted from the
    letter's date: "please check", never ``high``."""
    if day in ctx.posting_days or ctx.document_date is None:
        return
    trace.soft(
        f"We count from {fmt_date(day)}, the posting day as read from the letter, later than its date "
        f"({fmt_date(ctx.document_date)}). Please check that the letter gives this as the day it was posted."
    )


def _later_posting_kept(read: date | None, ctx: RuleContext, trace: Trace) -> None:
    """A soft failure when deemed delivery counts from the letter's date though the reading or the letter names a
    later posting day that :func:`stated_posting_day` could not count from: the reading's day isn't grounded
    (:func:`_why_not_grounded`) or the letter states another one, or the letter states two days or one more than
    :data:`POSTING_DAY_SPAN` days after its date. The letter's date is the earliest plausible start, so the date is
    never late — but if the later day is the real one, the legal deadline is later too: the date is "please check",
    not ``high``."""
    written = ctx.document_date
    if written is None:
        return
    if read is not None and read > written:
        states = " and ".join(fmt_date(day) for day in sorted(set(ctx.posting_days) - {read}))
        why = f"the letter states {states}" if states else _why_not_grounded(read, written, ctx)
        what = (
            f"The letter as read names {fmt_date(read)} as the posting day, later than its date "
            f"({fmt_date(written)})"
        )
    else:
        later = sorted({day for day in ctx.posting_days if day > written})
        if not later:
            return
        days = " and ".join(fmt_date(day) for day in later)
        what = f"The letter states {days} as the posting day, later than its date ({fmt_date(written)})"
        why = (
            "it states more than one"
            if len(later) > 1
            else f"that is more than {POSTING_DAY_SPAN} days after it"
        )
    trace.soft(
        f"{what}, but {why}. If a later day is when it was really posted, the deadline may be a few days later — we "
        "count from the letter's date to be safe. Please check the posting day on the letter."
    )


def _earlier_posting_counted(read: date, ctx: RuleContext, trace: Trace) -> None:
    """A soft failure when deemed delivery counts from a posting day the reading names before the letter's date and
    the letter doesn't state (``ctx.posting_days``): a letter is posted on its date or later, so the day may be
    misread or another document's. The earlier day never gives a late date, but counted from the letter's own date
    the legal deadline may be later: "please check", not ``high``."""
    written = ctx.document_date
    if written is None or read in ctx.posting_days:
        return
    trace.soft(
        f"The letter as read names {fmt_date(read)} as the posting day, before its date ({fmt_date(written)}); a "
        "letter is posted on its date or later. We count from the earlier day to be safe — counted from the letter's "
        "date, the deadline may be a few days later. Please check the posting day on the letter."
    )


def stated_delivery_day(ctx: RuleContext) -> date | None:
    """The delivery day a period from arrival counts from when its reading names none but the letter states one.

    A served court order's periods run from its service (§ 692 Abs. 1 Nr. 3, § 339 Abs. 1 ZPO), a private
    declaration's from its arrival (§ 130 BGB), and the letter's date stands in only while that day is unknown.
    A day the letter states for itself (``ctx.delivery_days``, found in code on its own text: the server's note,
    a messenger's line) is that day — when it is on the letter's date or at most :data:`DELIVERY_DAY_SPAN` days
    later, and the only such day. Two different days, or no letter's date: ``None``, and the engine keeps the
    letter's date (:func:`_resolve_anchor`). A letter whose own date is missing has nothing to hold the day against: the
    only delivery day it states counts, unless it is still to come (please check). The
    deadlines the law adds (``ordnung.rules.routing``) never have a day of their own, so this is the day they count
    from too.
    """
    written = ctx.document_date
    if written is None:
        days = set(ctx.delivery_days)
        return days.pop() if len(days) == 1 and max(days) <= ctx.today else None
    found = {day for day in ctx.delivery_days if 0 <= (day - written).days <= DELIVERY_DAY_SPAN}
    return found.pop() if len(found) == 1 else None


def grounded_delivery_day(read: Iterable[date], ctx: RuleContext) -> date | None:
    """The delivery day a deadline the law adds counts from when the reading names one and the letter's stated
    days settle none (:func:`stated_delivery_day`).

    The law's deadlines (``ordnung.rules.routing.derived_deadlines``) have no day of their own; without a stated
    delivery day they count from the letter's date, the earliest plausible start (``low``, asking for the day). A
    day the reading gives for the letter's arrival (``read``: a period's ``receipt`` anchor, a key fact about its
    delivery) counts instead when it is grounded: on the letter's date or at most :data:`DELIVERY_DAY_SPAN` days
    later, the only such day the reading names, and written on the letter's visible text beside a word for
    delivering it (``ctx.delivery_word_days``: never a day something else is handed over, sent or due) —
    or, when code found days of its own in that span (two different ones: none settled), one of them. The model may
    misread a date or name one the letter gives for something else: counted from such a day, the date would be
    later than the law's. No letter's date: ``None``.
    """
    written = ctx.document_date
    if written is None:
        return None
    named = {day for day in read if 0 <= (day - written).days <= DELIVERY_DAY_SPAN}
    found = {day for day in ctx.delivery_days if 0 <= (day - written).days <= DELIVERY_DAY_SPAN}
    grounded = named & found if found else named & ctx.delivery_word_days
    return grounded.pop() if len(named) == 1 and grounded else None


def read_delivery_day(read: date | None, ctx: RuleContext) -> date | None:
    """The delivery day a period from arrival or service counts from when its reading names one (``read``: the
    spec's ``anchor_date``): only when the letter writes it as that day — grounded as a delivery day the law adds a
    deadline from is (:func:`grounded_delivery_day`: on the letter's date or at most :data:`DELIVERY_DAY_SPAN` days
    later, beside a word for delivering it, and one of the days code found when it found any). Without the letter's
    date, a day written beside such a word. The model may misread a date, or take one the letter gives for something
    else — a due day, an appointment, a day printed anywhere: counted from it, the date would be later than the
    law's. A day a caller who read the letter says it states (``ctx.told_delivery_day``) counts on the letter's date
    or later. ``None`` when the reading names none or it isn't grounded (:func:`_why_not_delivered`)."""
    if read is None:
        return None
    if read == ctx.told_delivery_day:
        return read if ctx.document_date is None or read >= ctx.document_date else None
    if ctx.document_date is None:
        return read if read in ctx.delivery_word_days or read in ctx.delivery_days else None
    return read if grounded_delivery_day([read], ctx) == read else None


def _why_not_delivered(read: date, ctx: RuleContext) -> str:
    """Why the delivery day a reading names isn't counted from (:func:`read_delivery_day`)."""
    written = ctx.document_date
    if written is not None and read < written:
        return f"that is before the letter's date ({fmt_date(written)})"
    if written is not None and (read - written).days > DELIVERY_DAY_SPAN:
        return f"that is more than {DELIVERY_DAY_SPAN} days after the letter's date ({fmt_date(written)})"
    stated = sorted(
        day
        for day in set(ctx.delivery_days) - {read}
        if written is None or 0 <= (day - written).days <= DELIVERY_DAY_SPAN
    )
    if stated:
        return f"the letter states {' and '.join(fmt_date(day) for day in stated)}"
    return "that date wasn't found in the letter's text beside a word for delivering it"


def _read_delivery_not_counted(
    read: date | None, named: date | None, ctx: RuleContext, trace: Trace, then: date, what: str
) -> None:
    """A soft failure when a period from arrival doesn't count from the delivery day its reading names because the
    letter doesn't write it as one (:func:`read_delivery_day`): it counts from ``then`` instead (``what`` it is) —
    the day the letter states, or the letter's date (the earliest plausible start). Nothing when that is the day the
    reading names (the letter's date read as its delivery day: unstated, which the date's own warning says)."""
    if read is None or named is not None or read == then:
        return
    trace.soft(
        f"The letter as read names {fmt_date(read)} as the day it was delivered, but {_why_not_delivered(read, ctx)}. "
        f"We count from {what} to be safe — please check the day it arrived."
    )


def from_stated_delivery(receipt: ComputationReceipt | None) -> bool:
    """Whether a receipt counts from a delivery day the letter itself states, as its summary or a step says.

    Only the engine's own words prove it: a date the person set, a later month of a repeating payment and the date of
    the letter's own notice kept over the reading's say nothing of an assumed arrival either."""
    if receipt is None or receipt.due_date is None:
        return False
    return any(STATED_DELIVERY.search(text) for text in (receipt.summary, *(s.label for s in receipt.steps)))


def _resolve_anchor(
    spec: DateSpec, ctx: RuleContext, trace: Trace, *, served: bool = False
) -> _Anchor | None:
    anchor = spec.anchor
    if anchor is None:
        if ctx.document_date is None:
            trace.hard("The letter doesn't say from when the period runs, and its date is missing.")
            return None
        trace.soft(
            "The letter doesn't say from when the period runs; we counted from the letter's date, "
            "the earliest plausible start."
        )
        return _Anchor(ctx.document_date, "document_date")
    if anchor == "today":
        return _today_anchor(ctx, trace)
    if anchor == "explicit_date":
        explicit = parse_date(spec.anchor_date)
        if explicit is None:
            trace.hard("The start date of the period could not be read.")
            return None
        return _Anchor(explicit, "explicit")
    if anchor == "receipt":
        read = parse_date(spec.anchor_date)
        named = read_delivery_day(read, ctx)
        stated = named or stated_delivery_day(ctx)
        if stated is not None:
            # The letter itself states the delivery day (e.g. "zugestellt am …" / the date written on a
            # Postzustellungsurkunde envelope): that is the legal start, not an assumption — unless the
            # person entered another day, then the earlier of the two counts. A day only the reading names counts
            # only when the letter writes it as that day (read_delivery_day).
            _read_delivery_not_counted(
                read, named, ctx, trace, stated, f"{fmt_date(stated)}, the day it states"
            )
            if named is None and ctx.document_date is None:
                trace.soft(
                    f"The letter's own date is missing, so we counted from the one delivery day it states "
                    f"({fmt_date(stated)}) — please check that this is the day it was delivered."
                )
            return _against_entered(_Anchor(stated, "stated_receipt"), ctx, trace)
        if ctx.received_confirmed and ctx.received_date:
            return _Anchor(ctx.received_date, "receipt", served=served)
        if ctx.document_date is None:
            trace.hard(NEEDS_DELIVERY_WARNING if served else NEEDS_ARRIVAL_WARNING)
            return None
        written = ctx.document_date
        _read_delivery_not_counted(
            read, named, ctx, trace, written, f"the letter's date ({fmt_date(written)})"
        )
        trace.hard(ASSUMED_DELIVERY_WARNING if served else ASSUMED_RECEIPT_WARNING)
        return _Anchor(ctx.document_date, "document_date")
    if anchor == "deemed_delivery":
        posted = parse_date(spec.anchor_date)
        stated = stated_posting_day(posted, ctx)
        if stated is not None:
            _read_posting_counted(stated, ctx, trace)
            return _Anchor(stated, "stated_posting")
        if posted is not None and (ctx.document_date is None or posted < ctx.document_date):
            _earlier_posting_counted(posted, ctx, trace)
            return _Anchor(posted, "posted")
        _later_posting_kept(posted, ctx, trace)
    if ctx.document_date is None:
        trace.hard("The letter's date is missing, so this date can't be computed.")
        return None
    return _Anchor(ctx.document_date, "document_date")


def from_arrival(spec: DateSpec, ctx: RuleContext) -> DateSpec:
    """The period :func:`~ordnung.rules.due.compute_due` counts: without deemed delivery when the sender is no authority.

    For ``ctx.private_sender`` (and a relative period whose letter names none of the remedy statutes,
    which only authorities' decisions and courts' orders have, nor a court rule its kind of letter gives
    it; never for a court's letter) — and for a private-law period such as the Kündigungsschutzklage's
    (:data:`_PRIVATE_LAW_STATUTES`) whoever sent it: a dismissal is a declaration under private law that
    takes effect when it arrives (§ 130 BGB, § 4 S. 1 KSchG), from a city or a university as from a
    company —, ``anchor: deemed_delivery`` becomes ``receipt`` — a
    posting day in ``anchor_date`` is no arrival day, so it is dropped — and a delivery rule on a period
    from the letter's or another date is dropped: that period keeps its date (the letter says it runs
    from there), so its arrival day is never asked for. Without a confirmed arrival day a period from
    arrival runs from the letter's date, never later than with deemed delivery; a confirmed one after
    the day a letter usually counts as delivered does not move it later either when the sender may be a
    public body after all (``private_sender_late_arrival`` in :func:`~ordnung.rules.due.compute_due`). Words
    alone never bring deemed delivery back: counted from arrival, the date is never later than with it.
    Anything else is returned unchanged (the same object), so callers can tell whether it applied
    (and by the anchor, which of the two).
    """
    statute = _statute(spec, ctx.letter_kind, labour_court=ctx.labour_court)
    private_law = statute is not None and statute[0] in _PRIVATE_LAW_STATUTES
    if ctx.court or spec.type != "relative" or not (private_law or (ctx.private_sender and statute is None)):
        return spec
    if spec.anchor == "deemed_delivery":
        return spec.model_copy(update={"anchor": "receipt", "anchor_date": None, "delivery_rule": "none"})
    if spec.delivery_rule != "none" and spec.anchor in ("document_date", "explicit_date"):
        return spec.model_copy(update={"delivery_rule": "none"})
    return spec


def _against_entered(named: _Anchor, ctx: RuleContext, trace: Trace) -> _Anchor:
    """A start the reading names (a stated delivery day, a court order's explicit start) checked against
    the day the person entered: the earlier of the two counts (SPEC § 21, the earliest plausible date),
    and a soft warning names both — the reading may have misread a hand-written envelope date, or the
    person may have entered the day they opened it."""
    received = ctx.received_date if ctx.received_confirmed else None
    if received is None or received == named.day:
        return named
    if received < named.day:
        trace.soft(
            f"You entered {fmt_date(received)} as the day it was delivered; the letter as read names "
            f"{fmt_date(named.day)}. We count from the earlier day, the one you entered."
        )
        return _Anchor(received, "receipt", served=True)
    trace.soft(
        f"The letter as read names {fmt_date(named.day)} as the start; you entered {fmt_date(received)} as the "
        f"day it was delivered. We count from the earlier day, {fmt_date(named.day)} — check both against "
        "the letter (a court's letter: the date on the yellow envelope)."
    )
    return named


def _today_anchor(ctx: RuleContext, trace: Trace) -> _Anchor:
    """A letter's "today" is the day it was written: its date, never the (later) day it is processed.

    Counting from the processing day would move the deadline later on every reprocess, and that day is
    neither stated in the letter nor confirmed by the person (SPEC § 21 rubric). Without the letter's date,
    the day the person entered as its arrival is the latest it can be dated (a court's letter: its envelope
    date), and only then the processing day — both with a warning that the real deadline may be earlier.
    """
    written = ctx.document_date
    if written is None and ctx.received_confirmed and ctx.received_date and ctx.received_date < ctx.today:
        # the letter can be dated at the latest the day it arrived: nearer its real date than today
        trace.hard(_undated_note(ctx.received_date))
        return _Anchor(ctx.received_date, "receipt")
    if written is None:
        trace.hard(
            "The letter counts from 'today', but its date is missing, so we counted from today — the real "
            "deadline may be earlier. Check the letter's date."
        )
        return _Anchor(ctx.today, "today")
    if written > ctx.today:
        trace.soft(
            f"The letter counts from 'today' but is dated later ({fmt_date(written)}); we counted from today, "
            "the earlier day."
        )
        return _Anchor(ctx.today, "today")
    trace.soft(
        f"The letter counts from 'today'; we took that to be the letter's date ({fmt_date(written)}), the "
        "earliest plausible start."
    )
    return _Anchor(written, "document_date")


def _land_signs(ctx: RuleContext, *, backward: bool = False) -> frozenset[str]:
    """The Länder the letter gives a sign its sender may be in (``RuleContext.sender_land_signs``) and the person's
    own: an authority that writes to someone is most often of their own town or Land. A period counted ``backward``
    from the delivery day ends later from a later day, so then the Länder that may count the 3rd day too
    (:data:`~ordnung.rules.delivery.MAY_COUNT_THREE_DAYS`): an authority whose Land isn't known keeps the 3rd day,
    the earlier date (:func:`ordnung.rules.delivery.resolve_delivery`)."""
    own = calendar_de.normalize_region(ctx.recipient_region)
    signs = ctx.sender_land_signs | {own} if own else ctx.sender_land_signs
    return signs | MAY_COUNT_THREE_DAYS if backward else signs


def _lives_in_germany(ctx: RuleContext) -> bool:
    """The person's own profile names a German Land they live in (none chosen, or another country: no)."""
    return ctx.country == "DE" and calendar_de.normalize_region(ctx.recipient_region) is not None


def _apply_delivery(
    spec: DateSpec,
    ctx: RuleContext,
    trace: Trace,
    anchor: _Anchor,
    region: str | None,
    *,
    backward: bool = False,
) -> tuple[date, str]:
    """Deemed delivery counted from ``anchor``; returns the event day and the summary's first clause. A period
    counted ``backward`` from it keeps the earlier 3rd day for an authority whose Land isn't known
    (:func:`_land_signs`)."""
    if spec.delivery_rule == "none":
        trace.soft("The letter didn't say how it was sent; we assumed ordinary post.")
    channel = _CHANNEL_BY_RULE.get(spec.delivery_rule, "post")
    scope = ctx.delivery_scope
    if scope is None:
        trace.soft(
            "We couldn't tell which law governs this sender, so the delivery day was not moved off "
            "weekends (the earliest plausible date)."
        )
    stand_in = {
        "document_date": " (the letter's date; the real posting day can only be later)",
        "stated_posting": " (as stated on the letter)",
    }.get(anchor.source, "")
    trace.step(f"Posting day: {fmt_date(anchor.day)}{stand_in}", anchor.day, "posting_day")
    delivery_region = region
    if scope == "ao" and calendar_de.normalize_region(ctx.recipient_region) != region:
        delivery_region = None  # regional holidays only count when they apply at both places
    arrived = ctx.received_date if ctx.received_confirmed else None
    # a month instead of four days only for a letter posted to an address abroad, never for a person who lives in a
    # German Land; counted back from the delivery day, the domestic day is the earlier one
    addressed_abroad = scope == "ao" and channel == "post" and ctx.sent_abroad is not None and not backward
    abroad = addressed_abroad and not _lives_in_germany(ctx)
    delivery = resolve_delivery(
        anchor.day,
        scope=scope,
        channel=channel,
        region=delivery_region,
        abroad=abroad,
        arrived=arrived,
        federal=ctx.federal_authority,
        may_be_in=_land_signs(ctx, backward=backward),
        begun=min(ctx.matter_days, default=None),
        begun_last=max(ctx.matter_days, default=None),
        states_third_day=ctx.states_third_day,
    )
    if addressed_abroad:
        trace.other_place = resolve_delivery(
            anchor.day,
            scope=scope,
            region=delivery_region,
            abroad=not abroad,
            states_third_day=ctx.states_third_day,
        ).day
    trace.older_matter = delivery.older_matter
    trace.newer_matter = delivery.newer_matter
    trace.third_day = delivery.third_day
    trace.fourth_day = delivery.fourth_day
    trace.extend(delivery.steps)
    if delivery.uncertainty:
        trace.soft(delivery.uncertainty)
    if scope == "ao" and delivery_region is None:
        _check_fiction_day(trace, delivery.day, region, calendar_de.normalize_region(ctx.recipient_region))
    no_shift = None
    if scope != "ao" and not calendar_de.is_business_day(delivery.raw_day, region):
        no_shift = "this day does not move for this kind of letter"
    clause = delivery_clause(anchor.subject, delivery.raw_day, delivery.day, no_shift_note=no_shift)
    received = ctx.received_date if ctx.received_confirmed else None
    if received is not None and received < anchor.day:
        trace.soft(
            f"The letter arrived on {fmt_date(received)}, before its printed date — we count from the "
            "day it arrived to be safe. You may be able to get more time (Wiedereinsetzung)."
        )
        trace.step(f"Counting from the day it arrived, {fmt_date(received)}", received, "early_receipt")
        return received, f"The letter arrived on {fmt_date(received, year=False)}, before its printed date"
    if received is not None and received < delivery.day:
        trace.step(
            f"It arrived on {fmt_date(received)}, earlier than that — this does not change the date",
            received,
            "early_receipt",
        )
    return delivery.day, clause


def _stated_posting_note(
    read: DateSpec, ctx: RuleContext, trace: Trace, anchor: _Anchor, due: date, postal_buffer_days: int
) -> None:
    """Counted from the posting day the letter states (:func:`stated_posting_day`): the date counted from the
    letter's own date, the stand-in had it stated none, when that is earlier — acting by it is on time either way."""
    if anchor.source != "stated_posting" or ctx.document_date is None:
        return
    alone = replace(ctx, posting_days=())
    earlier = _compute_relative(
        read.model_copy(update={"anchor_date": None}), alone, Trace(), postal_buffer_days
    ).due_date
    if earlier is None or earlier >= due.isoformat():
        return
    trace.warnings.append(
        f"The letter states it was posted on {fmt_date(anchor.day)}, later than its date "
        f"({fmt_date(ctx.document_date)}), and the period counts from posting. Counted from the letter's date it "
        f"would end on {fmt_date(date.fromisoformat(earlier))}: acting by then is on time either way."
    )


def _check_fiction_day(trace: Trace, day: date, region: str | None, recipient: str | None) -> None:
    """Flag a tax letter's delivery day that may move for a regional holiday we could not apply.

    The holidays where the person lives decide (OFD Cottbus 2004); the engine only applies one that
    holds at both places, so a holiday at the person's home alone is flagged, one at the tax office alone
    is not.
    """
    if recipient is not None:
        if calendar_de.is_holiday(day, recipient):
            trace.soft(
                f"{fmt_date(day)} {HOME_HOLIDAY} ({calendar_de.REGION_NAMES[recipient]}); "
                "tax offices may then count the letter as delivered a working day later, so the deadline may "
                "be later too. We kept the earlier date."
            )
    elif region is None:
        check_regional_holidays(trace, [day])
    elif calendar_de.is_holiday(day, region):
        trace.soft(
            f"{fmt_date(day)} {TAX_OFFICE_HOLIDAY}; if you live in the same Land, the "
            "letter counts as delivered a working day later and the deadline may be later too."
        )


class _Count(NamedTuple):
    """A period as a deadline is counted with it: its length, the day of the month it then ends on when the
    letter names one (``DateSpec.day_of_month``: :func:`_on_day_of_month`), and the days the letter leaves out of its
    count of working days (:func:`_letters_count`)."""

    amount: int
    unit: PeriodUnit
    day: int | None = None
    left_out: tuple[DaySpan, ...] = ()


def _month_day(end: date, day: int | None) -> date:
    """``end`` moved to ``day`` of its month, a day the month lacks to its last (:func:`_on_day_of_month`)."""
    if day is None:
        return end
    return end.replace(day=min(day, days_in_month(end.year, end.month)))


def _month_day_phrase(day: int) -> str:
    """How the day of the month a period ends on reads: "to the end of that month", "to the 15th of that month"."""
    return "to the end of that month" if day == 31 else f"to the {ordinal(day)} of that month"


#: Words that name the month before the event (or so many months before its month), not a count of months back from
#: it: "bis zum Ende des Vormonats", "am 15. des vorangehenden Monats", "zum Ende des Monats vor Kursbeginn",
#: "zum Monatsende vor dem Umzug", "by the end of the previous month", "the month before the course" — never "zwei
#: Monate vor Kursbeginn zum Monatsende" or "one month before the course", a period counted back.
_MONTH_BEFORE_NAMED = re.compile(
    r"vormonat\w*|vorjahr\w*|(?:vorangegangen|vorangehend|vorhergehend|vorherig|vorig)\w*\s+(?:kalender)?(?:monat|jahr)\w*"
    r"|\b(?:monat|jahr)(?:s|es)\s+vor\b|\bmonats(?:ende|letzten|ersten)\s+vor\b"
    r"|\b(?:previous|preceding|prior)\s+(?:calendar\s+)?(?:month|year)\b"
    r"|\bthe\s+(?:calendar\s+)?(?:month|year)\s+(?:before|preceding|prior\s+to)\b",
    re.IGNORECASE,
)
#: Words that count months or years back from the event: "zwei Monate vor Kursbeginn", "einen Monat vor dem Termin",
#: "two months before the course".
_MONTHS_COUNTED_BACK = re.compile(
    r"\b(?:\d{1,2}|ein(?:en|em|er)?|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf)\s+"
    r"(?:kalender)?(?:monat|jahr)(?:e|en)?\s+vor\b"
    r"|\b(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+(?:calendar\s+)?"
    r"(?:month|year)s?\s+(?:before|prior\s+to|ahead\s+of)\b",
    re.IGNORECASE,
)


def _words(spec: DateSpec, ctx: RuleContext) -> str:
    """A period's own words: its DateSpec's wording and its item's quote (``RuleContext.quote``)."""
    return f"{spec.text}\n{ctx.quote or ''}"


def month_before_named(text: str) -> bool:
    """Whether a backward period's words name the month before the event (:data:`_MONTH_BEFORE_NAMED`: "Ende des
    Vormonats") rather than count months back from it: then its end is that day of the month so many months before the
    event's own month, wherever in its month the event falls."""
    return bool(_MONTH_BEFORE_NAMED.search(text)) and not _MONTHS_COUNTED_BACK.search(text)


def months_counted_back(text: str) -> bool:
    """Whether a backward period's words count months or years back from the event (:data:`_MONTHS_COUNTED_BACK`:
    "zwei Monate vor Kursbeginn zum Monatsende")."""
    return bool(_MONTHS_COUNTED_BACK.search(text))


def _on_day_of_month_before(trace: Trace, latest: date, day: int) -> date:
    """A period counted back that ends on a day of a month ("zwei Monate vor Kursbeginn zum Monatsende"): that day of
    the month at or before the latest day it may arrive (``latest``) — never later than the period counted, which
    would leave less than its length (§§ 187, 188 BGB by analogy). Two months before Thu 1 Apr 2027 must arrive by
    Sun 31 Jan 2027, so at a month's end by Sun 31 Jan 2027; before Thu 15 Apr 2027 by Sun 14 Feb, so Sun 31 Jan."""
    moved = _month_day(latest, day)
    if moved > latest:
        moved = _month_day(latest.replace(day=1) - timedelta(days=1), day)
    trace.step(
        capitalize_first(f"{_month_day_noun(day)} on or before it: {fmt_date(moved)}"), moved, "bgb_192"
    )
    return moved


def _month_day_noun(day: int) -> str:
    """The day of a month a period ends on, as a noun: "the end of a month", "the 15th of a month"."""
    return "the end of a month" if day == 31 else f"the {ordinal(day)} of a month"


def _on_day_of_month(trace: Trace, end: date, day: int | None) -> date:
    """A period's end moved to the day of its month the letter names ("bis zum Ende des auf den Zugang folgenden
    Monats": one month, then that month's end; "am 15. des Folgemonats": one month, then that month's 15th).

    The end of a month is its last day, its middle the 15th (§ 192 BGB); ``DateSpec.day_of_month`` gives the end as
    31, and a day the month lacks is its last day, as when a period ends there (§ 188 Abs. 3 BGB). Only then does
    the end move off a weekend or holiday, where the engine moves it (§ 193 BGB and its siblings).
    """
    if day is None:
        return end
    moved = _month_day(end, day)
    trace.step(capitalize_first(f"{_month_day_phrase(day)}: {fmt_date(moved)}"), moved, "bgb_192")
    return moved


def _date_from(start: date, period: _Count, region: str | None, shift: bool) -> date:
    """The end of a period counted forward from ``start`` (on its day of the month, if any), moved off a weekend or
    holiday if ``shift``."""
    end, _ = add_period(start, period.amount, period.unit, region=region, left_out=period.left_out)
    end = _month_day(end, period.day)
    return calendar_de.next_business_day(end, region) if shift else end


#: Words of a period the sender doesn't set: a provision (never the rules for counting themselves, §§ 186–193 BGB, which
#: a reading or a letter cites for its own period too), a law by name, "gesetzliche Frist", a collective or works
#: agreement — or a court, an authority that "hat Ihnen eine Frist von … gesetzt" in someone else's letter, or a right a
#: law or a contract gives (to give notice, withdraw, object, pay the rent by the 3rd working day).
_SET_BY_LAW = re.compile(
    r"§{1,2}(?![§\s]*(?:18[6-9]|19[0-3])\b)|\bgesetzlich\w*\s+(?:\w+\s+)?\w*frist"
    r"|\bgesetzlich\s+(?:vorgeschrieb|vorgeseh|festgeleg|bestimm)|\bstatutory\s+(?:\w+\s+)?(?:period|deadline)"
    r"|\b\w*gesetz(?:e?s|buch\w*)?\b|\b\w*tarifvertr|\b(?:betriebs|dienst)vereinbarung|\b\w*gerichts?\b"
    r"|\b(?:by|under)\s+(?:the\s+)?(?:law|statute)\b|\bcollective\s+agreement|\bcourt\b"
    r"|\b\w*(?:behörde|(?<!ges)amt|kasse|jobcenter)\s+(?:\w+\s+){0,3}(?:hat|verlangt|fordert|setzt|gibt|gewährt)\b"
    r"|\b(?:kündig|widerruf|widersprech|einwendung|beschwerde|anfecht|miete\b|terminat|revoke|withdraw)",
    re.IGNORECASE,
)
#: A word of a citation of those rules for counting alone ("§§ 187 Abs. 1, 188 BGB").
_COUNTING_CITED = re.compile(
    r"18[6-9]|19[0-3]|\d{1,2}|bgb|abs|absatz|satz|s|nr|alt|ff?|und|bis|i|v|m", re.IGNORECASE
)
#: The natures whose period a sender may count its own way: one it sets itself for an answer or a payment.
_OWN_COUNT_NATURES = ("payment", "declaration", "other")
#: Why a definition of the days a period counts did not make its date later (:data:`~ordnung.rules.own_days.Doubt`).
_NOT_COUNTED_SO: dict[Doubt, str] = {
    "unread": "we couldn't read which days",
    "unclear": "it may not mean this period",
    "too_many": "that would leave out more than a month of days",
    "law": "this may be a period set by law or by a court, or agreed in a contract, which a letter can't count its own way",
}


class _LettersCount(NamedTuple):
    """A period in working days the letter itself says how to count (:func:`_letters_count`): what it says
    (``own``), and the period counted ``plain`` (as if it said nothing), the ``letters`` way, and as it is ``used``."""

    own: DayDefinition
    plain: _Count
    letters: _Count
    used: _Count


def _letters_count(
    spec: DateSpec, ctx: RuleContext, period: _Count, statute: str | None
) -> _LettersCount | None:
    """``period`` counted the way the letter says it counts its working days (:func:`ordnung.rules.own_days.own_days`:
    "der 24. und der 31. Dezember gelten nicht als Arbeitstage", "als Werktage gelten Montag bis Freitag"), ``None``
    when it says nothing about it. Whoever sets a period may say how it counts (§ 186 BGB) — but only its own: not a
    period the law sets, a court's, a remedy's, a notice period or a rent's working day (§ 573c Abs. 1, § 556b Abs. 1
    BGB). There, as with a definition not read for certain, only what makes the date earlier is counted
    (:func:`ordnung.rules.own_days.counted_with`) and :func:`_letters_count_note` says so."""
    own = own_days(ctx.day_definitions, period.amount, period.unit, ctx.quote)
    if own is None:
        return None
    if own.doubt is None and not _sets_it_itself(spec, ctx, statute):
        own = replace(own, doubt="law")

    def counted(said: DayDefinition) -> _Count:
        unit, left_out = counted_with(said, period.unit, backward=period.amount < 0)
        return period._replace(unit=unit, left_out=left_out)

    return _LettersCount(own, period, counted(replace(own, doubt=None)), counted(own))


def _sets_it_itself(spec: DateSpec, ctx: RuleContext, statute: str | None) -> bool:
    """Whether the sender sets the period itself, for an answer or a payment: nothing in the to-do, its sentence or its
    ``legal_basis`` ("§ 5 Abs. 1 EFZG") names a law, a court or an agreement, but the rules for counting alone."""
    basis = spec.legal_basis or ""
    words = f"{_words(spec, ctx)}\n{basis}"
    return (
        statute is None
        and not ctx.court
        and not ctx.rent
        and spec.nature in _OWN_COUNT_NATURES
        and not _REMEDY_WORDS.search(words)
        and not _SET_BY_LAW.search(words)
        and all(_COUNTING_CITED.fullmatch(word) for word in re.findall(r"[^\W_]+", basis))
    )


def _letters_count_step(
    trace: Trace, found: _LettersCount, first: date, last: date, region: str | None
) -> None:
    """The step naming what the letter says about the days it counts, and which working days from ``first`` to
    ``last`` were left out for it (none when it changes nothing)."""
    used, werktage = found.used, found.used.unit == "werktage"
    days = [
        day
        for day in (first + timedelta(days=i) for i in range((last - first).days + 1))
        if calendar_de.counts_day(day, region, werktage=werktage)
        and not calendar_de.counts_day(day, region, werktage=werktage, left_out=used.left_out)
    ]
    said = []
    if used.unit != found.plain.unit:
        said.append("Saturdays are counted" if werktage else "Saturdays are not counted")
    if days:
        said.append(f"{_day_list(days)} {'is' if len(days) == 1 else 'are'} left out")
    if said:
        trace.step(
            f"The letter says how it counts its days (“{found.own.words}”): {' and '.join(said)}",
            None,
            "letter_counts_days",
        )


def _day_list(days: list[date]) -> str:
    """Days in a row: "Thu 24 Dec and Thu 31 Dec 2026"; of more than six the first three and the last."""
    *first, last = [fmt_date(day, year=False) for day in days]
    if len(days) > 6:
        first = [*first[:3], f"{len(days) - 4} more"]
    end = f"{last} {days[-1].year}"
    return f"{', '.join(first)} and {end}" if first else end


def _letters_count_note(
    trace: Trace, found: _LettersCount, shown: date, plain: date, letters: date, *, backward: bool
) -> None:
    """What the person should know about a count the letter defines: that the date ``shown`` is later than a plain
    count of working days gives (``plain``) — or, when the definition couldn't be followed, why not and the date it
    would give (``letters``): one level less confident, please check. Days code can't tell say nothing counted forward,
    where the plain date is the earlier one, but may make a date counted ``backward`` earlier than the one shown."""
    own = found.own
    if own.doubt is None:
        if shown > plain:
            says = "counts Saturdays" if backward else "leaves days out of its own count"
            trace.warnings.append(
                f"The letter {says} (“{own.words}”). A plain count of working days would "
                f"end on {fmt_date(plain)}: acting by then is on time either way."
            )
        return
    untold = own.doubt in ("unread", "too_many")
    if letters == shown == plain and not (backward and untold):
        return
    then = "" if untold or letters == shown else f" Counted the letter's way it would be {fmt_date(letters)}."
    if backward and untold:
        kept = "The date may be earlier than the one shown, so act earlier to be safe"
    else:
        kept = "We kept the earlier date"
    trace.soft(
        f"The letter says how it counts its days (“{own.words}”), but {_NOT_COUNTED_SO[own.doubt]}. {kept} — "
        f"please check.{then}"
    )


def _older_matter_note(
    ctx: RuleContext,
    trace: Trace,
    due: date,
    periods: list[_Count],
    region: str | None,
    shift: bool,
    nature: str,
    postal_buffer_days: int,
) -> None:
    """In Baden-Württemberg, Bavaria and Mecklenburg-Vorpommern a matter begun before the switch to the 4th day keeps
    the 3rd (§ 102b LVwVfG, Art. 98 BayVwVfG, § 120a VwVfG M-V) — for the Land's own procedure law only, and a
    letter rarely shows when its matter began: the date stays the 4th day's, and a note names the deadline from the
    3rd when it is earlier, with its own send-by date, one level less confident. ``periods`` are those the
    deadline was counted with (the letter's, and the law's when they differ: the earlier end counts)."""
    if trace.older_matter is None:
        return
    land, day = trace.older_matter
    earlier = min(_date_from(day, period, region, shift) for period in periods)
    if earlier >= due:
        return
    provision, switch = VWVFG_OLD_PROCEDURES[land]
    trace.soft(
        f"In {calendar_de.REGION_NAMES[land]} {OLDER_MATTER} {switch} keeps the old 3-day rule ({provision}) "
        "when an authority of the Land or a municipality there decides it under the Land's own procedure law. If "
        "so, and this matter began earlier (you applied or were heard before that day), the letter counts as "
        f"delivered on {fmt_date(day)} and the deadline is {fmt_date(earlier)}"
        + _act_by(ctx, earlier, nature, region, postal_buffer_days)
    )
    trace.use(OLDER_MATTER_RULE)


def _newer_matter_note(
    ctx: RuleContext, trace: Trace, due: date, periods: list[_Count], region: str | None, shift: bool
) -> None:
    """In Baden-Württemberg, Bavaria and Mecklenburg-Vorpommern, when the letter gives a day before the switch to the
    4th day for the start of its matter (``ctx.matter_days``: the application, the hearing, the objection), the 3rd day
    counts (§ 102b LVwVfG, Art. 98 BayVwVfG, § 120a VwVfG M-V). Code finds that day in the letter's words, and one it
    gives for another matter keeps the earlier date all the same: the note names the deadline from the 4th day, one
    level less confident — please check."""
    if trace.newer_matter is None:
        return
    land, day = trace.newer_matter
    later = min(_date_from(day, period, region, shift) for period in periods)
    if later == due:
        return
    provision, switch = VWVFG_OLD_PROCEDURES[land]
    trace.soft(
        f"The letter puts the start of its matter on {fmt_date(min(ctx.matter_days))} at the latest, before "
        f"{calendar_de.REGION_NAMES[land]} moved to the 4-day rule on {switch}, so we counted the old 3rd day "
        f"({provision}). If this matter really began later, the letter counts as delivered on {fmt_date(day)} and the "
        f"deadline is {fmt_date(later)} — please check."
    )


def _stated_third_day_note(
    ctx: RuleContext,
    trace: Trace,
    due: date,
    periods: list[_Count],
    region: str | None,
    shift: bool,
    channel: DeliveryChannel,
    *,
    backward: bool,
) -> None:
    """The letter itself says it counts as delivered on the 3rd day after posting, and that day was counted where the law
    counts the 4th (:attr:`ordnung.rules.delivery.Delivery.fourth_day`): the old rule may still hold — for an older
    matter in Baden-Württemberg, Bavaria or Mecklenburg-Vorpommern, in Hessen, or in a Land whose rule isn't known — or
    the office prints an old text (the law's 4th day then holds whatever the letter says, and its wrong instruction may
    even give a year, § 58 Abs. 2 VwGO, which Ordnung doesn't count on). The date is never later than the letter's own
    words; the note says so and names the deadline from the 4th day, one level less confident — please check. None when
    both days give the same deadline. A period counted ``backward`` ends later from the 4th day, by up to a day."""
    if trace.fourth_day is None:
        return
    ends = "the date may be a day later"
    if not backward:
        later = min(_date_from(trace.fourth_day, period, region, shift) for period in periods)
        if later == due:
            return
        ends = f"the deadline is {fmt_date(later)}"
    land = calendar_de.normalize_region(ctx.region)
    general = ctx.delivery_scope in (None, "vwvfg") and not ctx.federal_authority
    then = f"the letter counts as delivered on {fmt_date(trace.fourth_day)} and {ends}"
    if general and land in VWVFG_OLD_PROCEDURES:
        provision, switch = VWVFG_OLD_PROCEDURES[land]
        why = (
            f"{calendar_de.REGION_NAMES[land]} keeps it for a matter begun before {switch} ({provision}). For one begun "
            f"later the law counts the 4th day: then {then} — please check when yours began."
        )
    elif general and land not in VWVFG_FOUR_DAY_FROM:
        why = (
            "Authorities in Hessen and the Saarland may still count it, and in some Länder older matters do. Federal law "
            f"and the other Länder have counted the 4th day since 2025: by it {then} — please check."
        )
    else:
        since = VWVFG_FOUR_DAY_FROM[land] if general and land else FOUR_DAY_RULE_FROM
        why = (
            f"That is the old rule: for letters sent since {fmt_date(since)} the law counts the 4th day "
            f"({fourth_day_law(ctx.delivery_scope, channel, land if general else None)}). By that law {then}. We show the earlier date, by the "
            "letter's own words — please check."
        )
    trace.soft(f"{THIRD_DAY_STATED} {why}")


def _abroad_note(
    ctx: RuleContext, trace: Trace, periods: list[_Count], region: str | None, shift: bool
) -> None:
    """A tax letter whose address block names another country counts as delivered one month after posting
    (§ 122 Abs. 2 Nr. 2 AO), weeks after the 4th day of a letter posted in Germany. Code read the country in the
    address block, so the note names the deadline by the other day, one level less confident — please check: the
    domestic one, or, for a person whose profile names a German Land (the domestic day counted), the later one."""
    if trace.other_place is None:
        return
    other = fmt_date(min(_date_from(trace.other_place, period, region, shift) for period in periods))
    if not _lives_in_germany(ctx):
        trace.soft(
            f"The letter is addressed to {ctx.sent_abroad}, so we counted one month after posting. If it was posted "
            f"to an address in Germany, the deadline is {other} — please check the address on the letter."
        )
        return
    trace.soft(
        f"The letter seems to be addressed to {ctx.sent_abroad}, but you live in Germany, so we counted it as posted "
        "here. A tax letter posted to an address abroad counts as delivered one month after posting: then the "
        f"deadline is {other}. We kept the earlier date — please check the address on the letter."
    )


def _third_day_note(
    ctx: RuleContext,
    trace: Trace,
    due: date,
    periods: list[_Count],
    region: str | None,
    shift: bool,
    nature: str,
    postal_buffer_days: int,
) -> None:
    """An authority's letter whose Land isn't known counts the 4th day, the rule of the federal VwVfG and of every
    Land but Hessen (§ 41 Abs. 2 HVwVfG: the 3rd) and the Saarland (whose rule could not be read: Ordnung counts the
    3rd), when nothing on the letter points to them (:func:`ordnung.rules.delivery.resolve_delivery`). The date stays
    the 4th day's; when the 3rd gives an earlier deadline, a note names it with its own send-by date, one level less
    confident — please check — as for an older matter in Baden-Württemberg, Bavaria or Mecklenburg-Vorpommern
    (:func:`_older_matter_note`), which the note names too: it keeps the 3rd day."""
    if trace.third_day is None:
        return
    earlier = min(_date_from(trace.third_day, period, region, shift) for period in periods)
    if earlier >= due:
        return
    *first, last = (calendar_de.REGION_NAMES[land] for land in VWVFG_OLD_PROCEDURES)
    older = f"{', '.join(first)} or {last}"
    trace.soft(
        f"{FOURTH_DAY_COUNTED} If it is in Hessen or the Saarland (or, for a matter begun before their switch to the "
        f"4th day, in {older}), the letter counts as delivered on {fmt_date(trace.third_day)} and the deadline is "
        f"{fmt_date(earlier)}" + _act_by(ctx, earlier, nature, region, postal_buffer_days)
    )
    trace.use("vwvfg_land_days")


def _act_by(
    ctx: RuleContext, deadline: date, nature: str, region: str | None, postal_buffer_days: int
) -> str:
    """How a note naming an earlier deadline ends: when to send, counted as the receipt counts its own send-by
    date (:func:`_send_by`), so that posting on the receipt's send-by day is never what the note asks."""
    if deadline < ctx.today:
        return ", which has already passed."
    scratch = Trace()  # the receipt's own steps and warnings stay the later date's
    send = (
        _send_by(scratch, ctx, deadline, nature, region, postal_buffer_days)
        if nature in _SEND_BY_NATURES
        else None
    )
    if send is None:
        return ": act by then to be safe."
    if any(warning.startswith(SENDING_TIME_PASSED) for warning in scratch.warnings):
        return ": it must arrive by then, so send it today by the fastest channel allowed (online, fax or in person)."
    return f": it must arrive by then, so send it by {fmt_date(send)}."


def _late_receipt_note(
    ctx: RuleContext,
    trace: Trace,
    event: date,
    due: date,
    period: _Count,
    region: str | None,
    shift: bool,
) -> None:
    """The note on a confirmed arrival after the deemed delivery day: the date from it, once shown.

    None when the arrival day gives the same date (a weekend or holiday between the two days).
    """
    received = ctx.received_date if ctx.received_confirmed else None
    if received is None or received <= event:
        return
    alt = _date_from(received, period, region, shift)
    if alt == due:
        return
    trace.warnings.append(
        f"{TOLD_ARRIVAL} {fmt_date(received)}, after the day it legally counts as delivered "
        f"({fmt_date(event)}). If you can show that (keep the envelope), the deadline may be "
        f"{fmt_date(alt)} instead — we still show the earlier, safe date." + _still_open(ctx, due, alt)
    )
    trace.use("late_receipt")


def _served(spec: DateSpec, ctx: RuleContext, trace: Trace) -> _Anchor | None:
    """The start of a period that runs from formal service, whatever anchor the letter was read with.

    The delivery day the person entered (the envelope date, § 180 ZPO) counts — unless the reading
    names a start of its own (an explicit start, or a delivery day on or after the letter's date) that
    is earlier: then that one, with a warning naming both (:func:`_against_entered`). Without either,
    as the anchor says (the letter's date, the earliest plausible start — :func:`_formal_service_note`
    asks for the envelope date). A day the letter states it was served on (:func:`stated_delivery_day`: "Zugestellt
    am …") is such a start whatever anchor was read — a later day entered may be the day the letter was picked up or
    opened —, one level lower when it was read as counted from the day it would usually count as delivered or from
    the letter's date."""
    explicit = parse_date(spec.anchor_date) if spec.anchor == "explicit_date" else None
    if explicit is not None:
        return _against_entered(_Anchor(explicit, "explicit"), ctx, trace)
    stated = read_delivery_day(parse_date(spec.anchor_date), ctx) if spec.anchor == "receipt" else None
    if stated is not None or (spec.anchor == "receipt" and stated_delivery_day(ctx) is not None):
        return _resolve_anchor(spec, ctx, trace, served=True)
    found = stated_delivery_day(ctx) if spec.anchor in ("deemed_delivery", "document_date") else None
    if found is not None:
        # the page states the day it was served ("Zugestellt am …"): the start, whatever the reading counted from
        how = (
            "the day it would usually count as delivered"
            if spec.anchor == "deemed_delivery"
            else "the letter's date"
        )
        trace.soft(
            f"Read as counted from {how}, but the letter states the day it was served ({fmt_date(found)}): its period "
            "runs from that day. We count from it — please check it."
        )
        return _against_entered(_Anchor(found, "stated_receipt"), ctx, trace)
    if ctx.received_confirmed and ctx.received_date:
        if spec.anchor in _OWN_DATE_ANCHORS and ctx.document_date is None:
            trace.hard(_undated_note(ctx.received_date))
        return _Anchor(ctx.received_date, "receipt", served=True)
    return _resolve_anchor(spec, ctx, trace, served=True)


def _undated_note(received: date) -> str:
    """Why a period the letter counts from its own date ("ab heute") ran from the day it arrived."""
    return (
        f"The letter counts from its own date, which is missing; we counted from {fmt_date(received)}, the day "
        "you entered as its arrival — the latest it can be dated, so the real deadline may be earlier. Check "
        "the letter's date."
    )


def _formal_service_note(trace: Trace, spec: DateSpec, anchor: _Anchor, statute: str) -> None:
    """Fines, penal orders and court orders run from formal service, which the letter's date can only
    precede. A court order's envelope date is its start (§ 180 ZPO) even while it is unknown."""
    if anchor.source in ("explicit", "receipt", "stated_receipt") or spec.anchor == "receipt":
        if statute in _CIVIL_COURT:
            trace.use("zpo_180")
        return  # known, or already asked for ("when did it arrive?")
    if statute in _CIVIL_COURT:
        trace.use("zpo_180")
        trace.soft(
            "The period runs from delivery (Zustellung): the date the postman wrote on the yellow "
            f"envelope (§ 180 ZPO). We counted from {anchor.phrase}, which can only be earlier — "
            f"{ENTER_ENVELOPE_DATE}."
        )
        return
    trace.soft(
        "The period runs from formal delivery: the date written on the yellow envelope, or for an "
        "Übergabe-Einschreiben the 4th day after posting (§ 4 Abs. 2 VwZG). We counted from "
        f"{anchor.phrase}, which can only be earlier — {ENTER_ENVELOPE_DATE}."
    )


def _period(spec: DateSpec) -> tuple[int, PeriodUnit] | str:
    """A relative period's amount and unit, or why it cannot be computed at all."""
    if spec.amount is None or spec.unit is None:
        return "The length of the period could not be read."
    if abs(spec.amount) > MAX_PERIOD[spec.unit]:
        return f"A period of {fmt_period(spec.amount, spec.unit)} can't be right — please check the letter."
    return spec.amount, spec.unit


def period_problem(spec: DateSpec) -> str | None:
    """Why a relative period cannot be computed at all (its length unreadable or implausible), else ``None``:
    then :func:`~ordnung.rules.due.compute_due` gives no date and applies no other rule."""
    found = _period(spec)
    return found if isinstance(found, str) else None


def may_be_public(spec: DateSpec, ctx: RuleContext) -> bool:
    """Whether a sender filed as private may be a public body after all.

    That a sender is no authority is read from its kind, name and words, not known: a municipal
    utility's Gebührenbescheid may be filed as a ``utility``, a statutory health insurer as an
    ``insurer`` (:data:`ordnung.rules.delivery.MAY_BE_PUBLIC_KINDS`; an unknown kind counts as one), and
    a letter filed under any kind may name an administrative act in the period's own words — its
    ``text`` and ``legal_basis``, and ``ctx.quote``, the sentence it was read from
    (:func:`ordnung.rules.delivery.shows_administrative_act`). Those words are no proof (a firm may
    write "nach Bekanntgabe der Preiserhöhung"), so they never bring deemed delivery back
    (:func:`from_arrival`); they only keep a late arrival from moving the date later.
    """
    return (
        ctx.sender_kind is None
        or ctx.sender_kind in MAY_BE_PUBLIC_KINDS
        or shows_administrative_act(f"{spec.legal_basis or ''} {spec.text} {ctx.quote or ''}")
    )


#: How a letter's own day reads by how it was sent: posted, sent electronically, or put in a portal.
_SENT_ON: dict[DeliveryChannel, str] = {
    "post": "posted on",
    "electronic": "sent on",
    "portal": "made available on",
}


@dataclass(frozen=True)
class _LateArrival:
    """A private sender's confirmed arrival after the day its letter would usually count as delivered.

    ``later`` is the date counted from the arrival day (``None`` for a period counted backwards)."""

    arrived: date
    posted: _Anchor
    channel: DeliveryChannel
    deemed: date
    later: date | None

    @property
    def usually(self) -> str:
        """How the capped start reads: "a letter dated … usually counts as delivered (…)"."""
        what = "dated" if self.posted.source == "document_date" else _SENT_ON[self.channel]
        usual = fmt_date(self.deemed)
        return f"a letter {what} {fmt_date(self.posted.day)} usually counts as delivered ({usual})"


def _private_late_arrival(
    read: DateSpec,
    ctx: RuleContext,
    arrived: date,
    region: str | None,
    *,
    period: _Count,
    place: str | None,
    shift: bool,
) -> _LateArrival | None:
    """A private sender's confirmed arrival day that the period does not run from, else ``None``.

    For a sender that :func:`may_be_public`, an arrival day after the day the letter ``read`` would
    count as delivered from an unknown authority (:func:`ordnung.rules.delivery.resolve_delivery`
    without a scope, with the letter's signs of a Land, :func:`_land_signs`: the day Ordnung counts such a
    letter from) does not move the start later — the earliest plausible date (SPEC § 21). Both readings
    count from the later arrival only once it is shown: a private
    sender's letter takes effect when it arrives (§ 130 Abs. 1 BGB), and an authority's counts from a
    later arrival too (§ 41 Abs. 2 S. 3 VwVfG, § 122 Abs. 2 AO, § 37 Abs. 2 S. 3 SGB X).
    :func:`_private_late_note` says so and gives the date from the arrival day. A kind no public body
    goes by (a gym, a landlord, a bank …) whose words name no administrative act counts from the day it
    arrived — and so does any sender's letter when a ``period`` running forward ends on the same date
    from either day (a weekend or holiday in between): there is nothing to cap and nothing to warn about.
    """
    if not may_be_public(read, ctx):
        return None
    posted = _resolve_anchor(read, ctx, Trace())
    if posted is None:
        return None
    channel = _CHANNEL_BY_RULE.get(read.delivery_rule, "post")
    signs = _land_signs(ctx, backward=period.amount < 0)
    deemed = resolve_delivery(
        posted.day,
        scope=None,
        channel=channel,
        region=region,
        arrived=arrived,
        may_be_in=signs,
        states_third_day=ctx.states_third_day,
    ).day
    if arrived <= deemed:
        return None
    if period.amount < 0:
        return _LateArrival(arrived, posted, channel, deemed, None)
    later = _date_from(arrived, period, place, shift)
    if later == _date_from(deemed, period, place, shift):
        return None
    return _LateArrival(arrived, posted, channel, deemed, later)


def _private_late_note(trace: Trace, ctx: RuleContext, late: _LateArrival, due: date) -> None:
    """The warning for a late arrival the period did not run from, in place of "runs from the day it
    arrived", with one level less confidence: the sender's kind was read, and the later date may hold."""
    later = late.later
    may_be = f"may be {fmt_date(later)}" if later is not None else "may be later"
    trace.soft(
        f"{TOLD_ARRIVAL} {fmt_date(late.arrived)}, later than {late.usually}. If you can show that (keep the "
        f"envelope), the deadline {may_be}, whether or not the sender is an authority; we show the earlier, "
        "safe date." + _still_open(ctx, due, later)
    )


def _still_open(ctx: RuleContext, due: date, later: date | None) -> str:
    """A late-arrival note's last words when the date shown has passed but the one from arrival has not."""
    if later is None or due >= ctx.today or later < ctx.today:
        return ""
    return " The earlier date has passed, the later one has not: the deadline may still be open."


#: Letters from a court: none of their dates is ever ``high`` (brief C1, SPEC § 21).
_COURT_LETTERS = ("court_payment_order", "enforcement_order")
_COURT_LETTER_NOTE = (
    "This date is on a court order. Ordnung's date is information, not legal advice — get advice (see the "
    "card on this letter)."
)
#: Any other letter from a court (not filed as a court order).
_COURT_SENDER_NOTE = (
    "This is a court's letter: its periods usually run from delivery (Zustellung, the date on the yellow "
    "envelope), never from a 4-day rule. Ordnung's date is information, not legal advice — get advice if "
    "a lot is at stake."
)
#: What each court deadline means for the person (a soft note: court dates are never ``high``).
_COURT_NOTES: dict[str, str] = {
    "zpo_692": (
        "This is a court deadline. Ordnung's date is information, not legal advice — if you don't owe the "
        "money, object in time and get advice (see the card on this letter)."
    ),
    "zpo_339": (
        "This is a court deadline that can't be extended (Notfrist), and the order can be enforced "
        "meanwhile. Get advice now (see the card on this letter)."
    ),
    "arbgg_46a": (
        "This is a labour court's deadline: one week, not two (§ 46a Abs. 3 ArbGG). Ordnung's date is "
        "information, not legal advice — if you don't owe the money, object in time and get advice."
    ),
    "arbgg_59": (
        "This is a labour court's deadline that can't be extended: one week (Notfrist, § 59 ArbGG), and the "
        "order can be enforced meanwhile. Get advice now (see the card on this letter)."
    ),
    "kschg_4": (
        "This is the deadline for a court action at the labour court (Kündigungsschutzklage). Ordnung "
        "can't draft or file it — get advice now from a union, an employment lawyer or the court's "
        "Rechtsantragstelle."
    ),
}


def _court_notes(trace: Trace, spec: DateSpec, ctx: RuleContext) -> None:
    """Court deadlines and every date on a court order are never ``high``, whatever the DateSpec's
    type: a soft note says why, and the court rule is cited. Only a date of a nature the court rule
    binds is one (:func:`_statute`): a hearing or a severance payment that mentions the court action
    is not."""
    statute = (_statute(spec, ctx.letter_kind, labour_court=ctx.labour_court) or (None, ()))[0]
    if statute in _COURT_NOTES:
        trace.use(statute)
        trace.soft(_COURT_NOTES[statute])
    elif ctx.letter_kind in _COURT_LETTERS:
        trace.soft(_COURT_LETTER_NOTE)
    elif ctx.court:
        trace.soft(_COURT_SENDER_NOTE)
    if statute in ("zpo_692", "arbgg_46a"):
        trace.warnings.append(
            "A late objection still counts until the enforcement order is issued (§ 694 ZPO) — but don't "
            "rely on that."
        )


def counts_from_delivery(spec: DateSpec, ctx: RuleContext) -> bool:
    """Whether a period's words count it from the letter's delivery — its notification, service, arrival or receipt
    (:data:`_FROM_DELIVERY`: "nach Bekanntgabe", "ab Zustellung", "nach Zugang dieses Schreibens", "after receipt")
    — and not from its own date (:data:`_FROM_OWN_DATE`: "ab dem Datum dieses Schreibens", "nach Rechnungsdatum"):
    its ``text`` when that names either, else its item's sentence (``ctx.quote``)."""
    for words in (spec.text, ctx.quote):
        own = bool(words and _FROM_OWN_DATE.search(words))
        delivery = bool(words and _FROM_DELIVERY.search(words))
        if own or delivery:
            return delivery and not own
    return False


def _remedy_nature(spec: DateSpec, ctx: RuleContext) -> DateSpec:
    """A period read as of no particular kind (``nature: other``) whose words name a remedy (:data:`_REMEDY_WORDS`:
    "Einspruch", "Widerspruch", "Klage", "objection") is the deadline for one: an objection's, which the law moves
    off a weekend or holiday (§ 193 BGB, § 108 Abs. 3 AO, § 31 Abs. 3 VwVfG, § 26 Abs. 3 SGB X, § 222 Abs. 2 ZPO)
    and which gets a send-by day. Its spec's ``text``, ``legal_basis`` and its item's sentence (``ctx.quote``) are
    its words. Anything else is returned unchanged (the same object)."""
    words = " ".join(text for text in (spec.text, spec.legal_basis, ctx.quote) if text)
    if spec.nature != "other" or not _REMEDY_WORDS.search(words):
        return spec
    return spec.model_copy(update={"nature": "objection"})


def _from_service(spec: DateSpec, ctx: RuleContext, trace: Trace) -> DateSpec:
    """A period of a letter served with a Postzustellungsurkunde (``ctx.formal_service``: the letter says so, or shows
    the envelope) runs from the day it was served — the date the server wrote on the yellow envelope (§ 3 VwZG with
    § 180 ZPO) —, never from a delivery fiction. Read as counted from the day it would usually count as delivered (``deemed_delivery``: a
    notice saying "nach Bekanntgabe" invites it), or from the letter's date while its words count it from delivery
    (:func:`counts_from_delivery`), it is counted from its service instead (``receipt``): the day the letter
    states (:func:`stated_delivery_day`: "Zugestellt am …" on the envelope), the envelope date the person entered,
    else the letter's date with the question for the envelope date — never later than the law's start. One level
    lower: the reading said otherwise. A posting day the reading names is no day of service: dropped."""
    if spec.anchor == "deemed_delivery":
        how = "from the day it would usually count as delivered"
    elif spec.anchor == "document_date" and counts_from_delivery(spec, ctx):
        how = "from the letter's date"
    else:
        return spec
    trace.soft(
        f"Read as counted {how}, but the letter is served formally (the yellow envelope): its period runs from the "
        "day it was served, the date written on the envelope (§ 180 ZPO) — please check that date."
    )
    return spec.model_copy(update={"anchor": "receipt", "anchor_date": None, "delivery_rule": "none"})


def _law_moves_end(spec: DateSpec, ctx: RuleContext, statute: str | None) -> bool:
    """Whether the law moves the end of a forward period off a Saturday, Sunday or holiday that its reading says
    never moves (``shift_rule: none``): a period the law sets (a recognised statute, but a hearing's request, § 55
    OWiG), a court's, or an authority's objection period — § 193 BGB, § 108 Abs. 3 AO, § 31 Abs. 3 S. 1 VwVfG,
    § 26 Abs. 3 S. 1 SGB X, § 222 Abs. 2 ZPO and § 43 Abs. 2 StPO move such an end whatever the letter says; only a
    day the letter names as the end, pointing to the rule, keeps (a fixed date, § 31 Abs. 3 S. 2 VwVfG)."""
    if spec.nature not in _SHIFTING_NATURES or spec.shift_rule != "none":
        return False
    if statute is not None and statute != "owig_55":
        return True
    return ctx.court or (ctx.delivery_scope is not None and spec.nature == "objection")


def _earliest_counted_back(trace: Trace, end: date, period: _Count, nationwide: date) -> date:
    """A ``period`` of working days counted back from ``end`` with the Land unknown: a holiday of one Land among the
    days counted is no working day there, and makes the date earlier there — the date is the earliest any Land gives,
    never later than the Land's own (``nationwide``: counted over the nationwide holidays only), with a note."""
    amount, unit, left_out = -period.amount, period.unit, period.left_out
    by_land = {
        land: latest_receipt_for(end, amount, unit, land, left_out=left_out)
        for land in calendar_de.REGION_NAMES
    }
    earliest = min(by_land.values())
    if earliest >= nationwide:
        return nationwide
    lands = [land for land, day in by_land.items() if day == earliest]
    # the days counted with nationwide holidays that are a holiday in one of those Länder
    werktage = unit == "werktage"
    holidays = [
        day
        for offset in range(1, (end - earliest).days + 1)
        for day in (earliest + timedelta(days=offset),)
        if calendar_de.counts_day(day, werktage=werktage, left_out=left_out)
        and any(land in calendar_de.regional_holiday_lands(day) for land in lands)
    ]
    names = ", ".join(calendar_de.REGION_NAMES[land] for land in lands[:3])
    days = " and ".join(fmt_date(day) for day in holidays[:2])
    trace.region_flagged = True
    trace.soft(
        f"{REGION_UNKNOWN} — counted back, {days} {'are public holidays' if len(holidays) > 1 else 'is a public holiday'}"
        f" in some Länder (e.g. {names}), which makes the date earlier there: we show {fmt_date(earliest)}, the "
        f"earliest any Land gives (with nationwide holidays only, {fmt_date(nationwide)})."
    )
    return earliest


def _compute_relative(
    spec: DateSpec, ctx: RuleContext, trace: Trace, postal_buffer_days: int
) -> ComputationReceipt:
    region = calendar_de.normalize_region(ctx.region)
    remedy = _remedy_nature(spec, ctx)
    # read as of no kind though its words name a remedy: the objection's period, moved off a day off by law
    read_as_other, spec = remedy is not spec, remedy
    place = place_region(spec, ctx)
    found = _period(spec)
    if isinstance(found, str):
        return _no_date(trace, ctx, found)
    period_read = _Count(*found, spec.day_of_month)
    read = spec
    counted = from_arrival(spec, ctx)
    no_delivery, spec = counted is not spec, counted
    statute, statutory_periods = _statute(spec, ctx.letter_kind, labour_court=ctx.labour_court) or (None, ())
    # the days a letter leaves out of its own count of working days, or a Saturday it counts or doesn't
    own = _letters_count(spec, ctx, period_read, statute)
    count = own.used if own is not None else period_read
    amount, unit, left_out = count.amount, count.unit, count.left_out
    period = fmt_period(amount, unit)
    # a period from delivery now runs from arrival (the app asks for that day); one from a date stays there
    from_receipt = no_delivery and spec.anchor == "receipt"
    # the arrival day the period then runs from (from_arrival dropped any stated day), unless it came late
    arrived = ctx.received_date if from_receipt and ctx.received_confirmed else None
    late = (
        _private_late_arrival(
            read, ctx, arrived, region, period=count, place=place, shift=_shift_applies(spec)
        )
        if arrived is not None
        else None
    )
    declaration = statute in _PRIVATE_LAW_STATUTES  # runs from arrival whoever sent it
    if no_delivery and late is None:
        trace.warnings.append(
            (DECLARATION_ARRIVAL_WARNING if from_receipt else DECLARATION_DATED_WARNING)
            if declaration
            else PRIVATE_SENDER_WARNING
            if from_receipt
            else PRIVATE_SENDER_DATED_WARNING
        )
    no_delivery_step = _DECLARATION_STEP if declaration else _PRIVATE_STEP
    if statute == "kschg_4":
        trace.cite.update(_BGB_COUNTING)
    elif statute in _CIVIL_COURT or ctx.court:
        labour = ctx.labour_court or statute in ("arbgg_46a", "arbgg_59")
        social = ctx.social_court and statute is None
        trace.cite.update(
            _LABOUR_COURT_COUNTING if labour else _SOCIAL_COURT_COUNTING if social else _COURT_COUNTING
        )
    # Fines, penal orders and a court's letters run from formal service (yellow envelope, § 4 VwZG,
    # § 180 ZPO), never from the 4th-day fiction of ordinary authority letters: without the envelope
    # date the letter's own date is the earliest plausible start (legal research
    # owig_einspruch_bussgeldbescheid_2_wochen); with it, that date, whatever anchor the letter was read with.
    formal = statute in _FORMAL_SERVICE or ctx.court or ctx.formal_service
    if ctx.formal_service:
        spec = _from_service(spec, ctx, trace)
    elif (
        not formal
        and spec.anchor == "document_date"
        and spec.delivery_rule == "none"
        and counts_from_delivery(spec, ctx)
    ):
        # counted from the letter's date though its words count it from delivery: the earliest start, kept
        trace.soft(
            "Read as counted from the letter's date, but its words count the period from its delivery. We keep the "
            "letter's date, the earliest start — if it arrived later, the deadline is later too. Please check."
        )
    # ... except a court's own period that the letter counts from its own date ("binnen zwei Wochen ab dem
    # Datum dieses Schreibens"): a court may set another start than delivery (§ 221 ZPO), so the envelope
    # date entered never moves it later. A statute's period (a Mahnbescheid's) always runs from delivery.
    # Without the letter's date, though, the envelope date is the latest it can be dated: counted from there.
    served = statute in _FORMAL_SERVICE or (
        ctx.court and (spec.anchor not in _OWN_DATE_ANCHORS or ctx.document_date is None)
    )
    # a letter served with a Postzustellungsurkunde: a period from its arrival runs from the date on the yellow
    # envelope (§ 3 VwZG with §§ 180, 181 ZPO) — asked for as that, never as the day the person opened it
    envelope = not served and ctx.formal_service and spec.anchor == "receipt"
    anchor = _served(spec, ctx, trace) if served else _resolve_anchor(spec, ctx, trace, served=envelope)
    if envelope:
        trace.use("pzu")
    if anchor is None:
        if from_receipt:  # the rule that makes the app ask for the arrival day, even without a date
            trace.step(
                f"{no_delivery_step}: the period runs from the day it arrived", None, "private_sender_arrival"
            )
        return _receipt(
            trace,
            ctx,
            due=None,
            summary="No date could be computed: the start date is missing.",
            region=place,
        )
    if late is not None:
        trace.step(
            f"It arrived on {fmt_date(late.arrived)}, later than {late.usually}: we count from that earlier, "
            "safe day",
            late.deemed,
            "private_sender_late_arrival",
        )
        anchor = _Anchor(late.deemed, "deemed")
    elif no_delivery:
        trace.step(
            f"{no_delivery_step}: the period runs from {anchor.phrase}",
            anchor.day,
            "private_sender_arrival" if from_receipt else "private_sender_no_delivery",
        )
    uses_delivery = not formal and (
        spec.anchor == "deemed_delivery"
        or (spec.delivery_rule != "none" and spec.anchor in ("document_date", "explicit_date"))
    )
    if uses_delivery:
        event, lead = _apply_delivery(spec, ctx, trace, anchor, region, backward=amount < 0)
        relation = "later"
    else:
        event, lead = anchor.day, ""
        relation = f"after {anchor.phrase}"

    backward = amount < 0
    counted_back_from: date | None = None
    # the periods the deadline is counted with: the letter's, and the law's when they differ (the earlier end counts)
    periods: list[_Count] = [count]
    # the day of its month the deadline ends on, as the letter names it (none once the law's period is used)
    day = spec.day_of_month
    if not backward:
        raw_end, steps = add_period(event, amount, unit, region=place, left_out=left_out)
        trace.step(f"Counting starts the day after {fmt_date(event)}", event, "bgb_187_1")
        if own is not None:
            _letters_count_step(trace, own, event + timedelta(days=1), raw_end, place)
        trace.extend(steps[1:])
        counted_end = raw_end
        raw_end = _on_day_of_month(trace, raw_end, day)
        same = any(_same_period((amount, unit), p) for p in statutory_periods)
        # the law's period, when the letter's differs or ends on another day of its month
        if statute and statutory_periods and not (same and raw_end == counted_end):
            legal = (amount, unit) if same else statutory_periods[0]
            periods.append(_Count(*legal))
            legal_end, _ = add_period(event, *legal, region=place)
            says = period if day is None else f"{period}, {_month_day_phrase(day)}"
            trace.soft(
                f"The letter says {says}, but the law ({catalog.citation(statute)}) gives "
                f"{fmt_period(*legal)} — please check. We use the earlier of the two dates."
            )
            if legal_end < raw_end:
                raw_end, period, day = legal_end, fmt_period(*legal), None
                trace.step(
                    capitalize_first(f"{period} later (statutory period): {fmt_date(raw_end)}"),
                    raw_end,
                    statute,
                )
        if unit in ("business_days", "werktage") and place is None:
            passed = (event + timedelta(days=i) for i in range(1, (raw_end - event).days + 1))
            check_regional_holidays(
                trace, (day for day in passed if not any(days.covers(day) for days in left_out))
            )
    elif day is not None and unit in ("months", "years") and month_before_named(_words(spec, ctx)):
        # "bis zum Ende des Vormonats", "am 15. des Monats vor Kursbeginn": the month so many months before the
        # event's own month, then that day of it — whatever day of its month the event falls on (on the 1st too)
        month = add_months(event.replace(day=1), amount * (12 if unit == "years" else 1))
        relation = f"before {anchor.phrase}"
        trace.step(
            capitalize_first(f"{period} before {fmt_date(event)}: {month_name(month)} {month.year}"),
            month,
            "bgb_192",
        )
        raw_end = _on_day_of_month(trace, month, day)
    else:
        inclusive_end = event if spec.nature == "notice" else event - timedelta(days=1)
        raw_end = latest_receipt_for(inclusive_end, -amount, unit, place, left_out=left_out)
        if unit in ("business_days", "werktage") and place is None:
            # a regional holiday among the days counted back is no working day where it holds: the earliest Land's
            raw_end = _earliest_counted_back(trace, inclusive_end, count, raw_end)
        if unit in ("business_days", "werktage"):
            counted_back_from = inclusive_end
        if own is not None:
            _letters_count_step(trace, own, raw_end + timedelta(days=1), inclusive_end, place)
        relation = f"before {anchor.phrase}"
        trace.step(
            capitalize_first(f"{period} before {fmt_date(event)}: it must arrive by {fmt_date(raw_end)}"),
            raw_end,
            "bgb_188",
        )
        if day is not None:
            raw_end = _on_day_of_month_before(trace, raw_end, day)
            named = (
                _month_day(add_months(event.replace(day=1), amount * (12 if unit == "years" else 1)), day)
                if unit in ("months", "years")
                else raw_end
            )
            if named != raw_end and not months_counted_back(_words(spec, ctx)):
                which = "the end" if day == 31 else f"the {ordinal(day)}"
                trace.soft(
                    f"The letter doesn't say whether it means {period} before {fmt_date(event)}, at "
                    f"{_month_day_noun(day)} ({fmt_date(raw_end)}), or {which} of {month_name(named)} {named.year} "
                    f"({fmt_date(named)}) — please check. We use the earlier date."
                )
    if day is not None:
        relation = f"{relation}, {_month_day_phrase(day)},"

    if statute is not None:
        trace.use(statute)
    if statute == "owig_55":
        trace.soft(
            "This reply date is a request, not a legal deadline (§ 55 OWiG). You must give your "
            "personal details; the binding two-week deadline only starts when a fine notice "
            "(Bußgeldbescheid) is formally delivered."
        )
    if statute in _FORMAL_SERVICE:
        _formal_service_note(trace, spec, anchor, statute)
    if ctx.court and served and spec.anchor != "explicit_date":
        # a court's periods run from delivery (the envelope date, § 180 ZPO): cited, so the person is
        # asked "when was it delivered?", never "when did it arrive?" with today filled in
        trace.use("zpo_180")
    if statute == "klage_1_month":
        trace.soft(
            "This is the deadline for a court action (Klage). Ordnung can't draft or file court actions — "
            "get advice (e.g. a Verbraucherzentrale or a lawyer) well before this date."
        )

    due, safe = raw_end, None
    shift = _shift_applies(spec)
    moves = not backward and calendar_de.next_business_day(raw_end, place) != raw_end
    if moves and not shift and _law_moves_end(spec, ctx, statute):
        shift = True
        trace.soft(
            "Read as never moving off a weekend or holiday, but the law moves the end of this period to the next "
            f"working day ({catalog.citation(_shift_rule_id(ctx, statute))}). We show the law's date — please check."
        )
    elif moves and shift and read_as_other:
        trace.soft(
            "Read as a date of no particular kind, but its words name a remedy (an objection or a court action), "
            "whose deadline moves off a weekend or holiday by law: we show the moved date — please check."
        )
    if shift and not backward:
        due, steps = shift_to_business_day(raw_end, place, _shift_rule_id(ctx, statute))
        trace.extend(steps)
        if place is None:
            check_regional_holidays(trace, [due])
        else:
            check_one_land_holidays(trace, place, [due])
    elif spec.nature == "notice" or shift:
        # § 193 BGB only extends periods that run forward: "one month before …" must never end later.
        safe = _safe_date(trace, raw_end, place, backward=spec.nature != "notice")
        if place is None:
            check_regional_holidays(trace, [raw_end], later=False)
    if uses_delivery and not backward:
        _stated_posting_note(read, ctx, trace, anchor, due, postal_buffer_days)
        _late_receipt_note(ctx, trace, event, due, count, place, shift)
        _older_matter_note(ctx, trace, due, periods, place, shift, spec.nature, postal_buffer_days)
        _newer_matter_note(ctx, trace, due, periods, place, shift)
        _abroad_note(ctx, trace, periods, place, shift)
        _third_day_note(ctx, trace, due, periods, place, shift, spec.nature, postal_buffer_days)
    if uses_delivery:
        channel = _CHANNEL_BY_RULE.get(spec.delivery_rule, "post")
        _stated_third_day_note(ctx, trace, due, periods, place, shift, channel, backward=backward)
    if late is not None:
        _private_late_note(trace, ctx, late, due)
    if own is not None:

        def ends(period: _Count) -> date:
            if counted_back_from is None:
                return _date_from(event, period, place, shift)
            return latest_receipt_for(
                counted_back_from, -amount, period.unit, place, left_out=period.left_out
            )

        letters = own.plain if own.own.doubt == "too_many" else own.letters
        _letters_count_note(trace, own, *map(ends, (own.used, own.plain, letters)), backward=backward)

    send_by = (
        _send_by(trace, ctx, due, spec.nature, place, postal_buffer_days)
        if spec.nature in _SEND_BY_NATURES
        else None
    )
    check_partial_holidays(
        trace,
        place,
        due,
        send_by=send_by,
        safe=safe,
        moves=shift and not backward,
        counted_back_from=counted_back_from,
        werktage=unit == "werktage",
    )
    end = _end_clause(raw_end, due, place, safe=safe, backward=backward and spec.nature != "notice")
    summary = due_sentence(lead, period, relation, end)
    return _receipt(trace, ctx, due=due, summary=summary, send_by=send_by, safe_date=safe, region=place)
