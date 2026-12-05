"""done: a subagent ends its work; the summary is what the orchestrator's wait returns."""
NAME = "done"
SCHEMA = {
    "description": "End your work. The summary is returned to the agent that started you.",
    "parameters": {
        "type": "object",
        "properties": {"summary": {"type": "string", "description": "Short summary of what you did."}},
        "required": ["summary"],
    },
}


async def run(ctx, summary=""):
    ctx.agent.sub.summary = str(summary)
    return "OK."
