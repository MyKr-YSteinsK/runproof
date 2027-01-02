"""Investigate a synthetic refund timeout offline. Only desk starts a temporary local web page."""
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import prepare_openjiuwen as setup, refund_case, refund_relay_files as files, refund_scenarios as scenarios
from demo import refund_desk, refund_desk_review, refund_transfer as transfer, refund_trial, refund_walk_view as view, verify_refunds
from demo import refund_desk_bench, refund_desk_coach, refund_desk_context, refund_desk_lab, refund_desk_reply
from demo import refund_desk_drill, refund_desk_rescue, refund_desk_shift
from integrations.openjiuwen import answer_trial as client
from integrations.openjiuwen.inquiry import refund_contrast as contrast, refund_sheet as sheet, refund_walk as walk
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need, strict

LIMITS = {"walk.json": 65536, "questions.json": sheet.MAX_PAPER, "replies.json": sheet.MAX_ANSWERS,
          "index.html": 4 << 20}


def arguments():
    parser = io.Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="command", required=True)
    refund_desk.arguments(modes)
    refund_desk_review.arguments(modes)
    refund_desk_bench.arguments(modes)
    refund_desk_coach.arguments(modes)
    refund_desk_drill.arguments(modes)
    refund_desk_context.arguments(modes)
    refund_desk_rescue.arguments(modes)
    refund_desk_shift.arguments(modes)
    refund_desk_lab.arguments(modes)
    refund_desk_reply.arguments(modes)
    for command, help_text in (("start", "create one fresh synthetic comparison and open a practice set"),
                               ("open", "begin with an existing checked case, no new refunds"),
                               ("join", "use a participant's replies on the same questions"),
                               ("send", "preserve one route with its verified originals in a single JSON file"),
                               ("handoff", "prepare the investigation for the exact request in a finished route"),
                               ("compare", "compare two saved routes from the same round without changing either"),
                               ("check", "rebuild all four files and optionally replay one saved route")):
        p = modes.add_parser(command, help=help_text, allow_abbrev=False)
        refund_case.display_options(p)
        if command != "start":
            p.add_argument("--case", nargs=2, action=io.Once, required=True, metavar=("CASE", "SHA256"))
        if command in ("start", "open"):
            p.add_argument("--sdk-python", action=io.Once, type=Path, help="pinned offline project SDK only")
        if command in ("join", "check", "handoff", "send", "compare"):
            p.add_argument("--walk", nargs=2, action=io.Once, required=True, metavar=("WALK", "SHA256"))
        if command == "compare":
            for side in ("left", "right"):
                p.add_argument("--" + side, nargs=2, action=io.Once, required=True, metavar=("RECORD", "SHA256"))
        if command in ("open", "join"):
            p.add_argument("--out", action=io.Once, type=Path, help="new directory under .local")
        if command == "join":
            p.add_argument("--answer", nargs=2, action=io.Once, required=True, metavar=("REPLIES", "SHA256"))
        if command == "handoff":
            p.add_argument("--out", action=io.Once, type=Path, help="new direct child under .local/rpf-128-129")
        if command == "send":
            p.add_argument("--out", action=io.Once, type=Path, help="new transfer file under .local")
        if command in ("check", "handoff", "send"):
            p.add_argument("--progress", nargs=2, action=io.Once, required=command != "check",
                           metavar=("RECORD", "SHA256"))
    packed = modes.add_parser("compare-transfers", help="compare two handover files without publishing a restored folder",
                              allow_abbrev=False)
    refund_case.display_options(packed)
    for side in ("left", "right"):
        packed.add_argument("--" + side, nargs=2, action=io.Once, required=True, metavar=("TRANSFER", "SHA256"))
    receive_parser = modes.add_parser("receive", help="rebuild a single checked handover and resume the selected route",
                                      allow_abbrev=False)
    refund_case.display_options(receive_parser)
    receive_parser.add_argument("transfer_file", metavar="FILE", help="transfer JSON under .local")
    receive_parser.add_argument("transfer_pin", metavar="SHA256", help="digest retained separately by the sender")
    receive_parser.add_argument("--progress", nargs=2, action=io.Once, metavar=("NEWER", "SHA256"),
                                help="only a strict extension of this record")
    receive_parser.add_argument("--answer", nargs=2, action=io.Once, metavar=("REPLY", "SHA256"),
                                help="one external suggestion for the open step, never applied automatically")
    receive_parser.add_argument("--out", type=Path, action=io.Once, help="new direct child under .local/rpf-128-129")
    return parser


