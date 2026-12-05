from qd_harness.config import load_config
from qd_harness.quote_validation import validate_quote as _validate

PATTERN = load_config()["harness"]["unit_id_pattern"]


def validate_quote(obj):
    return _validate(obj, PATTERN)


def u(uid, deps=()):
    return {"id": uid, "brief": "b", "files": [f"{uid}.py"], "depends_on": list(deps),
            "est_cost_usd": 0.1, "est_minutes": 1}


def q(units, **kw):
    base = {"units": units, "total_cost_usd": 1.0, "total_minutes": 5.0}
    base.update(kw)
    return base


def test_valid():
    quote, err = validate_quote(q([u("a"), u("b", ["a"])]))
    assert err is None and quote["notes"] == ""


def test_errors():
    cases = [
        q([]),
        q([u("a"), u("a")]),
        q([u("a", ["zzz"])]),
        q([u("a", ["a"])]),
        q([u("a", ["b"]), u("b", ["c"]), u("c", ["a"])]),
        q([u("a")], total_minutes=0),
        q([u("a")], total_cost_usd="1"),
        q([{"id": "a"}]),
        "not a dict",
    ]
    for case in cases:
        quote, err = validate_quote(case)
        assert quote is None and err, case


def test_unit_id_must_be_spawnable():
    q = {"units": [{"id": "bad id/x", "brief": "b", "files": [], "depends_on": [],
                    "est_cost_usd": 0.1, "est_minutes": 1}],
         "total_cost_usd": 1, "total_minutes": 1}
    accepted, error = validate_quote(q)
    assert accepted is None and "units[0].id" in error


def test_unit_id_rejects_trailing_newline():
    accepted, error = validate_quote(q([u("a\n")]))
    assert accepted is None and "units[0].id" in error
