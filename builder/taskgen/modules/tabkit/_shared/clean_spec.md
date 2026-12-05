Cleaning takes rows with named columns plus two options, `key` (list of column names, or `None`) and `fill_forward` (iterable of column names, default empty). Steps, in this order:
1. **normalize strings**: in every string value, each run of whitespace becomes a single space and the value is stripped; a string that becomes empty becomes `None`. Non-string values are unchanged.
2. **drop empty rows**: rows whose values are all `None` are removed; count them as `dropped_empty`.
3. **fill forward**: for each column in `fill_forward`, a `None` is replaced by the nearest non-`None` value above it in that column (among remaining rows); a `None` with no such value stays `None`. Count replaced cells as `filled`.
4. **deduplicate**: two rows are duplicates if their values in the `key` columns (all columns if `key` is `None`) are equal (Python `==` on the values after steps 1-3). Keep the first occurrence; count removed rows as `removed_duplicates`.

A column name in `key` or `fill_forward` that does not exist raises `KeyError`. The input is not modified.
