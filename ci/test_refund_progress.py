"""Transfer previously requested originals without resetting scope or erasing a prior finding."""
from argparse import Namespace
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from community.openjiuwen import refund_progress as flow, review_cutoff as cli
from community.openjiuwen import refund_ledger as ledger, review_refunds as finance
from integrations.openjiuwen import refund_ledger as agent


def practice(root, limit):
    result = flow.practice(root, limit)
    state = flow.read_snapshot(root / "audit", result["start_sha256"])
    paths = {role: root / "originals" / (role + ".json") for role in flow.SLOTS}
    return state, paths


def deliver(start, paths, sequence):
    progress = flow.begin(start)
    states = [start]
    for roles in sequence:
        before = states[-1]
        incoming = flow.receive(before, [paths[name] for name in roles])
        after, receipt = flow.advance(before, incoming)
        progress = flow.append(progress, before, after, receipt)
        states.append(after)
    return states, progress


class ProgressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory(prefix="Refund intake ")
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.start, cls.files = practice(cls.folder / "practice", 4999)
        cls.states, cls.progress = deliver(cls.start, cls.files, [("previous",), ("current",), ("journal",)])
        cls.series = cls.folder / "received"
        cls.series.mkdir()
        for n, state in enumerate(cls.states):
            state.save(flow.stage(cls.series, n))
        (cls.series / "progress.json").write_bytes(ledger.encode(cls.progress))
        (cls.series / "index.html").write_bytes(flow.render(cls.progress))

    def setUp(self):
        tmp = TemporaryDirectory(prefix="Next shift ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_progress_separates_fully_received_from_one_cent_over_approval(self):
        first, second, third = self.progress["steps"]
        self.assertEqual(list(first["after"]["missing"]), ["current", "journal"])
        self.assertEqual(list(second["after"]["missing"]), ["journal"])
        self.assertFalse(self.states[2].report["assessment"]["review"])
        self.assertTrue(second["after"]["review"])
        self.assertEqual(third["after"]["missing"], {})
        self.assertTrue(third["after"]["review"])
        self.assertEqual(third["after"]["issues"], ["APPROVAL_DIFFERS", "JOURNAL_REVIEW"])
        self.assertEqual(third["after"]["over_cap"][0]["excess_minor"], 1)
        self.assertEqual(second["after"]["report_sha256"], third["after"]["report_sha256"])
        self.assertEqual(third["previous_sha256"], flow.fingerprint(self.progress | {"steps": [first, second]}))
        self.assertIn("超出", flow.render(self.progress).decode())

    def test_receipt_plugin_then_changed_inputs_only(self):
        first, second, third = self.progress["steps"]
        for step in (first, second, third):
            self.assertEqual(step["checks"]["delivery"], ["rp_evi_request", "rp_evi_reconcile"])
            requested, check = [row["result"] for row in step["receipt_checks"]]
            self.assertEqual(len(requested["requests"]), 1 + len(step["after"]["missing"]))
            self.assertEqual(check["filled"], [self.start.expected()[step["filled"][0]]])
            self.assertEqual(check["unrequested_count"], 0)
            self.assertFalse(check["writes_authorized"])
        self.assertEqual(first["checks"]["exports"], ["rp_evi_request"])
        self.assertNotIn("journal", second["checks"])
        self.assertNotIn("exports", third["checks"])
        self.assertEqual(len(third["checks"]["journal"]), 4)

    def test_same_final_evidence_different_deliveries_and_persistent_previous_issue(self):
        journal, series = deliver(self.start, self.files, [("journal",), ("current", "previous")])
        together, both = deliver(self.start, self.files, [("previous", "journal", "current")])
        self.assertEqual(series["steps"][0]["after"]["issues"], series["steps"][1]["after"]["issues"])
        self.assertIn("保留待查", flow.render(series).decode())
        self.assertEqual(journal[-1], together[-1])
        self.assertEqual(journal[-1], self.states[-1])
        self.assertEqual(len(set(map(flow.fingerprint, [series, both, self.progress]))), 3)
        result = flow.receipt(self.root, both, finance.PORTABLE)
        self.assertEqual(len(result["last_calls"]), 10)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["over_cap"][0]["limit_minor"], 4999)

    def test_no_discrepancy_only_after_delivery_and_complete_accounting(self):
        start, files = practice(self.root / "clean", 5000)
        states, timeline = deliver(start, files, [("journal", "current", "previous")])
        result = flow.receipt(self.root, timeline, finance.PORTABLE)
        self.assertEqual(result["status"], "CHECKED")
        self.assertEqual(result["remaining"], {})
        self.assertFalse(result["writes_authorized"])
        self.assertEqual(result["over_cap"], [])
        self.assertNotEqual(states[-1].pin, self.states[-1].pin)
        with self.assertRaisesRegex(ValueError, "NOTHING_REQUESTED"):
            flow.receive(states[-1], [files["journal"]])
        with self.assertRaisesRegex(ValueError, "CHANGED_REQUEST"):
            flow.append(flow.begin(self.start), self.start, states[-1])

    def test_supplied_history_can_reveal_an_earlier_amount_change(self):
        full = ledger.example(5000, "changed")
        old = self.root / "renamed"
        old.write_bytes(full.pop("previous"))
        report = finance.evaluate(full, ledger.load_case(full, ledger.digest(full["register"])))
        _, journal = cli.sample(2, 5000)
        audit, page = cli.investigate(full, report, journal, ledger.digest(journal))
        before = flow.Snapshot(full, report, journal, audit, page)
        self.assertEqual(flow.issues(before), [])
        states, _ = deliver(before, {"previous": old}, [("previous",)])
        self.assertEqual(flow.issues(states[-1]), ["revisions", "PREVIOUS_EXPORT"])
        self.assertTrue(states[-1].audit["review"])

    def test_mixed_delivery_and_duplicate_rejected_before_dispatch_or_new_folder(self):
        path = self.root / "wrong.json"
        path.write_bytes(cli.sample(2, 5000)[1])
        previous = self.files["previous"]
        for wrong, why in ((path, "UNREQUESTED_ORIGINAL"), (previous, "REPEATED_ORIGINAL"),
                           (self.root / "absent", "UNREADABLE_ORIGINAL")):
            args = Namespace(mode="resume", folder=self.folder / "practice/audit", out=self.root / "out",
                             expect_start_sha256=self.start.pin, expect_progress_sha256=None, original=[previous, wrong])
            native = Mock()
            with self.subTest(reason=why), self.assertRaisesRegex(flow.BadOriginal, why) as caught:
                cli.execute(args, native)
            self.assertEqual(caught.exception.input_number, 2)
            self.assertFalse(args.out.exists())
            native.session.assert_not_called()
        with self.assertRaisesRegex(flow.BadOriginal, "ALREADY_RECEIVED"):
            flow.receive(self.states[1], [previous])
        for batch in ([], [previous] * 4):
            with self.assertRaisesRegex(ValueError, "SUPPLY_COUNT"):
                flow.receive(self.start, batch)

    def test_receipt_identity_cannot_be_chosen_by_filename_or_untrusted_outer_hash(self):
        copy = self.root / "current.json"
        copy.write_bytes(self.files["previous"].read_bytes())
        raw, _, _ = flow.receive(self.start, [copy])
        self.assertIn("previous", raw)
        self.assertNotIn("current", raw)
        copy.write_bytes(copy.read_bytes() + b"\n")
        with self.assertRaisesRegex(flow.BadOriginal, "UNREQUESTED_ORIGINAL"):
            flow.receive(self.start, [copy])
        changed = deepcopy(self.start)
        changed.audit["journal_sha256"] = self.start.expected()["current"]
        with self.assertRaisesRegex(ValueError, "AMBIGUOUS_REQUEST"):
            changed.expected()
        with self.assertRaisesRegex(ValueError, "WRONG_AUDIT"):
            flow.read_snapshot(self.folder / "practice/audit", self.states[1].pin)

    def test_clashing_receipt_result_stops_before_financial_checks(self):
        incoming = flow.receive(self.start, [self.files["current"]])
        forged = Mock(return_value=[])
        with self.assertRaisesRegex(ValueError, "NATIVE_REPLAY_MISMATCH"):
            flow.advance(self.start, incoming, forged)
        self.assertEqual(forged.call_count, 1)
        case = forged.call_args.args[0]
        self.assertEqual(set(case), {"references", "available", "received"})
        self.assertNotIn("ORDER7", ledger.encode(case).decode())
        with self.assertRaisesRegex(ValueError, "SUPPLY_NOT_REQUESTED"):
            flow.next_query(case, {"request": {"requests": []}})

    def test_sdk_receipt_response_cannot_be_a_regular_refund_response(self):
        bridge = Mock()
        payload = {"references": [], "received": [], "available": []}
        bridge.get.return_value = {"op": "refund_result", "case_sha256": agent.digest(payload), "trace": []}
        with self.assertRaisesRegex(ValueError, "SDK_CASE"):
            agent.run_session(bridge, payload, supplement=True)
        bridge.get.return_value["op"] = "supplement_result"
        self.assertEqual(agent.run_session(bridge, payload, supplement=True), [])
        bridge.send.assert_called_with({"op": "refund_supplement", "case": payload})
        with self.assertRaisesRegex(ValueError, "SDK_CASE"):
            agent.run_session(bridge, payload)

    def test_independent_receiver_uses_only_twelve_files_and_the_two_pins(self):
        trusted = self.root / "verifier"
        files = ["joint_check.py", "refund_ledger.py", "review_refunds.py", "refund_view.py", "refund_view.html",
                 "refund_cutoff.py", "refund_cutoff_view.py", "review_cutoff.py", "refund_progress.py",
                 "refund_progress_view.py", "packages/runproof-evidence-desk-1.0.0.zip",
                 "packages/runproof-settlement-1.0.0.zip"]
        for name in files:
            target = trusted / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(cli.__file__).parent / name, target)
        cmd = [sys.executable, "-I", "-S", "-B", "-X", "utf8", trusted / "review_cutoff.py", "verify-progress",
               "--folder", self.series, "--expect-start-sha256", self.start.pin, "--expect-progress-sha256",
               flow.fingerprint(self.progress)]
        result = subprocess.run(cmd, capture_output=True, cwd=self.root, timeout=30)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout), flow.receipt(self.series, self.progress, finance.PORTABLE))
        self.assertEqual(sum(p.is_file() for p in trusted.rglob("*")), 12)

    def test_prior_start_and_progress_are_required_for_a_later_delivery(self):
        args = Namespace(mode="resume", folder=self.series, out=self.root / "next",
                         expect_start_sha256=self.start.pin, expect_progress_sha256=None,
                         original=[self.files["previous"]])
        with self.assertRaisesRegex(ValueError, "PROGRESS_PIN_REQUIRED"):
            cli.execute(args)
        args.expect_progress_sha256 = self.progress["steps"][-1]["previous_sha256"]
        with self.assertRaisesRegex(ValueError, "WRONG_PROGRESS"):
            cli.execute(args)
        args.expect_progress_sha256 = flow.fingerprint(self.progress)
        args.expect_start_sha256 = self.states[1].pin
        with self.assertRaisesRegex(ValueError, "WRONG_AUDIT"):
            cli.execute(args)
        self.assertFalse(args.out.exists())

    def test_no_overwrite_or_nested_output(self):
        folder = self.folder / "practice/audit"
        args = Namespace(mode="resume", folder=folder, out=self.root,
                         expect_start_sha256=self.start.pin, expect_progress_sha256=None,
                         original=[self.files["current"]])
        with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
            cli.execute(args)
        args.out = folder / "next"
        with self.assertRaisesRegex(ValueError, "OUTPUT_INSIDE_INPUT"):
            cli.execute(args)
        self.assertFalse(args.out.exists())

    def test_outer_fingerprint_does_not_replace_rebuilding_intermediate_findings(self):
        folder = shutil.copytree(self.series, self.root / "received")
        altered = deepcopy(self.progress)
        altered["steps"][1]["after"]["review"] = False
        altered["steps"][0]["receipt_checks"][1]["result"]["filled"] = []
        (folder / "progress.json").write_bytes(ledger.encode(altered))
        (folder / "index.html").write_bytes(flow.render(altered))
        with self.assertRaisesRegex(ValueError, "PROGRESS_MISMATCH"):
            flow.restore(folder, self.start.pin, flow.fingerprint(altered))

    def test_changed_original_and_absent_stage_fail_even_when_endpoints_match(self):
        folder = shutil.copytree(self.series, self.root / "received")
        pin = flow.fingerprint(self.progress)
        intermediate = flow.stage(folder, 1)
        (intermediate / "registered/previous.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "SOURCE_BYTES"):
            flow.restore(folder, self.start.pin, pin)
        intermediate.rename(self.root / "moved")
        with self.assertRaisesRegex(ValueError, "PROGRESS_FILES"):
            flow.restore(folder, self.start.pin, pin)

    def test_unlisted_file_and_changed_summary_are_rejected(self):
        folder = shutil.copytree(self.series, self.root / "received")
        pin = flow.fingerprint(self.progress)
        (folder / "index.html").write_bytes(b"CHECKED")
        with self.assertRaisesRegex(ValueError, "PROGRESS_PAGE"):
            flow.restore(folder, self.start.pin, pin)
        (folder / "new.txt").write_bytes(b"another file")
        with self.assertRaisesRegex(ValueError, "PROGRESS_FILES"):
            flow.restore(folder, self.start.pin, pin)

    def test_replayed_steps_must_add_new_evidence_and_preserve_previous_originals(self):
        before = self.states[1]
        with self.assertRaisesRegex(ValueError, "NO_NEW_ORIGINAL"):
            flow.append(self.progress, before, before)
        with self.assertRaisesRegex(ValueError, "CHANGED_ORIGINAL"):
            flow.append(self.progress, before, self.start)
        with self.assertRaisesRegex(ValueError, "PROGRESS_STEPS"):
            (self.root / "progress.json").write_bytes(ledger.encode({"steps": [{}] * 4}))
            flow.restore(self.root, self.start.pin, flow.fingerprint({"steps": [{}] * 4}))


if __name__ == "__main__":
    unittest.main()
