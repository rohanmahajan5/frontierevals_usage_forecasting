"""Renders the orchestrator prompts in harness/prompts/*.md ({{NAME}} placeholders)."""
import re

from .accounting import timing
from .accounting.rate_card import rate_card_for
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


def _fmt(x):
    return f"{x:g}"


def _names(tools):
    return ", ".join(f"`{t}`" for t in tools)


def _tool_lists(settings):
    """`<phase>_tools` and `<time class>_tools` (only tools some phase can use), from config."""
    phase_tools = settings["phase_tools"]
    values = {f"{phase}_tools": _names(tools) for phase, tools in phase_tools.items()}
    used = list(dict.fromkeys(t for tools in phase_tools.values() for t in tools))
    classes = settings["tool_time_class"]
    for cls in {*classes.values(), *timing.CLASSES}:
        values[f"{cls}_tools"] = _names(t for t in used if classes.get(t, classes["_default"]) == cls) or "none"
    return values


def prompt_values(cfg, model):
    """The model's rate card, caps and tool lists, as shown to the orchestrator."""
    values = {k: _fmt(v) for k, v in rate_card_for(cfg, model).items()}
    values.update({k: _fmt(v) for k, v in cfg["caps"].items()})
    values.update(_tool_lists(cfg["harness"]))
    values["model"] = model
    return values


def progress_values(state):
    """The orchestrator's clock and tokens so far (input includes cached)."""
    inp, out = state.ledger.token_totals()
    return {"elapsed_minutes": f"{state.orchestrator.clock.t / 60:.2f}",
            "input_tokens_so_far": inp, "output_tokens_so_far": out}
