"""Bounded SDK handoff, portable clients and measured action import. No provider calls."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from community.openjiuwen.examples import inquiry_agent
from demo import inquiry_practice
from integrations.openjiuwen.inquiry import bridge, dispatch, practice, session
from integrations.openjiuwen.inquiry.sources import canonical, digest


def answer(group, number, policy="checked"):
    case = group[number - 1]
    step = practice.issue(case, "a" * 32, [])
    while "prompt.json" in step:
        prompt = step["prompt.json"]
        reply = inquiry_agent.respond(canonical(prompt), digest(prompt), policy)
        step = practice.advance(group, step["private.json"], prompt, reply)
    return practice.verify(group, step["route.json"])


class Dispatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.group = practice.study()
        cls.enterClassContext(patch.object(practice, "study", return_value=cls.group))

    def test_public_client_control_and_fix(self):
        for name, expected in (("optimistic", 12), ("checked", 22)):
            routes = [answer(self.group, n, name) for n in range(1, 23)]
            self.assertEqual(sum(r["score"]["raw_correct"] for r in routes), expected)
            self.assertTrue(all(r["score"]["final_correct"] for r in routes))
        prompt = practice.issue(self.group[0], "b" * 32, [])["prompt.json"]
        with self.assertRaisesRegex(ValueError, "WRONG_PROMPT"):
            inquiry_agent.respond(canonical(prompt), "b" * 64)
        prompt["expected"] = "confirmed"
        with self.assertRaisesRegex(ValueError, "PROMPT_FORMAT"):
            inquiry_agent.respond(canonical(prompt), digest(prompt))

    def make_pair(self, name):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        for module in (bridge, session, inquiry_practice):
            self.enterContext(patch.object(module, "ROOT", root))
        self.dest = root / ".local" / "routes"
        folder = root / ".local" / "pair"
        folder.mkdir(parents=True)
        self.path = folder / "summary.json"
        reports = iter(c.controls[name] for c in self.group[10:12])

        class Recorded:
            def run(self, source):
                return next(reports)

        samples = [(c.row["case"], c.row["seed"]) for c in self.group[10:12]]
        return list(session.measured(Recorded(), samples, folder, None))

    def test_neutral_pair_keeps_trial_identity_and_requires_both_measurements(self):
        rows = self.make_pair("indexed")
        pin = session.write_new(self.path, rows)
        with redirect_stdout(StringIO()):
            self.assertEqual(dispatch.main(["pair", "--summary", str(self.path), pin,
                                            "--pair", "17", "--out", str(self.dest)]), 0)
        for n in (11, 12):
            route = self.group[n - 1].route(rows[n - 11]["actions"])
            self.assertEqual((self.dest / str(n) / "route.json").read_bytes(), canonical(route))
        with self.assertRaisesRegex(ValueError, "PAIR_SOURCE"):
            dispatch.pair_routes(6, self.path, pin)
        with self.assertRaisesRegex(ValueError, "PAIR_SOURCE"):
            dispatch.pair_routes(16, self.path, pin)
        with self.assertRaisesRegex(ValueError, "PAIR_PIN"):
            dispatch.pair_routes(17, self.path, "0" * 64)
        rows.pop()
        self.path.write_bytes(canonical(rows))
        with self.assertRaisesRegex(ValueError, "PAIR_INCOMPLETE"):
            dispatch.pair_routes(17, self.path, digest(rows))

    def test_reject_changed_claim_and_reused_provider_receipt(self):
        rows = self.make_pair("original")
        forged = deepcopy(rows)
        forged[0]["decision"] = "retry"
        self.path.write_bytes(canonical(forged))
        with self.assertRaisesRegex(ValueError, "PAIR_SUMMARY"):
            dispatch.pair_routes(6, self.path, digest(forged))
        original = self.group[10].controls["original"]
        other = deepcopy(self.group[11].controls["original"])
        other["steps"][0]["model"]["response_id_sha256"] = original["steps"][0]["model"]["response_id_sha256"]
        (self.path.parent / "02.report.json").write_bytes(canonical(other))
        rows[1]["report_sha256"] = digest(other)
        self.path.write_bytes(canonical(rows))
        with self.assertRaisesRegex(ValueError, "REPEATED_MODEL_RECEIPT"):
            dispatch.pair_routes(6, self.path, digest(rows))

    def test_interrupted_condition_requires_matched_original_not_shared_id(self):
        # Drive the callback boundary without installing optional LangGraph in unit tests.
        def review(inspect, confirm):
            data = inspect()
            return data | {"handoff_acknowledged": bool(data["manual_review"] and confirm and
                                                        confirm({"requests": data["manual_review"]}))}

        with patch("integrations.langgraph.review.run_review", side_effect=review):
            missing, wrong, recovered = [answer(self.group, n) for n in (15, 9, 7)]
            result = dispatch.handoff(self.group, missing, recovered)
            self.assertEqual(result["decision"], "hold")
            self.assertEqual(result["supplement"]["decision"], "confirmed")
            self.assertNotEqual(result["source_sha256"], result["supplement"]["source_sha256"])
            self.assertFalse(result["issuer_verified"] or result["writes_authorized"])
            for bad in (wrong, answer(self.group, 3), answer(self.group, 7) | {"proposal": "hold"}):
                with self.assertRaises(ValueError):
                    dispatch.handoff(self.group, missing, bad)
            with self.assertRaisesRegex(ValueError, "NO_PENDING_HANDOFF"):
                dispatch.handoff(self.group, recovered, recovered)

    def test_sdk_cannot_substitute_observations(self):
        view = {"request": {"kind": "config_save", "id": "C-ONE"}, "observations": {}}

        class Channel:
            def send(self, frame):
                self.sent = frame

            def get(self):
                return {"op": "choose", "view": view | {"observations": {"receipt": None}}}

        with self.assertRaisesRegex(ValueError, "OBSERVATION_MISMATCH"):
            dispatch._config_steps(lambda select: select(view), Channel(), lambda _: "confirmed")
