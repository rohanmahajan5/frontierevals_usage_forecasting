"""CSV-like text reader."""


class ReadError(ValueError):
    """Malformed input; `line` is the 1-based line on which the offending record starts."""

    def __init__(self, line: int):
        raise NotImplementedError


class Table:
    """Dataclass with fields `columns: list[str]` and `rows: list[list[str | None]]`."""

    def __init__(self, columns: list, rows: list):
        raise NotImplementedError

    def records(self) -> list:
        """One dict per row, mapping column name to value."""
        raise NotImplementedError

    def column(self, name: str) -> list:
        """Values of column `name` in row order; KeyError if there is no such column."""
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError


def read_table(text: str, delimiter: str = ",") -> Table:
    """Parse delimited text into a Table."""
    raise NotImplementedError
