"""In-memory ledger with hash chain, and the per-agent SimClock (spec section 5)."""
import hashlib
import json

from .config import price_for


class CapExceeded(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def record_hash(prev_hash, record):
    body = {k: v for k, v in record.items() if k not in ("hash", "prev_hash")}
    payload = prev_hash + canonical_json(body)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_chain(records):
    prev = ""
    for i, rec in enumerate(records):
        if rec.get("seq") != i or rec.get("prev_hash") != prev:
            return False
        if rec.get("hash") != record_hash(prev, rec):
            return False
        prev = rec["hash"]
    return True


class SimClock:
    def __init__(self, start=0.0):
        self.t = float(start)

    def advance(self, seconds):
        start = self.t
        self.t = start + float(seconds)
        return start, self.t

    def advance_to(self, t):
        start = self.t
        self.t = max(self.t, float(t))
        return start, self.t


class Ledger:
    """Records every model call and tool call. Held in memory; written once in phase 4."""

    def __init__(self, cfg, model):
        self.rate = cfg["rate_card"]
        self.caps = cfg["caps"]
        self.model = model
        self.price = price_for(cfg, model)
        self.records = []
        self.total_tokens = 0

    def model_call_seconds(self, input_tokens, output_tokens):
        rate = self.rate
        prefill = input_tokens / rate["PREFILL_TPS"]
        decode = output_tokens / rate["DECODE_TPS"]
        return prefill + decode + rate["CALL_OVERHEAD_S"]

    def tool_sim_seconds(self, real_s):
        if real_s is None:
            return self.rate["CHEAP_TOOL_S"]
        return min(real_s, self.rate["TOOL_TIME_CAP_S"])

    def _append(self, rec):
        rec["seq"] = len(self.records)
        self.records.append(rec)
        return rec

    def _check_sim_cap(self, clock):
        if clock.t > self.caps["MAX_SIM_MINUTES"] * 60.0:
            raise CapExceeded("sim_time")

    def check_token_cap(self):
        if self.total_tokens > self.caps["MAX_TOTAL_TOKENS"]:
            raise CapExceeded("tokens")

    def record_model(self, agent, phase, clock, usage):
        cached = int(usage.cached_tokens or 0)
        input_tokens = max(int(usage.prompt_tokens) - cached, 0)
        output_tokens = int(usage.completion_tokens)
        seconds = self.model_call_seconds(input_tokens, output_tokens)
        start, end = clock.advance(seconds)
        rec = {
            "agent": agent, "phase": phase, "kind": "model", "model": self.model,
            "input_tokens": input_tokens, "output_tokens": output_tokens, "cached_tokens": cached,
            "tool": None, "tool_real_s": None,
            "sim_start_s": start, "sim_end_s": end,
        }
        if usage.estimated:
            rec["usage_estimated"] = True
        self._append(rec)
        self.total_tokens += input_tokens + cached + output_tokens
        self.check_token_cap()
        self._check_sim_cap(clock)
        return rec

    def record_tool(self, agent, phase, clock, tool, real_s=None, sim_seconds=None, advance_to=None):
        """Advance `clock` for a tool call and record it.

        Default: CHEAP_TOOL_S if real_s is None, else min(real_s, TOOL_TIME_CAP_S).
        `sim_seconds` overrides the duration (0 for control tools); `advance_to` moves the
        clock to an absolute time (wait).
        """
        if advance_to is not None:
            start, end = clock.advance_to(advance_to)
        else:
            seconds = self.tool_sim_seconds(real_s) if sim_seconds is None else sim_seconds
            start, end = clock.advance(seconds)
        rec = {
            "agent": agent, "phase": phase, "kind": "tool", "model": self.model,
            "input_tokens": 0, "output_tokens": 0, "cached_tokens": 0,
            "tool": tool, "tool_real_s": real_s,
            "sim_start_s": start, "sim_end_s": end,
        }
        self._append(rec)
        self._check_sim_cap(clock)
        return rec

    def cost_usd(self):
        price = self.price
        total = 0.0
        for rec in self.records:
            total += rec["input_tokens"] * price["input"]
            total += rec["cached_tokens"] * price["cached_input"]
            total += rec["output_tokens"] * price["output"]
        return total / 1_000_000

    def chained_records(self):
        out = []
        prev = ""
        for rec in self.records:
            chained = dict(rec)
            chained["prev_hash"] = prev
            chained["hash"] = record_hash(prev, chained)
            prev = chained["hash"]
            out.append(chained)
        return out

    def write(self, path):
        with open(path, "w") as f:
            for rec in self.chained_records():
                f.write(json.dumps(rec, sort_keys=True) + "\n")
