"""Cell value coercion and type inference (unit: coerce)."""
from dataclasses import dataclass

from .reader import Table
import re
from datetime import date
from typing import Any

NULL_TOKENS = {"", "na", "n/a", "null", "none", "-"}
BOOL_TOKENS = {"true": True, "yes": True, "false": False, "no": False}

_NUMBER = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d*)?|\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?"
_INT_RE = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)")
_FLOAT_RE = re.compile(rf"[+-]?{_NUMBER}")
_PERCENT_RE = re.compile(rf"([+-]?{_NUMBER})%")
_ISO_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_US_RE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")


def _to_date(year: str, month: str, day: str):
    try:
        return date(int(year), int(month), int(day))
    except ValueError:
        return None


def coerce_value(raw):
    if raw is None:
        return None
    text = raw.strip()
    lowered = text.lower()
    if lowered in NULL_TOKENS:
        return None
    if lowered in BOOL_TOKENS:
        return BOOL_TOKENS[lowered]
    if _INT_RE.fullmatch(text):
        digits = text.lstrip("+-").replace(",", "")
        if len(digits) > 1 and digits.startswith("0"):
            return text
        return int(text.replace(",", ""))
    if _FLOAT_RE.fullmatch(text):
        return float(text.replace(",", ""))
    percent = _PERCENT_RE.fullmatch(text)
    if percent:
        return float(percent.group(1).replace(",", "")) / 100
    iso = _ISO_RE.fullmatch(text)
    if iso:
        parsed = _to_date(iso.group(1), iso.group(2), iso.group(3))
        return parsed if parsed is not None else text
    us = _US_RE.fullmatch(text)
    if us:
        parsed = _to_date(us.group(3), us.group(1), us.group(2))
        return parsed if parsed is not None else text
    return text


def infer_type(values: list) -> str:
    present = [v for v in values if v is not None]
    if not present:
        return "empty"
    if all(isinstance(v, bool) for v in present):
        return "bool"
    if any(isinstance(v, bool) for v in present):
        return "str"
    if all(isinstance(v, int) for v in present):
        return "int"
    if all(isinstance(v, (int, float)) for v in present):
        return "float"
    if all(isinstance(v, date) for v in present):
        return "date"
    return "str"


def _coerce_column(raw_values: list):
    values = [coerce_value(raw) for raw in raw_values]
    column_type = infer_type(values)
    if column_type == "float":
        values = [None if v is None else float(v) for v in values]
    elif column_type == "str":
        values = [None if v is None else raw.strip() for v, raw in zip(values, raw_values)]
    return values, column_type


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
