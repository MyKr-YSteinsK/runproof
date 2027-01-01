"""Check only the explicitly supplied private receipts, never recontact the holder."""

from copy import deepcopy
from itertools import permutations
from pathlib import Path
from shutil import copyfile
from unittest.mock import patch

from ci.refund_desk_pickup_checks import candidates, load, run
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_desk_shift_checks import batch
from ci.refund_transfer_checks import hashes
from demo import refund_desk_archive as archive, refund_desk_holder as holder, refund_desk_pickup as host
from integrations.openjiuwen.inquiry import desk_holder as rules, desk_pickup as decision, desk_shift as shift
from integrations.openjiuwen.inquiry.sources import canonical, digest


def documents(case):
    docs = candidates(case)
    source = batch(case, *docs)
    before = shift.build(source)
    choice = decision.choices(before, source.items)
    report = decision.report(before, source.items, choice, None)
    record = docs[3]
    intent = {"archive_sha256": "a" * 64, "before_sha256": digest(before),
              "choice": choice, "setup_reads": 0, "writes_authorized": False}
    log = {"schema": archive.RECEIPT, "case_sha256": case.pin, "record_before": digest(record),
           "owner": record["waiting"]["to"], "reference": record["waiting"]["reference"],
           "step": len(record["steps"]), "archive_sha256": intent["archive_sha256"], "selection_sha256": "b" * 64,
           "metadata_reads": 3, "attempts": 1, "reads": 1, "reason": "WRONG_FILE",
           "issuer_verified": False, "writes_authorized": False}
    return before, report, record, intent, log


def fixture(folder, report, intent, log):
    folder.mkdir()
    link = {"intent_sha256": digest(intent), "collection_sha256": digest(log), "report_sha256": digest(report)}
    for name, doc in zip(holder.PARTS, (intent, log, link)):
        (folder / name).write_bytes(canonical(doc))
    return folder, digest(link)


