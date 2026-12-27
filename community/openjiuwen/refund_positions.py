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
