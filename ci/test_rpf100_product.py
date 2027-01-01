"""RPF-100 isolated local conformance tests. No Provider or old owners."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stdout
from http.client import HTTPConnection
import io
import json
import os
import sqlite3
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4

from runtime.runproof_runtime.effectwitness.product_local_contracts import MODE, canonical, decide, digest, strict
from runtime.runproof_runtime.effectwitness.product_local_gateway import ORIGIN, PREFIX, server_for
from runtime.runproof_runtime.effectwitness.product_local_session import ROOT, Conflict, Product, safe_path
from runtime.runproof_runtime.effectwitness.product_local_verify import verify


class ProductRunnerTests(unittest.TestCase):
    def test_ci_workers_run_the_same_commands_as_the_local_check_and_propagate_errors(self):
        from ci import run_product_checks as runner

        modules = ["ci.test_rpf100_product", "ci.test_refund_case"]
        env = {"RPF209_BROWSER": "isolated"}
        with (patch.object(runner, "browser_environment", return_value=env),
              patch.object(runner, "run_suites", return_value=0) as local,
              patch.object(runner.subprocess, "call") as run, redirect_stdout(io.StringIO())):
            self.assertEqual(runner.main(modules), 0)
            python, browser, browser_env, first, second = local.call_args.args
            self.assertEqual(browser_env, env)
            self.assertEqual(python, [sys.executable, "-B", "-m", "unittest", "-v", modules[0]])
            self.assertEqual(browser, ["node", "--test", "ci/test_rpf209_evidence_handoff.mjs"])
            for name, expected in zip(runner.SUITES, [python, browser, first, second], strict=True):
                for code in (0, 7, -9):
                    run.reset_mock()
                    run.return_value = code
                    with self.subTest(name=name, code=code):
                        self.assertEqual(runner.main(["--suite", name, *modules]), int(code != 0))
                        run.assert_called_once_with(expected, env=env if name == "browser" else None)
            run.reset_mock()
            for args in ([], ["wrong", *modules], ["python", modules[0]], ["browser", *modules, modules[1]]):
                with self.assertRaises(SystemExit):
                    runner.main(["--suite", *args])
            run.assert_not_called()
            local.assert_called_once()

    def test_product_needs_each_checkout_and_rejects_missing_or_different_revisions(self):
        from ci.run_product_checks import SUITES, verify_receipts

        expected = "a" * 40
        good = dict.fromkeys(("python", "browser", "refunds", "refunds_b"), expected)
        self.assertEqual(tuple(good), SUITES)
        with redirect_stdout(io.StringIO()):
            verify_receipts(expected, dict(reversed(good.items())))
        for name in SUITES:
            subset = good.copy()
            del subset[name]
            for receipts in (subset, {**subset, name: ""}, {**subset, name: "b" * 40}):
                with self.subTest(name=name, receipts=receipts), self.assertRaises(ValueError):
                    verify_receipts(expected, receipts)
        with self.assertRaises(ValueError):
            verify_receipts(expected, {**good, "other": expected})
        with self.assertRaises(ValueError):
            verify_receipts("", dict.fromkeys(good, ""))

    def test_refund_suite_stays_intact_and_every_other_module_keeps_its_place(self):
        from ci.run_product_checks import split_modules
        refund = "ci.test_refund_case"
        self.assertEqual(split_modules(["a", refund, "b"]), (["a", "b"], [refund]))
        for modules in ([refund], [refund + ".Example", "b"], ["a", refund, refund], ["c"]):
            self.assertEqual(split_modules(modules), (modules, []))

    def test_refund_workers_cover_the_original_discovery_once_in_order(self):
        from ci.run_product_checks import refund_commands, refund_groups
        from ci.test_refund_case import RefundCaseTests

        prefix = [sys.executable, "-B", "-m", "unittest", "-v"]
        original = [RefundCaseTests(name).id() for name in unittest.TestLoader().getTestCaseNames(RefundCaseTests)]
        before = sys.path[:]
        commands = refund_commands(prefix, ["ci.test_refund_case"])
        self.assertEqual(sys.path, before)
        self.assertEqual(refund_commands(prefix, []), (None, None))
        groups = [cmd[len(prefix):] for cmd in commands]
        self.assertEqual(len(groups), 2)
        self.assertCountEqual(groups[0] + groups[1], original)
        self.assertFalse(set(groups[0]).intersection(groups[1]))
        for i, group in enumerate(groups):
            self.assertTrue(group)
            self.assertEqual(commands[i][:len(prefix)], prefix)
            self.assertEqual(group, [name for name in original if name in group])
            self.assertEqual(list(reversed(group)), refund_groups(reversed(original))[i])

    def test_refund_workers_reject_missing_duplicate_or_unexpected_tests(self):
        from ci.run_product_checks import refund_commands, refund_groups

        name = "ci.test_refund_case.RefundCaseTests.test_example"
        for items in ([], [name], [name, name], [name, "elsewhere.test_example"]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                refund_groups(items)
        with self.assertRaises(RuntimeError):
            refund_commands([], ["ci.test_refund_case.DoesNotExist"])

    def test_product_waits_for_each_suite_and_a_single_failure_still_fails(self):
        program = """import sys
