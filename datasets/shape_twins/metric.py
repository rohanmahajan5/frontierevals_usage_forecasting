# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Valkyrie dataset metric: dataset score = mean reward = mean tests_pass_fraction.

Invoked as `uv run --script metric.py -i rewards.jsonl -o out.json`. Each input line is a task's
reward map (e.g. {"reward": 0.75}, where reward is the task's tests_pass_fraction) or null for a task that produced no reward.
Output (the "reward" key is Valkyrie's headline score): {"reward": <mean reward>, "n_tasks": ..., "n_missing": ..., "mean_<key>": ...}.
"""

import argparse
import json
import math


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-i", "--input", required=True)
    parser.add_argument("-o", "--output", required=True)
    args = parser.parse_args()

    rewards, missing = [], 0
    extra: dict[str, list[float]] = {}
    with open(args.input, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                missing += 1
                rewards.append(0.0)
                continue
            primary = row.get("reward", next(iter(row.values()), 0.0))
            rewards.append(float(primary))
            for key, value in row.items():
                if key == "reward" or isinstance(value, bool):
                    continue
                try:
                    number = float(value)
                except (TypeError, ValueError):
                    continue
                if math.isfinite(number):
                    extra.setdefault(key, []).append(number)

    out = {
        "reward": sum(rewards) / len(rewards) if rewards else 0.0,
        "n_tasks": float(len(rewards)),
        "n_missing": float(missing),
    }
    for key, values in sorted(extra.items()):
        out[f"mean_{key}"] = sum(values) / len(values)
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(out, handle)


if __name__ == "__main__":
    main()
