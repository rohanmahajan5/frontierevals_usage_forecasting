#!/usr/bin/env bash
# For each variant: oracle must pass every hidden test; the empty workdir must fail them.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
for variant in wide chain diamond; do
  task="$ROOT/datasets/shape_twins/$variant"
  for mode in oracle empty; do
    work="$(mktemp -d)"
    cp -r "$task/environment/workdir/." "$work/repo"
    if [ "$mode" = oracle ]; then REPO_DIR="$work/repo" bash "$task/solution/solve.sh"; fi
    (cd "$work/repo" && python3 -m pytest -q tests_visible >/dev/null 2>&1) && smoke=pass || smoke=fail
    REPO_DIR="$work/repo" QD_ARTIFACTS_DIR="$work/artifacts" VERIFIER_DIR="$work/verifier" \
      bash "$task/tests/test.sh" >/dev/null
    python3 - "$work/verifier/scorecard.json" "$variant" "$mode" "$smoke" <<'PY'
import json, sys
card = json.load(open(sys.argv[1]))
files = {k: (v.get("passed", 0), v.get("tests", 0)) for k, v in card["tests"]["per_file"].items()}
print(f"{sys.argv[2]:8s} {sys.argv[3]:6s} smoke={sys.argv[4]} tests_pass={card['tests_pass']} {files}")
PY
    rm -rf "$work"
  done
done
