"""Deterministic model client: a policy returns tool calls; usage is fixed per call."""
import asyncio
import itertools
import json

from ..providers.base import ModelResponse, ToolCall, Usage


class ScriptedModelClient:
    """`policy(agent, messages)` returns {"content": str|None, "tool_calls": [(name, args), ...]}."""
    provider = "scripted"

    def __init__(self, policy, usage):
        self.policy = policy
        self.usage = usage
        self._ids = itertools.count()

    async def complete(self, agent, messages, tools):
        await asyncio.sleep(0)
        out = self.policy(agent, messages)
        calls = [ToolCall(f"call_{next(self._ids)}", n, json.dumps(a)) for n, a in out.get("tool_calls", [])]
        u = self.usage
        return ModelResponse(out.get("content"), calls, Usage(u.prompt_tokens, u.completion_tokens, u.cached_tokens))
