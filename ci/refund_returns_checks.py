"""Reunite an anonymous helper's receipt with checked, local refund evidence."""
from copy import deepcopy
from unittest.mock import patch

from ci import refund_relay_checks as relay, test_timeout_experiment as sessions
from community.openjiuwen import refund_positions as positions
from community.openjiuwen.examples import review_positions as reader
from demo import refund_trial as trial, refund_versions as versions


def receipt(queue, mode="offline"):
    return reader.encode(reader.result(queue["positions_sha256"], queue, mode))


class ReturnChecks:
    def _with_queue(self, a="operator", b="bad"):
        report = self.compare_versions(a, b)
        report["queues"], _ = positions.build(report)
        return report, report["queues"][0]

    def test_returns_recognize_the_wrong_comparison_even_at_identical_positions(self):
        original, group = self._with_queue()
        late, other = self._with_queue("receipts", "bad")
        self.assertEqual(group["items"], other["items"])
        self.assertNotEqual(group["transcript_sha256"], other["transcript_sha256"])
        self.assertNotEqual(original["summary"]["later_retry"], late["summary"]["later_retry"])
        for report, wrong in ((original, other), (late, group)):
            self.assertRaisesRegex(ValueError, "UNMATCHED_RECEIPT", positions.receive, report, [receipt(wrong)])

    def test_returns_pin_bytes_pages_transcript_and_each_side_even_when_outer_digest_changes(self):
        report, group = self._with_queue()
        good = reader.result(group["positions_sha256"], group, "offline")
        for key, value in (("calls", 0), ("pages", True), ("status", "APPROVED"), ("writes_authorized", 0),
                           ("transcript_sha256", "d" * 64), ("package_sha256", "f" * 64),
                           ("items", good["items"][:-1]), ("transport", "invented"), ("extra", 1)):
            with self.subTest(key=key):
                raw = reader.encode({**good, key: value})
                self.assertRaisesRegex(ValueError, "UNMATCHED_RECEIPT", positions.receive, report, [raw])
        for key in ("unsupported_replies", "retry_replies"):
            bad = deepcopy(good)
            bad["items"][0][key] = [1]
            self.assertRaises(ValueError, positions.receive, report, [reader.encode(bad)])
        raw = reader.encode(good)
        for bad in [raw + b"\n\n", raw + b" ", b'{"calls":18,' + raw[1:], raw[:-1], b"\xff", b"a" * 65537]:
            self.assertRaises(ValueError, positions.receive, report, [bad])

    def test_returns_keep_two_proposals_per_route_without_double_counting_the_review(self):
        report, group = self._with_queue("bad", "bad")
        checked, _ = positions.receive(report, [receipt(group)])
        s = checked["summary"]
        self.assertEqual((s["flagged"], s["retry_routes"], s["retry_proposals"]), (16, 16, 32))
        self.assertEqual(s["other_review"] + s["flagged_review"], s["needs_review"])
        for finding in checked["findings"]:
            self.assertEqual(set(finding["retry_at"]), {"left", "right"})
            self.assertIsNone(finding["first_change"])
            self.assertFalse(finding["later_retry"])

    def test_returns_agreement_on_advice_keeps_unlisted_review_and_early_guesses(self):
        report, group = self._with_queue("operator", "receipts")
        checked, _ = positions.receive(report, [receipt(group)])
        self.assertEqual(checked["findings"], [])
        self.assertEqual(checked["state"], "RECEIVED")
        tasks = checked["follow_up"]
        self.assertEqual(len(tasks["unavailable"]), 16)
        self.assertEqual(sum(map(len, tasks.values())), report["summary"]["needs_review"])
        early, predicted = self._with_queue("early", "early")
        checked, _ = positions.receive(early, [receipt(predicted)])
        self.assertTrue(checked["follow_up"]["blocked"])
        self.assertEqual(checked["summary"]["retry_proposals"], 0)

    def test_returns_exact_previous_stdout_is_preserved_without_claiming_transport_identity(self):
        report, group = self._with_queue()
        for mode in reader.TRANSPORTS:
            for suffix in (b"", b"\r\n", b"\n"):
                raw = receipt(group, mode) + suffix
                checked, files = positions.receive(report, [raw])
                self.assertEqual(files, {"receipt-1.json": raw})
                self.assertFalse(checked["transport_verified"] or checked["issuer_verified"] or checked["writes_authorized"])
                self.assertEqual(checked["groups"][0]["receipt_sha256"], reader.pin(raw))
                self.assertEqual(checked["groups"][0]["declared_transport"], mode)
                self.assertEqual(checked["summary"]["later_retry"], 6)

    def test_returns_partial_is_never_empty_and_reordering_the_complete_pair_changes_nothing(self):
        report, _ = self._with_queue()
        # Separate the original two cells into two opaque sources to exercise per-source positions.
        report = deepcopy(report)
        label, = report["sources"]
        report["sources"]["second"] = report["sources"][label]
        for row in report["rows"][16:]:
            row["origin"] = {**row["origin"], "source": "second"}
        report["queues"], _ = positions.build(report)
        a, b = map(receipt, report["queues"])
        self.assertRaisesRegex(ValueError, "DUPLICATE_RECEIPT", positions.receive, report, [a, a])
        partial, kept = positions.receive(report, [b])
        self.assertEqual(partial["state"], "PARTIAL")
        self.assertEqual(partial["waiting"], report["queues"][0]["rows"])
        self.assertEqual(kept, {"receipt-2.json": b})
        self.assertNotIn("differences", partial["groups"][0])
        s = partial["summary"]
        self.assertEqual(s["flagged_review"] + s["other_review"] + s["pending_review"], s["needs_review"])
        self.assertEqual(positions.receive(report, [a, b]), positions.receive(report, [b, a]))

    def test_returns_incomplete_or_conflicting_versions_cannot_produce_receipts(self):
        report, group = self._with_queue()
        for state in ("WAITING", "CONFLICT", "NOT_ALL_PROPOSALS"):
            self.assertRaisesRegex(ValueError, "NO_COMPLETE_QUEUE", positions.receive,
                                   {**report, "state": state}, [receipt(group)])

    def test_returns_cli_wrong_positions_stop_before_replay_and_refuse_a_damaged_output(self):
        local, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        source, data, out = local / "pair", local / "returned.json", local / "review"
        base = ["--case", case, self.anchor]
        with patch.object(trial, "build", return_value=self.corpus()[0]):
            pair = relay.call(2, "compare-versions", *base, "--practice", "--full", "--out", source)
        args = ["review-positions", *base, "--versions", source, pair["versions_sha256"], "--out", out]
        data.write_bytes(b"{}")
        with patch.object(versions, "_assemble", side_effect=AssertionError("should reject before replay")):
            stopped = relay.call(3, *args, "--receipt", data, reader.pin(data.read_bytes()))
        self.assertEqual(stopped["reason"], "UNMATCHED_RECEIPT")
        self.assertFalse(out.exists())
        group = trial.read_json((source / "versions.json").read_bytes())["queues"][0]
        data.write_bytes(receipt(group))
        original = versions.io.write_new

        def change(path, raw):
            original(path, raw)
            if path == out / "index.html":
                path.write_bytes(b"changed")

        with (patch.object(trial, "build", return_value=self.corpus()[0]),
              patch.object(versions.io, "write_new", side_effect=change)):
            result = relay.call(3, *args, "--receipt", data, reader.pin(data.read_bytes()))
        self.assertEqual(result["reason"], "COMPARISON_CHANGED")
        self.assertEqual((out / "index.html").read_bytes(), b"changed")
        self.assertFalse((out / "review.json").exists())

        next_out = local / "next"

        def switch(path, raw):
            original(path, raw)
            if path == next_out / "index.html":
                data.write_bytes(b"{}")

        with (patch.object(trial, "build", return_value=self.corpus()[0]),
              patch.object(versions.io, "write_new", side_effect=switch)):
            result = relay.call(3, *args[:-1], next_out, "--receipt", data, reader.pin(data.read_bytes()))
        self.assertEqual(result["reason"], "WRONG_RECEIPT")
        self.assertTrue((next_out / "index.html").is_file())
        self.assertFalse((next_out / "review.json").exists())
