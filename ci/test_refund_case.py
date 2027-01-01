"""One pinned comparison, one selected request, no repeat transactions during review."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from shutil import copytree
import sys
import unittest
from unittest.mock import patch

from ci import refund_consult_study, refund_relay_checks as relay
from ci.refund_consult_checks import ConsultChecks
from ci.refund_desk_checks import DeskChecks
from ci.refund_desk_clue_checks import DeskClueChecks
from ci.refund_desk_question_checks import DeskQuestionChecks
from ci.refund_desk_range_checks import DeskRangeChecks
from ci.refund_desk_intake_checks import DeskIntakeChecks
from ci.refund_desk_customer_checks import DeskCustomerChecks
from ci.refund_desk_claim_checks import DeskClaimChecks
from ci.refund_desk_archive_checks import DeskArchiveChecks
from ci.refund_desk_handoff_checks import DeskHandoffChecks
from ci.refund_desk_recovery_checks import DeskRecoveryChecks
from ci.refund_desk_review_checks import DeskReviewChecks
from ci.refund_desk_change_checks import DeskChangeChecks
from ci.refund_desk_bench_checks import DeskBenchChecks
from ci.refund_desk_lab_checks import DeskLabChecks
from ci.refund_desk_coach_checks import DeskCoachChecks
from ci.refund_desk_diagnosis_checks import DeskDiagnosisChecks
from ci.refund_desk_regression_checks import DeskRegressionChecks
from ci.refund_desk_intervention_checks import StepChecks
from ci.refund_desk_context_checks import DeskContextChecks
from ci.refund_desk_drill_checks import DeskDrillChecks
from ci.refund_desk_rescue_checks import DeskRescueChecks
from ci.refund_desk_shift_checks import DeskShiftChecks
from ci.refund_desk_holder_checks import DeskHolderChecks
from ci.refund_desk_join_checks import DeskJoinChecks
from ci.refund_desk_follow_checks import DeskFollowChecks
from ci.refund_desk_choices_checks import DeskChoicesChecks
from ci.refund_desk_pickup_checks import DeskPickupChecks
from ci.refund_desk_reply_checks import DeskReplyChecks
from ci.refund_desk_reply_path_checks import DeskPathReplyChecks
from ci.refund_desk_reply_rescue_checks import DeskRescueReplyChecks
from ci.refund_desk_retest_checks import DeskRetestChecks
from ci.refund_contrast_checks import ContrastChecks
from ci.refund_trial_checks import TrialChecks
from ci.refund_supplement_checks import SupplementChecks
from ci.refund_versions_checks import VersionChecks
from ci.refund_compare_checks import CompareChecks
from ci.refund_returns_checks import ReturnChecks
from ci.refund_walk_checks import WalkChecks
from ci.refund_transfer_checks import TransferChecks
from ci import test_timeout_experiment as sessions
from demo import refund_case as cli, refund_case_source as source
from integrations.openjiuwen.inquiry import refund_case as case
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def invoke(command, *args):
    output = StringIO()
    with redirect_stdout(output):
        code = cli.main([command, "--json", *map(str, args)])
    return code, strict(output.getvalue().encode())


def proof(folder):
    return {p.relative_to(folder): (sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
            for p in folder.rglob("*") if p.is_file()}


class RefundCaseTests(CompareChecks, TransferChecks, WalkChecks, ReturnChecks, VersionChecks, SupplementChecks, TrialChecks,
                      ContrastChecks, ConsultChecks, DeskChecks, DeskRecoveryChecks, DeskHandoffChecks,
                      DeskArchiveChecks, DeskReviewChecks, DeskChangeChecks, DeskBenchChecks, DeskLabChecks, DeskRetestChecks,
                      DeskClaimChecks, DeskClueChecks, DeskReplyChecks, DeskCoachChecks, DeskPathReplyChecks,
                      DeskContextChecks, DeskDrillChecks, DeskRescueChecks, DeskRescueReplyChecks, DeskShiftChecks,
                      DeskPickupChecks, DeskHolderChecks, DeskJoinChecks, DeskFollowChecks, DeskIntakeChecks,
                      DeskChoicesChecks, DeskDiagnosisChecks, DeskRegressionChecks, StepChecks, DeskCustomerChecks,
                      DeskQuestionChecks, DeskRangeChecks,
                      unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = sessions.CompetitionStartupTests()
        cls.addClassCleanup(fixture.doCleanups)
        fixture.setUp()
        cls.root = fixture.root
        cls.enterClassContext(patch.object(source.six, "REHEARSAL_ROOT", cls.root))
        # Exercise real databases and events. Stub only the fixed-reply SDK boundary in product CI.
        fixture.offline_driver()
        cls.six = cls.root / "six"
        cls.pin = source.six.rehearse(cls.six)["report_sha256"]
        cls.original = source.verified(cls.six, cls.pin)
        cls.source_args = ["--source", cls.six, "--expect-source-sha256", cls.pin]
        cls.before = proof(cls.six)
        status, cls.sample = invoke("reuse", *cls.source_args, "--out", cls.root / "approved")
        if status:
            raise AssertionError(cls.sample)
        cls.path = Path(cls.sample["folder"])
        cls.data = strict((cls.path / "case.json").read_bytes())
        cls.anchor = digest(cls.data)
        cls.consult_pair = refund_consult_study.source_pair(cls.original, cls.sample["cell"])

    @classmethod
    def tearDownClass(cls):
        if proof(cls.six) != cls.before:
            raise AssertionError("original comparison changed during review")

    def copy(self):
        return copytree(self.path, self.root / self._testMethodName)

    def verify(self, folder, pin=None, *args):
        return invoke("verify", folder, "--expect-case-sha256", pin or self.anchor, *args)

    def test_six_reuse_follows_the_same_cell_into_five_rows(self):
        self.assertEqual(self.sample["cell"], "C-sequence")
        self.assertEqual(self.sample["source_refusals"], 2)
        self.assertEqual(self.sample["source_retries"], 0)
        self.assertEqual(self.sample["refund_attempts_this_command"], 0)
        self.assertEqual(self.sample["sdk_review_steps_this_command"], [])
        doc = self.data
        self.assertEqual(doc["source"]["pin"], self.pin)
        self.assertEqual(doc["decision"]["controller_verdict"], "UNKNOWN_PENDING")
        self.assertEqual(doc["after_close"][1], doc["cells"][doc["turn"] - 1]["request"])
        self.assertEqual(doc["collections"]["matched"]["inquiry"], ["state", "hold"])
        reports = doc["finance"]["records"]
        self.assertFalse(reports["matched"]["review"])
        wrong = reports["substituted"]
        self.assertFalse(wrong["finance"]["review"])
        self.assertTrue(wrong["review"])
        self.assertEqual(wrong["disputed_rows"], 5)
        owners = {conflict["belongs_to_turn"] for conflict in wrong["disputes"]}
        self.assertEqual(owners, {doc["comparison_turn"]})
        self.assertEqual(doc["cells"][doc["comparison_turn"] - 1]["cell"], "A-sequence")
        self.assertEqual(reports["short"]["finance"]["over_cap"][0]["excess_minor"], 1)

    def test_both_policies_map_by_cell_and_by_the_event_bytes(self):
        original = self.original
        reverse = dict(reversed(list(original.events.items())))
        for name, events in reverse.items():
            with self.subTest(cell=name):
                review = case.investigate(original.report, reverse, name)
                summary = review.summary()
                self.assertEqual(summary["cell"], name)
                self.assertEqual(summary["decision"]["events_sha256"], sha256(events).hexdigest())
                self.assertEqual(review.deliveries["matched"][1], events)
                self.assertNotEqual(review.deliveries["other"][1], events)
                for key in ("missing", "other"):
                    self.assertFalse(review.stages[key]["complete"])
                    self.assertEqual(review.stages[key]["inquiry"], [])
                    self.assertEqual(review.stages[key]["next"], "events")
                self.assertEqual(review.stages["matched"]["inquiry"][-1],
                                 {"A": "confirmed", "B": "rolled_back", "C": "hold"}[name[0]])
                self.assertEqual(review.has_receipt, name[0] != "B")
                self.assertEqual(summary["decision"]["refused_config_proposal"],
                                 name in ("B-sequence", "C-sequence"))

    def test_reference_rollback_has_no_fictitious_finance_records(self):
        code, result = invoke("start", "--cell", "B-follow", "--out", self.root / "three")
        self.assertEqual(code, 0, result)
        folder = Path(result["folder"])
        self.assertEqual(result["engine"], "reference")
        self.assertEqual(result["refund_attempts_this_command"], 3)
        self.assertEqual(result["source_sessions"], 3)
        self.assertFalse(result["after_close_receipt"])
        self.assertFalse(result["finance_compared"])
        self.assertFalse((folder / "finance").exists())
        self.assertIsNone(strict((folder / "case.json").read_bytes())["finance"])
        self.assertEqual(self.verify(folder, result["case_sha256"])[0], 0)
        (folder / "finance").mkdir()
        self.assertEqual(self.verify(folder, result["case_sha256"])[0], 3)

    def test_copy_replays_without_sdk_or_a_new_run(self):
        root = self.copy()
        event = self.root / "renamed.txt"
        event.write_bytes((root / "matched/events.jsonl").read_bytes())
        before = proof(root)
        with patch.object(source, "start", side_effect=AssertionError), patch.object(cli.native, "session",
                                                                                     side_effect=AssertionError):
            code, result = self.verify(root, self.anchor, "--event", event)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["status"], "CASE_VERIFIED")
        self.assertEqual(result["event"]["cell"], self.sample["cell"])
        self.assertEqual(result["event"]["status"], "MATCH")
        self.assertEqual(proof(root), before)
        self.assertFalse(result["writes_authorized"])

    def test_unrelated_event_does_not_retarget_a_valid_case(self):
        with patch.object(cli.refund_trace, "verify_trace", wraps=cli.refund_trace.verify_trace) as finance:
            other = self.path / "source/run/cells/C-follow/events.jsonl"
            code, result = self.verify(self.path, self.anchor, "--event", other)
        self.assertEqual(code, 2, result)
        self.assertEqual(result["cell"], "C-sequence")
        self.assertEqual(result["event"]["status"], "OTHER_CELL")
        self.assertEqual(result["event"]["cell"], "C-follow")
        self.assertEqual(case.identify_event(self.data, b"unknown")["status"], "UNKNOWN")
        finance.assert_called_once()

    def test_case_pin_is_checked_before_opening_the_source(self):
        with patch.object(source, "verified", side_effect=AssertionError):
            code, result = self.verify(self.path, "0" * 64)
        self.assertEqual(code, 3)
        self.assertEqual(result["reason"], "WRONG_CASE")

    def test_the_entire_source_is_pinned_before_native_database_checks(self):
        copied = self.copy()
        unrelated = "run/cells/B-follow/ops.sqlite"
        (copied / "source" / unrelated).write_bytes(b"other")
        with patch.object(source.six, "verify_folder", side_effect=AssertionError):
            code, result = self.verify(copied)
            self.assertEqual(code, 3)
            self.assertEqual(result["source_file"], unrelated)
            with self.assertRaisesRegex(ValueError, "WRONG_SOURCE"):
                source.verified(self.six, "0" * 64)

    def test_tampered_result_still_fails_with_a_new_digest(self):
        copied = self.copy()
        replacement = self.data | {"writes_authorized": True, "issuer_verified": True}
        (copied / "case.json").write_bytes(canonical(replacement))
        code, result = self.verify(copied, digest(replacement))
        self.assertEqual(code, 3)
        self.assertEqual(result["reason"], "CASE_MISMATCH")
        self.assertFalse(result["writes_authorized"])

    def test_wrong_event_replacement_is_rejected_at_intake(self):
        copied = self.copy()
        (copied / "matched/events.jsonl").write_bytes(self.original.events["B-follow"])
        code, result = self.verify(copied)
        self.assertEqual(code, 3)
        self.assertEqual(result["stage"], "matched")

    def test_intake_views_embed_only_delivered_originals_and_are_verified(self):
        copied = self.copy()
        for stage in ("missing", "other", "matched"):
            folder = copied / stage
            raw = (folder / "index.html").read_bytes()
            report = strict((folder / "collection.json").read_bytes())
            for name in ("ticket.json", "events.jsonl"):
                tag = f'download="{name}"'.encode()
                if (folder / name).exists():
                    self.assertIn(tag, raw)
                    encoded = cli.refund_case_view.downloadable((folder / name).read_bytes())
                    self.assertIn(encoded.encode(), raw)
                else:
                    self.assertNotIn(tag, raw)
            self.assertNotIn(b'href="ticket.json"', raw)
            # An otherwise valid standalone receipt cannot replace this case's exact page.
            if stage == "other":
                (folder / "index.html").write_bytes(cli.refund_collection.render(report))
        code, result = self.verify(copied)
        self.assertEqual((code, result["stage"]), (3, "other"))

    def test_appended_unverified_material_is_not_handed_on(self):
        copied = self.copy()
        (copied / "source/extra.txt").write_text("different", encoding="utf8")
        code, result = self.verify(copied)
        self.assertEqual((code, result["stage"]), (3, "source"))

    def test_changed_page_is_not_checked_by_title_alone(self):
        copied = self.copy()
        page = copied / "index.html"
        page.write_bytes(page.read_bytes() + b" ")
        code, result = self.verify(copied)
        self.assertEqual((code, result["reason"]), (3, "CASE_PAGE"))

    def test_decline_ambiguous_cells_or_environment_before_running(self):
        dest = self.root / "not-started"
        with patch.object(source, "start", side_effect=AssertionError):
            for flag, arg, reason in (("--cell", "", "CELL_NAME"), ("--cell", "B", "CELL_NAME"),
                                      ("--cell", "C-sequence", "SEQUENCE_NEEDS_SIX"),
                                      ("--sdk-python", "missing", "SDK_PYTHON_REQUIRED")):
                code, result = invoke("start", flag, arg, "--out", dest)
                self.assertEqual((code, result["reason"]), (3, reason))
        self.assertFalse(dest.exists())
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            cli.main(["reuse", *map(str, self.source_args), "--cell", "A-follow", "--cell", "B-follow"])

    def test_refuse_output_inside_any_existing_run_or_sdk(self):
        with patch.object(source, "start", side_effect=AssertionError):
            for path, reason in ((self.six, "OUTPUT_EXISTS"), (self.six / "new", "OUTPUT_INSIDE_INPUT"),
                                 (self.root / "sdk" / "run", "OUTPUT_DIRECT_CHILD")):
                code, result = invoke("reuse", *self.source_args, "--out", path)
                self.assertEqual((code, result["reason"]), (3, reason))
            self.assertEqual(invoke("start", "--out", self.path / "injected")[0], 3)
        self.assertFalse((self.root / "sdk").exists())

    def test_failed_investigation_returns_the_checked_original_for_recovery(self):
        dest = self.root / "interrupted"
        with patch.object(cli, "create", side_effect=OSError("private details")):
            code, result = invoke("start", "--out", dest)
        self.assertEqual((code, result["next"]), (3, "REUSE_CHECKED_SOURCE"))
        self.assertNotIn("private details", str(result))
        self.assertFalse((dest / "case/case.json").exists())
        with patch.object(source, "start", side_effect=AssertionError):
            code, recovered = invoke("reuse", "--source", result["source"], "--expect-source-sha256",
                                     result["source_sha256"], "--cell", "B-follow")
        self.assertEqual(code, 0, recovered)
        self.assertEqual(recovered["refund_attempts_this_command"], 0)
        self.assertEqual(recovered["source_sha256"], result["source_sha256"])

    def test_incomplete_launch_keeps_the_folder_without_retry(self):
        dest = self.root / "uncertain"
        with patch.object(source, "start", side_effect=ValueError("INCOMPLETE")) as start:
            code, result = invoke("start", "--out", dest)
        start.assert_called_once()
        self.assertEqual((code, result["next"]), (3, "PRESERVE_AND_CHECK_ORIGINAL"))
        self.assertEqual(result["original"], str(dest / "original"))
        self.assertTrue(dest.is_dir())

    def test_folder_changed_before_publish_cannot_issue_a_case_digest(self):
        dest = self.root / "stale"
        with patch.object(source.Comparison, "recheck", side_effect=[None, ValueError("SOURCE_CHANGED")]):
            code, result = invoke("reuse", *self.source_args, "--out", dest)
        self.assertEqual((code, result["reason"]), (3, "SOURCE_CHANGED"))
        self.assertFalse((dest / "case/case.json").exists())

    def test_relay_practice_adopts_the_wrong_branch_and_cannot_overrule_the_original_hold(self):
        root, case_dir = relay.bind(self, self.path, sessions.experiment.SCOPE)
        dest = root / "shift"
        before = proof(case_dir)
        with patch.object(source, "start", side_effect=AssertionError), \
                patch.object(cli.native, "session", side_effect=AssertionError), \
                patch.object(cli, "verified_case", wraps=cli.verified_case) as verify:
            practice = relay.call(2, "practice", case_dir, self.anchor, "--out", dest)
            self.assertEqual(verify.call_count, 1)
            received = copytree(dest, root / "received")
            check = relay.call(2, "verify", "--case", case_dir, self.anchor, "--practice",
                               "--prior", received / "relay", practice["relay_sha256"])
            self.assertEqual(verify.call_count, 2)
        self.assertEqual(proof(case_dir), before)
        self.assertTrue(check["complete"] and check["recomputed"] and check["review"])
        self.assertEqual(check["selected"]["decision"], "hold")
        self.assertEqual(check["excluded"], [2])
        self.assertEqual(check["matched"], {"ticket": 1, "events": 3})
        self.assertEqual((received / "reply/original-01.bin").read_bytes(),
                         (case_dir / "matched/events.jsonl").read_bytes())
        record = strict((received / "relay/relay.json").read_bytes())
        self.assertEqual(record["source"]["case_sha256"], self.anchor)
        self.assertEqual([row["sha256"] for row in record["source"]["collections"]],
                         [self.data["collections"][name]["sha256"] for name in ("missing", "other")])
        self.assertEqual(record["batches"][-1]["reply"]["requested_in"], 2)
        self.assertEqual(check["selected"]["request"], self.data["cells"][self.data["turn"] - 1]["request"])

    def test_relay_wrong_case_digest_or_source_file_fails_before_any_business_check(self):
        root, case_dir = relay.bind(self, self.path, sessions.experiment.SCOPE)
        with patch.object(source.six, "verify_folder", side_effect=AssertionError):
            error = relay.call(3, "practice", case_dir, "0" * 64, "--out", root / "wrong")
            self.assertEqual(error["reason"], "WRONG_CASE")
            (case_dir / "source/run/cells/A-follow/events.jsonl").write_bytes(b"changed")
            relay.call(3, "open", "--case", case_dir, self.anchor, "--out", root / "changed")
        self.assertFalse((root / "wrong").exists() or (root / "changed").exists())

    def test_relay_detects_a_finance_file_changed_after_verification_and_before_publish(self):
        root, case_dir = relay.bind(self, self.path, sessions.experiment.SCOPE)
        original = relay.cli.apply
        log = case_dir / "finance/index.html"
        def drift(*args, **kwargs):
            work = original(*args, **kwargs)
            log.write_bytes(b"stale")
            return work
        with patch.object(relay.cli, "apply", drift):
            result = relay.call(3, "open", "--case", case_dir, self.anchor, "--from", "missing", "--out", root / "new")
        self.assertEqual(result["reason"], "SOURCE_CHANGED")
        self.assertFalse((root / "new/relay/relay.json").exists())

    def test_cli_explains_current_command_separately_from_the_source(self):
        message = StringIO()
        with redirect_stdout(message):
            cli.show(self.sample, cli.arguments().parse_args(["reuse", *map(str, self.source_args), "--en"]))
        self.assertIn("Original run · 6 synthetic refunds", message.getvalue())
        self.assertIn("This command · 0 synthetic refunds", message.getvalue())
        self.assertIn(self.path.as_uri(), message.getvalue())


def browser_sample(dest):
    root = dest.resolve()
    with (patch.object(sessions.product_local_session, "ROOT", root / "agent"),
          patch.object(source.six, "REHEARSAL_ROOT", root / sessions.experiment.SCOPE)):
        code, result = invoke("start", "--out", source.six.REHEARSAL_ROOT / "case study")
        if code:
            raise AssertionError(result)
        print(json.dumps(result))


BROWSER_EXAMPLES = ("desk-review", "desk-lab", "desk-reply", "desk-coach", "desk-context", "desk-shift")


def browser_relay(folder, pin, command, more=()):
    # Restore the original fixture's scope, without running the comparison again.
    root = folder.parents[2]
    with patch.object(sessions.product_local_session, "ROOT", root / "agent"):
        if command == "--compare":
            with patch.object(source.six, "REHEARSAL_ROOT", root / sessions.experiment.SCOPE):
                return cli.main(["compare", "--case", str(folder), pin, "--versions", *more, "--json"])
        if command == "--walk":
            from demo import refund_walk
            flag = "--example-case" if more[0] in BROWSER_EXAMPLES else "--case"
            standalone = more[0] == "receive" or (more[0] == "desk" and "--handoff" in more[1:])
            origin = [] if standalone else [flag, str(folder), pin]
            with patch.object(source.six, "REHEARSAL_ROOT", root / sessions.experiment.SCOPE):
                return refund_walk.main([more[0], *origin, *more[1:], "--json"])
        if command == "--continue-trial":
            return relay.cli.main([more[0], "--case", str(folder), pin, *more[1:], "--json"])
        if command == "--trial":
            return relay.cli.main(["trial", "--case", str(folder), pin, "--out", str(root / "trial"), "--json"])
        if command == "--contrast":
            return relay.cli.main(["contrast", "--case", str(folder), pin, "--example",
                                   "--out", str(root / "contrasted"), "--json"])
        if command == "--consult":
            return relay.cli.main(["consult", "--case", str(folder), pin, "--out", str(root / "consulted"), "--json"])
        return relay.cli.main(["practice", str(folder), pin, "--out", str(root / "handover"), "--json"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--browser":
        browser_sample(Path(sys.argv[2]))
    elif len(sys.argv) == 6 and sys.argv[1] == "--compare":
        raise SystemExit(browser_relay(Path(sys.argv[2]), sys.argv[3], sys.argv[1], sys.argv[4:]))
    elif len(sys.argv) >= 5 and sys.argv[1] == "--walk" and sys.argv[4] in (
            "open", "check", "send", "receive", "desk", "desk-prepare", "desk-check", "desk-send", "desk-retest",
            *BROWSER_EXAMPLES):
        raise SystemExit(browser_relay(Path(sys.argv[2]), sys.argv[3], sys.argv[1], sys.argv[4:]))
    elif len(sys.argv) >= 5 and sys.argv[1] == "--continue-trial" and sys.argv[4] in (
            "trial", "supplement", "compare-versions", "review-positions"):
        raise SystemExit(browser_relay(Path(sys.argv[2]), sys.argv[3], sys.argv[1], sys.argv[4:]))
    elif len(sys.argv) == 4 and sys.argv[1] in ("--relay", "--consult", "--contrast", "--trial"):
        raise SystemExit(browser_relay(Path(sys.argv[2]), sys.argv[3], sys.argv[1]))
    else:
        unittest.main()
