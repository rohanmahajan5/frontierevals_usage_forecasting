@include report_spec.md

`build_report(records: list[dict], types: dict[str, str], stats: dict) -> str`: the columns are the keys of `types`, in order (a key missing from a record counts as `None`); the number of rows is `len(records)`; `stats` has the keys `dropped_empty`, `filled`, `removed_duplicates`.
