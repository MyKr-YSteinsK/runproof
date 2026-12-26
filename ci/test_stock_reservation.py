"""Check the stock reservation control pair and its counterexamples."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import stock_reservation as stock
from integrations.openjiuwen.inquiry.sources import canonical


class StockReservationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.expired, self.commit_trace = stock.simulate(True)
        self.rollback, self.rollback_trace = stock.simulate(False)

    def bundle(self, label, documents):
        folder = self.root / label
        folder.mkdir()
        pins = {}
        for name, data in documents.items():
            raw = canonical(data)
            (folder / name).write_bytes(raw)
            pins[name] = sha256(raw).hexdigest()
        index = canonical({"schema": stock.SCHEMA, "files": pins})
        (folder / "index.json").write_bytes(index)
        return folder, sha256(index).hexdigest()

    def review(self, documents):
        return stock.evaluate(*(documents[name] for name in stock.FILES))

    def test_same_inventory_bytes_have_distinct_transaction_histories(self):
        self.assertEqual((self.commit_trace, self.rollback_trace), ([20, 17, 20], [20, 20, 20]))
        self.assertEqual(canonical(self.expired["inventory.json"]), canonical(self.rollback["inventory.json"]))
        self.assertEqual(canonical(self.expired["request.json"]), canonical(self.rollback["request.json"]))
        for label, case, verdict, rows in (
            ("expired", self.expired, "RESERVED_THEN_EXPIRED", [1, 2]),
            ("rolled-back", self.rollback, "NO_COMMITTED_RESERVATION", [1]),
        ):
            with self.subTest(label=label):
                result = stock.verify(*self.bundle(label, case))
                self.assertEqual((result["status"], result["history_rows"]), (verdict, rows))
                self.assertEqual(result["snapshot_available"], 20)
                self.assertFalse(result["writes_authorized"])

    def test_missing_registered_history_keeps_request_on_hold(self):
        folder, pin = self.bundle("received set", self.expired)
        raw = (folder / "history.json").read_bytes()
        (folder / "history.json").rename(self.root / "held history.json")
        returned = stock.verify(folder, pin)
        self.assertEqual(returned["reason"], "MISSING_ORIGINALS")
        self.assertEqual(returned["missing"], [{"file": "history.json", "sha256": sha256(raw).hexdigest()}])
        self.assertEqual(returned["status"], "NEEDS_REVIEW")
        (self.root / "held history.json").rename(folder / "history.json")
        self.assertEqual(stock.verify(folder, pin)["status"], "RESERVED_THEN_EXPIRED")

    def test_same_target_and_counts_cannot_substitute_another_history(self):
        folder, pin = self.bundle("mixed set", self.expired)
        (folder / "history.json").write_bytes(canonical(self.rollback["history.json"]))
        returned = stock.verify(folder, pin)
        self.assertEqual((returned["status"], returned["reason"], returned["file"]), ("REJECTED", "WRONG_FILE", "history.json"))

    def test_wrong_index_is_rejected_before_opening_any_original(self):
        folder, correct = self.bundle("registered", self.expired)
        wrong = "0" * 64
        self.assertNotEqual(correct, wrong)
        with patch.object(stock, "pinned", wraps=stock.pinned) as read:
            self.assertEqual(stock.verify(folder, wrong)["status"], "REJECTED")
        read.assert_called_once_with(folder / "index.json", wrong)

    def test_empty_history_does_not_establish_rollback(self):
        self.expired["history.json"]["events"].clear()
        returned = self.review(self.expired)
        self.assertEqual((returned["status"], returned["reason"]), ("NEEDS_REVIEW", "ORIGINAL_OUTCOME_MISSING"))

    def test_missing_expiry_and_expiry_only_both_require_review(self):
        history = self.expired["history.json"]
        reserve, expiry = history["events"]
        for events, problem in (([reserve], "EXPIRY_UNCONFIRMED"), ([expiry], "CONFLICTING_HISTORY")):
            with self.subTest(events=events):
                history["events"] = events
                returned = self.review(self.expired)
                self.assertEqual((returned["status"], returned["reason"]), ("NEEDS_REVIEW", problem))

    def test_receipt_binding_checks_warehouse_sku_request_and_quantity(self):
        for key, value in (("warehouse", "DEMO-EAST"), ("sku", "SKU-2"), ("request_id", "REQ-OTHER"), ("units", 4)):
            with self.subTest(key=key):
                copy = deepcopy(self.expired)
                copy["history.json"]["events"][1][key] = value
                returned = self.review(copy)
                self.assertEqual((returned["status"], returned["reason"], returned["history_rows"]),
                                 ("NEEDS_REVIEW", "HISTORY_REQUEST_MISMATCH", [2]))

    def test_release_has_to_name_the_reservation_and_follow_its_deadline(self):
        for edit, reason in (({"reservation_id": "HOLD-OTHER"}, "WRONG_RESERVATION_IN_RELEASE"),
                             ({"tick": 30}, "EXPIRY_TIMING_MISMATCH"), ({"tick": 55}, "HISTORY_TIME_MISMATCH")):
            with self.subTest(edit=edit):
                copy = deepcopy(self.expired)
                copy["history.json"]["events"][1].update(edit)
                returned = self.review(copy)
                self.assertEqual((returned["status"], returned["reason"]), ("NEEDS_REVIEW", reason))

    def test_later_match_does_not_clear_an_earlier_rollback_or_extra_release(self):
        events = self.expired["history.json"]["events"]
        reserve, expire = events
        duplicate = expire | {"tick": 41}
        rollback = self.rollback["history.json"]["events"][0]
        for stack in ([reserve, expire, duplicate], [rollback, reserve | {"tick": 11}, expire]):
            with self.subTest(actions=[r["action"] for r in stack]):
                self.expired["history.json"]["events"] = stack
                returned = self.review(self.expired)
                self.assertEqual((returned["status"], returned["reason"]), ("NEEDS_REVIEW", "CONFLICTING_HISTORY"))

    def test_inventory_and_history_cover_same_target_and_observation(self):
        for edit, reason in (({"observed_at": 60}, "READBACK_WINDOW_MISMATCH"),
                             ({"warehouse": "OTHER"}, "WRONG_INVENTORY_TARGET"),
                             ({"available": 17}, "UNEXPECTED_AVAILABLE_STOCK")):
            with self.subTest(edit=edit):
                copy = deepcopy(self.expired)
                copy["inventory.json"].update(edit)
                returned = self.review(copy)
                self.assertEqual((returned["status"], returned["reason"]), ("NEEDS_REVIEW", reason))

    def test_zero_exit_with_summary_preserves_independently_recomputed_json(self):
        folder, pin = self.bundle("received", self.expired)
        args = ["verify", "--folder", str(folder), "--expect-index-sha256", pin]
        for locale in ("zh-CN", "en-US"):
            with self.subTest(locale=locale), redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as human:
                self.assertEqual(stock.main(args + ["--summary", locale]), 0)
                self.assertEqual(json.loads(output.getvalue()), stock.verify(folder, pin))
                self.assertIn("20 → 20", human.getvalue())
                self.assertIn("#1 / #2", human.getvalue())
        with patch.object(stock, "verify") as check, redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as rejected:
            stock.main(args + ["--expect-index-sha256", "0" * 64])
        self.assertEqual(rejected.exception.code, 2)
        check.assert_not_called()
