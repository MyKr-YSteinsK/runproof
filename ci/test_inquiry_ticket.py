"""Cross-check the public ticket and its failure controls, including supplement-only revisions."""
from contextlib import redirect_stderr
from copy import deepcopy
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ci.test_config_center_save_evidence import observations, state
from ci.test_inquiry_agent import completion
from demo import investigate
from integrations.openjiuwen.inquiry import imports, ticket, wire
from integrations.openjiuwen.inquiry.policy import ADAPTIVE, DEEPSEEK, Inquiry, rule
from integrations.openjiuwen.inquiry.retry_probe import measure
from integrations.openjiuwen.inquiry.samples import CASES, sample
from integrations.openjiuwen.inquiry.sources import canonical, digest, validate, verdict


def confirmed_proposal(doc):
    trial = Inquiry(doc)
    for index, action in enumerate(("state", "receipts", "confirmed")):
        view = trial.view()
        raw = canonical(completion(view, action, str(index)))
        trial.take(action, meter=wire.project(raw, view))
    return trial.report(DEEPSEEK)


class Tickets(unittest.TestCase):
    def test_evidence_dispositions(self):
        outcomes = {
            "ledger_confirmed": {"success", "copies", "restored", "mixed"},
            "save_confirmed": {"config"}, "superseded": {"later"},
            "no_effect": {"rollback", "config_rollback"}}
        for case in CASES:
            for seed in (13, 26):
                with self.subTest(case=case, seed=seed):
                    src = sample(case, seed)
                    expected = next((k for k, v in outcomes.items() if case in v), "manual_review")
                    for engine in ("fixed-order", ADAPTIVE):
                        packet = ticket.issue(src, rule(src, engine))
                        result = ticket.summary(packet)
                        self.assertFalse(result["issuer_verified"])
                        self.assertFalse(result["assessment"]["writes_authorized"])
                        self.assertEqual(result["handoff"]["status"], expected)

    def test_same_amount_different_owner_or_one_cent_off(self):
        for field, value in (("id", "R-OTHER"), ("target", "O-OTHER"), ("value", 2501)):
            doc = sample("success", 13)
            doc["receipts"][0][field] = value
            with self.subTest(field=field):
                result = ticket.summary(ticket.issue(doc, confirmed_proposal(doc)))
                self.assertEqual(result["assessment"]["reason"], "UNSUPPORTED_PROPOSAL")
                self.assertEqual(result["handoff"]["status"], "manual_review")

    def test_keep_only_exact_original_and_link_both_decisions(self):
        previous = ticket.issue(sample("missing", 1))
        pin = digest(previous)
        with self.assertRaisesRegex(ValueError, "NOT_THE_ORIGINAL"):
            ticket.supplement(previous, sample("replacement", 1)["original"])
        packet = ticket.supplement(previous, sample("restored", 1)["original"])
        old, new = packet["entries"]
        self.assertEqual(old["handoff"]["next"], ["recover_pinned_original"])
        self.assertEqual(new["handoff"]["status"], "ledger_confirmed")
        self.assertEqual(new["changed"], ["original"])
        self.assertEqual(new["prior_sha256"], digest(old))
        self.assertEqual(pin, digest(previous))
        packet["entries"] = [new]
        with self.assertRaisesRegex(ValueError, "HANDOFF_CHANGED"):
            ticket.verify(packet)

    def test_unavailable_then_fresh_readback(self):
        old = ticket.issue(sample("outage", 2))
        restored = ticket.issue(sample("success", 2), previous=old)
        self.assertEqual(ticket.summary(restored)["changed"], ["state"])
        self.assertTrue(ticket.summary(old)["assessment"]["review"])
        self.assertFalse(ticket.summary(restored)["assessment"]["review"])

    def test_may_add_contradictions_but_never_erase_them(self):
        old = ticket.issue(sample("rollback", 8))
        conflict = ticket.issue(sample("conflict", 8), previous=old)
        self.assertIn("ROLLBACK_CONFLICT", ticket.summary(conflict)["assessment"]["authority"]["issues"])
        with self.assertRaisesRegex(ValueError, "REMOVED_ROWS"):
            ticket.issue(sample("rollback", 8), previous=conflict)
        with self.assertRaisesRegex(ValueError, "REPLACED_TRANSACTION"):
            ticket.issue(sample("success", 8), previous=conflict)

    def test_cross_request_and_witness_swap(self):
        old = ticket.issue(sample("missing", 13))
        for src in (sample("restored", 9), sample("wrong", 13), sample("missing", 13)):
            with self.assertRaises(ValueError):
                ticket.issue(src, previous=old)
        with self.assertRaises(ValueError):
            ticket.issue(sample("multiple", 3), confirmed_proposal(sample("success", 3)))

    def test_revision_of_version_never_relabels_earlier_outcome(self):
        old = ticket.issue(sample("config", 77))
        later = ticket.issue(sample("later", 77), previous=old)
        self.assertEqual(ticket.summary(old)["handoff"]["status"], "save_confirmed")
        self.assertEqual(ticket.summary(later)["handoff"]["status"], "superseded")
        with self.assertRaises(ValueError):
            ticket.issue(sample("config", 77), previous=later)

    def test_unsafe_fields_and_types(self):
        for obj in ({"value": True}, {"target": "http://example.org"}, {"value": 3.5}, {"text": "hi"}):
            src = sample("success", 6)
            src["request"].update(obj)
            with self.assertRaises(ValueError):
                validate(src)

    def test_detect_tampered_observation_even_with_fresh_outer_digest(self):
        src = sample("success", 1)
        packet = ticket.issue(src, confirmed_proposal(src))
        for field in ("result", "input_sha256", "model", "action"):
            corrupted = deepcopy(packet)
            corrupted["entries"][0]["report"]["steps"][0][field] = "wrong"
            with self.subTest(field=field), self.assertRaises(ValueError):
                ticket.verify(corrupted)

    def test_counter_detects_duplicate_post_even_if_booked_once(self):
        counts = measure(sample("outage", 5))
        self.assertEqual(counts["no_retry_proposed"]["refused"], 0)
        self.assertEqual(counts["retry_proposed"]["refused"], 1)
        self.assertEqual(counts["retry_proposed"]["calls_after_timeout"], 0)
        self.assertEqual(counts["deduplication_control"]["executor_calls"], 2)
        self.assertEqual(counts["deduplication_control"]["bookings"], 1)

    def test_manual_review_does_not_mean_corruption(self):
        packet = ticket.issue(sample("no_index", 2))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "ticket.json"
            path.write_bytes(canonical(packet))
            args = investigate.arguments(["check", "--ticket", str(path), digest(packet)])
            checked, code = investigate.execute(args)
            self.assertEqual((code, checked["integrity"]), (2, "RECOMPUTED"))
            path.write_bytes(canonical(packet) + b" ")
            with self.assertRaisesRegex(ValueError, "WRONG_TICKET"):
                investigate.execute(args)

    def test_ambiguous_evidence_flags_stop_before_reading_or_writing(self):
        pair = ["file", "1" * 64]
        for start, flag in ((["check"], ["--ticket", *pair]),
                            (["config", "--intent", *pair, "--out", "dest"], ["--snapshot", *pair]),
                            (["refund", "--session", *pair, "--out", "dest"], ["--turn", "1"]),
                            (["run", "--source", *pair], ["--out", "dest"])):
            with self.subTest(flag=flag[0]), redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit) as stop:
                investigate.arguments(start + flag + flag)
            self.assertEqual(stop.exception.code, 2)
            self.assertIn("cannot be repeated", err.getvalue())

    def test_prior_config_conflict_cannot_be_replaced_by_a_clean_projection(self):
        intent, snapshot = observations()
        def project(value):
            return imports._config_source(intent, digest(intent), value, digest(value))

        new, origin = project(snapshot)
        for bad in (snapshot | {"originalHistory": None},
                    snapshot | {"receipt": {"status": "DIFFERENT_REQUEST", "result": None}},
                    snapshot | {"receipt": {"status": "INVALID_RECEIPT", "result": None}},
                    snapshot | {"rollback": {"kind": "FIXTURE_RECEIPT_COMPLETION_REJECTED",
                                             "httpStatus": 500, "serverLogSha256": "a" * 64}}):
            old, prior = project(bad)
            original = ticket.issue(old, origin=prior)
            self.assertEqual(ticket.summary(original)["assessment"]["decision"], "hold")
            with self.assertRaisesRegex(ValueError, "PRIOR_SAVE_CONFLICT"):
                ticket.issue(new, previous=original, origin=origin)
            # Recompute a supplied revision even when its predecessor digest is consistent.
            forged = ticket.issue(new, origin=origin)["entries"][0]
            forged["prior_sha256"] = digest(original["entries"][0])
            forged["changed"] = ticket.changes(old, new)
            with self.assertRaisesRegex(ValueError, "PRIOR_SAVE_CONFLICT"):
                ticket.verify(original | {"entries": [*original["entries"], forged]})

    def test_config_originals_or_verified_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "intent", Path(d) / "snapshot"
            intent, snapshot = observations()
            a.write_bytes(canonical(intent))
            source, origin = imports.config(a, digest(intent))
            old = ticket.issue(source, origin=origin)
            self.assertTrue(ticket.summary(old)["assessment"]["review"])
            snapshot["current"] = state(3, "3")
            b.write_bytes(canonical(snapshot))
            source, origin = imports.config(a, digest(intent), b, digest(snapshot))
            current = ticket.issue(source, previous=old, origin=origin)
            self.assertEqual(ticket.summary(current)["handoff"]["status"], "superseded")
            with self.assertRaises(ValueError):
                imports.config(a, digest(intent), b, "a" * 64)
            snapshot["receipt"]["result"]["settingsSha256"] = "4" * 64
            b.write_bytes(canonical(snapshot))
            source, origin = imports.config(a, digest(intent), b, digest(snapshot))
            self.assertEqual(origin["reason"], "HISTORY_OR_STATE_MISMATCH")
            self.assertEqual(verdict(source)["finding"], "hold")

    def test_refund_rechecks_source_before_projection(self):
        with patch.object(imports.verify_refunds, "review", side_effect=ValueError("TURN_FILE_MISMATCH")):
            with self.assertRaisesRegex(ValueError, "TURN_FILE_MISMATCH"):
                imports.refund("missing", "0" * 64, 1)
