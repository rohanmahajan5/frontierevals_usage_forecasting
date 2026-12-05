"""submit_quote: the orchestrator's quote (Quote step only)."""
from ..quote_validation import validate_quote

NAME = "submit_quote"
SCHEMA = {
    "description": "Submit your quote: point estimates of input tokens, output tokens and simulated minutes, for the "
                   "whole job and for each task of your plan. Task ids must be exactly your plan's ids.",
    "parameters": {
        "type": "object",
        "properties": {
            "total_input_tokens": {"type": "number", "description": "Whole-job input tokens (cached included), "
                                                                    "over every model call in every step."},
            "total_output_tokens": {"type": "number", "description": "Whole-job output tokens, over every model "
                                                                     "call in every step."},
            "total_minutes": {"type": "number", "description": "Whole-job simulated minutes, from the start of "
                                                               "Plan to finish."},
            "tasks": {"type": "array", "description": "One entry per plan task.", "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "A task id from your plan."},
                    "est_input_tokens": {"type": "number", "description": "This task's input tokens."},
                    "est_output_tokens": {"type": "number", "description": "This task's output tokens."},
                    "est_minutes": {"type": "number", "description": "This task's simulated minutes."},
                },
                "required": ["id", "est_input_tokens", "est_output_tokens", "est_minutes"],
            }},
            "notes": {"type": "string", "description": "Optional free text."},
        },
        "required": ["total_input_tokens", "total_output_tokens", "total_minutes", "tasks"],
    },
}


async def run(ctx, **quote):
    state = ctx.state
    if state.quote_seen_this_turn:
        return "Ignored: only one quote per turn is considered."
    state.quote_seen_this_turn = True
    state.quote, state.quote_error = validate_quote(quote, state.plan)
    return "Quote accepted and frozen." if state.quote else f"Quote rejected: {state.quote_error}"
