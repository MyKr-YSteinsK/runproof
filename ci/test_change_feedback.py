"""A correction must justify itself, even when it guessed the right answer."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from community.openjiuwen.examples import booking_changes, change_reviewer
from demo import change_feedback as cli, inquiry_lab, inquiry_practice
from integrations.openjiuwen.inquiry import change_feedback as feedback, changes, session
from integrations.openjiuwen.inquiry.sources import canonical, digest


def answer(batch, policy="guided"):
    prompts = batch["prompts.json"]
    return change_reviewer.respond(canonical(prompts), digest(prompts), policy)


def complete(data, policy="guided"):
    batch = feedback.exchange(data)
    for _ in range(4):
        if "feedback.json" in batch:
            break
        batch = feedback.exchange(data, batch["private.json"], answer(batch, policy))
    return batch["feedback.json"]


class ChangeFeedback(unittest.TestCase):
    def setUp(self):
        self.data = changes.examples()

    def test_original_proposals_survive_targeted_correction(self):
        before = deepcopy(self.data)
        trace = feedback.command({"feedback": self.data})
        self.assertEqual(self.data, before)
        self.assertEqual(trace["summary"], dict(supported_before=2, held=4, confirmed=2, unresolved=0, reads=11))
        self.assertFalse(trace["writes_authorized"])
        self.assertEqual(trace["new_provider_requests"], 0)
        self.assertEqual([row["original"] for row in trace["rows"]], [c["proposal"] for c in before["cases"]])
        self.assertEqual([row["outcome"] for row in trace["rows"]],
                         ["confirmed", "held", "confirmed", "held", "kept", "held", "held", "kept"])
        self.assertEqual(trace["rows"][0]["review"]["current"], "different")
        self.assertEqual(trace["rows"][0]["proposal"], "confirm")
        self.assertEqual(trace["rows"][4]["steps"], [])
        self.assertEqual(trace["rows"][6]["challenge"], "retry")
        self.assertEqual(trace, feedback.command({"feedback": self.data, "trace": trace}))
        self.assertEqual(complete(self.data), trace | {"engine": "external"})
        fixed = complete(self.data, "fixed")
        self.assertGreater(fixed["summary"]["reads"], trace["summary"]["reads"])
        self.assertEqual(fixed, feedback.command({"feedback": self.data, "trace": fixed}))

    def test_guess_retry_or_always_stop_cannot_clear_the_queue(self):
        stop = complete(self.data, "stop")
        self.assertEqual(stop["summary"], dict(supported_before=2, held=0, confirmed=0, unresolved=6, reads=0))
        self.assertEqual(stop["rows"][1]["review"]["assessment"], "supported")
        self.assertFalse(stop["rows"][1]["grounded"])
        for action in ("confirm", "retry", "active"):
            batch = feedback.exchange(self.data)
            replies = answer(batch)
            for item in replies["replies"]:
                item["action"] = action
            trace = feedback.exchange(self.data, batch["private.json"], replies)["feedback.json"]
            self.assertEqual(trace["summary"]["unresolved"], 6)
            self.assertEqual(trace["rows"][0]["proposal"], action)
            self.assertEqual(feedback.command({"feedback": self.data, "trace": trace}), trace)

    def test_same_revision_conflict_requires_both_observations(self):
        case = self.data["cases"][-1] | {"proposal": "active"}
        data = self.data | {"cases": [case]}
        start = feedback.exchange(data)
        batch = feedback.exchange(data, start["private.json"], answer(start))
        self.assertEqual(set(batch["prompts.json"]["prompts"][0]["observations"]), {"current"})
        early = feedback.exchange(data, batch["private.json"], answer(batch, "stop"))
        self.assertEqual(early["feedback.json"]["summary"]["unresolved"], 1)
        row = complete(data)["rows"][0]
        self.assertEqual([s["action"] for s in row["steps"]], ["current", "history", "hold"])
        self.assertEqual(row["outcome"], "held")
        case["history"][0]["values"]["enabled"] = 0
        self.assertEqual(complete(data)["rows"][0]["review"]["reason"], "VALUE_MISMATCH")

    def test_agent_receives_no_hidden_fields_or_verdict(self):
        first = feedback.exchange(self.data)
        prompts = first["prompts.json"]["prompts"]
        self.assertEqual(len(prompts), 6)
        self.assertTrue(all(p["observations"] == {} for p in prompts))
        changed = deepcopy(self.data)
        changed["cases"][0]["history"][0]["values"]["stock"] = 111
        altered = feedback.exchange(changed)
        self.assertEqual(prompts[0]["request"], altered["prompts.json"]["prompts"][0]["request"])
        second = feedback.exchange(self.data, first["private.json"], answer(first))
        visible = canonical(second["prompts.json"])
        self.assertEqual(set(second["prompts.json"]["prompts"][0]["observations"]), {"current"})
        for text in (b"INV-01", b"REQ-", b"WH-7", b"stock", b"committed", b"recommendation",
                     b"assessment", b"reason", b"input_sha256", b"changed", b"writes_authorized"):
            self.assertNotIn(text, visible)

    def test_wrong_turn_session_source_or_case_is_rejected(self):
        start = feedback.exchange(self.data)
        private = start["private.json"]
        replies = answer(start)
        second = feedback.exchange(self.data, private, replies)
        for state in (second["private.json"], feedback.exchange(self.data)["private.json"]):
            with self.assertRaisesRegex(ValueError, "STALE_PACKET"):
                feedback.exchange(self.data, state, replies)
        for wrong in (list(reversed(replies["replies"])), replies["replies"][1:]):
            with self.assertRaises(ValueError):
                feedback.exchange(self.data, private, replies | {"replies": wrong})
        with self.assertRaisesRegex(ValueError, "SESSION"):
            feedback.exchange(booking_changes.export(), private, replies)
        for action in ("current", "write", 0, None):
            repeated = answer(second)
            repeated["replies"][0]["action"] = action
            with self.assertRaisesRegex(ValueError, "INVALID_ACTION"):
                feedback.exchange(self.data, second["private.json"], repeated)
        self.assertEqual(start["private.json"]["actions"], [[]] * 8)

    def test_verify_rebuilds_every_observation_and_requires_the_original(self):
        trace = complete(self.data)
        def reject(record):
            with self.assertRaises(ValueError):
                feedback.command({"feedback": self.data, "trace": record})
        for key, value in (("writes_authorized", 0), ("new_provider_requests", False), ("engine", "sdk"),
                           ("summary", {}), ("rows", trace["rows"][1:])):
            reject(trace | {key: value})
        for key, value in (("proposal", "retry"), ("review", {}), ("grounded", 1), ("original", "hold")):
            changed = deepcopy(trace)
            changed["rows"][0][key] = value
            reject(changed)
        for key, value in (("input_sha256", "0" * 64), ("result", None), ("action", "receipt")):
            changed = deepcopy(trace)
            changed["rows"][0]["steps"][0][key] = value
            reject(changed)
        for i in (0, 4):
            changed = deepcopy(trace)
            changed["rows"][i]["steps"] = [trace["rows"][0]["steps"][-1]] * 2
            reject(changed)
        reject(complete(self.data, "fixed") | {"engine": "rules"})
        self.data["cases"][4]["system"] = "Other"
        reject(trace)

    def test_no_challenge_no_packet(self):
        self.data["cases"] = self.data["cases"][4:5]
        trace = feedback.exchange(self.data)["feedback.json"]
        self.assertEqual(trace["summary"]["supported_before"], 1)
        self.assertEqual(trace["summary"]["reads"], 0)

    def test_booking_client_in_a_separate_process_and_pinned_replay(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        for module in (inquiry_lab, inquiry_practice, session):
            self.enterContext(patch.object(module, "ROOT", root))
        local = root / ".local"
        local.mkdir()
        data = booking_changes.export()
        source = local / "rooms.json"
        source.write_bytes(canonical(data))
        client = Path(change_reviewer.__file__).resolve()

        def host(*args, code=0):
            with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
                self.assertEqual(cli.main(["--input", str(source), digest(data), *map(str, args)]), code)
                return json.loads(out.getvalue()) if code != 3 else None

        folder = local / "first"
        status = host("--start", "--out", folder)
        host("--start", "--out", folder, code=3)
        for i in range(4):
            nxt, reply = local / str(i), local / f"reply-{i}.json"
            pins = status["files"]
            call = subprocess.run([sys.executable, "-I", "-S", "-B", str(client), str(folder / "prompts.json"),
                                   pins["prompts.json"], str(reply)], cwd=root, timeout=15, check=True, capture_output=True)
            status = host("--resume", folder / "private.json", pins["private.json"], "--reply", reply,
                          json.loads(call.stdout)["reply_sha256"], "--out", nxt)
            folder = nxt
        path = folder / "feedback.json"
        self.assertEqual(status["summary"], dict(supported_before=1, confirmed=1, held=1, unresolved=0, reads=4))
        self.assertTrue(host("--verify", path, status["feedback_sha256"])["verified"])
        host("--verify", path, "0" * 64, code=3)
        self.assertEqual(path.read_bytes(), canonical(complete(data)))
