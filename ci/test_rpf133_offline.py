from copy import deepcopy
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest

from demo import rpf133_offline as page
from runtime.runproof_runtime.effectwitness import timeout_experiment


ROOT = Path(__file__).resolve().parents[1]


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
        root = ROOT / ".local" / "rpf-128-129"
        root.mkdir(parents=True, exist_ok=True)
        work = Path(self.enterContext(TemporaryDirectory(prefix="test-rehearsal-", dir=root)))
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

    def test_rehearsal_checks_scope_before_creating_any_output(self):
        outside = self.temp / "outside"
        with self.assertRaisesRegex(ValueError, "EVALUATION_OUTPUT_SCOPE"):
            page.rehearse(outside)
        self.assertFalse(outside.exists())
