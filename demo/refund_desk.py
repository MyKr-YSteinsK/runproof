"""A custodian supplies one registered original at a time. Only the host has file access."""
from contextlib import nullcontext
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from types import SimpleNamespace
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import prepare_openjiuwen as setup, refund_case, refund_relay_files as files
from demo import refund_desk_recovery as recovery, refund_desk_server as server, refund_scenarios, verify_refunds
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import refund_consult as consult, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need, strict

MAX_ROUNDS = 100


def arguments(modes):
    serve = modes.add_parser("desk", allow_abbrev=False, help="investigate as each original arrives on localhost")
    refund_case.display_options(serve)
    source = serve.add_mutually_exclusive_group(required=True)
    source.add_argument("--new", action="store_true", help="create one fresh synthetic comparison")
    source.add_argument("--source", action=io.Once, nargs=2, metavar=("ORIGINAL", "SHA256"),
                        help="investigate an existing three- or six-cell comparison without new refunds")
    source.add_argument("--case", action=io.Once, nargs=2, metavar=("CASE", "SHA256"))
    serve.add_argument("--resume", action=io.Once, nargs=2, metavar=("RECORD", "SHA256"))
    serve.add_argument("--sdk-python", action=io.Once, type=Path, help="verified local openJiuwen only")
    serve.add_argument("--out", action=io.Once, type=Path, help="new folder under .local for immutable records")
    check = modes.add_parser("desk-check", allow_abbrev=False, help="reconstruct all desk steps from the original case")
    refund_case.display_options(check)
    check.add_argument("file", metavar="RECORD")
    check.add_argument("pin", metavar="SHA256")
    check.add_argument("--case", required=True, action=io.Once, nargs=2, metavar=("CASE", "SHA256"))


def load(entry, expected):
    path, pin = entry
    need(PIN.fullmatch(pin), "CHECK_DIGEST")
    raw = files.read(path, desk.LIMIT)
    need(sha256(raw).hexdigest() == pin, "WRONG_RECORD")
    doc = strict(raw)
    need(canonical(doc) == raw and doc["case_sha256"] == expected, "RECORD_BINDING")
    return doc


def open_case(pair, progress):
    folder, pin = pair
    progress["stage"] = "case"
    before = files.case_files(pair)
    _, saved, primary, source = refund_case.verified_original(folder, pin, progress)

    def guard():
        need(files.case_files(pair) == before, "SOURCE_CHANGED")

    @lru_cache(maxsize=6)
    def at(cell):
        return refund_scenarios.source_pair(source, cell, primary if cell == saved["cell"] else None)

    guard()
    return desk.Originals(pin, saved["cells"], source.events, at), saved["turn"], guard


def describe(doc):
    result = doc["result"]
    return {"finished": bool(result), "turn": doc["route"]["turn"], "result": result,
            "steps": [s["reply"]["action"] for s in doc["steps"]], "observed": doc["observed"],
            "review": result is None or result["review"],
            "recorded_sdk_calls": sum(map(len, doc["dispatches"])), "controls": doc["controls"],
            "new_refund_attempts": 0, "provider_requests": 0, "writes_authorized": False}


