"""Offline shift changes reuse the existing checked six-case fixture, never a fresh payment."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ci import refund_relay_checks as relay, test_timeout_experiment as sessions
from ci.refund_walk_checks import call, progress
from demo import refund_case, refund_transfer as transfer, refund_walk as cli
from integrations.openjiuwen import answer_trial
from integrations.openjiuwen.inquiry import refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def hashes(folder):
    return {p.relative_to(folder): sha256(p.read_bytes()).hexdigest() for p in folder.rglob("*") if p.is_file()}


class TransferChecks:
    def transfer_fixture(self):
        game, saved, doc, graph, pages = self.practice()
        local, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        self.enterContext(patch.object(refund_case.source.six, "REHEARSAL_ROOT", case.parent))
        self.enterContext(patch.object(refund_case.source, "start", side_effect=AssertionError("no new refund")))
        base = progress(doc, graph, "B-sequence", 3, ["receipts"])
        snapshot = cli.files.case_files([case, self.anchor])
        packet = transfer.compose(case, snapshot, saved, pages, base)
        file = local / "from first shift.json"
        file.write_bytes(canonical(packet))
        return game, doc, graph, case, file, packet

    def compare_packet_inputs(self):
        game, doc, graph, case, left, packet = self.transfer_fixture()
        route = progress(doc, graph, "B-sequence", 3, ["receipts", "state", "rolled_back"])
        other = progress(doc, graph, "B-sequence", 3, ["receipts", "retry"])
        a = dict(packet, progress=route, progress_sha256=digest(route))
        b = dict(packet, progress=other, progress_sha256=digest(other))
        right = left.with_name("other shift.json")
        left.write_bytes(canonical(a))
        right.write_bytes(canonical(b))
        paths = left, right
        return game, doc, graph, case.parent, paths, a, b

    def test_transfer_compare_reuses_one_rebuild_for_two_independently_verified_routes(self):
        _, doc, _, parent, (left, right), a, b = self.compare_packet_inputs()
        before = hashes(parent)
        with patch.object(cli, "rebuild_transfer", wraps=cli.rebuild_transfer) as rebuild:
            result = call(self, 2, "compare-transfers", "--left", left, digest(a), "--right", right, digest(b))
        rebuild.assert_called_once()
        self.assertEqual((result["status"], result["comparison"]), ("WALK_COMPARED", "DIVERGED"))
        self.assertEqual(result["common_actions"], ["receipts"])
        self.assertEqual(result["first_action_difference"]["step"], 2)
        self.assertEqual(result["first_action_difference"]["before"]["observations"], {
            "receipts": {"rows": [], "original_required": False}})
        self.assertEqual(result["sides"]["right"]["result"]["reason"], "RETRY_FORBIDDEN")
        self.assertEqual(result["walk_sha256"], digest(doc))
        self.assertEqual(result["transfer_sha256"], {"left": digest(a), "right": digest(b)})
        self.assertFalse(result["provider_requests"] or result["refund_attempts_this_command"])
        self.assertEqual(hashes(parent), before)
        self.assertFalse(list(parent.glob(".comparing-*")))

    def test_transfer_compare_never_reuses_a_rebuild_for_different_shared_input(self):
        game, doc, graph, _, (left, right), a, b = self.compare_packet_inputs()
        changed = deepcopy(b)
        changed["originals"][0] = "MTIz"
        another, new_graph, _ = cli.package(game, b["case"], "participant", b["replies"])
        new_route = progress(another, new_graph, "B-sequence", 3, ["receipts", "retry"])
        wrong_round = progress(doc, graph, "A-sequence", 3, ["receipts"])
        with patch.object(transfer, "restore", side_effect=AssertionError("reject before rebuilding")):
            for file, other_pin, reason in [
                (b, "9" * 64, "WRONG_TRANSFER"),
                (changed, None, "TRANSFER_PART"),
                ({**b, "inventory_sha256": "9" * 64}, None, "TRANSFER_FILES"),
                ({**b, "progress": wrong_round, "progress_sha256": digest(wrong_round)}, None, "OTHER_ROUTE"),
                ({**b, "walk": another, "progress": new_route, "progress_sha256": digest(new_route)}, None, "WRONG_WALK"),
            ]:
                with self.subTest(reason=reason):
                    right.write_bytes(canonical(file))
                    result = call(self, 3, "compare-transfers", "--left", left, digest(a),
                                  "--right", right, other_pin or digest(file))
                    self.assertEqual((result["stage"], result["reason"]), ("right", reason))
                    self.assertNotIn("comparison", result)

    def test_transfer_compare_replays_a_shorter_record_and_rejects_a_resealed_false_outcome(self):
        _, doc, graph, parent, (left, right), a, b = self.compare_packet_inputs()
        short = progress(doc, graph, "B-sequence", 3, ["receipts", "state"])
        packet = dict(b, progress=short, progress_sha256=digest(short))
        right.write_bytes(canonical(packet))
        report = call(self, 2, "compare-transfers", "--left", left, digest(a), "--right", right, digest(packet))
        self.assertEqual((report["comparison"], report["shared_actions"]), ("PREFIX", 2))
        self.assertIsNone(report["first_action_difference"])
        self.assertIsNone(report["sides"]["right"]["result"])
        false_progress = deepcopy(b["progress"])
        false_progress["outcome"]["decision"] = "confirmed"
        packet = dict(b, progress=false_progress, progress_sha256=digest(false_progress))
        right.write_bytes(canonical(packet))
        report = call(self, 3, "compare-transfers", "--left", left, digest(a), "--right", right, digest(packet))
        self.assertEqual((report["stage"], report["reason"]), ("right", "WALK_RESULT"))
        self.assertFalse(list(parent.glob(".comparing-*")))

    def test_transfer_compare_rechecks_each_packet_before_releasing_the_result(self):
        _, _, _, parent, (left, right), a, b = self.compare_packet_inputs()
        finish = cli.compare_records
        for changed in (left, right):
            with self.subTest(changed=changed.name):
                def switch(*args):
                    result = finish(*args)
                    changed.write_bytes(b"changed while comparing")
                    return result
                with patch.object(cli, "compare_records", side_effect=switch):
                    report = call(self, 3, "compare-transfers", "--left", left, digest(a), "--right", right, digest(b))
                self.assertEqual(report["reason"], "TRANSFER_CHANGED")
                self.assertEqual(report["stage"], "left" if changed == left else "right")
                self.assertNotIn("comparison", report)
                left.write_bytes(canonical(a))
                right.write_bytes(canonical(b))
        self.assertFalse(list(parent.glob(".comparing-*")))

    def test_transfer_one_file_reconstructs_both_trees_and_resumes_the_exact_record(self):
        _, doc, _, case, file, packet = self.transfer_fixture()
        local = file.parent
        pages = self.practice()[4]
        stage = local / "walk"
        stage.mkdir()
        for name, data in pages.items():
            (stage / name).write_bytes(data)
        path = local / "from browser.json"
        path.write_bytes(canonical(packet["progress"]))
        sent = call(self, 2, "send", "--case", case, self.anchor, "--walk", stage, digest(doc),
                    "--progress", path, packet["progress_sha256"], "--out", local / "sent.json")
        self.assertEqual(Path(sent["file"]).read_bytes(), file.read_bytes())
        self.assertEqual(sent["sha256"], digest(packet))
        self.assertNotIn(str(local).encode(), file.read_bytes())
        before = hashes(case)
        # Receiving still works if all three sender-side inputs have gone away.
        other = Path(self.enterContext(TemporaryDirectory(prefix="receiver "))).resolve() / ".local"
        other.mkdir()
        self.enterContext(patch.object(cli.files, "ROOT", other.parent))
        self.enterContext(patch.object(sessions.product_local_session, "ROOT", other / "agent"))
        self.enterContext(patch.object(refund_case.source.six, "REHEARSAL_ROOT", other / sessions.experiment.SCOPE))
        here = other / "received.json"
        here.write_bytes(file.read_bytes())
        got = call(self, 2, "receive", here, sent["sha256"])
        self.assertEqual(got["progress"], sent["progress"])
        self.assertEqual(hashes(Path(got["case"])), before)
        self.assertEqual(hashes(Path(got["walk"])), hashes(stage))
        self.assertTrue(Path(got["html"]).is_relative_to(other))
        self.assertEqual(Path(got["record"]).read_bytes(), path.read_bytes())
        self.assertIsNone(got["handoff"])
        self.assertNotIn("original", got["progress"])
        self.assertFalse(got["refund_attempts_this_command"])
        question = strict(Path(got["question"]).read_bytes())
        self.assertEqual(len(sheet.check_questions(question)), 1)
        self.assertEqual(got["question_sha256"], digest(question))

    def test_transfer_external_retry_is_not_recorded_as_an_action(self):
        game, doc, graph, _, file, packet = self.transfer_fixture()
        question = transfer.question(game, graph, packet)
        reply, _ = answer_trial.answer(question, "example-empty-retry")
        answer = file.parent / "answer.json"
        answer.write_bytes(canonical(reply))
        got = call(self, 2, "receive", file, digest(packet), "--answer", answer, digest(reply))
        self.assertEqual(got["suggestion"], "retry")
        self.assertFalse(got["adopted"])
        self.assertEqual(got["progress"]["steps"], 1)
        self.assertFalse(got["progress"]["finished"])
        self.assertEqual(got["sha256"], digest(packet))
        self.assertEqual(got["walk_sha256"], digest(doc))
        self.assertEqual(strict(Path(got["record"]).read_bytes()), packet["progress"])

    def test_transfer_a_later_download_reopens_b_instead_of_the_default_c(self):
        _, doc, graph, case, file, packet = self.transfer_fixture()
        newer = progress(doc, graph, "B-sequence", 3, ["receipts", "state", "rolled_back"])
        path = file.parent / "only new steps.json"
        path.write_bytes(canonical(newer))
        result = call(self, 2 if newer["outcome"]["review"] else 0, "receive", file, digest(packet),
                      "--progress", path, digest(newer))
        self.assertIsNone(result["question"])
        self.assertEqual(result["handoff"]["cell"], "B-sequence")
        self.assertEqual(result["handoff"]["request"], graph["cells"]["B-sequence"]["request"])
        self.assertFalse(result["handoff"]["after_close_receipt"])
        self.assertFalse(result["handoff"]["source_retries"])
        self.assertFalse(result["handoff"]["refund_attempts_this_command"])
        self.assertEqual(hashes(case), hashes(Path(result["case"])))
        self.assertEqual(strict(Path(result["file"]).read_bytes()), transfer.advance(packet, newer))
        self.assertEqual(file.read_bytes(), canonical(packet))

    def test_transfer_refuses_a_changed_earlier_source_or_an_alternate_route(self):
        _, doc, graph, _, file, packet = self.transfer_fixture()
        original = packet["progress"]
        with patch.object(transfer, "restore", side_effect=AssertionError("reject before database access")):
            for cell, choices, expected in [
                    ("B-sequence", [], "NO_NEW_STEP"),
                    ("B-sequence", ["receipts"], "NO_NEW_STEP"),
                    ("A-sequence", ["receipts", "state"], "OTHER_ROUTE"),
                    ("B-sequence", ["state", "receipts"], "DIVERGED_ROUTE")]:
                other = progress(doc, graph, cell, 3, choices)
                dest = file.parent / expected
                dest.write_bytes(canonical(other))
                actual = call(self, 3, "receive", file, digest(packet), "--progress", dest, digest(other))
                self.assertEqual(actual["reason"], expected)
        same = progress(doc, graph, "B-sequence", 3, ["receipts", "state"])
        same["steps"][0]["source"] = "advisor"
        with self.assertRaisesRegex(ValueError, "DIVERGED_ROUTE"):
            transfer.continuation(original, same)
        done = progress(doc, graph, "B-sequence", 3, ["receipts", "retry"])
        with self.assertRaisesRegex(ValueError, "FINISHED_ROUTE"):
            transfer.continuation(done, same)

    def test_transfer_only_the_current_view_leaves_and_answers_do_not_cross_prefixes(self):
        game, doc, graph, _, _, packet = self.transfer_fixture()
        request = transfer.question(game, graph, packet)
        question, = sheet.check_questions(request)
        raw = canonical(request).decode()
        for key in ("cell", "condition", "advisor", "decision", "outcome", "steps", "originals"):
            self.assertNotIn('"' + key + '"', raw)
        for pin in (digest(packet), self.anchor, digest(doc), packet["progress_sha256"]):
            self.assertNotIn(pin, raw)
        for row in graph["cells"].values():
            self.assertNotIn(row["request"], raw)
            self.assertNotIn(row["events_sha256"], raw)
        reply, _ = answer_trial.answer(request, "by-evidence")
        self.assertEqual(sheet.actions(request, reply), ["state"])
        next_record = progress(doc, graph, "B-sequence", 3, ["receipts", "state"])
        next_question = transfer.question(game, graph, transfer.advance(packet, next_record))
        self.assertNotEqual(question["session"], next_question["questions"][0]["session"])
        with self.assertRaisesRegex(ValueError, "WRONG_PAPER"):
            sheet.actions(next_question, reply)

    def test_transfer_an_outer_digest_does_not_justify_changing_an_inner_file(self):
        _, _, _, _, file, packet = self.transfer_fixture()
        for action in ("drop", "extra", "swap", "non-base64", "outside", "size"):
            changed = deepcopy(packet)
            parts = changed["originals"]
            if action == "drop":
                parts.pop()
            elif action == "extra":
                parts.append(parts[0])
            elif action == "swap":
                parts[0], parts[1] = parts[1], parts[0]
            elif action == "non-base64":
                parts[-1] = "123%$"
            elif action == "size":
                parts[1] = "A" * 1_400_000
            else:
                names = changed["case"]["source"]["files"]
                names["../escaped"] = names.pop("index.html")
                changed["walk"]["case_sha256"] = digest(changed["case"])
                changed["progress"]["walk_sha256"] = digest(changed["walk"])
                changed["progress_sha256"] = digest(changed["progress"])
            file.write_bytes(canonical(changed))
            with patch.object(transfer.source, "verified", side_effect=AssertionError("no database access")):
                got = call(self, 3, "receive", file, digest(changed))
            self.assertIn(got["reason"], ("TRANSFER_PART", "TRANSFER_SOURCES"))
            self.assertFalse((file.parent / "escaped").exists())

    def test_transfer_wrong_pin_repeated_key_oversize_and_extra_fields_stop_early(self):
        _, _, _, case, file, packet = self.transfer_fixture()
        raw = canonical(packet)
        with patch.object(transfer, "restore", side_effect=AssertionError("untrusted carrier")):
            self.assertEqual(call(self, 3, "receive", file, "e" * 64)["reason"], "WRONG_TRANSFER")
            self.assertEqual(call(self, 3, "receive", file, digest(packet), "--out", case)["reason"], "OUTPUT_EXISTS")
            self.assertEqual(call(self, 3, "receive", file, digest(packet), "--out", case / "copy")["reason"],
                             "OUTPUT_DIRECT_CHILD")
            altered = deepcopy(packet)
            altered["progress"]["round"] += 1
            for data, reason in [(raw + b"\n", "TRIAL_ENCODING"), (b'{"schema":1,' + raw[1:], "DUPLICATE_KEY"),
                                 (canonical(dict(packet, note="extra")), "FIELDS"),
                                 (canonical(altered), "WRONG_PROGRESS"),
                                 (b" " * (transfer.LIMIT + 1), "FILE_SIZE")]:
                file.write_bytes(data)
                self.assertEqual(call(self, 3, "receive", file, sha256(data).hexdigest())["reason"], reason)

    def test_transfer_cannot_publish_a_changed_resume_page(self):
        _, _, _, case, file, packet = self.transfer_fixture()
        out = case.parent / "changed page"
        persist = transfer.persist

        def change(ready, *args):
            proof = persist(ready, *args)
            page = ready / "resume.html"
            raw = page.read_bytes()
            page.write_bytes(b"!" + raw[1:])
            return proof

        with patch.object(transfer, "persist", change):
            got = call(self, 3, "receive", file, digest(packet), "--out", out)
        self.assertEqual(got["reason"], "TRANSFER_CHANGED")
        self.assertFalse(out.exists())
        self.assertFalse(list(case.parent.glob(".receiving-*")))

    def test_transfer_cannot_publish_after_the_input_changes(self):
        _, _, _, case, file, packet = self.transfer_fixture()
        out = case.parent / "must not appear"
        persist = transfer.persist

        def replace(*args):
            proof = persist(*args)
            file.write_bytes(b"changed")
            return proof

        with patch.object(transfer, "persist", replace):
            got = call(self, 3, "receive", file, digest(packet), "--out", out)
        self.assertEqual(got["reason"], "TRANSFER_CHANGED")
        self.assertFalse(out.exists())
        self.assertFalse(list(case.parent.glob(".receiving-*")))
