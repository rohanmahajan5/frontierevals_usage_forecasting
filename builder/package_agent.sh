#!/usr/bin/env bash
# Assemble the uploadable agent bundle: harness/ plus the pinned config, which lives outside it.
# Usage: builder/package_agent.sh [OUT_DIR]   (default builder/dist/quote-and-deliver), then `valk agent push OUT_DIR`.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:-$root/builder/dist/quote-and-deliver}"
if [ -e "$out" ] && [ ! -f "$out/contract.yaml" -o ! -f "$out/qd_config.json" ]; then
  echo "refusing to overwrite $out: not a previous agent bundle" >&2
  exit 1
fi
rm -rf "$out"
mkdir -p "$out"
cp -R "$root/harness/." "$out/"
find "$out" -name __pycache__ -o -name .pytest_cache | xargs rm -rf
cp "$root/config/qd_config.json" "$out/qd_config.json"
echo "$out"
