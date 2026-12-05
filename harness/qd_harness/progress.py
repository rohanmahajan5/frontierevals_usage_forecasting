"""Live progress: one line per event on stderr and in artifacts/progress.log. QD_PROGRESS=0 turns it off."""
import json
import os
import sys

MAX_TEXT = 160
_ARG_KEYS = ("path", "pattern", "command", "task_id", "task_ids")


def _short(text, limit=MAX_TEXT):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _emit(state, agent_name, t, text):
    if os.environ.get("QD_PROGRESS", "1") == "0":
        return
    inp, out = state.ledger.token_totals()
    line = f"[qd t={t:7.1f}s total_in={inp} total_out={out}] {agent_name}: {text}"
    print(line, file=sys.stderr, flush=True)
    try:
        with open(state.artifacts / "progress.log", "a") as f:
            f.write(line + "\n")
    except OSError:
        pass


def phase(state, name):
    _emit(state, "harness", state.orchestrator.clock.t, f"=== {name} ===")


def episode_end(state):
    _emit(state, "harness", state.orchestrator.clock.t, f"=== episode {state.status} ===")


def model(state, agent, phase_name, rec, resp):
    calls = ", ".join(tc.name for tc in resp.tool_calls) or "no tool call"
    text = f" | {_short(resp.content, 120)}" if resp.content else ""
    _emit(state, agent.name, agent.clock.t,
          f"[{phase_name}] model call {rec['sim_end_s'] - rec['sim_start_s']:.1f}s "
          f"in={rec['input_tokens']} cached={rec['cached_tokens']} out={rec['output_tokens']} -> {calls}{text}")


def _args_summary(name, args):
    if name == "submit_plan":
        tasks = args.get("tasks") if isinstance(args.get("tasks"), list) else []
        return "; ".join(f"{t.get('id')}<-{t.get('depends_on')}" for t in tasks if isinstance(t, dict))
    if name in ("submit_quote", "update_quote"):
        return (f"in={args.get('total_input_tokens')} out={args.get('total_output_tokens')} "
                f"min={args.get('total_minutes')} tasks={len(args.get('tasks') or [])}")
    if name == "spawn_subagent":
        return f"task_id={args.get('task_id')} prompt={len(str(args.get('prompt', '')))} chars"
    parts = [f"{k}={_short(json.dumps(args[k]), 80)}" for k in _ARG_KEYS if k in args]
    for k in ("content", "new", "report", "summary"):
        if k in args:
            parts.append(f"{k}={len(str(args[k]))} chars")
    return " ".join(parts)


def tool(state, agent, phase_name, name, args, rec, output):
    first = _short(str(output).strip().splitlines()[0] if str(output).strip() else "", 100)
    _emit(state, agent.name, agent.clock.t,
          f"[{phase_name}] {name}({_args_summary(name, args or {})}) "
          f"{rec['sim_end_s'] - rec['sim_start_s']:.1f}s -> {first}")


def subagent_end(state, sub):
    _emit(state, sub.agent.name, sub.agent.clock.t,
          f"subagent {sub.status} (spawned t={sub.spawn_s:.1f}s) | {_short(sub.summary or '', 120)}")


def quote_point(state, entry):
    q = entry.get("quote") or {}
    verdict = "updated" if entry["updated"] else "stood by"
    _emit(state, "orchestrator", entry["sim_t_s"],
          f"quote point ({', '.join(entry['triggers'])}) {verdict}: in={q.get('total_input_tokens')} "
          f"out={q.get('total_output_tokens')} min={q.get('total_minutes')}")
