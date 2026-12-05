"""Loads system prompts, phase messages and tool specs from harness/prompts/."""
import json
import re

from .config import HARNESS_DIR

PROMPTS_DIR = HARNESS_DIR / "prompts"
_VAR = re.compile(r"\{\{(\w+)\}\}")


def render(name, **values):
    text = (PROMPTS_DIR / f"{name}.md").read_text()

    def sub(match):
        key = match.group(1)
        if key not in values:
            raise KeyError(f"prompt '{name}' needs value for '{key}'")
        return str(values[key])

    return _VAR.sub(sub, text).strip()


def tool_specs(names):
    specs = []
    for name in names:
        spec = json.loads((PROMPTS_DIR / "tools" / f"{name}.json").read_text())
        specs.append({"type": "function", "function": spec})
    return specs
