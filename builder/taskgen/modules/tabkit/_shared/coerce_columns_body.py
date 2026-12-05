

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
