"""Build a hollowed real-library task (spec 8.2) from a PyPI release, in one command.

Usage:
    python3 builder/hollowed/build.py <pypi-name>==<version> [--tests-from <git url | sdist url>]
    python3 builder/hollowed/build.py            # rebuild every task listed in tasks.txt

Everything is derived from the release; an optional overrides/<pypi-name>.json may set
task_name, repo, ref, extra_files (other repos' docs to ship) and exclude_tests.
1. Source: PyPI metadata and sdist; the git repo (--tests-from or the PyPI project URLs) at the
   release tag for the tests and docs. The package code is taken from the sdist when it differs.
2. Public API = the names the library's own tests import from it, plus the package's own
   exports (`__all__` / re-exports in __init__). instruction.md gives their signatures and
   docstrings (templates/instruction.md); the package code is deleted outright (no stubs).
3. environment/: Dockerfile + workdir/ (the project minus the package, its tests, build files and
   .git). solution/ restores the original package. tests/: the library's own test files, their
   support files, truth_dag.json (ast import graph of the original package, for reference)
   and the shared verifier from scorer/ and config/.
4. Validation (SWE-bench style), in a Python 3.12 venv with the test dependencies: the oracle
   runs offline; fail-to-pass tests fail on the starting repo, pass-to-pass pass on both.
   Test files that collect nothing, return verdicts or fail on the original code are dropped.
5. Rejected, with the reason, if: not permissive; native extensions; heavy dependencies;
   tests need network or take over 60 s; too little code to hollow; too few fail-to-pass tests.
"""

from __future__ import annotations

import argparse
import ast
import copy as copymod
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import types
import urllib.error
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TEMPLATES = HERE / "templates"
OVERRIDES = HERE / "overrides"
TASKS_FILE = HERE / "tasks.txt"
DATASET = ROOT / "datasets" / "hollowed"
BUILD_CACHE = HERE / ".cache"

LIMITS = {"max_test_seconds": 60, "min_package_loc": 500, "min_source_files": 4, "min_fail_to_pass": 10}
IMAGE_PYTHON = "3.12"
PYTEST = "pytest==9.2.0"
PERMISSIVE = ("MIT", "BSD", "Apache", "ISC", "PSF", "Unlicense", "0BSD")
HEAVY_DEPS = {"numpy", "scipy", "pandas", "torch", "tensorflow", "jax", "polars", "pyarrow",
              "scikit-learn", "opencv-python", "matplotlib", "transformers"}
IMPORT_TO_DIST = {"yaml": "PyYAML", "attr": "attrs", "dateutil": "python-dateutil", "PIL": "Pillow",
                  "bs4": "beautifulsoup4", "sklearn": "scikit-learn", "pytest_asyncio": "pytest-asyncio",
                  "typing_extensions": "typing-extensions", "dotenv": "python-dotenv"}
FIXTURE_PLUGINS = {"mocker": "pytest-mock", "benchmark": "pytest-benchmark", "asyncio": "pytest-asyncio"}
NATIVE_SUFFIXES = {".c", ".cc", ".cpp", ".h", ".pyx", ".pxd", ".rs", ".so", ".pyd", ".f90"}
NATIVE_BACKENDS = ("maturin", "scikit_build", "mesonpy", "setuptools_rust", "cmake")
SKIP_DIRS = {".git", ".github", "__pycache__", ".tox", ".nox", ".venv", "venv", "build", "dist",
             "node_modules", "site", ".mypy_cache", ".pytest_cache", ".ruff_cache"}
AGENT_FILES = {"AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules", ".cursor", ".claude", ".devcontainer",
               ".windsurfrules", ".clinerules"}  # coding-agent instructions about the deleted code
BUILD_FILES = {"pyproject.toml", "setup.py", "setup.cfg", "uv.lock", "poetry.lock", "pdm.lock",
               "MANIFEST.in", "tox.ini", "noxfile.py", ".pre-commit-config.yaml", "Makefile", "justfile"}
SHARED_VERIFIER = {  # repo file -> task file
    "scorer/test.sh": "tests/test.sh",
    "scorer/scorer.py": "tests/scorer.py",
    "scorer/pytest.ini": "tests/pytest.ini",
    "config/qd_config.json": "tests/qd_config.json",
}
DOCKERFILE = "FROM python:3.12-slim\n{apt}RUN python3 -m pip install -q {deps}\nWORKDIR /app\nCOPY workdir/ /app/\n"
APT_INSTALL = "RUN apt-get update && apt-get install -y --no-install-recommends {pkgs} && rm -rf /var/lib/apt/lists/*\n"
MODULE_ATTRS = set(vars(types.ModuleType("m"))) | {"__file__", "__path__", "__cached__", "__builtins__", "__dict__"}
SYSTEM_PACKAGES = {"tkinter": "tk"}  # stdlib modules whose C libraries python:3.12-slim lacks
SOLVE_SH = """\
#!/usr/bin/env bash
set -euo pipefail
REPO_DIR="${REPO_DIR:-/app}"
cp -r "$(cd "$(dirname "$0")" && pwd)/files/." "$REPO_DIR/"
"""
DERIVATION = (
    "builder/hollowed/build.py (import_graph) on the original {name} {version} package: one unit "
    "per source file; U depends on V if U's file imports V's module anywhere in its ast "
    "(relative imports and absolute imports of the package, including function-level and "
    "TYPE_CHECKING imports). depends_on is that direct relation; depends_on_transitive "
    "is its closure. This is the library's own structure, recorded for reference: an "
    "agent may organise its implementation differently. Tests: the library's whole suite, listed "
    "under integration_tests (not mapped to files); test_counts are the oracle's per-file counts."
)


