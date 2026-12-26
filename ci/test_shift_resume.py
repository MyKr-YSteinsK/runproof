"""Resume the exact earlier supplement, including attempts to replay obsolete versions."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ci.test_shift_split import complete_example, pin
from demo import shift as cli
from integrations.openjiuwen.inquiry import split_supplement as split, supplements, ticket, web_verify
from integrations.openjiuwen.inquiry.samples import sample
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


class ResumeSupplements(unittest.TestCase):
    def setUp(self):
        self.base, self.receipt, self.state = complete_example()
        self.order = supplements.request(self.base, pin(self.base), ["Q7", "Q8"])
        self.old, self.saved = split.prepare(self.base, pin(self.base), self.order, [self.state])

    def resume(self, packets, old=None, saved=None):
        return split.resume(self.base, pin(self.base), self.order, old or self.old, saved or self.saved, packets)

    def test_reopen_and_repeated_delivery_preserve_exact_saved_files(self):
        for packets, copies in (([], 0), ([self.state], 1), ([self.state, self.state], 2)):
            batch, record, progress = self.resume(packets)
            self.assertEqual(canonical(batch), canonical(self.old))
            self.assertEqual(canonical(record), canonical(self.saved))
            self.assertEqual((record["pending"], record["waiting"]), (8, ["1.7"]))
            self.assertEqual(progress, {"retained": ["1.8"], "added": [], "advanced": [],
                                        "previous_record_sha256": digest(self.saved), "previous_pending": 8,
                                        "copies_ignored": copies})

    def test_resumed_and_one_step_receipt_have_identical_bytes(self):
        expected, report = split.prepare(self.base, pin(self.base), self.order, [self.receipt, self.state])
        old_bytes = canonical(self.old)
        for incoming in ([self.receipt], [self.state, self.receipt], [self.receipt, self.receipt, self.state]):
            batch, result, progress = self.resume(incoming)
            self.assertEqual(canonical(batch), canonical(expected))
            self.assertEqual(canonical(result), canonical(report))
            self.assertEqual((result["pending"], result["waiting"]), (7, []))
            self.assertEqual((progress["retained"], progress["added"], progress["copies_ignored"]),
                             (["1.8"], ["1.7"], len(incoming) - 1))
        self.assertEqual(canonical(self.old), old_bytes)

    def test_prior_report_has_to_recompute_even_when_the_new_hash_is_supplied(self):
        for saved in (self.saved | {"pending": 0}, self.saved | {"waiting": []},
                      self.saved | {"request_sha256": "1" * 64}, self.saved | {"batches": []}):
            with self.assertRaisesRegex(ValueError, "SAVED_SPLIT_CHANGED"):
                self.resume([self.receipt], saved=saved)
        unrelated, _ = split.prepare(self.base, pin(self.base), self.order, [self.receipt])
        with self.assertRaisesRegex(ValueError, "SAVED_SPLIT_CHANGED"):
            self.resume([], old=unrelated)

    def test_older_version_and_branch_report_original_position(self):
        alternate = sample("success", 924)
        fork = ticket.issue(alternate, previous=self.base["packets"][7])
        for packet, reason in ((self.base["packets"][7], "SPLIT_STALE_REVISION"), (fork, "SPLIT_REVISION_BRANCH")):
            with self.assertRaisesRegex(split.RevisionConflict, reason) as raised:
                self.resume([self.receipt, packet])
            self.assertEqual(raised.exception.rejection(), {
                "reason": reason, "position": "1.8", "accepted_ticket_sha256": digest(self.state),
                "candidate_ticket_sha256s": [digest(packet)], "writes_authorized": False})
        latest = self.advance()
        newer, record, _ = self.resume([latest])
        with self.assertRaisesRegex(split.RevisionConflict, "SPLIT_STALE_REVISION") as raised:
            self.resume([self.state], old=newer, saved=record)
        self.assertEqual(raised.exception.position, "1.8")
        self.assertEqual(raised.exception.accepted_ticket_sha256, digest(latest))
        alternative = deepcopy(self.receipt["entries"][-1]["source"])
        for row in alternative["receipts"]:
            if row["id"] == alternative["request"]["id"]:
                row["ref"] = "T-OTHER-923"
        another = ticket.issue(alternative, previous=self.base["packets"][6])
        for candidates in ([self.receipt, another], [another, self.receipt]):
            with self.assertRaisesRegex(split.RevisionConflict, "SPLIT_REVISION_BRANCH") as raised:
                self.resume(candidates)
            self.assertEqual(raised.exception.position, "1.7")
            self.assertIsNone(raised.exception.accepted_ticket_sha256)
            self.assertEqual(raised.exception.candidate_ticket_sha256s, sorted([digest(self.receipt), digest(another)]))
        earlier, report, _ = self.resume([self.receipt])
        with self.assertRaises(split.RevisionConflict) as raised:
            self.resume([another, self.receipt], old=earlier, saved=report)
        self.assertEqual(raised.exception.accepted_ticket_sha256, digest(self.receipt))

    def advance(self):
        later = deepcopy(self.state["entries"][-1]["source"])
        request = later["request"]
        later["receipts"].append({k: request[k] for k in ("id", "target", "value")} | {"ref": "T-ADDED-924"})
        return ticket.issue(later, previous=self.state)

    def test_later_revision_keeps_prior_chain_and_can_reopen_a_hold(self):
        latest = self.advance()
        follow, report, progress = self.resume([latest])
        self.assertEqual(progress["advanced"], ["1.8"])
        self.assertEqual(progress["retained"], [])
        self.assertEqual(follow["packets"][0]["entries"][:-1], self.state["entries"])
        self.assertEqual((self.saved["pending"], report["pending"]), (8, 9))
        latest_row = next(c for c in report["cases"] if c["files"] == ["1.8", "2.1"])
        self.assertTrue(any(f["code"] == "ROLLBACK_CONFLICT" for f in latest_row["findings"]))

    def test_browser_rejects_wrong_pins_and_preserves_the_predecessor(self):
        wire = {"op": "shift_resume_split", "raw": canonical(self.base).decode(), "pin": digest(self.base),
                "register_pin": pin(self.base), "order": canonical(self.order).decode(), "order_pin": digest(self.order),
                "prior": canonical(self.old).decode(), "prior_record": canonical(self.saved).decode(),
                "prior_record_pin": digest(self.saved), "files": [], "pins": []}
        def server(update=None):
            return strict(web_verify.handle(canonical(wire | (update or {}))))
        self.assertEqual(server()["record"], canonical(self.saved).decode())
        new = server({"files": [canonical(self.receipt).decode()], "pins": [digest(self.receipt)]})
        _, rebuilt, _ = self.resume([self.receipt])
        self.assertEqual(new["record"], canonical(rebuilt).decode())
        self.assertEqual(new["resumed"]["retained"], ["1.8"])
        self.assertEqual(server({"prior_record_pin": "a" * 64})["reason"], "WRONG_FILE")
        forged = self.saved | {"pending": 1}
        self.assertEqual(server({"prior_record": canonical(forged).decode(), "prior_record_pin": digest(forged)})["reason"],
                         "SAVED_SPLIT_CHANGED")
        stale = self.base["packets"][7]
        update = {"files": [canonical(stale).decode()], "pins": [digest(stale)]}
        self.assertEqual(server(update), {
            "status": "REJECTED", "request_sha256": digest(wire | update),
            "reason": "SPLIT_STALE_REVISION", "position": "1.8",
            "accepted_ticket_sha256": digest(self.state), "candidate_ticket_sha256s": [digest(stale)],
            "writes_authorized": False})

    def test_cli_inspect_resume_write_and_independent_replay(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            def store(name, data):
                f = folder / name
                f.write_bytes(canonical(data))
                return [str(f), digest(data)]
            old = store("old.json", self.old)
            previous = store("progress.json", self.saved)
            base = ["split-evidence", "--batch", *store("base.json", self.base), "--register-pin", pin(self.base),
                    "--request", *store("request.json", self.order)]
            opts = [*base, "--resume", old[0], *previous]
            with redirect_stdout(StringIO()) as stdout:
                self.assertEqual(cli.main([*opts, "--inspect-resume"]), 2)
                self.assertEqual(strict(stdout.getvalue().encode())["record_sha256"], previous[1])
            recovered = folder / "result"
            recovered.mkdir()
            with patch.object(cli, "make_dir", return_value=recovered), redirect_stdout(StringIO()) as stdout:
                self.assertEqual(cli.main([*opts, "--ticket", *store("received.json", self.receipt),
                                           "--out", str(recovered)]), 2)
                out = strict(stdout.getvalue().encode())
            follow, report, _ = self.resume([self.receipt])
            self.assertEqual((recovered/"supplement.json").read_bytes(), canonical(follow))
            self.assertEqual((recovered/"split.json").read_bytes(), canonical(report))
            self.assertEqual(Path(old[0]).read_bytes(), canonical(self.old))
            self.assertEqual(Path(previous[0]).read_bytes(), canonical(self.saved))
            with redirect_stdout(StringIO()) as stdout:
                self.assertEqual(cli.main([*base, "--supplement", str(recovered/"supplement.json"),
                    digest(follow), pin(follow), "--verify", str(recovered/"split.json"), out["record_sha256"]]), 2)
                self.assertTrue(strict(stdout.getvalue().encode())["record_matches"])
            with redirect_stderr(StringIO()) as stderr:
                result = cli.main([*opts, "--ticket", *store("stale.json", self.base["packets"][7]),
                                   "--out", str(folder/"rejected")])
                self.assertEqual(result, 3)
                self.assertEqual(strict(stderr.getvalue().encode()), {
                    "integrity": "REJECTED", "reason": "SPLIT_STALE_REVISION", "position": "1.8",
                    "accepted_ticket_sha256": digest(self.state),
                    "candidate_ticket_sha256s": [digest(self.base["packets"][7])], "writes_authorized": False})
                self.assertFalse((folder/"rejected").exists())

    def test_cli_names_the_missing_or_wrong_saved_input_and_its_pin(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            old = folder / "earlier"
            new = folder / "later"
            old.mkdir()
            new.mkdir()
            def save(path, value):
                path.write_bytes(canonical(value))
                return str(path), digest(value)
            old_pack, old_pack_pin = save(old / "supplement.json", self.old)
            old_record, old_pin = save(old / "split.json", self.saved)
            later, rebuilt, _ = self.resume([self.receipt])
            new_pack, _ = save(new / "supplement.json", later)
            new_record, _ = save(new / "split.json", rebuilt)
            changed, changed_pin = save(folder / "other-request.json", self.saved | {"request_sha256": "0" * 64})
            batch = save(folder / "base.json", self.base)
            order = save(folder / "request.json", self.order)
            base = ["split-evidence", "--batch", *batch, "--register-pin", pin(self.base), "--request", *order]
            missing = str(folder / "missing.json")
            for pack, record, pin_to_check, role, reason, expected in (
                (old_pack, missing, old_pin, "prior_record", "MISSING_FILE", old_pin),
                (old_pack, new_record, old_pin, "prior_record", "WRONG_FILE", old_pin),
                (missing, old_record, old_pin, "prior_supplement", "MISSING_FILE", old_pack_pin),
                (new_pack, old_record, old_pin, "prior_supplement", "WRONG_FILE", old_pack_pin),
                (missing, changed, changed_pin, "prior_record", "SAVED_SPLIT_CHANGED", changed_pin),
                (old_pack, old_record, "untrusted", "prior_record", "INVALID_PIN", None),
            ):
                with self.subTest(role=role, reason=reason), redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()) as stderr:
                    self.assertEqual(cli.main([*base, "--resume", pack, record, pin_to_check, "--inspect-resume"]), 3)
                    self.assertEqual(stdout.getvalue(), "")
                    self.assertEqual(strict(stderr.getvalue().encode()), {
                        "integrity": "REJECTED", "reason": reason, "input": role,
                        "expected_sha256": expected, "writes_authorized": False})
