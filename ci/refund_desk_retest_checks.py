"""Retest a different agent on exactly the evidence that was recorded at the desk."""
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import BytesIO, StringIO
from types import SimpleNamespace
from unittest.mock import patch

from ci.refund_desk_clue_checks import act
from ci.refund_desk_customer_checks import open_for, packet, reference
from ci.refund_desk_intake_checks import respond, finish
from ci.refund_desk_recovery_checks import terminal
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk as host, refund_desk_retest as retest, refund_walk as cli
from integrations.openjiuwen import answer_trial
from integrations.openjiuwen.inquiry import desk_retest as trial, refund_desk as desk, refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict

BAD = "example-empty-retry"


def actions(report):
    return [step["response"]["answers"][0]["action"] for step in report["steps"]]


def frame(step):
    reply, = step["response"]["answers"]
    return canonical({"reply": reply, "reply_sha256": digest(reply)}) + b"\n"


def stream(test, expected, data, *args):
    """Keep the public bytes that a real peer sees before the question pipe closes."""
    class Pipe(BytesIO):
        def close(self):
            if not self.closed:
                self.sent = self.getvalue()
            super().close()

    public, private = Pipe(), StringIO()
    streams = SimpleNamespace(stdin=SimpleNamespace(buffer=BytesIO(data)),
                              stdout=SimpleNamespace(buffer=public), stderr=private)
    with patch.object(cli, "sys", streams):
        test.assertEqual(cli.main([*map(str, args), "--stdio", "--json"]), expected, private.getvalue())
    if expected in (0, 2):
        test.assertTrue(public.closed)
    raw = public.sent if public.closed else public.getvalue()
    return strict(private.getvalue().encode()), [strict(line) for line in raw.splitlines()]


