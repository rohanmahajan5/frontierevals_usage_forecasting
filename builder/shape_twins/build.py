"""Generate datasets/shape_twins/<variant>/ task folders from the recipes in variants.json.

    python3 builder/shape_twins/build.py

Inputs (all in this folder):
  variants.json          units, per-variant dependency DAG, and the file recipes
  instruction_parts/     base.md + one field file per variant -> instruction.md
  solution_parts/        oracle source pieces -> solution/files/
  test_parts/            hidden test pieces + visible smoke test
  task.toml.tmpl         Valkyrie task.toml (@VARIANT@ is substituted)
Shared verifier files are copied from scorer/ and config/.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "datasets" / "shape_twins"
CONFIG = json.loads((HERE / "variants.json").read_text())
VERIFIER_FILES = {
    "scorer.py": ROOT / "scorer" / "scorer.py",
    "test.sh": ROOT / "scorer" / "test.sh",
    "pytest.ini": ROOT / "scorer" / "pytest.ini",
    "qd_config.json": ROOT / "config" / "qd_config.json",
}


def concat(base: Path, recipe: list, variant: str) -> str:
    return "".join((base / part.format(variant=variant)).read_text() for part in recipe)


def write(path: Path, text: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if executable:
        path.chmod(0o755)


def instruction(variant: str) -> str:
    fields = {}
    for line in (HERE / "instruction_parts" / f"{variant}.md").read_text().splitlines():
        if line.strip():
            name, value = line.split(":", 1)
            fields[name] = value.replace("<br><br>", "\n\n")
    text = (HERE / "instruction_parts" / "base.md").read_text()
    text = text.replace("{DEPENDENCY_NOTE}", fields.pop("DEPS"))
    for name, value in fields.items():
        text = text.replace("{" + name + "}", value)
    return text


def integration_expectations(solution_dir: Path, variant: str) -> str:
    """Run the oracle on the integration inputs and return the EXPECTED_* constants."""
    recipe = CONFIG["hidden_test_recipe"]["test_integration.py"]
    script = concat(HERE / "test_parts", recipe, variant)
    for name, call in CONFIG["integration_expectations"].items():
        script += f"\nprint(repr({call}))"
    result = subprocess.run([sys.executable, "-B", "-c", script], cwd=solution_dir, capture_output=True, text=True, check=True)
    values = result.stdout.strip().split("\n")
    lines = [f"{name} = {value}" for name, value in zip(CONFIG["integration_expectations"], values)]
    return "\n\n" + "\n\n".join(lines) + "\n"


def count_tests(tests: Path, solution_dir: Path) -> dict:
    """Number of tests the oracle collects per hidden file; the scorer's denominator."""
    counts = {}
    for name in CONFIG["hidden_test_recipe"]:
        result = subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "--collect-only", "-q", "-o", "addopts=", "--noconftest", "-p", "no:cacheprovider",
             "-c", str(tests / "pytest.ini"), "--rootdir", str(tests), str(tests / "hidden_tests" / name)],
            cwd=solution_dir, capture_output=True, text=True, check=True,
        )
        counts[name] = sum("::" in line for line in result.stdout.splitlines())
    return counts


def truth_dag(variant: str) -> dict:
    package = CONFIG["package"]
    units = {
        unit: {
            "files": [f"{package}/{unit}.py"],
            "depends_on": CONFIG["variants"][variant][unit],
            "tests": CONFIG["unit_tests"][unit],
        }
        for unit in CONFIG["units"]
    }
    return {"units": units, "integration_tests": CONFIG["integration_tests"], "derivation": CONFIG["truth_derivation"]}


# Hosted Valkyrie stores only environment/, tests/ and solution/, so the starting repo is baked into the image.
DOCKERFILE = "FROM python:3.12-slim\nRUN python3 -m pip install -q pytest\nWORKDIR /app\nCOPY workdir/ /app/\n"


def build_workdir(task: Path, variant: str) -> None:
    package = CONFIG["package"]
    workdir = task / "environment" / "workdir"
    write(task / "environment" / "Dockerfile", DOCKERFILE)
    write(workdir / package / "__init__.py", '"""' + CONFIG["package_docstring"] + '"""\n')
    for unit, docstring in CONFIG["units"].items():
        write(workdir / package / f"{unit}.py", docstring)
    write(workdir / "conftest.py", "")
    write(workdir / "tests_visible" / "test_smoke.py", (HERE / "test_parts" / variant / "test_smoke.py").read_text())


def build_solution(task: Path, variant: str) -> Path:
    files = task / "solution" / "files"
    for unit, recipe in CONFIG["solution_recipe"].items():
        write(files / CONFIG["package"] / f"{unit}.py", concat(HERE / "solution_parts", recipe, variant))
    solve = '#!/usr/bin/env bash\nset -euo pipefail\ncp -r "$(cd "$(dirname "$0")" && pwd)/files/." "${REPO_DIR:-/app}/"\n'
    write(task / "solution" / "solve.sh", solve, executable=True)
    return files


def build_tests(task: Path, variant: str, solution_dir: Path) -> None:
    tests = task / "tests"
    for name, recipe in CONFIG["hidden_test_recipe"].items():
        source = concat(HERE / "test_parts", recipe, variant)
        if name in CONFIG["integration_tests"]:
            source += integration_expectations(solution_dir, variant)
        write(tests / "hidden_tests" / name, source)
    for name, source in VERIFIER_FILES.items():
        write(tests / name, source.read_text(), executable=name.endswith(".sh"))
    truth = {**truth_dag(variant), "test_counts": count_tests(tests, solution_dir)}
    write(tests / "truth_dag.json", json.dumps(truth, indent=2) + "\n")


def build_variant(variant: str) -> Path:
    task = OUT / variant
    shutil.rmtree(task, ignore_errors=True)
    build_workdir(task, variant)
    solution_dir = build_solution(task, variant)
    build_tests(task, variant, solution_dir)
    write(task / "instruction.md", instruction(variant))
    write(task / "task.toml", (HERE / "task.toml.tmpl").read_text().replace("@VARIANT@", variant))
    return task


def main() -> None:
    for variant in CONFIG["variants"]:
        print(f"built {build_variant(variant)}")


if __name__ == "__main__":
    main()
