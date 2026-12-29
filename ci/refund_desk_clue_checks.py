"""The applicant can narrow a shelf, but only the holder can supply the requested file."""
from copy import deepcopy
from unittest.mock import Mock, patch

from ci.refund_desk_archive_checks import collect, start
from ci.refund_walk_checks import call
from community.openjiuwen import clarify
from demo import refund_desk as host
from integrations.openjiuwen.inquiry import clarify_agent, desk_clues as clues, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def act(board, op, **params):
    return board.command({"op": op, "expect": board.action_pin(), **params})


def response(board, value):
    step = clues.pending(board.doc)["steps"][-1]
    kind = value if value in ("unavailable", "refused") else "value"
    return {"op": "answer", "expect": board.pin, "question_sha256": step["question_sha256"],
            "kind": kind, "value": value if kind == "value" else None}


def supply(board, *values):
    view = act(board, "clues")
    for value in values:
        view = board.command(response(board, value))
    return view


class DeskClueChecks:
    def test_desk_clue_position_two_supplies_only_request_five(self):
        b = self.desk_board()
        opening = b.doc
        with patch.object(clues, "original", wraps=clues.original) as pick, \
                patch.object(desk, "deliver", wraps=desk.deliver) as deliver:
            first = act(b, "clues")
            self.assertEqual(first["applicant"], {"channel": "shop", "station": "b", "batch": "am"})
            self.assertEqual(b.doc["steps"], opening["steps"])
            self.assertEqual(clues.pending(b.doc)["steps"][-1]["field"], "channel")
            asked = b.path, b.path.read_bytes()
            second = b.command(response(b, "shop"))
            step = clues.pending(b.doc)["steps"][-1]
            self.assertEqual((step["field"], step["remaining"]), ("station", [1, 2, 3]))
            self.assertNotEqual(second["pin"], first["pin"])
            self.assertNotEqual(asked[0], b.path)
            self.assertEqual(asked[0].read_bytes(), asked[1])
            pick.assert_not_called()
            deliver.assert_not_called()
            selected = b.command(response(b, "b"))
            self.assertNotIn("applicant", selected)
            self.assertNotIn("can_reuse", selected)
            self.assertEqual(pick.call_count, 1)
            self.assertEqual(pick.call_args.args[-1], 5)
            raw = b.case.events[b.case.row(5)["cell"]]
            self.assertEqual(deliver.call_args.kwargs["supplied"], raw)
            self.assertEqual(b.command({"op": "sync"}), selected)
            self.assertEqual(deliver.call_count, 1)
        self.assertEqual(b.doc["clues"][0]["selection"]["position"], 2)
        self.assertEqual(b.doc["clues"][0]["selection"]["matched_sha256"], opening["waiting"]["expected"])
        self.assertEqual(b.doc["route"]["answers"], [{"to": "operator", "item": 5}])
        self.assertEqual(b.doc["result"]["decision"], "rolled_back")
        self.assertEqual(b.doc["controls"][1]["result"]["reason"], "RETRY_FORBIDDEN")
        self.assertEqual(desk.verify(b.case, b.doc), b.doc)
        self.assertEqual(desk.with_clues(b.doc, []), desk.deliver(b.case, opening, 5))

    def test_desk_clue_one_answer_can_change_the_next_question_without_opening_anything(self):
        b = self.desk_board()
        with patch.object(clues, "original", side_effect=AssertionError("premature read")):
            for value, field, count in (("web", "batch", 3), ("shop", "station", 3),
                                        ("unavailable", "station", 6)):
                start(b, "ticket")
                supply(b, value)
                step = b.doc["clues"][0]["steps"][-1]
                self.assertEqual((step["field"], len(step["remaining"])), (field, count))
                self.assertFalse(b.doc["observed"]["reads"])
                self.assertEqual(desk.verify(b.case, b.doc), b.doc)
                self.assertEqual(host.notes.claims.evidence(b.doc)["reason"], "applicant")

    def test_desk_clue_two_holders_rebind_verified_values_never_positions(self):
        b = self.desk_board()
        for turn in range(1, 7):
            start(b, "none", turn)
            with self.assertRaises(host.server.Rejected):
                act(b, "reuse")
            card = clues.applicant(b.case, b.doc)
            value = card["batch" if card["channel"] == "web" else "station"]
            view = supply(b, card["channel"], value)
            self.assertTrue(view["can_reuse"])
            first = b.doc
            self.assertEqual(first["waiting"]["to"], "operator")
            self.assertFalse(first["observed"]["reads"])
            act(b, "reuse")
            one, two = b.doc["clues"]
            self.assertNotEqual(one["public"]["rows"], two["public"]["rows"])
            self.assertNotEqual(one["reference"], two["reference"])
            self.assertNotEqual(one["selection"]["position"], two["selection"]["position"])
            self.assertEqual(two["source_sha256"], digest(one))
            self.assertEqual(two["before_sha256"], digest(first))
            for old, new in zip(one["public"]["answers"], two["public"]["answers"], strict=True):
                self.assertNotEqual(old["question_sha256"], new["question_sha256"])
                self.assertEqual((old["field"], old["value"]), (new["field"], new["value"]))
            self.assertEqual([e["questions"] for e in clues.summary(b.doc)], [2, 0])
            self.assertEqual(b.doc["result"], desk.deliver(b.case, first, turn)["result"])
            self.assertEqual(desk.verify(b.case, b.doc), b.doc)
            self.assertIsNone(clues.memory(b.doc))
            start(b, "ticket", turn)
            self.assertNotIn("can_reuse", b.snapshot())
            with self.assertRaises(host.server.Rejected):
                act(b, "reuse")

    def test_desk_clue_no_clarity_opens_nothing_and_keeps_the_actual_request_pending(self):
        b = self.desk_board()
        with patch.object(clues, "original", side_effect=AssertionError("no file requested")):
            for replies, reason in ((["refused"], "REFUSED"), (["other"], "CONFLICT"),
                                    (["unavailable", "unavailable"], "LIMIT"), (["shop", "refused"], "REFUSED")):
                start(b, "ticket")
                opening = b.doc
                view = supply(b, *replies)
                trace = clues.pending(b.doc)
                self.assertEqual(trace["steps"][-1]["reason"], reason)
                self.assertEqual(trace["selection"]["reads"], 0)
                self.assertEqual(trace["selection"]["status"], "SKIPPED")
                self.assertNotIn("applicant", view)
                self.assertFalse(b.doc["result"])
                self.assertEqual(opening["waiting"], b.doc["waiting"])
                self.assertFalse(b.doc["observed"]["reads"] or b.doc["deliveries"])
                self.assertEqual(desk.verify(b.case, b.doc), b.doc)
                self.assertEqual(host.notes.claims.evidence(b.doc)["reason"], "pickup_stopped")
                for op, fields in (("clues", {}), ("deliver", {"item": 5}), ("deliver", {"item": "declined"}),
                                   ("answer", {"kind": "value", "value": "shop", "question_sha256": "a"*64})):
                    with self.assertRaises(host.server.Rejected):
                        act(b, op, **fields)
                with self.assertRaises(ValueError):
                    desk.deliver(b.case, b.doc, 5)
                self.assertEqual(view, b.command({"op": "sync"}))

    def test_desk_clue_wrong_time_opens_one_and_withholds_contents_and_digest(self):
        b = self.desk_board()
        with patch.object(clues, "original", wraps=clues.original) as pick, \
                patch.object(desk, "deliver", side_effect=AssertionError("wrong file sent")):
            hold = supply(b, "web", "am")
            item = b.doc["clues"][0]
            self.assertEqual(item["steps"][1]["field"], "batch")
            self.assertEqual(item["selection"]["status"], "WRONG_FILE")
            self.assertEqual(item["selection"]["position"], 4)
            self.assertEqual(pick.call_args.args[-1], 1)
            self.assertNotIn(b.case.row(1)["events_sha256"], canonical(hold).decode())
            self.assertFalse(b.doc["deliveries"] or b.doc["observed"]["reads"])
            self.assertFalse(b.doc["result"] or item["selection"]["matched_sha256"])
            for op in ("clues", "reuse", "collect"):
                with self.assertRaises(host.server.Rejected):
                    act(b, op)
            self.assertEqual(hold, b.command({"op": "sync"}))
            self.assertEqual(pick.call_count, 1)
        doc = desk.verify(b.case, b.doc)
        for note, _, _ in host.notes.options(doc):
            self.assertEqual(note["reason"], "pickup_stopped")
            self.assertIn(note["verdict"], ("UNKNOWN", "NO_AUTHORITY"))

    def test_desk_clue_an_old_answer_cannot_replace_the_next_one_or_bypass_the_holder(self):
        b = self.desk_board()
        older = act(b, "clues")
        reply = response(b, "shop")
        middle = b.command(reply)
        other = response(b, "a")
        with patch.object(clues, "original", side_effect=AssertionError("stale reply read")):
            for data in (reply, {**reply, "expect": b.pin}, {**other, "question_sha256": "1"*64},
                         {**other, "value": "web"}, {**other, "kind": "declined"}, {**other, "value": True},
                         {**other, "kind": "refused"}, {**other, "position": 2}, {**other, "field": "station"},
                         {**other, "value": "some_private_text"}, {**other, "expect": older["pin"]}):
                with self.assertRaises(host.server.Rejected):
                    b.command(data)
                self.assertEqual(b.command({"op": "sync"}), middle)
            for op, fields in (("collect", {}), ("deliver", {"item": 5}), ("clues", {}), ("reuse", {})):
                with self.assertRaises(host.server.Rejected):
                    act(b, op, **fields)
        fresh = response(b, "b")
        with patch.object(clues, "original", wraps=clues.original) as pick:
            sent = b.command(fresh)
            with self.assertRaises(host.server.Rejected):
                b.command(fresh)
            self.assertEqual(sent, b.command({"op": "sync"}))
            self.assertEqual(pick.call_count, 1)
        start(b, "ticket")
        act(b, "clues")
        b.command(response(b, "shop"))
        with self.assertRaises(host.server.Rejected):
            b.command({**fresh, "expect": b.pin})

    def test_desk_clue_cannot_replace_a_failed_archive_lookup(self):
        b = self.filed_board()
        with self.assertRaises(host.server.Rejected):
            act(b, "clues")
        (b.archive.root / "private.json").write_bytes(b"{}")
        closed = collect(b)
        self.assertEqual(closed["archive"]["receipts"][0]["reads"], 0)
        with self.assertRaises(host.server.Rejected):
            act(b, "clues")
        self.assertEqual(b.command({"op": "sync"}), closed)

    def test_desk_clue_an_incomplete_match_is_not_reusable(self):
        b = self.desk_board()
        start(b, "none")
        second = supply(b, "unavailable", "b")
        self.assertEqual(b.doc["clues"][0]["selection"]["status"], "MATCH")
        self.assertNotIn("can_reuse", second)
        self.assertIsNone(clues.memory(b.doc))
        with self.assertRaises(host.server.Rejected):
            act(b, "reuse")
        supply(b, "shop", "b")
        self.assertEqual([e["questions"] for e in clues.summary(b.doc)], [2, 2])
        self.assertEqual(desk.verify(b.case, b.doc), b.doc)

    def test_desk_clue_rejects_resealed_histories_and_the_wrong_register(self):
        b = self.desk_board()
        start(b, "none")
        supply(b, "shop", "b")
        act(b, "reuse")
        valid = b.doc
        self.assertEqual(desk.verify(b.case, valid), valid)
        edits = [
            (("schema",), desk.VERSION),
            (("clues",), []),
            (("clues",), list(reversed(valid["clues"]))),
            (("clues", 0, "reference"), valid["clues"][1]["reference"]),
            (("clues", 0, "after"), False),
            (("clues", 1, "before_sha256"), b.pin),
            (("clues", 1, "source_sha256"), "f"*64),
            (("clues", 1, "reuse"), False),
            (("clues", 1, "public", "answers"), valid["clues"][0]["public"]["answers"]),
            (("clues", 0, "public", "answers", 0, "value"), "web"),
            (("clues", 0, "public", "rows"), valid["clues"][1]["public"]["rows"]),
            (("clues", 0, "public", "session"), "f"*32),
            (("clues", 0, "steps", 0, "field"), "batch"),
            (("clues", 0, "steps", 1, "remaining"), [1]),
            (("clues", 0, "selection", "reads"), 2),
            (("clues", 0, "selection", "position"), 2),
            (("clues", 0, "selection", "matched_sha256"), "1"*64),
            (("clues", 0, "dispatches", 1), ["rp_evi_compare"]),
            (("route", "nonce"), "d"*32),
        ]
        for path, value in edits:
            forged = deepcopy(valid)
            part = forged
            for k in path[:-1]:
                part = part[k]
            part[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                desk.verify(b.case, forged)
        prior = desk.begin(b.case, 5, "ticket")
        first = desk.clarify(b.case, prior)
        reply = clarify.reply(clues.pending(first)["steps"][0], "refused")
        stopped = desk.clarify(b.case, first, answer=reply)
        bypass = desk.with_clues(desk.deliver(b.case, prior, 5), stopped["clues"])
        with self.assertRaisesRegex(ValueError, "UNMATCHED_CLUE"):
            desk.verify(b.case, bypass)
        good = desk.clarify(b.case, first, answer=clarify.reply(clues.pending(first)["steps"][0], "value", "shop"))
        final = desk.clarify(b.case, good, answer=clarify.reply(clues.pending(good)["steps"][-1], "value", "b"))
        for other in (prior, desk.deliver(b.case, prior, 2), desk.begin(b.case, 5, "ticket")):
            with self.assertRaises(ValueError):
                desk.verify(b.case, desk.with_clues(other, final["clues"]))

    def test_desk_clue_only_public_table_and_past_answers_go_to_the_sdk(self):
        b = self.desk_board()
        original = b.doc
        channel = Mock()

        def checked():
            message = channel.send.call_args.args[0]
            self.assertEqual(set(message), {"op", "catalog"})
            self.assertEqual(message["op"], "clarification_step")
            public = message["catalog"]
            self.assertEqual(set(public), {"schema", "fields", "rows", "limit", "session", "answers"})
            self.assertEqual(len(public["answers"]), channel.send.call_count - 1)
            hidden = (b.case.pin, b.case.row(5)["request"], original["route"]["nonce"], "expected", "applicant",
                      original["waiting"]["reference"], original["waiting"]["expected"], "B-sequence", "turn")
            for secret in hidden:
                self.assertNotIn(secret, canonical(message).decode())
            return clarify_agent.frame(public, clarify.decide(public))

        channel.get.side_effect = checked
        b.agent = channel
        act(b, "clues")
        middle = b.command(response(b, "shop"))
        self.assertEqual(host.describe(b.doc)["recorded_sdk_calls"], 4)
        with patch.object(clues, "original", side_effect=AssertionError("unconfirmed pick")):
            channel.get.side_effect = lambda: {**checked(), "tools": ["rp_evi_ask"]}
            with self.assertRaisesRegex(ValueError, "CLUE_AGENT"):
                b.command(response(b, "b"))
        self.assertEqual(middle, b.command({"op": "sync"}))
        b.agent = None
        b.command(response(b, "b"))
        self.assertEqual(b.doc["clues"][0]["engines"], ["openjiuwen", "openjiuwen", "python"])
        self.assertEqual(host.describe(b.doc)["recorded_sdk_calls"], 4)
        with patch.object(clarify_agent, "investigate", side_effect=AssertionError("new SDK call")):
            self.assertEqual(desk.verify(b.case, b.doc), b.doc)
        self.assertEqual(channel.send.call_count, 3)

    def test_desk_clue_review_links_only_matching_answers_and_leaves_failed_paths_visible(self):
        from ci.refund_desk_review_checks import compare
        from demo import refund_desk_review as batch
        b = self.desk_board()
        original = b.doc
        act(b, "clues")
        ask = b.doc
        b.command(response(b, "shop"))
        shop = b.doc
        b.command(response(b, "b"))
        matched = b.doc
        web = desk.clarify(b.case, ask, answer=clarify.reply(clues.pending(ask)["steps"][-1], "value", "web"))
        wrong = desk.clarify(b.case, web, answer=clarify.reply(clues.pending(web)["steps"][-1], "value", "am"))
        direct = desk.deliver(b.case, original, 5)
        report = compare(b.case, original, ask, shop, matched, web, wrong, direct, matched)
        counts = report["counts"]
        self.assertEqual((counts["copies"], counts["histories"], counts["ends"], counts["needs_review"]), (1, 7, 3, 1))
        self.assertEqual(counts["differences"], 1)
        diff, = report["differences"]
        self.assertEqual(diff["field"], "channel")
        zh = list(batch.view.choices(report, diff, lambda x, y: x))
        self.assertEqual(zh, [([3, 4, 8], "办理渠道 · 门店"), ([5, 6], "办理渠道 · 线上")])
        paths = [report["paths"][e["path"]] for e in report["entries"]]
        self.assertEqual(batch.view.slots(report, paths[2]["continued_in"]), [4, 8])
        self.assertEqual(batch.view.slots(report, paths[4]["continued_in"]), [6])
        self.assertFalse(paths[5]["continued_in"])
        self.assertNotEqual(report["entries"][3]["path"], report["entries"][6]["path"])
        pair = b.folder / "held.json", "e"*64
        self.assertNotIn("resume", batch.view.selected(report, 6, pair))
        single = compare(b.case, wrong, direct)
        self.assertEqual(single["counts"]["ends"], 2)
        self.assertTrue(single["review"])

    def test_desk_clue_single_file_resumes_the_unanswered_question_and_retains_claims(self):
        from ci.refund_desk_recovery_checks import terminal
        b = self.waiting_desk()
        # An earlier wrong manual delivery is still part of the investigation.
        supply(b, "shop")
        original = b.doc
        last = clues.pending(original)["steps"][-1]
        self.assertEqual(last["field"], "station")
        saved = act(b, "handoff")
        file = b.folder.parent / "half answered.json"
        file.write_bytes(saved["handoff"].encode())
        entry = file, saved["sha256"]
        with patch.object(clues, "original", side_effect=AssertionError("not selected yet")):
            check = call(self, 2, "desk-check", *entry)
            self.assertEqual(check["record_sha256"], b.pin)
            self.assertEqual(check["clues"][0]["waiting_sha256"], last["question_sha256"])
            self.assertEqual(check["clues"][0]["reads"], 0)
            self.assertEqual(call(self, 3, "desk", "--handoff", *entry, "--sample-archive")["reason"], "CLUE_ARCHIVE")
            restored, _ = host.handoff.receive(entry, {}, publish=False)
        b.publish(restored, new=True, resumed=True)
        self.assertEqual(original, b.doc)
        self.assertEqual(act(b, "handoff")["handoff"], saved["handoff"])
        self.assertTrue(b.snapshot()["resumed_unchanged"])
        b.command(response(b, "b"))
        self.assertFalse(b.snapshot()["resumed_unchanged"])
        self.assertEqual(b.doc["result"]["decision"], "rolled_back")
        self.assertTrue(b.doc["excluded"] and b.doc["result"]["review"])
        self.assertEqual(b.doc["observed"]["files"], 2)
        sent = call(self, 0, "desk-send", b.path, b.pin, "--case", *b.pair)
        entry = sent["file"], sent["sha256"]
        note, raw, pin = next(n for n in host.notes.options(b.doc) if n[0]["claim"] == "rolled_back")
        f = b.folder.parent / "checked claim.json"
        f.write_bytes(raw)
        review = call(self, 2, "desk-check", *entry, "--claim", "rolled_back", "--note", f, pin)
        self.assertEqual(review["note"], note)
        self.assertEqual((note["verdict"], review["review"]), ("SUPPORTED", True))
        self.assertIn("Position 2 matched", terminal(self, "desk-check", *entry, "--en", expected=2))
        self.assertEqual(call(self, 3, "desk-check", *entry, "--claim", "settled", "--note", f, pin)["status"],
                         "DESK_STOPPED")
        packet = strict(file.read_bytes())
        packet["record"]["clues"][0]["public"]["answers"][0]["value"] = "web"
        packet["record_sha256"] = digest(packet["record"])
        tampered = b.folder.parent / "copied and changed.json"
        tampered.write_bytes(canonical(packet))
        self.assertEqual(call(self, 3, "desk-check", tampered, digest(packet))["status"], "DESK_STOPPED")

    def test_desk_clue_review_recomputes_saved_pages_and_has_no_reopen_for_a_closed_pickup(self):
        from ci.refund_desk_recovery_checks import terminal
        b = self.waiting_desk()
        entries = []

        def export(slot):
            handoff = act(b, "handoff")
            file = b.folder.parent / f"entry{slot}.json"
            file.write_bytes(handoff["handoff"].encode())
            entries.extend(["--entry", file, handoff["sha256"]])
            return file, handoff["sha256"]

        act(b, "clues")
        export(1)
        original = b.doc
        b.command(response(b, "refused"))
        stop = export(2)
        self.assertIn("申请人拒答", terminal(self, "desk-check", *stop, expected=2))
        b.publish(original, new=True, resumed=True)
        b.command(response(b, "shop"))
        export(3)
        b.command(response(b, "b"))
        export(4)
        folder = b.folder.parent / "check four"
        saved = call(self, 2, "desk-review", *entries, "--out", folder)
        self.assertEqual(saved["report"]["counts"]["differences"], 1)
        self.assertEqual(saved["report"]["counts"]["needs_review"], 2)
        checked = call(self, 2, "desk-review", "--check", folder, saved["review_sha256"], "--select", 2)
        self.assertEqual(checked["report"], saved["report"])
        self.assertNotIn("resume", checked["selected"])
        self.assertFalse(checked["selected"]["answered_in"])
        for name, words in (("index.html", ("取件已停", "办理渠道 · 门店", "位置 2 已核验交件")),
                            ("english.html", ("Pickup stopped", "Channel · In store", "Position 2 matched"))):
            html = (folder / name).read_text("utf-8")
            for word in words:
                self.assertIn(word, html)
            self.assertNotIn("<script", html)
