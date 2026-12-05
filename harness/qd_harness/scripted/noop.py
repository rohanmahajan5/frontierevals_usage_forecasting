"""`--model scripted:noop`: a full episode with one no-op task and no API (smoke runs)."""
from .conversation import is_subagent, last_user_text, turns_since, turns_since_user

PLAN = {"tasks": [{"id": "noop", "goal": "Do nothing.", "files": ["NOOP"], "depends_on": []}]}
QUOTE = {"total_input_tokens": 40000, "total_output_tokens": 400, "total_minutes": 0.5,
         "tasks": [{"id": "noop", "est_input_tokens": 5000, "est_output_tokens": 50, "est_minutes": 0.1}]}
EXECUTE = [
    [("spawn_subagent", {"task_id": "noop", "prompt": "Call done with summary 'noop'."}),
     ("wait", {"task_ids": ["noop"]})],
    [("finish", {"report": "noop"})],
]


def policy(agent, messages):
    step = turns_since_user(messages)
    if is_subagent(agent):
        return {"tool_calls": [("done", {"summary": "noop"})]}
    text = last_user_text(messages)
    if "# Plan" in text:
        return {"tool_calls": [("list_dir", {"path": "."})]} if step == 0 else {"tool_calls": [("submit_plan", PLAN)]}
    if "plan was rejected" in text:
        return {"tool_calls": [("submit_plan", PLAN)]}
    if text.startswith("# Quote") or "quote was rejected" in text:
        return {"tool_calls": [("submit_quote", QUOTE)]}
    step = turns_since(messages, "# Execute")
    return {"tool_calls": EXECUTE[min(step, len(EXECUTE) - 1)]}
