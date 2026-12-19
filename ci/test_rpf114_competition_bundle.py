"""Independent complete-project archive admission and extraction."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import unittest
from zipfile import ZipFile

EXACT = {"ARCHITECTURE.md", "LICENSES.md", "START_HERE.zh-CN.md", "bundle-manifest.json",
         "app/bundle-manifest.json", "app/competition-server.cjs", "app/start.ps1", "app/stop.ps1",
         "app/verify-witness.ps1", "app/START_HERE.zh-CN.md", "app/site/index.html"}
CONFIG_FILES = {f"integrations/config_center/{name}.py" for name in ("save_evidence", "save_handoff", "web_verify")}
CONFIG_MEMBERS = {f"{prefix}/{name}" for prefix in ("app", "source") for name in CONFIG_FILES}
CONFIG_COMPARISON = {f"{prefix}/demo/config_save_comparison.py" for prefix in ("app", "source")}
CONFIG_FOLLOWUP = {f"{prefix}/integrations/config_center/save_followup.py" for prefix in ("app", "source")}
CONFIG_REVIEW_DIFF = {f"{prefix}/integrations/config_center/review_diff.py" for prefix in ("app", "source")}
CONFIG_PRACTICE = {f"{prefix}/integrations/config_center/review_practice.py" for prefix in ("app", "source")}
BATCH_COMMANDS = {f"integrations/openjiuwen/{name}.py" for name in (
    "batch_archive", "batch_handoff", "batch_report", "compare_saved_batches", "manual_receipt", "review_batch",
)}
BATCH_FILES = BATCH_COMMANDS | {
    "integrations/langgraph/review.py", "integrations/pydantic_ai/review_saved.py",
    *(f"integrations/jiuwenswarm/{name}.py" for name in ("config_save", "saved_files", "saved_request")),
}
BATCH_MEMBERS = {f"{prefix}/{name}" for prefix in ("app", "source") for name in BATCH_FILES}
REFUND_LOCK = "spikes/rpf-129/requirements-win-py312.lock"
REFUND_LOCK_DIGEST = "3d218ec92d15b52eb58e795861da1be8fb54c0395d76637e1e4050d83eebcb6c"
PAIR = "integrations/openjiuwen/refund_pair.py"
REFUND_FILES = {
    PAIR,
    "demo/verify_refunds.py", "demo/refund_history.py", "demo/refund_followup.py", "demo/refund_retest.py", "demo/openjiuwen_session.py", "demo/decision_questions.py",
    "demo/decision_replay.py", "demo/refund_report.py", "demo/refund_report.html", REFUND_LOCK,
}
REFUND_MEMBERS = {f"{prefix}/{name}" for prefix in ("app", "source") for name in REFUND_FILES}
REFUND_RUNTIME = {f"runtime/runproof_runtime/effectwitness/{name}.py" for name in (
    "timeout_experiment", "timeout_demo", "timeout_jiuwen", "policy_evaluation",
    "product_local_contracts", "product_local_ports", "product_local_session",
    "competition_agent", "competition_agent_session", "competition_agent_verify",
)}
PEER_TOOL = "integrations/openjiuwen/peer_risk.py"
PEER_TOOL_MEMBERS = {f"{prefix}/{PEER_TOOL}" for prefix in ("app", "source")}
ANSWER_FILES = {f"integrations/openjiuwen/{name}" for name in (
    "answer_questions.py", "decision_handout.py", "decision_language.js", "decision_sheet.html",
    "decision_instructions.txt",
)}
ANSWER_MEMBERS = {f"{prefix}/{name}" for prefix in ("app", "source") for name in ANSWER_FILES}
PAPER_FILES = {f"integrations/openjiuwen/{name}" for name in (
    "blind_review.py", "observation_cards.py", "review_papers.py", "paper_review.html", "retry_review.py",
)}
PAPER_MEMBERS = {f"{prefix}/{name}" for prefix in ("app", "source") for name in PAPER_FILES}
ROUND_FILE = "integrations/openjiuwen/paper_round.py"
ROUND_MEMBERS = {"app/" + ROUND_FILE, "source/" + ROUND_FILE}
PAPER_COMPARISON = "integrations/openjiuwen/compare_papers.py"
PAPER_COMPARISON_MEMBERS = {"app/" + PAPER_COMPARISON, "source/" + PAPER_COMPARISON}
CHANGE_PAGE = "integrations/openjiuwen/paper_changes.html"
CHANGE_PAGES = {"app/" + CHANGE_PAGE, "source/" + CHANGE_PAGE}
TRIAL_FILE = "integrations/openjiuwen/paper_trial.py"
TRIAL_MEMBERS = {"app/" + TRIAL_FILE, "source/" + TRIAL_FILE}
PRACTICE_TRIAL = "source/web/src/features/effectwitness/paperPractice.json"
TRIAL_READER = "source/web/src/features/effectwitness/paperTrialModel.ts"
TRIAL_VIEW = "source/web/src/features/effectwitness/PaperTrial.tsx"
TRIAL_EXPORT = "source/web/src/features/effectwitness/paperTrialFiles.ts"
TRIAL_TEMPLATE_PIN = "7c17b20c51acbb2a1aab45878c9db92a08ff18aeeb93b4e0b8b51297df2348b0"
PRACTICE_TRIAL_PIN = "02bf3a236b70b7fd923fd325d30aaf0ea6f93c161b1834f2ba70a7b23cb9a5b0"
HISTORY_FILE = "integrations/openjiuwen/request_history.py"
HISTORY_MEMBERS = {"app/" + HISTORY_FILE, "source/" + HISTORY_FILE}
SERIES_FILE = "integrations/openjiuwen/investigate_series.py"
KIT_FILE = "integrations/openjiuwen/series_kit.py"
SERIES_FILES = {SERIES_FILE, KIT_FILE}
PRACTICE_FILE = "source/web/src/features/effectwitness/seriesPractice.json"
PRACTICE_SHA256 = "e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d"
REPLY_EXAMPLES = {
    "source/web/src/features/effectwitness/seriesBanner.json":
        "2ff0071fc4038d141c075a2880a40b4c111018d24de6058e9a5a233bec3baf43",
    "source/web/src/features/effectwitness/seriesCheckout.json":
        "00b3e903dd6afa41f61e17e9a042a2078959125fea43589064d54136cd0af5e2",
}
PARTIAL_EXAMPLES = {
    "source/web/src/features/effectwitness/seriesPartialBanner.json":
        "a939cad768776307dd376016c8b542ebdc8620390f7dbbba30427b21c34f317c",
    "source/web/src/features/effectwitness/seriesPartialCheckout.json":
        "c32e995290f79a81b41315d38f14bc9b947ddbbe23cf8458f28a4a58af82cec4",
}
SERIES_MEMBERS = {f"{prefix}/{name}" for prefix in ("app", "source") for name in SERIES_FILES}
WORKSWARM_FILES = {f"integrations/jiuwenswarm/{name}" for name in (
    "__init__.py", "mcp_readonly.py", "prepare_saved_batch.py", "probe_saved_batch.py", "requirements.txt",
)}
WORKSWARM_MEMBERS = {f"{prefix}/{name}" for prefix in ("app", "source") for name in WORKSWARM_FILES}
BRIEF_FILE = "integrations/jiuwenswarm/prepare_series.py"
BRIEF_MEMBERS = {f"{prefix}/{BRIEF_FILE}" for prefix in ("app", "source")}
COMPARISON_FILE = "integrations/openjiuwen/brief_comparison.py"
COMPARISON_MEMBERS = {f"{prefix}/{COMPARISON_FILE}" for prefix in ("app", "source")}
EVIDENCE_CLI_MEMBERS = {
    f"{prefix}/runtime/runproof_runtime/effectwitness/competition_agent_{name}.py"
    for prefix in ("app", "source") for name in ("verify_file", "investigate", "archive", "source_match")
}
DEMO_GATEWAY = "runtime/runproof_runtime/effectwitness/local_demo_gateway.py"
APP = re.compile(r"app/(?:runtime/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+\.py|site/assets/[A-Za-z0-9_-]+\.(?:js|css|svg|png|webp|jpg|woff2))")
SOURCE = re.compile(
    r"source/(?:index\.html|package(?:-lock)?\.json|tsconfig\.json|vite\.config\.ts|"
    r"web/src/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.(?:ts|tsx|css|json|svg|png)|"
    r"runtime/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_.-]+\.(?:py|txt|json)|"
    r"control-plane/(?:pom\.xml|src/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.(?:java|properties))|"
    r"integrations/jiuwenswarm/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.(?:py|md|txt)|"
    r"demo/(?:rpf-19-golden-demo-v1\.json|competition-bundle/[A-Za-z0-9_.-]+\.(?:md|ps1|mjs|cjs))|"
    r"build-inputs/rpf-(?:43|44|46|47)-[A-Za-z0-9_.-]+\.json)"
)
SECRET = re.compile(rb"(?i)(?:[A-Z]:[/\\](?:Users|CS)[/\\]|sk-(?:proj-)?[a-z0-9_-]{32,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
REQUIRED = EXACT | {
    "app/runtime/runproof_runtime/effectwitness/competition_agent.py",
    "app/runtime/runproof_runtime/effectwitness/competition_agent_session.py",
    "app/runtime/runproof_runtime/effectwitness/competition_agent_verify.py",
    "app/runtime/runproof_runtime/effectwitness/competition_agent_investigation.py",
    "source/web/src/CanonicalApp.tsx",
    "source/runtime/runproof_runtime/agent.py",
    "source/runtime/runproof_runtime/deepseek_provider.py",
    "source/runtime/runproof_runtime/effectwitness/pge_r110_live_provider.py",
    "source/runtime/runproof_runtime/effectwitness/pge_r110_live_verify.py",
    "source/control-plane/pom.xml", "source/integrations/jiuwenswarm/mcp_readonly.py",
    "source/web/src/App.tsx", "source/package-lock.json",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def member_admitted(name, mode):
    parts = name.split("/")
    return (not any(p in {"", ".", ".."} or p.startswith(".") for p in parts)
            and (name in EXACT or name in CONFIG_MEMBERS or name in CONFIG_COMPARISON or name in CONFIG_FOLLOWUP
                 or name in CONFIG_REVIEW_DIFF or name in CONFIG_PRACTICE
                 or name in BATCH_MEMBERS or name in WORKSWARM_MEMBERS
                 or name in BRIEF_MEMBERS or name in COMPARISON_MEMBERS or name in (REVIEW_TEMPLATE, VERSION_TEMPLATE, PEER_TEMPLATE)
                 or name in HISTORY_MEMBERS or name in SERIES_MEMBERS or name in ANSWER_MEMBERS or name in PEER_TOOL_MEMBERS
                 or name in REFUND_MEMBERS or name in PAPER_MEMBERS or name in ROUND_MEMBERS
                 or name in PAPER_COMPARISON_MEMBERS or name in CHANGE_PAGES or name in TRIAL_MEMBERS
                 or APP.fullmatch(name) is not None or SOURCE.fullmatch(name) is not None)
            and stat.S_ISREG(mode) and not mode & 0o111)


def check_config_members(files):
    present = CONFIG_MEMBERS & files.keys()
    if present and present != CONFIG_MEMBERS:
        raise ValueError("CONFIG_VERIFIER_MEMBERS")
    if present and any(files["app/" + name] != files["source/" + name] for name in CONFIG_FILES):
        raise ValueError("CONFIG_VERIFIER_SOURCE_MISMATCH")
    follow = CONFIG_FOLLOWUP & files.keys()
    if (follow or b"save_followup" in files.get("app/integrations/config_center/save_evidence.py", b"")
            or any(b"save_followup" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/"))):
        if not present or follow != CONFIG_FOLLOWUP:
            raise ValueError("CONFIG_FOLLOWUP_MEMBERS")
        app = files["app/integrations/config_center/save_followup.py"]
        if not app or app != files["source/integrations/config_center/save_followup.py"]:
            raise ValueError("CONFIG_FOLLOWUP_SOURCE_MISMATCH")
    diff = CONFIG_REVIEW_DIFF & files.keys()
    if (diff or b"review_diff" in files.get("app/integrations/config_center/web_verify.py", b"")
            or any(b"review_diff" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/"))):
        if not follow or diff != CONFIG_REVIEW_DIFF:
            raise ValueError("CONFIG_REVIEW_DIFF_MEMBERS")
        app = files["app/integrations/config_center/review_diff.py"]
        if not app or app != files["source/integrations/config_center/review_diff.py"]:
            raise ValueError("CONFIG_REVIEW_DIFF_SOURCE_MISMATCH")
    exercise = CONFIG_PRACTICE & files.keys()
    if exercise or any(b"review_practice" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/")):
        if not diff or exercise != CONFIG_PRACTICE or digest(files.get(PRACTICE_FILE, b"")) != PRACTICE_SHA256:
            raise ValueError("CONFIG_PRACTICE_MEMBERS")
        app = files["app/integrations/config_center/review_practice.py"]
        if not app or app != files["source/integrations/config_center/review_practice.py"]:
            raise ValueError("CONFIG_PRACTICE_SOURCE_MISMATCH")
    pair = CONFIG_COMPARISON & files.keys()
    if pair or any(b"demo.config_save_comparison" in files.get(prefix + "START_HERE.zh-CN.md", b"")
                   for prefix in ("", "app/")):
        if not present or pair != CONFIG_COMPARISON:
            raise ValueError("CONFIG_COMPARISON_MEMBERS")
        app = files["app/demo/config_save_comparison.py"]
        if not app or app != files["source/demo/config_save_comparison.py"]:
            raise ValueError("CONFIG_COMPARISON_SOURCE_MISMATCH")


def check_evidence_cli_members(files):
    present = EVIDENCE_CLI_MEMBERS & files.keys()
    if present and present != EVIDENCE_CLI_MEMBERS:
        raise ValueError("EVIDENCE_CLI_MEMBERS")


def check_batch_verifier_members(files):
    present = BATCH_MEMBERS & files.keys()
    legacy = {"source/integrations/jiuwenswarm/" + name + ".py"
              for name in ("config_save", "saved_files", "saved_request")}
    # Earlier complete archives predate request histories. Only those can omit both copies.
    guides = [files.get(prefix + name, b"") for prefix in ("", "app/", "source/demo/competition-bundle/")
              for name in ("START_HERE.zh-CN.md", "README-COMPLETE.zh-CN.md")]
    reader = "source/web/src/features/effectwitness/seriesAgentPractice.ts"
    trial = "source/web/src/features/effectwitness/AgentExercise.tsx"
    references = [*guides, files.get(reader, b""), files.get(trial, b"")]
    # Preserve archives from before the exercise. A single example or reference requires the pair.
    partial = bool(PARTIAL_EXAMPLES.keys() & files.keys()) or any(
        b"partialExample" in text or any(name.split("/")[-1].encode() in text for name in PARTIAL_EXAMPLES)
        for text in references)
    if partial and any(digest(files.get(name, b"")) != pin for name, pin in PARTIAL_EXAMPLES.items()):
        raise ValueError("SERIES_PARTIAL_DIGEST")
    examples = (partial or bool(REPLY_EXAMPLES.keys() & files.keys()) or reader in files
                or any(b"--check-comparison" in guide or any(name.split("/")[-1].encode() in guide
                                                             for name in REPLY_EXAMPLES) for guide in guides))
    if examples and any(digest(files.get(name, b"")) != pin for name, pin in REPLY_EXAMPLES.items()):
        raise ValueError("SERIES_COMPARISON_DIGEST")
    practice = examples or PRACTICE_FILE in files or any(b"seriesPractice.json" in guide for guide in guides)
    if practice and digest(files.get(PRACTICE_FILE, b"")) != PRACTICE_SHA256:
        raise ValueError("SERIES_PRACTICE_DIGEST")
    series = practice or bool(SERIES_MEMBERS & files.keys()) or any(b"investigate_series" in g for g in guides)
    if examples or COMPARISON_MEMBERS & files.keys() or any(
            b"brief_comparison" in files.get(prefix + SERIES_FILE, b"") for prefix in ("app/", "source/")):
        if not (SERIES_MEMBERS | COMPARISON_MEMBERS) <= files.keys():
            raise ValueError("COMPARISON_MEMBERS")
        if files["app/" + COMPARISON_FILE] != files["source/" + COMPARISON_FILE]:
            raise ValueError("COMPARISON_SOURCE_MISMATCH")
    if series:
        if not SERIES_MEMBERS <= files.keys():
            raise ValueError("SERIES_MEMBERS")
        if any(files["app/" + name] != files["source/" + name] for name in SERIES_FILES):
            raise ValueError("SERIES_SOURCE_MISMATCH")
    history = series or bool(HISTORY_MEMBERS & files.keys()) or any(
        b"--investigate-key" in files.get(prefix + "START_HERE.zh-CN.md", b"")
        or b"request_history" in files.get(prefix + "integrations/openjiuwen/compare_saved_batches.py", b"")
        for prefix in ("", "app/", "source/"))
    if history:
        if not HISTORY_MEMBERS <= files.keys():
            raise ValueError("REQUEST_HISTORY_MEMBERS")
        if files["app/" + HISTORY_FILE] != files["source/" + HISTORY_FILE]:
            raise ValueError("REQUEST_HISTORY_SOURCE_MISMATCH")
    if history or present - legacy:
        if present != BATCH_MEMBERS:
            raise ValueError("BATCH_VERIFIER_MEMBERS")
        if any(files["app/" + name] != files["source/" + name] for name in BATCH_FILES):
            raise ValueError("BATCH_VERIFIER_SOURCE_MISMATCH")


QUESTIONS_FILE = "source/web/src/features/effectwitness/decisionPractice.json"
QUESTIONS_SHA256 = "d57239df3cb929e845d15ac493125f32bf3b6a854d46f2d64ba679ca95715492"
TRACE_FILE = "source/web/src/features/effectwitness/decisionHistory.json"
TRACE_SHA256 = "94ba99117c9aa50ffc539034ed03d56bd5f966779715e4e2ef5dcf3765c86923"
REVIEW_TEMPLATE = "source/demo/decision_review.html"
VERSION_TEMPLATE = "source/demo/decision_versions.html"
PEER_TEMPLATE = "source/demo/decision_peers.html"
PEER_TEMPLATE_DIGEST = "84ae8bf613248d09174815ad655b376093294e7c71c604a71f5fd06dd1e6d24e"
VERSION_TEMPLATE_DIGEST = "6b7f975229b4d1ec5033005381d373b14c666ee79b59487ad953f824043eb682"
REVIEW_TEMPLATE_DIGEST = "90a986fe33d3471445712c473cfb75ed7e42f8f066e15e749507690cce7a3f2c"


def check_refund_members(files):
    # Earlier bundles did not include the verifier. New bundles must keep it complete.
    if not REFUND_MEMBERS.intersection(files) and not any(
            b"demo.verify_refunds" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/")):
        return
    followup = "demo/refund_followup.py"
    needs_followup = any(prefix + followup in files for prefix in ("app/", "source/")) or any(
        b"demo.refund_followup" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/"))
    retest = "demo/refund_retest.py"
    needs_pair = any(prefix + PAIR in files or b"refund_pair" in files.get(prefix + retest, b"")
                     for prefix in ("app/", "source/")) or any(
        b"refund_pair" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/"))
    needs_retest = any(prefix + retest in files for prefix in ("app/", "source/")) or any(
        b"demo.refund_retest" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/"))
    history = "demo/refund_history.py"
    needs_history = any(prefix + history in files for prefix in ("app/", "source/")) or any(
        b"demo.refund_history" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/"))
    for path in REFUND_FILES | REFUND_RUNTIME | ANSWER_FILES | {PEER_TOOL}:
        if path == followup and not needs_followup:
            continue
        if path == PAIR and not needs_pair:
            continue
        if path == retest and not needs_retest:
            continue
        if path == history and not needs_history:  # private-index bundles before cross-batch comparison
            continue
        data = files.get("app/" + path)
        if not data or data != files.get("source/" + path):
            raise ValueError("REFUND_VERIFIER_SOURCE_MISMATCH")
    if digest(files["app/" + REFUND_LOCK]) != REFUND_LOCK_DIGEST:
        raise ValueError("REFUND_SDK_LOCK_MISMATCH")


def check_answer_members(files):
    export = TRIAL_EXPORT in files or b"paperTrialFiles" in files.get(TRIAL_VIEW, b"")
    if export and (TRIAL_TEMPLATE_PIN.encode() not in files.get(TRIAL_EXPORT, b"") or
                   any(digest(files.get(k, b"").replace(b"\r\n", b"\n")) != TRIAL_TEMPLATE_PIN for k in CHANGE_PAGES)):
        raise ValueError("TRIAL_EXPORT_TEMPLATE")
    practice = export or PRACTICE_TRIAL in files or TRIAL_READER in files or b"PaperTrial" in files.get(
        "source/web/src/features/effectwitness/DecisionDesk.tsx", b"")
    if practice and (digest(files.get(PRACTICE_TRIAL, b"")) != PRACTICE_TRIAL_PIN or
                     PRACTICE_TRIAL_PIN.encode() not in files.get(TRIAL_READER, b"")):
        raise ValueError("TRIAL_PRACTICE")
    needs_trial = practice or bool(TRIAL_MEMBERS & files.keys()) or any(
        b"paper_trial" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/"))
    if needs_trial:
        if not TRIAL_MEMBERS <= files.keys():
            raise ValueError("TRIAL_MEMBERS")
        if not files["app/" + TRIAL_FILE] or files["app/" + TRIAL_FILE] != files["source/" + TRIAL_FILE]:
            raise ValueError("TRIAL_SOURCE_MISMATCH")
    needs_page = needs_trial or bool(CHANGE_PAGES & files.keys()) or any(
        b"paper_changes.html" in files.get(name, b"") for name in PAPER_COMPARISON_MEMBERS)
    if needs_page:
        if not CHANGE_PAGES <= files.keys():
            raise ValueError("CHANGE_PAGE_MISSING")
        template = files["app/" + CHANGE_PAGE]
        if template.count(b"<!--comparison-->") != 1 or template != files["source/" + CHANGE_PAGE]:
            raise ValueError("CHANGE_PAGE_MISMATCH")
    needs_comparison = needs_page or bool(PAPER_COMPARISON_MEMBERS & files.keys()) or any(
        b"compare_papers" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/"))
    if needs_comparison:
        if not PAPER_COMPARISON_MEMBERS <= files.keys():
            raise ValueError("PAPER_COMPARISON_MEMBERS")
        data = files["app/" + PAPER_COMPARISON]
        if not data or data != files["source/" + PAPER_COMPARISON]:
            raise ValueError("PAPER_COMPARISON_SOURCE_MISMATCH")
    needs_round = needs_comparison or bool(ROUND_MEMBERS & files.keys()) or any(
        b"paper_round" in files.get(prefix + "integrations/openjiuwen/review_papers.py", b"")
        or b"--save-round" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/", "source/"))
    if needs_round:
        if not ROUND_MEMBERS <= files.keys():
            raise ValueError("ROUND_MEMBERS")
        if not files["app/" + ROUND_FILE] or files["app/" + ROUND_FILE] != files["source/" + ROUND_FILE]:
            raise ValueError("ROUND_SOURCE_MISMATCH")
    if needs_round or PAPER_MEMBERS & files.keys() or any(
            b"review_papers" in files.get(prefix + "START_HERE.zh-CN.md", b"") for prefix in ("", "app/")):
        if not (PAPER_MEMBERS | PEER_TOOL_MEMBERS) <= files.keys():
            raise ValueError("PAPER_MEMBERS")
        for name in PAPER_FILES:
            if not files["app/" + name] or files["app/" + name] != files["source/" + name]:
                raise ValueError("PAPER_SOURCE_MISMATCH")
    if PEER_TOOL_MEMBERS & files.keys():
        if not (PEER_TOOL_MEMBERS | ANSWER_MEMBERS) <= files.keys() or files["app/" + PEER_TOOL] != files["source/" + PEER_TOOL]:
            raise ValueError("PEER_TOOL_SOURCE_MISMATCH")
    verdict = files.get("source/web/src/features/effectwitness/decisionVerdict.ts", b"")
    for path, expected in ((REVIEW_TEMPLATE, REVIEW_TEMPLATE_DIGEST), (VERSION_TEMPLATE, VERSION_TEMPLATE_DIGEST),
                           (PEER_TEMPLATE, PEER_TEMPLATE_DIGEST)):
        if path in files or path.removeprefix("source/demo/").encode() in verdict:
            if digest(files.get(path, b"")) != expected or TRACE_FILE not in files:
                raise ValueError("DECISION_REVIEW_TEMPLATE")
    if TRACE_FILE in files or b"decisionHistory.json" in files.get("source/web/src/features/effectwitness/decisionRecord.ts", b""):
        if digest(files.get(TRACE_FILE, b"")) != TRACE_SHA256 or QUESTIONS_FILE not in files:
            raise ValueError("DECISION_TRACE_DIGEST")
    if QUESTIONS_FILE in files or b"decisionPractice.json" in files.get(
            "source/web/src/features/effectwitness/decisionFiles.ts", b""):
        if digest(files.get(QUESTIONS_FILE, b"")) != QUESTIONS_SHA256:
            raise ValueError("DECISION_HANDOUT_DIGEST")
        if not ANSWER_MEMBERS <= files.keys():
            raise ValueError("ANSWER_MEMBERS")
    if ANSWER_MEMBERS & files.keys() or any(
            b"answer_questions" in files.get(prefix + "START_HERE.zh-CN.md", b"")
            for prefix in ("", "app/")):
        if not (ANSWER_MEMBERS | BATCH_MEMBERS) <= files.keys():
            raise ValueError("ANSWER_MEMBERS")
        if any(files["app/" + name] != files["source/" + name] for name in ANSWER_FILES):
            raise ValueError("ANSWER_SOURCE_MISMATCH")


def check_workswarm_members(files):
    if BRIEF_MEMBERS & files.keys() or any(
            b"prepare_series" in files.get(prefix + "integrations/jiuwenswarm/mcp_readonly.py", b"")
            for prefix in ("app/", "source/")):
        if not (BRIEF_MEMBERS | WORKSWARM_MEMBERS | SERIES_MEMBERS) <= files.keys():
            raise ValueError("BRIEF_MEMBERS")
        if files["app/" + BRIEF_FILE] != files["source/" + BRIEF_FILE]:
            raise ValueError("BRIEF_SOURCE_MISMATCH")
    if (b"workswarm-json" in files.get("app/START_HERE.zh-CN.md", b"")
            or any("app/" + name in files for name in WORKSWARM_FILES)):
        if not WORKSWARM_MEMBERS <= files.keys():
            raise ValueError("WORKSWARM_MEMBERS")
        if any(files["app/" + name] != files["source/" + name] for name in WORKSWARM_FILES):
            raise ValueError("WORKSWARM_SOURCE_MISMATCH")


def verify_extract(archive, target):
    raw = archive.read_bytes()
    sidecar = Path(str(archive) + ".sha256").read_text(encoding="ascii").split()
    if len(raw) >= 500_000_000 or sidecar != [digest(raw), archive.name]:
        raise ValueError("ARCHIVE_DIGEST")
    with ZipFile(archive) as z:
        files = {}
        folded = set()
        for member in z.infolist():
            name = member.filename
            if (not member_admitted(name, member.external_attr >> 16)
                    or member.file_size > 4 * 1024 * 1024 or name.casefold() in folded):
                raise ValueError("MEMBER_DENIED: " + name)
            folded.add(name.casefold())
            files[name] = z.read(member)
            if SECRET.search(files[name]):
                raise ValueError("PRIVATE_CONTENT: " + name)
    missing = REQUIRED - files.keys()
    if b"'local_demo_gateway'" in files.get("app/start.ps1", b""):
        missing.update({"app/" + DEMO_GATEWAY, "source/" + DEMO_GATEWAY} - files.keys())
    if missing:
        raise ValueError("REQUIRED_MEMBERS: " + str(missing))
    check_config_members(files)
    check_evidence_cli_members(files)
    check_batch_verifier_members(files)
    check_workswarm_members(files)
    check_answer_members(files)
    check_refund_members(files)
    manifest = json.loads(files["bundle-manifest.json"])
    if manifest["schema"] != "runproof-competition-complete/v1" or not re.fullmatch("[0-9a-f]{40}", manifest["source_commit"]):
        raise ValueError("MANIFEST_SCHEMA")
    if (manifest.get("mode") != ["OFFLINE_REFERENCE_AGENT", "RULE_POLICY", "PROVIDER_0"]
            or manifest.get("issuer") != "NOT_ESTABLISHED" or manifest.get("release_eligible") is not False):
        raise ValueError("MANIFEST_BOUNDARY")
    declared = sorted((v["path"], v["bytes"], v["sha256"]) for v in manifest["members"])
    actual = sorted((n, len(v), digest(v)) for n, v in files.items() if n != "bundle-manifest.json")
    if declared != actual:
        raise ValueError("MEMBER_DIGEST")
    app = json.loads(files["app/bundle-manifest.json"])
    if app["source_commit"] != manifest["source_commit"]:
        raise ValueError("APP_SOURCE")
    expected_site = sorted((n.removeprefix("app/"), len(v), digest(v))
                           for n, v in files.items() if n.startswith("app/site/"))
    if (app.get("schema") != manifest["schema"] or
            sorted((v["path"], v["bytes"], v["sha256"]) for v in app["members"]) != expected_site):
        raise ValueError("APP_SITE_MANIFEST")
    for n, data in files.items():
        if n.startswith("app/runtime/") and data != files["source/" + n.removeprefix("app/")]:
            raise ValueError("SOURCE_RUNTIME_MISMATCH")
    for parent in target.parents:
        if parent.exists() and (parent.is_symlink() or getattr(parent.lstat(), "st_file_attributes", 0) & 1024):
            raise ValueError("LINKED_OUTPUT")
    target.mkdir(exist_ok=False)
    for name, data in files.items():
        path = target.joinpath(*PurePosixPath(name).parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:
            file.write(data)
        if digest(path.read_bytes()) != digest(data):
            raise ValueError("EXTRACT_DIGEST")
    return {"sha256": digest(raw), "bytes": len(raw), "members": len(files), "source": manifest["source_commit"]}


class AdmissionTests(unittest.TestCase):
    def candidate_archive(self, directory, kind, checkout, **fields):
        from ci.check_competition_candidate import FORMATS

        path = directory / f"{kind}-{checkout}.zip"
        member, schema = FORMATS[kind]
        with ZipFile(path, "x") as archive:
            archive.writestr(member, json.dumps({"schema": schema, "source_commit": checkout, **fields}))
        return path, digest(path.read_bytes())

    def test_candidate_check_refuses_wrong_source_and_archive_bytes(self):
        from ci.check_competition_candidate import check_candidate

        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        source = "a" * 40
        review = self.candidate_archive(root, "review", source)
        web = self.candidate_archive(root, "web", source)
        older = self.candidate_archive(root, "review", "b" * 40)
        self.assertEqual(check_candidate(source, review, web)["status"], "CANDIDATE_PACKAGE_IDENTITIES_MATCHED")
        result = check_candidate(source, older, web)
        self.assertEqual(result["reason"], "CANDIDATE_SOURCE_MISMATCH")
        self.assertEqual(result["review"]["source_commit"], "b" * 40)
        self.assertEqual(check_candidate(source, (review[0], older[1]), web), {
            "status": "REJECTED", "reason": "PACKAGE_SHA256_MISMATCH", "artifact": "review",
        })

    def test_candidate_checks_preserved_materials_against_the_same_source_and_run(self):
        from ci.check_competition_candidate import MATERIAL_NAMES, check_candidate

        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        source, report = "b" * 40, "c" * 64
        review = self.candidate_archive(root, "review", source, refund_report_sha256=report)
        web = self.candidate_archive(root, "web", source)
        folder = root / "receipts and attachments"
        folder.mkdir()
        files = {}
        for name in MATERIAL_NAMES:
            path = folder / name
            payload = ("test fixture " + name).encode()
            path.write_bytes(payload)
            files[name] = {"bytes": len(payload), "sha256": digest(payload)}
        receipt = folder / "materials.json"

        def check(material_source, material_report):
            receipt.write_text(json.dumps({"checkout": material_source, "report_sha256": material_report,
                                           "materials": files}), encoding="utf-8")
            pin = digest(receipt.read_bytes())
            return check_candidate(source, review, web, materials=(receipt, pin))

        match = check(source, report)
        self.assertEqual(match["status"], "CANDIDATE_MATERIAL_IDENTITIES_MATCHED")
        self.assertEqual(match["materials"]["files"], files)
        wrong_source_and_run = check("d" * 40, "e" * 64)
        self.assertEqual(wrong_source_and_run["reason"], "CANDIDATE_MATERIALS_MISMATCH")
        self.assertEqual(wrong_source_and_run["mismatches"], ["source_commit", "refund_report_sha256"])
        self.assertEqual(check(source, "e" * 64)["mismatches"], ["refund_report_sha256"])
        wrong_pin = check_candidate(source, review, web, materials=(receipt, "f" * 64))
        self.assertEqual(wrong_pin["reason"], "MATERIAL_RECEIPT_SHA256_MISMATCH")

        name = MATERIAL_NAMES[0]
        file = folder / name
        file.write_bytes(b"m" * files[name]["bytes"])
        changed = check(source, report)
        self.assertEqual((changed["reason"], changed["artifact"]), ("MATERIAL_FILE_IDENTITY_MISMATCH", name))
        file.unlink()
        missing = check(source, report)
        self.assertEqual((missing["reason"], missing["artifact"]), ("MATERIAL_FILE_MISSING", name))

    def test_new_config_verifier_is_paired_and_legacy_packages_remain_valid(self):
        check_config_members({})
        complete = {name: b"identical source" for name in CONFIG_MEMBERS}
        for name in CONFIG_MEMBERS:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644))
        check_config_members(complete)
        source = "source/integrations/config_center/web_verify.py"
        with self.assertRaisesRegex(ValueError, "^CONFIG_VERIFIER_MEMBERS$"):
            check_config_members({name: raw for name, raw in complete.items() if name != source})
        with self.assertRaisesRegex(ValueError, "^CONFIG_VERIFIER_SOURCE_MISMATCH$"):
            check_config_members(complete | {source: b"different source"})
        self.assertFalse(member_admitted("app/integrations/config_center/save_flow.py", stat.S_IFREG | 0o644))

    def test_follow_up_receiver_requires_paired_source_when_referenced(self):
        legacy = dict.fromkeys(CONFIG_MEMBERS, b"unchanged")
        current = legacy | dict.fromkeys(CONFIG_FOLLOWUP, b"follow-up")
        check_config_members(current)
        for path in CONFIG_FOLLOWUP:
            self.assertTrue(member_admitted(path, stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^CONFIG_FOLLOWUP_MEMBERS$"):
                check_config_members({k: v for k, v in current.items() if k != path})
            with self.assertRaisesRegex(ValueError, "^CONFIG_FOLLOWUP_SOURCE_MISMATCH$"):
                check_config_members(current | {path: b"different"})
        with self.assertRaisesRegex(ValueError, "^CONFIG_FOLLOWUP_MEMBERS$"):
            check_config_members(legacy | {"START_HERE.zh-CN.md": b"integrations.config_center.save_followup"})
        with self.assertRaisesRegex(ValueError, "^CONFIG_FOLLOWUP_MEMBERS$"):
            check_config_members(dict.fromkeys(CONFIG_MEMBERS, b"save_followup"))

    def test_config_review_diff_requires_both_copies_and_the_receiver(self):
        legacy = dict.fromkeys(CONFIG_MEMBERS | CONFIG_FOLLOWUP, b"original")
        check_config_members(legacy)
        current = legacy | dict.fromkeys(CONFIG_REVIEW_DIFF, b"compare")
        check_config_members(current)
        for path in CONFIG_REVIEW_DIFF:
            self.assertTrue(member_admitted(path, stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^CONFIG_REVIEW_DIFF_MEMBERS$"):
                check_config_members({k: v for k, v in current.items() if k != path})
            with self.assertRaisesRegex(ValueError, "^CONFIG_REVIEW_DIFF_SOURCE_MISMATCH$"):
                check_config_members(current | {path: b"changed"})
        with self.assertRaisesRegex(ValueError, "^CONFIG_REVIEW_DIFF_MEMBERS$"):
            check_config_members(legacy | {"START_HERE.zh-CN.md": b"integrations.config_center.review_diff"})
        with self.assertRaisesRegex(ValueError, "^CONFIG_REVIEW_DIFF_MEMBERS$"):
            check_config_members(dict.fromkeys(CONFIG_MEMBERS | CONFIG_REVIEW_DIFF, b"unchanged"))

    def test_config_practice_requires_both_source_copies_verifiers_and_the_original_exercise(self):
        tool = "integrations/config_center/review_practice.py"
        paths = {"app/" + tool, "source/" + tool}
        legacy = dict.fromkeys(CONFIG_MEMBERS | CONFIG_FOLLOWUP | CONFIG_REVIEW_DIFF, b"verified")
        check_config_members(legacy)
        current = legacy | dict.fromkeys(paths, b"practice")
        current[PRACTICE_FILE] = (Path(__file__).resolve().parents[1] / PRACTICE_FILE.removeprefix("source/")).read_bytes()
        check_config_members(current)
        for path in paths:
            self.assertTrue(member_admitted(path, stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "CONFIG_PRACTICE_SOURCE_MISMATCH"):
                check_config_members(current | {path: b"changed"})
        for missing in (paths, CONFIG_REVIEW_DIFF, {PRACTICE_FILE}, *({p} for p in paths)):
            with self.assertRaisesRegex(ValueError, "CONFIG_PRACTICE"):
                check_config_members({k: v for k, v in current.items() if k not in missing}
                                     | {"app/START_HERE.zh-CN.md": b"review_practice"})
        with self.assertRaisesRegex(ValueError, "CONFIG_PRACTICE"):
            check_config_members(current | {PRACTICE_FILE: b"changed"})

    def test_config_comparison_requires_both_copies_when_the_guide_uses_it(self):
        legacy = dict.fromkeys(CONFIG_MEMBERS, b"unchanged")
        check_config_members(legacy)
        paired = {**legacy, **dict.fromkeys(CONFIG_COMPARISON, b"same")}
        check_config_members(paired)
        for path in CONFIG_COMPARISON:
            self.assertTrue(member_admitted(path, stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^CONFIG_COMPARISON_MEMBERS$"):
                check_config_members({k: v for k, v in paired.items() if k != path})
            with self.assertRaisesRegex(ValueError, "^CONFIG_COMPARISON_SOURCE_MISMATCH$"):
                check_config_members(paired | {path: b"changed"})
        for prefix in ("", "app/"):
            with self.assertRaisesRegex(ValueError, "^CONFIG_COMPARISON_MEMBERS$"):
                check_config_members(legacy | {prefix + "START_HERE.zh-CN.md": b"demo.config_save_comparison"})
        with self.assertRaisesRegex(ValueError, "^CONFIG_COMPARISON_MEMBERS$"):
            check_config_members(dict.fromkeys(CONFIG_COMPARISON, b"no dependencies"))

    def test_web_evidence_cli_requires_its_app_and_source_modules(self):
        check_evidence_cli_members({})
        files = dict.fromkeys(EVIDENCE_CLI_MEMBERS, b"source bytes")
        check_evidence_cli_members(files)
        for name in sorted(EVIDENCE_CLI_MEMBERS):
            with self.subTest(name=name):
                self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644))
                with self.assertRaisesRegex(ValueError, "^EVIDENCE_CLI_MEMBERS$"):
                    check_evidence_cli_members({path: raw for path, raw in files.items() if path != name})

    def test_batch_verifier_members_are_complete_and_byte_identical_in_both_trees(self):
        check_batch_verifier_members({"source/integrations/jiuwenswarm/saved_request.py": b"legacy"})
        files = dict.fromkeys(BATCH_MEMBERS, b"same source")
        check_batch_verifier_members(files)
        for name in BATCH_MEMBERS:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644), name)
            with self.assertRaisesRegex(ValueError, "^BATCH_VERIFIER_MEMBERS$"):
                check_batch_verifier_members({key: raw for key, raw in files.items() if key != name})
        with self.assertRaisesRegex(ValueError, "^BATCH_VERIFIER_SOURCE_MISMATCH$"):
            check_batch_verifier_members(files | {"app/integrations/openjiuwen/batch_handoff.py": b"changed"})

    def test_request_history_requires_both_copies_when_used_and_preserves_older_packages(self):
        files = dict.fromkeys(BATCH_MEMBERS, b"legacy")
        check_batch_verifier_members(files)
        current = files | dict.fromkeys(HISTORY_MEMBERS, b"history")
        check_batch_verifier_members(current)
        for name in HISTORY_MEMBERS:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644))
            self.assertFalse(member_admitted(name.replace("history", "history_extra"), stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^REQUEST_HISTORY_MEMBERS$"):
                check_batch_verifier_members(files | {name: b"history"})
            with self.assertRaisesRegex(ValueError, "^REQUEST_HISTORY_SOURCE_MISMATCH$"):
                check_batch_verifier_members(current | {name: b"changed"})
        for marker in ({"app/START_HERE.zh-CN.md": b"--investigate-key"},
                       {"app/integrations/openjiuwen/compare_saved_batches.py": b"from .request_history import describe"}):
            with self.assertRaisesRegex(ValueError, "^REQUEST_HISTORY_MEMBERS$"):
                check_batch_verifier_members(files | marker)
        with self.assertRaisesRegex(ValueError, "^BATCH_VERIFIER_MEMBERS$"):
            check_batch_verifier_members(dict.fromkeys(HISTORY_MEMBERS, b"history"))

    def test_verdict_template_is_exact_and_not_a_general_html_exception(self):
        root = Path(__file__).resolve().parents[1]
        current = dict.fromkeys(ANSWER_MEMBERS | BATCH_MEMBERS, b"same") | {
            "source/web/src/features/effectwitness/decisionVerdict.ts": b"decision_review.html",
            **{name: (root / name.removeprefix("source/")).read_bytes().replace(b"\r\n", b"\n")
               for name in (TRACE_FILE, QUESTIONS_FILE, REVIEW_TEMPLATE)},
        }
        check_answer_members(current)
        self.assertTrue(member_admitted(REVIEW_TEMPLATE, stat.S_IFREG | 0o644))
        self.assertFalse(member_admitted("source/demo/other.html", stat.S_IFREG | 0o644))
        for key in (TRACE_FILE, REVIEW_TEMPLATE):
            with self.assertRaisesRegex(ValueError, "^DECISION_REVIEW_TEMPLATE$"):
                check_answer_members({k: v for k, v in current.items() if k != key})
        with self.assertRaisesRegex(ValueError, "^DECISION_REVIEW_TEMPLATE$"):
            check_answer_members(current | {REVIEW_TEMPLATE: current[REVIEW_TEMPLATE] + b" "})

    def test_version_template_is_required_only_for_source_that_uses_it(self):
        root = Path(__file__).resolve().parents[1]
        current = dict.fromkeys(ANSWER_MEMBERS | BATCH_MEMBERS, b"same") | {
            "source/web/src/features/effectwitness/decisionVerdict.ts": b"decision_review.html decision_versions.html",
            **{name: (root / name.removeprefix("source/")).read_bytes().replace(b"\r\n", b"\n")
               for name in (TRACE_FILE, QUESTIONS_FILE, REVIEW_TEMPLATE, VERSION_TEMPLATE)},
        }
        check_answer_members(current)
        self.assertTrue(member_admitted(VERSION_TEMPLATE, stat.S_IFREG | 0o644))
        for key in (VERSION_TEMPLATE, REVIEW_TEMPLATE, TRACE_FILE):
            with self.assertRaisesRegex(ValueError, "^DECISION_REVIEW_TEMPLATE$"):
                check_answer_members({k: v for k, v in current.items() if k != key})
        with self.assertRaisesRegex(ValueError, "^DECISION_REVIEW_TEMPLATE$"):
            check_answer_members(current | {VERSION_TEMPLATE: current[VERSION_TEMPLATE] + b" "})

    def test_peer_template_must_match_the_approved_file_when_used(self):
        root = Path(__file__).resolve().parents[1]
        current = dict.fromkeys(ANSWER_MEMBERS | BATCH_MEMBERS, b"same") | {
            "source/web/src/features/effectwitness/decisionVerdict.ts": b"decision_peers.html",
            **{name: (root / name.removeprefix("source/")).read_bytes().replace(b"\r\n", b"\n")
               for name in (TRACE_FILE, QUESTIONS_FILE, PEER_TEMPLATE)},
        }
        check_answer_members(current)
        self.assertTrue(member_admitted(PEER_TEMPLATE, stat.S_IFREG | 0o644))
        for changed in (current | {PEER_TEMPLATE: current[PEER_TEMPLATE] + b" "},
                        {k: v for k, v in current.items() if k != PEER_TEMPLATE}):
            with self.assertRaisesRegex(ValueError, "^DECISION_REVIEW_TEMPLATE$"):
                check_answer_members(changed)

    def test_refund_verifier_requires_paired_sources_and_the_exact_offline_lock(self):
        root = Path(__file__).resolve().parents[1]
        lock = (root / REFUND_LOCK).read_bytes().replace(b"\r\n", b"\n")
        names = REFUND_FILES | REFUND_RUNTIME | ANSWER_FILES | {PEER_TOOL}
        files = {f"{prefix}/{name}": lock if name == REFUND_LOCK else b"source"
                 for name in names for prefix in ("app", "source")}
        check_refund_members(files)
        legacy = {k: v for k, v in files.items() if not k.endswith("/demo/refund_followup.py")}
        check_refund_members(legacy)
        with self.assertRaisesRegex(ValueError, "^REFUND_VERIFIER_SOURCE_MISMATCH$"):
            check_refund_members(legacy | {"START_HERE.zh-CN.md": b"demo.refund_followup"})
        manual = {k: v for k, v in files.items() if not k.endswith("/" + PAIR)}
        check_refund_members(manual)
        with self.assertRaisesRegex(ValueError, "^REFUND_VERIFIER_SOURCE_MISMATCH$"):
            check_refund_members(manual | {"app/START_HERE.zh-CN.md": b"refund_pair"})
        history = {name: data for name, data in manual.items() if not name.endswith("/demo/refund_retest.py")}
        check_refund_members(history)
        with self.assertRaisesRegex(ValueError, "^REFUND_VERIFIER_SOURCE_MISMATCH$"):
            check_refund_members(history | {"START_HERE.zh-CN.md": b"demo.refund_retest"})
        earlier = {name: data for name, data in history.items() if not name.endswith("/demo/refund_history.py")}
        check_refund_members(earlier)
        with self.assertRaisesRegex(ValueError, "^REFUND_VERIFIER_SOURCE_MISMATCH$"):
            check_refund_members(earlier | {"START_HERE.zh-CN.md": b"demo.refund_history"})
        for name in files:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644), name)
            for altered in (files | {name: b"changed"}, {k: v for k, v in files.items() if k != name}):
                with self.assertRaisesRegex(ValueError, "^REFUND_VERIFIER_SOURCE_MISMATCH$"):
                    check_refund_members(altered)
        with self.assertRaisesRegex(ValueError, "^REFUND_SDK_LOCK_MISMATCH$"):
            check_refund_members(files | {f"{p}/{REFUND_LOCK}": b"wrong lock" for p in ("app", "source")})

    def test_refund_bundle_preserves_prior_layouts_and_denies_unrelated_experiments(self):
        check_refund_members({"app/START_HERE.zh-CN.md": b"earlier version"})
        for prefix in ("", "app/"):
            with self.assertRaisesRegex(ValueError, "^REFUND_VERIFIER_SOURCE_MISMATCH$"):
                check_refund_members({prefix + "START_HERE.zh-CN.md": b"demo.verify_refunds"})
        for prefix in ("app/", "source/"):
            for path in ("demo/openjiuwen_score.py", "demo/unrelated.py", "spikes/rpf-129/other.lock",
                         "spikes/rpf-129/requirements-win-py312.lock.bak", "spikes/rpf-129/ledger.sqlite"):
                self.assertFalse(member_admitted(prefix + path, stat.S_IFREG | 0o644))

    def test_review_papers_requires_only_exact_nonempty_app_source_pairs(self):
        old = dict.fromkeys(ANSWER_MEMBERS | BATCH_MEMBERS | PEER_TOOL_MEMBERS, b"prior")
        check_answer_members(old)
        files = old | dict.fromkeys(PAPER_MEMBERS, b"current")
        check_answer_members(files)
        for name in PAPER_MEMBERS:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644))
            self.assertFalse(member_admitted(name + ".bak", stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^PAPER_MEMBERS$"):
                check_answer_members({k: v for k, v in files.items() if k != name})
            with self.assertRaisesRegex(ValueError, "^PAPER_SOURCE_MISMATCH$"):
                check_answer_members(files | {name: b"changed"})
        with self.assertRaisesRegex(ValueError, "^PAPER_SOURCE_MISMATCH$"):
            check_answer_members(old | dict.fromkeys(PAPER_MEMBERS, b""))
        with self.assertRaisesRegex(ValueError, "^PAPER_MEMBERS$"):
            check_answer_members(old | {"START_HERE.zh-CN.md": b"review_papers"})
        with self.assertRaisesRegex(ValueError, "^PAPER_MEMBERS$"):
            check_answer_members({k: v for k, v in files.items() if k not in PEER_TOOL_MEMBERS})
        for prefix in ("app", "source"):
            for other in ("paper_review.js", "extra.py", "SKILL.md", "connector.zip"):
                self.assertFalse(member_admitted(f"{prefix}/integrations/openjiuwen/{other}", stat.S_IFREG | 0o644))

    def test_round_includes_the_exact_module_pair_when_the_host_uses_it(self):
        prior = dict.fromkeys(PAPER_MEMBERS | PEER_TOOL_MEMBERS | ANSWER_MEMBERS | BATCH_MEMBERS, b"prior")
        check_answer_members(prior)
        upgraded = prior | {key: b"from . import paper_round" for key in PAPER_MEMBERS if key.endswith("review_papers.py")}
        full = upgraded | dict.fromkeys(ROUND_MEMBERS, b"current")
        check_answer_members(full)
        for bad in (upgraded, prior | {"START_HERE.zh-CN.md": b"--save-round"}):
            with self.assertRaisesRegex(ValueError, "^ROUND_MEMBERS$"):
                check_answer_members(bad)
        for name in ROUND_MEMBERS:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644))
            self.assertFalse(member_admitted(name + ".txt", stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^ROUND_MEMBERS$"):
                check_answer_members({k: v for k, v in full.items() if k != name})
            with self.assertRaisesRegex(ValueError, "^ROUND_SOURCE_MISMATCH$"):
                check_answer_members(full | {name: b"other"})
        with self.assertRaisesRegex(ValueError, "^ROUND_SOURCE_MISMATCH$"):
            check_answer_members(full | dict.fromkeys(ROUND_MEMBERS, b""))
        with self.assertRaisesRegex(ValueError, "^PAPER_MEMBERS$"):
            check_answer_members({k: v for k, v in full.items() if k not in PAPER_MEMBERS})

    def test_browser_practice_matches_the_ten_offline_rules_and_all_comparisons(self):
        from ci.paper_practice import comparison_digest, fixture

        raw = (Path(__file__).resolve().parents[1] / PRACTICE_TRIAL.removeprefix("source/")).read_bytes()
        self.assertEqual(raw, fixture())
        self.assertEqual(digest(raw), PRACTICE_TRIAL_PIN)
        self.assertEqual(comparison_digest(), "b0cbd0feb32a742c4a5d30670d97e902ad6243c8c20519e1dd42162fae6c9290")
        self.assertEqual(comparison_digest("compare.html"), "576dd6aaa80d38147ff282747467b19124ac0ef3dbdcfe71232d5050a46b5dfe")

    def test_web_export_requires_its_trusted_template_and_reader_even_when_both_copies_match(self):
        root = Path(__file__).resolve().parents[1]
        sources = {key: (root / key.removeprefix("source/")).read_bytes()
                   for key in (TRIAL_EXPORT, TRIAL_READER, PRACTICE_TRIAL, TRIAL_VIEW)}
        page = (root / CHANGE_PAGE).read_bytes()
        full = sources | dict.fromkeys(CHANGE_PAGES, page)
        with self.assertRaisesRegex(ValueError, "^TRIAL_MEMBERS$"):
            check_answer_members(full)
        for wrong in (full | dict.fromkeys(CHANGE_PAGES, page + b" "), full | {TRIAL_EXPORT: b"wrong"},
                      {k: v for k, v in full.items() if k != TRIAL_EXPORT}):
            with self.assertRaisesRegex(ValueError, "^TRIAL_EXPORT_TEMPLATE$"):
                check_answer_members(wrong)

    def test_browser_trial_requires_its_exact_checked_sample_and_reader(self):
        root = Path(__file__).resolve().parents[1]
        members = {name: (root / name.removeprefix("source/")).read_bytes()
                   for name in (PRACTICE_TRIAL, TRIAL_READER)}
        with self.assertRaisesRegex(ValueError, "^TRIAL_MEMBERS$"):
            check_answer_members(members)
        for name in members:
            with self.assertRaisesRegex(ValueError, "^TRIAL_PRACTICE$"):
                check_answer_members({k: v for k, v in members.items() if k != name})
            with self.assertRaisesRegex(ValueError, "^TRIAL_PRACTICE$"):
                check_answer_members(members | {name: b"wrong"})

    def test_paper_trial_requires_the_tool_and_the_private_comparison_chain(self):
        legacy = dict.fromkeys(ROUND_MEMBERS | PAPER_MEMBERS | PEER_TOOL_MEMBERS | ANSWER_MEMBERS |
                               BATCH_MEMBERS | PAPER_COMPARISON_MEMBERS, b"module")
        legacy.update(dict.fromkeys(CHANGE_PAGES, b"<!--comparison-->"))
        check_answer_members(legacy)
        full = legacy | dict.fromkeys(TRIAL_MEMBERS, b"tool")
        check_answer_members(full)
        with self.assertRaisesRegex(ValueError, "^TRIAL_MEMBERS$"):
            check_answer_members(legacy | {"START_HERE.zh-CN.md": b"paper_trial"})
        with self.assertRaisesRegex(ValueError, "^CHANGE_PAGE_MISSING$"):
            check_answer_members({k: v for k, v in full.items() if k not in CHANGE_PAGES})
        for name in TRIAL_MEMBERS:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644))
            self.assertFalse(member_admitted(name + ".bak", stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^TRIAL_MEMBERS$"):
                check_answer_members({k: v for k, v in full.items() if k != name})
            with self.assertRaisesRegex(ValueError, "^TRIAL_SOURCE_MISMATCH$"):
                check_answer_members(full | {name: b"changed"})

    def test_change_page_pair_follows_the_reader_and_rejects_incomplete_templates(self):
        old = dict.fromkeys(ROUND_MEMBERS | PAPER_MEMBERS | PEER_TOOL_MEMBERS | ANSWER_MEMBERS | BATCH_MEMBERS, b"old")
        reader = old | dict.fromkeys(PAPER_COMPARISON_MEMBERS, b"paper_changes.html")
        both = reader | dict.fromkeys(CHANGE_PAGES, b"<!--comparison-->")
        check_answer_members(both)
        with self.assertRaisesRegex(ValueError, "^CHANGE_PAGE_MISSING$"):
            check_answer_members(reader)
        with self.assertRaisesRegex(ValueError, "^PAPER_COMPARISON_MEMBERS$"):
            check_answer_members({k: v for k, v in both.items() if k not in PAPER_COMPARISON_MEMBERS})
        for name in CHANGE_PAGES:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644))
            self.assertFalse(member_admitted(name + ".bak", stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^CHANGE_PAGE_MISSING$"):
                check_answer_members({k: v for k, v in both.items() if k != name})
            with self.assertRaisesRegex(ValueError, "^CHANGE_PAGE_MISMATCH$"):
                check_answer_members(both | {name: b"changed<!--comparison-->"})
        for raw in (b"", b"<!--comparison-->" * 2):
            with self.assertRaisesRegex(ValueError, "^CHANGE_PAGE_MISMATCH$"):
                check_answer_members(reader | dict.fromkeys(CHANGE_PAGES, raw))

    def test_paper_comparison_requires_both_sources_and_the_round_reader(self):
        old = dict.fromkeys(ROUND_MEMBERS | PAPER_MEMBERS | PEER_TOOL_MEMBERS | ANSWER_MEMBERS | BATCH_MEMBERS, b"old")
        check_answer_members(old)
        full = old | dict.fromkeys(PAPER_COMPARISON_MEMBERS, b"current")
        check_answer_members(full)
        for name in PAPER_COMPARISON_MEMBERS:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644))
            self.assertFalse(member_admitted(name + ".bak", stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^PAPER_COMPARISON_MEMBERS$"):
                check_answer_members({k: v for k, v in full.items() if k != name})
            with self.assertRaisesRegex(ValueError, "^PAPER_COMPARISON_SOURCE_MISMATCH$"):
                check_answer_members(full | {name: b"changed"})
        with self.assertRaisesRegex(ValueError, "^ROUND_MEMBERS$"):
            check_answer_members({k: v for k, v in full.items() if k not in ROUND_MEMBERS})
        with self.assertRaisesRegex(ValueError, "^PAPER_COMPARISON_MEMBERS$"):
            check_answer_members(old | {"app/START_HERE.zh-CN.md": b"compare_papers"})

    def test_peer_tool_is_identical_in_the_application_and_its_source(self):
        files = dict.fromkeys(ANSWER_MEMBERS | BATCH_MEMBERS | PEER_TOOL_MEMBERS, b"same")
        check_answer_members(files)
        for key in PEER_TOOL_MEMBERS:
            self.assertTrue(member_admitted(key, stat.S_IFREG | 0o644))
            for changed in (files | {key: b"changed"}, {k: v for k, v in files.items() if k != key}):
                with self.assertRaisesRegex(ValueError, "^PEER_TOOL_SOURCE_MISMATCH$"):
                    check_answer_members(changed)

    def test_decision_record_requires_the_original_handout_and_exact_trace(self):
        root = Path(__file__).resolve().parents[1]
        current = dict.fromkeys(ANSWER_MEMBERS | BATCH_MEMBERS, b"same") | {
            "source/web/src/features/effectwitness/decisionRecord.ts": b"decisionHistory.json",
            **{name: (root / name.removeprefix("source/")).read_bytes() for name in (TRACE_FILE, QUESTIONS_FILE)},
        }
        check_answer_members(current)
        for missing in (QUESTIONS_FILE, TRACE_FILE):
            with self.assertRaisesRegex(ValueError, "^DECISION_TRACE_DIGEST$"):
                check_answer_members({k: v for k, v in current.items() if k != missing})
        with self.assertRaisesRegex(ValueError, "^DECISION_TRACE_DIGEST$"):
            check_answer_members(current | {TRACE_FILE: current[TRACE_FILE] + b" "})

    def test_anon_questions_are_identical_to_the_public_input_and_have_a_reader(self):
        label = "source/web/src/features/effectwitness/decisionFiles.ts"
        raw = (Path(__file__).resolve().parents[1] / QUESTIONS_FILE.removeprefix("source/")).read_bytes()
        current = dict.fromkeys(ANSWER_MEMBERS | BATCH_MEMBERS, b"same") | {label: b"decisionPractice.json"}
        check_answer_members(current | {QUESTIONS_FILE: raw})
        for bad in ({}, {QUESTIONS_FILE: raw + b" "}):
            with self.assertRaisesRegex(ValueError, "^DECISION_HANDOUT_DIGEST$"):
                check_answer_members(current | bad)
        with self.assertRaisesRegex(ValueError, "^ANSWER_MEMBERS$"):
            check_answer_members({QUESTIONS_FILE: raw})

    def test_answer_questions_requires_the_exact_public_side_in_both_directories(self):
        old = dict.fromkeys(BATCH_MEMBERS, b"prior")
        check_answer_members(old)
        guide = {"START_HERE.zh-CN.md": b"answer_questions"}
        with self.assertRaisesRegex(ValueError, "^ANSWER_MEMBERS$"):
            check_answer_members(old | guide)
        files = old | guide | dict.fromkeys(ANSWER_MEMBERS, b"public")
        check_answer_members(files)
        for name in ANSWER_MEMBERS:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644))
            self.assertFalse(member_admitted(name + ".bak", stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^ANSWER_MEMBERS$"):
                check_answer_members({k: v for k, v in files.items() if k != name})
            with self.assertRaisesRegex(ValueError, "^ANSWER_SOURCE_MISMATCH$"):
                check_answer_members(files | {name: b"other"})
        with self.assertRaisesRegex(ValueError, "^ANSWER_MEMBERS$"):
            check_answer_members(dict.fromkeys(ANSWER_MEMBERS, b"public"))

    def test_series_requires_both_copies_and_history_in_current_packages(self):
        old = dict.fromkeys(BATCH_MEMBERS | HISTORY_MEMBERS, b"prior")
        check_batch_verifier_members(old)
        current = old | dict.fromkeys(SERIES_MEMBERS, b"current")
        check_batch_verifier_members(current)
        for name in SERIES_MEMBERS:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644))
            self.assertFalse(member_admitted(name.replace("series", "series_extra"), stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^SERIES_MEMBERS$"):
                check_batch_verifier_members({k: v for k, v in current.items() if k != name})
            with self.assertRaisesRegex(ValueError, "^SERIES_SOURCE_MISMATCH$"):
                check_batch_verifier_members(current | {name: b"changed"})
        with self.assertRaisesRegex(ValueError, "^SERIES_MEMBERS$"):
            check_batch_verifier_members(old | {"app/START_HERE.zh-CN.md": b"investigate_series"})
        with self.assertRaisesRegex(ValueError, "^REQUEST_HISTORY_MEMBERS$"):
            check_batch_verifier_members({k: v for k, v in current.items() if k not in HISTORY_MEMBERS})

    def test_comparison_reader_requires_paired_files_and_the_series_verifier(self):
        base = dict.fromkeys(BATCH_MEMBERS | HISTORY_MEMBERS | SERIES_MEMBERS, b"paired")
        current = base | dict.fromkeys(COMPARISON_MEMBERS, b"comparison")
        check_batch_verifier_members(base)
        check_batch_verifier_members(current)
        for member in COMPARISON_MEMBERS:
            self.assertTrue(member_admitted(member, stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^COMPARISON_MEMBERS$"):
                check_batch_verifier_members({k: v for k, v in current.items() if k != member})
            with self.assertRaisesRegex(ValueError, "^COMPARISON_SOURCE_MISMATCH$"):
                check_batch_verifier_members(current | {member: b"changed"})
        with self.assertRaisesRegex(ValueError, "^COMPARISON_MEMBERS$"):
            check_batch_verifier_members(base | {"app/" + SERIES_FILE: b"brief_comparison"})

    def test_agent_examples_bind_both_files_the_kit_and_reader(self):
        root = Path(__file__).resolve().parents[1]
        members = dict.fromkeys(BATCH_MEMBERS | HISTORY_MEMBERS | SERIES_MEMBERS | COMPARISON_MEMBERS, b"paired")
        samples = {name: (root / name.removeprefix("source/")).read_bytes()
                   for name in [*REPLY_EXAMPLES, PRACTICE_FILE]}
        current = members | samples
        check_batch_verifier_members(current)
        for missing in REPLY_EXAMPLES:
            for change in (None, samples[missing][:-1], b"wrong"):
                broken = current.copy()
                if change is None:
                    del broken[missing]
                else:
                    broken[missing] = change
                with self.assertRaisesRegex(ValueError, "^SERIES_COMPARISON_DIGEST$"):
                    check_batch_verifier_members(broken)
        for marker in ({"source/web/src/features/effectwitness/seriesAgentPractice.ts": b"source"},
                       {"app/START_HERE.zh-CN.md": b"--check-comparison"},
                       {"START_HERE.zh-CN.md": b"seriesCheckout.json"}):
            with self.assertRaisesRegex(ValueError, "^SERIES_COMPARISON_DIGEST$"):
                check_batch_verifier_members(members | marker)
        with self.assertRaisesRegex(ValueError, "^COMPARISON_MEMBERS$"):
            check_batch_verifier_members({k: v for k, v in current.items() if k not in COMPARISON_MEMBERS})
        with self.assertRaisesRegex(ValueError, "^SERIES_PRACTICE_DIGEST$"):
            check_batch_verifier_members({k: v for k, v in current.items() if k != PRACTICE_FILE})

    def test_partial_handoffs_require_both_exact_examples_and_the_existing_reader(self):
        root = Path(__file__).resolve().parents[1]
        members = dict.fromkeys(BATCH_MEMBERS | HISTORY_MEMBERS | SERIES_MEMBERS | COMPARISON_MEMBERS, b"paired")
        prefix = "source/web/src/features/effectwitness/"
        reader = prefix + "seriesAgentPractice.ts"
        examples = [prefix + "seriesPartialBanner.json", prefix + "seriesPartialCheckout.json"]
        saved = {key: (root / key.removeprefix("source/")).read_bytes() for key in [*REPLY_EXAMPLES, PRACTICE_FILE]}
        # Earlier archives only include the three-batch examples.
        legacy = members | saved | {reader: b'import banner from "./seriesBanner.json?raw";'}
        check_batch_verifier_members(legacy)
        pair = {key: (root / key.removeprefix("source/")).read_bytes() for key in examples}
        current = members | saved | pair | {reader: (root / reader.removeprefix("source/")).read_bytes()}
        check_batch_verifier_members(current)
        for key in examples:
            for change in (None, b"wrong", pair[key][:-1], pair[key][:-1] + b"\r\n"):
                files = current.copy()
                if change is None:
                    del files[key]
                else:
                    files[key] = change
                with self.assertRaisesRegex(ValueError, "^SERIES_PARTIAL_DIGEST$"):
                    check_batch_verifier_members(files)
        for key, value in (
            (reader, current[reader]), (prefix + "AgentExercise.tsx", b"partialExample"),
            ("app/START_HERE.zh-CN.md", b"seriesPartialCheckout.json"),
            ("README-COMPLETE.zh-CN.md", b"seriesPartialBanner.json"),
            (examples[0], pair[examples[0]]),
        ):
            with self.assertRaisesRegex(ValueError, "^SERIES_PARTIAL_DIGEST$"):
                check_batch_verifier_members(legacy | {key: value})
        for missing, code in (
            (COMPARISON_MEMBERS, "COMPARISON_MEMBERS"), (SERIES_MEMBERS, "COMPARISON_MEMBERS"),
            ({PRACTICE_FILE}, "SERIES_PRACTICE_DIGEST"), (set(REPLY_EXAMPLES), "SERIES_COMPARISON_DIGEST"),
        ):
            with self.assertRaisesRegex(ValueError, f"^{code}$"):
                check_batch_verifier_members({k: v for k, v in current.items() if k not in missing})

    def test_series_practice_is_exact_and_requires_a_verifier(self):
        current = dict.fromkeys(BATCH_MEMBERS | HISTORY_MEMBERS | SERIES_MEMBERS, b"paired")
        raw = (Path(__file__).resolve().parents[1] / PRACTICE_FILE.removeprefix("source/")).read_bytes()
        self.assertEqual(digest(raw), PRACTICE_SHA256)
        check_batch_verifier_members(current | {PRACTICE_FILE: raw})
        with self.assertRaisesRegex(ValueError, "^SERIES_MEMBERS$"):
            check_batch_verifier_members({PRACTICE_FILE: raw})
        for prefix in ("", "app/"):
            guide = {prefix + "START_HERE.zh-CN.md": b"seriesPractice.json"}
            with self.assertRaisesRegex(ValueError, "^SERIES_PRACTICE_DIGEST$"):
                check_batch_verifier_members(current | guide)
        for damaged in (raw[:-1], raw[:-1] + b"\r\n", raw.replace(b"CHECKOUT", b"CHECK0UT")):
            with self.assertRaisesRegex(ValueError, "^SERIES_PRACTICE_DIGEST$"):
                check_batch_verifier_members(current | {PRACTICE_FILE: damaged})

    def test_brief_requires_the_tool_verifier_and_matching_registration_sources(self):
        legacy = dict.fromkeys(WORKSWARM_MEMBERS | SERIES_MEMBERS, b"paired")
        check_workswarm_members(legacy)
        current = legacy | dict.fromkeys(BRIEF_MEMBERS, b"registration")
        check_workswarm_members(current)
        for name in current:
            with self.assertRaisesRegex(ValueError, "^BRIEF_MEMBERS$"):
                check_workswarm_members({k: v for k, v in current.items() if k != name})
        with self.assertRaisesRegex(ValueError, "^BRIEF_MEMBERS$"):
            check_workswarm_members(legacy | {"app/integrations/jiuwenswarm/mcp_readonly.py": b"prepare_series"})
        with self.assertRaisesRegex(ValueError, "^BRIEF_SOURCE_MISMATCH$"):
            check_workswarm_members(current | {"app/" + BRIEF_FILE: b"changed"})

    def test_workswarm_package_requires_a_matched_app_and_source_pair(self):
        guide = {"app/START_HERE.zh-CN.md": b"--format workswarm-json"}
        older = {"source/integrations/jiuwenswarm/mcp_readonly.py": b"older source"}
        check_workswarm_members(older)
        with self.assertRaisesRegex(ValueError, "^WORKSWARM_MEMBERS$"):
            check_workswarm_members(older | guide)
        complete = dict.fromkeys(WORKSWARM_MEMBERS, b"current source") | guide
        check_workswarm_members(complete)
        for name in WORKSWARM_MEMBERS:
            self.assertTrue(member_admitted(name, stat.S_IFREG | 0o644))
            with self.assertRaisesRegex(ValueError, "^WORKSWARM_MEMBERS$"):
                check_workswarm_members({member: raw for member, raw in complete.items() if member != name})
        with self.assertRaisesRegex(ValueError, "^WORKSWARM_SOURCE_MISMATCH$"):
            check_workswarm_members(complete | {"app/integrations/jiuwenswarm/probe_saved_batch.py": b"other"})

    def test_rehashed_archives_retain_semantic_boundary(self):
        files = dict.fromkeys(REQUIRED - {"bundle-manifest.json"}, b"fixture")
        for name in list(files):
            if name.startswith("app/runtime/"):
                files["source/" + name[4:]] = files[name]
        source = "1" * 40
        schema = "runproof-competition-complete/v1"
        entry = lambda name, raw: {"path": name, "bytes": len(raw), "sha256": digest(raw)}
        files["app/bundle-manifest.json"] = json.dumps({
            "schema": schema, "source_commit": source,
            "members": [entry("site/index.html", files["app/site/index.html"])]}).encode()
        manifest = {"schema": schema, "source_commit": source, "issuer": "NOT_ESTABLISHED",
                    "release_eligible": False, "mode": ["OFFLINE_REFERENCE_AGENT", "RULE_POLICY", "PROVIDER_0"],
                    "members": [entry(n,v) for n,v in files.items()]}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for field, changes in (("mode", [None, "OFFLINE_REFERENCE_AGENT", ["LIVE"]]),
                                   ("issuer", [None, 1, "EXTERNAL"]), ("release_eligible", [None, 0, True])):
                for value in changes:
                    with self.subTest(field=field, value=value):
                        altered = manifest.copy()
                        if value is None:
                            del altered[field]
                        else:
                            altered[field] = value
                        archive = root / "candidate.zip"
                        with ZipFile(archive, "w") as z:
                            from zipfile import ZipInfo
                            for name, raw in (files | {"bundle-manifest.json": json.dumps(altered).encode()}).items():
                                info = ZipInfo(name)
                                info.external_attr = (stat.S_IFREG | 0o644) << 16
                                z.writestr(info, raw)
                        Path(str(archive) + ".sha256").write_text(digest(archive.read_bytes()) + "  " + archive.name)
                        with self.assertRaisesRegex(ValueError, "^MANIFEST_BOUNDARY$"):
                            verify_extract(archive, root / "extract")

    def test_archive_escape_link_and_executable_refused(self):
        for name in ("../x", "app/site/../start.ps1", ".local/ledger", "app/site/assets/a.js.map",
                     "source/spikes/rpf-1/run.json", "source/runtime/.env", "app/site/assets/x.exe"):
            self.assertFalse(member_admitted(name, stat.S_IFREG | 0o644))
        self.assertFalse(member_admitted("app/start.ps1", stat.S_IFLNK | 0o777))
        self.assertFalse(member_admitted("app/start.ps1", stat.S_IFREG | 0o755))
        self.assertTrue(member_admitted("app/start.ps1", stat.S_IFREG | 0o644))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("target", type=Path)
    args = p.parse_args()
    print(json.dumps(verify_extract(args.archive, args.target)))
