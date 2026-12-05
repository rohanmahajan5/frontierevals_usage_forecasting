"""Lexical rules of ``toon_format._text`` (§2, §4, §7).

Adapted from the toon-format v1.2.0 test suite: the parametrized cases of
``test_encode.py`` (``test_numbers_and_literals``, ``test_string_quoting``,
``test_delimiter_aware_quoting``, ``test_key_quoting``) and ``test_decode.py``
(``test_number_types``), retargeted from ``dumps``/``loads`` to the functions of
``_text`` that produce or recognize those tokens, so this unit is tested on its own.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from toon_format import _text


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1.0, "1"),
        (-0.0, "0"),
        (1.5, "1.5"),
        (0.1 + 0.2, "0.30000000000000004"),
        (1e6, "1000000"),
        (1e16, "10000000000000000"),
        (1.5e20, "150000000000000000000"),
        (1e-6, "0.000001"),
        (2.5e-4, "0.00025"),
        (1e21, "1e+21"),
        (1.25e300, "1.25e+300"),
        (1e-7, "1e-7"),
        (-5e-324, "-5e-324"),
    ],
)
def test_format_float(value: float, expected: str) -> None:
    assert _text.format_float(value) == expected


@pytest.mark.parametrize(
    "value", [1e-7, 1e21, 1.7976931348623157e308, 5e-324, 0.1, 123.456]
)
def test_format_float_round_trips(value: float) -> None:
    assert float(_text.format_float(value)) == value


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("1.50"), "1.5"),
        (Decimal("-0.00"), "0"),
        (
            Decimal("123456789012345678901234567890.5"),
            "1.234567890123456789012345678905e+29",
        ),
        (Decimal("0.1"), "0.1"),
    ],
)
def test_format_decimal(value: Decimal, expected: str) -> None:
    assert _text.format_decimal(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("hello world", "hello world"),
        ("", '""'),
        (" padded", '" padded"'),
        ("tab\t", '"tab\\t"'),
        ("true", '"true"'),
        ("null", '"null"'),
        ("42", '"42"'),
        ("05", '"05"'),
        ("+1", '"+1"'),
        ("1e-6", '"1e-6"'),
        (".5", ".5"),
        ("a:b", '"a:b"'),
        ("a,b", '"a,b"'),
        ("a|b", "a|b"),
        ("[x]", '"[x]"'),
        ("{x}", '"{x}"'),
        ("- item", '"- item"'),
        ("-", '"-"'),
        ("#tag", '"#tag"'),
        ("a#b", "a#b"),
        ('say "hi"', '"say \\"hi\\""'),
        ("back\\slash", '"back\\\\slash"'),
        ("line\nbreak\r", '"line\\nbreak\\r"'),
        ("bell\x07", '"bell\\u0007"'),
        ("\x7f", "\x7f"),
        ("café 🚀", "café 🚀"),
        ("\xa0nbsp", "\xa0nbsp"),
    ],
)
def test_encode_string(value: str, expected: str) -> None:
    assert _text.encode_string(value, ",") == expected


@pytest.mark.parametrize(
    ("value", "delimiter", "expected"),
    [
        ("a|b", "|", '"a|b"'),
        ("c,d", "|", "c,d"),
        ("a|b", "\t", "a|b"),
        ("c,d", "\t", "c,d"),
    ],
)
def test_delimiter_aware_quoting(value: str, delimiter: str, expected: str) -> None:
    assert _text.encode_string(value, delimiter) == expected


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("name", "name"),
        ("_private", "_private"),
        ("user.name", "user.name"),
        ("full name", '"full name"'),
        ("my-key", '"my-key"'),
        ("2x", '"2x"'),
        ("", '""'),
        ("é", '"é"'),
        ("aé", '"aé"'),  # issue #65: ASCII-only pattern, even after the first character
        ("日本", '"日本"'),
    ],
)
def test_encode_key(key: str, expected: str) -> None:
    assert _text.encode_key(key) == expected


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("42", True),
        ("-0", True),
        ("1180591620717411303424", True),
        ("1.5", True),
        ("1e3", True),
        ("-0.0", True),
        ("1e-400", True),
        ("1e-6", True),
        ("05", False),
        ("+1", False),
        (".5", False),
        ("1_000", False),
        ("inf", False),
    ],
)
def test_is_number_token(token: str, expected: bool) -> None:
    assert _text.is_number_token(token) is expected


def test_quote_escapes() -> None:
    assert _text.quote('a"b\\c\n\r\t\x01') == '"a\\"b\\\\c\\n\\r\\t\\u0001"'
