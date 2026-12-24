"""Run from an empty directory with the host, the selected ZIP and two redacted files."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parent
ORDER = ["order", "CNY", 9000]
CLAIM = ["q", "order", "CNY", 2500]
ROSTER = {"requests": [CLAIM], "orders": [ORDER]}
X, Y = ["x", *CLAIM], ["y", *CLAIM]
PIN = "a" * 64


class Joint(unittest.TestCase):
    def call(self, mode, expected, observed, code, corrupt=False):
        with TemporaryDirectory(prefix="RunProof isolated ") as tmp:
            folder = Path(tmp)
            host = folder / "joint_check.py"
            shutil.copyfile(ROOT / host.name, host)
            plugin = "settlement" if mode == "refund" else "evidence-desk"
            archive = folder / "tool.zip"
            shutil.copyfile(ROOT / f"packages/runproof-{plugin}-1.0.0.zip", archive)
            if corrupt:
                with archive.open("ab") as stream:
                    stream.write(b"changed")
            for label, doc in (("expected", expected), ("observed", observed)):
                (folder / label).write_bytes(doc if type(doc) is bytes else json.dumps(doc).encode())
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            actual = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", host, mode,
                                     archive, "expected", "observed"], cwd=folder, capture_output=True, timeout=30)
            self.assertEqual(before, {p.name: p.read_bytes() for p in folder.iterdir()})
            self.assertEqual(actual.returncode, code, actual.stderr or actual.stdout)
            result = json.loads(actual.stdout)
            self.assertIs(result["writes_authorized"], False)
            self.assertIs(result["review"], code != 0)
            return result

    def test_distinct_receipts_below_limit(self):
        result = self.call("refund", ROSTER, {"receipts": [X, Y]}, 2)
        self.assertEqual(result["unresolved"], ["match"])
        row = result["checks"]["match"]["exceptions"][0]
        self.assertEqual(row["receipt_rows"], [1, 2])
        self.assertEqual(result["checks"]["limits"]["accounts"][0]["observed_minor"], 5000)

    def test_limit_can_fail_independently(self):
        result = self.call("refund", ROSTER | {"orders": [["order", "CNY", 2000]]}, {"receipts": [X]}, 2)
        self.assertEqual(result["unresolved"], ["limits"])

    def test_no_receipt(self):
        result = self.call("refund", ROSTER, {"receipts": []}, 2)
        self.assertEqual(result["checks"]["match"]["exceptions"][0]["flags"], ["NO_RECEIPT"])

    def test_identical_notifications(self):
        result = self.call("refund", ROSTER, {"receipts": [X, X]}, 0)
        self.assertEqual(result["checks"]["limits"]["accounts"][0]["observed_minor"], 2500)
        self.assertEqual(result["checks"]["match"]["repeat_notifications"], 1)

    def test_unchecked_scope_never_clears(self):
        result = self.call("refund", {"orders": [ORDER]}, {"receipts": [X, Y]}, 2)
        self.assertEqual(result["not_run"], ["match"])
        self.assertEqual(result["status"], "INCOMPLETE")

    def test_binding_failure_does_not_hide_other_check(self):
        result = self.call("refund", ROSTER | {"requests": []}, {"receipts": [X, Y]}, 3)
        self.assertEqual(result["invalid"], ["match"])
        self.assertFalse(result["checks"]["limits"]["review"])

    def test_missing_without_change_and_later_recovery(self):
        rows = {"references": [[f"q{i}", "ops", [PIN], [PIN]] for i in range(4)]}
        result = self.call("handover", rows, {"available": []}, 2)
        self.assertEqual(result["unresolved"], ["request"])
        self.assertEqual(result["requests_now"], [{"sha256": PIN, "rows": [1, 2, 3, 4], "ask": "ops"}])
        later = self.call("handover", rows, {"available": [], "received": [PIN]}, 0)
        self.assertEqual(later["requests_now"], [])
        self.assertTrue(later["checks"]["request"]["review"])

    def test_filled_original_still_omitted(self):
        rows = {"references": [["q", "ops", [PIN], []]]}
        stocked = self.call("handover", rows, {"available": [PIN]}, 2)
        self.assertEqual(stocked["unresolved"], ["changes"])
        result = self.call("handover", rows, {"available": [], "received": [PIN]}, 2)
        self.assertEqual(result["requests_now"], [])
        self.assertEqual(result["checks"]["changes"]["omitted"][0]["rows"], [1])
        self.assertIn("changes", result["unresolved"])

    def test_changed_zip_is_rejected_before_unpacking(self):
        result = self.call("refund", ROSTER, {"receipts": []}, 3, corrupt=True)
        self.assertEqual(result["reason"], "UNRECOGNIZED_PACKAGE")

    def test_duplicate_key(self):
        result = self.call("refund", ROSTER, b'{"receipts":[],"receipts":[]}', 3)
        self.assertEqual(result["reason"], "DUPLICATE_KEY")


if __name__ == "__main__":
    unittest.main()
