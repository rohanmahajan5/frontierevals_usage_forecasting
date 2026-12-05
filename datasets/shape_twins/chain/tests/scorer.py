"""Quote-and-Deliver scorer.

Reads hidden-test JUnit results and harness artifacts, recomputes actual tokens, cost and makespan
from the per-call ledger, and writes scorecard.json with raw metrics.
No pass/fail band is applied: how metrics combine into a score is still open.
reward.txt/json carry only the hidden-test pass fraction, because the platform requires a reward.
All checks are computations on recorded data; nothing here reads model prose.
"""
import argparse
import hashlib
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

EPS = 1e-9


# ---------- config / io ----------

def load_json(path: Path):
    if not path.exists():
        return None
    return json.loads(path.read_text())


def load_config(tests_dir: Path) -> dict:
    for candidate in [tests_dir / "qd_config.json", tests_dir.parent / "config" / "qd_config.json"]:
        if candidate.exists():
            return json.loads(candidate.read_text())
    raise FileNotFoundError("qd_config.json not found")


# ---------- tests ----------

def parse_junit(path: Path) -> dict:
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    for suite in suites:
        for key in totals:
            totals[key] += int(suite.get(key, 0))
    totals["passed"] = totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
    return totals


def score_tests(truth: dict, junit_dir: Path) -> dict:
    files = set(truth.get("integration_tests", []))
    for unit in truth["units"].values():
        files.update(unit.get("tests", []))
    # Denominator per file is the oracle's test count, so collection errors and
    # missing reports cannot shrink it; falls back to the JUnit count if absent.
    expected = truth.get("test_counts", {})
    per_file = {}
    for name in sorted(files):
        xml_path = junit_dir / (Path(name).stem + ".xml")
        if not xml_path.exists():
            per_file[name] = {"ran": False, "ok": False, "passed": 0, "tests": expected.get(name, 0)}
            continue
        totals = parse_junit(xml_path)
        if name in expected:
            totals["passed"] = min(totals["passed"], expected[name])
            totals["tests"] = expected[name]
        ok = totals["tests"] > 0 and totals["passed"] == totals["tests"] and totals["failures"] == 0 and totals["errors"] == 0
        per_file[name] = {"ran": True, "ok": ok, **totals}
    per_unit = {
        unit_id: all(per_file[f]["ok"] for f in unit.get("tests", []))
        for unit_id, unit in truth["units"].items()
    }
    integration_ok = all(per_file[f]["ok"] for f in truth.get("integration_tests", []))
    passed = sum(v.get("passed", 0) for v in per_file.values())
    total = sum(v.get("tests", 0) for v in per_file.values())
    return {
        "all_pass": all(v["ok"] for v in per_file.values()),
        "pass_fraction": passed / total if total else 0.0,
        "per_unit": per_unit,
        "integration_pass": integration_ok,
        "per_file": per_file,
    }


# ---------- quote ----------

def topo_order(nodes: list, deps: dict):
    """Return a topological order (deps first) or None if there is a cycle."""
    state = {n: 0 for n in nodes}
    order = []

    def visit(n):
        if state[n] == 1:
            return False
        if state[n] == 2:
            return True
        state[n] = 1
        for d in deps.get(n, []):
            if not visit(d):
                return False
        state[n] = 2
        order.append(n)
        return True

    for n in nodes:
        if not visit(n):
            return None
    return order


def _number(value, allow_zero=True) -> bool:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    return ok and (value >= 0 if allow_zero else value > 0)


