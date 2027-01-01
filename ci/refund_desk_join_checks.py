"""Parallel progress on a shared original must not imply a new contact, vote or permission."""
from copy import deepcopy
from itertools import permutations
from pathlib import Path
from shutil import copytree
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ci.refund_desk_pickup_checks import candidates, run
from ci.refund_desk_rescue_checks import cut, sequence, single
from ci.refund_desk_shift_checks import batch
from ci.refund_transfer_checks import hashes
from demo import refund_desk_archive as archive, refund_desk_join as host
from integrations.openjiuwen.inquiry import desk_arrival, desk_change, desk_join as join, desk_pickup as pickup
from integrations.openjiuwen.inquiry import desk_rescue, desk_review, desk_shift, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest


def origin(case, *docs):
    data = batch(case, *docs)
    return SimpleNamespace(inputs=data, report=desk_shift.build(data))


def answer(case, source, slot=None, *, receive=None, returned=True):
    doc = receive
    if doc is None:
        choice = pickup.choices(source.report, source.inputs.items, slot)
        if returned and choice["selected"]:
            waiting = source.inputs.items[choice["selected"]["slot"] - 1].record
            doc = desk.deliver(case, waiting, waiting["route"]["turn"])
    packet = {"record": doc} if doc else None
    item = desk_review.Checked(digest(packet), case.row(doc["route"]["turn"])["request"], doc) if doc else None
    report = (desk_arrival.reconcile(source, item) if receive else
              pickup.report(source.report, source.inputs.items, choice, packet))
    return join.progress(source.report, report, item)


