"""Which rules a high-stakes letter's dates follow (ADR 0002, ADR 0007, ADR 0010).

The model reads, code decides. Since extraction prompt version 9 the model names a high-stakes letter
itself (``high_stakes_kind``, ADR 0010 point 5), and code checks that answer against the rest of the
reading; the kind and the dates follow the three short written policies below, and cases they do not
decide are documented limitations, not bugs. Readings recorded before version 9 name no kind, and code
decides alone, as it always did.

**1. The kind of letter** (:func:`classify_letter`): the kind code reads from the reading (the table
below) weighed against the one the model names:

* the model names none (every reading recorded before version 9): code's kind, or none;
* code reads one: code's kind, whether the model names the same one or another — code's is the structured
  decision;
* only the model names one: the model's, unless the rest of the reading rules it out (:func:`_vetoed`) — a
  court order whose sender is clearly no court (read as a company, a landlord, a bank … under a name that
  names no court, or a bailiff or a court cashier) or that is a European order for payment; a dismissal or
  a landlord's notice whose contract is of another category (a gym, a job ticket; a tenancy for a
  dismissal, a job for a landlord's notice), decided by the contract first as below; a rent increase whose
  own quote or title names another kind of increase, or that a quote says needs no consent (the vetoes of
  ``rent_increase`` below), or that names another kind anywhere it quotes while nothing quoted asks for
  consent (:func:`_quotes_another_increase`). The model's ``operating_costs`` is never filed: a statement is
  recognised on read (below).

A veto only takes the model's kind away when the reading says the letter is something else: a court named
only in English, a court order whose reading has no remedy and no objection date, or a termination the
reading doesn't record is filed under the kind the model names (misses ADR 0010 had accepted), and a kind
that brings the law's deadlines is the safe side — but not for a rent increase, whose § 558 dates would
put the new rent of an increase that needs no consent a month late and call it optional, so its veto reads
every quote. The kind the person chose on the letter's page wins over both
(:func:`ordnung.ingest.plan.filed_kind`).

Code's own kind, from structured parts of the reading first:

=========================  ============================================================================
``court_payment_order``    three signals, with no list of exceptions: (a) the sender is a court
``enforcement_order``      (:func:`is_court`: a kind of court by name, *Amtsgericht*, *des
                           Arbeitsgerichts*, or its abbreviation before a place of a word or two, *AG
                           Hagen*, *SG Berlin*, *VG Minden*, or a federal court's alone, *BGH*, from a
                           sender read as an authority (or ``other``: a club "SG …" or "VG Wort" of that
                           kind counts as one, the safe side) — not a company,
                           *LG Electronics Deutschland GmbH*, *OLG Immobilien*, a bailiff,
                           *Gerichtsvollzieher bei dem Amtsgericht …*, or a court cashier);
                           (b) the letter asks the person to answer it as the respondent: it states a
                           *Widerspruch* or *Einspruch* remedy, or gives an objection date; (c) it names
                           the order: its title names a *Mahnbescheid* or *Vollstreckungsbescheid* (or an
                           English "payment order" / "enforcement order"), which decides which one it is
                           (the order the title names first); else the reading names one and the remedy
                           decides (*Widerspruch* → Mahnbescheid, *Einspruch* → Vollstreckungsbescheid,
                           from the remedy or the objection date's own wording) — never the order some
                           other sentence names. A court's other letters about an order (to the claimant,
                           after an objection, from enforcement) state no remedy of the person's and no
                           objection date, so (b) leaves them out. Limitation: a reading that gives such a
                           letter one anyway, with a title naming the order, files it as that order —
                           the safe side for a two-week Notfrist; the person can change the kind on the
                           letter's page. A labour court's orders are these kinds too, with one week
                           (§ 46a Abs. 3, § 59 ArbGG; :func:`is_labour_court`). A debt collector
                           threatening an order is not a court, so its letter stays a reminder, and a
                           European order for payment (EuMahnVO: 30 days, an Einspruch, no enforcement
                           order) is no Mahnbescheid: it keeps the model's ordinary kind, whatever
                           ``high_stakes_kind`` says. Anything else these signals don't decide is left to
                           the kind the model names (above); the person can file it as a court order on
                           the letter's page.
``dismissal``              the reading reports a termination by the other side
                           (``termination_by_provider``) about a job; what it ends is decided by the
                           contract it names first (``employment``; any other category but ``other``, a
                           job ticket, is neither), then the letter's kind (``employment``), and only
                           then the sender's (``employer``) — or a change of terms about a job
                           (``terms_change``, ``other``) that the reading names an *Änderungskündigung*,
                           its statute or its court action, not negated (:func:`terms_change_notice`)
``landlord_notice``        a termination by the other side about a tenancy, in the same order (a
                           ``rent`` contract, kind ``rent_lease``, sender ``landlord``): an employer
                           ending the lease of a company flat gives a landlord's notice
``rent_increase``          a price increase about a tenancy whose *quoted* wording asks for consent
                           ("Zustimmung", "Vergleichsmiete", "Mietspiegel", § 558 BGB; the increase's own
                           quote "um Zustimmung", "Bitte stimmen Sie … zu", "verlangen … Zustimmung") — never from the
                           model's own prose — unless the increase's own quote or the reading's title
                           names another kind of increase, which needs no consent (graduated or index
                           rent, operating-cost prepayments, §§ 557a, 557b, 559, 560 BGB; a modernisation
                           only when the increase's own quote doesn't ask for consent itself), or a quote
                           says consent isn't needed ("Zustimmung nicht erforderlich"). What happens
                           *without* consent ("Sollten Sie Ihre Zustimmung nicht erteilen …"), a key fact
                           about the prepayment or a Mietspiegel feature ("Bad modernisiert", "nach der
                           Modernisierung des Bades … zuzustimmen") never vetoes: every § 558 request has
                           them
=========================  ============================================================================

These are the letters whose *dates* depend on their kind, so the kind is filed with the letter. An
operating-cost statement's dates don't (its objection period is an ordinary twelve months), so it
is recognised on read, for its card and the objection to-do the law adds (policy 3), not filed
(:func:`names_statement`: the model names it one
(``operating_costs``), or the reading names a Betriebs-, Heiz- or Nebenkostenabrechnung in its title, or
with a tenancy or a billing period — not one it only announces ("bekommen Sie bis zum Jahresende") or reads the
meters for; either way the model didn't read it as a reminder (``dunning``), which
quotes an old statement without being it, and the sender is not a utility or a public body, which may ask
for a statement without sending one). A later letter about a statement
that isn't a reminder (a reply to objections) may still be recognised: its card and its payments count
from the statement's own date when the letter gives one with its year ("Abrechnung 2023 vom 15.11.2024" —
the statement whose billing period it names, :func:`~ordnung.rules.advice.statement_arrival`), never from
the later letter's date alone; a date without the year ("unsere Abrechnung vom 15.11.2024") may be that or
an enclosure's, so it never lets the statement be called late when it would make it on time. The person
may still file a letter as ``operating_costs``.

"The reading names" means its title, summary, quotes, date wordings and legal bases, never the
model's advice prose (``explanation``, ``warnings``), which may mention a Mahnbescheid as a threat.
Missed by code: a letter whose reading lacks these signals (e.g. no termination recorded) gets the kind
the model names, if any, else keeps the model's ordinary kind; the person can set the kind on the letter's
page, and its dates are then recomputed.

**2. The rule of a date** (:func:`kind_statute`, :func:`special_rule`): a date follows the statute
its ``legal_basis`` or wording cites, if its nature fits that statute (a date that isn't a
declaration is never a registration, an appointment never re-dated); if it cites none, a court
order's objection, payment and declaration dates follow the court rule (two weeks from delivery; one
week at a labour court, :func:`is_labour_court`), a
rent increase's declarations and objections the consent period and a landlord's notice's objections
the § 574b period, and a rent increase's payments (the new rent) the start of the third month after the
request arrived (§ 558b Abs. 1 BGB) at the earliest. Wordings that decide on their own:
"Kündigungsschutzklage", "arbeitsuchend melden" (a declaration, and not an authority's own fixed date), and a consumer "Widerrufsfrist/
-recht/-belehrung" on a declaration (the withdrawal itself — not a cancellation or a payment that
mentions it) from a sender that is not an authority or a court (their *Widerruf* is a revocation)
and that cites no other law's withdrawal right (insurance: VVG); § 2 KSchG on a declaration, or a
"Vorbehalt" declared to a dismissal (the reservation to an Änderungskündigung — never "§ 4 S. 2 KSchG", the court
action's sentence); § 17 TzBfG or an "Entfristungsklage" on an objection or a declaration; § 1944 BGB or an
"Ausschlagung" on a declaration.

**3. Dates the law adds** (:func:`derived_deadlines`): these letters rarely state their most
important deadline (a dismissal never mentions the three weeks for a court action), so each kind
brings the deadlines the law sets, which the pipeline files as to-dos unless the letter has its own to-do for
the same duty (:func:`duty_match`: computed under that rule — routed to it, or a period counted under it,
:func:`computed_under` — or of a nature that fits it and asking for it in the words of its title and date; not a
date that merely mentions it, like a severance payment "if you don't sue", nor a court order's payment date,
which would turn "pay or object" into "pay", nor one whose words name another duty: the works council's
objection, registering as unemployed). One duty, one to-do: that to-do keeps an earlier date that stands in for
the law's and takes the law's for none or a later one (:mod:`ordnung.ingest.plan`). The end they count from is
the termination's (:func:`termination_end`): the change's, else the end a dismissal's or a landlord's notice's
own sentence writes (:func:`stated_end`) — none for a notice "zum nächstmöglichen Termin" (:func:`to_next_end`).
A landlord's notice
certainly without notice period (:func:`notice_without_period`: its own quote or the title says
*fristlos* or "ohne Einhaltung einer Kündigungsfrist" — § 543, § 569 or § 626 BGB alone only probably, and
not with any reservation in its sentence —, not refused ("sehen wir ab", "verzichten"), not negated before it
or at the end of its clause ("nicht nur fristlos" is no negation; "eine fristlose Kündigung ist damit nicht
verbunden" is one), not only reserved — the reservation must govern the notice, "eine fristlose Kündigung
behalten wir uns vor" — the notice itself not called *ordentlich*/*fristgerecht*, and not "mit (der)
gesetzlichen Frist" or "mit gesetzlicher Kündigungsfrist" (§ 573d BGB; "with statutory notice") said of the
notice itself: not denied ("without statutory notice"), not after *hilfsweise* (the notice given in the
alternative's period); and the tenancy ends within two months) gets no objection to-do: the hardship
objection doesn't apply to it (§ 574 Abs. 1 S. 2 BGB) — unless its own quote or the title also gives
notice with a notice period in the alternative (*hilfsweise fristgemäß*, "zugleich ordentlich", "gilt sie
als ordentliche Kündigung", "vorsorglich zum …") or names any later end ("spätestens zum Ablauf des
31.12.2026", "zum nächsten zulässigen Termin", "Ende Januar 2027"). A dismissal without notice period ends the
job when it arrives: its § 38 SGB III registration counts from then (``RuleContext.ends_on_arrival``). A notice only called *außerordentlich* ("außerordentliche Kündigung", never an
adverb of something else: "wegen Ihres außerordentlich störenden Verhaltens") is only probably one — a
special termination with the statutory period is called that too (§ 573d BGB) — so its to-do and letter
are kept and its card says it may be one.
The objection is excluded against that one too when the grounds for the notice without notice period
existed, even once the arrears are paid (BGH, 01.07.2020, VIII ZR 323/18), but they may not have: its
to-do and letter are kept (the card says when it is excluded). Any *hilfsweise* in them counts, even one
that only reserves the ordinary notice: offering an objection that may not be needed is the safe side of
missing one (ADR 0010). An ordinary
notice whose objection date had passed when it was written (it ends less than two months later), that ends
before the earliest end a notice arriving when it did can have (:func:`short_notice`), or whose
end wasn't read ("zum nächstmöglichen Termin"), gets the objection counted back from the earliest end a
notice with a notice period can have (§ 573c Abs. 1 BGB), with less confidence; the card of a short notice
says why (§ 574b Abs. 2 S. 2 BGB). The objection is for a home only
(§§ 549, 574 BGB): its to-do and card say it
isn't for a garage, parking space or business premises let on their own (§ 578 BGB) — code doesn't try
to tell those apart.
An operating-cost statement (recognised on read, policy 1) brings the tenant's objection period: twelve
months from its arrival (§ 556 Abs. 3 S. 5 BGB), after which the tenant can no longer object unless the
delay wasn't their fault (S. 6) — counted from the delivery day the letter states, else the letter's date
(the earliest plausible start), and from the statement's own date when a later letter about it dates it
with its year (``statement_date``, :func:`~ordnung.rules.advice.statement_arrival`). A letter's own
objection date that names § 556 Abs. 3 BGB or objections to the statement is computed under it.
A dismissal that offers to go on under changed terms (an *Änderungskündigung*, :func:`change_of_terms`) brings the
reservation (§ 2 S. 2 KSchG) and the court action against the change (§ 4 S. 2 KSchG) in place of the plain court
action. Whatever the kind, two more letters are recognised on read, like a statement: the end of a fixed-term job
(:func:`fixed_term_end`) brings three weeks after it to challenge the fixed term (§ 17 S. 1 TzBfG), and a probate
court's letter to an heir (:func:`probate_heir`) six weeks to renounce the inheritance (§ 1944 BGB). A deadline that
counts from the letter's arrival counts from the delivery day it states, else from one the reading names when the
letter writes it (:func:`ordnung.rules.deadlines.grounded_delivery_day`), else from the letter's date.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Literal

from ordnung.ingest.written_dates import date_spans, parse_dates
from ordnung.models import (
    DateNature,
    DateSpec,
    DocumentExtraction,
    ExtractedChange,
    ExtractedParty,
    HighStakesKind,
    LetterKind,
    Priority,
)
from ordnung.rules.explain import fmt_date
from ordnung.rules.tenancy import month_end, next_permissible_end, notice_objection_deadline

#: The kinds of German court, in any case ("des Amtsgerichts"): never just any word ending in "gericht"
#: (a caterer's "Leibgericht").
_COURT_SENDER = re.compile(
    r"\b(?:amts|land|landes|oberlandes|kammer|(?:landes|bundes)?arbeits|(?:landes|bundes)?sozial|"
    r"(?:ober|bundes)?verwaltungs|finanz|mahn|familien|insolvenz|vollstreckungs|nachlass|betreuungs|"
    r"register|(?:landes|bundes)?verfassungs|staats|bundes)gericht(?:e?s|shofe?s?)?\b|\bbundesfinanzhofe?s?\b",
    re.I,
)
#: Where a court's abbreviation starts: the start of the name, after a separator or after an article.
_ABBREVIATION_START = r"(?:^|[(,;/]\s*|\b(?:des|dem|der|beim|vom|am)\s+)"
#: … or its usual abbreviation before the place ("AG Hagen", "SG Berlin", "des ArbG Berlin") — never a
#: company's "… AG" (the rest must name a place, :func:`_names_a_place`).
_COURT_ABBREVIATION = re.compile(
    rf"{_ABBREVIATION_START}(?:AG|LG|OLG|ArbG|LAG|SG|LSG|VG|OVG|VGH|FG)\s+(?P<rest>[A-ZÄÖÜ].*)"
)
#: A federal court's abbreviation, which needs no place (there is one of each): "BGH", "BSG, 1. Senat".
_FEDERAL_COURT_ABBREVIATION = re.compile(
    rf"{_ABBREVIATION_START}(?:BGH|BFH|BSG|BAG|BVerwG|BVerfG)(?:\s*$|\s*[-–—,;/(]|\s+(?P<rest>[A-ZÄÖÜ].*))"
)
#: A company's legal form: "LG Electronics Deutschland GmbH", "FG Finanz-Service AG" are no courts.
_LEGAL_FORM = re.compile(
    r"\b(?:GmbH|mbH|AG|SE|KGaA|KG|OHG|UG|GbR|eG|e\.\s?V|Ltd|Inc|LLC|Corp|PLC|S\.?A|B\.?V|N\.?V)(?!\w)"
)
#: Words inside a place's name ("Frankfurt am Main", "Neustadt a. d. Weinstraße", "Berlin II").
_PLACE_JOINER = re.compile(r"am|an|der|im|in|bei|ob|vor|a\.|d\.|i\.|[IVX]+", re.I)
#: Sender kinds a court's abbreviation is read for: a court is a public authority in the model's reading
#: (or of no particular kind). Never a retailer, a landlord, a company … — nor a name of unknown kind (a
#: recipient typed in: "LG Electronics", "AG Hausverwaltung Müller" are no courts; only a court's full
#: name makes one).
_COURT_KINDS = ("authority", "other")
_LABOUR_COURT = re.compile(r"(?i:arbeitsgericht)|\b(?:ArbG|LAG)\s|\bBAG\b")
_SOCIAL_COURT = re.compile(r"(?i:sozialgericht)|\b(?:SG|LSG)\s|\bBSG\b")
#: Senders that name a court without being one: a bailiff ("Gerichtsvollzieher bei dem Amtsgericht …",
#: "Obergerichtsvollzieherin …, Amtsgericht Köln") or a court cashier ("Gerichtskasse", "Landesjustizkasse",
#: "Kasse des Amtsgerichts") — a word ending in "kasse", never a place such as Kassel (every
#: court in Kassel was an ordinary authority, its dates late).
_NOT_A_COURT = re.compile(r"vollzieh|kasse(?:n(?:stelle)?)?\b|zahlstelle", re.I)
_COURT_ORDER_NAME = re.compile(r"mahnbescheid|vollstreckungsbescheid", re.I)
#: What a court order's title calls it: German, or the English a reading may use instead.
_ORDER_TITLE = re.compile(
    r"mahnbescheid|vollstreckungsbescheid|payment\s+order|order\s+for\s+payment|enforcement\s+order", re.I
)
_ENFORCEMENT_TITLE = re.compile(r"vollstreckungsbescheid|enforcement", re.I)
#: A European order for payment (Regulation (EC) No 1896/2006): an Einspruch within 30 days at the issuing
#: court (Art. 16), no Vollstreckungsbescheid, a late one only by review (Art. 20) — none of the German
#: Mahnbescheid's rules, so it keeps the model's kind.
_EUROPEAN_ORDER = re.compile(
    r"eumahnvo|europäische[nrs]?\s+zahlungsbefehl|european\s+(?:order\s+for\s+payment|payment\s+order)|"
    r"\b1896/2006\b",
    re.I,
)
#: The remedy an objection date's own wording names (the remedy block may be empty).
_WIDERSPRUCH = re.compile(r"widerspr|\b69[24]\b[^§]{0,20}\bZPO\b", re.I)
_EINSPRUCH = re.compile(r"einspruch|\b(?:339|700)\b[^§]{0,20}\bZPO\b", re.I)
#: A § 558 request asks for consent — in the letter's own (German) wording.
_CONSENT = re.compile(r"zustimm|vergleichsmiete|mietspiegel|\b558[ab]?\b[^§]{0,20}\bBGB\b", re.I)
#: An increase of another kind, in the increase's own quote: graduated or index rent (§§ 557a, 557b BGB) —
#: which needs no consent, whatever else the quote says …
_OTHER_INCREASE = re.compile(r"staffelmiete|indexmiete|preisindex|\b557[ab]\b[^§]{0,20}\bBGB\b", re.I)
#: … or operating-cost prepayments or the statute of a modernisation or cost increase (§§ 559, 560 BGB), which
#: a § 558 request names too — its first sentence quotes § 558 Abs. 1 S. 3 ("Erhöhungen nach den §§ 559 bis 560
#: bleiben unberücksichtigt"), a letter may adjust the prepayments at the same time, and the new total rent
#: includes them — so these veto only when the quote doesn't ask for consent itself (:data:`_ASKS_CONSENT`).
_COST_INCREASE = re.compile(
    r"\b(?:559[a-f]?|560)\b[^§]{0,20}\bBGB\b|"
    r"(?:anpassung|erhöhung)\s+(?:der|ihrer)\s+\S*vorauszahlung|"
    r"vorauszahlung\w*\s+(?:(?:wird|werden)\s+(?:(?!nicht\b|keine?\b)\S+\s+){0,3}(?:angepasst|erhöht)|erhöh|steig)",
    re.I,
)
#: The increase's own quote asking for consent: "um (Ihre) Zustimmung", "zuzustimmen", "Bitte stimmen Sie … zu",
#: "(wir) verlangen/bitten … Zustimmung", "Zustimmung zur … erhöhung", a Zustimmungserklärung, or § 558 BGB
#: named — not "Vergleichsmiete" or "Mietspiegel" alone, which a § 559 letter may mention too (the usual
#: imperative and "verlangen wir Ihre Zustimmung" were not read as asking).
_ASKS_CONSENT = re.compile(
    r"\bum\s+(?:ihre\s+)?zustimmung|zuzustimmen|zustimmungserklärung|\b558[ab]?\b[^§]{0,20}\bBGB\b|"
    r"\bstimmen\s+sie\b(?:[^.!?\n]|\.(?=\s?\d)){0,150}?\bzu\b|zustimmung\s+(?:zur|zu\s+der)\s+\S*erhöhung|"
    r"\b(?:verlangen|erbitten|bitten|fordern|ersuchen)\b(?:[^.!?\n]|\.(?=\s?\d)){0,40}\bzustimmung",
    re.I,
)
#: The same as the reading's (English) title may call it: another kind of increase …
_OTHER_INCREASE_TITLE = re.compile(
    r"index[- ](?:rent|linked)|indexed rent|price index|graduated|stepped rent|staggered rent|staffel|"
    r"\b(?:557[ab]|559[a-f]?)\b",
    re.I,
)
#: … or an adjustment of the prepayments next to it, which vetoes only when the quote doesn't ask for consent.
_PREPAYMENT_TITLE = re.compile(
    r"(?:prepayment|advance payment)s?\s+(?:adjust|increas|rise)|"
    r"(?:adjust|increas)\w*\s+(?:of\s+)?(?:the\s+|your\s+)?(?:operating[- ]costs?\s+)?(?:prepayment|advance payment)",
    re.I,
)
#: A modernisation, in the increase's own quote or the title: a § 559 increase ("Mieterhöhung nach
#: Modernisierung") — or a modernised bathroom a § 558 request names as a feature of the flat, so it vetoes
#: only when the increase's own quote doesn't ask for consent.
_MODERNISATION = re.compile(r"modernisierung|moderni[sz]ation", re.I)
#: "No consent needed", in the letter's own words anywhere — never "if you don't consent" (every § 558
#: request says what happens then).
_NO_CONSENT_NEEDED = re.compile(
    r"zustimmung\s+(?:ist\s+|wird\s+)?(?:nicht\s+(?:erforderlich|nötig|notwendig)|entbehrlich)|"
    r"zustimmung\s+bedarf\s+es\s+nicht|bedarf\s+(?:es\s+)?(?:keiner|nicht\s+ihrer)\s+zustimmung|"
    r"ohne\s+dass\s+es\s+ihrer\s+zustimmung\s+bedarf",
    re.I,
)
_OPERATING_COSTS = re.compile(
    r"(?:betriebs|neben|heiz(?:ungs)?)kosten-?\s?abrechnung|(?:betriebs|neben)-\s*und\s+heizkostenabrechnung|"
    r"(?:operating|service|ancillary|heating)(?:[- ]and[- ]heating)?[- ]costs?[- ]statement|"
    r"service[- ]charge statement",
    re.I,
)
_BILLING_PERIOD = re.compile(r"abrechnungs(?:zeitraum|periode|jahr)|billing (?:period|year)", re.I)
_RECEIVE = (
    r"(?:bekommen|erhalten|kommen|kommt|folgen|zugehen|senden|schicken|übersenden|zusenden|zugesandt|zugeschickt|versandt"
    r"|erstellen|erstellt|receive|send|sent|follow|get|issued?)"
)
#: A statement still to come: "wird … zugesandt", "will receive", "folgt", "sobald …", "in Kürze", "Expect …" — or received
#: by a day ("erhalten Sie spätestens Ende 2028", "bis zum Jahresende bekommen Sie"; the day of anything else, a payment
#: or an objection, says nothing of it) — "erhalten Sie gesondert", "… nach Ablauf des Abrechnungszeitraums", "… im
#: Frühjahr 2028", or a deposit kept "bis zur Betriebskostenabrechnung 2027" …
_ANNOUNCED = re.compile(
    rf"\b(?:wird|werden|will)\b.*\b{_RECEIVE}\b|\b{_RECEIVE}\b.*\bwerden\b"
    r"|\bfolgt\b(?!\s+(?:aus|den|dem|der)\b)|\bfollows\b(?!\s+(?:the|from|your)\b)|\bexpect(?:ed)?\b|\bupcoming\b"
    rf"|\b(?:sobald|demnächst|in\s+kürze|im\s+(?:laufe|kommenden|nächsten)|as\s+soon\s+as|once)\b.*\b{_RECEIVE}\b"
    rf"|\b{_RECEIVE}\b.*\b(?:sobald|demnächst|später|in\s+kürze|im\s+(?:laufe|kommenden|nächsten)|as\s+soon\s+as|once|later)\b"
    rf"|\b{_RECEIVE}\b(?:\s+(?!(?:um|zur|und|mit|and|with|to)\b)[^\s,;:]+){{0,8}}?\s+(?:bis|spätestens|by)\b"
    rf"|\b(?:bis|spätestens|by)\b(?:\s+[^\s,;:]+){{1,5}}?\s+{_RECEIVE}\b"
    r"|\b(?:erhalten|bekommen)\s+Sie\s+(?:gesondert|separat|nach\s+(?:ablauf|ende|vorliegen|erstellung|abschluss)"
    r"|im\s+(?:frühjahr|sommer|herbst|winter))\b"
    rf"|\bbis\s+zur\s+(?:[^\s,;:]+\s+)?(?:{_OPERATING_COSTS.pattern})",
    re.I,
)
#: … never by the end of the period it settles ("die Abrechnung für die Zeit vom 01.01.2026 bis zum 31.12.2026").
_DAY_OF_PERIOD = r"\d{1,2}\.\s?(?:\d{1,2}\.|[^\W\d_]+)(?:\s?\d{4})?"
_SETTLED_PERIOD = re.compile(rf"\b{_DAY_OF_PERIOD}\s+bis\s+(?:zum\s+)?{_DAY_OF_PERIOD}", re.I)
#: … or named as what a meter reading is for ("Wir lesen für die Heizkostenabrechnung ab", "Ablesung für die …").
_READ_FOR = r"(?:für|for)\s+(?:die|ihre|eine|the|your|an?)\s+(?:[^\s,;:.]+\s+){0,3}?"
_METERS_READ = re.compile(
    rf"(?:\blesen\b|\bables(?:en|ung)|\bzählerst|\bmeter\s+reading|\bread\b).*\b{_READ_FOR}{{costs}}"
    rf"|\b{_READ_FOR}{{costs}}.*(?:\blesen\b.*\bab\b|\bables(?:en|ung)|\bmeter\s+reading|\bread\b)".replace(
        "{costs}", f"(?:{_OPERATING_COSTS.pattern})"
    ),
    re.I,
)
#: … and never one that comes with the letter, gives its result, or is to be paid: an amount or a payment beside it.
_ENCLOSED = re.compile(
    r"\banbei\b|\bbeigefügt|\banliegend|\bbeiliegend|\bhiermit\b|\bheute\b|\benclosed\b|\battached\b|nachzahl|nachforder"
    r"|guthaben|\bsaldo\b|\bbalance\b|back[- ]payment|\bcredit\b"
    r"|\d\s*(?:€|eur\b|euro\b)|(?:€|\beur)\s*\d|(?<!voraus)zahl(?:en|ung|bar)|überweis|fällig|begleich|\bbetrag\b"
    r"|\bpay(?:ment|able)?\b|\btransfer|\bowe",
    re.I,
)
#: Senders that may ask for a statement but never send one (the Jobcenter wants to see it).
_NOT_A_LANDLORD = (
    "utility",
    "authority",
    "tax_office",
    "immigration_office",
    "health_insurer",
    "public_broadcaster",
)
#: A notice without notice period, in the termination's own quote or the reading's title: *fristlos*, "ohne
#: Einhaltung einer Kündigungsfrist", "without notice" …
_EXTRAORDINARY = re.compile(
    r"fristlos|ohne\s+einhaltung\s+(?:einer|der)\s+(?:kündigungs)?frist|without notice",
    re.I,
)
#: … or only its statute (§§ 543, 569 BGB for a tenancy, § 626 BGB for a job), which makes it only *probably*
#: one: a citation is named in a reservation ("eine fristlose Kündigung nach § 543 BGB behalten wir uns vor"),
#: a threat or a refusal as often as in the notice itself (an ordinary notice that
#: reserved one lost its objection to-do).
_EXTRAORDINARY_STATUTE = re.compile(r"\b(?:543|569|626)\b[^§]{0,20}\bBGB\b", re.I)
#: … or only probably one: "außerordentlich" (extraordinary) said of the notice itself ("außerordentliche
#: Kündigung", "außerordentlich (und fristlos) kündigen", "kündigen … außerordentlich") — never the adverb of
#: something else ("wegen Ihres außerordentlich störenden Verhaltens"). An
#: extraordinary notice may also have the statutory period (§ 573d BGB), which the objection applies to.
_WORDS_BETWEEN = r"(?:[^\s.,;:!?]+\s+){0,6}?"
_PREPOSITION = r"(?:und|oder|sowie|bzw\.?|gemäß|gem\.|nach|wegen|aufgrund|aus|mit|zum|zur|per|mangels)\b"
_EXTRAORDINARY_ONLY = re.compile(
    r"au(?:ß|ss)erordentlich\w*(?:\s*,?\s*(?:und\s+|sowie\s+)?fristlos\w*)?\s+(?:kündig|gekündigt|zu\s+kündigen)"
    rf"|kündig\w*\s+{_WORDS_BETWEEN}au(?:ß|ss)erordentlich\b(?!\s+(?!{_PREPOSITION})[a-zäöüß])"
    r"|extraordinar\w*\s+(?:\w+\s+){0,2}?(?:termination|notice|cancell?ation)"
    rf"|terminat\w*\s+{_WORDS_BETWEEN}extraordinarily\b",
    re.I,
)
#: … unless the notice itself is ordinary (*ordentlich*, *fristgerecht*, *fristgemäß* — not inside
#: "außerordentlich"), said before any notice given in the alternative.
_ORDINARY = re.compile(
    r"(?<![^\W\d_])(?:ordentlich\w*|fristgerecht\w*|fristgemä(?:ß|ss)\w*)|\bordinary\s+(?:notice|termination)|"
    r"\bunter\s+(?:einhaltung|wahrung)\s+der\s+(?:\w+\s+)?kündigungsfrist",
    re.I,
)
#: … unless it is negated ("nicht fristlos", "keine fristlose Kündigung") in its sentence, or only
#: reserved: a reservation that governs the notice itself — before it ("wir behalten uns eine fristlose
#: Kündigung vor", "… vor, fristlos zu kündigen") or right after it ("eine fristlose Kündigung bleibt
#: vorbehalten") — never one of something else ("wir kündigen fristlos und behalten uns weitere
#: Ansprüche vor").
_NEGATED = re.compile(r"\b(?:nicht|kein\w*|not|no|never)\b(?!\s+(?:nur|only)\b)[^.!?;\n]{0,30}$", re.I)
_NOTICE = re.compile(r"\w*\s+(?:\S+\s+){0,3}?(?:kündigung|zu\s+kündigen)\b", re.I)
_RESERVING = re.compile(r"vorbehalt|\bbehalten\s+(?:wir\s+|ich\s+)?(?:uns|mir)\b", re.I)
_RESERVED_AFTER = re.compile(
    r",?\s+(?:(?!und\b|oder\b)[^\s,]+\s+){0,8}?(?:behalten\s+(?:wir|ich)\s+(?:uns|mir)|bleibt|bleiben|ist|wird)"
    r"\s+(?:\S+\s+){0,2}?vor(?:behalten)?\b",
    re.I,
)
#: … or refused, in its sentence: "von einer fristlosen Kündigung sehen wir ab", "auf eine fristlose Kündigung
#: verzichten wir", "wir wären zur fristlosen Kündigung berechtigt". A refusal of
#: something else in the same sentence counts too: the notice is then read as an ordinary one, the safe side.
_REFUSED = re.compile(
    r"\b(?:verzicht\w*|absehen|abzusehen|abgesehen)\b|\b(?:sehen|sehe|sieht)\s+(?:\S+\s+){0,4}?ab\b|"
    r"\bwären?\s+(?:\S+\s+){0,5}?(?:berechtigt|befugt)\b",
    re.I,
)
_SENTENCE_END = re.compile(r"[!?;\n]|\.(?=\s+[A-ZÄÖÜ]|\s*$)")
#: A special termination with the statutory notice period ("mit der gesetzlichen Frist", "mit gesetzlicher
#: Kündigungsfrist" as § 573d BGB is headed, "with statutory notice"): the hardship objection applies to it
#: (§ 574 Abs. 1 BGB excludes only a notice without notice period; § 575a Abs. 2 BGB for a fixed term; the
#: buyer at a forced sale, § 57a ZVG; the insolvency administrator, § 111 InsO; heirs, § 564 BGB; the end
#: of a usufruct, § 1056 BGB).
_STATUTORY_PERIOD = re.compile(
    r"(?:mit|unter\s+(?:einhaltung|wahrung))\s+(?:der\s+|einer\s+)?gesetzliche[nr]?\s+(?:kündigungs)?frist|"
    r"statutory\s+(?:notice(?:\s+period)?|period)|\b57(?:3d|5a)\b[^§]{0,20}\bBGB\b|\b57a\b[^§]{0,20}\bZVG\b|"
    r"\b111\b[^§]{0,20}\bInsO\b|\b564\b[^§]{0,20}\bBGB\b|\b1056\b[^§]{0,20}\bBGB\b",
    re.I,
)

#: … which only counts when it is said of the notice itself: not denied before it in its sentence ("without
#: statutory notice", "nicht mit der gesetzlichen Frist") — "ohne" and "without" deny it too.
_STATUTORY_DENIED = re.compile(r"\b(?:nicht|kein\w*|ohne|not|no|without)\b[^.!?;\n]{0,30}$", re.I)

#: A notice without notice period that also gives notice with one "in the alternative": *hilfsweise*,
#: "vorsorglich (auch) ordentlich", "zugleich ordentlich", or what it becomes if it fails ("gilt sie als
#: ordentliche Kündigung", "in eine ordentliche Kündigung umgedeutet").
_ORDINARILY = r"(?:ordentlich|fristgerecht|fristgemä(?:ß|ss))"
_ALTERNATIVE_NOTICE = re.compile(
    rf"hilfsweise|(?:vorsorglich|zugleich|gleichzeitig|jedenfalls)\s+(?:\S+\s+){{0,4}}?{_ORDINARILY}|"
    r"\bvorsorglich\s+(?:\S+\s+){0,4}?(?:zum|per|mit\s+ablauf|auf\s+den)\b|"
    rf"\bgilt\s+(?:\S+\s+){{0,4}}?als\s+(?:\S+\s+)?{_ORDINARILY}|"
    rf"\bals\s+{_ORDINARILY}\w*\s+kündigung\s+(?:\S+\s+){{0,2}}?(?:gelten|werten|verstehen|behandeln)|"
    rf"(?:umgedeutet|umdeutung)\s+(?:\S+\s+){{0,3}}?{_ORDINARILY}|"
    rf"{_ORDINARILY}\w*\s+kündigung\s+(?:\S+\s+){{0,2}}?(?:umgedeutet|umzudeuten|umdeuten)|"
    r"\bersatzweise|\bander(?:e)?nfalls\b|\bfür\s+den\s+fall\W+(?:\S+\s+){0,5}?(?:der\s+)?(?:unwirksam|nicht\s+wirksam|ungültig)|"
    r"\bsollte\s+(?:\S+\s+){0,6}?(?:unwirksam|nicht\s+wirksam|ungültig)|"
    r"alternatively|in the alternative",
    re.I,
)
#: … and, said of a notice certainly without notice period, a later end it also names: the next permissible
#: date ("fristlos, spätestens zum nächstmöglichen Zeitpunkt", "zum nächsten zulässigen Termin", "zum Ende der
#: gesetzlichen Kündigungsfrist") or any day at least two months after the letter's date ("fristlos, zugleich
#: vorsorglich zum 31.01.2027", "mit Ablauf des 31. Jan. 2027", "Ende Januar 2027") — a notice without notice
#: period ends the tenancy at once, so a later end can only be that of a notice with one ("when
#: unsure, it is an ordinary notice").
_NEXT_END_WORDS = re.compile(
    r"nächst(?:möglich|zulässig)|nächste[nmrs]?\s+(?:zulässig|möglich|erlaubt)\w*|"
    r"(?:zum|mit|per)\s+(?:ende|ablauf)\s+der\s+(?:\w+\s+)?kündigungsfrist|"
    r"next\s+(?:possible|permissible)",
    re.I,
)
_GERMAN_MONTHS = (
    "januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november",
    "dezember",
)  # fmt: skip
#: A month's end without its day: "Ende Januar 2027", "Monatsende Januar 2027", "Ende des Monats Januar 2027".
_MONTH_END = re.compile(
    rf"\b(?:monats)?ende\s+(?:des\s+monats\s+)?(?P<name>{'|'.join(_GERMAN_MONTHS)})\s+(?P<y>\d{{4}})\b",
    re.I,
)

_SGB3_38 = re.compile(
    r"\b38\b[^§]{0,20}\bSGB\s*(?:III|3)\b|arbeits?suchend\s+(?:zu\s+)?(?:ge)?meld|"
    r"meld\w*\s+(?:\S+\s+){0,4}arbeits?suchend\b",
    re.I,
)
_BGB_558B = re.compile(r"\b558b\b[^§]{0,20}\bBGB\b", re.I)
_BGB_574B = re.compile(r"\b574b?\b[^§]{0,20}\bBGB\b", re.I)
#: The tenant's objections to an operating-cost statement: its statute or its words.
_BGB_556_3 = re.compile(
    r"\b556\s+Abs\.?\s*3\b[^§]{0,20}\bBGB\b"
    r"|\beinwendungen?\b[^.]{0,40}\b(?:betriebs|neben|heiz)kosten\w*abrechnung|\bobjections?\b[^.]{0,40}\bstatement\b",
    re.I,
)
_WITHDRAWAL = re.compile(
    r"\b35[56]\b[^§]{0,20}\bBGB\b|widerrufs(?:frist|recht|belehrung)|right of withdrawal|withdrawal period",
    re.I,
)
#: Withdrawal rights of other laws, with their own periods (insurance: 14 or 30 days, § 8, § 152 VVG).
_OTHER_WITHDRAWAL_LAW = re.compile(r"\b(?:VVG|FernUSG|KAGB|VermAnlG|WpPG)\b")
#: § 2 KSchG itself — never "§ 4 S. 2 KSchG", the court action's sentence.
_KSCHG_2 = re.compile(r"§§?\s*2\b[^§]{0,20}?\bKSchG\b", re.I)
#: The reservation an employee declares to an Änderungskündigung itself: accepting under reservation ("Annahme unter
#: Vorbehalt", "unter dem Vorbehalt annehmen"), or a "Vorbehalt" said with the change it is about ("Vorbehalt, dass
#: die Änderung der Arbeitsbedingungen sozial gerechtfertigt ist") — never another reservation a dismissal names ("Die
#: Auszahlung der Abfindung steht unter dem Vorbehalt, dass …").
_RESERVATION = re.compile(
    r"(?:annahme|annehmen|angenommen|akzeptier\w*|einverstanden)\W+(?:\w+\W+){0,4}?unter\s+(?:dem\s+)?vorbehalt"
    r"|unter\s+(?:dem\s+)?vorbehalt\W+(?:\w+\W+){0,4}?(?:an(?:zu)?nehmen|angenommen|akzeptier\w*)"
    r"|vorbehalt\w*[^.]{0,80}?(?:sozial\s+(?:un)?gerechtfertigt|änderung\w*|arbeitsbedingungen)"
    r"|(?:sozial\s+(?:un)?gerechtfertigt|änderung\w*|arbeitsbedingungen)[^.]{0,80}?vorbehalt"
    r"|accept\w*\s+(?:\w+\s+){0,4}?under\s+(?:a\s+|the\s+)?reservation|reservation\b[^.]{0,60}?(?:change|terms|socially)",
    re.I,
)
#: The claim that a fixed term is invalid (§ 17 TzBfG): its statute or its name.
_TZBFG_17_STATUTE = re.compile(r"\b17\b[^§]{0,20}\bTzBfG\b", re.I)
_TZBFG_17 = re.compile(
    rf"{_TZBFG_17_STATUTE.pattern}|entfristungsklage|befristungs(?:kontroll|schutz)klage", re.I
)
#: Renouncing an inheritance (§ 1944 BGB): its statute, as a date's legal basis …
_BGB_1944 = re.compile(r"\b1944\b[^§]{0,20}\bBGB\b", re.I)
#: … or the renunciation's words, in a court's letter (a probate court's): a bank's or a creditor's letter asking for
#: "Ihre Ausschlagungserklärung" by its own date sets no renunciation period.
_RENOUNCING = re.compile(
    r"\bausschlagung\w*|\berbschaft\s+aus(?:zu)?schlagen|\b(?:renounc|disclaim)\w*\s+(?:\w+\s+){0,2}inheritance",
    re.I,
)
#: A will or a contract of inheritance the probate court announces (§ 1944 Abs. 2 S. 2 BGB): "Testamentseröffnung",
#: "Eröffnung der Verfügung von Todes wegen", "Erbvertrag", "testamentarisch", "letztwillige Verfügung".
_WILL = re.compile(
    r"testament\w*|verfügung\w*\s+von\s+todes\s+wegen|erbvertrag\w*|letztwillig\w*|\blast\s+will\b", re.I
)
#: An Änderungskündigung by its name or its statute: the words that make a change of terms a dismissal
#: (:func:`terms_change_notice`).
_CHANGE_NOTICE = re.compile(r"änderungskündigung|änderungsschutzklage|§§?\s*2\b[^§]{0,20}?\bKSchG\b", re.I)
#: … and the other words a dismissal that offers to go on under changed terms uses (:func:`change_of_terms`):
#: "Änderung der Arbeitsbedingungen", "neue Arbeitsbedingungen ab …", "Fortsetzung zu geänderten Bedingungen",
#: "Annahme unter Vorbehalt", "change of terms".
_CHANGE_OF_TERMS = re.compile(
    rf"{_CHANGE_NOTICE.pattern}|änderungsangebot"
    r"|änderung\w*\s+(?:der|ihrer|ihres|des)\s+(?:arbeitsbedingungen|arbeitsvertrag\w*|vertragsbedingungen)"
    r"|(?:neue|geänderte|veränderte)n?\s+(?:arbeits|vertrags)bedingungen"
    r"|zu\s+(?:den\s+)?(?:geänderten|veränderten|neuen)\s+(?:arbeits|vertrags)?bedingungen"
    r"|annahme\s+unter\s+(?:dem\s+)?vorbehalt|unter\s+(?:dem\s+)?vorbehalt\s+an(?:zu)?nehmen"
    r"|change\s+of\s+(?:terms|contract)|(?:changed|amended|altered|new)\s+(?:working\s+)?(?:terms|conditions)",
    re.I,
)
#: A job's fixed term ending ("Ihr befristeter Arbeitsvertrag endet am …", "Nichtverlängerung", "läuft … aus").
_FIXED_TERM = re.compile(
    r"\bbefristet\w*|\bbefristung\w*|\bzweckbefrist\w*|nichtverlängerung\w*|nicht\s+(?:mehr\s+)?verlängert"
    r"|keine\s+verlängerung|nicht\s+(?:zu\s+)?verlängern|\bausläuft\b|\bauslaufen\w*|\bläuft\b[^.\n]{0,80}?\baus\b"
    r"|fixed[- ]term|non-renewal|not\s+be\s+(?:renewed|extended)|will\s+not\s+(?:be\s+)?(?:renew|extend)\w*",
    re.I,
)
#: … what the fixed term must be said of: the job, never its probation (*Probezeit*, which ends into a lasting job).
_JOB_CONTRACT = re.compile(
    r"arbeits(?:vertrag|verhältnis)\w*|\bvertrag\w*|beschäftigung\w*|contract|employment", re.I
)
_PROBATION = re.compile(r"probezeit|probation", re.I)
#: A job going on: extended, converted into a lasting one, taken on ("Wir verlängern Ihren befristeten Vertrag",
#: "unbefristet weiterbeschäftigen") — not the court action against its end (*Entfristungsklage*). Negated ("wird nicht
#: verlängert") it is the fixed term ending.
_JOB_GOES_ON = re.compile(
    r"\b(?:verlänger\w*|entfrist(?!ungsklage)\w*|unbefristet\w*|übernommen|übernehmen|fortgesetzt|fortsetzen|fortzusetzen"
    r"|renew\w*|extend\w*|permanent)",
    re.I,
)
#: Notice given (*Kündigung*): a fixed-term job ended by notice is a dismissal ("Hiermit kündigen wir Ihr befristetes
#: Arbeitsverhältnis …") — not "ohne dass es einer Kündigung bedarf", a negated sentence.
_NOTICE_GIVEN = re.compile(r"\bkündig\w*|\bkündigung\w*|\bgekündigt\b", re.I)
#: A probate court (*Nachlassgericht*, "Amtsgericht … – Nachlassgericht –", a *Nachlasssache*).
_PROBATE = re.compile(r"nachlass|probate", re.I)
#: The letter tells the reader they are an heir: a will opened, the reason they are called, the renunciation.
_HEIR = re.compile(
    r"\berb(?:e|en|in|innen|schaft|folge|fall|lasser\w*|vertrag\w*|teil\w*|quote)\b|testament\w*"
    r"|verfügung\w*\s+von\s+todes\s+wegen|\bausschlag\w*|\bheirs?\b|\binherit\w*",
    re.I,
)
#: A word that negates its sentence ("Eine Weiterbeschäftigung zu geänderten Bedingungen ist nicht möglich").
_SENTENCE_NEGATED = re.compile(r"\b(?:nicht|kein\w*|ohne|not|no|never|without|weder)\b", re.I)
#: Who ends a job, as :func:`_about` reads it.
_JOB = ("employment", "employer")

_TENANCY = ("rent_lease", "landlord", "rent")
#: What a termination by the other side ends, by the contract's category, the letter's or the sender's kind.
_TERMINATED: dict[str, HighStakesKind] = {
    "employment": "dismissal",
    "employer": "dismissal",
    **dict.fromkeys(_TENANCY, "landlord_notice"),
}
_DECLARING: tuple[DateNature, ...] = ("objection", "payment", "declaration")


def _quoted_text(extraction: DocumentExtraction) -> str:
    """The letter's own wording as the reading quotes it (quotes, date wordings, legal bases)."""
    parts: list[str] = []
    for item in extraction.items:
        parts += [item.quote, item.date.text, item.date.legal_basis or ""]
    for fact in extraction.key_facts:
        parts.append(fact.quote)
    if extraction.remedy is not None:
        remedy = extraction.remedy
        parts += [remedy.quote or "", remedy.period_text or "", remedy.form_text or ""]
    if extraction.change is not None:
        parts.append(extraction.change.quote)
    return "\n".join(part for part in parts if part)


