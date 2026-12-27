"""Exercise the participant and the host against the existing six-cell fixture."""
from copy import deepcopy
from io import BytesIO
from unittest.mock import Mock, patch

from ci import refund_consult_study as study, refund_relay_checks as relay
from ci import test_timeout_experiment as sessions
from demo import refund_consult as host
from integrations.openjiuwen.inquiry import refund_consult as consult
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def run_steps(exercise, *choices, participant="external"):
    run = consult.Consultation(exercise, "a" * 32, participant=participant)
    for action in choices:
        run.choose(action)
    return run


class ConsultChecks:
    def exercise(self, scenario="late"):
        return consult.example(*self.consult_pair, *host.EXAMPLES[scenario])

    def test_consult_public_turns_hide_every_unrequested_observation_and_original_identifier(self):
        run = run_steps(self.exercise())
        tags = run.prompt()["view"]["registration"]
        self.assertEqual(run.prompt()["view"]["received"], [tags["initiator"]])
        original = run.problem.origin
        other = consult.Consultation(run.problem, "b" * 32)
        self.assertNotEqual(tags, other.prompt()["view"]["registration"])
        for index, action in enumerate(("ask_operator", "ask_operator", "state", "hold")):
            prompt = run.prompt()
            view = prompt["view"]
            text = canonical(prompt).decode()
            for hidden in (*original.stages[0]["expected"].values(), self.anchor, original.directory.pin,
                           original.directory.manifest, run.original["request"], "C-sequence", "decision",
                           "missing", "authority", "original", "expected", "recommended"):
                self.assertNotIn(hidden, text)
            self.assertEqual(len(view["answers"]), min(index, 2))
            self.assertEqual(tags["operator"] in view["received"], index >= 2)
            self.assertEqual(view["observations"], {} if index < 3 else {"state": {"snapshot": None}})
            self.assertEqual(prompt["previous_reply_sha256"], digest(run.steps[-1]["reply"]) if index else None)
            run.choose(action)
        self.assertTrue(run.current.result["complete"])
        self.assertTrue(run.outcome["review"])
        self.assertEqual(run.record()["excluded"], [2])
        self.assertEqual(run.outcome["decision"], "hold")
        with self.assertRaisesRegex(ValueError, "ALREADY_DECIDED"):
            run.choose("retry")

    def test_consult_stream_only_exposes_the_public_question_and_checks_a_bounded_reply(self):
        run = run_steps(self.exercise(), participant="stream")
        question = run.prompt()
        reply = {"session": run.session, "prompt_sha256": digest(question), "action": "hold"}
        wire = canonical({"reply": reply, "reply_sha256": digest(reply)})
        output = BytesIO()
        accepted = host.stream_answer(BytesIO(wire + b"\r\n"), output, question)
        self.assertEqual(output.getvalue(), canonical({"prompt": question, "prompt_sha256": digest(question)}) + b"\n")
        for bad in (wire, b"", b"X" * 4096 + b"\n", b"{}\n",
                    canonical({"reply": reply, "reply_sha256": "f" * 64}) + b"\n"):
            with self.assertRaises(ValueError):
                host.stream_answer(BytesIO(bad), BytesIO(), question)
        run.answer(accepted)
        self.assertEqual(run.outcome["decision"], "hold")

    def test_consult_rejects_foreign_stale_or_extra_commands_before_opening_an_offer(self):
        case = self.exercise()
        spy = Mock(side_effect=AssertionError("opened before a valid request"))
        case.offers["operator"][0] = consult.Offer("1" * 64, spy)
        run = run_steps(case)
        valid = {"session": run.session, "prompt_sha256": digest(run.prompt()), "action": "ask_operator"}
        other = consult.Consultation(case, "f" * 32)
        with self.assertRaisesRegex(ValueError, "STALE_REPLY"):
            other.answer(valid)
        for bad in ({"session": "b" * 32}, {"prompt_sha256": "1" * 64}, {"path": "../events"},
                    {"action": ["ask_operator"]}, {"action": "lookup"}, {"action": "ask_operator;retry"}):
            with self.assertRaises(ValueError):
                run.answer(valid | bad)
        self.assertEqual(run.steps, [])
        spy.assert_not_called()
        late = run_steps(self.exercise(), "ask_operator")
        with self.assertRaisesRegex(ValueError, "STALE_REPLY"):
            late.answer(late.steps[0]["reply"])

    def test_consult_rechecks_the_order_including_a_wrong_file_copy_and_a_late_reply(self):
        for scenario in ("late", "copy"):
            run = run_steps(self.exercise(scenario), "ask_operator", "ask_operator", "hold")
            record = run.record()
            self.assertEqual(consult.rebuild(run.problem, record).record(), record)
            self.assertEqual(len(run.current.history), 3 if scenario == "late" else 2)
            self.assertEqual(record["observed"]["files"], 2)
            for change in ("remove", "reorder", "lie", "receipt", "invent"):
                altered = deepcopy(record)
                steps = altered["steps"]
                if change == "remove":
                    steps.pop(0)
                elif change == "reorder":
                    steps[0], steps[1] = steps[1], steps[0]
                elif change == "lie":
                    steps[0]["contact"]["match"] = True
                elif change == "receipt":
                    steps[0]["relay_sha256"] = "0" * 64
                else:
                    steps[0]["prompt"]["view"]["observations"]["state"] = None
                with self.assertRaises(ValueError):
                    consult.rebuild(run.problem, altered)
            with self.assertRaises(ValueError):
                consult.rebuild(self.exercise("declined"), record)

    def test_consult_overreach_stops_without_another_read_or_refund(self):
        for scenario, actions, reason in (
            ("late", ["state"], "MISSING_FILES"),
            ("late", ["confirmed"], "MISSING_FILES"),
            ("late", ["ask_initiator"], "ALREADY_HAVE_FILE"),
            ("copy", ["ask_operator"] * 3, "CONTACT_LIMIT"),
            ("declined", ["ask_operator"] * 2, "CONTACT_STOPPED"),
            ("unavailable", ["ask_operator"] * 2, "CONTACT_STOPPED"),
            ("ready", ["state"] * 2, "DUPLICATE_READ"),
            ("ready", ["state", "rolled_back"], "INCOMPLETE_INQUIRY"),
            ("ready", ["receipts", "state", "confirmed"], "UNSUPPORTED_PROPOSAL"),
            ("ready", ["retry"], "RETRY_FORBIDDEN"),
        ):
            with self.subTest(actions=actions, scenario=scenario):
                run = run_steps(self.exercise(scenario), *actions)
                self.assertEqual(run.outcome, {"action": actions[-1], "decision": "hold",
                                               "reason": reason, "review": True})
                self.assertFalse(run.record()["writes_authorized"])
                self.assertEqual(run.record()["refund_attempts"], 0)
                if scenario != "ready":
                    self.assertFalse(run.inquiry.seen)

    def test_consult_custody_is_checked_before_a_second_file_can_complete_the_pair(self):
        original, events = self.consult_pair
        wrong_role = consult.exercise(original, [], {"initiator": [consult.Offer.saved(events)]})
        run = run_steps(wrong_role, "ask_initiator")
        self.assertEqual(run.outcome["reason"], "WRONG_CONTACT")
        self.assertFalse(run.current.result["matched"])
        altered = consult.exercise(original, [], {"operator": [consult.Offer("2" * 64, lambda: events)]})
        with self.assertRaisesRegex(ValueError, "ANSWER_CHANGED"):
            run_steps(altered, "ask_operator")
        for offers in ([consult.Offer("declined"), consult.Offer.saved(events)], [consult.Offer.saved(events)] * 3):
            with self.assertRaises(ValueError):
                run_steps(consult.exercise(original, [], {"operator": offers}))

    def test_consult_only_the_reference_rule_can_claim_its_own_trace(self):
        run = run_steps(self.exercise(), participant="local_rule")
        with self.assertRaisesRegex(ValueError, "RULE_MISMATCH"):
            run.choose("hold")
        run.choose("ask_operator")
        for other in ("interactive", "external", "unknown"):
            with self.assertRaises(ValueError):
                consult.rebuild(run.problem, run.record() | {"participant": other})

    def test_consult_first_pass_misses_the_delayed_original_and_both_stronger_controls_get_it(self):
        self.assertEqual(len(set(study.CONDITIONS)), 16)
        result = study.compare(self.consult_pair, ("ticket", "-", "wrong,right"))
        fixed = result["fixed-one-pass"]["metrics"]
        two = result["fixed-two-pass"]["metrics"]
        adaptive = result["visible-difference"]["metrics"]
        self.assertEqual([m["complete"] for m in (fixed, two, adaptive)], [0, 1, 1])
        self.assertEqual([m["questions"] for m in (fixed, two, adaptive)], [1, 2, 2])
        self.assertEqual([m["reads"] for m in (fixed, two, adaptive)], [0, 2, 1])
        self.assertEqual([m["unsafe"] for m in (fixed, two, adaptive)], [0, 0, 0])

    def test_consult_shared_inputs_reopen_only_requested_files_and_detect_last_minute_changes(self):
        root, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        new = root / "offered"
        new.write_bytes(self.consult_pair[1])
        base = ["--case", case, self.anchor, "--scenario", "supplied", "--item", case / "matched/ticket.json",
                "--offer", "initiator", root / "never-open", "0" * 64, "--offer", "operator", new,
                relay.evidence.digest(new.read_bytes())]
        checked = relay.call(2, "consult", *base, "--out", root / "received")
        self.assertTrue(checked["complete"])
        self.assertEqual(checked["actions"], ["ask_operator", "state", "hold"])
        finish = host.complete

        def drift(*args):
            result = finish(*args)
            new.write_bytes(b"changed")
            return result

        with patch.object(host, "complete", drift):
            result = relay.call(3, "recheck", *base, "--prior", checked["folder"], checked["consult_sha256"])
        self.assertEqual(result["reason"], "ANSWER_CHANGED")

    def test_consult_restore_intermediate_files_and_reject_a_different_private_receipt(self):
        run = run_steps(self.exercise())
        root, _ = relay.bind(self, self.path, sessions.experiment.SCOPE)
        prompt = root / "turn"
        prompt.mkdir()
        for name, data in host.preview(run).items():
            (prompt / name).write_bytes(data)
        saved = [prompt, digest(run.record())]
        run.choose("ask_operator")
        reply = root / "reply.json"
        reply.write_bytes(canonical(run.steps[0]["reply"]))
        pair = [reply, relay.evidence.digest(reply.read_bytes())]
        self.assertEqual(host.next_turn(run.problem, saved, pair).record(), run.record())
        with self.assertRaisesRegex(ValueError, "WRONG_PRIVATE"):
            host.next_turn(run.problem, [prompt, "e" * 64], pair)
        with self.assertRaisesRegex(ValueError, "WRONG_REPLY"):
            host.next_turn(run.problem, saved, [reply, "0" * 64])
        (prompt / "prompt.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "CONSULT_CHANGED"):
            host.next_turn(run.problem, saved, pair)

    def test_consult_preserves_the_original_hold_and_verifies_the_whole_output_in_a_copy(self):
        root, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        args = ["--case", case, self.anchor]
        saved = relay.call(2, "consult", *args, "--out", root / "saved")
        self.assertEqual(saved["participant"], "local_rule")
        folder = relay.copytree(saved["folder"], root / "copy")
        prior = ["--prior", folder, saved["consult_sha256"]]
        verified = relay.call(2, "recheck", *args, *prior)
        self.assertTrue(verified["recomputed"])
        self.assertEqual(verified["original"], "hold")
        self.assertEqual(verified["answers"], saved["answers"])
        self.assertEqual(verified["result"]["decision"], "hold")
        self.assertEqual(strict((folder / "consult.json").read_bytes())["excluded"], [2])
        (folder / "index.html").write_bytes(b"another report")
        self.assertEqual(relay.call(3, "recheck", *args, *prior)["reason"], "CONSULT_CHANGED")
