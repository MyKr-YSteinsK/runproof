"""A smaller ledger cannot close an earlier hold, and a supplement must match its request."""
from copy import deepcopy
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from demo import shift as cli
from integrations.openjiuwen.inquiry import coverage_history, imports, roster, roster_example, session, shift, supplements, ticket, web_verify
from integrations.openjiuwen.inquiry.samples import sample
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def pin(batch):
    return digest(batch["register"])


def coverage(book, *batches):
    pairs = [(b, pin(b)) for b in batches]
    report = roster.reconcile(book, digest(book), pairs)
    return coverage_history.replay(book, digest(book), pairs, canonical(report))


def request(obj):
    return strict(web_verify.handle(canonical(obj)))


class Continuity(unittest.TestCase):
    def setUp(self):
        self.book, self.files = roster_example.exercise()
        self.saved, self.rollback = (self.files[k] for k in ("saved", "rollback"))
        self.batch = shift.review_example()
        q7, q8 = self.batch["packets"][6:8]
        self.receipt = ticket.issue(sample("mixed", 923), previous=q7)
        self.transaction = ticket.issue(sample("rollback", 924), previous=q8)
        self.order = supplements.request(self.batch, pin(self.batch), ["Q8", "Q7"])

    def test_request_contains_only_positions_and_types(self):
        self.assertEqual(self.order["cases"], [
            {"case": "Q7", "tickets": [{"slot": 7, "needs": [{"kind": "receipts", "at": ["7.1.request", "7.1.row1"]}]}]},
            {"case": "Q8", "tickets": [{"slot": 8, "needs": [{"kind": "state", "at": ["8.1.state"]}]}]},
        ])
        self.assertEqual(self.order["batch_sha256"], digest(self.batch))
        self.assertLess(len(canonical(self.order)), 500)
        with self.assertRaisesRegex(ValueError, "REQUEST_CASES"):
            supplements.request(self.batch, pin(self.batch), ["Q7", "Q7"])
        with self.assertRaisesRegex(ValueError, "NO_REQUESTABLE_GAP"):
            supplements.request(self.batch, pin(self.batch), ["Q11"])
        for packet in self.batch["packets"]:
            source = packet["entries"][-1]["source"]
            self.assertNotIn(source["request"]["id"].encode(), canonical(self.order))
            self.assertNotIn(source["request"]["target"].encode(), canonical(self.order))

    def test_partial_revisions_and_both_arrival_orders_preserve_old_bytes(self):
        old = canonical(self.batch)
        for packets, held, resolved in (([self.receipt], 8, 1), ([self.transaction], 8, 1),
                ([self.receipt, self.transaction], 7, 2), ([self.transaction, self.receipt], 7, 2)):
            after, diff, _ = supplements.apply(self.batch, pin(self.batch), self.order, packets)
            self.assertEqual(after["report"]["pending"], held)
            self.assertEqual(sum(row["change"] == "RESOLVED_LOCALLY" for row in diff["cases"]), resolved)
            self.assertEqual(after["packets"][:17], self.batch["packets"])
            if len(packets) == 2:
                self.assertEqual(after["packets"][-2:], [self.receipt, self.transaction])
        self.assertEqual(old, canonical(self.batch))

    def test_rejects_same_amount_other_request_old_version_and_missing_material(self):
        other = next(sample("success", n) for n in range(1220, 1270) if sample("success", n)["request"]["value"] == 3000)
        for packet in [ticket.issue(other), self.batch["packets"][6], ticket.issue(sample("mixed", 923))]:
            with self.assertRaisesRegex(ValueError, "UNREQUESTED_REVISION"):
                supplements.apply(self.batch, pin(self.batch), self.order, [packet])
        source = sample("wrong", 923)
        source["receipts"].append(source["receipts"][0] | {"ref": "F-ANOTHER"})
        stalled = ticket.issue(source, previous=self.batch["packets"][6])
        with self.assertRaisesRegex(ValueError, "REQUESTED_EVIDENCE_MISSING"):
            supplements.apply(self.batch, pin(self.batch), self.order, [stalled])
        edited = deepcopy(self.order)
        edited["cases"][0]["tickets"][0]["needs"][0]["at"] = ["1.1.row1"]
        with self.assertRaisesRegex(ValueError, "REQUEST_CHANGED"):
            supplements.apply(self.batch, pin(self.batch), edited, [self.receipt])

    def test_corrected_receipt_can_open_another_hold_without_changing_count(self):
        source = sample("mixed", 923)
        for row in source["receipts"]:
            if row["id"] == source["request"]["id"]:
                row["ref"] = self.batch["packets"][10]["entries"][0]["source"]["receipts"][0]["ref"]
        changed = ticket.issue(source, previous=self.batch["packets"][6])
        after, diff, _ = supplements.apply(self.batch, pin(self.batch), self.order, [changed, self.transaction])
        self.assertEqual(after["report"]["pending"], 9)
        changes = {row["key"]: row["change"] for row in diff["cases"]}
        self.assertEqual([changes["refund:" + self.batch["packets"][i]["entries"][0]["source"]["request"]["id"]]
                          for i in (6, 7, 10)], ["STILL_HELD", "RESOLVED_LOCALLY", "NEW_HOLD"])

    def test_smaller_roster_and_unregistered_package_keep_old_conflict_visible(self):
        before = coverage(self.book, self.saved, self.rollback)
        smaller = self.book | {"items": self.book["items"][:1]}
        for book in (self.book, smaller):
            after = coverage(book, self.saved)
            delta = coverage_history.compare(before, after)
            self.assertEqual((delta["prior_pending"], delta["current_pending"], delta["pending"]), (1, 0, 1))
            self.assertEqual(delta["holds"][0]["change"], "CARRIED_FORWARD")
            self.assertEqual(delta["sources"][1]["change"], "SCOPE_REMOVED" if book is smaller else "NOT_TRANSFERRED")
            self.assertEqual(delta["status"], "INCOMPLETE")
        after = coverage(self.book, shift.send(self.rollback["packets"] + self.saved["packets"])[0])
        delta = coverage_history.compare(before, after)
        self.assertEqual(delta["scope"]["register_removed"], [])
        self.assertEqual([d["change"] for d in delta["sources"]], ["RETAINED", "RETAINED"])
        self.assertEqual(delta["holds"][0]["change"], "STILL_HELD")

    def test_registered_gap_becomes_present_and_new_hold_is_reported(self):
        before = coverage(self.book, self.saved, self.files["missing"])
        after = coverage(self.book, self.saved, self.rollback)
        delta = coverage_history.compare(before, after)
        self.assertEqual(delta["sources"][1]["change"], "NOW_PRESENT")
        self.assertEqual(delta["holds"][0]["change"], "NEW_HOLD")
        self.assertEqual(delta["scope"]["register_removed"], [])
        with self.assertRaisesRegex(ValueError, "COVERAGE_RECORD_CHANGED"):
            coverage_history.replay(self.book, digest(self.book), after[1], canonical(before[2]))

    def test_only_preserved_prior_material_can_support_a_resolution(self):
        intent, saved, _ = roster_example.originals()
        prior_origin = imports._config_source(intent, digest(intent), None, None)
        later_origin = imports._config_source(intent, digest(intent), saved, digest(saved))
        old_book, (batch,) = roster.assemble([prior_origin])
        new_book, _ = roster.assemble([prior_origin, later_origin])
        revised = ticket.issue(later_origin[0], origin=later_origin[1], previous=batch["packets"][0])
        extended, _ = shift.supply(batch, pin(batch), [revised], extend=True)
        before = coverage(old_book, batch)
        after = coverage(new_book, extended)
        self.assertEqual((before[2]["pending"], after[2]["pending"], after[2]["covered"]), (1, 0, True))
        closed = coverage_history.compare(before, after)
        self.assertEqual((closed["holds"][0]["change"], closed["pending"], closed["status"]),
                         ("RESOLVED_LOCALLY", 0, "CHECKED"))
        # The historical revision can substantiate the older source. Its omission from the transfer
        # manifest must still be reported to the next operator.
        isolated, _ = shift.send([revised])
        narrowed = coverage_history.compare(before, coverage(new_book, isolated))
        self.assertEqual(narrowed["holds"][0]["change"], "CARRIED_FORWARD")

    def test_browser_requests_bind_report_revisions_and_batch_pins(self):
        batch = self.batch
        base = {"raw": canonical(batch).decode(), "pin": digest(batch), "register_pin": pin(batch)}
        order = request({"op": "shift_request_evidence", **base, "selections": ["Q7", "Q8"]})
        self.assertEqual(order["order"].encode(), canonical(self.order))
        incoming = {"op": "shift_accept_evidence", **base, "order": order["order"], "order_pin": order["order_pin"],
                    "files": [canonical(self.receipt).decode()], "pins": [digest(self.receipt)]}
        self.assertEqual(strict(request(incoming)["batch"].encode())["report"]["pending"], 8)
        self.assertEqual(request(incoming | {"pins": ["0"*64]})["status"], "REJECTED")
        for patch_body in [{"pin": None}, {"order_pin": None}, {"pins": [None]}]:
            self.assertEqual(request(incoming | patch_body)["reason"], "WRONG_FILE")
        def source(batch, also):
            return {"op": "shift_roster", "raw": canonical(batch).decode(), "pin": digest(batch),
                    "register_pin": pin(batch), "roster": canonical(self.book).decode(), "roster_pin": digest(self.book),
                    "files": [canonical(also).decode()], "pins": [digest(also)], "registers": [pin(also)]}
        before, after = source(self.saved, self.files["missing"]), source(self.saved, self.rollback)
        doc = {"op": "shift_coverage_history", "prior": canonical(before).decode(), "prior_pin": digest(before),
               "current": canonical(after).decode(), "current_pin": digest(after),
               "reports": [request(a)["coverage"] for a in (before, after)]}
        seen = request(doc)
        want = coverage_history.compare(coverage(self.book, self.saved, self.files["missing"]),
                                        coverage(self.book, self.saved, self.rollback))
        self.assertEqual(seen["record"].encode(), canonical(want))
        self.assertEqual(request(doc | {"reports": doc["reports"][::-1]})["reason"], "COVERAGE_RECORD_CHANGED")

    def test_cli_rebuilds_both_saved_reports_and_checks_downloaded_bytes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            def write(name, data):
                f = root / name
                return [str(f), session.write_new(f, data)]
            before = coverage(self.book, self.saved, self.rollback)
            smaller = self.book | {"items": self.book["items"][:1]}
            after = coverage(smaller, self.saved)
            old = write("old", before[2])
            new = write("new", after[2])
            save, roll = write("saved", self.saved), write("rollback", self.rollback)
            args = ["compare-coverage", "--before-roster", *write("full", self.book), "--before-report", *old,
                    "--before-batch", *save, pin(self.saved), "--before-batch", *roll, pin(self.rollback),
                    "--after-roster", *write("small", smaller), "--after-report", *new,
                    "--after-batch", *save, pin(self.saved)]
            with redirect_stdout(StringIO()) as stdout:
                self.assertEqual(cli.main(args), 2)
                result = strict(stdout.getvalue().encode())
                self.assertEqual(result["pending"], 1)
            record = write("history", coverage_history.compare(before, after))
            with redirect_stdout(StringIO()) as stdout:
                self.assertEqual(cli.main([*args, "--verify", *record]), 2)
                self.assertTrue(strict(stdout.getvalue().encode())["record_matches"])
            with redirect_stderr(StringIO()) as stderr:
                self.assertEqual(cli.main([*args, "--verify", *new]), 3)
                self.assertIn("RECORD_DIGEST_MISMATCH", stderr.getvalue())
