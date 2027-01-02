"""A custodian supplies one registered original at a time. Only the host has file access."""
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from types import SimpleNamespace
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import prepare_openjiuwen as setup, refund_case, refund_relay_files as files
from demo import refund_desk_handoff as handoff, refund_desk_recovery as recovery, refund_desk_server as server
from demo import refund_desk_archive as archive, refund_desk_note as notes, verify_refunds
from demo import refund_desk_retest as retest, refund_orders as orders, refund_worklist
from demo.refund_desk_handoff import open_case
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import desk_branches, refund_consult as consult, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need, strict

MAX_ROUNDS = 100


def request_option(parser):
    parser.add_argument("--for-request", action=io.Once, metavar="REQUEST@BATCH",
                        help="check against a separately held synthetic request and original batch digest")


def arguments(modes):
    retest.arguments(modes)
    queue = modes.add_parser("desk-queue-check", allow_abbrev=False,
                             help="verify all saved order positions and optionally compare an earlier shift")
    refund_case.display_options(queue)
    queue.add_argument("file", metavar="FILE")
    queue.add_argument("pin", metavar="SHA256")
    queue.add_argument("--previous", nargs=2, action=io.Once, metavar=("FILE", "SHA256"),
                       help="earlier queue file and its separately held digest")
    serve = modes.add_parser("desk", allow_abbrev=False, help="investigate as each original arrives on localhost")
    prep = modes.add_parser("desk-prepare", allow_abbrev=False,
                            help="save a checked handoff at the first question without starting a server")
    prep.set_defaults(handoff=None, resume=None, archive=None, sample_archive=False, worklist=None, save_worklist=None,
                      orders=False)
    for cmd in (prep, serve):
        refund_case.display_options(cmd)
        cmd.add_argument("--intake", action="store_true",
                         help="ask for an initiator register entry before selecting any request")
        cmd.add_argument("--customer", action=io.Once, type=int, choices=range(1, 7), metavar="N",
                         help="simulate a customer retaining request N before registration")
        request_option(cmd)
        source = cmd.add_mutually_exclusive_group(required=True)
        source.add_argument("--new", action="store_true", help="create one fresh synthetic comparison")
        source.add_argument("--source", action=io.Once, nargs=2, metavar=("ORIGINAL", "SHA256"),
                            help="investigate an existing three- or six-cell comparison without new refunds")
        source.add_argument("--case", action=io.Once, nargs=2, metavar=("CASE", "SHA256"))
        if cmd is serve:
            source.add_argument("--orders", action="store_true", help="open a new book of 240 local merchant orders")
            source.add_argument("--worklist", action=io.Once, nargs=2, metavar=("DIR", "OPENING_SHA256"),
                                help="verify and reopen the saved refund queue")
            cmd.add_argument("--save-worklist", action=io.Once, type=Path, metavar="DIR",
                             help="keep ordinary refund cases in a new local directory")
            source.add_argument("--handoff", action=io.Once, nargs=2, metavar=("FILE", "SHA256"),
                                help="reconstruct and continue one verified desk handoff")
        cmd.add_argument("--sdk-python", action=io.Once, type=Path, help="verified local openJiuwen only")
        cmd.add_argument("--out", required=cmd is prep, action=io.Once, type=Path,
                         help="new folder under .local for immutable records")
    serve.add_argument("--resume", action=io.Once, nargs=2, metavar=("RECORD", "SHA256"))
    holders = serve.add_mutually_exclusive_group()
    holders.add_argument("--sample-archive", action="store_true",
                         help="file independent synthetic copies for on-demand collection")
    holders.add_argument("--archive", action=io.Once, nargs=2, metavar=("DIR", "SHA256"),
                         help="use a trusted local deposit for this case, never a path from a handoff")
    study = modes.add_parser("desk-study", allow_abbrev=False, help="compare offline policies on synthetic refunds")
    refund_case.display_options(study)
    study.add_argument("file", metavar="FILE", help="full synthetic desk handoff")
    study.add_argument("pin", metavar="SHA256")
    topic = study.add_mutually_exclusive_group()
    topic.add_argument("--question-range", action="store_true",
                       help="compare applicant-approved sets offline, with the model trial marked incomplete")
    topic.add_argument("--retest", action="store_true",
                       help="compare fixed questions with each candidate's own path in 16 custody conditions")
    topic.add_argument("--statements", action="store_true",
                       help="compare guarded, overconfident and silent replies in the same 16 conditions")
    study.add_argument("--also", nargs=2, action=io.Once, metavar=("FILE", "SHA256"),
                       help="optionally add the other size, three or six requests")
    for name, help_text in (("desk-check", "replay a full handoff or a record with its original case"),
                            ("desk-send", "save a full handoff including the entire synthetic comparison")):
        cmd = modes.add_parser(name, allow_abbrev=False, help=help_text)
        refund_case.display_options(cmd)
        cmd.add_argument("file", metavar="FILE")
        cmd.add_argument("pin", metavar="SHA256")
        cmd.add_argument("--case", required=name == "desk-send", action=io.Once, nargs=2, metavar=("CASE", "SHA256"),
                         help="required for a small record, omit for a full handoff")
        if name == "desk-send":
            cmd.add_argument("--out", action=io.Once, type=Path, help="new JSON file under .local")
        else:
            request_option(cmd)
            cmd.add_argument("--claim", action=io.Once, choices=notes.claims.CLAIMS,
                             help="check a statement against the investigation, exit 2 unless supported and clear")
            cmd.add_argument("--note", action=io.Once, nargs=2, metavar=("FILE", "SHA256"),
                             help="verify the exact bilingual note downloaded with this record")


