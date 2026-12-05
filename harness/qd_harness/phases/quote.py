"""Quote (read-only): the orchestrator calls submit_quote; one retry; the accepted quote is frozen."""
from .. import prompts
from ..turn import call_tool, model_turn, say
from . import close

PHASE = "quote"


async def run(state):
    orch = state.orchestrator
    say(orch, prompts.render("orchestrator_quote", **prompts.progress_values(state)))
    tools = state.tools_for(PHASE)
    attempts = state.settings["quote_attempts"]
    for attempt in range(1, attempts + 1):
        state.quote_seen_this_turn, state.quote_error = False, None
        resp = await model_turn(state, orch, PHASE, tools)
        for tc in resp.tool_calls:
            await call_tool(state, orch, PHASE, tc, tools)
        if state.quote or attempt == attempts:
            break
        error = state.quote_error or "you did not call submit_quote"
        say(orch, prompts.render("orchestrator_quote_retry", error=error))
    state.quote_in_force = state.quote
    close.write_quote(state)
