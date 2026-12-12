"""A request-centred view derived only from a freshly checked batch comparison."""


def _readings(side, entry):
    if entry is None:
        yield {"side": side, "kind": "ABSENT"}
        return
    evidence = entry["evidence"]
    samples = [("ORIGINAL", evidence.get("original", evidence))]
    if "additional" in evidence:
        kind = "SUPPLEMENT" if evidence.get("comparable") is True else "UNMATCHED_SUPPLEMENT"
        samples.append((kind, evidence["additional"]))
    for kind, sample in samples:
        fields = ("status", "reason", "beforeVersion", "originalVersion", "currentVersion", "snapshotSha256",
                  "intentSha256", "session_id", "source_sha256", "saved_readback", "pair", "task_completion")
        yield {"side": side, "kind": kind, "entry_sha256": entry["entry_sha256"],
               **{key: sample[key] for key in fields if key in sample}}


def investigate(comparison, selected=None):
    """Preserve both sides even for an omitted request or a rejected supplement."""
    cases = []
    for row in comparison["cases"]:
        if selected and (row["tool"], row["request_id"]) != tuple(selected):
            continue
        timeline = [item for side in ("before", "after") for item in _readings(side, row[side])]
        cases.append({key: row[key] for key in ("tool", "request_id", "comparison", "requires_manual_review")}
                     | {"timeline": timeline, "action": "MANUAL_REVIEW_NO_REPLAY" if row["requires_manual_review"]
                        else "REVIEW_SAVED_EVIDENCE"})
    if not cases:
        raise ValueError("REQUEST_NOT_IN_COMPARISON")
    return {"cases": cases, "batch_pending": len(comparison["manual_review"])}
