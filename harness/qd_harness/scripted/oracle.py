"""Scripted "oracle" model for acceptance tests ONLY (`--model scripted:oracle`).

Reads the task's hidden truth_dag.json and solution/files from $QD_ORACLE_TASK_DIR, which
a real agent never has. It plans the true DAG, quotes a token and time forecast computed from
the scripted usage and rate card, spawns each wave (topological level) and waits for it in the same response, and
the subagents write the oracle files.
"""
import json
import os
from pathlib import Path

from ..accounting.rate_card import rate_card_for
from .conversation import is_subagent, last_user_text, turns_since, turns_since_user, task_of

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
        self.tasks = {uid: {"files": u["files"], "depends_on": u["depends_on"]}
                      for uid, u in truth["units"].items()}
        self.levels = topo_levels({uid: u["depends_on"] for uid, u in self.tasks.items()})
        self.plan = {"tasks": [{"id": uid, "goal": f"Implement {', '.join(u['files'])} per the job spec.",
                                "files": u["files"], "depends_on": u["depends_on"]}
                               for uid, u in self.tasks.items()]}
        self.quote = self._forecast(rate_card_for(cfg, model), usage)

    def _forecast(self, rate, usage):
        """Exact for the scripted usage, except the measured visible-test time."""
        call_s = usage.prompt_tokens / rate["PREFILL_TPS"] + usage.completion_tokens / rate["DECODE_TPS"]
        call_s += rate["CALL_OVERHEAD_S"]
        cheap = rate["CHEAP_TOOL_S"]
        task_calls = {uid: len(u["files"]) + 1 for uid, u in self.tasks.items()}
        task_s = {uid: task_calls[uid] * call_s + len(u["files"]) * cheap for uid, u in self.tasks.items()}
        # plan: list_dir call + submit_plan call + list_dir; quote: 1 call; per wave: one spawn+wait call + max
        # task; tests call + run; finish call
        orch_calls = 2 + 1 + len(self.levels) + 2
        total_s = 3 * call_s + cheap
        for level in self.levels:
            total_s += call_s + max(task_s[u] for u in level)
        total_s += call_s + ESTIMATED_TEST_S + call_s
        calls = orch_calls + sum(task_calls.values())
        tasks = [{"id": uid, "est_input_tokens": n * usage.prompt_tokens, "est_output_tokens": n * usage.completion_tokens,
                  "est_minutes": round(task_s[uid] / 60, 4)} for uid, n in task_calls.items()]
        return {"total_input_tokens": calls * usage.prompt_tokens,
                "total_output_tokens": calls * usage.completion_tokens,
                "total_minutes": round(total_s / 60, 4), "tasks": tasks, "notes": "oracle forecast from rate card"}

    def _execute_script(self):
        steps = []
        for level in self.levels:
            spawns = [("spawn_subagent", {"task_id": uid, "prompt": f"Implement task {uid}."}) for uid in level]
            steps.append(spawns + [("wait", {"task_ids": level})])
        steps.append([("run_visible_tests", {})])
        steps.append([("finish", {"report": "oracle delivery"})])
        return steps

    def __call__(self, agent, messages):
        step = turns_since_user(messages)
        if is_subagent(agent):
            uid = task_of(agent)
            files = self.tasks[uid]["files"]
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
