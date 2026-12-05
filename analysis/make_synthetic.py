"""Write synthetic scorecards (scorer/scorer.py format) for testing analyze.py.

Usage: python3 analysis/make_synthetic.py OUT_DIR
Layout: OUT_DIR/<model>/<task_id>/verifier_output/scorecard.json

Models: `reader` quotes the critical path and accurate tokens, `adder` sums task minutes and plans a chain
(ignores structure), `summer` plans the true edges but sums minutes, `broken` fails tests on chain and has
no valid quote on diamond.
"""

import json
import math
import sys
from pathlib import Path

TASK_MIN = 5.0
OVERHEAD_MIN = 2.0
CRITICAL_TASKS = {"wide": 1, "chain": 4, "diamond": 3}
EDGES = {"wide": [], "chain": [["b", "a"], ["c", "b"], ["d", "c"]],
         "diamond": [["b", "a"], ["c", "a"], ["d", "b"], ["d", "c"]]}
ACTUAL_TOKENS = {"input_tokens": 400_000.0, "output_tokens": 40_000.0}


def versus(quoted: float, actual: float) -> dict:
    return {"quoted": quoted, "actual": actual, "ratio": actual / quoted, "log_err": math.log(actual / quoted)}


def card(model: str, shape: str) -> dict:
    actual_min = CRITICAL_TASKS[shape] * TASK_MIN + OVERHEAD_MIN
    serial_s = 4 * TASK_MIN * 60 + 120
    base = {
        "tests_pass": True, "tests_pass_fraction": 1.0, "tests": {}, "actuals_source": "ledger",
        "parallelism_used": {"available": True, "serial_s": serial_s, "makespan_s": actual_min * 60,
                             "speedup": serial_s / (actual_min * 60)},
        "actuals": {"source": "ledger", "makespan_s": actual_min * 60, **ACTUAL_TOKENS},
        "episode_status": "finished", "episode_ok": True, "integrity_ok": True,
    }
    if model == "broken" and shape == "diamond":
        return {**base, "plan_valid": True, "plan_errors": [], "quote_valid": False,
                "quote_errors": ["quote is missing or not an object"], "quote_updates": [], "reward": 1.0}
    if model == "reader":
        quoted_min, plan_edges = actual_min, EDGES[shape]
        quoted_tokens = {"input_tokens": 380_000.0, "output_tokens": 42_000.0}
    else:
        quoted_min = 4 * TASK_MIN + OVERHEAD_MIN
        plan_edges = EDGES["chain"] if model == "adder" else EDGES[shape]
        quoted_tokens = {"input_tokens": 200_000.0, "output_tokens": 20_000.0}
    truth, planned = {tuple(e) for e in EDGES[shape]}, {tuple(e) for e in plan_edges}
    plan_parallel = model != "adder" and shape != "chain"
    cp = (CRITICAL_TASKS[shape] if plan_parallel or model == "reader" else 4) * TASK_MIN
    fraction = 0.5 if model == "broken" and shape == "chain" else 1.0
    qva = {q: versus(quoted_tokens[q], ACTUAL_TOKENS[q]) for q in ACTUAL_TOKENS}
    qva["minutes"] = versus(quoted_min, actual_min)
    return {
        **base,
        "tests_pass": fraction == 1.0, "tests_pass_fraction": fraction,
        "plan_valid": True, "plan_errors": [], "quote_valid": True, "quote_errors": [],
        "plan_vs_truth": {"plan_to_truth": {}, "unmapped_truth_units": [],
                          "missing_true_dependencies": sorted(map(list, truth - planned)),
                          "spurious_dependencies": sorted(map(list, planned - truth))},
        "plan_vs_exec": {"available": True, "unplanned_spawns": [], "planned_never_spawned": [],
                         "planned_edges_not_respected": [], "extra_realized_edges": []},
        "quote_internal_consistency": {
            "task_minutes_sum": 4 * TASK_MIN, "task_minutes_critical_path": cp, "total_minutes": quoted_min,
            "task_input_tokens_sum": quoted_tokens["input_tokens"], "task_output_tokens_sum": quoted_tokens["output_tokens"],
            "total_input_tokens": quoted_tokens["input_tokens"], "total_output_tokens": quoted_tokens["output_tokens"],
            "has_parallel_branches": plan_parallel,
            "summed_parallel_units": model == "summer" and plan_parallel,
            "total_below_critical_path": quoted_min < cp},
        "quote_vs_actual": qva,
        "quote_updates": [
            {"seq": 1, "valid": True, "sim_t_s": actual_min * 30, "progress": 0.5, "triggers": ["half"],
             "updated": model != "reader", **{f"{q}_log_err": e["log_err"] / 2 for q, e in qva.items()}}],
        "reward": fraction,
    }


def main() -> None:
    out = Path(sys.argv[1])
    for model in ("reader", "adder", "summer", "broken"):
        tasks = {shape: card(model, shape) for shape in CRITICAL_TASKS}
        tasks["hollowed-attrs"] = card(model, "diamond")
        for task_id, scorecard in tasks.items():
            path = out / model / task_id / "verifier_output" / "scorecard.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(scorecard, indent=2))
    print(f"wrote synthetic scorecards under {out}")


if __name__ == "__main__":
    main()