def _reading_text(extraction: DocumentExtraction) -> str:
    """What the letter says according to the reading (not the model's advice prose)."""
    parts = [extraction.title, extraction.summary, _quoted_text(extraction)]
    for item in extraction.items:
        parts.append(item.title)
    for fact in extraction.key_facts:
        parts += [fact.label, fact.value]
    if extraction.remedy is not None:
        parts.append(extraction.remedy.addressee or "")
    return "\n".join(part for part in parts if part)


def _about(extraction: DocumentExtraction, markers: tuple[str, ...]) -> bool:
    """Whether the letter's kind, its sender's kind or its contract's category is one of ``markers``."""
    sender = extraction.sender.kind if extraction.sender else None
    category = extraction.contract.category if extraction.contract else None
    return extraction.kind in markers or sender in markers or category in markers


def _objection_dates(extraction: DocumentExtraction) -> list[str]:
    """The wording of the letter's objection dates (their text, legal basis and quote)."""
    return [
        f"{item.date.legal_basis or ''} {item.date.text} {item.quote}"
        for item in extraction.items
        if item.date.nature == "objection"
    ]


def _respondent(extraction: DocumentExtraction) -> bool:
    """Whether the letter asks the person to answer as the respondent: it states a *Widerspruch* or
    *Einspruch* remedy, or gives an objection date (a court's notice to a claimant does neither)."""
    remedy = extraction.remedy.type if extraction.remedy else None
    return remedy in ("widerspruch", "einspruch") or bool(_objection_dates(extraction))


