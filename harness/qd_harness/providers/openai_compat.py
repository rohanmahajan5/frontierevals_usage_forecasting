"""Any OpenAI-compatible chat-completions endpoint (generic fallback provider)."""
import asyncio
import os
import sys

from .base import ModelResponse, ToolCall, Usage, estimate_usage

NAME = "openai"


def first_env(names):
    return next((os.environ[n] for n in names if os.environ.get(n)), None)


def endpoint(cfg):
    """(base_url, api_key) from the env vars listed in config providers.openai."""
    conf = cfg["harness"]["providers"][NAME]
    return first_env(conf["url_env"]), first_env(conf["key_env"])


def _parse(resp, messages):
    choice = resp.choices[0].message
    tool_calls = [ToolCall(tc.id, tc.function.name, tc.function.arguments or "{}")
                  for tc in (choice.tool_calls or [])]
    if resp.usage is None:
        return ModelResponse(choice.content, tool_calls, estimate_usage(messages, choice.content, tool_calls))
    details = getattr(resp.usage, "prompt_tokens_details", None)
    cached = (getattr(details, "cached_tokens", 0) if details else 0) or 0
    usage = Usage(resp.usage.prompt_tokens or 0, resp.usage.completion_tokens or 0, cached)
    return ModelResponse(choice.content, tool_calls, usage)


class OpenAICompatClient:
    provider = NAME

    def __init__(self, cfg, model, base_url=None, api_key=None):
        from openai import AsyncOpenAI

        if base_url is None and api_key is None:
            base_url, api_key = endpoint(cfg)
        self.request = cfg["harness"]["model_request"]
        self.model = model
        self.base_url = base_url
        self.client = AsyncOpenAI(base_url=base_url, api_key=api_key, max_retries=0,
                                  timeout=self.request["timeout_s"])
        self.extra = {k: self.request[k] for k in ("max_tokens", "temperature") if self.request.get(k) is not None}

    def headers(self, agent):
        return None

    async def complete(self, agent, messages, tools):
        delay = self.request["backoff_initial_s"]
        for attempt in range(self.request["retries"] + 1):
            try:
                resp = await self.client.chat.completions.create(
                    model=self.model, messages=messages, tools=tools,
                    extra_headers=self.headers(agent), **self.extra)
                return _parse(resp, messages)
            except Exception as exc:  # network / rate-limit / 5xx
                if attempt == self.request["retries"]:
                    raise
                print(f"[qd] {agent}: model call failed ({exc!r}); retry in {delay:g}s", file=sys.stderr)
                await asyncio.sleep(delay)
                delay *= self.request["backoff_factor"]
