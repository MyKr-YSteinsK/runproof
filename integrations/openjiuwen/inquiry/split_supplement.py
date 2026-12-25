"""Check requested revisions in a separate batch without moving the original tickets."""
from . import roster, shift, supplements
from .sources import digest, need

FORMAT = "runproof-shift-split-supplement/v1"
MAX_REPORT = 512 * 1024


def _complete(batch, register_pin):
    checked = shift.verify(batch, register_pin)
    need(not checked["report"]["missing"], "SPLIT_INCOMPLETE_BATCH")
    return checked


def prepare(batch, pin, order, packets):
    base = _complete(batch, pin)
    verified, _ = shift.collect(packets)
    matched, requested = supplements.bind(base, pin, order, verified.values())
    follow, _ = shift.send(matched[slot] for slot in sorted(matched))
    return follow, _report(base, pin, order, follow, digest(follow["register"]), matched, requested)


def verify(batch, pin, order, follow, follow_pin):
    base = _complete(batch, pin)
    supplement = _complete(follow, follow_pin)
    matched, requested = supplements.bind(base, pin, order, supplement["packets"])
    return _report(base, pin, order, supplement, follow_pin, matched, requested)


def _report(base, pin, order, follow, follow_pin, matched, requested):
    bundles, locations, packets, _, missing, _ = roster._collect([(base, pin), (follow, follow_pin)])
    prior = {row["key"]: row for row in base["report"]["cases"]}
    held = {key for key, row in prior.items() if row["status"] == "manual_review"}
    current = list(roster._cases(packets, locations, held))
    pending = sum(row["status"] == "manual_review" for row in current)
    changes = []
    for row in current:
        before = prior[row["key"]]
        previous = [issue["code"] for issue in before["findings"]]
        latest = [issue["code"] for issue in row["findings"]]
        if row["status"] != before["status"] or set(previous) != set(latest):
            changes.append({"key": row["key"], "before": before["status"], "after": row["status"],
                            "new": [code for code in latest if code not in previous],
                            "cleared": [code for code in previous if code not in latest]})
    new_slots = {key: i for i, key in enumerate(follow["register"]["tickets"], 1)}
    positions = [{"before": f"1.{slot}",
                  "after": f"2.{new_slots[digest(matched[slot])]}" if slot in matched else None}
                 for slot in sorted(requested)]
    waiting = [row["before"] for row in positions if row["after"] is None]
    return {"format": FORMAT, "request_sha256": digest(order), "batches": bundles, "positions": positions,
            "waiting": waiting, "missing": [place for holes in missing.values() for place in holes],
            "cases": current, "changes": changes, "pending": pending, "prior_pending": len(held),
            "status": "INCOMPLETE" if waiting else "REVIEW" if pending else "CHECKED",
            "writes_authorized": False, "issuer_verified": False, "provider_requests": 0}
