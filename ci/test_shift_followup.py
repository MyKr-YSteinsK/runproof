"""Test the observed-data-only follow-up separately from complete business verification."""
from copy import deepcopy
from itertools import permutations
import unittest

from integrations.openjiuwen.inquiry import followup, review, rollback, shift, ticket, web_verify
from integrations.openjiuwen.inquiry.samples import CASES, sample
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def send(*materials):
    return shift.send([ticket.issue(m) for m in materials])[0]


def audit(batch, mode="related"):
    return rollback.audit(batch, digest(batch["register"]), mode=mode)


class FollowUpTests(unittest.TestCase):
    def test_reused_reference_in_each_file_retains_distinct_positions_but_not_duplicate_rows(self):
        left = sample("reused", 222)
        right = deepcopy(left)
        copy = right["receipts"][1]
        right["receipts"].extend([copy | {"target": "O-OTHER"}, copy.copy()])
        for order in ((left, right), (right, left)):
            row, = audit(send(*order, sample("rollback", 222)))["rows"]
            index = 2 if order[1] is right else 1
            extra = row["followup"]
            self.assertTrue(extra["check"]["matched"], extra["check"])
            self.assertIn(f"{index}.1.row3", extra["suggestion"]["citations"])
            self.assertNotIn(f"{index}.1.row4", extra["suggestion"]["citations"])

    def test_different_pinned_exports_are_compared_by_masked_alias_without_exposing_hashes(self):
        left = sample("restored", 244)
        right = deepcopy(left)
        right["original"]["export"] = "E-OTHER"
        right["original_sha256"] = digest(right["original"])
        group = send(left, right, sample("rollback", 244))
        row, = audit(group)["rows"]
        self.assertIn("PIN_CONFLICT", row["check"]["missed"])
        extra = row["followup"]
        self.assertTrue(extra["check"]["matched"], extra["check"])
        self.assertIn("PIN_CONFLICT", extra["suggestion"]["findings"])
        self.assertTrue({"1.1.pin", "2.1.pin"} <= set(extra["suggestion"]["citations"]))
        self.assertNotIn(left["original_sha256"].encode(), canonical(extra))

    def test_cross_request_reuse_stays_visible_to_the_host_without_giving_away_another_case(self):
        current, other = sample("conflict", 251), sample("success", 252)
        other["receipts"][0]["ref"] = current["receipts"][0]["ref"]
        result = audit(send(current, other), "all")
        extra = result["rows"][0]["followup"]
        self.assertFalse(extra["check"]["matched"])
        self.assertIn("REUSED_RECEIPT", extra["check"]["missed"])
        self.assertIn("2.1.row1", extra["check"]["uncited"])
        self.assertFalse(any(k.startswith("2.") for k in extra["positions"]))
        self.assertEqual(result["followup"]["silent_holds"], ["Q2"])
        self.assertEqual(result["pending"], 2)

    def test_review_example_keeps_first_results_and_two_silent_holds_in_both_modes(self):
        batch = shift.review_example()
        sample_reply = strict(web_verify.handle(canonical({"op": "shift_review_example"})))
        self.assertEqual(sample_reply["batch"], canonical(batch).decode())
        self.assertEqual(sample_reply["pin"], "280752750139697978b673b0aa4ef2dc069e1739725ef93310709de39ec1925b")
        for mode, count, positions in (("related", 6, 51), ("all", 7, 55)):
            result = audit(batch, mode)
            added = result["followup"]
            self.assertEqual((result["partial_flags"], result["pending"], result["abstentions"]), (7, 9, 3))
            self.assertEqual((added["reads"], added["complete"], added["positions"]), (count, count, positions))
            self.assertEqual((added["partial"], added["silent_holds"]), (7 - count, ["Q7", "Q8"]))
            self.assertFalse(added["unsupported"] or added["limited"])

    def test_transposed_agreeing_snapshot_is_not_itself_an_opposing_observation(self):
        materials = [sample(name, 201) for name in ("success", "rollback", "wrong")]
        trace = audit(send(*materials))
        row, = trace["rows"]
        self.assertIn("UNSUPPORTED_CITATION", row["check"]["errors"])
        self.assertNotIn("3.1.state", row["followup"]["suggestion"]["citations"])
        self.assertTrue(row["followup"]["check"]["matched"])
        self.assertEqual(trace["pending"], 1)

    def test_distinct_triples_of_local_observations_keep_only_supported_citations(self):
        # Extra cases beyond the original two-file grid. The narrow first pass is deliberately retained.
        tests = {key: sample(key, 884) for key in CASES}
        examples = {key: ticket.issue(value) for key, value in tests.items()}
        total = flags = corrected = 0
        for kind in ("config", "refund"):
            names = [key for key, source in tests.items() if source["request"]["kind"] == kind]
            for order in permutations(names, 3):
                if not any(tests[name]["state"] and tests[name]["state"]["transaction"] == "rolled_back"
                           for name in order):
                    continue
                total += 1
                batch = shift.send(examples[name] for name in order)[0]
                row, = audit(batch)["rows"]
                if row["suggestion"]:
                    flags += 1
                    self.assertTrue(row["followup"]["check"]["matched"], order)
                    corrected += "UNSUPPORTED_CITATION" in row["check"]["errors"]
        self.assertEqual((total, flags, corrected), (1404, 1314, 488))
        print("Shift triples", total, "flags", flags, "initial citation errors", corrected)

    def test_related_is_economical_but_can_miss_a_one_cent_discrepancy_in_a_single_file(self):
        material = sample("conflict", 66)
        material["receipts"][0]["value"] += 1
        group = send(material, sample("unknown", 67), sample("success", 68))
        saved = canonical(group)
        initial = audit(group, None)
        narrow = audit(group)
        expanded = audit(group, "all")
        self.assertEqual(initial["rows"], narrow["rows"])
        self.assertEqual(narrow["followup"]["reads"], 0)
        self.assertEqual(narrow["followup"]["partial"], 1)
        self.assertEqual(expanded["followup"]["complete"], 1)
        self.assertEqual(expanded["followup"]["reads"], 1)
        self.assertEqual(expanded["followup"]["silent_holds"], ["Q2"])
        self.assertIn("1.1.request", expanded["rows"][0]["followup"]["suggestion"]["citations"])
        self.assertEqual(expanded["rows"][0]["check"], initial["rows"][0]["check"])
        for item in (initial, narrow, expanded):
            self.assertEqual((item["pending"], item["abstentions"]), (2, 2))
            self.assertFalse(item["writes_authorized"] or item["provider_requests"])
        self.assertEqual(saved, canonical(group))

    def test_extra_read_is_independent_of_grading_and_never_contains_answers_or_external_ids(self):
        batch = send(sample("conflict", 15), sample("replacement", 15), sample("success", 16))
        sheet = review.worksheet(batch, digest(batch["register"]))
        selected = sheet["cases"][0]
        before = deepcopy(batch["report"]["cases"][0])
        data = followup.project(sheet, selected)
        content = canonical(data)
        for key in ("proposal", "unchecked", "revision", "assessment", "allowed_findings", "writes_authorized",
                    "status", "ROLLBACK_CONFLICT", "source_sha256", "request_pin",
                    batch["packets"][0]["entries"][0]["source"]["request"]["id"]):
            self.assertNotIn(key.encode(), content)
        self.assertFalse(any(p.startswith("3.") or p.endswith(".origin") for p in data["facts"]))
        left = rollback.opinion(sheet, selected, before, "related")
        right = rollback.opinion(sheet, selected, before | {"findings": [], "status": "no_effect"}, "related")
        self.assertNotEqual(left["followup"]["check"], right["followup"]["check"])
        for key in ("positions", "observation_sha256", "suggestion"):
            self.assertEqual(left["followup"][key], right["followup"][key])
        self.assertEqual(left["followup"]["observation_sha256"], digest(data))

    def test_over_budget_shares_no_partial_window_and_preserves_the_original_decision(self):
        sources = []
        for i in range(10):
            doc = sample("conflict", 40)
            doc["receipts"] = [doc["receipts"][0] | {"ref": f"T-{i}-{j}"} for j in range(11)]
            sources.append(doc)
        item = audit(send(*sources))["rows"][0]
        self.assertTrue(item["followup"]["limited"])
        self.assertEqual(item["followup"]["positions"], [])
        self.assertEqual(item["followup"]["suggestion"], item["suggestion"])
        self.assertEqual(item["followup"]["check"], item["check"])

    def test_sdk_handshake_rejects_unrequested_wrong_case_or_modified_context(self):
        class Fake:
            def __init__(self, frames):
                self.sent = []
                self.frames = iter(frames)

            def send(self, frame):
                self.sent.append(frame)

            def get(self):
                return next(self.frames)

        data = {rollback.STATES: {"1.1.state": "rolled_back"}, rollback.ROWS: {"1.1.row1": "same_request"},
                followup.TOOL: {"limited": False, "facts": {}}}
        frames = [{"op": "inspect", "case": "Q1", "tool": key} for key in data]
        for changed in [{"case": "Q2"}, {"tool": rollback.ROWS}, {"tool": "write"}]:
            worker = Fake([*frames[:2], frames[2] | changed])
            with self.assertRaisesRegex(ValueError, "SHIFT_DISPATCH"):
                rollback.via_sdk(worker, "Q1", data, "related", 2)
            self.assertEqual(len(worker.sent), 3)
        altered = [{"tool": key, "sha256": digest({})} for key in data]
        with self.assertRaisesRegex(ValueError, "SHIFT_FEEDBACK"):
            rollback.via_sdk(Fake([*frames, {"op": "cited", "case": "Q1", "trace": altered, "answer": None}]),
                             "Q1", data, "related", 2)

    def test_web_request_requires_pinned_bytes_and_a_supported_mode(self):
        batch = send(sample("conflict", 5), sample("missing", 5))
        body = {"op": "shift_follow", "mode": "related", "pin": digest(batch),
                "register_pin": digest(batch["register"]), "raw": canonical(batch).decode()}
        result = strict(web_verify.handle(canonical(body)))
        self.assertEqual(result["record"], canonical(audit(batch)).decode())
        self.assertEqual(result["record_pin"], digest(audit(batch)))
        for patch in [{"mode": "network"}, {"mode": None}, {"sdk_python": "path"}, {"pin": "a" * 64},
                      {"provider_requests": 1}, {"register_pin": "b" * 64}]:
            self.assertEqual(strict(web_verify.handle(canonical(body | patch)))["status"], "REJECTED")
