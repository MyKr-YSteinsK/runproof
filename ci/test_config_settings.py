"""The original save verdict and the captured value/description answer different questions."""
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import config_save_fixture as sample
from integrations.config_center import save_evidence as check, save_followup as series, web_verify as web
from integrations.config_center.save_handoff import handoff_text, verified_handoff
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest


def encode(raw):
    return b64encode(raw).decode("ascii")


def attachment(value):
    return {"bytes": encode(canonical(value)), "sha256": digest(value)}


def snapshot(intent, pair, version=3):
    return {"schema": check.SNAPSHOT, "target": intent["target"], "operation": intent["operation"],
            "current": sample.state(version, *pair), "originalHistory": intent["desired"], "historyCount": 2,
            "namespaceRevision": 3, "receipt": {"status": "MATCHING_RECEIPT", "result": intent["desired"]}}


def body(intent, shot):
    result = {"requestNumber": intent["operation"]["number"], "intent": attachment(intent)}
    if shot is not None:
        result["snapshot"] = attachment(shot)
    return result


class ConfigSettingsTests(unittest.TestCase):
    def setUp(self):
        self.intent = sample.inputs("a" * 32)[0]
        self.first = snapshot(self.intent, sample.GOAL, 2)
        self.note = verified_handoff(check.inspect_save(self.intent, self.first), 1, digest(self.intent), digest(self.first))
        self.temp = Path(self.enterContext(TemporaryDirectory()))
        self.files = {"intent": canonical(self.intent), "first": canonical(self.first),
                      "note": (handoff_text(self.note) + "\n").encode()}
        for name, raw in self.files.items():
            (self.temp / name).write_bytes(raw)

    def explain(self, form):
        raw = canonical(form)
        before = web.verify_upload(raw)
        result = web.explain_upload(raw)
        self.assertEqual(result["requestSha256"], digest(form))
        self.assertEqual(before, result["reply"])
        self.assertEqual(set(result), {"reply", "requestSha256", "settings"})
        for hidden in ("settingsSha256", self.intent["desired"]["settingsSha256"], "operator", "description"):
            self.assertNotIn(hidden, json.dumps(result))
        return result

    def test_same_verdict_has_three_different_capture_relationships(self):
        seen = set()
        for pair, match in [(sample.GOAL, "TARGET"), (sample.START, "BEFORE"),
                            (("red", "sale"), "NEITHER"), (("green", "extended"), "NEITHER")]:
            shot = snapshot(self.intent, pair)
            info = self.explain(body(self.intent, shot))
            self.assertEqual(info["settings"], [match])
            self.assertEqual(info["reply"]["status"], "CONFIRMED_COMMITTED")
            seen.add(canonical(info["reply"]))
        self.assertEqual(len(seen), 1)

    def test_two_originally_identical_pairs_do_not_prove_a_save(self):
        intent = self.intent | {"before": sample.state(1, *sample.GOAL)}
        info = self.explain(body(intent, self.first | {"receipt": None}))
        self.assertEqual(info["settings"], ["BOTH"])
        self.assertEqual(info["reply"]["reason"], "ORIGINAL_RECEIPT_MISSING")
        self.assertIn("cannot prove", check.settings_text("BOTH", info["reply"], "en-US"))

    def test_matching_capture_with_no_receipt_is_still_a_hold(self):
        for current in (self.first, snapshot(self.intent, sample.GOAL)):
            info = self.explain(body(self.intent, current | {"receipt": None}))
            self.assertEqual(info["settings"], ["TARGET"])
            self.assertEqual(info["reply"]["status"], "NEEDS_REVIEW")
            self.assertIsNone(info["reply"]["originalVersion"])
            self.assertIn("仍不能确认", check.settings_text("TARGET", info["reply"], "zh-CN"))

    def test_rollback_and_a_later_match_to_before_are_distinct(self):
        rollback = self.first | {"current": self.intent["before"], "receipt": None, "originalHistory": None,
                                 "rollback": {"kind": check.ROLLBACK_KIND, "httpStatus": 500, "serverLogSha256": "a" * 64}}
        rolled, later = [self.explain(body(self.intent, s)) for s in (rollback, snapshot(self.intent, sample.START))]
        self.assertEqual(rolled["settings"], later["settings"])
        self.assertEqual(rolled["reply"]["status"], "CONFIRMED_ROLLED_BACK")
        self.assertEqual(later["reply"]["status"], "CONFIRMED_COMMITTED")

    def test_wrong_target_request_unreadable_or_conflicting_receipt_cannot_show_a_match(self):
        bad = [{"target": self.first["target"] | {"id": "b" * 32}},
               {"operation": self.first["operation"] | {"number": "BANNER-other"}},
               {"receipt": {"status": "DIFFERENT_REQUEST", "result": None}},
               {"receipt": {"status": "INVALID_RECEIPT", "result": None}}, {"current": None},
               {"originalHistory": None}, {"current": sample.state(2, *sample.START)},
               {"rollback": {"kind": check.ROLLBACK_KIND, "httpStatus": 500, "serverLogSha256": "b" * 64}}]
        for shot in [None, *(self.first | update for update in bad)]:
            response = self.explain(body(self.intent, shot))
            self.assertEqual(response["settings"], [None])
            self.assertEqual(response["reply"]["status"], "NEEDS_REVIEW")

    def test_dubious_history_with_missing_receipt_suppresses_explanation(self):
        for new in ({"current": None}, {"current": sample.state(1, *sample.GOAL)},
                    {"current": self.intent["before"]}, {"current": sample.state(2, *sample.START)},
                    {"historyCount": 0}, {"namespaceRevision": 0}, {"originalHistory": self.intent["before"]}):
            shot = self.first | {"receipt": None} | new
            response = self.explain(body(self.intent, shot))
            self.assertEqual(response["settings"], [None])
            self.assertEqual(response["reply"]["reason"], "ORIGINAL_RECEIPT_MISSING")

    def test_no_comparison_when_pin_number_or_schema_is_rejected(self):
        original = body(self.intent, self.first)
        for update in ({"requestNumber": "other"}, {"snapshot": original["snapshot"] | {"sha256": "0" * 64}},
                       {"snapshot": attachment(self.first | {"flag": 1})}, {"settings": "TARGET"}):
            response = self.explain(original | update)
            self.assertEqual(response["reply"]["status"], "REJECTED")
            self.assertEqual(response["settings"], [])

    def test_explanation_uses_exact_bytes_and_full_database_versions(self):
        before = check.MAX_VERSION - 2
        intent = self.intent | {"before": sample.state(before, *sample.START),
                                "desired": sample.state(before + 1, *sample.GOAL)}
        post = body(intent, snapshot(intent, sample.GOAL, check.MAX_VERSION))
        reply = self.explain(post)
        again = web.explain_upload(canonical(post) + b"\n")
        self.assertEqual(reply["reply"]["originalVersion"], str(before + 1))
        self.assertEqual(reply["reply"]["currentVersion"], str(check.MAX_VERSION))
        self.assertIn("版本已更高", check.settings_text("TARGET", reply["reply"], "zh-CN"))
        self.assertEqual(again["reply"], reply["reply"])
        self.assertNotEqual(again["requestSha256"], reply["requestSha256"])

    def form(self, *shots):
        return {"handoff": handoff_text(self.note), "intent": encode(self.files["intent"]),
                "snapshot": encode(self.files["first"]), "followUps": [attachment(s) for s in shots]}

    def test_duplicate_readback_is_still_one_input_and_not_a_new_setting(self):
        same = snapshot(self.intent, sample.START)
        response = self.explain(self.form(same, same, snapshot(self.intent, sample.GOAL, 4)))
        self.assertEqual(response["settings"], ["TARGET", "BEFORE", "BEFORE", "TARGET"])
        self.assertEqual(response["reply"]["rows"][2]["duplicateOf"], 1)
        self.assertNotIn("settings", series._canonical(response["reply"]).decode())

    def test_later_match_cannot_hide_earlier_conflicts_or_a_bad_file(self):
        earlier = snapshot(self.intent, sample.START)
        later = snapshot(self.intent, sample.GOAL, 4)
        for form in (self.form(later, earlier), self.form(earlier, snapshot(self.intent, sample.GOAL), later),
                     self.form(earlier | {"target": self.intent["target"] | {"id": "d" * 32}}, later),
                     self.form(earlier | {"invalid": 0}, later)):
            response = self.explain(form)
            self.assertTrue(response["reply"]["issues"])
            self.assertEqual(response["settings"], [])
        mismatch = self.explain(self.form(later) | {"handoff": handoff_text(self.note | {"beforeVersion": "4"})})
        self.assertEqual(mismatch["settings"], [])
        self.assertEqual(mismatch["reply"]["reason"], "HANDOFF_RESULT_MISMATCH")

    def test_wrong_claim_and_rehashed_record_never_receive_settings(self):
        shot = snapshot(self.intent, sample.START)
        form = self.form(shot)
        record = self.explain(form)["reply"]
        record["rows"][-1]["currentVersion"] = "4"
        result = self.explain(self.receive(record, shot))
        self.assertEqual(result["reply"]["reason"], "RECORD_RECOMPUTATION_MISMATCH")
        self.assertEqual(result["settings"], [])

    def receive(self, record, shot):
        raw = series._canonical(record)
        files = [raw, *self.files.values(), canonical(shot)]
        return {"receive": {"recordSha256": sha256(raw).hexdigest(),
                            "handoffSha256": sha256(self.files["note"]).hexdigest(),
                            "files": [encode(f) for f in reversed(files)]}}

    def test_received_and_extended_record_match_the_replayed_order_without_rereading(self):
        shot = snapshot(self.intent, sample.START)
        record = self.explain(self.form(shot))["reply"]
        form = self.receive(record, shot)
        receipt = self.explain(form)
        self.assertEqual(receipt["settings"], ["TARGET", "BEFORE"])
        self.assertEqual(receipt["reply"]["recordAction"], "MATCHED")
        form["receive"]["append"] = attachment(snapshot(self.intent, sample.GOAL, 4))
        with patch.object(web, "_decode", wraps=web._decode) as reads:
            result = web.explain_upload(canonical(form))
            self.assertEqual(reads.call_count, 6)
        self.assertEqual(result["settings"], ["TARGET", "BEFORE", "TARGET"])
        self.assertEqual(result["reply"]["recordAction"], "EXTENDED")
        self.assertEqual(result["reply"]["previous"], receipt["reply"])
        raw = series._canonical(result["reply"]["record"])
        self.assertEqual(sha256(raw).hexdigest(), result["reply"]["recordSha256"])
        form["receive"]["files"].pop()
        self.assertEqual(self.explain(form)["settings"], [])

    def test_summary_is_display_only_for_a_rechecked_handoff_and_a_supplement(self):
        path = self.temp / "later"
        data = canonical(snapshot(self.intent, sample.START))
        path.write_bytes(data)
        args = [str(self.temp / "intent"), "--handoff", str(self.temp / "note"), "--snapshot", str(self.temp / "first"),
                "--additional-snapshot", str(path), "--additional-snapshot-sha256", sha256(data).hexdigest(),
                "--print-handoff"]
        replies = []
        for language in (None, "zh-CN", "en-US"):
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = check.main(args + (["--summary", language] if language else []), investigate=True)
            self.assertEqual(code, 0)
            replies.append(stdout.getvalue())
            if language:
                self.assertEqual(stderr.getvalue().count("采集时的配置值" if language == "zh-CN" else "Value and description"), 2)
        self.assertEqual(len(set(replies)), 1)

    def test_v1_serialization_is_unchanged_and_read_once_per_slot(self):
        reads = []
        files = self.files | {"later": canonical(snapshot(self.intent, sample.START))}
        def read(name, maximum):
            reads.append(name)
            return files[name]
        expected = self.explain(self.form(snapshot(self.intent, sample.START)))["reply"]
        matches = []
        checked = series.review(self.note, "intent", "first", [("later", sha256(files["later"]).hexdigest())],
                                read_bytes=read, settings=matches)
        self.assertEqual(checked, expected)
        self.assertEqual(matches, ["TARGET", "BEFORE"])
        self.assertEqual(reads, ["intent", "first", "later"])


if __name__ == "__main__":
    unittest.main()
