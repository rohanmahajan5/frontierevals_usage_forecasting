"""Cell value coercion and type inference (unit: coerce)."""
@include coerce_core.py


def coerce_records(records: list):
    columns = []
    for record in records:
        for name in record:
            if name not in columns:
                columns.append(name)
    types = {}
    coerced_columns = {}
    for name in columns:
        values, column_type = _coerce_column([record.get(name) for record in records])
        coerced_columns[name] = values
        types[name] = column_type
    coerced = [{name: coerced_columns[name][i] for name in columns} for i in range(len(records))]
    return coerced, types
