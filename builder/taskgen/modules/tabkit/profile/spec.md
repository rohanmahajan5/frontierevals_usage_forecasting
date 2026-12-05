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
