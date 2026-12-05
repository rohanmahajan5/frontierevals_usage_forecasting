"""Build the hollowed real-library tasks (spec 8.2) under datasets/hollowed/<task_id>/.

Usage:
    python3 builder/hollowed/build.py [TASK_ID ...]            # build (default: all)
    python3 builder/hollowed/build.py --verify [TASK_ID ...]   # build, then validate

Each LIBRARIES entry describes one upstream release. For each:
1. Clone the release tag into builder/hollowed/.cache/ (no .git is copied anywhere).
2. environment/workdir/ (baked into the image by environment/Dockerfile): the upstream
   docs and licence, with the package code deleted outright (no stubs). instruction.md
   gives only the public contract: signatures and docstrings of the public API.
3. solution/files/: the original package; solution/solve.sh copies it back.
4. tests/: the library's own test suite as hidden tests, truth_dag.json (file-level
   import graph of the original package, derived with ast: a recorded reference, not an
   answer key), and the shared verifier copied from scorer/ and config/.
5. --verify (SWE-bench style): run the verifier on the starting repo and on the oracle;
   every test must pass on the oracle, fail-to-pass = fails on start and passes on the
   oracle, pass-to-pass = passes on both. Results go to tests/validation.json.

--verify needs python3 with each library's test_deps installed.
"""

from __future__ import annotations

import argparse
import ast
import copy as copymod
import json
import os
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

LIBRARIES = {
    "toon_format": {
        "task_name": "hollowed-toon",
        "name": "toon-format",
        "version": "1.2.0",
        "tag": "v1.2.0",
        "repo": "https://github.com/toon-format/toon-python.git",
        "license": "MIT",
        "first_release": "2025-11-01 (0.1.0 on PyPI)",
        "release_date": "2026-10-18",
        "pypi": "https://pypi.org/project/toon-format/",
        "summary": "`toon-format`, a pure-Python implementation of TOON (Token-Oriented "
        "Object Notation, specification version 4.4, included as `docs/SPEC.md`), a compact "
        "line-oriented encoding of the JSON data model.",
        "runtime_note": "No runtime dependencies, except `pydantic` for "
        "`toon_format.pydantic`.",
        "package_src": "src/toon_format",  # upstream path of the package
        "package": "toon_format",  # import name = path in the starting repo
        "keep": {"docs": "docs", "README.md": "README.md", "LICENSE": "LICENSE", "CHANGELOG.md": "CHANGELOG.md"},
        "extra_sources": {  # other repos whose files ship in the starting repo
            "spec": {
                "repo": "https://github.com/toon-format/spec.git",
                "tag": "v4.4.0",
                "files": {"SPEC.md": "docs/SPEC.md", "LICENSE": "docs/SPEC-LICENSE"},
            },
        },
        "public_api": {  # import path -> public names (signatures + docstrings go in instruction.md)
            "toon_format": ["dumps", "dump", "loads", "load", "encode", "decode", "ToonDecodeError",
                            "Delimiter", "__toon_spec__", "__version__"],
            "toon_format.pydantic": ["ToonPydanticModel"],
        },
        "tests_dir": "tests",
        "test_support": ["__init__.py", "strategies.py", "fixtures"],
        "test_deps": ["pytest==9.2.0", "hypothesis==6.168.5", "pydantic==2.14.4", "attrs==26.1.0"],
        "smoke_test": "toon_format/test_smoke.py",
        "notes": "Upstream `conftest.py` (Hypothesis profile) is not shipped: the shared "
        "verifier runs pytest with `--noconftest`.",
    },
}

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TEMPLATES = HERE / "templates"
DATASET = ROOT / "datasets" / "hollowed"
SHARED_VERIFIER = {  # repo file -> task file
    "scorer/test.sh": "tests/test.sh",
    "scorer/scorer.py": "tests/scorer.py",
    "scorer/pytest.ini": "tests/pytest.ini",
    "config/qd_config.json": "tests/qd_config.json",
}
DOCKERFILE = "FROM python:3.12-slim\nRUN python3 -m pip install -q {deps}\nWORKDIR /app\nCOPY workdir/ /app/\n"
SOLVE_SH = """\
#!/usr/bin/env bash
set -euo pipefail
REPO_DIR="${REPO_DIR:-/app}"
cp -r "$(cd "$(dirname "$0")" && pwd)/files/." "$REPO_DIR/"
"""
DERIVATION = (
    "builder/hollowed/build.py (import_graph) on the original {name} {tag} package: one unit "
    "per source file; U depends on V if U's file imports V's module anywhere in its ast "
    "(relative imports and absolute imports of the package, including function-level and "
    "TYPE_CHECKING imports). depends_on is that direct relation; depends_on_transitive "
    "is its closure. This is the library's own structure, recorded for reference: an "
    "agent may organise its implementation differently."
)


