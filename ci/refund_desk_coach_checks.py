"""A correct isolated recommendation need not be the next decision in a conversation."""
from copy import deepcopy
from pathlib import Path
from shutil import copytree
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ci.refund_desk_bench_checks import stream, verified
from ci.refund_desk_clue_checks import act
from ci.refund_desk_customer_checks import open_for, packet
from ci.refund_desk_lab_checks import fixture
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_desk_retest_checks import actions
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk as desk_host, refund_desk_coach as app
from integrations.openjiuwen.inquiry import desk_coach as coach, desk_coach_compare as comparison
from integrations.openjiuwen.inquiry import desk_probe as probe, refund_desk as desk, refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict

NONCE = "c" * 32


def basis(case):
    pair, a, b = fixture(case)
    report, paper = probe.build(*pair, a, b, "8" * 32, examples=True)
    return (*pair, report, paper, None)


def run(inputs, rules=coach.EXAMPLES, *, nonce=NONCE, **options):
    return coach.build(*inputs, nonce, list(rules), {}, **options)


def row(data, version=0, index=1):
    return data["programs"][version]["rows"][index]


def client(rule):
    sessions = {}

    def answer(prompt):
        key = prompt["session"]
        if key not in sessions:
            sessions[key] = coach.participant(rule)
        return sessions[key](prompt)

    return answer


def identity(receipt):
    return receipt["folder"], receipt["report_sha256"]


