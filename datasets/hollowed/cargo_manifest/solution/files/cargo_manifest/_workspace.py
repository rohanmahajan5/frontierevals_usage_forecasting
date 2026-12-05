"""Workspace root discovery, following cargo's rules."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import _globs
from .errors import ManifestError

Table = dict[str, Any]


def load_toml(path: Path) -> Table:
    """Read and parse one manifest file."""
    try:
        with open(path, "rb") as fh:
            return tomllib.load(fh)
    except FileNotFoundError:
        raise ManifestError(f"manifest not found: {path}") from None
    except tomllib.TOMLDecodeError as exc:
        raise ManifestError(f"failed to parse {path}: {exc}") from None
    except OSError as exc:
        raise ManifestError(f"failed to read {path}: {exc.strerror or exc}") from None


def normalize_path(path: str | os.PathLike[str]) -> Path:
    """Make a path absolute and collapse ``.`` and ``..`` without touching symlinks."""
    return Path(os.path.normpath(os.path.abspath(path)))


@dataclass
class Workspace:
    """A parsed workspace root manifest."""

    manifest_path: Path
    doc: Table
    #: The package is matched by ``workspace.exclude``. Cargo still reads inherited
    #: values from this root but does not treat the package as a member.
    excluded: bool = False
    #: Set when a value was actually inherited from this workspace.
    used: bool = False

    @property
    def root_dir(self) -> Path:
        return self.manifest_path.parent

    @property
    def table(self) -> Table:
        value = self.doc.get("workspace", {})
        return value if isinstance(value, dict) else {}

    @property
    def package(self) -> Table:
        value = self.table.get("package", {})
        return value if isinstance(value, dict) else {}

    @property
    def dependencies(self) -> Table:
        value = self.table.get("dependencies", {})
        return value if isinstance(value, dict) else {}

    def _patterns(self, key: str) -> list[str]:
        value = self.table.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ManifestError(f"`workspace.{key}` in {self.manifest_path} must be an array of strings")
        return list(value)

    def is_excluded(self, directory: Path) -> bool:
        return any(_globs.matches(self.root_dir, pat, directory) for pat in self._patterns("exclude"))

    def has_member_pattern(self, directory: Path) -> bool:
        return any(_globs.matches(self.root_dir, pat, directory) for pat in self._patterns("members"))


def _has_workspace(doc: Table) -> bool:
    return isinstance(doc.get("workspace"), dict)


def _path_deps(doc: Table, base: Path, ws: Workspace) -> list[Path]:
    """Directories of every path dependency declared in ``doc``."""
    tables: list[Any] = []
    for key in ("dependencies", "dev-dependencies", "dev_dependencies", "build-dependencies", "build_dependencies"):
        tables.append(doc.get(key))
    targets = doc.get("target")
    if isinstance(targets, dict):
        for tgt in targets.values():
            if isinstance(tgt, dict):
                for key in (
                    "dependencies",
                    "dev-dependencies",
                    "dev_dependencies",
                    "build-dependencies",
                    "build_dependencies",
                ):
                    tables.append(tgt.get(key))
    out: list[Path] = []
    for table in tables:
        if not isinstance(table, dict):
            continue
        for key, spec in table.items():
            if not isinstance(spec, dict):
                continue
            path = spec.get("path")
            root = base
            if spec.get("workspace") is True:
                inherited = ws.dependencies.get(key)
                path = inherited.get("path") if isinstance(inherited, dict) else None
                root = ws.root_dir
            if isinstance(path, str):
                out.append(normalize_path(root / path))
    return out


def _is_member(ws: Workspace, directory: Path) -> bool:
    """Whether ``directory`` belongs to ``ws`` (root, member glob or path dependency)."""
    if directory == ws.root_dir:
        return True
    if ws.is_excluded(directory):
        return False
    if ws.has_member_pattern(directory):
        return True
    # Path dependencies that live inside the workspace directory become members,
    # transitively, starting from the root package and the listed members.
    seen: set[Path] = set()
    queue: list[Path] = []
    if "package" in ws.doc:
        queue.append(ws.root_dir)
    for pattern in ws._patterns("members"):
        queue.extend(p for p in _globs.expand(ws.root_dir, pattern) if not ws.is_excluded(p))
    while queue:
        current = queue.pop()
        if current in seen:
            continue
        seen.add(current)
        manifest = current / "Cargo.toml"
        if not manifest.is_file():
            continue
        try:
            doc = load_toml(manifest)
        except ManifestError:
            continue
        for dep_dir in _path_deps(doc, current, ws):
            if dep_dir == directory and ws.root_dir in dep_dir.parents:
                return True
            if ws.root_dir in dep_dir.parents and not ws.is_excluded(dep_dir):
                queue.append(dep_dir)
    return False


def find_workspace(manifest: Path, doc: Table) -> Workspace | None:
    """Return the workspace a manifest belongs to, or None when it is standalone.

    ``manifest`` must be an absolute, normalised path and ``doc`` its parsed content.
    """
    directory = manifest.parent
    if _has_workspace(doc):
        return Workspace(manifest, doc)
    package = doc.get("package")
    explicit = package.get("workspace") if isinstance(package, dict) else None
    if explicit is not None:
        if not isinstance(explicit, str):
            raise ManifestError(f"`package.workspace` in {manifest} must be a string")
        target = normalize_path(directory / explicit)
        root_manifest = target if target.name == "Cargo.toml" else target / "Cargo.toml"
        root_doc = load_toml(root_manifest)
        if not _has_workspace(root_doc):
            raise ManifestError(f"package.workspace in {manifest} points at {root_manifest}, which has no [workspace]")
        ws = Workspace(root_manifest, root_doc)
        if not _is_member(ws, directory):
            raise ManifestError(f"current package believes it's in a workspace when it's not: {manifest} is not a member of {root_manifest}")
        return ws
    for parent in directory.parents:
        candidate = parent / "Cargo.toml"
        if not candidate.is_file():
            continue
        candidate_doc = load_toml(candidate)
        if not _has_workspace(candidate_doc):
            continue
        ws = Workspace(candidate, candidate_doc)
        if ws.is_excluded(directory):
            ws.excluded = True
            return ws
        if not _is_member(ws, directory):
            raise ManifestError(f"current package believes it's in a workspace when it's not: {manifest} is not a member of {candidate}")
        return ws
    return None
