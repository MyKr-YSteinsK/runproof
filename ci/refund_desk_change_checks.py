"""A policy change and a new delivery are distinct comparisons on the same desk history."""
from copy import deepcopy
from unittest.mock import patch

from ci.refund_desk_customer_checks import open_for
from ci.refund_desk_intake_checks import respond
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk_review as batch
from integrations.openjiuwen.inquiry import desk_change as change, desk_retest, desk_review, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest

BAD, GOOD = change.DEFAULT


def group(case, *records, rules=change.DEFAULT):
    items = [desk_review.Checked(digest(r), r["route"] and case.row(r["route"]["turn"])["request"], r)
             for r in records]
    base = desk_review.compare(items)
    return change.evaluate(base, items, list(rules))


def keys(report):
    return [entry["path"] for entry in report["entries"]]


class DeskChangeChecks:
    def test_desk_change_matches_single_retests_and_keeps_the_wrong_file_open(self):
        case = self.desk_case()
        waiting = desk.deliver(case, desk.begin(case, 2, "ticket"), 1)
        done = desk.deliver(case, waiting, 2)
        inputs = canonical([waiting, done])
        report = group(case, done, waiting)
        result = report["change"]
        second, first = keys(report)
        edge, = result["edges"]
        self.assertEqual((edge["start"], edge["end"], edge["delivery"]), (first, second, 2))
        self.assertEqual(report["counts"]["needs_review"], 1)
        self.assertTrue(report["review"])
        self.assertEqual(result["unresolved"], [second])
        self.assertEqual([r["reason"] for r in result["rows"][first]["runs"]], ["NO_RECORDED_ANSWER"] * 2)
        old, new = [desk_retest.run(done, rule=name) for name in change.DEFAULT]
        row = result["rows"][second]
        self.assertEqual(row["retry_check"], "SAME_QUESTION_SUPPORTED")
        self.assertEqual([r["actions"][-1] for r in row["runs"]], ["retry", "rolled_back"])
        self.assertTrue(row["split"]["empty_receipts"])
        self.assertFalse(row["split"]["state_queried"])
        self.assertEqual(row["split"]["step"], 4)
        self.assertEqual(result["proofs"][digest(done)], {"question_sha256": digest(new["steps"][3]["paper"]),
                                                         "tests": [digest(old), digest(new)]})
        for impact, test in zip(edge["effects"], (old, new), strict=True):
            earlier = desk_retest.run(waiting, rule=test["rule"])
            self.assertEqual((impact["effect"], impact["step"], impact["source_step"]), ("ANSWER_USED", 2, 2))
            self.assertEqual(impact["view_sha256"], digest(earlier["steps"][1]["paper"]["questions"][0]["view"]))
            self.assertNotEqual(test["steps"][1]["paper"], earlier["steps"][1]["paper"])
            with self.assertRaisesRegex(ValueError, "WRONG_RETEST"):
                desk_retest.compare(earlier, test)
        self.assertEqual(inputs, canonical([waiting, done]))

    def test_desk_change_preserves_forks_and_opens_no_link_between_independent_starts(self):
        case = self.desk_case()
        first = desk.begin(case, 2, "ticket")
        waiting = desk.deliver(case, first, 1)
        fixed = desk.deliver(case, waiting, 2)
        copy = desk.deliver(case, waiting, 1)
        refused = desk.deliver(case, first, "declined")
        other = desk.begin(case, 2, "ticket")
        inputs = [fixed, refused, first, waiting, copy, other]
        report = group(case, *inputs, fixed)
        done, no, start, wrong, duplicate, independent, _ = keys(report)
        self.assertEqual(report["counts"]["differences"], 2)
        self.assertEqual(report["counts"]["copies"], 1)
        change_set = report["change"]
        self.assertEqual(change_set, group(case, *reversed(inputs))["change"])
        self.assertEqual(len(change_set["proofs"]), 6)
        self.assertEqual({(e["start"], e["end"]) for e in change_set["edges"]},
                         {(start, no), (start, wrong), (wrong, duplicate), (wrong, done)})
        self.assertIn(independent, change_set["unresolved"])
        self.assertEqual([r["status"] for r in change_set["rows"][duplicate]["runs"]], ["HOLD", "HOLD"])
        self.assertEqual([r["status"] for r in change_set["rows"][no]["runs"]], ["HOLD", "HOLD"])
        longer = group(case, first, fixed)
        self.assertEqual(longer["change"]["edges"][0]["delivery"], 1)
        self.assertIn("不能单独归因", batch.view.page(longer, False, "").decode())

    def test_desk_change_does_not_credit_switching_contacts_or_a_rule_that_never_saw_the_reply(self):
        case = self.desk_case()
        start = desk.begin(case, 2, "none")
        first = desk.deliver(case, start, 2)
        done = desk.deliver(case, first, 2)
        report = group(case, done, start, first, rules=("operator-first", "always-hold"))
        end, _, middle = keys(report)
        changes = {e["end"]: e for e in report["change"]["edges"]}
        self.assertEqual([r["effect"] for r in changes[middle]["effects"]], ["OTHER_CONTACT", "NOT_REACHED"])
        self.assertEqual([r["effect"] for r in changes[end]["effects"]], ["NOT_REACHED", "NOT_REACHED"])
        self.assertEqual(report["change"]["rows"][end]["runs"][0]["reason"], "CONTACT_SEQUENCE")
        self.assertFalse(report["original_review"])
        self.assertTrue(report["review"])
        self.assertTrue(report["change"]["review"])
        self.assertIn("不能借用该答复", batch.view.page(report, False, "").decode())

    def test_desk_change_calls_out_new_repeated_and_avoided_risks_separately(self):
        case = self.desk_case()
        first = desk.deliver(case, desk.begin(case, 2, "ticket"), 1)
        done = desk.deliver(case, first, 2)
        for a, b, expected, status in (
                (BAD, GOOD, "SAME_QUESTION_SUPPORTED", "SUPPORTED"), (GOOD, BAD, "NEW_RETRY", "BLOCKED"),
                (BAD, BAD, "RETRY_AGAIN", "BLOCKED"), (BAD, "ask-once", "DIFFERENT_PATH", "HOLD"),
                (BAD, "by-evidence", "DIFFERENT_PATH", "SUPPORTED"), (GOOD, GOOD, "NO_PRIOR_RETRY", "SUPPORTED")):
            report = group(case, first, done, rules=(a, b))
            row = report["change"]["rows"][keys(report)[1]]
            self.assertEqual((row["retry_check"], row["runs"][1]["status"]), (expected, status))
            self.assertTrue(report["review"])
            if b == "ask-once":
                self.assertEqual(report["change"]["edges"][0]["effects"][1]["effect"], "NOT_REACHED")
        for turn in (3, 6):
            unknown = desk.begin(case, turn, "both")
            testing = group(case, unknown)["change"]
            self.assertEqual(testing["edges"], [])
            self.assertEqual([r["reason"] for r in next(iter(testing["rows"].values()))["runs"]],
                             ["NO_RECORDED_READ"] * 2)

    def test_desk_change_same_history_keeps_separate_engine_proofs_without_claiming_fresh_calls(self):
        case = self.desk_case()
        first = desk.begin(case, 2, "ticket")
        finished = desk.deliver(case, first, 2)
        replayed = desk.replay(case, {**finished["route"], "engines": ["python", "openjiuwen"]})
        report = group(case, replayed, first, finished, finished)
        self.assertEqual((report["counts"]["histories"], report["counts"]["copies"]), (2, 1))
        self.assertEqual(len(report["change"]["edges"]), 1)
        pins = report["change"]["proofs"]
        self.assertEqual(len(pins), 3)
        self.assertNotEqual(pins[digest(replayed)], pins[digest(finished)])
        self.assertEqual(report["change"]["sdk_calls"], 0)
        self.assertEqual(report["change"], group(case, first, finished, replayed)["change"])

    def test_desk_change_requires_a_registered_request_and_does_not_count_a_clue_as_delivery(self):
        board = self.desk_board()
        rows = open_for(board)
        before = board.doc
        respond(board, rows[1]["ticket"])
        ready = board.doc
        clue = desk.clarify(board.case, ready)
        report = group(board.case, before, ready, clue)
        data = report["change"]
        a, b, c = keys(report)
        self.assertIsNone(data["rows"][a])
        self.assertNotIn(digest(before), data["proofs"])
        self.assertNotIn("retest", batch.view.selected(report, 1, (board.path, board.pin)))
        edges = {(e["start"], e["end"]): e for e in data["edges"]}
        self.assertEqual(edges[a, b]["effects"], [])
        self.assertEqual([i["effect"] for i in edges[b, c]["effects"]], ["NO_NEW_ANSWER"] * 2)
        self.assertIsNone(edges[b, c]["delivery"])
        self.assertIn("申请未定位", batch.view.page(report, False, "").decode())

    def test_desk_change_saved_seven_keep_old_tasks_and_match_both_generated_commands(self):
        board = self.waiting_desk()
        out = board.folder.parent / "复测 seven"
        with patch.object(batch.handoff, "rebuild", wraps=batch.handoff.rebuild) as rebuild:
            saved = call(self, 2, "desk-review", "--example-case", *board.pair, "--out", out, "--retest")
        self.assertEqual(rebuild.call_count, 1)
        self.assertEqual(saved["new_refund_attempts"] + saved["provider_requests"] + saved["sdk_calls_this_command"], 0)
        report = saved["report"]
        self.assertEqual(report["schema"], change.SCHEMA)
        self.assertEqual(report["counts"]["needs_review"], 2)
        self.assertEqual(report["entries"][6]["copy_of"], 2)
        self.assertEqual(len(report["change"]["edges"]), 4)
        self.assertEqual(len(report["change"]["proofs"]), 6)
        checked = call(self, 2, *cli(saved["check"]), "--select", "2")
        self.assertEqual(checked["report"], report)
        self.assertNotIn("resume", checked["selected"])
        proof = report["change"]["proofs"][report["entries"][1]["record_sha256"]]
        for code, expected, command in zip((2, 0), proof["tests"], checked["selected"]["retest"], strict=True):
            single = call(self, code, *cli(command))
            self.assertEqual(single["test_sha256"], expected)
            self.assertEqual(digest(single["test"]["steps"][3]["paper"]), proof["question_sha256"])
        for page in ("index.html", "english.html"):
            text = (out / page).read_text("utf8")
            self.assertNotIn("<script", text)
            self.assertNotIn(str(out), text)
            self.assertIn(proof["question_sha256"], text)
            self.assertIn("--select 2", text)

    def test_desk_change_rejects_resealed_findings_and_stale_pages(self):
        board, file, packet = self.packet()
        out = board.folder.parent / "approved"
        saved = call(self, 2, "desk-review", "--entry", file, digest(packet),
                     "--retest", "ask-once", GOOD, "--out", out)
        check = cli(saved["check"])
        self.assertEqual(call(self, 2, *check)["report"]["change"]["rules"], ["ask-once", GOOD])
        self.assertEqual(call(self, 3, *check, "--retest")["reason"], "SAVED_RULES")
        raw = (out / "review.json").read_bytes()
        forged = deepcopy(saved["report"])
        item = forged["change"]["rows"][keys(forged)[0]]
        item["retry_check"] = "SAME_QUESTION_SUPPORTED"
        (out / "review.json").write_bytes(canonical(forged))
        self.assertEqual(call(self, 3, *check)["reason"], "WRONG_REVIEW")
        self.assertEqual(call(self, 3, *check[:-1], digest(forged))["reason"], "REVIEW_MISMATCH")
        forged["change"]["rules"] = []
        (out / "review.json").write_bytes(canonical(forged))
        self.assertEqual(call(self, 3, *check[:-1], digest(forged))["reason"], "REVIEW_RULES")
        (out / "review.json").write_bytes(raw)
        page = out / "english.html"
        content = page.read_bytes()
        self.assertIn(b"Handed over", content)
        page.write_bytes(content.replace(b"Handed over", b"Ledger okay"))
        self.assertEqual(call(self, 3, *check)["reason"], "REVIEW_CHANGED")
        self.assertEqual(file.read_bytes(), canonical(packet))

    def test_desk_change_distinguishes_original_clear_from_a_blocked_policy(self):
        board = self.waiting_desk()
        done = desk.begin(board.case, 2, "both")
        packet = batch.handoff.compose(board.pair, done, lambda: None)
        file = board.folder.parent / "clean.json"
        file.write_bytes(canonical(packet))
        args = ("desk-review", "--entry", file, digest(packet), "--retest")
        tested = call(self, 2, *args)
        self.assertFalse(tested["report"]["original_review"])
        self.assertTrue(tested["report"]["review"])
        self.assertTrue(tested["report"]["change"]["review"])
        text = terminal(self, *args, "--en", expected=2)
        self.assertIn("Retest includes blocked", text)
        self.assertIn("No open item", text)
        self.assertIn("No linked snapshots", batch.view.page(tested["report"], True, "").decode())
        good = call(self, 0, *args, GOOD, "by-evidence")
        self.assertFalse(good["report"]["change"]["review"])
        self.assertFalse(good["report"]["review"])
        self.assertNotIn("folder", good)
        pin = good["report"]["change"]["proofs"][digest(done)]["tests"][0]
        self.assertIn(pin, terminal(self, "desk-retest", file, digest(packet), "--rule", GOOD, expected=0))

    def test_desk_change_rejects_invalid_inputs_before_replaying_or_making_an_example(self):
        board, file, packet = self.packet()
        out = board.folder.parent / "never written"
        entry = ("--entry", file, digest(packet))
        for names in [(GOOD,), (GOOD, "not-a-rule"), (BAD, GOOD, BAD)]:
            error = call(self, 3, "desk-review", "--new", "--retest", *names, "--out", out)
            self.assertEqual(error["reason"], "REVIEW_RULES")
        with patch.object(change, "evaluate_record", side_effect=AssertionError("partial retest")):
            bad = call(self, 3, "desk-review", *entry, "--entry", file, "0" * 64, "--retest", "--out", out)
            self.assertEqual((bad["slot"], bad["reason"]), (2, "WRONG_TRANSFER"))
            self.assertNotIn("report", bad)
        for more in ((), ("--en",)):
            message = terminal(self, "desk-review", "--example-case", file, digest(packet), "--out", out, *more)
            self.assertIn("--entry", message)
            self.assertNotIn(str(file), message)
        self.assertFalse(out.exists())

    def test_desk_change_from_verified_folder_preserves_every_file_and_checks_pages_before_new_rules(self):
        board, file, packet = self.packet()
        source = board.folder.parent / "original"
        fresh = board.folder.parent / "new rules"
        old = call(self, 2, "desk-review", "--entry", file, digest(packet), "--out", source)
        before = hashes(source)
        args = ("desk-review", "--from-review", source, old["review_sha256"])
        self.assertIn(call(self, 3, *args, "--out", source / "more")["reason"],
                      ("OUTPUT_INSIDE_INPUT", "INSIDE_EVIDENCE"))
        with patch.object(batch.handoff, "rebuild", wraps=batch.handoff.rebuild) as rebuild:
            run = call(self, 2, *args, "--out", fresh)
        self.assertEqual(rebuild.call_count, 1)
        self.assertEqual(hashes(source), before)
        self.assertEqual(run["source_review_sha256"], old["review_sha256"])
        self.assertEqual(run["report"]["history_sha256"], old["report"]["history_sha256"])
        self.assertEqual(run["report"]["change"]["rules"], [BAD, GOOD])
        self.assertNotEqual(run["review_sha256"], old["review_sha256"])
        prior = hashes(fresh)
        switched = call(self, 2, "desk-review", "--from-review", fresh, run["review_sha256"], "--retest", GOOD, BAD)
        self.assertEqual(switched["report"]["change"]["rules"], [GOOD, BAD])
        self.assertNotIn("folder", switched)
        self.assertEqual(hashes(fresh), prior)
        page = source / "index.html"
        page.write_bytes(page.read_bytes().replace(b"RunProof", b"RunPr00f"))
        with patch.object(change, "evaluate", side_effect=AssertionError("old pages were not verified")):
            self.assertEqual(call(self, 3, *args)["reason"], "REVIEW_CHANGED")

    def test_desk_change_preflights_styles_and_catches_changed_sources_before_writing(self):
        board, file, packet = self.packet()
        out = board.folder.parent / "incomplete"
        with patch.object(batch.view, "style", side_effect=["css", ValueError("REVIEW_STYLE")]):
            error = call(self, 3, "desk-review", "--new", "--retest", "--out", out)
        self.assertEqual(error["reason"], "REVIEW_STYLE")
        original = change.evaluate

        def altered(*args):
            comparison = original(*args)
            file.write_bytes(b"{}")
            return comparison

        with patch.object(change, "evaluate", side_effect=altered):
            bad = call(self, 3, "desk-review", "--entry", file, digest(packet), "--retest", "--out", out)
        self.assertEqual((bad["reason"], bad["slot"]), ("TRANSFER_CHANGED", 1))
        self.assertFalse(out.exists())
