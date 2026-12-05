"""update_quote: a revised quote at an update point in Execute. The frozen quote.json is unchanged."""
from ..quote_validation import validate_quote
from .base import ToolError
from .submit_quote import SCHEMA as SUBMIT_SCHEMA

NAME = "update_quote"
SCHEMA = {
    "description": "Submit a revised quote, with the same fields as submit_quote. It is recorded with your current "
                   "simulated time; your original quote stays as submitted.",
    "parameters": SUBMIT_SCHEMA["parameters"],
}


async def run(ctx, **quote):
    state = ctx.state
    update, error = validate_quote(quote, ctx.settings["unit_id_pattern"])
    if error:
        raise ToolError(f"update rejected: {error}")
    state.quote_updates.append({"seq": len(state.quote_updates), "sim_t_s": ctx.agent.clock.t,
                                "triggers": list(state.fired_triggers), "cost_usd_so_far": state.ledger.cost_usd(),
                                "quote": update})
    return "Quote update recorded."