def compile_walk(pair, nonce):
    _, saved, selected, source = refund_case.verified_original(files.directory(pair[0]), pair[1], {})
    game = walk.Walk(nonce)

    def prepare(row):
        # Only verified, in-memory originals enter the worker. Number the shared walk on the caller.
        part = walk.Walk(nonce)
        cell = row["cell"]
        origin = scenarios.source_pair(source, cell, selected if cell == saved["cell"] else None)
        for number, condition in enumerate(scenarios.CONDITIONS, 1):
            part.add(row, number, scenarios.problem(origin, condition))
        return part

    for part in ledger.verified_map(prepare, saved["cells"]):
        game.extend(part)
    source.recheck()
    return game, saved


def workflow(sdk, paper, progress):
    # Only the anonymous handout crosses into the participant process. Keep its audit separate.
    folder = files.destination(setup.ROOT / ".local" / ("walk-sdk-" + uuid4().hex), [])
    folder.mkdir()
    progress.update(stage="workflow", audit=str(folder))
    question, reply = folder / "questions.json", folder / "replies.json"
    io.write_new(question, canonical(paper))
    with (folder / "workflow.log").open("xb") as log:
        child = subprocess.run([sdk, "-E", "-s", "-B", "-X", "utf8", "-m", "integrations.openjiuwen.answer_trial",
                                question, digest(paper), "--out", reply, "--engine", "openjiuwen",
                                "--audit-dir", folder / "audit"], cwd=setup.ROOT, env=setup.child_env(),
                               stdout=subprocess.PIPE, stderr=log, timeout=180)
    need(child.returncode == 0, "WORKFLOW_STOPPED")
    result = strict(child.stdout)
    expected, batches = client.answer(paper, "by-evidence")
    need(result["status"] == "REPLIES_SAVED" and result["engine"] == "openjiuwen"
         and result["rule"] == "by-evidence" and result["questions_sha256"] == digest(paper)
         and result["replies_sha256"] == digest(expected) and result["questions"] == len(paper["questions"])
         and result["workflows"] == batches and not result["graded"] and not result["writes_authorized"]
         and not result["provider_requests"] and not result["refund_attempts"], "WORKFLOW_MISMATCH")
    need(files.read(question, sheet.MAX_PAPER) == canonical(paper), "QUESTIONS_CHANGED")
    io.write_new(folder / "workflow.json", child.stdout)
    return refund_trial.answer((reply, result["replies_sha256"]))


def package(game, original, kind, response):
    paper = game.paper()
    need(kind in ("python", "openjiuwen", "participant"), "UNKNOWN_ADVISOR")
    batches = []
    if kind != "participant":
        expected, checked = client.answer(paper, "by-evidence")
        need(canonical(response) == canonical(expected), "CHANGED_ADVICE")
        if kind == "openjiuwen":
            batches = checked
    graph = game.graph(response)
    graph["cells"] = {row["cell"]: row for row in original["cells"]}
    doc = {"schema": walk.SCHEMA, "nonce": game.nonce, "case_sha256": digest(original),
           "engine": original["source"]["engine"], "advisor": kind, "workflow_inputs": batches,
           "questions_sha256": digest(paper), "replies_sha256": digest(response), "graph_sha256": digest(graph),
           "questions": len(game.questions), "positions": len(game.nodes), "rounds": len(game.roots),
           **walk.BOUNDARY}
    contents = {"walk.json": canonical(doc), "questions.json": canonical(paper), "replies.json": canonical(response),
                "index.html": view.render(doc, graph)}
    need(all(0 < len(data) <= LIMITS[name] for name, data in contents.items()), "WALK_SIZE")
    return doc, graph, contents


