from tabkit.profile import profile_table
from tabkit.reader import Table


def test_profile_smoke():
    assert profile_table(Table(["a"], [["x"]])) == {"a": {"missing": 0, "distinct": 1, "max_width": 1}}
