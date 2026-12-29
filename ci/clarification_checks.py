"""The chooser has a bounded public table, never a path, stored file, or unasked answer."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import permutations
from pathlib import Path
from shutil import copytree
import subprocess
import sys
from unittest.mock import Mock, patch

from community.openjiuwen import ask_evidence, clarify, evidence as desk
from community.openjiuwen.examples import one_read
from demo import clarify as cli
from integrations.openjiuwen.inquiry import clarification as trial
from integrations.openjiuwen.inquiry import clarify_agent
from integrations.openjiuwen.inquiry.sources import canonical, strict
from runtime.runproof_runtime.effectwitness import product_local_session


def table():
    return {"schema": "runproof-clarify/v1", "session": "a" * 32, "limit": 2,
            "fields": ["channel", "station", "batch"],
            "rows": [["web", "a", "am"], ["web", "a", "pm"], ["web", "a", "eve"],
                     ["shop", "a", "am"], ["shop", "b", "am"], ["shop", "c", "am"]], "answers": []}


def answer(state, value=None, kind="value"):
    step = clarify.decide(state)
    return {**state, "answers": [*state["answers"], clarify.reply(step, kind, value)]}


class ClarificationChecks:
    @staticmethod
    def custodian():
        book, pending, original = one_read.setup()
        notice, = desk.issued(pending)
        request = desk.encode(pending["requests"][notice["file"]])
        catalog = {k: v for k, v in table().items() if k not in ("schema", "answers")}
        return (book, request, notice["to"], notice["reference"]), ["receipt"] * 6, catalog, original

    def test_clarify_two_public_questions_then_one_read_no_hidden_originals(self):
        scope, notes, catalog, original = self.custodian()
        seen, reads = [], []

        def choose(public):
            seen.append(canonical(public))
            return clarify.decide(public)

        def send(step):
            return clarify.reply(step, "value", {"channel": "shop", "station": "b"}[step["field"]])

        def fetch(n):
            reads.append(n)
            return original

        report, raw = ask_evidence.resolve(scope, notes, catalog, send, fetch, chooser=choose)
        self.assertEqual([len(strict(v)["answers"]) for v in seen], [0, 1, 2])
        self.assertEqual(reads, [5])
        self.assertEqual((report["selection"]["status"], raw), ("MATCH", original))
        for v in seen:
            self.assertEqual(set(strict(v)), set(table()))
            for private in [scope[-1].encode(), original, desk.digest(original).encode(), b"receipt"]:
                self.assertNotIn(private, v)
        wrong = Mock(return_value=b"private-other-file")
        report, raw = ask_evidence.resolve(scope, notes, catalog, send, wrong)
        wrong.assert_called_once_with(5)
        self.assertIsNone(raw)
        self.assertEqual(report["selection"]["status"], "WRONG_FILE")
        self.assertNotIn(desk.digest(wrong.return_value).encode(), canonical(report))

    def test_clarify_no_open_after_refusal_changed_catalog_or_worker_disagreement(self):
        scope, notes, catalog, original = self.custodian()
        fetch = Mock(side_effect=AssertionError("do not read anything"))
        respond = Mock(side_effect=lambda step: clarify.reply(step, "refused"))
        report, raw = ask_evidence.resolve(scope, notes, catalog, respond, fetch)
        self.assertIsNone(raw)
        self.assertEqual(report["selection"]["reads"], 0)
        self.assertEqual(respond.call_count, 1)
        self.assertRaisesRegex(ValueError, "CHOOSER_DISAGREEMENT", ask_evidence.resolve, scope,
                               notes, catalog, respond, fetch, chooser=lambda _: {"position": 1})
        self.assertRaises(ValueError, ask_evidence.resolve, (*scope[:2], "other", scope[-1]),
                          notes, catalog, respond, fetch)
        self.assertEqual(respond.call_count, 1)

        def swapped(step):
            catalog["rows"].reverse()
            return clarify.reply(step, "value", "web")

        self.assertRaisesRegex(ValueError, "CATALOG_CHANGED", ask_evidence.resolve,
                               scope, notes, catalog, swapped, fetch)
        fetch.assert_not_called()

    def test_clarify_two_chances_change_the_best_first_question(self):
        state = table()
        short = {**state, "limit": 1}
        choice, longer = map(clarify.decide, (short, state))
        self.assertEqual((choice["field"], longer["field"]), ("station", "channel"))
        self.assertEqual([i["separable"] for i in choice["options"]], [0, 2, 2])
        self.assertEqual([i["separable"] for i in longer["options"]], [6, 4, 4])
        for value, expected in [("web", "batch"), ("shop", "station")]:
            turn = answer(state, value)
            next_step = clarify.decide(turn)
            self.assertEqual(next_step["field"], expected)
            self.assertEqual(len(next_step["remaining"]), 3)
            picks = [clarify.decide(answer(turn, row[state["fields"].index(expected)]))
                     for row in state["rows"] if row[0] == value]
            self.assertEqual([s["position"] for s in picks], next_step["remaining"])
            self.assertTrue(all(s["action"] == "pick" and not s["writes_authorized"] for s in picks))
        self.assertEqual(clarify.decide(answer(short, "a"))["reason"], "LIMIT")
        self.assertEqual(clarify.decide(answer(short, "c"))["position"], 6)

    def test_clarify_row_order_never_breaks_a_tie_or_selects_a_different_file(self):
        state = table()
        for rows in permutations(state["rows"][:3]):
            cur = {**state, "rows": list(rows)}
            self.assertEqual(clarify.decide(cur)["field"], "batch")
            for i, row in enumerate(rows, 1):
                self.assertEqual(clarify.decide(answer(cur, row[2]))["position"], i)
        unknown = {**state, "rows": [["web", "a", "am"], ["web", "a", None]]}
        self.assertEqual(clarify.decide(unknown)["action"], "stop")
        identical = {**state, "rows": [state["rows"][0]] * 4}
        self.assertEqual(clarify.decide(identical)["reason"], "INDISTINGUISHABLE")
        one = {**state, "limit": 1, "rows": state["rows"][:2] + state["rows"][3:5]}
        self.assertEqual(clarify.decide(one)["options"][0]["separable"], 0)

    def test_clarify_missing_refused_and_contradictory_are_different(self):
        state = table()
        refusal = clarify.decide(answer(state, None, "refused"))
        self.assertEqual((refusal["position"], refusal["reason"]), (0, "REFUSED"))
        blocked = clarify.decide(answer(state, "elsewhere"))
        self.assertEqual((blocked["remaining"], blocked["reason"]), ([], "CONFLICT"))
        next_one = answer(state, None, "unavailable")
        self.assertEqual(clarify.decide(next_one)["field"], "station")
        self.assertEqual(clarify.decide(answer(next_one, "b"))["position"], 5)
        self.assertEqual(clarify.decide(answer(next_one, None, "unavailable"))["reason"], "LIMIT")
        self.assertEqual(clarify.decide({**state, "limit": 0})["action"], "stop")
        self.assertRaises(ValueError, clarify.reply, refusal, "value", "web")

    def test_clarify_every_reply_is_bound_to_the_current_turn_and_offer(self):
        original = table()
        first = answer(original, "web")
        keep = deepcopy(first)
        done = answer(first, "pm")
        self.assertEqual(first, keep)
        for edit in [{"session": "b" * 32}, {"rows": first["rows"][::-1]}, {"limit": 1},
                     {"fields": ["source", "station", "batch"]}]:
            self.assertRaises(ValueError, clarify.decide, {**first, **edit})
        for edit in [{"kind": "refused"}, {"field": "batch"}, {"value": True},
                     {"question_sha256": "a" * 64}, {"path": "x"}]:
            self.assertRaises(ValueError, clarify.decide,
                              {**first, "answers": [{**first["answers"][0], **edit}]})
        for replay in [first["answers"] * 2, done["answers"][::-1],
                       answer(original, None, "refused")["answers"] + first["answers"]]:
            self.assertRaises(ValueError, clarify.decide, {**first, "answers": replay})

    def test_clarify_a_misremembered_category_never_admits_the_wrong_file(self):
        scope, _, catalog, original = self.custodian()
        for count, expected in ((6, (18, 12)), (3, (5, 1))):
            wrong = matched = 0
            for target in range(count):
                rows, order = trial.layout(count, "available", (2*target+1) % count)
                correct = order.index(target) + 1
                for column, label in enumerate(trial.COLUMNS):
                    actual = rows[correct-1][column]
                    for other in sorted({row[column] for row in rows} - {actual}):
                        claims = dict(zip(trial.COLUMNS, rows[correct-1]))
                        claims[label] = other

                        def answer_one(step):
                            return clarify.reply(step, "value", claims[step["field"]])

                        fetch = Mock(side_effect=lambda n: original if n == correct else b"different")
                        exchange, received = ask_evidence.resolve(
                            scope, ["snapshot.json"] * count, {**catalog, "rows": rows}, answer_one, fetch)
                        asked = [a["field"] for a in exchange["public"]["answers"]]
                        selection = exchange["selection"]
                        fetch.assert_called_once_with(selection["position"])
                        if label in asked:
                            wrong += 1
                            self.assertEqual((selection["status"], received), ("WRONG_FILE", None))
                        else:
                            matched += 1
                            self.assertEqual((selection["status"], received), ("MATCH", original))
            self.assertEqual((wrong, matched), expected)

    def test_clarify_accepts_only_bounded_opaque_categories(self):
        state = table()
        for patch in [{"limit": True}, {"limit": 3}, {"limit": -1}, {"session": "xx"},
                      {"answers": {}}, {"path": "anything"}, {"fields": ["x", "x", "z"]},
                      {"fields": ["a"] * 7}, {"fields": [True]}, {"rows": []}, {"rows": state["rows"] * 3},
                      {"rows": [["a"]]}, {"rows": [["x", "y", "z"], ["y", "x", False]]},
                      {"rows": [["a", "b", "c"], ["b", "c", "d/private"]]}]:
            self.assertRaises(ValueError, clarify.decide, {**state, **patch})
        full = {**state, "rows": [[str(i), "x", "y"] for i in range(16)]}
        self.assertEqual(clarify.decide(answer(full, "15"))["position"], 16)

    def test_clarify_one_file_external_process_has_no_working_tree_dependency(self):
        file = self.root / "worker.py"
        file.write_bytes(Path(clarify.__file__).read_bytes())
        state = table()
        good = canonical(state)
        cases = (good, b'{"limit":2,' + good[1:], b'{"origin":"/secret"}', b"\xff",
                 b'[' * 5000 + b']' * 5000, good + b" " * 16384)
        for raw in cases:
            p = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", str(file)],
                               input=raw, cwd=self.root, capture_output=True, timeout=15)
            self.assertEqual(p.returncode, 0 if raw == good else 3)
            self.assertEqual(p.stderr, b"")
            result = strict(p.stdout)
            self.assertEqual(result, clarify.decide(state) if raw == good else {"status": "INVALID_INPUT"})

    def test_clarify_custodian_rejects_a_reply_to_another_offer_even_with_the_same_nonce(self):
        scope, notes, catalog, _ = self.custodian()
        received = []

        def capture(step):
            received.append(clarify.reply(step, "refused"))
            return received[0]

        fetch = Mock(side_effect=AssertionError("no read permitted"))
        ask_evidence.resolve(scope, notes, catalog, capture, fetch)
        self.assertRaisesRegex(ValueError, "STALE_ANSWER", ask_evidence.resolve, scope, ["other"] * 6,
                               catalog, capture, fetch)
        self.assertNotEqual(received[0], received[1])
        self.assertRaisesRegex(ValueError, "SESSION", ask_evidence.resolve, scope, notes,
                               {**catalog, "session": ""}, capture, fetch)
        fetch.assert_not_called()

    def test_clarify_rank_and_projected_follow_ups_ignore_the_opened_case(self):
        state = table()
        for limit in (1, 2):
            step = clarify.decide({**state, "limit": limit})
            option = next(item for item in step["options"] if item["field"] == step["field"])
            for column, group in enumerate(option["groups"]):
                value = state["rows"][group[0]-1][state["fields"].index(step["field"])]
                branch = clarify.decide(answer({**state, "limit": limit}, value))
                self.assertEqual(branch["remaining"], group)
                self.assertEqual(branch["field"], option["follow"][column])
        self.assertEqual(clarify.decide(state)["options"][0]["follow"], ["batch", "station"])
        self.assertEqual([r["fixed"]["separable"] for r in trial.contrasts(state)], [0, 2, 4])
        self.assertEqual([r["separable"] for r in trial.contrasts(state)], [0, 2, 6])

    def bind_clarification(self):
        root = self.root.resolve()
        local = root / ".local"
        parent = local / "rpf-128-129"
        for module in (cli.files, cli.view, cli.sources.config):
            self.enterContext(patch.object(module, "ROOT", root))
        self.enterContext(patch.object(product_local_session, "ROOT", local / "agent"))
        self.enterContext(patch.object(cli.source.six, "REHEARSAL_ROOT", parent))
        return parent

    def clarify_cli(self, code, *args):
        out = StringIO()
        with redirect_stdout(out):
            status = cli.main([*map(str, args), "--json"])
        result = strict(out.getvalue().encode())
        self.assertEqual(status, code, result)
        self.assertFalse(result["writes_authorized"])
        if status == 3:
            self.assertEqual(result["status"], "CLARIFICATION_STOPPED")
        else:
            self.assertEqual(result["provider_requests"], result["refund_retries"])
            self.assertEqual(result["refund_retries"], 0)
            self.assertEqual(result["review"], status == 2)
        return result

    def test_clarify_real_saves_two_questions_restore_and_independent_full_inventory(self):
        parent = self.bind_clarification()
        receipt = self.clarify_cli(0, "start", "--out", parent / "first")
        self.assertEqual(receipt["new_synthetic_requests"], 6)
        self.assertEqual(receipt["questions"], ["channel", "batch"])
        self.assertEqual(receipt["business"]["actions"], ["state", "receipts", "confirmed"])
        self.assertEqual((receipt["position"], receipt["match"], receipt["business"]["settings"]), (2, "MATCH", "restore"))
        folder = Path(receipt["record"]).parent
        desk_dir = Path(receipt["desk"])
        check = ["check", folder, receipt["report_sha256"]]
        with (patch.object(cli.sources, "issue", side_effect=AssertionError("reissued")),
              patch("sqlite3.connect", side_effect=AssertionError("new connection"))):
            verified = self.clarify_cli(0, *check)
            self.assertEqual(verified["new_synthetic_requests"], 0)
            self.assertEqual((verified["sources_checked"], verified["candidate_reads"]), (6, 1))
            local = parent / "copy.json"
            local.write_bytes((folder / "report.json").read_bytes())
            download = ["check", local, receipt["report_sha256"], "--desk", desk_dir]
            self.assertEqual(self.clarify_cli(0, *download)["business"], verified["business"])
            self.assertEqual(self.clarify_cli(3, *download[:3])["reason"], "NEED_DESK")
            self.assertEqual(self.clarify_cli(3, "check", folder, "c"*64)["reason"], "REPORT_PIN")
            (folder / "index.html").write_bytes(b"altered")
            self.assertEqual(self.clarify_cli(3, *check)["reason"], "PAGE_CHANGED")
            # The original selection reads file 2. A verifier separately checks even unselected file 5.
            outside = desk_dir / "5/custodian/snapshot.json"
            outside.write_bytes((desk_dir / "1/custodian/snapshot.json").read_bytes())
            self.assertEqual(self.clarify_cli(3, *download)["reason"], "CAPTURE_REGISTER")

    def test_clarify_replay_checks_claims_even_when_the_supplied_record_has_a_new_digest(self):
        self.bind_clarification()
        first = self.clarify_cli(2, "start", "--condition", "refused")
        record = Path(first["record"])
        data = strict(record.read_bytes())
        self.assertEqual((first["match"], first["candidate_reads"]), ("SKIPPED", 0))
        self.assertEqual(first["questions"], ["channel"])
        for path, changed in [(("business",), {"decision": "confirmed"}), (("review",), False),
                              (("exchange", "selection", "reads"), 1), (("exchange", "steps", 0, "field"), "batch"),
                              (("options", "rotation"), 1), (("options", "condition"), "interactive"),
                              (("comparison", 2, "separable"), 5), (("turn",), True)]:
            with self.subTest(path=path):
                edited = deepcopy(data)
                target = edited
                for k in path[:-1]:
                    target = target[k]
                target[path[-1]] = changed
                raw = canonical(edited)
                record.write_bytes(raw)
                self.clarify_cli(3, "check", record, desk.digest(raw), "--desk", first["desk"])

    def test_clarify_conditions_match_once_or_skip_and_no_regeneration(self):
        self.bind_clarification()
        first = self.clarify_cli(0, "start", "--turn", 5, "--rotate", 2)
        self.assertEqual((first["questions"], first["position"]), (["channel", "station"], 3))
        self.assertEqual(first["sources_checked"], 1)
        desk_dir = Path(first["desk"])
        original = cli.files.read
        opened = []

        def read(path, *args, **kw):
            if Path(path).parent.name == "custodian":
                opened.append(Path(path).parent.parent.name)
            return original(path, *args, **kw)

        with (patch.object(cli.files, "read", read), patch.object(cli.sources, "issue", side_effect=AssertionError)):
            reuse = ["reuse", desk_dir, first["desk_sha256"], "--turn", 5]
            for condition, result, rows in [("refused", "SKIPPED", []), ("identical", "SKIPPED", []),
                                            ("unavailable", "MATCH", ["5"]), ("conflict", "SKIPPED", []),
                                            ("substituted", "WRONG_FILE", ["6"])]:
                opened.clear()
                got = self.clarify_cli(0 if result == "MATCH" else 2, *reuse, "--condition", condition)
                self.assertEqual((got["match"], opened, got["candidate_reads"]), (result, rows, len(rows)))
                self.assertEqual(got["new_synthetic_requests"], 0)
                if result != "MATCH":
                    self.assertIsNone(got["business"])
            self.assertEqual(self.clarify_cli(3, *reuse, "--out", desk_dir.parent)["reason"], "NEW_DIRECT_CHILD")

    def test_clarify_interactive_multiple_answers_checked_without_prompting_again(self):
        parent = self.bind_clarification()
        out = StringIO()
        with redirect_stdout(out), patch("builtins.input", side_effect=["1", "2"]) as human:
            self.assertEqual(cli.main(["start", "--condition", "interactive", "--out", str(parent / "review")]), 0)
        self.assertEqual(human.call_count, 2)
        text = out.getvalue()
        self.assertIn("记得是线上、A 窗口、下午", text)
        self.assertIn("第 3 版已恢复蓝色", text)
        commands = [s.split("demo.clarify ")[1] for s in text.splitlines() if "demo.clarify " in s]
        self.assertEqual(len(commands), 2)
        # Resolve printed relative paths against this test's isolated project.
        check, follow = [command.split() for command in commands]
        check[1], check[4], follow[1] = [self.root.resolve() / p for p in (check[1], check[4], follow[1])]
        with patch("builtins.input", side_effect=AssertionError("unexpected prompt")):
            self.assertEqual(self.clarify_cli(0, *check)["position"], 2)
        with redirect_stdout(StringIO()), patch("builtins.input", side_effect=["!"]) as human:
            self.assertEqual(cli.main([*map(str, follow), "--en"]), 2)
        human.assert_called_once()
        with redirect_stdout(StringIO()), patch("builtins.input", return_value="private text"):
            self.assertEqual(cli.main([*map(str, follow)]), 3)
        for stopped in (EOFError, KeyboardInterrupt):
            out = StringIO()
            with redirect_stdout(out), patch("builtins.input", side_effect=stopped):
                self.assertEqual(cli.main([*map(str, follow)]), 3)
            self.assertIn("NO_ANSWER", out.getvalue())
            self.assertIn(commands[1], out.getvalue())

    def test_clarify_refund_complete_ledger_does_not_replace_decision_time_status(self):
        root = self.bind_clarification()
        result = self.clarify_cli(2, "start", "--domain", "refund")
        self.assertEqual(result["new_synthetic_requests"], 3)
        self.assertEqual((result["match"], result["business"]["actions"]), ("MATCH", ["state", "hold"]))
        self.assertTrue(result["business"]["after_close"])
        with patch.object(cli.source, "start", side_effect=AssertionError("sent again")):
            verified = self.clarify_cli(2, "check", Path(result["record"]).parent, result["report_sha256"])
            self.assertEqual(verified["business"], result["business"])
            self.assertEqual(verified["new_synthetic_requests"], 0)
            reuse = ["reuse", result["desk"], result["desk_sha256"]]
            for turn, decision in [(1, "confirmed"), (2, "rolled_back")]:
                row = self.clarify_cli(0, *reuse, "--turn", turn, "--rotate", 1)
                self.assertEqual(row["business"]["decision"], decision)
                self.assertEqual(row["candidate_reads"], 1)
                self.assertEqual(row["new_synthetic_requests"], 0)
            self.assertEqual(self.clarify_cli(3, *reuse, "--turn", 6)["reason"], "CELL_RANGE")
            outside = copytree(result["desk"], root.parent / "incoming")
            check = ["check", result["record"], result["report_sha256"], "--desk", str(outside)]
            for mode in ([], ["--en"]):
                out = StringIO()
                with redirect_stdout(out):
                    self.assertEqual(cli.main(check + mode), 3)
                self.assertIn("REFUND_DESK_SCOPE", out.getvalue())
                self.assertIn(".local/rpf-128-129/", out.getvalue())
            inside = copytree(outside, root / "received papers")
            copy = self.clarify_cli(2, *check[:-1], inside)
            self.assertEqual(copy["business"], result["business"])

    def test_clarify_sdk_question_tool_yields_or_resumes_with_a_fresh_bound_reply(self):
        state, emit = table(), Mock()
        for i, value in enumerate(("web", "pm"), 1):
            step = clarify.decide(state)
            args = state, step["field"], step["question_sha256"], clarify.decide, emit
            same, prompt = clarify_agent.answer_question(*args, None)
            self.assertIs(same, state)
            self.assertEqual(prompt, {"field": step["field"], "question_sha256": step["question_sha256"]})
            expected = answer(state, value)
            message = {"answer": expected["answers"][-1]}
            self.assertEqual(emit.call_count, i - 1)

            def receive():
                self.assertEqual(emit.call_count, i)
                emit.assert_called_with(clarify_agent.frame(state, step))
                return message

            updated, received = clarify_agent.answer_question(*args, receive)
            self.assertEqual((updated, received), (expected, message["answer"]))
            self.assertEqual(len(state["answers"]), i - 1)
            self.assertRaisesRegex(ValueError, "STALE_QUESTION", clarify_agent.answer_question, updated, *args[1:], None)
            state = updated
        self.assertEqual(clarify.decide(state)["position"], 2)
        self.assertEqual(emit.call_count, 2)

    def test_clarify_sdk_gets_only_the_initial_public_view_then_one_reply_at_a_time(self):
        calls, channel = [], Mock()
        choose = clarify_agent.chooser(channel, calls)
        first = table()
        second = answer(first, "web")
        last = answer(second, "pm")
        for public in [first, second, last]:
            done = public is last
            step = clarify.decide(public)
            channel.get.return_value = {"op": "finished" if done else "asking", "view": desk.digest(canonical(public)),
                                        "step": step, "tools": ["rp_evi_compare"] + ([] if done else ["rp_evi_ask"])}
            self.assertEqual(choose(public), step)
        self.assertEqual(calls, ["rp_evi_compare", "rp_evi_ask"] * 2 + ["rp_evi_compare"])
        self.assertEqual([x.args[0] for x in channel.send.call_args_list],
                         [{"op": "clarification", "catalog": first}, {"answer": second["answers"][0]},
                          {"answer": last["answers"][1]}])
        self.assertRaisesRegex(ValueError, "SESSION_CLOSED", choose, last)
        self.assertEqual(channel.send.call_count, 3)
        channel.reset_mock()
        self.assertRaisesRegex(ValueError, "ANSWER_BEFORE_QUESTION", clarify_agent.chooser(channel, []), second)
        channel.send.assert_not_called()

    def test_clarify_wrong_sdk_step_cannot_ask_a_person_or_read_a_file(self):
        scope, notes, catalog, _ = self.custodian()
        for failure in ("view", "tools", "step", "op"):
            channel = Mock()
            respond, fetch = Mock(), Mock()
            calls = []

            def wrong():
                public = channel.send.call_args.args[0]["catalog"]
                frame = {"op": "asking", "view": desk.digest(canonical(public)), "step": clarify.decide(public),
                         "tools": ["rp_evi_compare", "rp_evi_ask"]}
                frame[failure] = {"view": "0"*64, "tools": ["rp_evi_compare", "refund"],
                                  "step": {**frame["step"], "position": 5}, "op": "finished"}[failure]
                return frame

            channel.get.side_effect = wrong
            self.assertRaisesRegex(ValueError, "SDK_QUESTION", ask_evidence.resolve, scope, notes, catalog,
                                   respond, fetch, chooser=clarify_agent.chooser(channel, calls))
            self.assertEqual(calls, [])
            respond.assert_not_called()
            fetch.assert_not_called()

    def test_clarify_example_runs_public_worker_and_independent_receiver(self):
        cmd = [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(Path(one_read.__file__).with_name("ask_first.py"))]
        proc = subprocess.run(cmd, cwd=self.root, capture_output=True, timeout=45)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        cases = {x["scenario"]: x for x in strict(proc.stdout)}
        self.assertEqual(len(cases), 8)
        self.assertEqual(cases["web"]["asked"], ["channel", "period"])
        self.assertEqual(cases["shop"]["asked"], ["channel", "station"])
        self.assertEqual(cases["refused"]["asked"], ["channel"])
        self.assertEqual(cases["no_clue"]["asked"], [])
        for label, row in cases.items():
            good = label in ("web", "shop", "unknown_channel")
            self.assertFalse(row["writes_authorized"])
            self.assertEqual(row["status"], "MATCH" if good else "WRONG_FILE" if label == "absent" else "SKIPPED")
            self.assertEqual(row["reads"], int(good or label == "absent"))
            self.assertEqual(row["missing"], int(not good))

    def test_clarify_no_publication_after_candidate_drift_during_a_single_read(self):
        parent = self.bind_clarification()
        initial = self.clarify_cli(2, "start", "--limit", 0)
        target = parent / "interrupted"
        original = cli.files.read
        reads = []

        def replace(path, *args, **kw):
            raw = original(path, *args, **kw)
            if Path(path).parent.name == "custodian":
                reads.append(path)
                path.write_bytes(raw + b" ")
            return raw

        with patch.object(cli.files, "read", replace):
            stopped = self.clarify_cli(3, "reuse", initial["desk"], initial["desk_sha256"], "--out", target)
        self.assertEqual(len(reads), 1)
        self.assertEqual(stopped["reason"], "CANDIDATE_CHANGED")
        self.assertFalse((target / "record").exists())

    def test_clarify_original_register_and_selection_are_separate_anchors(self):
        self.bind_clarification()
        receipt = self.clarify_cli(0, "start")
        folder = Path(receipt["desk"])
        report = Path(receipt["record"])
        source = folder / "desk.json"
        inv = strict(source.read_bytes())
        inv["saves"][1]["register"] = inv["saves"][0]["register"]
        src = canonical(inv)
        source.write_bytes(src)
        self.assertEqual(self.clarify_cli(3, "check", report, receipt["report_sha256"], "--desk", folder)["reason"],
                         "WRONG_DESK")
        with patch.object(cli.files, "read", wraps=cli.files.read) as read:
            self.clarify_cli(3, "reuse", folder, desk.digest(src))
        self.assertFalse(any(Path(call.args[0]).parent.name == "custodian" for call in read.call_args_list))
