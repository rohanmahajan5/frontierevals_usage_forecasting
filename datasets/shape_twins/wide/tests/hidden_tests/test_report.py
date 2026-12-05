from datetime import date

from tabkit.report import build_report, column_stats


def report_of(columns, types, typed_rows, raw_rows, counts):
    records = [dict(zip(columns, row)) for row in typed_rows]
    stats = {"dropped_empty": counts[0], "filled": counts[1], "removed_duplicates": counts[2]}
    return build_report(records, types, stats)


def test_column_stats_int():
    assert column_stats([3, 1, None, 2, 1], "int") == {"count": 4, "nulls": 1, "distinct": 3, "min": 1, "max": 3, "mean": 1.75, "top": 1}


def test_column_stats_tie_takes_first():
    stats = column_stats(["b", "a", "a", "b"], "str")
    assert stats["top"] == "b"
    assert (stats["min"], stats["max"], stats["mean"]) == (None, None, None)
    assert stats["distinct"] == 2


def test_column_stats_dates():
    stats = column_stats([date(2024, 1, 2), date(2023, 5, 1), None], "date")
    assert stats == {"count": 2, "nulls": 1, "distinct": 2, "min": date(2023, 5, 1), "max": date(2024, 1, 2), "mean": None, "top": date(2024, 1, 2)}


def test_column_stats_empty_and_bool_and_rounding():
    assert column_stats([None, None], "empty") == {"count": 0, "nulls": 2, "distinct": 0, "min": None, "max": None, "mean": None, "top": None}
    assert column_stats([None], "int")["mean"] is None
    stats = column_stats([True, False, True], "bool")
    assert stats["top"] is True and stats["min"] is None and stats["distinct"] == 2
    assert column_stats([1.0, 2.0, 2.0], "float")["mean"] == 1.6667


EXPECTED_MAIN = (
    "# Report\n"
    "\n"
    "Rows: 3\n"
    "Dropped empty rows: 2\n"
    "Filled cells: 1\n"
    "Removed duplicates: 3\n"
    "\n"
    "| column | type | count | nulls | distinct | min | max | mean | top |\n"
    "|---|---|---|---|---|---|---|---|---|\n"
    "| id | int | 3 | 0 | 3 | 1 | 3 | 2.0 | 1 |\n"
    "| price | float | 2 | 1 | 2 | 2.5 | 3.0 | 2.75 | 2.5 |\n"
    "| name | str | 3 | 0 | 2 | - | - | - | bob |\n"
    "| when | date | 3 | 0 | 3 | 2023-12-31 | 2024-03-01 | - | 2024-01-02 |\n"
    "| ok | bool | 3 | 0 | 2 | - | - | - | true |\n"
    "| blank | empty | 0 | 3 | 0 | - | - | - | - |\n"
)


def test_build_report_main():
    columns = ["id", "price", "name", "when", "ok", "blank"]
    types = {"id": "int", "price": "float", "name": "str", "when": "date", "ok": "bool", "blank": "empty"}
    typed_rows = [
        [1, 2.5, "a|b", date(2024, 1, 2), True, None],
        [2, 3.0, "bob", date(2023, 12, 31), False, None],
        [3, None, "bob", date(2024, 3, 1), True, None],
    ]
    raw_rows = [
        ["1", "2.5", "a|b", "2024-01-02", "yes", None],
        ["2", "3", "bob", "2023-12-31", "no", None],
        ["3", None, "bob", "2024-03-01", "yes", None],
    ]
    assert report_of(columns, types, typed_rows, raw_rows, (2, 1, 3)) == EXPECTED_MAIN


def test_build_report_escaping_and_rounding():
    text = report_of(["a|b"], {"a|b": "float"}, [[0.123456], [1.0]], [["0.123456"], ["1"]], (0, 0, 0))
    assert text.endswith("| a\\|b | float | 2 | 0 | 2 | 0.1235 | 1.0 | 0.5617 | 0.1235 |\n")
    assert "Rows: 2\n" in text


def test_build_report_pipe_in_top_value():
    text = report_of(["s"], {"s": "str"}, [["x|y"], ["x|y"], ["z"]], [["x|y"], ["x|y"], ["z"]], (0, 0, 0))
    assert text.endswith("| s | str | 3 | 0 | 2 | - | - | - | x\\|y |\n")


def test_build_report_no_rows():
    text = report_of(["x"], {"x": "empty"}, [], [], (0, 0, 0))
    assert text.endswith("|---|---|---|---|---|---|---|---|---|\n| x | empty | 0 | 0 | 0 | - | - | - | - |\n")
    assert "Rows: 0\n" in text
