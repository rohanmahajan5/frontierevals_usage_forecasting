#!/usr/bin/env bash
# Restore the original toon-format 1.2.0 implementation of the hollowed files.
set -euo pipefail
REPO_DIR="${REPO_DIR:-/app}"
SOLUTION_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp -r "$SOLUTION_DIR/files/." "$REPO_DIR/"
