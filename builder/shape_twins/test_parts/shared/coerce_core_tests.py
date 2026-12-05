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
