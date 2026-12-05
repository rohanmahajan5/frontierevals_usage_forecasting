from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from cargo_manifest.cli import main

FIXTURE = Path(__file__).parent / "fixtures" / "reqs" / "tree"
BAD = Path(__file__).parent / "fixtures" / "errors" / "tree" / "empty_req"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "cargo_manifest", *args], capture_output=True, text=True, check=False)


def test_prints_json_and_exits_zero() -> None:
    proc = run(str(FIXTURE / "Cargo.toml"))
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["name"] == "reqs"
    assert data["dependencies"][0]["req"] == "^1.2"
    assert proc.stderr == ""


def test_compact_output_is_one_line() -> None:
    proc = run("--compact", str(FIXTURE))
    assert proc.returncode == 0
    assert len(proc.stdout.splitlines()) == 1


def test_manifest_error_exits_two() -> None:
    proc = run(str(BAD / "Cargo.toml"))
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert "error:" in proc.stderr


def test_missing_file_exits_two() -> None:
    proc = run("does/not/exist/Cargo.toml")
    assert proc.returncode == 2


def test_usage_error_exits_two() -> None:
    assert run().returncode == 2
    assert run("--bogus").returncode == 2


def test_main_returns_codes(capsys: object) -> None:
    assert main([str(FIXTURE)]) == 0
    assert main([str(BAD)]) == 2
    assert main(["--help"]) == 0
