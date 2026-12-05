"""Column statistics and markdown report (unit: report)."""
from .clean import CleanResult
from .coerce import coerce_table
@include report_core.py


def build_report(result: CleanResult) -> str:
    typed = coerce_table(result.table)
    column_values = {name: typed.column(name) for name in typed.columns}
    return _render(len(typed.rows), typed.columns, typed.types, column_values, result.dropped_empty, result.filled, result.removed_duplicates)
