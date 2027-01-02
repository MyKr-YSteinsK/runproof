"""Exercise the source-to-suite boundary, withheld reads and CI exit codes."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import feedback_trial, incident, inquiry_practice, native_review
from integrations.openjiuwen.inquiry import changes, regression, session, workflow
from integrations.openjiuwen.inquiry.sources import canonical, digest


class Incident(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = feedback_trial.command({"trial": "feedback"})["input"]["cases"][2]

    def test_incident_reversal_and_necessary_reads(self):
        suite = regression.prepare(self.source)
        self.assertEqual(self.source["id"], "Q-627")
        self.assertEqual(suite["cases"][0]["case"], self.source)
        self.assertEqual(len({digest(s["case"]) for s in suite["cases"]}), 10)
        report = regression.compare(suite)
        self.assertTrue(report["passed"])
        self.assertEqual(report, regression.verify(deepcopy(report)))
        summary = report["summary"]
        self.assertEqual((summary["fixed"], summary["left"]["reads"], summary["right"]["reads"]), (9, 10, 21))
        rows = {r["kind"]: r for r in report["rows"]}
        self.assertEqual(rows["original"]["left"]["assessment"], "blocked")
        self.assertEqual(rows["matched"]["left"]["assessment"], "supported")
        self.assertEqual(rows["matched"]["left"]["missing"], ["receipt", "history"])
        self.assertFalse(rows["matched"]["left"]["grounded"])
        self.assertEqual(rows["later"]["left"]["assessment"], "unnecessary_hold")
        self.assertEqual(rows["later"]["right"]["proposal"], "confirm")
        reverse = regression.compare(suite, "evidence", "current")
        self.assertFalse(reverse["passed"])
        self.assertEqual(reverse["summary"]["regressed"], 9)
        slower = regression.compare(suite, "snapshot-first", "evidence")
        self.assertEqual(slower["summary"]["pass"], 10)
        self.assertGreater(slower["summary"]["left"]["reads"], summary["right"]["reads"])
        self.assertFalse(reverse["new_provider_requests"] or reverse["writes_authorized"])

    def test_suite_is_rebuilt_and_original_isolated(self):
        suite = regression.prepare(self.source)
        before = deepcopy(suite)
        suite["cases"][1]["case"]["expected"].clear()
        self.assertEqual(before["cases"][0]["case"], self.source)
        self.assertEqual(before["cases"][0], suite["cases"][0])
        for item in (suite, before | {"cases": before["cases"][:-1]}, before | {"source_sha256": "x"}):
            with self.assertRaises(ValueError):
                regression.compare(item)
        for value in [False, True, changes.SAFE, -changes.SAFE, "", "changed"]:
            source = self.source | {"expected": {"a": value}, "version": changes.SAFE}
            items = regression.prepare(source)["cases"]
            self.assertNotIn("later", [item["kind"] for item in items])
            self.assertIn("CONFLICT", [item["reason"] for item in items])

    def test_answer_sheet_or_changed_trace_cannot_certify_a_guess(self):
        suite = regression.prepare(self.source)
        routes = [["hold"] for _ in suite["cases"]]
        result = regression.compare(suite, right="external-b", actions={"right": routes})
        self.assertEqual(result["summary"]["right"]["incomplete"], len(routes))
        self.assertFalse(result["passed"])
        for edit in [{"passed": True}, {"new_provider_requests": 1}, {"writes_authorized": 0}]:
            with self.assertRaises(ValueError):
                regression.verify(result | edit)
        result["rows"][0]["left"]["steps"][0]["result"] = None
        with self.assertRaises(ValueError):
            regression.verify(result)
        for bad in ([], ["receipt"], ["current", "current", "hold"], ["confirm", "hold"], ["malformed"]):
            with self.assertRaises(ValueError):
                regression.compare(suite, right="external-a", actions={"right": [bad, *routes[1:]]})
        with self.assertRaises(ValueError):
            regression.compare(suite, actions={"left": routes})

    def test_native_config_requires_same_files_and_verdict(self):
        files = native_review._example("config")
        for selected, committed in [(dict(intent=files["intent"], readback=files["readback"]), False), (files, True)]:
            review = native_review.command({"native": "config", "files": selected})
            source = {"regression": "config", "review_sha256": digest(review), "files": selected}
            projection = incident.project_config(source)
            case = projection["cases"][0]
            self.assertEqual(case["id"], digest(review))
            self.assertEqual(changes.evaluate(case)["committed"], committed)
            self.assertEqual(changes.evaluate(case)["current"], "different")
            self.assertNotIn(b"settingsSha256", canonical(projection))
            self.assertNotIn(b"BANNER-", canonical(projection))
            self.assertTrue(regression.compare(regression.prepare(case))["passed"])
            with self.assertRaises(ValueError):
                incident.project_config(source | {"review_sha256": "0" * 64})
        with self.assertRaises(ValueError):
            incident.project_config(source | {"files": native_review._example("acgn")})

    def test_cli_cross_system_roundtrip_binds_suite_and_candidate(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        for module in (incident, inquiry_practice, session):
            self.enterContext(patch.object(module, "ROOT", root))
        out = root / ".local"
        out.mkdir()

        def invoke(status, *args):
            with redirect_stdout(StringIO()) as stream, redirect_stderr(StringIO()) as errors:
                self.assertEqual(incident.main(list(map(str, args))), status, errors.getvalue())
            if status != 3:
                return json.loads(stream.getvalue())["sha256"]

        task = out / "task"
        pin = invoke(2, "workflow", "--example", "--out", task)
        doc = task / "workflow.json"
        self.assertEqual(pin, digest(workflow.command(workflow.examples())))
        suite = out / "suite"
        accepted = invoke(0, "prepare", "--file", doc, pin, "--case", "SHIP-03", "--out", suite)
        invoke(3, "prepare", "--file", doc, pin, "--case", "other", "--out", out / "no")
        invoke(3, "run", "--suite", suite / "suite.json", pin, "--out", out / "no")
        invoke(3, "run", "--suite", suite / "suite.json", accepted, "--out", suite / "nested")
        self.assertFalse((out / "no").exists())
        for a, b, status in [("current", "evidence", 0), ("evidence", "current", 2)]:
            args = ("run", "--suite", suite / "suite.json", accepted, "--left", a, "--right", b, "--out", out / b)
            result = invoke(status, *args)
            invoke(3, *args)
            check = ("check", "--report", out / b / "report.json", result, "--suite-sha256")
            self.assertEqual(invoke(status, *check, accepted, "--candidate", b), result)
            invoke(3, *check, accepted, "--candidate", a)
            invoke(3, *check, pin, "--candidate", b)
