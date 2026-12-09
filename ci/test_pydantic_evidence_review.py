from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from integrations.pydantic_ai import review_saved


PIN = "a" * 64


class PydanticEvidenceReviewTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.owner = self.root / ".local" / "rpf-267" / "jiuwenswarm" / ("a" * 32)
        self.owner.mkdir(parents=True)
        self.enterContext(patch.object(review_saved, "ROOT", self.root))

    def call(self, flags, owner=None):
        with redirect_stdout(StringIO()) as stdout:
            status = review_saved.main(["--owner", str(owner or self.owner), "--request-id=source-request", *flags])
        self.assertEqual(status, 0)
        return json.loads(stdout.getvalue())

    def test_review_binds_reference_evidence_and_runs_a_separate_query(self):
        self.assert_tool("inspect_saved_request", review_saved.saved_request, "--investigation-sha256",
                         ("--witness-sha256", PIN.upper()), "witness_sha256")

    def test_review_binds_configcenter_handoff_and_additional_snapshot(self):
        self.assert_tool("inspect_config_save", review_saved.config_save, "--config-handoff-sha256",
                         ("--config-additional-snapshot-sha256", PIN.upper()), "additional_snapshot_sha256")

    def assert_tool(self, name, module, anchor_flag, more, optional):
        def agent(tool, inspect, request):
            self.assertEqual((tool, request), (name, "different-request"))
            return inspect(request)

        outcome = {"status": "REQUEST_NOT_AVAILABLE"}
        with (patch.object(module, "inspect", return_value=outcome) as read,
              patch.object(review_saved, "run_agent", side_effect=agent)):
            result = self.call([anchor_flag, PIN, *more, "--query=different-request"])
        self.assertEqual(result, outcome)
        args, kwargs = read.call_args
        self.assertEqual(args, (self.owner, "source-request", "different-request"))
        self.assertEqual(kwargs[optional], PIN)

    def test_review_rejects_wrong_directory_bad_pin_and_cross_mode_arguments(self):
        tests = ((self.root, ["--investigation-sha256", PIN], "TASK_OWNER_CWD_REQUIRED"),
                 (self.owner, ["--investigation-sha256", "wrong"], "64 hexadecimal characters"),
                 (self.owner, ["--config-handoff-sha256", PIN, "--witness-sha256", PIN], "requires --investigation-sha256"),
                 (self.owner, ["--investigation-sha256", PIN, "--query=../other"], "invalid saved request ID"))
        for owner, flags, reason in tests:
            with (self.subTest(reason=reason), redirect_stderr(StringIO()) as errors,
                  patch.object(review_saved, "run_agent") as agent, self.assertRaises(SystemExit) as stopped):
                self.call(flags, owner)
            self.assertEqual(stopped.exception.code, 2)
            self.assertIn(reason, errors.getvalue())
            agent.assert_not_called()
