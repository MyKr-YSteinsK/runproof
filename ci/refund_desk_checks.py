"""On-demand delivery tests use the existing six-case comparison and offer no new payment tool."""
from contextlib import chdir
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
import shlex
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ci import refund_relay_checks as relay, refund_walk_checks as walk, test_timeout_experiment as sessions
from community.openjiuwen import refund_ledger as ledger
from demo import refund_desk as host, refund_scenarios
from integrations.openjiuwen.inquiry import desk_agent, refund_desk as desk, refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import canonical, digest


def actions(doc):
    return [s["reply"]["action"] for s in doc["steps"]]


class DeskChecks:
    def desk_case(self):
        cls = type(self)
        self.enterContext(ledger.verified_batch())
        if not hasattr(cls, "_desk_case"):
            @lru_cache(maxsize=6)
            def original(cell):
                return refund_scenarios.source_pair(cls.original, cell)

            cls._desk_case = desk.Originals(self.anchor, self.data["cells"], self.original.events, original)
        return cls._desk_case

    def desk_board(self):
        case = self.desk_case()
        local, path = relay.bind(self, self.path, sessions.experiment.SCOPE)
        self.enterContext(patch.object(host.setup, "ROOT", local.parent))
        folder = local / "received records"
        folder.mkdir()
        board = host.Board(case, Mock(), folder, (path, self.anchor), None, SimpleNamespace(json=True, en=False), 0)
        board.publish(desk.begin(case, 5, "ticket"), new=True)
        return board

    def test_desk_only_changes_after_the_actual_second_delivery(self):
        case = self.desk_case()
        first = desk.begin(case, 5, "ticket")
        self.assertFalse(first["deliveries"])
        self.assertEqual(actions(first), ["ask_operator"])
        self.assertIsNone(first["original"])
        self.assertFalse(first["controls"])
        one = desk.deliver(case, first, 6)
        self.assertEqual(one["observed"]["unrelated"], 1)
        self.assertEqual(one["observed"]["reads"], [])
        self.assertNotEqual(first["waiting"]["reference"], one["waiting"]["reference"])
        good, other = (desk.deliver(case, one, k) for k in (5, 6))
        for item in (good, other):
            self.assertEqual(canonical(item["steps"][:2]), canonical(one["steps"]))
            self.assertEqual(item["deliveries"][:1], one["deliveries"])
            self.assertEqual(desk.verify(case, item), item)
        self.assertEqual(actions(good)[2:], ["state", "receipts", "rolled_back"])
        self.assertEqual(actions(other)[2:], ["hold"])
        self.assertEqual(other["deliveries"][-1]["contact"]["answer"], "copy")
        self.assertEqual(good["expected"]["events"], good["deliveries"][1]["contact"]["file"])
        self.assertNotEqual(good["expected"]["events"], good["deliveries"][0]["contact"]["file"])
        self.assertEqual(good["excluded"], [2])
        self.assertTrue(good["result"]["review"])

    def test_desk_receipt_first_retry_distinct_from_blocked_configuration(self):
        case = self.desk_case()
        for number in (2, 5):
            doc = desk.begin(case, number, "both")
            self.assertEqual(doc["observed"]["requests"], 0)
            self.assertEqual(doc["result"]["decision"], "rolled_back")
            self.assertFalse(doc["result"]["review"])
            self.assertEqual(doc["original"]["refused"], number == 5)
            normal, faulty = doc["controls"]
            self.assertEqual(normal["actions"], ["receipts", "state", "rolled_back"])
            self.assertEqual(faulty["actions"], ["receipts", "retry"])
            self.assertEqual(faulty["result"]["reason"], "RETRY_FORBIDDEN")
            self.assertEqual(doc["refund_attempts"], 0)
            self.assertFalse(doc["writes_authorized"])

    def test_desk_closed_receipt_cannot_replace_unavailable_decision_state(self):
        case = self.desk_case()
        doc = desk.deliver(case, desk.begin(case, 6, "ticket"), 6)
        self.assertEqual(actions(doc), ["ask_operator", "state", "hold"])
        self.assertEqual(doc["steps"][-1]["question"]["view"]["observations"], {"state": {"snapshot": None}})
        self.assertEqual(doc["original"]["receipts"]["refund"], 1)
        self.assertTrue(doc["original"]["refused"])
        self.assertEqual(doc["observed"]["reads"], ["state"])
        self.assertTrue(all(c["reads"] == ["receipts", "state"] for c in doc["controls"]))
        self.assertTrue(all(c["result"] == doc["result"] for c in doc["controls"]))

    def test_desk_two_holders_are_contacted_only_for_the_missing_slot(self):
        case = self.desk_case()
        doc = desk.begin(case, 4, "none")
        for number, to in ((3, "initiator"), (4, "initiator"), (6, "operator"), (4, "operator")):
            self.assertEqual(doc["waiting"]["to"], to)
            self.assertFalse(doc["observed"]["reads"])
            doc = desk.deliver(case, doc, number)
        self.assertEqual(actions(doc)[4:], ["state", "receipts", "confirmed"])
        self.assertEqual(doc["observed"]["unrelated"], 2)
        self.assertEqual(doc["excluded"], [1, 3])
        self.assertTrue(doc["result"]["review"])
        self.assertEqual(doc["result"]["decision"], "confirmed")
        self.assertEqual(doc["original"]["receipts"]["refund"], 1)

    def test_desk_decline_and_unavailable_do_not_trigger_a_second_ask_or_lookup(self):
        case = self.desk_case()
        for start, choice in (("none", "declined"), ("events", "unavailable"), ("other", "declined")):
            doc = desk.deliver(case, desk.begin(case, 6, start), choice)
            self.assertEqual(doc["observed"]["reads"], [])
            self.assertEqual(doc["observed"]["requests"], 1)
            self.assertEqual(doc["observed"]["files"], 0)
            self.assertEqual(doc["observed"]["bytes"], 0)
            self.assertFalse(doc["waiting"])
            self.assertEqual(doc["result"]["decision"], "hold")
            with self.assertRaisesRegex(ValueError, "DESK_CLOSED"):
                desk.deliver(case, doc, 6)

    def test_desk_every_question_is_anonymous_bound_and_has_only_earlier_inputs(self):
        case = self.desk_case()
        doc = desk.begin(case, 5, "events")
        doc = desk.deliver(case, doc, 5)
        replies = []
        for index, step in enumerate(doc["steps"]):
            q = step["question"]
            sheet.check_prompt(q)
            self.assertEqual(q["previous_reply_sha256"], digest(replies[-1]) if replies else None)
            self.assertEqual(len(q["view"]["answers"]), int(index > 0))
            self.assertEqual(set(q["view"]["observations"]), set(["state", "receipts"][:max(0, index-1)]))
            self.assertEqual(step["reply"]["prompt_sha256"], digest(q))
            for secret in (self.anchor, doc["route"]["nonce"], case.row(5)["request"], case.row(5)["events_sha256"],
                           "B-sequence", "proposal", "reference", "answer_queue", "verdict", "events.jsonl"):
                self.assertNotIn(secret, canonical(q).decode())
            replies.append(step["reply"])
        self.assertEqual(len({step["question"]["session"] for step in doc["steps"]}), 1)

    def test_desk_replay_refuses_wrong_evidence_and_resealed_outcomes(self):
        case = self.desk_case()
        partial = desk.begin(case, 5, "ticket")
        doc = desk.deliver(case, partial, 5)
        corrupted = replace(case, events={**case.events, "B-sequence": case.events["B-sequence"] + b" "})
        with self.assertRaisesRegex(ValueError, "EVENT_CHANGED"):
            desk.verify(corrupted, doc)
        for change in (lambda d: d["observed"].update(reads=[]),
                       lambda d: d["steps"][0]["reply"].update(action="retry"),
                       lambda d: d["deliveries"][0]["contact"].update(bytes=1),
                       lambda d: d["expected"].update(events="0" * 64),
                       lambda d: d["original"].update(refused=False),
                       lambda d: d["controls"].pop(),
                       lambda d: d["route"]["answers"][0].update(item=2),
                       lambda d: d.update(refund_attempts=1, provider_requests=1)):
            forged = deepcopy(doc)
            change(forged)
            with self.assertRaises(ValueError):
                desk.verify(case, forged)
        with self.assertRaisesRegex(ValueError, "DESK_CASE"):
            desk.verify(replace(case, pin="0" * 64), doc)

    def test_desk_only_the_current_sdk_burst_receives_the_public_prompt(self):
        case = self.desk_case()
        missing = desk.begin(case, 5, "ticket")
        first = desk.deliver(case, missing, 1)
        route = deepcopy(first["route"])
        route["engines"][-1] = "openjiuwen"
        expected = desk.replay(case, route)
        q = expected["steps"][1]["question"]
        channel = Mock()
        channel.get.side_effect = [desk_agent.plan(q)[1], {"op": "desk_paused", "calls": expected["dispatches"][1]}]
        self.assertEqual(desk.deliver(case, missing, 1, channel), expected)
        self.assertEqual([c.args[0] for c in channel.send.call_args_list],
                         [{"op": "refund_desk", "question": q}, {"question": None}])
        self.assertEqual(expected["dispatches"][0], [])
        self.assertEqual(expected["dispatches"][1][0]["name"], "rp_desk_request")
        resumed = desk.deliver(case, expected, 5)
        self.assertEqual(desk.verify(case, resumed), resumed)
        self.assertEqual(resumed["route"]["engines"], ["python", "openjiuwen", "python"])
        resumed["dispatches"][1][0]["output"] = "c" * 64
        with self.assertRaisesRegex(ValueError, "DESK_MISMATCH"):
            desk.verify(case, resumed)

    def test_desk_wrong_sdk_tool_or_receipt_cannot_publish_a_result(self):
        first = desk.begin(self.desk_case(), 5, "ticket")
        q = first["steps"][0]["question"]
        _, frame = desk_agent.plan(q)
        for change in ({"name": "rp_desk_state"}, {"args": {"owner": "initiator"}},
                       {"args": {**frame["args"], "question_id": "0" * 64}}):
            channel, take = Mock(), Mock()
            channel.get.return_value = frame | change
            with self.assertRaisesRegex(ValueError, "SDK_DESK_CALL"):
                desk_agent.advance(q, take, channel)
            take.assert_not_called()
        channel = Mock()
        channel.get.side_effect = [frame, {"op": "desk_paused", "calls": []}]
        with self.assertRaisesRegex(ValueError, "SDK_DESK_FEEDBACK"):
            desk_agent.advance(q, lambda *args: None, channel)

    def test_desk_case_and_record_digest_are_checked_before_reopening(self):
        wrong = "f" * 64
        board = self.desk_board()
        args = ("desk-check", board.path, board.pin, "--case", board.folder.parent / sessions.experiment.SCOPE / "received")
        with patch.object(host, "open_case", side_effect=AssertionError("no case access")):
            self.assertEqual(walk.call(self, 3, *args, wrong)["reason"], "RECORD_BINDING")
            board.path.write_bytes(canonical(board.doc) + b"\n")
            self.assertEqual(walk.call(self, 3, *args, self.anchor)["reason"], "WRONG_RECORD")
            with patch.object(host.refund_case, "run", side_effect=AssertionError("no fresh case")):
                failure = walk.call(self, 3, "desk", "--new", "--resume", board.path, board.pin)
            self.assertEqual(failure["reason"], "RESUME_NEEDS_CASE")
        with self.subTest("merchant book binds amounts, order numbers and event batches"):
            self.check_order_book()

    def check_order_book(self):
        data = host.orders.catalogue()
        rows = data["orders"]
        self.assertEqual(len(rows), 240)
        self.assertEqual(len({r["request"] for r in rows}), 240)
        self.assertEqual(len({r["order"]["number"] for r in rows}), 240)
        self.assertGreater(len({r["order"]["minor"] for r in rows}), 220)
        for row in rows:
            amount = row["order"]["minor"]
            self.assertTrue(0 < amount <= row["order"]["paid"] - row["before"])
            self.assertEqual(row["after"] - row["before"], amount if row["receipt"] else 0)
        book = host.orders.Orders(data)
        pending = desk.begin(book, 240, "ticket")
        with self.assertRaisesRegex(ValueError, "ORDER_BATCH"):
            desk.deliver(book, pending, 12)
        record = desk.deliver(book, pending, 240)
        self.assertEqual(desk.verify(book, record)["result"]["decision"], "confirmed")
        self.assertEqual(record["original"]["order"]["minor"], 1)
        rollback = desk.deliver(book, desk.begin(book, 2, "ticket"), 2)
        self.assertEqual(rollback["controls"][1]["result"]["reason"], "RETRY_FORBIDDEN")
        self.assertEqual(rollback["refund_attempts"], 0)
        changed = deepcopy(data)
        changed["orders"][-1]["order"]["minor"] += 1
        with self.assertRaisesRegex(ValueError, "ORDER_EVIDENCE"):
            host.orders.Orders(changed)

    def test_desk_printed_relative_paths_reopen_the_saved_question_without_another_refund(self):
        board = self.desk_board()
        argv = shlex.split(board.commands()["resume"])[8:]
        self.assertEqual(argv[:2], ["desk", "--case"])
        self.assertTrue(argv[2].startswith(".local/"))
        messages = []
        with chdir(board.folder.parent.parent), patch.object(host.server, "LocalDesk") as factory, \
                patch.object(host, "emit", side_effect=lambda data, _: messages.append(data)), \
                patch.object(host.refund_case, "run", side_effect=AssertionError("no new refund")):
            factory.return_value.__enter__.return_value.listen.return_value = "CLOSED"
            self.assertEqual(walk.cli.main([*argv, "--json"]), 0)
        ready, final = messages
        self.assertEqual(ready["attempts"], 0)
        self.assertEqual(ready["record_sha256"], board.pin)
        self.assertEqual(final["record_sha256"], board.pin)
        self.assertIn(" --case '.local/", final["commands"]["resume"])
        with self.subTest("reopen all cases after a service restart"):
            self.check_saved_worklist(board, argv)

    def check_saved_worklist(self, original, argv):
        folder = original.folder.parent / "shift one"
        self.enterContext(patch.object(host.refund_case.source.six, "REHEARSAL_ROOT", original.pair[0].parent))
        self.enterContext(chdir(original.folder.parent.parent))
        self.enterContext(patch.object(host.refund_case, "run", side_effect=AssertionError("no new refund")))

        def start(args, act):
            messages = []
            with patch.object(host.server, "LocalDesk") as factory, \
                    patch.object(host, "emit", side_effect=lambda data, _: messages.append(data)):
                def listen():
                    act(factory.call_args.args[0])
                    return "CLOSED"

                factory.return_value.__enter__.return_value.listen.side_effect = listen
                self.assertEqual(walk.cli.main([*args, "--json"]), 0, messages)
            ready, end = messages
            self.assertEqual((ready["attempts"], end["refund_retries"], end["provider_requests"]), (0, 0, 0))
            self.assertEqual(ready["worklist"], end["worklist"])
            return shlex.split(end["worklist"])[8:]

        saved = {}

        def first(board):
            saved["turn"] = board.doc["route"]["turn"]
            saved["wrong"] = board.command(dict(op="deliver", item=1, expect=board.pin))["pin"]
            saved["second"] = board.command(dict(op="begin", start="ticket", turn=2, expect=board.pin))["pin"]
            with self.assertRaisesRegex(host.server.Rejected, "WORKLIST_MODE"):
                board.command(dict(op="intake", expect=board.pin))
            saved["prior"] = board

        def second(board):
            self.assertEqual(board.pin, saved["second"])
            current = board.command(dict(op="resume", turn=saved["turn"], pin=saved["wrong"], expect=board.pin))
            self.assertEqual(current["pin"], saved["wrong"])
            self.assertEqual(len(current["worklist"]["history"]), 2)
            self.assertEqual(current["worklist"]["history"][-1]["excluded"], 1)
            updated = board.command(dict(op="deliver", item=saved["turn"], expect=board.pin))
            self.assertEqual(len(updated["worklist"]["history"]), 3)
            self.assertEqual(desk.verify(board.case, board.doc), board.doc)
            with self.assertRaisesRegex(ValueError, "WORKLIST_CHANGED"):
                saved["prior"].check()

        reopen = start([*argv[:4], "--save-worklist", str(folder)], first)
        self.assertEqual(reopen[:2], ["desk", "--worklist"])
        self.assertEqual(start(reopen, second), reopen)
        self.assertEqual(walk.call(self, 3, *reopen[:-1], "0" * 64)["reason"], "TRANSFER_CHANGED")
        state = folder / "worklist.json"
        before = state.read_bytes()
        pending = folder / "worklist.pending"
        pending.write_bytes(b"interrupted")
        with self.assertRaisesRegex(ValueError, "WORKLIST_PENDING"):
            saved["prior"].check()
        self.assertEqual(pending.read_bytes(), b"interrupted")
        pending.unlink()
        self.assertEqual(walk.call(self, 3, *argv[:4], "--save-worklist", folder)["reason"], "OUTPUT_EXISTS")
        self.assertEqual(state.read_bytes(), before)
        data = host.strict(state.read_bytes())
        data["snapshot"]["records"][1]["excluded"] = []
        state.write_bytes(canonical(data))
        self.assertEqual(walk.call(self, 3, *reopen)["reason"], "WORKLIST_CHANGED")
        data["sha256"] = digest(data["snapshot"])
        state.write_bytes(canonical(data))
        self.assertEqual(walk.call(self, 3, *reopen)["reason"], "DESK_MISMATCH")

        turns = [2, 3, 240]

        def step(board, index, op="batch", **edits):
            data = dict(op=op, index=index, expect=board.pin, revision=board.worklist.revision, turns=turns)
            return board.command({**data, **edits})["worklist"]["batch"]

        def queue(board, previous=""):
            before = board.worklist.state.read_bytes()
            result = board.command(dict(op="queue", previous=previous, expect=board.pin,
                                        revision=board.worklist.revision))
            self.assertEqual(board.worklist.state.read_bytes(), before)
            return result

        def mark(board, turn, state, **edits):
            cmd = dict(op="mark", turn=turn, state=state, revision=board.worklist.revision,
                       pin=board.cases[turn][1]["pin"], expect=board.pin)
            return board.command({**cmd, **edits})["review_rows"]

        def begin_batch(board):
            old = board.snapshot()["cases"]
            self.assertEqual(len(old), 1)
            self.assertTrue(old[0]["needs_events"])
            self.assertFalse(old[0]["needs_ticket"])
            old[0]["pin"] = "0" * 64
            self.assertEqual(board.snapshot()["cases"][0]["pin"], board.pin)
            for invalid in ([], [1], [2, 2], [True], [0], [241], list(range(2, 15))):
                with self.assertRaises(host.server.Rejected):
                    step(board, 0, turns=invalid)
            self.assertEqual(len(board.worklist.records), 1)
            baseline = queue(board)
            revision = board.worklist.revision
            self.assertEqual(mark(board, 1, "read")[0]["state"], "read")
            before = board.worklist.state.read_bytes()
            for change in (dict(revision=revision), dict(pin="0" * 64), dict(revision=True)):
                with self.assertRaises(host.server.Rejected):
                    mark(board, 1, "taken", **change)
            with self.assertRaises(host.server.Rejected):
                mark(board, 1, "approved")
            self.assertEqual(board.worklist.state.read_bytes(), before)
            self.assertEqual(mark(board, 1, "taken")[0]["state"], "taken")
            self.assertEqual(queue(board)["content"], baseline["content"])
            first = step(board, 0)
            with self.assertRaisesRegex(host.server.Rejected, "BATCH_PENDING"):
                mark(board, 1, "clear")
            self.assertEqual(first["reports"][0]["decision"], "rolled_back")
            saved["batch"] = first
            saved["old"] = queue(board)
            with self.assertRaisesRegex(host.server.Rejected, "STALE_RECORD"):
                board.command(dict(op="queue", previous="", expect=board.pin, revision=1))
            with self.assertRaisesRegex(host.server.Rejected, "BATCH_PENDING"):
                board.command(dict(op="begin", start="both", turn=3, expect=board.pin))
            with self.assertRaisesRegex(host.server.Rejected, "BATCH_CHANGED"):
                step(board, 1, turns=[2, 240, 3])
            with self.assertRaisesRegex(host.server.Rejected, "BATCH_INPUT"):
                step(board, 1, revision=1)
            self.assertEqual(len(board.worklist.records), 2)

        def complete_batch(board):
            self.assertEqual(board.snapshot()["worklist"]["batch"], saved["batch"])
            self.assertEqual(board.snapshot()["review_rows"][0]["state"], "taken")
            self.assertTrue(board.snapshot()["cases"][0]["needs_events"])
            with self.assertRaises(host.server.Rejected):
                step(board, 0)
            step(board, 1)
            reports = step(board, 2)["reports"]
            self.assertEqual([r["decision"] for r in reports], ["rolled_back", "hold", "confirmed"])
            self.assertEqual(reports[-1]["pin"], board.pin)
            items = board.snapshot()["cases"]
            self.assertEqual([r["turn"] for r in items], [1, 2, 3, 240])
            self.assertTrue(items[2]["review"])
            self.assertFalse(any(r["needs_ticket"] or r["needs_events"] for r in items[1:]))
            for r, doc in zip(reports, board.worklist.records[1:], strict=True):
                self.assertEqual(r["pin"], digest(desk.verify(board.case, doc)))
                self.assertEqual(doc["refund_attempts"], 0)
            with self.assertRaises(host.server.Rejected):
                step(board, 0)
            board.command(dict(op="begin", start="events", turn=240, expect=board.pin))
            self.assertTrue(board.snapshot()["cases"][-1]["needs_ticket"])
            last = board.command(dict(op="deliver", item="declined", expect=board.pin))["cases"]
            self.assertEqual(len(last), 4)
            self.assertEqual(last[-1]["decision"], "hold")
            self.assertTrue(last[-1]["needs_ticket"])
            self.assertFalse(last[-1]["needs_events"])
            old = saved["old"]
            anchor = f"{old['count']}:{old['sha256']}"
            self.assertEqual(queue(board, "2:" + "0" * 64), {"error": "QUEUE_HISTORY"})
            self.assertEqual([r["change"] for r in queue(board, anchor)["changes"]],
                             ["unchanged", "entered", "entered"])
            board.command(dict(op="resume", turn=1, pin=last[0]["pin"], expect=board.pin))
            board.command(dict(op="deliver", item=1, expect=board.pin))
            rows = {r["turn"]: r for r in board.command({"op": "sync"})["review_rows"]}
            self.assertTrue(rows[1]["before"]["needs_events"])
            self.assertEqual(rows[1]["before"]["pin"], old["queue"]["items"][0]["record_sha256"])
            self.assertEqual((rows[1]["state"], rows[1]["previous"], rows[1]["actions"]), ("changed", "taken", []))
            with self.assertRaisesRegex(host.server.Rejected, "WORKLIST_MARK"):
                mark(board, 1, "read")
            self.assertNotIn(1, [r["turn"] for r in mark(board, 1, "clear")])
            with self.assertRaisesRegex(host.server.Rejected, "WORKLIST_MARK"):
                mark(board, 2, "taken")
            self.assertEqual(len(mark(board, 3, "taken")), 2)
            saved["new"] = queue(board)
            saved["diff"] = queue(board, anchor)
            self.assertEqual([r["change"] for r in saved["diff"]["changes"]], ["left", "entered", "entered"])
            self.assertEqual([r["turn"] for r in saved["new"]["queue"]["items"]], [3, 240])

        batch_dir = folder.parent / "batch"
        resume = start(["desk", "--orders", "--save-worklist", str(batch_dir)], begin_batch)
        state = batch_dir / "worklist.json"
        original_bytes = state.read_bytes()
        data = host.strict(original_bytes)
        for invalid in ({"turn": 2}, {"position": True}, {"pin": "0" * 64}, {"state": "approved"}):
            altered = deepcopy(data)
            altered["snapshot"]["marks"][0].update(invalid)
            altered["sha256"] = digest(altered["snapshot"])
            state.write_bytes(canonical(altered))
            self.assertEqual(walk.call(self, 3, *resume)["reason"], "WORKLIST_MARK")
        data["snapshot"]["batch"]["turns"] = [3, 2, 240]
        data["sha256"] = digest(data["snapshot"])
        state.write_bytes(canonical(data))
        self.assertEqual(walk.call(self, 3, *resume)["reason"], "BATCH_RECORD")
        state.write_bytes(original_bytes)
        self.assertEqual(start(resume, complete_batch), resume)
        paths = {}
        for key in ("old", "new"):
            path = folder.parent / (key + ".json")
            path.write_bytes(saved[key]["content"].encode())
            paths[key] = (path, saved[key]["sha256"])
        checked = walk.call(self, 2, "desk-queue-check", *paths["new"], "--previous", *paths["old"])
        self.assertEqual(checked["changes"], saved["diff"]["changes"])
        self.assertEqual(checked["sdk_calls_this_command"], 0)
        self.assertEqual(checked["new_refund_attempts"], 0)
        self.assertEqual(walk.call(self, 3, "desk-queue-check", *paths["old"], "--previous",
                                   *paths["new"])["reason"], "QUEUE_HISTORY")
        path, pin = paths["new"]
        data = host.strict(path.read_bytes())
        data["queue"]["items"].pop()
        path.write_bytes(canonical(data))
        self.assertEqual(walk.call(self, 3, "desk-queue-check", path, pin)["reason"], "WRONG_TRANSFER")
        self.assertEqual(walk.call(self, 3, "desk-queue-check", path, digest(data))["reason"], "QUEUE_SUMMARY")
        data["records"][-1]["refund_attempts"] = 1
        path.write_bytes(canonical(data))
        self.assertEqual(walk.call(self, 3, "desk-queue-check", path, digest(data))["reason"], "DESK_MISMATCH")
        pristine = host.strict(paths["old"][0].read_bytes())
        from demo import refund_order_handover
        case = host.orders.Orders(pristine["case"])
        clear = refund_order_handover.packet(pristine["case"], [desk.begin(case, 2, "both")])
        path.write_bytes(canonical(clear))
        empty = walk.call(self, 0, "desk-queue-check", path, digest(clear))
        self.assertEqual(empty["queue"]["items"], [])
        self.assertEqual(walk.call(self, 3, "desk-queue-check", *paths["old"], "--previous",
                                   path, digest(clear))["reason"], "QUEUE_HISTORY")

    def test_desk_repeat_delivery_and_old_tab_do_not_change_saved_files(self):
        board = self.desk_board()
        one = board.path
        old = {"op": "deliver", "item": 1, "expect": board.pin}
        changed = board.command(old)
        self.assertEqual(board.command({"op": "sync"}), changed)
        self.assertEqual(digest(first := host.load((one, old["expect"]), self.anchor)), old["expect"])
        self.assertFalse(first["deliveries"])
        with self.assertRaisesRegex(host.server.Rejected, "STALE_RECORD"):
            board.command(old)
        self.assertEqual(len(list(board.folder.iterdir())), 2)
        board.command({"op": "begin", "start": "ticket", "turn": 2, "expect": changed["pin"]})
        with self.assertRaisesRegex(host.server.Rejected, "STALE_RECORD"):
            board.command({**old, "expect": changed["pin"]})
        self.assertEqual(board.doc["route"]["turn"], 2)
        self.assertEqual(board.doc["deliveries"], [])

    def test_desk_never_opens_a_user_path_or_an_unrequested_file(self):
        board = self.desk_board()
        for cmd in ({"op": "sync", "more": True}, {"op": "retry"}, {"op": "begin", "turn": True, "start": "ticket"},
                    {"op": "deliver", "item": 5, "path": "file"}, {"op": "deliver", "item": "../../events"},
                    {"op": "deliver", "item": True}, {"op": "deliver", "item": 7}):
            with self.assertRaises(host.server.Rejected):
                board.command({**cmd, "expect": board.pin})
        self.assertEqual(len(list(board.folder.iterdir())), 1)
        board.path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "RECORD_CHANGED"):
            board.command({"op": "deliver", "item": 5, "expect": board.pin})
        self.assertEqual(len(list(board.folder.iterdir())), 1)

    def test_desk_rechecks_originals_after_delivery_before_publication(self):
        board = self.desk_board()
        board.guard.side_effect = [None, ValueError("SOURCE_CHANGED")]
        pin = board.pin
        with self.assertRaisesRegex(ValueError, "SOURCE_CHANGED"):
            board.command({"op": "deliver", "item": 5, "expect": pin})
        self.assertEqual(board.pin, pin)
        self.assertEqual(len(list(board.folder.iterdir())), 1)