class Rejected(Exception):
    """The library fails a selection check; the message is the reason."""


# ---------- fetching the release ----------

def http_json(url: str) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        raise


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def clone(url: str, ref: str, dest: Path) -> Path:
    """Shallow checkout of a tag, branch or commit."""
    if not dest.exists():
        tmp = dest.with_name(dest.name + ".partial")
        shutil.rmtree(tmp, ignore_errors=True)
        git("init", "-q", str(tmp))
        git("fetch", "-q", "--depth", "1", url, ref, cwd=tmp)
        git("checkout", "-q", "FETCH_HEAD", cwd=tmp)
        tmp.rename(dest)
    return dest


def source_key(*parts: str) -> str:
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:12]


def extract_archive(url: str, dest: Path) -> Path:
    """Download and unpack an sdist; return its top directory."""
    if not dest.exists():
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
        partial = dest.with_name(dest.name + ".partial")
        if zipfile.is_zipfile(io.BytesIO(data)):
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                for info in archive.infolist():
                    path = Path(archive.extract(info, partial))  # sanitized path inside `partial`
                    if (info.external_attr >> 16) & 0o111 and not info.is_dir():  # keep the executable bit
                        path.chmod((info.external_attr >> 16) & 0o777)
        else:
            with tarfile.open(fileobj=io.BytesIO(data)) as tar:
                tar.extractall(partial, filter="data")
        dest.with_name(dest.name + ".partial").rename(dest)
    entries = list(dest.iterdir())
    return entries[0] if len(entries) == 1 and entries[0].is_dir() else dest


def release_ref(repo: str, name: str, version: str) -> str:
    """The release tag if the repo has one, else the default branch."""
    tags = {line.rsplit("refs/tags/", 1)[-1].removesuffix("^{}") for line in git("ls-remote", "--tags", repo).splitlines()}
    for tag in (f"v{version}", version, f"{name}-{version}", f"{normalize(name)}-{version}", f"release-{version}"):
        if tag in tags:
            return tag
    return "HEAD"


def repo_from_metadata(meta: dict | None) -> str | None:
    urls = list(((meta or {}).get("info", {}).get("project_urls") or {}).values())
    urls += [(meta or {}).get("info", {}).get("home_page") or ""]
    for url in urls:
        found = re.match(r"https?://(github\.com|gitlab\.com|codeberg\.org)/[^/]+/[^/#?]+", url or "")
        if found:
            return found.group(0).removesuffix(".git") + ".git"
    return None


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


# ---------- locating package and tests ----------

def find_package(root: Path, name: str) -> Path:
    candidates = [p.parent for p in root.rglob("__init__.py")
                  if not (p.parent.parent / "__init__.py").exists()
                  and not SKIP_DIRS & set(p.relative_to(root).parts)
                  and not {"tests", "test", "docs", "examples", "scripts", "benchmarks"} & set(p.relative_to(root).parts)]
    wanted = normalize(name).replace("-", "_")
    named = [p for p in candidates if p.name.lower() == wanted]
    if named or len(candidates) == 1:
        return sorted(named or candidates, key=lambda p: len(p.parts))[0]
    raise Rejected(f"cannot identify the import package among {sorted(p.name for p in candidates)}")


def project_root(package_dir: Path) -> Path:
    return package_dir.parent.parent if package_dir.parent.name == "src" else package_dir.parent


def find_tests(project: Path, upstream: Path) -> Path:
    for base in (project, upstream):
        for name in ("tests", "test"):
            if list((base / name).glob("test_*.py")):
                return base / name
    raise Rejected("no pytest suite (tests/test_*.py) in the source")


def same_tree(a: Path, b: Path) -> bool:
    files = lambda d: {p.relative_to(d): p.read_bytes() for p in d.rglob("*")
                       if p.is_file() and "__pycache__" not in p.parts}
    return files(a) == files(b)


# ---------- checks ----------

LICENSE_MARKERS = (("Permission is hereby granted", "MIT"), ("Apache License", "Apache-2.0"),
                   ("Redistribution and use in source and binary forms", "BSD"),
                   ("Permission to use, copy, modify, and/or distribute this software", "ISC"))


def license_of(meta: dict | None, upstream: Path) -> str:
    info = (meta or {}).get("info", {})
    for text in [info.get("license_expression"), info.get("license") if len(info.get("license") or "") <= 100 else None] + [
            c.split("::")[-1].strip() for c in info.get("classifiers", []) if c.startswith("License ::")]:
        if text and permissive(text):
            return text.strip()
    texts = [info.get("license") or ""] + [p.read_text(errors="ignore") for p in license_files(upstream)]
    for head in (t[:2000] for t in texts):
        if re.search(r"\bGPL|General Public License|Mozilla Public|Affero", head, re.I):
            continue  # a copyleft text that merely mentions a permissive component
        for marker, name in LICENSE_MARKERS:
            if marker in head:
                return name
    raise Rejected("no MIT/BSD/Apache/ISC licence found in the metadata or licence file")