# ---------- files ----------

def clone(url: str, tag: str, dest: Path) -> Path:
    if not dest.exists():
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", tag, url, str(dest)], check=True)
    return dest


def copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"))
    else:
        shutil.copy2(src, dst)


def write(path: Path, text: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if mode is not None:
        path.chmod(mode)


def render(template: str, values: dict) -> str:
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", str(value))
    return template


def source_files(package_dir: Path) -> list[Path]:
    return sorted(package_dir.rglob("*.py"))


def module_name(path: Path, package_dir: Path, package: str) -> str:
    parts = path.relative_to(package_dir).with_suffix("").parts
    parts = parts[:-1] if parts[-1] == "__init__" else parts
    return ".".join((package, *parts))


# ---------- public contract (instruction.md) ----------

def find_definition(package_dir: Path, package: str, module: str, name: str) -> tuple[ast.AST, ast.Module]:
    """Follow `from .x import name` re-exports to the defining statement."""
    rel = Path(*module.split(".")[1:])
    path = package_dir / rel / "__init__.py" if (package_dir / rel).is_dir() else package_dir / rel.with_suffix(".py")
    tree = ast.parse(path.read_text())
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == name:
            return node, tree
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id == name for t in targets):
                return node, tree
        if isinstance(node, ast.ImportFrom) and node.level:
            for alias in node.names:
                if (alias.asname or alias.name) == name:
                    base = module if path.name == "__init__.py" else module.rsplit(".", 1)[0]
                    for _ in range(node.level - 1):
                        base = base.rsplit(".", 1)[0]
                    if node.module is None:
                        raise ValueError(f"{module}.{name} is a module")
                    return find_definition(package_dir, package, f"{base}.{node.module}", alias.name)
    raise KeyError(f"{module}.{name} not found")


def signature_only(node: ast.AST) -> ast.AST:
    """Keep a def's signature and docstring; keep a class's public members the same way."""
    if not isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        return node
    out = copymod.copy(node)
    doc = ast.get_docstring(node, clean=False)
    members = [signature_only(m) for m in node.body if is_public_member(m)] if isinstance(node, ast.ClassDef) else []
    out.body = ([ast.Expr(ast.Constant(doc))] if doc else []) + members or [ast.Expr(ast.Constant(...))]
    if isinstance(node, ast.FunctionDef) and doc:
        out.body.append(ast.Expr(ast.Constant(...)))
    return out


def is_public_member(node: ast.AST) -> bool:
    if isinstance(node, ast.FunctionDef):
        return not node.name.startswith("_") or node.name in ("__init__", "__str__")
    return isinstance(node, (ast.Assign, ast.AnnAssign))


def public_contract(lib: dict, package_dir: Path) -> str:
    blocks = []
    for module, names in lib["public_api"].items():
        blocks.append(f"# {module}")
        for name in names:
            if name == "__version__":
                blocks.append("__version__: str  # the installed distribution's version")
                continue
            node, _ = find_definition(package_dir, lib["package"], module, name)
            blocks.append(ast.unparse(signature_only(node)))
        blocks.append("")
    return "\n\n".join(blocks).strip()