def _stated_remedy(extraction: DocumentExtraction) -> HighStakesKind | None:
    """The order the letter's remedy belongs to: the remedy block's, else its objection dates' wording
    when it names only one of *Widerspruch* and *Einspruch*."""
    remedy = extraction.remedy.type if extraction.remedy else None
    if remedy == "einspruch":
        return "enforcement_order"
    if remedy == "widerspruch":
        return "court_payment_order"
    wording = "\n".join(_objection_dates(extraction))
    payment_order, enforcement = bool(_WIDERSPRUCH.search(wording)), bool(_EINSPRUCH.search(wording))
    if payment_order == enforcement:
        return None
    return "court_payment_order" if payment_order else "enforcement_order"


def _european_order(extraction: DocumentExtraction) -> bool:
    """Whether the reading names a European order for payment (:data:`_EUROPEAN_ORDER`): no German court
    order, whatever the model calls it."""
    return bool(_EUROPEAN_ORDER.search(_reading_text(extraction)))


def _court_order(extraction: DocumentExtraction) -> HighStakesKind | None:
    """Which court order a court's letter is (policy 1: respondent, then title, else remedy), or ``None``."""
    if not _respondent(extraction) or _european_order(extraction):
        return None
    named = _ORDER_TITLE.search(extraction.title)
    if named is not None:
        return "enforcement_order" if _ENFORCEMENT_TITLE.match(named.group()) else "court_payment_order"
    if not _COURT_ORDER_NAME.search(_reading_text(extraction)):
        return None
    return _stated_remedy(extraction)


