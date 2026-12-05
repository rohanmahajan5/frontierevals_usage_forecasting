# Platform notes: Valkyrie, Harbor layout, Modal

Answers to every VERIFY item in `quote-and-deliver-spec.md` section 2, checked against the Valkyrie docs
(<https://docs.valkyrie.vals.ai/llms.txt>) and the Valkyrie Tracker source (github.com/vals-ai/Valkyrie, CLI 2026.12.2).
"Doc" = public docs page, "Src" = Tracker/SDK source file that implements the behavior.

## TL;DR for other workstreams

| Question | Answer | Action for us |
|---|---|---|
| Reward path | `/logs/verifier/reward.json` (preferred) or `/logs/verifier/reward.txt` | `test.sh` writes both |
| Float reward? | Yes. Any finite number; `reward.json` may hold several named numbers | `reward` = `tests_pass_fraction`; all other metrics stay in `scorecard.json` |
| `tests/` visible to agent? | No. Uploaded to `/tests` only at grading, after the agent finishes | Reference hidden tests as `/tests/...` in `test.sh` |
| Egress to model | Public by default; allowlist via `[agent].allowed_hosts` (hosted only) | Templates use public; allowlist `*.modal.direct` once hosted |
| Per-task time limit | `[agent].timeout_sec` (generation), `[verifier].timeout_sec` (grading, default 600) | Template: 3600 / 600 |
| `metric.py` I/O | `uv run --script metric.py -i rewards.jsonl -o out.json`; JSONL of reward maps or `null`; output = non-empty JSON object of finite numbers | Implemented: `{"reward": <mean>, ...}` (`reward` = headline score) |
| Artifact limits | 10 `output_artifacts`, 250 MiB each + 250 MiB total; `final_output` archived separately | Ship the whole `/tmp/qd_artifacts` as `final_output` + 3 single files |
| Scorecard retrieval | `/logs/verifier/` is saved after grading as the `verifier_output` artifact | `test.sh` writes `/logs/verifier/scorecard.json` |
| Modal usage | OpenAI-compatible `usage`; streamed: final chunk carries usage | Harness reads `usage`, falls back to tokenizer estimate |
| Modal prices | USD / Mtok, table below | Fill `config/qd_config.json` `prices` once the model is chosen |

## 1. How `tests/test.sh` reports a reward

- Path: the verifier reads `/logs/verifier/reward.json` first, then falls back to `/logs/verifier/reward.txt`.
  - Src: `services/tracker/src/tracker/services/datasets/grading.py` (`REWARD_JSON_PATH`, `REWARD_TEXT_PATH`, `download_rewards`).
  - Doc: <https://docs.valkyrie.vals.ai/benchmarks/datasets.md> (task format, "Grading").
- `reward.txt`: one number. Parsed as `{"reward": <float>}`.
- `reward.json`: a JSON object of named numbers, e.g. `{"reward": 0.75}`. Ours: `reward` = `tests_pass_fraction` only; every other metric stays in `scorecard.json`.
  - Src: `services/tracker/src/tracker/services/datasets/rewards.py` (`parse_rewards`, `normalize_rewards`).
- Floats: allowed. Ints, floats and numeric strings are converted to finite floats; booleans, NaN and Inf are rejected.
- Exit code of `test.sh` is not the reward. A missing reward file = grading error for the task.
- Recommendation (keeps INTERFACES.md unchanged): `reward.txt` holds `0` or `1` (all hidden tests pass), and
  `reward.json` holds `{"reward": <0|1>, ...scorecard numbers}` so the run's metric table shows them too.
- Optional `[verifier].result_file` puts a details file into the run results, but it must follow the Valkyrie
  `TaskEvaluation` schema (`valkyrie.sdk.grader_output`). Our scorecard does not, so we do not set it.

## 2. Is `tests/` absent from the sandbox during the agent run?

- Yes. The Tracker uploads the task's `tests/` folder to `/tests` and runs `/tests/test.sh` in `grade_task`, which
  runs after the agent's `run_cmd` has exited and after artifacts are saved.
  - Src: `grading.py` (`TESTS_DIR = "/tests"`, `TEST_SCRIPT_PATH = "/tests/test.sh"`, `grade_task`).
  - Doc: <https://docs.valkyrie.vals.ai/benchmarks/datasets.md>: "tests/ ... copied in for grading".
- While the agent runs, the sandbox has the image built from `environment/Dockerfile` and `instruction.md`.
  - The starting repo lives in `environment/workdir/` and the Dockerfile copies it to `/app`: `valk dataset push` drops a top-level `workdir/`.
  - Doc: <https://docs.valkyrie.vals.ai/benchmarks/datasets.md> ("Put files in the working directory").
- `solution/` is never uploaded for agent runs.
- Shared mode (default): the verifier runs in the same sandbox after the agent, so it sees the agent's edits in the workdir.
- `test.sh` must therefore reference hidden tests and the scorer via `/tests/...` (or `$(dirname "$0")`).
- Agent artifacts are readable live during the run, so nothing secret should be written to `/tmp/qd_artifacts`.
  - Doc: <https://docs.valkyrie.vals.ai/agents/agent-contract.md>.

## 3. Egress from the sandbox to the model endpoint

- Default: the agent phase has public network (`network_mode = "public"`), so Modal is reachable with no config.
- Allowlist: `[agent] network_mode = "allowlist"` + `allowed_hosts = ["*.modal.direct"]` (leading `*.` wildcard supported).
  - Src: `services/tracker/src/tracker/services/datasets/config.py`, `egress.py`.
  - Doc: <https://docs.valkyrie.vals.ai/benchmarks/datasets.md> (`[agent]`, `[egress]`).
- Valkyrie auto-adds inference hosts only for its known providers (OpenAI, Anthropic, Google, OpenRouter env vars). Modal is not on that list.
- Gateway gotcha: on a project with the Valkyrie model gateway, the Tracker rewrites `OPENAI_BASE_URL`/`OPENAI_API_KEY`
  to the gateway unless `OPENAI_BASE_URL` is supplied as a secret.
  - Src: `services/tracker/src/tracker/egress_proxy/client.py` (`route_providers_through_gateway`).
  - Action: put both `OPENAI_BASE_URL` (Modal URL + `/v1`) and `OPENAI_API_KEY` in one Valkyrie secret (JSON object secret).
- Local Docker sandboxes need unrestricted (`"*"`) access in every stage; allowlists are refused.
  - Doc: <https://docs.valkyrie.vals.ai/self-hosting/local-tracker.md>. Keep templates on public for local runs.

## 4. Per-task time limits in `task.toml`

- `[agent] timeout_sec`: generation limit for the agent's `run_cmd`. Setup, install and grading do not count.
- `[verifier] timeout_sec`: grading limit, default 600 s.
- `[environment]` build/setup timeouts are separate.
- Overall task wall limit: 166 h, Modal sandboxes cap at 24 h.
  - Doc: <https://docs.valkyrie.vals.ai/runs/time-limits.md>.
- Our harness also enforces `MAX_SIM_MINUTES` (simulated clock), independent of wall time.

## 5. What `metric.py` receives and must return

- Command: `uv run --script metric.py -i <input.jsonl> -o <output.json>` from the dataset root.
  - Src: `services/tracker/src/metric_process.py`, `packages/valkyrie-sdk/src/valkyrie/sdk/metric_script.py`.
  - Doc: <https://docs.valkyrie.vals.ai/benchmarks/datasets.md> ("Dataset metric").
- Input: one line per task, a reward map (`{"reward": 1.0, ...}`) or `null` for a task with no reward (errored).
- Output: a non-empty JSON object of finite numbers.
- Headline score: the `reward` key, or the only key if there is just one, and only when it is in [0, 1].
  - Src: `services/tracker/src/tracker/services/datasets/rewards.py` (`primary_score`).
- Limits: script 256 KiB, input 5 MiB, output 64 KiB, 300 s.
- Without a `metric.py`, the Tracker uses the mean of the first reward value, `null` counted as 0.
- Ours (`datasets/*/metric.py`): `reward` = mean over all lines with `null` = 0, plus the mean of every other numeric key present.

## 6. Artifact limits

- `final_output`: one directory or file, archived to `agent_output.zip`.
- `output_artifacts`: at most 10 entries per task. 250 MiB per artifact and 250 MiB total.
- Saved after `run_cmd` exits, even when it fails, and before grading.
  - Doc: <https://docs.valkyrie.vals.ai/agents/agent-contract.md>.
- After grading, `/logs/verifier/` is saved as the `verifier_output` artifact.
  - Src: `services/tracker/src/tracker/services/datasets/artifacts.py` (`collect_verifier_output`).
- Download: `valk run download <run-id> -o <dir>`; results table: `valk run results <run-id>`.
  - Doc: <https://docs.valkyrie.vals.ai/runs/results-and-outputs.md>.

## 7. Modal OpenAI-compatible endpoints: `usage` and pricing

- Endpoint: `<model-api-url>/v1/chat/completions`, OpenAI request/response schema.
- Auth: `Authorization: Bearer <proxy-token-id>.<proxy-token-secret>` (token looks like `wk-<id>.ws-<secret>`).
  - Doc: <https://modal.com/docs/guide/model-apis.md>, <https://modal.com/docs/guide/endpoints.md>.
- `usage`: responses follow the OpenAI schema (`usage.prompt_tokens`, `usage.completion_tokens`). Streamed responses report
  token usage in the final streamed chunk. Cached-token reporting (`prompt_tokens_details.cached_tokens`) is not documented: verify on first call.
  - Doc: <https://modal.com/docs/guide/endpoints.md>, <https://modal.com/docs/guide/endpoint-integrations.md>.
- Harness rule (spec section 2): use `usage` when present, else count with a tokenizer and record `usage_estimated: true`.

### Modal Model API prices (USD per million tokens)

Source: <https://modal.com/docs/guide/model-api-pricing.md>, retrieved 2026-12-05.

| Model | Input | Cached input | Output |
|---|---|---|---|
| GLM 5.3 Flash (FP4) | 0.15 | 0.03 | 0.50 |
| DeepSeek V4.1 Flash 1017 | 0.25 | 0.005 | 1.00 |
| DeepSeek V4.1 Flash 1017 EU | 0.375 | 0.0075 | 1.50 |
| DeepSeek V4.1 Flash 1017 Fast | 0.50 | 0.01 | 2.00 |
| Inkling 2 Small | 0.30 | 0.03 | 1.00 |
| DeepSeek V4.1 Flash | 0.30 | 0.03 | 1.20 |
| GLM 5.3 Flash | 0.45 | 0.09 | 1.50 |
| Muse Spark Open | 1.25 | 0.15 | 4.25 |
| GLM 5.3 | 1.40 | 0.26 | 4.40 |
| GLM 5.4 | 1.40 | 0.26 | 4.40 |
| Inkling NVFP4 | 1.20 | 0.27 | 5.00 |
| Qwen3.8-Max | 2.00 | 0.25 | 6.00 |
| Qwen3.8-Max VL | 2.00 | 0.25 | 6.00 |
| Kimi K3.1 Pro | 2.00 | 0.20 | 10.00 |
| Kimi K3 | 3.00 | 0.30 | 15.00 |

- `config/qd_config.json` keeps its `$1 / $0.25 / $4` default. Not changed in this PR.
- The exact `model` string for requests is shown on each model's Modal page. Confirm once keys arrive.

## 8. Packaging in this repo

- Agent bundle: `harness/contract.yaml`. `final_output` = `/tmp/qd_artifacts` (includes `transcript/`), plus
  `quote.json`, `ledger.jsonl`, `exec_dag.json` as individual artifacts.
- Scorecard: written by `tests/test.sh` to `/logs/verifier/scorecard.json`, downloaded under `verifier_output/`.
  It cannot be an agent `output_artifact` because agent artifacts are saved before grading.
- Task template: `builder/templates/task.toml` + `builder/templates/Dockerfile` (goes in `<task>/environment/`). Dataset manifest: `builder/templates/dataset.toml` +
  `builder/make_dataset_toml.py` (computes task digests once task folders exist; a `dataset.toml` with no tasks is rejected).
- `dataset.toml` pins tasks by `[task].name`, so every `task.toml` needs `[task] name = "quote-and-deliver/<id>"`
  (lowercase `org/name`). Verified: the generator produced valid digests for the three shape-twin folders once names were added.
- `instruction.md` lands at `<workdir>/instruction.md` (`/app/instruction.md`), i.e. inside the repo dir the agent edits.
  The harness should not treat it as part of the deliverable.

## 9. Stretch: CLI and local Tracker

- CLI installs fine: `uv tool install valkyrie-cli` → `valk --version` = `valkyrie CLI 2026.12.2`.
- `valk dataset check <dir>` validates a Harbor dataset offline, including a sample run of `metric.py` (needs `uv`).
  - It is stricter than push (it wants a separate verifier and digest-pinned images, the "porting" standard), so treat its problems as advisory.
- Local Tracker (<https://docs.valkyrie.vals.ai/self-hosting/local-tracker.md>): needs Docker, Compose, Make, `uv`, and a
  Valkyrie repo checkout. Sandboxes use the local Docker provider. No hosted Valkyrie credentials are needed.
  - Model keys are still needed for the agent to do anything (Modal proxy token).
  - Docker sandboxes require unrestricted egress in every stage.
- Local secrets file: `<Valkyrie checkout>/.env`, keyed by env var name (`MODAL_MODEL_KEY=...`), not by the contract's secret name.
  - A run fails with `SecretsError` if any declared env var is missing, even when the agent never calls a model. A dummy value works for `scripted:oracle`.
  - The Tracker reads `.env` only at start: restart it after editing.

### Hosted runs (verified on benchmark-tracker-prod, CLI 2026.12.2)

- `valk dataset push` stores only `task.toml`, `instruction.md`, `environment/`, `tests/` and `solution/`.
  - Put the starting repo in `environment/workdir/` with `environment/Dockerfile`: `FROM python:3.12-slim`, `RUN pip install pytest`, `WORKDIR /app`, `COPY workdir/ /app/`.
  - Leave `docker_image` out of `task.toml`.
- Sandboxes: `--provider modal` (team secret `modal-credentials`). Daytona has no team secret.
- `--task-ids` takes task folder names (`--task-ids diamond`), not `[task].name`.
- Model, with the team's `modal-model-key` and `modal-base-url` (OpenAI-compatible, includes `/v1`):
  `valk run start ... --provider modal -k llm_provider openai -s OPENAI_API_KEY modal-model-key -s OPENAI_BASE_URL modal-base-url`.

### Model secrets in `harness/contract.yaml`

- Hosted: `valk secret set modal-model-key 'wk-....ws-...'`. The contract maps it to `MODAL_MODEL_KEY`.
- Native Modal provider: `MODAL_MODEL_API_URL` comes from a secret holding the URL without `/v1` (the harness adds it), via `-s MODAL_MODEL_API_URL <secret>`.
  - Not a `-k` parameter: Valkyrie substitutes run_cmd placeholders unquoted, so a URL kwarg would be a shell-injection path.
  - Or store a JSON secret `{"MODAL_MODEL_KEY": ..., "MODAL_MODEL_API_URL": ...}` and add `-s MODAL_MODEL_API_URL modal-model-key`.
- OpenAI-compatible path (used for hosted runs above): `-k llm_provider openai -s OPENAI_API_KEY <secret> -s OPENAI_BASE_URL <secret>`. Not mapped by default.

### Local end-to-end run (scripted oracle, no hosted credentials)

- One command: `scripts/local_run.sh datasets/shape_twins diamond scripted:oracle` (needs `make install` in `$VALKYRIE_DIR`, default `~/Valkyrie`).
  - It starts the Tracker if needed, bakes oracle inputs into a throwaway bundle for `scripted:*`, runs one task, and prints the reward.
  - Real model: `MODAL_MODEL_KEY=wk-... MODAL_MODEL_API_URL=https://... scripts/local_run.sh <dataset> <task> <model>`.
  - Downloads go to `~/qd_runs/<model>/<task>`, replacing only that task's folder.

- Result: shape-diamond graded `reward.json` = `{"reward": 1}`, on the earlier scorecard schema (all tests passed).
- Steps, from the Valkyrie checkout and then this repo:
  1. `make install`, `valk tracker start` (leave running), `valk profile use local`.
  2. `builder/package_agent.sh /tmp/bundle`, then add the test-only oracle inputs to that throwaway copy only (below).
  3. `valk agent push /tmp/bundle`.
  4. `valk run start --agent quote-and-deliver --dataset <dir with diamond/ + metric.py> --model scripted:oracle --provider docker`.
  5. `valk run download <run-id> --output out`.
- Test-only oracle inputs: copy `tests/truth_dag.json` and `solution/` into `<bundle>/oracle_task/`, and add `QD_ORACLE_TASK_DIR=/bundle/quote-and-deliver/oracle_task` to `run_cmd`. Never put them in the dataset.
- Download layout per task: `<task>/{quote.json,ledger.jsonl,exec_dag.json}`, `<task>/agent_output/tmp/qd_artifacts/` (incl. `transcript/`), and `<task>/verifier_output/verifier/{scorecard.json,reward.json,reward.txt,junit/}`.
  - `analysis/analyze.py` reads this layout directly: put each model's download under `RUNS_ROOT/<model>/`.
