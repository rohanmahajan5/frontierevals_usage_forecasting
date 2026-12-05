from tabkit.clean import clean_table
from tabkit.coerce import coerce_table
from tabkit.reader import read_table
from tabkit.report import build_report


def pipeline(text, key, fill_forward):
    return build_report(clean_table(coerce_table(read_table(text)), key=key, fill_forward=fill_forward))
@include integration_body.py
