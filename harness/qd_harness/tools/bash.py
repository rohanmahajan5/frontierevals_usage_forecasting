"""bash: run a shell command in the repository root (subagents only)."""
from .shell import run_shell

NAME = "bash"
SCHEMA = {
    "description": "Run a shell command in the repository root, e.g. to run tests. Returns the exit code and "
                   "combined stdout/stderr (truncated if long). Takes its measured run time on the simulated "
                   "clock, capped.",
    "parameters": {
        "type": "object",
        "properties": {"command": {"type": "string", "description": "The shell command to run."}},
        "required": ["command"],
    },
}


async def run(ctx, command):
    return await run_shell(ctx, str(command))
