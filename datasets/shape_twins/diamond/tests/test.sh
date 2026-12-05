#!/usr/bin/env bash
# Verifier: run hidden tests per file, then score tests + harness artifacts.
set -u
TESTS_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="${REPO_DIR:-/app}"
QD_ARTIFACTS_DIR="${QD_ARTIFACTS_DIR:-/tmp/qd_artifacts}"
VERIFIER_DIR="${VERIFIER_DIR:-/logs/verifier}"
mkdir -p "$VERIFIER_DIR"
REPO_DIR="$(cd "$REPO_DIR" && pwd)"
VERIFIER_DIR="$(cd "$VERIFIER_DIR" && pwd)"
QD_ARTIFACTS_DIR="$(mkdir -p "$QD_ARTIFACTS_DIR" && cd "$QD_ARTIFACTS_DIR" && pwd)"
JUNIT_DIR="$VERIFIER_DIR/junit"
mkdir -p "$JUNIT_DIR"

if ! python3 -c "import pytest" >/dev/null 2>&1; then
  python3 -m pip install -q pytest >/dev/null 2>&1
fi

cd "$REPO_DIR"
for test_file in "$TESTS_DIR"/hidden_tests/test_*.py; do
  name="$(basename "$test_file" .py)"
  rm -f "$JUNIT_DIR/$name.xml" "$JUNIT_DIR/$name.log"
  PYTHONPATH="$REPO_DIR" PYTHONDONTWRITEBYTECODE=1 timeout 120 \
    python3 -m pytest --noconftest -p no:cacheprovider \
      -c "$TESTS_DIR/pytest.ini" --rootdir "$TESTS_DIR" \
      --junitxml="$JUNIT_DIR/$name.xml" "$test_file" > "$JUNIT_DIR/$name.log" 2>&1
done

python3 "$TESTS_DIR/scorer.py" \
  --tests-dir "$TESTS_DIR" \
  --junit-dir "$JUNIT_DIR" \
  --artifacts-dir "$QD_ARTIFACTS_DIR" \
  --out-dir "$VERIFIER_DIR"
