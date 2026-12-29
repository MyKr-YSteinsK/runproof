"""The answer to a handoff question must address the right request, even when outcomes coincide."""
from copy import deepcopy
from unittest.mock import Mock, patch

from ci.refund_desk_archive_checks import collect
from ci.refund_desk_clue_checks import act, supply
from ci.refund_desk_recovery_checks import terminal
from ci.refund_walk_checks import call
from demo import refund_desk as host
from integrations.openjiuwen.inquiry import desk_agent, desk_intake as intake, desk_review, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest


def ask(board, note=None):
    return act(board, "intake", note=note or intake.example(board.case, False))["registrations"]


def respond(board, *refs, kind="entered"):
    return act(board, "register", question_sha256=board.doc["intake"]["question_sha256"],
               originals=list(refs), kind=kind)


def finish(board, turn):
    act(board, "deliver", item=turn)
    act(board, "deliver", item=turn)
    return desk.verify(board.case, board.doc)


class DeskIntakeChecks:
    def test_desk_intake_note_cannot_start_a_request_even_with_one_valid_alias_and_receipt(self):
        b = self.desk_board()
        receipt = next(iter(intake.directory(b.case).owners))
        with patch.object(desk_agent, "advance", side_effect=AssertionError("no agent before selection")):
            rows = ask(b, intake.example(b.case, False) + receipt)
            view = b.command({"op": "sync"})
            entry = b.doc["intake"]
            self.assertEqual((entry["request_mentions"], entry["receipt_mentions"], entry["amount_matches"]), (1, 1, 6))
            self.assertIsNone(view["target"])
            self.assertFalse(view["notes"] or b.doc["steps"] or b.doc["observed"]["reads"])
            self.assertFalse(b.doc["route"] or b.doc["result"] or b.doc["original"] or b.doc["waiting"])
            self.assertNotIn("after_close", view["record"])
            for ref in (rows[0]["request"], receipt):
                respond(b, ref, kind="example" if ref == rows[0]["request"] else "entered")
                self.assertEqual(b.doc["intake"]["status"], "NEED_DIGEST")
            self.assertEqual(desk.verify(b.case, b.doc), b.doc)

    def test_desk_intake_unknown_duplicate_and_conflicting_references_never_pick_the_known_one(self):
        b = self.desk_board()
        a, c = ask(b)[:2]
        unknown = "events:" + "a" * 64
        for refs, status in [([unknown, c["ticket"]], "RECHECK_SCOPE"), ([a["ticket"]] * 2, "DUPLICATE"),
                             ([a["events"], c["ticket"]], "CONFLICT")]:
            respond(b, *refs)
            self.assertEqual(b.doc["intake"]["status"], status)
            self.assertIsNone(b.doc["route"])
        respond(b, a["ticket"], a["events"])
        self.assertEqual(b.doc["route"]["turn"], 1)
        self.assertEqual(b.doc["intake"]["issues"], ["PRIOR_REGISTER"])
        self.assertFalse(b.doc["observed"]["reads"])
        self.assertTrue(host.describe(finish(b, 1))["review"])

    def test_desk_intake_copied_fingerprint_and_missing_replies_stop_after_four(self):
        b = self.desk_board()
        ref = intake.examples(b.case)[2]["ticket"]
        ask(b, "Please reuse " + ref.upper())
        respond(b, ref)
        self.assertEqual(b.doc["intake"]["status"], "COPIED")
        for _ in range(intake.MAX_REPLIES - 1):
            respond(b, kind="absent")
        self.assertEqual(len(b.doc["intake"]["history"]), intake.MAX_REPLIES)
        self.assertNotIn("registrations", b.snapshot())
        self.assertFalse(b.doc["intake"]["question_sha256"] or b.doc["result"])
        with self.assertRaises(host.server.Rejected):
            respond(b, ref)
        self.assertEqual(desk.verify(b.case, b.doc), b.doc)

    def test_desk_intake_stale_tabs_and_wrong_questions_cannot_switch_the_current_request(self):
        b = self.desk_board()
        row = ask(b)[2]
        pin = b.pin
        payload = dict(op="register", originals=[row["ticket"]], kind="example",
                       question_sha256=b.doc["intake"]["question_sha256"])
        respond(b, kind="absent")
        current = b.snapshot()
        for expect in (pin, b.pin):
            with self.assertRaises(host.server.Rejected):
                b.command({**payload, "expect": expect})
        self.assertEqual(current, b.command({"op": "sync"}))
        respond(b, row["ticket"])
        self.assertEqual(b.doc["route"]["turn"], 3)
        with self.assertRaises(host.server.Rejected):
            respond(b, row["ticket"])
        self.assertEqual(finish(b, 3)["result"]["decision"], "hold")
        self.assertFalse(b.doc["refund_attempts"] or b.doc["writes_authorized"])

    def test_desk_intake_rejects_oversized_notes_paths_and_unasked_file_operations(self):
        b = self.desk_board()
        ask(b)
        position = b.pin
        for note in (" ", "x" * 241, "abc\x00", 42, "aa\u202eb"):
            with self.assertRaises(host.server.Rejected):
                act(b, "intake", note=note)
        for ref in ("../fake", None, {"path": "elsewhere"}, 7, "f" * 81):
            with self.assertRaises(host.server.Rejected):
                respond(b, ref)
        for op in ("clues", "collect", "deliver", "reuse"):
            with self.assertRaises(host.server.Rejected):
                act(b, op)
        self.assertEqual(position, b.pin)
        self.assertFalse(b.stopped)

    def test_desk_intake_matches_by_registration_and_keeps_identity_separate_from_file_delivery(self):
        b = self.desk_board()
        r = ask(b)[1]
        respond(b, r["events"], kind="example")
        self.assertEqual((b.doc["route"]["turn"], b.doc["route"]["start"]), (2, "none"))
        self.assertEqual(set(b.doc["missing"]), {"ticket", "events"})
        self.assertFalse(b.doc["observed"]["files"] or b.doc["observed"]["reads"])
        self.assertEqual(b.doc["waiting"]["to"], "initiator")
        final = finish(b, 2)
        self.assertEqual((final["result"]["decision"], final["result"]["review"]), ("rolled_back", False))
        self.assertEqual(final["intake"]["issues"], ["REQUEST"])
        self.assertTrue(host.describe(final)["review"])
        for note, _, _ in host.notes.options(final):
            self.assertTrue(note["review"])
            self.assertIn("登记", note["zh"]["next"])
            self.assertIn("register", note["en"]["next"])

    def test_desk_intake_flags_amount_receipt_and_handoff_only_for_the_actual_request(self):
        b = self.desk_board()
        receipt = next(k for k, v in intake.directory(b.case).owners.items() if v == 1)
        r = ask(b, f"¥20 · {receipt} · T-AAAAAAAA")[1]
        respond(b, r["ticket"])
        self.assertEqual(b.doc["intake"]["issues"], ["AMOUNT", "UNKNOWN_RECEIPT", "OTHER_RECEIPT"])
        act(b, "deliver", item="declined")
        self.assertFalse(desk.verify(b.case, b.doc)["observed"]["reads"])
        active = ask(b, "Check yesterday's CNY 25 refund")
        respond(b, active[0]["ticket"])
        self.assertFalse(host.describe(finish(b, 1))["review"])
        self.assertNotIn("intake", desk.begin(b.case, 1, "none"))

    def test_desk_intake_retains_mismatched_delivery_and_does_not_charge_it_as_registration(self):
        b = self.desk_board()
        r = ask(b, "CNY 25")[4]
        respond(b, r["ticket"])
        act(b, "deliver", item=1)
        self.assertFalse(b.doc["observed"]["reads"])
        self.assertEqual(len(b.doc["excluded"]), 1)
        doc = finish(b, 5)
        counts = host.describe(doc)
        self.assertEqual((counts["intake"]["questions"], counts["observed"]["requests"]), (1, 3))
        self.assertTrue(counts["review"])
        self.assertEqual(counts["result"]["decision"], "rolled_back")

    def test_desk_intake_rejects_a_forged_selection_before_the_first_agent_step(self):
        b = self.desk_board()
        row = ask(b)[3]
        respond(b, row["ticket"])
        changed = deepcopy(b.doc["intake"])
        changed["selected"]["turn"] = 1
        with patch.object(desk_agent, "advance", side_effect=AssertionError("forged")):
            with self.assertRaises(ValueError):
                desk.register(b.case, changed)
        for key in ("note", "issues", "history", "opening", "questions"):
            bad = deepcopy(b.doc)
            bad["intake"][key] = {"history": [], "issues": [], "questions": True}.get(key, "different")
            with self.assertRaises(ValueError, msg=key):
                desk.verify(b.case, bad)

    def test_desk_intake_stripping_registration_or_using_another_session_invalidates_the_prompts(self):
        b = self.desk_board()
        row = ask(b)[4]
        respond(b, row["ticket"])
        one = finish(b, 5)
        old = deepcopy(one)
        old["schema"] = desk.VERSION
        del old["intake"]
        with self.assertRaises(ValueError):
            desk.verify(b.case, old)
        ask(b)
        respond(b, row["ticket"])
        other = {**one, "intake": b.doc["intake"]}
        with self.assertRaises(ValueError):
            desk.verify(b.case, other)
        direct = desk.begin(b.case, 5, "none")
        self.assertEqual(desk.verify(b.case, direct), direct)

    def test_desk_intake_sdk_query_does_not_include_a_note_directory_or_answer_key(self):
        b = self.desk_board()
        row = ask(b, "PRIVATE_MARKER · 25 元")[2]
        prior = b.doc["intake"]
        reply = dict(kind="example", originals=[row["ticket"]], question_sha256=prior["question_sha256"])
        entry = intake.extend(b.case, prior, reply)
        python = desk.register(b.case, entry)
        route = {**python["route"], "engines": ["openjiuwen"]}
        expected = desk.replay(b.case, route, entry=entry)
        q = expected["steps"][0]["question"]
        wire = Mock()
        wire.get.side_effect = [desk_agent.plan(q)[1], {"op": "desk_paused", "calls": expected["dispatches"][0]}]
        self.assertEqual(desk.register(b.case, entry, wire), expected)
        sent = canonical([call.args[0] for call in wire.send.call_args_list])
        for private in ("PRIVATE_MARKER", row["request"], row["ticket"][7:], "after_close", "decision", "intake"):
            self.assertNotIn(private.encode(), sent)
        self.assertEqual(python["steps"], expected["steps"])
        self.assertEqual(desk.recorded_calls(expected), 1)

    def test_desk_intake_archive_only_reads_after_selection_and_keeps_the_pending_slot(self):
        b = self.filed_board()
        r = ask(b)[4]
        with patch.object(host.archive.Archive, "take", side_effect=AssertionError("premature")):
            with self.assertRaises(host.server.Rejected):
                collect(b)
            respond(b, r["ticket"])
        view = collect(b)
        self.assertEqual([v["owner"] for v in view["archive"]["receipts"]], ["initiator", "operator"])
        self.assertEqual(desk.verify(b.case, b.doc)["result"]["decision"], "rolled_back")

    def test_desk_intake_clue_memory_and_selected_holder_remain_bound_to_this_registration(self):
        b = self.desk_board()
        respond(b, ask(b)[1]["events"])
        card = desk.clues.applicant(b.case, b.doc)
        supply(b, card["channel"], card["batch" if card["channel"] == "web" else "station"])
        first = b.doc
        act(b, "reuse")
        self.assertEqual(b.doc["schema"], intake.VERSION)
        self.assertEqual(desk.verify(b.case, b.doc)["result"]["decision"], "rolled_back")
        self.assertEqual(b.doc["clues"][-1]["before_sha256"], digest(first))
        changed = deepcopy(b.doc)
        changed["clues"][0]["before_sha256"] = "a" * 64
        with self.assertRaises(ValueError):
            desk.verify(b.case, changed)

    def test_desk_intake_can_prepare_check_and_resume_the_registration_without_a_claim(self):
        b = self.waiting_desk()
        saved = call(self, 0, "desk-prepare", "--case", *b.pair, "--intake", "--out", b.folder.parent / "pending")
        pair = saved["file"], saved["sha256"]
        self.assertEqual((saved["turn"], saved["waiting_for"], saved["first_question_sdk_calls"]),
                         (None, "registration", 0))
        verified = call(self, 2, "desk-check", *pair)
        self.assertFalse(verified["steps"] or verified["finished"] or verified["observed"]["reads"])
        self.assertIn("尚未选单", terminal(self, "desk-check", *pair, expected=2))
        self.assertEqual(call(self, 3, "desk-check", *pair, "--claim", "posted")["reason"], "REGISTRATION_REQUIRED")
        self.assertEqual(call(self, 3, "desk", "--handoff", *pair, "--intake")["reason"], "INTAKE_WITH_RESUME")
        original, _ = host.handoff.receive(pair, {}, publish=False)
        view = b.publish(original, new=True, resumed=True)
        self.assertTrue(view["resumed_unchanged"])
        self.assertEqual(act(b, "handoff")["sha256"], pair[1])
        respond(b, view["registrations"][1]["ticket"])
        finish(b, 2)
        note, raw, pin = next(n for n in host.notes.options(b.doc) if n[0]["claim"] == "rolled_back")
        file = b.folder / "specific.json"
        file.write_bytes(raw)
        verified = call(self, 2, "desk-check", b.path, b.pin, "--case", *b.pair, "--note", file, pin)
        self.assertTrue(verified["claim_supported"] and verified["review"])
        self.assertEqual(verified["note"], note)

    def test_desk_intake_review_detects_two_different_subjects_even_with_the_same_business_result(self):
        b = self.waiting_desk()
        rows = ask(b, "test <img> · CNY 25")
        original = b.doc
        entries = []

        def save(n):
            packet = act(b, "handoff")
            path = b.folder / f"registration{n}.json"
            path.write_bytes(packet["handoff"].encode())
            entries.extend(["--entry", path, packet["sha256"]])

        save(0)
        for turn in (2, 5):
            b.publish(original, new=True, resumed=True)
            respond(b, rows[turn - 1]["ticket"])
            self.assertEqual(finish(b, turn)["result"]["decision"], "rolled_back")
            save(turn)
        out = b.folder.parent / "review registrations"
        saved = call(self, 2, "desk-review", *entries, "--out", out)
        report = saved["report"]
        self.assertEqual((report["counts"]["openings"], report["counts"]["requests"], report["counts"]["ends"]),
                         (1, 2, 2))
        diff, = report["differences"]
        self.assertEqual(diff["to"], "registration")
        self.assertEqual(diff["question"], original["intake"]["question_sha256"])
        checked = call(self, 2, "desk-review", "--check", out, saved["review_sha256"], "--select", 1)
        self.assertEqual(checked["selected"]["answered_in"], [2, 3])
        self.assertNotIn("resume", checked["selected"])
        for page, marker in (("index.html", "登记指向第 5 笔"), ("english.html", "Registration for request 2")):
            content = (out / page).read_text(encoding="utf-8")
            self.assertIn(marker, content)
            self.assertNotIn("<img>", content)

    def test_desk_intake_matching_ticket_and_event_replies_do_not_invent_a_conflict(self):
        b = self.desk_board()
        r = ask(b)[0]
        first = b.doc
        entries = []
        for kind in ("ticket", "events"):
            b.publish(first, new=True, resumed=True)
            respond(b, r[kind])
            done = finish(b, 1)
            entries.append(desk_review.Checked(b.pin, r["request"], done))
        report = desk_review.compare(entries)
        self.assertEqual(report["counts"]["ends"], 2)
        self.assertFalse(report["review"] or report["differences"])
        with self.assertRaises(ValueError):
            desk_review.compare(entries, schema=desk_review.LEGACY)
