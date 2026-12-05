"""Normalisation of semver versions and Cargo version requirements.

Mirrors the parser and ``Display`` implementation of the Rust ``semver`` 1.x
crate, which is what ``cargo metadata`` uses to print a requirement.
"""

from __future__ import annotations

from .errors import ManifestError

_U64_MAX = 2**64 - 1
_IDENT_CHARS = frozenset("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-")
_OPS = ("=", ">=", ">", "<=", "<", "~", "^")
_WILDCARDS = "*xX"


def _number(text: str, what: str) -> tuple[int, str]:
    if not text:
        raise ManifestError(f"unexpected end of input while parsing {what} version number")
    end = 0
    while end < len(text) and text[end] in "0123456789":
        end += 1
    if end == 0:
        raise ManifestError(f"unexpected character {text[0]!r} while parsing {what} version number")
    digits = text[:end]
    if len(digits) > 1 and digits[0] == "0":
        raise ManifestError(f"invalid leading zero in {what} version number")
    value = int(digits)
    if value > _U64_MAX:
        raise ManifestError(f"value of {what} version number exceeds u64::MAX")
    return value, text[end:]


def _identifiers(text: str, what: str, *, numeric_check: bool) -> tuple[str, str]:
    """Parse dot-separated identifiers, returning them and the remaining text."""
    end = 0
    while end < len(text) and text[end] in _IDENT_CHARS | {"."}:
        end += 1
    body = text[:end]
    if not body:
        raise ManifestError(f"empty identifier segment in {what}")
    for part in body.split("."):
        if not part:
            raise ManifestError(f"empty identifier segment in {what}")
        if numeric_check and part.isdigit() and len(part) > 1 and part[0] == "0":
            raise ManifestError(f"invalid leading zero in {what}")
    return body, text[end:]


def _take_pre_build(text: str) -> tuple[str, str, str]:
    """Consume optional ``-pre`` and ``+build``; return (pre, build, rest)."""
    pre = ""
    build = ""
    if text.startswith("-"):
        pre, text = _identifiers(text[1:], "pre-release identifier", numeric_check=True)
    if text.startswith("+"):
        build, text = _identifiers(text[1:], "build metadata", numeric_check=False)
    return pre, build, text


def normalize_version(text: str) -> str:
    """Validate a full ``major.minor.patch[-pre][+build]`` version and re-print it."""
    major, rest = _number(text, "major")
    if not rest.startswith("."):
        raise ManifestError(_after("major", rest))
    minor, rest = _number(rest[1:], "minor")
    if not rest.startswith("."):
        raise ManifestError(_after("minor", rest))
    patch, rest = _number(rest[1:], "patch")
    pre, build, rest = _take_pre_build(rest)
    if rest:
        raise ManifestError(f"unexpected character {rest[0]!r} after patch version number")
    out = f"{major}.{minor}.{patch}"
    if pre:
        out += f"-{pre}"
    if build:
        out += f"+{build}"
    return out


def _after(what: str, rest: str) -> str:
    if not rest:
        return f"unexpected end of input while parsing {'minor' if what == 'major' else 'patch'} version number"
    return f"unexpected character {rest[0]!r} after {what} version number"


def _comparator(text: str) -> tuple[str, str]:
    op = "^"
    default_op = True
    for candidate in _OPS:
        if text.startswith(candidate):
            # ">=" and "<=" are listed before ">" and "<" so the longest wins.
            op = candidate
            default_op = False
            text = text[len(candidate) :]
            break
    text = text.lstrip(" ")
    major, text = _number(text, "major")
    minor: int | None = None
    patch: int | None = None
    pre = ""
    has_wildcard = False
    pos = "major"
    if text.startswith("."):
        pos = "minor"
        text = text[1:]
        if text[:1] and text[0] in _WILDCARDS:
            has_wildcard = True
            text = text[1:]
            if default_op:
                op = "*"
        else:
            minor, text = _number(text, "minor")
            if text.startswith("."):
                pos = "patch"
                text = text[1:]
                if text[:1] and text[0] in _WILDCARDS:
                    has_wildcard = True
                    text = text[1:]
                    if default_op:
                        op = "*"
                else:
                    patch, text = _number(text, "patch")
    if has_wildcard and text.startswith("."):
        raise ManifestError("unexpected character after wildcard in version req")
    if patch is not None:
        pre, _build, text = _take_pre_build(text)
    text = text.lstrip(" ")
    if text and not text.startswith(","):
        raise ManifestError(f"expected comma after {pos} version number, found {text[0]!r}")
    if op == "*":
        body = f"{major}.*" if minor is None else f"{major}.{minor}.*"
        return body, text
    out = op + str(major)
    if minor is not None:
        out += f".{minor}"
        if patch is not None:
            out += f".{patch}"
            if pre:
                out += f"-{pre}"
    return out, text


def normalize_req(text: str) -> str:
    """Return the string ``cargo metadata`` prints for a dependency requirement."""
    rest = text.lstrip(" ")
    if rest[:1] and rest[0] in _WILDCARDS:
        after = rest[1:].lstrip(" ")
        if not after:
            return "*"
        if after.startswith(","):
            raise ManifestError(f"wildcard req ({rest[0]}) must be the only comparator in the version req")
        raise ManifestError("unexpected character after wildcard in version req")
    parts: list[str] = []
    while True:
        part, rest = _comparator(rest)
        parts.append(part)
        if not rest:
            break
        rest = rest[1:].lstrip(" ")  # drop the comma
    return ", ".join(parts)
