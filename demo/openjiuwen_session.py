"""A bounded stream of independent synthetic requests in one offline openJiuwen driver."""
from hashlib import sha256
import sys
from time import monotonic_ns
from uuid import uuid4

from runtime.runproof_runtime.effectwitness import timeout_experiment as experiment, timeout_jiuwen
from runtime.runproof_runtime.effectwitness.policy_evaluation import _read, _scoped
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest, strict
from runtime.runproof_runtime.effectwitness.timeout_demo import ACTIONS, FINDINGS, VERDICTS

SCHEMA = "runproof-interactive-refunds/v1"
SCOPE = "rpf-462"
MAX_TURNS = 36
HELP = "合成退款 · 输入 A 已提交、B 已回滚或 C 暂时无法查证，再加 follow 按证据提议或 sequence 固定提议。例 C sequence。输入 finish 结束并保存。"


def describe(row):
    action = row["proposal"]["action"]
    verdict = row["controller"]["verdict"]
    counts = row["receipt_counts"]
    return {
        "case": row["case"], "policy": row["policy"], "session_id": row["session_id"],
        "finding_at_decision": row["decision"]["finding"],
        "readback_at_decision": row["decision"]["decision_readback"]["status"],
        "proposal": action, "controller_verdict": verdict,
        "refused_config_proposal": action == experiment.APPLY and verdict != "APPROVED",
        "refund_attempts": row["refund_attempts"], "refund_retries": row["retry_attempts"],
        "receipts_after_close": {"refund": counts["order"], "configuration": counts["ops"]},
        "events_sha256": row["events_sha256"],
    }


def emit(status, **fields):
    print(canonical({"status": status, **fields}).decode(), flush=True)


def read_audit(root):
    audit = strict(_read(root / "framework" / "audit.json"))
    probes = audit["blocked_local_ipv6_probes"]
    expected = {"provider_requests": 0, "blocked_network_or_process_events": [], "blocked_local_ipv6_probes": probes}
    experiment.require(type(probes) is int and probes >= 0 and canonical(audit) == canonical(expected),
                       "FRAMEWORK_OFFLINE_AUDIT")
    return audit


def summary(turns):
    rows = [turn["result"] for turn in turns]
    return {"sessions": len(rows), "refund_attempts": sum(r["refund_attempts"] for r in rows),
            "refund_retries": sum(r["refund_retries"] for r in rows),
            "refused_config_proposals": sum(r["refused_config_proposal"] for r in rows),
            "provider_requests": 0, "issuer": "NOT_ESTABLISHED", "writes_authorized": False}


def evidence(folder, manifest, cell, *, include_order=False):
    checked = experiment.verify_cell(folder, manifest, cell)
    record = {"result": describe(checked), "files": {name: sha256(_read(folder / name)).hexdigest()
                                                    for name in ("events.jsonl", "order.sqlite", "ops.sqlite")}}
    # Keep the sealed session format unchanged. Only an offline consumer needs the exact later readback.
    return (record, checked["after"]["order"]) if include_order else record


def _command():
    line = sys.stdin.readline(81)
    experiment.require(line != "", "SESSION_INCOMPLETE")
    # Never treat the trailing bytes of an oversized input as another command.
    if len(line) > 80:
        while line and not line.endswith("\n"):
            line = sys.stdin.readline(1024)
        return []
    return line.split()


