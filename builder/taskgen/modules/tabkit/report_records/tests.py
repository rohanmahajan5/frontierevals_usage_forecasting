from datetime import date

from tabkit.report import build_report, column_stats


def report_of(columns, types, typed_rows, raw_rows, counts):
    records = [dict(zip(columns, row)) for row in typed_rows]
    stats = {"dropped_empty": counts[0], "filled": counts[1], "removed_duplicates": counts[2]}
    return build_report(records, types, stats)
@include report_body.py
