"""Inspect one sanitized ACGN subject detail, or run an isolated business condition."""
import argparse
from contextlib import closing
import json
import sqlite3
import sys
from uuid import uuid4

from demo import config_save_fixture as fixture
from demo.config_inquiry import Once, pinned
from integrations.config_center import inquiry_facts
from integrations.openjiuwen.inquiry.sources import digest, fields, need, strict


def inspect_subject(intent, response):
    """GET /api/subjects/{id}. A readback never attributes the change to this call."""
    targets = ("subjectId", "seasonIndex", "recordYear", "recordQuarter", "scoreValue")
    fields(intent, *targets)
    season, score = intent["seasonIndex"], intent["scoreValue"]
    need(all(type(intent[k]) is int for k in ("subjectId", "recordQuarter", "recordYear"))
         and 0 < intent["subjectId"] < 2**63 and 1 <= intent["recordQuarter"] <= 4
         and 1900 <= intent["recordYear"] <= 2100
         and (season is None or type(season) is int and 1 <= season < 2**31)
         and (score is None or type(score) is int and 0 <= score <= 50), "BAD_INTENT")
    checks = []

    def check(name, matched):
        checks.append({"action": name, "result": bool(matched)})

    def equal(data, key, value):
        return key in data and type(data[key]) is type(value) and data[key] == value

    need(type(response) is dict, "RESPONSE")
    data = response.get("data")
    check("readback", equal(response, "code", 0) and type(data) is dict)
    if checks[-1]["result"]:
        check("subject", equal(data, "id", intent["subjectId"]) and equal(data, "seasonIndex", intent["seasonIndex"]))
        rows = data.get("records")
        sole = type(rows) is list and len(rows) == 1 and type(rows[0]) is dict
        check("unique", sole and equal(data, "recordCount", 1) and data.get("recorded") is True
              and data.get("libraryStatus") == "WATCHED")
        row = rows[0] if sole else {}
        check("record", type(row.get("id")) is int and 0 < row["id"] < 2**63
              and all(equal(row, k, intent[k]) for k in targets if k != "seasonIndex")
              and digest(data.get("record")) == digest(row))
        check("collection", "collection" in data and data["collection"] is None)
    return {"request": intent, "steps": checks, "source_sha256": digest([intent, response]),
            "decision": "matches" if all(s["result"] for s in checks) else "hold",
            "attributed": False, "writes_authorized": False}


def attached(config=None, acgn=None):
    """Only launch-time operator-selected inputs. The browser cannot request a path."""
    reports = {}
    if config:
        from demo.config_inquiry import verify
        review = verify(*config)
        reports["config"] = {k: review[k] for k in (
            "source", "recorded_engine", "request", "steps", "proposal", "decision", "reason",
            "source_sha256", "report_sha256", "unchecked", "writes_authorized", "issuer_verified", "verdict")}
    if acgn:
        reports["acgn"] = inspect_subject(strict(pinned(*acgn[:2])), strict(pinned(*acgn[2:])))
        request = reports["acgn"]["request"]
        request["subjectId"] = str(request["subjectId"])  # Preserve Java Long precision in browsers.
    return reports


def probe(body, reports=None):
    fields(body, "probe", "condition")
    kind, mode = body["probe"], body["condition"]
    if mode == "attached":
        need(reports and kind in reports, "NOT_ATTACHED")
        return reports[kind]
    if kind == "config":
        need(mode in ("restore", "keep", "missing", "unavailable"), "CONDITION")
        identity = uuid4().hex
        intent, _ = fixture.inputs(identity)
        # Each experiment owns a transient database. No external service or write URL.
        with closing(sqlite3.connect(":memory:")) as db:
            fixture.initialize(db)
            fixture.change(db, intent["operation"]["number"], 1, fixture.GOAL)
            fixture.change(db, "OTHER-" + identity, 2, fixture.LATER["restore" if mode == "restore" else "keep"])
            shot = None if mode == "unavailable" else fixture.capture(db, intent, "missing" if mode == "missing" else "present")
        report = inquiry_facts.run_case(intent, shot)
        return inquiry_facts.recheck(intent, shot, report)
    need(kind == "acgn", "CONDITION")
    return inspect_subject(*subject_example(mode))


def subject_example(mode="clean"):
    need(mode in ("clean", "other", "duplicate", "retained", "missing"), "CONDITION")
    request = {"subjectId": 731, "seasonIndex": 2, "recordYear": 2026, "recordQuarter": 4, "scoreValue": 47}
    row = {"id": 14, **{k: v for k, v in request.items() if k != "seasonIndex"}}
    rows = [row, dict(row, id=15)] if mode == "duplicate" else [row]
    data = {"id": 731, "seasonIndex": 1 if mode == "other" else 2, "recorded": True,
            "libraryStatus": "WATCHED", "recordCount": len(rows), "records": rows, "record": row}
    if mode != "missing":
        data["collection"] = {"collectionType": "WANT"} if mode == "retained" else None
    return request, {"code": 0, "data": data}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--intent", required=True, action=Once, nargs=2, metavar=("JSON", "SHA256"))
    parser.add_argument("--response", required=True, action=Once, nargs=2, metavar=("JSON", "SHA256"))
    args = parser.parse_args()
    try:
        result = inspect_subject(strict(pinned(*args.intent)), strict(pinned(*args.response)))
    except (ValueError, OSError, RecursionError, OverflowError):
        print('{"error":"INVALID_INPUT"}', file=sys.stderr)
        return 3
    print(json.dumps(result))
    return 0 if result["decision"] == "matches" else 2


if __name__ == "__main__":
    raise SystemExit(main())
