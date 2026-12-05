from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def find_cargo() -> str | None:
    return os.environ.get("CARGO") or shutil.which("cargo")


@pytest.fixture(scope="session")
def cargo() -> str:
    """Path to a working cargo, or skip the test loudly."""
    exe = find_cargo()
    if exe is None:
        pytest.skip("ORACLE SKIPPED: cargo not found. Put cargo on PATH or set CARGO=/path/to/cargo to run the oracle tests.")
    try:
        subprocess.run([exe, "--version"], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip(f"ORACLE SKIPPED: {exe} does not run. Fix CARGO or your rustup toolchain.")
    return exe
