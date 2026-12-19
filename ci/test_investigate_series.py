"""Exercise full, local handoffs made from synthetic save attempts."""

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ci.test_config_center_save_evidence import ROLLBACK_KIND, observations, write_json
from integrations.config_center.save_evidence import inspect_save
from integrations.config_center.save_handoff import handoff_text, verified_handoff
from integrations.jiuwenswarm import prepare_config_save
from integrations.openjiuwen import batch_handoff, batch_report, compare_saved_batches, investigate_series, request_history, review_batch
from integrations.openjiuwen.manual_receipt import receipt_bytes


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
        for module in (review_batch, batch_handoff, prepare_config_save, investigate_series):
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

    def test_repacking_old_snapshot_does_not_count_as_distinct_evidence(self):
        first = self.handoff("saved", self.entry(DONE))
        gap = self.handoff("lost", self.entry(None))
        repacked = self.handoff("resent", self.entry(DONE))
        self.assertNotEqual(first[2], repacked[2])
        code, result = self.call(*first, *gap, *repacked)
        case, = result["cases"]
        self.assertEqual((code, case["needed"], case["verdict"]), (2, "distinct", "REUSED_EVIDENCE"))
        self.assertEqual((case["repeated_proofs"], case["receipt"]), ([[1, 3]], "SERIES_REVIEW"))
        code, ordinary = self.call(*first, *repacked)
        self.assertEqual((code, ordinary["cases"][0]["repeated_proofs"]), (0, [[1, 2]]))

    def test_repeated_supplement_and_distinct_confirmation_follow_original_pins(self):
        first = reading(DONE, snapshotSha256="1" * 64)
        gap = reading("NEEDS_REVIEW")
        reuse = reading(DONE, original=gap["evidence"], additional=first["evidence"], comparable=True)
        fresh = reading(DONE, snapshotSha256="2" * 64)
        self.assertEqual(trace(first, gap, None, reuse)["verdict"], "REUSED_EVIDENCE")
        self.assertEqual(trace(first, gap, reuse, fresh, reuse)["verdict"], "CONFIRMED_AFTER_REVIEW")
        self.assertEqual(trace(first, gap, reuse, reading(BACK))["verdict"], "CONTRADICTORY_EVIDENCE")
        self.assertEqual(trace(first, gap, reuse, gap)["verdict"], "REOPENED")

    def test_reference_proof_binds_both_investigation_and_original_witness(self):
        pair = {"entry_sha256": "a" * 64, "evidence": {
            "status": "SAVED_EFFECTS_CONFIRMED", "next": "REVIEW_SAVED_EVIDENCE", "session_id": "2" * 32,
            "source_sha256": "1" * 64, "investigation": {"status": "VERIFIED_ANCHORED", "sha256": "a" * 64},
            "witness": {"sha256": "b" * 64}}}
        gap = pair | {"evidence": pair["evidence"] | {"status": "NEEDS_REVIEW", "witness": {}}}
        fresh = pair | {"evidence": pair["evidence"] | {"witness": {"sha256": "c" * 64}}}
        for last, expected in ((pair, "REUSED_EVIDENCE"), (fresh, "CONFIRMED_AFTER_REVIEW")):
            result = investigate_series.trace_case("inspect_saved_request", "one", [pair, gap, last])
            self.assertEqual(result["verdict"], expected)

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

    def receipt(self, handoff, name, *requests):
        path = self.local / (name + ".json")
        review = batch_handoff.verify(*handoff[1:])
        path.write_bytes(receipt_bytes(review, [(SAVE, request) for request in requests]))
        return ["--receipt", str(path), digest(path)]

    def test_overlapping_receipts_count_a_request_once_and_preserve_omitted_holds(self):
        held = self.handoff("held", self.entry(None), self.entry(None, "two"))
        next_batch = self.handoff("next", self.entry(DONE, "other"))
        one = self.receipt(held, "one", "original")
        both = self.receipt(held, "both", "original", "two")
        code, combined = self.call(*held, *next_batch, *one, *both)
        self.assertEqual(code, 2)
        self.assertEqual(self.call(*held, *next_batch, *both, *one, *one), (code, combined))
        self.assertEqual((len(combined["receipts"]), combined["pending"], combined["queue"]["RECORDED"]), (2, 2, 2))
        first, second, other = combined["cases"]
        self.assertEqual((len(first["records"]), len(second["records"]), other["receipt"]), (2, 1, "NOT_PENDING"))
        self.assertEqual(self.call(*held, *next_batch, *one)[1]["queue"]["UNLISTED"], 1)
        self.assertEqual(self.call(*held, *next_batch)[1]["queue"]["UNCHECKED"], 2)

    def test_earlier_receipt_does_not_cover_reopened_or_new_cross_batch_hold(self):
        original = self.handoff("lost", self.entry(None))
        proof = self.handoff("proof", self.entry(DONE))
        reopened = self.handoff("again", self.entry(None))
        conflict = self.handoff("opposite", self.entry(BACK))
        first = self.receipt(original, "early", "original")
        latest = self.receipt(reopened, "later", "original")
        code, resolved = self.call(*original, *proof, *first)
        self.assertEqual((code, resolved["cases"][0]["receipt"]), (0, "NOT_PENDING"))
        code, case = self.call(*original, *proof, *reopened, *first)
        self.assertEqual((code, case["cases"][0]["receipt"]), (2, "UNCHECKED"))
        self.assertEqual(self.call(*original, *proof, *reopened, *first, *latest)[1]["queue"]["RECORDED"], 1)
        code, disputed = self.call(*proof, *conflict, *original, *first)
        self.assertEqual((code, disputed["queue"]["SERIES_REVIEW"]), (2, 1))

    def test_invalid_or_foreign_receipt_rejects_the_entire_selection(self):
        early = self.handoff("held", self.entry(None))
        later = self.handoff("corrected", self.entry(DONE))
        unrelated = self.handoff("other", self.entry(None, "two"))
        one = self.receipt(early, "one", "original")
        wrong = self.receipt(unrelated, "wrong", "two")
        for extra, reason in ((wrong, "MANUAL_RECEIPT_MISMATCH"),
                              ([*wrong[:2], one[2]], "BATCH_REPORT_DIGEST_MISMATCH"),
                              (one * 32, "SERIES_TOO_MANY_RECEIPTS")):
            code, result = self.call(*early, *later, *one, *extra)
            self.assertEqual((code, result), (3, {"status": "REJECTED", "reason": reason}))

    def test_single_request_dossier_is_minimal_and_keeps_other_holds_after_move(self):
        first = self.handoff("first", self.entry(None, "-one"), self.entry(None, "other-private"))
        last = self.handoff("last", self.entry(DONE, "-one"))
        receipt = self.receipt(first, "receipt", "-one", "other-private")
        key = ["--investigate-key", SAVE + ":-one"]
        out = self.local / "single.json"
        code, result = self.call(*first, *last, *receipt, *key, "--save-dossier", str(out))
        self.assertEqual((code, result["scope"], result["checked"], result["pending"]), (2, "ONE", 2, 1))
        self.assertEqual(result["dossier"], {"status": "SAVED", "sha256": digest(out)})
        self.assertEqual((len(result["cases"]), result["cases"][0]["action"]), (1, "REVIEW_SAVED_EVIDENCE"))
        self.assertNotIn(b"other-private", out.read_bytes())
        self.assertNotIn(self.root.name.encode(), out.read_bytes())
        moved = copytree(first[1], self.local / "moved")
        verify = ["--verify-dossier", str(out), "--dossier-sha256", digest(out).upper()]
        code, checked = self.call(first[0], str(moved), first[2], *last, *receipt, *key, *verify)
        self.assertEqual((code, checked["dossier"]["status"]), (2, "VERIFIED_BY_RECOMPUTATION"))
        for subset in (first + last + key, first + last + receipt, last + first + receipt + key):
            code, rejected = self.call(*subset, *verify)
            self.assertEqual((code, rejected["reason"]), (3, "SERIES_DOSSIER_RESULT_MISMATCH"))
        self.assertEqual(self.call(*first, *last, "--investigate-key", "inspect_saved_request:-one"),
                         (3, {"status": "REJECTED", "reason": "REQUEST_NOT_IN_SERIES"}))

    def test_full_series_retains_original_index_order_and_single_scope_hides_manifests(self):
        first = self.handoff("first", self.entry(None), self.entry(DONE, "other"))
        last = self.handoff("last", self.entry(None, "other"), self.entry(DONE))
        path = Path(last[1]) / "index.json"
        path.write_bytes(b"  " + path.read_bytes())
        last[2] = digest(path)
        code, all_rows = self.call(*first, *last)
        self.assertEqual(code, 2)
        raw = all_rows["handoffs"][1]["index_json"]
        self.assertEqual(raw.encode(), path.read_bytes())
        self.assertEqual(json.loads(raw)["cases"][0]["entry.json"], all_rows["cases"][1]["batches"][1]["entry_sha256"])
        _, scoped = self.call(*first, *last, "--investigate-key", SAVE + ":original")
        self.assertTrue(all("index_json" not in h for h in scoped["handoffs"]))
        self.assertEqual(scoped["handoffs"][1]["index_sha256"], last[2])

    def test_rehashed_edit_omission_and_bad_pin_cannot_verify_a_dossier(self):
        first = self.handoff("first", self.entry(DONE))
        missing = self.handoff("gap", self.entry(None))
        last = self.handoff("last", self.entry(BACK))
        out = self.local / "full.json"
        args = first + missing + last
        code, result = self.call(*args, "--save-dossier", str(out))
        self.assertEqual((code, result["scope"]), (2, "ALL"))
        verify = ["--verify-dossier", str(out), "--dossier-sha256"]
        self.assertEqual(self.call(*missing, *last, *verify, digest(out))[0], 3)
        self.assertEqual(self.call(*args, *verify, "0" * 64)[1]["reason"], "BATCH_REPORT_DIGEST_MISMATCH")
        edited = json.loads(out.read_bytes())["series"]
        edited["cases"][0]["action"] = "REVIEW_SAVED_EVIDENCE"
        out.write_bytes(investigate_series.dossier_bytes(edited))
        self.assertEqual(self.call(*args, *verify, digest(out))[1]["reason"], "SERIES_DOSSIER_RESULT_MISMATCH")
        with patch.object(investigate_series, "MAX_DOSSIER_BYTES", 100):
            self.assertEqual(self.call(*args, *verify, digest(out))[1]["reason"], "BATCH_REPORT_TOO_LARGE")

    def test_new_dossier_rejects_overwrite_handoff_and_outside_output(self):
        first = self.handoff("first", self.entry(DONE))
        second = self.handoff("last", self.entry(DONE))
        existing = self.local / "already.json"
        existing.write_bytes(b"retain")
        for path, reason in ((existing, "BATCH_REPORT_OUTPUT_EXISTS"),
                             (Path(second[1]) / "new.json", "SERIES_OUTPUT_OVERLAPS_HANDOFF"),
                             (self.root / "outside.json", "BATCH_REPORT_OUTPUT_SCOPE")):
            result = self.call(*first, *second, "--save-dossier", str(path))
            self.assertEqual(result, (3, {"status": "REJECTED", "reason": reason}))
            if path != existing:
                self.assertFalse(path.exists())
        self.assertEqual(existing.read_bytes(), b"retain")

    def test_series_engine_cannot_replace_an_outcome_or_hide_a_hold(self):
        first = self.handoff("first", self.entry(DONE), self.entry(None, "other"))
        latest = self.handoff("latest", self.entry(DONE))
        output = self.local / "selected.json"
        args = first + latest + ["--investigate-key", SAVE + ":original", "--engine", "pydantic-ai",
                                 "--save-dossier", str(output)]
        self.enterContext(patch.object(request_history, "version", return_value="offline"))
        for behavior in (lambda fn: {}, lambda fn: fn() | {"pending": 0}, lambda fn: (fn(), fn())[0]):
            with patch.object(request_history, "call_fixed_tool", side_effect=lambda name, fn, args, prompt: behavior(fn)):
                code, result = self.call(*args)
            self.assertEqual(code, 3)
            self.assertTrue(result["reason"].startswith("HISTORY_TOOL_"))
            self.assertFalse(output.exists())
        with patch.object(request_history, "call_fixed_tool", side_effect=lambda name, fn, args, prompt: fn()):
            code, checked = self.call(*args)
        self.assertEqual((code, checked["pending"], checked["engine"]["tool_calls"]), (2, 1, 1))
        self.assertNotIn("engine", json.loads(output.read_bytes())["series"])

    def test_bad_dossier_or_overlapping_audit_stops_before_agent_invocation(self):
        first = self.handoff("first", self.entry(DONE))
        second = self.handoff("last", self.entry(BACK))
        fake = self.local / "bad.json"
        fake.write_bytes(b"{}")
        args = first + second + ["--engine", "openjiuwen", "--audit-dir"]
        audit = self.local / "audit"
        with patch.object(request_history, "run_readonly_workflow") as run:
            self.assertEqual(self.call(*args, str(Path(first[1]) / "nested"))[1]["reason"], "SERIES_OUTPUT_OVERLAPS_HANDOFF")
            self.assertEqual(self.call(*args, str(audit), "--save-dossier", str(audit / "report.json"))[1]["reason"],
                             "SERIES_OVERLAPPING_OUTPUTS")
            self.assertEqual(self.call(*args, str(audit), "--verify-dossier", str(fake), "--dossier-sha256",
                                       digest(fake))[1]["reason"], "SERIES_DOSSIER_RESULT_MISMATCH")
            run.assert_not_called()
        self.assertFalse(audit.exists())

    def test_summary_identifies_both_conflicting_batches_and_full_queue(self):
        inputs = self.handoff("first", self.entry(DONE)) + self.handoff("gap", self.entry(None))
        inputs += self.handoff("last", self.entry(BACK), self.entry(None, "other"))
        for locale, phrases in (("zh-CN", ("第 1 批", "第 3 批", "冲突", "2 笔待人工", "不要重发")),
                                ("en-US", ("Batch 1", "Batch 3", "Conflict", "2 pending", "Do not replay"))):
            text = StringIO()
            with redirect_stderr(text):
                code, result = self.call(*inputs, "--summary", locale, "--investigate-key", SAVE + ":original")
            self.assertEqual((code, result["pending"], len(result["cases"])), (2, 2, 1))
            self.assertTrue(all(p in text.getvalue() for p in phrases))
            self.assertNotIn("other", text.getvalue())

    def test_self_contained_kit_recomputes_after_removing_every_original_directory(self):
        first = self.handoff("held", self.entry(None), self.entry(None, "other-private"))
        later = self.handoff("confirmed", self.entry(DONE))
        receipt = self.receipt(first, "received", "original", "other-private")
        kit = self.local / "all.json"
        code, written = self.call(*first, *later, *receipt, "--save-kit", str(kit))
        self.assertEqual((code, written.pop("kit")), (2, {"status": "SAVED", "sha256": digest(kit)}))
        independent = Path(self.enterContext(TemporaryDirectory())).resolve()
        moved = independent / "received kit.json"
        moved.write_bytes(kit.read_bytes())
        # Only the received file exists under this new verifier root.
        with (patch.object(investigate_series, "ROOT", independent), patch.object(batch_handoff, "ROOT", independent),
              patch.object(review_batch, "ROOT", independent)):
            args = ["--kit", str(moved), digest(moved).upper()]
            status, verified = self.call(*args)
            self.assertEqual((status, verified.pop("kit")["status"]), (2, "VERIFIED_BY_RECOMPUTATION"))
            self.assertEqual(written, verified)
            self.assertFalse(list((independent / ".local").iterdir()))
            out = independent / ".local" / "selected.json"
            code, selected = self.call(*args, "--investigate-key", SAVE + ":original", "--save-dossier", str(out))
            self.assertEqual((code, selected["pending"], selected["scope"]), (2, 1, "ONE"))
            self.assertNotIn(b"other-private", out.read_bytes())
            self.assertNotIn(b"index_json", out.read_bytes())
            self.assertEqual(list((independent / ".local").iterdir()), [out])

    def test_kit_rejects_rehashed_changes_and_removes_partial_extraction(self):
        first = self.handoff("first", self.entry(DONE))
        later = self.handoff("second", self.entry(BACK))
        kit = self.local / "kit.json"
        self.call(*first, *later, "--save-kit", str(kit))
        self.assertEqual(self.call("--kit", str(kit), "a" * 64)[1]["reason"], "BATCH_REPORT_DIGEST_MISMATCH")
        original = kit.read_bytes()
        for field in ("extra", "missing", "role", "changed", "encoding", "verdict", "partial"):
            with self.subTest(field=field):
                value = json.loads(original)
                files = value["files"]
                series = value["dossier"]["series"]
                entry = json.loads(series["handoffs"][1]["index_json"])["cases"][0]["entry.json"]
                if field == "extra":
                    files["../../unexpected"] = "YQ=="
                elif field == "missing":
                    del files[entry]
                elif field == "role":
                    source = series["handoffs"][1]
                    source["index_json"] = source["index_json"].replace("entry.json", "../entry.json")
                    source["index_sha256"] = sha256(source["index_json"].encode()).hexdigest()
                elif field == "changed":
                    files[entry] = "YQ=="
                elif field == "encoding":
                    files[entry] = "!"
                elif field == "verdict":
                    series["cases"][0]["action"] = "REVIEW_SAVED_EVIDENCE"
                elif field == "partial":
                    series["scope"] = "ONE"
                kit.write_bytes(investigate_series.canonical(value) + b"\n")
                code, rejected = self.call("--kit", str(kit), digest(kit))
                self.assertEqual((code, rejected["status"]), (3, "REJECTED"))
                self.assertNotIn("cases", rejected)
                self.assertFalse(list(self.local.glob(".investigation-*")))

    def test_kit_creation_rejects_ambiguous_scope_and_overlapping_destinations(self):
        first = self.handoff("early", self.entry(None))
        last = self.handoff("late", self.entry(DONE))
        target = Path(last[1]) / "kit.json"
        self.assertEqual(self.call(*first, *last, "--save-kit", str(target))[1]["reason"], "SERIES_OUTPUT_OVERLAPS_HANDOFF")
        with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
            self.call(*first, *last, "--save-kit", str(target), "--investigate-key", SAVE + ":original")
        self.assertFalse(target.exists())
        output = self.local / "kit.json"
        self.assertEqual(self.call(*first, *last, "--save-kit", str(output))[0], 0)
        fingerprint = digest(output)
        self.assertEqual(self.call(*first, *last, "--save-kit", str(output))[1]["reason"], "BATCH_REPORT_OUTPUT_EXISTS")
        self.assertEqual(digest(output), fingerprint)
        self.assertEqual(self.call("--kit", str(output), fingerprint)[0], 0)

    def test_agent_brief_shares_one_verified_request_without_unrelated_receipts(self):
        from ci.series_practice import EXERCISE
        args = ["--kit", str(EXERCISE), digest(EXERCISE)]
        _, full = self.call(*args)
        ids = [case["request_id"] for case in full["cases"]]
        for row in full["cases"]:
            key = SAVE + ":" + row["request_id"]
            with self.subTest(key=key):
                code, summary = self.call(*args, "--investigate-key", key, "--agent-brief")
                self.assertEqual((code, summary["pending"], summary["checked"]), (2, 4, 5))
                self.assertFalse(summary["write_authorized"])
                self.assertEqual(summary["issuer"], "NOT_ESTABLISHED")
                case, = summary["cases"]
                for field in ("verdict", "request_id", "action", "receipt", "repeated_proofs", "conflict_batches"):
                    self.assertEqual(case[field], row[field])
                self.assertEqual(case["recorded_batches"], sorted({item["batch"] for item in row["records"]}))
                public = json.dumps(summary)
                unrelated = set(ids) - {row["request_id"]}
                unrelated.update(r["sha256"] for r in full["receipts"])
                for secret in (*unrelated, str(self.root), "snapshotSha256", "entry_sha256", "intentSha256", "index_json"):
                    self.assertNotIn(secret, public)
                if row["request_id"] == "BANNER-72":
                    self.assertEqual(case["batches"][1]["evidence"]["additional"]["status"], DONE)
                    self.assertFalse(case["requires_manual_review"])
                if row["request_id"] == "ALERTS-74":
                    self.assertIsNone(case["batches"][2])
                    self.assertEqual(case["recorded_batches"], [1, 2])
                path = self.local / (row["request_id"] + ".json")
                _, original = self.call(*args, "--investigate-key", key, "--save-dossier", str(path))
                self.assertEqual(summary["dossier_sha256"], digest(path))
                self.assertEqual(original["cases"], [row])
                self.assertLess(len(public), len(json.dumps(original)))

    def test_agent_brief_requires_exact_kit_and_key_before_calling_any_tool(self):
        from ci.series_practice import EXERCISE
        kit = self.local / "practice.json"
        kit.write_bytes(EXERCISE.read_bytes())
        source = ["--kit", str(kit), digest(kit)]
        key = ["--investigate-key", SAVE + ":CHECKOUT-71"]
        with redirect_stderr(StringIO()), patch.object(investigate_series, "check_history_engine") as invoked:
            for flags in (source, [*source, *key, "--assess-loss"], [*source, *key, *key],
                          [*source, *key, "--save-dossier", "unsafe.json"]):
                with self.assertRaises(SystemExit):
                    self.call(*flags, "--agent-brief")
            for args in ([*source, key[0], SAVE + ":missing"], [*source[:-1], "0" * 64, *key]):
                code, result = self.call(*args, "--agent-brief", "--engine", "pydantic-ai")
                self.assertEqual((code, result["status"]), (3, "REJECTED"))
                self.assertNotIn("cases", result)
            kit.write_bytes(kit.read_bytes().replace(b"CHECKOUT-71", b"CHECKOUT-72", 1))
            code, result = self.call(*source[:-1], digest(kit), *key, "--agent-brief", "--engine", "pydantic-ai")
            self.assertEqual((code, result["status"]), (3, "REJECTED"))
            invoked.assert_not_called()

    def test_agent_brief_filters_nested_and_unmatched_observations(self):
        sample = {"status": "NEEDS_REVIEW", "pair": "WITNESS_MISSING", "session_id": "private",
                  "saved_readback": [{"domain": "order", "effect": "UNKNOWN", "operation": "private"}]}
        safe = investigate_series._brief_batch({"evidence": sample})
        self.assertNotIn("private", json.dumps(safe))
        self.assertEqual(safe["evidence"]["saved_readback"], [{"domain": "order", "effect": "UNKNOWN"}])
        sample = {"status": "NEEDS_REVIEW", "original": {"status": BACK}, "comparable": False,
                  "additional": {"status": DONE, "requestNumber": "private"}}
        safe = investigate_series._brief_batch({"evidence": sample})
        self.assertNotIn("additional", safe["evidence"])
        self.assertFalse(safe["evidence"]["comparable"])

    def test_series_registration_verifies_before_saving_only_operator_selected_arguments(self):
        from ci.series_practice import EXERCISE
        from integrations.jiuwenswarm import prepare_series

        key = SAVE + ":BANNER-72"
        args = ["--kit", str(EXERCISE), digest(EXERCISE), "--investigate-key", key]
        with patch.object(prepare_series, "ROOT", self.root):
            for kit, selected in (([str(EXERCISE), "0" * 64], key), (args[1:3], SAVE + ":missing")):
                with self.assertRaises(ValueError):
                    prepare_series.prepare(kit, selected, scope="tests", save=True)
            self.assertEqual(list(self.local.iterdir()), [])
            text = StringIO()
            with redirect_stdout(text):
                self.assertEqual(prepare_series.main([*args, "--scope", "tests", "--register"]), 2)
            result = json.loads(text.getvalue())
            self.assertEqual((result["verified_connections"], result["pending"]), (0, 4))
            saved = result["registration"]
            entry, connector = Path(saved["entry"]), Path(saved["connector"])
            self.assertEqual((digest(entry), digest(connector)), (saved["entry_sha256"], saved["sha256"]))
            registration = json.loads(entry.read_bytes())
            self.assertEqual(registration["args"][3:], args)
            self.assertEqual(set(p.name for p in entry.parent.iterdir()), {"entry.json", "workswarm.json"})
            server = json.loads(connector.read_bytes())["mcpServers"][prepare_series.SERVER]
            self.assertEqual(server["args"], registration["args"] + ["--owner-directory", str(entry.parent)])
            self.assertNotIn("CHECKOUT-71", text.getvalue())

    def test_series_connection_recomputes_group_holds_and_cleans_up_on_rejection(self):
        from ci.series_practice import EXERCISE
        from integrations.jiuwenswarm import prepare_series

        key = SAVE + ":BANNER-72"
        args = ["--kit", str(EXERCISE), digest(EXERCISE), "--investigate-key", key, "--scope", "tests", "--probe"]
        self.enterContext(patch.object(prepare_series, "ROOT", self.root))
        self.enterContext(patch.object(prepare_series, "version", return_value="local"))
        expected = investigate_series.read_brief(args[1:3], key)
        for reply, code in ((expected, 2), (expected | {"pending": 0}, 3), (expected | {"private": "path"}, 3)):
            text = StringIO()
            with patch.object(prepare_series, "probe", return_value=reply) as probe, redirect_stdout(text):
                self.assertEqual(prepare_series.main(args), code)
            self.assertEqual(probe.await_count, 1)
            self.assertEqual(probe.call_args.kwargs["tool_name"], "inspect_handoff_request")
            self.assertFalse(Path(probe.call_args.args[0]["cwd"]).exists())
            result = json.loads(text.getvalue())
            if code == 2:
                self.assertEqual((result["pending"], result["verified_connections"]), (4, 1))
            else:
                self.assertEqual(result, {"status": "REJECTED", "reason": "SERIES_MCP_RESULT_MISMATCH"})

    def saved_connector(self):
        from ci.series_practice import EXERCISE
        from integrations.jiuwenswarm import prepare_series

        kit = self.local / "my kit.json"
        kit.write_bytes(EXERCISE.read_bytes())
        self.enterContext(patch.object(prepare_series, "ROOT", self.root))
        self.enterContext(patch.object(prepare_series, "version", return_value="local"))
        key = SAVE + ":CHECKOUT-71"
        source = (str(kit), digest(kit))
        entry, expected = prepare_series.prepare(source, key, scope="tests", save=True)
        connector = Path(entry["cwd"]) / "workswarm.json"
        args = ["--kit", *source, "--investigate-key", key, "--probe", "--reconnect",
                "--connector", str(connector), digest(connector)]
        return prepare_series, args, connector, expected

    def test_saved_connection_is_rebuilt_only_from_current_verified_inputs(self):
        module, args, connector, expected = self.saved_connector()
        data = connector.read_bytes()
        previous = connector.with_name("entry.json")
        entry = json.loads(previous.read_bytes())
        with patch.object(module, "probe", return_value=expected) as probe, redirect_stdout(StringIO()) as text:
            self.assertEqual(module.main(args), 2)
            checked = json.loads(text.getvalue())
            self.assertEqual((probe.await_count, checked["verified_connections"], checked["pending"]), (2, 2, 4))
            self.assertEqual(checked["connector_sha256"], digest(connector))
            launch = probe.call_args.args[0]
            self.assertEqual(launch["command"], entry["command"])
            self.assertEqual(launch["args"], entry["args"] + ["--owner-directory", entry["cwd"]])
            self.assertEqual(launch["cwd"], str(self.root))
        self.assertEqual(connector.read_bytes(), data)
        fake = self.local / "other.json"
        for mutation in ("command", "key", "extra", "env", "owner", "pin"):
            value = json.loads(data)
            server = value["mcpServers"][module.SERVER]
            if mutation == "command":
                server["command"] = "other"
            if mutation == "key":
                server["args"][7] = SAVE + ":BANNER-72"
            if mutation == "extra":
                server["args"].insert(3, "--unexpected")
            if mutation == "env":
                server["env"]["OTHER"] = "untrusted"
            if mutation == "owner":
                server["args"][-1] = str(previous.parent.with_name("1" * 32))
            if mutation == "pin":
                server["args"][5] = "0" * 64
            fake.write_bytes(module.registration_bytes(value))
            with self.subTest(mutation=mutation), patch.object(module, "probe") as probe, redirect_stdout(StringIO()):
                self.assertEqual(module.main([*args[:-2], str(fake), digest(fake)]), 3)
                probe.assert_not_called()
        with patch.object(module, "probe") as probe, redirect_stdout(StringIO()):
            self.assertEqual(module.main([*args[:-1], "0" * 64]), 3)
            previous.write_bytes(b"changed")
            self.assertEqual(module.main(args), 3)
            probe.assert_not_called()

    def test_reconnect_rechecks_the_selected_kit_registration_and_reply(self):
        for changed in ("connector", "kit", "reply"):
            with self.subTest(changed=changed):
                module, args, connector, expected = self.saved_connector()
                calls = []

                async def change(entry, **options):
                    calls.append(entry)
                    if changed == "connector":
                        connector.write_bytes(b"changed")
                    elif changed == "kit":
                        Path(args[1]).write_bytes(b"changed")
                    elif len(calls) == 2:
                        return expected | {"pending": 0}
                    return expected

                with patch.object(module, "probe", side_effect=change), redirect_stdout(StringIO()) as text:
                    self.assertEqual(module.main(args), 3)
                self.assertEqual(len(calls), 2 if changed == "reply" else 1)
                refused = json.loads(text.getvalue())
                self.assertEqual((refused["status"], refused["verified_connections"]), ("REJECTED", 1))
                self.assertNotIn("cases", refused)

    def test_langgraph_brief_keeps_other_holds_private_and_does_not_replay_on_acknowledgement(self):
        from ci.series_practice import EXERCISE
        from integrations.langgraph import review as graph

        def running(read, confirm, *, pause_for):
            evidence = read()
            pending = pause_for(evidence)
            self.assertEqual(pending["scope"], "GROUP")
            self.assertEqual(pending["pending"], 4)
            self.assertEqual(pending["other_pending"], 4 if not pending["selected"]["requires_manual_review"] else 3)
            self.assertNotIn("INVOICE-73", json.dumps(pending))
            self.assertNotIn("ALERTS-74", json.dumps(evidence))
            return evidence | {"engine": "langgraph", "sdk_version": "local", "verified_batches": 1,
                               "manual_interrupt": True, "handoff_acknowledged": bool(confirm and confirm(pending))}

        for request, decision in (("CHECKOUT-71", None), ("BANNER-72", True), ("BANNER-72", False)):
            source = ["--kit", str(EXERCISE), digest(EXERCISE), "--investigate-key", SAVE + ":" + request,
                      "--agent-brief"]
            with (patch.object(graph, "run_review", side_effect=running),
                  patch.object(investigate_series, "acknowledge_manual", return_value=decision) as prompt):
                code, actual = self.call(*source, "--engine", "langgraph", *([] if decision is None else ["--acknowledge-manual"]))
            self.assertEqual(prompt.call_count, int(decision is not None))
            info = actual.pop("engine")
            self.assertEqual(info["handoff_acknowledged"], decision is True)
            self.assertTrue(info["manual_interrupt"])
            self.assertEqual((code, actual), self.call(*source))
            self.assertEqual(code, 2)
            self.assertFalse(actual["write_authorized"])

    def test_langgraph_cannot_change_interrupt_scope_or_manufacture_a_resume(self):
        from ci.series_practice import EXERCISE
        from integrations.langgraph import review as graph

        source = ["--kit", str(EXERCISE), digest(EXERCISE), "--investigate-key", SAVE + ":CHECKOUT-71",
                  "--agent-brief", "--engine", "langgraph"]

        for problem in ("extra", "ack", "interrupt", "payload", "reads", "count", "unconfirmed", "skipped"):
            def wrong(read, confirm, *, pause_for):
                data = read()
                decision = {"engine": "langgraph", "sdk_version": "test", "verified_batches": 1,
                            "manual_interrupt": True, "handoff_acknowledged": False}
                if problem == "reads":
                    read()
                if problem == "payload":
                    confirm(pause_for(data) | {"pending": 0})
                if problem == "unconfirmed":
                    confirm(pause_for(data))
                changes = {"extra": {"unverified": True}, "ack": {"handoff_acknowledged": True},
                           "interrupt": {"manual_interrupt": False}, "count": {"pending": True}}
                return data | decision | changes.get(problem, {})

            flags = ["--acknowledge-manual"] if problem in ("payload", "unconfirmed", "skipped") else []
            with (self.subTest(problem=problem), patch.object(graph, "run_review", side_effect=wrong),
                  patch.object(investigate_series, "acknowledge_manual", return_value=True) as prompt):
                code, denied = self.call(*source, *flags)
                self.assertEqual((code, denied["status"]), (3, "REJECTED"))
                self.assertEqual(prompt.call_count, int(problem == "unconfirmed"))
        with patch.object(graph, "run_review", side_effect=ImportError()):
            self.assertEqual(self.call(*source), (3, {"status": "REJECTED", "reason": "SAVED_BATCH_ENGINE_UNAVAILABLE"}))

    def test_saved_brief_contains_only_the_checked_result_with_independent_fingerprint(self):
        from ci.series_practice import EXERCISE

        base = ["--kit", str(EXERCISE), digest(EXERCISE), "--investigate-key", SAVE + ":CHECKOUT-71"]
        out = self.local / "my reply.json"
        code, result = self.call(*base, "--agent-brief", "--save-brief", str(out))
        self.assertEqual(code, 2)
        captured = result.pop("saved_brief")
        self.assertEqual(captured, {"status": "SAVED", "bytes": out.stat().st_size, "sha256": digest(out)})
        self.assertEqual(out.read_bytes(), investigate_series.canonical(result) + b"\n")
        self.assertNotIn(b"BANNER-72", out.read_bytes())
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            self.call(*base, "--save-brief", str(out))
        for path in (out, self.root / "outside.json", self.local / "bad.txt", self.local / "audit" / "entry.json"):
            with patch.object(investigate_series, "check_history_engine") as sdk:
                code, bad = self.call(*base, "--agent-brief", "--save-brief", str(path), "--engine", "openjiuwen",
                                      "--audit-dir", str(self.local / "audit"))
                self.assertEqual((code, bad["status"]), (3, "REJECTED"))
                sdk.assert_not_called()
        self.assertEqual(digest(out), captured["sha256"])

        with patch.object(investigate_series, "check_history_engine") as sdk:
            path = self.local / "result.json"
            code, bad = self.call(*base, "--agent-brief", "--save-brief", str(path), "--engine", "openjiuwen",
                                  "--audit-dir", str(path / "audit"))
            self.assertEqual((code, bad["reason"]), (3, "SERIES_OVERLAPPING_OUTPUTS"))
            sdk.assert_not_called()

    def test_failed_or_unlaunched_connector_cannot_save_a_brief(self):
        module, args, connector, expected = self.saved_connector()
        out = self.local / "result.json"
        source = [*args, "--save-brief", str(out)]
        with (patch.object(module, "probe", side_effect=[expected, expected | {"checked": 42}]),
              redirect_stdout(StringIO()) as text):
            self.assertEqual(module.main(source), 3)
            self.assertEqual(json.loads(text.getvalue())["verified_connections"], 1)
        self.assertFalse(out.exists())
        with patch.object(module, "probe", return_value=expected), redirect_stdout(StringIO()) as text:
            self.assertEqual(module.main(source), 2)
            result = json.loads(text.getvalue())
        self.assertEqual(result.pop("saved_brief")["sha256"], digest(out))
        self.assertEqual(result, json.loads(out.read_bytes()))
        self.assertEqual(result["verified_connections"], 2)
        self.assertNotIn(str(connector), out.read_text(encoding="utf8"))
        self.assertNotIn("registration", result)
        with patch.object(module, "probe") as probe, redirect_stdout(StringIO()):
            self.assertEqual(module.main(source), 3)
            probe.assert_not_called()
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            module.main([*args[:5], "--register", "--save-brief", str(out)])

    def test_comparison_rejects_unanimous_but_false_group_results(self):
        from ci.series_practice import EXERCISE

        key = SAVE + ":BANNER-72"
        base = ["--kit", str(EXERCISE), digest(EXERCISE), "--investigate-key", key]
        code, direct = self.call(*base, "--agent-brief")
        self.assertEqual(code, 2)
        tool = {"tool_calls": 1, "sdk_version": "1.2.0"}
        engines = [{}, {"engine": tool | {"name": "openjiuwen"}}, {"engine": tool | {"name": "pydantic-ai"}},
                   {"engine": {"name": "langgraph", "sdk_version": "1.3.2", "verified_briefs": 1,
                               "manual_interrupt": True, "handoff_acknowledged": False}},
                   {"mcp_version": "1.30.0", "tool": "inspect_handoff_request", "verified_connections": 1}]
        for wrong in (False, True):
            inputs = []
            for i, engine in enumerate(engines):
                path = self.local / f"brief-{wrong}-{i}.json"
                report = direct | engine
                if wrong:
                    report.update(pending=0, status="SERIES_CHECKED")
                meta = investigate_series.save_brief(self.root, path, report)
                inputs.extend(("--compare-brief", str(path), meta["saved_brief"]["sha256"]))
            code, result = self.call(*base, *inputs)
            self.assertEqual((code, result["comparison"]["failed"]), (3, 5) if wrong else (2, 0))
            self.assertEqual(result["comparison"]["execution_identity"], "NOT_ESTABLISHED")
            self.assertFalse(result["write_authorized"])
            if wrong:
                self.assertEqual(result["original_pending"], 4)
                self.assertNotIn("cases", result)
                for row in result["comparison"]["reports"]:
                    self.assertIn("GROUP", row["differences"])
            else:
                self.assertEqual(result["cases"], direct["cases"])
                self.assertEqual(result["pending"], 4)
                self.assertEqual(self.call(*base, *inputs, *inputs[:3])[1]["reason"], "BRIEF_COMPARISON_SIZE")
                duplicate = self.call(*base, *inputs[:3], *inputs[:3])[1]["comparison"]
                self.assertEqual([r["differences"] for r in duplicate["reports"]], [["DUPLICATE_SOURCE"]] * 2)

    def test_content_comparison_identifies_only_safe_differences_even_with_valid_outer_pins(self):
        from ci.series_practice import EXERCISE
        from integrations.openjiuwen.brief_comparison import compare_briefs

        src = investigate_series.read_brief((EXERCISE, digest(EXERCISE)), SAVE + ":CHECKOUT-71")
        selected, = src["cases"]
        path = self.local / "probe.json"

        def refused(raw, reason, pin=None):
            path.write_bytes(raw)
            result = compare_briefs(src, [(path, pin or digest(path))])
            self.assertEqual((result["status"], result["original_pending"]), ("REJECTED", 4))
            self.assertIn(reason, result["comparison"]["reports"][0]["differences"])
            self.assertNotIn("private", json.dumps(result))

        altered = [({"cases": [selected | {"request_id": "private"}]}, "REQUEST"),
                   ({"cases": [selected | {"receipt": "NOT_PENDING"}]}, "RECEIPT"),
                   ({"cases": [selected | {"verdict": "CONFIRMED_COMMITTED"}]}, "FINDING"),
                   ({"cases": [selected | {"batches": []}]}, "READBACK"), ({"dossier_sha256": "b" * 64}, "ORIGINALS"),
                   ({"checked": True}, "GROUP"), ({"write_authorized": 0}, "AUTHORITY"),
                   ({"issuer": "private"}, "AUTHORITY"), ({"private": True}, "FIELDS"),
                   ({"engine": {"name": "openjiuwen", "sdk_version": "0.1", "tool_calls": True}}, "SOURCE"),
                   ({"engine": {"name": "private", "sdk_version": "1.2"}}, "SOURCE"),
                   ({"mcp_version": "1.0", "tool": "inspect_handoff_request", "verified_connections": 2}, "SOURCE")]
        for changes, reason in altered:
            with self.subTest(reason=reason):
                refused(investigate_series.canonical(src | changes) + b"\n", reason)
        original = investigate_series.canonical(src) + b"\n"
        refused(original, "FILE", pin="0" * 64)
        refused(original + b"\n", "FORMAT")
        refused(b'{"scope":0,"scope":1}\n', "FORMAT")
        refused(b"[" * 5000, "FORMAT")
        refused(b"x" * 65537, "FILE")

    def test_comparison_recovery_rejects_untrusted_metadata_even_after_rehashing(self):
        from ci.series_practice import EXERCISE

        base = ["--kit", str(EXERCISE), digest(EXERCISE), "--investigate-key", SAVE + ":BANNER-72"]
        report = self.local / "reply.json"
        _, summary = self.call(*base, "--agent-brief", "--save-brief", str(report))
        original = report.read_bytes()
        comparison = self.local / "together.json"
        args = ["--compare-brief", str(report), digest(report)]
        code, output = self.call(*base, *args, "--save-comparison", str(comparison))
        self.assertEqual(code, 2)
        pin = digest(comparison)
        self.assertEqual(output["comparison_file"]["sha256"], pin)
        report.unlink()
        verify = ["--check-comparison", str(comparison), pin]
        code, checked = self.call(*base, *verify, "--recover-brief", "direct", str(report))
        self.assertEqual((code, checked["recovered"]["sha256"]), (2, summary["saved_brief"]["sha256"]))
        self.assertEqual(report.read_bytes(), original)
        self.assertEqual(self.call(*base, *verify, "--recover-brief", "direct", str(report))[0], 3)
        self.assertEqual(self.call(*base, *verify[:-1], "0" * 64)[0], 3)
        self.assertEqual(self.call(*base[:-1], SAVE + ":CHECKOUT-71", *verify)[0], 3)

        other = self.local / "changed.json"
        target = self.local / "never.json"
        for flaw in ("facts", "authority", "extra", "member", "duplicate", "format", "missing", "modified-engine"):
            data = json.loads(comparison.read_bytes())
            record, = data["reports"]
            if flaw == "facts":
                data["facts"]["pending"] = 0
            elif flaw == "authority":
                record["metadata"] = {"write_authorized": True}
            elif flaw == "extra":
                data["unknown"] = 0
            elif flaw == "member":
                record["sha256"] = "0" * 64
            elif flaw == "duplicate":
                data["reports"].append(record)
            elif flaw == "missing":
                data["reports"] = []
            elif flaw == "modified-engine":
                record["metadata"]["engine"] = {"name": "openjiuwen", "sdk_version": "1.0", "tool_calls": 2}
            if flaw in ("authority", "modified-engine", "facts"):
                raw = investigate_series.canonical(data["facts"] | record["metadata"]) + b"\n"
                record["sha256"] = sha256(raw).hexdigest()
            other.write_bytes(investigate_series.canonical(data) + (b"\r\n" if flaw == "format" else b"\n"))
            with self.subTest(flaw=flaw):
                code, result = self.call(*base, "--check-comparison", str(other), digest(other),
                                         "--recover-brief", "direct", str(target))
                self.assertEqual((code, result["status"]), (3, "REJECTED"))
                self.assertFalse(target.exists())
        self.assertEqual(self.call(*base, *verify, "--recover-brief", "mcp", str(target))[0], 3)
        self.assertFalse(target.exists())
        self.assertEqual((digest(comparison), report.read_bytes()), (pin, original))

    def test_a_bad_report_blocks_the_entire_comparison_export(self):
        from ci.series_practice import EXERCISE

        base = ["--kit", str(EXERCISE), digest(EXERCISE), "--investigate-key", SAVE + ":CHECKOUT-71"]
        report = self.local / "brief.json"
        self.call(*base, "--agent-brief", "--save-brief", str(report))
        target = self.local / "not-created.json"
        code, output = self.call(*base, "--compare-brief", str(report), digest(report),
                                 "--compare-brief", str(report), "0" * 64, "--save-comparison", str(target))
        self.assertEqual((code, output["comparison"]["failed"]), (3, 1))
        self.assertNotIn("comparison_file", output)
        self.assertFalse(target.exists())

    def test_saved_agent_examples_match_fresh_kit_recomputation(self):
        from ci.series_practice import EXERCISE

        kit = self.local / "exercise.json"
        kit.write_bytes(EXERCISE.read_bytes())
        expected = {"direct", "openjiuwen", "pydantic-ai", "langgraph", "mcp"}
        for case, name, pin in (
            ("BANNER-72", "seriesBanner.json", "2ff0071fc4038d141c075a2880a40b4c111018d24de6058e9a5a233bec3baf43"),
            ("CHECKOUT-71", "seriesCheckout.json", "00b3e903dd6afa41f61e17e9a042a2078959125fea43589064d54136cd0af5e2"),
        ):
            with self.subTest(case=case):
                sample = self.local / name
                sample.write_bytes(EXERCISE.with_name(name).read_bytes())
                code, result = self.call("--kit", str(kit), digest(kit), "--investigate-key", SAVE + ":" + case,
                                         "--check-comparison", str(sample), pin)
                self.assertEqual((code, result["pending"], result["write_authorized"]), (2, 4, False))
                self.assertEqual(result["cases"][0]["requires_manual_review"], case == "CHECKOUT-71")
                self.assertEqual(result["comparison"]["matched"], 5)
                self.assertEqual({row["source"] for row in result["comparison"]["reports"]}, expected)
                self.assertEqual(result["comparison"]["execution_identity"], "NOT_ESTABLISHED")

    def test_public_exercise_reproduces_from_inputs_and_never_includes_machine_configuration(self):
        from base64 import b64decode
        from ci.series_practice import EXERCISE, reproduce

        expected = EXERCISE.read_text(encoding="ascii").encode()
        self.assertEqual(reproduce(self.local), expected)
        self.assertEqual(reproduce(self.local), expected)
        kit = json.loads(expected)
        self.assertEqual(len(kit["files"]), 37)
        for content in kit["files"].values():
            raw = b64decode(content, validate=True)
            self.assertNotIn(b":\\\\", raw)
            self.assertNotIn(b"/.local/", raw)
            if b'"transport"' in raw:
                entry = json.loads(raw)
                self.assertEqual(set(entry), {"enabled", "transport", "args", "cwd", "name"})
                self.assertEqual(entry["cwd"], "synthetic")
        path = self.local / "exercise.json"
        path.write_bytes(expected)
        code, result = self.call("--kit", str(path), digest(path))
        self.assertEqual((code, result["checked"], result["pending"]), (2, 5, 4))
        self.assertEqual([row["verdict"] for row in result["cases"]],
                         ["CONTRADICTORY_EVIDENCE", "CONFIRMED_AFTER_REVIEW", "REUSED_EVIDENCE", "PENDING", "REOPENED"])

    def omission_sample(self, kept, *, no_receipts=False):
        from ci.series_practice import EXERCISE
        from integrations.openjiuwen.series_kit import originals

        source = (EXERCISE, digest(EXERCISE))
        with originals(self.root, source) as (batches, receipts, _):
            subset = [batches[j - 1] for j in kept]
            pins = {pin for _, pin in subset}
            records = [] if no_receipts else [
                r for r in receipts if json.loads(r[0].read_bytes())["index_sha256"] in pins]
            file = self.local / "subset.json"
            file.unlink(missing_ok=True)
            options = [arg for path, pin in subset for arg in ("--handoff", str(path), pin)]
            options += [arg for path, pin in records for arg in ("--receipt", str(path), pin)]
            self.assertEqual(self.call(*options, "--save-kit", str(file))[0], 2)
        key = ["--investigate-key", SAVE + ":CHECKOUT-71"]
        base = ["--kit", str(file), digest(file), *key]
        reply, pair = self.local / "brief.json", self.local / "pair.json"
        for path in (reply, pair):
            path.unlink(missing_ok=True)
        self.assertEqual(self.call(*base, "--agent-brief", "--save-brief", str(reply))[0], 2)
        code, _ = self.call(*base, "--compare-brief", str(reply), digest(reply), "--save-comparison", str(pair))
        self.assertEqual(code, 2)
        return ["--kit", str(source[0]), source[1], *key], base, pair

    def test_comparison_finds_each_missing_batch_but_never_recovers_a_reply(self):
        target = self.local / "not-recovered.json"
        for number, held, missed, verdict in (
            (1, 2, 2, "CONFIRMED_AFTER_REVIEW"), (2, 3, 1, "CONTRADICTORY_EVIDENCE"), (3, 3, 1, "REOPENED"),
        ):
            with self.subTest(omitted=number):
                full, subset, pair = self.omission_sample([i for i in (1, 2, 3) if i != number])
                check = ["--check-comparison", str(pair), digest(pair)]
                self.assertEqual(self.call(*subset, *check)[1]["comparison"]["matched"], 1)
                error = StringIO()
                with redirect_stderr(error):
                    code, result = self.call(*full, *check, "--recover-brief", "direct", str(target),
                                             "--summary", "zh-CN")
                self.assertEqual((code, result["status"], result["reason"]), (3, "REJECTED", "BRIEF_COMPARISON_FACTS"))
                self.assertFalse(target.exists())
                self.assertFalse(result["write_authorized"])
                self.assertEqual(result["original_pending"], 4)
                gap = result["possible_omission"]
                self.assertEqual((gap["batch"], gap["replies"], gap["pending"], gap["missed_holds"]),
                                 (number, 1, held, missed))
                self.assertEqual((gap["original"], gap["simulated"]), ("CONTRADICTORY_EVIDENCE", verdict))
                self.assertIn(f"第 {number} 批", error.getvalue())
                self.assertIn("不要重发", error.getvalue())
                self.assertIn("证据冲突", error.getvalue())
                self.assertNotIn("comparison_file", result)
                for secret in ("INVOICE-73", "ALERTS-74", "BANNER-72", str(self.root)):
                    self.assertNotIn(secret, str(result) + error.getvalue())
                self.assertFalse(list(self.local.glob(".investigation-*")))

    def test_missing_batch_requires_the_same_scope_order_receipts_and_pins(self):
        for kept, no_receipts in (([3, 2], False), ([2, 3], True), ([1, 3], False)):
            full, subset, pair = self.omission_sample(kept, no_receipts=no_receipts)
            check = ["--check-comparison", str(pair), digest(pair)]
            wrong_key = [*full[:-1], SAVE + ":BANNER-72"]
            cases = [(wrong_key, check), (full, [*check[:-1], "0" * 64]), (subset, [*check[:-1], "f" * 64])]
            if kept != [1, 3]:
                cases.append((full, check))
            for source, flags in cases:
                code, value = self.call(*source, *flags)
                self.assertEqual(code, 3)
                self.assertNotIn("possible_omission", value)

    def test_missing_batch_never_trusts_self_consistent_but_wrong_comparison_members(self):
        full, _, pair = self.omission_sample([2, 3])
        original = pair.read_bytes()
        for fault in ("extra", "member", "duplicate", "pending", "wrong-kit", "permission", "malformed"):
            with self.subTest(fault=fault):
                data = json.loads(original)
                first = data["reports"][0]
                if fault == "extra":
                    first["metadata"]["unexpected"] = "private-text"
                elif fault == "duplicate":
                    data["reports"].append(first)
                elif fault == "pending":
                    data["facts"]["pending"] = 1
                elif fault == "permission":
                    first["metadata"]["write_authorized"] = True
                elif fault == "wrong-kit":
                    data["facts"]["kit"]["sha256"] = "1" * 64
                if fault == "malformed":
                    data["facts"] = ["private-text"]
                else:
                    raw = investigate_series.canonical(data["facts"] | first["metadata"]) + b"\n"
                    first["sha256"] = "0" * 64 if fault == "member" else sha256(raw).hexdigest()
                pair.write_bytes(investigate_series.canonical(data) + b"\n")
                code, result = self.call(*full, "--check-comparison", str(pair), digest(pair))
                self.assertEqual((code, result["status"]), (3, "REJECTED"))
                self.assertNotIn("possible_omission", result)
                self.assertNotIn("private-text", str(result))

    def test_individual_replies_reproduce_the_comparison_gap_in_order_without_saving(self):
        from integrations.openjiuwen import brief_comparison

        for number in (1, 2, 3):
            full, _, pair = self.omission_sample([i for i in (1, 2, 3) if i != number])
            _, saved = self.call(*full, "--check-comparison", str(pair), digest(pair))
            facts = json.loads(pair.read_bytes())["facts"]
            files = []
            for source, metadata in (
                ("mcp", dict(mcp_version="1.30.0", tool="inspect_handoff_request", verified_connections=1)),
                ("direct", {}),
                ("openjiuwen", dict(engine=dict(name="openjiuwen", tool_calls=1, sdk_version="0.1.21"))),
            ):
                file = self.local / f"{source}.json"
                file.write_bytes(investigate_series.canonical(facts | metadata) + b"\n")
                files.append(file)
            flags = [arg for file in files for arg in ("--compare-brief", str(file), digest(file))]
            output, summary = self.local / "blocked.json", StringIO()
            with patch.object(brief_comparison, "read_report", wraps=brief_comparison.read_report) as read, \
                    redirect_stderr(summary):
                code, result = self.call(*full, *flags, "--save-comparison", str(output), "--summary", "en-US")
            self.assertEqual([call.args[0] for call in read.call_args_list], files)
            self.assertEqual((code, result["status"], result["reason"]), (3, "REJECTED", "BRIEF_COMPARISON_FAILED"))
            self.assertEqual(result["possible_omission"], saved["possible_omission"] | {"replies": 3})
            self.assertEqual((result["original_pending"], result["comparison"]["failed"]), (4, 3))
            self.assertEqual([r["source"] for r in result["comparison"]["reports"]], ["mcp", "direct", "openjiuwen"])
            self.assertEqual([r["position"] for r in result["comparison"]["reports"]], [1, 2, 3])
            self.assertFalse(output.exists())
            self.assertNotIn("comparison_file", result)
            self.assertFalse(result["write_authorized"])
            self.assertIn(f"batch {number}", summary.getvalue())
            self.assertIn("Do not replay", summary.getvalue())
            for private in ("INVOICE-73", "manual_batches", "_metadata", "dossier_sha256", str(self.root)):
                self.assertNotIn(private, str(result) + summary.getvalue())

    def test_individual_reply_hint_requires_every_original_byte_and_one_common_batch(self):
        full, _, pair = self.omission_sample([2, 3])
        first = json.loads(pair.read_bytes())["facts"]
        _, _, other = self.omission_sample([1, 3])
        second = json.loads(other.read_bytes())["facts"]
        original = investigate_series.read_brief((Path(full[1]), full[2]), full[4])
        engine = dict(engine=dict(name="openjiuwen", tool_calls=1, sdk_version="0.1.21"))
        direct, alternative = self.local / "a.json", self.local / "b.json"
        direct.write_bytes(investigate_series.canonical(first) + b"\n")
        args = [*full, "--compare-brief", str(direct), digest(direct)]
        for data in (first, first | {"pending": 1}, first | engine | {"write_authorized": True},
                     first | engine | {"private": "private-text"}, first | engine | {"kit": original["kit"]},
                     first | {"engine": {}}, original | engine, second | engine, None, []):
            alternative.write_bytes(investigate_series.canonical(data) + b"\n")
            code, result = self.call(*args, "--compare-brief", str(alternative), digest(alternative))
            self.assertEqual((code, result["comparison"]["matched"]), (3, int(data == (original | engine))))
            self.assertNotIn("possible_omission", result)
            self.assertNotIn("private-text", str(result))
        alternative.write_bytes(investigate_series.canonical(first | engine) + b"\n")
        code, result = self.call(*args, "--compare-brief", str(alternative), "0" * 64)
        self.assertEqual((code, result["comparison"]["reports"][1]["differences"]), (3, ["FILE"]))
        self.assertNotIn("possible_omission", result)

    def test_mixed_readers_locate_each_distinct_scope_in_received_order_without_changing_rejection(self):
        from integrations.openjiuwen import brief_comparison

        scopes = {}
        for omitted in (1, 2, 3):
            full, _, pair = self.omission_sample([n for n in (1, 2, 3) if n != omitted])
            scopes[omitted] = json.loads(pair.read_bytes())["facts"]
        scopes[0] = investigate_series.read_brief((Path(full[1]), full[2]), full[4])
        entries = [
            (3, dict(tool="inspect_handoff_request", mcp_version="1.30.0", verified_connections=1)),
            (1, dict(engine=dict(name="openjiuwen", sdk_version="0.1.21", tool_calls=1))),
            (0, {}),
            (1, dict(engine=dict(name="langgraph", sdk_version="1.3.2", verified_briefs=1,
                                 manual_interrupt=True, handoff_acknowledged=False))),
            (2, dict(engine=dict(name="pydantic-ai", sdk_version="2.57.0", tool_calls=1))),
        ]
        files = []
        for batch, meta in entries:
            file = self.local / f"reply {len(files)}.json"
            file.write_bytes(investigate_series.canonical(scopes[batch] | meta) + b"\n")
            files.append(file)
        target = self.local / "mixed.json"
        for locale, order, expected in (
                ("en-US", [0, 1, 2, 3, 4], [(3, [1], 3, 1), (1, [2, 4], 2, 2), (2, [5], 3, 1)]),
                ("zh-CN", [4, 3, 2, 1, 0], [(2, [1], 3, 1), (1, [2, 4], 2, 2), (3, [5], 3, 1)]),
                ("zh-CN", [3, 4], [(1, [1], 2, 2), (2, [2], 3, 1)])):
            args = [arg for i in order for arg in ("--compare-brief", str(files[i]), digest(files[i]))]
            summary = StringIO()
            with patch.object(brief_comparison, "read_report", wraps=brief_comparison.read_report) as read, \
                    patch.object(investigate_series, "investigate", wraps=investigate_series.investigate) as scan, \
                    redirect_stderr(summary):
                code, result = self.call(*full, *args, "--summary", locale, "--save-comparison", str(target))
            self.assertEqual([v.args[0] for v in read.call_args_list], [files[i] for i in order])
            self.assertLessEqual(scan.call_count, 4)  # the originals and at most one projection per batch
            self.assertEqual((code, result["status"], result["original_pending"]), (3, "REJECTED", 4))
            self.assertNotIn("possible_omission", result)
            self.assertNotIn("comparison_file", result)
            self.assertFalse(result["write_authorized"] or target.exists())
            self.assertEqual([r["sha256"] for r in result["comparison"]["reports"]], [digest(files[i]) for i in order])
            mixed = result["mixed_scopes"]
            self.assertEqual(mixed["complete"], [3] if 2 in order else [])
            gaps = mixed["omissions"]
            self.assertEqual([(g["batch"], g["positions"], g["pending"], g["missed_holds"]) for g in gaps], expected)
            for gap in gaps:
                self.assertEqual(gap["replies"], len(gap["positions"]))
                self.assertEqual(gap["added_holds"], 0)
                self.assertEqual(gap["original"], "CONTRADICTORY_EVIDENCE")
                self.assertEqual(gap["simulated"], scopes[gap["batch"]]["cases"][0]["verdict"])
            self.assertIn("不要相加" if locale == "zh-CN" else "Do not add", summary.getvalue())
            if 2 in order:
                self.assertIn("#2, #4", summary.getvalue())
            for private in ("INVOICE-73", "dossier_sha256", "manual_batches", str(self.root)):
                self.assertNotIn(private, summary.getvalue() + str(result))

    def test_one_unexplained_or_duplicate_source_blocks_the_entire_scope_breakdown(self):
        full, _, pair = self.omission_sample([2, 3])
        partial = json.loads(pair.read_bytes())["facts"]
        original = investigate_series.read_brief((Path(full[1]), full[2]), full[4])
        first, second, last = [self.local / name for name in ("a.json", "b.json", "c.json")]
        engine = dict(engine=dict(name="openjiuwen", sdk_version="0.1.21", tool_calls=1))
        first.write_bytes(investigate_series.canonical(original) + b"\n")
        second.write_bytes(investigate_series.canonical(partial | engine) + b"\n")
        args = [opt for f in (first, second) for opt in ("--compare-brief", str(f), digest(f))]
        mixed = self.call(*full, *args)[1]["mixed_scopes"]
        self.assertEqual((mixed["complete"], mixed["omissions"][0]["positions"]), ([1], [2]))
        third = partial | dict(engine=dict(name="pydantic-ai", sdk_version="2.57.0", tool_calls=1))
        for data in (partial, original | engine, third | {"issuer": "trusted"}, third | {"pending": 4},
                     third | {"write_authorized": True}, third | {"kit": original["kit"]},
                     third | {"provider_requests": 1}, third | {"extra": "private-text"},
                     third | {"engine": {}}, third | {"cases": []}, [], None, third):
            last.write_bytes(investigate_series.canonical(data) + b"\n")
            pin = "0" * 64 if data == third else digest(last)
            code, result = self.call(*full, *args, "--compare-brief", str(last), pin)
            self.assertEqual((code, result["original_pending"]), (3, 4))
            self.assertNotIn("mixed_scopes", result)
            self.assertNotIn("possible_omission", result)
            self.assertNotIn("private-text", str(result))
            self.assertEqual(len(result["comparison"]["reports"]), 3)

    def test_individual_langgraph_uses_the_projected_pause_with_zero_holds(self):
        first = self.handoff("first", self.entry(DONE))
        second = self.handoff("second", self.entry(None))
        third = self.handoff("third", self.entry(BACK))
        whole, reduced = self.local / "three.json", self.local / "two.json"
        self.assertEqual(self.call(*first, *second, *third, "--save-kit", str(whole))[0], 2)
        self.assertEqual(self.call(*second, *third, "--save-kit", str(reduced))[0], 0)
        facts = investigate_series.read_brief((reduced, digest(reduced)), SAVE + ":original")
        args = ["--kit", str(whole), digest(whole), "--investigate-key", SAVE + ":original"]
        for paused, acknowledged in ((False, False), (True, False), (False, True)):
            claim = dict(name="langgraph", sdk_version="1.3.2", manual_interrupt=paused,
                         verified_briefs=1, handoff_acknowledged=acknowledged)
            reply = self.local / "graph.json"
            reply.write_bytes(investigate_series.canonical(facts | {"engine": claim}) + b"\n")
            code, result = self.call(*args, "--compare-brief", str(reply), digest(reply))
            self.assertEqual(code, 3)
            if paused or acknowledged:
                self.assertNotIn("possible_omission", result)
            else:
                gap = result["possible_omission"]
                self.assertEqual((gap["batch"], gap["pending"], gap["missed_holds"]), (1, 0, 1))
                self.assertIn("SOURCE", result["comparison"]["reports"][0]["differences"])

    def test_omission_counts_disjoint_holds_even_when_group_totals_match(self):
        first = self.handoff("start", self.entry(DONE), self.entry(None, "other"))
        middle = [self.handoff(f"batch{i}", self.entry(DONE, f"other-{i}")) for i in range(2, 8)]
        last = self.handoff("finish", self.entry(None), self.entry(DONE, "other"))
        batches = [first, *middle, last]

        def source(name, sequence):
            file = self.local / (name + ".json")
            args = [arg for options in sequence for arg in options]
            self.assertEqual(self.call(*args, "--save-kit", str(file))[0], 2)
            return ["--kit", str(file), digest(file), "--investigate-key", SAVE + ":original"]

        complete = source("full", batches)
        for length in (7, 6):
            view = source("subset-" + str(length), batches[:length])
            report = self.local / f"brief-{length}.json"
            pair = self.local / f"pair-{length}.json"
            self.assertEqual(self.call(*view, "--agent-brief", "--save-brief", str(report))[0], 2)
            self.assertEqual(self.call(*view, "--compare-brief", str(report), digest(report),
                                       "--save-comparison", str(pair))[0], 2)
            messages = StringIO()
            with redirect_stderr(messages):
                code, result = self.call(*complete, "--check-comparison", str(pair), digest(pair), "--summary", "en-US")
            self.assertEqual(code, 3)
            code, separate = self.call(*complete, "--compare-brief", str(report), digest(report))
            self.assertEqual(code, 3)
            self.assertEqual(separate.get("possible_omission"), result.get("possible_omission"))
            if length == 6:
                self.assertNotIn("possible_omission", result)
                continue
            gap = result["possible_omission"]
            self.assertEqual((result["original_pending"], gap["pending"]), (1, 1))
            self.assertEqual((gap["batch"], gap["missed_holds"], gap["added_holds"]), (8, 1, 1))
            self.assertIn("batch 8", messages.getvalue())
            self.assertNotIn("other-", messages.getvalue())

    def test_omission_requires_even_the_missing_batch_to_have_verified_originals(self):
        full, subset, pair = self.omission_sample([2, 3])
        stale = json.loads(Path(full[1]).read_bytes())
        kept = json.loads(Path(subset[1]).read_bytes())
        removed = next(iter(set(stale["files"]) - set(kept["files"])))
        stale["files"][removed] = "eA=="
        source = self.local / "altered.json"
        source.write_bytes(investigate_series.canonical(stale) + b"\n")
        code, value = self.call("--kit", str(source), digest(source), *full[3:],
                                "--check-comparison", str(pair), digest(pair))
        self.assertEqual((code, value["status"]), (3, "REJECTED"))
        self.assertNotIn("possible_omission", value)
        self.assertFalse(list(self.local.glob(".investigation-*")))

    def test_loss_simulation_uses_real_subsets_without_changing_the_dossier(self):
        from ci.series_practice import EXERCISE
        from integrations.openjiuwen.series_kit import originals

        kit = self.local / "practice.json"
        kit.write_bytes(EXERCISE.read_text(encoding="ascii").encode())
        args = ["--kit", str(kit), digest(kit)]
        status, plain = self.call(*args)
        out = self.local / "saved.json"
        code, assessed = self.call(*args, "--assess-loss", "--save-dossier", str(out))
        self.assertEqual((code, status), (2, 2))
        expected = {name: value for name, value in plain.items() if name != "kit"}
        self.assertEqual(out.read_bytes(), investigate_series.dossier_bytes(expected))
        results = assessed["loss_assessment"]["batches"]
        self.assertEqual([r["missed_holds"] for r in results], [2, 1, 1])
        with originals(self.root, (kit, digest(kit))) as (batches, receipts, _):
            for i, result in enumerate(results):
                kept = batches[:i] + batches[i + 1:]
                records = [r for r in receipts if json.loads(r[0].read_bytes())["index_sha256"] != batches[i][1]]
                new = investigate_series.investigate(investigate_series.read_series(kept), records)
                actual = {row["request_id"]: row["verdict"] for row in new["cases"]}
                self.assertEqual(result["missed_holds"], plain["pending"] - new["pending"])
                for item in result["changes"]:
                    self.assertEqual(actual.get(item["request_id"]), item["simulated"])
        status, one = self.call(*args, "--assess-loss", "--investigate-key", SAVE + ":CHECKOUT-71")
        self.assertEqual((status, one["loss_assessment"]["scope"]), (2, "ONE"))
        self.assertNotIn("INVOICE-73", json.dumps(one))

    def test_loss_of_a_unique_request_differs_from_losing_a_confirmation(self):
        first = self.handoff("a", self.entry(None), self.entry(None, "only-once"))
        next_batch = self.handoff("b", self.entry(DONE))
        other = self.handoff("c", self.entry(DONE, "different"))
        self.assertEqual(self.call(*first, *next_batch, "--assess-loss")[0], 3)
        status, checked = self.call(*first, *next_batch, *other, "--assess-loss")
        self.assertEqual((status, checked["pending"]), (2, 1))
        lost, changed, approved = checked["loss_assessment"]["batches"]
        self.assertEqual((lost["changes"][0]["impact"], lost["missed_holds"]), ("REQUEST_MISSING", 1))
        self.assertEqual(changed["changes"][0]["impact"], "CONFIRMATION_LOST")
        self.assertEqual((approved["changes"][0]["impact"], approved["missed_holds"]), ("REQUEST_MISSING", 0))

    def test_pair_command_refuses_silent_last_receipt_or_handoff_wins(self):
        pair = ["--before-handoff", "one", "a", "--after-handoff", "two", "b", "--before-receipt", "doc", "c"]
        for start in (0, 3, 6):
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(compare_saved_batches.main(pair + pair[start:start + 3]), 3)
            self.assertEqual(json.loads(out.getvalue())["reason"], "USE_INVESTIGATE_SERIES")

    def test_same_number_in_two_tools_is_not_the_same_incident(self):
        def batch(tool, entry):
            row = {"tool": tool, "request_id": "one", "evidence": entry["evidence"]}
            return {"cases": [row], "handoff": {"index_sha256": tool}}, {"cases": [{"entry.json": "c" * 64}]}
        result = investigate_series.investigate([batch(SAVE, reading(DONE)),
                                                 batch("inspect_saved_request", reading("NEEDS_REVIEW"))])
        self.assertEqual((result["checked"], result["pending"]), (2, 1))
        self.assertEqual(result["cases"][0]["last_seen"], 1)
        self.assertEqual(result["cases"][1]["needed"], "identity")
