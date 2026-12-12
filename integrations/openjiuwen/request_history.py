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


def _mark_conflicts(timeline, change):
    # Cross-batch contradictions require a matched identity. A side can still conflict internally.
    groups = [timeline] if change == "CONTRADICTORY_EVIDENCE" else [
        [item for item in timeline if item["side"] == side] for side in ("before", "after")
    ]
    terminal = {"CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK"}
    for group in groups:
        valid = [item for item in group if item["kind"] != "UNMATCHED_SUPPLEMENT"]
        opposed = terminal <= {item.get("status") for item in valid}
        for item in valid:
            if item.get("reason") == "CONTRADICTORY_EVIDENCE" or (opposed and item.get("status") in terminal):
                item["conflict"] = True


def _need(row, timeline):
    if not row["requires_manual_review"]:
        return None
    if row["comparison"].startswith("ORIGINAL_IDENTITY_"):
        return "identity"
    if row["comparison"] == "CONTRADICTORY_EVIDENCE" or any(item.get("conflict") for item in timeline):
        return "conflict"
    current = (row["after"] or row["before"])["evidence"]
    if row["tool"] == "inspect_config_save":
        return "readback" if current.get("reason") == "READBACK_UNAVAILABLE" else "review"
    investigation = current.get("investigation") or {}
    witness = current.get("witness") or {}
    if (investigation.get("reason") == "INVESTIGATION_SOURCE_MISMATCH"
            or witness.get("reason") == "WITNESS_SOURCE_MISMATCH"):
        return "source"
    if investigation.get("status") != "VERIFIED_ANCHORED":
        return "investigation"
    if current.get("pair") != "WITNESS_MATCHED":
        return "witness"
    return "readback" if any(r.get("gaps") for r in current.get("saved_readback", [])) else "review"


def describe(history, locale):
    def label(zh, en):
        return zh if locale == "zh-CN" else en

    instructions = {
        "identity": label("核对原请求身份和登记。", "Check original identities and registrations."),
        "conflict": label("保留矛盾原件，核对回执及历史。", "Keep conflicting originals and check receipts and history."),
        "readback": label("取得原请求的只读快照。", "Obtain a read-only snapshot for this request."),
        "witness": label("补充同一会话的原凭证。", "Obtain the original Witness for this session."),
        "investigation": label("取得原调查及可信指纹。", "Obtain the original investigation and trusted digest."),
        "source": label("使用匹配源码重新核对。", "Recheck with matching source."),
        "review": label("核对原登记和原件。", "Check registrations and originals."),
        None: label("查阅已确认的证据。", "Review the confirmed evidence."),
    }
    for case in history["cases"]:
        yield f'{case["tool"]} / {case["request_id"]} · {case["comparison"]}'
        for event in case["timeline"]:
            side = label("前批", "Before") if event["side"] == "before" else label("后批", "After")
            conflict = label(" · 冲突", " · Conflict") if event.get("conflict") else ""
            yield f'  {side} · {event["kind"]} · {event.get("status", "—")}{conflict}'
        yield instructions[case["needed"]]
    if history["batch_pending"]:
        yield label("整批仍待人工，暂停相关写入，不要重发。", "Manual review remains. Hold affected writes. Do not replay.")


def investigate(comparison, selected=None):
    """Preserve both sides even for an omitted request or a rejected supplement."""
    cases = []
    for row in comparison["cases"]:
        if selected and (row["tool"], row["request_id"]) != tuple(selected):
            continue
        timeline = [item for side in ("before", "after") for item in _readings(side, row[side])]
        _mark_conflicts(timeline, row["comparison"])
        cases.append({key: row[key] for key in ("tool", "request_id", "comparison", "requires_manual_review")}
                     | {"timeline": timeline, "needed": _need(row, timeline),
                        "action": "MANUAL_REVIEW_NO_REPLAY" if row["requires_manual_review"]
                        else "REVIEW_SAVED_EVIDENCE"})
    if not cases:
        raise ValueError("REQUEST_NOT_IN_COMPARISON")
    return {"cases": cases, "batch_pending": len(comparison["manual_review"])}
