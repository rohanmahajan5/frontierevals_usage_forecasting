"""One record per model call and per tool call; held in memory, written once at close.
Each record carries sim time (scored) and real wall-clock epoch seconds (informational)."""
import json
import time

from . import caps, timing
from .hash_chain import chain
from .pricing import cost_usd, price_for
from .rate_card import rate_card_for


class Ledger:
    def __init__(self, cfg, model):
        self.cfg = cfg
        self.rate = rate_card_for(cfg, model)
        self.caps = cfg["caps"]
        self.model = model
        self.price = price_for(cfg, model)
        self.records = []
        self.total_tokens = 0

    def _append(self, agent, phase, start, end, wall=None, **fields):
        wall_start, wall_end = wall or (time.time(),) * 2
        rec = {"agent": agent, "phase": phase, "model": self.model,
               "input_tokens": 0, "output_tokens": 0, "cached_tokens": 0,
               "tool": None, "tool_real_s": None, **fields,
               "sim_start_s": start, "sim_end_s": end,
               "wall_start_s": wall_start, "wall_end_s": wall_end, "seq": len(self.records)}
        self.records.append(rec)
        return rec

    def check_token_cap(self):
        caps.check_tokens(self.caps, self.total_tokens)

    def record_model(self, agent, phase, clock, usage, wall=None):
        cached = int(usage.cached_tokens or 0)
        input_tokens = max(int(usage.prompt_tokens) - cached, 0)
        output_tokens = int(usage.completion_tokens)
        start, end = clock.advance(timing.model_call_seconds(self.rate, input_tokens, output_tokens))
        extra = {"usage_estimated": True} if usage.estimated else {}
        rec = self._append(agent, phase, start, end, wall, kind="model", input_tokens=input_tokens,
                           output_tokens=output_tokens, cached_tokens=cached, **extra)
        self.total_tokens += input_tokens + cached + output_tokens
        self.check_token_cap()
        caps.check_sim_time(self.caps, clock)
        return rec

    def record_tool(self, agent, phase, clock, tool, real_s=None, advance_to=None, fixed_seconds=None, wall=None):
        """Advance `clock` by the tool's time class; `fixed_seconds` replaces measured time (tests)."""
        cls = timing.time_class(self.cfg, tool)
        if cls == timing.JUMP:
            start, end = clock.advance_to(clock.t if advance_to is None else advance_to)
        elif cls == timing.MEASURED and real_s is not None and fixed_seconds is not None:
            start, end = clock.advance(fixed_seconds)
        else:
            start, end = clock.advance(timing.tool_seconds(self.rate, cls, real_s))
        rec = self._append(agent, phase, start, end, wall, kind="tool", tool=tool, tool_real_s=real_s)
        caps.check_sim_time(self.caps, clock)
        return rec

    def token_totals(self):
        """(input tokens including cached, output tokens) over every model call so far."""
        return (sum(r["input_tokens"] + r["cached_tokens"] for r in self.records),
                sum(r["output_tokens"] for r in self.records))

    def cost_usd(self):
        return cost_usd(self.price, self.records)

    def write(self, path):
        with open(path, "w") as f:
            for rec in chain(self.records):
                f.write(json.dumps(rec, sort_keys=True) + "\n")
