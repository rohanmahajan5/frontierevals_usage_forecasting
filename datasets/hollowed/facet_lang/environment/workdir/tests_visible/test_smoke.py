"""Smoke test: the public API is importable. Not the grading tests."""


def test_import_0():
    from facet_lang import canonize, FacetError, __version__  # noqa: F401


def test_import_1():
    from facet_lang.errors import FacetError  # noqa: F401


def test_import_2():
    from facet_lang.lenses import choose, shuffle  # noqa: F401
