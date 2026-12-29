"""Ask about exactly one of several permitted topics. No network, writes or real model account."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock, patch

from ci.offer_checks import command, response
from community.openjiuwen import ask_evidence, clarify
from community.openjiuwen.examples import one_answer
from demo import evidence_choice as cli
from integrations.openjiuwen.inquiry import budget, offer_run, one_question, question_range as topics, wire
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict

VERSION = "b8a74c6cbe9bd288781abb7ecee4e0db358ac6446f85f51d1a79d5e7da393e75"


def answer(task, values):
    obj = strict(response(None, task.number))
    obj["choices"][0]["message"]["tool_calls"][0]["function"] = {
        "name": topics.REQUEST, "arguments": canonical(values).decode()}
    return canonical(obj)


class RangeChecks:
    def test_range_config_explanation_uses_approved_aggregates_and_reports_stops(self):
        command = [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(Path(one_answer.__file__).resolve())]
        explained = subprocess.run([*command, "--choose", "--explain"], cwd=self.root, capture_output=True,
                                   encoding="utf-8", timeout=55)
        self.assertEqual(explained.returncode, 0, explained.stderr)
        lines = explained.stdout.splitlines()
        self.assertEqual(len(lines), 6)
        self.assertIn("Ask about period.", lines[0])
        self.assertIn("environment 0, period 1", lines[0])
        self.assertIn("Ask about environment.", lines[1])
        self.assertIn("environment 1, period 0", lines[1])
        self.assertIn("no approved field could single out a snapshot", lines[2])
        self.assertIn("no field was approved", lines[3])
        self.assertIn("declined to answer", lines[4])
        self.assertIn("did not match the request and was withheld", lines[5])
        for line, status, reads in zip(lines, ["MATCH", "MATCH", "SKIPPED", "SKIPPED", "SKIPPED", "WRONG_FILE"],
                                       [1, 1, 0, 0, 0, 1], strict=True):
            self.assertTrue(line.endswith(f"{status}. Files read {reads}. No writes authorized."))
        self.assertNotRegex(explained.stdout, r"owner|person\d|\b(?:east|west|am|pm)\b|[a-f0-9]{32}")
        bad = subprocess.run([*command, "--explain"], cwd=self.root, capture_output=True, timeout=55)
        self.assertEqual(bad.returncode, 2)
        self.assertIn(b"--explain requires --choose", bad.stderr)
        self.assertFalse(bad.stdout)

    def test_range_config_worker_sees_only_permitted_columns_and_rechecks_the_original(self):
        seen = []

        def choose(public):
            self.assertNotIn("person", canonical(public).decode())
            self.assertNotIn("owner", public["fields"])
            self.assertNotIn("snapshot", canonical(public).decode())
            self.assertLessEqual(len(public["answers"]), 1)
            seen.append(list(public["fields"]))
            return clarify.decide(public)

        with patch.object(clarify, "decide", wraps=clarify.decide) as local, \
                patch.object(one_answer.demo, "worker", side_effect=choose):
            decisions = one_answer.choose_example()
        self.assertTrue(local.called)
        for call in local.call_args_list:
            self.assertNotIn("owner", call.args[0]["fields"])
            self.assertNotIn("person", canonical(call.args[0]).decode())
        self.assertEqual(len(seen), 10)
        self.assertIn(["withheld"], seen)
        self.assertEqual([d["answer"] for d in decisions], ["pm", "east", None, None, "refused", "pm"])
        self.assertEqual([d["reads"] for d in decisions], [1, 1, 0, 0, 0, 1])
        self.assertEqual([d["missing"] for d in decisions], [0, 0, 1, 1, 1, 1])
        self.assertTrue(all(not d["writes_authorized"] for d in decisions))
        cmd = [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(Path(one_answer.__file__).resolve()), "--choose"]
        child = subprocess.run(cmd, cwd=self.root, capture_output=True, timeout=55)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(strict(child.stdout), decisions)

    def test_range_same_permissions_different_catalogue_different_question(self):
        scope, notes, catalog, original = self.custodian()
        for length, field, reply, index in [(3, "channel", "shop", 3), (6, "station", "b", 5)]:
            rows = catalog["rows"]
            shelf = catalog | {"rows": [rows[0], rows[1], rows[3]] if length == 3 else rows}
            project = ask_evidence.question_range
            table = project(shelf, ["station", "channel"], "b" * 64)
            self.assertEqual(table, project(shelf, ["channel", "station"], "b" * 64))
            seen = []

            def choose(public):
                self.assertEqual(public["limit"], 1)
                self.assertEqual(public["fields"], ["channel", "station"])
                self.assertEqual(public["rows"], [r[:2] for r in shelf["rows"]])
                return clarify.decide(public)

            def respond(step):
                seen.append(step["field"])
                return clarify.reply(step, "value", reply)

            opened = Mock(return_value=original)
            proof, raw = ask_evidence.resolve(scope, notes[:length], table, respond, opened, chooser=choose)
            self.assertEqual(seen, [field])
            opened.assert_called_once_with(index)
            self.assertEqual(raw, original)
            self.assertEqual(proof["selection"]["status"], "MATCH")
            self.assertFalse(proof["selection"]["writes_authorized"])

    def test_range_hidden_column_binds_reply_but_cannot_become_a_follow_up(self):
        scope, notes, catalog, _ = self.custodian()
        allowed = ["channel", "station"]
        context = "d" * 64
        project = ask_evidence.question_range
        before = project(catalog, allowed, context)
        _, state, _ = ask_evidence.start(scope, notes, before)
        step = clarify.decide(state)
        unused = Mock(side_effect=AssertionError)
        wrong = deepcopy(catalog)
        wrong["rows"][0][-1] = "eve"
        for table in (project(wrong, allowed, context), project(catalog, allowed, "e"*64),
                      project(catalog, ["station"], context), ask_evidence.one_question(catalog, "station", context)):
            self.assertNotEqual(before["session"], table["session"])
            with self.assertRaisesRegex(ValueError, "STALE_ANSWER"):
                ask_evidence.resolve(scope, notes, table, lambda _: clarify.reply(step, "value", "b"), unused)
        for kind, value in (("refused", None), ("unavailable", None), ("value", "a"), ("value", "absent")):
            respond = Mock(return_value=clarify.reply(step, kind, value))
            result, raw = ask_evidence.resolve(scope, notes, before, respond, unused)
            self.assertEqual(respond.call_count, 1)
            self.assertIsNone(raw)
            self.assertEqual(result["selection"]["reads"], 0)
        none = project(catalog, [], context)
        self.assertEqual(none["rows"], [[None]] * 6)
        for table in (none, project(catalog, ["channel"], context)):
            self.assertIsNone(ask_evidence.resolve(scope, notes, table, unused, unused)[1])
        for bad in ("station", [None], None, ["station", "station"], ["extra"], [True], [["channel"]]):
            with self.assertRaisesRegex(ValueError, "UNAVAILABLE_FIELD"):
                project(catalog, bad, context)
        with self.assertRaisesRegex(ValueError, "UNAVAILABLE_FIELD"):
            project(catalog | {"limit": 0}, allowed, context)

    def test_range_protocol_sends_only_one_note_and_no_answer_key(self):
        info = command(self, 0, "protocol", "--question-range")
        self.assertEqual(info["protocol_sha256"], VERSION)
        self.assertEqual(digest(info["protocol"]), VERSION)
        self.assertEqual(info["provider_requests"], 0)
        old = {q.note for q in one_question.tasks()}
        self.assertEqual(len(set(digest(p) for p in info["prompts"])), 24)
        for task, payload in zip(topics.tasks(), info["prompts"], strict=True):
            self.assertNotIn(task.note, old)
            self.assertEqual(payload["messages"], [{"role": "system", "content": topics.SYSTEM},
                             {"role": "user", "content": canonical({"note": task.note}).decode()}])
            self.assertLessEqual(len(canonical(payload)) + 1024, wire.INPUT)
            self.assertEqual([t["function"]["name"] for t in payload["tools"]], [topics.REQUEST])
            advice = {"fields": list(task.available), "quote": task.note}
            self.assertEqual(task.response(answer(task, advice)), advice)
        with self.assertRaisesRegex(ValueError, "UNKNOWN_PROTOCOL"):
            offer_run.question_set(one=True, ranges=True)

    def test_range_reject_malformed_scope_and_keep_a_wrong_but_literal_proposal(self):
        task = topics.tasks()[0]
        for value in (None, "station", ["station", "channel"], ["channel", "channel"], ["site"], ["none"],
                      [True], [[]]):
            raw = answer(task, {"fields": value, "quote": task.note})
            self.assertIsNone(task.response(raw))
            self.assertEqual(task.rejection(raw), "QUESTION_FIELD")
        for bad in ({"fields": [], "quote": task.note, "value": "b"}, {"field": "station", "quote": task.note}):
            self.assertIsNone(task.response(answer(task, bad)))
        self.assertEqual(task.response(answer(task, {"fields": [], "quote": task.note}))["fields"], [])
        raw = answer(task, {"fields": ["batch"], "quote": task.note})
        self.assertEqual(task.response(raw)["fields"], ["batch"])
        self.assertNotIn("batch", task.available)

    def test_range_offline_collect_and_reconcile_each_response_once(self):
        root, factory = self.root.resolve(), budget.batch
        pin = budget.initialize({"total_fen": 47, "floor_fen": 1, "rates_nano": list(budget.RATES),
                                 "days_fen": {budget.today(): 47}}, root=root)
        sent = []
        balance = 0

        def send(body, event):
            task = topics.tasks()[len(sent)]
            self.assertEqual(body, canonical(task.payload()))
            sent.append(task.number)
            event("POST_WRITTEN", {})
            event("HTTP_RESPONSE", {"status": 200})
            if task.number == 1:
                return response(1, 1)
            return answer(task, {"fields": ["other"] if task.number == 2 else list(task.available),
                                 "quote": "fabricated" if task.number == 3 else task.note})

        def offline(key, count):
            return factory(key, count, root=root, sender=send, balance=lambda: balance)

        def sample(first, name, code):
            return command(self, code, "live", "--question-range", "--first", first, "--max-requests", 8,
                           "--budget-pin", pin, "--protocol-sha256", VERSION, "--out", root / ".local" / name)

        with patch.object(cli.files, "ROOT", root), patch.object(budget, "batch", offline), \
                patch.object(wire.api, "_configured_sender", side_effect=AssertionError):
            self.assertEqual(sample(1, "low", 3)["reason"], "LOW_BALANCE")
            self.assertEqual(sent, [])
            balance = budget.CNY
            groups = []
            for first in (1, 9, 17):
                result = sample(first, str(first), 0)
                self.assertEqual((result["requests"], result["saved"]), (8, 8))
                groups += ["--batch", result["folder"]]
            self.assertEqual(sample(1, "repeat", 3)["reason"], "ALREADY_ASKED")
            self.assertEqual(sent, list(range(1, 25)))
            out = root / ".local" / "choices.json"
            result = command(self, 0, "combine", "--question-range", *groups, "--out", out)
            saved = strict(out.read_bytes())
            self.assertEqual(result["sha256"], digest(saved))
            self.assertEqual(saved["schema"], topics.SCHEMA)
            self.assertEqual([v["rejection"] for v in saved["answers"][:3]], list(one_question.REJECTIONS))
            self.assertFalse(saved["issuer_verified"] or saved["writes_authorized"])
            with self.assertRaises(ValueError):
                offer_run.archive(saved["answers"], one=True)
            bad = deepcopy(saved["answers"])
            bad[3]["meter"] = bad[4]["meter"]
            with self.assertRaises(ValueError):
                offer_run.archive(bad, ranges=True)
