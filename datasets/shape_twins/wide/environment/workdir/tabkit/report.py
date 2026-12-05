"""Column statistics and markdown report."""


def column_stats(values: list, column_type: str) -> dict:
    """count, nulls, distinct, min, max, mean and top of one column."""
    raise NotImplementedError


def build_report(records: list, types: dict, stats: dict) -> str:
    """Markdown report of the rows, column types and cleaning counts."""
    raise NotImplementedError
