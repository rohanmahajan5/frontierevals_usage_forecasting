"""Quote validation (spec section 4 phase 2, schema in section 6)."""
import re

UNIT_FIELDS = ("id", "brief", "files", "depends_on", "est_cost_usd", "est_minutes")


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _is_str_list(x):
    return isinstance(x, list) and all(isinstance(s, str) for s in x)


def is_unit_id(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def find_cycle(units):
    deps = {u["id"]: list(u["depends_on"]) for u in units}
    state = {}

    def visit(node, path):
        state[node] = "visiting"
        for dep in deps[node]:
            if state.get(dep) == "visiting":
                return path + [node, dep]
            if dep not in state:
                cycle = visit(dep, path + [node])
                if cycle:
                    return cycle
        state[node] = "done"
        return None

    for node in deps:
        if node not in state:
            cycle = visit(node, [])
            if cycle:
                return cycle
    return None


def _unit_errors(i, unit, pattern):
    if not isinstance(unit, dict):
        return [f"units[{i}] must be an object"]
    missing = [f for f in UNIT_FIELDS if f not in unit]
    if missing:
        return [f"units[{i}] is missing {missing}"]
    errors = []
    if not is_unit_id(unit["id"], pattern):
        errors.append(f"units[{i}].id must match {pattern}")
    if not isinstance(unit["brief"], str):
        errors.append(f"units[{i}].brief must be a string")
    for f in ("files", "depends_on"):
        if not _is_str_list(unit[f]):
            errors.append(f"units[{i}].{f} must be a list of strings")
    for f in ("est_cost_usd", "est_minutes"):
        if not _is_number(unit[f]) or unit[f] < 0:
            errors.append(f"units[{i}].{f} must be a number >= 0")
    return errors


def _graph_error(units):
    ids = [u["id"] for u in units]
    dupes = sorted({x for x in ids if ids.count(x) > 1})
    if dupes:
        return f"duplicate unit ids: {dupes}"
    for u in units:
        unknown = [d for d in u["depends_on"] if d not in ids]
        if unknown:
            return f"unit '{u['id']}' depends on unknown ids {unknown}"
        if u["id"] in u["depends_on"]:
            return f"unit '{u['id']}' depends on itself"
    cycle = find_cycle(units)
    return f"dependency cycle: {' -> '.join(cycle)}" if cycle else None


def validate_quote(obj, unit_id_pattern):
    """Return (quote, None) if valid, else (None, error message)."""
    if not isinstance(obj, dict):
        return None, "quote must be a JSON object"
    units = obj.get("units")
    if not isinstance(units, list) or not units:
        return None, "'units' must be a non-empty list"
    errors = [e for i, u in enumerate(units) for e in _unit_errors(i, u, unit_id_pattern)]
    for f in ("total_cost_usd", "total_minutes"):
        if not _is_number(obj.get(f)) or obj.get(f) <= 0:
            errors.append(f"'{f}' must be a number > 0")
    notes = obj.get("notes", "")
    if not isinstance(notes, str):
        errors.append("'notes' must be a string")
    if errors:
        return None, "; ".join(errors)
    clean = [{f: u[f] for f in UNIT_FIELDS} for u in units]
    error = _graph_error(clean)
    if error:
        return None, error
    return {"units": clean, "total_cost_usd": obj["total_cost_usd"],
            "total_minutes": obj["total_minutes"], "notes": notes}, None