def permissive(text: str) -> bool:
    """A licence expression (SPDX AND/OR, parentheses) can be satisfied by permissive licences only."""
    tokens = re.findall(r"\(|\)|[^\s()]+", text)

    def expr(i: int, ops: tuple[str, ...]) -> tuple[bool, int]:
        combine = any if ops[0] == "OR" else all
        value, i = term(i, ops)
        values = [value]
        while i < len(tokens) and tokens[i].upper() == ops[0]:
            value, i = term(i + 1, ops)
            values.append(value)
        return combine(values), i

    def term(i: int, ops: tuple[str, ...]) -> tuple[bool, int]:
        if len(ops) > 1:
            return expr(i, ops[1:])
        if i < len(tokens) and tokens[i] == "(":
            value, i = expr(i + 1, ("OR", "AND"))
            return value, i + 1
        words = []
        while i < len(tokens) and tokens[i] not in "()" and tokens[i].upper() not in ("AND", "OR"):
            words.append(tokens[i])
            i += 1
        name = " ".join(words)
        return "GPL" not in name.upper() and any(k.lower() in name.lower() for k in PERMISSIVE), i

    if not tokens:
        return False
    value, end = expr(0, ("OR", "AND"))
    return value and end == len(tokens)  # unparsed text (e.g. "BSD (3-clause) AND MPL-2.0") is not trusted


def license_files(root: Path) -> list[Path]:
    return sorted(p for p in root.iterdir() if p.is_file() and re.match(r"(LICEN[CS]E|COPYING)", p.name, re.I))


def check_pure_python(meta: dict | None, upstream: Path, package_dir: Path) -> None:
    wheels = [u["filename"] for u in (meta or {}).get("urls", []) if u["filename"].endswith(".whl")]
    native = [w for w in wheels if not w.endswith("-none-any.whl")]
    if native:
        raise Rejected(f"non-Python extension: platform wheels {native[:3]}")
    sources = [p for p in package_dir.rglob("*") if p.suffix in NATIVE_SUFFIXES]
    if sources:
        raise Rejected(f"non-Python extension sources in the package: {[p.name for p in sources[:3]]}")
    pyproject = project_root(package_dir) / "pyproject.toml"
    if pyproject.exists() and any(b in pyproject.read_text() for b in NATIVE_BACKENDS):
        raise Rejected("non-Python extension: native build backend in pyproject.toml")


def pyproject_field(project: Path, key: str) -> str | None:
    path = project / "pyproject.toml"
    found = re.search(rf'^{key}\s*=\s*"([^"]+)"', path.read_text(), re.M) if path.exists() else None
    return found.group(1) if found else None


def check_python_version(meta: dict | None, project: Path) -> None:
    spec = (meta or {}).get("info", {}).get("requires_python") or ""
    if not spec and (project / "pyproject.toml").exists():
        spec = pyproject_field(project, "requires-python") or ""
    minor = int(IMAGE_PYTHON.split(".")[1])
    lower = re.search(r">=\s*3\.(\d+)", spec)
    below = re.search(r"<\s*3\.(\d+)", spec)
    at_most = re.search(r"<=\s*3\.(\d+)", spec)
    if ((lower and int(lower.group(1)) > minor) or (below and int(below.group(1)) <= minor)
            or (at_most and int(at_most.group(1)) < minor)):
        raise Rejected(f"requires Python {spec}; the task image is Python {IMAGE_PYTHON}")


def check_size(package_dir: Path) -> None:
    files, lines = len(source_files(package_dir)), loc(package_dir)
    if lines < LIMITS["min_package_loc"] or files < LIMITS["min_source_files"]:
        raise Rejected(f"too little to hollow: {lines} LOC in {files} files (need >= {LIMITS['min_package_loc']} "
                       f"LOC in >= {LIMITS['min_source_files']} files)")


# ---------- dependencies ----------

def top_imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            found.add(node.module.split(".")[0])
    return found


def stdlib_modules() -> set[str]:
    """Standard-library module names of the image's Python (not the builder's)."""
    out = subprocess.run([image_python(), "-c", "import sys; print(' '.join(sys.stdlib_module_names))"],
                         capture_output=True, text=True, check=True).stdout
    return set(out.split())


def classify_test_imports(lib: dict, upstream: Path, tests_src: Path) -> tuple[dict[str, str], set[str]]:
    """Split the tests' imports into helper modules to ship and third-party modules to install."""
    helpers, third_party = {}, set()
    local = {p.stem for p in tests_src.iterdir()} | {lib["package"], "__future__", "conftest"}
    for path in tests_src.rglob("*.py"):
        skipped_imports = set(re.findall(r"importorskip\(\s*[\"']([\w.]+)", path.read_text()))
        for name in (top_imports(path) | {m.split(".")[0] for m in skipped_imports}) - local - stdlib_modules():
            found = [p for p in upstream.rglob(f"{name}.py") if not SKIP_DIRS & set(p.parts) and tests_src not in p.parents]
            if found:
                helpers[found[0].relative_to(upstream).as_posix()] = f"{name}.py"
            else:
                third_party.add(name)
    return helpers, third_party