# ---------- truth DAG ----------

def imported_modules(tree: ast.Module, module: str, is_init: bool, package: str) -> set[str]:
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                base = module if is_init else module.rsplit(".", 1)[0]
                for _ in range(node.level - 1):
                    base = base.rsplit(".", 1)[0]
                target = f"{base}.{node.module}" if node.module else base
                if node.module:
                    found.add(target)
                found |= {f"{target}.{a.name}" for a in node.names}  # `from . import x`
            elif node.module and node.module.split(".")[0] == package:
                found.add(node.module)
                found |= {f"{node.module}.{a.name}" for a in node.names}
        elif isinstance(node, ast.Import):
            found |= {a.name for a in node.names if a.name.split(".")[0] == package}
    return found


def import_graph(package_dir: Path, package: str) -> dict[str, dict]:
    files = source_files(package_dir)
    modules = {module_name(p, package_dir, package): p for p in files}
    unit_of = {m: m.removeprefix(package).lstrip(".") or "__init__" for m in modules}
    direct = {}
    for mod, path in modules.items():
        imports = imported_modules(ast.parse(path.read_text()), mod, path.name == "__init__.py", package)
        direct[unit_of[mod]] = sorted({unit_of[m] for m in imports if m in modules and m != mod})
    closure = {u: set(d) for u, d in direct.items()}
    for _ in direct:
        for u in closure:
            closure[u] |= set().union(*(closure[d] for d in closure[u])) - {u}
    return {
        unit_of[m]: {"files": [p.relative_to(package_dir.parent).as_posix()], "depends_on": direct[unit_of[m]],
                     "depends_on_transitive": sorted(closure[unit_of[m]])}
        for m, p in modules.items()
    }


# ---------- task folder ----------

def build_environment(task: Path, lib: dict, upstream: Path, extras: dict[str, Path]) -> None:
    env = task / "environment"
    write(env / "Dockerfile", DOCKERFILE.format(deps=" ".join(lib["test_deps"])))
    workdir = env / "workdir"
    for src, dst in lib["keep"].items():
        copy(upstream / src, workdir / dst)
    for key, extra in lib.get("extra_sources", {}).items():
        for src, dst in extra["files"].items():
            copy(extras[key] / src, workdir / dst)
    write(workdir / "conftest.py", "")  # puts the repo root on sys.path for pytest
    copy(TEMPLATES / lib["smoke_test"], workdir / "tests_visible" / "test_smoke.py")
    assert not (workdir / lib["package"]).exists() and not list(workdir.rglob(".git"))


def build_solution(task: Path, lib: dict, upstream: Path) -> None:
    copy(upstream / lib["package_src"], task / "solution" / "files" / lib["package"])
    write(task / "solution" / "solve.sh", SOLVE_SH, 0o755)


def build_tests(task: Path, lib: dict, upstream: Path) -> list[str]:
    tests_src = upstream / lib["tests_dir"]
    hidden = task / "tests" / "hidden_tests"
    for name in lib["test_support"]:
        copy(tests_src / name, hidden / name)
    test_files = sorted(p.name for p in tests_src.glob("test_*.py"))
    for name in test_files:
        copy(tests_src / name, hidden / name)
    for src, dst in SHARED_VERIFIER.items():
        copy(ROOT / src, task / dst)
    (task / "tests" / "test.sh").chmod(0o755)
    return test_files


def write_truth_dag(task: Path, lib: dict, upstream: Path, test_files: list[str], test_counts: dict | None) -> dict:
    truth = {
        "units": {u: {**v, "tests": []} for u, v in import_graph(upstream / lib["package_src"], lib["package"]).items()},
        "integration_tests": test_files,
        "test_counts": test_counts or {},
        "derivation": DERIVATION.format(**lib) + " Tests: the library's whole suite, listed under "
        "integration_tests (not mapped to files); test_counts are the oracle's per-file counts.",
    }
    write(task / "tests" / "truth_dag.json", json.dumps(truth, indent=2) + "\n")
    return truth


