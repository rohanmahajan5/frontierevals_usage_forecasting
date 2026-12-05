"""The two steps every agent repeats: one model call, then its tool calls."""
import json
import time

from . import progress
from .accounting.caps import CapExceeded
from .tools import TOOLS, specs
from .tools.base import ToolContext, ToolError, ToolResult


async def model_turn(state, agent, phase, tool_names):
    """Call the model with the agent's conversation; record usage and advance its clock."""
    if state.abort_reason:
        raise CapExceeded(state.abort_reason)
    state.ledger.check_token_cap()
    wall_start = time.time()
    resp = await state.client.complete(agent=agent.name, messages=agent.messages, tools=specs(tool_names))
    wall = (wall_start, time.time())
    agent.messages.append(resp.to_message())
    rec = state.ledger.record_model(agent.name, phase, agent.clock, resp.usage, wall=wall)
    progress.model(state, agent, phase, rec, resp)
    return resp


def say(agent, text):
    agent.messages.append({"role": "user", "content": text})


def reply(agent, tool_call, text):
    agent.messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": text})


def parse_args(tool_call):
    try:
        args = json.loads(tool_call.arguments or "{}")
    except json.JSONDecodeError as exc:
        raise ToolError(f"arguments are not valid JSON: {exc}")
    if not isinstance(args, dict):
        raise ToolError("arguments must be a JSON object")
    return args


async def _execute(state, agent, name, args, allowed):
    if name not in allowed:
        return ToolResult(f"Error: tool '{name}' is not available now. Available: {', '.join(allowed)}")
    try:
        result = await TOOLS[name].run(ToolContext(state, agent), **args)
    except ToolError as exc:
        return ToolResult(f"Error: {exc}")
    except TypeError as exc:
        return ToolResult(f"Error: bad arguments for {name}: {exc}")
    return result if isinstance(result, ToolResult) else ToolResult(result)


async def run_tool(state, agent, phase, name, args, allowed):
    """Run one tool, charge its sim time to the agent's clock, return its output."""
    wall_start = time.time()
    result = await _execute(state, agent, name, args, allowed)
    rec = state.ledger.record_tool(agent.name, phase, agent.clock, name, real_s=result.real_s,
                                   advance_to=result.advance_to, fixed_seconds=state.fixed_tool_seconds,
                                   wall=(wall_start, time.time()))
    progress.tool(state, agent, phase, name, args, rec, result.output)
    return result.output


async def call_tool(state, agent, phase, tool_call, allowed):
    """Run a tool call from the model and append its result to the conversation."""
    try:
        args = parse_args(tool_call)
    except ToolError as exc:
        rec = state.ledger.record_tool(agent.name, phase, agent.clock, tool_call.name)
        progress.tool(state, agent, phase, tool_call.name, {}, rec, f"Error: {exc}")
        reply(agent, tool_call, f"Error: {exc}")
        return
    reply(agent, tool_call, await run_tool(state, agent, phase, tool_call.name, args, allowed))
