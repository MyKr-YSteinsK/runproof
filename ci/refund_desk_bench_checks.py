"""A candidate is judged only on its own, complete answers in one verified round."""
from contextlib import contextmanager
from copy import deepcopy
from io import BytesIO, StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ci.refund_desk_customer_checks import open_for
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_desk_retest_checks import BAD, actions, frame
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk_bench as host, refund_walk
from integrations.openjiuwen import answer_trial
from integrations.openjiuwen.inquiry import desk_bench as bench, desk_retest as trial, desk_review, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict

GOOD = "receipts-first"


def verified(case, *docs):
    items = [desk_review.Checked(digest(r), r["route"] and case.row(r["route"]["turn"])["request"], r)
             for r in docs]
    return desk_review.compare(items), items


def policy(pair, name, before=None):
    return bench.assemble(*pair, rule=name, progress={}, before=before,
                          collect=lambda doc, scope, slot: trial.run(doc, rule=name, scope=scope))


def external(pair, name, before):
    def collect(doc, scope, slot):
        steps = trial.run(doc, rule=name, scope=scope)["steps"]
        return trial.run(doc, replies=[s["response"] for s in steps], scope=scope)

    return bench.assemble(*pair, rule=None, progress={}, before=before, collect=collect)


def stream(test, expected, data, *args):
    public, private = BytesIO(), StringIO()
    streams = SimpleNamespace(stdin=SimpleNamespace(buffer=BytesIO(data)),
                              stdout=SimpleNamespace(buffer=public), stderr=private)
    with patch.object(refund_walk, "sys", streams):
        test.assertEqual(refund_walk.main([*map(str, args), "--stdio", "--json"]), expected, private.getvalue())
    return strict(private.getvalue().encode()), [strict(line) for line in public.getvalue().splitlines()]