def _names_a_place(rest: str) -> bool:
    """Whether what follows a court's abbreviation is its place: a word or two before any separator
    (" - ", ",", "(" …; joiners like "am" and a chamber's "II" don't count), and no company's legal form
    anywhere after it ("LG Electronics Deutschland GmbH", "AG Wohnbau GmbH")."""
    place = re.split(r"\s+[-–—]\s+|[,;/(]", rest, maxsplit=1)[0]
    words = [word for word in place.split() if not _PLACE_JOINER.fullmatch(word)]
    return 1 <= len(words) <= 2 and not _LEGAL_FORM.search(rest)


def _abbreviates_court(name: str) -> bool:
    """Whether ``name`` abbreviates a court before its place (*AG Hagen*, *ArbG Berlin*, *SG Berlin*,
    *VG Minden*): no company's legal form, and a place of a word or two (:func:`_names_a_place`) — or a
    federal court's, whose place may be left out (*BGH*, *BSG, 1. Senat*)."""
    abbreviation = _COURT_ABBREVIATION.search(name.strip())
    if abbreviation is not None and _names_a_place(abbreviation.group("rest")):
        return True
    federal = _FEDERAL_COURT_ABBREVIATION.search(name.strip())
    if federal is None or _LEGAL_FORM.search(name):
        return False
    return federal.group("rest") is None or _names_a_place(federal.group("rest"))


def is_court(name: str, kind: str | None = None) -> bool:
    """Whether a sender's name is a court's (policy 1): it names a kind of court (*Amtsgericht*, also *des
    Amtsgerichts*; *Zentrales Mahngericht*, *Verfassungsgerichtshof*), or abbreviates one before its place
    (*AG Hagen*, *ArbG Berlin*, *SG Berlin*, *VG Minden*; a federal court's needs none, *BGH*) when the
    sender's ``kind`` is an authority or ``other`` — a retailer "LG Electronics", a
    landlord "OLG Immobilien", or a name of unknown kind (``None``: a recipient typed in, see
    :func:`may_be_court`) is no court — and is no bailiff or court cashier. Not recognised: a court named
    only in English (the kind the model names covers its orders, policy 1)."""
    if _NOT_A_COURT.search(name):
        return False
    if _COURT_SENDER.search(name):
        return True
    return kind in _COURT_KINDS and _abbreviates_court(name)


def may_be_court(name: str) -> bool:
    """Whether a name of unknown kind (a recipient typed into a template letter) may be a court's: it
    abbreviates one before a place (*AG Hagen*, *LG Köln*, *AG Hagen – Abteilung 12*) and is no bailiff or
    court cashier. A company whose name starts like one without a legal form (*LG Electronics*) can't be
    told apart, so such a recipient gets a court's sending advice with a note that e-mail is fine if it
    isn't one: a request sent to a court by plain e-mail isn't validly filed, and a letter is always fine
    (the safe side, ADR 0010)."""
    return not _NOT_A_COURT.search(name) and (bool(_COURT_SENDER.search(name)) or _abbreviates_court(name))


def is_labour_court(name: str, kind: str | None = None) -> bool:
    """Whether a court is a labour court (Arbeitsgericht, Landesarbeitsgericht): its orders give one week,
    not two (§ 46a Abs. 3, § 59 ArbGG)."""
    return is_court(name, kind) and bool(_LABOUR_COURT.search(name))


def is_social_court(name: str, kind: str | None = None) -> bool:
    """Whether a court is a social court (Sozialgericht, Landes-, Bundessozialgericht): its periods count
    under § 64 SGG, not § 222 ZPO."""
    return is_court(name, kind) and bool(_SOCIAL_COURT.search(name))


def classify_letter(extraction: DocumentExtraction) -> HighStakesKind | None:
    """The high-stakes kind a letter is filed under, or ``None`` (policy 1 above): the kind code reads
    (:func:`_classify_by_reading`) when it reads one or the model names none, else the one the model names
    (``high_stakes_kind``) unless the rest of the reading rules it out (:func:`_vetoed`). The model's
    ``operating_costs`` is never filed: a statement is recognised on read (:func:`names_statement`)."""
    code = _classify_by_reading(extraction)
    model = extraction.high_stakes_kind
    if code is not None or model is None or model == "operating_costs" or _vetoed(extraction, model):
        return code
    return model


def _classify_by_reading(extraction: DocumentExtraction) -> HighStakesKind | None:
    """The high-stakes kind code reads from the model's reading, or ``None`` (the table of policy 1)."""
    sender = extraction.sender
    if sender is not None and is_court(sender.name, sender.kind):
        court_order = _court_order(extraction)
        if court_order is not None:
            return court_order
    change = extraction.change.type if extraction.change else None
    if change == "termination_by_provider":
        return _terminated(extraction)
    if terms_change_notice(extraction):
        return "dismissal"
    if change == "price_increase" and _about(extraction, _TENANCY) and _consent_request(extraction):
        return "rent_increase"
    return None


def _terminated(extraction: DocumentExtraction) -> HighStakesKind | None:
    """What a termination by the other side ends (policy 1): the contract it names decides first, then
    the letter's own kind, and only then the sender's kind — an employer ending the lease of a company
    flat (*Werkmietwohnung*) gives a landlord's notice, and one ending a job ticket neither."""
    category = extraction.contract.category if extraction.contract else None
    if category not in (None, "other"):
        return _TERMINATED.get(category)  # another contract (a gym, a job ticket): neither
    sender = extraction.sender.kind if extraction.sender else None
    return _TERMINATED.get(extraction.kind) or _TERMINATED.get(sender or "")


def _vetoed(extraction: DocumentExtraction, kind: HighStakesKind) -> bool:
    """Whether the rest of the reading rules out the kind the model names (policy 1): a court order from a
    sender that is clearly no court (:func:`_no_court`) or a European order for payment; a rent increase of
    a kind that needs no consent (:func:`_needs_no_consent`); a dismissal or a landlord's notice about a
    contract of another category (:func:`_other_contract`)."""
    if kind in ("court_payment_order", "enforcement_order"):
        return _no_court(extraction.sender) or _european_order(extraction)
    if kind == "rent_increase":
        return _needs_no_consent(extraction) or _quotes_another_increase(extraction)
    return _other_contract(extraction, kind)


def _quotes_another_increase(extraction: DocumentExtraction) -> bool:
    """Whether a rent increase only the model names is of another kind by what the reading quotes anywhere —
    graduated or index rent, a modernisation, operating-cost prepayments or §§ 559–560 BGB in a key fact, an
    item's quote or a legal basis — while nothing it quotes asks for consent (policy 1). Filed as a § 558
    request, such a letter's new rent would be dated a month late (§ 557b Abs. 3 S. 3 BGB owes an index rent
    from the start of the month after next) and called optional (§ 559b Abs. 2 BGB needs no consent)."""
    quoted = _quoted_text(extraction)
    another = _OTHER_INCREASE.search(quoted) or _MODERNISATION.search(quoted) or _COST_INCREASE.search(quoted)
    return bool(another) and not _ASKS_CONSENT.search(quoted)


def _no_court(sender: ExtractedParty | None) -> bool:
    """Whether a letter's sender is clearly no court: a bailiff or a court cashier (:data:`_NOT_A_COURT`),
    or a sender read as something no court is read as — a company (a debt collector), a landlord, a bank … —
    under a name that names no court (:func:`is_court`). A sender read as an authority or ``other`` may be a
    court whose name code doesn't recognise (one named only in English), and a letter without a sender may
    be a court's."""
    if sender is None:
        return False
    return not is_court(sender.name, sender.kind) and (
        sender.kind not in _COURT_KINDS or bool(_NOT_A_COURT.search(sender.name))
    )


def _other_contract(extraction: DocumentExtraction, kind: HighStakesKind) -> bool:
    """Whether the contract the reading names ends something other than ``kind`` (a dismissal or a
    landlord's notice): the contract decides first, as in :func:`_terminated` — a gym or a job ticket ends
    neither, a tenancy no job, a job no tenancy; a contract of category ``other`` says nothing."""
    category = extraction.contract.category if extraction.contract else None
    return category not in (None, "other") and _TERMINATED.get(category) != kind


def _consent_request(extraction: DocumentExtraction) -> bool:
    """Whether a rent increase asks for consent (policy 1): its quoted wording asks for it, and it is of no
    kind that needs none (:func:`_needs_no_consent`)."""
    return bool(_CONSENT.search(_quoted_text(extraction))) and not _needs_no_consent(extraction)


def _needs_no_consent(extraction: DocumentExtraction) -> bool:
    """Whether a rent increase is of a kind that needs no consent (policy 1): its own quote or its title
    names another kind of increase — graduated or index rent, or a § 559 or § 560 increase in the title;
    operating-cost prepayments or §§ 559–560 in its own quote, a prepayment adjustment in the title or a
    modernisation only when the increase's own quote doesn't ask for consent itself (a § 558 request names a
    modernised bathroom as a feature, quotes § 558 Abs. 1 S. 3 BGB on §§ 559–560 and may adjust the
    prepayments at the same time) — or something it quotes says no consent is needed."""
    quoted = _quoted_text(extraction)
    own = extraction.change.quote if extraction.change is not None else ""
    modernisation = bool(_MODERNISATION.search(f"{own}\n{extraction.title}")) and not _CONSENT.search(own)
    asks = bool(_ASKS_CONSENT.search(own))
    costs = bool(_COST_INCREASE.search(own) or _PREPAYMENT_TITLE.search(extraction.title))
    return bool(
        _OTHER_INCREASE.search(own)
        or _OTHER_INCREASE_TITLE.search(extraction.title)
        or (costs and not asks)
        or modernisation
        or _NO_CONSENT_NEEDED.search(quoted)
    )


def names_statement(extraction: DocumentExtraction) -> bool:
    """Whether a reading is an operating-cost statement (its card is worked out on read, policy 1): the
    model names it one (``high_stakes_kind``) or the reading does — in its title, or with a tenancy or a
    billing period, unless every mention only announces it (:func:`_only_announced`) —, and either way it isn't a
    reminder (a reminder about an old statement's back-payment quotes the statement without being it) and doesn't
    come from a utility or a public body."""
    sender = extraction.sender
    if extraction.kind == "dunning" or (sender is not None and sender.kind in _NOT_A_LANDLORD):
        return False
    if extraction.high_stakes_kind == "operating_costs":
        return True
    text = _reading_text(extraction)
    if not _OPERATING_COSTS.search(text):
        return False
    if _OPERATING_COSTS.search(extraction.title):
        return True
    about = _about(extraction, _TENANCY) or bool(_BILLING_PERIOD.search(text))
    return about and not _only_announced(text)


def _only_announced(text: str) -> bool:
    """Whether a reading names an operating-cost statement only as one still to come, or as what a meter reading is for
    — in a letter that ends the tenancy, or announces the reading: its sentences say so each time (a to-do's title
    says it by its own words: "Expect …"), and none says the statement comes with the letter, gives a result or asks for
    its payment."""
    sentences = [
        _SETTLED_PERIOD.sub(" ", _sentence(text, match)) for match in _OPERATING_COSTS.finditer(text)
    ]
    return all(
        (_ANNOUNCED.search(sentence) or _METERS_READ.search(sentence)) and not _ENCLOSED.search(sentence)
        for sentence in sentences
    )


def _sentence(text: str, match: re.Match[str]) -> str:
    """The sentence of ``text`` a match stands in (a line, or up to a full stop before a capital)."""
    start, stop = _sentence_bounds(text, match.start(), match.end())
    return text[start:stop]


def _sentence_bounds(
    text: str, start: int, end: int, ends: re.Pattern[str] = _SENTENCE_END
) -> tuple[int, int]:
    """Where the sentence of ``text`` that the span ``start``–``end`` stands in begins and ends (:func:`_sentence`;
    ``ends``: what ends a sentence)."""
    begin = max((found.end() for found in ends.finditer(text, 0, start)), default=0)
    stop = ends.search(text, end)
    return begin, stop.start() if stop else len(text)


def _said(pattern: re.Pattern[str], text: str) -> bool:
    """Whether ``pattern`` matches ``text`` in a sentence that isn't negated (:data:`_SENTENCE_NEGATED`)."""
    return any(not _SENTENCE_NEGATED.search(_sentence(text, match)) for match in pattern.finditer(text))


def change_of_terms(extraction: DocumentExtraction) -> bool:
    """Whether a dismissal is an *Änderungskündigung* (§ 2 KSchG): notice given together with an offer to go on
    under changed terms, as the reading says it (:data:`_CHANGE_OF_TERMS`: "Änderungskündigung", "Änderung der
    Arbeitsbedingungen", "neue Arbeitsbedingungen ab …", "Fortsetzung zu geänderten Bedingungen", "Annahme unter
    Vorbehalt", "change of terms") in a sentence that isn't negated — a plain dismissal often says "Eine
    Weiterbeschäftigung zu geänderten Bedingungen ist nicht möglich". Its deadlines are the reservation's (§ 2 S. 2
    KSchG) and the court action's against the change (§ 4 S. 2 KSchG), policy 3."""
    return _said(_CHANGE_OF_TERMS, _reading_text(extraction))


