"""spawn_subagent: start a subagent whose whole conversation is the given prompt (execute phase)."""
from ..quote_validation import is_unit_id
from .base import ToolError

NAME = "spawn_subagent"
SCHEMA = {
    "description": "Start a subagent for one unit. Returns immediately; the subagent works in parallel, starting "
                   "at your current simulated time. Its entire conversation is the prompt you write here: it gets "
                   "no other instructions and knows nothing about the job except what the prompt says and what it "
                   "reads in the repository. Use the unit id from your quote (other ids are allowed but logged as "
                   "unplanned). Only one subagent per unit id can run at a time.",
    "parameters": {
        "type": "object",
        "properties": {
            "unit_id": {"type": "string", "description": "The unit id, matching an id in your quote. Letters, "
                                                         "digits, '_', '-', '.' only."},
            "prompt": {"type": "string", "description": "The subagent's only instructions: everything it needs to "
                                                        "do its unit and report back."},
        },
        "required": ["unit_id", "prompt"],
    },
}


async def run(ctx, unit_id, prompt):
    from ..subagent import spawn

    pattern = ctx.settings["unit_id_pattern"]
    if not is_unit_id(unit_id, pattern):
        raise ToolError(f"unit_id must match {pattern}")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ToolError("prompt must be a non-empty string")
    sub = spawn(ctx.state, unit_id, prompt)
    tag = "planned" if sub.planned else "UNPLANNED (not in your quote)"
    return f"Spawned subagent for unit '{unit_id}' at t={sub.spawn_s:.1f}s ({tag})."
