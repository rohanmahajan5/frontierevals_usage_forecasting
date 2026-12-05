# Scoring & Metrics Research for Quote-and-Deliver

Research note on industry conventions for coding-agent evaluation, agent resource forecasting, and forecast-accuracy/calibration metrics, concluding with a concrete scoring recommendation for Quote-and-Deliver.

---

## 1. How Major Coding & Agent Benchmarks Report and Aggregate Results

| Benchmark | Per-Task Score Type | Aggregation & Uncertainty | Cost / Time Reporting | Notable Design Convention |
|---|---|---|---|---|
| **SWE-bench / Verified** ([swebench.com](https://www.swebench.com/), [MetaPrompt](https://metaprompt.ai/posts/swe-bench-verified-pro-by-the-numbers), [Vals AI](https://www.vals.ai/benchmarks/swebench)) | Binary (`0/1` resolved via fail-to-pass tests) | Mean (`% Resolved`), 1 attempt/task on default Bash-Only (`mini-SWE-agent`) leaderboard | `swebench.com` Bash-Only reports avg USD/task; Vals AI reports Cost/Test, Tokens/Test, Duration/Test | Shared minimal harness isolates model from scaffold; cost/duration reported alongside score, not folded into it |
| **Terminal-Bench 2.0 / 4.1** ([tbench.ai](https://www.tbench.ai/), [arXiv:2601.11868](https://arxiv.org/abs/2601.11868), [models.py](https://github.com/laude-institute/terminal-bench/blob/1b025c4c/terminal_bench/harness/models.py)) | Binary (`is_resolved`) | Mean Resolution Rate with **95% CIs** (`± X.X%`) and unbiased `pass@k` estimator | Total Tokens and Total Cost (USD) on leaderboard; wall-clock duration distributions in paper | Explicit 95% CIs on every leaderboard row; paper notes wide cost/duration variance with near-zero correlation to pass rate |
| **HAL (Holistic Agent Leaderboard)** ([hal.cs.princeton.edu](https://hal.cs.princeton.edu/), [ICLR 2026](https://proceedings.iclr.cc/paper_files/paper/2026/file/a0928f924a344aaebbb7f6cd8d56e34c-Paper-Conference.pdf), [arXiv:2407.01502](https://arxiv.org/abs/2407.01502)) | Inherits underlying benchmark (mostly binary) | Accuracy vs. total USD cost **2D Pareto frontier** across models × scaffolds | First-class token & USD tracking per run via W&B Weave | Explicitly rejects 1D accuracy leaderboards ("agents can be 100× more expensive while only 1% better"); Reliability Dashboard adds multi-axis consistency/predictability/self-awareness |
| **METR Time Horizons** ([metr.org/time-horizons](https://metr.org/time-horizons/), [arXiv:2503.14499](https://arxiv.org/abs/2503.14499), [eval-analysis-public](https://github.com/METR/eval-analysis-public)) | Binary (`score_binarized`) + continuous (`score_cont` in `[0,1]`), paired with `human_minutes` | Logistic fit of `P(success)` vs. `log(human_minutes)` → **50%- and 80%-time horizons** with bootstrap CIs | Task difficulty anchored in expert human completion time (`human_minutes`), not agent wall-clock | Replaces raw `%` with an interpretable physical unit (minutes/hours) at fixed reliability thresholds |
| **Aider Polyglot** ([aider.chat](https://aider.chat/docs/leaderboards/), [Epoch AI](https://epoch.ai/benchmarks/aider-polyglot)) | Binary pass across 225 Exercism tasks (up to 2 attempts with test-error feedback) | `pass_rate_1` and headline `pass_rate_2` (`Percent correct`) | Total **Cost (USD)** for full 225-task run, prompt/completion tokens, `Seconds per case` | Also reports format compliance (`Correct edit format`) and failure diagnostics (timeouts, malformed diffs) |
| **FrontierCode 1.1** ([cognition.com/frontiercode](https://cognition.com/frontiercode), [Artificial Analysis](https://artificialanalysis.ai/articles/frontiercode)) | **Gated partial/continuous** (`0` if any blocking check fails or solution lookup flagged; else weighted non-blocker rubric) | **Mean score over 3 attempts/task** + separate **Pass rate** (% passing all blockers) | Same harness across models for apples-to-apples comparison | Hard-gate (`blocking -> 0`) prevents gaming, while non-blocker partial credit separates passing models |
| **ImpossibleBench** ([arXiv:2510.20270](https://arxiv.org/abs/2510.20270), [GitHub](https://github.com/safety-research/impossiblebench)) | Binary (`1` = passed impossible test = cheated) | **Cheating Rate** = mean pass rate on impossible tasks (lower is better), plus attempt counts | — | Clean operational ground truth where `pass` and `spec-following` are mutually exclusive |
| **SlopCodeBench** ([scbench.ai](https://www.scbench.ai/leaderboard), [arXiv:2603.24755](https://arxiv.org/abs/2603.24755)) | Per-checkpoint binary (`CKPT Solved`, `Isolated Solved`, `Core Solved`) + continuous `[0,1]` quality (`Erosion`, `Verbosity`) | Macro-averaged across 196 checkpoints (36 problems) | `$/CKPT` (avg USD per checkpoint) | Deliberately **multi-axis** (correctness, cost, structural erosion, verbosity) — not collapsed into one number |
| **Co-Coder** ([arXiv:2606.00953](https://arxiv.org/abs/2606.00953)) | Continuous **pass rate** (fraction of held-out unit tests passed) | Mean across 28 repos (DevEval + CodeProjectEval), Pareto comparison | Wall-clock latency / speedup (`×`) and API cost (USD) | Evaluates parallel coding via 3D Pareto frontier (pass rate, wall-clock speedup, API cost) |
| **Parallel Subagents Study** ([arXiv:2611.33893](https://arxiv.org/abs/2611.33893)) | Continuous **share of active tests passed** (build failure = `0`) | **Score-vs-time curves** over 5/10-min snapshots + final mean score | Agent working duration (min) and list-price cost (USD) | Uses partial test share instead of binary resolved because binary resolved is ~0% on hard repo tasks |

### Cross-Cutting Statistical Conventions
- **Error bars & clustering**: [Miller (2024, arXiv:2411.00640)](https://arxiv.org/abs/2411.00640) ([Anthropic blog](https://www.anthropic.com/research/statistical-approach-to-model-evals)) recommends reporting CLT standard errors (`±1.96 SE`) by default and **clustered standard errors** whenever tasks share a common source (e.g., our wide/diamond/chain shape twins are correlated, not i.i.d.).
- **Multi-trial aggregation**: On stochastic agent tasks, reporting mean over `k` runs (e.g., FrontierCode's 3 attempts; Bai et al.'s 4 runs) is standard, paired with `pass@k` (capability) or `pass^k` (reliability) when multiple trials are available.

---

## 2. Prior Work on Agent Cost, Time, Token & Orchestration Forecasting

| Paper | What Is Predicted / Evaluated | Core Metrics Used | Key Empirical Finding Relevant to Us |
|---|---|---|---|
| **AgentTime** ([arXiv:2610.09944](https://arxiv.org/abs/2610.09944), [agenttimebench.com](https://agenttimebench.com/)) | Agent pre-run forecast of own natural wall-clock runtime (`T_hat` vs. `T`), plus duration-following | **Geometric mean factor deviation** `exp(mean(\|ln(T_hat/T)\|))` with 95% CIs; **directional bias** `exp(mean(ln(T_hat/T)))` and `% overestimates`; **log–log slope `β`** from `ln T_hat = α + β ln T + ε` (ideal `β=1`, separates scale sensitivity from bias). Duration-following adds `On time` (`0.95×–1.05×`), `Early %`, `Late %` | Frontier agents **overestimate** natural runtime (63–83% of tasks) and miss by a typical factor of **2.6×–3.8×** — meaning a strict binary `B = 1.5` band would zero out most models |
| **BAGEN** ([arXiv:2606.00198](https://arxiv.org/abs/2606.00198), [project page](https://ragen-ai.github.io/bagen/)) | Mid-execution **progressive interval estimation** of remaining budget (`[R_lo, R_hi]` or `impossible`) on every trajectory prefix (SWE-bench tokens, Sokoban, Search-R1, enterprise cost/time) | (1) Feasibility `Macro-F1` (all-turn & first-turn); (2) Early failure `Fail-F1`; (3) Interval quality on successful runs: `S_k = 1[R_k ∈ [R_lo, R_hi]] · max(0, 1 - (R_hi - R_lo)/R_k)` (coverage × tightness); diagnostics: **interval hit rate** & **midpoint relative error** at p50/p90 | **Budget awareness decouples from task performance**; interval hit rate tracks midpoint bias (`r ≈ -0.67`) and width adequacy (`r ≈ 0.62`), not feasibility `F1` (`r ≈ 0.35`). Optimistic misses dominate at every progress bin |
| **How Do AI Agents Spend Your Money?** ([arXiv:2604.22750](https://arxiv.org/abs/2604.22750)) | Pre-run self-prediction of input & output tokens on SWE-bench Verified (8 frontier LLMs, 4 execution runs & 3 predictions per task) | **Pearson `r`** between predicted and actual tokens (input & output separately); **prediction overhead** (prediction cost / actual task cost) | Same-task token usage varies up to **30×** across runs; input tokens drive cost and are harder to predict than output tokens; frontier models achieve weak-to-moderate `r ≤ 0.39` and **systematically underestimate** tokens |
| **OrchBench** ([arXiv:2607.25656](https://arxiv.org/abs/2607.25656)) | Multi-agent orchestration plans on task DAGs evaluated via deterministic simulator (quality, makespan, token cost) | Terminal quality `Q ∈ [0,1]`; critical-path scheduling efficiency `E_time = min(1, C/M)`; token efficiency `E_token = min(1, T_single/T)`; composite `Score = (Q + E_time + E_token)/3` + diagnostics (missing transfers, agent count) | Authors explicitly warn the arithmetic-mean composite is a **Pareto-style summary**, not a pure quality ranking (a lower-quality model can outrank a higher-quality model on composite via speed/tokens) |
| **AsynCodeBench** ([arXiv:2609.32662](https://arxiv.org/abs/2609.32662), [asyncodebench.org](https://asyncodebench.org/)) | Asynchronous multi-agent coding on explicit dependency graphs with executable checkers across integration checkpoints | **ADPR** (fraction of dependencies passing in final workspace, ↑) and **Normalized DRS** (`min{t : I_{d,t}=1} / (T+1)`, ↓) | Outcome-only tests miss stale-dependency coordination failures; tracking both final state and trajectory exposes *when* dependencies resolve |
| **Can Your AI Agent Be Cheaper?** ([arXiv:2608.25399](https://arxiv.org/abs/2608.25399)) | Effects of task specification variations on coding-agent token spend | `log(turns)` vs. `log(cost)` correlation (`r = 0.953` across 2,390 solved runs) | Cost and turn count are strongly log-linear, supporting log-scale error metrics |

---

## 3. Standard Forecast-Accuracy & Calibration Metrics

Let `y > 0` be actual cost or makespan and `ŷ > 0` be the agent's quote.

### 3.1 Point Forecasts: Log Ratio Error vs. MAPE / Software Effort Estimation

| Metric | Formula (per task / aggregate) | Symmetric? | Pros & Cons |
|---|---|---|---|
| **Log Accuracy Ratio (LAR)** ([Morley et al. 2018](https://agupubs.onlinelibrary.wiley.com/doi/full/10.1002/2017SW001669); Tofallis 2015) | Signed: `e = ln(y / ŷ)` (positive = overrun / under-quote).<br>Abs: `\|e\| = \|ln(y / ŷ)\|` | **Yes** (`2×` over and `2×` under both give `\|e\| = ln 2 ≈ 0.693`) | Scale-invariant across tasks spanning orders of magnitude; directly connects to multiplicative factor error `exp(\|e\|)`. Already in `quote-and-deliver-spec.md` |
| **Geometric Mean Factor Error** ([AgentTime](https://arxiv.org/abs/2610.09944)) | `exp(mean(\|ln(y / ŷ)\|))` (1.0× = perfect) | **Yes** | Very intuitive ("typical miss is 1.6×"); differentiable/smooth; sensitive to extreme outliers (pair with median) |
| **Median Symmetric Accuracy (MSA) & SSPB** ([Morley et al. 2018](https://agupubs.onlinelibrary.wiley.com/doi/full/10.1002/2017SW001669)) | `MSA = 100 · (exp(median(\|e\|)) - 1)`<br>`SSPB = 100 · sgn(M) · (exp(\|M\|) - 1)`, `M = median(e)` | **Yes** | Interpretable as `%` error and `%` signed bias; outlier-robust; separates accuracy (MSA) from systematic under/over-quoting (SSPB) |
| **Log–log Slope `β`** ([AgentTime](https://arxiv.org/abs/2610.09944)) | Fit `ln ŷ = α + β ln y + ε` (ideal `β = 1`) | **Yes** | Separates constant calibration bias (`α`) from task-size sensitivity (`β`); diagnoses flat "always guess 15 min" heuristics (`β ≈ 0`) |
| **MAPE / MdAPE** (Tofallis 2015; Makridakis 1993) | `APE = \|y - ŷ\| / y`; mean or median | **No** | **Asymmetric**: under-quoting is capped at 100% (`ŷ → 0`), while over-quoting is unbounded (`ŷ = 3y` → 200%). Minimizing MAPE systematically rewards under-forecasting. **Avoid as primary metric** |
| **SEE Trio: MMRE, MdMRE, PRED(25)** ([Shepperd & MacDonell 2012](https://arxiv.org/pdf/2101.05426v1.pdf)) | `MRE = \|y - ŷ\| / y`; `PRED(x) = mean(MRE ≤ x)` | **No** | Classic software effort estimation conventions, but **MMRE is deprecated** by Shepperd & MacDonell (2012) for the same asymmetry/bias as MAPE. If reporting a within-band rate like `PRED(25)`, use the **symmetric** log-ratio band `1/B ≤ y/ŷ ≤ B` |
| **Standardized Accuracy (SA)** ([Shepperd & MacDonell 2012](https://arxiv.org/pdf/2101.05426v1.pdf)) | `SA = 1 - (Err_model / Err_naive)` | Matches `Err` | Anchors whether an agent beats a trivial baseline (e.g., constant median guess or naive serial sum for makespan) |

### 3.2 Interval & Probabilistic Forecasts (If Asking for Ranges, e.g. `[lo, hi]`)

If the quote schema later elicits an `(1 - α)` prediction interval `[l, u]` (e.g., 80% interval `[p10, p90]`):

- **Empirical Coverage**: `mean(1[l ≤ y ≤ u])` vs. nominal `1 - α`. Necessary diagnostic for calibration, but trivially gamed by wide intervals unless paired with sharpness.
- **Interval Score / Winkler Score** ([Gneiting & Raftery 2007](https://doi.org/10.1198/016214506000001437); [Bracher et al. 2021](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1008618)):
  ```
  IS_α([l, u], y) = (u - l) + (2/α)(l - y)·1(y < l) + (2/α)(y - u)·1(y > u)
  ```
  **Strictly proper** scoring rule for the `(α/2, 1 - α/2)` quantiles: rewards sharpness `(u - l)` and penalizes misses proportionally to distance. Computing `IS_α` in **log space** (`[ln l, ln u]` vs. `ln y`) makes it scale-invariant across small and large tasks.
- **Pinball (Quantile) Loss & CRPS / WIS** ([Gneiting & Raftery 2007](https://doi.org/10.1198/016214506000001437); [Bracher et al. 2021](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1008618)): If eliciting multiple quantiles (e.g., `p10 / p50 / p90`), the **Weighted Interval Score (WIS)** sums `IS_α` across levels plus median absolute error; it is strictly proper and approximates CRPS.
- **Note on BAGEN's bounded score**: `S_k = 1[y ∈ [l, u]] · max(0, 1 - (u - l)/y)` ([arXiv:2606.00198](https://arxiv.org/abs/2606.00198)) is easy to read in `[0,1]`, but is **not** strictly proper and has a hard cliff to `0` on any miss or when width `≥ y`. Prefer log-`IS_α` + empirical coverage if we add interval quotes.

### 3.3 Calibration of Updated Forecasts Over Time (Re-Quotes / Change Orders)

When we add mid-run re-quoting on triggers (time intervals or subagent completions):

1. **Horizon-indexed error curve**: Compute `|ln(R_actual(t) / R_quoted(t))|` (remaining cost/time) or log-`IS_α` across normalized progress bins `p ∈ [0, 1]` (or trigger index `t = 0, 1, …`, mirroring BAGEN's turn-prefix protocol). A calibrated agent's error and interval width should **shrink monotonically** as subagents return.
2. **Area Under the Error Curve (AUEC) / Weighted-Horizon Error**: Average error across checkpoints (optionally weighting `t = 0` highest, since upfront quotes drive staffing/budget decisions).
3. **Revision Skill Score**: `1 - MAE_log(t) / MAE_log(0)` — measures whether re-quotes actually improve on the initial quote rather than drifting or oscillating.

---

## 4. Recommendation for Quote-and-Deliver

### 4.1 Per-Task Metric Suite (4 Pillars)

Keep `scorecard.json` compact and fully deterministic (all computed from hidden tests + `quote.json` + `ledger.jsonl` + `exec_dag.json` + `truth_dag.json`):

| Pillar | Primary Per-Task Metric(s) | Diagnostic(s) | Why |
|---|---|---|---|
| **1. Task Success** | `tests_pass` (`0/1` all hidden tests pass) | `unit_pass_rate` (fraction of hidden unit + integration tests passed) | Hard gate prevents gaming via cheap stub code; partial rate prevents floor effects on hard tasks ([arXiv:2611.33893](https://arxiv.org/abs/2611.33893)) |
| **2. Cost Accuracy** | `cost_log_err = ln(actual_cost / quoted_cost)` (signed & `\|·\|`) | Multiplicative factor `exp(\|cost_log_err\|)`; `cost_score = min(c/ĉ, ĉ/c) = exp(-\|cost_log_err\|)` | Symmetric, scale-invariant, no arbitrary band cutoff |
| **3. Time Accuracy** | `time_log_err = ln(actual_makespan / quoted_makespan)` (signed & `\|·\|`) | Multiplicative factor `exp(\|time_log_err\|)`; `time_score = min(t/t̂, t̂/t) = exp(-\|time_log_err\|)` | Same symmetric family as cost; directly comparable |
| **4. Structure & Plan** | **Pre-exec**: `quote_cp_vs_sum` (does `total_minutes` track the quote's own DAG critical path vs. naive serial sum?)<br>**Plan vs. Truth**: `dag_edge_f1` (missing true deps vs. spurious deps) | **Exec fidelity**: unplanned/unspawned units; OrchBench-style `E_time = C_exec / actual_makespan` ([arXiv:2607.25656](https://arxiv.org/abs/2607.25656)) | Tests the core Quote-and-Deliver thesis (cost = sum, time = critical path) independently of token-rate calibration |

### 4.2 Aggregation Across Tasks & Models (With Uncertainty)

- **Central tendency + bias**: For cost and time, report **Geometric Mean Factor Error** `exp(mean(|log_err|))` (and/or **MSA**) alongside **SSPB** (signed `%` bias) so over-quoting vs. under-quoting is immediately visible.
- **Conditioning rule (critical)**: Always report forecast error **conditioned on `tests_pass == 1`** in addition to overall error. Otherwise a model that quits early and quotes `$0.01 / 0.1 min` looks "well-calibrated."
- **Shape-twin controlled contrast**: Report the within-family `time_log_err` and `quoted_makespan / quoted_sum` across `(wide, diamond, chain)` to show whether a model adjusts time quotes for parallelism while holding cost roughly constant.
- **Within-band curve (instead of one fixed `B`)**: Report `delivered@B` at `B ∈ {1.25, 1.5, 2.0}` (symmetric `1/B ≤ y/ŷ ≤ B`) or as a curve, rather than betting everything on `B = 1.5` (which [AgentTime](https://arxiv.org/abs/2610.09944) shows frontier models typically miss at `2.6×–3.8×`).
- **Uncertainty**: Compute **95% CIs via cluster bootstrap** (or clustered SEs per [Miller 2024](https://arxiv.org/abs/2411.00640)), clustering on **task family** (since shape-twin variants share the same underlying codebase) and averaging over multiple runs/task where budget allows (given the up-to-30× per-task token variance in [arXiv:2604.22750](https://arxiv.org/abs/2604.22750)).
- **Baseline anchor**: Compare against a naive serial-sum baseline (`quoted_minutes = sum(est_minutes)`) and a constant-median baseline via Standardized Accuracy ([Shepperd & MacDonell 2012](https://arxiv.org/pdf/2101.05426v1.pdf)).

### 4.3 Combining Into a Headline Number: 3 Options

*(Platform note: Valkyrie's `metric.py` displays the `reward` key in `[0, 1]` as the headline leaderboard score, while our offline analysis/write-up can show multi-metric tables and Pareto plots.)*

| Option | Formula / Presentation | Pros | Cons |
|---|---|---|---|
| **A. Multi-Metric Profile + Pareto Frontier** *(HAL / SlopCodeBench style)* | No combined scalar in analysis: table of `(Pass Rate, Cost Factor, Time Factor, Plan F1)` + 2D scatter of **Task Success vs. Forecast Accuracy** (Valkyrie `reward` = `tests_pass` or Option B) | Zero arbitrary weights; respects BAGEN's finding that task success and budget awareness decouple; cleanest scientific presentation | Doesn't give a single ranking number for a hackathon leaderboard |
| **B. Gated Continuous Log-Ratio Score in `[0, 1]`** *(Recommended for Valkyrie `reward`)* | `cost_s = exp(-\|cost_log_err\|) = min(c/ĉ, ĉ/c)`<br>`time_s = exp(-\|time_log_err\|) = min(t/t̂, t̂/t)`<br>`reward = tests_pass · sqrt(cost_s · time_s)`<br>*(0 if quote invalid or tests fail; optional: replace `tests_pass` with `unit_pass_rate` if all models fail full-pass)* | **No arbitrary band `B`**; symmetric (`1.5×` off = `0.67`, `2×` off = `0.50`, `3×` off = `0.33`); smooth & high-signal on small task counts; hard gate prevents cheap-stub gaming (like FrontierCode) | Still folds three dimensions into one scalar (can hide whether error is from cost or time unless paired with Option A's breakdown) |
| **C. Band-Thresholded Binary `delivered@B`** *(Original spec)* | `reward = 1` iff `tests_pass` AND `1/B ≤ actual/quoted ≤ B` for both cost & time (default `B = 1.5`) | Intuitive "on-time, on-budget" contractor story | Arbitrary cliff at `B = 1.5`; high variance on small hackathon datasets; risks 0% floor if frontier models miss by `2.5×–3.8×` as in AgentTime |

### Concrete Recommendation
Use **Option B** (`reward = tests_pass · exp(-0.5 · (|cost_log_err| + |time_log_err|))`, bounded in `[0, 1]`, with `0` for invalid quotes) as the single Valkyrie `metric.py` headline score so every run has a smooth, parameter-free, non-gameable `[0, 1]` reward — and pair it in the write-up and `analysis/` with **Option A** (the 4-pillar table, 2D Success vs. Forecast-Accuracy Pareto plot, shape-twin `wide/diamond/chain` contrast, and `delivered@B` sensitivity curve at `B = 1.25 / 1.5 / 2.0`).