def load(entry, expected):
    path, pin = entry
    need(PIN.fullmatch(pin), "CHECK_DIGEST")
    raw = files.read(path, desk.LIMIT)
    need(sha256(raw).hexdigest() == pin, "WRONG_RECORD")
    doc = strict(raw)
    need(canonical(doc) == raw and doc["case_sha256"] == expected, "RECORD_BINDING")
    return doc


def describe(doc):
    result = doc["result"]
    return {"finished": bool(result), "turn": doc["route"] and doc["route"]["turn"], "result": result,
            "steps": [s["reply"]["action"] for s in doc["steps"]], "observed": doc["observed"],
            "review": desk.intake.needs_review(doc),
            **({"intake": desk.intake.summary(doc)} if "intake" in doc else {}),
            "recorded_sdk_calls": desk.recorded_calls(doc), "controls": doc["controls"],
            **({"clues": desk.clues.summary(doc)} if doc.get("clues") else {}),
            "new_refund_attempts": 0, "provider_requests": 0, "writes_authorized": False}


class Board:
    def __init__(self, case, guard, folder, pair, agent, args, attempts, checkpoints=None, *, deposit=None):
        self.archive, self.collections = deposit, {}
        self.case, self.guard, self.folder, self.agent = case, guard, folder, agent
        self.args, self.attempts = args, attempts
        self.for_request = getattr(args, "for_request", None)
        self.rounds, self.stopped = 0, False
        self.path = self.doc = self.pin = None
        self.replayed_steps = self.replayed_calls = 0
        self.cases = {}  # Only this desk's own latest ordinary record for each refund.
        self.worklist = None
        self.orders = isinstance(case, orders.Orders)
        self.resumed_pin = None
        self.pair, self.checkpoints = pair, checkpoints or recovery.Checkpoints(args)

    def case_summary(self, pin, doc):
        # Keep only the current position. The order book also holds the original
        # outcomes, which must not supply findings for unopened cases.
        turn, result = doc["route"]["turn"], doc["result"]
        summary = dict(turn=turn, pin=pin, decision=result and result["decision"],
                       review=bool(result and result["review"]), excluded=len(doc["excluded"]))
        if self.orders:
            summary.update(needs_ticket="ticket" in doc["missing"], needs_events="events" in doc["missing"])
        return summary

    def remember_case(self, file, pin, doc):
        self.cases[doc["route"]["turn"]] = (file, self.case_summary(pin, doc))

    def publish(self, doc, new=False, *, resumed=False, restored=False, batch=None):
        self.guard()
        if new:
            self.rounds += 1
            self.collections.clear()
            self.replayed_steps = len(doc["steps"]) if resumed else 0
            self.replayed_calls = desk.recorded_calls(doc) if resumed else 0
        raw = canonical(doc)
        files.directory(self.folder)
        pin = sha256(raw).hexdigest()
        if new:
            self.resumed_pin = pin if resumed else None
        # Multiple applicant answers may precede a single file. Preserve each distinct position.
        suffix = "-clue-" + pin[:16] if doc.get("clues") else ""
        if "intake" in doc:
            suffix = "-intake-" + pin[:16]
        file = self.folder / f"round-{self.rounds:03d}-{len(doc['deliveries'])}{suffix}.json"
        self.checkpoints.pending = recovery.commands(self.pair, (file, pin), self.for_request)["verify"]
        io.write_new(file, raw)
        need(files.read(file, desk.LIMIT) == raw, "RECORD_CHANGED")
        self.doc, self.path, self.pin = doc, file, pin
        if self.ordinary():
            if self.worklist and not restored:
                self.worklist.save(self, switch=resumed and bool(self.cases), batch=batch)
            self.remember_case(file, pin, doc)
        elif doc["route"] and doc.get("clues") and "intake" not in doc:
            # Never resume the point before an applicant was contacted.
            self.cases.pop(doc["route"]["turn"], None)
        self.checkpoints.remember("record", self.commands(), self.check)
        if not self.args.json:
            print(file, self.pin, sep="\n", flush=True)
        return self.snapshot()

    def commands(self):
        return recovery.commands(self.pair, (self.path, self.pin), self.for_request)

    def ordinary(self):
        return (not self.archive and not self.for_request and self.doc["route"] is not None
                and "intake" not in self.doc and not self.doc.get("clues"))

    def snapshot(self):
        route = self.doc["route"]
        cue = {"request_checked": True} if self.for_request else {}
        if self.orders:
            cue["orders"] = [row["order"] for row in self.case.rows]
            cue["batch_size"] = orders.BATCH
            if self.worklist:
                cue["batch_limit"] = refund_worklist.BATCH_LIMIT
                cue["queue_positions"] = len(self.worklist.records)
                cue["review_rows"] = self.worklist.review_rows()
                for row in cue["review_rows"]:
                    if row["state"] == "changed":
                        mark = self.worklist.marks[row["turn"]]
                        previous = self.worklist.records[mark["position"] - 1]
                        row["before"] = self.case_summary(mark["pin"], previous)
        if self.worklist:
            cue["worklist"] = self.worklist.view(route["turn"])
        if self.ordinary():
            cue["cases"] = [summary.copy() for _, (_, summary) in sorted(self.cases.items())]
        active = desk.clues.pending(self.doc)
        if self.doc["waiting"] and not self.archive and not self.doc.get("clues"):
            if not self.worklist and not self.orders:
                cue["question_options"] = desk.clues.options(self.case, self.doc)
            if route:
                cue["if_answered"] = desk_branches.at_desk(self.doc)
        if active and active["selection"] is None:
            applicant = desk.clues.applicant(self.case, self.doc)
            if one := active.get("one"):
                field = one["field"]
                available = one["use"] == "range" or desk.clues.single.can_answer(one)
                applicant = {field: applicant[field]} if available else {}
            cue["applicant"] = applicant
        if desk.clues.memory(self.doc):
            cue["can_reuse"] = True
        if self.doc.get("clues") or "intake" in self.doc:
            cue["resumed_unchanged"] = self.resumed_pin == self.pin
        if route is None and self.doc["intake"]["question_sha256"]:
            cue["registrations"] = desk.intake.examples(self.case)
        return {"record": canonical(self.doc).decode(), "pin": self.pin, "round": self.rounds, **cue,
                "limit": MAX_ROUNDS, "attempts": self.attempts, "en": self.args.en,
                "notes": notes.choices(self.doc) if route else [],
                "engine": desk.engine(self.agent), "commands": self.commands(),
                "replayed": {"steps": self.replayed_steps, "calls": self.replayed_calls},
                "rows": [{"turn": r["turn"], "ref": r["request"][-6:]} for r in self.case.rows],
                "target": route and self.case.row(route["turn"])["request"][-6:], **self.archive_status()}

    def check(self):
        self.guard()
        if self.worklist:
            self.worklist.check()
        need(files.read(self.path, desk.LIMIT) == canonical(self.doc), "RECORD_CHANGED")
        for path, raw in self.collections.items():
            need(files.read(path, desk.LIMIT) == raw, "COLLECTION_CHANGED")

    def action_pin(self):
        # A failed collection changes the holder's record, even when no answer reached the desk.
        # Its receipt commits to the waiting record. Old tabs must see it before acting on that ask.
        if self.collections and self.doc["waiting"]:
            return sha256(next(reversed(self.collections.values()))).hexdigest()
        return self.pin

    def archive_status(self):
        if not self.archive:
            return {}
        reports = []
        for raw in self.collections.values():
            item = strict(raw)
            public = {k: item[k] for k in ("owner", "step", "attempts", "reads", "metadata_reads", "reason")}
            reports.append({**public, "receipt_sha256": sha256(raw).hexdigest()})
        return {"archive": {"setup_reads": self.archive.setup_reads, "receipts": reports,
                            "action_pin": self.action_pin()}}

    def collect(self):
        """Stop after the first failure. Do not even look up the next holder until asked."""
        for _ in consult.ROLES:
            self.check()
            receipt, original = self.archive.take(self.case, self.doc)
            self.check()
            if original is not None:
                turn = self.doc["route"]["turn"]
                updated = desk.deliver(self.case, self.doc, turn, self.agent, supplied=original)
                # The SDK can take time. Do not advance past a record changed during that call.
                self.check()
                self.publish(updated)
            file = self.folder / f"collection-{self.rounds:03d}-{receipt['step']}.json"
            raw = canonical({**receipt, "record_after": self.pin if original is not None else None})
            io.write_new(file, raw)
            self.collections[file] = raw
            self.check()
            if not self.args.json:
                print(file, sha256(raw).hexdigest(), sep="\n", flush=True)
            if original is None or not self.doc["waiting"] or self.doc["waiting"]["to"] == receipt["owner"]:
                break
        return self.snapshot()

    def registration(self, data):
        starting = data["op"] == "intake"
        if starting:
            keys = {"op", "expect", "note"}
            if self.rounds >= MAX_ROUNDS or set(data) not in (keys, keys | {"customer"}):
                raise server.Rejected("INTAKE")
        elif self.doc["route"] or set(data) != {"op", "expect", "question_sha256", "kind", "originals"}:
            raise server.Rejected("REGISTRATION_CLOSED")
        self.check()
        try:
            if starting:
                copy = desk.intake.customer_copy(self.case, data["customer"]) if "customer" in data else None
                entry = desk.intake.start(self.case, data["note"], customer=copy)
            else:
                reply = {k: data[k] for k in ("question_sha256", "kind", "originals")}
                entry = desk.intake.extend(self.case, self.doc["intake"], reply)
        except ValueError as exc:
            code = "CUSTOMER_REFERENCE" if starting and "customer" in data and str(exc) in {
                "CUSTOMER_BATCH", "CUSTOMER_REQUEST", "CUSTOMER_REFERENCE", "CUSTOMER_NUMBER"} else "REGISTRATION"
            raise server.Rejected(code) from exc
        doc = desk.register(self.case, entry, self.agent)
        self.check()
        return self.publish(doc, new=starting)

    def batch_step(self, data):
        work = self.worklist
        if not (self.orders and work and self.ordinary()):
            raise server.Rejected("WORKLIST_MODE")
        if (set(data) != {"op", "expect", "revision", "turns", "index"}
                or type(data["revision"]) is not int or data["revision"] != work.revision
                or type(data["index"]) is not int
                or not refund_worklist.selection(data["turns"], len(self.case.rows))):
            raise server.Rejected("BATCH_INPUT")
        turns, index = data["turns"], data["index"]
        self.check()
        if work.running():
            batch = work.batch
            if index != batch["done"] or turns != batch["turns"]:
                raise server.Rejected("BATCH_CHANGED")
            if data["op"] == "cancel_batch":
                work.save(self, switch=True, batch=dict(batch, cancelled=True))
                return self.snapshot()
        else:
            if index or data["op"] != "batch":
                raise server.Rejected("BATCH_CLOSED")
            batch = dict(turns=turns[:], offset=len(work.records), cancelled=False)
        if (any(n in self.cases for n in turns[index:]) or self.rounds >= MAX_ROUNDS
                or len(work.records) + len(turns) - index > work.limit
                or (not index and self.rounds + len(turns) > MAX_ROUNDS)):
            raise server.Rejected("BATCH_UNAVAILABLE")
        # One request commits one investigation. Both originals come from this
        # order's custody register, never from browser metadata or an earlier row.
        doc = desk.begin(self.case, turns[index], "both", self.agent)
        desk.verify(self.case, doc)
        need(doc["route"]["turn"] == turns[index] and doc["result"] and not doc["excluded"], "BATCH_RECORD")
        self.check()
        return self.publish(doc, new=True, batch=dict(batch, done=index + 1))

    def command(self, data, *, progress=None):
        def accept(ok, code="BAD_INPUT"):
            if not ok:
                raise server.Rejected(code)

        accept(not self.stopped, "DESK_CLOSED")
        accept(type(data) is dict)
        if data == {"op": "sync"}:
            self.check()
            return self.snapshot()
        op = data.get("op")
        if op == "mark":
            work = self.worklist
            accept(self.orders and work and self.ordinary(), "WORKLIST_MODE")
            accept(not work.running(), "BATCH_PENDING")
            accept(set(data) == {"op", "expect", "revision", "turn", "pin", "state"}
                   and type(data["revision"]) is int and type(data["turn"]) is int
                   and data["state"] in ("read", "taken", "clear"))
            accept(data["expect"] == self.action_pin() and data["revision"] == work.revision, "STALE_RECORD")
            self.check()
            turn, state = data["turn"], data["state"]
            row = next((r for r in work.review_rows() if r["turn"] == turn), None)
            accept(row and (turn in work.marks if state == "clear" else row["actions"])
                   and state != row["state"], "WORKLIST_MARK")
            file, item = self.cases[turn]
            accept(data["pin"] == item["pin"], "STALE_RECORD")
            need(files.read(file, desk.LIMIT) == canonical(work.records[row["position"] - 1]), "RECORD_CHANGED")
            work.mark(self, row, state)
            return self.snapshot()
        if op == "queue":
            from demo import refund_order_handover
            accept(self.orders and self.worklist and self.ordinary(), "WORKLIST_MODE")
            accept(set(data) == {"op", "expect", "revision", "previous"}
                   and isinstance(data["previous"], str) and type(data["revision"]) is int)
            accept(data["expect"] == self.action_pin() and data["revision"] == self.worklist.revision,
                   "STALE_RECORD")
            return refund_order_handover.export(self, data["previous"])
        accept(op in ("begin", "resume", "deliver", "stop", "handoff", "collect", "clues", "answer", "reuse",
                      "one", "range", "intake", "register", "retest", "batch", "cancel_batch"))
        accept(data.get("expect") == self.action_pin(), "STALE_RECORD")
        if op in ("batch", "cancel_batch"):
            return self.batch_step(data)
        if self.worklist and self.worklist.running():
            accept(op in ("stop", "handoff", "retest"), "BATCH_PENDING")
        if self.worklist or self.orders:
            accept(op in ("begin", "resume", "deliver", "stop", "handoff", "retest"), "WORKLIST_MODE")
            accept(not self.worklist or op not in ("begin", "deliver") or len(self.worklist.records) < self.worklist.limit,
                   "WORKLIST_FULL")
        if op == "retest":
            self.check()
            try:
                if {"lab", "reply", "coach", "context", "duel"}.intersection(data):
                    from demo import refund_desk_intervention
                    from demo import refund_desk_coach, refund_desk_context, refund_desk_lab, refund_desk_reply
                    views = {"lab": refund_desk_lab, "reply": refund_desk_reply, "coach": refund_desk_coach,
                             "context": refund_desk_context, "duel": refund_desk_intervention}
                    mode = next(k for k in views if k in data)
                    options = {}
                    if mode == "duel" and "swap" in data:
                        accept(type(data["swap"]) is int)
                        options = {"swap": data["swap"]}
                    if mode == "reply" and "program" in data:
                        accept(type(data["program"]) is int and 1 <= data["program"] <= len(refund_desk_coach.coach.EXAMPLES)
                               and type(data.get("reviewer")) is bool)
                        options = {"program": data["program"], "reviewer": data["reviewer"]}
                    accept(set(data) == {"op", "expect", mode, *options} and data[mode] is True and self.doc["route"])
                    verified = desk.verify(self.case, self.doc)
                    request = self.case.row(verified["route"]["turn"])["request"]
                    packet = handoff.compose(self.pair, verified, self.check)
                    result = views[mode].preview(verified, request, digest(packet), **options)
                else:
                    result = retest.browser(self.doc, data)
            except ValueError as exc:
                raise server.Rejected("RETEST_INPUT") from exc
            self.check()
            return result
        accept(not self.for_request or op not in ("begin", "resume", "intake"), "FIXED_REQUEST")
        if op in ("intake", "register"):
            return self.registration(data)
        if op == "collect":
            accept(set(data) == {"op", "expect"} and self.archive is not None)
            accept(self.doc["waiting"] and not self.collections, "COLLECTION_CLOSED")
            return self.collect()
        if op == "handoff":
            accept(set(data) == {"op", "expect"})
            self.check()
            verified = desk.verify(self.case, self.doc)
            raw = canonical(handoff.compose(self.pair, verified, self.check))
            return {"handoff": raw.decode(), "sha256": sha256(raw).hexdigest(),
                    "bytes": len(raw), "record_sha256": self.pin}
        if op == "stop":
            accept(set(data) == {"op", "expect"})
            self.stopped = True
            return {"stopped": True}
        if op == "resume":
            accept(self.ordinary() and set(data) == {"op", "expect", "turn", "pin"})
            turn = data["turn"]
            accept(type(turn) is int and turn != self.doc["route"]["turn"] and turn in self.cases)
            accept(self.rounds < MAX_ROUNDS, "ROUND_LIMIT")
            path, summary = self.cases[turn]
            pin = summary["pin"]
            accept(data["pin"] == pin, "STALE_RECORD")
            self.check()
            try:
                raw = files.read(path, desk.LIMIT)
                accept(sha256(raw).hexdigest() == pin, "STALE_RECORD")
                verified = desk.verify(self.case, strict(raw))
                accept(verified["route"]["turn"] == turn and canonical(verified) == raw)
            except (ValueError, OSError) as exc:
                raise server.Rejected("STALE_RECORD") from exc
            self.check()
            # A continuation owns a new save location. Never append to the earlier round.
            return self.publish(verified, new=True, resumed=True)
        if op == "begin":
            accept(set(data) == {"op", "turn", "start", "expect"})
            turn = data["turn"]
            accept(type(turn) is int and 1 <= turn <= len(self.case.rows) and data["start"] in desk.STARTS)
            accept(self.rounds < MAX_ROUNDS, "ROUND_LIMIT")
            self.check()
            return self.publish(desk.begin(self.case, turn, data["start"], self.agent, progress=progress), new=True)
        accept(self.doc["waiting"] is not None, "DECIDED")
        active = desk.clues.pending(self.doc)
        if op in ("clues", "one", "range", "answer", "reuse"):
            accept(not self.archive, "REGISTERED_ONLY")
            answer = one = None
            if op == "answer":
                accept(set(data) == {"op", "expect", "question_sha256", "kind", "value"})
                accept(active and active["selection"] is None, "NOT_ASKED")
                step = active["steps"][-1]
                accept(data["question_sha256"] == step["question_sha256"], "STALE_CLUE")
                try:
                    answer = desk.clues.reply(active["public"], step, data["kind"], data["value"])
                except ValueError as err:
                    raise server.Rejected("BAD_ANSWER") from err
            elif op in ("one", "range"):
                keys = {"use"} if op == "one" else {"allowed", "share", "field"}
                accept(set(data) == {"op", "expect", "number", "record_sha256", *keys}
                       and not self.doc.get("clues"), "ONE_QUESTION_ONLY")
                try:
                    if op == "range":
                        rows, _ = desk.clues.table(len(self.case.rows), self.doc["waiting"]["to"])
                        one = desk.clues.ranges.plan(rows, data["number"], data["allowed"], data["share"])
                    else:
                        one = desk.clues.single.plan(data["number"], data["use"])
                except (ValueError, OSError) as exc:
                    raise server.Rejected("QUESTION_CHOICE") from exc
                accept(op != "range" or data["field"] == one["field"], "QUESTION_CHANGED")
                accept(data["record_sha256"] == (one["source"] and one["source"]["record_sha256"]),
                       "QUESTION_CHANGED")
            else:
                accept(set(data) == {"op", "expect"} and not active, "CLUE_CLOSED")
                memory = desk.clues.memory(self.doc)
                accept(op != "reuse" or memory, "NO_CLUE_MEMORY")
                accept(op != "clues" or not any("one" in q for q in self.doc.get("clues", [])),
                       "ONE_QUESTION_ONLY")
            self.check()
            updated = desk.clarify(self.case, self.doc, self.agent, answer=answer, reuse=op == "reuse", one=one)
            self.check()
            return self.publish(updated)
        accept(not active, "CLUE_CLOSED")
        accept(set(data) == {"op", "item", "expect"})
        item = data["item"]
        accept(item in consult.NO_FILE or
               (self.archive is None and type(item) is int and 1 <= item <= len(self.case.rows)))
        if self.orders and type(item) is int:
            accept((item - 1) // orders.BATCH == (self.doc["route"]["turn"] - 1) // orders.BATCH, "ORDER_BATCH")
        self.check()
        return self.publish(desk.deliver(self.case, self.doc, item, self.agent, progress=progress))


def opening_copy(doc):
    customer = doc.get("intake", {}).get("customer")
    return {"customer_copy": customer} if customer else {}


def emit(data, args):
    if args.json:
        print(canonical(data).decode(), flush=True)
        return
    if "worklist" in data:
        print("Reopen all saved cases" if args.en else "下次打开全部工单",
              recovery.desk_command(data["worklist"], args.en), sep="\n", flush=True)
    if customer := data.get("customer_copy"):
        print("Keep this synthetic request and batch separately, before registration." if args.en else
              "登记前请另存下面的合成申请号和原批次指纹，供接班人核对。")
        print(customer["reference"])
    if data["status"] == "DESK_READY":
        print("Open this local address" if args.en else "在本机浏览器打开", data["url"], sep="\n")
        print(("New synthetic requests " if args.en else "本次新建合成退款 ") + str(data["attempts"]))
        print("The desk closes after 45 minutes. Ctrl+C to end early." if args.en
              else "45 分钟后自动关闭，提前结束可按 Ctrl+C。")
        print("Keep the case and digest separately." if args.en else "保留原案和单独的指纹。")
        print(data["case"], data["case_sha256"], sep="\n", flush=True)
        if "archive" in data:
            held = data["archive"]
            print("Private deposit for this machine only. To reuse, add --archive DIR SHA256."
                  if args.en else "下方归档留在本机。再次使用时另加 --archive 目录 指纹。")
            print(held["directory"], held["sha256"], sep="\n", flush=True)
    elif data["status"] in ("DESK_SENT", "DESK_PREPARED"):
        ready = data["status"] == "DESK_PREPARED"
        if ready:
            turn = data["turn"]
            if turn is None:
                print("Waiting for an initiator register entry. No request selected. No server is running." if args.en
                      else "等发起人提供登记。还没有选单或查账，本次没有启动网页服务。")
            else:
                print((f"Request {turn} is waiting for the operator's event file. No desk is running." if args.en
                       else f"第 {turn} 笔等维护者交事件文件。还没查账，本次没有启动网页服务。"))
            print(("New synthetic requests " if args.en else "本次新建合成退款 ") + str(data["new_refund_attempts"]))
        print("Full synthetic comparison and selected record. Share only with a trusted reviewer."
              if args.en else "含整场合成原件与选中的进度，只交给可信的复核人。")
        print(data["file"])
        print("Keep this SHA-256 separately." if args.en else "单独保留下方 SHA-256。")
        print(data["sha256"])
        verify, resume = (recovery.desk_command(data["commands"][key], args.en) for key in ("verify", "resume"))
        if ready:
            print("Check first. Exit 2 means pending here. If the file moved, change the path in both commands."
                  if args.en else "先复算。这里退出码 2 表示仍待补件。转交后如位置有变，两条命令都改路径。")
            print(verify)
            print("Continue with plain Python. To use openJiuwen for new steps, append --sdk-python ABSOLUTE_PATH."
                  if args.en else "下方用普通 Python 接手。想让 openJiuwen 处理新步骤，末尾加 --sdk-python 和解释器绝对路径。")
            print(resume)
        else:
            print(verify, resume, sep="\n")
    elif data["status"] == "DESK_ENDED":
        print(data["reason"])
        print("Recheck / reopen this case" if args.en else "复算 / 单独重开这一笔")
        for key in ("verify", "resume"):
            print(recovery.desk_command(data["commands"][key], args.en))
    else:
        recovery.explain(data, args.en)


def prepare(args, progress, checkpoints, sdk):
    """Turn an existing comparison or one new run into a case. Never retry either step."""
    from_file = not args.new
    if from_file:
        checkpoints.stage("正在核对原场和独立指纹，不会新建退款。",
                          "Checking the original run and its digest. No new refunds.")
    elif sdk:
        checkpoints.stage("正在核对 openJiuwen 环境并生成六笔合成退款，首次可能需要几分钟。请勿重复启动。",
                          "Checking openJiuwen and preparing six synthetic refunds. Allow a few minutes. Start only once.")
    else:
        checkpoints.stage("正在生成三笔合成退款。", "Preparing three synthetic refunds.")

    def ready(original):
        progress["attempts"] = 0 if from_file else original.report["sessions"]
        checkpoints.source(original)
        if sdk:
            checkpoints.stage("正在用 openJiuwen 的固定策略调查，未请求在线模型。",
                              "Investigating with a scripted openJiuwen policy. No online model.")
        else:
            checkpoints.stage("正在用普通 Python 核对调查材料。", "Checking the investigation with plain Python.")

    options = SimpleNamespace(command="reuse" if from_file else "start", sdk_python=sdk, out=None)
    if from_file:
        options.source, options.expect_source_sha256 = args.source
    created = refund_case.run(options, progress, source_ready=ready,
                              choose_cell=lambda engine: "B-sequence" if engine == "openjiuwen" else "B-follow")
    return (files.directory(created["folder"]), created["case_sha256"]), created["refund_attempts_this_command"]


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
              **({"worklist": board.worklist.command()} if board.worklist else {}),
              **(opening_copy(board.doc) if not board.resumed_pin else {}),
              **({"archive": board.archive.terminal()} if board.archive else {}),
              "provider_requests": 0, "writes_authorized": False}, args)
        try:
            return host.listen()
        except KeyboardInterrupt:
            if board.checkpoints.pending:
                raise
            return "INTERRUPTED"


