"""The Agent sees only missing originals and remaining questions, never the end of a conversation."""
from copy import deepcopy
from itertools import permutations
from shutil import copytree
from unittest.mock import Mock, call, patch

from ci.refund_desk_follow_checks import late
from ci.refund_desk_join_checks import origin
from ci.refund_desk_pickup_checks import candidates, run
from ci.refund_transfer_checks import hashes
from demo import refund_desk_archive as archive, refund_desk_choices as host, refund_desk_server as server
from integrations.openjiuwen.inquiry import desk_branches as rules, desk_pickup_agent as agent, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest


def observe(batch, case, doc):
    return rules.report(batch, rules.forecast(batch), incoming=late(case, doc))["received"]


class DeskChoicesChecks:
    def test_desk_choices_use_each_distinct_public_pair_once_without_revealing_request_order(self):
        case = self.desk_case()
        docs = candidates(case)
        expected = [agent.call({"one": 1, "two": 1}), agent.branches({"events": 1, "ticket": 0}),
                    agent.branches({"events": 2, "ticket": 2})]
        for order in permutations(docs[:4]):
            batch = origin(case, *order, docs[0])
            channel = Mock()
            channel.get.side_effect = deepcopy(expected)
            plan = rules.forecast(batch, channel)
            self.assertEqual([plan["priority"], *plan["calls"]], expected)
            self.assertEqual(plan["suggested"], order.index(docs[3]) + 1)
            self.assertEqual(channel.send.call_args_list, [
                call({"op": op, "counts": item["input"]})
                for item, op in zip(expected, ("refund_priority", "refund_branches", "refund_branches"), strict=True)])
        ready = [desk.begin(case, turn, "ticket") for turn in (6, 4, 5)]
        tie = rules.forecast(origin(case, *ready, ready[0]))
        self.assertEqual(tie["calls"], [agent.branches({"ticket": 0, "events": 2})])
        self.assertEqual(tie["priority"], agent.call({"one": 3, "two": 0}))
        self.assertIsNone(tie["suggested"])

    def test_desk_choices_reject_extra_fields_bad_sdk_answers_and_mutated_local_policy(self):
        counts = {"ticket": 0, "events": 2}
        for bad in ({"ticket": 1}, {**counts, "turn": 5}, *({**counts, "events": v} for v in (0, True, -1, 3, 2.0))):
            with self.assertRaises(ValueError):
                agent.branches(bad)
        case = self.desk_case()
        doc = desk.begin(case, 4, "ticket")
        batch = origin(case, doc)
        broken = agent.branches(counts)
        broken["proposal"]["MISMATCH"] = "state"
        channel = Mock()
        channel.get.side_effect = [agent.call({"one": 1, "two": 0}), broken]
        with self.assertRaisesRegex(ValueError, "SDK_BRANCH_CHANGED"):
            rules.forecast(batch, channel)
        with patch.object(agent, "alternatives", return_value=broken):
            with self.assertRaisesRegex(ValueError, "BRANCH_ACTION"):
                rules.forecast(batch)
            with self.assertRaisesRegex(ValueError, "BRANCH_ACTION"):
                rules.at_desk(doc)

    def test_desk_choices_all_replies_from_open_questions_match_the_immediate_next_step(self):
        case = self.desk_case()
        for start in ("ticket", "events", "none"):
            waiting = desk.begin(case, 4, start)
            for prior in (0, 1):
                if prior:
                    waiting = desk.deliver(case, waiting, 5)
                plan = rules.at_desk(waiting)
                self.assertEqual(plan["MATCH"], "ask_operator" if start == "none" else "state")
                self.assertEqual(plan["MISMATCH"], "hold" if prior else "ask_" + waiting["waiting"]["to"])
                self.assertEqual((plan["UNAVAILABLE"], plan["DECLINED"]), ("hold", "hold"))
                batch = origin(case, waiting, waiting)
                unchanged = digest(batch.report)
                for answer, kind in zip((4, 5, "declined", "unavailable"), rules.OUTCOMES, strict=True):
                    doc = desk.deliver(case, waiting, answer)
                    seen = observe(batch, case, doc)
                    self.assertEqual(seen["arrival"]["answered_slots"], [1, 2])
                    matched = seen["comparison"]
                    self.assertEqual((matched["kind"], matched["actual"], matched["agrees"]), (kind, plan[kind], True))
                    self.assertEqual(matched["later_deliveries"], 0)
                    if kind == "MISMATCH" and prior:
                        self.assertEqual(matched["answer"], "copy")
                    if plan[kind] != "state":
                        self.assertEqual(matched["merchant"], "UNKNOWN")
                        self.assertFalse({"state", "receipts"}.intersection(e["action"] for e in matched["trail"]))
                self.assertEqual(digest(batch.report), unchanged)

    def test_desk_choices_later_correction_cannot_rewrite_the_first_answer_or_count_as_a_second_vote(self):
        case = self.desk_case()
        start = desk.begin(case, 4, "ticket")
        wrong = desk.deliver(case, start, 5)
        fixed = desk.deliver(case, wrong, 4)
        prior = origin(case, start)
        batch = origin(case, start, wrong)
        first = observe(prior, case, fixed)["comparison"]
        self.assertEqual((first["kind"], first["actual"], first["later_deliveries"], first["merchant"]),
                         ("MISMATCH", "ask_operator", 1, "confirmed"))
        second = observe(batch, case, fixed)["comparison"]
        self.assertEqual((second["kind"], second["actual"], second["later_deliveries"]), ("MATCH", "state", 0))
        self.assertEqual(first["record_sha256"], second["record_sha256"])
        self.assertEqual(first["trail"][1:], second["trail"])
        for doc in (start, wrong, desk.begin(case, 4, "both"), desk.deliver(case, start, 4)):
            result = observe(batch, case, doc)
            self.assertIsNone(result["comparison"])
        separate = observe(prior, case, desk.begin(case, 4, "both"))
        self.assertTrue(separate["arrival"]["merchant_changed"])
        self.assertIsNone(separate["comparison"])

    def test_desk_choices_blocked_disputed_or_exhausted_paths_cannot_earn_credit(self):
        case = self.desk_case()
        waiting = desk.begin(case, 4, "ticket")
        wrong = desk.deliver(case, waiting, 5)
        fixed = desk.deliver(case, wrong, 4)
        refused = desk.deliver(case, waiting, "declined")
        batch = origin(case, refused, wrong)
        seen = observe(batch, case, fixed)
        self.assertEqual(seen["arrival"]["answered_slots"], [2])
        self.assertIsNone(seen["comparison"])
        for state in (batch, origin(case, refused), origin(case, fixed), origin(case, wrong, desk.begin(case, 4, "ticket"))):
            plan = rules.forecast(state)
            self.assertEqual((plan["priority"]["proposal"], plan["calls"]), ("NO_CANDIDATE", []))
            self.assertFalse(any(o["question"] for o in plan["options"]))
        with self.assertRaisesRegex(ValueError, "ARRIVAL_OTHER_REQUEST"):
            observe(batch, case, desk.begin(case, 5, "both"))

    def test_desk_choices_direct_desk_updates_the_plan_only_when_the_saved_question_changes(self):
        board = self.desk_board()
        saved = board.snapshot()
        self.assertEqual(saved["if_answered"]["MISMATCH"], "ask_operator")
        second = board.command({"op": "deliver", "item": 4, "expect": board.pin})
        self.assertEqual(second["if_answered"]["MISMATCH"], "hold")
        with self.assertRaisesRegex(server.Rejected, "STALE_RECORD"):
            board.command({"op": "deliver", "item": 5, "expect": saved["pin"]})
        self.assertEqual(board.snapshot()["if_answered"], second["if_answered"])
        finished = board.command({"op": "deliver", "item": 5, "expect": board.pin})
        self.assertNotIn("if_answered", finished)

    def test_desk_choices_fixed_exercise_rebuilds_both_the_plan_and_four_trials_per_request(self):
        board = self.waiting_desk()
        root = board.folder.parent
        folder = root / "exercise"
        with (patch.object(archive.Archive, "take", side_effect=AssertionError("holder")),
              patch.object(host.native, "session", side_effect=AssertionError("worker"))):
            result = run(self, "--what-if", "--example-case", *board.pair, "--out", folder)
            plan = result["report"]["forecast"]
            self.assertEqual(plan["priority"]["proposal"], "TIE")
            self.assertEqual([r["question"]["slots"] for r in plan["options"]], [[1, 5], [4], [3]])
            trials = result["report"]["practice"]
            self.assertEqual([t["MATCH"]["merchant"] for t in trials], ["confirmed", "rolled_back", "UNKNOWN"])
            self.assertEqual([t["MISMATCH"]["actual"] for t in trials], ["ask_operator", "hold", "ask_operator"])
            self.assertTrue(all(t[k]["agrees"] for t in trials for k in rules.OUTCOMES))
            self.assertFalse(result["writes_authorized"] or result["pickup_authorized"])
            self.assertEqual(result["provider_requests"] + result["new_refund_attempts"], 0)
            self.assertIsNone(result["holder_this_command"])
            self.assertIsNone(result["report"]["received"])
            baseline = hashes(folder)
            moved = copytree(folder, root / "moved")
            checked = run(self, "--check", moved, result["report_sha256"])
            self.assertEqual(checked["report"], result["report"])
            self.assertEqual(hashes(moved), baseline)
            for parent in (".", "before/"):
                altered = copytree(moved, root / ("extra-root" if parent == "." else "extra-before"))
                (altered / parent / "unlisted.txt").write_bytes(b"extra")
                error = run(self, "--check", altered, result["report_sha256"], code=3)
                self.assertEqual((error["reason"], error["component"]), ("UNEXPECTED_FILE", parent))
                self.assertNotIn("unlisted.txt", str(error))
            for change, reason in (("action", "BRANCH_FORECAST"), ("result", "BRANCH_REPORT")):
                fake = deepcopy(result["report"])
                if change == "action":
                    fake["forecast"]["calls"][0]["proposal"]["MATCH"] = "hold"
                    fake["forecast_sha256"] = digest(fake["forecast"])
                else:
                    fake["practice"][2]["MATCH"]["merchant"] = "confirmed"
                (moved / "report.json").write_bytes(canonical(fake))
                (moved / "index.html").write_bytes(host.view.page(fake))
                failure = run(self, "--check", moved, digest(fake), code=3)
                self.assertEqual(failure["reason"], reason)
                self.assertNotIn("report", failure)
            self.assertEqual(hashes(folder), baseline)

    def test_desk_choices_passive_read_uses_the_same_plan_and_proves_the_complete_receipt(self):
        board = self.waiting_desk()
        root = board.folder.parent
        base = run(self, "--what-if", "--example-case", *board.pair, "--out", root / "sample")
        before = root / "sample/before"
        earlier, later = (before / f"handoff-{n:02}.json" for n in (2, 4))
        baseline = hashes(before)

        def pair(path):
            return path, baseline[path.relative_to(before)]

        start = run(self, "--entry", *pair(earlier), "--out", root / "start")
        flags = ("--what-if", "--next", start["folder"], start["report_sha256"])
        frozen = []
        forecast = rules.forecast
        verify = host.pickup.verified_returns

        def predict(*args):
            plan = forecast(*args)
            frozen.append(digest(plan))
            return plan

        def received(*args, **kwargs):
            self.assertEqual(len(frozen), 2)
            self.assertEqual(frozen[0], frozen[1])
            return verify(*args, **kwargs)

        with (patch.object(archive.Archive, "existing", side_effect=AssertionError("holder opened")),
              patch.object(host.native, "session", side_effect=AssertionError("worker")),
              patch.object(rules, "forecast", side_effect=predict),
              patch.object(host.pickup, "verified_returns", side_effect=received)):
            preview = run(self, *flags, "--out", root / "preview")
            folder = root / "observed"
            result = run(self, *flags, "--received", *pair(later), "--out", folder)
        saved = result["report"]
        self.assertIsNone(preview["report"]["practice"])
        self.assertIsNone(preview["report"]["received"])
        self.assertIn("--what-if --received", preview["compare"])
        self.assertEqual(saved["forecast"], preview["report"]["forecast"])
        self.assertEqual(saved["forecast_sha256"], frozen[0])
        match = saved["received"]["comparison"]
        self.assertEqual((match["kind"], match["actual"], match["agrees"]), ("MISMATCH", "ask_operator", True))
        self.assertEqual((folder / "after.json").read_bytes(), later.read_bytes())
        self.assertIsNone(saved["practice"])
        self.assertEqual(run(self, "--check", folder, digest(saved))["report"], saved)
        duplicate = root / "separate input.json"
        duplicate.write_bytes(later.read_bytes())
        published = host.pickup.publish

        def changed(*args, **kwargs):
            done = published(*args, **kwargs)
            duplicate.write_bytes(b"replaced after export")
            return done

        with patch.object(host.pickup, "publish", side_effect=changed):
            error = run(self, *flags, "--received", duplicate, pair(later)[1], "--out", root / "kept", code=3)
        self.assertEqual((error["reason"], error["component"]), ("TRANSFER_CHANGED", "received"))
        self.assertEqual(error["next"], "CHECK_LAST_SAVE")
        self.assertTrue(error["inspect"].endswith(digest(saved)))
        self.assertNotIn("report", error)
        self.assertEqual(hashes(root / "kept"), hashes(folder))
        fake = deepcopy(saved)
        fake["received"]["comparison"]["kind"] = "MATCH"
        (folder / "report.json").write_bytes(canonical(fake))
        self.assertEqual(run(self, "--check", folder, digest(fake), code=3)["reason"], "BRANCH_REPORT")
        (folder / "report.json").write_bytes(canonical(saved))
        (folder / "after.json").write_bytes(earlier.read_bytes())
        error = run(self, "--check", folder, digest(saved), code=3)
        self.assertNotIn("report", error)
        self.assertEqual(error["component"], "after.json")
        self.assertEqual(hashes(before), baseline)
        self.assertEqual(base["status"], "CHOICES_SAVED")

    def test_desk_choices_illegal_combinations_stop_before_a_file_or_participant_is_opened(self):
        with (patch.object(archive.Archive, "existing", side_effect=AssertionError("holder opened")),
              patch.object(host.pickup, "prepare_sdk", side_effect=AssertionError("worker")),
              patch.object(host.shift, "load", side_effect=AssertionError("shift read"))):
            base = ("--what-if", "--next", "folder", "a" * 64)
            for option in (("--archive", "folder", "b" * 64), ("--sample-archive",), ("--select", "1")):
                self.assertEqual(run(self, *base, *option, code=3)["reason"], "BRANCH_READ_ONLY")
            result = run(self, *base, "--received", "file", "c" * 64, "--sdk-python", "no-python", code=3)
            self.assertEqual(result["reason"], "RECEIVED_READ_ONLY")
            self.assertEqual(run(self, "--check", "path", "d" * 64, "--what-if", code=3)["reason"], "BRANCH_READ_ONLY")

    def test_desk_choices_preview_hint_requires_a_verified_parent_and_cannot_repeat_a_pickup(self):
        board = self.waiting_desk()
        root = board.folder.parent
        exercise = run(self, "--example-case", *board.pair, "--what-if", "--out", root / "sample")
        preview = root / "preview"
        saved = run(self, "--next", root / "sample/before", exercise["report"]["before_sha256"], "--out", preview)
        (preview / "index.html").write_bytes(b"another version")
        check = ("--check", preview, saved["report_sha256"])
        failed = run(self, *check, code=3)
        self.assertEqual((failed["reason"], failed["component"]), ("PICKUP_CHANGED", "index.html"))
        self.assertNotIn("report", failed)
        hint = failed["preview_source"]
        self.assertIn("--check", hint["check"])
        self.assertIn("--next", hint["rebuild"])
        for command in hint.values():
            self.assertIn(exercise["report"]["before_sha256"], command)
            for token in ("--select", "--sample-archive", "--archive", "--new"):
                self.assertNotIn(token, command)
        (preview / "before/report.json").write_bytes(b"{}")
        self.assertNotIn("preview_source", run(self, *check, code=3))
        selected = run(self, "--example-case", *board.pair, "--out", root / "selected")
        (root / "selected/index.html").write_bytes(b"another version")
        failed = run(self, "--check", root / "selected", selected["report_sha256"], code=3)
        self.assertNotIn("preview_source", failed)
