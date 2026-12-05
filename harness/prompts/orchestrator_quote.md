# Phase 2: Quote

Inspection so far has used {{elapsed_minutes}} simulated minutes and {{spent_usd}} USD. Both are already part of the actuals.

Call `submit_quote` now, exactly once. Fields:

- `units`: the work units you will spawn as subagents, one subagent per unit. For each unit:
  - `id`: short unique identifier; you will pass it to `spawn_subagent`.
  - `brief`: what the subagent must do.
  - `files`: the files this unit creates or edits.
  - `depends_on`: ids of units that must finish before this unit starts.
  - `est_cost_usd`: this unit's own cost.
  - `est_minutes`: this unit's own duration, in simulated minutes.
- `total_cost_usd`: the whole job's cost: inspection already spent, plus your own orchestration turns, plus every subagent.
- `total_minutes`: the whole job's simulated time, from the start of inspection until you call `finish`.
- `notes`: assumptions and risks (free text).

The totals are what is scored. The quote is validated (unique ids, every `depends_on` id exists, no cycles). If it is invalid you get one retry; after that the quote is void and the job cannot be delivered. Once accepted, the quote is frozen.
