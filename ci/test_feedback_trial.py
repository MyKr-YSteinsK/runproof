"""Paired trial replay. The build and HTTP service must never request a model response."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import feedback_trial as demo, inquiry_practice
from integrations.openjiuwen.inquiry import feedback_trial as trial, session, wire
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


class FeedbackTrial(unittest.TestCase):
    def setUp(self):
        self.data = demo._load("feedback_cases.json", demo.DECK)
        self.entries = demo._load("feedback_recording.json", demo.RECORDING)

    def test_paired_replay_counts_invalid_and_retry_separately(self):
        with patch.object(wire.api, "_configured_sender", side_effect=AssertionError):
            result = demo.command({"trial": "feedback"})
        self.assertEqual(result["new_provider_requests"], 0)
        self.assertIs(result["writes_authorized"], False)
        self.assertEqual(result["summary"]["blind"], dict(confirmed=1, held=4, unresolved=6, invalid=1,
                                                         reads=31, calls=43, retries=0))
        self.assertEqual(result["summary"]["guided"], dict(confirmed=0, held=6, unresolved=6, invalid=0,
                                                          reads=21, calls=33, retries=1))
        self.assertEqual(result["paired"]["blind"]["calls"], 39)
        self.assertEqual(result["paired"]["guided"]["calls"], 32)
        self.assertEqual(result["paired"]["guided"]["retries"], 0)
        failed = result["rows"][4]
        self.assertIsNone(failed["blind"]["proposal"])
        self.assertEqual(failed["blind"]["steps"][-1]["result"], {"error": "CALL_REQUIRED"})
        self.assertEqual(failed["guided"]["steps"][-1]["result"], {"recorded": "retry", "writes_authorized": False})
        self.assertEqual(failed["guided"]["outcome"], "unresolved")
        for body in ({"trial": "feedback", "input": self.data}, {"trial": "live"}, {"trial": True}):
            with self.assertRaises(ValueError):
                demo.command(body)

    def test_only_focus_differs_before_the_first_read(self):
        for i, case in enumerate(self.data["cases"], 1):
            requests = []
            for arm in trial.ARMS:
                def capture(body):
                    requests.append(body)
                    raise StopIteration

                with self.assertRaises(StopIteration):
                    trial.investigate(case, i, arm, capture)
            blind, guided = requests
            contents = [strict(body["messages"][1].pop("content").encode()) for body in requests]
            self.assertEqual(blind, guided)
            self.assertIsNone(contents[0]["request"].pop("focus"))
            self.assertIn(contents[1]["request"].pop("focus"), ("receipt", "history", "current", "retry", "hold"))
            self.assertEqual(contents[0], contents[1])
            self.assertEqual(contents[0]["observations"], {})
            for key in (case["system"], case["id"], case["target"], case["request"], "assessment", "recommendation",
                        "committed", "reason", *case["expected"]):
                self.assertNotIn(key, json.dumps(contents, ensure_ascii=False))

    def test_distinguish_a_missing_read_from_a_wrong_interpretation(self):
        rows = demo.command({"trial": "feedback"})["rows"]
        self.assertEqual(rows[0]["guided"]["missing"], ["receipt"])
        self.assertEqual(rows[0]["guided"]["review"]["assessment"], "unnecessary_hold")
        self.assertEqual(rows[1]["blind"]["missing"], ["history"])
        self.assertEqual(rows[1]["guided"]["outcome"], "held")
        self.assertEqual(rows[2]["guided"]["missing"], [])
        self.assertEqual(rows[2]["guided"]["outcome"], "unresolved")
        # The original was committed, but correctly guessing it is insufficient.
        self.assertEqual(rows[10]["blind"]["review"]["assessment"], "supported")
        self.assertFalse(rows[10]["blind"]["grounded"])
        for row in rows:
            for arm in trial.ARMS:
                self.assertEqual(row[arm]["grounded"], row[arm]["outcome"] in ("confirmed", "held"))

    def test_arms_steps_and_response_identities_cannot_move(self):
        def reject(entries):
            with self.assertRaises(ValueError):
                trial.compare(self.data, entries)
        reject(self.entries[:-1])
        reject([self.entries[1], self.entries[0], *self.entries[2:]])
        altered = deepcopy(self.entries)
        altered[1]["turns"] = self.entries[0]["turns"]
        reject(altered)
        for key, value in (("peak_nano_cny", 0), ("wire_sha256", "0" * 64),
                           ("response_id_sha256", self.entries[0]["turns"][0]["meter"]["response_id_sha256"])):
            edited = deepcopy(self.entries)
            edited[1]["turns"][0]["meter"][key] = value
            reject(edited)
        for turns in (self.entries[0]["turns"][:-1], self.entries[0]["turns"] * 2):
            reject([self.entries[0] | {"turns": turns}, *self.entries[1:]])
        edited = deepcopy(self.data)
        edited["cases"][1]["id"] = "OTHER"
        with self.assertRaisesRegex(ValueError, "WRONG_ROUTE"):
            trial.compare(edited, self.entries)
        with self.assertRaisesRegex(ValueError, "TRIAL_CHANGED"):
            demo._load("feedback_recording.json", "f" * 64)

    def test_sdk_feedback_cannot_be_injected_or_swapped(self):
        class WrongWorker:
            def send(self, frame):
                self.request = frame["request"]

            def get(self):
                return {"op": "choose", "view": {"request": self.request, "observations": {"current": None}}}

        with self.assertRaisesRegex(ValueError, "OBSERVATION_MISMATCH"):
            trial.investigate(self.data["cases"][0], 1, "blind", lambda _: self.fail("sent"), WrongWorker())

    def test_no_guess_after_missing_tool_or_bad_arguments(self):
        view = {"request": {}, "observations": {"history": None}}
        body = trial.payload(view)

        def answer(action, finish="tool_calls"):
            call = {"type": "function", "function": {"name": "select", "arguments": json.dumps({"action": action})}}
            return canonical({"choices": [{"index": 0, "finish_reason": finish,
                                           "message": {"role": "assistant", "tool_calls": [call]}}]})

        self.assertEqual(trial.selected(answer("hold"), body), "hold")
        with self.assertRaisesRegex(ValueError, "CALL_REQUIRED"):
            trial.selected(answer("confirm", "stop"), body)
        for action in ("history", "execute", "send", "active"):
            with self.assertRaises(ValueError):
                trial.selected(answer(action), body)

    def test_browser_file_needs_own_digest_and_exact_replay(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        for module in (session, inquiry_practice):
            self.enterContext(patch.object(module, "ROOT", root))
        out = root / ".local" / "result"
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(demo.main(["--out", str(out)]), 0)
            self.assertEqual(demo.main(["--out", str(out)]), 3)
            path = out / "runproof-feedback-trial.json"
            report = strict(path.read_bytes())
            self.assertEqual(demo.main(["--verify", str(path), digest(report)]), 0)
            self.assertEqual(demo.main(["--verify", str(path), "0" * 64]), 3)
            edited = out / "edited.json"
            report["rows"][0]["guided"]["steps"][-1]["action"] = "confirm"
            edited.write_bytes(canonical(report))
            self.assertEqual(demo.main(["--verify", str(edited), digest(report)]), 3)
