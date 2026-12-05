"""Ledger hash chain: hash = sha256(prev_hash + canonical JSON of the record body)."""
import hashlib
import json


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def record_hash(prev_hash, record):
    body = {k: v for k, v in record.items() if k not in ("hash", "prev_hash")}
    return hashlib.sha256((prev_hash + canonical_json(body)).encode("utf-8")).hexdigest()


def chain(records):
    out, prev = [], ""
    for rec in records:
        chained = dict(rec, prev_hash=prev)
        chained["hash"] = prev = record_hash(prev, chained)
        out.append(chained)
    return out


def verify_chain(records):
    prev = ""
    for i, rec in enumerate(records):
        if rec.get("seq") != i or rec.get("prev_hash") != prev or rec.get("hash") != record_hash(prev, rec):
            return False
        prev = rec["hash"]
    return True
