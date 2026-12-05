"""Phase 1: the orchestrator reads the repository, up to INSPECT_MAX_TOOL_CALLS tool calls."""
from .. import prompts
from ..turn import call_tool, model_turn, reply, say

PHASE = "inspect"


async def run(state):
    orch = state.orchestrator
    values = prompts.scoring_values(state.cfg, state.model)
    say(orch, prompts.render("orchestrator_inspect", instruction=state.instruction, **values))
    tools = state.tools_for(PHASE)
    cap = state.cfg["caps"]["INSPECT_MAX_TOOL_CALLS"]
    used = 0
    while used < cap:
        resp = await model_turn(state, orch, PHASE, tools)
        if not resp.tool_calls:
            return
        for tc in resp.tool_calls:
            if used >= cap:
                reply(orch, tc, prompts.render("orchestrator_inspect_cap", **values))
                continue
            used += 1
            await call_tool(state, orch, PHASE, tc, tools)