def recheck(pair, entry, progress, original=None):
    old = load(entry, pair[1])
    case, _, guard = open_case(pair, progress)
    progress["stage"] = "replay"
    replayed = desk.verify(case, old)

    def checked_record():
        need(canonical(load(entry, pair[1])) == canonical(replayed), "RECORD_CHANGED")
        guard()
        if original:
            handoff.unchanged(original)

    checked_record()
    return case, guard, replayed, checked_record


def review(args, progress, checkpoints):
    entry = (args.file, args.pin)
    if args.case:
        pair = (files.directory(args.case[0]), args.case[1])
        case, _, checked, unchanged = recheck(pair, entry, progress)
        if args.command == "desk-send":
            progress["stage"] = "save"
            emit(handoff.send(pair, checked, args.out, unchanged, checkpoints), args)
            return 0
        if args.for_request is not None:
            desk.intake.check_request(case, checked, args.for_request)
            unchanged()
    else:
        checked, _ = handoff.receive(entry, progress, publish=False, for_request=args.for_request)
        def unchanged():
            handoff.unchanged(entry)

    if args.command == "desk-retest":
        return retest.run(checked, args, unchanged, progress, checkpoints)
    result = describe(checked)
    if args.for_request is not None:
        result["request_check"] = ("OPENING_ONLY" if not checked["route"] else
                                   "FROM_OPENING" if opening_copy(checked) else "AT_REVIEW")
    if not args.case:
        result["handoff_sha256"] = args.pin
    if args.claim or args.note:
        progress["stage"] = "claim"
        need(checked["route"], "REGISTRATION_REQUIRED")
        item = notes.check(checked, args.claim, args.note)
        if args.case:
            unchanged()
        else:
            handoff.unchanged(entry)
        result.update(note=item, note_sha256=digest(item), note_checked=bool(args.note),
                      claim_supported=item["verdict"] == "SUPPORTED")
    if args.json:
        emit({"status": "DESK_CHECKED", "record_sha256": digest(checked),
              "case_sha256": checked["case_sha256"], "sdk_calls_this_command": 0, **result}, args)
    else:
        recovery.show_customer(checked, args.en, result.get("request_check"))
        recovery.show_record(checked, digest(checked), args.en, not args.case)
        if "note" in result:
            notes.show(result["note"], args.en)
        elif checked["route"]:
            print("Check a specific statement with --claim posted, settled or retry."
                  if args.en else "在核对命令末尾加 --claim posted、settled 或 retry，分别核对入账、到账或重发权限。")
    return 2 if result["review"] or result.get("claim_supported") is False else 0


