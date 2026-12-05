import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scorer"))

import scorer  # noqa: E402

CONFIG = json.loads((ROOT / "config" / "qd_config.json").read_text())
TASK = ROOT / "datasets" / "shape_twins" / "diamond" / "tests"
COUNTS = json.loads((TASK / "truth_dag.json").read_text())["test_counts"]


class Ledger:
    def __init__(self):
        self.records = []
        self.clock = {}

    def add(self, agent, phase, kind, start=None, input_tokens=0, output_tokens=0, tool=None, tool_real_s=None, model="m"):
        rec = {"seq": len(self.records), "agent": agent, "phase": phase, "kind": kind, "model": model,
               "input_tokens": input_tokens, "output_tokens": output_tokens, "cached_tokens": 0,
               "tool": tool, "tool_real_s": tool_real_s}
        begin = self.clock.get(agent, 0.0) if start is None else start
        seconds = scorer.call_seconds(CONFIG, rec)
        rec["sim_start_s"] = begin
        rec["sim_end_s"] = begin + seconds
        self.clock[agent] = rec["sim_end_s"]
        prev = self.records[-1]["hash"] if self.records else ""
        rec["prev_hash"] = prev
        rec["hash"] = scorer.record_hash(prev, rec)
        self.records.append(rec)
        return rec

    def write(self, path):
        path.write_text("".join(json.dumps(r) + "\n" for r in self.records))


def diamond_episode():
    led = Ledger()
    led.add("orchestrator", "plan", "model", input_tokens=20000, output_tokens=500)
    led.add("orchestrator", "quote", "model", input_tokens=25000, output_tokens=1500)
    t0 = led.clock["orchestrator"]
    reader = led.add("sub:reader", "execute", "model", start=t0, input_tokens=30000, output_tokens=3000)
    t1 = reader["sim_end_s"]
    led.add("orchestrator", "execute", "tool", tool="wait", start=led.clock["orchestrator"])
    led.records[-1]["sim_end_s"] = t1
    led.records[-1]["hash"] = scorer.record_hash(led.records[-1]["prev_hash"], led.records[-1])
    led.clock["orchestrator"] = t1
    coerce = led.add("sub:coerce", "execute", "model", start=t1, input_tokens=30000, output_tokens=3000)
    clean = led.add("sub:clean", "execute", "model", start=t1, input_tokens=30000, output_tokens=3000)
    t2 = max(coerce["sim_end_s"], clean["sim_end_s"])
    led.clock["orchestrator"] = t2
    report = led.add("sub:report", "execute", "model", start=t2, input_tokens=30000, output_tokens=3000)
    led.clock["orchestrator"] = report["sim_end_s"]
    led.add("orchestrator", "execute", "tool", tool="run_visible_tests", tool_real_s=2.0)
    led.add("orchestrator", "execute", "model", input_tokens=40000, output_tokens=200)
    return led


def plan_for(deps):
    return {"tasks": [{"id": u, "goal": u, "files": [f"tabkit/{u}.py"], "depends_on": d} for u, d in deps.items()]}


def quote_for(minutes, input_tokens, output_tokens, unit_minutes=1.0):
    tasks = [{"id": u, "est_input_tokens": input_tokens / 4, "est_output_tokens": output_tokens / 4,
              "est_minutes": unit_minutes} for u in ["reader", "coerce", "clean", "report"]]
    return {"tasks": tasks, "total_input_tokens": input_tokens, "total_output_tokens": output_tokens,
            "total_minutes": minutes, "notes": ""}


def exact_quote():
    act = scorer.actuals_from_ledger(CONFIG, diamond_episode().records)
    return act, quote_for(act["makespan_s"] / 60, act["input_tokens"], act["output_tokens"])


DIAMOND = {"reader": [], "coerce": ["reader"], "clean": ["reader"], "report": ["coerce", "clean"]}


def setup(tmp_path, quote, junit_ok=True, plan=None):
    led = diamond_episode()
    art = tmp_path / "art"
    art.mkdir()
    led.write(art / "ledger.jsonl")
    (art / "plan.json").write_text(json.dumps(plan or plan_for(DIAMOND)))
    (art / "quote.json").write_text(json.dumps(quote))
    (art / "exec_dag.json").write_text(json.dumps({"status": "finished", "tasks": [], "finish_s": led.clock["orchestrator"]}))
    junit = tmp_path / "junit"
    junit.mkdir()
    for name, count in COUNTS.items():
        failures = 0 if junit_ok else 1
        (junit / f"{Path(name).stem}.xml").write_text(f'<testsuites><testsuite tests="{count}" failures="{failures}" errors="0" skipped="0"/></testsuites>')
    actual = scorer.actuals_from_ledger(CONFIG, led.records)
    return art, junit, actual


