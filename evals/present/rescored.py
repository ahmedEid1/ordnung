"""The final run's reads replayed with later code: ``presentation.json``'s ``rescored``.

A fix written after the final run can change what its recorded answers score. The final run itself stays as recorded
and decided (``presentation.json``'s ``final``, every number its analysis's); its reads replayed with a later version,
no model called, are results files of their own (``…-rescored.json``, role ``re-scored``: never the final run, never
held out, as the fix was made after its results were known). This module scores them with the pre-registered
analysis's own function (:func:`evals.analysis.final_analysis`, with the registered manifest's disputed conventions),
so the means, intervals, late-or-missed counts and S-conv sensitivity are computed as the final run's were; it takes
no decision from them. It also counts, per split and condition, the answers the replay changed and what the final run
had answered there: the other side of a disputed reading of the law (the manifest's ``convention_alternatives``), no
date, or a date neither reading gives; and why each changed, as INDEX.json declares it.

It holds a replay only when one day's re-scored files replay every read the final analysis read, each once, with
every condition and no filter; the replay names its day and its commit, so a newer day that replays only some of them,
passed over, never makes an older one read as newer than it is.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from evals.present import PresentError

#: The rates and means kept from the analysis, as the final run's section keeps them.
RATE_FIELDS = ("k", "n", "value", "ci")
MEAN_FIELDS = ("value", "ci", "method")
#: The final analysis's input roles that are reads of the final run.
READ_ROLES = ("primary", "secondary")

Found = Mapping[str, tuple[str, str, Mapping[str, Any]]]

#: Each replay's section, by its day, its files and the sha256 of every file it reads (``model.build`` runs many
#: times in one test session).
_CACHE: dict[tuple[str, ...], dict[str, Any]] = {}


def _rate(value: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value[key] for key in RATE_FIELDS}


def _whole(meta: Mapping[str, Any], conditions: Sequence[str]) -> bool:
    """Whether a re-scoring replays its whole read: every condition, no filter, not partial."""
    filters = meta.get("filters") or {}
    return (
        not meta.get("partial")
        and all(value is None for value in filters.values())
        and set(conditions) <= set(meta.get("conditions") or ())
    )


def _replays(
    found: Found, wanted: set[tuple[str, int]], conditions: Sequence[str]
) -> tuple[str, dict[tuple[str, int], str]] | None:
    """The newest day whose re-scored runs replay every read in ``wanted``, each whole (:func:`_whole`), and its
    file for each; ``None`` when no day does. A day that replays only some reads, or some of a read, is passed over
    (its files stay history rows); two files of one day for one read are refused."""
    days: dict[str, dict[tuple[str, int], list[str]]] = {}
    for name, (kind, role, data) in found.items():
        meta = data.get("meta") or {}
        if kind != "run" or role != "re-scored" or meta.get("backend") != "replay":
            continue
        key = (str(meta.get("split")), int(meta.get("repeat") or 1))
        if key in wanted and _whole(meta, conditions):
            days.setdefault(str(meta.get("date")), {}).setdefault(key, []).append(name)
    for day in sorted(days, reverse=True):
        by_read = days[day]
        twice = sorted(name for names in by_read.values() if len(names) > 1 for name in names)
        if twice:
            raise PresentError(f"{', '.join(twice)}: two re-scorings of one final read on {day}")
        if set(by_read) == wanted:
            return day, {key: names[0] for key, names in by_read.items()}
    return None


def _conventions(root: Path, results_dir: Path, final: Mapping[str, Any]) -> Any:
    """The disputed conventions' other dates, from the manifest the final analysis read (checked by its sha256)."""
    from evals import analysis

    source = json.loads((results_dir / final["source"]["file"]).read_text(encoding="utf-8"))
    manifest = ((source.get("meta") or {}).get("frozen_check") or {}).get("manifest") or {}
    if not manifest.get("file") or not manifest.get("sha256"):
        raise PresentError(
            f"{final['source']['file']}: names no manifest, so the replay has no disputed readings"
        )
    try:
        return analysis._conventions(analysis._manifest_entries(root / manifest["file"], manifest["sha256"]))
    except analysis.AnalysisError as exc:
        raise PresentError(f"the replay's disputed readings: {exc}") from exc


def _analysed(prereg_path: Path, results_dir: Path, names: Sequence[str], conventions: Any) -> dict[str, Any]:
    """The final analysis of the replay's files ``names``, rounded as its file is."""
    from evals import analysis

    prereg = analysis.parse_prereg(json.loads(prereg_path.read_text(encoding="utf-8")))
    try:
        body = analysis.final_analysis(
            prereg, [analysis.read_run(results_dir / name) for name in names], conventions=conventions
        )
    except (analysis.AnalysisError, KeyError, ValueError) as exc:
        raise PresentError(
            f"{', '.join(names)}: the replay cannot be scored as the final run was: {exc}"
        ) from exc
    rendered: dict[str, Any] = json.loads(analysis.render(body))
    return rendered


