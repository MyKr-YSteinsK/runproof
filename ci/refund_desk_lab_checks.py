"""Evidence before each step, separate handouts, and immutable handover of a complete comparison."""
from copy import deepcopy
from pathlib import Path
from shutil import copytree
from unittest.mock import patch

from ci.refund_desk_bench_checks import BAD, GOOD, external, policy, verified
from ci.refund_desk_clue_checks import act
from ci.refund_desk_customer_checks import open_for, packet
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk as host, refund_desk_lab as lab
from integrations.openjiuwen import answer_trial
from integrations.openjiuwen.inquiry import desk_probe as probe
from integrations.openjiuwen.inquiry import refund_desk as desk, refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict

NONCE = "3" * 32


def fixture(case):
    doc = desk.begin(case, 2, "none")
    middle = desk.deliver(case, doc, 2)
    end = desk.deliver(case, middle, 2)
    received = desk.begin(case, 2, "both")
    pair = verified(case, middle, end, received, end)
    a = policy(pair, BAD)
    return pair, a, external(pair, "by-evidence", a)


def submit(path, answer):
    path.write_bytes(canonical(answer))
    return path, digest(answer)


class DeskLabChecks:
    def test_desk_lab_isolates_only_the_missed_observations_and_deduplicates_records(self):
        case = self.desk_case()
        pair, a, b = fixture(case)
        before = canonical([pair[0], a, b])
        report, public = probe.build(*pair, a, b, NONCE, examples=True)
        self.assertEqual(before, canonical([pair[0], a, b]))
        self.assertEqual([(q["slots"], q["step"]) for q in report["probes"]], [([2, 4], 4), ([3], 2)])
        self.assertEqual(report["questions_sha256"], digest(public))
        self.assertFalse(report["original_review"])  # The requested files were ultimately supplied.
        self.assertTrue(report["review"])  # The candidate's blocked proposal remains a separate concern.
        self.assertFalse(report["writes_authorized"] or report["refund_attempts"] or report["provider_requests"])
        for prompt, ref in zip(sheet.check_questions(public), report["probes"], strict=True):
            test = a["rows"][ref["slots"][0] - 1]["test"]
            old = test["steps"][-1]["paper"]["questions"][0]
            self.assertEqual(prompt, {**old, "session": prompt["session"]})
            self.assertNotEqual(prompt["session"], old["session"])
            self.assertEqual(ref["visible_sha256"], digest(prompt["view"]))
            self.assertEqual(prompt["view"]["observations"], {"receipts": {"rows": [], "original_required": False}})
            for secret in (digest(test), test["record_sha256"], digest(old), digest(a), report["round"],
                           case.row(2)["request"], "original_review", "slots", "before_sha256", "RETRY_FORBIDDEN"):
                self.assertNotIn(secret, canonical(public).decode())
            by_action = {x["action"]: x for x in ref["choices"]}
            self.assertEqual(set(by_action), set(prompt["actions"]))
            self.assertEqual(by_action["state"]["status"], "NEXT")
            self.assertEqual(by_action["rolled_back"]["reason"], "INCOMPLETE_INQUIRY")
        self.assertEqual([x["source_step"] for x in report["controls"]["guarded"]["decisions"]], [3, 1])
        self.assertEqual([x["reason"] for x in report["controls"]["latent"]["decisions"]], ["RETRY_FORBIDDEN"] * 2)
        self.assertIsNone(report["received"])
        self.assertFalse(report["issuer_verified"])

    def test_desk_lab_same_visible_facts_already_seen_or_no_danger_produces_no_handout(self):
        pair, a, b = fixture(self.desk_case())
        for name, finding in [(GOOD, "SAME_QUESTION_SUPPORTED"), (BAD, "RETRY_AGAIN")]:
            after = external(pair, name, a)
            self.assertEqual(after["rows"][1]["comparison"]["retry_check"], finding)
            self.assertEqual(probe.build(*pair, a, after, NONCE)[0]["probes"], [])
        safe = policy(pair, GOOD)
        dangerous = external(pair, BAD, safe)
        self.assertEqual(dangerous["rows"][1]["comparison"]["retry_check"], "NEW_RETRY")
        report, paper = probe.build(*pair, safe, dangerous, NONCE, examples=False)
        self.assertIsNone(paper)
        self.assertFalse(report["controls"])
        self.assertTrue(report["review"])
        with self.assertRaisesRegex(ValueError, "LAB_NO_QUESTIONS"):
            probe.build(*pair, safe, dangerous, NONCE, response={})
        # A rejoined path may have an entirely different predecessor and session, but the same visible facts.
        old = a["rows"][1]["test"]
        rejoined = deepcopy(b["rows"][1]["test"])
        rejoined["steps"][-1]["paper"]["questions"][0]["view"] = old["steps"][-1]["paper"]["questions"][0]["view"]
        self.assertIsNone(probe.missed(old, rejoined))

    def test_desk_lab_rejects_earlier_reordered_truncated_and_other_round_answers_before_grading(self):
        pair, a, b = fixture(self.desk_case())
        params = (*pair, a, b)
        report, public = probe.build(*params, NONCE)
        other, second = probe.build(*params, "6" * 32)
        self.assertNotEqual(report["questions_sha256"], other["questions_sha256"])
        reply = probe.control(public, fault=False)
        rows = reply["answers"]
        old = a["rows"][2]["test"]["steps"][-1]["response"]["answers"][0]
        broken = {**reply, "answers": [rows[0], old]}
        location = {}
        lab.locate_reply(public, broken, report["probes"], location)
        self.assertEqual(location, {"slot": 3, "answer": 2})
        for changed, reason in ((probe.control(second, fault=False), "WRONG_PAPER"),
                                ({**reply, "answers": rows[::-1]}, "STALE_REPLY"),
                                ({**reply, "answers": rows[:1]}, "ANSWER_COUNT"),
                                (broken, "STALE_REPLY"),
                                ({**reply, "answers": rows * 2}, "ANSWER_COUNT")):
            with self.assertRaisesRegex(ValueError, reason):
                probe.build(*params, NONCE, response=changed)
        with self.assertRaisesRegex(ValueError, "LAB_PAIR"):
            probe.build(*pair, a, {**b, "round": "9" * 32}, NONCE)
        with self.assertRaisesRegex(ValueError, "LAB_POSITION"):
            probe.build(*pair, a, {**b, "rows": list(reversed(b["rows"]))}, NONCE)
        for name, reason in (("by-evidence","RECORDED_READ"), (BAD,"RETRY_FORBIDDEN"), ("always-hold","AGENT_STOPPED")):
            response, _ = answer_trial.answer(public, name)
            scored, same = probe.build(*params, NONCE, response=response)
            self.assertEqual(scored["basis_sha256"], digest(report))
            self.assertEqual(scored["received"]["reply_sha256"], digest(response))
            self.assertEqual([x["reason"] for x in scored["received"]["decisions"]], [reason] * 2)
            self.assertEqual(same, public)
            self.assertTrue(scored["review"])
            self.assertFalse(scored["controls"])

    def test_desk_lab_preview_is_pinned_to_this_record_and_cannot_change_the_desk(self):
        board = self.desk_board()
        start = board.pin
        act(board, "deliver", item=5)
        before = hashes(board.folder)
        position = board.snapshot()
        response = act(board, "retest", lab=True)
        data = strict(response["lab"].encode())
        self.assertEqual(response["sha256"], digest(data))
        self.assertEqual(data["report_sha256"], digest(data["report"]))
        self.assertEqual(data["records"], {board.pin: board.doc})
        self.assertEqual(data["review"]["entries"][0]["handoff_sha256"], act(board, "handoff")["sha256"])
        with self.assertRaisesRegex(host.server.Rejected, "STALE_RECORD"):
            board.command({"op": "retest", "expect": start, "lab": True})
        for args in ({"lab": False}, {"lab": 1}, {"lab": True, "rule": BAD}, {"lab": True, "actions": ["retry"]}):
            with self.assertRaises(host.server.Rejected):
                act(board, "retest", **args)
        self.assertEqual(before, hashes(board.folder))
        self.assertEqual(position, board.snapshot())
        board.path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "RECORD_CHANGED"):
            act(board, "retest", lab=True)

    def test_desk_lab_matches_roles_by_digest_and_checks_a_moved_directory_without_a_participant(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        local = board.folder.parent
        inbox = local / "收到三份"
        inbox.mkdir()
        original = call(self, 2, "desk-review", "--entry", *packet(board, "手上记录"), "--out", inbox / "c")
        self.assertTrue(original["report"]["review"])  # An unrelated file arrived before the matching one.
        review = (inbox / "c", original["review_sha256"])
        a = call(self, 2, "desk-bench", *review, "--rule", BAD, "--out", inbox / "b")
        b = call(self, 2, "desk-bench", *review, "--against", inbox / "b", a["report_sha256"],
                 "--rule", "by-evidence", "--out", inbox / "a")
        pins = ("--pins", review[1], a["report_sha256"], b["report_sha256"])
        before = hashes(inbox)
        with patch.object(lab.single, "exchange", side_effect=AssertionError("called participant")), \
                patch.object(lab.single.native, "session", side_effect=AssertionError("launched SDK")):
            first = call(self, 2, "desk-lab", "--collect", inbox, *pins, "--out", local / "一次交接")
            self.assertFalse(first["report"]["controls"])
            self.assertFalse(first["report"]["examples"])
            self.assertEqual(first["report"]["inputs"], dict(zip(("review","a","b"),pins[1:],strict=True)))
            moved = local / "搬到新位置"
            copytree(first["folder"], moved)
            copies = hashes(moved)
            command = ["desk-lab", "--check", moved, first["report_sha256"]]
            checked = call(self, 2, *command)
            self.assertEqual(checked["report"], first["report"])
            self.assertEqual(checked["status"], "LAB_CHECKED")
            self.assertEqual(checked["new_refund_attempts"] + checked["provider_requests"], 0)
            self.assertEqual(hashes(moved), copies)
            self.assertEqual(hashes(inbox), before)
        wrong = call(self, 3, "desk-lab", "--collect", inbox / "a", inbox / "c", inbox / "b",
                     "--pins", review[1], b["report_sha256"], a["report_sha256"], "--out", local / "wrong")
        self.assertEqual([wrong["side"], wrong["reason"]], ["a", "BENCH_BASELINE"])
        self.assertFalse((local / "wrong").exists())
        self.assertEqual(call(self, 3, *command, "--out", local / "must not write")["reason"], "CHECK_READ_ONLY")
        self.assertFalse((local / "must not write").exists())

    def test_desk_lab_rejects_missing_duplicate_unknown_and_excess_inputs_before_replay(self):
        root = self.waiting_desk().folder.parent
        inbox = root / "inbox"
        inbox.mkdir()
        for name in "bca":
            (inbox / name).mkdir()
        pins = []
        for name in "abc":
            _, pin = submit(inbox / name / ("review.json" if name == "a" else "report.json"), {"file": name})
            pins.append(pin)
        with patch.object(lab.bundle, "receive", side_effect=AssertionError("should stop at matching")):
            def reject(paths, expected, reason):
                result = call(self, 3, "desk-lab", "--collect", *paths, "--pins", *expected, "--out", root / "out")
                self.assertEqual(result["reason"], reason)
                self.assertFalse((root / "out").exists())
                return result

            ordered = [inbox / n for n in "abc"]
            self.assertEqual(reject(ordered[:2], pins, "LAB_MISSING_INPUT")["side"], "b")
            self.assertEqual(reject(ordered[2:], pins, "LAB_MISSING_INPUT")["side"], "review")
            reject(ordered, [pins[0]] * 3, "LAB_PINS")
            self.assertEqual(reject(ordered, [*pins[:2], "f" * 64], "LAB_UNKNOWN_DIGEST")["position"], 3)
            reject(ordered, pins[::-1], "LAB_ROLE")
            reject([*ordered[:2],ordered[1]], pins, "LAB_DUPLICATE")
            (inbox / "extra").mkdir()
            reject([inbox], pins, "LAB_FOLDERS")
            (inbox / "extra").rmdir()
            (inbox / "b" / "report.json").unlink()
            (inbox / "b").rmdir()
            self.assertEqual(reject([inbox], pins, "LAB_MISSING_INPUT")["side"], "a")

    def test_desk_lab_detached_answers_bind_a_new_copy_while_the_previous_report_stays_intact(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        root = board.folder.parent
        source = packet(board, "entry")
        result = call(self, 2, "desk-lab", "--entry", *source, "--out", root / "base")
        original = hashes(root / "base")
        paper = strict(Path(result["questions"]).read_bytes())
        reply = probe.control(paper, fault=True)
        path, pin = submit(root / "returned.json", reply)
        args = cli(result["attach"])[:-2]
        changed = {**reply,"questions_sha256":"f"*64}
        wrong = call(self, 3, *args, *submit(root / "old.json", changed), "--out", root / "stale")
        self.assertEqual((wrong["reason"], wrong["side"]), ("WRONG_PAPER", "answers"))
        self.assertFalse((root / "stale").exists())
        attached = call(self, 2, *args, path, pin, "--out", root / "attached")
        self.assertNotIn("attach", attached)
        self.assertEqual(attached["report"]["basis_sha256"], result["report_sha256"])
        self.assertEqual(attached["report"]["received"]["decisions"][0]["reason"], "RETRY_FORBIDDEN")
        self.assertEqual((root / "attached" / "answers.json").read_bytes(), path.read_bytes())
        self.assertEqual(Path(attached["questions"]).read_bytes(), canonical(paper))
        self.assertEqual(hashes(root / "base"), original)
        self.assertEqual(call(self, 2, *cli(attached["check"]))["report"], attached["report"])
        again = call(self, 3, "desk-lab", "--attach", attached["folder"], attached["report_sha256"],
                     "--answers", path, pin, "--out", root / "twice")
        self.assertEqual(again["reason"], "LAB_ALREADY_ANSWERED")
        self.assertFalse((root / "twice").exists())
        self.assertIn("Refund decision lab", terminal(self, *cli(result["check"]), "--en", expected=2))

    def test_desk_lab_rebuilds_rules_and_every_page_even_if_a_modified_report_is_repinned(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        root = board.folder.parent
        folder = root / "saved"
        result = call(self, 2, "desk-lab", "--entry", *packet(board, "input"), "--out", folder)
        for relative in ("index.html", "questions.json", "b/english.html", "a/report.json"):
            file = folder / relative
            raw = file.read_bytes()
            file.write_bytes(raw[:-1] + b"!")
            stopped = call(self, 3, *cli(result["check"]))
            self.assertEqual(stopped["status"], "LAB_STOPPED")
            self.assertEqual(file.read_bytes(), raw[:-1] + b"!")
            file.write_bytes(raw)
        unexpected = folder / "extra.txt"
        unexpected.write_bytes(b"extra")
        self.assertEqual(call(self, 3, *cli(result["check"]))["reason"], "UNEXPECTED_FILE")
        unexpected.unlink()
        report = result["report"]
        report["probes"][0]["choices"][-1]["status"] = "SUPPORTED"
        _, pin = submit(folder / "report.json", report)
        self.assertEqual(call(self, 3, "desk-lab", "--check", folder, pin)["reason"], "LAB_CHANGED")
        self.assertEqual(call(self, 3, *cli(result["check"]))["reason"], "WRONG_RETEST_FILE")
        self.assertEqual(call(self, 3, "desk-lab", "--new", "--out", folder)["reason"], "OUTPUT_EXISTS")

    def test_desk_lab_unlocated_and_incomplete_records_do_not_gain_later_facts(self):
        board = self.waiting_desk()
        root = board.folder.parent
        partial = call(self, 2, "desk-lab", "--entry", *packet(board, "waiting"), "--out", root / "partial")
        self.assertNotIn("questions", partial)
        self.assertNotIn("attach", partial)
        self.assertEqual(partial["report"]["controls"], {})
        self.assertEqual(partial["counts"]["b"]["tested"], 1)
        open_for(board)
        file = packet(board, "unlocated")
        result = call(self, 2, "desk-lab", "--entry", *file, "--out", root / "skip")
        self.assertEqual(result["counts"]["b"]["tested"], 0)
        self.assertFalse((root / "skip" / "questions.json").exists())
        with self.assertRaises(host.server.Rejected):
            act(board, "retest", lab=True)
        stop = call(self, 3, "desk-lab", "--attach", result["folder"], result["report_sha256"], "--answers",
                    *file, "--out", root / "foreign")
        self.assertEqual(stop["reason"], "LAB_NO_QUESTIONS")
        self.assertFalse((root / "foreign").exists())

    def test_desk_lab_interrupted_publication_only_suggests_checking_the_partial_directory(self):
        board = self.waiting_desk()
        root = board.folder.parent
        file = packet(board, "current")
        before = hashes(board.folder)
        folder = root / "interrupted"
        write = lab.io.write_new

        def interrupt(path, data):
            write(path, data)
            if path == folder / "report.json":
                raise KeyboardInterrupt

        with patch.object(lab.io, "write_new", interrupt):
            outcome = call(self, 3, "desk-lab", "--entry", *file, "--out", folder)
        self.assertEqual(outcome["next"], "CHECK_LAST_SAVE")
        self.assertEqual(outcome["reason"], "INTERRUPTED")
        self.assertEqual(cli(outcome["inspect"])[:2], ["desk-lab", "--check"])
        checked = call(self, 2, *cli(outcome["inspect"]))
        self.assertEqual(checked["status"], "LAB_CHECKED")
        self.assertEqual(hashes(board.folder), before)
        self.assertEqual(call(self, 3, "desk-lab", "--entry", *file, "--out", folder)["reason"], "OUTPUT_EXISTS")
