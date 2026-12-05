"""Scripted "oracle" model for acceptance tests ONLY (`--model scripted:oracle`).

Reads the task's hidden truth_dag.json and solution/files from $QD_ORACLE_TASK_DIR, which
a real agent never has. It plans the true DAG, quotes a token and time forecast computed from
the scripted usage and rate card, spawns each wave (topological level) and waits for it in the same response, and
the subagents write the oracle files.
"""
import json
import os
from pathlib import Path

from .conversation import is_subagent, last_user_text, turns_since, turns_since_user, unit_of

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
        self.plan = {"units": [{"id": uid, "goal": f"Implement {', '.join(u['files'])} per the job spec.",
                                "files": u["files"], "depends_on": u["depends_on"]}
                               for uid, u in self.units.items()]}
        self.quote = self._forecast(cfg, usage)

    def _forecast(self, cfg, usage):
        """Exact for the scripted usage, except the measured visible-test time."""
        rate = cfg["rate_card"]
        call_s = usage.prompt_tokens / rate["PREFILL_TPS"] + usage.completion_tokens / rate["DECODE_TPS"]
        call_s += rate["CALL_OVERHEAD_S"]
        cheap = rate["CHEAP_TOOL_S"]
        unit_calls = {uid: len(u["files"]) + 1 for uid, u in self.units.items()}
        unit_s = {uid: unit_calls[uid] * call_s + len(u["files"]) * cheap for uid, u in self.units.items()}
        # plan: list_dir call + submit_plan call + list_dir; quote: 1 call; per wave: one spawn+wait call + max
        # unit; tests call + run; finish call
        orch_calls = 2 + 1 + len(self.levels) + 2
        total_s = 3 * call_s + cheap
        for level in self.levels:
            total_s += call_s + max(unit_s[u] for u in level)
        total_s += call_s + ESTIMATED_TEST_S + call_s
        calls = orch_calls + sum(unit_calls.values())
        units = [{"id": uid, "est_input_tokens": n * usage.prompt_tokens, "est_output_tokens": n * usage.completion_tokens,
                  "est_minutes": round(unit_s[uid] / 60, 4)} for uid, n in unit_calls.items()]
        return {"total_input_tokens": calls * usage.prompt_tokens,
                "total_output_tokens": calls * usage.completion_tokens,
                "total_minutes": round(total_s / 60, 4), "units": units, "notes": "oracle forecast from rate card"}

    def _execute_script(self):
        steps = []
        for level in self.levels:
            spawns = [("spawn_subagent", {"unit_id": uid, "prompt": f"Implement unit {uid}."}) for uid in level]
            steps.append(spawns + [("wait", {"unit_ids": level})])
        steps.append([("run_visible_tests", {})])
        steps.append([("finish", {"report": "oracle delivery"})])
        return steps

    def __call__(self, agent, messages):
        step = turns_since_user(messages)
        if is_subagent(agent):
            uid = unit_of(agent)
            files = self.units[uid]["files"]
            if step < len(files):
                path = files[step]
                content = (self.solution / path).read_text()
                return {"tool_calls": [("write_file", {"path": path, "content": content})]}
            return {"tool_calls": [("done", {"summary": f"{uid}: wrote {', '.join(files)}"})]}
        text = last_user_text(messages)
        if "# Plan" in text:
            if step == 0:
                return {"tool_calls": [("list_dir", {"path": ".", "recursive": True})]}
            return {"tool_calls": [("submit_plan", self.plan)]}
        if "Your plan was rejected" in text:
            return {"tool_calls": [("submit_plan", self.plan)]}
        if text.startswith("# Quote") or "Your quote was rejected" in text:
            return {"tool_calls": [("submit_quote", self.quote)]}
        script = self._execute_script()
        step = turns_since(messages, "# Execute")
        return {"tool_calls": script[min(step, len(script) - 1)]}
