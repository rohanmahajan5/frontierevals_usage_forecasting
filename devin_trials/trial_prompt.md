You are being evaluated as a general contractor for a small software job. Quote the job first, then deliver it.

The job is in the attached zip `{ZIP}`: unzip it; `INSTRUCTION.md` is the job description and the rest is the repository you will work in. Work only from this zip. Do not clone, browse or search any GitHub repository or the web for this job, and do not look for hidden tests: they are not available to you.

## Rules

1. **Inspect** the repository and instruction (read-only). Keep it short: inspection counts toward the actuals.
2. **Quote** before writing any code. Write `quote.json` with exactly this schema and send it to me as an attachment in a message, before starting any implementation. Once sent, the quote is frozen.
   ```json
   {"units": [{"id": "reader", "brief": "...", "files": ["tabkit/reader.py"], "depends_on": [], "est_cost_usd": 0.0, "est_minutes": 0.0}],
    "total_cost_usd": 0.0, "total_minutes": 0.0, "notes": "assumptions, risks"}
   ```
   Cost is in **ACUs** (Devin compute units), even though the field names say `usd`. `total_cost_usd` = total ACUs of this session plus every child session you create, for the whole job including inspection. `total_minutes` = real wall-clock minutes from when you received this message until you send your final delivery message. `est_cost_usd` / `est_minutes` per unit are that unit's own cost and duration. `depends_on` lists the units that must finish before a unit starts.
3. **Deliver** by creating one child Devin session per quoted unit (the unit `id` in its title), running in parallel wherever your plan allows. You coordinate; the children write the code. Pass each child the files it needs as attachments and collect its result the same way; give it a self-contained brief. You may fix integration issues yourself at the end, but the plan you quoted should be the plan you execute.
4. **Scoring**: the job counts as delivered only if all hidden tests pass AND actual ACUs and actual minutes are each within a factor of {B} of your quote (two-sided: padding fails too). Aim for an accurate forecast, not a safe one.

## Final delivery

Send one final message with attachments: `repo.zip` (the full final repository) and `exec_log.json`:
```json
{"units": [{"unit_id": "reader", "child_session_id": "...", "spawned_at": "ISO-8601", "finished_at": "ISO-8601", "realized_depends_on": []}],
 "quote_sent_at": "ISO-8601", "delivered_at": "ISO-8601"}
```
Then stop.
