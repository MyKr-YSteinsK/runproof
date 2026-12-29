"""Reconcile complete live handoffs using the existing synthetic six-request fixture."""
from copy import deepcopy
import shlex
from unittest.mock import patch

from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_walk_checks import call
from demo import refund_desk_handoff as handoff, refund_desk_review as batch
from integrations.openjiuwen.inquiry import desk_review as review, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def compare(case, *docs):
    return review.compare([review.Checked(digest(doc), case.row(doc["route"]["turn"])["request"], doc)
                           for doc in docs])


class DeskReviewChecks:
    def test_desk_review_retains_conflicting_answers_and_only_resumes_unanswered_paths(self):
        board = self.waiting_desk()
        out = board.folder.parent / "received seven"
        with patch.object(handoff, "rebuild", wraps=handoff.rebuild) as rebuild, \
                patch.object(desk, "verify", wraps=desk.verify) as verify:
            saved = call(self, 2, "desk-review", "--example-case", *board.pair, "--out", out)
        self.assertEqual((rebuild.call_count, verify.call_count), (1, 7))
        report = saved["report"]
        self.assertEqual(report["counts"], {"cases": 1, "copies": 1, "files": 7, "histories": 6,
                         "openings": 2, "requests": 1, "reused_nonces": 0, "earlier": 3, "ends": 3,
                         "differences": 1, "needs_review": 2})
        self.assertFalse(report["issuer_verified"] or report["scope_complete"] or report["latest_verified"])
        self.assertEqual(report["entries"][6]["copy_of"], 2)
        paths = [report["paths"][e["path"]] for e in report["entries"]]
        self.assertEqual(paths[1]["result"]["decision"], "rolled_back")
        self.assertEqual(paths[2]["answers"][0]["answer"], "declined")
        self.assertEqual(paths[5]["excluded"], 1)
        self.assertEqual(paths[5]["waiting"]["to"], "initiator")
        self.assertEqual(paths[0]["waiting"]["reference"], paths[4]["waiting"]["reference"])
        self.assertNotEqual(paths[0]["opening"], paths[4]["opening"])
        diff, = report["differences"]
        self.assertEqual((diff["step"], diff["to"], diff["question"]), (1, "initiator", paths[0]["waiting"]["question"]))
        self.assertEqual(len(diff["alternatives"]), 2)
        self.assertEqual(saved["new_refund_attempts"], 0)
        checked = call(self, 2, *cli(saved["check"]), "--select", 6)
        self.assertEqual(checked["report"], report)
        self.assertEqual(checked["selected"]["slot"], 6)
        self.assertEqual(cli(checked["selected"]["resume"])[:2], ["desk", "--handoff"])
        self.assertEqual(cli(checked["selected"]["verify"])[2], report["entries"][5]["handoff_sha256"])
        expected = {1: [2, 3, 4, 7], 4: [2, 7], 5: [6]}
        for i in [1, 2, 3, 4, 5, 7]:
            choice = batch.view.selected(report, i, (out / batch.name(i), report["entries"][i - 1]["handoff_sha256"]))
            self.assertNotIn("resume", choice)
            self.assertEqual(choice["answered_in"], expected.get(i, []))
        self.assertEqual(strict((out / "review.json").read_bytes()), report)
        for file in ("index.html", "english.html"):
            page = (out / file).read_text("utf-8")
            self.assertNotIn("<script", page)
            self.assertNotIn(str(out), page)
            self.assertIn(diff["prompt_sha256"], page)

    def test_desk_review_preserves_apostrophes_in_the_receiving_folder(self):
        relative = ".local/O’Brien's ‘handoff’ [7] ‚a‛"
        path = batch.recovery.setup.ROOT / relative
        self.assertEqual(batch.recovery.argument(path, powershell=True),
                         "'.local/O’’Brien''s ‘‘handoff’’ [7] ‚‚a‛‛'")
        self.assertEqual(shlex.split(batch.recovery.argument(path, powershell=False)), [relative])

    def test_desk_review_keeps_a_strict_prefix_separate_from_a_real_second_answer(self):
        case = self.desk_case()
        first = desk.begin(case, 5, "none")
        step = desk.deliver(case, first, 5)
        done = desk.deliver(case, step, 5)
        later = desk.deliver(case, step, "unavailable")
        early = desk.deliver(case, first, "declined")
        clean = compare(case, first, done, step)
        self.assertFalse(clean["review"])
        self.assertEqual(clean["counts"]["earlier"], 2)
        self.assertEqual(clean["history_sha256"], compare(case, done, first, done, step)["history_sha256"])
        actual = compare(case, done, later, early, step, first)
        self.assertEqual([(d["step"], d["to"]) for d in actual["differences"]],
                         [(1, "initiator"), (2, "operator")])
        self.assertEqual(actual["counts"]["needs_review"], 2)
        self.assertNotEqual(actual["history_sha256"], clean["history_sha256"])
        swapped = compare(case, early, first, step, done, later, done)
        self.assertEqual(swapped["history_sha256"], actual["history_sha256"])

    def test_desk_review_never_votes_away_a_corrected_mismatch_or_counts_a_new_engine_as_a_reply(self):
        case = self.desk_case()
        first = desk.begin(case, 2, "ticket")
        clean = desk.deliver(case, first, 2)
        earlier = desk.deliver(case, first, 1)
        fixed = desk.deliver(case, earlier, 2)
        self.assertEqual(clean["result"]["decision"], fixed["result"]["decision"])
        self.assertTrue(fixed["result"]["review"])
        # A recorded engine choice is replayable data, not proof of a new SDK execution.
        other = desk.replay(case, {**clean["route"], "engines": ["python", "openjiuwen"]})
        matched = compare(case, other, clean)
        self.assertEqual(matched["counts"]["histories"], 1)
        self.assertEqual(matched["counts"]["copies"], 0)
        self.assertGreater(matched["entries"][0]["recorded_sdk_calls"], 0)
        self.assertEqual(matched["entries"][1]["recorded_sdk_calls"], 0)
        result = compare(case, other, earlier, clean, clean, clean, fixed)
        self.assertTrue(result["review"])
        self.assertEqual(result["counts"]["needs_review"], 1)
        self.assertEqual(result["counts"]["differences"], 1)
        self.assertEqual(result["counts"]["copies"], 2)
        self.assertEqual(result["counts"]["ends"], 2)

    def test_desk_review_separates_a_reused_identifier_from_the_same_question(self):
        case = self.desk_case()
        common = desk.begin(case, 1, "both")
        other = desk.replay(case, {**common["route"], "turn": 2})
        report = compare(case, common, other)
        self.assertEqual([report["counts"][k] for k in ("openings", "requests", "reused_nonces", "differences")],
                         [2, 2, 1, 0])
        self.assertTrue(report["review"])
        self.assertTrue(all(p["reused_nonce"] for p in report["paths"].values()))

    def test_desk_review_checks_every_pin_before_rebuild_and_stops_on_a_forged_record(self):
        board, file, packet = self.packet()
        key = digest(packet)
        good = ("--entry", file, key)
        out = board.folder.parent / "not published"
        with patch.object(handoff, "rebuild", side_effect=AssertionError("no restoration yet")):
            last = call(self, 3, "desk-review", *good, "--entry", file, "0" * 64, "--out", out)
            self.assertEqual((last["slot"], last["reason"]), (2, "WRONG_TRANSFER"))
            self.assertNotIn("report", last)
            count = call(self, 3, "desk-review", *(good * (review.LIMIT + 1)))
            self.assertEqual(count["reason"], "REVIEW_COUNT")
            self.assertEqual(call(self, 3, "desk-review", "--entry", board.path, board.pin)["reason"],
                             "RECORD_NEEDS_CASE")
            for en, hint, small in (
                ([], "第 2 份交接的指纹不符", "这是一份单条进度"),
                (["--en"], "Handoff 2 does not match its digest", "This is a small record"),
            ):
                wrong = terminal(self, "desk-review", *good, "--entry", file, "0" * 64, *en)
                self.assertIn(hint, wrong)
                self.assertNotIn("desk --handoff", wrong)
                progress = terminal(self, "desk-review", "--entry", board.path, board.pin, *en)
                self.assertIn(small, progress)
                self.assertIn("desk-check", progress)
        bad = deepcopy(packet)
        bad["record"]["refund_attempts"] = 1
        bad["record_sha256"] = digest(bad["record"])
        altered = out.with_suffix(".json")
        altered.write_bytes(canonical(bad))
        failure = call(self, 3, "desk-review", *good, "--entry", altered, digest(bad), "--out", out)
        self.assertEqual((failure["slot"], failure["reason"]), (2, "DESK_MISMATCH"))
        self.assertNotIn("report", failure)
        self.assertFalse(out.exists())
        self.assertEqual(file.read_bytes(), canonical(packet))

    def test_desk_review_rejects_changed_pages_extra_files_and_stale_output(self):
        board, file, packet = self.packet()
        out = board.folder.parent / "sealed"
        saved = call(self, 2, "desk-review", "--entry", file, digest(packet), "--out", out)
        follow = cli(saved["check"])
        self.assertEqual(call(self, 3, *follow, "--select", 2)["reason"], "POSITION")
        self.assertEqual(call(self, 3, *follow, "--out", out.parent / "x")["reason"], "CHECK_READ_ONLY")
        self.assertEqual(call(self, 3, *follow[:-1], "3" * 64)["reason"], "WRONG_REVIEW")
        self.assertIn("saved review report does not match", terminal(self, *follow[:-1], "3" * 64, "--en"))
        view = out / "english.html"
        content = view.read_bytes()
        view.write_bytes(content.replace(b"Waiting", b"Settled"))
        self.assertNotEqual(view.read_bytes(), content)
        failed = call(self, 3, *follow)
        self.assertIn(failed["reason"], ("REVIEW_CHANGED", "FILE_SIZE"))
        self.assertNotIn("report", failed)
        view.write_bytes(content)
        (out / "extra.json").write_bytes(b"{}")
        self.assertEqual(call(self, 3, *follow)["reason"], "UNEXPECTED_FILE")
        self.assertEqual(call(self, 3, "desk-review", "--entry", file, digest(packet), "--out", out)["reason"],
                         "OUTPUT_EXISTS")
        self.assertEqual(file.read_bytes(), canonical(packet))

    def test_desk_review_preflights_the_page_and_rechecks_every_original_before_returning(self):
        board, file, packet = self.packet()
        out = board.folder.parent / "drift"
        with patch.object(batch.view, "style", side_effect=ValueError("REVIEW_STYLE")):
            self.assertEqual(call(self, 3, "desk-review", "--new", "--out", out)["reason"], "REVIEW_STYLE")
        self.assertFalse(out.exists())
        original = handoff.rebuild

        def changed(*args):
            case, recheck = original(*args)
            def alter():
                recheck()
                file.write_bytes(b"{}")
            return case, alter

        with patch.object(handoff, "rebuild", side_effect=changed):
            stopped = call(self, 3, "desk-review", "--entry", file, digest(packet), "--out", out)
        self.assertEqual((stopped["reason"], stopped["slot"]), ("TRANSFER_CHANGED", 1))
        self.assertNotIn("report", stopped)
        self.assertFalse(out.exists())

    def test_desk_review_interrupted_publication_only_suggests_a_read_only_check(self):
        board, file, packet = self.packet()
        out = board.folder.parent / "unfinished"
        real = batch.io.write_new
        def break_page(target, content):
            if target == out / "english.html":
                raise OSError("interrupted")
            real(target, content)
        with patch.object(batch.io, "write_new", side_effect=break_page):
            result = call(self, 3, "desk-review", "--entry", file, digest(packet), "--out", out)
        self.assertEqual(result["next"], "CHECK_LAST_SAVE")
        self.assertNotIn("report", result)
        self.assertFalse((out / "review.json").exists())
        self.assertEqual((out / "handoff-01.json").read_bytes(), file.read_bytes())
        args = cli(result["inspect"])
        self.assertEqual(args[:2], ["desk-review", "--check"])
        self.assertNotIn("report", call(self, 3, *args))
