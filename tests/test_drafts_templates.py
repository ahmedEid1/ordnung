"""Template letters (withdrawal, more time, instalments, defect, data access, receipts, deposit, new
address) and the objections the law gives court orders and a landlord's notice.

The legally operative sentences are fixed (German letter, English reference); the checks, sending
advice, notes and follow-up are pinned per kind, and so are the refusals (missing or invalid facts).
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from fixtures_llm import iban
from helpers_tables import check_rows_async
from ordnung import clock
from ordnung.app_context import AppContext, build_context
from ordnung.drafts import templates
from ordnung.drafts.checks import unknown_citations
from ordnung.drafts.compose import (
    ACKNOWLEDGES_CLAIM,
    DraftError,
    Sources,
    _masked,
    _unmasked,
    compose,
    letter_private_values,
    mark_sent,
    retranslate,
)
from ordnung.drafts.template_letters import (
    IBAN_PLACEHOLDER,
    TEMPLATES,
    TemplateError,
    TemplateInput,
    format_money,
    missing_facts,
    template_letter,
)
from ordnung.llm.base import LLMError, LLMRequest, LLMResponse
from ordnung.llm.fake import FakeBackend
from ordnung.models import (
    DateSpec,
    DocumentExtraction,
    Draft,
    ExtractedChange,
    Identifier,
    LetterDetails,
    PeriodUnit,
    Profile,
    Remedy,
)
from ordnung.rules.advice import HARDSHIP_EXCLUDED
from test_api_support import api_for

TODAY = date(2026, 9, 28)
MY_IBAN = iban("DE", "500105175407324931")


class NoModel(FakeBackend):
    """Claude is signed out: every letter is the fixed text with the code-built translation."""

    async def complete(self, req: LLMRequest) -> LLMResponse:
        self.calls.append(req)
        raise LLMError("Claude is not signed in")


@pytest.fixture
def ctx(data_dir: Path) -> Iterator[AppContext]:
    clock.set_today(TODAY)
    context = build_context(data_dir, backend_obj=NoModel({}))
    yield context
    context.close()
    clock.set_today(None)


def _doc(ctx: AppContext, label: str, text: str = "", **fields: Any) -> str:
    doc = ctx.store.add_document(
        sha256=hashlib.sha256(label.encode()).hexdigest(),
        filename=f"{label}.pdf",
        mime="application/pdf",
        file_path=f"files/{label}.pdf",
    )
    ctx.store.update_document(doc.id, status="processed", **fields)
    if text:
        page = {
            "page": 1,
            "width": 1000,
            "height": 1414,
            "image_path": "x.jpg",
            "text": text,
            "text_source": "text",
        }
        ctx.store.set_pages(doc.id, [page])
    return doc.id


@pytest.fixture
def ids(ctx: AppContext) -> dict[str, str]:
    store = ctx.store
    store.save_profile(
        Profile(
            name="Sam Rivera",
            address="Beispielweg 5\n12345 Musterstadt",
            email="sam@example.org",
            language="en",
        )
    )
    shop = store.add_party(
        name="Technik Versand GmbH", kind="retailer", address="Lagerstraße 9, 20095 Hamburg"
    ).id
    landlord = store.add_party(
        name="Wohnbau Muster GmbH", kind="landlord", address="Hofweg 3, 12345 Musterstadt"
    ).id
    fa = store.add_party(
        name="Finanzamt Musterstadt", kind="tax_office", address="Steuerplatz 2, 12345 Musterstadt"
    ).id
    schufa = store.add_party(
        name="SCHUFA Holding AG", kind="company", address="Postfach 10 34 41, 50474 Köln"
    ).id
    court = store.add_party(
        name="Amtsgericht Hagen", kind="authority", address="Heinitzstraße 42, 58097 Hagen"
    ).id
    statement = _doc(
        ctx,
        "statement",
        text="Betriebskostenabrechnung. Abrechnungszeitraum: 01.01.2025 - 31.12.2025. Nachzahlung 120,00 EUR.",
        kind="utility_bill",
        title="Operating-cost statement 2025",
        doc_date="2026-09-10",
        party_id=landlord,
    )
    tax = _doc(
        ctx,
        "tax",
        kind="tax_assessment",
        title="Income tax 2025",
        doc_date="2026-09-15",
        party_id=fa,
        references=[Identifier(label="Steuernummer", value="123/456/78901")],
    )
    store.add_item(
        kind="payment", title="Pay", due_date="2026-10-15", amount=1234.56, doc_id=tax, party_id=fa
    )
    store.add_item(
        kind="deadline",
        title="Reply",
        due_date="2026-10-12",
        doc_id=tax,
        party_id=fa,
        date_spec=DateSpec(type="relative", nature="declaration"),
    )
    order = _doc(
        ctx,
        "order",
        kind="court_payment_order",
        title="Mahnbescheid",
        doc_date="2026-09-21",
        party_id=court,
        references=[Identifier(label="Geschäftsnummer", value="26-1234567-0-8")],
        remedy=Remedy(type="none"),
    )
    enforcement = _doc(
        ctx,
        "vb",
        kind="enforcement_order",
        title="Vollstreckungsbescheid",
        doc_date="2026-09-21",
        party_id=court,
    )
    notice = _doc(
        ctx, "notice", kind="landlord_notice", title="Kündigung", doc_date="2026-09-20", party_id=landlord
    )
    return {
        "shop": shop,
        "landlord": landlord,
        "fa": fa,
        "schufa": schufa,
        "statement": statement,
        "tax": tax,
        "order": order,
        "enforcement": enforcement,
        "notice": notice,
    }


def _check(draft: Draft, check_id: str) -> bool:
    return next(check.ok for check in draft.checks if check.id == check_id)


# ------------------------------------------------------------------------------------ templates


def _inp(**details: Any) -> TemplateInput:
    extra = {k: details.pop(k) for k in list(details) if k in TemplateInput.__dataclass_fields__}
    return TemplateInput(details=LetterDetails(**details), **extra)


def test_every_draft_template_kind_is_registered() -> None:
    from ordnung.models import TemplateDraftKind

    assert set(TemplateDraftKind.__args__) == set(TEMPLATES)  # type: ignore[attr-defined]


def test_withdrawal_letter() -> None:
    de = template_letter(
        "withdrawal",
        "de",
        _inp(
            subject_matter="Kaffeemaschine",
            ordered_on="2026-09-10",
            received_on="2026-09-14",
            reference="Bestellnummer 991",
        ),
    )
    assert de.paragraphs[0] == (
        "hiermit widerrufe ich den von mir abgeschlossenen Vertrag über „Kaffeemaschine“ (bestellt am "
        "10.09.2026, erhalten am 14.09.2026)."
    )
    assert de.subject == "Widerruf des Vertrags über „Kaffeemaschine“ – Bestellnummer 991"
    en = template_letter("withdrawal", "en", _inp(topic="Zeitschriften-Abo"))
    assert en.paragraphs[0] == "I hereby withdraw from the contract I concluded for “Zeitschriften-Abo”."
    assert "refund all payments" in en.paragraphs[1]


def test_extension_letter() -> None:
    de = template_letter(
        "extension_request",
        "de",
        _inp(until="2026-10-31", deadline=date(2026, 10, 12), doc_date=date(2026, 9, 15)),
    )
    assert de.paragraphs[0] == (
        "zu Ihrem Schreiben vom 15.09.2026 bitte ich Sie, die mir bis zum 12.10.2026 gesetzte Frist bis zum "
        "31.10.2026 zu verlängern."
    )
    en = template_letter("extension_request", "en", _inp(until="2026-10-31"))
    assert en.paragraphs[0] == "I kindly ask you to extend the deadline you set me until 31 October 2026."
    assert en.subject == "Request for an extension of the deadline"
    asked = TemplateInput(details=LetterDetails(until="2026-10-01", deadline="2026-10-12"))
    with pytest.raises(TemplateError, match="later than the current deadline"):
        template_letter("extension_request", "de", asked)


def test_payment_plan_letters() -> None:
    general = template_letter(
        "payment_plan",
        "de",
        _inp(instalment=50, first_instalment="2026-11-01", amount=480, doc_date=date(2026, 9, 1)),
    )
    assert general.paragraphs[0] == (
        "zu Ihrer Forderung aus Ihrem Schreiben vom 01.09.2026 in Höhe von 480,00 € biete ich Ihnen an, den "
        "Betrag in monatlichen Raten von 50,00 € zu zahlen, beginnend am 01.11.2026."
    )
    tax = template_letter(
        "payment_plan",
        "de",
        _inp(instalment=200, first_instalment="2026-11-01", amount=1234.56, tax_office=True),
    )
    assert (
        tax.paragraphs[0]
        == "hiermit beantrage ich die Stundung der festgesetzten Steuer in Höhe von 1.234,56 € nach § 222 AO."
    )
    assert (
        tax.paragraphs[2] == "Die sofortige Zahlung des vollen Betrags wäre für mich eine erhebliche Härte."
    )
    en_tax = template_letter(
        "payment_plan",
        "en",
        _inp(instalment=200, first_instalment="2026-11-01", tax_office=True, doc_date=date(2026, 9, 15)),
    )
    assert (
        "deferral (Stundung) of the tax assessed by the notice of 15 September 2026 under § 222 AO"
        in en_tax.paragraphs[0]
    )
    en = template_letter("payment_plan", "en", _inp(instalment=50, first_instalment="2026-11-01"))
    assert (
        en.paragraphs[0]
        == "Regarding your claim, I offer to pay the amount in monthly instalments of €50.00, starting on 1 November 2026."
    )
    with pytest.raises(TemplateError, match="more than the amount"):
        template_letter("payment_plan", "de", _inp(instalment=600, first_instalment="2026-11-01", amount=480))


def test_defect_letter() -> None:
    de = template_letter(
        "defect_notice",
        "de",
        _inp(
            defect="Die Heizung im Bad funktioniert nicht",
            noticed_on="2026-09-20",
            fix_by="2026-10-10",
            address="Beispielweg 5\n12345 Musterstadt",
        ),
    )
    assert de.paragraphs == (
        "hiermit zeige ich Ihnen einen Mangel in meiner Wohnung Beispielweg 5, 12345 Musterstadt an: Die "
        "Heizung im Bad funktioniert nicht.",
        "Der Mangel besteht seit dem 20.09.2026.",
        "Bitte beseitigen Sie den Mangel bis zum 10.10.2026.",
        "Bis zur Beseitigung behalte ich mir vor, die Miete zu mindern.",
    )
    en = template_letter("defect_notice", "en", _inp(defect="The heating is broken."))
    assert en.paragraphs[1] == "Please repair it without delay."
    assert en.subject == "Notice of a defect"


def test_data_access_letter() -> None:
    schufa = template_letter("data_access", "de", _inp(schufa=True))
    assert schufa.subject == "Auskunftsersuchen nach Art. 15 DSGVO"
    assert any("Scorewerte" in p for p in schufa.paragraphs)
    assert schufa.paragraphs[-1].endswith("(Art. 12 Abs. 3 DSGVO).")
    en = template_letter("data_access", "en", _inp())
    assert not any("score" in p for p in en.paragraphs)
    assert "free copy of the data (Art. 15(3) GDPR)" in en.paragraphs[1]


def test_receipts_letter() -> None:
    de = template_letter(
        "receipts_inspection", "de", _inp(period="01.01.2025 – 31.12.2025", doc_date=date(2026, 9, 10))
    )
    assert de.paragraphs[0] == (
        "zu Ihrer Betriebskostenabrechnung vom 10.09.2026 für den Abrechnungszeitraum 01.01.2025 – 31.12.2025 "
        "bitte ich um Einsicht in die Abrechnungsbelege (§ 556 Abs. 4 BGB)."
    )
    en = template_letter("receipts_inspection", "en", _inp())
    assert en.paragraphs[0].startswith("Regarding your operating-cost statement, I ask")


def test_deposit_letter() -> None:
    details = LetterDetails(moved_out_on="2026-08-31", amount=1500, old_address="Altweg 1, 12345 Musterstadt")
    de = template_letter("deposit_return", "de", TemplateInput(details=details, iban=MY_IBAN))
    assert de.paragraphs[0] == (
        "das Mietverhältnis über die Wohnung Altweg 1, 12345 Musterstadt ist beendet; die Wohnung habe ich am "
        "31.08.2026 an Sie zurückgegeben."
    )
    assert f"IBAN {MY_IBAN}" in de.paragraphs[1] and "1.500,00 €" in de.paragraphs[1]
    en = template_letter("deposit_return", "en", _inp(moved_out_on="2026-08-31"))
    assert IBAN_PLACEHOLDER in en.paragraphs[1] and en.subject == "Return of the rent deposit"


def test_address_letter() -> None:
    de = template_letter(
        "address_change",
        "de",
        _inp(
            address="Neuweg 2\n12345 Musterstadt",
            old_address="Altweg 1, 12345 Musterstadt",
            moved_on="2026-10-01",
        ),
    )
    assert de.paragraphs == (
        "bitte beachten Sie, dass sich meine Anschrift zum 01.10.2026 geändert hat.",
        "Meine neue Anschrift lautet: Neuweg 2, 12345 Musterstadt.",
        "Meine bisherige Anschrift war: Altweg 1, 12345 Musterstadt.",
        "Bitte senden Sie Ihre Post künftig an meine neue Anschrift.",
    )
    en = template_letter("address_change", "en", _inp(new_address="Neuweg 2, 12345 Musterstadt"))
    assert en.paragraphs[0] == "Please note that my address has changed."


def test_missing_and_invalid_facts() -> None:
    assert missing_facts("withdrawal", _inp()) == ["what you ordered or agreed to"]
    assert missing_facts("withdrawal", _inp(topic="Abo")) == []
    assert missing_facts("payment_plan", _inp()) == [
        "the monthly instalment you offer",
        "the day of the first instalment",
    ]
    assert missing_facts("address_change", _inp(new_address="  ")) == ["your new address"]
    assert missing_facts("data_access", _inp()) == []
    with pytest.raises(TemplateError, match="add what is broken or wrong"):
        template_letter("defect_notice", "de", _inp())
    # LetterDetails refuses such a date already; the template refuses it too, should one get through
    with pytest.raises(ValidationError, match="use the form YYYY-MM-DD"):
        _inp(subject_matter="Abo", ordered_on="gestern")
    unchecked = TemplateInput(
        details=LetterDetails.model_construct(subject_matter="Abo", ordered_on="gestern")
    )
    with pytest.raises(TemplateError, match="is not a date"):
        template_letter("withdrawal", "de", unchecked)


def test_format_money() -> None:
    assert format_money(1234.5, "de") == "1.234,50 €"
    assert format_money(1234.5, "en") == "€1,234.50"


def test_template_letters_only_cite_laws_ordnung_knows() -> None:
    letters = [
        template_letter(
            "payment_plan", "de", _inp(instalment=1, first_instalment="2026-11-01", tax_office=True)
        ),
        template_letter("receipts_inspection", "de", _inp()),
        templates.tenancy_objection("de", doc_date=date(2026, 9, 20), reference=None, flat="Beispielweg 5"),
    ]
    for parts in letters:
        assert unknown_citations(" ".join([parts.subject, *parts.paragraphs])) == []


# ------------------------------------------------------------------------------------ objections by law


def test_statutory_objection_templates() -> None:
    court = templates.objection(
        "de",
        remedy="widerspruch",
        document_kind="court_payment_order",
        doc_date=date(2026, 9, 21),
        reference="Geschäftsnummer 26-1234567-0-8",
    )
    assert court.paragraphs == (
        "hiermit lege ich gegen den Mahnbescheid vom 21.09.2026, Geschäftsnummer 26-1234567-0-8, Widerspruch ein.",
        "Ich widerspreche dem geltend gemachten Anspruch insgesamt.",
    )
    enforcement = templates.objection(
        "de",
        remedy="einspruch",
        document_kind="enforcement_order",
        doc_date=None,
        reference=None,
        suspend_enforcement=True,
    )
    assert enforcement.paragraphs[2].startswith("Ich beantrage, die Zwangsvollstreckung")
    en = templates.objection(
        "en",
        remedy="einspruch",
        document_kind="enforcement_order",
        doc_date=None,
        reference=None,
        suspend_enforcement=True,
    )
    assert "einstweilige Einstellung" in en.paragraphs[2]
    tenancy = templates.objection(
        "en",
        remedy="widerspruch",
        document_kind="landlord_notice",
        doc_date=date(2026, 9, 20),
        reference=None,
        flat=None,
    )
    assert tenancy.paragraphs[0] == (
        "I hereby object to your notice of 20 September 2026 terminating the tenancy and request that the tenancy "
        "be continued (§ 574 BGB)."
    )
    assert tenancy.subject == "Objection to your notice of 20 September 2026"


# ------------------------------------------------------------------------------------ compose


async def test_objection_to_a_court_order_uses_the_statutory_remedy(
    ctx: AppContext, ids: dict[str, str]
) -> None:
    draft = await compose(ctx, "objection", doc_id=ids["order"])  # the reading's remedy was "none"
    assert "gegen den Mahnbescheid vom 21.09.2026" in draft.body and "insgesamt" in draft.body
    assert draft.send_guidance is not None and draft.send_guidance.form == "written_form"
    assert any(
        c.channel == "portal" and c.label == "online-mahnantrag.de" for c in draft.send_guidance.channels
    )
    [note] = [note for note in draft.notes_for_user if "objects to the whole claim" in note]
    # a partial objection (only the interest or costs) goes on the court's form — said before it is sent
    assert "only part of it" in note and "form that came with the order" in note
    vb = await compose(ctx, "objection", doc_id=ids["enforcement"])
    assert "Einspruch ein." in vb.body and "einstweilen einzustellen" not in vb.body


TAX_LAW, FINES, ADMIN_LAW = "§ 357 Abs. 1 AO", "§ 67 Abs. 1 OWiG", "§ 70 Abs. 1 VwGO"


@pytest.mark.parametrize(
    ("sender", "remedy", "periods", "law"),
    [
        ("fa", "einspruch", [(2, "weeks", None)], FINES),
        ("office", "einspruch", [(2, "weeks", "§ 67 OWiG")], FINES),
        # a coercive fine (Zwangsgeld) may be filed as a fine too: its remedy is its sender's law, with or without its §
        ("fa", "einspruch", [(1, "months", "§ 355 AO")], TAX_LAW),
        ("fa", "einspruch", [(1, "months", None)], TAX_LAW),
        ("fa", "einspruch", [("2026-10-26", None, "§ 355 AO")], TAX_LAW),
        ("office", "widerspruch", [("2026-10-26", None, None)], ADMIN_LAW),
        # one letter with a fine and another decision: the fine's own law wins
        ("fa", "einspruch", [(1, "months", "§ 355 AO"), (2, "weeks", "§ 67 OWiG")], FINES),
    ],
)
async def test_an_objection_to_a_fine_goes_by_the_remedy_of_the_letter(
    ctx: AppContext,
    ids: dict[str, str],
    sender: str,
    remedy: str,
    periods: list[tuple[Any, PeriodUnit | None, str | None]],
    law: str,
) -> None:
    office = ctx.store.add_party(
        name="Stadt Beispielhausen", kind="authority", address="Markt 1, 12345 Beispielhausen"
    )
    party = office.id if sender == "office" else ids[sender]
    doc_id = _doc(
        ctx,
        "fine",
        kind="fine",
        title="Fine",
        doc_date="2026-09-15",
        party_id=party,
        remedy=Remedy.model_validate({"type": remedy}),
    )
    for start, unit, basis in periods:
        period = (
            {"type": "fixed", "date": start}
            if unit is None
            else {"type": "relative", "anchor": "receipt", "amount": start, "unit": unit}
        )
        spec = DateSpec.model_validate({**period, "nature": "objection", "legal_basis": basis})
        ctx.store.add_item(
            kind="deadline",
            title="Object",
            due_date="2026-10-01",
            doc_id=doc_id,
            party_id=party,
            date_spec=spec,
        )
    draft = await compose(ctx, "objection", doc_id=doc_id)
    assert draft.send_guidance is not None
    assert law in draft.send_guidance.form_note
    by_email = any(c.channel == "email" and c.allowed for c in draft.send_guidance.channels)
    assert by_email is (law == TAX_LAW)


async def test_suspending_enforcement_is_a_ticked_choice(ctx: AppContext, ids: dict[str, str]) -> None:
    """The application to suspend enforcement (§§ 719, 707 ZPO) comes from the explicit
    choice, not from keywords in the wishes; a court payment order has nothing to suspend yet."""
    asked = await compose(ctx, "objection", doc_id=ids["enforcement"], suspend_enforcement=True)
    assert "Zwangsvollstreckung aus dem Vollstreckungsbescheid einstweilen einzustellen" in asked.body
    for wishes in ("I don't want to suspend enforcement", "Bitte keine einstweilige Einstellung"):
        draft = await compose(ctx, "objection", doc_id=ids["enforcement"], instructions=wishes)
        assert "einstweilen einzustellen" not in draft.body
    order = await compose(ctx, "objection", doc_id=ids["order"], suspend_enforcement=True)
    assert "einzustellen" not in order.body and "Aussetzung" not in order.body


async def test_objection_to_a_landlords_notice(ctx: AppContext, ids: dict[str, str]) -> None:
    draft = await compose(ctx, "objection", doc_id=ids["notice"])
    assert (
        "widerspreche ich Ihrer Kündigung vom 20.09.2026 des Mietverhältnisses über die Wohnung Beispielweg 5, 12345 Musterstadt"
        in draft.body
    )
    assert draft.recipient_block.startswith("Wohnbau Muster GmbH")
    assert draft.send_guidance is not None and draft.send_guidance.form == "text_form"
    assert any("hardship" in note for note in draft.notes_for_user)
    assert _check(draft, "citations_known")


async def test_objection_to_a_notice_in_the_alternative_says_when_the_hardship_objection_is_excluded(
    ctx: AppContext, ids: dict[str, str]
) -> None:
    """The hardship objection is excluded whenever the landlord had grounds for a notice
    without notice period — also against the notice given in the alternative (§ 574 Abs. 1 S. 2 BGB; BGH,
    01.07.2020, VIII ZR 323/18). The letter is still drafted (the safe side), with the card's note; an
    ordinary notice's letter has no such note."""
    reading = DocumentExtraction(
        kind="rent_lease",
        title="Kündigung fristlos, hilfsweise fristgerecht",
        summary="Your landlord ends the tenancy.",
        explanation="Get advice.",
        document_date="2026-09-20",
        change=ExtractedChange(
            type="termination_by_provider",
            effective_date="2027-03-31",
            quote="hiermit kündigen wir das Mietverhältnis fristlos, hilfsweise fristgerecht zum 31.03.2027.",
        ),
    )
    ctx.store.update_document(ids["notice"], extraction=reading)
    draft = await compose(ctx, "objection", doc_id=ids["notice"])
    assert "widerspreche ich Ihrer Kündigung" in draft.body
    assert HARDSHIP_EXCLUDED in draft.notes_for_user
    ordinary = reading.model_copy(
        update={
            "title": "Kündigung",
            "change": reading.change.model_copy(  # type: ignore[union-attr]
                update={"quote": "hiermit kündigen wir das Mietverhältnis fristgerecht zum 31.03.2027."}
            ),
        }
    )
    ctx.store.update_document(ids["notice"], extraction=ordinary)
    plain = await compose(ctx, "objection", doc_id=ids["notice"])
    assert HARDSHIP_EXCLUDED not in plain.notes_for_user


