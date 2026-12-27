"""Save once in a synthetic SQLite exercise, lose the reply, then investigate two observations offline."""
from contextlib import nullcontext
from hashlib import sha256
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from uuid import uuid4

from community.openjiuwen.review_refunds import Once, Parser
from demo import config_save_fixture as fixture
from integrations.config_center import save_evidence as evidence, save_flow as flow
from integrations.config_center.save_handoff import handoff_text, verified_handoff
from integrations.jiuwenswarm.saved_files import read_saved_file, require_received_directory
from integrations.openjiuwen.inquiry import bridge, config_history, imports, policy, ticket
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need, strict


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "runproof-banner-exercise/v1"
FILES = ("original-request.json", "intent.json", "dispatch-claim.json", "delivery.json", "snapshot.json",
         "initial.txt", "capture.txt", "initial-ticket.json", "capture-ticket.json")
LIMIT = 64 * 1024


def arguments():
    parser = Parser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest="command", required=True)
    start = actions.add_parser("start", help="new in-memory exercise only", allow_abbrev=False)
    start.add_argument("--after", choices=tuple(fixture.LATER), action=Once, help="later edit (default restore)")
    start.add_argument("--receipt", choices=fixture.RECEIPTS, action=Once, help="receipt visibility (default present)")
    start.add_argument("--separate-receipt", action="store_true",
                       help="withhold the receipt and save a separate custodian capture for later")
    start.add_argument("--out", type=Path, action=Once, help="fresh directory under .local")
    start.add_argument("--sdk-python", type=Path, action=Once, help="trusted locked SDK Python, no installation")
    check = actions.add_parser("verify", help="read an existing case without SDK or database", allow_abbrev=False)
    receive = actions.add_parser("receive", help="check a separate custodian capture", allow_abbrev=False)
    receive.add_argument("--reply", nargs=2, required=True, action=Once, metavar=("FILE", "SHA256"))
    receive.add_argument("--sdk-python", type=Path, action=Once, help="optional verified offline SDK for a new inquiry")
    output = receive.add_mutually_exclusive_group()
    output.add_argument("--out", type=Path, action=Once, help="new result under .local")
    output.add_argument("--ticket", nargs=2, action=Once, metavar=("FILE", "SHA256"),
                        help="only verify the revised ticket without writing files or starting an SDK")
    for cmd in (check, receive):
        cmd.add_argument("folder", type=Path, help="the received case directory under .local")
        cmd.add_argument("--expect-case-sha256", action=Once, type=str.lower, required=True)
    for cmd in (start, check, receive):
        mode = cmd.add_mutually_exclusive_group()
        mode.add_argument("--en", action="store_true")
        mode.add_argument("--json", action="store_true")
    return parser


def note_bytes(intent, snapshot, verdict):
    note = verified_handoff(verdict, intent["before"]["version"], digest(intent), digest(snapshot) if snapshot else None)
    return (handoff_text(note) + "\n").encode()


def projection(intent, snapshot):
    # Reuse the standard redacted inquiry. It does not contain a setting, comment or joint content digest.
    return imports._config_source(intent, digest(intent), snapshot, digest(snapshot) if snapshot else None)


def new_target(path, suffix, python):
    if python:
        from demo.refund_case_source import check_sdk
        check_sdk(python)
    target = Path(os.path.abspath(path)) if path else ROOT / ".local" / ("config-save-" + suffix)
    need(target.is_relative_to(ROOT / ".local") and target != ROOT / ".local", "OUTPUT_SCOPE")
    if target.parent == ROOT / ".local" and not os.path.lexists(target.parent):
        target.parent.mkdir()
    require_received_directory(ROOT, target.parent, allow_local_root=True)
    need(not os.path.lexists(target), "OUTPUT_EXISTS")
    target.mkdir()
    return target


def check_worker(framework):
    audit = strict(read_saved_file(framework / "sdk" / "audit.json", LIMIT))
    need(audit["blocked_network_or_process_events"] == [] and audit["provider_requests"] == 0, "SDK_BOUNDARY")


