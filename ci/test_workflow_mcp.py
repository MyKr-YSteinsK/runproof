"""The MCP handling layer is offline-testable without importing the MCP SDK."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import incident
from integrations.openjiuwen.inquiry import workflow, workflow_comparison, workflow_mcp
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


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

    async def compare_views(self, data, order):
        tools = self.tools(data)
        ids = [row["request_id"] for row in (await tools["workflow_map"]())["steps"]]
        requests = [(await tools["workflow_request"](key))["intent"] for key in ids]
        observations = [(await tools["workflow_read"](ids[i], "current"))["observation"] for i in order]
        # Relabel random handles by first appearance, preserving equality across the trace.
        labels = {}

        def normalize(value):
            if isinstance(value, str) and re.fullmatch("[a-f0-9]{32}", value):
                return labels.setdefault(value, f"a{len(labels) + 1}")
            if isinstance(value, dict):
                return {normalize(k): normalize(v) for k, v in value.items()}
            return value

        intents, read = workflow_mcp.probe_view(data)
        actual = intents + [read(i) for i in order]
        self.assertEqual(actual, [normalize(row) for row in requests + observations])
        return actual

    async def test_replay_matches_mcp_with_missing_rows_exact_types_and_reordered_fields(self):
        first, second, third, last = [step["case"] for step in self.data["steps"]]
        first["expected"] = {"z": True, "a": 1}
        first["current"]["values"] = {"z": 1, "note": "invisible"}
        second["current"] = None
        third["current"]["target"] = "OTHER"
        last["current"] = {"target": last["target"], "version": last["version"] + 1, "values": last["expected"]}
        order = [2, 1, 0, 3, 0]
        view = await self.compare_views(self.data, order)
        self.assertEqual(view, await self.compare_views(strict(canonical(self.data)), order))
        self.assertNotIn("relative_version", view[4])
        self.assertIsNone(view[5])
        a, z = view[0]["values"]
        self.assertEqual(set(view[6]["values"]), {a, z})
        self.assertIsNone(view[6]["values"][a])
        self.assertNotEqual(view[0]["values"][z], view[6]["values"][z])
        self.assertEqual(view[7]["relative_version"], "later")
        self.assertEqual(view[6], view[8])

    async def test_hidden_cross_step_field_needs_host_even_after_all_current_reads(self):
        data = workflow_comparison.example("agree")
        previous, latest = [step["case"] for step in data["steps"][1:3]]
        latest["expected"]["reserved"] = 2
        latest["history"][0]["values"]["reserved"] = 2
        latest["current"]["values"]["reserved"] = 2
        previous["current"]["values"]["reserved"] = 2
        self.assertEqual(workflow.command(data)["status"], "verified")
        view = await self.compare_views(data, range(5))
        previous["current"]["values"]["reserved"] = 3
        self.assertEqual(workflow.command(data)["summary"]["conflict"], 2)
        self.assertEqual(view, await self.compare_views(data, range(5)))

    def test_replay_rejects_bad_indices_and_unobserved_rows_do_not_affect_aliases(self):
        touched = []

        class TrackedCase(dict):
            def __getitem__(self, key):
                if key == "current":
                    touched.append(self["id"])
                return super().__getitem__(key)

        for step in self.data["steps"]:
            step["case"] = TrackedCase(step["case"])
        self.data["steps"][0]["case"]["current"]["version"] += 1
        self.data["steps"][1]["case"]["current"]["version"] += 1
        touched.clear()
        intents, read = workflow_mcp.probe_view(self.data)
        for bad in (-1, len(intents), True, 1.0, "1", None, []):
            with self.assertRaisesRegex(ValueError, "UNKNOWN_STEP"):
                read(bad)
        self.assertEqual(touched, [])
        observed = read(1)
        self.assertEqual(touched, ["INV-02"])
        self.data["steps"][0]["case"]["current"] = None
        again, reread = workflow_mcp.probe_view(self.data)
        self.assertEqual(intents, again)
        self.assertEqual(observed, reread(1))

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
