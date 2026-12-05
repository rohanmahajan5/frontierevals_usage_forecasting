"""Smoke test: the public API is importable. Not the grading tests."""


def test_import_0():
    from toon_format import Delimiter, decode, dump, dumps, encode, load, loads, ToonDecodeError, __toon_spec__, __version__, __all__  # noqa: F401


def test_import_1():
    from toon_format.pydantic import ToonPydanticModel  # noqa: F401
