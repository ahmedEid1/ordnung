"""holdout3 was recorded once, on the code frozen for it (2026-10-06); the code has changed since. Replayed on the
current code, its one recording must give the Ordnung path the same prediction for every letter but five: the Länder
delivery rules lower the confidence on municipal_decision-I1 and -J1, the deadline the law adds (the § 692 ZPO
objection period) is filed for the fake payment order adversarial-scam-2 and its photo, and tax_assessment-J1's
deadline, its date unchanged, is now explained from the posting day the letter states. So the holdout3 row of
docs/evals.md § 3 still describes what the app does. Replay only: no model call, nothing written to
``evals/results``."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest
from evals import run as eval_run

ROOT = Path(__file__).resolve().parents[1]

RECORDING = ROOT / "evals" / "results" / "2026-10-06-claude-sonnet-5-holdout3.json"
#: Fields of a prediction that describe the run, not the answer: the calls' timings and backend, the code's fingerprint.
VOLATILE = ("calls", "fingerprint")

pytestmark = pytest.mark.slow


def _ordnung_predictions(results: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for entry in results["entries"]:
        prediction = dict(entry["conditions"]["ordnung"]["prediction"])
        for field in VOLATILE:
            prediction.pop(field, None)
        out[entry["id"]] = prediction
    return out


def test_holdout3_s_recording_gives_the_same_predictions_on_the_current_code(tmp_path: Path) -> None:
    out = tmp_path / "replayed"
    code = eval_run.run_cli(
        [
            "--split", "holdout3", "--model", "claude-sonnet-5", "--conditions", "ordnung", "--no-docs",
            "--no-resume", "--results-dir", str(out), "--quiet",
        ]
    )  # fmt: skip
    assert code == 0
    replayed = json.loads(next(out.glob("*-holdout3.json")).read_text(encoding="utf-8"))
    recorded = json.loads(RECORDING.read_text(encoding="utf-8"))
    after_metrics, before_metrics = dict(replayed["metrics"]["ordnung"]), dict(recorded["metrics"]["ordnung"])
    # the recording added its costs up in the order the letters finished (concurrent), before the totals used
    # math.fsum: equal up to rounding (a replay's totals are now the same in any order)
    after_cost, before_cost = after_metrics.pop("cost_usd"), before_metrics.pop("cost_usd")
    assert after_cost.keys() == before_cost.keys()
    assert all(math.isclose(after_cost[key], before_cost[key], rel_tol=1e-12) for key in before_cost)
    # how long the calls took describes the run, not the answers
    after_metrics.pop("latency_ms"), before_metrics.pop("latency_ms")
    # the deadlines the law adds, filed as the app files them and counted apart since ddfa037c: the recording has none
    assert after_metrics.pop("law_deadlines") == {"filed": 2, "unmatched": 2}
    assert after_metrics == before_metrics
    before, after = _ordnung_predictions(recorded), _ordnung_predictions(replayed)
    assert after.keys() == before.keys()
    changed = sorted(entry_id for entry_id in before if after[entry_id] != before[entry_id])
    # the Länder delivery rules checked on 4 Nov 2026 (docs/deadline-rules.md § 5): in Mecklenburg-Vorpommern (I1) and
    # Bavaria (J1) a matter begun before 2025 keeps the 3rd day, so the same date names the earlier deadline in a note,
    # one level less sure; nothing else of either reading moves
    delivery = ["holdout3-municipal_decision-I1", "holdout3-municipal_decision-J1"]
    # since ddfa037c the benchmark files the deadlines the law adds as the app does: the fake court payment order
    # (scam-2, and its photo, which the app sets aside as a scam) gets the objection period the law gives one
    law_added = ["holdout3-adversarial-scam-2", "holdout3-adversarial-scam-2-photo"]
    # and a posting day the letter states is counted from: tax_assessment-J1's, two days after its date, gives the
    # same deadline (Easter Monday moves both deemed deliveries to 30 March), now explained from that day
    posting_day = ["holdout3-tax_assessment-J1"]
    assert changed == sorted([*delivery, *law_added, *posting_day])
    for entry_id in law_added:
        was, now = before[entry_id], after[entry_id]
        assert {key: was[key] for key in was if key != "items"} == {
            key: now[key] for key in now if key != "items"
        }
        assert now["items"][: len(was["items"])] == was["items"]
        (added,) = now["items"][len(was["items"]) :]
        assert added["kind"] == "deadline" and "zpo_692" in added["rule_ids"], entry_id
    for entry_id in posting_day:
        was, now = before[entry_id], after[entry_id]
        assert {key: was[key] for key in was if key != "items"} == {
            key: now[key] for key in now if key != "items"
        }
        assert [item["due_date"] for item in now["items"]] == [item["due_date"] for item in was["items"]]
        moved = [
            sorted(key for key in old if old[key] != new[key])
            for old, new in zip(was["items"], now["items"], strict=True)
            if old != new
        ]
        assert moved == [["explanation", "notes"]], entry_id
    for entry_id in delivery:
        was, now = before[entry_id], after[entry_id]
        assert {key: was[key] for key in was if key != "items"} == {
            key: now[key] for key in now if key != "items"
        }
        moved = [
            (old["confidence"], new["confidence"], sorted(key for key in old if old[key] != new[key]))
            for old, new in zip(was["items"], now["items"], strict=True)
            if old != new
        ]
        assert moved == [("high", "medium", ["confidence", "notes", "rule_ids"])], entry_id
