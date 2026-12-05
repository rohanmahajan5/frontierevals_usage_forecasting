"""Read a Cargo.toml into the shape ``cargo metadata --no-deps`` reports."""

from __future__ import annotations

import datetime
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import _registry, _semver
from ._cfg import normalize_target
from ._workspace import Table, Workspace, find_workspace, load_toml, normalize_path
from .errors import ManifestError

__all__ = ["Dependency", "Package", "find_workspace_root", "read_manifest"]

_INHERITABLE = (
    "version",
    "authors",
    "description",
    "documentation",
    "edition",
    "exclude",
    "homepage",
    "include",
    "keywords",
    "categories",
    "license",
    "license-file",
    "publish",
    "readme",
    "repository",
    "rust-version",
)


@dataclass(frozen=True)
class Dependency:
    """One dependency entry, with the fields ``cargo metadata`` prints."""

    name: str
    source: str | None
    req: str
    kind: str | None
    rename: str | None
    optional: bool
    uses_default_features: bool
    features: tuple[str, ...]
    target: str | None
    registry: str | None
    path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "name": self.name,
            "source": self.source,
            "req": self.req,
            "kind": self.kind,
            "rename": self.rename,
            "optional": self.optional,
            "uses_default_features": self.uses_default_features,
            "features": list(self.features),
            "target": self.target,
            "registry": self.registry,
        }
        if self.path is not None:
            out["path"] = self.path
        return out


@dataclass
class Package:
    """The package described by a manifest."""

    name: str
    version: str
    license: str | None
    license_file: str | None
    description: str | None
    dependencies: list[Dependency]
    features: dict[str, list[str]]
    manifest_path: Path
    metadata: Any
    publish: list[str] | None
    authors: list[str]
    categories: list[str]
    keywords: list[str]
    readme: str | None
    repository: str | None
    homepage: str | None
    documentation: str | None
    edition: str
    links: str | None
    default_run: str | None
    rust_version: str | None
    workspace_root: Path | None = field(default=None)

    def to_dict(self) -> dict[str, Any]:
        """Return the ``packages[0]`` subset of ``cargo metadata`` as plain JSON data.

        ``id`` and ``targets`` are not included.
        """
        return {
            "name": self.name,
            "version": self.version,
            "license": self.license,
            "license_file": self.license_file,
            "description": self.description,
            "source": None,
            "dependencies": [d.to_dict() for d in self.dependencies],
            "features": self.features,
            "manifest_path": str(self.manifest_path),
            "metadata": _jsonable(self.metadata),
            "publish": self.publish,
            "authors": self.authors,
            "categories": self.categories,
            "keywords": self.keywords,
            "readme": self.readme,
            "repository": self.repository,
            "homepage": self.homepage,
            "documentation": self.documentation,
            "edition": self.edition,
            "links": self.links,
            "default_run": self.default_run,
            "rust_version": self.rust_version,
        }


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    if isinstance(value, datetime.datetime):
        return value.isoformat().replace("+00:00", "Z")
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    return value


def _manifest_file(path: str | os.PathLike[str]) -> Path:
    p = normalize_path(path)
    return p / "Cargo.toml" if p.is_dir() else p


def find_workspace_root(path: str | os.PathLike[str]) -> Path | None:
    """Return the workspace root manifest that governs ``path``, or None when standalone."""
    manifest = _manifest_file(path)
    ws = find_workspace(manifest, load_toml(manifest))
    return None if ws is None or ws.excluded else ws.manifest_path


# ---------------------------------------------------------------- helpers


def _table(doc: Table, key: str, where: str) -> Table:
    value = doc.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ManifestError(f"`{where}{key}` must be a table")
    return value


def _dep_section(doc: Table, hyphen: str, underscore: str, where: str) -> Table:
    """Return a dependency table; the hyphenated spelling wins over the legacy one."""
    if hyphen in doc:
        return _table(doc, hyphen, where)
    return _table(doc, underscore, where)