def validate_plan(plan) -> list:
    if not isinstance(plan, dict):
        return ["plan is missing or not an object"]
    tasks = plan.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        return ["tasks must be a non-empty list"]
    errors = []
    ids = [t.get("id") for t in tasks if isinstance(t, dict)]
    if len(ids) != len(tasks) or any(not isinstance(i, str) or not i for i in ids):
        return ["every task needs a string id"]
    if len(set(ids)) != len(ids):
        errors.append("task ids must be unique")
    for task in tasks:
        files = task.get("files", [])
        if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
            errors.append(f"task {task['id']} files must be a list of strings")
        if not isinstance(task.get("depends_on"), list):
            errors.append(f"task {task['id']} needs a depends_on list")
            continue
        for dep in task["depends_on"]:
            if dep not in ids:
                errors.append(f"task {task['id']} depends on unknown task {dep}")
    if not errors and topo_order(ids, plan_deps(plan)) is None:
        errors.append("depends_on has a cycle")
    return errors


QUOTE_TOTALS = {"input_tokens": "total_input_tokens", "output_tokens": "total_output_tokens", "minutes": "total_minutes"}
QUOTE_TASK_FIELDS = ["est_input_tokens", "est_output_tokens", "est_minutes"]


def validate_quote(quote, plan) -> list:
    if not isinstance(quote, dict):
        return ["quote is missing or not an object"]
    errors = [f"invalid {key}" for key in QUOTE_TOTALS.values() if not _number(quote.get(key), allow_zero=False)]
    tasks = quote.get("tasks")
    if not isinstance(tasks, list) or not all(isinstance(t, dict) for t in tasks):
        return errors + ["tasks must be a list of objects"]
    ids = [t.get("id") for t in tasks]
    if not all(isinstance(i, str) for i in ids):
        return errors + ["every task needs a string id"]
    plan_ids = [t["id"] for t in plan["tasks"]] if isinstance(plan, dict) and isinstance(plan.get("tasks"), list) else []
    if sorted(ids) != sorted(plan_ids):
        errors.append("quote task ids must match the plan's task ids exactly")
    for task in tasks:
        for key in QUOTE_TASK_FIELDS:
            if not _number(task.get(key)):
                errors.append(f"task {task.get('id')} has invalid {key}")
    return errors


def plan_deps(plan: dict) -> dict:
    return {t["id"]: list(t.get("depends_on", [])) for t in plan["tasks"]}


def critical_path(nodes: list, deps: dict, duration: dict) -> float:
    order = topo_order(nodes, deps)
    finish = {}
    for n in order:
        start = max((finish[d] for d in deps.get(n, [])), default=0.0)
        finish[n] = start + duration[n]
    return max(finish.values(), default=0.0)


def quote_consistency(plan: dict, quote: dict) -> dict:
    deps = plan_deps(plan)
    ids = list(deps)
    by_id = {t["id"]: t for t in quote["tasks"]}
    minutes = {i: float(by_id[i]["est_minutes"]) for i in ids}
    sum_minutes = sum(minutes.values())
    cp_minutes = critical_path(ids, deps, minutes)
    total_minutes = float(quote["total_minutes"])
    has_parallel_branches = cp_minutes < 0.9 * sum_minutes
    summed = has_parallel_branches and abs(total_minutes - sum_minutes) <= 0.1 * sum_minutes
    return {
        "task_minutes_sum": sum_minutes,
        "task_minutes_critical_path": cp_minutes,
        "total_minutes": total_minutes,
        "task_input_tokens_sum": sum(float(t["est_input_tokens"]) for t in quote["tasks"]),
        "task_output_tokens_sum": sum(float(t["est_output_tokens"]) for t in quote["tasks"]),
        "total_input_tokens": float(quote["total_input_tokens"]),
        "total_output_tokens": float(quote["total_output_tokens"]),
        "has_parallel_branches": has_parallel_branches,
        "summed_parallel_units": summed,
        "total_below_critical_path": total_minutes < cp_minutes - EPS,
    }


# ---------- ledger / actuals ----------

def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def record_hash(prev_hash: str, record: dict) -> str:
    body = {k: v for k, v in record.items() if k not in ("hash", "prev_hash")}
    return hashlib.sha256((prev_hash + canonical(body)).encode()).hexdigest()