def save_opening(board, opening, progress):
    """Only the audited first question can be sent, with no replies from the holder yet."""
    progress["stage"] = "opening"
    checked = desk.verify(board.case, opening)
    if checked["route"] is None:
        need(not checked["intake"]["history"] and not checked["steps"], "NOT_FIRST_QUESTION")
    else:
        need(not checked["deliveries"] and checked["result"] is None and checked["waiting"]
             and checked["waiting"]["to"] == "operator" and len(checked["steps"]) == 1
             and checked["route"]["engines"] == [desk.engine(board.agent)], "NOT_FIRST_QUESTION")
    board.publish(checked, new=True)
    progress["stage"] = "save"
    sent = handoff.send(board.pair, checked, board.folder / "opening.json", board.check, board.checkpoints,
                        replay=progress)
    if board.args.en:
        sent["commands"] = {name: cmd + " --en" for name, cmd in sent["commands"].items()}
    route = checked["route"]
    emit({**sent, **opening_copy(checked), "status": "DESK_PREPARED", "case": str(board.pair[0]), "turn": route and route["turn"],
          "engine": desk.engine(board.agent), "first_question_sdk_calls": desk.recorded_calls(checked),
          "new_refund_attempts": board.attempts, "refund_retries": 0, "finished": False,
          "waiting_for": "operator" if route else "registration"}, board.args)
    return 0


