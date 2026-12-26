"""Check both plugin entry points with native dispatch kept out of the CI interpreter."""
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from community.openjiuwen import refund_ledger as ledger, review_refunds as cli
from demo import refund_ledger as console
from integrations.openjiuwen import refund_ledger as agent


def case(raw):
    return ledger.load_case(raw, ledger.digest(raw["register"]))


def edit_file(raw, slot, change):
    doc = ledger.plugins.decode(raw[slot])
    change(doc)
    raw[slot] = ledger.encode(doc)
    if slot != "register":
        register = ledger.plugins.decode(raw["register"])
        register[slot]["sha256"] = ledger.digest(raw[slot])
        raw["register"] = ledger.encode(register)


def checked(raw):
    prepared = case(raw)
    return ledger.make_report(raw, prepared, ledger.replay(prepared))


class LedgerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="Refund ledger ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_one_cent_over_the_cap_when_every_request_matches(self):
        exact = checked(ledger.example(5000, "same"))["assessment"]
        over = checked(ledger.example(4999, "same"))["assessment"]
        self.assertFalse(exact["review"])
        self.assertEqual(over["unresolved"], ["limits"])
        self.assertEqual(over["totals"][0]["excess_minor"], 1)
        for row in (exact, over):
            self.assertEqual(row["repeat_notifications"], 1)
            self.assertEqual(row["totals"][0]["observed_minor"], 5000)
            self.assertEqual(row["positions"]["current"], [[1, 2], [3]])
            self.assertEqual(row["match_exceptions"], [])
            self.assertIs(row["writes_authorized"], False)

    def test_only_history_finds_a_changed_amount_and_preserves_original_row_numbers(self):
        report = checked(ledger.example(5000, "changed"))
        self.assertEqual([x["tool"] for x in report["trace"]],
                         ["rp_evi_request", "rp_settle_match", "rp_settle_limits", "rp_settle_revisions"])
        self.assertEqual(report["assessment"]["unresolved"], ["revisions"])
        self.assertEqual(report["assessment"]["history"]["changed"],
                         [{"previous_rows": [2], "current_rows": [3], "fields": ["minor"]}])

    def test_reordered_rows_and_exact_duplicates_do_not_create_a_revision(self):
        raw = ledger.example(5000, "same")
        edit_file(raw, "previous", lambda d: d.update(receipts=[d["receipts"][1], *reversed(d["receipts"])]))
        result = checked(raw)["assessment"]
        self.assertEqual(result["positions"]["previous"], [[1, 2], [3]])
        self.assertFalse(result["review"])

    def test_different_order_with_same_amount_and_added_and_removed_rows(self):
        raw = ledger.example(5000, "same")

        def original(d):
            d["receipts"][1][2] = "OTHER"
            d["receipts"][0][0] = "OLD"
            d["receipts"].append(d["receipts"][1])

        edit_file(raw, "previous", original)
        report = checked(raw)
        self.assertEqual(report["assessment"]["history"], {
            "added": [[1, 2]], "removed": [[1]],
            "changed": [{"previous_rows": [2, 3], "current_rows": [3], "fields": ["order"]}]})
        page = cli.render(case(raw), report).decode()
        self.assertIn("OTHER", page)
        self.assertIn("上次第 2, 3 行", page)

    def test_conflicting_id_does_not_choose_a_copy_or_invent_a_total(self):
        report = checked(ledger.example(5000, "conflict"))
        a = report["assessment"]
        self.assertEqual(a["history_block"], "CURRENT_ID_CONFLICT")
        self.assertEqual(a["conflicts"]["current"], [[1, 2]])
        self.assertIsNone(a["totals"][0]["observed_minor"])
        self.assertIsNone(a["totals"][0]["excess_minor"])
        self.assertIsNone(a["history"])
        self.assertEqual(len(report["trace"]), 3)

    def test_previous_conflict_and_empty_baseline_preserve_separate_limit_failure(self):
        for reason, rows in (("PREVIOUS_ID_CONFLICT", [["X", "A", "O", "EUR", 1], ["X", "A", "O", "EUR", 2]]),
                             ("EMPTY_PREVIOUS_EXPORT", [])):
            raw = ledger.example(4999, "same")
            edit_file(raw, "previous", lambda d: d.update(receipts=rows))
            result = checked(raw)["assessment"]
            self.assertEqual(result["unresolved"], ["limits"])
            self.assertEqual(result["history_block"], reason)
            self.assertTrue(result["review"])

    def test_zero_observed_is_not_evidence_of_rollback(self):
        raw = ledger.example(5000, "same")
        edit_file(raw, "current", lambda d: d.update(receipts=[]))
        result = checked(raw)["assessment"]
        self.assertEqual(result["totals"][0]["observed_minor"], 0)
        self.assertEqual(result["history"]["removed"], [[1], [2]])
        self.assertEqual(result["match_exceptions"][0]["flags"], ["NO_RECEIPT"])
        self.assertTrue(result["review"])

    def test_different_currency_and_unknown_order_suppress_only_unreliable_totals(self):
        raw = ledger.example(5000, "same")
        edit_file(raw, "current", lambda d: d["receipts"].extend(
            [["R3", "Q3", "UNLISTED", "EUR", 100], ["R4", "Q4", "ORDER7", "USD", 500]]))
        report = checked(raw)
        self.assertEqual([t["observed_minor"] for t in report["assessment"]["totals"]], [None, None])
        self.assertEqual([t["flags"] for t in report["assessment"]["totals"]], [["CURRENCY"], ["UNKNOWN_ORDER"]])
        self.assertIn("未登记订单", cli.render(case(raw), report).decode())

    def test_missing_current_stops_before_ledger_tools(self):
        raw = ledger.example(5000, "same")
        del raw["current"]
        report = checked(raw)
        self.assertEqual([e["tool"] for e in report["trace"]], ["rp_evi_request"])
        self.assertEqual(report["assessment"]["missing"], ["current"])
        self.assertIsNone(report["assessment"]["repeat_notifications"])
        self.assertEqual(report["assessment"]["totals"], [])
        self.assertIn("current.json", cli.render(case(raw), report).decode())

    def test_missing_previous_keeps_current_and_rechecks_after_supply(self):
        raw = ledger.example(4999, "missing")
        pin = ledger.digest(raw["register"])
        first, folder, _ = cli.publish(raw, pin, self.root / "first")
        self.assertEqual(first["assessment"]["unresolved"], ["request", "limits"])
        self.assertEqual(first["assessment"]["missing"], ["previous"])
        self.assertEqual(first["trace"][0]["result"]["requests"][0]["ask"], "finance")
        at_start = {p.name: p.read_bytes() for p in folder.iterdir()}
        file = self.root / "renamed-export"
        file.write_bytes(ledger.example(4999, "same")["previous"])
        with self.assertRaisesRegex(ValueError, "UNREQUESTED_ORIGINAL"):
            cli.add_original(raw, file)
        file.write_bytes(ledger.example(4999, "changed")["previous"])
        second, _, _ = cli.publish(cli.add_original(raw, file), pin, self.root / "second")
        self.assertEqual(second["assessment"]["unresolved"], ["limits", "revisions"])
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, at_start)

    def test_wrong_register_stops_before_tools_or_destination(self):
        with patch.object(ledger, "replay") as check:
            with self.assertRaisesRegex(ValueError, "WRONG_REGISTER"):
                cli.publish(ledger.example(5000, "same"), "a"*64, self.root / "absent")
            check.assert_not_called()
            self.assertFalse((self.root / "absent").exists())

    def test_maximum_tables_fit_worker_in_both_directions_and_extra_row_is_refused(self):
        raw = ledger.example(5000, "same")
        orders = [[f"O{i:023}", "CNY", 10**12] for i in range(16)]
        requests = [[f"Q{i:023}", *row] for i, row in enumerate(orders)]
        old = [[f"R{i:023}", *row] for i, row in enumerate(requests)]
        wrong = [[r[0], f"X{i:023}", f"Y{i:023}", "USD", 1] for i, r in enumerate(old)]
        edit_file(raw, "register", lambda d: d.update(orders=orders, requests=requests))
        edit_file(raw, "previous", lambda d: d.update(receipts=old))
        edit_file(raw, "current", lambda d: d.update(receipts=wrong))
        prepared = case(raw)
        report = checked(raw)
        self.assertEqual(report["assessment"]["unresolved"], ["match", "limits", "revisions"])
        self.assertEqual(len(report["assessment"]["match_exceptions"]), 32)
        self.assertEqual(len(report["assessment"]["totals"]), 32)
        self.assertEqual(len(report["assessment"]["history"]["changed"]), 16)
        reply = {"op": "refund_result", "case_sha256": agent.digest(prepared), "trace": report["trace"]}
        channel = Mock()
        channel.get.return_value = reply
        self.assertEqual(agent.run_session(channel, prepared), report["trace"])
        for frame in (channel.send.call_args.args[0], reply):
            self.assertLess(len(agent.canonical(frame)), 16384)
        edit_file(raw, "current", lambda d: d["receipts"].append(wrong[-1]))
        with self.assertRaisesRegex(ValueError, "ROWS"):
            case(raw)

    def test_rehashed_export_requires_exact_ledger_window_and_revision(self):
        for key, value, reason in (("window", "NEXT", "SCOPE"), ("ledger", "STORE-B", "SCOPE"),
                                   ("revision", 1, "REVISION"), ("revision", 2.0, "REVISION")):
            raw = ledger.example(5000, "same")
            edit_file(raw, "current", lambda d: d.update({key: value}))
            with self.assertRaisesRegex(ValueError, "EXPORT_" + reason):
                case(raw)

    def test_reference_ambiguity_and_hostile_input_are_invalid(self):
        for amount in (True, 1.5, -1, 0, 10**12 + 1):
            with self.assertRaisesRegex(ValueError, "MINOR_UNITS"):
                case(ledger.example(amount, "same"))
        for change in (lambda d: d.update(window="<script>"), lambda d: d["requests"].append(d["requests"][0]),
                       lambda d: d["previous"].update(revision=2), lambda d: d["orders"].clear(),
                       lambda d: d.update(extra=True)):
            raw = ledger.example(5000, "same")
            edit_file(raw, "register", change)
            with self.assertRaises(ValueError):
                case(raw)
        raw = ledger.example(5000, "same")
        raw["register"] = b'{"window":"OTHER",' + raw["register"][1:]
        with self.assertRaisesRegex(ValueError, "DUPLICATE_KEY"):
            case(raw)

    def test_changing_even_whitespace_on_a_registered_original_is_detected(self):
        raw = ledger.example(5000, "changed")
        raw["previous"] += b" "
        with self.assertRaisesRegex(ValueError, "WRONG_EXPORT"):
            case(raw)

    def test_no_partial_trace_or_unchecked_extra_tool(self):
        raw = ledger.example(5000, "changed")
        trace = checked(raw)["trace"]
        for invalid in (trace[:-1], trace + trace[:1], list(reversed(trace))):
            with self.assertRaises(ValueError):
                ledger.summarize(case(raw), invalid)

    def test_rehashed_forgery_or_changed_page_is_refused(self):
        raw = ledger.example(5000, "changed")
        actual, folder, _ = cli.publish(raw, ledger.digest(raw["register"]), self.root / "evidence")
        path = folder / "report.json"
        for edit in (lambda d: d["assessment"].update(writes_authorized=True, review=False),
                     lambda d: d["trace"].reverse(), lambda d: d["trace"].pop(),
                     lambda d: d["trace"][-1]["result"].update(changed=[]),
                     lambda d: d["assessment"]["totals"][0].update(observed_minor=4999)):
            forged = deepcopy(actual)
            edit(forged)
            path.write_bytes(ledger.encode(forged))
            with self.assertRaisesRegex(ValueError, "REPORT_MISMATCH"):
                cli.verified(folder, ledger.digest(path.read_bytes()))
        path.write_bytes(ledger.encode(actual))
        (folder / "index.html").write_bytes(b"<p>all clear</p>")
        with self.assertRaisesRegex(ValueError, "PAGE_MISMATCH"):
            cli.verified(folder, ledger.digest(path.read_bytes()))

    def test_changed_native_call_or_argument_never_publishes(self):
        raw = ledger.example(5000, "same")
        for i, key in enumerate(("tool", "payload_sha256", "result")):
            result = deepcopy(checked(raw)["trace"])
            result[0][key] = "unexpected"
            out = self.root / str(i)
            with self.assertRaisesRegex(ValueError, "NATIVE_REPLAY_MISMATCH"):
                cli.publish(raw, ledger.digest(raw["register"]), out, agent=lambda *_: result)
            self.assertFalse((out / "proof").exists())

    def test_binding_to_worker_case_and_offline_lock(self):
        channel = Mock()
        channel.get.return_value = {"op": "refund_result", "case_sha256": "0"*64, "trace": []}
        with self.assertRaisesRegex(ValueError, "SDK_CASE"):
            agent.run_session(channel, case(ledger.example(5000, "changed")))
        with patch.object(agent.sdk, "_locked", return_value={"lock_sha256": "0"*64}), patch.object(agent, "worker") as create:
            with self.assertRaisesRegex(ValueError, "SDK_LOCK"):
                agent.run(Path("python"), self.root, {})
            create.assert_not_called()

    def test_repeated_arguments_and_invalid_caps_never_look_like_review(self):
        for args in (["--cap-minor", "5000"], ["--scenario", "changed"], ["--out", str(self.root / "wrong")]):
            result = self.launch(3, "example", "--out", self.root / "new", "--scenario", "same", "--cap-minor", "5000", *args)
            self.assertIn(b"Repeated argument", result.stderr)
        self.assertFalse((self.root / "new").exists())
        self.assertFalse((self.root / "wrong").exists())

    def launch(self, code, *args, host=None):
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", host or Path(cli.__file__), *args],
                                cwd=self.root, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return result

    def test_portable_inspection_and_verification_need_only_seven_files(self):
        portable = self.root / "独立 receiver"
        (portable / "packages").mkdir(parents=True)
        for name in ("review_refunds.py", "joint_check.py", "refund_ledger.py", "refund_view.py", "refund_view.html"):
            shutil.copyfile(ledger.ROOT / name, portable / name)
        for slug in ledger.plugins.HOSTS.values():
            name = f"runproof-{slug}.zip"
            shutil.copyfile(ledger.ROOT / "packages" / name, portable / "packages" / name)
        source = self.root / "input"
        source.mkdir()
        raw = ledger.example(5000, "changed")
        for name, data in raw.items():
            (source / (name + ".json")).write_bytes(data)
        host = portable / "review_refunds.py"
        inspect = ("inspect", "--source", source, "--expect-register-sha256", ledger.digest(raw["register"]))
        out = self.root / "received"
        result = ledger.plugins.decode(self.launch(2, *inspect, "--out", out, host=host).stdout)
        self.assertEqual(result["unresolved"], ["revisions"])
        self.launch(3, *inspect, "--out", out, host=host)
        self.launch(3, *inspect, "--out", source / "inner", host=host)
        self.assertFalse((source / "inner").exists())
        verify = ("verify", "--folder", result["folder"], "--expect-report-sha256", result["report_sha256"])
        self.launch(2, *verify, host=host)
        self.launch(3, *verify, "--expect-report-sha256", result["report_sha256"], host=host)
        for package in (portable / "packages").iterdir():
            before = package.read_bytes()
            package.write_bytes(before + b"x")
            answer = ledger.plugins.decode(self.launch(3, *verify, host=host).stdout)
            self.assertEqual(answer["reason"], "UNRECOGNIZED_PACKAGE")
            package.write_bytes(before)

    def test_two_missing_exports_can_arrive_out_of_order_without_overwriting_any_turn(self):
        raw = ledger.example(5000, "same")
        source = self.root / "source"
        source.mkdir()
        (source / "register.json").write_bytes(raw["register"])

        def run(code, *args):
            return ledger.plugins.decode(self.launch(code, *args).stdout)

        first = run(2, "inspect", "--source", source, "--expect-register-sha256", ledger.digest(raw["register"]),
                    "--out", self.root / "empty")
        self.assertEqual(first["missing"], ["current", "previous"])
        self.assertEqual(first["calls"], ["rp_evi_request"])
        previous = first
        for slot, code in (("previous", 2), ("current", 0)):
            supplied = self.root / ("renamed-" + slot)
            supplied.write_bytes(raw[slot])
            result = run(code, "supplement", "--folder", previous["folder"], "--original", supplied,
                         "--out", self.root / slot, "--expect-report-sha256", previous["report_sha256"])
            self.assertEqual(result["prior_report_sha256"], previous["report_sha256"])
            saved = run(2, "verify", "--folder", previous["folder"],
                        "--expect-report-sha256", previous["report_sha256"])
            self.assertEqual(saved["missing"], previous["missing"])
            self.assertEqual(result["missing"], ["current"] if slot == "previous" else [])
            self.assertEqual(len(result["calls"]), 1 if slot == "previous" else 4)
            previous = result
        self.assertEqual(previous["report_sha256"], ledger.digest(ledger.encode(checked(raw))))
        self.assertFalse(previous["writes_authorized"])

    def test_interactive_rejects_unknown_commands_and_supply_of_the_wrong_turn(self):
        for label in ("same -1", "retry 5000", "same 0", "same 1000000000001", "supply 2", "supply 1", "same 1 x"):
            self.assertIsNone(console.command(label, [{}], self.root))
        self.assertIsNone(console.command("same 5000", [{}] * console.MAX_TURNS, self.root))
        self.assertEqual(console.command("same 1", [], self.root).cap_minor, 1)
        original = {"folder": "here", "report_sha256": "a"*64, "example_original": "there"}
        args = console.command("supply 1", [original, {}], self.root)
        self.assertEqual(args.expect_report_sha256, original["report_sha256"])
        self.assertEqual(args.out.name, "turn-03")


if __name__ == "__main__":
    unittest.main()