def test_exact_quote_has_zero_error(tmp_path):
    _, quote = exact_quote()
    art, junit, _ = setup(tmp_path, quote)
    card = scorer.score(TASK, junit, art)
    assert card["integrity_ok"] and card["tests_pass"] and card["plan_valid"] and card["quote_valid"]
    assert card["tests_pass_fraction"] == 1.0
    assert all(abs(v["log_err"]) < 1e-9 for v in card["quote_vs_actual"].values())
    assert card["plan_vs_truth"]["missing_true_dependencies"] == []
    assert card["plan_vs_truth"]["spurious_dependencies"] == []
    assert card["parallelism_used"]["speedup"] > 1.0
    assert scorer.score(TASK, junit, art) == card


def test_cached_tokens_count_as_input():
    led = diamond_episode()
    plain = scorer.actuals_from_ledger(CONFIG, led.records)["input_tokens"]
    led2 = Ledger()
    led2.add("orchestrator", "plan", "model", input_tokens=100, output_tokens=10)
    led2.records[0]["cached_tokens"] = 50
    led2.records[0]["hash"] = scorer.record_hash("", led2.records[0])
    assert scorer.actuals_from_ledger(CONFIG, led2.records)["input_tokens"] == 150
    assert plain > 0


def test_summed_time_quote_is_flagged(tmp_path):
    act, _ = exact_quote()
    quote = quote_for(8.0, act["input_tokens"], act["output_tokens"], unit_minutes=2.0)
    art, junit, _ = setup(tmp_path, quote)
    card = scorer.score(TASK, junit, art)
    assert card["quote_internal_consistency"]["summed_parallel_units"] is True


def test_padding_shows_in_token_ratio(tmp_path):
    act, quote = exact_quote()
    quote["total_input_tokens"] *= 2
    art, junit, _ = setup(tmp_path, quote)
    card = scorer.score(TASK, junit, art)
    q = card["quote_vs_actual"]["input_tokens"]
    assert abs(q["ratio"] - 0.5) < 1e-9 and q["log_err"] < 0


def test_tampered_ledger_fails_integrity(tmp_path):
    _, quote = exact_quote()
    art, junit, _ = setup(tmp_path, quote)
    lines = (art / "ledger.jsonl").read_text().splitlines()
    rec = json.loads(lines[2])
    rec["output_tokens"] = 1
    lines[2] = json.dumps(rec)
    (art / "ledger.jsonl").write_text("\n".join(lines) + "\n")
    card = scorer.score(TASK, junit, art)
    assert card["integrity_ok"] is False


def test_missing_and_spurious_dependencies(tmp_path):
    wide_deps = {"reader": [], "coerce": [], "clean": [], "report": ["reader"]}
    _, quote = exact_quote()
    art, junit, _ = setup(tmp_path, quote, plan=plan_for(wide_deps))
    card = scorer.score(TASK, junit, art)
    pvt = card["plan_vs_truth"]
    assert ["coerce", "reader"] in pvt["missing_true_dependencies"]
    assert ["report", "clean"] in pvt["missing_true_dependencies"]
    assert pvt["spurious_dependencies"] == []


def test_failed_tests_and_invalid_quote(tmp_path):
    art, junit, _ = setup(tmp_path, {"units": []}, junit_ok=False)
    card = scorer.score(TASK, junit, art)
    assert card["tests_pass"] is False and card["plan_valid"] and card["quote_valid"] is False
    assert card["tests_pass_fraction"] < 1.0


def test_quote_units_must_match_plan():
    quote = quote_for(10, 1000, 100)
    quote["tasks"] = quote["tasks"][:3]
    assert "quote task ids must match the plan's task ids exactly" in scorer.validate_quote(quote, plan_for(DIAMOND))


def test_collection_error_and_missing_report_keep_full_denominator(tmp_path):
    _, quote = exact_quote()
    art, junit, _ = setup(tmp_path, quote)
    (junit / "test_coerce.xml").write_text('<testsuites><testsuite tests="1" failures="0" errors="1" skipped="0"/></testsuites>')
    (junit / "test_report.xml").unlink()
    card = scorer.score(TASK, junit, art)
    lost = COUNTS["test_coerce.py"] + COUNTS["test_report.py"]
    assert card["tests_pass"] is False
    assert card["tests_pass_fraction"] == (sum(COUNTS.values()) - lost) / sum(COUNTS.values())


def test_plan_without_files_maps_by_name(tmp_path):
    _, quote = exact_quote()
    plan = plan_for({"reader": [], "coerce": [], "clean": ["reader"], "report": ["coerce", "clean"]})
    for task in plan["tasks"]:
        del task["files"]
    assert scorer.validate_plan(plan) == []
    art, junit, _ = setup(tmp_path, quote, plan=plan)
    pvt = scorer.score(TASK, junit, art)["plan_vs_truth"]
    assert pvt["unmapped_truth_units"] == []
    assert pvt["missing_true_dependencies"] == [["coerce", "reader"]]


