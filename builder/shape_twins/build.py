"""Generate datasets/shape_twins/{wide,chain,diamond} from the parts in this folder.

Run from anywhere: python3 builder/shape_twins/build.py
"""
import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "datasets" / "shape_twins"
SOL = HERE / "solution_parts"
TST = HERE / "test_parts"
INS = HERE / "instruction_parts"

UNITS = ["reader", "coerce", "clean", "report"]
VARIANTS = ["wide", "chain", "diamond"]

TRUTH = {
    "wide": {"reader": [], "coerce": [], "clean": [], "report": []},
    "chain": {"reader": [], "coerce": ["reader"], "clean": ["coerce"], "report": ["clean"]},
    "diamond": {"reader": [], "coerce": ["reader"], "clean": ["reader"], "report": ["clean", "coerce"]},
}

DOCS = {
    "reader": '"""CSV-like text reader (unit: reader)."""\n',
    "coerce": '"""Cell value coercion and type inference (unit: coerce)."""\n',
    "clean": '"""Row cleaning: normalize, drop empty, fill forward, dedupe (unit: clean)."""\n',
    "report": '"""Column statistics and markdown report (unit: report)."""\n',
}

UPSTREAM_IMPORTS = {
    ("coerce", "wide"): "",
    ("coerce", "chain"): "from dataclasses import dataclass\n\nfrom .reader import Table\n",
    ("coerce", "diamond"): "from dataclasses import dataclass\n\nfrom .reader import Table\n",
    ("clean", "wide"): "",
    ("clean", "chain"): "from .coerce import TypedTable\n",
    ("clean", "diamond"): "from .reader import Table\n",
    ("report", "wide"): "",
    ("report", "chain"): "from .clean import CleanResult\n",
    ("report", "diamond"): "from .clean import CleanResult\nfrom .coerce import coerce_table\n",
}

TAILS = {
    ("coerce", "wide"): "coerce_wide.py",
    ("coerce", "chain"): "coerce_typed.py",
    ("coerce", "diamond"): "coerce_typed.py",
    ("clean", "wide"): "clean_wide.py",
    ("clean", "chain"): "clean_chain.py",
    ("clean", "diamond"): "clean_diamond.py",
    ("report", "wide"): "report_wide.py",
    ("report", "chain"): "report_chain.py",
    ("report", "diamond"): "report_diamond.py",
}

SMOKE = {
    "wide": """
        from tabkit.clean import clean_records
        from tabkit.coerce import coerce_records, coerce_value
        from tabkit.reader import read_table
        from tabkit.report import column_stats


        def test_smoke():
            assert read_table("a\\n1\\n").rows == [["1"]]
            assert coerce_value("42") == 42
            assert coerce_records([{"a": "1"}])[1] == {"a": "int"}
            assert clean_records([{"a": "x"}]).records == [{"a": "x"}]
            assert column_stats([1], "int")["count"] == 1
    """,
    "chain": """
        from tabkit.clean import clean_table
        from tabkit.coerce import coerce_table, coerce_value
        from tabkit.reader import read_table
        from tabkit.report import column_stats


        def test_smoke():
            table = read_table("a\\n1\\n")
            assert table.rows == [["1"]]
            assert coerce_value("42") == 42
            typed = coerce_table(table)
            assert typed.types == {"a": "int"}
            assert clean_table(typed).table.rows == [[1]]
            assert column_stats([1], "int")["count"] == 1
    """,
    "diamond": """
        from tabkit.clean import clean_table
        from tabkit.coerce import coerce_table, coerce_value
        from tabkit.reader import read_table
        from tabkit.report import column_stats


        def test_smoke():
            table = read_table("a\\n1\\n")
            assert table.rows == [["1"]]
            assert coerce_value("42") == 42
            assert coerce_table(table).types == {"a": "int"}
            assert clean_table(table).table.rows == [["1"]]
            assert column_stats([1], "int")["count"] == 1
    """,
}

TASK_TOML = """\
# Harbor/Valkyrie task.toml template for Quote-and-Deliver tasks.
# Copy to datasets/<dataset>/<task_id>/task.toml and replace shape-@VARIANT@ / shape_twins / @VARIANT@.
# See docs/platform_notes.md for why each field is set this way.

[task]
# Lowercase <org>/<task>; must be unique and stable (dataset.toml pins tasks by this name).
name = "quote-and-deliver/shape-@VARIANT@"
description = "Quote-and-Deliver shape_twins task shape-@VARIANT@"

[metadata]
dataset = "shape_twins"
shape = "@VARIANT@"            # wide | chain | diamond | hollowed
config = "tests/qd_config.json"

[environment]
# Agent sees the image, workdir/ (copied to /app by Valkyrie before the agent starts) and
# /app/instruction.md. tests/ is uploaded to /tests only at grading time; solution/ never.
docker_image = "python:3.12-slim"
workdir = "/app"
cpus = 2
memory_mb = 4096

[environment.healthcheck]
# The base image has no pytest; the agent's run_visible_tests() needs it.
command = "python3 -m pip install -q pytest"

[agent]
# Real wall-clock generation limit (setup/install/grading excluded). Simulated limit is MAX_SIM_MINUTES.
timeout_sec = 3600
# Public egress so the harness reaches the Modal Model API. Hosted-only alternative:
#   network_mode = "allowlist"
#   allowed_hosts = ["*.modal.direct"]
# (local Docker sandboxes refuse allowlists).
network_mode = "public"

[verifier]
# Runs /tests/test.sh in the same sandbox after the agent. test.sh must write
# /logs/verifier/reward.txt (0|1) and /logs/verifier/reward.json ({"reward": 0|1, ...}),
# and /logs/verifier/scorecard.json (saved as the verifier_output artifact).
timeout_sec = 600
"""

