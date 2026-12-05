@include clean_spec.md

`@dataclass class CleanResult` with fields `table: Table`, `dropped_empty: int`, `filled: int`, `removed_duplicates: int` (in that order).

`clean_table(table: Table, key=None, fill_forward=()) -> CleanResult` (where `Table` is `tabkit.reader.Table`, whose values are strings or `None`): cleans the table's rows; `result.table` is a new `Table` with the same columns.
