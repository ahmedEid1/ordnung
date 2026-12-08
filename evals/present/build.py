"""The committed outputs: rendered from the results files, written (``--write``) or compared (``--check``).

This module needs the project's environment (:mod:`evals.report` renders the history page's earlier runs, and
:mod:`evals.present.model` reads the results files); the report page (:mod:`evals.present.site`) does not.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from evals.present import BEGIN, END, REPLAY_BEGIN, REPLAY_END, ROOT, PresentError, charts, model, text

README = "README.md"
REPORT = "docs/evals.md"
HISTORY = "docs/evals-history.md"
PRESENTATION = "evals/present/presentation.json"
ASSETS = "docs/assets"
#: Every file ``--write`` writes and ``--check`` compares, relative to the repository's root, while there is no final
#: run (:func:`output_paths` adds the final run's charts once there is).
OUTPUT_PATHS = (
    PRESENTATION,
    README,
    REPORT,
    HISTORY,
    *(f"{ASSETS}/eval-{name}-{theme}.svg" for name in charts.COMMITTED for theme in ("light", "dark")),
)
#: The results files ``docs/evals.md`` was rendered from up to 0.3.0 (``python -m evals.report``'s arguments): the
#: history page keeps that page as it was, from the same files.
HISTORY_INPUTS: dict[str, str | list[str]] = {
    "runs": ["2026-09-25-sonnet-test.json"],
    "rescored": "2026-09-25-sonnet-test-rescored.json",
    "prompt_runs": ["2026-09-30-claude-sonnet-5-test.json", "2026-09-30-claude-sonnet-5-dev.json"],
    "holdout_run": "2026-09-30-claude-sonnet-5-holdout.json",
    "holdout_rescored": "2026-09-30-claude-sonnet-5-holdout-rescored.json",
    "holdout2_run": "2026-10-01-claude-sonnet-5-holdout2.json",
    "holdout2_rescored": "2026-10-06-claude-sonnet-5-holdout2-rescored.json",
    "holdout3_run": "2026-10-06-claude-sonnet-5-holdout3.json",
    "without_land": "2026-10-08-claude-sonnet-5-without-land.json",
}


def output_paths(doc: Mapping[str, Any]) -> tuple[str, ...]:
    """Every file ``--write`` writes for ``doc`` and ``--check`` compares: :data:`OUTPUT_PATHS`, and the final run's
    charts once ``presentation.json`` holds it."""
    return (
        PRESENTATION,
        README,
        REPORT,
        HISTORY,
        *(
            f"{ASSETS}/eval-{name}-{theme}.svg"
            for name in charts.committed(doc)
            for theme in ("light", "dark")
        ),
    )


def legacy_page(results_dir: Path) -> str:
    """The page ``docs/evals.md`` was until 0.3.0, rendered by ``evals.report`` from its results files."""
    from evals import (
        report,
    )  # the project's environment: evals.report reads the scorer and the app's scam rule

    loaded: dict[str, Any] = {
        key: [report.load_results(results_dir / name) for name in value]
        if isinstance(value, list)
        else report.load_results(results_dir / value)
        for key, value in HISTORY_INPUTS.items()
    }
    prompt_note = next(
        (run["meta"]["prompt_note"] for run in loaded["prompt_runs"] if run["meta"].get("prompt_note")), None
    )
    runs = loaded.pop("runs")
    return report.render_markdown(runs, prompt_note=prompt_note, **loaded)


def splice(readme: str, block: str, begin: str = BEGIN, end: str = END) -> str:
    """``readme`` with the text from ``begin`` to ``end`` (:data:`BEGIN` and :data:`END` by default) replaced by
    ``block`` (markers included)."""
    if readme.count(begin) != 1 or readme.count(end) != 1 or readme.index(begin) > readme.index(end):
        raise PresentError(f"README.md needs one {begin} line and one {end} line after it")
    before, rest = readme.split(begin, 1)
    _, after = rest.split(end, 1)
    return before + block.removesuffix("\n") + after


def _readme(doc: Mapping[str, Any], readme: str) -> str:
    """``readme`` with its generated block and, when it has their markers or the replay is there to say, its note on
    the final run's answers replayed with later code (:func:`evals.present.text.readme_replay`)."""
    readme = splice(readme, text.readme_block(doc))
    if REPLAY_BEGIN in readme or REPLAY_END in readme or doc.get("rescored") is not None:
        readme = splice(readme, text.readme_replay(doc), REPLAY_BEGIN, REPLAY_END)
    return readme