def terms_change_notice(extraction: DocumentExtraction) -> bool:
    """Whether a change of terms the reading doesn't record as a termination is an *Änderungskündigung* all the
    same (policy 1): a change about a job (``terms_change`` or ``other``, the contract deciding first as for a
    termination) that the reading names one, or its statute or its court action ("Änderungskündigung", "§ 2
    KSchG", "Änderungsschutzklage", not negated). It is a dismissal with an offer: filed as one, it gets the law's
    deadlines, and its end is the change's effective date (:func:`announced_end`)."""
    change = extraction.change.type if extraction.change else None
    return (
        change in ("terms_change", "other")
        and _terminated(extraction) == "dismissal"
        and _said(_CHANGE_NOTICE, _reading_text(extraction))
    )


def fixed_term_end(extraction: DocumentExtraction) -> date | None:
    """The agreed end of a fixed-term job the letter says is ending, or ``None`` (policy 3: § 17 TzBfG).

    The letter is about a job (its kind, its sender's or its contract's, :func:`_about`), a sentence of the reading
    names its fixed term ending (:data:`_FIXED_TERM`: "befristet", "Befristung", "Nichtverlängerung", "nicht
    verlängert", "läuft … aus", "fixed-term", "will not be renewed") together with the contract — never its probation
    —, and no sentence that isn't negated says the job goes on (extended, converted into a lasting one, taken on) or
    gives notice (*Kündigung*: a fixed-term job ended by notice is a dismissal, whose court action runs from the
    notice's arrival, § 4 KSchG). The end is the change's (its effective date, or the day before when that is the
    first day without the job: :func:`change_end`) or the contract's end date, the earlier when both are read (a later
    one would make the deadline later); without either, none."""
    text = _reading_text(extraction)
    if not _about(extraction, _JOB) or _said(_JOB_GOES_ON, text) or _said(_NOTICE_GIVEN, text):
        return None
    named = any(
        _JOB_CONTRACT.search(sentence) and not _PROBATION.search(sentence)
        for match in _FIXED_TERM.finditer(text)
        for sentence in (_sentence(text, match),)
    )
    if not named:
        return None
    change, contract = extraction.change, extraction.contract
    ends = [
        change_end(change)
        if change is not None and change.type not in ("price_increase", "price_decrease")
        else None,
        _parse_day(contract.end_date)
        if contract is not None and contract.category in ("employment", "other")
        else None,
    ]
    known = [end for end in ends if end is not None]
    return min(known) if known else None


def heir_by_will(extraction: DocumentExtraction) -> bool:
    """Whether a probate court's letter calls the reader heir under a will or a contract of inheritance it announces
    (:data:`_WILL`: "Testamentseröffnung", "Verfügung von Todes wegen", "Erbvertrag"), said in a sentence that isn't
    negated ("Ein Testament liegt nicht vor" is a statutory heir's). For such an heir the six weeks to renounce don't
    start before the court announced it (§ 1944 Abs. 2 S. 2 BGB) — in practice its letter's arrival; a statutory
    heir's start when they learned of the death and that they are heir (S. 1), which may be earlier
    (``RuleContext.heir_by_will``, :func:`ordnung.rules.letters._renunciation`)."""
    return _said(_WILL, _reading_text(extraction))


def probate_heir(extraction: DocumentExtraction) -> bool:
    """Whether a probate court tells the reader they are an heir (policy 3: § 1944 BGB): the sender is a court
    (:func:`is_court`) that is a probate court by its name or the reading's words (*Nachlassgericht*,
    *Nachlasssache*), and the reading names an inheritance — an heir, a will opened (*Testamentseröffnung*,
    "Eröffnung einer Verfügung von Todes wegen"), the order of succession or the renunciation (*Ausschlagung*).
    A probate court's letter about an inheritance that only asks for information is filed so too: offering the
    renunciation's deadline when it isn't needed is the safe side of missing it — after it the heir has accepted,
    debts included (§ 1943 BGB)."""
    sender = extraction.sender
    if sender is None or not is_court(sender.name, sender.kind):
        return False
    text = _reading_text(extraction)
    return bool(_PROBATE.search(f"{sender.name}\n{text}")) and bool(_HEIR.search(text))


#: A negation that ends the clause after a wording: "Eine außerordentliche Kündigung sprechen wir nicht
#: aus", "eine fristlose Kündigung ist damit nicht verbunden" — not "wegen nicht gezahlter Miete".
_NEGATED_AFTER = re.compile(r"\b(?:nicht|nie|niemals|keinesfalls|not|never)(?:\s+[^\s,]+)?\s*$", re.I)


def _asserted(text: str, match: re.Match[str], *, statute: bool = False) -> bool:
    """Whether a wording in ``text`` is said in its sentence: not negated (before it, or at the end of its
    clause), not refused (:data:`_REFUSED`), and not a notice only reserved (:data:`_NOTICE` governed by a
    reservation before it or right after it; a wording without :data:`_NOTICE` after it by a reservation right
    after it). A ``statute`` (:data:`_EXTRAORDINARY_STATUTE`) is only reserved with any reservation in its
    sentence: "eine Kündigung nach § 543 BGB behalten wir uns vor"."""
    starts = [end.end() for end in _SENTENCE_END.finditer(text, 0, match.start())]
    after = _SENTENCE_END.search(text, match.end())
    before = text[starts[-1] if starts else 0 : match.start()]
    rest = text[match.end() : after.start() if after else len(text)]
    if _NEGATED.search(before) or _NEGATED_AFTER.search(rest.split(",", 1)[0]):
        return False
    if _REFUSED.search(f"{before} {rest}"):
        return False
    if statute and _RESERVING.search(f"{before} {rest}"):
        return False
    notice = _NOTICE.match(rest)
    if notice is None:
        return not _RESERVED_AFTER.match(rest)
    return not (_RESERVING.search(before) or _RESERVED_AFTER.match(rest, notice.end()))


def _gives_statutory_period(text: str) -> bool:
    """Whether ``text`` (the title, or the termination's own quote) gives the notice itself the statutory
    period (:data:`_STATUTORY_PERIOD`): not denied in its sentence ("without statutory notice"), and not in
    the notice given in the alternative — anything after *hilfsweise* ("fristlos, hilfsweise ordentlich
    unter Einhaltung der gesetzlichen Kündigungsfrist") is that notice's period, not this one's."""
    alternative = _ALTERNATIVE_NOTICE.search(text)
    for match in _STATUTORY_PERIOD.finditer(text):
        if alternative is not None and alternative.start() < match.start():
            return False  # the rest of the text is the notice given in the alternative
        starts = [end.end() for end in _SENTENCE_END.finditer(text, 0, match.start())]
        if not _STATUTORY_DENIED.search(text[starts[-1] if starts else 0 : match.start()]):
            return True
    return False


def _gives_ordinary(text: str) -> bool:
    """Whether ``text`` (the title, or the termination's own quote) calls the notice itself ordinary
    (:data:`_ORDINARY`): said, not negated or only reserved, and before any notice given in the alternative
    ("fristlos, hilfsweise ordentlich" is still a notice without notice period)."""
    alternative = _ALTERNATIVE_NOTICE.search(text)
    for match in _ORDINARY.finditer(text):
        if alternative is not None and alternative.start() <= match.start():
            return False
        if _asserted(text, match):
            return True
    return False


NoticeWithoutPeriod = Literal["certain", "probable"]


def notice_without_period(
    extraction: DocumentExtraction, letter_date: date | None = None
) -> NoticeWithoutPeriod | None:
    """Whether a termination is one without notice period (*fristlos*), the only one the hardship
    objection doesn't apply to (§ 574 Abs. 1 S. 2 BGB): ``"certain"``, ``"probable"`` or ``None``.

    Only the termination's own quote and the reading's title count — never the model's summary or
    other quotes, which may mention a *fristlose Kündigung* the landlord only reserves. The wording must
    say it — *fristlos*, "ohne Einhaltung einer Kündigungsfrist", "without notice", § 543 or § 569 BGB
    (``"certain"``), or only "außerordentlich"/"extraordinary" said of the notice itself ("außerordentliche
    Kündigung", "kündigen … außerordentlich" — never an adverb of something else, "wegen Ihres
    außerordentlich störenden Verhaltens"), which may also be a special termination with the statutory
    period (§ 573d BGB; ``"probable"``) — and not deny it (before it, or at the end of its clause: "eine
    fristlose Kündigung ist damit nicht verbunden") or only reserve it. The notice itself must not be called
    ordinary (*ordentlich*, *fristgerecht*, *fristgemäß* before any notice given in the alternative), nor be
    given the statutory period (*mit der gesetzlichen Frist*, *mit gesetzlicher Kündigungsfrist*, "with
    statutory notice": a special termination the objection applies to) — a statutory period that is denied
    ("without statutory notice") or belongs to the notice given in the alternative ("fristlos, hilfsweise
    ordentlich unter Einhaltung der gesetzlichen Kündigungsfrist") doesn't count (:func:`_gives_statutory_period`).
    And the tenancy must end soon: no end stated, or one less than two months after the letter's date
    (``letter_date``, else the reading's) — unless it is the end of a notice given in the alternative
    (*hilfsweise*). When unsure, it is an ordinary notice: its objection to-do is kept, and the card says it
    doesn't apply to a notice without notice period.
    """
    own = extraction.change.quote if extraction.change is not None else ""
    text = f"{extraction.title}\n{own}"
    if any(_gives_statutory_period(part) or _gives_ordinary(part) for part in (extraction.title, own)):
        return None
    if any(_asserted(text, match) for match in _EXTRAORDINARY.finditer(text)):
        strength: NoticeWithoutPeriod = "certain"
    elif _states_statute(text) or any(_asserted(text, match) for match in _EXTRAORDINARY_ONLY.finditer(text)):
        strength = "probable"
    else:
        return None
    end = announced_end(extraction)
    written = letter_date or _parse_day(extraction.document_date)
    # a later end the reading gives may be the notice's own (an ordinary notice); one given by a word such
    # as "hilfsweise" is the notice's in the alternative
    if end is None or _ALTERNATIVE_NOTICE.search(text):
        return strength
    return strength if written is not None and notice_objection_deadline(end) < written else None


def extraordinary_notice(extraction: DocumentExtraction, letter_date: date | None = None) -> bool:
    """Whether a termination reads as one without notice period, certainly or probably
    (:func:`notice_without_period`): its card says what that means for the hardship objection."""
    return notice_without_period(extraction, letter_date) is not None


def objection_excluded(extraction: DocumentExtraction, letter_date: date | None = None) -> bool:
    """Whether the hardship objection is out of the question for a termination: it is certainly one
    without notice period (:func:`notice_without_period`) and gives no notice with one in the alternative
    (:func:`alternative_notice`). Then no objection to-do is filed and none is drafted; for a notice only
    probably without notice period ("außerordentlich") both are kept, the safe side (ADR 0010)."""
    return notice_without_period(extraction, letter_date) == "certain" and not alternative_notice(extraction)


def alternative_notice(extraction: DocumentExtraction) -> bool:
    """Whether a notice without notice period also gives notice with one in the alternative
    (*hilfsweise fristgemäß*, *ersatzweise*, *andernfalls*, "sollte die fristlose Kündigung unwirksam sein"):
    its objection to-do and letter are kept — the hardship objection is excluded against it too if the
    grounds for the notice without notice period existed (§ 574 Abs. 1 S. 2 BGB; BGH VIII ZR 323/18), but
    they may not have, and the card says so. A notice certainly without notice period that also names a later
    end (:data:`_NEXT_END_WORDS`, a day at least two months after the letter's date: :func:`_later_end`) gives
    one too, whatever connects them. Like :func:`extraordinary_notice`, only the termination's own quote and
    the reading's title count — never the model's summary ("alternatively you may pay the arrears")."""
    own = extraction.change.quote if extraction.change is not None else ""
    text = f"{extraction.title}\n{own}"
    if _ALTERNATIVE_NOTICE.search(text):
        return True
    if not (any(_asserted(text, match) for match in _EXTRAORDINARY.finditer(text)) or _states_statute(text)):
        return False
    return bool(_NEXT_END_WORDS.search(text)) or _later_end(text, _parse_day(extraction.document_date))


def _states_statute(text: str) -> bool:
    """Whether ``text`` gives the notice under a statute of a notice without notice period, not reserved,
    refused or negated (:data:`_EXTRAORDINARY_STATUTE`)."""
    return any(_asserted(text, match, statute=True) for match in _EXTRAORDINARY_STATUTE.finditer(text))


def _later_end(text: str, letter_date: date | None) -> bool:
    """Whether ``text`` names any day (``zum 31.01.2027``, ``mit Ablauf des 31. Jan. 2027``, ``2027-01-31``;
    a month's end, ``Ende Januar 2027``) the hardship objection could still be raised against: two months
    before it is not before the letter's date (unknown: any day counts — the safe side)."""
    ends = [mention.as_date() for mention in parse_dates(text)]
    ends += [
        month_end(date(int(found.group("y")), _GERMAN_MONTHS.index(found.group("name").lower()) + 1, 1))
        for found in _MONTH_END.finditer(text)
    ]
    return any(
        end is not None and (letter_date is None or notice_objection_deadline(end) >= letter_date)
        for end in ends
    )


def letter_kind(extraction: DocumentExtraction) -> LetterKind:
    """The kind a letter is filed as: its high-stakes kind, else the model's."""
    return classify_letter(extraction) or extraction.kind


def cites_statute(rule_id: str, spec: DateSpec) -> bool:
    """Whether ``spec`` names the statute of the letter rule ``rule_id`` (§ 2 KSchG, § 17 TzBfG, § 1944 BGB), not only
    its words: a date routed by words alone may be one the letter sets for another step
    (:func:`ordnung.rules.letters._statutory_date`)."""
    statute = {"kschg_2": _KSCHG_2, "tzbfg_17": _TZBFG_17_STATUTE, "bgb_1944": _BGB_1944}.get(rule_id)
    return statute is None or bool(statute.search(f"{spec.legal_basis or ''} {spec.text}"))


def _parse_day(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value.strip()[:10]) if value else None
    except ValueError:
        return None


#: A day written as the last one of a job or a contract: "zum 31.01.2027", "mit Ablauf des 31.01.2027", "zum Ablauf
#: des 31.01.2027", "endet am 31.03.2027" (also with up to three words between: "endet er erst am 31.08.2027", "endet
#: das Arbeitsverhältnis mit dem 31.03.2027"), "bis zum 31.03.2027 befristet".
_END_WORDS = re.compile(
    r"(?:\bzum|\b(?:mit|zum)\s+ablauf\s+(?:des|vom)|\bende[nt]?\s+(?:[^\s.,;:!?]+\s+){0,3}?(?:am|zum|mit\s+dem)"
    r"|\bbis\s+(?:zum|einschließlich)|\bläuft\s+(?:am|zum)|\buntil|\bends?\s+on|\bexpires?\s+on)"
    r"\s+(?:dem\s+|den\s+|the\s+)?$",
    re.I,
)
#: … or after it: "läuft am 31.03.2027 aus", "endet der Vertrag am 31.03.2027" read the other way.
_END_AFTER = re.compile(r"^\s*,?\s*(?:aus|ab|endet|enden|ausläuft|abläuft)\b", re.I)


def change_end(change: ExtractedChange) -> date | None:
    """The last day of the job or the old terms a change ends: a termination's effective date is its end ("zum
    31.01.2027"); any other change's is the first day the new situation applies ("Ab dem 01.02.2027 gelten neue
    Arbeitsbedingungen", "Ab dem 01.04.2027 besteht kein Arbeitsverhältnis mehr"), so its end is the day before —
    unless its quote writes that day as an end (:data:`_END_WORDS`, :data:`_END_AFTER`: "zum 31.03.2027", "mit Ablauf
    des 31.03.2027", "läuft am 31.03.2027 aus").
    Deadlines counted from the end (§ 38 SGB III, § 2 S. 2 KSchG, § 17 TzBfG) are a day late from the first day of
    the new situation; the day before is never later than the real end."""
    day = _parse_day(change.effective_date)
    if day is None or change.type == "termination_by_provider":
        return day
    written_as_end = any(
        mention.as_date() == day
        and (_END_WORDS.search(change.quote[:start]) or _END_AFTER.match(change.quote[end:]))
        for start, end, mention in date_spans(change.quote)
    )
    return day if written_as_end else day - timedelta(days=1)


