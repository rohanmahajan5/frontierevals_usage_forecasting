from tabkit.coerce import coerce_records, coerce_value


def test_coerce_smoke():
    assert coerce_value("42") == 42
    assert coerce_records([{"a": "1"}])[1] == {"a": "int"}
