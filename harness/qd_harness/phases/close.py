"""Phase 4, harness only: write quote.json, ledger.jsonl, exec_dag.json, transcript/."""
import json
import re


def _write_json(state, name, obj):
    (state.artifacts / name).write_text(json.dumps(obj, indent=2) + "\n")


def write_quote(state):
    """Frozen quote (null if invalid). Written in phase 2 and rewritten here from memory."""
    _write_json(state, "quote.json", state.quote)


def exec_dag(state):
    units = [{
        "unit_id": s.unit_id, "agent": s.agent.name, "planned": s.planned,
        "spawn_s": s.spawn_s, "finish_s": s.finish_s,
        "realized_depends_on": s.realized_depends_on, "summary": s.summary,
        "status": s.status, "files_written": sorted(set(s.files_written)),
    } for s in state.subagents]
    dag = {"units": units, "finish_s": state.orchestrator.clock.t,
           "status": state.status, "report": state.report}
    if state.error:
        dag["error"] = state.error
    return dag


def _write_transcripts(state):
    tdir = state.artifacts / "transcript"
    tdir.mkdir(exist_ok=True)
    for agent in [state.orchestrator, *(s.agent for s in state.subagents)]:
        safe = re.sub(r"[^A-Za-z0-9_.\-]", "_", agent.name)
        (tdir / f"{safe}.json").write_text(json.dumps(agent.messages, indent=2) + "\n")


def run(state):
    write_quote(state)
    state.ledger.write(state.artifacts / "ledger.jsonl")
    _write_json(state, "exec_dag.json", exec_dag(state))
    _write_transcripts(state)
