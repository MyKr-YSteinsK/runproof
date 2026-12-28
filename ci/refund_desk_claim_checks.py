"""Distinguish the ledger, a later receipt, settlement and authority on the same desk record."""
from copy import deepcopy
from hashlib import sha256
from unittest.mock import patch

from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_walk_checks import call
from demo import refund_desk_note as notes, refund_desk_review as batch
from integrations.openjiuwen.inquiry import desk_review as review, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest


def answers(doc):
    return {item["claim"]: item for item, _, _ in notes.options(doc)}


class DeskClaimChecks:
    def test_desk_claim_only_asserts_ledger_effect_at_the_decision_and_receipt_at_the_read(self):
        case = self.desk_case()
        for turn in range(1, 7):
            with self.subTest(turn=turn):
                doc = desk.begin(case, turn, "both")
                items = answers(doc)
                outcome = {key: (r["verdict"], r["decided_at_step"]) for key, r in items.items()}
                yes, no = "SUPPORTED", "CONTRADICTED"
                unknown = ("UNKNOWN", None)
                self.assertEqual(outcome, {
                    "posted": ((yes, 3), (no, 3), unknown)[(turn - 1) % 3],
                    "rolled_back": ((no, 3), (yes, 3), unknown)[(turn - 1) % 3],
                    "receipt": ((yes, 2), (no, 2), unknown)[(turn - 1) % 3],
                    "settled": unknown, "not_settled": unknown, "retry": ("NO_AUTHORITY", None),
                })
                self.assertEqual([v["note"].encode() for v in notes.choices(doc)], list(map(canonical, items.values())))
                for item in items.values():
                    self.assertEqual(item["record_sha256"], digest(doc))
                    self.assertEqual(item["amount_fen"], 2500)
                    self.assertFalse(item["issuer_verified"] or item["writes_authorized"])
                    self.assertEqual(len(item["steps"]), len(doc["steps"]))
                    for lang in ("zh", "en"):
                        self.assertEqual(len(item[lang]["steps"]), len(doc["steps"]))
                if turn in (3, 6):
                    receipt = items["receipt"]
                    self.assertEqual(receipt["after_close_refund_receipts"], 1)
                    self.assertEqual([row["outcome"] for row in receipt["steps"]], ["state_unavailable", "hold"])
                    self.assertIn("Unchecked does not mean zero", receipt["en"]["basis"])
                else:
                    state, receipts, _ = items["receipt"]["steps"]
                    self.assertEqual((state["change_fen"], receipts["count"]),
                                     (2500, 1) if turn in (1, 4) else (0, 0))

    def test_desk_claim_never_uses_the_closed_original_when_the_holder_declines_or_cannot_supply(self):
        case = self.desk_case()
        first = desk.begin(case, 4, "none")
        wrong = desk.deliver(case, first, 1)
        for doc in (first, wrong, desk.deliver(case, first, "declined"),
                    desk.deliver(case, wrong, "unavailable"), desk.deliver(case, wrong, 1)):
            self.assertFalse(doc["observed"]["reads"])
            if doc["result"]:
                self.assertEqual(doc["original"]["receipts"]["refund"], 1)
            for key, item in answers(doc).items():
                self.assertEqual(item["verdict"], "NO_AUTHORITY" if key == "retry" else "UNKNOWN")
                self.assertTrue(item["review"])
                self.assertIsNone(item["decided_at_step"])
                self.assertIsNone(item["after_close_refund_receipts"])
                self.assertIn("尚未查账", item["zh"]["summary"])
                self.assertNotIn("state", [e["action"] for e in item["steps"]])

    def test_desk_claim_after_a_correction_keeps_the_mismatched_delivery_and_review(self):
        board, file, packet = self.packet()
        before = answers(packet["record"])["rolled_back"]
        board.command({"op": "deliver", "item": 5, "expect": board.pin})
        cmd = ("desk-check", board.path, board.pin, "--case", *board.pair, "--claim", "rolled_back")
        result = call(self, 2, *cmd)
        self.assertTrue(result["claim_supported"] and result["review"])
        self.assertFalse(result["note_checked"])
        item = result["note"]
        self.assertEqual([e["outcome"] for e in item["steps"]],
                         ["mismatch", "match", "rolled_back", "receipts", "rolled_back"])
        self.assertEqual((item["decided_at_step"], item["excluded"]), (5, 1))
        self.assertIn("须追查来源", item["zh"]["next"])
        target = file.with_name("claim.json")
        target.write_bytes(canonical(before))
        self.assertEqual(call(self, 3, *cmd, "--note", target, digest(before))["reason"], "NOTE_MISMATCH")
        target.write_bytes(canonical(item))
        self.assertEqual(call(self, 3, "desk-check", file, digest(packet), "--note", target,
                              digest(item))["reason"], "NOTE_MISMATCH")
        self.assertIn("* 5", terminal(self, *cmd, "--note", target, digest(item), "--en", expected=2))

    def test_desk_claim_verified_note_can_still_be_unsupported_or_forbid_a_retry(self):
        board = self.desk_board()
        self.forbid_new_refunds()
        board.command({"op": "deliver", "item": 5, "expect": board.pin})
        cmd = ("desk-check", board.path, board.pin, "--case", *board.pair)
        target = board.folder.parent / "check this.json"
        for key, verdict in (("rolled_back", "SUPPORTED"), ("receipt", "CONTRADICTED"),
                             ("settled", "UNKNOWN"), ("retry", "NO_AUTHORITY")):
            item = answers(board.doc)[key]
            target.write_bytes(canonical(item))
            result = call(self, 0 if key == "rolled_back" else 2, *cmd, "--note", target, digest(item))
            self.assertEqual((result["note"]["verdict"], result["note_sha256"]), (verdict, digest(item)))
            self.assertTrue(result["note_checked"])
            self.assertFalse(result["review"])
            self.assertEqual(result["claim_supported"], key == "rolled_back")
            self.assertEqual(result["sdk_calls_this_command"], 0)
        self.assertEqual(call(self, 3, *cmd, "--note", target, digest(item), "--claim", "receipt")["reason"],
                         "OTHER_CLAIM")

    def test_desk_claim_reconstructs_both_languages_and_every_step_even_with_a_new_digest(self):
        board = self.desk_board()
        board.command({"op": "deliver", "item": 5, "expect": board.pin})
        target = board.folder.parent / "claim.json"
        good = answers(board.doc)["settled"]
        target.write_bytes(canonical(good))
        with self.assertRaisesRegex(ValueError, "NOTE_PIN"):
            notes.check(board.doc, None, (target, "0" * 64))
        for change in ({"verdict": "SUPPORTED"}, {"amount_fen": 2600}, {"turn": 2},
                       {"steps": good["steps"][1:]}, {"steps": good["steps"][::-1]},
                       {"case_sha256": "0" * 64}, {"writes_authorized": True},
                       {"zh": {**good["zh"], "basis": "顾客已收到钱。"}},
                       {"en": {**good["en"], "next": "Retry now."}}):
            raw = canonical({**good, **change})
            target.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "NOTE_MISMATCH"):
                notes.check(board.doc, None, (target, sha256(raw).hexdigest()))
        target.write_bytes(canonical(good))
        with self.assertRaisesRegex(ValueError, "NOTE_MISMATCH"):
            notes.check(desk.begin(board.case, 2, "ticket"), None, (target, digest(good)))
        with patch.object(notes.files, "read", side_effect=[canonical(good), b"{}"]):
            with self.assertRaisesRegex(ValueError, "NOTE_CHANGED"):
                notes.check(board.doc, None, (target, digest(good)))

    def test_desk_claim_batch_keeps_both_versions_strict_and_marks_legacy_wording(self):
        board, file, packet = self.packet()
        out = board.folder.parent / "group"
        saved = call(self, 2, "desk-review", "--entry", file, digest(packet), "--out", out)
        cmd = cli(saved["check"])
        report = saved["report"]
        self.assertEqual(report["schema"], review.SCHEMA)
        path, = report["claims"].values()
        self.assertEqual({k: v["verdict"] for k, v in path.items()},
                         {k: item["verdict"] for k, item in answers(packet["record"]).items()})
        forged = deepcopy(report)
        next(iter(forged["claims"].values()))["retry"]["verdict"] = "SUPPORTED"
        (out / "review.json").write_bytes(canonical(forged))
        self.assertEqual(call(self, 3, *cmd[:-1], digest(forged))["reason"], "REVIEW_MISMATCH")
        legacy = {k: v for k, v in report.items() if k != "claims"}
        legacy["schema"] = review.LEGACY
        (out / "review.json").write_bytes(canonical(legacy))
        check = (*cmd[:-1], digest(legacy))
        self.assertIn(call(self, 3, *check)["reason"], ("REVIEW_CHANGED", "FILE_SIZE"))
        for page, english in (("index.html", False), ("english.html", True)):
            (out / page).write_bytes(batch.view.page(legacy, english, batch.view.style()))
        checked = call(self, 2, *check)
        self.assertTrue(checked["legacy_wording"])
        self.assertFalse(checked["customer_settlement_verified"])
        self.assertEqual(checked["report"], legacy)
