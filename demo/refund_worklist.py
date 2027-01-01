"""A local worklist owns one pinned opening and one replaceable, checked snapshot."""
import os

from community.openjiuwen import review_refunds as io
from demo import refund_desk_handoff as handoff, refund_desk_recovery as recovery, refund_relay_files as files
from integrations.openjiuwen.inquiry import refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, fields, need, strict

SCHEMA = "runproof-refund-worklist/v1"
MAX_RECORDS = 256
BATCH_LIMIT = 12
LIMIT = (MAX_RECORDS + 1) * desk.LIMIT


def prepare(args, inputs, folder):
    if not (args.save_worklist or args.worklist):
        return None
    need(not (args.intake or args.customer or args.archive or args.sample_archive or args.for_request
              or args.resume or (args.save_worklist and args.worklist)), "WORKLIST_MODE")
    if args.worklist:
        path, pin = args.worklist
        root = files.directory(path)
        need(not folder.is_relative_to(root), "OUTPUT_INSIDE_INPUT")
        args.handoff = (root / "opening.json", pin)
        handoff.unchanged(args.handoff)
    else:
        root = files.destination(args.save_worklist, inputs)
        need(root != folder, "OUTPUT_EXISTS")
        pin = None
    recovery.argument(root)
    if not args.worklist:
        root.mkdir()
    return Worklist(root, pin, args.sdk_python)


def ordinary(doc):
    need(doc["route"] and "intake" not in doc and not doc.get("clues"), "WORKLIST_MODE")


def validate_step(latest, doc):
    ordinary(doc)
    route = doc["route"]
    turn = route["turn"]
    # The opening may already have deliveries. Later updates either start a
    # fresh investigation or extend exactly the last position on this request.
    if latest and route["answers"]:
        prior = latest.get(turn)
        need(prior and prior["waiting"] and route["nonce"] == prior["route"]["nonce"]
             and route["start"] == prior["route"]["start"]
             and route["answers"][:-1] == prior["route"]["answers"]
             and route["engines"][:-1] == prior["route"]["engines"], "WORKLIST_GAP")
    latest[turn] = doc


def selection(turns, size):
    return (type(turns) is list and 1 <= len(turns) <= BATCH_LIMIT
            and all(type(n) is int and 1 <= n <= size for n in turns)
            and len(set(turns)) == len(turns))


def validate_batch(batch, records, size):
    # The summary has no findings of its own. It points into a contiguous run
    # of independently replayed investigations and names the unstarted tail.
    fields(batch, "turns", "offset", "done", "cancelled")
    turns, offset, done = batch["turns"], batch["offset"], batch["done"]
    need(selection(turns, size) and type(offset) is int and type(done) is int
         and offset >= 1 and 1 <= done <= len(turns) and offset + done <= len(records)
         and type(batch["cancelled"]) is bool and not (batch["cancelled"] and done == len(turns)),
         "BATCH_POSITION")
    need(not any(r["route"]["turn"] in turns for r in records[:offset]), "BATCH_OVERLAP")
    for i, turn in enumerate(turns[:done]):
        doc = records[offset + i]
        need(doc["route"]["turn"] == turn and doc["route"]["start"] == "both"
             and not doc["deliveries"] and doc["result"] and not doc["excluded"], "BATCH_RECORD")
    if done < len(turns) and not batch["cancelled"]:
        need(offset + done == len(records), "BATCH_GAP")


