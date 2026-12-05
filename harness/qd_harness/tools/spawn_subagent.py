"""spawn_subagent: start a subagent whose whole conversation is the given prompt (execute phase)."""
from ..plan_validation import is_task_id
from .base import ToolError

NAME = "spawn_subagent"
SCHEMA = {
    "description": "Start a subagent for one task. Returns immediately; the subagent works in parallel, starting "
                   "at your current simulated time. Its entire conversation is the prompt you write here: it gets "
                   "no other instructions and knows nothing about the job except what the prompt says and what it "
                   "reads in the repository. Use a task id from your plan (other ids are allowed but logged as "
                   "unplanned). Only one subagent per task id can run at a time.",
    "parameters": {
        "type": "object",
        "properties": {
            "task_id": {"type": "string", "description": "The task id, matching an id in your plan. Letters, "
                                                         "digits, '_', '-', '.' only."},
            "prompt": {"type": "string", "description": "The subagent's only instructions: everything it needs to "
                                                        "do its task and report back."},
        },
        "required": ["task_id", "prompt"],
    },
}


async def run(ctx, task_id, prompt):
    from ..subagent import spawn

    pattern = ctx.settings["task_id_pattern"]
    if not is_task_id(task_id, pattern):
        raise ToolError(f"task_id must match {pattern}")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ToolError("prompt must be a non-empty string")
    sub = spawn(ctx.state, task_id, prompt)
    tag = "planned" if sub.planned else "UNPLANNED (not in your plan)"
    return f"Spawned subagent for task '{task_id}' at t={sub.spawn_s:.1f}s ({tag})."