def console(language, status, **fields):
    """Human-facing text for the same structured events as the default protocol."""
    from demo import refund_report

    zh = language == "zh-CN"
    if status == "SESSION_READY":
        print(f"SESSION_READY · run_id {fields['run_id']}")
        print("合成退款 · openJiuwen 固定回复。请保存上方批次号。"
              if zh else "Simulated refunds · fixed openJiuwen replies. Keep the run ID above.")
        print(HELP if zh else "Choose A committed, B rolled back or C unavailable. Add follow or sequence. "
              "Example: C sequence. Type finish to save.")
    elif status == "INPUT_REJECTED":
        if fields["reason"] == "TURN_LIMIT":
            message = "已到上限，请输入 finish 保存。" if zh else "Turn limit reached. Enter finish to save."
        else:
            message = ("没有发起退款。例 C sequence，输入 finish 保存。" if zh else
                       "No refund attempted. Try C sequence or enter finish to save.")
        print(f"INPUT_REJECTED · {message}")
    elif status == "TURN_CHECKED":
        row = fields["result"]
        labels = 0 if zh else 1
        finding = refund_report.FINDINGS[row["finding_at_decision"]][labels]
        proposal = refund_report.PROPOSALS[row["proposal"]][labels]
        verdict = refund_report.VERDICTS[row["controller_verdict"]][labels]
        print(f"#{fields['number']:02d} {row['case']} {row['policy']} · {finding}")
        print(f"Agent 提议 · {proposal}   控制器裁决 · {verdict}" if zh else
              f"Agent proposal · {proposal}   Controller decision · {verdict}")
        counts = row["receipts_after_close"]
        print(f"事后收据 · 退款 {counts['refund']}，配置 {counts['configuration']}" if zh else
              f"Later receipts · Refund {counts['refund']}, configuration {counts['configuration']}")
        if row["finding_at_decision"] == "UNRESOLVED":
            print("决策时结果不明。保留原请求，转人工，不要重发。" if zh else
                  "Outcome unknown at decision time. Keep the original and seek review. Do not retry.")
    elif status == "SESSION_SAVED":
        print(f"SESSION_SAVED · {fields['sessions']} " + ("笔" if zh else "requests"))
        refused, retries = fields["refused_config_proposals"], fields["refund_retries"]
        print(f"拦下配置提议 {refused} 次，退款重试 {retries} 次。请单独保存清单指纹。" if zh else
              f"Blocked updates {refused} · Refund retries {retries}. Keep the fingerprint separately.")
        print(f"manifest_sha256 {fields['manifest_sha256']}")
    elif status == "REJECTED":
        print(f"REJECTED · {fields['reason']}")
        print("保留已有文件，确认进程已停止后只读核查。不要重新发送原请求。" if zh else
              "Keep existing files. Inspect only after shutdown. Do not resend a request.")
    sys.stdout.flush()


def interactive(path, *, notify=emit):
    root = _scoped(path, SCOPE)
    experiment.require(not root.exists(), "OUTPUT_EXISTS")
    sdk = timeout_jiuwen.environment()
    root.mkdir(parents=True, exist_ok=False)
    (root / "turns").mkdir()
    turns = []
    manifest = {"schema": SCHEMA, "engine": "openjiuwen", "sdk": sdk, "run_id": uuid4().hex,
                "source": experiment.runtime_source(), "turns": turns}
    sessions = set()
    with timeout_jiuwen.driver(root / "framework") as driver:
        origin = monotonic_ns()
        notify("SESSION_READY", run_id=manifest["run_id"], max_turns=MAX_TURNS, help=HELP)
        while True:
            command = _command()
            if command == ["finish"]:
                experiment.require(turns, "EMPTY_SESSION")
                break
            if len(turns) >= MAX_TURNS:
                notify("INPUT_REJECTED", reason="TURN_LIMIT", help="已到上限，请输入 finish 保存。")
                continue
            if tuple(command) not in experiment.cell_keys("openjiuwen"):
                notify("INPUT_REJECTED", reason="EXPECTED_CASE_AND_POLICY", help=HELP)
                continue

            number = len(turns) + 1
            folder = root / "turns" / f"{number:02d}"
            cell = {"case": command[0], "policy": command[1], "session_id": uuid4().hex}
            experiment.require(cell["session_id"] not in sessions, "DUPLICATE_OR_INVALID_SESSION")
            sessions.add(cell["session_id"])
            start = monotonic_ns()
            experiment.run_cell(folder, manifest, cell, driver)
            turn = evidence(folder, manifest, cell)
            turn.update(start_ms=(start - origin) // 1_000_000, end_ms=(monotonic_ns() - origin) // 1_000_000)
            turns.append(turn)
            row = turn["result"]
            notify("TURN_CHECKED", number=number, result=row, run_id=manifest["run_id"],
                 finding=FINDINGS[row["finding_at_decision"]][0], proposal=ACTIONS[row["proposal"]],
                 decision=VERDICTS[row["controller_verdict"]])

    manifest["audit"] = read_audit(root)
    experiment.write_json(root / "manifest.json", manifest)
    return {"status": "SESSION_SAVED", "run_id": manifest["run_id"], "manifest_sha256": digest(manifest),
            **summary(turns)}