async def test_withdrawal_draft_shows_the_period(ctx: AppContext, ids: dict[str, str]) -> None:
    details = LetterDetails(subject_matter="Kaffeemaschine", received_on="2026-09-24")
    draft = await compose(ctx, "withdrawal", party_id=ids["shop"], details=details)
    assert draft.kind == "withdrawal" and "widerrufe ich" in draft.body
    assert draft.send_guidance is not None and draft.send_guidance.send_by == "2026-10-08"
    assert any("until Thu 8 Oct 2026" in note for note in draft.notes_for_user)
    assert _check(draft, "has_dates")
    assert draft.body_translation.startswith("Subject: Withdrawal")  # the code-built English reference

    late = await compose(
        ctx,
        "withdrawal",
        party_id=ids["shop"],
        details=LetterDetails(subject_matter="Abo", ordered_on="2026-08-01"),
    )
    assert late.send_guidance is not None and late.send_guidance.send_by is None
    assert any("The 14 days ended" in note and "tick that option" in note for note in late.notes_for_user)

    long = await compose(
        ctx,
        "withdrawal",
        party_id=ids["shop"],
        details=LetterDetails(subject_matter="Abo", ordered_on="2026-08-01", instructions_missing=True),
    )
    assert any("12 months and 14 days" in note for note in long.notes_for_user)
    assert long.send_guidance is not None and long.send_guidance.send_by == "2027-08-15"

    # ticked while the 14 days still run: they stay the date; the longer period is only a note
    running = await compose(
        ctx,
        "withdrawal",
        party_id=ids["shop"],
        details=LetterDetails(subject_matter="Abo", received_on="2026-09-24", instructions_missing=True),
    )
    assert running.send_guidance is not None and running.send_guidance.send_by == "2026-10-08"
    assert "Thu 8 Oct 2026" in running.send_guidance.tips[0] and "2027" not in running.send_guidance.tips[0]
    [note] = [note for note in running.notes_for_user if "12 months and 14 days" in note]
    assert "Fri 8 Oct 2027" in note and "don't rely on it: send it by Thu 8 Oct 2026" in note

    # received 10 Jan 2025: even the 12 months and 14 days (24 Jan 2026) are over by 28 Sep 2026
    expired = await compose(
        ctx,
        "withdrawal",
        party_id=ids["shop"],
        details=LetterDetails(subject_matter="Abo", received_on="2025-01-10", instructions_missing=True),
    )
    [note] = [note for note in expired.notes_for_user if "12 months and 14 days" in note]
    assert "ended on Sat 24 Jan 2026 at the latest" in note and "most likely expired" in note
    assert "financial services" in note and "at the latest (12" not in note.split("ended")[0]
    assert expired.send_guidance is not None and expired.send_guidance.send_by is None
    tip = expired.send_guidance.tips[0]
    assert "ended on Sat 24 Jan 2026" in tip and "14 days" not in tip and "comes too late" in tip
    expired_unticked = await compose(
        ctx,
        "withdrawal",
        party_id=ids["shop"],
        details=LetterDetails(subject_matter="Abo", received_on="2025-01-10"),
    )
    assert any(
        "The 14 days ended" in note and "most likely expired" in note and "tick that option" not in note
        for note in expired_unticked.notes_for_user
    )

    undated = await compose(
        ctx, "withdrawal", party_id=ids["shop"], details=LetterDetails(subject_matter="Abo")
    )
    assert not _check(undated, "has_dates")
    assert any("Add when you ordered" in note for note in undated.notes_for_user)


