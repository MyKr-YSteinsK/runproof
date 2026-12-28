"""A local holder answers only the question on screen. Neither the grant nor file paths travel."""
from dataclasses import dataclass
import os
from pathlib import Path
import stat

from community.openjiuwen import evidence, lookup_evidence as lookup, review_refunds as io
from demo import refund_relay_files as files
from integrations.openjiuwen.inquiry import refund_consult as consult, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, fields, need, strict

SCHEMA = "runproof-local-deposit/v1"
RECEIPT = "runproof-local-collection/v1"
BOXES = tuple(f"box-{n:02d}" for n in range(1, 17))
LIMIT = 256 * 1024
ERRORS = (OSError, TypeError, KeyError, ValueError, OverflowError, RecursionError)


def deposit(case, root):
    """Build a separate test fixture. Count these reads separately from replies to the desk."""
    folders = {3: ((2, 3, 1), (3, 1, 2)), 6: ((2, 6, 1, 5, 3, 4), (6, 3, 5, 1, 4, 2))}
    orders = dict(zip(("operator", "initiator"), folders[len(case.rows)], strict=True))
    base, _ = case.pair(case.row(1)["cell"])
    root.mkdir()
    holders = {}
    for owner, order in orders.items():
        entries = []
        (root / owner).mkdir()
        for box, turn in zip(BOXES, order):
            raw = (canonical(base.directory.packets[turn]) if consult.ROLES[owner] == "ticket"
                   else case.events[case.row(turn)["cell"]])
            folder = root / owner / box
            folder.mkdir()
            file = folder / "export.json"
            io.write_new(file, raw)
            need(files.read(file, LIMIT) == raw, "DEPOSIT_CHANGED")
            entries.append([box, evidence.digest(raw)])
        holders[owner] = {"index": {"schema": lookup.SCHEMA, "entries": entries},
                          "allowed": [key for key, _ in entries]}
    raw = canonical({"schema": SCHEMA, "case_sha256": case.pin, "holders": holders})
    io.write_new(root / "private.json", raw)
    need(files.read(root / "private.json", lookup.LIMIT) == raw, "INDEX_CHANGED")
    return Archive(root, evidence.digest(raw), len(case.rows) * len(orders))


def stamp(path):
    files.directory(path.parent)
    info = path.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
         not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT, "NOT_PLAIN")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def request(case, saved):
    waiting = saved["waiting"]
    owner = waiting["to"]
    origin, _ = case.pair(case.row(saved["route"]["turn"])["cell"])
    register = origin.register()
    book = evidence.Register.load(register, evidence.digest(register), [consult.ROLES[owner]])
    query = evidence.encode({"schema": evidence.REQUEST, "to": owner,
                             "sha256": [waiting["expected"]], "writes_authorized": False})
    return book, query, owner, waiting["reference"]


@dataclass(frozen=True)
class Archive:
    root: Path
    pin: str
    setup_reads: int = 0

    @classmethod
    def existing(cls, directory, pin):
        need(PIN.fullmatch(pin), "CHECK_DIGEST")
        return cls(files.directory(directory), pin)

    def require_separate(self, folders, record):
        """The full case snapshot visits every file, so check separation before taking it."""
        root = self.root.resolve(strict=True)
        for folder in folders:
            source = files.directory(folder).resolve(strict=True)
            need(not (root.is_relative_to(source) or source.is_relative_to(root)), "ARCHIVE_OVERLAP")
        if record:
            parent = Path(os.path.abspath(record[0])).parent
            folder = files.require_received_directory(files.ROOT, parent, allow_local_root=True)
            need(not folder.resolve(strict=True).is_relative_to(root), "ARCHIVE_OVERLAP")

    def terminal(self):
        return {"directory": str(self.root), "sha256": self.pin, "setup_reads": self.setup_reads}

    def take(self, case, saved):
        """One grant lookup, at most one candidate. Never turn a failed lookup into a new offer."""
        verified = desk.verify(case, saved)
        need(verified["waiting"], "NO_REQUEST")
        scope = request(case, verified)
        _, _, owner, reference = scope
        log = {"schema": RECEIPT, "case_sha256": case.pin, "record_before": digest(saved),
               "owner": owner, "reference": reference, "step": len(saved["steps"]),
               "archive_sha256": self.pin, "selection_sha256": None, "attempts": 0, "reads": 0,
               "metadata_reads": 0, "writes_authorized": False, "issuer_verified": False}

        def manifest():
            data = files.read(self.root / "private.json", lookup.LIMIT)
            log["metadata_reads"] += 1
            need(evidence.digest(data) == self.pin, "INDEX_CHANGED")
            return data

        def stop(reason):
            return {**log, "reason": reason}, None

        try:
            raw = manifest()
            doc = strict(raw)
            fields(doc, "schema", "case_sha256", "holders")
            need(raw == canonical(doc) and doc["schema"] == SCHEMA and
                 doc["case_sha256"] == case.pin, "WRONG_DEPOSIT")
            fields(doc["holders"], *consult.ROLES)
            holder = doc["holders"][owner]
            if holder is None:
                return stop("NO_GRANT")
            fields(holder, "index", "allowed")
            allowed = holder["allowed"]
            index = evidence.encode(holder["index"])
            need(type(allowed) is list and len(allowed) <= len(BOXES) and
                 all(key in BOXES for key in allowed), "UNKNOWN_BOX")
            if not allowed:
                return stop("NO_GRANT")
            # Only the caller selects the root. Even the signed-off grant can name fixed boxes only.
            paths = [self.root / owner / key / "export.json" for key in allowed]
            binding = digest([self.pin, log["record_before"], [str(p) for p in paths]])
            query = scope, index, evidence.digest(index), allowed
            preview = lookup.locate(*query, binding=binding)
            log["selection_sha256"] = preview["selection_sha256"]
        except ERRORS:
            return stop("INDEX_INVALID")

        opened = {}

        def fetch(position):
            path = paths[position - 1]
            log["attempts"] += 1
            opened[path] = stamp(path)
            data = files.read(path, LIMIT)
            log["reads"] += 1
            return data

        try:
            need(manifest() == raw, "INDEX_CHANGED")
            outcome, original = lookup.collect(*query, log["selection_sha256"], fetch, binding=binding)
            need(manifest() == raw and all(stamp(p) == before for p, before in opened.items()), "CHANGED")
        except ERRORS:
            return stop("FILE_UNAVAILABLE" if log["attempts"] and not log["reads"] else "INPUT_CHANGED")
        need(outcome["reads"] == log["attempts"] == log["reads"] <= 1, "READ_COUNT")
        if original is None:
            return stop(outcome["reason"])
        need(outcome["status"] == "MATCH" and
             evidence.digest(original) == verified["waiting"]["expected"], "WRONG_ORIGINAL")
        return {**log, "reason": "MATCH"}, original
