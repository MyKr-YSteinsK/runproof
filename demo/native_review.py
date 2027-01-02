"""Recompute a disclosure-limited receipt from original ConfigCenter or ACGN files."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from demo import business_probe, config_inquiry, config_save_fixture
from demo.inquiry_practice import ROOT, _fresh, _path, error_code, write_new
from integrations.config_center import inquiry_facts, save_evidence as evidence
from integrations.jiuwenswarm.saved_files import read_saved_file, require_received_directory
from integrations.openjiuwen.inquiry.session import Once
from integrations.openjiuwen.inquiry.sources import canonical, digest, fields, need, strict

SCHEMA = "runproof.native-review.v1"
SYSTEMS = ("config", "acgn")
ROLES = ("intent", "readback", "supplement", "trace", "report")
MAX_BYTES = evidence.MAX_ARTIFACT_BYTES


def _example(system):
    """Provide original-shaped synthetic inputs only. No dispatch, service or file access."""
    if system == "config":
        intent, _ = config_save_fixture.inputs("6900" * 8)
        snapshot = {"schema": evidence.SNAPSHOT, "target": intent["target"], "operation": intent["operation"],
                    "current": config_save_fixture.state(3, *config_save_fixture.START),
                    "historyCount": 2, "namespaceRevision": 3, "originalHistory": intent["desired"],
                    "receipt": None}
        receipt = {"status": "MATCHING_RECEIPT", "result": intent["desired"]}
        docs = {"intent": intent, "readback": snapshot, "supplement": snapshot | {"receipt": receipt}}
    else:
        intent, response = business_probe.subject_example()
        docs = {"intent": intent, "readback": response}
    return {role: canonical(doc).decode("ascii") for role, doc in docs.items()}


def _read(role, text):
    try:
        need(type(text) is str, "TYPE")
        raw = text.encode("utf-8")
        need(0 < len(raw) <= MAX_BYTES, "SIZE")
        doc = strict(raw)
        need(type(doc) is dict, "OBJECT")
        return raw, doc
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise ValueError("INVALID_" + role.upper()) from None


def _config_review(intent, shot, trace=None):
    # The selector receives the observations it requests. Only the independent verdict is binding.
    if trace is None:
        trace = inquiry_facts.run_case(intent, shot)
    try:
        result = inquiry_facts.recheck(intent, shot, trace, policy=inquiry_facts.choose)
    except (ValueError, KeyError, TypeError):
        raise ValueError("TRACE_MISMATCH") from None
    verdict = result["verdict"]
    match = evidence.snapshot_settings(intent, verdict, shot)
    current = "unknown" if match is None else "same" if match in ("BOTH", "TARGET") else "different"
    desired = intent["desired"]
    state = shot and shot["current"]
    history = shot and shot["originalHistory"]
    receipt = shot and shot["receipt"]
    received = receipt and receipt["result"]
    target = shot and shot["target"] == intent["target"]
    operation = shot and shot["operation"] == intent["operation"]
    checks = dict(target=target, operation=operation, receipt=None, history=None, state=None, revision=None)
    if target and operation:
        if "rollback" in shot:
            checks.update(receipt=False if receipt else None, history=history is None, state=state == intent["before"])
        else:
            checks.update(receipt=None if receipt is None else received == desired,
                          history=history == desired and shot["historyCount"] > 0 if history else None,
                          state=state and (state["version"] > desired["version"] or state == desired),
                          revision=shot["namespaceRevision"] > 0)
    versions = {"desired": desired, "receipt": received, "history": history, "current": state}
    return {"decision": result["decision"], "reason": verdict["reason"], "proposal": result["proposal"],
            "actions": [s["action"] for s in result["steps"]],
            "checks": [{"name": name, "ok": ok} for name, ok in checks.items()],
            "versions": {key: str(row["version"]) if row else None for key, row in versions.items()},
            "current": current, "attributed": result["decision"] == "confirmed"}


def _bound_trace(raw, packet):
    # The packet may describe an offline review only. Never follow referenced files or dispatch a tool.
    need(set(packet) == {"schema", "engine", "controller", "files", "report"}
         and packet["schema"] == config_inquiry.SCHEMA and packet["engine"] in ("rules", "openjiuwen/rules")
         and packet["controller"] is None and type(packet["report"]) is dict
         and raw["trace"] == canonical(packet), "INVALID_TRACE")
    names = {"intent": "intent.json", "readback": "snapshot.json"}
    if "supplement" in raw:
        names.update(readback="previous.json", supplement="snapshot.json")
    need(packet["files"] == {name: sha256(raw[k]).hexdigest() for k, name in names.items() if k in raw},
         "TRACE_MISMATCH")
    return packet["report"]


def _config(raw, docs, trace):
    for role, doc in docs.items():
        try:
            (evidence._intent if role == "intent" else evidence._snapshot)(doc)
        except (ValueError, TypeError, KeyError):
            raise ValueError("INVALID_" + role.upper()) from None
    intent = docs["intent"]
    shot = docs.get("readback")
    if "supplement" not in docs:
        return [_config_review(intent, shot, trace)]
    need(shot is not None, "INVALID_SUPPLEMENT")
    # Preserve the same source, missing-receipt and cross-snapshot checks as config_inquiry review.
    _, later, earlier = config_inquiry.material({"intent.json": raw["intent"], "previous.json": raw["readback"],
                                                "snapshot.json": raw["supplement"]}, None)
    return [_config_review(intent, earlier), _config_review(intent, later, trace)]


def _acgn(docs):
    need("supplement" not in docs, "INVALID_SUPPLEMENT")
    need("code" in docs.get("readback", {}), "INVALID_READBACK")
    try:
        result = business_probe.inspect_subject(docs["intent"], docs["readback"])
    except (ValueError, TypeError, KeyError):
        raise ValueError("INVALID_INTENT") from None
    checks = [{"name": s["action"], "ok": s["result"]} for s in result["steps"]]
    reason = next((c["name"].upper() for c in checks if not c["ok"]), "SUBJECT_MATCH")
    return [{"decision": result["decision"], "reason": reason, "proposal": None, "actions": [],
             "checks": checks, "versions": None, "current": "same" if result["decision"] == "matches" else "unknown",
             "attributed": False}]


def command(body):
    if type(body) is dict and set(body) == {"native_example"}:
        need(body["native_example"] in SYSTEMS, "SYSTEM")
        return _example(body["native_example"])
    fields(body, "native", "files")
    system, files = body["native"], body["files"]
    need(system in SYSTEMS, "SYSTEM")
    need(type(files) is dict and set(files).issubset(ROLES), "FILES")
    need("intent" in files, "INVALID_INTENT")
    raw, docs = {}, {}
    for role in ROLES:
        if role in files:
            raw[role], doc = _read(role, files[role])
            if role != "report":
                docs[role] = doc
    packet = docs.pop("trace", None)
    need(system == "config" or packet is None, "INVALID_TRACE")
    trace = _bound_trace(raw, packet) if packet is not None else None
    reviews = _config(raw, docs, trace) if system == "config" else _acgn(docs)
    pins = {k: {"bytes": len(data), "sha256": sha256(data).hexdigest()} for k, data in raw.items() if k != "report"}
    report = {"schema": SCHEMA, "native": system, "files": pins, "reviews": reviews,
              "writes_authorized": False, "issuer_verified": False}
    if packet is not None:
        report["agent_engine"] = packet["engine"]
    if "report" in raw:
        need(raw["report"] == canonical(report), "REPORT_MISMATCH")
    return report


def _file(role, path, pin):
    try:
        path = _path(path)
        require_received_directory(ROOT, path.parent, allow_local_root=True)
        data = read_saved_file(path, MAX_BYTES)
        need(0 < len(data) <= MAX_BYTES and sha256(data).hexdigest() == pin, "WRONG_FILE")
        return data.decode("utf-8")
    except (OSError, ValueError):
        raise ValueError("INVALID_" + role.upper()) from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("system", choices=SYSTEMS)
    for role in ROLES:
        parser.add_argument("--" + role, nargs=2, action=Once, required=role == "intent", metavar=("FILE", "SHA256"))
    parser.add_argument("--out", type=Path, action=Once)
    args = parser.parse_args(argv)
    try:
        files = {k: _file(k, *getattr(args, k)) for k in ROLES if getattr(args, k)}
        report = command({"native": args.system, "files": files})
        if args.out:
            write_new(_fresh(args.out) / "review.json", report)
        final = report["reviews"][-1]
        print(json.dumps({"decision": final["decision"], "reason": final["reason"], "attributed": final["attributed"],
                          "report_sha256": digest(report), "rechecked": bool(args.report), "writes_authorized": False}))
        return 2 if final["decision"] == "hold" else 0
    except (ValueError, TypeError, KeyError, OSError, RecursionError, OverflowError) as error:
        print(json.dumps({"error": error_code(error)}), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