#: How :func:`_moved` sorts the answers a replay changed, by the date the final run had given the to-do the replay
#: scores: the label's date (``right_before``), the other side of a disputed reading (a date the manifest's
#: ``convention_alternatives`` gives), no date (missed or declined), or a date neither reading gives; how many of them
#: had been late as scored, how many the replay scores against another to-do of the letter than the final run did
#: (``repaired``), and how many are now exactly right.
MOVED_FIELDS = (
    "items",
    "answers",
    "right_before",
    "other_reading",
    "undated",
    "neither",
    "late",
    "repaired",
    "now_right",
)


def _declared(results_dir: Path) -> dict[tuple[str, str, str, int], list[Mapping[str, Any]]]:
    """The dates INDEX.json declares moved, by results file, condition, entry and item: what each file recorded, and
    why it moved (``because``); empty without an index."""
    index = results_dir / "INDEX.json"
    if not index.exists():
        return {}
    found: dict[tuple[str, str, str, int], list[Mapping[str, Any]]] = {}
    for row in json.loads(index.read_text(encoding="utf-8")).get("results") or []:
        for condition, block in (row.get("conditions") or {}).items():
            for change in block.get("changes") or ():
                if change.get("item") is None:  # a published count that moved, not an answer
                    continue
                key = (str(row["file"]), condition, str(change["entry_id"]), int(change["item"]))
                found.setdefault(key, []).append(change)
    return found


def _todos(
    path: Path, condition: str
) -> dict[tuple[str, int], tuple[int | None, list[Mapping[str, Any]], Any]]:
    """Per (entry, label item) of ``condition`` in a results file: the to-do of its prediction the scorer paired the
    label with (``pred_index``), the prediction's to-dos, and the label's date."""
    data = json.loads(path.read_text(encoding="utf-8"))
    found = {}
    for entry in data.get("entries") or ():
        block = (entry.get("conditions") or {}).get(condition) or {}
        todos = list(((block.get("prediction") or {}).get("items")) or ())
        for scored in (block.get("score") or {}).get("items") or ():
            found[(str(entry["id"]), int(scored["index"]))] = (
                scored.get("pred_index"),
                todos,
                scored.get("expected"),
            )
    return found


def _repaired(
    before: tuple[int | None, list[Mapping[str, Any]], Any],
    now: tuple[int | None, list[Mapping[str, Any]], Any],
) -> tuple[bool, str | None]:
    """Whether the replay pairs a label with another to-do of the letter than the final run did, one the final run's
    prediction has too (the same title and kind at the same place), and the date the final run gave that to-do."""
    (was, old, _), (index, new, _) = before, now
    if index is None or index == was or not (0 <= index < len(old) and index < len(new)):
        return False, None
    if any(old[index].get(field) != new[index].get(field) for field in ("title", "kind")):
        return False, None
    return True, old[index].get("due_date")


