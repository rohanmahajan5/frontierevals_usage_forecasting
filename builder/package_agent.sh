#!/usr/bin/env bash
# Assemble the uploadable agent bundle: harness/ plus the pinned config, which lives outside it.
# Usage: builder/package_agent.sh [OUT_DIR]   (default builder/dist/quote-and-deliver), then `valk agent push OUT_DIR`.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:-$root/builder/dist/quote-and-deliver}"
rm -rf "$out"
mkdir -p "$out"
cp -R "$root/harness/." "$out/"
find "$out" -name __pycache__ -o -name .pytest_cache | xargs rm -rf
cp "$root/config/qd_config.json" "$out/qd_config.json"
echo "$out"
