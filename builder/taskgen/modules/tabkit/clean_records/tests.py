import copy

import pytest

from tabkit.clean import CleanResult, clean_records


def do_clean(columns, rows, key=None, fill_forward=()):
    records = [dict(zip(columns, row)) for row in rows]
    result = clean_records(records, key=key, fill_forward=fill_forward)
    assert isinstance(result, CleanResult)
    for record in result.records:
        assert list(record) == columns
    out = [[record[c] for c in columns] for record in result.records]
    return out, result.dropped_empty, result.filled, result.removed_duplicates


def test_clean_records_union_and_non_strings():
    result = clean_records([{"a": " x ", "n": 1}, {"b": "y", "n": 2.5}, {"a": "x", "n": 1}])
    assert result.records == [{"a": "x", "n": 1, "b": None}, {"a": None, "n": 2.5, "b": "y"}]
    assert result.removed_duplicates == 1


def test_clean_result_fields_order():
    r = CleanResult([], 1, 2, 3)
    assert (r.records, r.dropped_empty, r.filled, r.removed_duplicates) == ([], 1, 2, 3)
@include clean_body.py
