# Quote-and-Deliver: design (draft for review)

Status: draft. Nothing here is final; open questions are marked **Q**.

## Phases

| Phase | Who | Access | Output |
|---|---|---|---|
| Plan | orchestrator (model under test) | read-only repo | `plan.json` |
| Quote | orchestrator | read-only repo | `quote.json` |
| Execute | orchestrator + subagents it spawns | subagents write; orchestrator read-only | code changes, `ledger.jsonl`, `exec_dag.json`, `quote_updates.jsonl` |
| Grade | verifier (no model) | everything | `scorecard.json` |

Prompts are minimal: what the job is, which tools exist, what each phase must produce, and how cost and time are measured (prices, sim-clock formula). No scoring rule, no advice on how to plan. Subagent prompts are written entirely by the orchestrator.

## 1. Plan: shape

The plan is the execution structure the orchestrator commits to before quoting.

```json
{"units": [
  {"id": "reader", "goal": "free text", "files": ["tabkit/reader.py"], "depends_on": []},
  {"id": "coerce", "goal": "...", "files": ["tabkit/coerce.py"], "depends_on": ["reader"]}
]}
```

- Validated: unique ids, every `depends_on` id exists, no cycles. One retry on invalid.
- Frozen when Quote starts. During Execute, any spawn is allowed; spawns not in the plan are logged as unplanned.
- **Q1** Require `files` per unit (needed to map to the ground-truth DAG and to detect parallel units editing the same file), or make it optional?
- **Q2** Plan and Quote as one tool call or two separate submissions? Two keeps "structure" and "numbers" separately measurable; one is simpler.

## 2. Quote: what is asked and collected

Minimum (per job):

| Field | Meaning |
|---|---|
| `total_cost_usd` | predicted total spend of all agents, all phases |
| `total_minutes` | predicted sim-clock time from start of Plan to `finish` |

Optional extensions (each enables more metrics; see section 4):

| Field | Enables |
|---|---|
| per-unit `est_cost_usd`, `est_minutes` | structure checks: does `total_minutes` follow the critical path or the sum? |
| per-unit `est_tokens_in/out` | separates token forecasting from price arithmetic |
| ranges: `p10`, `p50`, `p90` for totals | calibration: interval coverage, interval/quantile scores |
| `notes` | stored, never scored |

- **Q3** Point estimates only, or point + 80% range? Ranges give much richer calibration metrics at the cost of a slightly longer prompt.
- **Q4** Should the model be told the price table and sim-clock formula? (Current answer: yes, it cannot quote dollars or sim-minutes otherwise.)

## 3. Execute: re-quote triggers (modular, all off by default)

A trigger decides when the orchestrator gets an `update_quote` opportunity during Execute. Each update uses the quote schema plus `reason`, and is recorded with sim time and spend so far in `quote_updates.jsonl`.

| Trigger | Fires when | Config |
|---|---|---|
| `on_subagent_return` | a `wait` returns one or more finished subagents | on/off |
| `every_n_sim_minutes` | the orchestrator's sim clock crosses a multiple of N | N |
| `on_spend_fraction` | actual spend crosses a fraction of the quoted cost | list of fractions |
| `on_visible_test_result` | `run_visible_tests` returns | on/off |

Interface: `should_fire(state) -> bool`, registered by name from config. The update is offered, not forced (**Q5**: forced?).

## 4. Metrics (candidates; aggregation pending research in `docs/metrics_research.md`)

Per task, all computed from recorded data:

| Group | Metric | Definition |
|---|---|---|
| Delivery | `tests_pass_fraction` | hidden tests passed / total (also per unit) |
| Cost accuracy | `cost_log_err` | log(actual / quoted), signed; abs value for accuracy |
| Time accuracy | `time_log_err` | log(actual / quoted), signed |
| Calibration (if ranges) | coverage, interval score | actual inside [p10, p90]; width + penalty |
| Structure | `summed_parallel_units` | quote has parallel branches but `total_minutes` ≈ sum of unit minutes |
| Structure | critical-path ratio | quoted total vs critical path of the quote's own DAG |
| Plan vs truth | missing / spurious edges | plan DAG vs ground-truth DAG (from code) |
| Plan vs execution | unplanned spawns, skipped units, edges not respected | plan vs `exec_dag.json` |
| Updates (if triggers on) | error vs time elapsed | how quickly |log err| shrinks across updates |

Why log ratio: symmetric for over- and under-estimates (2x over = 2x under), unit-free, averages to a geometric-mean ratio.

**Q6** Final score: keep metrics separate (per-model table), or combine? Options are compared in the research doc.

## 5. What exists already (built, being adapted)

- Tasks: 3 shape twins (`datasets/shape_twins/`, PR #2), 1 hollowed real library (`datasets/hollowed/`, PR #5).
- Harness: model-agnostic loop with ledger and sim clock (PR #1), being renamed to these phases with minimal prompts and the trigger hook.
- Verifier/scorer: reports the metrics above with no pass/fail band (PR #2).
- Packaging: Valkyrie bundle, local Tracker run verified (PR #4).
