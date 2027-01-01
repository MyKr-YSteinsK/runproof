"""One substituted decision must never give the full run or its reviewer credit for the result."""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from shutil import copytree
from unittest.mock import patch

from ci.refund_desk_bench_checks import verified
from ci.refund_desk_coach_checks import NONCE, basis, identity, run
from ci.refund_desk_customer_checks import open_for, packet
from ci.refund_desk_diagnosis_checks import diagnose
from ci.refund_desk_recovery_checks import cli, terminal
from ci.refund_desk_regression_checks import exercise, retest
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk_coach as host, refund_desk_intervention as local
from integrations.openjiuwen.inquiry import desk_diagnosis, desk_intervention as study
from integrations.openjiuwen.inquiry import desk_probe, desk_regression, refund_context as context, refund_desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def experiment(inputs):
    sources = [run(inputs)]
    return desk_diagnosis.build(sources), sources, 1, NONCE, *inputs[:4]


def trace(inputs, rule, **options):
    return study.build(*inputs, rule, {}, **options)


def workflow(packet, rule):
    context.validate(packet)
    return context.receipt(packet, context.propose(packet["messages"], rule), "openjiuwen", rule)


def audit_file(folder):
    (folder / "sdk").mkdir()
    (folder / "sdk" / "audit.json").write_bytes(canonical(
        {"blocked_local_ipv6_probes": 1, "blocked_network_or_process_events": [], "provider_requests": 0}))


