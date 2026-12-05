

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
