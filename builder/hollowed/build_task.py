"""Build datasets/hollowed/toon_format from upstream toon-format v1.2.0.

Usage: python3 builder/hollowed/build_task.py [--cache DIR]

Regenerates workdir/ (except workdir/tests_visible/), solution/files/,
tests/hidden_tests/, tests/truth_dag.json and tests/qd_config.json. Hand-written
files (instruction.md, task.toml, tests/test.sh, tests/SOURCE.md, solution/solve.sh,
environment/, workdir/tests_visible/) are left alone.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

import derive_dag
import hollow
from units import (
    INTEGRATION_TESTS,
    PACKAGE,
    SPEC_REPO,
    SPEC_TAG,
    UNIT_TESTS,
    UNITS,
    UPSTREAM_REPO,
    UPSTREAM_TAG,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TASK = ROOT / "datasets" / "hollowed" / "toon_format"

WORKDIR_COPY = ["src", "docs", "README.md", "LICENSE", "CHANGELOG.md", "pyproject.toml"]
TEST_SUPPORT = ["__init__.py", "conftest.py", "strategies.py", "fixtures"]


def _clone(url: str, tag: str, dest: Path) -> Path:
    if not dest.exists():
        subprocess.run(
            ["git", "clone", "-q", "--depth", "1", "--branch", tag, url, str(dest)],
            check=True,
        )
    return dest


def _copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(
            src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
        )
    else:
        shutil.copy2(src, dst)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, default=HERE / ".cache")
    args = parser.parse_args()
    upstream = _clone(UPSTREAM_REPO, UPSTREAM_TAG, args.cache / "toon-python")
    spec = _clone(SPEC_REPO, SPEC_TAG, args.cache / "spec")

    # workdir: the hollowed repo
    workdir = TASK / "workdir"
    workdir.mkdir(parents=True, exist_ok=True)
    for child in workdir.iterdir():
        if child.name == "tests_visible":
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    for name in WORKDIR_COPY:
        _copy(upstream / name, workdir / name)
    _copy(spec / "SPEC.md", workdir / "docs" / "SPEC.md")
    _copy(spec / "LICENSE", workdir / "docs" / "SPEC-LICENSE")
    for _, (rel, names) in UNITS.items():
        path = workdir / rel
        path.write_text(
            hollow.hollow_source(path.read_text(encoding="utf-8"), names),
            encoding="utf-8",
        )

    # solution: original files at the same relative paths
    files = TASK / "solution" / "files"
    shutil.rmtree(files, ignore_errors=True)
    for _, (rel, _names) in UNITS.items():
        _copy(upstream / rel, files / rel)

    # hidden tests: upstream suite + adapted unit test for _text
    hidden = TASK / "tests" / "hidden_tests"
    shutil.rmtree(hidden, ignore_errors=True)
    hidden.mkdir(parents=True)
    for name in TEST_SUPPORT:
        _copy(upstream / "tests" / name, hidden / name)
    for tests in [*UNIT_TESTS.values(), INTEGRATION_TESTS]:
        for name in tests:
            src = HERE / "extra_tests" / name
            _copy(src if src.exists() else upstream / "tests" / name, hidden / name)
    leftover = {p.name for p in (upstream / "tests").glob("test_*.py")} - {
        p.name for p in hidden.glob("test_*.py")
    }
    assert not leftover, f"upstream tests not mapped: {leftover}"

    # truth DAG from the original source
    package_dir = upstream / PACKAGE
    dag = derive_dag.derive(package_dir, UNITS)
    truth = {
        "units": {
            uid: {
                "files": [rel],
                "depends_on": dag[uid]["depends_on"],
                "tests": UNIT_TESTS[uid],
                "hollowed": names,
                "depends_on_direct": dag[uid]["depends_on_direct"],
                "depends_on_transitive": dag[uid]["depends_on_transitive"],
            }
            for uid, (rel, names) in UNITS.items()
        },
        "integration_tests": INTEGRATION_TESTS,
        "derivation": (
            "builder/hollowed/derive_dag.py on the original toon-format "
            f"{UPSTREAM_TAG} source: Python ast call/reference graph over all "
            "functions, classes and methods of src/toon_format (imported names, "
            "module attributes, same-module names, self.method, a class "
            "reference -> all its methods). Unit U depends on V if, starting from every node in U's "
            "file and walking through non-hollowed code in any file, the walk "
            "reaches a hollowed function of V's file. depends_on is the transitive "
            "reduction; depends_on_direct and depends_on_transitive are the raw "
            "relation and its closure."
        ),
    }
    (TASK / "tests" / "truth_dag.json").write_text(
        json.dumps(truth, indent=2) + "\n", encoding="utf-8"
    )
    shutil.copy2(ROOT / "config" / "qd_config.json", TASK / "tests" / "qd_config.json")
    print(json.dumps({u: v["depends_on"] for u, v in truth["units"].items()}))


if __name__ == "__main__":
    main()
