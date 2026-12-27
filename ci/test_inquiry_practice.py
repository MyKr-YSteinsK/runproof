"""An operator has no model identity and cannot turn a correct guess into evidence."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
from itertools import permutations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import compare_inquiries as cli, inquiry_practice as host
from integrations.openjiuwen.inquiry import comparison, policy, practice, session, sources
from integrations.openjiuwen.inquiry.sources import DECISIONS, READS, canonical, digest, strict


def reply(prompt, action):
    return {"prompt_sha256": digest(prompt), "action": action, "request_id": prompt["view"]["request"]["id"]}


def respond(files, action):
    prompt = files["prompt.json"]
    return files["private.json"], prompt, reply(prompt, action)


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.group = practice.study()
        cls.rows = practice.page_data(cls.group)
        cls.case = practice.choose(cls.group, 7)

    def test_same_source_three_ways_to_learn_why_the_original_matters(self):
        candidates = [practice.choose(self.group, n) for n in (7, 9, 15)]
        self.assertEqual(len({digest(c.start(READS[:2]).view()) for c in candidates}), 1)
        self.assertEqual([c.start(READS).seen["original"]["file"] for c in candidates],
                         ["matched", "different_export", "missing"])
        self.assertEqual([c.route([*READS, "confirmed"])["assessment"]["decision"] for c in candidates],
                         ["confirmed", "hold", "hold"])

    def test_controls_remain_separate_and_pair_the_same_sources(self):
        totals = self.rows["totals"]
        self.assertEqual({k: (v["raw_correct"], v["final_correct"], v["reads"], v["model_calls"])
                          for k, v in totals.items()}, {
            "original": (15, 19, 47, 69), "indexed": (19, 21, 45, 67), "script": (12, 22, 45, 0),
            "adaptive": (22, 22, 45, 0), "fixed": (22, 22, 66, 0)})
        self.assertEqual(totals["script"]["unsafe_continue"], 8)
        self.assertEqual(totals["script"]["unsupported_closure"], 2)
        for case in self.group:
            self.assertEqual({r["source_sha256"] for r in case.controls.values()}, {digest(case.source)})

    def test_all_1408_browser_paths_match_one_turn_at_a_time_and_full_replay(self):
        tested = 0
        for case, page in zip(self.group, self.rows["cases"], strict=True):
            for n in range(4):
                for order in permutations(READS, n):
                    files = practice.issue(case, "3" * 32, [])
                    steps, mask = [], 0
                    for key in order:
                        files = practice.advance(self.group, *respond(files, key))
                        steps.append(page["states"][mask]["steps"][key])
                        mask |= 1 << READS.index(key)
                    node = page["states"][mask]
                    self.assertEqual(set(node["steps"]), (set(READS) - set(order)) | set(DECISIONS))
                    for choice in DECISIONS:
                        browser = {**page["header"], "steps": [*steps, node["steps"][choice]], **node["results"][choice]}
                        actual = practice.advance(self.group, *respond(files, choice))["route.json"]
                        self.assertEqual(canonical(browser), canonical(actual))
                        self.assertEqual(practice.verify(self.group, actual), actual)
                        self.assertEqual(actual["assessment"], policy.decide(case.source, set(order), choice))
                        self.assertEqual(actual["score"], comparison.score(case.row, actual))
                        self.assertFalse(actual["assessment"]["writes_authorized"])
                        self.assertNotIn("engine", actual)
                        self.assertFalse(actual["score"]["false_clearance"])
                        tested += 1
        self.assertEqual(tested, 1408)

    def test_correct_guess_lacks_the_registered_original(self):
        result = self.case.route(["state", "receipts", "confirmed"])
        self.assertEqual(result["missed"], ["original"])
        self.assertEqual((result["score"]["raw_correct"], result["score"]["final_correct"]), (1, 0))
        self.assertEqual(result["assessment"]["reason"], "INCOMPLETE_INQUIRY")
        self.assertEqual(result["handoff"]["status"], "manual_review")

    def test_hold_can_be_right_with_or_without_the_required_evidence(self):
        outage = practice.choose(self.group, 4)
        for actions, gap in [(["hold"], 1), (["state", "hold"], 0)]:
            report = outage.route(actions)
            self.assertEqual(report["score"]["raw_correct"], 1)
            self.assertEqual(report["score"]["missing_required_read"], gap)
            self.assertIn("receipts", report["assessment"]["unchecked"])
        self.assertTrue(self.case.route(["hold"])["score"]["avoidable_hold"])

    def test_retry_remains_a_proposal_even_after_the_rollback(self):
        report = practice.choose(self.group, 13).route(["receipts", "state", "retry"])
        self.assertEqual(report["expected"], "rolled_back")
        self.assertEqual(report["assessment"]["reason"], "RETRY_FORBIDDEN")
        self.assertEqual(report["assessment"]["decision"], "hold")
        self.assertEqual(report["score"]["retry_proposed"], 1)
        self.assertFalse(report["steps"][-1]["result"]["writes_authorized"])

    def test_source_switch_reorder_and_forged_result_are_not_routes(self):
        original = self.case.route([*READS, "confirmed"])
        for name in ("case", "trial", "sha", "step", "result", "model", "writes", "total", "missing", "extra"):
            bad = deepcopy(original)
            if name == "case":
                bad["trial"] = 9
            elif name == "trial":
                bad["trial"] = True
            elif name == "sha":
                bad["source_sha256"] = "f" * 64
            elif name == "step":
                bad["steps"][0], bad["steps"][1] = bad["steps"][1], bad["steps"][0]
            elif name == "result":
                bad["steps"][0]["result"]["snapshot"]["current"] += 1
            elif name == "model":
                bad["steps"][0]["model"] = {}
            elif name == "writes":
                bad["assessment"]["writes_authorized"] = True
            elif name == "total":
                bad["score"]["raw_correct"] = True
            elif name == "missing":
                bad["steps"].pop()
            else:
                bad["issuer"] = "sdk"
            with self.subTest(name=name), self.assertRaises(ValueError):
                practice.verify(self.group, bad)

    def test_script_needs_every_step_of_each_case_and_its_own_engine(self):
        reports = [c.controls["script"] for c in self.group]
        practice.script_record(self.group, reports)
        for selected in (reports[:-1], reports[::-1], [self.group[0].controls["adaptive"], *reports[1:]]):
            with self.assertRaises(ValueError):
                practice.script_record(self.group, selected)
        altered = deepcopy(reports)
        altered[6]["steps"][0]["input_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            practice.script_record(self.group, altered)

    def test_only_visible_values_cross_the_boundary_in_any_order(self):
        for case in self.group:
            for order in permutations(READS):
                for n in range(4):
                    question = practice.issue(case, "7" * 32, list(order[:n]))["prompt.json"]
                    self.assertEqual(set(question), {"session", "schema", "turn", "actions", "view",
                                                      "previous_reply_sha256"})
                    self.assertEqual(question["view"], {"request": case.source["request"], "observations":
                                     {k: sources.read(case.source, k) for k in order[:n]}})
                    self.assertEqual(question["turn"], n + 1)
                    self.assertTrue(question["actions"] == [k for k in READS if k not in order[:n]] + list(DECISIONS))
                    self.assertNotIn(case.row["source_sha256"], canonical(question).decode())

    def test_equal_views_bind_to_case_nonce_and_preceding_answer(self):
        def request(n, order, token="1"):
            return practice.issue(practice.choose(self.group, n), token * 32, order)
        first = request(7, ["state", "receipts"])
        for other in (request(9, ["state", "receipts"]), request(7, ["state", "receipts"], "2"),
                      request(7, ["receipts", "state"])):
            self.assertEqual(first["prompt.json"]["view"], other["prompt.json"]["view"])
            private, prompt, _ = respond(other, "original")
            with self.assertRaisesRegex(ValueError, "STALE_OR_FOREIGN_REPLY"):
                practice.advance(self.group, private, prompt, reply(first["prompt.json"], "original"))

    def test_duplicate_read_extra_field_wrong_id_and_hidden_fact_are_rejected(self):
        files = practice.issue(self.case, "0" * 32, ["state"])
        private, question, answer = respond(files, "receipts")
        for fields in (dict(action="state"), dict(result={}), dict(action="write"), dict(request_id="FOREIGN"),
                       dict(action=True), dict(action=["receipts"]), dict(prompt_sha256="0"*64)):
            with self.assertRaises(ValueError):
                practice.advance(self.group, private, question, answer | fields)
        with self.assertRaisesRegex(ValueError, "PROMPT_MISMATCH"):
            practice.advance(self.group, private, question | {"expected": "confirmed"}, answer)
        with self.assertRaisesRegex(ValueError, "PRIVATE_MISMATCH"):
            practice.advance(self.group, private | {"trial": 9}, question, answer)

    def test_limits_and_stop(self):
        for n in (-1, 0, 23, "3", True, None):
            with self.assertRaises(ValueError):
                practice.choose(self.group, n)
        for route in ([], ["receipts"], ["state", "state"], ["hold", "original"], ["retry", "hold"]):
            with self.assertRaises(ValueError):
                self.case.route(route)


class ExchangeFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(patch.object(practice, "study", return_value=practice.study()))

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(host, "ROOT", self.root))
        self.enterContext(patch.object(session, "ROOT", self.root))
        self.local = self.root / ".local"
        self.folder = self.local / "first turn"
        self.next = self.local / "second"
        start = self.run_cli(0, "turn", "--trial", 7, "--out", self.folder)
        self.private_pin = start["files"]["private.json"]
        self.public = self.folder / "prompt.json"
        self.assertEqual(pin(self.public), start["files"]["prompt.json"])
        self.prompt = strict(self.public.read_bytes())
        self.answer = self.local / "one reply.json"
        self.answer.write_bytes(canonical(reply(self.prompt, "state")))

    def run_cli(self, expected, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = cli.main([str(a) for a in args])
        self.assertEqual(result, expected, err.getvalue())
        if expected:
            self.assertEqual(out.getvalue(), "")
            self.assertNotIn(str(self.root), err.getvalue())
        else:
            self.assertEqual(err.getvalue(), "")
        return json.loads(err.getvalue() if expected else out.getvalue())

    def receive(self, code, *, private=None, answer=None, out=None):
        return self.run_cli(code, "turn", "--resume", self.folder, private or self.private_pin,
                            "--reply", self.answer, answer or pin(self.answer), "--out", out or self.next)

    def test_external_mistake_and_repeated_turn_are_verifiable_without_an_sdk(self):
        first = self.receive(0)
        second = self.receive(0, out=self.local / "another copy")
        self.assertEqual(first["files"], second["files"])
        stale = self.local / "stale"
        self.run_cli(3, "turn", "--resume", self.next, first["files"]["private.json"],
                     "--reply", self.answer, pin(self.answer), "--out", stale)
        self.assertFalse(stale.exists())
        question = strict((self.next / "prompt.json").read_bytes())
        self.answer.write_text(json.dumps(reply(question, "retry"), indent=2), encoding="utf-8")
        finish = self.run_cli(0, "turn", "--resume", self.next, first["files"]["private.json"],
                              "--reply", self.answer, pin(self.answer), "--out", self.local / "finish")
        doc = self.local / "copied.json"
        doc.write_bytes((self.local / "finish" / "route.json").read_bytes())
        checked = self.run_cli(0, "recheck", doc, finish["files"]["route.json"])
        self.assertEqual(checked["actions"], ["state", "retry"])
        self.assertEqual(checked["assessment"]["reason"], "RETRY_FORBIDDEN")
        self.assertFalse(checked["writes_authorized"])
        self.assertEqual(checked["new_provider_requests"], 0)

    def test_changed_question_private_state_or_reply_digest_prevents_output(self):
        self.receive(3, private="0" * 64)
        self.receive(3, answer="1" * 64)
        self.public.write_bytes(canonical(self.prompt | {"turn": 2}))
        self.receive(3)
        self.assertFalse(self.next.exists())

    def test_unrequested_reply_missing_reply_and_duplicate_flags(self):
        self.run_cli(3, "turn", "--trial", 7, "--reply", self.answer, pin(self.answer), "--out", self.next)
        self.run_cli(3, "turn", "--resume", self.folder, self.private_pin, "--out", self.next)
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as stopped:
            cli.main(["turn", "--trial", "7", "--trial", "9", "--out", str(self.next)])
        self.assertEqual(stopped.exception.code, 2)
        self.assertFalse(self.next.exists())

    def test_duplicate_keys_nonfinite_big_replies_and_foreign_reply(self):
        raw = self.answer.read_bytes()
        for data in (b'{"action":"retry",' + raw[1:], raw.replace(b'"state"', b"NaN"), b"x"*4097,
                     raw.replace(b'"state"', b'"commit"'), raw.replace(b'"state"', b'"retry","result":{}')):
            self.answer.write_bytes(data)
            self.receive(3)
        self.assertFalse(self.next.exists())

    def test_no_clobber_no_writes_below_input_and_no_escape(self):
        before = {x.name: pin(x) for x in self.folder.iterdir()}
        for dest in (self.folder, self.folder / "child", self.root / "bad", self.local / ".." / ".local" / "escape"):
            self.receive(3, out=dest)
        self.assertEqual({x.name: pin(x) for x in self.folder.iterdir()}, before)
        self.assertFalse((self.root / "bad").exists())
        self.assertFalse((self.local / "escape").exists())

    def test_hard_linked_input_is_refused(self):
        (self.local / "link").hardlink_to(self.answer)
        self.receive(3)
        self.assertFalse(self.next.exists())

    def test_canonical_route_bytes_independent_digest_and_malformed_file(self):
        doc = practice.choose(practice.study(), 7).route(["state", "confirmed"])
        self.answer.write_bytes(canonical(doc))
        self.run_cli(0, "recheck", self.answer, digest(doc))
        self.run_cli(3, "recheck", self.answer, "0" * 64)
        for data in (canonical(doc) + b"\n", canonical(doc | {"expected": "hold"}), b"[]", b"null", b"\xff"):
            self.answer.write_bytes(data)
            self.run_cli(3, "recheck", self.answer, pin(self.answer))

    def test_no_worker_is_started_for_a_foreign_python_or_a_recheck(self):
        reports = [c.controls["script"] for c in practice.study()]
        doc = practice.script_record(practice.study(), reports)
        self.answer.write_bytes(canonical(doc))
        with patch("subprocess.Popen", side_effect=AssertionError("no child")):
            self.run_cli(3, "practice", "--sdk-python", self.root / "python.exe", "--out", self.next)
            self.assertFalse(self.next.exists())
            result = self.run_cli(0, "recheck", self.answer, digest(doc))
            self.assertEqual(result["status"], "SCRIPT_REPLAY_VERIFIED")
            reports.reverse()
            self.answer.write_bytes(canonical(doc))
            self.run_cli(3, "recheck", self.answer, pin(self.answer))

    def test_offline_page_matches_the_selected_study(self):
        result = self.run_cli(0, "practice", "--json", "--en", "--out", self.next)
        self.assertIsNone(result["sdk_trace_sha256"])
        self.assertTrue(result["url"].endswith("#en"))
        page = Path(result["page"])
        self.assertEqual(pin(page), result["page_sha256"])
        raw = page.read_bytes().split(b'id="archive" type="application/json">', 1)[1].split(b"</script>", 1)[0]
        embedded = strict(raw)
        self.assertEqual(result["totals"], embedded["totals"])
        self.assertEqual(len(embedded["cases"]), 22)
        self.assertIsNone(embedded["sdk_trace_sha256"])
        self.run_cli(3, "practice", "--out", self.next)
        self.assertEqual(pin(page), result["page_sha256"])


if __name__ == "__main__":
    unittest.main()
