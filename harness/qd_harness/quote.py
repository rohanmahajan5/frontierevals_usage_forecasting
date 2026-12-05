"""Quote validation (spec section 4 phase 2, schema in section 6)."""
import re

UNIT_ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
UNIT_FIELDS = ("id", "brief", "files", "depends_on", "est_cost_usd", "est_minutes")


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _is_str_list(x):
    return isinstance(x, list) and all(isinstance(s, str) for s in x)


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


def validate_quote(obj):
    """Return (quote, None) if valid, else (None, error message)."""
    if not isinstance(obj, dict):
        return None, "quote must be a JSON object"
    units = obj.get("units")
    if not isinstance(units, list) or not units:
        return None, "'units' must be a non-empty list"
    errors = []
    clean_units = []
    for i, unit in enumerate(units):
        if not isinstance(unit, dict):
            errors.append(f"units[{i}] must be an object")
            continue
        missing = [f for f in UNIT_FIELDS if f not in unit]
        if missing:
            errors.append(f"units[{i}] is missing {missing}")
            continue
        if not isinstance(unit["id"], str) or not UNIT_ID_RE.match(unit["id"]):
            errors.append(f"units[{i}].id must be 1-64 chars of letters, digits, '_', '-', '.'")
        if not isinstance(unit["brief"], str):
            errors.append(f"units[{i}].brief must be a string")
        if not _is_str_list(unit["files"]):
            errors.append(f"units[{i}].files must be a list of strings")
        if not _is_str_list(unit["depends_on"]):
            errors.append(f"units[{i}].depends_on must be a list of strings")
        for f in ("est_cost_usd", "est_minutes"):
            if not _is_number(unit[f]) or unit[f] < 0:
                errors.append(f"units[{i}].{f} must be a number >= 0")
        clean_units.append({f: unit[f] for f in UNIT_FIELDS})
    for f in ("total_cost_usd", "total_minutes"):
        if not _is_number(obj.get(f)) or obj.get(f) <= 0:
            errors.append(f"'{f}' must be a number > 0")
    notes = obj.get("notes", "")
    if not isinstance(notes, str):
        errors.append("'notes' must be a string")
    if errors:
        return None, "; ".join(errors)

    ids = [u["id"] for u in clean_units]
    dupes = sorted({x for x in ids if ids.count(x) > 1})
    if dupes:
        return None, f"duplicate unit ids: {dupes}"
    id_set = set(ids)
    for u in clean_units:
        unknown = [d for d in u["depends_on"] if d not in id_set]
        if unknown:
            return None, f"unit '{u['id']}' depends on unknown ids {unknown}"
        if u["id"] in u["depends_on"]:
            return None, f"unit '{u['id']}' depends on itself"
    cycle = find_cycle(clean_units)
    if cycle:
        return None, f"dependency cycle: {' -> '.join(cycle)}"

    quote = {
        "units": clean_units,
        "total_cost_usd": obj["total_cost_usd"],
        "total_minutes": obj["total_minutes"],
        "notes": notes,
    }
    return quote, None
