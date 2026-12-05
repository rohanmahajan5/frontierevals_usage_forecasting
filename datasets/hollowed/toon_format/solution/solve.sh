#!/usr/bin/env bash
set -euo pipefail
REPO_DIR="${REPO_DIR:-/app}"
cp -r "$(cd "$(dirname "$0")" && pwd)/files/." "$REPO_DIR/"
