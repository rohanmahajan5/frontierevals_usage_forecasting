"""Plan (read-only): the orchestrator reads the repository (up to INSPECT_MAX_TOOL_CALLS read calls) and
calls submit_plan; one retry; the accepted plan is frozen."""
from .. import prompts
from ..turn import call_tool, model_turn, reply, say
from . import close

PHASE = "plan"
SUBMIT = "submit_plan"


async def _turn(state, tools, cap, used):
    """One model turn. Returns (read calls used, whether the turn was a failed attempt)."""
    orch = state.orchestrator
    state.plan_seen_this_turn, state.plan_error = False, None
    resp = await model_turn(state, orch, PHASE, tools)
    ran_read, submitted = False, any(tc.name == SUBMIT for tc in resp.tool_calls)
    for tc in resp.tool_calls:
        if tc.name != SUBMIT and used >= cap:
            reply(orch, tc, prompts.render("orchestrator_plan_cap", INSPECT_MAX_TOOL_CALLS=cap))
            continue
        if tc.name != SUBMIT:
            used, ran_read = used + 1, True
        await call_tool(state, orch, PHASE, tc, tools)
    return used, not state.plan and (submitted or not ran_read)


async def run(state):
    values = prompts.prompt_values(state.cfg, state.model)
    say(state.orchestrator, prompts.render("orchestrator_plan", instruction=state.instruction, **values))
    tools = state.tools_for(PHASE)
    cap = state.cfg["caps"]["INSPECT_MAX_TOOL_CALLS"]
    attempts_left, used = state.settings["plan_attempts"], 0
    while not state.plan:
        used, failed = await _turn(state, tools, cap, used)
        attempts_left -= failed
        if state.plan or attempts_left == 0:
            break
        if failed:
            error = state.plan_error or "you did not call submit_plan"
            say(state.orchestrator, prompts.render("orchestrator_plan_retry", error=error))
    close.write_plan(state)
