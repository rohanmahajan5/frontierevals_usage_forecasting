"""Provider-neutral response types."""
import json
from dataclasses import dataclass, field

CHARS_PER_TOKEN = 4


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
            msg["tool_calls"] = [{"id": tc.id, "type": "function",
                                  "function": {"name": tc.name, "arguments": tc.arguments}}
                                 for tc in self.tool_calls]
        return msg


def estimate_usage(messages, content, tool_calls):
    """Fallback when an endpoint returns no `usage`; marked estimated in the ledger."""
    prompt = len(json.dumps(messages)) // CHARS_PER_TOKEN
    completion = len(content or "") + sum(len(tc.arguments) + len(tc.name) for tc in tool_calls)
    return Usage(prompt, max(completion // CHARS_PER_TOKEN, 1), 0, estimated=True)
