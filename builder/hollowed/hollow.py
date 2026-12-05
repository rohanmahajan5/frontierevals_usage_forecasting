"""Commit0-style hollowing: keep signatures and docstrings, bodies raise NotImplementedError.

Text-level rewrite guided by `ast`, so comments and layout elsewhere survive.
Private module-level constants referenced only from hollowed bodies are removed too
(together with the comment block directly above them), since they encode the solution.
"""

from __future__ import annotations

import ast


def _qualified_functions(tree: ast.Module) -> dict[str, ast.FunctionDef]:
    found: dict[str, ast.FunctionDef] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found[node.name] = node
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    found[f"{node.name}.{item.name}"] = item
    return found


def _has_docstring(func: ast.FunctionDef) -> bool:
    first = func.body[0]
    return (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    )


def _names_loaded(nodes: list[ast.AST]) -> set[str]:
    names: set[str] = set()
    for root in nodes:
        for node in ast.walk(root):
            if isinstance(node, ast.Name):
                names.add(node.id)
    return names


def hollow_source(source: str, targets: list[str]) -> str:
    tree = ast.parse(source)
    functions = _qualified_functions(tree)
    missing = [t for t in targets if t not in functions]
    if missing:
        raise KeyError(f"not found: {missing}")
    hollowed = [functions[t] for t in targets]
    hollowed_ids = {id(f) for f in hollowed}

    # Names referenced outside hollowed bodies (module level + kept functions).
    kept_roots: list[ast.AST] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if id(item) not in hollowed_ids:
                    kept_roots.append(item)
            kept_roots.extend(node.decorator_list + node.bases)
        elif id(node) not in hollowed_ids and not isinstance(
            node, (ast.Assign, ast.AnnAssign)
        ):
            kept_roots.append(node)
    for func in hollowed:
        kept_roots.extend(func.decorator_list)
        kept_roots.append(func.args)
        if func.returns is not None:
            kept_roots.append(func.returns)
    used_elsewhere = _names_loaded(kept_roots)
    used_in_hollowed = _names_loaded([b for f in hollowed for b in f.body])

    lines = source.split("\n")
    # (start, end, replacement) with 1-based inclusive line numbers
    edits: list[tuple[int, int, list[str]]] = []
    for func in hollowed:
        body = func.body[1:] if _has_docstring(func) else func.body
        indent = " " * func.body[0].col_offset
        if not body:
            assert func.body[0].end_lineno is not None
            line = func.body[0].end_lineno
            edits.append((line + 1, line, [f"{indent}raise NotImplementedError"]))
            continue
        start = body[0].lineno
        # Pull leading comments between docstring and first statement into the cut.
        while start - 1 > (func.body[0].end_lineno or 0) and lines[start - 2].strip():
            start -= 1
        assert func.end_lineno is not None
        edits.append((start, func.end_lineno, [f"{indent}raise NotImplementedError"]))

    for node in tree.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets_ = node.targets if isinstance(node, ast.Assign) else [node.target]
        names = [t.id for t in targets_ if isinstance(t, ast.Name)]
        if not names or not all(n.startswith("_") and n != "__all__" for n in names):
            continue
        if any(n in used_elsewhere for n in names):
            continue
        if not any(n in used_in_hollowed for n in names):
            continue
        start = node.lineno
        while start > 1 and lines[start - 2].lstrip().startswith("#"):
            start -= 1
        assert node.end_lineno is not None
        end = node.end_lineno
        # drop one trailing blank line when the cut is already preceded by one
        before_blank = start > 1 and not lines[start - 2].strip()
        if before_blank and end < len(lines) and not lines[end].strip():
            end += 1
        edits.append((start, end, []))

    for start, end, replacement in sorted(edits, key=lambda e: e[0], reverse=True):
        lines[start - 1 : end] = replacement
    result = "\n".join(lines)
    ast.parse(result)
    return result
