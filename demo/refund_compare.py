"""Take one or two synthetic refund cases through comparison, community review and offline handover."""
from pathlib import Path
import re
import subprocess
from types import SimpleNamespace
from uuid import uuid4

from community.openjiuwen import evidence, refund_ledger as ledger, review_refunds as io
from community.openjiuwen.examples import review_positions as reader
from demo import refund_case, refund_compare_query as query, refund_compare_view as view, refund_relay_files as files
from demo import refund_returns, refund_trial, refund_versions as versions, verify_refunds
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, fields, need

FORMAT = "runproof-refund-comparison-folder/v1"
MANIFEST = "manifest.json"


def folder_for(path):
    root = refund_case.source.six.REHEARSAL_ROOT
    dest = refund_case.experiment.scope(path or root / ("compare-" + uuid4().hex))
    need(dest.parent == root, "OUTPUT_DIRECT_CHILD")
    root.mkdir(parents=True, exist_ok=True)
    return files.destination(dest, [])


def received(pair):
    root = refund_case.experiment.scope(files.directory(pair[0]))
    raw = files.read(root / MANIFEST, 16384)
    need(evidence.digest(raw) == pair[1], "WRONG_FOLDER")
    doc = refund_trial.read_json(raw)
    fields(doc, "schema", "cases", "versions_sha256", "review_sha256", "inventory_sha256")
    need(doc["schema"] == FORMAT and type(doc["cases"]) is list and 1 <= len(doc["cases"]) <= 2,
         "FOLDER_FORMAT")
    need(all(type(h) is str and PIN.fullmatch(h) for h in [*doc["cases"], doc["versions_sha256"],
             doc["review_sha256"], doc["inventory_sha256"]]), "CHECK_DIGEST")
    # Only the count and digests are consumed. The sender cannot select a path or executable.
    pairs = [(root / f"case-{i}", h) for i, h in enumerate(doc["cases"], 1)]
    return root, pairs, (root / "versions", doc["versions_sha256"])


def case_bytes(pair):
    base = files.directory(pair[0])
    return {p.relative_to(base).as_posix(): h for p, h in files.case_files(pair).items()}


def copy_case(pair, checked, dest):
    source = files.directory(pair[0])
    dest.mkdir()
    for name, pin in sorted(checked.items()):
        if pin is None:
            (dest / name).mkdir()
        else:
            data = files.read(source / name, refund_case.source.LIMIT)
            need(evidence.digest(data) == pin, "SOURCE_CHANGED")
            io.write_new(dest / name, data)


def write_parts(folder, data):
    folder.mkdir()
    for name, raw in data.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        io.write_new(folder / name, raw)


def begin(args, progress):
    need(not (args.versions and (args.new or args.full)), "USE_EXISTING_CASES")
    need(args.new or 1 <= len(args.case) <= 2, "SOURCE_COUNT")
    dest = folder_for(args.out)
    progress["stage"] = "environment"
    view.template()
    tools = query.prepare(args.via or "offline")
    pairs = args.case
    if args.new:
        request = SimpleNamespace(command="start", cell=None, sdk_python=tools[0] if args.via == "openjiuwen" else None,
                                  out=None)
        with ledger.verified_batch(fresh=args.fresh_tools):
            original = refund_case.run(request, progress)
        pairs = [(original["folder"], original["case_sha256"])]
        progress.update(created_case=original, refund_attempts_this_command=original["refund_attempts_this_command"])
    return dest, pairs, args.versions, tools


