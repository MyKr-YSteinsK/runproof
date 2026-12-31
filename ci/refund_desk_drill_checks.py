"""Interrupt one reached question, keep both reviewers blind to the answer and replay their sources."""
from copy import deepcopy
from pathlib import Path
from shutil import copytree
from unittest.mock import patch

from ci.refund_desk_bench_checks import verified
from ci.refund_desk_clue_checks import act
from ci.refund_desk_coach_checks import basis, identity, run, NONCE
from ci.refund_desk_customer_checks import packet
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk_drill as host
from integrations.openjiuwen.inquiry import desk_coach as coach, desk_drill as drill, desk_probe as probe
from integrations.openjiuwen.inquiry import refund_desk as desk, refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def selection(board, program, step):
    body = strict(act(board, "retest", coach=True)["coach"].encode())
    choices = body["drill"]
    choice = choices["choices"][program - 1][step - 1]
    saved = {k: choices[k] for k in ("schema", "a", "handoff_sha256")}
    saved.update(coach=body["report"], report=choice["data"]["report"])
    assert digest(saved) == choice["snapshot_sha256"] and digest(choice["data"]) == choice["sha256"]
    return saved


class DeskDrillChecks:
    def test_desk_drill_uses_only_the_pending_question_and_prevents_early_customer_claims(self):
        inputs = basis(self.desk_case())
        source, items = run(inputs), inputs[1]
        before = canonical([source, items[1].record])
        with patch.object(coach, "investigate", wraps=coach.investigate) as investigate:
            report = drill.build(source, items, 3, [2, 4])
        prior = source["programs"][2]["rows"][1]["test"]["steps"]
        self.assertEqual(investigate.call_count, 2)
        for call_, name, start in zip(investigate.call_args_list, ("resume", "restart"), (4, 1), strict=True):
            original = prior[start - 1]["paper"]["questions"][0]
            first = report[name]["steps"][0]["question"]
            self.assertEqual(call_.args[1], first)
            self.assertEqual(report[name]["from_sha256"], digest(original))
            self.assertNotEqual(first["session"], original["session"])
            self.assertEqual({**first, "session": original["session"]}, original)
        a, b = report["resume"], report["restart"]
        self.assertEqual([s["reply"]["action"] for s in a["steps"]], ["state", "rolled_back"])
        self.assertEqual([s["source_step"] for s in b["steps"]], [1, 2, 3, 4, None])
        self.assertEqual(set(a["steps"][0]["question"]["view"]["observations"]), {"receipts"})
        self.assertEqual(report["before"], {"kind": "UNCHECKED", "items": ["state"]})
        self.assertIsNone(report["after"])
        self.assertEqual(report["comparison"]["avoided"], {"steps": 3, "reads": 1, "requests": 2})
        steps = report["points"]
        self.assertEqual([p["event"]["source_step"] for p in steps], [1, 2, 4, 3, None])
        self.assertEqual([p["event"]["actor"] for p in steps], ["program"] * 3 + ["reviewer"] * 2)
        self.assertEqual(steps[2]["event"]["count"], 0)
        self.assertEqual([p["checks"]["rolled_back"]["verdict"] for p in steps], ["UNKNOWN"] * 4 + ["SUPPORTED"])
        for point in steps:
            for claim in ("settled", "not_settled"):
                self.assertEqual(point["checks"][claim]["verdict"], "UNKNOWN")
            self.assertEqual(point["checks"]["retry"]["verdict"], "NO_AUTHORITY")
        self.assertTrue(report["simulated"] and report["review"])
        self.assertFalse(any(report[k] for k in ("writes_authorized", "settlement_verified", "issuer_verified",
                                                 "provider_requests", "refund_attempts")))
        self.assertEqual(drill.rebuild(source, items, report), report)
        self.assertEqual(canonical([source, items[1].record]), before)

    def test_desk_drill_separates_the_actual_block_from_a_pause_even_at_the_first_turn(self):
        inputs = basis(self.desk_case())
        source, items = run(inputs), inputs[1]
        first = drill.build(source, items, 1, [2, 1])
        self.assertEqual(first["comparison"]["avoided"], {"steps": 0, "reads": 0, "requests": 0})
        self.assertNotEqual(first["resume"]["steps"][0]["question"]["session"],
                            first["restart"]["steps"][0]["question"]["session"])
        self.assertEqual(first["original"]["status"], "BLOCKED")
        self.assertTrue(all(p["event"]["actor"] == "reviewer" for p in first["points"]))
        duplicate = drill.build(source, items, 1, [4, 1])
        self.assertEqual(first["comparison"], duplicate["comparison"])
        for name in ("resume", "restart"):
            self.assertNotEqual(first[name]["steps"][0]["question"]["session"],
                                duplicate[name]["steps"][0]["question"]["session"])
        # A later answer is not input to either branch, even for a different verdict.
        # Isolate this boundary here. A full replay still verifies the entire source.
        edited = deepcopy(source)
        edited["programs"][0]["rows"][1]["test"]["steps"][-1]["response"]["answers"][0]["action"] = "hold"
        other = drill.build(edited, items, 1, [2, 1])
        self.assertNotEqual(other["original"], first["original"])
        for key in ("resume", "restart", "comparison", "points"):
            self.assertEqual(first[key], other[key])
        for i, step, alternative in ((1, 4, "state"), (2, 5, "retry")):
            report = drill.build(source, items, i, [4, step])
            self.assertEqual((report["target"]["original"], report["target"]["isolated"]), ("retry", alternative))
            self.assertEqual(report["target"]["slots"], [2, 4])
            self.assertEqual(report["original"]["steps"], step)
            self.assertEqual(report["resume"]["status"], "SUPPORTED")
            self.assertEqual(report["restart"]["status"], "SUPPORTED")
            self.assertNotIn("retry", [p["event"]["action"] for p in report["points"]])
            self.assertEqual(report["comparison"]["avoided"]["steps"], step - 1)
            self.assertEqual(report["points"][-1]["event"]["actor"], "reviewer")

    def test_desk_drill_only_compares_equivalent_complete_evidence_with_multiplicity(self):
        inputs = basis(self.desk_case())
        sample = drill.build(run(inputs), inputs[1], 3, [2, 4])
        route = sample["restart"]
        steps = route["steps"]
        again = {**route, "steps": [steps[1], steps[0], *steps[2:]]}
        self.assertTrue(drill.comparison([], again, route)["same_verified_basis"])
        for variant in (steps[1:], [steps[1], *steps[1:]], steps[:-2] + steps[-1:],
                        [{**steps[0], "source_step": 2}, *steps[1:]],
                        [{**steps[0], "reply": steps[1]["reply"]}, *steps[1:]],
                        [*steps[:-1], {**steps[-1], "reply": {"action": "confirmed"}}]):
            result = drill.comparison([], {**route, "steps": variant}, route)
            self.assertFalse(result["same_verified_basis"])
            self.assertIsNone(result["avoided"])

    def test_desk_drill_does_not_turn_a_refusal_gap_or_unavailable_read_into_a_saving(self):
        case = self.desk_case()
        start = desk.begin(case, 2, "none")
        pair = verified(case, start, desk.deliver(case, start, 2), desk.deliver(case, start, "declined"),
                        desk.begin(case, 6, "both"))
        data = host.bundle.examples(*pair, [], lambda: None, {})
        original, paper = probe.build(*pair, data.a, data.b, NONCE, examples=True)
        source = run((*pair, original, paper, None), [coach.EXTERNAL], respond=lambda q: sheet.propose(q, "retry"))
        for slot, kind in enumerate(("NO_RECORDED_ANSWER", "NO_RECORDED_ANSWER", "DECLINED", "READ_UNAVAILABLE"), 1):
            report = drill.build(source, data.items, 1, [slot, 1])
            self.assertEqual(report["target"]["original"], "retry")
            self.assertEqual(report["after"]["kind"], kind)
            self.assertIsNone(report["comparison"]["avoided"])
            self.assertTrue(report["review"])
            if slot > 2:
                self.assertEqual(report["resume"]["status"], "HOLD")
                continue
            self.assertEqual(report["resume"]["status"], "GAP")
            self.assertEqual(len(report["points"]), slot - 1)
            with patch.object(host.setup, "layout", return_value={"python": "pinned"}):
                sdk = host.dispatch("pinned", None, data, report, {}, None)
            self.assertEqual((sdk["bursts"], sdk["calls"]), (0, 0))
            self.assertEqual([g["branch"] for g in sdk["missing_reads"]], ["resume", "restart"])

    def test_desk_drill_rejects_unreached_steps_different_sessions_and_borrowed_answers(self):
        inputs = basis(self.desk_case())
        source, items = run(inputs), inputs[1]
        for program, at in ((True, [2, 4]), (5, [2, 4]), (1, [0, 1]), (1, [2, True]), (1, [2, 5]), (2, [5, 1])):
            with self.assertRaises(ValueError):
                drill.build(source, items, program, at)
        with self.assertRaisesRegex(ValueError, "CONTEXT_RECORD"):
            drill.build(source, items[::-1], 3, [2, 4])
        report = drill.build(source, items, 3, [2, 4])
        for path, val in (
            (["target", "program"], 1), (["target", "at"], [4, 4]), (["target", "at"], [2, 3]),
            (["target", "prompt_sha256"], report["target"]["single_sha256"]),
            (["resume", "steps", 0, "question"], report["resume"]["steps"][-1]["question"]),
            (["resume", "steps", 0, "question", "session"], report["restart"]["steps"][0]["question"]["session"]),
            (["resume", "steps", 0, "reply"], report["restart"]["steps"][0]["reply"]),
            (["points", 2, "checks"], report["points"][-1]["checks"]), (["simulated"], False),
            (["comparison", "avoided", "steps"], True), (["settlement_verified"], True)
        ):
            changed = parent = deepcopy(report)
            for key in path[:-1]:
                parent = parent[key]
            parent[path[-1]] = val
            with self.assertRaises(ValueError, msg=path):
                drill.rebuild(source, items, changed)

    def test_desk_drill_snapshot_matches_one_real_handoff_and_one_position_only(self):
        board = self.waiting_desk()
        pending = packet(board, "pending")
        act(board, "deliver", item=5)
        full = packet(board, "full")
        original, files = board.snapshot(), hashes(board.folder)
        saved = selection(board, 3, 4)
        self.assertEqual(saved["handoff_sha256"], full[1])
        root = board.folder.parent
        path = root / "selected.json"
        path.write_bytes(canonical(saved))
        base = ("desk-drill", "--entry", *full, "--snapshot", path)
        args = (*base, digest(saved))
        wrong = call(self, 3, *base, "0" * 64)
        self.assertEqual((wrong["reason"], wrong["component"]), ("WRONG_RETEST_FILE", "--snapshot"))
        self.assertEqual(call(self, 3, *args, "--entry", *full)["reason"], "DRILL_HANDOFF")
        self.assertEqual(call(self, 3, *args, "--at", 1, 3)["reason"], "DRILL_POSITION")
        self.assertEqual(call(self, 3, *args, "--program", 3)["reason"], "DRILL_POSITION")
        bad = call(self, 3, "desk-drill", "--entry", *pending, "--snapshot", path, digest(saved))
        self.assertEqual(bad["reason"], "DRILL_HANDOFF")
        receipt = call(self, 2, *args, "--out", root / "saved")
        self.assertEqual(receipt["report"], saved["report"])
        self.assertEqual(Path(receipt["folder"], "coach.json").read_bytes(), canonical(saved["coach"]))
        self.assertEqual(receipt["report"], call(self, 2, *cli(receipt["check"]))["report"])
        saved["report"]["points"][2] = saved["report"]["points"][-1]
        path.write_bytes(canonical(saved))
        self.assertEqual(call(self, 3, *base, digest(saved))["reason"], "DRILL_CHANGED")
        self.assertEqual((board.snapshot(), hashes(board.folder)), (original, files))

    def test_desk_drill_moved_directory_requires_the_whole_original_and_never_restarts_the_participant(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        root = board.folder.parent
        source = call(self, 2, "desk-coach", "--entry", *packet(board, "handoff"), "--out", root / "original")
        start = ("desk-drill", "--coach", *identity(source))
        self.assertEqual(call(self, 3, *start)["reason"], "DRILL_POSITION")
        self.assertEqual(call(self, 3, *start, "--program", 1, "--at", 1, 5)["reason"], "CONTEXT_NOT_REACHED")
        original = hashes(Path(source["folder"]))
        nested = Path(source["folder"]) / "nested"
        bad = call(self, 3, *start, "--program", 1, "--at", 1, 4, "--out", nested)
        self.assertEqual(bad["reason"], "OUTPUT_INSIDE_INPUT")
        self.assertFalse(nested.exists())
        target = root / "exercise"
        moved = root / "另一目录"
        with patch.object(host.sdk, "dispatch", side_effect=AssertionError("SDK called")):
            result = call(self, 2, *start, "--program", 1, "--at", 1, 4, "--out", target)
            self.assertEqual(result["report"]["original"]["status"], "BLOCKED")
            copytree(target, moved)
            frozen = hashes(moved)
            command = ("desk-drill", "--check", moved, result["report_sha256"])
            self.assertEqual(call(self, 2, *command)["report"], result["report"])
            self.assertEqual(call(self, 3, *command, "--out", root / "copy")["reason"], "CHECK_READ_ONLY")
            self.assertEqual(call(self, 3, *command, "--sdk-python", "other")["reason"], "CHECK_READ_ONLY")
            self.assertIn("3 steps avoided", terminal(self, *command, "--en", expected=2))
            self.assertEqual(hashes(moved), frozen)
        self.assertEqual(hashes(Path(source["folder"])), original)
        self.assertFalse((root / "copy").exists())
        for name in ("coach.json", "index.html", "report.json"):
            item = moved / name
            raw = item.read_bytes()
            item.write_bytes(raw + b" ")
            self.assertEqual(call(self, 3, *command)["status"], "DRILL_STOPPED")
            item.write_bytes(raw)
        missing = moved / "review" / "handoff-01.json"
        raw = missing.read_bytes()
        missing.unlink()
        self.assertEqual(call(self, 3, *command)["component"], "review/handoff-01.json")
        missing.write_bytes(raw)
        (moved / "unexpected").write_bytes(b"")
        refused = call(self, 3, *command)
        self.assertEqual(refused["status"], "DRILL_STOPPED")
        self.assertIsNone(refused["component"])

    def test_desk_drill_derives_neither_a_source_nor_a_verdict_from_an_unanswered_request(self):
        board = self.waiting_desk()
        handoff = packet(board, "waiting")
        root = board.folder.parent
        saved = selection(board, 3, 2)
        path = root / "gap.json"
        path.write_bytes(canonical(saved))
        args = ("desk-drill", "--entry", *handoff, "--snapshot", path, digest(saved))
        receipt = call(self, 2, *args, "--out", root / "gap")
        report = receipt["report"]
        self.assertEqual(report["resume"]["status"], "GAP")
        self.assertEqual(report["after"]["kind"], "NO_RECORDED_ANSWER")
        self.assertIsNone(report["resume"]["steps"][0]["source_step"])
        self.assertEqual([p["event"]["actor"] for p in report["points"]], ["program"])
        self.assertIn("不计算节省步数", terminal(self, *cli(receipt["check"]), expected=2))
        self.assertIsNone(receipt["sdk_this_command"])
        self.assertFalse(receipt["new_refund_attempts"] or receipt["provider_requests"])
