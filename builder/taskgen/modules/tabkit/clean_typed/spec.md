@include clean_spec.md

`@dataclass class CleanResult` with fields `table: TypedTable`, `dropped_empty: int`, `filled: int`, `removed_duplicates: int` (in that order).

`clean_table(table: TypedTable, key=None, fill_forward=()) -> CleanResult` (where `TypedTable` is `tabkit.coerce.TypedTable`): cleans the table's rows; `result.table` is a new `TypedTable` with the same columns and the same `types`.
