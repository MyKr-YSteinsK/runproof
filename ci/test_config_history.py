"""A receipt can complete an earlier capture, but cannot erase that capture."""
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ci.test_config_center_save_evidence import observations, state
from demo import investigate
from integrations.config_center import save_evidence
from integrations.openjiuwen.inquiry import imports, review, roster, session, shift, ticket, web_verify
from integrations.openjiuwen.inquiry.config_history import Conflict, Originals
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def pin(raw):
    return sha256(raw).hexdigest()


def legacy(previous, item):
    """Reproduce a v1 revision using just one projection, as sent by older clients."""
    old = previous["entries"]
    next_item = ticket.entry(item["source"], item["report"], old[-1], item["origin"])
    return {"format": ticket.FORMAT, "entries": [*old, next_item]}


class ConfigHistoryTests(unittest.TestCase):
    def setUp(self):
        self.intent, self.saved = observations()
        self.later = self.saved | {"current": state(3, "2")}
        self.held = self.later | {"receipt": None}
        self.changed = self.later | {"current": state(3, "3")}
        self.first = self.single(self.held)

    def project(self, shot):
        return imports._config_source(self.intent, digest(self.intent), shot, digest(shot) if shot else None)

    def single(self, shot):
        source, origin = self.project(shot)
        return ticket.issue(source, origin=origin)

    def extend(self, old, shot, **kwargs):
        source, origin = self.project(shot)
        return ticket.issue(source, origin=origin, previous=old, **kwargs)

    def test_does_not_close_a_projected_gap_without_the_registered_capture(self):
        with self.assertRaisesRegex(ValueError, "PRIOR_SNAPSHOT_REQUIRED"):
            self.extend(self.first, self.changed)
        with self.assertRaisesRegex(ValueError, "PRIOR_SNAPSHOT_REQUIRED"):
            self.extend(self.first, self.later)
        # A genuine absence has no unexamined snapshot.
        valid = self.extend(self.single(None), self.later)
        self.assertFalse(ticket.summary(valid)["assessment"]["review"])

    def test_legacy_history_can_be_replayed_but_does_not_confirm_a_save_on_its_own(self):
        packet = legacy(self.first, self.single(self.changed)["entries"][0])
        frozen = canonical(packet)
        info = ticket.summary(packet)
        self.assertTrue(info["assessment"]["review"])
        self.assertEqual(info["handoff"]["status"], "manual_review")
        self.assertEqual(info["recorded"]["handoff"]["status"], "superseded")
        self.assertEqual(info["scope"], "CONFIG_ORIGINALS_REQUIRED")
        self.assertEqual(info["required_snapshots"], [
            {"revision": 1, "sha256": digest(self.held)}, {"revision": 2, "sha256": digest(self.changed)}])
        self.assertEqual(canonical(ticket.verify(packet)), frozen)
        self.assertEqual(shift.send([self.first, packet])[0]["report"]["pending"], 1)

    def test_two_separate_tickets_do_not_hide_different_snapshots_of_the_same_version(self):
        a, b = self.single(self.later), self.single(self.changed)
        self.assertEqual(a["entries"][0]["source"], b["entries"][0]["source"])
        group = shift.send([a, b])[0]
        case, = group["report"]["cases"]
        self.assertEqual(group["report"]["status"], "REVIEW")
        self.assertEqual(case["findings"], [{"code": "CONFIG_ORIGINALS_REQUIRED",
                                            "at": ["1.1.origin", "2.1.origin"]}])
        repeated, copies = shift.send([a, deepcopy(a)])
        self.assertEqual((repeated["report"]["status"], copies), ("CHECKED", 1))
        register, _ = roster.assemble([self.project(s) for s in (self.later, self.changed)])
        pieces = [shift.send([item])[0] for item in (a, b)]
        combined = roster.reconcile(register, digest(register), [(p, digest(p["register"])) for p in pieces])
        self.assertEqual((combined["status"], combined["new_holds"]), ("REVIEW", 1))
        self.assertEqual(combined["cases"][0]["findings"][0]["at"], ["1.1.1.origin", "2.1.1.origin"])

    def files(self, shot, *earlier):
        return Originals(canonical(self.intent), canonical(shot) if shot else None, tuple(map(canonical, earlier)))

    def test_full_recheck_succeeds_only_with_the_old_capture_and_exact_sources(self):
        files = self.files(self.later, self.held)
        packet = self.extend(self.first, self.later, originals=files)
        info = ticket.summary(packet, originals=files)
        self.assertEqual(info["scope"], "ALL_CONFIG_ORIGINALS_RECHECKED")
        self.assertFalse(info["assessment"]["review"])
        self.assertFalse(info["assessment"]["writes_authorized"])
        self.assertEqual([r["status"] for r in info["observations"]], ["NEEDS_REVIEW", "CONFIRMED_COMMITTED"])
        self.assertEqual([r["settings"] for r in info["observations"]], ["TARGET", "TARGET"])
        self.assertNotIn(b"settingsSha256", canonical(packet))
        self.assertNotIn(self.intent["desired"]["settingsSha256"].encode(), canonical(info))
        self.assertTrue(ticket.summary(packet)["assessment"]["review"])
        for other, reason in ((self.files(self.later), "PRIOR_SNAPSHOT_REQUIRED"),
                              (self.files(self.later, self.later), "PRIOR_SNAPSHOT_MISMATCH"),
                              (self.files(self.later, self.held, self.held), "UNEXPECTED_SNAPSHOT"),
                              (self.files(self.changed, self.held), "ORIGINALS_DIFFER"),
                              (Originals(files.intent + b"\n", files.snapshot, files.previous), "ORIGINALS_DIFFER"),
                              (Originals(files.intent, files.snapshot, (files.previous[0] + b" ",)),
                               "PRIOR_SNAPSHOT_MISMATCH")):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                ticket.summary(packet, originals=other)

    def test_rechecks_intermediate_projection_even_if_all_hash_links_were_rebuilt(self):
        forged = deepcopy(self.first)
        forged["entries"][0]["origin"]["reason"] = "TARGET_MISMATCH"
        self.assertIs(ticket.verify(forged), forged)
        with self.assertRaisesRegex(ValueError, "ORIGINALS_DIFFER"):
            self.extend(forged, self.later, originals=self.files(self.later, self.held))
        # A plausible receiptless projection is not proof of what a capture with a receipt said.
        forged["entries"][0]["origin"].update(reason="ORIGINAL_RECEIPT_MISSING", snapshot_sha256=digest(self.saved))
        with self.assertRaisesRegex(ValueError, "ORIGINALS_DIFFER"):
            self.extend(forged, self.later, originals=self.files(self.later, self.saved))
        forged["entries"][0]["origin"]["snapshot_sha256"] = None
        with self.assertRaisesRegex(ValueError, "SAVE_REASON"):
            ticket.verify(forged)

    def test_later_clean_capture_cannot_erase_an_earlier_conflict(self):
        disputed = legacy(self.first, self.single(self.changed)["entries"][0])
        latest = self.later | {"current": state(4, "4")}
        for inputs in ((self.held, self.changed), (self.changed, self.held)):
            with self.assertRaises(Conflict) as raised:
                self.extend(disputed, latest, originals=self.files(latest, *inputs))
            self.assertEqual(raised.exception.issue, {"reason": "VERSION_CONTENT_CONFLICT", "slot": 2, "against": 1})
        with self.assertRaisesRegex(ValueError, "PRIOR_SNAPSHOT_REQUIRED"):
            self.extend(disputed, latest, originals=self.files(latest, self.changed))

    def test_register_order_governs_version_comparison_and_each_step_has_a_location(self):
        older = self.single(None)
        first = self.extend(older, self.saved)
        middle = self.extend(first, self.later, originals=self.files(self.later, self.saved))
        fourth = self.later | {"current": state(4, "4")}
        files = self.files(fourth, self.later, self.saved)
        chain = self.extend(middle, fourth, originals=files)
        self.assertEqual([r["current_version"] for r in ticket.summary(chain, originals=files)["observations"]],
                         [None, "2", "3", "4"])
        with self.assertRaisesRegex(ValueError, "PRIOR_SNAPSHOT_MISMATCH"):
            self.extend(middle, fourth, originals=self.files(fourth, self.later, self.later))
        with self.assertRaises(Conflict) as raised:
            self.extend(self.first, self.saved, originals=self.files(self.saved, self.held))
        self.assertEqual(raised.exception.issue, {"slot": 2, "against": 1, "reason": "LOWER_VERSION"})
        self.assertEqual(shift.send([first])[0]["report"]["status"], "CHECKED")

    def test_original_target_request_and_terminal_result_cannot_be_replaced(self):
        for key, field, value in (("target", "id", "b" * 32), ("operation", "number", "other")):
            wrong = deepcopy(self.held)
            wrong[key][field] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "ORIGINALS_DIFFER"):
                self.extend(self.single(wrong), self.later, originals=self.files(self.later, wrong))
            with self.assertRaisesRegex(ValueError, "ORIGINALS_DIFFER"):
                self.extend(self.first, wrong, originals=self.files(wrong, self.held))
        rollback = self.saved | {"receipt": None, "originalHistory": None, "current": self.intent["before"],
                                 "rollback": {"kind": save_evidence.ROLLBACK_KIND, "httpStatus": 500,
                                              "serverLogSha256": "a" * 64}}
        with self.assertRaisesRegex(Conflict, "CONTRADICTORY_EVIDENCE"):
            self.extend(self.single(rollback), self.later, originals=self.files(self.later, rollback))

    def test_preserves_the_exact_amount_of_version_information(self):
        earlier = self.held | {"current": state(2**53 + 1, "3")}
        later = self.saved | {"current": state(2**53 + 2, "4")}
        with self.assertRaisesRegex(ValueError, "NUMBER"):
            self.extend(self.single(earlier), later, originals=self.files(later, earlier))
        with self.assertRaisesRegex(Conflict, "LOWER_VERSION"):
            self.extend(self.single(earlier), self.later, originals=self.files(self.later, earlier))

    def test_masked_exercise_exposes_both_citable_positions_but_no_digests_or_labels(self):
        old = legacy(self.first, self.single(self.later)["entries"][0])
        batch = shift.send([self.first, old])[0]
        external = digest(batch["register"])
        sheet = review.worksheet(batch, external)
        answer = review.template(sheet)
        a, b = locators = ["2.1.origin", "2.2.origin"]
        self.assertEqual(sheet["facts"][a]["intent"], sheet["facts"][b]["intent"])
        self.assertNotEqual(sheet["facts"][a]["snapshot"], sheet["facts"][b]["snapshot"])
        self.assertNotIn(digest(self.held).encode(), canonical(sheet))
        self.assertIn("CONFIG_ORIGINALS_REQUIRED", sheet["allowed_findings"])
        answer["answers"][0].update(status="manual_review", findings=["CONFIG_ORIGINALS_REQUIRED"], citations=locators)
        self.assertEqual(review.grade(batch, external, answer)["matched"], 1)

    def test_null_file_is_not_a_missing_capture_and_size_limit_is_applied_to_every_file(self):
        for raw in (b"null", b"[]", b"{", b'{"a":1,"a":1}', b"x" * (save_evidence.MAX_ARTIFACT_BYTES + 1)):
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                Originals(canonical(self.intent), raw).project()
            with self.subTest(role="prior", size=len(raw)), self.assertRaises(ValueError):
                self.extend(self.first, self.later, originals=Originals(canonical(self.intent), canonical(self.later), (raw,)))

    def test_cli_rechecks_previous_registered_bytes_before_issuing_or_comparing(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(session, "ROOT", root))

        def put(name, raw):
            path = root / name
            path.write_bytes(raw)
            return str(path), pin(raw)

        def cli(*args, code=0):
            with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
                self.assertEqual(investigate.main(list(map(str, args))), code, (out.getvalue(), err.getvalue()))
            self.assertFalse((out if code == 3 else err).getvalue())
            return json.loads((err if code == 3 else out).getvalue())

        intent = put("intent", canonical(self.intent) + b"\n")
        prior = put("old", canonical(self.held) + b"\r\n")
        earlier = root / ".local" / "initial"
        args = ["config", "--intent", *intent, "--snapshot"]
        info = cli(*args, *prior, "--out", earlier, code=2)
        held = ["--previous", earlier / "ticket.json", info["ticket_sha256"]]
        new = root / ".local" / "new"
        current = put("now", canonical(self.later))
        supplied = ["--prior-snapshot", prior[0]]
        self.assertEqual(cli(*args, *current, *held, "--out", new, code=3)["reason"], "PRIOR_SNAPSHOT_REQUIRED")
        self.assertEqual(cli(*args, *current, *held, *supplied, *supplied, "--out", new, code=3)["reason"],
                         "UNEXPECTED_SNAPSHOT")
        changed = put("conflict", canonical(self.changed))
        conflict = cli(*args, *changed, *held, *supplied, "--out", new, code=2)
        self.assertEqual(conflict["reason"], "VERSION_CONTENT_CONFLICT")
        self.assertFalse(new.exists())
        out = cli(*args, *current, *held, *supplied, "--out", new)
        pair = [new / "ticket.json", out["ticket_sha256"]]
        self.assertEqual(cli("check", "--ticket", *pair, code=2)["scope"], "CONFIG_ORIGINALS_REQUIRED")
        self.assertFalse(cli(*args, *current, "--compare", *pair, code=3)["writes_authorized"])
        self.assertEqual(cli(*args, *current, *supplied, "--compare", *pair), out)
        self.assertEqual(cli(*args, *changed, *supplied, "--compare", *pair, code=3)["reason"], "ORIGINALS_DIFFER")
        self.assertEqual(cli(*args, *current, *supplied, "--out", root / ".local" / "x", code=3)["reason"],
                         "UNEXPECTED_SNAPSHOT")

    def test_cli_reads_each_original_only_once_even_when_the_path_changes(self):
        raw = {"intent": canonical(self.intent), "now": canonical(self.later), "old": canonical(self.held)}
        reads = []

        def take(path, maximum):
            reads.append(str(path))
            return raw.pop(str(path))

        with patch("integrations.openjiuwen.inquiry.config_history.read_bytes", side_effect=take):
            files = Originals.read(("intent", digest(self.intent)), ("now", digest(self.later)), ["old"])
            packet = self.extend(self.first, self.later, originals=files)
            self.assertFalse(ticket.summary(packet, originals=files)["assessment"]["review"])
        self.assertEqual(reads, ["intent", "now", "old"])

    def body(self, previous, originals, new=None):
        def encode(value):
            return b64encode(canonical(value)).decode("ascii")
        return {"op": "config_append" if new else "config_recheck", "ticket": canonical(previous).decode(),
                "ticket_pin": digest(previous), "originals": [encode(v) for v in originals],
                "reply": encode(new) if new else None, "reply_pin": digest(new) if new else None}

    def call(self, data):
        with patch("socket.socket", side_effect=AssertionError("network")), \
                patch("sqlite3.connect", side_effect=AssertionError("database")), \
                patch("subprocess.Popen", side_effect=AssertionError("process")):
            return strict(web_verify.handle(canonical(data)))

    def test_browser_captures_match_cli_and_keep_the_preceding_hold(self):
        payload = self.body(self.first, [self.held, self.intent], self.later)
        result = self.call(payload)
        restored = self.extend(self.first, self.later, originals=self.files(self.later, self.held))
        self.assertEqual(result["ticket"].encode(), canonical(restored))
        self.assertEqual(result["pin"], digest(restored))
        self.assertEqual(self.call(self.body(restored, [self.intent, self.later, self.held])), result)
        self.assertEqual(result["observations"][0]["reason"], "ORIGINAL_RECEIPT_MISSING")
        self.assertFalse(result["writes_authorized"] or result["issuer_verified"] or result["provider_requests"])
        self.assertNotIn(b"settingsSha256", canonical(result))
        no_shot = self.single(None)
        self.assertEqual(self.call(self.body(no_shot, [self.intent], self.later))["status"], "RECOMPUTED")

    def test_browser_rejects_extra_or_wrong_files_and_never_accepts_paths(self):
        good = self.body(self.first, [self.intent, self.held], self.later)
        cases = [{"path": "file"}, {"ticket_pin": "1" * 64}, {"reply": "path/file"},
                 {"reply_pin": digest(self.changed)}, {"originals": good["originals"][:1]},
                 {"originals": [good["originals"][0]] * 2},
                 {"originals": good["originals"] + [good["reply"]]},
                 {"originals": ["", ""]}, {"reply": "z" * 45000}, {"originals": "file"},
                 {"op": "config_recheck"}]
        for changes in cases:
            result = self.call(good | changes)
            self.assertEqual(result["status"], "REJECTED")
            self.assertFalse(result["writes_authorized"])
            self.assertNotIn("ticket", result)

    def test_browser_conflict_identifies_capture_positions_without_a_positive_ticket(self):
        old = legacy(self.first, self.single(self.changed)["entries"][0])
        for payload in (self.body(self.first, [self.intent, self.held], self.changed),
                        self.body(old, [self.intent, self.held, self.changed])):
            result = self.call(payload)
            self.assertEqual(result["status"], "NEEDS_REVIEW")
            self.assertEqual((result["against"], result["slot"], result["reason"]), (1, 2, "VERSION_CONTENT_CONFLICT"))
            self.assertNotIn("ticket", result)
            self.assertEqual(result["ticket_pin"], payload["ticket_pin"])
            self.assertFalse(result["writes_authorized"])

    def test_latest_version_alone_cannot_hide_a_disagreement_about_the_original_version(self):
        # Both are individually well-formed. The second capture now describes
        # version 3, but its original history still attests to version 2.
        for earlier in (self.held | {"current": state(2, "4"), "originalHistory": None},
                        self.held | {"originalHistory": state(2, "4")},
                        self.held | {"current": None, "originalHistory": state(2, "4")}):
            standalone = save_evidence.inspect_save(self.intent, earlier)
            self.assertEqual(standalone["reason"], "ORIGINAL_RECEIPT_MISSING")
            result = save_evidence.compare_snapshots(
                standalone, save_evidence.inspect_save(self.intent, self.later),
                original_pin=digest(earlier), additional_pin=digest(self.later),
                original_snapshot=earlier, additional_snapshot=self.later)
            self.assertEqual((result["status"], result["reason"]), ("NEEDS_REVIEW", "VERSION_CONTENT_CONFLICT"))
            before = self.single(earlier)
            with self.assertRaises(Conflict) as raised:
                self.extend(before, self.later, originals=self.files(self.later, earlier))
            self.assertEqual(raised.exception.result()["version"], "2")
            reply = self.call(self.body(before, [self.intent, earlier], self.later))
            self.assertEqual(reply["version"], "2")
            self.assertNotIn("ticket", reply)

    def test_same_historical_value_across_three_live_versions_is_not_a_reversal(self):
        checks = save_evidence.ReadbackChecks()
        for slot, snapshot in enumerate((self.saved, self.later, self.later | {"current": state(4, "2")})):
            result = save_evidence.inspect_save(self.intent, snapshot)
            change = checks.observe(slot, result, snapshot)
            if slot:
                self.assertEqual(change, {"comparedTo": slot - 1, "change": "HIGHER"})
        self.assertFalse(checks.issues)
        self.assertEqual(checks.previous, (2, 4))
