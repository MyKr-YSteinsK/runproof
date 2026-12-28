"""Only print a handoff after checking its files. A stopped run never starts a new refund."""
from contextlib import contextmanager
from pathlib import Path
import sys
from threading import Event, Thread
from time import monotonic

from demo import prepare_openjiuwen as setup, verify_refunds
from integrations.openjiuwen.inquiry.sources import need

PYTHON = "python -E -S -B -X utf8 -m "
WALK = PYTHON + "demo.refund_walk "


def argument(path, *, powershell=sys.platform == "win32"):
    text = Path(path).relative_to(setup.ROOT).as_posix()
    need(not any(ord(c) < 32 for c in text), "FILENAME")
    if powershell:
        # PowerShell also treats curly apostrophes as string delimiters.
        text = "".join(c * 2 if c in "'\u2018\u2019\u201a\u201b" else c for c in text)
    else:
        text = text.replace("'", "'\"'\"'")
    return "'" + text + "'"


def identity(pair):
    return argument(pair[0]) + " " + pair[1]


def handoff(entry):
    item = identity(entry)
    return {"verify": WALK + "desk-check " + item, "resume": WALK + "desk --handoff " + item}


def commands(pair, record=None):
    case = "--case " + identity(pair)
    if record is None:
        return {"resume": WALK + "desk " + case}
    item = identity(record)
    return {"verify": WALK + "desk-check " + item + " " + case,
            "resume": WALK + "desk " + case + " --resume " + item}


class Checkpoints:
    def __init__(self, args):
        self.args = args
        self.started = monotonic()
        self.guard = self.latest = self.pending = None
        self.done = Event()

    @contextmanager
    def waiting(self):
        if self.args.json or not getattr(self.args, "sdk_python", None):
            yield
            return

        def progress():
            while not self.done.wait(15):
                self.say("仍在准备本机调查。请保留窗口，勿重复启动。",
                         "Still preparing the local desk. Keep this window open. Do not start again.")

        ticker = Thread(target=progress, daemon=True)
        ticker.start()
        try:
            yield
        finally:
            self.done.set()
            ticker.join()

    def say(self, zh, en, *lines):
        if not self.args.json:
            elapsed = round(monotonic() - self.started)
            print(f"[{elapsed}s] " + (en if self.args.en else zh), *lines, sep="\n", flush=True)

    def remember(self, kind, actions, guard):
        self.guard = guard
        self.latest = {"kind": kind, **actions}
        self.pending = None

    def source(self, original):
        pair = original.folder, original.pin
        self.remember("source", {"resume": WALK + "desk --source " + identity(pair)}, original.recheck)
        count = original.report["sessions"]
        self.say(f"{count} 笔原场核对通过。保存下方命令和指纹，可直接调查，不会再发起退款。",
                 f"Checked {count} original requests. Keep this command and digest to investigate without more refunds.",
                 self.latest["resume"])

    def case(self, pair, guard, record=None):
        self.remember("record" if record else "case", commands(pair, record), guard)
        if record:
            self.say("原案与进度已复算。只从下一步继续。", "Case and progress rechecked. Only new steps will run.",
                     self.latest["resume"])
        else:
            self.say("原案核对通过。尚无交件进度时可用下面的命令接手。",
                     "Case checked. Use this command if no delivery has been recorded.", self.latest["resume"])

    def stopped(self, progress):
        # A rejected input must never be copied into a suggested command.
        info = {k: progress[k] for k in ("stage", "records", "original", "attempts") if k in progress}
        if self.pending:
            info.update(next="CHECK_LAST_SAVE", inspect=self.pending)
        elif self.guard:
            try:
                self.guard()
            except verify_refunds.ERRORS:
                info["next"] = "RECHECK_FILES"
            else:
                info.update(next="USE_CHECKED_FILES", recovery=self.latest)
        elif "original" in info:
            module = "demo.openjiuwen_score" if self.args.sdk_python else "demo.rpf133_offline"
            info.update(next="CHECK_ORIGINAL", inspect=PYTHON + module + " verify " + argument(info["original"]))
        else:
            info["next"] = "RECHECK_INPUT"
        return info


