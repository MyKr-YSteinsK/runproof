"""Independent scope, omissions and cross-package conflicts in the actual checkout and CLI."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ci import test_timeout_experiment as sessions
from demo import shift as cli
from integrations.openjiuwen.inquiry import imports, roster, roster_example, session, shift, ticket, web_verify
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def pack(*packets):
    return shift.send(packets)[0]


def pair(batch):
    return batch, digest(batch["register"])


def check(book, *groups):
    return roster.reconcile(book, digest(book), list(map(pair, groups)))


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.book, self.files = roster_example.exercise()
        self.saved, self.rolled, self.empty, self.foreign = (self.files[k] for k in ("saved", "rollback", "missing", "other"))

    def test_separate_zero_holds_conceal_two_conflicting_snapshots(self):
        for left, right in [(self.saved, self.rolled), (self.rolled, self.saved)]:
            self.assertFalse(left["report"]["pending"] or right["report"]["pending"])
            combined = check(self.book, left, right)
            self.assertTrue(combined["covered"])
            self.assertEqual((combined["status"], combined["pending"], combined["new_holds"]), ("REVIEW", 1, 1))
            self.assertEqual(combined["cases"][0]["files"], ["1.1", "2.1"])
            findings = {f["code"]: f["at"] for f in combined["cases"][0]["findings"]}
            self.assertEqual(findings["TRANSACTION_CONFLICT"], ["1.1.1.state", "2.1.1.state"])
            self.assertEqual(set(findings["ROLLBACK_CONFLICT"]),
                             {"1.1.1.state", "2.1.1.row1"} if left is self.rolled else {"2.1.1.state", "1.1.1.row1"})
            self.assertFalse(combined["writes_authorized"] or combined["issuer_verified"])

    def test_equal_counts_and_versions_cannot_hide_another_operation(self):
        swapped = check(self.book, self.saved, self.foreign)
        self.assertEqual([i["match"] for i in swapped["items"]], ["PRESENT", "NOT_REGISTERED"])
        self.assertEqual(swapped["other"][0]["reason"], "OUTSIDE_SCOPE")
        self.assertEqual((swapped["received"], swapped["pending"], swapped["covered"]), (1, 0, False))

    def test_stage_requires_known_slot_and_never_guesses_the_contents(self):
        self.assertEqual(check(self.book, self.saved)["items"][1]["match"], "NOT_REGISTERED")
        waiting = check(self.book, self.saved, self.empty)
        self.assertEqual(waiting["items"][1]["match"], "IN_REGISTER_MISSING")
        self.assertEqual(waiting["items"][1]["at"], ["2.1"])
        register = self.foreign["register"]
        unknown = shift.receive(register, digest(register), [])[0]
        uncertain = check(self.book, self.saved, unknown)
        self.assertEqual(uncertain["items"][1]["match"], "UNLOCATED")
        self.assertEqual(uncertain["missing"], ["2.1"])
        current = shift.supply(*pair(self.empty), self.rolled["packets"])[0]
        self.assertEqual(check(self.book, self.saved, current), check(self.book, self.saved, self.rolled))

    def test_unbound_and_substituted_snapshot_cannot_attest_to_a_source(self):
        entry = self.saved["packets"][0]["entries"][0]
        plain = pack(ticket.issue(entry["source"]))
        foreign = pack(ticket.issue(entry["source"], origin=entry["origin"] | {"snapshot_sha256": "a" * 64}))
        for group, gap in [(plain, "UNBOUND"), (foreign, "DIFFERENT_SOURCE")]:
            result = check(self.book, group, self.rolled)
            self.assertEqual(result["received"], 1)
            self.assertEqual(result["other"][0]["reason"], gap)
            self.assertFalse(result["covered"])

    def test_preserve_earlier_intent_and_check_unlisted_later_evidence(self):
        intent, saved, _ = roster_example.originals()
        first = imports._config_source(intent, digest(intent), None, None)
        later = imports._config_source(intent, digest(intent), saved, digest(saved))
        old = ticket.issue(first[0], origin=first[1])
        new = ticket.issue(later[0], previous=old, origin=later[1])
        book, _ = roster.assemble([first, later])
        report = check(book, pack(new))
        self.assertEqual([x["match"] for x in report["items"]], ["IN_HISTORY", "PRESENT"])
        self.assertEqual(report["status"], "CHECKED")
        base, _ = roster.assemble([first])
        self.assertEqual(check(base, pack(old))["pending"], 1)
        revised = check(base, pack(new))
        self.assertEqual(revised["other"][0]["reason"], "DIFFERENT_SOURCE")
        self.assertEqual(revised["status"], "INCOMPLETE")

    def test_duplicate_does_not_count_twice_or_create_a_spurious_branch(self):
        repeated = pack(self.saved["packets"][0], self.foreign["packets"][0])
        result = check(self.book, self.saved, repeated)
        self.assertEqual(result["copies"], [{"first": "1.1", "copy": "2.1"}])
        self.assertEqual((result["received"], result["pending"]), (1, 0))
        with self.assertRaisesRegex(ValueError, "REPEATED_REGISTER"):
            check(self.book, self.saved, self.saved)
        with self.assertRaisesRegex(ValueError, "TOO_MANY_BATCHES"):
            check(self.book, *([self.saved] * 5))

    def test_altered_inventory_or_business_report_is_refused(self):
        with self.assertRaisesRegex(ValueError, "WRONG_ROSTER"):
            roster.verify(self.book, "a" * 64)
        with self.assertRaisesRegex(ValueError, "INVALID_ROSTER"):
            check(self.book | {"writes_authorized": True}, self.saved)
        with self.assertRaisesRegex(ValueError, "REPEATED_SOURCE"):
            check(self.book | {"items": self.book["items"] * 2}, self.saved)
        for field in ("ticket", "evidence"):
            edited = deepcopy(self.book)
            edited["items"][0][field] = "a" * 64
            with self.assertRaisesRegex(ValueError, "ROSTER_SOURCE_CHANGED"):
                check(edited, self.saved)
        forged = deepcopy(self.saved)
        forged["report"]["writes_authorized"] = True
        with self.assertRaisesRegex(ValueError, "BATCH_CHANGED"):
            check(self.book, forged)
        self.assertNotIn(b"SETTING-1", canonical(self.book))
        self.assertNotIn(b"settingsSha256", canonical(self.book))

    def test_checkout_requires_both_pins_per_group_and_matches_command_bytes(self):
        def web(body):
            return strict(web_verify.handle(canonical(body)))

        sample = web({"op": "shift_roster_example"})
        self.assertEqual(sample["roster"], canonical(self.book).decode())
        self.assertEqual(sample["samples"]["rollback"], canonical(self.rolled).decode())
        body = {"op": "shift_roster", "raw": sample["samples"]["saved"], "pin": digest(self.saved),
                "register_pin": pair(self.saved)[1], "roster": sample["roster"], "roster_pin": digest(self.book),
                "files": [sample["samples"]["rollback"]], "pins": [digest(self.rolled)],
                "registers": [pair(self.rolled)[1]]}
        value = web(body)
        expected = check(self.book, self.saved, self.rolled)
        self.assertEqual(value["coverage"], canonical(expected).decode())
        self.assertEqual(value["coverage_pin"], digest(expected))
        for patch_body in [{"files": []}, {"pins": ["a" * 64]}, {"registers": [pair(self.saved)[1]]},
                           {"roster_pin": "b" * 64}, {"pin": "b" * 64}, {"files": ["../other.json"]},
                           {"request": "http://localhost"}, {"writes_authorized": True}]:
            self.assertEqual(web(body | patch_body)["status"], "REJECTED")


class RosterCommands(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(session, "ROOT", root))
        self.folder = root / ".local" / "inputs"
        self.receipt = self.call(2, "roster-example", "--out", self.folder)
        self.info = [self.folder / "roster.json", self.receipt["roster_sha256"]]
        self.source = []
        for snap in ("committed-snapshot", "rollback-snapshot"):
            self.source.extend(["--config", self.folder / "intent.json", self.receipt["intent_sha256"],
                                self.folder / f"{snap}.json", self.receipt[snap + "_sha256"]])

    def call(self, rc, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = cli.main(list(map(str, args)))
        self.assertEqual(status, rc, (err.getvalue() + out.getvalue())[:240])
        info = json.loads(err.getvalue() if rc == 3 else out.getvalue())
        self.assertIs(info["writes_authorized"], False)
        return info

    def test_cli_matching_roster_and_replay_including_wrong_scope(self):
        facts = {row["name"]: row for row in self.receipt["files"]}

        def args(name):
            row = facts[name]
            return [self.folder / f"{name}.json", row["batch_sha256"], row["register_sha256"]]

        file, pin, reg = args("saved")
        commands = ["reconcile", "--roster", *self.info, "--batch", file, pin, "--register-pin", reg]
        self.assertEqual(self.call(2, *commands)["items"][1]["match"], "NOT_REGISTERED")
        self.assertEqual(self.call(2, *commands, "--also", *args("missing"))["missing"], ["2.1"])
        joined = self.call(2, *commands, "--also", *args("rollback"))
        self.assertEqual(joined, self.receipt["combined"] | {"integrity": "RECOMPUTED"})
        self.call(3, *commands, "--also", file, pin, "a" * 64)
        self.call(3, *commands, "--also", file, "b" * 64, reg)
        self.call(3, *commands, "--also", file, pin, reg)
        self.call(3, *commands, "--batch", *args("rollback")[:2])
        self.assertEqual(self.call(2, "roster", *self.source, "--verify", *self.info)["pending"], 1)
        self.call(3, "roster", *self.source[:5], "--verify", *self.info)

    def test_both_extra_read_modes_write_reproducible_advice_only(self):
        location = self.folder.parent
        value = self.call(2, "roster", *self.source, "--out", location / "joined")
        book, = value["files"]
        for mode in ("related", "all"):
            out = location / mode
            result = self.call(2, "audit", "--batch", location / "joined" / "batch-01.json", book["batch_sha256"],
                               "--register-pin", book["register_sha256"], "--follow-up", mode, "--out", out)
            self.assertEqual(result["audit"]["followup"]["reads"], 1)
            self.assertEqual(result["pending"], 1)
            self.assertEqual(result["audit_sha256"], sha256((out / "audit.json").read_bytes()).hexdigest())
            self.assertEqual(result["audit"], strict((out / "audit.json").read_bytes()))

    def test_downloaded_coverage_requires_both_exact_bytes_and_exact_scope(self):
        saved, rollback = self.receipt["files"][:2]
        args = ["reconcile", "--roster", *self.info, "--batch", self.folder / "saved.json", saved["batch_sha256"],
                "--register-pin", saved["register_sha256"]]
        extra = ["--also", self.folder / "rollback.json", rollback["batch_sha256"], rollback["register_sha256"]]
        report = self.receipt["combined"]
        path = self.folder / "coverage.json"
        path.write_bytes(canonical(report))
        compare = ["--verify", path, digest(report)]
        before = set(self.folder.iterdir())
        matched = self.call(2, *args, *extra, *compare)
        self.assertTrue(matched["record_matches"] and matched["covered"])
        self.assertEqual((matched["pending"], matched["new_holds"]), (1, 1))
        self.call(3, *args, *compare)
        self.call(3, *args, *extra, *compare, *compare)
        self.call(3, *args, *extra, "--verify", path, "0" * 64)
        self.call(3, "roster", *self.source, "--verify", *self.info, "--verify", *self.info)
        changed = report | {"pending": 0}
        path.write_bytes(canonical(changed))
        self.call(3, *args, *extra, *compare)
        self.call(3, *args, *extra, "--verify", path, digest(changed))
        self.assertEqual(before, set(self.folder.iterdir()))

    def test_offline_audit_record_cannot_switch_modes_or_claim_a_live_engine(self):
        root = self.folder.parent
        book = self.call(2, "review-example", "--out", root / "review")
        args = ["audit", "--batch", root / "review" / "batch.json", book["batch_sha256"],
                "--register-pin", book["register_sha256"]]
        result = self.call(2, *args, "--follow-up", "all", "--out", root / "all")
        path = root / "all" / "audit.json"
        compare = ["--verify", path, result["audit_sha256"]]
        matched = self.call(2, *args, "--follow-up", "all", *compare)
        self.assertEqual((matched["record_matches"], matched["pending"], matched["followup"]["complete"]), (True, 9, 7))
        self.call(3, *args, "--follow-up", "related", *compare)
        self.call(3, *args, *compare)
        self.call(3, *args, "--follow-up", "all", *compare, "--sdk-python", "not-allowed")
        path.write_bytes(canonical(result["audit"]) + b"\n")
        self.call(3, *args, "--follow-up", "all", *compare)
        self.assertEqual(path.read_bytes(), canonical(result["audit"]) + b"\n")

    def test_cli_empty_repeated_or_corrupt_sources_write_nothing_and_destination_is_fresh(self):
        dest = self.folder.parent / "out"
        for source in ([], self.source[:4], self.source[:5] * 2, self.source[:-1] + ["f" * 64]):
            self.call(3, "roster", *source, "--out", dest)
            self.assertFalse(dest.exists())
        value = self.call(0, "roster", *self.source[:5], "--out", dest)
        self.assertEqual(value["expected"], 1)
        before = (dest / "batch-01.json").read_bytes()
        self.call(3, "roster", *self.source, "--out", dest)
        self.assertEqual((dest / "batch-01.json").read_bytes(), before)

    def test_real_refund_turns_one_pass_and_no_stale_event_between_validation_and_read(self):
        fixture = sessions.CompetitionStartupTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.offline_driver()
        folder = fixture.root.parent / "rpf-462" / "review"
        code, records = fixture.interactive(folder, "A follow\nC sequence\nB follow\nA follow\nfinish\n")
        self.assertEqual(code, 0)
        pin = records[-1]["manifest_sha256"]
        keys = [(p, sha256(p.read_bytes()).digest()) for p in folder.rglob("*") if p.is_file()]
        with patch.object(imports.verify_refunds, "review", wraps=imports.verify_refunds.review) as run:
            book, groups = roster.prepare((folder, pin), [])
            run.assert_called_once_with(folder, pin)
        self.assertEqual(book["turns"], 4)
        self.assertEqual([x["turn"] for x in book["items"]], [1, 2, 3, 4])
        self.assertTrue(all(sha256(p.read_bytes()).digest() == expected for p, expected in keys))
        original = groups[0]["packets"]
        swapped = pack(original[0], original[3], original[2])
        self.assertEqual(check(book, swapped)["items"][1]["match"], "NOT_REGISTERED")
        with self.assertRaisesRegex(ValueError, "TURN_CHANGED"):
            with patch.object(imports, "read_bytes", return_value=b"different"):
                roster.prepare((folder, pin), [])

    def test_bounded_split_processes_all_turns_and_no_detached_source_can_replace_a_turn(self):
        from integrations.openjiuwen.inquiry.samples import sample
        sources = []
        for turn in range(1, 32):
            src = sample("success", turn)
            key = "R-" + digest(turn)[:20].upper()
            for part in (src["request"], src["state"], src["receipts"][0]):
                part["id"] = key
            sources.append((src, {"kind": "refund", "turn": turn, "manifest_sha256": "f" * 64,
                                  "events_sha256": digest(turn), "source_sha256": digest(src)}))
        book, groups = roster.assemble(sources)
        self.assertEqual([len(group["packets"]) for group in groups], [24, 7])
        self.assertEqual(check(book, *reversed(groups))["received"], 31)
        self.assertEqual(check(book, groups[0])["received"], 24)
        wrong = deepcopy(book)
        wrong["items"][0]["turn"] = True
        with self.assertRaisesRegex(ValueError, "INVALID_ROSTER"):
            check(wrong, *groups)
        with self.assertRaisesRegex(ValueError, "ROSTER_SOURCE_CHANGED"):
            check(book | {"manifest": "0" * 64}, *groups)


if __name__ == "__main__":
    unittest.main()