def dependencies(lib: dict, package_dir: Path, tests_src: Path, test_modules: set[str]) -> list[str]:
    modules = set(test_modules)
    for path in source_files(package_dir):
        modules |= top_imports(path) - {lib["package"], "__future__"} - stdlib_modules()
    dists = {IMPORT_TO_DIST.get(m, m) for m in modules if m not in ("pytest", "_pytest")}
    text = "\n".join(p.read_text() for p in tests_src.rglob("*.py"))
    dists |= {plugin for word, plugin in FIXTURE_PLUGINS.items() if re.search(rf"\b{word}\b", text)}
    heavy = sorted(d for d in dists if normalize(d) in HEAVY_DEPS)
    if heavy:
        raise Rejected(f"heavy dependencies: {heavy}")
    return sorted(dists, key=str.lower)


def image_python() -> str:
    found = shutil.which(f"python{IMAGE_PYTHON}")
    if not found:  # uv-managed interpreters
        found = next(iter(sorted(Path.home().glob(f".local/share/uv/python/cpython-{IMAGE_PYTHON}.*/bin/python{IMAGE_PYTHON}"))), None)
    if not found:
        raise SystemExit(f"need python{IMAGE_PYTHON} (the task image's Python) to validate")
    return found


def make_venv(dest: Path, dists: list[str]) -> tuple[Path, list[str]]:
    """Venv with pytest and the dependencies; returns its bin dir and the pinned requirements."""
    if not dest.exists():
        subprocess.run([image_python(), "-m", "venv", str(dest)], check=True)
    pip = [str(dest / "bin" / "python"), "-m", "pip", "install", "-q", "--disable-pip-version-check"]
    subprocess.run([*pip, PYTEST], check=True)
    installed = []
    for dist in dists:
        if subprocess.run([*pip, dist], capture_output=True).returncode != 0:
            print(f"  note: could not install {dist!r} (import name without a matching distribution)")
            continue
        installed.append(dist)
    pinned = [PYTEST]
    for dist in installed:  # read after all installs: a later one may change an earlier pin
        version = subprocess.run([str(dest / "bin" / "python"), "-c",
                                  f"import importlib.metadata as m; print(m.version({dist!r}))"],
                                 capture_output=True, text=True).stdout.strip()
        pinned.append(f"{dist}=={version}")
    return dest / "bin", pinned


# ---------- resolving a release into a build description ----------

def resolve(spec: str, tests_from: str | None, cache: Path) -> tuple[dict, Path]:
    name, sep, version = spec.partition("==")
    if not sep or not version:
        raise SystemExit(f"expected <pypi-name>==<version>, got {spec!r}")
    override = json.loads((OVERRIDES / f"{normalize(name)}.json").read_text()) if (OVERRIDES / f"{normalize(name)}.json").exists() else {}
    meta, project_meta = http_json(f"https://pypi.org/pypi/{name}/{version}/json"), http_json(f"https://pypi.org/pypi/{name}/json")
    work = cache / f"{normalize(name)}-{version}"
    sdist_url = next((u["url"] for u in (meta or {}).get("urls", []) if u["packagetype"] == "sdist"), None)
    sdist = extract_archive(sdist_url, work / f"sdist-{source_key(sdist_url)}") if sdist_url else None
    repo = tests_from or override.get("repo") or repo_from_metadata(meta)
    notes = []
    if repo and re.search(r"\.(tar\.gz|tgz|zip)$", repo):
        upstream, ref = extract_archive(repo, work / f"tests-archive-{source_key(repo)}"), "sdist"
    elif repo:
        ref = override.get("ref") or release_ref(repo, name, version)
        upstream = clone(repo, ref, work / f"git-{source_key(repo, ref)}")
        if ref == "HEAD":
            notes.append("The repository has no release tag; the default branch was used.")
    elif sdist:
        upstream, ref = sdist, "sdist"
    else:
        raise Rejected(f"{spec}: not on PyPI and no --tests-from source")
    package_dir = find_package(upstream, name)
    if sdist and upstream != sdist and not same_tree(package_dir, find_package(sdist, name)):
        shutil.rmtree(package_dir)
        shutil.copytree(find_package(sdist, name), package_dir)
        notes.append(f"The package code is taken from the {version} sdist (it differs from the repository at `{ref}`).")
    project = project_root(package_dir)
    check_pure_python(meta, upstream, package_dir)
    check_python_version(meta, project)
    check_size(package_dir)
    tests_src = find_tests(project, upstream)
    lib = {
        "name": name, "version": version, "repo": repo or sdist_url, "ref": ref,
        "commit": git("rev-parse", "HEAD", cwd=upstream) if (upstream / ".git").exists() else "(sdist)",
        "package": package_dir.name, "task_name": override.get("task_name", f"hollowed-{normalize(name)}"),
        "license": license_of(meta, upstream),
        "pypi": f"https://pypi.org/project/{name}/{version}/" if meta else "(not on PyPI)",
        "summary": ((meta or {}).get("info", {}).get("summary") or pyproject_field(project, "description")
                    or "a Python library").strip().rstrip("."),
        "exclude_tests": dict(override.get("exclude_tests", {})), "notes": notes,
        **release_dates(meta, project_meta, repo, upstream),
    }
    helpers, test_modules = classify_test_imports(lib, upstream, tests_src)
    lib["test_helpers"] = helpers
    lib["paths"] = {"upstream": upstream, "package": package_dir, "project": project, "tests": tests_src}
    lib["dists"] = dependencies(lib, package_dir, tests_src, test_modules)
    lib["extra_files"] = override.get("extra_files")
    return lib, work


