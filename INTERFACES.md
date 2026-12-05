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

Unit IDs here are the *task's* ids; the agent's quote may use its own ids. The scorer maps quote units to truth units by file overlap (`files`).

## Harness artifacts

Written by the harness to `$QD_ARTIFACTS_DIR` (default `/tmp/qd_artifacts`, outside the repo). The ledger and exec DAG are written only after the last model call.

- `quote.json`: the accepted quote (spec section 6 schema) or JSON `null` if invalid after one retry.
- `ledger.jsonl`: one JSON object per line, in order:
  ```json
  {"seq": 0, "agent": "orchestrator", "phase": "inspect", "kind": "model",
   "model": "...", "input_tokens": 1234, "output_tokens": 56, "cached_tokens": 0,
   "tool": null, "tool_real_s": null,
   "sim_start_s": 0.0, "sim_end_s": 2.37,
   "prev_hash": "<hex or empty for seq 0>", "hash": "<hex>"}
  ```
  - `agent`: `"orchestrator"` or `"sub:<unit_id>"`. `phase`: `inspect` | `quote` | `execute`. `kind`: `model` | `tool`.
  - For `kind=tool`: `tool` = tool name, `tool_real_s` = measured real seconds (null for cheap tools), token fields 0.
  - `input_tokens` excludes cached tokens (`input_tokens + cached_tokens = prompt_tokens`). Records may carry `"usage_estimated": true` if the endpoint returned no usage.
  - `hash = sha256(prev_hash + canonical_json(record without "hash" and "prev_hash"))`, canonical_json = `json.dumps(obj, sort_keys=True, separators=(",", ":"))`.
- `exec_dag.json`:
  ```json
  {"units": [{"unit_id": "parser", "planned": true, "spawn_s": 30.1, "finish_s": 210.4,
              "realized_depends_on": ["tokenizer"], "summary": "..."}],
   "finish_s": 400.2}
  ```
  The harness also writes `status` (`finished` | `cap_tokens` | `cap_sim_time` | `error`; anything but `finished` = not delivered), `report`, and per unit `agent`, `status`, `files_written`.
- `transcript/<agent>.json`: full message log per agent.
- `actuals_override.json` (optional, only for non-harness runs such as Devin-as-agent trials): `{"cost_usd": 1.23, "makespan_s": 900, "source": "devin"}`. The scorer uses it only if `ledger.jsonl` is absent and marks the scorecard `actuals_source`.

## Verifier (tests/test.sh)

Env with defaults: `REPO_DIR=/app`, `QD_ARTIFACTS_DIR=/tmp/qd_artifacts`, `VERIFIER_DIR=/logs/verifier`.
Steps: copy `hidden_tests/` into the repo, run pytest (JUnit XML per file), run `scorer.py`, write `$VERIFIER_DIR/reward.txt` (0 or 1) and `$VERIFIER_DIR/scorecard.json`. Reward format is Harbor's convention pending VERIFY against Valkyrie.
