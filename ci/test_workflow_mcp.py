"""The MCP handling layer is offline-testable without importing the MCP SDK."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import incident
from integrations.openjiuwen.inquiry import workflow, workflow_mcp
from integrations.openjiuwen.inquiry.sources import canonical, digest


class WorkflowMCP(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(incident, "ROOT", self.root))
        self.local = self.root / ".local"
        self.local.mkdir()
        self.path = self.local / "order.json"
        self.data = workflow.examples()

    def tools(self, body):
        self.path.write_bytes(canonical(body))
        registered = workflow_mcp.bind(self.path, digest(body))
        self.assertEqual({f.__name__: args for f, args in registered}, {
            "workflow_map": set(), "workflow_request": {"request_id"},
            "workflow_read": {"request_id", "source_id"}})
        return {f.__name__: f for f, args in registered}

    async def test_only_explicit_reads_reveal_material_within_session(self):
        tools = self.tools(workflow.command(self.data))
        graph = await tools["workflow_map"]()
        self.assertEqual(set(graph), {"steps"})
        ids = [s["request_id"] for s in graph["steps"]]
        self.assertEqual(len(set(ids)), 4)
        for i, step in enumerate(graph["steps"]):
            self.assertEqual(step, {"request_id": ids[i], "after": [ids[i-1]] if i else []})
        key = ids[2]
        intent = await tools["workflow_request"](key)
        self.assertEqual(set(intent), {"request_id", "intent"})
        self.assertEqual(set(intent["intent"]), {"request", "target", "version", "values"})
        read = tools["workflow_read"]
        current = await read(key, "current")
        self.assertEqual(set(current), {"request_id", "source_id", "observation"})
        self.assertEqual(set(current["observation"]), {"target", "version", "values", "relative_version"})
        self.assertEqual(current["observation"]["values"], intent["intent"]["values"])
        self.assertEqual(current["observation"]["relative_version"], "same")
        self.assertEqual(await read(key, "receipt"), {"request_id": key, "source_id": "receipt", "observation": None})
        history = await read(key, "history")
        self.assertEqual(history["observation"]["row"]["request"], intent["intent"]["request"])
        self.assertEqual(await read(key, "current"), current)
        visible = canonical([graph, intent, current, history])
        for private in ("ORDER-431", "SHIP-03", "REQ-", "PARCEL", "accepted", "ConfigCenter",
                        "proposal", "recommendation", "hold", "retry", "reason", "assessment",
                        "blocked_by", "status", "true", "receipt", "sha256"):
            self.assertNotIn(private.encode(), visible)

    async def test_equality_preserves_types_but_not_numbers_or_extra_fields(self):
        case = self.data["steps"][0]["case"]
        case.update(expected={"private_field": True}, version=823)
        case["current"].update(version=827, values={"private_field": 1, "note": "private_text"})
        case["receipt"]["request"] = "wrong_request"
        case["history"] *= 2
        tools = self.tools(self.data)
        key = (await tools["workflow_map"]())["steps"][0]["request_id"]
        intent = (await tools["workflow_request"](key))["intent"]
        read = tools["workflow_read"]
        current = (await read(key, "current"))["observation"]
        receipt = (await read(key, "receipt"))["observation"]
        self.assertEqual(current["relative_version"], "later")
        self.assertEqual(receipt["relative_version"], "earlier")
        self.assertNotEqual(receipt["request"], intent["request"])
        self.assertEqual(receipt["target"], intent["target"])
        self.assertNotEqual(current["version"], intent["version"])
        self.assertRegex(intent["version"], "^[a-f0-9]{32}$")
        self.assertEqual(list(current["values"]), list(intent["values"]))
        self.assertNotEqual(current["values"], intent["values"])
        for label in [*current["values"], *current["values"].values(), *intent["values"].values()]:
            self.assertRegex(label, "^[a-f0-9]{32}$")
        self.assertEqual((await read(key, "history"))["observation"], {"count": 2, "row": None})
        self.assertNotIn(b"private_", canonical([intent, current, receipt]))

    async def test_shared_target_compares_across_steps_without_revealing_same_named_other_system(self):
        a = self.data["steps"][0]["case"]
        for step in self.data["steps"][1:]:
            case = step["case"]
            case.update(target=a["target"], expected=a["expected"], version=a["version"])
        self.data["steps"][1]["case"]["system"] = a["system"]
        tools = self.tools(self.data)
        graph = await tools["workflow_map"]()
        first, second, other, _ = [(await tools["workflow_request"](s["request_id"]))["intent"]
                                   for s in graph["steps"]]
        self.assertNotEqual(first["request"], second["request"])
        for field in ("target", "version", "values"):
            self.assertEqual(first[field], second[field])
            self.assertNotEqual(first[field], other[field])

    async def test_pinned_snapshot_cannot_follow_file_replacements_or_reuse_old_handles(self):
        tools = self.tools(self.data)
        key = (await tools["workflow_map"]())["steps"][0]["request_id"]
        self.data["steps"][0]["case"]["receipt"] = None
        replacement = self.tools(self.data)
        self.assertIsNotNone((await tools["workflow_read"](key, "receipt"))["observation"])
        with self.assertRaisesRegex(ValueError, "UNKNOWN_STEP"):
            await replacement["workflow_request"](key)
        for source in ("proposal", "../another", "receipt.json", "retry", "current ", 0, None):
            with self.assertRaisesRegex(ValueError, "UNKNOWN_READ"):
                await tools["workflow_read"](key, source)
        for bad in ("CFG-01", "../another", 1, None, {}):
            with self.assertRaisesRegex(ValueError, "UNKNOWN_STEP"):
                await tools["workflow_read"](bad, "current")
        with self.assertRaises(TypeError):
            await tools["workflow_read"](key, "current", path="another.json")
        self.assertEqual(list(self.local.iterdir()), [self.path])
        self.assertEqual(self.path.read_bytes(), canonical(self.data))

    def test_only_an_absolute_pinned_local_workflow_binds(self):
        outside = self.root / "order.json"
        outside.write_bytes(canonical(self.data))
        self.path.write_bytes(canonical(self.data))
        for path, pin in [(outside, digest(self.data)), ("order.json", digest(self.data)),
                          (self.path, "0" * 64), (self.path, "INVALID")]:
            with self.assertRaises(ValueError):
                workflow_mcp.bind(path, pin)
        with self.assertRaisesRegex(ValueError, "WORKFLOW_SCHEMA"):
            self.tools({"schema": "runproof.changes.v1", "cases": []})
        with self.assertRaisesRegex(ValueError, "REPORT_MISMATCH"):
            self.tools(workflow.command(self.data) | {"status": "verified"})
