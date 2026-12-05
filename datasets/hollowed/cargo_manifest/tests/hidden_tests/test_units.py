"""Unit tests for the parsers and helpers, with hand-written expectations."""

from __future__ import annotations

from pathlib import Path

import pytest

from cargo_manifest import ManifestError, find_workspace_root, read_manifest
from cargo_manifest._cfg import normalize_target
from cargo_manifest._globs import expand, matches
from cargo_manifest._semver import normalize_req, normalize_version


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1.2", "^1.2"),
        ("1", "^1"),
        ("*", "*"),
        ("x", "*"),
        ("=1.2", "=1.2"),
        (">= 1, < 2", ">=1, <2"),
        ("1.2.*", "1.2.*"),
        ("1.x", "1.*"),
        ("=1.*", "=1"),
        ("^1.2.3-alpha.1+build", "^1.2.3-alpha.1"),
        ("  1.0 ", "^1.0"),
    ],
)
def test_req_normalization(text: str, expected: str) -> None:
    assert normalize_req(text) == expected


@pytest.mark.parametrize("text", ["", " ", "v1", "1.2.3.4", "01.2", "*, 1", "1,", "1.*.3", "1 2", "~*", "1.2.3-", "99999999999999999999"])
def test_req_rejections(text: str) -> None:
    with pytest.raises(ManifestError):
        normalize_req(text)


def test_version_normalization() -> None:
    assert normalize_version("1.2.3-rc.1+b.2") == "1.2.3-rc.1+b.2"
    for bad in ("1.2", "1.2.3.4", "v1.2.3", "1.2.3-", "1.02.3"):
        with pytest.raises(ManifestError):
            normalize_version(bad)


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        ("cfg( unix )", "cfg(unix)"),
        ("cfg(any(a,b,))", "cfg(any(a, b))"),
        ('cfg(target_os="linux")', 'cfg(target_os = "linux")'),
        ("cfg(not( all() ))", "cfg(not(all()))"),
        ("x86_64-unknown-linux-gnu", "x86_64-unknown-linux-gnu"),
    ],
)
def test_target_normalization(spec: str, expected: str) -> None:
    assert normalize_target(spec) == expected


@pytest.mark.parametrize("spec", ["cfg()", "cfg(unix", "cfg(not(a,b))", "cfg(all)", "a b", "cfg(a=b)"])
def test_target_rejections(spec: str) -> None:
    with pytest.raises(ManifestError):
        normalize_target(spec)


def test_glob_matching(tmp_path: Path) -> None:
    root = tmp_path
    assert matches(root, "crates/*", root / "crates" / "a")
    assert not matches(root, "crates/*", root / "crates" / "a" / "b")
    assert matches(root, "crates/**", root / "crates" / "a" / "b")
    assert matches(root, "crates/**", root / "crates")
    assert matches(root, "m?", root / "m1")
    assert not matches(root, "m?", root / "m12")
    assert matches(root, "n[12]", root / "n2")
    assert not matches(root, "n[12]", root / "n3")
    assert matches(root, "./a/", root / "a")
    assert matches(root, "*", root / ".hidden")
    assert matches(root / "ws", "../a", root / "a")


def test_glob_expand(tmp_path: Path) -> None:
    for name in ("crates/a", "crates/b/c", "other"):
        (tmp_path / name).mkdir(parents=True)
    assert sorted(p.relative_to(tmp_path).as_posix() for p in expand(tmp_path, "crates/*")) == ["crates/a", "crates/b"]
    assert sorted(p.relative_to(tmp_path).as_posix() for p in expand(tmp_path, "crates/**")) == [
        "crates",
        "crates/a",
        "crates/b",
        "crates/b/c",
    ]
    assert list(expand(tmp_path, "other")) == [tmp_path / "other"]
    assert list(expand(tmp_path, "missing/*")) == []


def _write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_directory_argument_and_missing_file(tmp_path: Path) -> None:
    _write(tmp_path, "Cargo.toml", '[package]\nname = "p"\nversion = "1.0.0"\n')
    assert read_manifest(tmp_path).name == "p"
    with pytest.raises(ManifestError, match="not found"):
        read_manifest(tmp_path / "nope" / "Cargo.toml")