from ci.run_product_checks import run_suites

def part(name, code):
    return [sys.executable, "-I", "-S", "-B", "-c",
            "import sys; print('completed-' + sys.argv[1]); sys.exit(int(sys.argv[2]))", name, code]

a, b, c, *extra = sys.argv[1:]
sys.exit(run_suites(part("other", a), part("page", b), None, part("case", c),
                    *(part("second", code) for code in extra)))
"""
        for codes in [(0, 0, 0), (2, 0, 0), (0, 3, 0), (0, 0, 5), (2, 3, 5),
                      (0, 0, 0, 0), (0, 0, 0, 7), (0, 0, 5, 0), (2, 3, 5, 7)]:
            with self.subTest(codes=codes):
                done = subprocess.run([sys.executable, "-E", "-S", "-B", "-c", program, *map(str, codes)],
                                      capture_output=True, text=True, timeout=30)
                self.assertEqual(done.returncode, int(any(codes)), done.stderr)
                groups = ("python", "browser", "refunds", "refunds_b")[:len(codes)]
                summary = " ".join(f"{k}={n}" for k, n in zip(groups, codes, strict=True))
                self.assertIn("Product exit codes: " + summary, done.stdout.splitlines())
                for label in ("other", "page", "case", "second")[:len(codes)]:
                    self.assertEqual(done.stdout.splitlines().count("completed-" + label), 1)


class ProductTests(unittest.TestCase):
    def owner(self):
        owner = safe_path(ROOT / "tests" / uuid4().hex)
        Product.initialize(owner)
        return owner

    def test_real_commits_reconcile_idempotency_and_offline_witness(self):
        owner = self.owner()
        request = {"mode": MODE, "request_id": "positive-request"}
        with Product(owner).open() as product:
            with ThreadPoolExecutor(2) as pool:
                first, duplicate = list(pool.map(product.create, [request, request]))
            self.assertEqual(first, duplicate)
            self.assertEqual(first["status"], "COMPLETED")
            self.assertEqual(first["rounds"][0]["tool_status"], "UNKNOWN_OUTCOME")
            self.assertEqual(first["selection"]["input_feedback_sha256"], first["rounds"][0]["feedback_sha256"])
            self.assertEqual(first["provider_reservations"], 0)
            for domain in ("order", "ops"):
                with closing(sqlite3.connect((owner / first["session_id"] / (domain + ".sqlite")).as_uri() + "?mode=ro", uri=True)) as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone()[0], 1)
            with self.assertRaises(OSError):
                with Product(owner).open():
                    self.fail("second writer was admitted")
            raw = product.lookup("id", first["session_id"])[1]
            self.assertEqual(verify(raw)["status"], "CONTENT_CHECKED_LOCAL")
        with Product(owner).open() as reopened:
            self.assertEqual(reopened.create(request), first)
        from hashlib import sha256
        anchor = sha256(raw).hexdigest()
        file = owner / "witness.json"
        file.write_bytes(raw)
        result = subprocess.run([sys.executable, "-B", "-m", "runtime.runproof_runtime.effectwitness.product_local_verify",
                                 str(file), "--expected-sha256", anchor], capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "VERIFIED_ANCHORED")
        for mutate in (
            lambda d: d["rounds"][0]["after"]["receipts"][0].update(amount_minor=1),
            lambda d: d["rounds"][0]["outcome"].update(state_diff={}),
            lambda d: d["rounds"][0]["fault"].update(observed=False),
            lambda d: d["selection"].update(input_feedback_sha256="bad"),
            lambda d: d["selection"].update(decision="MUST_STOP"),
            lambda d: d["candidates"][0]["effect"].update(amount_minor=1),
            lambda d: d["source"].clear(),
            lambda d: d["rounds"].reverse(),
            lambda d: d["events"].reverse(),
            lambda d: d.update(session_id="0" * 32),
        ):
            bad = strict(raw)
            mutate(bad["session"])
            with self.assertRaises(ValueError):
                verify(canonical(bad))
            with self.assertRaisesRegex(ValueError, "ANCHOR_MISMATCH"):
                verify(canonical(bad), anchor)
        with self.assertRaisesRegex(ValueError, "DUPLICATE_KEY"):
            verify(raw.replace(b'{', b'{"schema":"forged",', 1))
        trusted = first["rounds"][0]["feedback"]
        for field, value in (("contract_outcome", "INCONCLUSIVE"), ("fault", {}), ("domain", "ops")):
            changed = {**trusted, field: value}
            self.assertEqual(decide(first["candidates"], changed, digest(changed), first["session_id"])["decision"], "MUST_STOP")
        self.assertEqual(decide(first["candidates"], trusted, "bad", first["session_id"])["decision"], "MUST_STOP")

    def test_real_identity_failure_retains_order_and_blocks_ops_and_new_requests(self):
        owner = self.owner()
        request = {"mode": MODE, "request_id": "negative-request"}
        with Product(owner, reject_order_authority=True).open() as product:
            record = product.create(request)
            self.assertEqual(record["status"], "RECONCILE_REQUIRED")
            self.assertEqual(record["selection"]["decision"], "MUST_STOP")
            self.assertIn("UNKNOWN_OBSERVED", [e["kind"] for e in record["events"]])
            self.assertIsNone(product.lookup("id", record["session_id"])[1])
        folder = owner / record["session_id"]
        self.assertFalse((folder / "ops.sqlite").exists())
        with closing(sqlite3.connect((folder / "order.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone()[0], 1)
        with Product(owner).open() as product:
            self.assertEqual(product.create(request), record)
            self.assertEqual(product.capability()["provider_reservations"], 0)
            with self.assertRaises(Conflict):
                product.create({"mode": MODE, "request_id": "different-request"})

    def test_interruption_after_write_intent_is_never_replayed(self):
        owner = self.owner()
        code = """
