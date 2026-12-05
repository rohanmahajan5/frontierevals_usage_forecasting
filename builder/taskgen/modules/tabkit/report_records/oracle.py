"""Column statistics and markdown report (unit: report)."""
@include report_core.py


def build_report(records: list, types: dict, stats: dict) -> str:
    columns = list(types)
    column_values = {name: [record.get(name) for record in records] for name in columns}
    return _render(len(records), columns, types, column_values, stats["dropped_empty"], stats["filled"], stats["removed_duplicates"])
