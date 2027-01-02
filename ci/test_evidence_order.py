import unittest
from unittest.mock import patch

from demo import evidence_order as order, native_review, order_cases
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


class OrderTests(unittest.TestCase):
    def test_same_saves_and_live_turns_replay_offline(self):
        with patch.object(order.wire.api, "_configured_sender", side_effect=AssertionError):
            result = order.command({"order": True})
            self.assertEqual(result, order.command({"order": True}))
        rows = result["rows"]
        self.assertEqual(len(rows), 16)
        for name, reads, wrong in (("current", 30, 0), ("receipt", 29, 0), ("adaptive", 26, 0), ("deepseek", 28, 1)):
            routes = [row["routes"][name] for row in rows]
            self.assertTrue(all(0 <= len(r["reads"]) <= 3 for r in routes))
            self.assertEqual(sum(len(r["reads"]) for r in routes), reads)
            self.assertEqual(sum(r["wrong"] for r in routes), wrong)
            self.assertEqual(sum(r["requests"] for r in routes), 44 if name == "deepseek" else 0)
        rollback = rows[6]
        self.assertTrue(rollback["routes"]["deepseek"]["premature"])
        self.assertEqual(rollback["routes"]["adaptive"]["decision"], "rolled_back")
        self.assertEqual(rollback["routes"]["deepseek"]["decision"], "hold")
        self.assertNotIn(b"settingsSha256", canonical(result))
        for bad in ({"order": 1}, {"order": True, "entries": []}, {"order": True, "live": True}):
            with self.assertRaises(ValueError):
                order.command(bad)

    def test_originals_reproduce_each_verdict_only_for_the_pinned_case(self):
        for row in order.command({"order": True})["rows"]:
            request = dict(order="originals", id=row["id"], source_sha256=row["source_sha256"])
            files = order.command(request)
            self.assertEqual(digest([strict(files[k].encode()) for k in ("intent", "readback")]), row["source_sha256"])
            result = native_review.command({"native": "config", "files": files})
            self.assertEqual(result["reviews"][0]["decision"], row["expected"])
            for foreign in (row["id"] % 16 + 1, True, -1, 17):
                with self.assertRaises(ValueError):
                    order.command(request | {"id": foreign})

    def test_reversing_priors_changes_cost_not_truth(self):
        cases = order_cases.cases()
        original = order.compare(cases, [])
        for case in cases:
            p = case["prior"]
            p["current"], p["receipt"] = p["receipt"], p["current"]
        other = order.compare(cases, [])
        for a, b in zip(original["rows"], other["rows"], strict=True):
            first, second = a["routes"]["adaptive"], b["routes"]["adaptive"]
            self.assertNotEqual(first["reads"][0], second["reads"][0])
            self.assertEqual(first["decision"], second["decision"])
            self.assertNotIn("deepseek", b["routes"])
        self.assertEqual(sum(len(r["routes"]["adaptive"]["reads"]) for r in other["rows"]), 33)

    def test_unsupported_proposal_stays_blocked(self):
        case = order_cases.cases()[2]
        for proposal in ("confirmed", "retry"):
            report = order.run(case, lambda _: proposal)
            result = order.score(report, case["expected"])
            self.assertTrue(result["blocked"])
            self.assertFalse(report["writes_authorized"])
            self.assertEqual(result["decision"], "hold")

    def test_cannot_move_turns_or_change_costs(self):
        cases = order_cases.cases()
        for damage in ("move", "action", "fee", "repeat", "extra", "prior", "snapshot"):
            with self.subTest(damage=damage), self.assertRaises(ValueError):
                entries = strict(order.RECORDING.read_bytes())
                entry = entries[0]
                steps = entry["turns"]
                if damage == "move":
                    steps[0] = entries[1]["turns"][0]
                elif damage == "action":
                    steps[0]["action"] = "receipt"
                elif damage == "fee":
                    steps[0]["meter"]["peak_nano_cny"] += 1
                elif damage == "repeat":
                    steps[1]["meter"]["response_id_sha256"] = steps[0]["meter"]["response_id_sha256"]
                elif damage == "extra":
                    steps.append(steps[-1])
                elif damage == "prior":
                    cases = order_cases.cases()
                    cases[0]["prior"]["n"] += 1
                else:
                    cases = order_cases.cases()
                    cases[0]["snapshot"]["historyCount"] += 1
                order.compare(cases, [entry])
        with patch.object(order, "RECORDING_SHA256", "0" * 64), self.assertRaises(ValueError):
            order.command({"order": True})

    def test_local_plan_binds_both_originals_without_model_or_mutation(self):
        originals = native_review.command({"native_example": "config"})
        request = {"native": "config", "files": originals}
        before = native_review.command(request)
        prior = {"n": 100, "current": 2, "receipt": 30}
        body = {"order": request, "review_sha256": digest(before), "prior": prior}
        with patch.object(order, "replay", side_effect=AssertionError):
            result = order.command(body)
            self.assertEqual(result["first"], "receipt")
            self.assertEqual([r["receipt"] for r in result["rows"]],
                             [["receipt"], ["receipt", "current", "history"]])
            self.assertEqual(order.command(body | {"prior": prior | {"current": 30}})["first"], "current")
        self.assertEqual(native_review.command(request), before)
        for invalid in (-1, True, 101, 1.5, "1"):
            with self.assertRaises(ValueError):
                order.command(body | {"prior": prior | {"current": invalid}})
        with self.assertRaises(ValueError):
            order.command(body | {"order": request | {"native": "acgn"}})
        originals["readback"] += "\n"
        with self.assertRaisesRegex(ValueError, "REPORT_MISMATCH"):
            order.command(body)
