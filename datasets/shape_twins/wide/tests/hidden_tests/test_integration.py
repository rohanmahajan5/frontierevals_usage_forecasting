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


MESSY = (
    "\ufeff# exported 2024-06-01\r\n"
    "id,region,amount,date,active,notes\r\n"
    '1,East,"1,200.50",2024-01-05,yes,  first   order\r\n'
    "2,,300,01/06/2024,no,\r\n"
    "2,,300,01/06/2024,no,\r\n"
    ",,,,,\r\n"
    '3,West,12%,2024-01-07,YES,"multi\nline"\r\n'
    "4,,N/A,2024-01-08,no,007\r\n"
)


def test_pipeline_messy_fill_region():
    assert pipeline(MESSY, key=None, fill_forward=["region"]) == EXPECTED_MESSY


def test_pipeline_key_dedupe():
    text = "sku,qty,price\nA1,2,1.50\nA1,3,1.50\nB2,,2\nB2,1,2\n"
    assert pipeline(text, key=["sku"], fill_forward=()) == EXPECTED_KEYED


EXPECTED_MESSY = '# Report\n\nRows: 4\nDropped empty rows: 1\nFilled cells: 3\nRemoved duplicates: 1\n\n| column | type | count | nulls | distinct | min | max | mean | top |\n|---|---|---|---|---|---|---|---|---|\n| id | int | 4 | 0 | 4 | 1 | 4 | 2.5 | 1 |\n| region | str | 4 | 0 | 2 | - | - | - | East |\n| amount | float | 3 | 1 | 3 | 0.12 | 1200.5 | 500.2067 | 1200.5 |\n| date | date | 4 | 0 | 4 | 2024-01-05 | 2024-01-08 | - | 2024-01-05 |\n| active | bool | 4 | 0 | 2 | - | - | - | true |\n| notes | str | 3 | 1 | 3 | - | - | - | first order |\n'

EXPECTED_KEYED = '# Report\n\nRows: 2\nDropped empty rows: 0\nFilled cells: 0\nRemoved duplicates: 2\n\n| column | type | count | nulls | distinct | min | max | mean | top |\n|---|---|---|---|---|---|---|---|---|\n| sku | str | 2 | 0 | 2 | - | - | - | A1 |\n| qty | int | 1 | 1 | 1 | 2 | 2 | 2.0 | 2 |\n| price | float | 2 | 0 | 2 | 1.5 | 2.0 | 1.75 | 1.5 |\n'
