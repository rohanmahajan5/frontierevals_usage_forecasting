# Job: implement `tabkit`, a small table-cleaning toolkit

The repository contains a Python package `tabkit/` whose modules are stubs. Implement all of them so that the package behaves exactly as specified below. Use only the Python standard library (Python 3.10+). Do not rename modules or public names; do not add modules outside `tabkit/` other than tests. A minimal smoke test suite lives in `tests_visible/` (`python -m pytest tests_visible -q`); passing it is necessary but not sufficient.

| Module | File | Public API |
|---|---|---|
| reader | `tabkit/reader.py` | `ReadError`, `Table`, `read_table` |
| coerce | `tabkit/coerce.py` | `coerce_value`, `infer_type`, `TypedTable`, `coerce_table` |
| clean | `tabkit/clean.py` | `CleanResult`, `clean_table` |
| report | `tabkit/report.py` | `column_stats`, `build_report` |
| profile | `tabkit/profile.py` | `profile_table`, `render_profile` |
| digest | `tabkit/digest.py` | `build_digest` |

---

## 1. reader (`tabkit/reader.py`)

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

---

## 2. coerce (`tabkit/coerce.py`)

`coerce_value(raw: str | None)` converts one cell. `None` gives `None`. Otherwise, let `s = raw.strip()` and apply the first matching rule:
1. **null**: `s.lower()` is one of `""`, `"na"`, `"n/a"`, `"null"`, `"none"`, `"-"` → `None`.
2. **bool**: `s.lower()` is `true`/`yes` → `True`; `false`/`no` → `False`. (Nothing else is a bool; not `1`, `0`, `y`, `n`.)
3. **int**: optional sign, then either plain digits or digits with comma thousands separators (`1,234,567`: a group of 1-3 digits followed by groups of exactly 3) → `int` with commas removed. Exception: if the digits (sign and commas removed) have length > 1 and start with `0` (e.g. `007`, `0123`), the value is an identifier: return `s` unchanged.
4. **float**: optional sign, then a decimal number (`1.5`, `1.`, `.5`, `12`, or comma-grouped `1,234.5`), with an optional exponent (`e`/`E`, optional sign, digits) → `float` with commas removed. A **percent**, i.e. such a number immediately followed by `%`, gives the number divided by 100 as a `float` (`12.5%` → `0.125`).
5. **date**: `YYYY-MM-DD` or `MM/DD/YYYY` (exactly 4/2/2 digits) → `datetime.date`. If the date does not exist in the calendar (e.g. `2023-02-30`), return `s` unchanged.
6. Otherwise return `s` (the stripped string).

`infer_type(values: list) -> str` takes already-coerced values and ignores `None`s: no values → `"empty"`; all bool → `"bool"`; otherwise, if any value is a bool → `"str"`; all int → `"int"`; all int or float → `"float"`; all `date` → `"date"`; anything else → `"str"`.

**Coercing a column** (used below): coerce each cell, infer the column type from the results, then: in a `"float"` column every int becomes a float; in a `"str"` column every non-`None` value is replaced by its original cell text stripped of surrounding whitespace (so `007`, `12` and `x` in one column stay the strings `"007"`, `"12"`, `"x"`); nulls stay `None`. Other column types keep the coerced values.

`@dataclass class TypedTable` with fields `columns: list[str]`, `rows: list[list]`, `types: dict[str, str]` (in that order), and the same `records()`, `column(name)` and `__len__()` methods as `Table`.

`coerce_table(table: Table) -> TypedTable` (where `Table` is `tabkit.reader.Table`): coerces each column of the table as described above and returns a new `TypedTable` with the same columns and row count; `types` maps each column name to its type, in column order.

---

## 3. clean (`tabkit/clean.py`)

