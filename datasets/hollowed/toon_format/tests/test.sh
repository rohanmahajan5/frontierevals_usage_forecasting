#!/usr/bin/env bash
# Verifier: run the hidden tests (JUnit XML per file), then score.
set -u
REPO_DIR="${REPO_DIR:-/app}"
QD_ARTIFACTS_DIR="${QD_ARTIFACTS_DIR:-/tmp/qd_artifacts}"
VERIFIER_DIR="${VERIFIER_DIR:-/logs/verifier}"
TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
JUNIT_DIR="$VERIFIER_DIR/junit"
mkdir -p "$JUNIT_DIR"

HIDDEN="$REPO_DIR/tests_hidden"
rm -rf "$HIDDEN"
cp -r "$TESTS_DIR/hidden_tests" "$HIDDEN"
cd "$REPO_DIR" || exit 1
export PYTHONPATH="$REPO_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1

TEST_FILES=$(python3 - "$TESTS_DIR/truth_dag.json" <<'PY'
import json, sys
dag = json.load(open(sys.argv[1]))
files = [t for unit in dag["units"].values() for t in unit["tests"]]
files += dag.get("integration_tests", [])
print(" ".join(dict.fromkeys(files)))
PY
)

all_pass=1
for f in $TEST_FILES; do
  name="${f%.py}"
  # Own ini + confcutdir: conftest.py/pyproject.toml written by the agent are not loaded.
  timeout 300 python3 -m pytest -q \
    -c "$TESTS_DIR/pytest.ini" --rootdir "$REPO_DIR" --confcutdir "$HIDDEN" \
    -p no:randomly --hypothesis-seed=0 \
    -o junit_family=xunit2 --junitxml="$JUNIT_DIR/$name.xml" \
    "$HIDDEN/$f" > "$JUNIT_DIR/$name.log" 2>&1
  code=$?
  echo "$f: pytest exit $code"
  [ "$code" -eq 0 ] || all_pass=0
done

if [ -f "$TESTS_DIR/scorer.py" ]; then
  # TODO: switch to the canonical args documented in scorer/scorer.py once merged.
  python3 "$TESTS_DIR/scorer.py" \
    --junit-dir "$JUNIT_DIR" \
    --artifacts-dir "$QD_ARTIFACTS_DIR" \
    --truth-dag "$TESTS_DIR/truth_dag.json" \
    --config "$TESTS_DIR/qd_config.json" \
    --out-dir "$VERIFIER_DIR"
  exit $?
fi

# Fallback until scorer.py is wired in: reward = all hidden tests pass.
echo "$all_pass" > "$VERIFIER_DIR/reward.txt"
python3 - "$JUNIT_DIR" "$all_pass" "$VERIFIER_DIR/scorecard.json" <<'PY'
import json, sys
import xml.etree.ElementTree as ET
from pathlib import Path
junit, all_pass, out = Path(sys.argv[1]), sys.argv[2] == "1", sys.argv[3]
per_file = {}
for xml in sorted(junit.glob("*.xml")):
    suite = ET.parse(xml).getroot()
    suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
    a = {k: int(suite.get(k, 0)) for k in ("tests", "failures", "errors", "skipped")}
    per_file[xml.stem + ".py"] = a
json.dump({"tests_pass": all_pass, "per_file": per_file, "scorer": "fallback"},
          open(out, "w"), indent=2)
PY
echo "reward: $all_pass"
