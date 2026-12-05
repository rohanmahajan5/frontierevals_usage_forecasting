from tabkit.reader import read_table


def test_reader_smoke():
    assert read_table("a\n1\n").rows == [["1"]]
