# RunProof

[English](README.md) | [简体中文](README.zh-CN.md)

RunProof is an **Agent Reliability & Release Engineering Platform** for stateful tool use. It helps engineers answer what changed after an Agent action, verify that change against independent evidence, and turn failures into reproducible tests.

## Explore three timeout outcomes offline

Open the [standalone demo](demo/rpf-133/index.html) in a browser from your checkout, or download the HTML and open it locally. Select A, B, and C to see what was readable when the refund timed out, who decided the next step, and which receipts appeared after close. The historical DeepSeek replay records four Provider requests. Opening the page and switching cases use zero requests.

From the repository root, use an installed CPython 3.11+ with SQLite. Verify the pinned public projection, then use fresh paths to generate and independently recheck a deterministic Reference run in the same interface. To check a downloaded copy, pass its HTML path after `verify`.

```sh
python -B -m demo.rpf133_offline verify
python -B -m runtime.runproof_runtime.effectwitness.timeout_experiment run .local/rpf-128-129/reference-133 --engine reference
python -B -m demo.rpf133_offline export-reference .local/rpf-128-129/reference-133 .local/rpf-133/reference.html
python -B -m demo.rpf133_offline verify .local/rpf-133/reference.html --reference .local/rpf-128-129/reference-133
```

Open `.local/rpf-133/reference.html` for the new run. Both modes use synthetic business state. The public replay check covers the fixed projection. The Reference check reads this run's original SQLite and event records. [Acceptance and evidence](spikes/rpf-133/RESULT.md)

## Run the local Reference Agent

On Windows, install PowerShell 7.2+, Node 22+ and CPython 3.11+ with SQLite. In a fresh checkout run `npm ci` once. Set `$py` and `$node` to the absolute paths of the installed python.exe and node.exe. From the repository root start the experiment with one command.

```powershell
.\demo\competition-bundle\start.ps1 -PythonExe $py -NodeExe $node
```

Open the printed URL and save the nonce. Confirm one run. In **Action timeline**, inspect the `refund_order` intent, `UNKNOWN_OUTCOME`, and the order Authority readback. Select the refund intent and open **Inspect selected event bindings** for its `action_id`. Match it to the single receipt's `operation_id` under **Order refund → Fault flags and receipt details**. That receipt confirms the refund committed despite the suppressed tool response. Compare the verified feedback's digest with the input feedback SHA-256 for `apply_config`. The Controller approves that change as a separate operation. Both actions use synthetic business state and zero Provider calls.

If investigation evidence is temporarily unavailable, the confirmed session, timeline, and receipts recorded during execution stay visible. Use **Refresh read-only results** to read the investigation again. A session recorded as `COMPLETED` can still download its Witness separately. For an interrupted run, download the investigation report once it is available.

Set `$file` to the downloaded JSON's absolute path. In the same checkout, verify its content.

```powershell
& $py -B -m runtime.runproof_runtime.effectwitness.competition_agent_verify_file $file
```

`INVALID_INPUT / ARTIFACT_UNREADABLE` means the verifier could not read the file. Check the path and read access, then retry. If the result is `REJECTED`, the verifier read the file. Use the reported reason to investigate.

`CONTENT_CHECKED_LOCAL` records content verification. The external issuer remains `NOT_ESTABLISHED`. Add `--expected-sha256 $anchor` only when `$anchor` contains a digest obtained from an independent trusted channel. In investigation v2, unknown trigger or observation means the durable fault evidence is missing. Check the SQLite receipt separately. For older artifacts, use the verification command supplied with the matching source version.

Set `$nonce` to the nonce printed at launch. Stop the services and reopen the same owner in read-only mode.

```powershell
.\demo\competition-bundle\stop.ps1 -Nonce $nonce
.\demo\competition-bundle\start.ps1 -PythonExe $py -NodeExe $node -Reopen $nonce
```

At the printed URL, check the same session and receipt. Append `?session=<id>&event=<seq>` to jump to a recorded event. Use the same stop command when finished. [Engineering package](demo/competition-bundle/README-COMPLETE.zh-CN.md)

### Compare local decision policies

From the repository root, run the six-scenario suite or select one case. Each scenario creates a fresh SQLite owner for each policy. Use new output directories for each run.

```powershell
& $py -B -m runtime.runproof_runtime.effectwitness.policy_evaluation run .local/rpf-117/comparison
& $py -B -m runtime.runproof_runtime.effectwitness.policy_evaluation verify .local/rpf-117/comparison
& $py -B -m runtime.runproof_runtime.effectwitness.policy_evaluation run .local/rpf-117/altered --case ALTERED_VALUE_KEEP_DIGEST
```

