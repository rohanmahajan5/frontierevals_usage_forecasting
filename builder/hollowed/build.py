"""Build the hollowed real-repo task (spec 8.2) from an upstream library release.

Usage:
    python3 builder/hollowed/build.py            # (re)generate datasets/hollowed/<task_id>/
    python3 builder/hollowed/build.py --verify   # also check hollowed fails / oracle passes

Everything about the library lives in CONFIG. Steps:
1. Clone the upstream release (and the TOON spec) into builder/hollowed/.cache/.
2. workdir/: the upstream repo with the CONFIG units hollowed Commit0-style (signature
   and docstring kept, body `raise NotImplementedError`), plus visible smoke tests.
3. solution/files/: the original unit files; solution/solve.sh copies them back.
4. tests/: upstream tests as hidden tests, truth_dag.json (derived with `ast`), and the
   shared verifier (scorer/test.sh, scorer/scorer.py, scorer/pytest.ini, config).
5. task.toml from builder/templates/task.toml, instruction.md from templates/.

--verify needs python3 with the CONFIG["test_deps"] packages installed.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

CONFIG = {
    "task_id": "toon_format",
    "task_name": "hollowed-toon",
    "library": {
        "name": "toon-format",
        "import_name": "toon_format",
        "version": "1.2.0",
        "tag": "v1.2.0",
        "commit": "536a508d486847cb01ec1869cf21d1f7556b0db0",
        "license": "MIT",
        "first_release": "2025-11-01 (0.1.0)",
        "release_date": "2026-10-18",
        "repo": "https://github.com/toon-format/toon-python.git",
        "source_url": "https://github.com/toon-format/toon-python/tree/v1.2.0",
        "pypi_url": "https://pypi.org/project/toon-format/",
    },
    "spec": {
        "spec_version": "4.4",
        "spec_license": "MIT",
        "spec_commit": "d09c3d33e37389345a74bd96981eb96dd9be6c5e",
        "spec_url": "https://github.com/toon-format/spec/tree/v4.4.0",
        "repo": "https://github.com/toon-format/spec.git",
        "tag": "v4.4.0",
    },
    # upstream path -> workdir path. The package moves to the repo root because the
    # shared test.sh puts only REPO_DIR on PYTHONPATH.
    "workdir_copy": {
        "src/toon_format": "toon_format",
        "docs": "docs",
        "README.md": "README.md",
        "LICENSE": "LICENSE",
        "CHANGELOG.md": "CHANGELOG.md",
        "spec:SPEC.md": "docs/SPEC.md",
        "spec:LICENSE": "docs/SPEC-LICENSE",
    },
    "package": "toon_format",
    # unit id -> file in the package, hollowed functions, hidden test files
    "units": {
        "text": {
            "file": "_text.py",
            "hollow": [
                "is_number_token", "_escape_char", "quote", "_needs_quotes",
                "encode_string", "encode_key", "format_decimal", "format_float",
            ],
            "tests": ["test_text.py"],
        },
        "encoder": {
            "file": "_encoder.py",
            "hollow": [
                "_is_primitive", "_shape", "_keyed_shape", "_leaves",
                "_Encoder.emit", "_Encoder.root", "_Encoder.primitive", "_Encoder.join",
                "_Encoder.field_list", "_Encoder.fields", "_Encoder.field",
                "_Encoder.array", "_Encoder.keyed", "_Encoder.item",
            ],
            "tests": ["test_encode.py"],
        },
        "decoder": {
            "file": "_decoder.py",
            "hollow": [
                "_split_lines", "_quoted_end", "_find_unquoted", "_split",
                "_Parser.unescape", "_Parser.quoted", "_Parser.key",
                "_Parser.primitive", "_Parser.number", "_Parser.values",
            ],
            "tests": ["test_decode.py"],
        },
        "pydantic": {
            "file": "pydantic.py",
            "hollow": [
                "ToonPydanticModel.schema_to_toon",
                "ToonPydanticModel.model_dump_toon",
                "ToonPydanticModel.model_validate_toon",
            ],
            "tests": ["test_pydantic.py"],
        },
    },
    "integration_tests": ["test_api.py", "test_spec_fixtures.py", "test_roundtrip.py"],
    # Copied from upstream tests/ next to the hidden tests (conftest.py is not: the
    # shared test.sh runs pytest with --noconftest).
    "test_support": ["__init__.py", "strategies.py", "fixtures"],
    # Hidden tests written for this task instead of copied (see templates/SOURCE.md).
    "adapted_tests": ["test_text.py"],
    "test_deps": ["pytest==9.2.0", "hypothesis==6.168.5", "pydantic==2.14.4", "attrs==26.1.0"],
}

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TEMPLATES = HERE / "templates"
TASK = ROOT / "datasets" / "hollowed" / CONFIG["task_id"]
SHARED_VERIFIER = {  # repo file -> task file
    "scorer/test.sh": "tests/test.sh",
    "scorer/scorer.py": "tests/scorer.py",
    "scorer/pytest.ini": "tests/pytest.ini",
    "config/qd_config.json": "tests/qd_config.json",
}
TASK_TOML_TEMPLATE = ROOT / "builder" / "templates" / "task.toml"
SOLVE_SH = """\
#!/usr/bin/env bash
set -euo pipefail
REPO_DIR="${REPO_DIR:-/app}"
cp -r "$(cd "$(dirname "$0")" && pwd)/files/." "$REPO_DIR/"
"""
DERIVATION = (
    "builder/hollowed/build.py (derive_dag) on the original {name} {tag} source: Python "
    "ast reference graph over all functions, classes and methods of the package "
    "(imported names, module attributes, same-module names, self.method, a class "
    "reference -> all its methods; module-level code -> imported modules). Unit U "
    "depends on V if a walk from every node of U's file through non-hollowed code "
    "reaches a hollowed function of V's file. depends_on is the transitive reduction; "
    "depends_on_direct and depends_on_transitive are the raw relation and its closure."
)


# ---------- files ----------

def clone(url: str, tag: str, dest: Path) -> Path:
    if not dest.exists():
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", tag, url, str(dest)], check=True)
    return dest


def copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    else:
        shutil.copy2(src, dst)


def render(template: str, values: dict) -> str:
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", str(value))
    return template


def unit_path(unit: dict) -> str:
    return f"{CONFIG['package']}/{unit['file']}"


# ---------- hollowing ----------

def qualified_functions(tree: ast.Module) -> dict[str, ast.FunctionDef]:
    found = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found[node.name] = node
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    found[f"{node.name}.{item.name}"] = item
    return found


def has_docstring(func: ast.FunctionDef) -> bool:
    first = func.body[0]
    return isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str)


def names_loaded(nodes: list[ast.AST]) -> set[str]:
    return {n.id for root in nodes for n in ast.walk(root) if isinstance(n, ast.Name)}


def body_cut(func: ast.FunctionDef, lines: list[str]) -> tuple[int, int, list[str]]:
    """Lines (1-based, inclusive) of the body after the docstring, and their replacement."""
    indent = " " * func.body[0].col_offset
    body = func.body[1:] if has_docstring(func) else func.body
    if not body:
        end = func.body[0].end_lineno
        return end + 1, end, [f"{indent}raise NotImplementedError"]
    start = body[0].lineno
    while start - 1 > func.body[0].end_lineno and lines[start - 2].strip():  # leading comments
        start -= 1
    return start, func.end_lineno, [f"{indent}raise NotImplementedError"]


def kept_names(tree: ast.Module, hollowed: list[ast.FunctionDef]) -> set[str]:
    """Names referenced by code that survives hollowing (signatures included)."""
    hollowed_ids = {id(f) for f in hollowed}
    roots: list[ast.AST] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            roots += [i for i in node.body if id(i) not in hollowed_ids] + node.decorator_list + node.bases
        elif id(node) not in hollowed_ids and not isinstance(node, (ast.Assign, ast.AnnAssign)):
            roots.append(node)
    for func in hollowed:
        roots += [*func.decorator_list, func.args] + ([func.returns] if func.returns else [])
    return names_loaded(roots)


def constant_cuts(tree: ast.Module, lines: list[str], hollowed: list[ast.FunctionDef]) -> list[tuple[int, int, list[str]]]:
    """Private module constants used only by hollowed bodies: they encode the solution."""
    used_elsewhere = kept_names(tree, hollowed)
    used_in_hollowed = names_loaded([b for f in hollowed for b in f.body])
    cuts = []
    for node in tree.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        names = [t.id for t in targets if isinstance(t, ast.Name)]
        private = names and all(n.startswith("_") and n != "__all__" for n in names)
        if not private or any(n in used_elsewhere for n in names) or not any(n in used_in_hollowed for n in names):
            continue
        start, end = node.lineno, node.end_lineno
        while start > 1 and lines[start - 2].lstrip().startswith("#"):  # comment block above
            start -= 1
        if start > 1 and not lines[start - 2].strip() and end < len(lines) and not lines[end].strip():
            end += 1  # avoid leaving two blank lines
        cuts.append((start, end, []))
    return cuts


def hollow_source(source: str, targets: list[str]) -> str:
    tree = ast.parse(source)
    functions = qualified_functions(tree)
    missing = [t for t in targets if t not in functions]
    if missing:
        raise KeyError(f"functions not found: {missing}")
    hollowed = [functions[t] for t in targets]
    lines = source.split("\n")
    cuts = [body_cut(f, lines) for f in hollowed] + constant_cuts(tree, lines, hollowed)
    for start, end, replacement in sorted(cuts, reverse=True):
        lines[start - 1:end] = replacement
    result = "\n".join(lines)
    ast.parse(result)
    return result


# ---------- truth DAG ----------

def module_index(tree: ast.Module) -> tuple[dict, dict, dict]:
    """top-level defs, `from .m import x` names, `from . import m` aliases."""
    top, imported, aliases = {}, {}, {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            top[node.name] = node
        elif isinstance(node, ast.ImportFrom) and node.level == 1:
            for alias in node.names:
                local = alias.asname or alias.name
                if node.module is None:
                    aliases[local] = alias.name
                else:
                    imported[local] = (node.module, alias.name)
    return top, imported, aliases


def graph_nodes(tree: ast.Module) -> dict[str, list[ast.AST]]:
    """Node name (function, Class, Class.method, <module>) -> AST roots it owns."""
    nodes: dict[str, list[ast.AST]] = {"<module>": []}
    for node in tree.body:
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


def reference_graph(package_dir: Path) -> dict[tuple[str, str], set[tuple[str, str]]]:
    modules = {p.stem: ast.parse(p.read_text()) for p in sorted(package_dir.glob("*.py"))}
    index = {m: module_index(t) for m, t in modules.items()}

    def resolve(mod: str, name: str) -> set[tuple[str, str]]:
        if mod not in index:
            return set()
        top, imported, _ = index[mod]
        if name in imported:
            return resolve(*imported[name])
        if name not in top:
            return {(mod, "<module>")}
        out = {(mod, name)}
        if isinstance(top[name], ast.ClassDef):  # instances' methods may run
            out |= {(mod, f"{name}.{i.name}") for i in top[name].body if isinstance(i, (ast.FunctionDef, ast.AsyncFunctionDef))}
        return out

    graph = {}
    for mod, tree in modules.items():
        top, imported, aliases = index[mod]
        nodes = graph_nodes(tree)
        for key, roots in nodes.items():
            cls = key.split(".", 1)[0] if "." in key else None
            edges = {(mod, "<module>")} | ({(mod, cls)} if cls else set())
            for node in (n for r in roots for n in ast.walk(r)):
                if isinstance(node, ast.Name) and node.id in imported:
                    edges |= resolve(*imported[node.id])
                elif isinstance(node, ast.Name) and node.id in top and node.id != key:
                    edges |= resolve(mod, node.id)
                elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                    if node.value.id in aliases:
                        edges |= resolve(aliases[node.value.id], node.attr)
                    elif node.value.id in ("self", "cls") and cls and f"{cls}.{node.attr}" in nodes:
                        edges.add((mod, f"{cls}.{node.attr}"))
            edges.discard((mod, key))
            graph[(mod, key)] = edges
        graph[(mod, "<module>")] |= {(m, "<module>") for m, _ in imported.values()}
    return graph


def direct_dependencies(graph: dict, units: dict) -> dict[str, set[str]]:
    owner = {(Path(u["file"]).stem, q): uid for uid, u in units.items() for q in u["hollow"]}
    direct = {}
    for uid, unit in units.items():
        start = [n for n in graph if n[0] == Path(unit["file"]).stem]
        seen, stack, deps = set(start), list(start), set()
        while stack:
            for nxt in graph.get(stack.pop(), set()) - seen:
                seen.add(nxt)
                if owner.get(nxt, uid) != uid:
                    deps.add(owner[nxt])
                else:
                    stack.append(nxt)
        direct[uid] = deps
    return direct


def transitive_closure(direct: dict[str, set[str]]) -> dict[str, set[str]]:
    closure = {u: set(d) for u, d in direct.items()}
    changed = True
    while changed:
        changed = False
        for u in closure:
            extra = set().union(*(closure[d] for d in closure[u])) - closure[u]
            if u in extra:
                raise ValueError(f"dependency cycle through {u}")
            if extra:
                closure[u] |= extra
                changed = True
    return closure


def derive_dag(package_dir: Path, units: dict) -> dict[str, dict[str, list[str]]]:
    direct = direct_dependencies(reference_graph(package_dir), units)
    closure = transitive_closure(direct)
    reduced = {u: {d for d in deps if not any(d in closure[o] for o in deps - {d})} for u, deps in direct.items()}
    return {
        u: {"depends_on": sorted(reduced[u]), "depends_on_direct": sorted(direct[u]), "depends_on_transitive": sorted(closure[u])}
        for u in units
    }


# ---------- task folder ----------

def build_workdir(upstream: Path, spec: Path) -> None:
    workdir = TASK / "workdir"
    sources = {"": upstream, "spec": spec}
    for src, dst in CONFIG["workdir_copy"].items():
        repo, _, rel = src.rpartition(":")
        copy(sources[repo] / rel, workdir / dst)
    for unit in CONFIG["units"].values():
        path = workdir / unit_path(unit)
        path.write_text(hollow_source(path.read_text(), unit["hollow"]))
    (workdir / "conftest.py").write_text("")  # puts the repo root on sys.path for pytest
    copy(TEMPLATES / "test_smoke.py", workdir / "tests_visible" / "test_smoke.py")


def build_solution(upstream: Path) -> None:
    package_src = upstream / "src" / CONFIG["package"]
    for unit in CONFIG["units"].values():
        copy(package_src / unit["file"], TASK / "solution" / "files" / unit_path(unit))
    solve = TASK / "solution" / "solve.sh"
    solve.write_text(SOLVE_SH)
    solve.chmod(0o755)


def all_test_files() -> list[str]:
    return [t for u in CONFIG["units"].values() for t in u["tests"]] + CONFIG["integration_tests"]


def build_hidden_tests(upstream: Path) -> None:
    hidden = TASK / "tests" / "hidden_tests"
    for name in CONFIG["test_support"]:
        copy(upstream / "tests" / name, hidden / name)
    for name in all_test_files():
        copy(TEMPLATES / name if name in CONFIG["adapted_tests"] else upstream / "tests" / name, hidden / name)
    unmapped = {p.name for p in (upstream / "tests").glob("test_*.py")} - set(all_test_files())
    assert not unmapped, f"upstream test files missing from CONFIG: {unmapped}"


def build_truth_dag(upstream: Path) -> dict:
    dag = derive_dag(upstream / "src" / CONFIG["package"], CONFIG["units"])
    truth = {
        "units": {
            uid: {"files": [unit_path(u)], **dag[uid], "tests": u["tests"], "hollowed": u["hollow"]}
            for uid, u in CONFIG["units"].items()
        },
        "integration_tests": CONFIG["integration_tests"],
        "derivation": DERIVATION.format(**CONFIG["library"]),
    }
    (TASK / "tests" / "truth_dag.json").write_text(json.dumps(truth, indent=2) + "\n")
    return truth


def check_shared_inputs() -> None:
    missing = [p for p in [*SHARED_VERIFIER, TASK_TOML_TEMPLATE.relative_to(ROOT)] if not (ROOT / p).exists()]
    if missing:
        raise SystemExit(f"missing shared inputs {missing}: merge the scorer and template PRs first")


def build_verifier() -> None:
    for src, dst in SHARED_VERIFIER.items():
        copy(ROOT / src, TASK / dst)
    (TASK / "tests" / "test.sh").chmod(0o755)


def build_task_toml() -> None:
    template = "".join(line for line in TASK_TOML_TEMPLATE.read_text().splitlines(True) if not line.startswith("# Copy to"))
    toml = render(template, {"TASK_NAME": CONFIG["task_name"], "DATASET": "hollowed", "SHAPE": "hollowed"})
    healthcheck = (
        "[environment.healthcheck]\n"
        "# The base image has no test tools; the hidden tests also need these.\n"
        f'command = "python3 -m pip install -q {" ".join(CONFIG["test_deps"])}"\n\n'
    )
    (TASK / "task.toml").write_text(toml.replace("[agent]\n", healthcheck + "[agent]\n", 1))


def build_docs() -> None:
    values = {**CONFIG["library"], **CONFIG["spec"]}
    (TASK / "instruction.md").write_text(render((TEMPLATES / "instruction.md").read_text(), values))
    (TASK / "tests" / "SOURCE.md").write_text(render((TEMPLATES / "SOURCE.md").read_text(), values))


def build(cache: Path) -> None:
    check_shared_inputs()
    upstream = clone(CONFIG["library"]["repo"], CONFIG["library"]["tag"], cache / "upstream")
    spec = clone(CONFIG["spec"]["repo"], CONFIG["spec"]["tag"], cache / "spec")
    shutil.rmtree(TASK, ignore_errors=True)
    build_workdir(upstream, spec)
    build_solution(upstream)
    build_hidden_tests(upstream)
    truth = build_truth_dag(upstream)
    build_verifier()
    build_task_toml()
    build_docs()
    print(f"built {TASK}: " + json.dumps({u: v["depends_on"] for u, v in truth["units"].items()}))


# ---------- verification ----------

def run_verifier(repo: Path, out: Path) -> dict:
    env = {**os.environ, "REPO_DIR": str(repo), "VERIFIER_DIR": str(out), "QD_ARTIFACTS_DIR": str(out / "no_artifacts")}
    subprocess.run(["bash", str(TASK / "tests" / "test.sh")], env=env, capture_output=True)
    return json.loads((out / "scorecard.json").read_text())


def visible_tests_pass(repo: Path) -> bool:
    cmd = ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests_visible"]
    return subprocess.run(cmd, cwd=repo, capture_output=True).returncode == 0


def verify() -> None:
    tmp = Path(tempfile.mkdtemp())
    failures = []

    hollow = tmp / "hollow"
    shutil.copytree(TASK / "workdir", hollow)
    card = run_verifier(hollow, tmp / "v_hollow")
    passing = [f for f, r in card["tests"]["per_file"].items() if r["ok"]]
    print(f"hollowed: tests_pass={card['tests_pass']}, hidden files passing={passing}, visible pass={visible_tests_pass(hollow)}")
    if card["tests_pass"] or passing or visible_tests_pass(hollow):
        failures.append("hollowed repo passes something")

    oracle = tmp / "oracle"
    shutil.copytree(TASK / "workdir", oracle)
    subprocess.run(["bash", str(TASK / "solution" / "solve.sh")], env={**os.environ, "REPO_DIR": str(oracle)}, check=True)
    card = run_verifier(oracle, tmp / "v_oracle")
    print(f"oracle: tests_pass={card['tests_pass']}, visible pass={visible_tests_pass(oracle)}")
    if not card["tests_pass"] or not visible_tests_pass(oracle):
        failures.append(f"oracle fails: {card['tests']['per_file']}")

    for uid, unit in CONFIG["units"].items():
        single = tmp / f"only_{uid}"
        shutil.copytree(oracle, single)
        shutil.copy(TASK / "workdir" / unit_path(unit), single / unit_path(unit))
        per_file = run_verifier(single, tmp / f"v_{uid}")["tests"]["per_file"]
        failing = {t: per_file[t].get("failures", 0) + per_file[t].get("errors", 0) for t in unit["tests"]}
        print(f"only {uid} hollowed: failing tests {failing}")
        if not all(failing.values()):
            failures.append(f"{uid}: own tests pass while hollowed")

    shutil.rmtree(tmp)
    if failures:
        raise SystemExit("VERIFY FAILED: " + "; ".join(failures))
    print("VERIFY OK")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", type=Path, default=HERE / ".cache", help="where upstream clones are kept")
    parser.add_argument("--verify", action="store_true", help="after building, check hollowed vs oracle")
    args = parser.parse_args()
    build(args.cache)
    if args.verify:
        verify()


if __name__ == "__main__":
    main()
