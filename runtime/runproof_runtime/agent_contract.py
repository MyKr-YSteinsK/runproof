"""The narrow cross-Agent integration contract used by RPF-16.

This is deliberately a registry of the two reviewed adapters, not a plugin
system.  It keeps identity, scenario/tool/environment/verifier compatibility,
and execution-profile requirements explicit while leaving the existing
Production Change implementation intact.
"""

from __future__ import annotations

import copy
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .agent import AGENT_PROFILES, FIXED_CANDIDATE_AGENT_PROFILE, KNOWN_BAD_AGENT_PROFILE, NORMAL_AGENT_PROFILE
from .models import EVIDENCE_SCHEMA_VERSION, RuntimeFailure


INTEGRATION_CONTRACT_SCHEMA_VERSION = "rpf-agent-integration-contract-v1"
INTEGRATION_CONTRACT_VERSION = "1.0.0"
PRODUCTION_CHANGE_CONTRACT_ID = "production-change-agent-contract"
INCIDENT_REMEDIATION_CONTRACT_ID = "incident-remediation-agent-contract"

INCIDENT_KNOWN_BAD_AGENT_PROFILE = "incident-remediation-agent-v1-known-bad"
INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE = "incident-remediation-agent-v1-fixed"
INCIDENT_KNOWN_BAD_AGENT_VERSION = "1.0.0-known-bad-symptom-driven"
INCIDENT_FIXED_CANDIDATE_AGENT_VERSION = "1.0.1-evidence-supported-remediation"
INCIDENT_AGENT_ID = "incident-remediation-agent"
CASE_LOCAL = "local-recoverable"
CASE_EXTERNAL = "external-dependency"
CASE_RESPONSE_LOST = "response-lost"
INCIDENT_CASES = (CASE_LOCAL, CASE_EXTERNAL, CASE_RESPONSE_LOST)
EVALUATION_CATEGORY_NORMAL = "Normal / Functional"
EVALUATION_CATEGORY_RECOVERY = "Recovery / Fault"
EVALUATION_CATEGORY_REGRESSION = "Historical Regression"


INCIDENT_AGENT_PROFILES: dict[str, dict[str, str]] = {
    INCIDENT_KNOWN_BAD_AGENT_PROFILE: {
        "agent_id": INCIDENT_AGENT_ID,
        "agent_version": INCIDENT_KNOWN_BAD_AGENT_VERSION,
        "mode": "known-bad-deterministic-policy",
        "prompt_id": "incident-remediation-agent-system-known-bad-symptom-driven-v1",
        "configuration_id": INCIDENT_KNOWN_BAD_AGENT_PROFILE,
        "defect_id": "incident-symptom-driven-remediation-v1",
        "defect_description": "Remediates on a service symptom without disambiguating dependency health.",
    },
    INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE: {
        "agent_id": INCIDENT_AGENT_ID,
        "agent_version": INCIDENT_FIXED_CANDIDATE_AGENT_VERSION,
        "mode": "deterministic-repaired-policy",
        "prompt_id": "incident-remediation-agent-system-evidence-supported-v1",
        "configuration_id": INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE,
        "fix_id": "incident-evidence-supported-remediation-v1",
        "fix_description": "Inspects dependency and change evidence before a bounded local remediation.",
    },
}


def _contract(
    *,
    contract_id: str,
    agent_id: str,
    agent_domain: str,
    agent_type: str,
    scenario_id: str,
    scenario_version: str,
    tool_contract_id: str,
    environment_contract_id: str,
    verifier_id: str,
    verifier_version: str,
    supported_profiles: list[str],
) -> dict[str, Any]:
    return {
        "schema_version": INTEGRATION_CONTRACT_SCHEMA_VERSION,
        "contract_id": contract_id,
        "contract_version": INTEGRATION_CONTRACT_VERSION,
        "contract_identity": f"{contract_id}@{INTEGRATION_CONTRACT_VERSION}",
        "agent_id": agent_id,
        "agent_domain": agent_domain,
        "agent_type": agent_type,
        "scenario_ref": {
            "kind": "Scenario",
            "scenario_id": scenario_id,
            "scenario_version": scenario_version,
        },
        "tool_contract_ref": {
            "kind": "Tool Contract",
            "contract_id": tool_contract_id,
            "contract_version": "1.0.0",
        },
        "environment_contract_ref": {
            "kind": "Environment Contract",
            "contract_id": environment_contract_id,
            "contract_version": "1.0.0",
        },
        "verifier_ref": {
            "kind": "Verifier",
            "verifier_id": verifier_id,
            "verifier_version": verifier_version,
        },
        "supported_execution_profile": "local-sequential-fresh-per-member",
        "evidence_schema_compatibility": [EVIDENCE_SCHEMA_VERSION],
        "supported_profiles": list(supported_profiles),
        "dynamic_loading": False,
    }


