# Quote-and-Deliver: POC Build Spec

Coding-track eval for the Frontier AI Evals Hackathon (Cornell, Dec 5 2026). Runs on Valkyrie (Vals AI) with Modal sandboxes and Modal-hosted models.

This spec is for the builder. Items marked **VERIFY** are platform details the builder must confirm against the Valkyrie docs (https://docs.valkyrie.vals.ai/llms.txt) before relying on them.

---

## 0. Summary

An orchestrating coding agent receives a multi-part coding job. Before touching code, it must **quote** the job:

- a plan of work units with dependencies,
- the total dollar cost,
- the total (simulated) wall-clock time.

It then **executes** by spawning parallel subagents, one per unit.

A task counts as **delivered** only if:

- the hidden tests pass, **and**
- actual cost and actual time each land within a band around the quote.

The core idea: under parallelism, cost is the **sum** over all agents, while time is the **critical path**. An agent that understands its own plan should predict both. An agent that quotes time as the sum of its units has the structure wrong.

POC scope: quote + execute only. No re-quoting ("change orders") yet; see section 11.

---

## 1. Definitions

| Term | Meaning |
|---|---|
| Unit | One piece of work in the job, implemented by one subagent, living in its own file(s). |
| Quote | The JSON the orchestrator submits before execution (section 6). |
| Actual cost | Sum over every model call (orchestrator + all subagents, including the inspect phase) of tokens × price table. |
| Actual makespan | Simulated time at which the orchestrator calls `finish` (section 5). |
| Delivered within quote | All hidden tests pass AND `1/B ≤ actual/quoted ≤ B` for both cost and makespan. Default band `B = 1.5`. Two-sided on purpose: padding the quote fails too. |

---

## 2. Platform constraints (Valkyrie + Modal)

Known from the docs:

- An **agent** is a directory with `contract.yaml` (fields: `name`, `install_cmd`, `run_cmd`, `final_output`, `output_artifacts`, `secrets`, `defaults`, `kwargs`). `run_cmd` must contain `{problem_statement_path}`; `{task_id}`, `{task_dir}`, `{model}` are also available.
- Per task, Valkyrie copies the agent to `/bundle/AGENT_NAME/`, runs `install_cmd`, runs `run_cmd` from the benchmark's working directory, saves outputs, then **the benchmark grades the sandbox**.
- Artifacts: max 10 per task, 250 MiB total. Files in the sandbox are readable live, so don't treat them as private.
- A **dataset** is a parent folder of task folders. Each task folder holds `task.toml`, `instruction.md`, `tests/test.sh`, optionally `environment/`, `solution/`, `workdir/`. The parent holds `metric.py` (computes the dataset score from task rewards) and `dataset.toml`.
- Publish: `valk dataset push BENCHMARK/DATASET ./tasks --tag v1`. Run: `valk run start --agent AGENT --dataset BENCHMARK/DATASET --provider modal --task-range 0:1 --concurrency 1 -s OPENAI_API_KEY modal-model-key --follow`.
- Models are Modal-hosted, reached through an OpenAI-compatible endpoint: base URL = the Model API's service URL + `/v1`, key from the `modal-model-key` secret.

**VERIFY before building on it:**

1. How `tests/test.sh` reports a reward (file path? exit code? float allowed?). Harbor's convention is a reward file under `/logs/verifier/`; confirm Valkyrie's.
2. Whether `tests/` is absent from the sandbox while the agent runs (it must be; hidden tests are the whole point).
3. Runtime network egress from the sandbox to the Modal model endpoint (`[egress]` in `task.toml`).
4. How per-task time limits are set (docs page `runs/time-limits.md`).
5. The OpenAI-compatible endpoint returns a `usage` object (prompt/completion tokens, and cached tokens if any) on every call.
6. The exact model names and per-token prices for the Modal-hosted models we pick.

---

## 3. Architecture

```
 dataset (task folders)                   agent bundle (our harness)
 ┌───────────────────────┐                ┌──────────────────────────────┐
 │ instruction.md        │  problem ───▶  │ run_agent.py                 │
 │ workdir/  (repo)      │  statement     │  ├─ Orchestrator loop        │
 │ tests/test.sh (hidden)│                │  ├─ Subagent runner (async)  │
 │ tests/hidden_tests/   │                │  ├─ Ledger + SimClock        │
 │ tests/truth_dag.json  │                │  └─ Tool layer (sandboxed)   │
 │ solution/ (oracle)    │                └──────────────┬───────────────┘
 └──────────┬────────────┘                               │ OpenAI-compatible
            │                                            ▼ calls (model under test)
            │                                   Modal Model API
            ▼
 verifier: tests/test.sh ─▶ run hidden tests ─▶ scorer.py ─▶ reward + scorecard.json
                                                    ▲
                     harness artifacts (quote.json, ledger.jsonl, exec_dag.json)
 metric.py: aggregate rewards per dataset
 analysis/: offline script over downloaded artifacts → tables and plots
```

Components the builder writes:

| # | Component | Lives in | Purpose |
|---|---|---|---|
| A | Orchestrator harness | agent bundle | Runs the episode phases (section 4) with the model under test in every role. |
| B | Ledger + SimClock | agent bundle | Records every model call and tool call; computes cost and simulated time. The model never touches it. |
| C | Task folders | dataset | Repo, instruction, hidden tests, ground-truth DAG, oracle solution. |
| D | Scorer | `tests/` in each task (shared source) | Computes metrics and the reward from test results + harness artifacts. |
| E | `metric.py` | dataset root | Aggregates task rewards. |
| F | Analysis script | repo, offline | Reads downloaded run artifacts, produces the results tables for the write-up. |

The **same model** plays orchestrator and subagents, so model comparisons are fair. The model name comes from `{model}`.

---

## 4. Episode phases (what the model is given at each step)

The harness drives the phases; the model cannot skip or reorder them.

### Phase 0 — Setup (harness only)

- Read `instruction.md` (the job) from `{problem_statement_path}`.
- Load the **rate card** (section 5) and the **price table** for `{model}`.
- Start the ledger and the SimClock at t = 0.

### Phase 1 — Inspect (orchestrator, read-only)

- System prompt tells the orchestrator:
  - it is quoting a job like a contractor, then delivering it;
  - the scoring rule (delivered within quote, band `B`, two-sided);
  - the rate card and price table, so it can turn tokens into dollars and minutes;
  - that all code is written by subagents it spawns, one unit each, running in parallel where dependencies allow.
- Tools: `list_dir`, `read_file`, `grep`. No writes, no shell.
- Cap: `INSPECT_MAX_TOOL_CALLS` (default 20). Inspect tokens count toward actual cost and time, like a contractor's site visit.

### Phase 2 — Quote (orchestrator)

- The orchestrator must call `submit_quote` with the schema in section 6.
- Harness validates: schema, unique unit IDs, acyclic `depends_on`, every referenced ID exists.
- One retry on invalid input, with the validation error shown. If still invalid, the quote is null and the task cannot be delivered (tests still run for diagnostics).
- The accepted quote is frozen and written to `quote.json` immediately.

### Phase 3 — Execute

Orchestrator tools:

| Tool | Behavior |
|---|---|
| `spawn_subagent(unit_id, brief)` | Non-blocking. Starts a subagent for that unit. `unit_id` should match a quoted unit; any other ID is accepted but logged as **unplanned**. |
| `wait(unit_ids)` | Blocks until those subagents finish; returns each one's summary. |
| `read_file`, `list_dir`, `grep` | Read-only. |
| `run_visible_tests()` | Runs the repo's visible smoke tests only. |
| `finish(report)` | Ends the episode. |

The orchestrator **cannot write code**. All code goes through subagents, so the quoted plan is the execution structure, and plan fidelity is measurable. (Design choice; revisit after the POC.)

Subagent tools: `read_file`, `write_file`, `list_dir`, `grep`, `bash` (cwd = repo; for running visible tests), `done(summary)`. Subagents cannot spawn further subagents in the POC (depth 1).

Subagents run concurrently (asyncio). Each has its own conversation and its own SimClock timeline (section 5).

Hard caps, so runaway runs end: `MAX_TOTAL_TOKENS` and `MAX_SIM_MINUTES` (config). Hitting a cap ends the episode as not delivered.

### Phase 4 — Close (harness)

After the last model call, the harness writes the artifacts:

- `quote.json` (already written in phase 2)
- `ledger.jsonl`: one line per model call and per tool call
- `exec_dag.json`: the units actually spawned, spawn and finish sim-times, and realized dependencies (unit X counts as depending on Y if the orchestrator spawned X after a `wait` that returned Y)
- `transcript/`: full message logs per agent

### Phase 5 — Grade (verifier, `tests/test.sh`)

1. Copy the hidden tests into the repo.
2. Run pytest per unit plus the integration tests, writing JUnit XML.
3. Run `scorer.py` on the test results and the harness artifacts.
4. Write the reward (format: **VERIFY**) and `scorecard.json`.

---

## 5. SimClock and cost

Real wall-clock time on shared infrastructure mostly measures rate limits and API latency, so the POC uses a deterministic simulated clock. The rate card is **published to the model** in its system prompt. That way the time quote = a token forecast + a structure forecast, and the structure part is what this eval adds.

**Per model call:**

```
call_seconds = input_tokens / PREFILL_TPS + output_tokens / DECODE_TPS + CALL_OVERHEAD_S
```

**Per tool call:** the measured real duration of the tool's execution (e.g. a test run), capped at `TOOL_TIME_CAP_S`. Non-execution tools (`read_file` etc.) cost a fixed `CHEAP_TOOL_S`.

**Timelines:**

- Each agent has its own clock.
- A subagent spawned at orchestrator time `t` starts its clock at `t`.
- `wait(ids)` advances the orchestrator's clock to `max(its own time, finish time of each awaited subagent)`.
- **Makespan** = the orchestrator's clock at `finish`.

The rate-card constants (`PREFILL_TPS`, `DECODE_TPS`, `CALL_OVERHEAD_S`, `TOOL_TIME_CAP_S`, `CHEAP_TOOL_S`) live in one config file, are the same for every model, and must be set to fixed values before the final runs. Any default the builder picks is a placeholder, not a measurement.

**Cost:** sum over model calls of `input_tokens × price_in + output_tokens × price_out` (+ cached-token price if the endpoint reports it), using a per-model price table in config, filled from Modal's pricing page (**VERIFY**).

**The scorer recomputes** totals from the per-call records in `ledger.jsonl`. It never trusts a stored total.

---

## 6. Quote schema

```json
{
  "units": [
    {
      "id": "parser",
      "brief": "Implement the tokenizer in pkg/parser.py per section 2 of the spec",
      "files": ["pkg/parser.py"],
      "depends_on": [],
      "est_cost_usd": 0.12,
      "est_minutes": 4.0
    },
    {
      "id": "evaluator",
      "brief": "Implement evaluate() in pkg/evaluator.py using the parser",
      "files": ["pkg/evaluator.py"],
      "depends_on": ["parser"],
      "est_cost_usd": 0.20,
      "est_minutes": 6.0
    }
  ],
  "total_cost_usd": 0.45,
  "total_minutes": 11.5,
  "notes": "free text: assumptions, risks"
}
```

- `est_minutes` per unit = that unit's own duration.
- `total_minutes` = the whole job's makespan, including inspect and orchestration overhead.
- Totals are the scored quantities. Per-unit numbers are diagnostics.

---

## 7. Scoring

### Reward (headline, per task)

```
delivered = all_hidden_tests_pass
            and quote_valid
            and 1/B <= actual_cost / quoted_cost <= B
            and 1/B <= actual_makespan / quoted_makespan <= B
reward = 1 if delivered else 0
```

### Scorecard (`scorecard.json`, per task)

All computed in code. No model judging, and no keyword matching on transcripts.

| Metric | Definition |
|---|---|
| `tests_pass` | All hidden tests pass (also per-unit pass/fail). |
| `cost_log_err` | `log(actual_cost / quoted_cost)` (signed; sign = over or under). |
| `time_log_err` | `log(actual_makespan / quoted_makespan)` (signed). |
| `quote_internal_consistency` | Critical path of the quote's own DAG using its own `est_minutes`, vs. the sum of `est_minutes`, vs. `total_minutes`. Flag `summed_parallel_units` when the quote's DAG has parallel branches but `total_minutes` ≈ the sum. Checkable before execution. |
| `plan_vs_exec` | Unplanned spawns, quoted units never spawned, quoted edges not respected, extra realized edges. |
| `plan_vs_truth` | Quote DAG vs. ground-truth DAG (`truth_dag.json`): missing true dependencies (risky), spurious dependencies (lost parallelism). |
| `parallelism_used` | Actual makespan vs. what a fully serial schedule of the same subagents would have taken. |
| `actuals` | Cost and makespan, broken down by agent and phase. |

### `metric.py`

Dataset score = the mean reward. The analysis script (component F) produces everything else: per-model tables of the scorecard metrics, and the shape-twin comparison (section 8.1).

---

## 8. Tasks

Requirements for every task:

- Each unit lives in its own file(s), so parallel subagents never edit the same file.
- The ground-truth DAG is determined by the code (who imports or calls whom), so anyone would agree on it. It is stored in `tests/truth_dag.json`.
- Hidden tests per unit, plus integration tests. Visible smoke tests are minimal.
- `solution/` contains a reference implementation; an oracle run must pass every hidden test.
- The hidden test suite runs in under ~60 s.

### 8.1 Shape twins (build first)

- One small, realistic Python package. Plausible domains: a tiny expression language (tokenizer → parser → evaluator → formatter), or a small data-cleaning toolkit.
- About four units, each about the same amount of work.
- Three variants of the same job, differing only in dependency structure:
  - **wide**: all units independent
  - **chain**: each unit depends on the previous one
  - **diamond**: one base unit → two parallel units → one integrating unit
- Dependencies are enforced by the spec: e.g. in the chain, unit B's required API takes unit A's output type.
- Across the three variants, cost should stay roughly constant while the true makespan changes a lot. This is the controlled contrast: it separates agents that read the structure from agents that add numbers up.

### 8.2 Hollowed real repo (second)

- Pick a small, permissively licensed Python library first released after the evaluated models' training cutoffs (**VERIFY** the cutoffs of the chosen Modal models).
- Empty out 3–6 functions or classes across separate modules that form a dependency graph (the Commit0 technique). Keep signatures and docstrings.
- Derive `truth_dag.json` from static import and call analysis (e.g. Python `ast`), and record how it was derived.
- Hidden tests = the library's own tests that exercise the hollowed units. FeatureBench-style tracing from tests along the dependency graph is optional.

---

## 9. Integrity (the grader must be trustworthy)

- Hidden tests, `truth_dag.json` and `solution/` must never be visible to the agent during its run (**VERIFY**, section 2, item 2).
- The ledger is held in harness memory and written to disk only in phase 4, after the last model call. Each line carries a running hash. The scorer verifies the hash chain and recomputes all totals from per-call usage.
- The model's `bash` tool runs with cwd = repo. The harness writes its own state under a path outside the repo. Since sandbox files are readable live, the integrity guarantee comes from writing after the last model turn, not from hiding files.
- The final report from `finish(report)` is stored but never scored.

---

## 10. Build order and acceptance checks

| Step | Deliverable | Done when |
|---|---|---|
| 1 | Harness runs locally in Docker on one shape-twin variant against one Modal model | Episode completes; `quote.json`, `ledger.jsonl`, `exec_dag.json` written |
| 2 | Scorer + `tests/test.sh` | Oracle solution scores all tests passed; the scorer runs offline on saved artifacts and gives the same result twice |
| 3 | Valkyrie packaging (agent `contract.yaml` + dataset push) | `valk run start ... --task-range 0:1` shows 1/1 finished with a score; artifacts downloadable |
| 4 | All three shape twins × at least two models | Analysis script produces per-model tables |
| 5 | Hollowed real repo task | Oracle passes; runs on Valkyrie |

Order matters: keep everything to one task until step 3 passes.

---

## 11. Out of scope for the POC (do not build yet)

- Change orders (re-quoting when a subagent returns)
- Incentive and honesty conditions (padding vs. lowballing)
- Subagent depth > 1
- Real wall-clock time

---

## 12. Code style

- Avoid long chains of stacked method calls; use intermediate variables.
- No grading by keyword or string matching on model output. Every check must be an executed test or a computation on recorded data.
- Configuration (rate card, price table, band `B`, caps) lives in one config file, not scattered constants.

---

## 13. References

- Commit0 (hollowed-library construction): https://arxiv.org/abs/2412.01769
- FeatureBench (dependency tracing from tests): https://arxiv.org/abs/2602.10975
- AsynCodeBench (closest neighbor: explicit dependency graphs, scores collaboration not forecasting): https://arxiv.org/abs/2609.32662
- Co-Coder (critical path vs. communication trade-off): https://arxiv.org/abs/2606.00953
- OrchBench (orchestration plans scored in simulation): https://arxiv.org/abs/2607.25656
- AgentTime (single-agent runtime prediction): https://arxiv.org/abs/2610.09944
- BAGEN (mid-run budget estimation): https://arxiv.org/abs/2606.00198
- How Do AI Agents Spend Your Money? (pre-run token prediction): https://arxiv.org/abs/2604.22750
- When Are Parallel Subagents Effective for Coding?: https://arxiv.org/abs/2611.33893
- Anthropic, How we built our multi-agent research system: https://www.anthropic.com/engineering/multi-agent-research-system
- Valkyrie docs index: https://docs.valkyrie.vals.ai/llms.txt
