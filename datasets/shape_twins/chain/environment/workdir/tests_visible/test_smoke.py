from tabkit.clean import clean_table
from tabkit.coerce import coerce_table, coerce_value
from tabkit.reader import read_table
from tabkit.report import column_stats


def test_smoke():
    table = read_table("a\n1\n")
    assert table.rows == [["1"]]
    assert coerce_value("42") == 42
    typed = coerce_table(table)
    assert typed.types == {"a": "int"}
    assert clean_table(typed).table.rows == [[1]]
    assert column_stats([1], "int")["count"] == 1
