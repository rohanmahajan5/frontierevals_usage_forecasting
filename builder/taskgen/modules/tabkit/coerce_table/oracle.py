"""Cell value coercion and type inference (unit: coerce)."""
from dataclasses import dataclass

from .reader import Table
@include coerce_core.py


@dataclass
class TypedTable:
    columns: list
    rows: list
    types: dict

    def records(self) -> list:
        return [dict(zip(self.columns, row)) for row in self.rows]

    def column(self, name: str) -> list:
        if name not in self.columns:
            raise KeyError(name)
        index = self.columns.index(name)
        return [row[index] for row in self.rows]

    def __len__(self) -> int:
        return len(self.rows)


def coerce_table(table: Table) -> TypedTable:
    types = {}
    coerced_columns = []
    for name in table.columns:
        values, column_type = _coerce_column(table.column(name))
        coerced_columns.append(values)
        types[name] = column_type
    rows = [list(cells) for cells in zip(*coerced_columns)] if coerced_columns else [[] for _ in table.rows]
    return TypedTable(list(table.columns), rows, types)
