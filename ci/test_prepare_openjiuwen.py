"""The SDK bootstrap must never synchronize an existing or out-of-tree environment."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import prepare_openjiuwen as setup


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="space in name "))).resolve()
        target = self.root / setup.LOCK_PATH
        target.parent.mkdir(parents=True)
        target.write_bytes((setup.ROOT / setup.LOCK_PATH).read_bytes())
        self.paths = setup.layout(self.root)
        self.args = SimpleNamespace(install=True, uv=Path("uv.exe"), rehearse=False)

    def test_no_install_without_opt_in(self):
        self.args.install = False
        with self.assertRaisesRegex(ValueError, "SDK_MISSING"):
            setup.prepare(self.paths, self.args)
        self.assertFalse((self.root / ".local").exists())

    def test_ignore_stale_environment(self):
        # Clearing and restoring os.environ drops empty variables from child processes on Windows.
        env = {"PATH": "tools", "UV_CACHE_DIR": "/elsewhere", "UV_INDEX": "wrong", "OTHER_TOKEN": "dummy"}
        with patch.object(os, "environ", env):
            self.assertEqual(setup.layout(self.root)["sdk"], self.root / ".local/rpf-128-129/sdk")
            self.assertEqual(setup.child_env(), {"PATH": "tools"})

    def test_existing_directory_untouched(self):
        self.paths["sdk"].mkdir(parents=True)
        marker = self.paths["sdk"] / "keep"
        marker.write_bytes(b"old")
        with patch.object(setup, "install") as install, self.assertRaisesRegex(ValueError, "INCOMPLETE"):
            setup.prepare(self.paths, self.args)
        install.assert_not_called()
        self.assertEqual(marker.read_bytes(), b"old")

    def test_existing_environment_never_synced(self):
        self.paths["python"].parent.mkdir(parents=True)
        self.paths["python"].touch()
        (self.paths["sdk"] / "pyvenv.cfg").touch()
        with patch.object(setup, "install") as install, patch.object(setup, "score", return_value={}):
            with self.assertRaisesRegex(ValueError, "NOT_VERIFIED"):
                setup.prepare(self.paths, self.args)
        install.assert_not_called()

    def test_bad_lock_stops_before_install(self):
        self.paths["lock"].write_bytes(b"bad lock")
        with self.assertRaisesRegex(ValueError, "LOCK_CHANGED"):
            setup.layout(self.root)

    def test_outside_and_redirect(self):
        for path in ("../sdk", self.root.parent / "outside"):
            with self.assertRaisesRegex(ValueError, "UNSAFE"):
                setup.local(self.root, path)
        if os.name != "nt":
            (self.root / ".local").symlink_to(self.root.parent, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "UNSAFE"):
                setup.layout(self.root)

    def setup_rehearsal(self):
        self.paths["python"].parent.mkdir(parents=True)
        self.paths["python"].touch()
        (self.paths["sdk"] / "pyvenv.cfg").touch()
        self.args.rehearse = True
        self.folder = self.paths["sdk"].parent / ("openjiuwen-" + "f" * 32)
        self.relative = self.folder.relative_to(self.root).as_posix()
        self.enterContext(patch.object(setup, "uuid4", return_value=SimpleNamespace(hex="f" * 32)))
        shared = dict(run_id="a" * 32, report_sha256="b" * 64, sessions=6,
                      refused_config_proposals=2, refund_retries=0, provider_requests=0)
        self.started = dict(shared, status="OPENJIUWEN_SCORE_REHEARSED", folder=self.folder.as_posix(),
                            reference=(self.folder / "run").as_posix(), html=(self.folder / "index.html").as_posix(),
                            score_html=(self.folder / "score.html").as_posix(), score_html_sha256="c" * 64)
        self.checked = dict(shared, status="OPENJIUWEN_FOLDER_CHECKED", refund_attempts=6,
                            score_html=dict(status="CHECKED", sha256="c" * 64))
        self.env = dict(status="OPENJIUWEN_ENVIRONMENT_CHECKED", lock_sha256=setup.LOCK_PIN)

    def setup_output(self, code, *replies):
        err, out = StringIO(), StringIO()
        target = SimpleNamespace(executable=sys.executable, platform="win32", version_info=(3, 12),
                                 prefix="x", base_prefix="x", implementation=sys.implementation, stderr=err)
        with (patch.object(setup, "ROOT", self.root), patch.object(setup, "sys", target),
              patch.object(setup.platform, "machine", return_value="AMD64"),
              patch.object(sys, "argv", ["prepare_openjiuwen.py", "--rehearse"]),
              patch.object(setup, "score", side_effect=[dict(self.env), *replies]) as command,
              redirect_stdout(out)):
            self.assertEqual(setup.main(), code)
        self.assertNotIn("private", err.getvalue() + out.getvalue())
        self.assertEqual(command.call_args_list[0].args, (self.paths["python"], "check-environment"))
        reply = json.loads(out.getvalue())
        if code:
            self.assertEqual(reply["status"], "SETUP_STOPPED")
            self.assertNotIn("run", reply)
            self.assertNotIn("resume", reply)
        return reply, command.call_args_list, [json.loads(line) for line in err.getvalue().splitlines()[1:]]

    def test_rehearse_announces_the_parent_choice_and_verifies_the_same_run(self):
        self.setup_rehearsal()
        result, calls, progress = self.setup_output(0, self.started, self.checked)
        self.assertEqual(result["run"], self.started)
        self.assertEqual(result["verified"], self.checked["status"])
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[1].args, (self.paths["python"], "rehearse", str(self.folder)))
        self.assertEqual(calls[2].args, (sys.executable, "verify", str(self.folder),
                                         "--expect-report-sha256", self.started["report_sha256"]))
        self.assertEqual([p["stage"] for p in progress], ["rehearse", "verify"])
        self.assertEqual([p["original"] for p in progress], [self.relative] * 2)

    def test_rehearse_interrupted_at_either_step_only_inspects_the_assigned_location(self):
        self.setup_rehearsal()
        inspect = "python -E -S -B -X utf8 -m demo.openjiuwen_score verify " + self.relative
        for stop in (KeyboardInterrupt(), setup.subprocess.TimeoutExpired(["private"], 10),
                     OSError("private on disk"), ValueError("private file")):
            for before in ([], [self.started]):
                result, calls, announced = self.setup_output(3, *before, stop)
                self.assertEqual(len(calls), 2 + len(before))
                self.assertEqual(result["original"], self.relative)
                self.assertEqual(result["stage"], "verify" if before else "rehearse")
                suffix = " --expect-report-sha256 " + self.started["report_sha256"] if before else ""
                self.assertEqual(result["inspect"], inspect + suffix)
                self.assertEqual(announced[-1]["inspect"], result["inspect"])

    def test_rehearse_never_checks_a_path_or_pin_from_a_crossed_receipt(self):
        self.setup_rehearsal()
        for key in ("folder", "reference", "html", "score_html", "report_sha256", "score_html_sha256",
                    "run_id", "status", "sessions", "refused_config_proposals", "refund_retries", "provider_requests"):
            wrong = dict(self.started)
            wrong[key] = False if key in ("refund_retries", "provider_requests") else "private"
            result, calls, _ = self.setup_output(3, wrong)
            self.assertEqual(len(calls), 2)
            self.assertEqual(result["stage"], "rehearse")
            self.assertNotIn("--expect-report", result["inspect"])

    def test_rehearse_crossed_independent_results_stop_before_success(self):
        self.setup_rehearsal()
        for change in (dict(run_id="f" * 32), dict(report_sha256="d" * 64), dict(score_html={}),
                       dict(score_html=dict(status="CHECKED", sha256="f" * 64)), dict(status=None),
                       dict(provider_requests=False), dict(refund_attempts=5), dict(sessions=6.0),
                       dict(refund_retries=1), dict(refused_config_proposals=1)):
            result, calls, _ = self.setup_output(3, self.started, self.checked | change)
            self.assertEqual(len(calls), 3)
            self.assertEqual(result["stage"], "verify")
            self.assertEqual(result["reason"], "REHEARSAL_MISMATCH")

    def test_rehearse_occupied_location_is_never_claimed_as_this_run(self):
        self.setup_rehearsal()
        self.folder.mkdir()
        result, calls, progress = self.setup_output(3)
        self.assertEqual((result["reason"], len(calls), progress), ("OUTPUT_EXISTS", 1, []))
        self.assertNotIn("original", result)
        self.assertNotIn("inspect", result)
        self.assertFalse(list(self.folder.iterdir()))

    def test_reject_relative_uv(self):
        with self.assertRaisesRegex(ValueError, "ABSOLUTE_UV"):
            setup.install(self.paths, self.args.uv)
        self.assertFalse((self.root / ".local").exists())
