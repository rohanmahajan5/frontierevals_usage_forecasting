"""Loads qd_config.json (rate card, caps, prices; shared with the scorer) plus
harness_config.json (harness-only settings, exposed as cfg["harness"])."""
import json
import os
from pathlib import Path

HARNESS_DIR = Path(__file__).resolve().parent.parent
HARNESS_CONFIG = HARNESS_DIR / "harness_config.json"


def config_search_paths(explicit=None):
    paths = [Path(explicit)] if explicit else []
    if os.environ.get("QD_CONFIG"):
        paths.append(Path(os.environ["QD_CONFIG"]))
    paths.append(HARNESS_DIR / "qd_config.json")
    paths.append(HARNESS_DIR.parent / "config" / "qd_config.json")
    return paths


def _harness_defaults():
    return json.loads(HARNESS_CONFIG.read_text())


def _merge(base, override):
    """Nested dicts merge key by key; any other value in `override` replaces the base value."""
    out = dict(base)
    for key, value in override.items():
        out[key] = _merge(base[key], value) if isinstance(value, dict) and isinstance(base.get(key), dict) else value
    return out


def load_config(explicit=None):
    """qd_config.json from the search path; harness_config.json under cfg["harness"]
    (keys in a qd_config "harness" block override it)."""
    for path in config_search_paths(explicit):
        if path.is_file():
            break
    else:
        raise FileNotFoundError(f"qd_config.json not found; searched {[str(p) for p in config_search_paths(explicit)]}")
    cfg = json.loads(path.read_text())
    cfg["harness"] = _merge(_harness_defaults(), cfg.get("harness", {}))
    cfg["_path"] = str(path)
    return cfg


def secret_env_names(cfg):
    """Env vars holding API keys (configured and default names); stripped from every subprocess the agents start."""
    names = []
    for providers in (cfg["harness"]["providers"], _harness_defaults()["providers"]):
        for provider in providers.values():
            names += provider.get("key_env", []) + provider.get("token_pair_env", [])
    return list(dict.fromkeys(names))
