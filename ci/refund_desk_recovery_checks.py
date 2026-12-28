"""Exercise checkpoint publication at real file boundaries. No live listener in the unit suite."""
from contextlib import chdir, redirect_stdout
from io import StringIO
from pathlib import Path
import shlex
import subprocess
from unittest.mock import patch

from ci import refund_relay_checks as relay, refund_walk_checks as walk, test_timeout_experiment as sessions
from demo import refund_desk as host
from integrations.openjiuwen.inquiry.sources import strict


def terminal(test, *args, expected=3):
    out = StringIO()
    with redirect_stdout(out):
        result = walk.cli.main(list(map(str, args)))
    test.assertEqual(result, expected, out.getvalue())
    return out.getvalue()


def cli(command):
    parts = shlex.split(command)
    assert parts[:8] == ["python", "-E", "-S", "-B", "-X", "utf8", "-m", "demo.refund_walk"]
    assert "--new" not in parts
    return parts[8:]


class DeskRecoveryChecks:
    def original_desk(self):
        local, path = relay.bind(self, self.six, sessions.experiment.SCOPE)
        self.enterContext(patch.object(host.setup, "ROOT", local.parent))
        self.enterContext(patch.object(host.refund_case.source.six, "REHEARSAL_ROOT", path.parent))
        self.enterContext(chdir(local.parent))
        return local, path

    def forbid_new_refunds(self):
        self.enterContext(patch.object(host.refund_case.source, "start", side_effect=AssertionError("new refund")))

    def test_desk_existing_six_cells_select_request_five_and_ask_for_the_same_file(self):
        local, path = self.original_desk()
        self.forbid_new_refunds()
        out = local / "already checked"
        with patch.object(host.server, "LocalDesk") as factory:
            listener = factory.return_value.__enter__.return_value
            listener.origin, listener.key = "http://127.0.0.1:12345", "fixture"
            listener.listen.return_value = "CLOSED"
            lines = terminal(self, "desk", "--source", path, self.pin, "--out", out, "--json", expected=0)
        head, end = [strict(line.encode()) for line in lines.splitlines()]
        self.assertEqual((head["status"], end["status"]), ("DESK_READY", "DESK_ENDED"))
        self.assertEqual((head["attempts"], head["engine"], end["refund_retries"]), (0, "python", 0))
        self.assertEqual(head["commands"], end["commands"])
        case = strict((Path(head["case"]) / "case.json").read_bytes())
        self.assertEqual((case["cell"], case["source"]["pin"]), ("B-sequence", self.pin))
        check = walk.call(self, 2, *cli(end["commands"]["verify"]))
        self.assertEqual((check["turn"], check["steps"]), (5, ["ask_operator"]))
        self.assertEqual(check["new_refund_attempts"], 0)
        self.assertEqual(check["record_sha256"], head["record_sha256"])

    def test_desk_wrong_pin_never_becomes_a_recommended_command(self):
        board = self.desk_board()
        pair = cli(board.commands()["resume"])[1:4]
        bad = "0" * 64
        self.forbid_new_refunds()
        self.enterContext(chdir(board.folder.parent.parent))
        with patch.object(host.server, "LocalDesk", side_effect=AssertionError("no listener")):
            for entry in (["desk", *pair[:2], bad], ["desk", *pair, "--resume", board.path, bad],
                          ["desk-check", board.path, board.pin, *pair[:2], bad]):
                message = terminal(self, *entry)
                for fragment in ("python -", "原案已保存", bad):
                    self.assertNotIn(fragment, message)
                stopped = walk.call(self, 3, *entry)
                self.assertNotIn("recovery", stopped)
                self.assertNotIn("case_sha256", stopped)
                self.assertEqual(stopped["next"], "RECHECK_INPUT")

    def test_desk_crossed_record_stops_before_opening_a_case_or_a_socket(self):
        board = self.desk_board()
        self.enterContext(chdir(board.folder.parent.parent))
        cmd = cli(board.commands()["resume"])
        cmd[3] = "f" * 64
        with patch.object(host, "open_case", side_effect=AssertionError("no case")):
            stop = walk.call(self, 3, *cmd)
        self.assertEqual(stop["reason"], "RECORD_BINDING")
        self.assertNotIn("recovery", stop)

    def test_desk_invalid_source_or_output_never_starts_an_investigation(self):
        local, path = self.original_desk()
        self.forbid_new_refunds()
        source = ["desk", "--source", path]
        with patch.object(host.refund_case, "create", side_effect=AssertionError("no case")):
            for args, reason in [(["d" * 64], "WRONG_SOURCE"), ([self.pin, "--out", path], "OUTPUT_EXISTS"),
                                 ([self.pin, "--out", path / "round"], "OUTPUT_INSIDE_INPUT"),
                                 ([self.pin, "--resume", "absent", "c" * 64], "RESUME_NEEDS_CASE")]:
                stop = walk.call(self, 3, *source, *args)
                self.assertEqual(stop["reason"], reason)
                self.assertNotIn("recovery", stop)
            (path / "score.html").unlink()
            stop = walk.call(self, 3, *source, self.pin)
            self.assertNotIn("recovery", stop)
        self.assertEqual(list(path.parent.iterdir()), [path])
        self.assertFalse(any(local.glob("refund-desk-*")))

    def test_desk_interrupt_before_original_confirmation_gives_only_a_read_only_check(self):
        self.original_desk()
        with patch.object(host.refund_case.source, "start", side_effect=KeyboardInterrupt) as start:
            result = walk.call(self, 3, "desk", "--new")
        start.assert_called_once()
        self.assertEqual((result["stage"], result["reason"]), ("original", "INTERRUPTED"))
        self.assertEqual(result["next"], "CHECK_ORIGINAL")
        self.assertIn("demo.rpf133_offline verify", result["inspect"])
        self.assertNotIn("recovery", result)
        self.assertNotIn("attempts", result)

    def test_desk_timeout_after_new_requests_gives_the_verified_source_not_a_second_start(self):
        self.original_desk()
        with patch.object(host.refund_case, "create", side_effect=subprocess.TimeoutExpired(["query"], 1)):
            result = walk.call(self, 3, "desk", "--new")
        self.assertEqual((result["attempts"], result["reason"]), (3, "TIMEOUT"))
        self.assertEqual(result["recovery"]["kind"], "source")
        cmd = cli(result["recovery"]["resume"])
        self.assertEqual(cmd[:2], ["desk", "--source"])
        self.forbid_new_refunds()
        with patch.object(host.server, "LocalDesk", side_effect=OSError("bind")):
            next_step = walk.call(self, 3, *cmd)
        self.assertEqual((next_step["attempts"], next_step["reason"]), (0, "DESK_OPEN_FAILED"))
        result = walk.call(self, 2, *cli(next_step["recovery"]["verify"]))
        self.assertEqual((result["turn"], result["steps"]), (2, ["ask_operator"]))

    def test_desk_original_changed_after_verification_cancels_recovery(self):
        _, path = self.original_desk()
        self.forbid_new_refunds()

        def remove(*_):
            (path / "index.html").unlink()
            raise KeyboardInterrupt

        with patch.object(host.refund_case, "create", side_effect=remove):
            stop = walk.call(self, 3, "desk", "--source", path, self.pin)
        self.assertEqual((stop["reason"], stop["next"]), ("INTERRUPTED", "RECHECK_FILES"))
        self.assertNotIn("recovery", stop)

    def test_desk_bind_failure_offers_the_actual_saved_record_for_check_and_resume(self):
        local, path = self.original_desk()
        self.forbid_new_refunds()
        with patch.object(host.server, "LocalDesk", side_effect=OSError("private error")):
            stop = walk.call(self, 3, "desk", "--source", path, self.pin, "--out", local / "two words")
        recovery = stop["recovery"]
        self.assertEqual(recovery["kind"], "record")
        verified = walk.call(self, 2, *cli(recovery["verify"]))
        with patch.object(host.server, "LocalDesk") as server:
            server.return_value.__enter__.return_value.listen.return_value = "CLOSED"
            out = terminal(self, *cli(recovery["resume"]), "--en", expected=0)
        self.assertIn(verified["record_sha256"], out)
        self.assertIn("New synthetic requests 0", out)
        self.assertNotIn("private error", out)

    def test_desk_interrupted_record_save_never_suggests_an_older_question(self):
        board = self.desk_board()
        self.enterContext(chdir(board.folder.parent.parent))
        actual = host.io.write_new

        def uncertain(filename, raw):
            actual(filename, raw)
            raise KeyboardInterrupt

        with patch.object(host.io, "write_new", side_effect=uncertain), \
                patch.object(host.server, "LocalDesk", side_effect=AssertionError("no listen")):
            stop = walk.call(self, 3, *cli(board.commands()["resume"]))
        self.assertEqual((stop["reason"], stop["next"]), ("INTERRUPTED", "CHECK_LAST_SAVE"))
        self.assertNotIn("recovery", stop)
        self.assertEqual(next(Path(stop["records"]).glob("round-*")).read_bytes(), board.path.read_bytes())
        cmd = cli(stop["inspect"])
        self.assertEqual(cmd[0], "desk-check")
        checked = walk.call(self, 2, *cmd)
        self.assertEqual(checked["record_sha256"], board.pin)
        self.assertEqual(checked["new_refund_attempts"], 0)

    def test_desk_missing_save_can_only_be_checked_not_resubmitted(self):
        board = self.desk_board()
        self.enterContext(chdir(board.folder.parent.parent))
        with patch.object(host.io, "write_new", side_effect=OSError("interrupted")):
            stopped = walk.call(self, 3, *cli(board.commands()["resume"]))
        self.assertNotIn("recovery", stopped)
        self.assertEqual(stopped["next"], "CHECK_LAST_SAVE")
        cmd = cli(stopped["inspect"])
        self.assertEqual(cmd[0], "desk-check")
        self.assertNotIn("--resume", cmd)
        self.assertFalse(Path(cmd[1]).exists())
        self.assertNotIn("recovery", walk.call(self, 3, *cmd))

    def test_desk_resumed_history_is_separate_from_this_round_and_resets(self):
        board = self.desk_board()
        opening = board.publish(board.doc, new=True, resumed=True)
        self.assertEqual(opening["replayed"], {"calls": 0, "steps": 1})
        waiting = board.command({"op": "deliver", "expect": opening["pin"], "item": 1})
        self.assertEqual(waiting["replayed"], opening["replayed"])
        self.assertEqual(len(strict(waiting["record"].encode())["steps"]), 2)
        self.assertNotIn("replayed", strict(waiting["record"].encode()))
        new = board.command({"op": "begin", "expect": waiting["pin"], "turn": 2, "start": "ticket"})
        self.assertEqual(new["replayed"], {"calls": 0, "steps": 0})

    def test_desk_record_changed_during_startup_cannot_be_published(self):
        board = self.desk_board()
        self.enterContext(chdir(board.folder.parent.parent))
        init = host.Board.__init__

        def switch(target, *args, **kwargs):
            init(target, *args, **kwargs)
            board.path.write_bytes(board.path.read_bytes() + b"\n")

        with patch.object(host.Board, "__init__", switch), patch.object(host.server, "LocalDesk") as listener:
            stop = walk.call(self, 3, *cli(board.commands()["resume"]))
        self.assertEqual(stop["reason"], "WRONG_RECORD")
        self.assertEqual(stop["next"], "RECHECK_FILES")
        self.assertNotIn("recovery", stop)
        self.assertFalse(list(Path(stop["records"]).iterdir()))
        listener.assert_not_called()

    def test_desk_no_new_command_after_original_or_case_replacement(self):
        local, path = self.original_desk()
        self.forbid_new_refunds()

        def denied(*unused):
            raise subprocess.TimeoutExpired(["tool"], 1)

        with patch.object(host.desk, "begin", side_effect=denied):
            err = walk.call(self, 3, "desk", "--source", path, self.pin)
        self.assertEqual(err["recovery"]["kind"], "case")
        self.assertEqual(err["attempts"], 0)
        args = cli(err["recovery"]["resume"])
        self.assertEqual(args[:2], ["desk", "--case"])
        raw = Path(args[2]) / "case.json"
        previous = raw.read_bytes()
        raw.write_bytes(previous + b"\n")
        with patch.object(host.server, "LocalDesk") as server:
            stop = walk.call(self, 3, *args)
        server.assert_not_called()
        self.assertEqual(stop["reason"], "WRONG_CASE")
        self.assertNotIn("recovery", stop)
        self.assertFalse(any(local.glob("*/round-*")))

    def test_desk_tampered_record_during_socket_setup_withholds_the_resume_command(self):
        board = self.desk_board()
        self.enterContext(chdir(board.folder.parent.parent))

        def tamper(copy, pages):
            copy.path.write_bytes(b"wrong")
            raise OSError("no port")

        with patch.object(host.server, "LocalDesk", side_effect=tamper):
            stop = walk.call(self, 3, *cli(board.commands()["resume"]))
        self.assertEqual(stop["next"], "RECHECK_FILES")
        self.assertNotIn("recovery", stop)
