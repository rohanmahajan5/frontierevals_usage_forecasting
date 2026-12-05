"""Build Valkyrie task folders from task configs.

    python3 builder/taskgen/generate.py                  # every config in tasks/
    python3 builder/taskgen/generate.py tasks/fork.toml  # just one

A config (tasks/<shape>.toml) picks one module folder per unit and lists the units it depends on.
Modules live in modules/<package>/<module>/; see README.md for the layout.
Output: datasets/<dataset>/<shape>/ (task.toml, instruction.md, environment/, tests/, solution/).
"""
import ast
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
INCLUDE = re.compile(r"^@include (\S+)$\n?", re.M)
VERIFIER_FILES = {
    "scorer.py": ROOT / "scorer" / "scorer.py",
    "test.sh": ROOT / "scorer" / "test.sh",
    "pytest.ini": ROOT / "scorer" / "pytest.ini",
    "qd_config.json": ROOT / "config" / "qd_config.json",
}
# Hosted Valkyrie stores only environment/, tests/ and solution/, so the starting repo is baked into the image.
DOCKERFILE = "FROM python:3.12-slim\nRUN python3 -m pip install -q pytest\nWORKDIR /app\nCOPY workdir/ /app/\n"
SOLVE_SH = '#!/usr/bin/env bash\nset -euo pipefail\ncp -r "$(cd "$(dirname "$0")" && pwd)/files/." "${REPO_DIR:-/app}/"\n'
DERIVATION = "Fixed by the task spec: each unit's public API takes the upstream unit's type, and the oracle's relative imports match these edges exactly."
INTEGRATION_TEST = "test_integration.py"


def load_toml(path: Path) -> dict:
    return tomllib.loads(path.read_text())


