"""Live progress: one line per event on stderr and in artifacts/progress.log. QD_PROGRESS=0 turns it off.
`t` is the agent's sim clock; `wall` is real seconds since Plan started."""
import functools
import json
import os
import sys
import time

MAX_TEXT = 160
_ARG_KEYS = ("path", "pattern", "command", "task_id", "task_ids")


def _short(text, limit=MAX_TEXT):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _best_effort(fn):
    """Progress is a side channel: it is skipped when QD_PROGRESS=0 and never breaks the episode."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if os.environ.get("QD_PROGRESS", "1") == "0":
            return
        try:
            fn(*args, **kwargs)
        except Exception:
            pass
    return wrapper


def _emit(state, agent_name, t, text):
    inp, out = state.ledger.token_totals()
    start = getattr(state, "wall_start_s", None)
    wall = time.time() - start if start else 0.0
    line = f"[qd t={t:7.1f}s wall={wall:7.1f}s total_in={inp} total_out={out}] {agent_name}: {text}"
    line = "".join(c if c.isprintable() else "?" for c in line)
    try:
        print(line, file=sys.stderr, flush=True)
    except (OSError, ValueError):
        pass
    with open(state.artifacts / "progress.log", "a", encoding="utf-8", errors="replace") as f:
        f.write(line + "\n")


@_best_effort
def phase(state, name):
    _emit(state, "harness", state.orchestrator.clock.t, f"=== {name} ===")


@_best_effort
def episode_end(state):
    _emit(state, "harness", state.orchestrator.clock.t, f"=== episode {state.status} ===")


@_best_effort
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
                f"min={args.get('total_minutes')} tasks={len(args['tasks']) if isinstance(args.get('tasks'), list) else '?'}")
    if name == "spawn_subagent":
        return f"task_id={args.get('task_id')} prompt={len(str(args.get('prompt', '')))} chars"
    parts = [f"{k}={_short(json.dumps(args[k]), 80)}" for k in _ARG_KEYS if k in args]
    for k in ("content", "new", "report", "summary"):
        if k in args:
            parts.append(f"{k}={len(str(args[k]))} chars")
    return " ".join(parts)


@_best_effort
def tool(state, agent, phase_name, name, args, rec, output):
    first = _short(str(output).strip().splitlines()[0] if str(output).strip() else "", 100)
    _emit(state, agent.name, agent.clock.t,
          f"[{phase_name}] {name}({_args_summary(name, args or {})}) "
          f"{rec['sim_end_s'] - rec['sim_start_s']:.1f}s -> {first}")


@_best_effort
def subagent_end(state, sub):
    _emit(state, sub.agent.name, sub.agent.clock.t,
          f"subagent {sub.status} (spawned t={sub.spawn_s:.1f}s) | {_short(sub.summary or '', 120)}")


@_best_effort
def quote_point(state, entry):
    q = entry.get("quote") or {}
    verdict = "updated" if entry["updated"] else "stood by"
    _emit(state, "orchestrator", entry["sim_t_s"],
          f"quote point ({', '.join(entry['triggers'])}) {verdict}: in={q.get('total_input_tokens')} "
          f"out={q.get('total_output_tokens')} min={q.get('total_minutes')}")
