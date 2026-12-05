import pytest

from tabkit.reader import ReadError, Table, read_table


def test_basic():
    t = read_table("a,b\n1,2\n3,4\n")
    assert t.columns == ["a", "b"]
    assert t.rows == [["1", "2"], ["3", "4"]]
    assert len(t) == 2


def test_table_dataclass_fields():
    t = Table(["x"], [["1"]])
    assert t.columns == ["x"] and t.rows == [["1"]]
    assert Table(columns=["x"], rows=[]).rows == []


def test_records_and_column():
    t = read_table("a,b\n1,2\n3,\n")
    assert t.records() == [{"a": "1", "b": "2"}, {"a": "3", "b": None}]
    assert t.column("b") == ["2", None]
    with pytest.raises(KeyError):
        t.column("zzz")


def test_line_endings():
    assert read_table("a,b\r\n1,2\r\n").rows == [["1", "2"]]
    assert read_table("a,b\r1,2\r3,4").rows == [["1", "2"], ["3", "4"]]
    assert read_table("a,b\n1,2").rows == [["1", "2"]]


def test_bom_removed():
    assert read_table("\ufeffid,name\n1,x\n").columns == ["id", "name"]


def test_quoted_fields():
    t = read_table('a,b\n"x,y","say ""hi"""\n')
    assert t.rows == [["x,y", 'say "hi"']]


def test_quoted_newlines_kept_verbatim():
    t = read_table('a,b\n"line1\nline2",2\n"p\r\nq",3\n')
    assert t.rows == [["line1\nline2", "2"], ["p\r\nq", "3"]]


def test_empty_vs_quoted_empty():
    t = read_table('a,b,c\n,"",x\n')
    assert t.rows == [[None, "", "x"]]


def test_unquoted_verbatim_and_inner_quote():
    t = read_table('a,b\n  x , ab"c\n')
    assert t.rows == [["  x ", ' ab"c']]


def test_trailing_delimiter_gives_none():
    t = read_table("a,b\n1,\n")
    assert t.rows == [["1", None]]


def test_skip_blank_and_comment_lines():
    t = read_table("# header comment\na,b\n\n1,2\n#skip,me\n\n3,4\n")
    assert t.columns == ["a", "b"]
    assert t.rows == [["1", "2"], ["3", "4"]]


def test_hash_inside_record_not_comment():
    t = read_table("a,b\n1,#2\n")
    assert t.rows == [["1", "#2"]]


def test_header_strip_empty_and_duplicates():
    t = read_table(" id ,,name,id,id,\n1,2,3,4,5,6\n")
    assert t.columns == ["id", "col2", "name", "id_2", "id_3", "col6"]


def test_short_rows_padded():
    t = read_table("a,b,c\n1\n1,2\n")
    assert t.rows == [["1", None, None], ["1", "2", None]]


def test_long_row_raises_with_line():
    with pytest.raises(ReadError) as exc:
        read_table("a,b\n1,2\n\n1,2,3\n")
    assert exc.value.line == 4
    assert isinstance(exc.value, ValueError)


def test_line_counts_quoted_newlines():
    with pytest.raises(ReadError) as exc:
        read_table('a,b\n"multi\nline",2\n1,2,3\n')
    assert exc.value.line == 4


def test_unterminated_quote():
    with pytest.raises(ReadError) as exc:
        read_table('a,b\n1,2\n"open,3\n4,5\n')
    assert exc.value.line == 3


def test_garbage_after_closing_quote():
    with pytest.raises(ReadError) as exc:
        read_table('a,b\n"x"y,2\n')
    assert exc.value.line == 2


def test_custom_delimiter():
    t = read_table('a;b\n"1;2";3\n', delimiter=";")
    assert t.rows == [["1;2", "3"]]


def test_empty_input():
    t = read_table("")
    assert t.columns == [] and t.rows == []
    assert read_table("\n\n# only comment\n").columns == []


def test_header_only():
    t = read_table("a,b\n")
    assert t.columns == ["a", "b"] and t.rows == []
