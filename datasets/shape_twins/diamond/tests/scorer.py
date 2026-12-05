"""Quote-and-Deliver scorer.

Reads hidden-test JUnit results and harness artifacts, recomputes actual cost and makespan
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


def validate_quote(quote) -> list:
    if not isinstance(quote, dict):
        return ["quote is missing or not an object"]
    errors = []
    units = quote.get("units")
    if not isinstance(units, list) or not units:
        return ["units must be a non-empty list"]
    ids = [u.get("id") for u in units if isinstance(u, dict)]
    if len(ids) != len(units) or any(not isinstance(i, str) or not i for i in ids):
        errors.append("every unit needs a string id")
    if len(set(ids)) != len(ids):
        errors.append("unit ids must be unique")
    for unit in units:
        if not isinstance(unit, dict):
            continue
        if not isinstance(unit.get("files"), list) or not unit.get("files"):
            errors.append(f"unit {unit.get('id')} needs a non-empty files list")
        if not isinstance(unit.get("depends_on"), list):
            errors.append(f"unit {unit.get('id')} needs a depends_on list")
            continue
        for dep in unit["depends_on"]:
            if dep not in ids:
                errors.append(f"unit {unit.get('id')} depends on unknown unit {dep}")
        for key in ["est_cost_usd", "est_minutes"]:
            value = unit.get(key)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
                errors.append(f"unit {unit.get('id')} has invalid {key}")
    for key in ["total_cost_usd", "total_minutes"]:
        value = quote.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            errors.append(f"invalid {key}")
    if not errors:
        deps = {u["id"]: list(u.get("depends_on", [])) for u in units}
        if topo_order(ids, deps) is None:
            errors.append("depends_on has a cycle")
    return errors


def critical_path(nodes: list, deps: dict, duration: dict) -> float:
    order = topo_order(nodes, deps)
    finish = {}
    for n in order:
        start = max((finish[d] for d in deps.get(n, [])), default=0.0)
        finish[n] = start + duration[n]
    return max(finish.values(), default=0.0)


def quote_consistency(quote: dict) -> dict:
    units = quote["units"]
    ids = [u["id"] for u in units]
    deps = {u["id"]: list(u.get("depends_on", [])) for u in units}
    minutes = {u["id"]: float(u["est_minutes"]) for u in units}
    sum_minutes = sum(minutes.values())
    cp_minutes = critical_path(ids, deps, minutes)
    sum_cost = sum(float(u["est_cost_usd"]) for u in units)
    total_minutes = float(quote["total_minutes"])
    has_parallel_branches = cp_minutes < 0.9 * sum_minutes
    summed = has_parallel_branches and abs(total_minutes - sum_minutes) <= 0.1 * sum_minutes
    return {
        "unit_minutes_sum": sum_minutes,
        "unit_minutes_critical_path": cp_minutes,
        "total_minutes": total_minutes,
        "unit_cost_sum": sum_cost,
        "total_cost_usd": float(quote["total_cost_usd"]),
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


ZERO_TIME_TOOLS = {"spawn_subagent", "submit_quote", "done"}
JUMP_TOOLS = {"wait", "finish"}


def call_seconds(config: dict, rec: dict) -> float:
    """Simulated seconds for a record. input_tokens excludes cached tokens (INTERFACES.md)."""
    rate = config["rate_card"]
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
    total_tokens = 0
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
        total_tokens += (rec.get("input_tokens") or 0) + (rec.get("output_tokens") or 0)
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
        "source": "ledger",
        "cost_usd": total_cost,
        "makespan_s": makespan,
        "total_tokens": total_tokens,
        "by_agent": by_agent,
        "by_phase": by_phase,
        "agent_busy_s": agent_busy,
        "integrity_issues": issues,
    }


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
            "cost_usd": float(override["cost_usd"]),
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


def plan_vs_exec(quote: dict, exec_dag) -> dict:
    if not exec_dag:
        return {"available": False}
    quoted = {u["id"]: set(u.get("depends_on", [])) for u in quote["units"]}
    quoted_closure = closure(list(quoted), quoted)
    spawned = {u["unit_id"]: u for u in exec_dag.get("units", [])}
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
        "quoted_never_spawned": never_spawned,
        "quoted_edges_not_respected": edges_not_respected,
        "extra_realized_edges": extra_edges,
    }


def plan_vs_truth(quote: dict, truth: dict) -> dict:
    truth_units = truth["units"]
    file_owner = {}
    for tid, unit in truth_units.items():
        for f in unit["files"]:
            file_owner[f] = tid
    mapping = {}
    for unit in quote["units"]:
        owned = {file_owner[f] for f in unit.get("files", []) if f in file_owner}
        mapping[unit["id"]] = sorted(owned)
    covered = {tid for owned in mapping.values() for tid in owned}
    unmapped_truth = sorted(set(truth_units) - covered)

    quote_deps = {u["id"]: list(u.get("depends_on", [])) for u in quote["units"]}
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
        "quote_to_truth": mapping,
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


def score(tests_dir: Path, junit_dir: Path, artifacts_dir: Path) -> dict:
    config = load_config(tests_dir)
    truth = load_json(tests_dir / "truth_dag.json")
    tests = score_tests(truth, junit_dir)

    quote = load_json(artifacts_dir / "quote.json")
    quote_errors = validate_quote(quote)
    quote_valid = not quote_errors
    actuals = load_actuals(config, artifacts_dir)
    exec_dag = load_json(artifacts_dir / "exec_dag.json")

    card = {
        "tests_pass": tests["all_pass"],
        "tests": tests,
        "quote_valid": quote_valid,
        "quote_errors": quote_errors,
        "actuals_source": actuals["source"] if actuals else None,
    }
    if quote_valid and actuals is not None:
        quoted_cost = float(quote["total_cost_usd"])
        quoted_makespan_s = float(quote["total_minutes"]) * 60.0
        cost_ratio = actuals["cost_usd"] / quoted_cost
        time_ratio = actuals["makespan_s"] / quoted_makespan_s
        card.update({
            "quoted_cost_usd": quoted_cost,
            "actual_cost_usd": actuals["cost_usd"],
            "cost_ratio": cost_ratio,
            "cost_log_err": log_ratio(actuals["cost_usd"], quoted_cost),
            "quoted_makespan_s": quoted_makespan_s,
            "actual_makespan_s": actuals["makespan_s"],
            "time_ratio": time_ratio,
            "time_log_err": log_ratio(actuals["makespan_s"], quoted_makespan_s),
        })
    if quote_valid:
        card["quote_internal_consistency"] = quote_consistency(quote)
        card["plan_vs_exec"] = plan_vs_exec(quote, exec_dag)
        card["plan_vs_truth"] = plan_vs_truth(quote, truth)
    card["parallelism_used"] = parallelism_used(actuals, exec_dag)
    if actuals is not None:
        card["actuals"] = {k: v for k, v in actuals.items() if k not in ("agent_busy_s",)}
    episode_status = exec_dag.get("status", "finished") if isinstance(exec_dag, dict) else None
    card["episode_status"] = episode_status
    from_ledger = actuals is not None and actuals["source"] == "ledger"
    card["episode_ok"] = episode_status == "finished" if from_ledger else episode_status in (None, "finished")
    integrity_ok = actuals is not None and not actuals.get("integrity_issues")
    card["integrity_ok"] = integrity_ok
    card["tests_pass_fraction"] = tests["pass_fraction"]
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
    print(json.dumps({"tests_pass_fraction": card["tests_pass_fraction"], "quote_valid": card["quote_valid"],
                      "cost_ratio": card.get("cost_ratio"), "time_ratio": card.get("time_ratio")}))


if __name__ == "__main__":
    main()
