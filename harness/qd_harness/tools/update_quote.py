"""update_quote: a revised quote at an update point in Execute. quote.json is unchanged."""
from .. import quote_updates
from ..quote_validation import validate_quote
from .base import ToolError
from .submit_quote import SCHEMA as SUBMIT_SCHEMA

NAME = "update_quote"
SCHEMA = {
    "description": "Submit a revised quote, with the same fields as submit_quote. Optional: if you do not call it, "
                   "your quote in force stands.",
    "parameters": SUBMIT_SCHEMA["parameters"],
}


async def run(ctx, **quote):
    state = ctx.state
    if state.pending_update is None:
        raise ToolError("no update point is open")
    update, error = validate_quote(quote, state.plan)
    if error:
        raise ToolError(f"update rejected: {error}")
    quote_updates.record(state, update)
    return "Quote update recorded; it is now your quote in force."
