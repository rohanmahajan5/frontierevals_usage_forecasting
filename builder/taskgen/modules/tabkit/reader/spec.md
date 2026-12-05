`class ReadError(ValueError)`: raised for malformed input. Constructed as `ReadError(line)`; has attribute `line` (int), the 1-based physical line number on which the offending record **starts**.

`@dataclass class Table` with fields `columns: list[str]` and `rows: list[list[str | None]]` (in that order). Methods:
- `records() -> list[dict]`: one dict per row, mapping column name to value.
- `column(name) -> list`: the values of that column, in row order; raises `KeyError` if there is no such column.
- `__len__()`: number of rows.

`read_table(text: str, delimiter: str = ",") -> Table` parses delimited text:
1. A leading byte-order mark `\ufeff` is removed.
2. Records end at `\n`, `\r\n`, or `\r`.
3. A field that starts with `"` is quoted: it ends at the next `"` that is not doubled; `""` inside it is a literal `"`. Quoted fields may contain the delimiter and line breaks (kept verbatim, including `\r\n`). After a closing quote, the next character must be the delimiter, a line break, or end of input; anything else raises `ReadError`. End of input inside a quoted field raises `ReadError`.
4. Unquoted fields are taken verbatim (no trimming). An unquoted empty field becomes `None`; a quoted empty field `""` becomes the empty string `""`.
5. A record that is a completely empty line is skipped. A record whose first character is `#` is a comment and is skipped (to end of line).
6. The first record is the header. Header names are stripped of surrounding whitespace. An empty (or `None`) name becomes `col<N>` where N is the 1-based column position. Duplicate names are made unique by suffixing the 2nd occurrence `_2`, the 3rd `_3`, and so on (e.g. `a,a,a` gives `a`, `a_2`, `a_3`).
7. Each following record is a row. A row with fewer fields than the header is padded with `None`; a row with more fields raises `ReadError` for that row's starting line.
8. Empty input (or input with no records) gives `Table([], [])`.