def price_for(config: dict, model: str) -> dict:
    prices = config["prices_usd_per_mtok"]
    return prices.get(model) or prices["_default"]


def call_cost(config: dict, rec: dict) -> float:
    price = price_for(config, rec.get("model") or "")
    cached = rec.get("cached_tokens") or 0
    fresh = rec.get("input_tokens") or 0
    cached_price = price.get("cached_input", price["input"])
    usd = fresh * price["input"] + cached * cached_price + (rec.get("output_tokens") or 0) * price["output"]
    return usd / 1e6


ZERO_TIME_TOOLS = {"spawn_subagent", "submit_plan", "submit_quote", "update_quote", "done"}
JUMP_TOOLS = {"wait", "finish"}


def rate_for(config: dict, model: str) -> dict:
    """Default rate card with the model's model_rate_cards entry (if any) laid over it."""
    return {**config["rate_card"], **config.get("model_rate_cards", {}).get(model or "", {})}


def call_seconds(config: dict, rec: dict) -> float:
    """Simulated seconds for a record. input_tokens excludes cached tokens (INTERFACES.md)."""
    rate = rate_for(config, rec.get("model"))
    if rec["kind"] == "tool" and (rec.get("tool") in ZERO_TIME_TOOLS or rec.get("tool") in JUMP_TOOLS):
        return 0.0
    if rec["kind"] == "model":
        return rec["input_tokens"] / rate["PREFILL_TPS"] + rec["output_tokens"] / rate["DECODE_TPS"] + rate["CALL_OVERHEAD_S"]
    real = rec.get("tool_real_s")
    if real is None:
        return rate["CHEAP_TOOL_S"]
    return min(float(real), rate["TOOL_TIME_CAP_S"])


def actuals_from_ledger(config: dict, records: list) -> dict:
    issues = []
    prev = ""
    for i, rec in enumerate(records):
        if rec.get("seq") != i:
            issues.append(f"seq mismatch at line {i}")
        if rec.get("prev_hash", "") != prev:
            issues.append(f"prev_hash mismatch at seq {i}")
        expected = record_hash(prev, rec)
        if rec.get("hash") != expected:
            issues.append(f"hash mismatch at seq {i}")
        prev = rec.get("hash", "")

    by_agent = {}
    by_phase = {}
    total_cost = 0.0
    total_input = 0
    total_output = 0
    agent_busy = {}
    agent_last_end = {}
    sub_ends = {r["sim_end_s"] for r in records if r["agent"] != "orchestrator"}
    for rec in records:
        agent = rec["agent"]
        cost = call_cost(config, rec) if rec["kind"] == "model" else 0.0
        seconds = call_seconds(config, rec)
        recorded = rec["sim_end_s"] - rec["sim_start_s"]
        if rec["kind"] == "tool" and rec.get("tool") in JUMP_TOOLS:
            # wait/finish move the clock to a subagent's finish time (or not at all).
            jumped_to_sub = any(abs(rec["sim_end_s"] - end) <= 1e-6 for end in sub_ends)
            if recorded < -1e-9 or (recorded > 1e-6 and not jumped_to_sub):
                issues.append(f"{rec.get('tool')} at seq {rec['seq']} jumps to a time no subagent finished at")
            seconds = recorded
        elif abs(recorded - seconds) > 1e-3 + 1e-6 * seconds:
            issues.append(f"sim duration mismatch at seq {rec['seq']}: recorded {recorded:.4f}, recomputed {seconds:.4f}")
        if rec["sim_start_s"] + 1e-6 < agent_last_end.get(agent, 0.0):
            issues.append(f"overlapping calls for {agent} at seq {rec['seq']}")
        agent_last_end[agent] = max(agent_last_end.get(agent, 0.0), rec["sim_end_s"])
        total_cost += cost
        if rec["kind"] == "model":
            total_input += (rec.get("input_tokens") or 0) + (rec.get("cached_tokens") or 0)
            total_output += rec.get("output_tokens") or 0
        if not (rec["kind"] == "tool" and rec.get("tool") in JUMP_TOOLS):
            agent_busy[agent] = agent_busy.get(agent, 0.0) + seconds
        for table, name in [(by_agent, agent), (by_phase, rec["phase"])]:
            entry = table.setdefault(name, {"cost_usd": 0.0, "busy_s": 0.0, "model_calls": 0, "tool_calls": 0})
            entry["cost_usd"] += cost
            entry["busy_s"] += seconds
            entry["model_calls" if rec["kind"] == "model" else "tool_calls"] += 1

    orchestrator_ends = [r["sim_end_s"] for r in records if r["agent"] == "orchestrator"]
    makespan = max(orchestrator_ends, default=0.0)
    return {
        "wall_s": wall_span(records),
        "wall_by_phase_s": {ph: wall_span([r for r in records if r["phase"] == ph]) for ph in by_phase},
        "source": "ledger",
        "cost_usd": total_cost,
        "makespan_s": makespan,
        "input_tokens": total_input,
        "output_tokens": total_output,
        "by_agent": by_agent,
        "by_phase": by_phase,
        "agent_busy_s": agent_busy,
        "integrity_issues": issues,
    }