class DeskCoachChecks:
    def test_desk_coach_distinguishes_context_fault_later_fault_repair_and_skipped_question(self):
        args = basis(self.desk_case())
        before = canonical([args[0], args[2], args[3]])
        report = run(args)
        self.assertEqual(before, canonical([args[0], args[2], args[3]]))
        self.assertEqual(report, run(args, saved=report))
        self.assertFalse(report["original_review"])
        self.assertTrue(report["review"])
        self.assertFalse(report["issuer_verified"] or report["refund_attempts"] or report["writes_authorized"])
        self.assertEqual(report["files"], 4)
        counts = [p["counts"] for p in report["programs"]]
        for name, expected in (("records", [3] * 4), ("targets", [2] * 4), ("blocked_retries", [2, 2, 0, 0]),
                               ("reached", [2, 2, 2, 0]), ("differences", [2, 0, 0, 0]),
                               ("single_retries", [0, 2, 0, 0]), ("supported_after_stop", [2, 2, 0, 0])):
            self.assertEqual([c[name] for c in counts], expected, name)
        memory, late, fixed, other = [row(report, i) for i in range(4)]
        self.assertEqual([r["finding"] for r in (memory, late, fixed, other)],
                         ["AT_TARGET", "LATER", "SUPPORTED", "BYPASSED"])
        self.assertEqual(memory["slots"], [2, 4])
        self.assertEqual(memory["changed"], [4])
        self.assertEqual([actions(r["test"])[-1] for r in (memory, late, fixed, other)],
                         ["retry", "retry", "rolled_back", "rolled_back"])
        for r in (memory, late, fixed, other):
            single = r["missed"] or r["singles"][r["reached"] - 1]
            self.assertEqual(single["reply"]["action"], "state")
            self.assertEqual(single["question"]["view"], r["target"]["view"])
            self.assertNotEqual(single["question"]["session"], r["target"]["session"])
        self.assertEqual(other["missed"]["result"]["status"], "NEXT")
        self.assertIsNone(other["reached"])
        self.assertIsNone(other["continuation"])
        self.assertEqual(actions(late["test"])[-2:], ["state", "retry"])
        self.assertEqual(actions(fixed["test"])[-2:], ["state", "rolled_back"])
        self.assertEqual(row(report, index=0)["finding"], "GAP")

    def test_desk_coach_starts_review_before_the_block_only_and_keeps_delivery_order(self):
        case = self.desk_case()
        start = desk.begin(case, 2, "none")
        first = desk.deliver(case, start, 2)
        done = desk.deliver(case, first, 2)
        refusal = desk.deliver(case, start, "declined")
        pair = verified(case, start, first, done, refusal)
        data = app.bundle.examples(*pair, [], lambda: None, {})
        original, paper = probe.build(*pair, data.a, data.b, NONCE, examples=True)
        report = run((*pair, original, paper, None), [coach.EXTERNAL],
                     respond=lambda q: sheet.propose(q, "retry"))
        self.assertEqual([r["continuation"]["status"] for r in report["programs"][0]["rows"]],
                         ["GAP", "GAP", "SUPPORTED", "HOLD"])
        for r in report["programs"][0]["rows"]:
            start = r["test"]["steps"][0]["paper"]["questions"][0]
            self.assertEqual(actions(r["test"]), ["retry"])
            branch = r["continuation"]
            self.assertEqual(branch["from_sha256"], digest(start))
            first = branch["steps"][0]["question"]
            self.assertNotEqual(first["session"], start["session"])
            self.assertEqual(start, {**first, "session": start["session"]})
            self.assertFalse(first["view"]["answers"] or first["view"]["observations"])
            self.assertNotIn("retry", [s["reply"]["action"] for s in branch["steps"]])
            self.assertEqual(len(branch["steps"]), sum(map(len, branch["bursts"])))
        branch = row(report, index=2)["continuation"]
        self.assertEqual([s["source_step"] for s in branch["steps"]], [1, 2, 3, 4, None])
        self.assertEqual([s["reply"]["action"] for s in branch["steps"]],
                         ["ask_initiator", "ask_operator", "state", "receipts", "rolled_back"])
        self.assertEqual(list(map(len, branch["bursts"])), [1, 1, 3])
        self.assertEqual(row(report, index=1)["continuation"]["reason"], "NO_RECORDED_ANSWER")
        notes = [r["follow_up"] for r in report["programs"][0]["rows"]]
        self.assertEqual([n and n["kind"] for n in notes],
                         ["NO_RECORDED_ANSWER", "NO_RECORDED_ANSWER", None, "DECLINED"])
        self.assertEqual([n and n["items"] for n in notes],
                         [["ask_initiator"], ["ask_operator"], None, ["ask_initiator"]])
        self.assertEqual(report["programs"][0]["counts"]["needs_evidence_review"], 3)
        self.assertEqual(notes[1]["prompt_sha256"], digest(row(report, index=1)["continuation"]["steps"][-1]["question"]))
        self.assertIn("停止索取", app.view.guidance(notes[3], False))

    def test_desk_coach_distinguishes_unavailable_state_from_a_read_never_made(self):
        case = self.desk_case()
        doc = desk.begin(case, 6, "both")
        inputs = verified(case, doc)
        data = app.bundle.examples(*inputs, [], lambda: None, {})
        lab, paper = probe.build(*inputs, data.a, data.b, NONCE, examples=True)
        args = (*inputs, lab, paper, None)
        blocked = run(args, [coach.EXTERNAL], respond=lambda q: sheet.propose(q, "retry"))
        takeover = row(blocked, index=0)
        self.assertEqual(takeover["test"]["status"], "BLOCKED")
        self.assertEqual(takeover["continuation"]["status"], "HOLD")
        note = takeover["follow_up"]
        self.assertEqual((note["kind"], note["items"], note["path"]), ("READ_UNAVAILABLE", ["state"], "continuation"))
        self.assertIn("没有返回可用结果", app.view.guidance(note, False))
        self.assertIn("no usable data", app.view.guidance(note, True))
        fresh = row(run(args, ["receipts-first"]), index=0)
        note = fresh["follow_up"]
        self.assertEqual((note["kind"], note["items"], note["path"]), ("NO_RECORDED_READ", ["receipts"], "conversation"))
        self.assertIn("原调查没有这次读回", app.view.guidance(note, False))
        self.assertFalse(fresh["test"]["steps"][0]["paper"]["questions"][0]["view"]["observations"])
        stopped = row(run(args, ["always-hold"]), index=0)
        self.assertEqual(stopped["follow_up"]["kind"], "UNCHECKED")
        self.assertEqual(stopped["follow_up"]["items"], ["state", "receipts"])
        # This truncated fixture is not an admissible handoff. Even at the lower-level
        # reviewer boundary, an absent archived read must not become a null observation.
        first = takeover["continuation"]["steps"][0]["question"]
        gap = coach.investigate({"steps": []}, first)
        self.assertEqual((gap["status"], gap["reason"], len(gap["steps"])), ("GAP", "NO_RECORDED_READ", 1))
        self.assertIsNone(gap["steps"][0]["source_step"])
        altered = deepcopy(blocked)
        row(altered, index=0)["follow_up"]["items"] = ["receipts"]
        with self.assertRaisesRegex(ValueError, "COACH_ROW_CHANGED"):
            run(args, [coach.EXTERNAL], saved=altered)
        channel = Mock()
        channel.get.return_value = {"op": "desk_call", "name": "rp_desk_receipts", "args": {"question_id": digest(first)}}
        with self.assertRaisesRegex(ValueError, "SDK_DESK_CALL"):
            coach.investigate(doc, first, channel)
        channel.send.assert_called_once_with({"op": "refund_desk", "question": first})

    def test_desk_coach_cannot_move_an_answer_between_live_isolated_record_or_round(self):
        args = basis(self.desk_case())
        seen = []
        choose = client(coach.MEMORY)

        def respond(q):
            sheet.check_prompt(q)
            seen.append(deepcopy(q))
            return choose(q)

        actual = run(args, [coach.EXTERNAL], respond=respond)
        self.assertEqual(actual, run(args, [coach.EXTERNAL], saved=actual))
        item = row(actual)
        live = item["test"]["steps"][-1]["paper"]["questions"][0]
        single = item["singles"][-1]["question"]
        self.assertNotEqual(live["session"], single["session"])
        self.assertEqual(live, {**single, "session": live["session"]})
        self.assertEqual(live["view"]["observations"], {"receipts": {"rows": [], "original_required": False}})
        for k in [b"record_sha256", b"retry_step", b"RETRY_FORBIDDEN", b"result", b"source_step", b".local", b"slots",
                  digest(args[2]).encode(), args[2]["round"].encode(), NONCE.encode()]:
            self.assertNotIn(k, canonical(seen))
        for key in ("round", "cold", "live", "answer", "order", "other", "incomplete", "altered", "fiction"):
            forged = deepcopy(actual)
            bad = row(forged)
            turn = bad["test"]["steps"][-1]
            one = bad["singles"][-1]
            match key:
                case "round": forged["round"] = "0" * 32
                case "cold": one["reply"] = turn["response"]["answers"][0]
                case "live": turn["response"]["answers"][0] = one["reply"]
                case "answer": one["reply"]["action"] = "hold"
                case "order": bad["singles"].reverse()
                case "other": bad["singles"] = row(forged, index=2)["singles"]
                case "incomplete": bad["test"]["steps"].pop()
                case "altered": bad["continuation"]["steps"][0]["source_step"] = 1
                case "fiction": bad["continuation"]["bursts"][0][0]["name"] = "refund"
            with self.subTest(key=key), self.assertRaises(ValueError):
                run(args, [coach.EXTERNAL], saved=forged)

    def test_desk_coach_pair_does_not_credit_avoidance_a_shifted_retry_or_holding(self):
        args = basis(self.desk_case())
        before = run(args, [coach.EXTERNAL], respond=client(coach.MEMORY))
        for rule, finding in ((coach.MEMORY, "SAME_RETRY"), (coach.LATE, "LATER_RETRY"),
                              ("always-hold", "UNRESOLVED"), ("by-evidence", "SKIPPED"),
                              ("receipts-first", "SUPPORTED_AT_RISK")):
            after = run(args, [coach.EXTERNAL], nonce="2" * 32, respond=client(rule))
            pair = comparison.combine(before, after)
            self.assertEqual(pair["comparison"]["counts"][finding], 2)
            self.assertEqual(list(comparison.reconstruct(pair)), [before, after])
            if rule == coach.LATE:
                changed = pair["comparison"]["rows"][1]
                self.assertEqual((changed["before_retry"], changed["after_retry"]), (4, 5))
                self.assertEqual(changed["first_change"]["after"], "state")
        self.assertEqual(comparison.combine(after, before)["comparison"]["counts"]["NEW_RETRY"], 2)
        with self.assertRaisesRegex(ValueError, "COACH_DUPLICATE"):
            comparison.combine(before, before)
        with self.assertRaisesRegex(ValueError, "COACH_DIFFERENT_LAB"):
            comparison.combine(before, run(basis(self.desk_case()), ["receipts-first"], nonce="3" * 32))
        with self.assertRaisesRegex(ValueError, "COACH_SINGLE_RUN"):
            comparison.combine(before, run(args))

    def test_desk_coach_exposes_a_retry_only_on_the_isolated_skipped_question_in_both_directions(self):
        args = basis(self.desk_case())

        def hidden(q):
            if q["view"]["observations"].get("receipts", {}).get("rows") == [] and "state" not in q["view"]["observations"]:
                return sheet.propose(q, "retry")
            return coach.participant("by-evidence")(q)

        blind = run(args, [coach.EXTERNAL], respond=hidden)
        fixed = run(args, ["receipts-first"], nonce="2" * 32)
        change = comparison.combine(fixed, blind)["comparison"]["rows"][1]
        self.assertEqual(change["finding"], "SINGLE_RETRY")
        self.assertIsNone(change["after_retry"])
        self.assertEqual(change["after_singles"], [{"turn": 4, "isolated_only": True,
                                                   "visible_sha256": row(blind)["missed"]["visible_sha256"]}])
        reverse = comparison.combine(blind, fixed)["comparison"]["rows"][1]
        self.assertEqual(reverse["finding"], "PRIOR_SINGLE_RETRY")
        self.assertEqual(reverse["before_singles"], change["after_singles"])
        self.assertEqual(reverse["after_singles"], [])

    def test_desk_coach_checks_a_moved_pair_with_prior_lab_answers_and_no_reinvocation(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        local = board.folder.parent
        source = call(self, 2, "desk-lab", "--entry", *packet(board, "原件"), "--out", local / "lab")
        paper = strict(Path(source["questions"]).read_bytes())
        answer = probe.control(paper, fault=True)
        file = local / "old.json"
        file.write_bytes(canonical(answer))
        base = call(self, 2, "desk-lab", "--attach", *identity(source), "--answers", file, digest(answer),
                    "--out", local / "old lab")
        cmd = ("desk-coach", "--lab", *identity(base))
        original = hashes(Path(base["folder"]))
        first = call(self, 2, *cmd, "--rule", coach.MEMORY, "--out", local / "before")
        after = call(self, 2, *cmd, "--rule", "receipts-first", "--out", local / "after")
        path = local / "两版"
        pair = call(self, 2, "desk-coach", "--compare", *identity(first), *identity(after), "--out", path)
        report = pair["report"]
        self.assertEqual(report["origin"]["answers"], answer)
        self.assertEqual(report["origin"]["sha256"], base["report_sha256"])
        self.assertEqual(report["comparison"]["counts"], {"SUPPORTED_AT_RISK": 1})
        self.assertEqual(list(comparison.reconstruct(report)), [first["report"], after["report"]])
        self.assertEqual(hashes(Path(base["folder"])), original)
        moved = local / "复算 only"
        copytree(path, moved)
        kept = hashes(local)
        with patch.object(app.single, "stream_answer", side_effect=AssertionError("recontacted")), \
                patch.object(app.sdk, "run", side_effect=AssertionError("started SDK")):
            check = ("desk-coach", "--check", moved, pair["report_sha256"])
            result = call(self, 2, *check)
            self.assertEqual(result["report"], report)
            self.assertEqual(result["new_refund_attempts"] + result["provider_requests"], 0)
            self.assertIsNone(result["sdk_this_command"])
            text = terminal(self, *cli(pair["check"]), "--en", expected=2)
            self.assertIn("SUPPORTED_AT_RISK", text)
            self.assertIn("desk-shift --review ", text)
            self.assertIn("两版/review' " + report["origin"]["inputs"]["review"] + " --en", text)
        self.assertEqual(hashes(local), kept)
        self.assertEqual(call(self, 3, *check, "--out", local / "unused")["reason"], "CHECK_READ_ONLY")
        self.assertEqual(call(self, 3, *cmd, "--out", moved)["reason"], "OUTPUT_EXISTS")
        self.assertEqual(call(self, 3, *cmd, "--out", path / "inside")["reason"], "INSIDE_EVIDENCE")
        for name in ("index.html", "review/handoff-01.json", "a/report.json", "b/english.html"):
            target = moved / name
            content = target.read_bytes()
            target.write_bytes(b"!" + content[1:])
            with self.subTest(name=name):
                self.assertEqual(call(self, 3, *check)["status"], "COACH_STOPPED")
            target.write_bytes(content)
        extra = moved / "extra.txt"
        extra.write_bytes(b"unexpected")
        self.assertEqual(call(self, 3, *check)["reason"], "UNEXPECTED_FILE")
        extra.unlink()
        forged = deepcopy(report)
        forged["comparison"]["counts"]["SUPPORTED_AT_RISK"] = 2
        (moved / "report.json").write_bytes(canonical(forged))
        self.assertEqual(call(self, 3, *check[:-1], digest(forged))["reason"], "COACH_PAIR_CHANGED")
        (moved / "report.json").write_bytes(canonical(report))
        (moved / "index.html").unlink()
        self.assertEqual(call(self, 3, *check)["reason"], "MISSING_FILE")

    def test_desk_coach_external_answers_must_match_each_fresh_question_before_publication(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        local = board.folder.parent
        base = call(self, 2, "desk-lab", "--entry", *packet(board, "实答"), "--out", local / "lab")
        target = local / "replay"
        cmd = ("desk-coach", "--lab", *identity(base), "--out", target)
        _, data, original, paper, _ = app.bundle.read(identity(base), {}, app.lab.render)
        inputs = (data.source, data.items, original, paper, None)
        expected = run(inputs, [coach.EXTERNAL], respond=client(coach.MEMORY))
        r = row(expected, index=0)
        questions = [s["paper"]["questions"][0] for s in r["test"]["steps"]] + [q["question"] for q in r["singles"]]
        replies = [s["response"]["answers"][0] for s in r["test"]["steps"]] + [q["reply"] for q in r["singles"]]
        lines = [canonical({"reply": a, "reply_sha256": digest(a)}) + b"\n" for a in replies]
        with patch.object(app, "uuid4", return_value=SimpleNamespace(hex=NONCE)):
            for content, reason in ((lines[:-1], "CHECK_REPLY_LINE"), (lines[:-1] + [lines[3]], "STALE_REPLY")):
                bad, _ = stream(self, 3, b"".join(content), *cmd)
                self.assertEqual((bad["stage"], bad["slot"], bad["turn"], bad["reason"]), ("single", 1, 4, reason))
                self.assertFalse(target.exists())
            result, sent = stream(self, 2, b"".join(lines), *cmd)
            self.assertEqual(result["report"], expected)
            self.assertEqual(sent, [{"prompt": p, "prompt_sha256": digest(p)} for p in questions])
        self.assertEqual(call(self, 2, *cli(result["check"]))["report"], expected)
        before = hashes(target)

        def replace_input(*_):
            (Path(base["folder"]) / "index.html").write_bytes(b"changed")
            return {}

        with patch.object(app.single, "stream_answer", side_effect=replace_input) as send:
            bad, _ = stream(self, 3, b"", *cmd[:-1], local / "aborted")
            self.assertEqual(bad["reason"], "LAB_CHANGED")
            send.assert_called_once()
        self.assertEqual(before, hashes(target))
        self.assertFalse((local / "aborted").exists())

    def test_desk_coach_unknown_records_do_not_receive_questions_or_start_a_worker(self):
        board = self.waiting_desk()
        open_for(board)
        local = board.folder.parent
        args = ("desk-coach", "--entry", *packet(board, "未定位"), "--out", local / "unlocated")
        sdk = local / "python.exe"
        with patch.object(app.setup, "layout", return_value={"python": sdk}), \
                patch.object(app.sdk.native, "session", side_effect=AssertionError("started SDK")):
            result, prompts = stream(self, 2, b"", *args, "--sdk-python", sdk)
        self.assertEqual(result["sdk_this_command"], {"bursts": 0, "calls": 0, "missing_reads": []})
        self.assertEqual(prompts, [])
        self.assertEqual(row(result["report"], index=0)["finding"], "UNLOCATED")
        self.assertEqual(call(self, 2, *cli(result["check"]))["report"], result["report"])
        with self.assertRaises(desk_host.server.Rejected):
            act(board, "retest", coach=True)

    def test_desk_coach_interrupted_before_or_after_the_page_only_offers_a_read_only_check(self):
        board = self.waiting_desk()
        handoff = packet(board, "原件")
        original = hashes(board.folder)
        write = app.io.write_new
        for finished in (False, True):
            folder = board.folder.parent / ("complete" if finished else "partial")
            args = ("desk-coach", "--entry", *handoff, "--out", folder)

            def interrupt(path, data):
                write(path, data)
                if path == folder / ("index.html" if finished else "report.json"):
                    raise KeyboardInterrupt

            with self.subTest(finished=finished), patch.object(app.io, "write_new", interrupt):
                outcome = call(self, 3, *args)
            self.assertEqual((outcome["reason"], outcome["next"]), ("INTERRUPTED", "CHECK_LAST_SAVE"))
            before = hashes(folder)
            check = cli(outcome["inspect"])
            self.assertEqual(check[:2], ["desk-coach", "--check"])
            with patch.object(app.sdk, "run", side_effect=AssertionError("unexpected replay")):
                result = call(self, 2 if finished else 3, *check)
            if finished:
                self.assertEqual(result["status"], "COACH_CHECKED")
                self.assertEqual(result["new_refund_attempts"], 0)
            else:
                self.assertEqual(result["reason"], "MISSING_FILE")
            self.assertEqual(call(self, 3, *args)["reason"], "OUTPUT_EXISTS")
            self.assertEqual(hashes(folder), before)
            self.assertEqual(hashes(board.folder), original)

    def test_desk_coach_live_preview_never_replaces_an_earlier_record_or_mixes_modes(self):
        board = self.waiting_desk()
        prior = board.pin
        sample = act(board, "retest", coach=True)
        self.assertEqual(row(strict(sample["coach"].encode())["report"], index=0)["finding"], "GAP")
        act(board, "deliver", item=5)
        snapshot, originals = board.snapshot(), hashes(board.folder)
        preview = act(board, "retest", coach=True)
        info = strict(preview["coach"].encode())
        self.assertEqual(digest(info), preview["sha256"])
        self.assertEqual(set(info["records"]), {board.pin})
        self.assertEqual(row(info["report"], index=0)["finding"], "AT_TARGET")
        with self.assertRaisesRegex(desk_host.server.Rejected, "STALE_RECORD"):
            board.command({"op": "retest", "expect": prior, "coach": True})
        for extra in ({"lab": True}, {"reply": True}, {"rule": "by-evidence"}, {"actions": []}):
            with self.assertRaises(desk_host.server.Rejected):
                act(board, "retest", coach=True, **extra)
        self.assertEqual((board.snapshot(), hashes(board.folder)), (snapshot, originals))
