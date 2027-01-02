"""The probe CLI verifies an investigation and its budget, not permission to continue a workflow."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ci.test_workflow import export
from demo import incident, inquiry_practice, workflow_probe
from integrations.openjiuwen.inquiry import session, workflow
from integrations.openjiuwen.inquiry.sources import canonical, digest


class WorkflowProbeCLI(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.work = root / ".local"
        self.work.mkdir()
        for module in (session, incident, inquiry_practice):
            self.enterContext(patch.object(module, "ROOT", root))

    def invoke(self, expected, *args):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = workflow_probe.main(list(map(str, args)))
        self.assertEqual(code, expected, err.getvalue())
        if expected:
            self.assertEqual(out.getvalue(), "")
            self.assertIn("error", json.loads(err.getvalue()))
            return
        return json.loads(out.getvalue())

    def test_hold_replays_and_requires_same_task_and_limit(self):
        folder = self.work / "trial"
        run = self.invoke(0, "run", "--example", "conflict", "--out", folder)
        self.assertEqual(run["host"]["decision"], "hold")
        self.assertEqual(run["limit"], 2)
        self.assertEqual(run["linked"]["stop"], "conflict")
        self.assertEqual(run["linked"]["order"], ["INV-02", "INV-03"])
        self.assertEqual(run["linked"]["calls"], run["setup_calls"] + 2)
        self.assertFalse(run["writes_authorized"])
        self.assertEqual(run["new_provider_requests"], 0)
        path = folder / "report.json"
        original = path.read_bytes()
        self.assertEqual(sha256(original).hexdigest(), run["sha256"])
        model = json.loads(original)["model"]
        if model is not None:
            self.assertEqual(run["model"]["calls"], model["calls"])
            self.assertEqual(run["model"]["trace"]["order"], [r["id"] for r in model["trace"]["reads"]])
            self.assertEqual(run["model"]["trace"]["stop"], model["trace"]["stop"])
        check = ("check", "--report", path, run["sha256"], "--input-sha256")
        self.assertEqual(self.invoke(0, *check, run["input_sha256"], "--limit", 2), run)
        self.invoke(3, *check, run["input_sha256"], "--limit", 3)
        self.invoke(3, *check, "0" * 64, "--limit", 2)
        self.invoke(3, "run", "--example", "agree", "--out", folder)
        self.assertEqual(path.read_bytes(), original)

    def test_reject_rehashed_edit_and_command_in_place_of_report(self):
        folder = self.work / "trial"
        run = self.invoke(0, "run", "--example", "agree", "--out", folder)
        forged = json.loads((folder / "report.json").read_bytes())
        forged["linked"]["calls"] += 1
        path = self.work / "other.json"
        for doc in (forged, {"workflow_probe": "agree", "limit": 2}):
            path.write_bytes(canonical(doc))
            for pin in (run["sha256"], digest(doc)):
                self.invoke(3, "check", "--report", path, pin, "--input-sha256", run["input_sha256"], "--limit", 2)

    def test_original_bytes_and_normalized_task_have_distinct_pins(self):
        data = workflow.examples()
        for i, doc in enumerate((data, export(data), workflow.command(data))):
            raw = json.dumps(doc, ensure_ascii=False, indent=2).encode()
            path = self.work / f"source-{i}.json"
            path.write_bytes(raw)
            args = ("--out", self.work / f"result-{i}", "--limit", 32)
            self.invoke(3, "run", "--file", path, digest(doc), *args)
            result = self.invoke(0, "run", "--file", path, sha256(raw).hexdigest(), *args)
            self.assertEqual(result["input_sha256"], digest(data))
            self.assertIsNone(result["model"])
            self.assertEqual(path.read_bytes(), raw)

    def test_hidden_controls_and_invalid_budgets(self):
        for example, expected in (("hidden_agree", "confirm"), ("hidden_conflict", "hold")):
            args = ("run", "--example", example, "--out", self.work / example)
            self.invoke(3, *args, "--limit", 0)
            self.invoke(3, *args, "--limit", 33)
            result = self.invoke(0, *args)
            self.assertEqual(result["host"]["decision"], expected)
            self.assertEqual(result["linked"]["stop"], "blind")

    def test_check_needs_explicit_limit_and_rejects_ambiguous_inputs(self):
        for args in (("check", "--report", "x", "0" * 64, "--input-sha256", "0" * 64),
                     ("run", "--example", "agree", "--limit", "1", "--limit", "2", "--out", "y"),
                     ("run", "--example", "agree", "--file", "x", "0" * 64, "--out", "y")):
            with self.assertRaises(SystemExit) as err, redirect_stderr(StringIO()):
                workflow_probe.main(list(args))
            self.assertEqual(err.exception.code, 3)
