"""A range is an upper bound on questions. It cannot answer one, extend a reply or open a file."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from unittest.mock import Mock, patch

from ci.refund_desk_archive_checks import start
from ci.refund_desk_clue_checks import act, response
from ci.refund_desk_customer_checks import open_for, packet, reference
from ci.refund_desk_intake_checks import respond
from ci.refund_desk_question_checks import choose
from ci.refund_walk_checks import call
from community.openjiuwen import clarify
from demo import refund_desk as host
from demo import refund_desk_study
from integrations.openjiuwen.inquiry import clarify_agent, desk_clues as clues, desk_range as ranges, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict

PAIR = ("channel", "station")


def confirm(board, allowed=PAIR, *, number=2, share=False, field="station"):
    return act(board, "range", number=number, allowed=list(allowed), share=share, field=field,
               record_sha256=ranges.REFERENCE if number else None)


class DeskRangeChecks:
    def test_desk_range_study_explains_only_the_sets_with_different_results(self):
        allowed = ["channel", "batch"]
        report = {
            "alternatives": {"by_set": [
                {"allowed": ["channel"], "best_fixed": 2, "adaptive": 2},
                {"allowed": allowed, "best_fixed": 4, "adaptive": 7},
            ]},
            "groups": [
                {"size": 6, "controls": [
                    {"allowed": allowed, "declared": {"asked": "batch", "status": status}}
                    for status in ["MATCH"] * 4 + ["SKIPPED", "WRONG_FILE"]
                ]},
                {"size": 3, "controls": [
                    {"allowed": allowed, "declared": {"asked": "channel", "status": "MATCH"}}
                    for _ in range(3)
                ]},
            ],
        }
        before = deepcopy(report)
        out = StringIO()
        with redirect_stdout(out):
            refund_desk_study.show_range_differences(report, lambda zh, en: en)
        self.assertEqual(out.getvalue().splitlines(), [
            "Channel / Time of day · Best fixed matched 4. Table-based choice matched 7.",
            "  6 requests · Asked about Time of day. Matched 4.",
            "  3 requests · Asked about Channel. Matched 3.",
        ])
        self.assertEqual(report, before)
        report["alternatives"]["by_set"].pop()
        with redirect_stdout(out := StringIO()):
            refund_desk_study.show_range_differences(report, lambda zh, en: zh)
        self.assertEqual(out.getvalue().strip(), "在每种许可范围内，按表选问和最佳固定问法取对的件数相同。")

    def test_desk_range_study_reports_stopped_capture_separately_and_never_fills_the_gaps(self):
        _, file, packet = self.packet()
        pin = digest(packet)
        original = file.read_bytes()
        with patch.object(host.native, "session", side_effect=AssertionError("no model or SDK")):
            result = call(self, 0, "desk-study", file, pin, "--question-range")
        self.assertEqual(original, file.read_bytes())
        self.assertFalse(result["provider_requests"] or result["new_refund_attempts"] or result["writes_authorized"])
        study = result["report"]
        self.assertEqual(result["report_sha256"], digest(study))
        self.assertEqual((study["messages"], study["translation_pairs"], study["sizes"]), (24, 12, [6]))
        self.assertEqual(study["groups"][0]["substituted"]["status"], "WRONG_FILE")
        self.assertEqual(study["alternatives"]["conditions"], 48)
        self.assertEqual(study["alternatives"]["declared"], {"questions": 36, "matched": 12, "unanswered": 0})
        self.assertNotIn("recorded", study["totals"])
        stopped = study["recorded"]
        self.assertEqual(stopped["status"], "INCOMPLETE_TRIAL")
        self.assertIsNone(stopped["score"])
        self.assertEqual((stopped["rejected"], stopped["literal_quotes"], stopped["unsent"]), ([1, 3], 1, 20))
        self.assertIsNone(stopped["unsettled"]["cost"])
        self.assertEqual((stopped["settled_tokens"], stopped["settled_peak_nano_cny"]), (1827, 3731600))
        for mode, matched, asked, pending in (("existing", 24, 144, 72), ("keyword", 0, 0, 0),
                                               ("terms", 10, 30, 0), ("declared", 36, 108, 0)):
            row = study["totals"][mode]
            self.assertEqual((row["matched"], row["questions"], row["unanswered"]), (matched, asked, pending))
            self.assertEqual((row["reads"], row["withheld"], row["wrong"]), (matched, 144 - matched, 0))
        terms = study["notes"][1]["decisions"]["terms"]
        self.assertEqual((terms["extra"], terms["confirmed"]), (["batch"], []))
        with patch.object(ranges, "DIAGNOSTIC", file):
            large = call(self, 3, "desk-study", file, pin, "--question-range")
        self.assertEqual(large["reason"], "FILE_SIZE")
        damaged = file.with_name("altered capture.json")
        before = ranges.DIAGNOSTIC.read_bytes()
        after = before.replace(b'"unsent":20', b'"unsent":19')
        self.assertNotEqual(before, after)
        self.assertEqual(len(before), len(after))
        damaged.write_bytes(after)
        with patch.object(ranges, "DIAGNOSTIC", damaged):
            bad = call(self, 3, "desk-study", file, pin, "--question-range")
        self.assertEqual(bad["reason"], "QUESTION_RECORD")
        self.assertNotIn("report", bad)

    def test_desk_range_transfer_rejects_resealed_consent_note_and_second_holder_history(self):
        b = self.waiting_desk()
        start(b)
        confirm(b, share=True)
        b.command(response(b, "b"))
        act(b, "reuse")
        file, pin = packet(b, "two holders")
        checked = call(self, 0, "desk-check", file, pin)
        self.assertEqual(checked["clues"][1]["questions"], 0)
        for index, key, value in ((0, "share", False), (1, "allowed", ["station"]), (2, "advice", None)):
            forged = strict(file.read_bytes())
            first, second = forged["record"]["clues"]
            if index == 0:
                first["one"][key] = value
            elif index == 1:
                second["one"][key] = value
            else:
                first["one"]["source"][key] = value
            forged["record_sha256"] = digest(forged["record"])
            fake = b.folder / f"altered {index}.json"
            fake.write_bytes(canonical(forged))
            bad = call(self, 3, "desk-check", fake, digest(forged))
            self.assertFalse(bad.get("result") or bad.get("clues"))
            self.assertEqual(bad["reason"], ("STALE_CLUE", "CLUE_MISMATCH", "QUESTION_CHANGED")[index])

    def test_desk_range_changes_question_with_the_table_without_knowing_the_request(self):
        for size, best in ((3, "channel"), (6, "station")):
            rows, _ = clues.table(size, "initiator")
            with patch.object(clarify, "decide", side_effect=AssertionError("no planner before confirmation")):
                summary = ranges.menu(rows)
            menu = summary["range"]
            for item in menu["choices"]:
                self.assertEqual(item, ranges.preview(rows, item["allowed"]))
            self.assertEqual(len(menu["choices"]), 8)
            self.assertEqual(len(menu["cards"]), 24)
            directions = {tuple(c["allowed"]): c["field"] for c in menu["choices"]}
            self.assertEqual((directions[PAIR], directions[()]), (best, "none"))
        cards = menu["cards"]
        self.assertEqual([c["state"] for c in cards], ["REJECTED", "RECORDED", "REJECTED", "UNSETTLED"] +
                         ["UNSENT"] * 20)
        self.assertEqual((cards[0]["rejection"], cards[2]["rejection"]), ("QUESTION_FIELD", "QUESTION_QUOTE"))
        self.assertEqual(cards[1]["advice"], {"fields": list(PAIR), "quote": cards[1]["note"]})
        self.assertEqual(cards[1]["terms"], ["channel", "station", "batch"])
        self.assertFalse(any(c["reply_sha256"] for c in cards[3:]))
        self.assertEqual(cards[6]["consent"], [])
        self.assertFalse(any(c["advice"] for c in cards if c["number"] != 2))

    def test_desk_range_only_allowed_columns_reach_the_sdk_and_one_hint_reaches_the_person(self):
        b = self.desk_board()
        channel = b.agent = Mock()

        def check():
            message = channel.send.call_args.args[0]
            public = message["catalog"]
            self.assertEqual(set(message), {"op", "catalog"})
            self.assertEqual(message["op"], "clarification_step")
            self.assertEqual(set(public), {"schema", "session", "answers", "fields", "rows", "limit"})
            self.assertEqual(public["fields"], list(PAIR))
            self.assertEqual(public["limit"], 1)
            self.assertFalse(public["answers"])
            rows, _ = clues.table(6, "operator")
            self.assertEqual(public["rows"], [row[:2] for row in rows])
            return clarify_agent.frame(public, clarify.decide(public))

        channel.get.side_effect = check
        with patch.object(clues, "original", side_effect=AssertionError):
            snapshot = confirm(b)
            self.assertEqual(snapshot["applicant"], {"station": "b"})
            self.assertEqual(channel.send.call_count, 1)
            self.assertFalse(b.doc["deliveries"])
            before = b.pin
            channel.get.side_effect = lambda: {"tools": ["rp_evi_ask"]}
            with self.assertRaisesRegex(ValueError, "CLUE_AGENT"):
                b.command(response(b, "b"))
            self.assertEqual(b.pin, before)
        b.agent = None
        b.command(response(b, "b"))
        result = clues.summary(desk.verify(b.case, b.doc))[0]
        self.assertEqual((result["reads"], result["questions"], result["status"]), (1, 1, "MATCH"))
        for en, marker in ((False, "整批无模型评分"), (True, "No model score")):
            notice = host.recovery.clue_text(result, lambda a, z: z if en else a)
            self.assertIn(marker, notice)
            self.assertIn(result["one"]["source"]["note"], notice)

    def test_desk_range_no_permission_no_gain_or_no_answer_cannot_open_anything(self):
        b = self.desk_board()
        with patch.object(clues, "original", side_effect=AssertionError):
            for allowed, number, reason in (([], 7, "LIMIT"), (["channel"], 1, "NO_UNIQUE_BRANCH")):
                start(b)
                held = confirm(b, allowed, field="none", number=number)
                self.assertNotIn("applicant", held)
                clue = clues.pending(desk.verify(b.case, b.doc))
                self.assertEqual(clue["public"]["fields"], allowed or ["withheld"])
                self.assertEqual(clue["steps"][0]["reason"], reason)
                self.assertEqual((clue["public"]["answers"], clue["selection"]["reads"]), ([], 0))
                with self.assertRaises(host.server.Rejected):
                    act(b, "deliver", item=5)
            for value in ("a", "other", "refused", "unavailable"):
                start(b)
                confirm(b, number=0, share=True)
                b.command(response(b, value))
                self.assertFalse(clues.memory(b.doc) or b.doc["deliveries"])
                row = clues.summary(desk.verify(b.case, b.doc))[0]
                self.assertEqual((row["reads"], row["questions"]), (0, 1))
                with self.assertRaises(host.server.Rejected):
                    act(b, "reuse")

    def test_desk_range_requires_explicit_permission_even_after_the_first_original_matches(self):
        b = self.desk_board()
        start(b)
        confirm(b, number=1)
        self.assertNotIn("can_reuse", b.command(response(b, "b")))
        current = b.pin
        for op in ("clues", "reuse", "range", "one"):
            with self.assertRaises(host.server.Rejected):
                act(b, op)
        with self.assertRaisesRegex(ValueError, "ONE_QUESTION_ONLY"):
            desk.clarify(b.case, b.doc, reuse=True)
        self.assertEqual(b.pin, current)
        act(b, "deliver", item=5)
        checked = desk.verify(b.case, b.doc)
        self.assertEqual(len(checked["clues"]), 1)
        self.assertEqual(checked["schema"], ranges.VERSION)
        self.assertTrue(checked["result"])
        start(b)
        confirm(b, share=True)
        self.assertTrue(b.command(response(b, "b"))["can_reuse"])
        act(b, "deliver", item=5)
        self.assertEqual(len(desk.verify(b.case, b.doc)["clues"]), 1)

    def test_desk_range_bound_to_customer_and_one_verified_answer_across_two_holders(self):
        b = self.waiting_desk()
        first, second, *_ = open_for(b)
        respond(b, first["ticket"])
        with self.assertRaises(host.server.Rejected):
            confirm(b)
        respond(b, second["events"])
        self.assertEqual(confirm(b, ("channel", "batch"), number=5, field="batch", share=True)["applicant"],
                         {"batch": "pm"})
        waiting = packet(b, "pending")
        pending = call(self, 2, "desk-check", *waiting, "--for-request", reference(b, 2))
        self.assertEqual(pending["clues"][0]["reads"], 0)
        self.assertTrue(b.command(response(b, "pm"))["can_reuse"])
        act(b, "reuse")
        checked = desk.verify(b.case, b.doc)
        self.assertEqual(checked["schema"], ranges.VERSION)
        first, second = checked["clues"]
        self.assertEqual(first["public"]["fields"], ["channel", "batch"])
        self.assertEqual(second["public"]["fields"], ["batch"])
        self.assertEqual(second["source_sha256"], digest(first))
        self.assertNotEqual(first["selection"]["position"], second["selection"]["position"])
        self.assertEqual([(r["questions"], r["reads"]) for r in clues.summary(checked)], [(1, 1), (0, 1)])
        delivered = packet(b, "complete")
        result = call(self, 2, "desk-check", *delivered, "--for-request", reference(b, 2), "--claim", "rolled_back")
        self.assertTrue(result["claim_supported"])
        self.assertTrue(result["review"])  # A corrected filing still has an earlier dispute.
        self.assertEqual(checked["intake"]["issues"], ["OTHER_REQUEST"])
        mismatch = call(self, 3, "desk-check", *delivered, "--for-request", reference(b, 5))
        self.assertEqual(mismatch["reason"], "CUSTOMER_MISMATCH")
        self.assertFalse(mismatch.get("claim_supported") or mismatch.get("result"))

    def test_desk_range_rejects_extra_fields_wrong_scope_and_resealed_edits(self):
        b = self.desk_board()
        before = b.pin
        with patch.object(clarify, "decide", side_effect=AssertionError("unconfirmed scope")):
            with self.assertRaisesRegex(ValueError, "QUESTION_CONSENT"):
                ranges.plan(clues.table(6, "initiator")[0], 2, ["channel", "batch"], False)
        data = {"number": 2, "allowed": list(PAIR), "share": False, "field": "station",
                "record_sha256": ranges.REFERENCE}
        with patch.object(clues, "original", side_effect=AssertionError):
            for change in ({"share": 1}, {"allowed": "station"}, {"allowed": ["station", "station"]},
                           {"allowed": ["station", "channel"]}, {"allowed": ["channel", "batch"]},
                           {"allowed": ["turn"]}, {"field": "channel"}, {"allowed": [], "share": True},
                           {"number": True}, {"number": 25}, {"number": 7}, {"position": 2},
                           {"record_sha256": "0" * 64}, {"number": 0}, {"use": "recorded"}):
                with self.assertRaises(host.server.Rejected):
                    act(b, "range", **{**data, **change})
                self.assertEqual(b.pin, before)
            confirm(b)
            old = response(b, "b")
            start(b, "ticket")
            confirm(b, ("station",), number=2)
            with self.assertRaisesRegex(host.server.Rejected, "STALE_CLUE"):
                b.command({**old, "expect": b.pin})
            for change in ({"share": True}, {"number": 0}, {"allowed": list(PAIR)}, {"source": None}):
                altered = deepcopy(b.doc)
                altered["clues"][0]["one"].update(change)
                with self.assertRaises(ValueError):
                    desk.verify(b.case, altered)
        b.command(response(b, "c"))
        entry = clues.summary(desk.verify(b.case, b.doc))[0]
        self.assertEqual((entry["reads"], entry["status"]), (1, "WRONG_FILE"))
        self.assertFalse(b.doc["deliveries"])

    def test_desk_range_offline_direct_path_survives_damaged_recordings(self):
        b = self.desk_board()
        with patch.object(ranges, "DIAGNOSTIC", b.path):
            self.assertFalse(b.snapshot()["question_options"]["range"]["cards"])
            with self.assertRaises(host.server.Rejected):
                confirm(b)
            confirm(b, number=0)
            b.command(response(b, "b"))
            self.assertTrue(desk.verify(b.case, b.doc)["result"])
            start(b, "ticket")
            choose(b, 0, "station")
            b.command(response(b, "b"))
            self.assertEqual(desk.verify(b.case, b.doc)["schema"], clues.single.VERSION)
