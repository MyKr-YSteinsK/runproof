"""A registered export cannot attest its own cutoff, limits or request ownership."""
from collections import Counter
from itertools import permutations, product
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from community.openjiuwen import refund_cutoff as cutoff, review_cutoff as cli
from community.openjiuwen import refund_ledger as ledger, review_refunds as finance


def prepared(raw):
    return ledger.load_case(raw, ledger.digest(raw["register"]))


def replace_table(raw, slot, table):
    data = dict(raw)
    reg = json.loads(raw["register"])
    data[slot] = ledger.encode(dict(json.loads(raw[slot]), receipts=table))
    reg[slot]["sha256"] = ledger.digest(data[slot])
    data["register"] = ledger.encode(reg)
    return data


def projection(doc, case):
    raw = ledger.encode(doc)
    return cutoff.journal_case(raw, ledger.digest(raw), case["register"])[2]


def compare(raw, doc):
    case = prepared(raw)
    return cutoff.compare(case, doc, projection(doc, case))


def facts(comparison, slot, key):
    return next(item for item in comparison["exports"][slot]["rows"] if item["receipt"] == key)


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.raw, source = cli.sample(2, 5000)
        self.doc = json.loads(source)
        self.full = ledger.example(5000, "same")
        self.rows = prepared(self.full)["exports"]["current"]

    def test_identical_exports_distinguish_later_receipt_from_omission(self):
        old, first = cli.sample(1, 5000)
        self.assertEqual(old, self.raw)
        report = finance.evaluate(old, prepared(old))
        self.assertEqual(report["assessment"]["history"]["added"], [[3]])
        prior, page = cli.investigate(old, report, first, ledger.digest(first))
        second = ledger.encode(self.doc)
        later, other = cli.investigate(old, report, second, ledger.digest(second))
        self.assertEqual(prior["report_sha256"], later["report_sha256"])
        self.assertNotEqual(prior["journal_sha256"], later["journal_sha256"])
        self.assertEqual(prior["reasons"], ["PRIOR_REVIEW"])
        self.assertEqual(later["reasons"], ["PRIOR_REVIEW", "PREVIOUS_EXPORT"])
        for record in (prior, later):
            self.assertTrue(record["review"])
            self.assertFalse(record["writes_authorized"])
            self.assertEqual(record["original_assessment"], report["assessment"])
            self.assertEqual(len(record["projection"]["trace"]), 4)
            self.assertFalse(record["comparison"]["exports"]["current"]["review"])
        self.assertEqual(facts(prior["comparison"], "previous", "R2"), {
            "receipt": "R2", "export_rows": [], "first_record": 2, "journal_rows": [],
            "changes": [], "flags": ["FIRST_RECORDED_LATER"]})
        self.assertEqual(facts(later["comparison"], "previous", "R2")["journal_rows"], [2])
        self.assertIn("流水还没记下这笔", page.decode())
        self.assertIn("当时已有，导出缺行", other.decode())

    def test_same_amount_swapped_in_both_versions_is_located_in_all_five_rows(self):
        raw = self.full
        for slot, rows in prepared(self.full)["exports"].items():
            swapped = [[rid, "Q2" if q == "Q1" else "Q1", *tail] for rid, q, *tail in rows]
            raw = replace_table(raw, slot, swapped)
        report = finance.evaluate(raw, prepared(raw))
        self.assertFalse(report["assessment"]["review"])
        journal = ledger.encode(self.doc)
        audit, page = cli.investigate(raw, report, journal, ledger.digest(journal))
        self.assertEqual(audit["reasons"], ["PREVIOUS_EXPORT", "CURRENT_EXPORT"])
        for slot, positions in [("previous", [[1], [2]]), ("current", [[1, 2], [3]])]:
            for i, rows in enumerate(positions, 1):
                item = facts(audit["comparison"], slot, "R" + str(i))
                self.assertEqual(item["flags"], ["FIELDS_DIFFER"])
                self.assertEqual(item["changes"], [{"row": n, "fields": ["request"]} for n in rows])
        self.assertIn("Row 3 differs", page.decode())

    def test_exact_copy_deficit_surplus_and_order_do_not_invent_a_payment(self):
        one, _, two = self.rows
        for table, expected in [([two, one, one], []), ([one, two], ["FEWER_COPIES"]),
                                ([one, one, two, one], ["EXTRA_COPIES"])]:
            raw = replace_table(self.full, "current", table)
            item = facts(compare(raw, self.doc), "current", "R1")
            self.assertEqual(item["flags"], expected)
            self.assertEqual(item["journal_rows"], [1, 3])
            self.assertEqual(item["changes"], [])
            self.assertEqual([table[i-1] for i in item["export_rows"]], [one] * table.count(one))
        doc = self.doc
        doc["checkpoints"]["previous"]["through"] = 3
        self.assertEqual(facts(compare(self.full, doc), "previous", "R1")["flags"], ["FEWER_COPIES"])

    def test_cutoff_matches_complete_row_counts_with_reordering_omission_and_substitution(self):
        # Independent oracle: count complete rows without grouping by receipt ID.
        a, _, b = map(tuple, self.rows)
        options = [a, b, (*a[:-1], 2501), ("R3", *b[1:])]
        checked = 0
        for order in sorted(set(permutations((a, a, b)))):
            first = {r[0]: order.index(r) + 1 for r in order}
            for end in range(4):
                visible = order[:end]
                counts = Counter(visible)
                for length in range(5):
                    for table in product(options, repeat=length):
                        result = cutoff.compare_export(table, visible, first)
                        self.assertEqual(result["review"], counts != Counter(table), (order, end, table))
                        saved = [n for row in result["rows"] for n in row["export_rows"]]
                        self.assertEqual(sorted(saved), list(range(1, length + 1)))
                        checked += 1
        self.assertEqual(checked, 4092)

    def test_declared_limit_one_cent_higher_than_approval(self):
        _, journal = cli.sample(2, 4999)
        result = finance.evaluate(self.full, prepared(self.full))
        self.assertFalse(result["assessment"]["review"])
        audit, page = cli.investigate(self.full, result, journal, ledger.digest(journal))
        diff = audit["comparison"]["approval_differences"]
        self.assertEqual(diff, [{"table": "orders", "id": "ORDER7", "registered_row": 1, "approval_row": 1,
                                 "fields": ["limit"]}])
        self.assertEqual(audit["reasons"], ["APPROVAL_DIFFERS", "JOURNAL_REVIEW"])
        total, = audit["projection"]["assessment"]["totals"]
        self.assertEqual((total["observed_minor"], total["limit_minor"], total["excess_minor"]), (5000, 4999, 1))
        self.assertIn("¥0.01", page.decode())
        self.assertEqual(audit["original_assessment"]["totals"][0]["excess_minor"], 0)

    def test_reference_rows_are_compared_by_id_and_preserve_both_positions(self):
        approval = self.doc["approval"]
        approval["requests"].reverse()
        self.assertEqual(compare(self.raw, self.doc)["approval_differences"], [])
        approval["requests"][1][1:] = ["OTHER", "USD", 600]
        approval["requests"][0][0] = "Q3"
        diffs = compare(self.raw, self.doc)["approval_differences"]
        self.assertEqual(diffs[0]["fields"], ["order", "currency", "minor"])
        self.assertEqual((diffs[0]["registered_row"], diffs[0]["approval_row"]), (1, 2))
        self.assertEqual(diffs[1]["fields"], ["absent_in_approval"])
        self.assertEqual(diffs[2]["fields"], ["absent_in_register"])

    def test_early_unknown_and_missing_file_are_different(self):
        self.doc["checkpoints"]["previous"]["through"] = 1
        extra = [*self.rows, ["R3", "Q3", "O3", "CNY", 10]]
        raw = replace_table(self.full, "current", extra)
        comparison = compare(raw, self.doc)
        self.assertEqual(facts(comparison, "previous", "R2")["flags"], ["BEFORE_FIRST_RECORD"])
        self.assertEqual(facts(comparison, "current", "R3")["flags"], ["NO_SOURCE_RECORD"])
        del raw["previous"]
        journal = ledger.encode(self.doc)
        audit, page = cli.investigate(raw, finance.evaluate(raw, prepared(raw)), journal, ledger.digest(journal))
        self.assertEqual(audit["comparison"]["exports"]["previous"],
                         {"status": "MISSING_EXPORT", "review": True, "rows": []})
        self.assertIn("缺整份导出", page.decode())
        self.assertEqual(audit["original_assessment"]["missing"], ["previous"])

    def test_later_conflict_does_not_select_a_copy_or_rewrite_the_previous_cutoff(self):
        self.doc["entries"][2][-1] += 1
        src = ledger.encode(self.doc)
        raw = self.full
        result, page = cli.investigate(raw, finance.evaluate(raw, prepared(raw)), src, ledger.digest(src))
        item = facts(result["comparison"], "current", "R1")
        self.assertEqual(item["flags"], ["JOURNAL_CONFLICT"])
        self.assertEqual(item["changes"], [])
        self.assertFalse(result["comparison"]["exports"]["previous"]["review"])
        self.assertIsNone(result["projection"]["assessment"]["totals"][0]["observed_minor"])
        self.assertIn("流水同号冲突", page.decode())
        self.doc["entries"][2][-1] -= 1
        self.rows[1][-1] += 1
        item = facts(compare(replace_table(raw, "current", self.rows), self.doc), "current", "R1")
        self.assertEqual(item["flags"], ["EXPORT_CONFLICT", "FIELDS_DIFFER"])
        self.assertEqual(item["changes"], [{"row": 2, "fields": ["minor"]}])

    def test_empty_and_equal_cutoffs_keep_their_own_meaning(self):
        self.doc["checkpoints"]["previous"]["through"] = 0
        self.assertEqual(projection(self.doc, prepared(self.raw))["exports"]["previous"], [])
        for name in cutoff.SLOTS:
            self.doc["checkpoints"][name]["through"] = 0
        self.doc["entries"] = []
        item = facts(compare(self.full, self.doc), "previous", "R2")
        self.assertEqual(item["flags"], ["NO_SOURCE_RECORD"])
        self.assertIsNone(item["first_record"])

    def test_scope_sequence_revision_and_amount_are_validated_before_dispatch(self):
        bad = [
            (lambda d: d.update(schema="future"), "JOURNAL_VERSION"),
            (lambda d: d.update(window="OTHER"), "JOURNAL_SCOPE"),
            (lambda d: d.update(ledger="OTHER"), "JOURNAL_SCOPE"),
            (lambda d: d["checkpoints"]["previous"].update(revision=True), "JOURNAL_REVISION"),
            (lambda d: d["checkpoints"]["current"].update(revision=3), "JOURNAL_REVISION"),
            (lambda d: d["checkpoints"]["previous"].update(through=True), "JOURNAL_CUTOFF"),
            (lambda d: d["checkpoints"]["previous"].update(through=4), "JOURNAL_CUTOFF"),
            (lambda d: d["checkpoints"]["current"].update(through=1), "JOURNAL_CUTOFF"),
            (lambda d: d["checkpoints"]["current"].update(through=2), "JOURNAL_TAIL"),
            (lambda d: d["entries"].pop(0), "JOURNAL_SEQUENCE"),
            (lambda d: d["entries"][0].__setitem__(0, True), "JOURNAL_SEQUENCE"),
            (lambda d: d["entries"].reverse(), "JOURNAL_SEQUENCE"),
            (lambda d: d["entries"].extend(d["entries"] * 5), "ROWS"),
            (lambda d: d["approval"]["orders"][0].__setitem__(-1, 4999.0), "MINOR_UNITS"),
            (lambda d: d["approval"].update(reference="<script>"), "LABEL"),
            (lambda d: d["approval"]["requests"].append(d["approval"]["requests"][0]), "REFERENCE"),
            (lambda d: d.update(extra="unused"), "FIELDS"),
        ]
        fake = Mock()
        case = prepared(self.raw)
        for change, expected in bad:
            doc = json.loads(ledger.encode(self.doc))
            change(doc)
            raw = ledger.encode(doc)
            with self.subTest(reason=expected), self.assertRaisesRegex(ValueError, expected):
                cli.investigate(self.raw, {"files": {"register": ledger.digest(self.raw["register"])}},
                                raw, ledger.digest(raw), invoke=fake)
        valid = ledger.encode(self.doc)
        for raw, pin, reason in [(valid + b" ", ledger.digest(valid), "WRONG_JOURNAL"),
                                 (b'{"a":1,"a":2}', None, "DUPLICATE_KEY")]:
            with self.assertRaisesRegex(ValueError, reason):
                cutoff.journal_case(raw, pin or ledger.digest(raw), case["register"])
        fake.assert_not_called()


class HandoffTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="Finance records ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.raw = ledger.example(5000, "same")
        self.case = prepared(self.raw)
        self.report = finance.evaluate(self.raw, self.case)
        _, self.raw_journal = cli.sample(2, 5000)
        self.journal = json.dumps(json.loads(self.raw_journal), indent=3).replace("\n", "\r\n").encode()
        self.journal_pin = ledger.digest(self.journal)
        self.report_pin = ledger.digest(ledger.encode(self.report))

    def saved(self):
        audit, page = cli.investigate(self.raw, self.report, self.journal, self.journal_pin)
        folder = self.root / "audit"
        cli.save(folder, self.raw, self.report, self.journal, audit, page)
        return folder, ledger.digest(ledger.encode(audit))

    def test_missing_journal_requires_supply_without_implying_that_both_exports_were_checked(self):
        invoke = Mock()
        audit, page = cli.investigate(self.raw, self.report, None, self.journal_pin, invoke=invoke)
        self.assertEqual(audit["reasons"], ["JOURNAL_REQUIRED"])
        self.assertIsNone(audit["comparison"])
        self.assertIsNone(audit["projection"])
        self.assertIn(self.journal_pin, page.decode())
        invoke.assert_not_called()
        folder = self.root / "pending"
        cli.save(folder, self.raw, self.report, None, audit, page)
        proof = ledger.digest(ledger.encode(audit))
        self.assertEqual(cli.verify(folder, self.report_pin, self.journal_pin, proof), audit)
        with self.assertRaisesRegex(ValueError, "JOURNAL_PIN"):
            cli.investigate(self.raw, self.report, None, "guess")
        (folder / "journal.json").write_bytes(self.journal)
        with self.assertRaisesRegex(ValueError, "AUDIT_MISMATCH"):
            cli.verify(folder, self.report_pin, self.journal_pin, proof)

    def test_rebuilt_audit_rejects_changed_page_report_or_projection_even_after_rehash(self):
        folder, audit_pin = self.saved()
        def verify():
            return cli.verify(folder, self.report_pin, self.journal_pin, audit_pin)
        self.assertFalse(verify()["review"])
        for name, reason in (("index.html", "PAGE_MISMATCH"), ("journal.json", "WRONG_JOURNAL"),
                             ("registered/report.json", "WRONG_REPORT"), ("registered/index.html", "PAGE_MISMATCH"),
                             ("registered/current.json", "SOURCE_BYTES"), ("audit.json", "WRONG_AUDIT")):
            with self.subTest(file=name):
                target = folder / name
                raw = target.read_bytes()
                target.write_bytes(raw + b" ")
                with self.assertRaisesRegex(ValueError, reason):
                    verify()
                target.write_bytes(raw)
        record = json.loads((folder / "audit.json").read_bytes())
        record["projection"]["trace"][0]["result"]["review"] = True
        altered = ledger.encode(record)
        (folder / "audit.json").write_bytes(altered)
        audit_pin = ledger.digest(altered)
        with self.assertRaisesRegex(ValueError, "AUDIT_MISMATCH"):
            verify()
        (folder / "another").touch()
        with self.assertRaisesRegex(ValueError, "AUDIT_FILES"):
            verify()

    def test_disagreement_with_native_trace_stops_publication(self):
        with self.assertRaisesRegex(ValueError, "NATIVE_REPLAY_MISMATCH"):
            cli.investigate(self.raw, self.report, self.journal, self.journal_pin, invoke=lambda _: [])

    def test_recipient_needs_only_standard_python_and_ten_source_files(self):
        folder, audit_pin = self.saved()
        other = self.root / "财务 接手"
        other.mkdir()
        (other / "packages").mkdir()
        for name in ["review_cutoff.py", "refund_cutoff.py", "refund_cutoff_view.py", "review_refunds.py",
                     "refund_ledger.py", "joint_check.py", "refund_view.py", "refund_view.html",
                     *(f"packages/runproof-{name}.zip" for name in ledger.plugins.HOSTS.values())]:
            shutil.copyfile(ledger.ROOT / name, other / name)
        self.assertEqual(len([f for f in other.rglob("*") if f.is_file()]), 10)
        shutil.copytree(folder, other / "received")
        self.assertEqual((folder / "journal.json").read_bytes(), self.journal)
        args = [sys.executable, "-I", "-S", "-B", "-X", "utf8", "review_cutoff.py", "verify", "--folder",
                "received", "--expect-audit-sha256", audit_pin, "--expect-report-sha256", self.report_pin,
                "--expect-journal-sha256", self.journal_pin]
        check = subprocess.run(args, cwd=other, timeout=30, capture_output=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        result = json.loads(check.stdout)
        self.assertEqual(result["projection_engine"], finance.PORTABLE)
        self.assertEqual(result["journal_totals"][0]["observed_minor"], 5000)
        self.assertFalse(result["writes_authorized"])
        repeated = subprocess.run([*args, "--expect-journal-sha256", self.journal_pin],
                                  cwd=other, timeout=10, capture_output=True)
        self.assertEqual(repeated.returncode, 3)
        self.assertIn(b"Repeated argument", repeated.stderr)

    def test_wrong_file_and_invalid_destinations_do_not_launch_the_sdk(self):
        registered = self.root / "original"
        finance.write_proof(registered, self.raw, self.report)
        journal = self.root / "journal"
        journal.write_bytes(self.journal)
        target = self.root / "new"
        native = Mock()
        for why, out, sha in [("OUTPUT_EXISTS", registered, self.journal_pin),
                              ("OUTPUT_INSIDE_INPUT", registered / "nested", self.journal_pin),
                              ("WRONG_JOURNAL", target, ledger.digest(self.raw_journal))]:
            args = ["check", "--folder", str(registered), "--expect-report-sha256", self.report_pin,
                    "--expect-journal-sha256", sha, "--journal", str(journal), "--out", str(out),
                    "--sdk-python", sys.executable]
            with patch.object(sys, "argv", ["program", *args]), self.assertRaisesRegex(ValueError, why):
                cli.execute(cli.arguments(True), native)
            self.assertFalse(target.exists())
        native.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
