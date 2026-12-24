"""Same digest checks and decisions in the checkout browser endpoint and CLI."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from ci.test_inquiry_web import verify
from ci.test_shift import make
from ci.test_shift_review import known_reply
from integrations.openjiuwen.inquiry import shift, ticket, wire
from integrations.openjiuwen.inquiry.samples import sample
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def packed(batch, op):
    return {"op": op, "raw": canonical(batch).decode(), "pin": digest(batch),
            "register_pin": digest(batch["register"])}


class ShiftViewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first, cls.full = shift.example()

    def test_browser_and_cli_are_byte_identical_without_credentials(self):
        with patch.object(wire.api, "_configured_sender", side_effect=AssertionError):
            first = verify({"op": "shift_example"})
            finish = packed(self.first, "shift_finish")
            full = verify(finish)
        self.assertEqual(first["batch"].encode(), canonical(self.first))
        self.assertEqual(full["batch"].encode(), canonical(self.full))
        self.assertEqual(full["changes"]["before_sha256"], first["pin"])
        self.assertEqual(full["request_sha256"], digest(finish))
        self.assertEqual(full["provider_requests"], 0)
        self.assertIs(full["writes_authorized"], False)
        self.assertEqual(verify(packed(self.full, "shift_finish"))["reason"], "NOT_THE_EXAMPLE")

    def test_rename_duplicates_missing_then_supply(self):
        files = [canonical(p).decode() for p in self.full["packets"]]
        sent = verify({"op": "shift_send", "files": files + files[:1]})
        self.assertEqual(sent["copies_ignored"], 1)
        received = verify({"op": "shift_receive", "register": canonical(self.full["register"]).decode(),
                           "register_pin": sent["register_pin"], "files": list(reversed(files[:6]))})
        self.assertEqual(received["pin"], digest(self.first))
        completed = verify(packed(self.first, "shift_supply") | {"files": files[6:]})
        self.assertEqual(completed["pin"], sent["pin"])
        extra = [canonical(make("success", 230)).decode()]
        rejected = verify(packed(self.first, "shift_supply") | {"files": extra})
        self.assertEqual(rejected["reason"], "UNREGISTERED_TICKET")
        issued = verify(packed(self.full, "shift_extend") | {"files": extra})
        self.assertNotEqual(issued["register_pin"], sent["register_pin"])
        self.assertTrue(issued["changes"]["extended"])
        compare = packed(strict(issued["batch"].encode()), "shift_compare")
        delta = verify(compare | {"prior": sent["batch"], "prior_pin": sent["pin"],
                                  "prior_register_pin": sent["register_pin"]})
        self.assertEqual(delta["changes"], issued["changes"])

    def test_sheet_answer_and_example_guess_are_distinct(self):
        response = verify(packed(self.full, "shift_review"))
        worksheet = strict(response["worksheet"].encode())
        self.assertEqual(worksheet["batch_sha256"], digest(self.full))
        self.assertEqual(response["audit"]["matched_flags"], 3)
        reply = known_reply(self.full)
        received = packed(self.full, "shift_grade") | {"reply": canonical(reply).decode(), "reply_pin": digest(reply)}
        checked = verify(received)
        self.assertEqual(checked["file_sha256"], digest(reply))
        self.assertTrue(checked["grade"]["matched"])
        self.assertEqual(checked["grade"]["pending"], 3)
        self.assertEqual(verify(received | {"reply_pin": "0" * 64})["reason"], "WRONG_REPLY")
        self.assertEqual(verify(received | packed(self.first, "shift_grade"))["reason"], "STALE_REPLY")

    def test_no_server_paths_network_or_unverified_subset(self):
        original = packed(self.first, "shift_check")
        held = deepcopy(self.first)
        held["report"]["status"] = "CHECKED"
        for obj in ({"op": "shift_live"}, original | {"path": "x"}, original | {"sdk_python": "x"},
                    original | {"register_pin": "0" * 64}, original | {"raw": original["raw"] + " "},
                    packed(held, "shift_check"), {"op": "shift_send", "files": ["missing"]},
                    {"op": "shift_send", "files": ["{}"] * 25}):
            self.assertEqual(verify(obj)["status"], "REJECTED")

    def test_max_file_count_and_maximum_sized_rows(self):
        files = []
        for n in range(shift.MAX_FILES):
            source = sample("success", n)
            first = source["receipts"][0]
            source["receipts"] = [first | {"ref": f"REF-{r}"} for r in range(12)]
            files.append(canonical(ticket.issue(source)).decode())
        sent = verify({"op": "shift_send", "files": files})
        self.assertEqual(sent["status"], "RECOMPUTED")
        batch = strict(sent["batch"].encode())
        self.assertEqual(batch["report"]["pending"], 24)
        self.assertEqual(verify(packed(batch, "shift_review"))["status"], "RECOMPUTED")
