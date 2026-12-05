"""Tool registry. One module per tool: NAME, SCHEMA (sent to the model) and async run(ctx, **args).
Which phase may use which tool, and each tool's sim-time class, are in config (harness section)."""
from . import (bash, done, edit, finish, grep, list_dir, read_file, run_visible_tests, spawn_subagent,
               submit_plan, submit_quote, update_quote, wait, write_file)

TOOLS = {m.NAME: m for m in (list_dir, read_file, grep, write_file, edit, bash, run_visible_tests,
                             spawn_subagent, wait, finish, done, submit_plan, submit_quote, update_quote)}


def specs(names):
    return [{"type": "function", "function": {"name": n, **TOOLS[n].SCHEMA}} for n in names]
