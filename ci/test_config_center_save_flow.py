"""Protect single dispatch, the exact proposal binding, and independent readback."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import Mock, patch

from ci.test_config_center_save_evidence import mysql_observations, write_json
from integrations.config_center.save_evidence import InvalidEvidence
from integrations.config_center import save_flow
from integrations.config_center.save_flow import (
    READY, REPLIED, RETRY, SAVE, UNKNOWN, SaveFlow, _sdk_message, _write_intent_sha256, proposal_for,
)
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


class ConfigCenterSaveFlowTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.intent, self.snapshot = mysql_observations()
        for evidence in (self.intent, self.snapshot):
            evidence["operation"]["intentSha256"] = "aee69933b954f716d09491664f6a1e1922850b411c5c7deb7d579410becd3d82"
        self.intent_pin = write_json(self.folder / "intent.json", self.intent)
        self.body = {key: self.intent["operation"][key] for key in ("app", "env", "key")}
        self.body.update(value="fixture", expectedVersion=1)
        self.body_pin = write_json(self.folder / "original-request.json", self.body)

    def flow(self):
        return SaveFlow(self.folder, self.intent_pin, self.body_pin)

    def test_dispatch_uses_pinned_number_and_bytes_after_the_claim(self):
        flow = self.flow()
        self.assertEqual(flow.observation()["state"], READY)

        def send(number, body):
            self.assertTrue((self.folder / "dispatch-claim.json").is_file())
            self.assertEqual(number, "original")
            self.assertEqual(sha256(body).hexdigest(), self.body_pin)
            return 200

        transport = Mock(side_effect=send)
        result = flow.submit(proposal_for(flow.observation(), SAVE), transport)
        self.assertEqual(result, {"decision": "DISPATCHED", "state": REPLIED, "httpStatus": 200})
        self.assertEqual(self.flow().observation()["state"], REPLIED)
        transport.assert_called_once()

    def test_changed_body_or_unbound_proposal_is_refused_before_send(self):
        flow = self.flow()
        view = flow.observation()
        transport = Mock()
        for proposal in (proposal_for(view | {"requestNumber": "elsewhere"}, SAVE),
                         proposal_for(view | {"state": UNKNOWN}, SAVE),
                         proposal_for(view, RETRY)):
            with self.subTest(proposal=proposal):
                self.assertEqual(flow.submit(proposal, transport)["decision"], "REFUSED")
        transport.assert_not_called()
        self.assertFalse((self.folder / "dispatch-claim.json").exists())
        self.body["expectedVersion"] = 2
        correct_digest_of_wrong_body = write_json(self.folder / "original-request.json", self.body)
        with self.assertRaisesRegex(InvalidEvidence, "FILE_DIGEST_MISMATCH"):
            self.flow()
        with self.assertRaisesRegex(ValueError, "ORIGINAL_REQUEST_SCOPE_MISMATCH"):
            SaveFlow(self.folder, self.intent_pin, correct_digest_of_wrong_body)

    def test_body_with_different_intent_is_rejected_with_its_own_correct_digest(self):
        for name in ("value", "description", "operator", "reason"):
            with self.subTest(field=name):
                changed = self.body | {name: "another value"}
                pin = write_json(self.folder / "original-request.json", changed)
                with self.assertRaisesRegex(ValueError, "^ORIGINAL_REQUEST_INTENT_MISMATCH$"):
                    SaveFlow(self.folder, self.intent_pin, pin)
                self.assertFalse((self.folder / "dispatch-claim.json").exists())

    def test_write_intent_matches_configcenter_utf16_vectors(self):
        upstream = dict(app="Demo", env="dev ", key="café", value="v😀", description="", expectedVersion=9,
                        operator="writer", reason=None)
        raw_units = dict(app="settings", env="isolated", key="char", value="a\ud800z", expectedVersion=1,
                         reason="line\n\\u001f", description="\udec9")
        self.assertEqual(_write_intent_sha256(upstream), "e2ce9043e3252e7542fdfba8d6d67fd81d6951a4906db1de5abfd43756ddc3df")
        self.assertEqual(_write_intent_sha256(raw_units), "09252e30ede84831b1d704ba3fd1e2238054ab61c44155656c196b22860fa8fb")
        self.assertEqual(_write_intent_sha256(self.body), _write_intent_sha256(self.body | {"description": None}))
        self.assertNotEqual(_write_intent_sha256(self.body), _write_intent_sha256(self.body | {"description": ""}))

    def test_unknown_outcome_blocks_retry_after_reopen_and_after_verification(self):
        flow = self.flow()
        transport = Mock(side_effect=TimeoutError)
        self.assertEqual(flow.submit(proposal_for(flow.observation(), SAVE), transport)["state"], UNKNOWN)
        reopened = self.flow()
        retry = proposal_for(reopened.observation(), RETRY)
        self.assertEqual(reopened.submit(retry, transport), {"decision": "REFUSED", "reason": "UNKNOWN_PENDING"})
        self.assertEqual(reopened.reconcile()["status"], "NEEDS_REVIEW")
        pin = write_json(self.folder / "snapshot.json", self.snapshot)
        self.assertEqual(reopened.reconcile(pin)["status"], "CONFIRMED_COMMITTED")
        self.assertEqual(reopened.submit(retry, transport), {"decision": "REFUSED", "reason": "UNKNOWN_PENDING"})
        transport.assert_called_once()

    def test_concurrent_admission_consumes_the_same_claim_once(self):
        flow = self.flow()
        view = flow.observation()
        proposal = proposal_for(view, SAVE)
        barrier = Barrier(2)
        transport = Mock(return_value=200)

        class ReadyView(SaveFlow):
            def observation(self):
                barrier.wait(timeout=5)
                return view

        controllers = [ReadyView(self.folder, self.intent_pin, self.body_pin) for _ in range(2)]
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda item: item.submit(proposal, transport), controllers))
        self.assertCountEqual([result["decision"] for result in results], ["DISPATCHED", "REFUSED"])
        self.assertIn({"decision": "REFUSED", "reason": "SAVE_ALREADY_DISPATCHED"}, results)
        transport.assert_called_once()

    def test_exception_after_claim_leaves_unknown_on_reopen(self):
        flow = self.flow()
        transport = Mock(side_effect=RuntimeError("transport exited before recording a receipt"))
        with self.assertRaises(RuntimeError):
            flow.submit(proposal_for(flow.observation(), SAVE), transport)
        reopened = self.flow()
        self.assertEqual(reopened.observation()["state"], UNKNOWN)
        self.assertEqual(reopened.submit(proposal_for(reopened.observation(), RETRY), transport)["decision"], "REFUSED")
        self.assertEqual(reopened.reconcile()["reason"], "READBACK_UNAVAILABLE")
        transport.assert_called_once()

    def test_delivery_without_claim_still_blocks_dispatch_and_allows_readback(self):
        flow = self.flow()
        transport = Mock(return_value=200)
        flow.submit(proposal_for(flow.observation(), SAVE), transport)
        flow.claim.unlink()
        for delivery in (flow.delivery.read_bytes(), b'{"state":"RE'):
            with self.subTest(delivery=delivery):
                flow.delivery.write_bytes(delivery)
                reopened = self.flow()
                view = reopened.observation()
                self.assertEqual(view["state"], UNKNOWN)
                self.assertEqual(reopened.submit(proposal_for(view, SAVE), transport),
                                 {"decision": "REFUSED", "reason": "UNKNOWN_PENDING"})
                self.assertEqual(reopened.reconcile()["reason"], "READBACK_UNAVAILABLE")
                pin = write_json(self.folder / "snapshot.json", self.snapshot)
                self.assertEqual(reopened.reconcile(pin)["status"], "CONFIRMED_COMMITTED")
                self.assertEqual(reopened.delivery.read_bytes(), delivery)
                self.assertFalse(reopened.claim.exists())
        transport.assert_called_once()

    def test_http_success_still_requires_independent_readback(self):
        flow = self.flow()
        with self.assertRaisesRegex(ValueError, "SAVE_NOT_DISPATCHED"):
            flow.reconcile()
        flow.submit(proposal_for(flow.observation(), SAVE), Mock(return_value=200))
        self.assertEqual(flow.reconcile()["status"], "NEEDS_REVIEW")
        snapshot_pin = write_json(self.folder / "snapshot.json", self.snapshot)
        with self.assertRaisesRegex(InvalidEvidence, "FILE_DIGEST_MISMATCH"):
            flow.reconcile("0" * 64)
        self.assertEqual(flow.reconcile(snapshot_pin)["status"], "CONFIRMED_COMMITTED")

    def test_reply_requires_an_intact_claim_bound_to_the_original_proposal(self):
        flow = self.flow()
        transport = Mock(return_value=200)
        flow.submit(proposal_for(flow.observation(), SAVE), transport)
        claimed = json.loads(flow.claim.read_bytes())
        delivery = flow.delivery.read_bytes()
        pin = write_json(self.folder / "snapshot.json", self.snapshot)
        for replacement in (
            canonical(claimed | {"requestNumber": "foreign"}),
            canonical(claimed | {"proposal": claimed["proposal"] | {"action": RETRY}}),
            b'{"proposal":',
            canonical(claimed) + b" " * save_flow.MAX_MESSAGE,
        ):
            with self.subTest(size=len(replacement)):
                flow.claim.write_bytes(replacement)
                reopened = self.flow()
                view = reopened.observation()
                self.assertEqual(view["state"], UNKNOWN)
                self.assertEqual(reopened.submit(proposal_for(view, SAVE), transport),
                                 {"decision": "REFUSED", "reason": "UNKNOWN_PENDING"})
                self.assertEqual(reopened.reconcile(pin)["status"], "CONFIRMED_COMMITTED")
                self.assertEqual(reopened.delivery.read_bytes(), delivery)
                self.assertEqual(reopened.claim.read_bytes(), replacement)
        transport.assert_called_once()

    def test_operator_cli_reports_dispatch_and_effect_without_starting_sdk(self):
        owner = self.folder / ".local" / "original"
        owner.mkdir(parents=True)
        for name in ("intent.json", "original-request.json"):
            (owner / name).write_bytes((self.folder / name).read_bytes())
        flow = SaveFlow(owner, self.intent_pin, self.body_pin)
        pin = write_json(owner / "snapshot.json", self.snapshot)
        args = [str(owner), "--inspect", "--intent-sha256", self.intent_pin, "--request-sha256", self.body_pin]

        def inspect(*more):
            with (redirect_stdout(StringIO()) as output, patch.object(save_flow, "ROOT", self.folder),
                  patch.object(save_flow.timeout_jiuwen, "environment", side_effect=AssertionError("offline verifier only"))):
                code = save_flow.main([*args, *more])
            return code, json.loads(output.getvalue())

        code, waiting = inspect("--snapshot-sha256", pin)
        self.assertEqual((code, waiting["dispatchState"], waiting["evidence"]["reason"]), (2, READY, "SAVE_NOT_DISPATCHED"))
        self.assertFalse(flow.claim.exists())
        flow.submit(proposal_for(flow.observation(), SAVE), Mock(side_effect=TimeoutError))
        code, confirmed = inspect("--snapshot-sha256", pin.upper())
        self.assertEqual((code, confirmed["dispatchState"], confirmed["evidence"]["status"]), (0, UNKNOWN, "CONFIRMED_COMMITTED"))
        code, missing = inspect()
        self.assertEqual((code, missing["evidence"]["reason"]), (2, "READBACK_UNAVAILABLE"))
        code, failed = inspect("--snapshot-sha256", "0" * 64)
        self.assertEqual((code, failed["evidence"]["reason"]), (3, "FILE_DIGEST_MISMATCH"))

    def test_sdk_pipe_accepts_only_the_bound_observation_and_proposal_actions(self):
        view = self.flow().observation()
        self.assertEqual(_sdk_message(canonical({"view": view, "action": SAVE})), (view, SAVE))
        for message in ({"view": view | {"configuration": "unneeded input"}, "action": SAVE},
                        {"view": view, "action": "open_url"}):
            with self.subTest(message=message), self.assertRaises(ValueError):
                _sdk_message(canonical(message))
