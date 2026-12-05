from qd_harness.config import load_config
from qd_harness.plan_validation import validate_plan as _validate_plan
from qd_harness.quote_validation import validate_quote

PATTERN = load_config()["harness"]["task_id_pattern"]


def validate_plan(obj):
    return _validate_plan(obj, PATTERN)


def pu(uid, deps=(), files=None):
    return {"id": uid, "goal": "g", "files": [f"{uid}.py"] if files is None else files, "depends_on": list(deps)}


def qu(uid):
    return {"id": uid, "est_input_tokens": 1000, "est_output_tokens": 100, "est_minutes": 1}


def q(tasks, **kw):
    return {"total_input_tokens": 5000, "total_output_tokens": 500, "total_minutes": 5.0, "tasks": tasks, **kw}


PLAN = {"tasks": [pu("a"), pu("b", ["a"])]}


def test_valid_plan():
    plan, err = validate_plan(PLAN)
    assert err is None and plan == PLAN


def test_plan_files_optional():
    no_files = {"id": "a", "goal": "g", "depends_on": []}
    plan, err = validate_plan({"tasks": [no_files, pu("b", files=[])]})
    assert err is None and plan["tasks"][0] == no_files and plan["tasks"][1]["files"] == []


def test_plan_errors():
    cases = [
        {"tasks": []},
        {"tasks": [pu("a"), pu("a")]},
        {"tasks": [pu("a", ["zzz"])]},
        {"tasks": [pu("a", ["a"])]},
        {"tasks": [pu("a", ["b"]), pu("b", ["c"]), pu("c", ["a"])]},
        {"tasks": [pu("a", files="a.py")]},
        {"tasks": [pu("a", files=[1])]},
        {"tasks": [dict(pu("a"), id=1)]},
        {"tasks": [pu("a"), pu("b", [1])]},
        {"tasks": [pu("bad id/x")]},
        {"tasks": [pu("a\n")]},
        {"tasks": [{"id": "a"}]},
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
        q([qu("a"), dict(qu("b"), id=2)]),
        "not a dict",
    ]
    for case in cases:
        quote, err = validate_quote(case, PLAN)
        assert quote is None and err, case
