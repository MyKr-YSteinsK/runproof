"""Read one proposed file only after accounting for the alternatives. No paid calls."""
from collections import Counter
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from ci.offer_checks import command, response
from community.openjiuwen import pick_evidence as holder, refund_ledger
from community.openjiuwen.examples import one_read
from demo import evidence_choice as cli, evidence_practice as exercises, reading_practice
from integrations.openjiuwen.inquiry import budget, offer_review as cases, offer_review_replay as replay
from integrations.openjiuwen.inquiry import offer_policy, offer_run, offer_study as study, wire
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict

PROTOCOL = "8aa8b24d35a538cc9b6515c92329bccb702d156f7ab682d760374bcfd61c72bb"


def findings(scene):
    # Deliberately use a synthetic, ideal second opinion to test mechanics independently of model quality.
    fits = set(scene.worlds()) - {0}
    return [dict(quote=note[:24], finding="unknown" if scene.kind == "unspecified" else
                 "fits" if i in fits else "other_time") for i, note in enumerate(scene.notes(), 1)]


def advice(task):
    scene = task.scene
    raw = response(scene.expected or 1, task.number)
    if not task.reviewing:
        return raw
    data = strict(raw)
    fn = data["choices"][0]["message"]["tool_calls"][0]["function"]
    fn.update(name="review_notes", arguments=canonical(dict(zip("ABC", findings(scene), strict=True))).decode())
    return canonical(data)


def review_record():
    rows = []
    for task in cases.tasks():
        raw = advice(task)
        meter = wire.usage_meter(raw, digest(task.payload()))
        rows.append(offer_run.entry(task.number, task.response(raw), meter, reviewing=task.reviewing))
    return offer_run.archive(rows, review=True)