async def test_extension_request_defaults_to_the_letters_deadline(
    ctx: AppContext, ids: dict[str, str]
) -> None:
    draft = await compose(
        ctx, "extension_request", doc_id=ids["tax"], details=LetterDetails(until="2026-11-15")
    )
    assert "bis zum 12.10.2026 gesetzte Frist bis zum 15.11.2026" in draft.body
    assert draft.send_guidance is not None and draft.send_guidance.must_arrive_by == "2026-10-12"
    assert any("can't be extended by asking" in tip for tip in draft.send_guidance.tips)
    assert _check(draft, "has_reference")


STATUTORY_DEADLINE_LETTERS = ["order", "enforcement", "dismissal"]


async def test_no_more_time_is_asked_for_a_deadline_the_law_sets(
    ctx: AppContext, ids: dict[str, str]
) -> None:
    """A court order's two weeks and a dismissal's three weeks can't be extended by asking (§ 224 ZPO,
    § 4 KSchG): the letter is refused, and the refusal points to what helps."""

    async def check(letter: str) -> None:
        doc_id = ids.get(letter) or _doc(
            ctx, "dismissal", kind="dismissal", title="Dismissal", doc_date="2026-09-24", party_id=ids["shop"]
        )
        with pytest.raises(DraftError, match=r"set by law|can't be extended"):
            await compose(ctx, "extension_request", doc_id=doc_id, details=LetterDetails(until="2026-11-15"))

    await check_rows_async(STATUTORY_DEADLINE_LETTERS, check)