def write_docs(task: Path, lib: dict, upstream: Path) -> None:
    contract = public_contract(lib, upstream / lib["package_src"])
    write(task / "instruction.md", render((TEMPLATES / "instruction.md").read_text(), {**lib, "contract": contract}))
    toml = render((TEMPLATES / "task.toml").read_text(), {
        "TASK_NAME": lib["task_name"], "DATASET": "hollowed", "SHAPE": "hollowed", "TEST_DEPS": " ".join(lib["test_deps"])})
    write(task / "task.toml", toml)


def loc(package_dir: Path) -> int:
    return sum(1 for p in source_files(package_dir) for line in p.read_text().splitlines() if line.strip())


def write_source_md(task: Path, lib: dict, upstream: Path, truth: dict, validation: dict | None) -> None:
    commit = subprocess.run(["git", "-C", str(upstream), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    package_dir = upstream / lib["package_src"]
    rows = [
        ("Library", f"`{lib['name']}` (import `{lib['package']}`)"),
        ("Version", f"{lib['version']} (tag `{lib['tag']}`, commit `{commit}`)"),
        ("License", f"{lib['license']} (`environment/workdir/LICENSE`)"),
        ("First release", lib["first_release"]),
        ("This release", lib["release_date"]),
        ("Source", lib["repo"].removesuffix(".git") + f"/tree/{lib['tag']}"),
        ("PyPI", lib["pypi"]),
        ("Package LOC (non-blank)", f"{loc(package_dir)} in {len(source_files(package_dir))} files"),
    ]
    if validation:
        rows += [("Tests", f"{validation['oracle_passed']} in {len(validation['per_file'])} files, "
                  f"{validation['oracle_seconds']:.1f} s"),
                 ("Fail-to-pass / pass-to-pass", f"{validation['fail_to_pass']} / {validation['pass_to_pass']}")]
    graph = "\n".join(f"- `{u}` -> {', '.join(f'`{d}`' for d in v['depends_on']) or '(none)'}" for u, v in truth["units"].items())
    text = "# Source\n\n| Field | Value |\n|---|---|\n" + "".join(f"| {k} | {v} |\n" for k, v in rows)
    text += f"\nGenerated by `builder/hollowed/build.py`. {lib.get('notes', '')}\n\n## Import graph (truth_dag.json)\n\n{graph}\n"
    write(task / "tests" / "SOURCE.md", text)


def check_shared_inputs() -> None:
    missing = [p for p in SHARED_VERIFIER if not (ROOT / p).exists()]
    if missing:
        raise SystemExit(f"missing shared inputs {missing}: merge the scorer PR first")


def build(task_id: str, cache: Path, verify_task: bool) -> None:
    lib = LIBRARIES[task_id]
    upstream = clone(lib["repo"], lib["tag"], cache / task_id)
    extras = {k: clone(e["repo"], e["tag"], cache / f"{task_id}-{k}") for k, e in lib.get("extra_sources", {}).items()}
    task = DATASET / task_id
    shutil.rmtree(task, ignore_errors=True)
    build_environment(task, lib, upstream, extras)
    build_solution(task, lib, upstream)
    test_files = build_tests(task, lib, upstream)
    write_docs(task, lib, upstream)
    truth = write_truth_dag(task, lib, upstream, test_files, None)
    validation = verify(task) if verify_task else None
    if validation:
        truth = write_truth_dag(task, lib, upstream, test_files, {f: r["oracle"] for f, r in validation["per_file"].items()})
        write(task / "tests" / "validation.json", json.dumps(validation, indent=2) + "\n")
    write_source_md(task, lib, upstream, truth, validation)
    print(f"built {task}: " + json.dumps({u: v["depends_on"] for u, v in truth["units"].items()}))


# ---------- validation ----------

def run_verifier(task: Path, repo: Path, out: Path) -> tuple[dict[str, dict[str, bool]], float]:
    """Run tests/test.sh on repo; return per-file {test id: passed} from the JUnit XML."""
    env = {**os.environ, "REPO_DIR": str(repo), "VERIFIER_DIR": str(out), "QD_ARTIFACTS_DIR": str(out / "no_artifacts")}
    start = time.monotonic()
    subprocess.run(["bash", str(task / "tests" / "test.sh")], env=env, capture_output=True)
    seconds = time.monotonic() - start
    results = {}
    for xml in sorted((out / "junit").glob("*.xml")):
        cases = ET.parse(xml).getroot().iter("testcase")
        results[xml.stem + ".py"] = {
            f"{c.get('classname')}::{c.get('name')}": not any(ch.tag in ("failure", "error", "skipped") for ch in c)
            for c in cases
        }
    return results, seconds


def fresh_repo(task: Path, tmp: Path, name: str, oracle: bool) -> Path:
    repo = tmp / name
    shutil.copytree(task / "environment" / "workdir", repo)
    if oracle:
        subprocess.run(["bash", str(task / "solution" / "solve.sh")], env={**os.environ, "REPO_DIR": str(repo)}, check=True)
    return repo


def visible_tests_pass(repo: Path) -> bool:
    cmd = ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests_visible"]
    return subprocess.run(cmd, cwd=repo, capture_output=True).returncode == 0


def verify(task: Path) -> dict:
    tmp = Path(tempfile.mkdtemp())
    start_repo, oracle_repo = fresh_repo(task, tmp, "start", False), fresh_repo(task, tmp, "oracle", True)
    start, _ = run_verifier(task, start_repo, tmp / "v_start")
    oracle, seconds = run_verifier(task, oracle_repo, tmp / "v_oracle")
    per_file, problems = {}, []
    for name, cases in oracle.items():
        before = start.get(name, {})
        f2p = sum(ok and not before.get(t, False) for t, ok in cases.items())
        p2p = sum(ok and before.get(t, False) for t, ok in cases.items())
        broken = [t for t, ok in cases.items() if not ok]
        per_file[name] = {"oracle": len(cases), "oracle_passed": len(cases) - len(broken), "fail_to_pass": f2p, "pass_to_pass": p2p}
        problems += [f"fails on oracle: {t}" for t in broken]
    smoke = {"start": visible_tests_pass(start_repo), "oracle": visible_tests_pass(oracle_repo)}
    if not smoke["oracle"]:
        problems.append("visible smoke test fails on oracle")
    shutil.rmtree(tmp)
    result = {
        "per_file": per_file,
        "oracle_passed": sum(f["oracle_passed"] for f in per_file.values()),
        "fail_to_pass": sum(f["fail_to_pass"] for f in per_file.values()),
        "pass_to_pass": sum(f["pass_to_pass"] for f in per_file.values()),
        "oracle_seconds": seconds,
        "visible_smoke_passes": smoke,
    }
    print(json.dumps({k: v for k, v in result.items() if k != "per_file"}))
    for name, f in per_file.items():
        print(f"  {name}: {f}")
    if problems:
        raise SystemExit(f"VERIFY FAILED for {task.name}: " + "; ".join(problems[:10]))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tasks", nargs="*", default=list(LIBRARIES), help="task ids (default: all)")
    parser.add_argument("--cache", type=Path, default=HERE / ".cache", help="where upstream clones are kept")
    parser.add_argument("--verify", action="store_true", help="validate fail-to-pass / pass-to-pass")
    args = parser.parse_args()
    check_shared_inputs()
    for task_id in args.tasks:
        build(task_id, args.cache, args.verify)


if __name__ == "__main__":
    main()