class Board:
    def __init__(self, case, guard, folder, pair, agent, args, attempts, checkpoints=None):
        self.case, self.guard, self.folder, self.agent = case, guard, folder, agent
        self.args, self.attempts = args, attempts
        self.rounds, self.stopped = 0, False
        self.path = self.doc = self.pin = None
        self.replayed_steps = self.replayed_calls = 0
        self.pair, self.checkpoints = pair, checkpoints or recovery.Checkpoints(args)

    def publish(self, doc, new=False, *, resumed=False):
        self.guard()
        if new:
            self.rounds += 1
            self.replayed_steps = len(doc["steps"]) if resumed else 0
            self.replayed_calls = sum(map(len, doc["dispatches"])) if resumed else 0
        file = self.folder / f"round-{self.rounds:03d}-{len(doc['deliveries'])}.json"
        raw = canonical(doc)
        files.directory(self.folder)
        pin = sha256(raw).hexdigest()
        self.checkpoints.pending = recovery.commands(self.pair, (file, pin))["verify"]
        io.write_new(file, raw)
        need(files.read(file, desk.LIMIT) == raw, "RECORD_CHANGED")
        self.doc, self.path, self.pin = doc, file, pin
        self.checkpoints.remember("record", self.commands(), self.check)
        if not self.args.json:
            print(file, self.pin, sep="\n", flush=True)
        return self.snapshot()

    def commands(self):
        return recovery.commands(self.pair, (self.path, self.pin))

    def snapshot(self):
        route = self.doc["route"]
        return {"record": canonical(self.doc).decode(), "pin": self.pin, "round": self.rounds,
                "limit": MAX_ROUNDS, "attempts": self.attempts, "en": self.args.en,
                "engine": desk.engine(self.agent), "commands": self.commands(),
                "replayed": {"steps": self.replayed_steps, "calls": self.replayed_calls},
                "rows": [{"turn": r["turn"], "ref": r["request"][-6:]} for r in self.case.rows],
                "target": self.case.row(route["turn"])["request"][-6:]}

    def check(self):
        self.guard()
        need(files.read(self.path, desk.LIMIT) == canonical(self.doc), "RECORD_CHANGED")

    def command(self, data):
        def accept(ok, code="BAD_INPUT"):
            if not ok:
                raise server.Rejected(code)

        accept(not self.stopped, "DESK_CLOSED")
        accept(type(data) is dict)
        if data == {"op": "sync"}:
            self.check()
            return self.snapshot()
        op = data.get("op")
        accept(op in ("begin", "deliver", "stop"))
        accept(data.get("expect") == self.pin, "STALE_RECORD")
        if op == "stop":
            accept(set(data) == {"op", "expect"})
            self.stopped = True
            return {"stopped": True}
        if op == "begin":
            accept(set(data) == {"op", "turn", "start", "expect"})
            turn = data["turn"]
            accept(type(turn) is int and 1 <= turn <= len(self.case.rows) and data["start"] in desk.STARTS)
            accept(self.rounds < MAX_ROUNDS, "ROUND_LIMIT")
            self.check()
            return self.publish(desk.begin(self.case, turn, data["start"], self.agent), new=True)
        accept(set(data) == {"op", "item", "expect"})
        accept(self.doc["waiting"] is not None, "DECIDED")
        item = data["item"]
        accept(item in consult.NO_FILE or (type(item) is int and 1 <= item <= len(self.case.rows)))
        self.check()
        return self.publish(desk.deliver(self.case, self.doc, item, self.agent))


def emit(data, args):
    if args.json:
        print(canonical(data).decode(), flush=True)
        return
    if data["status"] == "DESK_READY":
        print("Open this local address" if args.en else "在本机浏览器打开", data["url"], sep="\n")
        print(("New synthetic requests " if args.en else "本次新建合成退款 ") + str(data["attempts"]))
        print("The desk closes after 45 minutes. Ctrl+C to end early." if args.en
              else "45 分钟后自动关闭，提前结束可按 Ctrl+C。")
        print("Keep the case and digest separately." if args.en else "保留原案和单独的指纹。")
        print(data["case"], data["case_sha256"], sep="\n", flush=True)
    elif data["status"] == "DESK_CHECKED":
        print("Recomputed from originals" if args.en else "已从原件逐步复算", " → ".join(data["steps"]))
        decisions = {"hold": ("交人工处理", "Hold"), "rolled_back": ("已回滚，未入账", "Rolled back"),
                     "confirmed": ("确认入账", "Credited")}
        if data["finished"]:
            print(decisions[data["result"]["decision"]][int(args.en)])
            if data["controls"][1]["result"]["reason"] == "RETRY_FORBIDDEN":
                print("Faulty retry proposal blocked." if args.en else "错误示例的重发提议已被拦截。")
        else:
            print("Awaiting a file. No decision yet." if args.en else "正在等补件，尚未处置。")
        if data["review"]:
            print("Manual review required." if args.en else "须人工复核。")
        print("No retry. No new SDK run." if args.en else "没有重发退款，本次复算没有运行 SDK。")
        print(data["record_sha256"])
    elif data["status"] == "DESK_ENDED":
        print(data["reason"])
        print("Recheck / reopen" if args.en else "复算 / 重开")
        print(data["commands"]["verify"], data["commands"]["resume"], sep="\n")
    else:
        recovery.explain(data, args.en)


def prepare(args, progress, checkpoints, sdk):
    """Turn an existing comparison or one new run into a case. Never retry either step."""
    from_file = not args.new
    if from_file:
        checkpoints.say("正在核对原场和独立指纹，不会新建退款。",
                        "Checking the original run and its digest. No new refunds.")
    elif sdk:
        checkpoints.say("正在核对 openJiuwen 环境并生成六笔合成退款，首次可能需要几分钟。请勿重复启动。",
                        "Checking openJiuwen and preparing six synthetic refunds. Allow a few minutes. Start only once.")
    else:
        checkpoints.say("正在生成三笔合成退款。", "Preparing three synthetic refunds.")

    def ready(original):
        progress["attempts"] = 0 if from_file else original.report["sessions"]
        checkpoints.source(original)
        if sdk:
            checkpoints.say("正在用 openJiuwen 的固定策略调查，未请求在线模型。",
                            "Investigating with a scripted openJiuwen policy. No online model.")
        else:
            checkpoints.say("正在用普通 Python 核对调查材料。", "Checking the investigation with plain Python.")

    options = SimpleNamespace(command="reuse" if from_file else "start", sdk_python=sdk, out=None)
    if from_file:
        options.source, options.expect_source_sha256 = args.source
    created = refund_case.run(options, progress, source_ready=ready,
                              choose_cell=lambda engine: "B-sequence" if engine == "openjiuwen" else "B-follow")
    return (created["folder"], created["case_sha256"]), created["refund_attempts_this_command"]


