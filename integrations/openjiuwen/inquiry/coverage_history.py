"""Recompute both exchanges before assessing whether prior work is still accounted for."""
from . import roster, shift
from .sources import canonical, digest, need

FORMAT = "runproof-shift-coverage-history/v1"
MAX_REPORT = 512 * 1024
PRESENT = {"PRESENT", "IN_HISTORY"}


def replay(inventory, pin, pairs, expected):
    report = roster.reconcile(inventory, pin, pairs)
    need(canonical(report) == expected, "COVERAGE_RECORD_CHANGED")
    return inventory, pairs, report


def _tickets(pairs):
    registered, received = set(), set()
    for batch, _ in pairs:
        for pin, packet in zip(batch["register"]["tickets"], batch["packets"], strict=True):
            registered.add(pin)
            if packet:
                received.add(pin)
    return registered, received


def compare(prior, current):
    old_book, old_pairs, old_report = prior
    new_book, new_pairs, new_report = current
    old_scope, new_scope = (set(map(digest, book["items"])) for book in (old_book, new_book))
    old_reg, old_files = _tickets(old_pairs)
    new_reg, new_files = _tickets(new_pairs)

    # Keep identities for joins inside the verifier. Display the original roster order and outcome.
    old_sources, new_sources = ({digest(item): row for item, row in zip(book["items"], report["items"], strict=True)}
        for book, report in ((old_book, old_report), (new_book, new_report)))
    sources = []
    for key in dict.fromkeys([*old_sources, *new_sources]):
        left, right = old_sources.get(key), new_sources.get(key)
        before = left and left["match"]
        after = right and right["match"]
        if not right:
            change = "SCOPE_REMOVED"
        elif not left:
            change = "SCOPE_ADDED"
        elif before in PRESENT:
            change = "RETAINED" if after in PRESENT else "NOT_TRANSFERRED"
        else:
            change = "NOW_PRESENT" if after in PRESENT else "STILL_MISSING"
        sources.append({"before": left, "after": right, "change": change})

    # Even an apparently unrelated omitted file could have revealed a shared receipt or conflict.
    preserved = (old_scope <= new_scope and old_reg <= new_reg and old_files <= new_files)
    ready = preserved and new_report["covered"]
    before = {c["key"]: c for c in old_report["cases"]}
    after = {c["key"]: c for c in new_report["cases"]}
    holds = []
    for key in dict.fromkeys([*before, *after]):
        old_case, current_case = before.get(key), after.get(key)
        was_held = old_case and old_case["status"] == "manual_review"
        is_held = current_case and current_case["status"] == "manual_review"
        if not (was_held or is_held):
            continue
        change = ("STILL_HELD" if was_held else "NEW_HOLD") if is_held else (
            "RESOLVED_LOCALLY" if ready and current_case else "CARRIED_FORWARD")
        holds.append({"key": key, "change": change, "before": old_case, "after": current_case})
    pending = sum(row["change"] != "RESOLVED_LOCALLY" for row in holds)
    retained = {"scope_removed": len(old_scope - new_scope), "scope_added": len(new_scope - old_scope),
                "register_removed": sorted(old_reg - new_reg), "originals_missing": sorted(old_files - new_files)}
    status = "INCOMPLETE" if not ready else "REVIEW" if pending else "CHECKED"
    return {"format": FORMAT, "before_sha256": digest(old_report), "after_sha256": digest(new_report),
            "scope": retained, "sources": sources, "holds": holds, "status": status,
            "pending": pending, "missing": new_report["missing"], "prior_pending": old_report["pending"],
            "current_pending": new_report["pending"], "writes_authorized": False, "issuer_verified": False,
            "provider_requests": 0}
