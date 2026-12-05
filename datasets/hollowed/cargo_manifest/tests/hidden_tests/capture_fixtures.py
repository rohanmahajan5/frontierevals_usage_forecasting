"""Regenerate ``expected.json`` for every fixture from real cargo.

    python scripts/capture_fixtures.py

Each fixture is ``tests/fixtures/<name>/tree`` plus ``expected.json``. For every
``Cargo.toml`` in the tree that has a ``[package]`` table, cargo runs with the
tree as its working directory and the entry records that package as
``cargo metadata --no-deps`` printed it (without ``id`` and ``targets``), or the
last line of cargo's error. Paths are stored relative to the tree.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"


def sanitize(value: Any, root: Path) -> Any:
    """Replace absolute paths under ``root`` by paths relative to it."""
    if isinstance(value, dict):
        return {k: sanitize(v, root) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize(v, root) for v in value]
    if isinstance(value, str):
        text = str(root)
        if value == text:
            return "."
        if value.startswith(text + "/"):
            return value[len(text) + 1 :]
    return value


def manifests(tree: Path) -> list[Path]:
    found = []
    for path in sorted(tree.rglob("Cargo.toml")):
        if "[package" in path.read_text(encoding="utf-8"):
            found.append(path)
    return found


def capture(cargo: str, tree: Path) -> dict[str, Any]:
    entries: dict[str, Any] = {}
    for manifest in manifests(tree):
        rel = str(manifest.relative_to(tree))
        proc = subprocess.run(
            [cargo, "metadata", "--no-deps", "--format-version", "1", "--offline", "--manifest-path", str(manifest)],
            cwd=tree,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            last = [ln for ln in proc.stderr.splitlines() if ln.strip()][-1].strip()
            entries[rel] = {"error": last.replace(str(tree) + "/", "")}
            continue
        meta = json.loads(proc.stdout)
        pkg = next(p for p in meta["packages"] if p["manifest_path"] == str(manifest))
        pkg.pop("id")
        pkg.pop("targets")
        entries[rel] = {
            "package": sanitize(pkg, tree),
            "workspace_root": sanitize(str(Path(meta["workspace_root"]) / "Cargo.toml"), tree),
        }
    return entries


def main() -> int:
    cargo = os.environ.get("CARGO") or shutil.which("cargo")
    if not cargo:
        print("cargo not found: set CARGO or put cargo on PATH", file=sys.stderr)
        return 2
    version = subprocess.run([cargo, "--version"], capture_output=True, text=True, check=True).stdout.strip()
    for fixture in sorted(p for p in FIXTURES.iterdir() if (p / "tree").is_dir()):
        tree = (fixture / "tree").resolve()
        data: dict[str, Any] = {"cargo": version, "entries": capture(cargo, tree)}
        (fixture / "expected.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
        errors = sum("error" in e for e in data["entries"].values())
        print(f"{fixture.name}: {len(data['entries'])} manifests, {errors} rejected by cargo")
    return 0


if __name__ == "__main__":
    sys.exit(main())