async def test_instalments_are_offered_to_the_claimant_not_the_court(
    ctx: AppContext, ids: dict[str, str]
) -> None:
    details = LetterDetails(instalment=20, first_instalment="2026-10-15", amount=111.88)
    for letter in ("order", "enforcement"):
        with pytest.raises(DraftError, match="the claimant does") as refused:
            await compose(ctx, "payment_plan", doc_id=ids[letter], details=details)
        assert "§ 212 Abs. 1 Nr. 1 BGB" in str(refused.value)  # an offer acknowledges the claim
    claimant = ctx.store.add_party(name="Streamline Media GmbH", kind="company").id
    offer = await compose(ctx, "payment_plan", party_id=claimant, details=details)
    assert offer.recipient_block.startswith("Streamline Media GmbH")
    # the offer restarts the limitation period and gives up disputing the claim
    assert ACKNOWLEDGES_CLAIM in offer.notes_for_user


async def test_an_offer_to_the_claimant_stays_linked_to_the_order(
    ctx: AppContext, ids: dict[str, str]
) -> None:
    """The choice "Write to the claimant instead" unlinked the order, so the offer lost its
    Geschäftsnummer and date. Linked to the order with the claimant typed in, it keeps them, goes to the
    claimant (never the court) and still says what it acknowledges."""
    details = LetterDetails(
        instalment=20,
        first_instalment="2026-10-15",
        amount=111.88,
        recipient="Streamline Media GmbH\nHauptstr. 1\n10115 Berlin",
    )
    offer = await compose(ctx, "payment_plan", doc_id=ids["order"], details=details)
    assert offer.recipient_block.startswith("Streamline Media GmbH")
    assert "Amtsgericht" not in offer.recipient_block
    assert "26-1234567-0-8" in offer.subject
    assert "aus dem Mahnbescheid vom 21.09.2026" in offer.body and "Ihrem Schreiben" not in offer.body
    assert offer.doc_id == ids["order"] and offer.party_id is None
    assert ACKNOWLEDGES_CLAIM in offer.notes_for_user
    # the offer's notes keep the refusal's key sentence: pay or object by the court's deadline, or an
    # enforcement order can follow
    [note] = [note for note in offer.notes_for_user if "doesn't stop the Mahnbescheid" in note]
    assert "pay or object by" in note and "Vollstreckungsbescheid" in note
    ctx.store.add_item(kind="deadline", title="Widerspruch", due_date="2026-10-05", doc_id=ids["order"])
    dated = await compose(ctx, "payment_plan", doc_id=ids["order"], details=details)
    assert any("pay or object by Mon 5 Oct 2026" in note for note in dated.notes_for_user)
    enforcement = await compose(ctx, "payment_plan", doc_id=ids["enforcement"], details=details)
    assert any("can be enforced already" in note for note in enforcement.notes_for_user)
    # an offer on another letter gets no such note
    invoice = await compose(ctx, "payment_plan", party_id=ids["shop"], details=details)
    assert not any("doesn't stop" in note for note in invoice.notes_for_user)