def create(path, later, receipt, python, *, custodian=None):
    need(custodian is None or receipt == "missing", "SEPARATE_RECEIPT_ONLY")
    identity = uuid4().hex
    target = new_target(path, identity, python)
    folder = target / "case"
    folder.mkdir()

    def investigate(intent, snapshot, result):
        stage = "capture" if snapshot else "initial"
        source, origin = projection(intent, snapshot)
        report = agent.run(source) if agent else None
        packet = ticket.issue(source, report=report, origin=origin)
        fixture.write(folder / (stage + "-ticket.json"), canonical(packet))
        fixture.write(folder / (stage + ".txt"), note_bytes(intent, snapshot, result))

    def export_reply(shot):
        destination = target / "custodian" / "snapshot.json"
        destination.parent.mkdir()
        custodian.update(path=str(destination), sha256=fixture.write(destination, canonical(shot)))

    framework = target / "framework"
    with bridge.worker(python, framework) if python else nullcontext() as agent:
        controller = fixture.exercise(folder, identity, later, receipt, investigate,
                                      custodian=export_reply if custodian is not None else None)
    if python:
        check_worker(framework)
    pins = {name: sha256(read_saved_file(folder / name, LIMIT)).hexdigest() for name in FILES}
    case = {"schema": SCHEMA, "identity": identity, "after": later, "receipt": receipt, "files": pins,
            "engine": policy.FIXTURE if python else policy.ADAPTIVE, "controller": controller}
    pin = fixture.write(folder / "case.json", canonical(case))
    return folder, pin


def check_dispatch(files, intent, body, controller):
    binding = {"requestNumber": intent["operation"]["number"], "intentSha256": digest(intent),
               "requestBodySha256": digest(body)}
    view = {"requestNumber": binding["requestNumber"], "intentSha256": binding["intentSha256"],
            "operation": "CONFIG_UPSERT", "state": flow.READY}
    claim = binding | {"proposal": flow.proposal_for(view, flow.SAVE)}
    delivery = {"state": flow.UNKNOWN, "httpStatus": None}
    expected = {"transport": delivery | {"decision": "DISPATCHED"}, "original_sends": 1,
                "retry": {"decision": "REFUSED", "reason": "UNKNOWN_PENDING"}}
    need(files["dispatch-claim.json"] == canonical(claim) + b"\n"
         and files["delivery.json"] == canonical(binding | delivery) + b"\n"
         and canonical(controller) == canonical(expected), "DISPATCH_RECORD_MISMATCH")


def check_ticket(raw, intent, snapshot, engine):
    source, origin = projection(intent, snapshot)
    packet = ticket.verify(strict(raw))
    need(raw == canonical(packet) and len(packet["entries"]) == 1, "TICKET_BYTES")
    item = packet["entries"][0]
    need(item["origin"] == origin and canonical(item["source"]) == canonical(source)
         and item["report"]["engine"] == engine, "TICKET_SOURCE_MISMATCH")
    report = item["report"]
    return {"actions": [row["action"] for row in report["steps"]], "proposal": report["proposal"],
            "decision": report["assessment"]["decision"], "handoff": item["handoff"]["status"]}


