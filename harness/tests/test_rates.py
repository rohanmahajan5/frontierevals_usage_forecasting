import json
import sys
from pathlib import Path

from qd_harness.accounting.rate_card import rate_card_for
from qd_harness.config import load_config
from qd_harness.prompts import prompt_values

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import measure_rates  # noqa: E402

MODELS = ("thinkingmachines/inkling-2-small", "zai-org/GLM-5.4", "nvidia/GLM-5.3-Flash-NVFP4")


def _ledger(path, calls, model="m"):
    t, lines = 1_000.0, []
    for i, (inp, out, wall) in enumerate(calls):
        lines.append(json.dumps({"seq": i, "kind": "model", "model": model, "input_tokens": inp,
                                 "output_tokens": out, "cached_tokens": 0, "wall_start_s": t, "wall_end_s": t + wall}))
        t += wall
    path.write_text("\n".join(lines) + "\n")


def test_fit_recovers_rates(tmp_path):
    prefill, decode, overhead = 8000.0, 150.0, 0.6
    calls = [(inp, out, inp / prefill + out / decode + overhead)
             for inp, out in [(1000, 50), (20000, 400), (5000, 1200), (40000, 80), (12000, 700), (3000, 300)]]
    _ledger(tmp_path / "ledger.jsonl", calls)
    got = measure_rates.fit(measure_rates.model_calls([tmp_path / "ledger.jsonl"])["m"])
    assert abs(got["PREFILL_TPS"] - prefill) < 1 and abs(got["DECODE_TPS"] - decode) < 0.1
    assert abs(got["CALL_OVERHEAD_S"] - overhead) < 1e-3 and got["r2"] == 1.0


def test_fit_reports_unresolved_prefill_as_null(tmp_path):
    calls = [(inp, out, out / 100.0 + 0.5) for inp, out in [(1000, 50), (9000, 400), (4000, 900), (2000, 200)]]
    _ledger(tmp_path / "ledger.jsonl", calls)
    assert measure_rates.main([str(tmp_path / "ledger.jsonl"), "--min-calls", "2"]) == 0
    got = measure_rates.fit(measure_rates.model_calls([tmp_path / "ledger.jsonl"])["m"])
    assert got["PREFILL_TPS"] is None and abs(got["DECODE_TPS"] - 100.0) < 0.1


def test_model_rate_cards_cite_sources_and_override_default():
    cfg = load_config()
    default = rate_card_for(cfg, "unknown/model")
    assert "source" in cfg["rate_card"] and "source" not in default
    for model in MODELS:
        entry = cfg["model_rate_cards"][model]
        assert entry["source"]
        card = rate_card_for(cfg, model)
        assert card["DECODE_TPS"] == entry["DECODE_TPS"] and card["CHEAP_TOOL_S"] == default["CHEAP_TOOL_S"]
        assert prompt_values(cfg, model)["DECODE_TPS"] == f"{entry['DECODE_TPS']:g}"


def test_unresolved_rate_keeps_default():
    cfg = load_config()
    cfg["model_rate_cards"] = {"m": {"PREFILL_TPS": None, "DECODE_TPS": 99.0, "CALL_OVERHEAD_S": 0.2, "source": "measured"}}
    card = rate_card_for(cfg, "m")
    assert card["PREFILL_TPS"] == float(cfg["rate_card"]["PREFILL_TPS"]) and card["DECODE_TPS"] == 99.0
