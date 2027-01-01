"""A later answer can close the ledger gap without closing an earlier conversation."""
from copy import deepcopy
from itertools import permutations
from shutil import copytree
from types import SimpleNamespace
from unittest.mock import patch

from ci.refund_desk_join_checks import answer, origin
from ci.refund_desk_pickup_checks import candidates, run
from ci.refund_desk_rescue_checks import cut, sequence, single
from ci.refund_transfer_checks import hashes
from demo import refund_desk_archive as archive, refund_desk_handoff as handoff, refund_desk_join as host
from integrations.openjiuwen.inquiry import desk_follow as follow, desk_join as join, desk_review, refund_desk as desk
from integrations.openjiuwen.inquiry import desk_shift
from integrations.openjiuwen.inquiry.sources import canonical, digest


def late(case, doc):
    return desk_review.Checked(digest({"record": doc}), case.row(doc["route"]["turn"])["request"], doc)


def scenario(case):
    parent = origin(case, *candidates(case))
    first = answer(case, parent, 1)
    parts = [first, answer(case, parent)]
    return parent, parts, join.build(parent, parts), first.delivery.item.record


def question(report, slot):
    return next(q for q in report["questions"] if slot in q["slots"])


class DeskFollowChecks:
    def test_desk_follow_same_ledger_result_with_and_without_an_answer_to_the_current_question(self):
        case = self.desk_case()
        batch, parts, start, waiting = scenario(case)
        original = canonical(start)
        slot = start["suggested_slot"]
        self.assertIn(slot, (6, 7))
        matched = desk.deliver(case, waiting, 4)
        other = desk.deliver(case, desk.deliver(case, desk.begin(case, 4, "none"), 4), 4)
        self.assertEqual(other["result"], matched["result"])
        for doc, answered in ((matched, True), (other, False), (desk.begin(case, 4, "both"), False)):
            item = late(case, doc)
            report = follow.build(batch, parts, start, [item])
            event, = report["timeline"]
            q = question(report, slot)
            self.assertEqual(event["focus"], q["path"])
            self.assertEqual(event["previous_sha256"], digest(start))
            self.assertEqual(event["answered_slots"], [slot] if answered else [])
            self.assertEqual(q["status"], "MATCH" if answered else "WAITING")
            self.assertEqual(event["after"]["merchant"], "confirmed")
            self.assertEqual(event["after"]["tasks"], [] if answered else ["WAITING"])
            self.assertEqual(report["outlook"]["unresolved"], 1)
            self.assertIsNone(report["suggested_slot"])
            # The workflow still has the earlier mismatch and the unavailable ledger.
            self.assertEqual({t["code"] for g in report["queue"] if g["turn"] != 4 for t in g["tasks"]},
                             {"MISMATCH", "STATE"})
            manual = join.build(batch, [*parts, answer(case, batch, receive=doc)])
            self.assertEqual(report["outlook"], manual["outlook"])
        self.assertEqual(canonical(start), original)

    def test_desk_follow_a_refusal_is_an_answer_and_copies_cannot_vote_away_the_dispute(self):
        case = self.desk_case()
        batch, parts, start, waiting = scenario(case)
        slot = start["suggested_slot"]
        yes, no = (late(case, desk.deliver(case, waiting, response)) for response in (4, "declined"))
        denied = follow.build(batch, parts, start, [no])
        self.assertEqual(question(denied, slot)["status"], "DECLINED")
        self.assertEqual(denied["timeline"][0]["after"]["merchant"], "UNKNOWN")
        self.assertEqual(denied["outlook"]["unresolved"], 2)
        for one, two in permutations((yes, no)):
            first = follow.build(batch, parts, start, [one])
            pair = follow.build(batch, parts, start, [one, two])
            result = follow.build(batch, parts, start, [one, two, one])
            early, later, copy = result["timeline"]
            self.assertEqual(later["previous_sha256"], digest(first))
            self.assertEqual(copy["previous_sha256"], digest(pair))
            self.assertEqual((copy["slot"], copy["relation"], copy["answered_slots"]), (early["slot"], "COPY", []))
            self.assertEqual(later["answered_slots"], [])
            self.assertEqual(later["replies"][0]["status"], "DISPUTED")
            self.assertEqual(copy["after"]["merchant"], "confirmed")
            self.assertEqual(copy["after"]["tasks"], ["DECLINED", "DIFFERENCE"])
            self.assertEqual(question(result, slot)["status"], "DISPUTED")
            self.assertEqual(result["differences"], pair["differences"])
            self.assertEqual(result["outlook"], pair["outlook"])
            self.assertEqual(result["histories"], pair["histories"])

    def test_desk_follow_correction_answers_a_new_question_while_the_original_keeps_its_wrong_file(self):
        case = self.desk_case()
        batch, parts, start, waiting = scenario(case)
        wrong = desk.deliver(case, waiting, 5)
        fixed = desk.deliver(case, wrong, 4)
        result = follow.build(batch, parts, start, [late(case, d) for d in (wrong, fixed, waiting)])
        first, second, old = result["timeline"]
        original, corrected = question(result, start["suggested_slot"]), question(result, first["slot"])
        self.assertEqual((original["step"], original["status"]), (2, "MISMATCH"))
        self.assertEqual((corrected["step"], corrected["status"]), (3, "MATCH"))
        self.assertEqual(first["outlook"]["suggestion"]["step"], 3)
        self.assertEqual(second["focus"], corrected["path"])
        self.assertEqual(second["answered_slots"], [first["slot"]])
        self.assertEqual(second["after"]["tasks"], ["MISMATCH"])
        self.assertEqual(old["relation"], "COPY")
        self.assertEqual(old["after"], second["after"])
        self.assertEqual(old["after"]["merchant"], "confirmed")
        self.assertIsNone(result["suggested_slot"])
        reversed_order = follow.build(batch, parts, start, [late(case, d) for d in (fixed, wrong)])
        self.assertEqual(reversed_order["outlook"], result["outlook"])
        self.assertEqual(reversed_order["timeline"][-1]["relation"], "EARLIER")
        self.assertNotIn("WAITING", reversed_order["timeline"][-1]["after"]["tasks"])
        repeated = desk.deliver(case, wrong, 5)
        again = follow.build(batch, parts, start, [late(case, d) for d in (wrong, repeated, repeated)])
        first, retry, copy = again["timeline"]
        self.assertEqual(retry["relation"], "CONTINUATION")
        self.assertEqual(retry["answered_slots"], [first["slot"]])
        self.assertEqual(question(again, first["slot"])["status"], "MISMATCH")
        self.assertEqual(retry["after"]["tasks"], ["MISMATCH", "MISSING"])
        self.assertEqual(retry["after"]["merchant"], "UNKNOWN")
        self.assertEqual((copy["relation"], copy["answered_slots"]), ("COPY", []))
        self.assertEqual(again["rows"][-1]["evidence"][-2]["outcome"], "copy")

    def test_desk_follow_same_amount_different_request_does_not_answer_the_suggestion(self):
        case = self.desk_case()
        batch, parts, start, waiting = scenario(case)
        item = late(case, desk.begin(case, 6, "both"))
        report = follow.build(batch, parts, start, [item])
        self.assertEqual(report["outlook"], start["outlook"])
        row, = report["timeline"]
        self.assertEqual((row["turn"], row["answered_slots"], row["replies"]), (6, [], []))
        self.assertEqual(question(report, start["suggested_slot"])["status"], "WAITING")
        with self.assertRaisesRegex(ValueError, "ARRIVAL_OTHER_REQUEST"):
            follow.build(batch, parts, start, [late(case, desk.begin(case, 1, "both"))])
        for invalid in ([], [item] * 13):
            with self.assertRaisesRegex(ValueError, "FOLLOW_COUNT"):
                follow.build(batch, parts, start, invalid)
        self.assertEqual(len(follow.build(batch, parts, start, [item] * 12)["timeline"]), 12)

    def test_desk_follow_new_engine_keeps_both_references_without_changing_the_earlier_receipt(self):
        case = self.desk_case()
        batch, parts, start, waiting = scenario(case)
        slot = start["suggested_slot"]
        alias = desk.replay(case, {**waiting["route"], "engines": ["openjiuwen", "python"]})
        plain = desk.deliver(case, waiting, 4)
        other = desk.replay(case, {**plain["route"], "engines": ["openjiuwen", "python", "openjiuwen"]})
        result = follow.build(batch, parts, start, [late(case, d) for d in (alias, plain, other)])
        first, second, third = result["timeline"]
        self.assertEqual(first["relation"], "SAME_HISTORY")
        self.assertEqual(first["focus_slots"], [slot])
        self.assertEqual(second["focus_slots"], [slot, first["slot"]])
        self.assertEqual(second["answered_slots"], second["focus_slots"])
        self.assertEqual(third["relation"], "SAME_HISTORY")
        self.assertEqual(third["answered_slots"], [])
        q, = result["questions"]
        self.assertEqual(q["slots"], second["answered_slots"])
        reply, = q["answers"]
        self.assertEqual(reply["slots"], [second["slot"], third["slot"]])
        row = next(g for g in result["queue"] if g["turn"] == 4)
        fact, = row["support"]
        self.assertEqual(fact["slots"], reply["slots"])
        self.assertEqual(row["state"], "KNOWN")

    def test_desk_follow_clarification_is_a_separate_task_and_does_not_request_the_same_file_twice(self):
        case = self.desk_case()
        batch, parts, start, waiting = scenario(case)
        clarification = late(case, desk.clarify(case, waiting))
        direct = late(case, desk.deliver(case, waiting, 4))
        prompt = follow.build(batch, parts, start, [clarification])
        q, = prompt["questions"]
        self.assertEqual((q["status"], q["slots"]), ("WAITING", [start["suggested_slot"]]))
        self.assertIsNone(prompt["suggested_slot"])
        for sequence in permutations([clarification, direct]):
            result = follow.build(batch, parts, start, sequence)
            q, = result["questions"]
            self.assertEqual(q["status"], "MATCH")
            self.assertEqual(result["timeline"][-1]["after"]["tasks"], ["APPLICANT"])
            self.assertEqual(result["timeline"][-1]["after"]["merchant"], "confirmed")

    def test_desk_follow_ledger_evidence_cannot_recover_a_stopped_program_or_authorize_holder_access(self):
        case = self.desk_case()
        doc = desk.begin(case, 5, "ticket")
        data = single(case, doc)
        batch = SimpleNamespace(inputs=data, report=desk_shift.build(data, cut(data, sequence(doc), 0)))
        preview = answer(case, batch, returned=False)
        joined = join.build(batch, [preview, preview])
        self.assertEqual(joined["outlook"]["held"], 1)
        answerable = late(case, desk.deliver(case, doc, 5))
        result = follow.build(batch, [preview], joined, [answerable])
        self.assertEqual(result["queue"][0]["merchant"], "rolled_back")
        self.assertEqual(result["outlook"]["unresolved"], 0)
        self.assertTrue(result["review"])
        self.assertEqual(result["interrupted"], batch.report["interrupted"])
        self.assertFalse(result["interrupted"]["completed"])
        held, = result["unconfirmed"]
        self.assertEqual((held["part"], held["origin_slot"], held["turn"], held["owner"]), (1, 1, 5, "operator"))
        self.assertFalse(any(result[k] for k in ("pickup_authorized", "writes_authorized", "holder_access_verified",
                                               "latest_verified", "provider_requests", "refund_attempts")))
        unavailable = late(case, desk.deliver(case, doc, "unavailable"))
        refused = follow.build(batch, [preview], joined, [unavailable])
        self.assertEqual(question(refused, 1)["status"], "UNAVAILABLE")
        self.assertIsNone(refused["suggested_slot"])
        self.assertEqual(refused["unconfirmed"], [held])

    def test_desk_follow_replays_each_record_once_per_file_and_keeps_a_read_only_checkpoint(self):
        board = self.waiting_desk()
        root = board.folder.parent
        sample = run(self, "--example-case", *board.pair, "--sample-archive", "--out", root / "pickup")
        original = ("--next", root / "pickup/before", sample["report"]["before_sha256"])
        first = run(self, *original, "--out", root / "preview")
        pair = ("--join", first["folder"], first["report_sha256"])
        bundle = run(self, *pair, *pair, "--out", root / "joined")
        base = ("--next", bundle["folder"], bundle["report_sha256"])
        path = root / "pickup/after.json"
        incoming = ("--received", path, sample["report"]["after"]["handoff_sha256"])
        folder = root / "follow"
        frozen = hashes(root / "joined")
        publish = host.pickup.publish_pages

        def changed(destination, *args, **kwargs):
            check = publish(destination, *args, **kwargs)
            if destination == folder:
                path.write_bytes(b"changed after publish")
            return check

        with (patch.object(archive.Archive, "take", side_effect=AssertionError("archive contacted")),
              patch.object(host.native, "session", side_effect=AssertionError("worker started")),
              patch.object(handoff, "rebuild", wraps=handoff.rebuild) as rebuild,
              patch.object(desk, "verify", wraps=desk.verify) as verify):
            with patch.object(host.pickup, "publish_pages", side_effect=changed):
                error = run(self, *base, *incoming, "--out", folder, code=3)
            self.assertEqual(error["reason"], "TRANSFER_CHANGED")
            self.assertEqual(error["component"], "received")
            self.assertEqual(error["next"], "CHECK_LAST_SAVE")
            self.assertNotIn("report", error)
            self.assertEqual((rebuild.call_count, verify.call_count), (1, 6))
            self.assertEqual(hashes(root / "joined"), frozen)
            destination = copytree(folder, root / "moved")
            pin = error["inspect"].split()[-1]
            checked = run(self, "--check", destination, pin)
            self.assertEqual(checked["status"], "FOLLOW_CHECKED")
            self.assertEqual((rebuild.call_count, verify.call_count), (2, 12))
            report = checked["report"]
            self.assertEqual(report["timeline"][0]["answered_slots"], [4])
            self.assertEqual(len(report["unconfirmed"]), 1)
            self.assertEqual(hashes(destination / "before"), frozen)
            self.assertEqual({p.name for p in destination.iterdir()},
                             {"before", "handoff-06.json", "report.json", "index.html"})
            fake = deepcopy(report)
            fake["timeline"][0]["answered_slots"] = [1]
            (destination / "report.json").write_bytes(canonical(fake))
            with patch.object(handoff, "read", wraps=handoff.read) as read:
                failed = run(self, "--next", destination, digest(fake), *incoming, "--out", root / "bad", code=3)
            self.assertEqual(failed["reason"], "FOLLOW_REPORT")
            self.assertFalse(any(c.args[0][0] == path for c in read.call_args_list))
            self.assertFalse((root / "bad").exists())
            # The portable folder contains three reports with the same name.
            for filename in ("before/report.json", "before/before/report.json"):
                damaged = copytree(folder, root / ("damaged-" + str(filename.count("/"))))
                (damaged / filename).write_bytes(b"changed")
                error = run(self, "--check", damaged, pin, code=3)
                self.assertEqual(error["component"], filename)
                self.assertNotIn("report", error)

    def test_desk_follow_read_only_options_cannot_trigger_workers_or_a_holder_lookup(self):
        with (patch.object(archive.Archive, "existing", side_effect=AssertionError("holder opened")),
              patch.object(host.pickup, "prepare_sdk", side_effect=AssertionError("SDK setup")),
              patch.object(host.shift, "load", return_value=("unread", {"schema": follow.SCHEMA})) as load):
            base = ("--next", "folder", "a" * 64)
            late_file = ("--received", "no-file", "b" * 64)
            for option in (("--sdk-python", "unknown"), ("--select", 1)):
                self.assertEqual(run(self, *base, *late_file, *option, code=3)["reason"], "RECEIVED_READ_ONLY")
            load.assert_not_called()
            for option in ((), ("--select", 1), ("--sample-archive",), ("--archive", "none", "a" * 64),
                           ("--sdk-python", "unknown")):
                self.assertEqual(run(self, *base, *option, code=3)["reason"], "FOLLOW_HANDOFF")
