@include coerce_core_tests.py
from datetime import date

import pytest

from tabkit.coerce import TypedTable, coerce_table
from tabkit.reader import Table


def coerce_cols(columns, rows):
    typed = coerce_table(Table(columns, rows))
    assert isinstance(typed, TypedTable)
    return typed.columns, typed.rows, typed.types


def test_typed_table_shape_and_methods():
    typed = coerce_table(Table(["a", "b"], [["1", "x"], ["2", None]]))
    assert typed.columns == ["a", "b"]
    assert typed.types == {"a": "int", "b": "str"}
    assert typed.records() == [{"a": 1, "b": "x"}, {"a": 2, "b": None}]
    assert typed.column("a") == [1, 2]
    assert len(typed) == 2
    with pytest.raises(KeyError):
        typed.column("nope")


def test_typed_table_fields_order():
    t = TypedTable(["a"], [[1]], {"a": "int"})
    assert (t.columns, t.rows, t.types) == (["a"], [[1]], {"a": "int"})
    assert TypedTable(columns=[], rows=[], types={}).types == {}


def test_coerce_table_no_rows():
    typed = coerce_table(Table(["a", "b"], []))
    assert typed.rows == [] and typed.types == {"a": "empty", "b": "empty"}
@include coerce_columns_body.py
