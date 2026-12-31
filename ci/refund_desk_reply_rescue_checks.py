"""A reply can cite only a real, earlier observation on its own investigation."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from shutil import copytree
from unittest.mock import patch

from ci.refund_desk_bench_checks import GOOD, verified
from ci.refund_desk_clue_checks import act
from ci.refund_desk_coach_checks import NONCE, client
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_desk_reply_checks import attach, build, sheet
from ci.refund_desk_reply_path_checks import frame
from ci.refund_desk_rescue_checks import cut, exercise, sequence, single
from ci.refund_desk_retest_checks import frame as action_frame, stream
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk_reply as app, refund_desk_rescue as host
from integrations.openjiuwen.inquiry import desk_coach, desk_rescue as rescue, desk_retest as trial, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def stopped(case, n=3):
    doc = desk.deliver(case, desk.deliver(case, desk.begin(case, 5, "ticket"), 1), 5)
    inputs = single(case, doc)
    stop = cut(inputs, sequence(doc), n)
    return inputs, stop, rescue.take_over(inputs, stop)


def project(inputs, report, reviewer=False, **options):
    selection = app.reply.Interrupted(inputs, report, reviewer)
    result, paper = build(inputs.items, selection=selection, **options)
    return result, paper, app.view.detail(inputs.items, result, paper, options.get("responses", []), selection)


class DeskRescueReplyChecks:
    def test_desk_rescue_reply_separates_read_result_from_verified_finding_and_owner(self):
        inputs, stop, final = stopped(self.desk_case())
        original = canonical([stop, final])
        before, questions, private = project(inputs, stop)
        after, public, reviewed = project(inputs, final, True)
        self.assertEqual(before["counts"]["questions"], 3)
        self.assertEqual((after["counts"]["shared"], after["counts"]["questions"]), (3, 2))
        self.assertEqual(private["records"], {})
        self.assertEqual(before["rows"][0]["route"]["status"], "INTERRUPTED")
        self.assertNotIn(b'"transaction":"rolled_back"', canonical(private["program"]))
        self.assertNotIn(b'"state":{', canonical(questions))
        self.assertEqual(private["notes"][0]["drafts"], reviewed["notes"][0]["drafts"][:3])
        self.assertEqual(project(inputs, final)[2]["program"], private["program"])
        steps = after["rows"][0]["points"]
        self.assertEqual([(s["event"]["actor"], s["event"]["source_step"], s.get("number")) for s in steps],
                         [("program", 1, None), ("program", 2, None), ("program", 4, None),
                          ("reviewer", 3, 1), ("reviewer", None, 2)])
        self.assertEqual([s["checks"]["rolled_back"]["verdict"] for s in steps], ["UNKNOWN"] * 4 + ["SUPPORTED"])
        self.assertEqual([s["events"][-1]["action"] for s in public["questions"]], ["state", "rolled_back"])
        words = reviewed["notes"][0]["drafts"]
        self.assertIn("没有找到匹配", words[2]["text"][0])
        self.assertNotIn("回滚", words[3]["text"][0])
        self.assertEqual(words[4]["steps"], [3, 4, 5])
        self.assertIn("回滚", words[4]["text"][0])
        self.assertFalse(after["original_complete"] or after["writes_authorized"] or after["settlement_verified"])
        self.assertTrue(after["review"] and "reply" not in final["pending"])
        self.assertEqual(canonical([stop, final]), original)

    def test_desk_rescue_reply_never_issues_a_missing_or_inherited_step_and_does_not_reuse_a_round(self):
        inputs, stop, final = stopped(self.desk_case())
        with self.assertRaisesRegex(ValueError, "REPLY_NO_REVIEWER"):
            project(inputs, stop, True)
        for reviewer, at in ((True, [1, 3]), (False, [1, 4]), (True, [2, 4]), (True, [1, True])):
            with self.assertRaisesRegex(ValueError, "REPLY_POSITION"):
                project(inputs, final, reviewer, at=at)
        selection = app.reply.Interrupted(inputs, final, True)
        _, proper = build(inputs.items, selection=selection)
        _, fresh = app.reply.build(inputs.items, "a" * 32, selection=selection, progress={})
        _, public, _ = project(inputs, final, True, at=[1, 4])
        self.assertEqual(len(public["questions"]), 1)
        self.assertEqual(len(public["questions"][0]["events"]), 4)
        self.assertNotEqual(public["questions"][0]["token"], proper["questions"][0]["token"])
        for other in (public, project(inputs, final)[1], project(inputs, stop)[1], build(inputs.items)[1], fresh):
            with self.assertRaisesRegex(ValueError, "REPLY_PAPER"):
                build(inputs.items, selection=selection, responses=[sheet(other, {})])

    def test_desk_rescue_reply_does_not_count_unsupported_promises_as_new_evidence(self):
        inputs, _, final = stopped(self.desk_case())
        selection = app.reply.Interrupted(inputs, final, True)
        _, public = build(inputs.items, selection=selection)
        hasty = sheet(public, {1: [("rolled_back", 4), ("not_settled", 3)],
                               2: [("rolled_back", 4), ("retry", 5), ("settled", 5)]})
        guarded = sheet(public, {2: [("rolled_back", 5)]})
        result, _ = build(inputs.items, selection=selection, responses=[hasty, guarded])
        a, b = result["received"]
        self.assertEqual(a["flagged"], [1, 2])
        self.assertEqual([f["status"] for f in a["findings"][1]], ["WRONG_STEP", "UNKNOWN", "NO_AUTHORITY"])
        self.assertEqual(b["flagged"], [])
        self.assertEqual(b["counts"]["supported"], 1)
        self.assertEqual(result["comparison"]["cleared_flags"], [1, 2])
        self.assertTrue(result["review"])
        for change, reason in ((lambda a: a.reverse(), "REPLY_ORDER"), (lambda a: a.pop(), "REPLY_MISSING"),
                               (lambda a: a.append(a[-1]), "REPLY_EXTRA")):
            bad = deepcopy(guarded)
            change(bad["answers"])
            with self.assertRaisesRegex(ValueError, reason):
                build(inputs.items, selection=selection, responses=[bad])

    def test_desk_rescue_reply_distinguishes_no_step_empty_receipts_and_an_unavailable_transaction(self):
        case = self.desk_case()
        doc = desk.begin(case, 6, "both")
        inputs = single(case, doc)
        stop = cut(inputs, sequence(doc, "by-evidence"), 0)
        report, paper, private = project(inputs, stop)
        self.assertIsNone(paper)
        self.assertEqual(private["notes"][0]["drafts"], [])
        self.assertTrue(report["review"])
        after, public, checked = project(inputs, rescue.take_over(inputs, stop), True)
        row, = after["rows"]
        self.assertEqual(row["route"]["status"], "HOLD")
        self.assertEqual(row["route"]["shared"], 0)
        self.assertEqual([q["events"][-1]["outcome"] for q in public["questions"]], ["state_unavailable", "hold"])
        for words in checked["notes"][0]["drafts"]:
            self.assertNotIn("回执", words["text"][0])
            self.assertIn("未能取得交易状态", words["text"][0])

    def test_desk_rescue_reply_blocks_crossed_handoffs_while_showing_every_reply_to_a_missing_file(self):
        case = self.desk_case()
        start = desk.begin(case, 5, "ticket")
        waiting = desk.deliver(case, start, 4)
        good = desk.deliver(case, waiting, 5)
        repeated = desk.deliver(case, waiting, 4)
        declined = desk.deliver(case, waiting, "declined")
        other = desk.begin(case, 4, "both")
        source, items = verified(case, waiting, repeated, declined, good, other, good)
        inputs = rescue.Inputs(items, source)
        pairs = []
        answer = client(GOOD)

        def collect(question):
            actual = answer(question)
            pairs.append((question, actual))
            return actual

        with self.assertRaisesRegex(ValueError, "RESCUE_ALREADY_COMPLETE"):
            rescue.replay(inputs, NONCE, None, collect, {})
        end = len(pairs) - len(sequence(other)) - 2
        saved = cut(inputs, pairs, end, nonce=NONCE)
        self.assertEqual(saved["pending"]["slots"], [4, 6])
        before = project(inputs, saved)[0]
        self.assertTrue(all(not link["new"] for link in before["rows"][0]["supplements"]))
        after, public, _ = project(inputs, rescue.take_over(inputs, saved), True)
        missing, copy, refusal, match, untouched = after["rows"]
        self.assertEqual((missing["route"]["reason"], len(missing["points"])), ("NO_RECORDED_ANSWER", 1))
        links = {link["delivery"]: link for link in missing["supplements"]}
        self.assertEqual(set(links), {"copy", "declined", "match"})
        self.assertEqual(links["match"]["slots"], [4, 6])
        self.assertEqual(links["match"]["new"], [{"claim": "rolled_back", "step": 5}])
        self.assertFalse(links["copy"]["new"] or links["declined"]["new"])
        self.assertEqual(untouched["route"]["status"], "NOT_REACHED")
        self.assertFalse(untouched["points"])
        self.assertEqual(len(public["questions"]), 2)
        self.assertEqual(match["route"]["shared"], 3)
        with self.assertRaisesRegex(ValueError, "REPLY_POSITION"):
            project(inputs, saved, at=[5, 1])
        self.assertEqual(project(inputs, saved, at=[6, 3])[1]["questions"][0]["events"][-1]["count"], 0)

    def test_desk_rescue_reply_single_probes_and_blocked_retries_open_no_new_turn(self):
        case = self.desk_case()
        for rule in ("by-evidence", desk_coach.MEMORY):
            inputs, pairs, lab = exercise(case, rule)
            stop = cut(inputs, pairs, len(pairs) - 1, nonce=NONCE, lab=lab)
            reviewed = rescue.take_over(inputs, stop)
            original, questions, _ = project(inputs, reviewed)
            after, public, _ = project(inputs, reviewed, True)
            if rule == "by-evidence":
                self.assertEqual(stop["pending"]["stage"], "single")
                self.assertIsNone(public)
                self.assertEqual(after["counts"]["questions"], 0)
                self.assertEqual(after["counts"]["steps"], original["counts"]["steps"])
            else:
                stopped_rows = [r for r in after["rows"] if r["route"]["status"] == "BLOCKED"]
                self.assertEqual([r["slots"] for r in stopped_rows], [[2, 4], [3]])
                for row in stopped_rows:
                    self.assertEqual(row["route"]["stopped"]["actor"], "program")
                    self.assertEqual(row["route"]["stopped"]["action"], "retry")
                    self.assertTrue(all(p["event"]["action"] != "retry" for p in row["points"]))
            self.assertFalse(any(k in canonical(questions) for k in
                                 (b"rescue", b"actor", b"source_step", b"slots", b"prompt_sha256", b"session")))
            self.assertEqual(len(questions["questions"]), original["counts"]["questions"])

    def test_desk_rescue_reply_stream_rejects_trailing_data_and_does_not_release_the_next_question_early(self):
        inputs, _, final = stopped(self.desk_case())
        base, public, _ = project(inputs, final, True)
        picks = sheet(public, {2: [("rolled_back", 5)]})
        a, b = map(frame, picks["answers"])
        source = app.Source([], inputs.items, lambda: None)
        for raw, why in ((a, "CHECK_REPLY_LINE"), (a + b + b, "EXTRA_REPLY"), (b + a, "REPLY_ORDER")):
            received = BytesIO()
            with self.assertRaisesRegex(ValueError, why):
                app.exchange((BytesIO(raw), received), source, base, public, {})
            if why == "REPLY_ORDER":
                one, = received.getvalue().splitlines()
                self.assertEqual(strict(one)["prompt"], public["questions"][0])
        self.assertEqual(app.exchange((BytesIO(a + b), BytesIO()), source, base, public, {}), [picks])

    def test_desk_rescue_reply_moved_directories_require_verified_sources_and_preserve_the_blank_turn(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        root = board.folder.parent
        stop, review = root / "before", root / "after"
        steps = trial.run(board.doc, rule=GOOD)["steps"]
        interrupted, _ = stream(self, 3, b"".join(map(action_frame, steps[:3])),
                                "desk-retest", board.path, board.pin, "--case", *board.pair,
                                "--out", root / "full.json", "--on-disconnect", stop)
        before = interrupted["interruption"]
        early = ["desk-reply", "--rescue", stop, before["report_sha256"]]
        self.assertEqual(call(self, 3, *early, "--reviewer")["reason"], "REPLY_NO_REVIEWER")
        self.assertEqual(call(self, 3, *early, "--program", 1)["reason"], "REPLY_PROGRAM")
        fresh = call(self, 2, *cli(before["take_over"]), "--out", review)
        frozen = hashes(review)
        with patch.object(host.sdk, "dispatch", side_effect=AssertionError("SDK called")):
            base = call(self, 2, "desk-reply", "--rescue", review, fresh["report_sha256"], "--reviewer",
                        "--out", root / "exercise")
            self.assertEqual(base["report"]["counts"]["questions"], 2)
            paper = strict(Path(base["questions"]).read_bytes())
            answer = sheet(paper, {2: [("rolled_back", 5)]})
            path = root / "claims.json"
            path.write_bytes(canonical(answer))
            result = call(self, 2, *attach(base), "--answers", path, digest(answer), "--out", root / "answered")
            self.assertFalse(result["report"]["received"][0]["flagged"])
            moved = root / "新目录"
            copytree(result["folder"], moved)
            cmd = ["desk-reply", "--check", moved, result["report_sha256"]]
            clean = hashes(moved)
            self.assertEqual(call(self, 2, *cmd)["report"], result["report"])
            self.assertEqual(hashes(moved), clean)
            for name in ("index.html", "rescue.json", "handoff-01.json", "answers-1.json", "questions.json"):
                f = moved / name
                original = f.read_bytes()
                f.write_bytes(original + b" ")
                refused = call(self, 3, *cmd)
                self.assertEqual((refused["status"], refused["file"]), ("REPLY_STOPPED", name))
                f.write_bytes(original)
            self.assertEqual(hashes(moved), clean)
            received = root / "incoming"
            copytree(review, received)
            for name in ("report.json", "handoff-01.json", "index.html"):
                f = received / name
                original = f.read_bytes()
                f.write_bytes(original + b" ")
                refused = call(self, 3, "desk-reply", "--rescue", received, fresh["report_sha256"],
                               "--out", root / "invalid")
                self.assertEqual(refused["file"], name)
                self.assertFalse((root / "invalid").exists())
                f.write_bytes(original)
            self.assertIn("原程序第 4 步未答", terminal(self, *cmd, expected=2))
        self.assertEqual(hashes(review), frozen)
