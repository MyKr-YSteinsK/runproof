"""A self-contained receipt with per-batch views, using only matched delivery bytes for downloads."""
from pathlib import Path

from community.openjiuwen import evidence
from demo.refund_collection_view import RESULTS, ROLES, downloadable
from integrations.openjiuwen.inquiry.refund_collection import FILES
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def data(relay):
    record = relay.record()
    result = relay.result
    batches, last = [], 0
    for entry, checked in zip(relay.batches, relay.history, strict=True):
        through = len(checked["items"])
        items = result["items"][last:through]
        batches.append({"items": [{k: row[k] for k in ("kind", "number", "status", "copy_of")} for row in items],
                        "through": through, "received_from": entry["reply"] and entry["reply"]["requested_in"],
                        "adopted": entry["adopted_collection_sha256"], "desk": entry["desk_sha256"],
                        "previous": entry["previous_relay_sha256"]})
        last = through
    accepted = {k: {"at": n, "href": downloadable(relay.files[n - 1])} for k, n in result["matched"].items()}
    requests = relay.current["requests"]
    issued = [dict(q, href=downloadable(evidence.encode(requests[q["file"]]))) for q in record["batches"][-1]["issued"]]
    selected = record["selected"]
    return {"selected": selected, "decision": RESULTS[selected["decision"]], "batches": batches,
            "source": record["source"], "review": result["review"], "excluded": result["excluded"],
            "complete": result["complete"], "limit": relay.exhausted, "accepted": accepted,
            "repeated": result["check"]["repeated_claim_only"], "expected": result["expected"],
            "files": FILES, "roles": ROLES, "relay": digest(record), "register": relay.book.sha256,
            "issued": [] if relay.exhausted else issued}


def render(relay):
    page = Path(__file__).with_name("refund_relay.html").read_text(encoding="utf-8")
    need(page.count("__RELAY__") == 1, "RELAY_TEMPLATE")
    raw = canonical(data(relay)).decode("ascii").replace("<", "\\u003c")
    return page.replace("__RELAY__", raw).encode("utf-8")
