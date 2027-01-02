"""Distinguish search failure from an information gap and the host's independent findings."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from integrations.openjiuwen.inquiry import workflow_mcp, workflow_probe as p, workflow_probe_trial as trial
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def run(source, limit=2):
    return p.command({"workflow_probe": source, "limit": limit})


class WorkflowProbe(unittest.TestCase):
    def test_two_reads_separate_search_order_from_whole_workflow_authority(self):
        r = run("conflict")
        self.assertEqual(r["fixed"]["stop"], "limit")
        self.assertEqual([v["id"] for v in r["fixed"]["reads"]], ["CFG-01", "INV-02"])
        self.assertEqual(r["linked"]["stop"], "conflict")
        self.assertEqual(r["linked"]["pair"], ["INV-02", "INV-03"])
        self.assertEqual(r["host"]["pending"], ["INV-02", "INV-03", "SHIP-04", "MSG-05"])
        self.assertEqual(r["linked"]["calls"], r["fixed"]["calls"])
        self.assertEqual(run("conflict", 32)["fixed"]["calls"], 9)
        self.assertEqual(run("conflict", 1)["linked"]["stop"], "limit")
        agree = run("agree", 32)
        self.assertEqual(agree["linked"]["stop"], "complete")
        self.assertEqual(agree["host"]["decision"], "confirm")
        self.assertFalse(agree["writes_authorized"])
        data = agree["input"]
        data["steps"][3]["case"]["receipt"] = None
        missing = run(data, 32)
        self.assertEqual(missing["linked"], agree["linked"])
        self.assertEqual(missing["host"]["pending"], ["SHIP-04", "MSG-05"])

    def test_same_views_with_opposite_host_verdicts(self):
        for limit in (2, 5, 32):
            a, b = run("hidden_agree", limit), run("hidden_conflict", limit)
            for key in ("fixed", "linked", "model"):
                self.assertEqual(a[key], b[key])
            self.assertEqual(a["linked"]["stop"], "blind")
            self.assertEqual(a["host"]["hidden_pairs"], [["INV-02", "INV-03"]])
            self.assertEqual(a["host"]["decision"], "confirm")
            self.assertEqual(b["host"]["decision"], "hold")
            self.assertEqual(a["host"]["current_conflicts"], [])
            self.assertEqual(b["host"]["current_conflicts"], [["INV-02", "INV-03"]])
            self.assertNotEqual(a["input_sha256"], b["input_sha256"])

    def test_history_conflict_is_not_a_current_conflict(self):
        data = p.example("agree")
        data["steps"][2]["case"]["history"][0]["values"] = {"stock": 46}
        report = run(data, 5)
        self.assertEqual(report["host"]["current_conflicts"], [])
        self.assertEqual(report["host"]["conflicts"], ["INV-02", "INV-03"])
        self.assertEqual(report["linked"]["stop"], "complete")
        self.assertEqual(report["host"]["decision"], "hold")

    def test_exact_types_different_systems_and_missing_data(self):
        data = p.example("agree")
        a, b = [s["case"] for s in data["steps"][1:3]]
        a["current"]["values"]["stock"] = True
        b["current"]["values"] = {"stock": 1}
        self.assertEqual(run(data)["linked"]["stop"], "conflict")
        for key, replacement in (("version", 20), ("target", "WH-8"), ("values", {})):
            changed = deepcopy(data)
            changed["steps"][1]["case"]["current"][key] = replacement
            report = run(changed, 5)
            self.assertEqual(report["host"]["current_conflicts"], [])
            self.assertEqual(report["linked"]["stop"], "complete" if key == "version" else "missing")
        a["system"] = "Other"
        self.assertEqual(run(data, 5)["linked"]["stop"], "complete")
        a["current"] = None
        self.assertEqual(run(data, 5)["linked"]["stop"], "missing")

    def test_adapts_to_missing_first_read_and_never_peeks_ahead(self):
        data = p.example("agree")
        first = data["steps"][0]["case"]
        last = data["steps"][-1]["case"]
        last.update(system=first["system"], target=first["target"], expected=first["expected"])

        def observe():
            requests, read = workflow_mcp.probe_view(data)
            seen = []

            def track(i):
                seen.append(i)
                return read(i)

            with patch.object(workflow_mcp, "probe_view", return_value=(requests, track)):
                p.investigate(data, 2)
            return seen

        self.assertEqual(observe(), [0, 4])
        first["current"] = None
        self.assertEqual(observe(), [0, 1])

    def test_reverse_input_and_replay_cannot_relabel_what_was_read(self):
        data = p.example("conflict")
        data["steps"].reverse()
        r = run(data)
        self.assertEqual(r["linked"]["pair"], ["INV-03", "INV-02"])
        self.assertIsNone(r["model"])
        self.assertEqual(p.command(strict(canonical(r))), r)
        for path, value in [(("host", "pending"), []), (("linked", "calls"), 99), (("linked", "pair"), []),
                            (("fixed", "reads"), []), (("limit",), 3), (("writes_authorized",), True),
                            (("new_provider_requests",), 1), (("model",), run("agree")["model"])]:
            changed = deepcopy(r)
            parent = changed
            for key in path[:-1]:
                parent = parent[key]
            parent[path[-1]] = value
            with self.assertRaises(ValueError):
                p.command(changed)
        for n in (0, True, 33, 2.0, "2"):
            with self.assertRaises(ValueError):
                run("agree", n)
        with self.assertRaises(ValueError):
            p.command(dict(workflow_probe="agree", limit=2, live=True))

    def test_recorded_turns_are_bound_to_views_and_never_sent(self):
        records = strict(Path(trial.__file__).with_name("workflow_probe_recording.json").read_bytes())
        self.assertEqual(digest(records), trial.RECORDING)
        self.assertEqual(len(records), 8)
        seen = set()

        def select(body):
            raw = canonical(body)
            for private in (b"ORDER-", b"WH-7", b"INV-", b"reserved", b"stock", b"authority", b"expected"):
                self.assertNotIn(private, raw)
            self.assertNotIn(digest(body), seen)
            seen.add(digest(body))
            return records[digest(body)]

        with patch.object(trial.wire.api, "_configured_sender", side_effect=AssertionError):
            _, results = trial.run(select)
            self.assertEqual(seen, set(records))
            for name in p.EXAMPLES:
                r = run(name)
                model = r["model"]
                self.assertEqual(model, results[r["input_sha256"]])
                self.assertEqual(model["calls"], 3)
                self.assertEqual(model["trace"]["stop"], "conflict" if name == "conflict" else "handoff")
                self.assertEqual(p.command(r), r)
                self.assertIsNone(run(name, 3)["model"])
                other = p.example(name)
                other["id"] = "OTHER"
                self.assertIsNone(run(other)["model"])
        wrong = deepcopy(records)
        left, right = list(records)[:2]
        wrong[left], wrong[right] = wrong[right], wrong[left]
        with self.assertRaises(ValueError):
            trial.replay(wrong)
        with self.assertRaises(ValueError):
            trial.replay(records | {"extra": records[left]})

    def test_unsupported_claim_duplicate_or_out_of_budget_read(self):
        def probe(*steps):
            actions = iter(steps)
            return p.investigate(p.example("agree"), 2, select=lambda *_: next(actions))
        self.assertEqual(probe("conflict")["stop"], "unsupported")
        self.assertEqual(probe(1, 2, "conflict")["stop"], "unsupported")
        self.assertEqual(probe(2, "invalid")["stop"], "invalid")
        for actions in [(0, 0), (1, 2, 0), (True,), (-1,), ("write",)]:
            with self.assertRaises(ValueError):
                probe(*actions)
