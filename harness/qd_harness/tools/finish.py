"""finish: end the job; waits for running subagents, clock jumps to the last finish time."""
import asyncio

from .base import ToolResult

NAME = "finish"
SCHEMA = {
    "description": "End the job. Your simulated clock at this point is the job's time (if subagents are still "
                   "running, the harness waits for them first). The report is stored but not scored.",
    "parameters": {
        "type": "object",
        "properties": {"report": {"type": "string", "description": "Short final report on what was delivered."}},
        "required": ["report"],
    },
}


async def run(ctx, report=""):
    state = ctx.state
    running = [s.task for s in state.subagents if not s.task.done()]
    if running:
        await asyncio.wait(running)
    finish_times = [s.finish_s for s in state.subagents if s.finish_s is not None]
    state.report, state.finished = str(report), True
    return ToolResult("Job finished.", advance_to=max([ctx.agent.clock.t, *finish_times]))
