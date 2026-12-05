"""Plan validation (end of Plan): unit ids, goals, files, and an acyclic depends_on graph."""
import re

UNIT_FIELDS = ("id", "goal", "files", "depends_on")


def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def is_str_list(x):
    return isinstance(x, list) and all(isinstance(s, str) for s in x)


def is_unit_id(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def duplicate_ids(units):
    ids = [u["id"] for u in units]
    return sorted({x for x in ids if ids.count(x) > 1})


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
    if not isinstance(unit["goal"], str):
        errors.append(f"units[{i}].goal must be a string")
    if not is_str_list(unit["files"]) or not unit["files"]:
        errors.append(f"units[{i}].files must be a non-empty list of strings")
    if not is_str_list(unit["depends_on"]):
        errors.append(f"units[{i}].depends_on must be a list of strings")
    return errors


def _graph_error(units):
    dupes = duplicate_ids(units)
    if dupes:
        return f"duplicate unit ids: {dupes}"
    ids = {u["id"] for u in units}
    for u in units:
        unknown = [d for d in u["depends_on"] if d not in ids]
        if unknown:
            return f"unit '{u['id']}' depends on unknown ids {unknown}"
    cycle = find_cycle(units)
    return f"dependency cycle: {' -> '.join(cycle)}" if cycle else None


def validate_plan(obj, unit_id_pattern):
    """Return (plan, None) if valid, else (None, error message)."""
    if not isinstance(obj, dict):
        return None, "plan must be a JSON object"
    units = obj.get("units")
    if not isinstance(units, list) or not units:
        return None, "'units' must be a non-empty list"
    errors = [e for i, u in enumerate(units) for e in _unit_errors(i, u, unit_id_pattern)]
    if errors:
        return None, "; ".join(errors)
    clean = [{f: u[f] for f in UNIT_FIELDS} for u in units]
    error = _graph_error(clean)
    return (None, error) if error else ({"units": clean}, None)
