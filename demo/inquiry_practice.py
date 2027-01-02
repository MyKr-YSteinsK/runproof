"""An offline practice page and a host-driven, one-action-at-a-time inquiry exchange."""
from hashlib import sha256
import os
from pathlib import Path
import re
from uuid import uuid4

from integrations.jiuwenswarm.saved_files import read_saved_file, require_received_directory
from integrations.openjiuwen.inquiry import practice
from integrations.openjiuwen.inquiry.session import Once, ROOT, make_dir, write_new
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need, strict

COMMANDS = ("practice", "turn", "recheck")
LIMIT = 256 * 1024


def add_commands(commands):
    page = commands.add_parser("practice", allow_abbrev=False, help="try the paired cases in an offline page")
    page.add_argument("--out", type=Path, action=Once, help="fresh directory under .local")
    page.add_argument("--sdk-python", type=Path, action=Once, help="trusted pinned SDK for 22 scripted inquiries")
    page.add_argument("--en", action="store_true", help="open in English")
    page.add_argument("--json", action="store_true", help="return the page location as JSON")
    turn = commands.add_parser("turn", allow_abbrev=False, help="share only prompt.json, accept one reply")
    source = turn.add_mutually_exclusive_group(required=True)
    source.add_argument("--trial", type=int, action=Once, help="paired condition 1–22")
    source.add_argument("--resume", nargs=2, metavar=("FOLDER", "PRIVATE_SHA256"), action=Once)
    turn.add_argument("--reply", nargs=2, metavar=("FILE", "SHA256"), action=Once)
    turn.add_argument("--out", type=Path, required=True, action=Once)
    check = commands.add_parser("recheck", allow_abbrev=False, help="verify a route or scripted trace offline")
    check.add_argument("file", type=Path)
    check.add_argument("sha256", help="digest saved separately when the file was created")


def _path(value):
    path = Path(value)
    need(".." not in path.parts and all(":" not in part for part in path.parts if part != path.anchor), "PATH")
    return Path(os.path.abspath(path))


def _read(path, pin, *, reply=False):
    path = _path(path)
    require_received_directory(ROOT, path.parent, allow_local_root=True)
    raw = read_saved_file(path, LIMIT if not reply else 4096)
    need(0 < len(raw) <= (LIMIT if not reply else 4096), "SIZE")
    need(type(pin) is str and PIN.fullmatch(pin) and sha256(raw).hexdigest() == pin, "WRONG_FILE")
    doc = strict(raw)
    need(type(doc) is dict and (reply or canonical(doc) == raw), "FORMAT")
    return doc


def _fresh(path, *, previous=None):
    path = _path(path)
    local = ROOT / ".local"
    need(path.is_relative_to(local) and path != local, "OUTPUT_SCOPE")
    if path.parent != local or os.path.lexists(local):
        require_received_directory(ROOT, path.parent, allow_local_root=True)
    need(not os.path.lexists(path), "OUTPUT_EXISTS")
    need(previous is None or not path.is_relative_to(previous), "INSIDE_PREVIOUS_TURN")
    for parent in path.parents:
        if parent == local:
            break
        need(not any(os.path.lexists(parent / name) for name in
                     ("private.json", "route.json", "case.json", "report.json", "register.json", "script.json",
                      "suite.json", "workflow.json")),
             "INSIDE_EVIDENCE")
    return make_dir(path)


def _summary(route):
    return {"trial": route["trial"], "actions": [s["action"] for s in route["steps"]],
            "proposal": route["proposal"], "expected": route["expected"], "missed": route["missed"],
            "assessment": route["assessment"], "score": route["score"], "handoff": route["handoff"]}


def turn(args, group):
    need(bool(args.resume) == bool(args.reply), "RESUME_AND_REPLY_REQUIRED_TOGETHER")
    previous = None
    if args.resume:
        previous = require_received_directory(ROOT, _path(args.resume[0]))
        private = _read(previous / "private.json", args.resume[1])
        prompt = _read(previous / "prompt.json", private.get("prompt_sha256"))
        files = practice.advance(group, private, prompt, _read(*args.reply, reply=True))
    else:
        files = practice.issue(practice.choose(group, args.trial), uuid4().hex, [])
    dest = _fresh(args.out, previous=previous)
    result = {"folder": str(dest), "files": {name: write_new(dest / name, obj) for name, obj in files.items()}}
    if "route.json" in files:
        return {**result, "status": "PROPOSAL_RECORDED", **_summary(files["route.json"])}
    return {**result, "status": "AWAITING_ACTION", "turn": files["prompt.json"]["turn"],
            "share_only": "prompt.json"}


def recheck(args, group):
    doc = _read(args.file, args.sha256)
    if doc.get("schema") == practice.SCRIPT:
        need(type(doc.get("reports")) is list and
             canonical(practice.script_record(group, doc["reports"])) == canonical(doc), "SCRIPT_MISMATCH")
        return {"status": "SCRIPT_REPLAY_VERIFIED", "cases": len(group), "sha256": args.sha256}
    route = practice.verify(group, doc)
    return {"status": "ROUTE_VERIFIED", "sha256": digest(route), **_summary(route)}


def page(args, group):
    if args.sdk_python:
        from demo.prepare_openjiuwen import layout
        from demo.refund_case_source import check_sdk
        need(args.sdk_python == layout(ROOT)["python"], "USE_PINNED_PROJECT_SDK")
        check_sdk(args.sdk_python)
    dest = _fresh(args.out or ROOT / ".local" / ("inquiry-" + uuid4().hex))
    script_pin = None
    if args.sdk_python:
        from integrations.openjiuwen.refund_ledger import session
        with session(args.sdk_python, dest / "framework") as agent:
            reports = [agent.run(case.source) for case in group]
        script_pin = write_new(dest / "script.json", practice.script_record(group, reports))
    data = practice.page_data(group) | {"sdk_trace_sha256": script_pin}
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    need(template.count("__INQUIRIES__") == 1, "TEMPLATE")
    content = canonical(data).decode("ascii").replace("<", "\\u003c")
    raw = template.replace("__INQUIRIES__", content).encode("utf-8")
    target = dest / "index.html"
    with target.open("xb") as out:
        need(out.write(raw) == len(raw), "INCOMPLETE_WRITE")
    return {"status": "PRACTICE_READY", "cases": len(group), "page": str(target),
            "url": target.as_uri() + ("#en" if args.en else ""), "page_sha256": sha256(raw).hexdigest(),
            "sdk_trace_sha256": script_pin, "totals": data["totals"]}


def dispatch(args):
    method = {"practice": page, "turn": turn, "recheck": recheck}[args.command]
    return method(args, practice.study()) | {"new_provider_requests": 0, "writes_authorized": False}


def error_code(exc):
    return str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Z_]{2,64}", str(exc)) else "INVALID_INPUT"


def describe(result, en):
    instructions = ("Open locally. Choose the next read, then make one proposal. No business writes."
                    if en else "在浏览器打开下面的地址，自己选要查的证据，再给出建议。不会重发业务请求。")
    lines = [instructions, result["url"]]
    if result["sdk_trace_sha256"]:
        lines.append("openJiuwen · script.json · SHA-256 " + result["sdk_trace_sha256"])
    return "\n".join(lines)
