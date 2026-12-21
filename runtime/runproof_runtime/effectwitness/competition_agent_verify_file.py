"""Verify a saved Agent Witness or investigation report with the matching source."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
import re
import sys
from zipfile import BadZipFile

from .competition_agent_archive import runtime_snapshot, verify_in_snapshot
from .competition_agent_source_match import CandidateUnavailable, artifact_source, commit_source, runtime_archive, valid_commit
from .competition_agent_verify import verify
from .product_local_contracts import SUCCESS, canonical, digest
from .product_local_verify import MAX_WITNESS

READBACK_DIFFERS = "CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND"
STATE_FIELDS = {"order": ("order", "status"), "ops": ("config", "release")}
STATE_DETAIL_FIELDS = {
    "order": {"order_id": "order_id", "status": "status", "revision": "revision",
              "paid_minor": "paid_amount", "refunded_minor": "refunded_amount", "currency": "currency"},
    "ops": {"config_id": "config_id", "release": "release", "revision": "revision",
            "effect_count": "effect_count", "operation_id": "state_operation", "dependency": "dependency"},
}
CHANGE_LABELS = {"STATE": "state_changed", "RECEIPTS": "receipts_changed"}
RECEIPT_FIELDS = {
    "order": {"order_id": "order_id", "status": "status", "amount_minor": "refund_amount",
              "currency": "currency", "committed_revision": "revision"},
    "ops": {"config_id": "config_id", "status": "status", "release": "release",
            "revision": "revision", "effect_count": "effect_count"},
}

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
        "focused_scope": "The operation details are filtered. The follow-up guidance covers the full reports.",
        "original_events": "Original session events",
        "refund_unknown": "Unknown tool outcome",
        "refund_lookup": "Authority readback",
        "refund_feedback": "Verified refund feedback",
        "refund_replan": "Replanning started",
        "ops_return": "Configuration tool returned #{seq}. Check the state and receipts to confirm the effect.",
        "ops_no_return": "No tool return recorded after configuration write intent #{seq}. Check the state and receipts.",
        "refund_not_started": "No refund write intent recorded. A later receipt cannot establish what the Agent saw.",
        "refund_unseen": "No next observation recorded. A later receipt cannot establish what the Agent saw. Request manual review before any further write.",
        "refund_seen": "Agent observation #{seq} matches the verified refund feedback.",
        "refund_mismatch": "Agent observation #{seq} lacks matching verified feedback. Do not infer it from a later receipt. Pause writes for manual review.",
        "proposal": "Agent proposal",
        "decision": "Controller decision",
        "write_intent": "Write intent",
        "not_recorded": "No matching record",
        "execution_readback": "Execution readback",
        "witness_history": "Execution records only. Current business state was not queried.",
        "witness_focus": "Use --operation with a full operation ID to see its receipt IDs. Use --receipt with a full receipt ID to find the operation.",
        "saved_readback": "Saved investigation readback",
        "no_execution_readback": "No verified readback recorded",
        "no_saved_readback": "Readback unavailable",
        "status": "Status",
        "release": "Configuration version",
        "revision": "Revision",
        "receipts": "Receipts",
        "receipt_ids": "Receipt IDs",
        "receipt_match": "Matching receipt",
        "unknown_value": "Unknown",
        "differences": "Readback differences",
        "state_changed": "Business state",
        "receipts_changed": "Receipt records",
        "state_fields_differ": "Business state fields differ",
        "state_other_fields": "Other business state fields differ. Review the saved state.",
        "receipt_only_a": "Receipt only in report A",
        "receipt_only_b": "Receipt only in report B",
        "receipt_fields_differ": "Receipt fields differ",
        "receipt_ids_unmatched": "Receipt IDs are missing or repeated. Review the saved receipt records.",
        "receipt_other_fields": "Other receipt fields differ. Review the saved receipt records.",
        "receipt_order_differs": "Receipt order differs in the saved reports.",
        "order_id": "Order ID",
        "config_id": "Configuration ID",
        "paid_amount": "Amount paid (minor units)",
        "refunded_amount": "Amount refunded (minor units)",
        "refund_amount": "Refund amount (minor units)",
        "refund_at_execution": "Refund at execution",
        "refund_on_order": "Refund on the order",
        "receipt_amounts": "Receipt amounts",
        "order_changed": "Order differs from execution",
        "receipt_changed": "Receipt differs from execution",
        "order_unknown": "Cannot compare order",
        "receipt_unknown": "Cannot compare receipt",
        "committed_revision": "Committed revision",
        "receipt_id": "Receipt ID",
        "receipt_positions": "Receipt positions in the original readback",
        "receipt_same": "Same ID, matching records",
        "receipt_conflict": "Same ID, conflicting records",
        "receipt_once": "IDs seen once",
        "receipt_missing": "Missing ID",
        "minor_units": "minor units",
        "no_receipts": "No receipts",
        "multiple_refund_receipts": "Check each receipt. Receipt count cannot establish how many refunds occurred. Do not retry.",
        "currency": "Currency",
        "effect_count": "Effect count",
        "state_operation": "Operation ID in state",
        "dependency": "Dependency",
        "comparison": "Saved investigations compared",
        "comparison_order": "Reports A and B are shown in input order.",
        "same_file_bytes": "Reports A and B contain identical file bytes.",
        "same_report_content": "File bytes differ. The decoded report contents match.",
        "different_report_content": "Reports A and B contain different report contents.",
        "check_collection": "Check the collection records to establish whether the readbacks were performed separately.",
        "first": "Report A",
        "second": "Report B",
        "investigation": "Investigation report",
        "original_witness": "Original Agent Witness",
        "matched_witness": "Original execution evidence verified for this session",
        "handoff_incomplete": "Handoff verification is incomplete",
        "repeat_check": "Repeat this file check",
        "share_check": "Share this summary and the original JSON files through a trusted handoff. The hashes below check the received bytes.",
        "source_map_sha256": "Evidence source map SHA-256",
        "used_commit": "Matching local source commit",
        "find_source": "Use matching RunProof source. If it differs, follow the Runbook to find the matching version in local Git.",
        "set_primary_path": "In PowerShell at the RunProof root, set $py to Python and $file to the full path of {role}. Quote the paths.",
        "set_other_path": "Set $otherFile to the quoted full path of {role}.",
        "comparison_incomplete": "Report comparison stopped",
        "pair_session_id": (
            "The reports belong to different sessions. Match the session IDs and SHA-256 fingerprints to the trusted handoff record."
        ),
        "pair_owner_id": (
            "The reports have different original data directory IDs. Check the original directory in the trusted handoff record."
        ),
        "pair_request_id": (
            "The reports have different request IDs. Find the investigation for the original request in the handoff record."
        ),
        "pair_events": (
            "The retained execution records first differ at event #{seq}. Keep both reports and review the original execution records separately."
        ),
        "file_unverified": "Verification did not pass",
        "file_not_checked": "Verification did not start",
        "witness_anchor": "Use --witness-sha256 with the independently saved digest to check the exact Witness bytes.",
        "CHANGED": "Differences between saved readbacks",
        "UNCHANGED": "Saved business state and receipt records agree",
        "UNAVAILABLE": "Comparison unavailable",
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
        "witness": "This verifies the completion recorded during execution. Ask the sender for the saved investigation to review its business findings. For current business effects, run a new read-only investigation.",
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
        "focused_scope": "以下展示所选操作。处置提示涵盖整份调查。",
        "original_events": "原会话事件",
        "refund_unknown": "工具结果未知",
        "refund_lookup": "权威只读查询",
        "refund_feedback": "已核验的退款反馈",
        "refund_replan": "开始重新规划",
        "ops_return": "配置工具已返回 #{seq}。是否生效请核对配置状态和收据。",
        "ops_no_return": "配置写入登记 #{seq} 后未见工具返回记录。请核对配置状态和收据。",
        "refund_not_started": "原会话未记录退款写入意图。事后收据不能证明当时 Agent 看到了结果。",
        "refund_unseen": "没有记录下一次 Agent 观察。事后收据不能证明当时 Agent 看到了结果。请暂停写入，转人工核查。",
        "refund_seen": "第 #{seq} 条 Agent 观察与已核验反馈相符。",
        "refund_mismatch": "第 #{seq} 条 Agent 观察没有匹配的已核验反馈。不能用事后收据补足。请暂停写入，转人工核查。",
        "proposal": "Agent 提议",
        "decision": "Controller 判定",
        "write_intent": "写入登记",
        "not_recorded": "无对应记录",
        "execution_readback": "执行时读回",
        "witness_history": "以下是执行时的记录，未查询当前业务状态。",
        "witness_focus": "用 --operation 和完整操作编号查看该笔收据编号。用 --receipt 和完整收据编号可反查对应操作。",
        "saved_readback": "调查报告读回",
        "no_execution_readback": "无已核验读回",
        "no_saved_readback": "未取得读回",
        "status": "状态",
        "release": "配置版本",
        "revision": "修订号",
        "receipts": "收据数",
        "receipt_ids": "收据编号",
        "receipt_match": "找到收据编号",
        "unknown_value": "未知",
        "differences": "两次读回的差异",
        "state_changed": "业务状态",
        "receipts_changed": "收据记录",
        "state_fields_differ": "业务状态字段不同",
        "state_other_fields": "还有其他业务状态字段不同。请核对保存的状态记录。",
        "receipt_only_a": "仅报告 A 有此收据",
        "receipt_only_b": "仅报告 B 有此收据",
        "receipt_fields_differ": "同编号收据的字段不同",
        "receipt_ids_unmatched": "收据编号缺失或重复。请核对保存的收据记录。",
        "receipt_other_fields": "收据还有其他字段不同。请核对保存的收据记录。",
        "receipt_order_differs": "收据在两份报告中的排列顺序不同。",
        "order_id": "订单编号",
        "config_id": "配置编号",
        "paid_amount": "已支付金额（最小货币单位）",
        "refunded_amount": "已退款金额（最小货币单位）",
        "refund_amount": "退款金额（最小货币单位）",
        "refund_at_execution": "执行时退款金额",
        "refund_on_order": "本次订单退款金额",
        "receipt_amounts": "本次收据金额",
        "order_changed": "订单与执行时不同",
        "receipt_changed": "收据与执行时不同",
        "order_unknown": "订单无法核对",
        "receipt_unknown": "收据无法核对",
        "committed_revision": "提交修订号",
        "receipt_id": "收据编号",
        "receipt_positions": "原读回中的收据位置",
        "receipt_same": "同号且内容相同",
        "receipt_conflict": "同号但内容冲突",
        "receipt_once": "编号仅出现一次",
        "receipt_missing": "缺少编号",
        "minor_units": "最小单位",
        "no_receipts": "无收据",
        "multiple_refund_receipts": "请逐张核对收据。收据数不能证明退款次数，请勿重试。",
        "currency": "币种",
        "effect_count": "效果次数",
        "state_operation": "状态中的操作编号",
        "dependency": "依赖状态",
        "comparison": "已对照两份保存的调查",
        "comparison_order": "报告 A、B 按输入顺序显示。",
        "same_file_bytes": "报告 A、B 的文件字节完全一致。",
        "same_report_content": "文件字节不同。解析后的报告内容一致。",
        "different_report_content": "报告 A、B 的内容不同。",
        "check_collection": "如需确认读回是否分别进行，请核对各次采集记录。",
        "first": "报告 A",
        "second": "报告 B",
        "investigation": "调查报告",
        "original_witness": "原 Agent Witness",
        "matched_witness": "已核验本会话的原执行凭证",
        "handoff_incomplete": "交接核对尚未完成",
        "repeat_check": "交接复核",
        "share_check": "请通过可信渠道交接这份摘要与原 JSON 文件。下方命令用指纹核对收到的文件字节。",
        "source_map_sha256": "证据源码指纹表 SHA-256",
        "used_commit": "匹配的本地源码提交",
        "find_source": "使用与证据匹配的 RunProof 源码。若不匹配，按运行手册在本地 Git 查找对应版本。",
        "set_primary_path": "在 RunProof 根目录打开 PowerShell。把 $py 设为 Python 路径，把 $file 设为「{role}」的完整路径。用引号包住路径。",
        "set_other_path": "把 $otherFile 设为「{role}」的完整路径，用引号包住路径。",
        "comparison_incomplete": "两份报告的对照已停止",
        "pair_session_id": "两份报告属于不同会话。请按可信交接记录核对会话编号和完整 SHA-256。",
        "pair_owner_id": "两份报告记录的原数据目录标识不同。请按可信交接记录核对原目录。",
        "pair_request_id": "两份报告记录的请求编号不同。请按交接记录中的原请求找回对应调查。",
        "pair_events": "两份报告的原事件记录首次在第 #{seq} 条出现差异。请保留两份报告，分别核对原执行记录。",
        "file_unverified": "未通过本次核验",
        "file_not_checked": "本次尚未核验",
        "witness_anchor": "可用独立保存的可信摘要及 --witness-sha256 核对原凭证的字节。",
        "CHANGED": "两份调查读回的差异",
        "UNCHANGED": "已保存的业务状态和收据一致",
        "UNAVAILABLE": "读回缺失，无法比较",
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
        "witness": "已核验执行时的完成记录。请向交接人索取对应调查报告，以查看保存的业务读回。要核对当前业务效果，请进行新的只读调查。",
    },
}

FAILURE_HINTS = {
    "en-US": {
        "ARTIFACT_UNREADABLE": "Check the saved file path and read permissions, then try again.",
        "handoff_file_missing": "This path did not contain the file. Check the location or ask the sender for this file.",
        "WITNESS_DIGEST": "Choose the file that matches the SHA-256 saved in the trusted handoff record.",
        "oversized": "The file exceeds the verification size limit. Obtain the original export again.",
        "source": "Keep the file and its trusted SHA-256. Follow the Runbook steps to find matching source in local Git, then verify with that version.",
        "INVESTIGATION_REQUIRED": "Choose a saved v2 investigation for this input.",
        "ORIGINAL_WITNESS_REQUIRED": "Choose the original Agent Witness v2 for this investigation.",
        "WITNESS_PAIR_MISMATCH": "Check that both files describe the same completed execution.",
        "OPERATION_NOT_FOUND": "The operation ID is absent from the verified evidence. Copy the full ID from the matching handoff.",
        "RECEIPT_NOT_FOUND": (
            "This receipt ID was not found in the available verified readbacks. Check the full ID and ask for missing evidence. "
            "For current business state, run a read-only investigation from the stopped original data directory."
        ),
        "RECEIPT_AMBIGUOUS": (
            "This receipt ID is repeated in one readback or refers to multiple operations. "
            "Pause further writes and compare the original records by operation ID."
        ),
        "SOURCE_COMMIT_MISMATCH": "Compare the file with local candidates and select a trusted matching commit.",
        "SOURCE_COMMIT_UNAVAILABLE": "Check that the full commit and all its source objects are available in local Git.",
        "HISTORICAL_VERIFIER_UNAVAILABLE": "Check the matching Runtime and the installed Python, then retry verification.",
    },
    "zh-CN": {
        "ARTIFACT_UNREADABLE": "检查保存文件的路径和读取权限，再运行核验。",
        "handoff_file_missing": "本机此路径未找到文件。请核对保存位置，或请交接人补发这份文件。",
        "WITNESS_DIGEST": "按可信交接记录中保存的 SHA-256 选回对应文件，再运行核验。",
        "oversized": "文件超出核验大小限制。请重新取得原始导出文件。",
        "source": "保留文件及其可信 SHA-256。按运行手册「从本地 Git 候选定位源码」找到匹配版本，再用该版本复核。",
        "INVESTIGATION_REQUIRED": "请为这一项选择保存的 v2 调查报告。",
        "ORIGINAL_WITNESS_REQUIRED": "请选择这份调查对应的原 Agent Witness v2。",
        "WITNESS_PAIR_MISMATCH": "请核对两份文件是否来自同一次已完成的执行。",
        "OPERATION_NOT_FOUND": "已核验的证据中没有该操作编号。请从对应的交接摘要复制完整编号。",
        "RECEIPT_NOT_FOUND": (
            "在可用的已核验读回中未找到该收据编号。请核对完整编号，并向交接人索取缺少的文件。"
            "要确认当前业务状态，请在停写的原目录上重新只读调查。"
        ),
        "RECEIPT_AMBIGUOUS": (
            "这个收据编号在同一次读回中重复出现，或指向多笔操作。"
            "请暂停再次写入，按操作编号核对原始记录。"
        ),
        "SOURCE_COMMIT_MISMATCH": "请重新比较文件和本地候选，选择匹配的可信提交。",
        "SOURCE_COMMIT_UNAVAILABLE": "请核对本地 Git 是否保存完整提交和所需源码对象。",
        "HISTORICAL_VERIFIER_UNAVAILABLE": "请核对匹配的 Runtime 和已安装的 Python 后再试。",
    },
}


class _FocusRejected(ValueError):
    """The given identifier did not identify one operation in the verified evidence."""

    def __init__(self, reason, detail=None):
        super().__init__(reason)
        self.detail = detail


def _operation_indices(operations, operation):
    if operation is None:
        return range(len(operations))
    try:
        return (operations.index(operation),)
    except ValueError as error:
        raise _FocusRejected("OPERATION_NOT_FOUND") from error


def _receipt_snapshots(artifact, saved_label):
    session = artifact["session"]
    # A partially retained session may have fewer rounds than frozen candidates.
    for contract, row in zip(session["candidates"], session["rounds"]):
        if row["outcome"]["contract_outcome"] == SUCCESS:
            yield "execution_readback", contract["effect"]["operation_id"], row["after"]
    for reading in artifact.get("readings", ()):
        if reading["snapshot"] is not None:
            yield saved_label, reading["operation"], reading["snapshot"]


def _receipt_focus(receipt, text, artifact, other=None):
    if not receipt:
        raise _FocusRejected("RECEIPT_NOT_FOUND")
    files = ((artifact, "saved_readback"),) if other is None else ((artifact, "first"), (other, "second"))
    operation = None
    locations = set()
    for file, saved_label in files:
        for label, operation_id, snapshot in _receipt_snapshots(file, saved_label):
            items = snapshot["receipts"]
            matches = [i for i, entry in enumerate(items, 1) if entry.get("receipt_id") == receipt]
            if not matches:
                continue
            if len(matches) > 1:
                detail = _receipt_group(items, matches, text)
                raise _FocusRejected("RECEIPT_AMBIGUOUS", f"{text[label]} · {detail}")
            if operation is not None and operation_id != operation:
                raise _FocusRejected("RECEIPT_AMBIGUOUS")
            operation = operation_id
            locations.add(label)
    if operation is None:
        raise _FocusRejected("RECEIPT_NOT_FOUND")
    labels = ("execution_readback", "saved_readback", "first", "second")
    origins = " · ".join(text[label] for label in labels if label in locations)
    return operation, f"{text['receipt_match']} {json.dumps(receipt)} · {origins}"


def _print_text(message, stream):
    if isinstance(stream, TextIOWrapper):
        stream.reconfigure(encoding="utf-8")
    print(message, file=stream)


def _reject(status, reason, locale, hint_key=None, report=None):
    result = {"status": status, "reason": reason}
    if report is not None:
        result["report"] = report
    print(json.dumps(result))
    if locale and (hint := FAILURE_HINTS[locale].get(hint_key or reason)):
        if report is not None:
            hint = f"{SUMMARY_TEXT[locale][report]} · {hint}"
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


def _configuration_return(session, operation, text):
    # A missing response does not establish a failed write, even if the saved trace ends at the intent.
    events = session["events"]
    for index, event in enumerate(events):
        if event["kind"] != "WRITE_INTENT" or event["data"]["action_id"] != operation:
            continue
        if index + 1 < len(events):
            following = events[index + 1]
            if following["kind"] == "OPS_EFFECT" and following["data"]["action_id"] == operation:
                return ["  " + text["ops_return"].format(seq=following["seq"])]
        return ["  " + text["ops_no_return"].format(seq=event["seq"])]
    return []


def _refund_input(session, text):
    """Only the verified event chain can establish what reached the next observation."""
    events = session["events"]
    # Only list events in this report, up to the next observation. The second round has its own feedback.
    labels = {"UNKNOWN_OBSERVED": "refund_unknown", "AUTHORITY_READBACK": "refund_lookup",
              "VERIFIED_FEEDBACK": "refund_feedback", "AGENT_REPLAN": "refund_replan"}
    path = []
    attestation = None
    recorded_write = False
    observation = None
    for event in events:
        kind = event["kind"]
        if kind == "AGENT_OBSERVATION" and event["data"]["step"] == 2:
            observation = event
            break
        if kind == "WRITE_INTENT":
            recorded_write = True
        if kind == "VERIFIED_FEEDBACK":
            attestation = event
        if kind in labels:
            path.append(f"{text[labels[kind]]} #{event['seq']}")
    if not recorded_write:
        return ["  " + text["refund_not_started"]]
    message = text["refund_unseen"]
    if observation is not None:
        matched = attestation and canonical(observation["data"]["feedback"]) == canonical(attestation["data"])
        message = text["refund_seen" if matched else "refund_mismatch"].format(seq=observation["seq"])
    return ["  " + line for line in (" · ".join(path), message) if line]


def _amount(record, field, text):
    value, currency = record.get(field), record.get("currency")
    if type(value) is not int or not isinstance(currency, str) or not re.fullmatch("[A-Z]{3}", currency):
        return text["unknown_value"]
    if currency != "CNY":
        return f"{value} {currency} {text['minor_units']}"
    whole, fraction = divmod(abs(value), 100)
    return f"{'-' if value < 0 else ''}{whole}.{fraction:02d} CNY"


def _execution_snapshot(session, domain):
    return next((row["after"] for row in session["rounds"]
                 if row["domain"] == domain and row["outcome"]["contract_outcome"] == SUCCESS), None)


def _positions(label, indices):
    return label + " " + ", ".join(f"#{i}" for i in indices)


def _receipt_group(items, indices, text):
    # Compare complete records without copying unlisted fields into the handoff.
    variants = {}
    for i in indices:
        variants.setdefault(canonical(items[i - 1]), []).append(i)
    notes = []
    if len(variants) > 1:
        notes.append(_positions(text["receipt_conflict"], indices))
        # Show only established field names. Other keys or values can carry private data.
        fields = RECEIPT_FIELDS["order"] | RECEIPT_FIELDS["ops"] | {"operation_id": "operation"}
        records = [items[group[0] - 1] for group in variants.values()]
        changed = []
        for key, name in fields.items():
            values = {canonical([row[key]]) if key in row else None for row in records}
            if len(values) > 1:
                changed.append(text[name])
        if changed:
            notes.append(text["receipt_fields_differ"] + " · " + " / ".join(changed))
        else:
            notes.append(text["receipt_other_fields"])
    for group in variants.values():
        if len(group) > 1:
            notes.append(_positions(text["receipt_same"], group))
    return " · ".join(notes)


def _receipt_positions(items, text):
    groups, missing = {}, []
    for i, item in enumerate(items, 1):
        key = item.get("receipt_id")
        if isinstance(key, str) and key.strip():
            groups.setdefault(key, []).append(i)
        else:
            missing.append(i)
    if len(items) < 2 and not missing:
        return ""
    notes = [text["receipt_positions"]]
    singles = []
    for group in groups.values():
        if len(group) == 1:
            singles.extend(group)
        else:
            notes.append(_receipt_group(items, group, text))
    if singles:
        notes.append(_positions(text["receipt_once"], singles))
    if missing:
        notes.append(_positions(text["receipt_missing"], missing))
    return " · ".join(notes)


def _refund_record_notes(execution, saved, text):
    if not execution or len(execution["receipts"]) != 1 or len(saved["receipts"]) != 1:
        return
    # Status and revision mean different things on the order and on a receipt.
    # Compare each with its own execution record and disclose only the field names.
    for side, before, now, fields in (
        ("order", execution["order"], saved["order"], ("order_id", "status", "revision")),
        ("receipt", execution["receipts"][0], saved["receipts"][0],
         ("order_id", "status", "committed_revision", "receipt_id")),
    ):
        changed, unknown = [], []
        for key in fields:
            pair = before.get(key), now.get(key)
            if key in ("revision", "committed_revision"):
                valid = all(type(value) is int and value >= 0 for value in pair)
            else:
                valid = all(isinstance(value, str) and value.strip() for value in pair)
            if not valid:
                unknown.append(text[key])
            elif pair[0] != pair[1]:
                changed.append(text[key])
        for kind, names in (("changed", changed), ("unknown", unknown)):
            if names:
                yield text[f"{side}_{kind}"] + " · " + " / ".join(names)


def _refund_amounts(execution, saved, text, *, show_receipts):
    previous = _amount(execution["order"], "refunded_minor", text) if execution else text["no_execution_readback"]
    order = receipts = text["no_saved_readback"]
    if saved is not None:
        order = _amount(saved["order"], "refunded_minor", text)
        # Preserve each receipt separately. Their number does not establish how often a refund was sent.
        items = saved["receipts"]
        indexed = _receipts_by_id(items) if show_receipts and len(items) > 1 else None
        if indexed:
            receipts = " / ".join(f"{json.dumps(key)} = {_amount(indexed[key], 'amount_minor', text)}"
                                  for key in sorted(indexed))
        else:
            receipts = " / ".join(_amount(item, "amount_minor", text) for item in items) or text["no_receipts"]
        if len(items) > 1:
            receipts += " · " + text["multiple_refund_receipts"]
        if positions := _receipt_positions(items, text):
            receipts += " · " + positions
        for note in _refund_record_notes(execution, saved, text):
            receipts += " · " + note
    return (f"  {text['refund_at_execution']} {previous} · {text['refund_on_order']} {order}"
            f" · {text['receipt_amounts']} {receipts}")


def _snapshot_fields(snapshot, key, field):
    if snapshot is None:
        return None
    state = snapshot[key]
    value = state.get(field)
    return {"value": value if isinstance(value, str) and value else None,
            "revision": state.get("revision"), "receipt_count": len(snapshot["receipts"])}


def _snapshot_text(detail, field, text, *, receipts=None):
    # JSON escaping keeps stored text on one terminal line.
    status = json.dumps(detail["value"]) if detail["value"] is not None else text["unknown_value"]
    revision = detail["revision"] if detail["revision"] is not None else text["unknown_value"]
    line = (f"{text[field]} {status} · {text['revision']} {revision} · "
            f"{text['receipts']} {detail['receipt_count']}")
    if receipts:
        ids = _receipts_by_id(receipts)
        if ids is None:
            return f"{line} · {text['receipt_ids_unmatched']}"
        numbers = ", ".join(json.dumps(receipt_id) for receipt_id in sorted(ids))
        return f"{line} · {text['receipt_ids']} {numbers}"
    return line


def _readback_changes(first, second, key):
    return [label for name, label in ((key, "STATE"), ("receipts", "RECEIPTS"))
            if canonical(first[name]) != canonical(second[name])]


def _changes_text(changes, text):
    return " · ".join(text[CHANGE_LABELS[change]] for change in changes)


def _readback_lines(domain, execution, saved, text, *, show_receipts=False):
    key, field = STATE_FIELDS[domain["domain"]]
    old = (text["no_execution_readback"] if execution is None
           else _snapshot_text(_snapshot_fields(execution, key, field), field, text,
                               receipts=execution["receipts"] if show_receipts else None))
    new = (text["no_saved_readback"] if saved is None
           else _snapshot_text(_snapshot_fields(saved, key, field), field, text,
                               receipts=saved["receipts"] if show_receipts else None))
    lines = [f"  {text['execution_readback']} · {old}", f"  {text['saved_readback']} · {new}"]
    if READBACK_DIFFERS in domain["gaps"]:
        changes = _changes_text(_readback_changes(execution, saved, key), text)
        lines.append(f"  {text['differences']} · {changes}")
    return lines


def _needs_readback(assessment):
    return any(
        domain["effect"] in ("UNCONFIRMED", "STATE_RECEIPT_MISMATCH") or READBACK_DIFFERS in domain["gaps"]
        for domain in assessment["domains"]
    )


def _paired_file_lines(text, roles, first, second):
    first_role, second_role = roles
    lines = []
    for role, checked, pending in (
        (first_role, first, "file_unverified"),
        (second_role, second, "file_not_checked" if first is None else "file_unverified"),
    ):
        label = text[role]
        if checked is None:
            lines.append(f"{label} · {text[pending]}")
            continue
        status = checked["status"]
        lines.append(f"{label} · {text[status]} [{status}]")
        lines.append(f"{label} SHA-256 {checked['sha256']} · {text['session']} {checked['session_id']}")
    return lines


def _handoff_failure(locale, investigation=None, witness=None):
    if locale:
        text = SUMMARY_TEXT[locale]
        files = _paired_file_lines(text, ("investigation", "original_witness"), investigation, witness)
        _print_text("\n".join([text["handoff_incomplete"], *files]), sys.stderr)
    return 3


def _witness_operation_lines(session, operation, text):
    candidates = session["candidates"]
    operations = [contract["effect"]["operation_id"] for contract in candidates]
    if operation is None:
        yield text["witness_history"]
    for index in _operation_indices(operations, operation):
        domain = candidates[index]["candidate"]
        key, field = STATE_FIELDS[domain]
        snapshot = session["rounds"][index]["after"]
        state = _snapshot_text(_snapshot_fields(snapshot, key, field), field, text,
                               receipts=snapshot["receipts"] if operation is not None else None)
        yield f"{text[domain]} · {text['operation']} {operations[index]}"
        readback = f"  {text['execution_readback']} · {state}"
        if operation is None:
            yield readback
            if domain == "order":
                yield from _refund_input(session, text)
        else:
            yield _operation_trace(session["events"], operation, index + 1, text)
            yield from (_refund_input(session, text) if domain == "order"
                        else _configuration_return(session, operation, text))
            yield readback
        if domain == "order":
            yield f"  {text['refund_at_execution']} {_amount(snapshot['order'], 'refunded_minor', text)}"
    if operation is None:
        yield text["witness_focus"]


def _summary(result, locale, artifact, witness=None, operation=None, receipt=None):
    text = SUMMARY_TEXT[locale]
    status = result["status"]
    assessment = result.get("assessment")
    if witness is None:
        role = "investigation" if assessment is not None else "original_witness"
        lines = [f"{text[role]} · {text[status]} [{status}]",
                 f"{text['session']} {result['session_id']}", f"SHA-256 {result['sha256']}"]
    else:
        files = _paired_file_lines(text, ("investigation", "original_witness"), result, witness)
        lines = [f"{text['matched_witness']} [WITNESS_MATCHED]", *files]
    lines.append(f"{text['issuer']} [{result['issuer']}]")
    if status == "CONTENT_CHECKED_LOCAL":
        lines.append(text["anchor"])
    if receipt is not None:
        operation, match = _receipt_focus(receipt, text, artifact)
        lines.append(match)
    if assessment is None:
        lines.extend(_witness_operation_lines(artifact["session"], operation, text))
        return "\n".join([*lines, text["witness"]])
    session = artifact["session"]
    saved = {reading["operation"]: reading["snapshot"] for reading in artifact["readings"]}
    lines.extend((f"{text['recorded']} {assessment['recorded_status']}", text["readback"]))
    show_receipts = operation is not None
    if show_receipts:
        lines.append(text["focused_scope"])
    domains = assessment["domains"]
    for index in _operation_indices([row["operation"] for row in domains], operation):
        domain = domains[index]
        effect = domain["effect"]
        operation_id = domain["operation"]
        lines.append(f"{text[domain['domain']]} · {text[effect]} [{effect}] · {text['operation']} {operation_id}")
        lines.append(_operation_trace(session["events"], operation_id, index + 1, text))
        execution = _execution_snapshot(session, domain["domain"])
        lines.extend(_readback_lines(domain, execution, saved[operation_id], text,
                                     show_receipts=show_receipts))
        if domain["gaps"]:
            gaps = ", ".join(f"{text[gap]} [{gap}]" if gap in text else gap for gap in domain["gaps"])
            lines.append(f"  {text['gaps']} · {gaps}")
        if domain["domain"] == "order":
            lines.append(_refund_amounts(execution, saved[operation_id], text, show_receipts=show_receipts))
            lines.extend(_refund_input(session, text))
        elif domain["domain"] == "ops":
            lines.extend(_configuration_return(session, operation_id, text))
    completion = assessment["task_completion"]
    action = assessment["next"]
    if witness is None:
        lines.extend((f"{text[completion]} [{completion}]", f"{text[action]} [{action}]"))
    elif witness["status"] == "CONTENT_CHECKED_LOCAL":
        lines.append(text["witness_anchor"])
    needs_readback = _needs_readback(assessment)
    if needs_readback:
        lines.append(text["review"])
    if needs_readback or action == "MANUAL_REVIEW_NO_REPLAY":
        lines.append(text["pause"])
    return "\n".join(lines)


def _print_summary(summary, args, artifact, first, second=None):
    if not args.handoff:
        _print_text(summary, sys.stdout)
        return

    text = SUMMARY_TEXT[args.summary]
    role = "first" if args.compare is not None else "investigation" if "assessment" in first else "original_witness"
    kind, value = ("operation", args.operation) if args.receipt is None else ("receipt", args.receipt)
    # Encode the exact ID as JSON so a receipt with line breaks stays on one command line.
    identifier = json.dumps(value).replace("'", "''")
    command = ["& $py -B -m runtime.runproof_runtime.effectwitness.competition_agent_verify_file",
               "--summary", args.summary, f"('--{kind}=' + (ConvertFrom-Json -InputObject '{identifier}'))",
               "--expected-sha256", first["sha256"]]
    lines = [summary, "", text["repeat_check"], text["share_check"],
             f"{text['source_map_sha256']} {digest(artifact['session']['source'])}"]
    if args.source_commit:
        commit = args.source_commit[0].lower()
        lines.append(f"{text['used_commit']} {commit}")
        command.extend(("--source-commit", commit))
    else:
        lines.append(text["find_source"])
    lines.append(text["set_primary_path"].format(role=text[role]))
    if second is not None:
        option, other_role = ("compare", "second") if args.compare is not None else ("witness", "original_witness")
        lines.append(text["set_other_path"].format(role=text[other_role]))
        command.extend((f'"--{option}=$otherFile"', f"--{option}-sha256", second["sha256"]))
    lines.append(" ".join([*command, "--", "$file"]))
    _print_text("\n".join(lines), sys.stdout)


def _report_pair_mismatch(first_session, second_session):
    for key in ("session_id", "owner_id", "request_id"):
        if first_session[key] != second_session[key]:
            return key, None
    # Each event chain is independently checked. A retained prefix is allowed.
    for left, right in zip(first_session["events"], second_session["events"]):
        if left != right:
            return "events", left["seq"]
    return None


def _comparison(first, first_report, second, second_report):
    result = {"status": "COMPARED", "session_id": first["session_id"]}
    for name, checked in (("first", first), ("second", second)):
        assessment = checked["assessment"]
        result[name] = {key: checked[key] for key in ("status", "sha256", "issuer")} | {
            key: assessment[key] for key in ("recorded_status", "task_completion", "next")
        }
        result[name]["needs_readback"] = _needs_readback(assessment)
    # Verification binds both assessments and readings to the same frozen operation order.
    paired = zip(first["assessment"]["domains"], first_report["readings"],
                 second["assessment"]["domains"], second_report["readings"], strict=True)
    domains = []
    for left, left_reading, right, right_reading in paired:
        domain = left["domain"]
        key, field = STATE_FIELDS[domain]
        left_snapshot, right_snapshot = left_reading["snapshot"], right_reading["snapshot"]
        status, changes = "UNAVAILABLE", []
        if left_snapshot is not None and right_snapshot is not None:
            changes = _readback_changes(left_snapshot, right_snapshot, key)
            status = "CHANGED" if changes else "UNCHANGED"
        domains.append({
            "domain": domain, "operation": left["operation"], "status": status, "changes": changes,
            "first": {"effect": left["effect"], "readback": _snapshot_fields(left_snapshot, key, field),
                      "error": left_reading["error"]},
            "second": {"effect": right["effect"], "readback": _snapshot_fields(right_snapshot, key, field),
                       "error": right_reading["error"]},
        })
    return result | {"domains": domains}


def _receipts_by_id(receipts):
    indexed = {}
    for receipt in receipts:
        receipt_id = receipt.get("receipt_id")
        if not isinstance(receipt_id, str) or not receipt_id.strip() or receipt_id in indexed:
            return None
        indexed[receipt_id] = receipt
    return indexed


def _field_difference_lines(before, after, fields, text, other_key):
    lines = []
    remaining_before, remaining_after = before.copy(), after.copy()
    for field, label in fields.items():
        old, new = (json.dumps(value) if type(value) in (str, int) else text["unknown_value"]
                    for value in (before.get(field), after.get(field)))
        if old != new:
            lines.append(f"      {text[label]} {old} → {new}")
            remaining_before.pop(field, None)
            remaining_after.pop(field, None)
    if canonical(remaining_before) != canonical(remaining_after):
        lines.append(f"      {text[other_key]}")
    return lines


def _receipt_difference_lines(first, second, domain, text):
    left, right = _receipts_by_id(first), _receipts_by_id(second)
    if left is None or right is None:
        return [f"    {text['receipt_ids_unmatched']}"]
    lines = []
    for receipt_id in sorted(left.keys() | right.keys()):
        name = json.dumps(receipt_id)
        if receipt_id not in right:
            lines.append(f"    {text['receipt_only_a']} · {name}")
        elif receipt_id not in left:
            lines.append(f"    {text['receipt_only_b']} · {name}")
        elif canonical(left[receipt_id]) != canonical(right[receipt_id]):
            lines.append(f"    {text['receipt_fields_differ']} · {name}")
            lines.extend(_field_difference_lines(
                left[receipt_id], right[receipt_id], RECEIPT_FIELDS[domain], text, "receipt_other_fields",
            ))
    # A receipt difference was verified before summary rendering. Equal entries by ID leave only ordering.
    return lines or [f"    {text['receipt_order_differs']}"]


def _comparison_summary(result, locale, file_relation, first_report, second_report, operation=None, receipt=None):
    text = SUMMARY_TEXT[locale]
    lines = [f"{text['comparison']} · {text['session']} {result['session_id']}", text["comparison_order"],
             text[file_relation], text["check_collection"]]
    for name in ("first", "second"):
        check = result[name]
        lines.append(f"{text[name]} · SHA-256 {check['sha256']} · {text[check['status']]} [{check['status']}]")
        completion = check["task_completion"]
        action = check["next"]
        lines.extend((f"  {text['recorded']} {check['recorded_status']} · {text[completion]} [{completion}]",
                      f"  {text[action]} [{action}]"))
    if receipt is not None:
        operation, match = _receipt_focus(receipt, text, first_report, second_report)
        lines.append(match)
    first_readings, second_readings = first_report["readings"], second_report["readings"]
    show_receipts = operation is not None
    if show_receipts:
        lines.append(text["focused_scope"])
    rows = result["domains"]
    for index in _operation_indices([row["operation"] for row in rows], operation):
        row, left, right = rows[index], first_readings[index], second_readings[index]
        domain = row["domain"]
        lines.append(f"{text[domain]} · {text['operation']} {row['operation']}")
        key, field = STATE_FIELDS[domain]
        for name, saved, report in (("first", left, first_report), ("second", right, second_report)):
            reading = row[name]
            effect = reading["effect"]
            if reading["readback"] is None:
                value = f"{text['no_saved_readback']} [{reading['error']}]"
            else:
                value = _snapshot_text(reading["readback"], field, text,
                                       receipts=saved["snapshot"]["receipts"] if show_receipts else None)
            lines.append(f"  {text[name]} · {text[effect]} [{effect}] · {value}")
            if domain == "order":
                execution = _execution_snapshot(report["session"], domain)
                lines.append("  " + _refund_amounts(execution, saved["snapshot"], text, show_receipts=show_receipts))
                # The saved readbacks can agree even when only one trace reached the next observation.
                lines.extend("  " + line for line in _refund_input(report["session"], text))
            elif domain == "ops":
                session = report["session"]
                lines.append("  " + _operation_trace(session["events"], row["operation"], index + 1, text))
                lines.extend("  " + line for line in _configuration_return(session, row["operation"], text))
        outcome = text[row["status"]]
        if row["changes"]:
            outcome += f" · {_changes_text(row['changes'], text)}"
        lines.append(f"  {outcome}")
        if "STATE" in row["changes"]:
            lines.append(f"    {text['state_fields_differ']}")
            lines.extend(_field_difference_lines(
                left["snapshot"][key], right["snapshot"][key], STATE_DETAIL_FIELDS[domain], text, "state_other_fields",
            ))
        if "RECEIPTS" in row["changes"]:
            lines.extend(_receipt_difference_lines(left["snapshot"]["receipts"], right["snapshot"]["receipts"], domain, text))
    files = (result["first"], result["second"])
    needs_readback = any(check["needs_readback"] for check in files)
    if needs_readback:
        lines.append(text["review"])
    if needs_readback or any(check["next"] == "MANUAL_REVIEW_NO_REPLAY" for check in files):
        lines.append(text["pause"])
    return "\n".join(lines)


def _committed_verifier(commit, resources):
    source, location = None, None

    def check(raw, anchor):
        nonlocal source, location
        if len(raw) > MAX_WITNESS or (anchor is not None and sha256(raw).hexdigest() != anchor):
            raise ValueError("WITNESS_DIGEST")
        declared = artifact_source(raw)
        if source is None:
            try:
                source = commit_source(commit)
            except CandidateUnavailable as error:
                raise ValueError("SOURCE_COMMIT_UNAVAILABLE") from error
        if declared != source:
            raise ValueError("SOURCE_COMMIT_MISMATCH")
        if location is None:
            try:
                location = resources.enter_context(runtime_snapshot(runtime_archive(commit), "agent-verify-"))
            except (BadZipFile, CandidateUnavailable, OSError) as error:
                raise ValueError("HISTORICAL_VERIFIER_UNAVAILABLE") from error
        return verify_in_snapshot(location, raw, anchor)

    return check


def _checked_file(artifact, anchor, locale, check, report=None):
    try:
        with artifact.open("rb") as stream:
            raw = stream.read(MAX_WITNESS + 1)
    except OSError as error:
        missing = isinstance(error, FileNotFoundError) and report is not None
        _reject("INVALID_INPUT", "ARTIFACT_UNREADABLE", locale, "handoff_file_missing" if missing else None, report)
        return None
    try:
        result = check(raw, anchor)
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
        _reject("REJECTED", reason, locale, hint_key, report)
        return None
    return result, raw


def _comparison_failure(locale, first=None, second=None, mismatch=None):
    if locale:
        text = SUMMARY_TEXT[locale]
        files = _paired_file_lines(text, ("first", "second"), first, second)
        lines = [text["comparison_incomplete"], *files]
        if mismatch is not None:
            key, seq = mismatch
            lines.append(text[f"pair_{key}"].format(seq=seq))
        _print_text("\n".join(lines), sys.stderr)
    return 3


def _compare_files(first, raw, args, check):
    if "assessment" not in first:
        _reject("REJECTED", "INVESTIGATION_REQUIRED", args.summary, report="first")
        return _comparison_failure(args.summary)
    checked = _checked_file(args.compare, args.compare_sha256, args.summary, check, "second")
    if checked is None:
        return _comparison_failure(args.summary, first)
    second, other_raw = checked
    if "assessment" not in second:
        _reject("REJECTED", "INVESTIGATION_REQUIRED", args.summary, report="second")
        return _comparison_failure(args.summary, first)
    first_report, second_report = json.loads(raw), json.loads(other_raw)
    mismatch = _report_pair_mismatch(first_report["session"], second_report["session"])
    if mismatch is not None:
        _reject("REJECTED", "REPORT_PAIR_MISMATCH", args.summary)
        return _comparison_failure(args.summary, first, second, mismatch)
    comparison = _comparison(first, first_report, second, second_report)
    if args.summary:
        if raw == other_raw:
            file_relation = "same_file_bytes"
        elif canonical(first_report) == canonical(second_report):
            file_relation = "same_report_content"
        else:
            file_relation = "different_report_content"
        summary = _comparison_summary(comparison, args.summary, file_relation,
                                      first_report, second_report, args.operation, args.receipt)
        _print_summary(summary, args, first_report, first, second)
    else:
        print(json.dumps(comparison))
    return 0


def witness_matches_session(report, witness_raw):
    """Compare the original session after independent verification of both files."""
    return canonical(report["session"]) == canonical(json.loads(witness_raw)["session"])


def _check_witness(investigation, raw, args, check):
    if "assessment" not in investigation:
        _reject("REJECTED", "INVESTIGATION_REQUIRED", args.summary, report="investigation")
        return _handoff_failure(args.summary)
    checked = _checked_file(args.witness, args.witness_sha256, args.summary, check, "original_witness")
    if checked is None:
        return _handoff_failure(args.summary, investigation)
    witness, witness_raw = checked
    if "assessment" in witness:
        _reject("REJECTED", "ORIGINAL_WITNESS_REQUIRED", args.summary, report="original_witness")
        return _handoff_failure(args.summary, investigation)
    report = json.loads(raw)
    if not witness_matches_session(report, witness_raw):
        _reject("REJECTED", "WITNESS_PAIR_MISMATCH", args.summary)
        return _handoff_failure(args.summary, investigation, witness)
    if args.summary:
        summary = _summary(investigation, args.summary, report, witness, args.operation, args.receipt)
        _print_summary(summary, args, report, investigation, witness)
    else:
        print(json.dumps({"status": "WITNESS_MATCHED", "investigation": investigation, "witness": witness}))
    return 0


def _run(args, check):
    role = "investigation" if args.witness is not None else "first" if args.compare is not None else None
    checked = _checked_file(args.artifact, args.expected_sha256, args.summary, check, role)
    if checked is None:
        if args.witness is not None:
            return _handoff_failure(args.summary)
        if args.compare is not None:
            return _comparison_failure(args.summary)
        return 3
    result, raw = checked
    try:
        if args.compare is not None:
            return _compare_files(result, raw, args, check)
        if args.witness is not None:
            return _check_witness(result, raw, args, check)
        if args.summary:
            # The human summary uses the same bytes verified above.
            artifact = json.loads(raw)
            summary = _summary(result, args.summary, artifact, operation=args.operation, receipt=args.receipt)
            _print_summary(summary, args, artifact, result)
        else:
            print(json.dumps(result))
    except _FocusRejected as error:
        if error.detail:
            _print_text(error.detail, sys.stderr)
        return _reject("REJECTED", str(error), args.summary)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--expected-sha256")
    pair = parser.add_mutually_exclusive_group()
    pair.add_argument("--compare", type=Path, help="compare two verified investigations from the same session")
    pair.add_argument("--witness", type=Path, help="check a verified investigation against its original Agent Witness")
    parser.add_argument("--compare-sha256", help="independently saved SHA-256 of the file passed to --compare")
    parser.add_argument("--witness-sha256", help="independently saved SHA-256 of the file passed to --witness")
    parser.add_argument("--source-commit", action="append", default=[],
                        help="use the original verifier from a trusted matching local commit")
    parser.add_argument("--summary", choices=tuple(SUMMARY_TEXT),
                        help="show a readable summary or failure guidance in the selected language")
    focus = parser.add_mutually_exclusive_group()
    focus.add_argument("--operation", help="show details for an exact operation ID in the summary")
    focus.add_argument("--receipt", help="find the operation for an exact receipt ID in the summary")
    parser.add_argument("--handoff", action="store_true",
                        help="append a portable file verification command to a successful focused summary")
    args = parser.parse_args(argv)
    if args.operation is not None and args.summary is None:
        parser.error("--operation requires --summary")
    if args.receipt is not None and args.summary is None:
        parser.error("--receipt requires --summary")
    if args.handoff and (args.summary is None or (args.operation is None and args.receipt is None)):
        parser.error("--handoff requires --summary and one of --operation or --receipt")
    if args.compare is None and args.compare_sha256 is not None:
        parser.error("--compare-sha256 requires --compare")
    if args.witness is None and args.witness_sha256 is not None:
        parser.error("--witness-sha256 requires --witness")
    if not args.source_commit:
        return _run(args, verify)
    if len(args.source_commit) != 1 or not valid_commit(args.source_commit[0]):
        parser.error("--source-commit requires one full commit SHA")
    with ExitStack() as resources:
        return _run(args, _committed_verifier(args.source_commit[0].lower(), resources))


if __name__ == "__main__":
    raise SystemExit(main())
