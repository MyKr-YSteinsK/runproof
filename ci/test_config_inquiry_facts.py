"""Raw ConfigCenter investigation, with and without a real local transaction."""
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import config_inquiry as cli, config_save_case as case, config_save_fixture as fixture
from integrations.config_center import inquiry_facts as facts, save_evidence as evidence
from integrations.openjiuwen.inquiry.sources import canonical


class FactsTests(unittest.TestCase):
    def setUp(self):
        self.intent, _ = fixture.inputs("e" * 32)
        self.shot = {"schema": evidence.SNAPSHOT, "operation": self.intent["operation"],
                     "target": self.intent["target"], "historyCount": 2, "namespaceRevision": 3,
                     "originalHistory": self.intent["desired"], "current": fixture.state(3, *fixture.START),
                     "receipt": {"status": "MATCHING_RECEIPT", "result": self.intent["desired"]}}

    def test_selector_observes_only_requested_facts_and_cannot_alter_them(self):
        views = []

        def select(view):
            self.assertFalse(judge.called)
            views.append(deepcopy(view))
            choice = facts.choose(view)
            view["request"].clear()
            view["observations"].clear()
            return choice

        with patch.object(evidence, "inspect_save", wraps=evidence.inspect_save) as judge:
            result = facts.run_case(self.intent, self.shot, select=select)
        judge.assert_called_once()
        self.assertEqual([list(view["observations"]) for view in views],
                         [[], ["current"], ["current", "receipt"], ["current", "receipt", "history"]])
        for hidden in ("banner", "settingsSha256", "green", "transaction", "verdict", "source_sha256",
                       self.intent["operation"]["number"], self.intent["desired"]["settingsSha256"]):
            self.assertNotIn(hidden, json.dumps(views))
        self.assertEqual(result["decision"], "confirmed")
        self.assertEqual(result["steps"][0]["result"]["content"], result["request"]["before"]["content"])
        self.assertEqual(result["verdict"]["currentVersion"], 3)

    def test_bad_advice_cannot_override_the_verifier_even_after_all_reads(self):
        for actions, reason in [(["confirmed"], "INCOMPLETE_INQUIRY"), (["retry"], "RETRY_FORBIDDEN"),
                                ([*facts.READS, "confirmed"], "UNSUPPORTED_PROPOSAL")]:
            sequence = iter(actions)
            result = facts.run_case(self.intent, self.shot | {"receipt": None}, select=lambda _: next(sequence))
            self.assertEqual((result["decision"], result["reason"]), ("hold", reason))
            self.assertFalse(result["writes_authorized"])
        with self.assertRaisesRegex(ValueError, "DUPLICATE_READ"):
            facts.run_case(self.intent, self.shot, select=lambda _: "receipt")
        with self.assertRaisesRegex(ValueError, "UNKNOWN_ACTION"):
            facts.run_case(self.intent, self.shot, select=lambda _: "save")

    def test_proven_rollback_contradiction_and_unavailable_or_foreign_snapshot(self):
        rollback = {"kind": evidence.ROLLBACK_KIND, "httpStatus": 500, "serverLogSha256": "e" * 64}
        reverted = self.shot | {"rollback": rollback, "receipt": None, "current": self.intent["before"],
                                "originalHistory": None}
        self.assertEqual(facts.run_case(self.intent, reverted)["decision"], "rolled_back")
        for shot in (None, self.shot | {"rollback": rollback}, self.shot | {"current": None},
                     self.shot | {"current": fixture.state(2, *fixture.START)},
                     self.shot | {"historyCount": 0},
                     self.shot | {"operation": self.intent["operation"] | {"number": "OTHER"}}):
            result = facts.run_case(self.intent, shot)
            self.assertEqual((result["decision"], result["verdict"]["status"]), ("hold", "NEEDS_REVIEW"))

    def test_replay_refuses_wrong_source_forged_observation_incomplete_and_extra_step(self):
        original = facts.run_case(self.intent, self.shot)
        self.assertEqual(facts.recheck(self.intent, self.shot, original), original)
        early_stop = facts.run_case(self.intent, self.shot, select=lambda _: "hold")
        with self.assertRaisesRegex(ValueError, "POLICY_MISMATCH"):
            facts.recheck(self.intent, self.shot, early_stop, policy=facts.choose)
        wrong = deepcopy(original)
        wrong["steps"][0]["result"]["content"] = "B"
        for trace in [wrong, original | {"steps": original["steps"][:-1]},
                      original | {"steps": original["steps"] * 2}, original | {"writes_authorized": True}]:
            with self.assertRaises(ValueError):
                facts.recheck(self.intent, self.shot, trace)
        with self.assertRaisesRegex(ValueError, "FACT_TRACE_MISMATCH"):
            facts.recheck(self.intent, self.shot | {"historyCount": 1}, original)


class FactsCommandTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.local = root / ".local"
        self.enterContext(patch.object(case, "ROOT", root))
        self.enterContext(patch.object(case.imports, "_config_source", side_effect=AssertionError("answer leak")))

    def call(self, code, *args):
        out = StringIO()
        with redirect_stdout(out):
            actual = cli.main([str(arg) for arg in args])
        self.assertEqual(code, actual, out.getvalue())
        return json.loads(out.getvalue())

    def test_one_actual_dispatch_no_replay_or_database_on_reopen(self):
        with patch.object(fixture, "change", wraps=fixture.change) as updates:
            result = self.call(0, "start", "--after", "restore")
            self.assertEqual(updates.call_count, 2)
            self.assertNotEqual(*[call.args[1] for call in updates.call_args_list])
            self.assertEqual(result["controller"]["original_sends"], 1)
            self.assertEqual(result["controller"]["retry"]["decision"], "REFUSED")
        with (patch("sqlite3.connect", side_effect=AssertionError("opened database")),
              patch("subprocess.Popen", side_effect=AssertionError("worker"))):
            checked = self.call(0, "verify", result["folder"], result["report_sha256"])
            self.assertEqual(checked, result)
            self.call(3, "verify", result["folder"], "0" * 64)
            self.call(3, "start", "--out", result["folder"])
            self.call(3, "start", "--out", Path(result["folder"]) / "nested")
            path = Path(result["folder"]) / "snapshot.json"
            path.write_bytes(path.read_bytes() + b" ")
            self.assertEqual(self.call(3, "verify", result["folder"], result["report_sha256"])["reason"],
                             "FILE_DIGEST_MISMATCH")

    def test_same_target_no_receipt_needs_supplement_and_wrong_request_is_rejected(self):
        first = self.call(2, "start", "--receipt", "missing", "--after", "keep")
        folder = Path(first["folder"])
        self.assertEqual(first["request"]["desired"]["content"], first["steps"][0]["result"]["content"])
        self.assertEqual(first["proposal"], "hold")
        self.assertEqual(first["unchecked"], ["history"])
        args = ["review", "--intent", folder / "intent.json", first["files"]["intent.json"]]
        missing = self.call(2, *args)
        self.assertEqual(missing["verdict"]["reason"], "READBACK_UNAVAILABLE")
        args.extend(["--snapshot", folder / "snapshot.json", first["files"]["snapshot.json"], "--supplement"])
        with patch("sqlite3.connect", side_effect=AssertionError("opened database")):
            checked = self.call(0, *args, *first["supplement"])
            self.assertTrue(checked["supplement_checked"])
            self.assertEqual(checked["verdict"]["originalVersion"], 2)
            self.call(0, "verify", checked["folder"], checked["report_sha256"])
            self.call(2, "verify", folder, first["report_sha256"])
            extra = json.loads(Path(first["supplement"][0]).read_bytes())
            for change, reason in [({"operation": extra["operation"] | {"number": "OTHER"}}, "WRONG_SUPPLEMENT_SOURCE"),
                                   ({"current": fixture.state(3, *fixture.START)}, "CONFLICTING_SUPPLEMENT")]:
                path = self.local / (reason + ".json")
                path.write_bytes(canonical(extra | change))
                pin = sha256(path.read_bytes()).hexdigest()
                self.assertEqual(self.call(3, *args, path, pin)["reason"], reason)
