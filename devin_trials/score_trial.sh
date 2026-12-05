#!/usr/bin/env bash
# Score one Devin-as-agent trial: score_trial.sh VARIANT REPO_ZIP QUOTE_JSON ACTUALS_JSON OUT_DIR
# ACTUALS_JSON: {"cost_usd": <ACUs>, "makespan_s": <wall seconds>, "source": "devin"}
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
variant="$1"; repo_zip="$2"; quote="$3"; actuals="$4"; out="$5"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/unzipped" "$work/artifacts" "$out"
unzip -q "$repo_zip" -d "$work/unzipped"
repo="$(dirname "$(find "$work/unzipped" -path '*/tabkit/reader.py' | head -1)")/.."
cp "$quote" "$work/artifacts/quote.json"
cp "$actuals" "$work/artifacts/actuals_override.json"
REPO_DIR="$repo" QD_ARTIFACTS_DIR="$work/artifacts" VERIFIER_DIR="$out" \
  bash "$ROOT/datasets/shape_twins/$variant/tests/test.sh"
