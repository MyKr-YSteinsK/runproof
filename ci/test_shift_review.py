"""The second opinion is checked against the exact shift. It never changes an underlying finding."""
from copy import deepcopy
import unittest

from integrations.openjiuwen.inquiry import review, rollback, shift, ticket
from integrations.openjiuwen.inquiry.samples import sample
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def answer(key, status, citations, *issues):
    return {"case": key, "status": status, "findings": list(issues), "citations": citations.split()}


def known_reply(batch):
    return {"format": review.REPLY, "batch_sha256": digest(batch), "missing": [], "answers": [
        answer("Q1", "manual_review", "1.1.row1 1.1.state", "ROLLBACK_CONFLICT"),
        answer("Q2", "manual_review", "2.1.state 2.1.row1", "ROLLBACK_CONFLICT"),
        answer("Q3", "manual_review", "3.1.state 7.1.state 3.1.row1", "TRANSACTION_CONFLICT", "ROLLBACK_CONFLICT"),
        answer("Q4", "ledger_confirmed", "8.2.state 8.2.original"),
        answer("Q5", "superseded", "5.1.row1 5.1.state"),
        answer("Q6", "no_effect", "6.1.state 6.1.receipts"),
    ]}


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first, cls.full = shift.example()
        cls.pin = digest(cls.full["register"])

    def grade(self, reply):
        return review.grade(self.full, self.pin, reply)

    def test_masked_worksheet_excludes_model_raw_ids_and_answers(self):
        sheet = review.worksheet(self.full, self.pin)
        raw = canonical(sheet)
        for packet in self.full["packets"]:
            item = packet["entries"][-1]
            for value in (item["source"]["request"]["id"], item["source"]["request"]["target"],
                          item["report"]["source_sha256"], item["report"]["engine"], digest(packet)):
                self.assertNotIn(value.encode(), raw)
            for row in item["source"]["receipts"] or []:
                self.assertNotIn(row["ref"].encode(), raw)
        self.assertNotIn(b'"assessment"', raw)
        self.assertNotIn(b'"citations"', raw)
        self.assertNotIn("4.1.state", sheet["facts"])
        self.assertEqual(sheet["facts"]["3.1.request"], sheet["facts"]["7.1.request"])
        self.assertFalse(self.grade(review.template(sheet))["matched"])

    def test_correct_reply_never_changes_pending(self):
        before = canonical(self.full)
        reply = known_reply(self.full)
        reply["answers"].reverse()
        result = self.grade(reply)
        self.assertTrue(result["matched"])
        self.assertEqual((result["inventory_status"], result["pending"]), ("REVIEW", 3))
        self.assertFalse(result["writes_authorized"])
        self.assertEqual(canonical(self.full), before)

    def test_reject_one_side_cross_case_or_imagined_row(self):
        for citations, code in (([], "MISSING_CITATION"), (["1.1.state"], "MISSING_CITATION"),
                                (["1.1.state", "2.1.row1"], "UNSUPPORTED_CITATION"),
                                (["1.1.row1", "1.1.state", "1.1.row1"], "REPEATED_CITATION"),
                                (["1.1.state", "1.1.row9"], "UNSUPPORTED_CITATION")):
            reply = known_reply(self.full)
            reply["answers"][0]["citations"] = citations
            result = self.grade(reply)
            self.assertFalse(result["matched"])
            self.assertIn(code, result["results"][0]["errors"])

    def test_old_advice_retry_and_hold_everything_cannot_pass(self):
        for proposal, code in (("no_effect", "WRONG_DISPOSITION"), ("retry", "RETRY_FORBIDDEN")):
            reply = known_reply(self.full)
            for row in reply["answers"][:2]:
                row["status"] = proposal
            grade = self.grade(reply)
            self.assertEqual([row["errors"] for row in grade["results"][:2]], [[code], [code]])
            self.assertFalse(grade["writes_authorized"])
        reply = known_reply(self.full)
        for row in reply["answers"]:
            row["status"] = "manual_review"
        self.assertEqual(sum(r["matched"] for r in self.grade(reply)["results"]), 3)

    def test_missing_reason_and_missing_case(self):
        reply = known_reply(self.full)
        reply["answers"][2]["findings"] = ["ROLLBACK_CONFLICT"]
        reply["answers"].pop()
        result = self.grade(reply)
        self.assertEqual(result["results"][2]["errors"], ["MISSING_FINDING"])
        self.assertEqual(result["results"][-1]["errors"], ["MISSING_ANSWER"])

    def test_previous_revision_and_superseded_version_are_not_current(self):
        reply = known_reply(self.full)
        reply["answers"][3]["citations"] = ["4.1.state", "4.1.original"]
        reply["answers"][4]["status"] = "save_confirmed"
        result = self.grade(reply)
        self.assertIn("UNSUPPORTED_CITATION", result["results"][3]["errors"])
        self.assertEqual(result["results"][4]["errors"], ["WRONG_DISPOSITION"])

    def test_reject_stale_scope_duplicate_unknown_and_write_fields(self):
        reply = known_reply(self.full)
        with self.assertRaisesRegex(ValueError, "STALE_REPLY"):
            review.grade(self.first, self.pin, reply)
        with self.assertRaisesRegex(ValueError, "WRONG_INVENTORY"):
            review.grade(self.first, self.pin, reply | {"batch_sha256": digest(self.first)})
        with self.assertRaisesRegex(ValueError, "FIELDS"):
            self.grade(reply | {"writes_authorized": True})
        with self.assertRaisesRegex(ValueError, "DUPLICATE_ANSWER"):
            self.grade(reply | {"answers": reply["answers"][:1] * 2})
        reply["answers"][0]["case"] = "Q9"
        with self.assertRaisesRegex(ValueError, "WRONG_CASE"):
            self.grade(reply)
        empty, _ = shift.receive(self.first["register"], self.pin, [])
        with self.assertRaisesRegex(ValueError, "NO_CASES"):
            review.grade(empty, self.pin, review.template(review.worksheet(empty, self.pin)))

    def test_assistant_cites_three_contradictions_and_abstains_elsewhere(self):
        result = rollback.audit(self.full, self.pin)
        self.assertEqual((result["matched_flags"], result["abstentions"]), (3, 3))
        self.assertEqual(result["provider_requests"], 0)
        self.assertEqual(result["rows"][3]["tools"], [rollback.STATES])
        self.assertEqual(result["rows"][5]["tools"], [rollback.STATES, rollback.ROWS])
        self.assertIsNone(result["rows"][5]["suggestion"])
        self.assertEqual(result["rows"][2]["suggestion"]["citations"], ["3.1.row1", "3.1.state", "7.1.state"])

    def test_assistant_cannot_silently_ignore_another_obstruction(self):
        src = sample("conflict", 12)
        src["receipts"][0]["value"] += 3
        batch, _ = shift.send([ticket.issue(src)])
        result = rollback.audit(batch, digest(batch["register"]))
        self.assertEqual(result["matched_flags"], 0)
        self.assertEqual(result["partial_flags"], 1)
        self.assertEqual(result["rows"][0]["check"]["missed"], ["RECEIPT_MISMATCH"])
        self.assertEqual(result["rows"][0]["check"]["uncited"], ["1.1.request"])
        self.assertIn("MISSING_FINDING", result["rows"][0]["check"]["errors"])
        self.assertFalse(result["writes_authorized"])

    def test_assistant_must_not_treat_unknown_as_an_opposing_transaction(self):
        batch, _ = shift.send([ticket.issue(sample(case, 28)) for case in ("conflict", "unknown")])
        result = rollback.audit(batch, digest(batch["register"]))
        row, = result["rows"]
        self.assertEqual(row["suggestion"]["findings"], ["ROLLBACK_CONFLICT"])
        self.assertEqual(row["check"]["missed"], ["NO_CLOSURE"])
        self.assertEqual(row["check"]["errors"], ["MISSING_FINDING"])

    def test_worker_refuses_wrong_tool_or_feedback(self):
        class Fake:
            def send(self, frame):
                self.sent = strict(canonical(frame))

        bridge = Fake()
        data = {rollback.STATES: {"1.1.state": "committed"}, rollback.ROWS: {}}
        for case, tool in [("Q9", rollback.STATES), ("Q1", rollback.ROWS)]:
            bridge.get = lambda: {"op": "inspect", "case": case, "tool": tool}
            with self.assertRaisesRegex(ValueError, "SHIFT_DISPATCH"):
                rollback.via_sdk(bridge, "Q1", data)
        bridge.get = iter([{"op": "inspect", "case": "Q1", "tool": rollback.STATES},
                           {"op": "cited", "case": "Q1", "trace": [], "answer": None}]).__next__
        with self.assertRaisesRegex(ValueError, "SHIFT_FEEDBACK"):
            rollback.via_sdk(bridge, "Q1", deepcopy(data))
