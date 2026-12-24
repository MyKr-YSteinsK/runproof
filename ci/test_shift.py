"""Cross-file controls for an offline shift. Keep a disagreement distinct from corrupt evidence."""
from copy import deepcopy
from itertools import permutations
import unittest

from ci.test_inquiry_ticket import confirmed_proposal
from integrations.openjiuwen.inquiry import conflicts, shift, ticket
from integrations.openjiuwen.inquiry.policy import RULE, rule
from integrations.openjiuwen.inquiry.samples import CASES, sample
from integrations.openjiuwen.inquiry.sources import canonical, digest


def make(case, seed=321):
    return ticket.issue(sample(case, seed))


def summarize(*packets):
    result, _ = shift.send(packets)
    return result["report"]["cases"]


def codes(case):
    return {finding["code"] for finding in case["findings"]}


def pin(batch):
    return digest(batch["register"])


class Disagreement(unittest.TestCase):
    def test_one_ticket_parity_and_every_citation_resolves(self):
        for name in CASES:
            with self.subTest(name=name):
                packet = make(name)
                result, = summarize(packet)
                last = packet["entries"][0]
                self.assertEqual(result["status"], last["handoff"]["status"])
                self.assertEqual(result["next"], last["handoff"]["next"])
                self.assertEqual(codes(result), set(last["report"]["assessment"]["authority"]["issues"]))
                for at in result["support"] + [p for f in result["findings"] for p in f["at"]]:
                    self.assertIn(at.split(".")[-1], conflicts.facts(last))

    def test_two_individually_valid_opposites_are_held_in_either_order(self):
        for a, b in (("success", "rollback"), ("config", "config_rollback")):
            for first, second in permutations([make(a), make(b)]):
                self.assertNotEqual(summarize(first)[0]["status"], "manual_review")
                self.assertNotEqual(summarize(second)[0]["status"], "manual_review")
                result, = summarize(first, second)
                self.assertEqual(result["heads"], [1, 2])
                self.assertEqual(result["status"], "manual_review")
                self.assertEqual(codes(result), {"TRANSACTION_CONFLICT", "ROLLBACK_CONFLICT"})
                self.assertEqual(result["next"], ["reconcile_transaction"])
                with self.assertRaisesRegex(ValueError, "REPLACED_TRANSACTION"):
                    ticket.issue(second["entries"][0]["source"], previous=first)

    def test_same_raw_identifiers_in_different_domains_are_separate(self):
        refund, config = summarize(make("success"), make("config"))
        self.assertEqual(refund["key"].split(":")[1], config["key"].split(":")[1])
        self.assertEqual([refund["status"], config["status"]], ["ledger_confirmed", "save_confirmed"])

    def test_same_request_with_changed_target_or_amount_must_not_split(self):
        for key, value in [("target", "O-OTHER"), ("value", 1901)]:
            src = sample("success", 321)
            src["request"][key] = src["receipts"][0][key] = value
            if key == "value":
                src["state"]["current"] = src["state"]["before"] + value
            else:
                src["state"][key] = value
            result, = summarize(make("success"), ticket.issue(src))
            self.assertIn("REQUEST_CONFLICT", codes(result))
            self.assertEqual(result["status"], "manual_review")

    def test_no_majority_or_duplicate_receipt_support(self):
        src = sample("success", 321)
        ballot = ticket.issue(src, rule(src, RULE))
        row, = summarize(ballot, make("success"), make("copies"), make("outage"))
        self.assertEqual(codes(row), {"NO_READBACK"})
        self.assertEqual(summarize(make("copies"))[0]["support"], ["1.1.state", "1.1.row1"])
        self.assertEqual(row["status"], "manual_review")

    def test_same_ref_between_two_owners_points_at_both_rows(self):
        other = sample("success", 22)
        other["receipts"][0]["ref"] = sample("success", 321)["receipts"][0]["ref"]
        for row in summarize(make("success"), ticket.issue(other)):
            self.assertEqual(row["findings"], [{"code": "REUSED_RECEIPT", "at": ["1.1.row1", "2.1.row1"]}])
        first = sample("restored", 29)
        first["original"]["receipt"]["ref"] = other["receipts"][0]["ref"]
        first["original_sha256"] = digest(first["original"])
        for row in summarize(ticket.issue(first), ticket.issue(other)):
            self.assertEqual(row["findings"][0]["at"], ["1.1.original", "2.1.row1"])
        first["original"]["export"] = "REPLACEMENT"
        self.assertNotIn("REUSED_RECEIPT", codes(summarize(ticket.issue(first), ticket.issue(other))[1]))

    def test_maximal_duplicate_set_retains_every_row_but_requires_one_conflicting_pair(self):
        packets = []
        for seed in range(shift.MAX_FILES):
            src = sample("success", seed)
            src["receipts"] = [src["receipts"][0] | {"ref": "T-SHARED"} for _ in range(12)]
            packets.append(ticket.issue(src))
        batch, _ = shift.send(packets)
        self.assertEqual(batch["packets"], packets)
        for slot, case in enumerate(batch["report"]["cases"], 1):
            self.assertEqual(codes(case), {"REUSED_RECEIPT"})
            points = case["findings"][0]["at"]
            self.assertEqual(len(points), 2)
            self.assertIn(f"{slot}.1.row1", points)

    def test_foreign_row_can_disprove_another_tickets_rollback(self):
        src = sample("success", 12)
        src["receipts"].append(sample("success", 321)["receipts"][0])
        held, ok = summarize(ticket.issue(src), make("rollback"))
        self.assertEqual(held["findings"], [{"code": "ROLLBACK_CONFLICT", "at": ["2.1.state", "1.1.row2"]}])
        self.assertEqual(ok["status"], "ledger_confirmed")

    def test_misfiled_state_can_dispute_but_never_establish_the_result(self):
        other = sample("success", 23)
        other["state"] = sample("rollback", 17)["state"]
        misplaced = ticket.issue(other)
        result = summarize(make("success", 17), misplaced)
        self.assertEqual(result[0]["findings"], [{"code": "MISFILED_STATE", "at": ["1.1.state", "2.1.state"]}])
        self.assertIn("WRONG_STATE", codes(result[1]))
        self.assertEqual(codes(summarize(make("outage", 17), misplaced)[0]), {"NO_READBACK"})
        self.assertEqual(summarize(make("rollback", 17), misplaced)[-1]["status"], "no_effect")

    def test_unknown_is_only_a_gap_not_a_conflicting_transaction(self):
        for name in ("success", "rollback"):
            result, = summarize(make(name), make("unknown"))
            self.assertEqual(codes(result), {"NO_CLOSURE"})

    def test_different_refs_and_pins_are_not_silent_replacements(self):
        src = sample("restored", 321)
        src["original"]["receipt"]["ref"] = "T-DIFFERENT"
        src["original_sha256"] = digest(src["original"])
        case, = summarize(make("restored"), ticket.issue(src))
        self.assertEqual(codes(case), {"MULTIPLE_RECEIPTS", "PIN_CONFLICT"})

    def test_revision_prefix_and_independent_version_conflict(self):
        base, other = make("config"), make("later")
        self.assertEqual(codes(summarize(base, other)[0]), {"CURRENT_VERSION_CONFLICT"})
        revision = ticket.issue(sample("later", 321), previous=base)
        case, = summarize(revision, base)
        self.assertEqual(case["heads"], [1])
        self.assertEqual(case["status"], "superseded")
        self.assertEqual(case["support"], ["1.2.state", "1.2.row1"])

    def test_fork_keeps_both_paths_and_prior_hold(self):
        base = make("outage")
        left = ticket.issue(sample("success", 321), previous=base)
        alternative = sample("success", 321)
        alternative["receipts"].append(alternative["receipts"][0].copy())
        right = ticket.issue(alternative, previous=base)
        case, = summarize(left, base, right)
        self.assertEqual(case["heads"], [1, 3])
        self.assertEqual(codes(case), {"FORKED_REVISION"})
        self.assertEqual(base["entries"][0]["handoff"]["status"], "manual_review")

    def test_model_disagreement_is_preserved_even_when_rules_can_close(self):
        doc = sample("rollback", 78)
        result, = summarize(ticket.issue(doc, confirmed_proposal(doc)), ticket.issue(doc))
        self.assertEqual(codes(result), {"PROPOSAL_HELD"})

    def test_receipt_replay_only_allows_identical_steps(self):
        src = sample("success", 11)
        original = ticket.issue(src, confirmed_proposal(src))
        other = sample("success", 12)
        with self.assertRaisesRegex(ValueError, "REPEATED_MODEL_RECEIPT"):
            summarize(original, ticket.issue(other, confirmed_proposal(other)))

    def test_imported_intents_do_not_merge_by_alias(self):
        src = sample("config", 7)
        origin = {"kind": "config", "intent_sha256": digest(1), "snapshot_sha256": digest(2),
                  "source_sha256": digest(src), "reason": "ORIGINAL_RECEIPT_AND_HISTORY_MATCH"}
        row, = summarize(ticket.issue(src, origin=origin), ticket.issue(src, origin=origin | {"intent_sha256": digest(3)}))
        self.assertEqual(codes(row), {"ORIGIN_CONFLICT"})