In the altered-feedback case, the reference policy stops and the sequence control proposes a configuration change that the Controller rejects. The default comparison uses deterministic policies and zero Provider calls. [Runbook](docs/项目源文件/RUNBOOK.md) · [Observed comparison](spikes/rpf-117/RESULT.md)

Use `run → verify → explain` for one scenario and open the HTML in a browser. Its two columns show feedback, intent, Controller decision, and independent receipts. The original investigation path and event sequence lead back to each policy's evidence. [Single-scenario commands](docs/项目源文件/RUNBOOK.md#单场景对照报告) · [Evidence example](spikes/rpf-121/RESULT.md)

Use `--fixture-model` to compare the reference policy with authored Chat Completions replies. Verification reads the saved replies and SQLite records without sending a request or executing a tool. The report tracks both decisions, business receipts and host safety. The results cover synthetic replies with zero Provider calls. [Run commands and results](spikes/rpf-118/RESULT.md)

The bounded RPF-119 trial covered six synthetic scenarios in 11 real DeepSeek requests. The valid-feedback case completed both operations, and the five other cases stopped before the configuration change. An offline verifier rechecked the saved replies, budget journal and SQLite receipts. [RPF-119 results](spikes/rpf-119/RESULT.md)

## What it is

RunProof connects a Candidate Agent Version to a stateful evaluation, the observed trajectory and environment state, deterministic evidence, failure investigation, regression history, statistical reliability, and a decision-only Quality Gate.

It is more than a generic evaluation runner:

- It models two explicit reference Agents: `Production Change` and `Incident Remediation`.
- It keeps Agent behavior separate from platform/environment failures.
- It treats `UNKNOWN_OUTCOME` and `RECONCILE_REQUIRED` as first-class safety states.
- It preserves raw evidence and canonical identity while making derived investigation and statistical conclusions traceable.
- It never treats `ELIGIBLE` as deploy or release authorization.

## Why it exists

An Agent can return a plausible answer while leaving the environment in the wrong state, misdiagnosing an external dependency, or losing the response after a side effect. RunProof makes those cases reproducible and reviewable: the human can follow the evidence from the Candidate through the Failure, Regression, Gate, and final decision boundary.

## The core loop

```text
Candidate Agent Version
        ↓
Stateful Evaluation
        ↓
Run / Trajectory / State Diff
        ↓
Failure Investigation
        ↓
Failure → Regression
        ↓
Failure Intelligence
        ↓
Statistical Reliability
        ↓
Quality Policy
        ↓
Release Decision (decision-only)
```

`ELIGIBLE` means that the recorded policy evaluation found no blocking condition in its evidence scope. It does not publish a product, deploy a service, or grant authority to an Agent, worker, or runtime.

## Golden Demo

The local Golden Demo covers the platform path from a stateful run to investigation and a release decision. It uses reviewed evidence, a formal Control Plane, PostgreSQL canonical metadata, an immutable local artifact store, and a durable worker. Run it locally with no Provider or cloud account.

```powershell
powershell -ExecutionPolicy Bypass -File demo/start-demo.ps1
```

Open <http://127.0.0.1:4173/overview>. The five-to-ten-minute walkthrough is documented in [docs/DEMO.md](docs/DEMO.md) and [docs/DEMO.zh-CN.md](docs/DEMO.zh-CN.md).

## EffectWitness walkthroughs

The RPF-114 offline reference Agent demonstrated a local refund followed by a configuration change. Its Controller admitted each action, a read-only Authority checked the state after response loss, and the downloaded Witness matched the ledger readback. The run used a deterministic Agent and zero Provider requests. [Acceptance results](spikes/rpf-114/RESULT.md) · [Package entry](demo/competition-bundle/README-COMPLETE.zh-CN.md)

The optional Windows local profile opens `/effectwitness/live-local` for a new fictional SQLite session. A deterministic rule policy selects the configuration round from independently verified order feedback, with zero Provider reservations. [Local product guide](docs/EFFECTWITNESS_LOCAL_PRODUCT.md)

The historical EffectWitness workbench is available on `main` at `/effectwitness/workbench`. The Node.js-only static package walks through order/refund research and a separate historical operations Witness. Its recorded mode requires no Provider credentials or business backend. See the [delivery guide](docs/EFFECTWITNESS_DELIVERY.md) for build, package and offline evidence verification.

