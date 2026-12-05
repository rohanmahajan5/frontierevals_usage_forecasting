#!/usr/bin/env bash
# One-command local Valkyrie run (local Tracker + Docker sandboxes). See docs/platform_notes.md §9.
# Usage: scripts/local_run.sh <dataset_dir> <task> <model> [extra `valk run start` args...]
#   scripts/local_run.sh datasets/shape_twins diamond scripted:oracle
#   scripts/local_run.sh datasets/shape_twins diamond moonshotai/Kimi-K3 -k modal_url https://<ws>--<api>.modal.direct
# Env: VALKYRIE_DIR (default ~/Valkyrie, after `make install`), MODAL_MODEL_KEY (real models), OUT (results dir, default ~/qd_runs/<model>).
# scripted:* models get the task's truth_dag.json + solution/ baked into a throwaway bundle copy only.
set -euo pipefail
[ $# -ge 3 ] || { sed -n 3,6p "$0"; exit 2; }
dataset="$(cd "$1" && pwd)"; task="$2"; model="$3"; shift 3
root="$(cd "$(dirname "$0")/.." && pwd)"
vdir="${VALKYRIE_DIR:-$HOME/Valkyrie}"
tracker=http://127.0.0.1:8000
work="$(mktemp -d /tmp/qd_local_run.XXXXXX)"
out="${OUT:-$HOME/qd_runs/$(echo "$model" | tr '/:' '__')}"
[ -d "$dataset/$task" ] || { echo "no task $dataset/$task" >&2; exit 1; }

# Local secrets are keyed by env var name and read only when the Tracker starts.
envfile="$vdir/.env"; touch "$envfile"
key="${MODAL_MODEL_KEY:-}"
if ! grep -q '^MODAL_MODEL_KEY=' "$envfile"; then
  if [ -z "$key" ]; then
    case "$model" in scripted:*) key=dummy-not-used ;; *) echo "set MODAL_MODEL_KEY (Modal proxy token wk-...ws-...)" >&2; exit 1 ;; esac
  fi
  echo "MODAL_MODEL_KEY=$key" >> "$envfile"
  if curl -s -o /dev/null "$tracker"; then
    echo "added MODAL_MODEL_KEY to $envfile: restart the Tracker (Ctrl+C, then valk tracker start) and rerun" >&2; exit 1
  fi
fi

if ! curl -s -o /dev/null "$tracker"; then
  echo "starting local Tracker (log: $work/tracker.log)"
  (cd "$vdir" && exec nohup valk tracker start) > "$work/tracker.log" 2>&1 < /dev/null &
  for _ in $(seq 120); do curl -s -o /dev/null "$tracker" && break; sleep 2; done
  curl -s -o /dev/null "$tracker" || { tail -20 "$work/tracker.log"; exit 1; }
fi
valk profile use local >/dev/null

bundle="$work/bundle"
"$root/builder/package_agent.sh" "$bundle" >/dev/null
case "$model" in scripted:*)
  mkdir -p "$bundle/oracle_task/tests"
  cp "$dataset/$task/tests/truth_dag.json" "$bundle/oracle_task/tests/"
  cp -R "$dataset/$task/solution" "$bundle/oracle_task/"
  sed -i 's#^  QD_ARTIFACTS_DIR=/tmp/qd_artifacts$#  QD_ARTIFACTS_DIR=/tmp/qd_artifacts QD_ORACLE_TASK_DIR=/bundle/quote-and-deliver/oracle_task#' "$bundle/contract.yaml"
  grep -q QD_ORACLE_TASK_DIR "$bundle/contract.yaml" || { echo "could not inject QD_ORACLE_TASK_DIR" >&2; exit 1; }
esac
valk agent push "$bundle" >/dev/null

ds="$work/ds"; mkdir -p "$ds"
cp -R "$dataset/$task" "$ds/$task"
cp "$dataset/metric.py" "$ds/"

start_log="$work/run_start.log"
valk run start --agent quote-and-deliver --dataset "$ds" --model "$model" --provider docker --concurrency 1 "$@" 2>&1 | tee "$start_log"
run_id="$(grep -oE '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}' "$start_log" | head -1)"
[ -n "$run_id" ] || { echo "no run ID in valk output" >&2; exit 1; }

while :; do
  progress="$(valk run show "$run_id" 2>&1 | grep -E '^ *Progress' || true)"
  case "$progress" in *100.0%*) break ;; esac
  sleep 10
done
valk run show "$run_id" | tail -3

rm -rf "$out"; mkdir -p "$out"
valk run download "$run_id" --output "$out" >/dev/null
echo "run $run_id -> $out"
v="$out/$task/verifier_output/verifier"
if [ -f "$v/reward.json" ]; then
  echo "reward.json: $(cat "$v/reward.json")"
  python3 - "$v/scorecard.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1]))
print({k: c.get(k) for k in ("tests_pass_fraction", "tests_pass", "plan_valid", "quote_valid", "episode_ok")})
print({q: (e or {}).get("log_err") for q, e in (c.get("quote_vs_actual") or {}).items()})
PY
else
  echo "no reward.json: see $out and valk run show $run_id" >&2; exit 1
fi
