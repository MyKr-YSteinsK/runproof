"""A request is registered independently. Bytes can fill its two slots, never choose the request."""
from contextlib import redirect_stderr
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from ci import refund_collection_study as study, test_refund_origin as fixtures, test_timeout_experiment as sessions
from ci.test_refund_question import call, OfflineDouble
from demo import refund_collection as receive, refund_question as cli
from integrations.openjiuwen.inquiry import refund_collection as desk, refund_question as q
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


class CollectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = sessions.CompetitionStartupTests()
        cls.addClassCleanup(fixture.doCleanups)
        cls.session, cls.pin = fixtures.seal(fixture)
        cls.batch = cli.refund_origin.batch(cls.session, cls.pin)
        cls.directory = q.Directory(cli.project(cls.session, cls.batch))
        cls.tickets = [digest(f) for f in cls.directory.packets.values()]
        cls.events = [c["events_sha256"] for c in cls.batch.review["cases"]]
        cls.a, cls.c, cls.b = [r[0] for r in cls.batch.requests.values()]
        cls.note = "昨天那笔 25 元。"

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="原件 Collection ")))
        self.scope = ["--session", self.session, "--expect-manifest-sha256", self.pin, "--note", self.note]
        self.items = []
        for i in (1, 2, 3):
            for raw in (canonical(self.directory.packets[i]), (self.session / f"turns/{i:02}/events.jsonl").read_bytes()):
                path = self.root / str(len(self.items) + 1) / "ticket.json"
                path.parent.mkdir()
                path.write_bytes(raw)
                self.items.append(path)
        self.start = ["--original", "events:" + self.events[1], "--item", self.items[2]]

    def collect(self, name, *args, code=2, scope=None):
        result = call(code, "collect", *(scope or self.scope), *args, "--out", self.root / name)
        if code == 3:
            self.assertFalse((self.root / name / "collection/collection.json").exists())
        return result

    def prior(self, initial):
        return ["--prior", initial["folder"], initial["collection_sha256"]]

    def check(self, code, result, *args, pin=None):
        return call(code, "check-collection", *self.scope, *args, "--folder", result["folder"],
                    "--expect-collection-sha256", pin or result["collection_sha256"])

    def test_same_name_event_and_ticket_are_identified_by_bytes_across_two_deliveries(self):
        first = self.collect("first", *self.start)
        self.assertEqual((first["next"], first["matched"]), ("events", {"ticket": 1}))
        dest = Path(first["folder"])
        self.assertFalse((dest / "events.jsonl").exists())
        saved = {f.name: f.read_bytes() for f in dest.iterdir()}
        args = [*self.start, *self.prior(first), "--add", self.items[3]]
        final = self.collect("second", *args)
        self.assertTrue(final["complete"])
        self.assertEqual(final["selected"]["decision"], "hold")
        self.assertEqual(final["previous_sha256"], first["collection_sha256"])
        self.assertEqual(saved, {f.name: f.read_bytes() for f in dest.iterdir()})
        self.assertEqual(self.check(2, final, *args), final | {"recomputed": True})
        folder = Path(final["folder"])
        for name, f in zip(["ticket.json", "events.jsonl"], self.items[2:4], strict=True):
            self.assertEqual((folder / name).read_bytes(), f.read_bytes())
        html = Path(final["html"]).read_text("utf-8")
        self.assertIn("当时查不到结果，仍须转人工", html)
        self.assertIn("原件已齐，仍须转人工", html.split("</h1>")[0])
        self.assertIn("Both originals are here", html)
        self.assertNotIn("<script", html)

    def test_even_a_complete_unregistered_pair_waits_for_the_initiator(self):
        same = ["--item", self.items[1], "--item", self.items[0]]
        first = self.collect("first", *same, "--sdk-python", self.root / "unused")
        self.assertEqual(first["next"], "registration")
        self.assertFalse(first["sdk_tools"] or first["matched"] or first["selected"] or first["expected"])
        self.assertEqual({p.name for p in Path(first["folder"]).iterdir()}, {"index.html", "collection.json"})
        result = self.collect("reply", *same, *self.prior(first), "--reply-original", self.a, code=0)
        self.assertEqual(result["matched"], {"events": 1, "ticket": 2})
        self.assertFalse(result["review"])
        self.assertEqual(result["selected"]["decision"], "confirmed")
        self.assertEqual(self.collect("wrong", *same, *self.prior(first), "--add", self.items[1],
                                      "--sdk-python", self.root / "unused", code=3)["reason"], "REGISTRATION_ONLY")

    def test_mislabelled_unknown_and_conflicting_rows_never_reveal_a_target_or_dispatch(self):
        for refs, expected in [
            (["events:" + self.tickets[0]], [(1, "EXPECT_TICKET")]),
            (["ticket:" + self.events[1]], [(1, "EXPECT_EVENTS")]),
            ([self.c, "ticket:" + "f" * 64], [(2, "UNKNOWN")]),
            ([self.c, self.a], [(1, "CONFLICT"), (2, "CONFLICT")]),
            ([self.a, "events:" + self.tickets[0], self.b], [(1, "CONFLICT"), (2, "EXPECT_TICKET"), (3, "CONFLICT")]),
        ]:
            result = desk.collect(self.directory, self.note, refs, [self.events[0]],
                                  dispatch=self.fail, investigate=self.fail)
            self.assertEqual([(s["line"], s["reason"]) for s in result["registration_issues"]], expected)
            self.assertIsNone(result["check"]["selected"])
            self.assertFalse(result["expected"] or result["matched"] or result["next"])
            self.assertNotIn(self.tickets[1].encode(), canonical(result))

    def test_unrequested_and_edited_files_do_not_fill_slots_or_disappear_on_success(self):
        args = ["--original", self.a, "--item", self.items[2], "--item", self.items[1]]
        wrong = self.root / "input.jsonl"
        wrong.write_bytes(self.items[0].read_bytes() + b"\n")
        args += ["--item", wrong]
        first = self.collect("initial", *args)
        self.assertEqual(first["excluded"], [1, 3])
        final = self.collect("final", *args, *self.prior(first), "--add", self.items[0], "--add", self.items[1])
        self.assertTrue(final["complete"] and final["review"])
        self.assertEqual(final["excluded"], first["excluded"])
        self.assertEqual(final["matched"], {"ticket": 4, "events": 2})
        report = strict((Path(final["folder"]) / "collection.json").read_bytes())
        self.assertEqual([f["status"] for f in report["items"]], ["OTHER_REQUEST", "MATCH", "UNKNOWN", "MATCH", "COPY"])
        self.assertEqual(report["items"][4]["copy_of"], 2)
        self.assertEqual({p.name for p in Path(final["folder"]).iterdir()},
                         {"collection.json", "index.html", "ticket.json", "events.jsonl"})

    def test_completed_rollback_repeated_claim_and_disputed_receipt_remain_distinct(self):
        done = [self.events[2], self.tickets[2]]
        clean = desk.collect(self.directory, self.note, [self.b], done)
        self.assertTrue(clean["complete"])
        self.assertEqual(clean["check"]["selected"]["decision"], "rolled_back")
        self.assertFalse(clean["review"])
        for note in [self.b, next(iter(self.directory.owners)), self.a]:
            result = desk.collect(self.directory, note, [self.b], done)
            self.assertTrue(result["complete"] and result["review"])
            self.assertEqual(result["check"]["selected"]["turn"], 3)

    def test_acknowledging_the_wrong_attachment_never_replaces_the_first_delivery(self):
        initial = self.collect("start", *self.start)
        prior = self.prior(initial)
        for i, args in enumerate([
            [*self.start, *prior, "--reply-original", self.c],
            ["--original", self.c, "--item", self.items[2], *prior, "--add", self.items[3]],
            [*self.start[:-1], self.items[0], *prior, "--add", self.items[3]],
            [*self.start, "--add", self.items[3]],
            [*self.start, *prior],
            [*self.start, *prior[:-1], "f" * 64, "--add", self.items[3]],
        ]):
            name = "bad-" + str(i)
            self.collect(name, *args, "--sdk-python", self.root / "unused", code=3)
            self.assertFalse((self.root / name).exists())
        self.collect("changed", *self.start, *prior, "--add", self.items[3], scope=[*self.scope[:-1], self.note + " "], code=3)

    def test_registered_conflict_and_finished_collection_cannot_be_overridden_with_more_files(self):
        for refs, evidence in [([self.a, self.b], []), ([self.a], [self.tickets[0], self.events[0]])]:
            first = desk.collect(self.directory, self.note, refs, evidence)
            with self.assertRaisesRegex(ValueError, "NO_PENDING_QUESTION"):
                desk.collect(self.directory, self.note, refs, evidence + [self.events[1]], previous=first)
        pending = desk.collect(self.directory, self.note, [self.a], [])
        second = desk.collect(self.directory, self.note, [self.a], [self.events[1]], previous=pending)
        with self.assertRaisesRegex(ValueError, "NO_PENDING_QUESTION"):
            desk.collect(self.directory, self.note, [self.a], [self.events[1], self.tickets[0]], previous=second)

    def test_changed_page_original_and_rehashed_report_are_independently_rejected(self):
        args = [*self.start, "--item", self.items[3]]
        final = self.collect("full", *args)
        folder = Path(final["folder"])
        for name in ("index.html", "ticket.json", "events.jsonl"):
            path = folder / name
            raw = path.read_bytes()
            path.write_bytes(raw + b" ")
            self.assertEqual(self.check(3, final, *args)["reason"], "COLLECTION_CHANGED")
            path.write_bytes(raw)
        extra = folder / "stale"
        extra.write_bytes(b"unknown")
        self.assertEqual(self.check(3, final, *args)["reason"], "COLLECTION_FILES")
        extra.rename(self.root / 'extra')
        raw = folder / "collection.json"
        report = strict(raw.read_bytes())
        for key, value in [("review", False), ("trace", []), ("matched", {"events": 1, "ticket": 2}),
                           ("first_count", 0), ("previous_sha256", self.pin), ("inquiry", ["retry"])]:
            edited = report | {key: value}
            raw.write_bytes(canonical(edited))
            self.assertEqual(self.check(3, final, *args, pin=digest(edited))["reason"], "COLLECTION_MISMATCH")

    def test_only_requested_digests_reach_the_plugin_and_inquiry_waits_for_both(self):
        received = []
        def simulate(case):
            received.append(deepcopy(case))
            return desk.ledger.replay(case, tools=desk.TOOLS, query_for=desk.next_query)

        agent = OfflineDouble()
        inputs = [self.events[0], self.tickets[1], self.tickets[1]]
        note = "财务说退了，" + self.a
        first = desk.collect(self.directory, note, [self.c], inputs, dispatch=simulate, investigate=agent.run)
        self.assertEqual(agent.calls, [])
        final = desk.collect(self.directory, note, [self.c], [*inputs, self.events[1]],
                             previous=first, dispatch=simulate, investigate=agent.run)
        self.assertEqual([step["tool"] for step in final["trace"]], ["rp_evi_request", "rp_evi_reconcile"])
        self.assertEqual(final["inquiry"], ["state", "hold"])
        self.assertEqual([row["request"]["id"] for row in agent.calls], [self.c])
        self.assertEqual(received[1]["available"], [self.tickets[1]])
        self.assertEqual(received[1]["received"], [self.events[1]])
        for secret in [self.events[0], self.tickets[0], self.a, self.c, self.pin]:
            self.assertNotIn(secret.encode(), canonical(received))
        with self.assertRaisesRegex(ValueError, "COLLECTION_DISPATCH"):
            desk.collect(self.directory, note, [self.a], [], dispatch=lambda case: final["trace"])

    def test_a_plugin_cannot_change_the_recipient_or_report_a_missing_file_as_received(self):
        original = desk.collect(self.directory, self.note, [self.a], [self.events[0]])
        forged = deepcopy(original["trace"])
        forged[0]["result"]["requests"][0]["ask"] = "operator"
        with patch.object(desk.ledger, "replay", return_value=forged), self.assertRaisesRegex(ValueError, "COLLECTION_INVENTORY"):
            desk.collect(self.directory, self.note, [self.a], [self.events[0]])
        with self.assertRaisesRegex(ValueError, "NOT_REQUESTED"):
            desk.next_query({"references": [], "available": [], "received": ["extra"]},
                            {"request": {"requests": []}})

    def test_sdk_keeps_the_collection_separate_from_other_plugin_operations(self):
        case = {"references": [], "available": [], "received": []}
        worker = Mock()
        worker.get.return_value = {"op": "supplement_result", "case_sha256": digest(case), "trace": []}
        with self.assertRaisesRegex(ValueError, "SDK_CASE"):
            cli.native.run_session(worker, case, collection=True)
        worker.send.assert_called_once_with({"op": "refund_collection", "case": case})
        with self.assertRaisesRegex(ValueError, "CONFLICTING_MODES"):
            cli.native.run_session(worker, case, supplement=True, collection=True)

    def test_earlier_file_changed_during_collection_prevents_the_output(self):
        path = self.items[2]
        build = receive.package
        def change(report, files):
            result = build(report, files)
            path.write_bytes(path.read_bytes() + b" ")
            return result
        with patch.object(receive, "package", change):
            outcome = self.collect("changed", *self.start, code=3)
        self.assertEqual(outcome["reason"], "ITEM_CHANGED")
        self.assertFalse((self.root / "changed").exists())

    def test_attachment_count_size_outside_output_and_repeat_options(self):
        too_many = ["--item", self.items[0]] * 13
        self.assertEqual(self.collect("excess", *too_many, code=3)["reason"], "ITEMS")
        over = self.root / "large"
        over.write_bytes(b"z" * (receive.MAX_BYTES + 1))
        self.collect("large-files", "--item", over, code=3)
        self.collect("scope", *self.start, scope=[*self.scope[:3], "a" * 64, *self.scope[4:]], code=3)
        path = self.session / "not-an-output"
        call(3, "collect", *self.scope, *self.start, "--out", path)
        self.assertFalse(path.exists())
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
            cli.arguments().parse_args(list(map(str, ["collect", *self.scope, "--note", "repeat", "--out", self.root])))
        self.assertEqual(error.exception.code, 3)

    def test_collection_study_fixes_the_same_budget_and_distinguishes_pairing_from_release(self):
        self.assertEqual(study.subjects(self.batch, False), [1, 2, 3])
        with self.assertRaisesRegex(ValueError, "NEED_COMPLETE_TRIO"):
            study.subjects(self.batch, True)
        totals = {arm: 0 for arm in study.ARMS}
        for _, key, initial, response, requested, paired, _ in study.CASES:
            self.assertEqual(requested, study.direct(key, initial))
            for arm in study.ARMS:
                role = requested if arm in ("direct", "guided") else arm if requested else None
                score = study.score(key, initial, response, role)
                if arm == "guided":
                    self.assertEqual(score["complete"], int(paired))
                    self.assertEqual(score["already_supplied"], 0)
                totals[arm] += score["complete"]
        self.assertEqual(totals, {"registration": 2, "ticket": 3, "events": 5, "direct": 8, "guided": 8})


if __name__ == "__main__":
    unittest.main()