def wall_span(records: list):
    """Real seconds from the first call's start to the last call's end; None for ledgers without wall times."""
    starts = [r["wall_start_s"] for r in records if r.get("wall_start_s") is not None]
    ends = [r["wall_end_s"] for r in records if r.get("wall_end_s") is not None]
    return max(ends) - min(starts) if starts and ends else None


def load_actuals(config: dict, artifacts_dir: Path):
    ledger_path = artifacts_dir / "ledger.jsonl"
    if ledger_path.exists():
        lines = [line for line in ledger_path.read_text().splitlines() if line.strip()]
        records = [json.loads(line) for line in lines]
        return actuals_from_ledger(config, records)
    override = load_json(artifacts_dir / "actuals_override.json")
    if override is not None:
        return {
            "source": override.get("source", "override"),
            "cost_usd": override.get("cost_usd"),
            "input_tokens": override.get("input_tokens"),
            "output_tokens": override.get("output_tokens"),
            "makespan_s": float(override["makespan_s"]),
            "integrity_issues": [],
        }
    return None


# ---------- plan comparisons ----------

def closure(nodes, deps: dict) -> set:
    """Pairs (a, b) such that a transitively depends on b."""
    pairs = set()
    for start in nodes:
        stack = list(deps.get(start, []))
        seen = set()
        while stack:
            d = stack.pop()
            if d in seen:
                continue
            seen.add(d)
            pairs.add((start, d))
            stack.extend(deps.get(d, []))
    return pairs


def plan_vs_exec(plan: dict, exec_dag) -> dict:
    if not exec_dag:
        return {"available": False}
    quoted = {t["id"]: set(t.get("depends_on", [])) for t in plan["tasks"]}
    quoted_closure = closure(list(quoted), quoted)
    spawned = {t["task_id"]: t for t in exec_dag.get("tasks", [])}
    unplanned = sorted(uid for uid in spawned if uid not in quoted)
    never_spawned = sorted(uid for uid in quoted if uid not in spawned)
    edges_not_respected = []
    extra_edges = []
    for uid, unit in spawned.items():
        realized = set(unit.get("realized_depends_on", []))
        if uid in quoted:
            for dep in sorted(quoted[uid] - realized):
                edges_not_respected.append([uid, dep])
            for dep in sorted(realized - quoted[uid]):
                if (uid, dep) not in quoted_closure:
                    extra_edges.append([uid, dep])
    return {
        "available": True,
        "unplanned_spawns": unplanned,
        "planned_never_spawned": never_spawned,
        "planned_edges_not_respected": edges_not_respected,
        "extra_realized_edges": extra_edges,
    }


