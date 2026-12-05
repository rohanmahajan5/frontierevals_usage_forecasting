# Interfaces (shared contract between harness, tasks, scorer, packaging)

Read with `quote-and-deliver-spec.md`. This file pins the concrete formats so parts can be built in parallel.

## Repo layout

```
config/qd_config.json         # band B, rate card (`rate_card` default; `model_rate_cards` overrides PREFILL_TPS/DECODE_TPS/CALL_OVERHEAD_S per model id; `source` keys are citations), caps, price table (USD per 1M tokens, keyed by model name; "_default" fallback)
harness/                      # agent bundle: run_agent.py, orchestrator, subagents, ledger, SimClock, tools, contract.yaml
scorer/scorer.py              # canonical scorer; copied into every task's tests/ by the dataset build
datasets/<dataset>/           # Valkyrie dataset: dataset.toml, metric.py, one folder per task
analysis/                     # offline analysis over downloaded artifacts
builder/                      # sources + build scripts that generate datasets/
```

Python: stdlib only in harness/scorer where possible (plus `openai` client in harness, `pytest` in verifier). Target Python 3.10+ (no `tomllib`; config is JSON).

## Task folder

```
datasets/<dataset>/<task_id>/
  task.toml
  instruction.md               # the job, given to the orchestrator
  workdir/                     # the repo the agent works in (copied to the sandbox working dir)
    tests_visible/             # minimal smoke tests, runnable by run_visible_tests()
  tests/                       # NEVER visible to the agent
    test.sh
    scorer.py                  # copy of scorer/scorer.py
    qd_config.json             # copy of config/qd_config.json
    truth_dag.json
    hidden_tests/*.py
  solution/
    solve.sh                   # copies the oracle files into the repo
    files/...                  # oracle implementation, same relative paths as in workdir/
```

### truth_dag.json

```json
{
  "units": {
    "reader": {"files": ["tabkit/reader.py"], "depends_on": [], "tests": ["test_reader.py"]},
    "coerce": {"files": ["tabkit/coerce.py"], "depends_on": ["reader"], "tests": ["test_coerce.py"]}
  },
  "integration_tests": ["test_integration.py"],
  "derivation": "how depends_on was derived (e.g. static imports via ast)"
}
```

Unit ids here belong to the answer key. The agent's plan uses its own task ids; the scorer maps plan tasks to truth units by file overlap (`files`) and falls back to an exact id match when a task lists no known file. `test_counts` (hidden test file → tests collected with the oracle) is the pass-fraction denominator.

## Harness artifacts

Written by the harness to `$QD_ARTIFACTS_DIR` (default `/tmp/qd_artifacts`, outside the repo). The ledger and exec DAG are written only after the last model call.

- `plan.json`: the frozen plan, or JSON `null` if invalid after one retry.
  ```json
  {"tasks": [{"id": "reader", "goal": "free text", "files": ["tabkit/reader.py"], "depends_on": []}]}
  ```
  `files` is optional: places the task should at least check, not a write scope. Ids unique, deps must exist, no cycles.
- `quote.json`: the frozen initial quote (point estimates), or JSON `null` if invalid after one retry. Task ids must equal the plan's.
  ```json
  {"total_input_tokens": 400000, "total_output_tokens": 20000, "total_minutes": 12.0,
   "tasks": [{"id": "reader", "est_input_tokens": 80000, "est_output_tokens": 5000, "est_minutes": 3.0}],
   "notes": "optional"}
  ```
  Totals cover the whole job (plan, quote, orchestration, all tasks). Input tokens include cached input tokens.
- `quote_updates.jsonl` (only when triggers are enabled): one line per trigger firing.
  ```json
  {"seq": 0, "sim_t_s": 300.0, "triggers": ["on_subagent_return"], "input_tokens_so_far": 120000,
   "output_tokens_so_far": 6000, "updated": false, "quote": {"...same shape as quote.json..."}}
  ```
  `updated: false` means the model stood by the quote in force, which is repeated in `quote`.
- `ledger.jsonl`: one JSON object per line, in order:
  ```json
  {"seq": 0, "agent": "orchestrator", "phase": "plan", "kind": "model",
   "model": "...", "input_tokens": 1234, "output_tokens": 56, "cached_tokens": 0,
   "tool": null, "tool_real_s": null,
   "sim_start_s": 0.0, "sim_end_s": 2.37,
   "wall_start_s": 1796500000.12, "wall_end_s": 1796500001.98,
   "prev_hash": "<hex or empty for seq 0>", "hash": "<hex>"}
  ```
  - `agent`: `"orchestrator"` or `"sub:<task_id>"`. `phase`: `plan` | `quote` | `execute`. `kind`: `model` | `tool`.
  - Actual input tokens = `input_tokens + cached_tokens`; actual output tokens = `output_tokens`.
  - `wall_start_s`/`wall_end_s`: real wall-clock epoch seconds around the model request or tool run (informational; sim time is what is scored).
  - `"usage_estimated": true` may appear on a model record when the endpoint returned no `usage`.
  - For `kind=tool`: `tool` = tool name, `tool_real_s` = measured real seconds (null for cheap tools), token fields 0.
  - `hash = sha256(prev_hash + canonical_json(record without "hash" and "prev_hash"))`, canonical_json = `json.dumps(obj, sort_keys=True, separators=(",", ":"))`.
- `exec_dag.json`:
  ```json
  {"status": "finished",
   "tasks": [{"task_id": "parser", "planned": true, "spawn_s": 30.1, "finish_s": 210.4,
              "realized_depends_on": ["tokenizer"], "summary": "..."}],
   "finish_s": 400.2}
  ```
  Each task also carries `agent`, `status`, `files_written` and `wall_spawn_s`/`wall_finish_s` (epoch seconds); the top level also carries the orchestrator's `report`, `wall_s` (real seconds, Plan start to finish) and `execute_wall_s` (Execute start to finish). `status` other than `finished` means the episode hit a cap.
- `transcript/<agent>.json`: full message log per agent.
- `actuals_override.json` (optional, only for non-harness runs): `{"input_tokens": 0, "output_tokens": 0, "makespan_s": 900, "source": "..."}`. The scorer uses it only if `ledger.jsonl` is absent and records `source` in the scorecard.

## Verifier (tests/test.sh)

Env with defaults: `REPO_DIR=/app`, `QD_ARTIFACTS_DIR=/tmp/qd_artifacts`, `VERIFIER_DIR=/logs/verifier`.
Steps: run each hidden test file (JUnit XML), run `scorer.py`, write `$VERIFIER_DIR/scorecard.json` (raw metrics, no pass/fail band) and `reward.txt`/`reward.json` (hidden-test pass fraction only, because the platform requires a reward).
