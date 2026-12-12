"""A request-centred view derived only from a freshly checked batch comparison."""

from importlib.metadata import version
import json

from integrations.pydantic_ai.review_saved import call_fixed_tool
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical

from .review_batch import requires_manual_review, run_readonly_workflow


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


def _group_pause(brief):
    if not brief["pending"]:
        return None
    selected, = brief["cases"]
    held = selected["requires_manual_review"]
    return {"action": "MANUAL_REVIEW_NO_REPLAY", "scope": "GROUP", "pending": brief["pending"],
            "selected": {"request_id": selected["request_id"], "tool": selected["tool"],
                         "requires_manual_review": held},
            "other_pending": brief["pending"] - int(held), "dossier_sha256": brief["dossier_sha256"]}


def check_brief_graph(brief, acknowledge=None):
    """Pause for the group, including when the only visible request is confirmed."""
    from integrations.langgraph.review import run_review

    frozen = canonical(brief)
    pause = _group_pause(brief)
    reads = 0
    acknowledged = None

    def inspect():
        nonlocal reads
        reads += 1
        if reads != 1:
            raise ValueError("SERIES_GRAPH_REPEATED")
        return json.loads(frozen)

    def confirm(payload):
        nonlocal acknowledged
        if (reads != 1 or pause is None or canonical(payload) != canonical(pause)
                or acknowledged is not None or acknowledge is None):
            raise ValueError("SERIES_GRAPH_INTERRUPT_MISMATCH")
        acknowledged = acknowledge(payload) is True
        return acknowledged

    result = run_review(inspect, confirm if acknowledge else None, pause_for=_group_pause)
    sdk = result.get("sdk_version") if isinstance(result, dict) else None
    expected = {"engine": "langgraph", "sdk_version": sdk, "verified_batches": 1,
                "manual_interrupt": pause is not None, "handoff_acknowledged": acknowledged is True}
    if (reads != 1 or not isinstance(sdk, str) or not sdk.strip()
            or (pause is not None and acknowledge and acknowledged is None)
            or canonical(result) != canonical(brief | expected) or canonical(brief) != frozen):
        raise ValueError("SERIES_GRAPH_RESULT_MISMATCH")
    return {"name": "langgraph", "sdk_version": sdk, "verified_briefs": 1,
            "manual_interrupt": pause is not None, "handoff_acknowledged": acknowledged is True}


def check_history_engine(history, engine, audit_dir):
    """Only the deterministic verifier chooses the request, observations and holds."""
    expected = canonical(history)
    calls = 0

    def inspect_request_history() -> dict:
        """Read the selected verified history and the total remaining holds."""
        nonlocal calls
        calls += 1
        if calls != 1:
            raise ValueError("HISTORY_TOOL_REPEATED")
        return json.loads(expected)

    if engine == "openjiuwen":
        response = run_readonly_workflow(inspect_request_history, lambda data: {"history": data}, audit_dir)
        if (not isinstance(response, dict) or set(response) != {"history", "sdk_version", "engine", "audit_dir"}
                or response["engine"] != engine):
            raise ValueError("HISTORY_TOOL_RESULT_MISMATCH")
        result, sdk = response["history"], response["sdk_version"]
    else:
        result = call_fixed_tool("inspect_request_history", inspect_request_history, {}, "Read the verified request history.")
        sdk = version("pydantic-ai-slim")
    if (calls != 1 or not isinstance(result, dict) or canonical(result) != expected
            or not isinstance(sdk, str) or not sdk.strip()):
        raise ValueError("HISTORY_TOOL_RESULT_MISMATCH")
    return {"name": engine, "sdk_version": sdk, "tool_calls": calls}


def next_step(needed, locale):
    def label(zh, en):
        return zh if locale == "zh-CN" else en

    return {
        "distinct": label("读回与旧件相同，核对缺件后是否取得了另一份原件。",
                          "The same evidence was reused. Check for a different original after the gap."),
        "identity": label("核对原请求身份和登记。", "Check original identities and registrations."),
        "conflict": label("保留矛盾原件，核对回执及历史。", "Keep conflicting originals and check receipts and history."),
        "readback": label("取得原请求的只读快照。", "Obtain a read-only snapshot for this request."),
        "witness": label("补充同一会话的原凭证。", "Obtain the original Witness for this session."),
        "investigation": label("取得原调查及可信指纹。", "Obtain the original investigation and trusted digest."),
        "source": label("使用匹配源码重新核对。", "Recheck with matching source."),
        "review": label("核对原登记和原件。", "Check registrations and originals."),
        None: label("查阅已确认的证据。", "Review the confirmed evidence."),
    }[needed]


def describe(history, locale):
    def label(zh, en):
        return zh if locale == "zh-CN" else en
    receipts = {
        "RECORDED": label("前批回执已记录", "Recorded in earlier receipt"),
        "UNLISTED": label("这份回执未列出", "Not listed in this receipt"),
        "UNCHECKED": label("前批回执未核对", "Earlier receipt unchecked"),
        "NOT_APPLICABLE": label("前批无此待办", "Not previously pending"),
    }
    for case in history["cases"]:
        yield f'{case["tool"]} / {case["request_id"]} · {case["comparison"]}'
        for event in case["timeline"]:
            side = label("前批", "Before") if event["side"] == "before" else label("后批", "After")
            conflict = label(" · 冲突", " · Conflict") if event.get("conflict") else ""
            yield f'  {side} · {event["kind"]} · {event.get("status", "—")}{conflict}'
        yield receipts[case["receipt"]] + " · " + next_step(case["needed"], locale)
    if history["batch_pending"]:
        yield label("整批仍待人工，暂停相关写入，不要重发。", "Manual review remains. Hold affected writes. Do not replay.")


def investigate(comparison, selected=None, progress=None):
    """Preserve both sides even for an omitted request or a rejected supplement."""
    cases = []
    accepted = {(r["tool"], r["request_id"]) for r in progress["cases"] if r["recorded_in_receipt"]} if progress else set()
    counts = dict(recorded_pending=0, unlisted_pending=0, unchecked_pending=0, newly_pending=0, confirmed_after_review=0)
    for row in comparison["cases"]:
        key = row["tool"], row["request_id"]
        previously_held = row["before"] and requires_manual_review(row["before"]["evidence"])
        if not previously_held:
            receipt = "NOT_APPLICABLE"
        elif progress is None:
            receipt = "UNCHECKED"
        else:
            receipt = "RECORDED" if key in accepted else "UNLISTED"
        if row["requires_manual_review"]:
            counts["newly_pending" if not previously_held else receipt.lower() + "_pending"] += 1
        elif row["comparison"] == "CONFIRMED_AFTER_REVIEW":
            counts["confirmed_after_review"] += 1
        if selected and key != tuple(selected):
            continue
        timeline = [item for side in ("before", "after") for item in _readings(side, row[side])]
        _mark_conflicts(timeline, row["comparison"])
        cases.append({key: row[key] for key in ("tool", "request_id", "comparison", "requires_manual_review")}
                     | {"timeline": timeline, "needed": _need(row, timeline), "receipt": receipt,
                        "action": "MANUAL_REVIEW_NO_REPLAY" if row["requires_manual_review"]
                        else "REVIEW_SAVED_EVIDENCE"})
    if not cases:
        raise ValueError("REQUEST_NOT_IN_COMPARISON")
    return {"cases": cases, "batch_pending": len(comparison["manual_review"]), "queue": counts,
            "receipt_sha256": progress["receipt_sha256"] if progress else None}
