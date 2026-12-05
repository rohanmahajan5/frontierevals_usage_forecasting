"""`--model scripted:noop`: a full episode with one no-op unit and no API (smoke runs)."""
from .conversation import is_subagent, last_user_text, turns_since, turns_since_user

UNIT = {"id": "noop", "brief": "Do nothing.", "files": [], "depends_on": [], "est_cost_usd": 0.01, "est_minutes": 0.1}
QUOTE = {"units": [UNIT], "total_cost_usd": 0.05, "total_minutes": 0.5, "notes": "noop"}
EXECUTE = [
    [("spawn_subagent", {"unit_id": "noop", "prompt": "Call done with summary 'noop'."}),
     ("wait", {"unit_ids": ["noop"]})],
    [("finish", {"report": "noop"})],
]


def policy(agent, messages):
    step = turns_since_user(messages)
    if is_subagent(agent):
        return {"tool_calls": [("done", {"summary": "noop"})]}
    text = last_user_text(messages)
    if "# Plan" in text:
        return {"tool_calls": [("list_dir", {"path": "."})]} if step == 0 else {"content": "Ready to quote."}
    if text.startswith("# Quote") or "rejected" in text:
        return {"tool_calls": [("submit_quote", QUOTE)]}
    step = turns_since(messages, "# Execute")
    return {"tool_calls": EXECUTE[min(step, len(EXECUTE) - 1)]}