def write(path: Path, text: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if executable:
        path.chmod(0o755)


def fail(message: str) -> None:
    sys.exit(f"error: {message}")


class Task:
    def __init__(self, config_path: Path):
        config = load_toml(config_path)
        self.shape = config_path.stem
        self.dataset = config["dataset"]
        self.package = config["package"]
        self.library = HERE / "modules" / self.package
        self.library_config = load_toml(self.library / "library.toml")
        self.integration = config["integration"]
        self.units = {unit: self.load_unit(unit, node, config["graph"]) for unit, node in config["graph"].items()}

    def read(self, path: Path) -> str:
        """File text with each `@include <name>` line replaced by modules/<package>/_shared/<name>."""
        return INCLUDE.sub(lambda match: (self.library / "_shared" / match.group(1)).read_text(), path.read_text())

    def load_unit(self, unit: str, node: dict, graph: dict) -> dict:
        folder = self.library / node["module"]
        meta = load_toml(folder / "module.toml")
        oracle = self.read(folder / "oracle.py")
        imported = {n.module for n in ast.walk(ast.parse(oracle)) if isinstance(n, ast.ImportFrom) and n.level == 1}
        if meta["provides"] != unit:
            fail(f"{self.shape}: unit {unit!r} uses module {node['module']!r}, which provides {meta['provides']!r}")
        if set(meta["imports"]) != imported:
            fail(f"{node['module']}: module.toml imports {meta['imports']} but oracle.py imports {sorted(imported)}")
        if set(node["deps"]) != imported or not imported <= set(graph):
            fail(f"{self.shape}: unit {unit!r} deps {node['deps']} must equal its module's imports {sorted(imported)}")
        return {"folder": folder, "meta": meta, "deps": node["deps"], "oracle": oracle}

    def file(self, unit: str) -> str:
        return f"{self.package}/{unit}.py"

    def instruction(self) -> str:
        rows = [f"| {unit} | `{self.file(unit)}` | " + ", ".join(f"`{name}`" for name in u["meta"]["api"]) + " |" for unit, u in self.units.items()]
        sections = [f"## {i}. {unit} (`{self.file(unit)}`)\n\n" + self.read(u["folder"] / "spec.md") for i, (unit, u) in enumerate(self.units.items(), 1)]
        return (HERE / "instruction.md.tmpl").read_text().format(
            package=self.package, description=self.library_config["description"], modules="\n".join(rows), sections="\n---\n\n".join(sections)
        )

    def build_environment(self, out: Path) -> None:
        workdir = out / "environment" / "workdir"
        write(out / "environment" / "Dockerfile", DOCKERFILE)
        write(workdir / self.package / "__init__.py", f'"""{self.package}: {self.library_config["description"]}."""\n')
        for unit, u in self.units.items():
            write(workdir / self.file(unit), self.read(u["folder"] / "stub.py"))
            write(workdir / "tests_visible" / f"test_{unit}.py", self.read(u["folder"] / "smoke.py"))
        write(workdir / "conftest.py", "")

    def build_solution(self, out: Path) -> Path:
        files = out / "solution" / "files"
        for unit, u in self.units.items():
            write(files / self.file(unit), u["oracle"])
        write(out / "solution" / "solve.sh", SOLVE_SH, executable=True)
        return files

    def integration_test(self, solution_dir: Path) -> str:
        """Integration source plus EXPECTED_* constants computed by running the oracle."""
        source = self.read(self.library / "_integration" / f"{self.integration}.py")
        expect = self.library_config["integration_expect"]
        script = source + "".join(f"\nprint(repr({call}))" for call in expect.values())
        result = subprocess.run([sys.executable, "-B", "-c", script], cwd=solution_dir, capture_output=True, text=True, check=True)
        values = result.stdout.strip().split("\n")
        return source + "\n\n" + "\n\n".join(f"{name} = {value}" for name, value in zip(expect, values)) + "\n"

    def build_tests(self, out: Path, solution_dir: Path) -> None:
        tests = out / "tests"
        for unit, u in self.units.items():
            write(tests / "hidden_tests" / f"test_{unit}.py", self.read(u["folder"] / "tests.py"))
        write(tests / "hidden_tests" / INTEGRATION_TEST, self.integration_test(solution_dir))
        for name, source in VERIFIER_FILES.items():
            write(tests / name, source.read_text(), executable=name.endswith(".sh"))
        units = {unit: {"files": [self.file(unit)], "depends_on": u["deps"], "tests": [f"test_{unit}.py"]} for unit, u in self.units.items()}
        names = [f"test_{unit}.py" for unit in self.units] + [INTEGRATION_TEST]
        truth = {"units": units, "integration_tests": [INTEGRATION_TEST], "derivation": DERIVATION, "test_counts": count_tests(tests, solution_dir, names)}
        write(tests / "truth_dag.json", json.dumps(truth, indent=2) + "\n")

    def build(self) -> Path:
        out = ROOT / "datasets" / self.dataset / self.shape
        shutil.rmtree(out, ignore_errors=True)
        self.build_environment(out)
        solution_dir = self.build_solution(out)
        self.build_tests(out, solution_dir)
        write(out / "instruction.md", self.instruction())
        write(out / "task.toml", (HERE / "task.toml.tmpl").read_text().replace("@DATASET@", self.dataset).replace("@SHAPE@", self.shape))
        return out


def count_tests(tests: Path, solution_dir: Path, names: list) -> dict:
    """Number of tests the oracle collects per hidden file; the scorer's denominator."""
    counts = {}
    for name in names:
        result = subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "--collect-only", "-q", "-o", "addopts=", "--noconftest", "-p", "no:cacheprovider",
             "-c", str(tests / "pytest.ini"), "--rootdir", str(tests), str(tests / "hidden_tests" / name)],
            cwd=solution_dir, capture_output=True, text=True, check=True,
        )
        counts[name] = sum("::" in line for line in result.stdout.splitlines())
    return counts


def main() -> None:
    configs = [Path(arg).resolve() for arg in sys.argv[1:]] or sorted((HERE / "tasks").glob("*.toml"))
    for config in configs:
        print(f"built {Task(config).build().relative_to(ROOT)}")


if __name__ == "__main__":
    main()