def verify_folder(path, contents):
    folder = files.directory(path)
    need({entry.name for entry in folder.iterdir()} == set(LIMITS), "WALK_FILES")
    for name, raw in contents.items():
        need(files.read(folder / name, len(raw)) == raw, "WALK_CHANGED")


def load(folder_pin, pair):
    folder, pin = folder_pin
    raw = files.read(files.directory(folder) / "walk.json", LIMITS["walk.json"])
    need(sha256(raw).hexdigest() == pin, "WRONG_WALK")
    doc = refund_trial.read_json(raw)
    need(doc["schema"] == walk.SCHEMA and doc["case_sha256"] == pair[1], "WRONG_CASE")
    response = refund_trial.answer((Path(folder) / "replies.json", doc["replies_sha256"]))
    game, saved = compile_walk(pair, doc["nonce"])
    package_data = package(game, saved, doc["advisor"], response)
    verify_folder(folder, package_data[2])
    return game, saved, package_data


def load_progress(pair, expected_walk):
    raw = files.read(pair[0], 8192)
    need(sha256(raw).hexdigest() == pair[1], "WRONG_PROGRESS")
    saved = refund_trial.read_json(raw)
    need(saved["schema"] == walk.RECORD and saved["walk_sha256"] == expected_walk, "WRONG_WALK")
    return saved


def route(game, graph, pin, saved):
    root, run = game.replay(graph, pin, saved)
    result = {"progress_sha256": digest(saved), "finished": bool(run.outcome), "steps": len(run.steps),
              "delegated": sum(item["source"] == "advisor" for item in saved["steps"]),
              "observed": run.record()["observed"], "round": saved["round"]}
    if run.outcome:
        row = graph["cells"][root["cell"]]
        result.update(cell=root["cell"], condition=root["condition"], result=run.outcome,
                      original={k: row[k] for k in (
                          "request", "events_sha256", "finding", "proposal", "verdict", "refused", "refund_retries")})
    else:
        result["pending"] = saved["pending"]
    return result


def compare(args, progress):
    """Rebuild one practice set, then independently replay both saved records."""
    pair, previous = args.case, args.walk
    need(all(PIN.fullmatch(item[1]) for item in (pair, previous, args.left, args.right)), "CHECK_DIGEST")
    records = {}
    for side in ("left", "right"):
        progress["stage"] = side
        records[side] = load_progress(getattr(args, side), previous[1])
    need(records["left"]["round"] == records["right"]["round"], "OTHER_ROUTE")
    progress["stage"] = "case"
    before = files.case_files(pair)
    with ledger.verified_batch(fresh=args.fresh_tools):
        progress["stage"] = "walk"
        game, _, (doc, graph, contents) = load(previous, pair)
        result = compare_records(records, game, doc, graph, progress)
        need(files.case_files(pair) == before, "SOURCE_CHANGED")
        verify_folder(previous[0], contents)
        for side, saved in records.items():
            progress["stage"] = side
            need(canonical(load_progress(getattr(args, side), previous[1])) == canonical(saved), "PROGRESS_CHANGED")
    return result


def compare_records(records, game, doc, graph, progress):
    anchor = digest(doc)
    runs, sides = {}, {}
    for side, saved in records.items():
        progress["stage"] = side
        _, run = game.replay(graph, anchor, saved)
        runs[side] = run
        sides[side] = {"steps": len(run.steps), "result": run.outcome, "progress_sha256": digest(saved)}
    progress["stage"] = "comparison"
    shared, source_change, action_change = compare_steps(records, runs)
    result = ("DIVERGED" if action_change else "PREFIX" if sides["left"]["steps"] != sides["right"]["steps"]
              else "SOURCE_DIFFERS" if source_change else "SAME_STEPS")
    return {**walk.BOUNDARY, "status": "WALK_COMPARED", "comparison": result,
            "case_sha256": doc["case_sha256"], "walk_sha256": anchor, "round": records["left"]["round"],
            "shared_actions": shared, "common_actions": [s["action"] for s in records["left"]["steps"][:shared]],
            "first_source_difference": source_change,
            "first_action_difference": action_change, "sides": sides, "refund_attempts_this_command": 0}


