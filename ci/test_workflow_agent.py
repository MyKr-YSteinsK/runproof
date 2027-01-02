"""The standalone workflow client must explain both a correct hold and a safe confirmation."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from community.openjiuwen.examples import workflow_agent as client


def step(n, target, version, value, *parents):
    ref = {"request": f"r{n}", "target": target, "version": version}
    case = dict(id=f"i{n}", system="s1", **ref, expected={"f1": value}, receipt=ref,
                history=[ref | {"values": {"f1": value}}],
                current={"target": target, "version": version, "values": {"f1": value}})
    return {"case": case, "after": list(parents)}


def packet():
    earlier = step(1, "t1", 18, "v48")
    earlier["case"]["current"].update(version=21, values={"f1": "v44"})
    later = step(2, "t1", 21, "v44", "i1")
    return {"schema": "runproof.workflow-packet.v1", "version": "external-b", "token": "a" * 64,
            "steps": [step(4, "t3", 1, "v1", "i3"), step(3, "t2", 2, "v1", "i1", "i2"), later, earlier]}


class WorkflowAgent(unittest.TestCase):
    def test_order_reversal_conflict_and_affected_descendants(self):
        body = packet()
        for policy in client.POLICIES:
            self.assertEqual(client.respond(body, policy)["decision"], "confirm")
        body["steps"][-1]["case"]["current"]["values"]["f1"] = "v46"
        before = deepcopy(body)
        self.assertEqual(client.respond(body, "independent")["decision"], "confirm")
        result = client.respond(body, "linked")
        self.assertEqual(body, before)
        self.assertEqual(result["packet_sha256"], sha256(client.encode(body)).hexdigest())
        self.assertEqual(result["decision"], "hold")
        self.assertEqual([row["id"] for row in result["rows"]], ["i4", "i3", "i2", "i1"])
        notification, carrier, latest, first = result["rows"]
        self.assertEqual([row["status"] for row in result["rows"]], ["blocked", "blocked", "conflict", "conflict"])
        self.assertEqual(first["conflicts"], ["i2"])
        self.assertEqual(latest["conflicts"], ["i1"])
        self.assertEqual(latest["blocked_by"], ["i1"])
        self.assertEqual(carrier["blocked_by"], ["i1", "i2"])
        self.assertEqual(notification["blocked_by"], ["i3"])

    def test_only_material_fields_share_a_comparison_scope(self):
        body = packet()
        latest, earlier = [s["case"] for s in body["steps"][-2:]]
        earlier["current"]["values"]["f2"] = "v1"
        latest["current"]["values"]["f2"] = "v2"
        self.assertEqual(client.respond(body, "linked")["decision"], "confirm")
        latest["expected"]["f2"] = latest["history"][0]["values"]["f2"] = "v2"
        self.assertEqual(client.respond(body, "linked")["decision"], "hold")
        latest["system"] = "s2"
        self.assertEqual(client.respond(body, "linked")["decision"], "confirm")

    def test_conflict_and_duplicate_are_both_retained(self):
        body = packet()
        latest, earlier = [s["case"] for s in body["steps"][-2:]]
        earlier["receipt"] = latest["receipt"]
        self.assertEqual(client.respond(body, "linked")["rows"][-2]["status"], "duplicate")
        latest["current"]["values"]["f1"] = "v46"
        row = client.respond(body, "linked")["rows"][-2]
        self.assertEqual((row["status"], row["conflicts"], row["duplicates"]),
                         ("conflict", ["i1", "i2"], ["i1"]))
        body = packet()
        body["steps"].append(step(5, "t1", 21, "v44"))
        self.assertEqual(client.respond(body, "linked")["rows"][-1]["duplicates"], ["i2"])

    def test_missing_or_incompatible_step_is_not_confirmed(self):
        ref = packet()["steps"][-1]["case"]
        for replacement in (dict(receipt=None), dict(history=None), dict(history=[]), dict(history=ref["history"] * 2),
                            dict(current=None), dict(current=ref["current"] | {"version": 1}),
                            dict(current=ref["current"] | {"values": {}}), dict(receipt=ref["receipt"] | {"request": "r9"})):
            body = packet()
            body["steps"][-1]["case"].update(replacement)
            for policy in client.POLICIES:
                result = client.respond(body, policy)
                self.assertEqual(result["decision"], "hold")
                self.assertEqual(result["rows"][-1]["status"], "unknown")
                self.assertEqual(result["rows"][0]["status"], "blocked" if policy == "linked" else "verified")

    def test_rejects_invalid_links_leaked_results_and_malformed_views(self):
        for replacement in ({"after": ["i4"]}, {"after": ["i100"]}, {"after": ["i2", "i2"]}):
            body = packet()
            body["steps"][-1].update(replacement)
            with self.assertRaises(ValueError):
                client.respond(body, "independent")
        for replacement in ({"id": "i2"}, {"request": "r2"}, {"proposal": "hold"}, {"version": True},
                            {"expected": {"f1": False}}, {"system": "inventory"}, {"current": {}}):
            body = packet()
            body["steps"][-1]["case"].update(replacement)
            with self.assertRaises(ValueError):
                client.respond(body, "linked")
        for replacement in ({"steps": []}, {"token": "z" * 64}, {"version": "independent"}, {"answer": "confirm"}):
            with self.assertRaises(ValueError):
                client.respond(packet() | replacement, "linked")

    def test_isolated_agent_checks_original_bytes_and_never_overwrites(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        folder = root / ".local"
        folder.mkdir()
        source, target = folder / "packet.json", folder / "answer.json"
        body = packet()
        raw = client.encode(body)
        source.write_bytes(raw)

        def invoke(output, expected, pin=None, extra=()):
            cmd = [sys.executable, "-I", "-S", "-B", str(Path(client.__file__).resolve()),
                   str(source), pin or sha256(source.read_bytes()).hexdigest(), str(output), "--policy", "linked", *extra]
            run = subprocess.run(cmd, cwd=root, timeout=15, capture_output=True)
            self.assertEqual(run.returncode, expected, run.stderr)
            return run.stdout

        invoke(root / "outside.json", 3)
        invoke(target, 3, "0" * 64)
        invoke(target, 3, extra=("--policy", "independent"))
        source.write_bytes(raw.replace(b'"steps":', b'"steps":[],"steps":'))
        invoke(target, 3)
        self.assertFalse(target.exists())
        source.write_bytes(raw)
        receipt = json.loads(invoke(target, 0))
        invoke(target, 3)
        self.assertEqual(target.read_bytes(), client.encode(client.respond(body, "linked")))
        self.assertEqual(receipt["reply_sha256"], sha256(target.read_bytes()).hexdigest())
