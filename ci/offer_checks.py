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
