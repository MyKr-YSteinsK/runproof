"""Validate request replay, ledger failures and owner separation with synthetic ledgers."""
from contextlib import closing, contextmanager, nullcontext, redirect_stdout
from email.message import Message
from hashlib import sha256
from http.client import HTTPConnection, RemoteDisconnected
from io import StringIO
import json
import os
from pathlib import Path
from shutil import copytree
from socket import SHUT_WR, create_connection
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest
from unittest.mock import patch

from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.competition_agent import AgentPolicy, MODE, tool_intent
from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct, ControllerGate, append, observation
from runtime.runproof_runtime.effectwitness.competition_agent_verify import verify
from runtime.runproof_runtime.effectwitness.competition_agent_verify_file import main as verify_file
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest
from runtime.runproof_runtime.effectwitness.product_local_gateway import ORIGIN, PREFIX, server_for
from runtime.runproof_runtime.effectwitness.product_local_ports import OpsPort, OrderPort
from runtime.runproof_runtime.effectwitness.product_local_session import Conflict


def file_facts(root, *, omit=()):
    return {path.relative_to(root): (path.read_bytes(), path.stat().st_mtime_ns)
            for path in root.rglob("*") if path not in omit and path.is_file()}


class RequestReplayTests(unittest.TestCase):
    gateway_token = "a" * 64

    def setUp(self):
        scratch = self.enterContext(TemporaryDirectory(prefix="request-replay-"))
        self.owner_root = Path(scratch).resolve() / "owners"
        self.enterContext(patch.object(product_local_session, "ROOT", self.owner_root))
        self.owner = self.owner_root / "original-owner"
        AgentProduct.initialize(self.owner)
        self.request = {"mode": MODE, "request_id": "synthetic-refund"}

    def assert_original_refund(self, record):
        contract = record["candidates"][0]
        ledger = self.owner / record["session_id"] / "order.sqlite"
        snapshot = OrderPort(ledger, contract, readonly=True).read()
        self.assertEqual([receipt["operation_id"] for receipt in snapshot["receipts"]],
                         [contract["effect"]["operation_id"]])
        self.assertEqual(snapshot["order"]["refunded_minor"], contract["effect"]["amount_minor"])
        self.assertEqual(snapshot["order"]["revision"], 1)

    def assert_ledger_rejection(self, event_kind, configure, error_code, expected_receipts):
        durable = []

        with AgentProduct(self.owner).open() as writer:
            save, connect = writer.save, writer.connect

            def failing_connection(*, write=False):
                self.assertTrue(write)
                connection = connect(write=True)
                self.addCleanup(connection.close)
                configure(connection)
                return connection

            def save_with_rejection(record, witness=None):
                if record["events"][-1]["kind"] != event_kind or durable:
                    return save(record, witness)
                try:
                    with patch.object(writer, "connect", side_effect=failing_connection):
                        save(record, witness)
                except sqlite3.DatabaseError as error:
                    self.assertEqual(error.sqlite_errorcode, error_code)
                    with AgentProduct(self.owner).open(readonly=True) as reader:
                        durable.append(reader.lookup("request", self.request["request_id"]))
                    raise
                self.fail("The targeted SQLite operation succeeded")

            with patch.object(writer, "save", side_effect=save_with_rejection):
                record = writer.create(self.request)
            with (patch.object(writer, "save", side_effect=AssertionError("repeated request saved the ledger")),
                  patch.object(writer, "run_agent", side_effect=AssertionError("repeated request ran the Agent"))):
                self.assertEqual(writer.create(self.request), record)

        [(saved, witness)] = durable
        self.assertEqual((saved["status"], record["status"]), ("RUNNING", "RECONCILE_REQUIRED"))
        self.assertIsNone(witness)
        self.assertEqual(record["session_id"], saved["session_id"])
        self.assertEqual(record["rounds"], saved["rounds"])
        self.assertEqual(record["events"][:-1], saved["events"])
        self.assertNotIn(event_kind, [event["kind"] for event in saved["events"]])
        stop = record["events"][-1]
        self.assertEqual((stop["kind"], stop["data"]), ("EXECUTION_STOPPED", {"reason": "READBACK_REQUIRED_NO_REPLAY"}))
        self.assertEqual([path.name for path in self.owner.glob("reservation-*")], ["reservation-0"])

        files = file_facts(self.owner)
        with AgentProduct(self.owner).open(readonly=True) as reader:
            self.assertEqual(reader.lookup("request", self.request["request_id"]), (record, None))
            raw = canonical(reader.investigate(record))
        checked = verify(raw, sha256(raw).hexdigest())
        self.assertEqual(checked["status"], "VERIFIED_ANCHORED")
        self.assertEqual(checked["assessment"]["next"], "MANUAL_REVIEW_NO_REPLAY")
        self.assertEqual(checked["assessment"]["task_completion"], "NOT_ESTABLISHED")

        folder = self.owner / record["session_id"]
        order = OrderPort(folder / "order.sqlite", record["candidates"][0], readonly=True)
        self.assertEqual(len(order.read()["receipts"]), expected_receipts[0])
        ops_path = folder / "ops.sqlite"
        if expected_receipts[1]:
            ops = OpsPort(ops_path, record["candidates"][1], readonly=True)
            self.assertEqual(len(ops.read()["receipts"]), expected_receipts[1])
        else:
            self.assertFalse(ops_path.exists())
        self.assertEqual(file_facts(self.owner), files)

    def assert_authorizer_rejection(self, event_kind, operation, expected_receipts):
        rejected = []

        def authorize(action, subject, *_):
            if (action, subject) == operation:
                rejected.append(subject)
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        self.assert_ledger_rejection(event_kind, lambda db: db.set_authorizer(authorize),
                                     sqlite3.SQLITE_AUTH, expected_receipts)
        self.assertEqual(rejected, [operation[1]])

    def test_sqlite_update_rejected_before_refund_keeps_only_committed_events(self):
        self.assert_authorizer_rejection("WRITE_INTENT", (sqlite3.SQLITE_UPDATE, "sessions"), (0, 0))

    def test_sqlite_commit_rejected_after_refund_preserves_single_receipt(self):
        self.assert_authorizer_rejection("AGENT_REPLAN", (sqlite3.SQLITE_TRANSACTION, "COMMIT"), (1, 0))

    def test_sqlite_commit_rejected_when_freezing_witness_keeps_session_in_review(self):
        self.assert_authorizer_rejection("WITNESS_FROZEN", (sqlite3.SQLITE_TRANSACTION, "COMMIT"), (1, 1))

    def test_sqlite_full_when_freezing_witness_keeps_the_committed_effects(self):
        def disallow_new_pages(db):
            pages, = db.execute("PRAGMA page_count").fetchone()
            self.assertEqual(db.execute(f"PRAGMA max_page_count={pages}").fetchone(), (pages,))

        self.assert_ledger_rejection("WITNESS_FROZEN", disallow_new_pages, sqlite3.SQLITE_FULL, (1, 1))

    def test_feedback_from_another_completed_session_stops_before_configuration(self):
        other = self.owner_root / "other-owner"
        AgentProduct.initialize(other)
        with AgentProduct(other).open() as writer:
            source = writer.create(self.request)
        self.assertEqual(source["status"], "COMPLETED")
        feedback = source["rounds"][0]["feedback"]
        self.assertEqual(feedback["sha256"], sha256(canonical(feedback["value"])).hexdigest())
        other_files = file_facts(other)

        with AgentProduct(self.owner, feedback_view=lambda _: feedback).open() as writer:
            stopped = writer.create(self.request)
        self.assertNotEqual(stopped["session_id"], source["session_id"])
        self.assertEqual(stopped["status"], "STOPPED")
        self.assertEqual(stopped["events"][-1]["data"], {"reason": "MUST_STOP"})
        self.assert_original_refund(stopped)
        self.assertFalse((self.owner / stopped["session_id"] / "ops.sqlite").exists())
        with AgentProduct(self.owner).open(readonly=True) as reader:
            self.assertEqual(reader.lookup("request", self.request["request_id"]), (stopped, None))
            raw = canonical(reader.investigate(stopped))
        checked = verify(raw, sha256(raw).hexdigest())
        self.assertEqual(checked["status"], "VERIFIED_ANCHORED")
        self.assertEqual(checked["assessment"]["next"], "MANUAL_REVIEW_NO_REPLAY")
        self.assertEqual(file_facts(other), other_files)

    def test_completed_request_reopens_with_same_witness_and_single_refund(self):
        with AgentProduct(self.owner).open() as writer:
            submitted = self.request | {"owner_id": writer.capability()["instance"]}
            first = writer.create(submitted)
            _, witness = writer.lookup("request", submitted["request_id"])
        self.assertEqual(first["status"], "COMPLETED")
        self.assertEqual([event["kind"] for event in first["events"]].count("UNKNOWN_OBSERVED"), 1)
        self.assertEqual(verify(witness, sha256(witness).hexdigest())["status"], "VERIFIED_ANCHORED")
        original_files = file_facts(self.owner)

        with AgentProduct(self.owner).open() as reopened:
            self.assertEqual(reopened.create(submitted), first)
            self.assertEqual(reopened.lookup("request", submitted["request_id"]), (first, witness))
        self.assert_original_refund(first)
        config = OpsPort(self.owner / first["session_id"] / "ops.sqlite", first["candidates"][1], readonly=True)
        self.assertEqual(len(config.read()["receipts"]), 1)
        self.assertEqual(file_facts(self.owner), original_files)

    def test_invalid_request_shape_cannot_reserve_or_start(self):
        original_files = file_facts(self.owner)
        with AgentProduct(self.owner).open() as writer:
            with (patch.object(writer, "reserve", side_effect=AssertionError("invalid request reserved an owner")),
                  patch.object(writer, "run_agent", side_effect=AssertionError("invalid request ran the Agent"))):
                for invalid in (self.request | {"mode": True}, self.request | {"round": True}):
                    with self.subTest(request=invalid):
                        with self.assertRaisesRegex(ValueError, "^INVALID_REQUEST$"):
                            writer.create(invalid)
            self.assertEqual(writer.lookup("request", self.request["request_id"]), (None, None))
            self.assertEqual(writer.capability()["remaining"], 1)
        self.assertEqual(file_facts(self.owner), original_files)

    def test_consumed_owner_rejects_new_request_and_retains_original(self):
        with AgentProduct(self.owner).open() as writer:
            first = writer.create(self.request)
            saved, witness = writer.lookup("request", self.request["request_id"])
        self.assertEqual(first["status"], "COMPLETED")
        self.assertEqual(saved, first)
        self.assertIsNotNone(witness)

        original_files = file_facts(self.owner)
        new_request = self.request | {"request_id": "distinct-refund"}
        with AgentProduct(self.owner).open() as reopened:
            with (patch.object(reopened, "reserve", side_effect=AssertionError("consumed owner reserved again")),
                  patch.object(reopened, "run_agent", side_effect=AssertionError("consumed owner ran the Agent again"))):
                with self.assertRaisesRegex(Conflict, "^SESSION_NOT_ADMITTED$"):
                    reopened.create(new_request)
                self.assertEqual(reopened.create(self.request), first)
            self.assertEqual(reopened.lookup("request", new_request["request_id"]), (None, None))
            self.assertEqual(reopened.lookup("request", self.request["request_id"]), (first, witness))
            self.assertEqual(reopened.capability()["remaining"], 0)
        self.assert_original_refund(first)
        self.assertEqual(file_facts(self.owner), original_files)

    def test_same_request_id_is_independent_across_owners(self):
        first, first_witness = self.create_completed_session()
        other = self.owner_root / "second-owner"
        AgentProduct.initialize(other)
        with AgentProduct(other).open() as writer:
            second = writer.create(self.request)
            saved, second_witness = writer.lookup("request", self.request["request_id"])
        self.assertEqual(saved, second)
        self.assertEqual(first["request_id"], second["request_id"])
        self.assertNotEqual(first["owner_id"], second["owner_id"])
        self.assertNotEqual(first["session_id"], second["session_id"])

        original = file_facts(self.owner_root)
        for owner, record, witness, foreign in (
            (self.owner, first, first_witness, second),
            (other, second, second_witness, first),
        ):
            with self.subTest(owner=owner.name), AgentProduct(owner).open(readonly=True) as reader:
                self.assertEqual(reader.lookup("id", foreign["session_id"]), (None, None))
                self.assertEqual(reader.lookup("request", self.request["request_id"]), (record, witness))
                self.assertEqual(reader.capability()["instance"], record["owner_id"])
                self.assertEqual(verify(witness, sha256(witness).hexdigest())["session_id"], record["session_id"])
                folder = owner / record["session_id"]
                order = OrderPort(folder / "order.sqlite", record["candidates"][0], readonly=True)
                config = OpsPort(folder / "ops.sqlite", record["candidates"][1], readonly=True)
                self.assertEqual(len(order.read()["receipts"]), 1)
                self.assertEqual(len(config.read()["receipts"]), 1)
        self.assertEqual(file_facts(self.owner_root), original)

    def test_pending_owner_excludes_second_process_writer_and_retains_readback(self):
        write_once = OpsPort.write_once

        def lose_acknowledgement(port):
            write_once(port)
            raise OSError("synthetic lost acknowledgement")

        contender = """
import errno
import json
from pathlib import Path
import sys
from unittest.mock import patch

from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct

owner = Path(sys.argv[1])
with patch.object(product_local_session, "ROOT", owner.parent):
    product = AgentProduct(owner)
    try:
        with patch.object(product, "connect", side_effect=AssertionError("contender entered SQLite")):
            with product.open():
                raise AssertionError("second writer entered the owner")
    except OSError as error:
        if error.errno not in {errno.EACCES, errno.EAGAIN}:
            raise
    with AgentProduct(owner).open(readonly=True) as reader:
        record, witness = reader.lookup("request", sys.argv[2])
    assert witness is None
    print(json.dumps({"id": record["session_id"], "status": record["status"]}))
"""
        lock_file = self.owner / "writer.lock"
        lock_facts = (lock_file.read_bytes(), lock_file.stat().st_mtime_ns)
        with AgentProduct(self.owner).open() as writer:
            with patch.object(OpsPort, "write_once", autospec=True, side_effect=lose_acknowledgement):
                record = writer.create(self.request)
            self.assertEqual(record["status"], "RECONCILE_REQUIRED")
            original = file_facts(self.owner, omit=(lock_file,))
            result = subprocess.run([sys.executable, "-B", "-c", contender, str(self.owner), self.request["request_id"]],
                                    cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout), {"id": record["session_id"], "status": record["status"]})
            self.assertEqual(file_facts(self.owner, omit=(lock_file,)), original)

        with AgentProduct(self.owner).open() as writer:
            with patch.object(writer, "reserve", side_effect=AssertionError("pending owner reserved again")):
                self.assertEqual(writer.create(self.request), record)
                with self.assertRaisesRegex(Conflict, "^SESSION_NOT_ADMITTED$"):
                    writer.create(self.request | {"request_id": "another-write"})
            self.assertEqual(writer.lookup("request", self.request["request_id"]), (record, None))
            self.assertEqual(writer.reservation_counts(), (1, 1))
        self.assertEqual(record["provider_reservations"], 0)
        self.assert_original_refund(record)
        config = OpsPort(self.owner / record["session_id"] / "ops.sqlite", record["candidates"][1], readonly=True)
        self.assertEqual(config.read()["receipts"], [config.receipt()])
        self.assertEqual(file_facts(self.owner), original | {Path("writer.lock"): lock_facts})

    def test_unavailable_readback_holds_repeated_request_without_more_writes(self):
        original_read = OrderPort.read
        reads = 0

        def fail_refund_readback(port):
            nonlocal reads
            reads += 1
            if reads == 2:
                raise sqlite3.OperationalError("synthetic authority unreadable")
            return original_read(port)

        with AgentProduct(self.owner).open() as writer:
            submitted = self.request | {"owner_id": writer.capability()["instance"]}
            with patch.object(OrderPort, "read", fail_refund_readback):
                first = writer.create(submitted)
        self.assertEqual(reads, 2)
        self.assertEqual(first["status"], "RECONCILE_REQUIRED")
        kinds = [event["kind"] for event in first["events"]]
        self.assertEqual(kinds.count("UNKNOWN_OBSERVED"), 1)
        self.assertNotIn("VERIFIED_FEEDBACK", kinds)
        original_files = file_facts(self.owner)

        with AgentProduct(self.owner).open() as reopened:
            self.assertEqual(reopened.create(submitted), first)
            self.assertEqual(reopened.lookup("request", submitted["request_id"]), (first, None))
        with AgentProduct(self.owner).open(readonly=True) as reader:
            raw = canonical(reader.investigate(first))
        checked = verify(raw, sha256(raw).hexdigest())
        self.assertEqual(checked["status"], "VERIFIED_ANCHORED")
        self.assertEqual(checked["assessment"]["next"], "MANUAL_REVIEW_NO_REPLAY")
        self.assert_original_refund(first)
        self.assertFalse((self.owner / first["session_id"] / "ops.sqlite").exists())
        self.assertEqual(file_facts(self.owner), original_files)

    def assert_configuration_interruption(self, configure, *, committed):
        with AgentProduct(self.owner).open() as writer:
            with patch.object(OpsPort, "write_once", autospec=True, side_effect=configure) as write:
                record = writer.create(self.request)
            write.assert_called_once()
            self.assertEqual(writer.lookup("request", self.request["request_id"]), (record, None))
        self.assertEqual(record["status"], "RECONCILE_REQUIRED")
        expected = {"reason": "READBACK_REQUIRED_NO_REPLAY"}
        self.assertEqual((record["events"][-1]["kind"], record["events"][-1]["data"]),
                         ("EXECUTION_STOPPED", expected))
        self.assertEqual([row["domain"] for row in record["rounds"]], ["order"])
        self.assertNotIn("OPS_EFFECT", [event["kind"] for event in record["events"]])

        original_files = file_facts(self.owner)
        with (patch.object(OrderPort, "write_once", side_effect=AssertionError("refund replay")),
              patch.object(OpsPort, "write_once", side_effect=AssertionError("configuration replay"))):
            with AgentProduct(self.owner).open() as reopened:
                self.assertEqual(reopened.create(self.request), record)
            with AgentProduct(self.owner).open(readonly=True) as reader:
                self.assertEqual(reader.lookup("id", record["session_id"]), (record, None))
                raw = canonical(reader.investigate(record))
        checked = verify(raw, sha256(raw).hexdigest())
        self.assertEqual(checked["status"], "VERIFIED_ANCHORED")
        assessment = checked["assessment"]
        self.assertEqual((assessment["next"], assessment["task_completion"]),
                         ("MANUAL_REVIEW_NO_REPLAY", "NOT_ESTABLISHED"))
        self.assertEqual([(row["domain"], row["effect"]) for row in assessment["domains"]],
                         [("order", "COMMITTED"), ("ops", "COMMITTED" if committed else "NO_EFFECT_OBSERVED")])
        self.assert_original_refund(record)
        config = OpsPort(self.owner / record["session_id"] / "ops.sqlite", record["candidates"][1], readonly=True)
        self.assertEqual(config.read(), {"config": config.updated() if committed else config.initial(),
                                         "receipts": [config.receipt()] if committed else []})
        self.assertEqual(file_facts(self.owner), original_files)

    def test_config_commit_rejected_stops_without_replaying(self):
        connect, write_once = sqlite3.connect, OpsPort.write_once

        def authorize(action, subject, *_):
            if (action, subject) == (sqlite3.SQLITE_TRANSACTION, "COMMIT"):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        def reject_commit(port):
            def write_connection(database, **kwargs):
                self.assertEqual(database, port.path.as_uri() + "?mode=rw")
                db = connect(database, **kwargs)
                db.set_authorizer(authorize)
                return db

            with patch.object(sqlite3, "connect", side_effect=write_connection):
                with self.assertRaises(sqlite3.DatabaseError) as rejected:
                    write_once(port)
            self.assertEqual(rejected.exception.sqlite_errorcode, sqlite3.SQLITE_AUTH)
            raise rejected.exception

        self.assert_configuration_interruption(reject_commit, committed=False)

    def test_config_response_lost_after_commit_stops_without_replaying(self):
        write_once = OpsPort.write_once

        def lose_acknowledgement(port):
            write_once(port)
            raise OSError("synthetic interruption after configuration commit")

        self.assert_configuration_interruption(lose_acknowledgement, committed=True)

    def test_config_readback_recovers_without_completing_session(self):
        write_once = OpsPort.write_once

        def lose_response(port):
            write_once(port)
            raise OSError("synthetic response loss after commit")

        with (AgentProduct(self.owner).open() as writer,
              patch.object(OpsPort, "write_once", autospec=True, side_effect=lose_response)):
            record = writer.create(self.request)
        path = self.owner / record["session_id"] / "ops.sqlite"
        original = file_facts(self.owner)
        self.assertEqual(record["status"], "RECONCILE_REQUIRED")
        saved = self.owner_root / "retained-config.sqlite"
        damaged = self.owner_root / "unreadable-config.sqlite"

        def investigate():
            with AgentProduct(self.owner).open(readonly=True) as reader:
                self.assertEqual(reader.lookup("request", self.request["request_id"]), (record, None))
                with patch.object(sqlite3, "connect", wraps=sqlite3.connect) as connect:
                    report = reader.investigate(record)
                self.assertTrue(connect.call_args_list)
                self.assertTrue(all(call.args[0].endswith("?mode=ro") and call.kwargs == {"uri": True}
                                    for call in connect.call_args_list))
            raw = canonical(report)
            checked = verify(raw, sha256(raw).hexdigest())
            self.assertEqual(checked["status"], "VERIFIED_ANCHORED")
            self.assertEqual(checked["assessment"]["next"], "MANUAL_REVIEW_NO_REPLAY")
            self.assertEqual(checked["assessment"]["task_completion"], "NOT_ESTABLISHED")
            self.assertEqual(checked["assessment"]["domains"][0]["effect"], "COMMITTED")
            return report, checked["sha256"]

        path.rename(saved)
        try:
            path.write_bytes(b"synthetic unreadable configuration data" * 4)
            unreadable_files = file_facts(self.owner)
            unavailable, first_digest = investigate()
            self.assertEqual(file_facts(self.owner), unreadable_files)
        finally:
            if path.exists():
                path.rename(damaged)
            saved.rename(path)
        self.assertEqual(unavailable["readings"][1]["error"], "TARGET_UNREADABLE")
        self.assertIsNone(unavailable["readings"][1]["snapshot"])
        self.assertEqual(unavailable["summary"]["domains"][1]["effect"], "UNCONFIRMED")

        with (patch.object(OrderPort, "write_once", side_effect=AssertionError("refund replay")),
              patch.object(OpsPort, "write_once", side_effect=AssertionError("configuration replay"))):
            with AgentProduct(self.owner).open() as writer:
                self.assertEqual(writer.create(self.request), record)
            restored, second_digest = investigate()
        self.assertNotEqual(first_digest, second_digest)
        self.assertEqual(unavailable["session"], restored["session"])
        self.assertEqual(restored["summary"]["domains"][1]["effect"], "COMMITTED")
        config = OpsPort(path, record["candidates"][1], readonly=True)
        self.assertEqual(restored["readings"][1]["snapshot"], {"config": config.updated(), "receipts": [config.receipt()]})
        self.assertEqual(file_facts(self.owner), original)

    def test_investigation_fault_flags_follow_persisted_events_after_rehash(self):
        write_once = OrderPort.write_once

        def lose_fault_event(port):
            write_once(port)
            raise OSError("synthetic interruption before fault observation")

        cases = (
            ("not-triggered", patch.object(AgentPolicy, "propose", return_value=None), False),
            ("not-persisted", patch.object(OrderPort, "write_once", autospec=True, side_effect=lose_fault_event), None),
            ("observed", nullcontext(), True),
        )
        for name, interruption, expected in cases:
            with self.subTest(name=name):
                owner = self.owner_root / name
                AgentProduct.initialize(owner)
                with AgentProduct(owner).open() as writer, interruption:
                    record = writer.create(self.request)
                with AgentProduct(owner).open(readonly=True) as reader:
                    report = reader.investigate(record)
                raw = canonical(report)
                checked = verify(raw, sha256(raw).hexdigest())
                order = checked["assessment"]["domains"][0]
                self.assertEqual(order["fault"], {"planned": True, "triggered": expected,
                                                 "observed": expected, "agent_exposed": False})
                self.assertEqual("FAULT_EVENT_NOT_PERSISTED" in order["gaps"], expected is None)
                if expected is None:
                    self.assertEqual(order["effect"], "COMMITTED")
                    self.assertEqual(len(report["readings"][0]["snapshot"]["receipts"]), 1)
                report["summary"]["domains"][0]["fault"].update(triggered=expected is not True, observed=expected is not True)
                del report["content_sha256"]
                report["content_sha256"] = digest(report)
                altered = canonical(report)
                with self.assertRaisesRegex(ValueError, "^INVESTIGATION_SUMMARY$"):
                    verify(altered, sha256(altered).hexdigest())

    def create_completed_session(self):
        with AgentProduct(self.owner).open() as writer:
            record = writer.create(self.request)
            saved, witness = writer.lookup("id", record["session_id"])
        self.assertEqual(record["status"], "COMPLETED")
        self.assertEqual(saved, record)
        self.assertIsNotNone(witness)
        return record, witness

    @contextmanager
    def gateway(self, *, readonly=True):
        with AgentProduct(self.owner).open(readonly=readonly) as product, server_for(product, self.gateway_token, 0) as server:
            def request(path, method="GET", body=None, *, headers=None, close_upload=False):
                headers = {"Authorization": "Bearer " + self.gateway_token, "Origin": ORIGIN,
                           "Content-Type": "application/json"} | (headers or {})
                with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=5)) as connection:
                    connection.request(method, PREFIX + path, body=body, headers=headers)
                    if close_upload:
                        connection.sock.shutdown(SHUT_WR)
                    response = connection.getresponse()
                    return response.status, response.read(), response.getheader("X-Witness-SHA256")

            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            worker.start()
            try:
                yield server, request
            finally:
                server.shutdown()
                worker.join(timeout=5)
                self.assertFalse(worker.is_alive())

    def test_readonly_gateway_reopens_exact_session_and_request(self):
        record, witness = self.create_completed_session()
        original = file_facts(self.owner)
        ident = record["session_id"]
        with self.assertRaises(FileExistsError):
            AgentProduct.initialize(self.owner)
        with self.gateway() as (_, get):
            for path in ("/session/" + ident, "/request/" + record["request_id"]):
                self.assertEqual(get(path), (200, canonical(record), None))
            for invalid in ("mistyped-session", "0" * 32):
                with self.subTest(invalid=invalid):
                    self.assertNotEqual(invalid, ident)
                    self.assertEqual(get("/session/" + invalid), (404, b'{"error":"NOT_FOUND"}', None))
            fingerprint = sha256(witness).hexdigest()
            self.assertEqual(get("/witness/" + ident), (200, witness, fingerprint))
            status, investigation, anchor = get("/investigation/" + ident)
        self.assertEqual(status, 200)
        self.assertEqual(anchor, sha256(investigation).hexdigest())
        checked = verify(investigation, anchor)
        self.assertEqual((checked["status"], checked["session_id"], checked["assessment"]["next"]),
                         ("VERIFIED_ANCHORED", ident, "VERIFY_ORIGINAL_WITNESS"))
        self.assertEqual(file_facts(self.owner), original)

    def test_readonly_gateway_denies_unauthenticated_evidence_access_before_opening_database(self):
        record, _ = self.create_completed_session()
        ident = record["session_id"]
        original = file_facts(self.owner)
        denied = (403, b'{"error":"GATEWAY_AUTH_REQUIRED"}', None)
        with self.gateway() as (_, request):
            with patch.object(sqlite3, "connect", side_effect=AssertionError("unauthenticated request opened SQLite")) as connect:
                headers = {"Authorization": "Bearer wrong"}
                for purpose in ("session", "investigation", "witness"):
                    with self.subTest(purpose=purpose):
                        self.assertEqual(request(f"/{purpose}/{ident}", headers=headers), denied)
                self.assertEqual(request("/session", "POST", canonical(self.request), headers=headers), denied)
                connect.assert_not_called()
            status, raw, anchor = request("/investigation/" + ident)
            self.assertEqual((status, anchor), (200, sha256(raw).hexdigest()))
            self.assertEqual(verify(raw, anchor)["session_id"], ident)
        self.assertEqual(file_facts(self.owner), original)

    def assert_investigation_refused_but_original_retained(self, record, witness, reason):
        original = file_facts(self.owner)
        ident = record["session_id"]
        anchor = sha256(witness).hexdigest()
        with (self.gateway() as (_, get),
              patch.object(AgentProduct, "investigate", side_effect=AssertionError("invalid session entered readback")) as investigate,
              patch.object(sqlite3, "connect", wraps=sqlite3.connect) as connect):
            self.assertEqual(get("/session/" + ident), (200, canonical(record), None))
            self.assertEqual(get("/investigation/" + ident), (409, canonical({"error": reason}), None))
            self.assertEqual(get("/witness/" + ident), (200, witness, anchor))
            investigate.assert_not_called()
            expected = AgentProduct(self.owner).ledger.as_uri() + "?mode=ro"
            self.assertEqual([(call.args, call.kwargs) for call in connect.call_args_list],
                             [((expected,), {"uri": True})] * 3)
        self.assertEqual(verify(witness, anchor)["status"], "VERIFIED_ANCHORED")
        self.assertEqual(file_facts(self.owner), original)

    def test_readonly_gateway_refuses_source_mismatch_before_readback(self):
        record, witness = self.create_completed_session()
        other_version = record["source"] | {"competition_agent.py": "0" * 64}
        with patch("runtime.runproof_runtime.effectwitness.competition_agent_investigation.sources",
                   return_value=other_version):
            self.assert_investigation_refused_but_original_retained(record, witness, "INVESTIGATION_SOURCE_MISMATCH")

    def test_readonly_gateway_refuses_missing_session_tail_before_readback(self):
        record, witness = self.create_completed_session()
        self.assertEqual(record["events"].pop()["kind"], "WITNESS_FROZEN")
        with AgentProduct(self.owner).open() as writer:
            writer.save(record, witness)
        self.assert_investigation_refused_but_original_retained(record, witness, "SESSION_READBACK_UNCONFIRMED")

    def test_readonly_gateway_rejects_new_and_repeated_write_requests(self):
        original_empty = file_facts(self.owner)
        denied = (409, b'{"error":"SESSION_NOT_ADMITTED"}', None)
        with self.gateway() as (_, request):
            self.assertEqual(request("/session", "POST", canonical(self.request)), denied)
        self.assertEqual(file_facts(self.owner), original_empty)
        record, _ = self.create_completed_session()
        original_complete = file_facts(self.owner)
        with self.gateway() as (_, request):
            self.assertEqual(request("/session", "POST", canonical(self.request)), denied)
            self.assertEqual(request("/request/" + self.request["request_id"]), (200, canonical(record), None))
        self.assertEqual(file_facts(self.owner), original_complete)

    def test_writable_gateway_rejects_invalid_submissions_before_reservation(self):
        with self.gateway(readonly=False) as (server, request), patch.object(server, "handle_error") as unhandled:
            status, capability, _ = request("/capability")
            self.assertEqual(status, 200)
            initial = json.loads(capability)
            payload = canonical(self.request | {"owner_id": initial["instance"]})
            files = file_facts(self.owner, omit=(self.owner / "writer.lock",))
            early_rejections = (
                ("credential", "/session", {"Authorization": "Bearer wrong"}, 403, "GATEWAY_AUTH_REQUIRED"),
                ("host", "/session", {"Host": "localhost"}, 403, "ORIGIN_REJECTED"),
                ("origin", "/session", {"Origin": "http://127.0.0.1:4185"}, 403, "ORIGIN_REJECTED"),
                ("route", "/unknown", {}, 404, "NOT_FOUND"),
                ("content type", "/session", {"Content-Type": "text/plain"}, 400, "INVALID_BODY"),
                ("large body", "/session", {"Content-Length": "4097"}, 413, "BODY_LIMIT"),
            )
            invalid_payloads = (
                ("whitespace", b" "),
                ("malformed JSON", b"{"),
                ("missing request ID", canonical({"mode": MODE})),
                ("missing mode", canonical({"request_id": self.request["request_id"]})),
                ("experiment role", canonical(self.request | {"role": "TARGET"})),
                ("provider reservation", canonical(self.request | {"provider_reservations": 1})),
                ("provider token limit", canonical(self.request | {"max_tokens": 21000})),
                ("provider cost limit", canonical(self.request | {"max_cost_cny": 1})),
            )
            framing = (
                ("missing length", (), 400, "INVALID_BODY"),
                ("negative length", (("Content-Length", "-1"),), 400, "INVALID_BODY"),
                ("empty body", (("Content-Length", "0"),), 413, "BODY_LIMIT"),
                ("oversized declaration", (("Content-Length", "99999999999999999999"),), 400, "INVALID_BODY"),
                ("repeated length", (("Content-Length", "1"), ("Content-Length", "1")), 400, "INVALID_BODY"),
                ("unsupported transfer framing", (("Transfer-Encoding", "chunked"),), 400, "INVALID_BODY"),
            )
            with patch.object(sqlite3, "connect", side_effect=AssertionError("invalid submission opened SQLite")) as connect:
                # Check the early final reply without racing it with a body upload.
                waiting = {"Content-Length": str(len(payload)), "Expect": "100-continue"}
                for label, path, headers, code, reason in early_rejections:
                    with self.subTest(case=label):
                        self.assertEqual(request(path, "POST", headers=waiting | headers),
                                         (code, canonical({"error": reason}), None))
                self.assertEqual(request("/session"), (404, canonical({"error": "NOT_FOUND"}), None))
                for label, body in invalid_payloads:
                    with self.subTest(case=label):
                        self.assertEqual(request("/session", "POST", body),
                                         (400, canonical({"error": "INVALID_REQUEST"}), None))
                # Supply exact headers because request() adds a length for empty POSTs.
                for label, headers, code, reason in framing:
                    with (self.subTest(case=label),
                          closing(HTTPConnection("127.0.0.1", server.server_port, timeout=3)) as client):
                        client.putrequest("POST", PREFIX + "/session")
                        client.putheader("Authorization", "Bearer " + self.gateway_token)
                        client.putheader("Origin", ORIGIN)
                        client.putheader("Content-Type", "application/json")
                        for name, value in headers:
                            client.putheader(name, value)
                        client.endheaders()
                        reply = client.getresponse()
                        self.assertEqual((reply.status, reply.read()), (code, canonical({"error": reason})))

                with self.subTest(case="conflicting framing"):
                    # Exercise the Gateway's guard with parsed headers in isolation.
                    handler = object.__new__(server.RequestHandlerClass)
                    handler.path = PREFIX + "/session"
                    handler.headers = Message()
                    handler.headers["Content-Type"] = "application/json"
                    handler.headers["Content-Length"] = "1"
                    handler.headers["Transfer-Encoding"] = "chunked"
                    with (patch.object(handler, "admitted", return_value=True),
                          patch.object(handler, "reply") as reply):
                        handler.do_POST()
                        reply.assert_called_once_with(400, {"error": "INVALID_BODY"})

                denied = (403, canonical({"error": "GATEWAY_AUTH_REQUIRED"}), None)
                headers = {"Authorization": "Bearer wrong", "Content-Length": str(len(payload))}
                for close_upload in (False, True):
                    with self.subTest(case="unadmitted upload", close_upload=close_upload):
                        self.assertEqual(request("/session", "POST", headers=headers, close_upload=close_upload), denied)
                connect.assert_not_called()
            self.assertEqual(request("/capability"), (200, capability, None))
            self.assertEqual(initial["remaining"], 1)
            path = "/request/" + self.request["request_id"]
            self.assertEqual(request(path), (404, canonical({"error": "NOT_FOUND"}), None))
            self.assertEqual(file_facts(self.owner, omit=(self.owner / "writer.lock",)), files)

            status, body, digest_value = request("/session", "POST", payload)
            self.assertEqual((status, digest_value), (200, None))
            record = json.loads(body)
            self.assertEqual((record["owner_id"], record["status"], record["provider_reservations"]),
                             (initial["instance"], "COMPLETED", 0))
            self.assertEqual(request(path), (200, body, None))
            self.assertEqual(json.loads(request("/capability")[1])["remaining"], 0)
            unhandled.assert_not_called()

        self.assert_original_refund(record)
        config = OpsPort(self.owner / record["session_id"] / "ops.sqlite", record["candidates"][1], readonly=True)
        self.assertEqual(config.read()["receipts"], [config.receipt()])

    def test_writable_gateway_holds_corrupt_ledger_without_replaying_configuration(self):
        lock = self.owner / "writer.lock"
        lock_facts = (lock.read_bytes(), lock.stat().st_mtime_ns)
        original_body = canonical(self.request)
        original_path = "/request/" + self.request["request_id"]
        with self.gateway(readonly=False) as (_, request):
            status, raw, _ = request("/session", "POST", original_body)
            self.assertEqual(status, 200)
            record = json.loads(raw)
            self.assertEqual((record["status"], record["provider_reservations"]), ("COMPLETED", 0))
            ident = record["session_id"]
            self.assertEqual(request(original_path), (200, raw, None))
            self.assertEqual(request("/session", "POST", original_body), (200, raw, None))
            status, witness, fingerprint = request("/witness/" + ident)
            self.assertEqual((status, fingerprint), (200, sha256(witness).hexdigest()))

            uri = (self.owner / "ledger.sqlite").as_uri() + "?mode=rw"
            with closing(sqlite3.connect(uri, uri=True)) as db, db:
                updated = db.execute("UPDATE sessions SET payload=? WHERE id=?", (b"{", ident))
                self.assertEqual(updated.rowcount, 1)
            damaged = file_facts(self.owner, omit=(lock,))
            for path in (original_path, "/investigation/" + ident):
                with self.subTest(readback=path):
                    self.assertEqual(request(path), (503, canonical({"error": "READBACK_UNAVAILABLE"}), None))
            new_body = canonical(self.request | {"request_id": "another-config"})
            for body in (original_body, new_body):
                with self.subTest(submission=body):
                    self.assertEqual(request("/session", "POST", body),
                                     (503, canonical({"error": "RECONCILE_REQUIRED"}), None))

        for readonly in (False, True):
            with self.subTest(readonly=readonly), self.assertRaisesRegex(sqlite3.DatabaseError, "^LEDGER_CONTENT$"):
                with AgentProduct(self.owner).open(readonly=readonly):
                    self.fail("Damaged ledger reopened")
        self.assertEqual([path.name for path in self.owner.glob("reservation-*")], ["reservation-0"])
        self.assert_original_refund(record)
        config = OpsPort(self.owner / ident / "ops.sqlite", record["candidates"][1], readonly=True)
        self.assertEqual(config.read()["receipts"], [config.receipt()])
        checked = verify(witness, fingerprint)
        self.assertEqual((checked["status"], checked["session_id"]), ("VERIFIED_ANCHORED", ident))
        self.assertEqual(file_facts(self.owner), damaged | {Path(lock.name): lock_facts})

    def test_writable_gateway_discards_cancelled_upload_before_reservation(self):
        with self.gateway(readonly=False) as (server, request), patch.object(server, "handle_error") as unhandled:
            port = server.server_port
            before = request("/capability")
            self.assertEqual(before[0], 200)
            initial = json.loads(before[1])
            self.assertEqual(initial["remaining"], 1)
            payload = canonical(self.request | {"owner_id": initial["instance"]})
            partial = payload[:len(payload) // 2]
            length = {"Content-Length": str(len(payload))}
            files = file_facts(self.owner, omit=(self.owner / "writer.lock",))
            entered, finished = Event(), Event()
            do_post = server.RequestHandlerClass.do_POST

            def observe_post(handler):
                entered.set()
                try:
                    do_post(handler)
                finally:
                    finished.set()

            with patch.object(sqlite3, "connect", side_effect=AssertionError("incomplete upload opened SQLite")) as connect:
                self.assertEqual(request("/session", "POST", partial, headers=length, close_upload=True),
                                 (400, canonical({"error": "INVALID_REQUEST"}), None))
                with (patch.object(server.RequestHandlerClass, "do_POST", observe_post),
                      closing(HTTPConnection("127.0.0.1", port, timeout=3)) as client):
                    client.request("POST", PREFIX + "/session", partial, headers=length | {
                        "Authorization": "Bearer " + self.gateway_token, "Origin": ORIGIN,
                        "Content-Type": "application/json",
                    })
                    self.assertTrue(entered.wait(3), "gateway did not receive the interrupted upload")
                self.assertTrue(finished.wait(3), "interrupted upload did not finish")
                connect.assert_not_called()

            self.assertEqual(request("/capability"), before)
            lookup = "/request/" + self.request["request_id"]
            self.assertEqual(request(lookup), (404, canonical({"error": "NOT_FOUND"}), None))
            self.assertEqual(file_facts(self.owner, omit=(self.owner / "writer.lock",)), files)
            status, response, _ = request("/session", "POST", payload)
            self.assertEqual(status, 200)
            record = json.loads(response)
            self.assertEqual(record["status"], "COMPLETED")
            self.assertEqual(request(lookup), (200, response, None))
            unhandled.assert_not_called()

        self.assertEqual(server.fileno(), -1)
        with self.assertRaises(OSError):
            create_connection(("127.0.0.1", port), timeout=1).close()
        self.assert_original_refund(record)
        config = OpsPort(self.owner / record["session_id"] / "ops.sqlite", record["candidates"][1], readonly=True)
        self.assertEqual(config.read()["receipts"], [config.receipt()])

    def test_writable_gateway_keeps_committed_session_when_reply_disconnects(self):
        with self.gateway(readonly=False) as (server, request), patch.object(server, "handle_error") as unhandled:
            payload = canonical(self.request)
            lookup = "/request/" + self.request["request_id"]
            with patch.object(AgentProduct, "create", side_effect=OSError("synthetic storage error")):
                self.assertEqual(request("/session", "POST", payload),
                                 (503, canonical({"error": "RECONCILE_REQUIRED"}), None))
            self.assertEqual(request(lookup), (404, canonical({"error": "NOT_FOUND"}), None))

            send_headers = server.RequestHandlerClass.end_headers
            disconnected = Event()

            def close_during_reply(handler):
                if handler.command == "POST" and not disconnected.is_set():
                    disconnected.set()
                    raise ConnectionAbortedError("synthetic disconnected peer during response")
                return send_headers(handler)

            with patch.object(server.RequestHandlerClass, "end_headers", close_during_reply):
                with self.assertRaises(RemoteDisconnected):
                    request("/session", "POST", payload)
            self.assertTrue(disconnected.is_set())
            status, body, _ = request(lookup)
            self.assertEqual(status, 200)
            record = json.loads(body)
            self.assertEqual(record["status"], "COMPLETED")
            status, witness, fingerprint = request("/witness/" + record["session_id"])
            self.assertEqual((status, fingerprint), (200, sha256(witness).hexdigest()))
            self.assertEqual(verify(witness, fingerprint)["status"], "VERIFIED_ANCHORED")
            unhandled.assert_not_called()

        self.assert_original_refund(record)
        config = OpsPort(self.owner / record["session_id"] / "ops.sqlite", record["candidates"][1], readonly=True)
        self.assertEqual(config.read()["receipts"], [config.receipt()])

    def test_refund_lost_acknowledgements_hold_replay_and_new_reservations(self):
        write_once = OrderPort.write_once
        refund_committed = Event()
        reply_dropped = Event()

        def lose_tool_acknowledgement(port):
            write_once(port)
            refund_committed.set()
            raise OSError("synthetic acknowledgement loss after refund commit")

        payload = canonical(self.request)
        lookup = "/request/" + self.request["request_id"]
        with self.gateway(readonly=False) as (server, request):
            end_headers = server.RequestHandlerClass.end_headers

            def drop_reply(handler):
                if handler.command == "POST" and refund_committed.is_set():
                    reply_dropped.set()
                    raise ConnectionAbortedError("synthetic client reply loss")
                return end_headers(handler)

            with (patch.object(OrderPort, "write_once", autospec=True, side_effect=lose_tool_acknowledgement) as write,
                  patch.object(server.RequestHandlerClass, "end_headers", drop_reply)):
                with self.assertRaises(RemoteDisconnected):
                    request("/session", "POST", payload)
            write.assert_called_once()
            self.assertTrue(reply_dropped.is_set())

        with AgentProduct(self.owner).open(readonly=True) as reader:
            record, witness = reader.lookup("request", self.request["request_id"])
            self.assertEqual(reader.reservation_counts(), (1, 1))
        self.assertIsNone(witness)
        self.assertEqual(record["status"], "RECONCILE_REQUIRED")
        self.assertEqual(record["provider_reservations"], 0)
        self.assertEqual(record["events"][-1]["data"], {"reason": "READBACK_REQUIRED_NO_REPLAY"})
        self.assertEqual([event["kind"] for event in record["events"]].count("WRITE_INTENT"), 1)
        folder = self.owner / record["session_id"]
        original_files = file_facts(self.owner)

        with (patch.object(AgentProduct, "reserve", side_effect=AssertionError("reserved after interruption")),
              patch.object(OrderPort, "write_once", side_effect=AssertionError("refund replay")),
              patch.object(OpsPort, "write_once", side_effect=AssertionError("configuration ran after interruption"))):
            with self.gateway(readonly=False) as (_, request):
                self.assertEqual(request(lookup), (200, canonical(record), None))
                self.assertEqual(request("/session", "POST", payload), (200, canonical(record), None))
                new_request = canonical(self.request | {"request_id": "different-refund"})
                self.assertEqual(request("/session", "POST", new_request),
                                 (409, canonical({"error": "SESSION_NOT_ADMITTED"}), None))
                self.assertEqual(request("/request/different-refund"),
                                 (404, canonical({"error": "NOT_FOUND"}), None))
                self.assertEqual(request("/witness/" + record["session_id"]),
                                 (404, canonical({"error": "NOT_FOUND"}), None))
                status, investigation, anchor = request("/investigation/" + record["session_id"])
        self.assertEqual((status, anchor), (200, sha256(investigation).hexdigest()))
        checked = verify(investigation, anchor)
        self.assertEqual(checked["status"], "VERIFIED_ANCHORED")
        self.assertEqual(checked["assessment"]["next"], "MANUAL_REVIEW_NO_REPLAY")
        self.assertEqual(checked["assessment"]["domains"][0]["effect"], "COMMITTED")
        self.assertFalse((folder / "ops.sqlite").exists())

        order = OrderPort(folder / "order.sqlite", record["candidates"][0], readonly=True)
        with closing(sqlite3.connect(order.path.as_uri() + "?mode=ro", uri=True)) as reader:
            reader.execute("PRAGMA query_only=ON")
            state, = reader.execute("SELECT payload FROM state").fetchone()
            receipts = reader.execute("SELECT operation, payload FROM receipts").fetchall()
        self.assertEqual(json.loads(state), order.updated())
        self.assertEqual([(operation, json.loads(raw)) for operation, raw in receipts],
                         [(order.effect["operation_id"], order.receipt())])
        with AgentProduct(self.owner).open(readonly=True) as reader:
            self.assertEqual(reader.reservation_counts(), (1, 1))
        self.assertEqual(file_facts(self.owner), original_files)

    def test_refund_session_ledger_busy_preserves_readback_and_blocks_replay(self):
        ledger = self.owner / "ledger.sqlite"
        ledger_and_lock = (ledger, self.owner / "writer.lock")
        write_uri = ledger.as_uri() + "?mode=rw"
        sqlite_errors = []
        connect = sqlite3.connect
        refund = OrderPort.write_once

        class CheckedWriter(sqlite3.Connection):
            def execute(self, sql, *args):
                try:
                    return super().execute(sql, *args)
                except sqlite3.OperationalError as error:
                    if sql == "BEGIN IMMEDIATE":
                        sqlite_errors.append(error.sqlite_errorname)
                    raise

        def bounded_writer(database, *args, **kwargs):
            if database == write_uri:
                kwargs.update(timeout=0.05, factory=CheckedWriter)
            return connect(database, *args, **kwargs)

        payload = canonical(self.request)
        lookup = "/request/" + self.request["request_id"]
        new_payload = canonical(self.request | {"request_id": "second-during-recovery"})
        busy = (503, canonical({"error": "RECONCILE_REQUIRED"}), None)
        denied = (409, canonical({"error": "SESSION_NOT_ADMITTED"}), None)
        with closing(connect(write_uri, uri=True, check_same_thread=False)) as contender:
            def commit_and_hold_ledger(port):
                refund(port)
                contender.execute("BEGIN IMMEDIATE")

            with self.gateway(readonly=False) as (_, request):
                with (patch.object(sqlite3, "connect", side_effect=bounded_writer),
                      patch.object(OrderPort, "write_once", autospec=True, side_effect=commit_and_hold_ledger) as write,
                      patch.object(OpsPort, "write_once", side_effect=AssertionError("unexpected configuration write"))):
                    self.assertEqual(request("/session", "POST", payload), busy)
                    status, raw, _ = request(lookup)
                    self.assertEqual(status, 200)
                    pending = json.loads(raw)
                    self.assertEqual(pending["status"], "RUNNING")
                    self.assertEqual([event["kind"] for event in pending["events"]].count("WRITE_INTENT"), 1)
                    self.assertEqual(pending["provider_reservations"], 0)
                    original = file_facts(self.owner, omit=ledger_and_lock)
                    self.assertEqual(request("/session", "POST", payload), busy)
                    self.assertEqual(request("/session", "POST", new_payload), denied)
                    self.assertEqual(request(lookup), (200, raw, None))
                    self.assertEqual(file_facts(self.owner, omit=ledger_and_lock), original)
                    write.assert_called_once()
                contender.rollback()
        self.assertEqual(sqlite_errors, ["SQLITE_BUSY"] * 3)

        with (patch.object(AgentProduct, "reserve", side_effect=AssertionError("new reservation after restart")),
              patch.object(OrderPort, "write_once", side_effect=AssertionError("unexpected refund retry")),
              patch.object(OpsPort, "write_once", side_effect=AssertionError("unexpected configuration write")),
              self.gateway(readonly=False) as (_, request)):
            status, raw, _ = request(lookup)
            self.assertEqual(status, 200)
            saved = json.loads(raw)
            self.assertEqual(saved["status"], "RECONCILE_REQUIRED")
            self.assertEqual(saved["session_id"], pending["session_id"])
            self.assertEqual(saved["events"][-1]["data"]["reason"], "INTERRUPTED_NO_REPLAY")
            self.assertEqual(request("/session", "POST", payload), (200, raw, None))
            self.assertEqual(request("/session", "POST", new_payload), denied)
            status, raw, anchor = request("/investigation/" + saved["session_id"])
        self.assertEqual((status, anchor), (200, sha256(raw).hexdigest()))
        assessment = verify(raw, anchor)["assessment"]
        self.assertEqual(assessment["domains"][0]["effect"], "COMMITTED")
        self.assertEqual(assessment["next"], "MANUAL_REVIEW_NO_REPLAY")
        self.assert_original_refund(saved)
        folder = self.owner / saved["session_id"]
        self.assertFalse((folder / "ops.sqlite").exists())
        self.assertEqual(file_facts(self.owner, omit=ledger_and_lock), original)
        with AgentProduct(self.owner).open(readonly=True) as reader:
            self.assertEqual(reader.reservation_counts(), (1, 1))
            self.assertEqual(reader.lookup("request", self.request["request_id"]), (saved, None))

    def test_writable_gateway_recovers_after_body_size_rejection(self):
        with self.gateway(readonly=False) as (_, request):
            before = request("/capability")
            self.assertEqual(before[0], 200)
            owner = json.loads(before[1])
            self.assertEqual(owner["remaining"], 1)
            valid = canonical(self.request | {"owner_id": owner["instance"]}).ljust(4096, b" ")
            self.assertEqual(len(valid), 4096)
            files = file_facts(self.owner, omit=(self.owner / "writer.lock",))
            path = "/request/" + self.request["request_id"]
            with patch.object(AgentProduct, "create") as create:
                self.assertEqual(request("/session", "POST", headers={
                    "Content-Length": str(len(valid) + 1), "Expect": "100-continue",
                }),
                                 (413, canonical({"error": "BODY_LIMIT"}), None))
                create.assert_not_called()
            self.assertEqual(request(path), (404, canonical({"error": "NOT_FOUND"}), None))
            self.assertEqual(request("/capability"), before)
            self.assertEqual(file_facts(self.owner, omit=(self.owner / "writer.lock",)), files)

            status, body, _ = request("/session", "POST", valid)
            self.assertEqual(status, 200)
            record = json.loads(body)
            self.assertEqual(record["status"], "COMPLETED")
            self.assertEqual(request(path), (200, body, None))

        self.assert_original_refund(record)
        config = OpsPort(self.owner / record["session_id"] / "ops.sqlite", record["candidates"][1], readonly=True)
        self.assertEqual(config.read()["receipts"], [config.receipt()])

    def test_writable_gateway_reports_stalled_upload_before_reservation(self):
        with self.gateway(readonly=False) as (server, request), patch.object(server, "handle_error") as unhandled:
            before = request("/capability")
            self.assertEqual(before[0], 200)
            owner_id = json.loads(before[1])["instance"]
            payload = canonical(self.request | {"owner_id": owner_id})
            path = "/request/" + self.request["request_id"]
            files = file_facts(self.owner, omit=(self.owner / "writer.lock",))

            with (patch.object(AgentProduct, "create", side_effect=AssertionError("incomplete upload reached business handling")) as create,
                  closing(HTTPConnection("127.0.0.1", server.server_port, timeout=12)) as client):
                client.request("POST", PREFIX + "/session", payload[:len(payload) // 2], headers={
                    "Authorization": "Bearer " + self.gateway_token, "Origin": ORIGIN,
                    "Content-Type": "application/json", "Content-Length": str(len(payload)),
                })
                response = client.getresponse()
                self.assertEqual((response.status, response.read()),
                                 (408, canonical({"error": "REQUEST_BODY_TIMEOUT"})))
                self.assertTrue(response.will_close)
                create.assert_not_called()

            with patch.object(AgentProduct, "create", side_effect=TimeoutError("synthetic business timeout")) as create:
                self.assertEqual(request("/session", "POST", payload),
                                 (503, canonical({"error": "RECONCILE_REQUIRED"}), None))
                create.assert_called_once()

            self.assertEqual(request("/capability"), before)
            self.assertEqual(request(path), (404, canonical({"error": "NOT_FOUND"}), None))
            self.assertEqual(file_facts(self.owner, omit=(self.owner / "writer.lock",)), files)
            status, body, _ = request("/session", "POST", payload)
            self.assertEqual(status, 200)
            record = json.loads(body)
            self.assertEqual(record["status"], "COMPLETED")
            self.assertEqual(request(path), (200, body, None))
            unhandled.assert_not_called()

        self.assert_original_refund(record)
        config = OpsPort(self.owner / record["session_id"] / "ops.sqlite", record["candidates"][1], readonly=True)
        self.assertEqual(config.read()["receipts"], [config.receipt()])

    def verify_current_readback(self, record, witness, databases):
        original_files = file_facts(self.owner)
        with AgentProduct(self.owner).open(readonly=True) as reader:
            self.assertEqual(reader.lookup("id", record["session_id"]), (record, witness))
            with patch.object(sqlite3, "connect", wraps=sqlite3.connect) as connect:
                report = reader.investigate(record)
            self.assertEqual([(call.args, call.kwargs) for call in connect.call_args_list], [
                ((database.as_uri() + "?mode=ro",), {"uri": True}) for database in databases
            ])
        raw = canonical(report)
        checked = verify(raw, sha256(raw).hexdigest())
        self.assertEqual(checked["status"], "VERIFIED_ANCHORED")
        self.assertEqual(checked["assessment"]["next"], "VERIFY_ORIGINAL_WITNESS")
        self.assertEqual(verify(witness, sha256(witness).hexdigest())["status"], "VERIFIED_ANCHORED")
        self.assertEqual(file_facts(self.owner), original_files)
        return report

    def test_investigation_linked_session_directory_opens_no_targets(self):
        record, witness = self.create_completed_session()
        folder = self.owner / record["session_id"]
        original = file_facts(folder)
        retained = folder.with_name("retained-session")
        folder.rename(retained)
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(retained), str(folder))
            self.addCleanup(folder.rmdir)
        else:
            folder.symlink_to(retained, target_is_directory=True)
            self.addCleanup(folder.unlink)

        report = self.verify_current_readback(record, witness, ())
        self.assertEqual([(row["error"], row["snapshot"]) for row in report["readings"]],
                         [("TARGET_UNREADABLE", None), ("TARGET_UNREADABLE", None)])
        self.assertEqual([row["effect"] for row in report["summary"]["domains"]], ["UNCONFIRMED", "UNCONFIRMED"])
        self.assertEqual(file_facts(retained), original)

    def test_investigation_shared_configuration_file_reads_only_order(self):
        record, witness = self.create_completed_session()
        folder = self.owner / record["session_id"]
        path = folder / "ops.sqlite"
        retained = folder / "ops.retained"
        path.rename(retained)
        os.link(retained, path)
        self.addCleanup(path.unlink)

        report = self.verify_current_readback(record, witness, (folder / "order.sqlite",))
        order, config = report["summary"]["domains"]
        self.assertEqual(order["effect"], "COMMITTED")
        self.assertEqual(config["effect"], "UNCONFIRMED")
        self.assertEqual(config["gaps"], ["TARGET_UNREADABLE"])
        self.assertIsNone(report["readings"][1]["snapshot"])

    def assert_incomplete_config_evidence(self, *, retain_receipt):
        record, witness = self.create_completed_session()
        folder = self.owner / record["session_id"]
        config = OpsPort(folder / "ops.sqlite", record["candidates"][1], readonly=True)
        with closing(sqlite3.connect(config.path.as_uri() + "?mode=rw", uri=True)) as db, db:
            if retain_receipt:
                db.execute("UPDATE state SET payload=? WHERE id=1", (canonical(config.initial()),))
            else:
                db.execute("DELETE FROM receipts")

        report = self.verify_current_readback(record, witness, (folder / "order.sqlite", config.path))
        order, assessed = report["summary"]["domains"]
        self.assertEqual(order["effect"], "COMMITTED")
        self.assertEqual(assessed["effect"], "STATE_RECEIPT_MISMATCH")
        self.assertEqual(assessed["gaps"], ["EFFECT_EVIDENCE_INCOMPLETE", "CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND"])
        self.assertEqual(report["readings"][1]["snapshot"], {
            "config": config.initial() if retain_receipt else config.updated(),
            "receipts": [config.receipt()] if retain_receipt else [],
        })

    def test_investigation_configuration_receipt_without_matching_state(self):
        self.assert_incomplete_config_evidence(retain_receipt=True)

    def test_investigation_configuration_state_without_receipt(self):
        self.assert_incomplete_config_evidence(retain_receipt=False)

    def test_investigation_refund_amount_disagrees_with_committed_receipt(self):
        record, witness = self.create_completed_session()
        folder = self.owner / record["session_id"]
        order = OrderPort(folder / "order.sqlite", record["candidates"][0], readonly=True)
        expected = order.updated()
        partial = expected | {"refunded_minor": expected["refunded_minor"] // 2}
        self.assertEqual(order.read(), {"order": expected, "receipts": [order.receipt()]})
        with closing(sqlite3.connect(order.path.as_uri() + "?mode=rw", uri=True)) as db, db:
            db.execute("UPDATE state SET payload=? WHERE id=1", (canonical(partial),))

        report = self.verify_current_readback(record, witness, (order.path, folder / "ops.sqlite"))
        refund, config = report["summary"]["domains"]
        self.assertEqual(refund["effect"], "STATE_RECEIPT_MISMATCH")
        self.assertEqual(refund["gaps"], ["EFFECT_EVIDENCE_INCOMPLETE", "CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND"])
        self.assertEqual(report["readings"][0]["snapshot"], {"order": partial, "receipts": [order.receipt()]})
        self.assertEqual(config["effect"], "COMMITTED")

    def read_file_verdict(self, path, anchor=None):
        options = [] if anchor is None else ["--expected-sha256", anchor]
        with redirect_stdout(StringIO()) as output:
            code = verify_file([str(path), *options])
        return code, json.loads(output.getvalue())

    def test_investigation_file_digest_checked_before_decoding(self):
        record, _ = self.create_completed_session()
        with AgentProduct(self.owner).open(readonly=True) as reader:
            raw = canonical(reader.investigate(record))
        path = self.owner_root / "investigation.json"
        path.write_bytes(raw)
        original_files = file_facts(self.owner_root)
        with patch.object(sqlite3, "connect", side_effect=AssertionError("file verifier opened a database")):
            with patch("runtime.runproof_runtime.effectwitness.competition_agent_verify.strict",
                       side_effect=AssertionError("digest mismatch reached JSON decoding")):
                self.assertEqual(self.read_file_verdict(path, "0" * 64),
                                 (3, {"status": "REJECTED", "reason": "WITNESS_DIGEST"}))
            code, result = self.read_file_verdict(path, sha256(raw).hexdigest())
        self.assertEqual((code, result["status"], result["session_id"]),
                         (0, "VERIFIED_ANCHORED", record["session_id"]))
        self.assertEqual(file_facts(self.owner_root), original_files)

    def test_file_verifier_rejects_ambiguous_json(self):
        samples = (
            (b'{"field":1,"field":2}', "DUPLICATE_KEY"),
            (b'{"field":NaN}', "NONFINITE_NUMBER"),
        )
        for raw, reason in samples:
            with self.subTest(reason=reason):
                path = self.owner_root / f"{reason}.json"
                path.write_bytes(raw)
                original_files = file_facts(self.owner_root)
                with patch.object(sqlite3, "connect", side_effect=AssertionError("file verifier opened a database")):
                    self.assertEqual(self.read_file_verdict(path, sha256(raw).hexdigest()),
                                     (3, {"status": "REJECTED", "reason": reason}))
                self.assertEqual(file_facts(self.owner_root), original_files)

    def saved_artifacts(self):
        record, witness = self.create_completed_session()
        with AgentProduct(self.owner).open(readonly=True) as reader:
            report = canonical(reader.investigate(record))
        return record["session_id"], {"witness": witness, "investigation": report}

    def test_saved_artifacts_verify_offline_with_or_without_digest(self):
        session_id, artifacts = self.saved_artifacts()
        folder = self.owner_root / "saved evidence"
        folder.mkdir()
        original_owner = file_facts(self.owner)
        entry_point = """
import sys

def deny_external_state(event, args):
    if event == "sqlite3.connect" or event.startswith("socket."):
        raise AssertionError(event)

sys.addaudithook(deny_external_state)
from runtime.runproof_runtime.effectwitness.competition_agent_verify_file import main
raise SystemExit(main())
"""
        for kind, raw in artifacts.items():
            path = folder / f"{kind}.json"
            path.write_bytes(raw)
            fingerprint = sha256(raw).hexdigest()
            for options, status in (([], "CONTENT_CHECKED_LOCAL"),
                                    (["--expected-sha256", fingerprint], "VERIFIED_ANCHORED")):
                with self.subTest(kind=kind, status=status):
                    checked = subprocess.run(
                        [sys.executable, "-B", "-c", entry_point, str(path), *options],
                        cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, timeout=15,
                    )
                    self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
                    result = json.loads(checked.stdout)
                    self.assertEqual((result["session_id"], result["sha256"], result["status"], result["issuer"]),
                                     (session_id, fingerprint, status, "NOT_ESTABLISHED"))
            self.assertEqual(path.read_bytes(), raw)
        self.assertEqual(file_facts(self.owner), original_owner)

    def test_saved_investigation_and_witness_verify_with_original_owner_absent(self):
        session_id, artifacts = self.saved_artifacts()
        saved = self.owner_root / "saved files"
        saved.mkdir()
        for kind, raw in artifacts.items():
            (saved / f"{kind}.json").write_bytes(raw)
        original_files = file_facts(saved)
        original_owner = file_facts(self.owner)
        retained = self.owner_root / "temporarily-unavailable"
        self.owner.rename(retained)
        try:
            self.assertFalse(self.owner.exists())
            with (patch.object(sqlite3, "connect", side_effect=AssertionError("offline file check opened SQLite")),
                  patch("socket.socket", side_effect=AssertionError("offline file check opened a socket"))):
                for kind, raw in artifacts.items():
                    with self.subTest(kind=kind):
                        path = saved / f"{kind}.json"
                        digest_of_file = sha256(raw).hexdigest()
                        code, verified = self.read_file_verdict(path, digest_of_file)
                        self.assertEqual((code, verified["status"], verified["session_id"], verified["issuer"]),
                                         (0, "VERIFIED_ANCHORED", session_id, "NOT_ESTABLISHED"))
                        code, checked = self.read_file_verdict(path)
                        self.assertEqual((code, checked["status"], checked["sha256"]),
                                         (0, "CONTENT_CHECKED_LOCAL", digest_of_file))
            self.assertFalse(self.owner.exists())
        finally:
            retained.rename(self.owner)
        self.assertEqual(file_facts(saved), original_files)
        self.assertEqual(file_facts(self.owner), original_owner)

    def test_saved_artifacts_reject_mutation_against_original_digest(self):
        _, artifacts = self.saved_artifacts()
        for kind, raw in artifacts.items():
            with self.subTest(kind=kind):
                path = self.owner_root / f"changed {kind}.json"
                path.write_bytes(raw + b"\n")
                self.assertEqual(self.read_file_verdict(path, sha256(raw).hexdigest()),
                                 (3, {"status": "REJECTED", "reason": "WITNESS_DIGEST"}))

    def test_saved_investigation_rejects_rebound_readbacks_and_receipts_after_rehash(self):
        session_id, artifacts = self.saved_artifacts()
        original = artifacts["investigation"]
        path = self.owner_root / "bound-investigation.json"
        path.write_bytes(original)
        code, checked = self.read_file_verdict(path, sha256(original).hexdigest())
        self.assertEqual((code, checked["status"], checked["session_id"]), (0, "VERIFIED_ANCHORED", session_id))
        files = file_facts(self.owner)

        for field, reason in (("environment", "READBACK_BINDING"), ("operation_id", "AUTHORITY_OPERATION"),
                              ("amount_minor", "INVESTIGATION_SUMMARY")):
            with self.subTest(field=field):
                report = json.loads(original)
                refund, config = report["readings"]
                receipt, = refund["snapshot"]["receipts"]
                if field == "environment":
                    refund[field] = config[field]
                elif field == "operation_id":
                    receipt[field] = config["operation"]
                else:
                    receipt[field] //= 2
                del report["content_sha256"]
                report["content_sha256"] = digest(report)
                changed = canonical(report)
                path.write_bytes(changed)
                self.assertEqual(self.read_file_verdict(path, sha256(changed).hexdigest()),
                                 (3, {"status": "REJECTED", "reason": reason}))
        self.assertEqual(file_facts(self.owner), files)

    def test_refreshed_investigations_require_their_own_saved_digest(self):
        record, witness = self.create_completed_session()
        original = file_facts(self.owner)
        with AgentProduct(self.owner).open(readonly=True) as reader:
            previous = reader.investigate(record)
            target = self.owner / record["session_id"] / "ops.sqlite"
            retained = self.owner_root / "retained-configuration.sqlite"
            target.rename(retained)
            try:
                current = reader.investigate(record)
            finally:
                retained.rename(target)
            self.assertEqual(reader.lookup("id", record["session_id"]), (record, witness))
        self.assertEqual(previous["session"], current["session"])
        self.assertEqual(previous["summary"]["domains"][1]["effect"], "COMMITTED")
        self.assertEqual(current["summary"]["domains"][1]["effect"], "UNCONFIRMED")
        self.assertEqual(current["readings"][1]["error"], "TARGET_ABSENT")
        originals = [canonical(previous), canonical(current)]
        expected = [sha256(raw).hexdigest() for raw in originals]
        self.assertNotEqual(expected[0], expected[1])
        for index, raw in enumerate(originals):
            file = self.owner_root / f"retained-report-{index}.json"
            file.write_bytes(raw)
            code, result = self.read_file_verdict(file, expected[index])
            self.assertEqual((code, result["status"], result["session_id"]),
                             (0, "VERIFIED_ANCHORED", record["session_id"]))
            self.assertEqual(self.read_file_verdict(file, expected[1 - index]),
                             (3, {"status": "REJECTED", "reason": "WITNESS_DIGEST"}))
        self.assertEqual(file_facts(self.owner), original)

    def test_saved_artifacts_reject_unproved_claims_after_rehash(self):
        _, artifacts = self.saved_artifacts()
        witness = json.loads(artifacts["witness"])
        witness["issuer"] = "INDEPENDENT_ISSUER"
        report = json.loads(artifacts["investigation"])
        del report["content_sha256"]
        report["summary"]["task_completion"] = "VERIFIED_COMPLETE"
        report["content_sha256"] = digest(report)
        for kind, value, reason in (("witness", witness, "WITNESS_CHAIN"),
                                    ("investigation", report, "INVESTIGATION_SUMMARY")):
            with self.subTest(kind=kind):
                raw = canonical(value)
                path = self.owner_root / f"rehashed {kind}.json"
                path.write_bytes(raw)
                self.assertEqual(self.read_file_verdict(path, sha256(artifacts[kind]).hexdigest()),
                                 (3, {"status": "REJECTED", "reason": "WITNESS_DIGEST"}))
                self.assertEqual(self.read_file_verdict(path, sha256(raw).hexdigest()),
                                 (3, {"status": "REJECTED", "reason": reason}))

    def rebuild_witness_chain(self, artifact, events):
        session = artifact["session"]
        session["events"] = []
        for event in events:
            append(session, event["kind"], event["origin"], event["data"])
        return canonical(artifact)

    def test_witness_rejects_receipt_and_tool_return_contradictions(self):
        _, raw = self.create_completed_session()
        self.assertEqual(verify(raw, sha256(raw).hexdigest())["status"], "VERIFIED_ANCHORED")
        for domain in ("order", "ops"):
            for count in (0, 2):
                with self.subTest(domain=domain, receipt_count=count):
                    artifact = json.loads(raw)
                    row = next(row for row in artifact["session"]["rounds"] if row["domain"] == domain)
                    row["after"]["receipts"] *= count
                    changed = canonical(artifact)
                    with self.assertRaisesRegex(ValueError, "^EFFECT_UNCONFIRMED$"):
                        verify(changed, sha256(changed).hexdigest())
        artifact = json.loads(raw)
        events = artifact["session"]["events"]
        effect = next(event for event in events if event["kind"] == "OPS_EFFECT")
        effect["data"]["status"] = "UNKNOWN_OUTCOME"
        altered = self.rebuild_witness_chain(artifact, events)
        with self.assertRaisesRegex(ValueError, "^WITNESS_CHAIN$"):
            verify(altered, sha256(altered).hexdigest())

    def test_witness_rejects_reordered_events_with_fresh_hashes(self):
        _, raw = self.create_completed_session()
        artifact = json.loads(raw)
        events = artifact["session"]["events"]
        index = next(i for i, event in enumerate(events) if event["kind"] == "AGENT_OBSERVATION")
        self.assertEqual(events[index + 1]["kind"], "AGENT_INTENT")
        events[index], events[index + 1] = events[index + 1], events[index]
        self.assertEqual(verify(raw, sha256(raw).hexdigest())["status"], "VERIFIED_ANCHORED")
        altered = self.rebuild_witness_chain(artifact, events)
        with self.assertRaisesRegex(ValueError, "^WITNESS_CHAIN$"):
            verify(altered, sha256(altered).hexdigest())

    def test_controller_requires_refund_and_refuses_writes_while_unknown(self):
        record, _ = self.create_completed_session()
        refund, config = record["candidates"]
        trusted = record["rounds"][0]["feedback"]
        first, second = observation(record, 1, None), observation(record, 2, trusted)
        refund_intent = tool_intent(refund, 1, digest(first))
        config_intent = tool_intent(config, 2, digest(second), trusted["sha256"])
        gate = ControllerGate()
        self.assertEqual(gate.admit(config_intent, second, trusted, record["candidates"]), "VERIFIED_FEEDBACK_REQUIRED")
        self.assertEqual(gate.admit(refund_intent, first, None, record["candidates"]), "APPROVED")
        self.assertEqual(gate.admit(refund_intent, first, None, record["candidates"]), "DUPLICATE_WRITE")

        gate.unknown = True
        self.assertEqual(gate.admit(refund_intent, first, None, record["candidates"]), "UNKNOWN_PENDING")
        self.assertEqual(gate.admit(config_intent, second, trusted, record["candidates"]), "UNKNOWN_PENDING")
        gate.unknown = False
        self.assertEqual(gate.admit(config_intent, second, trusted, record["candidates"]), "APPROVED")
        self.assertEqual(gate.admit(config_intent, second, trusted, record["candidates"]), "DUPLICATE_WRITE")

    def test_returned_config_write_requires_authoritative_effect(self):
        with AgentProduct(self.owner).open() as writer:
            with patch.object(OpsPort, "write_once", autospec=True, return_value=None) as report_return:
                record = writer.create(self.request)
            report_return.assert_called_once()
            self.assertEqual(writer.lookup("id", record["session_id"]), (record, None))
        self.assertEqual(record["status"], "RECONCILE_REQUIRED")
        self.assertEqual(record["events"][-1]["data"], {"reason": "EFFECT_UNCONFIRMED"})
        self.assertEqual([event["data"]["status"] for event in record["events"]
                          if event["kind"] == "OPS_EFFECT"], ["RETURNED"])
        self.assertEqual(record["rounds"][1]["after"]["receipts"], [])
        self.assert_original_refund(record)

        original_files = file_facts(self.owner)
        with (patch.object(OrderPort, "write_once", side_effect=AssertionError("refund replay")),
              patch.object(OpsPort, "write_once", side_effect=AssertionError("configuration replay")),
              AgentProduct(self.owner).open() as reopened):
            self.assertEqual(reopened.create(self.request), record)
            self.assertEqual(reopened.lookup("request", self.request["request_id"]), (record, None))
        with AgentProduct(self.owner).open(readonly=True) as reader:
            raw = canonical(reader.investigate(record))
        checked = verify(raw, sha256(raw).hexdigest())
        self.assertEqual(checked["status"], "VERIFIED_ANCHORED")
        self.assertEqual(checked["assessment"]["next"], "MANUAL_REVIEW_NO_REPLAY")
        self.assertEqual(checked["assessment"]["domains"][1]["effect"], "NO_EFFECT_OBSERVED")
        self.assertEqual(file_facts(self.owner), original_files)

    def test_request_for_other_owner_stops_before_reservation(self):
        other = self.owner_root / "other-owner"
        AgentProduct.initialize(other)
        with AgentProduct(self.owner).open(readonly=True) as reader:
            owner_id = reader.capability()["instance"]
        original_files = file_facts(self.owner_root)
        with AgentProduct(other).open() as writer:
            with self.assertRaisesRegex(Conflict, "^OWNER_CHANGED$"):
                writer.create(self.request | {"owner_id": owner_id})
            self.assertEqual(writer.lookup("request", self.request["request_id"]), (None, None))
        self.assertEqual(file_facts(self.owner_root), original_files)

    def test_reopen_missing_owner_creates_nothing(self):
        missing = self.owner_root / "not-saved"
        original_files = file_facts(self.owner_root)
        with self.assertRaisesRegex(ValueError, "^OWNER_REQUIRED$"):
            with AgentProduct(missing).open(readonly=True):
                self.fail("No saved run at this path")
        self.assertFalse(missing.exists())
        self.assertEqual(file_facts(self.owner_root), original_files)

    def test_reopen_ledger_in_wrong_named_directory_is_rejected(self):
        other = copytree(self.owner, self.owner_root / "wrong-directory")
        original_files = file_facts(self.owner_root)
        with self.assertRaisesRegex(sqlite3.DatabaseError, "^OWNER_BINDING$"):
            with AgentProduct(other).open(readonly=True):
                self.fail("The ledger belongs to its original owner directory")
        self.assertEqual(file_facts(self.owner_root), original_files)

    def test_reopen_linked_owner_stops_before_opening_ledger(self):
        original_files = file_facts(self.owner)
        linked = self.owner_root / "linked-owner"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(self.owner), str(linked))
            self.addCleanup(linked.rmdir)
        else:
            linked.symlink_to(self.owner, target_is_directory=True)
            self.addCleanup(linked.unlink)
        with (patch.object(sqlite3, "connect", side_effect=AssertionError("unexpected ledger open")),
              self.assertRaisesRegex(ValueError, "^OWNER_REPARSE$")):
            with AgentProduct(linked).open(readonly=True):
                self.fail("Linked owner directory was accepted")
        self.assertEqual(file_facts(self.owner), original_files)

    def test_reopen_hardlinked_ledger_stops_before_opening_database(self):
        original_files = file_facts(self.owner)
        other = self.owner_root / "other-owner"
        other.mkdir()
        linked_ledger = other / "ledger.sqlite"
        os.link(self.owner / "ledger.sqlite", linked_ledger)
        self.addCleanup(linked_ledger.unlink)
        with (patch.object(sqlite3, "connect", side_effect=AssertionError("unexpected ledger open")),
              self.assertRaisesRegex(ValueError, "^OWNER_HARDLINK$")):
            with AgentProduct(other).open(readonly=True):
                self.fail("Shared ledger file was accepted")
        self.assertEqual(file_facts(self.owner), original_files)
