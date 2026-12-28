"""Check the short local workflow against the actual separate handover and its failure modes."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from shutil import copytree
from types import SimpleNamespace
from unittest.mock import patch

from ci import refund_relay_checks as relay, test_timeout_experiment as sessions
from community.openjiuwen import refund_positions as positions
from community.openjiuwen.examples import review_positions as reader
from demo import refund_case as cli, refund_compare as app, refund_compare_query as query, refund_trial
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def run(*args):
    output = StringIO()
    with redirect_stdout(output):
        code = cli.main(["compare", "--json", *map(str, args)])
    return code, strict(output.getvalue().encode())


class CompareChecks:
    def _folder(self):
        _, case = relay.bind(self, self.path, sessions.experiment.SCOPE)
        self.enterContext(patch.object(cli.source.six, "REHEARSAL_ROOT", case.parent))
        self.enterContext(patch.object(refund_trial, "build", return_value=self.trials()[0]))
        return case

    def test_compare_folder_moved_to_another_desk_checks_without_helper_or_new_transactions(self):
        case = self._folder()
        code, result = run("--case", case, self.anchor)
        self.assertEqual(code, 2, result)
        self.assertEqual(result["conditions"], 6)
        self.assertEqual(result["summary"]["retry_proposals"], 2)
        self.assertEqual(result["queries_this_command"], 3)
        folder = copytree(result["folder"], case.parent / "new desk")
        receipt = strict((folder / "manifest.json").read_bytes())
        self.assertEqual(digest(receipt), result["folder_sha256"])
        with (patch.object(query, "prepare", side_effect=AssertionError),
              patch.object(query, "ask", side_effect=AssertionError),
              patch.object(cli.source, "start", side_effect=AssertionError)):
            verified, check = run("--check", folder, result["folder_sha256"])
            self.assertEqual(verified, 2, check)
            self.assertEqual(check["status"], "COMPARISON_VERIFIED")
            self.assertEqual(check["summary"], result["summary"])
            self.assertFalse(check["queries_this_command"] or check["refund_attempts_this_command"])
            self.assertFalse(check["issuer_verified"] or check["transport_verified"] or check["writes_authorized"])
            self.assertEqual(run("--check", folder, "9" * 64)[1]["reason"], "WRONG_FOLDER")
            (folder / "index.html").write_bytes(b"other")
            self.assertEqual(run("--check", folder, digest(receipt))[1]["reason"], "PAGE_CHANGED")

    def test_compare_folder_check_never_accepts_paths_from_rewritten_manifest(self):
        case = self._folder()
        folder = case.parent / "received folder"
        folder.mkdir()
        doc = dict(schema=app.FORMAT, cases=[self.anchor], versions_sha256=self.anchor,
                   review_sha256=self.anchor, inventory_sha256=self.anchor)
        with patch.object(app.versions, "reconstruct", side_effect=AssertionError):
            for invalid in [dict(path="../received"), dict(cases=["../received"]), dict(cases=[]),
                            dict(cases=[self.anchor] * 3), dict(versions_sha256=True), dict(schema="earlier")]:
                value = {**doc, **invalid}
                (folder / "manifest.json").write_bytes(canonical(value))
                self.assertEqual(run("--check", folder, digest(value))[0], 3)
        self.assertEqual(list(folder.iterdir()), [folder / "manifest.json"])

    def test_compare_folder_stops_before_launch_on_invalid_options_or_taken_destination(self):
        case = self._folder()
        with patch.object(cli.source, "start", side_effect=AssertionError):
            for args in [("--new", "--out", case), ("--new", "--out", case / "nested"),
                         ("--new", "--versions", case, self.anchor),
                         ("--check", case, self.anchor, "--via", "mcp"),
                         ("--check", case, self.anchor, "--out", case.parent / "outside"),
                         ("--case", case, self.anchor, "--full", "--versions", case, self.anchor)]:
                self.assertEqual(run(*args)[0], 3)
            with patch.object(query, "prepare", side_effect=ValueError("QUERY_PACKAGE_MISSING")):
                self.assertEqual(run("--new")[1]["reason"], "QUERY_PACKAGE_MISSING")

    def test_compare_folder_reader_failure_preserves_a_reusable_case_and_never_repeats_it(self):
        case = self._folder()
        dest = case.parent / "broken"
        created = {**self.sample, "folder": str(case), "refund_attempts_this_command": 6}
        with (patch.object(cli, "run", return_value=created) as start,
              patch.object(query, "ask", side_effect=ValueError("QUERY_FAILED"))):
            code, failed = run("--new", "--out", dest)
        self.assertEqual(start.call_count, 1)
        self.assertEqual((code, failed["stage"], failed["reason"]), (3, "query", "QUERY_FAILED"))
        self.assertEqual(failed["created_case"], created)
        self.assertEqual(failed["refund_attempts_this_command"], 6)
        self.assertEqual(failed["versions_sha256"], reader.pin((dest / "versions/versions.json").read_bytes()))
        self.assertFalse((dest / "manifest.json").exists())

    def test_compare_folder_input_switch_during_render_prevents_a_final_handover(self):
        case = self._folder()
        dest = case.parent / "broken"
        render = app.view.render

        def changed(*args):
            page = render(*args)
            (case / "index.html").write_bytes(b"switched")
            return page

        with patch.object(app.view, "render", side_effect=changed):
            code, failed = run("--case", case, self.anchor, "--out", dest)
        self.assertEqual((code, failed["reason"]), (3, "SOURCE_CHANGED"))
        self.assertFalse((dest / "manifest.json").exists())

    def test_compare_folder_reader_sees_only_five_queue_files_and_the_published_tool(self):
        self._folder()
        report = self.compare_versions("operator", "bad")
        queues, data = positions.build(report)
        queue, = queues
        run_child = query.subprocess.run
        work = []

        def observed(command, **kwargs):
            path = kwargs["cwd"]
            work.append(path)
            names = {p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file()}
            expected = {reader.ARCHIVE, "review_positions.py", "input/positions.json",
                        *("input/" + k for k in reader.NAMES)}
            self.assertEqual(names, expected)
            self.assertTrue({"-I", "-S", "-B"}.issubset(command))
            self.assertNotIn(self.anchor, command)
            self.assertNotIn("RUNPROOF_TEST_PRIVATE", kwargs["env"])
            return run_child(command, **kwargs)

        # Mock the mapping rather than clearing and restoring the Windows process environment.
        env = {**query.setup.os.environ, "RUNPROOF_TEST_PRIVATE": "not forwarded"}
        with (patch.object(query.setup.os, "environ", env),
              patch.object(query.subprocess, "run", side_effect=observed)):
            result = query.ask(queue, data, query.prepare("offline"), "offline")
        self.assertEqual(result, reader.encode(reader.result(queue["positions_sha256"], queue, "offline")))
        self.assertEqual(len(work), 1)
        self.assertFalse(work[0].exists())

    def test_compare_folder_reader_checks_bytes_exit_status_and_printed_digest(self):
        self._folder()
        report = self.compare_versions("operator", "bad")
        queues, data = positions.build(report)
        queue, = queues
        good = reader.encode(reader.result(queue["positions_sha256"], queue, "offline"))
        timeout = query.subprocess.TimeoutExpired("reader", 180)
        with patch.object(query.subprocess, "run", side_effect=timeout):
            self.assertRaisesRegex(ValueError, "QUERY_TIMEOUT", query.ask,
                                   queue, data, query.prepare("offline"), "offline")
        for status, raw in [(0, good), (2, b"{}"), (2, good)]:
            def corrupt(command, *, cwd, **kwargs):
                (cwd / "result.json").write_bytes(raw)
                return SimpleNamespace(returncode=status, stdout=b'{"status":"POSITIONS_SAVED"}')

            with patch.object(query.subprocess, "run", side_effect=corrupt):
                self.assertRaisesRegex(ValueError, "QUERY_FAILED|QUERY_MISMATCH", query.ask,
                                       queue, data, query.prepare("offline"), "offline")

    def test_compare_folder_examples_keep_the_actual_retry_separate_from_earlier_steps(self):
        report, _ = self._with_queue()
        from ci.refund_returns_checks import receipt
        review, _ = positions.receive(report, [receipt(report["queues"][0])])
        pair = [self.submissions()[kind] for kind in ("operator", "bad")]
        examples = app.view.examples(report, pair, review)
        self.assertEqual(sum(item["size"] for item in examples), review["summary"]["needs_review"])
        example = next(item for item in examples if item["kind"] == "later")
        self.assertLess(example["first"], example["at"])
        step = example["right"]["steps"][example["at"] - 1]
        self.assertEqual((step["action"], step["count"], step["state"]), ("retry", 0, "not_read"))
