"""Harness only, after Execute: write plan.json, quote.json, quote_updates.jsonl, ledger.jsonl, exec_dag.json, transcript/."""
import json
import re

from .. import quote_updates


def _write_json(state, name, obj):
    (state.artifacts / name).write_text(json.dumps(obj, indent=2) + "\n")


def write_plan(state):
    """Frozen plan (null if invalid). Written after Plan and rewritten here from memory."""
    _write_json(state, "plan.json", state.plan)


def write_quote(state):
    """Frozen quote (null if invalid). Written after Quote and rewritten here from memory."""
    _write_json(state, "quote.json", state.quote)


def _wall_since(state, start):
    """Real seconds from `start` to the end of the orchestrator's run (null if that step never started)."""
    return None if start is None or state.wall_end_s is None else state.wall_end_s - start


def exec_dag(state):
    tasks = [{
        "task_id": s.task_id, "agent": s.agent.name, "planned": s.planned,
        "spawn_s": s.spawn_s, "finish_s": s.finish_s,
        "realized_depends_on": s.realized_depends_on, "summary": s.summary,
        "status": s.status, "files_written": sorted(set(s.files_written)),
        "wall_spawn_s": s.wall_spawn_s, "wall_finish_s": s.wall_finish_s,
    } for s in state.subagents]
    dag = {"tasks": tasks, "finish_s": state.orchestrator.clock.t,
           "status": state.status, "report": state.report,
           "wall_s": _wall_since(state, state.wall_start_s),
           "execute_wall_s": _wall_since(state, state.execute_wall_start_s)}
    if state.error:
        dag["error"] = state.error
    return dag


def _write_transcripts(state):
    tdir = state.artifacts / "transcript"
    tdir.mkdir(exist_ok=True)
    for agent in [state.orchestrator, *(s.agent for s in state.subagents)]:
        safe = re.sub(r"[^A-Za-z0-9_.\-]", "_", agent.name)
        (tdir / f"{safe}.json").write_text(json.dumps(agent.messages, indent=2) + "\n")


def _write_quote_updates(state):
    lines = [json.dumps(u) + "\n" for u in state.quote_updates]
    (state.artifacts / "quote_updates.jsonl").write_text("".join(lines))


def run(state):
    quote_updates.close_point(state)
    write_plan(state)
    write_quote(state)
    _write_quote_updates(state)
    state.ledger.write(state.artifacts / "ledger.jsonl")
    _write_json(state, "exec_dag.json", exec_dag(state))
    _write_transcripts(state)
