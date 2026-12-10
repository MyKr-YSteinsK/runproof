from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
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

    def entry(self, *pins, name="runproof-saved-request", owner=None):
        return {"name": name, "enabled": True, "transport": "stdio", "cwd": str(owner or self.owner),
                "command": "unused-local-command", "env": {"PYTHONPATH": "unused-local-value"},
                "args": ["-B", "-m", "integrations.jiuwenswarm.mcp_readonly", "--request-id=source-request", *pins]}

    def test_review_reads_prepared_entries_and_uses_only_evidence_settings(self):
        path = self.root / "prepared entry.json"
        for entry, tool in (
            (self.entry("--investigation-sha256", PIN, "--witness-sha256", PIN), "inspect_saved_request"),
            (self.entry("--config-handoff-sha256", PIN, "--config-additional-snapshot-sha256", PIN,
                        name="runproof-config-save"), "inspect_config_save"),
        ):
            path.write_text(json.dumps(entry), encoding="utf-8-sig")
            with (redirect_stdout(StringIO()), patch("subprocess.Popen", side_effect=AssertionError("read-only")),
                  patch.object(review_saved, "run_agent", return_value={"status": "READY"}) as agent):
                self.assertEqual(review_saved.main(["--entry", str(path), "--query=another-request"]), 0)
            name, inspect, query = agent.call_args.args
            self.assertEqual((name, query), (tool, "another-request"))
            self.assertEqual(inspect.args, (self.owner, "source-request"))
            self.assertTrue(all(value == PIN for value in inspect.keywords.values()))

    def test_review_rejects_entry_with_unregistered_or_repeated_argument(self):
        path = self.root / "unexpected entry.json"
        for extra in (("--query", "another-request"), ("--investigation-sha256", PIN), ("--config-handoff-sha256", PIN)):
            path.write_text(json.dumps(self.entry("--investigation-sha256", PIN, *extra)), encoding="utf-8")
            with (self.subTest(extra=extra), redirect_stderr(StringIO()) as errors,
                  patch.object(review_saved, "run_agent") as agent, self.assertRaises(SystemExit) as stopped):
                review_saved.main(["--entry", str(path)])
            self.assertEqual(stopped.exception.code, 2)
            self.assertIn("SAVED_REVIEW_ENTRY_INVALID", errors.getvalue())
            agent.assert_not_called()

    def test_review_can_return_the_evidence_exit_with_both_argument_styles(self):
        cases = (
            ("SAVED_EFFECTS_CONFIRMED", 0, "runproof-saved-request", "--investigation-sha256"),
            ("CONFIRMED_COMMITTED", 0, "runproof-config-save", "--config-handoff-sha256"),
            ("CONFIRMED_ROLLED_BACK", 0, "runproof-config-save", "--config-handoff-sha256"),
            ("NEEDS_REVIEW", 2, "runproof-config-save", "--config-handoff-sha256"),
            ("REQUEST_NOT_AVAILABLE", 2, "runproof-saved-request", "--investigation-sha256"),
            ("REJECTED", 3, "runproof-config-save", "--config-handoff-sha256"),
        )
        path = self.root / "review entry.json"
        for status, expected_exit, name, flag in cases:
            entry = self.entry(flag, PIN, name=name)
            path.write_text(json.dumps(entry), encoding="utf-8")
            explicit = ["--owner", str(self.owner), *entry["args"][3:]]
            for arguments in (explicit, ["--entry", str(path)]):
                with (self.subTest(status=status, arguments=arguments),
                      patch.object(review_saved, "run_agent", return_value={"evidence": {"status": status}})):
                    with redirect_stdout(StringIO()) as ordinary:
                        self.assertEqual(review_saved.main(arguments), 0)
                    with redirect_stdout(StringIO()) as controlled:
                        self.assertEqual(review_saved.main([*arguments, "--evidence-exit"]), expected_exit)
                    self.assertEqual(ordinary.getvalue(), controlled.getvalue())

    def test_direct_review_calls_only_the_deterministic_verifier(self):
        path = self.root / "direct entry.json"
        entry = self.entry("--config-handoff-sha256", PIN, name="runproof-config-save")
        path.write_text(json.dumps(entry), encoding="utf-8")
        report = {"status": "NEEDS_REVIEW", "reason": "READBACK_UNAVAILABLE"}
        with (redirect_stdout(StringIO()) as output,
              patch.object(review_saved, "run_agent") as agent,
              patch.object(review_saved.config_save, "inspect", return_value=report) as inspect):
            self.assertEqual(review_saved.main(["--entry", str(path), "--direct"]), 2)
        agent.assert_not_called()
        inspect.assert_called_once_with(self.owner, "source-request", "source-request", handoff_sha256=PIN,
                                        additional_snapshot_sha256=None)
        self.assertEqual(json.loads(output.getvalue()), {"tool": "inspect_config_save", "provider": 0,
                         "request_id": "source-request", "tool_calls": 0, "evidence": report})

    def test_review_summary_separates_original_completion_from_current_readback(self):
        path = self.root / "summary entry.json"
        path.write_text(json.dumps(self.entry("--investigation-sha256", PIN)), encoding="utf-8")
        arguments = ["--entry", str(path), "--direct"]
        report = {"status": "NEEDS_REVIEW", "task_completion": "VERIFIED_BY_ORIGINAL_WITNESS"}
        with patch.object(review_saved.saved_request, "inspect", return_value=report):
            with redirect_stdout(StringIO()) as plain:
                self.assertEqual(review_saved.main(arguments), 2)
            for locale, original, review in (
                ("zh-CN", "原执行已由匹配的原凭证证实完成", "暂停写入并转人工核对"),
                ("en-US", "Witness confirms completion of the original execution", "pause writes"),
            ):
                with (self.subTest(locale=locale), redirect_stdout(StringIO()) as output,
                      redirect_stderr(StringIO()) as summary):
                    self.assertEqual(review_saved.main([*arguments, "--summary", locale]), 2)
                self.assertEqual(output.getvalue(), plain.getvalue())
                self.assertIn(original, summary.getvalue())
                self.assertIn(review, summary.getvalue())

    def test_review_checks_the_raw_entry_digest_before_parsing_or_opening_evidence(self):
        path = self.root / "pinned entry.json"
        raw = json.dumps(self.entry("--investigation-sha256", PIN)).encode("utf-8")
        original = b"\xef\xbb\xbf" + raw
        path.write_bytes(original)
        pin = sha256(original).hexdigest()
        args = ["--entry", str(path), "--direct"]
        with (redirect_stdout(StringIO()) as output,
              patch.object(review_saved.saved_request, "inspect", return_value={"status": "SAVED_EFFECTS_CONFIRMED"})):
            self.assertEqual(review_saved.main([*args, "--entry-sha256", pin.upper()]), 0)
        self.assertEqual(json.loads(output.getvalue())["evidence"]["status"], "SAVED_EFFECTS_CONFIRMED")

        for data, digest, error in (
            (original, sha256(raw).hexdigest(), "ENTRY_DIGEST_MISMATCH"),
            (original + b"\n", pin, "ENTRY_DIGEST_MISMATCH"),
            (original, "invalid", "INVALID_ENTRY_SHA256"),
        ):
            path.write_bytes(data)
            with (self.subTest(digest=digest), redirect_stdout(StringIO()) as output,
                  redirect_stderr(StringIO()) as errors, patch.object(review_saved, "strict") as parse,
                  patch.object(review_saved, "require_saved_owner") as owner,
                  patch.object(review_saved, "run_agent") as agent, self.assertRaises(SystemExit) as stopped):
                review_saved.main([*args, "--entry-sha256", digest])
            self.assertEqual(stopped.exception.code, 2)
            self.assertIn(error, errors.getvalue())
            self.assertEqual(output.getvalue(), "")
            parse.assert_not_called()
            owner.assert_not_called()
            agent.assert_not_called()

    def test_review_rejects_oversized_outside_or_conflicting_entry(self):
        path = self.root / "guarded entry.json"
        outside = json.dumps(self.entry("--investigation-sha256", PIN, owner=self.root)).encode("utf-8")
        for raw, extra, reason in (
            (b" " * (review_saved.MAX_ENTRY_BYTES + 1), [], "SAVED_REVIEW_ENTRY_TOO_LARGE"),
            (outside, [], "TASK_OWNER_CWD_REQUIRED"),
            (outside, ["--request-id=another-request"], "--entry supplies the owner"),
            (b'{"name":"duplicate","name":"again"}', [], "SAVED_REVIEW_ENTRY_INVALID"),
        ):
            path.write_bytes(raw)
            with (self.subTest(reason=reason), redirect_stderr(StringIO()) as errors,
                  patch.object(review_saved, "run_agent") as agent, self.assertRaises(SystemExit) as stopped):
                review_saved.main(["--entry", str(path), *extra])
            self.assertEqual(stopped.exception.code, 2)
            self.assertIn(reason, errors.getvalue())
            agent.assert_not_called()
