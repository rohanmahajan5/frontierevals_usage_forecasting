from tabkit.clean import clean_records


def test_clean_smoke():
    assert clean_records([{"a": "x"}]).records == [{"a": "x"}]
