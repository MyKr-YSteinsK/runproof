"""Check the current reviewed route with the original RPF-59 verifier."""
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from runtime.runproof_runtime.effectwitness import lab_cross_domain_projection as projection
from runtime.runproof_runtime.effectwitness.lab_gateway import CROSS_DOMAIN, Gateway, REVIEWED_RPF59
from runtime.runproof_runtime.effectwitness.lab_reviewed_archive import SOURCE_COMMIT, load_reviewed_archive
from runtime.runproof_runtime.effectwitness.lab_store import LabError


class ReviewedArchiveTests(unittest.TestCase):
    def test_original_verifier_unlocks_only_the_anchored_reviewed_view(self):
        original = projection.REVIEWED_PATH
        before = (original.read_bytes(), original.stat().st_mtime_ns)
        archive = load_reviewed_archive()
        token = "a" * 32
        with Gateway(0, token, "http://127.0.0.1:4185", None, reviewed_archive=archive) as server:
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True)
            worker.start()

            def get(path):
                with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=5)) as client:
                    client.request("GET", path, headers={"Authorization": "Bearer " + token})
                    reply = client.getresponse()
                    return reply.status, reply.read()

            try:
                status, metadata = get(REVIEWED_RPF59)
                self.assertEqual(status, 200)
                status, raw = get(REVIEWED_RPF59 + "/witness")
                self.assertEqual(status, 200)
                status, disabled = get(CROSS_DOMAIN + "/capabilities")
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(disabled)["reason"], "REVIEWED_ONLY")
            finally:
                server.shutdown()
                worker.join(timeout=5)
                self.assertFalse(worker.is_alive())
        self.assertEqual(server.fileno(), -1)
        summary = json.loads(metadata)
        self.assertEqual((summary["source"], summary["status"]), ("REVIEWED", "COMPLETED"))
        self.assertEqual(summary["witness"]["status"], "OFFLINE_VERIFIER_PASS")
        self.assertEqual(summary["witness"]["issuer_authenticity"], "NOT_ESTABLISHED")
        self.assertEqual(summary["witness"]["verifier"]["source_commit"], SOURCE_COMMIT)
        self.assertEqual((summary["witness"]["sha256"], summary["witness"]["bytes"]), (projection.REVIEWED_SHA, len(raw)))
        self.assertEqual(sha256(raw).hexdigest(), projection.REVIEWED_SHA)
        self.assertEqual(raw, before[0].replace(b"\r\n", b"\n"))
        self.assertEqual((original.read_bytes(), original.stat().st_mtime_ns), before)
        with TemporaryDirectory() as scratch:
            bad = Path(scratch) / "changed.json"
            bad.write_bytes(raw + b" ")
            with (patch.object(projection, "REVIEWED_PATH", bad),
                  self.assertRaisesRegex(LabError, "REVIEWED_WITNESS_DIGEST")):
                load_reviewed_archive()


if __name__ == "__main__":
    unittest.main()
