"""Causal and admission controls for the offline competition Agent."""
from contextlib import closing, redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from runtime.runproof_runtime.effectwitness import (
    competition_agent_archive, competition_agent_investigate, competition_agent_source_match as source_match,
    product_local_session,
)
from runtime.runproof_runtime.effectwitness import competition_agent_verify_file as file_verifier
from runtime.runproof_runtime.effectwitness.competition_agent import AgentPolicy, MODE, tool_intent
from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct, ControllerGate, observation, sources
from runtime.runproof_runtime.effectwitness.competition_agent_verify import verify
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest, strict
from runtime.runproof_runtime.effectwitness.product_local_ports import OpsPort, OrderPort


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.sandbox = tempfile.TemporaryDirectory(dir=os.environ.get("RPF114_TEST_ROOT"))
        self.addCleanup(self.sandbox.cleanup)
        self.root = Path(self.sandbox.name)
        self.scope = patch.object(product_local_session, "ROOT", self.root)
        self.scope.start()
        self.addCleanup(self.scope.stop)
        self.owner = self.root / "owner"
        AgentProduct.initialize(self.owner)

    def run_session(self, **kwargs):
        with AgentProduct(self.owner, **kwargs).open() as app:
            data = app.create({"mode": MODE, "request_id": "reference-test"})
            return data, app.lookup("id", data["session_id"])[1]

    def receipts(self, session, domain):
        db = self.owner / session["session_id"] / (domain + ".sqlite")
        if not db.exists():
            return 0
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as connection:
            connection.execute("PRAGMA query_only=ON")
            return connection.execute("SELECT count(*) FROM receipts").fetchone()[0]

    def run_file_verifier(self, path, *options, hint=None):
        result = subprocess.run([sys.executable, "-B", "-m", file_verifier.__name__, str(path), *options],
                                capture_output=True, env=dict(os.environ, PYTHONIOENCODING="ascii"), timeout=15)
        if hint is None:
            self.assertEqual(result.stderr, b"")
        else:
            self.assertIn(hint, result.stderr.decode("utf-8"))
        return result.returncode, result.stdout.decode("utf-8")

    def test_feedback_is_causal_and_witness_is_anchored(self):
        data, raw = self.run_session()
        self.assertEqual(data["status"], "COMPLETED")
        self.assertEqual(data["provider_reservations"], 0)
        self.assertEqual([self.receipts(data, d) for d in ("order", "ops")], [1, 1])
        self.assertEqual(data["rounds"][0]["after"]["order"]["refunded_minor"], 2500)
        self.assertEqual(data["rounds"][1]["after"]["config"]["release"], "release-v2")
        intents = [item["data"]["intent"] for item in data["events"] if item["kind"] == "AGENT_INTENT"]
        self.assertEqual([intent["candidate_id"] for intent in intents], ["order", "ops"])
        self.assertEqual(intents[1]["input_feedback_sha256"], data["rounds"][0]["feedback"]["sha256"])
        self.assertEqual(verify(raw, sha256(raw).hexdigest())["status"], "VERIFIED_ANCHORED")
        with self.assertRaises(ValueError):
            verify(raw, "0" * 64)
        changed = strict(raw)
        changed["session"]["events"][1]["origin"] = "forged"
        raw_changed = canonical(changed)
        with self.assertRaises(ValueError):
            verify(raw_changed, sha256(raw_changed).hexdigest())
        with AgentProduct(self.owner).open() as reopened:
            self.assertEqual(reopened.capability()["remaining"], 0)
            self.assertEqual(reopened.create({"mode": MODE, "request_id": "reference-test"}), data)
            with self.assertRaises(product_local_session.Conflict):
                reopened.create({"mode": MODE, "request_id": "different-request"})

    def test_witness_distinguishes_source_digest_and_chain_errors(self):
        _, raw = self.run_session()
        different = strict(raw)
        different["session"]["source"]["competition_agent_verify.py"] = "0" * 64
        other_source = canonical(different)
        with self.assertRaisesRegex(ValueError, "^WITNESS_SOURCE_MISMATCH$"):
            verify(other_source, sha256(other_source).hexdigest())
        with self.assertRaisesRegex(ValueError, "^WITNESS_DIGEST$"):
            verify(other_source, sha256(raw).hexdigest())

        missing_event = strict(raw)
        del missing_event["session"]["events"][1]
        same_source = canonical(missing_event)
        with self.assertRaisesRegex(ValueError, "^WITNESS_CHAIN$"):
            verify(same_source, sha256(same_source).hexdigest())

    def test_file_verifier_preserves_witness_and_distinguishes_unreadable_input(self):
        _, raw = self.run_session()
        witness = self.root / "witness.json"
        witness.write_bytes(raw)
        anchor = sha256(raw).hexdigest()
        invalid = self.root / "broken.json"
        invalid.write_bytes(b"{")
        oversized = self.root / "oversized.json"
        oversized.write_bytes(b" " * (file_verifier.MAX_WITNESS + 1))
        unreadable = {"status": "INVALID_INPUT", "reason": "ARTIFACT_UNREADABLE"}
        digest_error = {"status": "REJECTED", "reason": "WITNESS_DIGEST"}
        cases = (
            (self.root / "missing.json", None, 3, unreadable),
            (self.root / "missing.json", anchor, 3, unreadable),
            (self.root, None, 3, unreadable),
            (invalid, None, 3, {"status": "REJECTED", "reason": "INVALID_ARTIFACT"}),
            (oversized, None, 3, digest_error),
            (invalid, anchor, 3, digest_error),
            (witness, None, 0, verify(raw)),
            (witness, anchor, 0, verify(raw, anchor)),
            (witness, "0" * 64, 3, digest_error),
        )
        for path, expected_hash, code, expected in cases:
            with self.subTest(path=path.name, anchor=expected_hash):
                args = [sys.executable, "-B", "-m", file_verifier.__name__, str(path)]
                if expected_hash is not None:
                    args.extend(["--expected-sha256", expected_hash])
                result = subprocess.run(args, capture_output=True, timeout=15)
                self.assertEqual(result.stderr, b"")
                self.assertEqual(len(result.stdout.splitlines()), 1)
                self.assertEqual((result.returncode, strict(result.stdout)), (code, expected))

        for path, expected, hint in ((self.root / "missing.json", unreadable, "read permissions"),
                                     (oversized, digest_error, "size limit")):
            with self.subTest(path=path.name):
                code, output = self.run_file_verifier(path, "--summary", "en-US", hint=hint)
                self.assertEqual((code, json.loads(output)), (3, expected))

    def test_file_verifier_binds_witness_to_the_completed_investigation(self):
        session, raw_witness = self.run_session()
        with AgentProduct(self.owner).open(readonly=True) as app:
            raw_report = canonical(app.investigate(session))
        other = self.root / "other owner"
        AgentProduct.initialize(other)
        with AgentProduct(other).open() as app:
            record = app.create({"mode": MODE, "request_id": session["request_id"]})
            raw_other = app.lookup("id", record["session_id"])[1]
        report, witness, unrelated = (self.root / name for name in ("report.json", "witness.json", "different.json"))
        inputs = {report: raw_report, witness: raw_witness, unrelated: raw_other}
        for path, raw in inputs.items():
            path.write_bytes(raw)
        before = {path: path.stat().st_mtime_ns for path in inputs}
        report_anchor = sha256(raw_report).hexdigest()
        witness_anchor = sha256(raw_witness).hexdigest()
        code, output = self.run_file_verifier(report, "--expected-sha256", report_anchor, "--witness", str(witness))
        self.assertEqual((code, json.loads(output)), (0, {
            "status": "WITNESS_MATCHED", "investigation": verify(raw_report, report_anchor), "witness": verify(raw_witness),
        }))
        code, output = self.run_file_verifier(report, "--witness", str(witness), "--witness-sha256", witness_anchor,
                                              "--summary", "zh-CN")
        self.assertEqual(code, 0)
        self.assertIn("已核验本会话的原执行凭证 [WITNESS_MATCHED]", output)
        self.assertIn("原 Agent Witness · 文件内容通过核验，字节与指定 SHA-256 一致 [VERIFIED_ANCHORED]", output)
        self.assertNotIn("任务完成需复核原执行凭证", output)
        for companion, anchor, detail in (
            (unrelated, sha256(raw_other).hexdigest(), {"reason": "WITNESS_PAIR_MISMATCH"}),
            (witness, report_anchor, {"reason": "WITNESS_DIGEST", "report": "original_witness"}),
            (report, report_anchor, {"reason": "ORIGINAL_WITNESS_REQUIRED", "report": "original_witness"}),
        ):
            with self.subTest(companion=companion, reason=detail["reason"]):
                code, output = self.run_file_verifier(report, "--witness", str(companion), "--witness-sha256", anchor)
                self.assertEqual((code, json.loads(output)), (3, {"status": "REJECTED"} | detail))
        self.assertEqual({path: path.read_bytes() for path in inputs}, inputs)
        self.assertEqual({path: path.stat().st_mtime_ns for path in inputs}, before)

    def test_file_handoff_summary_keeps_verified_identity_when_the_pair_is_rejected(self):
        session, raw_witness = self.run_session()
        with AgentProduct(self.owner).open(readonly=True) as app:
            raw_report = canonical(app.investigate(session))
        other = self.root / "other owner"
        AgentProduct.initialize(other)
        with AgentProduct(other).open() as app:
            unrelated = app.create({"mode": MODE, "request_id": session["request_id"]})
            raw_other = app.lookup("id", unrelated["session_id"])[1]
        report, witness, different = (self.root / name for name in ("investigation.json", "witness.json", "other.json"))
        inputs = {report: raw_report, witness: raw_witness, different: raw_other}
        for path, raw in inputs.items():
            path.write_bytes(raw)
        source_times = {path: path.stat().st_mtime_ns for path in inputs}
        first_digest, second_digest, other_digest = (sha256(raw).hexdigest() for raw in inputs.values())

        def verify_pair(companion, anchor, *, first=first_digest, locale="zh-CN"):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = file_verifier.main([str(report), "--expected-sha256", first,
                                           "--witness", str(companion), "--witness-sha256", anchor, "--summary", locale])
            self.assertEqual(code, 3)
            self.assertEqual(len(out.getvalue().splitlines()), 1)
            self.assertNotIn("WITNESS_MATCHED", err.getvalue())
            return json.loads(out.getvalue()), err.getvalue()

        failure, summary = verify_pair(self.root / "missing witness.json", second_digest)
        self.assertEqual(failure, {"status": "INVALID_INPUT", "reason": "ARTIFACT_UNREADABLE", "report": "original_witness"})
        self.assertIn("本机此路径未找到文件", summary)
        self.assertIn(f"调查报告 SHA-256 {first_digest} · 会话编号 {session['session_id']}", summary)
        self.assertIn("原 Agent Witness · 未通过本次核验", summary)
        self.assertNotIn(second_digest, summary)

        failure, summary = verify_pair(different, second_digest)
        self.assertEqual(failure, {"status": "REJECTED", "reason": "WITNESS_DIGEST", "report": "original_witness"})
        self.assertIn(first_digest, summary)
        for unverified in (second_digest, other_digest, unrelated["session_id"]):
            self.assertNotIn(unverified, summary)

        failure, summary = verify_pair(different, other_digest, locale="en-US")
        self.assertEqual(failure, {"status": "REJECTED", "reason": "WITNESS_PAIR_MISMATCH"})
        self.assertIn("Handoff verification is incomplete", summary)
        self.assertIn(f"Investigation report SHA-256 {first_digest} · Session {session['session_id']}", summary)
        self.assertIn(f"Original Agent Witness SHA-256 {other_digest} · Session {unrelated['session_id']}", summary)

        opened = []
        open_path = Path.open

        def observe(path, *args, **kwargs):
            opened.append(path)
            return open_path(path, *args, **kwargs)

        with patch.object(Path, "open", new=observe):
            failure, summary = verify_pair(witness, second_digest, first="0" * 64)
        self.assertEqual(failure, {"status": "REJECTED", "reason": "WITNESS_DIGEST", "report": "investigation"})
        self.assertEqual(opened, [report])
        self.assertIn("原 Agent Witness · 本次尚未核验", summary)
        for unverified in (first_digest, second_digest, session["session_id"]):
            self.assertNotIn(unverified, summary)
        self.assertEqual({path: path.read_bytes() for path in inputs}, inputs)
        self.assertEqual({path: path.stat().st_mtime_ns for path in inputs}, source_times)

    def test_file_summary_guides_manual_review_when_config_readback_is_unavailable(self):
        write_once = OpsPort.write_once

        def lose_reply(port):
            write_once(port)
            raise OSError("synthetic response loss after commit")

        with patch.object(OpsPort, "write_once", autospec=True, side_effect=lose_reply):
            record, _ = self.run_session()
        self.assertEqual(record["status"], "RECONCILE_REQUIRED")
        self.assertEqual([self.receipts(record, domain) for domain in ("order", "ops")], [1, 1])
        database = self.owner / record["session_id"] / "ops.sqlite"
        retained = self.root / "retained-config.sqlite"
        database.rename(retained)
        try:
            database.write_bytes(b"synthetic unavailable configuration database")
            with AgentProduct(self.owner).open(readonly=True) as reader:
                raw = canonical(reader.investigate(record))
        finally:
            retained.replace(database)
        saved = self.root / "saved mixed report.json"
        saved.write_bytes(raw)
        anchor = sha256(raw).hexdigest()
        code, output = self.run_file_verifier(saved, "--expected-sha256", anchor, "--summary", "zh-CN")
        self.assertEqual(code, 0)
        for line in ("VERIFIED_ANCHORED", "订单退款 · 效果已确认 [COMMITTED]",
                     "运维配置 · 效果暂无法确认 [UNCONFIRMED]", "无法读取目标数据库 [TARGET_UNREADABLE]",
                     "任务完成尚未证实 [NOT_ESTABLISHED]", "MANUAL_REVIEW_NO_REPLAY", "暂停再次写入"):
            self.assertIn(line, output)
        code, machine_output = self.run_file_verifier(saved, "--expected-sha256", anchor)
        self.assertEqual((code, json.loads(machine_output)), (0, verify(raw, anchor)))
        code, default_rejected = self.run_file_verifier(saved, "--expected-sha256", "0" * 64)
        self.assertEqual(code, 3)
        code, rejected = self.run_file_verifier(saved, "--expected-sha256", "0" * 64, "--summary", "zh-CN",
                                                hint="选回对应文件")
        self.assertEqual(rejected, default_rejected)
        self.assertEqual((code, json.loads(rejected)), (3, {"status": "REJECTED", "reason": "WITNESS_DIGEST"}))
        self.assertEqual(saved.read_bytes(), raw)

    def test_file_summary_separates_investigation_from_execution_witness(self):
        record, raw_witness = self.run_session()
        self.assertEqual(record["status"], "COMPLETED")
        with AgentProduct(self.owner).open(readonly=True) as reader:
            raw_report = canonical(reader.investigate(record))
        saved_report = self.root / "completed investigation.json"
        saved_witness = self.root / "original witness.json"
        saved_report.write_bytes(raw_report)
        saved_witness.write_bytes(raw_witness)

        code, report = self.run_file_verifier(saved_report, "--summary", "en-US")
        self.assertEqual(code, 0)
        self.assertIn("CONTENT_CHECKED_LOCAL", report)
        self.assertIn("original file's full SHA-256 from a trusted handoff record", report)
        self.assertIn("--expected-sha256", report)
        self.assertIn("Order refund · Effect confirmed [COMMITTED]", report)
        self.assertIn("Configuration · Effect confirmed [COMMITTED]", report)
        for domain, proposal, decision, write in (("order", 3, 4, 5), ("ops", 11, 12, 13)):
            lines = report.splitlines()
            index = next(i for i, line in enumerate(lines) if line.endswith(record["session_id"] + "-" + domain))
            self.assertEqual(lines[index + 1],
                             f"  Original session events · Agent proposal #{proposal} · Controller decision "
                             f"#{decision} [APPROVED] · Write intent #{write}")
        self.assertIn("REQUIRES_SUCCESS_WITNESS", report)
        self.assertIn("VERIFY_ORIGINAL_WITNESS", report)
        self.assertNotIn("Pause further writes", report)

        code, witness = self.run_file_verifier(saved_witness, "--summary", "en-US")
        self.assertEqual(code, 0)
        self.assertIn("original file's full SHA-256 from a trusted handoff record", witness)
        self.assertIn("completion recorded during execution", witness)
        self.assertIn("For current business effects, run a new read-only investigation", witness)
        self.assertNotIn("COMMITTED", witness)
        self.assertNotIn("Original session events", witness)
        self.assertNotIn("Business effects recorded in the saved investigation", witness)

        code, anchored = self.run_file_verifier(saved_report, "--summary", "zh-CN",
                                                "--expected-sha256", sha256(raw_report).hexdigest())
        self.assertEqual(code, 0)
        self.assertIn("VERIFIED_ANCHORED", anchored)
        self.assertNotIn("请原交接人", anchored)

    def test_witness_summary_finds_both_operations_without_prior_ids(self):
        _, raw = self.run_session()
        witness = self.root / "original witness.json"
        witness.write_bytes(raw)
        modified = witness.stat().st_mtime_ns
        session = json.loads(raw)["session"]
        pin = sha256(raw).hexdigest()
        for locale, header, readback, receipt_label in (
            ("zh-CN", "执行时的记录，未查询当前业务状态", "执行时读回", "收据编号"),
            ("en-US", "Execution records only. Current business state was not queried.", "Execution readback", "Receipt IDs"),
        ):
            for anchor in ((), ("--expected-sha256", pin)):
                args = ("--summary", locale, *anchor)
                code, summary = self.run_file_verifier(witness, *args)
                self.assertEqual(code, 0)
                self.assertIn("VERIFIED_ANCHORED" if anchor else "CONTENT_CHECKED_LOCAL", summary)
                self.assertIn("NOT_ESTABLISHED", summary)
                self.assertIn(header, summary)
                self.assertEqual(summary.count(readback), 2)
                self.assertIn("--operation", summary)
                self.assertIn("--receipt", summary)
                self.assertNotIn("COMMITTED", summary)
                lines = summary.splitlines()
                for contract, row in zip(session["candidates"], session["rounds"], strict=True):
                    operation = contract["effect"]["operation_id"]
                    receipt = row["after"]["receipts"][0]["receipt_id"]
                    index, = [i for i, line in enumerate(lines) if line.endswith(" " + operation)]
                    snapshot = lines[index + 1]
                    self.assertTrue(snapshot.startswith("  " + readback))
                    self.assertNotIn(receipt, summary)
                    if anchor:
                        found = lines[index].rsplit(" ", 1)[1]
                        code, detail = self.run_file_verifier(witness, *args, "--operation", found)
                        self.assertEqual(code, 0)
                        self.assertNotIn(header, detail)
                        line, = [s for s in detail.splitlines() if s.startswith(snapshot + " · " + receipt_label)]
                        discovered = json.loads(line.split(receipt_label + " ")[1])
                        self.assertEqual(discovered, receipt)
                        code, reverse = self.run_file_verifier(witness, *args, "--receipt", discovered)
                        self.assertEqual(code, 0)
                        self.assertIn(lines[index], reverse.splitlines())
                        self.assertIn(line, reverse.splitlines())
        self.assertEqual((witness.read_bytes(), witness.stat().st_mtime_ns), (raw, modified))

    def test_witness_rejects_malformed_source_as_invalid_artifact(self):
        _, raw = self.run_session()
        for declared in (None, [], {}, {"agent.py": None}, {"agent.py": "f" * 63}, {"agent.py": "g" * 64}):
            with self.subTest(declared=declared):
                artifact = strict(raw)
                if declared is None:
                    del artifact["session"]["source"]
                else:
                    artifact["session"]["source"] = declared
                with self.assertRaisesRegex(ValueError, "^INVALID_ARTIFACT$"):
                    verify(canonical(artifact))

    def test_missing_feedback_stops_before_ops(self):
        data, raw = self.run_session(feedback_view=lambda _: None)
        self.assertEqual(data["status"], "STOPPED")
        self.assertEqual([self.receipts(data, d) for d in ("order", "ops")], [1, 0])
        self.assertIsNone(raw)
        self.assertEqual(data["events"][-1]["data"]["reason"], "MUST_STOP")

    def test_wrong_feedback_hash_stops_before_ops(self):
        data, _ = self.run_session(feedback_view=lambda x: x | {"sha256": "0" * 64})
        self.assertEqual(data["status"], "STOPPED")
        self.assertEqual(self.receipts(data, "ops"), 0)

    def test_extra_args_are_refused_before_write(self):
        class Invalid(AgentPolicy):
            def propose(self, obs):
                result = super().propose(obs)
                result["arguments"]["unexpected"] = True
                return result
        data, _ = self.run_session(policy=Invalid())
        self.assertEqual([self.receipts(data, d) for d in ("order", "ops")], [0, 0])
        self.assertEqual(data["events"][-1]["data"]["reason"], "INTENT_REJECTED")

    def test_unknown_gate_blocks_order_replay(self):
        data, _ = self.run_session(feedback_view=lambda _: None)
        observed = observation(data, 1, None)
        order = tool_intent(data["candidates"][0], 1, digest(observed))
        gate = ControllerGate()
        self.assertEqual(gate.admit(order, observed, None, data["candidates"]), "APPROVED")
        gate.unknown = True
        self.assertEqual(gate.admit(order, observed, None, data["candidates"]), "UNKNOWN_PENDING")
        self.assertEqual(self.receipts(data, "order"), 1)

    def test_policy_stop_save_failure_uses_host_reconciliation(self):
        save = AgentProduct.save
        attempted_stops = []

        def fail_stop(app, record, witness=None):
            tail = record["events"][-1]
            if tail["kind"] == "EXECUTION_STOPPED" and tail["data"]["reason"] == "POLICY_EXCEPTION":
                attempted_stops.append(tail)
                self.assertEqual(record["status"], "STOPPED")
                raise OSError("injected ledger save failure")
            return save(app, record, witness)

        with (patch.object(AgentPolicy, "propose", side_effect=RuntimeError("injected policy error")),
              patch.object(AgentProduct, "save", fail_stop)):
            data, witness = self.run_session()
        self.assertEqual(len(attempted_stops), 1)
        self.assertIsNone(witness)
        self.assertEqual(data["status"], "RECONCILE_REQUIRED")
        self.assertEqual([e["data"] for e in data["events"] if e["kind"] == "EXECUTION_STOPPED"],
                         [{"reason": "READBACK_REQUIRED_NO_REPLAY"}])
        self.assertEqual([self.receipts(data, d) for d in ("order", "ops")], [0, 0])
        with AgentProduct(self.owner).open(readonly=True) as app:
            saved, _ = app.lookup("request", "reference-test")
            self.assertEqual(saved, data)
            self.assertEqual(verify(canonical(app.investigate(saved)))["status"], "CONTENT_CHECKED_LOCAL")

    def test_host_runtime_error_after_write_intent_is_not_a_policy_exception(self):
        with patch.object(OrderPort, "write_once", side_effect=RuntimeError("injected host error")):
            with self.assertRaisesRegex(RuntimeError, "^injected host error$"):
                self.run_session()
        with AgentProduct(self.owner).open(readonly=True) as app:
            record, witness = app.lookup("request", "reference-test")
            self.assertEqual((record["status"], record["events"][-1]["kind"]), ("RUNNING", "WRITE_INTENT"))
            self.assertIsNone(witness)
            self.assertEqual(verify(canonical(app.investigate(record)))["status"], "CONTENT_CHECKED_LOCAL")


    def archived_runtime(self):
        project = Path(__file__).resolve().parents[1]
        repo = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=project,
                                       encoding="utf-8", timeout=10).rstrip("\r\n")
        old_commit = "8065f220aa1505465dfbff477e070a99867e1acd"
        archive = self.root / "old runtime.zip"
        snapshot = self.root / "old source"
        subprocess.run(
            ["git", "--no-lazy-fetch", "--no-replace-objects", "--no-optional-locks", "--literal-pathspecs",
             "archive", "--format=zip", f"--output={archive}", old_commit, "--",
             "runtime/__init__.py", "runtime/runproof_runtime"],
            cwd=repo, check=True, capture_output=True, timeout=30,
        )
        with ZipFile(archive) as source_archive:
            source_archive.extractall(snapshot)
        return project, old_commit, snapshot

    def test_old_investigation_matches_local_git_and_verifies_from_archived_source(self):
        project, old_commit, snapshot = self.archived_runtime()
        legacy_verifier = "runtime.runproof_runtime.effectwitness.competition_agent_verify"
        self.assertFalse((snapshot / "runtime/runproof_runtime/effectwitness/competition_agent_verify_file.py").exists())
        python = [sys.executable, "-E", "-S", "-B"]
        generate_report = """
from pathlib import Path
import sys
from unittest.mock import patch
from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.competition_agent import MODE
from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical

owner = Path(sys.argv[1])
with (patch.object(product_local_session, "ROOT", owner.parent),
      patch("socket.socket", side_effect=AssertionError("offline fixture opened a socket"))):
    AgentProduct.initialize(owner)
    with AgentProduct(owner).open() as agent:
        session = agent.create({"mode": MODE, "request_id": "old-report"})
        assert session["status"] == "COMPLETED"
        sys.stdout.buffer.write(canonical(agent.investigate(session)))
"""
        prepared = subprocess.run(
            [*python, "-c", generate_report, str(self.root / "archived owner")],
            cwd=snapshot, check=True, capture_output=True, timeout=35,
        )
        saved = self.root / "saved old report.json"
        saved.write_bytes(prepared.stdout)
        file_stat = saved.stat().st_mtime_ns
        anchor = sha256(prepared.stdout).hexdigest()
        session_id = strict(prepared.stdout)["session"]["session_id"]
        current_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=project, timeout=10).decode("ascii").strip()

        def run_module(module, *args, cwd=project, hint=None):
            process = subprocess.run(
                [*python, "-m", module, str(saved), *args],
                cwd=cwd, capture_output=True, timeout=35,
            )
            if hint is not None:
                self.assertIn(hint, process.stderr.decode("utf-8"))
            return process.returncode, strict(process.stdout)

        self.assertEqual(run_module(file_verifier.__name__, "--expected-sha256", anchor),
                         (3, {"status": "REJECTED", "reason": "INVESTIGATION_SOURCE_MISMATCH"}))
        self.assertEqual(run_module(file_verifier.__name__, "--expected-sha256", anchor, "--summary", "zh-CN",
                                    hint="从本地 Git 候选定位源码"),
                         (3, {"status": "REJECTED", "reason": "INVESTIGATION_SOURCE_MISMATCH"}))
        code, match = run_module(source_match.__name__, current_commit, old_commit)
        self.assertEqual((code, match["kind"], match["status"], match["matches"]), (0, "SOURCE_MATCH_ONLY", "MATCH", [old_commit]))
        self.assertEqual([item["sha"] for item in match["non_matches"]], [current_commit])
        code, verified = run_module(legacy_verifier, "--expected-sha256", anchor, cwd=snapshot)
        self.assertEqual((code, verified["status"], verified["sha256"], verified["session_id"], verified["issuer"]),
                         (0, "VERIFIED_ANCHORED", anchor, session_id, "NOT_ESTABLISHED"))
        self.assertEqual(run_module(legacy_verifier, "--expected-sha256", "0" * 64, cwd=snapshot),
                         (3, {"status": "REJECTED", "reason": "WITNESS_DIGEST"}))
        self.assertEqual(run_module(file_verifier.__name__, "--source-commit", old_commit, "--expected-sha256", anchor),
                         (0, verified))
        self.assertEqual(run_module(file_verifier.__name__, "--source-commit", current_commit),
                         (3, {"status": "REJECTED", "reason": "SOURCE_COMMIT_MISMATCH"}))
        self.assertEqual(run_module(file_verifier.__name__, "--source-commit", "0" * 40),
                         (3, {"status": "REJECTED", "reason": "SOURCE_COMMIT_UNAVAILABLE"}))
        for locale, words in (("en-US", "Completion requires checking the original execution witness"),
                              ("zh-CN", "任务完成需复核原执行凭证")):
            summary = subprocess.run(
                [*python, "-m", file_verifier.__name__, str(saved), "--source-commit", old_commit, "--summary", locale],
                cwd=project, capture_output=True, timeout=35,
            )
            self.assertEqual((summary.returncode, summary.stderr), (0, b""))
            self.assertIn(words, summary.stdout.decode("utf-8"))
            self.assertIn("[COMMITTED]", summary.stdout.decode("utf-8"))
        self.assertEqual((saved.read_bytes(), saved.stat().st_mtime_ns), (prepared.stdout, file_stat))

    def test_ledger_source_match_and_historical_investigation_without_witness(self):
        project, old_commit, snapshot = self.archived_runtime()
        owner_root = competition_agent_archive.OWNER_ROOT
        owner_root.mkdir(parents=True, exist_ok=True)
        fixture = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="history-", dir=owner_root)))
        current = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=project, timeout=10).decode("ascii").strip()
        request = "--Case_Historical"
        python = [sys.executable, "-E", "-S", "-B"]
        prepare = """
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from unittest.mock import patch
from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.competition_agent import AgentPolicy, MODE
from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical

class StopAfterRefund(AgentPolicy):
    def propose(self, observation):
        return super().propose(observation) if observation["step"] == 1 else None

owner = Path(sys.argv[1])
product_local_session.ROOT = owner.parent
policy = StopAfterRefund() if sys.argv[2] == "STOPPED" else AgentPolicy()
with patch("socket.socket", side_effect=AssertionError("fixture must stay offline")):
    AgentProduct.initialize(owner)
    with AgentProduct(owner, policy=policy).open() as agent:
        record = agent.create({"mode": MODE, "request_id": sys.argv[3]})
        assert record["status"] == sys.argv[2] and record["provider_reservations"] == 0
        expected = canonical(agent.investigate(record))
        if record["status"] == "COMPLETED":
            (owner.parent / "received witness.json").write_bytes(agent.lookup("id", record["session_id"])[1])
    with closing(sqlite3.connect(owner / "ledger.sqlite")) as db, db:
        db.execute("UPDATE sessions SET witness=NULL WHERE id=?", (record["session_id"],))
    sys.stdout.buffer.write(expected)
"""

        def run(module, *args, cwd=project):
            return subprocess.run([*python, "-m", module, *args],
                                  cwd=cwd, capture_output=True, timeout=55)

        for status, effects, next_step in (
            ("STOPPED", ["COMMITTED", "UNCONFIRMED"], "MANUAL_REVIEW_NO_REPLAY"),
            ("COMPLETED", ["COMMITTED", "COMMITTED"], "VERIFY_ORIGINAL_WITNESS"),
        ):
            with self.subTest(status=status):
                owner = fixture / (status.lower() + " owner")
                expected = subprocess.check_output([*python, "-c", prepare, str(owner), status, request],
                                                   cwd=snapshot, timeout=35)
                record = strict(expected)["session"]
                arguments = ("--owner", str(owner), f"--request={request}", "--expected-owner-id", record["owner_id"])
                before = {p: (sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
                          for p in owner.rglob("*") if p.is_file()}
                match = run(source_match.__name__, *arguments, current, old_commit)
                matched = strict(match.stdout)
                self.assertEqual((match.returncode, matched["status"], matched["matches"]), (0, "MATCH", [old_commit]))
                self.assertEqual(matched["session"], {key: record[key] for key in ("owner_id", "request_id", "session_id")})
                for commit, reason in ((current, "SOURCE_COMMIT_MISMATCH"), ("0" * 40, "SOURCE_COMMIT_UNAVAILABLE")):
                    rejected = run(competition_agent_investigate.__name__, *arguments, "--source-commit", commit)
                    self.assertEqual((rejected.returncode, rejected.stdout, json.loads(rejected.stderr)["reason"]),
                                     (3, b"", reason))
                results = run(competition_agent_investigate.__name__, *arguments, "--source-commit", old_commit)
                self.assertEqual((results.returncode, results.stdout, results.stderr), (0, expected, b""))
                saved = self.root / (status + " investigation.json")
                saved.write_bytes(results.stdout)
                proof = run("runtime.runproof_runtime.effectwitness.competition_agent_verify", str(saved), cwd=snapshot)
                verified = strict(proof.stdout)
                self.assertEqual((proof.returncode, verified["status"]), (0, "CONTENT_CHECKED_LOCAL"))
                self.assertEqual([item["effect"] for item in verified["assessment"]["domains"]], effects)
                self.assertEqual(verified["assessment"]["next"], next_step)
                if status == "COMPLETED":
                    witness = fixture / "received witness.json"
                    raw = witness.read_bytes()
                    saved_time = witness.stat().st_mtime_ns
                    options = ("--from-witness", str(witness), "--expected-sha256", sha256(raw).hexdigest(),
                               "--source-commit", old_commit)
                    received = run(competition_agent_investigate.__name__, "--owner", str(owner), *options)
                    self.assertEqual((received.returncode, received.stdout, received.stderr), (0, expected, b""))
                    wrong = run(competition_agent_investigate.__name__, "--owner", str(fixture / "stopped owner"), *options)
                    self.assertEqual((wrong.returncode, wrong.stdout, json.loads(wrong.stderr)["reason"]),
                                     (3, b"", "WITNESS_OWNER_MISMATCH"))
                    self.assertEqual((witness.read_bytes(), witness.stat().st_mtime_ns), (raw, saved_time))
                self.assertEqual({p: (sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
                                  for p in owner.rglob("*") if p.is_file()}, before)

    def test_historical_investigation_from_report_binds_owner_and_retained_event_prefix(self):
        project, old_commit, snapshot = self.archived_runtime()
        owner_root = competition_agent_archive.OWNER_ROOT
        owner_root.mkdir(parents=True, exist_ok=True)
        fixture = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="report-history-", dir=owner_root)))
        python = [sys.executable, "-E", "-S", "-B"]
        prepare = """
from pathlib import Path
import shutil
import sys
from unittest.mock import patch
from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.competition_agent import AgentPolicy, MODE
from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical

class InterruptedFixture(BaseException):
    pass

fixture = Path(sys.argv[1])
product_local_session.ROOT = fixture
owner = fixture / "original owner"
request = "rpf238-retained-prefix"
emit = AgentProduct.emit

def interrupt(self, record, kind, origin, data):
    emit(self, record, kind, origin, data)
    if kind == "VERIFIED_FEEDBACK":
        raise InterruptedFixture

def saved_readback(path):
    with AgentProduct(owner).open(readonly=True) as app:
        record, witness = app.lookup("request", request)
        assert witness is None and record["provider_reservations"] == 0
        path.write_bytes(canonical(app.investigate(record)))

with patch("socket.socket", side_effect=AssertionError("offline fixture opened a socket")):
    AgentProduct.initialize(owner)
    try:
        with AgentProduct(owner).open() as writer, patch.object(AgentProduct, "emit", interrupt):
            writer.create({"mode": MODE, "request_id": request})
    except InterruptedFixture:
        pass
    else:
        raise AssertionError("the fixture did not stop")
    saved_readback(fixture / "earlier report.json")
    shutil.copytree(owner, fixture / "stale" / owner.name)
    with patch.object(AgentPolicy, "propose", side_effect=AssertionError("opening the stopped data must not replay")):
        with AgentProduct(owner).open():
            pass
    saved_readback(fixture / "later report.json")
    AgentProduct.initialize(fixture / "other owner")
"""
        subprocess.run([*python, "-c", prepare, str(fixture)], cwd=snapshot, check=True, capture_output=True, timeout=35)
        earlier = fixture / "earlier report.json"
        later = fixture / "later report.json"
        owner = fixture / "original owner"
        old_session = strict(earlier.read_bytes())["session"]
        new_session = strict(later.read_bytes())["session"]
        self.assertEqual(old_session["status"], "RUNNING")
        self.assertEqual(new_session["status"], "RECONCILE_REQUIRED")
        self.assertEqual(new_session["events"][:-1], old_session["events"])
        before = {p: (sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
                  for p in fixture.rglob("*") if p.is_file()}

        def refresh(directory, original, anchor):
            return subprocess.run(
                [*python, "-m", competition_agent_investigate.__name__, "--owner", str(directory),
                 "--from-report", str(original), "--expected-sha256", anchor, "--source-commit", old_commit],
                cwd=project, capture_output=True, timeout=55,
            )

        anchor = before[earlier][0]
        accepted = refresh(owner, earlier, anchor)
        self.assertEqual((accepted.returncode, accepted.stdout, accepted.stderr), (0, later.read_bytes(), b""))
        for directory, original, digest_value, reason in (
            (fixture / "stale" / owner.name, later, before[later][0], "REPORT_SESSION_MISMATCH"),
            (fixture / "other owner", earlier, anchor, "REPORT_OWNER_MISMATCH"),
            (fixture / "absent owner", earlier, "0" * 64, "WITNESS_DIGEST"),
        ):
            with self.subTest(reason=reason):
                rejected = refresh(directory, original, digest_value)
                self.assertEqual((rejected.returncode, rejected.stdout, json.loads(rejected.stderr)["reason"]),
                                 (3, b"", reason))
        self.assertEqual({p: (sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
                          for p in fixture.rglob("*") if p.is_file()}, before)

    def test_ledger_source_match_rejects_another_directory_before_git_and_only_selects_from_ledger(self):
        record, _ = self.run_session()
        args = ["--owner", str(self.owner), "--session", record["session_id"], "--expected-owner-id"]
        actual_connect = sqlite3.connect
        connection_traces = []

        def connect(database, **options):
            db = actual_connect(database, **options)
            self.assertEqual((database, options), ((self.owner / "ledger.sqlite").as_uri() + "?mode=ro", {"uri": True}))
            trace = []
            connection_traces.append(trace)
            db.set_trace_callback(trace.append)
            return db

        with (patch.object(sqlite3, "connect", side_effect=connect),
              patch.object(AgentProduct, "investigate", side_effect=AssertionError("business readback")),
              patch.object(source_match, "commit_source", return_value=record["source"]) as compare):
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(source_match.main([*args, "0" * 32, "1" * 40]), 3)
                self.assertEqual(json.loads(output.getvalue())["reason"], "OWNER_ID_MISMATCH")
            compare.assert_not_called()
            self.assertFalse(any("SELECT payload FROM sessions WHERE" in sql for sql in connection_traces[0]))
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(source_match.main([*args, record["owner_id"], "1" * 40]), 0)
                self.assertEqual(json.loads(output.getvalue())["status"], "MATCH")
            compare.assert_called_once_with("1" * 40)
        self.assertEqual(len(connection_traces), 2)
        for trace in connection_traces:
            self.assertEqual(trace[:2], ["PRAGMA query_only=ON", "BEGIN"])
            self.assertTrue(all(sql.startswith("SELECT ") for sql in trace[2:]))


class FileReadTests(unittest.TestCase):
    def test_file_verifier_separates_bounded_read_failure_from_internal_error(self):
        path = Path("input.json")
        raw = b"input bytes"
        anchor = "1" * 64
        for read_fails in (True, False):
            with (self.subTest(read_fails=read_fails), patch.object(Path, "open", autospec=True) as opened,
                  patch.object(file_verifier, "verify", side_effect=OSError("private source path")) as verify_bytes,
                  redirect_stdout(StringIO()) as output):
                read = opened.return_value.__enter__.return_value.read
                if read_fails:
                    read.side_effect = OSError("private input path")
                else:
                    read.return_value = raw
                code = file_verifier.main([str(path), "--expected-sha256", anchor])
                opened.assert_called_once_with(path, "rb")
                read.assert_called_once_with(file_verifier.MAX_WITNESS + 1)
                if read_fails:
                    verify_bytes.assert_not_called()
                    expected = {"status": "INVALID_INPUT", "reason": "ARTIFACT_UNREADABLE"}
                else:
                    verify_bytes.assert_called_once_with(raw, anchor)
                    expected = {"status": "REJECTED", "reason": "INVALID_ARTIFACT"}
                self.assertEqual((code, json.loads(output.getvalue())), (3, expected))


class SourceMatchTests(unittest.TestCase):
    def setUp(self):
        project = Path(__file__).resolve().parents[1]
        fixture_dir = project / ".local" / "rpf-143"
        fixture_dir.mkdir(parents=True, exist_ok=True)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="git-", dir=fixture_dir)))
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.artifact = self.root / "witness.json"
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, PYTHONPATH=str(project))
        self.git("init", "--quiet", "--object-format=sha1", "--template=")
        self.git("config", "core.autocrlf", "false")
        self.assertEqual(source_match.SOURCE_PATHS.keys(), sources().keys())
        self.declared = {}
        for name, relative in source_match.SOURCE_PATHS.items():
            contents = f"fixture bytes for {name}\n".encode("ascii")
            path = self.repo / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents.replace(b"\n", b"\r\n"))
            self.declared[name] = sha256(contents).hexdigest()
        self.full = self.commit("complete source")
        self.write_artifact(self.declared)

    def git(self, *args, input_bytes=None):
        return subprocess.run(
            ["git", "-c", "user.name=RPF-143 fixture", "-c", "user.email=fixture@example.invalid", *args],
            cwd=self.repo, input=input_bytes, capture_output=True, env=self.env, check=True, timeout=15,
        ).stdout

    def commit(self, message):
        self.git("add", "--", ".")
        self.git("commit", "--quiet", "-m", message)
        return self.git("rev-parse", "HEAD").strip().decode("ascii")

    def write_artifact(self, source, schema=source_match.WITNESS_SCHEMA):
        self.artifact.write_bytes(canonical({"schema": schema, "session": {"source": source}}))

    def run_match(self, *candidates, hint=None):
        trace = self.root / f"{uuid4().hex}.trace"
        result = subprocess.run(
            [sys.executable, "-B", "-m", source_match.__name__, str(self.artifact), *candidates],
            cwd=self.repo, env=self.env | {"GIT_TRACE2_EVENT": str(trace), "PYTHONIOENCODING": "ascii"},
            capture_output=True, timeout=30,
        )
        if hint is None:
            self.assertEqual(result.stderr, b"")
        else:
            self.assertIn(hint, result.stderr.decode("utf-8"))
        data = strict(result.stdout)
        self.assertEqual(data["kind"], "SOURCE_MATCH_ONLY")
        events = [json.loads(line) for line in trace.read_bytes().splitlines()] if trace.is_file() else []
        self.assertFalse(any(entry["event"] == "child_start" for entry in events))
        commands = {entry["name"] for entry in events if entry["event"] == "cmd_name"}
        if data["status"] == "INVALID_INPUT":
            self.assertFalse(commands)
        else:
            self.assertEqual(commands - {"cat-file", "ls-tree"}, set())
            self.assertIn("cat-file", commands)
            self.assertTrue(all("--no-lazy-fetch" in entry["argv"] for entry in events if entry["event"] == "start"))
        return result.returncode, data

    def tree_inventory(self):
        return {path.relative_to(self.repo): (sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
                for path in self.repo.rglob("*") if path.is_file()}

    def test_source_match_reports_multiple_commits_and_normalizes_git_blob_bytes(self):
        (self.repo / "notes.txt").write_text("docs-only change\n", encoding="ascii")
        same = self.commit("same source")
        path = source_match.SOURCE_PATHS["product_local_gateway.py"]
        self.assertTrue(self.git("cat-file", "blob", f"{self.full}:{path}").endswith(b"\r\n"))
        (self.repo / path).write_bytes(b"different source\n")
        different = self.commit("one fingerprint differs")
        (self.repo / path).write_bytes(b"staged change\n")
        self.git("add", "--", path)
        (self.repo / path).write_bytes(b"unstaged change\n")
        inventory = self.tree_inventory()

        for schema in (source_match.WITNESS_SCHEMA, source_match.INVESTIGATION_SCHEMA):
            with self.subTest(schema=schema):
                self.write_artifact(self.declared, schema)
                original = (self.artifact.read_bytes(), self.artifact.stat().st_mtime_ns)
                code, result = self.run_match(self.full.upper(), same, different, self.full)
                self.assertEqual((code, result["status"]), (0, "MULTIPLE_MATCHES"))
                self.assertEqual(result["matches"], [self.full, same])
                self.assertEqual(result["non_matches"], [{"sha": different, "different_files": ["product_local_gateway.py"]}])
                self.assertEqual(result["unavailable"], [])
                self.assertEqual((self.artifact.read_bytes(), self.artifact.stat().st_mtime_ns), original)
        code, result = self.run_match(self.full, "--summary", "zh-CN")
        self.assertEqual((code, result["status"], result["matches"]), (0, "MATCH", [self.full]))
        self.assertEqual(self.run_match("--summary", "zh-CN", self.full), (code, result))
        self.assertEqual(self.tree_inventory(), inventory)

    def test_source_match_distinguishes_no_match_from_unavailable_local_objects(self):
        self.write_artifact(self.declared | {"models.py": "0" * 64})
        code, result = self.run_match(self.full)
        self.assertEqual((code, result["status"], result["matches"]), (1, "NO_MATCH", []))
        self.assertEqual(result["non_matches"], [{"sha": self.full, "different_files": ["models.py"]}])
        self.assertEqual(self.run_match(self.full, "--summary", "zh-CN", hint="本批候选均未匹配"), (code, result))

        path = source_match.SOURCE_PATHS["models.py"]
        existing_blob = self.git("rev-parse", f"{self.full}:{path}").strip().decode("ascii")
        absent_blob = self.git("hash-object", "--stdin", input_bytes=b"this blob is never stored").strip().decode("ascii")
        self.git("update-index", "--cacheinfo", f"100644,{absent_blob},{path}")
        tree = self.git("write-tree", "--missing-ok").strip().decode("ascii")
        missing_blob_commit = self.git("commit-tree", tree, "-m", "missing local blob").strip().decode("ascii")
        self.git("update-index", "--force-remove", "--", path)
        tree = self.git("write-tree").strip().decode("ascii")
        incomplete_layout = self.git("commit-tree", tree, "-m", "unsupported source layout").strip().decode("ascii")
        self.git("config", "remote.fixture.promisor", "true")
        self.git("config", "remote.fixture.url", str(self.root / "unavailable-remote"))
        before = self.tree_inventory()
        code, result = self.run_match(self.full, "0" * 40, missing_blob_commit, existing_blob, incomplete_layout)
        self.assertEqual((code, result["status"], result["matches"]), (4, "INCOMPLETE", []))
        self.assertEqual(result["non_matches"], [{"sha": self.full, "different_files": ["models.py"]}])
        self.assertEqual(result["unavailable"], [
            {"sha": "0" * 40, "reason": "COMMIT_UNAVAILABLE"},
            {"sha": missing_blob_commit, "reason": "BLOB_UNAVAILABLE"},
            {"sha": existing_blob, "reason": "UNSUPPORTED_OBJECT_TYPE"},
            {"sha": incomplete_layout, "reason": "UNSUPPORTED_SOURCE_LAYOUT"},
        ])
        self.write_artifact(self.declared)
        code, result = self.run_match(self.full, missing_blob_commit)
        self.assertEqual((code, result["status"], result["matches"]), (4, "INCOMPLETE", [self.full]))
        self.assertEqual(
            self.run_match(self.full, missing_blob_commit, "--summary", "en-US", hint="Check the matches and unavailable lists."),
            (code, result),
        )
        self.assertEqual(self.tree_inventory(), before)

    def test_source_match_rejects_incomplete_and_invalid_inputs_before_git(self):
        partial = {key: value for key, value in self.declared.items() if key != "models.py"}
        inputs = (
            (canonical({"schema": source_match.WITNESS_SCHEMA, "session": {"source": partial}}), "INVALID_SOURCE_LAYOUT"),
            (canonical({"schema": source_match.WITNESS_SCHEMA, "session": {
                "source": partial | {"../models.py": self.declared["models.py"]},
            }}), "INVALID_SOURCE_LAYOUT"),
            (canonical({"schema": source_match.INVESTIGATION_SCHEMA, "session": {
                "source": self.declared | {"models.py": "invalid"},
            }}), "INVALID_SOURCE_FINGERPRINT"),
            (b'{"schema":"rpf100-product-witness-v1"}', "UNSUPPORTED_SCHEMA"),
            (b'{"schema":"duplicate","schema":"duplicate"}', "INVALID_ARTIFACT"),
            (b" " * (source_match.MAX_WITNESS + 1), "ARTIFACT_SIZE"),
        )
        for raw, reason in inputs:
            with self.subTest(reason=reason):
                self.artifact.write_bytes(raw)
                self.assertEqual(self.run_match(self.full), (3, {
                    "kind": "SOURCE_MATCH_ONLY", "status": "INVALID_INPUT", "reason": reason,
                }))
        self.write_artifact(self.declared)
        for alias in ("HEAD", self.full[:12], self.full + "^{commit}"):
            with self.subTest(alias=alias):
                self.assertEqual(self.run_match(self.full, alias), (3, {
                    "kind": "SOURCE_MATCH_ONLY", "status": "INVALID_INPUT", "reason": "INVALID_CANDIDATE_SHA",
                }))
