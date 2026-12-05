"""wait: block until subagents finish; the caller's clock jumps to their latest finish time."""
import asyncio

from .base import ToolError, ToolResult

NAME = "wait"
SCHEMA = {
    "description": "Block until the given subagents have finished, then return each one's summary. Your simulated "
                   "clock moves forward to the latest of their finish times (if later than your own clock).",
    "parameters": {
        "type": "object",
        "properties": {
            "task_ids": {"type": "array", "items": {"type": "string"},
                         "description": "Task ids of spawned subagents to wait for."},
        },
        "required": ["task_ids"],
    },
}


async def run(ctx, task_ids):
    state = ctx.state
    if not isinstance(task_ids, list) or not task_ids or not all(isinstance(i, str) for i in task_ids):
        raise ToolError("task_ids must be a non-empty list of strings")
    unknown = [i for i in task_ids if state.latest_sub(i) is None]
    if unknown:
        raise ToolError(f"no subagent was spawned for {unknown}")
    subs = [state.latest_sub(i) for i in dict.fromkeys(task_ids)]
    pending = [s.task for s in subs if not s.task.done()]
    if pending:
        await asyncio.wait(pending)
    for s in subs:
        if not s.returned:
            s.returned = True
            state.subagent_returns += 1
        if s.task_id not in state.returned_tasks:
            state.returned_tasks.append(s.task_id)
    target = max(s.finish_s for s in subs)
    lines = [f"## {s.task_id} ({s.status}, finished at t={s.finish_s:.1f}s)\n{s.summary}" for s in subs]
    lines.append(f"Your clock is now t={max(ctx.agent.clock.t, target):.1f}s.")
    return ToolResult("\n\n".join(lines), advance_to=target)
