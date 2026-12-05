from tabkit.report import column_stats


def test_report_smoke():
    assert column_stats([1], "int")["count"] == 1
