"""Request grouping must never turn agent progress, a copy or a probe into merchant proof."""
from copy import deepcopy
from itertools import permutations
from pathlib import Path
from shutil import copytree
from unittest.mock import patch

from ci.refund_desk_bench_checks import verified
from ci.refund_desk_clue_checks import act
from ci.refund_desk_coach_checks import NONCE, client
from ci.refund_desk_customer_checks import open_for, packet
from ci.refund_desk_intake_checks import finish, respond
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_desk_rescue_checks import cut, exercise, sequence, single
from ci.refund_desk_retest_checks import frame, stream
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk_shift as host
from integrations.openjiuwen.inquiry import desk_change, desk_coach, desk_rescue as rescue, desk_retest as trial
from integrations.openjiuwen.inquiry import desk_shift as shift, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def batch(case, *docs):
    source, items = verified(case, *docs)
    return rescue.Inputs(items, source)


def seven(case):
    ok, unknown, clean = (desk.begin(case, n, "both") for n in (4, 6, 5))
    first = desk.begin(case, 5, "ticket")
    waiting = desk.deliver(case, first, 4)
    fixed = desk.deliver(case, waiting, 5)
    refusal = desk.deliver(case, first, "declined")
    return ok, unknown, waiting, fixed, clean, refusal, ok


