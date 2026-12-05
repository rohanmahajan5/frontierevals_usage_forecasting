@include coerce_spec.md

`@dataclass class TypedTable` with fields `columns: list[str]`, `rows: list[list]`, `types: dict[str, str]` (in that order), and the same `records()`, `column(name)` and `__len__()` methods as `Table`.

`coerce_table(table: Table) -> TypedTable` (where `Table` is `tabkit.reader.Table`): coerces each column of the table as described above and returns a new `TypedTable` with the same columns and row count; `types` maps each column name to its type, in column order.
