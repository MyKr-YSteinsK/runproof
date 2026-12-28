"""A single synthetic refund handover. Received names never become filesystem paths."""
from base64 import b64decode, b64encode
from hashlib import sha256
from uuid import uuid4

from community.openjiuwen import review_refunds as io
from demo import refund_case, refund_case_source as source, refund_relay_files as files, refund_trial
from integrations.openjiuwen.inquiry import refund_contrast as contrast, refund_sheet as sheet, refund_walk as walk
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, fields, need

FORMAT = "runproof-refund-transfer/v1"
LIMIT = 4 << 20


def sha(data):
    return sha256(data).hexdigest()


def case_inventory(folder, snapshot):
    return {p.relative_to(folder).as_posix(): h for p, h in snapshot.items()}


def inventory(folder, snapshot, pages):
    """Commit to every byte, including derived documents omitted in transit."""
    return digest({"case": case_inventory(folder, snapshot), "walk": source.fingerprints(pages)})


def encode_originals(folder, saved):
    """The sender and recipient share one fixed order for both kinds of transfer."""
    _, names = source.layout(saved["source"]["engine"])
    originals = []
    for name in names:
        raw = files.read(folder / "source" / name, source.LIMIT)
        need(sha(raw) == saved["source"]["files"][name], "SOURCE_CHANGED")
        originals.append(b64encode(raw).decode("ascii"))
    return originals


def compose(folder, snapshot, saved, pages, progress):
    originals = encode_originals(folder, saved)
    packet = {"schema": FORMAT, "case": saved, "originals": originals, "walk": refund_trial.read_json(pages["walk.json"]),
              "replies": refund_trial.read_json(pages["replies.json"]), "progress": progress,
              "progress_sha256": digest(progress), "inventory_sha256": inventory(folder, snapshot, pages)}
    need(len(canonical(packet)) <= LIMIT, "TRANSFER_SIZE")
    return packet


def incoming(pair):
    raw = files.read(pair[0], LIMIT)
    need(PIN.fullmatch(pair[1]) and sha(raw) == pair[1], "WRONG_TRANSFER")
    packet = refund_trial.read_json(raw)
    fields(packet, "schema", "case", "originals", "walk", "replies", "progress", "progress_sha256", "inventory_sha256")
    case, doc = packet["case"], packet["walk"]
    need(packet["schema"] == FORMAT and case["schema"] == refund_case.SCHEMA and doc["schema"] == walk.SCHEMA,
         "TRANSFER_FORMAT")
    need(case["synthetic"] is True and doc["synthetic"] is True and doc["case_sha256"] == digest(case), "WRONG_CASE")
    need(doc["replies_sha256"] == digest(packet["replies"]), "WRONG_ANSWER")
    need(packet["progress_sha256"] == digest(packet["progress"]) and
         packet["progress"]["walk_sha256"] == digest(doc) and len(canonical(packet["progress"])) <= 8192,
         "WRONG_PROGRESS")
    return packet


