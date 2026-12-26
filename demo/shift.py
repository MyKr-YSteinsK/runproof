"""Exchange synthetic RunProof handoffs offline. Exit 2 means follow-up, 3 means rejected input."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from demo import shift_roster
from integrations.openjiuwen.inquiry import bridge, followup, review, rollback, shift, split_supplement, supplements
from integrations.openjiuwen.inquiry.session import make_dir, write_new
from integrations.openjiuwen.inquiry.sources import PIN, digest, need, read_bytes, strict


class SavedInputRejected(ValueError):
    def __init__(self, reason, role, expected):
        super().__init__(reason)
        self.role = role
        self.expected = expected


def rejection_reason(exc):
    if isinstance(exc, ValueError) and re.fullmatch(r"[A-Z_0-9]{2,64}", str(exc)):
        return str(exc)
    return "UNREADABLE"


def load_saved(path, pin, limit, role):
    if not PIN.fullmatch(pin):
        raise SavedInputRejected("INVALID_PIN", role, None)
    try:
        return shift.load(path, pin, limit)
    except FileNotFoundError as exc:
        raise SavedInputRejected("MISSING_FILE", role, pin) from exc
    except (ValueError, OSError, RecursionError) as exc:
        raise SavedInputRejected(rejection_reason(exc), role, pin) from exc


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="cmd", required=True)
    for key, help_text in (
        ("example", "create eight synthetic tickets, first receipt and final receipt"),
        ("review-example", "make ten synthetic requests including a one-cent discrepancy"),
        ("send", "declare scope using one or more --ticket FILE SHA256 pairs"),
        ("receive", "match unordered ticket files against a separately pinned register"),
        ("supply", "fill gaps without changing the register"),
        ("extend", "sender only - append to a complete register and issue a NEW scope pin"),
        ("check", "recompute a received batch without writing files"),
        ("extract", "recover every received ticket at its original position"),
        ("compare", "check that every earlier file is still present and list changes"),
        ("worksheet", "make a masked evidence sheet and blank review reply"),
        ("grade", "check a review reply without approving any business action"),
        ("request-evidence", "export locations and evidence types for selected held requests"),
        ("accept-evidence", "check requested revisions and recompute the entire handoff"),
        ("split-evidence", "store requested revisions in a second batch or verify its handoff"),
        ("audit", "look for contradictory rollbacks with a narrow rule or offline openJiuwen tools"),
    ):
        sub = commands.add_parser(key, help=help_text, allow_abbrev=False)
        if key not in ("example", "review-example", "send", "receive"):
            sub.add_argument("--batch", nargs=2, metavar=("FILE", "SHA256"), required=True)
            sub.add_argument("--register-pin", required=True, help="sender's independently kept register SHA256")
        if key in ("send", "extend"):
            sub.add_argument("--ticket", nargs=2, action="append", metavar=("FILE", "SHA256"), required=True)
        if key == "receive":
            sub.add_argument("--register", nargs=2, metavar=("FILE", "SHA256"), required=True)
        if key in ("receive", "supply"):
            sub.add_argument("--files", nargs="+", required=key == "supply", default=[])
        if key == "compare":
            sub.add_argument("--before", nargs=3, metavar=("FILE", "SHA256", "REGISTER_SHA256"), required=True)
        if key == "grade":
            sub.add_argument("--reply", nargs=2, metavar=("FILE", "SHA256"), required=True)
        if key == "request-evidence":
            sub.add_argument("--case", action="append", required=True, help="position label such as Q7")
        if key in ("accept-evidence", "split-evidence"):
            sub.add_argument("--request", nargs=2, required=True, metavar=("FILE", "SHA256"))
            sub.add_argument("--ticket", nargs=2, action="append", required=key == "accept-evidence", metavar=("FILE", "SHA256"))
        if key == "split-evidence":
            sub.add_argument("--supplement", nargs=3, metavar=("FILE", "SHA256", "REGISTER_SHA256"))
            sub.add_argument("--resume", nargs=3, metavar=("SUPPLEMENT_BATCH", "OLD_RECORD", "OLD_RECORD_SHA256"))
            mode = sub.add_mutually_exclusive_group(required=True)
            mode.add_argument("--out", type=Path)
            mode.add_argument("--verify", nargs=2, metavar=("FILE", "SHA256"))
            mode.add_argument("--inspect-resume", action="store_true", help="recheck a saved checkpoint without writing")
        if key == "audit":
            sub.add_argument("--follow-up", choices=followup.MODES,
                             help="one extra masked lookup for flags with multiple active tickets or all flags")
            sub.add_argument("--sdk-python", type=Path, help="verified Windows SDK venv python.exe, no provider")
            mode = sub.add_mutually_exclusive_group(required=True)
            mode.add_argument("--out", type=Path, help="new directory below .local")
            mode.add_argument("--verify", action="append", nargs=2, metavar=("FILE", "SHA256"),
                              help="compare a downloaded offline-rule record with this batch, write nothing")
        elif key not in ("check", "compare", "grade", "split-evidence"):
            sub.add_argument("--out", type=Path, required=True, help="new directory below .local")
    shift_roster.commands(commands)
    return parser.parse_args(argv)


def extract(batch, folder):
    for i, packet in enumerate(batch["packets"], 1):
        if packet is not None:
            pin = write_new(folder / f"{i:02}.ticket.json", packet)
            need(pin == batch["register"]["tickets"][i - 1], "OUTPUT_SLOT")


def write_exchange(batch, folder, copies=0, delta=None):
    info = shift.summary(batch) | {"copies_ignored": copies}
    write_new(folder / "register.json", batch["register"])
    write_new(folder / "batch.json", batch)
    if delta is not None:
        info["changes"] = delta
    write_new(folder / "receipt.json", info)
    return info


def reply_file(path, expected):
    raw = read_bytes(path, review.MAX_REPLY)
    need(sha256(raw).hexdigest() == expected, "WRONG_REPLY")
    return strict(raw)


def execute(args):
    cmd = args.cmd
    if cmd in shift_roster.COMMANDS:
        return shift_roster.execute(args)
    if cmd == "review-example":
        return write_exchange(shift.review_example(), make_dir(args.out))
    if cmd == "example":
        first, full = shift.example()
        pin = digest(full["register"])
        changes = shift.compare(first, pin, full, pin)
        folder = make_dir(args.out)
        extract(full, folder)
        initial = write_new(folder / "first.json", first)
        return write_exchange(full, folder, delta=changes) | {"first_sha256": initial}
    if cmd in ("send", "extend"):
        need(len(args.ticket) <= shift.MAX_FILES, "TOO_MANY_FILES")
        files = (shift.load(path, pin, shift.MAX_INPUT) for path, pin in args.ticket)
        if cmd == "send":
            batch, copies = shift.send(files)
            return write_exchange(batch, make_dir(args.out), copies)
    if cmd == "receive":
        register = shift.load(*args.register, shift.MAX_REGISTER)
        batch, copies = shift.receive(register, args.register[1], shift.read_files(args.files))
        return write_exchange(batch, make_dir(args.out), copies)

    pin = args.register_pin
    batch = shift.verify(shift.load(*args.batch), pin)
    info = shift.summary(batch)
    if cmd == "extract":
        folder = make_dir(args.out)
        extract(batch, folder)
        write_new(folder / "register.json", batch["register"])
    elif cmd in ("supply", "extend"):
        if cmd == "supply":
            files = shift.read_files(args.files)
        current, copies = shift.supply(batch, pin, files, extend=cmd == "extend")
        changes = shift.compare(batch, pin, current, digest(current["register"]))
        return write_exchange(current, make_dir(args.out), copies, changes)
    elif cmd == "compare":
        before, batch_pin, old_pin = args.before
        info["changes"] = shift.compare(shift.load(before, batch_pin), old_pin, batch, pin)
    elif cmd == "worksheet":
        sheet = review.worksheet(batch, pin)
        folder = make_dir(args.out)
        info["worksheet_sha256"] = write_new(folder / "worksheet.json", sheet)
        info["template_sha256"] = write_new(folder / "reply.json", review.template(sheet))
    elif cmd == "grade":
        info["grade"] = review.grade(batch, pin, reply_file(*args.reply)) | {"file_sha256": args.reply[1]}
    elif cmd == "request-evidence":
        order = supplements.request(batch, pin, args.case)
        folder = make_dir(args.out)
        return info | {"request_sha256": write_new(folder / "request.json", order), "request": order}
    elif cmd == "accept-evidence":
        order = shift.load(*args.request, supplements.MAX_REQUEST)
        need(len(args.ticket) <= shift.MAX_FILES, "TOO_MANY_FILES")
        packets = (shift.load(path, expected, shift.MAX_INPUT) for path, expected in args.ticket)
        current, changes, copies = supplements.apply(batch, pin, order, packets)
        return write_exchange(current, make_dir(args.out), copies, changes)
    elif cmd == "split-evidence":
        args_match = (args.out and args.ticket and not args.supplement
                      or args.verify and args.supplement and not args.ticket and not args.resume
                      or args.inspect_resume and args.resume and not args.ticket and not args.supplement)
        need(args_match, "SPLIT_INPUTS")
        order = shift.load(*args.request, supplements.MAX_REQUEST)
        if args.verify:
            path, raw_pin, scope = args.supplement
            report = split_supplement.verify(batch, pin, order, shift.load(path, raw_pin), scope)
            return shift_roster.verify_record(report, [args.verify]) | {
                "status": report["status"], "waiting": report["waiting"], "changes": report["changes"],
                "holds": [row for row in report["cases"] if row["status"] == "manual_review"]}
        inputs = args.ticket or []
        need(len(inputs) <= shift.MAX_FILES, "TOO_MANY_FILES")
        packets = (shift.load(path, expected, shift.MAX_INPUT) for path, expected in inputs)
        progress = {}
        if args.resume:
            path, report_file, report_pin = args.resume
            saved = load_saved(report_file, report_pin, split_supplement.MAX_REPORT, "prior_record")
            try:
                supplement_pin = split_supplement.saved_batch_pin(saved)
                original = saved["batches"][0]
                need(type(original) is dict and original.get("batch") == args.batch[1]
                     and original.get("register") == pin and saved.get("request_sha256") == args.request[1],
                     "SAVED_SPLIT_CHANGED")
            except ValueError as exc:
                raise SavedInputRejected(rejection_reason(exc), "prior_record", report_pin) from exc
            earlier = load_saved(path, supplement_pin, shift.MAX_BATCH, "prior_supplement")
            follow, report, resumed = split_supplement.resume(batch, pin, order, earlier, saved, packets)
            progress = {"resumed": resumed}
            if args.inspect_resume:
                return report | progress | {"record_sha256": digest(report)}
        else:
            follow, report = split_supplement.prepare(batch, pin, order, packets)
        folder = make_dir(args.out)
        write_new(folder / "supplement.json", follow)
        record_pin = write_new(folder / "split.json", report)
        return report | progress | {"record_sha256": record_pin}
    elif cmd == "audit":
        if args.verify:
            need(not args.sdk_python, "SDK_REQUIRES_OUTPUT")
            result = rollback.audit(batch, pin, mode=args.follow_up)
            return shift_roster.verify_record(result, args.verify) | {
                "status": info["status"], "batch_sha256": info["batch_sha256"],
                "matched_flags": result["matched_flags"], "partial_flags": result["partial_flags"],
                "abstentions": result["abstentions"], "followup": result.get("followup")}
        folder = make_dir(args.out)
        if args.sdk_python:
            with bridge.worker(args.sdk_python, folder / "framework") as worker:
                result = rollback.audit(batch, pin, worker, mode=args.follow_up)
        else:
            result = rollback.audit(batch, pin, mode=args.follow_up)
        info["audit_sha256"] = write_new(folder / "audit.json", result)
        info["audit"] = result
    return info


def main(argv=None):
    try:
        result = execute(arguments(argv))
    except SavedInputRejected as exc:
        print(json.dumps({"integrity": "REJECTED", "reason": str(exc), "input": exc.role,
                          "expected_sha256": exc.expected, "writes_authorized": False}), file=sys.stderr)
        return 3
    except split_supplement.RevisionConflict as exc:
        print(json.dumps({"integrity": "REJECTED", "reason": str(exc), "position": exc.position,
                          "writes_authorized": False}), file=sys.stderr)
        return 3
    except (ValueError, TypeError, OSError, OverflowError, KeyError, AttributeError, RecursionError, IndexError,
            RuntimeError) as exc:
        reason = rejection_reason(exc)
        print(json.dumps({"integrity": "REJECTED", "reason": reason, "writes_authorized": False}), file=sys.stderr)
        return 3
    print(json.dumps({"integrity": "RECOMPUTED", **result}, ensure_ascii=True))
    return 0 if result["status"] == "CHECKED" and result.get("grade", {}).get("matched", True) else 2


if __name__ == "__main__":
    raise SystemExit(main())
