"""Simulated durations from the rate card. Tool time classes come from config."""
ZERO, CHEAP, MEASURED, JUMP = "zero", "cheap", "measured", "jump"
CLASSES = (ZERO, CHEAP, MEASURED, JUMP)


def model_call_seconds(rate, input_tokens, output_tokens):
    return input_tokens / rate["PREFILL_TPS"] + output_tokens / rate["DECODE_TPS"] + rate["CALL_OVERHEAD_S"]


def time_class(cfg, tool):
    classes = cfg["harness"]["tool_time_class"]
    return classes.get(tool, classes["_default"])


def tool_seconds(rate, cls, real_s):
    """Duration for zero/cheap/measured tools. A measured tool that did not run counts as cheap."""
    if cls == ZERO:
        return 0.0
    if cls == MEASURED and real_s is not None:
        return min(real_s, rate["TOOL_TIME_CAP_S"])
    return rate["CHEAP_TOOL_S"]