class Worklist:
    def __init__(self, root, pin, sdk):
        self.root, self.pin, self.sdk = root, pin, sdk
        self.limit = MAX_RECORDS
        self.opening = root / "opening.json"
        self.state = root / "worklist.json"
        self.pending = root / "worklist.pending"
        self.records, self.raw, self.revision = [], None, 0
        self.batch = None

    def running(self):
        b = self.batch
        return bool(b and not b["cancelled"] and b["done"] < len(b["turns"]))

    def check(self):
        handoff.unchanged((self.opening, self.pin))
        need(not os.path.lexists(self.pending), "WORKLIST_PENDING")
        need(files.read(self.state, LIMIT) == self.raw, "WORKLIST_CHANGED")

    def restore(self, board, opening):
        raw = files.read(self.state, LIMIT)
        packet = strict(raw)
        fields(packet, "snapshot", "sha256")
        data = packet["snapshot"]
        extra = ("batch",) if board.orders and isinstance(data, dict) and "batch" in data else ()
        fields(data, "schema", "opening", "revision", "active", "records", *extra)
        need(canonical(packet) == raw and digest(data) == packet["sha256"] and data["schema"] == SCHEMA
             and data["opening"] == self.pin, "WORKLIST_CHANGED")
        records, active, revision = data["records"], data["active"], data["revision"]
        need(type(records) is list and 1 <= len(records) <= self.limit and type(active) is int
             and type(revision) is int and revision >= len(records)
             and canonical(records[0]) == canonical(opening), "WORKLIST_POSITION")
        latest = {}
        for doc in records:
            need(len(canonical(doc)) <= desk.LIMIT, "DESK_SIZE")
            validate_step(latest, desk.verify(board.case, doc))
        need(active in latest, "WORKLIST_POSITION")
        if extra:
            validate_batch(data["batch"], records, len(board.case.rows))
            self.batch = data["batch"]
            need(not self.running() or active == records[-1]["route"]["turn"], "BATCH_POSITION")
        self.records, self.raw, self.revision = records, raw, revision
        self.check()
        for turn, doc in latest.items():
            if turn != active:
                file = board.folder / f"restored-{turn}.json"
                io.write_new(file, canonical(doc))
                need(files.read(file, desk.LIMIT) == canonical(doc), "RECORD_CHANGED")
                board.cases[turn] = (file, digest(doc), doc["result"], len(doc["excluded"]))
        return latest[active]

    def save(self, board, switch, batch=None):
        doc = board.doc
        ordinary(doc)
        if self.pin is None:
            packet = handoff.compose(board.pair, doc, board.guard)
            io.write_new(self.opening, canonical(packet))
            self.pin = digest(packet)
        handoff.unchanged((self.opening, self.pin))
        records = self.records if switch else [*self.records, doc]
        need(len(records) <= self.limit, "WORKLIST_FULL")
        snapshot = dict(schema=SCHEMA, opening=self.pin, revision=self.revision + 1,
                        active=doc["route"]["turn"], records=records)
        if batch is None:
            batch = self.batch
        if batch:
            validate_batch(batch, records, len(board.case.rows))
            snapshot["batch"] = batch
        raw = canonical(dict(snapshot=snapshot, sha256=digest(snapshot)))
        need(len(raw) <= LIMIT, "WORKLIST_FULL")
        # Exclusive creation serializes writers. Compare again while holding the
        # slot. An interrupted write leaves a visible pending file, never a retry.
        with self.pending.open("xb") as out:
            if self.raw is None:
                need(not os.path.lexists(self.state), "OUTPUT_EXISTS")
            else:
                if files.read(self.state, LIMIT) != self.raw:
                    out.close()
                    self.pending.unlink()
                    raise ValueError("WORKLIST_CHANGED")
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        need(files.read(self.pending, LIMIT) == raw, "WORKLIST_CHANGED")
        os.replace(self.pending, self.state)
        self.raw, self.records, self.revision = raw, records, self.revision + 1
        self.batch = batch
        self.check()

    def command(self):
        cmd = recovery.WALK + "desk --worklist " + recovery.identity((self.root, self.pin))
        return cmd + (" --sdk-python " + recovery.argument(self.sdk) if self.sdk else "")

    def view(self, turn):
        history = []
        for doc in self.records:
            if doc["route"]["turn"] == turn:
                history.append(dict(pin=digest(doc), deliveries=len(doc["deliveries"]),
                                    reads=len(doc["observed"]["reads"]), excluded=len(doc["excluded"]),
                                    decision=doc["result"] and doc["result"]["decision"]))
        result = dict(resume=self.command(), history=history, remaining=self.limit - len(self.records),
                      revision=self.revision)
        if b := self.batch:
            reports = [dict(pin=digest(r), decision=r["result"]["decision"], reads=len(r["observed"]["reads"]))
                       for r in self.records[b["offset"]:b["offset"] + b["done"]]]
            result["batch"] = dict(turns=b["turns"][:], reports=reports, cancelled=b["cancelled"])
        return result