TYPED_COURTS = [
    "Amtsgericht Hünfeld\nZentrales Mahngericht\n36088 Hünfeld",
    "An das\nAmtsgericht Hünfeld\n36088 Hünfeld",
    "AG Hagen\nHeinitzstr. 42\n58097 Hagen",
]


async def test_typing_the_court_as_the_claimant_is_still_refused(
    ctx: AppContext, ids: dict[str, str]
) -> None:
    """Any typed recipient counted as the claimant, so typing the court addressed
    an offer of instalments to the Amtsgericht and the refusal never fired."""

    async def check(court: str) -> None:
        details = LetterDetails(instalment=20, first_instalment="2026-10-15", amount=111.88, recipient=court)
        with pytest.raises(DraftError, match="the claimant does"):
            await compose(ctx, "payment_plan", doc_id=ids["order"], details=details)

    await check_rows_async(TYPED_COURTS, check)


async def test_an_objection_to_a_court_order_never_goes_to_a_sender_that_isnt_a_court(
    ctx: AppContext, ids: dict[str, str]
) -> None:
    """A Mahnbescheid re-filed from what was read as the claimant's reminder kept
    the claimant as its sender, and the objection was addressed to them — it doesn't stop the order there
    (§ 694 ZPO). Such an objection is refused unless the court is typed in, and then goes to the court."""
    order = _doc(
        ctx,
        "refiled-order",
        kind="court_payment_order",
        title="Mahnbescheid",
        doc_date="2026-09-21",
        party_id=ids["shop"],
    )
    with pytest.raises(DraftError, match="goes to the court that issued it"):
        await compose(ctx, "objection", doc_id=order, party_id=ids["shop"])
    with pytest.raises(DraftError, match="goes to the court that issued it"):  # a typed name that is no court
        await compose(ctx, "objection", doc_id=order, details=LetterDetails(recipient="Technik Versand GmbH"))
    typed = "Amtsgericht Hünfeld\nZentrales Mahngericht\n36088 Hünfeld"
    draft = await compose(
        ctx, "objection", doc_id=order, party_id=ids["shop"], details=LetterDetails(recipient=typed)
    )
    assert draft.recipient_block.startswith("Amtsgericht Hünfeld") and "Technik" not in draft.recipient_block
    assert draft.party_id is None and draft.doc_id == order
    assert draft.send_guidance is not None
    assert not any(channel.channel == "email" and channel.allowed for channel in draft.send_guidance.channels)
    # an order whose sender is a court goes there as before
    court_order = await compose(ctx, "objection", doc_id=ids["order"])
    assert "Amtsgericht" in court_order.recipient_block


