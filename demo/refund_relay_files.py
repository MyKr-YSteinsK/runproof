"""Check the originals behind every delivery before accepting a saved refund relay."""
import os
from pathlib import Path
import stat
from types import SimpleNamespace
from uuid import uuid4

from community.openjiuwen import evidence, reply_evidence, review_evidence as portable, review_refunds as io
from demo import refund_case, refund_collection, refund_question
from demo.prepare_openjiuwen import ROOT
from integrations.jiuwenswarm.saved_files import read_saved_file, require_received_directory
from integrations.openjiuwen.inquiry import refund_collection as collection, refund_question as question
from integrations.openjiuwen.inquiry.refund_relay import Origin
from integrations.openjiuwen.inquiry.sources import PIN, canonical, need, strict


def directory(path):
    return require_received_directory(ROOT, path)


def read(path, limit=refund_collection.MAX_BYTES):
    path = Path(os.path.abspath(path))
    require_received_directory(ROOT, path.parent, allow_local_root=True)
    data = read_saved_file(path, limit)
    need(0 < len(data) <= limit, "FILE_SIZE")
    return data


def pinned(pair, name):
    path, pin = pair
    need(PIN.fullmatch(pin), "CHECK_DIGEST")
    folder = directory(path)
    raw = read(folder / name)
    need(evidence.digest(raw) == pin, "WRONG_" + name.split(".")[0].upper())
    return raw


def case_files(pair):
    """Take a bounded snapshot around the full native verification. Never follow a received path."""
    root = refund_case.experiment.scope(directory(pair[0]))
    pinned(pair, "case.json")
    pending, result = [root], {}
    while pending:
        folder = directory(pending.pop())
        for path in folder.iterdir():
            need(len(result) < 320 and len(path.relative_to(root).parts) <= 12, "CASE_LIMIT")
            if stat.S_ISDIR(path.lstat().st_mode):
                pending.append(path)
                result[path] = None
            else:
                data = read_saved_file(path, refund_case.source.LIMIT)
                need(len(data) <= refund_case.source.LIMIT, "CASE_LIMIT")
                result[path] = evidence.digest(data)
    return result


def destination(path, inputs):
    where = Path(os.path.abspath(path)) if path else ROOT / ".local" / ("refund-relay-" + uuid4().hex)
    require_received_directory(ROOT, where.parent, allow_local_root=True)
    need(not os.path.lexists(where), "OUTPUT_EXISTS")
    need(all(not where.is_relative_to(directory(p)) for p in inputs), "OUTPUT_INSIDE_INPUT")
    for folder in where.parents:
        if folder == ROOT / ".local":
            break
        need(not any(os.path.lexists(folder / name) for name in (
            "case.json", "collection.json", "relay.json", "reply.json", "report.json", "manifest.json",
            "register.json", "pyvenv.cfg", "audit.json", "private.json", "consult.json", "contrast.json",
            "trial.json", "supplement.json", "versions.json", "positions.json", "walk.json", "transfer.json",
            "review.json")), "INSIDE_EVIDENCE")
    return where


def from_case(pair, branch):
    path, pin = pair
    need(branch in ("missing", "other"), "BRANCH")
    _, saved, case = refund_case.verified_case(directory(path), pin, {})
    return case_origin(case, {"kind": "case", "case_sha256": pin, "cell": saved["cell"], "branch": branch})


def case_origin(case, source):
    branch = source["branch"]
    chosen = case.entries[case.turn - 1]
    stages = [case.stages["missing"]]
    if branch == "other":
        stages.append(case.stages["other"])
    return Origin(case.directory, "昨天那笔 25 元", ["events:" + chosen["events_sha256"]], source,
                  stages, case.deliveries[branch])


