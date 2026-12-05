#!/usr/bin/env bash
# Check the task: hollowed repo fails, oracle passes, each unit's tests depend on that unit.
# Needs python3 with pytest, hypothesis, pydantic, attrs on PATH.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK="$HERE/../../datasets/hollowed/toon_format"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fail=0

run() {  # run <name> <repo>: run test.sh, print reward
  REPO_DIR="$2" VERIFIER_DIR="$TMP/v_$1" QD_ARTIFACTS_DIR="$TMP/none" \
    bash "$TASK/tests/test.sh" > "$TMP/$1.out" 2>&1 || true
  cat "$TMP/v_$1/reward.txt"
}

junit_failed() {  # junit_failed <name> <file stem>: count of failures+errors
  python3 - "$TMP/v_$1/junit/$2.xml" <<'PY'
import sys, xml.etree.ElementTree as ET
r = ET.parse(sys.argv[1]).getroot()
s = r if r.tag == "testsuite" else r.find("testsuite")
print(int(s.get("failures", 0)) + int(s.get("errors", 0)))
PY
}

# 1. hollowed repo: reward 0, every hidden test file fails
cp -r "$TASK/workdir" "$TMP/hollow"
reward=$(run hollow "$TMP/hollow")
echo "hollowed: reward=$reward"; [ "$reward" = 0 ] || fail=1
grep "pytest exit" "$TMP/hollow.out"
if grep -q "pytest exit 0" "$TMP/hollow.out"; then echo "FAIL: a hidden file passes on hollowed repo"; fail=1; fi
(cd "$TMP/hollow" && python3 -m pytest -q -p no:cacheprovider tests_visible > /dev/null 2>&1) \
  && { echo "FAIL: visible tests pass on hollowed repo"; fail=1; } || echo "visible tests fail on hollowed repo: ok"

# 2. oracle: reward 1, visible tests pass
cp -r "$TASK/workdir" "$TMP/oracle"
REPO_DIR="$TMP/oracle" bash "$TASK/solution/solve.sh"
reward=$(run oracle "$TMP/oracle")
echo "oracle: reward=$reward"; [ "$reward" = 1 ] || { fail=1; cat "$TMP/oracle.out"; }
(cd "$TMP/oracle" && python3 -m pytest -q -p no:cacheprovider tests_visible > /dev/null) \
  && echo "visible tests pass on oracle: ok" || { echo "FAIL: visible tests on oracle"; fail=1; }

# 3. per unit: oracle with only that unit hollowed -> its own tests fail
for unit in $(python3 -c "import json;print(' '.join(json.load(open('$TASK/tests/truth_dag.json'))['units']))"); do
  rm -rf "$TMP/u"; cp -r "$TMP/oracle" "$TMP/u"; rm -rf "$TMP/u/tests_hidden"
  file=$(python3 -c "import json;print(json.load(open('$TASK/tests/truth_dag.json'))['units']['$unit']['files'][0])")
  cp "$TASK/workdir/$file" "$TMP/u/$file"
  run "u_$unit" "$TMP/u" > /dev/null
  for t in $(python3 -c "import json;print(' '.join(json.load(open('$TASK/tests/truth_dag.json'))['units']['$unit']['tests']))"); do
    n=$(junit_failed "u_$unit" "${t%.py}")
    echo "only $unit hollowed: $t failing=$n"; [ "$n" -gt 0 ] || fail=1
  done
done

[ "$fail" = 0 ] && echo "VERIFY OK" || { echo "VERIFY FAILED"; exit 1; }
