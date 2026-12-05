"""Row cleaning: normalize, drop empty, fill forward, dedupe (unit: clean)."""
from .reader import Table
@include clean_core.py


@dataclass
class CleanResult:
    table: Table
    dropped_empty: int
    filled: int
    removed_duplicates: int


def clean_table(table: Table, key=None, fill_forward=()) -> CleanResult:
    unique, dropped_empty, filled, removed = _clean_rows(table.columns, table.rows, key, fill_forward)
    cleaned = Table(list(table.columns), unique)
    return CleanResult(cleaned, dropped_empty, filled, removed)
