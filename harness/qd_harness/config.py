import json
import os
from pathlib import Path

HARNESS_DIR = Path(__file__).resolve().parent.parent

CAP_DEFAULTS = {
    "INSPECT_MAX_TOOL_CALLS": 20,
    "MAX_TOTAL_TOKENS": 2_000_000,
    "MAX_SIM_MINUTES": 120,
    "TOOL_REAL_TIMEOUT_S": 600,
    "MAX_TOOL_OUTPUT_CHARS": 20_000,
}


def config_search_paths(explicit=None):
    paths = []
    if explicit:
        paths.append(Path(explicit))
    env_path = os.environ.get("QD_CONFIG")
    if env_path:
        paths.append(Path(env_path))
    paths.append(HARNESS_DIR / "qd_config.json")
    paths.append(HARNESS_DIR.parent / "config" / "qd_config.json")
    return paths


def load_config(explicit=None):
    for path in config_search_paths(explicit):
        if path.is_file():
            cfg = json.loads(path.read_text())
            caps = dict(CAP_DEFAULTS)
            caps.update(cfg.get("caps", {}))
            cfg["caps"] = caps
            cfg["_path"] = str(path)
            return cfg
    searched = [str(p) for p in config_search_paths(explicit)]
    raise FileNotFoundError(f"qd_config.json not found; searched {searched}")


def price_for(cfg, model):
    prices = cfg["prices_usd_per_mtok"]
    entry = prices.get(model, prices["_default"])
    return {
        "input": float(entry["input"]),
        "output": float(entry["output"]),
        "cached_input": float(entry.get("cached_input", entry["input"])),
    }