async def test_the_current_deadline_is_never_one_the_law_sets(ctx: AppContext, ids: dict[str, str]) -> None:
    """An objection period or a deadline the law adds is no "deadline you set me": the extension letter
    only takes a deadline someone set (here the tax office's own reply date, not the Einspruch)."""
    ctx.store.add_item(
        kind="deadline",
        title="Einspruch",
        due_date="2026-10-01",
        doc_id=ids["tax"],
        party_id=ids["fa"],
        date_spec=DateSpec(type="relative", nature="objection"),
    )
    draft = await compose(
        ctx, "extension_request", doc_id=ids["tax"], details=LetterDetails(until="2026-11-15")
    )
    assert "bis zum 12.10.2026 gesetzte Frist" in draft.body
    assert draft.send_guidance is not None and draft.send_guidance.must_arrive_by == "2026-10-12"
    # with only the law's deadlines on the letter, the person names the deadline themselves
    notice = await compose(
        ctx, "extension_request", doc_id=ids["notice"], details=LetterDetails(until="2026-11-15")
    )
    assert notice.send_guidance is not None and notice.send_guidance.must_arrive_by is None


async def test_a_letters_title_never_becomes_what_was_ordered(ctx: AppContext, ids: dict[str, str]) -> None:
    """The title is the model's English summary of the letter: the withdrawal asks for the order itself."""
    with pytest.raises(DraftError, match="what you ordered"):
        await compose(ctx, "withdrawal", doc_id=ids["statement"])
    typed = await compose(
        ctx,
        "withdrawal",
        doc_id=ids["statement"],
        details=LetterDetails(subject_matter="Kaffeemaschine KM-200"),
    )
    assert "Vertrag über „Kaffeemaschine KM-200“" in typed.body
    assert "Operating-cost statement" not in typed.body


async def test_letters_to_a_court_are_never_sent_by_email(ctx: AppContext, ids: dict[str, str]) -> None:
    court = ctx.store.get_party(ctx.store.get_document(ids["order"]).party_id or "")  # type: ignore[union-attr]
    assert court is not None
    for kind, details in (
        ("address_change", LetterDetails(moved_on="2026-10-01")),
        ("general_reply", None),
    ):
        draft = await compose(ctx, kind, party_id=court.id, details=details)
        assert draft.send_guidance is not None
        email = next(c for c in draft.send_guidance.channels if c.channel == "email")
        assert not email.allowed and not email.recommended
        assert (
            draft.send_guidance.channels[0].recommended
            and draft.send_guidance.channels[0].channel == "letter"
        )
    typed = await compose(
        ctx,
        "data_access",
        details=LetterDetails(recipient="Amtsgericht Hagen\nHeinitzstraße 42\n58097 Hagen"),
    )
    assert typed.send_guidance is not None
    assert not next(c for c in typed.send_guidance.channels if c.channel == "email").allowed
    # anyone else: e-mail stays the quick way
    shop = await compose(
        ctx, "address_change", party_id=ids["shop"], details=LetterDetails(moved_on="2026-10-01")
    )
    assert shop.send_guidance is not None and shop.send_guidance.channels[0].channel == "email"


async def test_payment_plan_with_the_tax_office(ctx: AppContext, ids: dict[str, str]) -> None:
    details = LetterDetails(instalment=200, first_instalment="2026-11-01")
    draft = await compose(ctx, "payment_plan", doc_id=ids["tax"], details=details)
    assert (
        "Stundung der mit Bescheid vom 15.09.2026 festgesetzten Steuer in Höhe von 1.234,56 €" in draft.body
    )
    assert draft.send_guidance is not None and draft.send_guidance.must_arrive_by == "2026-10-15"
    assert any("interest" in note for note in draft.notes_for_user)
    assert _check(draft, "citations_known")
    # a deferral of tax acknowledges no claim, so it carries no such note
    assert ACKNOWLEDGES_CLAIM not in draft.notes_for_user


async def test_data_access_to_schufa_and_its_follow_up(ctx: AppContext, ids: dict[str, str]) -> None:
    draft = await compose(ctx, "data_access", party_id=ids["schufa"])
    assert "Scorewerte" in draft.body and _check(draft, "has_dates")
    assert any("meineschufa.de" in note for note in draft.notes_for_user)
    _, followup = mark_sent(ctx, draft.id, "letter", TODAY)
    assert followup.due_date == "2026-11-02"  # 35 days: one month after it arrives


async def test_receipts_request_takes_the_period_from_the_statement(
    ctx: AppContext, ids: dict[str, str]
) -> None:
    draft = await compose(ctx, "receipts_inspection", doc_id=ids["statement"])
    assert "Abrechnungszeitraum 01.01.2025 – 31.12.2025" in draft.body
    assert draft.recipient_block.startswith("Wohnbau Muster GmbH")


async def test_deposit_letter_uses_the_profile_iban(ctx: AppContext, ids: dict[str, str]) -> None:
    details = LetterDetails(moved_out_on="2026-08-31")
    without = await compose(ctx, "deposit_return", party_id=ids["landlord"], details=details)
    assert IBAN_PLACEHOLDER in without.body and not _check(without, "no_placeholders")
    assert any("Settings → Profile" in note for note in without.notes_for_user)
    ctx.store.save_profile(ctx.store.get_profile().model_copy(update={"iban": MY_IBAN}))
    with_iban = await compose(ctx, "deposit_return", party_id=ids["landlord"], details=details)
    assert MY_IBAN in with_iban.body
    assert _check(with_iban, "no_placeholders") and _check(with_iban, "no_new_identifiers")


