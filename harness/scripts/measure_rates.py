#!/usr/bin/env python3
"""Fit a model's simulated rate card from real wall times in one or more ledger.jsonl files.

    python scripts/measure_rates.py LEDGER [LEDGER ...] [--model MODEL] [--min-calls N]

Each model record gives one equation, the sim-clock formula with wall time on the left:
    wall_end_s - wall_start_s = input_tokens / PREFILL_TPS + output_tokens / DECODE_TPS + CALL_OVERHEAD_S
(input_tokens excludes cached tokens, as in the sim clock). The fit is non-negative least squares
over (1/PREFILL_TPS, 1/DECODE_TPS, CALL_OVERHEAD_S). A coefficient fitted to 0 cannot be resolved
from the data (e.g. prefill too fast to see) and is reported as null. Records with
"usage_estimated" are skipped. Prints a JSON object ready to paste into model_rate_cards.
"""
import argparse
import datetime
import itertools
import json
import sys
from pathlib import Path

FIELDS = ("PREFILL_TPS", "DECODE_TPS", "CALL_OVERHEAD_S")


def model_calls(paths, model=None):
    """{model: [(input_tokens, output_tokens, wall_seconds)]} from the ledgers' model records."""
    calls = {}
    for path in paths:
        for line in Path(path).read_text().splitlines():
            rec = json.loads(line)
            if rec.get("kind") != "model" or rec.get("usage_estimated") or "wall_start_s" not in rec:
                continue
            if model and rec.get("model") != model:
                continue
            calls.setdefault(rec.get("model"), []).append(
                (rec["input_tokens"], rec["output_tokens"], rec["wall_end_s"] - rec["wall_start_s"]))
    return calls


def _solve(a, b):
    """Gaussian elimination with partial pivoting; None if singular."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-12:
            return None
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(n):
            if r != col:
                f = m[r][col] / m[col][col]
                m[r] = [x - f * y for x, y in zip(m[r], m[col])]
    return [m[i][n] / m[i][i] for i in range(n)]


def _sse(rows, y, coef):
    return sum((yi - sum(c * x for c, x in zip(coef, row))) ** 2 for row, yi in zip(rows, y))


def nnls3(rows, y):
    """Non-negative least squares for 3 unknowns: the best feasible fit over all column subsets."""
    best = None
    for k in range(1, 4):
        for cols in itertools.combinations(range(3), k):
            a = [[sum(r[i] * r[j] for r in rows) for j in cols] for i in cols]
            b = [sum(r[i] * yi for r, yi in zip(rows, y)) for i in cols]
            sol = _solve(a, b)
            if sol is None or any(v < 0 for v in sol):
                continue
            coef = [0.0] * 3
            for c, v in zip(cols, sol):
                coef[c] = v
            sse = _sse(rows, y, coef)
            if best is None or sse < best[1]:
                best = (coef, sse)
    return best or ([0.0] * 3, _sse(rows, y, [0.0] * 3))


def fit(calls):
    rows = [(float(i), float(o), 1.0) for i, o, _ in calls]
    y = [float(w) for _, _, w in calls]
    (inv_prefill, inv_decode, overhead), sse = nnls3(rows, y)
    mean = sum(y) / len(y)
    sst = sum((v - mean) ** 2 for v in y)
    return {
        "PREFILL_TPS": round(1 / inv_prefill, 1) if inv_prefill > 0 else None,
        "DECODE_TPS": round(1 / inv_decode, 1) if inv_decode > 0 else None,
        "CALL_OVERHEAD_S": round(overhead, 3),
        "n_calls": len(y),
        "r2": round(1 - sse / sst, 4) if sst > 0 else None,
        "rmse_s": round((sse / len(y)) ** 0.5, 3),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ledgers", nargs="+")
    p.add_argument("--model", default=None, help="only this model id (default: every model in the ledgers)")
    p.add_argument("--min-calls", type=int, default=10, help="skip models with fewer model calls (default 10)")
    args = p.parse_args(argv)
    today = datetime.date.today().isoformat()
    out = {}
    for model, calls in model_calls(args.ledgers, args.model).items():
        if len(calls) < args.min_calls:
            print(f"skipping {model}: {len(calls)} model calls < --min-calls {args.min_calls}", file=sys.stderr)
            continue
        entry = fit(calls)
        unresolved = [f for f in FIELDS if entry[f] is None]
        entry["source"] = (f"measured {today}: scripts/measure_rates.py, NNLS fit of wall time over {entry['n_calls']} "
                           f"model calls in {', '.join(map(str, args.ledgers))} (r2={entry['r2']}, rmse={entry['rmse_s']} s)"
                           + (f"; not resolved by the data, use the default: {', '.join(unresolved)}" if unresolved else ""))
        out[model] = entry
    print(json.dumps(out, indent=1))
    return 0 if out else 1


if __name__ == "__main__":
    sys.exit(main())
