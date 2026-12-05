#!/usr/bin/env bash
set -euo pipefail
cp -r "$(cd "$(dirname "$0")" && pwd)/files/." "${REPO_DIR:-/app}/"
