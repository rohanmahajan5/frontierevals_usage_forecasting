"""USD per 1M tokens, keyed by the exact --model string (else _default)."""
TOKENS_PER_PRICE_UNIT = 1_000_000


def price_for(cfg, model):
    prices = cfg["prices_usd_per_mtok"]
    entry = prices.get(model, prices["_default"])
    return {
        "input": float(entry["input"]),
        "output": float(entry["output"]),
        "cached_input": float(entry.get("cached_input", entry["input"])),
    }


def cost_usd(price, records):
    total = sum(r["input_tokens"] * price["input"] + r["cached_tokens"] * price["cached_input"]
                + r["output_tokens"] * price["output"] for r in records)
    return total / TOKENS_PER_PRICE_UNIT
