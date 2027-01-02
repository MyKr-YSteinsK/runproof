"""A held proposal is evidence of a stop, never authority to continue a write."""
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
from itertools import permutations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import config_inquiry as cli, evidence_order as order, recovery_cases
from integrations.config_center import inquiry_facts as facts, inquiry_recovery as recovery
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def held(case, actions=("current", "receipt"), proposal="hold"):
    turns = iter([*actions, proposal])
    return facts.run_case(case["intent"], case["snapshot"], select=lambda _: next(turns))


def supplement(case, report, **options):
    return recovery.recover(case["intent"], case["snapshot"], report,
                            report_sha256=digest(report), extra_reads=1, **options)


class Recovery(unittest.TestCase):
    def test_paired_observations_require_the_same_next_read_even_when_answers_differ(self):
        cases = recovery_cases.cases()
        for i in (0, 2, 4, 6):
            for keys in (("current", "receipt"), ("receipt", "current")):
                observations, outcomes = [], []
                for item in cases[i:i + 2]:
                    report = held(item, keys)
                    with patch.object(recovery, "_plan", wraps=recovery._plan) as plan:
                        result = supplement(item, report)
                    request, seen, proposal, allowance = plan.call_args.args
                    self.assertEqual(set(seen), set(keys))
                    self.assertEqual(set(request), {"id", "kind", "before", "desired"})
                    self.assertEqual((proposal, allowance), ("hold", 1))
                    observations.append(seen)
                    self.assertEqual(result["read"], "history")
                    self.assertEqual(result["decision"], item["expected"])
                    outcomes.append(result["decision"])
                self.assertEqual(*observations)
                self.assertNotEqual(*outcomes)

    def test_each_missing_source_can_be_filled_without_rewriting_the_agent(self):
        for item in recovery_cases.cases():
            for prefix in permutations(facts.READS, 2):
                original = held(item, prefix)
                saved = canonical(original)
                result = supplement(item, original)
                self.assertEqual(canonical(result["original"]), saved)
                self.assertEqual(canonical(original), saved)
                self.assertFalse(result["writes_authorized"])
                self.assertEqual(result["decision"], item["expected"])
                if result["read"]:
                    tail = result["continuation"]
                    self.assertEqual(tail["steps"][:2], original["steps"][:2])
                    self.assertEqual(set(s["action"] for s in tail["steps"][:-1]), set(facts.READS))
                    self.assertEqual(tail["steps"][2]["action"], result["read"])
                    self.assertFalse(tail["writes_authorized"])
                else:
                    self.assertEqual(result["reason"], "OBSERVED_CONFLICT")
                    self.assertIsNone(result["continuation"])

    def test_unavailable_history_is_not_observed_absence(self):
        item = recovery_cases.cases()[0]
        report = held(item)
        intent, snapshot = item["intent"], item["snapshot"]
        self.assertEqual(supplement(item, report)["finding"], "HISTORY_ABSENT")
        missing = supplement(item, report, unavailable=["history"])
        self.assertEqual((missing["finding"], missing["decision"]), ("UNAVAILABLE", "hold"))
        self.assertIsNone(missing["continuation"])
        denied = recovery.recover(intent, snapshot, report, report_sha256=digest(report))
        self.assertEqual((denied["read"], denied["reason"], denied["decision"]), (None, "NO_BUDGET", "hold"))
        for amount in (-1, True, 2, "1"):
            with self.assertRaisesRegex(ValueError, "READ_BUDGET"):
                recovery.recover(intent, snapshot, report, report_sha256=digest(report), extra_reads=amount)

    def test_no_extra_read_after_block_or_when_one_more_cannot_help(self):
        item = recovery_cases.cases()[0]
        for actions, proposal, reason in [((), "hold", "TOO_MANY_GAPS"), (("current",), "hold", "TOO_MANY_GAPS"),
                                          (facts.READS, "hold", "COMPLETE"),
                                          (("receipt", "current"), "rolled_back", "NOT_HELD"),
                                          (("receipt", "current"), "retry", "NOT_HELD")]:
            result = supplement(item, held(item, actions, proposal))
            self.assertEqual((result["read"], result["reason"], result["decision"]), (None, reason, "hold"))
        for item in recovery_cases.cases()[-3:]:
            self.assertEqual(supplement(item, held(item))["reason"], "OBSERVED_CONFLICT")

    def test_pin_snapshot_and_host_result_are_independently_checked(self):
        item, other = recovery_cases.cases()[:2]
        intent, snap = item["intent"], item["snapshot"]
        original = held(item)
        bundle = supplement(item, original)
        options = dict(report_sha256=digest(original), extra_reads=1)
        self.assertEqual(recovery.verify(intent, snap, bundle, **options), bundle)
        for key, value in (("decision", "confirmed"), ("extra_reads", 0), ("read", "current"),
                           ("writes_authorized", True), ("continuation", None)):
            with self.assertRaises(ValueError):
                recovery.verify(intent, snap, bundle | {key: value}, **options)
        with self.assertRaises(ValueError):
            recovery.verify(intent, snap, bundle, report_sha256=digest(original))
        with self.assertRaises(ValueError):
            recovery.recover(intent, snap, original, report_sha256="0" * 64)
        with self.assertRaises(ValueError):
            supplement(other, original)
        changed = deepcopy(original)
        changed["steps"][1]["result"]["rollback"] = False
        with self.assertRaises(ValueError):
            supplement(item, changed)

    def test_new_model_cohort_replays_and_preserves_the_blocked_commit(self):
        with patch.object(order.wire.api, "_configured_sender", side_effect=AssertionError):
            rows = order.command({"order": True, "cohort": "recovery"})["rows"]
        self.assertEqual(len(rows), 12)
        self.assertEqual(sum(row["routes"]["deepseek"]["requests"] for row in rows), 38)
        self.assertEqual(sum(row["rescue"]["blind_reads"] for row in rows), 9)
        self.assertEqual([r["id"] for r in rows if r["rescue"]["read"]], [1, 2, 3, 4, 5, 6])
        self.assertEqual([r["id"] for r in rows if r["rescue"]["decision"] != r["routes"]["deepseek"]["decision"]],
                         [1, 4, 5])
        self.assertTrue(all(r["rescue"]["decision"] == r["expected"] for r in rows))
        self.assertTrue(rows[8]["routes"]["deepseek"]["blocked"])
        self.assertEqual(rows[8]["rescue"]["reason"], "NOT_HELD")
        for row in rows:
            request = {"order": "trace", "source_sha256": row["source_sha256"], "id": row["id"]}
            trace = order.command(request)
            self.assertEqual(trace["sha256"], sha256(trace["raw"].encode()).hexdigest())
            self.assertEqual(strict(trace["raw"].encode())["source_sha256"], row["source_sha256"])
            with self.assertRaises(ValueError):
                order.command(request | {"id": row["id"] % 12 + 1})
        with self.assertRaises(ValueError):
            order.command({"order": True, "cohort": "live"})

    def test_cli_roundtrip_requires_matching_bytes_and_policy(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(cli.case, "ROOT", root))
        dest = root / ".local"
        dest.mkdir()
        item = recovery_cases.cases()[0]
        args = ["recover"]

        def write(name, value):
            path = dest / (name + ".json")
            path.write_bytes(canonical(value))
            return [str(path), digest(value)]

        for role in ("intent", "snapshot", "report"):
            args += ["--" + role, *write(role, item[role] if role in item else held(item))]

        def call(expected, *opts):
            output = StringIO()
            with redirect_stdout(output):
                code = cli.main(args + list(opts))
            self.assertEqual(code, expected, output.getvalue())
            return json.loads(output.getvalue())

        self.assertEqual(call(2)["reason"], "NO_BUDGET")
        args.extend(["--extra-reads", "1"])
        self.assertEqual(call(2, "--unavailable", "history")["finding"], "UNAVAILABLE")
        folder = dest / "saved"
        result = call(0, "--out", str(folder))
        self.assertEqual(result["decision"], "rolled_back")
        check = ["--check", str(folder / "recovery.json"), result["recovery_sha256"]]
        self.assertTrue(call(0, *check)["rechecked"])
        call(3, "--out", str(folder))
        call(3, "--unavailable", "history", *check)
        old = Path(args[2]).read_bytes()
        Path(args[2]).write_bytes(old + b"\n")
        call(3, *check)
        args[3] = sha256(old + b"\n").hexdigest()
        call(3, *check)
