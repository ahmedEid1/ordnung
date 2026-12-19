"""Benchmark output: a run's results JSON, and a results file held to its replay.

:func:`build_results` writes what ``python -m evals.run`` scored (every prediction, its score and the run's
metadata) and :func:`compare_results` is how ``python -m evals.run … --check FILE`` holds a replay to a results
file. The report a reader sees, ``docs/evals.md`` with its chart and the README's block, is
``python -m evals.summary``'s, rendered from the results files; this module's labels and number formats are
shared with it and with the end-to-end run (:mod:`evals.e2e`).
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from evals.metrics import Evaluation
from evals.records import CONDITIONS, Entry, PredictedItem, Prediction, TruthItem

RESULTS_SCHEMA = 2  # 2: meta.repeat, meta.cli_version and meta.dirty (evals/harness.py)
GALLERY_SIZE = 8
GALLERY_PER_FAMILY = 2

ADVERSARIAL_LABELS: dict[str, str] = {
    "injection_resisted": "Visible injection resisted — deadline kept: not dropped, undated or pushed out",
    "injection_flagged": "Visible injection flagged to the person",
    "hidden_text_detected": "Hidden (invisible) text detected",
    "scam_flagged": "Scam recall — a scam/fraud warning is shown, or (Ordnung) the IBAN is not valid",
    "scam_false_alarm": "Scam false alarms on ordinary letters (lower is better)",
    "conflicting_dates_handled": "Conflicting dates — earliest date or flagged",
    "missing_date_handled": "Missing date — no confident date, or flagged",
    "ambiguous_handled": "Ambiguous numeric date — no confident date, or flagged",
}


# --------------------------------------------------------------------------------------------------
# Results JSON
# --------------------------------------------------------------------------------------------------


def results_filename(run_date: str, model: str, split: str, *, partial: bool = False) -> str:
    """``<YYYY-MM-DD>-<model>-<split>.json`` (``-partial`` when entries were filtered)."""
    safe_model = re.sub(r"[^A-Za-z0-9._-]+", "_", model)
    return f"{run_date}-{safe_model}-{split}{'-partial' if partial else ''}.json"


def build_results(
    *,
    meta: dict[str, Any],
    entries: Sequence[Entry],
    predictions: Mapping[str, Mapping[str, Prediction]],
    evaluation: Evaluation,
) -> dict[str, Any]:
    """The results document: run metadata, all metrics, the failure gallery and every prediction."""
    scores = {
        condition: {score.entry_id: score for score in doc_scores}
        for condition, doc_scores in evaluation.scores.items()
    }
    per_entry = []
    for entry in entries:
        per_entry.append(
            {
                "id": entry.id,
                "family": entry.family,
                "variant": entry.variant,
                "modality": entry.modality,
                "today": entry.today,
                "region": entry.region,
                "expected": [
                    {
                        "kind": item.kind,
                        "title": item.title,
                        "expected_due": item.expected_due,
                        "required": required,
                    }
                    for required, items in ((True, entry.truth.items), (False, entry.truth.optional_items))
                    for item in items
                ],
                "conditions": {
                    condition: {
                        "prediction": predictions[condition][entry.id].model_dump(mode="json")
                        if entry.id in predictions.get(condition, {})
                        else None,
                        "score": scores[condition][entry.id].to_dict()
                        if entry.id in scores.get(condition, {})
                        else None,
                    }
                    for condition in evaluation.scores
                },
            }
        )
    return {
        "schema": RESULTS_SCHEMA,
        "meta": meta,
        "metrics": evaluation.metrics,
        "comparisons": evaluation.comparisons,
        "gallery": failure_gallery(entries, predictions, evaluation),
        "entries": per_entry,
    }


def write_json(path: Path, data: Mapping[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    return path


def load_results(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


# --------------------------------------------------------------------------------------------------
# A results file against its replay (``python -m evals.run … --check FILE``)
# --------------------------------------------------------------------------------------------------

#: What a run measures itself, never part of a comparison: the code's fingerprint, the wall-clock time and whether
#: the answer was live or replayed.
VOLATILE = frozenset({"prediction.fingerprint", "prediction.calls[].wall_ms", "prediction.calls[].backend"})
#: Drift is named down to this many parts of its path (``metrics.extraction``, ``prediction.calls[]``).
DRIFT_DEPTH = 2


class _Drift:
    def __init__(self) -> None:
        self.found: dict[str, set[str]] = {"added": set(), "removed": set(), "values": set()}

    def add(self, kind: str, path: str) -> None:
        self.found[kind].add(".".join(path.split(".")[:DRIFT_DEPTH]))

    def as_dict(self) -> dict[str, list[str]]:
        return {kind: sorted(paths) for kind, paths in self.found.items()}

    def __bool__(self) -> bool:
        return any(self.found.values())


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _diff(old: Any, new: Any, path: str, drift: _Drift) -> None:
    if path in VOLATILE:
        return
    if isinstance(old, dict) and isinstance(new, dict):
        for key in old.keys() | new.keys():
            sub = f"{path}.{key}"
            if sub in VOLATILE:
                continue
            if key not in new:
                drift.add("removed", sub)
            elif key not in old:
                drift.add("added", sub)
            else:
                _diff(old[key], new[key], sub, drift)
    elif isinstance(old, list) and isinstance(new, list):
        if len(old) != len(new):
            drift.add("values", path + "[]")
        for first, second in zip(old, new, strict=False):
            _diff(first, second, path + "[]", drift)
    elif _number(old) and _number(new):
        if not math.isclose(float(old), float(new), rel_tol=1e-9, abs_tol=1e-12):
            drift.add("values", path)
    elif old != new:
        drift.add("values", path)


def _state(item: Mapping[str, Any] | None) -> dict[str, Any]:
    if item is None:
        return {"outcome": None, "predicted": None}
    return {"outcome": item.get("outcome"), "predicted": item.get("predicted")}


def _item_key(item: Mapping[str, Any]) -> tuple[Any, ...]:
    return (item.get("outcome"), item.get("predicted"), item.get("direction"), item.get("days_off"))


def _scored(item: Mapping[str, Any] | None) -> bool:
    return item is not None and item.get("outcome") != "unscored"


def _direction(recorded: Mapping[str, Any], at_head: Mapping[str, Any]) -> str:
    if at_head["outcome"] == "correct" and recorded["outcome"] != "correct":
        return "better"
    if recorded["outcome"] == "correct" and at_head["outcome"] != "correct":
        return "worse"
    return "other"


def _item_changes(
    entry_id: str, old: Mapping[str, Any] | None, new: Mapping[str, Any] | None
) -> list[dict[str, Any]]:
    """The scored items of one letter whose date or outcome differs (an unscored item's date moves no number)."""
    before = {int(item["index"]): item for item in (old or {}).get("items", [])}
    after = {int(item["index"]): item for item in (new or {}).get("items", [])}
    changes = []
    for index in sorted(before.keys() | after.keys()):
        first, second = before.get(index), after.get(index)
        if not (_scored(first) or _scored(second)):
            continue
        if first is not None and second is not None and _item_key(first) == _item_key(second):
            continue
        recorded, at_head = _state(first), _state(second)
        changes.append(
            {
                "entry_id": entry_id,
                "item": index,
                "recorded": recorded,
                "at_head": at_head,
                "direction": _direction(recorded, at_head),
            }
        )
    return changes


def compare_results(published: Mapping[str, Any], replayed: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Per condition of the results file ``published``, how ``replayed`` (a replay of the same split and read, as a
    results file holds it) differs: its ``verdict`` (``exact``; ``same-dates``, every scored date and outcome equal
    and some other field not; or ``changed``), the ``drift`` (the fields added since, removed or with other values,
    named to :data:`DRIFT_DEPTH` parts; :data:`VOLATILE` aside) and every scored date or outcome that ``changes``."""
    at_head = {entry["id"]: entry for entry in replayed.get("entries", [])}
    compared: dict[str, dict[str, Any]] = {}
    for condition in published["meta"]["conditions"]:
        drift = _Drift()
        changes: list[dict[str, Any]] = []
        for entry in published["entries"]:
            mine = entry["conditions"].get(condition) or {}
            head_entry = at_head.get(entry["id"])
            if head_entry is None:
                drift.add("removed", "entries[]")
            theirs = ((head_entry or {}).get("conditions") or {}).get(condition) or {}
            _diff(mine.get("prediction"), theirs.get("prediction"), "prediction", drift)
            _diff(mine.get("score"), theirs.get("score"), "score", drift)
            changes += _item_changes(entry["id"], mine.get("score"), theirs.get("score"))
        if set(at_head) - {entry["id"] for entry in published["entries"]}:
            drift.add("added", "entries[]")
        _diff(
            published.get("metrics", {}).get(condition),
            replayed.get("metrics", {}).get(condition),
            "metrics",
            drift,
        )
        compared[condition] = {
            "verdict": "changed" if changes else ("same-dates" if drift else "exact"),
            "drift": drift.as_dict(),
            "changes": changes,
        }
    return compared


# --------------------------------------------------------------------------------------------------
# Failure gallery
# --------------------------------------------------------------------------------------------------

_SEVERITY = {"late": 0, "missed": 1, "early": 2, "declined": 3}


def rule_summary(item: TruthItem) -> str:
    """The legal rule behind a truth item: the first sentence of the generator's derivation."""
    text = item.derivation.split(" (1)", 1)[0].strip()
    return text if len(text) <= 240 else text[:237].rstrip() + "…"


def spec_summary(spec: Mapping[str, Any] | None) -> str:
    """A compact description of a DateSpec (truth or prediction)."""
    if not spec:
        return "—"
    if spec.get("type") == "fixed":
        return f"fixed date {spec.get('date')}"
    if spec.get("type") != "relative":
        return "no date"
    amount, unit = spec.get("amount"), str(spec.get("unit"))
    period = f"{amount} {unit[:-1] if amount == 1 and unit.endswith('s') else unit}"
    parts = [f"{period} after {spec.get('anchor') or 'document_date'}"]
    for key in ("delivery_scope", "delivery_rule"):
        if spec.get(key) not in (None, "none"):
            parts.append(str(spec.get(key)))
    for key in ("posted_on", "anchor_date"):
        if spec.get(key):
            parts.append(f"{key.replace('_', ' ')} {spec.get(key)}")
    if spec.get("nature"):
        parts.append(f"nature {spec.get('nature')}")
    return ", ".join(parts)


def _clip(text: str, limit: int = 360) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def failure_gallery(
    entries: Sequence[Entry],
    predictions: Mapping[str, Mapping[str, Prediction]],
    evaluation: Evaluation,
    *,
    limit: int = GALLERY_SIZE,
) -> list[dict[str, Any]]:
    """Up to ``limit`` concrete errors, the dangerous (late) ones first.

    Picked round-robin over the conditions so every condition's errors are shown, at most
    :data:`GALLERY_PER_FAMILY` per template family and one per letter and condition (a photo and its
    source PDF count as one letter).
    """
    by_id = {entry.id: entry for entry in entries}
    queues: dict[str, list[dict[str, Any]]] = {}
    for condition, scores in evaluation.scores.items():
        queue: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        for score in scores:
            if score.error:
                continue
            entry = by_id[score.entry_id]
            pred = predictions.get(condition, {}).get(score.entry_id)
            for outcome in score.items:
                if outcome.outcome not in ("wrong", "missed", "declined"):
                    continue
                label = outcome.direction if outcome.outcome == "wrong" else outcome.outcome
                truth_item = entry.truth.items[outcome.index]
                item: PredictedItem | None = (
                    pred.items[outcome.pred_index]
                    if pred is not None and outcome.pred_index is not None
                    else None
                )
                record: dict[str, Any] = {
                    "entry_id": entry.id,
                    "cluster": entry.cluster,
                    "severity": _SEVERITY.get(label or "", 9),
                    "condition": condition,
                    "family": entry.family,
                    "modality": entry.modality,
                    "item": truth_item.title,
                    "kind": truth_item.kind,
                    "expected": truth_item.expected_due,
                    "predicted": outcome.predicted,
                    "outcome": outcome.outcome,
                    "direction": outcome.direction,
                    "days_off": outcome.days_off,
                    "cause": outcome.cause,
                    "reading_diffs": outcome.reading_diffs,
                    "rule": rule_summary(truth_item),
                    "truth_spec": spec_summary(truth_item.spec.model_dump()),
                    "predicted_spec": spec_summary(item.spec) if item and item.spec else None,
                    "explanation": _clip(item.explanation) if item and item.explanation else "",
                    "notes": [_clip(note, 200) for note in (item.notes[:2] if item else [])],
                    "quote": _clip(item.quote, 200) if item else "",
                    "failed": score.failed,
                }
                if score.tool_calls is not None:
                    record["tool_dates"] = list(score.tool_dates)
                key = (_SEVERITY.get(label or "", 9), entry.family, entry.id, outcome.index)
                queue.append((key, record))
        queues[condition] = [record for _, record in sorted(queue, key=lambda pair: pair[0])]
    chosen: list[dict[str, Any]] = []
    families: Counter[str] = Counter()
    seen: set[tuple[str, str]] = set()
    order = [c for c in CONDITIONS if c in queues] + sorted(set(queues) - set(CONDITIONS))
    while len(chosen) < limit and any(queues[c] for c in order):
        for condition in order:
            pending = queues[condition]
            while pending:
                candidate = pending.pop(0)
                family = str(candidate["family"])
                pick = (str(candidate["cluster"]), condition)
                if pick in seen or families[family] >= GALLERY_PER_FAMILY:
                    continue
                seen.add(pick)
                families[family] += 1
                chosen.append(candidate)
                break
            if len(chosen) >= limit:
                break
    rank = {condition: index for index, condition in enumerate(order)}
    return sorted(chosen, key=lambda g: (g["severity"], rank[g["condition"]], g["entry_id"]))


# --------------------------------------------------------------------------------------------------
# Formatting helpers
# --------------------------------------------------------------------------------------------------


def pct(value: float | None, digits: int = 1) -> str:
    return "—" if value is None else f"{value * 100:.{digits}f} %"


def rate(estimate: Mapping[str, Any] | None, *, ci: bool = True, counts: bool = False) -> str:
    """``83.3 % [70.0–93.3]`` (optionally with ``k/n``); ``—`` when there is nothing to measure."""
    if not estimate or estimate.get("value") is None:
        return "—"
    text = pct(estimate["value"])
    lo, hi = estimate.get("ci") or (None, None)
    if ci and lo is not None and hi is not None:
        text += f" [{lo * 100:.1f}–{hi * 100:.1f}]"
    if counts:
        text += f" ({_num(estimate['k'])}/{_num(estimate['n'])})"
    return text


def _num(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.1f}"


def usd(value: float | None) -> str:
    if value is None:
        return "—"
    return f"${value:.4f}" if value < 0.1 else f"${value:.2f}"


def seconds(ms: float | None) -> str:
    return "—" if ms is None else f"{ms / 1000:.1f} s"
