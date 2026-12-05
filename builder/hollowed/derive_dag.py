"""Derive the ground-truth unit DAG from static import and call analysis (`ast`).

Nodes are top-level functions/classes and methods (``Class.method``) of every module in
the package, analysed on the *original* (oracle) source. Edges are name references:
imported names (``from ._text import quote``), module attributes (``_encoder.encode``),
same-module top-level names, ``self.<method>`` within a class, and a reference to a class, which
resolves to the class and all of its methods (instances' methods may run). Module-level statements count as a
``<module>`` node of their file.

Unit U depends on unit V (V != U) when a traversal starting from every node in U's file
reaches a *hollowed* node of V's file, walking freely through non-hollowed code (in any
file, including V's) and stopping at the first hollowed node of another unit. This is
"which hollowed code must work for U's file to work". ``depends_on`` is the transitive
reduction of that relation; the raw direct relation and the closure are kept too.
"""

from __future__ import annotations

import ast
from pathlib import Path


def _module_name(path: Path, package_dir: Path) -> str:
    return path.relative_to(package_dir).with_suffix("").as_posix().replace("/", ".")


class _ModuleInfo:
    def __init__(self, name: str, tree: ast.Module) -> None:
        self.name = name
        self.tree = tree
        self.top: dict[str, ast.AST] = {}
        self.imported: dict[str, tuple[str, str]] = {}  # local -> (module, name)
        self.module_alias: dict[str, str] = {}  # local -> module
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self.top[node.name] = node
            elif isinstance(node, ast.ImportFrom) and node.level == 1:
                for alias in node.names:
                    local = alias.asname or alias.name
                    if node.module is None:
                        self.module_alias[local] = alias.name
                    else:
                        self.imported[local] = (node.module, alias.name)


def _nodes(info: _ModuleInfo) -> dict[str, list[ast.AST]]:
    """Node name -> AST roots whose references belong to that node."""
    nodes: dict[str, list[ast.AST]] = {"<module>": []}
    for node in info.tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            nodes[node.name] = [node]
        elif isinstance(node, ast.ClassDef):
            header: list[ast.AST] = [*node.bases, *node.decorator_list]
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    nodes[f"{node.name}.{item.name}"] = [item]
                else:
                    header.append(item)
            nodes[node.name] = header
        else:
            nodes["<module>"].append(node)
    return nodes


def build_graph(package_dir: Path) -> dict[tuple[str, str], set[tuple[str, str]]]:
    infos: dict[str, _ModuleInfo] = {}
    for path in sorted(package_dir.rglob("*.py")):
        name = _module_name(path, package_dir)
        infos[name] = _ModuleInfo(name, ast.parse(path.read_text(encoding="utf-8")))

    graph: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for mod, info in infos.items():
        node_roots = _nodes(info)
        methods_by_class: dict[str, set[str]] = {}
        for key in node_roots:
            if "." in key:
                cls, meth = key.split(".", 1)
                methods_by_class.setdefault(cls, set()).add(meth)

        def resolve(target_mod: str, name: str) -> set[tuple[str, str]]:
            target = infos.get(target_mod)
            if target is None:
                return set()
            if name in target.imported:  # re-export
                return resolve(*target.imported[name])
            if name not in target.top:
                return {(target_mod, "<module>")}
            out = {(target_mod, name)}
            cls_node = target.top[name]
            if isinstance(cls_node, ast.ClassDef):
                # Using a class means its instances' methods may run.
                for item in cls_node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        out.add((target_mod, f"{name}.{item.name}"))
            return out

        for key, roots in node_roots.items():
            edges: set[tuple[str, str]] = set()
            cls = key.split(".", 1)[0] if "." in key else None
            if cls is not None:
                edges.add((mod, cls))
            for root in roots:
                for node in ast.walk(root):
                    if isinstance(node, ast.Name):
                        if node.id in info.imported:
                            edges |= resolve(*info.imported[node.id])
                        elif node.id in info.top and node.id != key:
                            edges |= resolve(mod, node.id)
                    elif isinstance(node, ast.Attribute) and isinstance(
                        node.value, ast.Name
                    ):
                        base = node.value.id
                        if base in info.module_alias:
                            edges |= resolve(info.module_alias[base], node.attr)
                        elif base in ("self", "cls") and cls is not None:
                            if node.attr in methods_by_class.get(cls, set()):
                                edges.add((mod, f"{cls}.{node.attr}"))
            # The package __init__ and module-level code are always executed on import.
            edges.add((mod, "<module>"))
            edges.discard((mod, key))
            graph[(mod, key)] = edges
        for imported_mod, _ in info.imported.values():
            graph[(mod, "<module>")].add((imported_mod, "<module>"))
    return graph


def derive(
    package_dir: Path, units: dict[str, tuple[str, list[str]]]
) -> dict[str, dict[str, list[str]]]:
    """units: unit id -> (module file relative to package_dir, hollowed qualnames)."""
    graph = build_graph(package_dir)
    module_of_unit = {
        uid: _module_name(package_dir / Path(f).name, package_dir)
        for uid, (f, _) in units.items()
    }
    hollowed: dict[tuple[str, str], str] = {}
    for uid, (_, names) in units.items():
        for qual in names:
            hollowed[(module_of_unit[uid], qual)] = uid

    direct: dict[str, set[str]] = {}
    for uid, mod in module_of_unit.items():
        start = [n for n in graph if n[0] == mod]
        seen = set(start)
        stack = list(start)
        deps: set[str] = set()
        while stack:
            node = stack.pop()
            for nxt in graph.get(node, set()):
                if nxt in seen:
                    continue
                seen.add(nxt)
                owner = hollowed.get(nxt)
                if owner is not None and owner != uid:
                    deps.add(owner)
                    continue
                stack.append(nxt)
        direct[uid] = deps

    closure: dict[str, set[str]] = {}

    def close(uid: str, trail: tuple[str, ...] = ()) -> set[str]:
        if uid in closure:
            return closure[uid]
        if uid in trail:
            raise ValueError(f"cycle: {trail + (uid,)}")
        out: set[str] = set()
        for dep in direct[uid]:
            out |= {dep} | close(dep, trail + (uid,))
        closure[uid] = out
        return out

    for uid in units:
        close(uid)
    reduced = {
        uid: {d for d in deps if not any(d in closure[o] for o in deps if o != d)}
        for uid, deps in direct.items()
    }
    return {
        uid: {
            "depends_on": sorted(reduced[uid]),
            "depends_on_direct": sorted(direct[uid]),
            "depends_on_transitive": sorted(closure[uid]),
        }
        for uid in units
    }
