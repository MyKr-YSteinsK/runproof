from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from integrations.openjiuwen import review_batch
from integrations.pydantic_ai import review_saved


class SavedReviewBatchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(review_batch, "ROOT", self.root))

    def entry(self, tool, request, suffix):
        owner = self.root / ".local" / "batch" / "jiuwenswarm" / (suffix * 32)
        owner.mkdir(parents=True)
        flag, _ = review_saved.ENTRY_MODES[tool]
        raw = json.dumps({"enabled": True, "transport": "stdio", "name": tool, "cwd": str(owner),
                          "args": ["-B", "-m", "integrations.jiuwenswarm.mcp_readonly",
                                   "--request-id=" + request, flag, "9" * 64],
                          "command": "must stay data", "env": {"unused": "not passed to verifier"}}).encode()
        path = owner / "entry.json"
        path.write_bytes(raw)
        return ["--entry", str(path), sha256(raw).hexdigest()]

    def call(self, *args):
        output = StringIO()
        with redirect_stdout(output):
            status = review_batch.main(args)
        return status, json.loads(output.getvalue())

    def test_batch_verifies_distinct_domains_and_lists_only_unresolved_cases(self):
        reference = self.entry("runproof-saved-request", "original-reference", "a")
        saved = self.entry("runproof-config-save", "config-original", "b")
        missing = self.entry("runproof-config-save", "config-without-readback", "c")
        settled = {"status": "CONFIRMED_ROLLED_BACK", "operatorAction": "REPORT_NO_EFFECT",
                   "next": "REVIEW_SAVED_EVIDENCE"}
        unresolved = {"status": "NEEDS_REVIEW", "reason": "READBACK_UNAVAILABLE", "next": "MANUAL_REVIEW_NO_REPLAY"}
        verified = {"status": "SAVED_EFFECTS_CONFIRMED", "next": "REVIEW_SAVED_EVIDENCE"}
        with (patch.object(review_saved.saved_request, "inspect", return_value=verified) as read_reference,
              patch.object(review_saved.config_save, "inspect", side_effect=[settled, unresolved]) as read_config):
            status, result = self.call(*reference, *saved, *missing)
        self.assertEqual(status, 2)
        self.assertEqual(result["status"], "MANUAL_REVIEW_REQUIRED")
        self.assertEqual(result["provider_requests"], 0)
        self.assertEqual(result["checked"], 3)
        self.assertEqual(result["manual_review"], [{"tool": "inspect_config_save", "request_id": "config-without-readback"}])
        self.assertEqual([row["evidence"] for row in result["cases"]], [verified, settled, unresolved])
        read_reference.assert_called_once()
        self.assertEqual([call.args[2] for call in read_config.call_args_list], ["config-original", "config-without-readback"])

    def test_batch_validates_all_registrations_before_verifying_or_starting_sdk(self):
        first = self.entry("runproof-config-save", "one-original-request", "a")
        duplicate = self.entry("runproof-config-save", "one-original-request", "b")
        wrong_pin = ["--entry", duplicate[1], "0" * 64]
        audit = self.root / ".local" / "new-audit"
        with (patch.object(review_saved.config_save, "inspect") as read, patch.object(review_batch, "run_workflow") as sdk):
            for other, reason in ((duplicate, "DUPLICATE_SAVED_REQUEST"), (wrong_pin, "ENTRY_DIGEST_MISMATCH")):
                with self.subTest(reason=reason):
                    status, result = self.call(*first, *other, "--engine", "openjiuwen", "--audit-dir", str(audit))
                    self.assertEqual((status, result), (3, {"status": "REJECTED", "reason": reason}))
            self.assertEqual(self.call(*(first * 9)), (3, {"status": "REJECTED", "reason": "BATCH_SIZE_OUT_OF_RANGE"}))
            read.assert_not_called()
            sdk.assert_not_called()
        self.assertFalse(audit.exists())

    def test_batch_fails_closed_if_a_confirmed_label_still_requires_review(self):
        row = {"tool": "inspect_config_save", "request_id": "config-original",
               "evidence": {"status": "CONFIRMED_COMMITTED", "next": "MANUAL_REVIEW_NO_REPLAY", "comparable": False}}
        result = review_batch.summarize([row])
        self.assertEqual(result["status"], "MANUAL_REVIEW_REQUIRED")
        self.assertEqual(result["manual_review"], [{"tool": "inspect_config_save", "request_id": "config-original"}])
