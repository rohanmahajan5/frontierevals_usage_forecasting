# Phase 3: Execute

{{quote_status}}

Deliver the job now:

- `spawn_subagent(unit_id, prompt)` starts a subagent and returns immediately. Use your quoted unit ids; any other id is allowed but is logged as unplanned. The prompt is the subagent's whole conversation: it knows only what you write there (plus what it reads in the repository), so make it self-contained (goal, files it owns, required API, what other units provide, and to call `done` when finished).
- `wait(unit_ids)` blocks until those subagents finish and returns their summaries.
- `read_file`, `list_dir`, `grep` let you check their work; `run_visible_tests()` runs the repository's visible smoke tests.
- `finish(report)` ends the job. If any subagent is still running when you call `finish`, the harness waits for it first and your clock moves to its finish time.

You cannot write code yourself; if a unit is wrong, spawn a subagent to fix it.
