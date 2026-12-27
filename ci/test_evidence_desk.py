"""Byte-level Evidence Desk acceptance, independent of any business application or live SDK."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from ci import evidence_desk_study as study
from community.openjiuwen import evidence as desk, review_evidence as cli
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry.sources import digest as case_digest

encode, digest = desk.encode, desk.digest
A, B, C, D = [digest(raw) for raw in (b"instruction", b"version 8\n", b"other", b"unknown")]


def book(rows, slots):
    raw = encode({"references": rows})
    return desk.Register.load(raw, digest(raw), slots)


def normal():
    return book([["other", "records", [C], [C]], ["job", "app", [A], [A]],
                 ["state", "reader", [B], [B]], ["second", "reader", [B], []]],
                ["job", "state", "second"])


class EvidenceTests(unittest.TestCase):
    def test_check_register_before_parsing_bytes_and_never_guess_target(self):
        with self.assertRaisesRegex(ValueError, "WRONG_REGISTER"):
            desk.Register.load(b"not json", A, ["job"])
        raw = b'{"references":[],"references":[]}'
        with self.assertRaisesRegex(ValueError, "DUPLICATE_KEY"):
            desk.Register.load(raw, digest(raw), ["job"])
        for slots in ([], ["missing"], ["job", "job"]):
            with self.subTest(slots=slots), self.assertRaisesRegex(ValueError, "TARGET"):
                book([["job", "team", [], [A]]], slots)

    def test_unselected_reference_is_still_validated(self):
        good = ["job", "team", [A], []]
        for row in (good, ["other", "team", [], []], ["bad/name", "team", [A], []],
                    ["other", "team", [A, A], []], ["other", "team", [A.upper()], []],
                    ["other", "team", [False], []], ["other", 0, [A], []]):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "REGISTER_ROW_2"):
                book([good, row], ["job"])

    def test_cap_register_and_inventory(self):
        keys = [digest(bytes([i])) for i in range(17)]
        rows = [[f"r{i}", "team", [p], []] for i, p in enumerate(keys)]
        self.assertEqual(len(book(rows[:-1], ["r1"]).locations), 16)
        for sample in (rows, [["r1", "team", keys, []]], [row[:2] + [keys[:5], []] for row in rows[:-1]]):
            with self.assertRaises(ValueError):
                book(sample, ["r1"])
        with self.assertRaisesRegex(ValueError, "FILE_COUNT"):
            cli.inventory([Path("do-not-open")] * 33)

    def test_selecting_one_row_cannot_hide_conflicting_custody(self):
        for other, reason in (("other", "CONFLICT"), ("UNKNOWN", "UNKNOWN")):
            reg = book([["job", "trusted", [A], [A]], ["second", other, [A], [A]]], ["job"])
            result = desk.advance(reg, [])
            self.assertEqual(result["missing"], [{"rows": [1], "sha256": A, "ask": None, "hold": reason}])
            self.assertFalse(result["requests"])
            self.assertFalse(result["writes_authorized"])

    def test_one_request_per_custodian_and_one_copy_per_digest(self):
        result = desk.advance(normal(), [])
        self.assertEqual(len(result["requests"]), 2)
        expected = {"app": [A], "reader": [B]}
        for data in result["requests"].values():
            self.assertEqual(set(data), {"schema", "to", "sha256", "writes_authorized"})
            self.assertFalse(data["writes_authorized"])
            self.assertEqual(data["sha256"], expected.pop(data["to"]))
        self.assertFalse(expected)
        self.assertEqual(next(m["rows"] for m in result["missing"] if m["sha256"] == B), [3, 4])
        self.assertFalse(result["complete"])

    def test_hold_outside_material_without_copying_its_digests(self):
        reg = normal()
        result = desk.advance(reg, [B, C, A, B, D, C])
        positions = [(i["kind"], i["rows"], i["copy_of"]) for i in result["items"]]
        self.assertEqual(positions, [("MATCH", [3, 4], None), ("OTHER_SLOT", [1], None),
                                     ("MATCH", [2], None), ("MATCH", [3, 4], 1),
                                     ("UNLISTED", [], None), ("OTHER_SLOT", [1], 2)])
        for value in cli.contents(result).values():
            for pin in C, D:
                self.assertNotIn(pin.encode(), value)
        self.assertTrue(result["complete"] and result["review"])
        self.assertEqual(result["omitted"], [{"rows": [4], "sha256": B, "on_hand": True}])

    def test_masked_tool_frame_contains_only_selected_references(self):
        reg = normal()
        recorded = []

        def dispatch(case):
            recorded.append(case)
            return desk.ledger.replay(case, tools=desk.TOOLS, query_for=desk.next_query)

        result = desk.evaluate(reg, [C, D, A, B, A], 3, dispatch)
        self.assertEqual(recorded, [{"references": [["r1", "d1", [A], [A]], ["r2", "d2", [B], [B]],
                                                   ["r3", "d2", [B], []]],
                                     "available": [A], "received": [B]}])
        self.assertEqual([step["tool"] for step in result["trace"]],
                         ["rp_evi_request", "rp_evi_changes", "rp_evi_reconcile"])
        with self.assertRaisesRegex(ValueError, "SDK_DISAGREEMENT"):
            desk.evaluate(reg, [A], 1, lambda _: [])

    def test_reject_raw_labels_foreign_digests_and_unrelated_sdk_replies(self):
        bridge = Mock()
        case = normal().query([A], 1)
        for bad in (case | {"path": "private"}, case | {"available": [D]}, case | {"received": [A]},
                    case | {"references": [["user", "team", [A], [B]]]}):
            with self.assertRaises(ValueError):
                native.run_registered(bridge, bad, "evidence_review")
        with self.assertRaisesRegex(ValueError, "OPERATION"):
            native.run_registered(bridge, case, "arbitrary")
        bridge.send.assert_not_called()
        bridge.get.return_value = {"op": "collection_result", "case_sha256": case_digest(case), "trace": []}
        with self.assertRaisesRegex(ValueError, "SDK_CASE"):
            native.run_registered(bridge, case, "evidence_review")
        bridge.send.assert_called_once_with({"op": "evidence_review", "case": case})

    def test_new_references_are_checked_without_being_marked_as_drops(self):
        reg = book([["job", "holder", [A], [B, A]]], ["job"])
        result = desk.advance(reg, [A, B, A])
        self.assertEqual(len(result["trace"]), 2)
        self.assertTrue(result["complete"])
        self.assertFalse(result["omitted"] or result["review"] or result["issuer_verified"])

    def test_tool_calls_and_completeness_are_different_questions(self):
        for fixture, calls, missing, review in (
            (("unchanged", "agreed", "absent", "none"), 1, True, True),
            (("added", "unknown", "absent", "renamed"), 3, False, False),
            (("dropped", "conflict", "other_slot", "correct"), 3, False, True),
        ):
            result = study.check(fixture)
            self.assertEqual(len(result["trace"]), calls)
            self.assertIs(result["measured"]["complete"], not missing)
            self.assertIs(result["measured"]["review"], review)
            self.assertEqual(result["fixed"], result["truth"])


class HandoverTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="实际交接 ")))
        self.job = self.root / "request.bin"
        self.job.write_bytes(b"instruction")
        self.late = self.root / "unrelated name"
        self.late.write_bytes(b"version 8\n")
        self.register = self.root / "register.json"
        self.register.write_bytes(encode({"references": [["job", "app", [A], [A]], ["save", "other", [B], [B]]]}))
        self.scope = ["--register", self.register, "--expect-register-sha256", digest(self.register.read_bytes()),
                      "--slot", "job", "--slot", "save"]

    def args(self, mode, *args):
        return cli.parser(False).parse_args([mode, *map(str, self.scope + list(args))])

    def handover(self):
        result = cli.execute(self.args("inspect", "--file", self.job, "--out", self.root / "inspected"))
        self.assertEqual((result["status"], result["missing"]), ("REVIEW_REQUIRED", 1))
        path = Path(result["folder"])
        return path, ["--folder", path, "--expect-report-sha256", result["report_sha256"], "--file", self.job]

    def test_a_new_name_is_not_a_new_original(self):
        path, prior = self.handover()
        self.assertEqual(json.loads((path / "request-01.json").read_bytes())["sha256"], [B])
        before = {p.name: p.read_bytes() for p in path.iterdir()}
        result = cli.execute(self.args("add", *prior, "--reply", self.late, "--out", self.root / "next"))
        self.assertTrue(result["complete"])
        self.assertEqual(result["status"], "CHECKED")
        self.assertEqual(result["previous_sha256"], prior[3])
        self.assertEqual(before, {p.name: p.read_bytes() for p in path.iterdir()})
        new = self.root / "different.json"
        self.late.rename(new)
        checked = cli.execute(self.args("verify", "--folder", result["folder"], "--expect-report-sha256",
                                        result["report_sha256"], "--file", self.job, "--file", new))
        self.assertEqual(checked["report_sha256"], result["report_sha256"])
        self.assertFalse(checked["writes_authorized"] or checked["issuer_verified"])

    def test_previous_inventory_is_never_used_as_an_original(self):
        _, prior = self.handover()
        self.job.write_bytes(b"instruction\n")
        out = self.root / "result"
        with self.assertRaisesRegex(ValueError, "INVENTORY_CHANGED"):
            cli.execute(self.args("add", *prior, "--reply", self.late, "--out", out))
        self.job.unlink()
        with self.assertRaisesRegex(ValueError, "CHECK_FILE_1"):
            cli.execute(self.args("add", *prior, "--reply", self.late, "--out", out))
        self.assertFalse(out.exists())

    def test_keep_prior_output_on_wrong_pin_target_or_overlapping_destination(self):
        folder, prior = self.handover()
        with self.assertRaisesRegex(ValueError, "WRONG_REPORT"):
            cli.execute(self.args("verify", *prior[:3], A, *prior[4:]))
        with self.assertRaisesRegex(ValueError, "INSIDE_PRIOR"):
            cli.execute(self.args("add", *prior, "--reply", self.late, "--out", folder / "nested"))
        with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
            cli.execute(self.args("inspect", "--out", folder))
        self.scope = self.scope[:-2]
        with self.assertRaisesRegex(ValueError, "TARGET_CHANGED"):
            cli.execute(self.args("verify", *prior))

    def test_rehashing_an_edited_result_or_batch_does_not_repair_it(self):
        folder, prior = self.handover()
        source = folder / "report.json"
        report = json.loads(source.read_bytes())
        for edit in ({"complete": True}, {"writes_authorized": True}, {"rounds": [{"through": True}]},
                     {"trace": []}, {"previous_sha256": D}, {"requests": {}}, {"review": False}):
            raw = encode(report | edit)
            source.write_bytes(raw)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                cli.execute(self.args("verify", *prior[:3], digest(raw), *prior[4:]))

    def test_check_page_and_every_request_before_resuming(self):
        folder, prior = self.handover()
        original = {p: p.read_bytes() for p in folder.iterdir()}
        for name in ("request-01.json", "index.html", "added.json"):
            target = folder / name
            target.write_bytes(b"changed")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "CHANGED_FILE|EXTRA_FILE"):
                cli.execute(self.args("add", *prior, "--reply", self.late, "--out", self.root / "new"))
            if target in original:
                target.write_bytes(original[target])
        target.unlink()
        (folder / "request-01.json").unlink()
        with self.assertRaisesRegex(ValueError, "MISSING_FILE"):
            cli.execute(self.args("verify", *prior))

    def test_first_and_later_file_positions_are_separately_bound(self):
        reg = normal()
        first = desk.advance(reg, [])
        one = desk.advance(reg, [A, A], first)
        two = desk.advance(reg, [A, A, D, B], one)
        self.assertEqual([i["added"] for i in two["rounds"]], [0, 1, 1])
        self.assertEqual(two["previous_sha256"], digest(encode(one)))
        self.assertEqual(desk.rebuild(reg, [A, A, D, B], two), two)
        with self.assertRaisesRegex(ValueError, "INVENTORY_CHANGED"):
            desk.rebuild(reg, [A, D, A, B], two)
        with self.assertRaisesRegex(ValueError, "NO_PENDING_DELIVERY"):
            desk.advance(reg, [A, A, D, B, B], two)

    def test_decline_links_oversize_and_repeated_cli_options(self):
        big = self.root / "oversize"
        with big.open("wb") as f:
            f.truncate(16 * cli.MIB + 1)
        for invalid in (big, self.root):
            with self.assertRaisesRegex(ValueError, "CHECK_FILE_1"):
                cli.inventory([invalid])
        with self.assertRaisesRegex(ValueError, "ARGUMENTS"), redirect_stderr(StringIO()):
            self.args("inspect", "--out", self.root, "--out", self.root / "override")
        with patch.object(sys, "argv", ["check", "inspect", "--file"]), redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(cli.main(), 3)
        with patch.object(cli.stat, "S_ISLNK", return_value=True), self.assertRaisesRegex(ValueError, "LINK"):
            cli.read(self.job)

    def test_cannot_publish_on_an_input_change_during_dispatch(self):
        def agent(_python, _folder, case):
            result = desk.ledger.replay(case, tools=desk.TOOLS, query_for=desk.next_query)
            self.job.write_bytes(b"changed")
            return result

        args = self.args("inspect", "--out", self.root / "new", "--file", self.job)
        args.sdk_python = None
        with self.assertRaisesRegex(ValueError, "INPUT_CHANGED"):
            cli.execute(args, agent)
        self.assertFalse((args.out / "handover").exists())


if __name__ == "__main__":
    unittest.main()
