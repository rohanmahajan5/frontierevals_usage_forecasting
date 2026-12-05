from tabkit.coerce import coerce_table, coerce_value
from tabkit.reader import Table


def test_coerce_smoke():
    assert coerce_value("42") == 42
    assert coerce_table(Table(["a"], [["1"]])).types == {"a": "int"}
