"""Only print a handoff after checking its files. A stopped run never starts a new refund."""
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread
from time import monotonic

from demo import prepare_openjiuwen as setup, verify_refunds
from integrations.openjiuwen.inquiry.sources import need

PYTHON = "python -E -S -B -X utf8 -m "
WALK = PYTHON + "demo.refund_walk "


def argument(path):
    text = Path(path).relative_to(setup.ROOT).as_posix()
    need(not any(ord(c) < 32 for c in text), "FILENAME")
    return "'" + text.replace("'", "''") + "'"


def identity(pair):
    return argument(pair[0]) + " " + pair[1]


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


def explain(data, en):
    print(data["status"], data["stage"], data["reason"])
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
