@include clean_spec.md

`@dataclass class CleanResult` with fields `records: list[dict]`, `dropped_empty: int`, `filled: int`, `removed_duplicates: int` (in that order).

`clean_records(records: list[dict], key=None, fill_forward=()) -> CleanResult`: the columns are the union of the records' keys in order of first appearance (a missing key counts as `None`); values may be of any type. Returns the cleaned records as new dicts that each contain every column, in column order.
