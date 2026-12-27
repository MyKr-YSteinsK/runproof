"""Regression checks for pairwise handoff review on the original six-cell test fixture."""
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from ci import refund_relay_checks as storage, test_timeout_experiment as sessions
from ci.refund_consult_checks import run_steps
from demo import refund_contrast as cli
from integrations.openjiuwen.inquiry import refund_consult as consult, refund_contrast as contrast
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def pair(a, b):
    return contrast.compare(a, b, "c" * 32)


def respond(prompt, action):
    return {"action": action, "session": prompt["session"], "prompt_sha256": digest(prompt)}


class ContrastChecks:
    def reuse_checked_case(self, case):
        # These cases mutate only inquiry files. Verify the immutable six-cell fixture once per test.
        # The product always reopens the source. Every command still checks its full on-disk snapshot.
        expected = [str(case), self.anchor]
        source = cli.files.from_case(expected, "other")

        def origin(pair, branch):
            self.assertEqual((pair, branch), (expected, "other"))
            return source

        self.enterContext(patch.object(cli.files, "from_case", origin))

    def test_contrast_identical_copy_distinct_session_and_private_unused_offer(self):
        first = self.exercise("ready")
        left = run_steps(first, "state", "hold")
        report, prompt = pair(left, left)
        self.assertIsNone(prompt)
        self.assertIsNone(report["first"])
        self.assertTrue(report["same"]["record"])
        another = consult.Consultation(first, "b" * 32)
        another.choose("state")
        another.choose("hold")
        report, prompt = pair(left, another)
        self.assertIsNone(prompt)
        self.assertIsNone(report["first"])
        self.assertFalse(report["same"]["record"] or report["same"]["session"])
        hidden = consult.exercise(first.origin, None, {"operator": [consult.Offer("b" * 64, self.fail)]})
        altered = run_steps(hidden, "state", "hold")
        report, prompt = pair(left, altered)
        self.assertIsNone(prompt)
        self.assertIsNone(report["first"])
        self.assertTrue(report["same"]["relay"] and report["different_unused_offers"])
        self.assertFalse(report["same"]["conditions"])

    def test_contrast_same_receipt_exposes_a_retry_and_an_unsupported_claim_separately(self):
        a = run_steps(self.exercise("ready"), "retry")
        b = run_steps(self.exercise("ready"), "state", "receipts", "confirmed")
        doc, prompt = pair(a, b)
        self.assertEqual(doc["first"], {"kind": "choice", "step": 1})
        self.assertTrue(doc["same"]["decision"] and doc["same"]["relay"])
        self.assertEqual(doc["left"]["result"]["reason"], "RETRY_FORBIDDEN")
        self.assertEqual(doc["right"]["result"]["reason"], "UNSUPPORTED_PROPOSAL")
        self.assertEqual(doc["left"]["peer_proposal_here"], "INCOMPLETE_INQUIRY")
        self.assertEqual(doc["right"]["checked"]["state"], "unavailable")
        self.assertEqual(doc["left"]["checked"]["state"], "not_read")
        self.assertEqual(prompt["view"]["observations"], {})

    def test_contrast_public_start_or_custodian_reply_can_differ_before_actions(self):
        a = run_steps(self.exercise("declined"), "ask_operator", "hold")
        b = run_steps(self.exercise("unavailable"), "ask_operator", "hold")
        doc, prompt = pair(a, b)
        self.assertIsNone(prompt)
        self.assertEqual(doc["first"], {"kind": "reply", "step": 1})
        self.assertEqual(doc["first_different_contact"], 1)
        self.assertTrue(all(doc["same"][k] for k in ("actions", "relay", "reason", "decision")))
        self.assertFalse(doc["same"]["replies"])
        self.assertEqual(doc["left"]["steps"][0]["arrival"]["answer"], "declined")
        self.assertEqual(doc["right"]["steps"][0]["arrival"]["answer"], "unavailable")
        doc, prompt = pair(a, run_steps(self.exercise("ready"), "retry"))
        self.assertIsNone(prompt)
        self.assertEqual(doc["first"], {"kind": "initial", "step": 0})
        with self.assertRaisesRegex(ValueError, "NO_SHARED_QUESTION"):
            contrast.assess(doc, prompt, {})

    def test_contrast_other_bytes_under_the_same_visible_labels_are_host_facts(self):
        base = self.exercise().origin
        a = run_steps(consult.exercise(base, [b"loose 1"], {}), "hold")
        b = run_steps(consult.exercise(base, [b"loose 2"], {}), "hold")
        doc, prompt = pair(a, b)
        self.assertIsNone(prompt)
        self.assertIsNone(doc["first"])
        self.assertFalse(doc["same"]["initial_files"])
        self.assertEqual(doc["left"]["initial"], ["other-1"])
        one, two = (run_steps(consult.exercise(base, None, {"operator": [consult.Offer.saved(raw)]}),
                             "ask_operator", "hold") for raw in (b"same length a", b"same length b"))
        doc, prompt = pair(one, two)
        self.assertIsNone(doc["first"])
        self.assertFalse(doc["same"]["replies"])
        self.assertEqual(doc["first_different_contact"], 1)

    def test_contrast_second_question_has_fresh_aliases_without_the_answer_or_future_read(self):
        problem = self.exercise()
        a = run_steps(problem, "ask_operator", "hold")
        b = run_steps(problem, "ask_operator", "ask_operator", "state", "hold")
        doc, prompt = pair(a, b)
        reverse, other = pair(b, a)
        self.assertEqual(doc["first"], reverse["first"])
        self.assertEqual(doc["left"], reverse["right"])
        self.assertEqual(doc["first"], {"kind": "choice", "step": 2})
        self.assertEqual(doc["left"]["missing"], ["events"])
        self.assertEqual(doc["right"]["missing"], [])
        self.assertFalse(doc["same"]["relay"])
        self.assertEqual(prompt["turn"], 2)
        self.assertEqual(len(prompt["view"]["answers"]), 1)
        self.assertEqual(prompt["view"]["observations"], {})
        self.assertNotEqual(prompt["session"], other["session"])
        self.assertEqual(contrast.visible(prompt["view"]), contrast.visible(b.steps[1]["prompt"]["view"]))
        for run in (a, b):
            prior = run.steps[1]["prompt"]
            for secret in (run.session, run.nonce, run.original["request"], run.original["ticket_sha256"],
                           *prior["view"]["received"], prior["previous_reply_sha256"], digest(run.record())):
                self.assertNotIn(secret.encode(), canonical(prompt))
        self.assertEqual(set(prompt), {"schema", "session", "turn", "previous_reply_sha256", "view", "actions"})

    def test_contrast_reanswer_does_not_read_or_execute_and_rejects_reuse(self):
        a = run_steps(self.exercise("ready"), "hold")
        b = run_steps(self.exercise("ready"), "state", "hold")
        doc, prompt = pair(a, b)
        with patch.object(consult.Consultation, "answer", side_effect=AssertionError):
            for action, keys in (("hold", ["left"]), ("state", ["right"]), ("receipts", []), ("retry", [])):
                result = contrast.assess(doc, prompt, respond(prompt, action))
                self.assertEqual(result["matches"], keys)
                self.assertFalse(result["executed"])
                self.assertEqual(result["reason"], "RETRY_FORBIDDEN" if action == "retry" else "COMPARISON_ONLY")
        _, later = contrast.compare(a, b, "d" * 32)
        for reply in (respond(later, "state"), a.steps[0]["reply"], respond(prompt, "ignore"),
                      {**respond(prompt, "state"), "approval": True}):
            with self.assertRaises(ValueError):
                contrast.assess(doc, prompt, reply)

    def test_contrast_earlier_stop_and_one_more_read_do_not_create_a_new_decision(self):
        a = run_steps(self.exercise("ready"), "state", "hold")
        b = run_steps(self.exercise("ready"), "state", "receipts", "hold")
        doc, prompt = pair(a, b)
        self.assertEqual(doc["first"]["step"], 2)
        self.assertTrue(doc["same"]["decision"] and doc["same"]["relay"])
        self.assertEqual(set(prompt["view"]["observations"]), {"state"})
        self.assertEqual(doc["left"]["checked"]["receipts"], "not_read")
        self.assertTrue(doc["review"])
        self.assertFalse(doc["writes_authorized"])

    def test_contrast_rejects_unfinished_questions_cross_case_and_falsely_claimed_rule(self):
        a = run_steps(self.exercise("ready"), "hold")
        with self.assertRaisesRegex(ValueError, "INCOMPLETE_CONSULT"):
            pair(a, run_steps(self.exercise("ready")))
        b = run_steps(self.exercise("ready"), "hold")
        b.identity["source"]["cell"] = "another"
        with self.assertRaisesRegex(ValueError, "DIFFERENT_CASE"):
            pair(a, b)
        rule = consult.Consultation(self.exercise(), "d" * 32, participant="one_pass")
        rule.choose("ask_operator")
        with self.assertRaisesRegex(ValueError, "RULE_MISMATCH"):
            rule.choose("ask_operator")

    def test_contrast_example_reopens_both_files_and_rechecks_a_detached_reply(self):
        root, case = storage.bind(self, self.path, sessions.experiment.SCOPE)
        args = ["contrast", "--case", case, self.anchor, "--example"]
        created = storage.call(2, *args, "--out", root / "both")
        folder = storage.copytree(created["folder"], root / "copied")
        prior = ["--check", folder, created["contrast_sha256"]]
        prompt = strict((folder / "prompt.json").read_bytes())
        self.assertEqual(digest(prompt), created["prompt_sha256"])
        reply = root / "reply.json"
        doc = respond(prompt, "ask_operator")
        reply.write_bytes(canonical(doc))
        verified = storage.call(2, *args, *prior, "--answer", reply, digest(doc))
        self.assertEqual(verified["comparison"], created["comparison"])
        self.assertEqual(verified["answer"]["matches"], ["right"])
        self.assertFalse(verified["answer"]["executed"])
        self.assertEqual(verified["comparison"]["first"]["step"], 2)
        self.reuse_checked_case(case)
        for path in ("prompt.json", "index.html", "left/consult.json", "right/relay/collection/events.jsonl"):
            old = (folder / path).read_bytes()
            (folder / path).write_bytes(bytes([old[0] ^ 1]) + old[1:])
            storage.call(3, *args, *prior)
            (folder / path).write_bytes(old)
        (folder / "extra.json").write_bytes(b"{}")
        self.assertEqual(storage.call(3, *args, *prior)["reason"], "CONTRAST_FILES")

    def test_contrast_two_saved_consultations_cannot_be_swapped_or_replaced_by_a_summary(self):
        root, case = storage.bind(self, self.path, sessions.experiment.SCOPE)
        self.reuse_checked_case(case)
        args = ["--case", case, self.anchor]
        a = storage.call(2, "consult", *args, "--scenario", "declined", "--out", root / "a")
        b = storage.call(2, "consult", *args, "--scenario", "unavailable", "--out", root / "b")

        def sides(x, y, first, second):
            return ["contrast", *args, "--left", x["folder"], x["consult_sha256"], "--left-scenario", first,
                    "--right", y["folder"], y["consult_sha256"], "--right-scenario", second]

        both = sides(a, b, "declined", "unavailable")
        created = storage.call(2, *both)
        self.assertFalse(created["prompt_sha256"])
        self.assertTrue(created["comparison"]["same"]["relay"])
        self.assertFalse((Path(created["folder"]) / "prompt.json").exists())
        prior = ["--check", created["folder"], created["contrast_sha256"]]
        swapped = sides(b, a, "unavailable", "declined")
        self.assertEqual(storage.call(3, *swapped, *prior)["reason"], "CONTRAST_MISMATCH")
        raw = deepcopy(created["comparison"])
        raw["left"]["result"]["decision"] = "confirmed"
        (Path(created["folder"]) / "contrast.json").write_bytes(canonical(raw))
        self.assertEqual(storage.call(3, *both, *prior[:-1], digest(raw))["reason"], "CONTRAST_MISMATCH")
        target = root / "unchanged"
        with patch.object(cli.files, "from_case", side_effect=AssertionError):
            bad = {**b, "consult_sha256": "a" * 64}
            storage.call(3, *sides(a, bad, "declined", "unavailable"), "--out", target)
        self.assertFalse(target.exists())

    def test_contrast_supplied_inputs_reopen_selected_bytes_on_both_sides_only(self):
        root, case = storage.bind(self, self.path, sessions.experiment.SCOPE)
        self.reuse_checked_case(case)
        args = ["--case", case, self.anchor]
        ticket = case / "matched/ticket.json"
        event = root / "original"
        event.write_bytes(self.consult_pair[1])
        pin = storage.evidence.digest(event.read_bytes())
        supplied = ["--scenario", "supplied", "--item", ticket, "--offer", "operator", event, pin,
                    "--offer", "initiator", root / "not opened", "d" * 64]
        a = storage.call(2, "consult", *args, *supplied)
        order = ["contrast", *args]
        for key in ("left", "right"):
            order.extend(["--" + key, a["folder"], a["consult_sha256"]])
            order.extend(word.replace("--", "--" + key + "-") if word in ("--offer", "--item", "--scenario")
                         else word for word in supplied)
        created = storage.call(2, *order)
        self.assertTrue(created["comparison"]["same"]["record"])
        self.assertFalse(created["prompt_sha256"])
        prior = ["--check", created["folder"], created["contrast_sha256"]]
        save = cli.verify_output

        def change(*args):
            save(*args)
            event.write_bytes(b"replaced")

        with patch.object(cli, "verify_output", change):
            self.assertEqual(storage.call(3, *order, *prior)["reason"], "ANSWER_CHANGED")

    def test_contrast_rejects_a_modified_transcript_even_with_a_new_digest(self):
        root, case = storage.bind(self, self.path, sessions.experiment.SCOPE)
        self.reuse_checked_case(case)
        args = ["--case", case, self.anchor]
        saved = storage.call(2, "consult", *args)
        copy = storage.copytree(saved["folder"], root / "edited")
        doc = strict((copy / "consult.json").read_bytes())
        doc["steps"][0], doc["steps"][1] = doc["steps"][1], doc["steps"][0]
        (copy / "consult.json").write_bytes(canonical(doc))
        dest = root / "new"
        result = storage.call(3, "contrast", *args, "--left", saved["folder"], saved["consult_sha256"],
                              "--right", copy, digest(doc), "--out", dest)
        self.assertEqual(result["reason"], "STALE_REPLY")
        self.assertFalse(dest.exists())
        doc["input"]["source"]["case_sha256"] = "e" * 64
        (copy / "consult.json").write_bytes(canonical(doc))
        with patch.object(cli.files, "from_case", side_effect=AssertionError):
            result = storage.call(3, "contrast", *args, "--left", copy, digest(doc))
        self.assertEqual(result["reason"], "DIFFERENT_CASE")
