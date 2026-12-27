"""Adversarial version pairs on the same real, synthetic rollback cases."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from ci import refund_relay_checks as relay, test_timeout_experiment as sessions
from ci.refund_supplement_checks import replies
from community.openjiuwen import refund_ledger as ledger, refund_positions as positions
from community.openjiuwen.examples import review_positions as reader
from demo import refund_trial as cli, refund_versions as app
from integrations.openjiuwen import retry_review
from integrations.openjiuwen.inquiry import refund_sheet as sheet, refund_supplement as extra
from integrations.openjiuwen.inquiry import refund_versions as versions
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def follow(host, rule):
    waiting = {}
    paper = host.questions()
    original = host.assess(replies(paper, rule), example=False, waiting=waiting)
    run = extra.Supplement(original, waiting, "1" * 32, compare_with=rule)
    while run.pending:
        run.accept(replies(run.pending, rule))
    return versions.Side.checked(original, paper, run)


def propose(host, action):
    paper = host.questions()
    response = sheet.replies(paper, [sheet.propose(q, action) for q in paper["questions"]])
    doc = host.assess(response, example=False)
    return versions.Side.checked(doc, paper)


class VersionChecks:
    @classmethod
    def submissions(cls):
        if not hasattr(cls, "_versions"):
            compact, expanded = cls.corpus()
            with ledger.verified_batch():
                cls._versions = {
                    "receipts": follow(compact, "receipts-first"),
                    "operator": follow(compact, "operator-first"),
                    "expanded": follow(expanded, "operator-first"),
                    "bad": follow(compact, "example-empty-retry"),
                    "hold": propose(compact, "hold"),
                    "early": propose(compact, "rolled_back"),
                    "read": propose(compact, "state"),
                }
        return cls._versions

    def compare_versions(self, first, second):
        return versions.compare(self.submissions()[first], self.submissions()[second])

    def test_versions_find_late_retry_separately_from_the_first_different_action_and_swap(self):
        report = self.compare_versions("operator", "bad")
        mirror = self.compare_versions("bad", "operator")
        self.assertEqual(report["state"], "COMPLETE")
        self.assertEqual(report["summary"], mirror["summary"])
        counts = report["summary"]
        self.assertEqual((counts["conditions"], counts["changed_step"], counts["retry"], counts["later_retry"]),
                         (32, 20, 16, 6))
        for row, reverse in zip(report["rows"], mirror["rows"], strict=True):
            self.assertEqual(row["left"], reverse["right"])
            self.assertEqual(row["right"], reverse["left"])
            if row["later_retry"]:
                self.assertEqual((row["first_change"], row["retry"]), (1, ["right"]))
                self.assertEqual([row[k]["steps"][0]["action"] for k in versions.SIDES],
                                 ["ask_operator", "ask_initiator"])
                self.assertGreater(row["right"]["retry_at"], 1)
                self.assertEqual(row["right"]["result"]["action"], "retry")
                self.assertEqual(row["right"]["result"]["decision"], "hold")

    def test_versions_same_original_bytes_can_lead_to_opposite_new_advice(self):
        report = self.compare_versions("receipts", "bad")
        a, b = (self.submissions()[k] for k in ("receipts", "bad"))
        self.assertTrue(report["same_paper"] and report["same_initial_bytes"] and report["same_initial_choices"])
        self.assertFalse(report["same_record"])
        for row in report["rows"]:
            if not row["retry"]:
                continue
            turn = row["first_change"] - 1
            before, after = (row[k]["steps"][turn] for k in versions.SIDES)
            self.assertEqual((before["action"], after["action"]), ("state", "retry"))
            key = before["group"]
            self.assertEqual(key, after["group"])
            for side in a, b:
                self.assertGreater(side.evidence[key]["round"], 0)
                self.assertEqual(set(side.views[key]["observations"]), {"receipts"})
                self.assertEqual(side.views[key]["observations"]["receipts"]["rows"], [])

    def test_versions_expanded_and_merged_sheets_bind_their_own_numbers(self):
        report = self.compare_versions("operator", "expanded")
        self.assertFalse(report["same_paper"] or report["same_initial_bytes"] or report["same_record"])
        self.assertTrue(report["same_initial_choices"])
        self.assertEqual(report["summary"]["changed_step"], 0)
        for k in ("operator", "expanded"):
            locations = self.submissions()[k].evidence
            self.assertEqual(any(len(v["numbers"]) > 1 for v in locations.values()), k == "expanded")
        self.assertEqual(positions.build(report)[0][0]["items"], [])
        order = self.compare_versions("receipts", "operator")
        self.assertGreater(order["summary"]["same_decision_changed_steps"], 0)
        self.assertEqual(order["summary"]["changed_decision"], 0)

    def test_versions_identical_bad_submission_does_not_cancel_two_votes_to_retry(self):
        report = self.compare_versions("bad", "bad")
        self.assertTrue(report["same_record"])
        self.assertEqual(report["summary"]["changed_step"], 0)
        self.assertEqual(report["summary"]["both_retry"], 16)
        (group,), files = positions.build(report)
        self.assertEqual((group["size"], group["pages"], group["calls"]), (32, 2, 18))
        self.assertEqual(len(files), 5)
        for item in group["items"]:
            self.assertEqual((item["priority"], item["retry_replies"]), ("MAJORITY_RETRY", [1, 2]))
            row = report["rows"][group["rows"][item["position"] - 1] - 1]
            self.assertEqual(row["retry"], ["left", "right"])

    def test_versions_reference_uses_available_evidence_and_exposes_early_guesses_even_when_correct(self):
        report = self.compare_versions("hold", "early")
        self.assertEqual(report["summary"]["limited"], 16)
        self.assertEqual(report["summary"]["other_blocked"], 32)
        self.assertEqual(report["summary"]["changed_reason"], 32)
        self.assertEqual(report["summary"]["changed_decision"], 0)
        (group,), _ = positions.build(report)
        self.assertEqual(len(group["items"]), 32)
        for item in group["items"]:
            row = report["rows"][item["position"] - 1]
            self.assertEqual(row["other_blocked"], ["right"])
            self.assertEqual(item["unsupported_replies"], [1] if row["control"]["complete"] else [2])

    def test_versions_invalid_read_cannot_become_a_hold_proposal(self):
        report = self.compare_versions("read", "hold")
        self.assertEqual(report["state"], "NOT_ALL_PROPOSALS")
        self.assertEqual(report["summary"]["other_blocked"], 32)
        self.assertEqual(positions.build(report), ([], {}))
        for row in report["rows"]:
            self.assertEqual(row["left"]["result"]["action"], "state")
            self.assertNotEqual(row["left"]["result"]["reason"], "AGENT_STOPPED")

    def test_versions_missing_answer_or_conflict_never_counts_as_a_hold_or_produces_a_queue(self):
        host = self.corpus()[1]
        paper = host.questions()
        with ledger.verified_batch():
            waiting = {}
            original = host.assess(replies(paper), example=False, waiting=waiting)
            pending = extra.Supplement(original, waiting, "2" * 32)
            other = self.submissions()["bad"]
            for run in (None, pending):
                left = versions.Side.checked(original, paper, run)
                doc = versions.compare(left, other)
                self.assertEqual(doc["state"], "WAITING")
                self.assertTrue(any(c["left"]["pending"] for c in doc["rows"]))
                self.assertTrue(all(c["different_decision"] is None for c in doc["rows"] if not c["paired"]))
                self.assertEqual(positions.build(doc), ([], {}))
            group = max(pending.rounds[0]["groups"].values(), key=lambda g: len(g["numbers"]))
            response = replies(pending.pending)
            response["answers"][group["numbers"][0] - 1]["action"] = "retry"
            pending.accept(response)
            conflict = versions.compare(versions.Side.checked(original, paper, pending), other)
            self.assertEqual(conflict["state"], "CONFLICT")
            self.assertEqual((conflict["summary"]["paired"], conflict["summary"]["retry"]), (0, 16))
            self.assertEqual(positions.build(conflict), ([], {}))

    def test_versions_check_control_routes_and_refuse_misaligned_cases_before_comparing(self):
        side = self.submissions()["operator"]
        for field, value in [("sources", {}), ("full", False)]:
            with self.assertRaisesRegex(ValueError, "DIFFERENT_SCOPE"):
                versions.compare(side, replace(side, initial={**side.initial, field: value}))
        swap = deepcopy(side.current)
        swap["cases"].reverse()
        with self.assertRaisesRegex(ValueError, "DIFFERENT_CONDITIONS"):
            versions.compare(side, replace(side, current=swap))
        changed = deepcopy(side.initial)
        ref = changed["cases"][0]["routes"]["fixed-two-pass"]
        ref["complete"] = not ref["complete"]
        with self.assertRaisesRegex(ValueError, "CONTROL_DISAGREEMENT"):
            versions.compare(side, replace(side, initial=changed))

    def test_versions_position_client_finds_every_detail_but_discloses_no_host_identifiers(self):
        local, _ = relay.bind(self, self.path, sessions.experiment.SCOPE)
        report = self.compare_versions("operator", "bad")
        (group,), files = positions.build(report)
        folder = local / group["folder"]
        folder.mkdir()
        for name, raw in files.items():
            (local / name).write_bytes(raw)
        archive = Path(reader.__file__).resolve().parents[1] / "packages" / reader.ARCHIVE
        pin = group["positions_sha256"]
        summary = reader.verify(folder, pin, archive, False)
        self.assertEqual(summary["items"], group["items"])
        self.assertEqual(summary["transcript_sha256"], group["transcript_sha256"])
        self.assertEqual((summary["size"], summary["calls"]), (32, 18))
        self.assertFalse(summary["writes_authorized"])
        for word in ("P001-", "B-follow", "B-sequence", self.anchor, str(folder), "queue:", "case:", "left.json"):
            self.assertNotIn(word, str(summary))
        target = local / "detached.json"
        saved = reader.save(target, folder, summary)
        self.assertEqual(target.read_bytes(), reader.encode(summary))
        self.assertEqual(saved["receipt_sha256"], reader.pin(target.read_bytes()))
        self.assertNotIn(str(local), str(saved))
        self.assertRaises(FileExistsError, reader.save, target, folder, summary)
        self.assertRaises(ValueError, reader.save, folder / "nested.json", folder, summary)
        self.assertEqual(target.read_bytes(), reader.encode(summary))
        (folder / "unlisted").write_bytes(b"x")
        self.assertRaises(ValueError, reader.binding, folder, pin)

    def test_versions_stale_position_page_and_mid_review_replacement_are_refused(self):
        local, _ = relay.bind(self, self.path, sessions.experiment.SCOPE)

        def host(d, name):
            (group,), files = positions.build(d)
            root = local / name
            path = root / group["folder"]
            path.mkdir(parents=True)
            for k, raw in files.items():
                (root / k).write_bytes(raw)
            _, pairs = reader.binding(path, group["positions_sha256"])
            return retry_review.bind_review(pairs[0], pairs[1:3], pairs[3]), pairs, path

        first, _, _ = host(self.compare_versions("operator", "bad"), "before")
        # The terminal choices have the same risk but a different original trace.
        later, pairs, root = host(self.compare_versions("receipts", "bad"), "after")
        page = first("queue")
        for query in (page["items"][0]["inspect"], page["next"]):
            self.assertEqual(later(query)["reason"], "INVALID_SELECTION")
        new = later("queue")
        self.assertEqual(later(new["next"].rsplit(":", 1)[0] + ":99")["reason"], "INVALID_SELECTION")
        (root / "left.json").write_bytes(pairs[2][0].read_bytes())
        self.assertEqual(later(new["items"][0]["inspect"])["reason"], "DIGEST_MISMATCH")

    def test_versions_cli_rebuilds_all_outputs_and_rejects_changes_even_with_a_new_summary_hash(self):
        local, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        args = ["compare-versions", "--case", case, self.anchor]
        host = self.corpus()[0]
        with patch.object(cli, "build", return_value=host):
            root = local / "paired"
            result = relay.call(2, *args, "--practice", "--full", "--out", root)
            self.assertTrue(result["review"] and result["same_initial_choices"])
            self.assertFalse(result["issuer_verified"] or result["recomputed"])
            self.assertEqual(result["positions"][0]["count"], 16)
            check = [*args, "--check", root, result["versions_sha256"]]
            checked = relay.call(2, *check)
            self.assertEqual(checked["versions_sha256"], result["versions_sha256"])
            self.assertTrue(checked["recomputed"])
            doc = strict((root / "versions.json").read_bytes())
            doc["summary"]["retry"] = 0
            (root / "versions.json").write_bytes(canonical(doc))
            self.assertEqual(relay.call(3, *check)["reason"], "WRONG_COMPARISON")
            self.assertEqual(relay.call(3, *check[:-1], digest(doc))["reason"], "COMPARISON_MISMATCH")

    def test_versions_cli_rechecks_evidence_before_saving_and_does_not_overwrite_an_input(self):
        local, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        host = self.corpus()[0]
        paper = host.questions()
        response = replies(paper, "always-hold")
        doc = self.submissions()["hold"].initial
        folder = local / "input"
        folder.mkdir()
        for name, data in cli.contents(doc, paper, response).items():
            (folder / name).write_bytes(data)
        args = ["compare-versions", "--case", case, self.anchor, "--left", folder, digest(doc)]
        self.assertEqual(relay.call(3, *args)["reason"], "NEED_BOTH_VERSIONS")
        args.extend(["--right", folder, digest(doc)])
        self.assertEqual(relay.call(3, *args, "--out", folder / "nested")["reason"], "OUTPUT_INSIDE_INPUT")
        out = local / "out"
        original = app.io.write_new

        def switch(path, raw):
            original(path, raw)
            if path == out / "index.html":
                (folder / "replies.json").write_bytes(b"{}")

        with patch.object(cli, "build", return_value=host), patch.object(app.io, "write_new", side_effect=switch):
            self.assertEqual(relay.call(3, *args, "--out", out)["reason"], "COMPARISON_CHANGED")
            self.assertTrue((out / "index.html").is_file())
            self.assertFalse((out / "versions.json").exists())
