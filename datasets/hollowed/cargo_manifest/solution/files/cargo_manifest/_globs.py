"""Directory glob matching for ``workspace.members`` and ``workspace.exclude``.

Patterns follow the Rust ``glob`` crate as cargo uses it: patterns are joined
to the workspace root, ``*``, ``?`` and ``[...]`` work inside one path
component, ``**`` matches any number of directories (including none), and a
leading dot is not special.
"""

from __future__ import annotations

import fnmatch
import os
from collections.abc import Iterator
from pathlib import Path


def _pattern_parts(root: Path, pattern: str) -> list[tuple[str, bool]]:
    """Return components as (text, is_literal), root components literal."""
    parts: list[tuple[str, bool]] = [(p, True) for p in root.parts]
    for comp in pattern.replace("\\", "/").split("/"):
        if comp in ("", "."):
            continue
        if comp == "..":
            if parts and parts[-1][1] and len(parts) > 1:
                parts.pop()
            else:
                parts.append((comp, False))
            continue
        parts.append((comp, False))
    return parts


def _match(pat: list[tuple[str, bool]], path: tuple[str, ...]) -> bool:
    if not pat:
        return not path
    text, literal = pat[0]
    if not literal and text == "**":
        return _match(pat[1:], path) or (bool(path) and _match(pat, path[1:]))
    if not path:
        return False
    if literal:
        ok = text == path[0]
    else:
        ok = fnmatch.fnmatchcase(path[0], text)
    return ok and _match(pat[1:], path[1:])


def matches(root: Path, pattern: str, directory: Path) -> bool:
    """True when ``directory`` is matched by ``pattern`` taken relative to ``root``."""
    return _match(_pattern_parts(root, pattern), directory.parts)


def expand(root: Path, pattern: str) -> Iterator[Path]:
    """Yield existing directories matched by ``pattern`` relative to ``root``."""
    parts = _pattern_parts(root, pattern)
    literal_prefix = 0
    while literal_prefix < len(parts) and parts[literal_prefix][1]:
        literal_prefix += 1
    base = Path(*[p for p, _ in parts[:literal_prefix]])
    yield from _walk(base, parts[literal_prefix:])


def _walk(base: Path, rest: list[tuple[str, bool]]) -> Iterator[Path]:
    if not rest:
        if base.is_dir():
            yield base
        return
    text, _ = rest[0]
    if text == "**":
        yield from _walk(base, rest[1:])
        for child in _subdirs(base):
            yield from _walk(child, rest)
        return
    if text == "..":
        yield from _walk(base.parent, rest[1:])
        return
    if not any(c in text for c in "*?["):
        yield from _walk(base / text, rest[1:])
        return
    for child in _subdirs(base):
        if fnmatch.fnmatchcase(child.name, text):
            yield from _walk(child, rest[1:])


def _subdirs(base: Path) -> list[Path]:
    try:
        with os.scandir(base) as it:
            return sorted(Path(e.path) for e in it if e.is_dir(follow_symlinks=False))
    except OSError:
        return []
