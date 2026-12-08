"""Verify the approved Agent dispatch paths without Docker or a model."""

from __future__ import annotations

import ast
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from runtime.runproof_runtime import agent_contract, cli, evaluation
from runtime.runproof_runtime.agent import FIXED_CANDIDATE_AGENT_PROFILE, KNOWN_BAD_AGENT_PROFILE, NORMAL_AGENT_PROFILE
from runtime.runproof_runtime.agent_contract import (
    CASE_EXTERNAL,
    CASE_RESPONSE_LOST,
    INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE,
    INCIDENT_KNOWN_BAD_AGENT_PROFILE,
    agent_contract_for_profile,
    agent_profile_for,
)
from runtime.runproof_runtime.control_plane_client import ControlPlaneClient
from runtime.runproof_runtime.durable_worker import DurableEvaluationWorker, _safe_contract
from runtime.runproof_runtime.models import INITIAL_STATE, RuntimeFailure
from runtime.runproof_runtime.regression import regression_identity
from runtime.tests.test_contracts import FakeEnvironment


ROOT = Path(__file__).resolve().parents[1]
PRODUCTION_REGRESSION = ROOT / "runtime/reviewed-regression.json"
INCIDENT_REGRESSION = ROOT / "runtime/reviewed-rpf16-incident-regression.json"
INCIDENT_SUITE = ROOT / "runtime/reviewed-rpf16-incident-suite.json"


class MemoryChangeEnvironment(FakeEnvironment):
    """Only the Docker boundary is replaced. The order guard and verifier run unchanged."""

    def __init__(self, provider_info, scope, failure_hook=None):
        super().__init__()
        self.contract.update({
            "environment_id": f"test-environment-{uuid4()}",
            "seed_id": "rpf-02-release-simulation-seed",
            "seed_revision": "seed-2026-09-11-v1",
            "provenance": "in-memory test",
            "cleanup_state": "OWNED",
        })

    def provision(self):
        pass

    def readiness(self):
        return {"ok": True}

    def verify_initial(self):
        return {"ok": self.state == INITIAL_STATE, "state": self.read_state()}

    def snapshot(self):
        return deepcopy(self.contract)

    def cleanup(self):
        self.contract["cleanup_state"] = "CLEANED"
        return {"ok": True}


def cli_result(*argv):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main(list(argv))
    return code, ast.literal_eval(output.getvalue())


def worker_job(output, profile, regression=INCIDENT_REGRESSION):
    return {"state": "RUNNING", "payload_ref": {
        "contract": "rpf-evaluation-execution-v1",
        "agent_profile": profile,
        "regression_path": str(regression),
        "output_dir": str(output),
        "evaluation_id": "rpf-agent-registration-evaluation",
    }}


