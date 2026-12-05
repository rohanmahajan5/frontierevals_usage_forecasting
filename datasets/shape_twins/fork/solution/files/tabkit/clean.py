"""Row cleaning: normalize, drop empty, fill forward, dedupe (unit: clean)."""
from .coerce import TypedTable
import re
from dataclasses import dataclass
from typing import Any

_WHITESPACE = re.compile(r"\s+")


def _clean_value(value):
    if isinstance(value, str):
        value = _WHITESPACE.sub(" ", value).strip()
        return value or None
    return value


def _clean_rows(columns: list, rows: list, key, fill_forward):
    index = {name: i for i, name in enumerate(columns)}
    fill_indexes = [index[name] for name in fill_forward]
    if key is None:
        key_indexes = list(range(len(columns)))
    else:
        key_indexes = [index[name] for name in key]

    cleaned = [[_clean_value(v) for v in row] for row in rows]
    kept = [row for row in cleaned if any(v is not None for v in row)]
    dropped_empty = len(cleaned) - len(kept)

    filled = 0
    for i in fill_indexes:
        last = None
        for row in kept:
            if row[i] is None:
                if last is not None:
                    row[i] = last
                    filled += 1
            else:
                last = row[i]

    seen = set()
    unique = []
    for row in kept:
        row_key = tuple(row[i] for i in key_indexes)
        if row_key in seen:
            continue
        seen.add(row_key)
        unique.append(row)
    removed_duplicates = len(kept) - len(unique)
    return unique, dropped_empty, filled, removed_duplicates


@dataclass
class CleanResult:
    table: TypedTable
    dropped_empty: int
    filled: int
    removed_duplicates: int


def clean_table(table: TypedTable, key=None, fill_forward=()) -> CleanResult:
    unique, dropped_empty, filled, removed = _clean_rows(table.columns, table.rows, key, fill_forward)
    cleaned = TypedTable(list(table.columns), unique, dict(table.types))
    return CleanResult(cleaned, dropped_empty, filled, removed)