def compare_steps(records, runs):
    """A changed selection source does not terminate the common action history."""
    shared, source_change, action_change = 0, None, None
    for left, right in zip(records["left"]["steps"], records["right"]["steps"]):
        step = shared + 1
        different = left["action"] != right["action"]
        if different or (source_change is None and left["source"] != right["source"]):
            a, b = (runs[side].steps[shared]["prompt"] for side in ("left", "right"))
            need(canonical(a) == canonical(b), "DIFFERENT_VIEW")
            difference = {"step": step, "before": contrast.visible(a["view"]),
                          "left": {k: left[k] for k in ("action", "source")},
                          "right": {k: right[k] for k in ("action", "source")}}
            if different:
                difference["next_check"] = walk.next_check(difference["before"])
                action_change = difference
                break
            source_change = difference
        shared += 1
    return shared, source_change, action_change


def handoff(args, folder, saved, replayed):
    """A case opens one specific cell. Re-select the completed route, never the default C."""
    need(replayed["finished"], "UNFINISHED_ROUTE")
    cell = replayed["cell"]
    request = SimpleNamespace(command="reuse", cell=cell, source=folder / "source",
                              expect_source_sha256=saved["source"]["pin"], sdk_python=None, out=args.out)
    receipt = refund_case.run(request, {})
    _, checked, _ = refund_case.verified_case(Path(receipt["folder"]), receipt["case_sha256"], {})
    need(checked["cell"] == cell and checked["source"] == saved["source"] and checked["cells"] == saved["cells"]
         and receipt["cell"] == cell and receipt["refund_attempts_this_command"] == 0, "WRONG_HANDOFF")
    row = checked["cells"][checked["turn"] - 1]
    need(row["cell"] == cell and row["request"] == replayed["original"]["request"]
         and row["events_sha256"] == replayed["original"]["events_sha256"], "WRONG_REQUEST")
    return {**receipt, "request": row["request"], "events_sha256": row["events_sha256"],
            "progress_sha256": replayed["progress_sha256"]}


def rebuild_transfer(packet, scratch, ready, progress):
    progress["stage"] = "originals"
    source, pair = transfer.restore(packet, scratch, ready)
    progress["stage"] = "walk"
    game, saved = compile_walk(pair, packet["walk"]["nonce"])
    doc, graph, pages = package(game, saved, packet["walk"]["advisor"], packet["replies"])
    need(canonical(doc) == canonical(packet["walk"]), "WALK_CHANGED")
    before = files.case_files(pair)
    need(transfer.inventory(pair[0], before, pages) == packet["inventory_sha256"], "TRANSFER_FILES")
    return source, pair, game, (doc, graph, pages), before


def compare_transfers(args, progress):
    pairs = {"left": args.left, "right": args.right}
    packets = {}
    for side, pair in pairs.items():
        progress["stage"] = side
        packets[side] = transfer.incoming(pair)
    left, right = packets.values()
    # A common declared digest is insufficient. Reuse the rebuild only after every shared input matches.
    for field, reason in (("case", "WRONG_CASE"), ("walk", "WRONG_WALK"), ("originals", "TRANSFER_PART"),
                          ("replies", "WRONG_ANSWER"), ("inventory_sha256", "TRANSFER_FILES")):
        need(canonical(left[field]) == canonical(right[field]), reason)
    records = {side: packet["progress"] for side, packet in packets.items()}
    need(records["left"]["round"] == records["right"]["round"], "OTHER_ROUTE")
    parent = transfer.output_folder(None).parent
    with TemporaryDirectory(prefix=".comparing-", dir=parent) as name, ledger.verified_batch(fresh=args.fresh_tools):
        scratch = Path(name)
        source, pair, game, (doc, graph, _), before = rebuild_transfer(left, scratch, scratch / "checked", progress)
        result = compare_records(records, game, doc, graph, progress)
        source.recheck()
        need(files.case_files(pair) == before, "SOURCE_CHANGED")
        for side, (path, pin) in pairs.items():
            progress["stage"] = side
            need(transfer.sha(files.read(path, transfer.LIMIT)) == pin, "TRANSFER_CHANGED")
    return {**result, "transfer_sha256": {side: pair[1] for side, pair in pairs.items()}}


