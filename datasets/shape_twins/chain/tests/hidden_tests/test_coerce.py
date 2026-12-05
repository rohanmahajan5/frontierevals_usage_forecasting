from datetime import date

import pytest

from tabkit.coerce import coerce_value, infer_type


@pytest.mark.parametrize("raw", [None, "", "  ", "NA", "n/a", "NULL", "None", "-", " na "])
def test_nulls(raw):
    assert coerce_value(raw) is None


@pytest.mark.parametrize("raw,expected", [("true", True), ("YES", True), (" False ", False), ("no", False)])
def test_bools(raw, expected):
    assert coerce_value(raw) is expected


@pytest.mark.parametrize("raw", ["y", "n", "1", "0", "t"])
def test_not_bools(raw):
    assert not isinstance(coerce_value(raw), bool)


@pytest.mark.parametrize("raw,expected", [("42", 42), ("-7", -7), ("+3", 3), ("0", 0), ("1,234", 1234), ("-1,234,567", -1234567), (" 12 ", 12)])
def test_ints(raw, expected):
    value = coerce_value(raw)
    assert type(value) is int and value == expected


@pytest.mark.parametrize("raw", ["007", "0123", "-01", "0,123"])
def test_leading_zero_identifiers(raw):
    assert coerce_value(raw) == raw


@pytest.mark.parametrize("raw", ["1,23", "12,3456", "1,,234"])
def test_bad_grouping_is_string(raw):
    assert coerce_value(raw) == raw


@pytest.mark.parametrize("raw,expected", [("1.5", 1.5), ("1.", 1.0), (".5", 0.5), ("-2.25", -2.25), ("1e3", 1000.0), ("2.5E-2", 0.025), ("1,234.5", 1234.5), ("12.5%", 0.125), ("50%", 0.5), ("-3%", -0.03), ("0.5", 0.5)])
def test_floats(raw, expected):
    value = coerce_value(raw)
    assert type(value) is float and value == pytest.approx(expected)


@pytest.mark.parametrize("raw", ["inf", "nan", "1.2.3", "%", "1e", "$5"])
def test_not_floats(raw):
    assert coerce_value(raw) == raw


@pytest.mark.parametrize("raw,expected", [("2024-02-29", date(2024, 2, 29)), ("12/31/2023", date(2023, 12, 31)), (" 2023-01-05 ", date(2023, 1, 5))])
def test_dates(raw, expected):
    assert coerce_value(raw) == expected


@pytest.mark.parametrize("raw", ["2023-02-29", "2023-13-01", "13/01/2023", "2023-1-5", "1/5/2023"])
def test_invalid_dates_are_strings(raw):
    assert coerce_value(raw) == raw


def test_strings_are_stripped():
    assert coerce_value("  hello world ") == "hello world"


def test_infer_type():
    assert infer_type([]) == "empty"
    assert infer_type([None, None]) == "empty"
    assert infer_type([True, None, False]) == "bool"
    assert infer_type([True, 1]) == "str"
    assert infer_type([1, 2, None]) == "int"
    assert infer_type([1, 2.5]) == "float"
    assert infer_type([1.0]) == "float"
    assert infer_type([date(2020, 1, 1), None]) == "date"
    assert infer_type([date(2020, 1, 1), 1]) == "str"
    assert infer_type(["x", 1]) == "str"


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


def test_coerce_columns_mixed():
    columns = ["id", "price", "zip", "when", "flag", "note", "empty"]
    rows = [
        ["1", "1.5", "02139", "2024-01-02", "yes", "x", None],
        ["2", "2", "10001", "01/03/2024", "no", "12", ""],
        [" 3 ", "NA", "007", " 2024-01-04", "true", " y ", "n/a"],
    ]
    out_columns, out_rows, types = coerce_cols(columns, rows)
    assert out_columns == columns
    assert types == {"id": "int", "price": "float", "zip": "str", "when": "date", "flag": "bool", "note": "str", "empty": "empty"}
    assert list(types) == columns
    assert out_rows == [
        [1, 1.5, "02139", date(2024, 1, 2), True, "x", None],
        [2, 2.0, "10001", date(2024, 1, 3), False, "12", None],
        [3, None, "007", date(2024, 1, 4), True, "y", None],
    ]
    assert type(out_rows[1][1]) is float
    assert type(out_rows[0][0]) is int


def test_coerce_columns_str_keeps_original_text():
    out_columns, out_rows, types = coerce_cols(["v"], [["1.50"], [" true "], ["2024-01-01"], ["-"]])
    assert types == {"v": "str"}
    assert out_rows == [["1.50"], ["true"], ["2024-01-01"], [None]]


def test_coerce_columns_percent_and_ints_make_float():
    out_columns, out_rows, types = coerce_cols(["p"], [["50%"], ["2"], ["1,000"]])
    assert types == {"p": "float"}
    assert out_rows == [[0.5], [2.0], [1000.0]]
    assert all(type(r[0]) is float for r in out_rows)


def test_coerce_does_not_mutate_input():
    rows = [["1", " a "]]
    coerce_cols(["n", "s"], rows)
    assert rows == [["1", " a "]]