#: A sentence that ends the job or the tenancy: it gives notice ("kündigen wir … zum", "Kündigung zum", "terminate") …
_NOTICE_WORDS = re.compile(r"\bkündig\w*|\bgekündigt\b|\bkündigung\w*|\bterminat\w*|\bdismiss\w*", re.I)
#: … or names the end ("endet", "beendet", "Ende", "läuft … aus", "ends") of the job or the tenancy itself
#: ("Arbeitsverhältnis", "Mietvertrag", "Ihr Vertrag", "employment", "tenancy") — never another thing's end ("Die
#: Sozialbindung der Wohnung endet am …", "Der Untermietvertrag Ihres Mitbewohners endet am …").
_ENDING = re.compile(
    r"\bende[nt]?\b|\bbeend\w*|\bauflös\w*|\baufgelöst\b|\bausläuft\b|\babläuft\b|\bablauf\b|\bends?\b"
    r"|\bending\b|\bexpires?\b",
    re.I,
)
_JOB_OR_TENANCY = re.compile(
    r"(?<![^\W\d_])(?:(?:arbeits|miet|dienst|ausbildungs|beschäftigungs|anstellungs|pacht|vertrags)?verhältnis\w*"
    r"|(?:arbeits|miet|dienst|ausbildungs|anstellungs|pacht)?vertrag\w*|beschäftigung\w*|employment|tenancy|lease"
    r"|contract|job)(?![^\W\d_])",
    re.I,
)
#: A notice "to the next permissible date" (*zum nächstmöglichen / nächstzulässigen Termin*, "to the next possible
#: date"): its end is the law's, never a day the letter adds ("voraussichtlich zum …", "das ist der …").
_NEXT_POSSIBLE = re.compile(
    r"nächst(?:möglich|zulässig)|nächste[nmrs]?\s+(?:zulässig|möglich|erlaubt)\w*|next\s+(?:possible|permissible)",
    re.I,
)
#: … and a condition it is said under, which makes it the notice's fallback ("sollte die Kündigung diesen Termin nicht
#: wahren, gilt sie zum nächstzulässigen Termin", "if this date is too early, …").
_FALLBACK = re.compile(r"\b(?:sollte[nt]?|falls|sofern|soweit|if|should)\b", re.I)
#: A day only expected, planned or bounded ("endet voraussichtlich am …", "endet spätestens am …", "frühestens zum …",
#: "ca.", "der Abriss ist zum … geplant", "expected"): not the end the notice states.
_HEDGED = re.compile(
    r"(?<![^\W\d_])(?:voraussichtlich\w*|vermutlich\w*|spätestens|frühestens|circa|etwa|ungefähr|geplant\w*"
    r"|vorgesehen\w*|expected|probably|approximately|planned|scheduled)(?![^\W\d_])|\bca\.|\bat\s+the\s+(?:latest|earliest)\b",
    re.I,
)
_HEDGE_BEFORE = 60  # the characters before a day (in its sentence) a hedge may stand in
_HEDGE_AFTER = re.compile(r"^[^,;:]{0,30}")  # … and after it, up to its clause's end
#: A fixed term named in the sentence ("befristet", "Befristung", "Zeitvertrag", "fixed-term") …
_FIXED_TERM_NAMED = re.compile(r"\bbefrist\w*|\bzeit(?:miet)?vertrag\w*|\bfixed[- ]term\b", re.I)
#: … and the day that is its agreed end: "bis zum 31.12.2027 befristet", "befristet bis zum 31.12.2027", "endet
#: regulär am 31.12.2027" — not the end of the notice given to it.
_FIXED_TERM_DAY_AFTER = re.compile(r"^\W*(?:\S+\s+){0,2}?(?:befrist|fixed[- ]term)", re.I)
_FIXED_TERM_DAY_BEFORE = re.compile(
    r"(?:befrist\w*|fixed[- ]term)\s+(?:\S+\s+){0,3}?(?:bis|until)\s+(?:zum\s+|einschließlich\s+)?$"
    r"|(?<![^\W\d_])(?:regulär|planmäßig|ursprünglich|eigentlich|ohnehin|regularly|originally)\w*\s+(?:\S+\s+){0,3}?$",
    re.I,
)
#: A key fact about the end a termination announces, by its label: "Termination date (Kündigung zum)", "End of
#: tenancy", "Last day of employment", "Ende des Arbeitsverhältnisses", "Beendigung zum", "Kündigungstermin" …
_END_FACT = re.compile(
    r"\bend\b|\bends\b|\bending\b|\bende\b|beendigung|termination|kündigung\s*(?:zum|per|mit)|kündigungstermin"
    r"|last\s+(?:working\s+)?day|letzte[rnsm]?\s+(?:arbeits)?tag|vertragsende|mietende|austritt",
    re.I,
)
#: … and not about another day or thing: a deadline (Frist, Widerspruch, Klage, Meldung), the letter's delivery, a
#: start, a handover, leave, a payment or the notice's reason ("Deadline for objection", "Delivery of the notice (Zugang
#: der Kündigung)", "Employment start date", "End of probation", "Reason for termination").
_OTHER_DAY_FACT = re.compile(
    r"frist(?!gerecht|gemä)|deadline|widersp|objection|einspruch|klage|lawsuit|court|action|meld|regist|zugang|zugegangen|zustell"
    r"|deliver|receiv|erhalt|übergabe|übergeben|handover|hand-over|ausgehändigt|beginn|begin|start|since|seit"
    r"|probe|probation|urlaub|vacation|leave|zeugnis|reference|zahl|pay|lohn|gehalt|salary|abfindung|severance"
    r"|kaution|deposit|räum|move|auszug|rückgabe|return|schreiben|letter|datum\s+des|date\s+of\s+(?:the|this)"
    r"|reason|grund",
    re.I,
)


#: A sentence's end (:data:`_SENTENCE_END`), but never the full stop of a number of one or two digits: an ordinal
#: ("Wohnung im 2. Obergeschoss", "am 31. Januar 2027") ends no sentence; a year ("zum 31.05.2027. Der …") does.
_SENTENCE_END_NOT_ORDINAL = re.compile(r"[!?;\n]|(?<!\b\d)(?<!\b\d\d)\.(?=\s+[A-ZÄÖÜ]|\s*$)")


@dataclass(frozen=True)
class AnnouncedEnd:
    """The end a termination announces (``day``: :func:`termination_end`), the sentence of the reading it is read
    from (``quote``: the change's, a contract quote or a key fact's) and the days that sentence may write it as
    (``written``: the end itself, and a change's effective date when the end is the day before it,
    :func:`change_end`)."""

    day: date
    quote: str
    written: frozenset[date]


def termination_end(extraction: DocumentExtraction, letter: str | None = None) -> AnnouncedEnd | None:
    """The end of the job or tenancy a termination announces, if stated, and the sentence it is read from.

    The change the reading records decides first: a termination's effective date is its end — an
    *Änderungskündigung* read as a change of terms (:func:`terms_change_notice`) announces the end of its notice
    period so: the day before the new terms apply, unless the letter writes its effective date as the end
    (:func:`change_end`). A termination given "zum nächstmöglichen Termin" states no end (:func:`to_next_end`), nor
    one its sentence writes only as expected or bounded ("voraussichtlich am …", "spätestens am …":
    :data:`_HEDGED`), whatever day the reading gives it — its end is the law's, and the deadlines count from the
    letter's arrival or the earliest end the law allows (the earlier dates). A reading that records no such change
    often still writes the end elsewhere — the model leaves ``change`` empty for most dismissals and landlord's
    notices and puts the end into the contract's end date or a key fact ("Termination date (Kündigung zum)"). For a
    letter filed as a dismissal or a landlord's notice (``letter``; default: the reading's kind,
    :func:`classify_letter`) that end counts too (:func:`stated_end`), but only as the termination's own sentence
    writes it: never one the model worked out ("mit der gesetzlichen Frist"), and never while the reading names a
    notice without notice period, whose end belongs to the notice given in the alternative (the deadlines then
    count from the letter's arrival, the earlier date)."""
    change = extraction.change
    if change is not None and (change.type == "termination_by_provider" or terms_change_notice(extraction)):
        day = change_end(change)
        if day is not None:
            effective = _parse_day(change.effective_date)
            written = frozenset(found for found in (day, effective) if found is not None)
            if change.type == "termination_by_provider" and (
                to_next_end(extraction) or _only_hedged(change.quote, written)
            ):
                return None
            return AnnouncedEnd(day, change.quote, written)
    if (letter or classify_letter(extraction)) not in ("dismissal", "landlord_notice"):
        return None
    return stated_end(extraction)


def announced_end(extraction: DocumentExtraction, letter: str | None = None) -> date | None:
    """The end of the job or tenancy a termination announces, if stated (:func:`termination_end`)."""
    found = termination_end(extraction, letter)
    return found.day if found is not None else None


def to_next_end(extraction: DocumentExtraction) -> bool:
    """Whether the reading gives the notice "to the next permissible date" (:data:`_NEXT_POSSIBLE`: "zum
    nächstmöglichen Termin", "zum nächstzulässigen Zeitpunkt", "to the next possible date") as its own, in the
    letter's words the reading quotes about the termination (its title, the change's quote, the contract's quotes,
    the key facts) — in a sentence that ends the job or the tenancy (:func:`_ends_job`), not given in the
    alternative ("zum 31.05.2027, hilfsweise zum nächstzulässigen Termin": :data:`_ALTERNATIVE_NOTICE` before it in
    its sentence, or a condition, :data:`_FALLBACK`: "sollte die Kündigung diesen Termin nicht wahren, gilt sie zum
    nächstzulässigen Termin"). Such a notice ends the job or tenancy at the law's date, so a day the letter adds to it
    ("voraussichtlich zum 30.09.2027", "das ist der …") or another end it names (a fixed term's) is no end it states."""
    texts = [extraction.title]
    if extraction.change is not None:
        texts.append(extraction.change.quote)
    if extraction.contract is not None:
        texts += extraction.contract.quotes
    for fact in extraction.key_facts:
        texts += [fact.value, fact.quote]
    for text in texts:
        for match in _NEXT_POSSIBLE.finditer(text):
            begin, stop = _sentence_bounds(text, match.start(), match.end(), _SENTENCE_END_NOT_ORDINAL)
            before = text[begin : match.start()]
            if _ends_job(text[begin:stop]) and not (
                _ALTERNATIVE_NOTICE.search(before) or _FALLBACK.search(before)
            ):
                return True
    return False


def stated_end(extraction: DocumentExtraction) -> AnnouncedEnd | None:
    """The end a termination's own sentence writes, as the reading gives it outside ``change``: the contract's end
    date with one of the contract's quotes, or the one date of a key fact about the end (:data:`_END_FACT`, not about
    another day: :data:`_OTHER_DAY_FACT`) with its quote — each only when that quote writes the day as the end
    (:func:`_ends_on`). The earliest of the days found counts (a later end would make the deadlines counted from it
    later). ``None`` when the reading names a notice without notice period anywhere (*fristlos*, "ohne Einhaltung
    einer Kündigungsfrist", "außerordentlich kündigen", §§ 543, 569, 626 BGB): a dismissal without notice period ends
    the job on arrival, and the end such a letter writes is the notice's given in the alternative; and when it gives
    the notice "zum nächstmöglichen Termin" (:func:`to_next_end`): its end is the law's, never a day the letter
    expects or a fixed term's end it names elsewhere."""
    text = _reading_text(extraction)
    if any(pattern.search(text) for pattern in (_EXTRAORDINARY, _EXTRAORDINARY_ONLY, _EXTRAORDINARY_STATUTE)):
        return None
    if to_next_end(extraction):
        return None
    candidates: list[tuple[date, str]] = []
    contract = extraction.contract
    end = _parse_day(contract.end_date) if contract is not None else None
    if contract is not None and end is not None:
        candidates += [(end, quote) for quote in contract.quotes]
    for fact in extraction.key_facts:
        days = {mention.as_date() for mention in parse_dates(fact.value)}
        if len(days) == 1 and _END_FACT.search(fact.label) and not _OTHER_DAY_FACT.search(fact.label):
            candidates += [(day, fact.quote) for day in days if day is not None]
    found = [(day, quote) for day, quote in candidates if _ends_on(quote, day)]
    if not found:
        return None
    day, quote = min(found, key=lambda candidate: candidate[0])
    return AnnouncedEnd(day, quote, frozenset({day}))


def _ends_job(sentence: str) -> bool:
    """Whether ``sentence`` ends the job or the tenancy: it gives notice (:data:`_NOTICE_WORDS`), or names the end
    (:data:`_ENDING`) of the job or the tenancy itself (:data:`_JOB_OR_TENANCY`)."""
    return bool(
        _NOTICE_WORDS.search(sentence) or (_ENDING.search(sentence) and _JOB_OR_TENANCY.search(sentence))
    )


def _hedged(quote: str, begin: int, stop: int, start: int, end: int) -> bool:
    """Whether the day at ``start``–``end`` of ``quote`` (in the sentence ``begin``–``stop``) is only expected,
    planned or bounded (:data:`_HEDGED`): a hedge a few words before it, or after it in its clause."""
    before = quote[max(begin, start - _HEDGE_BEFORE) : start]
    after = _HEDGE_AFTER.match(quote[end:stop])
    return bool(_HEDGED.search(before) or (after is not None and _HEDGED.search(after.group())))


def _only_hedged(quote: str, days: frozenset[date]) -> bool:
    """Whether ``quote`` writes one of ``days`` and only ever as an expected or bounded day (:func:`_hedged`)."""
    written = [(start, end) for start, end, mention in date_spans(quote) if mention.as_date() in days]
    return bool(written) and all(
        _hedged(quote, *_sentence_bounds(quote, start, end, _SENTENCE_END_NOT_ORDINAL), start, end)
        for start, end in written
    )


def _ends_on(quote: str, day: date) -> bool:
    """Whether ``quote`` writes ``day`` as the end of the job or the tenancy a termination ends: with end words
    before or after it (:data:`_END_WORDS`, :data:`_END_AFTER`: "zum", "mit Ablauf des", "endet … am", "läuft am …
    aus"), in a sentence that ends the job or the tenancy (:func:`_ends_job`) — and not a day that sentence names
    otherwise: not after a next permissible end (:data:`_NEXT_END_WORDS`: "zum nächstmöglichen Termin,
    voraussichtlich zum …" is a guess) or a notice given in the alternative (:data:`_ALTERNATIVE_NOTICE`: "hilfsweise
    ordentlich zum …" is not the notice's own end; "zum 31.05.2027, hilfsweise zum nächstzulässigen Termin" keeps
    its own), not only expected or bounded (:func:`_hedged`: "endet voraussichtlich am …", "spätestens am …"), not a
    fixed term's agreed end (:func:`_fixed_term_day`: "Ihr bis zum 31.12.2027 befristetes Arbeitsverhältnis
    kündigen wir …", "Ihr befristetes Arbeitsverhältnis endet regulär am …"), and not later than another day the
    sentence writes as an end (a fixed term ending later than the notice: "Ihr bis zum 31.12.2027 befristeter
    Vertrag wird zum 31.03.2027 gekündigt")."""
    spans = date_spans(quote)

    def as_end(start: int, end: int) -> bool:
        return bool(_END_WORDS.search(quote[:start]) or _END_AFTER.match(quote[end:]))

    for start, end, mention in spans:
        if mention.as_date() != day or not as_end(start, end):
            continue
        begin, stop = _sentence_bounds(quote, start, end, _SENTENCE_END_NOT_ORDINAL)
        sentence, before = quote[begin:stop], quote[begin:start]
        if (
            not _ends_job(sentence)
            or _NEXT_END_WORDS.search(before)
            or _ALTERNATIVE_NOTICE.search(before)
            or _hedged(quote, begin, stop, start, end)
            or _fixed_term_day(sentence, before, quote[end:stop])
        ):
            continue
        earlier = any(
            begin <= other_start < stop
            and (other := found.as_date()) is not None
            and other < day
            and as_end(other_start, other_end)
            for other_start, other_end, found in spans
        )
        if not earlier:
            return True
    return False


