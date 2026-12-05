# Quote-and-Deliver harness (spec components A + B)

Runs one episode: **Plan -> Quote -> Execute**, with the same model as orchestrator and subagents. Plan and Quote are read-only for the orchestrator. **Grade** is the fourth step and runs outside the harness (the task's verifier, `tests/test.sh`).

```
pip install -r requirements.txt
python run_agent.py --problem-statement /path/instruction.md --model MODEL \
    [--repo DIR (default cwd)] [--artifacts-dir DIR (default $QD_ARTIFACTS_DIR or /tmp/qd_artifacts)] [--config PATH]
```

- Endpoint, `--provider` (default `auto`, env `QD_PROVIDER`):
  - `modal`, the Modal Model API: base URL = `$MODAL_MODEL_API_URL` (the service URL from the dashboard; `/v1` is appended), key = `$MODAL_MODEL_KEY` (the Proxy Token `wk-....ws-...`, or `$MODAL_PROXY_TOKEN_ID` + `$MODAL_PROXY_TOKEN_SECRET`). `--model` is the Modal model id, e.g. `moonshotai/Kimi-K3`. Each agent sends its own `Modal-Routing-Affinity-Key` so its prompt prefix stays cached.
  - `openai`, any OpenAI-compatible endpoint: `QD_BASE_URL` / `QD_API_KEY` (fallback `OPENAI_BASE_URL` / `OPENAI_API_KEY`).
  - `auto` picks `modal` when `MODAL_MODEL_API_URL` is set, else `openai`.
  - Env var names and request timeout / retries / `max_tokens` / `temperature` are in `harness_config.json`. API keys are stripped from the env of `bash` / test subprocesses.
- Valkyrie: store one JSON secret named `modal-model-key`, e.g. `valk secret set modal-model-key '{"MODAL_MODEL_KEY": "wk-....ws-...", "MODAL_MODEL_API_URL": "https://<workspace>--<model-api>.modal.direct"}'`, and map both variables to it in `contract.yaml` `secrets:` (a JSON secret gives each variable the key with its own name). The `MODAL_*` names also avoid the project gateway rewriting `OPENAI_BASE_URL`.
- Config: `qd_config.json` (rate card, caps, prices; shared with the scorer) is found via `--config`, `$QD_CONFIG`, `harness/qd_config.json` (bundled copy for Valkyrie), `../config/qd_config.json`. Prices are keyed by the exact `--model` string, else `_default` with a warning. The sim rate card is `rate_card` overlaid with `model_rate_cards[--model]` (PREFILL_TPS, DECODE_TPS, CALL_OVERHEAD_S, each entry with a `source`), else the default `rate_card` with a warning; `python scripts/measure_rates.py ledger.jsonl [...]` fits those three from the ledger's real `wall_start_s`/`wall_end_s` and prints an entry to paste in. Harness-only settings are in `harness/harness_config.json` (phase tool lists, tool time classes, plan and quote attempts, execute nudges, triggers, task-id pattern, timeouts, provider env names); a `harness` block in `qd_config.json` overrides any of them (nested objects merge key by key).
- `--model scripted:noop` runs a full episode with no API (one no-op task) for packaging smoke tests.
- `--model scripted:oracle` (tests only) reads the task's hidden `truth_dag.json` + `solution/files` from `$QD_ORACLE_TASK_DIR`, plans the true DAG, quotes tokens and minutes computed from the scripted usage and rate card, spawns each wave and waits for it in the same response, and writes the oracle files. `python scripts/oracle_acceptance.py --task-dir datasets/shape_twins/diamond` runs it end to end through the task's `tests/test.sh` and checks the scorecard.
- Prints a one-line JSON summary (status, makespan, cost) to stdout; exit code 0 unless arguments are bad.

## How an episode runs

`run_agent.py` loads config (`qd_harness/config.py`), builds the model client (`qd_harness/providers/`), and runs `qd_harness/episode.py`, which is just the step list:

- *Setup* (`phases/setup.py`, harness only): ledger and orchestrator clock at t = 0; the orchestrator gets its system prompt.
1. **Plan** (`phases/plan.py`, read-only): the orchestrator reads the repo with `list_dir` / `read_file` / `grep` (up to `INSPECT_MAX_TOOL_CALLS` reads) and calls `submit_plan`; `plan_validation.py` checks it; `plan_attempts` tries in total. The accepted plan is frozen and written to `plan.json` (`null` if invalid).
2. **Quote** (`phases/quote.py`, read-only): the orchestrator calls `submit_quote` (tokens and simulated minutes, one entry per plan task); `quote_validation.py` checks it; `quote_attempts` tries in total. The accepted quote is frozen and written to `quote.json` (`null` if invalid).
3. **Execute** (`phases/execute.py`): the orchestrator calls `spawn_subagent`, `wait`, read tools, `run_visible_tests` and `finish`. `subagent.py` runs each subagent as an asyncio task with its own clock starting at the orchestrator's time. **A subagent's conversation is exactly the `prompt` the orchestrator passed to `spawn_subagent`** (one user message) plus the subagent tool schemas; the harness adds no text. It ends at `done(summary)` or at its first reply without a tool call (that reply is the summary). A plain orchestrator reply gets `execute_nudges` nudges, then counts as `finish`. **Triggers** (`triggers/`, all off by default): before each orchestrator turn, every enabled trigger's `should_fire(state)` is checked; if any fires, the orchestrator is told and may call `update_quote` before any other tool (`quote_updates.py`). Every firing writes one line to `quote_updates.jsonl`: the new quote (`updated=true`) or the quote in force (`updated=false`); `quote.json` stays frozen.
- *Close* (`phases/close.py`, harness only): cancels anything still running and writes `plan.json`, `quote.json`, `quote_updates.jsonl`, `ledger.jsonl`, `exec_dag.json`, `transcript/`.
4. **Grade**: the task's verifier scores the artifacts and hidden tests (not part of the harness).

Every agent turn goes through `turn.py`: one model call (`accounting/ledger.py` records usage and advances that agent's `accounting/sim_clock.py` by `accounting/timing.py`), then each tool call (`tools/<name>.py`, charged by its time class from `harness_config.json`). Caps are checked in `accounting/caps.py`, cost in `accounting/pricing.py`, the hash chain in `accounting/hash_chain.py`. Episode state lives in `state.py`.

### Prompts the environment injects

All are orchestrator prompts in `prompts/` (`{{NAME}}` placeholders). Subagents get no harness prompt.

| When | Sent as | File |
|---|---|---|
| Episode start | system message | `orchestrator_system.md` |
| Start of Plan, with the job text | user message | `orchestrator_plan.md` |
| A Plan tool call beyond `INSPECT_MAX_TOOL_CALLS` | tool result | `orchestrator_plan_cap.md` |
| Plan invalid or missing, before the retry | user message | `orchestrator_plan_retry.md` |
| Start of Quote (includes time and tokens so far) | user message | `orchestrator_quote.md` |
| Quote invalid or missing, before the retry | user message | `orchestrator_quote_retry.md` |
| Start of Execute | user message | `orchestrator_execute.md`, with `orchestrator_plan_and_quote.md` (the frozen plan and quote) filled in |
| Orchestrator replies without a tool call in Execute | user message | `orchestrator_execute_nudge.md` |
| A trigger fires in Execute (off by default) | user message | `orchestrator_update_quote.md` |

Tool descriptions are the `SCHEMA` in each `qd_harness/tools/<name>.py`. Short tool results (e.g. `Plan accepted and frozen.`, `Error: ...`) are written in those tool modules.

## Layout

- `prompts/`: orchestrator prompts only.
- `harness_config.json`: harness-only settings (see above).
- `qd_harness/episode.py`, `phases/`: the step list and one module per step.
- `qd_harness/triggers/`: one module per trigger (`on_subagent_return`, `every_n_sim_minutes`); enable and parameterise them under `triggers` in `harness_config.json`.
- `qd_harness/tools/`: one module per tool (schema + implementation); `repo_fs.py` / `shell.py` are shared helpers.
- `qd_harness/accounting/`: sim clock, timing, caps, pricing, ledger, hash chain (`verify_chain` is a reference for the scorer).
- `qd_harness/providers/`: `modal.py`, `openai_compat.py`, shared response types in `base.py`.
- `qd_harness/scripted/`: no-API models (`noop`, `oracle`) for tests.

## Semantics worth knowing

- Ledger `input_tokens` = `prompt_tokens - cached_tokens` (uncached only); model-call time uses `input_tokens` (cached prefill is free in sim time). If the endpoint returns no `usage`, tokens are estimated (chars/4) and the record gets `"usage_estimated": true`.
- Tool time classes (`tool_time_class`): `cheap` = `CHEAP_TOOL_S` (`read_file`, `list_dir`, `grep`, `write_file`, `edit`); `measured` = real seconds capped at `TOOL_TIME_CAP_S` (`bash`, `run_visible_tests`); `zero` (`spawn_subagent`, `submit_plan`, `submit_quote`, `update_quote`, `done`); `jump` = clock moves to subagent finish times (`wait`, `finish`). This matches the scorer's `ZERO_TIME_TOOLS` / `JUMP_TOOLS`.
- Prompts give only the job, the tools, what each step expects, and what the actuals are (tokens and simulated minutes) and how time is measured; tool lists in them are filled from config.
- `quote_updates.jsonl`: one JSON object per trigger firing: `seq`, `sim_t_s` (orchestrator clock), `triggers`, `input_tokens_so_far` (includes cached), `output_tokens_so_far`, `updated`, `quote` (same schema as `quote.json`). Empty when no trigger is enabled. Full formats: `../INTERFACES.md`.
- `finish` while subagents are running: the harness waits for them; makespan includes their finish time.
- Realized deps: X depends on every task returned by a `wait` before X was spawned. Re-spawning a finished task is allowed (agent `sub:<id>#2`).
- Caps (`MAX_TOTAL_TOKENS`, `MAX_SIM_MINUTES`) end the episode with `exec_dag.status = cap_tokens | cap_sim_time`; artifacts are still written.
- `exec_dag.json` adds to the pinned format: `status`, `report`, `error` (top level) and `agent`, `status`, `files_written` (per task). Transcripts are `transcript/<agent>.json` with `:`/`#` replaced by `_`.

## Tests

`python -m pytest -q tests` (needs `pytest`). `tests/test_e2e.py` runs a scripted episode on `tests/fixtures/toy_task` (a, b parallel, c after both) and checks every artifact, the hash chain, realized deps, cost, the exact SimClock timeline (makespan 43 s vs 55.5 s of summed busy time), and that a subagent's transcript is only the orchestrator's prompt. `tests/test_oracle_acceptance.py` runs the oracle acceptance check on all three shape twins (skips if `datasets/` is absent; override with `QD_DATASETS_DIR`).
