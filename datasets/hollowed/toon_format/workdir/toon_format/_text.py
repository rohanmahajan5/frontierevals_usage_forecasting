"""Lexical rules shared by the encoder and the decoder.

Quoting (§7.2), key encoding (§7.3), escaping (§7.1), and the number grammars
of §2 and §4 live here so that both directions agree on them.
"""

from __future__ import annotations

import re
from decimal import Decimal

__all__ = [
    "COMMA",
    "DELIMITERS",
    "PIPE",
    "TAB",
    "encode_key",
    "encode_string",
    "format_decimal",
    "format_float",
    "is_number_token",
    "quote",
]

COMMA = ","
TAB = "\t"
PIPE = "|"
DELIMITERS = (COMMA, TAB, PIPE)




def is_number_token(token: str) -> bool:
    """Return whether an unquoted token decodes as a number (§4)."""
    raise NotImplementedError


def _escape_char(match: re.Match[str]) -> str:
    raise NotImplementedError


def quote(value: str) -> str:
    """Return ``value`` as a quoted token, escaped per §7.1."""
    raise NotImplementedError


def _needs_quotes(value: str, delimiter: str) -> bool:
    raise NotImplementedError


def encode_string(value: str, delimiter: str) -> str:
    """Encode a string value, quoting it only when §7.2 requires it."""
    raise NotImplementedError


def encode_key(key: str) -> str:
    """Encode an object key, entry key, or field name (§7.3)."""
    raise NotImplementedError


def format_decimal(value: Decimal) -> str:
    """Format a finite decimal in the canonical number form of §2.

    Magnitudes in ``[1e-6, 1e21)`` use plain decimal notation without
    trailing zeros. Other magnitudes use JSON exponent notation with a
    lowercase ``e`` and an explicit exponent sign.
    """
    raise NotImplementedError


def format_float(value: float) -> str:
    """Format a finite float in the canonical number form of §2.

    ``repr`` yields the shortest digit string that round-trips, so the output
    decodes back to the same float. Integral floats of 2**53 and beyond are
    written with their exact digits instead: they decode as ``int``, and the
    shortest digits would not equal the float (``float(2**60) == 2**60`` but
    ``1152921504606847000 != 2**60``).
    """
    raise NotImplementedError