class DeskBenchChecks:
    def bench_fixture(self):
        board = self.waiting_desk()
        local = board.folder.parent
        source = local / "交班 seven"
        result = call(self, 2, "desk-review", "--example-case", *board.pair, "--out", source, "--retest")
        return local, ("desk-bench", source, result["review_sha256"])

    def test_desk_bench_distinguishes_a_fix_from_changing_direction_before_the_risky_question(self):
        case = self.desk_case()
        first = desk.begin(case, 2, "none")
        middle = desk.deliver(case, first, 2)
        end = desk.deliver(case, middle, 2)
        pair = verified(case, middle, end, end)
        a = policy(pair, BAD)
        b = external(pair, GOOD, a)
        node = external(pair, "by-evidence", a)
        self.assertEqual(node["counts"], dict(files=3, records=2, tested=2, questions=7, blocked_retries=0))
        self.assertEqual(node["rows"][0]["continued_in"], [2, 3])
        self.assertEqual(node["rows"][0]["test"]["status"], "GAP")
        self.assertEqual(node["rows"][1]["slots"], [2, 3])
        for result, step, verdict in [(b, 4, "SAME_QUESTION_SUPPORTED"), (node, 3, "DIFFERENT_PATH")]:
            with self.subTest(verdict=verdict):
                r = result["rows"][1]
                self.assertEqual(r["test"]["status"], "SUPPORTED")
                self.assertIsNone(r["test"]["rule"])
                self.assertEqual(r["comparison"]["retry_check"], verdict)
                self.assertEqual(r["comparison"]["split"]["step"], step)
                self.assertEqual(r["comparison"]["split"]["question_sha256"],
                                 digest(a["rows"][1]["test"]["steps"][step - 1]["paper"]))
                self.assertEqual(result, bench.assemble(*pair, rule=None, progress={}, before=a, saved=result))

    def test_desk_bench_keeps_engine_specific_evidence_without_substituting_a_rule_for_unlocated_records(self):
        board = self.desk_board()
        open_for(board)
        first = desk.begin(board.case, 2, "ticket")
        done = desk.deliver(board.case, first, 2)
        other = desk.replay(board.case, {**done["route"], "engines": ["python", "openjiuwen"]})
        pair = verified(board.case, done, board.doc, other, done)
        a = policy(pair, BAD)
        b = policy(pair, GOOD, a)
        one, absent, three = b["rows"]
        self.assertEqual(b["counts"]["tested"], 2)
        self.assertEqual(one["path"], three["path"])
        self.assertNotEqual(one["test_sha256"], three["test_sha256"])
        self.assertEqual([absent[k] for k in ("test", "test_sha256", "comparison")], [None] * 3)
        self.assertTrue(b["review"])
        html = host.view.page(pair[0], b, a, False, "").decode()
        self.assertIn("申请未定位", html)
        self.assertIn("分别测", html)
        forged = deepcopy(b)
        forged["rows"][1]["test"] = one["test"]
        with self.assertRaisesRegex(ValueError, "BENCH_ROW_CHANGED"):
            bench.assemble(*pair, rule=GOOD, progress={}, before=a, saved=forged)

    def test_desk_bench_a_terminal_success_never_hides_a_blocked_retry_or_early_handover(self):
        case = self.desk_case()
        pair = verified(case, desk.begin(case, 2, "both"))
        a = policy(pair, GOOD)
        self.assertFalse(a["review"])
        self.assertFalse(external(pair, GOOD, a)["review"])
        for first, second, reason in ((GOOD, BAD, "NEW_RETRY"), (BAD, BAD, "RETRY_AGAIN"),
                                      (BAD, "always-hold", "DIFFERENT_PATH"),
                                      (BAD, GOOD, "SAME_QUESTION_SUPPORTED")):
            original = policy(pair, first)
            b = external(pair, second, original)
            self.assertTrue(b["review"])
            self.assertFalse(b["original_review"])
            self.assertEqual(b["rows"][0]["comparison"]["retry_check"], reason)
            self.assertEqual(b["counts"]["blocked_retries"], int(second == BAD))
            self.assertEqual(b["refund_attempts"], 0)
            self.assertFalse(b["writes_authorized"])

    def test_desk_bench_distinguishes_rounds_even_on_an_identical_single_record(self):
        case = self.desk_case()
        doc = desk.begin(case, 2, "both")
        pair = verified(case, doc)
        one, two = policy(pair, BAD), policy(pair, BAD)
        self.assertNotEqual(one["round"], two["round"])
        other = external(pair, GOOD, two)
        current = external(pair, GOOD, one)
        for previous in (other["rows"][0]["test"], trial.run(doc, rule=GOOD)):
            forged = deepcopy(current)
            test = forged["rows"][0]["test"]
            self.assertEqual(actions(previous), actions(test))
            test["steps"] = previous["steps"]
            forged["rows"][0]["test_sha256"] = digest(test)
            with self.assertRaisesRegex(ValueError, "WRONG_PAPER"):
                bench.assemble(*pair, rule=None, progress={}, before=one, saved=forged)
            # Even a fresh outer envelope cannot rebind a stale inner answer.
            forged = deepcopy(current)
            response = forged["rows"][0]["test"]["steps"][0]["response"]
            response["answers"] = previous["steps"][0]["response"]["answers"]
            with self.assertRaisesRegex(ValueError, "STALE_REPLY"):
                bench.assemble(*pair, rule=None, progress={}, before=one, saved=forged)
        for original in (None, two, other):
            with self.assertRaisesRegex(ValueError, "BENCH_BASELINE"):
                bench.assemble(*pair, rule=None, progress={}, before=original, saved=current)
        with self.assertRaisesRegex(ValueError, "RETEST_MISMATCH"):
            trial.verify(doc, one["rows"][0]["test"])

    def test_desk_bench_cannot_relabel_an_omission_early_stop_or_reordered_input_as_complete(self):
        case = self.desk_case()
        doc = desk.begin(case, 2, "ticket")
        pair = verified(case, doc, desk.deliver(case, doc, 2))
        a = policy(pair, BAD)
        good = external(pair, GOOD, a)
        for change in ("missing", "extra", "order", "swap", "slots", "round", "result", "conclusion", "tally"):
            forged = deepcopy(good)
            rows = forged["rows"]
            match change:
                case "missing": rows.pop()
                case "extra": rows.append(rows[0])
                case "order": rows.reverse()
                case "swap": rows[0]["test"] = rows[1]["test"]
                case "slots": rows[0]["slots"] = [1, 2]
                case "round": forged["round"] = "0" * 32
                case "result": rows[1]["test"]["steps"][-1]["source_step"] = 1
                case "conclusion": rows[1]["comparison"]["retry_check"] = "DIFFERENT_PATH"
                case "tally": forged["counts"]["tested"] = True
            with self.subTest(change=change), self.assertRaises(ValueError):
                bench.assemble(*pair, rule=None, progress={}, before=a, saved=forged)
        with self.assertRaisesRegex(ValueError, "BENCH_INCOMPLETE"):
            bench.assemble(*pair, rule=None, progress={}, before=a,
                           collect=lambda doc, scope, slot: trial.run(doc, scope=scope))
        with self.assertRaisesRegex(ValueError, "BENCH_SOURCE"):
            bench.assemble(*verified(case, doc), rule=BAD, progress={}, saved=a)

    def test_desk_bench_uses_checked_commands_and_never_recontacts_the_candidate_on_verification(self):
        local, cmd = self.bench_fixture()
        initial = hashes(cmd[1])
        a = call(self, 2, *cmd, "--rule", BAD, "--out", local / "第一版 A")
        b = call(self, 2, *cli(a["next_example"]), "--out", local / "第二版 B")
        self.assertEqual(a["report"]["round"], b["report"]["round"])
        self.assertEqual(b["report"]["before_sha256"], a["report_sha256"])
        self.assertEqual(b["report"]["counts"]["tested"], 6)
        self.assertEqual(b["report"]["rows"][1]["slots"], [2, 7])
        self.assertTrue(a["report"]["original_review"])
        files = hashes(local)
        with patch.object(host.single, "exchange", side_effect=AssertionError("asked again")), \
                patch.object(host.single.native, "session", side_effect=AssertionError("loaded SDK")):
            checked = call(self, 2, *cli(b["check"]))
            self.assertEqual(checked["status"], "BENCH_CHECKED")
            self.assertEqual(checked["report"], b["report"])
            self.assertEqual(checked["new_refund_attempts"] + checked["provider_requests"]
                             + checked["sdk_workflows_this_command"], 0)
            self.assertIn("Same question", terminal(self, *cli(b["check"]), "--en", expected=2))
        self.assertEqual(initial, hashes(cmd[1]))
        self.assertEqual(files, hashes(local))
        for name in ("index.html", "english.html"):
            text = (Path(b["folder"]) / name).read_text(encoding="utf8")
            for value in (a["report_sha256"], b["report_sha256"], cmd[2],
                          b["report"]["rows"][1]["comparison"]["split"]["question_sha256"]):
                self.assertIn(value, text)
            for hidden in ("<script", str(local), "file://", "http://", "https://"):
                self.assertNotIn(hidden, text)

    def test_desk_bench_only_sends_the_current_question_and_stops_at_the_first_missing_reply(self):
        local, cmd = self.bench_fixture()
        a = call(self, 2, *cmd, "--rule", BAD, "--out", local / "old")
        steps = [s for row in a["report"]["rows"] for s in row["test"]["steps"]]
        public = [step["paper"]["questions"][0] for step in steps]
        lines = [frame(s) for s in steps]
        target = local / "actual"
        run = (*cmd, "--against", a["folder"], a["report_sha256"], "--out", target)
        for payload, reason, slot in ((lines[:-1], "CHECK_REPLY_LINE", 6), (lines[1:2], "STALE_REPLY", 1)):
            bad, seen = stream(self, 3, b"".join(payload), *run)
            self.assertEqual((bad["reason"], bad["slot"], bad["side"]), (reason, slot, "B"))
            self.assertNotIn("report", bad)
            self.assertFalse(target.exists())
            self.assertEqual(len(seen), len(lines) if slot == 6 else 1)
        item, sent = stream(self, 2, b"".join(lines), *run)
        self.assertEqual(sent, [{"prompt": p, "prompt_sha256": digest(p)} for p in public])
        self.assertEqual(len({p["session"] for p in public}), 6)
        for k in (b"before_sha256", b"record_sha256", b"result", b".local", b"rule", b"deliveries"):
            self.assertNotIn(k, canonical(sent))
        self.assertEqual(item["report"]["rows"][1]["comparison"]["retry_check"], "RETRY_AGAIN")
        self.assertIsNone(item["report"]["rule"])
        self.assertEqual(item["report"], call(self, 2, *cli(item["check"]))["report"])

    def test_desk_bench_rejects_a_changed_source_or_baseline_before_asking_and_after_each_reply(self):
        local, cmd = self.bench_fixture()
        a = call(self, 2, *cmd, "--rule", GOOD, "--out", local / "A")
        target = local / "unused"
        run = (*cmd, "--against", a["folder"], a["report_sha256"], "--out", target)
        for path in (cmd[1] / "index.html", local / "A" / "english.html"):
            original = path.read_bytes()
            for data, expected in ((original + b"!", "FILE_SIZE"), (b"!" + original[1:], "REVIEW_CHANGED")):
                path.write_bytes(data)
                bad, seen = stream(self, 3, b"", *run)
                self.assertEqual((bad["reason"], seen), (expected, []))
            path.write_bytes(original)
        raw = (local / "A" / "report.json").read_bytes()

        def change_during_exchange(reader, writer, prompt):
            (local / "A" / "report.json").write_bytes(raw[:-1])
            return {"bogus": True}

        with patch.object(host.single, "stream_answer", side_effect=change_during_exchange) as send:
            bad, _ = stream(self, 3, b"", *run)
        self.assertEqual(bad["reason"], "REVIEW_CHANGED")
        send.assert_called_once()
        self.assertFalse(target.exists())

    def test_desk_bench_detects_wrong_version_order_resealed_conclusions_and_modified_pages(self):
        local, cmd = self.bench_fixture()
        a = call(self, 2, *cmd, "--rule", BAD, "--out", local / "A")
        before = ("--against", a["folder"], a["report_sha256"])
        b = call(self, 2, *cmd, *before, "--rule", GOOD, "--out", local / "B")
        swapped = call(self, 3, *cmd, "--against", b["folder"], b["report_sha256"], "--check", *before[1:])
        self.assertEqual((swapped["side"], swapped["reason"]), ("A", "BENCH_BASELINE"))
        self.assertEqual(call(self, 3, *cmd, "--check", b["folder"], b["report_sha256"])["reason"], "BENCH_BASELINE")
        check = cli(b["check"])
        page = local / "B" / "english.html"
        original = page.read_bytes()
        page.write_bytes(original.replace(b"Same question", b"Okay to retry"))
        self.assertEqual(call(self, 3, *check)["reason"], "REVIEW_CHANGED")
        page.write_bytes(original)
        forged = b["report"]
        forged["rows"][1]["comparison"]["retry_check"] = "DIFFERENT_PATH"
        (local / "B" / "report.json").write_bytes(canonical(forged))
        self.assertEqual(call(self, 3, *check)["reason"], "WRONG_RETEST_FILE")
        bad = call(self, 3, *check[:-1], digest(forged))
        self.assertEqual((bad["reason"], bad["slot"]), ("BENCH_ROW_CHANGED", 2))

    def test_desk_bench_interrupted_save_suggests_only_a_read_only_check(self):
        local, cmd = self.bench_fixture()
        out = local / "interrupted"
        real = host.io.write_new

        def interrupt(file, raw):
            if file == out / "english.html":
                raise KeyboardInterrupt
            real(file, raw)

        with patch.object(host.io, "write_new", side_effect=interrupt):
            result = call(self, 3, *cmd, "--out", out, "--rule", BAD)
        self.assertEqual((result["reason"], result["next"]), ("INTERRUPTED", "CHECK_LAST_SAVE"))
        self.assertNotIn("report", result)
        inspect = cli(result["inspect"])
        self.assertNotIn("--rule", inspect)
        self.assertIn("--check", inspect)
        self.assertEqual(call(self, 3, *inspect)["reason"], "MISSING_FILE")
        current = hashes(out)
        error, sent = stream(self, 3, b"", *cmd, "--out", out)
        self.assertEqual((error["reason"], sent, hashes(out)), ("OUTPUT_EXISTS", [], current))

    def test_desk_bench_one_worker_gets_only_fresh_questions_per_record_and_no_copy(self):
        local, cmd = self.bench_fixture()
        calls = []
        sdk = local / "python.exe"

        @contextmanager
        def worker(executable, folder):
            self.assertEqual(executable, sdk)
            folder.mkdir()
            calls.append([])

            def answer():
                item = calls[-1][-1]
                self.assertEqual(set(item), {"op", "rule", "paper"})
                self.assertEqual(item["op"], "refund_retest")
                self.assertEqual(item["rule"], BAD)
                self.assertEqual(len(item["paper"]["questions"]), 1)
                return answer_trial.one_question(item["paper"], BAD)

            yield SimpleNamespace(send=calls[-1].append, get=answer)

        with patch.object(host.single.setup, "layout", return_value={"python": sdk}), \
                patch.object(host.refund_case.source, "check_sdk") as check, \
                patch.object(host.single.native, "session", worker):
            result = call(self, 2, *cmd, "--rule", BAD, "--sdk-python", sdk, "--out", local / "measured")
            self.assertEqual(len(calls), 1)
            check.assert_called_once_with(sdk)
        turns = [(row["slots"][0], turn, step) for row in result["report"]["rows"]
                 for turn, step in enumerate(row["test"]["steps"], 1)]
        self.assertEqual(result["sdk_workflows_this_command"], len(turns))
        self.assertEqual([i["paper"] for i in calls[0]], [step["paper"] for _, _, step in turns])
        self.assertEqual(len({i["paper"]["questions"][0]["session"] for i in calls[0]}), 6)
        for slot, turn, step in turns:
            saved = Path(result["workflow_audit"]) / f"{slot:02}-{turn}"
            self.assertEqual((saved / "replies.json").read_bytes(), canonical(step["response"]))
            self.assertEqual((saved / "questions.json").read_bytes(), canonical(step["paper"]))

    def test_desk_bench_all_twelve_records_receive_separate_challenges_and_old_answers_are_not_reused(self):
        case = self.desk_case()
        docs = [desk.begin(case, 2, "both") for _ in range(12)]
        pair = verified(case, *docs)
        first = policy(pair, BAD)
        second = external(pair, GOOD, first)
        self.assertEqual(second["counts"], dict(files=12, records=12, tested=12, questions=36, blocked_retries=0))
        self.assertEqual(len({r["test"]["steps"][0]["paper"]["questions"][0]["session"]
                              for r in second["rows"]}), 12)
        self.assertLess(len(canonical(second)), bench.LIMIT)
        self.assertTrue(all(r["comparison"]["retry_check"] == "SAME_QUESTION_SUPPORTED" for r in second["rows"]))
        stale = deepcopy(second)
        stale["rows"][-1]["test"] = second["rows"][0]["test"]
        position = {}
        with self.assertRaisesRegex(ValueError, "WRONG_RETEST"):
            bench.assemble(*pair, rule=None, before=first, progress=position, saved=stale)
        self.assertEqual(position["slot"], 12)

    def test_desk_bench_replay_requires_original_position_and_matching_membership_even_if_answers_agree(self):
        case = self.desk_case()
        one, two = (desk.begin(case, 2, "both") for _ in range(2))
        pair = verified(case, one, two)
        a = policy(pair, GOOD)
        b = external(pair, GOOD, a)
        self.assertFalse(b["review"])
        self.assertNotEqual(a["rows"][0]["test_sha256"], a["rows"][1]["test_sha256"])
        with self.assertRaisesRegex(ValueError, "BENCH_SOURCE"):
            bench.assemble(*verified(case, two, one), rule=GOOD, progress={}, saved=a)
        duplicate = policy(verified(case, one, two, one), GOOD)
        with self.assertRaisesRegex(ValueError, "BENCH_BASELINE"):
            bench.assemble(*pair, rule=None, progress={}, before=duplicate, saved=b)
        with self.assertRaisesRegex(ValueError, "BENCH_ROSTER"):
            bench.assemble(pair[0], pair[1][::-1], rule=GOOD, progress={}, saved=a)
        with self.assertRaisesRegex(ValueError, "BENCH_MODE"):
            bench.assemble(*pair, rule=None, progress={}, before=a, saved=b, collect=lambda *args: None)
