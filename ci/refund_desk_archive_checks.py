"""Does the holder open only the registered copy, after the corresponding live request?"""
from copy import deepcopy
from dataclasses import replace
import os
from pathlib import Path
from unittest.mock import patch

from ci import refund_walk_checks as walk
from ci.refund_desk_recovery_checks import terminal
from community.openjiuwen import evidence
from demo import refund_desk as host, refund_desk_archive as archive
from integrations.openjiuwen.inquiry import refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def current(board):
    view = board.snapshot()
    return view.get("archive", {}).get("action_pin", view["pin"])


def collect(board):
    return board.command({"op": "collect", "expect": current(board)})


def start(board, opening="none", turn=5):
    return board.command({"op": "begin", "turn": turn, "start": opening, "expect": current(board)})


def revise(board, document):
    data = canonical(document)
    (board.archive.root / "private.json").write_bytes(data)
    board.archive = replace(board.archive, pin=evidence.digest(data))


class DeskArchiveChecks:
    def filed_board(self):
        board = self.desk_board()
        board.archive = archive.deposit(board.case, board.folder / "filed")
        return board

    def test_desk_archive_uses_requested_bytes_once_then_matches_hand_delivery(self):
        board = self.filed_board()
        opening = start(board)
        original = board.doc
        expected = desk.deliver(board.case, desk.deliver(board.case, original, 5), 5)
        visits = []
        read = archive.files.read

        def watch(file, *args):
            if file.name == "export.json":
                visits.append((board.doc["waiting"]["to"], file.relative_to(board.archive.root).as_posix()))
            return read(file, *args)

        with patch.object(archive.files, "read", watch), patch.object(desk, "deliver", wraps=desk.deliver) as send:
            result = collect(board)
            self.assertEqual(visits, [("initiator", "initiator/box-03/export.json"),
                                      ("operator", "operator/box-04/export.json")])
            self.assertEqual([c.kwargs["supplied"] for c in send.call_args_list],
                             [(board.archive.root / p).read_bytes() for _, p in visits])
            self.assertEqual(board.command({"op": "sync"}), result)
            with self.assertRaisesRegex(host.server.Rejected, "STALE_RECORD"):
                board.command({"op": "collect", "expect": opening["pin"]})
            with self.assertRaises(host.server.Rejected):
                collect(board)
            self.assertEqual(len(visits), 2)
        self.assertEqual(board.doc, expected)
        self.assertEqual(board.doc["result"]["decision"], "rolled_back")
        self.assertEqual(result["archive"]["setup_reads"], 12)
        for raw, report in zip(board.collections.values(), result["archive"]["receipts"], strict=True):
            self.assertEqual(report["receipt_sha256"], evidence.digest(raw))
            self.assertEqual(report["reads"], 1)
            self.assertEqual(report["reason"], "MATCH")
            self.assertEqual(report["metadata_reads"], 3)
            self.assertEqual(strict(raw)["archive_sha256"], board.archive.pin)
        for token in ("private.json", "box-", board.archive.pin, "selection_sha256", str(board.archive.root)):
            self.assertNotIn(token, str(result))
        for token in ("collection-", "archive", "receipt_sha256"):
            self.assertNotIn(token, result["record"])
        with self.assertRaisesRegex(ValueError, "WRONG_ORIGINAL"):
            desk.deliver(board.case, original, 5, supplied=b"different")
        with self.assertRaisesRegex(ValueError, "WRONG_ORIGINAL"):
            desk.deliver(board.case, original, 4, supplied=(board.archive.root / visits[0][1]).read_bytes())

    def test_desk_archive_unknown_incomplete_ambiguous_and_refused_open_nothing(self):
        board = self.filed_board()
        manifest = board.archive.root / "private.json"
        source = strict(manifest.read_bytes())
        for reason in ("NO_GRANT", "OUTSIDE_GRANT", "INCOMPLETE_INDEX", "MULTIPLE_COPIES",
                       "NO_ENTRY", "INDEX_INVALID", "missing", "wrong case", "wrong pin"):
            with self.subTest(reason=reason):
                doc = deepcopy(source)
                holder = doc["holders"]["initiator"]
                rows = holder["index"]["entries"]
                if reason == "NO_GRANT":
                    doc["holders"]["initiator"] = None
                elif reason == "OUTSIDE_GRANT":
                    holder["allowed"].remove("box-03")
                elif reason == "INCOMPLETE_INDEX":
                    rows.pop()
                elif reason == "MULTIPLE_COPIES":
                    rows[-1][1] = rows[2][1]
                elif reason == "NO_ENTRY":
                    rows[2][1] = "0" * 64
                elif reason == "INDEX_INVALID":
                    holder["allowed"][0] = "../operator"
                elif reason == "wrong case":
                    doc["case_sha256"] = "0" * 64
                revise(board, doc)
                if reason == "missing":
                    manifest.unlink()
                elif reason == "wrong pin":
                    board.archive = replace(board.archive, pin="0" * 64)
                before = start(board)
                with patch.object(archive, "stamp", side_effect=AssertionError("no candidate access")):
                    after = collect(board)
                    with self.assertRaisesRegex(host.server.Rejected, "COLLECTION_CLOSED"):
                        collect(board)
                report, = after["archive"]["receipts"]
                self.assertEqual(report["reason"], reason if reason.isupper() else "INDEX_INVALID")
                self.assertEqual([report["reads"], report["attempts"]], [0, 0])
                self.assertEqual(after["pin"], before["pin"])
                self.assertEqual(board.doc["observed"]["reads"], [])
                self.assertEqual(board.doc["route"]["answers"], [])

    def test_desk_archive_changed_first_copy_blocks_the_second_holder_and_retries(self):
        board = self.filed_board()
        start(board)
        folder = board.archive.root / "initiator"
        target = folder / "box-03" / "export.json"
        original = target.read_bytes()
        target.write_bytes((folder / "box-02" / "export.json").read_bytes())
        with patch.object(archive, "stamp", wraps=archive.stamp) as access:
            result = collect(board)
            report, = result["archive"]["receipts"]
            self.assertEqual([report["reason"], report["owner"], report["reads"]], ["WRONG_FILE", "initiator", 1])
            target.write_bytes(original)
            for request in ({"op": "deliver", "item": 5}, {"op": "collect", "position": 3},
                            {"op": "collect"}, {"op": "collect", "archive": str(folder)}):
                with self.assertRaises(host.server.Rejected):
                    board.command({**request, "expect": board.pin})
            self.assertEqual(board.command({"op": "sync"}), result)
            self.assertEqual({call.args[0] for call in access.call_args_list}, {target})
        self.assertEqual(board.doc["observed"]["reads"], [])
        # The shared record is unchanged. A stale tab still cannot invent a reply, change cases,
        # export, close the desk or ask for the same file without first seeing the local receipt.
        self.assertEqual(current(board), report["receipt_sha256"])
        self.assertNotEqual(current(board), board.pin)
        for old in ({"op": "deliver", "item": "declined"}, {"op": "deliver", "item": "unavailable"},
                    {"op": "begin", "turn": 3, "start": "none"}, {"op": "collect"}, {"op": "handoff"}, {"op": "stop"}):
            with self.assertRaisesRegex(host.server.Rejected, "STALE_RECORD"):
                board.command({**old, "expect": board.pin})
        self.assertEqual(board.command({"op": "sync"}), result)
        board.command({"op": "deliver", "item": "declined", "expect": current(board)})
        self.assertEqual(board.doc["result"]["decision"], "hold")
        self.assertFalse(board.doc["observed"]["reads"])
        self.assertEqual(len(board.collections), 1)

    def test_desk_archive_retains_partial_progress_and_reopens_at_second_request(self):
        board = self.filed_board()
        start(board)
        target = board.archive.root / "operator" / "box-04" / "export.json"
        original = target.read_bytes()
        target.unlink()
        rows = collect(board)["archive"]["receipts"]
        self.assertEqual([(r["reason"], r["reads"]) for r in rows], [("MATCH", 1), ("FILE_UNAVAILABLE", 0)])
        self.assertEqual(board.doc["waiting"]["to"], "operator")
        self.assertEqual(board.doc["observed"]["reads"], [])
        prior = board.doc
        self.assertEqual(host.load((board.path, board.pin), board.case.pin), prior)
        target.write_bytes(original)
        board.publish(desk.verify(board.case, prior), new=True, resumed=True)
        self.assertFalse(board.collections)
        report, = collect(board)["archive"]["receipts"]
        self.assertEqual([report["owner"], report["reads"], report["reason"]], ["operator", 1, "MATCH"])
        self.assertEqual(board.doc["result"]["decision"], "rolled_back")
        self.assertEqual(board.doc["deliveries"][:1], prior["deliveries"])
        next(iter(board.collections)).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "COLLECTION_CHANGED"):
            board.command({"op": "sync"})

    def test_desk_archive_rejects_link_before_read_and_detects_mid_read_substitution(self):
        board = self.filed_board()
        start(board, "ticket")
        target = board.archive.root / "operator" / "box-04" / "export.json"
        link = board.folder / "hardlink"
        os.link(target, link)
        try:
            item, = collect(board)["archive"]["receipts"]
            self.assertEqual((item["reason"], item["attempts"], item["reads"]), ("FILE_UNAVAILABLE", 1, 0))
        finally:
            link.unlink()
        start(board, "ticket")
        read = archive.files.read

        def change(file, *args):
            raw = read(file, *args)
            if file == target:
                file.write_bytes(raw + b" ")
            return raw

        with patch.object(archive.files, "read", change):
            item, = collect(board)["archive"]["receipts"]
            self.assertEqual((item["reason"], item["reads"]), ("INPUT_CHANGED", 1))
        self.assertEqual(board.doc["observed"]["reads"], [])
        self.assertFalse(board.doc["deliveries"])

    def test_desk_archive_keeps_prior_mistakes_and_never_collects_after_a_decision(self):
        board = self.filed_board()
        start(board, "other", 6)
        item, = collect(board)["archive"]["receipts"]
        self.assertEqual(item["owner"], "operator")
        self.assertTrue(board.doc["excluded"])
        self.assertTrue(board.doc["result"]["review"])
        with patch.object(archive.Archive, "take", side_effect=AssertionError("no retrieval")):
            start(board, "both", 3)
            self.assertFalse(board.collections)
            with self.assertRaises(host.server.Rejected):
                collect(board)
            start(board, "events", 2)
            board.command({"op": "deliver", "item": "unavailable", "expect": board.pin})
            with self.assertRaises(host.server.Rejected):
                collect(board)
        self.assertEqual(board.doc["observed"]["reads"], [])

    def test_desk_archive_requires_explicit_local_grant_and_known_case(self):
        board = self.desk_board()
        with self.assertRaises(host.server.Rejected):
            collect(board)
        with patch.object(host, "prepare", side_effect=AssertionError("no new payments")):
            error = walk.call(self, 3, "desk", "--new", "--archive", board.folder, self.anchor)
        self.assertEqual(error["reason"], "ARCHIVE_NEEDS_CASE")
        case, pin = board.pair
        inside = case / "holder"
        inside.mkdir()
        candidate = inside / "export.json"
        candidate.write_bytes(b"holder copy")
        with patch.object(archive.files, "read_saved_file", side_effect=AssertionError("no reading")), \
                patch.object(host, "prepare", side_effect=AssertionError("no case creation")), \
                patch.object(host, "open_case", side_effect=AssertionError("no snapshot")):
            for options, folder in [
                (("--case", case, pin), inside),
                (("--source", case, pin), inside),
                (("--case", case, pin), case),
                (("--source", inside, pin), case),
                (("--handoff", candidate, pin), inside),
                (("--case", board.folder, pin, "--resume", candidate, pin), inside),
            ]:
                with self.subTest(options=options):
                    stopped = walk.call(self, 3, "desk", *options, "--archive", folder, pin)
                    self.assertEqual(stopped["reason"], "ARCHIVE_OVERLAP")

    def test_desk_archive_freezes_if_prior_record_changes_while_processing_the_answer(self):
        board = self.filed_board()
        first = board.path
        original = desk.deliver

        def interrupt(*args, **kwargs):
            result = original(*args, **kwargs)
            first.write_bytes(b"changed while waiting for the engine")
            return result

        with patch.object(desk, "deliver", interrupt), self.assertRaisesRegex(ValueError, "RECORD_CHANGED"):
            collect(board)
        self.assertEqual(list(board.folder.glob("round-*.json")), [first])
        self.assertEqual(board.doc["observed"]["reads"], [])
        self.assertFalse(board.collections)

    def test_desk_archive_exports_directly_from_new_and_source_without_reopening_the_case(self):
        local, _ = self.original_desk()
        exports = []

        def check_listener():
            board = factory.call_args.args[0]
            original = board.command({"op": "handoff", "expect": board.pin})
            self.assertEqual(strict(original["handoff"].encode())["record"], board.doc)
            if board.archive:
                collect(board)
            else:
                board.command({"op": "deliver", "expect": board.pin, "item": 2})
            result = board.command({"op": "handoff", "expect": board.pin})
            self.assertEqual(strict(result["handoff"].encode())["record"], board.doc)
            self.assertEqual(board.doc["result"]["decision"], "rolled_back")
            exports.append(result)
            return "CLOSED"

        with patch.object(host.server, "LocalDesk") as factory:
            server = factory.return_value.__enter__.return_value
            server.origin, server.key = "http://127.0.0.1:12345", "fixture"
            server.listen.side_effect = check_listener
            first = terminal(self, "desk", "--new", "--sample-archive", "--json", expected=0)
            head = strict(first.splitlines()[0].encode())
            self.assertEqual(head["attempts"], 3)
            case = Path(head["case"])
            self.forbid_new_refunds()
            again = terminal(self, "desk", "--source", case.parent / "original",
                             strict((case / "case.json").read_bytes())["source"]["pin"], "--json", expected=0)
            self.assertEqual(strict(again.splitlines()[0].encode())["attempts"], 0)
        self.assertEqual(len(exports), 2)
        for seq, exported in enumerate(exports):
            file = local / f"direct-{seq}.json"
            file.write_bytes(exported["handoff"].encode())
            self.assertNotIn(b"private.json", file.read_bytes())
            checked = walk.call(self, 0, "desk-check", file, exported["sha256"])
            self.assertEqual(checked["record_sha256"], exported["record_sha256"])
            self.assertEqual(checked["new_refund_attempts"], 0)
