from tabkit.clean import clean_records
from tabkit.coerce import coerce_records
from tabkit.reader import read_table
from tabkit.report import build_report


def pipeline(text, key, fill_forward):
    table = read_table(text)
    cleaned = clean_records(table.records(), key=key, fill_forward=fill_forward)
    coerced, types = coerce_records(cleaned.records)
    stats = {"dropped_empty": cleaned.dropped_empty, "filled": cleaned.filled, "removed_duplicates": cleaned.removed_duplicates}
    return build_report(coerced, types, stats)
@include integration_body.py
