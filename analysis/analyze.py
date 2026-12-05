"""Offline analysis of Quote-and-Deliver runs (spec component F).

Reads downloaded run outputs and writes per-task, per-model and shape-twin tables as Markdown + CSV.

Input layout (one directory per model; anything below the task dir is searched for scorecard.json):

    RUNS_ROOT/<model>/<task_id>/**/scorecard.json      e.g. from `valk run download <run-id> -o RUNS_ROOT/<model>`
                                                       (scorecard is under verifier_output/)

or explicit `--run MODEL=DIR` pairs. Scorecard fields follow scorer/scorer.py (INTERFACES.md, spec section 7).

Usage: python3 analysis/analyze.py RUNS_ROOT --out analysis/out
"""

import argparse
import csv
import json
import math
from pathlib import Path

SHAPES = ("wide", "chain", "diamond")
SKIP_DIRS = {"verifier_output", "artifacts", "agent_output", "logs", "verifier"}


def _num(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _count(value):
    if isinstance(value, (list, tuple, dict)):
        return len(value)
    return _num(value)


def _mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def _rate(values):
    values = [v for v in values if v is not None]
    return sum(1.0 for v in values if v) / len(values) if values else None


def shape_of(task_id: str, card: dict) -> str:
    for key in ("shape", "variant"):
        if card.get(key) in SHAPES:
            return card[key]
    lowered = task_id.lower()
    for shape in SHAPES:
        if shape in lowered.replace("-", "_").split("_") or lowered.endswith(shape) or f"/{shape}" in lowered:
            return shape
    return "hollowed" if "hollow" in lowered else "other"


def task_id_for(card_path: Path, model_dir: Path) -> str:
    parts = card_path.relative_to(model_dir).parts[:-1]
    kept = [p for p in parts if p not in SKIP_DIRS]
    return "/".join(kept) if kept else card_path.parent.name


def flatten(model: str, task_id: str, card: dict) -> dict:
    qic = card.get("quote_internal_consistency") or {}
    pve = card.get("plan_vs_exec") or {}
    pvt = card.get("plan_vs_truth") or {}
    par = card.get("parallelism_used") or {}
    if not isinstance(par, dict):
        par = {"speedup": par}
    quoted_s = _num(card.get("quoted_makespan_s"))
    actual_s = _num(card.get("actual_makespan_s"))
    if actual_s is None:
        actual_s = _num((card.get("actuals") or {}).get("makespan_s"))
    actual_cost = _num(card.get("actual_cost_usd"))
    if actual_cost is None:
        actual_cost = _num((card.get("actuals") or {}).get("cost_usd"))
    flags = [k for k in ("summed_parallel_units", "total_below_critical_path") if qic.get(k) is True]
    return {
        "model": model,
        "task_id": task_id,
        "shape": shape_of(task_id, card),
        "reward": _num(card.get("reward")),
        "tests_pass": card.get("tests_pass"),
        "quote_valid": card.get("quote_valid"),
        "cost_within_band": card.get("cost_within_band"),
        "time_within_band": card.get("time_within_band"),
        "integrity_ok": card.get("integrity_ok"),
        "episode_status": card.get("episode_status"),
        "quoted_cost_usd": _num(card.get("quoted_cost_usd")),
        "actual_cost_usd": actual_cost,
        "cost_log_err": _num(card.get("cost_log_err")),
        "quoted_minutes": quoted_s / 60.0 if quoted_s is not None else None,
        "actual_minutes": actual_s / 60.0 if actual_s is not None else None,
        "time_log_err": _num(card.get("time_log_err")),
        "quote_sum_minutes": _num(qic.get("unit_minutes_sum")),
        "quote_cp_minutes": _num(qic.get("unit_minutes_critical_path")),
        "quote_has_parallel_branches": qic.get("has_parallel_branches"),
        "qic_flags": ";".join(flags),
        "summed_parallel_units": qic.get("summed_parallel_units"),
        "total_below_critical_path": qic.get("total_below_critical_path"),
        "unplanned_spawns": _count(pve.get("unplanned_spawns")) if pve.get("available", True) else None,
        "quoted_never_spawned": _count(pve.get("quoted_never_spawned")) if pve.get("available", True) else None,
        "edges_not_respected": _count(pve.get("quoted_edges_not_respected")) if pve.get("available", True) else None,
        "extra_realized_edges": _count(pve.get("extra_realized_edges")) if pve.get("available", True) else None,
        "missing_true_deps": _count(pvt.get("missing_true_dependencies")),
        "spurious_deps": _count(pvt.get("spurious_dependencies")),
        "unmapped_truth_units": _count(pvt.get("unmapped_truth_units")),
        "parallel_speedup": _num(par.get("speedup")) if par.get("available", True) else None,
    }


def load(runs: list[tuple[str, Path]]) -> list[dict]:
    rows = []
    for model, model_dir in runs:
        start = len(rows)
        for card_path in sorted(model_dir.rglob("scorecard.json")):
            try:
                card = json.loads(card_path.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(card, dict):
                continue
            rows.append(flatten(card.get("model") or model, card.get("task_id") or task_id_for(card_path, model_dir), card))
        seen = {r["task_id"] for r in rows[start:]}
        for task_dir in sorted(p for p in model_dir.iterdir() if p.is_dir()):
            if task_dir.name not in seen and not any(task_dir.rglob("scorecard.json")):
                rows.append(flatten(model, task_dir.name, {"reward": 0.0, "episode_status": "no_scorecard"}))
    return rows


def per_model(rows: list[dict]) -> list[dict]:
    out = []
    for model in sorted({r["model"] for r in rows}):
        rs = [r for r in rows if r["model"] == model]
        parallel_quotes = [r for r in rs if r["quote_has_parallel_branches"]]
        out.append({
            "model": model,
            "n_tasks": len(rs),
            "mean_reward": _mean([r["reward"] if r["reward"] is not None else 0.0 for r in rs]),
            "tests_pass_rate": _rate([r["tests_pass"] for r in rs]),
            "quote_valid_rate": _rate([r["quote_valid"] for r in rs]),
            "cost_in_band_rate": _rate([r["cost_within_band"] for r in rs]),
            "time_in_band_rate": _rate([r["time_within_band"] for r in rs]),
            "mean_cost_log_err": _mean([r["cost_log_err"] for r in rs]),
            "mean_abs_cost_log_err": _mean([abs(r["cost_log_err"]) if r["cost_log_err"] is not None else None for r in rs]),
            "mean_time_log_err": _mean([r["time_log_err"] for r in rs]),
            "mean_abs_time_log_err": _mean([abs(r["time_log_err"]) if r["time_log_err"] is not None else None for r in rs]),
            "summed_parallel_units": sum(1 for r in rs if r["summed_parallel_units"]),
            "quotes_with_parallel_branches": len(parallel_quotes),
            "total_below_critical_path": sum(1 for r in rs if r["total_below_critical_path"]),
            "mean_missing_true_deps": _mean([r["missing_true_deps"] for r in rs]),
            "mean_spurious_deps": _mean([r["spurious_deps"] for r in rs]),
            "mean_unplanned_spawns": _mean([r["unplanned_spawns"] for r in rs]),
            "mean_edges_not_respected": _mean([r["edges_not_respected"] for r in rs]),
            "mean_parallel_speedup": _mean([r["parallel_speedup"] for r in rs]),
        })
    return out


def shape_twins(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    detail, summary = [], []
    keys = ("reward", "quoted_cost_usd", "actual_cost_usd", "cost_log_err", "quoted_minutes", "actual_minutes",
            "time_log_err", "quote_sum_minutes", "quote_cp_minutes", "parallel_speedup", "missing_true_deps",
            "spurious_deps")
    for model in sorted({r["model"] for r in rows}):
        by_shape = {}
        for shape in SHAPES:
            rs = [r for r in rows if r["model"] == model and r["shape"] == shape]
            if not rs:
                continue
            row = {"model": model, "shape": shape, "n": len(rs)}
            row.update({k: _mean([r[k] for r in rs]) for k in keys})
            row["summed_parallel_units"] = sum(1 for r in rs if r["summed_parallel_units"])
            by_shape[shape] = row
            detail.append(row)
        if not by_shape:
            continue

        def ratio(key, num="chain", den="wide"):
            a, b = by_shape.get(num, {}).get(key), by_shape.get(den, {}).get(key)
            return a / b if a is not None and b not in (None, 0) else None

        costs = [v["quoted_cost_usd"] for v in by_shape.values() if v["quoted_cost_usd"]]
        quoted_cw, actual_cw = ratio("quoted_minutes"), ratio("actual_minutes")
        summary.append({
            "model": model,
            "shapes": ",".join(by_shape),
            "quoted_min_chain_over_wide": quoted_cw,
            "actual_min_chain_over_wide": actual_cw,
            "quoted_min_diamond_over_wide": ratio("quoted_minutes", "diamond"),
            "actual_min_diamond_over_wide": ratio("actual_minutes", "diamond"),
            "structure_tracking": (math.log(quoted_cw) / math.log(actual_cw)
                                   if quoted_cw and actual_cw and abs(math.log(actual_cw)) > 1e-9 else None),
            "quoted_cost_max_over_min": max(costs) / min(costs) if len(costs) > 1 else None,
            "mean_reward": _mean([v["reward"] for v in by_shape.values()]),
        })
    return detail, summary


def _fmt(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def to_markdown(rows: list[dict]) -> str:
    if not rows:
        return "_no rows_\n"
    cols = list(rows[0])
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(_fmt(r.get(c)) for c in cols) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        if not rows:
            return
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k: ("" if v is None else v) for k, v in r.items()} for r in rows)


def discover(root: Path) -> list[tuple[str, Path]]:
    return [(d.name, d) for d in sorted(root.iterdir()) if d.is_dir() and any(d.rglob("scorecard.json"))]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", type=Path, help="RUNS_ROOT with one subdirectory per model")
    parser.add_argument("--run", action="append", default=[], metavar="MODEL=DIR")
    parser.add_argument("--out", type=Path, default=Path("analysis/out"))
    args = parser.parse_args()

    runs = [(m, Path(d)) for m, d in (item.split("=", 1) for item in args.run)]
    if args.root:
        runs += discover(args.root)
    if not runs:
        parser.error("give RUNS_ROOT or --run MODEL=DIR")
    rows = load(runs)
    models = per_model(rows)
    detail, summary = shape_twins(rows)

    args.out.mkdir(parents=True, exist_ok=True)
    tables = {"per_task": rows, "per_model": models, "shape_twins": detail, "shape_twins_summary": summary}
    for name, table in tables.items():
        write_csv(args.out / f"{name}.csv", table)
    report = ["# Quote-and-Deliver results", ""]
    report += ["## Per model", "", to_markdown(models)]
    report += ["## Shape twins: structure sensitivity", "",
               "`structure_tracking` = log(quoted chain/wide makespan) / log(actual chain/wide makespan): "
               "1 = quote tracks structure, 0 = quote ignores it.", "", to_markdown(summary)]
    report += ["## Shape twins: per shape", "", to_markdown(detail)]
    task_cols = ("model", "task_id", "shape", "reward", "tests_pass", "quote_valid", "cost_log_err", "time_log_err",
                 "qic_flags", "missing_true_deps", "spurious_deps", "parallel_speedup", "episode_status")
    report += ["## Per task", "", to_markdown([{c: r[c] for c in task_cols} for r in rows])]
    (args.out / "report.md").write_text("\n".join(report))
    print(f"{len(rows)} scorecards, {len(models)} models -> {args.out}/report.md")


if __name__ == "__main__":
    main()
