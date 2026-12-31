"""A closed answer pipe leaves the sent question open. A different reviewer cannot fill it in."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import BytesIO, StringIO
from shutil import copytree
from types import SimpleNamespace
from unittest.mock import patch

from ci.refund_desk_bench_checks import BAD, GOOD, verified
from ci.refund_desk_clue_checks import act
from ci.refund_desk_coach_checks import NONCE, client, identity
from ci.refund_desk_customer_checks import packet
from ci.refund_desk_lab_checks import fixture
from ci.refund_desk_recovery_checks import cli
from ci.refund_desk_retest_checks import frame, stream
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_consult as protocol, refund_desk_coach as teacher, refund_desk_rescue as host, refund_walk
from integrations.openjiuwen.inquiry import desk_coach as coach, desk_probe as probe, desk_rescue as rescue
from integrations.openjiuwen.inquiry import desk_retest as trial, refund_desk as desk, refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def sequence(doc, rule=GOOD):
    return [(s["paper"]["questions"][0], s["response"]["answers"][0])
            for s in trial.run(doc, rule=rule)["steps"]]


def single(case, doc):
    return rescue.Inputs(verified(case, doc)[1])


def cut(data, pairs, index, *, nonce=None, lab=None):
    return rescue.interrupted(data, nonce, lab, pairs[:index], pairs[index][0])


def exercise(case, rule):
    (source, items), a, b = fixture(case)
    original, paper = probe.build(source, items, a, b, "8" * 32, examples=True)
    lab = {"sha256": digest(original), "round": original["round"], "examples": True, "answers": None}
    pairs = []
    answer = client(rule)

    def collect(question):
        reply = answer(question)
        pairs.append((question, reply))
        return reply

    coach.build(source, items, original, paper, None, NONCE, [coach.EXTERNAL], {}, respond=collect)
    return rescue.Inputs(items, source, a, b), pairs, lab


class DeskRescueChecks:
    def test_desk_rescue_only_a_fully_sent_question_can_be_left_open(self):
        doc = desk.begin(self.desk_case(), 2, "both")
        question, answer = sequence(doc)[0]
        line = canonical({"reply": answer, "reply_sha256": digest(answer)}) + b"\n"
        seen = []

        class Short(BytesIO):
            def write(self, data):
                return super().write(data[:-1])

        with self.assertRaisesRegex(ValueError, "CHECK_PROMPT_WRITE"):
            protocol.stream_answer(BytesIO(), Short(), question, on_disconnect=seen.append)
        for content in (line[:-1], b" ", b"\n", b"x" * 4097, b"{}\n"):
            with self.assertRaises(ValueError):
                protocol.stream_answer(BytesIO(content), BytesIO(), question, on_disconnect=seen.append)
        self.assertEqual(seen, [])
        outgoing = BytesIO()
        with self.assertRaisesRegex(ValueError, "ANSWER_STREAM_ENDED"):
            protocol.stream_answer(BytesIO(), outgoing, question, on_disconnect=seen.append)
        self.assertEqual(seen, [question])
        self.assertEqual(strict(outgoing.getvalue()), {"prompt": question, "prompt_sha256": digest(question)})

    def test_desk_rescue_waits_for_eof_after_closing_questions_without_consuming_a_second_frame(self):
        for trailer in (b"", b" ", b"\n", b"x" * 9000):
            writer = BytesIO()

            class Peer(BytesIO):
                def read(peer, n=-1):
                    self.assertTrue(writer.closed)
                    self.assertEqual(n, 1)
                    return super().read(n)

            reader = Peer(trailer)
            if trailer:
                with self.assertRaisesRegex(ValueError, "EXTRA_REPLY"):
                    protocol.finish_stream((reader, writer))
            else:
                protocol.finish_stream((reader, writer))
            self.assertEqual(reader.tell(), min(1, len(trailer)))

    def test_desk_rescue_another_agent_sees_only_the_facts_at_the_missing_step(self):
        case = self.desk_case()
        doc = desk.deliver(case, desk.deliver(case, desk.begin(case, 5, "ticket"), 1), 5)
        inputs = single(case, doc)
        pairs = sequence(doc)
        self.assertEqual([a["action"] for q, a in pairs],
                         ["ask_operator", "ask_operator", "receipts", "state", "rolled_back"])
        for index, (expected, _) in enumerate(pairs):
            original = cut(inputs, pairs, index)
            pin = digest(original)
            fresh = rescue.take_over(inputs, original)
            self.assertEqual(digest(original), pin)
            self.assertEqual(fresh["parent_sha256"], pin)
            self.assertEqual(fresh["accepted"], original["accepted"])
            self.assertEqual(fresh["pending"]["question"], expected)
            self.assertNotIn("reply", fresh["pending"])
            self.assertFalse(fresh["original_complete"] or fresh["writes_authorized"] or fresh["refund_attempts"])
            self.assertTrue(fresh["original_review"] and fresh["review"])
            route = fresh["reviewer"]["route"]
            first = route["steps"][0]["question"]
            self.assertNotEqual(first["session"], expected["session"])
            self.assertEqual(dict(first, session=expected["session"]), expected)
            self.assertEqual(route["steps"][-1]["reply"]["action"], "rolled_back")
            self.assertEqual(rescue.verify(inputs, fresh), fresh)
            if index == 3:
                self.assertNotIn("state", first["view"]["observations"])
                self.assertEqual(first["view"]["observations"]["receipts"]["rows"], [])
                self.assertEqual(original["accepted"][2]["result"]["source_step"], 4)
                self.assertEqual(route["steps"][0]["source_step"], 3)
                self.assertEqual([c["name"] for c in route["bursts"][0]], ["rp_desk_state", "rp_desk_propose"])
        with self.assertRaisesRegex(ValueError, "RESCUE_ALREADY_COMPLETE"):
            rescue.interrupted(inputs, None, None, pairs, pairs[-1][0])

    def test_desk_rescue_recomputes_each_saved_position_despite_a_fresh_outer_digest(self):
        case = self.desk_case()
        doc = desk.begin(case, 2, "both")
        data = single(case, doc)
        pairs = sequence(doc)
        record = rescue.take_over(data, cut(data, pairs, 1))
        for path, value in (
            (("accepted", 0, "result", "source_step"), 1), (("accepted", 0, "slots"), [1, 2]),
            (("accepted", 0, "reply"), pairs[1][1]), (("accepted", 0, "reply_sha256"), "a" * 64),
            (("pending", "question"), pairs[0][0]), (("pending", "stage"), "single"),
            (("pending", "prompt_sha256"), "a" * 64), (("parent_sha256",), None),
            (("reviewer", "route", "steps", 0, "question"), pairs[1][0]),
            (("reviewer", "route", "bursts"), []), (("original_complete",), True),
            (("inputs", "entries"), []), (("review",), False), (("earlier_stops",), [0]),
        ):
            fake = deepcopy(record)
            where = fake
            for key in path[:-1]:
                where = where[key]
            where[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                rescue.verify(data, fake)
        with self.assertRaisesRegex(ValueError, "RESCUE_ALREADY_REVIEWED"):
            rescue.take_over(data, record)

    def test_desk_rescue_previous_retry_stays_blocked_and_duplicate_sources_share_one_position(self):
        data, pairs, lab = exercise(self.desk_case(), coach.MEMORY)
        record = cut(data, pairs, len(pairs)-1, nonce=NONCE, lab=lab)
        stops = record["earlier_stops"]
        held = [record["accepted"][s["index"]] for s in stops]
        blocked = [e for e in held if e["result"]["reason"] == "RETRY_FORBIDDEN"]
        self.assertEqual([e["slots"] for e in blocked], [[2, 4], [3]])
        self.assertTrue(all(e["stage"] == "conversation" for e in held))
        fresh = rescue.take_over(data, record)
        self.assertEqual(fresh["earlier_stops"], stops)
        self.assertEqual(fresh["refund_attempts"], 0)
        self.assertEqual(rescue.verify(data, fresh), fresh)
        for key in ("earlier_stops", "accepted"):
            with self.assertRaises(ValueError):
                rescue.verify(data, {**fresh, key: fresh[key][1:]})

    def test_desk_rescue_an_isolated_question_after_a_detour_is_not_an_investigation(self):
        data, pairs, lab = exercise(self.desk_case(), "by-evidence")
        # A detour after both originals never reached the receipts-first probe. It is asked in isolation.
        target = cut(data, pairs, len(pairs)-1, nonce=NONCE, lab=lab)
        self.assertEqual(target["pending"]["stage"], "single")
        result = rescue.take_over(data, target)
        one = result["reviewer"]
        self.assertEqual(one["mode"], "single")
        self.assertNotIn("route", one)
        self.assertEqual(one["question"]["view"], target["pending"]["question"]["view"])
        self.assertEqual(one["reply"]["action"], "state")
        self.assertNotEqual(one["question"]["session"], target["pending"]["question"]["session"])
        self.assertEqual(len(host.view.observations(data, result)), len(result["accepted"]))
        for bad in (dict(target, round="f" * 32), dict(target, lab=dict(lab, examples=False)),
                    dict(target, lab=dict(lab, round=NONCE)), dict(target, lab=dict(lab, sha256="a" * 64))):
            with self.assertRaises(ValueError):
                rescue.verify(data, bad)

    def test_desk_rescue_missing_record_and_unusable_read_do_not_turn_into_an_empty_receipt(self):
        case = self.desk_case()
        doc = desk.begin(case, 6, "both")
        data = single(case, doc)
        pairs = sequence(doc, "by-evidence")
        stop = cut(data, pairs, 0)
        review = rescue.take_over(data, stop)
        self.assertEqual(review["reviewer"]["follow_up"]["kind"], "READ_UNAVAILABLE")
        steps = review["reviewer"]["route"]["steps"]
        self.assertEqual([s["reply"]["action"] for s in steps], ["state", "hold"])
        self.assertIsNone(host.view.observations(data, review)[0]["value"]["snapshot"])
        self.assertNotIn("receipts", steps[-1]["question"]["view"]["observations"])
        # An earlier request for a read with no archived result must stay a gap, even after takeover.
        source, items = verified(case, doc, desk.begin(case, 2, "both"))
        collected = []

        def choose(question):
            reply = sheet.propose(question, "receipts")
            collected.append((question, reply))
            return reply

        group = rescue.Inputs(items, source)
        with self.assertRaisesRegex(ValueError, "RESCUE_ALREADY_COMPLETE"):
            rescue.replay(group, NONCE, None, choose, {})
        pending = cut(group, collected, 1, nonce=NONCE)
        taken = rescue.take_over(group, pending)
        self.assertEqual(taken["earlier_stops"], [
            {"index": 0, "follow_up": {"kind": "NO_RECORDED_READ", "items": ["receipts"]}}])
        self.assertIsNone(host.view.observations(group, taken)[0])
        self.assertNotEqual(steps[-1]["question"]["session"], taken["pending"]["question"]["session"])

    def test_desk_rescue_partial_frame_and_bytes_after_a_decision_are_not_handoffs(self):
        board = self.waiting_desk()
        act(board, "begin", turn=2, start="both")
        lines = list(map(frame, trial.run(board.doc, rule=BAD)["steps"]))
        dest, stop = (board.folder.parent / name for name in ("complete.json", "private"))
        cmd = ("desk-retest", *packet(board, "source"), "--out", dest, "--on-disconnect", stop)
        # Exercise framing against one verified input. Then cross the actual CLI boundary with bad and good streams.
        args = refund_walk.arguments().parse_args([*map(str, cmd), "--stdio", "--json"])
        done = b"".join(lines)
        for raw in [lines[0]+x for x in (b"\n", b"{}", b"x"*5000, lines[-1][:-1], lines[0])] + [
                done+b"x", done+b"\n"]:
            args.streams = BytesIO(raw), BytesIO()
            with self.assertRaises(ValueError):
                host.single.run(board.doc, args, board.check, {}, host.recovery.Checkpoints(args))
            self.assertFalse(dest.exists() or stop.exists())
        response, sent = stream(self, 3, done + lines[-1], *cmd)
        self.assertEqual(response["reason"], "EXTRA_REPLY")
        self.assertEqual(len(sent), len(lines))
        self.assertNotIn("interruption", response)
        self.assertFalse(dest.exists() or stop.exists())
        response, _ = stream(self, 2, done, *cmd)
        self.assertEqual(canonical(response["test"]), dest.read_bytes())
        self.assertFalse(stop.exists())

    def test_desk_rescue_private_portable_handoff_rechecks_originals_and_answers_without_contact(self):
        b = self.waiting_desk()
        act(b, "deliver", item=5)
        original = hashes(b.folder)
        local = b.folder.parent
        stop, done, moved, out = (local / name for name in ("交接 a", "full.json", "接收 b", "另案"))
        cmd = ("desk-retest", b.path, b.pin, "--case", *b.pair, "--out", done, "--on-disconnect", stop)
        steps = trial.run(b.doc, rule=GOOD)["steps"]
        response, public = stream(self, 3, b"".join(map(frame, steps[:3])), *cmd)
        saved = response["interruption"]
        self.assertEqual(response["reason"], "ANSWER_STREAM_ENDED")
        self.assertEqual(response["next"], "REVIEW_INTERRUPTION")
        self.assertEqual((saved["answered"], saved["turn"]), (3, 4))
        self.assertEqual([q["prompt"] for q in public], [s["paper"]["questions"][0] for s in steps[:4]])
        for k in (b"on-disconnect", b"handoff", b"report_sha256", b".local", b"take_over"):
            self.assertNotIn(k, canonical(public))
        self.assertFalse(done.exists())
        self.assertEqual(hashes(b.folder), original)
        self.assertEqual({p.name for p in stop.iterdir()}, {"handoff-01.json", "index.html", "report.json"})
        copytree(stop, moved)
        baseline = hashes(moved)
        pin = saved["report_sha256"]
        with patch.object(protocol, "stream_answer", side_effect=AssertionError("recontacted")), \
                patch.object(host.sdk, "dispatch", side_effect=AssertionError("invoked SDK")):
            checked = call(self, 2, "desk-rescue", "--check", moved, pin)
            self.assertEqual(checked["report"], strict((stop / "report.json").read_bytes()))
            self.assertEqual(cli(saved["check"])[-1], pin)
            review = call(self, 2, *cli(checked["take_over"]), "--out", out)
            self.assertEqual(review["report"]["parent_sha256"], pin)
            self.assertNotIn("take_over", review)
            self.assertIsNone(review["sdk_this_command"])
            self.assertEqual(call(self, 2, *cli(review["check"]))["report"], review["report"])
            for en, text in ((False, "原程序未答"), (True, "No retry")):
                with redirect_stdout(StringIO()) as out_text:
                    host.view.show(review, en)
                self.assertIn(text, out_text.getvalue())
        self.assertEqual(hashes(moved), baseline)
        self.assertEqual(hashes(stop), baseline)
        self.assertEqual(hashes(b.folder), original)
        self.assertNotEqual(hashes(out), baseline)
        self.assertEqual((out / "handoff-01.json").read_bytes(), (moved / "handoff-01.json").read_bytes())

    def test_desk_rescue_refuses_changed_input_and_conflicting_outputs_before_publication(self):
        b, item, doc = self.packet()
        local = b.folder.parent
        stop, dest = local / "first", local / "save"
        base = ("desk-retest", item, digest(doc))
        cmd = (*base, "--on-disconnect", stop)
        for flags in (("--out", stop), ("--out", item)):
            error, sent = stream(self, 3, b"", *cmd, *flags)
            self.assertEqual(sent, [])
            self.assertNotIn("interruption", error)
        self.assertEqual(call(self, 3, *cmd, "--rule", GOOD)["reason"], "RESCUE_STDIO_REQUIRED")
        self.assertFalse(stop.exists())
        receive = protocol.stream_answer

        def edit(*args, **kwargs):
            item.write_bytes(b"changed while waiting")
            return receive(*args, **kwargs)

        with patch.object(protocol, "stream_answer", side_effect=edit):
            error, sent = stream(self, 3, b"", *cmd, "--out", dest)
        self.assertEqual(len(sent), 1)
        self.assertNotIn("interruption", error)
        self.assertFalse(stop.exists() or dest.exists())

    def test_desk_rescue_stale_digest_modified_page_or_missing_entry_cannot_start_a_reviewer(self):
        b, item, doc = self.packet()
        local = b.folder.parent
        stop, dest = local / "first", local / "save"
        response, _ = stream(self, 3, b"", "desk-retest", item, digest(doc), "--on-disconnect", stop)
        receipt = response["interruption"]
        self.assertEqual((receipt["answered"], receipt["turn"]), (0, 1))
        check = cli(receipt["check"])
        self.assertEqual(call(self, 3, *check, "--out", dest)["reason"], "CHECK_READ_ONLY")
        take = cli(receipt["take_over"])
        with patch.object(host.sdk.native, "session", side_effect=AssertionError("started SDK")):
            # The fixture project has no SDK lock. A wrong executable with an intact lock is a different failure.
            opts = (*take, "--out", dest, "--sdk-python", local / "wrong")
            self.assertEqual(call(self, 3, *opts)["reason"], "SDK_LAYOUT_UNAVAILABLE")
            with patch.object(host.sdk.setup, "layout", return_value={"python": local / "pinned"}):
                self.assertEqual(call(self, 3, *opts)["reason"], "USE_PINNED_PROJECT_SDK")
        self.assertFalse(dest.exists() or (local / "save.react").exists())
        with patch.object(rescue, "take_over", side_effect=AssertionError("started reviewer")):
            call(self, 3, *take[:-1], "0"*64, "--out", dest)
            for name in ("handoff-01.json", "index.html", "report.json"):
                path = stop / name
                original = path.read_bytes()
                path.write_bytes(b"!" + original[1:])
                self.assertNotIn("report", call(self, 3, *take, "--out", dest))
                path.write_bytes(original)
            (stop / "handoff-01.json").unlink()
            call(self, 3, *take, "--out", dest)
        self.assertFalse(dest.exists())

    def test_desk_rescue_bench_preserves_the_compared_round_and_stops_before_a_new_record(self):
        local, cmd = self.bench_fixture()
        base = call(self, 2, *cmd, "--rule", BAD, "--out", local / "A")
        rows = base["report"]["rows"]
        steps = [s for r in rows[:2] for s in r["test"]["steps"]]
        dest, interrupted = local / "B", local / "interrupt"
        bad, public = stream(self, 3, b"".join(map(frame, steps)), *cmd, "--against", *identity(base),
                             "--out", dest, "--on-disconnect", interrupted)
        self.assertFalse(dest.exists())
        self.assertTrue((interrupted / "a.json").exists())
        checked = call(self, 2, *cli(bad["interruption"]["check"]))
        report = checked["report"]
        self.assertEqual(report["pending"]["slots"], rows[2]["slots"])
        self.assertEqual(report["pending"]["question"], public[-1]["prompt"])
        self.assertEqual(report["inputs"]["a"], base["report_sha256"])
        self.assertNotEqual(public[-1]["prompt"]["session"], public[-2]["prompt"]["session"])
        self.assertEqual(report["round"], base["report"]["round"])
        self.assertTrue(report["earlier_stops"])
        self.assertEqual(len(public), len(steps)+1)

    def test_desk_rescue_saved_lab_cannot_upgrade_an_isolated_question_to_an_sdk_route(self):
        board = self.waiting_desk()
        act(board, "deliver", item=5)
        local = board.folder.parent
        lab = call(self, 2, "desk-lab", "--entry", *packet(board, "案卷"), "--out", local / "lab")
        _, data, original, paper, _ = teacher.bundle.read(identity(lab), {}, teacher.lab.render)
        replies = []
        choose = client(coach.MEMORY)

        def reply(prompt):
            answer = choose(prompt)
            replies.append(canonical({"reply": answer, "reply_sha256": digest(answer)}) + b"\n")
            return answer

        teacher.coach.build(data.source, data.items, original, paper, None, NONCE,
                            [coach.EXTERNAL], {}, respond=reply)
        dest, stop = local / "coach", local / "stopped"
        with patch.object(teacher, "uuid4", return_value=SimpleNamespace(hex=NONCE)):
            res, _ = stream(self, 3, b"".join(replies[:-1]), "desk-coach", "--lab", *identity(lab),
                            "--out", dest, "--on-disconnect", stop)
        self.assertFalse(dest.exists())
        info = res["interruption"]
        self.assertEqual((info["stage"], info["earlier_stops"]), ("single", 1))
        take = cli(info["take_over"])
        with patch.object(host.sdk, "dispatch", side_effect=AssertionError("SDK for a single question")):
            bad = call(self, 3, *take, "--out", dest, "--sdk-python", local / "never")
            self.assertEqual(bad["reason"], "RESCUE_SINGLE_ONLY")
        self.assertFalse(dest.exists())
        answer = call(self, 2, *take, "--out", dest)
        self.assertEqual(answer["report"]["reviewer"]["mode"], "single")
        self.assertEqual(call(self, 2, *cli(answer["check"]))["report"], answer["report"])
        self.assertEqual(call(self, 3, "desk-rescue", "--take-over", *identity(answer),
                              "--out", local / "extra")["reason"], "RESCUE_ALREADY_REVIEWED")
