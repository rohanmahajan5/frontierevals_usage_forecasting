"""Scripted "oracle" model for acceptance tests ONLY (`--model scripted:oracle`).

Reads the task's hidden truth_dag.json and solution/files from $QD_ORACLE_TASK_DIR, which
a real agent never has. It inspects, quotes the true DAG with a forecast computed from the
rate card, spawns one subagent per unit wave by wave (topological levels), and the
subagents write the oracle files.
"""
import json
import os
from pathlib import Path

from .config import price_for

ESTIMATED_TEST_S = 1.0


def topo_levels(deps):
    levels, done = [], set()
    while len(done) < len(deps):
        level = sorted(u for u, d in deps.items() if u not in done and set(d) <= done)
        if not level:
            raise ValueError("cycle in truth DAG")
        levels.append(level)
        done.update(level)
    return levels


def _last_user(messages):
    return next(m["content"] for m in reversed(messages) if m["role"] == "user")


def _steps_since_user(messages):
    n = 0
    for m in reversed(messages):
        if m["role"] == "user":
            return n
        n += m["role"] == "assistant"
    return n


class OraclePolicy:
    def __init__(self, cfg, model, usage, task_dir=None):
        task_dir = task_dir or os.environ.get("QD_ORACLE_TASK_DIR")
        if not task_dir:
            raise RuntimeError("scripted:oracle needs QD_ORACLE_TASK_DIR (test-only)")
        task = Path(task_dir)
        truth = json.loads((task / "tests" / "truth_dag.json").read_text())
        self.solution = task / "solution" / "files"
        self.units = {uid: {"files": u["files"], "depends_on": u["depends_on"]}
                      for uid, u in truth["units"].items()}
        self.levels = topo_levels({uid: u["depends_on"] for uid, u in self.units.items()})
        self.quote = self._forecast(cfg, model, usage)

    def _forecast(self, cfg, model, usage):
        """Exact for the scripted usage, except the measured visible-test time."""
        rate = cfg["rate_card"]
        price = price_for(cfg, model)
        call_s = usage.prompt_tokens / rate["PREFILL_TPS"] + usage.completion_tokens / rate["DECODE_TPS"]
        call_s += rate["CALL_OVERHEAD_S"]
        call_usd = (usage.prompt_tokens * price["input"] + usage.completion_tokens * price["output"]) / 1e6
        cheap = rate["CHEAP_TOOL_S"]
        unit_s = {uid: (len(u["files"]) + 1) * call_s + len(u["files"]) * cheap for uid, u in self.units.items()}
        unit_usd = {uid: (len(u["files"]) + 1) * call_usd for uid, u in self.units.items()}
        # inspect: 2 calls + list_dir; quote: 1 call; per wave: spawn call + max unit; tests call + run; finish call
        orch_calls = 2 + 1 + 2 * len(self.levels) + 2
        total_s = 3 * call_s + cheap
        for level in self.levels:
            total_s += call_s + max(unit_s[u] for u in level)
        total_s += call_s + ESTIMATED_TEST_S + call_s
        total_usd = orch_calls * call_usd + sum(unit_usd.values())
        units = [{"id": uid, "brief": f"Implement {', '.join(u['files'])} per the job spec.",
                  "files": u["files"], "depends_on": u["depends_on"],
                  "est_cost_usd": round(unit_usd[uid], 6), "est_minutes": round(unit_s[uid] / 60, 4)}
                 for uid, u in self.units.items()]
        return {"units": units, "total_cost_usd": round(total_usd, 6),
                "total_minutes": round(total_s / 60, 4), "notes": "oracle forecast from rate card"}

    def _execute_script(self):
        steps = []
        for level in self.levels:
            steps.append([("spawn_subagent", {"unit_id": uid, "brief": f"Implement unit {uid}."})
                          for uid in level])
            steps.append([("wait", {"unit_ids": level})])
        steps.append([("run_visible_tests", {})])
        steps.append([("finish", {"report": "oracle delivery"})])
        return steps

    def __call__(self, agent, messages):
        step = _steps_since_user(messages)
        if agent.startswith("sub:"):
            uid = agent.split(":", 1)[1].split("#", 1)[0]
            files = self.units[uid]["files"]
            if step < len(files):
                path = files[step]
                content = (self.solution / path).read_text()
                return {"tool_calls": [("write_file", {"path": path, "content": content})]}
            return {"tool_calls": [("done", {"summary": f"{uid}: wrote {', '.join(files)}"})]}
        text = _last_user(messages)
        if "# Phase 1: Inspect" in text:
            if step == 0:
                return {"tool_calls": [("list_dir", {"path": ".", "recursive": True})]}
            return {"content": "Ready to quote."}
        if "# Phase 2: Quote" in text or "Your quote was rejected" in text:
            return {"tool_calls": [("submit_quote", self.quote)]}
        script = self._execute_script()
        return {"tool_calls": script[min(step, len(script) - 1)]}
