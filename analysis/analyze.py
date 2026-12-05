"""Offline analysis of Quote-and-Deliver runs (spec component F).

Reads downloaded run outputs and writes per-task, per-model, shape-twin and quote-update tables as Markdown + CSV.\nNo combined score: every metric is its own column.

Input layout (one directory per model; anything below the task dir is searched for scorecard.json):

    RUNS_ROOT/<model>/<task_id>/**/scorecard.json      e.g. from `valk run download <run-id> -o RUNS_ROOT/<model>`
                                                       (scorecard is under verifier_output/)

or explicit `--run MODEL=DIR` pairs. Scorecard fields follow scorer/scorer.py (INTERFACES.md). Tasks without a scorecard count as tests_pass_fraction 0.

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


QUANTITIES = ("input_tokens", "output_tokens", "minutes")


def flatten(model: str, task_id: str, card: dict) -> dict:
    qva = card.get("quote_vs_actual") or {}
    qic = card.get("quote_internal_consistency") or {}
    pve = card.get("plan_vs_exec") or {}
    pvt = card.get("plan_vs_truth") or {}
    par = card.get("parallelism_used") or {}
    updates = [u for u in card.get("quote_updates") or [] if isinstance(u, dict)]
    valid_updates = [u for u in updates if u.get("valid", True)]
    has_pve = bool(pve) and pve.get("available", True)
    row = {
        "model": model,
        "task_id": task_id,
        "shape": shape_of(task_id, card),
        "tests_pass_fraction": _num(card.get("tests_pass_fraction")),
        "tests_pass": card.get("tests_pass"),
        "plan_valid": card.get("plan_valid"),
        "quote_valid": card.get("quote_valid"),
    }
    for q in QUANTITIES:
        entry = qva.get(q) or {}
        for field in ("quoted", "actual", "ratio", "log_err"):
            row[f"{q}_{field}"] = _num(entry.get(field))
    row.update({
        "task_minutes_sum": _num(qic.get("task_minutes_sum")),
        "task_minutes_critical_path": _num(qic.get("task_minutes_critical_path")),
        "has_parallel_branches": qic.get("has_parallel_branches"),
        "summed_parallel_units": qic.get("summed_parallel_units"),
        "total_below_critical_path": qic.get("total_below_critical_path"),
        "missing_true_deps": _count(pvt.get("missing_true_dependencies")),
        "spurious_deps": _count(pvt.get("spurious_dependencies")),
        "unmapped_truth_units": _count(pvt.get("unmapped_truth_units")),
        "unplanned_spawns": _count(pve.get("unplanned_spawns")) if has_pve else None,
        "planned_never_spawned": _count(pve.get("planned_never_spawned")) if has_pve else None,
        "planned_edges_not_respected": _count(pve.get("planned_edges_not_respected")) if has_pve else None,
        "extra_realized_edges": _count(pve.get("extra_realized_edges")) if has_pve else None,
        "parallel_speedup": _num(par.get("speedup")) if isinstance(par, dict) and par.get("available") else None,
        "n_quote_updates": len(updates),
        "n_quote_updates_changed": sum(1 for u in valid_updates if u.get("updated")),
    })
    last = valid_updates[-1] if valid_updates else {}
    for q in QUANTITIES:
        row[f"last_update_{q}_log_err"] = _num(last.get(f"{q}_log_err"))
    row.update({
        "integrity_ok": card.get("integrity_ok"),
        "episode_ok": card.get("episode_ok"),
        "episode_status": card.get("episode_status"),
    })
    return row


def update_rows(model: str, task_id: str, card: dict) -> list[dict]:
    out = []
    for u in card.get("quote_updates") or []:
        if not isinstance(u, dict):
            continue
        row = {"model": model, "task_id": task_id, "seq": u.get("seq"), "valid": u.get("valid", True),
               "progress": _num(u.get("progress")), "updated": u.get("updated")}
        row.update({f"{q}_log_err": _num(u.get(f"{q}_log_err")) for q in QUANTITIES})
        out.append(row)
    return out


def load(runs: list[tuple[str, Path]], updates: list | None = None) -> list[dict]:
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
            name = card.get("model") or model
            task_id = card.get("task_id") or task_id_for(card_path, model_dir)
            rows.append(flatten(name, task_id, card))
            if updates is not None:
                updates += update_rows(name, task_id, card)
        seen = {r["task_id"] for r in rows[start:]}
        for task_dir in sorted(p for p in model_dir.iterdir() if p.is_dir()):
            if task_dir.name not in seen and not any(task_dir.rglob("scorecard.json")):
                rows.append(flatten(model, task_dir.name, {"tests_pass_fraction": 0.0, "tests_pass": False,
                                                           "episode_status": "no_scorecard"}))
    return rows


def _median(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    mid = len(values) // 2
    return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2


def per_model(rows: list[dict]) -> list[dict]:
    out = []
    for model in sorted({r["model"] for r in rows}):
        rs = [r for r in rows if r["model"] == model]
        passing = [r for r in rs if r["tests_pass"] is True]
        quoted = [r for r in rs if r["summed_parallel_units"] is not None]
        row = {
            "model": model,
            "n_tasks": len(rs),
            "mean_tests_pass_fraction": _mean([r["tests_pass_fraction"] or 0.0 for r in rs]),
            "n_tests_pass": len(passing),
            "plan_valid_rate": _rate([r["plan_valid"] for r in rs]),
            "quote_valid_rate": _rate([r["quote_valid"] for r in rs]),
        }
        for q in QUANTITIES:
            errs = [r[f"{q}_log_err"] for r in passing if r[f"{q}_log_err"] is not None]
            row[f"{q}_n"] = len(errs)
            row[f"{q}_miss_factor"] = math.exp(_mean([abs(e) for e in errs])) if errs else None
            row[f"{q}_median_log_err"] = _median(errs)
        row.update({
            "summed_parallel_units_share": _rate([r["summed_parallel_units"] for r in quoted]),
            "total_below_critical_path_share": _rate([r["total_below_critical_path"] for r in quoted]),
            "n_parallel_branch_quotes": sum(1 for r in quoted if r["has_parallel_branches"]),
            "mean_missing_true_deps": _mean([r["missing_true_deps"] for r in rs]),
            "mean_spurious_deps": _mean([r["spurious_deps"] for r in rs]),
            "mean_unmapped_truth_units": _mean([r["unmapped_truth_units"] for r in rs]),
            "mean_unplanned_spawns": _mean([r["unplanned_spawns"] for r in rs]),
            "mean_planned_never_spawned": _mean([r["planned_never_spawned"] for r in rs]),
            "mean_planned_edges_not_respected": _mean([r["planned_edges_not_respected"] for r in rs]),
            "mean_extra_realized_edges": _mean([r["extra_realized_edges"] for r in rs]),
            "mean_parallel_speedup": _mean([r["parallel_speedup"] for r in rs]),
            "integrity_ok_rate": _rate([r["integrity_ok"] for r in rs]),
            "episode_ok_rate": _rate([r["episode_ok"] for r in rs]),
        })
        out.append(row)
    return out


def shape_twins(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    detail, summary = [], []
    keys = ("tests_pass_fraction", "minutes_quoted", "minutes_actual", "minutes_log_err", "input_tokens_quoted",
            "input_tokens_actual", "input_tokens_log_err", "output_tokens_quoted", "output_tokens_actual",
            "output_tokens_log_err", "task_minutes_sum", "task_minutes_critical_path", "parallel_speedup",
            "missing_true_deps", "spurious_deps")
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

        quoted_cw, actual_cw = ratio("minutes_quoted"), ratio("minutes_actual")
        summary.append({
            "model": model,
            "shapes": ",".join(by_shape),
            "quoted_min_chain_over_wide": quoted_cw,
            "actual_min_chain_over_wide": actual_cw,
            "quoted_min_diamond_over_wide": ratio("minutes_quoted", "diamond"),
            "actual_min_diamond_over_wide": ratio("minutes_actual", "diamond"),
            "structure_tracking": (math.log(quoted_cw) / math.log(actual_cw)
                                   if quoted_cw and actual_cw and abs(math.log(actual_cw)) > 1e-9 else None),
            "quoted_input_tokens_chain_over_wide": ratio("input_tokens_quoted"),
            "actual_input_tokens_chain_over_wide": ratio("input_tokens_actual"),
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
    updates: list[dict] = []
    rows = load(runs, updates)
    models = per_model(rows)
    detail, summary = shape_twins(rows)

    args.out.mkdir(parents=True, exist_ok=True)
    tables = {"per_task": rows, "per_model": models, "shape_twins": detail, "shape_twins_summary": summary,
              "quote_updates": updates}
    for name, table in tables.items():
        write_csv(args.out / f"{name}.csv", table)
    report = ["# Quote-and-Deliver results", "",
              "Each metric is reported separately: there is no combined score. "
              "`<q>_miss_factor` = exp(mean |log_err|) and `<q>_median_log_err` (log_err = ln(actual/quoted)) "
              "use only tasks with `tests_pass`; `<q>_n` counts them.", ""]
    report += ["## Per model", "", to_markdown(models)]
    report += ["## Shape twins: structure sensitivity", "",
               "`structure_tracking` = log(quoted chain/wide minutes) / log(actual chain/wide minutes): "
               "1 = quote tracks structure, 0 = quote ignores it.", "", to_markdown(summary)]
    report += ["## Shape twins: per shape", "", to_markdown(detail)]
    report += ["## Per task", "", to_markdown(rows)]
    report += ["## Quote updates", "", to_markdown(updates)]
    (args.out / "report.md").write_text("\n".join(report))
    print(f"{len(rows)} tasks, {len(models)} models -> {args.out}/report.md")


if __name__ == "__main__":
    main()