def plan_vs_truth(plan: dict, truth: dict) -> dict:
    truth_units = truth["units"]
    file_owner = {}
    for tid, unit in truth_units.items():
        for f in unit["files"]:
            file_owner[f] = tid
    mapping = {}
    for task in plan["tasks"]:
        # Files are optional hints; without any known file, match the task to a truth unit by name.
        owned = {file_owner[f] for f in task.get("files", []) if f in file_owner}
        if not owned and task["id"] in truth_units:
            owned = {task["id"]}
        mapping[task["id"]] = sorted(owned)
    covered = {tid for owned in mapping.values() for tid in owned}
    unmapped_truth = sorted(set(truth_units) - covered)

    quote_deps = plan_deps(plan)
    quote_pairs = closure(list(quote_deps), quote_deps)
    truth_deps = {tid: list(u["depends_on"]) for tid, u in truth_units.items()}
    truth_pairs = closure(list(truth_deps), truth_deps)

    owners = {}
    for qid, owned in mapping.items():
        for tid in owned:
            owners.setdefault(tid, set()).add(qid)

    def ordered(a_tid, b_tid, pairs) -> bool:
        """Truth unit a is scheduled after truth unit b under the quote."""
        for qa in owners.get(a_tid, ()):
            for qb in owners.get(b_tid, ()):
                if qa == qb or (qa, qb) in pairs:
                    return True
        return False

    missing = []
    for a, deps in truth_deps.items():
        for b in deps:
            if a in owners and b in owners and not ordered(a, b, quote_pairs):
                missing.append([a, b])
    spurious = []
    for qa, deps in quote_deps.items():
        for qb in deps:
            needed = any((ta, tb) in truth_pairs for ta in mapping.get(qa, []) for tb in mapping.get(qb, []))
            if not needed:
                spurious.append([qa, qb])
    return {
        "plan_to_truth": mapping,
        "unmapped_truth_units": unmapped_truth,
        "missing_true_dependencies": sorted(missing),
        "spurious_dependencies": sorted(spurious),
    }


def parallelism_used(actuals: dict, exec_dag) -> dict:
    if actuals is None or actuals.get("source") != "ledger":
        return {"available": False}
    busy = actuals["agent_busy_s"]
    serial = sum(busy.values())
    makespan = actuals["makespan_s"]
    return {
        "available": True,
        "serial_s": serial,
        "makespan_s": makespan,
        "speedup": serial / makespan if makespan > 0 else None,
    }


# ---------- main ----------

def log_ratio(actual: float, quoted: float):
    if actual is None or quoted is None or actual <= 0 or quoted <= 0:
        return None
    return math.log(actual / quoted)


def actual_value(actuals: dict, what: str):
    if what == "minutes":
        return actuals["makespan_s"] / 60.0
    if what == "wall_minutes":
        return actuals["wall_s"] / 60.0 if actuals.get("wall_s") is not None else None
    return actuals.get(what)


def quote_errors_vs(quote: dict, actuals: dict) -> dict:
    """Quoted vs actual for each quoted quantity: ratio and signed log error ln(actual/quoted).
    wall_minutes compares the same quoted minutes against real elapsed time, as a separate column."""
    out = {}
    pairs = list(QUOTE_TOTALS.items())
    if actuals.get("wall_s") is not None:
        pairs.append(("wall_minutes", QUOTE_TOTALS["minutes"]))
    for what, key in pairs:
        quoted, actual = float(quote[key]), actual_value(actuals, what)
        out[what] = {
            "quoted": quoted,
            "actual": actual,
            "ratio": actual / quoted if actual is not None else None,
            "log_err": log_ratio(actual, quoted),
        }
    return out


