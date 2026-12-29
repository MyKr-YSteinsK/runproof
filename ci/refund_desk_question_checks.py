"""One opportunity to ask. Hold on no reply, no distinction, or an unrelated original."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from unittest.mock import Mock, patch

from ci.refund_desk_archive_checks import start
from ci.refund_desk_clue_checks import act, response
from ci.refund_desk_intake_checks import ask, respond
from ci.refund_walk_checks import call
from demo import refund_desk as host
from demo import refund_walk
from integrations.openjiuwen.inquiry import clarify_agent, desk_clues as clues, desk_question as single
from integrations.openjiuwen.inquiry import desk_review, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def choose(board, number, use="recorded"):
    return act(board, "one", number=number, use=use, record_sha256=single.REFERENCE if number else None)


class DeskQuestionChecks:
    def test_desk_study_duplicate_size_explains_how_to_change_the_inputs(self):
        _, file, packet = self.packet()
        pin = digest(packet)
        base = ["desk-study", str(file), pin]
        initial = file.read_bytes()

        def run(*options):
            buf = StringIO()
            with redirect_stdout(buf):
                code = refund_walk.main([*base, *options])
            self.assertEqual(code, 3)
            return buf.getvalue().splitlines()

        for mode in ([], ["--question-range"]):
            for language, hint in (
                ([], "单看一组请去掉 --also。合并比较请使用一组三笔和一组六笔的完整交接。"),
                (["--en"], "Omit --also to check one group. To compare two groups, use a three-request handoff and a six-request handoff."),
            ):
                with self.subTest(mode=mode, language=language):
                    self.assertEqual(run(*mode, *language, "--also", str(file), pin),
                                     ["DESK_STOPPED replay REPEATED_SIZE", hint])
                    wrong, advice = run(*mode, *language, "--also", str(file), "0" * 64)
                    self.assertEqual(wrong, "DESK_STOPPED transfer WRONG_TRANSFER")
                    self.assertNotIn("--also", advice)
                    self.assertRegex(advice, r"独立保存的指纹|independently held digests")
        self.assertEqual(file.read_bytes(), initial)

    def test_desk_single_offline_study_replays_one_shelf_per_request_and_never_resumes_a_refund(self):
        board, file, packet = self.packet()
        pin = digest(packet)
        initial = file.read_bytes()
        with patch.object(host.native, "session", side_effect=AssertionError):
            result = call(self, 0, "desk-study", file, pin)
        self.assertEqual(file.read_bytes(), initial)
        self.assertEqual(result["status"], "QUESTION_STUDY_CHECKED")
        self.assertFalse(result["new_refund_attempts"] or result["provider_requests"] or result["writes_authorized"])
        study = result["report"]
        self.assertEqual(digest(study), result["report_sha256"])
        self.assertEqual((study["sizes"], study["messages"], study["verbatim_quotes"]), ([6], 24, 24))
        self.assertEqual((study["recorded_tokens"], study["recorded_peak_nano_cny"]), (13515, 22053840))
        self.assertEqual(study["groups"][0]["substituted"]["status"], "WRONG_FILE")
        totals = study["totals"]
        self.assertEqual(totals["recorded"]["misread"], [8])
        self.assertEqual(totals["terms"]["misread"], [13, 14, 15, 16, 21, 22])
        self.assertEqual(totals["declared"]["misread"], [])
        for name, matched, asked, unavailable in (("existing", 12, 144, 108), ("terms", 16, 60, 12),
                                                  ("recorded", 22, 66, 0), ("declared", 24, 72, 0)):
            row = totals[name]
            self.assertEqual((row["matched"], row["questions"], row["unanswered"]), (matched, asked, unavailable))
            self.assertEqual(row["reads"], row["matched"])
            self.assertEqual((row["wrong"], row["withheld"]), (0, 144-matched))
        self.assertEqual(call(self, 3, "desk-study", file, "0"*64)["reason"], "WRONG_TRANSFER")
        self.assertEqual(call(self, 3, "desk-study", board.path, board.pin)["reason"], "RECORD_NEEDS_CASE")
        self.assertEqual(call(self, 3, "desk-study", file, pin, "--also", file, pin)["reason"], "REPEATED_SIZE")

    def test_desk_single_actual_download_rebuilds_without_original_sdk_and_rejects_a_new_label(self):
        b = self.waiting_desk()
        choose(b, 8, "station")
        packet = act(b, "handoff")
        file = b.folder.parent / "contact pending.json"
        file.write_bytes(packet["handoff"].encode())
        entry = file, packet["sha256"]
        with patch.object(clues, "original", side_effect=AssertionError), patch.object(host.native, "session",
                                                                                     side_effect=AssertionError):
            checked = call(self, 2, "desk-check", *entry)
            self.assertEqual((checked["clues"][0]["reads"], checked["clues"][0]["questions"]), (0, 1))
            self.assertEqual(checked["clues"][0]["one"]["number"], 8)
            original, _ = host.handoff.receive(entry, {}, publish=False)
        b.publish(original, new=True, resumed=True)
        self.assertEqual(act(b, "handoff")["handoff"], packet["handoff"])
        b.command(response(b, "b"))
        self.assertEqual(b.doc["result"]["decision"], "rolled_back")
        self.assertTrue(b.doc["result"]["review"])
        forged = strict(file.read_bytes())
        forged["record"]["clues"][0]["one"]["source"]["advice"]["field"] = "station"
        forged["record_sha256"] = digest(forged["record"])
        bad = file.with_name("retagged.json")
        bad.write_bytes(canonical(forged))
        self.assertEqual(call(self, 3, "desk-check", bad, digest(forged))["reason"], "QUESTION_CHANGED")

    def test_desk_single_model_missed_the_counter_keep_both_the_note_and_the_correction(self):
        b = self.desk_board()
        opening = b.doc
        options = b.snapshot()["question_options"]
        self.assertEqual((options["default"], options["unique"]), ("station", {"station": 2, "batch": 2, "channel": 0}))
        self.assertEqual(len(options["cards"]), 24)
        card = options["cards"][7]
        self.assertNotIn("available", card)
        self.assertIn("service desk number", card["note"])
        self.assertEqual(card["terms"], "station")
        self.assertEqual(card["advice"]["field"], "none")
        with patch.object(clues, "original", side_effect=AssertionError):
            choose(b, 8)
            stopped = desk.verify(b.case, b.doc)
            self.assertEqual(clues.summary(stopped)[0]["questions"], 0)
            self.assertEqual(clues.summary(stopped)[0]["reads"], 0)
            self.assertNotIn("applicant", b.snapshot())
            for op in ("clues", "one", "reuse", "deliver"):
                with self.assertRaises(host.server.Rejected):
                    act(b, op)
            start(b, "ticket")
            waiting = choose(b, 8, "station")
            self.assertEqual(waiting["applicant"], {"station": "b"})
            self.assertFalse(b.doc["deliveries"] or b.doc["observed"]["reads"])
            self.assertEqual(clues.pending(b.doc)["one"]["source"], card)
        with patch.object(clues, "original", wraps=clues.original) as read:
            sent = b.command(response(b, "b"))
            self.assertEqual(read.call_count, 1)
            self.assertEqual(read.call_args.args[2], 5)
        self.assertNotIn("applicant", sent)
        self.assertEqual(desk.verify(b.case, b.doc), b.doc)
        result = clues.summary(b.doc)[0]
        self.assertEqual((result["questions"], result["reads"], result["status"]), (1, 1, "MATCH"))
        self.assertEqual(result["one"]["source"], card)
        self.assertEqual(b.doc["result"], desk.deliver(b.case, opening, 5)["result"])
        for en, marker in ((False, "人工选择"), (True, "Operator chose")):
            notice = host.recovery.clue_text(result, lambda a, z: z if en else a)
            for phrase in (marker, card["note"], card["advice"]["quote"]):
                self.assertIn(phrase, notice)

    def test_desk_single_uses_only_the_chosen_column_and_never_spends_a_second_question(self):
        b = self.desk_board()
        r = ask(b)[1]
        respond(b, r["events"], kind="example")
        self.assertEqual(b.doc["route"]["turn"], 2)
        waiting = choose(b, 13)
        self.assertEqual(waiting["applicant"], {"batch": "pm"})
        entry = clues.pending(b.doc)
        self.assertEqual(entry["public"]["fields"], ["batch"])
        self.assertEqual(entry["public"]["limit"], 1)
        self.assertFalse(entry["public"]["answers"])
        delivered = b.command(response(b, "pm"))
        self.assertTrue(delivered["can_reuse"])
        self.assertNotIn("question_options", delivered)
        with self.assertRaises(host.server.Rejected):
            act(b, "clues")
        with self.assertRaises(host.server.Rejected):
            choose(b, 0, "batch")
        with self.assertRaisesRegex(ValueError, "ONE_QUESTION_ONLY"):
            desk.clarify(b.case, b.doc)
        act(b, "reuse")
        actual = desk.verify(b.case, b.doc)
        self.assertEqual(actual["schema"], single.VERSION)
        self.assertTrue(host.describe(actual)["review"])
        self.assertEqual(actual["result"]["decision"], "rolled_back")
        first, second = actual["clues"]
        self.assertEqual(first["one"], second["one"])
        self.assertEqual(digest(first), second["source_sha256"])
        self.assertNotEqual(first["selection"]["position"], second["selection"]["position"])
        self.assertNotEqual(first["public"]["session"], second["public"]["session"])
        self.assertEqual([(r["questions"], r["reads"]) for r in clues.summary(actual)], [(1, 1), (0, 1)])

    def test_desk_single_cannot_assume_an_answer_refusal_no_progress_and_no_unique_branch(self):
        b = self.desk_board()
        situations = ((0, "none", None, "LIMIT"), (19, "recorded", None, "LIMIT"),
                      (11, "recorded", None, "NO_UNIQUE_BRANCH"), (0, "station", "a", "LIMIT"),
                      (0, "station", "other", "CONFLICT"), (1, "recorded", "refused", "REFUSED"),
                      (1, "recorded", "unavailable", "LIMIT"))
        with patch.object(clues, "original", side_effect=AssertionError):
            for number, use, value, reason in situations:
                start(b, "ticket")
                choose(b, number, use)
                if value:
                    b.command(response(b, value))
                checked = desk.verify(b.case, b.doc)
                row, = clues.summary(checked)
                self.assertEqual((row["questions"], row["reads"], row["reason"]), (int(bool(value)), 0, reason))
                self.assertEqual(row["status"], "SKIPPED")
                self.assertFalse(checked["result"] or checked["observed"]["reads"])
                self.assertFalse(checked["deliveries"] or clues.memory(checked))
                self.assertTrue(desk_review.stopped(desk_review.history(desk_review.Checked(digest(checked), "r", checked))))
                self.assertTrue(all(note["reason"] == "pickup_stopped" for note, *_ in host.notes.options(checked)))

    def test_desk_single_distinguish_misremembered_reply_and_substituted_bytes(self):
        b = self.desk_board()
        with patch.object(clues, "original", wraps=clues.original) as pick:
            choose(b, 0, "station")
            item = response(b, "c")
            held = b.command(item)
            self.assertEqual(pick.call_args.args[2], 6)
            self.assertEqual(pick.call_count, 1)
            self.assertNotIn(b.case.row(6)["events_sha256"], canonical(held).decode())
            with self.assertRaises(host.server.Rejected):
                b.command(item)
            self.assertEqual(held, b.command({"op": "sync"}))
            self.assertEqual(pick.call_count, 1)
        self.assertEqual(clues.summary(desk.verify(b.case, b.doc))[0]["status"], "WRONG_FILE")
        start(b, "ticket")
        choose(b, 7)
        with patch.object(clues, "original", return_value=b"unrelated") as pick:
            b.command(response(b, "b"))
            pick.assert_called_once()
        one, = clues.summary(b.doc)
        self.assertEqual((one["status"], one["reads"]), ("WRONG_FILE", 1))
        self.assertFalse(b.doc["observed"]["reads"] or b.doc["deliveries"] or b.doc["result"])
        self.assertNotIn(b"unrelated", canonical(b.doc["clues"]))
        with self.assertRaisesRegex(ValueError, "CLUE_MISMATCH"):
            desk.verify(b.case, b.doc)

    def test_desk_single_bad_command_changed_archive_or_wrong_scope_never_ask(self):
        b = self.desk_board()
        pin, file = b.pin, b.path
        with patch.object(clues, "exchange", side_effect=AssertionError):
            good = {"number": 8, "use": "recorded", "record_sha256": single.REFERENCE}
            for change in ({"number": True}, {"number": -1}, {"number": 0}, {"number": 25}, {"number": "8"},
                           {"use": "ticket"}, {"use": ["none"]}, {"note": "actual text"}, {"choice": "c"},
                           {"record_sha256": "a" * 64}, {"position": 1}):
                with self.assertRaises(host.server.Rejected):
                    act(b, "one", **(good | change))
            with patch.object(single, "ARCHIVE", file):
                self.assertFalse(b.snapshot()["question_options"]["cards"])
                with self.assertRaises(host.server.Rejected):
                    choose(b, 1)
            self.assertEqual((b.pin, b.path), (pin, file))
        with patch.object(single, "ARCHIVE", file):
            self.assertEqual(choose(b, 0, "station")["applicant"], {"station": "b"})
            b.command(response(b, "b"))
            self.assertEqual(desk.verify(b.case, b.doc), b.doc)

    def test_desk_single_does_not_bypass_registered_inventory(self):
        b = self.filed_board()
        self.assertNotIn("question_options", b.snapshot())
        with self.assertRaisesRegex(host.server.Rejected, "REGISTERED_ONLY"):
            choose(b, 1)

    def test_desk_single_same_column_different_note_or_correction_rejects_old_reply(self):
        case = self.desk_case()
        before = desk.begin(case, 5, "ticket")
        a, b, c = [desk.clarify(case, before, one=single.plan(i, u))
                   for i, u in ((1, "recorded"), (1, "station"), (2, "recorded"))]
        def respond_to(doc):
            return clues.clarify.reply(clues.pending(doc)["steps"][0], "value", "b")
        with patch.object(clues, "original", side_effect=AssertionError):
            for other in (b, c):
                with self.assertRaisesRegex(ValueError, "STALE_CLUE"):
                    desk.clarify(case, other, answer=respond_to(a))
        hit = desk.clarify(case, b, answer=respond_to(b))
        rows = [desk_review.Checked(digest(doc), "fifth", desk.verify(case, doc)) for doc in (a, b, c, hit)]
        report = desk_review.compare(rows)
        paths = [report["paths"][r["path"]] for r in report["entries"]]
        self.assertEqual([len(p["continued_in"]) for p in paths], [0, 1, 0, 0])
        self.assertFalse(report["differences"])

    def test_desk_single_rebuilds_note_reply_and_provenance_before_accepting_a_resealed_record(self):
        b = self.desk_board()
        start(b)
        choose(b, 8, "station")
        b.command(response(b, "b"))
        act(b, "reuse")
        valid = desk.verify(b.case, b.doc)
        edits = [(("schema",), clues.VERSION), (("clues", 0, "one", "use"), "recorded"),
                 (("clues", 0, "one", "source", "advice", "quote"), "this request"),
                 (("clues", 0, "one", "source", "reply_sha256"), "c"*64),
                 (("clues", 0, "one", "source", "note"), "new note"), (("clues", 0, "one", "number"), True),
                 (("clues", 1, "one"), single.plan(1, "recorded")), (("clues", 0, "public", "limit"), 2),
                 (("clues", 0, "public", "answers", 0, "value"), "c"), (("clues", 1, "reuse"), False)]
        for path, value in edits:
            forged = deepcopy(valid)
            part = forged
            for k in path[:-1]:
                part = part[k]
            part[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                desk.verify(b.case, forged)

    def test_desk_single_sdk_receives_no_target_message_or_future_answer(self):
        case = self.desk_case()
        before = desk.begin(case, 5, "ticket")
        agent = Mock()
        def answer():
            public = agent.send.call_args.args[0]["catalog"]
            return clarify_agent.frame(public, clues.clarify.decide(public))
        agent.get.side_effect = answer
        waiting = desk.clarify(case, before, agent, one=single.plan(7, "recorded"))
        only, = agent.send.call_args.args
        self.assertEqual(only, {"op": "clarification_step", "catalog": waiting["clues"][0]["public"]})
        self.assertEqual(only["catalog"]["fields"], ["station"])
        self.assertEqual(only["catalog"]["answers"], [])
        text = canonical(only).decode()
        for private in (before["waiting"]["expected"], before["waiting"]["reference"],
                        case.row(5)["request"], single.plan(7, "recorded")["source"]["note"]):
            self.assertNotIn(private, text)
        agent.get.side_effect = None
        agent.get.return_value = {**answer(), "op": "finished"}
        with self.assertRaisesRegex(ValueError, "CLUE_AGENT"), patch.object(clues, "original", side_effect=AssertionError):
            desk.clarify(case, before, agent, one=single.plan(7, "recorded"))
