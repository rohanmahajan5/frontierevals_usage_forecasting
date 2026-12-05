"""Row cleaning: normalize, drop empty, fill forward, dedupe."""


class CleanResult:
    """Dataclass with fields `table: TypedTable`, `dropped_empty: int`, `filled: int`, `removed_duplicates: int`."""

    def __init__(self, table, dropped_empty: int, filled: int, removed_duplicates: int):
        raise NotImplementedError


def clean_table(table, key=None, fill_forward=()) -> CleanResult:
    """Normalize strings, drop empty rows, fill forward, then deduplicate."""
    raise NotImplementedError
