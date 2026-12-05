"""submit_plan: the orchestrator's plan (end of Plan)."""
from ..plan_validation import validate_plan

NAME = "submit_plan"
SCHEMA = {
    "description": "Submit your plan: the work units, the files each touches, and which units each depends on. "
                   "Validated by the harness: unique ids, every depends_on id exists, no cycles, files non-empty.",
    "parameters": {
        "type": "object",
        "properties": {
            "units": {"type": "array", "description": "The work units.", "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "Unique unit id. Letters, digits, '_', '-', '.' only."},
                    "goal": {"type": "string", "description": "What this unit delivers."},
                    "files": {"type": "array", "items": {"type": "string"},
                              "description": "Files this unit creates or edits, relative to the repository root."},
                    "depends_on": {"type": "array", "items": {"type": "string"},
                                   "description": "Ids of units that must finish before this unit starts."},
                },
                "required": ["id", "goal", "files", "depends_on"],
            }},
        },
        "required": ["units"],
    },
}


async def run(ctx, **plan):
    state = ctx.state
    if state.plan_seen_this_turn:
        return "Ignored: only one plan per turn is considered."
    state.plan_seen_this_turn = True
    state.plan, state.plan_error = validate_plan(plan, ctx.settings["unit_id_pattern"])
    return "Plan accepted and frozen." if state.plan else f"Plan rejected: {state.plan_error}"
