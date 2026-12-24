"""Only canonical synthetic evidence and explicitly selected recorded trials reach the checkout viewer."""
import unittest
from unittest.mock import patch

from integrations.openjiuwen.inquiry import ticket, web_verify, wire
from integrations.openjiuwen.inquiry.samples import sample
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def verify(doc):
    return strict(web_verify.handle(canonical(doc)))


def packed(src, op="source"):
    return {"op": op, "pin": digest(src), "raw": canonical(src).decode()}


class InquiryViewer(unittest.TestCase):
    def test_observed_mistake_and_correction(self):
        request = {"op": "recorded", "case": "wrong", "group": "original"}
        with patch.object(wire.api, "_configured_sender", side_effect=AssertionError):
            before = verify(request)
            after = verify(request | {"group": "indexed"})
        a, b = [ticket.verify(strict(result["ticket"].encode()))["entries"][-1] for result in (before, after)]
        self.assertEqual(a["source"], b["source"])
        self.assertEqual([item["report"]["proposal"] for item in (a, b)], ["confirmed", "hold"])
        self.assertTrue(all(item["report"]["assessment"]["review"] for item in (a, b)))
        self.assertEqual(after["provider_requests"], 0)
        self.assertNotIn("row_index", before["study"])
        self.assertEqual(after["study"]["row_index"]["exact_refs"], [])
        self.assertEqual(after["study"]["row_index"]["other_rows"], [1])
        outage = verify(request | {"group": "indexed", "case": "outage"})
        self.assertNotIn("exact_refs", outage["study"]["row_index"])

    def test_supplement_keeps_both_revisions(self):
        first = verify({"op": "recorded", "case": "missing", "group": "indexed"})
        request = {"op": "example_original", "group": "indexed", "ticket": first["ticket"],
                   "ticket_pin": first["pin"], "variant": "replacement"}
        self.assertEqual(verify(request)["reason"], "NOT_THE_ORIGINAL")
        self.assertEqual(verify(request | {"group": "primary"})["reason"], "NOT_THE_EXAMPLE")
        second = verify(request | {"variant": "restored"})
        packet = strict(second["ticket"].encode())
        self.assertEqual(verify(packed(packet, "check"))["pin"], second["pin"])
        self.assertEqual([r["handoff"]["status"] for r in packet["entries"]], ["manual_review", "ledger_confirmed"])

    def test_reject_unknown_ops_paths_and_oversized_bytes(self):
        for doc in ({"op": "live"}, {"op": "recorded", "case": "wrong", "group": "primary", "file": "example"},
                    {"op": "check", "path": "ignored"}, {"op": "recorded", "case": "wrong", "group": "hidden"}):
            self.assertEqual(verify(doc)["status"], "REJECTED")
        self.assertEqual(strict(web_verify.handle(b"0" * 540001))["status"], "REJECTED")

    def test_supplied_file_needs_exact_pin_and_bound_instructions(self):
        source = sample("outage", 11)
        doc = packed(source)
        self.assertEqual(verify(doc | {"pin": "0" * 64})["reason"], "WRONG_FILE")
        self.assertEqual(verify(doc | {"raw": doc["raw"] + " "})["status"], "REJECTED")
        old = verify(doc)
        new = packed(sample("success", 11), "supplement") | {"ticket": old["ticket"], "ticket_pin": old["pin"]}
        checked = verify(new)
        self.assertEqual(checked["status"], "RECOMPUTED")
        packet = strict(checked["ticket"].encode())
        packet["entries"][-1]["report"]["assessment"]["writes_authorized"] = True
        self.assertEqual(verify(packed(packet, "check"))["status"], "REJECTED")
