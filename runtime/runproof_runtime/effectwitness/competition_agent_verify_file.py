"""Verify a saved Agent Witness or investigation report with the matching source."""
import argparse
from io import TextIOWrapper
import json
from pathlib import Path
import re
import sys

from .competition_agent_verify import verify
from .product_local_contracts import SUCCESS, canonical
from .product_local_verify import MAX_WITNESS

READBACK_DIFFERS = "CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND"

SUMMARY_TEXT = {
    "en-US": {
        "CONTENT_CHECKED_LOCAL": "File contents verified",
        "anchor": "Ask the sender for the original file's full SHA-256 from a trusted handoff record, then check this copy with --expected-sha256.",
        "VERIFIED_ANCHORED": "File contents verified and bytes match the supplied SHA-256",
        "session": "Session",
        "issuer": "Independent issuer not established",
        "recorded": "Recorded session status",
        "readback": "Business effects recorded in the saved investigation",
        "order": "Order refund",
        "ops": "Configuration",
        "operation": "Operation",
        "original_events": "Original session events",
        "proposal": "Agent proposal",
        "decision": "Controller decision",
        "write_intent": "Write intent",
        "not_recorded": "No matching record",
        "execution_readback": "Execution readback",
        "saved_readback": "Saved investigation readback",
        "no_execution_readback": "No verified readback recorded",
        "no_saved_readback": "Readback unavailable",
        "status": "Status",
        "release": "Configuration version",
        "revision": "Revision",
        "receipts": "Receipts",
        "unknown_value": "Unknown",
        "differences": "Readback differences",
        "state_changed": "Business state",
        "receipts_changed": "Receipt records",
        "gaps": "Evidence gaps",
        "COMMITTED": "Effect confirmed",
        "NO_EFFECT_OBSERVED": "No change observed in this readback",
        "STATE_RECEIPT_MISMATCH": "State and receipts disagree",
        "UNCONFIRMED": "Effect unconfirmed",
        "TARGET_UNREADABLE": "Target database could not be read",
        "AUTHORITY_OPERATION": "A receipt's operation ID does not match the requested operation. Check the receipt and the operation ID.",
        "COMMITTED_WITHOUT_RECORDED_WRITE_INTENT": (
            "The readback confirms the effect and its receipt. The original session has no matching record of starting the write. "
            "Compare the receipt with trusted execution records using the operation ID to check who initiated it."
        ),
        READBACK_DIFFERS: (
            "State or receipts in this readback differ from the verified execution record for this operation. "
            "Compare the two records."
        ),
        "NOT_ESTABLISHED": "Task completion is unconfirmed",
        "REQUIRES_SUCCESS_WITNESS": "Completion requires checking the original execution witness",
        "MANUAL_REVIEW_NO_REPLAY": "Manual read-only review. Keep the investigation report.",
        "VERIFY_ORIGINAL_WITNESS": "Check the original Agent Witness with its saved fingerprint.",
        "review": "Check the original database state and receipts read-only using the operation ID.",
        "pause": "Pause further writes until the review is complete.",
        "witness": "This verifies the completion recorded during execution. For current business effects, run a new read-only investigation.",
    },
    "zh-CN": {
        "CONTENT_CHECKED_LOCAL": "文件内容通过核验",
        "anchor": "请原交接人提供可信交接记录中这份原文件的完整 SHA-256，再用 --expected-sha256 核对手中的文件。",
        "VERIFIED_ANCHORED": "文件内容通过核验，字节与指定 SHA-256 一致",
        "session": "会话编号",
        "issuer": "独立签发者尚未确立",
        "recorded": "原会话记录",
        "readback": "已保存调查中的业务读回",
        "order": "订单退款",
        "ops": "运维配置",
        "operation": "操作编号",
        "original_events": "原会话事件",
        "proposal": "Agent 提议",
        "decision": "Controller 判定",
        "write_intent": "写入登记",
        "not_recorded": "无对应记录",
        "execution_readback": "执行时读回",
        "saved_readback": "调查报告读回",
        "no_execution_readback": "无已核验读回",
        "no_saved_readback": "未取得读回",
        "status": "状态",
        "release": "配置版本",
        "revision": "修订号",
        "receipts": "收据数",
        "unknown_value": "未知",
        "differences": "两次读回的差异",
        "state_changed": "业务状态",
        "receipts_changed": "收据记录",
        "gaps": "证据缺口",
        "COMMITTED": "效果已确认",
        "NO_EFFECT_OBSERVED": "本次读回未发现变化",
        "STATE_RECEIPT_MISMATCH": "状态与收据不一致",
        "UNCONFIRMED": "效果暂无法确认",
        "TARGET_UNREADABLE": "无法读取目标数据库",
        "AUTHORITY_OPERATION": "收据的操作编号与调查目标不一致。请核对收据和操作编号。",
        "COMMITTED_WITHOUT_RECORDED_WRITE_INTENT": "已查到业务效果和收据。原会话缺少对应的写入发起记录。请按操作编号对照收据和可信的执行记录，核对由谁发起。",
        READBACK_DIFFERS: "本次读回的状态或收据与同一操作在执行时的已核验记录不同。请对照两个时点。",
        "NOT_ESTABLISHED": "任务完成尚未证实",
        "REQUIRES_SUCCESS_WITNESS": "任务完成需复核原执行凭证",
        "MANUAL_REVIEW_NO_REPLAY": "保留调查报告，转人工只读核对。",
        "VERIFY_ORIGINAL_WITNESS": "用原 Agent Witness 及其保存的指纹复核。",
        "review": "按操作编号只读核对原数据库的状态和收据。",
        "pause": "查清前暂停再次写入。",
        "witness": "已核验执行时的完成记录。要核对当前业务效果，请进行新的只读调查。",
    },
}

