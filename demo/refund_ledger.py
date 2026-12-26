"""Run the offline openJiuwen refund investigation. Verification alone uses plain Python."""
from argparse import Namespace
from pathlib import Path
import re
import sys

from community.openjiuwen import refund_ledger as ledger
from community.openjiuwen import review_refunds as review
from integrations.openjiuwen import refund_ledger as native

MAX_TURNS = 36


def command(line, completed, out):
    target = out / f"turn-{len(completed) + 1:02d}"
    if len(completed) >= MAX_TURNS:
        return None
    sample = re.fullmatch(r"(same|changed|missing|conflict)\s+([1-9][0-9]{0,12})", line)
    if sample and int(sample[2]) <= 10**12:
        return Namespace(mode="example", scenario=sample[1], cap_minor=int(sample[2]), out=target)
    supply = re.fullmatch(r"supply\s+([1-9][0-9]?)", line)
    if supply and int(supply[1]) <= len(completed):
        item = completed[int(supply[1]) - 1]
        if "example_original" in item:
            return Namespace(mode="supplement", folder=Path(item["folder"]), out=target,
                             expect_report_sha256=item["report_sha256"], original=Path(item["example_original"]))
    return None


def play(args):
    """Keep one SDK worker warm. Each turn has its own ReAct session and immutable output."""
    out = args.out
    ledger.need(not out.exists() and not out.is_symlink(), "OUTPUT_EXISTS")
    out.mkdir(parents=True)
    completed = []
    zh = args.language != "en-US"

    def say(cn, en):
        print(cn if zh else en, flush=True)

    say("正在准备 openJiuwen。本地合成退款，按工具返回选择下一步，模型请求为零。",
        "Starting openJiuwen. Synthetic refunds, offline tool selection, no model requests.")
    with native.session(args.sdk_python, out / "framework") as bridge:
        say("每笔 25 元，两个请求。输入场景和限额（分），如 same 4999 或 changed 5000。",
            "Two requests of CNY 25 each. Enter a case and cap in fen, e.g. same 4999 or changed 5000.")
        say("same 两版一致 / changed 旧金额不同 / missing 缺旧账 / conflict 同号冲突。输入 finish 结束。",
            "same / changed / missing / conflict. Enter finish to end the session.")
        print("SESSION_READY", flush=True)
        while True:
            line = sys.stdin.readline(81)
            ledger.need(line != "", "SESSION_INCOMPLETE")
            if len(line) > 80:
                while line and not line.endswith("\n"):
                    line = sys.stdin.readline(1024)
                line = ""
            line = line.strip()
            if line == "finish":
                break
            turn = command(line, completed, out)
            if not turn:
                if len(completed) >= MAX_TURNS:
                    say("已到上限，输入 finish 结束。", "Turn limit reached. Enter finish.")
                else:
                    say("输入无效，本轮未计算。试试 missing 5000。", "No check run. Try missing 5000.")
                print("INPUT_REJECTED", flush=True)
                continue
            result, report, case = review.execute(turn, lambda case, folder: native.run_session(bridge, case), native.ENGINE)
            completed.append(result)
            assessment = report["assessment"]
            exports = case["exports"]
            say(f"第 {len(completed)} 次 · " + ("需人工核对" if assessment["review"] else "登记范围内未见差异"),
                f"Turn {len(completed)} · " + ("Review required" if assessment["review"] else "No discrepancies in scope"))
            if assessment["history_block"] == "CURRENT_ID_CONFLICT":
                say("同号不同金额，合计及历史对照暂停。", "Conflicting receipt amounts. No reliable total or comparison.")
            else:
                tally = assessment["totals"][0]
                amount, excess = tally["observed_minor"], tally["excess_minor"]
                count, repeats = len(exports["current"]), assessment["repeat_notifications"]
                say(f"{count} 条通知中重复 {repeats} 条。合计 {amount} 分，超限 {excess} 分。",
                    f"{count} notifications, {repeats} repeated. Total {amount} fen, excess {excess} fen.")
                if "revisions" in assessment["unresolved"]:
                    for item in assessment["history"]["changed"]:
                        i, j = item["previous_rows"][0], item["current_rows"][0]
                        old, new = exports["previous"][i - 1][-1], exports["current"][j - 1][-1]
                        say(f"上次第 {i} 行 {old} 分，本期第 {j} 行 {new} 分。请核对修订原因。",
                            f"Prior row {i} had {old} fen. Current row {j} has {new}. Check why it changed.")
                if assessment["missing"]:
                    say(f"未收到旧账。输入 supply {len(completed)} 补入原件，再核对。",
                        f"Previous ledger missing. Enter supply {len(completed)} to supply it and recheck.")
            print(" → ".join(result["calls"]))
            print(result["html"])
            print(f"TURN_CHECKED {result['report_sha256']}", flush=True)
    summary = {"turns": len(completed), "reports": [row["report_sha256"] for row in completed],
               "engine": native.ENGINE, "provider_requests": 0, "writes_authorized": False}
    review.write_new(out / "session.json", ledger.encode(summary))
    say("各轮原件已分别保存。保留报告指纹。不要重发退款。", "Keep each fingerprint separately. Do not retry a refund.")
    print(f"SESSION_SAVED {len(completed)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(review.main(native, play))
