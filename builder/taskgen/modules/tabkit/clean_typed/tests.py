import copy
from datetime import date

import pytest

from tabkit.clean import CleanResult, clean_table
from tabkit.coerce import TypedTable


def do_clean(columns, rows, key=None, fill_forward=()):
    types = {c: "str" for c in columns}
    result = clean_table(TypedTable(columns, rows, types), key=key, fill_forward=fill_forward)
    assert isinstance(result, CleanResult)
    assert isinstance(result.table, TypedTable)
    assert result.table.columns == columns
    assert result.table.types == types
    return result.table.rows, result.dropped_empty, result.filled, result.removed_duplicates


def test_clean_typed_values():
    types = {"n": "float", "s": "str", "d": "date"}
    table = TypedTable(["n", "s", "d"], [[1.0, " a ", date(2024, 1, 1)], [1.0, "a", date(2024, 1, 1)], [2.5, None, None]], types)
    result = clean_table(table)
    assert result.table.rows == [[1.0, "a", date(2024, 1, 1)], [2.5, None, None]]
    assert result.removed_duplicates == 1
    assert result.table.types == types


def test_clean_typed_numeric_equality():
    table = TypedTable(["n"], [[1], [1.0], [2]], {"n": "float"})
    result = clean_table(table)
    assert result.removed_duplicates == 1


def test_clean_result_fields_order():
    t = TypedTable([], [], {})
    r = CleanResult(t, 1, 2, 3)
    assert (r.table, r.dropped_empty, r.filled, r.removed_duplicates) == (t, 1, 2, 3)
@include clean_body.py
