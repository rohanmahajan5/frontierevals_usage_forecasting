from qd_harness.config import load_config
from qd_harness.plan_validation import validate_plan as _validate_plan
from qd_harness.quote_validation import validate_quote

PATTERN = load_config()["harness"]["unit_id_pattern"]


def validate_plan(obj):
    return _validate_plan(obj, PATTERN)


def pu(uid, deps=(), files=None):
    return {"id": uid, "goal": "g", "files": [f"{uid}.py"] if files is None else files, "depends_on": list(deps)}


def qu(uid):
    return {"id": uid, "est_input_tokens": 1000, "est_output_tokens": 100, "est_minutes": 1}


def q(units, **kw):
    return {"total_input_tokens": 5000, "total_output_tokens": 500, "total_minutes": 5.0, "units": units, **kw}


PLAN = {"units": [pu("a"), pu("b", ["a"])]}


def test_valid_plan():
    plan, err = validate_plan(PLAN)
    assert err is None and plan == PLAN


def test_plan_errors():
    cases = [
        {"units": []},
        {"units": [pu("a"), pu("a")]},
        {"units": [pu("a", ["zzz"])]},
        {"units": [pu("a", ["a"])]},
        {"units": [pu("a", ["b"]), pu("b", ["c"]), pu("c", ["a"])]},
        {"units": [pu("a", files=[])]},
        {"units": [pu("bad id/x")]},
        {"units": [pu("a\n")]},
        {"units": [{"id": "a"}]},
        "not a dict",
    ]
    for case in cases:
        plan, err = validate_plan(case)
        assert plan is None and err, case


def test_valid_quote():
    quote, err = validate_quote(q([qu("a"), qu("b")]), PLAN)
    assert err is None and "notes" not in quote
    quote, err = validate_quote(q([qu("b"), qu("a")], notes="n"), PLAN)
    assert err is None and quote["notes"] == "n"


def test_quote_errors():
    cases = [
        q([]),
        q([qu("a")]),
        q([qu("a"), qu("b"), qu("c")]),
        q([qu("a"), qu("a"), qu("b")]),
        q([qu("a"), qu("b")], total_minutes=0),
        q([qu("a"), qu("b")], total_input_tokens="1"),
        q([qu("a"), dict(qu("b"), est_minutes=-1)]),
        q([qu("a"), qu("b")], notes=3),
        "not a dict",
    ]
    for case in cases:
        quote, err = validate_quote(case, PLAN)
        assert quote is None and err, case
