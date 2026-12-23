"""The sender's-Land hook of the replays: :func:`sender_land_unknown` is a context manager that takes the sender's
Land away from the Ordnung condition's rules engine while a replay runs, as in the app until the person sets it for
that sender. The end-to-end run (:func:`evals.e2e.harness.benchmark_dates`) takes its parity reference from it."""

from __future__ import annotations

import contextlib
import dataclasses
from collections.abc import Iterator, Sequence

from evals import conditions
from evals.records import Entry
from ordnung.models import DocumentExtraction, Page
from ordnung.rules import RuleContext


@contextlib.contextmanager
def sender_land_unknown() -> Iterator[None]:
    """Within the block, the Ordnung condition's rules engine never learns the sender's Land."""
    original = conditions.ordnung_rule_context

    def unknown(entry: Entry, extraction: DocumentExtraction, pages: Sequence[Page] = ()) -> RuleContext:
        return dataclasses.replace(original(entry, extraction, pages), region=None)

    conditions.ordnung_rule_context = unknown
    try:
        yield
    finally:
        conditions.ordnung_rule_context = original
