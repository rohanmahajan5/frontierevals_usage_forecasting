"""Renders the orchestrator prompts in harness/prompts/*.md ({{NAME}} placeholders)."""
import re

from .accounting.pricing import price_for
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


def scoring_values(cfg, model):
    """Rate card, prices, band and caps, as shown to the orchestrator."""
    price = price_for(cfg, model)
    values = {k: _fmt(v) for k, v in cfg["rate_card"].items()}
    values.update({k: _fmt(v) for k, v in cfg["caps"].items()})
    values.update({
        "band_B": _fmt(cfg["band_B"]),
        "model": model,
        "price_input": _fmt(price["input"]),
        "price_cached_input": _fmt(price["cached_input"]),
        "price_output": _fmt(price["output"]),
    })
    return values
