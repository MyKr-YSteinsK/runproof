"""Check requested revisions in a separate batch without moving the original tickets."""
from . import roster, shift, supplements
from .sources import PIN, canonical, digest, need

FORMAT = "runproof-shift-split-supplement/v1"
MAX_REPORT = 512 * 1024


class RevisionConflict(ValueError):
    def __init__(self, code, slot, *candidates, accepted):
        super().__init__(code)
        self.position = f"1.{slot}"
        self.accepted_ticket_sha256 = digest(accepted) if accepted is not None else None
        self.candidate_ticket_sha256s = sorted(digest(packet) for packet in candidates)

    def rejection(self):
        return {"reason": str(self), "position": self.position,
                "accepted_ticket_sha256": self.accepted_ticket_sha256,
                "candidate_ticket_sha256s": self.candidate_ticket_sha256s, "writes_authorized": False}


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


def _prefix(earlier, later):
    previous, current = earlier["entries"], later["entries"]
    return len(previous) < len(current) and current[:len(previous)] == previous


def saved_batch_pin(saved):
    need(type(saved) is dict and saved.get("format") == FORMAT and type(saved.get("batches")) is list
         and len(saved["batches"]) == 2, "SAVED_SPLIT_CHANGED")
    identity = saved["batches"][1]
    need(type(identity) is dict and type(identity.get("batch")) is str and PIN.fullmatch(identity["batch"]),
         "SAVED_SPLIT_CHANGED")
    return identity["batch"]


def resume(batch, pin, order, earlier, saved, packets):
    """Recompute the earlier receipt before carrying any old revisions forward."""
    base = _complete(batch, pin)
    need(saved_batch_pin(saved) == digest(earlier), "SAVED_SPLIT_CHANGED")
    follow_pin = saved["batches"][1].get("register")
    supplement = _complete(earlier, follow_pin)
    old, requested = supplements.bind(base, pin, order, supplement["packets"])
    previous = _report(base, pin, order, supplement, follow_pin, old, requested)
    need(canonical(saved) == canonical(previous), "SAVED_SPLIT_CHANGED")
    incoming, counts = shift.collect(packets)

    for packet in incoming.values():
        for slot, accepted in old.items():
            if _prefix(packet, accepted):
                raise RevisionConflict("SPLIT_STALE_REVISION", slot, packet, accepted=accepted)

    def multiple(slot, earlier, later):
        code = ("SPLIT_STALE_REVISION" if _prefix(earlier, later) or _prefix(later, earlier)
                else "SPLIT_REVISION_BRANCH")
        return RevisionConflict(code, slot, earlier, later, accepted=old.get(slot))

    supplied = supplements.bind(base, pin, order, incoming.values(), repeated=multiple)[0] if incoming else {}
    added, advanced, repeated = [], [], 0
    for slot, packet in sorted(supplied.items()):
        prior = old.get(slot)
        if prior is None:
            added.append(slot)
        elif prior == packet:
            repeated += 1
        elif _prefix(prior, packet):
            advanced.append(slot)
        else:
            raise RevisionConflict("SPLIT_REVISION_BRANCH", slot, packet, accepted=prior)

    def places(items):
        return [f"1.{slot}" for slot in sorted(items)]

    progress = {"previous_record_sha256": digest(previous), "previous_pending": previous["pending"],
                "retained": places(old.keys() - set(advanced)), "added": places(added), "advanced": places(advanced),
                "copies_ignored": repeated + sum(counts.values()) - len(incoming)}
    if not (added or advanced):
        return supplement, previous, progress
    combined = old | supplied
    latest, _ = shift.send(combined[slot] for slot in sorted(combined))
    return latest, _report(base, pin, order, latest, digest(latest["register"]), combined, requested), progress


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