def render(doc: Mapping[str, Any], readme: str, legacy: str) -> dict[str, str]:
    """Every output of ``doc``: ``{path from the root: text}``."""
    outputs = {
        PRESENTATION: model.dumps(doc),
        README: _readme(doc, readme),
        REPORT: text.report(doc),
        HISTORY: text.history(doc, legacy),
    }
    for name in charts.committed(doc):
        for theme in ("light", "dark"):
            outputs[f"{ASSETS}/eval-{name}-{theme}.svg"] = charts.svg(name, doc, theme)
    if doc.get("final") is not None:
        _final_problems(doc, outputs)
    return outputs


def _final_problems(doc: Mapping[str, Any], outputs: Mapping[str, str]) -> None:
    """The final run's pages say its registered sentences as registered, or nothing is written: docs/evals.md's final
    section every page sentence (:func:`evals.present.final.page_problems`), and the README's block the README
    sentences of :data:`evals.present.text.README_SLOTS` as rendered, in registered order, with nothing about the run
    beside them but the registered leads and link line (:func:`readme_problems`). Every 0.4.x release's README said
    every README sentence in the registered layout, chart included (the pledge ``tests/test_preregistration.py``
    holds), and so did 0.5.0's."""
    from evals.present import final

    shown = doc["final"]
    problems = readme_problems(outputs[README], doc) + final.page_problems(
        outputs[REPORT], [sentence["text"] for sentence in shown["sentences"]["page"]]
    )
    if problems:
        raise PresentError(f"the final run's pages are not its registered sentences: {'; '.join(problems)}")


def readme_problems(readme: str, doc: Mapping[str, Any]) -> list[str]:
    """What keeps the README's generated block from saying exactly the final run's rendered README sentences of
    :data:`~evals.present.text.README_SLOTS` (each slot the pre-registration names there, the headline, the model with
    the rules pasted in, the agent, late or missed dates with their tests and S-conv among them), in registered order,
    beside only the registered leads and the registered link line; empty when nothing does. Whitespace is not
    compared."""
    from evals.present import final

    shown = doc["final"]
    layout = shown["layout"]["readme_layout"]
    if readme.count(BEGIN) != 1 or readme.count(END) != 1:
        return ["the README has no generated evaluation block"]
    block = final.normalised(readme.split(BEGIN, 1)[1].split(END, 1)[0])
    slots = {sentence["slot"] for sentence in shown["sentences"]["readme"]}
    missing = sorted(set(text.README_SLOTS) - slots)
    if missing:
        return [f"the final run has no README sentence for {', '.join(missing)}"]
    said = [final.normalised(sentence["text"]) for sentence in text.readme_sentences(doc)]
    leads = [
        item["lead"]
        for item in layout["lines"]
        if item["lead"] and set(item["slots"]) & set(text.README_SLOTS)
    ]
    rest = words = block
    for piece in said:
        if piece not in rest:
            return [f"the block does not say, in registered order, {piece!r}"]
        rest = rest.split(piece, 1)[1]
    for piece in [*said, *(final.normalised(lead) for lead in leads), final.normalised(layout["link"])]:
        words = words.replace(piece, " ", 1)
    left = words.replace("<br>", " ").split()
    if left:
        return [f"the block says more about the run than its registered sentences: {' '.join(left)!r}"]
    return []


def outputs(root: Path = ROOT, results_dir: Path | None = None) -> dict[str, str]:
    """What ``--write`` writes under ``root``, rendered from ``results_dir`` (``root``'s own by default)."""
    results = results_dir or root / "evals" / "results"
    readme = root / README
    if not readme.is_file():
        raise PresentError(f"{readme} is missing")
    return render(model.build(results), readme.read_text(encoding="utf-8"), legacy_page(results))


def write(root: Path = ROOT, results_dir: Path | None = None) -> list[str]:
    """Write every output that differs; returns their paths."""
    written = []
    for relative, content in outputs(root, results_dir).items():
        path = root / relative
        if not _same(path, content):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            written.append(relative)
    return written


def _same(path: Path, content: str) -> bool:
    """Whether ``path`` holds ``content`` (a file that is missing or not UTF-8 any more does not)."""
    try:
        return path.is_file() and path.read_text(encoding="utf-8") == content
    except UnicodeDecodeError:
        return False


def _stale(root: Path, rendered: Iterable[str]) -> list[str]:
    """Evaluation charts in ``docs/assets`` that nothing renders any more (``rendered``: what this render writes)."""
    assets = root / ASSETS
    if not assets.is_dir():
        return []
    expected = {Path(path).name for path in rendered if path.startswith(ASSETS)}
    return sorted(f"{ASSETS}/{path.name}" for path in assets.glob("eval-*") if path.name not in expected)


def check(root: Path = ROOT, results_dir: Path | None = None) -> list[str]:
    """The outputs under ``root`` that differ from a fresh render, are missing, or are left over."""
    differ = []
    rendered = outputs(root, results_dir)
    for relative, content in rendered.items():
        path = root / relative
        if not _same(path, content):
            differ.append(relative)
    return differ + _stale(root, rendered)