def from_session(pair, note, originals, collections, items):
    need(bool(note) and originals and 1 <= len(collections) <= 2, "NEED_SOURCE_COLLECTION")
    need(len(items) <= collection.MAX_FILES, "ITEMS")
    raw = [pinned(entry, "collection.json") for entry in collections]
    first = strict(raw[0])
    files = [read(path) for path in items]
    pins = [evidence.digest(f) for f in files]
    cut = len(first["items"])
    refs = first["check"]["original_count"]
    need(type(refs) is int and 0 <= refs <= len(originals) and cut <= len(files), "SOURCE_BINDING")
    if len(raw) == 1:
        need(cut == len(files) and refs == len(originals), "SOURCE_BINDING")
    # The only inferred boundaries are in the independently pinned first receipt.
    path, pin = pair
    source = question.Directory(refund_question.export(directory(path), pin))
    stages = [collection.collect(source, note, originals[:refs], pins[:cut])]
    if len(raw) == 2:
        stages.append(collection.collect(source, note, originals, pins, previous=stages[0]))
    for (folder, expected), step in zip(collections, stages, strict=True):
        refund_collection.verify(directory(folder), expected, step, files)
    stages_input = {"kind": "session", "input_sha256": stages[-1]["check"]["input_sha256"]}
    return Origin(source, note, originals, stages_input, stages, files)


def supplement(relay, delivery, out):
    kind, args = delivery
    need(not relay.current["complete"], "ALREADY_COMPLETE")
    need(len(relay.batches) < evidence.MAX_ROUNDS, "LIMIT")
    manifest = None
    if kind == "parcel":
        manifest = pinned(args, "reply.json")
        paths, pins, _ = portable.parcel_files([args], relay.history, out)
    else:
        need(kind == "files", "DELIVERY")
        paths = args
    need(len(relay.files) + len(paths) <= collection.MAX_FILES, "LIMIT")
    files = [read(p) for p in paths]
    if manifest is not None:
        need([evidence.digest(f) for f in files] == pins, "WRONG_ORIGINAL")
    return files, manifest


def contents(relay):
    from demo.refund_relay_view import render
    handoff = portable.contents(relay.current)
    packet = refund_collection.package(relay.result, relay.files, embed_originals=True)
    return {"register.json": relay.origin.register(), "index.html": render(relay),
            **{"desk/" + k: v for k, v in handoff.items()},
            **{"collection/" + k: v for k, v in packet.items()},
            "relay.json": canonical(relay.record())}


def compare(folder, expected):
    """Check all three directories without following names from the received report."""
    for sub in ("", "collection", "desk"):
        path = directory(folder / sub)
        names = {k.partition("/")[0] for k in expected} if not sub else {
            k.split("/")[1] for k in expected if k.startswith(sub + "/")}
        need({p.name for p in path.iterdir()} == names, "RELAY_FILES")
    for path, data in expected.items():
        need(read(folder / path, len(data)) == data, "RELAY_CHANGED")


def verify(relay, pair):
    raw = pinned(pair, "relay.json")
    need(raw == canonical(relay.record()), "RELAY_MISMATCH")
    compare(directory(pair[0]), contents(relay))


def publish(relay, folder):
    expected = contents(relay)
    folder.mkdir()
    for sub in ("collection", "desk"):
        (folder / sub).mkdir()
    for name, data in expected.items():
        # relay.json is the last member. A failed write cannot publish a partial receipt.
        io.write_new(folder / name, data)
    compare(folder, expected)


def practice_reply(case, start, output, *, create):
    """Only this explicit exercise may use the matching branch of the same checked comparison."""
    request, = evidence.issued(start.current)
    need(request["to"] == "operator" and start.origin.proof["branch"] == "other", "PRACTICE_TARGET")
    prior = output / "request"
    out = output / "reply"
    folder = directory(case[0])
    args = SimpleNamespace(mode="check", register=prior / "register.json", expect_register_sha256=start.book.sha256,
                           owner="operator", allow_slot=["events"], request=prior / "desk" / request["file"],
                           reference=request["reference"], file=[folder / "source/run/cells" /
                               start.origin.proof["cell"] / "events.jsonl"], out=out)
    preview = reply_evidence.execute(args)
    need(preview["status"] == "READY", "PRACTICE_ORIGINAL")
    expected = evidence.manifest(args.reference, [1])
    if create:
        args.mode, args.expect_selection_sha256 = "prepare", preview["selection_sha256"]
        result = reply_evidence.execute(args)
        need(result["reply_sha256"] == evidence.digest(expected) and not result["sent"], "PRACTICE_REPLY")
    return "parcel", (out, evidence.digest(expected))
