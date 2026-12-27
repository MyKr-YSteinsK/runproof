"""Reconcile independent histories without changing their evidence or inventing a timeline."""
from argparse import Namespace
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from community.openjiuwen import refund_combined as pair, review_cutoff as cli
from community.openjiuwen import refund_progress as flow, refund_ledger as ledger


def join(left, right):
    incoming = pair.prepare(left, right)
    result = left.extend(incoming) if incoming else left
    return result, pair.describe(left, right, result)


class CombinedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory(prefix="Combined review ")
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.home, cls.partner = pair.example("swapped")
        cls.combined, cls.report = join(cls.home, cls.partner)
        cls.start = cls.home.states[0]
        cls.first = pair.Series([cls.start], flow.begin(cls.start))
        cls.files = cls.combined.current.originals()
        cls.earlier = cls.first.extend(flow.fill(cls.start, {"previous": cls.files["previous"]}))
        for name, item in (("home", cls.home), ("partner", cls.partner), ("earlier", cls.earlier)):
            item.save(cls.folder / name)

    def setUp(self):
        tmp = TemporaryDirectory(prefix="Next shift ")
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "joint"
        self.args = Namespace(mode="combine", home=(self.folder / "home", self.home.pin),
                              partner=(self.folder / "partner", self.partner.pin), expect_start_sha256=self.start.pin,
                              out=self.out, sdk_python=None)

    def test_silent_separately_five_changed_rows_together(self):
        for side in ("home", "partner"):
            self.assertFalse(self.report[side]["issues"])
        self.assertEqual(self.report["relation"], "COMPLEMENTARY")
        self.assertEqual(self.report["added"], ["journal"])
        self.assertEqual(self.report["new_issues"], ["PREVIOUS_EXPORT", "CURRENT_EXPORT"])
        rows = self.report["row_changes"]
        self.assertEqual([r["export_row"] for r in rows], [1, 2, 1, 2, 3])
        self.assertEqual([r["journal_rows"] for r in rows], [[1], [2], [1, 3], [1, 3], [2]])
        self.assertEqual({r["receipt"] for r in rows}, {"R1", "R2"})
        self.assertTrue(all(r["fields"] == ["request"] and r["new"] for r in rows))
        self.assertTrue(all(r["export"][1] != r["journal"][1] and r["export"][2:] == r["journal"][2:] for r in rows))
        self.assertEqual(self.report["after"]["missing"], {})
        self.assertTrue(self.report["after"]["review"])
        self.assertFalse(self.report["writes_authorized"])
        self.assertIn("5 行差异涉及 2 个回执号", pair.render(self.report).decode())

    def test_reversing_the_receiver_preserves_the_findings_and_changes_the_transfer(self):
        after, report = join(self.partner, self.home)
        self.assertEqual(after.current, self.combined.current)
        self.assertNotEqual(after.pin, self.combined.pin)
        self.assertEqual(report["row_changes"], self.report["row_changes"])
        self.assertEqual(report["added"], ["previous", "current"])
        self.assertEqual(set(report["checks"]), {"delivery", "exports"})
        self.assertEqual(set(self.report["checks"]), {"delivery", "journal"})

    def test_one_variable_control_uses_the_same_journal_but_different_request_ids(self):
        tables, journal = pair.example("same")
        result, report = join(tables, journal)
        self.assertEqual(journal.current.journal, self.partner.current.journal)
        self.assertFalse(report["row_changes"])
        self.assertFalse(report["new_issues"])
        self.assertFalse(result.current.audit["review"])
        self.assertNotEqual(result.current.pin, self.combined.current.pin)
        with self.assertRaisesRegex(ValueError, "DIFFERENT_START"):
            pair.prepare(self.home, journal)

    def test_old_discrepancy_is_not_relabeled_as_new_after_overlap(self):
        right = self.partner.extend(flow.fill(self.partner.current, {"previous": self.files["previous"]}))
        after, report = join(self.home, right)
        self.assertEqual(report["shared"], ["previous"])
        self.assertEqual(report["added"], ["journal"])
        self.assertEqual(report["after"]["issues"], ["PREVIOUS_EXPORT", "CURRENT_EXPORT"])
        self.assertEqual(report["new_issues"], ["CURRENT_EXPORT"])
        self.assertEqual([row["new"] for row in report["row_changes"]], [False, False, True, True, True])
        self.assertEqual(after.current, self.combined.current)

    def test_still_missing_can_continue_with_a_normal_resume(self):
        partial, report = join(self.earlier, self.partner)
        self.assertEqual(report["new_issues"], ["PREVIOUS_EXPORT"])
        self.assertEqual(list(report["after"]["missing"]), ["current"])
        self.assertEqual(len(report["row_changes"]), 2)
        path = self.out.parent / "unpacked"
        partial.save(path)
        renamed = self.out.parent / "new export"
        renamed.write_bytes(self.files["current"])
        args = Namespace(mode="resume", folder=path, expect_start_sha256=self.start.pin,
                         expect_progress_sha256=partial.pin, original=[renamed], out=self.out)
        result = cli.execute(args)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["deliveries"], 3)
        self.assertEqual(result["audit_sha256"], self.combined.current.pin)

    def test_distinguishes_prefix_from_overlap_and_equal_files_in_different_orders(self):
        self.assertEqual(pair.relation(self.home, self.home), "IDENTICAL")
        self.assertEqual(pair.relation(self.home, self.combined), "PARTNER_CONTINUES")
        self.assertEqual(pair.relation(self.combined, self.home), "HOME_CONTINUES")
        self.assertEqual(pair.relation(self.home, self.earlier), "HOME_CONTAINS")
        self.assertEqual(pair.relation(self.earlier, self.home), "PARTNER_CONTAINS")
        other = self.earlier.extend(flow.fill(self.earlier.current, {"current": self.files["current"]}))
        result, report = join(self.home, other)
        self.assertEqual(report["relation"], "SAME_FILES")
        self.assertEqual(report["checks"], {})
        self.assertEqual(result.pin, self.home.pin)
        self.assertNotEqual(result.pin, other.pin)

    def test_no_new_original_never_calls_the_sdk_or_reports_old_calls(self):
        self.args.partner = (self.folder / "earlier", self.earlier.pin)
        sdk = Mock()
        result = cli.execute(self.args, sdk)
        self.assertEqual(result["progress_sha256"], self.home.pin)
        self.assertEqual(result["calls"], [])
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["engine"], pair.finance.PORTABLE)
        self.assertEqual(result["shared"], ["previous"])
        sdk.session.assert_not_called()
        self.assertEqual((self.out / "combined/partner/progress.json").read_bytes(), ledger.encode(self.earlier.record))

    def test_two_original_pins_are_directional_and_precede_output(self):
        native = Mock()
        self.args.partner = (self.folder / "partner", self.home.pin)
        with self.assertRaisesRegex(ValueError, "PARTNER_WRONG_PROGRESS"):
            cli.execute(self.args, native)
        self.args.expect_start_sha256 = self.combined.current.pin
        with self.assertRaisesRegex(ValueError, "HOME_WRONG_AUDIT"):
            cli.execute(self.args, native)
        self.assertFalse(self.out.exists())
        native.session.assert_not_called()

    def test_no_outputs_inside_either_input_even_if_no_new_evidence(self):
        for parent in ("home", "partner"):
            self.args.out = self.folder / parent / "nested"
            with self.assertRaisesRegex(ValueError, "OUTPUT_INSIDE_INPUT"):
                cli.execute(self.args)
            self.assertFalse(self.args.out.exists())
        self.args.out = self.folder
        with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
            cli.execute(self.args)

    def test_zero_new_evidence_does_not_erase_a_known_dispute(self):
        current, report = join(self.combined, self.earlier)
        self.assertEqual(report["new_issues"], [])
        self.assertEqual(report["after"]["issues"], self.report["new_issues"])
        self.assertTrue(report["after"]["review"])
        self.assertEqual(current.pin, self.combined.pin)
        self.assertTrue(all(not row["new"] for row in report["row_changes"]))

    def test_cross_check_keeps_differences_other_than_the_request_number(self):
        files = ledger.example(5000, "changed")
        raw = {"register": files["register"]}
        journal = self.files["journal"]
        case = ledger.load_case(raw, ledger.digest(raw["register"]))
        original = pair.finance.evaluate(raw, case)
        audit, page = cli.investigate(raw, original, None, ledger.digest(journal))
        start = flow.Snapshot(raw, original, None, audit, page)
        first = pair.Series([start], flow.begin(start))
        tables = first.extend(flow.fill(start, {key: files[key] for key in ledger.SLOTS}))
        finance = first.extend(flow.fill(start, {"journal": journal}))
        _, report = join(tables, finance)
        self.assertEqual(report["new_issues"], ["PREVIOUS_EXPORT"])
        self.assertEqual(report["row_changes"][0]["fields"], ["minor"])
        page = pair.render(report).decode()
        self.assertIn("¥25.01", page)
        self.assertIn("¥25.00", page)
        self.assertIn("与流水不符", page)

    def test_unverified_original_must_not_displace_the_existing_one(self):
        altered = deepcopy(self.earlier)
        altered.current.raw["previous"] += b" "
        with self.assertRaisesRegex(ValueError, "DIFFERENT_ORIGINAL"):
            pair.prepare(self.home, altered)
        with self.assertRaisesRegex(ValueError, "SUPPLY_NOT_REQUESTED"):
            flow.fill(self.earlier.current, {"journal": self.files["current"]})
        with self.assertRaisesRegex(ValueError, "INCOMPLETE_TRANSFER"):
            pair.describe(self.home, self.partner, self.home)

    def test_rehashed_result_still_requires_the_same_evidence_and_judgement(self):
        self.out.mkdir()
        for side in ("home", "partner", "progress"):
            (self.out / side).mkdir()
        (self.out / "index.html").write_bytes(b"edited")
        altered = deepcopy(self.report)
        altered["after"]["review"] = False
        (self.out / "combined.json").write_bytes(ledger.encode(altered))
        args = Namespace(mode="verify-combined", folder=self.out, expect_start_sha256=self.start.pin,
                         expect_home_sha256=self.home.pin, expect_partner_sha256=self.partner.pin,
                         expect_combined_sha256=flow.fingerprint(altered))
        # Isolate the comparison after the independent side and progress checks.
        with patch.object(pair, "load", side_effect=[self.home, self.partner]), \
                self.assertRaisesRegex(ValueError, "COMBINED_MISMATCH"):
            cli.execute(args)
        (self.out / "combined.json").write_bytes(ledger.encode(self.report))
        args.expect_combined_sha256 = flow.fingerprint(self.report)
        with patch.object(pair, "load", side_effect=[self.home, self.partner, self.combined]), \
                self.assertRaisesRegex(ValueError, "COMBINED_PAGE"):
            cli.execute(args)

    def test_approval_hold_can_persist_even_without_a_changed_export_row(self):
        practice = self.out.parent / "practice"
        initial = flow.practice(practice, 4999)
        first = flow.read_snapshot(practice / "audit", initial["start_sha256"])
        start = pair.Series([first], flow.begin(first))

        def supply(*roles):
            return start.extend(flow.receive(first, [practice / "originals" / (k + ".json") for k in roles]))

        journal, tables = supply("journal"), supply("previous", "current")
        _, report = join(journal, tables)
        self.assertEqual(report["row_changes"], [])
        self.assertEqual(report["new_issues"], [])
        self.assertEqual(report["after"]["over_cap"][0]["excess_minor"], 1)
        self.assertTrue(report["after"]["review"])
        self.assertIn("¥0.01", pair.render(report).decode())


if __name__ == "__main__":
    unittest.main()
