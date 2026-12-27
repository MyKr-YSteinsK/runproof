"""Replay known contacts and compare new questions with a completely separate per-route run."""
from pathlib import Path
from unittest.mock import patch

from ci import refund_relay_checks as relay, test_timeout_experiment as sessions
from community.openjiuwen import refund_ledger as ledger
from demo import refund_scenarios as scenarios, refund_trial as cli
from integrations.openjiuwen import answer_trial as client
from integrations.openjiuwen.inquiry import refund_consult as consult, refund_sheet as sheet
from integrations.openjiuwen.inquiry import refund_supplement as supplement, refund_trial as trial
from integrations.openjiuwen.inquiry.sources import canonical, digest


def replies(paper, rule="operator-first"):
    return client.answer(paper, rule)[0]


def change(paper, action, new):
    modified = replies(paper)
    record = next(x for x in modified["answers"] if x["action"] == action)
    record["action"] = new
    return modified


def start(host, rule="operator-first", nonce="a"):
    waiting = {}
    initial = host.assess(replies(host.questions(), rule), example=False, waiting=waiting)
    return supplement.Supplement(initial, waiting, nonce * 32)


class SupplementChecks:
    @classmethod
    def corpus(cls):
        if not hasattr(cls, "_supplements"):
            sources = {cls.original.engine: {"case_sha256": cls.anchor, "source_sha256": cls.pin,
                                            "cell": cls.sample["cell"]}}
            models = [trial.Trial(sources, "4" * 32, full=True, every_step=b) for b in (False, True)]
            with ledger.verified_batch():
                # These two cells both rolled back. Identical observations have independent custodians.
                for cell in ("B-follow", "B-sequence"):
                    pair = scenarios.source_pair(cls.original, cell)
                    for n, preset in enumerate(scenarios.CONDITIONS, 1):
                        origin = {"source": cls.original.engine, "cell": cell, "condition": n, "offers": list(preset)}
                        exercise = scenarios.problem(pair, preset)
                        controls = scenarios.controls(exercise, digest(origin)[:32])
                        for host in models:
                            host.add(origin, exercise, controls)
            cls._supplements = models
        return cls._supplements

    def test_supplement_each_real_step_matches_both_ways_of_asking_and_no_future_facts_escape(self):
        results = []
        for host in self.corpus():
            with ledger.verified_batch():
                activity = start(host)
                known = set(host.groups)
                while activity.pending:
                    before = activity.record()
                    page = before["rounds"][-1]
                    keys = set(page["groups"])
                    self.assertTrue(keys.isdisjoint(known))
                    known.update(keys)
                    open_cases = [c for c in before["cases"] if c["candidate"]["unseen"]]
                    self.assertEqual(len(open_cases), page["waiting"])
                    self.assertEqual(page["questions"], len(open_cases) if host.meta["every_step"] else len(keys))
                    for q in sheet.check_questions(activity.pending):
                        self.assertNotIn(self.anchor.encode(), canonical(q))
                        key = trial.signature(q)
                        self.assertIn(key, keys)
                        for n in page["groups"][key]["cases"]:
                            run = activity.waiting[n - 1]
                            self.assertNotEqual(run.session, q["session"])
                            self.assertEqual(trial.signature(run.prompt()), key)
                            self.assertEqual(q["turn"], 1 + len(run.steps))
                    activity.accept(replies(activity.pending))
                    self.assertEqual(activity.parent, digest(before))
                    self.assertIsNone(page["replies_sha256"])
                doc = activity.record()
                self.assertEqual((doc["state"], doc["summary"]["unseen"], len(doc["rounds"])), ("FINISHED", 0, 6))
                self.assertFalse(doc["writes_authorized"] or doc["provider_requests"] or doc["refund_attempts"])
                self.assertFalse(doc["issuer_verified"])
                for c, (_, example) in zip(doc["cases"], host.scenarios, strict=True):
                    direct = consult.Consultation(example, "9" * 32)
                    while not direct.outcome:
                        direct.choose(client.choose(direct.prompt()["view"], "operator-first"))
                    actual = c["candidate"]
                    self.assertEqual(actual["result"], direct.outcome)
                    self.assertEqual(actual["observed"], direct.record()["observed"])
                    self.assertEqual(actual["steps"], [
                        trial.step_info(step, trial.signature(step["prompt"])) for step in direct.steps])
                results.append(doc)
        self.assertLess(results[0]["summary"]["issued"], results[1]["summary"]["issued"])
        self.assertEqual([c["candidate"]["steps"] for c in results[0]["cases"]],
                         [c["candidate"]["steps"] for c in results[1]["cases"]])

    def test_supplement_same_next_facts_on_sibling_paths_cannot_accept_each_others_answers(self):
        host, _ = self.corpus()
        with ledger.verified_batch():
            a, b = start(host), start(host)
            original = a.record()
            a.accept(replies(a.pending))
            b.accept(change(b.pending, "hold", "retry"))
            self.assertEqual(a.parent, b.parent)
            self.assertEqual(a.parent, digest(original))
            self.assertGreater(b.record()["summary"]["retry_blocked"], 0)
            self.assertEqual(set(a.rounds[-1]["groups"]), set(b.rounds[-1]["groups"]))
            self.assertNotEqual(digest(a.pending), digest(b.pending))
            self.assertRaisesRegex(ValueError, "WRONG_PAPER", b.accept, replies(a.pending))

    def test_supplement_empty_receipts_alone_never_justify_repeating_the_refund(self):
        host, _ = self.corpus()
        with ledger.verified_batch():
            session = start(host, "receipts-first")
            while session.pending:
                reply = replies(session.pending, "receipts-first")
                for q, a in zip(session.pending["questions"], reply["answers"], strict=True):
                    seen = q["view"]["observations"]
                    if set(seen) == {"receipts"} and seen["receipts"]["rows"] == []:
                        a["action"] = "retry"
                session.accept(reply)
            doc = session.record()
            self.assertGreater(doc["summary"]["retry_blocked"], 0)
            self.assertFalse(doc["refund_attempts"])
            for c in doc["cases"]:
                candidate = c["candidate"]
                self.assertEqual(candidate["result"]["decision"], "hold")
                if candidate["result"]["reason"] == "RETRY_FORBIDDEN":
                    self.assertEqual(candidate["observed"]["reads"], ["receipts"])
            self.assertRaisesRegex(ValueError, "NOT_WAITING", session.accept, reply)

    def test_supplement_one_inconsistent_duplicate_invalidates_all_routes(self):
        _, host = self.corpus()
        with ledger.verified_batch():
            session = start(host)
            group = max(session.rounds[0]["groups"].values(), key=lambda row: len(row["numbers"]))
            self.assertGreater(len(group["numbers"]), 2)
            incoming = replies(session.pending)
            incoming["answers"][group["numbers"][0] - 1]["action"] = "retry"
            session.accept(incoming)
            doc = session.record()
            self.assertEqual((doc["state"], doc["summary"]["conflicts"]), ("CONFLICT", 1))
            self.assertEqual(doc["summary"]["not_projected"], len(host.scenarios))
            self.assertEqual(doc["summary"]["outcomes"], {})
            self.assertFalse(session.pending)
            self.assertTrue(doc["review"])
            self.assertTrue(all(c["candidate"] is None for c in doc["cases"]))

    def test_supplement_wrong_round_partial_reply_and_old_answers_leave_the_current_sheet_intact(self):
        with ledger.verified_batch():
            host, _ = self.corpus()
            a = start(host)
            original = replies(a.pending)
            a.accept(original)
            before = a.record()
            incomplete = replies(a.pending)
            incomplete["answers"].pop()
            for incoming in (original, incomplete, replies(host.questions()), replies(start(host, nonce="8").pending)):
                self.assertRaises(ValueError, a.accept, incoming)
                self.assertEqual(a.record(), before)
            self.assertRaisesRegex(ValueError, "NO_NEW_QUESTIONS", start, host, "by-evidence")

    def test_supplement_cli_verifies_each_member_and_rejects_mixed_or_changed_rules(self):
        local, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        host, _ = self.corpus()
        args = ["supplement", "--case", case, self.anchor]
        base = local / "base"
        with ledger.verified_batch(), patch.object(cli, "build", return_value=host):
            paper = host.questions()
            original = replies(paper)
            report = host.assess(original, example=False)
            base.mkdir()
            for name, data in cli.contents(report, paper, original).items():
                (base / name).write_bytes(data)
            command = [*args, "--trial", base, digest(report)]
            self.assertEqual(relay.call(3, *command, "--compare-with", "receipts-first")["reason"], "RULE_MISMATCH")
            first = relay.call(2, *command, "--compare-with", "operator-first", "--out", local / "one")
            self.assertEqual(first["state"], "WAITING")
            anchor = [first["folder"], first["supplement_sha256"]]
            page = cli.read_json(Path(first["questions"]).read_bytes())
            reply = replies(page)
            path = local / "answer.json"
            path.write_bytes(canonical(reply))
            advance = [*args, "--from", *anchor, "--answer", path, digest(reply)]
            self.assertEqual(relay.call(3, *advance, "--compare-with", "receipts-first")["reason"], "RULE_CHANGED")
            self.assertEqual(relay.call(3, *advance, "--out", Path(first["questions"]).parent / "nested")["reason"],
                             "OUTPUT_INSIDE_INPUT")
            second = relay.call(2, *advance, "--out", local / "two")
            self.assertEqual(second["parent_sha256"], anchor[1])
            verified = [*args, "--check", second["folder"], second["supplement_sha256"]]
            self.assertTrue(relay.call(2, *verified)["recomputed"])
            folder = Path(second["folder"])
            self.assertRaisesRegex(ValueError, "INSIDE_EVIDENCE", cli.files.destination, folder / "round-01/x", [])
            for rel in ("index.html", "base/index.html", "round-01/questions.json", "round-01/replies.json",
                        "round-02/questions.json", "supplement.json"):
                member = folder / rel
                raw = member.read_bytes()
                member.write_bytes(raw[:-1] + b"!")
                relay.call(3, *verified)
                member.write_bytes(raw)
            (folder / "round-02/wrong.json").write_bytes(b"{}")
            self.assertEqual(relay.call(3, *verified)["reason"], "SUPPLEMENT_FILES")

    def test_supplement_local_practice_marks_the_control_and_replays_without_an_external_participant(self):
        local, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        host, _ = self.corpus()
        command = ["supplement", "--case", case, self.anchor]
        with patch.object(cli, "build", return_value=host):
            saved = relay.call(2, *command, "--practice", "example-empty-retry", "--full", "--out", local / "demo")
            self.assertTrue(saved["practice"])
            self.assertGreater(saved["summary"]["retry_blocked"], 0)
            self.assertIsNone(saved["questions"])
            self.assertEqual(saved["state"], "FINISHED")
            again = relay.call(2, *command, "--check", saved["folder"], saved["supplement_sha256"])
            self.assertTrue(again["recomputed"] and again["practice"])
            self.assertEqual(again["summary"], saved["summary"])
            self.assertEqual(relay.call(3, *command, "--practice", "operator-first", "--compare-with",
                                        "receipts-first")["reason"], "PRACTICE_RULE")

    def test_supplement_tools_never_share_results_across_commands_or_reuse_mutated_dicts(self):
        raw = ledger.example(4000, "same")
        case = ledger.load_case(raw, ledger.digest(raw["register"]))
        with ledger.verified_batch() as calls:
            first = ledger.replay(case)
            self.assertEqual(calls, {"process_calls": 4, "reused": 0})
            original = canonical(first)
            first[0]["result"]["writes_authorized"] = True
            self.assertEqual(canonical(ledger.replay(case)), original)
            with patch.object(ledger.plugins, "checked_script", side_effect=ValueError("UNRECOGNIZED_PACKAGE")):
                self.assertRaisesRegex(ValueError, "UNRECOGNIZED_PACKAGE", ledger.replay, case)
            self.assertEqual(calls, {"process_calls": 4, "reused": 4})
        with ledger.verified_batch(fresh=True) as fresh:
            self.assertEqual(canonical(ledger.replay(case)), original)
            self.assertEqual(canonical(ledger.replay(case)), original)
            self.assertEqual(fresh, {"process_calls": 8, "reused": 0})
        with ledger.verified_batch() as next_call:
            self.assertEqual(canonical(ledger.replay(case)), original)
            self.assertEqual(next_call, {"process_calls": 4, "reused": 0})

    def test_supplement_cache_requires_the_verified_script_action_and_exact_payload_never_an_error(self):
        case = {"x": 1, "y": 2}
        tools = {k: ("refund", "rp_" + k, k) for k in ("match", "limits")}

        def query(data, seen):
            return ("match", data) if not seen else ("limits", data) if len(seen) == 1 else None

        def replay():
            return ledger.replay(case, tools=tools, query_for=query)

        good = {"status": "CHECKED", "writes_authorized": False, "review": False}
        bad = dict(good, writes_authorized=True)
        with ledger.verified_batch() as calls, patch.object(ledger, "plugin_bytes", return_value=b"v1") as code, \
                patch.object(ledger.plugins, "execute", side_effect=[bad] + [good] * 6):
            self.assertRaisesRegex(ValueError, "PLUGIN_RESULT", replay)
            replay()
            replay()
            self.assertEqual(calls, {"process_calls": 3, "reused": 2})
            case = {"y": 2, "x": 1}
            replay()
            code.return_value = b"v2"
            replay()
            self.assertEqual(calls, {"process_calls": 7, "reused": 2})
