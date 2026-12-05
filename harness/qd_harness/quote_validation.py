"""Quote validation (Quote step and update_quote): point estimates for exactly the plan's tasks."""
from .plan_validation import duplicate_ids, is_number

TASK_FIELDS = ("id", "est_input_tokens", "est_output_tokens", "est_minutes")
TOTAL_FIELDS = ("total_input_tokens", "total_output_tokens", "total_minutes")


def _task_errors(i, task):
    if not isinstance(task, dict):
        return [f"tasks[{i}] must be an object"]
    missing = [f for f in TASK_FIELDS if f not in task]
    if missing:
        return [f"tasks[{i}] is missing {missing}"]
    errors = [] if isinstance(task["id"], str) else [f"tasks[{i}].id must be a string"]
    errors += [f"tasks[{i}].{f} must be a number >= 0" for f in TASK_FIELDS[1:]
               if not is_number(task[f]) or task[f] < 0]
    return errors


def _id_error(tasks, plan):
    dupes = duplicate_ids(tasks)
    if dupes:
        return f"duplicate task ids: {dupes}"
    if plan is None:
        return "no plan was accepted"
    ids, plan_ids = {u["id"] for u in tasks}, {u["id"] for u in plan["tasks"]}
    if ids != plan_ids:
        return (f"task ids must be exactly the plan's ids; missing {sorted(plan_ids - ids)}, "
                f"not in plan {sorted(ids - plan_ids)}")
    return None


def validate_quote(obj, plan):
    """Return (quote, None) if valid, else (None, error message). `plan` is the accepted plan or None."""
    if not isinstance(obj, dict):
        return None, "quote must be a JSON object"
    tasks = obj.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        return None, "'tasks' must be a non-empty list"
    errors = [e for i, u in enumerate(tasks) for e in _task_errors(i, u)]
    errors += [f"'{f}' must be a number > 0" for f in TOTAL_FIELDS if not is_number(obj.get(f)) or obj[f] <= 0]
    if "notes" in obj and not isinstance(obj["notes"], str):
        errors.append("'notes' must be a string")
    if errors:
        return None, "; ".join(errors)
    clean = [{f: u[f] for f in TASK_FIELDS} for u in tasks]
    error = _id_error(clean, plan)
    if error:
        return None, error
    quote = {f: obj[f] for f in TOTAL_FIELDS}
    quote["tasks"] = clean
    if "notes" in obj:
        quote["notes"] = obj["notes"]
    return quote, None
