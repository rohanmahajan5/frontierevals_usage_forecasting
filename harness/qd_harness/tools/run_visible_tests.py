"""run_visible_tests: run the repo's visible smoke tests (orchestrator only)."""
import sys

from .base import ToolResult
from .shell import run_shell

NAME = "run_visible_tests"
SCHEMA = {
    "description": "Run the repository's visible smoke tests (tests_visible/) with pytest. Returns the exit code "
                   "and output. These are only smoke tests; the hidden tests are more thorough. Takes its "
                   "measured run time on the simulated clock, capped.",
    "parameters": {"type": "object", "properties": {}, "required": []},
}


async def run(ctx):
    tests = ctx.settings["visible_tests"]
    if not (ctx.state.repo / tests["dir"]).is_dir():
        return ToolResult(f"No visible tests ({tests['dir']}/ not found).", real_s=0.0)
    return await run_shell(ctx, tests["command"].format(python=sys.executable))
