"""The SDK sees only what the version investigator requested. CI needs no SDK."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import inquiry_lab, inquiry_practice
from integrations.openjiuwen.inquiry import change_agent as agent, changes, session
from integrations.openjiuwen.inquiry.sources import canonical, digest


class ChangeAgent(unittest.TestCase):
    def setUp(self):
        self.body = changes.command({"changes": "examples"})["input"]

    def test_version_inquiry_avoids_unsupported_active_and_unnecessary_hold(self):
        original = deepcopy(self.body)
        result = agent.run(self.body)
        self.assertEqual(self.body, original)
        self.assertEqual(result["engine"], "rules")
        self.assertEqual(result["summary"]["baseline"],
                         {"supported": 3, "blocked": 3, "unnecessary_hold": 2, "reads": 8})
        self.assertEqual(result["summary"]["agent"],
                         {"supported": 8, "blocked": 0, "unnecessary_hold": 0, "reads": 19})
        self.assertFalse(result["writes_authorized"] or result["new_provider_requests"])
        rows = {r["id"]: r for r in result["rows"]}
        for key, actions in (("INV-01", ["receipt", "history", "current", "confirm"]),
                             ("OPS-02", ["receipt", "hold"]), ("OPS-06", ["receipt", "hold"]),
                             ("INV-07", ["receipt", "history", "hold"])):
            self.assertEqual([s["action"] for s in rows[key]["agent"]["steps"]], actions)

    def test_current_only_cannot_distinguish_typing_or_removal_of_history(self):
        case = self.body["cases"][4]
        for history in ([], None, case["history"] * 2, [case["history"][0] | {"values": {"enabled": 1}}]):
            row = case | {"history": history}
            self.assertEqual(agent.investigate(row, 1, current_only=True)["proposal"], "active")
            self.assertEqual(agent.investigate(row, 1)["proposal"], "hold")
        for current in (None, case["current"] | {"values": {}}, case["current"] | {"target": "wrong"}):
            self.assertEqual(agent.investigate(case | {"current": current}, 1)["proposal"], "hold")
        case["history"][0]["values"]["other"] = 1
        case["current"]["values"]["other"] = 2
        self.assertEqual(agent.investigate(case, 1)["proposal"], "confirm")

    def test_blind_view_and_first_observation_independent_of_later_evidence(self):
        case = self.body["cases"][0]
        altered = case | {"proposal": "retry", "history": None, "current": None}
        a, b = [agent.investigate(c, 1) for c in (case, altered)]
        self.assertEqual(a["request"], b["request"])
        self.assertEqual(a["steps"][0], b["steps"][0])
        self.assertEqual(a["steps"][1]["input_sha256"], b["steps"][1]["input_sha256"])
        self.assertNotEqual(a["proposal"], b["proposal"])
        visible = canonical([a["request"], a["steps"]])
        for value in (case["id"], case["target"], case["request"], "stock", "assessment", "committed"):
            self.assertNotIn(value.encode(), visible)

    def test_wrong_sdk_feedback_is_rejected(self):
        class Channel:
            def send(self, frame):
                self.request = frame["request"]

            def get(self):
                return {"op": "choose", "view": {"request": self.request, "observations": {"current": None}}}

        with self.assertRaisesRegex(ValueError, "OBSERVATION_MISMATCH"):
            agent.investigate(self.body["cases"][0], 1, channel=Channel())

    def test_cli_digest_replay_and_no_overwrite(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        for module in (inquiry_lab, inquiry_practice, session):
            self.enterContext(patch.object(module, "ROOT", root))
        base = root / ".local"
        base.mkdir()
        path = base / "cases.json"
        path.write_text(json.dumps(self.body, ensure_ascii=False, indent=2), encoding="utf-8")
        pin = sha256(path.read_bytes()).hexdigest()
        output = base / "evidence"
        args = ["--input", str(path), pin, "--out", str(output)]
        with redirect_stdout(StringIO()) as stream, redirect_stderr(StringIO()):
            self.assertEqual(agent.main(args), 0)
            self.assertEqual(agent.main(args), 3)
            rejected = base / "rejected"
            self.assertEqual(agent.main(["--input", str(path), "0" * 64, "--out", str(rejected)]), 3)
            self.assertFalse(rejected.exists())
        self.assertEqual((output / "agent.json").read_bytes(), canonical(agent.run(self.body)))
        self.assertEqual(json.loads(stream.getvalue())["sha256"], digest(agent.run(self.body)))
