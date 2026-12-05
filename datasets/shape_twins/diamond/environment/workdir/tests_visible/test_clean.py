from tabkit.clean import clean_table
from tabkit.reader import Table


def test_clean_smoke():
    assert clean_table(Table(["a"], [["1"]])).table.rows == [["1"]]