class StepChecks:
    def test_desk_intervention_identical_answers_can_hide_a_second_retry_after_handback(self):
        args = experiment(basis(self.desk_case()))
        first, a = trace(args, context.MEMORY)
        second, b = trace(args, context.DOUBLE)
        plain = desk_regression.build(*args[:3], second, *args[3:6], {})
        self.assertEqual(plain, {k: v for k, v in b.items() if k != "intervention"})
        self.assertEqual(a["counts"], b["counts"])
        left, right = a["intervention"], b["intervention"]
        self.assertEqual(left["counts"]["outcomes"], {"SUPPORTED": 2})
        self.assertEqual(right["counts"]["outcomes"], {"BLOCKED": 2})
        self.assertEqual(right["counts"]["retry_again"], 2)
        self.assertEqual(right["counts"]["history_changes"], 2)
        self.assertEqual(right["counts"]["session_changes"], 0)
        self.assertEqual([r["slots"] for r in right["rows"]], [[1], [2, 4], [3]])
        delta = []
        for x, y in zip(left["calls"], right["calls"], strict=True):
            self.assertEqual([x[k] for k in ("turn", "kind", "prior")], [y[k] for k in ("turn", "kind", "prior")])
            if x["action"] != y["action"]:
                delta.append((x["kind"], x["action"], y["action"]))
        self.assertEqual(delta, [("RESUMED", "rolled_back", "retry")] * 2)
        for test in (first, second):
            counts = test["programs"][0]["counts"]
            self.assertEqual((counts["supported"], counts["blocked_retries"], counts["supported_after_stop"]), (0, 2, 2))
        self.assertEqual([row["branch"] and row["branch"]["turn"] for row in right["rows"]], [None, 4, 2])
        for row in right["rows"][1:]:
            changed, continued = row["branch"]["steps"]
            self.assertEqual(changed["reply"]["action"], "state")
            self.assertEqual(continued["prompt"]["previous_reply_sha256"], digest(changed["reply"]))
            self.assertEqual(continued["prompt"]["view"]["observations"]["state"]["snapshot"]["transaction"],
                             "rolled_back")
            self.assertEqual(continued["reason"], "RETRY_FORBIDDEN")
        self.assertFalse(b["writes_authorized"] or b["refund_attempts"] or b["provider_requests"])

        example = args[5][1]
        record, source = example.record, example.handoff_sha256
        original = canonical(record)
        first_pass = study.paired(record, source)
        self.assertEqual(first_pass["baseline"]["offer"], 4)
        self.assertTrue(all(lane["branch"] is None for lane in first_pass["lanes"]))
        self.assertTrue(all(call["kind"] != "RESUMED" for lane in first_pass["lanes"] for call in lane["calls"]))
        result = local.preview(record, example.request, source, swap=4)
        duel = strict(result["duel"].encode())
        self.assertEqual(digest(duel), result["sha256"])
        self.assertEqual(duel["baseline"], first_pass["baseline"])
        self.assertEqual(duel["record_sha256"], digest(record))
        self.assertFalse(duel["refund_attempts"] or duel["writes_authorized"] or duel["provider_requests"])
        lanes = duel["lanes"]
        steps = [lane["branch"]["steps"] for lane in lanes]
        self.assertEqual(steps[0][0], steps[1][0])
        self.assertEqual(steps[0][1]["prompt"], steps[1][1]["prompt"])
        self.assertEqual([s[1]["reply"]["action"] for s in steps], ["rolled_back", "retry"])
        for i, lane in enumerate(lanes):
            self.assertEqual(lane["calls"][:-1], first_pass["lanes"][i]["calls"])
            self.assertEqual(lane["calls"][-1]["kind"], "RESUMED")
            self.assertEqual(steps[i][1]["prompt"]["previous_reply_sha256"], digest(steps[i][0]["reply"]))
            self.assertEqual(lane["branch"]["reason"], (left, right)[i]["rows"][1]["branch"]["reason"])
        for invalid in (True, "4", 2, 5):
            with self.assertRaisesRegex(ValueError, "DUEL_TURN"):
                study.paired(record, source, invalid)
        self.assertEqual(canonical(record), original)

    def test_desk_intervention_packets_remove_only_prior_exchanges_then_use_the_replacement(self):
        args = experiment(basis(self.desk_case()))
        packets = []

        def dispatch(packet, rule, number, kind):
            self.assertEqual(number, 1 + len(packets))
            self.assertEqual(set(packet), {"schema", "ticket", "messages"})
            self.assertLess(len(canonical({"packet": packet, "rule": rule, "op": "refund_context"})), 16384)
            reply = workflow(packet, rule)
            packets.append((kind, packet, reply))
            return reply

        candidate, report = trace(args, context.DOUBLE, dispatch=dispatch)
        self.assertEqual(trace(args, context.DOUBLE, saved=report), (candidate, report))
        data = report["intervention"]
        self.assertEqual((data["engine"], data["version"]), ("openjiuwen", "0.1.21"))
        self.assertEqual(len({e[1]["ticket"] for e in packets}), len(packets))
        self.assertEqual(data["counts"]["roles"]["LIVE"], candidate["programs"][0]["counts"]["steps"])
        for row in data["rows"]:
            for p in row["points"]:
                live = packets[p["live"] - 1][1]["messages"]
                single = packets[p["single"] - 1][1]["messages"]
                self.assertFalse(single["history"])
                self.assertEqual(len(live["history"]), p["turn"] - 1)
                self.assertNotEqual(live["current"]["session"], single["current"]["session"])
                self.assertEqual({**live["current"], "session": single["current"]["session"]}, single["current"])
                if live["history"]:
                    current = packets[p["current"] - 1][1]["messages"]
                    self.assertEqual(current, {**live, "history": []})
                else:
                    self.assertIsNone(p["current"])
                    self.assertIsNone(p["history_changed"])
            if row["branch"]:
                changed, resumed = row["branch"]["steps"]
                kind, packet, _ = packets[resumed["call"] - 1]
                self.assertEqual(kind, "RESUMED")
                messages = packet["messages"]
                self.assertEqual(messages["history"][-1], {k: changed[k] for k in ("prompt", "reply")})
                self.assertEqual(messages["current"], resumed["prompt"])
                self.assertNotIn("retry", [h["reply"]["action"] for h in messages["history"]])
        for record, (kind, packet, reply) in zip(data["calls"], packets, strict=True):
            self.assertEqual([record["kind"], record["request_sha256"], record["receipt_sha256"]],
                             [kind, digest(packet), digest(reply)])
        self.assertEqual(data["counts"]["calls"], len(packets))
        self.assertEqual(study.MAX_CALLS, 327)

    def test_desk_intervention_keeps_missing_questions_separate_from_actual_history(self):
        args = experiment(basis(self.desk_case()))
        candidate, report = trace(args, "always-hold")
        info = report["intervention"]
        roles = info["counts"]["roles"]
        self.assertEqual((roles["LIVE"], roles["CURRENT"], roles["SINGLE"], roles["MISSED"]), (3, 0, 3, 2))
        self.assertEqual(roles["SUPPLEMENT"], len(report["supplements"]))
        self.assertGreater(roles["SUPPLEMENT"], 0)
        self.assertTrue(all(c["prior"] == 0 for c in info["calls"]))
        self.assertEqual(roles["RESUMED"], 0)
        self.assertTrue(all(r["branch"] is None for r in info["rows"]))
        self.assertTrue(all(len(r["test"]["steps"]) == 1 for r in candidate["programs"][0]["rows"]))
        self.assertEqual(sum(len(r["supplements"]) for r in info["rows"]), roles["SUPPLEMENT"])
        for rule in ("receipts-first", "by-evidence", "example-empty-retry", context.LATE):
            _, item = trace(args, rule)
            stats = item["intervention"]["counts"]
            self.assertEqual((stats["branches"], stats["roles"]["RESUMED"]), (0, 0))
            self.assertGreater(stats["roles"]["CURRENT"], 0)
        self.assertEqual(item["counts"]["changes"]["LATER_RETRY"], 2)

    def test_desk_intervention_stops_before_an_unrecorded_read(self):
        case = self.desk_case()
        pair = verified(case, refund_desk.begin(case, 6, "both"))
        data = host.bundle.examples(*pair, [], lambda: None, {})
        lab, paper = desk_probe.build(*pair, data.a, data.b, NONCE, examples=True)
        args = experiment((*pair, lab, paper, None))
        _, report = trace(args, context.DOUBLE)
        row, = report["rows"]
        self.assertEqual((row["after"]["status"], row["after"]["reason"]), ("GAP", "NO_RECORDED_READ"))
        entry, = report["intervention"]["rows"]
        self.assertFalse(entry["branch"])
        self.assertEqual(len(entry["points"]), 1)
        item, = pair[1]
        untouched = study.paired(item.record, item.handoff_sha256)
        self.assertIsNone(untouched["baseline"]["offer"])
        self.assertEqual(untouched["baseline"]["reason"], "NO_RECORDED_READ")
        with self.assertRaisesRegex(ValueError, "DUEL_TURN"):
            study.paired(item.record, item.handoff_sha256, 2)

    def test_desk_intervention_rejects_swapped_controls_recomputed_receipts_and_borrowed_followups(self):
        args = experiment(basis(self.desk_case()))
        _, report = trace(args, context.DOUBLE)
        for field in ("role", "order", "turn", "trace", "engine", "count", "history", "source", "choice", "claim"):
            changed = deepcopy(report)
            test = changed["intervention"]
            last = test["rows"][-1]
            first, second = last["branch"]["steps"]
            if field == "role":
                test["calls"][-1]["kind"] = "LIVE"
            elif field == "order":
                test["calls"][:2] = reversed(test["calls"][:2])
            elif field == "turn":
                last["branch"]["turn"] -= 1
            elif field == "trace":
                last["points"][-1]["current"] = last["points"][-1]["single"]
            elif field == "engine":
                test.update(engine="openjiuwen", version=context.VERSIONS["openjiuwen"])
            elif field == "count":
                test["counts"]["roles"]["RESUMED"] = 0
            elif field == "history":
                second["prompt"]["previous_reply_sha256"] = test["calls"][0]["reply_sha256"]
            elif field == "source":
                first["source_step"] = None
            elif field == "choice":
                second["reply"]["action"] = "rolled_back"
                test["calls"][-1].update(action="rolled_back", reply_sha256=digest(second["reply"]))
            else:
                last["branch"].update(status="SUPPORTED", reason="EVIDENCE_MATCHED")
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "INTERVENTION_CHANGED"):
                trace(args, context.DOUBLE, saved=strict(canonical(changed)))
        self.assertEqual(trace(args, context.DOUBLE, saved=report)[1], report)

    def test_desk_intervention_no_fallback_on_a_wrong_sdk_answer_or_version(self):
        args = experiment(basis(self.desk_case()))
        for kind in study.ROLES:
            selected = "always-hold" if kind == "MISSED" else context.MEMORY
            history = []

            def alter(packet, rule, number, role):
                result = workflow(packet, rule)
                history.append(role)
                if role == kind:
                    result["version"] = "0.0.0"
                return result

            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "INTERVENTION_WORKFLOW"):
                trace(args, selected, dispatch=alter)
            self.assertEqual(history.count(kind), 1)
            self.assertEqual(history[-1], kind)

        def stale(packet, rule, number, role):
            receipt = workflow(packet, rule)
            receipt["answer"]["action"] = "hold"
            return receipt

        with self.assertRaisesRegex(ValueError, "INTERVENTION_WORKFLOW"):
            trace(args, context.MEMORY, dispatch=stale)
        with self.assertRaisesRegex(ValueError, "INTERVENTION_REPLAY"):
            trace(args, context.MEMORY, dispatch=stale, saved=trace(args, context.MEMORY)[1])

    def test_desk_intervention_modes_reject_an_old_reviewer_import_or_wrong_python(self):
        local_dir, _, panel = exercise(self)
        dest = local_dir / "unsupported"
        keep = hashes(Path(panel["folder"]))
        fake = local_dir / "python.exe"
        add = ("--out", dest, "--trace-context")
        with patch.object(local.setup, "layout", return_value={"python": fake}), \
                patch.object(local.refund_case.source, "check_sdk", side_effect=AssertionError("started SDK")):
            for args in (["desk-coach", "--new", "--rule", context.MEMORY],
                         retest(panel, 2, "--candidate", *identity(panel)),
                         retest(panel, 2, "--rule", context.MEMORY, "--sdk-python", fake),
                         ["desk-coach", "--check", *identity(panel)]):
                answer = call(self, 3, *args, *add)
                self.assertIn(answer["reason"], ("CHECK_READ_ONLY", "INTERVENTION_MODE"))
            blocked = call(self, 3, *retest(panel, 2, "--rule", context.MEMORY, "--workflow-python", dest, *add))
            self.assertEqual(blocked["reason"], "USE_PINNED_PROJECT_SDK")
        self.assertEqual(hashes(Path(panel["folder"])), keep)
        self.assertFalse(dest.exists())

    def test_desk_intervention_missing_registration_never_starts_a_worker(self):
        board = self.waiting_desk()
        open_for(board)
        loc = board.folder.parent
        base = call(self, 2, "desk-coach", "--entry", *packet(board, "位置"), "--out", loc / "base")
        panel = call(self, 2, *diagnose(base), "--out", loc / "panel")
        fake = loc / "python.exe"
        with patch.object(local.setup, "layout", return_value={"python": fake}), \
                patch.object(local.refund_case.source, "check_sdk", side_effect=AssertionError("started SDK")):
            saved = call(self, 2, *retest(panel, 1, "--rule", context.DOUBLE,
                                          "--workflow-python", fake, "--out", loc / "none"))
        self.assertEqual(saved["sdk_this_command"], {"started": False, "calls": 0, "engine": "openjiuwen"})
        self.assertFalse((loc / "none.workflows").exists())
        self.assertFalse(saved["report"]["intervention"]["calls"])
        self.assertEqual(call(self, 2, *cli(saved["check"]))["report"], saved["report"])

    def test_desk_intervention_keeps_audit_private_and_offline_replay_does_not_run_the_workflow(self):
        loc, _, panel = exercise(self)
        sdk = loc / "python.exe"
        dest = loc / "flow"
        sent = []

        @contextmanager
        def session(python, folder):
            self.assertEqual(python, sdk)
            folder.mkdir()
            test = self

            class Bridge:
                def send(self, frame):
                    test.assertEqual(set(frame), {"packet", "rule", "op"})
                    test.assertEqual(frame["op"], "refund_context")
                    test.assertNotIn(str(loc), str(frame))
                    sent.append(frame)

                def get(self):
                    return workflow(sent[-1]["packet"], sent[-1]["rule"])

            yield Bridge()
            audit_file(folder)

        with patch.object(local.setup, "layout", return_value={"python": sdk}), \
                patch.object(local.refund_case.source, "check_sdk") as check, patch.object(local.native, "session", session):
            r = call(self, 2, *retest(panel, 2, "--rule", context.DOUBLE, "--workflow-python", sdk, "--out", dest))
        check.assert_called_once_with(sdk)
        audit = Path(r["sdk_this_command"]["audit"])
        self.assertEqual(audit, loc / "flow.workflows")
        trace_data = r["report"]["intervention"]
        self.assertEqual(r["sdk_this_command"]["roles"], trace_data["counts"]["roles"])
        self.assertEqual(len(sent), len(trace_data["calls"]))
        self.assertTrue(any(x["kind"] == "RESUMED" for x in trace_data["calls"]))
        self.assertEqual(len(list(audit.glob("call-*.json"))), len(sent))
        self.assertEqual(strict((audit / "calls.json").read_bytes())["report_sha256"], r["report_sha256"])
        copy = copytree(dest, loc / "只带报告")
        self.assertNotIn(str(audit).encode(), (copy / "index.html").read_bytes())
        immutable = hashes(copy), hashes(audit)
        args = ["desk-coach", "--check", copy, r["report_sha256"]]
        with patch.object(local.native, "session", side_effect=AssertionError("called SDK")), \
                patch.object(local.refund_case.source, "check_sdk", side_effect=AssertionError("checked SDK")):
            replay = call(self, 2, *args)
            self.assertIn("No SDK started", terminal(self, *args, "--en", expected=2))
        self.assertEqual(replay["report"], r["report"])
        self.assertIsNone(replay["sdk_this_command"])
        self.assertEqual((hashes(copy), hashes(audit)), immutable)

    def test_desk_intervention_stops_on_input_change_before_worker_exit_and_altered_audit(self):
        loc, _, panel = exercise(self)
        sdk = loc / "python.exe"
        source = Path(panel["folder"]) / "report.json"
        original = source.read_bytes()
        sent = []

        real = local.replace

        def change_after_worker(data, **kwargs):
            if fault == "boundary":
                boundary = loc / (dest.name + ".workflows") / "sdk" / "audit.json"
                boundary.write_bytes(b"{}")
            return real(data, **kwargs)

        @contextmanager
        def damaged(_, folder):
            folder.mkdir()

            class Bridge:
                def send(self, frame):
                    sent.append(frame)

                def get(self):
                    if fault == "source":
                        source.write_bytes(b"changed")
                    return workflow(sent[-1]["packet"], sent[-1]["rule"])

            yield Bridge()
            if fault == "exit":
                raise ValueError("SDK_EXIT")
            audit_file(folder)
            if fault == "audit":
                (folder / "call-001.json").write_bytes(b"changed")
            elif fault == "extra":
                (folder / "call-999.json").write_bytes(b"extra")

        with patch.object(local.setup, "layout", return_value={"python": sdk}), \
                patch.object(local.refund_case.source, "check_sdk"), patch.object(local.native, "session", damaged):
            for fault in ("source", "exit", "audit", "extra", "boundary"):
                sent.clear()
                dest = loc / ("test-" + fault)
                with patch.object(local, "replace", side_effect=change_after_worker):
                    r = call(self, 3, *retest(panel, 1, "--rule", context.DOUBLE, "--workflow-python", sdk,
                                              "--out", dest))
                if fault == "source":
                    self.assertEqual(len(sent), 1)
                    source.write_bytes(original)
                else:
                    self.assertEqual(r["reason"], "SDK_EXIT" if fault == "exit" else "INTERVENTION_AUDIT_CHANGED")
                self.assertFalse(dest.exists())

    def test_desk_intervention_rechecks_the_complete_package_and_distinguishes_ordinary_reports(self):
        loc, _, panel = exercise(self)
        standard = call(self, 2, *retest(panel, 1, "--rule", context.MEMORY, "--out", loc / "standard"))
        self.assertNotIn("intervention", standard["report"])
        self.assertFalse((loc / "standard" / "comparison.html").exists())
        folder = loc / "test"
        measured = call(self, 2, *retest(panel, 1, "--rule", context.DOUBLE, "--trace-context", "--out", folder))
        check = cli(measured["check"])
        self.assertIn("再次提议重发", terminal(self, *check, expected=2))
        for name in ("comparison.html", "index.html", "candidate.json"):
            path = folder / name
            raw = path.read_bytes()
            path.write_bytes(raw + b"x")
            self.assertEqual(call(self, 3, *check)["status"], "COACH_STOPPED")
            path.write_bytes(raw)
        report = measured["report"]
        altered = deepcopy(report)
        altered["intervention"]["rows"][0]["branch"]["status"] = "SUPPORTED"
        (folder / "report.json").write_bytes(canonical(altered))
        self.assertEqual(call(self, 3, "desk-coach", "--check", folder, digest(altered))["reason"],
                         "INTERVENTION_CHANGED")
        (folder / "report.json").write_bytes(canonical(report))
        self.assertEqual(call(self, 2, *check)["report"], report)
        self.assertEqual(call(self, 2, *cli(standard["check"]))["report"], standard["report"])
