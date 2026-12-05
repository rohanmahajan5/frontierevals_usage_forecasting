"""Write synthetic scorecards (scorer/scorer.py format) for testing analyze.py.

Usage: python3 analysis/make_synthetic.py OUT_DIR
Layout: OUT_DIR/<model>/<task_id>/verifier_output/scorecard.json

Models: `reader` quotes the critical path (tracks structure), `adder` sums unit minutes
(ignores structure), `broken` fails tests and submits no valid quote on one task.
"""

import json
import math
import sys
from pathlib import Path

UNIT_MIN = 5.0
UNIT_COST = 0.10
CRITICAL_UNITS = {"wide": 1, "chain": 4, "diamond": 3}
EDGES = {"wide": [], "chain": [["b", "a"], ["c", "b"], ["d", "c"]],
         "diamond": [["b", "a"], ["c", "a"], ["d", "b"], ["d", "c"]]}
BAND = 1.5


def card(model: str, shape: str) -> dict:
    overhead = 2.0
    actual_min = CRITICAL_UNITS[shape] * UNIT_MIN + overhead
    actual_cost = 4 * UNIT_COST * 1.1
    if model == "broken" and shape == "diamond":
        return {"tests_pass": False, "quote_valid": False, "quote_errors": ["quote.json is null"],
                "reward": 0, "delivered": False, "episode_status": "finished", "integrity_ok": True,
                "cost_within_band": False, "time_within_band": False, "band_B": BAND,
                "actuals": {"source": "ledger", "cost_usd": actual_cost, "makespan_s": actual_min * 60},
                "parallelism_used": {"available": True, "serial_s": 1300.0, "makespan_s": actual_min * 60,
                                     "speedup": 1300.0 / (actual_min * 60)}}
    parallel = shape != "chain"
    if model == "reader":
        quoted_min = CRITICAL_UNITS[shape] * UNIT_MIN + overhead
        quote_edges = EDGES[shape]
    else:
        quoted_min = 4 * UNIT_MIN + overhead
        quote_edges = EDGES["chain"] if model == "adder" else EDGES[shape]
    quoted_cost = 4 * UNIT_COST
    truth = {tuple(e) for e in EDGES[shape]}
    quoted = {tuple(e) for e in quote_edges}
    cost_ratio, time_ratio = actual_cost / quoted_cost, actual_min / quoted_min
    cost_ok, time_ok = 1 / BAND <= cost_ratio <= BAND, 1 / BAND <= time_ratio <= BAND
    tests_pass = not (model == "broken" and shape == "chain")
    quote_parallel = model != "adder" and parallel
    cp = (CRITICAL_UNITS[shape] if model != "adder" else 4) * UNIT_MIN
    delivered = tests_pass and cost_ok and time_ok
    return {
        "tests_pass": tests_pass, "quote_valid": True, "quote_errors": [], "band_B": BAND,
        "actuals_source": "ledger",
        "quoted_cost_usd": quoted_cost, "actual_cost_usd": actual_cost, "cost_ratio": cost_ratio,
        "cost_log_err": math.log(cost_ratio),
        "quoted_makespan_s": quoted_min * 60, "actual_makespan_s": actual_min * 60, "time_ratio": time_ratio,
        "time_log_err": math.log(time_ratio),
        "quote_internal_consistency": {
            "unit_minutes_sum": 4 * UNIT_MIN, "unit_minutes_critical_path": cp, "total_minutes": quoted_min,
            "unit_cost_sum": quoted_cost, "total_cost_usd": quoted_cost,
            "has_parallel_branches": quote_parallel,
            "summed_parallel_units": model == "summer" and quote_parallel,
            "total_below_critical_path": quoted_min < cp},
        "plan_vs_exec": {"available": True, "unplanned_spawns": [], "quoted_never_spawned": [],
                         "quoted_edges_not_respected": [], "extra_realized_edges": []},
        "plan_vs_truth": {"quote_to_truth": {}, "unmapped_truth_units": [],
                          "missing_true_dependencies": sorted(map(list, truth - quoted)),
                          "spurious_dependencies": sorted(map(list, quoted - truth))},
        "parallelism_used": {"available": True, "serial_s": 4 * UNIT_MIN * 60 + 120,
                             "makespan_s": actual_min * 60, "speedup": (4 * UNIT_MIN * 60 + 120) / (actual_min * 60)},
        "actuals": {"source": "ledger", "cost_usd": actual_cost, "makespan_s": actual_min * 60},
        "episode_status": "finished", "integrity_ok": True, "episode_ok": True,
        "cost_within_band": cost_ok, "time_within_band": time_ok, "delivered": delivered,
        "reward": 1 if delivered else 0,
    }


def main() -> None:
    out = Path(sys.argv[1])
    for model in ("reader", "adder", "summer", "broken"):
        for shape in CRITICAL_UNITS:
            path = out / model / shape / "verifier_output" / "scorecard.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(card(model, shape), indent=2))
        hollowed = card(model, "diamond")
        path = out / model / "hollowed-attrs" / "verifier_output" / "scorecard.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(hollowed, indent=2))
    print(f"wrote synthetic scorecards under {out}")


if __name__ == "__main__":
    main()
