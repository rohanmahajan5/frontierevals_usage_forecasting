"""Cell value coercion and type inference."""


def coerce_value(raw):
    """Convert one cell to None, bool, int, float, date or str."""
    raise NotImplementedError


def infer_type(values: list) -> str:
    """Column type of already-coerced values: empty, bool, int, float, date or str."""
    raise NotImplementedError


class TypedTable:
    """Dataclass with fields `columns: list[str]`, `rows: list[list]`, `types: dict[str, str]`."""

    def __init__(self, columns: list, rows: list, types: dict):
        raise NotImplementedError

    def records(self) -> list:
        raise NotImplementedError

    def column(self, name: str) -> list:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError


def coerce_table(table) -> TypedTable:
    """Coerce each column of a reader Table."""
    raise NotImplementedError