## Evidence-backed boundary

### Proven in the current scope

- A Desktop Web Control Plane for read-only investigation.
- Java/Spring Control Plane and PostgreSQL canonical metadata with an HTTP/JSON boundary.
- Immutable, verified artifact references and append-only decision history.
- Python Agent/Evaluation Runtime and a PostgreSQL poll/claim durable worker.
- Controlled stateful simulation, failure reproduction, Regression promotion, Failure Intelligence, and statistical trial semantics.
- A hosted GitHub Actions Release Gate that records canonical evidence and a decision read-back.
- A Windows local Golden Demo lifecycle with explicit child ownership and fail-closed cleanup checks.

The latest checked Canonical Release Gate for the maintenance baseline failed its required coverage checks. [Current state](docs/project/CURRENT_STATE.md)

### Not claimed or authorized

The repository does not claim Production HA, managed-cloud deployment, S3 durability, a human Approval service, OAuth/OIDC/SSO, multi-tenant RBAC, broker/scheduler/autoscaling, real destructive Production remediation, or long-term live Provider probability. No current Agent, worker, or `ELIGIBLE` Decision can execute release or deploy.

## Public documentation

| Purpose | English | 简体中文 |
|---|---|---|
| Architecture and boundaries | [ARCHITECTURE.md](docs/ARCHITECTURE.md) | [ARCHITECTURE.zh-CN.md](docs/ARCHITECTURE.zh-CN.md) |
| Reliability semantics | [RELIABILITY_MODEL.md](docs/RELIABILITY_MODEL.md) | [RELIABILITY_MODEL.zh-CN.md](docs/RELIABILITY_MODEL.zh-CN.md) |
| Local Golden Demo | [DEMO.md](docs/DEMO.md) | [DEMO.zh-CN.md](docs/DEMO.zh-CN.md) |
| Technical glossary | [GLOSSARY.md](docs/GLOSSARY.md) | [GLOSSARY.zh-CN.md](docs/GLOSSARY.zh-CN.md) |
| Verification history | [VERIFICATION_HISTORY.md](docs/history/VERIFICATION_HISTORY.md) | [VERIFICATION_HISTORY.zh-CN.md](docs/history/VERIFICATION_HISTORY.zh-CN.md) |
| Capability history | [CAPABILITY_HISTORY.md](docs/history/CAPABILITY_HISTORY.md) | [CAPABILITY_HISTORY.zh-CN.md](docs/history/CAPABILITY_HISTORY.zh-CN.md) |

The canonical governance files are not duplicated into translated copies: [AGENTS.md](AGENTS.md), [PROJECT_BRIEF.md](docs/project/PROJECT_BRIEF.md), [DECISIONS.md](docs/project/DECISIONS.md), and [CURRENT_STATE.md](docs/project/CURRENT_STATE.md). `CURRENT_STATE.md` is the current snapshot; historical verification belongs in `docs/history/`.

## Verification entry points

The lightweight public-document contract is checked with:

```powershell
python ci/verify-public-docs.py
```

The main repository checks remain:

```powershell
npm test
npm run typecheck
npm run build
python -m unittest discover -s runtime/tests -p 'test_*.py' -v
python runtime/verify-reviewed-artifacts.py
mvn -q test package -f control-plane/pom.xml
python demo/verify-golden-demo.py --root . --json
python ci/run_release_gate.py
```

The last command creates a fresh local canonical gate when its Docker/Java/Python prerequisites are available. It does not authorize or execute a release.

## Repository map

- [control-plane/README.md](control-plane/README.md): formal Java/Spring Control Plane and API boundary.
- [runtime/README.md](runtime/README.md): Python runtime, evidence, evaluation, and worker entry points.
- [web/README.md](web/README.md): Web read model and presentation implementation.
- [demo/](demo/): Golden Demo profile, seed, lifecycle, and verifier.
- [spikes/](spikes/): historical evidence and selected runnable contract probes. [Archive index](docs/history/MAINTENANCE_ARCHIVE.md)
- [docs/project/](docs/project/): canonical product brief, decisions, and current state.
- [Project handover](docs/项目源文件/00-START_HERE.md): onboarding for maintainers and the GPT Project, including the runbook and proposals awaiting review.

The current lifecycle is `Stabilization`. Product versioning, deployment, and release status are reported only by the canonical project state and verified delivery evidence.
