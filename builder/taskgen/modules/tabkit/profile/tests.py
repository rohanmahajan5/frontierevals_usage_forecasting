import copy

from tabkit.profile import profile_table, render_profile
from tabkit.reader import Table

HEADER = "## Raw profile\n\n| column | missing | distinct | max_width |\n|---|---|---|---|\n"


def test_profile_counts():
    table = Table(["a", "b"], [[" x ", None], ["x", "  "], ["yy", ""], [None, "z"]])
    assert profile_table(table) == {
        "a": {"missing": 1, "distinct": 2, "max_width": 2},
        "b": {"missing": 3, "distinct": 1, "max_width": 1},
    }


def test_profile_distinct_after_strip_is_case_sensitive():
    stats = profile_table(Table(["a"], [[" a"], ["a "], ["A"]]))["a"]
    assert stats == {"missing": 0, "distinct": 2, "max_width": 1}


def test_profile_inner_whitespace_counts_toward_width():
    assert profile_table(Table(["a"], [["  a  b "]]))["a"]["max_width"] == 4


def test_profile_column_order():
    assert list(profile_table(Table(["z", "a", "m"], [["1", "2", "3"]]))) == ["z", "a", "m"]


def test_profile_no_rows():
    assert profile_table(Table(["a"], [])) == {"a": {"missing": 0, "distinct": 0, "max_width": 0}}


def test_profile_empty_table():
    assert profile_table(Table([], [])) == {}


def test_profile_does_not_modify_input():
    table = Table(["a"], [[" x "], [None]])
    before = copy.deepcopy((table.columns, table.rows))
    profile_table(table)
    assert (table.columns, table.rows) == before


def test_render_profile_exact():
    profile = {"a": {"missing": 1, "distinct": 2, "max_width": 3}, "b": {"missing": 0, "distinct": 0, "max_width": 0}}
    assert render_profile(profile) == HEADER + "| a | 1 | 2 | 3 |\n| b | 0 | 0 | 0 |\n"


def test_render_profile_escapes_pipe():
    assert render_profile({"a|b": {"missing": 0, "distinct": 1, "max_width": 1}}) == HEADER + "| a\\|b | 0 | 1 | 1 |\n"


def test_render_profile_empty():
    assert render_profile({}) == HEADER


def test_render_profile_of_profile_table():
    table = Table(["k"], [["ab"], ["ab"], [None]])
    assert render_profile(profile_table(table)) == HEADER + "| k | 1 | 1 | 2 |\n"
