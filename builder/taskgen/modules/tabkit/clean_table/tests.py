import copy

import pytest

from tabkit.clean import CleanResult, clean_table
from tabkit.reader import Table


def do_clean(columns, rows, key=None, fill_forward=()):
    result = clean_table(Table(columns, rows), key=key, fill_forward=fill_forward)
    assert isinstance(result, CleanResult)
    assert isinstance(result.table, Table)
    assert result.table.columns == columns
    return result.table.rows, result.dropped_empty, result.filled, result.removed_duplicates


def test_clean_strings_compare_as_text():
    result = clean_table(Table(["n"], [["1"], ["1.0"], [" 1 "]]))
    assert result.table.rows == [["1"], ["1.0"]]
    assert result.removed_duplicates == 1


def test_clean_result_fields_order():
    t = Table([], [])
    r = CleanResult(t, 1, 2, 3)
    assert (r.table, r.dropped_empty, r.filled, r.removed_duplicates) == (t, 1, 2, 3)
@include clean_body.py