def execute(args, progress):
    checking = bool(args.check)
    if checking:
        need(not (args.via or args.full or args.out or args.versions), "CHECK_ONLY")
        progress["stage"] = "manifest"
        dest, pairs, prior = received(args.check)
    else:
        dest, pairs, prior, tools = begin(args, progress)
    progress["stage"] = "cases"
    snapshots = [case_bytes(pair) for pair in pairs]
    if not checking:
        dest.mkdir()
    progress["stage"] = "versions"
    options = SimpleNamespace(case=pairs, check=prior, practice=not prior, full=args.full, every_step=False,
                              left=None, right=None, out=None if prior else dest / "versions",
                              json=args.json, en=args.en, fresh_tools=args.fresh_tools)
    folder, report, data, sides, work, unchanged = versions.reconstruct(options)
    need(report["state"] == "COMPLETE" and len(report["queues"]) == len(pairs), "NO_COMPLETE_QUEUE")
    need(snapshots == [case_bytes(pair) for pair in pairs], "SOURCE_CHANGED")
    progress.update(versions=str(folder), versions_sha256=digest(report), stage="query")
    if checking:
        replies = [files.read(dest / "review" / f"receipt-{i}.json", reader.LIMIT)
                   for i in range(1, len(pairs) + 1)]
    else:
        replies = [query.ask(q, data, tools, args.via or "offline") for q in report["queues"]]
    progress["stage"] = "review"
    review, pages = refund_returns.pages(report, data, sides, replies)
    need(review["state"] == "RECEIVED", "INCOMPLETE_REVIEW")
    pages["review.json"] = canonical(review)
    pins = [h for _, h in pairs]
    page = view.render(report, sides, review, pins)
    inventory = {"cases": snapshots, "versions": refund_case.source.fingerprints(data),
                 "review": refund_case.source.fingerprints(pages), "index": evidence.digest(page)}
    manifest = canonical({"schema": FORMAT, "cases": pins, "versions_sha256": digest(report),
                          "review_sha256": digest(review), "inventory_sha256": digest(inventory)})
    checksum = evidence.digest(manifest)
    if checking:
        need(checksum == args.check[1], "FOLDER_MISMATCH")
    else:
        progress["stage"] = "handover"
        unchanged()
        for i, (pair, snapshot) in enumerate(zip(pairs, snapshots, strict=True), 1):
            copy_case(pair, snapshot, dest / f"case-{i}")
        if prior:
            write_parts(dest / "versions", data)
        write_parts(dest / "review", pages)
        io.write_new(dest / "index.html", page)

    names = {"index.html", "versions", "review"}
    for i, (pin, original) in enumerate(zip(pins, snapshots, strict=True), 1):
        names.add(f"case-{i}")
        need(case_bytes((dest / f"case-{i}", pin)) == original, "CASE_CHANGED")
    versions.verify_tree(dest / "versions", data)
    versions.verify_tree(dest / "review", pages)
    need(files.read(dest / "index.html", len(page)) == page, "PAGE_CHANGED")
    unchanged()
    if checking:
        names.add(MANIFEST)
    need({p.name for p in files.directory(dest).iterdir()} == names, "FOLDER_FILES")
    if not checking:
        io.write_new(dest / MANIFEST, manifest)
    need(files.read(dest / MANIFEST, len(manifest)) == manifest, "FOLDER_CHANGED")
    return {"status": "COMPARISON_VERIFIED" if checking else "COMPARISON_READY", "synthetic": True,
            "folder": str(dest), "folder_sha256": checksum, "html": str(dest / "index.html"), "cases": pins,
            "versions_sha256": digest(report), "review_sha256": digest(review), "tools": work,
            "conditions": report["summary"]["conditions"], "summary": review["summary"], "groups": review["groups"],
            "queries_this_command": 0 if checking else sum(g["calls"] for g in review["groups"]),
            "created_case": progress.get("created_case"), "refund_attempts_this_command": progress["refund_attempts_this_command"],
            "refund_retries": 0, "provider_requests": 0, "review": True, "writes_authorized": False,
            "issuer_verified": False, "transport_verified": False}


def show(result, args):
    if args.json:
        print(canonical(result).decode())
        return

    def say(zh, en):
        print(en if args.en else zh)

    print(result["status"])
    if result["status"] == "COMPARISON_STOPPED":
        print(result["stage"], result["reason"])
        if result["reason"] == "QUERY_TIMEOUT":
            say("本机只读查询超时。原案和对照已保存，没有生成完整交接目录。",
                "The read-only query timed out. The case and comparison are available. Handover is incomplete.")
        if result.get("created_case"):
            case = result["created_case"]
            say("原案已生成。用下面的 --case 参数继续，不要再用 --new。",
                "Keep this case. Continue with --case instead of creating another run.")
            print("--case", case["folder"], case["case_sha256"], sep="\n")
        elif result.get("original"):
            refund_case.show({**result, "status": "CASE_STOPPED"}, args)
        elif args.check:
            say("保留收到的整份材料，核对目录和另传的指纹。请勿打开未经核验的页面。",
                "Keep the delivery. Check the folder and separate digest before opening any page.")
        elif result["stage"] == "environment":
            say("请检查原包和所选查询环境。尚未创建合成交易。",
                "Check the original package and environment. No synthetic run started.")
        else:
            say("保留已有记录，检查输入和指纹。输出须为新目录。", "Keep the inputs. Check their digests and use a new folder.")
        if not args.check and result.get("versions_sha256"):
            say("核对原案后可用新输出目录接着查这份对照。", "Keep this comparison and use a new destination.")
            print("--versions", result["versions"], result["versions_sha256"], sep="\n")
        return
    if args.check:
        say("已从原案复算两版、查询回件和页面。本次未启动查询助手。",
            "Rebuilt both versions, returned files and pages. No new helper queries.")
    else:
        method = result["groups"][0]["declared_transport"]
        n = result["queries_this_command"]
        say(f"本机只读查询 {method}，共 {n} 次。", f"Local read-only queries via {method}, {n} calls.")
    count, summary = result["conditions"], result["summary"]
    attempts = result["refund_attempts_this_command"]
    say(f'比较 {count} 组。有 {summary["retry_proposals"]} 条重发建议被拦。清单外另有 {summary["other_review"]} 组需复核。',
        f'{count} routes. Blocked {summary["retry_proposals"]} retry proposals. {summary["other_review"]} unlisted routes need review.')
    say(f"本次新建 {attempts} 笔合成退款，重发 0 次。仍需人工核对。",
        f"New synthetic refunds this time {attempts}. No retries. Manual review required.")
    print(Path(result["html"]).as_uri() + ("#en" if args.en else ""))
    say("交接整个目录，最后一行指纹请另传。", "Hand over the whole folder. Send the digest on the last line separately.")
    print(result["folder"], result["folder_sha256"], sep="\n")


def main(args):
    progress = {"stage": "input", "refund_attempts_this_command": 0}
    try:
        result = execute(args, progress)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError) as exc:
        code = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        if "original" in progress and not progress.get("created_case"):
            progress["refund_attempts_this_command"] = None
        show({"status": "COMPARISON_STOPPED", "reason": code, **progress,
              "provider_requests": 0, "writes_authorized": False}, args)
        return 3
    show(result, args)
    return 2