def test_numeric_quote_id_rejected():
    plan = plan_for({"1": [], "2": ["1"]})
    quote = quote_for(10, 1000, 100)
    quote["tasks"] = [dict(quote["tasks"][0], id=1), dict(quote["tasks"][1], id="2")]
    assert "every task needs a string id" in scorer.validate_quote(quote, plan)


def test_cycle_rejected():
    plan = plan_for({"reader": ["report"], "coerce": [], "clean": [], "report": ["reader"]})
    assert "depends_on has a cycle" in scorer.validate_plan(plan)


def test_quote_updates_tracked(tmp_path):
    act, quote = exact_quote()
    art, junit, _ = setup(tmp_path, quote)
    doubled = dict(quote, total_minutes=quote["total_minutes"] * 2)
    updates = [
        {"seq": 0, "sim_t_s": act["makespan_s"] / 2, "triggers": ["on_subagent_return"], "updated": False,
         "input_tokens_so_far": 1, "output_tokens_so_far": 1, "quote": doubled},
        {"seq": 1, "sim_t_s": act["makespan_s"] * 0.75, "triggers": ["on_subagent_return"], "updated": True,
         "input_tokens_so_far": 1, "output_tokens_so_far": 1, "quote": quote},
    ]
    (art / "quote_updates.jsonl").write_text("".join(json.dumps(u) + "\n" for u in updates))
    track = scorer.score(TASK, junit, art)["quote_updates"]
    assert [t["updated"] for t in track] == [False, True]
    assert abs(track[0]["progress"] - 0.5) < 1e-9
    assert abs(track[0]["minutes_log_err"] + math.log(2)) < 1e-9 and abs(track[1]["minutes_log_err"]) < 1e-9


def test_bad_wait_jump_flagged(tmp_path):
    led = diamond_episode()
    rec = next(r for r in led.records if r.get("tool") == "wait")
    rec["sim_end_s"] += 5.0
    prev = ""
    for r in led.records:
        r["prev_hash"] = prev
        r["hash"] = scorer.record_hash(prev, r)
        prev = r["hash"]
    actual = scorer.actuals_from_ledger(CONFIG, led.records)
    assert any("jumps" in issue for issue in actual["integrity_issues"])


def test_capped_episode_flagged(tmp_path):
    _, quote = exact_quote()
    art, junit, _ = setup(tmp_path, quote)
    (art / "exec_dag.json").write_text(json.dumps({"status": "cap_tokens", "tasks": []}))
    card = scorer.score(TASK, junit, art)
    assert card["episode_ok"] is False


def test_plan_vs_exec_ignores_transitively_quoted_edges():
    plan = {"tasks": [{"id": "a", "depends_on": []}, {"id": "b", "depends_on": ["a"]},
                       {"id": "c", "depends_on": ["b"]}, {"id": "d", "depends_on": []}]}
    dag = {"tasks": [{"task_id": "a", "realized_depends_on": []},
                     {"task_id": "b", "realized_depends_on": ["a"]},
                     {"task_id": "c", "realized_depends_on": ["a", "b", "d"]},
                     {"task_id": "d", "realized_depends_on": ["a"]}]}
    result = scorer.plan_vs_exec(plan, dag)
    assert result["extra_realized_edges"] == [["c", "d"], ["d", "a"]]


def test_model_rate_card_overrides_default():
    rec = {"kind": "model", "input_tokens": 0, "output_tokens": 1000, "model": "zai-org/GLM-5.4"}
    card = CONFIG["model_rate_cards"]["zai-org/GLM-5.4"]
    assert math.isclose(scorer.call_seconds(CONFIG, rec), 1000 / card["DECODE_TPS"] + card["CALL_OVERHEAD_S"])
    rec["model"] = "unknown"
    rate = CONFIG["rate_card"]
    assert math.isclose(scorer.call_seconds(CONFIG, rec), 1000 / rate["DECODE_TPS"] + rate["CALL_OVERHEAD_S"])


def test_wall_time_reported_separately():
    recs = [{"phase": "plan", "wall_start_s": 100.0, "wall_end_s": 103.0},
            {"phase": "execute", "wall_start_s": 110.0, "wall_end_s": 400.0}]
    assert scorer.wall_span(recs) == 300.0
    assert scorer.wall_span([{"phase": "plan"}]) is None
    errs = scorer.quote_errors_vs({"total_input_tokens": 1, "total_output_tokens": 1, "total_minutes": 10},
                                  {"makespan_s": 600.0, "wall_s": 300.0, "input_tokens": 1, "output_tokens": 1})
    assert math.isclose(errs["wall_minutes"]["ratio"], 0.5) and math.isclose(errs["minutes"]["ratio"], 1.0)
