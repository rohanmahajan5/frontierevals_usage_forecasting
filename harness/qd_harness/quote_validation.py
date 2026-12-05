"""Quote validation (Quote step and update_quote): point estimates for exactly the plan's units."""
from .plan_validation import duplicate_ids, is_number

UNIT_FIELDS = ("id", "est_input_tokens", "est_output_tokens", "est_minutes")
TOTAL_FIELDS = ("total_input_tokens", "total_output_tokens", "total_minutes")


def _unit_errors(i, unit):
    if not isinstance(unit, dict):
        return [f"units[{i}] must be an object"]
    missing = [f for f in UNIT_FIELDS if f not in unit]
    if missing:
        return [f"units[{i}] is missing {missing}"]
    errors = [] if isinstance(unit["id"], str) else [f"units[{i}].id must be a string"]
    errors += [f"units[{i}].{f} must be a number >= 0" for f in UNIT_FIELDS[1:]
               if not is_number(unit[f]) or unit[f] < 0]
    return errors


def _id_error(units, plan):
    dupes = duplicate_ids(units)
    if dupes:
        return f"duplicate unit ids: {dupes}"
    if plan is None:
        return "no plan was accepted"
    ids, plan_ids = {u["id"] for u in units}, {u["id"] for u in plan["units"]}
    if ids != plan_ids:
        return (f"unit ids must be exactly the plan's ids; missing {sorted(plan_ids - ids)}, "
                f"not in plan {sorted(ids - plan_ids)}")
    return None


def validate_quote(obj, plan):
    """Return (quote, None) if valid, else (None, error message). `plan` is the accepted plan or None."""
    if not isinstance(obj, dict):
        return None, "quote must be a JSON object"
    units = obj.get("units")
    if not isinstance(units, list) or not units:
        return None, "'units' must be a non-empty list"
    errors = [e for i, u in enumerate(units) for e in _unit_errors(i, u)]
    errors += [f"'{f}' must be a number > 0" for f in TOTAL_FIELDS if not is_number(obj.get(f)) or obj[f] <= 0]
    if "notes" in obj and not isinstance(obj["notes"], str):
        errors.append("'notes' must be a string")
    if errors:
        return None, "; ".join(errors)
    clean = [{f: u[f] for f in UNIT_FIELDS} for u in units]
    error = _id_error(clean, plan)
    if error:
        return None, error
    quote = {f: obj[f] for f in TOTAL_FIELDS}
    quote["units"] = clean
    if "notes" in obj:
        quote["notes"] = obj["notes"]
    return quote, None
