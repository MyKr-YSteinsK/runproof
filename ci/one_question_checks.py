"""One question per synthetic note. The recording commands run here with a fake transport."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock, patch

from ci.offer_checks import command, response
from community.openjiuwen import ask_evidence, clarify
from community.openjiuwen.examples import one_answer
from demo import evidence_choice as cli
from integrations.openjiuwen.inquiry import budget, offer_run, one_question as questions, wire
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict

VERSION = "9db4af9943ad77fbe719251f05f97b220e9972d840923d4919f885a3cd0c36a1"


def reply(task, field, quote):
    raw = strict(response(None, task.number))
    raw["choices"][0]["message"]["tool_calls"][0]["function"] = {
        "name": questions.REQUEST, "arguments": canonical({"field": field, "quote": quote}).decode()}
    return canonical(raw)


class OneQuestionChecks:
    def test_one_question_projection_filters_other_fields_and_binds_the_full_shelf(self):
        scope, notes, catalog, _ = self.custodian()
        context = "d" * 64
        project = ask_evidence.one_question
        restricted = project(catalog, "station", context)
        self.assertEqual(restricted["fields"], ["station"])
        self.assertEqual(restricted["rows"], [[r[1]] for r in catalog["rows"]])
        self.assertEqual(restricted["limit"], 1)
        changed = deepcopy(catalog)
        changed["rows"][0][0] = "unknown"
        fresh = project(changed, "station", context)
        self.assertNotEqual(fresh["session"], restricted["session"])
        self.assertNotEqual(project(catalog, "station", "a" * 64)["session"], restricted["session"])
        self.assertEqual(fresh["rows"], restricted["rows"])
        _, public, _ = ask_evidence.start(scope, notes, restricted)
        previous = clarify.reply(clarify.decide(public), "value", "b")
        with self.assertRaisesRegex(ValueError, "STALE_ANSWER"):
            ask_evidence.resolve(scope, notes, fresh, lambda _: previous, Mock(side_effect=AssertionError))
        for change, field, pin in (({}, "other", context), ({"limit": 0}, "station", context),
                                   ({"limit": True}, "station", context), ({"fields": ["station"]}, "station", context),
                                   ({}, "station", None), ({}, "station", "0"*32)):
            with self.assertRaises(ValueError):
                project(catalog | change, field, pin)
        forbid = Mock(side_effect=AssertionError)
        for limit in range(3):
            table = project(catalog | {"limit": limit}, None, context)
            self.assertEqual(table["rows"], [[None]] * len(notes))
            stopped, data = ask_evidence.resolve(scope, notes, table, forbid, forbid)
            self.assertIsNone(data)
            self.assertEqual(stopped["selection"]["reads"], 0)

    def test_one_question_separate_clerk_example_withholds_the_substituted_snapshot(self):
        cmd = [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(Path(one_answer.__file__).resolve())]
        proc = subprocess.run(cmd, cwd=self.root, capture_output=True, timeout=55)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = strict(proc.stdout)
        self.assertEqual([r["status"] for r in rows], ["MATCH"] + ["SKIPPED"]*5 + ["WRONG_FILE"])
        self.assertEqual([r["asked"] for r in rows], [["period"], ["period"], [], [], ["period"], ["period"], ["period"]])
        self.assertEqual([r["reads"] for r in rows], [1, 0, 0, 0, 0, 0, 1])
        self.assertEqual([r["missing"] for r in rows], [0, 1, 1, 1, 1, 1, 1])
        self.assertTrue(all(not r["writes_authorized"] for r in rows))

    def test_one_question_only_a_synthetic_note_reaches_the_model(self):
        info = command(self, 0, "protocol", "--one-question")
        self.assertEqual(info["protocol_sha256"], VERSION)
        self.assertEqual(digest(info["protocol"]), VERSION)
        self.assertEqual(info["provider_requests"], 0)
        self.assertEqual(len(info["prompts"]), 24)
        self.assertEqual(len({digest(p) for p in info["prompts"]}), 24)
        for task, payload in zip(questions.tasks(), info["prompts"], strict=True):
            self.assertEqual(payload["messages"], [
                {"role": "system", "content": questions.SYSTEM},
                {"role": "user", "content": canonical({"note": task.note}).decode()}])
            self.assertEqual(len(payload["tools"]), 1)
            self.assertLessEqual(len(canonical(payload)) + 1024, wire.INPUT)
        with self.assertRaisesRegex(ValueError, "UNKNOWN_PROTOCOL"):
            offer_run.catalogue(one=True, cite=True)

    def test_one_question_record_each_reply_once_including_invalid_and_wrong_advice(self):
        root, batch = self.root.resolve(), budget.batch
        pin = budget.initialize({"total_fen": 47, "floor_fen": 1, "rates_nano": list(budget.RATES),
                                 "days_fen": {budget.today(): 47}}, root=root)
        calls = []
        cash = [0]

        def send(body, event):
            task = questions.tasks()[len(calls)]
            self.assertEqual(body, canonical(task.payload()))
            calls.append(task.number)
            event("POST_WRITTEN", {})
            event("HTTP_RESPONSE", {"status": 200})
            if task.number == 1:
                return response(3, task.number)
            field = {2: "wrong", 4: "station"}.get(task.number, task.available)
            return reply(task, field, "made up" if task.number == 3 else task.note)

        def offline(key, count):
            return batch(key, count, root=root, sender=send, balance=lambda: cash[0])

        def sample(first, name, code, version=VERSION):
            return command(self, code, "live", "--one-question", "--first", first, "--max-requests", 8,
                           "--budget-pin", pin, "--protocol-sha256", version, "--out", root / ".local" / name)

        with patch.object(cli.files, "ROOT", root), patch.object(budget, "batch", offline), \
                patch.object(wire.api, "_configured_sender", side_effect=AssertionError):
            self.assertEqual(sample(1, "low", 3)["reason"], "LOW_BALANCE")
            cash[0] = budget.CNY
            self.assertEqual(sample(1, "different", 3, "0" * 64)["reason"], "WRONG_PIN")
            self.assertEqual(sample(18, "overflow", 3)["reason"], "BATCH_RANGE")
            self.assertEqual(calls, [])
            groups = []
            for first in (1, 9, 17):
                result = sample(first, str(first), 0)
                self.assertEqual((result["requests"], result["saved"]), (8, 8))
                groups.extend(["--batch", result["folder"]])
            self.assertEqual(sample(1, "again", 3)["reason"], "ALREADY_ASKED")
            self.assertEqual(calls, list(range(1, 25)))
            out = root / ".local" / "merged.json"
            self.assertEqual(command(self, 3, "combine", "--one-question", *groups[2:], "--out", out)["reason"],
                             "INCOMPLETE_TRIAL")
            result = command(self, 0, "combine", "--one-question", *groups, "--out", out)
            merged = strict(out.read_bytes())
            self.assertEqual(result["sha256"], digest(merged))
            self.assertFalse(merged["issuer_verified"])
            rows = merged["answers"]
            self.assertEqual([r["rejection"] for r in rows[:3]], list(questions.REJECTIONS))
            self.assertTrue(all(r["advice"] is None for r in rows[:3]))
            self.assertEqual(rows[3]["advice"]["field"], "station")
            self.assertEqual(questions.tasks()[3].available, "batch")
            rows[3]["advice"]["quote"] = questions.tasks()[2].note
            with self.assertRaisesRegex(ValueError, "QUESTION_QUOTE"):
                offer_run.archive(rows, one=True)