def _read_case(folder, pin):
    """Take hashes only as the starting point. Check the exercise contract and replay both inquiries."""
    need(PIN.fullmatch(pin), "INVALID_CASE_SHA256")
    require_received_directory(ROOT, folder)
    with os.scandir(folder) as entries:
        missing = set(FILES) | {"case.json"}
        for entry in entries:
            need(entry.name in missing, "UNEXPECTED_CASE_FILE")
            missing.remove(entry.name)
    need(not missing, "MISSING_CASE_FILE")
    raw = evidence._pinned_bytes(folder / "case.json", pin, read_bytes=read_saved_file)
    record = strict(raw)
    need(type(record) is dict and set(record) == {"schema", "identity", "after", "receipt", "files", "engine", "controller"}
         and record["schema"] == SCHEMA and canonical(record) == raw
         and isinstance(record["identity"], str) and re.fullmatch(r"[a-f0-9]{32}", record["identity"])
         and isinstance(record["after"], str) and record["after"] in fixture.LATER
         and record["receipt"] in fixture.RECEIPTS and record["engine"] in (policy.ADAPTIVE, policy.FIXTURE)
         and type(record["files"]) is dict and record["files"].keys() == set(FILES), "INVALID_CASE")
    files = {name: evidence._pinned_bytes(folder / name, record["files"][name], read_bytes=read_saved_file)
             for name in FILES}
    intent, body = fixture.inputs(record["identity"])
    need(files["intent.json"] == canonical(intent) and files["original-request.json"] == canonical(body),
         "ORIGINAL_INPUT_MISMATCH")
    check_dispatch(files, intent, body, record["controller"])
    shot = strict(files["snapshot.json"])
    observed = evidence.inspect_save(intent, shot)
    expected_receipt = None if record["receipt"] == "missing" else {
        "status": "MATCHING_RECEIPT", "result": intent["desired"]}
    expected = {"schema": evidence.SNAPSHOT, "target": intent["target"], "operation": intent["operation"],
                "current": fixture.state(3, *fixture.LATER[record["after"]]), "originalHistory": intent["desired"],
                "historyCount": 2, "namespaceRevision": 3, "receipt": expected_receipt}
    need(files["snapshot.json"] == canonical(expected), "CAPTURE_MISMATCH")
    stages = {}
    for stage, snapshot, verdict in (("initial", None, evidence.inspect_save(intent)), ("capture", shot, observed)):
        need(files[stage + ".txt"] == note_bytes(intent, snapshot, verdict), "HANDOFF_MISMATCH")
        stages[stage] = check_ticket(files[stage + "-ticket.json"], intent, snapshot, record["engine"])
    return files, {"status": observed["status"], "case_sha256": pin, "folder": str(folder), "after": record["after"],
            "receipt": record["receipt"], "engine": record["engine"], "stages": stages, "readback": observed,
            "settings": evidence.snapshot_settings(intent, observed, shot), "controller": record["controller"],
            "pins": record["files"], "synthetic": True, "provider_requests": 0,
            "issuer_verified": False, "writes_authorized": False}


def verify(folder, pin):
    return _read_case(folder, pin)[1]


def receive(folder, pin, args):
    """Keep the old case sealed. Only the custodian can provide the extra bytes."""
    need(not args.ticket or not args.sdk_python, "CHECK_WITHOUT_SDK")
    files, result = _read_case(folder, pin)
    need(result["receipt"] == "missing", "RECEIPT_ALREADY_PRESENT")
    path, expected = Path(os.path.abspath(args.reply[0])), args.reply[1].lower()
    reply = evidence._pinned_bytes(path, expected, read_bytes=read_saved_file)
    originals = config_history.Originals(files["intent.json"], reply, (files["snapshot.json"],))
    previous = strict(files["capture-ticket.json"])
    source, origin = originals.project()
    if args.ticket:
        file = Path(os.path.abspath(args.ticket[0]))
        packet = ticket.load(file, args.ticket[1].lower())
        need(canonical(packet["entries"][:-1]) == canonical(previous["entries"])
             and packet["entries"][-1]["report"]["engine"] in (policy.ADAPTIVE, policy.FIXTURE),
             "WRONG_CASE_PREFIX")
    else:
        options = dict(previous=previous, origin=origin, originals=originals)
        # Check the original files before starting a worker or creating output.
        packet = ticket.issue(source, **options)
        if args.out:
            out = Path(os.path.abspath(args.out))
            need(not out.is_relative_to(folder), "SEPARATE_OUTPUT")
        target = new_target(args.out, "reply-" + uuid4().hex, args.sdk_python)
        file = target / "ticket.json"
        if args.sdk_python:
            with bridge.worker(args.sdk_python, target / "framework") as agent:
                packet = ticket.issue(source, report=agent.run(source), **options)
            check_worker(target / "framework")
    info = ticket.summary(packet, originals=originals)
    need(info["scope"] == "ALL_CONFIG_ORIGINALS_RECHECKED", "TWO_CAPTURES_REQUIRED")
    if not args.ticket:
        need(fixture.write(file, canonical(packet)) == info["ticket_sha256"], "TICKET_WRITE")
    latest = info["observations"][-1]
    return {"status": "NEEDS_REVIEW" if info["assessment"]["review"] else latest["status"],
            "case_sha256": pin, "folder": str(folder), "ticket": str(file), "checked_only": bool(args.ticket),
            "reply": {"path": str(path), "sha256": expected}, "inquiry": info, "provider_requests": 0,
            "synthetic": True, "writes_authorized": False, "issuer_verified": False}