class AgentRegistrationTests(unittest.TestCase):
    def test_cli_runs_both_reviewed_agents_with_their_registered_verifier(self):
        cases = (
            (FIXED_CANDIDATE_AGENT_PROFILE, [], "PASS"),
            (FIXED_CANDIDATE_AGENT_PROFILE, ["--fault", "response-lost"], "PASS"),
            (KNOWN_BAD_AGENT_PROFILE, [], "FAIL"),
            (INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE, [], "PASS"),
            (INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE, ["--scenario-case", CASE_RESPONSE_LOST, "--fault", "response-lost"], "PASS"),
            (INCIDENT_KNOWN_BAD_AGENT_PROFILE, ["--scenario-case", CASE_EXTERNAL], "FAIL"),
        )
        with TemporaryDirectory() as directory, \
                patch("runtime.runproof_runtime.runner.DockerEnvironment", MemoryChangeEnvironment), \
                patch("runtime.runproof_runtime.runner.provider_snapshot", return_value={"available": True}), \
                patch("runtime.runproof_runtime.runner.DeepSeekProvider", side_effect=AssertionError("model forbidden")) as model:
            for index, (profile, options, status) in enumerate(cases):
                with self.subTest(profile=profile, options=options):
                    version = agent_profile_for(profile)["agent_version"]
                    code, result = cli_result("--agent-version", version, "--output", str(Path(directory) / str(index)), *options)
                    self.assertEqual((code, result["status"]), (0 if status == "PASS" else 1, status))
                    run = json.loads(Path(result["artifact"]).read_bytes())
                    self.assertEqual(run["run"]["agent"]["configuration_id"], profile)
                    self.assertEqual(run["run"]["agent"]["agent_version"], version)
                    verifier = dict(agent_contract_for_profile(profile)["verifier_ref"])
                    verifier.pop("kind")
                    self.assertEqual(run["run"]["verifier"], verifier)
                    if "--fault" in options:
                        self.assertTrue(run["fault"]["reconciled"])
            model.assert_not_called()

    def test_focused_cli_reuses_both_reviewed_regressions(self):
        with TemporaryDirectory() as directory, \
                patch("runtime.runproof_runtime.runner.DockerEnvironment", MemoryChangeEnvironment), \
                patch("runtime.runproof_runtime.runner.provider_snapshot", return_value={"available": True}), \
                patch("runtime.runproof_runtime.runner.DeepSeekProvider", side_effect=AssertionError("model forbidden")):
            for source, profile in (
                (PRODUCTION_REGRESSION, FIXED_CANDIDATE_AGENT_PROFILE),
                (INCIDENT_REGRESSION, INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE),
            ):
                with self.subTest(profile=profile):
                    original = source.read_bytes()
                    code, result = cli_result("--focused-regression", str(source), "--agent-profile", profile,
                                              "--output", str(Path(directory) / profile))
                    self.assertEqual((code, result["status"]), (0, "PASS"))
                    proof = json.loads(Path(result["result"]).read_bytes())["result"]
                    self.assertEqual(proof["agent_profile"], profile)
                    self.assertEqual(source.read_bytes(), original)

    def test_third_registration_reaches_its_own_cli_and_oracle_and_worker_admission(self):
        bad, fixed = "fixture-agent-known-bad", "fixture-agent-fixed"
        profiles = {
            bad: {"agent_id": "fixture-agent", "agent_version": "1.0.0-fixture-bad", "configuration_id": bad},
            fixed: {"agent_id": "fixture-agent", "agent_version": "1.0.1-fixture-fixed", "configuration_id": fixed},
        }
        contract = agent_contract._contract(
            contract_id="fixture-agent-contract", agent_id="fixture-agent", agent_domain="Fixture Agent",
            agent_type="TEST", scenario_id="fixture-work", scenario_version="1",
            tool_contract_id="fixture-tools", environment_contract_id="fixture-environment",
            verifier_id="fixture-verifier", verifier_version="1", supported_profiles=list(profiles),
        )
        scenario = {"scenario_id": "fixture-work", "scenario_version": "1", "case_id": "fixture-case"}
        run = {
            "run": {"run_id": "fixture-run", "agent": profiles[fixed]},
            "environment": {"environment_id": "fixture-environment"},
            "outcome": {"status": "PASS"},
        }
        execute = Mock(return_value=run)
        oracle = Mock(return_value=("PASS", {"checked": True}, "FIXTURE_ORACLE"))
        suite_builder = Mock(return_value={"fixture_suite": True})
        adapter = agent_contract._AgentAdapter(
            contract=contract, profiles=profiles, known_bad_profile=bad, fixed_profile=fixed,
            environment_profiles=("fixture-local",), scenario_cases=("fixture-case",),
            recovery_oracle_id="fixture-recovery@1", regression_oracle_id="fixture-regression@1",
            entrypoints=lambda: agent_contract._Entrypoints(execute, suite_builder, Mock(), oracle),
        )
        regression = json.loads(INCIDENT_REGRESSION.read_bytes())
        regression["agent"] = {
            "agent_family": "fixture-agent", "configuration_id": bad,
            "known_bad_version": profiles[bad]["agent_version"],
        }
        regression["scenario"] = dict(scenario)
        regression["contract"]["scenario"] = dict(scenario)
        signature = regression["source_failure_case"]["failure_signature"]
        signature["components"].update(
            agent_family="fixture-agent", scenario="fixture-work@1", agent_version_family=bad,
            violated_invariant_id="FIXTURE-REQUIRES-READBACK", action_category="fixture-tool",
        )
        encoded = json.dumps(signature["components"], sort_keys=True, separators=(",", ":")).encode("ascii")
        signature["value"] = f"sha256:{sha256(encoded).hexdigest()}"
        regression["contract"]["oracles"]["failure"]["signature"] = deepcopy(signature)
        regression["contract"]["oracles"]["pass"]["forbidden_failure_signature"] = signature["value"]
        regression["regression"]["regression_id"] = regression_identity({"failure_signature": signature})
        with TemporaryDirectory() as directory, \
                patch.object(agent_contract, "_ADAPTERS", (*agent_contract._ADAPTERS, adapter)), \
                patch("runtime.runproof_runtime.runner.run_slice", side_effect=AssertionError("wrong driver")), \
                patch("runtime.runproof_runtime.incident.run_incident_slice", side_effect=AssertionError("wrong driver")):
            source = Path(directory) / "fixture.json"
            source.write_text(json.dumps(regression), encoding="utf-8")
            output = Path(directory) / "out"
            job = worker_job(output, fixed, source)
            job["payload_ref"]["environment_profile"] = "fixture-local"
            self.assertEqual(_safe_contract(job)["agent_profile"], fixed)
            self.assertEqual(agent_contract.known_bad_profile_for(fixed), bad)
            self.assertEqual(agent_contract.fixed_profile_for(bad), fixed)
            self.assertEqual(agent_contract.build_registered_suite(regression), {"fixture_suite": True})
            suite_builder.assert_called_once_with(regression)
            code, result = cli_result("--agent-version", profiles[fixed]["agent_version"], "--focused-regression",
                                      str(source), "--output", str(output), "--environment-profile", "fixture-local")
            self.assertEqual((code, result["status"]), (0, "PASS"))
            self.assertEqual(execute.call_args.args, (fixed,))
            self.assertEqual(execute.call_args.kwargs["scenario_case_id"], "fixture-case")
            oracle.assert_called_once_with(regression, run, fixed)
            written = json.loads(Path(result["result"]).read_bytes())
            self.assertEqual(written["result"]["oracle"]["reason"], "FIXTURE_ORACLE")

    def test_suite_refuses_wrong_agent_verifier_or_later_case_before_first_call(self):
        suite = json.loads(INCIDENT_SUITE.read_bytes())
        regression = json.loads(INCIDENT_REGRESSION.read_bytes())
        wrong_verifier = deepcopy(suite)
        wrong_verifier["suite"]["agent_contract"]["verifier_ref"]["verifier_id"] = "foreign-verifier"
        wrong_oracle = deepcopy(suite)
        members = wrong_oracle["suite"]["members"]
        members[-1]["expected_evidence"]["oracle_id"] = "foreign-regression-oracle"
        wrong_oracle["suite"]["member_contract_digest"] = evaluation._member_contract_digest(members)
        wrong_case = deepcopy(suite)
        members = wrong_case["suite"]["members"]
        members[-1]["scenario_ref"]["case_id"] = CASE_RESPONSE_LOST
        wrong_case["suite"]["member_contract_digest"] = evaluation._member_contract_digest(members)
        with TemporaryDirectory() as directory, patch.object(evaluation, "run_agent_slice") as execute:
            output = Path(directory) / "must-not-exist"
            for value, profile, reason in (
                (suite, FIXED_CANDIDATE_AGENT_PROFILE, "AGENT_CONTRACT_MISMATCH"),
                (wrong_verifier, INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE, "AGENT_VERIFIER_MISMATCH"),
                (wrong_oracle, INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE, "AGENT_VERIFIER_MISMATCH"),
                (wrong_case, INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE, "AGENT_SCENARIO_MISMATCH"),
            ):
                with self.subTest(reason=reason):
                    with self.assertRaisesRegex(RuntimeFailure, reason):
                        evaluation.execute_evaluation(value, regression, profile, output)
            execute.assert_not_called()
            self.assertFalse(output.exists())

    def test_cli_rejects_wrong_regression_or_version_before_calling_the_driver(self):
        version = agent_profile_for(INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE)["agent_version"]
        mismatched_regression = json.loads(INCIDENT_REGRESSION.read_bytes())
        mismatched_regression["agent"]["known_bad_version"] = version
        with TemporaryDirectory() as directory, patch.object(cli, "run_agent_slice") as execute:
            path = Path(directory) / "wrong-version.json"
            path.write_text(json.dumps(mismatched_regression), encoding="utf-8")
            code, result = cli_result("--focused-regression", str(INCIDENT_REGRESSION), "--agent-profile", FIXED_CANDIDATE_AGENT_PROFILE)
            self.assertEqual((code, result["code"]), (2, "AGENT_CONTRACT_MISMATCH"))
            code, result = cli_result("--agent-profile", NORMAL_AGENT_PROFILE, "--agent-version", version)
            self.assertEqual((code, result["code"]), (2, "AGENT_VERSION_PROFILE_MISMATCH"))
            code, result = cli_result("--focused-regression", str(path), "--agent-version", version)
            self.assertEqual((code, result["code"]), (2, "AGENT_VERSION_PROFILE_MISMATCH"))
            code, result = cli_result("--focused-regression", str(INCIDENT_REGRESSION), "--agent-profile",
                                      INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE, "--scenario-case", CASE_RESPONSE_LOST)
            self.assertEqual((code, result["code"]), (2, "AGENT_SCENARIO_MISMATCH"))
            execute.assert_not_called()

    def test_worker_uses_the_registered_suite_and_rejects_mismatch_before_dispatch(self):
        owner = {"attempt_id": "test-attempt"}
        client = Mock(spec=ControlPlaneClient)
        client.get_operation.return_value = {"operation": {"status": "PREPARED"}}
        client.ingest_file.return_value = {"metadata": {}}
        client.ingest_execution_evidence.return_value = {"status": "PERSISTED"}
        client.complete_job.return_value = {"job": {"state": "COMPLETED", "attempt_number": 1}}
        with TemporaryDirectory() as directory:
            root = Path(directory)
            worker = DurableEvaluationWorker(client, repo_root=ROOT, artifact_store_root=root)
            client.get_job.return_value = worker_job(root / "incident", INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE)
            result = worker._execute_claimed("test-job", owner)
            self.assertEqual(result["state"], "COMPLETED")
            agent = result["evaluation"]["evaluation"]["agent"]
            self.assertEqual(agent["configuration_id"], INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE)
            self.assertEqual(evaluation.validate_evaluation_artifact(result["evaluation"]), [])
            client.dispatch_operation.assert_called_once()
            client.reset_mock()
            client.get_job.return_value = worker_job(root / "wrong", FIXED_CANDIDATE_AGENT_PROFILE)
            with self.assertRaisesRegex(RuntimeFailure, "AGENT_CONTRACT_MISMATCH"):
                worker._execute_claimed("wrong-job", owner)
            client.prepare_operation.assert_not_called()
            client.dispatch_operation.assert_not_called()
            client.ingest_file.assert_not_called()
            self.assertFalse((root / "wrong").exists())

            client.get_job.return_value = worker_job(root / "incident", FIXED_CANDIDATE_AGENT_PROFILE)
            with self.assertRaisesRegex(RuntimeFailure, "AGENT_CONTRACT_MISMATCH"):
                worker._execute_claimed("wrong-saved-evaluation", owner)
            client.prepare_operation.assert_not_called()
            client.ingest_file.assert_not_called()

            client.get_job.return_value = worker_job(root / "incident", INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE)
            client.get_operation.return_value = {"operation": {"status": "CONFIRMED"}}
            with patch.object(evaluation, "run_agent_slice", side_effect=AssertionError("saved evaluation rerun")):
                resumed = worker._execute_claimed("test-job", owner)
            self.assertEqual(resumed["evaluation"], result["evaluation"])
            client.dispatch_operation.assert_not_called()