SOLVE_SH = """\
#!/usr/bin/env bash
set -euo pipefail
REPO_DIR="${REPO_DIR:-/app}"
cp -r "$(cd "$(dirname "$0")" && pwd)/files/." "$REPO_DIR/"
"""


def read(path: Path) -> str:
    return path.read_text()


def module_source(unit: str, variant: str) -> str:
    if unit == "reader":
        return read(SOL / "reader.py")
    head = DOCS[unit] + UPSTREAM_IMPORTS[(unit, variant)]
    core = read(SOL / f"{unit}_core.py")
    tail = read(SOL / "tails" / TAILS[(unit, variant)])
    return head + core + tail


def instruction(variant: str) -> str:
    fields = {}
    for line in read(INS / f"{variant}.md").splitlines():
        if not line.strip():
            continue
        name, value = line.split(":", 1)
        fields[name] = value.replace("<br><br>", "\n\n")
    text = read(INS / "base.md")
    text = text.replace("{DEPENDENCY_NOTE}", fields["DEPS"])
    for name in ["COERCE_NAMES", "CLEAN_NAMES", "COERCE_API", "CLEAN_API", "REPORT_API"]:
        text = text.replace("{" + name + "}", fields[name])
    return text


def hidden_tests(variant: str) -> dict:
    typed = "wide" if variant == "wide" else "typed"
    return {
        "test_reader.py": read(TST / "test_reader.py"),
        "test_coerce.py": read(TST / "coerce_core_tests.py") + "\n\n" + read(TST / f"coerce_head_{typed}.py") + read(TST / "coerce_columns_body.py"),
        "test_clean.py": read(TST / f"clean_head_{variant}.py") + read(TST / "clean_body.py"),
        "test_report.py": read(TST / f"report_head_{variant}.py") + read(TST / "report_body.py"),
        "test_integration.py": read(TST / f"integration_head_{variant}.py") + read(TST / "integration_body.py"),
    }


def expected_integration(solution_root: Path, variant: str) -> str:
    head = read(TST / f"integration_head_{variant}.py") + read(TST / "integration_body.py")
    script = head + textwrap.dedent(
        """
        print(repr(pipeline(MESSY, key=None, fill_forward=["region"])))
        print(repr(pipeline("sku,qty,price\\nA1,2,1.50\\nA1,3,1.50\\nB2,,2\\nB2,1,2\\n", key=["sku"], fill_forward=())))
        """
    )
    result = subprocess.run([sys.executable, "-B", "-c", script], cwd=solution_root, capture_output=True, text=True, check=True)
    messy, keyed = result.stdout.strip().split("\n")
    return f"\n\nEXPECTED_MESSY = {messy}\n\nEXPECTED_KEYED = {keyed}\n"


def build_variant(variant: str) -> None:
    task = OUT / variant
    if task.exists():
        shutil.rmtree(task)
    workdir = task / "workdir"
    tests = task / "tests"
    files = task / "solution" / "files"
    (workdir / "tabkit").mkdir(parents=True)
    (workdir / "tests_visible").mkdir()
    (tests / "hidden_tests").mkdir(parents=True)
    (files / "tabkit").mkdir(parents=True)

    (workdir / "tabkit" / "__init__.py").write_text('"""tabkit: a small table-cleaning toolkit."""\n')
    for unit in UNITS:
        (workdir / "tabkit" / f"{unit}.py").write_text(DOCS[unit])
        (files / "tabkit" / f"{unit}.py").write_text(module_source(unit, variant))
    (workdir / "conftest.py").write_text("")
    (workdir / "tests_visible" / "test_smoke.py").write_text(textwrap.dedent(SMOKE[variant]).lstrip())

    (task / "instruction.md").write_text(instruction(variant))
    (task / "task.toml").write_text(TASK_TOML.replace("@VARIANT@", variant))
    solve = task / "solution" / "solve.sh"
    solve.write_text(SOLVE_SH)
    solve.chmod(0o755)

    suite = hidden_tests(variant)
    suite["test_integration.py"] += expected_integration(files, variant)
    for name, source in suite.items():
        (tests / "hidden_tests" / name).write_text(source)

    truth = {
        "units": {
            unit: {"files": [f"tabkit/{unit}.py"], "depends_on": TRUTH[variant][unit], "tests": [f"test_{unit}.py"]}
            for unit in UNITS
        },
        "integration_tests": ["test_integration.py"],
        "derivation": "Fixed by the task spec: each unit's public API takes the upstream unit's type, and the oracle's relative imports (tabkit/*.py) match these edges exactly.",
    }
    (tests / "truth_dag.json").write_text(json.dumps(truth, indent=2) + "\n")
    shutil.copy(ROOT / "scorer" / "scorer.py", tests / "scorer.py")
    shutil.copy(ROOT / "config" / "qd_config.json", tests / "qd_config.json")
    shutil.copy(ROOT / "scorer" / "test.sh", tests / "test.sh")
    shutil.copy(ROOT / "scorer" / "pytest.ini", tests / "pytest.ini")
    (tests / "test.sh").chmod(0o755)


def main() -> None:
    for variant in VARIANTS:
        build_variant(variant)
        print(f"built {OUT / variant}")


if __name__ == "__main__":
    main()
