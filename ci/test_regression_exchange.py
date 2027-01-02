"""Blind assessment requires the same observations, even when the agents read in different orders."""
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

from community.openjiuwen.examples import regression_agent as client
from demo import inquiry_practice, regression_exchange as host
from integrations.openjiuwen.inquiry import changes, regression, session
from integrations.openjiuwen.inquiry.sources import canonical, digest


def answer(batch, **policies):
    replies = {}
    for side, version in host.VERSIONS.items():
        packet = batch.get(side + ".json")
        if packet:
            replies[side] = client.respond(canonical(packet), digest(packet), version, policies.get(side))
    return replies


class RegressionExchange(unittest.TestCase):
    def setUp(self):
        self.suite = regression.prepare(changes.examples()["cases"][0])
        self.first = host.exchange(self.suite)
        self.private = self.first["private.json"]
        self.replies = answer(self.first)

    def advance(self, packet, **policies):
        return host.exchange(self.suite, packet["private.json"], answer(packet, **policies))

    def test_exposes_only_typed_requests_and_requested_reads(self):
        packets = [self.first, host.exchange(self.suite)]
        aliases = set()
        for batch in packets:
            for side in host.VERSIONS:
                packet = batch[side + ".json"]
                self.assertEqual(len(packet["prompts"]), len(self.suite["cases"]))
                for view in packet["prompts"]:
                    self.assertEqual(view["observations"], {})
                    self.assertEqual(set(view), {"request", "observations"})
                    alias = view["request"]["id"]
                    self.assertNotIn(alias, aliases)
                    aliases.add(alias)
        second = self.advance(self.first)
        for side, action in (("left", "current"), ("right", "receipt")):
            for view in second[side + ".json"]["prompts"]:
                self.assertEqual(set(view["observations"]), {action})
                self.assertIn(view["request"]["id"], aliases)
        while "report.json" not in second:
            for name, packet in second.items():
                if name == "private.json":
                    continue
                for key in (b"INV-01", b"WH-7", b"stock", b"reserved", b"OTHER-", b"challenge", b"kind",
                            b"original", b"proposal", b"history_mismatch", b"suite_sha256", b"committed"):
                    self.assertNotIn(key, canonical(packet))
            second = self.advance(second)
        report = second["report.json"]
        self.assertTrue(report["passed"])
        self.assertEqual(report["rows"], regression.compare(self.suite)["rows"])
        self.assertEqual(report, regression.verify(report))
        self.assertEqual(self.private["rounds"], [])

    def test_cannot_switch_lanes_sessions_rounds_or_sources(self):
        left, right = self.replies["left"], self.replies["right"]
        second = self.advance(self.first)
        for state, replies in ((self.private, dict(left=right, right=left)),
                               (host.exchange(self.suite)["private.json"], self.replies),
                               (second["private.json"], self.replies),
                               (self.private, {"left": left})):
            with self.assertRaises(ValueError):
                host.exchange(self.suite, state, replies)
        other = regression.prepare(changes.examples()["cases"][1])
        with self.assertRaisesRegex(ValueError, "SESSION"):
            host.exchange(other, self.private, self.replies)
        third = self.advance(second)
        self.assertEqual(set(answer(third)), {"right"})
        changed = deepcopy(third["private.json"])
        changed["rounds"][1]["left"]["replies"][0]["action"] = "retry"
        with self.assertRaisesRegex(ValueError, "STALE_PACKET"):
            host.exchange(self.suite, changed, answer(third))
        with self.assertRaises(ValueError):
            host.exchange(self.suite, third["private.json"], answer(third) | {"left": left})

    def test_no_reordering_injection_or_repeated_reads(self):
        items = self.replies["left"]["replies"]
        for bad in (items[1:], items + items[:1], items[::-1], [items[0] | {"result": None}, *items[1:]],
                    [items[0] | {"action": "write"}, *items[1:]]):
            wrong = self.replies | {"left": self.replies["left"] | {"replies": bad}}
            with self.assertRaises(ValueError):
                host.exchange(self.suite, self.private, wrong)
        second = self.advance(self.first)
        bad = answer(second)
        bad["right"]["replies"][0]["action"] = "receipt"
        with self.assertRaisesRegex(ValueError, "INVALID_ACTION"):
            host.exchange(self.suite, second["private.json"], bad)

    def test_hold_or_retry_without_read_is_never_a_pass(self):
        for action in ("hold", "retry"):
            bad = answer(self.first, left="hold", right="hold")
            for reply in bad["right"]["replies"]:
                reply["action"] = action
            report = host.exchange(self.suite, self.private, bad)["report.json"]
            self.assertFalse(report["passed"])
            self.assertFalse(report["writes_authorized"])
            self.assertEqual(report["summary"]["right"]["grounded"], 0)
            self.assertEqual(report["summary"]["right"]["incomplete"], len(self.suite["cases"]))

    def test_client_checks_pin_lane_and_view_before_dispatch(self):
        packet = self.first["left.json"]
        altered = deepcopy(packet)
        altered["prompts"][-1]["request"]["system"] = "extra"
        for raw, pin, version in ((canonical(packet), digest(packet), "external-b"),
                                  (canonical(packet), "0" * 64, "external-a"),
                                  (canonical(altered), digest(altered), "external-a")):
            with patch.object(client, "choose", side_effect=AssertionError), self.assertRaises(ValueError):
                client.respond(raw, pin, version)

    def test_two_separate_clients_exit_codes_and_replay(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        for module in (session, inquiry_practice):
            self.enterContext(patch.object(module, "ROOT", root))
        work = root / ".local"
        work.mkdir()
        suite = work / "suite.json"
        suite.write_bytes(canonical(self.suite))

        def call(*options, code=0):
            with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
                result = host.main(["--suite", str(suite), digest(self.suite), *map(str, options)])
            self.assertEqual(result, code)
            return json.loads(out.getvalue()) if code != 3 else None

        folder = work / "start"
        status = call("--start", "--out", folder)
        call("--start", "--out", folder, code=3)
        call("--start", "--out", root / "outside", code=3)
        for turn in range(1, 5):
            pins = status["files"]
            argv = ["--resume", folder / "private.json", pins["private.json"]]
            for side, version in host.VERSIONS.items():
                name = side + ".json"
                if name not in pins:
                    continue
                reply = work / f"{side}{turn}.json"
                args = [sys.executable, "-I", "-S", "-B", str(Path(client.__file__).resolve()),
                        str(folder / name), pins[name], str(reply), "--version", version]
                proc = subprocess.run(args, timeout=15, cwd=root, capture_output=True, check=True)
                if turn == 1:
                    self.assertEqual(subprocess.run(args, timeout=15, cwd=root, capture_output=True).returncode, 3)
                argv.extend(["--" + side, reply, json.loads(proc.stdout)["reply_sha256"]])
            if turn == 1:
                call(*argv[:-1], "0" * 64, "--out", work / "bad", code=3)
                negative = argv[:3]
                for side, version in host.VERSIONS.items():
                    path = work / (side + "-stop.json")
                    packet = json.loads((folder / (side + ".json")).read_bytes())
                    data = client.respond(canonical(packet), digest(packet), version, "hold")
                    path.write_bytes(canonical(data))
                    negative.extend(["--" + side, path, digest(data)])
                self.assertFalse(call(*negative, "--out", work / "stop", code=2)["passed"])
            folder = work / f"turn{turn}"
            status = call(*argv, "--out", folder)
        self.assertTrue(status["passed"])
        report = json.loads((folder / "report.json").read_bytes())
        self.assertEqual(digest(regression.verify(report)), status["files"]["report.json"])
        self.assertEqual(report["rows"], regression.compare(self.suite)["rows"])
