"""Row cleaning: normalize, drop empty, fill forward, dedupe (unit: clean)."""
@include clean_core.py


@dataclass
class CleanResult:
    records: list
    dropped_empty: int
    filled: int
    removed_duplicates: int


def clean_records(records: list, key=None, fill_forward=()) -> CleanResult:
    columns = []
    for record in records:
        for name in record:
            if name not in columns:
                columns.append(name)
    rows = [[record.get(name) for name in columns] for record in records]
    unique, dropped_empty, filled, removed = _clean_rows(columns, rows, key, fill_forward)
    cleaned = [dict(zip(columns, row)) for row in unique]
    return CleanResult(cleaned, dropped_empty, filled, removed)
