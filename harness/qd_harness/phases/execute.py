"""Phase 3: the orchestrator spawns and waits for subagents until it calls finish."""
import json

from .. import prompts
from ..turn import call_tool, model_turn, run_tool, reply, say

PHASE = "execute"


def _quote_status(state):
    if state.quote:
        return prompts.render("orchestrator_quote_accepted", quote=json.dumps(state.quote, indent=2))
    return prompts.render("orchestrator_quote_void")


async def run(state):
    orch = state.orchestrator
    say(orch, prompts.render("orchestrator_execute", quote_status=_quote_status(state)))
    tools = state.tools_for(PHASE)
    nudges_left = state.settings["execute_nudges"]
    while not state.finished:
        resp = await model_turn(state, orch, PHASE, tools)
        if not resp.tool_calls and nudges_left == 0:
            await run_tool(state, orch, PHASE, "finish", {"report": resp.content or ""}, tools)
        elif not resp.tool_calls:
            nudges_left -= 1
            say(orch, prompts.render("orchestrator_execute_nudge"))
        for tc in resp.tool_calls:
            if state.finished:
                reply(orch, tc, "Ignored: the job is already finished.")
            else:
                await call_tool(state, orch, PHASE, tc, tools)
