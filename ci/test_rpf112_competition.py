"""Admission checks and one isolated two-domain competition test."""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
import sqlite3
import unittest
from unittest.mock import patch
from uuid import uuid4

from runtime.runproof_runtime.effectwitness import rpf112_competition_gateway as light
from runtime.runproof_runtime.effectwitness.local_demo_gateway import BROWSER_PORT, available_server
from runtime.runproof_runtime.effectwitness.product_local_contracts import MODE, canonical
from runtime.runproof_runtime.effectwitness.product_local_gateway import ORIGIN, PREFIX, server_for
from runtime.runproof_runtime.effectwitness.product_local_session import ROOT, Conflict, safe_path
from runtime.runproof_runtime.effectwitness.product_local_verify import verify
from runtime.runproof_runtime.effectwitness.rpf112_competition_gateway import CompetitionProduct, competition_owner


class CompetitionTests(unittest.TestCase):
    def test_gateway_keeps_automatic_port_distinct_from_browser_port(self):
        pending = []

        def assign(instance, address, _handler):
            self.assertEqual(address, ("127.0.0.1", 0))
            close.assert_not_called()
            instance.server_port = BROWSER_PORT if not pending else 49231
            pending.append(instance)

        with (patch("http.server.HTTPServer.__init__", autospec=True, side_effect=assign),
              patch("http.server.HTTPServer.server_close", autospec=True) as close):
            with available_server(None, "a" * 64) as chosen:
                self.assertIs(chosen, pending[1])
                self.assertEqual(chosen.server_port, 49231)
                close.assert_called_once_with(pending[0])
            self.assertEqual(close.call_count, 2)

    def test_light_transport_confirms_a_listener_before_claiming_an_owner(self):
        nonce = "1" * 32
        for option, chosen in (([], "server_for"), (["--auto-port"], "available_server")):
            with (self.subTest(option=option), patch.dict(light.os.environ, {"RPF100_GATEWAY_TOKEN": "a" * 64}),
                  patch("sys.argv", ["light", "--nonce", nonce, *option]),
                  patch.object(light, "available_server") as automatic,
                  patch.object(light, "server_for") as fixed,
                  patch.object(light, "claim_owner") as claim,
                  patch.object(light, "CompetitionProduct") as product):
                listener, unused = (automatic, fixed) if chosen == "available_server" else (fixed, automatic)
                listener.side_effect = PermissionError("port reserved")
                with self.assertRaises(PermissionError):
                    light.main()
                claim.assert_not_called()
                product.assert_not_called()

                listener.side_effect = None
                server = listener.return_value.__enter__.return_value
                opened = product.return_value.open.return_value.__enter__.return_value

                def claim_after_binding(key):
                    listener.return_value.__enter__.assert_called_once()
                    return key

                claim.side_effect = claim_after_binding

                def serve():
                    bound, _ = listener.call_args.args
                    self.assertIs(bound.product, opened)

                server.serve_forever.side_effect = serve
                light.main()
                unused.assert_not_called()
                claim.assert_called_once_with(nonce)
                product.assert_called_once_with(nonce)
                server.serve_forever.assert_called_once_with()
                listener.return_value.__exit__.assert_called_once()

    def test_only_exact_nonce_is_admitted(self):
        nonce = "a" * 32
        self.assertEqual(competition_owner(nonce), ROOT / f"competition-rpf112-{nonce}")
        for wrong in ("live", str(ROOT / "live"), "../live", nonce.upper(), nonce + "\n"):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, "COMPETITION_NONCE_REQUIRED"):
                competition_owner(wrong)

    def test_missing_http_admission_never_calls_product(self):
        token = "a" * 64
        # Exercise the original HTTP handler with real request bytes and no extra listener.
        with patch("http.server.HTTPServer.__init__", autospec=True, return_value=None) as init:
            server_for(None, token)
        handler_type = init.call_args.args[2]
        body = canonical({"mode": MODE, "request_id": "competition-http"})
        for origin, auth in (("", token), (ORIGIN, ""), ("http://wrong.invalid", token)):
            headers = f"Host: 127.0.0.1:8780\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n"
            if origin:
                headers += f"Origin: {origin}\r\n"
            if auth:
                headers += f"Authorization: Bearer {auth}\r\n"
            handler = object.__new__(handler_type)
            handler.rfile = BytesIO(f"POST {PREFIX}/session HTTP/1.1\r\n{headers}\r\n".encode() + body)
            handler.wfile = BytesIO()
            handler.client_address = ("127.0.0.1", 1)
            handler.server = type("Server", (), {"server_port": 8780})()
            handler.handle_one_request()
            self.assertTrue(handler.wfile.getvalue().startswith(b"HTTP/1.0 403"))

    def test_budget_duplicate_and_cross_source_witness(self):
        owner = safe_path(ROOT / "tests" / f"rpf112-{uuid4().hex}")
        CompetitionProduct.initialize(owner)
        request = {"mode": MODE, "request_id": "competition-test"}
        with CompetitionProduct(owner).open() as product:
            self.assertEqual(product.capability()["remaining"], 1)
            record = product.create(request)
            self.assertEqual(record["status"], "COMPLETED")
            self.assertEqual(product.create(request), record)
            self.assertEqual(product.capability()["remaining"], 0)
            self.assertEqual(product.capability()["provider_reservations"], 0)
            with self.assertRaises(Conflict):
                product.create({**request, "request_id": "not-admitted"})
            raw = product.lookup("id", record["session_id"])[1]
        for domain in ("order", "ops"):
            db_uri = (owner / record["session_id"] / f"{domain}.sqlite").as_uri() + "?mode=ro"
            with closing(sqlite3.connect(db_uri, uri=True)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone()[0], 1)
        anchor = sha256(raw).hexdigest()
        self.assertEqual(verify(raw, anchor)["status"], "VERIFIED_ANCHORED")
        with self.assertRaisesRegex(ValueError, "ANCHOR_MISMATCH"):
            verify(raw, "0" * 64)
        for field, changed in (("session_id", "0" * 32), ("source", {})):
            candidate = json.loads(raw)
            candidate["session"][field] = changed
            changed_bytes = canonical(candidate)
            with self.assertRaises(ValueError):
                verify(changed_bytes, sha256(changed_bytes).hexdigest())