FAILURE_HINTS = {
    "en-US": {
        "ARTIFACT_UNREADABLE": "Check the saved file path and read permissions, then try again.",
        "WITNESS_DIGEST": "Choose the file that matches the SHA-256 saved in the trusted handoff record.",
        "oversized": "The file exceeds the verification size limit. Obtain the original export again.",
        "source": "Keep the file and its trusted SHA-256. Follow the Runbook steps to find matching source in local Git, then verify with that version.",
    },
    "zh-CN": {
        "ARTIFACT_UNREADABLE": "检查保存文件的路径和读取权限，再运行核验。",
        "WITNESS_DIGEST": "按可信交接记录中保存的 SHA-256 选回对应文件，再运行核验。",
        "oversized": "文件超出核验大小限制。请重新取得原始导出文件。",
        "source": "保留文件及其可信 SHA-256。按运行手册「从本地 Git 候选定位源码」找到匹配版本，再用该版本复核。",
    },
}


def _print_text(message, stream):
    if isinstance(stream, TextIOWrapper):
        stream.reconfigure(encoding="utf-8")
    print(message, file=stream)


def _reject(status, reason, locale, hint_key=None):
    print(json.dumps({"status": status, "reason": reason}))
    if locale and (hint := FAILURE_HINTS[locale].get(hint_key or reason)):
        _print_text(hint, sys.stderr)
    return 3


def _operation_trace(events, operation, step, text):
    missing = text["not_recorded"]
    proposal = decision = missing
    for index, event in enumerate(events):
        # Verification binds each proposal to the preceding observation's step.
        if event["kind"] != "AGENT_INTENT" or events[index - 1]["data"]["step"] != step:
            continue
        intent = event["data"]["intent"]
        if not isinstance(intent, dict) or intent.get("action_id") != operation:
            continue
        proposal = f"#{event['seq']}"
        if index + 1 < len(events) and (following := events[index + 1])["kind"] == "GATE_DECISION":
            decision = f"#{following['seq']} [{following['data']['verdict']}]"
        break
    write = next((f"#{event['seq']}" for event in events if event["kind"] == "WRITE_INTENT"
                  and event["data"]["action_id"] == operation), missing)
    return (f"  {text['original_events']} · {text['proposal']} {proposal} · "
            f"{text['decision']} {decision} · {text['write_intent']} {write}")


def _snapshot_text(snapshot, key, field, text):
    state = snapshot[key]
    value = state.get(field)
    # JSON escaping keeps stored text on one terminal line.
    status = json.dumps(value) if isinstance(value, str) and value else text["unknown_value"]
    revision = state.get("revision", text["unknown_value"])
    return (f"{text[field]} {status} · {text['revision']} {revision} · "
            f"{text['receipts']} {len(snapshot['receipts'])}")


