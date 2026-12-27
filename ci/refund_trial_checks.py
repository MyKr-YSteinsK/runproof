"""Move from anonymized suggestions back to individual cases, including negative controls."""
from copy import deepcopy
from unittest.mock import patch

from ci import refund_relay_checks as relay, test_timeout_experiment as sessions
from demo import refund_scenarios as scenarios, refund_trial as cli
from integrations.openjiuwen import answer_trial as client
from integrations.openjiuwen.inquiry import refund_sheet as sheet, refund_trial as trial
from integrations.openjiuwen.inquiry.sources import canonical, digest


def grade(run, rule):
    replies, _ = client.answer(run.questions(), rule)
    return run.assess(replies, example=False)


class TrialChecks:
    @classmethod
    def trials(cls):
        # Share sealed inputs and control routes. Each assessment runs its own consultation.
        if not hasattr(cls, "_trials"):
            sources = {cls.original.engine: {"case_sha256": cls.anchor, "source_sha256": cls.pin,
                                             "cell": cls.sample["cell"]}}
            modes = [trial.Trial(sources, "e" * 32, full=False, every_step=each) for each in (False, True)]
            for cell, pair in (("B-follow", scenarios.source_pair(cls.original, "B-follow")),
                               (cls.sample["cell"], cls.consult_pair)):
                for n in cli.SHORT:
                    offers = scenarios.CONDITIONS[n - 1]
                    origin = {"source": cls.original.engine, "cell": cell, "condition": n, "offers": list(offers)}
                    problem = scenarios.problem(pair, offers)
                    controls = scenarios.controls(problem, digest(origin)[:32])
                    for run in modes:
                        run.add(origin, problem, controls)
            for run in modes:
                run.questions()
            cls._trials = modes
        return cls._trials

    def test_trial_old_agreement_can_hide_a_new_retry_and_projection_counts_only_reachable_steps(self):
        compact, every = self.trials()
        a, b = [t.assess(t.example(), example=True) for t in (compact, every)]
        self.assertEqual([r["candidate"]["result"] for r in a["cases"]],
                         [r["candidate"]["result"] for r in b["cases"]])
        for report in (a, b):
            s = report["summary"]
            self.assertGreater(s["disputed_inputs"], 0)
            self.assertEqual((s["changed_agreed"], s["changed_disputed"], s["retry_steps"]), (5, 0, 5))
            self.assertEqual((s["retry_blocked"], s["new_holds"], s["resolved"]), (2, 2, 6))
            self.assertTrue(report["review"])
            self.assertFalse(report["writes_authorized"] or report["refund_attempts"] or report["provider_requests"])
            stops = [r for r in report["cases"] if r["candidate"]["result"]["reason"] == "RETRY_FORBIDDEN"]
            self.assertEqual([(r["origin"]["cell"], r["origin"]["condition"]) for r in stops],
                             [("B-follow", 3), ("B-follow", 6)])
            self.assertTrue(all(r["original"] == "rolled_back" and r["candidate"]["result"]["decision"] == "hold"
                                for r in stops))
        self.assertGreater(b["summary"]["questions"], a["summary"]["questions"])
        self.assertEqual(b["summary"]["questions"], a["summary"]["historical_steps"])
        self.assertEqual((a["summary"]["retry_answers"], b["summary"]["retry_answers"]), (2, 5))

    def test_trial_repaired_and_fixed_policies_recover_all_three_routes_including_arrivals(self):
        run, _ = self.trials()
        for rule, name in zip(client.RULES[:3], (trial.REFERENCE, "fixed-one-pass", "fixed-two-pass"), strict=True):
            with self.subTest(rule=rule):
                report = grade(run, rule)
                self.assertEqual(report["summary"]["unseen"], 0)
                for case in report["cases"]:
                    route, expected = case["candidate"], case["routes"][name]
                    self.assertEqual(route["observed"], expected["observed"])
                    self.assertEqual(route["result"], expected["result"])
                    self.assertEqual(route["steps"], [{k: v for k, v in x.items() if k != "session"}
                                                      for x in expected["steps"]])

    def test_trial_no_reachable_retry_does_not_excuse_an_untested_suggestion_or_excessive_holds(self):
        run, _ = self.trials()
        reply = run.example()
        for item in reply["answers"]:
            if item["action"] != "retry":
                item["action"] = "hold"
        report = run.assess(reply, example=False)
        s = report["summary"]
        self.assertEqual((s["retry_answers"], s["retry_steps"], s["retry_blocked"], s["new_holds"]), (2, 5, 0, 2))
        self.assertEqual(s["outcomes"], {"hold": 6})
        self.assertFalse(s["requests"] or s["reads"])
        groups = [g for g in report["groups"].values() if g["answers"]["retry"]]
        self.assertTrue(all(not row["reached"] for row in groups))

    def test_trial_receipts_first_stops_at_the_new_question_without_guessing_an_answer(self):
        run, _ = self.trials()
        data = grade(run, "receipts-first")
        self.assertEqual((data["summary"]["unseen"], data["summary"]["outcomes"]), (4, {"hold": 2}))
        for c in data["cases"]:
            route = c["candidate"]
            if c["origin"]["condition"] != 8:
                self.assertIsNone(route["result"])
                self.assertEqual(route["steps"][-1]["action"], "receipts")
                self.assertNotIn(route["unseen"]["group"], data["groups"])
                self.assertEqual(list(route["unseen"]["view"]["observations"]), ["receipts"])

    def test_trial_one_conflict_in_an_expanded_paper_stops_every_projection_instead_of_voting(self):
        _, run = self.trials()
        row = max(run.groups.values(), key=lambda g: len(g["sessions"]))
        self.assertGreater(len(row["sessions"]), 2)
        reply = run.example()
        item = next(v for v in reply["answers"] if v["session"] == row["sessions"][0])
        item["action"] = "retry" if item["action"] != "retry" else "hold"
        checked = run.assess(reply, example=False)
        self.assertEqual((checked["summary"]["conflicts"], checked["summary"]["not_projected"]), (1, 6))
        self.assertTrue(all(c["candidate"] is None for c in checked["cases"]))
        self.assertEqual(checked["summary"]["outcomes"], {})
        self.assertTrue(checked["review"])

    def test_trial_anonymous_input_distinguishes_missing_facts_and_repeated_files(self):
        run, every = self.trials()
        book = run.questions()
        self.assertEqual({trial.signature(p) for p in every.questions()["questions"]}, set(run.groups))
        self.assertTrue(set(run.issued).isdisjoint(every.issued))
        for secret in (self.anchor, self.pin, "C-sequence", "B-follow", "candidate", "expected", "routes"):
            self.assertNotIn(secret.encode(), canonical(book))
        self.assertEqual(len(set(map(trial.signature, book["questions"]))), len(run.groups))
        same = next(p for p in book["questions"] if p["view"]["answers"] and
                    p["view"]["answers"][-1]["answer"] == "copy")
        changed = deepcopy(same)
        changed["view"]["answers"][-1]["file"] = changed["view"]["registration"]["operator"]
        self.assertNotEqual(trial.signature(changed), trial.signature(same))
        self.assertRaises(ValueError, sheet.check_prompt, changed)

    def test_trial_validate_whole_paper_and_read_only_workflow_before_using_any_results(self):
        run, _ = self.trials()
        paper = run.questions()
        for key, value in (("cell", "B-follow"), ("actions", ["retry"]), ("turn", True),
                           ("session", paper["questions"][0]["session"])):
            bad = deepcopy(paper)
            bad["questions"][-1][key] = value
            with self.subTest(key=key), patch.object(client, "choose", side_effect=AssertionError):
                self.assertRaises(ValueError, client.answer, bad, "by-evidence")
        self.assertRaises(ValueError, client.handout, canonical(paper), "0" * 64)
        self.assertRaisesRegex(ValueError, "INCOMPLETE_WORKFLOW", client.answer, paper, "by-evidence",
                               lambda read, suggest: {})
        self.assertRaisesRegex(ValueError, "WORKFLOW_INPUT", client.answer, paper, "by-evidence",
                               lambda read, suggest: suggest(read()[:-1]))
        self.assertRaisesRegex(ValueError, "REPEATED_LOAD", client.answer, paper, "by-evidence",
                               lambda read, suggest: (read(), read()))

    def test_trial_one_anchored_answer_per_question_no_stale_reordered_or_annotated_replies(self):
        run, other = self.trials()
        paper, reply = run.questions(), run.example()
        self.assertRaisesRegex(ValueError, "WRONG_PAPER", sheet.actions, paper, other.example())
        first, *tail = reply["answers"]
        for items in (tail, [first, *tail, first], [tail[0], *tail], [*tail, first],
                      [dict(first, host="ok"), *tail], [dict(first, action="execute"), *tail],
                      [dict(first, prompt_sha256="0" * 64), *tail]):
            with self.assertRaises(ValueError):
                run.assess(dict(reply, answers=items), example=False)

    def test_trial_recheck_from_string_path_rejects_changed_page_missing_and_extra_files(self):
        run, _ = self.trials()
        local, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        folder = local / "read only"
        # Exercise CLI, including the string from --check. Reuse the two-cell projection fixture.
        with patch.object(cli, "build", return_value=run):
            command = ("trial", "--case", case, self.anchor)
            saved = relay.call(2, *command, "--out", folder)
            check = (*command, "--check", folder, saved["trial_sha256"])
            self.assertTrue(relay.call(2, *check)["recomputed"])
            self.assertEqual(relay.call(3, *command, "--check", folder, "0" * 64)["reason"], "WRONG_TRIAL")
            self.assertRaisesRegex(ValueError, "INSIDE_EVIDENCE", cli.files.destination, folder / "nested", [])
            path = folder / "index.html"
            raw = path.read_bytes()
            path.write_bytes(raw.replace(b"RunProof", b"RunPro0f"))
            self.assertEqual(relay.call(3, *check)["reason"], "TRIAL_CHANGED")
            path.write_bytes(raw)
            path.rename(folder / "extra")
            self.assertEqual(relay.call(3, *check)["reason"], "TRIAL_FILES")
            path.write_bytes(raw)
            self.assertEqual(relay.call(3, *check)["reason"], "TRIAL_FILES")

    def test_trial_a_changed_answer_during_replay_does_not_publish_a_new_report(self):
        run, _ = self.trials()
        local, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        folder, dest = local / "prior", local / "new"
        command = ("trial", "--case", case, self.anchor)
        with patch.object(cli, "build", return_value=run):
            saved = relay.call(2, *command, "--out", folder)
        response, _ = client.answer(run.questions(), "by-evidence")
        raw = local / "agent reply.json"
        raw.write_bytes(canonical(response))

        def replace(*args):
            raw.write_bytes(canonical(run.example()))
            return run

        with patch.object(cli, "build", side_effect=replace):
            result = relay.call(3, *command, "--from", folder, saved["trial_sha256"],
                                "--answer", raw, digest(response), "--out", dest)
        self.assertEqual(result["reason"], "WRONG_ANSWER")
        self.assertFalse(dest.exists())
