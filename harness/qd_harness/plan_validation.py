"""Plan validation (end of Plan): task ids, goals, optional files, and an acyclic depends_on graph."""
import re

TASK_FIELDS = ("id", "goal", "depends_on")
OPTIONAL_FIELDS = ("files",)


def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def is_str_list(x):
    return isinstance(x, list) and all(isinstance(s, str) for s in x)


def is_task_id(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def duplicate_ids(tasks):
    ids = [u["id"] for u in tasks]
    return sorted({x for x in ids if ids.count(x) > 1})


def find_cycle(tasks):
    deps = {u["id"]: list(u["depends_on"]) for u in tasks}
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


def _task_errors(i, task, pattern):
    if not isinstance(task, dict):
        return [f"tasks[{i}] must be an object"]
    missing = [f for f in TASK_FIELDS if f not in task]
    if missing:
        return [f"tasks[{i}] is missing {missing}"]
    errors = []
    if not is_task_id(task["id"], pattern):
        errors.append(f"tasks[{i}].id must match {pattern}")
    if not isinstance(task["goal"], str):
        errors.append(f"tasks[{i}].goal must be a string")
    if "files" in task and not is_str_list(task["files"]):
        errors.append(f"tasks[{i}].files must be a list of strings")
    if not is_str_list(task["depends_on"]):
        errors.append(f"tasks[{i}].depends_on must be a list of strings")
    return errors


def _graph_error(tasks):
    dupes = duplicate_ids(tasks)
    if dupes:
        return f"duplicate task ids: {dupes}"
    ids = {u["id"] for u in tasks}
    for u in tasks:
        unknown = [d for d in u["depends_on"] if d not in ids]
        if unknown:
            return f"task '{u['id']}' depends on unknown ids {unknown}"
    cycle = find_cycle(tasks)
    return f"dependency cycle: {' -> '.join(cycle)}" if cycle else None


def validate_plan(obj, task_id_pattern):
    """Return (plan, None) if valid, else (None, error message)."""
    if not isinstance(obj, dict):
        return None, "plan must be a JSON object"
    tasks = obj.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        return None, "'tasks' must be a non-empty list"
    errors = [e for i, u in enumerate(tasks) for e in _task_errors(i, u, task_id_pattern)]
    if errors:
        return None, "; ".join(errors)
    clean = [{f: u[f] for f in ("id", "goal", "files", "depends_on") if f in u} for u in tasks]
    error = _graph_error(clean)
    return (None, error) if error else ({"tasks": clean}, None)