def release_dates(meta: dict | None, project_meta: dict | None, repo: str | None, upstream: Path) -> dict:
    if meta:
        uploads = [f["upload_time"][:10] for files in project_meta["releases"].values() for f in files]
        first_version = min(project_meta["releases"], key=lambda v: min((f["upload_time"] for f in project_meta["releases"][v]), default="9"))
        return {"first_release": f"{min(uploads)} ({first_version} on PyPI)",
                "release_date": min(f["upload_time"][:10] for f in meta["urls"])}
    created = None
    github = re.match(r"https://github\.com/([^/]+/[^/]+?)(\.git)?$", repo or "")
    if github:
        api = subprocess.run(["gh", "api", f"repos/{github.group(1)}", "--jq", ".created_at"],
                             capture_output=True, text=True) if shutil.which("gh") else None
        created = api.stdout.strip()[:10] if api and api.returncode == 0 else None
    commit_date = git("log", "-1", "--format=%cs", cwd=upstream) if (upstream / ".git").exists() else "unknown"
    return {"first_release": f"{created or commit_date} (repository created; not on PyPI)", "release_date": commit_date}


# ---------- files ----------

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
    return sorted(p for p in package_dir.rglob("*.py") if "__pycache__" not in p.parts)


def loc(package_dir: Path) -> int:
    return sum(1 for p in source_files(package_dir) for line in p.read_text().splitlines() if line.strip())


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


def public_api(lib: dict, package_dir: Path, test_paths: list[Path]) -> dict[str, list[str]]:
    """Names the tests import from the package, plus the package's own exports."""
    package, api = lib["package"], {}

    def add(module: str, name: str) -> None:
        if not (package_dir / Path(*module.split(".")[1:], name)).is_dir() and not (
            package_dir / Path(*module.split(".")[1:], name + ".py")
        ).exists():  # skip submodules accessed as attributes
            api.setdefault(module, []).count(name) or api[module].append(name)

    init = ast.parse((package_dir / "__init__.py").read_text())
    for node in init.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            for name in ast.literal_eval(node.value):
                add(package, name)
        elif isinstance(node, ast.ImportFrom) and node.level == 1 and node.module:
            for alias in node.names:
                if not (alias.asname or alias.name).startswith("_"):
                    add(package, alias.asname or alias.name)
    for path in test_paths:
        tree = ast.parse(path.read_text())
        aliases = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == package:
                for alias in node.names:
                    sub = package_dir / Path(*node.module.split(".")[1:], alias.name)
                    if sub.is_dir() or sub.with_suffix(".py").exists():
                        aliases[alias.asname or alias.name] = f"{node.module}.{alias.name}"
                    add(node.module, alias.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] == package:
                        aliases[alias.asname or alias.name.split(".")[0]] = alias.asname and alias.name or package
        for node in ast.walk(tree):
            if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in aliases
                    and node.attr not in MODULE_ATTRS):
                add(aliases[node.value.id], node.attr)
    return {module: api[module] for module in sorted(api, key=lambda m: (m.count("."), m))}


def public_contract(lib: dict, package_dir: Path, api: dict[str, list[str]]) -> str:
    blocks = []
    for module, names in api.items():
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

def system_packages(*dirs: Path) -> list[str]:
    """Debian packages for the stdlib modules the package or its tests import."""
    found = set()
    for path in (p for d in dirs for p in d.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(errors="ignore"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module] if isinstance(node, ast.ImportFrom) and node.module and not node.level else [])
            found |= {SYSTEM_PACKAGES[n.split(".")[0]] for n in names if n.split(".")[0] in SYSTEM_PACKAGES}
    return sorted(found)


def build_environment(task: Path, lib: dict, deps: list[str], cache: Path) -> None:
    """workdir/ = the project without its package, tests, build files and .git."""
    paths = lib["paths"]
    workdir = task / "environment" / "workdir"
    pkgs = system_packages(paths["package"], paths["tests"])
    apt = APT_INSTALL.format(pkgs=" ".join(pkgs)) if pkgs else ""
    write(task / "environment" / "Dockerfile", DOCKERFILE.format(apt=apt, deps=" ".join(deps)))
    dropped = {paths["package"], paths["tests"]}
    package_copies = {hashlib.sha256(p.read_bytes()).digest() for p in paths["package"].rglob("*.py") if p.stat().st_size}
    for src in sorted(paths["project"].rglob("*")):
        rel = src.relative_to(paths["project"])
        if (src.is_dir() or (SKIP_DIRS | AGENT_FILES) & set(rel.parts) or src.name in BUILD_FILES or src.suffix == ".pyc"
                or any(d == src or d in src.parents for d in dropped) or rel.parts[0].endswith(".egg-info")
                or hashlib.sha256(src.read_bytes()).digest() in package_copies):  # e.g. a vendored copy in docs/
            continue
        copy(src, workdir / rel)
    if paths["project"] != paths["upstream"]:  # monorepo: ship the top-level docs too
        for src in paths["upstream"].iterdir():
            if src.is_file() and (src.suffix.lower() in (".md", ".rst", ".txt") or src in license_files(paths["upstream"])):
                copy(src, workdir / (src.name if not (workdir / src.name).exists() else f"docs/{src.name}"))
    if not license_files(workdir):
        for src in license_files(paths["upstream"]):
            copy(src, workdir / src.name)
    extra = lib.get("extra_files")
    if extra:
        other = clone(extra["repo"], extra["ref"], cache / ("extra-" + normalize(Path(extra["repo"]).stem)))
        for src, dst in extra["files"].items():
            copy(other / src, workdir / dst)
    for empty in sorted((p for p in workdir.rglob("*") if p.is_dir()), reverse=True):
        if not any(empty.iterdir()):
            empty.rmdir()
    write(workdir / "conftest.py", "")  # puts the repo root on sys.path for pytest
    assert not (workdir / lib["package"]).exists() and not list(workdir.rglob(".git"))


