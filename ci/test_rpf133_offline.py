from contextlib import contextmanager, redirect_stderr, redirect_stdout
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import StringIO
import json
from pathlib import Path
from shutil import copytree
import socket
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from demo import rehearsal_brief as brief
from demo import rpf133_offline as page
from runtime.runproof_runtime.effectwitness import timeout_experiment


ROOT = Path(__file__).resolve().parents[1]


def _config_row(locale, version, env="local"):
    return json.dumps({"code": 0, "data": {"app": "runproof-demo", "env": env,
                                          "key": "runproof.demo.brief.locale",
                                          "value": locale, "version": version}}).encode()


@contextmanager
def _config_center(replies):
    remaining = iter(replies)
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.command, self.path))
            status, body = next(remaining, (500, b"{}"))
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            if status == 302:
                self.send_header("Location", "/should-not-follow")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        worker.start()
        try:
            yield server.server_port, requests
        finally:
            server.shutdown()
            worker.join()


class OfflinePageTests(unittest.TestCase):
    def setUp(self):
        root = ROOT / ".local" / "rpf-133"
        root.mkdir(parents=True, exist_ok=True)
        self.temp = Path(self.enterContext(TemporaryDirectory(prefix="test-", dir=root)))
        self.original = page.verify_page(page.PAGE)
        self.top, _, self.bottom = page.page_parts(page.PAGE)

    def write_copy(self, projection):
        changed = self.temp / "changed.html"
        changed.write_text(self.top + page.embedded_json(page.envelope(projection)) + self.bottom,
                           encoding="utf-8", newline="\n")
        return changed

    def rehearsal_folder(self):
        root = ROOT / ".local" / "rpf-128-129"
        root.mkdir(parents=True, exist_ok=True)
        return Path(self.enterContext(TemporaryDirectory(prefix="test-rehearsal-", dir=root)))

    def run_cli(self, *args):
        output = StringIO()
        with patch.object(sys, "argv", ["rpf133_offline", *map(str, args)]), redirect_stdout(output):
            self.assertEqual(page.main(), 0, output.getvalue())
        return json.loads(output.getvalue())

    def test_public_replay_is_anchored_and_preserves_display_order(self):
        data = self.original["projection"]
        self.assertEqual(self.original["projection_sha256"], page.REPLAY_SHA256)
        self.assertEqual(data["source"]["id"], page.REPLAY_SOURCE)
        self.assertEqual(data["accounting"]["provider_requests"], 4)
        self.assertEqual(
            [(r["case"], r["model_requests"], r["decision_at"]["refund_receipts"],
              r["readback_after"]["refund_receipts"], r["readback_after"]["configuration_receipts"]) for r in data["cases"]],
            [("A", 2, 1, 1, 1), ("B", 2, 0, 0, 0), ("C", 0, None, 1, 0)],
        )

    def test_rehashed_case_or_run_source_substitution_is_rejected(self):
        for name in ("run_id", "original_result_sha256", "source", "case_order"):
            with self.subTest(name=name):
                data = deepcopy(self.original["projection"])
                if name == "source":
                    data[name]["id"] = "0" * 40
                elif name == "case_order":
                    data["cases"][1], data["cases"][0] = data["cases"][0], data["cases"][1]
                else:
                    data[name] = "0" * len(data[name])
                error = "CASE_ORDER" if name == "case_order" else "REPLAY_ORIGIN"
                with self.assertRaisesRegex(ValueError, error):
                    page.verify_page(self.write_copy(data))

    def test_late_receipt_cannot_become_decision_evidence(self):
        data = deepcopy(self.original["projection"])
        cell = data["cases"][2]
        cell["decision_at"]["refund_receipts"] = cell["readback_after"]["refund_receipts"]
        with self.assertRaisesRegex(ValueError, "UNAVAILABLE_DECISION_EVIDENCE"):
            page.verify_page(self.write_copy(data))
        cell["decision_at"]["refund_receipts"] = None
        cell["readback_after"]["after_close_seq"] = cell["decision_at"]["seq"]
        with self.assertRaisesRegex(ValueError, "POST_CLOSE_READBACK"):
            page.verify_page(self.write_copy(data))

    def test_semantically_valid_rehash_cannot_replace_bound_receipt(self):
        data = deepcopy(self.original["projection"])
        data["cases"][0]["tool_receipt_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "REPLAY_ANCHOR"):
            page.verify_page(self.write_copy(data))

    def test_template_and_projection_each_have_integrity_checks(self):
        changed = self.temp / "changed.html"
        text = page.PAGE.read_text(encoding="utf-8")
        changed.write_text(text.replace("tabindex", "data-tabindex", 1), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "PAGE_TEMPLATE_SHA256"):
            page.verify_page(changed)
        changed.write_text(text.replace(page.REPLAY_SHA256, "0" * 64, 1), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "PROJECTION_SHA256"):
            page.verify_page(changed)

    def test_reference_export_reopens_its_own_sqlite_and_rejects_mixed_modes(self):
        root = ROOT / ".local" / "rpf-128-129"
        root.mkdir(parents=True, exist_ok=True)
        reference = Path(self.enterContext(TemporaryDirectory(prefix="test-rpf133-", dir=root))) / "run"
        first = timeout_experiment.run_suite(reference, "reference")
        projection = page.project_reference(reference)
        self.assertEqual(projection["run_id"], first["run_id"])
        self.assertEqual(projection["accounting"]["provider_requests"], 0)
        self.assertEqual(projection["cases"][2]["proposal"], "HANDOFF_NO_RETRY")
        html = self.temp / "reference.html"
        export = page.export_page(html, projection)
        with self.assertRaises(FileExistsError):
            page.export_page(html, projection)
        with self.assertRaisesRegex(ValueError, "EVIDENCE_MODE"):
            page.verify_page(html)
        with self.assertRaisesRegex(ValueError, "EVIDENCE_MODE"):
            page.verify_page(page.PAGE, reference)
        self.assertEqual(page.verify_page(html, reference), export)
        forged = deepcopy(projection)
        forged["run_id"] = "a" * 32  # A plausible, rehashed run still needs its own evidence.
        with self.assertRaisesRegex(ValueError, "REFERENCE_ORIGINAL_MISMATCH"):
            page.verify_page(self.write_copy(forged), reference)
        report = reference / "report.json"
        report.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "EXPORT_MISMATCH"):
            page.verify_page(html, reference)

    def test_rehearsal_creates_a_verifiable_pair_in_one_directory(self):
        work = self.rehearsal_folder()
        rehearsal = work / "rehearsal"
        first = page.rehearse(rehearsal)
        self.assertEqual({p.name for p in rehearsal.iterdir()}, {"index.html", "run"})
        data = first["projection"]
        self.assertEqual(data["accounting"]["provider_requests"], 0)
        self.assertEqual(
            [(row["case"], row["controller"], row["readback_after"]["refund_receipts"],
              row["readback_after"]["configuration_receipts"]) for row in data["cases"]],
            [("A", "APPROVED", 1, 1), ("B", "NO_EFFECT_REPORTED", 0, 0), ("C", "HUMAN_REVIEW_NO_RETRY", 1, 0)],
        )

        with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
            page.rehearse(rehearsal)
        received = copytree(rehearsal, work / "received")
        self.assertEqual(page.verify_page(received / "index.html", received / "run"), first)
        other = work / "other"
        page.rehearse(other)
        with self.assertRaisesRegex(ValueError, "REFERENCE_ORIGINAL_MISMATCH"):
            page.verify_page(received / "index.html", other / "run")

    def test_cli_rehearsal_without_an_output_uses_fresh_directories(self):
        isolated = self.rehearsal_folder()
        with patch.object(page, "ROOT", isolated):
            first = self.run_cli("rehearse")
            second = self.run_cli("rehearse")
        self.assertNotEqual(first["run_id"], second["run_id"])
        for result in (first, second):
            html, original = Path(result["html"]), Path(result["reference"])
            self.assertEqual(html.parent.parent, isolated / ".local" / "rpf-128-129")
            self.assertEqual(original, html.parent / "run")
            self.assertEqual(page.verify_page(html, original)["projection"]["run_id"], result["run_id"])
        self.assertNotEqual(first["html"], second["html"])

    def test_verify_received_directory_uses_its_own_page_and_run(self):
        work = self.rehearsal_folder()
        original = work / "original"
        page.rehearse(original)
        received = copytree(original, work / "received evidence")
        explicit = self.run_cli("verify", received / "index.html", "--reference", received / "run")
        self.assertEqual(explicit["status"], "REFERENCE_SQLITE_CHECKED")
        self.assertEqual(self.run_cli("verify", received), explicit)
        with (patch.object(sys, "argv", ["rpf133_offline", "verify", str(received), "--reference", str(original / "run")]),
              redirect_stderr(StringIO()) as error, self.assertRaises(SystemExit) as stopped):
            page.main()
        self.assertEqual(stopped.exception.code, 2)
        self.assertIn("omit --reference", error.getvalue())

    def test_verify_summary_separates_readback_timing_and_preserves_json(self):
        rehearsal = self.rehearsal_folder() / "summary"
        page.rehearse(rehearsal)
        plain = self.run_cli("verify", rehearsal)
        with redirect_stderr(StringIO()) as output:
            self.assertEqual(self.run_cli("verify", rehearsal, "--summary", "zh-CN"), plain)
        self.assertIn("C · 当时读回不可用，停止并转人工。事后有 1 张退款收据和 0 张配置收据", output.getvalue())
        with redirect_stderr(StringIO()) as history:
            self.assertEqual(self.run_cli("verify", "--summary", "en-US")["status"], "PUBLIC_PROJECTION_CHECKED")
        self.assertIn("fixed historical replay", history.getvalue())
        self.assertNotIn("original SQLite", history.getvalue())

    def test_rehearsal_checks_scope_before_creating_any_output(self):
        outside = self.temp / "outside"
        with self.assertRaisesRegex(ValueError, "EVALUATION_OUTPUT_SCOPE"):
            page.rehearse(outside)
        self.assertFalse(outside.exists())

    def test_config_center_selects_handout_language_and_keeps_verification_offline(self):
        work = self.rehearsal_folder()
        versions = (("en-US", 7, "RunProof rehearsal handout"), ("zh-CN", 8, "RunProof 演练讲解稿"))
        evidence = []
        with _config_center((200, _config_row(locale, version)) for locale, version, _ in versions) as (port, requests):
            for locale, version, title in versions:
                folder = work / locale
                result = self.run_cli("rehearse", folder, "--config-center-port", port)
                self.assertEqual(result["brief_configuration"], {
                    "status": "CONFIGURED", "locale": locale, "version": version, "reason": None,
                })
                handout = (folder / "brief.md").read_text(encoding="utf-8")
                for token in (title, result["run_id"], result["projection_sha256"], "| 1 | 1 |", "| 0 | 0 |", "| 1 | 0 |"):
                    self.assertIn(token, handout)
                evidence.append((folder, result["projection_sha256"]))
        self.assertEqual(requests, [
            ("GET", "/api/configs/runproof.demo.brief.locale?app=runproof-demo&env=local"),
        ] * 2)
        with patch.object(brief, "HTTPConnection", side_effect=AssertionError("Verification must remain offline")):
            for folder, digest in evidence:
                result = self.run_cli("verify", folder / "index.html", "--reference", folder / "run")
                self.assertEqual(result["projection_sha256"], digest)

    def test_config_center_rejects_wrong_settings_and_invalid_responses(self):
        cases = (
            (200, _config_row("en-US", 1, env="wrong"), "WRONG_SETTING"),
            (200, _config_row("en-US", True), "INVALID_VERSION"),
            (200, _config_row("", 1), "UNSUPPORTED_LOCALE"),
            (200, b'{"code":0,"code":0}', "INVALID_RESPONSE"),
            (200, b" " * (brief.MAX_RESPONSE_BYTES + 1), "RESPONSE_TOO_LARGE"),
            (404, b'{"code":4041,"data":null}', "MISSING"),
            (302, b"{}", "HTTP_STATUS"),
        )
        with _config_center((status, body) for status, body, _ in cases) as (port, requests):
            for _, _, reason in cases:
                with self.subTest(reason=reason):
                    self.assertEqual(brief.read_locale(port), {
                        "status": "DEFAULT", "locale": "zh-CN", "version": None, "reason": reason,
                    })
        self.assertEqual(requests, [("GET", brief.SETTING)] * len(cases))

    def test_config_center_outage_still_leaves_a_verifiable_rehearsal(self):
        folder = self.rehearsal_folder() / "offline"
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            result = self.run_cli("rehearse", folder, "--config-center-port", reserved.getsockname()[1])
        reason = result["brief_configuration"]["reason"]
        self.assertIn(reason, ("UNAVAILABLE", "TIMEOUT"))
        self.assertEqual(result["brief_configuration"], {
            "status": "DEFAULT", "locale": "zh-CN", "version": None, "reason": reason,
        })
        self.assertIn(reason, (folder / "brief.md").read_text(encoding="utf-8"))
        verified = self.run_cli("verify", folder / "index.html", "--reference", folder / "run")
        self.assertEqual(verified["projection_sha256"], result["projection_sha256"])