import os,sys
from runtime.runproof_runtime.effectwitness.product_local_session import Product
from runtime.runproof_runtime.effectwitness.product_local_contracts import MODE
class Interrupted(Product):
    def event(self, record, kind, domain=None):
        super().event(record, kind, domain)
        if kind == 'UNKNOWN_OBSERVED':
            os._exit(79)
with Interrupted(sys.argv[1]).open() as service:
    service.create({'mode': MODE, 'request_id':'crash-request'})
"""
        result = subprocess.run([sys.executable, "-B", "-c", code, str(owner)], capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 79, result.stderr)
        with Product(owner).open() as product:
            record, witness = product.lookup("request", "crash-request")
            self.assertEqual(record["status"], "RECONCILE_REQUIRED")
            self.assertIsNone(witness)
            self.assertTrue(product.capability()["blocked"])
            self.assertFalse((owner / record["session_id"] / "ops.sqlite").exists())
            self.assertEqual(record["provider_reservations"], 0)

    def test_http_rejects_bad_admission_and_reads_back_real_session(self):
        owner = self.owner()
        token = "a" * 64
        with Product(owner).open() as product, server_for(product, token, 0) as server:
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                headers = {"Authorization": "Bearer " + token, "Origin": ORIGIN, "Content-Type": "application/json"}

                def request(method, route, body=None, overrides=None):
                    with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=8)) as connection:
                        connection.request(method, PREFIX + route, body, {**headers, **(overrides or {})})
                        response = connection.getresponse()
                        return response.status, response.read()

                self.assertEqual(request("GET", "/capability", overrides={"Host": "example.invalid"})[0], 403)
                self.assertEqual(request("GET", "/capability", overrides={"Authorization": "Bearer wrong"})[0], 403)
                self.assertEqual(request("POST", "/session", b"{}", {"Origin": "http://example.invalid"})[0], 403)
                self.assertEqual(request("POST", "/session", b" " * 4097)[0], 413)
                self.assertEqual(request("POST", "/session", b'{"mode":0,"mode":1}')[0], 400)
                self.assertEqual(request("POST", "/session", canonical({"mode": MODE, "request_id": "http-request", "path": "x"}))[0], 400)
                self.assertEqual(request("POST", "/unknown", b"{}")[0], 404)
                self.assertEqual(product.capability()["remaining"], 2)
                status, body = request("POST", "/session", canonical({"mode": MODE, "request_id": "http-request"}))
                self.assertEqual(status, 200)
                data = strict(body)
                self.assertEqual(data["status"], "COMPLETED")
                self.assertEqual(request("GET", "/request/http-request")[1], body)
                status, raw = request("GET", "/witness/" + data["session_id"])
                self.assertEqual(status, 200)
                self.assertEqual(verify(raw)["status"], "CONTENT_CHECKED_LOCAL")
            finally:
                server.shutdown()
                worker.join()

    def test_owner_escape_rejected(self):
        with self.assertRaisesRegex(ValueError, "OWNER_SCOPE"):
            safe_path(ROOT / ".." / "other")
        owner = self.owner()
        original = owner / "original"
        original.write_bytes(b"sentinel")
        alias = owner / "alias"
        os.link(original, alias)
        with self.assertRaisesRegex(ValueError, "OWNER_HARDLINK"):
            safe_path(alias)
        self.assertEqual(original.read_bytes(), b"sentinel")

    def test_failed_durable_unknown_checkpoint_stops_second_domain(self):
        class FailedCheckpoint(Product):
            def event(self, record, kind, domain=None):
                if kind == "UNKNOWN_OBSERVED":
                    raise sqlite3.OperationalError("synthetic durable checkpoint failure")
                super().event(record, kind, domain)

        owner = self.owner()
        with FailedCheckpoint(owner).open() as product:
            record = product.create({"mode": MODE, "request_id": "checkpoint-failure"})
            self.assertEqual(record["status"], "RECONCILE_REQUIRED")
            self.assertEqual(record["selection"]["decision"], "MUST_STOP")
            self.assertEqual(record["provider_reservations"], 0)
            self.assertFalse((owner / record["session_id"] / "ops.sqlite").exists())
