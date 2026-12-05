"""Scripted (no-API) models: `scripted:noop` for smoke runs, `scripted:oracle` for acceptance tests only."""
from ..providers.base import Usage
from .client import ScriptedModelClient

PREFIX = "scripted:"


def make_client(model, cfg):
    usage = Usage(**cfg["harness"]["scripted_usage"])
    name = model[len(PREFIX):]
    if name == "oracle":
        from .oracle import OraclePolicy

        return ScriptedModelClient(OraclePolicy(cfg, model, usage), usage)
    if name == "noop":
        from .noop import policy

        return ScriptedModelClient(policy, usage)
    raise ValueError(f"unknown scripted model {model!r}; use scripted:noop or scripted:oracle")
