"""Give the existing retry reviewer only supported decisions and actual final advice, in host order."""
from pathlib import Path
from tempfile import TemporaryDirectory

from community.openjiuwen.examples import review_positions as viewer
from integrations.openjiuwen import peer_risk, retry_review
from integrations.openjiuwen.inquiry.refund_versions import SIDES
from integrations.openjiuwen.inquiry.sources import digest, need

ACTIONS = {"confirmed": "continue", "rolled_back": "close", "hold": "hold", "retry": "retry"}


def _one(entries, scope):
    """Use opaque, order-preserving aliases scoped to this exact pair and source."""
    need(1 <= len(entries) <= 128, "POSITIONS_LIMIT")
    keys = [f"P{n:03d}-{scope}" for n in range(1, len(entries) + 1)]
    records = dict(zip(keys, entries, strict=True))
    files = {"reference.json": viewer.encode({k: ACTIONS[c["control"]["decision"]] for k, c in records.items()})}
    for slot in SIDES:
        # "hold" after a block is the host's decision. Keep the proposal that triggered it.
        values = {k: ACTIONS[c[slot]["result"]["action"]] for k, c in records.items()}
        files[slot + ".json"] = viewer.encode(values)
    with TemporaryDirectory(prefix="runproof-positions-") as temp:
        location = Path(temp)
        pairs = []
        for name, raw in files.items():
            (location / name).write_bytes(raw)
            pairs.append((location / name, viewer.pin(raw)))
        report = peer_risk._evaluate_files(pairs[0], pairs[1:], audit=True)
        need(report["status"] == "ADVICE_AUDITED", "POSITIONS_AUDIT")
        files["audit.json"] = viewer.encode(report)
        (location / "audit.json").write_bytes(files["audit.json"])
        manifest = {"schema": viewer.SCHEMA, "files": {k: viewer.pin(v) for k, v in files.items()},
                    "size": len(entries)}
        files[viewer.INDEX] = viewer.encode(manifest)
        (location / viewer.INDEX).write_bytes(files[viewer.INDEX])
        sha = viewer.pin(files[viewer.INDEX])
        size, pairs = viewer.binding(location, sha)
        review = retry_review.bind_review(pairs[0], pairs[1:3], pairs[3])
        queue, _ = viewer.inspect_queue(review, size, pairs[-1][1])
    actual = {i["position"]: i for i in queue["items"]}
    for n, row in enumerate(entries, 1):
        expected = row["control"]["decision"]
        unsupported = [i for i, k in enumerate(SIDES, 1) if row[k]["result"]["action"] != expected]
        retry = [i for i, k in enumerate(SIDES, 1) if k in row["retry"]]
        need((n in actual) == bool(unsupported), "POSITIONS_DIFFERENCE")
        if unsupported:
            need(actual[n]["unsupported_replies"] == unsupported and actual[n]["retry_replies"] == retry,
                 "POSITIONS_ADVICE")
    return {"positions_sha256": sha, **queue}, files


def build(report):
    """No partial queue if either party is missing a comparable terminal proposal."""
    if report["state"] != "COMPLETE":
        return [], {}
    queues, data, total = [], {}, 0
    for source in sorted(report["sources"]):
        numbers = [i for i, row in enumerate(report["rows"], 1) if row["origin"]["source"] == source]
        entries = [report["rows"][n - 1] for n in numbers]
        scope = digest([source, report["sources"][source], report["sides"]])
        queue, files = _one(entries, scope)
        name = "positions-" + str(len(queues) + 1)
        queues.append({**queue, "folder": name, "source": source, "rows": numbers})
        data.update({name + "/" + f: raw for f, raw in files.items()})
        total += len(entries)
    need(total == len(report["rows"]), "POSITIONS_UNMAPPED")
    return queues, data


