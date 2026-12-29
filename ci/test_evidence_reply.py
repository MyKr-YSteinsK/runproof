"""Receive delayed replies without trusting a filename, a custodian claim or a supplied manifest."""
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from ci import evidence_reply_study as study
from ci.citation_checks import CitationChecks
from ci.claim_checks import ClaimChecks
from ci.clarification_checks import ClarificationChecks
from ci.dispute_checks import DisputeChecks
from ci.lookup_checks import LookupChecks
from ci.offer_checks import OfferChecks
from ci.one_question_checks import OneQuestionChecks
from ci.question_range_checks import RangeChecks
from ci.review_choice_checks import ReviewChoiceChecks
from community.openjiuwen import evidence as desk, reply_evidence as sender, review_evidence as cli

digest, encode = desk.digest, desk.encode
A, B = study.ORIGINALS
C = study.OTHER
X = study.WRONG[0]
P, Q, R, S = map(digest, (A, B, C, X))


def flags(option, paths):
    return [x for path in paths for x in (option, path)]


class ReplyTests(DisputeChecks, CitationChecks, ReviewChoiceChecks, ClaimChecks, LookupChecks, ClarificationChecks,
                 OfferChecks, OneQuestionChecks, RangeChecks, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.doc = encode({"references": study.ROWS + [["foreign", "config", [S], [S]]]})
        cls.slots = ["snapshot", "review", "approval", "receipt"]
        cls.book = desk.Register.load(cls.doc, digest(cls.doc), cls.slots)
        cls.first = desk.advance(cls.book, [])
        cls.issue = {x["to"]: x for x in desk.issued(cls.first)}

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stored = self.root / "handover"
        self.stored.mkdir()
        for name, raw in cli.contents(self.first).items():
            (self.stored / name).write_bytes(raw)
        self.register = self.root / "register.json"
        self.register.write_bytes(self.doc)
        self.registration = ["--register", self.register, "--expect-register-sha256", digest(self.doc)]
        self.a, self.b, self.c, self.x = [self.root / f"private-{i}.dat" for i in range(4)]
        for path, data in zip((self.a, self.b, self.c, self.x), (A, B, C, X)):
            path.write_bytes(data)
        self.request = self.stored / self.issue["config"]["file"]
        self.current = {"report_sha256": digest(encode(self.first)), "folder": self.stored}

    def grant(self, files=(), owner="config", allowed=None):
        issued = self.issue[owner]
        if allowed is None:
            allowed = self.slots[:3] if owner == "config" else ["receipt"]
        return [*self.registration, "--owner", owner, *flags("--allow-slot", allowed),
                "--request", self.stored / issued["file"], "--reference", issued["reference"],
                *flags("--file", files)]

    def send(self, grant, prepare=None, out=None):
        args = ["check", *grant] if prepare is None else [
            "prepare", *grant, "--expect-selection-sha256", prepare, "--out", out or self.root / "reply"]
        return sender.execute(sender.parser().parse_args(list(map(str, args))))

    def pack(self, name, files, owner="config"):
        grant = self.grant(files, owner)
        checked = self.send(grant)
        folder = self.root / name
        prepared = self.send(grant, checked["selection_sha256"], folder)
        return folder, prepared["reply_sha256"]

    def receive(self, name, parcels, old=None, files=(), agent=None, loose=(), out=None):
        old = old or self.current
        args = ["add", *self.registration, *flags("--slot", self.slots),
                "--folder", old["folder"], "--expect-report-sha256", old["report_sha256"],
                *flags("--file", files), *flags("--reply", loose), "--out", out or self.root / name]
        for folder, pin in parcels:
            args.extend(["--parcel", folder, pin])
        if agent:
            args.extend(["--sdk-python", sys.executable])
        opts = cli.parser(bool(agent)).parse_args(list(map(str, args)))
        return cli.execute(opts, agent, "TEST" if agent else cli.PORTABLE)

    def test_exact_bytes_out_of_order_and_only_one_for_shared_rows(self):
        before = set(self.root.iterdir())
        grant = self.grant([self.x, self.b, self.c, self.a, self.a])
        check = self.send(grant)
        self.assertEqual(set(self.root.iterdir()), before)
        self.assertEqual(check["status"], "READY")
        self.assertEqual({x["file"]: x["rows"] for x in check["selected"]}, {2: [3], 4: [1, 2]})
        self.assertEqual(check["excluded"], [{"file": 1, "reason": "OTHER_SLOT"}, {"file": 3, "reason": "OTHER_SLOT"}])
        self.assertEqual(check["copies"], [{"file": 5, "copy_of": 4}])
        prepared = self.send(grant, check["selection_sha256"])
        self.assertFalse(prepared["sent"] or prepared["writes_authorized"] or prepared["issuer_verified"])
        folder = self.root / "reply"
        raw = (folder / "reply.json").read_bytes()
        self.assertEqual(digest(raw), prepared["reply_sha256"])
        self.assertEqual(set(desk.ledger.plugins.decode(raw)), {"schema", "reference", "provided", "writes_authorized"})
        self.assertEqual({p.name for p in folder.iterdir()}, {"reply.json", "original-01.bin", "original-02.bin"})
        self.assertEqual({(folder / name).read_bytes() for name in prepared["files"]}, {A, B})
        for secret in [str(self.root), "private-", "foreign", S, R, X.decode(), C.decode()]:
            self.assertNotIn(secret.encode(), raw + encode(prepared))

    def test_partial_reply_preserves_the_original_item_number_and_never_pads(self):
        number = self.first["requests"][self.request.name]["sha256"].index(Q) + 1
        grant = self.grant([self.b, self.x])
        result = self.send(grant)
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["missing"], [{"item": 3 - number, "rows": [1, 2]}])
        folder, _ = self.pack("partial", [self.b])
        self.assertEqual((folder / desk.original_name(number)).read_bytes(), B)
        self.assertFalse((folder / desk.original_name(3 - number)).exists())

    def test_only_positions_and_reasons_for_excluded_material_stay_in_local_preview(self):
        extra = self.root / "wrong.dat"
        extra.write_bytes(b"private notes")
        preview = self.send(self.grant([extra, self.x, self.c], allowed=self.slots[:3] + ["foreign"]))
        self.assertEqual(preview["excluded"], [{"file": 1, "reason": "UNLISTED"},
                                               {"file": 2, "reason": "NOT_REQUESTED"},
                                               {"file": 3, "reason": "OTHER_SLOT"}])
        for value in (digest(extra.read_bytes()), S, R, extra.name, "foreign"):
            self.assertNotIn(value.encode(), encode(preview))

    def test_unrequested_files_or_empty_inbox_do_not_produce_an_empty_parcel(self):
        for files in [[], [self.c, self.x]]:
            grant = self.grant(files)
            check = self.send(grant)
            self.assertEqual(check["status"], "NONE_AVAILABLE")
            with self.assertRaisesRegex(ValueError, "NO_MATCH"):
                self.send(grant, check["selection_sha256"])
            self.assertFalse((self.root / "reply").exists())

    def test_wrong_request_register_custodian_or_grant_stops_before_candidate_reads(self):
        grant = self.grant([self.a])
        variants = []
        for flag, value, reason in [("--owner", "operator", "WRONG_CUSTODIAN"),
                                    ("--owner", "unknown", "WRONG_CUSTODIAN"),
                                    ("--expect-register-sha256", P, "WRONG_REGISTER"),
                                    ("--reference", self.issue["operator"]["reference"], "WRONG_REFERENCE"),
                                    ("--request", self.stored / self.issue["operator"]["file"], "WRONG_REFERENCE")]:
            changed = grant.copy()
            changed[changed.index(flag) + 1] = value
            variants.append((changed, reason))
        variants.extend([(self.grant([self.a], allowed=["snapshot", "review"]), "OUT_OF_SCOPE"),
                         (self.grant([self.a], allowed=["snapshot", "approval"]), "SHARED_SCOPE"),
                         (self.grant([self.a], allowed=self.slots), "CHECK_CUSTODY")])
        with patch.object(cli, "inventory", side_effect=AssertionError("read a candidate")):
            for changed, reason in variants:
                with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                    self.send(changed, P)
        self.assertFalse((self.root / "reply").exists())

    def test_rehashed_malformed_requests_do_not_expand_the_grant(self):
        req = self.first["requests"][self.request.name]
        good = encode(req)
        invalid = [encode({**req, **change}) for change in [
            {"sha256": []}, {"sha256": [P, P]}, {"sha256": [P.upper()]}, {"sha256": [P, R]},
            {"sha256": [P, S]}, {"sha256": [True]}, {"schema": "other"}, {"file": "../private.dat"},
            {"writes_authorized": True}, {"writes_authorized": 0}, {"to": "unknown"}]]
        with patch.object(cli, "inventory", side_effect=AssertionError("read a candidate")):
            for raw in [*invalid, good + b" ", b'{"to":"config",' + good[1:]]:
                self.request.write_bytes(raw)
                grant = self.grant([self.a])
                grant[grant.index("--reference") + 1] = desk.reference(digest(self.doc), P, raw)
                with self.subTest(raw=raw), self.assertRaises(ValueError):
                    self.send(grant, P)

    def test_unselected_unknown_or_conflicting_owner_keeps_files_local(self):
        for owner in ["unknown", "Unknown", "admin"]:
            raw = encode({"references": study.ROWS + [["extra", owner, [P], [P]]]})
            book = desk.Register.load(raw, digest(raw), self.slots[:3])
            request = self.request.read_bytes()
            with self.assertRaisesRegex(ValueError, "CHECK_CUSTODY"):
                desk.check_request(request, book, "config", desk.reference(digest(raw), P, request))

    def test_confirmation_binds_position_candidate_bytes_and_scope_even_for_unchosen_files(self):
        grant = self.grant([self.a, self.x])
        pin = self.send(grant)["selection_sha256"]
        for changed in [self.grant([self.x, self.a]), self.grant([self.a, self.c]),
                        self.grant([self.a, self.x], allowed=self.slots[:3] + ["foreign"])]:
            with self.assertRaisesRegex(ValueError, "SELECTION_CHANGED"):
                self.send(changed, pin)
        self.a.write_bytes(B)
        with self.assertRaisesRegex(ValueError, "SELECTION_CHANGED"):
            self.send(grant, pin)
        self.assertFalse((self.root / "reply").exists())

    def test_input_swapped_during_copy_or_final_check_is_not_published(self):
        grant = self.grant([self.a])
        pin = self.send(grant)["selection_sha256"]
        read = cli.read
        for target in (self.a, self.register, self.request):
            original = target.read_bytes()
            seen = 0

            def swap(path, *args):
                nonlocal seen
                value = read(path, *args)
                if path == target:
                    seen += 1
                    if seen == 1:
                        target.write_bytes(X)
                return value

            with patch.object(cli, "read", side_effect=swap), self.assertRaisesRegex(ValueError, "INPUT_CHANGED"):
                self.send(grant, pin)
            self.assertFalse((self.root / "reply").exists())
            target.write_bytes(original)

    def test_no_overwrite_or_output_inside_a_handover(self):
        grant = self.grant([self.a])
        pin = self.send(grant)["selection_sha256"]
        for path in [self.root, self.a, self.stored / "new"]:
            with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS|INSIDE_PRIOR"):
                self.send(grant, pin, path)
        self.assertEqual(self.a.read_bytes(), A)
        cli.check_output(self.stored, cli.contents(self.first))

    def test_two_parcels_equal_the_ordered_originals_and_preserve_omissions(self):
        config = self.pack("config", [self.b, self.a])
        operator = self.pack("operator", [self.c], "operator")
        received = self.receive("received", [operator, config])
        self.assertEqual((received["missing"], received["omitted"], received["status"]), (0, 1, "REVIEW_REQUIRED"))
        self.assertEqual([x["requested_in"] for x in received["parcels"]], [1, 1])
        paths = [p / name for (p, _), item in zip([operator, config], received["parcels"]) for name in item["files"]]
        self.assertEqual({p.read_bytes() for p in paths}, {A, B, C})
        loose = self.receive("by-file", [], loose=paths)
        self.assertEqual(received["report_sha256"], loose["report_sha256"])
        cli.check_output(Path(received["folder"]), {p.name: p.read_bytes() for p in Path(loose["folder"]).iterdir()})

    def test_late_replies_use_original_item_numbers_after_request_shrinks_and_files_are_renumbered(self):
        one, two = self.pack("A", [self.a]), self.pack("B", [self.b])
        operator = self.pack("C", [self.c], "operator")
        second = self.receive("next", [one])
        self.assertEqual(second["missing"], 2)
        with self.assertRaisesRegex(ValueError, "NO_LONGER_REQUESTED"):
            self.receive("duplicate", [one], second, [self.a])
        self.assertFalse((self.root / "duplicate").exists())
        third = self.receive("later", [two], second, [self.a])
        latest, = third["issued"]
        old = self.issue["operator"]
        self.assertEqual(latest["request_sha256"], old["request_sha256"])
        self.assertNotEqual(latest["reference"], old["reference"])
        self.assertNotEqual(latest["file"], old["file"])
        final = self.receive("last", [operator], third, [self.a, self.b])
        self.assertEqual(final["parcels"][0]["requested_in"], 1)
        self.assertTrue(final["complete"])
        result = desk.ledger.plugins.decode((Path(final["folder"]) / "report.json").read_bytes())
        self.assertEqual([x["missing"] for x in result["rounds"]], [3, 2, 1, 0])

    def test_a_new_partial_request_cannot_be_presented_to_the_older_batch(self):
        second = self.receive("next", [], loose=[self.a])
        new = next(x for x in second["issued"] if x["to"] == "config")
        grant = self.grant([self.b])
        grant[grant.index("--request") + 1] = Path(second["folder"]) / new["file"]
        grant[grant.index("--reference") + 1] = new["reference"]
        pin = self.send(grant)["selection_sha256"]
        reply = self.send(grant, pin)
        pack = (self.root / "reply", reply["reply_sha256"])
        with self.assertRaisesRegex(ValueError, "UNKNOWN_REQUEST"):
            self.receive("too-early", [pack])
        result = self.receive("current", [pack], second, [self.a])
        self.assertEqual(result["parcels"][0]["requested_in"], 2)

    def test_overlapping_partial_or_foreign_parcels_stop_the_whole_delivery_before_dispatch(self):
        one = self.pack("A", [self.a])
        both = self.pack("AB", [self.a, self.b])
        other = self.pack("C", [self.c], "operator")
        second = self.receive("next", [one])
        agent = Mock(side_effect=AssertionError("no SDK for bad parcels"))
        with self.assertRaisesRegex(ValueError, "NO_LONGER_REQUESTED"):
            self.receive("partial", [other, both], second, [self.a], agent)
        with self.assertRaisesRegex(ValueError, "REPEATED_ORIGINAL"):
            self.receive("overlap", [one, both], agent=agent)
        with self.assertRaisesRegex(ValueError, "WRONG_REPLY"):
            self.receive("swapped", [other, (one[0], both[1])], agent=agent)
        self.assertFalse(any((self.root / n).exists() for n in ["partial", "overlap", "swapped"]))
        agent.assert_not_called()

    def test_bogus_rehashed_manifest_extra_member_and_swapped_bytes_fail(self):
        folder, pin = self.pack("operator", [self.c], "operator")
        raw = (folder / "reply.json").read_bytes()
        doc = desk.ledger.plugins.decode(raw)
        agent = Mock(side_effect=AssertionError("not requested"))
        for patch_data in [{"provided": [2]}, {"provided": [True]}, {"provided": [1, 1]}, {"provided": []},
                           {"provided": [0]}, {"file": "../other.dat"}, {"writes_authorized": 0},
                           {"schema": "other"}, {"reference": P}, {"reference": self.issue["config"]["reference"]}]:
            modified = encode({**doc, **patch_data})
            (folder / "reply.json").write_bytes(modified)
            with self.subTest(change=patch_data), self.assertRaises(ValueError):
                self.receive("unsafe", [(folder, digest(modified))], agent=agent)
        (folder / "reply.json").write_bytes(raw)
        member = folder / "original-01.bin"
        member.write_bytes(A)
        with self.assertRaisesRegex(ValueError, "WRONG_ORIGINAL"):
            self.receive("unsafe", [(folder, pin)], agent=agent)
        member.rename(folder / "unexpected.bin")
        with self.assertRaisesRegex(ValueError, "EXTRA_FILE"):
            self.receive("unsafe", [(folder, pin)], agent=agent)
        (folder / "unexpected.bin").rename(self.root / "kept.bin")
        with self.assertRaisesRegex(ValueError, "MISSING_FILE"):
            self.receive("unsafe", [(folder, pin)], agent=agent)
        agent.assert_not_called()
        self.assertFalse((self.root / "unsafe").exists())

    def test_recheck_historical_files_and_reject_outputs_inside_responses(self):
        one = self.pack("A", [self.a])
        two = self.pack("B", [self.b])
        second = self.receive("next", [one])
        with self.assertRaisesRegex(ValueError, "INVENTORY_CHANGED"):
            self.receive("missing", [two], second, [self.x])
        with self.assertRaisesRegex(ValueError, "INSIDE_PARCEL"):
            self.receive("unused", [two], second, [self.a], out=two[0] / "nested")
        self.assertFalse((two[0] / "nested").exists())

    def test_change_during_agent_check_leaves_no_handover_and_does_not_project_sender_fields(self):
        pack = self.pack("C", [self.c], "operator")

        def dispatch(_python, _folder, case):
            desk.check_projection(case)
            self.assertEqual(case["received"], [R])
            self.assertEqual(set(case), {"references", "available", "received"})
            for field in ["operator", "config", "private", self.issue["operator"]["reference"], S, pack[1]]:
                self.assertNotIn(field, encode(case).decode())
            (pack[0] / "reply.json").write_bytes(b"{}")
            return desk.ledger.replay(case, tools=desk.TOOLS, query_for=desk.next_query)

        with self.assertRaisesRegex(ValueError, "WRONG_REPLY"):
            self.receive("interrupted", [pack], agent=dispatch)
        self.assertFalse((self.root / "interrupted" / "handover").exists())

    def test_bounded_counts_repeated_flags_and_mixed_modes_are_invalid(self):
        with self.assertRaisesRegex(ValueError, "FILE_COUNT"):
            self.send(self.grant([self.a] * 33))
        with self.assertRaisesRegex(ValueError, "PARCEL_COUNT"):
            self.receive("invalid", [(self.root, P)] * 17)
        with redirect_stderr(StringIO()):
            with self.assertRaisesRegex(ValueError, "ARGUMENTS"):
                self.send(self.grant([self.a]) + ["--owner", "operator"])
            with self.assertRaisesRegex(ValueError, "ARGUMENTS"):
                self.receive("invalid", [(self.root, P)], loose=[self.a])

    def test_selection_study_checks_originals_even_when_total_counts_match(self):
        result = study.choice_study()
        self.assertEqual(result["cases"], 96)
        self.assertEqual(result["available_requested_files"], 64)
        self.assertEqual(result["expected_names"], dict(outside=30, missed=30, duplicate=0, files=64))
        self.assertEqual(result["by_request"], dict(outside=0, missed=0, duplicate=0, files=64))
        self.assertEqual(result["everything"], dict(outside=81, missed=0, duplicate=45, files=237))

    def test_arrival_study_refuses_only_groups_that_include_satisfied_requests(self):
        self.assertEqual(study.arrival_study(), dict(accepted=10, refused=14, wrongly_accepted=0, wrongly_refused=0))


if __name__ == "__main__":
    unittest.main()
