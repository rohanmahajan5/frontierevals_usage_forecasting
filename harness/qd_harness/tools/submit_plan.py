"""submit_plan: the orchestrator's plan (end of Plan)."""
from ..plan_validation import validate_plan

NAME = "submit_plan"
SCHEMA = {
    "description": "Submit your plan: the tasks and which tasks each depends on. "
                   "Validated by the harness: unique ids, every depends_on id exists, no cycles.",
    "parameters": {
        "type": "object",
        "properties": {
            "tasks": {"type": "array", "description": "The work tasks.", "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "Unique task id. Letters, digits, '_', '-', '.' only."},
                    "goal": {"type": "string", "description": "What this task delivers."},
                    "files": {"type": "array", "items": {"type": "string"},
                              "description": "Optional. Files the subagent should at least check, relative to "
                                             "the repository root."},
                    "depends_on": {"type": "array", "items": {"type": "string"},
                                   "description": "Ids of tasks that must finish before this task starts."},
                },
                "required": ["id", "goal", "depends_on"],
            }},
        },
        "required": ["tasks"],
    },
}


async def run(ctx, **plan):
    state = ctx.state
    if state.plan_seen_this_turn:
        return "Ignored: only one plan per turn is considered."
    state.plan_seen_this_turn = True
    state.plan, state.plan_error = validate_plan(plan, ctx.settings["task_id_pattern"])
    return "Plan accepted and frozen." if state.plan else f"Plan rejected: {state.plan_error}"
