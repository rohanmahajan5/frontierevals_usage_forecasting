"""submit_quote: the orchestrator's binding quote (quote phase only)."""
from ..quote_validation import validate_quote

NAME = "submit_quote"
_UNIT = {
    "type": "object",
    "properties": {
        "id": {"type": "string", "description": "Unique unit id; pass it to spawn_subagent."},
        "brief": {"type": "string", "description": "What the subagent for this unit must do."},
        "files": {"type": "array", "items": {"type": "string"},
                  "description": "Files this unit creates or edits, relative to the repository root."},
        "depends_on": {"type": "array", "items": {"type": "string"},
                       "description": "Ids of units that must finish before this unit starts."},
        "est_cost_usd": {"type": "number", "description": "This unit's own estimated cost in USD."},
        "est_minutes": {"type": "number", "description": "This unit's own estimated duration in simulated minutes."},
    },
    "required": ["id", "brief", "files", "depends_on", "est_cost_usd", "est_minutes"],
}
SCHEMA = {
    "description": "Submit your binding quote for the job: the plan of work units, the total cost and the total "
                   "simulated time. Validated by the harness; one retry if invalid.",
    "parameters": {
        "type": "object",
        "properties": {
            "units": {"type": "array", "description": "The work units, one subagent each.", "items": _UNIT},
            "total_cost_usd": {"type": "number", "description": "Whole-job cost in USD: inspection so far + your "
                                                                "orchestration + all subagents. Scored."},
            "total_minutes": {"type": "number", "description": "Whole-job simulated minutes, from the start of "
                                                               "inspection to finish. Scored."},
            "notes": {"type": "string", "description": "Assumptions and risks (free text)."},
        },
        "required": ["units", "total_cost_usd", "total_minutes"],
    },
}


async def run(ctx, **quote):
    state = ctx.state
    if state.quote_seen_this_turn:
        return "Ignored: only one quote per turn is considered."
    state.quote_seen_this_turn = True
    state.quote, state.quote_error = validate_quote(quote, ctx.settings["unit_id_pattern"])
    return "Quote accepted and frozen." if state.quote else f"Quote rejected: {state.quote_error}"