def write_smoke_test(task: Path, api: dict[str, list[str]]) -> None:
    """Visible smoke test: every public name is importable."""
    lines = ['"""Smoke test: the public API is importable. Not the grading tests."""', "", ""]
    for i, (module, names) in enumerate(api.items()):
        lines += [f"def test_import_{i}():", f"    from {module} import {', '.join(names)}  # noqa: F401", "", ""]
    write(task / "environment" / "workdir" / "tests_visible" / "test_smoke.py", "\n".join(lines).rstrip() + "\n")


def build_solution(task: Path, lib: dict) -> None:
    copy(lib["paths"]["package"], task / "solution" / "files" / lib["package"])
    write(task / "solution" / "solve.sh", SOLVE_SH, 0o755)


def build_tests(task: Path, lib: dict) -> list[str]:
    tests_src, upstream = lib["paths"]["tests"], lib["paths"]["upstream"]
    hidden = task / "tests" / "hidden_tests"
    excluded = lib["exclude_tests"]
    for path in tests_src.glob("test_*.py"):
        if returns_verdict(path):
            excluded[path.name] = "its tests return a result instead of asserting, so pytest passes them regardless"
    nested = sorted(p.relative_to(tests_src).as_posix() for p in tests_src.rglob("test_*.py") if p.parent != tests_src)
    if nested:
        lib["notes"].append(f"{len(nested)} test files in subdirectories are not run (the verifier runs tests/test_*.py).")
    for src in tests_src.iterdir():
        if not src.name.startswith("test_") and src.name != "__pycache__":
            copy(src, hidden / src.name)
    for src, dst in lib["test_helpers"].items():
        copy(upstream / src, hidden / dst)
    test_files = sorted(p.name for p in tests_src.glob("test_*.py") if p.name not in excluded)
    for name in test_files:
        copy(tests_src / name, hidden / name)
    for src, dst in SHARED_VERIFIER.items():
        copy(ROOT / src, task / dst)
    (task / "tests" / "test.sh").chmod(0o755)
    return test_files


