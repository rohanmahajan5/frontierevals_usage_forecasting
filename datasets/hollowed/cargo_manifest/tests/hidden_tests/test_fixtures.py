"""Compare the reader with expected.json files captured from real cargo (no cargo needed here)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from capture_fixtures import sanitize

from cargo_manifest import ManifestError, find_workspace_root, read_manifest
from conftest import FIXTURES


def _cases() -> list[Any]:
    out = []
    for expected_file in sorted(FIXTURES.glob("*/expected.json")):
        data = json.loads(expected_file.read_text(encoding="utf-8"))
        for rel, entry in data["entries"].items():
            out.append(pytest.param(expected_file.parent.name, rel, entry, id=f"{expected_file.parent.name}/{rel}"))
    return out


def test_fixture_set_is_not_empty() -> None:
    assert len(_cases()) > 90


@pytest.mark.parametrize(("fixture", "rel", "entry"), _cases())
def test_matches_cargo(fixture: str, rel: str, entry: dict[str, Any]) -> None:
    tree = (FIXTURES / fixture / "tree").resolve()
    manifest = tree / rel
    if "error" in entry:
        with pytest.raises(ManifestError):
            read_manifest(manifest)
        return
    package = read_manifest(manifest)
    assert sanitize(package.to_dict(), tree) == entry["package"]
    root = package.workspace_root or manifest
    assert sanitize(str(root), tree) == entry["workspace_root"]
    assert find_workspace_root(manifest) in (package.workspace_root, None)
