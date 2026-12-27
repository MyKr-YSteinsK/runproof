"""A request is registered independently. Bytes can fill its two slots, never choose the request."""
from contextlib import redirect_stderr
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from ci import refund_relay_checks as relay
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

    def relay_inputs(self, first="T", *, turn=2, second=None, late=False):
        self.work, session = relay.bind(self, self.session, "rpf-463")
        self.files = {"T": self.work / "ticket", "E": session / f"turns/{turn:02}/events.jsonl",
                      "W": session / f"turns/{1 if turn != 1 else 3:02}/events.jsonl"}
        self.files["T"].write_bytes(canonical(self.directory.packets[turn]))
        note = ["--note", self.note]
        refs = ["--original", "events:" + self.events[turn - 1]]
        items = [arg for mark in first for arg in ("--item", self.files[mark])]
        scope = ["--session", session, "--expect-manifest-sha256", self.pin, *note, *items]
        prefix = [] if late else refs
        old = call(2, "collect", *scope, *prefix, "--out", self.work / "original")
        args = ["--session", session, self.pin, *note, *refs, *items, "--collection", old["folder"],
                old["collection_sha256"]]
        if second or late:
            extra = ["--reply-original", refs[-1]] if late else ["--add", self.files[second]]
            newer = call(2, "collect", *scope, *prefix, *self.prior(old), *extra, "--out", self.work / "second")
            if second:
                args.extend(["--item", self.files[second]])
            args.extend(["--collection", newer["folder"], newer["collection_sha256"]])
        return args

    def test_relay_adopts_wrong_second_file_and_checks_all_three_arrivals_without_reissuing(self):
        args = self.relay_inputs(second="W")
        with patch.object(relay.cli.native, "session", side_effect=AssertionError), \
                patch.object(relay.cli.refund_case.source, "start", side_effect=AssertionError):
            old = relay.call(2, "open", *args)
            supply = ["--files", self.files["E"]]
            full = relay.call(2, "add", *args, *relay.prior(old), *supply)
            replay = relay.call(2, "verify", *args, *relay.prior(full), *supply)
        self.assertTrue(replay["recomputed"] and replay["complete"] and replay["review"])
        self.assertEqual(replay["matched"], {"ticket": 1, "events": 3})
        self.assertEqual(replay["excluded"], [2])
        self.assertEqual(replay["selected"]["decision"], "hold")
        self.assertEqual(replay["relay_sha256"], full["relay_sha256"])
        folder = Path(full["folder"])
        rec = strict((folder / "relay.json").read_bytes())
        self.assertEqual([b["adopted_collection_sha256"] for b in rec["batches"]], [args[11], args[-1], None])
        self.assertEqual(rec["batches"][2]["previous_relay_sha256"], old["relay_sha256"])
        for mark, file in (("T", "ticket.json"), ("E", "events.jsonl")):
            self.assertEqual((folder / "collection" / file).read_bytes(), self.files[mark].read_bytes())

    def test_relay_late_registration_keeps_both_legacy_anchors_and_issues_only_after_selection(self):
        args = self.relay_inputs(late=True)
        received = relay.call(2, "open", *args)
        self.assertEqual(received["batches"], 1)
        self.assertEqual([r["to"] for r in received["issued"]], ["operator"])
        self.assertEqual(relay.call(3, "open", *args[:-3])["reason"], "SOURCE_BINDING")
        data = strict((Path(received["folder"]) / "relay.json").read_bytes())
        self.assertEqual([r["registered"] for r in data["source"]["collections"]], [False, True])

    def test_relay_rejects_unregistered_mislabelled_conflicting_and_different_original_references(self):
        args = self.relay_inputs()
        out = self.work / "refused"
        for changes in ([], ["--original", "ticket:" + self.events[1]], args[5:7] + ["--original", self.a],
                        ["--original", self.a], ["--original", "ticket:" + "f" * 64]):
            relay.call(3, "open", *args[:5], *changes, *args[7:], "--out", out)
        self.assertFalse(out.exists())

    def test_relay_conflicting_original_order_and_removal_of_second_receipt_stop(self):
        args = self.relay_inputs(second="W")
        old = relay.call(2, "open", *args)
        for wrong in (args[:-3], [*args[:-1], "f" * 64], args[:-5], [*args[:-4], self.files["E"], *args[-3:]]):
            relay.call(3, "verify", *wrong, *relay.prior(old))
        (Path(args[-2]) / "index.html").write_bytes(b"changed")
        relay.call(3, "open", *args)

    def test_relay_keeps_identity_and_review_separate_on_clean_booking_and_rollback(self):
        for turn, action in ((1, "confirmed"), (3, "rolled_back")):
            args = self.relay_inputs("E", turn=turn)
            old = relay.call(2, "open", *args)
            self.assertEqual([r["to"] for r in old["issued"]], ["initiator"])
            reply = relay.supplied(self.work / "answer", old["issued"][0], self.files["T"])
            result = relay.call(0, "add", *args, *relay.prior(old), *reply)
            self.assertFalse(result["review"])
            self.assertEqual(result["selected"]["decision"], action)
            self.assertEqual(result["status"], "CHECKED")
            self.assertTrue(relay.call(0, "verify", *args, *relay.prior(result), *reply)["complete"])
            call_again = relay.call(3, "add", *args, *relay.prior(result), *reply, *reply)
            self.assertEqual(call_again["reason"], "ALREADY_COMPLETE")

    def test_relay_old_request_still_missing_after_renumbering_but_repeated_reply_stops(self):
        args = self.relay_inputs("")
        initial = relay.call(2, "open", *args)
        issuer, operator = initial["issued"]
        reply = relay.supplied(self.work / "event", operator, self.files["E"])
        arrival = relay.supplied(self.work / "ticket-reply", issuer, self.files["T"])
        middle = relay.call(2, "add", *args, *relay.prior(initial), *arrival)
        self.assertNotEqual(middle["issued"][0]["file"], operator["file"])
        repeat = relay.call(3, "add", *args, *relay.prior(middle), *arrival, *arrival)
        self.assertEqual(repeat["reason"], "NO_LONGER_REQUESTED")
        result = relay.call(2, "add", *args, *relay.prior(middle), *arrival, *reply)
        doc = strict((Path(result["folder"]) / "relay.json").read_bytes())
        self.assertEqual(doc["batches"][-1]["reply"]["requested_in"], 1)
        self.assertEqual(doc["matched"], {"ticket": 1, "events": 2})
        relay.call(3, "verify", *args, *relay.prior(result), *reply, *arrival)

    def test_relay_rebuilds_mixed_loose_and_sealed_deliveries_from_earlier_files(self):
        args = self.relay_inputs()
        old = relay.call(2, "open", *args)
        extra = ["--files", self.files["W"]]
        wrong = relay.call(2, "add", *args, *relay.prior(old), *extra)
        reply = relay.supplied(self.work / "sealed", old["issued"][0], self.files["E"])
        got = relay.call(2, "add", *args, *relay.prior(wrong), *extra, *reply)
        latest = relay.prior(got)
        self.assertEqual(relay.call(2, "verify", *args, *latest, *extra, *reply)["excluded"], [2])
        for history in (reply, extra, [*extra, "--files", self.files["E"]], ["--files", *self.files.values()]):
            relay.call(3, "verify", *args, *latest, *history)
        self.assertEqual(relay.call(3, "add", *args, *relay.prior(wrong), *extra, *extra)["reason"], "NO_NEW_FILE")

    def test_relay_rejects_wrong_reference_extra_file_missing_wrong_or_modified_parcel(self):
        args = self.relay_inputs()
        old = relay.call(2, "open", *args)
        start = ["add", *args, *relay.prior(old)]
        req, = old["issued"]
        for option in ("reference", "hash", "extra", "missing", "tampered", "wrong"):
            parcel = self.work / option
            request = {"reference": "c" * 64 + "." + "d" * 64} if option == "reference" else req
            sent = relay.supplied(parcel, request, self.files["W" if option == "wrong" else "E"])
            original = parcel / "original-01.bin"
            if option == "tampered":
                original.write_bytes(original.read_bytes() + b" ")
            if option == "hash":
                sent[-1] = "a" * 64
            if option == "extra":
                (parcel / "private.txt").write_bytes(b"do not copy")
            if option == "missing":
                original.unlink()
            out = self.work / "not-created"
            relay.call(3, *start, *sent, "--out", out)
            self.assertFalse(out.exists())

    def test_relay_preserves_the_fifth_batch_and_stops_when_the_budget_is_spent(self):
        args = self.relay_inputs()
        latest = relay.call(2, "open", *args)
        files = []
        for n in range(2, 6):
            other = self.work / str(n)
            other.write_text(str(n), encoding="ascii")
            files.extend(["--files", other])
            latest = relay.call(2, "add", *args, *relay.prior(latest), *files)
            self.assertEqual(latest["limit_reached"], n == 5)
            self.assertEqual(bool(latest["issued"]), n < 5)
        over = relay.call(3, "add", *args, *relay.prior(latest), *files, "--files", self.files["E"])
        self.assertEqual(over["reason"], "LIMIT")

    def test_relay_blocks_only_copies_and_limits_file_count_and_size_without_losing_the_prior(self):
        args = self.relay_inputs()
        latest = relay.call(2, "open", *args)
        start = ["add", *args, *relay.prior(latest), "--files"]
        large = self.work / "extra"
        large.write_bytes(b"x" * (receive.MAX_BYTES + 1))
        for files, reason in (([large], "FILE_SIZE"), ([self.files["T"]], "NO_NEW_FILE"),
                              ([self.files["W"]] * 12, "LIMIT")):
            self.assertEqual(relay.call(3, *start, *files)["reason"], reason)
        full = relay.call(2, *start, *[self.files["W"]] * 11)
        self.assertTrue(full["limit_reached"] and not full["issued"])
        self.assertTrue(relay.call(2, *start, self.files["E"])["complete"])

    def test_relay_refuses_newly_hashed_conclusions_and_complete_views_that_drop_wrong_arrivals(self):
        args = self.relay_inputs(second="W")
        old = relay.call(2, "open", *args)
        new = ["--files", self.files["E"]]
        result = relay.call(2, "add", *args, *relay.prior(old), *new)
        folder = Path(result["folder"])
        path = folder / "relay.json"
        checked = strict(path.read_bytes())
        for field, value in (("review", False), ("excluded", []), ("batches", checked["batches"][1:]),
                             ("writes_authorized", True), ("matched", {"ticket": 1, "events": 2})):
            doc = checked | {field: value}
            path.write_bytes(canonical(doc))
            response = relay.call(3, "verify", *args, "--prior", folder, digest(doc), *new)
            self.assertEqual(response["reason"], "RELAY_MISMATCH")

    def test_relay_verifies_the_entire_output_including_other_pages_and_downloads(self):
        args = self.relay_inputs()
        old = relay.call(2, "open", *args)
        root = Path(old["folder"])
        for name in ("index.html", "desk/request-01.json", "desk/report.json", "collection/ticket.json",
                     "collection/index.html", "register.json"):
            path = root / name
            saved = path.read_bytes()
            path.write_bytes(saved + b" ")
            relay.call(3, "verify", *args, *relay.prior(old))
            path.write_bytes(saved)
        (root / "desk/private").write_bytes(b"extra")
        self.assertEqual(relay.call(3, "verify", *args, *relay.prior(old))["reason"], "RELAY_FILES")

    def test_relay_stops_wrong_tools_and_undelivered_inquiries_never_see_the_wrong_digest(self):
        from community.openjiuwen import evidence
        from integrations.openjiuwen.inquiry import refund_relay
        args = self.relay_inputs(second="W")
        origin = relay.cli.source(relay.cli.parse(list(map(str, ["open", *args]))))
        agent = OfflineDouble()
        calls = []

        def dispatch(payload):
            calls.append(deepcopy(payload))
            return evidence.ledger.replay(payload, tools=evidence.TOOLS, query_for=evidence.next_query)

        earlier = refund_relay.adopt(origin, dispatch=dispatch, investigate=agent.run)
        self.assertEqual(agent.calls, [])
        self.assertEqual(len(calls), 2)
        event = self.files["E"].read_bytes()
        with self.assertRaisesRegex(ValueError, "SDK_DISAGREEMENT"):
            earlier.extend([event], dispatch=lambda _: [], investigate=agent.run)
        self.assertEqual(agent.calls, [])
        received = earlier.extend([event], dispatch=dispatch, investigate=agent.run)
        self.assertEqual(len(agent.calls), 1)
        self.assertEqual(agent.calls[0], self.directory.packets[2]["entries"][0]["source"])
        self.assertEqual(calls[-1]["received"], [self.events[1]])
        for secret in (self.note, self.a, self.c, self.events[0], self.events[2], self.pin, str(self.work)):
            self.assertNotIn(secret, str(calls))
        self.assertEqual(received.result["inquiry"], [s["action"] for s in
                         self.directory.packets[2]["entries"][0]["report"]["steps"]])

    def test_relay_changed_original_during_replay_gets_no_final_report(self):
        args = self.relay_inputs()
        target = self.work / "interrupted"
        original = relay.cli.apply
        def change(*values, **kwargs):
            built = original(*values, **kwargs)
            self.files["T"].write_bytes(b"unexpected")
            return built
        with patch.object(relay.cli, "apply", change):
            relay.call(3, "open", *args, "--out", target)
        self.assertFalse((target / "relay/relay.json").exists())

    def test_relay_disallows_extra_execution_paths_and_output_inside_an_earlier_package(self):
        args = self.relay_inputs()
        with patch.object(relay.cli.native, "session", side_effect=AssertionError):
            self.assertEqual(relay.call(3, "open", *args, "--sdk-python", self.files["T"])["reason"],
                             "USE_PINNED_PROJECT_SDK")
        old = relay.call(2, "open", *args)
        inside = Path(old["folder"]) / "desk/copy"
        for forbidden in (inside, self.root / "outside", self.work, Path(args[-2]) / "child"):
            relay.call(3, "add", *args, *relay.prior(old), "--files", self.files["E"], "--out", forbidden)
        self.assertFalse(inside.exists())
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as invalid:
            relay.cli.parse(list(map(str, ["verify", *args, *relay.prior(old), *relay.prior(old)])))
        self.assertEqual(invalid.exception.code, 3)

    def test_relay_delivery_comparison_preserves_the_option_to_withhold_and_counts_extra_bytes(self):
        from ci.refund_relay_study import compare
        from integrations.openjiuwen.inquiry import refund_relay
        args = self.relay_inputs()
        origin = relay.cli.source(relay.cli.parse(list(map(str, ["open", *args]))))
        start = refund_relay.adopt(origin)
        events = [self.items[i].read_bytes() for i in (1, 3, 5)]
        report = compare(start, events, events[1])
        self.assertEqual([r["availability"] for r in report["rows"]], ["available"] * 3 + ["absent", "withheld"])
        totals = report["totals"]
        self.assertEqual([totals[key]["complete"] for key in ("all", "first", "requested")], [3, 1, 3])
        self.assertEqual(totals["all"]["other_files"], 8)
        self.assertEqual(totals["requested"]["other_files"], 0)
        self.assertEqual(totals["requested"]["bytes"], 3 * len(events[1]))
        for row in report["rows"]:
            self.assertEqual([r["review"] for r in row["results"].values()], [1, 1, 1])
        for trial in report["rows"][-2:]:
            self.assertFalse(trial["selected"])
        with self.assertRaisesRegex(ValueError, "EVENT_REGISTRATION"):
            compare(start, events, events[0])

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
