"""Exercise full, local handoffs made from synthetic save attempts."""

from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ci.test_config_center_save_evidence import ROLLBACK_KIND, observations, write_json
from integrations.config_center.save_evidence import inspect_save
from integrations.config_center.save_handoff import handoff_text, verified_handoff
from integrations.jiuwenswarm import prepare_config_save
from integrations.openjiuwen import batch_handoff, batch_report, investigate_series, review_batch


SAVE = "inspect_config_save"
DONE = "CONFIRMED_COMMITTED"
BACK = "CONFIRMED_ROLLED_BACK"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def reading(status, intent="a", **fields):
    return {"entry_sha256": "b" * 64, "evidence": {
        "status": status, "next": "REVIEW_SAVED_EVIDENCE" if status in {DONE, BACK} else "MANUAL_REVIEW_NO_REPLAY",
        "intentSha256": intent * 64, "handoffVerification": "VERIFIED_ANCHORED", **fields}}


def trace(*entries):
    return investigate_series.trace_case(SAVE, "original", list(entries))


class SeriesTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        for module in (review_batch, batch_handoff, prepare_config_save):
            self.enterContext(patch.object(module, "ROOT", self.root))
        self.local = self.root / ".local"
        self.local.mkdir()

    def entry(self, outcome, request="original"):
        intent, saved = observations()
        intent["operation"]["number"] = saved["operation"]["number"] = request
        rolled = saved | dict(receipt=None, originalHistory=None, current=intent["before"],
                              historyCount=0, namespaceRevision=0,
                              rollback=dict(kind=ROLLBACK_KIND, httpStatus=500, serverLogSha256="d" * 64))
        snapshot = {DONE: saved, BACK: rolled, None: None}[outcome]
        inputs = Path(self.enterContext(TemporaryDirectory(dir=self.local)))
        path = inputs / "snapshot.json" if snapshot else None
        snapshot_pin = write_json(path, snapshot) if path else None
        original = inputs / "intent.json"
        note = verified_handoff(inspect_save(intent, snapshot), 1, write_json(original, intent), snapshot_pin)
        handoff = inputs / "handoff.txt"
        handoff.write_text(handoff_text(note), encoding="ascii")
        prepared = prepare_config_save.prepare(handoff, original, path, digest(handoff), scope="tests", save_entry=True)
        entry = Path(prepared["cwd"]) / "entry.json"
        return entry, digest(entry)

    def handoff(self, name, *entries):
        directory = self.local / name
        report = self.local / (name + ".json")
        review = review_batch.summarize(review_batch.inspect_selections(review_batch.read_selections(entries)))
        report.write_bytes(batch_report.report_bytes(entries, review))
        result = batch_handoff.create(directory, report, digest(report), entries)
        return ["--handoff", str(directory), result["handoff"]["index_sha256"]]

    def call(self, *args):
        out = StringIO()
        with redirect_stdout(out):
            code = investigate_series.main(args)
        return code, json.loads(out.getvalue())

    def test_nonadjacent_conflict_survives_unavailable_readback_and_reversed_order(self):
        first = self.handoff("first", self.entry(DONE))
        gap = self.handoff("second", self.entry(None))
        last = self.handoff("third", self.entry(BACK))
        for left, right in ((first, last), (last, first)):
            code, result = self.call(*left, *gap, *right)
            case, = result["cases"]
            self.assertEqual((code, result["pending"], case["verdict"]), (2, 1, "CONTRADICTORY_EVIDENCE"))
            self.assertEqual((case["manual_batches"], case["conflict_batches"]), ([2], [1, 3]))
            self.assertEqual((case["needed"], case["action"]), ("conflict", "MANUAL_REVIEW_NO_REPLAY"))
            self.assertEqual(result["handoffs"][0]["index_sha256"], left[-1])
            self.assertEqual(result["provider_requests"], 0)
        code, resolved = self.call(*gap, *last)
        self.assertEqual((code, resolved["cases"][0]["verdict"]), (0, "CONFIRMED_AFTER_REVIEW"))
        (Path(gap[1]) / "case-01" / "intent.json").write_bytes(b"changed")
        code, bad = self.call(*first, *gap, *last)
        self.assertEqual((code, bad["reason"]), (3, "BATCH_HANDOFF_FILE_DIGEST_MISMATCH"))
        self.assertNotIn("cases", bad)

    def test_omission_does_not_resolve_prior_hold_or_hide_reopened_case(self):
        first = self.handoff("first", self.entry(DONE), self.entry(None, "second-request"))
        gap = self.handoff("next", self.entry(None))
        last = self.handoff("last", self.entry(DONE, "third-request"))
        code, result = self.call(*first, *gap, *last)
        self.assertEqual((code, result["pending"], result["checked"]), (2, 2, 3))
        reopened, missing, new = result["cases"]
        self.assertEqual((reopened["verdict"], reopened["last_seen"], reopened["needed"]), ("REOPENED", 2, "readback"))
        self.assertEqual((missing["last_seen"], missing["batches"][1:]), (1, [None, None]))
        self.assertEqual((new["verdict"], new["requires_manual_review"]), (DONE, False))

    def test_different_or_missing_identity_never_joins_two_writes(self):
        changed = trace(reading(DONE), None, reading(BACK, "d"))
        self.assertEqual((changed["verdict"], changed["conflict_batches"]), ("ORIGINAL_IDENTITY_MISMATCH", []))
        unknown = trace(reading(DONE), reading(BACK, handoffVerification="UNVERIFIED"), reading(DONE))
        self.assertEqual((unknown["needed"], unknown["verdict"]), ("identity", "ORIGINAL_IDENTITY_UNAVAILABLE"))
        self.assertEqual(unknown["conflict_batches"], [])
        mixed = trace(reading(DONE), reading(DONE, "d"), reading(BACK))
        self.assertEqual((mixed["needed"], mixed["conflict_batches"]), ("identity", [1, 3]))

    def test_only_comparable_supplements_can_create_a_conflict(self):
        nested = reading("NEEDS_REVIEW", original=reading(DONE)["evidence"],
                         additional=reading(BACK)["evidence"], comparable=False)
        self.assertEqual(trace(reading(DONE), nested)["conflict_batches"], [])
        nested["evidence"]["comparable"] = True
        self.assertEqual(trace(nested, None, reading(DONE))["conflict_batches"], [1, 3])
        original = reading("NEEDS_REVIEW", reason="CONTRADICTORY_EVIDENCE")
        self.assertEqual(trace(None, original, reading(DONE))["conflict_batches"], [2])

    def test_size_and_duplicate_index_are_checked_before_reading_files(self):
        one = ["--handoff", "absent", "b" * 64]
        for args, expected in ((one, "SERIES_SIZE_OUT_OF_RANGE"), (one * 9, "SERIES_SIZE_OUT_OF_RANGE"),
                               (one + ["--handoff", "copy", "B" * 64], "SERIES_DUPLICATE_HANDOFF")):
            code, result = self.call(*args)
            self.assertEqual((code, result), (3, {"status": "REJECTED", "reason": expected}))

    def test_same_number_in_two_tools_is_not_the_same_incident(self):
        def batch(tool, entry):
            row = {"tool": tool, "request_id": "one", "evidence": entry["evidence"]}
            return {"cases": [row], "handoff": {}}, {"cases": [{"entry.json": "c" * 64}]}
        result = investigate_series.investigate([batch(SAVE, reading(DONE)),
                                                 batch("inspect_saved_request", reading("NEEDS_REVIEW"))])
        self.assertEqual((result["checked"], result["pending"]), (2, 1))
        self.assertEqual(result["cases"][0]["last_seen"], 1)
        self.assertEqual(result["cases"][1]["needed"], "identity")