def execute(args, progress, checkpoints):
    preparing = args.command == "desk-prepare"
    if args.command == "desk-queue-check":
        from demo import refund_order_handover
        progress["stage"] = "queue"
        return refund_order_handover.run(args)
    if args.command == "desk-study":
        from demo import refund_desk_study
        return refund_desk_study.run(args, progress)
    if not preparing and args.command != "desk":
        return review(args, progress, checkpoints)
    resume, sdk = args.resume, args.sdk_python
    need(not resume or args.case, "RESUME_NEEDS_CASE")
    need(not (args.intake or args.customer) or not (args.handoff or resume), "INTAKE_WITH_RESUME")
    need(args.for_request is None or (not args.customer and (args.case or args.handoff)), "CUSTOMER_INPUT")
    need(not (args.new and args.customer and args.customer > 3 and not sdk), "CUSTOMER_NUMBER")
    intake = args.intake or args.customer is not None or args.for_request is not None
    need(not args.archive or not args.new, "ARCHIVE_NEEDS_CASE")
    deposit = archive.Archive.existing(*args.archive) if args.archive else None
    if sdk:
        if args.worklist and not sdk.is_absolute():
            sdk = args.sdk_python = Path.cwd() / sdk
        need(sdk == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
    pages = None
    if not preparing:
        try:
            pages = server.assets()
        except (OSError, UnicodeError):
            progress["stage"] = "desk_assets"
            raise ValueError("DESK_ASSETS_UNAVAILABLE") from None
    setup.local(setup.ROOT, ".local").mkdir(exist_ok=True)
    inputs = [] if args.new or args.handoff or args.worklist or args.orders else [(args.case or args.source)[0]]
    if deposit:
        deposit.require_separate(inputs, args.handoff or resume)
        inputs.append(deposit.root)
    folder = files.destination(args.out or setup.ROOT / ".local" / ("refund-desk-" + uuid4().hex), inputs)
    worklist = refund_worklist.prepare(args, inputs, folder)
    if preparing:
        # Claim the requested folder before any synthetic refund, even if preparation is interrupted.
        progress["stage"] = "destination"
        recovery.argument(folder)
        folder.mkdir()
        progress["records"] = str(folder)
    attempts = 0
    if args.handoff:
        checkpoints.stage("正在从交接文件复算原场、原案和进度。", "Rebuilding the comparison, case and record.")
        received, ready = handoff.receive(args.handoff, progress, publish=True, for_request=args.for_request)
        pair = (ready / "case", received["case_sha256"])
        resume = (ready / "record.json", digest(received))
    elif args.orders:
        need(not (intake or deposit or args.sample_archive), "ORDER_MODE")
        folder.mkdir()
        pair = orders.create(folder / "case")
    elif args.case:
        pair = (files.directory(args.case[0]), args.case[1])
    else:
        pair, attempts = prepare(args, progress, checkpoints, sdk)
    need(PIN.fullmatch(pair[1]), "CHECK_DIGEST")
    progress.clear()
    progress.update(stage="record", attempts=attempts)
    checkpoints.stage("正在核对原案和进度。", "Checking case and progress.")
    if resume:
        case, guard, replayed, checked_record = recheck(pair, resume, progress, args.handoff)
        if worklist:
            refund_worklist.ordinary(replayed)
        if args.for_request is not None:
            desk.intake.check_request(case, replayed, args.for_request)
            checked_record()
        checkpoints.case(pair, checked_record, (Path(resume[0]).absolute(), resume[1]))
        need(not ((deposit or args.sample_archive) and replayed.get("clues")), "CLUE_ARCHIVE")
        if sdk and not args.json and not args.worklist:
            # Show only the independently checked history. Read it again after the SDK loads.
            checkpoints.say("交接时的进度，尚未执行新步骤。", "Saved position before any new steps.")
            recovery.show_record(replayed, resume[1], args.en, False)
            checkpoints.say("可另开终端只读复核下方进度，勿重复启动。",
                            "Recheck the saved position in another terminal. Do not start a second desk.",
                            recovery.desk_command(checkpoints.latest["verify"], args.en))
    else:
        case, turn, guard = open_case(pair, progress)
        need(not isinstance(case, orders.Orders) or not intake, "ORDER_MODE")
        value = args.customer if args.customer is not None else args.for_request
        customer = desk.intake.customer_copy(case, value) if value is not None else None
        checkpoints.case(pair, guard)
    if isinstance(case, orders.Orders):
        need(not (preparing or deposit or args.sample_archive or intake), "ORDER_MODE")
        if worklist:
            worklist.limit = orders.COUNT * 4
    if sdk and (args.case or args.handoff or args.orders):
        progress["stage"] = "environment"
        checkpoints.stage("正在核对本机 openJiuwen 版本与依赖。", "Checking the local openJiuwen version and dependencies.")
        refund_case.source.check_sdk(sdk)
    progress["stage"] = "destination"
    if not preparing and not args.orders:
        folder.mkdir()
    files.directory(folder)
    progress["records"] = str(folder)
    if args.sample_archive:
        guard()
        deposit = archive.deposit(case, folder / "filed")
        guard()
    progress["stage"] = "engine"
    if sdk:
        checkpoints.stage("正在加载 openJiuwen 组件。已保存的步骤只复算。",
                          "Loading openJiuwen components. Saved steps are replayed only.")
    else:
        checkpoints.stage("接下来的步骤由本机规则处理。", "New steps will use local rules.")
    with native.session(sdk, folder / "engine") if sdk else nullcontext() as agent:
        board = Board(case, guard, folder, pair, agent, args, attempts, checkpoints, deposit=deposit)
        if sdk:
            if resume:
                checkpoints.stage("组件已加载。正在重查原件和接手进度。", "Components loaded. Rechecking files and progress.")
            elif intake:
                checkpoints.stage("组件已加载。正在准备交班登记。", "Components loaded. Preparing the register.")
            else:
                checkpoints.stage("组件已加载。正在处理第一问。", "Components loaded. Processing the first question.")
        if resume:
            checked_record()
            opening = replayed
        elif intake:
            note = desk.intake.example(case, args.en) if not customer else (
                "That ¥25 refund timed out. Can we try again?" if args.en else "这笔 25 元退款超时了，能再退一次吗？")
            entry = desk.intake.start(case, note, customer=customer)
            opening = desk.register(case, entry)
        else:
            opening = desk.begin(case, turn, "ticket", agent)
        if preparing:
            guard()
        else:
            board.worklist = worklist
            if args.worklist:
                progress["stage"] = "worklist"
                opening = worklist.restore(board, opening)
            board.publish(opening, new=True, resumed=bool(resume), restored=bool(args.worklist))
            progress["stage"] = "open"
            reason = serve(board, pages, args, pair, progress)
            board.check()
        progress["stage"] = "audit"
    if preparing:
        return save_opening(board, opening, progress)
    board.check()
    if reason is None:
        progress["stage"] = "open"
        raise ValueError("DESK_OPEN_FAILED")
    emit({"status": "DESK_ENDED", "reason": reason, "records": str(folder),
          **({"worklist": worklist.command()} if worklist else {}),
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
