"""Control the one-file budget and demonstrate that an apparently good suggestion is never evidence."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from community.openjiuwen import pick_evidence, refund_ledger
from community.openjiuwen.examples import one_read
from demo import evidence_choice as cli, evidence_practice as practice
from integrations.openjiuwen.inquiry import budget, offer_cases, offer_policy, offer_run, offer_study, wire
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def response(position, number):
    msg = {"role": "assistant", "tool_calls": [{"type": "function", "function": {
        "name": "pick", "arguments": canonical({"position": position}).decode()}}]}
    return canonical({"id": f"offline-{number}", "object": "chat.completion", "model": wire.MODEL,
                      "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls"}],
                      "usage": {"prompt_tokens": 400, "completion_tokens": 10, "total_tokens": 410}})


def synthetic_record():
    rows = []
    for case in offer_cases.cases():
        pos = [1, 2, 3, 0, None][(case.number - 1) % 5]
        meter = wire.usage_meter(response(pos, case.number), digest(case.payload()))
        rows.append(offer_run.entry(case.number, pos, meter))
    return offer_run.archive(rows)


def command(test, expected, *args):
    out, err = StringIO(), StringIO()
    with redirect_stderr(err), redirect_stdout(out):
        code = cli.main(list(map(str, args)))
    test.assertEqual(code, expected, (out.getvalue()[:150], err.getvalue()[:150]))
    reply = strict((err if expected == 3 else out).getvalue().encode())
    test.assertFalse(reply["writes_authorized"])
    return reply


class OfferChecks:
    def test_offer_two_requests_can_give_opposite_results_for_the_same_receipt(self):
        with TemporaryDirectory() as name, patch.object(budget, "batch", side_effect=AssertionError):
            root = Path(name).resolve()
            with patch.object(cli.files, "ROOT", root):
                exercise = command(self, 2, "practice", "--json")
                folder, pin = Path(exercise["folder"]), exercise["report_sha256"]
                control = exercise["same_menu"]
                self.assertEqual(control["recorded_requests"], 8)
                self.assertEqual(control["totals"]["model"], dict(matched=6, wrong=1, declined=1, missed=0,
                                                                  invalid=0, reads=7))
                self.assertEqual(control["totals"]["keyword"]["matched"], 5)
                report = strict((folder / "report.json").read_bytes())
                self.assertEqual(report["same_menu"]["record_sha256"], practice.MENU_REFERENCE)
                rows = report["same_menu"]["rows"]
                self.assertEqual([c["status"] for c in report["same_menu"]["controls"]], ["WRONG_FILE"] * 6)
                self.assertEqual(rows[2]["notes"], rows[3]["notes"])
                self.assertEqual([r["choices"]["model"]["position"] for r in rows[2:4]], [3, 3])
                receipt = folder.parent / "one.json"
                for n, status in [(3, "WRONG_FILE"), (4, "MATCH")]:
                    item = {"schema": "runproof-evidence-menu-receipt/v1", "report_sha256": pin,
                            "question_sha256": digest(offer_cases.menu_cases()[n - 1].payload()),
                            "number": n, "position": 3, "replaced": False, "status": status}
                    receipt.write_bytes(canonical(item))
                    checked = command(self, 2, "verify-choice", receipt, digest(item), "--json")
                    self.assertEqual(checked["choice"]["status"], status)
                    self.assertEqual(checked["choice"]["slot"], rows[n - 1]["slot"])
                    self.assertTrue(checked["choice"]["same_menu"])
                    self.assertEqual(checked["provider_requests"], 0)
                with refund_ledger.verified_batch():
                    for change in ({"schema": "runproof-evidence-choice-receipt/v1"}, {"number": 3},
                                   {"number": 9}, {"question_sha256": "0" * 64}, {"position": False},
                                   {"replaced": True}, {"status": "SKIPPED"}):
                        with self.assertRaises(ValueError):
                            practice.check_choice(canonical({**item, **change}), report)
                complete = command(self, 2, "check", folder, pin, "--choice", receipt, digest(item), "--json")
                self.assertEqual(complete["choice"], checked["choice"])
                with refund_ledger.verified_batch():
                    for position, replaced, status, words, english in [
                            (3, False, "MATCH", "选择 C", "Picked C"),
                            (3, True, "WRONG_FILE", "原件已调换", "Original substituted"),
                            (0, False, "SKIPPED", "先不取", "Passed")]:
                        rec = {**item, "position": position, "replaced": replaced, "status": status}
                        choice = practice.check_choice(canonical(rec), report)
                        for en, label in [(False, words), (True, english)]:
                            output = StringIO()
                            with redirect_stdout(output):
                                practice.describe({**checked, "choice": choice}, en)
                            message = output.getvalue()
                            self.assertIn(label, message)
                            self.assertIn(status, message)
                            self.assertIn(digest(rec), message)
                            self.assertIn(offer_policy.TARGETS["receipt"][int(en)], message)
                            self.assertNotIn("DeepSeek", message)
                            self.assertNotIn("TX-04", message)
                menu = folder / "menu-answers.json"
                menu.rename(folder.parent / menu.name)
                missing = command(self, 3, "check", folder, pin, "--json")
                self.assertEqual(missing["reason"], "MISSING_EXERCISE_FILES")
                self.assertEqual(missing["missing_files"], ["menu-answers.json"])
                self.assertEqual(missing["provider_requests"], 0)
                menu.write_bytes((folder / "answers.json").read_bytes())
                self.assertEqual(command(self, 3, "check", folder, pin, "--json")["reason"], "WRONG_RECORD")

    def test_offer_previous_record_and_download_still_verify_without_a_new_trial(self):
        with TemporaryDirectory() as name, patch.object(budget, "batch", side_effect=AssertionError):
            root = Path(name).resolve()
            pin = "b919d3bec53b498cd690d4c5f1a7fdfd901fe2344ded8a2d42c6735195fb5802"
            item = {"schema": "runproof-evidence-choice-receipt/v1", "report_sha256": pin,
                    "number": 1, "position": 1, "replaced": False, "status": "MATCH"}
            receipt = root / ".local" / "saved.json"
            receipt.parent.mkdir()
            receipt.write_bytes(canonical(item))
            with patch.object(cli.files, "ROOT", root):
                reply = command(self, 2, "verify-choice", receipt, digest(item), "--json")
                self.assertEqual(reply["report_sha256"], pin)
                self.assertNotIn("same_menu", reply)
                self.assertEqual(reply["choice"]["status"], "MATCH")
                self.assertFalse(reply["choice"]["same_menu"])
                self.assertEqual(reply["provider_requests"], 0)

    def test_offer_same_menu_changes_only_the_need_and_balances_positions(self):
        pin, deck = offer_run.question_set(same_menu=True)
        self.assertEqual(len(deck), 8)
        self.assertNotEqual(pin, digest(offer_cases.protocol()))
        self.assertEqual(pin, digest(offer_cases.menu_protocol()))
        self.assertEqual(len({digest(c.payload()) for c in deck}), 8)
        for group in (deck[:4], deck[4:]):
            self.assertEqual({c.slot for c in group}, set(offer_study.ORIGINALS))
            bodies, keys = [], []
            for case in group:
                notes = case.notes()
                self.assertEqual(len(set(notes)), 3)
                self.assertEqual(len({len(s) for s in notes}), 1)
                self.assertEqual(len({len(s.encode()) for s in notes}), 1)
                self.assertEqual(len({len(s.split()) for s in notes}), 1)
                body = case.payload()
                view = strict(body["messages"][1].pop("content").encode())
                self.assertEqual(view, {"need": list(offer_policy.TARGETS[case.slot]), "files": notes})
                bodies.append((body, view["files"]))
                matches = [n for n in (1, 2, 3) if case.file(n, offer_study.ORIGINALS) ==
                           offer_study.ORIGINALS[case.slot]]
                keys.append(matches[0] if matches else 0)
            self.assertEqual(sorted(keys), [0, 1, 2, 3])
            self.assertTrue(all(item == bodies[0] for item in bodies))

    def test_offer_same_menu_cannot_mix_protocols_or_resend(self):
        with TemporaryDirectory() as name:
            root = Path(name).resolve()
            policy = {"days_fen": {budget.today(): 50}, "total_fen": 50, "floor_fen": 100,
                      "rates_nano": list(budget.RATES)}
            pin = budget.initialize(policy, root)
            batch = budget.batch
            calls = []

            def sender(raw, callback):
                calls.append(raw)
                callback("POST_WRITTEN", {})
                callback("HTTP_RESPONSE", {"status": 200})
                return response(len(calls) % 4, len(calls))

            def offline(*args):
                return batch(*args, root=root, sender=sender, balance=lambda: 2 * budget.CNY)

            with patch.object(cli.files, "ROOT", root), patch.object(budget, "batch", offline):
                protocol = command(self, 0, "protocol", "--same-menu")
                common = ["live", "--budget-pin", pin, "--first", "1", "--max-requests", "8", "--protocol-sha256"]
                folder = root / ".local" / "fixed"
                for flag, bad_pin in (([], protocol["protocol_sha256"]), (["--same-menu"], digest(offer_cases.protocol()))):
                    invalid = command(self, 3, *common, bad_pin, *flag, "--out", folder)
                    self.assertEqual(invalid["reason"], "WRONG_PIN")
                self.assertFalse(calls or folder.exists())
                args = [*common, protocol["protocol_sha256"], "--same-menu", "--out"]
                self.assertEqual(command(self, 0, *args, folder)["requests"], 8)
                self.assertEqual(calls, list(map(canonical, protocol["prompts"])))
                self.assertEqual(command(self, 3, *args, folder.parent / "again")["reason"], "ALREADY_ASKED")
                self.assertEqual(len(calls), 8)
                output = folder.parent / "answers.json"
                args = ["combine", "--batch", folder, "--out", output]
                self.assertEqual(command(self, 3, *args)["reason"], "INCOMPLETE_TRIAL")
                self.assertFalse(output.exists())
                command(self, 0, *args, "--same-menu")
                saved = strict(output.read_bytes())
                self.assertEqual(saved["protocol_sha256"], protocol["protocol_sha256"])
                with self.assertRaisesRegex(ValueError, "INCOMPLETE_TRIAL"):
                    offer_run.archive(saved["answers"])

    def test_offer_longest_rule_and_same_menu_preserve_negative_results(self):
        with refund_ledger.verified_batch():
            primary = offer_study.evaluate(synthetic_record())
            original = digest(primary)
            deck = offer_cases.menu_cases()
            rows = [offer_run.entry(c.number, v, wire.usage_meter(response(v, c.number), digest(c.payload())))
                    for c, v in zip(deck, (1, 0, None, 3, 2, 3, 1, 0), strict=True)]
            record = offer_run.archive(rows, same_menu=True)
            report = offer_study.extend(primary, record)
            self.assertEqual(digest(primary), original)
            control = report["same_menu"]
            self.assertEqual(control["old_longest"]["matched"], 32)
            self.assertEqual(control["old_longest"]["wrong"], 8)
            self.assertEqual(control["totals"]["longest"]["reads"], 0)
            self.assertEqual(control["totals"]["longest"]["missed"], 6)
            self.assertEqual(control["totals"]["model"]["invalid"], 1)
            self.assertEqual(control["totals"]["all"], {"matched": 6, "reads": 24})
            self.assertTrue(all(r["missing"] == 1 for c in control["rows"] for r in c["substituted"]))
            mixed = deepcopy(record)
            mixed["answers"][0]["meter"] = synthetic_record()["answers"][0]["meter"]
            with self.assertRaises(ValueError):
                offer_study.extend(primary, mixed)
            mixed = deepcopy(record)
            mixed["answers"][2]["meter"]["response_id_sha256"] = rows[0]["meter"]["response_id_sha256"]
            with self.assertRaisesRegex(ValueError, "DUPLICATE_RESPONSE"):
                offer_study.extend(primary, mixed)

    def test_offer_file_command_opens_only_the_chosen_item_and_emits_an_existing_parcel(self):
        desk = pick_evidence.desk
        original = b"raw bytes\r\n"
        pin = desk.digest(original)
        args, before = offer_study.start("events", original)
        book, request, owner, ref = args
        with TemporaryDirectory() as work:
            base = Path(work).resolve()
            register, issued, out = base / "register.json", base / "request.json", base / "parcel"
            register.write_bytes(desk.encode({"references": [["events", owner, [pin], [pin]]]}))
            issued.write_bytes(request)
            wrong, right = base / "candidate1", base / "candidate2"
            wrong.write_bytes(b"earlier transaction")
            right.write_bytes(original)
            paths = (wrong, right, base / "never-read")
            cli_io = pick_evidence.reply.cli

            def call(mode, *flags, order=paths):
                opts = [mode, "--register", register, "--expect-register-sha256", book.sha256,
                        "--owner", owner, "--allow-slot", "events", "--request", issued, "--reference", ref]
                for path in order:
                    opts.extend(["--candidate", "events.jsonl", path])
                parsed = pick_evidence.parser().parse_args([str(v) for v in (*opts, *flags)])
                return pick_evidence.execute(parsed)

            with patch.object(cli_io, "read", wraps=cli_io.read) as read:
                def accesses():
                    result = [c.args[0] for c in read.call_args_list if c.args[0] in paths]
                    read.reset_mock()
                    return result

                offered = call("offer")
                self.assertEqual(accesses(), [])
                self.assertNotIn(str(base), str(offered))
                self.assertNotIn(pin, str(offered))
                flags = ("--expect-offer-sha256", offered["offer_sha256"], "--out", out)
                with self.assertRaisesRegex(ValueError, "REPLY_OPTIONS"):
                    call("pick", *flags, "--position", 2)
                with self.assertRaisesRegex(ValueError, "WRONG_ORIGINAL"):
                    call("pick", *flags, "--position", 2, "--expect-original-sha256", "0" * 64)
                ready = (*flags, "--expect-original-sha256", pin, "--position")
                with self.assertRaisesRegex(ValueError, "STALE_OFFER"):
                    call("pick", *ready, 2, order=(right, wrong, paths[2]))
                self.assertEqual(call("pick", *ready, 0)["status"], "SKIPPED")
                self.assertEqual(accesses(), [])
                self.assertEqual(call("pick", *ready, 1)["status"], "WRONG_FILE")
                self.assertEqual(accesses(), [wrong])
                self.assertFalse(out.exists())
                self.assertEqual(call("pick", *ready, 2)["status"], "MATCH")
                self.assertEqual(accesses(), [right])
            manifest = (out / "reply.json").read_bytes()
            self.assertEqual(desk.resolve_reply(manifest, [before]), (1, {"original-01.bin": pin}))
            self.assertEqual((out / "original-01.bin").read_bytes(), original)
            with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
                call("pick", *ready, 2)

    def test_offer_does_not_publish_a_reply_when_the_request_changes_during_fetch(self):
        desk = pick_evidence.desk
        source = b"transaction receipt"
        pin = desk.digest(source)
        (book, request, owner, ref), _ = offer_study.start("receipt", source)
        with TemporaryDirectory() as work:
            base = Path(work).resolve()
            raw, issued, register = base / "original", base / "request", base / "register"
            raw.write_bytes(source)
            issued.write_bytes(request)
            register.write_bytes(desk.encode({"references": [["receipt", owner, [pin], [pin]]]}))
            flags = ["--register", str(register), "--expect-register-sha256", book.sha256, "--owner", owner,
                     "--request", str(issued), "--allow-slot", "receipt", "--reference", ref,
                     "--candidate", "database", str(raw)]
            parse = pick_evidence.parser().parse_args
            offered = pick_evidence.execute(parse(["offer", *flags]))
            out = base / "parcel"
            args = parse(["pick", *flags, "--expect-offer-sha256", offered["offer_sha256"], "--position", "1",
                          "--out", str(out), "--expect-original-sha256", pin])
            cli_io = pick_evidence.reply.cli
            read = cli_io.read

            def change(path, *opts):
                body = read(path, *opts)
                if path == raw:
                    issued.write_bytes(b"{}")
                return body

            with patch.object(cli_io, "read", change), self.assertRaisesRegex(ValueError, "INPUT_CHANGED"):
                pick_evidence.execute(args)
            self.assertFalse(out.exists())

    def test_offer_example_recipient_rechecks_the_bytes_even_when_the_title_matches(self):
        rows = one_read.example()
        self.assertEqual([(r["reads"], r["missing"]) for r in rows], [(0, 1), (1, 1), (1, 0), (1, 1)])
        self.assertFalse(any(row["writes_authorized"] for row in rows))
        self.assertEqual(rows[-1]["position"], rows[-2]["position"])

    def test_offer_identical_notes_do_not_distinguish_four_different_inventories(self):
        with patch.object(pick_evidence, "pick", wraps=pick_evidence.pick) as pick:
            result = one_read.same_notes()
        self.assertEqual(pick.call_count, 16)
        views = {canonical(pick_evidence.offer(*call.args[:5])) for call in pick.call_args_list}
        self.assertEqual(len(views), 1)
        self.assertEqual(sha256(views.pop()).hexdigest(), result["question_sha256"])
        self.assertEqual([case["original_position"] for case in result["cases"]], [0, 1, 2, 3])
        for case in result["cases"]:
            for pos, row in enumerate(case["attempts"]):
                matched = pos > 0 and pos == case["original_position"]
                expected = "SKIPPED" if not pos else "MATCH" if matched else "WRONG_FILE"
                self.assertEqual(row, {"status": expected, "position": pos, "reads": int(pos > 0),
                                       "missing": int(not matched), "writes_authorized": False})

    def test_offer_one_callback_or_none_with_no_unrelated_digest_in_the_receipt(self):
        original, wrong = b"signed separately", b"other operation"
        args, _ = offer_study.start("ticket", original)
        notes = ["same title", "same title", "unrelated"]
        q = pick_evidence.offer(*args, notes)
        self.assertNotIn(sha256(original).hexdigest(), str(q))
        for index, expected in ((0, "SKIPPED"), (1, "WRONG_FILE"), (2, "MATCH")):
            fetch = Mock(side_effect=lambda n: [wrong, original][n - 1])
            report = pick_evidence.pick(*args, notes, {"question_sha256": digest(q), "position": index}, fetch)
            self.assertEqual(report["status"], expected)
            self.assertNotIn(sha256(wrong).hexdigest(), str(report))
            self.assertFalse(report["writes_authorized"])
            if index:
                fetch.assert_called_once_with(index)
            else:
                fetch.assert_not_called()

    def test_offer_denies_stale_order_wrong_scope_and_invalid_position_before_read(self):
        args, _ = offer_study.start("events", b"events")
        another, _ = offer_study.start("events", b"next events")
        notes = ["earlier", "newer", "copy"]
        item = {"question_sha256": digest(pick_evidence.offer(*args, notes)), "position": 1}
        fetch = Mock(side_effect=AssertionError)
        for setup, titles, reply in [(args, notes[::-1], item), (another, notes, item),
                                     ((*args[:2], "other", args[3]), notes, item),
                                     (args, notes, dict(item, write=True)),
                                     (args, ["bad\nheader"], item),
                                     *((args, notes, dict(item, position=n)) for n in (True, -1, 4, 1.0, "1"))]:
            with self.assertRaises(ValueError):
                pick_evidence.pick(*setup, titles, reply, fetch)
        fetch.assert_not_called()

        def replace(n):
            notes.reverse()
            return b"events"

        with self.assertRaisesRegex(ValueError, "CANDIDATES_CHANGED"):
            pick_evidence.pick(*args, notes, item, replace)

    def test_offer_protocol_separates_the_choices_from_the_answers(self):
        pin, deck = offer_run.question_set()
        self.assertEqual(len(deck), 40)
        self.assertEqual(digest(offer_cases.protocol()), pin)
        for a, b in zip(deck[::2], deck[1::2], strict=True):
            self.assertEqual(sorted(a.notes()), sorted(b.notes()))
            self.assertTrue(all(x != y for x, y in zip(a.notes(), b.notes(), strict=True)))
        for case in deck:
            body = case.payload()
            self.assertEqual(len(body["tools"]), 1)
            self.assertEqual(body["tools"][0]["function"]["name"], "pick")
            self.assertEqual(strict(body["messages"][1]["content"].encode()),
                             {"need": list(offer_policy.TARGETS[case.slot]), "files": case.notes()})
            self.assertLessEqual(len(canonical(body)) + 1024, wire.INPUT)
            self.assertFalse(body["stream"])
        for bad in (True, -1, 4, "1", 0.5, None):
            self.assertIsNone(offer_policy.position(response(bad, 1)))
        for n in range(4):
            self.assertEqual(offer_policy.position(response(n, 1)), n)
        broken = strict(response(1, 1))
        broken["choices"] *= 2
        self.assertIsNone(offer_policy.position(canonical(broken)))

    def test_offer_replay_rejects_missing_extra_reordered_and_reused_answers(self):
        record = synthetic_record()
        rows = record["answers"]
        for wrong in (rows[:-1], rows + rows[:1], rows[::-1], rows[1:] + rows[:1]):
            with self.assertRaises(ValueError):
                offer_run.archive(wrong)
        altered = deepcopy(rows)
        altered[1]["meter"]["response_id_sha256"] = rows[0]["meter"]["response_id_sha256"]
        with self.assertRaisesRegex(ValueError, "DUPLICATE_RESPONSE"):
            offer_run.archive(altered)
        altered[1]["meter"]["wire_sha256"] = rows[0]["meter"]["wire_sha256"]
        with self.assertRaisesRegex(ValueError, "MODEL_BINDING"):
            offer_run.archive(altered)

    def test_offer_all_origins_and_hidden_replacements_are_checked_before_credit(self):
        with refund_ledger.verified_batch():
            result = offer_study.evaluate(synthetic_record())
        self.assertEqual(result["totals"]["all"], {"reads": 120, "matched": 32})
        model = result["totals"]["model"]
        self.assertEqual((model["reads"], model["invalid"]), (24, 8))
        self.assertEqual(len(result["controls"]), 8)
        self.assertTrue(all(c["missing"] == 1 for c in result["controls"]))
        self.assertTrue(all(row["choices"]["model"]["reads"] <= 1 for row in result["rows"]))
        self.assertEqual(sum(model[k] for k in ("matched", "wrong", "declined", "missed", "invalid")), 40)
        self.assertFalse(result["writes_authorized"] or result["provider_requests"])
        with refund_ledger.verified_batch(), self.assertRaisesRegex(ValueError, "SDK_DISAGREEMENT"):
            offer_study.evaluate(synthetic_record(), dispatch=lambda _: [])

    def test_offer_no_budget_or_bad_protocol_stops_before_network(self):
        with patch.object(budget, "batch", side_effect=AssertionError("no paid run")) as send:
            for pin, first, count in [("0" * 64, 1, 1), (digest(offer_cases.protocol()), 1, 9),
                                      (digest(offer_cases.protocol()), 40, 2)]:
                command(self, 3, "live", "--protocol-sha256", pin, "--budget-pin", "7" * 64,
                        "--first", first, "--max-requests", count, "--out", "unused")
            send.assert_not_called()

    def test_offer_saved_exercise_and_standalone_choice_replay_without_network(self):
        with TemporaryDirectory() as name, patch.object(budget, "batch", side_effect=AssertionError):
            root = Path(name).resolve()
            with patch.object(cli.files, "ROOT", root):
                result = command(self, 2, "practice", "--json")
                self.assertTrue(result["reference_record"])
                self.assertEqual((result["recorded_requests"], result["provider_requests"]), (40, 0))
                folder = Path(result["folder"])
                pin = result["report_sha256"]
                report = strict((folder / "report.json").read_bytes())
                self.assertEqual(report["record_sha256"], practice.REFERENCE)
                self.assertEqual(digest(report), pin)
                self.assertEqual([report["totals"][method]["matched"] for method in ("first","keyword","model","all")],
                                 [11, 16, 31, 32])
                self.assertEqual([row["choices"]["model"]["position"] for row in report["rows"][12:14]], [1, 0])
                self.assertEqual([c["status"] for c in report["controls"]], ["WRONG_FILE"] * 8)
                item = {"schema": "runproof-evidence-choice-receipt/v1", "report_sha256": pin, "number": 1,
                        "position": 1, "replaced": True, "status": "WRONG_FILE"}
                download = folder.parent / "download.json"
                download.write_bytes(canonical(item))
                check = command(self, 2, "check", folder, pin, "--choice", download, digest(item), "--json")
                solo = command(self, 2, "verify-choice", download, digest(item), "--json")
                self.assertEqual(check["choice"], solo["choice"])
                self.assertEqual((solo["choice"]["missing"], solo["choice"]["reads"]), (1, 1))
                self.assertEqual(command(self, 3, "verify-choice", download, "0" * 64, "--json")["reason"],
                                 "WRONG_CHOICE")
                with refund_ledger.verified_batch():
                    for updates, reason in [({"status": "MATCH"}, "FALSE_MATCH"), ({"replaced": False}, "FALSE_MATCH"),
                                            ({"number": 3}, "NOT_A_CONTROL"), ({"position": True}, "CHOICE"),
                                            ({"report_sha256": "0" * 64}, "OTHER_EXERCISE")]:
                        with self.assertRaisesRegex(ValueError, reason):
                            practice.check_choice(canonical({**item, **updates}), report)
                changed = folder / "index.html"
                changed.write_bytes(changed.read_bytes() + b"<!-- changed -->")
                self.assertEqual(command(self, 3, "check", folder, pin, "--json")["reason"], "EXERCISE_CHANGED")
                (folder / "answers.json").write_bytes(b"{}")
                self.assertEqual(command(self, 3, "check", folder, pin, "--json")["reason"], "WRONG_RECORD")

    def test_offer_custom_answers_need_all_rows_and_remain_distinct_from_the_bundled_record(self):
        with TemporaryDirectory() as name, patch.object(budget, "batch", side_effect=AssertionError):
            root = Path(name).resolve()
            local = root / ".local"
            batch, archive = local / "batch", local / "supplied.json"
            batch.mkdir(parents=True)
            record = synthetic_record()
            with patch.object(cli.files, "ROOT", root):
                for answer in record["answers"][:-1]:
                    (batch / f'{answer["number"]:02}.json').write_bytes(canonical(answer))
                args = ("combine", "--batch", batch, "--out", archive)
                self.assertEqual(command(self, 3, *args)["reason"], "INCOMPLETE_TRIAL")
                self.assertFalse(archive.exists())
                (batch / "40.json").write_bytes(canonical(record["answers"][-1]))
                self.assertEqual(command(self, 3, *args, "--batch", batch)["reason"], "DUPLICATE_EXAMPLE")
                self.assertEqual(command(self, 0, *args)["sha256"], digest(record))
                self.assertEqual(archive.read_bytes(), canonical(record))
                result = command(self, 2, "practice", "--record", archive, digest(record), "--json")
                self.assertFalse(result["reference_record"])
                page = (Path(result["folder"]) / "index.html").read_text(encoding="utf8")
                self.assertIn('"reference":false', page)
                self.assertNotIn("@@DATA@@", page)
                self.assertEqual(result["totals"]["model"]["invalid"], 8)

    def test_offer_interrupted_batch_keeps_first_result_and_blocks_resend(self):
        with TemporaryDirectory() as name:
            root = Path(name).resolve()
            config = {"days_fen": {budget.today(): 50}, "total_fen": 50, "floor_fen": 100,
                      "rates_nano": list(budget.RATES)}
            pin = budget.initialize(config, root)
            start = budget.batch
            folder = root / ".local" / "responses"
            sent = []

            def sender(raw, callback):
                sent.append(raw)
                if len(sent) == 2:
                    raise TimeoutError
                callback("POST_WRITTEN", {})
                callback("HTTP_RESPONSE", {"status": 200})
                return response(1, 1)

            def offline(*args):
                return start(*args, root=root, sender=sender, balance=lambda: 2 * budget.CNY)

            with patch.object(cli.files, "ROOT", root), patch.object(budget, "batch", offline):
                for target, saved, reason in [(folder, 1, "CHECK_INPUT"), (folder.parent / "new", 0, "UNSETTLED_REQUEST")]:
                    report = command(self, 3, "live", "--protocol-sha256", digest(offer_cases.protocol()),
                                     "--first", 1, "--max-requests", 2, "--budget-pin", pin, "--out", target)
                    self.assertEqual((report["saved"], report["reason"]), (saved, reason))
                self.assertEqual(len(sent), 2)
                self.assertEqual([p.name for p in folder.iterdir()], ["01.json"])
