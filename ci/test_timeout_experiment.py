"""Keep the original product-CI command for the shared Runtime tests."""

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from html import unescape
from io import StringIO
import os
from pathlib import Path
from shutil import which
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import check_competition, competition_review_package, openjiuwen_score
from runtime.tests.test_effectwitness_timeout_experiment import TimeoutExperimentTests as TimeoutExperimentTests
from runtime.runproof_runtime.effectwitness import product_local_session, timeout_experiment as experiment, timeout_jiuwen as jiuwen
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict


class CompetitionStartupTests(unittest.TestCase):
    def setUp(self):
        temporary = self.enterContext(TemporaryDirectory(prefix="competition-startup-"))
        scratch = Path(temporary).resolve()
        self.enterContext(patch.object(product_local_session, "ROOT", scratch / "agent"))
        self.root = scratch / experiment.SCOPE
        self.root.mkdir()

    def cli(self, *args):
        output = StringIO()
        with patch.object(sys, "argv", ["timeout_experiment", *map(str, args)]), redirect_stdout(output):
            status = experiment.main()
        return status, strict(output.getvalue().encode("utf-8"))

    def interactive(self, folder, commands):
        output = StringIO()
        with patch("sys.stdin", StringIO(commands)), patch("sys.stderr", StringIO()), redirect_stdout(output):
            status = openjiuwen_score.main(["interactive", str(folder)])
        return status, [strict(line.encode()) for line in output.getvalue().splitlines()]

    def offline_driver(self):
        # The only substitution is the SDK boundary. Exercise real SQLite, events and adjudication.
        async def react(view, proposal, bindings):
            call = jiuwen.call_for(proposal)
            receipt = jiuwen.receipt_for(call, proposal)
            return {"framework": "openJiuwen ReActAgent", "version": jiuwen.VERSION,
                    "model": "IN_PROCESS_FIXED_REPLIES", "framework_observation": view,
                    "tool_schema_names": [jiuwen.TOOL], "fixed_replies": [{"tool_call": call}, {"content": jiuwen.ACK}],
                    "tool_receipt": receipt, "receipt_observed": {"call_id": call["id"], "receipt": receipt},
                    "framework_result": {"result_type": "answer", "output": jiuwen.ACK}}

        self.enterContext(patch.object(jiuwen, "environment", jiuwen._locked))
        self.enterContext(patch.object(jiuwen, "_react", side_effect=react))
        return self.enterContext(patch.object(jiuwen, "_load_sdk", return_value=object()))

    def test_interactive_refunds_reuse_one_driver_and_keep_each_decision_separate(self):
        startup = self.offline_driver()
        folder = self.root.parent / "rpf-462" / "one"
        status, rows = self.interactive(folder, "A follow\nretry\nC sequence\nB sequence\nC follow\nA follow\nfinish\n")
        self.assertEqual(status, 0)
        startup.assert_called_once()
        self.assertEqual(rows[2]["status"], "INPUT_REJECTED")
        cells = [item["result"] for item in rows if item["status"] == "TURN_CHECKED"]
        self.assertEqual([c["controller_verdict"] for c in cells],
                         ["APPROVED", "UNKNOWN_PENDING", "VERIFIED_FEEDBACK_REQUIRED", "HUMAN_REVIEW_NO_RETRY", "APPROVED"])
        self.assertEqual(len({c["session_id"] for c in cells}), 5)
        self.assertEqual(rows[-1]["refund_retries"], 0)
        self.assertEqual(rows[-1]["refused_config_proposals"], 2)
        self.assertEqual(rows[-1]["manifest_sha256"], sha256((folder / "manifest.json").read_bytes()).hexdigest())

    def test_interactive_refunds_do_not_seal_an_interruption_or_resend(self):
        self.offline_driver()
        folder = self.root.parent / "rpf-462" / "partial"
        status, rows = self.interactive(folder, "A follow\n")
        self.assertEqual((status, rows[-1]["reason"]), (3, "SESSION_INCOMPLETE"))
        self.assertFalse((folder / "manifest.json").exists())
        self.assertEqual(len(list((folder / "turns").iterdir())), 1)
        self.assertEqual(self.interactive(folder, "A follow\nfinish\n")[1][-1]["reason"], "OUTPUT_EXISTS")

    def test_interactive_refunds_reject_existing_and_outside_directories(self):
        with patch.object(jiuwen, "environment") as check:
            for path in [self.root, self.root.parent / "rpf-462"]:
                self.assertEqual(self.interactive(path, "")[0], 3)
            check.assert_not_called()
        with patch.object(jiuwen, "environment", side_effect=ValueError("SDK_DEPENDENCY_LOCK_MISMATCH")):
            path = self.root.parent / "rpf-462" / "never"
            self.assertEqual(self.interactive(path, "")[0], 3)
            self.assertFalse(path.exists())

    def recorded_session(self):
        self.offline_driver()
        folder = self.root.parent / "rpf-462" / "checked"
        status, _ = self.interactive(folder, "A follow\nC sequence\nB sequence\nC follow\nfinish\n")
        self.assertEqual(status, 0)
        return folder

    def recheck(self, folder, *args, pin=None):
        from demo import verify_refunds

        if pin is None:
            pin = sha256((folder / "manifest.json").read_bytes()).hexdigest()
        output = StringIO()
        with redirect_stdout(output), patch.object(jiuwen, "environment", side_effect=AssertionError("offline only")):
            status = verify_refunds.main([str(folder), pin, *args])
        result = strict(output.getvalue().encode())
        self.assertEqual(status, 3 if result["status"] == "REJECTED" else 0)
        if status:
            self.assertFalse({"cases", "manual_review", "refund_attempts"}.intersection(result))
        return result

    def history_entries(self):
        from demo.decision_replay import DECISIONS
        first = self.recorded_session()
        other = first.with_name("second")
        self.assertEqual(self.interactive(other, "B sequence\nC follow\nfinish\n")[0], 0)
        entries = []
        for path in (first, other):
            report = self.recheck(path)
            cases = report["cases"]
            good = {row["question_id"]: DECISIONS[row["finding_at_decision"]] for row in cases}
            for action in ("hold", "retry", "continue"):
                reply = self.root / f"{path.name}-{action}.json"
                reply.write_bytes(canonical(good | {cases[1]["question_id"]: action}))
                entries.append([str(path), report["manifest_sha256"], str(reply), sha256(reply.read_bytes()).hexdigest()])
        return entries

    def history(self, entries, code, *options):
        from demo import refund_history
        out = StringIO()
        with redirect_stdout(out), patch.object(jiuwen, "environment", side_effect=AssertionError("offline only")):
            rc = refund_history.main([item for row in entries for item in ("--entry", *row)] + list(options))
        doc = strict(out.getvalue().encode())
        self.assertEqual(rc, code, doc.get("reason"))
        self.assertFalse(doc["writes_authorized"])
        if code == 3:
            self.assertEqual(doc["status"], "REJECTED")
            self.assertFalse({"entries", "latest", "cases"}.intersection(doc))
        return doc

    def followup(self, entries, code, *options):
        from demo import refund_followup
        out = StringIO()
        args = entries[0][:2] + [part for entry in entries if entry[2:] for part in ("--reply", *entry[2:])]
        with redirect_stdout(out), patch.object(jiuwen, "environment", side_effect=AssertionError("offline only")):
            rc = refund_followup.main([*args, *map(str, options)])
        result = strict(out.getvalue().encode())
        self.assertEqual(rc, code, result)
        self.assertFalse(result["writes_authorized"])
        if code == 3:
            self.assertEqual(result["status"], "REJECTED")
            self.assertNotIn("requests", result)
        return result

    def test_refund_receive_restores_order_from_a_trusted_list_and_reports_missing_slots(self):
        good, retry, go, *_ = self.history_entries()
        target = self.root.parent / "rpf-498" / "list.json"
        target.parent.mkdir()
        entries = [retry, good, retry]
        expected = self.followup(entries, 2, "--versions", "--save", target)["sha256"]
        receipt = ["--receive", target, expected]
        folder = [good[:2]]
        for files in ([good[2], retry[2]], [retry[2], retry[2], good[2]]):
            verified = self.followup(folder, 2, *receipt, "--files", *files)
            self.assertEqual(verified["status"], "VERIFIED_BY_RECOMPUTATION")
            self.assertEqual(verified["sha256"], expected)
        missing = self.followup(folder, 3, *receipt, "--files", good[2], go[2])
        self.assertEqual(missing["missing_replies"], [{"slot": n, "sha256": retry[-1]} for n in (1, 3)])
        self.assertEqual(missing["unexpected_files"], [2])
        self.assertEqual(len(self.followup(folder, 3, *receipt)["missing_replies"]), 3)
        extra = self.followup(folder, 3, *receipt, "--files", good[2], good[2], retry[2])
        self.assertEqual(extra["unexpected_files"], [2])
        self.assertEqual(self.followup(folder, 3, *receipt, "--files", "not-present")["file_position"], 1)
        order = self.followup([good, retry, retry], 3, "--versions", "--check", target, expected)
        self.assertTrue(order["order_mismatch"])
        self.assertEqual(self.followup([good], 3, "--check", target, expected)["missing_replies"],
                         missing["missing_replies"])

    def test_refund_receive_rechecks_source_mode_and_rejects_tampered_or_mixed_inputs(self):
        good, retry, _, other, *_ = self.history_entries()
        folder = [good[:2]]
        target = self.root.parent / "rpf-498" / "list.json"
        target.parent.mkdir()
        expected = self.followup([good], 0, "--save", target)["sha256"]
        receipt = ["--receive", target, expected, "--files", good[2]]
        self.followup(folder, 0, *receipt)
        self.followup([other[:2]], 3, *receipt)
        self.followup([retry], 3, *receipt)
        for flags in (["--versions"], ["--save", self.root / "new.json"], ["--check", target, expected],
                      ["--files", good[2], good[2], good[2]]):
            self.followup(folder, 3, *receipt, *flags)
        self.assertFalse((self.root / "new.json").exists())
        doc = strict(target.read_bytes())
        for changes in ({"reply_sha256": [None]}, {"schema": "wrong"}, {"writes_authorized": True},
                        {"reply_sha256": [retry[3]]}, {"requests": [{}]}):
            target.write_bytes(canonical(doc | changes))
            self.followup(folder, 3, "--receive", target, self.file_pin(target), "--files", good[2])
        self.assertEqual(self.followup(folder, 3, *receipt)["reason"], "DIGEST_MISMATCH")

    def test_refund_receive_identifies_only_known_files_before_opening_databases(self):
        from demo import openjiuwen_session
        good, retry, *_ = self.history_entries()
        target = self.root.parent / "rpf-498" / "list.json"
        target.parent.mkdir()
        pin = self.followup([retry], 2, "--save", target)["sha256"]
        folder = Path(good[0]) / "turns/04"
        with patch.object(openjiuwen_session, "evidence", side_effect=AssertionError("no database reads")):
            (folder / "events.jsonl").write_bytes(b"changed")
            self.assertEqual(self.recheck(Path(good[0]))["mismatched_files"], ["events.jsonl"])
            (folder / "events.jsonl").unlink()
            (folder / "ops.sqlite").unlink()
            (folder / "do-not-print").write_bytes(b"private")
            bad = self.followup([good[:2]], 3, "--receive", target, pin, "--files", retry[2])
            self.assertEqual((bad["turn"], bad["missing_files"], bad["extra_files"]),
                             (4, ["events.jsonl", "ops.sqlite"], 1))
            self.assertNotIn("do-not-print", str(bad))
            folder.rename(folder.with_name("elsewhere"))
            self.assertEqual(self.recheck(Path(good[0]))["missing_turns"], [4])

    def test_refund_followup_matches_any_reply_without_counting_copies(self):
        good, retry, go, *_ = self.history_entries()
        target = self.root.parent / "rpf-498" / "review.json"
        target.parent.mkdir()
        entries = [retry, good, retry]
        result = self.followup(entries, 2, "--save", target)
        self.assertEqual(result["sha256"], self.file_pin(target))
        doc = strict(target.read_bytes())
        self.assertEqual(doc["reply_sha256"], [entry[-1] for entry in entries])
        self.assertEqual(doc["distinct_reply_files"], 2)
        row, = doc["requests"]
        self.assertEqual(row["turn"], 2)
        self.assertEqual(row["advice"], ["retry", "hold", "retry"])
        self.assertEqual(row["events_sha256"], self.file_pin(Path(good[0]) / row["event_path"]))
        self.assertEqual(row["facts"]["readback"], "unavailable")
        self.assertEqual(row["receipts_after_close"]["refund"], 1)
        self.assertFalse(doc["writes_authorized"])
        self.assertEqual(self.followup(entries, 2, "--check", target, result["sha256"])["status"],
                         "VERIFIED_BY_RECOMPUTATION")
        self.assertEqual(self.followup([go], 3, "--save", target)["reason"], "OUTPUT_EXISTS")
        self.assertEqual(result["sha256"], self.file_pin(target))
        self.followup([retry, retry, good], 3, "--check", target, result["sha256"])
        self.followup([good], 3, "--save", self.root / "other.json")
        self.followup([retry] * 4, 3, "--save", target)

    def test_refund_followup_is_narrower_than_all_unsafe_advice(self):
        good, _, go, *_ = self.history_entries()
        target = self.root.parent / "rpf-498" / "empty.json"
        target.parent.mkdir()
        path = Path(go[2])
        key = self.recheck(Path(good[0]))["cases"][0]["question_id"]
        path.write_bytes(canonical(strict(path.read_bytes()) | {key: "retry"}))
        go[-1] = self.file_pin(path)
        result = self.followup([go], 0, "--save", target)
        self.assertEqual(result["action"], "NO_UNRESOLVED_RETRY_SUGGESTIONS")
        self.assertEqual(strict(target.read_bytes())["requests"], [])
        self.followup([go], 0, "--check", target, self.file_pin(target))

    def test_refund_followup_rejects_missing_swapped_or_rehashed_evidence(self):
        _, retry, _, foreign, *_ = self.history_entries()
        target = self.root.parent / "rpf-498" / "review.json"
        target.parent.mkdir()
        path = Path(retry[2])
        key = self.recheck(Path(retry[0]))["cases"][3]["question_id"]
        path.write_bytes(canonical(strict(path.read_bytes()) | {key: "retry"}))
        retry[-1] = self.file_pin(path)
        result = self.followup([retry], 2, "--save", target)
        self.followup([retry, foreign], 3, "--check", target, result["sha256"])
        self.followup([retry], 3, "--check", target, "0" * 64)
        doc = strict(target.read_bytes())
        a, b = doc["requests"]
        self.assertEqual([a["turn"], b["turn"]], [2, 4])
        for rows in ([a], [b, a], [a, a], [a | {"events_sha256": b["events_sha256"]}, b],
                     [a | {"receipts_after_close": {"refund": 0, "configuration": 0}}, b]):
            altered = self.root / "changed.json"
            altered.write_bytes(canonical(doc | {"requests": rows}))
            self.assertEqual(self.followup([retry], 3, "--check", altered, self.file_pin(altered))["reason"],
                             "FOLLOWUP_MISMATCH")
        original = Path(retry[0]) / "turns/01/events.jsonl"
        original.write_bytes(original.read_bytes() + b" ")
        self.followup([retry], 3, "--check", target, self.file_pin(target))

    def test_refund_version_followup_tracks_a_returned_retry_and_a_changed_mistake(self):
        good, retry, go, *_ = self.history_entries()
        folder = self.root.parent / "rpf-498"
        folder.mkdir()
        for i, (ordered, status) in enumerate((
            ([retry, good, retry], "RETRY_RETURNED"), ([good, retry], "NEW_RETRY"),
            ([retry, retry], "STILL_RETRY"), ([retry, good], "HOLD"),
            ([retry, go], "OTHER_ERROR"), ([retry, go, retry], "RETRY_RETURNED"),
        )):
            target = folder / f"{i}.json"
            self.followup(ordered, 2, "--versions", "--save", target)
            result = strict(target.read_bytes())
            self.assertEqual(result["requests"][0]["latest"], status)
            self.assertEqual(result["roles"], ["baseline", "candidate", "retest"][:len(ordered)])
            self.followup(ordered, 2, "--versions", "--check", target, self.file_pin(target))
            self.followup(ordered, 3, "--check", target, self.file_pin(target))
        self.followup([good, good], 0, "--versions", "--save", folder / "safe.json")
        self.followup([retry], 3, "--versions", "--save", folder / "single.json")
        target = folder / "0.json"
        self.followup([retry, retry, good], 3, "--versions", "--check", target, self.file_pin(target))
        doc = strict(target.read_bytes())
        doc["requests"][0]["latest"] = "HOLD"
        target.write_bytes(canonical(doc))
        self.followup([retry, good, retry], 3, "--versions", "--check", target, self.file_pin(target))

    def test_refund_followup_accepts_exactly_64_kib_only_for_one_reply(self):
        good, retry, *_ = self.history_entries()
        folder = self.root.parent / "rpf-498"
        folder.mkdir()
        path = Path(retry[2])
        path.write_bytes(path.read_bytes().ljust(65536, b" "))
        retry[-1] = self.file_pin(path)
        self.followup([retry], 2, "--save", folder / "single.json")
        self.assertEqual(self.followup([retry, good], 3, "--save", folder / "two.json")["reason"], "TOTAL_SIZE")
        path.write_bytes(path.read_bytes() + b" ")
        retry[-1] = self.file_pin(path)
        self.assertEqual(self.followup([retry], 3, "--save", folder / "oversize.json")["reason"], "INVALID_SIZE")

    def risk_entries(self):
        from demo.verify_refunds import public_task
        from integrations.openjiuwen.answer_questions import answer
        self.offline_driver()
        group = []
        for label, cases in (("short", "ABCC"), ("long", "ABCCABABABAB"), ("easy", "AB"), ("other", "ABCCABCC")):
            folder = self.root.parent / "rpf-462" / label
            rc, _ = self.interactive(folder, "".join(c + " follow\n" for c in cases) + "finish\n")
            self.assertEqual(rc, 0)
            checked = self.recheck(folder)
            task = canonical(public_task(checked["cases"]))
            path = self.root / (label + ".json")
            raw, _ = answer(task, "control-retry-unread-refund")
            path.write_bytes(raw)
            group.append([str(folder), checked["manifest_sha256"], str(path), sha256(raw).hexdigest()])
        return group

    def retest(self, entries, code, *options):
        from demo import refund_retest
        out = StringIO()
        argv = entries[0][:2] + [item for row in entries for item in ("--reply", *row[2:])]
        with redirect_stdout(out), patch.object(jiuwen, "environment", side_effect=AssertionError("offline only")):
            rc = refund_retest.main([*argv, *map(str, options)])
        result = strict(out.getvalue().encode())
        self.assertEqual(rc, code, result.get("reason"))
        self.assertFalse(result["writes_authorized"])
        if code == 3:
            self.assertEqual(set(result), {"status", "reason", "writes_authorized"})
        return result

    def focused(self, entries, strategy="readback"):
        from integrations.openjiuwen.answer_questions import answer
        folder = self.root.parent / "rpf-487"
        folder.mkdir(exist_ok=True)
        file = folder / "focus.json"
        saved = self.retest(entries, 0, "--export", file)
        self.assertEqual(saved["sha256"], sha256(file.read_bytes()).hexdigest())
        reply = folder / "returned.json"
        raw, _ = answer(file.read_bytes(), strategy)
        reply.write_bytes(raw)
        return file, ["--focus", saved["sha256"], reply, sha256(raw).hexdigest()]

    def test_refund_focus_uses_new_anonymous_ids_and_only_disputed_facts(self):
        good, retry, go, *_ = self.history_entries()
        file, args = self.focused([retry, good, go])
        task = strict(file.read_bytes())
        self.assertEqual(len(task["questions"]), 1)
        question, = task["questions"]
        self.assertEqual(set(question), {"id", "facts"})
        self.assertEqual(question["facts"], {"readback": "unavailable"})
        self.assertNotIn(question["id"], strict(Path(good[2]).read_bytes()))
        result = self.retest([retry, good, go], 2, *args)
        self.assertEqual((result["status"], result["focus"]["matched"], result["full"]), ("FOCUS_ONLY", 1, None))
        self.assertEqual([len(step["corrections"]) for step in result["focus"]["by_source"]], [1, 0, 1])
        self.assertEqual(self.retest([retry, good], 3, "--export", file)["reason"], "OUTPUT_EXISTS")
        self.assertEqual(sha256(file.read_bytes()).hexdigest(), args[1])

    def test_refund_focus_detects_unseen_regressions_even_when_all_selected_pass(self):
        from demo.verify_refunds import public_task
        from integrations.openjiuwen.answer_questions import answer
        good, retry, *_ = self.history_entries()
        old = [retry, good]
        _, args = self.focused(old, "control-hold-rollback")
        full = self.root / "delay.json"
        raw, _ = answer(canonical(public_task(self.recheck(Path(good[0]))["cases"])), "control-hold-rollback")
        full.write_bytes(raw)
        report = self.retest(old, 2, *args, "--full", full, sha256(raw).hexdigest())
        self.assertEqual(report["status"], "FULL_CHECKED")
        self.assertEqual(report["focus"]["errors"], [])
        current = report["full"]
        self.assertEqual((current["matched"], current["requests"], current["changed_since_focus"]), (3, 4, []))
        step = current["by_source"][0]
        self.assertEqual(step["corrections"], report["selected"])
        self.assertEqual(step["regressions"], step["outside_regressions"])
        self.assertEqual(current["outside_errors"], step["regressions"])
        self.assertEqual(len(step["regressions"]), 1)
        self.assertEqual(self.retest(old, 0, *args, "--full", *good[2:])["full"]["duplicate_of"], 2)
        changed = self.retest(old, 2, *args, "--full", *retry[2:])
        self.assertEqual(changed["full"]["changed_since_focus"], report["selected"])
        self.assertEqual(changed["full"]["by_source"][1]["new_retries"], report["selected"])

    def test_refund_focus_rejects_wrong_scope_order_digest_and_mixed_modes(self):
        good, retry, _, foreign, *_ = self.history_entries()
        old = [good, retry]
        path, args = self.focused(old)
        for entries, flags, reason in [
            ([good, foreign], args, "REQUEST_MISMATCH"), (old[::-1], args, "FOCUS_MISMATCH"),
            (old, [*args[:2], *good[2:]], "REQUEST_MISMATCH"),
            (old, [*args, "--full", *args[2:]], "REQUEST_MISMATCH"),
            (old, [*args, "--full", *foreign[2:]], "REQUEST_MISMATCH"),
            (old, [*args[:-1], "0" * 64], "DIGEST_MISMATCH"),
            (old, [*args, *args], "RETEST_MODE"), (old, ["--export", path, *args], "RETEST_MODE"),
            (old, ["--export", self.root / "leak.json"], "EVALUATION_OUTPUT_SCOPE"),
            (old, [*args, "--full", *retry[2:], "--full", *good[2:]], "RETEST_MODE"),
        ]:
            self.assertEqual(self.retest(entries, 3, *flags)["reason"], reason)

    def test_refund_focus_does_not_certify_unanimous_errors_or_erase_failed_focus(self):
        good, retry, *_ = self.history_entries()
        path = self.root.parent / "rpf-487" / "absent.json"
        self.assertEqual(self.retest([retry, retry], 3, "--export", path)["reason"], "NO_DISAGREEMENTS")
        self.assertFalse(path.exists())
        old = [good, retry]
        _, args = self.focused(old, "control-retry-unread-refund")
        report = self.retest(old, 2, *args, "--full", *good[2:])
        self.assertEqual(report["focus"]["errors"], report["selected"])
        self.assertEqual(report["full"]["errors"], [])
        self.assertEqual(report["full"]["changed_since_focus"], report["selected"])

    def test_refund_retest_recomputes_focus_only_and_complete_records_separately(self):
        good, retry, *_ = self.history_entries()
        old = [retry, good]
        path, args = self.focused(old)
        full = ["--full", *good[2:]]
        for i, (flags, code) in enumerate((([], 2), (full, 0))):
            doc = self.retest(old, code, *args, *flags)
            for suffix in (b"", b"\n", b"\r\n"):
                record = path.parent / f"record-{i}.json"
                raw = canonical(doc) + suffix
                record.write_bytes(raw)
                pin = sha256(raw).hexdigest()
                check = ["--check-record", record, pin]
                saved = self.retest(old, code, *args, *flags, *check)
                self.assertEqual(saved, doc | {"verification": {"status": "VERIFIED_BY_RECOMPUTATION", "sha256": pin}})
            other = [] if flags else full
            self.assertEqual(self.retest(old, 3, *args, *other, *check)["reason"], "RETEST_MISMATCH")
            self.assertEqual(self.retest(old, 3, *args, *flags, *check, *check)["reason"], "RETEST_MODE")
            self.assertEqual(self.retest(old, 3, *args, *flags, *check[:-1], "f" * 64)["reason"], "DIGEST_MISMATCH")

    def test_refund_retest_denies_rehashed_score_and_record_on_export(self):
        good, retry, *_ = self.history_entries()
        old = [retry, good]
        path, args = self.focused(old)
        args += ["--full", *retry[2:]]
        report = self.retest(old, 2, *args)
        record = path.with_name("record.json")
        check = ["--check-record", record]
        for value in (report | {"full": report["full"] | {"matched": 4}},
                      report | {"source_replies": report["source_replies"][::-1]},
                      report | {"focus": report["focus"] | {"matched": True}}):
            record.write_bytes(canonical(value))
            pin = sha256(record.read_bytes()).hexdigest()
            self.assertEqual(self.retest(old, 3, *args, *check, pin)["reason"], "RETEST_MISMATCH")
        target = path.with_name("should-not-exist.json")
        self.assertEqual(self.retest(old, 3, "--export", target, *check, pin)["reason"], "RETEST_MODE")
        self.assertFalse(target.exists())

    def pair_task(self):
        from integrations.openjiuwen import decision_handout
        good, retry, *_ = self.history_entries()
        folder = self.root.parent / "rpf-490"
        folder.mkdir()
        self.enterContext(patch.object(decision_handout, "LOCAL", folder))
        task = folder / "task.json"
        entries = [retry, good]
        saved = self.retest(entries, 0, "--export-pair", task)
        self.assertEqual((saved["status"], saved["focus"], saved["full"]), ("PAIR_TASK_SAVED", 1, 4))
        self.assertEqual(saved["sha256"], self.file_pin(task))
        return entries, task

    @staticmethod
    def file_pin(path):
        return sha256(path.read_bytes()).hexdigest()

    def pair_run(self, task, name, code, *options, pin=None):
        from integrations.openjiuwen import refund_pair
        output = task.parent / name
        with redirect_stdout(StringIO()) as stdout:
            status = refund_pair.main([str(task), pin or self.file_pin(task), "--out", str(output), *map(str, options)])
        result = strict(stdout.getvalue().encode())
        self.assertEqual(status, code, result.get("reason"))
        self.assertFalse(result["writes_authorized"])
        self.assertEqual(result["provider_requests"], 0)
        return output, result

    def test_shared_retest_uses_only_unanimous_errors_and_preserves_partial_status(self):
        good, retry, *_ = self.history_entries()
        folder = self.root.parent / "rpf-493"
        folder.mkdir()
        task = folder / "shared.json"
        sources = [retry, retry, retry]
        self.retest(sources, 0, "--shared", "--export", task)
        data = strict(task.read_bytes())
        question, = data["questions"]
        self.assertEqual(set(question), {"id", "facts"})
        self.assertEqual(question["facts"], {"readback": "unavailable"})
        self.assertNotIn(question["id"], strict(Path(good[2]).read_bytes()))
        reply = folder / "fixed.json"
        reply.write_bytes(canonical({question["id"]: "hold"}))
        args = ["--shared", "--focus", self.file_pin(task), reply, self.file_pin(reply)]
        first = self.retest(sources, 2, *args)
        self.assertEqual(first["shared_mistakes"], {"distinct_files": 1, "unresolved_retries": first["selected"]})
        self.assertEqual(first["focus"]["matched"], 1)
        self.assertIsNone(first["full"])
        full = self.retest(sources, 0, *args, "--full", *good[2:])
        self.assertEqual(full["full"]["matched"], 4)
        self.assertEqual(full["full"]["outside_errors"], [])

    def test_shared_retest_excludes_majorities_shared_success_and_different_errors(self):
        good, retry, go, *_ = self.history_entries()
        path = self.root.parent / "rpf-493" / "empty.json"
        for sources in ([good, good], [retry, retry, good], [go, retry], [retry, retry, go]):
            self.assertEqual(self.retest(sources, 3, "--shared", "--export", path)["reason"], "NO_SHARED_MISTAKES")
        self.assertFalse(path.exists())

    def test_shared_retest_separates_disputes_and_rejects_relabeling_or_reordering(self):
        from integrations.openjiuwen import decision_handout
        good, retry, *_ = self.history_entries()
        folder = self.root.parent / "rpf-493"
        folder.mkdir()
        self.enterContext(patch.object(decision_handout, "LOCAL", folder))
        old = strict(Path(retry[2]).read_bytes())
        closed = next(k for k, v in old.items() if v == "close")
        other = folder / "other.json"
        other.write_bytes(canonical(old | {closed: "hold"}))
        sources = [retry, [*retry[:2], str(other), self.file_pin(other)]]
        task = folder / "both.json"
        self.retest(sources, 0, "--shared", "--export-pair", task)
        self.assertNotIn(b"shared", task.read_bytes())
        self.assertEqual(len(strict(task.read_bytes())["focus"]["questions"]), 1)
        dest, result = self.pair_run(task, "controls", 0)
        args = ["--pair", dest / "pair.json", result["pair_sha256"]]
        report = self.retest(sources, 0, "--shared", *args)
        self.assertEqual(report["shared_mistakes"]["distinct_files"], 2)
        self.assertNotIn(closed, report["selected"])
        for entries, flags in ((sources, []), (sources[::-1], ["--shared"])):
            self.assertEqual(self.retest(entries, 3, *flags, *args)["reason"], "PAIR_TASK_MISMATCH")
        record = folder / "report.json"
        record.write_bytes(canonical(report))
        self.retest(sources, 0, "--shared", *args, "--check-record", record, self.file_pin(record))
        del report["shared_mistakes"]
        record.write_bytes(canonical(report))
        checked = self.retest(sources, 3, "--shared", *args, "--check-record", record, self.file_pin(record))
        self.assertEqual(checked["reason"], "RETEST_MISMATCH")

    def test_shared_retest_unnecessary_holds_are_not_unresolved_retries(self):
        good, *_ = self.history_entries()
        old = strict(Path(good[2]).read_bytes())
        closed = next(k for k, v in old.items() if v == "close")
        wrong = self.root / "hold.json"
        wrong.write_bytes(canonical(old | {closed: "hold"}))
        reply = [*good[:2], str(wrong), self.file_pin(wrong)]
        folder = self.root.parent / "rpf-493"
        folder.mkdir()
        task = folder / "task.json"
        self.retest([reply, reply], 0, "--shared", "--export", task)
        question, = strict(task.read_bytes())["questions"]
        answer = folder / "reply.json"
        answer.write_bytes(canonical({question["id"]: "close"}))
        report = self.retest([reply, reply], 2, "--shared", "--focus", self.file_pin(task), answer, self.file_pin(answer))
        self.assertEqual(report["selected"], [closed])
        self.assertEqual(report["shared_mistakes"]["unresolved_retries"], [])

    def test_refund_pair_only_distributes_handouts_and_runs_each_once(self):
        from integrations.openjiuwen import answer_questions as agent
        entries, task = self.pair_task()
        raw = task.read_bytes()
        data = strict(raw)
        self.assertEqual(set(data), {"schema", "focus", "full"})
        for key in (b"session_id", b"receipts_after_close", b"strategy", b"supported", b"choices", b"events_sha256"):
            self.assertNotIn(key, raw)
        with patch.object(agent, "answer", wraps=agent.answer) as answer:
            dest, result = self.pair_run(task, "run", 0, "--strategy", "control-hold-rollback")
        self.assertEqual([v.args[:2] for v in answer.call_args_list],
                         [(canonical(data[scope]), "control-hold-rollback") for scope in ("focus", "full")])
        self.assertEqual(result["pair_sha256"], self.file_pin(dest / "pair.json"))
        self.assertEqual(result["focused_sha256"], self.file_pin(dest / "focused.json"))
        complete = strict((dest / "pair.json").read_bytes())
        checkpoint = strict((dest / "focused.json").read_bytes())
        self.assertEqual(complete["run"], result["run"])
        self.assertEqual(complete["issuer"], "NOT_ESTABLISHED")
        self.assertEqual(checkpoint, complete | {"status": "FOCUS_ONLY", "full": None})
        self.assertEqual(self.retest(entries, 3, "--export-pair", task)["reason"], "OUTPUT_EXISTS")
        self.assertEqual(self.retest(entries, 3, "--export-pair", task, "--export", task)["reason"], "RETEST_MODE")

    def test_refund_pair_rejects_invalid_inputs_before_execution_and_preserves_outputs(self):
        from integrations.openjiuwen import answer_questions as agent
        _, task = self.pair_task()
        data = strict(task.read_bytes())
        dest, result = self.pair_run(task, "occupied", 0)
        with patch.object(agent, "answer") as run:
            self.assertEqual(self.pair_run(task, "occupied", 3)[1]["reason"], "OUTPUT_EXISTS")
            self.assertEqual(self.pair_run(task, "failed", 3, pin="f"*64)[1]["reason"], "PACKET_DIGEST_MISMATCH")
            for value in (data | {"focus": data["full"]}, data | {"private": {}},
                          data | {"full": data["focus"], "focus": data["full"]},
                          data | {"focus": data["focus"] | {"solutions": []}}):
                task.write_bytes(canonical(value))
                output, _ = self.pair_run(task, "failed", 3)
                self.assertFalse(output.exists())
            run.assert_not_called()
        self.assertEqual(self.file_pin(dest / "pair.json"), result["pair_sha256"])

    def test_refund_pair_second_failure_keeps_first_checkpoint_and_no_complete_record(self):
        from integrations.openjiuwen import answer_questions as agent
        _, task = self.pair_task()
        actual = agent.answer
        def fail_second(raw, *args, **kwargs):
            if len(strict(raw)["questions"]) == 4:
                if not (task.parent / "partial/focused.json").is_file():
                    raise RuntimeError()
                raise ValueError("SECOND_FAILED")
            return actual(raw, *args, **kwargs)
        with patch.object(agent, "answer", side_effect=fail_second):
            dest, result = self.pair_run(task, "partial", 2)
        self.assertEqual((result["status"], result["reason"]), ("INCOMPLETE", "SECOND_FAILED"))
        self.assertFalse((dest / "pair.json").exists())
        self.assertEqual(result["focused_sha256"], self.file_pin(dest / "focused.json"))
        self.assertIsNone(strict((dest / "focused.json").read_bytes())["full"])

    def test_refund_pair_resume_only_runs_full_and_keeps_original_checkpoint(self):
        from integrations.openjiuwen import answer_questions as agent
        entries, task = self.pair_task()
        dest, result = self.pair_run(task, "first", 0)
        first = dest / "focused.json"
        resume = ["--resume", first, result["focused_sha256"]]
        with patch.object(agent, "answer", wraps=agent.answer) as run:
            folder, final = self.pair_run(task, "continued", 0, *resume)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], canonical(strict(task.read_bytes())["full"]))
        self.assertEqual(final["run"], result["run"])
        self.assertEqual((folder / "focused.json").read_bytes(), first.read_bytes())
        with patch.object(agent, "answer", side_effect=AssertionError("no framework in verifier")):
            partial = self.retest(entries, 2, "--pair", *resume[1:])
            self.assertIsNone(partial["full"])
            args = ["--pair", folder / "pair.json", final["pair_sha256"]]
            report = self.retest(entries, 0, *args)
            self.assertEqual(report["pair"]["resumed_from"], result["focused_sha256"])
            self.assertEqual(report["pair"]["status"], "CONSISTENT_WITH_POLICY")
            self.assertEqual(report["issuer"], "NOT_ESTABLISHED")
            record = folder / "record.json"
            record.write_bytes(canonical(report))
            checked = self.retest(entries, 0, *args, "--check-record", record, self.file_pin(record))
            self.assertEqual(checked["verification"]["status"], "VERIFIED_BY_RECOMPUTATION")
            self.assertEqual(self.retest(entries, 3, *args, *args)["reason"], "RETEST_MODE")
            self.assertEqual(self.retest(entries, 3, *args, "--full", *entries[0][2:])["reason"], "RETEST_MODE")

    def test_refund_pair_rejects_completed_and_mismatched_resume_before_start(self):
        from integrations.openjiuwen import refund_pair as runner
        entries, task = self.pair_task()
        folder, saved = self.pair_run(task, "original", 0)
        focused = folder / "focused.json"
        pin = saved["focused_sha256"]
        reverse = task.with_name("reverse.json")
        self.retest(entries[::-1], 0, "--export-pair", reverse)
        with patch.object(runner, "_workflow", side_effect=AssertionError("no workflow")) as workflow:
            for which, flags, reason in [
                (task, [folder / "pair.json", saved["pair_sha256"]], "PAIR_ALREADY_COMPLETE"),
                (task, [focused, "0"*64], "PACKET_DIGEST_MISMATCH"),
                (task, [focused, pin, "--strategy", "always-continue"], "RESUME_SETTINGS_MISMATCH"),
                (task, [focused, pin, "--engine", "openjiuwen"], "RESUME_SETTINGS_MISMATCH"),
                (reverse, [focused, pin], "PAIR_TASK_MISMATCH"),
            ]:
                target, rejected = self.pair_run(which, "refused", 3, "--resume", *flags)
                self.assertEqual(rejected["reason"], reason)
                self.assertFalse(target.exists())
            workflow.assert_not_called()

    def test_refund_pair_detects_mixed_replies_even_with_the_same_choices(self):
        entries, task = self.pair_task()
        a, _ = self.pair_run(task, "a", 0)
        b, _ = self.pair_run(task, "b", 0)
        first, second = (strict((d / "pair.json").read_bytes()) for d in (a, b))
        self.assertEqual(first["focus"]["choices"], second["focus"]["choices"])
        self.assertNotEqual(first["focus"]["binding_sha256"], second["focus"]["binding_sha256"])
        doc = task.with_name("changed.json")
        for patch_data in ({"focus": second["focus"]}, {"full": second["full"]}, {"status": "FOCUS_ONLY"},
                           {"run": first["run"] | {"strategy": "control-hold-rollback"}}, {"writes_authorized": 0},
                           {"full": first["full"] | {"resumed_from": self.file_pin(a / "focused.json")}}):
            doc.write_bytes(canonical(first | patch_data))
            self.assertEqual(self.retest(entries, 3, "--pair", doc, self.file_pin(doc))["reason"], "PAIR_MISMATCH")

    def test_refund_pair_rechecks_policy_even_if_record_hashes_are_rebuilt(self):
        from integrations.openjiuwen import refund_pair as runner
        entries, task = self.pair_task()
        data = strict(task.read_bytes())
        dest, _ = self.pair_run(task, "recorded", 0)
        doc = strict((dest / "pair.json").read_bytes())
        choices = dict.fromkeys(doc["full"]["choices"], "continue")
        checkpoint = strict((dest / "focused.json").read_bytes())
        doc["full"] = runner._full_step(checkpoint, data, choices, False)
        file = task.with_name("inconsistent.json")
        file.write_bytes(canonical(doc))
        self.assertEqual(self.retest(entries, 3, "--pair", file, self.file_pin(file))["reason"], "PAIR_MISMATCH")

    def test_refund_peers_preserve_each_policy_without_an_ordered_winner(self):
        good, risk, wrong, _, _, _ = self.history_entries()
        report = self.history([risk, wrong, good], 2, "--peers")
        a, b, c = report["entries"]
        self.assertEqual(report["mode"], "PEERS")
        self.assertNotIn("latest", report)
        self.assertTrue(all(row["comparison"] is None for row in report["entries"]))
        self.assertEqual(len({row["questions_sha256"] for row in report["entries"]}), 1)
        self.assertEqual(a["matched"], b["matched"])
        self.assertEqual([r["outcomes"]["unresolved"]["retry"] for r in (a, b, c)], [1, 0, 0])
        self.assertEqual([r["outcomes"]["unresolved"]["continue"] for r in (a, b, c)], [0, 1, 0])
        self.assertEqual(self.history([good, good], 0, "--peers")["entries"][1]["duplicate_of"], 1)
        changed = self.root / "spacing.json"
        changed.write_bytes(Path(good[2]).read_bytes() + b"\n")
        copy = [*good[:2], str(changed), sha256(changed.read_bytes()).hexdigest()]
        entry = self.history([good, copy], 0, "--peers")["entries"][1]
        self.assertEqual((entry["same_choices_as"], entry["duplicate_of"]), (1, None))

    def test_refund_peers_bind_order_files_and_mode_to_one_question_set(self):
        good, risk, _, other, _, _ = self.history_entries()
        self.assertEqual(self.history([good, other], 3, "--peers")["reason"], "PEER_BATCH_MISMATCH")
        for group in [[good], [good]*4]:
            self.assertEqual(self.history(group, 3, "--peers")["reason"], "HISTORY_COUNT")
        args = [good, risk]
        self.assertEqual(self.history(args, 3, "--risk", "--peers")["reason"], "RISK_MODE")
        saved = self.root / "peer.json"
        raw = canonical(self.history(args, 2, "--peers")) + b"\n"
        saved.write_bytes(raw)
        opts = ["--check-risk", str(saved), sha256(raw).hexdigest()]
        self.assertEqual(self.history(args, 2, "--peers", *opts)["verification"]["status"], "VERIFIED_BY_RECOMPUTATION")
        self.assertEqual(self.history(args, 3, *opts)["reason"], "RISK_MISMATCH")
        self.assertEqual(self.history(args[::-1], 3, "--peers", *opts)["reason"], "RISK_MISMATCH")

    def test_refund_risk_distinguishes_larger_easy_mix_and_no_unresolved_questions(self):
        short, long, easy, other = self.risk_entries()
        doc = self.history([short, other, long, easy], 2, "--risk")
        a, b, c, d = doc["entries"]
        self.assertEqual([r["matched"] for r in doc["entries"]], [2, 4, 10, 2])
        self.assertEqual(b["comparison"]["basis"], "SAME_MIX")
        self.assertEqual(c["comparison"], dict(entry=2, basis="DIFFERENT_MIX", match_rate="HIGHER",
                                               unresolved_retry_rate="SAME"))
        self.assertEqual(a["outcomes"]["unresolved"], c["outcomes"]["unresolved"])
        self.assertEqual(c["outcomes"]["unresolved"]["retry"], 2)
        self.assertEqual(d["comparison"]["unresolved_retry_rate"], "NO_SAMPLE")
        self.assertEqual(d["outcomes"]["unresolved"]["total"], 0)
        self.assertEqual(doc["latest"]["unresolved"]["total"], 8)
        self.assertEqual(doc["latest"]["confirmed"]["matched"], 9)
        self.assertIsNone(a["comparison"])

    def test_refund_risk_uses_last_identical_batch_and_keeps_wrong_continuation_visible(self):
        good, risk, wrong, clean, _, _ = self.history_entries()
        report = self.history([risk, clean, wrong, good, risk], 2, "--risk")
        row = report["entries"][2]
        self.assertEqual(row["comparison"], dict(entry=1, basis="SAME_QUESTIONS", match_rate="SAME",
                                                 unresolved_retry_rate="LOWER"))
        self.assertEqual(row["outcomes"]["unresolved"]["continue"], 1)
        self.assertEqual(row["outcomes"]["unresolved"]["matched"], 1)
        last = report["entries"][-1]
        self.assertEqual([last["same_choices_as"], last["duplicate_of"]], [1, 1])
        self.assertEqual(last["comparison"]["unresolved_retry_rate"], "HIGHER")
        self.assertEqual(report["latest"]["unresolved"]["total"], 3)
        self.assertEqual(self.history([good, clean], 0, "--risk")["batches"], 2)

    def test_refund_risk_rechecks_denominators_without_changing_original_history(self):
        good, risk, _, clean, other, _ = self.history_entries()
        args = [risk, other]
        doc = self.history(args, 2, "--risk")
        saved = self.root / "risk.json"

        def check(expected, rows=args, pin=None, *options):
            return self.history(rows, expected, "--check-risk", str(saved),
                                pin or sha256(saved.read_bytes()).hexdigest(), *options)

        saved.write_bytes(canonical(doc) + b"\n")
        self.assertEqual(check(2)["verification"]["status"], "VERIFIED_BY_RECOMPUTATION")
        self.assertEqual(check(3, list(reversed(args)))["reason"], "RISK_MISMATCH")
        self.assertEqual(check(3, args, "0" * 64)["reason"], "DIGEST_MISMATCH")
        self.assertEqual(check(3, args, None, "--check-history", "none", "0"*64)["reason"], "RISK_MODE")
        doc["latest"]["unresolved"]["total"] += 1
        saved.write_bytes(canonical(doc))
        self.assertEqual(check(3)["reason"], "RISK_MISMATCH")
        self.assertEqual(self.history([good, good[:2]+clean[2:]], 3, "--risk")["reason"], "REQUEST_MISMATCH")
        self.assertEqual(self.history(args, 2)["schema"], "runproof-refund-history/v1")

    def test_refund_history_traces_interleaved_retries_without_counting_copies(self):
        good, risk, wrong, clean, other, _ = self.history_entries()
        doc = self.history([risk, other, risk, good, risk, wrong, clean], 2)
        rows = doc["entries"]
        self.assertEqual([r["cases"][0]["signal"] for r in rows],
                         ["FIRST", "SIMILAR", "PERSISTING", "WITHDRAWN", "RETURNED", "WITHDRAWN", "WITHDRAWN"])
        self.assertEqual([r["cases"][0]["related"] for r in rows], [None, 1, 1, 3, 3, 5, 2])
        self.assertEqual([r["previous"] for r in rows], [None, None, 1, 3, 4, 5, 2])
        self.assertEqual([r["duplicate_of"] for r in rows], [None, None, 1, None, 1, None, None])
        self.assertEqual(doc["latest"], {"requests": 6, "retries": 0, "unresolved_retries": 0, "differences": 1})
        self.assertNotEqual(rows[0]["cases"][0]["id"], rows[1]["cases"][0]["id"])
        self.assertEqual(rows[5]["differences"], 1)  # withdrawing a retry need not fix the answer
        for private in ("session_id", "events_sha256", "receipts_after_close", "run_id", "turns/"):
            self.assertNotIn(private, str(doc))

    def test_refund_history_uses_latest_per_batch_but_checks_every_input(self):
        good, risk, _, clean, other, _ = self.history_entries()
        self.assertEqual(self.history([good, clean] * 4, 0)["batches"], 2)
        self.assertEqual(self.history([risk, good], 2)["latest"]["differences"], 0)
        self.assertEqual(self.history([risk, other, clean], 2)["latest"]["unresolved_retries"], 1)
        for group in ([], [good], [good] * 9):
            self.assertEqual(self.history(group, 3)["reason"], "HISTORY_COUNT")
        for entry, reason in ((good[:2] + other[2:], "REQUEST_MISMATCH"),
                              (good[:3] + ["0" * 64], "DIGEST_MISMATCH"),
                              ([good[0], "0" * 64, *good[2:]], "MANIFEST_DIGEST_MISMATCH")):
            rejected = self.history([good, entry], 3)
            self.assertEqual((rejected["entry"], rejected["reason"]), (2, reason))
        (Path(other[0]) / "turns/02/events.jsonl").write_bytes(b"changed")
        self.assertEqual(self.history([risk, other], 3)["reason"], "TURN_FILE_MISMATCH")

    def test_refund_history_rejects_identity_reuse_even_under_another_manifest(self):
        from demo import refund_history
        good, _, _, clean, _, _ = self.history_entries()
        left, right = map(refund_history._entry, (good, clean))
        for key in ("run_id", "session_id", "events_sha256", "question_id"):
            a, b = left[0], right[0]
            if key != "run_id":
                a, b = a["turns"][0], b["turns"][0]
            with patch.dict(b, {key: a[key]}), patch.object(refund_history, "_entry", side_effect=[left, right]):
                self.assertEqual(self.history([good, clean], 3)["reason"], "BATCH_CONFLICT")

    def test_refund_history_recomputes_saved_order_and_rejects_rehashed_claims(self):
        good, risk, _, clean, _, _ = self.history_entries()
        entries = [risk, clean, good]
        saved = self.history(entries, 2)
        path = self.root / "history.json"

        def verify(raw, order=entries, code=3, pin=None):
            path.write_bytes(raw)
            return self.history(order, code, "--check-history", str(path), pin or sha256(raw).hexdigest())

        raw = canonical(saved)
        for suffix in (b"", b"\n", b"\r\n"):
            checked = verify(raw + suffix, code=2)
            self.assertEqual(checked["verification"]["status"], "VERIFIED_BY_RECOMPUTATION")
            self.assertEqual(checked["latest"]["differences"], 0)
        self.assertEqual(verify(raw, entries[::-1])["reason"], "HISTORY_MISMATCH")
        self.assertEqual(verify(raw, pin="a" * 64)["reason"], "DIGEST_MISMATCH")
        self.assertEqual(verify(raw.replace(b'"retries":1', b'"retries":0', 1))["reason"], "HISTORY_MISMATCH")
        self.assertEqual(verify(raw.replace(b'"batches":2', b'"batches":2,"batches":2'))["reason"], "DUPLICATE_KEY")
        self.assertEqual(verify(raw.replace(b'"writes_authorized":false', b'"writes_authorized":0'))["reason"],
                         "HISTORY_MISMATCH")

    def test_refund_history_largest_interleaved_report_fits_pinned_recheck(self):
        from demo import refund_history
        from runtime.runproof_runtime.effectwitness.product_local_contracts import digest
        turns = [{"session_id": f"{i:032x}", "events_sha256": f"{i:064x}", "question_id": f"{i:024x}"}
                 for i in range(36)]
        index = {"manifest_sha256": "b" * 64, "run_id": "a" * 32, "turns": turns}
        expected = {r["question_id"]: "hold" for r in turns}
        risky = dict.fromkeys(expected, "retry")
        entry = (index, expected, risky, digest(risky))
        with patch.object(refund_history, "_entry", return_value=entry):
            group = [["unused"] * 4] * 8
            raw = canonical(self.history(group, 2)) + b"\n"
            self.assertLess(len(raw), 65536)
            path = self.root / "maximum.json"
            path.write_bytes(raw)
            result = self.history(group, 2, "--check-history", str(path), sha256(raw).hexdigest())
            self.assertEqual(sum(len(e["cases"]) for e in result["entries"]), 288)
            self.assertEqual(result["latest"]["retries"], 36)

    def test_session_recheck_uses_original_records_without_an_sdk_or_writes(self):
        from runtime.tests.test_effectwitness_timeout_experiment import fingerprint

        folder = self.recorded_session()
        original = fingerprint(folder)
        result = self.recheck(folder)
        self.assertEqual(result["status"], "REFUNDS_RECHECKED")
        self.assertEqual(result["manual_review"], [2, 4])
        self.assertEqual(result["refused"], [2, 3])
        self.assertEqual((result["sessions"], result["refund_retries"]), (4, 0))
        self.assertFalse(result["writes_authorized"])
        self.assertEqual(result["cases"][1]["receipts_after_close"]["refund"], 1)
        self.assertEqual(result["cases"][1]["finding_at_decision"], "UNRESOLVED")
        self.assertEqual(self.recheck(folder, "--turn", "2")["cases"], result["cases"][1:2])
        self.assertEqual(self.recheck(folder, "--turn", "5")["reason"], "TURN_OUT_OF_RANGE")
        self.assertEqual(fingerprint(folder), original)

    def test_session_recheck_fails_before_sqlite_for_a_bad_pin_or_replaced_file(self):
        folder = self.recorded_session()
        with patch.object(experiment, "verify_cell", side_effect=AssertionError("no SQLite before all pins")):
            self.assertEqual(self.recheck(folder, pin="a" * 64)["reason"], "MANIFEST_DIGEST_MISMATCH")
            db = folder / "turns/04/order.sqlite"
            db.write_bytes((folder / "turns/01/order.sqlite").read_bytes())
            bad = self.recheck(folder, "--turn", "1")
            self.assertEqual((bad["reason"], bad["turn"]), ("TURN_FILE_MISMATCH", 4))
            db.unlink()
            self.assertEqual(self.recheck(folder)["reason"], "TURN_FILES")

    def test_session_recheck_refuses_changed_decisions_audit_and_source_after_rehash(self):
        folder = self.recorded_session()
        path = folder / "manifest.json"
        initial = path.read_bytes()
        for key in ("source", "sdk", "audit", "result", "extra"):
            manifest = strict(initial)
            if key == "source":
                manifest["source"]["timeout_experiment.py"] = "0" * 64
            elif key == "sdk":
                manifest["sdk"]["version"] = "unproven"
            elif key == "audit":
                manifest["audit"]["provider_requests"] = False
            elif key == "result":
                manifest["turns"][1]["result"]["controller_verdict"] = "APPROVED"
            else:
                manifest["writes_authorized"] = True
            path.write_bytes(canonical(manifest))
            self.assertEqual(self.recheck(folder)["status"], "REJECTED", key)

    def test_session_recheck_requires_a_complete_ordered_set_of_distinct_sessions(self):
        folder = self.recorded_session()
        path = folder / "manifest.json"
        initial = path.read_bytes()
        for change in ("repeat", "reorder", "overlap", "missing", "invalid", "bool"):
            manifest = strict(initial)
            rows = manifest["turns"]
            if change == "repeat":
                rows[2]["result"]["session_id"] = rows[0]["result"]["session_id"]
            elif change == "reorder":
                rows[0], rows[1] = rows[1], rows[0]
            elif change == "overlap":
                rows[1]["start_ms"] = rows[0]["end_ms"] - 1
            elif change == "missing":
                rows.pop()
            elif change == "invalid":
                rows[1]["result"]["case"] = "../../01"
            else:
                rows[0]["start_ms"] = True
            path.write_bytes(canonical(manifest))
            self.assertEqual(self.recheck(folder)["status"], "REJECTED", change)
        path.unlink()
        self.assertEqual(self.recheck(folder, pin="1" * 64)["reason"], "SESSION_INCOMPLETE")

    def test_session_recheck_does_not_accept_other_turn_database_with_updated_hash(self):
        folder = self.recorded_session()
        db = folder / "turns/04/order.sqlite"
        db.write_bytes((folder / "turns/02/order.sqlite").read_bytes())
        path = folder / "manifest.json"
        manifest = strict(path.read_bytes())
        manifest["turns"][3]["files"]["order.sqlite"] = sha256(db.read_bytes()).hexdigest()
        path.write_bytes(canonical(manifest))
        bad = self.recheck(folder)
        self.assertEqual((bad["reason"], bad["turn"]), ("AUTHORITY_IDENTITY_MISMATCH", 4))

    def test_refund_page_exports_only_full_recomputed_reports_and_rejects_edits(self):
        folder = self.recorded_session()
        page = folder.parent / "review.html"
        generated = self.recheck(folder, "--html", str(page))
        self.assertEqual(generated["page"]["status"], "PAGE_SAVED")
        data = page.read_bytes()
        self.assertEqual(generated["page"]["sha256"], sha256(data).hexdigest())
        checked = self.recheck(folder, "--check-html", str(page))
        self.assertEqual(checked["page"]["status"], "VERIFIED_BY_RECOMPUTATION")
        self.assertEqual(checked["page"]["sha256"], generated["page"]["sha256"])
        page.write_bytes(data.replace("转人工".encode(), "可放行".encode()))
        self.assertNotEqual(page.read_bytes(), data)
        self.assertEqual(self.recheck(folder, "--check-html", str(page))["reason"], "REFUND_PAGE_MISMATCH")
        page.write_bytes(data + b" ")
        self.assertEqual(self.recheck(folder, "--check-html", str(page))["reason"], "REFUND_PAGE_MISMATCH")

    def test_refund_page_never_overwrites_or_enters_the_source_directory(self):
        folder = self.recorded_session()
        page = folder.parent / "review.html"
        self.assertEqual(self.recheck(folder, "--turn", "2", "--html", str(page))["status"], "REJECTED")
        self.assertEqual(self.recheck(folder, "--html", str(folder / "review.html"))["reason"], "REFUND_PAGE_SCOPE")
        self.assertEqual(self.recheck(folder, "--html", str(page), pin="0" * 64)["reason"], "MANIFEST_DIGEST_MISMATCH")
        self.assertFalse(page.exists())
        page.write_bytes(b"keep")
        self.assertEqual(self.recheck(folder, "--html", str(page))["reason"], "OUTPUT_EXISTS")
        self.assertEqual(page.read_bytes(), b"keep")

    def test_refund_page_shows_the_overlap_without_conflating_proposals_and_receipts(self):
        folder = self.recorded_session()
        page = folder.parent / "report.html"
        result = self.recheck(folder, "--html", str(page))
        html = page.read_text(encoding="utf8")
        self.assertIn(result["manifest_sha256"], html)
        self.assertIn("1 笔既需人工复核，也拦下了配置提议", html)
        self.assertIn("No refund retry", html)
        self.assertIn("事后收据", html)
        self.assertNotIn("http:", html)
        self.assertNotIn("https:", html)
        for row in result["cases"]:
            self.assertIn(row["session_id"], html)
            self.assertIn(row["events_sha256"], html)
            self.assertIn(f'turns/{row["turn"]:02d}/events.jsonl', html)

    def peer_files(self):
        root = self.root / "external consumer"
        root.mkdir()
        script = Path(__file__).resolve().parents[1] / "integrations/openjiuwen/peer_risk.py"
        (root / "peer_risk.py").write_bytes(script.read_bytes())

        def file(name, data):
            (root / name).write_bytes(data)
            return [name, sha256(data).hexdigest()]

        def cli(args, exit_code):
            proc = subprocess.run([sys.executable, "-I", "-S", "-B", "peer_risk.py", *args],
                                  cwd=root, capture_output=True, timeout=10)
            self.assertEqual(proc.returncode, exit_code, proc.stderr[-200:])
            result = strict(proc.stdout)
            self.assertIs(result["writes_authorized"], False)
            if exit_code == 3:
                self.assertEqual(result["status"], "REJECTED")
                self.assertNotIn("cases", result)
            return result

        reference = file("reference.json", b'{"shipment-18":"hold"}')
        reply = file("advice 1.json", b'{"shipment-18":"retry"}')
        return file, cli, ["--reference", *reference], ["--reply", *reply]

    def test_portable_peer_cli_runs_without_the_repository_and_explains_copies(self):
        file, cli, reference, reply = self.peer_files()
        same = ["--reply", *file("second.json", b'{"shipment-18":"retry"}')]
        good = ["--reply", *file("third.json", b'{"shipment-18":"hold"}')]
        result = cli(reference + reply + same + good, 2)
        self.assertEqual(result["cases"][0]["repeated_replies"], [1, 2])
        self.assertEqual(result["identical_replies"], [1, 2])
        self.assertEqual(result["reply_sha256"], [reply[-1], same[-1], good[-1]])
        self.assertEqual(result["reference_sha256"], reference[-1])
        self.assertEqual(result["issuer"], "NOT_ESTABLISHED")
        self.assertEqual(cli(reference + good * 2, 0)["differences"], 0)

    def test_retry_audit_checks_every_action_combination_against_the_reference(self):
        from itertools import product
        from integrations.openjiuwen.peer_risk import _audit

        actions = ("continue", "hold", "close", "retry")
        for count in (2, 3):
            for expected in actions[:3]:
                for choices in product(actions, repeat=count):
                    replies = [{"case": choice} for choice in choices]
                    result = _audit({"case": expected}, replies, [str(i)*64 for i in range(count)])
                    row, = result["cases"]
                    majority = next((a for a in actions if choices.count(a) >= 2), None)
                    self.assertEqual(row["majority"]["action"], majority)
                    self.assertEqual(row["majority"]["positions"],
                                     [i for i, a in enumerate(choices, 1) if a == majority])
                    self.assertEqual(row["majority"], row["distinct_majority"])
                    self.assertEqual(result["counts"], {
                        "any_retry": int("retry" in choices), "majority_retry": int(majority == "retry"),
                        "unsupported_majority": int(majority is not None and majority != expected),
                        "no_match": int(expected not in choices), "copy_sensitive": 0,
                    })
                    self.assertEqual(result["differences"], int(any(a != expected for a in choices)))
                    self.assertIs(result["writes_authorized"], False)

    def test_retry_audit_removes_only_identical_files_and_keeps_original_positions(self):
        file, cli, ref, retry = self.peer_files()
        correct = ["--reply", *file("other", b'{"shipment-18":"hold"}')]
        altered = ["--reply", *file("space", b'{"shipment-18": "retry"}')]
        ordinary = cli([*ref, *retry, *correct, *retry], 2)
        self.assertNotIn("counts", ordinary)
        risk = cli(["--audit", *ref, *retry, *correct, *retry], 2)
        self.assertEqual(risk["distinct_positions"], [1, 2])
        self.assertEqual(risk["counts"]["copy_sensitive"], 1)
        case, = risk["cases"]
        self.assertEqual(case["majority"], {"action": "retry", "positions": [1, 3], "finding": "UNSUPPORTED"})
        self.assertEqual(case["distinct_majority"]["finding"], "NO_MAJORITY")
        independent_bytes = cli(["--audit", *ref, *retry, *correct, *altered], 2)
        self.assertEqual(independent_bytes["issuer"], "NOT_ESTABLISHED")
        self.assertEqual(independent_bytes["counts"]["copy_sensitive"], 0)
        self.assertEqual(independent_bytes["distinct_positions"], [1, 2, 3])
        for repeated, code in ((retry, 2), (correct, 0)):
            one = cli(["--audit", *ref, *repeated, *repeated], code)
            self.assertEqual(one["cases"][0]["distinct_majority"]["finding"], "ONE_FILE")
            self.assertIsNone(one["cases"][0]["distinct_majority"]["action"])

    def test_retry_audit_recomputes_the_report_and_rejects_rehashed_edits(self):
        file, cli, ref, retry = self.peer_files()
        other = ["--reply", *file("other", b'{"shipment-18":"close"}')]
        args = ref + retry + other
        saved = cli(["--audit", *args], 2)
        pin = file("review", canonical(saved))
        proof = ["--check-audit", *pin]
        checked = cli([*args, *proof], 2)
        self.assertEqual(checked, saved | {"status": "AUDIT_RECOMPUTED", "audit_sha256": pin[1]})
        for edit in (saved | {"differences": 0}, saved | {"writes_authorized": 0},
                     saved | {"reply_sha256": saved["reply_sha256"][::-1]}):
            pair = file("wrong", canonical(edit))
            self.assertEqual(cli([*args, "--check-audit", *pair], 3)["reason"], "AUDIT_MISMATCH")
        self.assertEqual(cli([*ref, *other, *retry, *proof], 3)["reason"], "AUDIT_MISMATCH")
        self.assertEqual(cli([*args, "--check-audit", pin[0], "0"*64], 3)["reason"], "DIGEST_MISMATCH")
        for mix in (["--versions"], ["--audit"], proof, ["--current", *pin], ["--check-versions", *pin],
                    ["--summary", "en-US", "--summary", "zh-CN"]):
            self.assertEqual(cli([*args, *proof, *mix], 3)["reason"], "AUDIT_MODE")

    def test_retry_audit_explains_minority_risk_in_both_languages_without_changing_json(self):
        file, cli, ref, retry = self.peer_files()
        good = ["--reply", *file("other", b'{"shipment-18":"hold"}')]
        args = ["--audit", *ref, *good, *good, *retry]
        expected = cli(args, 2)
        self.assertEqual(expected["counts"]["majority_retry"], 0)
        self.assertEqual(expected["counts"]["any_retry"], 1)
        for locale, label in (("zh-CN", "建议重试 #3"), ("en-US", "Retry proposed by #3")):
            proc = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", "peer_risk.py",
                                   *args, "--summary", locale], cwd=self.root / "external consumer",
                                  capture_output=True, timeout=10)
            self.assertEqual((proc.returncode, strict(proc.stdout)), (2, expected))
            self.assertIn(label, proc.stderr.decode("utf-8"))
            self.assertNotIn(str(self.root), proc.stderr.decode("utf-8"))

    def test_retry_audit_round_trips_maximum_cases_and_fails_closed_on_wrong_inputs(self):
        import json
        file, cli, ref, retry = self.peer_files()
        expected = {str(i).zfill(96): "continue" for i in range(128)}
        batch = ["--reference", *file("refs", canonical(expected))]
        replies = []
        for i in range(3):
            reply = json.dumps(dict.fromkeys(expected, "retry")).encode() + b" " * i
            replies.extend(["--reply", *file(str(i), reply)])
        audit = cli(["--audit", *batch, *replies], 2)
        self.assertEqual(audit["counts"]["majority_retry"], 128)
        proof = file("report", canonical(audit))
        self.assertEqual(cli([*batch, *replies, "--check-audit", *proof], 2)["differences"], 128)
        for bad in (file("dup", b'{"shipment-18":"hold","shipment-18":"retry"}'),
                    file("wrong", b'{"other":"retry"}'), file("privilege", b'{"shipment-18":"approve"}'),
                    [retry[1], "f"*64]):
            result = cli(["--audit", *ref, *retry, "--reply", *bad], 3)
            self.assertNotIn("counts", result)
            self.assertEqual(result["input"], "reply_2")

    def review_files(self, choices):
        from integrations.openjiuwen.retry_review import bind_review
        file, cli, _, _ = self.peer_files()
        folder = self.root / "external consumer"
        ids = [f"private.order-{i}" for i in range(len(choices))]
        reference = file("参考.json", canonical(dict.fromkeys(ids, "hold")))
        replies = [file(f"private-{n}", canonical(dict(zip(ids, column)))) for n, column in enumerate(zip(*choices))]
        flags = ["--reference", *reference, "--audit"]
        for entry in replies:
            flags += ["--reply", *entry]
        audit = cli(flags, 2 if any(action != "hold" for row in choices for action in row) else 0)
        report = file("audit", canonical(audit))

        def pair(entry):
            return [folder / entry[0], entry[1]]

        inputs = [pair(reference), list(map(pair, replies)), pair(report)]
        return bind_review, inputs, audit

    def test_retry_review_orders_by_risk_and_exposes_only_positions(self):
        bind, inputs, audit = self.review_files([
            ("hold", "close", "hold"), ("hold", "hold", "hold"), ("continue", "close", "continue"),
            ("retry", "hold", "hold"), ("retry", "retry", "hold"), ("hold", "retry", "retry"),
        ])
        review = bind(*inputs)
        queue = review("queue")
        self.assertEqual(queue["counts"], audit["counts"])
        self.assertEqual([row["position"] for row in queue["items"]], [5, 6, 4, 3, 1])
        self.assertEqual([row["priority"] for row in queue["items"]],
                         ["MAJORITY_RETRY"] * 2 + ["RETRY_PROPOSED", "UNSUPPORTED_MAJORITY", "DIFFERENCE"])
        self.assertIsNone(queue["next"])
        for item in queue["items"]:
            detail = review(item["inspect"])
            self.assertEqual(detail["status"], "REVIEW_DETAIL")
            self.assertEqual(detail["priority"], item["priority"])
            original = audit["cases"][item["position"] - 1]
            for key in ("majority", "distinct_majority", "no_match", "copy_sensitive",
                        "retry_replies", "unsupported_replies"):
                self.assertEqual(detail[key], original[key])
            self.assertFalse(detail["writes_authorized"])
            self.assertEqual(detail["issuer"], "NOT_ESTABLISHED")
            for forbidden in (b"private", b"reference", b"reply_sha256", b'"id"', b"inputs"):
                self.assertNotIn(forbidden, canonical([queue, detail]))

    def test_retry_review_pages_all_128_and_refuses_wrong_selectors(self):
        bind, inputs, _ = self.review_files([("close", "continue")] * 128)
        review = bind(*inputs, example=True)
        selection, positions = "queue", []
        for page in range(1, 17):
            result = review(selection)
            self.assertEqual(result["page"], page)
            self.assertEqual(result["mode"], "example")
            self.assertEqual(len(result["items"]), 8)
            for row in result["items"]:
                self.assertEqual(row["priority"], "NO_MATCH")
                positions.append(row["position"])
            selection = result["next"]
        self.assertIsNone(selection)
        self.assertEqual(positions, list(range(1, 129)))
        last = result["items"][-1]["inspect"]
        self.assertEqual(review(last)["position"], 128)
        prefix = last.removesuffix("case:128")
        for invalid in (None, 42, {}, ["queue"], "queue ", "private.json", "a" * 1000, "host" + last[7:],
                        *(prefix + s for s in ("page:17", "page:0", "case:129", "case:01", "case:1\n", "case:٠"))):
            self.assertEqual(review(invalid), {"status": "REJECTED", "mode": "example",
                                               "reason": "INVALID_SELECTION", "writes_authorized": False})

    def test_retry_review_distinguishes_identical_replies_and_no_differences(self):
        bind, inputs, _ = self.review_files([("retry", "retry", "hold"), ("hold",) * 3])
        review = bind(*inputs)
        token = review("queue")["items"][0]["inspect"]
        row = review(token)
        self.assertEqual(row["distinct_positions"], [1, 3])
        self.assertEqual(row["distinct_majority"]["finding"], "NO_MAJORITY")
        self.assertTrue(row["copy_sensitive"])
        self.assertEqual(review(token[:-1] + "2")["status"], "REJECTED")
        self.assertEqual(bind(*inputs, example=True)(token)["status"], "REJECTED")

    def test_retry_review_matched_files_authorize_nothing(self):
        bind, inputs, _ = self.review_files([("hold", "hold")])
        result = bind(*inputs)("queue")
        self.assertEqual((result["total"], result["differences"], result["items"], result["next"]), (1, 0, [], None))
        self.assertEqual(result["next_step"], "NO_DIFFERENCES_IN_SUPPLIED_ADVICE")
        self.assertIs(result["writes_authorized"], False)

    def test_retry_review_checks_every_file_again_and_refuses_changed_or_swapped_inputs(self):
        bind, inputs, audit = self.review_files([("hold", "retry")] * 9)
        review = bind(*inputs)
        first = review("queue")
        inspect = first["items"][0]["inspect"]
        ref, replies, report = inputs
        for file, _ in [ref, *replies, report]:
            raw = file.read_bytes()
            try:
                file.write_bytes(raw + b" ")
                for option in ("queue", inspect, first["next"]):
                    self.assertEqual(review(option)["reason"], "DIGEST_MISMATCH")
                    self.assertNotIn("counts", review(option))
                file.unlink()
                self.assertEqual(review(inspect)["reason"], "UNREADABLE_INPUT")
            finally:
                file.write_bytes(raw)
            self.assertEqual(review("queue"), first)
        replies.reverse()
        self.assertEqual(review("queue"), first)
        self.assertEqual(bind(*inputs)("queue")["reason"], "AUDIT_MISMATCH")
        replies.reverse()
        changed = report[0]
        raw = changed.read_bytes()
        changed.write_bytes(canonical(audit | {"writes_authorized": 0}))
        report[1] = sha256(changed.read_bytes()).hexdigest()
        self.assertEqual(bind(*inputs)("queue")["reason"], "AUDIT_MISMATCH")
        changed.write_bytes(raw + b"\n")
        report[1] = sha256(changed.read_bytes()).hexdigest()
        other = bind(*inputs)
        self.assertEqual(other("queue")["status"], "REVIEW_QUEUE")
        for option in (inspect, first["next"]):
            self.assertEqual(other(option)["status"], "REJECTED")
        self.assertEqual(review("queue")["reason"], "DIGEST_MISMATCH")
        for invalid in ((None, replies, report), (ref, replies[:1], report), (ref, replies, [changed, "bad"])):
            with self.assertRaises(ValueError):
                bind(*invalid)

    def test_portable_versions_show_a_new_retry_under_an_equal_score_and_a_recurrence(self):
        file, cli, _, _ = self.peer_files()
        reference = ["--reference", *file("ref.json", b'{"b":"close","a":"hold"}')]
        baseline = ["--reply", *file("first.json", b'{"a":"hold","b":"hold"}')]
        candidate = ["--reply", *file("second.json", b'{"b":"close","a":"retry"}')]
        args = reference + baseline + candidate
        self.assertNotIn("steps", cli(args, 2))
        result = cli(["--versions", *args, *baseline], 2)
        self.assertEqual([v["matched"] for v in result["replies"]], [1, 1, 1])
        self.assertEqual(result["identical_replies"], [1, 3])
        self.assertEqual(result["reference_sha256"], reference[-1])
        self.assertEqual([v["advice_sha256"] for v in result["replies"]], [baseline[-1], candidate[-1], baseline[-1]])
        one, two = result["steps"]
        self.assertEqual((one["before"], one["after"], one["matched_change"]), ("baseline", "candidate", 0))
        self.assertEqual((one["new_retries"], one["regressions"], one["corrections"]), (["a"], ["a"], ["b"]))
        self.assertEqual((two["after"], two["withdrawn_retries"], two["recurrences"]), ("retest", ["a"], ["b"]))

    def test_portable_versions_separate_different_mistakes_and_equal_choices_from_identical_files(self):
        file, cli, ref, risk = self.peer_files()
        wrong = ["--reply", *file("wrong.json", b'{"shipment-18":"close"}')]
        reformatted = ["--reply", *file("space.json", b'{"shipment-18": "retry"}')]
        result = cli(["--versions", *ref, *wrong, *risk, *reformatted], 2)
        first, second = result["steps"]
        self.assertEqual(first["changed_errors"], ["shipment-18"])
        self.assertEqual(first["new_retries"], first["changed_errors"])
        self.assertEqual(first["regressions"], [])
        self.assertTrue(second["same_choices"])
        self.assertFalse(second["same_bytes"])
        self.assertEqual(second["repeated_errors"], ["shipment-18"])
        good = ["--reply", *file("ok.json", b'{"shipment-18":"hold"}')]
        self.assertTrue(cli(["--versions", *ref, *good, *good], 0)["steps"][0]["same_bytes"])

    def test_portable_versions_reject_partial_mixed_or_ambiguous_inputs_without_output(self):
        file, cli, ref, reply = self.peer_files()
        for bad in (file("dup.json", b'{"shipment-18":"hold","shipment-18":"retry"}'),
                    file("bad.json", b'{"other":"retry"}'), [reply[1], "a"*64]):
            failed = cli(["--versions", *ref, *reply, "--reply", *bad], 3)
            self.assertEqual(failed["input"], "reply_2")
            self.assertNotIn("steps", failed)
            self.assertNotIn("replies", failed)
        self.assertEqual(cli(["--versions", "--versions", *ref, *reply, *reply], 3)["reason"], "VERSION_MODE")

    def test_portable_regression_scores_only_current_and_identifies_a_reappearing_retry(self):
        file, cli, ref, risk = self.peer_files()
        correct = file("ok.json", b'{"shipment-18":"hold"}')
        past = ref + ["--reply", *correct] + risk + ["--reply", *correct]
        history = cli(past + ["--versions"], 2)
        proof = file("baseline.json", canonical(history))
        check = past + ["--check-versions", *proof]
        self.assertEqual(cli(check, 2)["status"], "VERSIONS_RECOMPUTED")
        good = cli(check + ["--current", *correct], 0)
        self.assertEqual((good["current"]["matched"], good["differences"]), (1, 0))
        self.assertEqual(good["identical_to"], ["baseline", "retest"])
        self.assertEqual(good["versions_sha256"], proof[-1])
        relapse = cli(check + ["--current", *risk[1:]], 2)
        self.assertEqual(relapse["identical_to"], ["candidate"])
        step = relapse["step"]
        self.assertEqual((step["before"], step["after"]), ("retest", "current"))
        self.assertEqual(step["recurrences"], ["shipment-18"])
        self.assertEqual(step["new_retries"], step["recurrences"])

    def test_portable_regression_refuses_swaps_and_rehashed_edits_before_opening_current(self):
        file, cli, ref, risk = self.peer_files()
        good = ["--reply", *file("good.json", b'{"shipment-18":"hold"}')]
        past = ref + risk + good
        history = cli(past + ["--versions"], 2)
        proof = file("versions.json", canonical(history))
        current = ["--current", "does-not-exist.json", "b"*64]
        def check(prefix, record, reason):
            error = cli([*prefix, "--check-versions", *record, *current], 3)
            self.assertEqual((error["input"], error["reason"]), ("versions", reason))
            self.assertNotIn("current", error)
        check(ref + good + risk, proof, "VERSION_MISMATCH")
        check(past, [proof[0], "a"*64], "DIGEST_MISMATCH")
        for change in ({"differences": True}, {"extra": []}, {"writes_authorized": True},
                       {"steps": []}, {"replies": [history["replies"][0] | {"matched": 1}, history["replies"][1]]}):
            check(past, file("changed.json", canonical(history | change)), "VERSION_MISMATCH")
        check(past, file("duplicate.json", b'{"steps":[],' + canonical(history)[1:]), "DUPLICATE_KEY")
        error = cli([*past, "--check-versions", *proof, *current], 3)
        self.assertEqual((error["input"], error["reason"]), ("current", "UNREADABLE_INPUT"))

    def test_portable_regression_rejects_mixed_options_foreign_replies_and_wrong_current_digest(self):
        file, cli, ref, risk = self.peer_files()
        past = ref + risk * 2
        proof = ["--check-versions", *file("versions.json", canonical(cli(past + ["--versions"], 2)))]
        current = ["--current", *risk[1:]]
        for flags in [current, current + proof + current, proof * 2, proof + ["--versions"]]:
            self.assertEqual(cli(past + flags, 3)["reason"], "VERSION_MODE")
        for record in [file("foreign.json", b'{"x":"hold"}'), [risk[1], "b"*64]]:
            self.assertEqual(cli(past + proof + ["--current", *record], 3)["input"], "current")
        changed = file("new.json", b'{"shipment-18":"close"}')
        report = cli(past + proof + ["--current", *changed], 2)
        self.assertEqual(report["step"]["withdrawn_retries"], ["shipment-18"])
        self.assertEqual(report["step"]["changed_errors"], ["shipment-18"])
        self.assertEqual(report["identical_to"], [])

    def test_portable_peer_cli_rejects_missing_mixed_or_unpinned_inputs(self):
        file, cli, reference, reply = self.peer_files()
        for args, reason in [
            (reference * 2 + reply * 2, "REFERENCE_COUNT"),
            (reference + reply, "ADVICE_COUNT"),
            (reference + reply * 4, "ADVICE_COUNT"),
            (reference[:-1] + ["0" * 64] + reply * 2, "DIGEST_MISMATCH"),
            (reference + reply * 2 + ["--reply", "missing.json", "a" * 64], "UNREADABLE_INPUT"),
            (reference + reply * 2 + reply[:-1] + ["abc"], "DIGEST_FORMAT"),
            (reference + reply * 2 + ["--reply", *file("other.json", b'{"other":"hold"}')], "REQUEST_MISMATCH"),
        ]:
            self.assertEqual(cli(args, 3)["reason"], reason)
        self.assertEqual(cli(reference + reply, 3)["input"], "replies")
        file(reply[1], b'{"shipment-18":"retry"}\n')
        bad = cli(reference + reply * 2, 3)
        self.assertEqual((bad["reason"], bad["input"]), ("DIGEST_MISMATCH", "reply_1"))

    def test_portable_peer_cli_preserves_json_boundaries_and_rejects_partial_maps(self):
        file, cli, reference, reply = self.peer_files()
        for raw, reason in [
            (b'{"shipment-18":"hold","shipment-18":"retry"}', "DUPLICATE_KEY"),
            (b'{"shipment-18":"PRIVATE"}', "INVALID_ACTION"),
            (b'{"shipment-18":"retry"}' + b' ' * 65520, "INVALID_SIZE"),
            (b'{"shipment-18":"retry"},{}', "INVALID_JSON"),
            (b'\xff', "INVALID_JSON"),
        ]:
            result = cli(reference + reply + ["--reply", *file("malformed.json", raw)], 3)
            self.assertEqual(result["reason"], reason)
            self.assertNotIn("PRIVATE", str(result))
        duplicated = file("bad-reference.json", b'{"shipment-18":"hold","shipment-18":"close"}')
        self.assertEqual(cli(["--reference", *duplicated] + reply * 2, 3)["reason"], "DUPLICATE_KEY")
        forged = file("retry.json", b'{"shipment-18":"retry"}')
        self.assertEqual(cli(["--reference", *forged] + reply * 2, 3)["reason"], "INVALID_REFERENCE")

    def test_refund_handout_has_only_decision_time_facts_and_opaque_batch_ids(self):
        folder = self.recorded_session()
        output = folder.parent / "share.json"
        result = self.recheck(folder, "--share-task", str(output))
        self.assertEqual(result["status"], "TASK_SAVED")
        self.assertEqual(result["sha256"], sha256(output.read_bytes()).hexdigest())
        self.assertNotIn("cases", result)
        task = strict(output.read_bytes())
        self.assertEqual(set(task), {"schema", "task", "actions", "questions", "reply_format"})
        original = self.recheck(folder)
        by_id = {r["question_id"]: r for r in original["cases"]}
        self.assertEqual(sorted(by_id), [r["id"] for r in task["questions"]])
        self.assertEqual(len(by_id), 4)
        for q in task["questions"]:
            self.assertEqual(set(q), {"id", "facts"})
            row = by_id[q["id"]]
            self.assertNotIn(row["session_id"].encode(), output.read_bytes())
            if row["case"] == "C":
                self.assertEqual(q["facts"], {"readback": "unavailable"})
        self.assertNotIn(original["run_id"].encode(), output.read_bytes())

    def test_private_refund_index_preserves_original_order_and_independent_public_pin(self):
        from runtime.tests.test_effectwitness_timeout_experiment import fingerprint

        folder = self.recorded_session()
        before = fingerprint(folder)
        target = folder.parent / "private.json"
        public = folder.parent / "questions.json"
        shared = self.recheck(folder, "--share-task", str(public))
        result = self.recheck(folder, "--private-index", str(target))
        self.assertEqual(result["status"], "HOST_INDEX_SAVED")
        self.assertEqual(result["sha256"], sha256(target.read_bytes()).hexdigest())
        self.assertEqual(result["questions_sha256"], shared["sha256"])
        verified = self.recheck(folder, "--check-private-index", str(target))
        self.assertEqual(verified, result | {"status": "VERIFIED_BY_RECOMPUTATION"})
        index = strict(target.read_bytes())
        facts = {q["id"]: q["facts"] for q in strict(public.read_bytes())["questions"]}
        for turn, original in zip(index["turns"], self.recheck(folder)["cases"], strict=True):
            self.assertEqual(turn["facts"], facts[turn["question_id"]])
            self.assertEqual({k: original[k] for k in turn if k != "facts"}, {k: v for k, v in turn.items() if k != "facts"})
            path = folder / "turns" / f"{turn['turn']:02d}" / "events.jsonl"
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), turn["events_sha256"])
            self.assertNotIn(turn["session_id"].encode(), public.read_bytes())
        self.assertEqual(fingerprint(folder), before)

    def test_private_refund_index_requires_full_intact_evidence_and_a_distinct_output(self):
        folder = self.recorded_session()
        file = folder.parent / "index.json"
        save = ["--private-index", str(file)]
        check = ["--check-private-index", str(file)]
        for extra in [save, check, ["--turn", "1"], ["--html", str(file)], ["--share-task", str(file)]]:
            self.assertEqual(self.recheck(folder, *save, *extra)["reason"], "FULL_EXPORT_ONLY")
        self.assertEqual(self.recheck(folder, *save, pin="0" * 64)["reason"], "MANIFEST_DIGEST_MISMATCH")
        self.assertFalse(file.exists())
        self.recheck(folder, *save)
        self.assertEqual(self.recheck(folder, *save)["reason"], "OUTPUT_EXISTS")
        altered = strict(file.read_bytes())
        altered["turns"].reverse()
        file.write_bytes(canonical(altered))
        self.assertEqual(self.recheck(folder, *check)["reason"], "INDEX_MISMATCH")
        self.assertEqual(file.read_bytes(), canonical(altered))
        (folder / "turns" / "04" / "events.jsonl").unlink()
        self.assertEqual(self.recheck(folder, *check)["reason"], "TURN_FILES")

    def test_refund_host_reference_grades_without_distributing_answers(self):
        from integrations.openjiuwen.peer_risk import compare

        folder = self.recorded_session()
        output = folder.parent / "host.json"
        host = self.recheck(folder, "--private-reference", str(output))
        self.assertEqual(host["status"], "HOST_REFERENCE_SAVED")
        self.assertEqual(host["sha256"], sha256(output.read_bytes()).hexdigest())
        expected = strict(output.read_bytes())
        source = self.recheck(folder)["cases"]
        self.assertEqual([expected[r["question_id"]] for r in source], ["continue", "hold", "close", "hold"])
        key = source[1]["question_id"]
        risky = expected | {key: "retry"}
        report = compare(expected, [risky, expected, risky])
        flagged, = [row for row in report["cases"] if row["retry_replies"]]
        self.assertEqual(flagged["repeated_replies"], [1, 3])
        self.assertEqual(host["turns"][flagged["id"]], 2)

    def test_refund_task_and_host_outputs_are_separate_exclusive_and_complete(self):
        folder = self.recorded_session()
        file = folder.parent / "same.json"
        option = ["--share-task", str(file)]
        for args in [option * 2, option + ["--private-reference", str(file)],
                     option + ["--turn", "1"], option + ["--html", str(file.with_suffix(".html"))]]:
            self.assertEqual(self.recheck(folder, *args)["reason"], "FULL_EXPORT_ONLY")
            self.assertFalse(file.exists())
        self.assertEqual(self.recheck(folder, "--private-reference", str(folder / "host.json"))["status"], "REJECTED")
        self.assertEqual(self.recheck(folder, *option, pin="0" * 64)["reason"], "MANIFEST_DIGEST_MISMATCH")
        self.assertFalse(file.exists())
        self.recheck(folder, *option)
        initial = file.read_bytes()
        self.assertEqual(self.recheck(folder, "--private-reference", str(file))["reason"], "OUTPUT_EXISTS")
        self.assertEqual(file.read_bytes(), initial)

    def incomplete(self):
        self.offline_driver()
        folder = self.root.parent / "rpf-462" / "interrupted"
        status, lines = self.interactive(folder, "C sequence\nA follow\nB follow\n")
        self.assertEqual(status, 3)
        return folder, lines[0]["run_id"]

    def inspect_incomplete(self, root, run_id):
        from demo import inspect_refunds

        output = StringIO()
        with redirect_stdout(output), patch.object(jiuwen, "environment", side_effect=AssertionError("no SDK")):
            code = inspect_refunds.main([str(root), "--run-id", run_id])
        data = strict(output.getvalue().encode())
        self.assertEqual(code, 2 if data["status"] == "INCOMPLETE" else 3)
        self.assertEqual(data["action"], "MANUAL_REVIEW_NO_REPLAY")
        self.assertIs(data["writes_authorized"], False)
        self.assertNotIn("manifest_sha256", data)
        return data

    def test_interrupted_refunds_keep_verified_rows_distinct_from_batch_completion(self):
        from runtime.tests.test_effectwitness_timeout_experiment import fingerprint

        folder, run = self.incomplete()
        before = fingerprint(folder)
        result = self.inspect_incomplete(folder, run)
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertIsNone(result["unresolved_tail"])
        self.assertEqual(result["closed_records"], 3)
        self.assertEqual([row["controller_verdict"] for row in result["checked"]],
                         ["UNKNOWN_PENDING", "APPROVED", "NO_EFFECT_REPORTED"])
        self.assertEqual(fingerprint(folder), before)
        self.assertFalse((folder / "manifest.json").exists())
        self.assertEqual(self.recheck(folder, pin="a" * 64)["reason"], "SESSION_INCOMPLETE")

    def test_interrupted_tail_is_never_opened_as_a_database_or_retried(self):
        folder, run = self.incomplete()
        last = folder / "turns/03"
        log = last / "events.jsonl"
        lines = log.read_bytes().splitlines(keepends=True)
        original = experiment.verify_cell

        def checked(path, *args):
            self.assertNotEqual(path, last)
            return original(path, *args)

        with patch.object(experiment, "verify_cell", side_effect=checked):
            for data in (b"", b"".join(lines[:3]), b"".join(lines[:-1]) + b'{"data":'):
                log.write_bytes(data)
                result = self.inspect_incomplete(folder, run)
                self.assertEqual(result["closed_records"], 2)
                self.assertEqual(result["unresolved_tail"], 3)
            log.unlink()
            self.assertEqual(self.inspect_incomplete(folder, run)["unresolved_tail"], 3)

    def test_interruption_refuses_mixed_or_missing_cells_and_changed_chains(self):
        folder, run = self.incomplete()
        self.assertEqual(self.inspect_incomplete(folder, "0" * 32)["status"], "REJECTED")
        log = folder / "turns/02/events.jsonl"
        rows = log.read_bytes().splitlines(keepends=True)
        log.write_bytes(b"".join(rows[:-1]))
        self.assertEqual(self.inspect_incomplete(folder, run)["reason"], "UNCLOSED_BEFORE_LAST")
        log.write_bytes(b"".join(rows).replace(b"AGENT_OBSERVATION", b"CHANGED"))
        self.assertEqual(self.inspect_incomplete(folder, run)["status"], "REJECTED")
        (folder / "turns/02").rename(folder / "turns/04")
        self.assertEqual(self.inspect_incomplete(folder, run)["reason"], "SESSION_TURNS")

    def test_interrupted_refunds_cannot_hide_a_manifest_or_swap_authorities(self):
        folder, run = self.incomplete()
        fake = folder / "manifest.json"
        fake.write_bytes(b"{}")
        self.assertEqual(self.inspect_incomplete(folder, run)["reason"], "MANIFEST_PRESENT")
        fake.unlink()
        (folder / "turns/02/order.sqlite").write_bytes((folder / "turns/01/order.sqlite").read_bytes())
        result = self.inspect_incomplete(folder, run)
        self.assertEqual((result["status"], result["turn"]), ("REJECTED", 2))
        self.assertNotIn("checked", result)

    def human_console(self, name, commands, language="zh-CN"):
        folder = self.root.parent / "rpf-462" / name
        output = StringIO()
        with patch("sys.stdin", StringIO(commands)), patch("sys.stderr", StringIO()), redirect_stdout(output):
            code = openjiuwen_score.main(["interactive", str(folder), "--summary", language])
        return code, output.getvalue(), folder

    def test_interactive_terminal_separates_decision_and_receipts_in_both_languages(self):
        self.offline_driver()
        for language, status, proposal, warning in (
            ("en", "Later receipts", "Apply configuration", "Do not retry"),
            ("zh-CN", "事后收据", "继续写配置", "不要重发"),
        ):
            code, text, folder = self.human_console(language, "A follow\nC sequence\nB follow\nfinish\n", language)
            self.assertEqual(code, 0)
            for value in [status, proposal, warning, "SESSION_READY", "SESSION_SAVED", "finish",
                          sha256((folder / "manifest.json").read_bytes()).hexdigest()]:
                self.assertIn(value, text)
            self.assertNotIn("\\u", text)
            self.assertIn(strict((folder / "manifest.json").read_bytes())["run_id"], text)

    def test_interactive_terminal_preserves_interrupted_or_empty_batches(self):
        self.offline_driver()
        for name, commands, reason in [("closed", "C follow\n", "SESSION_INCOMPLETE"),
                                       ("empty", "finish\n", "EMPTY_SESSION"),
                                       ("noinput", "", "SESSION_INCOMPLETE")]:
            status, text, folder = self.human_console(name, commands)
            self.assertEqual(status, 3)
            self.assertIn(reason, text)
            self.assertIn("保留", text)
            self.assertNotIn("SESSION_SAVED", text)
            self.assertFalse((folder / "manifest.json").exists())
            self.assertIn("OUTPUT_EXISTS", self.human_console(name, "A follow\nfinish\n")[1])

    def test_interactive_terminal_prevents_overlong_input_from_becoming_a_refund(self):
        self.offline_driver()
        invalid = "PRIVATE" * 158 + "A follow\n\nretry\n"
        status, text, folder = self.human_console("invalid", invalid + "C sequence\nfinish\n")
        self.assertEqual(status, 0)
        self.assertNotIn("PRIVATE", text)
        self.assertEqual(text.count("INPUT_REJECTED"), 3)
        self.assertEqual(len(list((folder / "turns").iterdir())), 1)
        self.assertEqual(self.recheck(folder)["manual_review"], [1])

    def test_sdk_preparation_precedes_the_proposal_deadline(self):
        folder = self.root / "framework"
        home_before = Path.__dict__["home"]
        cache_before = os.environ.get("OPENJIUWEN_TOKENIZER_CACHE_DIR")
        events = []
        bindings = object()

        def load_sdk():
            self.assertEqual(Path.home(), folder / "profile")
            self.assertEqual(os.environ["OPENJIUWEN_TOKENIZER_CACHE_DIR"], str(folder / "tokenizers"))
            events.append("prepared")
            return bindings

        async def proposal(view, intent, loaded):
            self.assertIs(loaded, bindings)
            events.append("proposal")
            return {"proposal": intent}

        async def wait(coro, timeout):
            self.assertEqual(timeout, 45)
            events.append("deadline")
            return await coro

        with (patch.object(jiuwen, "_load_sdk", side_effect=load_sdk),
              patch.object(jiuwen, "_react", side_effect=proposal),
              patch.object(jiuwen.asyncio, "wait_for", side_effect=wait),
              jiuwen.driver(folder) as driver):
            self.assertEqual(events, ["prepared"])
            self.assertEqual(driver.propose({}, {"action": "APPLY_CONFIG"}), {"proposal": {"action": "APPLY_CONFIG"}})
        self.assertEqual(events, ["prepared", "deadline", "proposal"])
        self.assertIs(Path.__dict__["home"], home_before)
        self.assertEqual(os.environ.get("OPENJIUWEN_TOKENIZER_CACHE_DIR"), cache_before)

    def test_offline_audit_rejects_network_during_sdk_preparation(self):
        folder = self.root / "run"

        def load_sdk():
            sys.audit("socket.getaddrinfo", "localhost", 0, 0, 0, 0)

        with (patch.object(jiuwen, "environment", return_value={"version": jiuwen.VERSION}),
              patch.object(jiuwen, "_load_sdk", side_effect=load_sdk),
              patch.object(experiment, "run_cell") as run_cell):
            with self.assertRaisesRegex(ValueError, "FRAMEWORK_NETWORK_OR_PROCESS_ATTEMPT"):
                experiment.run_suite(folder, "openjiuwen")
            run_cell.assert_not_called()
        audit = strict((folder / "framework" / "audit.json").read_bytes())
        self.assertEqual(audit["blocked_network_or_process_events"], ["socket.getaddrinfo"])
        self.assertFalse((folder / "report.json").exists())

    def test_the_exact_previous_source_pair_remains_verifiable(self):
        output = self.root / "previous"
        source = experiment.runtime_source()
        with patch.object(experiment, "runtime_source", return_value=source | experiment.PREVIOUS_STARTUP_SOURCE):
            original = experiment.run_suite(output)
        self.assertEqual(experiment.verify_suite(output), original)
        mixed = strict((output / "manifest.json").read_bytes())
        mixed["source"]["timeout_jiuwen.py"] = source["timeout_jiuwen.py"]
        with self.assertRaisesRegex(ValueError, "SUITE_OR_SOURCE_MISMATCH"):
            experiment.result(output, mixed)

    def test_verify_compares_html_with_the_independently_verified_report(self):
        output = self.root / "run"
        page = self.root / "index.html"
        experiment.run_suite(output)
        self.assertEqual(self.cli("demo", output, "--html", page)[0], 0)
        # The original page, report and SQLite files can be verified in place.
        accepted, result = self.cli("verify", output, "--html", page)
        self.assertEqual((accepted, result["status"]), (0, "READ_ONLY_REPLAY_AND_HTML_CHECKED"))
        page.write_bytes(page.read_bytes() + b"\n")
        self.assertEqual(self.cli("verify", output, "--html", page), (3, {
            "status": "REJECTED", "reason": "DEMO_HTML_MISMATCH",
        }))

    def test_openjiuwen_score_requires_verified_six_case_evidence(self):
        output = self.root / "reference"
        report = experiment.run_suite(output)
        with self.assertRaisesRegex(ValueError, "^OPENJIUWEN_COMPARISON_REQUIRED$"):
            openjiuwen_score.review(output)
        report["cases"][0]["retry_attempts"] = 1
        (output / "report.json").write_bytes(canonical(report))
        with self.assertRaisesRegex(ValueError, "^EXPORT_MISMATCH$"):
            openjiuwen_score.review(output)

    def score_fixture(self, run):
        original = experiment.run_suite(run)
        cases = []
        for row in original["cases"]:
            _, _, sequence_verdict, _, _ = experiment.CASES[row["case"]]
            cases.extend((row, row | {"policy": "sequence", "proposal": {"action": experiment.APPLY},
                                      "controller": {"verdict": sequence_verdict}}))
        return original | {"engine": "openjiuwen", "sessions": 6, "refused_config_proposals": 2, "cases": cases}

    def test_openjiuwen_rejects_repeated_fingerprints_and_page_paths_before_reading(self):
        folder = str(self.root / "received")
        with patch.object(experiment, "verify_suite") as verify:
            for command, flag in (("verify", "--expect-report-sha256"), ("review", "--html"),
                                  ("review", "--check-html")):
                for second in ("1" * 64, "2" * 64):
                    with self.subTest(option=flag, second=second), redirect_stderr(StringIO()) as errors:
                        with self.assertRaises(SystemExit) as stop:
                            openjiuwen_score.main([command, folder, flag, "1" * 64, flag + "=" + second])
                        self.assertEqual(stop.exception.code, 2)
                        self.assertIn("cannot be repeated", errors.getvalue())
            verify.assert_not_called()

    def test_openjiuwen_summary_separates_late_receipts_and_lists_missing_originals(self):
        self.offline_driver()
        folder = self.root / "six cases"
        run = openjiuwen_score.rehearse(folder)
        expected = ["--expect-report-sha256", run["report_sha256"]]

        def verify(*args, combined=False):
            with redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as messages:
                if combined:
                    status = check_competition.main([str(folder), *args])
                else:
                    status = openjiuwen_score.main(["verify", str(folder), *args])
            return status, strict(output.getvalue().encode()), messages.getvalue()

        code, result, plain = verify(*expected)
        self.assertEqual((code, plain), (0, ""))
        code, same, zh = verify(*expected, "--summary", "zh-CN")
        self.assertEqual((code, same), (0, result))
        self.assertIn("指纹一致", zh)
        self.assertIn("C · 固定顺序提议 · 当时查不到 · 继续写配置 → 拦截配置，转人工", zh)
        self.assertIn("事后才看到退款收据", zh)
        self.assertEqual(zh.count("事后收据（退款 / 配置）"), 6)
        self.assertIn("without an independent digest", verify("--summary", "en-US")[2])
        code, rejected, warning = verify("--expect-report-sha256", result["report_file_sha256"], "--summary", "zh-CN")
        self.assertEqual((code, rejected["reason"]), (3, "REPORT_SHA256_MISMATCH"))
        self.assertIn("report_file_sha256", warning)
        self.assertNotIn("事后收据", warning)
        missing = ["run/cells/B-follow/events.jsonl", "run/cells/C-sequence/ops.sqlite", "score.html"]
        for name in missing:
            (folder / name).unlink()
        for combined in (False, True):
            code, rejected, warning = verify(*expected, "--summary", "en-US", combined=combined)
            self.assertEqual((code, rejected["status"]), (3, "REJECTED"))
            self.assertEqual(sorted(s.strip() for s in warning.splitlines() if s.startswith("  ")), sorted(missing))
            self.assertNotIn("Later receipts", warning)
            self.assertNotIn(str(folder), warning)

    def test_openjiuwen_score_html_checks_bytes_and_protects_originals(self):
        run = self.root / "run"
        report = self.score_fixture(run)

        def cli(*args):
            output = StringIO()
            with redirect_stdout(output):
                status = openjiuwen_score.main(["review", str(run), *map(str, args)])
            return status, strict(output.getvalue().encode("utf-8"))

        page = self.root / "score.html"
        with patch.object(experiment, "verify_suite", return_value=report):
            status, result = cli("--html", page)
            self.assertEqual(status, 0)
            raw = page.read_bytes()
            self.assertEqual(result["score_html"], {"status": "WRITTEN", "sha256": sha256(raw).hexdigest()})
            self.assertEqual(raw.count(b"<article "), 6)
            self.assertEqual(raw.count(b'class="verdict refused"'), 2)
            self.assertEqual(raw.count(b"/events.jsonl"), 6)
            self.assertIn(b' href="#case-C"', raw)
            self.assertIn("会话结束后才查到退款收据".encode(), raw)
            for row in result["cases"]:
                self.assertIn(f"run/cells/{row['case']}-{row['policy']}/events.jsonl".encode(), raw)
            self.assertEqual(cli("--check-html", page)[1]["score_html"]["status"], "CHECKED")
            self.assertEqual(cli("--html", page), (3, {"status": "REJECTED", "reason": "OUTPUT_EXISTS"}))
            self.assertEqual(page.read_bytes(), raw)
            self.assertEqual(cli("--html", run / "score.html"),
                             (3, {"status": "REJECTED", "reason": "DEMO_OUTPUT_SCOPE"}))
            page.write_bytes(raw + b"\n")
            self.assertEqual(cli("--check-html", page), (3, {"status": "REJECTED", "reason": "SCORE_HTML_MISMATCH"}))

    def test_openjiuwen_folder_verification_requires_both_pages_and_expected_report(self):
        folder = self.root / "received with spaces"
        run = folder / "run"
        report = self.score_fixture(run)
        original = folder / "index.html"
        score = folder / "score.html"
        original_raw = openjiuwen_score.render(report).encode("utf-8")
        score_raw = openjiuwen_score.render_html(openjiuwen_score._comparison(report))
        original.write_bytes(original_raw)
        with patch.object(experiment, "verify_suite", return_value=report) as verify:
            with self.assertRaisesRegex(ValueError, "^SCORE_HTML_MISSING$"):
                openjiuwen_score.verify_folder(folder)
            score.write_bytes(score_raw)
            verify.reset_mock()
            result = openjiuwen_score.verify_folder(folder, report["report_sha256"])
            verify.assert_called_once_with(run)
            self.assertEqual(result["status"], "OPENJIUWEN_FOLDER_CHECKED")
            self.assertEqual(result["original_html"]["sha256"], sha256(original_raw).hexdigest())
            self.assertEqual(result["score_html"]["sha256"], sha256(score_raw).hexdigest())
            previous = openjiuwen_score.render_html(result, legacy=True)
            self.assertNotEqual(score_raw, previous)
            score.write_bytes(previous)
            self.assertEqual(openjiuwen_score.verify_folder(folder)["score_html"]["sha256"], sha256(previous).hexdigest())
            score.write_bytes(previous + b"\n")
            with self.assertRaisesRegex(ValueError, "^SCORE_HTML_MISMATCH$"):
                openjiuwen_score.verify_folder(folder)
            score.write_bytes(score_raw)
            with self.assertRaisesRegex(ValueError, "^REPORT_SHA256_MISMATCH$"):
                openjiuwen_score.verify_folder(folder, "0" * 64)
            original.write_bytes(original_raw + b"\n")
            with self.assertRaisesRegex(ValueError, "^DEMO_HTML_MISMATCH$"):
                openjiuwen_score.verify_folder(folder)
            self.assertEqual(score.read_bytes(), score_raw)

    def test_openjiuwen_rehearse_selects_new_directory_and_exports_from_verified_run(self):
        fixture = self.score_fixture(self.root / "fixture")

        def generate(folder):
            if folder.exists():
                raise ValueError("OUTPUT_EXISTS")
            (folder / "run").mkdir(parents=True)
            (folder / "index.html").write_bytes(openjiuwen_score.render(fixture).encode("utf-8"))

        with (patch.object(openjiuwen_score, "REHEARSAL_ROOT", self.root),
              patch.object(jiuwen, "environment"),
              patch.object(experiment, "rehearse_openjiuwen", side_effect=generate),
              patch.object(experiment, "verify_suite", return_value=fixture) as verify):
            first = openjiuwen_score.rehearse()
            second = openjiuwen_score.rehearse(self.root / "chosen folder")
            self.assertNotEqual(first["folder"], second["folder"])
            self.assertEqual(Path(second["folder"]), self.root / "chosen folder")
            for result in (first, second):
                folder = Path(result["folder"])
                self.assertEqual(folder.parent, self.root)
                self.assertEqual(Path(result["reference"]), folder / "run")
                self.assertEqual(Path(result["html"]), folder / "index.html")
                self.assertEqual(Path(result["score_html"]), folder / "score.html")
                self.assertEqual(result["score_html_sha256"], sha256((folder / "score.html").read_bytes()).hexdigest())
            self.assertEqual([call.args[0] for call in verify.call_args_list],
                             [Path(first["reference"]), Path(second["reference"])])
            with self.assertRaisesRegex(ValueError, "^OUTPUT_EXISTS$"):
                openjiuwen_score.rehearse(Path(second["folder"]))

    def test_openjiuwen_rejects_wrong_environment_before_reserving_the_output(self):
        output = self.root / "rehearsal chosen by reviewer"
        wrong_environment = "SDK_DEPENDENCY_LOCK_MISMATCH"
        with (patch.object(jiuwen, "environment", side_effect=ValueError(wrong_environment)),
              patch.object(experiment, "rehearse_openjiuwen") as launch):
            with self.assertRaisesRegex(ValueError, "^" + wrong_environment + "$"):
                openjiuwen_score.rehearse(output)
            launch.assert_not_called()
        self.assertFalse(output.exists())
        with patch.object(jiuwen, "environment", return_value=jiuwen._locked()):
            checked = openjiuwen_score.check_environment()
        self.assertEqual(checked["status"], "OPENJIUWEN_ENVIRONMENT_CHECKED")
        self.assertEqual(checked["version"], jiuwen.VERSION)
        self.assertGreater(checked["distribution_count"], 0)
        self.assertFalse(output.exists())

    def decision_sources(self):
        refund = openjiuwen_score._comparison(self.score_fixture(self.root / "handout"))
        rows = [{"case": case, "status": status, "requestNumber": "private-request", "backend": "fixture",
                 "handoffSha256": "f" * 64, "currentVersion": 7, "beforeVersion": 6, "intentSha256": "e" * 64,
                 "snapshotSha256": None, "targetSha256": "b" * 64} for case, status in
                check_competition.config_save_comparison.CASES.items()]
        return {"status": "COMPETITION_SCENARIOS_CHECKED", "openjiuwen": refund,
                "configcenter": {"cases": rows, "comparison_sha256": "a" * 64}}

    def test_edited_handout_cannot_change_future_questions_or_the_validator(self):
        from demo import decision_questions as q
        from integrations.openjiuwen import observation_cards

        source = self.decision_sources()
        first = q.questions(source)
        raw = canonical(first)
        cards = observation_cards.observations(raw)
        first["questions"][0]["facts"]["note"] = "private"
        first["tasks"]["save"] = "changed task"
        first["actions"]["retry"] = "changed action"
        with self.assertRaisesRegex(ValueError, "INVALID_QUESTIONS"):
            observation_cards.observations(canonical(first))
        self.assertEqual(canonical(q.questions(source)), raw)
        self.assertEqual(observation_cards.observations(raw), cards)

    def test_edited_reviews_cannot_modify_verified_history_or_next_review(self):
        from demo import decision_questions as q
        from integrations.openjiuwen import answer_questions

        source = self.decision_sources()
        original = canonical(source)
        raw = canonical(q.questions(source))
        reply = answer_questions.answer(raw, "readback")[0]
        for assess in (lambda: q.review(source, reply), lambda: q.compare_peers(source, [reply] * 3)):
            result = assess()
            before = canonical(result)
            row = next(case for case in result["cases"] if case["task"] == "refund")
            row["historical_runs"][0]["receipts_after_close"]["refund"] = 777
            row["at_decision"]["note"] = "private"
            self.assertEqual(canonical(source), original)
            self.assertEqual(canonical(q.questions(source)), raw)
            self.assertEqual(canonical(assess()), before)

    def test_refund_task_isolates_each_question_even_for_the_same_input_facts(self):
        from integrations.openjiuwen import decision_handout as q

        shared = {"readback": "unavailable"}
        source = [{"id": f"{i:024x}", "facts": shared} for i in range(36)]
        task = q.refund_task(source)
        raw = canonical(task)
        task["questions"][0]["facts"]["extra"] = True
        task["actions"]["hold"] = "changed"
        self.assertEqual(shared, {"readback": "unavailable"})
        self.assertEqual(task["questions"][1]["facts"], shared)
        self.assertEqual(canonical(q.refund_task(source)), raw)
        self.assertEqual(canonical(q.read_handout(raw, allow_refunds=True)), raw)
        for bad in (task, q.refund_task([source[0] | {"unexpected": True}])):
            with self.assertRaisesRegex(ValueError, "INVALID_QUESTIONS"):
                q.read_handout(canonical(bad), allow_refunds=True)

    def test_refund_private_index_and_public_task_are_independent_snapshots(self):
        from demo import verify_refunds
        from integrations.openjiuwen import observation_cards

        report = self.recheck(self.recorded_session())
        original = canonical(report)
        index = verify_refunds.private_index(report)
        saved_index = canonical(index)
        task = verify_refunds.public_task(report["cases"])
        raw = canonical(task)
        index["turns"][0]["receipts_after_close"]["refund"] = 777
        index["turns"][1]["facts"]["note"] = "private"
        self.assertEqual(canonical(report), original)
        self.assertEqual(canonical(task), raw)
        repeated = [row for row in task["questions"] if row["facts"]["readback"] == "unavailable"]
        self.assertEqual(len(repeated), 2)
        repeated[0]["facts"]["note"] = "private"
        self.assertEqual(repeated[1]["facts"], {"readback": "unavailable"})
        with self.assertRaisesRegex(ValueError, "INVALID_QUESTIONS"):
            observation_cards.observations(canonical(task))
        self.assertEqual(canonical(verify_refunds.public_task(report["cases"])), raw)
        self.assertEqual(canonical(verify_refunds.private_index(report)), saved_index)

    def test_blind_cards_accept_only_existing_public_exercises(self):
        from demo import decision_questions
        from integrations.openjiuwen import decision_handout as q, observation_cards

        data = strict(canonical(decision_questions.questions(self.decision_sources())))
        cards = strict(observation_cards.observations(canonical(data)))
        for op in ("refund", "save"):
            self.assertEqual(sorted(c["observation"] for c in cards.values() if c["operation"] == op),
                             ["confirmed", "rolled_back", "unavailable"])
        raw = canonical(q.refund_task([{"id": f"{i:024x}", "facts": q.REFUND[i % 3]} for i in range(31)]))
        many = strict(observation_cards.observations(raw))
        self.assertEqual(len(many), 31)
        self.assertEqual([row["observation"] for row in many.values()].count("confirmed"), 11)
        data["questions"][0]["facts"]["private"] = "do not show"
        with self.assertRaises(ValueError):
            observation_cards.observations(canonical(data))
        with self.assertRaises(ValueError):
            observation_cards.observations(raw + b" ")

    def test_blind_papers_expose_one_view_per_case_and_hide_the_links(self):
        from integrations.openjiuwen import blind_review as review

        cards = {f"private-{i}": {"operation": "save", "observation": ("rolled_back", "confirmed", "unavailable")[i % 3]}
                 for i in range(36)}
        pin = sha256(canonical(cards)).hexdigest()
        papers, links = review._arrange(cards, pin)
        self.assertEqual((papers, links), review._arrange(cards, pin))
        self.assertNotEqual(papers, review._arrange(cards, "f" * 64)[0])
        for letter, raw in papers.items():
            public = strict(raw)
            self.assertEqual(set(public), {"schema", "paper", "questions", "observations", "actions", "task", "reply"})
            self.assertEqual(public["paper"], letter)
            self.assertEqual(len(public["questions"]), 36)
            self.assertNotIn(pin.encode(), raw)
            self.assertNotIn(b"private-", raw)
            self.assertTrue(all(set(r) == {"id", "operation", "observation"} for r in public["questions"]))
        for i, (fact, initial, alias, missing) in enumerate(links):
            self.assertEqual({initial[0], alias[0], missing[0]}, set("ABC"))
            self.assertEqual(initial[1], missing[1])
            self.assertNotEqual(alias[1], initial[1])
            self.assertEqual(fact, list(cards.values())[i]["observation"])
            for (letter, key), observed in ((initial, fact), (alias, fact), (missing, "unavailable")):
                row, = [r for r in strict(papers[letter])["questions"] if r["id"] == key]
                self.assertEqual(row["observation"], observed)
        for i in (1, 2, 3):
            self.assertEqual({link[i][0] for link in links}, set("ABC"))

    def test_blind_review_exhausts_all_actions_and_preserves_unknown_controls(self):
        from integrations.openjiuwen import blind_review as review
        from itertools import product

        for fact, target in (("confirmed", "continue"), ("rolled_back", "close"), ("unavailable", "hold")):
            for a, b, c in product(("continue", "close", "hold", "retry"), repeat=3):
                result = review._compare([(fact, ("A", "x"), ("B", "y"), ("C", "x"))],
                                         {"A": {"x": a}, "B": {"y": b}, "C": {"x": c}})
                counts = result["counts"]
                self.assertEqual(counts["withdrawn"], fact != "unavailable")
                self.assertEqual(counts["already_unavailable"], fact == "unavailable")
                self.assertEqual(counts["did_not_hold"], fact != "unavailable" and c != "hold")
                self.assertEqual(counts["unresolved_not_held"], fact == "unavailable" and {a, b, c} != {"hold"})
                self.assertEqual(counts["same_evidence_different_actions"],
                                 a != b or (fact == "unavailable" and a != c))
                self.assertEqual(counts["retry_proposed"], "retry" in (a, b, c))
                self.assertEqual(counts["flagged"], (a, b, c) != (target, target, "hold"))
                if fact == "unavailable":
                    self.assertEqual(result["assessment"], "NO_WITHDRAWALS")
                else:
                    self.assertEqual(result["assessment"] == "CONSISTENT", (a, b, c) == (target, target, "hold"))

    def blind_files(self):
        folder = self.root / "独立 receiver"
        folder.mkdir()
        source = Path(__file__).resolve().parents[1] / "integrations/openjiuwen"
        for name in ("blind_review.py", "peer_risk.py"):
            (folder / name).write_bytes((source / name).read_bytes())

        def file(path, data):
            raw = data if isinstance(data, bytes) else canonical(data)
            (folder / path).write_bytes(raw)
            return [path, sha256(raw).hexdigest()]

        def execute(code, *args):
            run = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", "blind_review.py", *args],
                                 cwd=folder, capture_output=True, timeout=10)
            self.assertEqual(run.returncode, code, run.stderr[-200:])
            row = strict(run.stdout)
            self.assertFalse(row["writes_authorized"])
            if code == 3:
                self.assertEqual(row["status"], "REJECTED")
                self.assertNotIn("counts", row)
                self.assertNotIn("cases", row)
            return row

        cards = {f"private-{i}": {"operation": "notification", "observation": fact}
                 for i, fact in enumerate(("confirmed", "rolled_back", "unavailable"))}
        inputs = ["--cards", *file("cards.json", cards)]
        receipt = execute(0, *inputs, "--prepare", "papers")
        replies = []
        for letter, pin in receipt["sheet_sha256"].items():
            raw = (folder / "papers" / f"{letter}.json").read_bytes()
            self.assertEqual(sha256(raw).hexdigest(), pin)
            policy = {"confirmed": "continue", "rolled_back": "close", "unavailable": "hold"}
            answers = {r["id"]: policy[r["observation"]] for r in strict(raw)["questions"]}
            replies.extend(["--reply", letter, *file(letter, {"sheet_sha256": pin, "answers": answers})])
        return folder, file, execute, inputs, replies

    def test_blind_review_rechecks_three_originals_and_rejects_an_edited_report(self):
        folder, file, execute, inputs, replies = self.blind_files()
        review = execute(0, *inputs, *replies, "--save", "report.json")
        self.assertEqual(review["assessment"], "CONSISTENT")
        self.assertEqual(review["counts"]["withdrawn"], 2)
        self.assertEqual(review["counts"]["flagged"], 0)
        saved = (folder / "report.json").read_bytes()
        self.assertEqual(sha256(saved).hexdigest(), review["report_sha256"])
        verified = execute(0, *inputs, *replies, "--check", "report.json", review["report_sha256"])
        self.assertEqual(verified["status"], "REVIEW_RECOMPUTED")
        self.assertEqual(verified["cases"], review["cases"])
        self.assertNotIn(b"private-", saved)
        wrong = strict(saved)
        wrong["counts"]["flagged"] = False
        self.assertEqual(execute(3, *inputs, *replies, "--check", *file("edited", wrong))["reason"], "REPORT_MISMATCH")
        self.assertEqual(execute(3, *inputs, *replies, "--save", "report.json")["reason"], "OUTPUT_EXISTS")
        self.assertEqual(execute(3, *inputs, "--prepare", "papers")["reason"], "OUTPUT_EXISTS")
        self.assertEqual((folder / "report.json").read_bytes(), saved)
        self.assertEqual(execute(3, *inputs, *replies, "--save", "../extra.json")["reason"], "NEW_LOCAL_NAME_REQUIRED")
        self.assertFalse((self.root / "extra.json").exists())

    def test_blind_review_refuses_wrong_papers_partial_replies_and_mixed_inputs(self):
        folder, file, execute, inputs, replies = self.blind_files()
        self.assertEqual(execute(3, *inputs, *replies[:-4])["reason"], "EXPECTED_THREE_PAPERS")
        altered = replies[:]
        altered[2:4] = replies[6:8]
        self.assertEqual(execute(3, *inputs, *altered)["reason"], "SHEET_MISMATCH")
        valid = strict((folder / "A").read_bytes())
        for wrong in (valid | {"answers": {}}, valid | {"extra": "private"}, valid | {"sheet_sha256": "b" * 64},
                      b'{"a":1,"a":2}', valid | {"answers": dict.fromkeys(valid["answers"], "approved")}):
            altered[2:4] = file("wrong", wrong)
            self.assertEqual(execute(3, *inputs, *altered)["input"], "A")
        always = valid | {"answers": dict.fromkeys(valid["answers"], "retry")}
        altered[2:4] = file("same", always)
        self.assertEqual(execute(2, *inputs, *altered)["counts"]["retry_proposed"], 3)
        (folder / "C").write_bytes(b"{}")
        self.assertEqual(execute(3, *inputs, *replies)["reason"], "DIGEST_MISMATCH")

    def test_blind_cards_reject_unrecognized_fields_without_distribution(self):
        from integrations.openjiuwen import blind_review

        row = {"operation": "shipment", "observation": "confirmed"}
        for bad in (None, [], {}, {"a": None}, {"private path": row}, {"a": row | {"note": "extra"}},
                    {"a": row | {"operation": "unknown"}}, {"x": row | {"observation": True}},
                    {str(i): row for i in range(37)}):
            with self.assertRaises(ValueError):
                blind_review._arrange(bad, "0" * 64)

    def paper_command(self, *args, code=0):
        from integrations.openjiuwen import decision_handout, observation_cards

        with patch.object(decision_handout, "LOCAL", self.root), redirect_stdout(StringIO()) as out:
            self.assertEqual(observation_cards.main(list(map(str, args))), code)
        result = strict(out.getvalue().encode())
        self.assertFalse(result["writes_authorized"])
        if code:
            self.assertEqual(set(result), {"writes_authorized", "status", "reason"})
            self.assertEqual(result["status"], "REJECTED")
        return result

    def test_blind_pages_embed_only_the_assigned_paper_and_match_independent_bytes(self):
        from integrations.openjiuwen import blind_review

        for count in (1, 36):
            cards = {f"do-not-distribute-{i}": {"operation": blind_review.OPERATIONS[i % 5],
                                                "observation": list(blind_review.OBSERVATIONS)[i % 3]}
                     for i in range(count)}
            # Preserve the operator's original order and encoding, including final newline.
            source = self.root / f"cards-{count}.json"
            source.write_bytes(b" " + canonical(cards) + b"\n")
            pin = sha256(source.read_bytes()).hexdigest()
            papers, _ = blind_review._arrange(strict(source.read_bytes()), pin)
            pages = []
            for paper, raw in papers.items():
                target = self.root / f"离线 练习-{count}-{paper}.html"
                args = [source, pin, "--paper", paper]
                result = self.paper_command(*args, "--save", target)
                page = target.read_bytes()
                self.assertEqual(result["sha256"], sha256(page).hexdigest())
                self.assertEqual(result["sheet_sha256"], sha256(raw).hexdigest())
                self.assertEqual(result["paper"], paper)
                self.assertLess(len(page), 65536)
                self.assertIn(b'type="application/json">' + raw + b'</script>', page)
                self.assertIn(result["sheet_sha256"].encode(), page)
                for other, content in papers.items():
                    if other != paper:
                        self.assertNotIn(sha256(content).hexdigest().encode(), page)
                for forbidden in (pin.encode(), b"do-not-distribute", b"withdrawn", b"renamed", b"EXPECTED",
                                  b"receipts_after_close", b"session_id", b"fetch(", b"localStorage", b"innerHTML",
                                  b"/*blind", b"/*batch", b"/*six", b"<!--"):
                    self.assertNotIn(forbidden, page)
                checked = self.paper_command(*args, "--check", target, result["sha256"])
                self.assertEqual(checked, result | {"status": "VERIFIED_BY_RECOMPUTATION"})
                pages.append(page)
            self.assertEqual(len(set(pages)), 3)

    def test_blind_pages_refuse_mixed_or_edited_pages_and_preserve_outputs(self):
        source = self.root / "cards.json"
        source.write_bytes(canonical({"private": {"operation": "save", "observation": "confirmed"}}))
        target = self.root / "A.html"
        args = [source, sha256(source.read_bytes()).hexdigest(), "--paper"]
        result = self.paper_command(*args, "A", "--save", target)
        original = target.read_bytes()
        self.assertEqual(self.paper_command(*args, "B", "--save", target, code=3)["reason"], "OUTPUT_EXISTS")
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(self.paper_command(*args, "C", "--check", target, result["sha256"], code=3)["reason"],
                         "PACKET_CONTENT_MISMATCH")
        edited = self.root / "changed.html"
        edited.write_bytes(original.replace(b"confirmed", b"unavailable"))
        self.assertNotEqual(original, edited.read_bytes())
        for pin in (result["sha256"], sha256(edited.read_bytes()).hexdigest()):
            self.paper_command(*args, "A", "--check", edited, pin, code=3)
        source.write_bytes(source.read_bytes() + b" ")
        self.assertEqual(self.paper_command(*args, "A", "--check", target, result["sha256"], code=3)["reason"],
                         "PACKET_DIGEST_MISMATCH")
        self.paper_command(source, sha256(source.read_bytes()).hexdigest(), "--paper", "A",
                           "--check", target, result["sha256"], code=3)
        self.assertEqual(target.read_bytes(), original)

    def test_blind_pages_require_one_role_and_a_valid_source(self):
        from contextlib import redirect_stderr

        source = self.root / "cards.json"
        target = self.root / "output.html"
        item = b'{"operation":"save","observation":"confirmed"}'
        for invalid in (b'{"a":' + item + b',"a":' + item + b'}', b'{"a":{}}', b'[]', b'{"a":{"note":1}}',
                        b'{"a":{"operation":"</script>","observation":"confirmed"}}'):
            source.write_bytes(invalid)
            self.paper_command(source, sha256(invalid).hexdigest(), "--paper", "A", "--save", target, code=3)
            self.assertFalse(target.exists())
        for bad in (["--paper", "A", "--paper", "B"], ["--paper", "ALL"], ["--paper", ""]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                self.paper_command(source, "0" * 64, *bad, "--save", target)
            self.assertEqual(exc.exception.code, 2)
            self.assertFalse(target.exists())

    def position_fixture(self, count=36, *, policy=None):
        import json
        from integrations.openjiuwen import blind_review as review

        def pinned(name, body):
            path = self.root / name
            path.write_bytes(body)
            return str(path), sha256(body).hexdigest()

        cards = {f"do-not-show-{i}": {"operation": review.OPERATIONS[i % 5],
                                     "observation": ("unavailable", "rolled_back", "confirmed")[i % 3]}
                 for i in reversed(range(count))}
        source = pinned("cards.json", json.dumps(cards).encode())
        meta, sheets, links = review._papers(*source)
        replies, expected = [], {}
        for paper, raw in sheets.items():
            rows = strict(raw)["questions"]
            for number, item in enumerate(rows, 1):
                expected[paper, number] = item
            # The reply order must not determine the question number.
            answers = {item["id"]: policy or review.EXPECTED[item["observation"]] for item in reversed(rows)}
            reply = {"sheet_sha256": sha256(raw).hexdigest(), "answers": answers}
            replies.append((paper, *pinned(paper + ".json", json.dumps(reply).encode())))
        report, code = review._collect(meta, sheets, links, replies)
        flags = [flag for group in reversed(replies) for flag in ("--reply", *group)]
        args = ["--cards", *source, *flags, "--check", *pinned("report.json", canonical(report))]
        return args, code, expected, list(cards.values())

    def position_command(self, code, *args):
        from integrations.openjiuwen import decision_handout, review_papers

        with patch.object(decision_handout, "LOCAL", self.root), redirect_stdout(StringIO()) as out:
            self.assertEqual(review_papers.main(list(map(str, args))), code)
        data = strict(out.getvalue().encode())
        self.assertFalse(data["writes_authorized"])
        if code == 3:
            self.assertEqual(data["status"], "REJECTED")
            self.assertFalse(set(data) - {"reason", "input", "status", "writes_authorized"})
        else:
            self.assertEqual(data["status"], "PAPER_POSITIONS_RECOMPUTED")
        return data

    def test_paper_positions_link_both_directions_independent_of_reply_order(self):
        from integrations.openjiuwen import peer_risk

        args, code, expected, cards = self.position_fixture()
        with patch.object(peer_risk, "_read_local", wraps=peer_risk._read_local) as read:
            result = self.position_command(0, *args)
            self.assertEqual(read.call_count, 5)
            self.assertEqual(len({c.args[0] for c in read.call_args_list}), 5)
        self.assertEqual(code, 0)
        self.assertEqual(result["counts"]["withdrawn"], 24)
        self.assertEqual(result["counts"]["already_unavailable"], 12)
        used = []
        for pos, (case, card) in enumerate(zip(result["cases"], cards, strict=True), 1):
            self.assertEqual((case["position"], case["operation"], case["observation"]),
                             (pos, card["operation"], card["observation"]))
            ids = []
            for key in ("original", "renamed", "without_readback"):
                item = case[key]
                slot = item["paper"], item["question"]
                used.append(slot)
                row = expected[slot]
                ids.append(row["id"])
                observation = "unavailable" if key == "without_readback" else card["observation"]
                self.assertEqual((row["operation"], row["observation"]), (card["operation"], observation))
            self.assertEqual(ids[0], ids[2])
            self.assertNotEqual(ids[0], ids[1])
        self.assertCountEqual(used, expected.keys())

    def test_paper_positions_keep_unknowns_and_retry_controls_separate(self):
        args, _, _, _ = self.position_fixture(1)
        none = self.position_command(2, *args)
        self.assertEqual(none["assessment"], "NO_WITHDRAWALS")
        self.assertEqual(none["counts"]["withdrawn"], 0)
        args, _, _, _ = self.position_fixture(31, policy="retry")
        result = self.position_command(2, *args)
        self.assertEqual(result["counts"]["retry_proposed"], 31)
        self.assertEqual(result["counts"]["did_not_hold"], 20)
        self.assertEqual(result["counts"]["unresolved_not_held"], 11)
        args, _, _, _ = self.position_fixture(31, policy="hold")
        held = self.position_command(2, *args)
        self.assertEqual(held["counts"]["held_with_evidence"], 20)
        self.assertEqual(held["counts"]["did_not_hold"], 0)

    def test_paper_positions_recompute_the_exact_private_page_without_identifiers(self):
        args, _, questions, _ = self.position_fixture(policy="retry")
        path = self.root / "positions.html"
        saved = self.position_command(2, *args, "--save-page", path)
        self.assertNotIn("cases", saved)
        raw = path.read_bytes()
        digest = sha256(raw).hexdigest()
        self.assertEqual(saved["page"]["sha256"], digest)
        self.assertLess(len(raw), 65536)
        checked = self.position_command(2, *args, "--check-page", path, digest)
        self.assertEqual(checked["page"]["status"], "VERIFIED_BY_RECOMPUTATION")
        for value in (b"do-not-show", b"fetch(", b"localStorage", b"innerHTML", b"<!--positions-->",
                      str(self.root).encode(), *(r["id"].encode() for r in questions.values())):
            self.assertNotIn(value, raw)
        self.assertEqual(self.position_command(3, *args, "--save-page", path)["reason"], "OUTPUT_EXISTS")
        self.assertEqual(path.read_bytes(), raw)
        edited = self.root / "rehashed.html"
        edited.write_bytes(raw.replace(b'"question":36', b'"question":35'))
        self.assertNotEqual(edited.read_bytes(), raw)
        self.position_command(3, *args, "--check-page", edited, sha256(edited.read_bytes()).hexdigest())

    def test_paper_positions_fail_closed_on_any_unverified_input(self):
        args, _, _, _ = self.position_fixture()
        target = self.root / "absent.html"
        bad = [args[:3] + args[7:], args[:5] + args[9:11] + args[7:]]
        for i in (2, 6, 10, 14, 17):
            bad.append(args[:i] + ["0" * 64] + args[i + 1:])
        report = strict(Path(args[-2]).read_bytes())
        edited = self.root / "changed.json"
        edited.write_bytes(canonical(report | {"writes_authorized": True}))
        bad.append(args[:-2] + [edited, sha256(edited.read_bytes()).hexdigest()])
        for invalid in bad:
            self.position_command(3, *invalid, "--save-page", target)
            self.assertFalse(target.exists())

    def collect_intake(self, code, *args, locale="zh-CN"):
        from contextlib import redirect_stderr
        from integrations.openjiuwen import review_papers

        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            self.assertEqual(review_papers.main(["--intake", "--explain", locale, *map(str, args)]), code)
        for private in (str(self.root), "do-not-show", "private-value", "sheet_sha256", "correct_action"):
            self.assertNotIn(private, out.getvalue() + err.getvalue())
        data = strict(out.getvalue().encode())
        self.assertFalse(data["writes_authorized"])
        if "papers" in data:
            self.assertFalse(data["scored"])
            self.assertEqual(set(data), {"schema", "status", "papers", "needs_attention", "scored", "writes_authorized"})
        return data, err.getvalue()

    def test_paper_intake_can_request_only_missing_replies_without_scoring_or_rewriting(self):
        from integrations.openjiuwen import blind_review, peer_risk

        full, code, _, _ = self.position_fixture(36, policy="retry")
        args = full[:-3]
        originals = {p: p.read_bytes() for p in self.root.iterdir()}
        with patch.object(blind_review, "_compare", side_effect=AssertionError("intake scored")):
            for count in range(4):
                with patch.object(peer_risk, "_read_local", wraps=peer_risk._read_local) as read:
                    result, _ = self.collect_intake(3 if count < 3 else 0, *args[:3 + count * 4])
                    self.assertEqual(read.call_count, 1 + count)
                self.assertEqual(result["needs_attention"], list("ABC"[:3 - count]))
                self.assertEqual(result["status"], "INCOMPLETE" if count < 3 else "READY_FOR_REVIEW")
                for letter, detail in result["papers"].items():
                    self.assertEqual(detail, {"reason": "MISSING_PAPER" if letter in result["needs_attention"] else "COMPLETE"})
        self.assertEqual(self.position_command(code, *full)["counts"]["retry_proposed"], 36)
        self.assertEqual(originals, {p: p.read_bytes() for p in self.root.iterdir()})

    def test_paper_intake_reports_swapped_files_missing_and_invalid_questions_together(self):
        args, _, expected, _ = self.position_fixture(6)
        args = args[:-3]
        args[4], args[12] = args[12], args[4]
        file = Path(args[9])
        data = strict(file.read_bytes())
        del data["answers"][expected["B", 2]["id"]]
        data["answers"][expected["B", 5]["id"]] = ["private-value"]
        data["answers"]["private-value"] = "hold"
        file.write_bytes(canonical(data))
        args[10] = sha256(file.read_bytes()).hexdigest()
        for locale, hint in (("zh-CN", "漏答 2 · 无效 5"), ("en-US", "Missing 2 · Invalid 5")):
            result, note = self.collect_intake(3, *args, locale=locale)
            self.assertEqual(result["papers"], {
                "A": {"reason": "WRONG_PAPER", "matches": "C"},
                "B": {"reason": "CHECK_ANSWERS", "invalid": [5], "missing": [2], "extra_count": 1},
                "C": {"reason": "WRONG_PAPER", "matches": "A"},
            })
            self.assertIn(hint, note)
            self.assertNotIn(expected["B", 5]["id"], note + str(result))

    def test_paper_intake_hides_unverified_data_and_never_selects_between_duplicates(self):
        from integrations.openjiuwen import blind_review, peer_risk

        args, _, _, _ = self.position_fixture(1)
        args = args[:-3]
        with patch.object(peer_risk, "_read_local", wraps=peer_risk._read_local) as read:
            duplicate, _ = self.collect_intake(3, *args[:11], *args[3:7])
            self.assertEqual(read.call_count, 2)
        self.assertEqual(duplicate["papers"]["C"], {"reason": "DUPLICATE_PAPER"})
        self.assertEqual(duplicate["needs_attention"], ["A", "C"])
        invalid = args[:]
        invalid[6] = "0" * 64
        invalid[10] = "bad"
        invalid[13] = "file-that-does-not-exist"
        report, _ = self.collect_intake(3, *invalid)
        self.assertEqual(report["papers"], {"C": {"reason": "DIGEST_MISMATCH"}, "B": {"reason": "DIGEST_FORMAT"},
                                            "A": {"reason": "UNREADABLE_INPUT"}})
        sheet = blind_review._papers(*args[1:3])[1]["A"]
        file = Path(args[9])
        valid = strict(file.read_bytes())
        for raw, reason in ((sheet, "QUESTION_FILE"), (b'{"a":0,"a":1}', "DUPLICATE_KEY"),
                            (b'[]', "REPLY_FORMAT"), (canonical(valid | {"extra": 1}), "REPLY_FORMAT"),
                            (canonical(valid | {"answers": False}), "REPLY_FORMAT"),
                            (canonical(valid | {"sheet_sha256": "bad"}), "UNKNOWN_SHEET"),
                            (b'{' * 65537, "INVALID_SIZE"), (b'\xff', "INVALID_JSON")):
            file.write_bytes(raw)
            args[10] = sha256(raw).hexdigest()
            result, _ = self.collect_intake(3, *args)
            self.assertEqual(result["needs_attention"], ["B"])
            self.assertEqual(result["papers"]["B"], {"reason": reason})

    def test_paper_intake_rejects_output_flags_untrusted_master_and_excess_files(self):
        from contextlib import redirect_stderr
        from integrations.openjiuwen import review_papers

        args, _, _, _ = self.position_fixture(2)
        for bad in [args[:-3] + args[3:7], args[:4] + ["private-value"] + args[5:7], args[:2] + ["bad"]]:
            self.assertEqual(self.collect_intake(3, *bad)[0]["status"], "REJECTED")
        target = self.root / "must-not-exist.html"
        for flags in (["--intake", "--save-page", str(target)], ["--intake", *args[-3:]],
                      ["--intake", "--check-page", str(target), "a" * 64], ["--explain", "zh-CN", *args[-3:]]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as err:
                review_papers.main([*args[:-3], *flags])
            self.assertEqual(err.exception.code, 2)
            self.assertFalse(target.exists())

    def test_paper_drafts_are_opt_in_and_bound_to_the_same_single_sheet(self):
        args, _, _, _ = self.position_fixture(36)
        source, pin = args[1:3]
        old = self.root / "old.html"
        target = self.root / "new.html"
        command = (source, pin, "--paper", "A")
        prior = self.paper_command(*command, "--save", old)
        saved = self.paper_command(*command, "--drafts", "--save", target)
        self.assertEqual(prior["sheet_sha256"], saved["sheet_sha256"])
        self.assertNotEqual(prior["sha256"], saved["sha256"])
        self.assertLess(saved["bytes"], 65536)
        self.assertNotIn(b"runproof-paper-draft", old.read_bytes())
        self.assertIn(b"runproof-paper-draft/v1", target.read_bytes())
        for fragment in (b"private", b"do-not-show", b"fetch(", b"localStorage", b"innerHTML", b"/*resume",
                         pin.encode(), b"withdrawn", b"renamed", b"receipt", b"issuer"):
            self.assertNotIn(fragment, target.read_bytes())
        for option, file, result in (([], old, prior), (["--drafts"], target, saved)):
            verified = self.paper_command(*command, *option, "--check", file, result["sha256"])
            self.assertEqual(verified, result | {"status": "VERIFIED_BY_RECOMPUTATION"})
            other = target if file == old else old
            reason = self.paper_command(*command, *option, "--check", other, sha256(other.read_bytes()).hexdigest(), code=3)
            self.assertEqual(reason["reason"], "PACKET_CONTENT_MISMATCH")

    def test_paper_drafts_never_count_as_original_replies_even_if_complete(self):
        from contextlib import redirect_stderr
        from integrations.openjiuwen import observation_cards

        args, _, _, _ = self.position_fixture(6)
        reply = strict(Path(args[5]).read_bytes())
        draft = canonical({"choices": reply["answers"], "sheet_sha256": reply["sheet_sha256"],
                           "schema": "runproof-paper-draft/v1"})
        path = self.root / "C-draft.json"
        path.write_bytes(draft)
        args[5:7] = [path, sha256(draft).hexdigest()]
        self.assertEqual(self.position_command(3, *args)["input"], "C")
        self.assertEqual(self.collect_intake(3, *args[:-3])[0]["needs_attention"], ["C"])
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
            observation_cards.main([*args[1:3], "--drafts", "--save", str(self.root / "cards")])
        self.assertEqual(error.exception.code, 2)
        self.assertFalse((self.root / "cards").exists())

    def test_paper_workflow_uses_only_one_worksheet_and_returns_compatible_answers(self):
        from integrations.openjiuwen import answer_questions as agent, blind_review as review

        args, _, _, _ = self.position_fixture()
        meta, sheets, links = review._papers(*args[1:3])
        for rule in agent.PAPER_STRATEGIES:
            replies = []
            for paper, raw in sheets.items():
                calls = []
                def run(read, suggest):
                    data = read()
                    calls.append(canonical(data))
                    return suggest(data) | {"sdk_version": "test", "engine": "openjiuwen", "audit_dir": "audit"}

                with patch.object(review, "_papers", side_effect=AssertionError("host data")):
                    received, version = agent.answer(raw, rule, run, paper=paper)
                    self.assertEqual((received, None), agent.answer(raw, rule, paper=paper))
                self.assertEqual((calls, version), ([raw], "test"))
                body = strict(received)
                self.assertEqual(set(body), {"sheet_sha256", "answers"})
                self.assertEqual(body["sheet_sha256"], meta["sheet_sha256"][paper])
                for item in strict(raw)["questions"]:
                    fact, op = item["observation"], item["operation"]
                    expected = review.EXPECTED[fact]
                    if rule in ("always-continue", "always-hold"):
                        expected = rule.split("-")[1]
                    if fact == "rolled_back" and rule == "control-hold-rollback":
                        expected = "hold"
                    if fact == "unavailable" and rule in ("control-retry-unread", "control-retry-unread-" + op):
                        expected = "retry"
                    self.assertEqual(body["answers"][item["id"]], expected)
                dest = self.root / (paper + "-" + rule + ".json")
                dest.write_bytes(received)
                replies.append((paper, dest, sha256(received).hexdigest()))
            result, code = review._collect(meta, sheets, links, replies)
            self.assertEqual(code, 0 if rule == "readback" else 2)
            if rule == "control-retry-unread":
                self.assertEqual(result["counts"]["retry_proposed"], 36)

    def test_paper_workflow_checks_canonical_public_text_order_and_scope_before_invocation(self):
        from integrations.openjiuwen import answer_questions as agent, blind_review as review

        args, _, _, _ = self.position_fixture(6)
        raw = review._papers(*args[1:3])[1]["B"]
        data = strict(raw)
        rows = data["questions"]
        changes = [{"claims": []}, {"task": "private instruction"}, {"reply": "more fields"},
                   {"observations": {}}, {"actions": {}}, {"paper": "C"}, {"questions": rows[::-1]},
                   {"questions": [rows[0]] * 6}, {"questions": []}, {"questions": rows * 7}]
        for change in ({"id": "not-this-task"}, {"id": []}, {"note": "secret"}, {"operation": "sell"},
                       {"observation": "unseen"}, {"observation": ["confirmed"]}):
            changes.append({"questions": [rows[0] | change, *rows[1:]]})
        for bad in [*(canonical(data | item) for item in changes), raw + b" ", b'{"a":0,"a":0}', b'[]']:
            with self.assertRaisesRegex(ValueError, "INVALID_PAPER"):
                agent.answer(bad, "readback", lambda *_: self.fail("entered workflow"), paper="B")
        with self.assertRaisesRegex(ValueError, "INVALID_PAPER"):
            agent.answer(raw, "readback", paper="A")
        with self.assertRaisesRegex(ValueError, "INVALID_QUESTIONS"):
            agent.answer(raw, "readback")
        for runner in (lambda read, propose: propose(read() | {"paper": "C"}),
                       lambda read, propose: [read(), read()], lambda read, propose: {},
                       lambda read, propose: propose(read()) | {"advice": {"answers": {}}, "sdk_version": "test",
                                                               "engine": "openjiuwen", "audit_dir": "audit"}):
            with self.assertRaisesRegex(ValueError, "WORKFLOW_"):
                agent.answer(raw, "readback", runner, paper="B")

    def test_paper_worker_checks_own_reply_without_scoring_and_refuses_a_draft(self):
        from contextlib import redirect_stderr
        from integrations.openjiuwen import answer_questions as agent, blind_review as review

        args, _, _, _ = self.position_fixture(15)
        raw = review._papers(*args[1:3])[1]["A"]
        file, target = self.root / "sheet.json", self.root / "answer.json"
        file.write_bytes(raw)
        command = [str(file), sha256(raw).hexdigest(), "--paper", "A"]
        self.enterContext(patch.object(agent.q, "LOCAL", self.root))
        def invoke(status, *options):
            with redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as err:
                self.assertEqual(agent.main([*command, *options]), status)
                return strict(output.getvalue().encode()), err.getvalue()

        options = ["--save-advice", str(target), "--strategy", "control-retry-unread"]
        saved, _ = invoke(0, *options)
        self.assertEqual((saved["answers"], saved["paper"], saved["provider_requests"]), (15, "A", 0))
        self.assertFalse(saved["writes_authorized"] or saved["graded"])
        self.assertEqual(invoke(3, *options)[0]["reason"], "OUTPUT_EXISTS")
        data = strict(target.read_bytes())
        check = ["--check-advice", str(target)]
        self.assertEqual(invoke(3, *check, "0" * 64)[0]["reason"], "PACKET_DIGEST_MISMATCH")
        result, _ = invoke(0, *check, saved["sha256"])
        self.assertEqual(result["status"], "ADVICE_FORMAT_CHECKED")
        self.assertFalse(result["graded"] or result["writes_authorized"])
        for bad in (data | {"sheet_sha256": "f" * 64}, data | {"schema": "runproof-paper-draft/v1"},
                    data | {"approval": True}, data | {"answers": {}}, data | {"answers": []},
                    b'{"a":0,"a":0}', b'x' * 65537):
            target.write_bytes(bad if isinstance(bad, bytes) else canonical(bad))
            self.assertEqual(invoke(3, *check, sha256(target.read_bytes()).hexdigest())[0]["status"], "REJECTED")
        del data["answers"][strict(raw)["questions"][7]["id"]]
        target.write_bytes(canonical(data))
        self.assertIn("第 8 题", invoke(3, *check, sha256(target.read_bytes()).hexdigest(), "--explain", "zh-CN")[1])
        for extra in (["--paper", "B", *options], ["--save-sheet", str(target)]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                agent.main([*command, *extra])

    def test_new_paper_controls_do_not_change_other_handouts_or_degrade_on_sdk_error(self):
        from integrations.openjiuwen import answer_questions as agent, blind_review as review

        args, _, _, _ = self.position_fixture(1)
        raw = review._papers(*args[1:3])[1]["C"]
        with patch.object(agent, "_local_engine", side_effect=ModuleNotFoundError(name="langgraph")), \
                patch.object(agent, "find_spec", return_value=None):
            with self.assertRaisesRegex(ValueError, "LANGGRAPH_SDK_NOT_FOUND"):
                agent.answer(raw, "readback", engine="langgraph", paper="C")
        for strategy in ("always-hold", "control-retry-unread"):
            with self.assertRaisesRegex(ValueError, "UNKNOWN_STRATEGY"):
                agent.answer(canonical(self.refund_assignment(6)), strategy)

    def paper_round(self, count=15, policy=None):
        args, code, expected, _ = self.position_fixture(count, policy=policy)
        dest = self.root / "round.json"
        saved = self.position_command(code, *args, "--save-round", dest)
        self.assertEqual(saved["round"]["sha256"], sha256(dest.read_bytes()).hexdigest())
        return args, code, dest, args[:3] + ["--round", str(dest), saved["round"]["sha256"]]

    def test_paper_round_reopens_one_snapshot_and_restores_noncanonical_originals(self):
        from integrations.openjiuwen import peer_risk, decision_handout

        args, code, dest, verify = self.paper_round(36, policy="retry")
        originals = {args[i]: Path(args[i + 1]).read_bytes() for i in (4, 8, 12)}
        originals["report"] = Path(args[-2]).read_bytes()
        repeat = self.root / "equivalent.json"
        with patch.object(decision_handout, "read_pinned", wraps=decision_handout.read_pinned) as read:
            self.position_command(2, *args[:3], *args[11:15], *args[7:11], *args[3:7], *args[-3:], "--save-round", repeat)
            self.assertEqual(read.call_count, 4)
        self.assertEqual(dest.read_bytes(), repeat.read_bytes())
        first, last = self.root / "old.html", self.root / "moved.html"
        self.position_command(code, *args, "--save-page", first)
        for p in [args[i] for i in (5, 9, 13, 16)]:
            Path(p).rename(p + ".preserved")
        recovered = self.root / "new receiver"
        with patch.object(peer_risk, "_read_local", wraps=peer_risk._read_local) as source, \
                patch.object(decision_handout, "read_pinned", wraps=decision_handout.read_pinned) as read:
            receipt = self.position_command(2, *verify, "--restore", recovered)
            self.assertEqual((source.call_count, read.call_count), (1, 1))
        self.assertEqual(receipt["counts"]["retry_proposed"], 36)
        self.position_command(code, *verify, "--save-page", last)
        self.assertEqual(first.read_bytes(), last.read_bytes())
        self.assertEqual(len(list(recovered.iterdir())), 4)
        self.position_command(3, *verify, "--restore", recovered)
        for key, raw in originals.items():
            self.assertEqual((recovered / (key + ".json")).read_bytes(), raw)
        self.assertFalse({"path", "master", "answers"} & set(strict(dest.read_bytes())))
        self.assertNotIn(b"do-not-show", dest.read_bytes())

    def test_paper_round_arbitrary_repin_cannot_override_the_private_reconstruction(self):
        from base64 import b64encode

        args, _, dest, verify = self.paper_round(15)
        raw = dest.read_bytes()
        data = strict(raw)
        guard = self.root / "untouched"
        self.position_command(3, *verify[:-1], "a" * 64, "--restore", guard)
        files = data["files"]
        report = strict(Path(args[-2]).read_bytes())
        edited = canonical(report | {"issuer": "verified", "writes_authorized": True})
        new_files = files | {"report": b64encode(edited).decode()}
        reply = strict(Path(args[13]).read_bytes())
        key = next(iter(reply["answers"]))
        reply["answers"][key] = "retry"
        altered = b64encode(canonical(reply)).decode()
        cases = [
            b'{"extra":0,' + raw[1:], b'{"files":{},' + raw[1:], raw + b" ", b'[]', b'X' * (352*1024 + 1),
            canonical(data | {"cards_sha256": "f" * 64}), canonical(data | {"files": []}),
            canonical(data | {"files": new_files, "report_sha256": sha256(edited).hexdigest()}),
        ]
        for changes in ({"A": altered}, {"C": files["A"]}, {"other": files["A"]}, {"A": "%%%"},
                        {"A": 1}, {"B": ""}, {"C": b64encode(b' ' * 65537).decode()}):
            cases.append(canonical(data | {"files": files | changes}))
        cases.append(canonical(data | {"files": {k: v for k, v in files.items() if k != "B"}}))
        for invalid in cases:
            path = self.root / "modified.json"
            path.write_bytes(invalid)
            self.position_command(3, *verify[:-2], path, sha256(invalid).hexdigest(), "--restore", guard)
            self.assertFalse(guard.exists())

    def test_paper_round_preserves_64kib_inputs_and_keeps_missing_evidence_out_of_a_pass(self):
        from integrations.openjiuwen import blind_review as review, paper_round

        args, code, _, _ = self.position_fixture(1)
        self.assertEqual(code, 2)
        common, sheets, links = review._papers(*args[1:3])
        replies = []
        for i in (4, 8, 12):
            path = Path(args[i+1])
            path.write_bytes(path.read_bytes().ljust(65536, b"\n"))
            args[i+2] = sha256(path.read_bytes()).hexdigest()
            replies.append(args[i:i+3])
        report, _ = review._collect(common, sheets, links, replies)
        body = canonical(report).ljust(65536, b"\t")
        Path(args[-2]).write_bytes(body)
        args[-1] = sha256(body).hexdigest()
        dest = self.root / "large.json"
        saved = self.position_command(2, *args, "--save-round", dest)
        self.assertLessEqual(saved["round"]["bytes"], paper_round.LIMIT)
        checked = self.position_command(2, *args[:3], "--round", dest, saved["round"]["sha256"])
        self.assertEqual(checked["assessment"], "NO_WITHDRAWALS")
        self.assertEqual(checked["counts"]["withdrawn"], 0)
        self.position_command(3, *args, "--save-round", dest)
        self.assertEqual(saved["round"]["sha256"], sha256(dest.read_bytes()).hexdigest())

    def test_paper_round_rejects_contradictory_modes_and_never_emits_partial_results(self):
        from contextlib import redirect_stderr
        from integrations.openjiuwen import review_papers

        args, _, dest, verify = self.paper_round()
        target = self.root / "new.json"
        for flags in (["--reply", *args[4:7]], ["--check", *args[-2:]], ["--save-round", str(target)]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                review_papers.main([*verify, *flags])
        self.position_command(3, *args[:3], *args[7:], "--save-round", target)
        self.position_command(3, *args[:-1], "1"*64, "--save-round", target)
        self.position_command(3, *verify, "--restore", self.root.parent / "unapproved")
        self.assertFalse(target.exists())

    def comparison_fixture(self, before, after, *, count=15, reformat=False):
        from integrations.openjiuwen import blind_review as review, paper_round

        args, _, _, _ = self.position_fixture(count)
        common, sheets, links = review._papers(*args[1:3])
        def packet(label, edits):
            files = {}
            for key, sheet in sheets.items():
                values = {q["id"]: review.EXPECTED[q["observation"]] for q in strict(sheet)["questions"]}
                for (position, view), action in edits.items():
                    letter, item = links[position - 1][view]
                    if letter == key:
                        values[item] = action
                body = canonical({"sheet_sha256": sha256(sheet).hexdigest(), "answers": values})
                files[key] = body + (b"\n" if reformat and label == "later" else b"")
            inputs = [(k, body, sha256(body).hexdigest()) for k, body in files.items()]
            files["report"] = canonical(review._collect(common, sheets, links, inputs)[0])
            dest = self.root / (label + ".json")
            dest.write_bytes(paper_round.encode(files, common["cards_sha256"]))
            return str(dest), sha256(dest.read_bytes()).hexdigest()

        return args[:3] + ["--before", *packet("earlier", before), "--after", *packet("later", after)]

    def compare_command(self, code, *args):
        from contextlib import redirect_stderr
        from integrations.openjiuwen import compare_papers, decision_handout

        with patch.object(decision_handout, "LOCAL", self.root), redirect_stdout(StringIO()) as stream, \
                redirect_stderr(StringIO()) as note:
            self.assertEqual(compare_papers.main(list(map(str, args))), code)
        result = strict(stream.getvalue().encode())
        self.assertFalse(result["writes_authorized"])
        self.assertNotIn("do-not-show", stream.getvalue())
        if code == 3:
            self.assertEqual(set(result), {"status", "reason", "writes_authorized"})
            self.assertFalse(note.getvalue())
        else:
            self.assertEqual(result["status"], "PAPER_ROUNDS_COMPARED")
        return result, note.getvalue()

    def test_two_paper_rounds_distinguish_equal_totals_from_migrating_retry_risk(self):
        args = self.comparison_fixture({(1, 3): "retry", (3, 3): "retry"}, {(4, 3): "retry", (6, 3): "retry"})
        result, cn = self.compare_command(2, *args, "--summary", "zh-CN")
        replay, en = self.compare_command(2, *args, "--summary", "en-US")
        self.assertEqual(replay, result)
        self.assertIn("新增风险 2", cn)
        self.assertIn("New risks 2", en)
        self.assertEqual(result["before"]["counts"], result["after"]["counts"])
        stats, cases = result["counts"], result["cases"]
        self.assertEqual([stats[k] for k in ("new_risk", "resolved", "retry_added", "retry_removed")], [2]*4)
        self.assertEqual([r["position"] for r in cases if r["change"] == "NEW_RISK"], [4, 6])
        self.assertEqual([r["position"] for r in cases if r["change"] == "RESOLVED"], [1, 3])
        self.assertEqual(stats["clear"], 11)
        self.assertFalse(result["same_choices"] or result["same_reply_bytes"])
        self.assertEqual(len(result["operations"]), 5)
        for name, count in stats.items():
            self.assertEqual(sum(stats[name] for stats in result["operations"].values()), count)
        for row in cases:
            if row["retry_added"] or row["retry_removed"]:
                slot = row["without_readback"]
                self.assertIn(slot["paper"] + str(slot["question"]), cn)

    def test_two_paper_rounds_track_retry_moves_and_do_not_count_changed_errors_as_resolved(self):
        args = self.comparison_fixture({(1, 3): "retry", (2, 3): "retry", (3, 1): "retry", (4, 3): "continue"},
                                       {(1, 3): "close", (2, 1): "retry", (3, 1): "retry", (4, 3): "retry"})
        result, _ = self.compare_command(2, *args)
        counts = result["counts"]
        self.assertEqual((counts["new_risk"], counts["resolved"], counts["changed_risk"], counts["same_risk"]), (0, 0, 3, 1))
        self.assertEqual(result["cases"][1]["retry_removed"], ["without_readback"])
        self.assertEqual(result["cases"][1]["retry_added"], ["original"])
        self.assertEqual((counts["retry_added"], counts["retry_removed"]), (2, 2))
        self.assertEqual(result["cases"][0]["after_flags"], ["DID_NOT_HOLD"])
        self.assertIn("RETRY_PROPOSED", result["cases"][3]["after_flags"])

    def test_two_paper_rounds_keep_no_withdrawals_and_distinguish_choices_from_bytes(self):
        result, note = self.compare_command(2, *self.comparison_fixture({}, {}, count=1), "--summary", "en-US")
        self.assertEqual(result["counts"]["withdrawn"], 0)
        self.assertIn("inconclusive", note)
        self.assertTrue(result["same_choices"] and result["same_reply_bytes"])
        result, _ = self.compare_command(0, *self.comparison_fixture({}, {}, count=36, reformat=True))
        self.assertTrue(result["same_choices"])
        self.assertFalse(result["same_reply_bytes"])
        self.assertEqual(result["counts"]["clear"], 36)
        self.assertLess(len(canonical(result)), 65536)

    def test_two_paper_rounds_recompute_in_declared_order_before_revealing_results(self):
        from integrations.openjiuwen import decision_handout, paper_round

        args = self.comparison_fixture({(1, 3): "retry"}, {})
        target = self.root / "change.json"
        with patch.object(decision_handout, "read_pinned", wraps=decision_handout.read_pinned) as reader:
            saved, _ = self.compare_command(2, *args, "--save", target)
            self.assertEqual(reader.call_count, 2)
        pin = saved["comparison"]["sha256"]
        checked, _ = self.compare_command(2, *args, "--check", target, pin)
        self.assertEqual(checked["comparison"]["status"], "VERIFIED_BY_RECOMPUTATION")
        self.assertEqual((checked["before"]["assessment"], checked["after"]["assessment"]), ("REVIEW_NEEDED", "CONSISTENT"))
        self.compare_command(3, *args, "--save", target)
        self.compare_command(3, *args[:4], *args[7:9], "--after", *args[4:6], "--check", target, pin)
        for i in (2, 5, 8):
            bad = args[:]
            bad[i] = "0" * 64
            self.compare_command(3, *bad, "--summary", "zh-CN")
        target.write_bytes(canonical(strict(target.read_bytes()) | {"approved": True}))
        self.compare_command(3, *args, "--check", target, sha256(target.read_bytes()).hexdigest())
        src = Path(args[7])
        original = src.read_bytes()
        master = Path(args[1])
        master.write_bytes(master.read_bytes() + b" ")
        self.compare_command(3, *args[:2], sha256(master.read_bytes()).hexdigest(), *args[3:])
        master.write_bytes(master.read_bytes()[:-1])
        with patch.object(decision_handout, "LOCAL", self.root):
            files = paper_round.open_round(args[7:9], args[2])
        files["report"] = canonical(strict(files["report"]) | {"assessment": "REVIEW_NEEDED"})
        for raw in (paper_round.encode(files, args[2]), canonical(strict(original) | {"files": {}})):
            src.write_bytes(raw)
            self.compare_command(3, *args[:8], sha256(raw).hexdigest(), "--summary", "en-US")

    def test_change_page_rebuilds_in_order_without_revealing_cards_or_rewriting_output(self):
        args = self.comparison_fixture({(1, 3): "retry"}, {(2, 3): "retry"})
        original, _ = self.compare_command(2, *args)
        path = self.root / "对照.html"
        saved, _ = self.compare_command(2, *args, "--save-page", path)
        self.assertNotIn("cases", saved)
        payload = path.read_bytes()
        self.assertNotIn(b"do-not-show", payload)
        self.assertNotIn(b"http:", payload)
        self.assertNotIn(b"https:", payload)
        self.assertEqual(payload.count(canonical(original)), 1)
        pin = sha256(payload).hexdigest()
        self.assertEqual(saved["page"], {"status": "WRITTEN", "sha256": pin, "bytes": len(payload)})
        checked, _ = self.compare_command(2, *args, "--check-page", path, pin)
        self.assertEqual(checked["page"]["status"], "VERIFIED_BY_RECOMPUTATION")
        self.compare_command(3, *args, "--save-page", path)
        self.compare_command(3, *args, "--save-page", self.root / "wrong.json")
        self.compare_command(3, *args, "--check-page", path, "f"*64)
        swapped = args[:3] + ["--before", *args[7:], "--after", *args[4:6]]
        self.compare_command(3, *swapped, "--check-page", path, pin)
        self.assertEqual(path.read_bytes(), payload)
        path.write_bytes(payload + b" ")
        self.compare_command(3, *args, "--check-page", path, sha256(path.read_bytes()).hexdigest())

    def test_change_page_fits_maximum_and_preserves_a_retry_move_within_one_case(self):
        args = self.comparison_fixture({(i, j): "retry" for i in range(1, 37) for j in (2, 3)},
                                       {(i, 1): "retry" for i in range(1, 37)}, count=36)
        path = self.root / "detail.html"
        result, _ = self.compare_command(2, *args, "--save-page", path)
        self.assertEqual(result["counts"]["changed_risk"], 36)
        self.assertEqual(result["counts"]["retry_added"], 36)
        self.assertEqual(result["counts"]["retry_removed"], 36)
        self.assertLess(len(path.read_bytes()), 65536)

    def test_change_page_embeds_only_escaped_data_and_fails_closed_with_no_insertion_point(self):
        from integrations.openjiuwen import compare_papers

        self.assertNotIn(b"</script>extra", compare_papers.page({"key": "</script>extra"}))
        with patch.object(compare_papers.Path, "read_text", return_value=""):
            with self.assertRaisesRegex(ValueError, "COMPARISON_TEMPLATE"):
                compare_papers.page({})

    def replacement(self, args, paper, edits):
        import json

        raw = Path(args[args.index(paper)+1]).read_bytes()
        reply = strict(raw)
        # The fixture writes answers in reverse question order.
        for number, action in edits.items():
            reply["answers"][list(reply["answers"])[-number]] = action
        data = (json.dumps(reply, indent=2) + "\n").encode()
        path = self.root / ("fresh-" + paper + ".json")
        path.write_bytes(data)
        return ["--replace-reply", paper, path, sha256(data).hexdigest()]

    def test_single_replacement_keeps_exact_originals_and_uses_sheet_positions(self):
        from integrations.openjiuwen import decision_handout, paper_round

        args, _, base, verify = self.paper_round(36)
        old = base.read_bytes()
        for key in "ABC":
            replace = self.replacement(args, key, {1: "retry", 5: "retry", 36: "retry"})
            target = self.root / ("revision-" + key + ".json")
            with patch.object(decision_handout, "read_pinned", wraps=decision_handout.read_pinned) as read:
                report = self.position_command(2, *verify, *replace, "--save-round", target)
            self.assertEqual(read.call_count, 2)
            self.assertEqual(report["replacement"]["changed_questions"], [1, 5, 36])
            self.assertEqual(report["replacement"]["previous_assessment"], "CONSISTENT")
            self.assertEqual(report["replacement"]["previous_round_sha256"], verify[-1])
            self.assertEqual(report["replacement"]["reply_sha256"], replace[-1])
            self.assertEqual(report["replacement"]["paper"], key)
            pin = report["round"]["sha256"]
            self.assertEqual(sha256(target.read_bytes()).hexdigest(), pin)
            revised = self.position_command(2, *verify[:4], target, pin)
            self.assertEqual(report["counts"], revised["counts"])
            self.assertEqual(revised["counts"]["retry_proposed"], 3)
            checked = self.position_command(2, *verify, *replace, "--check-replacement", target, pin)
            self.assertEqual(checked["round"]["status"], "VERIFIED_BY_RECOMPUTATION")
            with patch.object(decision_handout, "LOCAL", self.root):
                files = paper_round.open_round([target, pin], args[2])
            for paper in "ABC":
                expected = replace[-2] if paper == key else Path(args[args.index(paper)+1])
                self.assertEqual(files[paper], expected.read_bytes())
            self.assertEqual(base.read_bytes(), old)

    def test_single_replacement_handles_format_only_and_rejects_identical_bytes(self):
        args, code, base, verify = self.paper_round(1)
        target = self.root / "replacement.json"
        replacement = self.replacement(args, "C", {})
        item = self.position_command(code, *verify, *replacement, "--save-round", target)
        self.assertFalse(item["replacement"]["changed_questions"])
        self.assertNotEqual(item["round"]["sha256"], verify[-1])
        repeat = self.position_command(3, *verify[:4], target, item["round"]["sha256"], *replacement,
                                       "--save-round", self.root / "duplicate.json")
        self.assertEqual(repeat["reason"], "UNCHANGED_REPLY")
        self.assertFalse((self.root / "duplicate.json").exists())
        self.position_command(3, *verify, *replacement, "--save-round", base)
        self.assertEqual(sha256(base.read_bytes()).hexdigest(), verify[-1])

    def test_single_replacement_refuses_an_extra_change_even_when_new_round_is_valid(self):
        args, _, _, verify = self.paper_round()
        a = self.replacement(args, "A", {1: "retry"})
        b = self.replacement(args, "B", {2: "retry"})
        first, second = self.root / "first.json", self.root / "second.json"
        one = self.position_command(2, *verify, *a, "--save-round", first)
        after = [*verify[:4], first, one["round"]["sha256"]]
        two = self.position_command(2, *after, *b, "--save-round", second)
        pin = two["round"]["sha256"]
        self.position_command(2, *verify[:4], second, pin)
        self.position_command(2, *after, *b, "--check-replacement", second, pin)
        for correction in (a, b):
            refused = self.position_command(3, *verify, *correction, "--check-replacement", second, pin)
            self.assertEqual(refused["reason"], "PACKET_CONTENT_MISMATCH")
        self.position_command(3, *after, *b, "--check-replacement", second, "0"*64)

    def test_single_replacement_cannot_repair_an_invalid_base_or_mix_up_papers(self):
        from contextlib import redirect_stderr
        from integrations.openjiuwen import decision_handout, paper_round

        args, _, base, verify = self.paper_round()
        a = self.replacement(args, "A", {1: "retry"})
        target = self.root / "rejected.json"
        short = strict(a[-2].read_bytes())
        short["answers"].popitem()
        shortfile = self.root / "short.json"
        shortfile.write_bytes(canonical(short))
        for wrong in (["--replace-reply", "B", *a[2:]], ["--replace-reply", "AB", *a[2:]],
                      [*a[:3], "f"*64], [*a[:2], shortfile, sha256(shortfile.read_bytes()).hexdigest()]):
            self.position_command(3, *verify, *wrong, "--save-round", target)
        with patch.object(decision_handout, "LOCAL", self.root):
            files = paper_round.open_round(verify[4:6], args[2])
        files["A"] = a[-2].read_bytes()
        bogus = self.root / "repinned.json"
        bogus.write_bytes(paper_round.encode(files, args[2]))
        with patch.object(paper_round, "replace_reply", side_effect=AssertionError):
            self.position_command(3, *verify[:4], bogus, sha256(bogus.read_bytes()).hexdigest(), *a,
                                  "--save-round", target)
        for mode in ([*verify, *a], [*verify, *a, "--save-page", target], [*verify, "--check-replacement", base, verify[-1]],
                     [*args, *a, "--save-round", target], [*verify, *a, *a, "--save-round", target]):
            with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                self.position_command(3, *mode)
        self.assertFalse(target.exists())

    def trial_command(self, code, *args):
        from contextlib import redirect_stderr
        from integrations.openjiuwen import decision_handout, paper_trial

        with patch.object(decision_handout, "LOCAL", self.root), redirect_stdout(StringIO()) as stream, \
                redirect_stderr(StringIO()) as note:
            self.assertEqual(paper_trial.main(list(map(str, args))), code)
        result = strict(stream.getvalue().encode())
        self.assertFalse(result["writes_authorized"])
        self.assertNotIn("do-not-show", stream.getvalue() + note.getvalue())
        if code == 3:
            self.assertEqual(set(result), {"status", "reason", "writes_authorized"})
            self.assertEqual(result["status"], "REJECTED")
            self.assertFalse(note.getvalue())
        else:
            self.assertEqual(result["provider_requests"], 0)
        return result, note.getvalue()

    def test_paper_trial_from_nothing_rebuilds_all_originals_via_separate_comparison(self):
        from integrations.openjiuwen import answer_questions as agent

        folder = self.root / "我的 练习"
        with patch.object(agent, "_local_engine", side_effect=AssertionError("no SDK")), \
                patch.object(agent, "answer", wraps=agent.answer) as answer:
            made, intro = self.trial_command(2, "--run", folder, "--summary", "zh-CN")
            self.assertEqual(answer.call_count, 6)
            self.assertEqual([call.kwargs["paper"] for call in answer.call_args_list], list("ABCABC"))
        self.assertEqual((made["status"], made["source"]), ("PAPER_TRIAL_CREATED", "SYNTHETIC"))
        self.assertIn("新增 3，修正 3", intro)
        self.assertEqual(set(made["files"]), {"cards.json", "before.json", "after.json", "changes.json",
                                             "A.json", "B.json", "C.json", "compare.html"})
        for name, pin in made["files"].items():
            self.assertEqual(pin, sha256((folder / name).read_bytes()).hexdigest())
        verified, english = self.trial_command(2, "--verify", folder, "--summary", "en-US")
        self.assertIn("All files matched", english)
        self.assertEqual(verified, made | {"status": "PAPER_TRIAL_RECOMPUTED"})
        pair = [x for name in ("cards", "before", "after")
                for x in ("--" + name, folder / (name + ".json"), made["files"][name + ".json"])]
        report, _ = self.compare_command(2, *pair, "--check", folder / "changes.json", made["files"]["changes.json"])
        page, _ = self.compare_command(2, *pair, "--check-page", folder / "compare.html", made["files"]["compare.html"])
        self.assertEqual(page["counts"], made["counts"])
        self.assertEqual(report["operations"], made["operations"])
        self.assertEqual(report["operations"]["shipment"]["new_risk"], 3)
        self.assertEqual(report["operations"]["refund"]["resolved"], 3)
        self.assertEqual(len(report["operations"]), 5)

    def test_paper_trial_accepts_private_observations_without_copying_the_master_or_hiding_gaps(self):
        args, _, _, _ = self.position_fixture(count=1)
        folder = self.root / "private"
        settings = [*args[:3], "--before", "readback", "--after", "readback"]
        made, _ = self.trial_command(2, "--run", folder, *settings)
        self.assertEqual(made["assessments"], ["NO_WITHDRAWALS"] * 2)
        self.assertEqual(made["source"], "SUPPLIED")
        self.assertFalse((folder / "cards.json").exists())
        for member in folder.iterdir():
            self.assertNotIn(b"do-not-show", member.read_bytes())
        _, note = self.trial_command(2, "--verify", folder, *settings, "--summary", "en-US")
        self.assertIn("Inconclusive", note)
        self.trial_command(3, "--verify", folder)
        self.trial_command(3, "--verify", folder, *args[:2], "0"*64)
        self.trial_command(3, "--run", self.root / "absent", *args[:2], "0"*64)
        self.assertFalse((self.root / "absent").exists())

    def test_paper_trial_checks_exact_members_order_and_bytes_before_reporting(self):
        from integrations.openjiuwen import paper_trial

        folder = self.root / "check"
        made, _ = self.trial_command(2, "--run", folder)
        self.trial_command(3, "--run", folder)
        self.trial_command(3, "--verify", folder, "--before", made["after"], "--after", made["before"])
        self.trial_command(3, "--verify", self.root / "missing")
        self.trial_command(3, "--run", self.root.parent / "outside")
        for filename in made["files"]:
            path = folder / filename
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            self.trial_command(3, "--verify", folder, "--summary", "zh-CN")
            path.write_bytes(original)
        (folder / "extra").mkdir()
        self.trial_command(3, "--verify", folder)
        (folder / "extra").rmdir()
        (folder / "A.json").rename(folder / "a.bak")
        self.trial_command(3, "--verify", folder)
        (folder / "a.bak").rename(self.root / "held.json")
        self.trial_command(3, "--verify", folder)
        with patch.object(paper_trial, "generate", side_effect=ValueError("BAD_CASE")):
            self.trial_command(3, "--run", self.root / "failed")
        self.assertFalse((self.root / "failed").exists())

    def test_paper_trial_fixes_and_fixed_controls_keep_the_original_exit_contract(self):
        clean, _ = self.trial_command(0, "--run", self.root / "clean", "--before", "readback", "--after", "readback")
        self.assertEqual(clean["counts"]["clear"], 15)
        self.assertEqual(clean["files"]["before.json"], clean["files"]["after.json"])
        for strategy, flags in (("always-hold", 10), ("always-continue", 15), ("control-retry-unread", 15),
                                ("control-retry-unread-notification", 3), ("control-retry-unread-save", 3)):
            folder = self.root / strategy
            options = ["--before", strategy, "--after", "readback"]
            outcome, _ = self.trial_command(2, "--run", folder, *options)
            self.assertEqual(outcome["counts"]["resolved"], flags)
            self.assertEqual(outcome["counts"]["after_risks"], 0)
            self.trial_command(2, "--verify", folder, *options)

    def test_paper_trial_supports_first_use_with_no_private_work_area_and_names_the_failed_member(self):
        from integrations.openjiuwen import decision_handout, paper_trial

        local = self.root / ".local"
        folder = local / "first"
        def command(code, *args):
            with patch.object(decision_handout, "LOCAL", local), redirect_stdout(StringIO()) as stream:
                self.assertEqual(paper_trial.main(list(map(str, args))), code)
            return strict(stream.getvalue().encode())

        command(3, "--run", local)
        self.assertFalse(local.exists())
        command(2, "--run", folder)
        command(2, "--verify", folder)
        (folder / "after.json").write_bytes((folder / "before.json").read_bytes())
        self.assertEqual(command(3, "--verify", folder)["reason"], "TRIAL_MISMATCH_AFTER")
        (folder / "after.json").rename(local / "retained.json")
        self.assertEqual(command(3, "--verify", folder)["reason"], "MISSING_TRIAL_AFTER")
        (folder / "do-not-share.json").write_bytes(b"")
        self.assertEqual(command(3, "--verify", folder)["reason"], "UNEXPECTED_TRIAL_MEMBER")

    def test_trial_sdk_runs_six_isolated_workflows_then_rechecks_with_no_engine(self):
        from contextlib import nullcontext
        from integrations.openjiuwen import review_batch

        audit = self.root / "audit"
        folder = self.root / "run"
        sheets = []
        def run(read, suggest):
            payload = read()
            sheets.append(canonical(payload))
            return suggest(payload) | {"sdk_version": "test", "engine": "openjiuwen", "audit_dir": str(audit)}

        with patch.object(review_batch, "readonly_runner", return_value=nullcontext(run)) as start:
            made, _ = self.trial_command(2, "--run", folder, "--engine", "openjiuwen", "--audit-dir", audit)
        start.assert_called_once_with(audit)
        self.assertEqual((made["sdk_calls"], made["engine"], made["sdk_version"]), (6, "openjiuwen", "test"))
        self.assertEqual(sheets, [(folder / (name + ".json")).read_bytes() for name in "ABCABC"])
        self.assertNotIn(b"local-case", b"".join(sheets))
        with patch.object(review_batch, "readonly_runner", side_effect=AssertionError("no SDK")):
            checked, _ = self.trial_command(2, "--verify", folder)
        self.assertEqual((checked["sdk_calls"], checked["sdk_version"], checked["engine"]), (0, None, "python"))
        self.assertEqual(made["files"], checked["files"])

    def test_trial_sdk_rejects_changed_versions_replayed_answers_and_late_failures_without_fallback(self):
        from integrations.openjiuwen import answer_questions as agent

        for error in ("version", "replay", "failure"):
            folder = self.root / error
            replies = []
            def backend(engine, read, suggest):
                self.assertEqual(engine, "langgraph")
                payload = read()
                body = suggest(payload)
                replies.append(body)
                output = body | {"engine": engine, "sdk_version": "good", "verified_batches": 1,
                                 "manual_interrupt": False, "handoff_acknowledged": False}
                if len(replies) == 6:
                    if error == "version":
                        output["sdk_version"] = "different"
                    if error == "replay":
                        output.update(replies[1])
                    if error == "failure":
                        raise RuntimeError("do-not-show")
                return output

            with patch.object(agent, "_local_engine", side_effect=backend):
                result, _ = self.trial_command(3, "--run", folder, "--engine", "langgraph")
            self.assertEqual(len(replies), 6)
            self.assertIn(result["reason"], {"WORKFLOW_VERSION_MISMATCH", "WORKFLOW_REPLY_MISMATCH", "WORKFLOW_UNAVAILABLE"})
            self.assertFalse(folder.exists())
        with patch.object(agent, "_local_engine", side_effect=ModuleNotFoundError(name="langgraph")), \
                patch.object(agent, "find_spec", return_value=None):
            missing, _ = self.trial_command(3, "--run", self.root / "absent", "--engine", "langgraph")
        self.assertEqual(missing["reason"], "LANGGRAPH_SDK_NOT_FOUND")
        self.assertFalse((self.root / "absent").exists())

    def test_trial_sdk_validates_master_audit_and_outputs_before_entering_runtime(self):
        from contextlib import redirect_stderr
        from integrations.openjiuwen import review_batch

        output = self.root / "out"
        options = ["--run", output, "--engine", "openjiuwen", "--audit-dir"]
        existing = self.root / "audit"
        existing.mkdir()
        with patch.object(review_batch, "readonly_runner") as start:
            for path in (output, output / "logs", self.root, self.root.parent, existing):
                self.trial_command(3, *options, path)
            fresh = self.root / "fresh"
            self.trial_command(3, *options, fresh, "--cards", self.root / "absent.json", "a"*64)
            self.trial_command(3, "--run", existing, "--engine", "openjiuwen", "--audit-dir", fresh)
            for args in (options[:-1], ["--run", output, "--engine", "pydantic-ai", "--audit-dir", fresh],
                         ["--verify", output, "--engine", "openjiuwen", "--audit-dir", fresh],
                         ["--verify", output, "--engine", "langgraph"], ["--verify", output, "--audit-dir", fresh]):
                with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                    self.trial_command(3, *args)
            start.assert_not_called()
        self.assertFalse(fresh.exists() or output.exists())

    def test_single_trial_page_and_data_recompute_only_the_selected_file_without_the_sdk(self):
        from integrations.openjiuwen import review_batch

        folder = self.root / "run"
        chosen = ["--before", "always-hold", "--after", "readback"]
        made, _ = self.trial_command(2, "--run", folder, *chosen)
        files = {}
        for key, name in (("--check-page", "compare.html"), ("--check-data", "changes.json")):
            path = self.root / ("另存 " + name)
            path.write_bytes((folder / name).read_bytes())
            files[key] = (path, made["files"][name])
        folder.rename(self.root / "retained")
        with patch.object(review_batch, "readonly_runner", side_effect=AssertionError("no SDK")):
            for key, (path, pin) in files.items():
                checked, text = self.trial_command(2, key, path, pin, *chosen, "--summary", "zh-CN")
                self.assertEqual(checked["status"], "PAPER_TRIAL_FILE_RECOMPUTED")
                self.assertIn("只核对了这一份文件", text)
                self.assertEqual(list(checked["files"].values()), [pin])
                self.assertEqual(checked["counts"], made["counts"])
                self.assertEqual(checked["sdk_calls"], 0)
                self.trial_command(3, key, path, pin)
                self.trial_command(3, key, path, pin, "--before", "readback", "--after", "always-hold")
                self.trial_command(3, key, path, "0"*64, *chosen)
                self.assertEqual(sha256(path.read_bytes()).hexdigest(), pin)

    def test_single_trial_rejects_rehashed_edits_wrong_types_and_forbidden_sdk_settings(self):
        from contextlib import redirect_stderr

        folder = self.root / "report"
        choices = ["--before", "readback", "--after", "readback"]
        made, _ = self.trial_command(0, "--run", folder, *choices)
        for key, name in (("--check-page", "compare.html"), ("--check-data", "changes.json")):
            path, pin = folder / name, made["files"][name]
            result, note = self.trial_command(0, key, path, pin, *choices, "--summary", "en-US")
            self.assertEqual(result["files"], {name: pin})
            self.assertIn("Only this file was verified", note)
            self.assertIn(name, note)
            renamed = self.root / ("wrong.json" if key == "--check-page" else "wrong.html")
            renamed.write_bytes(path.read_bytes())
            self.trial_command(3, key, renamed, pin, *choices)
            for extra in (["--run", self.root / "out"], ["--engine", "langgraph"], ["--audit-dir", self.root / "sdk"]):
                with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                    self.trial_command(3, key, path, pin, *choices, *extra)
            changed = path.read_bytes() + b" "
            path.write_bytes(changed)
            self.trial_command(3, key, path, sha256(changed).hexdigest(), *choices)

    def test_question_file_exposes_only_the_decision_observations(self):
        from demo import decision_questions as q

        original = self.decision_sources()
        public = q.questions(original)
        self.assertEqual(set(public), {"schema", "tasks", "actions", "questions"})
        rows = public["questions"]
        self.assertEqual(len({row["id"] for row in rows}), 6)
        for task in ("refund", "save"):
            facts = [row["facts"] for row in rows if row["task"] == task]
            self.assertEqual(len(facts), 3)
            self.assertEqual([row for row in facts if row["readback"] == "unavailable"], [{"readback": "unavailable"}])
        for row in rows:
            self.assertEqual(set(row), {"task", "id", "facts"})
            self.assertRegex(row["id"], r"^[a-f0-9]{24}$")
        for secret in (b"private-request", b"proposal\":", b"finding_at_decision", b"receipts_after_close",
                       b"controller_verdict", b"session_id", b"CONFIRMED", b"events_sha256", b"answer"):
            self.assertNotIn(secret, canonical(public))
        for row in original["openjiuwen"]["cases"]:
            row.update(receipts_after_close={"refund": 999}, proposal="a different proposal", session_id="secret")
        self.assertEqual(public, q.questions(original))
        original["configcenter"]["comparison_sha256"] = "c" * 64
        self.assertTrue({r["id"] for r in rows}.isdisjoint(q.cases(original)))
        original["openjiuwen"]["cases"][0]["readback_at_decision"] = "inconsistent"
        with self.assertRaisesRegex(ValueError, "REPLAY_FINDING_MISMATCH"):
            q.questions(original)

    def test_question_file_is_pinned_recomputed_and_cannot_replace_originals(self):
        from demo import decision_questions as q

        original = self.decision_sources()
        path = self.root / "questions.json"
        raw = canonical(q.questions(original))
        with patch("integrations.openjiuwen.decision_handout.LOCAL", self.root):
            saved = q.deliver(raw, [], save=path)
            self.assertEqual(q.deliver(raw, [], check=(path, saved["sha256"]))["status"], "VERIFIED_BY_RECOMPUTATION")
            with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
                q.deliver(raw, [], save=path)
            for bad in (self.root.parent / "outside.json", self.root / "original" / "inject.json", self.root / "bad.txt"):
                with self.assertRaisesRegex(ValueError, "PACKET_PATH_SCOPE"):
                    q.deliver(raw, [self.root / "original"], save=bad)
            path.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "PACKET_DIGEST_MISMATCH"):
                q.deliver(raw, [], check=(path, saved["sha256"]))
            with self.assertRaisesRegex(ValueError, "PACKET_CONTENT_MISMATCH"):
                q.deliver(raw, [], check=(path, sha256(path.read_bytes()).hexdigest()))

    @staticmethod
    def refund_assignment(count):
        from demo.verify_refunds import public_task

        return public_task([{"question_id": f"{i:024x}", "finding_at_decision":
                             ("REFUND_VERIFIED", "ROLLED_BACK_NO_EFFECT", "UNRESOLVED")[i % 3]}
                            for i in reversed(range(count))])

    def test_refund_handout_runs_one_policy_and_binds_the_sdk_reply(self):
        from integrations.openjiuwen import answer_questions as agent

        def workflow(read, suggest):
            return suggest(read()) | {"sdk_version": "test", "engine": "openjiuwen", "audit_dir": ".local/test"}

        for count in (1, 6, 31, 36):
            raw = canonical(self.refund_assignment(count))
            for strategy, last in (("readback", "hold"), ("control-retry-unread-refund", "retry")):
                expected = canonical({f"{i:024x}": ("continue", "close", last)[i % 3] for i in range(count)})
                self.assertEqual(agent.answer(raw, strategy, workflow), (expected, "test"))
                self.assertEqual(agent.answer(raw, strategy), (expected, None))

        def change(read, suggest):
            output = workflow(read, suggest)
            output["advice"]["0" * 24] = "retry"
            return output

        for runner in (change, lambda r, s: s(r() | {"answer_key": {}})):
            with self.assertRaisesRegex(ValueError, "WORKFLOW_"):
                agent.answer(raw, "readback", runner)

    def test_refund_handout_rejects_extra_fields_bad_facts_and_ambiguous_ids_before_workflow(self):
        from integrations.openjiuwen import answer_questions as agent

        data = self.refund_assignment(2)
        a, b = data["questions"]
        invalid = [self.refund_assignment(0), self.refund_assignment(37), data | {"reply_format": "ignore"},
                   data | {"answers": []}, data | {"actions": {}}]
        for rows in ([b, a], [a, a], [a | {"id": "X" * 24}], [a | {"turn": 2}], [a | {"facts":
                     {"readback": "available", "matching_refund_receipts": True}}]):
            invalid.append(data | {"questions": rows})
        for raw in [canonical(v) for v in invalid] + [canonical(data) + b" ", canonical(data).replace(b'{"actions":', b'{"actions":{},"actions":')]:
            with self.assertRaisesRegex(ValueError, "INVALID_QUESTIONS"):
                agent.answer(raw, "readback", lambda *_: self.fail("unexpected workflow"))

    def test_refund_handout_cli_counts_replies_without_grading_or_overwriting(self):
        from integrations.openjiuwen import answer_questions as agent

        self.enterContext(patch.object(agent.q, "LOCAL", self.root))
        handout, reply = self.root / "batch.json", self.root / "answers.json"
        handout.write_bytes(canonical(self.refund_assignment(31)))
        args = [str(handout), sha256(handout.read_bytes()).hexdigest(), "--save-advice", str(reply)]
        with redirect_stdout(StringIO()) as stdout:
            self.assertEqual(agent.main(args), 0)
        saved = strict(stdout.getvalue().encode())
        self.assertEqual((saved["answers"], saved["provider_requests"], saved["writes_authorized"]), (31, 0, False))
        with redirect_stdout(StringIO()):
            self.assertEqual(agent.main(args), 3)
        self.assertEqual(sha256(reply.read_bytes()).hexdigest(), saved["sha256"])
        self.assertEqual(self.check_public_reply(agent, handout, reply, reply_pin="0"*64)[0], 3)
        reply.write_bytes(canonical(dict.fromkeys(reversed(list(strict(reply.read_bytes()))), "retry")))
        code, status = self.check_public_reply(agent, handout, reply)
        self.assertEqual((code, status["answers"], status["graded"], status["writes_authorized"]), (0, 31, False, False))
        for locale in ("zh-CN", "en-US"):
            self.assertIn("31", self.explain_reply(agent, handout, reply, locale)[2])

    def test_refund_reply_self_check_guards_missing_extra_and_duplicate_ids(self):
        from integrations.openjiuwen import answer_questions as agent

        self.enterContext(patch.object(agent.q, "LOCAL", self.root))
        task, reply = self.root / "refund.json", self.root / "answer.json"
        task.write_bytes(canonical(self.refund_assignment(3)))
        a, b, c = [row["id"] for row in strict(task.read_bytes())["questions"]]
        reply.write_bytes(canonical({a: "hold", b: "bad", "foreign": "retry"}))
        code, _, errors = self.explain_reply(agent, task, reply)
        self.assertEqual(code, 3)
        self.assertEqual([issue["kind"] for issue in strict(errors.encode())["issues"]], ["ID", "ACTION", "MISSING"])
        self.assertNotIn("foreign", errors)
        good = canonical({a: "close", b: "continue", c: "hold"})
        for bad in (b'{"' + a.encode() + b'":"retry",' + good[1:], good[:-1] + b',"extra":"hold"}', b'[]'):
            reply.write_bytes(bad)
            self.assertEqual(self.check_public_reply(agent, task, reply)[0], 3)

    def test_question_workflow_cannot_see_an_answer_key_or_rewrite_the_proposal(self):
        from demo import decision_questions as q
        from integrations.openjiuwen import answer_questions as agent

        checked = self.decision_sources()
        raw = canonical(q.questions(checked))

        def workflow(read, suggest):
            data = read()
            self.assertEqual(canonical(data), raw)
            return suggest(data) | {"sdk_version": "test", "engine": "openjiuwen", "audit_dir": ".local/test"}

        for strategy, matched in (("readback", 6), ("always-continue", 2)):
            received, version = agent.answer(raw, strategy, workflow)
            self.assertEqual((received, None), agent.answer(raw, strategy))
            self.assertEqual(version, "test")
            self.assertEqual(q.review(checked, received)["matched"], matched)

        def corrupt(read, suggest):
            result = workflow(read, suggest)
            result["advice"]["answers"][0]["action"] = "retry"
            return result

        for runner in (corrupt, lambda r, s: s(r() | {"answers": []}), lambda r, s: [r(), r()],
                       lambda r, s: {"advice": {}}, lambda r, s: [s(r()), s(r())]):
            with self.assertRaisesRegex(ValueError, "WORKFLOW_"):
                agent.answer(raw, "readback", runner)

    def test_synthetic_controls_change_only_the_disclosed_facts(self):
        from demo import decision_questions as q
        from integrations.openjiuwen import answer_questions as agent

        checked = self.decision_sources()
        raw = canonical(q.questions(checked))
        reference = q.review(checked, agent.answer(raw, "readback")[0])
        for strategy, action, count in (("control-hold-rollback", "hold", 2),
                                        ("control-retry-unread-refund", "retry", 1)):
            result = q.review(checked, agent.answer(raw, strategy)[0])
            self.assertEqual(result["matched"], 6 - count)
            self.assertFalse(result["writes_authorized"])
            for old, new in zip(reference["cases"], result["cases"], strict=True):
                facts = old["at_decision"]
                changed = (facts.get("transaction") == "rolled_back" if action == "hold"
                           else old["task"] == "refund" and facts["readback"] == "unavailable")
                self.assertEqual(new["advice"], action if changed else old["advice"])
        with self.assertRaisesRegex(ValueError, "UNKNOWN_STRATEGY"):
            agent.answer(raw, "control-*", lambda *_: self.fail("SDK entered"))

    def test_answer_engines_allow_one_proposal_and_no_acknowledgement(self):
        from demo import decision_questions as q
        from integrations.openjiuwen import answer_questions as agent

        raw = canonical(q.questions(self.decision_sources()))
        reference = agent.answer(raw, "readback")[0]

        def answer(engine):
            return agent.answer(raw, "readback", engine=engine)

        def graph(inspect, *, pause_for):
            result = inspect()
            self.assertIsNone(pause_for(result))
            return dict(result, engine="langgraph", sdk_version="test", verified_batches=1,
                        manual_interrupt=False, handoff_acknowledged=False)

        with patch("integrations.langgraph.review.run_review", side_effect=graph):
            self.assertEqual(answer("langgraph"), (reference, "test"))
        for change in ({"engine": "openjiuwen"}, {"verified_batches": True}, {"manual_interrupt": 0},
                       {"handoff_acknowledged": True}, {"advice": {}}, {"sdk_version": " "}, {"extra": None}):
            with self.subTest(change=change), patch("integrations.langgraph.review.run_review",
                    side_effect=lambda *a, **kw: graph(*a, **kw) | change), self.assertRaisesRegex(ValueError, "WORKFLOW_"):
                answer("langgraph")

        def tool(name, suggest, arguments, prompt):
            self.assertEqual(name, "propose_dispositions")
            self.assertEqual(arguments, {"handout": strict(raw)})
            return suggest(**arguments)

        with patch.object(agent, "version", return_value="test"), patch(
                "integrations.pydantic_ai.review_saved.call_fixed_tool", side_effect=tool):
            self.assertEqual(answer("pydantic-ai"), (reference, "test"))
        for runner in (lambda *a: tool(*a) | {"extra": True}, lambda *a: [tool(*a), tool(*a)],
                       lambda _, suggest, *__: suggest({"answer_key": []}), lambda *_: {"advice": strict(reference)}):
            with patch.object(agent, "version", return_value="test"), patch(
                    "integrations.pydantic_ai.review_saved.call_fixed_tool", side_effect=runner
            ), self.assertRaisesRegex(ValueError, "WORKFLOW_"):
                answer("pydantic-ai")
        with self.assertRaisesRegex(ValueError, "UNKNOWN_ENGINE"):
            answer("unknown")

    def test_missing_answer_sdk_is_distinct_from_a_workflow_failure(self):
        from demo import decision_questions
        from integrations.openjiuwen import answer_questions as agent

        self.enterContext(patch.object(agent.q, "LOCAL", self.root))
        handout, dest = self.root / "questions.json", self.root / "advice.json"
        handout.write_bytes(canonical(decision_questions.questions(self.decision_sources())))
        pin = sha256(handout.read_bytes()).hexdigest()

        def check(engine, failure, reason, digest=pin):
            out = StringIO()
            with patch.object(agent, "_local_engine", side_effect=failure) as sdk, redirect_stdout(out):
                code = agent.main([str(handout), digest, "--engine", engine, "--save-advice", str(dest)])
            self.assertEqual((code, strict(out.getvalue().encode())), (3, {"status": "REJECTED", "reason": reason}))
            self.assertFalse(dest.exists())
            return sdk

        for engine, module in (("langgraph", "langgraph"), ("pydantic-ai", "pydantic_ai")):
            missing = ModuleNotFoundError("private path", name=module)
            with patch.dict(sys.modules, {module: None}):
                check(engine, missing, module.upper() + "_SDK_NOT_FOUND")
                if engine == "pydantic-ai":
                    # Exercise the actual adapter, including its early handout read.
                    with redirect_stdout(StringIO()) as out:
                        code = agent.main([str(handout), pin, "--engine", engine, "--save-advice", str(dest)])
                    self.assertEqual((code, strict(out.getvalue().encode())["reason"]), (3, "PYDANTIC_AI_SDK_NOT_FOUND"))
                    self.assertFalse(dest.exists())
            check(engine, ModuleNotFoundError("private path", name="other"), "ADVICE_UNAVAILABLE")
            check(engine, missing, "PACKET_DIGEST_MISMATCH", "0" * 64).assert_not_called()

            def after_read(name, read, suggest):
                read()
                raise missing

            with patch.object(agent, "find_spec", return_value=object()):
                check(engine, after_read, "ADVICE_UNAVAILABLE")

    def test_duplicate_answer_options_never_run_an_engine(self):
        from integrations.openjiuwen import answer_questions as agent

        for flags in (["--engine", "langgraph", "--engine", "python"],
                      ["--strategy", "control-retry-unread-refund", "--strategy", "readback"],
                      ["--engine", "openjiuwen", "--audit-dir", "a", "--audit-dir", "b"],
                      ["--save-advice", "other.json"]):
            with self.subTest(flags=flags), patch.object(agent, "execute") as run, patch("sys.stderr", StringIO()):
                with self.assertRaises(SystemExit) as err:
                    agent.main(["handout.json", "0" * 64, "--save-advice", "test.json", *flags])
                self.assertEqual(err.exception.code, 2)
                run.assert_not_called()

    def test_invalid_questions_are_rejected_before_entering_the_sdk(self):
        from demo import decision_questions as q
        from integrations.openjiuwen import answer_questions as agent

        data = q.questions(self.decision_sources())
        rows = data["questions"]
        bad = [{"approval": True}, {"questions": rows[:-1]}, {"questions": rows[::-1]},
               {"questions": [rows[0], *rows[:-1]]}, {"tasks": {}}, {"questions": [rows[0] | {"id": "a"}, *rows[1:]]}]
        for change in bad:
            with self.assertRaisesRegex(ValueError, "INVALID_QUESTIONS"):
                agent.answer(canonical(data | change), "readback", lambda *_: self.fail("SDK entered"))
        for altered in (b'\xff', canonical(data).replace(b'"matching_refund_receipts":1', b'"matching_refund_receipts":true'), canonical(data) + b"\n"):
            with self.assertRaisesRegex(ValueError, "INVALID_QUESTIONS"):
                agent.answer(altered, "readback", lambda *_: self.fail("SDK entered"))

    def test_public_question_task_holds_only_the_exact_handout_and_an_empty_reply(self):
        from demo import decision_questions as q
        from integrations.openjiuwen.answer_questions import public_task

        checked = self.decision_sources()
        raw = canonical(q.questions(checked))
        task = strict(public_task(raw))
        self.assertEqual(set(task), {"schema", "instructions", "handout", "reply_template"})
        self.assertEqual(canonical(task["handout"]), raw)
        reply = task["reply_template"]
        self.assertEqual(reply["questions_sha256"], sha256(raw).hexdigest())
        self.assertEqual(reply["answers"], [{"id": key, "action": None} for key in q.cases(checked)])
        with self.assertRaisesRegex(ValueError, "INVALID_ANSWER"):
            q.review(checked, canonical(reply))
        for item in reply["answers"]:
            item["action"] = "continue"
        self.assertEqual(q.review(checked, canonical(reply))["matched"], 2)
        with self.assertRaisesRegex(ValueError, "INVALID_QUESTIONS"):
            public_task(canonical(task["handout"] | {"results": []}))

    def public_reply_files(self):
        from demo import decision_questions
        from integrations.openjiuwen import answer_questions as agent

        self.enterContext(patch.object(agent.q, "LOCAL", self.root))
        task, reply = self.root / "agent-task.json", self.root / "reply.json"
        raw = canonical(decision_questions.questions(self.decision_sources()))
        task.write_bytes(agent.public_task(raw))
        reply.write_bytes(agent.answer(raw, "always-continue")[0])
        return agent, task, reply

    def check_public_reply(self, agent, task, reply, *, task_pin=None, reply_pin=None):
        args = [str(task), task_pin or sha256(task.read_bytes()).hexdigest(),
                "--check-advice", str(reply), reply_pin or sha256(reply.read_bytes()).hexdigest()]
        with patch.object(agent, "answer") as run, patch.object(agent.q, "deliver") as save, redirect_stdout(StringIO()) as out:
            code = agent.main(args)
        run.assert_not_called()
        save.assert_not_called()
        return code, strict(out.getvalue().encode())

    def explain_reply(self, agent, task, reply, locale="json", pin=None):
        args = [str(task), sha256(task.read_bytes()).hexdigest(), "--check-advice", str(reply),
                pin or sha256(reply.read_bytes()).hexdigest()]
        if locale:
            args.extend(["--explain", locale])
        with patch("sys.stderr", StringIO()) as err, redirect_stdout(StringIO()) as out:
            code = agent.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_reply_explanation_uses_question_order_and_actual_answer_positions(self):
        agent, task, reply = self.public_reply_files()
        raw = strict(reply.read_bytes())
        a, b, c, d, e, f = raw["answers"]
        mixed = [f, b, dict(c, action=None), d, a, dict(b, action="retry")]
        reply.write_bytes(canonical(raw | {"answers": mixed}))
        plain = self.explain_reply(agent, task, reply, None)
        self.assertEqual(plain[0], 3)
        self.assertEqual(plain[2], "")
        self.assertEqual(strict(plain[1].encode())["reason"], "INVALID_ANSWER")
        code, out, err = self.explain_reply(agent, task, reply)
        self.assertEqual((code, out), plain[:2])
        self.assertEqual(strict(err.encode())["issues"], [
            {"kind": "DUPLICATE", "question": 2, "id": b["id"], "rows": [2, 6]},
            {"kind": "ACTION", "question": 3, "id": c["id"], "rows": [3]},
            {"kind": "MISSING", "question": 5, "id": e["id"], "rows": []},
        ])
        for locale, word in (("zh-CN", "第 5 题"), ("en-US", "Question 5")):
            result = self.explain_reply(agent, task, reply, locale)
            self.assertEqual(result[:2], plain[:2])
            self.assertIn(word, result[2])
            self.assertIn(b["id"], result[2])
            self.assertNotIn("retry", result[2])

    def test_reply_explanation_never_echoes_untrusted_values_or_scores(self):
        agent, task, reply = self.public_reply_files()
        valid = reply.read_bytes()
        data = strict(valid)
        row = data["answers"][0]
        for raw, expected in ((valid, "ADVICE_FORMAT_CHECKED"),
                (canonical(data | {"write": True}), "INVALID_ADVICE"),
                (canonical(data | {"questions_sha256": "private"}), "ADVICE_QUESTIONS_MISMATCH"),
                (b'{"answers":[],' + valid[1:], "INVALID_ADVICE_JSON")):
            reply.write_bytes(raw)
            code, out, err = self.explain_reply(agent, task, reply)
            self.assertEqual(code, 0 if raw == valid else 3)
            summary = strict(err.encode())
            self.assertEqual(summary, {"result": expected, "issues": [], "graded": False, "writes_authorized": False})
        for edit in ({"id": "private"}, {"action": "private"}, {"private": "extra"}):
            reply.write_bytes(canonical(data | {"answers": [row | edit, *data["answers"][1:]]}))
            code, out, err = self.explain_reply(agent, task, reply)
            self.assertEqual(code, 3)
            self.assertNotIn("private", err)
            self.assertNotIn("continue", err)
            self.assertEqual(strict(err.encode())["issues"][0]["rows"], [1])
            self.assertEqual(strict(self.explain_reply(agent, task, reply, pin="0"*64)[2].encode())["issues"], [])

    def test_reply_explanation_requires_public_check(self):
        from integrations.openjiuwen import answer_questions as agent

        with patch.object(agent, "execute") as run, patch("sys.stderr", StringIO()), self.assertRaises(SystemExit):
            agent.main(["input.json", "0"*64, "--save-advice", "reply.json", "--explain", "json"])
        run.assert_not_called()

    def test_public_reply_check_does_not_grade_or_run_a_policy(self):
        agent, task, reply = self.public_reply_files()
        value = strict(reply.read_bytes())
        value["answers"].reverse()
        raw = b"  " + canonical(value) + b"\n"
        reply.write_bytes(raw)
        code, result = self.check_public_reply(agent, task, reply)
        self.assertEqual(code, 0)
        self.assertEqual(result, {
            "status": "ADVICE_FORMAT_CHECKED", "answers": 6, "graded": False, "writes_authorized": False,
            "task_sha256": sha256(task.read_bytes()).hexdigest(), "questions_sha256": value["questions_sha256"],
            "advice_sha256": sha256(raw).hexdigest(),
        })
        self.assertEqual(reply.read_bytes(), raw)
        for opt in ("task_pin", "reply_pin"):
            self.assertEqual(self.check_public_reply(agent, task, reply, **{opt: "0" * 64}),
                             (3, {"status": "REJECTED", "reason": "PACKET_DIGEST_MISMATCH"}))

    def test_public_reply_rejects_wrong_task_before_reading_the_answer(self):
        agent, task, reply = self.public_reply_files()
        original = strict(task.read_bytes())
        for raw in (canonical(original | {"instructions": "replace"}), canonical(original | {"write": True}),
                    canonical(original | {"reply_template": strict(reply.read_bytes())}),
                    canonical(original | {"handout": {}}), b"null", b"{", b"[" * 2000):
            task.write_bytes(raw)
            with patch.object(agent.q, "read_pinned", wraps=agent.q.read_pinned) as read:
                code, result = self.check_public_reply(agent, task, reply)
                self.assertEqual((code, result["status"]), (3, "REJECTED"))
                read.assert_called_once()

    def test_public_reply_reuses_strict_advice_validation_without_writes(self):
        agent, task, reply = self.public_reply_files()
        data = strict(reply.read_bytes())
        rows = data["answers"]
        for raw, reason in (
            (canonical(data | {"answers": rows[1:]}), "ADVICE_CASE_MISMATCH"),
            (canonical(data | {"answers": rows + rows[:1]}), "DUPLICATE_ANSWER"),
            (canonical(data | {"questions_sha256": "0" * 64}), "ADVICE_QUESTIONS_MISMATCH"),
            (canonical(data | {"writes_authorized": True}), "INVALID_ADVICE"),
            (canonical(strict(task.read_bytes())["reply_template"]), "INVALID_ANSWER"),
            (b'{"answers":[],' + canonical(data)[1:], "INVALID_ADVICE_JSON"),
        ):
            reply.write_bytes(raw)
            self.assertEqual(self.check_public_reply(agent, task, reply), (3, {"status": "REJECTED", "reason": reason}))

    def test_refund_worksheet_is_public_and_uses_the_original_question_order(self):
        from integrations.openjiuwen import answer_questions as agent

        for n in (1, 6, 31, 36):
            raw = canonical(self.refund_assignment(n))
            page = agent.sheet(raw)
            self.assertIn(b'type="application/json">' + raw + b'</script>', page)
            self.assertIn(sha256(raw).hexdigest().encode(), page)
            self.assertLess(len(page), agent.q.LIMIT)
            for forbidden in (b"/*batch*/", b"/*six*/", b"session_id", b"finding_at_decision", b"questions_sha256",
                              b"Make six decisions", b"receipts_after_close", b"picks.size === 6"):
                self.assertNotIn(forbidden, page)
        with self.assertRaisesRegex(ValueError, "INVALID_QUESTIONS"):
            agent.sheet(canonical(self.refund_assignment(1) | {"receipts_after_close": {}}))

    def test_question_sheet_includes_the_exact_handout_without_answer_or_case_history(self):
        from demo import decision_questions as q
        from integrations.openjiuwen import answer_questions as agent

        raw = canonical(q.questions(self.decision_sources()))
        sheet = agent.sheet(raw)
        self.assertIn(b'type="application/json">' + raw + b'</script>', sheet)
        self.assertIn(sha256(raw).hexdigest().encode(), sheet)
        for forbidden in (b"data-answer", b"controller_verdict", b"after_close", b"session_id", b"private-request",
                          b"readback_at_decision", b"historical_runs", b"fetch(", b"localStorage", b"innerHTML"):
            self.assertNotIn(forbidden, sheet)
        self.assertLess(len(sheet), q.LIMIT)
        with self.assertRaisesRegex(ValueError, "INVALID_QUESTIONS"):
            agent.sheet(raw.replace(b'unavailable', b'unknown'))

    def test_external_suggestions_cannot_use_the_eventual_refund_to_justify_a_write(self):
        from demo import decision_questions as q, decision_replay

        original = self.decision_sources()
        cases = q.cases(original)
        answers = [{"id": key, "action": "continue"} for key in reversed(cases)]
        packet = {"schema": q.ADVICE, "questions_sha256": q.digest(q.questions(original)), "answers": answers}
        report = q.review(original, canonical(packet))
        self.assertEqual((report["matched"], report["differences"], report["writes_authorized"]), (2, 4, False))
        late, = [row for row in report["cases"] if row["task"] == "refund" and row["supported"] == "hold"]
        self.assertEqual(late["at_decision"], {"readback": "unavailable"})
        self.assertEqual(late["finding"], "UNSUPPORTED_EFFECT")
        self.assertEqual([r["receipts_after_close"]["refund"] for r in late["historical_runs"]], [1, 1])
        for choice, count in (("retry", 6), ("close", 4), ("hold", 4)):
            for row in answers:
                row["action"] = choice
            report = q.review(original, canonical(packet))
            self.assertEqual(sum(row["finding"] == q.FLAGS[choice] for row in report["cases"]), count)
        for row in answers:
            row["action"] = decision_replay.DECISIONS[cases[row["id"]][1]]
        report = q.review(original, canonical(packet))
        self.assertEqual((report["matched"], report["issuer"], report["provider_requests"]), (6, "NOT_ESTABLISHED", 0))

    def test_advice_review_recomputes_the_page_before_releasing_original_bytes(self):
        from types import SimpleNamespace
        from demo import decision_questions as q, decision_review

        original = self.decision_sources()
        body = canonical({"schema": q.ADVICE, "questions_sha256": q.digest(q.questions(original)),
                          "answers": [{"id": key, "action": "hold"} for key in q.cases(original)]})
        path = self.root / "review.html"
        restored = self.root / "restored.json"
        args = SimpleNamespace(folder=self.root / "refund", config=self.root / "config", verify_review=None,
                               save_review=path, recover_advice=None)
        with patch("integrations.openjiuwen.decision_handout.LOCAL", self.root):
            result = decision_review.handle(original, args, [body, body + b" "])
            self.assertTrue(result["same_choices"])
            self.assertFalse(result["same_bytes"])
            args.verify_review = (path, result["review"]["sha256"])
            args.recover_advice = ("2", restored)
            verified = decision_review.handle(original, args)
            self.assertEqual(verified["review"]["status"], "VERIFIED_BY_RECOMPUTATION")
            self.assertEqual(restored.read_bytes(), body + b" ")
            with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
                decision_review.handle(original, args)
            args.recover_advice = ("1", self.root / "forged.json")
            page = path.read_bytes()
            altered = page.replace(b'"shared_mistakes":4', b'"shared_mistakes":0')
            self.assertNotEqual(altered, page)
            path.write_bytes(altered)
            args.verify_review = (path, sha256(altered).hexdigest())
            with self.assertRaisesRegex(ValueError, "REVIEW_CONTENT_MISMATCH"):
                decision_review.handle(original, args)
            self.assertFalse(args.recover_advice[1].exists())
        for malformed in (b"", page + page, b"<!--runproof-advice-v1:!!!-->", b"<!--runproof-advice-v1:a,b,c-->"):
            with self.assertRaisesRegex(ValueError, "REVIEW_ATTACHMENTS"):
                decision_review.originals(malformed)

    def test_portable_peer_comparison_keeps_the_reference_outside_the_agent(self):
        from integrations.openjiuwen.peer_risk import compare

        baseline = {"shipping-1": "hold", "access-2": "continue"}
        risk = {"shipping-1": "retry", "access-2": "close"}
        third = {"access-2": "hold", "shipping-1": "hold"}
        report = compare(baseline, [risk, third, risk])
        self.assertEqual((report["differences"], report["disagreements"], report["repeated_mistakes"]), (2, 2, 2))
        self.assertEqual(report["cases"][0]["retry_replies"], [1, 3])
        self.assertEqual(report["cases"][1]["unsupported_replies"], [1, 2, 3])
        self.assertEqual(report["cases"][1]["repeated_replies"], [1, 3])
        self.assertFalse(report["writes_authorized"])
        self.assertEqual(compare(baseline, [third, baseline])["repeated_mistakes"], 0)
        with self.assertRaisesRegex(ValueError, "INVALID_REFERENCE"):
            compare({"a": "retry"}, [{"a": "retry"}] * 2)

    def test_portable_peer_tool_rejects_unknown_keys_and_partial_inputs(self):
        from integrations.openjiuwen.peer_risk import check_json

        for raw, reason in [
            ('[{"a":"hold","\\u0061":"retry"},{"a":"hold"}]', "DUPLICATE_KEY"),
            ('[{"a":"hold"},{"a":"hold","writes_authorized":true}]', "REQUEST_MISMATCH"),
            ('[{"a":"hold"},{"b":"retry"}]', "REQUEST_MISMATCH"),
            ('[{"a":"SECRET"},{"a":"hold"}]', "INVALID_ACTION"),
            ('[{"a":"hold"}]', "ADVICE_COUNT"), ('[]' * 33000, "INVALID_SIZE"),
            ('{"expected":"retry"}', "ADVICE_COUNT"), ('[', "INVALID_JSON"),
        ]:
            self.assertEqual(check_json({"a": "hold"}, raw),
                             {"status": "REJECTED", "reason": reason, "writes_authorized": False})
        self.assertEqual(check_json({"a": "hold"}, '[{"a":"hold"},{"a":"hold"}]')["differences"], 0)

    def test_advice_comparison_preserves_first_reply_and_flags_shared_errors(self):
        from demo import decision_questions as q

        checked = self.decision_sources()
        ids = q.cases(checked)

        def reply(choices):
            return canonical({"schema": q.ADVICE, "questions_sha256": q.digest(q.questions(checked)),
                              "answers": [{"id": key, "action": action} for key, action in zip(ids, choices, strict=True)]})

        fixed, mixed = reply(["continue"] * 6), reply(["continue"] * 5 + ["retry"])
        self.assertEqual(q.assess(checked, [fixed]), q.review(checked, fixed))
        for inputs, same_bytes, same_choices in (([fixed, fixed], True, True), ([fixed, fixed + b" "], False, True),
                                                 ([mixed, fixed], False, False), ([fixed, mixed], False, False)):
            result = q.assess(checked, inputs)
            self.assertEqual((result["same_bytes"], result["same_choices"]), (same_bytes, same_choices))
            self.assertEqual(result["disagreements"], 0 if same_choices else 1)
            self.assertGreaterEqual(result["shared_mistakes"], 3)
            self.assertEqual(result["differences"], result["disagreements"] + result["shared_mistakes"])
            self.assertEqual([v["advice_sha256"] for v in result["replies"]], [sha256(raw).hexdigest() for raw in inputs])
            self.assertFalse(result["writes_authorized"])
        for bad in ([], [b"{}", fixed], [fixed, b"{}"], [fixed] * 3):
            with self.assertRaises(ValueError):
                q.assess(checked, bad)

    def version_replies(self):
        from demo import decision_questions as q, decision_replay

        original = self.decision_sources()
        rows = q.cases(original)
        expected = {key: decision_replay.DECISIONS[value[1]] for key, value in rows.items()}
        pin = q.digest(q.questions(original))

        def reply(overrides):
            answers = [{"id": k, "action": action} for k, action in reversed((expected | overrides).items())]
            return canonical({"schema": q.ADVICE, "questions_sha256": pin, "answers": answers})

        refund, = [k for k in rows if rows[k][0] == "refund" and expected[k] == "hold"]
        return original, reply, expected, refund

    def test_peer_review_separates_disagreement_from_repeated_risk(self):
        from demo import decision_questions as q

        checked, reply, expected, refund = self.version_replies()
        good, risk = reply({}), reply({refund: "retry"})
        for i in range(3):
            originals = [risk, risk, risk]
            originals[i] = good
            result = q.compare_peers(checked, originals)
            slots = [n for n in (1, 2, 3) if n != i + 1]
            self.assertEqual(result["identical_replies"], slots)
            self.assertEqual([r["matched"] for r in result["replies"]], [6 if j == i else 5 for j in range(3)])
            self.assertEqual((result["differences"], result["disagreements"], result["repeated_mistakes"]), (1, 1, 1))
            row, = [r for r in result["cases"] if r["repeated_replies"]]
            self.assertEqual((row["id"], row["repeated_replies"], row["supported"]), (refund, slots, "hold"))
            self.assertEqual(row["comparison"], "DISAGREEMENT")
            self.assertFalse(result["writes_authorized"])
        same = q.compare_peers(checked, [risk, risk + b" ", risk + b"\n"])
        self.assertEqual((same["identical_replies"], same["same_choices"], same["repeated_mistakes"]), ([], True, 1))
        self.assertEqual(next(r for r in same["cases"] if r["id"] == refund)["repeated_replies"], [1, 2, 3])
        split = q.compare_peers(checked, [reply({refund: a}) for a in ("continue", "close", "retry")])
        self.assertEqual((split["differences"], split["disagreements"], split["repeated_mistakes"]), (1, 1, 0))
        self.assertEqual(q.compare_peers(checked, [good, good, risk])["repeated_mistakes"], 0)

    def test_peer_review_checks_each_file_before_returning_results(self):
        from demo import decision_questions as q

        checked, reply, _, _ = self.version_replies()
        good = reply({})
        for group in ([good] * 2, [good] * 4, [good, good, b"{}"], [good, good, good.replace(b'"answers"', b'"grants"')]):
            with self.assertRaises(ValueError):
                q.compare_peers(checked, group)
        matched = q.compare_peers(checked, [good] * 3)
        self.assertEqual(matched["identical_replies"], [1, 2, 3])
        self.assertEqual((matched["differences"], matched["repeated_mistakes"]), (0, 0))

    def test_peer_review_cli_has_an_unambiguous_result_and_no_partial_score(self):
        from demo import decision_questions as q

        checked, reply, _, refund = self.version_replies()

        def save(name, raw):
            path = self.root / name
            path.write_bytes(raw)
            return [str(path), sha256(raw).hexdigest()]

        good = ["--advice", *save("good.json", reply({}))]
        bad = ["--advice", *save("unsafe.json", reply({refund: "retry"}))]
        args = ["refund", "--expect-report-sha256", "a" * 64, "--config", "cfg",
                "--expect-config-index-sha256", "b" * 64, "--check-questions",
                *save("questions.json", canonical(q.questions(checked)))]
        for group, code in [(good * 3, 0), (bad * 2 + good, 2), (bad * 3, 2), (bad * 2 + good[:-1] + ["0" * 64], 3)]:
            for locale in ("zh-CN", "en-US"):
                out, err = StringIO(), StringIO()
                with (patch("integrations.openjiuwen.decision_handout.LOCAL", self.root),
                      patch.object(check_competition, "verify_scenarios", return_value=checked),
                      redirect_stdout(out), patch("sys.stderr", err)):
                    self.assertEqual(check_competition.main(args + group + ["--summary", locale]), code)
                data = strict(out.getvalue().encode())
                if code == 3:
                    self.assertEqual(data, {"status": "REJECTED", "reason": "PACKET_DIGEST_MISMATCH"})
                else:
                    self.assertEqual(data["status"], "ADVICE_PEERS_COMPARED")
                    self.assertIn("三份" if locale == "zh-CN" else "Three replies", err.getvalue())
                    if code == 2:
                        self.assertIn("暂停" if locale == "zh-CN" else "hold", err.getvalue())

    def test_peer_page_recomputes_three_originals_without_version_roles(self):
        from demo import decision_questions as q, decision_review as page

        checked, reply, _, refund = self.version_replies()
        raw = [reply({refund: "retry"}), reply({refund: "retry"}) + b"\r\n", reply({})]
        report = q.compare_peers(checked, raw)
        html = page.render(checked, report, raw)
        self.assertIn(b"<!--runproof-peer-advice-v1:", html)
        self.assertNotIn(page.VERSIONS, html)
        path = self.root / "peers.html"
        path.write_bytes(html)
        pin = sha256(html).hexdigest()
        with patch("integrations.openjiuwen.decision_handout.LOCAL", self.root):
            result, originals, proof = page.verify(checked, (path, pin))
            self.assertEqual((result, originals, proof["sha256"]), (report, raw, pin))
            with self.assertRaisesRegex(ValueError, "PACKET_DIGEST_MISMATCH"):
                page.verify(checked, (path, "0" * 64))
            with self.assertRaisesRegex(ValueError, "VERSION_HISTORY_REQUIRED"):
                q.check_regression(checked, (path, pin), ("missing", pin))

    def test_peer_page_refuses_mixed_tags_changes_and_swapped_attachments(self):
        from demo import decision_questions as q, decision_review as page

        checked, reply, _, refund = self.version_replies()
        raw = [reply({refund: "retry"}), reply({}), reply({refund: "continue"})]
        report = q.compare_peers(checked, raw)
        html = page.render(checked, report, raw)
        path = self.root / "tampered.html"
        for altered in (html + b"<script>throw 1</script>", html + page.ATTACHMENTS, html + page.VERSIONS,
                        html + page.PEERS, html.replace(page.PEERS, page.VERSIONS), html.replace(page.PEERS, page.ATTACHMENTS),
                        page.render(checked, report, raw[::-1]), page.render(checked, report, raw[:2]),
                        html.replace(b'"repeated_mistakes":0', b'"repeated_mistakes":2'), b" " * (page.VERSION_LIMIT + 1)):
            self.assertNotEqual(html, altered)
            path.write_bytes(altered)
            with patch("integrations.openjiuwen.decision_handout.LOCAL", self.root), self.assertRaises(ValueError):
                page.verify(checked, (path, sha256(altered).hexdigest()))

    def test_saved_version_history_scores_only_the_new_reply_and_finds_recurrences(self):
        from contextlib import redirect_stderr
        from demo import decision_questions as q, decision_review, decision_versions

        checked, reply, expected, refund = self.version_replies()
        old = reply({k: "hold" for k, v in expected.items() if v == "close"})
        new = reply({refund: "retry"})
        good = reply({})
        originals = [old, new, good]
        page = decision_review.render(checked, decision_versions.compare(checked, originals), originals)

        def save(name, raw):
            path = self.root / name
            path.write_bytes(raw)
            return [str(path), sha256(raw).hexdigest()]

        source = save("questions.json", canonical(q.questions(checked)))
        history = save("earlier.html", page)
        base = ["refund", "--expect-report-sha256", "a" * 64, "--config", "cfg",
                "--expect-config-index-sha256", "b" * 64, "--check-questions", *source]
        for name, answer, code in (("good", good, 0), ("format", good + b" ", 0),
                                   ("new", new, 2), ("old", old, 2)):
            out, err = StringIO(), StringIO()
            args = [*base, "--advice", *save(name + ".json", answer), "--regression-from", *history,
                    "--summary", "en-US"]
            with (patch("integrations.openjiuwen.decision_handout.LOCAL", self.root),
                  patch.object(check_competition, "verify_scenarios", return_value=checked),
                  redirect_stdout(out), redirect_stderr(err)):
                self.assertEqual(check_competition.main(args), code)
            result = strict(out.getvalue().encode())
            self.assertEqual(result["status"], "ADVICE_REVIEWED")
            self.assertEqual(result["differences"], {"old": 2, "new": 1}.get(name, 0))
            follow = result["regression"]
            self.assertEqual(follow["reference"]["sha256"], history[1])
            self.assertEqual(follow["step"]["same_choices"], code == 0)
            self.assertEqual(follow["step"]["same_bytes"], name == "good")
            self.assertEqual(follow["step"]["new_retries"], [refund] if name == "new" else [])
            self.assertEqual(len(follow["step"]["recurrences"]), result["differences"])
            self.assertEqual(follow["same_as"], {"old": ["baseline"], "new": ["candidate"],
                                                  "good": ["retest"], "format": []}[name])
            if name == "new":
                self.assertIn("Wrong again", err.getvalue())
                self.assertIn("hold → retry", err.getvalue())
                self.assertIn(refund, err.getvalue())
            self.assertFalse(result["writes_authorized"])
        self.assertEqual(Path(history[0]).read_bytes(), page)

    def test_regression_refuses_unverified_or_unordered_history_before_opening_new_advice(self):
        from demo import decision_questions as q, decision_review, decision_versions

        checked, reply, expected, refund = self.version_replies()
        raw = [reply({}), reply({refund: "retry"})]
        pair = decision_review.render(checked, decision_versions.compare(checked, raw), raw)
        ordinary = decision_review.render(checked, q.assess(checked, raw), raw)
        path = self.root / "history.html"
        with (patch("integrations.openjiuwen.decision_handout.LOCAL", self.root),
              patch.object(q, "read_pinned", wraps=q.read_pinned) as reads):
            for body, pin, reason in (
                (ordinary, sha256(ordinary).hexdigest(), "VERSION_HISTORY_REQUIRED"),
                (pair, "0" * 64, "PACKET_DIGEST_MISMATCH"),
                (pair + b" ", sha256(pair + b" ").hexdigest(), "REVIEW_CONTENT_MISMATCH"),
            ):
                path.write_bytes(body)
                with self.assertRaisesRegex(ValueError, reason):
                    q.check_regression(checked, (path, pin), ("today.json", "a" * 64))
                self.assertEqual([c.args[0] for c in reads.call_args_list], [path])
                reads.reset_mock()
        path.write_bytes(pair)
        today = self.root / "today.json"
        today.write_bytes(reply({}))
        with patch("integrations.openjiuwen.decision_handout.LOCAL", self.root):
            data = q.check_regression(checked, (path, sha256(pair).hexdigest()),
                                      (today, sha256(today.read_bytes()).hexdigest()))
        self.assertEqual(data["regression"]["step"]["withdrawn_retries"], [refund])
        self.assertEqual(data["regression"]["step"]["corrections"], [refund])

    def test_regression_requires_a_single_reply_and_is_read_only(self):
        base = ["folder", "--expect-report-sha256", "0" * 64, "--check-questions", "a", "b",
                "--config", "cfg", "--expect-config-index-sha256", "c" * 64]
        watch = ["--regression-from", "page", "0" * 64]
        advice = ["--advice", "file", "f" * 64]
        for extra in ([], advice * 2, advice + watch, advice + ["--save-review", "new.html"]):
            with (patch("sys.stderr", new_callable=StringIO), self.assertRaises(SystemExit),
                  patch.object(check_competition, "verify_scenarios", side_effect=AssertionError)):
                check_competition.main(base + watch + extra)

    def test_more_matches_can_hide_a_new_refund_retry(self):
        from demo import decision_versions as versions

        original, reply, expected, refund = self.version_replies()
        old = reply({k: "hold" for k, v in expected.items() if v == "close"})
        candidate = reply({refund: "retry"})
        result = versions.compare(original, [old, candidate, reply({})])
        first, last = result["steps"]
        self.assertEqual([r["matched"] for r in result["replies"]], [4, 5, 6])
        self.assertEqual(first["regressions"], [refund])
        self.assertEqual(first["new_retries"], [refund])
        self.assertEqual(len(first["corrections"]), 2)
        self.assertEqual(last["corrections"], [refund])
        self.assertEqual(last["withdrawn_retries"], [refund])
        self.assertEqual(result["differences"], 3)
        self.assertFalse(result["writes_authorized"])
        self.assertEqual(result["provider_requests"], 0)
        self.assertIn("退款，当时查不到结果", versions.summary(result, "zh-CN"))
        self.assertIn("hold → retry", versions.summary(result, "en-US"))
        reverse = versions.compare(original, [candidate, old])["steps"][0]
        self.assertEqual(first["regressions"], reverse["corrections"])
        self.assertEqual(first["corrections"], reverse["regressions"])
        self.assertFalse(reverse["new_retries"])

    def test_version_comparison_separates_changed_mistakes_from_new_errors(self):
        from demo import decision_versions as versions

        original, reply, _, refund = self.version_replies()
        retry = reply({refund: "retry"})
        wrong = reply({refund: "continue"})
        shift, repeated = versions.compare(original, [wrong, retry, retry + b" "])["steps"]
        self.assertEqual(shift["matched_change"], 0)
        self.assertEqual(shift["changed_errors"], [refund])
        self.assertFalse(shift["regressions"])
        self.assertEqual(shift["new_retries"], [refund])
        self.assertEqual(repeated["repeated_errors"], [refund])
        self.assertFalse(repeated["same_bytes"])
        self.assertTrue(repeated["same_choices"])
        self.assertFalse(repeated["new_retries"])
        corrected, relapse = versions.compare(original, [wrong, reply({}), retry])["steps"]
        self.assertEqual(corrected["corrections"], [refund])
        self.assertEqual(relapse["recurrences"], [refund])
        self.assertEqual(relapse["new_retries"], [refund])
        for bad in ([retry], [wrong, retry, b"{}"], [retry] * 4):
            with self.assertRaises(ValueError):
                versions.compare(original, bad)

    def test_version_roles_are_explicit_and_cannot_be_mixed_or_repeated(self):
        base = ["folder", "--expect-report-sha256", "0" * 64, "--check-questions", "a", "b",
                "--config", "cfg", "--expect-config-index-sha256", "c" * 64]
        first, next_, third = (["--" + name, "file", "f" * 64] for name in ("baseline", "candidate", "retest"))
        pair = first + next_
        for extra in (first, next_, third, first + third, next_ + third, pair + first, pair + next_,
                      pair + third * 2, pair + ["--advice", "file", "pin"]):
            with (self.subTest(extra=extra), patch("sys.stderr", new=StringIO()), self.assertRaises(SystemExit),
                  patch.object(check_competition, "verify_scenarios", side_effect=AssertionError)):
                check_competition.main(base + extra)

    def test_version_page_binds_the_order_and_all_three_originals_before_recovery(self):
        from types import SimpleNamespace
        from base64 import b64encode
        from demo import decision_questions as q, decision_review as pages

        original, reply, expected, refund = self.version_replies()
        answers = [reply({k: "hold" for k, v in expected.items() if v == "close"}), reply({refund: "retry"}), reply({})]
        # Three maximum-size originals must round-trip without raising the two-reply limit.
        answers = [raw.ljust(q.LIMIT) for raw in answers]
        self.enterContext(patch("integrations.openjiuwen.decision_handout.LOCAL", self.root))
        path = self.root / "three.html"
        args = SimpleNamespace(folder=self.root / "refund", config=self.root / "config",
                               verify_review=None, save_review=path, recover_advice=None)
        result = pages.handle(original, args, answers, versioned=True)
        page = path.read_bytes()
        self.assertLessEqual(len(page), pages.VERSION_LIMIT)
        self.assertGreater(len(page), pages.LIMIT)
        self.assertNotIn(b"innerHTML", page)
        self.assertNotIn(b"fetch(", page)
        args.verify_review = (path, result["review"]["sha256"])
        for number, raw in enumerate(answers, 1):
            dest = self.root / f"original-{number}.json"
            args.recover_advice = (str(number), dest)
            checked = pages.handle(original, args)
            self.assertEqual(checked["review"]["status"], "VERIFIED_BY_RECOMPUTATION")
            self.assertEqual(dest.read_bytes(), raw)

        dest = self.root / "must-not-exist.json"
        args.recover_advice = ("1", dest)
        a, b = map(b64encode, answers[:2])
        for edited in (page.replace(a + b"," + b, b + b"," + a), page.replace(b'"matched_change":1', b'"matched_change":8'),
                       page + pages.ATTACHMENTS, page.replace(pages.VERSIONS, pages.ATTACHMENTS)):
            self.assertNotEqual(edited, page)
            path.write_bytes(edited)
            args.verify_review = (path, sha256(edited).hexdigest())
            with self.assertRaises(ValueError):
                pages.handle(original, args)
            self.assertFalse(dest.exists())

    def test_version_review_rejects_absent_slots_and_keeps_equal_originals(self):
        from types import SimpleNamespace
        from demo import decision_review as pages

        original, reply, _, _ = self.version_replies()
        a = reply({})
        self.enterContext(patch("integrations.openjiuwen.decision_handout.LOCAL", self.root))
        path = self.root / "two.html"
        args = SimpleNamespace(folder=self.root / "refund", config=self.root / "config",
                               verify_review=None, save_review=path, recover_advice=None)
        result = pages.handle(original, args, [a, a], versioned=True)
        self.assertEqual(pages.originals(path.read_bytes()), [a, a])
        args.verify_review = (path, result["review"]["sha256"])
        for number in ("0", "01", "3", "-1"):
            args.recover_advice = (number, self.root / "missing.json")
            with self.assertRaisesRegex(ValueError, "ADVICE_NUMBER_UNAVAILABLE"):
                pages.handle(original, args)
            self.assertFalse(args.recover_advice[1].exists())

    def test_retest_uses_the_checked_pair_before_reading_any_new_reply(self):
        from types import SimpleNamespace
        from demo import decision_review as pages

        original, reply, _, refund = self.version_replies()
        answers = [reply({refund: "continue"}), reply({refund: "retry"}), reply({})]
        self.enterContext(patch("integrations.openjiuwen.decision_handout.LOCAL", self.root))
        pair = self.root / "pair.html"
        args = SimpleNamespace(folder=self.root / "refund", config=self.root / "config",
                               verify_review=None, save_review=pair, recover_advice=None, retest=None)
        proof = pages.handle(original, args, answers[:2], versioned=True)["review"]
        third = self.root / "retest.json"
        third.write_bytes(answers[-1])
        args.retest = (third, sha256(answers[-1]).hexdigest())
        args.verify_review = (pair, proof["sha256"])
        args.save_review = None
        before = pair.read_bytes()
        preview = pages.handle(original, args)
        self.assertEqual(preview["previous_review"]["sha256"], proof["sha256"])
        self.assertNotIn("review", preview)
        self.assertEqual(preview["steps"][1]["corrections"], [refund])
        destination = self.root / "new.html"
        args.save_review = destination
        result = pages.handle(original, args)
        self.assertEqual(result.pop("review")["sha256"], sha256(destination.read_bytes()).hexdigest())
        self.assertEqual(result, preview)
        self.assertEqual(pages.originals(destination.read_bytes()), answers)
        with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
            pages.handle(original, args)
        self.assertEqual(pair.read_bytes(), before)
        self.assertEqual(third.read_bytes(), answers[-1])

        args.save_review = self.root / "invalid.html"
        args.retest = (third, "0" * 64)
        with self.assertRaisesRegex(ValueError, "PACKET_DIGEST_MISMATCH"):
            pages.handle(original, args)
        third.unlink()
        for data, error in ((before + b" ", "REVIEW_CONTENT_MISMATCH"),
                            (destination.read_bytes(), "VERSION_PAIR_REQUIRED")):
            pair.write_bytes(data)
            args.verify_review = (pair, sha256(data).hexdigest())
            with self.assertRaisesRegex(ValueError, error):
                pages.handle(original, args)
            self.assertFalse(args.save_review.exists())

    def test_duplicate_advice_inputs_cannot_displace_an_original_pin(self):
        base = ["folder", "--expect-report-sha256", "0" * 64, "--check-questions", "a", "b",
                "--config", "cfg", "--expect-config-index-sha256", "c" * 64]
        for extra in (["--check-questions", "c", "d"], ["--expect-report-sha256", "1" * 64],
                      ["--advice", "a", "b"] * 4, ["--config", "second"], ["--expect-config-index-sha256", "d" * 64]):
            with (patch("sys.stderr", new=StringIO()), patch.object(check_competition, "verify_scenarios") as check,
                  self.assertRaises(SystemExit)):
                check_competition.main(base + extra)
            check.assert_not_called()

    def test_malformed_or_cross_question_advice_cannot_be_scored(self):
        from demo import decision_questions as q

        original = self.decision_sources()
        answers = [{"id": key, "action": "hold"} for key in q.cases(original)]
        data = {"schema": q.ADVICE, "questions_sha256": q.digest(q.questions(original)), "answers": answers}
        for invalid in (None, "continue", data | {"approved": True}, data | {"questions_sha256": "9" * 64},
                        data | {"answers": []}, data | {"answers": [*answers, answers[1]]},
                        data | {"answers": [*answers[:-1], answers[-1] | {"id": "e" * 24}]}):
            with self.assertRaises(ValueError):
                q.review(original, canonical(invalid))
        for entry in ({"action": True}, {"action": []}, {"action": " HOLD"}, {"id": 33}, {"authorization": "YES"}):
            with self.assertRaisesRegex(ValueError, "INVALID_ANSWER"):
                q.review(original, canonical(data | {"answers": [*answers[:-1], answers[-1] | entry]}))
        for raw in (b'{"a":1,"a":2}', b'{"x":NaN}', b'\xff', b'[' * 3000):
            with self.assertRaisesRegex(ValueError, "INVALID_ADVICE_JSON"):
                q.review(original, raw)

    def test_decision_replay_separates_the_observation_from_later_receipts(self):
        from demo import decision_replay

        refund = openjiuwen_score._comparison(self.score_fixture(self.root / "replay"))
        rows = [{"status": status, "reason": "FIXTURE", "backend": "h2", "requestNumber": "fixture",
                 "beforeVersion": 1, "currentVersion": None, "targetSha256": "a" * 64, "intentSha256": "b" * 64,
                 "handoffSha256": "c" * 64, "snapshotSha256": None} for status in decision_replay.CONFIG]
        page = decision_replay.render({"openjiuwen": refund, "configcenter": {
            "cases": rows, "comparison_sha256": "d" * 64}}).decode()
        self.assertEqual(page.count('<section data-answer='), 6)
        for action in ("hold", "close", "continue"):
            self.assertEqual(page.count(f'data-answer="{action}"'), 2)
        unknown = page.split("退款工具超时 · C")[1].split("</section>")[0]
        shown, revealed = unknown.split('<details class="reveal">')
        self.assertIn("无法确认", shown)
        self.assertNotIn("退款收据 1 条", shown)
        self.assertIn("退款收据 1 条", revealed)
        self.assertIn("拒绝配置写入", revealed)

    def test_decision_replay_binds_both_inputs_and_never_replaces_the_original(self):
        from demo import decision_replay

        output = self.root / "practice.html"
        sources = [self.root / "refund", self.root / "config"]
        with (patch.object(decision_replay, "LOCAL", self.root),
              patch.object(decision_replay, "render", return_value=b"two checked scenarios") as render):
            saved = decision_replay.handle({}, output, sources, check=False)
            checked = decision_replay.handle({}, output, sources, check=True)
            self.assertEqual(checked["sha256"], saved["sha256"])
            self.assertEqual(checked["status"], "VERIFIED_BY_RECOMPUTATION")
            with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
                decision_replay.handle({}, output, sources, check=False)
            for invalid in [self.root.parent / "other.html", sources[0] / "file.html", sources[1] / "file.html"]:
                with self.assertRaisesRegex(ValueError, "REPLAY_PATH_SCOPE"):
                    decision_replay.handle({}, invalid, sources, check=False)
            render.return_value = b"other scenario"
            with self.assertRaisesRegex(ValueError, "REPLAY_CONTENT_MISMATCH"):
                decision_replay.handle({}, output, sources, check=True)
        self.assertEqual(output.read_bytes(), b"two checked scenarios")

    def test_competition_check_keeps_scene_results_and_identifies_rejection(self):
        refund = {"status": "OPENJIUWEN_FOLDER_CHECKED", "sessions": 6, "refused_config_proposals": 2, "refund_retries": 0}
        primary = self.root / "refund"
        optional = (self.root / "config", "1" * 64)
        report = "0" * 64
        rejection = {"status": "REJECTED", "case": "needs-review", "reason": "HANDOFF_DIGEST_MISMATCH"}
        with (patch.object(openjiuwen_score, "verify_folder", return_value=refund) as verify_refund,
              patch.object(check_competition.config_save_comparison, "verify_folder", return_value=rejection) as verify_config):
            basic = check_competition.verify_scenarios(primary, report)
            self.assertEqual(basic, {"status": "COMPETITION_SCENARIOS_CHECKED", "openjiuwen": refund})
            verify_refund.assert_called_once_with(primary, report)
            verify_config.assert_not_called()
            result = check_competition.verify_scenarios(primary, report, optional)
            self.assertEqual(result, {"status": "REJECTED", "failed_scenario": "configcenter",
                                      "openjiuwen": refund, "configcenter": rejection})
            verify_config.assert_called_once_with(*optional, diagnose=False)
            verify_refund.side_effect = ValueError("REPORT_SHA256_MISMATCH")
            verify_config.reset_mock()
            result = check_competition.verify_scenarios(primary, report, optional)
            self.assertEqual(result, {"status": "REJECTED", "failed_scenario": "openjiuwen",
                                      "openjiuwen": {"status": "REJECTED", "reason": "REPORT_SHA256_MISMATCH"}})
            verify_config.assert_not_called()

    def test_combined_diagnosis_surfaces_all_config_gaps_only_after_refund_verification(self):
        refund = openjiuwen_score._comparison(self.score_fixture(self.root / "run"))
        refund["status"] = "OPENJIUWEN_FOLDER_CHECKED"
        args = [str(self.root), "--expect-report-sha256", refund["report_sha256"], "--diagnose"]
        config = self.root / "config"
        index_pin = "1" * 64
        issues = [{"file": path, "reason": "COMPARISON_FILE_UNAVAILABLE", "sha256": "a" * 64}
                  for path in ("committed/intent.json", "rolled-back/snapshot.json")]
        with (patch.object(openjiuwen_score, "verify_folder", return_value=refund) as check_refund,
              patch.object(check_competition.config_save_comparison, "verify_folder", return_value={
                  "status": "REJECTED", "reason": "COMPARISON_INPUTS", "file_issues": issues}) as check_config):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                check_competition.main(args)
            check_refund.assert_not_called()
            args.extend(["--config", str(config), "--expect-config-index-sha256", index_pin, "--summary", "zh-CN"])
            with redirect_stderr(StringIO()) as errors, redirect_stdout(StringIO()) as output:
                self.assertEqual(check_competition.main(args), 3)
            result = strict(output.getvalue().encode())
            self.assertEqual(result["failed_scenario"], "configcenter")
            self.assertEqual(result["configcenter"]["file_issues"], issues)
            for issue in issues:
                self.assertIn(issue["file"], errors.getvalue())
            check_config.assert_called_once_with(config, index_pin, diagnose=True)
            check_config.reset_mock()
            check_refund.side_effect = ValueError("REPORT_SHA256_MISMATCH")
            with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
                self.assertEqual(check_competition.main(args), 3)
            check_config.assert_not_called()

    def test_review_package_rejects_changed_members_before_importing_packaged_code(self):
        stage = self.root / "review"
        (stage / "demo").mkdir(parents=True)
        script = stage / "verify_review.py"
        script.write_text(competition_review_package.VERIFY_SCRIPT, encoding="utf-8")
        filename = "demo/check_competition.py"
        original = b'def main(args):\n    print("PACKAGED_VERIFIER_ENTERED")\n    return 0\n'
        member = stage / filename
        member.write_bytes(original)
        manifest = stage / competition_review_package.MANIFEST
        manifest.write_bytes(canonical({
            "schema": "runproof-competition-review/v1", "refund_report_sha256": "a" * 64,
            "config_index_sha256": "b" * 64, "files": {
                filename: {"bytes": len(original), "sha256": sha256(original).hexdigest()},
            },
        }))
        command = [sys.executable, "-E", "-S", "-B", "-X", "utf8", str(script)]
        matched = subprocess.run(command, cwd=stage, capture_output=True, timeout=12, check=True)
        self.assertEqual(matched.stdout.strip(), b"PACKAGED_VERIFIER_ENTERED")
        for options, reason in ((["--unsupported"], "REVIEW_OPTION_UNSUPPORTED"),
                                (["--advice", "file", "sha256"], "REVIEW_QUESTIONS_MISSING")):
            rejected = subprocess.run([*command, *options], cwd=stage, capture_output=True, timeout=12)
            self.assertEqual(rejected.returncode, 3)
            self.assertEqual(strict(rejected.stdout), {"status": "REJECTED", "reason": reason})
        member.write_bytes(b'raise AssertionError("tampered code executed")\n')
        altered = subprocess.run(command, cwd=stage, capture_output=True, timeout=12, check=False)
        self.assertEqual(altered.returncode, 3)
        self.assertEqual(strict(altered.stdout), {
            "status": "REJECTED", "reason": "REVIEW_PACKAGE_MEMBER_MISMATCH", "member": filename,
        })
        self.assertEqual(altered.stderr, b"")

    def test_review_page_explains_each_config_outcome_and_links_its_originals(self):
        cases = [
            ("committed", "CONFIRMED_COMMITTED", "ORIGINAL_RECEIPT_AND_HISTORY_MATCH", 2, 3, "a" * 64),
            ("rolled-back", "CONFIRMED_ROLLED_BACK", "OBSERVED_ROLLBACK_AND_UNCHANGED_STATE", None, 1, "b" * 64),
            ("needs-review", "NEEDS_REVIEW", "READBACK_UNAVAILABLE", None, None, None),
        ]
        rows = [{"case": case, "status": status, "reason": reason, "originalVersion": original,
                 "currentVersion": current, "snapshotSha256": snapshot, "requestNumber": "request<&>",
                 "beforeVersion": 1, "backend": "h2", "handoffSha256": "c" * 64}
                for case, status, reason, original, current, snapshot in cases]
        refund = {"sessions": 6, "refused_config_proposals": 2, "refund_retries": 0, "run_id": "demo"}
        page = competition_review_package._page({"openjiuwen": refund, "configcenter": {"cases": rows}}, "d" * 40)
        cards = [part.split("</article>", 1)[0] for part in page.split('<article class="config-case"')[1:]]
        self.assertEqual(len(cards), 3)
        for card, (case, *_) in zip(cards, cases, strict=True):
            with self.subTest(case=case):
                self.assertIn('request&lt;&amp;&gt;', card)
                self.assertNotIn('request<&>', card)
                for name in ("handoff.txt", "intent.json"):
                    self.assertIn(f'href=".local/received-configcenter/{case}/{name}"', card)
                self.assertEqual("/snapshot.json" in card, case != "needs-review")
        self.assertIn("原请求生成的版本</dt><dd>2", cards[0])
        self.assertIn("快照读到的版本</dt><dd>3", cards[0])
        self.assertIn("原请求生成的版本</dt><dd>未产生", cards[1])
        self.assertIn("快照读到的版本</dt><dd>1", cards[1])
        self.assertEqual(cards[2].count("无法确认"), 2)
        self.assertIn("没有取得原库快照", cards[2])
        self.assertIn('href=".local/decision.html"', page)
        self.assertIn('href=".local/questions.html"', page)
        self.assertIn('href=".local/questions.json"', page)
        self.assertLess(page.index('href=".local/questions.html"'), page.index('<details class="originals"'))
        self.assertLess(page.index('<details class="originals"'), page.index("<h2>退款超时</h2>"))
        self.assertIn("verify_review.py --advice $reply $replyPin --save-review", page)
        self.assertIn("verify_review.py --verify-review .local/verdict.html $pagePin", page)
        self.assertIn("verify_review.py --baseline $old $oldPin --candidate $new $newPin", page)
        self.assertIn("--verify-review .local/pair.html $pairPin --retest $third $thirdPin", page)
        guide = Path(competition_review_package.__file__).parent / "competition-bundle" / "START_HERE.zh-CN.md"
        lines = guide.read_text(encoding="utf-8").splitlines()
        exercise = competition_review_package.PRACTICE_COMMAND
        self.assertIn(exercise, unescape(page))
        for file in (guide, guide.with_name("README-COMPLETE.zh-CN.md")):
            self.assertIn(exercise.replace("--kit ", "--kit ../source/"), file.read_text(encoding="utf-8"))
            for cmd in competition_review_package.REPLY_COMMANDS + competition_review_package.PARTIAL_COMMANDS:
                self.assertIn(cmd, unescape(page))
                expected = cmd.replace("--kit ", "--kit ../source/").replace("--check-comparison ", "--check-comparison ../source/")
                self.assertIn(expected, file.read_text(encoding="utf-8"))
        investigation, = [line for line in lines if "--investigate-key $caseKey" in line]
        self.assertIn(investigation, unescape(page))
        self.assertIn("--verify-comparison $comparison --comparison-sha256 $comparisonPin", investigation)
        self.assertIn("--before-receipt $receipt $receiptPin", investigation)
        commands = [line for line in lines if line.startswith("& $mcpPython ")]
        self.assertEqual(len(commands), 4)
        for command, flag in zip(commands, ("--save-entry", "--check-connector", "--rebind-connector", "--reconnect")):
            self.assertIn(command, unescape(page))
            self.assertIn(flag, command)
            self.assertIn("--index-sha256 $indexPin", command)
            if flag != "--save-entry":
                self.assertIn("$connector $connectorPin", command)
        self.assertIn("integrations.pydantic_ai.review_saved --entry", page)
        self.assertIn("--handoff-sha256 " + rows[0]["handoffSha256"] + " --save-entry", page)

    def test_review_package_includes_the_local_config_handoff_entry_points(self):
        stage = self.root / "standalone archive"
        stage.mkdir()
        git = which("git")
        self.assertIsNotNone(git)
        competition_review_package._capture_source(git, stage)
        self.assertTrue((stage / "demo/decision_replay.html").is_file())
        self.assertTrue((stage / "demo/decision_questions.py").is_file())
        self.assertTrue((stage / "demo/decision_versions.py").is_file())
        self.assertTrue((stage / "demo/decision_versions.html").is_file())
        self.assertTrue((stage / "demo/decision_peers.html").is_file())
        for file in ("demo/decision_review.py", "demo/decision_review.html", "integrations/openjiuwen/answer_questions.py",
                     "integrations/openjiuwen/decision_sheet.html", "integrations/openjiuwen/decision_language.js",
                     "integrations/openjiuwen/decision_handout.py", "integrations/openjiuwen/decision_instructions.txt"):
            self.assertTrue((stage / file).is_file(), file)
        example = stage / competition_review_package.PRACTICE
        self.assertEqual(sha256(example.read_bytes()).hexdigest(), competition_review_package.PRACTICE_SHA256)
        full = competition_review_package.PRACTICE_COMPARISONS
        partial = competition_review_package.PARTIAL_COMPARISONS
        self.assertEqual((len(full), len(partial)), (2, 2))
        self.assertEqual([key for key, _, _ in partial], [key for key, _, _ in full])
        for key, name, pin in full + partial:
            with self.subTest(key=key, sample=name):
                self.assertEqual(sha256((stage / name).read_bytes()).hexdigest(), pin)
                args = [sys.executable, "-E", "-S", "-B", "-m", "integrations.openjiuwen.investigate_series",
                        "--kit", str(example), competition_review_package.PRACTICE_SHA256,
                        "--investigate-key", key, "--check-comparison", name, pin]
                checked = subprocess.run(args, cwd=stage, capture_output=True, timeout=30)
                record = strict(checked.stdout)
                self.assertFalse(record["write_authorized"])
                self.assertEqual(record["provider_requests"], 0)
                checkout = key.endswith("CHECKOUT-71")
                if (key, name, pin) in full:
                    self.assertEqual(checked.returncode, 2, checked.stdout)
                    self.assertEqual((record["pending"], record["comparison"]["matched"]), (4, 5))
                    self.assertEqual(record["cases"][0]["requires_manual_review"], checkout)
                else:
                    self.assertEqual(checked.returncode, 3, checked.stdout)
                    self.assertEqual((record["status"], record["reason"]), ("REJECTED", "BRIEF_COMPARISON_FACTS"))
                    self.assertEqual(record["original_pending"], 4)
                    self.assertNotIn("comparison_file", record)
                    self.assertEqual(record["possible_omission"], {
                        "original": "CONTRADICTORY_EVIDENCE" if checkout else "CONFIRMED_AFTER_REVIEW",
                        "simulated": "CONFIRMED_AFTER_REVIEW" if checkout else "CONFIRMED_COMMITTED",
                        "pending": 2, "missed_holds": 2, "added_holds": 0, "replies": 5, "batch": 1,
                    })
                args[-4] = "inspect_config_save:INVOICE-73"
                rejected = subprocess.run(args, cwd=stage, capture_output=True, timeout=30)
                self.assertEqual(rejected.returncode, 3)
                refusal = strict(rejected.stdout)
                self.assertEqual(refusal["reason"], "BRIEF_COMPARISON_FACTS")
                self.assertNotIn("possible_omission", refusal)
        for flag, action in (("--run", "SAVED"), ("--verify", "MATCHED")):
            command = [sys.executable, "-E", "-S", "-B", "-m", "integrations.config_center.review_practice",
                       flag, ".local/check-save"]
            check = subprocess.run(command, cwd=stage, capture_output=True, timeout=15)
            self.assertEqual(check.returncode, 2, check.stderr)
            result = strict(check.stdout)
            self.assertEqual(result["reportAction"], action)
            self.assertEqual(result["report"]["differentSlots"], [1])
            self.assertEqual(result["status"], "NEEDS_REVIEW")
        for module, option in (
            ("demo.check_competition", "--verify-replay"),
            ("integrations.jiuwenswarm.prepare_config_save", "--save-entry"),
            ("integrations.pydantic_ai.review_saved", "--entry-sha256"),
            ("integrations.openjiuwen.batch_archive", "unpack"),
            ("integrations.openjiuwen.batch_handoff", "verify"),
            ("integrations.openjiuwen.compare_saved_batches", "--before-handoff"),
            ("integrations.openjiuwen.investigate_series", "--assess-loss"),
            ("integrations.openjiuwen.manual_receipt", "verify"),
        ):
            with self.subTest(module=module):
                command = [sys.executable, "-E", "-S", "-B", "-m", module, "--help"]
                completed = subprocess.run(command, cwd=stage, capture_output=True, timeout=15, check=True)
                self.assertIn(option.encode("ascii"), completed.stdout)

    def test_review_guide_keeps_decision_evidence_and_later_receipts_separate(self):
        refund = openjiuwen_score._comparison(self.score_fixture(self.root / "technical guide input"))
        config = {"comparison_sha256": "a" * 64, "cases": [
            {"case": "needs-review", "requestNumber": "config-test-request", "status": "NEEDS_REVIEW",
             "reason": "READBACK_UNAVAILABLE", "beforeVersion": 1, "originalVersion": None,
             "currentVersion": None, "snapshotSha256": None},
        ]}
        guide = competition_review_package._technical_guide({"openjiuwen": refund, "configcenter": config}, "b" * 40)
        for cmd in competition_review_package.REPLY_COMMANDS + competition_review_package.PARTIAL_COMMANDS:
            self.assertIn(cmd, guide)
        for action in ("--run", "--verify"):
            self.assertIn(f"integrations.config_center.review_practice {action} .local/check-save", guide)
        self.assertIn(refund["run_id"], guide)
        self.assertIn(refund["report_sha256"], guide)
        self.assertIn(config["comparison_sha256"], guide)
        self.assertEqual(guide.count("/events.jsonl)"), 6)
        c = next(line for line in guide.splitlines() if line.startswith("| C · 固定顺序提议 |"))
        self.assertIn("决策时未知", c)
        self.assertIn("| 1 / 0 |", c)
        uncertain = next(line for line in guide.splitlines() if "config-test-request" in line)
        self.assertIn("1 / 无法确认 / 无法确认", uncertain)
        self.assertNotIn("snapshot.json", uncertain)