class DeskJoinChecks:
    def test_desk_join_only_the_complete_pair_changes_the_next_question(self):
        case = self.desk_case()
        source = origin(case, *candidates(case))
        frozen = canonical(source.report)
        close, partial = answer(case, source), answer(case, source, 1)
        bridge = Mock()
        bridge.get.return_value = {"name": "rp_desk_prioritize", "input": {"one": 1, "two": 0},
                                   "proposal": "LAST_FILE"}
        result = join.build(source, [close, partial], bridge)
        bridge.send.assert_called_once_with({"op": "refund_priority", "counts": {"one": 1, "two": 0}})
        bridge.get.assert_called_once_with()
        self.assertEqual(result["original"]["suggestion"]["turn"], 5)
        now = result["outlook"]
        self.assertEqual((now["unresolved"], now["trace"], now["suggestion"]["turn"]), (2, 1, 4))
        self.assertEqual(now["suggestion"]["owner"], "operator")
        self.assertIn(result["suggested_slot"], [6, 7])
        tests = {p["report_sha256"]: v for p, v in zip(result["receipts"], result["without"], strict=True)}
        self.assertEqual(tests[partial.pin]["priority"]["proposal"], "PARTIAL_ONLY")
        self.assertEqual(tests[close.pin]["priority"]["proposal"], "TIE")
        impact = {p["report_sha256"]: p["impact"] for p in result["receipts"]}
        self.assertEqual(impact[partial.pin]["without"]["missing"], ["events", "ticket"])
        self.assertEqual(impact[partial.pin]["with"]["missing"], ["events"])
        self.assertEqual(impact[close.pin]["without"]["merchant"], "UNKNOWN")
        self.assertEqual(impact[close.pin]["with"]["merchant"], "rolled_back")
        for order in permutations([close, partial, close]):
            self.assertEqual(join.build(source, order), result)
        self.assertEqual(join.build(source, [close, partial] * 6), result)
        self.assertEqual(canonical(source.report), frozen)
        self.assertFalse(any(result[k] for k in ("holder_access_verified", "pickup_authorized", "writes_authorized",
                                                "customer_settlement_verified", "provider_requests", "refund_attempts")))
        bridge.get.return_value = {**bridge.get.return_value, "slot": 1}
        with self.assertRaisesRegex(ValueError, "SDK_PRIORITY_CHANGED"):
            join.build(source, [close, partial], bridge)

    def test_desk_join_empty_results_and_copy_slots_cannot_invite_a_second_request(self):
        case = self.desk_case()
        source = origin(case, *candidates(case))
        preview = answer(case, source, returned=False)
        alias = answer(case, source, 5, returned=False)
        both = join.build(source, [preview, alias])
        self.assertEqual(both["outlook"]["held"], 2)
        self.assertEqual(both["outlook"]["priority"]["proposal"], "NO_CANDIDATE")
        self.assertEqual([o["reason"] for o in both["options"]], ["CHECK_HOLDER", "CHECK_HOLDER", "STATE"])
        repeated = join.build(source, [preview] * 12)
        self.assertEqual(len(repeated["receipts"]), 1)
        self.assertEqual(repeated["without"], [repeated["original"]])
        self.assertEqual(repeated["outlook"]["held"], 1)
        partial = answer(case, source, 1)
        held = join.build(source, [partial, preview, alias])
        self.assertEqual(held["outlook"]["held"], 1)
        self.assertEqual(held["outlook"]["suggestion"]["owner"], "operator")
        self.assertEqual(held["outlook"]["suggestion"]["turn"], 4)
        self.assertEqual(held["outlook"], join.build(source, [preview, partial])["outlook"])

    def test_desk_join_different_answers_and_an_independent_finding_never_vote_away_a_refusal(self):
        case = self.desk_case()
        _, first, _, waiting, _ = candidates(case)
        declined = desk.deliver(case, first, "declined")
        source = origin(case, waiting, declined)
        other = answer(case, source, receive=desk.begin(case, 5, "both"))
        copy = answer(case, source, receive=waiting)
        fixed = answer(case, source, receive=desk.deliver(case, waiting, 5))
        for items, open_question in (([other, copy], True), ([other, copy, fixed], False), ([fixed] * 11 + [other], False)):
            report = join.build(source, items)
            group, = report["queue"]
            self.assertEqual((group["merchant"], group["state"]), ("rolled_back", "TRACE"))
            self.assertEqual(len(report["differences"]), 1)
            tasks = {t["code"] for t in group["tasks"]}
            self.assertTrue({"DECLINED", "DIFFERENCE", "MISMATCH"} <= tasks)
            self.assertEqual("WAITING" in tasks, open_question)
            self.assertIsNone(report["suggested_slot"])
            for part in report["receipts"]:
                self.assertEqual(part["answered_slots"], [1] if part["kind"] == "CONTINUATION" else [])
        self.assertEqual(join.build(source, [other, copy])["histories"], 3)

    def test_desk_join_three_matching_returns_can_still_leave_an_unreadable_ledger(self):
        case = self.desk_case()
        source = origin(case, *(desk.begin(case, turn, "ticket") for turn in (4, 5, 6)))
        tie = answer(case, source)
        self.assertEqual(tie.summary["kind"], "NO_SELECTION")
        submissions = [answer(case, source, slot) for slot in (1, 2, 3)]
        report = join.build(source, [tie, *submissions])
        self.assertEqual(report["outlook"]["unresolved"], 1)
        self.assertEqual(report["outlook"]["held"], 0)
        self.assertEqual(report["outlook"]["priority"]["proposal"], "NO_CANDIDATE")
        self.assertEqual({g["merchant"] for g in report["queue"]}, {"confirmed", "rolled_back", "UNKNOWN"})
        self.assertEqual(report["queue"][0]["tasks"], [{"code": "STATE", "owner": "ledger",
                                                      "slots": report["queue"][0]["slots"][-1:]}])
        self.assertEqual(sum(e["outcome"] == "state_unavailable" for r in report["rows"] for e in r["evidence"]), 1)

    def test_desk_join_two_recorded_engines_do_not_create_another_ledger_observation(self):
        case = self.desk_case()
        first = desk.begin(case, 5, "ticket")
        source = origin(case, first)
        rolled_back = desk.deliver(case, first, 5)
        replay = desk.replay(case, {**rolled_back["route"], "engines": ["python", "openjiuwen"]})
        a, b = [answer(case, source, receive=doc) for doc in (rolled_back, replay)]
        result = join.build(source, [a, b])
        self.assertEqual(len(result["receipts"]), 2)
        self.assertEqual(len(result["rows"]), 3)
        self.assertEqual(result["histories"], 2)
        fact, = result["queue"][0]["support"]
        self.assertEqual(fact["slots"], [2, 3])
        self.assertEqual(result["without"], [result["outlook"]] * 2)
        for part in result["receipts"]:
            self.assertEqual(part["impact"]["without"], part["impact"]["with"])

    def test_desk_join_completed_merchant_check_does_not_answer_an_interrupted_program_or_fix_a_control(self):
        case = self.desk_case()
        doc = desk.begin(case, 5, "ticket")
        data = single(case, doc)
        stopped = cut(data, sequence(doc), 0)
        source = SimpleNamespace(inputs=data, report=desk_shift.build(data, stopped))
        closed = answer(case, source)
        result = join.build(source, [closed] * 2)
        self.assertEqual(result["interrupted"], source.report["interrupted"])
        self.assertFalse(result["interrupted"]["completed"])
        self.assertEqual(result["outlook"]["unresolved"], 0)
        pair = batch(case, doc)
        tested = desk_change.evaluate(pair.source, pair.items, list(desk_change.DEFAULT))
        inputs = desk_rescue.Inputs(pair.items, tested)
        control = SimpleNamespace(inputs=inputs, report=desk_shift.build(inputs))
        one = answer(case, control)
        checked = join.build(control, [one, one])
        self.assertEqual(checked["queue"][0]["merchant"], "rolled_back")
        self.assertEqual(checked["queue"][0]["state"], "TRACE")
        self.assertEqual(checked["queue"][0]["tasks"], [{"code": "CONTROL", "owner": "maintainer", "slots": [1]}])
        self.assertEqual(len(checked["queue"][0]["support"]), 1)

    def test_desk_join_rechecks_the_last_copy_after_saving_and_never_takes_another_file(self):
        board = self.waiting_desk()
        root = board.folder.parent
        sample = run(self, "--example-case", *board.pair, "--sample-archive", "--out", root / "one")
        other = copytree(root / "one", root / "copy")
        sources = ("--join", sample["folder"], sample["report_sha256"], "--join", other, sample["report_sha256"])
        frozen = hashes(root / "one")
        output = root / "bundle"
        save = host.pickup.publish

        def changed(*args, **kw):
            save(*args, **kw)
            (other / "index.html").write_bytes(b"changed last copy")

        with (patch.object(archive.Archive, "take", side_effect=AssertionError("archive reopened")),
              patch.object(host.native, "session", side_effect=AssertionError("unexpected worker"))):
            returned = run(self, "--next", root / "one/before", sample["report"]["before_sha256"],
                           "--received", root / "one/after.json", sample["report"]["after"]["handoff_sha256"],
                           "--out", root / "arrival")
            self.assertEqual(returned["report"]["arrival"]["answered_slots"], [4])
            self.assertIsNone(returned["holder_this_command"])
            self.assertEqual((root / "arrival/after.json").read_bytes(), (root / "one/after.json").read_bytes())
            altered = deepcopy(returned["report"])
            altered["arrival"]["handoff_sha256"] = []
            (root / "arrival/report.json").write_bytes(canonical(altered))
            bad = run(self, *sources, "--join", root / "arrival", digest(altered), "--out", output, code=3)
            self.assertEqual((bad["join_number"], bad["component"], bad["reason"]), (3, "report.json", "CHECK_DIGEST"))
            self.assertFalse(output.exists())
            with patch.object(host.pickup, "publish", side_effect=changed):
                failure = run(self, *sources, "--out", output, code=3)
            self.assertEqual((failure["join_number"], failure["component"]), (2, "index.html"))
            self.assertNotIn("report", failure)
            self.assertIn("desk-shift --check", failure["inspect"])
            self.assertEqual(hashes(root / "one"), frozen)
            destination = copytree(output, root / "移交")
            saved = failure["inspect"].split()[-1]
            result = run(self, "--check", destination, saved)
            self.assertEqual(result["status"], "JOIN_CHECKED")
            self.assertEqual(len(result["report"]["receipts"]), 1)
            self.assertIsNone(result["holder_this_command"])
            self.assertFalse(result["pickup_authorized"])
            self.assertEqual((destination / "part-01.json").read_bytes(), canonical(sample["report"]))
            self.assertEqual(hashes(destination / "before"), hashes(root / "one/before"))
            self.assertEqual({p.name for p in destination.iterdir()},
                             {"before", "part-01.json", "handoff-06.json", "report.json", "index.html"})
            altered = deepcopy(result["report"])
            altered["outlook"]["unresolved"] = 0
            (destination / "report.json").write_bytes(canonical(altered))
            error = run(self, "--check", destination, digest(altered), code=3)
            self.assertEqual(error["reason"], "JOIN_REPORT")
            self.assertNotIn("report", error)
            (destination / "report.json").write_bytes(canonical(result["report"]))
            (destination / "handoff-06.json").write_bytes((Path(sample["folder"]) / "before/handoff-01.json").read_bytes())
            self.assertEqual(run(self, "--check", destination, saved, code=3)["component"], "handoff-06.json")

    def test_desk_join_refuses_collection_options_and_out_of_bounds_before_opening_inputs(self):
        invalid = ("--join", "unread", "a" * 64)
        with patch.object(host.files, "directory", side_effect=AssertionError("opened input")):
            for parts in (1, 13):
                self.assertEqual(run(self, *invalid * parts, code=3)["reason"], "JOIN_COUNT")
            for option in (("--select", 1), ("--received", "no", "pin"), ("--archive", "no", "pin"),
                           ("--sample-archive",)):
                self.assertEqual(run(self, *invalid * 2, *option, code=3)["reason"], "JOIN_READ_ONLY")
            self.assertEqual(run(self, *invalid * 2, "--holder-log", "no", "a" * 64, code=3)["reason"],
                             "HOLDER_NEEDS_CHECK")