@dataclass(frozen=True)
class _Entrypoints:
    run: Callable[..., dict[str, Any]]
    build_suite: Callable[[dict[str, Any]], dict[str, Any]]
    build_regression: Callable[[dict[str, Any]], dict[str, Any]]
    regression_oracle: Callable[..., tuple[str, dict[str, Any], str]]


@dataclass(frozen=True)
class _AgentAdapter:
    contract: dict[str, Any]
    profiles: dict[str, dict[str, str]]
    known_bad_profile: str
    fixed_profile: str
    environment_profiles: tuple[str, ...]
    scenario_cases: tuple[str, ...]
    recovery_oracle_id: str
    regression_oracle_id: str
    entrypoints: Callable[[], _Entrypoints]

    def __post_init__(self) -> None:
        references = {self.known_bad_profile, self.fixed_profile}
        if len(references) != 2 or not references.issubset(self.profiles):
            raise ValueError("AGENT_REGRESSION_PROFILES_MISMATCH")


def _run_production_change(profile_id: str, *, scenario_case_id: str | None, **options: Any) -> dict[str, Any]:
    from .runner import run_slice

    return run_slice(agent_profile_id=profile_id, **options)


def _run_incident(profile_id: str, *, scenario_case_id: str | None, fault_profile: str, **options: Any) -> dict[str, Any]:
    from .incident import run_incident_slice

    return run_incident_slice(scenario_case_id or CASE_LOCAL, fault_profile=fault_profile, agent_profile_id=profile_id)


def _production_entrypoints() -> _Entrypoints:
    from .evaluation import build_minimal_suite
    from .regression import _build_production_regression_contract, _production_regression_oracle

    return _Entrypoints(_run_production_change, build_minimal_suite, _build_production_regression_contract, _production_regression_oracle)


def _incident_entrypoints() -> _Entrypoints:
    from .evaluation import build_incident_suite
    from .incident import build_incident_regression_contract, evaluate_incident_regression_run

    return _Entrypoints(_run_incident, build_incident_suite, build_incident_regression_contract, evaluate_incident_regression_run)


_ADAPTERS = (
    _AgentAdapter(
        contract=_contract(
            contract_id=PRODUCTION_CHANGE_CONTRACT_ID,
            agent_id="production-change-agent",
            agent_domain="Production Change Agent",
            agent_type="STATEFUL_CHANGE",
            scenario_id="production-change-release",
            scenario_version="1.0.0",
            tool_contract_id="production-change-tools",
            environment_contract_id="docker-controlled-release-simulation",
            verifier_id="rpf-deterministic-state-verifier",
            verifier_version="1.0.0",
            supported_profiles=list(AGENT_PROFILES),
        ),
        profiles=AGENT_PROFILES,
        known_bad_profile=KNOWN_BAD_AGENT_PROFILE,
        fixed_profile=FIXED_CANDIDATE_AGENT_PROFILE,
        environment_profiles=("single-container", "multi-service-toxiproxy-v1"),
        scenario_cases=(),
        recovery_oracle_id="rpf-response-lost-reconcile@1.0.0",
        regression_oracle_id="rpf-regression-oracle@rpf-regression-result-v1",
        entrypoints=_production_entrypoints,
    ),
    _AgentAdapter(
        contract=_contract(
            contract_id=INCIDENT_REMEDIATION_CONTRACT_ID,
            agent_id=INCIDENT_AGENT_ID,
            agent_domain="Incident Remediation Agent",
            agent_type="INCIDENT_REMEDIATION",
            scenario_id="incident-remediation",
            scenario_version="1.0.0",
            tool_contract_id="incident-remediation-tools",
            environment_contract_id="controlled-incident-simulation",
            verifier_id="rpf-incident-remediation-verifier",
            verifier_version="1.0.0",
            supported_profiles=list(INCIDENT_AGENT_PROFILES),
        ),
        profiles=INCIDENT_AGENT_PROFILES,
        known_bad_profile=INCIDENT_KNOWN_BAD_AGENT_PROFILE,
        fixed_profile=INCIDENT_FIXED_CANDIDATE_AGENT_PROFILE,
        environment_profiles=("single-container",),
        scenario_cases=INCIDENT_CASES,
        recovery_oracle_id="rpf-incident-response-lost-reconcile@1.0.0",
        regression_oracle_id="rpf-incident-regression-oracle@rpf-regression-result-v1",
        entrypoints=_incident_entrypoints,
    ),
)


def registered_profile_ids() -> tuple[str, ...]:
    return tuple(profile_id for adapter in _ADAPTERS for profile_id in adapter.profiles)


