"""Ordnung's deadline benchmark (SPEC § 17).

Four conditions read the same letters with the same model, the same per-letter "today" and the same
holiday region:

* ``ordnung`` — the real pipeline logic: transcribe (photos) → extract a ``DateSpec`` → verify the
  quotes against the page text → compute every date with the deterministic rules engine;
* ``llm_only`` — the model reads the letter and computes the final due dates itself, told to apply
  current German law;
* ``llm_rules_text`` — the same, with a verified summary of the relevant rules pasted into the prompt;
* ``llm_rules_tool`` — the ``llm_only`` prompt, and the model may call Ordnung's rules engine as MCP
  tools (``ordnung mcp --rules-only``): an agent with a calculator.

Modules: :mod:`evals.records` (manifest and prediction models), :mod:`evals.conditions` (the four
conditions), :mod:`evals.metrics` (matching, error taxonomy, bootstrap CIs — pure),
:mod:`evals.report` (a run's results JSON, and a results file held to its replay), :mod:`evals.run` (CLI:
``python -m evals.run``; :func:`evals.run.run_cli` for ``ordnung eval``) and :mod:`evals.summary` (what a reader
sees: the README block, ``docs/evals.md`` and its chart, from the protocol and the results files).

The evaluation's own modules: :mod:`evals.harness` (safe, repeated recording: ``--repeat``, ``--max-cost-usd``,
``--wait-on-limit``, the recorder lock and ``unlock``, the ledger, the request lock, the live smoke, and a recording's
day), :mod:`evals.splits` (the split registry), :mod:`evals.stats` (exact and clustered statistics),
:mod:`evals.sender_land` (Ordnung replayed without the sender's Land) and :mod:`evals.e2e` (a letter's file through
the real app to its reminder).
"""

from __future__ import annotations

__version__ = "1"
