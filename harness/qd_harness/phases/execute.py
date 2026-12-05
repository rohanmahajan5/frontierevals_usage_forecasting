"""Execute: the orchestrator spawns and waits for subagents until it calls finish. Enabled triggers
(triggers/) open update points where it may also call update_quote."""
import json

from .. import prompts, triggers
from ..turn import call_tool, model_turn, run_tool, reply, say

PHASE = "execute"


def _quote_status(state):
    if state.quote:
        return prompts.render("orchestrator_quote_accepted", quote=json.dumps(state.quote, indent=2))
    return prompts.render("orchestrator_quote_void")


def _tools_this_turn(state, active, tools):
    """If a trigger fires, tell the orchestrator and add update_quote for this turn."""
    state.fired_triggers = triggers.fired(active, state)
    if not state.fired_triggers:
        return tools
    say(state.orchestrator, prompts.render("orchestrator_update_quote", triggers=", ".join(state.fired_triggers),
                                           **prompts.progress_values(state)))
    return tools + state.settings["update_quote_tools"]


async def run(state):
    orch = state.orchestrator
    values = prompts.prompt_values(state.cfg, state.model)
    say(orch, prompts.render("orchestrator_execute", quote_status=_quote_status(state), **values))
    tools = state.tools_for(PHASE)
    active = triggers.load(state.settings)
    nudges_left = state.settings["execute_nudges"]
    while not state.finished:
        turn_tools = _tools_this_turn(state, active, tools)
        resp = await model_turn(state, orch, PHASE, turn_tools)
        if not resp.tool_calls and nudges_left == 0:
            await run_tool(state, orch, PHASE, "finish", {"report": resp.content or ""}, turn_tools)
        elif not resp.tool_calls:
            nudges_left -= 1
            say(orch, prompts.render("orchestrator_execute_nudge"))
        for tc in resp.tool_calls:
            if state.finished:
                reply(orch, tc, "Ignored: the job is already finished.")
            else:
                await call_tool(state, orch, PHASE, tc, turn_tools)
