"""Exercise the cross-domain Gateway with a fresh owner and a synthetic runner."""
from contextlib import closing, contextmanager
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from runtime.runproof_runtime.effectwitness import lab_cross_domain_contracts as contracts
from runtime.runproof_runtime.effectwitness import lab_cross_domain_projection as projection
from runtime.runproof_runtime.effectwitness import pge_select_verify
from runtime.runproof_runtime.effectwitness.lab_gateway import Gateway, PREFIX


ORIGIN = "http://127.0.0.1:4185"
TOKEN = "t" * 32
REVIEWED = "/reviewed/rpf-59"
CHECK_LEASE = """
from contextlib import closing
from pathlib import Path
import sys
from runtime.runproof_runtime.effectwitness import lab_cross_domain_contracts as contracts
from runtime.runproof_runtime.effectwitness.lab_cross_domain_projection import CrossDomainStore
from runtime.runproof_runtime.effectwitness.lab_store import LabError

contracts.WORK = Path(sys.argv[1])
try:
    with closing(CrossDomainStore(root=Path(sys.argv[2]))):
        raise SystemExit("second process acquired the active owner's lease")
except LabError as error:
    print(error.code)
"""


def persisted(root):
    # The OS lease file is held open on Windows while the store is active.
    return {path.name: (path.read_bytes(), path.stat().st_mtime_ns)
            for path in root.iterdir() if path.name != "gateway.lock" and path.is_file()}