async def test_defect_and_address_letters(ctx: AppContext, ids: dict[str, str]) -> None:
    defect = await compose(
        ctx, "defect_notice", party_id=ids["landlord"], details=LetterDetails(defect="Schimmel im Bad")
    )
    assert "Mangel in meiner Wohnung Beispielweg 5, 12345 Musterstadt an: Schimmel im Bad." in defect.body
    assert not _check(defect, "has_dates")  # neither since when nor by when
    moved = await compose(
        ctx, "address_change", party_id=ids["shop"], details=LetterDetails(moved_on="2026-10-01")
    )
    assert "Meine neue Anschrift lautet: Beispielweg 5, 12345 Musterstadt." in moved.body
    assert any("Bürgeramt" in note for note in moved.notes_for_user)


async def test_template_letters_refuse_what_they_cant_write(ctx: AppContext, ids: dict[str, str]) -> None:
    with pytest.raises(DraftError, match="Choose who the letter is for"):
        await compose(ctx, "data_access")
    with pytest.raises(DraftError, match="add the monthly instalment"):
        await compose(ctx, "payment_plan", party_id=ids["shop"])
    with pytest.raises(DraftError, match="is not a date"):
        await compose(
            ctx,
            "withdrawal",
            party_id=ids["shop"],
            details=LetterDetails.model_construct(subject_matter="x", received_on="soon"),
        )


# ------------------------------------------------------------------------------------ API


async def test_api_drafts_a_template_letter_and_explains_what_is_missing(data_dir: Path) -> None:
    async with api_for(data_dir) as api:
        api.ctx.store.save_profile(Profile(name="Sam Rivera", address="Beispielweg 5, 12345 Musterstadt"))
        party = api.ctx.store.add_party(
            name="Technik Versand GmbH", kind="retailer", address="Lagerstraße 9, 20095 Hamburg"
        ).id
        body = {
            "kind": "withdrawal",
            "party_id": party,
            "details": {"subject_matter": "Kaffeemaschine", "received_on": "2026-09-24"},
        }
        response = await api.client.post("/api/drafts", json=body)
        assert response.status_code == 201, response.text
        assert response.json()["kind"] == "withdrawal"
        missing = await api.client.post("/api/drafts", json={"kind": "defect_notice", "party_id": party})
        assert missing.status_code == 422 and "what is broken" in missing.json()["detail"]
        # a single-line fact never breaks the subject line
        multi = {
            **body,
            "details": {"subject_matter": "Kaffee\nmaschine\r\n  X", "received_on": "2026-09-24"},
        }
        response = await api.client.post("/api/drafts", json=multi)
        assert response.status_code == 201, response.text
        assert response.json()["subject"] == "Widerruf des Vertrags über „Kaffee maschine X“"
        bad = await api.client.post(
            "/api/drafts", json={"kind": "payment_plan", "party_id": party, "details": {"instalment": -5}}
        )
        assert bad.status_code == 422


DETAIL_DATE_FIELDS = ["deadline", "until", "received_on", "moved_out_on", "fix_by"]


async def test_a_date_that_isnt_iso_is_refused_not_a_server_error(data_dir: Path) -> None:
    """A German date typed by an API or MCP caller ("31.10.2026") used to crash the extension request
    with a 500; every date in the details is now checked the same way."""
    async with api_for(data_dir) as api:
        party = api.ctx.store.add_party(name="Finanzamt Musterstadt", kind="tax_office").id

        async def check(field: str) -> None:
            # a refused request changes nothing, so every row uses the same app and party
            body = {"kind": "extension_request", "party_id": party, "details": {field: "31.10.2026"}}
            response = await api.client.post("/api/drafts", json=body)
            assert response.status_code == 422, response.text
            assert "use the form YYYY-MM-DD" in response.text

        await check_rows_async(DETAIL_DATE_FIELDS, check)


async def test_profile_iban_is_validated_and_normalised(data_dir: Path) -> None:
    async with api_for(data_dir) as api:
        spaced = " ".join(MY_IBAN[i : i + 4] for i in range(0, len(MY_IBAN), 4)).lower()
        response = await api.client.put("/api/profile", json={"iban": spaced})
        assert response.status_code == 200 and response.json()["iban"] == MY_IBAN
        wrong = MY_IBAN[:-1] + ("1" if MY_IBAN[-1] != "1" else "2")
        rejected = await api.client.put("/api/profile", json={"iban": wrong})
        assert rejected.status_code == 422 and "isn't valid" in rejected.text
        cleared = await api.client.put("/api/profile", json={"iban": ""})
        assert cleared.json()["iban"] == ""


async def test_the_model_never_sees_the_persons_address_or_iban(data_dir: Path) -> None:
    """docs/privacy.md: your address and IBAN are never sent — template letters that contain them reach
    the model with placeholders, when drafted and when translated again; the letter and its translation
    show the real values."""
    seen: list[str] = []

    def answer(req: LLMRequest) -> dict[str, Any]:
        seen.append(req.prompt)
        if "body_translation" in req.schema_.get("required", []) and "body" not in req.schema_.get(
            "properties", {}
        ):
            # translating again: the model repeats the placeholders it was given
            return {"body_translation": "Please transfer the deposit to [your IBAN]; flat at [an address 1]."}
        return {
            "subject": "",
            "body": "Vielen Dank.",
            "body_translation": "Please settle the deposit and transfer it to [Your IBAN] — flat [your old address].",
            "enclosures": [],
            "notes_for_user": [],
        }

    clock.set_today(TODAY)
    context = build_context(data_dir, backend_obj=FakeBackend({"draft": answer}))
    try:
        context.store.save_profile(
            Profile(
                name="Sam Rivera", address="Beispielweg 5\n12345 Musterstadt", language="en", iban=MY_IBAN
            )
        )
        landlord = context.store.add_party(
            name="Wohnbau", kind="landlord", address="Hofweg 3, 12345 Musterstadt"
        ).id
        deposit = await compose(
            context,
            "deposit_return",
            party_id=landlord,
            details=LetterDetails(moved_out_on="2026-08-31", old_address="Altweg 1, 12345 Musterstadt"),
        )
        moved = await compose(context, "address_change", party_id=landlord, details=LetterDetails())
        assert MY_IBAN in deposit.body and "Altweg 1" in deposit.body and "Beispielweg 5" in moved.body
        # the first translation shows the values the model only saw as placeholders
        assert f"transfer it to {MY_IBAN}" in deposit.body_translation
        assert "flat Altweg 1, 12345 Musterstadt" in deposit.body_translation
        assert "[your" not in deposit.body_translation.lower()
        retranslated = await retranslate(context, deposit.id)
        assert len(seen) == 3
        for prompt in seen:
            for private in (MY_IBAN, "Beispielweg 5", "Altweg 1", "12345 Musterstadt"):
                assert private not in prompt
        assert "[your IBAN]" in seen[0] and "[your old address]" in seen[0] and "[your address]" in seen[1]
        assert "[your IBAN]" in seen[2] and "[an address 1]" in seen[2]  # the typed old address, too
        assert retranslated.body_translation == (
            f"Please transfer the deposit to {MY_IBAN}; flat at Altweg 1, 12345 Musterstadt."
        )
    finally:
        context.close()
        clock.set_today(None)