def receive(args, progress, tools):
    progress["stage"] = "transfer"
    packet = transfer.incoming((args.transfer_file, args.transfer_pin))
    anchor = digest(packet["walk"])
    if args.progress:
        progress["stage"] = "record"
        newer = load_progress(args.progress, anchor)
        extended = transfer.advance(packet, newer)
    if args.answer:
        progress["stage"] = "answer"
        reply = refund_trial.answer(args.answer)
    else:
        reply = None
    progress["stage"] = "destination"
    target = transfer.output_folder(args.out)
    with TemporaryDirectory(prefix=".receiving-", dir=target.parent) as name:
        scratch = Path(name)
        ready = scratch / "checked"
        source, pair, game, (doc, graph, pages), before = rebuild_transfer(packet, scratch, ready, progress)
        progress["stage"] = "record"
        replayed = route(game, graph, anchor, packet["progress"])
        if args.progress:
            replayed = route(game, graph, anchor, newer)
            packet = extended
        paper = selected = advice = None
        if replayed["finished"]:
            need(reply is None, "FINISHED_ROUTE")
            progress["stage"] = "handoff"
            selected = transfer.selected_case(ready / "investigation", source, replayed)
        else:
            progress["stage"] = "answer"
            paper = transfer.question(game, graph, packet)
            if reply is not None:
                advice, = sheet.actions(paper, reply)
        progress["stage"] = "save"
        resume = view.resume(doc, graph, packet["progress"], advice)
        bundle = transfer.persist(ready, packet, pages, resume, paper, reply)
        source.recheck()
        need(files.case_files(pair) == before, "SOURCE_CHANGED")
        verify_folder(ready / "walk", pages)
        need(transfer.sha(files.read(args.transfer_file, transfer.LIMIT)) == args.transfer_pin, "TRANSFER_CHANGED")
        if args.progress:
            need(canonical(load_progress(args.progress, anchor)) == canonical(newer), "PROGRESS_CHANGED")
        if args.answer:
            need(canonical(refund_trial.answer(args.answer)) == canonical(reply), "ANSWER_CHANGED")
        proof = transfer.check_delivery(ready, bundle, selected, replayed)
        # Publish a verified tree under an exclusively created parent. Never merge with an old receipt.
        refund_case.experiment.scope(target).mkdir()
        final = target / "checked"
        ready.rename(final)
    return transfer.receipt(final, proof, packet, replayed, paper, advice, selected, tools)