class DeskHolderChecks:
    def test_desk_holder_accepts_only_reachable_counter_states_including_late_changes(self):
        _, report, record, intent, original = documents(self.desk_case())
        for reason, meta, attempts, reads in (
                ("INDEX_INVALID", 0, 0, 0), ("INDEX_INVALID", 1, 0, 0), ("NO_GRANT", 1, 0, 0),
                ("INCOMPLETE_INDEX", 3, 0, 0), ("NO_ENTRY", 3, 0, 0), ("MULTIPLE_COPIES", 3, 0, 0),
                ("OUTSIDE_GRANT", 3, 0, 0), ("FILE_UNAVAILABLE", 2, 1, 0),
                ("INPUT_CHANGED", 1, 0, 0), ("INPUT_CHANGED", 2, 1, 1), ("INPUT_CHANGED", 3, 1, 1),
                ("WRONG_FILE", 3, 1, 1)):
            with self.subTest(reason=reason, meta=meta):
                log = dict(original, reason=reason, metadata_reads=meta, attempts=attempts, reads=reads)
                if reason in ("NO_GRANT", "INDEX_INVALID"):
                    log["selection_sha256"] = None
                result = rules.check_collection(report, record, intent, log)
                self.assertEqual(result["candidate"], ("NO_ATTEMPT", "ATTEMPT_ONLY", "COMPLETE_READ")[attempts + reads])
                for field, value in (("reads", True), ("reads", 1.0), ("attempts", -1), ("attempts", 2),
                                     ("metadata_reads", 4), ("selection_sha256", "bad")):
                    with self.assertRaises(ValueError):
                        rules.check_collection(report, record, intent, {**log, field: value})
        for change in (dict(reason="MATCH"), dict(reason="ONE_ENTRY"), dict(reason="NO_GRANT"),
                       dict(reason="INPUT_CHANGED", reads=0), dict(reason="FILE_UNAVAILABLE", metadata_reads=3),
                       dict(reason="FILE_UNAVAILABLE", metadata_reads=2), dict(reads=0), dict(selection_sha256=None)):
            with self.assertRaises(ValueError):
                rules.check_collection(report, record, intent, {**original, **change})

    def test_desk_holder_rejects_changed_request_choice_grant_or_claim_even_under_new_digests(self):
        _, report, record, intent, log = documents(self.desk_case())
        root = self.desk_board().folder
        packet = {"case": {"cells": self.data["cells"]}, "record": record}
        def read(f, i, c):
            pair = fixture(root / f, report, i, c)
            return holder._one(pair, report, digest(report), packet, {"holder_number": 1}, [])
        self.assertEqual(read("yes", intent, log)[1]["reason"], "WRONG_FILE")
        wrong = deepcopy(intent["choice"])
        wrong["selected"]["slot"] = 1
        for name, value in (("before_sha256", "0" * 64), ("setup_reads", 6), ("setup_reads", False),
                            ("choice", wrong), ("writes_authorized", 0), ("candidate", "box-01")):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "HOLDER_INTENT"):
                read("i-" + name + str(type(value) is bool), {**intent, name: value}, log)
        for name, value in (("step", log["step"] + 1), ("reference", "elsewhere"), ("owner", "initiator"),
                            ("issuer_verified", True), ("writes_authorized", True), ("record_before", "a" * 64),
                            ("case_sha256", "d" * 64), ("archive_sha256", "b" * 64), ("schema", ""),
                            ("path", "../not-used")):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "HOLDER_QUESTION"):
                read("c-" + name, intent, {**log, name: value})

    def test_desk_holder_never_votes_or_counts_receipt_copies_as_accesses(self):
        before, report, record, intent, log = documents(self.desk_case())
        rows = [log, dict(log, reason="NO_GRANT", attempts=0, reads=0, metadata_reads=1, selection_sha256=None),
                dict(log, reason="FILE_UNAVAILABLE", reads=0, metadata_reads=2)]
        records = [(digest(row), rules.check_collection(report, record, intent, row)) for row in rows]
        for order in permutations([*records, records[0]]):
            summary = rules.compare(before, report, order)
            self.assertEqual((summary["submitted"], summary["distinct"], summary["slot"]), (4, 3, 4))
            self.assertEqual(summary["candidate_stages"], ["ATTEMPT_ONLY", "COMPLETE_READ", "NO_ATTEMPT"])
            self.assertFalse(summary["physical_access_verified"] or summary["complete_history_verified"]
                             or summary["issuer_verified"] or summary["pickup_authorized"])
            self.assertTrue(summary["reconcile_separately"])
            for row in summary["records"]:
                self.assertEqual(row["inputs"], [i for i, x in enumerate(order, 1) if row["result_sha256"] == x[0]])

    def test_desk_holder_private_command_works_without_archive_and_checks_even_the_last_duplicate(self):
        board = self.waiting_desk()
        target = board.folder.parent / "saved pickup"
        result = run(self, "--example-case", *board.pair, "--sample-archive", "--out", target)
        log = result["holder_this_command"]
        folder = Path(log["folder"])
        other = folder.parent / "three files"
        other.mkdir()
        for name in holder.PARTS:
            copyfile(folder / name, other / name)
        public = hashes(target)
        self.assertNotIn(log["result_sha256"], (target / "index.html").read_text("utf8"))
        self.assertNotIn(log["result_sha256"], result["check"])
        self.assertEqual(cli(log["check"]), [*cli(result["check"]), "--holder-log",
                                              folder.relative_to(host.files.ROOT).as_posix(), log["result_sha256"]])
        read = holder.files.read

        def no_deposit(path, *args):
            self.assertFalse(Path(path).is_relative_to(folder / "sample"))
            return read(path, *args)

        with (patch.object(archive.Archive, "take", side_effect=AssertionError("archive reopened")),
              patch.object(host.native, "session", side_effect=AssertionError("unexpected agent")),
              patch.object(holder.files, "read", side_effect=no_deposit)):
            both = (*cli(log["check"])[1:], "--holder-log", other, log["result_sha256"])
            checked = run(self, *both)
            self.assertEqual(checked["report"], result["report"])
            self.assertIsNone(checked["holder_this_command"] or checked["sdk_this_command"])
            summary = checked["holder_review"]
            self.assertEqual((summary["turn"], summary["step"], summary["owner"]), (5, 2, "operator"))
            self.assertEqual(summary["records"][0]["inputs"], [1, 2])
            self.assertEqual(summary["records"][0]["setup_reads"], 12)
            self.assertFalse(summary["reconcile_separately"])
            self.assertNotIn(b"selection_sha256", canonical(summary))
            (other / "collection.json").write_bytes(b"{}")
            failure = run(self, *both, code=3)
            self.assertEqual((failure["holder_number"], failure["component"]), (2, "collection.json"))
            self.assertNotIn("holder_review", failure)
            self.assertNotIn("report", failure)
            self.assertFalse(failure["pickup_authorized"])
            self.assertEqual(hashes(target), public)

    def test_desk_holder_unanchored_inventory_never_opens_a_receipt_or_mints_a_pin(self):
        folder = self.desk_board().folder
        seen = []
        with patch.object(holder.files, "read", side_effect=AssertionError("read untrusted content")):
            for count in range(4):
                result = run(self, "--holder-files", folder)
                self.assertEqual(result["present"], seen)
                self.assertEqual(result["missing"], list(holder.PARTS[count:]))
                self.assertEqual(result["status"], "HOLDER_UNVERIFIED")
                self.assertNotIn(b"sha256", canonical(result))
                self.assertNotIn("holder_review", result)
                self.assertFalse(result["pickup_authorized"])
                if count < 3:
                    seen.append(holder.PARTS[count])
                    (folder / seen[-1]).write_bytes(b"not parsed")
            message = terminal(self, "desk-shift", "--holder-files", folder, "--en", expected=2)
            self.assertIn("Pickup history unknown", message)
            self.assertNotIn("not parsed", message)
        (folder / "intent.json").unlink()
        (folder / "intent.json").mkdir()
        rejected = run(self, "--holder-files", folder, code=3)
        self.assertEqual(rejected["component"], "intent.json")

    def test_desk_holder_rejects_side_effects_too_many_entries_and_missing_digests_before_any_action(self):
        pair = ("unused", "0" * 64)
        arg = ("--holder-log", *pair)
        with (patch.object(host, "run", side_effect=AssertionError("unexpected pickup")),
              patch.object(holder.files, "directory", side_effect=AssertionError("unexpected directory access"))):
            for flags in (("--new", *arg), ("--next", *pair, *arg), ("--check", *pair, *arg * 13),
                          ("--check", *pair, "--holder-log", "private", "bad"), ("--holder-files", "log", *arg)):
                self.assertFalse(run(self, *flags, code=3)["pickup_authorized"])
            for flags in (("--sample-archive",), ("--sdk-python", "x"), ("--out", "x"), ("--select", 1),
                          ("--archive", *pair), ("--received", *pair)):
                for source in (("--check", *pair, *arg), ("--holder-files", "log")):
                    failure = run(self, *source, *flags, code=3)
                    self.assertEqual(failure["reason"], "HOLDER_READ_ONLY")

    def test_desk_holder_rechecks_after_loading_the_last_receipt_and_distrusts_missing_links(self):
        board = self.desk_board()
        before, report, record, intent, log = documents(board.case)
        folder, pin = fixture(board.folder / "log", report, intent, log)
        packet = {"record": record, "case": {"cells": self.data["cells"]}, "record_sha256": digest(record)}
        source = host.shift.Batch([None] * 5, None, before, {}, None)
        target = folder / "collection.json"
        with patch.object(holder.handoff, "read", return_value=packet):
            with self.assertRaisesRegex(ValueError, "HOLDER_LOG_CHANGED"):
                holder.review([(folder, pin)], source, report, lambda: target.write_bytes(b"{}"), {})
            target.unlink()
            with self.assertRaisesRegex(ValueError, "HOLDER_FILE_MISSING"):
                holder.review([(folder, pin)], source, report, lambda: None, {})