def test_virtual_manifest_has_no_package(tmp_path: Path) -> None:
    _write(tmp_path, "Cargo.toml", '[workspace]\nmembers = ["a"]\n')
    with pytest.raises(ManifestError, match="no \\[package\\]"):
        read_manifest(tmp_path)


def test_malformed_toml_is_a_manifest_error(tmp_path: Path) -> None:
    _write(tmp_path, "Cargo.toml", "[package\n")
    with pytest.raises(ManifestError):
        read_manifest(tmp_path)


def test_to_dict_shape_and_key_order(tmp_path: Path) -> None:
    _write(tmp_path, "Cargo.toml", '[package]\nname = "p"\nversion = "1.0.0"\n[dependencies]\nx = { path = "x" }\n')
    data = read_manifest(tmp_path).to_dict()
    assert list(data) == [
        "name", "version", "license", "license_file", "description", "source", "dependencies", "features",
        "manifest_path", "metadata", "publish", "authors", "categories", "keywords", "readme", "repository",
        "homepage", "documentation", "edition", "links", "default_run", "rust_version",
    ]  # fmt: skip
    dep = data["dependencies"][0]
    assert list(dep) == [
        "name", "source", "req", "kind", "rename", "optional", "uses_default_features", "features", "target",
        "registry", "path",
    ]  # fmt: skip
    assert dep["req"] == "*" and dep["source"] is None and dep["path"] == str(tmp_path / "x")


def test_metadata_datetimes_become_strings(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "Cargo.toml",
        '[package]\nname = "p"\nversion = "1.0.0"\n[package.metadata]\nwhen = 1979-05-27T07:32:00Z\nday = 1979-05-27\n',
    )
    assert read_manifest(tmp_path).to_dict()["metadata"] == {"when": "1979-05-27T07:32:00Z", "day": "1979-05-27"}


def test_path_dependency_makes_member_transitively(tmp_path: Path) -> None:
    _write(tmp_path, "Cargo.toml", '[package]\nname = "r"\nversion = "1.0.0"\n[workspace]\n[dependencies]\na = { path = "a" }\n')
    _write(tmp_path, "a/Cargo.toml", '[package]\nname = "a"\nversion = "1.0.0"\n[dependencies]\nb = { path = "../b" }\n')
    _write(tmp_path, "b/Cargo.toml", '[package]\nname = "b"\nversion = "1.0.0"\n')
    _write(tmp_path, "stray/Cargo.toml", '[package]\nname = "stray"\nversion = "1.0.0"\n')
    assert find_workspace_root(tmp_path / "b") == tmp_path / "Cargo.toml"
    with pytest.raises(ManifestError, match="believes it's in a workspace"):
        find_workspace_root(tmp_path / "stray")


def test_workspace_dependency_with_path_is_relative_to_the_root(tmp_path: Path) -> None:
    _write(tmp_path, "Cargo.toml", '[workspace]\nmembers = ["m", "libs/l"]\n[workspace.dependencies]\nl = { path = "libs/l" }\n')
    _write(tmp_path, "libs/l/Cargo.toml", '[package]\nname = "l"\nversion = "0.3.0"\n')
    _write(tmp_path, "m/Cargo.toml", '[package]\nname = "m"\nversion = "1.0.0"\n[dependencies]\nl = { workspace = true }\n')
    dep = read_manifest(tmp_path / "m").dependencies[0]
    assert dep.path == str(tmp_path / "libs" / "l")
    assert dep.req == "*"


def test_registry_from_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CARGO_REGISTRIES_MY_REG_INDEX", "https://Example.com")
    _write(tmp_path, "Cargo.toml", '[package]\nname = "p"\nversion = "1.0.0"\n[dependencies]\nx = { version = "1", registry = "my-reg" }\n')
    dep = read_manifest(tmp_path).dependencies[0]
    assert dep.registry == "https://example.com/"
    assert dep.source == "registry+https://example.com/"
