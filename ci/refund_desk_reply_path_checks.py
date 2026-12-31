"""Judge statements against the chosen conversation, preserving both evidence time and ownership."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from shutil import copytree
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ci.refund_desk_bench_checks import stream, verified
from ci.refund_desk_clue_checks import act
from ci.refund_desk_coach_checks import identity, run
from ci.refund_desk_customer_checks import open_for, packet
from ci.refund_desk_lab_checks import submit
from ci.refund_desk_recovery_checks import terminal
from ci.refund_desk_reply_checks import attach, build, sheet
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk as host, refund_desk_coach as replay, refund_desk_reply as app
from integrations.openjiuwen.inquiry import desk_coach as coach, desk_probe as probe
from integrations.openjiuwen.inquiry import desk_reply_path as paths, refund_desk as desk, refund_sheet
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def practice(case, *docs, respond=None):
    pair = verified(case, *docs)
    data = replay.bundle.examples(*pair, [], lambda: None, {})
    lab, paper = probe.build(*pair, data.a, data.b, "d" * 32, examples=True)
    rules = [coach.EXTERNAL] if respond else coach.EXAMPLES
    return pair[1], run((*pair, lab, paper, None), rules, respond=respond)


def frame(answer):
    return canonical({"reply": answer, "reply_sha256": digest(answer)}) + b"\n"


def immediately(prompt):
    return refund_sheet.propose(prompt, "retry")


class DeskPathReplyChecks:
    def test_desk_route_reply_reorders_reads_without_reordering_proof_or_citing_a_future_outcome(self):
        case = self.desk_case()
        doc = desk.begin(case, 4, "both")
        items, replayed = practice(case, doc, doc)
        saved = canonical([doc, replayed])
        route = paths.Selection(replayed, 3, False)
        result, paper = build(items, selection=route)
        self.assertEqual(result["schema"], paths.SCHEMA)
        self.assertEqual(result["route"]["program_sha256"], digest(route.chosen))
        row, = result["rows"]
        self.assertEqual(row["slots"], [1, 2])
        points = row["points"]
        self.assertEqual([(p["event"]["action"], p["event"]["source_step"]) for p in points],
                         [("receipts", 2), ("state", 1), ("confirmed", None)])
        self.assertEqual([p["checks"]["posted"]["verdict"] for p in points], ["UNKNOWN", "UNKNOWN", "SUPPORTED"])
        self.assertEqual([p["checks"]["receipt"]["step"] for p in points], [1, 1, 1])
        self.assertEqual([[f["status"] for f in p["copy"] if f["status"] != "SUPPORTED"] for p in points],
                         [["OMITTED"], ["WRONG_STEP"], ["WRONG_STEP"]])
        self.assertEqual(result["counts"]["copy_flags"], 3)
        self.assertTrue(all(p["checks"]["retry"]["verdict"] == "NO_AUTHORITY" for p in points))
        for i, q in enumerate(paper["questions"], 1):
            self.assertEqual(set(q), {"token", "amount_fen", "originals", "unmatched", "events"})
            self.assertEqual(len(q["events"]), i)
            self.assertEqual(q["events"][0], {"step": 1, "action": "receipts", "outcome": "receipts", "count": 1})
        for secret in ("source_step", "actor", "copy", "checks", "session", "request", "interception",
                       digest(doc), digest(replayed), replayed["round"], case.row(4)["request"]):
            self.assertNotIn(secret, canonical(paper).decode())
        fresh, isolated = build(items, selection=route, at=[2, 1])
        self.assertEqual(len(isolated["questions"]), 1)
        self.assertEqual(isolated["questions"][0]["events"], paper["questions"][0]["events"])
        self.assertNotIn("confirmed", canonical(isolated).decode())
        self.assertEqual(fresh["counts"]["copy_flags"], 1)
        wrong = sheet(paper, {2: [("receipt", 2)], 3: [("receipt", 2), ("posted", 3)]})
        fixed = sheet(paper, {1: [("receipt", 1)], 2: [("receipt", 1)], 3: [("posted", 3), ("receipt", 1)]})
        graded, _ = build(items, selection=route, responses=[wrong, fixed])
        self.assertEqual(graded["comparison"]["cleared_flags"], [1, 2, 3])
        self.assertEqual(graded["received"][1]["counts"]["supported"], 4)
        self.assertEqual(graded["basis_sha256"], digest(result))
        self.assertTrue(graded["review"])  # Other programs in the original replay still require review.
        other, ordered = build(items, selection=paths.Selection(replayed, 4, False))
        self.assertEqual(other["counts"]["copy_flags"], 0)
        self.assertEqual(ordered["questions"][0]["events"][0]["action"], "state")
        with self.assertRaisesRegex(ValueError, "REPLY_STEP"):
            build(items, selection=route, at=[2, 1], responses=[sheet(isolated, {1: [("receipt", 2)]})])
        self.assertEqual(canonical([doc, replayed]), saved)

    def test_desk_route_reply_actor_can_cite_inherited_reads_but_cannot_answer_before_intervention(self):
        case = self.desk_case()
        rollback = desk.begin(case, 5, "both")
        items, played = practice(case, rollback)
        for program, n in ((1, 2), (2, 3)):
            chosen = paths.Selection(played, program, False)
            reviewer = paths.Selection(played, program, True)
            base, asked = build(items, selection=chosen)
            later, revised = build(items, selection=reviewer)
            a, b = base["rows"][0], later["rows"][0]
            self.assertEqual(a["route"]["interception"], b["route"]["interception"])
            self.assertEqual(a["route"]["stopped"]["action"], "retry")
            self.assertEqual(len(asked["questions"]), n - 1)
            self.assertEqual(len(revised["questions"]), 4 - n)
            self.assertEqual(later["counts"]["shared"], n - 1)
            self.assertEqual([p["event"] for p in b["points"][:n-1]], [p["event"] for p in a["points"]])
            self.assertFalse(any("number" in p for p in b["points"][:n-1]))
            self.assertTrue(all(p["checks"]["rolled_back"]["verdict"] == "UNKNOWN" for p in a["points"]))
            self.assertEqual([x["action"] for x in revised["questions"][-1]["events"]],
                             ["receipts", "state", "rolled_back"])
            self.assertEqual(b["points"][-1]["checks"]["rolled_back"]["step"], 3)
            self.assertEqual(b["points"][n-1]["event"]["actor"], "reviewer")
            self.assertNotIn("retry", canonical(revised).decode())
            for path, step in ((chosen, n), (reviewer, n - 1), (reviewer, 4)):
                with self.assertRaisesRegex(ValueError, "REPLY_POSITION"):
                    build(items, selection=path, at=[1, step])
            self.assertNotEqual(b["route"]["interception"]["prompt_sha256"], b["points"][n-1]["event"]["prompt_sha256"])
        absent, empty = build(items, selection=paths.Selection(played, 3, True))
        self.assertIsNone(empty)
        self.assertEqual(absent["rows"][0]["route"], {"shared": 0, "status": "NO_HANDOVER"})
        self.assertEqual(absent["counts"]["unlocated"], 0)

    def test_desk_route_reply_keeps_waiting_matching_duplicate_refused_and_diverging_answers_apart(self):
        case = self.desk_case()
        start = desk.begin(case, 5, "ticket")
        waiting = desk.deliver(case, start, 4)
        correct = desk.deliver(case, waiting, 5)
        duplicate = desk.deliver(case, waiting, 4)
        refused = desk.deliver(case, waiting, "declined")
        items, played = practice(case, waiting, correct, duplicate, refused, correct, respond=immediately)
        before, paper = build(items, selection=paths.Selection(played, 1, False))
        self.assertIsNone(paper)
        self.assertEqual(before["counts"]["without_turn"], 4)
        self.assertTrue(all(r["route"]["status"] == "BLOCKED" and not r["points"] for r in before["rows"]))
        self.assertTrue(all(not c["new"] for c in before["rows"][0]["supplements"]))
        paths_after = paths.Selection(played, 1, True)
        report, public = build(items, selection=paths_after)
        old, good, repeated, refusal = report["rows"]
        self.assertEqual(len(old["points"]), 1)
        self.assertEqual(old["route"]["stopped"]["step"], 2)
        self.assertEqual(old["route"]["reason"], "NO_RECORDED_ANSWER")
        self.assertEqual(good["slots"], [2, 5])
        links = {s["delivery"]: s for s in old["supplements"]}
        self.assertEqual(set(links), {"match", "copy", "declined"})
        self.assertEqual({s["step"] for s in links.values()}, {2})
        self.assertEqual(links["match"]["new"], [{"claim": "rolled_back", "step": 5}])
        self.assertEqual(links["match"]["slots"], [2, 5])
        self.assertEqual(links["declined"]["new"], [])
        self.assertEqual(links["copy"]["new"], [])
        self.assertEqual(len(public["questions"][0]["events"]), 1)
        self.assertEqual([r["points"][-1]["event"]["action"] for r in (repeated, refusal)], ["hold", "hold"])
        self.assertTrue(report["review"])
        with self.assertRaisesRegex(ValueError, "REPLY_POSITION"):
            build(items, selection=paths_after, at=[1, 2])
        # Same original records. Changing even the interception invalidates attribution across the branch.
        source, _ = verified(case, waiting, correct)
        left, right = [paths.comparison_path(r, True) for r in paths_after.chosen["rows"][:2]]
        left["interception"][1] = "confirmed"
        change = paths.effect(source["paths"], old["path"], good["path"], left, right, good)
        self.assertEqual((change["effect"], change["new"]), ("UNALIGNED", []))

    def test_desk_route_reply_gap_is_not_a_hold_and_a_hold_cannot_borrow_a_real_finding(self):
        case = self.desk_case()
        missing, posted = [desk.begin(case, n, "both") for n in (6, 4)]
        items, full = practice(case, missing)
        gapped, nothing = build(items, selection=paths.Selection(full, 3, False))
        self.assertIsNone(nothing)
        self.assertEqual(gapped["rows"][0]["route"]["reason"], "NO_RECORDED_READ")
        known, state = build(items, selection=paths.Selection(full, 4, False))
        self.assertEqual([q["events"][-1]["outcome"] for q in state["questions"]], ["state_unavailable", "hold"])
        self.assertEqual(known["rows"][0]["route"]["status"], "HOLD")
        held, run_a = practice(case, posted, respond=lambda q: refund_sheet.propose(q, "hold"))
        early, one = build(held, selection=paths.Selection(run_a, 1, False))
        point, = early["rows"][0]["points"]
        self.assertEqual(one["questions"][0]["events"], [{"action": "hold", "outcome": "hold", "step": 1}])
        self.assertEqual(point["checks"]["posted"], {"verdict": "UNKNOWN", "step": None})
        self.assertIsNone(point["event"]["source_step"])
        with self.assertRaisesRegex(ValueError, "REPLY_ROUTE"):
            build(items, selection=paths.Selection(run_a, 1, False))
        for program, owner in ((False, False), (1, 1), (0, False), (2, True)):
            with self.assertRaisesRegex(ValueError, "REPLY_PROGRAM"):
                paths.Selection(run_a, program, owner)

    def test_desk_route_reply_does_not_reuse_an_answer_for_the_same_evidence_or_another_round(self):
        case = self.desk_case()
        doc = desk.begin(case, 4, "both")
        items, played = practice(case, doc)
        route = paths.Selection(played, 3, False)
        _, public = build(items, selection=route)
        _, other = build(items, selection=paths.Selection(played, 1, False))
        _, subset = build(items, selection=route, at=[1, 1])
        _, original = build(items)
        _, next_round = app.reply.build(items, "9" * 32, selection=route, progress={})
        self.assertEqual([q["events"] for q in public["questions"]], [q["events"] for q in other["questions"]])
        for wrong in (original, other, next_round, subset):
            with self.assertRaisesRegex(ValueError, "REPLY_PAPER"):
                build(items, selection=route, responses=[sheet(wrong, {})])
            changed = sheet(public, {})
            changed["answers"][0] = sheet(wrong, {})["answers"][0]
            with self.assertRaisesRegex(ValueError, "REPLY_ORDER"):
                build(items, selection=route, responses=[changed])
        changed = deepcopy(played)
        changed["programs"][2]["rows"][0]["test"]["steps"][0]["source_step"] = 1
        with self.assertRaisesRegex(ValueError, "REPLY_SOURCE"):
            build(items, selection=paths.Selection(changed, 3, False))

    def test_desk_route_reply_stream_stops_before_the_next_question_if_an_answer_or_source_is_wrong(self):
        case = self.desk_case()
        items, played = practice(case, desk.begin(case, 4, "both"))
        report, paper = build(items, selection=paths.Selection(played, 3, False))
        first, second, _ = sheet(paper, {})["answers"]
        public = [dict(prompt=q, prompt_sha256=digest(q)) for q in paper["questions"]]
        bad_step = {**first, "claims": [{"claim": "receipt", "step": 2}]}
        for raw, reason, n in ((b"", "CHECK_REPLY_LINE", 1), (b"x" * 4097, "CHECK_REPLY_LINE", 1),
                               (frame(second), "REPLY_ORDER", 1), (frame(first) * 2, "REPLY_ORDER", 2),
                               (frame(bad_step), "REPLY_STEP", 1), (frame(first), "CHECK_REPLY_LINE", 2)):
            output, progress = BytesIO(), {}
            with self.assertRaisesRegex(ValueError, reason):
                app.exchange((BytesIO(raw), output), SimpleNamespace(guard=lambda: None), report, paper, progress)
            self.assertEqual([strict(line) for line in output.getvalue().splitlines()], public[:n])
            self.assertEqual((progress["answer"], progress["slot"], progress["step"]), (n, 1, n))
        output = BytesIO()
        source = SimpleNamespace(guard=Mock(side_effect=[None, ValueError("TRANSFER_CHANGED")]))
        with self.assertRaisesRegex(ValueError, "TRANSFER_CHANGED"):
            app.exchange((BytesIO(frame(first)), output), source, report, paper, {})
        self.assertEqual(output.getvalue(), canonical(public[0]) + b"\n")

    def test_desk_route_reply_preview_changes_only_the_selected_path_and_checks_the_snapshot(self):
        board = self.waiting_desk()
        pin = board.action_pin()
        act(board, "deliver", item=5)
        frozen = board.snapshot(), hashes(board.folder)
        for program, reviewer, total in ((1, False, 3), (1, True, 2), (2, True, 1), (3, False, 5), (4, True, 0)):
            raw = act(board, "retest", reply=True, program=program, reviewer=reviewer)
            info = strict(raw["reply"].encode())
            self.assertEqual(raw["sha256"], digest(info))
            self.assertEqual(info["report"]["route"]["program_sha256"], digest(info["program"]))
            self.assertEqual(info["program"]["rule"], coach.EXAMPLES[program - 1])
            self.assertEqual(set(info["records"]), {board.pin})
            self.assertEqual(info["report"]["counts"]["questions"], total)
            self.assertEqual(info["report"]["route"]["reviewer"], reviewer)
        with self.assertRaisesRegex(host.server.Rejected, "STALE_RECORD"):
            board.command({"op": "retest", "expect": pin, "reply": True, "program": 1, "reviewer": True})
        for extra in ({"program": True, "reviewer": False}, {"program": 2}, {"reviewer": True},
                      {"program": 1, "reviewer": 1}, {"program": 5, "reviewer": False},
                      {"program": 1, "reviewer": True, "coach": True}):
            with self.assertRaises(host.server.Rejected):
                act(board, "retest", reply=True, **extra)
        self.assertEqual((board.snapshot(), hashes(board.folder)), frozen)

    def test_desk_route_reply_unlocated_handoff_never_presents_a_question_or_invents_a_block(self):
        board = self.waiting_desk()
        open_for(board)
        root = board.folder.parent
        source = call(self, 2, "desk-coach", "--entry", *packet(board, "unlocated"), "--out", root / "replay")
        cmd = ("desk-reply", "--coach", *identity(source))
        self.assertEqual(call(self, 3, *cmd)["reason"], "REPLY_PROGRAM")
        self.assertEqual(call(self, 3, *cmd, "--program", 0)["reason"], "REPLY_PROGRAM")
        result = call(self, 2, *cmd, "--program", 1, "--reviewer", "--out", root / "no-replies")
        self.assertNotIn("questions", result)
        self.assertEqual(result["report"]["rows"][0]["route"], {"shared": 0, "status": "UNLOCATED"})
        self.assertEqual(result["report"]["counts"]["unlocated"], 1)
        self.assertEqual(call(self, 3, *attach(result), "--answers", *packet(board, "again"))["reason"], "REPLY_NO_QUESTIONS")

    def test_desk_route_reply_compared_handoff_rechecks_transcript_and_sheet_after_moving_without_sdk(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        root = board.folder.parent
        lab = call(self, 2, "desk-lab", "--entry", *packet(board, "official"), "--out", root / "same-lab")
        coach_cmd = ("desk-coach", "--lab", *identity(lab))
        first = call(self, 2, *coach_cmd, "--rule", coach.MEMORY, "--out", root / "one")
        second = call(self, 2, *coach_cmd, "--rule", "receipts-first", "--out", root / "two")
        both = call(self, 2, "desk-coach", "--compare", *identity(first), *identity(second), "--out", root / "both")
        before = hashes(root / "both")
        start = ("desk-reply", "--coach", *identity(both), "--program")
        test = call(self, 2, *start, 2, "--at", 1, 3, "--out", root / "isolated")
        self.assertEqual(test["report"]["route"]["rule"], "receipts-first")
        base = call(self, 2, *start, 1, "--reviewer", "--out", root / "reviewer")
        source = Path(base["folder"])
        saved = hashes(source)
        paper = strict(Path(base["questions"]).read_bytes())
        answer = sheet(paper, {2: [("rolled_back", 5)]})
        bad = submit(root / "too-early", sheet(paper, {1: [("rolled_back", 4)], 2: [("retry", 5)]}))
        good = submit(root / "exact", answer)
        pair = call(self, 2, *attach(base), "--answers", *bad, "--answers", *good, "--out", root / "paired")
        self.assertEqual(pair["report"]["comparison"]["cleared_flags"], [1, 2])
        data = b"".join(frame(a) for a in answer["answers"])
        streamed, seen = stream(self, 2, data, *attach(base), "--out", root / "streamed")
        self.assertEqual(streamed["streamed_this_command"], 2)
        self.assertEqual(streamed["report"]["received"], pair["report"]["received"][1:])
        self.assertEqual(seen, [{"prompt": q, "prompt_sha256": digest(q)} for q in paper["questions"]])
        self.assertEqual((root / "streamed" / "answers-1.json").read_bytes(), good[0].read_bytes())
        moved = copytree(root / "paired", root / "移动后复核")
        verify = ("desk-reply", "--check", moved, pair["report_sha256"])
        with patch.object(app.single, "stream_answer", side_effect=AssertionError("asked again")), \
                patch.object(replay.sdk, "run", side_effect=AssertionError("started SDK")):
            checked = call(self, 2, *verify)
            self.assertEqual(checked["report"], pair["report"])
            self.assertEqual(checked["streamed_this_command"] + checked["new_refund_attempts"], 0)
            self.assertIn("沿用 3 步", terminal(self, *verify, expected=2))
            self.assertIn("Reviewer after intervention", terminal(self, *verify, "--en", expected=2))
        self.assertEqual(hashes(moved), hashes(root / "paired"))
        for name in ("coach.json", "answers-2.json", "questions.json", "index.html", "review/handoff-01.json", "a/report.json"):
            target = moved / name
            prior = target.read_bytes()
            target.write_bytes(prior + b" ")
            with self.subTest(name=name):
                stopped = call(self, 3, *verify)
                self.assertEqual(stopped["status"], "REPLY_STOPPED")
                if "/" not in name:
                    self.assertEqual(stopped["file"], name)
            target.write_bytes(prior)
        changed = deepcopy(pair["report"])
        changed["rows"][0]["points"][2]["event"]["source_step"] = 3
        _, pin = submit(moved / "report.json", changed)
        self.assertEqual(call(self, 3, *verify[:-1], pin)["reason"], "REPLY_CHANGED")
        self.assertEqual(hashes(source), saved)
        self.assertEqual(hashes(root / "both"), before)

        def swap(*_):
            (source / "coach.json").write_bytes(b"changed after first question")
            return answer["answers"][0]

        with patch.object(app.single, "stream_answer", side_effect=swap) as once:
            aborted, _ = stream(self, 3, b"", *attach(base), "--out", root / "aborted")
            self.assertEqual((aborted["status"], aborted["file"]), ("REPLY_STOPPED", "coach.json"))
            once.assert_called_once()
        self.assertFalse((root / "aborted").exists())
