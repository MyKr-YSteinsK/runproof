"""Original-path evidence, later and hidden failures, and independent retests of a sealed diagnosis."""
from copy import deepcopy
from pathlib import Path
from shutil import copytree
from types import SimpleNamespace
from unittest.mock import patch

from ci.refund_desk_clue_checks import act
from ci.refund_desk_coach_checks import basis, client, identity, run
from ci.refund_desk_customer_checks import open_for, packet
from ci.refund_desk_diagnosis_checks import diagnose, missed_risk
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_desk_retest_checks import stream
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk_coach as host, refund_desk_regression as app
from integrations.openjiuwen.inquiry import desk_coach as coach, desk_diagnosis as diagnosis
from integrations.openjiuwen.inquiry import desk_regression as regression, refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def revise(inputs, sources, number, rule, *, answer=None, nonce="4" * 32):
    panel = diagnosis.build(sources)
    candidate = run(inputs, [rule], nonce=regression.round_id(panel, number, nonce), respond=answer)
    return regression.build(panel, sources, number, candidate, nonce, *inputs[:2], {}, respond=answer)


def retest(summary, number, *mode):
    return ["desk-coach", "--retest", *identity(summary), "--program", number, *mode]


def exercise(test):
    board = test.waiting_desk()
    act(board, "deliver", item=5)
    local = board.folder.parent
    lab = call(test, 2, "desk-lab", "--entry", *packet(board, "交接"), "--out", local / "lab")
    args = ["desk-coach", "--lab", *identity(lab)]
    original = call(test, 2, *args, "--out", local / "source")
    panel = call(test, 2, *diagnose(original), "--out", local / "复测 入口")
    return local, args, panel


