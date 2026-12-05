from tabkit.clean import clean_records
from tabkit.coerce import coerce_records, coerce_value
from tabkit.reader import read_table
from tabkit.report import column_stats


def test_smoke():
    assert read_table("a\n1\n").rows == [["1"]]
    assert coerce_value("42") == 42
    assert coerce_records([{"a": "1"}])[1] == {"a": "int"}
    assert clean_records([{"a": "x"}]).records == [{"a": "x"}]
    assert column_stats([1], "int")["count"] == 1