def _moved(
    results_dir: Path, final: Mapping[str, Any], files: Mapping[tuple[str, int], str], conventions: Any
) -> tuple[dict[str, dict[str, dict[str, int]]], dict[str, dict[str, list[dict[str, Any]]]]]:
    """Per split the final analysis read, per condition: the answers the replay changed (``answers``, over every
    read), on how many deadlines (``items``), what the final run had answered there (:data:`MOVED_FIELDS`), how many
    of them had been late as scored (``late``) and how many the replay now gets exactly right (``now_right``); and, for each
    condition with a changed answer, why, as INDEX.json declares it for the answer the final run's file recorded
    (``because``, ``None`` for an answer it declares nothing for), with the deadlines and answers of each reason."""
    from evals import analysis

    declared = _declared(results_dir)
    moved: dict[str, dict[str, dict[str, Any]]] = {}
    reasons: dict[str, dict[str, dict[str | None, dict[str, Any]]]] = {}
    for row in final["inputs"]:
        if row.get("role") not in READ_ROLES:
            continue
        split = str(row["split"])
        name = files[(split, int(row.get("repeat") or 1))]
        before, now = analysis.read_run(results_dir / row["file"]), analysis.read_run(results_dir / name)
        for condition in final["conditions"]:
            todos_before = todos_now = None
            counts = moved.setdefault(split, {}).setdefault(
                condition, {"keys": set(), **{field: 0 for field in MOVED_FIELDS if field != "items"}}
            )
            old = {(item.entry_id, item.index): item for item in before.items[condition]}
            new = {(item.entry_id, item.index): item for item in now.items[condition]}
            if set(old) != set(new):
                raise PresentError(f"{name}: does not replay the deadlines of {row['file']} ({condition})")
            for key, was in old.items():
                if (was.outcome, was.predicted) == (new[key].outcome, new[key].predicted):
                    continue
                counts["keys"].add(key)
                counts["answers"] += 1
                because = next(
                    (
                        str(change["because"])
                        for change in declared.get((str(row["file"]), condition, *key), ())
                        if (change.get("recorded") or {}).get("outcome") == was.outcome
                        and (change.get("recorded") or {}).get("predicted") == was.predicted
                    ),
                    None,
                )
                reason = (
                    reasons.setdefault(split, {})
                    .setdefault(condition, {})
                    .setdefault(because, {"keys": set(), "answers": 0})
                )
                reason["keys"].add(key)
                reason["answers"] += 1
                counts["now_right"] += new[key].outcome == "correct"
                counts["late"] += was.direction == "late"
                if todos_before is None or todos_now is None:
                    todos_before = _todos(results_dir / row["file"], condition)
                    todos_now = _todos(results_dir / name, condition)
                date, label = was.predicted, None
                if key in todos_before and key in todos_now:
                    label = todos_before[key][2]
                    repaired, earlier = _repaired(todos_before[key], todos_now[key])
                    if repaired:
                        counts["repaired"] += 1
                        date = earlier
                if (date is not None and date == label) if label is not None else was.outcome == "correct":
                    counts["right_before"] += 1
                elif date is None:
                    counts["undated"] += 1
                elif date in conventions.get(key, ()):
                    counts["other_reading"] += 1
                else:
                    counts["neither"] += 1
    return {
        split: {
            condition: {"items": len(counts.pop("keys")), **counts}
            for condition, counts in sorted(by_condition.items())
        }
        for split, by_condition in sorted(moved.items())
    }, {
        split: {
            condition: sorted(
                (
                    {"because": because, "items": len(reason["keys"]), "answers": reason["answers"]}
                    for because, reason in by_reason.items()
                ),
                key=lambda reason: (reason["because"] is None, -reason["items"], reason["because"] or ""),
            )
            for condition, by_reason in sorted(by_condition.items())
        }
        for split, by_condition in sorted(reasons.items())
    }


def section(results_dir: Path, found: Found, final: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """``presentation.json``'s ``rescored``: ``None`` without a final run or without one day's replay of each of its
    reads; else the replay scored as the final run's reads were (see the module's docstring)."""
    if final is None:
        return None
    conditions = list(final["conditions"])
    inputs = [row for row in final["inputs"] if row.get("role") in READ_ROLES]
    wanted = {(str(row["split"]), int(row.get("repeat") or 1)) for row in inputs}
    chosen = _replays(found, wanted, conditions)
    if chosen is None:
        return None
    day, files = chosen
    root = results_dir.parent.parent
    names = sorted(files.values())
    read = [
        *([results_dir / "INDEX.json"] if (results_dir / "INDEX.json").exists() else []),
        root / final["prereg"]["file"],
        results_dir / final["source"]["file"],
        *(results_dir / row["file"] for row in inputs),
        *(results_dir / name for name in names),
    ]
    key = (day, *names, *(hashlib.sha256(path.read_bytes()).hexdigest() for path in read))
    if key not in _CACHE:
        _CACHE[key] = _section(results_dir, found, final, day, files)
    return copy.deepcopy(_CACHE[key])


def _section(
    results_dir: Path, found: Found, final: Mapping[str, Any], day: str, files: Mapping[tuple[str, int], str]
) -> dict[str, Any]:
    root = results_dir.parent.parent
    conditions = list(final["conditions"])
    names = sorted(files.values())
    conventions = _conventions(root, results_dir, final)
    body = _analysed(root / final["prereg"]["file"], results_dir, names, conventions)
    primary, split = body["primary"], str(final["split"])
    secondary = {
        other: {
            "items": block["items"],
            "letters": block["letters"],
            "conditions": {
                c: {key: _rate(block["conditions"][c][key]) for key in ("exact", "harmful")}
                for c in conditions
            },
        }
        for other, block in sorted(body["secondary"].items())
        if "not_recorded" not in block
    }
    s_conv = (body["sensitivities"].get("s_conv") or {}).get("conditions") or {}
    moved, because = _moved(results_dir, final, files, conventions)
    for other, block in secondary.items():
        for c in conditions:
            block["conditions"][c]["moved"] = moved[other][c]
    commits = sorted({str((found[name][2].get("meta") or {}).get("commit")) for name in names})
    return {
        "date": day,
        "commits": commits,
        "files": names,
        "split": split,
        "reads": sorted(repeat for name, repeat in files if name == split),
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
                "s_conv": {
                    key: (s_conv.get(c) or {}).get(key) for key in ("exact_per_read", "mean_accuracy")
                },
                "moved": moved[split][c],
            }
            for c in conditions
        },
        "secondary": secondary,
        "because": because,
    }
