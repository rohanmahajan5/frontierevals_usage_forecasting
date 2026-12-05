"""Execute: the orchestrator spawns and waits for subagents until it calls finish. Enabled triggers
(triggers/) open update points where it may also call update_quote (quote_updates.py records them)."""
import json

from .. import prompts, quote_updates, triggers
from ..turn import call_tool, model_turn, run_tool, reply, say

PHASE = "execute"


def _plan_and_quote(state):
    return prompts.render("orchestrator_plan_and_quote", plan=json.dumps(state.plan, indent=2),
                          quote=json.dumps(state.quote, indent=2))


def _tools_this_turn(state, active, tools):
    """If a trigger fires, open an update point, tell the orchestrator and add update_quote for this turn."""
    fired = triggers.fired(active, state)
    if not fired:
        return tools
    quote_updates.open_point(state, fired)
    say(state.orchestrator, prompts.render("orchestrator_update_quote", triggers=", ".join(fired),
                                           **prompts.progress_values(state)))
    return tools + state.settings["update_quote_tools"]


async def run(state):
    orch = state.orchestrator
    values = prompts.prompt_values(state.cfg, state.model)
    say(orch, prompts.render("orchestrator_execute", plan_and_quote=_plan_and_quote(state), **values))
    tools = state.tools_for(PHASE)
    update_tools = state.settings["update_quote_tools"]
    active = triggers.load(state.settings)
    nudges_left = state.settings["execute_nudges"]
    while not state.finished:
        turn_tools = _tools_this_turn(state, active, tools)
        resp = await model_turn(state, orch, PHASE, turn_tools)
        if not resp.tool_calls and nudges_left == 0:
            quote_updates.close_point(state)
            await run_tool(state, orch, PHASE, "finish", {"report": resp.content or ""}, turn_tools)
        elif not resp.tool_calls:
            nudges_left -= 1
            say(orch, prompts.render("orchestrator_execute_nudge"))
        for tc in resp.tool_calls:
            if tc.name not in update_tools:
                quote_updates.close_point(state)
            if state.finished:
                reply(orch, tc, "Ignored: the job is already finished.")
            else:
                await call_tool(state, orch, PHASE, tc, turn_tools)
        quote_updates.close_point(state)