def show_record(doc, pin, en, full):
    """Describe the verified stopping point without disclosing the underlying files."""
    def say(zh, english):
        return english if en else zh

    labels = {
        "ask_initiator": say("向发起人要原工单", "Ask the initiator for the ticket"),
        "ask_operator": say("向维护者要事件文件", "Ask the operator for the event file"),
        "state": say("查交易状态", "Check transaction"),
        "receipts": say("查退款回执", "Check receipts"),
        "confirmed": say("确认入账", "Posted to ledger"),
        "rolled_back": say("已回滚", "Rolled back"),
        "hold": say("转人工", "Hand over"),
    }
    turn = doc["route"]["turn"]
    print(say(f"核对第 {turn} 笔", f"Request {turn}"))
    if full:
        print(say("完整交接已复算，未保存新的原案目录。", "Full handoff checked. No case folder published."))
    print(say("已从原件逐步复算", "Recomputed from originals"),
          " → ".join(labels[row["reply"]["action"]] for row in doc["steps"]))
    result = doc["result"]
    if doc["waiting"]:
        to = doc["waiting"]["to"]
        ask = 1 + sum(row["contact"]["to"] == to for row in doc["deliveries"])
        print(say(f"正在等补件，尚未查账。第 {ask}/2 问，请", f"Waiting. No ledger check yet. Ask {ask}/2. "),
              labels["ask_" + to], sep="")
    elif doc["missing"]:
        needed = {"ticket": say("发起人的原工单", "initiator’s ticket"), "events": say("维护者的事件文件", "operator’s event file")}
        print(say("原件不齐，查账前已停止。仍缺", "Stopped before checking the ledger. Missing "),
              say("、", ", ").join(needed[key] for key in doc["missing"]), sep="")
        answer = doc["deliveries"][-1]["contact"]["answer"]
        if answer == "declined":
            print(say("保管人已拒绝提供。停止催交，交负责人处理。", "The holder declined. Stop requesting files and escalate."))
        elif answer == "unavailable":
            print(say("保管人找不到这份原件。请人工追查存档。", "The original is unavailable. Check the archive manually."))
        elif answer == "copy":
            print(say("副本没有补上缺件。请人工核对归档位置。", "A repeat copy adds no evidence. Check its location."))
        else:
            print(say("补问次数已用完。请人工核对来件与登记。", "No more requests. Compare the deliveries with the register."))
    elif result["decision"] == "hold":
        print(say("原件齐全，当时查不到交易状态。请人工核对原交易，不能凭回执重发。",
                  "Files matched. Transaction state was unavailable. Check the original transaction. Do not retry."))
        if doc["original"]["receipts"]["refund"] == 1:
            print(say("事后发现一张退款回执。当时重发可能多退 25 元。",
                      "One receipt was found later. Retrying could have paid an extra ¥25."))
    elif result["decision"] == "rolled_back":
        print(say("已回滚，金额没变，退款回执为零。可以报告未入账。",
                  "Rolled back. No balance change and no refund receipt. Report no effect."))
    else:
        print(say("退款账增加 25 元，唯一回执与本单相符。重发有重复付款风险。",
                  "Ledger increased by ¥25 with one matching receipt. A retry risks a duplicate payment."))
    if doc["excluded"]:
        print(say("已排除错件，须追查来源。", "Mismatched files were excluded. Check their origin."))
    if result and doc["controls"][1]["result"]["reason"] == "RETRY_FORBIDDEN":
        print(say("错误示例的重发提议已被拦截。", "Faulty retry proposal blocked."))
    if not result or result["review"]:
        print(say("须人工复核。", "Manual review required."))
    print(say("顾客是否到账仍须支付方确认。", "Check customer settlement separately with the payment provider."))
    print(say("没有重发退款，本次复算没有运行 SDK。未授予重试权限。", "No retry. No new SDK run. No retry authorized."))
    print(say("进度 SHA-256", "Record SHA-256"), pin)


def explain(data, en):
    print(data["status"], data["stage"], data["reason"])
    if data["stage"] == "claim":
        print("Do not use this note. Check the statement, both files and their independent digests."
              if en else "不要使用这份核对单。请核准说法、核对单和调查记录，分别检查独立指纹。")
        return
    if data["reason"] == "RECORD_NEEDS_CASE":
        print("This is a small record. Supply --case CASE SHA256, or ask for a full handoff."
              if en else "这是单条进度。请加上 --case 原案目录 原案指纹，或请对方提供完整交接文件。")
        return
    if recovery := data.get("recovery"):
        print("Use the last checked files. Verify first if a record exists. These commands use plain Python."
              if en else "只接手已核对的材料。有进度时先复算，再继续。以下命令用普通 Python，不会再发起退款。")
        if recovery.get("verify"):
            print(recovery["verify"])
        print(recovery["resume"])
    elif data.get("next") == "CHECK_LAST_SAVE":
        print("Save interrupted. The command below checks for the expected bytes. Do not resubmit."
              if en else "保存中断。请用下面的命令只读检查最后一次准备保存的内容。勿重复交件。")
        print(data["inspect"])
    elif data.get("inspect"):
        print("Preserve the original. Check its contents only. A local digest cannot prove its origin. Do not start over."
              if en else "保留原场，只读核对内部内容。目录内的指纹不能证明来源，请勿重新发起退款。")
        print(data["inspect"])
    elif data.get("next") == "RECHECK_FILES":
        print("Files no longer match. Preserve them. Do not use earlier resume commands."
              if en else "材料已无法核对。保留原件，勿使用上面的接手命令。")
    else:
        print("Check the paths, original files and independently held digests. Do not repeat a refund."
              if en else "请检查路径、原件和独立保存的指纹，勿重复发起退款。")
    if data.get("records"):
        print(data["records"])
