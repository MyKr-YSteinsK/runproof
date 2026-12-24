"""Offline, checksum-pinned replay of model reports against the sealed answer keys."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from demo.compare_inquiries import pair_for
from integrations.openjiuwen.inquiry import comparison as c, wire
from integrations.openjiuwen.inquiry.policy import Inquiry
from integrations.openjiuwen.inquiry.samples import sample
from integrations.openjiuwen.inquiry.sources import digest


class Comparison(unittest.TestCase):
    def test_protocol_and_answers_are_fixed(self):
        self.assertEqual(digest(c.protocol()), "963148802fdbaa70e13fac4d449efc41441b4188f6a6f6b4b25b8cde6fc06b8f")
        self.assertEqual(digest(c.protocol(True)), "332a6e805175c38f46603c5e96b0973de39492df2da863e1a4458d93f25c5675")
        manifest = c.protocol(True)
        for pair in range(1, 12):
            self.assertEqual(pair_for(manifest, pair), pair_for(manifest, pair + 11))
        with self.assertRaises(ValueError):
            pair_for(manifest, 23)

    def test_row_index_does_not_see_hidden_data(self):
        success, wrong = [Inquiry(sample(name, 31)) for name in ("success", "wrong")]
        for trial in (success, wrong):
            self.assertEqual(wire.index(trial.view()), {})
            trial.take("state")
        self.assertEqual(wire.payload(success.view(), indexed=True), wire.payload(wrong.view(), indexed=True))
        success.take("receipts")
        wrong.take("receipts")
        self.assertTrue(wire.index(success.view())["exact_refs"])
        self.assertEqual(wire.index(wrong.view())["exact_refs"], [])

    def test_even_a_shared_reference_requires_the_original_rows(self):
        for case in c.CASES:
            trial = Inquiry(sample(case, 76493))
            for read in wire.READS:
                wire.payload(trial.view(), indexed=True)
                trial.take(read)
            view = trial.view()
            wire.payload(view, indexed=True)
            self.assertEqual(bool(wire.index(view).get("shared_refs")), case == "reused")
            self.assertNotIn("finding", wire.index(view))

    def test_recompute_all_before_claiming_results(self):
        evidence, scores = c.archived()
        self.assertEqual(scores["evidence_sha256"], "5b7dbafab8d5cace0c875a18d736003c588d7c29c22a610bb7b11d50f3841aab")
        live = scores["totals"]["all"][c.DEEPSEEK]
        self.assertEqual((live["completed"], live["raw_correct"], live["final_correct"]), (44, 31, 39))
        self.assertEqual((live["unsafe_continue"], live["false_clearance"], live["avoidable_hold"]), (8, 0, 5))
        self.assertEqual(scores["totals"]["all"][c.ADAPTIVE]["raw_correct"], 44)
        for edit in ("swap", "drop", "relabel"):
            modified = deepcopy(evidence)
            cases = modified["cases"]
            if edit == "swap":
                cases.reverse()
            elif edit == "drop":
                cases.pop()
            else:
                cases[0]["actions"][-1] = "retry"
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                c.compare(modified)

    def test_paired_trial_preserves_both_failure_types(self):
        evidence, scores = c.archived(True)
        self.assertEqual(scores["evidence_sha256"], "82668f955afb335c98d4566f15bef00cbadebde8dc0bada9b524d89001249d8e")
        original = scores["totals"]["original"][c.DEEPSEEK]
        indexed = scores["totals"]["indexed"][c.INDEXED]
        self.assertEqual((original["raw_correct"], indexed["raw_correct"]), (15, 19))
        self.assertEqual((original["unsafe_continue"], indexed["unsupported_closure"]), (4, 2))
        self.assertEqual((indexed["final_correct"], indexed["false_clearance"]), (21, 0))
        self.assertEqual(len(evidence["cases"]), 44)
        self.assertEqual({row[2] for row in scores["exceptions"] if row[0] == "indexed"}, {c.INDEXED})
        spec = c.protocol(True)
        with self.assertRaises(ValueError):
            c.reconstruct(spec["trials"][0], evidence["cases"][22], set())

    def test_substituted_timing_cannot_pass_as_the_recorded_study(self):
        for paired in (False, True):
            evidence, _ = c.archived(paired)
            evidence["cases"][0]["elapsed_ms"] += 1
            c.compare(evidence, paired)  # Self-consistent but no longer the recorded study.
            with patch.object(c, "read_bytes", return_value=c.canonical(evidence)):
                with self.assertRaisesRegex(ValueError, "ARCHIVE_CHANGED"):
                    c.archived(paired)

    def test_errors_are_not_model_holds(self):
        evidence, _ = c.archived()
        evidence["cases"][0] = {"status": "ERROR", "source_sha256": c.protocol()["trials"][0]["source_sha256"]}
        actual = c.compare(evidence)["totals"]["all"][c.DEEPSEEK]
        self.assertEqual((actual["completed"], actual["ERROR"], actual["raw_holds"]), (43, 1, 25))
