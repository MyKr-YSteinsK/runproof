from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch
from zipfile import ZipFile

from integrations.jiuwenswarm import prepare_saved_batch, probe_saved_batch
from integrations.openjiuwen import batch_archive, batch_handoff, batch_report, compare_saved_batches, manual_receipt, review_batch
from integrations.openjiuwen import request_history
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

    def call(self, *args, main=review_batch.main):
        output = StringIO()
        with redirect_stdout(output):
            status = main(args)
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

    def test_mcp_preparation_binds_only_the_selected_registrations(self):
        _, first, pin = self.entry("runproof-config-save", "config-first", "a")
        _, second, other = self.entry("runproof-saved-request", "original-reference", "b")
        entries = [(first, pin), (second, other.upper())]
        with patch.object(prepare_saved_batch, "ROOT", self.root):
            registration = prepare_saved_batch.prepare(entries, scope="mcp-review", save_entry=True)
        self.assertEqual(registration["name"], "runproof-saved-batch")
        self.assertEqual(registration["args"][3:], ["--batch-entry", first, pin, "--batch-entry", second, other])
        owner = Path(registration["cwd"])
        self.assertEqual(list(owner.iterdir()), [owner / "entry.json"])
        self.assertEqual(json.loads((owner / "entry.json").read_bytes()), registration)

    def test_mcp_preparation_leaves_no_owner_on_invalid_selection(self):
        _, first, pin = self.entry("runproof-config-save", "config-first", "a")
        with patch.object(prepare_saved_batch, "ROOT", self.root):
            with self.assertRaisesRegex(ValueError, "^ENTRY_DIGEST_MISMATCH$"):
                prepare_saved_batch.prepare([(first, "0" * 64)], scope="mcp-review")
            with self.assertRaisesRegex(ValueError, "^DUPLICATE_SAVED_REQUEST$"):
                prepare_saved_batch.prepare([(first, pin), (first, pin)], scope="mcp-review")
        self.assertFalse((self.root / ".local" / "mcp-review").exists())

    def test_batch_report_saves_and_recomputes_exact_bytes(self):
        args = self.entry("runproof-config-save", "config-without-readback", "a")
        report = self.root / ".local" / "operator review.json"
        unresolved = {"status": "NEEDS_REVIEW", "reason": "READBACK_UNAVAILABLE", "next": "MANUAL_REVIEW_NO_REPLAY"}
        with patch.object(review_saved.config_save, "inspect", return_value=unresolved) as inspect:
            code, initial = self.call(*args, "--save-report", str(report))
            raw = report.read_bytes()
            pin = sha256(raw).hexdigest()
            saved = json.loads(raw)
            self.assertEqual(saved["schema"], batch_report.SCHEMA)
            self.assertEqual(saved["selection"], [{"tool": "inspect_config_save", "request_id": "config-without-readback",
                                                   "entry_sha256": args[2]}])
            self.assertEqual((code, initial["report"]), (2, {"status": "SAVED", "sha256": pin}))
            verified_code, verified = self.call(*args, "--verify-report", str(report), "--report-sha256", pin)
        self.assertEqual(inspect.call_count, 2)
        self.assertEqual((verified_code, verified["report"]), (2, {"status": "VERIFIED_BY_RECOMPUTATION", "sha256": pin}))
        self.assertEqual(verified["manual_review"], initial["manual_review"])
        self.assertEqual(report.read_bytes(), raw)

    def test_batch_report_rejects_a_wrong_fingerprint_or_changed_conclusion(self):
        args = self.entry("runproof-config-save", "config-original", "a")
        report = self.root / ".local" / "forged.json"
        verified = {"status": "CONFIRMED_COMMITTED", "next": "REVIEW_SAVED_EVIDENCE"}
        forged = verified | {"status": "CONFIRMED_ROLLED_BACK"}
        row = {"tool": "inspect_config_save", "request_id": "config-original", "evidence": forged}
        raw = batch_report.report_bytes([args[1:]], review_batch.summarize([row]))
        report.write_bytes(raw)
        with patch.object(review_saved.config_save, "inspect", return_value=verified) as inspect:
            options = (*args, "--verify-report", str(report), "--report-sha256")
            self.assertEqual(self.call(*options, "0" * 64),
                             (3, {"status": "REJECTED", "reason": "BATCH_REPORT_DIGEST_MISMATCH"}))
            inspect.assert_not_called()
            self.assertEqual(self.call(*options, sha256(raw).hexdigest()),
                             (3, {"status": "REJECTED", "reason": "BATCH_REPORT_RESULT_MISMATCH"}))
            inspect.assert_called_once()
        self.assertEqual(report.read_bytes(), raw)

    def test_batch_report_refuses_to_overwrite_or_escape_the_output_area(self):
        args = self.entry("runproof-config-save", "config-original", "a")
        existing = self.root / ".local" / "existing.json"
        existing.write_bytes(b"Keep the original")
        outside = self.root / ".local" / ".." / "outside.json"
        with patch.object(review_saved.config_save, "inspect", return_value={"status": "CONFIRMED_COMMITTED"}):
            for path, reason in ((existing, "BATCH_REPORT_OUTPUT_EXISTS"), (outside, "BATCH_REPORT_OUTPUT_SCOPE")):
                with self.subTest(path=path):
                    self.assertEqual(self.call(*args, "--save-report", str(path)), (3, {"status": "REJECTED", "reason": reason}))
        self.assertEqual(existing.read_bytes(), b"Keep the original")
        self.assertFalse(outside.exists())

    def test_pydantic_engine_binds_the_entire_batch_to_one_empty_tool_call(self):
        first = self.entry("runproof-config-save", "config-original", "a")
        second = self.entry("runproof-config-save", "config-no-readback", "b")
        confirmed = {"status": "CONFIRMED_COMMITTED", "next": "REVIEW_SAVED_EVIDENCE"}
        unknown = {"status": "NEEDS_REVIEW", "reason": "READBACK_UNAVAILABLE", "next": "MANUAL_REVIEW_NO_REPLAY"}

        def invoke_once(name, function, arguments, prompt):
            self.assertEqual((name, arguments), ("inspect_saved_batch", {}))
            self.assertTrue(prompt)
            return function()

        with (patch.object(review_batch, "call_fixed_tool", side_effect=invoke_once) as agent,
              patch.object(review_batch, "version", return_value="2.57.0"),
              patch.object(review_saved.config_save, "inspect", side_effect=[confirmed, unknown]) as inspect):
            code, result = self.call(*first, *second, "--engine", "pydantic-ai")
        agent.assert_called_once()
        self.assertEqual([call.args[2] for call in inspect.call_args_list], ["config-original", "config-no-readback"])
        self.assertEqual((code, result["engine"], result["sdk_version"], result["tool_calls"]), (2, "pydantic-ai", "2.57.0", 1))
        self.assertEqual(result["manual_review"], [{"tool": "inspect_config_save", "request_id": "config-no-readback"}])

    def test_pydantic_engine_refuses_bad_selection_before_calling_the_agent(self):
        _, file, _ = self.entry("runproof-config-save", "config-original", "a")
        with patch.object(review_batch, "call_fixed_tool") as agent:
            self.assertEqual(self.call("--entry", file, "0" * 64, "--engine", "pydantic-ai"),
                             (3, {"status": "REJECTED", "reason": "ENTRY_DIGEST_MISMATCH"}))
            agent.assert_not_called()

    def test_received_batch_uses_an_explicit_copy_of_the_original_evidence(self):
        _, entry, pin = self.entry("runproof-saved-request", "reference-original", "a")
        owner = Path(entry).parent
        received = self.root / ".local" / "Received evidence"
        received.mkdir()
        file = received / "entry.json"
        file.write_bytes(Path(entry).read_bytes())
        Path(entry).unlink()
        owner.rmdir()
        evidence = {"status": "SAVED_EFFECTS_CONFIRMED", "next": "REVIEW_SAVED_EVIDENCE"}
        report = received / "saved-review.json"
        arguments = ("--received-entry", str(file), pin, str(received))
        with patch.object(review_saved.saved_request, "inspect", return_value=evidence) as inspect:
            self.assertEqual(self.call("--entry", str(file), pin),
                             (3, {"status": "REJECTED", "reason": "TASK_OWNER_CWD_REQUIRED"}))
            inspect.assert_not_called()
            code, result = self.call(*arguments, "--save-report", str(report))
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(report.read_bytes())["selection"][0]["entry_sha256"], pin)
            self.assertEqual(result["cases"][0]["request_id"], "reference-original")
            self.assertEqual(inspect.call_args.args[0], received)

    def test_received_batch_rejects_outside_or_unavailable_copy_before_verification(self):
        _, entry, pin = self.entry("runproof-config-save", "config-original", "a")
        inside = self.root / ".local"
        outside = inside / ".." / "elsewhere"
        with patch.object(review_saved.config_save, "inspect") as inspect:
            for folder, reason in ((outside, "RECEIVED_DIRECTORY_SCOPE"),
                                   (inside / "absent", "RECEIVED_DIRECTORY_INVALID"),
                                   (Path(entry), "RECEIVED_DIRECTORY_INVALID")):
                with self.subTest(folder=folder):
                    self.assertEqual(self.call("--received-entry", entry, pin, str(folder)),
                                     (3, {"status": "REJECTED", "reason": reason}))
            inspect.assert_not_called()

    def test_langgraph_entry_returns_the_original_cases_with_manual_acknowledgement(self):
        args = self.entry("runproof-config-save", "config-without-readback", "a")
        evidence = {"status": "NEEDS_REVIEW", "reason": "READBACK_UNAVAILABLE", "next": "MANUAL_REVIEW_NO_REPLAY"}

        def graph(verify, confirm):
            checked = verify()
            with patch.object(review_batch, "acknowledge_manual", return_value=True):
                self.assertTrue(confirm({"action": "MANUAL_REVIEW_NO_REPLAY", "requests": checked["manual_review"]}))
            return checked | {"engine": "langgraph", "manual_interrupt": True, "handoff_acknowledged": True}

        with (patch.object(review_batch, "run_review", side_effect=graph) as runner,
              patch.object(review_saved.config_save, "inspect", return_value=evidence) as inspect):
            status, result = self.call(*args, "--engine", "langgraph", "--acknowledge-manual")
        runner.assert_called_once()
        inspect.assert_called_once()
        self.assertEqual(status, 2)
        self.assertEqual(result["manual_review"], [{"tool": "inspect_config_save", "request_id": "config-without-readback"}])
        self.assertEqual(result["cases"][0]["evidence"], evidence)

    def test_langgraph_entry_rejects_a_bad_registration_before_the_optional_engine(self):
        _, file, _ = self.entry("runproof-config-save", "config-original", "a")
        with patch.object(review_batch, "run_review") as runner:
            status, result = self.call("--entry", file, "0" * 64, "--engine", "langgraph")
        runner.assert_not_called()
        self.assertEqual((status, result), (3, {"status": "REJECTED", "reason": "ENTRY_DIGEST_MISMATCH"}))


    def test_handoff_recomputes_original_bytes_from_a_received_copy(self):
        args = self.entry("runproof-saved-request", "reference-original", "a")
        owner = Path(args[1]).parent
        original = b"saved investigation"
        (owner / "investigation.json").write_bytes(original)
        report = self.root / ".local" / "review.json"
        sent = self.root / ".local" / "sent"
        received = self.root / ".local" / "new recipient"
        evidence = {"status": "SAVED_EFFECTS_CONFIRMED", "next": "REVIEW_SAVED_EVIDENCE"}
        with (patch.object(review_saved.saved_request, "inspect", return_value=evidence) as inspect,
              patch.object(batch_handoff, "ROOT", self.root)):
            code, saved = self.call(*args, "--save-report", str(report))
            self.assertEqual(code, 0)
            code, handoff = self.call("create", str(sent), "--report", str(report), "--report-sha256",
                                      saved["report"]["sha256"], *args, main=batch_handoff.main)
            self.assertEqual(code, 0)
            copytree(sent, received)
            code, recomputed = self.call("verify", str(received), "--index-sha256", handoff["handoff"]["index_sha256"],
                                         main=batch_handoff.main)
        self.assertEqual((code, recomputed["handoff"]["status"]), (0, "VERIFIED_BY_RECOMPUTATION"))
        self.assertEqual(inspect.call_args.args[0], received / "case-01")
        self.assertEqual((received / "case-01" / "investigation.json").read_bytes(), original)
        self.assertEqual((received / "review.json").read_bytes(), report.read_bytes())
        self.assertEqual((owner / "investigation.json").read_bytes(), original)

    def test_handoff_detects_changed_original_bytes_before_any_verdict(self):
        args = self.entry("runproof-config-save", "config-original", "b")
        (Path(args[1]).parent / "intent.json").write_bytes(b"original intent")
        report = self.root / ".local" / "review.json"
        target = self.root / ".local" / "transfer"
        evidence = {"status": "CONFIRMED_COMMITTED", "next": "REVIEW_SAVED_EVIDENCE"}
        with (patch.object(review_saved.config_save, "inspect", return_value=evidence) as inspect,
              patch.object(batch_handoff, "ROOT", self.root)):
            _, produced = self.call(*args, "--save-report", str(report))
            status, sent = self.call("create", str(target), "--report", str(report), "--report-sha256",
                                     produced["report"]["sha256"], *args, main=batch_handoff.main)
            self.assertEqual(status, 0)
            (target / "case-01" / "intent.json").write_bytes(b"changed intent")
            inspect.reset_mock()
            status, rejected = self.call("verify", str(target), "--index-sha256", sent["handoff"]["index_sha256"],
                                         main=batch_handoff.main)
            self.assertEqual((status, rejected), (3, {"status": "REJECTED", "reason": "BATCH_HANDOFF_FILE_DIGEST_MISMATCH"}))
            inspect.assert_not_called()

    def test_prepare_mcp_from_received_directory_pins_the_copy_and_fails_closed(self):
        args = self.entry("runproof-saved-request", "reference-original", "a")
        sent = self.root / ".local" / "sent"
        received = self.root / ".local" / "new recipient"
        report = self.root / ".local" / "review.json"
        (Path(args[1]).parent / "investigation.json").write_bytes(b"original")
        evidence = {"status": "NEEDS_REVIEW", "reason": "READBACK_UNAVAILABLE", "next": "MANUAL_REVIEW_NO_REPLAY"}
        with (patch.object(review_saved.saved_request, "inspect", return_value=evidence) as inspect,
              patch.object(batch_handoff, "ROOT", self.root), patch.object(prepare_saved_batch, "ROOT", self.root)):
            _, saved = self.call(*args, "--save-report", str(report))
            code, handoff = self.call("create", str(sent), "--report", str(report), "--report-sha256",
                                      saved["report"]["sha256"], *args, main=batch_handoff.main)
            self.assertEqual(code, 2)
            copytree(sent, received)
            pin = handoff["handoff"]["index_sha256"]
            options = ("--handoff-directory", str(received), "--index-sha256", pin, "--scope", "test", "--save-entry")
            code, registration = self.call(*options, main=prepare_saved_batch.main)
            self.assertEqual(code, 0)
            self.assertEqual(registration["args"][3:], list(options[:4]))
            self.assertEqual(registration, json.loads((Path(registration["cwd"]) / "entry.json").read_bytes()))
            self.assertEqual(inspect.call_args.args[0], received / "case-01")
            parent = Path(registration["cwd"]).parent
            errors = StringIO()
            with redirect_stderr(errors):
                self.assertEqual(prepare_saved_batch.main((*options[:3], "0" * 64, *options[4:])), 3)
                with self.assertRaises(SystemExit) as conflict:
                    prepare_saved_batch.main((*options, *args))
            self.assertEqual(conflict.exception.code, 2)
            self.assertIn("BATCH_HANDOFF_INDEX_DIGEST_MISMATCH", errors.getvalue())
            self.assertEqual(list(parent.iterdir()), [Path(registration["cwd"])])

    def test_workswarm_import_keeps_the_owner_explicit_when_the_host_drops_cwd(self):
        received = self.root / ".local" / "received"
        received.mkdir(parents=True)
        pin = "a" * 64
        with (patch.object(prepare_saved_batch, "ROOT", self.root),
              patch.object(prepare_saved_batch, "verify") as verify, redirect_stderr(StringIO())):
            code, output = self.call("--handoff-directory", str(received), "--index-sha256", pin,
                                     "--format", "workswarm-json", "--scope", "desktop", "--save-entry",
                                     main=prepare_saved_batch.main)
        self.assertEqual(code, 0)
        verify.assert_called_once_with(received, pin)
        entry = output["mcpServers"]["runproof-saved-batch"]
        self.assertEqual(set(entry), {"command", "args", "env"})
        owner = Path(entry["env"]["HOME"])
        self.assertEqual(owner.parent, self.root / ".local" / "desktop" / "jiuwenswarm")
        self.assertEqual(entry["args"][3:], ["--handoff-directory", str(received), "--index-sha256", pin,
                                             "--owner-directory", str(owner)])
        saved_entry = json.loads((owner / "entry.json").read_bytes())
        self.assertEqual(saved_entry["cwd"], str(owner))
        self.assertEqual(saved_entry["args"], entry["args"][:-2])

    def test_saved_desktop_import_has_its_own_exact_pin_and_rolls_back_a_partial_save(self):
        received = self.root / ".local" / "received 中文"
        received.mkdir(parents=True)
        args = ("--handoff-directory", str(received), "--index-sha256", "b" * 64, "--scope", "desk",
                "--format", "workswarm-json")
        output = StringIO()
        with (patch.object(prepare_saved_batch, "ROOT", self.root), patch.object(prepare_saved_batch, "verify"),
              redirect_stderr(output)):
            self.assertEqual(self.call(*args, main=prepare_saved_batch.main)[0], 0)
            self.assertEqual(output.getvalue(), "")
            code, imported = self.call(*args, "--save-entry", main=prepare_saved_batch.main)
            self.assertEqual(code, 0)
            info = json.loads(output.getvalue())
            path = Path(info["connector"])
            raw = path.read_bytes()
            self.assertEqual((path.name, json.loads(raw), sha256(raw).hexdigest()),
                             ("workswarm.json", imported, info["sha256"]))
            owners = set(path.parent.parent.iterdir())
            previous = Path.open

            def fail_on_desktop(file, *a, **k):
                if file.name == "workswarm.json":
                    raise OSError("full")
                return previous(file, *a, **k)

            with patch.object(Path, "open", fail_on_desktop):
                self.assertEqual(prepare_saved_batch.main((*args, "--save-entry")), 3)
            self.assertEqual(set(path.parent.parent.iterdir()), owners)
            self.assertEqual(path.read_bytes(), raw)

    def desktop(self):
        root = self.root
        directory = root / ".local" / "received directory"
        directory.mkdir(parents=True)
        verify = self.enterContext(patch.object(prepare_saved_batch, "verify", return_value={
            "handoff": {"index_sha256": "a" * 64}, "manual_review": [{"request_id": "pending"}], "checked": 4}))
        self.enterContext(patch.object(prepare_saved_batch, "ROOT", root))
        options = ["--handoff-directory", str(directory), "--index-sha256", "a" * 64]
        info = StringIO()
        with redirect_stderr(info):
            self.call(*options, "--format", "workswarm-json", "--save-entry", main=prepare_saved_batch.main)
        saved = json.loads(info.getvalue())
        verify.reset_mock()
        return options, Path(saved["connector"]), saved["sha256"], verify

    def test_desktop_diagnoses_paths_without_creating_a_new_owner_or_launching_a_tool(self):
        options, path, pin, _ = self.desktop()
        owners = list(path.parent.parent.iterdir())

        def check():
            return self.call(*options, "--check-connector", str(path), pin.upper(), main=prepare_saved_batch.main)

        with patch("subprocess.Popen", side_effect=AssertionError("offline")):
            code, current = check()
            self.assertEqual((code, current["changes"], current["connection_tested"]), (2, [], False))
            moved = self.root / ".local/moved"
            Path(options[1]).rename(moved)
            options[1] = str(moved)
            code, result = check()
            self.assertEqual((code, result["changes"]), (3, ["RECEIVED_DIRECTORY_CHANGED"]))
            self.assertEqual(result["manual_review"], current["manual_review"])
            self.assertEqual(list(path.parent.parent.iterdir()), owners)
            (path.parent / ".env").touch()
            self.assertIn("OWNER_UNAVAILABLE", check()[1]["changes"])
            data = json.loads(path.read_bytes())
            server = data["mcpServers"]["runproof-saved-batch"]
            server["env"]["PYTHONPATH"] = "/previous/project"
            server["command"] = "/previous/python"
            path.write_bytes(json.dumps(data).encode())
            pin = sha256(path.read_bytes()).hexdigest()
            self.assertEqual(check()[1]["changes"],
                             ["INTERPRETER_CHANGED", "RECEIVED_DIRECTORY_CHANGED", "PROJECT_DIRECTORY_CHANGED"])

    def test_desktop_rejects_foreign_batches_and_extra_settings_before_readback(self):
        options, path, pin, verify = self.desktop()
        original = path.read_bytes()
        for digest, index, why in [("0" * 64, options[3], "CONNECTOR_DIGEST_MISMATCH"),
                                   (pin, "b" * 64, "CONNECTOR_BATCH_MISMATCH")]:
            with self.assertRaisesRegex(ValueError, why):
                prepare_saved_batch.inspect_connector(options[1], index, (path, digest))
        for key in ("args", "env", "mcpServers"):
            modified = json.loads(original)
            server = modified["mcpServers"]["runproof-saved-batch"]
            if key == "args":
                server["args"].append("--unexpected")
            else:
                (server["env"] if key == "env" else modified["mcpServers"])["extra"] = "unused"
            raw = json.dumps(modified).encode()
            path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "INVALID_WORKSWARM_CONNECTOR"):
                prepare_saved_batch.inspect_connector(options[1], options[3], (path, sha256(raw).hexdigest()))
        verify.assert_not_called()

    def test_rebind_preserves_old_desktop_json_and_carries_only_the_checked_batch_forward(self):
        options, old, pin, verify = self.desktop()
        data = json.loads(old.read_bytes())
        server = data["mcpServers"]["runproof-saved-batch"]
        server["command"] = "/previous/python"
        server["env"]["PYTHONPATH"] = "/previous/project"
        original = json.dumps(data).encode()
        old.write_bytes(original)
        pin = sha256(original).hexdigest()
        moved = self.root / ".local/moved"
        Path(options[1]).rename(moved)
        options[1] = str(moved)
        parent = old.parent.parent
        with redirect_stderr(StringIO()):
            for args, digest in ((options, "1" * 64), ([*options[:3], "b" * 64], pin)):
                self.assertEqual(prepare_saved_batch.main([*args, "--rebind-connector", str(old), digest]), 3)
            verify.assert_not_called()
            verify.side_effect = ValueError("BATCH_HANDOFF_FILE_DIGEST_MISMATCH")
            self.assertEqual(prepare_saved_batch.main([*options, "--rebind-connector", str(old), pin]), 3)
            self.assertEqual(list(parent.iterdir()), [old.parent])
        verify.side_effect = None
        code, result = self.call(*options, "--rebind-connector", str(old), pin, main=prepare_saved_batch.main)
        self.assertEqual((code, result["status"], result["previous_sha256"]), (2, "CONNECTOR_REBUILT", pin))
        self.assertEqual(old.read_bytes(), original)
        file = Path(result["connector"])
        self.assertNotEqual(file.parent, old.parent)
        self.assertEqual(sha256(file.read_bytes()).hexdigest(), result["sha256"])
        current = json.loads(file.read_bytes())["mcpServers"]["runproof-saved-batch"]
        self.assertEqual(current["command"], prepare_saved_batch.sys.executable)
        self.assertEqual(current["env"]["PYTHONPATH"], str(self.root))
        self.assertEqual(current["args"][4], str(moved))
        code, unchanged = self.call(*options, "--rebind-connector", str(file), result["sha256"],
                                    main=prepare_saved_batch.main)
        self.assertEqual((code, unchanged["status"], unchanged["connector"]), (2, "CONNECTOR_CURRENT", str(file)))
        self.assertEqual(len(list(parent.iterdir())), 2)

    def test_registration_does_not_create_its_owner_inside_received_evidence(self):
        received = self.root / ".local" / "received"
        received.mkdir(parents=True)
        with (patch.object(prepare_saved_batch, "ROOT", self.root), patch.object(prepare_saved_batch, "verify") as verify):
            for path in (received, received / "jiuwenswarm"):
                path.mkdir(exist_ok=True)
                with self.assertRaisesRegex(ValueError, "CONNECTOR_OUTPUT_OVERLAPS_INPUT"):
                    prepare_saved_batch.prepare_received_batch(path, "a" * 64, scope="received")
                self.assertEqual(list(path.iterdir()), [])
            verify.assert_not_called()
            sibling = received / "batch"
            sibling.mkdir()
            entry, _ = prepare_saved_batch.prepare_received_batch(sibling, "a" * 64, scope="received")
            self.assertEqual(Path(entry["cwd"]).parent, received / "jiuwenswarm")
            self.assertEqual(list(sibling.iterdir()), [])

    def test_verify_existing_desktop_connection_keeps_its_owner_and_rejects_stale_settings_before_launch(self):
        options, path, pin, verify = self.desktop()
        verify.return_value.update(status="MANUAL_REVIEW_REQUIRED", provider_requests=0)
        values = [options[1], *options[2:], "--connector", str(path), pin]
        exported = json.loads(path.read_bytes())["mcpServers"]["runproof-saved-batch"]
        with (patch.object(probe_saved_batch, "version", return_value="1.30.0"),
              patch.object(probe_saved_batch, "probe", AsyncMock(return_value=verify.return_value)) as run,
              patch.object(probe_saved_batch, "prepare_received_batch") as temporary):
            code, outcome = self.call(*values, main=probe_saved_batch.main)
            self.assertEqual((code, outcome["connector_sha256"]), (2, pin))
            run.assert_awaited_once_with(exported | {"cwd": str(self.root)})
            self.assertTrue(path.is_file() and (path.parent / "entry.json").is_file())
            changed = self.root / ".local/moved"
            Path(options[1]).rename(changed)
            for argv, reason in (([str(changed), *values[1:]], "CONNECTOR_STALE"),
                                 ([*values[:-1], "1" * 64], "CONNECTOR_DIGEST_MISMATCH")):
                self.assertEqual(self.call(*argv, main=probe_saved_batch.main),
                                 (3, {"status": "REJECTED", "reason": reason}))
            self.assertEqual(run.await_count, 1)
            temporary.assert_not_called()

    def test_reconnect_reopens_the_pinned_registration_and_evidence_without_falling_back_to_old_results(self):
        options, path, pin, verify = self.desktop()
        args = [options[1], *options[2:], "--connector", str(path), pin, "--reconnect"]
        result = verify.return_value
        result.update(status="MANUAL_REVIEW_REQUIRED", provider_requests=0)
        different = result | {"manual_review": []}
        with patch.object(probe_saved_batch, "version", return_value="1.30.0"):
            for replies, reason, count in [
                ([result, result], None, 2), ([TimeoutError()], "BATCH_MCP_PROBE_TIMEOUT", 0),
                ([result, OSError()], "BATCH_MCP_PROBE_UNAVAILABLE", 1),
                ([result, different], "BATCH_MCP_RESULT_MISMATCH", 1),
            ]:
                verify.reset_mock()
                with patch.object(probe_saved_batch, "probe", AsyncMock(side_effect=replies)) as call:
                    code, report = self.call(*args, main=probe_saved_batch.main)
                self.assertEqual((code, report.get("reason"), report["verified_connections"]),
                                 (3 if reason else 2, reason, count))
                self.assertEqual((verify.call_count, call.await_count), (len(replies), len(replies)))
                if reason:
                    self.assertNotIn("manual_review", report)
            verify.side_effect = [result, different]
            with patch.object(probe_saved_batch, "probe", AsyncMock(side_effect=[result, different])):
                self.assertEqual(self.call(*args, main=probe_saved_batch.main)[1]["reason"],
                                 "BATCH_MCP_RECONNECT_MISMATCH")
            verify.side_effect = None

            async def replaced(_):
                path.write_bytes(b"{}")
                return result

            with patch.object(probe_saved_batch, "probe", AsyncMock(side_effect=replaced)) as run:
                code, held = self.call(*args, main=probe_saved_batch.main)
                self.assertEqual((code, held["reason"], held["verified_connections"], run.await_count),
                                 (3, "CONNECTOR_DIGEST_MISMATCH", 1, 1))

    def test_connection_summary_distinguishes_local_checks_disconnect_and_manual_review(self):
        options, path, pin, verify = self.desktop()
        args = [*options, "--check-connector", str(path), pin]
        before = self.call(*args, main=prepare_saved_batch.main)
        messages = StringIO()
        with redirect_stderr(messages):
            self.assertEqual(self.call(*args, "--summary", "zh-CN", main=prepare_saved_batch.main), before)
        self.assertIn("尚未测试连接", messages.getvalue())
        self.assertIn("pending", messages.getvalue())
        verify.return_value.update(status="MANUAL_REVIEW_REQUIRED", provider_requests=0)
        messages = StringIO()
        with (redirect_stderr(messages), patch.object(probe_saved_batch, "version", return_value="1.30.0"),
              patch.object(probe_saved_batch, "probe", AsyncMock(side_effect=[verify.return_value, OSError()]))):
            status, report = self.call(options[1], *options[2:], "--connector", str(path), pin, "--reconnect",
                                       "--summary", "en-US", main=probe_saved_batch.main)
        self.assertEqual((status, report["verified_connections"]), (3, 1))
        self.assertIn("Reconnection failed", messages.getvalue())
        self.assertNotIn("pending", messages.getvalue())
        self.assertIn("Hold writes", messages.getvalue())

    def test_handoff_refuses_an_existing_directory_and_cleans_an_unverified_copy(self):
        args = self.entry("runproof-config-save", "config-original", "b")
        report = self.root / ".local" / "forged.json"
        report.write_bytes(b"{}\n")
        existing = self.root / ".local" / "existing"
        existing.mkdir()
        marker = existing / "keep"
        marker.write_bytes(b"keep")
        new = self.root / ".local" / "partial"
        evidence = {"status": "CONFIRMED_COMMITTED", "next": "REVIEW_SAVED_EVIDENCE"}
        with (patch.object(review_saved.config_save, "inspect", return_value=evidence),
              patch.object(batch_handoff, "ROOT", self.root)):
            for target, expected in ((existing, "BATCH_HANDOFF_OUTPUT_EXISTS"), (new, "BATCH_REPORT_RESULT_MISMATCH")):
                options = ["--report", str(report), "--report-sha256", sha256(report.read_bytes()).hexdigest(), *args]
                code, rejected = self.call("create", str(target), *options, main=batch_handoff.main)
                self.assertEqual((code, rejected), (3, {"status": "REJECTED", "reason": expected}))
        self.assertEqual(marker.read_bytes(), b"keep")
        self.assertFalse(new.exists())

    def test_batch_archive_round_trip_preserves_original_bytes_and_rejects_unlisted_paths(self):
        args = self.entry("runproof-saved-request", "reference-original", "a")
        (Path(args[1]).parent / "investigation.json").write_bytes(b"original bytes")
        local = self.root / ".local"
        source, archive, received, report = (local / name for name in ("sent", "transfer.zip", "received", "review.json"))
        evidence = {"status": "NEEDS_REVIEW", "reason": "READBACK_UNAVAILABLE", "next": "MANUAL_REVIEW_NO_REPLAY"}
        with (patch.object(review_saved.saved_request, "inspect", return_value=evidence) as inspect,
              patch.object(batch_handoff, "ROOT", self.root), patch.object(batch_archive, "ROOT", self.root)):
            _, saved = self.call(*args, "--save-report", str(report))
            handoff = batch_handoff.create(source, report, saved["report"]["sha256"], [tuple(args[1:])])
            pin = handoff["handoff"]["index_sha256"]
            packed = batch_archive.pack(source, pin, archive)
            self.assertEqual(packed["archive_sha256"], sha256(archive.read_bytes()).hexdigest())
            code, imported = self.call("unpack", str(received), "--archive", str(archive), "--index-sha256", pin,
                                       main=batch_archive.main)
            self.assertEqual((code, imported["handoff"]["status"]), (2, "VERIFIED_BY_RECOMPUTATION"))
            self.assertEqual(inspect.call_args.args[0], received / "case-01")
            for file in source.rglob("*"):
                if file.is_file():
                    self.assertEqual(file.read_bytes(), (received / file.relative_to(source)).read_bytes())
            with self.assertRaises(FileExistsError):
                batch_archive.unpack(archive, pin, received)
            with ZipFile(archive, "a") as zipped:
                zipped.writestr("../escape", b"refuse this")
            invalid = local / "invalid"
            with self.assertRaisesRegex(ValueError, "BATCH_ARCHIVE_MEMBERS_MISMATCH"):
                batch_archive.unpack(archive, pin, invalid)
            self.assertFalse(invalid.exists())
            self.assertFalse((local / "escape").exists())

    def test_compare_received_handoffs_tracks_source_fingerprints_and_rejects_changed_copy(self):
        args = self.entry("runproof-config-save", "config-original", "a")
        (Path(args[1]).parent / "snapshot.json").write_bytes(b"original bytes")
        report = self.root / ".local" / "review.json"
        before = self.root / ".local" / "before"
        after = self.root / ".local" / "after"
        evidence = {"status": "CONFIRMED_COMMITTED", "next": "REVIEW_SAVED_EVIDENCE",
                    "handoffVerification": "VERIFIED_ANCHORED", "intentSha256": "a" * 64}
        with (patch.object(review_saved.config_save, "inspect", return_value=evidence),
              patch.object(batch_handoff, "ROOT", self.root)):
            _, saved = self.call(*args, "--save-report", str(report))
            handoff = batch_handoff.create(before, report, saved["report"]["sha256"], [tuple(args[1:])])
            pin = handoff["handoff"]["index_sha256"]
            copytree(before, after)
            compare = ("--before-handoff", str(before), pin, "--after-handoff", str(after), pin)
            code, comparison = self.call(*compare, main=compare_saved_batches.main)
            self.assertEqual((code, comparison["cases"][0]["comparison"]), (0, "UNCHANGED"))
            self.assertEqual(comparison["cases"][0]["after"]["entry_sha256"], args[2])
            self.assertEqual(comparison["handoffs"]["after"]["index_sha256"], pin)
            for side, offset in (("before", 2), ("after", 5)):
                invalid = list(compare)
                invalid[offset] = "0" * 64
                code, rejected = self.call(*invalid, main=compare_saved_batches.main)
                self.assertEqual((code, rejected), (3, {
                    "status": "REJECTED", "reason": "BATCH_HANDOFF_INDEX_DIGEST_MISMATCH", "side": side,
                }))
            (after / "case-01" / "snapshot.json").write_bytes(b"changed")
            code, rejected = self.call(*compare, main=compare_saved_batches.main)
            self.assertEqual((code, rejected), (3, {
                "status": "REJECTED", "reason": "BATCH_HANDOFF_FILE_DIGEST_MISMATCH", "side": "after",
            }))

    def test_saved_comparison_recomputes_both_anchored_inputs_and_refuses_a_rehashed_edit(self):
        local = self.root / ".local"
        local.mkdir()
        output = local / "comparison.json"
        args = ("--before-handoff", str(local / "first"), "a" * 64,
                "--after-handoff", str(local / "later"), "b" * 64)
        identity = {"handoffVerification": "VERIFIED_ANCHORED", "intentSha256": "c" * 64}
        before = identity | {"status": "NEEDS_REVIEW", "next": "MANUAL_REVIEW_NO_REPLAY"}
        after = identity | {"status": "CONFIRMED_COMMITTED", "next": "REVIEW_SAVED_EVIDENCE"}

        def verified(directory, pin):
            evidence = before if directory.endswith("first") else after
            case = {"tool": "inspect_config_save", "request_id": "save.1", "evidence": evidence}
            handoff = {"status": "VERIFIED_BY_RECOMPUTATION", "index_sha256": pin, "report_sha256": "d" * 64}
            return {"cases": [case], "handoff": handoff}, {"cases": [{"entry.json": pin}]}

        with (patch.object(compare_saved_batches, "verify_with_index", side_effect=verified) as verify,
              patch.object(compare_saved_batches, "ROOT", self.root)):
            code, saved = self.call(*args, "--save-comparison", str(output), main=compare_saved_batches.main)
            raw = output.read_bytes()
            self.assertEqual((code, saved["report"]), (0, {"status": "SAVED", "sha256": sha256(raw).hexdigest()}))
            document = json.loads(raw)
            self.assertEqual(document["schema"], compare_saved_batches.SCHEMA)
            self.assertEqual(document["comparison"]["cases"][0]["comparison"], "CONFIRMED_AFTER_REVIEW")
            self.assertEqual(document["comparison"]["handoffs"]["after"]["index_sha256"], "b" * 64)
            check = (*args, "--verify-comparison", str(output), "--comparison-sha256")
            code, result = self.call(*check, saved["report"]["sha256"], main=compare_saved_batches.main)
            self.assertEqual((code, result["report"]["status"]), (0, "VERIFIED_BY_RECOMPUTATION"))
            self.assertEqual(verify.call_count, 4)
            output.write_bytes(raw.replace(b"CONFIRMED_AFTER_REVIEW", b"UNCHANGED"))
            code, rejected = self.call(*check, sha256(output.read_bytes()).hexdigest(), main=compare_saved_batches.main)
            self.assertEqual((code, rejected), (3, {"status": "REJECTED", "reason": "BATCH_COMPARISON_RESULT_MISMATCH"}))

    def test_receipt_progress_tracks_omissions_without_changing_the_comparison(self):
        first = {"tool": "inspect_config_save", "request_id": "same-request"}
        other = first | {"tool": "inspect_saved_request"}
        source = {"index_sha256": "a" * 64, "report_sha256": "b" * 64}
        review = {"handoff": source, "manual_review": [first, other]}
        raw = manual_receipt.receipt_bytes(review, [(first["tool"], first["request_id"])])
        path = self.root / "receipt.json"
        path.write_bytes(raw)
        pin = sha256(raw).hexdigest()
        old = {"evidence": {"status": "NEEDS_REVIEW"}}
        comparison = {"handoffs": {"before": source}, "cases": [
            first | {"before": old, "comparison": "CONFIRMED_AFTER_REVIEW", "requires_manual_review": False},
            other | {"before": old, "comparison": "REMOVED_FROM_SELECTION", "requires_manual_review": True},
        ]}
        untouched = json.dumps(comparison)
        progress = compare_saved_batches.receipt_progress(path, pin, comparison)
        self.assertEqual([row["recorded_in_receipt"] for row in progress["cases"]], [True, False])
        self.assertEqual(progress["pending_without_record"], 1)
        self.assertEqual(json.dumps(comparison), untouched)
        with self.assertRaisesRegex(ValueError, "DIGEST_MISMATCH"):
            compare_saved_batches.receipt_progress(path, "0" * 64, comparison)
        source["index_sha256"] = "c" * 64
        with self.assertRaisesRegex(ValueError, "MANUAL_RECEIPT_MISMATCH"):
            compare_saved_batches.receipt_progress(path, pin, comparison)

    def test_manual_receipt_is_bound_to_pending_original_requests_and_keeps_the_full_queue(self):
        pending = [{"tool": "inspect_config_save", "request_id": name} for name in ("one", "two")]
        review = {"manual_review": pending, "handoff": {"index_sha256": "a" * 64, "report_sha256": "b" * 64}}
        receipt = self.root / ".local" / "manual.json"
        receipt.parent.mkdir()
        source = receipt.parent / "handoff"
        base = (str(source), "--index-sha256", "a" * 64, "--receipt", str(receipt))
        with (patch.object(manual_receipt, "verify_handoff", return_value=review),
              patch.object(manual_receipt, "ROOT", self.root)):
            code, result = self.call("create", *base, "--request", "inspect_config_save", "two", main=manual_receipt.main)
            self.assertEqual((code, result["manual_review"]), (2, pending))
            self.assertEqual(result["receipt"]["requests"], pending[1:])
            pin = result["receipt"]["sha256"]
            code, result = self.call("verify", *base, "--receipt-sha256", pin, main=manual_receipt.main)
            self.assertEqual((code, result["receipt"]["status"]), (2, "VERIFIED"))
            changed = receipt.read_bytes().replace(b"MANUAL_REVIEW_NO_REPLAY", b"APPROVE")
            receipt.write_bytes(changed)
            code, denied = self.call("verify", *base, "--receipt-sha256", sha256(changed).hexdigest(),
                                     main=manual_receipt.main)
            self.assertEqual((code, denied), (3, {"status": "REJECTED", "reason": "MANUAL_RECEIPT_MISMATCH"}))
            with self.assertRaisesRegex(ValueError, "MANUAL_RECEIPT_REQUIRES_DISTINCT_PENDING_REQUESTS"):
                manual_receipt.receipt_bytes(review, [("inspect_config_save", "another")])

    def test_received_batch_workflow_checks_the_copy_before_calling_the_engine(self):
        args = self.entry("runproof-config-save", "config-original", "a")
        (Path(args[1]).parent / "intent.json").write_bytes(b"original bytes")
        report = self.root / ".local" / "review.json"
        handoff = self.root / ".local" / "received"
        copy = self.root / ".local" / "workflow-review.json"
        evidence = {"status": "NEEDS_REVIEW", "reason": "READBACK_UNAVAILABLE", "next": "MANUAL_REVIEW_NO_REPLAY"}
        with (patch.object(review_saved.config_save, "inspect", return_value=evidence) as inspect,
              patch.object(batch_handoff, "ROOT", self.root),
              patch.object(review_batch, "run_pydantic_batch", side_effect=lambda check: check()) as engine):
            _, saved = self.call(*args, "--save-report", str(report))
            packet = batch_handoff.create(handoff, report, saved["report"]["sha256"], [tuple(args[1:])])
            code, result = self.call("--handoff", str(handoff), packet["handoff"]["index_sha256"],
                                     "--engine", "pydantic-ai", "--save-report", str(copy))
            self.assertEqual((code, result["handoff"]["status"]), (2, "VERIFIED_BY_RECOMPUTATION"))
            self.assertEqual(copy.read_bytes(), report.read_bytes())
            self.assertEqual(inspect.call_args.args[0], handoff / "case-01")
            code, rejected = self.call("--handoff", str(handoff), "0" * 64, "--engine", "pydantic-ai")
            self.assertEqual((code, rejected), (3, {"status": "REJECTED", "reason": "BATCH_HANDOFF_INDEX_DIGEST_MISMATCH"}))
            engine.assert_called_once()

    def test_langgraph_publishes_a_manual_receipt_only_after_acknowledgement(self):
        path = self.root / ".local" / "retained.json"
        path.parent.mkdir()
        pending = [{"tool": "inspect_config_save", "request_id": "one"}]
        handoff = {"index_sha256": "a" * 64, "report_sha256": "b" * 64, "status": "VERIFIED_BY_RECOMPUTATION"}
        verified = review_batch.summarize([pending[0] | {"evidence": {"status": "NEEDS_REVIEW"}}]) | {"handoff": handoff}
        index = {"cases": [{"entry.json": "c" * 64}]}
        args = ("--handoff", str(path.parent / "received"), "a" * 64, "--engine", "langgraph",
                "--acknowledge-manual", "--save-manual-receipt", str(path))
        with (patch.object(manual_receipt, "ROOT", self.root),
              patch.object(batch_handoff, "verify_with_index", return_value=(verified, index)),
              patch.object(review_batch, "run_review") as engine):
            engine.side_effect = lambda verify, confirm: verify() | {"handoff_acknowledged": True}
            code, rejected = self.call(*args)
            self.assertEqual((code, rejected["reason"]), (3, "BATCH_ENGINE_RESULT_MISMATCH"))
            self.assertFalse(path.exists())
            engine.side_effect = lambda verify, confirm: verify() | {"handoff_acknowledged": False}
            code, untouched = self.call(*args)
            self.assertEqual(code, 2)
            self.assertNotIn("manual_receipt", untouched)
            self.assertFalse(path.exists())
            engine.side_effect = lambda verify, confirm: verify() | {"handoff_acknowledged": confirm(
                {"action": "MANUAL_REVIEW_NO_REPLAY", "requests": pending})}
            with patch.object(review_batch, "acknowledge_manual", return_value=True):
                code, recorded = self.call(*args)
            self.assertEqual((code, recorded["manual_review"]), (2, pending))
            self.assertEqual(recorded["manual_receipt"]["status"], "SAVED")
            manual_receipt.verify_receipt(path.read_bytes(), verified)

    def test_engine_cannot_remove_pending_cases_skip_verification_or_replay_it(self):
        args = self.entry("runproof-config-save", "missing", "b")
        path = self.root / ".local" / "wrong.json"

        def mutate(check):
            result = check()
            result["manual_review"].clear()
            return result

        for engine in (lambda check: {}, mutate, lambda check: check() | {"provider_requests": False},
                       lambda check: check() | check()):
            with (patch.object(review_saved.config_save, "inspect", return_value={"status": "NEEDS_REVIEW"}),
                  patch.object(review_batch, "run_pydantic_batch", side_effect=engine)):
                code, result = self.call(*args, "--engine", "pydantic-ai", "--save-report", str(path))
                self.assertEqual(code, 3)
                self.assertIn(result["reason"], ("BATCH_ENGINE_RESULT_MISMATCH", "BATCH_ENGINE_REPEATED"))
                self.assertFalse(path.exists())

    def test_mcp_batch_probe_has_distinct_missing_sdk_error_and_removes_probe_owner(self):
        owner = self.root / "isolated-probe"
        pin = "e" * 64
        source = self.root / ".local" / "received"
        args = (str(source), "--index-sha256", pin)
        with (patch.object(probe_saved_batch, "version", side_effect=probe_saved_batch.PackageNotFoundError("mcp")),
              patch.object(probe_saved_batch, "prepare_received_batch") as prepare):
            code, denied = self.call(*args, main=probe_saved_batch.main)
            self.assertEqual((code, denied), (3, {"status": "REJECTED", "reason": "BATCH_MCP_SDK_UNAVAILABLE"}))
            prepare.assert_not_called()
        owner.mkdir()
        reviewed = {"status": "MANUAL_REVIEW_REQUIRED", "checked": 1, "manual_review": [{"request_id": "save.9"}],
                    "handoff": {"index_sha256": pin}, "provider_requests": 0}
        with (patch.object(probe_saved_batch, "version", return_value="1.30.0"),
              patch.object(probe_saved_batch, "prepare_received_batch", return_value=({"cwd": str(owner)}, reviewed)),
              patch.object(probe_saved_batch, "probe", AsyncMock(return_value=reviewed)) as probe):
            code, checked = self.call(*args, main=probe_saved_batch.main)
        self.assertEqual((code, checked["mcp_version"], checked["checked"]), (2, "1.30.0", 1))
        probe.assert_awaited_once_with({"cwd": str(owner)})
        self.assertFalse(owner.exists())

    def test_mcp_text_and_structured_result_must_agree(self):
        from types import SimpleNamespace

        self.assertIsNone(probe_saved_batch.only_tool(SimpleNamespace(tools=["first"], nextCursor="more")))
        self.assertEqual(probe_saved_batch.only_tool(SimpleNamespace(tools=["only"], nextCursor=None)), "only")

        def reply(data, *texts):
            return probe_saved_batch.checked_reply(SimpleNamespace(isError=False, structuredContent=data,
                content=[SimpleNamespace(type="text", text=text) for text in texts]))

        data = {"manual_review": ["a"], "checked": 1}
        raw = json.dumps(data)
        for result in (reply(data), reply(None, raw), reply(data, raw)):
            self.assertEqual(result, data)
        for texts in (("{}",), (raw, raw), ("broken",), ('{"checked":true,"manual_review":["a"]}',),
                      ('{"checked":0,"checked":1,"manual_review":["a"]}',)):
            with self.assertRaises(ValueError):
                reply(data, *texts)

    def test_mcp_probe_refuses_a_reply_that_changes_the_independent_result(self):
        owner = self.root / "isolated-probe"
        pin = "e" * 64
        reviewed = {"status": "MANUAL_REVIEW_REQUIRED", "checked": 1, "manual_review": [{"request_id": "save.9"}],
                    "handoff": {"index_sha256": pin, "report_sha256": "f" * 64}, "provider_requests": 0}
        for reply in (
            reviewed | {"manual_review": []},
            reviewed | {"handoff": reviewed["handoff"] | {"report_sha256": "0" * 64}},
            reviewed | {"provider_requests": False},
        ):
            owner.mkdir()
            with (patch.object(probe_saved_batch, "version", return_value="1.30.0"),
                  patch.object(probe_saved_batch, "prepare_received_batch",
                               return_value=({"cwd": str(owner)}, reviewed)),
                  patch.object(probe_saved_batch, "probe", AsyncMock(return_value=reply))):
                code, rejected = self.call(str(self.root / "received"), "--index-sha256", pin, main=probe_saved_batch.main)
            self.assertEqual((code, rejected), (3, {"status": "REJECTED", "reason": "BATCH_MCP_RESULT_MISMATCH"}))
            self.assertFalse(owner.exists())


