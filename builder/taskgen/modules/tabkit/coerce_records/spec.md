@include coerce_spec.md

`coerce_records(records: list[dict]) -> tuple[list[dict], dict[str, str]]` takes records whose values are `str` or `None`. The columns are the union of the records' keys, in order of first appearance; a key missing from a record counts as `None`. Each column is coerced as described above. Returns `(coerced_records, types)`: new dicts that each contain every column (in column order), and a dict mapping each column name to its type, in column order.