def test_a_stored_letters_private_values() -> None:
    """Translating again has no template facts: the profile, the sender block, every valid IBAN and
    the addresses the template sentences carry are masked (German and English letters)."""
    other = iban("DE", "370400440532013000")
    sources = Sources(profile=Profile(name="Sam", address="Beispielweg 5, 12345 Musterstadt", iban=MY_IBAN))
    for body in (
        "hiermit zeige ich Ihnen einen Mangel in meiner Wohnung Altweg 1, 12345 Musterstadt an: kaputt\n\n"
        f"Meine neue Anschrift lautet: Neue Str. 5, 10115 Berlin.\nKonto {other[:4]} {other[4:8]} {other[8:12]} "
        f"{other[12:16]} {other[16:20]} {other[20:]}",
        "I hereby notify you of a defect in my flat at Altweg 1, 12345 Musterstadt: broken\n\n"
        f"My new address is: Neue Str. 5, 10115 Berlin.\nAccount {other}",
    ):
        draft = Draft(
            id="drf_1",
            kind="defect_notice",
            sender_block="Sam\nBeispielweg 5\n12345 Musterstadt",
            subject="Mängelanzeige – Wohnung Altweg 1, 12345 Musterstadt – Nr. 7",
            body=body,
            created_at="2026-09-28T10:00:00",
            updated_at="2026-09-28T10:00:00",
        )
        private = letter_private_values(draft, sources)
        masked = _masked(f"{draft.subject}\n{draft.body}", private)
        for value in ("Altweg 1", "Neue Str. 5", "10115 Berlin", "Beispielweg 5", other, other[:4] + " "):
            assert value not in masked
        assert "Nr. 7" in masked and ("kaputt" in masked or "broken" in masked)
        assert _unmasked(masked, private).replace(" ", "") == f"{draft.subject}\n{draft.body}".replace(
            " ", ""
        )


async def test_a_template_letter_to_someone_not_in_ordnung_yet(ctx: AppContext, ids: dict[str, str]) -> None:
    recipient = "SCHUFA Holding AG\nPrivatkunden ServiceCenter\nPostfach 10 34 41\n50474 Köln"
    draft = await compose(ctx, "data_access", details=LetterDetails(recipient=recipient))
    assert draft.recipient_block == recipient and draft.party_id is None
    assert "Scorewerte" in draft.body  # recognised as SCHUFA from the typed name
    assert _check(draft, "recipient_complete")
    with pytest.raises(DraftError, match="or type their name and address"):
        await compose(ctx, "data_access", details=LetterDetails())
    # a known party wins over a typed recipient
    known = await compose(
        ctx, "data_access", party_id=ids["shop"], details=LetterDetails(recipient=recipient)
    )
    assert known.recipient_block.startswith("Technik Versand GmbH")


COURT_LIKE_PARTIES = [
    ("LG Electronics Deutschland GmbH", "retailer", False),
    ("LG Display", "company", False),
    ("AG Hagen", "authority", True),
]


async def test_a_withdrawal_to_a_company_named_like_a_court_may_go_by_email(
    ctx: AppContext, ids: dict[str, str]
) -> None:
    """The name "LG Electronics" is a retailer's, not a Landgericht: an e-mail withdrawal is valid, and
    no court's Aktenzeichen is asked for."""

    async def check(name: str, kind: str, court: bool) -> None:
        party = ctx.store.add_party(name=name, kind=kind, address="Postfach 1, 65760 Eschborn").id
        details = LetterDetails(subject_matter="Fernseher", received_on="2026-09-24")
        draft = await compose(ctx, "withdrawal", party_id=party, details=details)
        assert draft.send_guidance is not None
        [email] = [channel for channel in draft.send_guidance.channels if channel.channel == "email"]
        assert email.allowed is not court

    await check_rows_async(COURT_LIKE_PARTIES, check)


TYPED_COURT_ABBREVIATIONS = ["AG Hagen\nHeinitzstraße 42\n58097 Hagen", "LG Köln\nLuxemburger Str. 101"]


async def test_a_request_for_more_time_to_a_court_typed_by_its_abbreviation_goes_in_writing(
    ctx: AppContext,
) -> None:
    """The name "AG Hagen" typed in may be a court's, where a plain e-mail doesn't count: the letter's
    sending advice leads with the signed letter and says e-mail is valid only if it isn't a court."""

    async def check(recipient: str) -> None:
        details = LetterDetails(recipient=recipient, until="2026-11-15", subject_matter="Stellungnahme")
        draft = await compose(ctx, "extension_request", details=details)
        assert draft.send_guidance is not None
        channels = draft.send_guidance.channels
        assert channels[0].channel == "letter" and channels[0].recommended
        [email] = [channel for channel in channels if channel.channel == "email"]
        assert not email.recommended and (email.note or "").startswith("Not valid if this is a court")

    await check_rows_async(TYPED_COURT_ABBREVIATIONS, check)


TYPED_RECIPIENTS = [
    ("LG Electronics\nPostfach 1\n65760 Eschborn", False),
    ("OLG Immobilien\nHauptstr. 1\n10115 Berlin", False),
    ("AG Hausverwaltung Müller\nHauptstr. 2\n10115 Berlin", False),
    ("Amtsgericht Hagen\nHeinitzstraße 42\n58097 Hagen", True),
]


async def test_a_typed_recipient_is_a_court_only_by_its_full_name(ctx: AppContext) -> None:
    """A recipient typed in has no kind, so a court's abbreviation ("LG", "OLG", "AG") in a
    company's name doesn't give it a court's sending advice: e-mail stays valid, no Aktenzeichen is asked."""

    async def check(recipient: str, court: bool) -> None:
        details = LetterDetails(recipient=recipient, subject_matter="Fernseher", received_on="2026-09-24")
        draft = await compose(ctx, "withdrawal", details=details)
        assert draft.send_guidance is not None
        [email] = [channel for channel in draft.send_guidance.channels if channel.channel == "email"]
        assert email.allowed is not court
        texts = " ".join(f"{channel.label} {channel.note}" for channel in draft.send_guidance.channels)
        assert ("Rechtsantragstelle" in texts) is court

    await check_rows_async(TYPED_RECIPIENTS, check)