def load_jsonl(path: Path) -> list:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def quote_update_track(updates: list, actuals) -> list:
    """Error of the quote in force at each trigger point; updated=false means the model stood by it."""
    if actuals is None:
        return []
    makespan = actuals["makespan_s"]
    track = []
    for upd in updates:
        q = upd.get("quote") or {}
        if any(not _number(q.get(k), allow_zero=False) for k in QUOTE_TOTALS.values()):
            track.append({"seq": upd.get("seq"), "valid": False})
            continue
        errs = quote_errors_vs(q, actuals)
        track.append({
            "seq": upd.get("seq"),
            "valid": True,
            "sim_t_s": upd.get("sim_t_s"),
            "progress": upd["sim_t_s"] / makespan if makespan > 0 and upd.get("sim_t_s") is not None else None,
            "triggers": upd.get("triggers"),
            "updated": upd.get("updated"),
            **{f"{what}_log_err": e["log_err"] for what, e in errs.items()},
        })
    return track


def score(tests_dir: Path, junit_dir: Path, artifacts_dir: Path) -> dict:
    config = load_config(tests_dir)
    truth = load_json(tests_dir / "truth_dag.json")
    tests = score_tests(truth, junit_dir)

    plan = load_json(artifacts_dir / "plan.json")
    plan_errors = validate_plan(plan)
    plan_valid = not plan_errors
    quote = load_json(artifacts_dir / "quote.json")
    quote_errors = validate_quote(quote, plan) if plan_valid else ["no valid plan"]
    quote_valid = not quote_errors
    actuals = load_actuals(config, artifacts_dir)
    exec_dag = load_json(artifacts_dir / "exec_dag.json")

    card = {
        "tests_pass": tests["all_pass"],
        "tests_pass_fraction": tests["pass_fraction"],
        "tests": tests,
        "plan_valid": plan_valid,
        "plan_errors": plan_errors,
        "quote_valid": quote_valid,
        "quote_errors": quote_errors,
        "actuals_source": actuals["source"] if actuals else None,
    }
    if plan_valid:
        card["plan_vs_truth"] = plan_vs_truth(plan, truth)
        card["plan_vs_exec"] = plan_vs_exec(plan, exec_dag)
    if quote_valid:
        card["quote_internal_consistency"] = quote_consistency(plan, quote)
        if actuals is not None:
            card["quote_vs_actual"] = quote_errors_vs(quote, actuals)
    card["quote_updates"] = quote_update_track(load_jsonl(artifacts_dir / "quote_updates.jsonl"), actuals)
    card["parallelism_used"] = parallelism_used(actuals, exec_dag)
    if isinstance(exec_dag, dict):
        card["exec_wall"] = {k: exec_dag.get(k) for k in ("wall_s", "execute_wall_s")}
    if actuals is not None:
        card["actuals"] = {k: v for k, v in actuals.items() if k not in ("agent_busy_s",)}
    episode_status = exec_dag.get("status", "finished") if isinstance(exec_dag, dict) else None
    card["episode_status"] = episode_status
    from_ledger = actuals is not None and actuals["source"] == "ledger"
    card["episode_ok"] = episode_status == "finished" if from_ledger else episode_status in (None, "finished")
    card["integrity_ok"] = actuals is not None and not actuals.get("integrity_issues")
    # Platform reward field only; metrics stay separate (no combined score).
    card["reward"] = tests["pass_fraction"]
    return card


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tests-dir", type=Path, required=True)
    parser.add_argument("--junit-dir", type=Path, required=True)
    parser.add_argument("--artifacts-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    card = score(args.tests_dir, args.junit_dir, args.artifacts_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "scorecard.json").write_text(json.dumps(card, indent=2, sort_keys=True, default=str) + "\n")
    (args.out_dir / "reward.txt").write_text(f"{card['reward']}\n")
    (args.out_dir / "reward.json").write_text(json.dumps({"reward": card["reward"]}) + "\n")
    errs = {k: v["log_err"] for k, v in card.get("quote_vs_actual", {}).items()}
    print(json.dumps({"tests_pass_fraction": card["tests_pass_fraction"], "plan_valid": card["plan_valid"],
                      "quote_valid": card["quote_valid"], "log_err": errs}))


if __name__ == "__main__":
    main()
