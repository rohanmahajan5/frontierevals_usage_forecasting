

def build_report(result: CleanResult) -> str:
    table = result.table
    column_values = {name: table.column(name) for name in table.columns}
    return _render(len(table.rows), table.columns, table.types, column_values, result.dropped_empty, result.filled, result.removed_duplicates)
