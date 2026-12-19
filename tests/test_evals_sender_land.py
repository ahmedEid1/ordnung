"""evals/sender_land.py: the replay hook that takes the sender's Land away from the Ordnung condition's rules
engine, as the app runs until the person sets it (the end-to-end run's parity reference)."""

from __future__ import annotations

import dataclasses

from evals import conditions
from evals.records import load_manifest
from evals.run import MANIFEST_PATH
from evals.sender_land import sender_land_unknown

from ordnung.models import DocumentExtraction, ExtractedParty


def test_only_the_sender_s_land_is_taken_away() -> None:
    entry = next(e for e in load_manifest(MANIFEST_PATH) if e.split == "test" and e.authority_region)
    extraction = DocumentExtraction(
        kind="authority_letter",
        title="Bescheid",
        summary="A decision.",
        explanation="Object within a month.",
        sender=ExtractedParty(name="Stadt Musterstadt", kind="authority"),
        document_date="2026-03-02",
    )
    with_land = conditions.ordnung_rule_context(entry, extraction)
    with sender_land_unknown():
        without = conditions.ordnung_rule_context(entry, extraction)
    assert with_land.region == entry.authority_region and without.region is None
    assert without.recipient_region == with_land.recipient_region is not None  # the person's own Land stays
    assert dataclasses.replace(without, region=with_land.region) == with_land  # nothing else changes
    assert conditions.ordnung_rule_context(entry, extraction).region == entry.authority_region  # put back
