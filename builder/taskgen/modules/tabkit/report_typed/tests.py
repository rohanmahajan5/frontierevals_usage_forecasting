from datetime import date

from tabkit.clean import CleanResult
from tabkit.coerce import TypedTable
from tabkit.report import build_report, column_stats


def report_of(columns, types, typed_rows, raw_rows, counts):
    table = TypedTable(columns, typed_rows, types)
    return build_report(CleanResult(table, counts[0], counts[1], counts[2]))
@include report_body.py