class CrossDomainGatewayTests(unittest.TestCase):
    def setUp(self):
        self.scratch = Path(self.enterContext(TemporaryDirectory(prefix="cross-domain-"))).resolve()
        self.enterContext(patch.object(contracts, "WORK", self.scratch))
        self.physical = self.enterContext(patch.object(
            projection.CrossDomainStore, "_execute", side_effect=AssertionError("physical execution is disabled"),
        ))
        self.provider = self.enterContext(patch.object(
            contracts, "request", side_effect=AssertionError("provider calls are disabled"),
        ))
        self.addCleanup(self.physical.assert_not_called)
        self.addCleanup(self.provider.assert_not_called)
        self.entered, self.release = Event(), Event()
        self.runner = Mock(side_effect=self.pause_at_checkpoint)
        self.root = self.scratch / "owner"
        self.store = projection.CrossDomainStore(enabled=True, root=self.root, runner=self.runner)
        self.addCleanup(self.store.close)
        self.addCleanup(self.release.set)
        self.request_id = str(uuid4())
        self.body = {
            "mode": "RPF60_CONTROLLED_LIVE", "request_id": self.request_id,
            "nonce": self.store.nonce, "confirm_cost_and_simulation": True,
        }
        self.lookup = "/requests/" + self.request_id

    def pause_at_checkpoint(self):
        self.entered.set()
        if not self.release.wait(30):
            raise AssertionError("test did not release the synthetic runner")
        self.store.checkpoint()
        raise AssertionError("synthetic runner may only stop at its checkpoint")

    @contextmanager
    def gateway(self, store, *, reviewed_archive=None):
        attached = SimpleNamespace(cross_domain=store) if store is not None else None
        with Gateway(0, TOKEN, ORIGIN, attached, reviewed_archive=reviewed_archive) as server:
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
            worker.start()
            try:
                yield server.server_port
            finally:
                server.shutdown()
                worker.join(timeout=4)
                self.assertFalse(worker.is_alive())
        self.assertEqual(server.fileno(), -1)

    def request(self, port, path, *, body=None, headers=None):
        request_headers = {
            "Authorization": "Bearer " + TOKEN, "Origin": ORIGIN, "Content-Type": "application/json",
        } | (headers or {})
        verb = "GET" if body is None else "POST"
        with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as client:
            client.request(verb, PREFIX + "/cross-domain" + path,
                           None if body is None else contracts.canonical(body), headers=request_headers)
            reply = client.getresponse()
            return reply.status, reply.read(), reply.getheader("Content-Disposition")

    def result(self, port, path, status, **options):
        code, raw, attachment = self.request(port, path, **options)
        self.assertEqual(code, status, path)
        self.assertIsNone(attachment)
        return json.loads(raw)

    def rejected(self, port, path, status, reason, **options):
        self.assertEqual(self.result(port, path, status, **options)["error_code"], reason)

    def test_invalid_submissions_do_not_create_a_reservation(self):
        with self.gateway(self.store) as port, patch.object(self.store, "_gate", return_value={}) as gate:
            initial = self.result(port, "/capabilities", 200)
            self.assertTrue(initial["enabled"])
            self.assertEqual(initial["remaining_sessions"], 1)
            gate.reset_mock()
            for headers, status, reason in (
                ({"Authorization": ""}, 401, "AUTH_REQUIRED"),
                ({"Origin": "http://127.0.0.1:4187"}, 403, "ORIGIN_REJECTED"),
                ({"Sec-Fetch-Site": "cross-site"}, 403, "CROSS_SITE_REJECTED"),
                ({"Host": "localhost.invalid"}, 403, "HOST_REJECTED"),
                ({"Content-Type": "text/plain"}, 415, "JSON_CONTENT_TYPE_REQUIRED"),
            ):
                with self.subTest(reason=reason):
                    self.rejected(port, "/sessions", status, reason, body=self.body, headers=headers)
            self.rejected(port, "/sessions", 413, "BODY_SIZE_REJECTED", body={"x": "x" * 1200})
            self.rejected(port, "/sessions/not-valid", 404, "ROUTE_NOT_FOUND")
            self.rejected(port, "/unknown", 404, "ROUTE_NOT_FOUND")
            self.rejected(port, "/sessions", 400, "CONFIRMATION_CONTRACT_REQUIRED", body=self.body | {"path": "extra"})
            self.rejected(port, "/sessions", 400, "CONFIRMATION_CONTRACT_REQUIRED",
                          body=self.body | {"confirm_cost_and_simulation": False})
            self.rejected(port, "/sessions", 403, "NONCE_REJECTED", body=self.body | {"nonce": "wrong"})
            self.rejected(port, self.lookup, 404, "REQUEST_NOT_FOUND")
            gate.assert_not_called()
            self.assertEqual(self.result(port, "/capabilities", 200), initial)
        self.runner.assert_not_called()
        self.assertEqual({path.name for path in self.root.iterdir()}, {"gateway.lock"})

    def test_original_request_and_cancelled_session_survive_reopen(self):
        with self.gateway(self.store) as port, patch.object(self.store, "_gate", return_value={}):
            started = self.result(port, "/sessions", 202, body=self.body)
            self.assertTrue(self.entered.wait(5))
            session = "/sessions/" + started["session_id"]
            snapshot = persisted(self.root)
            self.assertEqual(self.result(port, self.lookup, 200), self.result(port, session, 200))
            self.assertEqual(self.result(port, "/sessions", 202, body=self.body)["session_id"], started["session_id"])
            self.rejected(port, "/sessions", 409, "REQUEST_ID_CONFLICT", body=self.body | {"nonce": "different"})
            self.rejected(port, "/sessions", 409, "SESSION_QUOTA_SPENT", body=self.body | {"request_id": str(uuid4())})
            self.rejected(port, session + "/witness", 409, "WITNESS_NOT_ISSUED")
            self.assertEqual(persisted(self.root), snapshot)
            pending = self.result(port, session + "/cancel", 200, body={})
            self.assertEqual((pending["status"], pending["cancel_requested"]), ("CANCEL_REQUESTED", True))
            self.release.set()
            self.store.thread.join(timeout=5)
            self.assertFalse(self.store.thread.is_alive())
            stopped = self.result(port, self.lookup, 200)
            self.assertEqual(stopped["status"], "CANCELLED")
            self.assertIsNone(stopped["witness"])
            self.rejected(port, session + "/witness", 409, "WITNESS_NOT_ISSUED")
        self.runner.assert_called_once_with()
        self.assertEqual(set(persisted(self.root)), {"session-reserved.json", "state.json"})
        self.store.close()
        reopened_files = persisted(self.root)
        with (closing(projection.CrossDomainStore(root=self.root)) as reopened,
              self.gateway(reopened) as port):
            self.assertEqual(self.result(port, self.lookup, 200), stopped)
            self.assertEqual(self.result(port, "/capabilities", 200)["remaining_sessions"], 0)
            self.assertIsNone(reopened.thread)
        self.assertEqual(persisted(self.root), reopened_files)

    def test_second_process_is_excluded_and_unfinished_snapshot_requires_readback(self):
        with self.gateway(self.store) as port, patch.object(self.store, "_gate", return_value={}):
            start = self.result(port, "/sessions", 202, body=self.body)
            self.assertTrue(self.entered.wait(5))
            self.assertEqual(self.result(port, self.lookup, 200)["status"], "RUNNING")
            snapshot = persisted(self.root)
            child = subprocess.run(
                [sys.executable, "-E", "-S", "-B", "-c", CHECK_LEASE, str(self.scratch), str(self.root)],
                cwd=contracts.ROOT, capture_output=True, text=True, timeout=12, check=True,
            )
            self.assertEqual(child.stdout.strip(), "GATEWAY_ALREADY_OWNED")
            self.assertEqual(persisted(self.root), snapshot)
            self.result(port, "/sessions/" + start["session_id"] + "/cancel", 200, body={})
            self.release.set()
        # Reopen the persisted state of an interrupted run, without killing a test worker.
        interrupted = self.scratch / "interrupted"
        interrupted.mkdir()
        for name, (raw, _) in snapshot.items():
            (interrupted / name).write_bytes(raw)
        self.store.close()
        self.runner.assert_called_once_with()
        with (closing(projection.CrossDomainStore(enabled=True, root=interrupted)) as reopened,
              self.gateway(reopened) as port):
            settled = persisted(interrupted)
            row = self.result(port, self.lookup, 200)
            self.assertEqual((row["session_id"], row["status"], row["error_code"], row["witness"]),
                             (start["session_id"], "RECONCILE_REQUIRED", "RESTART_WITH_UNRESOLVED_EXECUTION", None))
            self.assertEqual(self.result(port, "/capabilities", 200)["remaining_sessions"], 0)
            self.rejected(port, "/sessions/" + start["session_id"] + "/witness", 409, "WITNESS_NOT_ISSUED")
            self.rejected(port, "/sessions", 409, "SESSION_QUOTA_SPENT", body=self.body | {"request_id": str(uuid4())})
            self.assertEqual(persisted(interrupted), settled)
            self.assertIsNone(reopened.thread)
        self.assertEqual(settled["session-reserved.json"][0], snapshot["session-reserved.json"][0])

    def test_reviewed_routes_reject_unverified_bytes_and_current_source_mismatch(self):
        path = contracts.ROOT / "spikes/rpf-59/cross-domain-selection-evidence.json"
        original = path.read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(sha256(original).hexdigest(), projection.REVIEWED_SHA)
        copy = self.scratch / "reviewed.json"
        with self.gateway(self.store) as port, patch.object(projection, "REVIEWED_PATH", copy):
            for route in (REVIEWED, REVIEWED + "/witness"):
                self.rejected(port, route, 409, "REVIEWED_WITNESS_UNAVAILABLE")
            copy.write_bytes(original + b" ")
            for route in (REVIEWED, REVIEWED + "/witness"):
                self.rejected(port, route, 409, "REVIEWED_WITNESS_DIGEST")
            for checkout_bytes in (original, original.replace(b"\n", b"\r\n")):
                copy.write_bytes(checkout_bytes)
                with (patch.object(pge_select_verify.c, "sources", return_value={}),
                      patch.object(pge_select_verify, "verify_bytes", wraps=pge_select_verify.verify_bytes) as verify):
                    for route in (REVIEWED, REVIEWED + "/witness"):
                        self.rejected(port, route, 409, "REVIEWED_SOURCE_MISMATCH")
                    self.assertEqual(verify.call_count, 2)
                    for call in verify.call_args_list:
                        self.assertEqual(call.args, (original, projection.REVIEWED_SHA))
                self.assertEqual(copy.read_bytes(), checkout_bytes)
            capability = self.result(port, "/capabilities", 200)
            self.assertEqual((capability["enabled"], capability["remaining_sessions"]), (False, 0))
            self.rejected(port, "/sessions", 409, "SOURCE_KEY_SDK_JDK_OR_PREFLIGHT_UNAVAILABLE", body=self.body)
        self.runner.assert_not_called()
        self.assertEqual(persisted(self.root), {})

    def test_reviewed_only_gateway_serves_one_snapshot_and_rejects_writes(self):
        witness = b'{"synthetic":"reviewed"}\n'
        summary = {"source": "REVIEWED", "witness": {"sha256": sha256(witness).hexdigest(), "bytes": len(witness)}}
        with self.gateway(None, reviewed_archive=(summary, witness)) as port:
            self.rejected(port, REVIEWED, 401, "AUTH_REQUIRED", headers={"Authorization": ""})
            self.assertEqual(self.result(port, REVIEWED, 200), summary)
            self.assertEqual(self.request(port, REVIEWED + "/witness"),
                             (200, witness, 'attachment; filename="effectwitness.json"'))
            self.assertEqual(self.result(port, "/capabilities", 200), {
                "schema_version": projection.SCHEMA, "enabled": False, "reason": "REVIEWED_ONLY", "remaining_sessions": 0,
            })
            self.rejected(port, "/sessions", 409, "REVIEWED_ONLY", body=self.body)
            self.rejected(port, self.lookup, 409, "REVIEWED_ONLY")
            self.rejected(port, REVIEWED + "/witness?other=1", 409, "REVIEWED_ONLY")
            self.assertEqual(self.result(port, REVIEWED, 200), summary)
        self.runner.assert_not_called()
        self.assertEqual(persisted(self.root), {})


if __name__ == "__main__":
    unittest.main()