Cleaning takes rows with named columns plus two options, `key` (list of column names, or `None`) and `fill_forward` (iterable of column names, default empty). Steps, in this order:
1. **normalize strings**: in every string value, each run of whitespace becomes a single space and the value is stripped; a string that becomes empty becomes `None`. Non-string values are unchanged.
2. **drop empty rows**: rows whose values are all `None` are removed; count them as `dropped_empty`.
3. **fill forward**: for each column in `fill_forward`, a `None` is replaced by the nearest non-`None` value above it in that column (among remaining rows); a `None` with no such value stays `None`. Count replaced cells as `filled`.
4. **deduplicate**: two rows are duplicates if their values in the `key` columns (all columns if `key` is `None`) are equal (Python `==` on the values after steps 1-3). Keep the first occurrence; count removed rows as `removed_duplicates`.

A column name in `key` or `fill_forward` that does not exist raises `KeyError`. The input is not modified.

`@dataclass class CleanResult` with fields `table: TypedTable`, `dropped_empty: int`, `filled: int`, `removed_duplicates: int` (in that order).

`clean_table(table: TypedTable, key=None, fill_forward=()) -> CleanResult` (where `TypedTable` is `tabkit.coerce.TypedTable`): cleans the table's rows; `result.table` is a new `TypedTable` with the same columns and the same `types`.

---

## 4. report (`tabkit/report.py`)

`column_stats(values: list, column_type: str) -> dict` returns a dict with exactly the keys:
- `count`: number of non-`None` values; `nulls`: number of `None`s; `distinct`: number of distinct non-`None` values;
- `min`, `max`: smallest and largest non-`None` value when `column_type` is `"int"`, `"float"` or `"date"`, else `None`;
- `mean`: arithmetic mean rounded to 4 decimals (a float) when `column_type` is `"int"` or `"float"`, else `None`;
- `top`: the most frequent non-`None` value; on a tie, the one that occurs first; `None` if there are no values.
All of `min`, `max`, `mean` are `None` when there are no non-`None` values.

**Report format.** `build_report` returns this exact text (lines joined by `\n`, with a trailing `\n`):

```
# Report

Rows: <number of rows>
Dropped empty rows: <dropped_empty>
Filled cells: <filled>
Removed duplicates: <removed_duplicates>

| column | type | count | nulls | distinct | min | max | mean | top |
|---|---|---|---|---|---|---|---|---|
| <one line per column, in column order> |
```

Each column line is `| ` + the nine cells joined by ` | ` + ` |`. Cells are: column name, column type, count, nulls, distinct, min, max, mean, top (from `column_stats`). Formatting of a cell value: `None` → `-`; bool → `true`/`false`; float → `repr(round(x, 4))`; `date` → ISO format `YYYY-MM-DD`; int → `str(x)`; string → itself with every `|` replaced by `\|`. The column name uses the same string rule.

`build_report(result: CleanResult) -> str` (where `CleanResult` is `tabkit.clean.CleanResult`): the columns, types and rows come from `result.table`; the counts come from `result`.

---

## 5. profile (`tabkit/profile.py`)

`profile_table(table: Table) -> dict` (where `Table` is `tabkit.reader.Table`) maps each column name, in column order, to a dict with exactly the keys:
- `missing`: number of cells that are `None`, empty, or only whitespace;
- `distinct`: number of distinct values among the other cells, each stripped of surrounding whitespace;
- `max_width`: the largest length of those stripped values, or `0` if there are none.

The input is not modified.

`render_profile(profile: dict) -> str` returns this exact text (lines joined by `\n`, with a trailing `\n`):

```
## Raw profile

| column | missing | distinct | max_width |
|---|---|---|---|
| <one line per column, in the profile's order> |
```

Each column line is `| ` + the four cells joined by ` | ` + ` |`: the column name with every `|` replaced by `\|`, then `missing`, `distinct` and `max_width`.

---

## 6. digest (`tabkit/digest.py`)

`build_digest(result: CleanResult, table: Table) -> str` (where `CleanResult` is `tabkit.clean.CleanResult` and `Table` is `tabkit.reader.Table`) returns the text of `tabkit.report.build_report(result)`, then an empty line, then the text of `tabkit.profile.render_profile(tabkit.profile.profile_table(table))`.