def receive_command(result, en):
    def safe_path(raw):
        path = Path(raw)
        if path.is_relative_to(ROOT / ".local"):
            relative = path.relative_to(ROOT).as_posix()
            if re.fullmatch(r"\.local/[A-Za-z0-9_./-]+", relative):
                return relative
        return None

    reply = result["reply"]
    folder, path = safe_path(result["folder"]), safe_path(reply["path"])
    cmd = ["python -E -S -B -X utf8 -m demo.config_save_case receive", folder,
           "--expect-case-sha256", result["case_sha256"], "--reply", path, reply["sha256"]]
    if "ticket" in result:
        cmd += ["--ticket", safe_path(result["ticket"]), result["inquiry"]["ticket_sha256"]]
    if all(cmd):
        print(*cmd, *(["--en"] if en else []))


def show_received(result, en):
    if "inquiry" not in result:
        print("Pause writes and retain both snapshots." if en else "先停写，保留两份快照，交原库维护者核对。")
        print(result["reason"], result.get("against", "–"), "↔", result["slot"])
        if "version" in result:
            print("Conflicting version" if en else "内容冲突的版本", result["version"])
        return
    info = result["inquiry"]
    print("Rechecked original and reply" if en else "原件与补件均已核对", "·", info["engine"])
    for item in info["observations"]:
        print(item["revision"], "·", item["reason"], "·", "v" + (item["current_version"] or "?"))
        print(evidence.settings_text(item["settings"], item, "en-US" if en else "zh-CN"))
    if result["status"] == "CONFIRMED_COMMITTED":
        print("The original save committed at version 2. Do not retry." if en else
              "第一份缺回执，后来补到第 2 版的原回执。确认原保存已提交，不要重发。")
    else:
        print("Pause writes and seek review." if en else "保持停写，转人工核对。")
    print("No new save. Issuer unverified." if en else "未执行保存，出具人身份仍需另行确认。")
    print(result["ticket"])
    print("ticket.json SHA-256", info["ticket_sha256"])
    if not result["checked_only"]:
        print("Verify with the original files" if en else "带上原件和补件，只读复核这份新工单")
        receive_command(result, en)


