"""A live handoff must be verifiable without the sender's original paths, listeners or SDK."""
from contextlib import chdir, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk as host, refund_desk_handoff as handoff
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


class DeskHandoffChecks:
    def waiting_desk(self):
        board = self.desk_board()
        local = board.folder.parent
        self.enterContext(chdir(local.parent))
        self.enterContext(patch.object(host.refund_case.source.six, "REHEARSAL_ROOT", board.pair[0].parent))
        self.forbid_new_refunds()
        board.command({"op": "deliver", "item": 1, "expect": board.pin})
        return board

    def packet(self):
        board = self.waiting_desk()
        saved = board.command({"op": "handoff", "expect": board.pin})
        file = board.folder.parent / "for another desk.json"
        file.write_bytes(saved["handoff"].encode())
        return board, file, strict(file.read_bytes())

    def test_desk_handoff_names_the_pending_holder_and_retains_the_reason_for_review(self):
        board, file, packet = self.packet()
        pending = terminal(self, "desk-check", file, digest(packet), expected=2)
        self.assertIn("第 2/2 问，请向维护者要事件文件", pending)
        self.assertIn("已排除错件", pending)
        self.assertNotIn("已回滚", pending)
        board.command({"op": "deliver", "item": 5, "expect": board.pin})
        completed = terminal(self, "desk-check", board.path, board.pin, "--case", *board.pair, "--en", expected=2)
        self.assertIn("Rolled back", completed)
        self.assertIn("Faulty retry proposal blocked", completed)
        self.assertIn("Check their origin", completed)
        self.assertIn("Manual review required", completed)

    def test_desk_handoff_explains_why_two_holds_need_different_follow_up(self):
        case = self.desk_case()
        for start, item, stops, absent in (
            ("events", "unavailable", ("保管人找不到", "Check the archive manually"), ("事后", "receipt")),
            ("ticket", "declined", ("停止催交", "Stop requesting files"), ("请人工追查存档", "Check the archive")),
            ("ticket", 6, ("当时查不到交易状态", "One receipt was found later"), ("原件不齐", "before checking")),
        ):
            doc = host.desk.deliver(case, host.desk.begin(case, 6, start), item)
            self.assertEqual(doc["result"]["decision"], "hold")
            for en in (False, True):
                output = StringIO()
                with redirect_stdout(output):
                    host.recovery.show_record(doc, digest(doc), en, True)
                self.assertIn(stops[en], output.getvalue())
                self.assertNotIn(absent[en], output.getvalue())
                self.assertIn(digest(doc), output.getvalue())

    def test_desk_handoff_requires_a_current_explicit_request_and_never_advances_the_turn(self):
        board = self.waiting_desk()
        survey = {"op": "handoff", "expect": board.pin}
        before = hashes(board.folder)
        with patch.object(handoff, "compose", wraps=handoff.compose) as build:
            snapshot = board.command({"op": "sync"})
            self.assertNotIn("handoff", snapshot)
            for cmd in ({"op": "handoff"}, {**survey, "expect": "0" * 64}, {**survey, "file": "x.json"}):
                with self.assertRaises(host.server.Rejected):
                    board.command(cmd)
            build.assert_not_called()
            reply = board.command(survey)
            self.assertEqual(reply, board.command(survey))
            self.assertEqual(board.command({"op": "sync"}), snapshot)
        self.assertEqual(hashes(board.folder), before)
        self.assertEqual(len(reply["handoff"].encode()), reply["bytes"])
        self.assertEqual(reply["record_sha256"], board.pin)
        self.assertNotIn(str(board.folder.parent), reply["handoff"])
        board.command({"op": "deliver", "item": 5, "expect": board.pin})
        with self.assertRaisesRegex(host.server.Rejected, "STALE_RECORD"):
            board.command(survey)

    def test_desk_handoff_exports_identical_bytes_in_the_browser_and_console(self):
        board, file, packet = self.packet()
        sent = call(self, 0, "desk-send", board.path, board.pin, "--case", *board.pair)
        self.assertEqual(sent["sha256"], digest(packet))
        self.assertEqual((sent["case_sha256"], sent["record_sha256"]), (self.anchor, board.pin))
        self.assertEqual(Path(sent["file"]).read_bytes(), file.read_bytes())
        before = hashes(file.parent)
        with patch.object(host.server, "LocalDesk", side_effect=AssertionError("no listener")), \
                patch.object(host.native, "session", side_effect=AssertionError("no SDK")):
            checked = call(self, 2, *cli(sent["commands"]["verify"]))
            plain = call(self, 2, "desk-check", board.path, board.pin, "--case", *board.pair)
        self.assertEqual(checked.pop("handoff_sha256"), sent["sha256"])
        self.assertEqual(checked, plain)
        self.assertEqual(checked["steps"], ["ask_operator", "ask_operator"])
        self.assertEqual(checked["observed"]["reads"], [])
        self.assertFalse(checked["finished"])
        self.assertEqual(hashes(file.parent), before)
        self.assertFalse(list(board.pair[0].parent.glob(".desk-*")))
        for lang in ([], ["--en"]):
            target = file.with_name("printed english.json" if lang else "printed chinese.json")
            output = terminal(self, "desk-send", board.path, board.pin, "--case", *board.pair,
                              "--out", target, *lang, expected=0)
            self.assertEqual(target.read_bytes(), file.read_bytes())
            commands = [line for line in output.splitlines() if line.startswith(host.recovery.WALK)]
            self.assertEqual(commands, [v + (" --en" if lang else "") for v in
                                        host.recovery.handoff((target, sent["sha256"])).values()])

    def test_desk_handoff_rebuilds_the_whole_case_and_restores_the_pending_question(self):
        board, file, packet = self.packet()
        expected = hashes(board.pair[0])
        # The old case is no longer at its original location.
        board.pair[0].rename(board.pair[0].with_name("original kept elsewhere"))
        notices = []
        with patch.object(host.server, "LocalDesk") as factory, \
                patch.object(host, "emit", side_effect=lambda data, _: notices.append(data)):
            factory.return_value.__enter__.return_value.listen.return_value = "CLOSED"
            self.assertEqual(terminal(
                self, "desk", "--handoff", file, digest(packet), "--json", expected=0), "")
        ready, end = notices
        self.assertEqual(ready["attempts"], 0)
        self.assertEqual(hashes(Path(ready["case"])), expected)
        self.assertEqual(end["record_sha256"], board.pin)
        self.assertEqual(Path(ready["records"], "round-001-1.json").read_bytes(), board.path.read_bytes())
        self.assertIn("--resume", end["commands"]["resume"])
        self.assertEqual(call(self, 2, *cli(end["commands"]["verify"]))["record_sha256"], board.pin)
        self.assertEqual(file.read_bytes(), canonical(packet))

    def test_desk_handoff_rechecks_the_source_and_record_before_a_full_export(self):
        board = self.waiting_desk()
        board.path.write_bytes(board.path.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "RECORD_CHANGED"):
            board.command({"op": "handoff", "expect": board.pin})
        out = board.folder.parent / "unchanged.json"
        stopped = call(self, 3, "desk-send", board.path, board.pin, "--case", *board.pair, "--out", out)
        self.assertEqual(stopped["reason"], "WRONG_RECORD")
        self.assertNotIn("recovery", stopped)
        self.assertFalse(out.exists())

    def test_desk_handoff_occupied_or_nested_output_never_replaces_the_original(self):
        board, file, packet = self.packet()
        before = hashes(file.parent)
        for where in (file, board.path, board.pair[0] / "new file.json"):
            result = call(self, 3, "desk-send", board.path, board.pin, "--case", *board.pair, "--out", where)
            self.assertIn(result["reason"], {"OUTPUT_EXISTS", "OUTPUT_INSIDE_INPUT"})
        for other in (["--out", board.folder], ["--resume", board.path, board.pin]):
            result = call(self, 3, "desk", "--handoff", file, digest(packet), *other)
            self.assertIn(result["reason"], {"OUTPUT_EXISTS", "RESUME_NEEDS_CASE"})
        self.assertEqual(before, hashes(file.parent))

    def test_desk_handoff_requires_an_independent_file_pin_before_any_rebuild(self):
        board, file, packet = self.packet()
        alias = file.parent / "link.json"
        alias.hardlink_to(file)
        good = file.parent / "input.json"
        good.write_bytes(canonical(packet))
        with patch.object(handoff.transfer, "restore", side_effect=AssertionError("no rebuild")):
            for path, pin in ((good, "0" * 64), (good, board.pin), (alias, digest(packet)), (good, "missing")):
                result = call(self, 3, "desk-check", path, pin)
                self.assertNotIn("record_sha256", result)
            good.write_bytes(b"x" * (handoff.transfer.LIMIT + 1))
            call(self, 3, "desk-check", good, handoff.transfer.sha(good.read_bytes()))
            self.assertIn("单条进度", terminal(self, "desk-check", board.path, board.pin))
            self.assertIn("Supply --case", terminal(self, "desk-check", board.path, board.pin, "--en"))

    def test_desk_handoff_rejects_foreign_formats_duplicate_keys_and_unbound_records(self):
        board, file, packet = self.packet()
        with patch.object(handoff.transfer, "restore", side_effect=AssertionError("no rebuild")):
            for raw in (canonical(packet) + b" ", b'{"schema":1,' + canonical(packet)[1:],
                        canonical(dict(packet, schema=handoff.transfer.FORMAT)), canonical(dict(packet, extra={})),
                        canonical(dict(packet, record_sha256=self.anchor)),
                        canonical(dict(packet, case={**packet["case"], "turn": 999})),
                        canonical(dict(packet, record={**packet["record"], "synthetic": False}))):
                file.write_bytes(raw)
                result = call(self, 3, "desk", "--handoff", file, handoff.transfer.sha(raw))
                self.assertNotIn("recovery", result)
        self.assertFalse(list(board.pair[0].parent.glob("shift-*")))

    def test_desk_handoff_uses_fixed_source_slots_and_rejects_unexpected_names(self):
        board, file, packet = self.packet()
        for part in (None, "!", packet["originals"][1]):
            changed = deepcopy(packet)
            changed["originals"][0] = part
            file.write_bytes(canonical(changed))
            result = call(self, 3, "desk-check", file, digest(changed))
            self.assertEqual(result["reason"], "TRANSFER_PART")
        changed = deepcopy(packet)
        names = changed["case"]["source"]["files"]
        names["../surprise"] = names.pop("index.html")
        changed["record"]["case_sha256"] = digest(changed["case"])
        changed["record_sha256"] = digest(changed["record"])
        file.write_bytes(canonical(changed))
        result = call(self, 3, "desk", "--handoff", file, digest(changed))
        self.assertEqual(result["reason"], "TRANSFER_SOURCES")
        self.assertFalse(list(board.pair[0].parent.glob(".desk-*")))
        self.assertFalse(list(file.parent.rglob("surprise")))

    def test_desk_handoff_rebuilt_files_must_match_the_original_case_inventory(self):
        board, file, packet = self.packet()
        packet["inventory_sha256"] = "0" * 64
        file.write_bytes(canonical(packet))
        result = call(self, 3, "desk", "--handoff", file, digest(packet))
        self.assertEqual(result["reason"], "TRANSFER_FILES")
        self.assertFalse(list(board.pair[0].parent.glob("shift-*")))

    def test_desk_handoff_replaying_the_record_exposes_resealed_false_advice(self):
        board, file, packet = self.packet()
        packet["record"]["result"] = {"decision": "confirmed", "review": False}
        packet["record_sha256"] = digest(packet["record"])
        file.write_bytes(canonical(packet))
        result = call(self, 3, "desk", "--handoff", file, digest(packet))
        self.assertEqual(result["reason"], "DESK_MISMATCH")
        self.assertNotIn("recovery", result)
        self.assertFalse(list(board.pair[0].parent.glob("shift-*")))

    def test_desk_handoff_check_drops_a_changed_file_without_publishing_a_case(self):
        board, file, packet = self.packet()
        check = host.desk.verify

        def change(*args):
            result = check(*args)
            file.write_bytes(b"replaced during replay")
            return result

        with patch.object(host.desk, "verify", side_effect=change):
            result = call(self, 3, "desk", "--handoff", file, digest(packet))
        self.assertEqual(result["reason"], "TRANSFER_CHANGED")
        self.assertEqual(file.read_bytes(), b"replaced during replay")
        self.assertFalse(list(board.pair[0].parent.glob(".desk-*")))
        self.assertFalse(list(board.pair[0].parent.glob("shift-*")))

    def test_desk_handoff_lost_save_acknowledgement_offers_a_read_only_check(self):
        board = self.waiting_desk()
        out = board.folder.parent / "saved before error.json"
        save = host.io.write_new

        def uncertain(where, data):
            save(where, data)
            if where == out:
                raise OSError("no acknowledgement")

        with patch.object(host.io, "write_new", side_effect=uncertain):
            result = call(self, 3, "desk-send", board.path, board.pin, "--case", *board.pair, "--out", out)
        self.assertEqual(result["next"], "CHECK_LAST_SAVE")
        self.assertNotIn("recovery", result)
        inspect = cli(result["inspect"])
        self.assertEqual(inspect[0], "desk-check")
        self.assertEqual(call(self, 2, *inspect)["record_sha256"], board.pin)

    def test_desk_handoff_reports_decision_and_review_separately_after_restore(self):
        board = self.waiting_desk()
        for turn, start, status, result in ((1, "both", 0, "confirmed"), (5, "both", 0, "rolled_back"),
                                            (6, "both", 2, "hold")):
            board.command({"op": "begin", "turn": turn, "start": start, "expect": board.pin})
            exported = board.command({"op": "handoff", "expect": board.pin})
            file = board.folder.parent / f"request-{turn}.json"
            file.write_bytes(exported["handoff"].encode())
            checked = call(self, status, "desk-check", file, exported["sha256"])
            self.assertEqual(checked["result"]["decision"], result)
            self.assertTrue(checked["finished"])
            self.assertEqual(checked["review"], status == 2)
            self.assertEqual(checked["new_refund_attempts"], 0)
