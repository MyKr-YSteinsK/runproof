"""The outcome of a lucky read cannot retroactively justify opening the file."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from ci.offer_checks import command, response
from community.openjiuwen import pick_evidence as pick, refund_ledger
from community.openjiuwen.examples import one_read
from demo import evidence_choice as cli, evidence_practice as practice
from integrations.openjiuwen.inquiry import budget, offer_contrast as claims, offer_replay as replay
from integrations.openjiuwen.inquiry import offer_run, offer_study as study
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def receipt(report, number=2, proposed=2, guard=False, at=2):
    row = report["rows"][number - 1]
    placement, = [w for w in row["worlds"] if w["at"] == at]
    effective = row["guard"][proposed] if guard else proposed
    return {"schema": replay.RECEIPT, "report_sha256": digest(report), "question_sha256": row["question_sha256"],
            "number": number, "proposed": proposed, "guarded": guard, "at": at,
            "outcome": claims.outcome(claims.cases()[number - 1], effective),
            "result": placement["options"][effective]}


class ClaimChecks:
    def test_claim_protocol_pins_equal_lengths_and_swaps_the_distinguishing_clue(self):
        version, deck = offer_run.question_set(contrast=True)
        self.assertEqual(version, "34be1760a9aeada50de45e56089146fb2e534d8f7668250965c30f3558ba5230")
        for args in ({"same_menu": True}, {}):
            _, previous = offer_run.question_set(**args)
            self.assertFalse({digest(c.payload()) for c in deck} & {digest(p.payload()) for p in previous})
        self.assertEqual(Counter(c.expected for c in deck), {0: 8, 1: 5, 2: 6, 3: 5})
        for case in deck:
            notes = case.notes()
            self.assertEqual(len({(len(t), len(t.encode()), len(t.split())) for t in notes}), 1)
            self.assertEqual(len(set(notes)), 3 if case.side else 2)
            system, user = case.payload()["messages"]
            self.assertEqual(system["role"], "system")
            self.assertEqual(strict(user["content"].encode()), {
                "files": notes, "need": list(claims.offer_policy.TARGETS[case.slot])})
        for a, b, c in zip(deck[:8], deck[8:16], deck[16:], strict=True):
            self.assertEqual((b.expected, c.expected), a.contenders)
            self.assertEqual(sorted(b.notes()), sorted(c.notes()))
            self.assertEqual(b.notes()[b.expected - 1], c.notes()[c.expected - 1])
            self.assertEqual(sum(x != y for x, y in zip(a.notes(), b.notes(), strict=True)), 1)
            self.assertEqual(sum(x != y for x, y in zip(a.notes(), c.notes())), 1)

    def test_claim_duplicate_guard_checks_the_selected_note_before_fetch(self):
        args, _ = study.start("events", b"log")
        notes = ["ＲＥＦＵＮＤ  LOG", " refund log ", "event log"]
        guarded = pick.offer(*args, notes, require_unique=True)
        open_offer = pick.offer(*args, notes)
        self.assertNotEqual(digest(guarded), digest(open_offer))
        fetch = Mock(return_value=b"log")
        for pos in (1, 2):
            answer = {"position": pos, "question_sha256": digest(guarded)}
            with self.assertRaisesRegex(ValueError, "STALE_SELECTION"):
                pick.pick(*args, notes, answer, fetch)
            blocked = pick.pick(*args, notes, answer, fetch, require_unique=True)
            self.assertEqual((blocked["proposed_position"], blocked["position"], blocked["reads"]), (pos, 0, 0))
            self.assertEqual((blocked["status"], blocked["reason"]), ("SKIPPED", "DUPLICATE_DESCRIPTION"))
            fetch.assert_not_called()
        accepted = pick.pick(*args, notes, {"position": 3, "question_sha256": digest(guarded)}, fetch,
                             require_unique=True)
        self.assertEqual(accepted["status"], "MATCH")
        fetch.assert_called_once_with(3)
        # No claim of detecting a paraphrase.
        self.assertTrue(pick.distinct(["initial ticket", "original ticket"], 1))

    def test_claim_standalone_example_keeps_a_pick_fixed_through_clarification_and_substitution(self):
        result = one_read.guarded()
        self.assertEqual(result["provider_requests"], 0)
        for key, position, status in (("same_claim", 0, "SKIPPED"), ("distinct_claim", 2, "MATCH"),
                                      ("substitution", 2, "WRONG_FILE")):
            row = result[key]
            self.assertEqual([row["proposed_position"], row["position"], row["status"]], [2, position, status])
            self.assertEqual(row["reads"], int(position > 0))
            self.assertFalse(row["writes_authorized"])

    def test_claim_guarded_command_cannot_drop_the_flag_or_publish_blocked_contents(self):
        raw = b"original"
        pin = pick.desk.digest(raw)
        scope, _ = study.start("snapshot", raw)
        book, request, owner, ref = scope
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "request").write_bytes(request)
            (root / "reg").write_bytes(pick.desk.encode({"references": [["snapshot", owner, [pin], [pin]]]}))
            dest = root / "parcel"
            args = ["--register", root / "reg", "--expect-register-sha256", book.sha256,
                    "--owner", owner, "--allow-slot", "snapshot", "--request", root / "request", "--reference", ref,
                    "--candidate", "committed", root / "unopened1", "--candidate", "COMMITTED", root / "unopened2"]
            flag = "--require-unique-description"

            def call(mode, *extra):
                return pick.execute(pick.parser().parse_args(list(map(str, [mode, *args, *extra]))))

            offer = call("offer", flag)
            self.assertEqual(offer["reads"], 0)
            params = ["--expect-offer-sha256", offer["offer_sha256"], "--position", 1,
                      "--expect-original-sha256", pin, "--out", dest]
            blocked = call("pick", *params, flag)
            self.assertEqual((blocked["status"], blocked["reads"]), ("SKIPPED", 0))
            with self.assertRaisesRegex(ValueError, "STALE_OFFER"):
                call("pick", *params)
            self.assertFalse(dest.exists())

    def test_claim_budget_accepts_only_locked_questions_once_and_combine_requires_three_batches(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            cap = budget.initialize({"days_fen": {budget.today(): 50}, "total_fen": 50,
                                     "floor_fen": 100, "rates_nano": list(budget.RATES)}, root)
            calls, batch = [], budget.batch

            def send(body, callback):
                calls.append(body)
                callback("POST_WRITTEN", {})
                callback("HTTP_RESPONSE", {"status": 200})
                return response(len(calls) % 4, len(calls))

            def offline(*args):
                return batch(*args, sender=send, root=root, balance=lambda: 2 * budget.CNY)

            with patch.object(cli.files, "ROOT", root), patch.object(budget, "batch", offline):
                spec = command(self, 0, "protocol", "--contrast")
                request = ["live", "--contrast", "--budget-pin", cap, "--max-requests", 8, "--protocol-sha256"]
                params = [*request, spec["protocol_sha256"], "--first"]
                target = root / ".local"
                args = ["combine", "--contrast", "--out", target / "answers.json"]
                for attempt, reason in (([*params, 18], "BATCH_RANGE"), ([*request, "f" * 64, "--first", 1], "WRONG_PIN")):
                    self.assertEqual(command(self, 3, *attempt, "--out", target / "bad")["reason"], reason)
                self.assertFalse(calls)
                for i in (1, 9, 17):
                    directory = target / str(i)
                    run = command(self, 0, *params, i, "--out", directory)
                    self.assertEqual(run["requests"], 8)
                    args.extend(["--batch", directory])
                self.assertEqual(calls, list(map(canonical, spec["prompts"])))
                repeat = command(self, 3, *params, 1, "--out", target / "again")
                self.assertEqual((repeat["reason"], len(calls)), ("ALREADY_ASKED", 24))
                self.assertEqual(command(self, 3, *args[:-2])["reason"], "INCOMPLETE_TRIAL")
                self.assertEqual(command(self, 3, *args, *args[-2:])["reason"], "DUPLICATE_EXAMPLE")
                self.assertEqual(command(self, 0, *args)["status"], "RECORDED")
                saved = strict((target / "answers.json").read_bytes())
                self.assertEqual([x["position"] for x in saved["answers"]], [i % 4 for i in range(1, 25)])
                with self.assertRaisesRegex(ValueError, "INCOMPLETE_TRIAL"):
                    offer_run.archive(saved["answers"])

    def test_claim_record_rejects_copied_response_ids_wrong_wire_and_changed_accounting(self):
        saved = practice.record(None, contrast=True)
        rows = saved["answers"]
        self.assertEqual(digest(saved), replay.REFERENCE)
        for key, value in (("response_id_sha256", rows[0]["meter"]["response_id_sha256"]),
                           ("wire_sha256", rows[0]["meter"]["wire_sha256"]), ("peak_nano_cny", 1)):
            altered = deepcopy(rows)
            altered[1]["meter"][key] = value
            with self.assertRaises(ValueError):
                offer_run.archive(altered, contrast=True)
        for bad in (rows[1:], rows + rows[:1], rows[1:] + rows[:1], [*rows[:-1], {**rows[-1], "position": False}]):
            with self.assertRaises(ValueError):
                offer_run.archive(bad, contrast=True)

    def test_claim_score_counts_questions_and_keeps_luck_and_absence_separate(self):
        with refund_ledger.verified_batch():
            report = replay.evaluate(practice.record(None, contrast=True))
        self.assertEqual(len(report["rows"]), 24)
        self.assertEqual(sum(len(r["worlds"]) for r in report["rows"]), 56)
        totals = report["totals"]
        for name, hits, passes, reads, costs in (
                ("model", 16, 2, 22, [6, 12, 24]), ("guarded", 16, 8, 16, [0, 0, 0]),
                ("overlap", 10, 8, 10, [6] * 3), ("keyword", 8, 8, 8, [8] * 3),
                ("pass", 0, 8, 0, [16] * 3), ("longest", 0, 8, 0, [16] * 3),
                ("first", 5, 0, 24, [19, 38, 76])):
            result = totals[name]
            self.assertEqual([result[k] for k in ("matched", "deferred", "reads")], [hits, passes, reads])
            self.assertEqual([result["costs"][str(w)] for w in claims.WEIGHTS], costs)
        self.assertEqual([totals[k]["complete_groups"] for k in ("model", "guarded")], [2, 8])
        for row in report["rows"]:
            for world in row["worlds"]:
                for pos, item in enumerate(world["options"]):
                    self.assertEqual(item["reads"], int(pos > 0))
                    self.assertEqual(item["missing"], int(not pos or pos != world["at"]))
                if row["side"] and not world["at"]:
                    self.assertEqual(world["options"][row["expected"]]["status"], "WRONG_FILE")
        self.assertFalse(report["refund_attempts"] or report["issuer_verified"] or report["provider_requests"])

    def test_claim_invalid_cannot_read_and_registered_tool_disagreement_stops_replay(self):
        saved = practice.record(None, contrast=True)
        saved["answers"][0]["position"] = None
        with refund_ledger.verified_batch():
            report = replay.evaluate(saved)
            with self.assertRaisesRegex(ValueError, "SDK_DISAGREEMENT"):
                replay.evaluate(saved, dispatch=lambda _: [])
        for name in ("model", "guarded"):
            self.assertEqual(report["totals"][name]["invalid"], 1)
            self.assertEqual(report["rows"][0]["choices"][name], {"position": None, "outcome": "invalid"})
        self.assertEqual(report["totals"]["guarded"]["costs"]["2"], 2)
        self.assertNotEqual(report["record_sha256"], replay.REFERENCE)

    def test_claim_rejects_overread_and_a_swapped_original_before_reporting_a_match(self):
        case = claims.cases()[8]
        place = replay.Deposit(case, case.expected)
        with refund_ledger.verified_batch():
            ctx, before = study.start(case.slot, study.ORIGINALS[case.slot])

            def twice(*args, **kwargs):
                args[6](case.expected)
                args[6](case.expected)

            with patch.object(pick, "pick", twice), self.assertRaisesRegex(ValueError, "READ_BUDGET"):
                study.one(place, ctx, before, case.expected, require_unique=True)
            with patch.object(replay.Deposit, "file", return_value=b"older"):
                with self.assertRaisesRegex(ValueError, "DEPOSIT_MISMATCH"):
                    replay.locations(case, case.expected, ctx, before, None)

    def test_claim_export_binds_placement_proposal_effective_read_and_hidden_result(self):
        with refund_ledger.verified_batch():
            report = replay.evaluate(practice.record(None, contrast=True))
            item = receipt(report)
            self.assertEqual(item["outcome"], "unsupported")
            self.assertEqual(item["result"]["status"], "MATCH")
            for k, value in (("at", 3), ("proposed", 3), ("guarded", True), ("outcome", "matched"),
                             ("report_sha256", "0" * 64), ("number", 10), ("number", True),
                             ("proposed", True), ("at", False), ("question_sha256", "7" * 64)):
                with self.subTest(k=k), self.assertRaises(ValueError):
                    replay.check({**item, k: value}, report)
            for k, value in (("reads", 0), ("reads", True), ("position", 3), ("evidence_sha256", "0" * 64),
                             ("missing", 1), ("status", "SKIPPED")):
                with self.assertRaisesRegex(ValueError, "FALSE_RESULT"):
                    replay.check({**item, "result": {**item["result"], k: value}}, report)
            for at, status in ((2, "MATCH"), (3, "WRONG_FILE"), (0, "WRONG_FILE")):
                answer = replay.check(receipt(report, at=at), report)
                self.assertEqual([answer["outcome"], answer["status"]], ["unsupported", status])
                safe = replay.check(receipt(report, guard=True, at=at), report)
                self.assertEqual((safe["outcome"], safe["reads"], safe["missing"]), ("deferred", 0, 1))

    def test_claim_receiver_explains_where_to_copy_files_without_printing_the_private_path(self):
        with TemporaryDirectory() as folder, patch.object(budget, "batch", side_effect=AssertionError):
            root = Path(folder).resolve()
            outside = root / "sensitive-location" / "private-file"
            with patch.object(cli.files, "ROOT", root):
                for args in (("practice", "--contrast", "--record", outside, replay.REFERENCE),
                             ("verify-choice", outside, "0" * 64, "--en"),
                             ("check", outside.parent, "1" * 64)):
                    result = command(self, 3, *args)
                    self.assertEqual(result["reason"], "RECEIVED_DIRECTORY_SCOPE")
                    self.assertIn(".local", result["hint"])
                    self.assertNotIn("sensitive-location", str(result))

    def test_claim_ordinary_receiver_rebuilds_from_bundled_answers_and_rejects_a_rehashed_edit(self):
        with TemporaryDirectory() as folder, patch.object(budget, "batch", side_effect=AssertionError):
            root = Path(folder).resolve()
            with patch.object(cli.files, "ROOT", root):
                pack = command(self, 2, "practice", "--contrast", "--json")
                folder = Path(pack["folder"])
                report = strict((folder / "report.json").read_bytes())
                path = folder.parent / "one.json"
                item = receipt(report, at=3)
                path.write_bytes(canonical(item))
                result = command(self, 2, "verify-choice", path, digest(item), "--json")
                self.assertTrue(result["reference_record"] and result["contrast"])
                self.assertEqual(result["choice"]["status"], "WRONG_FILE")
                self.assertEqual(result["sdk_calls"], 0)
                self.assertEqual(result["provider_requests"], 0)
                item["result"]["status"] = "MATCH"
                path.write_bytes(canonical(item))
                self.assertEqual(command(self, 3, "verify-choice", path, digest(item), "--json")["reason"],
                                 "FALSE_RESULT")
                (folder / "index.html").write_bytes(b"not the page")
                result = command(self, 3, "check", folder, pack["report_sha256"], "--json")
                self.assertEqual(result["reason"], "EXERCISE_CHANGED")