class DeskShiftChecks:
    def test_desk_shift_distinguishes_requests_files_and_unresolved_accounts(self):
        case = self.desk_case()
        docs = seven(case)
        source = batch(case, *docs)
        report = shift.build(source)
        c = report["counts"]
        self.assertEqual([c[k] for k in ("files", "records", "ends", "needs_review", "requests",
                                          "follow_requests", "trace", "unresolved")], [7, 6, 5, 3, 3, 2, 1, 1])
        self.assertEqual([q["slots"] for q in report["queue"]], [[2], [3, 4, 5, 6], [1, 7]])
        self.assertEqual([q["merchant"] for q in report["queue"]], ["UNKNOWN", "rolled_back", "confirmed"])
        self.assertEqual([row["work"] for row in report["rows"]], ["ARCHIVE"] * 6)
        self.assertEqual(report["rows"][2]["continued_in"], [4])
        self.assertEqual(report["rows"][3]["issues"][0]["corrected_at"], 2)
        self.assertEqual(report["rows"][5]["issues"][0]["code"], "DECLINED")
        self.assertEqual(report["queue"][2]["support"][0]["slots"], [1, 7])
        self.assertEqual({q["amount_fen"] for q in report["queue"]}, {2500})
        self.assertEqual([q["decision"] for q in report["queue"][1]["support"]], ["rolled_back"] * 2)
        self.assertEqual(shift.dispatch_plan(report), ([], []))
        self.assertFalse(any(report[k] for k in ("scope_complete", "latest_verified", "issuer_verified",
                                                  "customer_settlement_verified", "writes_authorized", "refund_attempts")))

    def test_desk_shift_does_not_vote_or_trust_the_last_copy(self):
        case = self.desk_case()
        ok, unknown, waiting, fixed, clean, refusal, _ = seven(case)
        for ordered in permutations([waiting, fixed, clean, refusal]):
            result = shift.build(batch(case, *ordered, ordered[-1]))
            q, = result["queue"]
            self.assertEqual(q["state"], "TRACE")
            self.assertEqual(q["merchant"], "rolled_back")
            self.assertEqual([t["code"] for t in q["tasks"]], ["DECLINED", "MISMATCH", "DIFFERENCE"])
            self.assertEqual(len(q["support"]), 2)
            self.assertEqual({n for g in result["differences"][0]["slots"] for n in g},
                             {i for i, d in enumerate([*ordered, ordered[-1]], 1) if d != clean})
        # Withdraw both decisive files. Many identical amounts and a true finding on another request do not help.
        missing = shift.build(batch(case, waiting, refusal, unknown, *[ok] * 9))
        gap, = [r for r in missing["queue"] if r["turn"] == 5]
        self.assertEqual((gap["merchant"], gap["state"], gap["support"]), ("UNKNOWN", "CHECK", []))
        self.assertIn("WAITING", [t["code"] for t in gap["tasks"]])
        self.assertFalse(shift.build(batch(case, clean, clean))["review"])
        self.assertTrue(shift.build(batch(case, fixed, clean))["review"])

    def test_desk_shift_keeps_reused_session_ids_and_control_failures_separate(self):
        case = self.desk_case()
        common = desk.begin(case, 1, "both")
        other = desk.replay(case, {**common["route"], "turn": 2})
        pair = shift.build(batch(case, common, other))
        self.assertEqual(len(pair["queue"]), 2)
        self.assertTrue(all(q["tasks"][0]["code"] == "NONCE" for q in pair["queue"]))
        data = batch(case, other)
        source = desk_change.evaluate(data.source, data.items, list(desk_change.DEFAULT))
        report = shift.build(rescue.Inputs(data.items, source))
        self.assertEqual([t["code"] for t in report["queue"][0]["tasks"]], ["CONTROL"])
        self.assertEqual(report["counts"]["blocked"], 0)
        self.assertFalse(report["rows"][0]["previous"])
        self.assertEqual(report["rows"][0]["controls"][0]["reason"], "RETRY_FORBIDDEN")

    def test_desk_shift_unlocated_intake_cannot_borrow_the_result_of_a_later_registration(self):
        board = self.desk_board()
        _, second, *_ = open_for(board)
        blank = deepcopy(board.doc)
        unlocated = shift.build(batch(board.case, blank, blank))
        self.assertEqual(unlocated["counts"]["requests"], 0)
        self.assertEqual(unlocated["counts"]["unlocated"], 1)
        self.assertEqual(unlocated["queue"][0]["state"], "LOCATE")
        self.assertIsNone(unlocated["queue"][0]["merchant"])
        respond(board, second["ticket"])
        found = finish(board, 2)
        report = shift.build(batch(board.case, blank, found))
        self.assertEqual([q["state"] for q in report["queue"]], ["KNOWN", "EARLIER"])
        self.assertEqual([q["merchant"] for q in report["queue"]], ["rolled_back", None])
        self.assertEqual(report["rows"][0]["continued_in"], [2])
        self.assertEqual(report["counts"]["unlocated"], 0)
        self.assertFalse(report["review"])

    def test_desk_shift_starts_unreached_rows_keeps_prior_answers_and_rechecks_a_different_read(self):
        case = self.desk_case()
        inputs = batch(case, *seven(case))
        pairs = []
        answer = client("receipts-first")

        def collect(question):
            reply = answer(question)
            pairs.append((question, reply))
            return reply

        with self.assertRaisesRegex(ValueError, "RESCUE_ALREADY_COMPLETE"):
            rescue.replay(inputs, NONCE, None, collect, {})
        original = cut(inputs, pairs, 9, nonce=NONCE)
        self.assertEqual(original["pending"]["slots"], [4])
        before = canonical(original)
        report = shift.build(inputs, original)
        self.assertEqual([r["work"] for r in report["rows"]], ["KEEP", "RECHECK", "STOP", "RESUME", "START", "START"])
        known, missing, empty, pending, started, refusal = report["rows"]
        self.assertEqual(missing["previous"][0]["reason"], "NO_RECORDED_READ")
        self.assertEqual(missing["next_check"]["kind"], "READ_UNAVAILABLE")
        self.assertEqual(missing["route"]["steps"][0]["reply"]["action"], "state")
        self.assertEqual(empty["next_check"]["kind"], "NO_RECORDED_ANSWER")
        self.assertIsNone(empty["route"])
        self.assertEqual(started["route"]["steps"][0]["question"]["turn"], 1)
        self.assertEqual(refusal["next_check"]["kind"], "DECLINED")
        self.assertEqual(known["slots"], [1, 7])
        route = pending["route"]["steps"]
        self.assertEqual([s["reply"]["action"] for s in route], ["state", "rolled_back"])
        self.assertEqual(route[0]["question"]["view"], original["pending"]["question"]["view"])
        self.assertNotEqual(route[0]["question"]["session"], original["pending"]["question"]["session"])
        self.assertEqual(report["counts"]["agent_turns"], 9)
        reviewed = rescue.take_over(inputs, original)
        after = shift.build(inputs, reviewed)
        self.assertEqual([r["work"] for r in after["rows"]], ["KEEP", "RECHECK", "STOP", "KEEP", "START", "START"])
        self.assertEqual(after["counts"]["agent_turns"], 7)
        self.assertEqual(after["counts"]["reviewer_turns"], 2)
        self.assertEqual(after["queue"], report["queue"])
        self.assertFalse(after["interrupted"]["completed"])
        self.assertEqual(before, canonical(original))
        self.assertEqual(shift.rebuild(inputs, reviewed, after), after)
        self.assertEqual([s["actor"] for s in after["rows"][3]["previous"]], ["program"] * 3 + ["reviewer"] * 2)

    def test_desk_shift_does_not_advance_a_probe_or_erase_an_intercepted_retry(self):
        inputs, pairs, lab = exercise(self.desk_case(), "by-evidence")
        interrupted = cut(inputs, pairs, len(pairs) - 1, nonce=NONCE, lab=lab)
        prior = rescue.take_over(inputs, interrupted)
        report = shift.build(inputs, prior)
        self.assertEqual(report["interrupted"]["stage"], "single")
        self.assertEqual(report["counts"]["reviewer_singles"], 1)
        self.assertEqual(report["counts"]["reviewer_turns"], 0)
        self.assertFalse(report["counts"]["resumed"])
        self.assertEqual(report["rows"][-1]["singles"][-1]["actor"], "reviewer")
        interrupted_inputs, attempts, options = exercise(self.desk_case(), desk_coach.MEMORY)
        stopped = cut(interrupted_inputs, attempts, len(attempts) - 1, nonce=NONCE, lab=options)
        redo = shift.build(interrupted_inputs, stopped)
        self.assertEqual(redo["counts"]["blocked"], 2)
        blocked = [t for t in redo["queue"][0]["tasks"] if t["code"] == "PROGRAM"]
        self.assertEqual(blocked, [{"code": "PROGRAM", "owner": "maintainer", "slots": [2, 3, 4]}])
        self.assertIn("RECHECK", [r["work"] for r in redo["rows"]])
        self.assertFalse(redo["refund_attempts"])
        self.assertFalse(any(s["reply"]["action"] == "retry" for r in redo["rows"] if r["route"]
                             for s in r["route"]["steps"]))

    def test_desk_shift_does_not_dispatch_gaps_or_assign_credit_for_a_missing_read(self):
        case = self.desk_case()
        doc = desk.begin(case, 5, "ticket")
        inputs = single(case, doc)
        lost = cut(inputs, sequence(doc), 0)
        report = shift.build(inputs, lost)
        calls, gaps = shift.dispatch_plan(report)
        self.assertFalse(calls)
        self.assertEqual(gaps[0]["reason"], "NO_RECORDED_ANSWER")
        self.assertEqual(report["rows"][0]["route"]["status"], "GAP")
        self.assertIsNone(report["rows"][0]["route"]["steps"][0]["source_step"])
        self.assertEqual(report["queue"][0]["merchant"], "UNKNOWN")
        for answer, issue in (("unavailable", "UNAVAILABLE"), ("declined", "DECLINED")):
            ended = desk.deliver(case, doc, answer)
            inputs = single(case, ended)
            report = shift.build(inputs, cut(inputs, sequence(ended), 0))
            calls, gaps = shift.dispatch_plan(report)
            self.assertEqual((len(calls), gaps), (1, []))
            self.assertEqual(calls[0][1]["status"], "HOLD")
            self.assertEqual([s["reply"]["action"] for s in calls[0][1]["steps"]], ["ask_operator", "hold"])
            self.assertEqual(report["queue"][0]["tasks"][0]["code"], issue)

    def test_desk_shift_rejects_borrowed_actions_evidence_and_session_identity(self):
        case = self.desk_case()
        doc = desk.begin(case, 5, "both")
        inputs = single(case, doc)
        saved = cut(inputs, sequence(doc), 1)
        report = shift.build(inputs, saved)
        for path, value in (
            (("rows", 0, "previous", 0, "actor"), "agent"),
            (("rows", 0, "route", "steps", 0, "question", "session"), saved["pending"]["question"]["session"]),
            (("rows", 0, "route", "steps", 0, "source_step"), 2),
            (("rows", 0, "route", "from_sha256"), "0" * 64),
            (("rows", 0, "boundary", "status"), "SUPPORTED"),
            (("rows", 0, "slots"), [1, 2]),
            (("queue", 0, "request"), case.row(4)["request"]),
            (("queue", 0, "merchant"), "confirmed"),
            (("interrupted", "completed"), True), (("writes_authorized",), True),
            (("counts", "resumed"), False),
        ):
            fake = deepcopy(report)
            at = fake
            for key in path[:-1]:
                at = at[key]
            at[path[-1]] = value
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "SHIFT_CHANGED"):
                shift.rebuild(inputs, saved, fake)
        with self.assertRaisesRegex(ValueError, "SHIFT_CHANGED"):
            shift.rebuild(inputs, rescue.take_over(inputs, saved), report)

    def test_desk_shift_entries_and_saved_review_match_but_reject_a_bad_page_or_reordered_files(self):
        board = self.waiting_desk()
        first = packet(board, "early")
        act(board, "deliver", item=5)
        complete = packet(board, "final")
        local = board.folder.parent
        entries = ("--entry", *first, "--entry", *complete, "--entry", *complete)
        source = local / "review"
        reviewed = call(self, 2, "desk-review", *entries, "--out", source)
        start = ("desk-shift", "--review", source, reviewed["review_sha256"])
        self.assertEqual(call(self, 3, *start[:-1], "0"*64)["component"], "review.json")
        self.assertEqual(call(self, 3, *start, "--out", source / "inside")["reason"], "OUTPUT_INSIDE_INPUT")
        self.assertEqual(call(self, 3, *start, "--sdk-python", "other")["reason"], "SHIFT_SDK_RESCUE")
        once = call(self, 2, *start, "--out", local / "single")
        again = call(self, 2, "desk-shift", *entries, "--out", local / "again")
        self.assertEqual(once["report_sha256"], again["report_sha256"])
        self.assertEqual(hashes(Path(once["folder"])), hashes(Path(again["folder"])))
        self.assertEqual(once["report"], call(self, 2, *cli(once["check"]))["report"])
        self.assertEqual(call(self, 3, *start, "--out", local / "again")["reason"], "OUTPUT_EXISTS")
        (source / "index.html").write_bytes(b"bad page")
        self.assertEqual(call(self, 3, *start)["component"], "index.html")
        moved = local / "again"
        (moved / "handoff-01.json").write_bytes(complete[0].read_bytes())
        self.assertEqual(call(self, 3, *cli(again["check"]))["component"], "handoff-01.json")
        self.assertEqual(call(self, 3, "desk-shift", "--entry", first[0], complete[1])["status"], "SHIFT_STOPPED")

    def test_desk_shift_portable_rescue_is_read_only_and_needs_the_actual_unanswered_question(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        local = board.folder.parent
        interrupted, done, out = local / "interrupted", local / "done", local / "new shift"
        steps = trial.run(board.doc, rule="receipts-first")["steps"]
        reply, _ = stream(self, 3, b"".join(map(frame, steps[:3])), "desk-retest", *packet(board, "source"),
                          "--out", done, "--on-disconnect", interrupted)
        saved = reply["interruption"]
        prior = hashes(interrupted)
        start = ("desk-shift", "--rescue", interrupted, saved["report_sha256"])
        self.assertEqual(call(self, 3, *start[:-1], "0"*64)["component"], "report.json")
        with patch.object(host.sdk.setup, "layout", side_effect=OSError):
            self.assertEqual(call(self, 3, *start, "--sdk-python", "other")["reason"], "SDK_LAYOUT_UNAVAILABLE")
        with patch.object(host.sdk.setup, "layout", return_value={"python": local / "pinned"}):
            self.assertEqual(call(self, 3, *start, "--sdk-python", "other")["reason"], "USE_PINNED_PROJECT_SDK")
        with patch.object(host.sdk, "dispatch", side_effect=AssertionError("No SDK during inspection")):
            result = call(self, 2, *start, "--out", out)
            moved = copytree(out, local / "接班复核")
            freeze = hashes(moved)
            check = ("desk-shift", "--check", moved, result["report_sha256"])
            self.assertEqual(call(self, 2, *check)["report"], result["report"])
            self.assertEqual(call(self, 3, *check, "--out", done)["reason"], "CHECK_READ_ONLY")
            self.assertEqual(call(self, 3, *check, "--sdk-python", "other")["reason"], "CHECK_READ_ONLY")
            self.assertEqual(call(self, 3, *check[:-1], "f"*64)["component"], "report.json")
            self.assertIn("Merchant transaction rolled back", terminal(self, *check, "--en", expected=2))
            self.assertIn("交易已回滚", terminal(self, *check, expected=2))
            self.assertEqual(hashes(moved), freeze)
        self.assertEqual(hashes(interrupted), prior)
        self.assertFalse(done.exists())
        pin = result["report_sha256"]
        for name in ("index.html", "handoff-01.json", "rescue.json"):
            target = copytree(out, local / ("tamper-" + name))
            (target / name).write_bytes(b"{}")
            self.assertEqual(call(self, 3, "desk-shift", "--check", target, pin)["component"], name)
        (moved / "unexpected").write_bytes(b"")
        self.assertEqual(call(self, 3, *check)["reason"], "UNEXPECTED_FILE")
        # A fabricated answer and matching new hashes still cannot be derived from the original exchange.
        raw = strict((out / "rescue.json").read_bytes())
        raw["pending"]["question"]["turn"] = 1
        (out / "rescue.json").write_bytes(canonical(raw))
        forged = {**result["report"], "rescue_sha256": digest(raw)}
        (out / "report.json").write_bytes(canonical(forged))
        error = call(self, 3, "desk-shift", "--check", out, digest(forged))
        self.assertEqual((error["reason"], error["component"]), ("RESCUE_PENDING", "rescue.json"))