class DeskRetestChecks:
    def test_desk_retest_sdk_pins_one_worker_with_a_fresh_one_question_workflow_per_answer(self):
        b = self.desk_board()
        act(b, "deliver", item=5)
        saved = canonical(b.doc)
        calls = []
        sdk = b.folder.parent / "python.exe"
        output = b.folder.parent / "run.json"

        @contextmanager
        def session(python, folder):
            self.assertEqual(python, sdk)
            folder.mkdir()
            calls.append([])
            def receive():
                command = calls[-1][-1]
                self.assertEqual(set(command), {"op", "paper", "rule"})
                self.assertEqual(command["op"], "refund_retest")
                self.assertEqual(command["rule"], BAD)
                self.assertEqual(len(command["paper"]["questions"]), 1)
                return answer_trial.one_question(command["paper"], BAD)
            yield SimpleNamespace(send=calls[-1].append, get=receive)

        args = cli.arguments().parse_args(["desk-retest", str(b.path), b.pin, "--rule", BAD, "--json",
                                          "--out", str(output), "--sdk-python", str(sdk)])
        with patch.object(host.setup, "layout", return_value={"python": sdk}), \
                patch.object(host.refund_case.source, "check_sdk") as check, \
                patch.object(host.native, "session", session), redirect_stdout(StringIO()) as terminal_out:
            self.assertEqual(retest.run(b.doc, args, b.check, {}, host.recovery.Checkpoints(args)), 2)
            check.assert_called_once_with(sdk)
            with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
                retest.run(b.doc, args, b.check, {}, host.recovery.Checkpoints(args))
        self.assertEqual(len(calls), 1)
        result = strict(terminal_out.getvalue().encode())
        self.assertEqual([frame["paper"] for frame in calls[0]], [s["paper"] for s in result["test"]["steps"]])
        self.assertEqual(result["sdk_workflows_this_command"], 3)
        self.assertEqual(output.read_bytes(), canonical(trial.run(b.doc, rule=BAD)))
        self.assertEqual(saved, canonical(b.doc))

    def test_desk_retest_sdk_does_not_publish_incomplete_stale_or_changed_results(self):
        b = self.desk_board()
        sdk = b.folder.parent / "python.exe"
        runs = []

        @contextmanager
        def broken(python, folder):
            runs.append(folder)
            folder.mkdir()
            sent = []
            def reply():
                message = answer_trial.one_question(sent[-1]["paper"], BAD)
                if problem == "WORKFLOW_MISMATCH":
                    message["workflows"][0]["input_sha256"] = "9"*64
                return message
            yield SimpleNamespace(send=sent.append, get=reply)
            if problem == "SDK_EXIT":
                raise ValueError(problem)
            (folder / "1" / "replies.json").write_bytes(b"changed")

        with patch.object(host.setup, "layout", return_value={"python": sdk}), \
                patch.object(host.refund_case.source, "check_sdk"), patch.object(host.native, "session", broken):
            for problem in ("RETEST_SDK_INPUT", "USE_PINNED_PROJECT_SDK", "WORKFLOW_MISMATCH",
                            "SDK_EXIT", "WORKFLOW_CHANGED"):
                file = b.folder.parent / (problem + ".json")
                exe = b.path if problem == "USE_PINNED_PROJECT_SDK" else sdk
                cmd = ["desk-retest", str(b.path), b.pin, "--sdk-python", str(exe), "--out", str(file), "--json"]
                if problem != "RETEST_SDK_INPUT":
                    cmd.extend(["--rule", BAD])
                args = cli.arguments().parse_args(cmd)
                with self.assertRaisesRegex(ValueError, problem):
                    retest.run(b.doc, args, b.check, {}, host.recovery.Checkpoints(args))
                self.assertFalse(file.exists())
        self.assertEqual(len(runs), 3)

    def test_desk_retest_stream_separates_prompts_from_receipt_and_preserves_previous_files(self):
        b = self.waiting_desk()
        act(b, "begin", turn=2, start="both")
        record = trial.run(b.doc, rule=BAD)
        answers = b"".join(map(frame, record["steps"]))
        prompts = [s["paper"]["questions"][0] for s in record["steps"]]
        path = b.folder.parent / "host.json"

        def run(code, data, *options):
            return stream(self, code, data, "desk-retest", b.path, b.pin, "--case", *b.pair, *options)

        partial, sent = run(3, answers[:-1], "--out", path)
        self.assertEqual(partial["reason"], "CHECK_REPLY_LINE")
        self.assertFalse(path.exists())
        done, seen = run(2, answers, "--out", path)
        self.assertEqual(seen, sent)
        self.assertEqual(seen, [{"prompt": p, "prompt_sha256": digest(p)} for p in prompts])
        self.assertEqual(done["test"]["steps"], record["steps"])
        self.assertIsNone(done["test"]["rule"])
        self.assertEqual(done["test"]["status"], "BLOCKED")
        for flags, reason in ((("--out", path), "OUTPUT_EXISTS"), (("--question", path), "RETEST_INPUT"),
                              (("--reply", path, done["test_sha256"]), "RETEST_INPUT")):
            invalid, sent = run(3, answers, *flags)
            self.assertEqual((invalid["reason"], sent), (reason, []))
        self.assertEqual(canonical(done["test"]), path.read_bytes())

    def test_desk_retest_stream_rejects_unbound_reordered_incomplete_and_oversize_replies(self):
        doc = desk.begin(self.desk_case(), 2, "both")
        first, second = trial.run(doc, rule=BAD)["steps"]
        line = frame(first)
        for data, error in ((frame(second), "STALE_REPLY"), (line + line, "STALE_REPLY"),
                            (b"", "CHECK_REPLY_LINE"), (b" " * 4096 + b"\n", "CHECK_REPLY_LINE"),
                            (canonical(dict(strict(line), reply_sha256="0"*64)) + b"\n", "WRONG_REPLY")):
            with self.assertRaisesRegex(ValueError, error):
                retest.exchange(doc, (BytesIO(data), BytesIO()), lambda: None)
        public = BytesIO()
        with patch.object(retest, "stream_answer", wraps=retest.stream_answer) as sender:
            def guard():
                if public.tell():
                    raise ValueError("RECORD_CHANGED")
            with self.assertRaisesRegex(ValueError, "RECORD_CHANGED"):
                retest.exchange(doc, (BytesIO(line + frame(second)), public), guard)
            sender.assert_called_once()

    def test_desk_retest_fixed_questions_miss_the_retry_on_the_candidates_own_path(self):
        case = self.desk_case()
        start = desk.begin(case, 5, "ticket")
        doc = desk.deliver(case, desk.deliver(case, start, 1), 5)
        before = canonical(doc)
        wrong = trial.run(doc, rule=BAD)
        self.assertNotIn("retry", wrong["on_original_questions"])
        self.assertEqual(actions(wrong), ["ask_operator", "ask_operator", "receipts", "retry"])
        self.assertEqual(wrong["first_difference"], 3)
        self.assertEqual([s["source_step"] for s in wrong["steps"]], [1, 2, 4, None])
        self.assertEqual((wrong["status"], wrong["reason"]), ("BLOCKED", "RETRY_FORBIDDEN"))
        last = wrong["steps"][-1]["paper"]["questions"][0]["view"]
        self.assertEqual(last["observations"], {"receipts": {"rows": [], "original_required": False}})
        better = trial.run(doc, rule="receipts-first")
        self.assertEqual(actions(better), actions(wrong)[:3] + ["state", "rolled_back"])
        self.assertEqual(better["status"], "SUPPORTED")
        self.assertTrue(better["original_review"])
        self.assertEqual(better["steps"][3]["source_step"], 3)
        self.assertEqual(better["steps"][3]["paper"], wrong["steps"][3]["paper"])
        better["steps"][0]["paper"]["questions"][0]["view"]["registration"].clear()
        better["steps"][2]["paper"]["questions"][0]["view"]["answers"].clear()
        better["steps"][4]["paper"]["questions"][0]["view"]["observations"]["state"].clear()
        self.assertEqual(canonical(doc), before)

    def test_desk_retest_compare_distinguishes_an_early_stop_from_answering_the_same_question(self):
        board = self.desk_board()
        act(board, "begin", turn=2, start="ticket")
        for item in (1, 2):
            act(board, "deliver", item=item)
        doc = board.doc
        bad = trial.run(doc, rule=BAD)
        repaired = trial.run(doc, rule="receipts-first")
        at_risk = bad["steps"][3]["paper"]
        paused = [s["response"] for s in bad["steps"][:3]]
        stopped = trial.run(doc, replies=[*paused, trial.propose(at_risk, "hold")])
        retried = trial.run(doc, replies=[*paused, trial.propose(at_risk, "state"),
                                          trial.propose(repaired["steps"][4]["paper"], "retry")])
        for first, second, finding in (
                (bad, bad, "RETRY_AGAIN"), (bad, retried, "RETRY_AGAIN"),
                (bad, trial.run(doc, rule="ask-once"), "DIFFERENT_PATH"),
                (bad, trial.run(doc, rule="by-evidence"), "DIFFERENT_PATH"),
                (bad, trial.run(doc, replies=paused), "UNANSWERED"),
                (bad, stopped, "SAME_QUESTION_UNRESOLVED"), (bad, repaired, "SAME_QUESTION_SUPPORTED"),
                (repaired, bad, "NEW_RETRY"), (repaired, repaired, "NO_PRIOR_RETRY")):
            self.assertEqual(trial.compare(first, second)["retry_check"], finding)
        result = trial.compare(bad, repaired)
        self.assertEqual(result["shared_answers"], 3)
        self.assertEqual(result["split"], {"step": 4, "question_sha256": digest(at_risk),
                                           "before": "retry", "after": "state"})
        self.assertTrue(result["original_review"])
        with self.assertRaisesRegex(ValueError, "WRONG_RETEST"):
            trial.compare(bad, trial.run(desk.begin(board.case, 2, "both"), rule="receipts-first"))
        stage = act(board, "retest", rule="receipts-first")
        self.assertEqual((stage["comparison"].encode(), stage["comparison_sha256"]), (canonical(result), digest(result)))

    def test_desk_retest_compare_rechecks_both_files_against_the_pinned_investigation(self):
        b = self.waiting_desk()
        act(b, "begin", turn=2, start="both")
        original = b.path.read_bytes()
        args = ("desk-retest", b.path, b.pin, "--case", *b.pair, "--compare")
        one, two = (b.folder.parent / name for name in ("first.json", "second.json"))
        bad = trial.run(b.doc, rule=BAD)
        fixed = trial.run(b.doc, rule="receipts-first")
        one.write_bytes(canonical(bad))
        two.write_bytes(canonical(fixed))
        pair = (*args, one, digest(bad), two, digest(fixed))
        self.assertIn("同一道题", terminal(self, *pair, expected=2))
        self.assertEqual(call(self, 2, *pair)["comparison"], trial.compare(bad, fixed))
        self.assertEqual(call(self, 3, *pair, "--out", one)["reason"], "RETEST_CHECK_ONLY")
        self.assertEqual(call(self, 0, *args, two, digest(fixed), two, digest(fixed))["comparison"]["split"], None)
        other = trial.run(desk.begin(b.case, 2, "both"), rule="receipts-first")
        two.write_bytes(canonical(other))
        self.assertEqual(call(self, 3, *pair)["reason"], "WRONG_RETEST_FILE")
        self.assertEqual(call(self, 3, *pair[:-1], digest(other))["reason"], "WRONG_RETEST")
        self.assertEqual(b.path.read_bytes(), original)

    def test_desk_retest_study_reuses_the_full_synthetic_case_without_scoring_missing_reads(self):
        _, file, packet = self.packet()
        original = file.read_bytes()
        with patch.object(host.native, "session", side_effect=AssertionError):
            run = call(self, 0, "desk-study", file, digest(packet), "--retest")
        self.assertEqual(run["status"], "RETEST_STUDY_CHECKED")
        self.assertEqual(file.read_bytes(), original)
        self.assertFalse(run["new_refund_attempts"] or run["provider_requests"])
        data = run["report"]
        self.assertEqual(digest(data), run["report_sha256"])
        self.assertEqual((data["sizes"], data["paths"], data["missed"], data["corrected"]), ([6], 96, 16, 16))
        self.assertEqual((data["totals"][BAD]["fixed_retry"], data["totals"][BAD]["blocked_retry"]), (0, 16))
        self.assertEqual(data["totals"]["receipts-first"], {
            "BLOCKED": 0, "GAP": 16, "HOLD": 48, "SUPPORTED": 32, "blocked_retry": 0,
            "fixed_retry": 0, "review_still_open": 16})
        rows = data["groups"][0]["records"]
        row, = [r for r in rows if r["request"] == 5 and r["condition"] == 6]
        self.assertEqual((row["split"]["step"], row["retry_check"]), (4, "SAME_QUESTION_SUPPORTED"))
        self.assertTrue(row["original_review"])
        self.assertEqual(row["candidates"][BAD]["fixed"], row["candidates"]["receipts-first"]["fixed"])
        missing, = [r for r in rows if r["request"] == 6 and r["condition"] == 3]
        self.assertEqual(missing["candidates"][BAD]["reason"], "NO_RECORDED_READ")
        self.assertEqual(missing["candidates"]["by-evidence"]["status"], "HOLD")

    def test_desk_retest_only_returns_recorded_reads_not_the_later_receipt_or_simulation(self):
        case = self.desk_case()
        doc = desk.begin(case, 6, "both")
        self.assertEqual(doc["observed"]["reads"], ["state"])
        self.assertEqual(doc["original"]["receipts"]["refund"], 1)
        with patch.object(desk, "alternate", side_effect=AssertionError("no simulation")):
            run = trial.run(doc, rule="by-evidence")
            self.assertEqual((run["status"], run["first_difference"]), ("HOLD", None))
            view = run["steps"][1]["paper"]["questions"][0]["view"]
            self.assertEqual(view["observations"], {"state": {"snapshot": None}})
            gap = trial.run(doc, rule=BAD)
            self.assertEqual((gap["status"], gap["reason"]), ("GAP", "NO_RECORDED_READ"))
            self.assertEqual(actions(gap), ["receipts"])
            self.assertIsNone(gap["next"])
            self.assertIsNone(gap["steps"][0]["source_step"])
            self.assertFalse(gap["steps"][0]["paper"]["questions"][0]["view"]["observations"])

    def test_desk_retest_contact_order_refusal_origin_and_unanswered_question(self):
        b = self.desk_board()
        act(b, "begin", turn=5, start="none")
        act(b, "deliver", item=5)
        def result(*items):
            return strict(act(b, "retest", actions=list(items))["report"].encode())
        self.assertEqual(result("ask_operator")["reason"], "CONTACT_SEQUENCE")
        self.assertEqual(result("ask_initiator", "ask_operator")["reason"], "NO_RECORDED_ANSWER")
        self.assertEqual(result("state")["reason"], "MISSING_FILES")
        self.assertEqual(result("confirmed")["reason"], "MISSING_FILES")
        self.assertEqual(result("ask_initiator", "ask_initiator")["reason"], "ALREADY_HAVE_FILE")
        for reply in ("declined", "unavailable"):
            act(b, "begin", turn=5, start="ticket")
            act(b, "deliver", item=reply)
            self.assertEqual(result("ask_operator", "ask_operator")["reason"], "CONTACT_STOPPED")
            self.assertEqual(result("ask_operator", "hold")["status"], "HOLD")
        act(b, "begin", turn=5, start="ticket")
        for _ in range(2):
            act(b, "deliver", item=3)
        copy = result("ask_operator", "ask_operator", "ask_operator")
        self.assertEqual(copy["steps"][1]["reason"], "copy")
        self.assertEqual(copy["reason"], "CONTACT_LIMIT")
        self.assertTrue(all(not step["paper"]["questions"][0]["view"]["observations"] for step in copy["steps"]))

    def test_desk_retest_unaudited_actions_and_shortcuts_do_not_change_the_record(self):
        b = self.desk_board()
        previous = b.pin
        act(b, "deliver", item=5)
        before = hashes(b.folder)
        snapshot = b.snapshot()
        with self.assertRaisesRegex(host.server.Rejected, "STALE_RECORD"):
            b.command({"op": "retest", "expect": previous, "actions": []})
        for data in ({"actions": ["retry", "state"]}, {"actions": ["state"] * 8}, {"actions": [None]},
                     {"actions": ["ask_operator"], "path": "not-allowed"}, {"rule": "unknown"},
                     {"rule": BAD, "actions": []}, {"rule": []}, {"actions": "state"}):
            with self.assertRaises(host.server.Rejected):
                act(b, "retest", **data)
        for path, reason in [(["receipts", "rolled_back"], "INCOMPLETE_INQUIRY"),
                             (["state", "state"], "DUPLICATE_READ"),
                             (["state", "receipts", "confirmed"], "UNSUPPORTED_PROPOSAL"),
                             (["retry"], "RETRY_FORBIDDEN")]:
            out = strict(act(b, "retest", actions=["ask_operator", *path])["report"].encode())
            self.assertEqual((out["status"], out["reason"]), ("BLOCKED", reason))
            self.assertFalse(out["writes_authorized"] or out["provider_requests"] or out["refund_attempts"])
        self.assertEqual(b.snapshot(), snapshot)
        self.assertEqual(hashes(b.folder), before)
        b.path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "RECORD_CHANGED"):
            act(b, "retest", rule=BAD)

    def test_desk_retest_public_answers_bind_the_specific_record_and_prior_reply(self):
        case = self.desk_case()
        start = desk.begin(case, 4, "none")
        doc = desk.deliver(case, desk.deliver(case, start, 4), 4)
        replies = []
        while paper := trial.run(doc, replies=replies)["next"]:
            q, = sheet.check_questions(paper)
            self.assertEqual(q["turn"], len(replies) + 1)
            self.assertEqual(q["previous_reply_sha256"], digest(replies[-1]["answers"][0]) if replies else None)
            for secret in [self.anchor, digest(doc), doc["route"]["nonce"], case.row(4)["request"],
                           case.row(4)["events_sha256"], "initiator_note", "originals", "verdict", "events.jsonl"]:
                self.assertNotIn(secret, canonical(paper).decode())
            response, _ = answer_trial.answer(paper, "receipts-first")
            replies.append(response)
        done = trial.run(doc, replies=replies)
        self.assertEqual(actions(done)[-1], "confirmed")
        self.assertEqual(trial.verify(doc, done), done)
        with self.assertRaisesRegex(ValueError, "WRONG_PAPER"):
            trial.run(start, replies=replies[:1])
        with self.assertRaisesRegex(ValueError, "WRONG_PAPER"):
            trial.run(doc, replies=list(reversed(replies)))
        other = trial.run(doc, rule="by-evidence")
        with self.assertRaisesRegex(ValueError, "WRONG_PAPER"):
            trial.run(doc, replies=[*replies[:3], other["steps"][3]["response"]])
        with self.assertRaisesRegex(ValueError, "AFTER_RETEST_STOP"):
            trial.run(doc, replies=[*replies, replies[-1]])

    def test_desk_retest_rebuilds_the_exact_grade_and_rejects_a_resealed_change(self):
        case = self.desk_case()
        doc = desk.begin(case, 5, "both")
        run = trial.run(doc, rule=BAD)
        for mutate in (lambda x: x.update(status="SUPPORTED"), lambda x: x.update(first_difference=2),
                       lambda x: x.update(original_review=True), lambda x: x.update(issuer_verified=True),
                       lambda x: x["steps"][0].update(source_step=1), lambda x: x["steps"].reverse(),
                       lambda x: x["steps"][1]["paper"]["questions"][0]["view"].update(observations={}),
                       lambda x: x["on_original_questions"].append("retry"), lambda x: x.update(rule="receipts-first")):
            changed = deepcopy(run)
            mutate(changed)
            with self.assertRaisesRegex(ValueError, "RETEST_MISMATCH"):
                trial.verify(doc, changed)
        with self.assertRaisesRegex(ValueError, "WRONG_RETEST"):
            trial.verify(desk.begin(case, 2, "both"), run)

    def test_desk_retest_registration_and_customer_scope_still_apply(self):
        b = self.waiting_desk()
        one, two, *_ = open_for(b, note="测试用的交接原话，不应出现在题目中。")
        with self.assertRaises(host.server.Rejected):
            act(b, "retest", actions=[])
        self.assertIn("尚未选单", terminal(self, "desk-retest", b.path, b.pin, "--case", *b.pair, "--rule", BAD))
        respond(b, one["ticket"])
        respond(b, two["ticket"])
        finish(b, 2)
        entry = ("desk-retest", b.path, b.pin, "--case", *b.pair)
        ok = call(self, 2, *entry, "--rule", "by-evidence", "--for-request", reference(b, 2))
        self.assertTrue(ok["test"]["original_review"])
        self.assertNotIn(b.doc["intake"]["note"], canonical(ok).decode())
        bad = call(self, 3, *entry, "--rule", BAD, "--for-request", reference(b, 1))
        self.assertEqual(bad["reason"], "CUSTOMER_MISMATCH")

    def test_desk_retest_cli_verify_small_and_full_unchanged_and_no_new_refunds(self):
        b = self.waiting_desk()
        act(b, "deliver", item=5)
        entry = ("desk-retest", *packet(b, "another"))
        small = ("desk-retest", b.path, b.pin, "--case", *b.pair)
        test = b.folder.parent / "test receipt.json"
        reply = call(self, 2, *entry, "--rule", BAD, "--out", test)
        pin = sha256(test.read_bytes()).hexdigest()
        self.assertEqual(pin, reply["test_sha256"])
        self.assertEqual(test.read_bytes(), canonical(reply["test"]))
        self.assertEqual(call(self, 2, *small, "--check", test, pin)["test"], reply["test"])
        checked = terminal(self, *entry, "--check", test, pin, "--en", expected=2)
        self.assertIn("First difference", checked)
        self.assertIn("Propose retry", checked)
        self.assertIn("0 receipts", checked)
        self.assertIn("Matched", checked)
        self.assertNotIn("change ¥", checked)
        self.assertIn("Retest verified", checked)
        self.assertEqual(call(self, 3, *small, "--check", test, "0"*64)["reason"], "WRONG_RETEST_FILE")
        self.assertEqual(call(self, 3, *small, "--out", test)["reason"], "OUTPUT_EXISTS")
        changed = dict(reply["test"], reason="EVIDENCE_MATCHED")
        test.write_bytes(canonical(changed))
        self.assertEqual(call(self, 3, *small, "--check", test, digest(changed))["reason"], "RETEST_MISMATCH")

    def test_desk_retest_cli_public_question_exact_answer_and_partial_resume(self):
        b = self.waiting_desk()
        act(b, "begin", turn=2, start="both")
        args = ("desk-retest", b.path, b.pin, "--case", *b.pair)
        folder = b.folder.parent
        question, answer, partial = (folder / name for name in ("step.json", "answer.json", "partial.json"))
        self.assertEqual(call(self, 3, *args, "--rule", BAD, "--question", question)["reason"], "RETEST_INPUT")
        self.assertFalse(question.exists())
        out = call(self, 2, *args, "--question", question)
        self.assertEqual(out["question_sha256"], sha256(question.read_bytes()).hexdigest())
        prompt = strict(question.read_bytes())
        self.assertEqual(prompt, out["test"]["next"])
        first = trial.propose(prompt, "receipts")
        answer.write_bytes(canonical(first))
        reply = ("--reply", answer, digest(first))
        saved = call(self, 2, *args, *reply, "--out", partial)
        self.assertEqual(saved["test"]["status"], "AWAITING")
        resume = ("--resume", partial, saved["test_sha256"])
        self.assertEqual(call(self, 3, *args, *resume, *reply)["reason"], "WRONG_PAPER")
        bad = trial.propose(saved["test"]["next"], "retry")
        second = folder / "second.json"
        second.write_bytes(canonical(bad))
        issued = ("--reply", second, digest(bad))
        blocked = call(self, 2, *args, *resume, *issued)
        self.assertEqual(blocked["test"], call(self, 2, *args, *reply, *issued)["test"])
        self.assertEqual(blocked["test"]["reason"], "RETRY_FORBIDDEN")
        self.assertEqual(call(self, 0, *args, "--rule", "receipts-first")["test"]["status"], "SUPPORTED")