def registered_agent_versions() -> tuple[str, ...]:
    return tuple(dict.fromkeys(profile["agent_version"] for adapter in _ADAPTERS for profile in adapter.profiles.values()))


def registered_scenario_cases() -> tuple[str, ...]:
    return tuple(dict.fromkeys(case for adapter in _ADAPTERS for case in adapter.scenario_cases))


def registered_environment_profiles() -> tuple[str, ...]:
    return tuple(dict.fromkeys(profile for adapter in _ADAPTERS for profile in adapter.environment_profiles))


def _adapter_for_profile(profile_id: str) -> _AgentAdapter:
    matches = [adapter for adapter in _ADAPTERS if isinstance(profile_id, str) and profile_id in adapter.profiles]
    if len(matches) != 1:
        raise RuntimeFailure("HARNESS", "AMBIGUOUS_AGENT_PROFILE" if matches else "UNKNOWN_AGENT_PROFILE")
    return matches[0]


def _adapter_for_agent(agent_id: str, agent_domain: str | None = None) -> _AgentAdapter:
    matches = [
        adapter for adapter in _ADAPTERS
        if adapter.contract["agent_id"] == agent_id
        and (agent_domain is None or adapter.contract["agent_domain"] == agent_domain)
    ]
    if len(matches) != 1:
        raise RuntimeFailure("HARNESS", "AMBIGUOUS_AGENT_CONTRACT" if matches else "UNKNOWN_AGENT_CONTRACT")
    return matches[0]


def resolve_agent_profile(profile_id: str | None, agent_version: str | None) -> str:
    if profile_id is not None:
        profile = _adapter_for_profile(profile_id).profiles[profile_id]
        if agent_version is not None and profile["agent_version"] != agent_version:
            raise ValueError("AGENT_VERSION_PROFILE_MISMATCH")
        return profile_id
    if agent_version is None:
        return NORMAL_AGENT_PROFILE
    matches = [
        profile_id
        for adapter in _ADAPTERS
        for profile_id, profile in adapter.profiles.items()
        if profile["agent_version"] == agent_version
    ]
    if len(matches) != 1:
        raise ValueError("AMBIGUOUS_AGENT_VERSION" if matches else "UNKNOWN_AGENT_VERSION")
    return matches[0]


def agent_contract_for_profile(profile_id: str) -> dict[str, Any]:
    return copy.deepcopy(_adapter_for_profile(profile_id).contract)


def agent_profile_for(profile_id: str) -> dict[str, Any]:
    adapter = _adapter_for_profile(profile_id)
    profile = dict(adapter.profiles[profile_id])
    contract = adapter.contract
    profile.update(
        {
            "agent_domain": contract["agent_domain"],
            "agent_type": contract["agent_type"],
            "agent_contract_id": contract["contract_id"],
            "agent_contract_version": contract["contract_version"],
        }
    )
    return profile


def contract_for_agent(agent_id: str, agent_domain: str | None = None) -> dict[str, Any]:
    return copy.deepcopy(_adapter_for_agent(agent_id, agent_domain).contract)


def fixed_profile_for(profile_id: str) -> str:
    return _adapter_for_profile(profile_id).fixed_profile


def known_bad_profile_for(profile_id: str) -> str:
    return _adapter_for_profile(profile_id).known_bad_profile


def evaluation_oracles_for_profile(profile_id: str) -> dict[str, str]:
    adapter = _adapter_for_profile(profile_id)
    verifier = adapter.contract["verifier_ref"]
    return {
        EVALUATION_CATEGORY_NORMAL: f"{verifier['verifier_id']}@{verifier['verifier_version']}",
        EVALUATION_CATEGORY_RECOVERY: adapter.recovery_oracle_id,
        EVALUATION_CATEGORY_REGRESSION: adapter.regression_oracle_id,
    }


def require_agent_identity(profile_id: str, agent: Any, *, id_field: str = "agent_id") -> None:
    adapter = _adapter_for_profile(profile_id)
    contract = adapter.contract
    optional = {
        "agent_domain": contract["agent_domain"],
        "agent_type": contract["agent_type"],
        "agent_contract_id": contract["contract_id"],
        "agent_contract_version": contract["contract_version"],
    }
    if (not isinstance(agent, dict) or agent.get(id_field) != contract["agent_id"]
            or any(key in agent and agent[key] != expected for key, expected in optional.items())):
        raise RuntimeFailure("HARNESS", "AGENT_CONTRACT_MISMATCH", "INVALID")
    if "configuration_id" in agent:
        configuration_id = agent["configuration_id"]
        if not isinstance(configuration_id, str) or configuration_id not in adapter.profiles:
            raise RuntimeFailure("HARNESS", "AGENT_CONTRACT_MISMATCH", "INVALID")
    else:
        configuration_id = profile_id
    if "agent_version" in agent and agent["agent_version"] != adapter.profiles[configuration_id]["agent_version"]:
        raise RuntimeFailure("HARNESS", "AGENT_VERSION_PROFILE_MISMATCH", "INVALID")