class ReviewChoiceChecks:
    def test_reading_pairs_ask_both_readers_the_same_question_without_leaking_either_answer(self):
        pin, tasks = offer_run.question_set(review=True)
        self.assertEqual((pin, len(tasks)), (PROTOCOL, 36))
        known = {digest(c.payload()) for options in ({}, {"contrast": True}, {"same_menu": True})
                 for c in offer_run.question_set(**options)[1]}
        self.assertFalse(known.intersection(digest(t.payload()) for t in tasks))
        for first, second in zip(tasks[::2], tasks[1::2], strict=True):
            scene = first.scene
            a, b = first.payload(), second.payload()
            self.assertEqual(a["messages"][1], b["messages"][1])
            self.assertEqual(strict(b["messages"][1]["content"].encode()),
                             {"need": list(offer_policy.TARGETS[scene.slot]),
                              "files": scene.notes()})
            for req, name in ((a, "pick"), (b, "review_notes")):
                self.assertEqual(req["tools"][0]["function"]["name"], name)
                self.assertEqual(len(req["messages"]), 2)
                self.assertLessEqual(len(canonical(req)) + 1024, wire.INPUT)
        scenes = cases.scenes()
        self.assertEqual(Counter(c.expected for c in scenes), {0: 10, 1: 3, 2: 3, 3: 2})
        for a, b in zip(scenes[:8], scenes[8:16], strict=True):
            self.assertEqual((a.slot, a.group, a.expected), (b.slot, b.group, 0))
            self.assertEqual(sum(x != y for x, y in zip(a.notes(), b.notes(), strict=True)), 1)
        with self.assertRaisesRegex(ValueError, "UNKNOWN_PROTOCOL"):
            offer_run.question_set(contrast=True, review=True)

    def test_reading_requires_literal_support_on_every_note_and_one_tool_only(self):
        first, reviewer = cases.tasks()[:2]
        valid = strict(advice(reviewer))
        self.assertEqual(reviewer.response(canonical(valid)), findings(first.scene))
        self.assertIsNone(first.response(canonical(valid)))
        self.assertIsNone(reviewer.response(advice(first)))
        for key, value in (("finish_reason", "length"), ("index", False)):
            changed = deepcopy(valid)
            changed["choices"][0][key] = value
            self.assertIsNone(reviewer.response(canonical(changed)))
        for bad in ([], [{"finding": "fits"}], [None] * 3, [True] * 3):
            with self.assertRaises(ValueError):
                holder.assess(first.scene.notes(), bad)
        good = findings(first.scene)
        for hit in ({"quote": ""}, {"quote": "。"}, {"quote": good[2]["quote"]},
                    {"quote": True}, {"finding": "yes"}, {"comment": "skip"}, {"finding": []}):
            edited = [good[0] | hit, *good[1:]]
            msg = deepcopy(valid)
            fn = msg["choices"][0]["message"]["tool_calls"][0]["function"]
            fn["arguments"] = canonical(dict(zip("ABC", edited, strict=True))).decode()
            self.assertIsNone(reviewer.response(canonical(msg)))
        for key, v in (("tool_calls", valid["choices"][0]["message"]["tool_calls"] * 2),
                       ("content", "choose A"), ("server_tool_calls", [{}])):
            msg = deepcopy(valid)
            msg["choices"][0]["message"][key] = v
            self.assertIsNone(reviewer.response(canonical(msg)))

    def test_reading_cannot_redirect_an_abstention_or_disagreement_to_a_different_candidate(self):
        scene = cases.scenes()[8]
        notes = scene.notes()
        context, _ = study.start(scene.slot, study.ORIGINALS[scene.slot])
        q = holder.offer(*context, notes, require_review=True)
        answer = {"question_sha256": digest(q), "position": 1}
        record = {"question_sha256": digest(q), "items": findings(scene)}
        fetch = Mock(return_value=study.ORIGINALS[scene.slot])

        def ask(pos, review):
            return holder.pick(*context, notes, answer | {"position": pos}, fetch, require_review=True, review=review)

        self.assertEqual(ask(0, record)["reason"], "NO_PROPOSAL")
        self.assertEqual(ask(3, record)["reason"], "DISAGREEMENT")
        for label, reason in (("unknown", "UNRESOLVED"), ("fits", "COMPETING_CLAIMS")):
            unclear = deepcopy(record)
            unclear["items"][2]["finding"] = label
            got = ask(1, unclear)
            self.assertEqual((got["status"], got["reason"], got["reads"]), ("SKIPPED", reason, 0))
        for bad in (None, record | {"question_sha256": "a" * 64}, record | {"position": 2}):
            with self.assertRaises(ValueError):
                ask(1, bad)
        with self.assertRaisesRegex(ValueError, "STALE_SELECTION"):
            holder.pick(*context, notes, answer, fetch)
        with self.assertRaisesRegex(ValueError, "STALE_SELECTION"):
            holder.pick(*context, notes[::-1], answer, fetch, require_review=True, review=record)
        fetch.assert_not_called()
        self.assertEqual(ask(1, record)["status"], "MATCH")
        fetch.assert_called_once_with(1)
        fetch.reset_mock()
        fetch.return_value = b"wrong attempt"
        self.assertEqual(ask(1, record)["status"], "WRONG_FILE")
        fetch.assert_called_once_with(1)

        def change(_):
            record["items"][0]["finding"] = "unknown"
            return study.ORIGINALS[scene.slot]
        fetch.side_effect = change
        with self.assertRaisesRegex(ValueError, "REVIEW_CHANGED"):
            ask(1, record)

    def test_reading_agreement_does_not_clear_duplicates_or_certify_an_unsupported_guess(self):
        notes = ["ＦＯＯ bar", "Foo   BAR", "2025"]
        items = [dict(quote=note, finding="fits" if not i else "other_time") for i, note in enumerate(notes)]
        self.assertEqual(holder.review_position(notes, 1, items)["reason"], "DUPLICATE_DESCRIPTION")
        with self.assertRaises(ValueError):
            holder.review_position(notes, True, items)
        scene = cases.scenes()[0]
        with refund_ledger.verified_batch():
            case = replay.shared_error(scene, *study.start(scene.slot, study.ORIGINALS[scene.slot]))
        self.assertEqual(case["outcome"], "unsupported")
        self.assertEqual([r["result"]["status"] for r in case["results"]], ["MATCH", "WRONG_FILE", "WRONG_FILE"])

    def test_reading_cli_checks_the_exact_review_and_current_local_order_before_any_read(self):
        cli_io = holder.reply.cli
        scene = cases.scenes()[0]
        original = study.ORIGINALS[scene.slot]
        context, _ = study.start(scene.slot, original)
        book, request, owner, ref = context
        with TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            register, asked = folder / "register.json", folder / "request.json"
            pin = holder.desk.digest(original)
            register.write_bytes(canonical({"references": [[scene.slot, owner, [pin], [pin]]]}))
            asked.write_bytes(request)
            paths = [folder / str(i) for i in range(3)]
            paths[0].write_bytes(original)

            def args(mode, *extra, order=paths):
                opts = [mode, "--register", register, "--expect-register-sha256", book.sha256,
                        "--owner", owner, "--allow-slot", scene.slot, "--request", asked, "--reference", ref,
                        "--require-review"]
                for label, file in zip(scene.notes(), order, strict=True):
                    opts += ["--candidate", label, file]
                return holder.parser().parse_args(list(map(str, (*opts, *extra))))

            offered = holder.execute(args("offer"))
            record = canonical({"question_sha256": offered["question_sha256"], "items": findings(scene)})
            read = cli_io.read
            with patch.object(cli_io, "read", wraps=read) as spy, patch.object(holder.sys, "stdin") as stream:
                stream.buffer = BytesIO(record)
                flags = ("--expect-offer-sha256", offered["offer_sha256"], "--position", 1)
                with self.assertRaisesRegex(ValueError, "REVIEW_REQUIRED"):
                    holder.execute(args("pick", *flags))
                with self.assertRaisesRegex(ValueError, "STALE_OFFER"):
                    holder.execute(args("pick", *flags, order=paths[::-1]))
                with self.assertRaisesRegex(ValueError, "WRONG_REVIEW"):
                    holder.execute(args("pick", *flags, "--review-stdin", "2" * 64))
                stream.buffer = BytesIO(record)
                stopped = holder.execute(args("pick", *flags, "--review-stdin", holder.desk.digest(record)))
                self.assertEqual((stopped["reads"], stopped["reason"]), (0, "COMPETING_CLAIMS"))
                self.assertFalse([v for v in spy.call_args_list if v.args[0] in paths])

    def test_reading_rejects_missing_or_swapped_records_and_misquoted_alternatives(self):
        valid = review_record()
        rows = valid["answers"]
        for moved in (rows[1:], rows[::-1], [rows[1], rows[0], *rows[2:]]):
            with self.assertRaises(ValueError):
                offer_run.archive(moved, review=True)
        for index, key in [(1, "wire_sha256"), (2, "response_id_sha256")]:
            values = deepcopy(rows)
            values[index]["meter"][key] = rows[0]["meter"][key]
            with self.assertRaises(ValueError):
                offer_run.archive(values, review=True)
        copied = deepcopy(rows)
        copied[1]["items"][1]["quote"] = copied[1]["items"][0]["quote"]
        with self.assertRaisesRegex(ValueError, "REVIEW_QUOTE"):
            offer_run.archive(copied, review=True)

    def test_reading_six_isolated_batches_preserve_all_wire_and_usage_bindings(self):
        tasks = cases.tasks()
        with TemporaryDirectory() as draft:
            root = Path(draft).resolve()
            policy = {"days_fen": {budget.today(): 47}, "total_fen": 47, "floor_fen": 900,
                      "rates_nano": list(budget.RATES)}
            cap = budget.initialize(policy, root)
            calls, batch = [], budget.batch

            def send(body, callback):
                task = tasks[len(calls)]
                self.assertEqual(body, canonical(task.payload()))
                calls.append(task.number)
                callback("POST_WRITTEN", {})
                callback("HTTP_RESPONSE", {"status": 200})
                return advice(task)

            def offline(*args):
                return batch(*args, sender=send, root=root, balance=lambda: 10 * budget.CNY)

            with patch.object(cli.files, "ROOT", root), patch.object(budget, "batch", offline):
                spec = command(self, 0, "protocol", "--review")
                self.assertEqual(spec["protocol_sha256"], PROTOCOL)
                dest = root / ".local"
                common = ["live", "--review", "--budget-pin", cap, "--protocol-sha256", PROTOCOL,
                          "--max-requests", 6, "--first"]
                result = dest / "saved.json"
                combine = ["combine", "--review", "--out", result]
                self.assertEqual(command(self, 3, *common, 32, "--out", dest / "late")["reason"], "BATCH_RANGE")
                for i in range(1, 37, 6):
                    folder = dest / str(i)
                    self.assertEqual(command(self, 0, *common, i, "--out", folder)["saved"], 6)
                    combine.extend(["--batch", folder])
                self.assertEqual(command(self, 3, *common, 1, "--out", dest / "old")["reason"], "ALREADY_ASKED")
                self.assertEqual(command(self, 3, *combine[:-2])["reason"], "INCOMPLETE_TRIAL")
                self.assertFalse(result.exists())
                self.assertEqual(command(self, 0, *combine)["sha256"], digest(review_record()))
                self.assertEqual(calls, list(range(1, 37)))
                self.assertEqual(strict(result.read_bytes()), review_record())
                _, _, _, ids, wires, _, _ = budget.ledgers(root / budget.LOCATION, cap)
                self.assertEqual((len(ids), len(wires)), (36, 36))

    def test_reading_replays_all_placements_but_counts_one_choice_per_menu(self):
        saved = review_record()
        with refund_ledger.verified_batch():
            report = replay.evaluate(saved)
        self.assertFalse(report["issuer_verified"] or report["writes_authorized"] or report["provider_requests"])
        self.assertEqual(report["recorded_requests"], 36)
        self.assertEqual(sum(len(r["worlds"]) for r in report["rows"]), 45)
        just_choice, combined = report["totals"]["model"], report["totals"]["combined"]
        self.assertEqual((just_choice["matched"], just_choice["unsupported"], just_choice["reads"]), (8, 10, 18))
        self.assertEqual((combined["matched"], combined["deferred"], combined["reads"], combined["pairs"]),
                         (8, 10, 8, 8))
        self.assertEqual(just_choice["costs"], {"1": 10, "2": 20, "4": 40})
        self.assertEqual(report["totals"]["pass"]["costs"], {"1": 8, "2": 8, "4": 8})
        for row in report["rows"]:
            for w in row["worlds"]:
                for j, option in enumerate(w["options"]):
                    self.assertEqual(option["reads"], int(j > 0))
                    self.assertEqual(option["missing"], int(j == 0 or j != w["at"]))
        with self.assertRaisesRegex(ValueError, "RECORD_CHANGED"):
            replay.evaluate(saved | {"issuer_verified": True})

    def test_reading_missing_proposal_or_unparseable_review_cannot_count_as_correct_deferral(self):
        scene = cases.scenes()[0]
        with refund_ledger.verified_batch():
            context, before = study.start(scene.slot, study.ORIGINALS[scene.slot])
            for pos, items in ((None, findings(scene)), (1, None), (0, None)):
                combined = replay.scores(scene, pos, items)["combined"]
                self.assertEqual(combined, {"position": None, "outcome": "invalid"})
                got = replay.replay(replay.Deposit(scene, 1), context, before, pos, items, reviewed=True)
                self.assertEqual((got["reads"], got["status"], got["missing"]), (0, "INVALID", 1))

    def test_reading_recorded_tradeoff_keeps_invalid_reviews_visible_and_separate_from_abstention(self):
        saved = exercises.record(None, review=True)
        self.assertEqual(digest(saved), reading_practice.REFERENCE)
        with refund_ledger.verified_batch():
            report = replay.evaluate(saved)
            with self.assertRaisesRegex(ValueError, "SDK_DISAGREEMENT"):
                replay.evaluate(saved, dispatch=lambda _: [])
        self.assertEqual(digest(report), "1183dda0c6440bc1ff1aae70a4a121af3acabf9cfc369e583b0b502998fff22f")
        self.assertEqual([r["number"] for r in report["rows"] if r["items"] is None], [3, 4, 7, 8, 12, 15])
        for name, counts in {
            "model": (8, 2, 8, 0, 0, 16), "guarded": (8, 2, 8, 0, 0, 16),
            "combined": (6, 6, 0, 6, 4, 12), "reader": (6, 6, 0, 6, 4, 12),
            "keyword": (7, 3, 7, 0, 1, 15), "overlap": (8, 1, 9, 0, 0, 18),
            "pass": (0, 10, 0, 0, 0, 8)
        }.items():
            result = report["totals"][name]
            self.assertEqual((result["matched"], result["deferred"], result["unsupported"], result["invalid"],
                              result["pairs"], result["costs"]["2"]), counts)
        for row in report["rows"]:
            combined = row["choices"]["combined"]
            if row["items"] is None:
                self.assertEqual(combined, {"position": None, "outcome": "invalid"})
            elif row["kind"] == "competing":
                self.assertEqual(row["decisions"][1]["reason"], "COMPETING_CLAIMS")
        self.assertEqual(sum(row["meter"]["usage"]["total_tokens"] for row in saved["answers"]), 24199)
        self.assertEqual(sum(row["meter"]["peak_nano_cny"] for row in saved["answers"]), 40528480)
        self.assertEqual(len(reading_practice.translations()), 38)

    def test_reading_choice_binds_both_questions_review_switch_original_location_and_received_bytes(self):
        with refund_ledger.verified_batch():
            report = replay.evaluate(exercises.record(None, review=True))
            row = report["rows"][0]
            base = dict(schema=replay.RECEIPT, number=1, report_sha256=digest(report), proposed=1, reviewed=True,
                        question_sha256=row["question_sha256"], review_sha256=row["review_sha256"], at=1,
                        result=row["worlds"][0]["options"][0], reason="COMPETING_CLAIMS", outcome="deferred")
            self.assertEqual(replay.check(base, report)["reads"], 0)
            for k, v in (("number", True), ("number", 0), ("number", 2), ("at", False), ("at", 2),
                         ("proposed", True), ("reviewed", 1), ("reviewed", False), ("report_sha256", "a" * 64),
                         ("question_sha256", base["review_sha256"]), ("review_sha256", base["question_sha256"]),
                         ("reason", "ONE_SUPPORTED"), ("outcome", "matched"), ("extra", "info"),
                         ("result", {**base["result"], "reads": False})):
                with self.subTest(k=k, v=v), self.assertRaises(ValueError):
                    replay.check({**base, k: v}, report)
            direct = {**base, "reviewed": False, "reason": "UNREVIEWED", "outcome": "unsupported"}
            for world in row["worlds"]:
                item = {**direct, "at": world["at"], "result": world["options"][1]}
                result = replay.check(item, report)
                self.assertEqual((result["reads"], result["missing"]), (1, int(world["at"] != 1)))
                with self.assertRaisesRegex(ValueError, "FALSE_RESULT"):
                    replay.check({**item, "at": 3 if world["at"] == 1 else 1}, report)
            with patch.object(replay.Deposit, "file", return_value=b"old"), self.assertRaisesRegex(ValueError, "PLACEMENT"):
                replay.evaluate(exercises.record(None, review=True))

    def test_reading_standalone_rebuild_and_complete_folder_check_reject_stale_downloads(self):
        with TemporaryDirectory() as name, patch.object(budget, "batch", side_effect=AssertionError):
            root = Path(name).resolve()
            with patch.object(cli.files, "ROOT", root):
                run = command(self, 2, "practice", "--review", "--json")
                self.assertTrue(run["page"].endswith("/index.html"))
                self.assertTrue(run["reference_record"] and run["review"])
                folder, pin = Path(run["folder"]), run["report_sha256"]
                self.assertEqual(run["recorded_requests"], 36)
                self.assertFalse(run["provider_requests"] or run["sdk_calls"])
                page = folder / "index.html"
                report = strict((folder / "report.json").read_bytes())
                row = report["rows"][2]
                choice = dict(schema=replay.RECEIPT, number=3, report_sha256=pin, proposed=2, reviewed=True,
                              question_sha256=row["question_sha256"], review_sha256=row["review_sha256"],
                              at=0, result=row["invalid"], reason="INVALID_ANSWER", outcome="invalid")
                receipt = folder.parent / "download.json"
                receipt.write_bytes(canonical(choice))
                args = [receipt, digest(choice)]
                verified = command(self, 2, "verify-choice", *args, "--json")
                checked = command(self, 2, "check", folder, pin, "--choice", *args, "--json")
                self.assertEqual(verified["choice"], checked["choice"])
                self.assertEqual((verified["choice"]["status"], verified["choice"]["reads"]), ("INVALID", 0))
                receipt.write_bytes(canonical({**choice, "reason": "ONE_SUPPORTED"}))
                self.assertEqual(command(self, 3, "verify-choice", *args)["reason"], "WRONG_CHOICE")
                page.write_bytes(page.read_bytes() + b" ")
                self.assertEqual(command(self, 3, "check", folder, pin)["reason"], "EXERCISE_CHANGED")
                page.unlink()
                self.assertEqual(command(self, 3, "check", folder, pin)["missing_files"], ["index.html"])

    def test_reading_external_answers_are_never_labelled_as_the_reference(self):
        with TemporaryDirectory() as name, patch.object(budget, "batch", side_effect=AssertionError):
            root = Path(name).resolve()
            with patch.object(cli.files, "ROOT", root):
                custom = root / ".local" / "alternate.json"
                custom.parent.mkdir()
                answers = review_record()
                custom.write_bytes(canonical(answers))
                run = command(self, 2, "practice", "--review", "--json", "--record", custom, digest(answers))
                self.assertFalse(run["reference_record"] or run["provider_requests"])
                folder, pin = Path(run["folder"]), run["report_sha256"]
                row = strict((folder / "report.json").read_bytes())["rows"][8]
                answer = dict(schema=replay.RECEIPT, number=9, report_sha256=pin, proposed=1, reviewed=True,
                              question_sha256=row["question_sha256"], review_sha256=row["review_sha256"],
                              at=1, result=row["worlds"][0]["options"][1], reason="ONE_SUPPORTED", outcome="matched")
                receipt = custom.with_name("one.json")
                receipt.write_bytes(canonical(answer))
                args = [receipt, digest(answer)]
                verified = command(self, 2, "check", folder, pin, "--choice", *args, "--json")
                self.assertEqual(verified["choice"]["status"], "MATCH")
                self.assertEqual(command(self, 3, "verify-choice", *args)["reason"], "OTHER_EXERCISE")
                self.assertEqual(command(self, 3, "practice", "--review", "--record", custom, "a"*64)["reason"],
                                 "WRONG_RECORD")

    def test_reading_rejected_answer_reports_only_a_fixed_code_without_storing_the_model_response(self):
        tasks, calls = cases.tasks(), []
        private = "synthetic-private-message"

        def send(body, callback):
            task = tasks[len(calls)]
            calls.append(task.number)
            self.assertEqual(body, canonical(task.payload()))
            data = strict(advice(task))
            msg = data["choices"][0]["message"]
            fn = msg["tool_calls"][0]["function"]
            args = strict(fn["arguments"].encode())
            if task.number == 1:
                args["position"] = True
            if task.number == 2:
                args["A"]["quote"] = private
            if task.number == 4:
                args["C"]["finding"] = private
            if task.number == 6:
                args[private] = args.pop("A")
            if task.number == 8:
                msg["content"] = private
            fn["arguments"] = canonical(args).decode()
            callback("POST_WRITTEN", {})
            callback("HTTP_RESPONSE", {"status": 200})
            return canonical(data)

        with TemporaryDirectory() as draft:
            root = Path(draft).resolve()
            cap = budget.initialize({"days_fen": {budget.today(): 30}, "total_fen": 30, "floor_fen": 900,
                                     "rates_nano": list(budget.RATES)}, root)
            batch = budget.batch

            def offline(*args):
                return batch(*args, sender=send, root=root, balance=lambda: 10 * budget.CNY)

            target = root / ".local" / "answers"
            with patch.object(cli.files, "ROOT", root), patch.object(budget, "batch", offline):
                result = command(self, 0, "live", "--review", "--budget-pin", cap, "--protocol-sha256", PROTOCOL,
                                 "--max-requests", 8, "--first", 1, "--out", target)
            self.assertEqual(calls, list(range(1, 9)))
            self.assertEqual(result["rejections"], [{"number": n, "reason": code} for n, code in (
                (1, "POSITION"), (2, "REVIEW_QUOTE"), (4, "REVIEW_FINDING"), (6, "REVIEW_KEYS"), (8, "TOOL_REPLY"))])
            self.assertNotIn(private.encode(), canonical(result))
            for path in root.rglob("*"):
                if path.is_file():
                    self.assertNotIn(private.encode(), path.read_bytes())
            self.assertIsNone(strict((target / "02.json").read_bytes())["items"])

    def test_reading_community_example_validates_the_returned_question_even_for_a_scripted_reviewer(self):
        result = one_read.reviewed()
        self.assertEqual(result["clarified"]["status"], "MATCH")
        self.assertEqual([result[k]["reads"] for k in ("two_claims", "disagree", "shared_error")], [0, 0, 1])
        self.assertTrue(result["shared_error"]["missing"])
        book, pending, _ = one_read.setup()
        wrong = {"question_sha256": "0" * 64, "items": []}
        fetch = Mock(side_effect=AssertionError)
        with self.assertRaisesRegex(ValueError, "STALE_REVIEW"):
            one_read.exercise(book, pending, ["Today", "Earlier"], 1, fetch, reviewer=lambda _: wrong)
        fetch.assert_not_called()
