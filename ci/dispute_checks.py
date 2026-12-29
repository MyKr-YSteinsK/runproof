"""A filing record can rule out a rival but cannot name, authenticate, or replace the requested file."""
from copy import deepcopy
from itertools import permutations
from unittest.mock import Mock, patch

from ci.offer_checks import command
from community.openjiuwen import check_dispute as guard, refund_ledger as ledger
from community.openjiuwen.examples import one_dispute, one_read
from demo import evidence_choice as cli
from integrations.openjiuwen.inquiry import budget, clarify_agent, offer_citation_replay, offer_dispute
from integrations.openjiuwen.inquiry.sources import canonical, digest


def custody(order=(0, 1, 2), *, reverse=False, allow=True, pos=None, duplicate=False):
    book, pending, original = one_read.setup()
    issued, = guard.desk.issued(pending)
    scope = book, guard.desk.encode(pending["requests"][issued["file"]]), issued["to"], issued["reference"]
    a, b = order.index(0) + 1, order.index(1) + 1
    notes = ["Saved just before commit | Green", "At commit | Green", "Sent by phone | Copy"]
    if duplicate:
        notes[1] = notes[0]
    notes = [notes[i] for i in order]
    dispute = [("other_time", "fits"), ("fits", "fits"), ("derivative", "derivative")]
    reviews = {}
    for cited, mode in enumerate(("quote", "source")):
        question = guard.pick.offer(*scope, notes, require_review=True, cite=bool(cited))
        items = []
        for n, i in enumerate(order):
            address = {"source": "ABC"[n] + "1"} if cited else {"quote": notes[n].split(" | ")[0]}
            items.append({"finding": dispute[i][cited ^ reverse], **address})
        reviews[mode] = {"question_sha256": guard.pin(question), "items": items}
    rule = {"position": a, "field": "moment", "target": "posted", "exclude": ["prior", "later"]}
    grant = {"session": "b" * 64, "allow": [rule] if allow else []}
    visible = guard.prepare(scope, notes, reviews, grant)
    proposal = {"binding": visible["binding"], "position": b if pos is None else pos}
    return (scope, notes, reviews, grant, proposal), original, a, b


def clerk(query, value="prior", source="register"):
    return {"question_sha256": query["question_sha256"], "source": source, "value": value}


