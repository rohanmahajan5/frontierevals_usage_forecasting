"""Column statistics and markdown report (unit: report)."""
from .clean import CleanResult
from .coerce import coerce_table
from collections import Counter
from datetime import date


def column_stats(values: list, column_type: str) -> dict:
    present = [v for v in values if v is not None]
    top = None
    if present:
        counts = Counter(present)
        highest = max(counts.values())
        top = next(v for v in present if counts[v] == highest)
    stats = {
        "count": len(present),
        "nulls": len(values) - len(present),
        "distinct": len(set(present)),
        "min": None,
        "max": None,
        "mean": None,
        "top": top,
    }
    if present and column_type in ("int", "float"):
        stats["min"] = min(present)
        stats["max"] = max(present)
        stats["mean"] = round(sum(present) / len(present), 4)
    elif present and column_type == "date":
        stats["min"] = min(present)
        stats["max"] = max(present)
    return stats


def format_cell(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(round(value, 4))
    if isinstance(value, date):
        return value.isoformat()
    return str(value).replace("|", "\\|")


def _render(row_count: int, columns: list, types: dict, column_values: dict, dropped_empty: int, filled: int, removed_duplicates: int) -> str:
    lines = [
        "# Report",
        "",
        f"Rows: {row_count}",
        f"Dropped empty rows: {dropped_empty}",
        f"Filled cells: {filled}",
        f"Removed duplicates: {removed_duplicates}",
        "",
        "| column | type | count | nulls | distinct | min | max | mean | top |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name in columns:
        stats = column_stats(column_values[name], types[name])
        cells = [
            format_cell(name),
            types[name],
            str(stats["count"]),
            str(stats["nulls"]),
            str(stats["distinct"]),
            format_cell(stats["min"]),
            format_cell(stats["max"]),
            format_cell(stats["mean"]),
            format_cell(stats["top"]),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def build_report(result: CleanResult) -> str:
    typed = coerce_table(result.table)
    column_values = {name: typed.column(name) for name in typed.columns}
    return _render(len(typed.rows), typed.columns, typed.types, column_values, result.dropped_empty, result.filled, result.removed_duplicates)
