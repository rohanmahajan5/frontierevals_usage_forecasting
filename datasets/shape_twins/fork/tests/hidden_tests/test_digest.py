from tabkit.clean import CleanResult
from tabkit.coerce import TypedTable
from tabkit.digest import build_digest
from tabkit.reader import Table

EXPECTED = (
    "# Report\n"
    "\n"
    "Rows: 2\n"
    "Dropped empty rows: 1\n"
    "Filled cells: 0\n"
    "Removed duplicates: 2\n"
    "\n"
    "| column | type | count | nulls | distinct | min | max | mean | top |\n"
    "|---|---|---|---|---|---|---|---|---|\n"
    "| n | int | 2 | 0 | 2 | 1 | 2 | 1.5 | 1 |\n"
    "| s | str | 1 | 1 | 1 | - | - | - | a |\n"
    "\n"
    "## Raw profile\n"
    "\n"
    "| column | missing | distinct | max_width |\n"
    "|---|---|---|---|\n"
    "| n | 1 | 2 | 1 |\n"
    "| s | 3 | 1 | 1 |\n"
)


def sample():
    result = CleanResult(TypedTable(["n", "s"], [[1, "a"], [2, None]], {"n": "int", "s": "str"}), 1, 0, 2)
    raw = Table(["n", "s"], [["1", "a"], ["2", None], ["2", " "], [None, ""]])
    return result, raw


def test_digest_exact():
    assert build_digest(*sample()) == EXPECTED


def test_digest_profiles_the_raw_table():
    result, _ = sample()
    text = build_digest(result, Table(["x"], [["hello"]]))
    assert text.endswith("## Raw profile\n\n| column | missing | distinct | max_width |\n|---|---|---|---|\n| x | 0 | 1 | 5 |\n")
    assert "| n | int |" in text


def test_digest_empty():
    text = build_digest(CleanResult(TypedTable([], [], {}), 0, 0, 0), Table([], []))
    assert text.startswith("# Report\n\nRows: 0\n")
    assert text.endswith("|---|---|---|---|---|---|---|---|---|\n\n## Raw profile\n\n| column | missing | distinct | max_width |\n|---|---|---|---|\n")
