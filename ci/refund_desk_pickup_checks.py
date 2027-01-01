"""Run the one-file decision on the existing, verified six-request fixture."""
from copy import deepcopy
from itertools import permutations
from pathlib import Path
from shutil import copytree
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ci.refund_desk_customer_checks import open_for
from ci.refund_desk_rescue_checks import cut, sequence, single
from ci.refund_desk_shift_checks import batch
from ci.refund_transfer_checks import hashes
from ci.refund_walk_checks import call
from demo import refund_desk_archive as archive, refund_desk_pickup as host
from integrations.openjiuwen.inquiry import desk_arrival, desk_pickup as pickup, desk_shift as shift, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def candidates(case):
    two = desk.begin(case, 4, "none")
    prior = desk.begin(case, 5, "ticket")
    return two, prior, desk.begin(case, 6, "both"), desk.deliver(case, prior, 4), two


def choose(case, *docs, explicit=None, channel=None):
    inputs = batch(case, *docs)
    before = shift.build(inputs)
    return pickup.choices(before, inputs.items, explicit, channel)


def load(path):
    return strict(path.read_bytes())


def run(test, *args, code=2):
    return call(test, code, "desk-shift", *args)


class DeskPickupChecks:
    def test_desk_pickup_masks_the_order_and_never_counts_wrong_files_or_copies_as_matches(self):
        case = self.desk_case()
        docs = candidates(case)
        expected = {"input": {"one": 1, "two": 1}, "name": "rp_desk_prioritize", "proposal": "LAST_FILE"}
        bridge = Mock()
        bridge.get.return_value = expected
        for order in permutations(docs[:4]):
            choice = choose(case, *order, docs[0], channel=bridge)
            self.assertEqual(choice["priority"], expected)
            self.assertEqual(choice["suggested"], order.index(docs[3]) + 1)
            self.assertEqual(choice["selected"]["record_sha256"], digest(docs[3]))
            self.assertEqual([o["reason"] for o in choice["options"]], ["ELIGIBLE", "ELIGIBLE", "STATE"])
            bridge.send.assert_called_once_with({"op": "refund_priority", "counts": expected["input"]})
            bridge.reset_mock()
        for override in (0, -1, True, 2, 3, 6):
            with self.assertRaisesRegex(ValueError, "SELECT_OPEN_FILE"):
                choose(case, *docs, explicit=override)
        self.assertEqual(choose(case, *docs, explicit=5)["selected"]["record_sha256"], digest(docs[0]))
        bridge.get.return_value = {**expected, "slot": 5}
        with self.assertRaisesRegex(ValueError, "SDK_PRIORITY_CHANGED"):
            choose(case, *docs, channel=bridge)

    def test_desk_pickup_declines_and_bad_reads_block_other_openings_even_with_one_gap(self):
        case = self.desk_case()
        two, old, _, question, _ = candidates(case)
        other = desk.begin(case, 5, "events")
        for completed, reason in (
            (desk.deliver(case, old, "declined"), "DECLINED"),
            (desk.deliver(case, old, "unavailable"), "UNAVAILABLE"),
            (desk.deliver(case, question, 5), "TRACE"),
            (desk.deliver(case, question, 4), "MISSING"),
            (other, "MULTIPLE_PATHS"),
        ):
            choice = choose(case, question, completed, two)
            self.assertEqual(choice["priority"]["proposal"], "PARTIAL_ONLY")
            self.assertIsNone(choice["selected"])
            self.assertIn(reason, [r["reason"] for r in choice["options"]])
            with self.assertRaisesRegex(ValueError, "SELECT_OPEN_FILE"):
                choose(case, question, completed, two, explicit=1)
        unknown = desk.begin(case, 6, "ticket")
        failed = desk.begin(case, 6, "both")
        self.assertIsNone(choose(case, unknown, failed)["selected"])
        refusal = desk.deliver(case, desk.begin(case, 5, "ticket"), "declined")
        self.assertIsNone(choose(case, question, refusal)["selected"])

    def test_desk_pickup_tie_requires_operator_and_matching_original_can_still_leave_a_hold(self):
        board = self.desk_board()
        open_for(board)
        case = board.case
        ready, waiting = (desk.begin(case, n, "ticket") for n in (5, 6))
        data = batch(case, board.doc, ready, waiting, waiting)
        before = shift.build(data)
        tied = pickup.choices(before, data.items)
        self.assertEqual(tied["priority"]["proposal"], "TIE")
        self.assertIsNone(tied["selected"])
        self.assertEqual(tied["options"][-1]["reason"], "LOCATE")
        with self.assertRaisesRegex(ValueError, "SELECT_OPEN_FILE"):
            pickup.choices(before, data.items, 1)
        explicit = pickup.choices(before, data.items, 3)
        delivered = desk.deliver(case, waiting, 6)
        report = pickup.report(before, data.items, explicit, {"record": delivered})
        self.assertEqual((report["unresolved"], report["follow_requests"]), (2, 2))
        after = report["after"]
        self.assertEqual((after["merchant"], after["reads"]), ("UNKNOWN", ["state"]))
        self.assertEqual([e["outcome"] for e in after["steps"]], ["state_unavailable", "hold"])
        self.assertEqual(after["tasks"][0]["owner"], "ledger")
        with self.assertRaisesRegex(ValueError, "PICKUP_PREFIX"):
            pickup.report(before, data.items, explicit, {"record": desk.deliver(case, ready, 5)})

    def test_desk_pickup_keeps_unanswered_question_and_does_not_dispatch_a_missing_record(self):
        case = self.desk_case()
        doc = candidates(case)[3]
        inputs = single(case, doc)
        stop = cut(inputs, sequence(doc), 0)
        before = shift.build(inputs, stop)
        frozen = canonical(before)
        choice = pickup.choices(before, inputs.items)
        self.assertEqual(choice["suggested"], 1)
        prior = desk.deliver(case, doc, 5)
        report = pickup.report(before, inputs.items, choice, {"record": prior})
        self.assertEqual(frozen, canonical(before))
        self.assertEqual(before["interrupted"]["answered"], 0)
        self.assertEqual(before["rows"][0]["route"]["status"], "GAP")
        self.assertEqual(report["before_sha256"], digest(before))
        self.assertEqual(report["after"]["merchant"], "rolled_back")
        self.assertEqual(report["after"]["state"], "TRACE")
        self.assertEqual(report["after"]["tasks"][0]["corrected_at"], 2)

    def test_desk_pickup_separates_voluntary_continuation_from_an_independent_ledger_finding(self):
        case = self.desk_case()
        _, start, _, question, _ = candidates(case)
        declined = desk.deliver(case, start, "declined")
        inputs = batch(case, question, declined)
        origin = SimpleNamespace(inputs=inputs, report=shift.build(inputs))
        frozen = digest(origin.report)
        for new, relation in ((desk.deliver(case, question, 5), "CONTINUATION"),
                              (desk.begin(case, 5, "both"), "SEPARATE"), (question, "COPY")):
            source = batch(case, question, declined, new)
            expected = shift.build(source)
            report = desk_arrival.reconcile(origin, source.items[-1])
            result = report["arrival"]
            self.assertEqual(result["relation"], relation)
            self.assertEqual(result["queue"], expected["queue"])
            self.assertEqual(result["differences"], expected["differences"])
            self.assertEqual(result["answered_slots"], [1] if relation == "CONTINUATION" else [])
            self.assertEqual(result["merchant_changed"], relation != "COPY")
            codes = {t["code"] for t in result["queue"][0]["tasks"]}
            self.assertTrue({"DECLINED", "DIFFERENCE", "MISMATCH"} <= codes)
            self.assertEqual("WAITING" in codes, relation != "CONTINUATION")
            self.assertIsNone(report["choice"]["selected"])
            self.assertEqual(digest(origin.report), frozen)
        with self.assertRaisesRegex(ValueError, "ARRIVAL_OTHER_REQUEST"):
            desk_arrival.reconcile(origin, batch(case, desk.begin(case, 4, "both")).items[0])
        full = batch(case, *([question, declined] * 6))
        origin = SimpleNamespace(inputs=full, report=shift.build(full))
        arrival = batch(case, desk.deliver(case, question, 5)).items[0]
        compared = desk_arrival.reconcile(origin, arrival)["arrival"]
        self.assertEqual(compared["slot"], 13)
        self.assertEqual(compared["answered_slots"], [1, 3, 5, 7, 9, 11])
        self.assertEqual(compared["support_steps"], [5])

    def test_desk_pickup_opens_one_registered_original_and_compares_another_choice_on_the_same_inputs(self):
        board = self.waiting_desk()
        root = board.folder.parent
        preview = run(self, "--example-case", *board.pair, "--out", root / "preview")
        before = root / "preview/before"
        baseline = hashes(before)
        flags = ("--next", before, preview["report"]["before_sha256"])
        self.assertIsNone(preview["holder_this_command"])
        self.assertIsNone(preview["report"]["after"])
        archive_dir = root / "private"
        deposit = archive.deposit(board.case, archive_dir)
        grant = ("--archive", archive_dir, deposit.pin)
        original = hashes(archive_dir)
        opened = []
        read = host.files.read

        def counted(path, *args):
            if Path(path).is_relative_to(archive_dir) and Path(path).name == "export.json":
                opened.append(path)
            return read(path, *args)

        with patch.object(host.files, "read", side_effect=counted):
            stale = run(self, *flags, *grant, "--select", "2", code=3)
            self.assertEqual(stale["reason"], "SELECT_OPEN_FILE")
            self.assertFalse(opened)
            for slot, expected in ((4, ["state", "receipts"]), (1, [])):
                pick = () if slot == 4 else ("--select", "1")
                dest = root / f"slot-{slot}"
                saved = run(self, *flags, *grant, *pick, "--out", dest)
                self.assertEqual(len(opened), 1)
                found = opened.pop()
                new = saved["report"]["after"]
                self.assertEqual(new["reads"], expected)
                self.assertEqual(new["delivery"]["contact"]["file"], original[found.relative_to(archive_dir)])
                self.assertEqual(saved["report"]["choice"]["selected"]["slot"], slot)
                self.assertEqual(saved["report"]["unresolved"], 2 if slot == 4 else 3)
                self.assertEqual(saved["report"]["follow_requests"], 3)
                self.assertEqual(saved["holder_this_command"]["collection"]["reads"], 1)
                self.assertEqual(saved["holder_this_command"]["archive"]["setup_reads"], 0)
                self.assertEqual(set(p.name for p in dest.iterdir()), {"report.json", "after.json", "index.html", "before"})
                self.assertEqual(hashes(dest / "before"), baseline)
                self.assertEqual(hashes(before), baseline)
                self.assertEqual(hashes(archive_dir), original)
            self.assertEqual(new["next_holder"], "operator")
            self.assertEqual(new["missing"], ["events"])

    def test_desk_pickup_changed_grant_or_wrong_bytes_never_trigger_another_candidate(self):
        board = self.waiting_desk()
        root = board.folder.parent
        preview = run(self, "--example-case", *board.pair, "--out", root / "start")
        deposit = archive.deposit(board.case, root / "holder")
        manifest = deposit.root / "private.json"
        data = load(manifest)
        rows = data["holders"]["operator"]["index"]["entries"]
        key = preview["report"]["choice"]["options"][1]["question"]["expected"]
        box, = [name for name, pin in rows if pin == key]
        flags = ("--next", root / "start/before", preview["report"]["before_sha256"], "--archive", deposit.root)
        for reason, count in [("OUTSIDE_GRANT", 0), ("MULTIPLE_COPIES", 0), ("WRONG_FILE", 1)]:
            revised = deepcopy(data)
            holder = revised["holders"]["operator"]
            if reason == "OUTSIDE_GRANT":
                holder["allowed"].remove(box)
            elif reason == "MULTIPLE_COPIES":
                other = next(row for row in holder["index"]["entries"] if row[0] != box)
                other[1] = key
            else:
                (deposit.root / "operator" / box / "export.json").write_bytes(b"not the expected original")
            manifest.write_bytes(canonical(revised))
            result = run(self, *flags, digest(revised), "--out", root / reason)
            log = result["holder_this_command"]["collection"]
            self.assertEqual((log["reason"], log["attempts"], log["reads"]), (reason, count, count))
            self.assertEqual(result["report"], preview["report"])
            self.assertFalse((root / reason / "after.json").exists())

    def test_desk_pickup_changed_holder_log_after_save_keeps_only_read_only_recovery(self):
        board = self.waiting_desk()
        target = board.folder.parent / "lost-response"
        log = target.with_name(target.name + ".holder")
        check = host._check_log
        seen = []

        def changed(folder, access):
            seen.append(access["collection"]["reads"])
            if len(seen) == 2:
                self.assertEqual(folder, log)
                (log / "collection.json").write_bytes(b"{}")
            check(folder, access)

        with patch.object(host, "_check_log", side_effect=changed):
            stopped = run(self, "--example-case", *board.pair, "--sample-archive", "--out", target, code=3)
        self.assertEqual(seen, [1, 1])
        self.assertEqual(stopped["reason"], "HOLDER_LOG_CHANGED")
        self.assertEqual(stopped["next"], "CHECK_HOLDER_BEFORE_RETRY")
        self.assertEqual(stopped["holder"], str(log))
        self.assertNotIn("recovery", stopped)
        self.assertIn("desk-shift --check ", stopped["inspect"])
        self.assertNotIn("--sample-archive", stopped["inspect"])
        self.assertIn("--holder-files", stopped["holder_files"])
        self.assertIn("--holder-log", stopped["holder_check"])
        self.assertNotIn("--sample-archive", stopped["holder_check"])
        pin = load(log / "result.json")["report_sha256"]
        self.assertIn(pin, stopped["inspect"])
        with patch.object(archive.Archive, "take", side_effect=AssertionError("second pickup")):
            result = run(self, "--check", target, pin)
        self.assertFalse(result["report"]["holder_access_verified"])
        self.assertEqual(result["report"]["after"]["merchant"], "rolled_back")

    def test_desk_pickup_reconstructs_without_archive_and_rejects_resealed_edits(self):
        board = self.waiting_desk()
        root = board.folder.parent
        sample = run(self, "--example-case", *board.pair, "--sample-archive", "--out", root / "pickup")
        folder = copytree(root / "pickup", root / "交接 copy")
        saved = sample["report"]
        self.assertEqual(sample["holder_this_command"]["archive"]["setup_reads"], 12)
        self.assertEqual(sample["provider_requests"] + sample["new_refund_attempts"], 0)
        self.assertEqual(saved["choice"]["suggested"], 4)
        self.assertFalse(saved["holder_access_verified"] or saved["customer_settlement_verified"])
        with (patch.object(archive.Archive, "take", side_effect=AssertionError("archive reopened")),
              patch.object(host.native, "session", side_effect=AssertionError("worker restarted"))):
            checked = run(self, "--check", folder, sample["report_sha256"])
            self.assertEqual(checked["report"], saved)
            self.assertIsNone(checked["holder_this_command"])
            for field, value in (("suggested", 2), ("explicit", 1), ("selected", None)):
                fake = deepcopy(saved)
                fake["choice"][field] = value
                (folder / "report.json").write_bytes(canonical(fake))
                error = run(self, "--check", folder, digest(fake), code=3)
                self.assertEqual(error["reason"], "PICKUP_CHOICE")
            fake = deepcopy(saved)
            fake["after"]["steps"][0]["change_fen"] = 2500
            (folder / "report.json").write_bytes(canonical(fake))
            self.assertEqual(run(self, "--check", folder, digest(fake), code=3)["reason"], "PICKUP_REPORT")
            (folder / "report.json").write_bytes(canonical(saved))
            (folder / "index.html").write_bytes(b"a different conclusion")
            self.assertEqual(run(self, "--check", folder, digest(saved), code=3)["component"], "index.html")