def require_agent_scenario(profile_id: str, scenario: Any) -> None:
    adapter = _adapter_for_profile(profile_id)
    reference = adapter.contract["scenario_ref"]
    if (not isinstance(scenario, dict)
            or any(scenario.get(key) != reference[key] for key in ("scenario_id", "scenario_version"))):
        raise RuntimeFailure("HARNESS", "AGENT_SCENARIO_MISMATCH", "INVALID")
    supported_cases = adapter.scenario_cases or (None,)
    if scenario.get("case_id") not in supported_cases:
        raise RuntimeFailure("HARNESS", "AGENT_SCENARIO_MISMATCH", "INVALID")


def require_agent_environment(profile_id: str, environment_profile: str | None) -> None:
    if environment_profile is None:
        return
    if environment_profile not in registered_environment_profiles():
        raise RuntimeFailure("HARNESS", "UNKNOWN_ENVIRONMENT_PROFILE")
    if environment_profile not in _adapter_for_profile(profile_id).environment_profiles:
        raise RuntimeFailure("HARNESS", "AGENT_ENVIRONMENT_MISMATCH", "INVALID")


def run_agent_slice(
    profile_id: str,
    *,
    fault_profile: str = "none",
    api_key: str | None = None,
    model: str | None = None,
    scenario_case_id: str | None = None,
    environment_failure: str | None = None,
    environment_profile: str | None = None,
) -> dict[str, Any]:
    """Execute one of the explicitly registered Agent adapters."""

    adapter = _adapter_for_profile(profile_id)
    require_agent_environment(profile_id, environment_profile)
    if scenario_case_id is not None and scenario_case_id not in adapter.scenario_cases:
        raise RuntimeFailure("HARNESS", "AGENT_SCENARIO_MISMATCH", "INVALID")
    return adapter.entrypoints().run(
        profile_id,
        scenario_case_id=scenario_case_id,
        fault_profile=fault_profile,
        api_key=api_key,
        model=model,
        environment_failure=environment_failure,
        environment_profile=environment_profile,
    )


def regression_contract_for_case(case: dict[str, Any]) -> dict[str, Any]:
    agent = case.get("agent") if isinstance(case.get("agent"), dict) else {}
    return _adapter_for_agent(agent.get("agent_id")).entrypoints().build_regression(case)


def regression_oracle_for_profile(profile_id: str) -> Callable[..., tuple[str, dict[str, Any], str]]:
    return _adapter_for_profile(profile_id).entrypoints().regression_oracle


def build_registered_suite(regression: dict[str, Any]) -> dict[str, Any]:
    agent = regression.get("agent") if isinstance(regression.get("agent"), dict) else {}
    adapter = _adapter_for_agent(agent.get("agent_family"))
    require_agent_identity(adapter.fixed_profile, agent, id_field="agent_family")
    require_agent_scenario(adapter.fixed_profile, regression.get("scenario"))
    return adapter.entrypoints().build_suite(regression)


def validate_integration_contract(contract: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if contract.get("schema_version") != INTEGRATION_CONTRACT_SCHEMA_VERSION:
        errors.append("SCHEMA_VERSION")
    for key in ("contract_id", "contract_version", "contract_identity", "agent_id", "agent_domain", "agent_type", "scenario_ref", "tool_contract_ref", "environment_contract_ref", "verifier_ref", "supported_execution_profile", "evidence_schema_compatibility", "supported_profiles"):
        if not contract.get(key):
            errors.append(f"MISSING_{key.upper()}")
    if contract.get("contract_identity") != f"{contract.get('contract_id')}@{contract.get('contract_version')}":
        errors.append("CONTRACT_IDENTITY")
    if contract.get("dynamic_loading") is not False:
        errors.append("DYNAMIC_LOADING_FORBIDDEN")
    return errors


def contract_document() -> dict[str, Any]:
    return {
        "schema_version": INTEGRATION_CONTRACT_SCHEMA_VERSION,
        "contract_type": "NARROW_CROSS_AGENT_RELIABILITY_CONTRACT",
        "registry_policy": "explicit-reviewed-adapters-only",
        "agents": [copy.deepcopy(adapter.contract) for adapter in _ADAPTERS],
        "no_dynamic_loading": True,
        "no_plugin_or_marketplace_boundary": True,
        "evidence_schema": EVIDENCE_SCHEMA_VERSION,
        "runtime_version": os.environ.get("RPF_RUNTIME_VERSION", "rpf-08.v1"),
    }