def _readback_lines(domain, execution, saved, text):
    key, field = ("config", "release") if domain["domain"] == "ops" else ("order", "status")
    old = text["no_execution_readback"] if execution is None else _snapshot_text(execution, key, field, text)
    new = text["no_saved_readback"] if saved is None else _snapshot_text(saved, key, field, text)
    lines = [f"  {text['execution_readback']} · {old}", f"  {text['saved_readback']} · {new}"]
    if READBACK_DIFFERS in domain["gaps"]:
        fields = ((key, text["state_changed"]), ("receipts", text["receipts_changed"]))
        changes = " · ".join(label for name, label in fields if canonical(execution[name]) != canonical(saved[name]))
        lines.append(f"  {text['differences']} · {changes}")
    return lines


def _summary(result, locale, report):
    text = SUMMARY_TEXT[locale]
    status = result["status"]
    lines = [
        f"{text[status]} [{status}]",
        f"{text['session']} {result['session_id']}",
        f"SHA-256 {result['sha256']}",
        f"{text['issuer']} [{result['issuer']}]",
    ]
    if status == "CONTENT_CHECKED_LOCAL":
        lines.append(text["anchor"])
    assessment = result.get("assessment")
    if assessment is None:
        return "\n".join([*lines, text["witness"]])
    session = report["session"]
    execution = {row["domain"]: row["after"] for row in session["rounds"]
                 if row["outcome"]["contract_outcome"] == SUCCESS}
    saved = {reading["operation"]: reading["snapshot"] for reading in report["readings"]}
    lines.extend((f"{text['recorded']} {assessment['recorded_status']}", text["readback"]))
    for step, domain in enumerate(assessment["domains"], 1):
        effect = domain["effect"]
        operation = domain["operation"]
        lines.append(f"{text[domain['domain']]} · {text[effect]} [{effect}] · {text['operation']} {operation}")
        lines.append(_operation_trace(session["events"], operation, step, text))
        lines.extend(_readback_lines(domain, execution.get(domain["domain"]), saved[operation], text))
        if domain["gaps"]:
            gaps = ", ".join(f"{text[gap]} [{gap}]" if gap in text else gap for gap in domain["gaps"])
            lines.append(f"  {text['gaps']} · {gaps}")
    completion = assessment["task_completion"]
    action = assessment["next"]
    lines.extend((f"{text[completion]} [{completion}]", f"{text[action]} [{action}]"))
    needs_readback = any(
        domain["effect"] in ("UNCONFIRMED", "STATE_RECEIPT_MISMATCH") or READBACK_DIFFERS in domain["gaps"]
        for domain in assessment["domains"]
    )
    if needs_readback:
        lines.append(text["review"])
    if needs_readback or action == "MANUAL_REVIEW_NO_REPLAY":
        lines.append(text["pause"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--expected-sha256")
    parser.add_argument("--summary", choices=tuple(SUMMARY_TEXT),
                        help="show a readable summary or failure guidance in the selected language")
    args = parser.parse_args(argv)

    try:
        with args.artifact.open("rb") as stream:
            raw = stream.read(MAX_WITNESS + 1)
    except OSError:
        return _reject("INVALID_INPUT", "ARTIFACT_UNREADABLE", args.summary)

    try:
        result = verify(raw, args.expected_sha256)
    except (ValueError, IndexError, KeyError, TypeError, AttributeError, OSError, RecursionError) as error:
        # Keep the original verifier's public reasons for files that could be read.
        reason = str(error) if isinstance(error, ValueError) else ""
        if not re.fullmatch(r"[A-Z][A-Z_0-9]{2,63}", reason):
            reason = "INVALID_ARTIFACT"
        hint_key = None
        if reason == "WITNESS_DIGEST" and len(raw) > MAX_WITNESS:
            hint_key = "oversized"
        elif reason in ("INVESTIGATION_SOURCE_MISMATCH", "WITNESS_SOURCE_MISMATCH"):
            hint_key = "source"
        return _reject("REJECTED", reason, args.summary, hint_key)
    if args.summary:
        # The human summary uses the same bytes verified above.
        report = json.loads(raw) if "assessment" in result else None
        _print_text(_summary(result, args.summary, report), sys.stdout)
    else:
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
