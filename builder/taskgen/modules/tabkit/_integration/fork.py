from tabkit.clean import clean_table
from tabkit.coerce import coerce_table
from tabkit.digest import build_digest
from tabkit.reader import read_table


def pipeline(text, key, fill_forward):
    table = read_table(text)
    return build_digest(clean_table(coerce_table(table), key=key, fill_forward=fill_forward), table)
@include integration_body.py
