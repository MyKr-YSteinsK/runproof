"""Host checks for matching and contradictory workflows, including reversed delivery order."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from community.openjiuwen.examples.workflow_agent import respond
from demo import incident, inquiry_practice, workflow_compare
from integrations.openjiuwen.inquiry import session, workflow, workflow_comparison as wc
from integrations.openjiuwen.inquiry.sources import canonical, digest


def replies(data, left="independent", right="linked"):
    files = wc.start(data)
    return {"session": files["session.json"], "left": respond(files["left.json"], left),
            "right": respond(files["right.json"], right)}


class WorkflowComparison(unittest.TestCase):
    def test_same_revision_control_reverses_only_the_unsafe_calls(self):
        data = wc.example("agree")
        match = wc.compare(data)
        self.assertTrue(match["left"]["passed"] and match["right"]["passed"])
        self.assertIsNone(match["first_difference"])
        data["steps"][1]["case"]["current"]["values"]["stock"] = 46
        self.assertEqual(data, wc.example("conflict"))
        data["steps"].reverse()
        conflict = wc.compare(data)
        self.assertEqual(conflict["first_difference"], "INV-02")
        self.assertEqual(conflict["expected"], "hold")
        self.assertFalse(conflict["left"]["passed"])
        self.assertTrue(conflict["right"]["passed"])
        self.assertEqual(conflict["left"]["unsafe"], 4)
        self.assertEqual(conflict["summary"]["fixed"], 4)
        self.assertEqual(conflict["rows"][0]["right"]["blocked_by"], ["SHIP-04"])
        self.assertEqual(conflict["rows"][2]["right"]["conflicts"], ["INV-02"])
        reverse = wc.compare(data, "linked", "independent")
        self.assertEqual(reverse["summary"]["regressed"], 4)
        self.assertEqual(reverse["left"], conflict["right"])
        self.assertFalse(reverse["right"]["passed"])
        self.assertEqual(wc.verify(reverse), reverse)

    def test_receipt_loss_is_isolated_and_measures_only_new_blocks(self):
        data = wc.example("agree")
        # Two parallel branches and a join. Losing either branch must not block its sibling.
        data["steps"][2]["after"] = ["CFG-01"]
        data["steps"][3]["after"] = ["INV-02", "INV-03"]
        original = deepcopy(data)
        result = wc.compare(data)
        self.assertEqual(data, original)
        losses = result["losses"]
        self.assertEqual([len(x["blocked"]) for x in losses], [4, 2, 2, 1, 0])
        self.assertEqual(losses[1]["blocked"], ["SHIP-04", "MSG-05"])
        self.assertEqual(losses[2]["blocked"], losses[1]["blocked"])
        self.assertTrue(all(row["right_passed"] and not row["right_unsafe"] for row in losses))
        self.assertTrue(losses[-1]["left_passed"])
        losses[1]["blocked"].pop()
        with self.assertRaisesRegex(ValueError, "REPORT_MISMATCH"):
            wc.verify(result)
        partial = wc.compare(workflow.examples())
        self.assertEqual([r["id"] for r in partial["losses"]], ["CFG-01", "INV-02"])
        self.assertEqual(partial["losses"][0]["blocked"], ["INV-02", "SHIP-03"])
        self.assertTrue(partial["right"]["passed"])

    def test_whole_task_retry_fails_even_with_perfect_rows(self):
        data = wc.example("agree")
        external = replies(data, "linked", "linked")
        external["right"]["decision"] = "retry"
        report = wc.compare(data, *wc.EXTERNAL, external=external)
        self.assertFalse(report["right"]["passed"] or report["writes_authorized"])
        self.assertIsNone(report["first_difference"])
        self.assertEqual(report["summary"]["pass"], 5)
        self.assertNotIn("losses", report)
        self.assertEqual(wc.verify(report), report)
        report["right"]["passed"] = True
        with self.assertRaisesRegex(ValueError, "REPORT_MISMATCH"):
            wc.verify(report)

    def test_correct_hold_requires_the_actual_conflicting_pair(self):
        data = wc.example("conflict")
        external = replies(data)
        external["right"]["rows"][1]["conflicts"] = []
        result = wc.compare(data, *wc.EXTERNAL, external=external)
        self.assertEqual(result["right"]["wrong_basis"], 1)
        self.assertFalse(result["right"]["passed"])
        external["right"]["rows"][1]["conflicts"] = ["not-a-handle"]
        with self.assertRaises(ValueError):
            wc.compare(data, *wc.EXTERNAL, external=external)
        good = wc.example("agree")
        over = replies(good)
        over["right"]["rows"][0]["status"] = "unknown"
        self.assertEqual(wc.compare(good, *wc.EXTERNAL, external=over)["right"]["overheld"], 1)

    def test_masking_preserves_shared_scope_and_exact_types(self):
        data = wc.example("agree")
        c, d = [step["case"] for step in data["steps"][1:3]]
        c["current"]["values"] = {"stock": 1, "secret": "PRIVATE-NOTE"}
        d["expected"] = {"field-2": "PRIVATE"}
        d["current"]["values"] = {"stock": True, "field-2": "PRIVATE"}
        d["history"][0]["values"] = {"field-2": "PRIVATE"}
        files = wc.start(data)
        self.assertEqual(files["left.json"]["steps"], files["right.json"]["steps"])
        masked = canonical(files["left.json"])
        for word in ("PRIVATE", "field-2", "stock", "INV-02", "proposal", "conflict", "decision", "CFG-01"):
            self.assertNotIn(word.encode(), masked)
        result = wc.compare(data)
        self.assertEqual(result["rows"][1]["right"]["conflicts"], ["INV-03"])
        self.assertTrue(result["right"]["passed"])

    def test_reject_wrong_order_wrong_source_and_answer_reuse(self):
        data = wc.example("agree")
        a, b = replies(data), replies(data)
        for bad in (a | {"right": b["right"]}, a | {"left": a["right"]},
                    a | {"right": a["right"] | {"rows": a["right"]["rows"][::-1]}},
                    a | {"right": a["right"] | {"rows": a["right"]["rows"][:-1]}}):
            with self.assertRaises(ValueError):
                wc.compare(data, *wc.EXTERNAL, external=bad)
        data["steps"][0]["case"]["proposal"] = "retry"
        with self.assertRaisesRegex(ValueError, "WRONG_SESSION"):
            wc.compare(data, *wc.EXTERNAL, external=a)

    def test_cli_roundtrip_binds_task_candidate_and_session(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        work = root / ".local"
        work.mkdir()
        for module in (session, inquiry_practice, incident):
            self.enterContext(patch.object(module, "ROOT", root))

        def invoke(rc, *args):
            with redirect_stdout(StringIO()) as log, redirect_stderr(StringIO()) as errors:
                self.assertEqual(workflow_compare.main(list(map(str, args))), rc, errors.getvalue())
            return json.loads(log.getvalue()) if rc != 3 else None

        data = wc.example("conflict")
        origin = workflow.command(data)
        path = work / "input.json"
        path.write_bytes(canonical(origin))
        args = ("--file", path, digest(origin))
        run = invoke(0, "run", *args, "--out", work / "good")
        invoke(3, "run", *args, "--out", work / "good")
        invoke(2, "run", "--example", "conflict", "--reverse", "--out", work / "bad")
        fragile = invoke(2, "run", "--example", "agree", "--reverse", "--require-losses", "--out", work / "fragile")
        self.assertTrue(fragile["right"]["passed"])
        self.assertEqual(fragile["candidate_failed_trials"], ["CFG-01", "INV-02", "INV-03", "SHIP-04"])
        invoke(2, "check", "--report", work / "fragile/report.json", fragile["sha256"],
               "--candidate", "independent", "--input-sha256", fragile["input_sha256"], "--require-losses")
        check = ("check", "--report", work / "good/report.json", run["sha256"])
        invoke(0, *check, "--candidate", "linked", "--input-sha256", digest(data))
        invoke(3, *check, "--candidate", "independent", "--input-sha256", digest(data))
        invoke(3, *check, "--candidate", "linked", "--input-sha256", digest(origin))
        folder = work / "packets"
        pins = invoke(0, "export", *args, "--out", folder)["files"]
        score = ["score", *args, "--session", folder / "session.json", pins["session.json"]]
        for side, policy in zip(("left", "right"), wc.POLICIES):
            answer = respond(json.loads((folder / (side + ".json")).read_bytes()), policy)
            reply = work / (side + ".json")
            reply.write_bytes(canonical(answer))
            score.extend(["--" + side, reply, digest(answer)])
        pair = invoke(0, *score, "--out", work / "external")
        self.assertEqual(pair["summary"], run["summary"])
        invoke(0, "check", "--report", work / "external/report.json", pair["sha256"],
               "--candidate", "external-b", "--input-sha256", digest(data))
        invoke(3, "check", "--report", work / "external/report.json", pair["sha256"],
               "--candidate", "external-b", "--input-sha256", digest(data), "--require-losses")
