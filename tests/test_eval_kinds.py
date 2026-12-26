"""The benchmark's document kinds are the product's (``ordnung.models.DOCUMENT_KINDS``, SPEC §17).

The generator keeps its own copy of the vocabulary (``evals/gen/common.py``), because it must not import the product,
and ``tests/test_eval_dataset.py`` checks the labels against that copy, so it runs where the product is not installed.
This module holds the copy to the product's list; with ``test_truth_schema`` there, every label's kind is one the
product knows.
"""

from __future__ import annotations

import re

from evals.conditions import load_prompt
from evals.gen import common

from ordnung.llm import prompts
from ordnung.models import DOCUMENT_KINDS


def test_the_generator_s_kinds_are_the_product_s() -> None:
    assert common.DOCUMENT_KINDS == set(DOCUMENT_KINDS)


def _kind_rule(body: str) -> str:
    """A prompt's bullet for the letter's ``kind`` (from "- `kind`" up to the next bullet), its words only."""
    match = re.search(r"^- `kind`.*?(?=^- |\Z)", body, re.MULTILINE | re.DOTALL)
    assert match is not None, "no rule for `kind`"
    return " ".join(match.group(0).split())


def test_every_condition_is_told_what_each_kind_of_letter_is_in_the_same_words() -> None:
    """The benchmark scores the letter's kind for every condition, so the baselines read the definitions the app's
    reading reads (a Jobcenter's bill is social_insurance, a garage's lease offer rent_lease), word for word; the
    rules-text and the tool condition send the same system prompt with their note after it."""
    prompts.load.cache_clear()
    _, app = prompts.load("extract_system")
    _, baseline = load_prompt("llm_only_system")
    definitions = _kind_rule(app).split(":", 1)[1]  # after "what the letter is:"
    assert _kind_rule(baseline).endswith(definitions)
    assert set(re.findall(r"`(\w+)`", _kind_rule(baseline))) - {"kind"} == set(DOCUMENT_KINDS)
