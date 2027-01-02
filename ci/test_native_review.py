"""Native file review must preserve domain-specific evidence and bind the original bytes."""
from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import config_inquiry, inquiry_practice, native_review as native
from integrations.config_center import inquiry_facts, save_evidence
from integrations.openjiuwen.inquiry import session
from integrations.openjiuwen.inquiry.sources import canonical


def sample(system="config"):
    return native.command({"native_example": system})


def review(files, system="config"):
    return native.command({"native": system, "files": files})


class NativeReviewTests(unittest.TestCase):
    def test_trace_requires_all_original_bytes_and_replays_policy(self):
        files = sample()
        intent, latest = json.loads(files["intent"]), json.loads(files["supplement"])
        names = {"intent": "intent.json", "readback": "previous.json", "supplement": "snapshot.json"}
        pins = {name: sha256(files[k].encode()).hexdigest() for k, name in names.items()}
        packet = {"schema": config_inquiry.SCHEMA, "engine": "rules", "files": pins, "controller": None,
                  "report": inquiry_facts.run_case(intent, latest)}
        def attach(p):
            return dict(files, trace=canonical(p).decode())

        result = review(attach(packet))
        self.assertEqual(result["agent_engine"], "rules")
        self.assertEqual(result["reviews"], review(files)["reviews"])
        self.assertFalse(result["issuer_verified"])
        with self.assertRaisesRegex(ValueError, "INVALID_TRACE"):
            review(attach(dict(packet, controller={})))
        with self.assertRaisesRegex(ValueError, "TRACE_MISMATCH"):
            review(dict(attach(packet), readback=files["readback"] + " "))
        wrong = inquiry_facts.run_case(intent, latest, select=lambda _: "hold")
        with self.assertRaisesRegex(ValueError, "TRACE_MISMATCH"):
            review(attach(dict(packet, report=wrong)))
        packet["report"]["steps"][0]["result"]["version"] = 9
        with self.assertRaisesRegex(ValueError, "TRACE_MISMATCH"):
            review(attach(packet))
        with self.assertRaisesRegex(ValueError, "INVALID_TRACE"):
            review(dict(sample("acgn"), trace=canonical(packet).decode()), "acgn")

    def test_preserves_both_observations_and_rejects_different_bytes(self):
        files = sample()
        before = {k: files[k] for k in ("intent", "readback")}
        first = review(before)
        report = review(files)
        self.assertEqual(report["reviews"][:1], first["reviews"])
        missing, found = report["reviews"]
        self.assertEqual((missing["actions"], missing["attributed"]), (["current", "receipt", "hold"], False))
        self.assertEqual((found["decision"], found["current"], found["attributed"]), ("confirmed", "different", True))
        self.assertEqual(found["actions"], ["current", "receipt", "history", "confirmed"])
        self.assertEqual(found["versions"], {"desired": "2", "receipt": "2", "history": "2", "current": "3"})
        saved = canonical(report).decode()
        self.assertEqual(review(dict(files, report=saved)), report)
        for changed in (dict(before, report=saved), dict(files, report=saved + " "),
                        dict(files, report=saved.replace("confirmed", "hold")),
                        dict(files, report=saved, readback=files["readback"] + "\n")):
            with self.assertRaisesRegex(ValueError, "REPORT_MISMATCH"):
                review(changed)
        self.assertNotIn("BANNER-", saved)
        self.assertNotIn("settingsSha256", saved)

    def test_five_lossy_projections_remain_distinguishable(self):
        files = sample()
        original = json.loads(files["supplement"])
        receipt = original["receipt"]
        variants = [
            ("HISTORY_OR_STATE_MISMATCH", {"namespaceRevision": 0}),
            ("HISTORY_OR_STATE_MISMATCH", {"historyCount": 0}),
            ("TARGET_MISMATCH", {"target": dict(original["target"], id="f" * 32)}),
            ("DIFFERENT_REQUEST", {"receipt": {"status": "DIFFERENT_REQUEST", "result": None}}),
            ("HISTORY_OR_STATE_MISMATCH", {"receipt": dict(receipt, result=dict(
                receipt["result"], settingsSha256="f" * 64))}),
        ]
        for reason, delta in variants:
            with self.subTest(reason=reason, field=next(iter(delta))):
                row = review({"intent": files["intent"], "readback": json.dumps(original | delta)})["reviews"][0]
                self.assertEqual((row["decision"], row["reason"], row["current"]), ("hold", reason, "unknown"))
                self.assertFalse(row["attributed"])
                self.assertIn(False, [c["ok"] for c in row["checks"]])

    def test_missing_rollback_and_conflicting_supplement(self):
        files = sample()
        request = {"intent": files["intent"]}
        result = review(request)["reviews"][0]
        self.assertEqual(result["reason"], "READBACK_UNAVAILABLE")
        self.assertTrue(all(c["ok"] is None for c in result["checks"]))
        intent, previous = map(json.loads, (files["intent"], files["readback"]))
        rollback = {"kind": save_evidence.ROLLBACK_KIND, "httpStatus": 500, "serverLogSha256": "e" * 64}
        cleared = dict(previous, current=intent["before"], originalHistory=None, rollback=rollback)
        result = review(dict(request, readback=json.dumps(cleared)))["reviews"][0]
        self.assertEqual((result["decision"], result["attributed"]), ("rolled_back", False))
        changed = json.loads(files["supplement"])
        changed["current"]["settingsSha256"] = "d" * 64
        for code, new in (("CONFLICTING_SUPPLEMENT", dict(files, supplement=json.dumps(changed))),
                          ("NOT_A_MISSING_RECEIPT", dict(files, readback=files["supplement"])),
                          ("WRONG_SUPPLEMENT_SOURCE", dict(files, supplement=files["supplement"].replace(
                              intent["target"]["id"], "a" * 32)))):
            with self.assertRaisesRegex(ValueError, code):
                review(new)

    def test_subject_private_fields_and_exact_long(self):
        files = sample("acgn")
        number = 2**63 - 2
        intent = dict(json.loads(files["intent"]), subjectId=number)
        doc = json.loads(files["readback"])
        data = doc["data"]
        data.update(id=number, title="PRIVATE-TITLE")
        for row in (data["record"], data["records"][0]):
            row.update(subjectId=number, note="PRIVATE-NOTE")
        def check():
            return review({"intent": json.dumps(intent), "readback": json.dumps(doc)}, "acgn")

        report = check()
        result = report["reviews"][0]
        self.assertEqual((result["decision"], result["attributed"], result["proposal"]), ("matches", False, None))
        self.assertNotIn(b"PRIVATE", canonical(report))
        self.assertNotIn(str(number).encode(), canonical(report))
        data["id"] += 1
        self.assertEqual(check()["reviews"][0]["reason"], "SUBJECT")
        data["id"] = number
        del data["collection"]
        self.assertEqual(check()["reviews"][0]["reason"], "COLLECTION")
        data["records"].append(data["records"][0])
        self.assertEqual(check()["reviews"][0]["reason"], "UNIQUE")

    def test_strict_file_roles_and_limits(self):
        files = sample()
        for value in ('{"private":1,"private":2}', "{}", "\ufeff" + files["intent"], " " * 32769, [], 0):
            with self.assertRaisesRegex(ValueError, "INVALID_INTENT"):
                review(dict(files, intent=value))
        for doc in (dict(files, path="intent.json"), dict(files, readback=sample("acgn")["readback"]),
                    dict(files, readback=files["intent"]), dict(files, report="[]")):
            with self.assertRaises(ValueError):
                review(doc)
        with self.assertRaisesRegex(ValueError, "INVALID_SUPPLEMENT"):
            review(dict(sample("acgn"), supplement="{}"), "acgn")
        with self.assertRaises(ValueError):
            native.command({"native_example": "acgn", "path": "x"})

    def test_offline_cli_requires_original_pins_and_fresh_destination(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        for module in (native, inquiry_practice, session):
            self.enterContext(patch.object(module, "ROOT", root))
        directory = root / ".local"
        directory.mkdir()
        args = ["config"]
        for key, text in sample().items():
            path = directory / (key + ".json")
            path.write_bytes(text.encode())
            args.extend(["--" + key, str(path), sha256(path.read_bytes()).hexdigest()])
        out = directory / "check"
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(native.main(args[:-3]), 2)
            self.assertEqual(native.main(args + ["--out", str(out)]), 0)
            self.assertEqual(native.main(args + ["--out", str(out)]), 3)
            report = out / "review.json"
            self.assertEqual(list(out.iterdir()), [report])
            verify = args + ["--report", str(report), sha256(report.read_bytes()).hexdigest()]
            self.assertEqual(native.main(verify), 0)
            self.assertEqual(native.main(verify[:-1] + ["0" * 64]), 3)
