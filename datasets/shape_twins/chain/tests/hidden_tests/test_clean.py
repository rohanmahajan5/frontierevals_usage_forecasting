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


def test_normalize_and_drop_empty():
    rows, dropped, filled, removed = do_clean(["a", "b"], [["  a   b ", "x\t\ty"], ["   ", None], ["p\nq", ""]])
    assert rows == [["a b", "x y"], ["p q", None]]
    assert (dropped, filled, removed) == (1, 0, 0)


def test_fill_forward():
    rows, dropped, filled, removed = do_clean(
        ["g", "v"], [[None, "1"], ["A", "2"], [None, "3"], ["  ", "4"], ["B", None]], fill_forward=["g"]
    )
    assert rows == [[None, "1"], ["A", "2"], ["A", "3"], ["A", "4"], ["B", None]]
    assert (dropped, filled, removed) == (0, 2, 0)


def test_fill_forward_multiple_columns():
    rows, dropped, filled, removed = do_clean(
        ["a", "b", "c"], [["1", "x", "k"], [None, None, "m"], [None, "y", None]], fill_forward=("a", "b")
    )
    assert rows == [["1", "x", "k"], ["1", "x", "m"], ["1", "y", None]]
    assert filled == 3


def test_dedupe_all_columns_after_normalize():
    rows, dropped, filled, removed = do_clean(["a", "b"], [["a", "1"], ["a", "1"], ["a", "2"], [" a ", "1"]])
    assert rows == [["a", "1"], ["a", "2"]]
    assert (dropped, filled, removed) == (0, 0, 2)


def test_dedupe_on_key():
    rows, dropped, filled, removed = do_clean(["id", "v"], [["1", "x"], ["2", "y"], ["1", "z"]], key=["id"])
    assert rows == [["1", "x"], ["2", "y"]]
    assert removed == 1


def test_fill_happens_before_dedupe():
    rows, dropped, filled, removed = do_clean(["k", "v"], [["a", "1"], [None, "1"]], fill_forward=["k"])
    assert rows == [["a", "1"]]
    assert (dropped, filled, removed) == (0, 1, 1)


def test_drop_happens_before_fill():
    rows, dropped, filled, removed = do_clean(["k", "v"], [["a", "1"], [None, None], [None, "2"]], fill_forward=["k"])
    assert rows == [["a", "1"], ["a", "2"]]
    assert (dropped, filled, removed) == (1, 1, 0)


def test_unknown_columns_raise_keyerror():
    with pytest.raises(KeyError):
        do_clean(["a"], [["1"]], key=["zzz"])
    with pytest.raises(KeyError):
        do_clean(["a"], [["1"]], fill_forward=["zzz"])


def test_input_not_mutated():
    original = [[" a ", None], [None, "2"]]
    snapshot = copy.deepcopy(original)
    do_clean(["k", "v"], original, fill_forward=["k"])
    assert original == snapshot


def test_empty_rows():
    rows, dropped, filled, removed = do_clean(["a"], [])
    assert rows == [] and (dropped, filled, removed) == (0, 0, 0)
