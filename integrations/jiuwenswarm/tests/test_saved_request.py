from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from integrations.jiuwenswarm import prepare_saved_request, saved_request
from integrations.jiuwenswarm.saved_files import PreparationError
from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.competition_agent import MODE
from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest
from runtime.runproof_runtime.effectwitness.product_local_ports import OpsPort


REQUEST_ID = "rpf262-offline-request"
TASK_ROOT = Path(__file__).resolve().parents[3] / ".local" / "rpf-262"


class SavedRequestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        TASK_ROOT.mkdir(parents=True, exist_ok=True)
        fixture = cls.enterClassContext(TemporaryDirectory(dir=TASK_ROOT))
        cls.fixtures = Path(fixture)
        with (patch.object(product_local_session, "ROOT", cls.fixtures),
              patch("socket.socket", side_effect=AssertionError("fixture runs offline"))):
            for name in ("original", "other"):
                owner = cls.fixtures / name
                AgentProduct.initialize(owner)
                with AgentProduct(owner).open() as writer:
                    writer.create({"mode": MODE, "request_id": REQUEST_ID})
                with AgentProduct(owner).open(readonly=True) as reader:
                    session, witness = reader.lookup("request", REQUEST_ID)
                    if name == "other":
                        cls.other_witness = witness
                        continue
                    cls.report = reader.investigate(session)
                    cls.witness = witness
                    with patch.object(OpsPort, "read", side_effect=OSError("fixture readback unavailable")):
                        cls.incomplete = reader.investigate(session)

    def setUp(self):
        self.owner = Path(self.enterContext(TemporaryDirectory(dir=self.fixtures)))
        self.investigation_file = self.owner / "investigation.json"
        self.witness_file = self.owner / "witness.json"
        self.investigation_file.write_bytes(canonical(self.report))
        self.witness_file.write_bytes(self.witness)
        self.investigation_sha = sha256(canonical(self.report)).hexdigest()
        self.witness_sha = sha256(self.witness).hexdigest()

    def inspect(self, request=REQUEST_ID, *, selected=REQUEST_ID):
        with (patch("socket.socket", side_effect=AssertionError("no network")),
              patch("sqlite3.connect", side_effect=AssertionError("no business lookup"))):
            return saved_request.inspect(self.owner, selected, request, investigation_sha256=self.investigation_sha,
                                         witness_sha256=self.witness_sha)

    def prepare(self, witness, anchor):
        with (patch.object(prepare_saved_request, "ROOT", self.owner),
              patch("socket.socket", side_effect=AssertionError("no network")),
              patch("sqlite3.connect", side_effect=AssertionError("no business lookup"))):
            return prepare_saved_request.prepare(self.investigation_file, self.investigation_sha, witness, anchor,
                                                 scope="rpf-265")

    def test_prepare_copies_checked_bytes_and_infers_request(self):
        output = StringIO()
        with (patch.object(prepare_saved_request, "ROOT", self.owner), redirect_stdout(output)):
            status = prepare_saved_request.main([
                str(self.investigation_file), "--investigation-sha256", self.investigation_sha.upper(),
                "--witness", str(self.witness_file), "--witness-sha256", self.witness_sha.upper(),
                "--save-entry",
            ])
        self.assertEqual(status, 0)
        entry = json.loads(output.getvalue())
        self.assertEqual(entry["name"], "runproof-saved-request")
        self.assertEqual(entry["args"], ["-B", "-m", "integrations.jiuwenswarm.mcp_readonly", "--request-id=" + REQUEST_ID,
                                         "--investigation-sha256", self.investigation_sha, "--witness-sha256", self.witness_sha])
        prepared = Path(entry["cwd"])
        self.assertEqual(prepared.parent, self.owner / ".local" / "jiuwenswarm-handoff" / "jiuwenswarm")
        self.assertEqual(json.loads((prepared / "entry.json").read_bytes()), entry)
        self.assertEqual((prepared / "investigation.json").read_bytes(), self.investigation_file.read_bytes())
        self.assertEqual((prepared / "witness.json").read_bytes(), self.witness_file.read_bytes())

    def test_prepare_report_only_still_requires_review(self):
        entry = self.prepare(None, None)
        prepared = Path(entry["cwd"])
        self.assertEqual([path.name for path in prepared.iterdir()], ["investigation.json"])
        result = saved_request.inspect(prepared, REQUEST_ID, REQUEST_ID, investigation_sha256=self.investigation_sha)
        self.assertEqual((result["status"], result["pair"]), ("NEEDS_REVIEW", "NOT_CHECKED"))
        self.assertEqual(result["task_completion"], "REQUIRES_SUCCESS_WITNESS")
        self.assertEqual(result["investigation"]["status"], "VERIFIED_ANCHORED")

    def test_prepare_rejects_verified_foreign_witness_with_same_request(self):
        self.witness_file.write_bytes(self.other_witness)
        with self.assertRaisesRegex(PreparationError, "^WITNESS_PAIR_MISMATCH$"):
            self.prepare(self.witness_file, sha256(self.other_witness).hexdigest())
        self.assertFalse((self.owner / ".local").exists())

    def test_prepare_rejects_changed_report_before_registration(self):
        self.investigation_file.write_bytes(canonical(self.report) + b"\n")
        with self.assertRaisesRegex(PreparationError, "^WITNESS_DIGEST$"):
            self.prepare(self.witness_file, self.witness_sha)
        self.assertFalse((self.owner / ".local").exists())

    def test_prepare_requires_witness_and_sha_together(self):
        for witness, anchor in ((self.witness_file, None), (None, self.witness_sha)):
            with (self.subTest(witness=witness),
                  self.assertRaisesRegex(PreparationError, "^WITNESS_AND_SHA256_REQUIRED$")):
                self.prepare(witness, anchor)
        self.assertFalse((self.owner / ".local").exists())

    def test_matched_originals_confirm_saved_effects_without_reading_targets(self):
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.owner.iterdir()}
        result = self.inspect()
        self.assertEqual(result["status"], "SAVED_EFFECTS_CONFIRMED")
        self.assertEqual(result["pair"], "WITNESS_MATCHED")
        self.assertEqual(result["task_completion"], "VERIFIED_BY_ORIGINAL_WITNESS")
        self.assertEqual(result["request_id"], REQUEST_ID)
        self.assertEqual(result["session_id"], self.report["session"]["session_id"])
        self.assertEqual(result["issuer"], "NOT_ESTABLISHED")
        self.assertEqual(result["source_sha256"], digest(self.report["session"]["source"]))
        self.assertEqual(result["investigation"], {"status": "VERIFIED_ANCHORED", "sha256": self.investigation_sha})
        self.assertEqual(result["witness"], {"status": "VERIFIED_ANCHORED", "sha256": self.witness_sha})
        self.assertEqual([row["effect"] for row in result["saved_readback"]], ["COMMITTED", "COMMITTED"])
        self.assertTrue(all(set(row) == {"domain", "effect", "operation", "gaps"} for row in result["saved_readback"]))
        self.assertEqual(before, {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.owner.iterdir()})

    def test_matching_witness_cannot_make_unavailable_readback_successful(self):
        raw = canonical(self.incomplete)
        self.investigation_file.write_bytes(raw)
        self.investigation_sha = sha256(raw).hexdigest()
        result = self.inspect()
        self.assertEqual((result["pair"], result["recorded_status"]), ("WITNESS_MATCHED", "COMPLETED"))
        self.assertEqual(result["task_completion"], "VERIFIED_BY_ORIGINAL_WITNESS")
        self.assertEqual((result["status"], result["next"]), ("NEEDS_REVIEW", "MANUAL_REVIEW_NO_REPLAY"))
        self.assertEqual(result["saved_readback"][1]["effect"], "UNCONFIRMED")
        self.assertEqual(result["saved_readback"][1]["gaps"], ["TARGET_UNREADABLE"])

    def test_different_request_cannot_receive_selected_or_mislabeled_evidence(self):
        with patch.object(saved_request, "read_saved_file", side_effect=AssertionError("wrong request opened a file")):
            result = self.inspect("other-request")
        self.assertEqual(result, {"status": "REQUEST_NOT_AVAILABLE", "next": "MANUAL_REVIEW_NO_REPLAY"})
        self.assertEqual(self.inspect("other-request", selected="other-request"), result)

    def test_other_sessions_witness_with_same_request_does_not_pair(self):
        self.witness_file.write_bytes(self.other_witness)
        self.witness_sha = sha256(self.other_witness).hexdigest()
        result = self.inspect()
        self.assertEqual(result["witness"]["status"], "VERIFIED_ANCHORED")
        self.assertEqual((result["pair"], result["status"]), ("WITNESS_PAIR_MISMATCH", "NEEDS_REVIEW"))
        self.assertEqual(result["task_completion"], "REQUIRES_SUCCESS_WITNESS")
        self.assertEqual(result["session_id"], self.report["session"]["session_id"])

    def test_missing_or_unanchored_witness_requires_review(self):
        self.witness_file.unlink()
        result = self.inspect()
        self.assertEqual((result["pair"], result["status"]), ("NOT_CHECKED", "NEEDS_REVIEW"))
        self.assertEqual(result["witness"]["reason"], "ARTIFACT_MISSING")
        self.witness_file.write_bytes(self.witness)
        self.witness_sha = None
        result = self.inspect()
        self.assertEqual((result["pair"], result["status"]), ("NOT_CHECKED", "NEEDS_REVIEW"))
        self.assertEqual(result["witness"]["reason"], "ARTIFACT_ANCHOR_REQUIRED")

    def test_modified_investigation_is_rejected_before_any_projection(self):
        self.investigation_file.write_bytes(canonical(self.report) + b"\n")
        result = self.inspect()
        self.assertEqual(result["investigation"], {"status": "REJECTED", "reason": "WITNESS_DIGEST"})
        self.assertEqual(set(result), {"status", "next", "investigation"})
        self.assertEqual(result["status"], "NEEDS_REVIEW")

    def test_wrong_file_roles_with_correct_digests_are_rejected(self):
        self.witness_file.write_bytes(canonical(self.report))
        self.witness_sha = self.investigation_sha
        self.assertEqual(self.inspect()["witness"]["reason"], "ORIGINAL_WITNESS_REQUIRED")
        self.investigation_file.write_bytes(self.witness)
        self.investigation_sha = sha256(self.witness).hexdigest()
        self.assertEqual(self.inspect()["investigation"]["reason"], "INVESTIGATION_REQUIRED")

    def test_report_with_different_source_requires_matching_verifier(self):
        report = deepcopy(self.report)
        report["session"]["source"]["competition_agent_session.py"] = "1" * 64
        del report["content_sha256"]
        report["content_sha256"] = digest(report)
        raw = canonical(report)
        self.investigation_file.write_bytes(raw)
        self.investigation_sha = sha256(raw).hexdigest()
        result = self.inspect()
        self.assertEqual(result["investigation"]["reason"], "INVESTIGATION_SOURCE_MISMATCH")
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        with self.assertRaisesRegex(PreparationError, "^INVESTIGATION_SOURCE_MISMATCH$"):
            self.prepare(self.witness_file, self.witness_sha)
        self.assertFalse((self.owner / ".local").exists())

    def test_artifact_must_be_a_regular_single_link_file(self):
        outside = self.owner.parent / (self.owner.name + "-outside.json")
        self.witness_file.replace(outside)
        try:
            os.link(outside, self.witness_file)
        except OSError:
            self.skipTest("hard links unavailable on this filesystem")
        result = self.inspect()
        self.assertEqual(result["witness"]["reason"], "ARTIFACT_UNREADABLE")
        self.assertEqual((result["pair"], result["status"]), ("NOT_CHECKED", "NEEDS_REVIEW"))
