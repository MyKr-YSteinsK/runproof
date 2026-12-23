"""Check the handover adapter and desk together, using an isolated copy of sample data."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parent


def pin(raw):
    return sha256(raw).hexdigest()


class Handover(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.stock, self.inbox = self.work / "stock", self.work / "new files"
        self.stock.mkdir()
        self.inbox.mkdir()
        self.old = b'{"value":1}'
        self.new = self.old + b"\n"
        self.slot = dict(id="A", record_sha256=pin(b"record"), operation="a-ops")
        row = dict(self.slot, case="group", witnesses=dict(before=None, review=None),
                   observations=[dict(sha256=pin(self.old), selections=["before"]),
                                 dict(sha256=pin(self.new), selections=["review"])])
        identity = dict(exam_sha256=pin(b"exam"), suite_sha256=pin(b"suite"))
        grade = dict(identity, schema="runproof.session-exam-result/v1",
                     cases=[dict(id="group", slots=[self.slot])])
        self.report = dict(identity, schema="runproof.session-readback-audit/v2", grading=grade,
                           configs=[row], refunds=[])

    def command(self, *args, code=0):
        proc = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", *args],
                              cwd=self.work, capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return proc.stdout

    def prepare(self, *, received=False, code=0, wrong_pin=False):
        raw = json.dumps(self.report).encode()
        (self.work / "report.json").write_bytes(raw)
        args = ["--received", self.inbox] if received else []
        data = self.command(ROOT / "prepare_evidence.py", "report.json", pin(b"x" if wrong_pin else raw),
                            self.stock, *args, code=code)
        if code:
            self.assertEqual(data, b"")
        else:
            (self.work / "input.json").write_bytes(data)
            return json.loads(data)

    def check_tool(self, action, code):
        return json.loads(self.command(ROOT / "runproof-evidence-desk/tools/checks.py",
                                       action, "input.json", code=code))

    def test_original_is_not_interchangeable_with_reexport(self):
        (self.stock / "copy").write_bytes(self.new)
        (self.stock / "unrelated").write_bytes(b"unrelated")
        self.assertEqual(self.prepare()["available"], [pin(self.new)])
        self.assertEqual(self.check_tool("request", 2)["requests"][0]["sha256"], pin(self.old))
        (self.inbox / "renamed").write_bytes(self.old)
        self.prepare(received=True)
        check = self.check_tool("reconcile", 2)
        self.assertEqual(check["filled"], [pin(self.old)])
        self.assertEqual(check["omitted"], [pin(self.old)])
        self.assertFalse(check["remaining"])
        self.assertFalse(check["writes_authorized"])

    def test_files_present_does_not_repair_a_list(self):
        (self.stock / "case").mkdir()
        (self.stock / "case" / "old").write_bytes(self.old)
        (self.stock / "case" / "new").write_bytes(self.new)
        self.prepare()
        self.assertFalse(self.check_tool("request", 0)["review"])
        self.assertTrue(self.check_tool("changes", 2)["omitted"][0]["on_hand"])

    def test_bad_digest(self):
        self.prepare(code=3, wrong_pin=True)

    def test_wrong_slot(self):
        self.slot["operation"] = "different-ops"
        self.prepare(code=3)

    def test_missing_row(self):
        self.report["configs"].clear()
        self.prepare(code=3)

    def test_no_references(self):
        self.report["configs"][0]["observations"].clear()
        self.prepare(code=3)

    def test_no_deep_scan(self):
        (self.stock / "one" / "two").mkdir(parents=True)
        self.prepare(code=3)


if __name__ == "__main__":
    unittest.main()
