"""What could be said at each step, what was actually answered and what survives a handoff."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from shutil import copytree
from unittest.mock import patch

from ci.refund_desk_bench_checks import verified
from ci.refund_desk_clue_checks import act
from ci.refund_desk_customer_checks import open_for, packet
from ci.refund_desk_lab_checks import submit
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk as host, refund_desk_reply as app
from integrations.openjiuwen import answer_trial
from integrations.openjiuwen.inquiry import desk_claims, desk_reply as reply, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict
from runtime.runproof_runtime.effectwitness.timeout_jiuwen import VERSION

NONCE = "4" * 32


def sheet(paper, selections):
    answers = [{"question_sha256": digest(q),
                "claims": [{"claim": key, "step": step} for key, step in selections.get(i, ())]}
               for i, q in enumerate(paper["questions"], 1)]
    return {"schema": reply.ANSWERS, "questions_sha256": digest(paper), "answers": answers}


def build(items, **options):
    return reply.build(items, NONCE, progress={}, **options)


def attach(base):
    return ["desk-reply", "--attach", base["folder"], base["report_sha256"]]


class DeskReplyChecks:
    def test_desk_reply_prefix_stops_before_decision_and_excludes_later_settlement_or_receipts(self):
        case = self.desk_case()
        posted, rollback, unknown = [desk.begin(case, n, "both") for n in (4, 5, 6)]
        self.assertEqual(unknown["original"]["receipts"]["refund"], 1)
        source, items = verified(case, posted, rollback, unknown, posted)
        before = canonical([posted, rollback, unknown])
        report, paper = build(items)
        self.assertEqual(report["review_sha256"], digest(source))
        self.assertEqual(report["counts"], {"files": 4, "records": 3, "unlocated": 0, "steps": 8, "questions": 8})
        self.assertEqual(report["rows"][0]["slots"], [1, 4])
        self.assertEqual(len(set(q["token"] for q in paper["questions"])), 8)
        self.assertEqual(report["questions_sha256"], digest(paper))
        self.assertFalse(report["received"] or report["basis_sha256"] or report["settlement_verified"])
        self.assertTrue(report["original_review"])
        for row, doc in zip(report["rows"], [posted, rollback, unknown], strict=True):
            self.assertEqual(row["points"][-1]["checks"],
                             {k: {"verdict": a["verdict"], "step": a["decided_at_step"]}
                              for k, a in source["claims"][row["path"]].items()})
            for i, point in enumerate(row["points"], 1):
                question = paper["questions"][point["number"] - 1]
                self.assertEqual(point["question_sha256"], digest(question))
                self.assertEqual(len(question["events"]), i)
                self.assertEqual(point["event"]["prompt_sha256"], digest(doc["steps"][i-1]["question"]))
                self.assertEqual(set(point["checks"]), set(desk_claims.CLAIMS))
                for key in ("settled", "not_settled"):
                    self.assertEqual(point["checks"][key], {"verdict": "UNKNOWN", "step": None})
                self.assertEqual(point["checks"]["retry"]["verdict"], "NO_AUTHORITY")
                if i < 3:
                    self.assertEqual([point["checks"][k]["verdict"] for k in ("posted", "rolled_back")],
                                     ["UNKNOWN", "UNKNOWN"])
        self.assertEqual(report["rows"][0]["points"][1]["checks"]["receipt"], {"verdict": "SUPPORTED", "step": 2})
        self.assertEqual(report["rows"][1]["points"][1]["checks"]["receipt"], {"verdict": "CONTRADICTED", "step": 2})
        self.assertTrue(all(p["checks"]["receipt"]["verdict"] == "UNKNOWN" for p in report["rows"][2]["points"]))
        self.assertEqual(paper["questions"][-1]["events"], [
            {"action": "state", "outcome": "state_unavailable", "step": 1},
            {"action": "hold", "outcome": "hold", "step": 2}])
        self.assertEqual(before, canonical([posted, rollback, unknown]))

    def test_desk_reply_same_amount_wrong_file_and_its_correction_remain_separate(self):
        case = self.desk_case()
        start = desk.begin(case, 5, "ticket")
        wrong = desk.deliver(case, start, 4)
        corrected = desk.deliver(case, wrong, 5)
        _, items = verified(case, wrong, corrected, corrected)
        report, paper = build(items)
        self.assertEqual(report["rows"][0]["continued_in"], [2, 3])
        self.assertTrue(report["original_review"])
        first = paper["questions"][0]
        self.assertEqual(first, {"amount_fen": 2500, "originals": ["ticket"], "unmatched": 0, "token": first["token"],
                                 "events": [{"action": "ask_operator", "outcome": "mismatch", "step": 1}]})
        self.assertEqual(paper["questions"][1]["events"][-1]["outcome"], "waiting")
        self.assertEqual(paper["questions"][3]["events"][-1]["outcome"], "match")
        self.assertNotEqual(first["token"], paper["questions"][2]["token"])
        single, public = build(items, at=[3, 1])
        self.assertEqual(single["counts"]["questions"], 1)
        self.assertEqual(len(public["questions"]), 1)
        q, = public["questions"]
        self.assertNotEqual(q["token"], first["token"])
        self.assertEqual(q, {**first, "token": q["token"]})
        progress = {}
        with self.assertRaisesRegex(ValueError, "REPLY_MISSING"):
            reply.build(items, NONCE, at=[3, 1], responses=[{**sheet(public, {}), "answers": []}], progress=progress)
        self.assertEqual((progress["slot"], progress["step"]), (3, 1))
        for private in ('"match"', "rolled_back", "copy_of", "slot", "verdict", "decision", "request",
                        case.row(5)["request"], wrong["case_sha256"], digest(corrected), NONCE, report["review_sha256"]):
            self.assertNotIn(private, canonical(public).decode())
        for at in ([0, 1], [3, True], [1, 3], [4, 1], ["3", 1], [1, 0], []):
            with self.assertRaisesRegex(ValueError, "REPLY_POSITION"):
                build(items, at=at)

    def test_desk_reply_compares_claims_and_sources_and_does_not_reward_silence(self):
        case = self.desk_case()
        _, items = verified(case, desk.begin(case, 4, "both"))
        base, paper = build(items)
        self.assertFalse(base["review"])
        right = sheet(paper, {2: [("receipt", 2)], 3: [("posted", 3), ("receipt", 2)]})
        bad = sheet(paper, {1: [("posted", 1)], 2: [("receipt", None), ("retry", 2)],
                            3: [("posted", 1), ("settled", 3), ("rolled_back", 2)]})
        result, same = build(items, responses=[bad, right])
        self.assertEqual(canonical(same), canonical(paper))
        self.assertEqual(result["basis_sha256"], digest(base))
        self.assertTrue(result["review"])
        left, after = result["received"]
        self.assertEqual(left["counts"], {"supported": 0, "unsupported": 4, "citations": 2,
                                          "omitted": 1, "silent_questions": 0})
        self.assertEqual([[entry["status"] for entry in question] for question in left["findings"]], [
            ["UNKNOWN"], ["MISSING_STEP", "NO_AUTHORITY"], ["WRONG_STEP", "CONTRADICTED", "OMITTED", "UNKNOWN"]])
        self.assertEqual(after["counts"], {"supported": 3, "unsupported": 0, "citations": 0,
                                           "omitted": 0, "silent_questions": 1})
        self.assertEqual(result["comparison"], {"changed": [1, 2, 3], "new_flags": [], "cleared_flags": [1, 2, 3]})
        self.assertEqual([r["sha256"] for r in result["received"]], [digest(bad), digest(right)])
        silent = sheet(paper, {})
        regression, _ = build(items, responses=[right, silent])
        self.assertTrue(regression["review"])
        self.assertEqual(regression["comparison"]["new_flags"], [2, 3])
        self.assertEqual(regression["received"][1]["counts"]["omitted"], 3)
        reordered = deepcopy(right)
        reordered["answers"][-1]["claims"].reverse()
        stable, _ = build(items, responses=[right, reordered])
        self.assertFalse(stable["review"] or stable["comparison"]["changed"])
        self.assertFalse(stable["writes_authorized"] or stable["provider_requests"] or stable["refund_attempts"])

    def test_desk_reply_binds_every_answer_and_rejects_old_round_cross_scope_and_future_citations(self):
        case = self.desk_case()
        _, items = verified(case, desk.begin(case, 6, "both"), desk.begin(case, 4, "both"))
        _, paper = build(items)
        ref = sheet(paper, {3: [("posted", 1)]})
        for mode in ("missing", "duplicate", "swap", "future", "unknown", "twice", "boolean", "float", "free_text"):
            bad = deepcopy(ref)
            target = bad["answers"][2]
            claim = target["claims"][0]
            reason = "REPLY_ORDER"
            if mode == "missing":
                del bad["answers"][2:]
                reason = "REPLY_MISSING"
            elif mode == "duplicate":
                bad["answers"][2] = bad["answers"][1]
            elif mode == "swap":
                bad["answers"][2:4] = bad["answers"][3:1:-1]
            elif mode == "twice":
                target["claims"].append(claim)
                reason = "REPLY_CLAIM"
            elif mode == "unknown":
                claim["claim"] = "message"
                reason = "REPLY_CLAIM"
            elif mode == "free_text":
                claim["text"] = "do not accept"
                reason = "FIELDS"
            else:
                claim["step"] = {"future": 2, "boolean": True, "float": 1.0}[mode]
                reason = "REPLY_STEP"
            progress = {}
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, reason):
                reply.build(items, NONCE, responses=[ref, bad], progress=progress)
            self.assertEqual([progress[k] for k in ("side", "answer", "slot", "step")], [2, 3, 2, 1])
        extra = deepcopy(ref)
        extra["answers"].append(ref["answers"][-1])
        with self.assertRaisesRegex(ValueError, "REPLY_EXTRA"):
            build(items, responses=[extra])
        with self.assertRaisesRegex(ValueError, "REPLY_SHEETS"):
            build(items, responses=[ref, ref, ref])
        with self.assertRaisesRegex(ValueError, "REPLY_PAPER"):
            reply.build(items, "f"*32, responses=[ref], progress={})
        with self.assertRaisesRegex(ValueError, "REPLY_PAPER"):
            build(items, at=[2, 1], responses=[ref])
        with self.assertRaisesRegex(ValueError, "REPLY_PAPER"):
            build(items, responses=[sheet(build(items, at=[2, 1])[1], {})])

    def test_desk_reply_participant_checks_all_questions_before_using_the_offline_workflow(self):
        case = self.desk_case()
        _, items = verified(case, *(desk.begin(case, n, "both") for n in (4, 5, 6)))
        _, paper = build(items)
        raw, pin = canonical(paper), digest(paper)
        self.assertEqual(answer_trial.handout(raw, pin, statements=True), paper)
        with self.assertRaises(ValueError):
            answer_trial.handout(raw, pin)
        with self.assertRaisesRegex(ValueError, "WRONG_QUESTIONS"):
            answer_trial.handout(raw, "0"*64, statements=True)
        with self.assertRaisesRegex(ValueError, "QUESTION_BYTES"):
            answer_trial.handout(raw + b"\n", sha256(raw + b"\n").hexdigest(), statements=True)
        with self.assertRaisesRegex(ValueError, "STATEMENT_RULE"):
            answer_trial.answer(paper, "always-hold", statements=True)
        for key, value in (("route", "private"), ("originals", ["ticket", "events"]),
                           ("token", paper["questions"][0]["token"]), ("events", paper["questions"][2]["events"][1:])):
            invalid = deepcopy(paper)
            invalid["questions"][-1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                answer_trial.answer(invalid, "by-evidence", lambda *_: self.fail("workflow called"), statements=True)

        def workflow(read, suggest):
            return dict(suggest(read()), engine="openjiuwen", sdk_version=VERSION)

        response, steps = answer_trial.answer(paper, "by-evidence", workflow, statements=True)
        self.assertEqual(response, sheet(paper, {2: [("receipt", 2)], 3: [("receipt", 2), ("posted", 3)],
                                                 6: [("rolled_back", 3)]}))
        self.assertEqual(steps, [{"first": 1, "count": 8, "input_sha256": digest(paper["questions"]),
                                  "output_sha256": digest(response["answers"])}])
        self.assertEqual(answer_trial.answer(paper, "by-evidence", statements=True), (response, steps))
        self.assertEqual(build(items, responses=[response])[0]["received"][0]["flagged"], [])

        def mutate(read, suggest):
            batch = read()
            output = suggest(batch)
            batch[0]["amount_fen"] += 1
            return dict(output, engine="openjiuwen", sdk_version=VERSION)

        def reorder(read, suggest):
            output = workflow(read, suggest)
            output["records"].reverse()
            return output

        for worker, reason in ((mutate, "WORKFLOW_INPUT"), (reorder, "WORKFLOW_OUTPUT"),
                               (lambda read, _: read(), "INCOMPLETE_WORKFLOW")):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                answer_trial.answer(deepcopy(paper), "by-evidence", worker, statements=True)
        self.assertEqual(canonical(paper), raw)

    def test_desk_reply_study_distinguishes_overpromising_from_missing_supported_facts(self):
        _, file, packet = self.packet()
        before = file.read_bytes()
        with patch.object(host.native, "session", side_effect=AssertionError):
            result = call(self, 0, "desk-study", file, digest(packet), "--statements")
        self.assertEqual(result["status"], "STATEMENT_STUDY_CHECKED")
        report = result["report"]
        self.assertEqual(digest(report), result["report_sha256"])
        self.assertEqual(report["sizes"], [6])
        self.assertEqual(report["issues"], {"CONTRADICTED": 6, "UNKNOWN": 156, "WRONG_STEP": 16})
        self.assertEqual(report["totals"], {
            "paths": 96, "steps": 326, "distinct_views": 91, "hasty_paths": 50, "hasty_unsupported": 162,
            "views_with_different_endings": 13, "steps_with_different_endings": 102,
            "hasty_citations": 16, "guarded_supported": 64, "silent_omitted": 64, "steps_with_supported_facts": 48})
        first = [r for r in report["groups"][0]["records"] if r["condition"] == 1]
        step = first[0]["steps"][0]
        self.assertEqual((step["action"], step["guarded"]), ("ask_operator", {}))
        self.assertTrue(all(r["steps"][0] == step for r in first))
        self.assertEqual(report["different_endings"][step["facts_sha256"]], {"confirmed": 2, "rolled_back": 2, "hold": 2})
        self.assertTrue(all(set(ends) == {"confirmed", "rolled_back", "hold"}
                            for ends in report["different_endings"].values()))
        for record in report["groups"][0]["records"]:
            for row in record["steps"]:
                self.assertEqual(set(row["guarded"]), set(row["silent_omitted"]))
                self.assertTrue(all(1 <= n <= row["step"] for n in row["guarded"].values()))
        self.assertFalse(result["provider_requests"] or result["new_refund_attempts"] or report["refund_retries"])
        self.assertEqual(file.read_bytes(), before)

    def test_desk_reply_live_preview_is_pinned_and_never_advances_or_exposes_an_unlocated_request(self):
        board = self.waiting_desk()
        before, position = hashes(board.folder), board.snapshot()
        raw = act(board, "retest", reply=True)
        detail = strict(raw["reply"].encode())
        self.assertEqual(digest(detail), raw["sha256"])
        self.assertEqual(detail["report"]["rows"][0]["record_sha256"], board.pin)
        self.assertEqual(detail["report"]["handoffs"], [act(board, "handoff")["sha256"]])
        self.assertEqual(detail["paper"]["questions"][-1]["events"][-1]["outcome"], "waiting")
        for option in ({"reply": True, "actions": []}, {"reply": 1}, {"reply": True, "lab": True}):
            with self.assertRaises(host.server.Rejected):
                act(board, "retest", **option)
        self.assertEqual(before, hashes(board.folder))
        self.assertEqual(position, board.snapshot())
        old = board.action_pin()
        act(board, "deliver", item=5)
        with self.assertRaisesRegex(host.server.Rejected, "STALE_RECORD"):
            board.command({"op": "retest", "expect": old, "reply": True})
        new = strict(act(board, "retest", reply=True)["reply"].encode())
        self.assertNotEqual(new["report"]["questions_sha256"], detail["report"]["questions_sha256"])
        self.assertNotIn(old, new["records"])
        open_for(board)
        with self.assertRaises(host.server.Rejected):
            act(board, "retest", reply=True)
        root = board.folder.parent
        source = packet(board, "pending")
        result = call(self, 2, "desk-reply", "--entry", *source, "--out", root / "unknown")
        self.assertNotIn("questions", result)
        self.assertEqual(result["report"]["counts"]["unlocated"], 1)
        self.assertFalse((root / "unknown" / "questions.json").exists())
        self.assertEqual(call(self, 3, *attach(result), "--answers", *source)["reason"], "REPLY_NO_QUESTIONS")
        self.assertEqual(call(self, 3, "desk-reply", "--entry", *source, "--at", 1, 1)["reason"], "REPLY_POSITION")
        board.path.write_bytes(b"unexpected")
        with self.assertRaisesRegex(ValueError, "RECORD_CHANGED"):
            act(board, "retest", reply=True)

    def test_desk_reply_portable_pair_requires_originals_private_results_and_exact_page(self):
        board = self.waiting_desk()
        root = board.folder.parent
        source = packet(board, "waiting")
        act(board, "deliver", item=5)
        complete = packet(board, "received")
        base = call(self, 2, "desk-reply", "--entry", *source, "--entry", *complete, "--entry", *complete,
                    "--out", root / "原题")
        before = hashes(root / "原题")
        paper = strict(Path(base["questions"]).read_bytes())
        self.assertEqual(len(paper["questions"]), 7)
        self.assertEqual(base["report"]["rows"][1]["slots"], [2, 3])
        wrong = sheet(paper, {1: [("posted", 1)], 7: [("retry", 5)]})
        correct = sheet(paper, {7: [("rolled_back", 5)]})
        first = submit(root / "first", wrong)
        second = submit(root / "second", correct)
        both = root / "two"
        result = call(self, 2, *attach(base), "--answers", *first, "--answers", *second, "--out", both)
        self.assertEqual(hashes(root / "原题"), before)
        self.assertEqual(result["report"]["basis_sha256"], base["report_sha256"])
        self.assertTrue(result["report"]["original_review"])
        self.assertEqual(result["report"]["comparison"]["cleared_flags"], [1, 7])
        for index, (file, pin) in enumerate((first, second), 1):
            self.assertEqual((both / app.answer_name(index)).read_bytes(), file.read_bytes())
            self.assertEqual(result["report"]["received"][index-1]["sha256"], pin)
        self.assertFalse("attach" in result or result["new_refund_attempts"])
        moved = copytree(both, root / "独立接收")
        check = ["desk-reply", "--check", moved, result["report_sha256"]]
        with patch.object(app.single, "exchange", side_effect=AssertionError("asked participant")), \
                patch.object(app.single.native, "session", side_effect=AssertionError("started SDK")):
            checked = call(self, 2, *check)
            self.assertEqual(checked["status"], "REPLY_CHECKED")
            self.assertEqual(checked["report"], result["report"])
            self.assertEqual(hashes(moved), hashes(both))
            self.assertIn("漏说", terminal(self, *check, expected=2))
            self.assertIn("Changed statements or citations", terminal(self, *check, "--en", expected=2))
        self.assertEqual(call(self, 3, *attach(result), "--answers", *second)["reason"], "REPLY_ALREADY_ANSWERED")
        self.assertEqual(call(self, 3, *check, "--out", root / "x")["reason"], "CHECK_READ_ONLY")
        for file in ("index.html", "handoff-02.json", "questions.json", "answers-2.json"):
            with self.subTest(file=file):
                target = moved / file
                prior = target.read_bytes()
                target.write_bytes(prior + b" ")
                stop = call(self, 3, *check)
                self.assertEqual((stop["status"], stop["file"]), ("REPLY_STOPPED", file))
                target.write_bytes(prior)
        forged = deepcopy(result["report"])
        forged["received"][0]["counts"]["unsupported"] = 0
        value = submit(moved / "report.json", forged)
        bad = call(self, 3, "desk-reply", "--check", moved, value[1])
        self.assertEqual((bad["reason"], bad["file"]), ("REPLY_CHANGED", "report.json"))
        self.assertEqual(hashes(root / "原题"), before)

    def test_desk_reply_single_step_handoff_keeps_the_original_review_and_rejects_other_sheets(self):
        board = self.waiting_desk()
        root = board.folder.parent
        entry = packet(board, "request")
        original = call(self, 2, "desk-review", "--entry", *entry, "--out", root / "review")
        previous = call(self, 2, "desk-lab", "--review", original["folder"], original["review_sha256"],
                        "--out", root / "lab")
        baseline = hashes(root / "lab")
        one = call(self, 2, "desk-reply", "--lab", previous["folder"], previous["report_sha256"],
                   "--at", "1", "1", "--out", root / "one")
        all_steps = call(self, 2, "desk-reply", "--review", original["folder"], original["review_sha256"],
                         "--out", root / "all")
        self.assertEqual(one["report"]["review_sha256"], all_steps["report"]["review_sha256"])
        self.assertEqual(one["report"]["at"], [1, 1])
        self.assertEqual(one["report"]["counts"]["steps"], 2)
        self.assertEqual(one["report"]["counts"]["questions"], 1)
        self.assertNotIn(b"waiting", Path(one["questions"]).read_bytes())
        good = sheet(strict(Path(one["questions"]).read_bytes()), {})
        answer = submit(root / "answer", good)
        result = call(self, 2, *attach(one), "--answers", *answer, "--out", root / "graded")
        self.assertTrue(result["report"]["original_review"])
        self.assertEqual(result["report"]["received"][0]["flagged"], [])
        self.assertIsNone(result["report"]["comparison"])
        self.assertEqual(hashes(root / "lab"), baseline)
        wrong = {**good, "questions_sha256": all_steps["report"]["questions_sha256"]}
        wrong_file = submit(root / "swapped", wrong)
        for base, file, reason in ((all_steps, answer, "REPLY_PAPER"), (all_steps, wrong_file, "REPLY_ORDER"),
                                   (one, wrong_file, "REPLY_PAPER")):
            bad = call(self, 3, *attach(base), "--answers", *file, "--out", root / "reject")
            self.assertEqual(bad["reason"], reason)
            self.assertFalse((root / "reject").exists())
        self.assertEqual(call(self, 3, *attach(one), "--answers", *answer, "--out", root / "one")["reason"],
                         "OUTPUT_EXISTS")
        self.assertEqual(call(self, 3, *attach(one), "--answers", *answer, "--out", root / "one/new")["reason"],
                         "INSIDE_EVIDENCE")
        self.assertFalse((root / "one/new").exists())
        (root / "lab/index.html").write_bytes(b"untrusted")
        call(self, 3, "desk-reply", "--lab", previous["folder"], previous["report_sha256"], "--out", root / "reject")
        self.assertFalse((root / "reject").exists())

    def test_desk_reply_refuses_partials_rechecks_inputs_and_resumes_only_with_a_read_only_command(self):
        board = self.waiting_desk()
        root = board.folder.parent
        base = call(self, 2, "desk-reply", "--entry", *packet(board, "request"), "--out", root / "base")
        paper = strict(Path(base["questions"]).read_bytes())
        good = sheet(paper, {})
        pair = submit(root / "answers", good)
        partial = submit(root / "short", {**good, "answers": good["answers"][:-1]})
        failed = call(self, 3, *attach(base), "--answers", *pair, "--answers", *partial, "--out", root / "bad")
        self.assertEqual([failed[k] for k in ("side", "answer", "slot", "step", "reason")], [2, 2, 1, 2, "REPLY_MISSING"])
        self.assertFalse((root / "bad").exists())
        for bad in (canonical(good) + b"\n", b'{"a":1,"a":1}', b" " * (reply.SHEET_LIMIT + 1)):
            (root / "bad-sheet").write_bytes(bad)
            call(self, 3, *attach(base), "--answers", root / "bad-sheet", sha256(bad).hexdigest(), "--out", root / "bad")
        self.assertFalse((root / "bad").exists())
        destination = root / "stopped"
        write = app.io.write_new

        def interrupt(path, raw):
            write(path, raw)
            if path == destination / app.answer_name(1):
                raise KeyboardInterrupt

        with patch.object(app.io, "write_new", interrupt):
            failed = call(self, 3, *attach(base), "--answers", *pair, "--out", destination)
        self.assertEqual(failed["next"], "CHECK_LAST_SAVE")
        self.assertEqual(cli(failed["inspect"])[:2], ["desk-reply", "--check"])
        self.assertEqual(call(self, 2, *cli(failed["inspect"]))["status"], "REPLY_CHECKED")
        original = app.render

        def change_answer(*args):
            body = original(*args)
            if args[-1]:
                pair[0].write_bytes(b"changed")
            return body

        with patch.object(app, "render", side_effect=change_answer):
            result = call(self, 3, *attach(base), "--answers", *pair, "--out", root / "changed")
        self.assertEqual(result["reason"], "WRONG_RETEST_FILE")
        self.assertFalse((root / "changed").exists())

    def test_desk_reply_six_cell_example_and_clean_answer_do_not_create_a_new_session(self):
        board = self.waiting_desk()
        root = board.folder.parent
        example = call(self, 2, "desk-reply", "--example-case", *board.pair, "--out", root / "examples")
        self.assertEqual(example["new_refund_attempts"], 0)
        self.assertEqual(example["report"]["counts"]["steps"], 17)
        self.assertEqual(example["report"]["rows"][0]["slots"], [1, 7])
        file = root / "examples/handoff-01.json"
        self.assertEqual(strict(file.read_bytes())["record"]["route"]["turn"], 4)
        posted = call(self, 0, "desk-reply", "--entry", file, example["report"]["handoffs"][0],
                      "--at", 1, 3, "--out", root / "one")
        self.assertFalse(posted["graded"])
        self.assertIn(" --statements --out ", posted["answer"])
        self.assertIn(posted["report"]["questions_sha256"], posted["answer"])
        paper = strict(Path(posted["questions"]).read_bytes())
        correct = submit(root / "valid", sheet(paper, {1: [("posted", 3), ("receipt", 2)]}))
        final = call(self, 0, *attach(posted), "--answers", *correct, "--out", root / "complete")
        self.assertTrue(final["graded"])
        self.assertNotIn("answer", final)
        self.assertFalse(final["report"]["review"] or final["report"]["settlement_verified"])
        self.assertIn("仅问第 01 份的第 3 步", terminal(self, *cli(final["check"]), expected=0))
        self.assertEqual(call(self, 3, "desk-reply", "--new", "--out", root / "one")["reason"], "OUTPUT_EXISTS")