class DisputeChecks:
    def test_dispute_asks_about_the_rival_but_only_fetches_the_original_proposal(self):
        with ledger.verified_batch():
            for order in permutations(range(3)):
                for reverse in (False, True):
                    args, payload, a, b = custody(order, reverse=reverse)
                    fetch, ask, seen = Mock(return_value=payload), Mock(side_effect=clerk), []

                    def decide(view):
                        self.assertEqual(ask.call_count, len(seen))
                        self.assertNotIn(b"prior", canonical(view))
                        self.assertNotIn(b"posted", canonical(view))
                        self.assertNotIn(b"Green", canonical(view))
                        self.assertNotIn(guard.desk.digest(payload).encode(), canonical(view))
                        seen.append(deepcopy(view))
                        return guard.decide(view)

                    doc, held = guard.resolve(*args, ask, fetch, chooser=decide)
                    self.assertEqual(held, payload)
                    self.assertEqual(len(seen), 2)
                    self.assertEqual(seen[0]["answers"], [])
                    self.assertEqual(seen[1]["answers"][0]["verdict"], "excluded")
                    ask.assert_called_once_with(dict(candidate=a, field="moment", question_sha256=guard.pin(seen[0])))
                    fetch.assert_called_once_with(b)
                    self.assertEqual(doc["selection"]["status"], "MATCH")
                    self.assertFalse(doc["selection"]["writes_authorized"])

    def test_dispute_refused_missing_repeated_unknown_or_same_source_does_not_eliminate(self):
        args, _, _, _ = custody()
        for source, value in [(s, None) for s in guard.NO_RECORD] + [("register", "posted"), ("register", "typo")]:
            fetch = Mock(side_effect=AssertionError)
            doc, held = guard.resolve(*args, lambda q: clerk(q, value, source), fetch)
            self.assertIsNone(held)
            self.assertEqual((doc["selection"]["reads"], doc["steps"][-1]["action"]), (0, "hold"))
            fetch.assert_not_called()

    def test_dispute_one_wrong_file_is_not_a_search_and_wrongs_do_not_leave_custody(self):
        args, _, _, b = custody()
        bad = b"unrelated-secret"
        fetch = Mock(return_value=bad)
        doc, held = guard.resolve(*args, clerk, fetch)
        fetch.assert_called_once_with(b)
        self.assertIsNone(held)
        self.assertEqual(doc["selection"]["status"], "WRONG_FILE")
        self.assertNotIn(bad, canonical(doc))
        self.assertNotIn(guard.desk.digest(bad).encode(), canonical(doc))

    def test_dispute_no_permission_no_switch_and_no_guess_on_duplicate_notes(self):
        with ledger.verified_batch():
            for case in (dict(pos=0), dict(pos=1), dict(pos=3), dict(allow=False), dict(duplicate=True)):
                args, *_ = custody(**case)
                skip = Mock(side_effect=AssertionError)
                doc, held = guard.resolve(*args, skip, skip)
                self.assertIsNone(held)
                self.assertEqual([x["action"] for x in doc["steps"]], ["hold"])
                skip.assert_not_called()

    def test_dispute_binds_notes_readings_nonce_and_permitted_field_to_the_current_pick(self):
        args, *_ = custody()
        scope, notes, reviews, grant, proposal = args
        skip = Mock(side_effect=AssertionError)
        other = deepcopy(reviews)
        other["source"]["items"][0]["source"] = "A2"
        for bad in [(scope, notes[::-1], reviews, grant, proposal), (scope, notes, other, grant, proposal),
                    (scope, notes, reviews, grant | {"session": "c" * 64}, proposal),
                    (scope, notes, reviews, grant | {"allow": []}, proposal),
                    (scope, notes, reviews, grant, proposal | {"position": True})]:
            self.assertRaises(ValueError, guard.resolve, *bad, skip, skip)
        rule, = grant["allow"]
        for change in ({"field": "any"}, {"position": False}, {"exclude": ["posted"]}, {"exclude": []}):
            self.assertRaises(ValueError, guard.prepare, scope, notes, reviews, grant | {"allow": [rule | change]})
        skip.assert_not_called()

    def test_dispute_a_reply_from_another_grant_or_tampered_view_stops_before_read(self):
        args, *_ = custody()
        public = guard.prepare(*args[:4]) | {"proposal": 2, "answers": []}
        self.assertRaises(ValueError, guard.decide, public | {"quote": ["fits", "not-a-label", "unknown"]})
        self.assertRaises(ValueError, guard.decide, public | {"correct": 2})
        self.assertRaises(ValueError, guard.decide, public | {"answers": [{}, {}]})
        skip = Mock(side_effect=AssertionError)
        for override in ({"question_sha256": "f" * 64}, {"field": "new"}, {"source": "copied"},
                         {"source": "same-notes"}, {"value": True}):
            self.assertRaises(ValueError, guard.resolve, *args, lambda q: clerk(q) | override, skip)
        for turn in (0, 1):
            def tamper(view):
                result = guard.decide(view)
                return result | {"position": True} if len(view["answers"]) == turn else result
            self.assertRaisesRegex(ValueError, "CHOOSER_DISAGREEMENT", guard.resolve, *args, clerk, skip,
                                   chooser=tamper)
        skip.assert_not_called()

    def test_dispute_changed_grant_during_lookup_and_read_are_both_rejected(self):
        for during in ("lookup", "fetch"):
            args, original, *_ = custody()

            def change():
                args[3]["allow"][0]["exclude"].append("new")

            def lookup(query):
                if during == "lookup":
                    change()
                return clerk(query)

            def fetch(index):
                self.assertEqual(during, "fetch")
                change()
                return original

            self.assertRaisesRegex(ValueError, "OFFER_CHANGED", guard.resolve, *args, lookup, fetch)

    def test_dispute_does_not_use_a_single_exclusion_when_both_held_or_they_proposed_different_files(self):
        args, *_ = custody()
        initial = guard.prepare(*args[:4]) | {"proposal": 2, "answers": []}
        for quote, source in [(["fits", "fits", "derivative"], initial["source"]),
                              (initial["quote"], ["fits", "other_request", "derivative"]),
                              (initial["quote"], ["fits", "fits", "unknown"]),
                              (initial["quote"], ["other_time", "unknown", "derivative"]),
                              (initial["quote"], ["other_request", "fits", "derivative"])]:
            self.assertEqual(guard.decide(initial | {"quote": quote, "source": source})["action"], "hold")

    def test_dispute_sdk_channel_sees_only_one_comparison_after_the_question(self):
        args, original, *_ = custody()
        channel, calls = Mock(), []
        first = guard.prepare(*args[:4]) | {"proposal": 2, "answers": []}
        question = guard.decide(first)
        feedback = {"question_sha256": question["question_sha256"], "verdict": "excluded"}
        second = first | {"answers": [feedback]}
        channel.get.side_effect = [clarify_agent.frame(first, question),
                                   clarify_agent.frame(second, guard.decide(second))]
        chooser = clarify_agent.chooser(channel, calls, dispute=True)
        _, held = guard.resolve(*args, clerk, lambda _: original, chooser=chooser)
        self.assertEqual(held, original)
        self.assertEqual([a.args[0] for a in channel.send.call_args_list],
                         [{"op": "dispute", "catalog": first}, {"answer": feedback}])
        self.assertEqual(calls, ["rp_evi_compare", "rp_evi_ask", "rp_evi_compare"])
        self.assertRaisesRegex(ValueError, "SESSION_CLOSED", chooser, second)

    def test_dispute_both_readings_and_two_facts_without_using_the_key(self):
        with ledger.verified_batch():
            report = offer_citation_replay.evaluate(cli.evidence_practice.record(None, cite=True))
            facts, calls = offer_dispute.table(report)
            self.assertFalse(calls)
            self.assertEqual(facts["totals"]["fact"], dict(questions=2, reads=8, matched=8, missed=0,
                             deferred=8, invalid=0, wrong=0, unsupported=0))
            self.assertEqual(facts["totals"]["agree"]["matched"], 6)
            for row in report["rows"]:
                row["expected"] = None
                row["key"] = []
                for review in row["readings"].values():
                    del review["marks"]
            self.assertEqual(offer_dispute.table(report)[0], facts)
            report["rows"][9]["readings"]["quote"]["items"] = None
            invalid, _ = offer_dispute.table(report)
            self.assertIsNone(invalid["rows"][9])
            self.assertEqual(invalid["totals"]["fact"]["invalid"], 1)

    def test_dispute_independent_recipient_has_only_a_verified_original_or_nothing(self):
        with ledger.verified_batch():
            results = one_dispute.example()
        self.assertEqual([x["status"] for x in results], ["MATCH"] + ["SKIPPED"] * 4 + ["WRONG_FILE"])
        self.assertTrue(all(not x["writes_authorized"] for x in results))

    def test_dispute_receipt_reconstructs_a_real_pick_and_rejects_rehashed_clerk_results(self):
        with ledger.verified_batch():
            report = offer_citation_replay.evaluate(cli.evidence_practice.record(None, cite=True))
            facts, _ = offer_dispute.table(report)
            row = report["rows"][9]
            audit = facts["rows"][9][3][0]
            stamp = [digest(report), row["readings"]["quote"]["wire"], row["readings"]["source"]["wire"],
                     "C1", "fact", 3]
            item = dict(at=3, audit=audit, method="fact", number=10, outcome="matched", proposal="C1",
                        reason="CORROBORATED", report_sha256=stamp[0], result=row["worlds"][0]["options"][3],
                        schema=offer_dispute.RECEIPT, selection_sha256=digest([*stamp, audit]))
            self.assertLess(len(canonical(item)), 2048)
            verified = cli.evidence_practice.check_choice(canonical(item), report)
            self.assertEqual((verified["position"], verified["status"]), (3, "MATCH"))
            self.assertFalse(verified["issuer_verified"] or verified["writes_authorized"])
            for key, value in (("reply", "contrary"), ("queries", True), ("target", "RF-03"), ("record", None),
                               ("steps", audit["steps"][1:]), ("answers", []), ("binding", "e" * 64)):
                changed = audit | {key: value}
                bad = item | {"audit": changed, "selection_sha256": digest([*stamp, changed])}
                with self.assertRaises(ValueError):
                    cli.evidence_practice.check_choice(canonical(bad), report)
            for override in ({"proposal": "C2"}, {"at": 0}, {"method": "quote"}, {"result": item["result"] | {"reads": True}},
                             {"number": 11}, {"selection_sha256": "a" * 64}, {"answers": []}, {"at": True}):
                with self.assertRaises(ValueError):
                    cli.evidence_practice.check_choice(canonical(item | override), report)
        with patch.object(cli.files, "ROOT", self.root), patch.object(budget, "batch", side_effect=AssertionError):
            folder = self.root / ".local"
            folder.mkdir(exist_ok=True)
            file = folder / "clerk.json"
            file.write_bytes(canonical(item))
            result = command(self, 2, "verify-choice", file, digest(item), "--json")
            self.assertEqual(result["choice"], verified)
            self.assertEqual((result["provider_requests"], result["sdk_calls"]), (0, 0))
