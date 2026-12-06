"""The final run's reads replayed with later code: ``presentation.json``'s ``rescored``.

A fix written after the final run can change what its recorded answers score. The final run itself stays as recorded
and decided (``presentation.json``'s ``final``, every number its analysis's); its reads replayed with a later version,
no model called, are results files of their own (``…-rescored.json``, role ``re-scored``: never the final run, never
held out, as the fix was made after its results were known). This module scores them with the pre-registered
analysis's own functions (:func:`evals.analysis.multi_read` over the primary split's reads, :func:`~evals.analysis.
single_read` for each secondary split's), so the means, intervals and late-or-missed counts are computed as the
final run's were; it takes no decision from them.

It holds a replay only when one day's re-scored files replay every read the final analysis read, each once.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from evals.present import PresentError

#: The rates and means kept from the analysis, as the final run's section keeps them.
RATE_FIELDS = ("k", "n", "value", "ci")
MEAN_FIELDS = ("value", "ci", "method")
#: The final analysis's input roles that are reads of the final run.
READ_ROLES = ("primary", "secondary")

Found = Mapping[str, tuple[str, str, Mapping[str, Any]]]


def _rate(value: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value[key] for key in RATE_FIELDS}


def _replays(found: Found, wanted: set[tuple[str, int]]) -> tuple[str, dict[tuple[str, int], str]] | None:
    """The newest day whose re-scored runs replay every read in ``wanted``, and its file for each; ``None`` when no
    day does. Two files of one day for one read are refused."""
    days: dict[str, dict[tuple[str, int], list[str]]] = {}
    for name, (kind, role, data) in found.items():
        meta = data.get("meta") or {}
        if kind != "run" or role != "re-scored" or meta.get("backend") != "replay":
            continue
        key = (str(meta.get("split")), int(meta.get("repeat") or 1))
        if key in wanted:
            days.setdefault(str(meta.get("date")), {}).setdefault(key, []).append(name)
    for day in sorted(days, reverse=True):
        by_read = days[day]
        if set(by_read) != wanted:
            continue
        twice = sorted(name for names in by_read.values() if len(names) > 1 for name in names)
        if twice:
            raise PresentError(f"{', '.join(twice)}: two re-scorings of one final read on {day}")
        return day, {key: names[0] for key, names in by_read.items()}
    return None


def section(results_dir: Path, found: Found, final: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """``presentation.json``'s ``rescored``: ``None`` without a final run or without one day's replay of each of its
    reads; else the replay scored as the final run's reads were (see the module's docstring)."""
    if final is None:
        return None
    inputs = [row for row in final["inputs"] if row.get("role") in READ_ROLES]
    wanted = {(str(row["split"]), int(row.get("repeat") or 1)) for row in inputs}
    chosen = _replays(found, wanted)
    if chosen is None:
        return None
    day, files = chosen
    from evals import analysis

    root = results_dir.parent.parent
    prereg = analysis.parse_prereg(json.loads((root / final["prereg"]["file"]).read_text(encoding="utf-8")))
    split = str(final["split"])
    repeats = sorted(repeat for name, repeat in files if name == split)
    reads = [analysis.read_run(results_dir / files[(split, repeat)]) for repeat in repeats]
    primary = json.loads(analysis.render(analysis.multi_read(reads, prereg)))
    conditions = list(final["conditions"])
    secondary: dict[str, Any] = {}
    for other in sorted({name for name, _ in files if name != split}):
        (repeat,) = [r for name, r in files if name == other]
        body = json.loads(
            analysis.render(
                analysis.single_read(
                    [analysis.read_run(results_dir / files[(other, repeat)])], prereg.settings, paired=False
                )
            )
        )
        secondary[other] = {
            "items": body["items"],
            "letters": body["letters"],
            "conditions": {
                c: {key: _rate(body["conditions"][c][key]) for key in ("exact", "harmful")}
                for c in conditions
            },
        }
    commits = sorted({str((found[name][2].get("meta") or {}).get("commit")) for name in files.values()})
    return {
        "date": day,
        "commits": commits,
        "files": sorted(files.values()),
        "split": split,
        "reads": repeats,
        "items": primary["items"],
        "letters": primary["letters"],
        "clusters": primary["clusters"],
        "conditions": {
            c: {
                **{
                    key: {field: primary["conditions"][c][key][field] for field in MEAN_FIELDS}
                    for key in ("mean_accuracy", "mean_harmful")
                },
                **{
                    key: [_rate(rate) for rate in primary["conditions"][c][key]]
                    for key in ("exact_per_read", "harmful_per_read")
                },
            }
            for c in conditions
        },
        "secondary": secondary,
    }
