"""Exercise checkpoint publication at real file boundaries. No live listener in the unit suite."""
from contextlib import chdir, contextmanager, redirect_stderr, redirect_stdout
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

    def test_desk_missing_page_stops_before_setup_without_blame_on_the_case(self):
        folder = self.root / self._testMethodName
        folder.mkdir()
        page = folder / "stub.js"
        out = folder / "never"
        args = ("desk", "--new", "--out", out)
        with (patch.object(host.server, "__file__", str(folder / "server.py")),
              patch.dict(host.server.ASSETS, {"/clues.js": (page.name, "text/javascript")}, clear=True),
              patch.object(host, "prepare", side_effect=AssertionError("no new case")),
              patch.object(host.archive.Archive, "take", side_effect=AssertionError("no pickup")),
              patch.object(host.server, "LocalDesk", side_effect=AssertionError("no listener"))):
            for raw in (None, b"  ", b"\xff"):
                if raw is not None:
                    page.write_bytes(raw)
                stopped = walk.call(self, 3, *args)
                self.assertEqual((stopped["stage"], stopped["reason"], stopped["next"]),
                                 ("desk_assets", "DESK_ASSETS_UNAVAILABLE", "RECHECK_DESK_FILES"))
                self.assertEqual((stopped["new_refund_attempts"], stopped["provider_requests"]), (0, 0))
                self.assertNotIn("records", stopped)
            self.assertIn("调查台的页面文件", terminal(self, *args))
            self.assertIn("Check your copy of RunProof", terminal(self, *args, "--en"))
        self.assertFalse(out.exists())

    def restored_sdk_args(self):
        self.forbid_new_refunds()
        board = self.desk_board()
        self.enterContext(chdir(board.folder.parent.parent))
        sdk = board.folder.parent / "sdk" / "python.exe"
        self.enterContext(patch.object(host.setup, "layout", return_value={"python": sdk}))
        self.enterContext(patch.object(host.server, "LocalDesk", side_effect=AssertionError("no listener")))
        return board, [*cli(board.commands()["resume"]), "--sdk-python", sdk]

    def test_desk_startup_replays_before_sdk_wait_and_offers_a_read_only_check(self):
        board, args = self.restored_sdk_args()
        for lang, waiting, version, loading in [
            ([], "正在等补件，尚未查账", "版本与依赖", "正在加载 openJiuwen"),
            (["--en"], "Waiting. No ledger check yet.", "version and dependencies", "Loading openJiuwen"),
        ]:
            with (patch.object(host.refund_case.source, "check_sdk"),
                  patch.object(host.native, "session", side_effect=ValueError("SDK_TIMEOUT"))):
                output = terminal(self, *args, *lang)
            self.assertLess(output.index(waiting), output.index(version))
            self.assertLess(output.index(version), output.index(loading))
            self.assertLess(output.index(loading), output.index("DESK_STOPPED engine SDK_TIMEOUT"))
            verify = board.commands()["verify"] + (" --en" if lang else "")
            self.assertIn(verify, output[:output.index(loading)].splitlines())
            self.assertNotIn("--new", output)
            self.assertNotIn("DESK_READY", output)
            checked = walk.call(self, 2, *cli(board.commands()["verify"]))
            self.assertEqual(checked["record_sha256"], board.pin)
            self.assertEqual(checked["steps"], ["ask_operator"])

    def test_desk_startup_no_environment_probe_or_saved_status_on_a_bad_pin(self):
        board, args = self.restored_sdk_args()
        args[args.index(board.pin)] = "0" * 64
        with patch.object(host.refund_case.source, "check_sdk", side_effect=AssertionError("wrong record")):
            message = terminal(self, *args)
        for fragment in ("正在等补件", "交接时的进度", "版本与依赖", "python -", "0" * 64):
            self.assertNotIn(fragment, message)

    def test_desk_startup_rechecks_even_after_the_early_message(self):
        board, args = self.restored_sdk_args()

        @contextmanager
        def changed(*_):
            board.path.write_bytes(board.path.read_bytes() + b" ")
            yield object()

        with (patch.object(host.refund_case.source, "check_sdk"),
              patch.object(host.native, "session", changed),
              patch.object(host.Board, "publish", side_effect=AssertionError("no publication"))):
            message = terminal(self, *args)
        self.assertIn("正在等补件", message)
        self.assertIn("组件已加载", message)
        self.assertIn("勿使用上面的接手命令", message)
        self.assertNotIn("在本机浏览器打开", message)

    def test_desk_startup_json_does_not_mix_the_early_message_with_the_result(self):
        board, args = self.restored_sdk_args()
        with (patch.object(host.refund_case.source, "check_sdk", side_effect=ValueError("SDK_ENVIRONMENT_NOT_VERIFIED")),
              patch.object(host.recovery, "show_record", side_effect=AssertionError("human text")),
              patch.object(host.recovery, "Thread", side_effect=AssertionError("progress timer"))):
            output = terminal(self, *args, "--json")
        self.assertEqual(len(output.splitlines()), 1)
        result = strict(output.encode())
        self.assertEqual(result["stage"], "environment")
        self.assertEqual(result["recovery"]["verify"], board.commands()["verify"])

    def test_desk_startup_clock_names_the_active_stage_and_its_own_elapsed_time(self):
        board = self.desk_board()
        for english, expected in [(False, "[28s] 载入组件。 本步已等 16 秒"), (True, "[28s] Loading. This step has taken 16s")]:
            board.args.json, board.args.en = False, english
            out = StringIO()
            with patch.object(host.recovery, "monotonic", side_effect=[0, 12, 12, 28, 28]), redirect_stdout(out):
                checks = host.recovery.Checkpoints(board.args)
                checks.stage("载入组件。", "Loading.")
                checks.remind()
            self.assertIn(expected, out.getvalue())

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

    def test_desk_prepare_saves_one_pending_question_and_never_opens_a_listener(self):
        local, path = self.original_desk()
        self.forbid_new_refunds()
        out = local / "first question"
        with (patch.object(host.server, "assets", side_effect=AssertionError("no pages")),
              patch.object(host.server, "LocalDesk", side_effect=AssertionError("no port")),
              patch.object(host.native, "session", side_effect=AssertionError("no SDK"))):
            first = walk.call(self, 0, "desk-prepare", "--source", path, self.pin, "--out", out)
            self.assertEqual(first["status"], "DESK_PREPARED")
            self.assertNotIn("url", first)
            self.assertEqual((first["finished"], first["waiting_for"], first["first_question_sdk_calls"]),
                             (False, "operator", 0))
            self.assertEqual((first["new_refund_attempts"], first["refund_retries"], first["provider_requests"]),
                             (0, 0, 0))
            saved = strict((out / "opening.json").read_bytes())
            self.assertEqual(saved["record"], strict((out / "round-001-0.json").read_bytes()))
            self.assertEqual(saved["record"]["deliveries"], [])
            self.assertEqual(saved["record"]["observed"]["reads"], [])
            self.assertFalse(list(path.parent.glob(".desk-*")))
            Path(first["case"]).rename(local / "original case kept elsewhere")
            checked = walk.call(self, 2, *cli(first["commands"]["verify"]))
            self.assertEqual((checked["turn"], checked["steps"]), (5, ["ask_operator"]))
            self.assertEqual(checked["record_sha256"], first["record_sha256"])
            self.assertEqual(checked["handoff_sha256"], first["sha256"])
        with patch.object(host.desk, "begin", side_effect=AssertionError("no second ask")), \
                patch.object(host.server, "LocalDesk") as factory:
            listener = factory.return_value.__enter__.return_value
            listener.origin, listener.key = "http://127.0.0.1:12345", "fixture"
            listener.listen.return_value = "CLOSED"
            rows = terminal(self, *cli(first["commands"]["resume"]), "--json", expected=0)
        ready, end = [strict(line.encode()) for line in rows.splitlines()]
        self.assertEqual(ready["attempts"], 0)
        self.assertEqual(end["record_sha256"], checked["record_sha256"])

    def test_desk_prepare_new_output_claim_precedes_refunds_and_survives_interruption(self):
        local, _ = self.original_desk()
        out = local / "reserve this"

        def interrupt(*_):
            self.assertTrue(out.is_dir())
            raise KeyboardInterrupt

        with patch.object(host.refund_case.source, "start", side_effect=interrupt) as start:
            args = ["desk-prepare", "--new", "--out", out]
            first = walk.call(self, 3, *args)
            self.assertEqual(first["next"], "CHECK_ORIGINAL")
            self.assertIn("demo.rpf133_offline verify", first["inspect"])
            self.assertNotIn("commands", first)
            self.assertEqual(walk.call(self, 3, *args)["reason"], "OUTPUT_EXISTS")
        start.assert_called_once()
        self.assertFalse(list(out.iterdir()))

    def test_desk_prepare_new_three_is_distinct_from_reusing_the_case(self):
        local, _ = self.original_desk()
        prepared = walk.call(self, 0, "desk-prepare", "--new", "--out", local / "one")
        self.assertEqual((prepared["turn"], prepared["new_refund_attempts"]), (2, 3))
        self.forbid_new_refunds()
        again = walk.call(self, 0, "desk-prepare", "--case", prepared["case"], prepared["case_sha256"],
                          "--out", local / "again")
        self.assertEqual(again["new_refund_attempts"], 0)
        self.assertEqual(again["case_sha256"], prepared["case_sha256"])
        self.assertNotEqual(again["record_sha256"], prepared["record_sha256"])
        self.assertNotEqual(again["sha256"], prepared["sha256"])
        crossed = walk.call(self, 3, "desk-check", again["file"], prepared["sha256"])
        self.assertEqual(crossed["reason"], "WRONG_TRANSFER")
        self.assertNotIn("recovery", crossed)

    def test_desk_prepare_incompatible_or_missing_options_never_reach_a_new_run(self):
        with (patch.object(host, "main", side_effect=AssertionError("invalid options")),
              redirect_stderr(StringIO())):
            for extra in ([], ["--case", "case", "digest"], ["--handoff", "file", "digest"],
                          ["--resume", "file", "digest"], ["--source", "folder", "pin"],
                          ["--archive", "folder", "pin"], ["--sample-archive"], ["--out", ".local/two"]):
                with self.subTest(extra=extra), self.assertRaises(SystemExit) as error:
                    walk.cli.main(["desk-prepare", "--new", *(["--out", ".local/one"] if extra else []), *extra])
                self.assertEqual(error.exception.code, 3)

    def test_desk_prepare_lost_write_reply_only_checks_the_exact_full_file(self):
        local, path = self.original_desk()
        self.forbid_new_refunds()
        actual = host.io.write_new

        def interrupted(file, raw):
            actual(file, raw)
            if file.name == "opening.json":
                raise KeyboardInterrupt

        with patch.object(host.io, "write_new", side_effect=interrupted):
            stop = walk.call(self, 3, "desk-prepare", "--source", path, self.pin, "--out", local / "lost")
        self.assertEqual((stop["reason"], stop["next"]), ("INTERRUPTED", "CHECK_LAST_SAVE"))
        self.assertNotIn("recovery", stop)
        cmd = cli(stop["inspect"])
        self.assertEqual(len(cmd), 3)
        self.assertEqual(Path(cmd[1]), Path(".local/lost/opening.json"))
        self.assertEqual(walk.call(self, 2, *cmd)["turn"], 5)

    def test_desk_prepare_bad_reconstruction_never_returns_success_or_a_resume_command(self):
        local, path = self.original_desk()
        self.forbid_new_refunds()
        receive = host.handoff.receive

        def changed(*args, **kwargs):
            doc, _ = receive(*args, **kwargs)
            doc["writes_authorized"] = True
            return doc, None

        with patch.object(host.handoff, "receive", side_effect=changed):
            stop = walk.call(self, 3, "desk-prepare", "--source", path, self.pin, "--out", local / "changed")
        self.assertEqual((stop["reason"], stop["next"]), ("WRONG_OPENING", "CHECK_LAST_SAVE"))
        self.assertNotIn("recovery", stop)
        self.assertNotIn("commands", stop)
        self.assertIn("opening.json", stop["inspect"])

    def test_desk_prepare_audit_failure_never_exports_the_opening(self):
        board = self.desk_board()
        self.enterContext(chdir(board.folder.parent.parent))
        self.forbid_new_refunds()
        out = board.folder.parent / "not checked"
        sdk = board.folder.parent / "sdk" / "python.exe"

        @contextmanager
        def bad_audit(*_):
            yield object()
            self.assertTrue(out.exists())
            self.assertFalse(list(out.iterdir()))
            raise ValueError("SDK_BOUNDARY")

        with (patch.object(host.setup, "layout", return_value={"python": sdk}),
              patch.object(host.refund_case.source, "check_sdk"),
              patch.object(host.native, "session", bad_audit),
              patch.object(host.desk, "begin", return_value=board.doc), patch.object(host.handoff, "send") as send):
            stop = walk.call(self, 3, "desk-prepare", "--case", *board.pair, "--sdk-python", sdk, "--out", out)
        self.assertEqual((stop["stage"], stop["reason"]), ("audit", "SDK_BOUNDARY"))
        self.assertEqual(stop["recovery"]["kind"], "case")
        self.assertFalse(list(out.iterdir()))
        send.assert_not_called()

    def test_desk_prepare_both_languages_explain_pending_digests_and_commands(self):
        local, path = self.original_desk()
        self.forbid_new_refunds()
        for lang, label, pending in (([], "中文", "仍待补件"), (["--en"], "English", "Exit 2 means pending")):
            message = terminal(self, "desk-prepare", "--source", path, self.pin, "--out", local / label,
                               *lang, expected=0)
            self.assertIn(pending, message)
            commands = [cli(s) for s in message.splitlines() if "opening.json" in s and s.startswith("python ")]
            self.assertEqual(len(commands), 2)
            verify, resume = commands
            self.assertEqual(verify[0], "desk-check")
            self.assertEqual(resume[:2], ["desk", "--handoff"])
            self.assertEqual(verify[1:], resume[2:])
            self.assertEqual("--en" in verify, bool(lang))
            self.assertNotIn("--new", message)