def show(result, en):
    def say(zh, english):
        print(english if en else zh)

    started = result["command"] == "start"
    if result["status"] == "REJECTED":
        print("REJECTED ·", result["reason"])
        say("保留目录和原件，核对输入。不要用重跑代替核验。", "Keep the files and check the inputs. Do not rerun a save to verify it.")
        return
    if result["command"] == "receive":
        show_received(result, en)
        return
    if started:
        say("本机合成练习 · 临时 SQLite 已关闭。没有连接 ConfigCenter。", "Synthetic exercise · Temporary SQLite closed. No ConfigCenter connection.")
    else:
        say("只读复核完成 · 没有重跑保存或调用 SDK。", "Read-only recheck complete · No save or SDK call.")
    if result["engine"] == policy.FIXTURE:
        say("调查记录标注为 openJiuwen 本地固定策略。", "The inquiry record identifies the scripted offline openJiuwen policy.")
    else:
        say("调查记录来自普通 Python 的按需查询规则。", "The inquiry used the local Python rules.")
    print(result["readback"]["requestNumber"])
    say("任务是把蓝色横幅改成绿色。保存时没有收到回复，首次调查暂停写入。",
        "The request was to turn a blue banner green. No reply arrived. The first investigation paused writes.")
    edit = {"restore": ("换回原内容", "restore the starting pair"), "keep": ("沿用目标内容", "keep both fields"),
            "note": ("只改说明", "edit the description"), "value": ("只换颜色", "change the color")}[result["after"]]
    say("练习中另一位操作者选择" + edit[0] + "。下面的判断只看调查材料。",
        "Exercise input for the other operator · " + edit[1] + ". Findings below use only the evidence.")
    translations = {"state": "查状态", "receipts": "查回执", "hold": "停手", "confirmed": "确认原提交"}
    for name, step in result["stages"].items():
        actions = step["actions"] if en else [translations[action] for action in step["actions"]]
        print(("Initial" if name == "initial" else "Capture") if en else ("首次" if name == "initial" else "补查"),
              "·", " → ".join(actions))
    locale = "en-US" if en else "zh-CN"
    print(evidence.SUMMARY[locale][result["status"]])
    if result["readback"]["originalVersion"]:
        say("原请求保存第 2 版，采集时是第 3 版。", "This request saved version 2. Version 3 was captured.")
    else:
        say("采集时是第 3 版。仅凭调查材料无法核实原请求保存的版本。", "Version 3 was captured. The evidence cannot establish the original save.")
    print(evidence.settings_text(result["settings"], result["readback"], locale))
    say("原请求只发一次，重试被拒。结果只说明采集时的情况。", "One recorded original dispatch, retry refused. The comparison is limited to capture time.")
    say("保留整个 case 目录，另存下面的指纹。", "Keep the entire case directory and retain this digest separately.")
    print(result["folder"])
    print("case.json SHA-256", result["case_sha256"])
    if started:
        relative = Path(result["folder"]).relative_to(ROOT).as_posix()
        if re.fullmatch(r"\.local/[A-Za-z0-9_./-]+", relative):
            say("在项目根目录复核这一次", "Recheck this case from the project root")
            print("python -E -S -B -X utf8 -m demo.config_save_case verify", relative,
                  "--expect-case-sha256", result["case_sha256"], *(["--en"] if en else []))
    if "reply" in result:
        say("原库保管人另存了一份带回执的快照。先核对来源与指纹，再接收。",
            "A custodian saved a second capture with the receipt. Check its source and digest before use.")
        print(result["reply"]["path"])
        print("snapshot.json SHA-256", result["reply"]["sha256"])
        print("capture-ticket.json SHA-256", result["pins"]["capture-ticket.json"])
        receive_command(result, en)


def main(argv=None):
    args = arguments().parse_args(argv)
    try:
        if args.command == "start":
            reply = {} if args.separate_receipt else None
            receipt = args.receipt or ("missing" if args.separate_receipt else "present")
            folder, pin = create(args.out, args.after or "restore", receipt, args.sdk_python, custodian=reply)
            result = verify(folder, pin)
            if reply is not None:
                result["reply"] = reply
        else:
            folder, pin = Path(os.path.abspath(args.folder)), args.expect_case_sha256
            result = receive(folder, pin, args) if args.command == "receive" else verify(folder, pin)
    except config_history.Conflict as conflict:
        result = conflict.result()
    except (OSError, ValueError, TypeError, KeyError, RecursionError, sqlite3.Error, subprocess.SubprocessError) as error:
        reason = str(error) if isinstance(error, ValueError) and re.fullmatch("[A-Z_0-9]{1,80}", str(error)) else "CHECK_CASE_FILES"
        result = {"status": "REJECTED", "reason": reason}
    result["command"] = args.command
    if args.json:
        print(canonical(result).decode())
    else:
        show(result, args.en)
    return evidence.EXIT[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
