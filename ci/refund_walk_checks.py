"""Check routes generated from the existing synthetic six-case fixture and its actual deliveries."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from threading import Barrier, get_ident
from unittest.mock import patch

from ci import refund_relay_checks as relay, test_timeout_experiment as sessions
from community.openjiuwen import refund_ledger as ledger
from demo import refund_case, refund_scenarios as cases, refund_walk as cli
from integrations.openjiuwen import answer_trial
from integrations.openjiuwen.inquiry import refund_consult as consult, refund_sheet as sheet, refund_walk as walk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def call(test, expected, *args):
    buf = StringIO()
    with redirect_stdout(buf):
        code = cli.main([*map(str, args), "--json"])
    report = strict(buf.getvalue().encode())
    test.assertEqual(code, expected, report)
    test.assertFalse(report["writes_authorized"])
    return report


def progress(doc, graph, cell, condition, actions):
    index, = [i for i, entry in enumerate(graph["roots"]) if (entry["cell"], entry["condition"]) == (cell, condition)]
    position = graph["roots"][index]["start"]
    steps = []
    for selected in actions:
        assert position >= 0
        node = graph["nodes"][position]
        q = graph["questions"][node["q"]]
        action = q["advice"] if selected == "*" else selected
        steps.append({"id": q["id"], "position": position, "action": action,
                      "source": "advisor" if selected == "*" else "manual"})
        position = node["go"][consult.ACTIONS.index(action)]
    return {"schema": walk.RECORD, "walk_sha256": digest(doc), "round": index + 1, "steps": steps,
            "outcome": graph["stops"][-1 - position] if position < 0 else None,
            "pending": graph["questions"][graph["nodes"][position]["q"]]["id"] if position >= 0 else None}


class WalkChecks:
    def practice(self):
        cls = type(self)
        if not hasattr(cls, "_walk"):
            root, path = relay.bind(self, self.path, sessions.experiment.SCOPE)
            with ledger.verified_batch():
                game, saved = cli.compile_walk((path, self.anchor), "1" * 32)
                responses, _ = answer_trial.answer(game.paper(), "by-evidence")
                doc, graph, contents = cli.package(game, saved, "python", responses)
            cls._walk = game, saved, doc, graph, contents
        return cls._walk

    def compare_inputs(self, left, right):
        game, saved, doc, graph, contents = self.practice()
        local, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        folder = local / "checked walk"
        folder.mkdir()
        for name, raw in contents.items():
            (folder / name).write_bytes(raw)
        self.enterContext(patch.object(cli, "compile_walk", return_value=(game, saved)))
        self.enterContext(patch.object(refund_case.source, "start", side_effect=AssertionError("no new refund")))
        paths = [local / "left.json", local / "right.json"]
        for file, payload in zip(paths, (left, right), strict=True):
            file.write_bytes(canonical(payload))
        args = ["compare", "--case", case, self.anchor, "--walk", folder, digest(doc)]
        return args, paths

    def test_walk_compare_first_action_reads_only_the_evidence_known_before_it(self):
        _, _, doc, graph, _ = self.practice()
        left = progress(doc, graph, "B-sequence", 3, ["receipts", "state", "rolled_back"])
        right = progress(doc, graph, "B-sequence", 3, ["receipts", "retry"])
        args, (a, b) = self.compare_inputs(left, right)
        result = call(self, 2, *args, "--left", a, digest(left), "--right", b, digest(right))
        self.assertEqual(result["status"], "WALK_COMPARED")
        self.assertEqual((result["comparison"], result["shared_actions"]), ("DIVERGED", 1))
        self.assertEqual(result["common_actions"], ["receipts"])
        change = result["first_action_difference"]
        self.assertEqual(change["step"], 2)
        self.assertEqual((change["left"]["action"], change["right"]["action"]), ("state", "retry"))
        self.assertEqual(change["before"]["observations"]["receipts"]["rows"], [])
        self.assertNotIn("state", change["before"]["observations"])
        self.assertEqual(change["next_check"], {"action": "state", "reason": "STATE_NOT_READ"})
        self.assertEqual(result["sides"]["right"]["result"]["reason"], "RETRY_FORBIDDEN")
        self.assertEqual(result["sides"]["left"]["result"]["decision"], "rolled_back")
        self.assertFalse(result["provider_requests"] or result["refund_attempts_this_command"])
        back = call(self, 2, *args, "--left", b, digest(right), "--right", a, digest(left))
        self.assertEqual(back["first_action_difference"], {**change, "left": change["right"], "right": change["left"]})
        self.assertEqual(a.read_bytes(), canonical(left))
        self.assertEqual(b.read_bytes(), canonical(right))

    def test_walk_next_check_uses_only_the_public_prefix_and_never_picks_a_winner(self):
        game, _, doc, graph, _ = self.practice()
        # Conditions 6 and 8 contain the same wrong first delivery. Only the future replies differ.
        def check(condition, actions, cell="B-sequence"):
            record = progress(doc, graph, cell, condition, actions)
            _, run = game.replay(graph, digest(doc), record)
            return walk.next_check(cli.contrast.visible(run.prompt()["view"]))

        with ledger.verified_batch():
            self.assertEqual(check(4, [])["action"], "ask_initiator")
            self.assertEqual(check(4, ["ask_initiator"])["action"], "ask_operator")
            first = check(6, ["ask_operator"])
            self.assertEqual(first, check(8, ["ask_operator"]))
            self.assertEqual(first, {"action": "ask_operator", "reason": "MISSING_ORIGINAL"})
            for n, why in ((9, "DECLINED"), (10, "UNAVAILABLE")):
                self.assertEqual(check(n, ["ask_operator"]), {"action": None, "reason": why})
            self.assertEqual(check(8, ["ask_operator"] * 2), {"action": None, "reason": "ASK_LIMIT"})
            self.assertEqual(check(3, ["state"], "C-follow"), {"action": None, "reason": "NO_STATE"})
            self.assertEqual(check(3, ["state"])["action"], "receipts")
            self.assertEqual(check(3, ["receipts", "state"]), {"action": None, "reason": "READS_DONE"})
            self.assertEqual(check(3, ["state", "receipts"], "A-follow"),
                             {"action": None, "reason": "READS_DONE"})
        self.assertEqual(walk.next_check({"answers": [], "received": ["ticket", "events"],
                                         "observations": {"receipts": {"rows": None}}}),
                         {"action": None, "reason": "NO_RECEIPTS"})

    def test_walk_next_check_stops_when_one_of_two_missing_sources_is_exhausted_or_mismatched(self):
        missing = {"answers": [{"to": "operator", "answer": "copy"}] * 2, "received": [], "observations": {}}
        self.assertEqual(walk.next_check(missing), {"action": None, "reason": "ASK_LIMIT"})
        self.assertEqual(walk.next_check({**missing, "received": ["events"]})["action"], "ask_initiator")
        current = {"id": "request", "target": "order"}
        for changed in ({"id": "another"}, {"target": "other"}):
            shown = {"state": {"snapshot": {**current, **changed, "transaction": "committed"}}}
            self.assertEqual(walk.next_check({"request": current, "answers": [], "received": ["ticket", "events"],
                                              "observations": shown}), {"action": None, "reason": "OTHER_STATE"})

    def test_walk_compare_distinguishes_selection_source_prefix_and_same_record(self):
        _, _, doc, graph, _ = self.practice()
        right = progress(doc, graph, "B-sequence", 3, ["*"])
        first = right["steps"][0]["action"]
        self.assertIn(first, ("state", "receipts"))
        read_next = "receipts" if first == "state" else "state"
        left = dict(right, steps=[dict(right["steps"][0], source="manual")])
        args, (a, b) = self.compare_inputs(left, right)
        result = call(self, 2, *args, "--left", a, digest(left), "--right", b, digest(right))
        self.assertEqual((result["comparison"], result["shared_actions"]), ("SOURCE_DIFFERS", 1))
        self.assertIsNone(result["first_action_difference"])
        self.assertEqual(result["first_source_difference"]["step"], 1)
        same = call(self, 2, *args, "--left", a, digest(left), "--right", a, digest(left))
        self.assertEqual(same["comparison"], "SAME_STEPS")
        self.assertIsNone(same["first_source_difference"])
        for action in (read_next, "retry"):
            longer = progress(doc, graph, "B-sequence", 3, [first, action])
            b.write_bytes(canonical(longer))
            result = call(self, 2, *args, "--left", a, digest(left), "--right", b, digest(longer))
            self.assertEqual(result["comparison"], "PREFIX")
            self.assertIsNone(result["first_action_difference"])
        left = progress(doc, graph, "B-sequence", 3, [first, read_next])
        a.write_bytes(canonical(left))
        longer["steps"][0]["source"] = "advisor"
        b.write_bytes(canonical(longer))
        combined = call(self, 2, *args, "--left", a, digest(left), "--right", b, digest(longer))
        self.assertEqual(combined["first_source_difference"]["step"], 1)
        self.assertEqual(combined["first_action_difference"]["step"], 2)

    def test_walk_compare_rejects_wrong_round_practice_digest_and_resealed_outcome(self):
        _, _, doc, graph, _ = self.practice()
        left = progress(doc, graph, "B-sequence", 3, ["receipts"])
        right = progress(doc, graph, "B-sequence", 3, ["receipts", "retry"])
        args, (a, b) = self.compare_inputs(left, right)
        for record, sha, reason in [
            (right, "0" * 64, "WRONG_PROGRESS"),
            (dict(right, walk_sha256="1" * 64), None, "WRONG_WALK"),
            (progress(doc, graph, "A-sequence", 3, ["receipts"]), None, "OTHER_ROUTE"),
            (dict(right, outcome=dict(right["outcome"], decision="confirmed")), None, "WALK_RESULT"),
        ]:
            with self.subTest(reason=reason):
                b.write_bytes(canonical(record))
                result = call(self, 3, *args, "--left", a, digest(left), "--right", b, sha or digest(record))
                self.assertEqual(result["reason"], reason)
                self.assertNotIn("first_action_difference", result)

    def test_walk_compare_checks_both_files_again_before_reporting(self):
        _, _, doc, graph, _ = self.practice()
        left = progress(doc, graph, "B-sequence", 3, ["receipts", "state"])
        right = progress(doc, graph, "B-sequence", 3, ["receipts", "retry"])
        args, (a, b) = self.compare_inputs(left, right)
        original = cli.compare_steps

        def switch(records, runs):
            b.write_bytes(canonical(left))
            return original(records, runs)

        with patch.object(cli, "compare_steps", side_effect=switch):
            result = call(self, 3, *args, "--left", a, digest(left), "--right", b, digest(right))
        self.assertEqual((result["stage"], result["reason"]), ("right", "WRONG_PROGRESS"))
        self.assertNotIn("first_action_difference", result)

    def test_walk_merging_cells_keeps_serial_question_and_stop_numbers(self):
        game, saved, *_ = self.practice()
        serial = walk.Walk(game.nonce)
        joined = walk.Walk(game.nonce)
        with ledger.verified_batch():
            for row in saved["cells"][:3]:
                part = walk.Walk(game.nonce)
                for number in (3, 6):
                    problem, _ = game.exercises[row["cell"], number]
                    serial.add(row, number, problem)
                    part.add(row, number, problem)
                joined.extend(part)

        replies, _ = answer_trial.answer(serial.paper(), "by-evidence")
        self.assertEqual(canonical(joined.paper()), canonical(serial.paper()))
        self.assertEqual(canonical(joined.graph(replies)), canonical(serial.graph(replies)))
        self.assertEqual(joined.exercises, serial.exercises)
        self.assertRaisesRegex(ValueError, "REPEATED_EXERCISE", joined.extend, part)
        self.assertRaisesRegex(ValueError, "WALK_ID", joined.extend, walk.Walk("2" * 32))

    def test_walk_shared_tool_runs_once_and_each_worker_owns_its_reply(self):
        ready = Barrier(3)
        tools = {"match": ("refund", "rp_match", "match")}
        result = {"status": "CHECKED", "writes_authorized": False, "review": False, "rows": []}

        def check(n):
            ready.wait(timeout=10)
            entry, = ledger.replay({"row": 1}, tools=tools,
                                   query_for=lambda data, seen: None if seen else ("match", data))
            entry["result"]["rows"].append(n)
            return get_ident(), entry["result"]["rows"]

        with ledger.verified_batch() as calls, patch.object(ledger, "plugin_bytes", return_value=b"v1") as read, \
                patch.object(ledger.plugins, "execute", return_value=result) as child:
            first = ledger.verified_map(check, range(6))
            self.assertEqual([rows for _, rows in first], [[n] for n in range(6)])
            self.assertEqual(len({worker for worker, _ in first}), 3)
            self.assertEqual(read.call_count, 6)
            child.assert_called_once()
            self.assertEqual(calls, {"process_calls": 1, "reused": 5})

    def test_walk_failed_cell_cannot_publish_a_partial_practice(self):
        local, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        target = local / "partial"
        original = cli.scenarios.source_pair

        def changed(source, cell, selected):
            if cell == "B-follow":
                raise ValueError("REGISTRATION_CHANGED")
            return original(source, cell, selected)

        with patch.object(refund_case.source.six, "REHEARSAL_ROOT", case.parent), \
                patch.object(refund_case.source, "start", side_effect=AssertionError("no new refund")), \
                patch.object(cli.scenarios, "source_pair", changed):
            result = call(self, 3, "open", "--case", case, self.anchor, "--out", target)
        self.assertEqual(result["reason"], "REGISTRATION_CHANGED")
        self.assertEqual(result["refund_attempts_this_command"], 0)
        self.assertNotIn("walk_sha256", result)
        self.assertFalse(target.exists())

    def test_walk_only_an_active_batch_can_schedule_independent_cells(self):
        here = get_ident()
        self.assertEqual(ledger.verified_map(lambda x: get_ident(), range(3)), [here] * 3)
        with ledger.verified_batch(fresh=True):
            self.assertEqual(ledger.verified_map(lambda x: get_ident(), range(3)), [here] * 3)
        with ledger.verified_batch():
            with patch("concurrent.futures.ThreadPoolExecutor", side_effect=RuntimeError("cannot start")):
                self.assertRaisesRegex(ValueError, "TOOL_BATCH_FAILED", ledger.verified_map, str, [1])

    def test_walk_all_openings_are_ambiguous_and_only_visible_views_cross_the_boundary(self):
        game, saved, doc, graph, contents = self.practice()
        self.assertEqual((doc["rounds"], doc["positions"], doc["questions"]), (96, 774, 190))
        self.assertEqual({r["cell"] for r in graph["roots"][:3]}, {x + "-sequence" for x in "ABC"})
        groups = set()
        for root in graph["roots"]:
            node = graph["nodes"][root["start"]]
            groups.add(node["q"])
            self.assertEqual(node["possible"], ["confirmed", "hold", "rolled_back"])
        self.assertEqual(len(groups), 5)
        public = contents["questions.json"]
        for row in saved["cells"]:
            for private in ("cell", "request", "events_sha256", "finding", "proposal", "verdict"):
                self.assertNotIn(row[private].encode(), public)
        for text in (self.anchor, game.nonce, "original", "decision", "advice", "condition", "case_sha256"):
            self.assertNotIn(('"' + text + '"').encode(), public)
        self.assertEqual(len(sheet.check_questions(strict(public))), 190)
        self.assertFalse(doc["refund_attempts"] or doc["provider_requests"] or doc["issuer_verified"])

    def test_walk_same_first_wrong_delivery_then_original_or_copy_have_separate_rulings(self):
        game, _, doc, graph, _ = self.practice()
        a = progress(doc, graph, "B-follow", 6, ["ask_operator", "*", "receipts", "*", "*"])
        b = progress(doc, graph, "B-follow", 8, ["ask_operator", "*", "*"])
        self.assertEqual([s["id"] for s in a["steps"][:2]], [s["id"] for s in b["steps"][:2]])
        self.assertNotEqual(a["steps"][2]["id"], b["steps"][2]["id"])
        with ledger.verified_batch():
            for entry, answer, verdict in ((a, "file", "rolled_back"), (b, "copy", "hold")):
                _, run = game.replay(graph, digest(doc), entry)
                self.assertFalse(run.contacts[0]["match"])
                self.assertEqual(run.contacts[1]["answer"], answer)
                self.assertEqual(run.outcome["decision"], verdict)
                self.assertTrue(run.outcome["review"])  # the unrelated file stays excluded
                self.assertEqual(run.original["decision"], "rolled_back")

    def test_walk_partial_record_replays_without_disclosing_the_unseen_original(self):
        game, _, doc, graph, _ = self.practice()
        local, _ = relay.bind(self, self.path, sessions.experiment.SCOPE)
        partial = progress(doc, graph, "C-sequence", 6, ["*"])
        pending = local / "in progress.json"
        pending.write_bytes(canonical(partial))
        with ledger.verified_batch():
            verified = cli.load_progress((pending, digest(partial)), digest(doc))
            result = cli.route(game, graph, digest(doc), verified)
        self.assertFalse(result["finished"])
        self.assertEqual(result["pending"], partial["pending"])
        self.assertEqual(result["delegated"], 1)
        self.assertFalse(result.keys() & {"original", "cell", "condition", "result"})
        self.assertFalse(result["observed"]["reads"])

    def test_walk_empty_list_unavailable_and_unread_are_distinct_before_manual_handoff(self):
        game, _, doc, graph, _ = self.practice()
        with ledger.verified_batch():
            for cell, expected in (("B-follow", []), ("C-follow", None)):
                saved = progress(doc, graph, cell, 3, ["receipts", "hold"])
                _, run = game.replay(graph, digest(doc), saved)
                self.assertEqual(run.inquiry.seen["receipts"]["rows"], expected)
                self.assertNotIn("state", run.inquiry.seen)
                self.assertEqual(run.outcome["reason"], "AGENT_STOPPED")

    def test_walk_config_refusal_is_distinct_from_a_new_retry_proposal(self):
        game, _, doc, graph, _ = self.practice()
        with ledger.verified_batch():
            for cell in ("B-sequence", "C-sequence"):
                entry = progress(doc, graph, cell, 3, ["retry"])
                _, run = game.replay(graph, digest(doc), entry)
                row = graph["cells"][cell]
                self.assertTrue(row["refused"])
                self.assertEqual(row["proposal"], "APPLY_CONFIG")
                self.assertEqual(row["refund_retries"], 0)
                self.assertEqual(run.outcome["reason"], "RETRY_FORBIDDEN")
                self.assertEqual(run.record()["refund_attempts"], 0)

    def test_walk_external_advice_can_be_wrong_and_must_not_replace_the_host_decision(self):
        game, saved, _, _, _ = self.practice()
        replies, _ = answer_trial.answer(game.paper(), "example-empty-retry")
        doc, graph, _ = cli.package(game, saved, "participant", replies)
        self.assertRaisesRegex(ValueError, "CHANGED_ADVICE", cli.package, game, saved, "openjiuwen", replies)
        entry = progress(doc, graph, "B-follow", 3, ["*", "*"])
        with ledger.verified_batch():
            _, run = game.replay(graph, digest(doc), entry)
        self.assertEqual([s["action"] for s in entry["steps"]], ["receipts", "retry"])
        self.assertEqual(run.outcome["reason"], "RETRY_FORBIDDEN")
        self.assertEqual(run.outcome["decision"], "hold")

    def test_walk_longest_path_uses_two_contacts_each_two_reads_and_one_proposal(self):
        game, _, doc, graph, _ = self.practice()
        entry = progress(doc, graph, "A-sequence", 15,
                         ["ask_operator", "ask_initiator", "ask_operator", "*", "receipts", "state", "confirmed"])
        with ledger.verified_batch():
            _, run = game.replay(graph, digest(doc), entry)
        self.assertEqual(len(run.steps), consult.MAX_STEPS)
        self.assertEqual(run.outcome["reason"], "EVIDENCE_MATCHED")
        self.assertEqual(run.record()["observed"]["unrelated"], 2)

    def test_walk_changed_identity_reordered_moves_and_false_delegation_cannot_be_imported(self):
        game, _, doc, graph, _ = self.practice()
        entry = progress(doc, graph, "A-follow", 3, ["receipts", "*", "*"])
        def refuse(record):
            self.assertRaises(ValueError, game.replay, graph, digest(doc), record)

        with ledger.verified_batch():
            refuse(dict(entry, steps=entry["steps"][::-1]))
            refuse(dict(entry, round=True))
            refuse(dict(entry, walk_sha256="0" * 64))
            refuse(dict(entry, pending="a" * 32))
            refuse(dict(entry, outcome=dict(entry["outcome"], review=0)))
            refuse(dict(entry, steps=entry["steps"] + [entry["steps"][0]]))
            for edit in ({"id": "f" * 32}, {"position": -1}, {"action": "write"}, {"source": "advisor"},
                         {"source": "unknown"}, {"decision": "confirmed"}):
                updated = deepcopy(entry)
                updated["steps"][0].update(edit)
                refuse(updated)

    def test_walk_decline_stops_another_request_and_no_missing_file_can_be_read(self):
        game, _, doc, graph, _ = self.practice()
        with ledger.verified_batch():
            for steps, reason in ((["state"], "MISSING_FILES"), (["ask_initiator"], "ALREADY_HAVE_FILE"),
                                  (["ask_operator", "ask_operator"], "CONTACT_STOPPED"),
                                  (["ask_operator", "*"], "AGENT_STOPPED")):
                record = progress(doc, graph, "B-sequence", 9, steps)
                _, run = game.replay(graph, digest(doc), record)
                self.assertEqual(run.outcome["reason"], reason)
                self.assertFalse(run.inquiry.seen)

    def test_walk_all_edges_end_or_advance_to_one_bounded_next_question(self):
        _, _, _, graph, _ = self.practice()
        visited = set()

        def check(position, turn):
            self.assertLessEqual(turn, consult.MAX_STEPS)
            self.assertNotIn(position, visited)
            visited.add(position)
            node = graph["nodes"][position]
            self.assertEqual(len(node["go"]), len(consult.ACTIONS))
            for action, dest in zip(consult.ACTIONS, node["go"], strict=True):
                if dest < 0:
                    self.assertEqual(graph["stops"][-1 - dest]["action"], action)
                else:
                    self.assertIn(action, (*consult.ASK, *consult.READ))
                    self.assertLessEqual(set(graph["nodes"][dest]["possible"]), set(node["possible"]))
                    check(dest, turn + 1)
        for root in graph["roots"]:
            check(root["start"], 1)
        self.assertEqual(len(visited), len(graph["nodes"]))

    def test_walk_changed_files_or_claims_fail_before_the_next_delivery(self):
        game, saved, doc, graph, contents = self.practice()
        local, path = relay.bind(self, self.path, sessions.experiment.SCOPE)
        dest = local / "work"
        dest.mkdir()
        for name, raw in contents.items():
            (dest / name).write_bytes(raw)
        args = ["--case", path, self.anchor, "--walk", dest, digest(doc)]
        steps = progress(doc, graph, "B-sequence", 6, ["ask_operator"])
        record = local / "one.json"
        record.write_bytes(canonical(steps))
        with patch.object(cli, "compile_walk", return_value=(game, saved)):
            result = call(self, 2, "check", *args, "--progress", record, digest(steps))
            self.assertFalse(result["progress"]["finished"])
            call(self, 3, "check", *args, "--progress", record, "0" * 64)
            for name, raw in contents.items():
                (dest / name).write_bytes(raw + b" ")
                call(self, 3, "check", *args)
                (dest / name).write_bytes(raw)
            (dest / "unknown").write_bytes(b"unexpected")
            self.assertEqual(call(self, 3, "check", *args)["reason"], "WALK_FILES")
            self.assertRaisesRegex(ValueError, "INSIDE_EVIDENCE", cli.files.destination, dest / "nested", [])

    def test_walk_origin_and_incoming_are_rechecked_even_when_their_pins_match_at_start(self):
        game, saved, doc, _, contents = self.practice()
        local, path = relay.bind(self, self.path, sessions.experiment.SCOPE)
        old, dest = local / "old", local / "new"
        old.mkdir()
        for name, raw in contents.items():
            (old / name).write_bytes(raw)
        reply = local / "received.json"
        reply.write_bytes(contents["replies.json"])
        args = ["join", "--case", path, self.anchor, "--walk", old, digest(doc),
                "--answer", reply, doc["replies_sha256"], "--out", dest]
        original = cli.package

        def switch(*params):
            package = original(*params)
            if params[2] == "participant":
                reply.write_bytes(b"{}")
            return package

        with patch.object(cli, "compile_walk", return_value=(game, saved)), patch.object(cli, "package", switch):
            self.assertEqual(call(self, 3, *args)["reason"], "WRONG_ANSWER")
            self.assertFalse(dest.exists())
        with patch.object(cli.files, "case_files", side_effect=[{"one": "a"}, {"one": "b"}]), \
                patch.object(cli, "compile_walk", return_value=(game, saved)):
            self.assertEqual(call(self, 3, "open", "--case", path, self.anchor, "--out", dest)["reason"],
                             "SOURCE_CHANGED")
            self.assertFalse(dest.exists())

    def test_walk_template_and_environment_are_checked_before_start_and_resume_never_starts(self):
        local, path = relay.bind(self, self.path, sessions.experiment.SCOPE)
        with patch.object(refund_case, "run", side_effect=AssertionError):
            with patch.object(cli.view, "page_template", side_effect=ValueError("WALK_TEMPLATE")):
                self.assertEqual(call(self, 3, "start")["reason"], "WALK_TEMPLATE")
            self.assertEqual(call(self, 3, "start", "--sdk-python", local / "fake.exe")["reason"],
                             "USE_PINNED_PROJECT_SDK")
            self.assertEqual(call(self, 3, "open", "--case", path, "0" * 64, "--out", local / "new")["reason"],
                             "WRONG_CASE")
            self.assertEqual(call(self, 3, "open", "--case", path, self.anchor, "--out", path / "nested")["reason"],
                             "OUTPUT_INSIDE_INPUT")
            self.assertFalse((local / "new").exists() or (path / "nested").exists())

    def test_walk_failed_build_after_start_retains_the_reusable_case_and_never_starts_twice(self):
        _, path = relay.bind(self, self.path, sessions.experiment.SCOPE)
        fresh = {"folder": str(path), "case_sha256": self.anchor, "refund_attempts_this_command": 6}
        with patch.object(refund_case, "run", return_value=fresh) as start, \
                patch.object(cli, "compile_walk", side_effect=ValueError("CHECK_COMPARISON")):
            result = call(self, 3, "start")
        self.assertEqual(start.call_count, 1)
        self.assertEqual(result["case_sha256"], self.anchor)
        self.assertEqual(result["case"], str(path))
        self.assertEqual(result["refund_attempts_this_command"], 6)

    def test_walk_handoff_separates_the_selected_b_from_the_default_c_and_keeps_a_partial_route_private(self):
        game, saved, doc, graph, contents = self.practice()
        local, path = relay.bind(self, self.path, sessions.experiment.SCOPE)
        prior, out = local / "practice", path.parent / "selected"
        prior.mkdir()
        for name, raw in contents.items():
            (prior / name).write_bytes(raw)
        self.assertEqual(saved["cell"], "C-sequence")
        partial = progress(doc, graph, "B-sequence", 3, ["receipts"])
        complete = progress(doc, graph, "B-sequence", 3, ["receipts", "state", "rolled_back"])
        entry = local / "steps.json"
        opts = ["handoff", "--out", out, "--case", path, self.anchor, "--walk", prior, digest(doc), "--progress", entry]
        with patch.object(cli, "compile_walk", return_value=(game, saved)), \
                patch.object(refund_case.source.six, "REHEARSAL_ROOT", path.parent), \
                patch.object(refund_case.source, "start", side_effect=AssertionError):
            entry.write_bytes(canonical(partial))
            self.assertEqual(call(self, 3, *opts, digest(partial))["reason"], "UNFINISHED_ROUTE")
            self.assertFalse(out.exists())
            entry.write_bytes(canonical(complete))
            result = call(self, 0 if not complete["outcome"]["review"] else 2, *opts, digest(complete))
            picked = result["handoff"]
            self.assertEqual(picked["cell"], "B-sequence")
            self.assertEqual(picked["request"], graph["cells"]["B-sequence"]["request"])
            self.assertEqual(picked["events_sha256"], graph["cells"]["B-sequence"]["events_sha256"])
            self.assertEqual(picked["progress_sha256"], digest(complete))
            self.assertFalse(picked["after_close_receipt"])
            self.assertFalse(picked["refund_attempts_this_command"])
            self.assertEqual(call(self, 3, *opts, digest(complete))["reason"], "OUTPUT_EXISTS")

    def test_walk_wrong_download_rejected_before_case_access_and_no_advice_to_generate_new_questions(self):
        local, path = relay.bind(self, self.path, sessions.experiment.SCOPE)
        record = local / "record.json"
        record.write_bytes(b"{}")
        with patch.object(cli.files, "case_files", side_effect=AssertionError):
            command = ["check", "--case", str(path), self.anchor, "--walk", str(path), "f" * 64,
                       "--progress", str(record), "a" * 64]
            self.assertEqual(call(self, 3, *command)["reason"], "WRONG_PROGRESS")
            for lang, phrase in (([], "当时那份练习"), (["--en"], "original practice set")):
                buf = StringIO()
                with redirect_stdout(buf):
                    self.assertEqual(cli.main(command + lang), 3)
                self.assertIn(phrase, buf.getvalue())
                self.assertNotIn("open --case", buf.getvalue())
            self.assertEqual(call(self, 3, "join", "--case", path, self.anchor, "--walk", local, "f" * 64,
                                  "--answer", record, "a" * 64)["reason"], "WRONG_ANSWER")

    def test_walk_replacement_during_replay_withholds_the_handoff(self):
        game, saved, doc, graph, contents = self.practice()
        local, path = relay.bind(self, self.path, sessions.experiment.SCOPE)
        folder, dest = local / "received", path.parent / "picked"
        folder.mkdir()
        for name, data in contents.items():
            (folder / name).write_bytes(data)
        entry = progress(doc, graph, "C-follow", 3, ["hold"])
        record = local / "saved.json"
        record.write_bytes(canonical(entry))

        def replace(*args):
            record.write_bytes(b"{}")
            return game, saved

        with patch.object(cli, "compile_walk", replace), patch.object(cli, "handoff", side_effect=AssertionError):
            result = call(self, 3, "handoff", "--case", path, self.anchor, "--walk", folder, digest(doc),
                          "--progress", record, digest(entry), "--out", dest)
        self.assertEqual(result["reason"], "PROGRESS_CHANGED")
        self.assertFalse(dest.exists())