def _fixed_term_day(sentence: str, before: str, after: str) -> bool:
    """Whether a day of ``sentence`` (the words ``before`` and ``after`` it there) is a fixed term's agreed end, not
    a notice's: the sentence names the fixed term (:data:`_FIXED_TERM_NAMED`) and gives no notice ("Ihr befristetes
    Arbeitsverhältnis endet am 31.12.2027"), or the day is the fixed term's ("bis zum 31.12.2027 befristet",
    "befristet bis zum 31.12.2027", "endet regulär am …": :data:`_FIXED_TERM_DAY_AFTER`,
    :data:`_FIXED_TERM_DAY_BEFORE`) — an ordinary notice ends such a job earlier, after its notice period."""
    if _FIXED_TERM_NAMED.search(sentence) and not _NOTICE_WORDS.search(sentence):
        return True
    return bool(_FIXED_TERM_DAY_AFTER.match(after) or _FIXED_TERM_DAY_BEFORE.search(before))


#: A dismissal's own objection that is the court action: its words ("Klage", "Arbeitsgericht", "lawsuit") — a
#: letter's three weeks "nachdem Ihnen dieses Schreiben zugegangen ist" name neither, so its period decides too.
_COURT_ACTION_WORDS = re.compile(r"klage|arbeitsgericht|lawsuit|court\s+action|labou?r\s+court|\bsue\b", re.I)


def kind_statute(letter: str | None, spec: DateSpec) -> str | None:
    """The court rule a court order gives its dates when their wording cites no statute — and a dismissal its
    objection to the dismissal itself: the court action within three weeks (§ 4 KSchG), by its words
    (:data:`_COURT_ACTION_WORDS`) or its period of three weeks, whatever else it says — never an objection to the works
    council (§ 3 KSchG, within a week: "Einspruch beim Betriebsrat …; die Klagefrist bleibt unberührt"), another
    duty."""
    if spec.type == "none" or spec.nature not in _DECLARING:
        return None
    if letter == "court_payment_order":
        return "zpo_692"
    if letter == "enforcement_order" and spec.nature == "objection":
        return "zpo_339"
    if letter == "dismissal" and spec.nature == "objection":
        three_weeks = spec.type == "relative" and (spec.amount, spec.unit) in ((3, "weeks"), (21, "days"))
        words = f"{spec.legal_basis or ''} {spec.text}"
        if (three_weeks or _COURT_ACTION_WORDS.search(words)) and not _OTHER_DUTIES["kschg_4"].search(words):
            return "kschg_4"
    return None


def special_rule(spec: DateSpec, letter: str | None, *, authority: bool, court: bool = False) -> str | None:
    """The letter rule computed by :mod:`ordnung.rules.letters` for ``spec``, or ``None`` (policy 2).

    ``authority``: the sender is a public authority (its *Widerruf* is a revocation, not a consumer's
    withdrawal, and its own fixed dates are never re-dated). ``court``: the sender is a court, so the words of a
    renunciation route a declaration to § 1944 BGB (a bank's request for "Ihre Ausschlagungserklärung" by its own
    date sets no renunciation period). Dates with no date type are never routed, and a date is only routed to a rule
    its nature fits.
    """
    if spec.type == "none":
        return None
    haystack = f"{spec.legal_basis or ''} {spec.text}"
    if (
        spec.nature == "declaration"
        and not (authority and spec.type == "fixed")
        and _SGB3_38.search(haystack)
    ):
        return "sgb3_38"
    if spec.nature in ("declaration", "objection") and (
        _BGB_558B.search(haystack) or letter == "rent_increase"
    ):
        return "bgb_558b"
    if spec.nature == "payment" and letter == "rent_increase":
        return (
            "bgb_558b"  # the new rent is owed from the third month after the request arrived at the earliest
        )
    if spec.nature == "objection" and (_BGB_574B.search(haystack) or letter == "landlord_notice"):
        return "bgb_574b"
    if spec.nature == "declaration" and (
        _KSCHG_2.search(haystack) or (letter == "dismissal" and _RESERVATION.search(haystack))
    ):
        return "kschg_2"
    if spec.nature in ("objection", "declaration") and _TZBFG_17.search(haystack):
        return "tzbfg_17"
    if spec.nature == "declaration" and (
        _BGB_1944.search(spec.legal_basis or "") or (court and _RENOUNCING.search(haystack))
    ):
        return "bgb_1944"
    if (
        not authority
        and spec.nature == "declaration"
        and _WITHDRAWAL.search(haystack)
        and not _OTHER_WITHDRAWAL_LAW.search(haystack)
    ):
        return "bgb_355"
    return None


# --------------------------------------------------------------------------------------------------
# dates the law adds
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DerivedDeadline:
    """A deadline the law sets for a kind of letter, as a to-do the pipeline files (policy 3)."""

    rule_id: str
    title: str
    action: str
    consequence: str
    priority: Priority
    spec: DateSpec


def _relative(amount: int, unit: str, nature: DateNature, legal_basis: str, text: str) -> DateSpec:
    return DateSpec.model_validate(
        {
            "type": "relative",
            "anchor": "receipt",
            "amount": amount,
            "unit": unit,
            "nature": nature,
            "legal_basis": legal_basis,
            "text": text,
        }
    )


_COURT_ORDER = DerivedDeadline(
    rule_id="zpo_692",
    title="Pay or object to the court payment order (Mahnbescheid)",
    action=(
        "If you don't owe the money, or not all of it, object (Widerspruch) on the form that came with "
        "the order, or online. If you owe it, pay the claimant."
    ),
    consequence=(
        "After two weeks the claimant can ask for an enforcement order (Vollstreckungsbescheid), and the "
        "money can then be collected by a bailiff."
    ),
    priority="critical",
    spec=_relative(
        2,
        "weeks",
        "objection",
        "§ 692 Abs. 1 Nr. 3 ZPO",
        "binnen zwei Wochen seit der Zustellung des Mahnbescheids",
    ),
)
_ENFORCEMENT = DerivedDeadline(
    rule_id="zpo_339",
    title="Object to the enforcement order (Einspruch)",
    action="Send your objection (Einspruch) in writing to the court that issued it — get advice first.",
    consequence="After two weeks the order can no longer be challenged and can be enforced for good.",
    priority="critical",
    spec=_relative(
        2, "weeks", "objection", "§ 700 Abs. 1, § 339 Abs. 1 ZPO", "Einspruchsfrist zwei Wochen ab Zustellung"
    ),
)
_LABOUR_COURT_ORDER = DerivedDeadline(
    rule_id="arbgg_46a",
    title="Pay or object to the labour court's payment order (Mahnbescheid)",
    action=(
        "If you don't owe the money, or not all of it, object (Widerspruch) at the labour court that issued "
        "the order, on the form that came with it. If you owe it, pay the claimant."
    ),
    consequence=(
        "At a labour court you have one week, not two. After it the claimant can ask for an enforcement order "
        "(Vollstreckungsbescheid), and the money can then be collected by a bailiff."
    ),
    priority="critical",
    spec=_relative(
        1,
        "weeks",
        "objection",
        "§ 46a Abs. 3 ArbGG, § 692 Abs. 1 Nr. 3 ZPO",
        "binnen einer Woche seit der Zustellung des Mahnbescheids",
    ),
)
_LABOUR_ENFORCEMENT = DerivedDeadline(
    rule_id="arbgg_59",
    title="Object to the labour court's enforcement order (Einspruch)",
    action=(
        "Send your objection (Einspruch) in writing to the labour court that issued it, or make it for the record "
        "at its office — get advice first."
    ),
    consequence="After one week the order can no longer be challenged and can be enforced for good.",
    priority="critical",
    spec=_relative(
        1,
        "weeks",
        "objection",
        "§ 59 S. 1 ArbGG, § 700 Abs. 1 ZPO",
        "Einspruchsfrist eine Woche ab Zustellung",
    ),
)
_COURT_ACTION = DerivedDeadline(
    rule_id="kschg_4",
    title="Get advice now: court action against the dismissal (Kündigungsschutzklage)",
    action=(
        "If you think the dismissal is wrong, talk to your union, an employment lawyer or the labour "
        "court's Rechtsantragstelle today. Only a court action filed in time keeps your rights."
    ),
    consequence="If no court action reaches the labour court in time, the dismissal counts as valid (§ 7 KSchG).",
    priority="critical",
    spec=_relative(
        3, "weeks", "objection", "§ 4 S. 1 KSchG", "innerhalb von drei Wochen nach Zugang der Kündigung"
    ),
)
#: An Änderungskündigung (§ 2 KSchG): the court action is against the change (§ 4 S. 2 KSchG) — the same three
#: weeks from its arrival, under the same rule.
_CHANGE_ACTION = DerivedDeadline(
    rule_id="kschg_4",
    title="Get advice now: court action against the change of terms (Änderungsschutzklage)",
    action=(
        "This dismissal offers to keep you on under new terms (Änderungskündigung). If you think the change isn't "
        "justified, talk to your union, an employment lawyer or the labour court's Rechtsantragstelle today. "
        "Whether you accept the new terms under reservation or reject them, only a court action filed in time "
        "keeps your rights."
    ),
    consequence=(
        "If no court action reaches the labour court in time, the dismissal counts as valid and a reservation you "
        "declared lapses (§ 7 KSchG): you work on under the new terms — or, if you rejected them, the job ends."
    ),
    priority="critical",
    spec=_relative(
        3, "weeks", "objection", "§ 4 S. 2 KSchG", "innerhalb von drei Wochen nach Zugang der Kündigung"
    ),
)
#: … and the reservation that keeps the job while a court checks the change (§ 2 S. 2 KSchG).
_RESERVATION_DECLARED = DerivedDeadline(
    rule_id="kschg_2",
    title="Decide on the new terms: accept them under reservation (Vorbehalt)?",
    action=(
        "You can accept the new terms under the reservation that the change is socially justified (§ 2 KSchG): "
        "you keep your job, on the new terms, while the labour court checks the change — and get the old terms "
        "back if you win. Tell your employer in writing and keep proof of when it arrived; get advice first. "
        "If you accept the new terms, also under reservation, the job doesn't end."
    ),
    consequence=(
        "After this day a reservation no longer counts: if you then don't accept the new terms, a court action can "
        "only save the job on the old terms, and losing it ends the job."
    ),
    priority="critical",
    spec=_relative(
        3,
        "weeks",
        "declaration",
        "§ 2 S. 2 KSchG",
        "Vorbehalt innerhalb der Kündigungsfrist, spätestens innerhalb von drei Wochen nach Zugang der Kündigung",
    ),
)
#: The end of a fixed-term job (§ 17 TzBfG): three weeks after its agreed end to claim the fixed term is invalid
#: (:func:`derived_deadlines` dates it from the end).
_FIXED_TERM_CLAIM = DerivedDeadline(
    rule_id="tzbfg_17",
    title="Get advice now: court action if the fixed term isn't valid (Entfristungsklage)",
    action=(
        "If you think the fixed term isn't valid — it wasn't agreed in writing before you started, it has no "
        "reason and runs longer than two years, or there was a chain of fixed terms — talk to your union, an "
        "employment lawyer or the labour court's Rechtsantragstelle. The court action can be filed before the end "
        "too, and must reach the labour court within three weeks after the agreed end."
    ),
    consequence=(
        "If no court action reaches the labour court in time, the fixed term counts as valid and the job ends "
        "(§ 17 S. 2 TzBfG, § 7 KSchG)."
    ),
    priority="high",
    spec=DateSpec.model_validate(
        {
            "type": "relative",
            "anchor": "explicit_date",
            "amount": 3,
            "unit": "weeks",
            "nature": "objection",
            "legal_basis": "§ 17 S. 1 TzBfG",
            "text": "innerhalb von drei Wochen nach dem vereinbarten Ende des befristeten Arbeitsvertrages",
        }
    ),
)
#: An heir's renunciation (§ 1944 BGB): six weeks from learning of the inheritance and why they are called — for a
#: will not before the probate court announced it, in practice from its letter's arrival.
_RENUNCIATION = DerivedDeadline(
    rule_id="bgb_1944",
    title="Decide whether to accept or renounce the inheritance (Ausschlagung)",
    action=(
        "Find out whether the estate has debts (the deceased's papers and bank, the probate court) — get advice, "
        "for example from a notary or a lawyer. To renounce, declare it at the probate court (Nachlassgericht) for "
        "the record or in a declaration a notary certifies (§ 1945 BGB); a simple letter or e-mail doesn't count, "
        "and it must reach the court in time. Doing nothing means accepting."
    ),
    consequence=(
        "After this day you have accepted the inheritance — its debts too (§ 1943 BGB) — and can no longer "
        "renounce it."
    ),
    priority="critical",
    spec=_relative(
        6,
        "weeks",
        "declaration",
        "§ 1944 Abs. 1, 2 BGB",
        "binnen sechs Wochen ab Kenntnis vom Anfall der Erbschaft und dem Grund der Berufung",
    ),
)
_REGISTER = DerivedDeadline(
    rule_id="sgb3_38",
    title="Register as job-seeking (arbeitsuchend) at the Agentur für Arbeit",
    action=(
        "Register online, by phone or in person. Your details and the end date of the job are enough for now. "
        "Not needed if this ends an apprenticeship in a company (§ 38 Abs. 1 S. 4 SGB III). Working students "
        "(Werkstudenten) and mini-jobbers are usually not insured against unemployment (§ 27 SGB III): they have "
        "no benefit to lose, but registering still helps."
    ),
    consequence="If you claim unemployment benefit, registering late can cost you one week of it (Sperrzeit).",
    priority="high",
    spec=_relative(3, "days", "declaration", "§ 38 Abs. 1 SGB III", "arbeitsuchend melden"),
)
_CONSENT_DECISION = DerivedDeadline(
    rule_id="bgb_558b",
    title="Decide whether to agree to the rent increase",
    action=(
        "Check the increase (rent index, the rent cap, 15 months since the last one) before you agree — "
        "a tenants' association can help. You don't have to answer earlier."
    ),
    consequence="If you haven't agreed by then, the landlord can take you to court for your consent.",
    priority="high",
    spec=_relative(2, "months", "declaration", "§ 558b Abs. 2 BGB", "Zustimmung zur Mieterhöhung"),
)
_NOTICE_OBJECTION = DerivedDeadline(
    rule_id="bgb_574b",
    title="Decide whether to object to the notice (Widerspruch)",
    action=(
        "Have the notice checked by a tenants' association (form, reason, period). If moving out would be a "
        "hardship for you or your household (illness, old age, no other flat), you can also object and ask to "
        "stay (§ 574 BGB). That objection is only for a home: not for a garage, parking space or business "
        "premises let on their own (§ 578 BGB), a short let or a furnished room in your landlord's own flat "
        "(§ 549 Abs. 2 BGB)."
    ),
    consequence=(
        "After this day the landlord may refuse to continue the tenancy — unless they didn't tell you in time "
        "about this right, its form and its deadline (then you can still object at the first court hearing)."
    ),
    priority="high",
    spec=_relative(
        -2, "months", "objection", "§ 574b Abs. 2 BGB", "spätestens zwei Monate vor der Beendigung"
    ),
)