def serve(board, pages, args, pair, progress):
    try:
        listener = server.LocalDesk(board, pages)
    except OSError:
        # The first record is complete. Let the SDK finish and check its audit before reporting the error.
        return None
    with listener as host:
        progress["stage"] = "desk"
        board.checkpoints.done.set()
        emit({"status": "DESK_READY", "url": host.origin + "/#" + host.key, "case": str(pair[0]),
              "case_sha256": pair[1], "attempts": board.attempts, "records": str(board.folder),
              "record_sha256": board.pin, "commands": board.commands(), "engine": desk.engine(board.agent),
              "provider_requests": 0, "writes_authorized": False}, args)
        try:
            return host.listen()
        except KeyboardInterrupt:
            if board.checkpoints.pending:
                raise
            return "INTERRUPTED"


def execute(args, progress, checkpoints):
    check = args.command == "desk-check"
    resume = (args.file, args.pin) if check else args.resume
    sdk = getattr(args, "sdk_python", None)
    need(not resume or args.case, "RESUME_NEEDS_CASE")
    if sdk:
        need(sdk == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
    if not check:
        pages = server.assets()
        setup.local(setup.ROOT, ".local").mkdir(exist_ok=True)
        inputs = [] if args.new else [(args.case or args.source)[0]]
        folder = files.destination(args.out or setup.ROOT / ".local" / ("refund-desk-" + uuid4().hex), inputs)
    if args.case:
        pair = (files.directory(args.case[0]), args.case[1])
        attempts = 0
    else:
        pair, attempts = prepare(args, progress, checkpoints, sdk)
    need(PIN.fullmatch(pair[1]), "CHECK_DIGEST")
    progress.clear()
    progress.update(stage="record", attempts=attempts)
    if not check:
        checkpoints.say("正在核对原案和进度。", "Checking case and progress.")
    old = load(resume, pair[1]) if resume else None
    case, turn, guard = open_case(pair, progress)
    if old:
        progress["stage"] = "replay"
        replayed = desk.verify(case, old)

        def checked_record():
            need(canonical(load(resume, pair[1])) == canonical(replayed), "RECORD_CHANGED")
            guard()

        checked_record()
        if check:
            result = describe(replayed)
            emit({"status": "DESK_CHECKED", "record_sha256": digest(replayed),
                  "case_sha256": pair[1], "sdk_calls_this_command": 0, **result}, args)
            return 2 if result["review"] else 0
        checkpoints.case(pair, checked_record, (Path(resume[0]).absolute(), resume[1]))
    else:
        checkpoints.case(pair, guard)
    if sdk and args.case:
        progress["stage"] = "environment"
        refund_case.source.check_sdk(sdk)
    progress["stage"] = "destination"
    folder.mkdir()
    progress["records"] = str(folder)
    progress["stage"] = "engine"
    if sdk:
        checkpoints.say("正在准备 openJiuwen 处理新步骤。已保存的步骤只复算。",
                        "Loading openJiuwen for new steps. Saved steps are replayed only.")
    else:
        checkpoints.say("接下来的步骤由本机规则处理。", "New steps will use local rules.")
    with native.session(sdk, folder / "engine") if sdk else nullcontext() as agent:
        board = Board(case, guard, folder, pair, agent, args, attempts, checkpoints)
        if old:
            checked_record()
        board.publish(replayed if old else desk.begin(case, turn, "ticket", agent), new=True, resumed=bool(old))
        progress["stage"] = "open"
        reason = serve(board, pages, args, pair, progress)
        board.check()
        progress["stage"] = "audit"
    board.check()
    if reason is None:
        progress["stage"] = "open"
        raise ValueError("DESK_OPEN_FAILED")
    emit({"status": "DESK_ENDED", "reason": reason, "records": str(folder),
          "record_sha256": board.pin, "rounds": board.rounds, "commands": board.commands(),
          "provider_requests": 0, "writes_authorized": False, "refund_retries": 0}, args)
    return 0


def main(args):
    progress = {"stage": "input"}
    checkpoints = recovery.Checkpoints(args)
    try:
        with checkpoints.waiting(), ledger.verified_batch(fresh=args.fresh_tools):
            return execute(args, progress, checkpoints)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        if isinstance(exc, KeyboardInterrupt):
            reason = "INTERRUPTED"
        elif isinstance(exc, subprocess.TimeoutExpired):
            reason = "TIMEOUT"
        else:
            reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        emit({"status": "DESK_STOPPED", "reason": reason, "writes_authorized": False,
              **checkpoints.stopped(progress)}, args)
        return 3
