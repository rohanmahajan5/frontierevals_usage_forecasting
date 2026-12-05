"""Row cleaning: normalize, drop empty, fill forward, dedupe (unit: clean)."""
from .coerce import TypedTable
@include clean_core.py


@dataclass
class CleanResult:
    table: TypedTable
    dropped_empty: int
    filled: int
    removed_duplicates: int


def clean_table(table: TypedTable, key=None, fill_forward=()) -> CleanResult:
    unique, dropped_empty, filled, removed = _clean_rows(table.columns, table.rows, key, fill_forward)
    cleaned = TypedTable(list(table.columns), unique, dict(table.types))
    return CleanResult(cleaned, dropped_empty, filled, removed)