def returns_verdict(path: Path) -> bool:
    """True if a test function returns a value: pytest ignores it, so the check never fails."""
    def own_returns(fn: ast.AST):
        stack = list(ast.iter_child_nodes(fn))
        while stack:
            node = stack.pop()
            if isinstance(node, ast.Return) and node.value is not None and not (
                    isinstance(node.value, ast.Constant) and node.value.value is None):
                yield node
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                stack.extend(ast.iter_child_nodes(node))
    tests = [n for n in ast.walk(ast.parse(path.read_text()))
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test")]
    return any(any(own_returns(t)) for t in tests)


def write_truth_dag(task: Path, lib: dict, test_files: list[str], test_counts: dict | None) -> dict:
    graph = import_graph(lib["paths"]["package"], lib["package"])
    truth = {
        "units": {u: {**v, "tests": []} for u, v in graph.items()},
        "integration_tests": test_files,
        "test_counts": test_counts or {},
        "derivation": DERIVATION.format(**lib),
    }
    write(task / "tests" / "truth_dag.json", json.dumps(truth, indent=2) + "\n")
    return truth


def write_docs(task: Path, lib: dict, api: dict[str, list[str]], deps: list[str]) -> None:
    contract = public_contract(lib, lib["paths"]["package"], api)
    installed = ", ".join(f"`{d.split('==')[0]}`" for d in deps)
    values = {**lib, "contract": contract, "runtime_note": f"Installed in the image: {installed}."}
    write(task / "instruction.md", render((TEMPLATES / "instruction.md").read_text(), values))
    toml = render((TEMPLATES / "task.toml").read_text(), {
        "TASK_NAME": lib["task_name"], "DATASET": "hollowed", "SHAPE": "hollowed", "TEST_DEPS": " ".join(deps)})
    write(task / "task.toml", toml)


def source_record(lib: dict, validation: dict) -> dict:
    package_dir = lib["paths"]["package"]
    return {k: lib[k] for k in ("name", "version", "repo", "ref", "commit", "license", "first_release",
                                "release_date", "pypi", "package", "task_name")} | {
        "package_loc": loc(package_dir), "package_files": len(source_files(package_dir)),
        "tests": validation["oracle_passed"], "test_files": len(validation["per_file"]),
        "test_seconds": round(validation["oracle_seconds"], 1),
        "fail_to_pass": validation["fail_to_pass"], "pass_to_pass": validation["pass_to_pass"],
        "excluded_tests": lib["exclude_tests"], "notes": lib["notes"]}


def write_source_md(task: Path, source: dict, truth: dict) -> None:
    rows = [
        ("Library", f"`{source['name']}` (import `{source['package']}`)"),
        ("Version", f"{source['version']} (`{source['ref']}`, commit `{source['commit']}`)"),
        ("License", f"{source['license']} (licence file in `environment/workdir/`)"),
        ("First release", source["first_release"]),
        ("This release", source["release_date"]),
        ("Source", source["repo"]),
        ("PyPI", source["pypi"]),
        ("Package LOC (non-blank)", f"{source['package_loc']} in {source['package_files']} files"),
        ("Tests", f"{source['tests']} in {source['test_files']} files, {source['test_seconds']} s"),
        ("Fail-to-pass / pass-to-pass", f"{source['fail_to_pass']} / {source['pass_to_pass']}"),
    ]
    graph = "\n".join(f"- `{u}` -> {', '.join(f'`{d}`' for d in v['depends_on']) or '(none)'}" for u, v in truth["units"].items())
    text = "# Source\n\n| Field | Value |\n|---|---|\n" + "".join(f"| {k} | {v} |\n" for k, v in rows)
    excluded = "".join(f"\n- `{f}` is not shipped: {why}." for f, why in source["excluded_tests"].items())
    notes = "".join(f"\n- {n}" for n in source["notes"])
    text += f"\nGenerated by `builder/hollowed/build.py`.\n{notes}{excluded}\n\n## Import graph (truth_dag.json)\n\n{graph}\n"
    write(task / "tests" / "SOURCE.md", text)


CRITERIA = """\
Selection criteria (checked by the builder, which rejects a library with the reason): pure Python
(no platform wheels or extension sources); MIT/Apache/BSD; at least {min_package_loc} LOC in
{min_source_files}+ source files to delete; its own pytest suite, run offline in under
{max_test_seconds} s, with at least {min_fail_to_pass} fail-to-pass tests; no heavy dependencies.
Preferred, not enforced: first released 2025-2026 (to limit training contamination) and 1-5k LOC.
""".format(**LIMITS)


def write_dataset_readme() -> None:
    """datasets/hollowed/README.md: criteria plus one evidence row per built task."""
    rows = []
    for path in sorted(DATASET.glob("*/tests/validation.json")):
        s = json.loads(path.read_text()).get("source")
        if not s:
            continue
        truth = json.loads((path.parent / "truth_dag.json").read_text())
        graph = "; ".join(f"{u} -> {', '.join(d['depends_on'])}" for u, d in truth["units"].items() if d["depends_on"])
        rows.append(f"| `{path.parent.parent.name}` | {s['name']} {s['version']} | {s['license']} | {s['first_release']} | "
                    f"{s['package_loc']} / {s['package_files']} | {s['tests']} in {s['test_files']} files, "
                    f"{s['test_seconds']:.0f} s | {s['fail_to_pass']} / {s['pass_to_pass']} | {graph} |")
    commands = "\n".join(f"python3 builder/hollowed/build.py {line}" for line in task_lines())
    text = ("# Hollowed real-library tasks\n\nEach task is built by one command (see `builder/hollowed/README.md`):\n\n"
            f"```bash\n{commands}\n```\n\nPer-task details: `<task>/tests/SOURCE.md` and `<task>/tests/validation.json`.\n\n"
            + CRITERIA + "\n| Task | Library | Licence | First release | LOC / files | Tests (oracle) | F2P / P2P | Import graph |\n"
            "|---|---|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
    write(DATASET / "README.md", text)


def check_shared_inputs() -> None:
    missing = [p for p in SHARED_VERIFIER if not (ROOT / p).exists()]
    if missing:
        raise SystemExit(f"missing shared inputs {missing}: merge the scorer PR first")


# ---------- build ----------

def build(spec: str, tests_from: str | None, cache: Path) -> Path:
    lib, work = resolve(spec, tests_from, cache)
    task = DATASET / lib["package"]
    staging = DATASET / f".building-{lib['package']}"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        bin_dir, deps = make_venv(work / "venv", lib["dists"])
        os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
        build_environment(staging, lib, deps, cache)
        build_solution(staging, lib)
        test_files = build_tests(staging, lib)
        api = public_api(lib, lib["paths"]["package"], [lib["paths"]["tests"] / f for f in test_files])
        write_docs(staging, lib, api, deps)
        write_smoke_test(staging, api)
        write_truth_dag(staging, lib, test_files, None)
        validation = verify(staging, test_files, lib)
        for name, why in validation.pop("dropped").items():
            (staging / "tests" / "hidden_tests" / name).unlink()
            test_files.remove(name)
            lib["exclude_tests"][name] = why
        truth = write_truth_dag(staging, lib, test_files, {f: r["oracle"] for f, r in validation["per_file"].items()})
        validation["source"] = source_record(lib, validation)
        write(staging / "tests" / "validation.json", json.dumps(validation, indent=2) + "\n")
        write_source_md(staging, validation["source"], truth)
        shutil.rmtree(task, ignore_errors=True)
        staging.rename(task)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        os.environ["PATH"] = os.environ["PATH"].split(os.pathsep, 1)[1] if "bin_dir" in locals() else os.environ["PATH"]
    print(f"built {task}: " + json.dumps({u: v["depends_on"] for u, v in truth["units"].items()}))
    return task


# ---------- validation ----------

def offline_prefix() -> list[str]:
    """Command prefix that runs without network (a new, empty network namespace)."""
    ok = shutil.which("unshare") and subprocess.run(["unshare", "-rn", "true"], capture_output=True).returncode == 0
    if not ok:
        raise SystemExit("need `unshare -rn` to run the oracle offline (network check)")
    return ["unshare", "-rn"]


def run_verifier(task: Path, repo: Path, out: Path, offline: bool = False) -> tuple[dict[str, dict[str, bool]], float]:
    """Run tests/test.sh on repo; return per-file {test id: passed} from the JUnit XML."""
    shutil.rmtree(out, ignore_errors=True)
    env = {**os.environ, "REPO_DIR": str(repo), "VERIFIER_DIR": str(out), "QD_ARTIFACTS_DIR": str(out / "no_artifacts")}
    start = time.monotonic()
    prefix = offline_prefix() if offline else []
    subprocess.run([*prefix, "bash", str(task / "tests" / "test.sh")], env=env, capture_output=True)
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


def unusable_files(oracle: dict[str, dict[str, bool]], test_files: list[str]) -> dict[str, str]:
    """Test files the oracle cannot vouch for, with the reason."""
    reasons = {}
    for name in test_files:
        cases = oracle.get(name)
        if cases is None:
            reasons[name] = "no JUnit report on the original code (crash or 120 s timeout)"
        elif not cases:
            reasons[name] = "pytest collects no tests from it"
        elif not all(cases.values()):
            failed = next(t for t, ok in cases.items() if not ok)
            reasons[name] = f"fails or skips on the original code in the test image (e.g. `{failed}`)"
    return reasons


def verify(task: Path, test_files: list[str], lib: dict) -> dict:
    tmp = Path(tempfile.mkdtemp())
    try:
        start_repo, oracle_repo = fresh_repo(task, tmp, "start", False), fresh_repo(task, tmp, "oracle", True)
        oracle, seconds = run_verifier(task, oracle_repo, tmp / "v_oracle", offline=True)
        dropped = unusable_files(oracle, test_files)
        if dropped:
            online, _ = run_verifier(task, oracle_repo, tmp / "v_online")
            needs_network = sorted(set(dropped) - set(unusable_files(online, test_files)))
            if needs_network:
                raise Rejected(f"tests need network: {needs_network} pass online but not offline")
        if seconds > LIMITS["max_test_seconds"]:
            raise Rejected(f"tests take {seconds:.0f} s on the original code (limit {LIMITS['max_test_seconds']} s)")
        start, _ = run_verifier(task, start_repo, tmp / "v_start")
        per_file = {}
        for name in test_files:
            if name in dropped:
                continue
            cases, before = oracle[name], start.get(name, {})
            per_file[name] = {"oracle": len(cases), "oracle_passed": len(cases),
                              "fail_to_pass": sum(not before.get(t, False) for t in cases),
                              "pass_to_pass": sum(before.get(t, False) for t in cases)}
        smoke = {"start": visible_tests_pass(start_repo), "oracle": visible_tests_pass(oracle_repo)}
    finally:
        shutil.rmtree(tmp)
    result = {
        "per_file": per_file,
        "oracle_passed": sum(f["oracle_passed"] for f in per_file.values()),
        "fail_to_pass": sum(f["fail_to_pass"] for f in per_file.values()),
        "pass_to_pass": sum(f["pass_to_pass"] for f in per_file.values()),
        "oracle_seconds": seconds,
        "oracle_offline": True,
        "visible_smoke_passes": smoke,
        "dropped": dropped,
    }
    print(json.dumps({k: v for k, v in result.items() if k != "per_file"}))
    for name, f in per_file.items():
        print(f"  {name}: {f}")
    if not smoke["oracle"]:
        raise SystemExit(f"VERIFY FAILED for {lib['name']}: visible smoke test fails on the oracle")
    if result["fail_to_pass"] < LIMITS["min_fail_to_pass"]:
        raise Rejected(f"only {result['fail_to_pass']} fail-to-pass tests (need {LIMITS['min_fail_to_pass']})")
    return result


def task_lines() -> list[str]:
    return [l.strip() for l in TASKS_FILE.read_text().splitlines() if l.strip() and not l.startswith("#")]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", nargs="?", help="<pypi-name>==<version> (default: every line of tasks.txt)")
    parser.add_argument("--tests-from", help="git URL or sdist URL with the tests (default: the PyPI project URLs)")
    parser.add_argument("--cache", type=Path, default=BUILD_CACHE, help="where sources and venvs are kept")
    args = parser.parse_args()
    check_shared_inputs()
    jobs = [(args.spec, args.tests_from)] if args.spec else [
        (line.split()[0], line.split("--tests-from")[1].split()[0] if "--tests-from" in line else None) for line in task_lines()]
    failed = []
    for spec, tests_from in jobs:
        try:
            build(spec, tests_from, args.cache.resolve())
        except Rejected as reason:
            print(f"REJECTED {spec}: {reason}")
            failed.append(spec)
    write_dataset_readme()
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
