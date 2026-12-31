"""Change one input at a time and stop before giving any decision a borrowed result."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from shutil import copytree
from types import SimpleNamespace
from unittest.mock import patch

from ci.refund_desk_bench_checks import stream
from ci.refund_desk_clue_checks import act
from ci.refund_desk_coach_checks import basis, identity, run
from ci.refund_desk_customer_checks import open_for, packet
from ci.refund_desk_recovery_checks import cli
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk, refund_desk_context as app
from integrations.openjiuwen import answer_context, answer_questions
from integrations.openjiuwen.inquiry import desk_coach as coach, desk_context as context
from integrations.openjiuwen.inquiry import refund_context as public, refund_sheet as sheet
from integrations.openjiuwen.inquiry import refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def practice(case):
    inputs = basis(case)
    source = run(inputs)
    return source, inputs[1], context.select(source, inputs[1], 1, [2, 4])


def issue(target, count=4):
    steps = target.prefix[:count]
    history = [{k: s[k] for k in ("prompt", "reply")} for s in steps[:-1]]
    return public.request("a" * 64, history, steps[-1]["prompt"])


def frame(packet, key="prompt"):
    return canonical({key: packet, key + "_sha256": digest(packet)}) + b"\n"


class DeskContextChecks:
    def test_desk_context_tracks_the_same_bytes_without_mistaking_a_local_change_for_a_full_repair(self):
        source, items, target = practice(self.desk_case())
        original = canonical([source, target.doc])
        self.assertEqual(target.ref["slots"], [2, 4])
        self.assertEqual(target.prefix, context.select(source, items, 1, [4, 4]).prefix)
        self.assertNotEqual(target.ref["prompt_sha256"], target.ref["single_sha256"])
        self.assertEqual(target.single, {**target.prefix[-1]["prompt"], "session": target.single["session"]})
        memory, late, fixed, other = [context.measure(target, r, {}) for r in coach.EXAMPLES]
        self.assertEqual([m["summary"]["finding"] for m in (memory, late, fixed, other)],
                         ["HISTORY", "SAME", "SAME", "EARLIER"])
        self.assertEqual([r["action"] for r in memory["runs"]], ["retry", "state", "state", "state", "state", "retry"])
        self.assertEqual([r["status"] for r in memory["runs"]], ["BLOCKED", "NEXT", "NEXT", "NEXT", "NEXT", "BLOCKED"])
        self.assertEqual([s["result"]["source_step"] for s in memory["runs"][0]["steps"]], [1, 2, 4, None])
        self.assertEqual(fixed["runs"][0]["steps"][-1]["result"]["source_step"], 3)
        answers = [r["steps"][-1]["response"] for r in memory["runs"]]
        self.assertEqual(len({a["request_sha256"] for a in answers}), 6)
        self.assertEqual(len({a["input_sha256"] for a in answers}), 3)
        self.assertEqual(answers[0]["answer"]["prompt_sha256"], answers[1]["answer"]["prompt_sha256"])
        self.assertEqual([m["summary"]["reproduced"] for m in (memory, late, fixed, other)], [True, False, False, False])
        for second in (late, fixed):
            pair = context.assemble(target, [memory, second])
            self.assertTrue(pair["comparison"]["retry_removed_here"] and pair["review"])
            self.assertFalse(pair["writes_authorized"] or pair["issuer_verified"] or pair["refund_attempts"])
            self.assertEqual(context.rebuild(source, items, pair, {})[1], pair)
        self.assertEqual([p["rows"][1]["test"]["status"] for p in source["programs"][1:3]], ["BLOCKED", "SUPPORTED"])
        self.assertTrue(context.difference(fixed, memory)["new_retry"])
        self.assertIsNone(context.difference(memory, other)["retry_removed_here"])
        self.assertEqual(canonical([source, target.doc]), original)
        for program, at in ((False, [1, 2]), (5, [1, 1]), (1, [0, 1]), (2, [2, False]), (1, [2, 5]), (1, [5, 1])):
            with self.assertRaises(ValueError):
                context.select(source, items, program, at)

    def test_desk_context_separates_session_history_instability_and_a_first_turn(self):
        source, items, target = practice(self.desk_case())
        old = target.prefix[-1]["prompt"]["session"]

        def candidate(select):
            emitted = []

            def answer(packet):
                m = packet["messages"]
                q = m["current"]
                action = (select(q["session"] == old, bool(m["history"]), len(emitted))
                          if q["turn"] == 4 else public.propose(m, coach.MEMORY)["action"])
                emitted.append(packet)
                return public.receipt(packet, sheet.propose(q, action), "external", None)

            result = context.measure(target, "external", {}, respond=answer)
            self.assertEqual(context.measure(target, "external", {}, saved=result), result)
            self.assertEqual(len(emitted), 12)
            return result["summary"]

        session = candidate(lambda original, history, i: "retry" if original else "state")
        self.assertEqual((session["finding"], session["history_changed"], session["session_changed"],
                          session["reproduced"]), ("SESSION", False, True, True))
        both = candidate(lambda original, history, i: "retry" if history or not original else "state")
        self.assertEqual((both["finding"], both["history_changed"], both["session_changed"]), ("BOTH", True, True))
        mixed = candidate(lambda original, history, i: "retry" if i == 4 else "state")
        self.assertEqual((mixed["finding"], mixed["unstable"], mixed["history_changed"], mixed["session_changed"]),
                         ("UNSTABLE", ["exact"], None, None))
        first = context.select(source, items, 1, [2, 1])
        measured = context.measure(first, coach.MEMORY, {})
        self.assertEqual(measured["summary"]["finding"], "FIRST")
        self.assertIsNone(measured["summary"]["history_changed"])
        self.assertEqual(context.measure(context.select(source, items, 1, [1, 2]), coach.MEMORY, {})["summary"]["gaps"], 6)

    def test_desk_context_never_sends_a_later_tool_result_after_the_first_changed_choice(self):
        case = self.desk_case()
        source, items, target = practice(case)
        packets = []

        def change(packet):
            m = public.validate(packet)
            packets.append(m)
            return public.receipt(packet, public.propose(m, "by-evidence"), "node", "by-evidence")

        measured = context.measure(target, "external", {}, respond=change)
        self.assertEqual([m["current"]["turn"] for m in packets], [1, 2, 3, 4, 4, 4, 4, 1, 2, 3])
        self.assertEqual([len(m["history"]) for m in packets], [0, 1, 2, 0, 0, 0, 0, 0, 1, 2])
        self.assertEqual(measured["runs"][0]["at"], 3)
        self.assertIsNone(measured["summary"]["history_changed"])
        self.assertFalse(measured["summary"]["session_changed"])
        for secret in (digest(source), digest(target.doc), "source_step", "example-memory-retry", "blocked",
                       "program", "slot", "expected", "snapshot", "issuer", "folder"):
            self.assertNotIn(secret, canonical(packets).decode())
        with self.assertRaisesRegex(ValueError, "DUPLICATE_QUESTION"):
            sheet.check_questions({"schema": sheet.PAPER, "questions": [s["prompt"] for s in target.prefix]})

        # Two full paths may agree on a conclusion or lack different evidence.
        # Neither lets this probe claim it reached a question after a split.
        for turn, expected in ((1, "confirmed"), (2, "rolled_back"), (3, "hold")):
            doc = desk.begin(case, turn, "both")
            data, original = app.host.practice(doc, case.row(turn)["request"], digest(doc))
            receipts, state = [p["rows"][0]["test"] for p in original["programs"][2:]]
            point = context.select(original, data.items, 4, [1, len(state["steps"])])
            retest = context.measure(point, "receipts-first", {})
            replay = retest["runs"][0]
            self.assertEqual((point.ref["original"], retest["summary"]["finding"]), (expected, "EARLIER"))
            self.assertEqual((replay["at"], replay["expected"], replay["action"]), (1, "state", "receipts"))
            self.assertIsNone(retest["summary"]["history_changed"])
            self.assertEqual(len(replay["steps"]), 1)
            if expected == "hold":
                self.assertEqual(point.prefix[-1]["prompt"]["view"]["observations"], {"state": {"snapshot": None}})
                self.assertEqual((state["status"], receipts["status"]), ("HOLD", "GAP"))
                self.assertEqual(replay["steps"][0]["result"], {
                    "action": "receipts", "status": "GAP", "reason": "NO_RECORDED_READ", "source_step": None})
            else:
                self.assertEqual(replay["steps"][0]["result"]["source_step"], 2)
                self.assertEqual((state["status"], receipts["status"]), ("SUPPORTED", "SUPPORTED"))
                self.assertEqual(receipts["steps"][-1]["response"]["answers"][0]["action"], expected)

    def test_desk_context_rejects_moved_turns_results_and_scopes_even_with_a_new_outer_hash(self):
        source, items, target = practice(self.desk_case())

        def external(packet):
            return public.receipt(packet, public.propose(packet["messages"], coach.MEMORY), "node", coach.MEMORY)

        first = context.measure(target, "external", {}, respond=external)
        second = context.measure(target, "receipts-first", {})
        with self.assertRaisesRegex(ValueError, "CONTEXT_PAIR"):
            context.assemble(target, [first, first])
        report = context.assemble(target, [first, second])
        for edit in (
            lambda r, m, s: m["runs"].pop(), lambda r, m, s: m["runs"].reverse(),
            lambda r, m, s: m["runs"][0]["steps"].pop(),
            lambda r, m, s: s.update(response=m["runs"][-1]["steps"][0]["response"]),
            lambda r, m, s: s["response"].update(version="1"),
            lambda r, m, s: s["response"].update(engine="external", rule=None),
            lambda r, m, s: s["response"]["answer"].update(action="retry"),
            lambda r, m, s: s["result"].update(source_step=4),
            lambda r, m, s: m.update(round=second["round"]),
            lambda r, m, s: m["summary"].update(history_changed=False),
            lambda r, m, s: r["target"].update(at=[4, 4]),
            lambda r, m, s: r["comparison"].update(retry_removed_here=False),
            lambda r, m, s: r.update(writes_authorized=True),
        ):
            copy = deepcopy(report)
            row = copy["measurements"][0]
            edit(copy, row, row["runs"][0]["steps"][0])
            with self.assertRaises((ValueError, IndexError)):
                context.rebuild(source, items, copy, {})
        self.assertEqual(context.rebuild(source, items, report, {})[1], report)

    def test_desk_context_client_rejects_a_broken_history_before_loading_an_engine(self):
        _, _, target = practice(self.desk_case())
        packet = issue(target)
        history = packet["messages"]["history"]
        self.assertEqual(history[-1]["reply"]["action"], "receipts")
        with patch.object(answer_context, "check_version", side_effect=AssertionError("loaded SDK")):
            for edit in (
                lambda p, h, q: p.update(folder="private"),
                lambda p, h, q: p["messages"].update(expected="retry"),
                lambda p, h, q: h.pop(0),
                lambda p, h, q: h.reverse(),
                lambda p, h, q: h[0]["prompt"].update(turn=True),
                lambda p, h, q: h[1].update(result="unseen"),
                lambda p, h, q: h[1]["reply"].update(action="state"),
                lambda p, h, q: q.update(session="a" * 32),
                lambda p, h, q: q.update(previous_reply_sha256=None),
                lambda p, h, q: q["view"]["request"].update(value=3500),
                lambda p, h, q: q["view"]["received"].append("F" + "f" * 24),
                lambda p, h, q: q["view"]["observations"]["receipts"].update(original_required=True),
            ):
                copy = deepcopy(packet)
                edit(copy, copy["messages"]["history"], copy["messages"]["current"])
                with self.assertRaises(ValueError):
                    answer_context.exchange(BytesIO(frame(copy)), BytesIO(), "langgraph", coach.MEMORY, None)
        writer = BytesIO()
        with self.assertRaisesRegex(ValueError, "CONTEXT_SEQUENCE"):
            answer_context.exchange(BytesIO(frame(packet) * 2), writer, "python", coach.MEMORY, None)
        actual = public.line(writer.getvalue(), "reply", 4096)
        self.assertEqual(public.check(packet, actual)["action"], "retry")
        for raw in (frame(packet)[:-1], frame(packet)[:-1] + b"\r\n", b" " + frame(packet),
                    frame(packet) + frame(packet), b"0" * public.MAX_FRAME + b"\n"):
            with self.assertRaises(ValueError):
                public.line(raw, "prompt", public.MAX_FRAME)
        with self.assertRaises(ValueError):
            public.line(frame(actual, "reply"), "reply", 20)

    def test_desk_context_workflow_must_see_the_exact_input_once_and_return_its_own_reply(self):
        _, _, target = practice(self.desk_case())
        packet = issue(target)
        delivered = []

        def workflow(read, suggest):
            data = read()
            delivered.append(deepcopy(data))
            return {**suggest(data), "engine": "openjiuwen", "sdk_version": "0.1.21", "audit_dir": "local"}

        result = answer_context.answer(packet, "openjiuwen", coach.MEMORY, workflow)
        self.assertEqual(delivered, [packet["messages"]])
        self.assertNotIn("ticket", delivered[0])
        self.assertEqual(result["answer"]["action"], "retry")
        for run_bad in (
            lambda read, suggest: workflow(read, suggest) | {"sdk_version": "0.1.20"},
            lambda read, suggest: workflow(read, suggest) | {"advice": {"action": "hold"}},
            lambda read, suggest: workflow(read, suggest) | {"extra": "unexpected"},
            lambda read, suggest: suggest({**read(), "history": []}),
            lambda read, suggest: suggest({}),
            lambda read, suggest: (read(), read()),
            lambda read, suggest: (workflow(read, suggest), suggest(packet["messages"])),
        ):
            with self.assertRaises(ValueError):
                answer_context.answer(packet, "openjiuwen", coach.MEMORY, run_bad)
        missing = answer_context.metadata.PackageNotFoundError("missing")
        with patch.object(answer_context.metadata, "version", side_effect=missing), \
                patch.object(answer_questions, "dispatch", side_effect=AssertionError("fallback")):
            with self.assertRaisesRegex(ValueError, "PYDANTIC_AI_SDK_NOT_FOUND"):
                answer_context.exchange(BytesIO(frame(packet)), BytesIO(), "pydantic-ai", coach.MEMORY, None)
        with patch.object(answer_context.metadata, "version", return_value="wrong"):
            with self.assertRaisesRegex(ValueError, "CONTEXT_SDK_VERSION"):
                answer_context.exchange(BytesIO(frame(packet)), BytesIO(), "langgraph", coach.MEMORY, None)

    def test_desk_context_stream_rechecks_sources_around_each_question_and_rejects_surplus_data(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        root = board.folder.parent
        base = call(self, 2, "desk-context", "--entry", *packet(board, "保留"), "--out", root / "base")
        source = Path(base["folder"])
        verified = app.receive(identity(base), {})
        target = verified[3]
        frames = []

        def respond(packet):
            result = public.receipt(packet, public.propose(packet["messages"], coach.MEMORY), "node", coach.MEMORY)
            frames.append(frame(result, "reply"))
            return result

        nonce = "e" * 32
        expected = context.measure(target, "external", {}, respond=respond, nonce=nonce)
        args = ("desk-context", "--reuse", *identity(base), "--out", root / "output")
        # All malformed streams use the same verified inputs. Their original guards still run per question.
        with patch.object(context, "uuid4", return_value=SimpleNamespace(hex=nonce)), \
                patch.object(app, "receive", return_value=verified):
            for bad in (frames[:-1], [frames[1]], frames[:3] + [frames[1]], [b"X" * 4097]):
                outcome, sent = stream(self, 3, b"".join(bad), *args)
                self.assertTrue(sent)
                self.assertEqual(outcome["status"], "CONTEXT_STOPPED")
                self.assertFalse((root / "output").exists())
            with self.assertRaisesRegex(ValueError, "CONTEXT_EXTRA_REPLY"):
                app.finish((BytesIO(frames[0]), BytesIO()))

            writer, reader = BytesIO(), BytesIO(b"".join(frames))
            options = SimpleNamespace(check=None, compare=None, snapshot=None, out=root / "output", coach=None, program=None,
                                      at=None, rule=None, stdio=True, reuse=identity(base), streams=(reader, writer))
            with app.ledger.verified_batch():
                receipt = app.run(options, {}, app.recovery.Checkpoints(options))
            self.assertTrue(writer.closed)
            self.assertEqual(receipt["report"]["measurements"], [expected])
            self.assertEqual(receipt["streamed_this_command"], len(frames))
            page = source / "index.html"
            before = page.read_bytes()
            original = app.public.line

            def changed(*values):
                page.write_bytes(b"!" + before[1:])
                return original(*values)

            with patch.object(app.public, "line", changed):
                stopped, questions = stream(self, 3, frames[0], *args[:-1], root / "stopped")
                self.assertEqual((stopped["reason"], len(questions)), ("LAB_CHANGED", 1))
            page.write_bytes(before)
            self.assertFalse((root / "stopped").exists())

    def test_desk_context_moved_pair_reconstructs_without_client_and_rejects_different_parents(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        folder = board.folder.parent
        original = call(self, 2, "desk-coach", "--entry", *packet(board, "原件"), "--out", folder / "source")
        cmd = ("desk-context", "--coach", *identity(original), "--program", 1)
        a = call(self, 2, *cmd, "--at", 1, 4, "--rule", coach.MEMORY, "--out", folder / "a")
        b = call(self, 2, "desk-context", "--reuse", *identity(a), "--rule", "receipts-first", "--out", folder / "b")
        other = call(self, 2, *cmd, "--at", 1, 3, "--rule", coach.MEMORY, "--out", folder / "c")
        start = ("desk-context", "--compare", *identity(a))
        self.assertEqual(call(self, 3, *start, *identity(other))["reason"], "CONTEXT_DIFFERENT_SOURCE")
        self.assertEqual(call(self, 3, *start, *identity(a))["reason"], "CONTEXT_PAIR")
        pair = call(self, 2, *start, *identity(b), "--out", folder / "pair")
        self.assertEqual(pair["report"]["comparison"]["inputs"], [identity(a)[1], identity(b)[1]])
        moved = copytree(folder / "pair", folder / "异地")
        check = ("desk-context", "--check", moved, identity(pair)[1])
        before = hashes(moved)
        with patch.object(app, "exchange", side_effect=AssertionError("client")), \
                patch.object(answer_questions, "dispatch", side_effect=AssertionError("SDK")):
            verified = call(self, 2, *check)
            self.assertEqual(verified["report"], pair["report"])
            self.assertEqual(verified["streamed_this_command"] + verified["new_refund_attempts"], 0)
        self.assertEqual(call(self, 3, *check, "--out", folder / "new")["reason"], "CHECK_READ_ONLY")
        self.assertEqual(call(self, 3, *start, *identity(b), "--out", moved)["reason"], "OUTPUT_EXISTS")
        self.assertEqual(before, hashes(moved))
        for path in ("index.html", "coach.json", "review/handoff-01.json", "a/report.json", "b/english.html"):
            p = moved / path
            saved = p.read_bytes()
            p.write_bytes(b"!" + saved[1:])
            self.assertEqual(call(self, 3, *check)["status"], "CONTEXT_STOPPED")
            p.write_bytes(saved)
        (moved / "extra").write_bytes(b"untrusted")
        self.assertEqual(call(self, 3, *check)["reason"], "UNEXPECTED_FILE")
        (moved / "extra").unlink()
        (moved / "index.html").unlink()
        self.assertEqual(call(self, 3, *check)["reason"], "MISSING_FILE")
        self.assertEqual(hashes(folder / "pair"), before)

    def test_desk_context_no_questions_for_an_unlocated_handoff_or_stale_preview(self):
        board = self.waiting_desk()
        pending = board.pin
        first = act(board, "retest", context=True)
        info = strict(first["context"].encode())
        self.assertEqual(digest(info), first["sha256"])
        self.assertEqual(info["reports"][-1]["measurements"][0]["summary"]["gaps"], 6)
        act(board, "deliver", item=5)
        with self.assertRaisesRegex(refund_desk.server.Rejected, "STALE_RECORD"):
            board.command({"op": "retest", "context": True, "expect": pending})
        for extra in ({"coach": True}, {"program": 1}, {"at": [1, 4]}):
            with self.assertRaises(refund_desk.server.Rejected):
                act(board, "retest", context=True, **extra)
        before = board.snapshot(), hashes(board.folder)
        checked = strict(act(board, "retest", context=True)["context"].encode())
        self.assertEqual(checked["selected"], 3)
        self.assertEqual(checked["shared"], [4, 4, 4, 3])
        self.assertEqual([r["target"]["at"][1] for r in checked["reports"]], [1, 2, 3, 4])
        self.assertEqual((board.snapshot(), hashes(board.folder)), before)
        open_for(board)
        with self.assertRaises(refund_desk.server.Rejected):
            act(board, "retest", context=True)
        file = packet(board, "未定位")
        out = board.folder.parent / "blocked"
        with patch.object(context, "measure", side_effect=AssertionError("candidate")):
            failed = call(self, 3, "desk-context", "--entry", *file, "--out", out)
            self.assertEqual(failed["reason"], "CONTEXT_NOT_REACHED")
            self.assertFalse(out.exists())
            self.assertEqual(call(self, 3, "desk-context", "--new", "--at", 1, 4)["reason"], "CONTEXT_POSITION")

    def test_desk_context_interrupted_save_preserves_the_read_only_recovery_point(self):
        board = self.waiting_desk()
        sample = packet(board, "进度")
        folder = board.folder.parent / "stopped"
        command = ("desk-context", "--entry", *sample, "--out", folder)
        write = app.io.write_new

        def interrupt(path, data):
            write(path, data)
            if path == folder / "report.json":
                raise KeyboardInterrupt

        with patch.object(app.io, "write_new", interrupt):
            receipt = call(self, 3, *command)
        self.assertEqual((receipt["reason"], receipt["next"]), ("INTERRUPTED", "CHECK_LAST_SAVE"))
        before = hashes(folder)
        rejected = call(self, 3, *cli(receipt["inspect"]))
        self.assertEqual((rejected["reason"], rejected["component"]), ("MISSING_FILE", "coach.json"))
        self.assertEqual(call(self, 3, *command)["reason"], "OUTPUT_EXISTS")
        self.assertEqual(before, hashes(folder))

    def test_desk_context_snapshot_recreates_the_selected_round_and_rejects_wrong_progress(self):
        board = self.waiting_desk()
        pending = packet(board, "pending")
        act(board, "deliver", item=5)
        full = packet(board, "full")
        model = strict(act(board, "retest", context=True)["context"].encode())
        index = 1
        snap = model["snapshot"]
        file = board.folder.parent / "selected.json"
        saved = {"schema": snap["schema"], "handoff_sha256": snap["handoff_sha256"], "a": snap["a"],
                 "coach": model["parent"]["report"], "report": model["reports"][index]}
        file.write_bytes(canonical(saved))
        base = ("desk-context", "--entry", *full, "--snapshot", file)
        selected = (*base, snap["pins"][index])
        self.assertEqual(snap["pins"][index], digest(saved))
        self.assertEqual(call(self, 3, *base, snap["pins"][0])["reason"], "WRONG_RETEST_FILE")
        self.assertEqual(call(self, 3, *selected, "--rule", "receipts-first")["reason"], "CONTEXT_SNAPSHOT")
        different = call(self, 3, "desk-context", "--entry", *pending, "--snapshot", file, digest(saved))
        self.assertEqual(different["reason"], "CONTEXT_HANDOFF")
        with patch.object(app, "create", side_effect=AssertionError("new round")):
            result = call(self, 2, *selected, "--out", board.folder.parent / "restored")
        self.assertEqual(result["status"], "CONTEXT_RESTORED")
        self.assertEqual(result["report_sha256"], model["pins"][index])
        self.assertEqual(result["report"]["target"]["at"], [1, 2])
        self.assertEqual(result["report"], call(self, 2, *cli(result["check"]))["report"])
        self.assertEqual(Path(result["folder"], "coach.json").read_bytes(), canonical(saved["coach"]))
        saved["report"]["measurements"][0]["summary"]["history_changed"] = True
        file.write_bytes(canonical(saved))
        self.assertEqual(call(self, 3, *base, digest(saved))["reason"], "CONTEXT_CHANGED")