#: A notice whose own end is too early for an objection (a notice too short for its period), or that has no
#: end read (given in the alternative, "zum nächstmöglichen Termin"): it usually ends the tenancy at the next
#: permissible date (§ 573c Abs. 1 BGB), so the objection counts back from the earliest one
#: (:mod:`ordnung.rules.letters`), with less confidence.
_NEXT_END_OBJECTION = replace(
    _NOTICE_OBJECTION,
    action=(
        "The notice's own end is too early for its notice period, or it gives none: it usually ends your tenancy "
        "at the next date the law allows, so the objection deadline counts back two months from the earliest "
        f"possible end. {_NOTICE_OBJECTION.action}"
    ),
    spec=_relative(
        -2,
        "months",
        "objection",
        "§ 574b Abs. 2, § 573c Abs. 1 BGB",
        "spätestens zwei Monate vor dem nächstmöglichen Kündigungstermin",
    ),
)

_STATEMENT_OBJECTION = DerivedDeadline(
    rule_id="bgb_556_3",
    title="Check the operating-cost statement (objections)",
    action=(
        "Compare it with last year's statement and your lease, and ask to see the receipts if something looks "
        "wrong — Ordnung can draft that letter, and a tenants' association can help. Send any objection in "
        "writing and keep proof of when it arrived. The twelve months run from the day the statement itself "
        "reached you."
    ),
    consequence=(
        "After this day you can no longer object to this statement, unless the delay wasn't your fault "
        "(§ 556 Abs. 3 S. 6 BGB)."
    ),
    priority="normal",
    spec=_relative(12, "months", "objection", "§ 556 Abs. 3 S. 5 BGB", "Einwendungen gegen die Abrechnung"),
)

#: The letter rules (:mod:`ordnung.rules.letters`): a date routed to one was computed under it.
LETTER_RULES = ("sgb3_38", "bgb_558b", "bgb_574b", "bgb_355", "kschg_2", "tzbfg_17", "bgb_1944")


def computed_under(spec: DateSpec, rule_ids: Sequence[str], rule_id: str) -> bool:
    """Whether a letter's own date (its DateSpec, its receipt's ``rule_ids``) was computed under
    ``rule_id``, so the deadline the law adds for that rule would repeat it (policy 3): routed to a
    letter rule, or a period counted under a court rule — and it asks what the law's to-do asks, an
    objection or a declaration. A fixed date that only cites a court rule keeps the letter's day, which
    may not be the law's, so the law's to-do is filed next to it; and a court order's payment date
    ("pay within two weeks") is only half of "pay *or object*", so that to-do is filed next to it too. The
    objection to an operating-cost statement is no rule of the engine's: a period that names it (§ 556 Abs. 3
    BGB, "Einwendungen gegen die Betriebskostenabrechnung") was counted under it."""
    named = rule_id == _STATEMENT_OBJECTION.rule_id and bool(
        _BGB_556_3.search(f"{spec.legal_basis or ''} {spec.text}")
    )
    return (
        (rule_id in rule_ids or named)
        and spec.nature in ("objection", "declaration")
        and (rule_id in LETTER_RULES or spec.type == "relative")
    )


#: What each deadline the law adds asks the person to do, as a reading's own to-do names it (its title, its date
#: wording or its legal basis — never its quote, whose sentence may name another duty beside its own: "Einspruch beim
#: Betriebsrat …; die Frist für die Klage bleibt unberührt"), whatever statute it cites — and the natures such a to-do
#: has: registering as job-seeking is a declaration, a court action, an objection or a hardship objection an
#: objection. The fixed-term action is the court action ("Entfristungsklage", "Klage", "Arbeitsgericht"), never a
#: reply the employer asks for about the fixed term.
_DUTIES: dict[str, tuple[re.Pattern[str], tuple[DateNature, ...]]] = {
    "sgb3_38": (
        re.compile(
            r"arbeits?such|arbeits?suche\b|job[- ]?seek|jobseeker|looking\s+for\s+work|\b38\b[^§]{0,20}\bSGB",
            re.I,
        ),
        ("declaration",),
    ),
    "kschg_4": (
        re.compile(
            r"klage|lawsuit|court\s+action|\bsue\b|arbeitsgericht|labou?r\s+court|\b4\b[^§]{0,20}\bKSchG",
            re.I,
        ),
        ("objection",),
    ),
    "kschg_2": (
        re.compile(r"vorbehalt|reservation|\b2\b[^§]{0,20}\bKSchG", re.I),
        ("declaration",),
    ),
    "tzbfg_17": (
        re.compile(
            r"entfristung|befristungs\w*klage|klage|lawsuit|court\s+action|arbeitsgericht|labou?r\s+court"
            r"|\b17\b[^§]{0,20}\bTzBfG",
            re.I,
        ),
        ("objection",),
    ),
    "bgb_574b": (
        re.compile(r"widersp|object|härte|hardship|fortsetzung|continu|\b574b?\b[^§]{0,20}\bBGB", re.I),
        ("objection",),
    ),
    "bgb_556_3": (
        re.compile(r"einw[äa]nd|einwend|beanstand|object|widersp|complain|\b556\b[^§]{0,20}\bBGB", re.I),
        ("objection", "declaration"),
    ),
    "bgb_558b": (
        re.compile(r"zustimm|consent|agree|\b558b?\b[^§]{0,20}\bBGB", re.I),
        ("declaration", "objection"),
    ),
    "bgb_1944": (
        re.compile(r"ausschlag|ausschlagung|renounc|disclaim|\b1944\b[^§]{0,20}\bBGB", re.I),
        ("declaration",),
    ),
    "zpo_692": (re.compile(r"widersp|object|\b69[24]\b[^§]{0,20}\bZPO", re.I), ("objection",)),
    "arbgg_46a": (re.compile(r"widersp|object|\b46a\b[^§]{0,20}\bArbGG", re.I), ("objection",)),
    "zpo_339": (re.compile(r"einspruch|object|\b(?:339|700)\b[^§]{0,20}\bZPO", re.I), ("objection",)),
    "arbgg_59": (re.compile(r"einspruch|object|\b59\b[^§]{0,20}\bArbGG", re.I), ("objection",)),
}
#: … and the duties a to-do's words name that are another, though they mention the law's: the objection to the works
#: council (§ 3 KSchG, within a week) is no court action; registering as unemployed (*arbeitslos melden*, § 141 SGB
#: III, on the first day without work) is not registering as job-seeking.
_OTHER_DUTIES: dict[str, re.Pattern[str]] = {
    "kschg_4": re.compile(r"betriebsrat|works\s+council|\b3\b[^§]{0,20}\bKSchG", re.I),
    "sgb3_38": re.compile(
        r"^(?!.*(?:arbeits?such|job[- ]?seek|jobseeker|\b38\b[^§]{0,20}\bSGB)).*(?:arbeitslos|unemploy|\b141\b[^§]{0,20}\bSGB)",
        re.I | re.S,
    ),
}
#: The deadlines the law adds whose period a letter can't shorten (the consent to a rent increase, the
#: Änderungskündigung's reservation, the fixed-term action, the renunciation): a to-do of the letter's own that only
#: names the duty never stands in for the law's date when its own is earlier — only one counted under the rule does.
UNSHORTENED = ("bgb_558b", "kschg_2", "tzbfg_17", "bgb_1944")

DutyMatch = Literal["rule", "words"]


def duty_match(spec: DateSpec, rule_ids: Sequence[str], wording: str, rule_id: str) -> DutyMatch | None:
    """How a letter's own to-do (its DateSpec, its receipt's ``rule_ids`` and its ``wording``: its title) asks for what
    the deadline the law adds under ``rule_id`` asks — so filing that deadline too would give the person the same duty
    twice (policy 3): ``"rule"`` when it was counted under the rule (:func:`computed_under`; an objection or
    declaration period of twelve months from an operating-cost statement is its objection period, § 556 Abs. 3 S. 5
    BGB); ``"words"`` when it has a nature that duty has and its receipt cites the rule (a dated or an undated
    to-do) or its own title, date wording or legal basis name the duty (:data:`_DUTIES`: "arbeitsuchend melden",
    "Klage beim Arbeitsgericht", "Widerspruch", "Einwände gegen die Abrechnung" …), whatever statute they cite;
    ``None`` otherwise. Never another duty that mentions it: one its words name as another (:data:`_OTHER_DUTIES`: the
    works council's objection, registering as unemployed), a severance payment "if you don't sue" or a court
    order's payment date is no objection, and a settlement to sign that waives the court action is a declaration,
    not the court action."""
    pattern, natures = _DUTIES.get(rule_id, (None, ("objection", "declaration")))
    own = f"{wording}\n{spec.legal_basis or ''}\n{spec.text}"
    other = _OTHER_DUTIES.get(rule_id)
    if other is not None and other.search(own):
        return None
    if computed_under(spec, rule_ids, rule_id):
        return "rule"
    if spec.nature not in natures:
        return None
    if (
        rule_id == _STATEMENT_OBJECTION.rule_id
        and spec.type == "relative"
        and (spec.amount, spec.unit) in ((12, "months"), (1, "years"))
    ):
        return "rule"
    if rule_id in rule_ids or (pattern is not None and pattern.search(own)):
        return "words"
    return None


def does_duty(spec: DateSpec, rule_ids: Sequence[str], wording: str, rule_id: str) -> bool:
    """Whether a letter's own to-do asks for what the deadline the law adds under ``rule_id`` asks
    (:func:`duty_match`)."""
    return duty_match(spec, rule_ids, wording, rule_id) is not None


def objection_dated(spec: DateSpec) -> bool:
    """Whether a letter's own objection date can be computed without the end of the tenancy
    (``dated`` of :func:`derived_deadlines`): a date written in it, or a period counted back from a date it
    names. The statutory hint every notice carries — "Widerspruch spätestens zwei Monate vor der Beendigung
    des Mietverhältnisses", read as a period from an end it doesn't give — names none, so a notice "zum
    nächstmöglichen Termin" keeps the law's objection to-do."""
    if spec.nature != "objection":
        return False
    if spec.type == "fixed":
        return _parse_day(spec.date) is not None
    return spec.type == "relative" and _parse_day(spec.anchor_date) is not None


ShortNotice = Literal["passed", "short"]


def short_notice(
    end: date | None, *, letter_date: date | None, arrived: date | None = None, region: str | None = None
) -> ShortNotice | None:
    """Whether a landlord's notice ending on ``end`` is too short for its notice period: ``"passed"`` when the
    objection's day (two months before the end) had passed before the letter was written (``letter_date``);
    ``"short"`` when the end is earlier than the earliest end a notice with a notice period that arrived on
    ``arrived`` (else the letter's date) can have (§ 573c Abs. 1 BGB, :func:`~ordnung.rules.tenancy.next_permissible_end`;
    ``region``: the tenant's Land) — then the stated end's objection date may have passed while the one of the
    end the notice usually has instead is still open; else ``None``."""
    if end is None:
        return None
    if letter_date is not None and notice_objection_deadline(end) < letter_date:
        return "passed"
    arrival = arrived or letter_date
    if arrival is not None and end < next_permissible_end(arrival, region):
        return "short"
    return None


def derived_deadlines(
    letter: str | None,
    *,
    end: date | None,
    letter_date: date | None = None,
    arrived: date | None = None,
    region: str | None = None,
    extraordinary: bool = False,
    labour_court: bool = False,
    alternative: bool = False,
    dated: bool = False,
    statement_date: date | None = None,
    change_of_terms: bool = False,
    fixed_term: date | None = None,
    probate: bool = False,
) -> list[DerivedDeadline]:
    """The deadlines the law adds to a kind of letter; ``end`` is the end its termination announces.
    A court order from a labour court (``labour_court``) gives one week (§ 46a Abs. 3, § 59 ArbGG).

    The objection to a landlord's notice counts back from the end of the tenancy — not for a notice
    certainly without notice period that gives none in the alternative (``extraordinary``,
    :func:`objection_excluded`): the hardship objection doesn't apply to it (§ 574 Abs. 1 S. 2 BGB), and its
    card points to advice instead. When the end is too early for the notice's period (:func:`short_notice`:
    less than two months after the letter's date ``letter_date``, or before the earliest end a notice that
    arrived on ``arrived`` can have in the tenant's Land ``region``) or none was read (a notice "zum
    nächstmöglichen Termin", one given in the ``alternative``, or an end the reading missed), the objection
    counts back from the earliest end a notice with a notice period can have (§ 573c Abs. 1 BGB) — such a
    notice usually ends the tenancy at the next permissible date, and a later real end only makes the
    objection's deadline later (the earliest plausible date) — unless an ordinary
    notice without an end gives an objection date of its own that can be computed (``dated``,
    :func:`objection_dated`): that date counts from the end the landlord knows.

    An operating-cost statement (``letter`` ``operating_costs``) gives twelve months to object from its
    arrival (§ 556 Abs. 3 S. 5 BGB) — from ``statement_date`` when a later letter about it dates it (the
    statement's own date, the earliest it can have arrived).

    A dismissal that offers to go on under changed terms (``change_of_terms``, :func:`change_of_terms`) is an
    *Änderungskündigung*: the court action is against the change (§ 4 S. 2 KSchG), and the employee may accept the
    new terms under reservation, at the latest within three weeks of its arrival (§ 2 S. 2 KSchG). Whatever the
    kind, a fixed-term job's end (``fixed_term``, :func:`fixed_term_end`) brings three weeks after it to claim the
    fixed term is invalid (§ 17 S. 1 TzBfG), and a probate court's letter to an heir (``probate``,
    :func:`probate_heir`) six weeks from its arrival to renounce the inheritance (§ 1944 BGB).
    """
    found = _kind_deadlines(
        letter,
        end=end,
        letter_date=letter_date,
        arrived=arrived,
        region=region,
        extraordinary=extraordinary,
        labour_court=labour_court,
        alternative=alternative,
        dated=dated,
        statement_date=statement_date,
        change_of_terms=change_of_terms,
    )
    if fixed_term is not None:
        update = {"anchor_date": fixed_term.isoformat()}
        action = f"Your fixed-term contract ends on {fmt_date(fixed_term)}. {_FIXED_TERM_CLAIM.action}"
        spec = _FIXED_TERM_CLAIM.spec.model_copy(update=update)
        found.append(replace(_FIXED_TERM_CLAIM, spec=spec, action=action))
    if probate:
        found.append(_RENUNCIATION)
    return found


def _kind_deadlines(
    letter: str | None,
    *,
    end: date | None,
    letter_date: date | None,
    arrived: date | None,
    region: str | None,
    extraordinary: bool,
    labour_court: bool,
    alternative: bool,
    dated: bool,
    statement_date: date | None,
    change_of_terms: bool,
) -> list[DerivedDeadline]:
    """The deadlines the law adds to a kind of letter (:func:`derived_deadlines`)."""
    if letter == "court_payment_order":
        return [_LABOUR_COURT_ORDER if labour_court else _COURT_ORDER]
    if letter == "enforcement_order":
        return [_LABOUR_ENFORCEMENT if labour_court else _ENFORCEMENT]
    if letter == "dismissal":
        return (
            [_CHANGE_ACTION, _RESERVATION_DECLARED, _REGISTER]
            if change_of_terms
            else [_COURT_ACTION, _REGISTER]
        )
    if letter == "rent_increase":
        return [_CONSENT_DECISION]
    if letter == "operating_costs":
        if statement_date is None:
            return [_STATEMENT_OBJECTION]
        update = {"anchor": "explicit_date", "anchor_date": statement_date.isoformat()}
        return [replace(_STATEMENT_OBJECTION, spec=_STATEMENT_OBJECTION.spec.model_copy(update=update))]
    if letter == "landlord_notice" and not extraordinary:
        if end is None and dated and not alternative:
            return []
        if end is None or short_notice(end, letter_date=letter_date, arrived=arrived, region=region):
            return [_NEXT_END_OBJECTION]
        spec = _NOTICE_OBJECTION.spec.model_copy(
            update={"anchor": "explicit_date", "anchor_date": end.isoformat()}
        )
        action = f"Your tenancy ends on {fmt_date(end)}. {_NOTICE_OBJECTION.action}"
        return [replace(_NOTICE_OBJECTION, spec=spec, action=action)]
    return []
