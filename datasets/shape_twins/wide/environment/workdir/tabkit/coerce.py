"""Cell value coercion and type inference."""


def coerce_value(raw):
    """Convert one cell to None, bool, int, float, date or str."""
    raise NotImplementedError


def infer_type(values: list) -> str:
    """Column type of already-coerced values: empty, bool, int, float, date or str."""
    raise NotImplementedError


def coerce_records(records: list) -> tuple:
    """Coerce every column of the records; returns (coerced_records, types)."""
    raise NotImplementedError