def originals(packet, folder):
    """Validate every slot and its size before writing the first one. No archive extraction."""
    info, parts = packet["case"]["source"], packet["originals"]
    cells, names = source.layout(info["engine"])
    need(packet["case"]["cell"] in cells and set(names) == set(info["files"]), "TRANSFER_SOURCES")
    need(type(parts) is list and len(parts) == len(names), "TRANSFER_SOURCES")
    values = {}
    for name, part in zip(names, parts, strict=True):
        need(type(part) is str and 0 < len(part) <= 4 * ((source.LIMIT + 2) // 3), "TRANSFER_PART")
        try:
            raw = b64decode(part, validate=True)
        except ValueError as exc:
            raise ValueError("TRANSFER_PART") from exc
        need(len(raw) <= source.LIMIT and b64encode(raw).decode("ascii") == part and
             sha(raw) == info["files"][name], "TRANSFER_PART")
        values[name] = raw
    folder.mkdir()
    for name, data in values.items():
        dest = folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        io.write_new(dest, data)
    return source.verified(folder, info["pin"], delivered=info["files"])


def continuation(prior, current):
    """A legitimate new route may still be the wrong continuation of this handover."""
    need(prior["outcome"] is None, "FINISHED_ROUTE")
    need(current["round"] == prior["round"] and current["walk_sha256"] == prior["walk_sha256"], "OTHER_ROUTE")
    n = len(prior["steps"])
    need(len(current["steps"]) > n, "NO_NEW_STEP")
    need(canonical(current["steps"][:n]) == canonical(prior["steps"]), "DIVERGED_ROUTE")


def question(game, graph, packet):
    """Detach exactly one question and bind it to this particular recorded prefix."""
    saved = packet["progress"]
    _, run = game.replay(graph, digest(packet["walk"]), saved)
    prompt = contrast.pending(run, digest([FORMAT, packet["progress_sha256"], "one"])[:32])
    paper = {"schema": sheet.PAPER, "questions": [prompt]}
    sheet.check_questions(paper)
    return paper


def output_folder(path):
    root = source.six.REHEARSAL_ROOT
    output = refund_case.experiment.scope(path or root / ("shift-" + uuid4().hex))
    need(output.parent == root, "OUTPUT_DIRECT_CHILD")
    need(not output.exists(), "OUTPUT_EXISTS")
    root.mkdir(parents=True, exist_ok=True)
    return output


def send(path, inputs, packet, unchanged):
    target = files.destination(path or files.ROOT / ".local" / ("transfer-" + uuid4().hex + ".json"), inputs)
    data = canonical(packet)
    unchanged()
    io.write_new(target, data)
    unchanged()
    need(files.read(target, len(data)) == data, "TRANSFER_CHANGED")
    return {"file": str(target), "sha256": sha(data), "bytes": len(data)}


def selected_case(base, original, replayed):
    """Regenerate the exact request from the verified comparison, independent of its default page."""
    base.mkdir()
    result, _ = refund_case.create(base, original, replayed["cell"], None)
    return result


def restore(packet, scratch, ready):
    original = originals(packet, scratch / "source")
    ready.mkdir()
    rebuilt, _ = refund_case.create(ready, original, packet["case"]["cell"], None)
    need(canonical(rebuilt) == canonical(packet["case"]), "TRANSFER_CASE")
    return original, [ready / "case", digest(rebuilt)]


def advance(packet, newer):
    continuation(packet["progress"], newer)
    return {**packet, "progress": newer, "progress_sha256": digest(newer)}


def persist(ready, packet, pages, resume, paper, reply):
    bundle = {"progress.json": canonical(packet["progress"]), "resume.html": resume,
              "transfer.json": canonical(packet)}
    need(len(bundle["transfer.json"]) <= LIMIT, "TRANSFER_SIZE")
    if paper is not None:
        bundle["question.json"] = canonical(paper)
    if reply is not None:
        bundle["answer.json"] = canonical(reply)
    (ready / "walk").mkdir()
    for name, data in pages.items():
        io.write_new(ready / "walk" / name, data)
    for name, data in bundle.items():
        io.write_new(ready / name, data)
    return bundle


def check_delivery(ready, bundle, selected, replayed):
    """Compare the complete outgoing tree with trusted bytes just before publication."""
    expected = {"case", "walk", *bundle}
    if selected is not None:
        expected.add("investigation")
        base = ready / "investigation"
        source.contents(base, {"case"})
        _, checked, _ = refund_case.verified_case(base / "case", digest(selected), {})
        row = checked["cells"][checked["turn"] - 1]
        need(row["cell"] == replayed["cell"] and row["request"] == replayed["original"]["request"]
             and row["events_sha256"] == replayed["original"]["events_sha256"], "WRONG_REQUEST")
    source.contents(ready, expected)
    for name, data in bundle.items():
        need(files.read(ready / name, len(data)) == data, "TRANSFER_CHANGED")
    raw = bundle["transfer.json"]
    return {"sha256": sha(raw), "bytes": len(raw)}


def receipt(folder, proof, packet, route, paper, advice, selected, tools):
    base = {**walk.BOUNDARY, "status": "TRANSFER_RECEIVED", "refund_attempts_this_command": 0,
            "file": str(folder / "transfer.json"), **proof, "html": str(folder / "resume.html"),
            "case": str(folder / "case"), "case_sha256": digest(packet["case"]),
            "walk": str(folder / "walk"), "walk_sha256": digest(packet["walk"]),
            "record": str(folder / "progress.json"), "progress": route, "tools": tools,
            "question": str(folder / "question.json") if paper else None,
            "question_sha256": digest(paper) if paper else None, "suggestion": advice, "adopted": False,
            "handoff": None}
    if selected:
        target = folder / "investigation" / "case"
        base["handoff"] = {**refund_case.receipt(target, selected, "reuse"),
                           "request": route["original"]["request"], "events_sha256": route["original"]["events_sha256"]}
    return base
