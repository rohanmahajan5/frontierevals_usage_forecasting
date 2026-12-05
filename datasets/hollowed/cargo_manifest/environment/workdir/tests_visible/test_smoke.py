"""Smoke test: the public API is importable. Not the grading tests."""


def test_import_0():
    from cargo_manifest import ManifestError, Dependency, Package, find_workspace_root, read_manifest  # noqa: F401


def test_import_1():
    from cargo_manifest._cfg import normalize_target  # noqa: F401


def test_import_2():
    from cargo_manifest._globs import expand, matches  # noqa: F401


def test_import_3():
    from cargo_manifest._semver import normalize_req, normalize_version  # noqa: F401


def test_import_4():
    from cargo_manifest.cli import main  # noqa: F401
