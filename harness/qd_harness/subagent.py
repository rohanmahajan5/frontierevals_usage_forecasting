"""Subagents: one asyncio task each, started at the orchestrator's clock.

A subagent's conversation is the orchestrator's prompt as the only message, plus the
subagent tool schemas. The harness adds no text of its own.
"""
import asyncio
import time
import traceback

from . import progress
from .accounting.caps import CapExceeded
from .accounting.sim_clock import SimClock
from .state import Agent, Subagent
from .tools.base import ToolError
from .turn import call_tool, model_turn, reply

AGENT_PREFIX = "sub:"
ROLE = "subagent"
PHASE = "execute"


def _agent_name(task_id, previous):
    return f"{AGENT_PREFIX}{task_id}" + (f"#{len(previous) + 1}" if previous else "")


def spawn(state, task_id, prompt):
    previous = [s for s in state.subagents if s.task_id == task_id]
    if any(s.status == "running" for s in previous):
        raise ToolError(f"a subagent for task '{task_id}' is already running")
    now = state.orchestrator.clock.t
    agent = Agent(_agent_name(task_id, previous), SimClock(now), [{"role": "user", "content": prompt}])
    planned = bool(state.plan) and task_id in {u["id"] for u in state.plan["tasks"]}
    realized = [u for u in state.returned_tasks if u != task_id]
    sub = Subagent(task_id, agent, planned, spawn_s=now, realized_depends_on=realized, wall_spawn_s=time.time())
    agent.sub = sub
    state.subagents.append(sub)
    sub.task = asyncio.create_task(_run(state, sub))
    return sub


async def _run(state, sub):
    try:
        sub.summary = await _loop(state, sub)
        sub.status = "done"
    except CapExceeded as exc:
        sub.status, sub.summary = "aborted", f"aborted: cap {exc.reason}"
        state.abort(exc.reason)
    except asyncio.CancelledError:
        sub.status = "cancelled"
        sub.finish_s, sub.wall_finish_s = sub.agent.clock.t, time.time()
        progress.subagent_end(state, sub)
        raise
    except Exception as exc:
        sub.status, sub.summary = "error", f"ERROR: subagent crashed: {exc!r}"
        sub.agent.messages.append({"role": "harness", "content": traceback.format_exc()})
    sub.finish_s, sub.wall_finish_s = sub.agent.clock.t, time.time()
    progress.subagent_end(state, sub)


async def _loop(state, sub):
    """Model turns until `done`, or until a reply without a tool call (that reply is the summary)."""
    agent, tools = sub.agent, state.tools_for(ROLE)
    while True:
        resp = await model_turn(state, agent, PHASE, tools)
        if not resp.tool_calls:
            return resp.content or ""
        for tc in resp.tool_calls:
            if sub.summary is not None:
                reply(agent, tc, "Ignored: you already called done.")
            else:
                await call_tool(state, agent, PHASE, tc, tools)
        if sub.summary is not None:
            return sub.summary


async def cancel_all(state):
    pending = [s.task for s in state.subagents if s.task and not s.task.done()]
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
