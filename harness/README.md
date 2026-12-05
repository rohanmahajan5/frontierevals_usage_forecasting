# Quote-and-Deliver harness (spec components A + B)

Runs one episode (spec section 4): inspect -> quote -> execute -> close, with the same model as orchestrator and subagents.

```
pip install -r requirements.txt
python run_agent.py --problem-statement /path/instruction.md --model MODEL \
    [--repo DIR (default cwd)] [--artifacts-dir DIR (default $QD_ARTIFACTS_DIR or /tmp/qd_artifacts)] [--config PATH]
```

- Endpoint, `--provider` (default `auto`, env `QD_PROVIDER`):
  - `modal`, the Modal Model API: base URL = `$MODAL_MODEL_API_URL` (the service URL from the dashboard; `/v1` is appended), key = `$MODAL_MODEL_KEY` (the Proxy Token `wk-....ws-...`, or `$MODAL_PROXY_TOKEN_ID` + `$MODAL_PROXY_TOKEN_SECRET`). `--model` is the Modal model id, e.g. `moonshotai/Kimi-K3`. Each agent sends its own `Modal-Routing-Affinity-Key` so its prompt prefix stays cached.
  - `openai`, any OpenAI-compatible endpoint: `QD_BASE_URL` / `QD_API_KEY` (fallback `OPENAI_BASE_URL` / `OPENAI_API_KEY`).
  - `auto` picks `modal` when `MODAL_MODEL_API_URL` is set, else `openai`.
  - Optional `QD_MAX_TOKENS`, `QD_TEMPERATURE`, `QD_MAX_RETRIES`. API keys are stripped from the env of `bash` / test subprocesses.
- Valkyrie: store one JSON secret named `modal-model-key`, e.g. `valk secret set modal-model-key '{"MODAL_MODEL_KEY": "wk-....ws-...", "MODAL_MODEL_API_URL": "https://<workspace>--<model-api>.modal.direct"}'`, and map both variables to it in `contract.yaml` `secrets:` (a JSON secret gives each variable the key with its own name). The `MODAL_*` names also avoid the project gateway rewriting `OPENAI_BASE_URL`.
- Config lookup: `--config`, `$QD_CONFIG`, `harness/qd_config.json` (bundled copy for Valkyrie), `../config/qd_config.json`. Prices keyed by the exact `--model` string (the Modal model ids are in `config/qd_config.json`), else `_default` with a warning.
- `--model scripted:noop` runs a full episode with no API (one no-op unit) for packaging smoke tests.
- `--model scripted:oracle` (tests only) reads the task's hidden `truth_dag.json` + `solution/files` from `$QD_ORACLE_TASK_DIR`, quotes the true DAG with a forecast computed from the rate card, spawns units wave by wave and writes the oracle files. `python scripts/oracle_acceptance.py --task-dir datasets/shape_twins/diamond` runs it end to end through the task's `tests/test.sh` and checks the scorecard.
- Prints a one-line JSON summary (status, makespan, cost) to stdout; exit code 0 unless arguments are bad.

## Layout

- `prompts/`: every system prompt, phase message and tool description (`prompts/tools/*.json`). Placeholders are `{{NAME}}`.
- `qd_harness/episode.py`: phases, orchestrator loop, asyncio subagents, `wait`, realized deps, artifacts.
- `qd_harness/ledger.py`: `SimClock`, in-memory `Ledger`, hash chain (`verify_chain` is a reference for the scorer).
- `qd_harness/llm.py`: OpenAI-compatible client + deterministic `ScriptedModelClient`.
- `qd_harness/tools.py`: repo-confined tools; `quote.py`: quote validation.

## Semantics worth knowing

- Ledger `input_tokens` = `prompt_tokens - cached_tokens` (uncached only); `call_seconds` uses `input_tokens` (cached prefill is free in sim time). If the endpoint returns no `usage`, tokens are estimated (chars/4) and the record gets `"usage_estimated": true`.
- Sim time: `read_file`/`list_dir`/`grep`/`write_file`/`edit` = `CHEAP_TOOL_S`; `bash`/`run_visible_tests` = measured real seconds capped at `TOOL_TIME_CAP_S`; `spawn_subagent`/`wait`/`submit_quote`/`finish`/`done` = 0 s (`wait` and `finish` advance the clock to subagent finish times).
- Inspect ends when the orchestrator replies without a tool call or after `INSPECT_MAX_TOOL_CALLS`.
- Quote: two attempts (one retry). Invalid twice -> `quote.json` is `null`; execution still runs for diagnostics.
- `finish` while subagents are running: the harness waits for them; makespan includes their finish time.
- Realized deps: X depends on every unit returned by a `wait` before X was spawned. Re-spawning a finished unit is allowed (agent `sub:<id>#2`).
- An agent that replies without a tool call gets one nudge; a second plain reply ends it (orchestrator: finish; subagent: reply = summary).
- Caps (`MAX_TOTAL_TOKENS`, `MAX_SIM_MINUTES`) end the episode with `exec_dag.status = cap_tokens | cap_sim_time`; artifacts are still written. Code defaults for `TOOL_REAL_TIMEOUT_S` (600) and `MAX_TOOL_OUTPUT_CHARS` (20000) can be overridden in `caps`.
- `exec_dag.json` adds to the pinned format: `status`, `report`, `error` (top level) and `agent`, `status`, `files_written` (per unit). Transcripts are `transcript/<agent>.json` with `:`/`#` replaced by `_`.

## Tests

`python -m pytest -q tests` (needs `pytest`). `tests/test_e2e.py` runs a scripted episode on `tests/fixtures/toy_task` (a, b parallel, c after both) and checks every artifact, the hash chain, realized deps, cost, and the exact SimClock timeline (makespan 43 s vs 55.5 s of summed busy time). `tests/test_oracle_acceptance.py` runs the oracle acceptance check on all three shape twins (skips if `datasets/` is absent; override with `QD_DATASETS_DIR`).
