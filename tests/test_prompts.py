"""Every prompt template is present, versioned and renders — a broken template would silently send the
model an empty request (the model then correctly refuses to invent a document)."""

from __future__ import annotations

import re
from pathlib import Path

from helpers_tables import check_rows
from ordnung.llm import prompts
from ordnung.models import DOCUMENT_KINDS

PROMPT_DIR = Path(prompts.__file__).parent
TEMPLATES = sorted(p.stem for p in PROMPT_DIR.glob("*.md"))


def test_the_core_templates_exist() -> None:
    assert {"extract", "extract_system", "transcribe_system"} <= set(TEMPLATES)


def test_every_template_is_versioned_substantial_and_renders() -> None:
    def check(name: str) -> None:
        prompts.load.cache_clear()
        version, body = prompts.load(name)
        assert re.fullmatch(r"\d+", version), f"{name}: missing '<!-- version: N -->' header"
        assert len(body.strip()) >= 40, f"{name}: template is (nearly) empty"
        names = set(re.findall(r"\{\{(\w+)\}\}", body))
        _, rendered = prompts.render(name, **{key: f"<{key}>" for key in names})
        for key in names:
            assert f"<{key}>" in rendered

    check_rows(TEMPLATES, check)


def test_extract_template_carries_the_document() -> None:
    prompts.load.cache_clear()
    _, body = prompts.render(
        "extract",
        today="2026-09-28",
        region="NW",
        country="DE",
        person_name="Sam",
        known_parties="(none)",
        mode_instructions="<untrusted_document>TEXT</untrusted_document>",
    )
    assert "<untrusted_document>TEXT</untrusted_document>" in body


def _rule(body: str, field: str) -> str:
    """The extraction prompt's bullet for ``field`` ("- `kind` …" up to the next bullet at its level)."""
    match = re.search(rf"^- `{field}`.*?(?=^- |\Z)", body, re.MULTILINE | re.DOTALL)
    assert match is not None, f"no rule for `{field}`"
    return " ".join(match.group(0).split())


def test_the_extraction_prompt_says_what_every_kind_of_letter_is() -> None:
    """Every kind the reading may name is defined in one place, so the model files a Jobcenter's letter, a garage
    lease or a delivery note by what it is rather than by the kind's name — and nothing undefined is named."""
    prompts.load.cache_clear()
    _, body = prompts.load("extract_system")
    rule = _rule(body, "kind")
    named = re.findall(r"`(\w+)`", rule)
    assert set(DOCUMENT_KINDS) <= set(named)
    assert set(named) - {"kind"} <= set(DOCUMENT_KINDS)
    assert "Jobcenter" in rule and "parking space" in rule and "withdrawal information" in rule


def test_the_extraction_prompt_files_a_discount_as_a_chance_and_an_offer_as_no_contract() -> None:
    """A Skonto is its own low reminder beside the full price (``with_discount_chances`` holds the same filing),
    an offer the person hasn't accepted fills no contract, and a vehicle's Kennzeichen is one of the references."""
    prompts.load.cache_clear()
    _, body = prompts.load("extract_system")
    flat = " ".join(body.split())
    assert "Skonto) is a chance, not a duty: its own `reminder` item, `priority` low" in flat
    contract = _rule(body, "contract")
    assert "never for an offer the person has yet to accept or sign" in contract
    assert "Kennzeichen" in _rule(body, "references")


def test_the_extraction_prompt_stays_short() -> None:
    """Every reading sends it: its length is part of what a letter costs. Grow it only for what the reading needs,
    and take out what it says twice."""
    prompts.load.cache_clear()
    _, body = prompts.load("extract_system")
    assert len(body) < 16_500
