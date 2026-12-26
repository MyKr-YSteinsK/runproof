"""Keep the complete earlier batch and independently recheck its exact requested revisions."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from demo import shift as cli
from integrations.openjiuwen.inquiry import (
    coverage_history, imports, roster, roster_example, shift, split_supplement, supplements, ticket, web_verify,
)
from integrations.openjiuwen.inquiry.samples import sample
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def pin(batch):
    return digest(batch["register"])


def complete_example():
    ordinary = shift.review_example()["packets"]
    fillers = [ticket.issue(sample("success", i)) for i in range(1600, 1607)]
    batch, _ = shift.send(ordinary + fillers)
    return batch, ticket.issue(sample("mixed", 923), previous=batch["packets"][6]), ticket.issue(
        sample("rollback", 924), previous=batch["packets"][7])


def colliding_revision(batch):
    source = sample("mixed", 923)
    shared = batch["packets"][10]["entries"][0]["source"]["receipts"][0]["ref"]
    source["receipts"] = [r if r["id"] != source["request"]["id"] else r | {"ref": shared} for r in source["receipts"]]
    return ticket.issue(source, previous=batch["packets"][6])


class SplitSupplements(unittest.TestCase):
    def setUp(self):
        self.base, self.receipt, self.state = complete_example()
        self.request = supplements.request(self.base, pin(self.base), ["Q7", "Q8"])

    def prepare(self, packets):
        return split_supplement.prepare(self.base, pin(self.base), self.request, packets)

    def test_full_register_preserves_every_original_and_recomputes_two_revisions(self):
        expected = canonical(self.base)
        with self.assertRaisesRegex(ValueError, "TOO_MANY_FILES"):
            supplements.apply(self.base, pin(self.base), self.request, [self.receipt, self.state])
        new, report = self.prepare([self.state, self.receipt, self.receipt])
        self.assertEqual(canonical(self.base), expected)
        self.assertEqual((len(self.base["packets"]), self.base["report"]["pending"], report["pending"]), (24, 9, 7))
        self.assertEqual(report["positions"], [{"before": "1.7", "after": "2.1"}, {"before": "1.8", "after": "2.2"}])
        self.assertEqual(new["packets"], [self.receipt, self.state])
        self.assertEqual(report, split_supplement.verify(self.base, pin(self.base), self.request, new, pin(new)))
        self.assertEqual(report, self.prepare([self.receipt, self.state])[1])
        self.assertFalse(report["writes_authorized"] or report["issuer_verified"])

    def test_partial_reply_names_unfilled_position_and_respects_a_standalone_register(self):
        new, report = self.prepare([self.state])
        self.assertEqual((report["status"], report["pending"], report["waiting"]), ("INCOMPLETE", 8, ["1.7"]))
        self.assertEqual(report["positions"][1]["after"], "2.1")
        with self.assertRaisesRegex(ValueError, "WRONG_REGISTER"):
            split_supplement.verify(self.base, pin(self.base), self.request, new, pin(self.base))
        incomplete, _ = shift.receive(new["register"], pin(new), [])
        with self.assertRaisesRegex(ValueError, "SPLIT_INCOMPLETE_BATCH"):
            split_supplement.verify(self.base, pin(self.base), self.request, incomplete, pin(new))
        empty, _ = shift.receive(self.base["register"], pin(self.base), [])
        with self.assertRaisesRegex(ValueError, "SPLIT_INCOMPLETE_BATCH"):
            split_supplement.prepare(empty, pin(empty), self.request, [self.state])

    def test_same_amount_old_revision_and_two_branches_cannot_fill_the_request(self):
        other = next(sample("success", i) for i in range(1220, 1270) if sample("success", i)["request"]["value"] == 3000)
        alternate = sample("mixed", 923)
        alternate["receipts"] = [r if r["id"] != alternate["request"]["id"] else r | {"ref": "T-ALTERNATE"}
                                  for r in alternate["receipts"]]
        fork = ticket.issue(alternate, previous=self.base["packets"][6])
        for packets in ([ticket.issue(other)], [self.base["packets"][6]], [self.receipt, fork]):
            with self.assertRaisesRegex(ValueError, "UNREQUESTED_REVISION"):
                self.prepare(packets)
        order = deepcopy(self.request)
        order["cases"][0]["tickets"][0]["needs"][0]["at"] = ["1.1.state"]
        with self.assertRaisesRegex(ValueError, "REQUEST_CHANGED"):
            split_supplement.prepare(self.base, pin(self.base), order, [self.receipt])
        new, _ = self.prepare([self.receipt])
        unrequested = supplements.request(self.base, pin(self.base), ["Q8"])
        with self.assertRaisesRegex(ValueError, "UNREQUESTED_REVISION"):
            split_supplement.verify(self.base, pin(self.base), unrequested, new, pin(new))

    def test_collision_across_batches_retains_both_receipts_and_changes_the_held_list(self):
        _, report = self.prepare([colliding_revision(self.base), self.state])
        self.assertEqual(report["pending"], report["prior_pending"])
        row = next(row for row in report["cases"] if row["files"] == ["1.11"])
        self.assertTrue(row["new_hold"])
        finding, = row["findings"]
        self.assertEqual(finding["code"], "REUSED_RECEIPT")
        self.assertIn("1.11.1.row1", finding["at"])
        self.assertTrue(any(at.startswith("2.1.2.row") for at in finding["at"]))
        self.assertTrue(any(c["after"] == "no_effect" for c in report["changes"]))

    def test_independent_roster_retains_old_intent_and_needs_new_snapshot(self):
        intent, saved, _ = roster_example.originals()
        old_src = imports._config_source(intent, digest(intent), None, None)
        new_src = imports._config_source(intent, digest(intent), saved, digest(saved))
        before, (base,) = roster.assemble([old_src])
        order = supplements.request(base, pin(base), ["Q1"])
        revision = ticket.issue(new_src[0], origin=new_src[1], previous=base["packets"][0])
        follow, report = split_supplement.prepare(base, pin(base), order, [revision])
        self.assertEqual(report["pending"], 0)
        pairs = [(base, pin(base)), (follow, pin(follow))]
        old_check = roster.reconcile(before, digest(before), pairs)
        self.assertEqual((old_check["covered"], old_check["other"][0]["reason"]), (False, "DIFFERENT_SOURCE"))
        expanded, _ = roster.assemble([old_src, new_src])
        after = roster.reconcile(expanded, digest(expanded), pairs)
        self.assertTrue(after["covered"])
        self.assertEqual([(r["match"], r["at"]) for r in after["items"]],
                         [("IN_HISTORY", ["1.1.1", "2.1.1"]), ("PRESENT", ["2.1.2"])])
        left = roster.reconcile(before, digest(before), pairs[:1])
        compared = coverage_history.compare((before, pairs[:1], left), (expanded, pairs, after))
        self.assertEqual(compared["holds"][0]["change"], "RESOLVED_LOCALLY")

    def test_browser_bytes_and_cli_replay_agree_with_recomputed_record(self):
        doc = {"op": "shift_split_evidence", "raw": canonical(self.base).decode(), "pin": digest(self.base),
               "register_pin": pin(self.base), "order": canonical(self.request).decode(), "order_pin": digest(self.request),
               "files": [canonical(self.receipt).decode()], "pins": [digest(self.receipt)]}
        response = strict(web_verify.handle(canonical(doc)))
        follow, report = self.prepare([self.receipt])
        self.assertEqual(response["record"], canonical(report).decode())
        self.assertEqual(response["supplement"], canonical(follow).decode())
        bad = strict(web_verify.handle(canonical(doc | {"pins": [None]})))
        self.assertEqual(bad["reason"], "WRONG_FILE")
        with TemporaryDirectory() as tmp:
            def store(name, product):
                f = Path(tmp) / name
                f.write_bytes(canonical(product))
                return [str(f), digest(product)]
            args = ["split-evidence", "--batch", *store("old", self.base), "--register-pin", pin(self.base),
                    "--request", *store("order", self.request), "--supplement", *store("new", follow),
                    pin(follow), "--verify", *store("record", report)]
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(cli.main(args), 2)
                rebuilt = strict(output.getvalue().encode())
                self.assertEqual((rebuilt["record_matches"], rebuilt["waiting"]), (True, ["1.8"]))

    def test_verified_split_lists_unchanged_holds_and_new_cross_batch_hold(self):
        with TemporaryDirectory() as tmp:
            def store(name, value):
                file = Path(tmp) / name
                file.write_bytes(canonical(value))
                return [str(file), digest(value)]
            common = ["split-evidence", "--batch", *store("batch.json", self.base), "--register-pin", pin(self.base),
                      "--request", *store("request.json", self.request)]
            for key, revision, count in (("complete", self.receipt, 7), ("collision", colliding_revision(self.base), 9)):
                follow, report = self.prepare([revision, self.state])
                args = [*common, "--supplement", *store(key + "-batch.json", follow), pin(follow)]
                with redirect_stdout(StringIO()) as output:
                    self.assertEqual(cli.main([*args, "--verify", *store(key + "-record.json", report)]), 2)
                replay = strict(output.getvalue().encode())
                self.assertEqual(replay["pending"], count)
                self.assertEqual(replay["holds"], [r for r in report["cases"] if r["status"] == "manual_review"])
                ordinary = next(r for r in replay["holds"] if r["key"] == "refund:R-84BFFCC4")
                self.assertIn("reconcile_transaction", ordinary["next"])
                self.assertIn({"code": "ROLLBACK_CONFLICT", "at": ["1.1.1.state", "1.2.1.row1"]}, ordinary["findings"])
                self.assertFalse(replay["writes_authorized"])
                if key == "collision":
                    new, = [r for r in replay["holds"] if r["new_hold"]]
                    self.assertEqual(new["findings"], [{"code": "REUSED_RECEIPT", "at": ["1.11.1.row1", "2.1.2.row1"]}])
                with redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()):
                    self.assertEqual(cli.main([*args, "--verify", *store(key + "-wrong.json", report | {"pending": 0})]), 3)
                    self.assertEqual(output.getvalue(), "")
