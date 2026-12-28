"""Private deposit records can identify an allowed copy without reading every candidate."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from itertools import permutations
from pathlib import Path
from unittest.mock import Mock, patch

from community.openjiuwen import evidence, lookup_evidence as lookup
from community.openjiuwen import review_evidence as cli
from community.openjiuwen.examples import one_read
from integrations.openjiuwen.inquiry.sources import canonical, strict

digest, encode = evidence.digest, evidence.encode


def catalog(entries):
    raw = encode({"schema": "runproof-evidence-index/v1", "entries": entries})
    return raw, digest(raw)


class LookupChecks:
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        book, pending, cls.lookup_original = one_read.setup()
        item, = evidence.issued(pending)
        cls.lookup_pending = pending
        cls.lookup_scope = book, encode(pending["requests"][item["file"]]), item["to"], item["reference"]

    def test_lookup_private_manifest_reorders_without_extra_reads(self):
        wanted = digest(self.lookup_original)
        entries = [["west", digest(b"other")], ["east", wanted], ["north", digest(b"unrelated")]]
        for order in permutations(entries):
            for approved in permutations(["north", "east", "west"]):
                raw, pin = catalog(order)
                query = self.lookup_scope, raw, pin, list(approved)
                fetch = Mock(return_value=self.lookup_original)
                preview = lookup.locate(*query)
                self.assertEqual(preview["status"], "LOCATED")
                self.assertEqual(preview["reads"], 0)
                pos = approved.index("east") + 1
                self.assertEqual(preview["position"], pos)
                for secret in [wanted, entries[0][1], "east", "north", "west", self.lookup_scope[3]]:
                    self.assertNotIn(secret.encode(), encode(preview))
                result, original = lookup.collect(*query, preview["selection_sha256"], fetch)
                fetch.assert_called_once_with(pos)
                self.assertEqual((result["status"], result["reads"], original), ("MATCH", 1, self.lookup_original))
                self.assertFalse(result["writes_authorized"])

    def test_lookup_absence_copies_and_ungranted_positions_do_not_touch_a_candidate(self):
        wanted, other = digest(self.lookup_original), digest(b"2")
        for entries, keys, reason in [
            ([["one", other], ["two", other]], ["two", "one"], "NO_ENTRY"),
            ([["one", wanted], ["two", wanted]], ["two", "one"], "MULTIPLE_COPIES"),
            ([["one", wanted], ["two", other]], ["two"], "OUTSIDE_GRANT"),
            ([["one", wanted]], ["one", "two"], "INCOMPLETE_INDEX"),
        ]:
            query = self.lookup_scope, *catalog(entries), keys
            fetch = Mock(side_effect=AssertionError("unapproved"))
            before = lookup.locate(*query)
            result, raw = lookup.collect(*query, before["selection_sha256"], fetch)
            self.assertEqual((result["reason"], result["reads"], result["position"]), (reason, 0, 0))
            self.assertIsNone(raw)
            self.assertEqual(before["status"], "SKIPPED")
            fetch.assert_not_called()
        query = self.lookup_scope, *catalog([["one", wanted], ["two", wanted]]), ["two"]
        self.assertEqual(lookup.locate(*query)["position"], 1)

    def test_lookup_rejects_replayed_selection_changed_permissions_and_swapped_bytes(self):
        item = ["a", digest(self.lookup_original)]
        other = ["b", digest(b"other")]
        query = self.lookup_scope, *catalog([item, other]), ["a", "b"]
        before = lookup.locate(*query)
        fetch = Mock(return_value=b"unexpected")
        for changed in [(*query[:-1], ["b", "a"]), (*query[:-1], ["a"]),
                        (self.lookup_scope, *catalog([other, item]), query[-1])]:
            with self.assertRaisesRegex(ValueError, "STALE_SELECTION"):
                lookup.collect(*changed, before["selection_sha256"], fetch)
        fetch.assert_not_called()
        result, raw = lookup.collect(*query, before["selection_sha256"], fetch)
        self.assertIsNone(raw)
        self.assertEqual((result["status"], result["reads"]), ("WRONG_FILE", 1))
        self.assertNotIn(digest(b"unexpected").encode(), encode(result))
        fetch.assert_called_once_with(1)

    def test_lookup_invalid_metadata_ids_and_reference_are_not_candidates(self):
        wanted = digest(self.lookup_original)
        valid = ["a", wanted]
        for entries in [[], [valid, valid], [valid, ["A", wanted]], [valid, ["b", None]], [["/file", wanted]],
                        [["..", wanted]], [["a", wanted, "outside"]], [[1, wanted]], [["a", wanted.upper()]],
                        [[str(i), wanted] for i in range(17)]]:
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                lookup.locate(self.lookup_scope, *catalog(entries), ["a"])
        raw, pin = catalog([valid])
        for malformed in (b'{"entries":[],"entries":[]}', raw+b" " * 16384, b'{"schema":1}', b'[]', raw[:-1]):
            with self.assertRaises(ValueError):
                lookup.locate(self.lookup_scope, malformed, digest(malformed), ["a"])
        for ids in [[], ["a", "a"], ["a", "A"], [None], ["/"], [str(i) for i in range(17)]]:
            with self.assertRaises(ValueError):
                lookup.locate(self.lookup_scope, raw, pin, ids)
        with self.assertRaisesRegex(ValueError, "INDEX_PIN"):
            lookup.locate(self.lookup_scope, raw+b"\n", pin, ["a"])
        bad_scope = (*self.lookup_scope[:3], "0"*64 + "." + "0"*64)
        with self.assertRaisesRegex(ValueError, "WRONG_REFERENCE"):
            lookup.locate(bad_scope, raw, pin, ["a"])

    def archive_flags(self):
        book, request, owner, reference = self.lookup_scope
        pin = digest(self.lookup_original)
        location = self.root / "shelf"
        location.mkdir()
        selected = location / "only present.bin"
        selected.write_bytes(self.lookup_original)
        register = self.root / "private-register.json"
        register.write_bytes(encode({"references": [["snapshot", "config", [pin], [pin]]]}))
        order = self.root / "single.request"
        order.write_bytes(request)
        entries = self.root / "separate.json"
        raw, stamp = catalog([["v5", pin], ["v4", digest(b"other")], ["v6", digest(b"missing")]])
        entries.write_bytes(raw)
        flags = ["--register", register, "--expect-register-sha256", book.sha256, "--allow-slot", "snapshot",
                 "--request", order, "--owner", owner, "--reference", reference, "--index", entries,
                 "--expect-index-sha256", stamp, "--candidate", "v4", location / "absent",
                 "--candidate", "v5", selected, "--candidate", "v6", location / "never"]
        return list(map(str, flags)), selected

    def lookup_cli(self, code, *args):
        out = StringIO()
        with redirect_stderr(StringIO()), redirect_stdout(out):
            result = lookup.main(list(map(str, args)))
        answer = strict(out.getvalue().encode())
        self.assertEqual(result, code, answer)
        self.assertFalse(answer["writes_authorized"])
        self.assertEqual(answer["provider_requests"], 0)
        self.assertNotIn(str(self.root).encode(), canonical(answer))
        return answer

    def test_lookup_cli_does_not_scan_and_the_recipient_checks_the_only_copy(self):
        flags, chosen = self.archive_flags()
        opened = []
        read = cli.read

        def watch(path, *args):
            if path.parent == chosen.parent:
                opened.append(path)
            return read(path, *args)

        out = self.root / "response"
        with patch.object(cli, "read", watch):
            before = self.lookup_cli(0, "locate", *flags)
            self.assertEqual((before["position"], opened), (2, []))
            result = self.lookup_cli(0, "collect", *flags, "--expect-selection-sha256", before["selection_sha256"],
                                     "--out", out, "--expect-original-sha256", digest(self.lookup_original))
            self.assertEqual((result["status"], opened), ("MATCH", [chosen]))
        self.assertFalse(result["sent"])
        self.assertFalse(result["issuer_verified"])
        payload, manifest = out / "original-01.bin", (out / "reply.json").read_bytes()
        self.assertEqual(digest(manifest), result["reply_sha256"])
        self.assertEqual(payload.read_bytes(), self.lookup_original)
        _, expected = evidence.resolve_reply(manifest, [self.lookup_pending])
        self.assertEqual(expected, {payload.name: digest(self.lookup_original)})
        final = evidence.advance(self.lookup_scope[0], [digest(payload.read_bytes())], self.lookup_pending)
        self.assertFalse(final["missing"])

    def test_lookup_cli_pins_location_paths_request_order_and_the_expected_original_before_read(self):
        flags, chosen = self.archive_flags()
        before = self.lookup_cli(0, "locate", *flags)
        proposal = ["--expect-selection-sha256", before["selection_sha256"]]
        other = self.root / "reassigned.bin"
        other.write_bytes(self.lookup_original)
        out = self.root / "reply"
        with patch.object(lookup, "collect", wraps=lookup.collect) as call, patch.object(
                lookup.pick, "pick", side_effect=AssertionError("must stop before reading")):
            for value, reason in [(str(chosen), "STALE_SELECTION"), ("config", "WRONG_CUSTODIAN"),
                                  ("snapshot", "TARGET"), (flags[flags.index("--expect-index-sha256")+1], "INDEX_PIN")]:
                changed = flags.copy()
                changed[changed.index(value)] = str(other) if value == str(chosen) else "0"*64
                self.assertEqual(self.lookup_cli(3, "collect", *changed, *proposal)["reason"], reason)
            self.assertTrue(call.called)
            self.assertEqual(self.lookup_cli(3, "collect", *flags, *proposal, "--out", out,
                                             "--expect-original-sha256", "0"*64)["reason"], "WRONG_ORIGINAL")
            self.lookup_cli(3, "collect", *flags, *proposal, "--out", out)
            self.lookup_cli(3, "locate", *flags, "--owner", "config")
        self.assertFalse(out.exists())

    def test_lookup_cli_unchanged_position_with_new_bytes_holds_without_saving(self):
        flags, path = self.archive_flags()
        found = self.lookup_cli(0, "locate", *flags)
        path.write_bytes(b"now a different notice")
        out = self.root / "unused"
        result = self.lookup_cli(2, "collect", *flags, "--expect-selection-sha256", found["selection_sha256"],
                                 "--out", out, "--expect-original-sha256", digest(self.lookup_original))
        self.assertEqual((result["status"], result["reads"]), ("WRONG_FILE", 1))
        self.assertFalse(out.exists())
        self.assertNotIn(digest(path.read_bytes()).encode(), encode(result))

    def test_lookup_cli_rechecks_metadata_and_selected_entry_after_one_read(self):
        flags, chosen = self.archive_flags()
        found = self.lookup_cli(0, "locate", *flags)
        inputs = [Path(flags[flags.index(k)+1]) for k in ("--index", "--request", "--register")] + [chosen]
        read = cli.read
        out = self.root / "unused"
        for file in inputs:
            data = file.read_bytes()
            opened = []

            def replace(path, *args):
                raw = read(path, *args)
                if path == chosen:
                    opened.append(path)
                    file.write_bytes(data + b"\n")
                return raw

            with patch.object(cli, "read", replace):
                result = self.lookup_cli(3, "collect", *flags, "--expect-selection-sha256", found["selection_sha256"],
                                         "--out", out, "--expect-original-sha256", digest(self.lookup_original))
                self.assertIn(result["reason"], ("INPUT_CHANGED", "CANDIDATE_CHANGED"))
                self.assertEqual(opened, [chosen])
                self.assertFalse(out.exists())
            file.write_bytes(data)

    def test_lookup_never_uses_a_candidate_as_control_metadata(self):
        flags, chosen = self.archive_flags()
        for value in (str(chosen.parent / "never"), flags[flags.index("--index")+1],
                      flags[flags.index("--request")+1], flags[flags.index("--register")+1]):
            changed = flags.copy()
            changed[changed.index(str(chosen))] = value
            with patch.object(cli, "read", side_effect=AssertionError("overlapping roles")):
                self.assertEqual(self.lookup_cli(3, "locate", *changed)["reason"], "LOCATION_PATHS")

    def test_lookup_skips_when_indexed_copy_is_missing_restricted_or_ambiguous(self):
        self.bind_clarification()
        save = self.clarify_cli(0, "start", "--lookup", "--rotate", 2)
        self.assertEqual((save["match"], save["position"], save["questions"]), ("MATCH", 6, []))
        self.assertEqual(save["candidate_reads"], 1)
        self.assertEqual(save["business"]["settings"], "restore")
        self.assertEqual(save["sources_checked"], 1)
        self.assertEqual(save["lookup"], "recorded")
        self.assertEqual(save["inventory_size"], 6)
        desk = Path(save["desk"])
        old = self.clarify_cli(0, "reuse", desk, save["desk_sha256"])
        self.assertNotIn("lookup", old)
        self.assertEqual(old["business"], save["business"])
        self.assertEqual(old["position"], 2)
        self.assertEqual(old["questions"], ["channel", "batch"])

        def rejected(path, *args):
            if path.parent.name == "custodian":
                raise AssertionError("candidate accessed")
            return read(path, *args)

        from demo import clarify as run
        read = run.files.read
        with patch.object(run.files, "read", rejected), patch.object(
                run.trial, "run", side_effect=AssertionError("unexpected questions")):
            for variant, reason in (("missing", "INCOMPLETE_INDEX"), ("restricted", "OUTSIDE_GRANT"),
                                    ("duplicate", "MULTIPLE_COPIES"), ("absent", "NO_ENTRY")):
                held = self.clarify_cli(2, "reuse", desk, save["desk_sha256"], "--lookup", variant)
                self.assertEqual((held["reason"], held["position"], held["candidate_reads"]), (reason, 0, 0))
                self.assertEqual(held["new_synthetic_requests"], 0)
                self.assertIsNone(held["business"])
        for item, rc in ((old, 0), (save, 0), (held, 2)):
            replay = self.clarify_cli(rc, "check", Path(item["record"]).parent, item["report_sha256"], "--desk", desk)
            self.assertEqual(replay["sources_checked"], 6)
            self.assertEqual(replay["business"], item["business"])

    def test_lookup_matches_the_recorded_refund_without_approving_an_unknown_outcome(self):
        self.bind_clarification()
        result = self.clarify_cli(2, "start", "--domain", "refund", "--lookup", "recorded", "--rotate", 1)
        self.assertEqual((result["questions"], result["position"], result["match"]), ([], 2, "MATCH"))
        self.assertEqual((result["candidate_reads"], result["sources_checked"]), (1, 3))
        self.assertTrue(result["business"]["after_close"])
        self.assertEqual(result["business"]["decision"], "hold")
        again = self.clarify_cli(2, "check", result["record"], result["report_sha256"], "--desk", result["desk"])
        self.assertEqual(again["business"], result["business"])
        wrong = self.clarify_cli(2, "reuse", result["desk"], result["desk_sha256"], "--lookup", "--condition", "substituted")
        self.assertEqual((wrong["reason"], wrong["candidate_reads"], wrong["business"]), ("WRONG_FILE", 1, None))
        self.assertEqual(wrong["new_synthetic_requests"], 0)

    def test_lookup_replay_rejects_forged_position_wrong_record_and_new_page(self):
        self.bind_clarification()
        receipt = self.clarify_cli(0, "start", "--lookup")
        folder = Path(receipt["record"]).parent
        saved = strict(Path(receipt["record"]).read_bytes())
        self.assertNotIn("answers", saved["exchange"])
        with patch("demo.clarify_sources.issue", side_effect=AssertionError("must not create a new case")):
            for key in ("preview", "selection", "business", "index", "mode"):
                doc = strict(canonical(saved))
                if key == "business":
                    doc["business"]["decision"] = "hold"
                elif key == "index":
                    doc["exchange"]["index_sha256"] = "0"*64
                elif key == "mode":
                    doc["options"]["lookup"] = "absent"
                else:
                    doc["exchange"][key]["position"] = 1
                amended = folder.parent / (key + ".json")
                amended.write_bytes(canonical(doc))
                stopped = self.clarify_cli(3, "check", amended, digest(amended.read_bytes()), "--desk", receipt["desk"])
                self.assertEqual(stopped["reason"], "REPORT_CHANGED")
            Path(receipt["html"]).write_bytes(b"another report")
            stopped = self.clarify_cli(3, "check", folder, receipt["report_sha256"])
            self.assertEqual(stopped["reason"], "PAGE_CHANGED")

    def test_lookup_conflicting_modes_fail_before_any_source_is_created(self):
        parent = self.bind_clarification()
        with patch("demo.clarify_sources.issue", side_effect=AssertionError("unexpected new issues")):
            for options in [("--condition", "interactive"), ("--condition", "refused"), ("--condition", "conflict"),
                            ("--condition", "identical"), ("--limit", 1), ("absent", "--condition", "substituted")]:
                out = parent / "attempt"
                result = self.clarify_cli(3, "start", "--out", out, "--lookup", *options)
                self.assertEqual(result["reason"], "LOOKUP_OPTIONS")
                self.assertFalse(out.exists())

    def test_lookup_private_reader_cannot_be_reused_or_index_from_the_end(self):
        from demo import clarify as run
        self.bind_clarification()
        with evidence.ledger.verified_batch():
            for domain, code in (("refund", 2), ("config", 0)):
                result = self.clarify_cli(code, "start", "--domain", domain, "--lookup")
                task = run.sources.task(Path(result["desk"]), result["desk_sha256"], result["turn"], None, [])
                with self.subTest(domain=domain):
                    with patch.object(run.files, "read", side_effect=AssertionError("invalid position")):
                        for pos in (True, 0, -1, task.count+1):
                            with self.assertRaisesRegex(ValueError, "POSITION"):
                                task.fetch(pos)
                    self.assertIsInstance(task.fetch(1), bytes)
                    with self.assertRaisesRegex(ValueError, "READ_LIMIT"):
                        task.fetch(2)
                    task.recheck()

    def test_lookup_private_reader_consumes_the_attempt_if_file_read_fails(self):
        from demo import clarify_sources as src
        read = Mock(side_effect=OSError("not available"))
        fetch = src.single_read(read, 3)
        with self.assertRaises(OSError):
            fetch(1)
        with self.assertRaisesRegex(ValueError, "READ_LIMIT"):
            fetch(2)
        read.assert_called_once_with(1)

    def test_lookup_six_exports_example_opens_only_the_registered_slot(self):
        from community.openjiuwen.examples import registered_copy
        rows = registered_copy.example()
        self.assertEqual([(r["status"], r["reason"], r["opened"], r["missing"]) for r in rows], [
            ("SKIPPED", "OUTSIDE_GRANT", [], 1),
            ("WRONG_FILE", "WRONG_FILE", [4], 1),
            ("MATCH", "ONE_ENTRY", [4], 0)])
        self.assertFalse(any(r["writes_authorized"] for r in rows))
