"""The SDK bootstrap must never synchronize an existing or out-of-tree environment."""
import os
from pathlib import Path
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

    def test_reject_relative_uv(self):
        with self.assertRaisesRegex(ValueError, "ABSOLUTE_UV"):
            setup.install(self.paths, self.args.uv)
        self.assertFalse((self.root / ".local").exists())
