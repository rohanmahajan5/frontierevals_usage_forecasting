"""Model clients: `modal`, `openai` (any OpenAI-compatible endpoint), or `scripted:*` (tests)."""
import sys

from .. import scripted
from . import modal, openai_compat

PROVIDERS = ("auto", modal.NAME, openai_compat.NAME)


def resolve_provider(cfg, provider="auto"):
    """`auto` picks modal when its service URL env var is set, else the generic endpoint."""
    if provider not in PROVIDERS:
        raise ValueError(f"unknown provider {provider!r}; choose from {PROVIDERS}")
    if provider == "auto":
        return modal.NAME if modal.service_url(cfg) else openai_compat.NAME
    return provider


def make_client(model, cfg, provider="auto"):
    if model.startswith(scripted.PREFIX):
        return scripted.make_client(model, cfg)
    if model not in cfg["prices_usd_per_mtok"]:
        print(f"[qd] warning: no price entry for model {model!r}; using _default prices", file=sys.stderr)
    if resolve_provider(cfg, provider) == modal.NAME:
        return modal.ModalClient(cfg, model)
    return openai_compat.OpenAICompatClient(cfg, model)