def _str_list(value: Any, what: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ManifestError(f"`{what}` must be an array of strings")
    return list(value)


def _opt_str(value: Any, what: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ManifestError(f"`{what}` must be a string")
    return value


def _bool(value: Any, what: str) -> bool:
    if not isinstance(value, bool):
        raise ManifestError(f"`{what}` must be a boolean")
    return value


def _check_name(name: str, what: str) -> None:
    if not name or not all(ch.isalnum() or ch in "_-" for ch in name):
        raise ManifestError(f"invalid {what} name `{name}`: characters must be letters, numbers, `-` or `_`")


# ---------------------------------------------------------------- dependencies


def _pick(spec: Table, hyphen: str, underscore: str) -> Any:
    return spec[hyphen] if hyphen in spec else spec.get(underscore)


def _parse_dependency(
    key: str,
    raw: Any,
    *,
    manifest_dir: Path,
    ws: Workspace | None,
    kind: str | None,
    target: str | None,
) -> Dependency:
    _check_name(key, "dependency")
    spec: Table = {"version": raw} if isinstance(raw, str) else raw
    if not isinstance(spec, dict):
        raise ManifestError(f"dependency `{key}` must be a version string or a table")
    base_dir = manifest_dir
    features: list[str] = []
    optional: bool
    default_features: bool
    if "workspace" in spec:
        if spec["workspace"] is not True:
            raise ManifestError(f"dependency `{key}`: `workspace` cannot be false")
        if ws is None or key not in ws.dependencies:
            raise ManifestError(f"error inheriting `{key}` from workspace root manifest's `workspace.dependencies.{key}`")
        ws.used = True
        inherited = ws.dependencies[key]
        wspec: Table = {"version": inherited} if isinstance(inherited, str) else inherited
        if not isinstance(wspec, dict) or "workspace" in wspec:
            raise ManifestError(f"workspace dependency `{key}` must not itself use `workspace = true`")
        if wspec.get("optional") is True:
            raise ManifestError(f"{key} is optional, but workspace dependencies cannot be optional")
        base_dir = ws.root_dir
        features = _str_list(wspec.get("features", []), f"workspace.dependencies.{key}.features")
        features += _str_list(spec.get("features", []), f"{key}.features")
        optional = _bool(spec.get("optional", False), f"{key}.optional")
        ws_df = _pick(wspec, "default-features", "default_features")
        member_df = _pick(spec, "default-features", "default_features")
        default_features = (True if ws_df is None else _bool(ws_df, f"{key}.default-features")) or (
            member_df is not None and _bool(member_df, f"{key}.default-features")
        )
        spec = wspec
    else:
        features = _str_list(spec.get("features", []), f"{key}.features")
        optional = _bool(spec.get("optional", False), f"{key}.optional")
        df = _pick(spec, "default-features", "default_features")
        default_features = True if df is None else _bool(df, f"{key}.default-features")

    if optional and kind == "dev":
        raise ManifestError(f"dev-dependencies are not allowed to be optional: `{key}`")

    version = _opt_str(spec.get("version"), f"{key}.version")
    path = _opt_str(spec.get("path"), f"{key}.path")
    git = _opt_str(spec.get("git"), f"{key}.git")
    package = _opt_str(spec.get("package"), f"{key}.package")
    registry_name = _opt_str(spec.get("registry"), f"{key}.registry")
    registry_index = _opt_str(spec.get("registry-index"), f"{key}.registry-index")
    if version is None and path is None and git is None:
        raise ManifestError(
            f"dependency ({key}) specified without providing a local path, Git repository, version, or workspace dependency to use"
        )
    if git is not None and path is not None:
        raise ManifestError(f"dependency ({key}) specification is ambiguous. Only one of `git` or `path` is allowed.")
    if registry_name is not None and registry_index is not None:
        raise ManifestError(f"dependency ({key}) specification is ambiguous. Only one of `registry` or `registry-index` is allowed.")
    refs = [(k, _opt_str(spec.get(k), f"{key}.{k}")) for k in ("branch", "tag", "rev")]
    refs = [(k, v) for k, v in refs if v is not None]
    if len(refs) > 1:
        raise ManifestError(f"dependency ({key}) specification is ambiguous. Only one of `branch`, `tag` or `rev` is allowed.")

    req = _semver.normalize_req(version) if version is not None else "*"
    source: str | None
    registry: str | None = None
    out_path: str | None = None
    if git is not None:
        if "://" not in git:
            raise ManifestError(f"invalid url `{git}` for dependency `{key}`")
        source = "git+" + _registry.normalize_index_url(git)
        if refs:
            source += f"?{refs[0][0]}={refs[0][1]}"
    elif path is not None:
        source = None
        out_path = str(normalize_path(base_dir / path))
    else:
        if registry_index is not None:
            registry = _registry.normalize_index_url(registry_index)
        elif registry_name is not None:
            registry = _registry.registry_index(registry_name, manifest_dir)
        if registry is None:
            source = "registry+" + _registry.CRATES_IO_INDEX
        elif registry.startswith("sparse+"):
            source = registry
        else:
            source = "registry+" + registry
    if package is not None:
        _check_name(package, "package")
    return Dependency(
        name=package if package is not None else key,
        source=source,
        req=req,
        kind=kind,
        rename=key if package is not None else None,
        optional=optional,
        uses_default_features=default_features,
        features=tuple(features),
        target=target,
        registry=registry,
        path=out_path,
    )


def _collect_dependencies(
    doc: Table, manifest_dir: Path, ws: Workspace | None
) -> tuple[list[Dependency], list[str]]:
    """Return every dependency in cargo's order, plus the keys of the optional ones."""
    deps: list[Dependency] = []
    optional_keys: list[str] = []

    def add(section: Table, kind: str | None, target: str | None) -> None:
        for key in sorted(section):
            dep = _parse_dependency(key, section[key], manifest_dir=manifest_dir, ws=ws, kind=kind, target=target)
            deps.append(dep)
            if dep.optional and key not in optional_keys:
                optional_keys.append(key)

    add(_dep_section(doc, "dependencies", "dependencies", ""), None, None)
    add(_dep_section(doc, "dev-dependencies", "dev_dependencies", ""), "dev", None)
    add(_dep_section(doc, "build-dependencies", "build_dependencies", ""), "build", None)
    targets = _table(doc, "target", "")
    for spec in sorted(targets):
        normalized = normalize_target(spec)
        section = targets[spec]
        if not isinstance(section, dict):
            raise ManifestError(f"`target.{spec}` must be a table")
        add(_dep_section(section, "dependencies", "dependencies", f"target.{spec}."), None, normalized)
        add(_dep_section(section, "build-dependencies", "build_dependencies", f"target.{spec}."), "build", normalized)
        add(_dep_section(section, "dev-dependencies", "dev_dependencies", f"target.{spec}."), "dev", normalized)
    return deps, optional_keys


def _features(doc: Table, optional_keys: list[str]) -> dict[str, list[str]]:
    declared = _table(doc, "features", "")
    features: dict[str, list[str]] = {}
    for name, values in declared.items():
        features[name] = _str_list(values, f"features.{name}")
    referenced = {v[4:] for values in features.values() for v in values if v.startswith("dep:")}
    for key in optional_keys:
        if key not in referenced and key not in features:
            features[key] = [f"dep:{key}"]
    return dict(sorted(features.items()))


# ---------------------------------------------------------------- package fields


def _rel_to_package(ws: Workspace, manifest_dir: Path, value: str) -> str:
    return os.path.relpath(ws.root_dir / value, manifest_dir)


def _resolve_field(
    pkg: Table, name: str, ws: Workspace | None
) -> tuple[Any, bool]:
    """Return (value, inherited) for a package field, following ``workspace = true``."""
    value = pkg.get(name)
    if isinstance(value, dict) and "workspace" in value:
        if value["workspace"] is not True:
            raise ManifestError(f"`package.{name}`: `workspace` cannot be false")
        if ws is None:
            raise ManifestError(f"error inheriting `{name}` from workspace root manifest: no workspace root found")
        if name not in ws.package:
            raise ManifestError(f"error inheriting `{name}` from workspace root manifest's `workspace.package.{name}`")
        ws.used = True
        return ws.package[name], True
    return value, False


def _detect_readme(manifest_dir: Path) -> str | None:
    for candidate in ("README.md", "README.txt", "README"):
        if (manifest_dir / candidate).is_file():
            return candidate
    return None


def read_manifest(path: str | os.PathLike[str]) -> Package:
    """Read the manifest at ``path`` (a Cargo.toml file or its directory)."""
    manifest = _manifest_file(path)
    doc = load_toml(manifest)
    pkg = doc.get("package")
    if not isinstance(pkg, dict):
        raise ManifestError(f"{manifest} has no [package] table (virtual manifests have no package to report)")
    manifest_dir = manifest.parent
    ws = find_workspace(manifest, doc)

    for name in pkg:
        value = pkg[name]
        if isinstance(value, dict) and value.get("workspace") is not None and name not in _INHERITABLE and name != "metadata":
            raise ManifestError(f"`package.{name}` cannot inherit from the workspace")

    def get(name: str) -> Any:
        return _resolve_field(pkg, name, ws)

    pkg_name = pkg.get("name")
    if not isinstance(pkg_name, str) or not pkg_name:
        raise ManifestError("`package.name` is required and must be a string")
    _check_name(pkg_name, "package")

    version_raw, _ = get("version")
    if version_raw is None:
        version = "0.0.0"
    else:
        if not isinstance(version_raw, str):
            raise ManifestError("`package.version` must be a string")
        version = _semver.normalize_version(version_raw)

    publish_raw, _ = get("publish")
    publish: list[str] | None
    if publish_raw is None:
        publish = [] if version_raw is None else None
    elif isinstance(publish_raw, bool):
        if publish_raw and version_raw is None:
            raise ManifestError("`package.publish` requires `package.version` be specified")
        publish = None if publish_raw else []
    else:
        publish = _str_list(publish_raw, "package.publish")

    def opt_string(name: str) -> str | None:
        value, _ = get(name)
        return _opt_str(value, f"package.{name}")

    def string_list(name: str) -> list[str]:
        value, _ = get(name)
        return [] if value is None else _str_list(value, f"package.{name}")

    license_file_raw, license_inherited = get("license-file")
    license_file = _opt_str(license_file_raw, "package.license-file")
    if license_file is not None and license_inherited and ws is not None:
        license_file = _rel_to_package(ws, manifest_dir, license_file)

    readme_raw, readme_inherited = get("readme")
    readme: str | None
    if readme_raw is None:
        readme = _detect_readme(manifest_dir)
    elif isinstance(readme_raw, bool):
        readme = "README.md" if readme_raw else None
    elif isinstance(readme_raw, str):
        readme = _rel_to_package(ws, manifest_dir, readme_raw) if readme_inherited and ws is not None else readme_raw
    else:
        raise ManifestError("`package.readme` must be a string or a boolean")

    edition_raw, _ = get("edition")
    edition = "2015" if edition_raw is None else _opt_str(edition_raw, "package.edition")
    assert edition is not None

    rust_version = opt_string("rust-version")
    if rust_version is not None:
        parts = rust_version.split(".")
        if not 1 <= len(parts) <= 3 or not all(p.isascii() and p.isdigit() for p in parts):
            raise ManifestError(f"invalid `package.rust-version` `{rust_version}`")

    deps, optional_keys = _collect_dependencies(doc, manifest_dir, ws)

    return Package(
        name=pkg_name,
        version=version,
        license=opt_string("license"),
        license_file=license_file,
        description=opt_string("description"),
        dependencies=deps,
        features=_features(doc, optional_keys),
        manifest_path=manifest,
        metadata=pkg.get("metadata"),
        publish=publish,
        authors=string_list("authors"),
        categories=string_list("categories"),
        keywords=string_list("keywords"),
        readme=readme,
        repository=opt_string("repository"),
        homepage=opt_string("homepage"),
        documentation=opt_string("documentation"),
        edition=edition,
        links=_opt_str(pkg.get("links"), "package.links"),
        default_run=_opt_str(pkg.get("default-run"), "package.default-run"),
        rust_version=rust_version,
        workspace_root=None if ws is None or (ws.excluded and not ws.used) else ws.manifest_path,
    )
