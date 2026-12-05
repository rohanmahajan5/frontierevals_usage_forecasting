# Interfaces (shared contract between harness, tasks, scorer, packaging)

Read with `quote-and-deliver-spec.md`. This file pins the concrete formats so parts can be built in parallel.

## Repo layout

```
config/qd_config.json         # band B, rate card, caps, price table (USD per 1M tokens, keyed by model name; "_default" fallback)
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

Unit ids here are the dataset's own ids; the agent's plan uses its own task ids. The scorer maps plan tasks to truth units by file overlap (`files`), falling back to names.

## Harness artifacts

Written by the harness to `$QD_ARTIFACTS_DIR` (default `/tmp/qd_artifacts`, outside the repo). The ledger and exec DAG are written only after the last model call.

Steps: Plan → Quote → Execute (harness), then Grade (verifier). In this file "the job" is the whole instruction; a "task" is one entry of the agent's plan.

- `plan.json`: the plan accepted by `submit_plan` at the end of Plan, frozen when Quote starts; JSON `null` if invalid after one retry.
  ```json
  {"tasks": [{"id": "reader", "goal": "...", "files": ["tabkit/reader.py"], "depends_on": []}]}
  ```
  Validation: unique ids, every `depends_on` id exists, no cycles, `files` (optional) is a list of strings. `files` is a lower bound of places to check, not a write scope.
- `quote.json`: the quote accepted by `submit_quote` in Quote, frozen; JSON `null` if invalid after one retry (or no plan was accepted).
  ```json
  {"total_input_tokens": 120000, "total_output_tokens": 9000, "total_minutes": 6.5,
   "tasks": [{"id": "reader", "est_input_tokens": 20000, "est_output_tokens": 1500, "est_minutes": 1.2}],
   "notes": "optional"}
  ```
  Task ids must be exactly the plan's ids. Totals cover the whole episode (Plan, Quote, Execute, every agent). Actuals: input = Σ ledger `input_tokens + cached_tokens`; output = Σ `output_tokens`; minutes = orchestrator clock at `finish` (`exec_dag.finish_s / 60`).
- `quote_updates.jsonl`: one line per trigger firing in Execute (triggers are off by default, so usually empty):
  ```json
  {"seq": 0, "sim_t_s": 120.5, "triggers": ["on_subagent_return"],
   "input_tokens_so_far": 50000, "output_tokens_so_far": 3000, "updated": true, "quote": {same shape as quote.json}}
  ```
  `sim_t_s` and the token counts (input includes cached) are taken when the trigger fires. If the orchestrator calls `update_quote` before its next other tool call, `updated=true` and `quote` is the new quote in force; otherwise `updated=false` and `quote` repeats the quote in force (null if none was accepted).
- `ledger.jsonl`: one JSON object per line, in order:
  ```json
  {"seq": 0, "agent": "orchestrator", "phase": "plan", "kind": "model",
   "model": "...", "input_tokens": 1234, "output_tokens": 56, "cached_tokens": 0,
   "tool": null, "tool_real_s": null,
   "sim_start_s": 0.0, "sim_end_s": 2.37,
   "prev_hash": "<hex or empty for seq 0>", "hash": "<hex>"}
  ```
  - `agent`: `"orchestrator"` or `"sub:<task_id>"`. `phase`: `plan` | `quote` | `execute`. `kind`: `model` | `tool`.
  - For `kind=tool`: `tool` = tool name, `tool_real_s` = measured real seconds (null for cheap tools), token fields 0.
  - `input_tokens` excludes cached tokens (`input_tokens + cached_tokens = prompt_tokens`). Records may carry `"usage_estimated": true` if the endpoint returned no usage.
  - `hash = sha256(prev_hash + canonical_json(record without "hash" and "prev_hash"))`, canonical_json = `json.dumps(obj, sort_keys=True, separators=(",", ":"))`.
- `exec_dag.json`:
  ```json
  {"tasks": [{"task_id": "parser", "planned": true, "spawn_s": 30.1, "finish_s": 210.4,
              "realized_depends_on": ["tokenizer"], "summary": "..."}],
   "finish_s": 400.2}
  ```
  The harness also writes `status` (`finished` | `cap_tokens` | `cap_sim_time` | `error`; anything but `finished` = not delivered), `report`, and per task `agent`, `status`, `files_written`. `planned` = `task_id` is in `plan.json`.
- `transcript/<agent>.json`: full message log per agent.
- `actuals_override.json` (optional, only for non-harness runs such as Devin-as-agent trials): `{"input_tokens": 120000, "output_tokens": 9000, "makespan_s": 900, "source": "devin"}`. The scorer uses it only if `ledger.jsonl` is absent and marks the scorecard `actuals_source`.

## Verifier (tests/test.sh)

Env with defaults: `REPO_DIR=/app`, `QD_ARTIFACTS_DIR=/tmp/qd_artifacts`, `VERIFIER_DIR=/logs/verifier`.
Steps: copy `hidden_tests/` into the repo, run pytest (JUnit XML per file), run `scorer.py`, write `$VERIFIER_DIR/reward.txt` (0 or 1) and `$VERIFIER_DIR/scorecard.json`. Reward format is Harbor's convention pending VERIFY against Valkyrie.
