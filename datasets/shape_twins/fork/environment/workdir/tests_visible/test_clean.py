from tabkit.clean import clean_table
from tabkit.coerce import TypedTable


def test_clean_smoke():
    assert clean_table(TypedTable(["a"], [[1]], {"a": "int"})).table.rows == [[1]]
