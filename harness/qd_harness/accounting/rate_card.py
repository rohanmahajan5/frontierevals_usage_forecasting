"""The simulated rate card for one model: config `rate_card` (the default) overlaid with
`model_rate_cards[model]` (model-call fields only). `source` entries are citations, not rates."""
MODEL_FIELDS = ("PREFILL_TPS", "DECODE_TPS", "CALL_OVERHEAD_S")
SOURCE = "source"


def has_model_rate_card(cfg, model):
    return model in cfg.get("model_rate_cards", {})


def rate_card_for(cfg, model):
    card = {k: float(v) for k, v in cfg["rate_card"].items() if k != SOURCE}
    entry = cfg.get("model_rate_cards", {}).get(model, {})
    card.update({k: float(entry[k]) for k in MODEL_FIELDS if entry.get(k) is not None})
    return card