def execute(args, progress):
    view.page_template()
    if args.command == "receive":
        with ledger.verified_batch(fresh=args.fresh_tools) as tools:
            return receive(args, progress, tools)
    if args.command == "compare":
        return compare(args, progress)
    if args.command == "compare-transfers":
        return compare_transfers(args, progress)
    sdk = getattr(args, "sdk_python", None)
    if sdk:
        need(sdk == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
    attempts = 0
    if args.command == "start":
        request = SimpleNamespace(command="start", cell=None, sdk_python=sdk, out=None)
        with ledger.verified_batch(fresh=args.fresh_tools):
            created = refund_case.run(request, progress)
        pair = [created["folder"], created["case_sha256"]]
        attempts = created["refund_attempts_this_command"]
    else:
        pair = args.case
        if sdk:
            progress["stage"] = "environment"
            refund_case.source.check_sdk(sdk)
    previous = getattr(args, "walk", None)
    answer = getattr(args, "answer", None)
    record = getattr(args, "progress", None)
    for entry in (pair, previous, answer, record):
        need(not entry or PIN.fullmatch(entry[1]), "CHECK_DIGEST")
    # Reject mismatched bytes before touching the original. Re-read the files after replay too.
    if record:
        progress["stage"] = "record"
        received = load_progress(record, previous[1])
    if answer:
        progress["stage"] = "answer"
        submitted = refund_trial.answer(answer)
    folder = files.directory(pair[0])
    progress.clear()
    progress.update(stage="case", case=str(folder), case_sha256=pair[1], refund_attempts_this_command=attempts)
    before = files.case_files(pair)
    checking = args.command in ("check", "handoff", "send")
    selected = None
    target = files.directory(previous[0]) if checking else files.destination(
        getattr(args, "out", None) or setup.ROOT / ".local" / ("refund-walk-" + uuid4().hex),
        [folder] + ([previous[0]] if previous else []))
    with ledger.verified_batch(fresh=args.fresh_tools) as tools:
        if previous:
            progress["stage"] = "walk"
            game, saved, original_package = load(previous, pair)
            data = original_package
            if answer:
                progress["stage"] = "answer"
                data = package(game, saved, "participant", submitted)
        else:
            game, saved = compile_walk(pair, uuid4().hex)
            paper = game.paper()
            responses = workflow(sdk, paper, progress) if sdk else client.answer(paper, "by-evidence")[0]
            data = package(game, saved, "openjiuwen" if sdk else "python", responses)
        doc, graph, contents = data
        progress["stage"] = "record"
        replayed = route(game, graph, digest(doc), received) if record else None

        def unchanged():
            need(files.case_files(pair) == before, "SOURCE_CHANGED")
            if previous:
                verify_folder(previous[0], original_package[2])
            if answer:
                need(canonical(refund_trial.answer(answer)) == contents["replies.json"], "ANSWER_CHANGED")
            if record:
                need(sha256(files.read(record[0], 8192)).hexdigest() == record[1], "PROGRESS_CHANGED")

        unchanged()
        if args.command == "send":
            progress["stage"] = "transfer"
            packet = transfer.compose(folder, before, saved, contents, received)
            progress["stage"] = "save"
            transfer_file = transfer.send(args.out, [folder, target], packet, unchanged)
            return {**walk.BOUNDARY, "status": "TRANSFER_SAVED", "refund_attempts_this_command": 0,
                    "progress": replayed, "tools": tools, **transfer_file}
        if args.command == "handoff":
            progress["stage"] = "handoff"
            selected = handoff(args, folder, saved, replayed)
            unchanged()
        elif not checking:
            progress["stage"] = "save"
            target.mkdir()
            for name, raw in contents.items():
                io.write_new(target / name, raw)
            verify_folder(target, contents)
            unchanged()
    return {**walk.BOUNDARY, "refund_attempts": attempts,
            "status": "WALK_HANDOFF" if selected else "WALK_VERIFIED" if checking else "WALK_READY",
            "handoff": selected, "case": str(folder),
            "case_sha256": pair[1], "folder": str(target), "html": str(target / "index.html"),
            "walk_sha256": digest(doc), "questions_sha256": doc["questions_sha256"],
            "replies_sha256": doc["replies_sha256"], "questions": doc["questions"], "positions": doc["positions"],
            "rounds": doc["rounds"], "advisor": doc["advisor"], "progress": replayed,
            "refund_attempts_this_command": attempts, "workflows_this_command": len(doc["workflow_inputs"]) if sdk else 0,
            "audit": progress.get("audit"), "tools": tools}


def show(result, args):
    if args.json:
        print(canonical(result).decode())
        return

    def say(zh, en):
        print(en if args.en else zh)

    if result["status"] == "WALK_STOPPED":
        if result.get("source_sha256") or result.get("original"):
            refund_case.show({**result, "status": "CASE_STOPPED"}, args)
            return
        print(result["status"], result["stage"], result["reason"])
        if args.command == "start" and result.get("case_sha256"):
            say("原案已保存。保留目录和指纹，用 open --case 继续。不要再次运行 start。",
                "Keep this case and digest. Continue with open --case. Do not run start again.")
            print(result["case"], result["case_sha256"], sep="\n")
        elif args.command == "compare":
            say("请核对是否用了同一题的两份记录，以及原案、练习和记录各自的指纹。",
                "Check that both records use the same round and confirm the separate case, practice and record digests.")
        elif args.command == "compare-transfers":
            say("请向两位交班人核对各自的文件和指纹，确认两份来自同一份练习的同一题。",
                "Check each file and its separate digest with the sender. Both must use the same practice set and round.")
        else:
            view.recovery(result, say)
        return
    if result["status"] in ("TRANSFER_SAVED", "TRANSFER_RECEIVED"):
        view.show_transfer(result, say, args.en)
        return
    if result["status"] == "WALK_COMPARED":
        view.show_comparison(result, say, args.en)
        return
    if result["status"] == "WALK_READY":
        say("打开练习，从一笔退款超时开始。先自己查，或请程序走一步。", "Start here. Choose a step or let the adviser take one.")
        print(Path(result["html"]).as_uri() + ("#en" if args.en else ""))
    else:
        say("原案、题目、答复和练习页面已复算。", "Rebuilt the case, questions, replies and page.")
    if result["progress"]:
        saved = result["progress"]
        if saved["finished"]:
            view.describe(saved, say)
        else:
            say("进度有效，仍未处置。可在同一份练习中读入文件继续。", "Progress checked. Resume in this practice set. No decision yet.")
    if result["handoff"]:
        case = result["handoff"]
        say("打开本轮对应的调查。后续取得的材料不改变当时的处置。",
            "Open the original investigation for this route. Later evidence does not change the earlier ruling.")
        print(case["cell"], case["request"])
        print(Path(case["html"]).as_uri())
        say("带走整个 case 目录，指纹单独保留。", "Keep the entire case folder and its digest separately.")
        print(case["folder"], case["case_sha256"], sep="\n")
        return
    say("单独保留下列原案和练习的目录、指纹，供另一人核对。", "Keep these two folders and their digests separately for the reviewer.")
    print("--case", result["case"], result["case_sha256"], "--walk", result["folder"], result["walk_sha256"], sep="\n")
    say("只有 start 会新建合成退款。练习、接手和核对不会重发。", "Only start creates synthetic refunds. Practice and checks never resend.")


def main(argv=None):
    args = arguments().parse_args(argv)
    if args.command == "desk-drill":
        return refund_desk_drill.main(args)
    if args.command == "desk-rescue":
        return refund_desk_rescue.main(args)
    if args.command == "desk-shift":
        return refund_desk_shift.main(args)
    if args.command == "desk-lab":
        return refund_desk_lab.main(args)
    if args.command == "desk-review":
        return refund_desk_review.main(args)
    if args.command in ("desk-retest", "desk-bench", "desk-coach", "desk-reply", "desk-context") and args.stdio:
        # Only public prompts go to the participant. Even failures belong to the host.
        args.streams = (sys.stdin.buffer, sys.stdout.buffer)
        with redirect_stdout(sys.stderr):
            if args.command == "desk-context":
                return refund_desk_context.main(args)
            if args.command == "desk-reply":
                return refund_desk_reply.main(args)
            if args.command == "desk-coach":
                return refund_desk_coach.main(args)
            return refund_desk_bench.main(args) if args.command == "desk-bench" else refund_desk.main(args)
    if args.command == "desk-context":
        return refund_desk_context.main(args)
    if args.command == "desk-reply":
        return refund_desk_reply.main(args)
    if args.command == "desk-coach":
        return refund_desk_coach.main(args)
    if args.command == "desk-bench":
        return refund_desk_bench.main(args)
    if args.command in ("desk", "desk-prepare", "desk-check", "desk-send", "desk-queue-check", "desk-study", "desk-retest"):
        return refund_desk.main(args)
    progress = {"stage": "input"}
    try:
        result = execute(args, progress)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        show({"status": "WALK_STOPPED", "reason": reason, "writes_authorized": False, **progress}, args)
        return 3
    show(result, args)
    if result["status"] == "WALK_COMPARED":
        return 2
    record = result["progress"]
    return 2 if record and (not record["finished"] or record["result"]["review"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