class DeskRegressionChecks:
    def test_desk_regression_does_not_credit_the_reviewer_or_a_later_retry_as_a_repair(self):
        inputs = basis(self.desk_case())
        sources = [run(inputs)]
        before = digest(sources)
        late = revise(inputs, sources, 1, coach.LATE)
        self.assertEqual(digest(sources), before)
        self.assertEqual(late["counts"]["records"], 3)
        self.assertEqual(late["files"], 4)
        self.assertEqual([r["change"] for r in late["rows"]], ["PENDING", "LATER_RETRY", "LATER_RETRY"])
        self.assertEqual(late["rows"][1]["slots"], [2, 4])
        self.assertEqual(late["rows"][1]["positions"], [])
        for row in late["rows"][1:]:
            self.assertEqual(row["prior_block"]["action"], "state")
            self.assertEqual(row["after"]["turn"], row["before"]["turn"] + 1)
            self.assertEqual((row["after"]["status"], row["after"]["continued"]), ("BLOCKED", "SUPPORTED"))
        self.assertEqual(late["counts"]["gained"], 0)
        repaired = revise(inputs, sources, 1, "receipts-first")
        self.assertEqual(repaired["counts"]["changes"]["REACHED_SUPPORTED"], 2)
        self.assertEqual(repaired["counts"]["gained"], 2)
        self.assertFalse(repaired["outside"] or repaired["inspect"])
        self.assertTrue(repaired["review"])

    def test_desk_regression_requires_the_action_prefix_even_after_the_same_facts_rejoin(self):
        inputs = basis(self.desk_case())
        sources = [run(inputs)]
        other = revise(inputs, sources, 2, "by-evidence")
        self.assertEqual(other["counts"]["changes"]["AVOIDED_SUPPORTED"], 2)
        for record in other["rows"][1:]:
            self.assertEqual(record["prior_block"]["route"], "REJOINED")
            self.assertIsNone(record["prior_block"]["action"])
        first, next_step, last = other["positions"]
        self.assertEqual(first["comparison"], "CHANGED")
        self.assertEqual(next_step["after"]["visit"]["route"], "BYPASSED")
        self.assertEqual(last["turn"], 3)
        self.assertEqual(last["comparison"], "NOT_COMPARABLE")
        self.assertEqual(last["after"]["visit"]["route"], "REJOINED")
        self.assertEqual(last["after"]["visit"]["split"]["turn"], 1)
        self.assertEqual(last["after"]["single"]["action"], "rolled_back")
        self.assertFalse(other["supplements"])
        same = revise(inputs, sources, 4, "by-evidence")
        self.assertEqual(same["positions"][-1]["before"]["visit"]["route"], "REJOINED")
        self.assertEqual(same["positions"][-1]["comparison"], "NOT_COMPARABLE")

    def test_desk_regression_uses_isolated_answers_without_inventing_an_actual_retry(self):
        inputs = basis(self.desk_case())
        peers = [client("always-hold"), client("by-evidence"), missed_risk, client(coach.LATE),
                 client(coach.MEMORY), client("receipts-first")]
        sources = [run(inputs, [coach.EXTERNAL], respond=f, nonce=str(i) * 32) for i, f in enumerate(peers)]
        result = revise(inputs, sources, 2, coach.EXTERNAL, answer=missed_risk)
        self.assertEqual(result["counts"]["changes"], {"PENDING": 1, "STILL_SUPPORTED": 2})
        self.assertEqual(result["counts"]["isolated"], {"NEW_BLOCK": 2})
        self.assertEqual((result["inspect"], result["outside"]), ([2, 3], [2]))
        self.assertEqual(len(result["positions"]), 4)
        one, = [q for q in result["positions"] if q["kind"] == "ISOLATED"]
        self.assertEqual(one["comparison"], "CHANGED")
        self.assertEqual([one[k]["single"]["origin"] for k in ("before", "after")], ["MISSED"] * 2)
        self.assertEqual(one["after"]["single"]["reason"], "RETRY_FORBIDDEN")
        self.assertIsNone(one["after"]["visit"])
        self.assertFalse(result["supplements"])

    def test_desk_regression_equal_totals_cannot_cancel_a_new_block_outside_the_shortlist(self):
        inputs = basis(self.desk_case())

        def answering(require_contact, fail):
            def respond(q):
                action = coach.participant("receipts-first")(q)["action"]
                if action == "rolled_back" and bool(q["view"]["answers"]) == require_contact:
                    action = fail
                return sheet.propose(q, action)
            return respond

        old = run(inputs, [coach.EXTERNAL], respond=answering(False, "retry"))
        panel = [old, run(inputs, ["by-evidence"], nonce="7" * 32)]
        for action, reason in (("retry", "RETRY_FORBIDDEN"), ("confirmed", "UNSUPPORTED_PROPOSAL"),
                               ("hold", "AGENT_STOPPED")):
            report = revise(inputs, panel, 1, coach.EXTERNAL, answer=answering(True, action))
            self.assertEqual(report["counts"]["positions"], {"SAME": 1})
            self.assertEqual([report["counts"][k] for k in ("gained", "lost", "supported_before", "supported_after")],
                             [1, 1, 1, 1])
            self.assertEqual(report["outside"], [2])
            _, lost, gained = report["rows"]
            self.assertEqual(lost["change"], "LOST_SUPPORT")
            self.assertEqual((lost["slots"], lost["after"]["reason"]), ([2, 4], reason))
            self.assertEqual(gained["change"], "REACHED_SUPPORTED")
            self.assertFalse(report["writes_authorized"] or report["refund_attempts"])

    def test_desk_regression_empty_selection_preserves_shared_wrong_claims_and_unanswered_positions(self):
        inputs = basis(self.desk_case())

        def wrong(q):
            return sheet.propose(q, "confirmed")

        sources = [run(inputs, [coach.EXTERNAL], nonce=k * 32, respond=wrong) for k in ("1", "2")]
        common = revise(inputs, sources, 1, coach.EXTERNAL, answer=wrong)
        self.assertEqual((common["positions"], common["supplements"]), ([], []))
        self.assertEqual(common["counts"]["changes"], {"SHARED_BLOCK": 3})
        self.assertEqual(common["counts"]["isolated"], {"SHARED_BLOCK": 5})
        self.assertEqual(common["counts"]["attention"], {"RISK": 3})
        pending = revise(inputs, sources, 1, "always-hold")
        self.assertEqual(pending["counts"]["changes"], {"BLOCK_TO_WAIT": 3})
        self.assertEqual(pending["counts"]["gained"], 0)
        missing = revise(inputs, [run(inputs)], 2, "always-hold")
        self.assertEqual(missing["counts"]["isolated"]["NOT_RETESTED"], 1)
        self.assertEqual(missing["counts"]["isolated"]["NOT_BLOCKED"], 1)
        self.assertEqual(len(missing["supplements"]), 1)
        self.assertEqual(missing["positions"][-1]["after"]["single"]["origin"], "SUPPLEMENT")

    def test_desk_regression_standalone_replay_rejects_a_repeated_round_in_either_part_of_a_pair(self):
        local, args, original = exercise(self)
        runs = [call(self, 2, *args, "--rule", r, "--out", local / str(i))
                for i, r in enumerate((coach.MEMORY, coach.LATE, "always-hold"))]
        pair = call(self, 2, "desk-coach", "--compare", *identity(runs[1]), *identity(runs[2]), "--out", local / "pair")
        panel = call(self, 2, *diagnose(pair), "--out", local / "two")
        failed = local / "not saved"
        for source in runs[1:]:
            attempt = retest(panel, 1, "--candidate", *identity(source))
            self.assertEqual(call(self, 3, *attempt, "--out", failed)["reason"], "COACH_DUPLICATE")
        self.assertEqual(call(self, 3, *retest(original, 2, "--candidate", *identity(pair)))["reason"],
                         "COACH_SINGLE_RUN")
        review = strict((local / "lab/review/review.json").read_bytes())
        other = call(self, 2, "desk-coach", "--review", local / "lab/review", digest(review),
                     "--rule", "always-hold", "--out", local / "other")
        self.assertEqual(call(self, 3, *retest(panel, 1, "--candidate", *identity(other)))["reason"],
                         "COACH_DIFFERENT_LAB")
        for n in (-1, 0, 3):
            self.assertEqual(call(self, 3, *retest(panel, n, "--rule", "by-evidence"))["reason"], "REGRESSION_PROGRAM")
        self.assertEqual(call(self, 3, *retest(panel, 1))["reason"], "REGRESSION_MODE")
        self.assertEqual(call(self, 3, *args, "--program", 1)["reason"], "REGRESSION_MODE")
        self.assertFalse(failed.exists())
        result = call(self, 2, *retest(panel, 1, "--candidate", *identity(runs[0])), "--out", local / "ok")
        self.assertEqual(result["report"]["mode"], "IMPORT")
        self.assertEqual(call(self, 2, *cli(result["check"]))["report"], result["report"])

    def test_desk_regression_does_not_treat_a_missing_imported_answer_as_a_new_probe(self):
        local, args, panel = exercise(self)
        hold = call(self, 2, *args, "--rule", "always-hold", "--out", local / "hold")
        original = hashes(local / "复测 入口")
        existing = call(self, 2, *retest(panel, 2, "--candidate", *identity(hold)), "--out", local / "import")
        saved = call(self, 2, *retest(panel, 2, "--rule", "always-hold"), "--out", local / "fresh")
        a, b = existing["report"], saved["report"]
        self.assertIsNone(a["nonce"])
        self.assertEqual(a["supplements"], [])
        self.assertIsNone(a["positions"][-1]["after"]["single"])
        self.assertEqual(a["rows"][0]["isolated_blocks"][-1]["change"], "NOT_RETESTED")
        self.assertEqual(b["positions"][-1]["after"]["single"]["origin"], "SUPPLEMENT")
        self.assertEqual(b["positions"][-1]["comparison"], "NOT_COMPARABLE")
        self.assertEqual([x["turn"] for x in b["positions"]], [3, 4, 5])
        self.assertEqual([x["after"]["single"]["origin"] for x in b["positions"]],
                         ["SUPPLEMENT", "MISSED", "SUPPLEMENT"])
        self.assertEqual([x["question"]["turn"] for x in b["supplements"]], [3, 5])
        self.assertEqual(a["rows"][0]["after"], b["rows"][0]["after"])
        self.assertEqual(original, hashes(local / "复测 入口"))
        self.assertEqual(Path(existing["folder"], "candidate.json").read_bytes(), canonical(hold["report"]))
        moved = copytree(local / "fresh", local / "复测 移交")
        before = hashes(local)
        check = ("desk-coach", "--check", moved, saved["report_sha256"])
        with patch.object(host.sdk, "run", side_effect=AssertionError("unexpected SDK")), \
                patch.object(host, "collect", side_effect=AssertionError("contacted a participant")):
            result = call(self, 2, *check)
            self.assertEqual(result["report"], b)
            self.assertEqual(result["status"], "REGRESSION_CHECKED")
            self.assertIn("补问", terminal(self, *check, expected=2))
            self.assertIn("Supplement", terminal(self, *check, "--en", expected=2))
        self.assertEqual(hashes(local), before)

    def test_desk_regression_external_supplement_uses_a_fresh_session_after_the_full_conversation(self):
        local, _, panel = exercise(self)
        target = local / "stdio"
        cmd = retest(panel, 2, "--out", target)
        # Observe the exact public prompts a trusted participant must answer, then use the real line protocol.
        request, lines = [], []

        def respond(_, __, prompt):
            request.append({"prompt": prompt, "prompt_sha256": digest(prompt)})
            reply = sheet.propose(prompt, "hold")
            lines.append(canonical({"reply": reply, "reply_sha256": digest(reply)}) + b"\n")
            return reply

        with patch.object(app, "uuid4", return_value=SimpleNamespace(hex="4" * 32)):
            with patch.object(host.single, "stream_answer", respond):
                expected, _ = stream(self, 2, b"", *retest(panel, 2, "--out", local / "reference"))
            # One live and one cold hold. The original lab already asks step 4. Only 3 and 5 need new probes.
            self.assertEqual([q["prompt"]["turn"] for q in request], [1, 1, 4, 3, 5])
            self.assertEqual(len({q["prompt"]["session"] for q in request}), 5)
            self.assertEqual([q["prompt"] for q in request[-2:]],
                             [one["question"] for one in expected["report"]["supplements"]])
            for entries in (lines[:-1], lines[:-1] + lines[:1], lines + lines[-1:]):
                stopped, _ = stream(self, 3, b"".join(entries), *cmd)
                self.assertEqual(stopped["status"], "COACH_STOPPED")
                self.assertFalse(target.exists())
            saved, sent = stream(self, 2, b"".join(lines), *cmd)
            self.assertEqual(request, sent)
            self.assertEqual(saved["report"], expected["report"])
        with patch.object(host.single, "stream_answer", side_effect=AssertionError("participant called")):
            self.assertEqual(call(self, 2, *cli(saved["check"]))["report"], saved["report"])
        self.assertFalse(saved["provider_requests"] or saved["new_refund_attempts"])

    def test_desk_regression_rebuilds_the_original_selection_candidate_and_missing_probe(self):
        local, _, panel = exercise(self)
        folder = local / "checked"
        result = call(self, 2, *retest(panel, 2, "--rule", "always-hold", "--out", folder))
        check = cli(result["check"])
        for name in ("source-01.json", "candidate.json", "diagnosis.json", "index.html",
                     "review/handoff-01.json", "a/report.json", "b/report.json"):
            path = folder / name
            raw = path.read_bytes()
            path.write_bytes(raw + b" ")
            self.assertEqual(call(self, 3, *check)["status"], "COACH_STOPPED")
            path.write_bytes(raw)
        extra = folder / "extra"
        extra.write_bytes(b"1")
        self.assertEqual(call(self, 3, *check)["reason"], "UNEXPECTED_FILE")
        extra.unlink()
        source = folder / "candidate.json"
        raw = source.read_bytes()
        source.unlink()
        self.assertEqual(call(self, 3, *check)["component"], "candidate.json")
        source.write_bytes(raw)
        for field in ("candidate", "diagnosis", "supplements", "positions", "rows", "program"):
            with self.subTest(field=field):
                changed = deepcopy(result["report"])
                if field in ("candidate", "diagnosis"):
                    item = folder / (field + ".json")
                    original = item.read_bytes()
                    doc = strict(original)
                    if field == "candidate":
                        doc["programs"][0]["rows"][0]["singles"][0]["reply"]["action"] = "retry"
                    else:
                        doc["plan"]["selected"] = []
                    item.write_bytes(canonical(doc))
                    changed[field + "_sha256"] = digest(doc)
                elif field == "program":
                    changed[field] = 1
                elif field == "rows":
                    changed[field][0]["after"]["status"] = "SUPPORTED"
                else:
                    changed[field] = []
                (folder / "report.json").write_bytes(canonical(changed))
                self.assertEqual(call(self, 3, *check[:-1], digest(changed))["status"], "COACH_STOPPED")
                if field in ("candidate", "diagnosis"):
                    item.write_bytes(original)
        (folder / "report.json").write_bytes(canonical(result["report"]))
        self.assertEqual(call(self, 2, *check)["report"], result["report"])

    def test_desk_regression_stops_when_original_changes_around_an_exchange_or_a_save(self):
        local, _, panel = exercise(self)
        entry = Path(panel["folder"]) / "index.html"
        original = entry.read_bytes()
        target = local / "stopped"

        def replace_file(_, __, prompt):
            entry.write_bytes(b"changed")
            return sheet.propose(prompt, "hold")

        with patch.object(host.single, "stream_answer", replace_file):
            result, _ = stream(self, 3, b"", *retest(panel, 1, "--out", target))
        self.assertEqual(result["component"], "index.html")
        self.assertFalse(target.exists())
        entry.write_bytes(original)
        write = host.io.write_new

        def change(path, raw):
            write(path, raw)
            if path == target / "index.html":
                entry.write_bytes(b"changed")

        with patch.object(host.io, "write_new", change):
            stopped = call(self, 3, *retest(panel, 2, "--rule", "receipts-first", "--out", target))
        self.assertEqual((stopped["component"], stopped["next"]), ("index.html", "CHECK_LAST_SAVE"))
        before = hashes(target)
        self.assertEqual(call(self, 2, *cli(stopped["inspect"]))["status"], "REGRESSION_CHECKED")
        self.assertEqual(before, hashes(target))

    def test_desk_regression_unlocated_handoff_asks_nothing_and_never_claims_success(self):
        board = self.waiting_desk()
        open_for(board)
        local = board.folder.parent
        source = call(self, 2, "desk-coach", "--entry", *packet(board, "位置"), "--out", local / "base")
        panel = call(self, 2, *diagnose(source), "--out", local / "list")
        result, prompts = stream(self, 2, b"", *retest(panel, 1, "--out", local / "retest"))
        self.assertEqual(prompts, [])
        self.assertEqual(result["report"]["counts"]["changes"], {"UNLOCATED": 1})
        self.assertEqual(result["report"]["rows"][0]["follow_up"], {"kind": "LOCATE"})
        self.assertTrue(result["report"]["review"])
        self.assertEqual(call(self, 2, *cli(result["check"]))["report"], result["report"])
