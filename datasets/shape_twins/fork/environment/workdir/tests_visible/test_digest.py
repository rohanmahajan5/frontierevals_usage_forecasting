from tabkit.clean import CleanResult
from tabkit.coerce import TypedTable
from tabkit.digest import build_digest
from tabkit.reader import Table


def test_digest_smoke():
    result = CleanResult(TypedTable(["a"], [[1]], {"a": "int"}), 0, 0, 0)
    assert "## Raw profile" in build_digest(result, Table(["a"], [["1"]]))
