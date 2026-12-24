"""Exercise real argument parsing, output bytes and return codes in an isolated .local."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ci.test_shift_review import known_reply
from demo import shift
from integrations.openjiuwen.inquiry import session, ticket
from integrations.openjiuwen.inquiry.samples import sample
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def pair(path):
    return [path, sha256(path.read_bytes()).hexdigest()]


class ShiftCommands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.enterContext(patch.object(session, "ROOT", root))
        self.folder = root / ".local"
        self.files = self.folder / "sender"
        self.result = self.call(2, "example", "--out", self.files)
        self.pins = ["--register-pin", self.result["register_sha256"]]
        self.full = ["--batch", *pair(self.files / "batch.json"), *self.pins]

    def call(self, rc, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = shift.main(list(map(str, args)))
        self.assertEqual(status, rc, err.getvalue() or out.getvalue()[:120])
        info = json.loads(err.getvalue() if rc == 3 else out.getvalue())
        self.assertIs(info["writes_authorized"], False)
        return info

    def test_receive_out_of_order_supply_compare_and_recover_every_byte(self):
        start, final, originals = (self.folder / p for p in ("first", "second", "restore"))
        files = sorted(self.files.glob("*.ticket.json"))
        renamed = self.folder / "other.bin"
        renamed.write_bytes(files[2].read_bytes())
        result = self.call(2, "receive", "--register", *pair(self.files / "register.json"),
                           "--files", renamed, *reversed(files[:6]), "--out", start)
        self.assertEqual((result["copies_ignored"], result["missing"]), (1, [7, 8]))
        self.assertEqual(result["batch_sha256"], self.result["first_sha256"])
        prior = pair(start / "batch.json")
        supplied = self.call(2, "supply", "--batch", *prior, *self.pins, "--files", *files[6:], "--out", final)
        self.assertEqual((final / "batch.json").read_bytes(), (self.files / "batch.json").read_bytes())
        compared = self.call(2, "compare", *self.full, "--before", *prior, self.pins[1])
        self.assertEqual(compared["changes"], supplied["changes"])
        self.call(2, "extract", *self.full, "--out", originals)
        for file in files:
            restored = originals / file.name
            self.assertEqual(restored.read_bytes(), file.read_bytes())
            ticket.load(*pair(restored))

    def test_invalid_input_writes_nothing_and_output_never_overwritten(self):
        target = self.folder / "rejected"
        self.call(3, "extract", *self.full[:-1], "f" * 64, "--out", target)
        self.assertFalse(target.exists())
        self.call(3, "receive", "--register", *pair(self.files / "register.json"), "--files",
                  self.files / "first.json", "--out", target)
        self.assertFalse(target.exists())
        self.call(3, "example", "--out", self.files)
        self.call(3, "example", "--out", self.folder.parent / "outside")
        self.assertEqual(self.call(2, "check", *self.full)["batch_sha256"], self.result["batch_sha256"])

    def test_sender_pins_and_appends_disagreement(self):
        new = self.folder / "new"
        other = self.folder / "other.json"
        other.write_bytes(canonical(ticket.issue(sample("rollback", 321))))
        self.call(3, "send", "--ticket", other, digest(8), "--out", new)
        old = self.call(0, "send", "--ticket", *pair(self.files / "03.ticket.json"), "--out", new)
        self.assertEqual(old["status"], "CHECKED")
        pending = self.call(2, "extend", "--batch", *pair(new / "batch.json"), "--register-pin", old["register_sha256"],
                            "--ticket", *pair(other), "--out", self.folder / "larger")
        self.assertNotEqual(old["register_sha256"], pending["register_sha256"])
        self.assertEqual(pending["changes"]["cases"][0]["change"], "NEW_HOLD")

    def test_reply_and_audit_keep_business_follow_up(self):
        out = self.folder / "review"
        self.call(2, "worksheet", *self.full, "--out", out)
        reply = known_reply(strict((self.files / "batch.json").read_bytes()))
        answer = out / "filled.json"
        answer.write_text(json.dumps(reply, indent=2), encoding="utf-8")
        graded = self.call(2, "grade", *self.full, "--reply", *pair(answer))
        self.assertTrue(graded["grade"]["matched"])
        self.assertEqual(graded["grade"]["file_sha256"], pair(answer)[1])
        self.call(3, "grade", *self.full, "--reply", answer, digest(reply))
        audit = self.call(2, "audit", *self.full, "--out", self.folder / "audit")
        self.assertEqual(audit["audit"]["matched_flags"], 3)