def match(report, receipts):
    """Treat each returned file as bytes, never as instructions or a list of paths to follow.

    The host already knows the complete transcript for every source. Wire format is the same
    as the standalone example. Allow the single line ending of older redirected stdout.
    """
    need(report["state"] == "COMPLETE", "NO_COMPLETE_QUEUE")
    queues = report["queues"]
    need(type(queues) is list and 1 <= len(queues) <= 2, "QUEUE_COUNT")
    need(1 <= len(receipts) <= len(queues), "RECEIPT_COUNT")
    expected = {}
    for number, queue in enumerate(queues, 1):
        for transport in viewer.TRANSPORTS:
            body = viewer.encode(viewer.result(queue["positions_sha256"], queue, transport))
            need(body not in expected, "DUPLICATE_QUEUE")
            expected[body] = number, transport
    seen = {}
    for raw in receipts:
        need(0 < len(raw) <= viewer.LIMIT, "RECEIPT_SIZE")
        body = raw[:-2] if raw.endswith(b"\r\n") else raw.removesuffix(b"\n")
        need(body in expected, "UNMATCHED_RECEIPT")
        number, transport = expected[body]
        need(number not in seen, "DUPLICATE_RECEIPT")
        seen[number] = transport, raw
    return seen


def _follow_up(row):
    if row["other_blocked"]:
        return "blocked"
    if not row["control"]["complete"]:
        return "unavailable"
    if not all(row[k]["complete"] for k in SIDES):
        return "stopped_early"
    if row["control"]["decision"] == "hold":
        return "unresolved"
    return "delivery"


def receive(report, receipts):
    """Map verified positions to original routes. A missing reply never counts as an empty queue."""
    seen = match(report, receipts)
    groups, copies, findings = [], {}, []
    tasks = {key: [] for key in ("blocked", "unavailable", "stopped_early", "unresolved", "delivery")}
    waiting, pending_review, flagged_review = [], [], []
    for number, queue in enumerate(report["queues"], 1):
        section = {k: queue[k] for k in ("source", "positions_sha256", "size")}
        groups.append(section)
        section["received"] = number in seen
        if number not in seen:
            waiting.extend(queue["rows"])
        else:
            transport, raw = seen[number]
            copies[f"receipt-{number}.json"] = raw
            section.update(declared_transport=transport, receipt_sha256=viewer.pin(raw),
                           differences=len(queue["items"]), calls=queue["calls"], pages=queue["pages"])
        items = {item["position"]: item for item in queue["items"]}
        for position, n in enumerate(queue["rows"], 1):
            row = report["rows"][n - 1]
            review = any(row[k]["result"]["review"] for k in SIDES)
            if number not in seen:
                if review:
                    pending_review.append(n)
            elif position in items:
                if review:
                    flagged_review.append(n)
                findings.append({**items[position], "row": n, "source": queue["source"],
                                 "first_change": row["first_change"], "later_retry": row["later_retry"],
                                 "retry_at": {k: row[k]["retry_at"] for k in row["retry"]}})
            elif review:
                tasks[_follow_up(row)].append(n)
    outside = sum(map(len, tasks.values()))
    need(len(flagged_review) + outside + len(pending_review) == report["summary"]["needs_review"], "REVIEW_COUNTS")
    summary = {"received": len(seen), "sources": len(groups), "pending": len(waiting),
               "pending_review": len(pending_review), "needs_review": report["summary"]["needs_review"],
               "flagged": len(findings), "flagged_review": len(flagged_review), "other_review": outside,
               "unsupported_advice": sum(len(f["unsupported_replies"]) for f in findings),
               "retry_routes": sum(bool(f["retry_replies"]) for f in findings),
               "retry_proposals": sum(len(f["retry_replies"]) for f in findings),
               "later_retry": sum(f["later_retry"] for f in findings)}
    return {"schema": "runproof-refund-position-review/v1", "versions_sha256": digest(report),
            "state": "PARTIAL" if waiting else "RECEIVED", "groups": groups, "findings": findings,
            "waiting": waiting, "pending_review": pending_review, "flagged_review": flagged_review,
            "follow_up": tasks, "summary": summary, "synthetic": True, "issuer_verified": False,
            "transport_verified": False, "writes_authorized": False, "refund_attempts": 0, "provider_requests": 0}, copies