class CompareSavedBatchTests(unittest.TestCase):
    key = ("inspect_config_save", "original-request")

    def row(self, status, intent="a", reason=None):
        payload = {"status": status, "intentSha256": intent * 64, "handoffVerification": "VERIFIED_ANCHORED",
                   "next": "MANUAL_REVIEW_NO_REPLAY" if status == "NEEDS_REVIEW" else "REVIEW_SAVED_EVIDENCE"}
        if reason:
            payload["reason"] = reason
        return {"entry_sha256": "b" * 64, "evidence": payload}

    def test_investigate_selects_both_keys_and_preserves_other_holds(self):
        old, new = self.row("NEEDS_REVIEW"), self.row("CONFIRMED_COMMITTED")
        new["evidence"].update(beforeVersion="1", originalVersion="2", currentVersion="8")
        other = ("inspect_saved_request", self.key[1])
        missing = {"entry_sha256": "d" * 64, "evidence": {"status": "NEEDS_REVIEW", "saved_readback": []}}
        data = compare_saved_batches.compare({self.key: old, other: missing}, {self.key: new})
        raw = json.dumps(data)
        result = compare_saved_batches.investigate(data, self.key)
        self.assertEqual(result["batch_pending"], 1)
        row, = result["cases"]
        self.assertEqual(row["action"], "REVIEW_SAVED_EVIDENCE")
        self.assertEqual(row["timeline"][1]["originalVersion"], "2")
        self.assertEqual(row["timeline"][1]["currentVersion"], "8")
        omitted = compare_saved_batches.investigate(data, other)["cases"][0]
        self.assertEqual(omitted["timeline"][1], {"side": "after", "kind": "ABSENT"})
        self.assertEqual(omitted["action"], "MANUAL_REVIEW_NO_REPLAY")
        with self.assertRaisesRegex(ValueError, "REQUEST_NOT_IN_COMPARISON"):
            compare_saved_batches.investigate(data, (self.key[0], "original"))
        self.assertEqual(json.dumps(data), raw)

    def test_history_locates_conflicts_and_excludes_unrelated_or_unmatched_samples(self):
        def trace(before, after):
            comparison = compare_saved_batches.compare({self.key: before}, {self.key: after} if after else {})
            return compare_saved_batches.investigate(comparison)["cases"][0]

        committed = self.row("CONFIRMED_COMMITTED")
        rolled = self.row("CONFIRMED_ROLLED_BACK")
        row = trace(committed, rolled)
        self.assertEqual(row["needed"], "conflict")
        self.assertEqual([e["side"] for e in row["timeline"] if e.get("conflict")], ["before", "after"])
        different = trace(committed, self.row("CONFIRMED_ROLLED_BACK", intent="f"))
        self.assertEqual(different["needed"], "identity")
        self.assertFalse(any(e.get("conflict") for e in different["timeline"]))
        waiting = self.row("NEEDS_REVIEW", reason="CONTRADICTORY_EVIDENCE")
        waiting["evidence"].update(original=committed["evidence"], additional=rolled["evidence"], comparable=True)
        omitted = trace(waiting, None)
        self.assertEqual(omitted["needed"], "conflict")
        self.assertEqual([e["kind"] for e in omitted["timeline"] if e.get("conflict")], ["ORIGINAL", "SUPPLEMENT"])
        waiting["evidence"].update(reason="READBACK_UNAVAILABLE", comparable=False)
        rejected = trace(waiting, None)
        self.assertEqual(rejected["needed"], "readback")
        self.assertFalse(any(e.get("conflict") for e in rejected["timeline"]))

    def test_investigation_keeps_receipt_scope_separate_from_the_current_queue(self):
        keys = [(self.key[0], str(i)) for i in range(5)]
        waiting, done = self.row("NEEDS_REVIEW"), self.row("CONFIRMED_COMMITTED")
        old = dict.fromkeys(keys[:4], waiting)
        data = compare_saved_batches.compare(old, {keys[0]: done, keys[1]: waiting, keys[4]: waiting})
        no_receipt = compare_saved_batches.investigate(data)
        self.assertEqual(no_receipt["queue"]["unchecked_pending"], 3)
        progress = {"receipt_sha256": "f" * 64, "cases": [
            {"tool": key[0], "request_id": key[1], "recorded_in_receipt": True} for key in keys[:2]]}
        result = compare_saved_batches.investigate(data, progress=progress)
        self.assertEqual([row["receipt"] for row in result["cases"]],
                         ["RECORDED", "RECORDED", "UNLISTED", "UNLISTED", "NOT_APPLICABLE"])
        self.assertEqual(result["queue"], dict(recorded_pending=1, unlisted_pending=2, unchecked_pending=0,
                                              newly_pending=1, confirmed_after_review=1))
        single = compare_saved_batches.investigate(data, keys[0], progress)
        self.assertEqual((single["batch_pending"], single["queue"]), (4, result["queue"]))
        self.assertEqual(single["receipt_sha256"], "f" * 64)

    def test_sdk_cannot_skip_repeat_or_rewrite_an_investigation(self):
        history = {"cases": [{"action": "MANUAL_REVIEW_NO_REPLAY"}], "batch_pending": 1}
        def checked(read):
            with patch.object(request_history, "version", return_value="offline"), patch.object(
                    request_history, "call_fixed_tool", side_effect=lambda name, tool, args, prompt: read(tool)):
                return request_history.check_history_engine(history, "pydantic-ai", None)

        self.assertEqual(checked(lambda tool: tool())["tool_calls"], 1)
        for read in (lambda tool: history, lambda tool: tool() | {"batch_pending": 0},
                     lambda tool: tool() | {"cases": []}, lambda tool: (tool(), tool())[1]):
            with self.assertRaisesRegex(ValueError, "HISTORY_TOOL_"):
                checked(read)
        with patch.object(request_history, "run_readonly_workflow", side_effect=lambda read, project, path:
                          project(read() | {"batch_pending": 0}) |
                          {"sdk_version": "offline", "engine": "openjiuwen", "audit_dir": "fixture"}):
            with self.assertRaisesRegex(ValueError, "HISTORY_TOOL_RESULT_MISMATCH"):
                request_history.check_history_engine(history, "openjiuwen", None)
        self.assertEqual(history["batch_pending"], 1)

    def test_copyable_key_keeps_an_option_shaped_request_id_as_data(self):
        key = (self.key[0], "--")
        verified = ({key: self.row("NEEDS_REVIEW")}, {"status": "VERIFIED_BY_RECOMPUTATION"})
        args = ["--before-handoff", "before", "a" * 64, "--after-handoff", "after", "b" * 64, "--investigate-key"]
        with patch.object(compare_saved_batches, "_read_batch", return_value=verified):
            for name, expected in (("inspect_config_save:--", 2), ("inspect_saved_request:--", 3)):
                output = StringIO()
                with redirect_stdout(output):
                    self.assertEqual(compare_saved_batches.main(args + [name]), expected)
                data = json.loads(output.getvalue())
                if expected == 2:
                    self.assertEqual(data["investigation"]["cases"][0]["request_id"], "--")
                else:
                    self.assertEqual(data["reason"], "REQUEST_NOT_IN_COMPARISON")

    def test_comparison_confirms_the_same_original_request_after_added_evidence(self):
        before = self.row("NEEDS_REVIEW", reason="READBACK_UNAVAILABLE")
        after = self.row("CONFIRMED_COMMITTED")
        comparison = compare_saved_batches.compare({self.key: before}, {self.key: after})
        self.assertEqual(comparison["status"], "BATCH_COMPARISON_CHECKED")
        self.assertEqual(comparison["cases"], [{
            "tool": self.key[0], "request_id": self.key[1], "comparison": "CONFIRMED_AFTER_REVIEW",
            "before": before, "after": after, "requires_manual_review": False,
        }])

    def test_comparison_holds_conflicts_even_when_the_latest_entry_is_confirmed(self):
        after = self.row("CONFIRMED_COMMITTED")
        examples = [
            (self.row("CONFIRMED_COMMITTED", intent="c"), "ORIGINAL_IDENTITY_MISMATCH"),
            (self.row("CONFIRMED_ROLLED_BACK"), "CONTRADICTORY_EVIDENCE"),
            (self.row("NEEDS_REVIEW", reason="CONTRADICTORY_EVIDENCE"), "CONTRADICTORY_EVIDENCE"),
            ({"entry_sha256": "c" * 64, "evidence": {"status": "REJECTED"}}, "ORIGINAL_IDENTITY_UNAVAILABLE"),
        ]
        for before, reason in examples:
            with self.subTest(reason=reason):
                comparison = compare_saved_batches.compare({self.key: before}, {self.key: after})
                self.assertEqual(comparison["manual_review"], [{"tool": self.key[0], "request_id": self.key[1], "reason": reason}])
                self.assertEqual(comparison["cases"][0]["before"], before)
                self.assertEqual(comparison["cases"][0]["after"], after)

    def test_supplement_cannot_hide_a_conflicting_original_in_either_batch(self):
        committed = self.row("CONFIRMED_COMMITTED")
        rolled = self.row("CONFIRMED_ROLLED_BACK")
        waiting = self.row("NEEDS_REVIEW")
        waiting["evidence"].update(original=rolled["evidence"], comparable=True,
                                   additional={"status": "NEEDS_REVIEW"})
        for pair in ((waiting, committed), (committed, waiting)):
            result = compare_saved_batches.compare({self.key: pair[0]}, {self.key: pair[1]})
            self.assertEqual(result["manual_review"][0]["reason"], "CONTRADICTORY_EVIDENCE")
        waiting["evidence"].update(original=committed["evidence"], comparable=False, additional={"status": "REJECTED"})
        result = compare_saved_batches.compare({self.key: waiting}, {self.key: committed})
        self.assertEqual(result["cases"][0]["comparison"], "CONFIRMED_AFTER_REVIEW")
        self.assertFalse(result["manual_review"])

    def test_comparison_retains_an_unresolved_request_omitted_from_the_new_selection(self):
        old = self.row("NEEDS_REVIEW", reason="READBACK_UNAVAILABLE")
        added = "inspect_config_save", "a-different-request"
        comparison = compare_saved_batches.compare({self.key: old}, {added: self.row("CONFIRMED_COMMITTED")})
        self.assertEqual([case["comparison"] for case in comparison["cases"]], ["REMOVED_FROM_SELECTION", "ADDED_TO_SELECTION"])
        self.assertEqual(comparison["manual_review"], [{
            "tool": self.key[0], "request_id": self.key[1], "reason": "REMOVED_FROM_SELECTION",
        }])
