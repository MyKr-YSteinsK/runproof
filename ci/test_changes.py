"""Versioned business evidence can be checked independently from a viewer or an agent."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from io import StringIO
import json
from unittest import TestCase
from unittest.mock import patch

from community.openjiuwen.examples.booking_changes import export
from demo import inquiry_lab
from integrations.openjiuwen.inquiry import changes
from integrations.openjiuwen.inquiry.sources import digest


class BusinessChanges(TestCase):
    def test_timeout_after_booking_is_not_retried(self):
        body = export()
        result = changes.command(body)
        self.assertEqual([c["current"]["version"] for c in body["cases"]], [1, 2, 1])
        self.assertEqual([(r["committed"], r["current"], r["assessment"]) for r in result["rows"]],
                         [(True, "same", "supported"), (True, "different", "unnecessary_hold"),
                          (False, "same", "blocked")])
        self.assertFalse(result["writes_authorized"])
        self.assertEqual(changes.command(result), result)

    def test_only_selected_fields_determine_conflict(self):
        case = export()["cases"][0]
        case["history"][0]["values"]["note"] = "first read"
        case["current"]["values"]["note"] = "second read"
        self.assertTrue(changes.evaluate(case)["committed"])
        case["current"]["values"]["party"] = "Operations"
        row = changes.evaluate(case)
        self.assertEqual((row["reason"], row["current"], row["committed"]), ("CONFLICT", "unknown", False))
        case["current"]["version"] += 1
        row = changes.evaluate(case)
        self.assertEqual((row["changed"], row["committed"], row["assessment"]), (["party"], True, "blocked"))
        self.assertEqual(changes.evaluate(case | {"proposal": "confirm"})["assessment"], "supported")
        self.assertEqual(changes.evaluate(case | {"proposal": "retry"})["assessment"], "blocked")

    def test_blind_spots(self):
        case = changes.examples()["cases"][0]
        for change, reason in [
            ({"receipt": case["receipt"] | {"request": "other"}}, "RECEIPT_MISMATCH"),
            ({"history": [case["history"][0] | {"target": "other"}]}, "HISTORY_MISMATCH"),
            ({"history": case["history"] * 2}, "AMBIGUOUS_HISTORY"),
            ({"history": None}, "MISSING_HISTORY"),
            ({"current": None}, "NO_CURRENT"),
            ({"current": case["current"] | {"target": "other"}}, "WRONG_TARGET"),
            ({"current": case["current"] | {"version": 17}}, "STALE_CURRENT"),
            ({"current": case["current"] | {"values": {"stock": 48}}}, "MISSING_FIELDS"),
        ]:
            with self.subTest(reason=reason):
                row = changes.evaluate(case | change)
                self.assertEqual((row["reason"], row["committed"], row["assessment"]), (reason, False, "blocked"))
        case = changes.examples()["cases"][4]
        case["history"][0]["values"]["enabled"] = 1
        self.assertEqual(changes.evaluate(case)["reason"], "VALUE_MISMATCH")
        self.assertEqual(changes.evaluate(case)["current"], "unknown")

    def test_distinct_requests_and_strict_types(self):
        data = export()
        first = data["cases"][0]
        for change in ({"target": "a b"}, {"version": True}, {"version": 2**53}, {"expected": {}},
                       {"expected": {"q": 1.0}}, {"expected": {"__proto__": True}},
                       {"proposal": "send"}, {"approved": True}):
            with self.assertRaises(ValueError):
                changes.command(data | {"cases": [first | change]})
        for second in (first | {"id": "other"}, first | {"request": "other"}):
            with self.assertRaisesRegex(ValueError, "DUPLICATE_CASE"):
                changes.command(data | {"cases": [first, second]})
        with self.assertRaisesRegex(ValueError, "REPORT_SIZE"):
            large = {str(n): "货" * 160 for n in range(12)}
            changes.command(data | {"cases": [first | {"id": str(i), "request": str(i), "expected": large}
                                               for i in range(32)]})

    def test_original_is_required_to_detect_consistent_replacement(self):
        report = changes.command(export())
        for change in ({"rows": report["rows"][::-1]}, {"writes_authorized": 0}, {"input_sha256": "a"*64}):
            with self.assertRaisesRegex(ValueError, "REPORT_MISMATCH"):
                changes.command(report | change)
        original = deepcopy(report["input"])
        report["input"]["cases"][0]["proposal"] = "retry"
        with self.assertRaisesRegex(ValueError, "REPORT_MISMATCH"):
            changes.command(report)
        recomputed = changes.command(report["input"])
        with patch.object(inquiry_lab, "change_file", side_effect=[recomputed, original]), redirect_stderr(StringIO()) as err:
            self.assertEqual(inquiry_lab.main(["changes", "--file", "report", "pin", "--against", "src", "pin"]), 3)
            self.assertIn("SOURCE_MISMATCH", err.getvalue())
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(inquiry_lab.main(["changes", "--examples"]), 2)
            self.assertEqual(json.loads(out.getvalue())["report_sha256"], digest(changes.command(changes.examples())))
