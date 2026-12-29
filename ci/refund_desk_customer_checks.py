"""A valid registration, file pair and correct conclusion can still belong to another request."""
from copy import deepcopy
from unittest.mock import patch

from ci.refund_desk_archive_checks import collect
from ci.refund_desk_clue_checks import act, response
from ci.refund_desk_intake_checks import ask, finish, respond
from ci.refund_desk_question_checks import choose
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_walk_checks import call
from demo import refund_desk as host
from integrations.openjiuwen.inquiry import desk_agent, desk_intake as intake, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical


def open_for(board, customer=2, note="昨天那笔 25 元退款超时了。"):
    return act(board, "intake", note=note, customer=customer)["registrations"]


def reference(board, number):
    return board.case.row(number)["request"] + "@" + intake.directory(board.case).manifest


def packet(board, name):
    item = act(board, "handoff")
    file = board.folder / (name + ".json")
    file.write_bytes(item["handoff"].encode())
    return file, item["sha256"]


class DeskCustomerChecks:
    def test_desk_customer_wrong_register_is_stopped_before_an_agent_or_original_is_requested(self):
        board = self.desk_board()
        with patch.object(desk_agent, "advance", side_effect=AssertionError("premature call")):
            first, second, *_ = open_for(board)
            self.assertEqual(board.doc["schema"], intake.CUSTOMER_VERSION)
            self.assertEqual(board.doc["intake"]["customer"]["reference"], reference(board, 2))
            respond(board, first["ticket"])
            self.assertEqual(board.doc["intake"]["status"], "OTHER_REQUEST")
            self.assertFalse(board.doc["route"] or board.doc["steps"] or board.doc["observed"]["reads"])
            self.assertFalse(board.doc["waiting"] or board.doc["deliveries"] or board.doc["original"])
            self.assertFalse(board.snapshot()["notes"] or desk.recorded_calls(board.doc))
            for op in ("deliver", "one", "clues", "collect"):
                with self.assertRaises(host.server.Rejected):
                    act(board, op, item=1)
        respond(board, second["events"])
        self.assertEqual(board.doc["waiting"]["to"], "initiator")
        self.assertEqual(board.doc["intake"]["issues"], ["OTHER_REQUEST"])
        self.assertFalse(board.doc["observed"]["reads"])
        doc = finish(board, 2)
        self.assertEqual(doc["result"]["decision"], "rolled_back")
        self.assertTrue(host.describe(doc)["review"])
        self.assertFalse(doc["refund_attempts"] or doc["writes_authorized"])

    def test_desk_customer_no_alias_amount_or_copied_digest_substitutes_for_registration(self):
        board = self.desk_board()
        ref = reference(board, 2)
        ticket = intake.examples(board.case)[1]["ticket"]
        second = open_for(board, ref, "25 元 " + ticket)[1]
        self.assertEqual(board.doc["intake"]["customer"]["kind"], "entered")
        for refs, status in [([second["request"]], "NEED_DIGEST"), ([ticket], "COPIED"),
                             ([second["events"]] * 2, "DUPLICATE"), ([], "NO_REPLY")]:
            respond(board, *refs, kind="entered" if refs else "absent")
            self.assertEqual(board.doc["intake"]["status"], status)
        self.assertFalse(board.doc["intake"]["question_sha256"] or board.doc["route"])
        self.assertTrue(intake.needs_review(desk.verify(board.case, board.doc)))
        with self.assertRaises(host.server.Rejected):
            respond(board, second["events"])

    def test_desk_customer_three_references_keep_all_conflicts_and_unknowns(self):
        board = self.desk_board()
        a, b, c, *_ = open_for(board)
        respond(board, a["ticket"], a["events"], b["ticket"])
        self.assertEqual(board.doc["intake"]["status"], "CONFLICT")
        respond(board, b["ticket"], "events:" + "0" * 64)
        self.assertEqual(board.doc["intake"]["status"], "RECHECK_SCOPE")
        respond(board, c["events"])
        self.assertEqual(board.doc["intake"]["status"], "OTHER_REQUEST")
        self.assertFalse(board.doc["route"])
        respond(board, b["events"], b["ticket"])
        self.assertEqual(board.doc["intake"]["issues"], ["PRIOR_REGISTER", "OTHER_REQUEST"])
        self.assertEqual(desk.verify(board.case, board.doc)["route"]["turn"], 2)

    def test_desk_customer_bad_or_partial_customer_input_never_starts_an_unbound_round(self):
        board = self.desk_board()
        before = board.path, board.pin, board.rounds
        ref = reference(board, 2)
        alias, batch = ref.split("@")
        for bad in [None, True, 0, 7, 2.0, [], {}, "", "2", alias, batch, alias + "@" + "0" * 64,
                    "R-" + "0" * 20 + "@" + batch, ref.lower(), ref + "\n", ref[:-1], ref + "a"]:
            with self.assertRaises(host.server.Rejected, msg=str(bad)):
                open_for(board, bad)
            self.assertEqual(before, (board.path, board.pin, board.rounds))
        self.assertEqual(board.path.read_bytes(), canonical(board.doc))

    def test_desk_customer_same_nonce_and_note_cannot_reuse_a_reply_for_another_request(self):
        board = self.desk_board()
        with patch.object(intake, "uuid4") as random:
            random.return_value.hex = "a" * 32
            first = open_for(board, 2)[0]
            old = board.doc["intake"]
            open_for(board, 5)
            latest = board.doc["intake"]
        self.assertNotEqual(old["opening"], latest["opening"])
        with self.assertRaises(host.server.Rejected):
            act(board, "register", kind="example", originals=[first["ticket"]], question_sha256=old["question_sha256"])
        self.assertFalse(board.doc["route"])
        self.assertEqual(board.doc["intake"], latest)

    def test_desk_customer_replay_rejects_changing_or_removing_the_copy_and_earlier_dispute(self):
        board = self.desk_board()
        a, b, *_ = open_for(board)
        respond(board, a["ticket"])
        respond(board, b["ticket"])
        doc = finish(board, 2)
        for key, value in [("kind", "entered"), ("turn", True), ("turn", 1), ("reference", reference(board, 5))]:
            changed = deepcopy(doc)
            changed["intake"]["customer"][key] = value
            with self.assertRaises(ValueError):
                desk.verify(board.case, changed)
        changed = deepcopy(doc)
        changed["schema"] = intake.VERSION
        del changed["intake"]["customer"]
        with self.assertRaises(ValueError):
            desk.verify(board.case, changed)
        changed = deepcopy(doc)
        changed["intake"]["history"][0]["status"] = "NO_REPLY"
        changed["intake"]["issues"] = []
        with self.assertRaises(ValueError):
            desk.verify(board.case, changed)

    def test_desk_customer_same_outcome_wrong_subject_is_rejected_in_both_forms_before_claim(self):
        board = self.waiting_desk()
        target = reference(board, 2)
        other = reference(board, 5)
        item = open_for(board, target)[1]
        respond(board, item["ticket"])
        finish(board, 2)
        full = packet(board, "matched")
        for entry in [full, (board.path, board.pin, "--case", *board.pair)]:
            accepted = call(self, 0, "desk-check", *entry, "--for-request", target, "--claim", "rolled_back")
            self.assertEqual(accepted["request_check"], "FROM_OPENING")
            self.assertTrue(accepted["claim_supported"])
            with patch.object(host.notes, "check", side_effect=AssertionError("wrong request")):
                refused = call(self, 3, "desk-check", *entry, "--for-request", other, "--claim", "rolled_back")
            self.assertEqual(refused["reason"], "CUSTOMER_MISMATCH")
            self.assertFalse({"result", "note", "claim_supported", "recovery"} & refused.keys())
        self.assertEqual(packet(board, "again")[0].read_bytes(), full[0].read_bytes())

    def test_desk_customer_old_undisputed_handoff_can_match_only_at_review(self):
        board = self.waiting_desk()
        rows = ask(board, "25 元")
        respond(board, rows[4]["events"])
        finish(board, 5)
        full = packet(board, "older")
        old = call(self, 0, "desk-check", *full)
        self.assertNotIn("request_check", old)
        matched = call(self, 0, "desk-check", *full, "--for-request", reference(board, 5))
        self.assertEqual(matched.pop("request_check"), "AT_REVIEW")
        self.assertEqual(matched, old)
        denied = call(self, 3, "desk-check", *full, "--for-request", reference(board, 2))
        self.assertEqual(denied["reason"], "CUSTOMER_MISMATCH")
        self.assertFalse(denied["writes_authorized"])

    def test_desk_customer_wrong_batch_does_not_publish_a_handoff_or_print_a_foreign_id(self):
        board = self.waiting_desk()
        open_for(board)
        full = packet(board, "pending")
        ref = reference(board, 2)
        changed = ref.split("@")[0] + "@" + "e" * 64
        # Rebuilding the pinned case writes temporary originals. A rejected pairing must leave none behind.
        work = board.folder.parent
        before = set(work.rglob("*"))
        with (patch.object(host.handoff.io, "write_new", wraps=host.handoff.io.write_new) as writes,
              patch.object(host.server, "LocalDesk", side_effect=AssertionError("started"))):
            rejected = call(self, 3, "desk", "--handoff", *full, "--for-request", changed)
        self.assertTrue(writes.called)
        self.assertFalse(any(event.args[0].name == "record.json" for event in writes.call_args_list))
        self.assertEqual(set(work.rglob("*")), before)
        self.assertEqual(rejected["reason"], "CUSTOMER_BATCH")
        self.assertNotIn(changed.encode(), canonical(rejected))
        self.assertNotIn("recovery", rejected)
        refused = terminal(self, "desk-check", *full, "--for-request", ref + " & exit")
        self.assertNotIn("& exit", refused)
        self.assertIn("CUSTOMER_REFERENCE", refused)

    def test_desk_customer_prepared_opening_waits_for_registration_even_if_the_copy_matches(self):
        board = self.waiting_desk()
        info = call(self, 0, "desk-prepare", "--case", *board.pair, "--customer", 2,
                    "--out", board.folder.parent / "new opening")
        self.assertEqual((info["turn"], info["first_question_sdk_calls"], info["waiting_for"]), (None, 0, "registration"))
        ref = info["customer_copy"]["reference"]
        self.assertEqual(ref, reference(board, 2))
        full = info["file"], info["sha256"]
        checked = call(self, 2, "desk-check", *full, "--for-request", ref)
        self.assertEqual(checked["request_check"], "OPENING_ONLY")
        self.assertFalse(checked["steps"] or checked["observed"]["reads"])
        self.assertIn("尚未核准发起登记", terminal(self, "desk-check", *full, "--for-request", ref, expected=2))
        self.assertIn("Registration is still unresolved",
                      terminal(self, "desk-check", *full, "--for-request", ref, "--en", expected=2))
        ask(board)
        old = packet(board, "unbound")
        refused = call(self, 3, "desk-check", *old, "--for-request", ref)
        self.assertEqual(refused["reason"], "CUSTOMER_UNBOUND")

    def test_desk_customer_incompatible_start_rejected_before_any_synthetic_activity(self):
        with patch.object(host, "prepare", side_effect=AssertionError("unexpected preparation")):
            for args, reason in [(("--customer", 5), "CUSTOMER_NUMBER"),
                                 (("--for-request", "untrusted"), "CUSTOMER_INPUT")]:
                result = call(self, 3, "desk", "--new", *args)
                self.assertEqual(result["reason"], reason)
                self.assertNotIn("recovery", result)
        self.assertNotIn("untrusted", terminal(self, "desk", "--new", "--for-request", "untrusted"))

    def test_desk_customer_resume_preserves_external_comparison_before_loading_sdk(self):
        board, args = self.restored_sdk_args()
        other = reference(board, 2)
        with patch.object(host.refund_case.source, "check_sdk", side_effect=AssertionError("wrong subject")):
            rejected = call(self, 3, *args, "--for-request", other)
        self.assertEqual(rejected["reason"], "CUSTOMER_MISMATCH")
        self.assertNotIn("recovery", rejected)
        target = reference(board, 5)
        with patch.object(host.refund_case.source, "check_sdk", side_effect=ValueError("MISSING_SDK")):
            saved = call(self, 3, *args, "--for-request", target)
        for kind in ("verify", "resume"):
            command = cli(saved["recovery"][kind])
            self.assertEqual(command[command.index("--for-request") + 1], target)
            self.assertIn("--for-request " + target, saved["recovery"][kind])

    def test_desk_customer_bound_session_rejects_retargeting_and_replays_one_answer(self):
        board = self.desk_board()
        ref = reference(board, 2)
        rows = open_for(board, ref)
        board.for_request = ref
        for op, args in [("intake", {"note": "25 元"}), ("begin", {"turn": 1, "start": "both"})]:
            with self.assertRaisesRegex(host.server.Rejected, "FIXED_REQUEST"):
                act(board, op, **args)
        respond(board, rows[1]["ticket"])
        self.assertTrue(board.snapshot()["request_checked"])
        self.assertIn("--for-request " + ref, board.commands()["verify"])
        choose(board, 13)
        board.command(response(board, "pm"))
        act(board, "reuse")
        doc = desk.verify(board.case, board.doc)
        self.assertEqual(doc["schema"], intake.CUSTOMER_VERSION)
        self.assertEqual(doc["result"]["decision"], "rolled_back")
        self.assertNotIn(ref.encode(), canonical(doc["steps"]))

    def test_desk_customer_deposit_cannot_collect_after_wrong_registration(self):
        board = self.filed_board()
        rows = open_for(board, 5)
        respond(board, rows[1]["ticket"])
        with patch.object(host.archive.Archive, "take", side_effect=AssertionError("collection")):
            with self.assertRaises(host.server.Rejected):
                collect(board)
        respond(board, rows[4]["ticket"])
        view = collect(board)
        self.assertEqual([r["owner"] for r in view["archive"]["receipts"]], ["initiator", "operator"])
        checked = desk.verify(board.case, board.doc)
        self.assertTrue(intake.needs_review(checked))
        self.assertEqual(checked["intake"]["customer"]["turn"], 5)
