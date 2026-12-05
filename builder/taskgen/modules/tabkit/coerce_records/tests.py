@include coerce_core_tests.py
from datetime import date

from tabkit.coerce import coerce_records


def coerce_cols(columns, rows):
    records = [dict(zip(columns, row)) for row in rows]
    coerced, types = coerce_records(records)
    assert isinstance(coerced, list) and isinstance(types, dict)
    out_columns = list(types)
    for record in coerced:
        assert list(record) == out_columns
    return out_columns, [[record[c] for c in out_columns] for record in coerced], types


def test_coerce_records_union_of_keys():
    coerced, types = coerce_records([{"a": "1"}, {"b": "x", "a": "2"}])
    assert coerced == [{"a": 1, "b": None}, {"a": 2, "b": "x"}]
    assert list(coerced[0]) == ["a", "b"]
    assert types == {"a": "int", "b": "str"}
    assert list(types) == ["a", "b"]


def test_coerce_records_empty():
    assert coerce_records([]) == ([], {})
@include coerce_columns_body.py
