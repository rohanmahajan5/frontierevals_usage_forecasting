"""Model clients: OpenAI-compatible (real) and scripted (deterministic, for tests)."""
import asyncio
import itertools
import json
import os
import sys
import uuid
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass
class Usage:
    prompt_tokens: int
    completion_tokens: int
    cached_tokens: int = 0
    estimated: bool = False


@dataclass
class ModelResponse:
    content: str | None
    tool_calls: list = field(default_factory=list)
    usage: Usage = None

    def to_message(self):
        msg = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            msg["tool_calls"] = [
                {"id": tc.id, "type": "function",
                 "function": {"name": tc.name, "arguments": tc.arguments}}
                for tc in self.tool_calls
            ]
        return msg


def estimate_tokens(messages, content, tool_calls):
    prompt_chars = len(json.dumps(messages))
    completion_chars = len(content or "") + sum(len(tc.arguments) + len(tc.name) for tc in tool_calls)
    return Usage(prompt_chars // 4, max(completion_chars // 4, 1), 0, estimated=True)


PROVIDERS = ("auto", "modal", "openai")
MODAL_URL_ENV = ("MODAL_MODEL_API_URL", "MODAL_BASE_URL")


def _modal_url():
    return next((os.environ[k] for k in MODAL_URL_ENV if os.environ.get(k)), None)


def resolve_provider(provider="auto"):
    if provider not in PROVIDERS:
        raise ValueError(f"unknown provider {provider!r}; choose from {PROVIDERS}")
    if provider == "auto":
        return "modal" if _modal_url() else "openai"
    return provider


def resolve_endpoint(provider="auto"):
    """(provider, base_url, api_key) for a real model endpoint, from env.

    modal: base_url = Model API service URL ($MODAL_MODEL_API_URL) + /v1; key = $MODAL_MODEL_KEY
           (the proxy token "wk-...ws-...") or $MODAL_PROXY_TOKEN_ID.$MODAL_PROXY_TOKEN_SECRET.
    openai: $QD_BASE_URL / $QD_API_KEY, falling back to $OPENAI_BASE_URL / $OPENAI_API_KEY.
    """
    provider = resolve_provider(provider)
    if provider == "modal":
        url = _modal_url()
        if not url:
            raise ValueError("provider modal needs MODAL_MODEL_API_URL (the Model API service URL)")
        url = url.rstrip("/")
        if not url.endswith("/v1"):
            url += "/v1"
        key = os.environ.get("MODAL_MODEL_KEY")
        if not key and os.environ.get("MODAL_PROXY_TOKEN_ID") and os.environ.get("MODAL_PROXY_TOKEN_SECRET"):
            key = f"{os.environ['MODAL_PROXY_TOKEN_ID']}.{os.environ['MODAL_PROXY_TOKEN_SECRET']}"
        if not key:
            raise ValueError("provider modal needs MODAL_MODEL_KEY "
                             "(or MODAL_PROXY_TOKEN_ID + MODAL_PROXY_TOKEN_SECRET)")
        return provider, url, key
    base_url = os.environ.get("QD_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
    api_key = os.environ.get("QD_API_KEY") or os.environ.get("OPENAI_API_KEY")
    return provider, base_url, api_key


class OpenAIModelClient:
    """OpenAI-compatible chat-completions client (Modal Model API or any other endpoint).

    Endpoint from `resolve_endpoint(provider)`; optional QD_MAX_TOKENS, QD_TEMPERATURE, QD_MAX_RETRIES.
    On Modal, each agent's requests carry a Modal-Routing-Affinity-Key so its prompt prefix stays cached.
    """

    def __init__(self, model, provider="auto"):
        from openai import AsyncOpenAI

        self.provider, base_url, api_key = resolve_endpoint(provider)
        self.base_url = base_url
        self.model = model
        self.client = AsyncOpenAI(base_url=base_url, api_key=api_key, max_retries=0, timeout=600)
        self.session = uuid.uuid4().hex[:12]
        self.max_retries = int(os.environ.get("QD_MAX_RETRIES", "4"))
        self.extra = {}
        if os.environ.get("QD_MAX_TOKENS"):
            self.extra["max_tokens"] = int(os.environ["QD_MAX_TOKENS"])
        if os.environ.get("QD_TEMPERATURE"):
            self.extra["temperature"] = float(os.environ["QD_TEMPERATURE"])

    def _headers(self, agent):
        if self.provider == "modal":
            return {"Modal-Routing-Affinity-Key": f"qd-{self.session}-{agent}"}
        return None

    async def complete(self, agent, messages, tools):
        delay = 2.0
        for attempt in range(self.max_retries + 1):
            try:
                resp = await self.client.chat.completions.create(
                    model=self.model, messages=messages, tools=tools,
                    extra_headers=self._headers(agent), **self.extra)
                break
            except Exception as exc:  # network / rate-limit / 5xx
                if attempt == self.max_retries:
                    raise
                print(f"[qd] {agent}: model call failed ({exc!r}); retry in {delay:.0f}s", file=sys.stderr)
                await asyncio.sleep(delay)
                delay *= 2
        choice = resp.choices[0].message
        tool_calls = [
            ToolCall(tc.id, tc.function.name, tc.function.arguments or "{}")
            for tc in (choice.tool_calls or [])
        ]
        usage = resp.usage
        if usage is None:
            parsed = estimate_tokens(messages, choice.content, tool_calls)
        else:
            details = getattr(usage, "prompt_tokens_details", None)
            cached = getattr(details, "cached_tokens", 0) if details else 0
            parsed = Usage(usage.prompt_tokens or 0, usage.completion_tokens or 0, cached or 0)
        return ModelResponse(choice.content, tool_calls, parsed)


class ScriptedModelClient:
    """Deterministic client. `policy(agent, messages)` returns a dict
    {"content": str|None, "tool_calls": [(name, args_dict), ...]}; usage is fixed per call."""

    def __init__(self, policy, usage=None):
        self.policy = policy
        self.usage = usage or Usage(5000, 50, 0)
        self._ids = itertools.count()

    async def complete(self, agent, messages, tools):
        await asyncio.sleep(0)
        out = self.policy(agent, messages)
        tool_calls = [
            ToolCall(f"call_{next(self._ids)}", name, json.dumps(args))
            for name, args in out.get("tool_calls", [])
        ]
        u = self.usage
        return ModelResponse(out.get("content"), tool_calls,
                             Usage(u.prompt_tokens, u.completion_tokens, u.cached_tokens))


def _last_user_text(messages):
    for msg in reversed(messages):
        if msg["role"] == "user":
            return msg["content"]
    return ""


def _turns_since_last_user(messages):
    n = 0
    for msg in reversed(messages):
        if msg["role"] == "user":
            return n
        if msg["role"] == "assistant":
            n += 1
    return n


def noop_policy(agent, messages):
    """Generic smoke-test policy (`--model scripted:noop`): one unit, no code written."""
    phase_msg = _last_user_text(messages)
    step = _turns_since_last_user(messages)
    if agent.startswith("sub:"):
        return {"tool_calls": [("done", {"summary": "noop"})]}
    if "# Phase 1: Inspect" in phase_msg:
        if step == 0:
            return {"tool_calls": [("list_dir", {"path": "."})]}
        return {"content": "Ready to quote."}
    if "# Phase 2: Quote" in phase_msg or "rejected" in phase_msg:
        unit = {"id": "noop", "brief": "Do nothing.", "files": [], "depends_on": [],
                "est_cost_usd": 0.01, "est_minutes": 0.1}
        return {"tool_calls": [("submit_quote", {"units": [unit], "total_cost_usd": 0.05,
                                                 "total_minutes": 0.5, "notes": "noop"})]}
    script = [
        [("spawn_subagent", {"unit_id": "noop", "brief": "Do nothing."})],
        [("wait", {"unit_ids": ["noop"]})],
        [("finish", {"report": "noop"})],
    ]
    return {"tool_calls": script[min(step, len(script) - 1)]}


SCRIPTED_POLICIES = {"noop": noop_policy}


def make_client(model, cfg=None, provider="auto"):
    if model == "scripted:oracle":
        from .oracle import OraclePolicy

        usage = Usage(5000, 50, 0)
        return ScriptedModelClient(OraclePolicy(cfg, model, usage), usage=usage)
    if model.startswith("scripted:"):
        return ScriptedModelClient(SCRIPTED_POLICIES[model.split(":", 1)[1]])
    if cfg is not None and model not in cfg["prices_usd_per_mtok"]:
        print(f"[qd] warning: no price entry for model {model!r}; using _default prices", file=sys.stderr)
    return OpenAIModelClient(model, provider)