class Register(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first, cls.full = shift.example()
        cls.pin = pin(cls.full)

    def test_two_archived_errors_and_two_disposition_changes(self):
        report = self.full["report"]
        self.assertEqual((report["status"], len(report["cases"]), report["pending"]), ("REVIEW", 6, 3))
        for packet in self.full["packets"][:2]:
            item = packet["entries"][0]
            self.assertEqual(item["report"]["proposal"], "rolled_back")
            self.assertEqual(item["report"]["assessment"]["decision"], "hold")
        changes = shift.compare(self.first, self.pin, self.full, self.pin)
        self.assertEqual(changes["added"], [7, 8])
        self.assertEqual([row["change"] for row in changes["cases"]],
                         ["STILL_HELD", "STILL_HELD", "NEW_HOLD", "RESOLVED_LOCALLY", "UNCHANGED", "UNCHANGED"])
        self.assertEqual(self.first["report"]["missing"], [7, 8])
        self.assertEqual(self.first["report"]["status"], "INCOMPLETE")
        self.assertEqual(self.full["report"]["cases"][3]["heads"], [8])
        self.assertEqual(changes["cases"][3]["cleared"], ["MISSING_ORIGINAL", "WRONG_REQUEST"])

    def test_renamed_reordered_and_repeated_have_identical_bytes(self):
        inputs = list(reversed(self.full["packets"])) + self.full["packets"][:3]
        same, ignored = shift.receive(self.full["register"], self.pin, inputs)
        self.assertEqual(ignored, 3)
        self.assertEqual(canonical(same), canonical(self.full))
        base = make("success")
        one, ignored = shift.send([base, base, deepcopy(base)])
        self.assertEqual((ignored, len(one["packets"])), (2, 1))

    def test_arrival_order_cannot_become_authority(self):
        base = [make("success"), make("rollback"), make("config")]
        full, _ = shift.send(base)
        for order in permutations(base):
            part, _ = shift.receive(full["register"], pin(full), [])
            self.assertEqual(part["report"]["status"], "INCOMPLETE")
            for packet in order:
                part, _ = shift.supply(part, pin(full), [packet])
            self.assertEqual(canonical(full), canonical(part))

    def test_unregistered_replacement_same_count_or_wrong_pin(self):
        with self.assertRaisesRegex(ValueError, "UNREGISTERED_TICKET"):
            shift.supply(self.first, self.pin, [self.full["packets"][-1], make("success", 999)])
        with self.assertRaisesRegex(ValueError, "WRONG_REGISTER"):
            shift.verify(self.full, "0" * 64)
        with self.assertRaisesRegex(ValueError, "NO_ADDITIONS"):
            shift.supply(self.first, self.pin, self.first["packets"][:2])
        with self.assertRaisesRegex(ValueError, "INVALID_REGISTER"):
            reg = {"format": shift.REGISTER, "tickets": [digest(1)] * 2}
            shift.receive(reg, digest(reg), [])

    def test_untrusted_report_and_hidden_omission(self):
        for key, value in (("writes_authorized", True), ("pending", False), ("cases", []), ("status", "CHECKED")):
            batch = deepcopy(self.full)
            batch["report"][key] = value
            with self.assertRaisesRegex(ValueError, "BATCH_CHANGED"):
                shift.verify(batch, self.pin)
        batch = deepcopy(self.full)
        batch["packets"][2] = None
        with self.assertRaisesRegex(ValueError, "BATCH_CHANGED"):
            shift.verify(batch, self.pin)
        batch["packets"][2] = batch["packets"][1]
        with self.assertRaisesRegex(ValueError, "WRONG_SLOT"):
            shift.verify(batch, self.pin)

    def test_resealed_outer_digest_cannot_fix_an_invented_decision(self):
        forged = deepcopy(self.full)
        packet = forged["packets"][0]
        packet["entries"][0]["report"]["assessment"]["decision"] = "rolled_back"
        forged["register"]["tickets"][0] = digest(packet)
        with self.assertRaisesRegex(ValueError, "DECISION_MISMATCH"):
            shift.verify(forged, pin(forged))

    def test_extend_requires_completed_scope_and_compare_keeps_every_old_file(self):
        with self.assertRaisesRegex(ValueError, "FINISH_REGISTER_FIRST"):
            shift.supply(self.first, self.pin, [make("success", 1)], extend=True)
        extended, _ = shift.supply(self.full, self.pin, [make("success", 1)], extend=True)
        self.assertNotEqual(pin(extended), self.pin)
        self.assertTrue(shift.compare(self.full, self.pin, extended, pin(extended))["extended"])
        with self.assertRaisesRegex(ValueError, "DIFFERENT_REGISTER"):
            shift.compare(extended, pin(extended), self.full, self.pin)
        with self.assertRaisesRegex(ValueError, "DROPPED_TICKET"):
            shift.compare(self.full, self.pin, self.first, self.pin)
        shuffled, _ = shift.send(reversed(self.full["packets"]))
        with self.assertRaisesRegex(ValueError, "DIFFERENT_REGISTER"):
            shift.compare(self.first, self.pin, shuffled, pin(shuffled))

    def test_file_bounds_before_acceptance(self):
        with self.assertRaisesRegex(ValueError, "TOO_MANY_FILES"):
            shift.send([make("success")] * (shift.MAX_FILES + 1))
        with self.assertRaisesRegex(ValueError, "TICKET_SET_TOO_LARGE"):
            shift.send([{"junk": "A" * shift.MAX_INPUT}])
        with self.assertRaisesRegex(ValueError, "NONCANONICAL_FILE"):
            shift.unpack(canonical(self.full) + b"\n", shift.MAX_BATCH)
        with self.assertRaisesRegex(ValueError, "DUPLICATE_KEY"):
            shift.unpack(b'{"x":1,"x":2}', 60)
        with self.assertRaisesRegex(ValueError, "WRONG_FILE"):
            shift.unpack(canonical(self.full), shift.MAX_BATCH, digest(3))
