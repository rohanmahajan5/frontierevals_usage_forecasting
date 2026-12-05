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
