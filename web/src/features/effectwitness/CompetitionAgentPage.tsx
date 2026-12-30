import { newRequestId } from "../../app/browserChecks";
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { navigate } from "../../app/navigation";
import { AgentEntry } from "./AgentEntry";
import { InquiryDesk } from "./InquiryDesk";

declare const __RPF_INQUIRY__: boolean;
import { AppShell } from "../../components/AppShell";
import { useI18n, type Locale } from "../../i18n";
import { ConfigSaveVerification } from "./ConfigSaveVerification";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { HandoffSummary } from "./HandoffSummary";
import { refundObservation } from "./refundObservation";
import { configurationProgress } from "./configurationProgress";
import {
  amountInReport, executionReadback, readbackDiffers, receiptAmount, refundReceiptPositions, refundReviewNote,
} from "./executionReadback";
import { downloadEvidence } from "./evidenceDownload";
import {
  AgentLookupFailure, agentApi, agentExportAvailability, agentMode, investigationSchema, mayStart,
  normalizeAgentRequestId, normalizeAgentSessionId,
  readAgentInvestigation, readAgentSession, readAgentWitness, readHandoffInvestigation,
  type AgentCapability, type AgentEvent, type AgentInvestigation, type AgentSession, type Snapshot,
} from "./competitionAgentApi";
import { readPendingRequest, savePendingRequest, subscribeToPendingRequest } from "./competitionAgentPending";
import { investigationSessionUnconfirmed, investigationSourceMismatch, SessionNotAdmitted } from "./productLocalApi";
import "./competition-agent.css";

const route = "/effectwitness/agent";
type RecoveryRequest = { requestId: string; ownerId: string };
type PreflightStop =
  | { reason: "directoryChanged"; expectedOwner: string; currentOwner: string }
  | { reason: "admissionChanged" | "checksUnavailable" | "noRequestId" };
type SubmissionReply = "rejected" | "unconfirmed";
type SubmissionFeedback =
  | ({ kind: SubmissionReply } & RecoveryRequest)
  | ({ kind: "notSent" } & PreflightStop);
type SubmissionPhase = "checking" | "issued";

function requestRecoveryPath({ requestId, ownerId }: RecoveryRequest) {
  return `${route}?${new URLSearchParams({ request: requestId, owner: ownerId })}`;
}

const eventLabels: Record<string, [string, string]> = {
  CONTRACTS_FROZEN: ["合同冻结", "Contracts frozen"],
  AGENT_OBSERVATION: ["Agent 读取当前观察", "Agent observation"],
  AGENT_INTENT: ["Agent 提交工具意图", "Agent tool intent"],
  GATE_DECISION: ["Controller 判定", "Controller decision"],
  WRITE_INTENT: ["登记写入意图", "Write intent"],
  UNKNOWN_OBSERVED: ["订单响应未知", "Unknown order outcome"],
  AUTHORITY_READBACK: ["Authority 独立读回", "Authority readback"],
  VERIFIED_FEEDBACK: ["核验结果进入反馈", "Verified feedback"],
  AGENT_REPLAN: ["Agent 开始重新规划", "Agent replans"],
  OPS_EFFECT: ["配置工具已返回", "Configuration tool returned"],
  WITNESS_FROZEN: ["Witness 已冻结", "Witness frozen"],
  EXECUTION_STOPPED: ["执行停止", "Execution stopped"],
};
const compareReplies = "/effectwitness/workbench?view=series&mode=compare";
const links = [
  ["/effectwitness/workbench", "证据工作台", "Evidence workbench"],
  ["/agents", "Agent 版本", "Agent versions"], ["/evaluations", "评估", "Evaluations"],
  ["/failures", "故障案例", "Failure cases"], ["/regressions", "回归", "Regressions"],
  ["/release-decisions", "质量门禁", "Quality gates"],
];
const keyEvents = new Set(["AGENT_OBSERVATION", "AGENT_INTENT", "GATE_DECISION", "WRITE_INTENT", "UNKNOWN_OBSERVED", "AUTHORITY_READBACK",
  "VERIFIED_FEEDBACK", "AGENT_REPLAN", "OPS_EFFECT", "WITNESS_FROZEN", "EXECUTION_STOPPED"]);
const eventValue = (event: AgentEvent) => event.data.intent?.tool ?? event.data.verdict
  ?? event.data.domain ?? event.data.status ?? event.data.reason ?? event.data.action_id;

const faultLabels = [
  ["planned", "计划注入", "Planned"],
  ["triggered", "已触发", "Triggered"],
  ["observed", "已观察", "Observed"],
  ["agent_exposed", "Agent 收到原始故障", "Agent saw the raw fault"],
] as const;
const investigationEffects = new Map<string, [string, string]>([
  ["COMMITTED", ["本次读回确认效果", "Effect confirmed by this readback"]],
  ["NO_EFFECT_OBSERVED", ["本次读回未发现变化", "No change observed in this readback"]],
  ["STATE_RECEIPT_MISMATCH", ["当前状态与收据不一致", "Current state and receipts disagree"]],
  ["UNCONFIRMED", ["本次读回无法确认效果", "Effect could not be confirmed in this readback"]],
]);
const manualReview: [string, string] = ["转人工核对。暂停再次发起写入，并保留调查报告。",
  "Send for manual review. Pause further writes and keep the investigation report."];
const investigationActions = new Map<string, [string, string]>([
  ["MANUAL_REVIEW_NO_REPLAY", manualReview],
  ["VERIFY_ORIGINAL_WITNESS", ["下载原 Agent Witness，独立复核执行时的完成记录。",
    "Download the original Agent Witness to verify the completion recorded during execution."]],
]);
const unrecordedCommit = "COMMITTED_WITHOUT_RECORDED_WRITE_INTENT";
const investigationGaps = new Map<string, [string, string]>([
  [unrecordedCommit, ["已查到业务效果和收据。原会话缺少对应的写入发起记录。请按操作编号对照收据和可信的执行记录，核对由谁发起。",
    "The readback confirms the effect and its receipt. The original session has no matching record of starting the write. Compare the receipt with trusted execution records using the operation ID to check who initiated it."]],
  [readbackDiffers, ["本次查到的状态或收据与执行时的已验证记录不同。请对照两个时点的记录。",
    "Current state or receipts differ from the verified execution record. Compare the records from both points in time."]],
  ["NO_PERSISTED_BEFORE", ["原会话缺少写入前的状态记录。", "The original session has no saved record of the state before the write."]],
  ["TARGET_ABSENT", ["未找到用于只读核对的目标数据库。", "The target database for read-only reconciliation could not be found."]],
  ["TARGET_UNREADABLE", ["无法读取目标数据库。请保留原件并检查文件是否可读。",
    "The target database could not be read. Preserve the original and check whether the file is readable."]],
  ["AUTHORITY_IDENTITY_MISMATCH", ["目标数据库的身份与此会话不符。请核对原目录和数据库。",
    "The target database identity does not match this session. Check the original directory and database."]],
  ["AUTHORITY_OPERATION", ["收据与这次要核对的操作不符。请检查操作编号。",
    "A receipt does not match the operation under investigation. Check the operation ID."]],
  ["AUTHORITY_STATE", ["无法核对目标数据库里的状态记录。请保留原数据库。",
    "The state record in the target database could not be verified. Preserve the original database."]],
  ["SQLITE_WAL_UNSUPPORTED", ["当前只读入口无法核对这种 SQLite 日志模式。请保留数据库和伴随文件。",
    "This read-only entry point cannot check this SQLite journal mode. Preserve the database and its companion files."]],
  ["EFFECT_EVIDENCE_INCOMPLETE", ["结论还缺少能相互印证的状态和收据。请核对两份记录。",
    "The conclusion needs corroborating state and receipt records. Check both records."]],
  ["FAULT_EVENT_NOT_PERSISTED", ["缺少持久化故障事件。业务收据可单独核对。",
    "The fault event was not persisted. The business receipt can be checked separately."]],
]);
const sourceRecoveryCommand = [
  "$module = 'runtime.runproof_runtime.effectwitness.competition_agent_source_match'",
  "$paths = @(& $py -B -c 'from runtime.runproof_runtime.effectwitness.competition_agent_source_match import SOURCE_PATHS; print(*SOURCE_PATHS.values(), sep=chr(10))')",
  "if ($LASTEXITCODE -ne 0 -or !$paths.Count) { throw 'SOURCE_PATHS_UNAVAILABLE' }",
  "$candidates = @(git --no-lazy-fetch --no-replace-objects --no-optional-locks --literal-pathspecs rev-list --first-parent --max-count=6 HEAD -- @paths)",
  "if ($LASTEXITCODE -ne 0 -or !$candidates.Count) { throw 'SOURCE_CANDIDATES_UNAVAILABLE' }",
  "& $py -B -m $module $file @candidates",
].join("\n");

function savedDigestArguments(anchor: "$anchor" | "$witnessAnchor") {
  return [
    "$verifyArgs = @()",
    `if (${anchor}) {`,
    `    $verifyArgs = @('--expected-sha256', ${anchor}.ToLowerInvariant())`,
    "}",
  ];
}

function verifyWithMatchedSourceCommand(label: Label) {
  return [
    ...savedDigestArguments("$anchor"),
    `${fileVerificationCommand("$file")} @verifyArgs --source-commit $commit ${label("--summary zh-CN", "--summary en-US")}`,
  ].join("\n");
}

type EvidenceFocus = "operation" | "receipt";

function verifyInvestigationAndWitnessCommand(label: Label, focus?: EvidenceFocus) {
  const selection = focus ? ` --${focus} $${focus}` : "";
  const missingId = {
    operation: label("请先填写完整的操作编号。", "Set the full operation ID first."),
    receipt: label("请先填写完整的收据编号。", "Set the full receipt ID first."),
  };
  return [
    ...(focus ? [`if (!$${focus}) { throw '${missingId[focus]}' }`] : []),
    "$verifyArgs = @()",
    "$verifyFile = $file",
    "$verifyDigest = $anchor",
    "if ($file -and $witness) {",
    "    $verifyArgs += @('--witness', $witness)",
    "    if ($witnessAnchor) { $verifyArgs += @('--witness-sha256', $witnessAnchor.ToLowerInvariant()) }",
    "} elseif (!$file) {",
    "    $verifyFile = $witness",
    "    $verifyDigest = $witnessAnchor",
    "}",
    label("if (!$verifyFile) { throw '请先填写 $file 或 $witness。' }",
      "if (!$verifyFile) { throw 'Set $file or $witness first.' }"),
    "if ($verifyDigest) { $verifyArgs += @('--expected-sha256', $verifyDigest.ToLowerInvariant()) }",
    "if ($commit) { $verifyArgs += @('--source-commit', $commit) }",
    `${fileVerificationCommand("$verifyFile")} ${label("--summary zh-CN", "--summary en-US")} @verifyArgs${selection}`,
  ].join("\n");
}

function reinvestigateSavedEvidenceCommand(kind: "report" | "witness", label: Label) {
  const file = kind === "witness" ? "$witness" : "$file";
  const anchor = kind === "witness" ? "$witnessAnchor" : "$anchor";
  return [
    ...savedDigestArguments(anchor),
    "if ($commit) { $verifyArgs += @('--source-commit', $commit) }",
    `& $py -B -m ${agentInvestigator} --owner $owner --from-${kind} ${file} @verifyArgs --output $newReport ${label("--summary zh-CN", "--summary en-US")}`,
  ].join("\n");
}

type InvestigationRead = { state: "loading" }
  | ({ state: "ready" } & Awaited<ReturnType<typeof readAgentInvestigation>>)
  | { state: "unavailable"; reason: string };
type WitnessExport = { state: "loading" } | { state: "ready"; hash: string; filename: string }
  | { state: "unavailable"; reason: string };
type ReadyWitness = Extract<WitnessExport, { state: "ready" }>;

function reasonCode(error: unknown, fallback: string) {
  return error instanceof Error && /^[A-Z][A-Z_0-9]{2,63}$/.test(error.message) ? error.message : fallback;
}

export function investigationFilename(sessionId: string, sha256: string) {
  return `investigation-${sha256.slice(0, 16)}-${sessionId}.json`;
}

export async function publishInvestigation(
  session: AgentSession, current: () => boolean, publish: (read: InvestigationRead) => void, signal?: AbortSignal,
) {
  let read: InvestigationRead;
  try {
    read = { state: "ready", ...await readAgentInvestigation(session, signal) };
  } catch (error) {
    read = { state: "unavailable", reason: reasonCode(error, "INVESTIGATION_UNAVAILABLE") };
  }
  if (current()) publish(read);
}

const investigationFailureMessages = new Map<string, [string, string]>([
  [investigationSessionUnconfirmed,
    ["原会话证据未通过核验。请保留现场。", "The original session evidence could not be verified. Preserve the original files."]],
  ["GATEWAY_503",
    ["只读服务暂时无法返回本次调查。服务恢复后，再刷新只读结果。",
      "The read-only service could not return the investigation. Refresh the read-only results when the service is available."]],
  ["WITNESS_HASH_MISMATCH",
    ["收到的文件字节与返回的 SHA-256 不一致。请保留已保存的报告，刷新只读结果后再核对。",
      "The received bytes do not match the reported SHA-256. Keep the saved reports and check again after a read-only refresh."]],
]);

export function InvestigationUnavailable({ reason, label, witnessAvailable = false }: {
  reason: string; label: (cn: string, en: string) => string; witnessAvailable?: boolean;
}) {
  if (reason === investigationSourceMismatch) {
    return <>
      <p role="status">{label("请用与会话匹配的源码版本生成调查。",
        "Use the source version that matches this session to generate an investigation.")} <code>{reason}</code></p>
      <p>{witnessAvailable
        ? label("下载原 Agent Witness，并保存显示的 SHA-256。", "Download the original Agent Witness and save its displayed SHA-256.")
        : label("如果保存过原调查报告，可用它寻找对应源码。", "If you saved an original investigation report, use it to find the matching source.")}</p>
      <SavedEvidenceSourceRecovery label={label} id="ca-source-recovery" />
    </>;
  }
  const message = label(...(investigationFailureMessages.get(reason) ??
    ["调查证据暂不可用。可刷新只读结果。", "Investigation evidence unavailable. You can refresh read-only results."]));
  return <p role="status">{message} <code>{reason}</code></p>;
}

function SavedEvidenceSourceRecovery({ label, id }: { label: Label; id?: string }) {
  return <details id={id} data-source-recovery>
    <summary>{label("查找匹配的源码并继续复核", "Find matching source and verify the file")}</summary>
    <p>{label("适用于 INVESTIGATION_SOURCE_MISMATCH 和 WITNESS_SOURCE_MISMATCH。在包含候选提交的 RunProof Git 仓库根目录打开 PowerShell，将 $py 设为已安装的 Python 路径，将 $file 设为这次要复核的原文件路径。",
      "For INVESTIGATION_SOURCE_MISMATCH and WITNESS_SOURCE_MISMATCH, open PowerShell at the root of the RunProof Git checkout containing the candidate commits. Set $py to the installed Python path and $file to the original file you want to verify.")}</p>
    <CopyVerificationCommand heading={label("查找源码", "Find the source")}
      copyLabel={label("复制查找源码命令", "Copy the source search command")} command={sourceRecoveryCommand} label={label} />
    <dl aria-label={label("源码查找结果", "Source search results")}>
      <dt><code>MATCH</code></dt>
      <dd>{label("比对通过的源码提交列在 matches 中。文件内容还需用该版验证器复核。",
        "Matches lists the source commits that were checked. Use the corresponding verifier to check the file content.")}</dd>
      <dt><code>NO_MATCH</code></dt>
      <dd>{label("这批提交里没有匹配。保留原文件和摘要，将命令中的搜索范围扩大到",
        "These candidates do not match. Keep the original file and digest. Expand the search to")}{" "}
        <code>--max-count=12</code>{label("，或传入可信记录中的完整提交 SHA。",
          ", or supply a full commit SHA from a trusted record.")}</dd>
      <dt><code>MULTIPLE_MATCHES</code></dt>
      <dd>{label("多个提交的源码指纹相同。对照可信的会话记录确认原提交，再用匹配版本的验证器复核文件。",
        "Several commits have the same source fingerprints. Check the original commit against a trusted session record and verify the file with a matching version’s verifier.")}</dd>
      <dt><code>INCOMPLETE</code></dt>
      <dd>{label("有候选无法读取。已列出的匹配只涵盖已核查的候选。可换用保存有完整历史的本地副本再试。",
        "Some candidates could not be read. Listed matches cover the candidates checked so far. Try again with a local copy that has the missing history.")}</dd>
      <dt><code>INVALID_INPUT</code></dt>
      <dd>{label("请检查文件是否为原 Witness v2 或调查报告 v2，并核对传入的提交 SHA 是否完整。",
        "Use the original Witness v2 or investigation report v2, and check that any supplied commit SHA is complete.")}</dd>
    </dl>
    <p>{label("找到匹配后，用对应版本的原验证器核对文件和 SHA-256。",
      "After finding a match, use that version’s verifier to check the original file and its SHA-256.")}</p>
    <p>{label(
      "将 $commit 设为可信记录中选定的完整提交 SHA。把 $anchor 设为这份文件保存的可信 SHA-256。手头没有可信摘要时，将 $anchor 设为 $null，只检查文件内容。终端会显示核验结论及业务读回。",
      "Set $commit to the full commit SHA you selected using a trusted record. Set $anchor to the trusted digest saved for this file, or set it to $null to check contents alone. The terminal shows the verification result and saved business findings.",
    )}</p>
    <CopyVerificationCommand heading={label("用匹配版本复核", "Verify with the matching version")}
      copyLabel={label("复制匹配后复核命令", "Copy the matching-source verifier command")}
      command={verifyWithMatchedSourceCommand(label)} label={label} />
  </details>;
}

const agentFileVerifier = "runtime.runproof_runtime.effectwitness.competition_agent_verify_file";
const agentInvestigator = "runtime.runproof_runtime.effectwitness.competition_agent_investigate";

function evidenceShellLocation(label: Label) {
  return label("在完整 Web 包的 app 目录或匹配的 RunProof 源码根目录打开 PowerShell。",
    "Open PowerShell in the complete Web package’s app folder or at the root of the matching RunProof source.");
}

function fileVerificationCommand(file: "$file" | "$handoffFile" | "$currentFile" | "$firstFile" | "$verifyFile", hash?: string) {
  return `& $py -B -m ${agentFileVerifier} ${file}` + (hash === undefined ? "" : ` --expected-sha256 ${hash}`);
}

function fileComparisonCommand(firstCommand: string, secondFile: "$secondFile" | "$currentFile", label: Label, secondDigest?: string) {
  const anchor = secondDigest === undefined ? "" : ` --compare-sha256 ${secondDigest}`;
  return `${firstCommand} --compare ${secondFile}${anchor} ${label("--summary zh-CN", "--summary en-US")}`;
}

function FileVerificationResults({ label, contentOnly = false }: { label: Label; contentOnly?: boolean }) {
  return <>
    <dl>
      <dt><code>VERIFIED_ANCHORED</code></dt>
      <dd>{label("文件内容通过复核，且字节与命令中的 SHA-256 一致。", "The file passed verification and its bytes match the SHA-256 in the command.")}</dd>
      {contentOnly && <>
        <dt><code>CONTENT_CHECKED_LOCAL</code></dt>
        <dd>{label("文件内容通过复核。要确认是之前指定的那一份，还需用单独保存的可信摘要核对。",
          "The file content passed. Use its separately saved trusted digest to confirm it is the specific file you were expecting.")}</dd>
      </>}
      <dt><code>WITNESS_DIGEST</code></dt>
      <dd>{label("文件与此摘要不匹配。确认选对了下载文件，并使用对应的命令。", "The file does not match this digest. Check that you chose the right download and its command.")}</dd>
      <dt><code>ARTIFACT_UNREADABLE</code></dt>
      <dd>{label("无法打开文件。检查保存位置和完整文件名。", "The file could not be opened. Check the saved location and full filename.")}</dd>
      <dt><code>INVESTIGATION_LEGACY_SCHEMA</code></dt>
      <dd>{label("这是旧格式调查。保留原文件，用生成这份调查的版本复核。",
        "This investigation uses an older format. Keep the original file and verify it with the version that generated it.")}</dd>
    </dl>
    <p>{label("要查看单文件核验的摘要，在命令末尾加",
      "For a readable single-file summary, append")}{" "}
      <code>{label("--summary zh-CN", "--summary en-US")}</code>{" "}
      {label("可以在终端查看业务读回和下一步。", "to see the business findings and next step in the terminal.")}</p>
    <SavedEvidenceSourceRecovery label={label} />
  </>;
}

export function EvidenceVerification({ kind, hash, label }: {
  kind: "investigation" | "witness"; hash: string; label: Label;
}) {
  return <details>
    <summary>{kind === "investigation" ? label("独立复核调查报告", "Verify the investigation file")
      : label("独立复核原 Witness", "Verify the original Witness file")}</summary>
    <p>{evidenceShellLocation(label)}{" "}{label(
      "把 $py 设为已安装的 Python 路径，把 $file 设为这份下载文件的完整路径。设置变量时用引号包住路径。",
      "Set $py to the installed Python path and $file to the full path of this download. Quote both paths.",
    )}</p>
    <pre>{fileVerificationCommand("$file", hash)}</pre>
    <FileVerificationResults label={label} />
  </details>;
}

type SavedEvidenceMode = "single" | "compare" | "witness" | "from-report" | "from-witness";
const emptyEvidenceCommand = {
  pythonPath: "",
  firstPath: "",
  firstDigest: "",
  secondPath: "",
  secondDigest: "",
  ownerPath: "",
  outputPath: "",
  sourceCommit: "",
  focus: "" as "" | EvidenceFocus,
  focusId: "",
  handoff: false,
};
type EvidenceCommandFields = typeof emptyEvidenceCommand;

function optionalHex(value: string, length: 40 | 64) {
  const hex = value.trim().toLowerCase();
  return hex === "" || (hex.length === length && /^[0-9a-f]+$/.test(hex)) ? hex : null;
}

function preparedPath(value: string) {
  if (/[\x00-\x1f]/.test(value)) return "";
  // Explorer's Copy as path supplies a surrounding pair of double quotes.
  return value.trim().replace(/^"(.*)"$/, "$1");
}

function powerShellLiteral(value: string) {
  // PowerShell treats typographic single quotes as string delimiters too.
  return `'${value.replace(/['‘’‚‛]/g, "$&$&")}'`;
}

export function preparedEvidenceCommand(mode: SavedEvidenceMode, fields: EvidenceCommandFields, locale: Locale) {
  const python = preparedPath(fields.pythonPath);
  const first = preparedPath(fields.firstPath);
  const digest = optionalHex(fields.firstDigest, 64);
  const commit = optionalHex(fields.sourceCommit, 40);
  if (!python || !first || digest === null || commit === null) return null;
  if (fields.focus && (!fields.focusId || fields.focusId.includes("\0"))) return null;

  const pythonModule = ["&", powerShellLiteral(python), "-B", "-m"];
  const source = commit ? ["--source-commit", commit] : [];
  const command = [...pythonModule, agentFileVerifier, "--summary", locale];
  if (fields.focus) {
    command.push(powerShellLiteral(`--${fields.focus}=${fields.focusId}`));
    if (fields.handoff) command.push("--handoff");
  }
  if (mode === "from-report" || mode === "from-witness") {
    const owner = preparedPath(fields.ownerPath);
    const output = preparedPath(fields.outputPath);
    if (!owner || !output) return null;
    const investigate = [...pythonModule, agentInvestigator, "--summary", locale,
      powerShellLiteral(`--owner=${owner}`), powerShellLiteral(`--${mode}=${first}`), powerShellLiteral(`--output=${output}`),
      ...(digest ? ["--expected-sha256", digest] : []), ...source];
    const fromReport = mode === "from-report";
    const pair = fromReport ? `--compare=${output}` : `--witness=${first}`;
    const anchorFlag = fromReport ? "--expected-sha256" : "--witness-sha256";
    const verify = [...command, powerShellLiteral(pair), ...(digest ? [anchorFlag, digest] : []),
      ...source, "--", powerShellLiteral(fromReport ? first : output)];
    return investigate.join(" ") + " &&\n  " + verify.join(" ");
  }
  if (digest) command.push("--expected-sha256", digest);
  if (mode !== "single") {
    const second = preparedPath(fields.secondPath);
    const secondDigest = optionalHex(fields.secondDigest, 64);
    if (!second || secondDigest === null) return null;
    // Pass the option and its path as one argument, even for a name beginning with a dash.
    command.push(powerShellLiteral(`--${mode}=${second}`));
    if (secondDigest) command.push(`--${mode}-sha256`, secondDigest);
  }
  return [...command, ...source, "--", powerShellLiteral(first)].join(" ");
}

function PrepareSavedEvidenceCommand({ label }: { label: Label }) {
  const { locale } = useI18n();
  const [mode, setMode] = useState<SavedEvidenceMode>("single");
  const [fields, setFields] = useState(emptyEvidenceCommand);
  const command = preparedEvidenceCommand(mode, fields, locale);
  const fingerprintError = label("填入完整的 64 位 SHA-256 指纹。", "Enter a full 64-character SHA-256 fingerprint.");
  const commitError = label("填入完整的 40 位 Git 提交号。", "Enter the full 40-character Git commit ID.");
  const compare = mode === "compare";
  const fromWitness = mode === "from-witness";
  const reinvestigate = mode === "from-report" || fromWitness;
  const twoFiles = compare || mode === "witness";

  function field(name: Exclude<keyof EvidenceCommandFields, "focus" | "handoff">, title: string, error?: string) {
    const id = `ca-prepared-${name}`;
    return <label htmlFor={id}>{title}
      <input id={id} type="text" value={fields[name]} spellCheck={false} autoComplete="off"
        aria-invalid={error ? true : undefined} aria-describedby={error ? `${id}-error` : undefined}
        onChange={event => {
          const value = event.currentTarget.value;
          setFields(current => ({ ...current, [name]: value }));
        }} />
      {error && <small id={`${id}-error`}>{error}</small>}
    </label>;
  }

  return <div className="ca-prepared-evidence">
    <p>{label("填入路径及已有的可信指纹，再复制命令。",
      "Enter the paths and any trusted fingerprints, then copy the command.")}{" "}{evidenceShellLocation(label)}</p>
    <div className="ca-prepared-fields">
      <label htmlFor="ca-prepared-mode">{label("操作", "Evidence action")}
        <select id="ca-prepared-mode" value={mode} onChange={event => {
          setMode(event.target.value as SavedEvidenceMode);
          setFields(current => ({ ...emptyEvidenceCommand, pythonPath: current.pythonPath }));
        }}>
          <option value="single">{label("核验一份报告或原凭证", "Verify one report or Witness")}</option>
          <option value="compare">{label("对照同一会话的两份报告", "Compare two reports from one session")}</option>
          <option value="witness">{label("核对报告和原凭证", "Check a report with its original Witness")}</option>
          <option value="from-report">{label("凭报告重新只读调查", "Investigate again from a saved report")}</option>
          <option value="from-witness">{label("凭原凭证重新只读调查", "Investigate again from the original Witness")}</option>
        </select>
      </label>
      {field("pythonPath", label("已安装的 Python 路径", "Installed Python path"))}
      {field("firstPath", compare ? label("报告 A 路径", "Report A path")
        : fromWitness ? label("原凭证路径", "Original Witness path")
        : mode === "single" ? label("文件路径", "File path") : label("调查报告路径", "Investigation path"))}
      {field("firstDigest", compare ? label("报告 A 指纹（可选）", "Report A fingerprint (optional)")
        : fromWitness ? label("原凭证指纹（可选）", "Witness fingerprint (optional)")
        : mode === "single" ? label("文件指纹（可选）", "File fingerprint (optional)")
        : label("调查指纹（可选）", "Investigation fingerprint (optional)"),
      optionalHex(fields.firstDigest, 64) === null ? fingerprintError : undefined)}
      {twoFiles && <>
        {field("secondPath", compare ? label("报告 B 路径", "Report B path") : label("原凭证路径", "Original Witness path"))}
        {field("secondDigest", compare ? label("报告 B 指纹（可选）", "Report B fingerprint (optional)")
          : label("原凭证指纹（可选）", "Witness fingerprint (optional)"),
        optionalHex(fields.secondDigest, 64) === null ? fingerprintError : undefined)}
      </>}
      {reinvestigate && <>
        {field("ownerPath", label("停写的原数据目录路径", "Stopped original data directory path"))}
        {field("outputPath", label("新报告保存路径", "New report path"))}
      </>}
      <label htmlFor="ca-prepared-focus">{label("核对范围", "What to check")}
        <select id="ca-prepared-focus" value={fields.focus} onChange={event => {
          const focus = event.currentTarget.value as EvidenceCommandFields["focus"];
          setFields(current => ({ ...current, focus, focusId: "", handoff: false }));
        }}>
          <option value="">{label("整份证据", "Full evidence")}</option>
          <option value="operation">{label("按操作编号", "By operation ID")}</option>
          <option value="receipt">{label("按收据编号", "By receipt ID")}</option>
        </select>
      </label>
      {fields.focus && <label htmlFor="ca-prepared-focusId">{fields.focus === "operation"
        ? label("完整操作编号", "Full operation ID") : label("完整收据编号", "Full receipt ID")}
        <textarea id="ca-prepared-focusId" rows={1} value={fields.focusId} spellCheck={false} autoComplete="off"
          aria-required="true" onChange={event => {
            const focusId = event.currentTarget.value;
            setFields(current => ({ ...current, focusId }));
          }} />
      </label>}
    </div>
    {fields.focus && <label className="ca-prepared-handoff" htmlFor="ca-prepared-handoff">
      <input id="ca-prepared-handoff" type="checkbox" checked={fields.handoff} onChange={event => {
        const handoff = event.currentTarget.checked;
        setFields(current => ({ ...current, handoff }));
      }} />
      {label("在成功结果中附上交接说明", "Include handoff instructions on success")}
    </label>}
    {reinvestigate && <p>{label(
      "选择原数据目录外一个尚不存在的文件。在 PowerShell 7.2 或更新版运行。终端只在保存成功后核验新报告，并与原文件对照。",
      "Choose a new file outside the original data directory and run the command in PowerShell 7.2 or later. After saving, it verifies the new report and checks it against the original file.",
    )}</p>}
    {reinvestigate && fields.focus && <p>{label(
      "保存后查不到编号时，用已保存的新报告和正确编号再核对。",
      "If the ID lookup fails after saving, check the saved report again with the correct ID.",
    )}</p>}
    <details>
      <summary>{label("选用匹配的旧版本", "Use a matching older version")}</summary>
      {field("sourceCommit", label("可信的匹配 Git 提交号（可选）", "Trusted matching Git commit ID (optional)"),
        optionalHex(fields.sourceCommit, 40) === null ? commitError : undefined)}
    </details>
    {command && <CopyVerificationCommand key={command} heading={label("PowerShell 命令", "PowerShell command")}
      copyLabel={label("复制准备好的命令", "Copy the prepared command")} command={command} label={label} previewAfterButton />}
  </div>;
}

function ManualSavedEvidenceVerification({ label }: { label: Label }) {
  const comparisonCommand = fileComparisonCommand(fileVerificationCommand("$firstFile"), "$secondFile", label);
  return <details id="ca-saved-evidence-manual">
    <summary>{label("手动命令与其他核对", "Manual commands and other checks")}</summary>
    <p>{evidenceShellLocation(label)}{" "}{label("把 $py 设为已安装的 Python 路径，把 $file 设为保存文件的完整路径。用引号包住路径。",
      "Set $py to the installed Python path and $file to the full path of the saved file. Quote both paths.")}</p>
    <p>{label("如果有单独保存的可信记录，将对应文件的完整 SHA-256 指纹转为小写，赋给 $anchor，再运行指纹核验命令。",
      "To check the fingerprint, set $anchor to this file’s full SHA-256 in lowercase from a separately saved trusted record, then run the fingerprint command.")}</p>
    <div className="ca-columns">
      <CopyVerificationCommand heading={label("只有文件", "Check the file content")}
        copyLabel={label("复制内容核验命令", "Copy the content check command")}
        command={fileVerificationCommand("$file")} label={label} />
      <CopyVerificationCommand heading={label("另有可信指纹", "Check against a trusted fingerprint")}
        copyLabel={label("复制指纹核验命令", "Copy the fingerprint check command")}
        command={fileVerificationCommand("$file", "$anchor")} label={label} />
    </div>
    <p>{label(
      "把 $file 设为调查路径、$witness 设为原凭证路径，没收到的设为 $null。分别用 $anchor 和 $witnessAnchor 提供各自独立保存的可信摘要，没有的设为 $null。旧文件的 $commit 用匹配的可信提交，现行文件设为 $null。命令会核对手头的文件，两份都收到时还会核对它们是否对应同一次执行。",
      "Set $file to the investigation path and $witness to the original Witness path. Set the path of a file you did not receive to $null. Set $anchor and $witnessAnchor to their separately saved trusted digests, or $null if unavailable. Use a trusted matching $commit for older files, or $null for current files. The command checks the files you received and checks their execution binding when both are supplied.",
    )}</p>
    <CopyVerificationCommand heading={label("核对收到的调查与原凭证", "Check the investigation and Witness you received")}
      copyLabel={label("复制调查与原凭证核验命令", "Copy the investigation and Witness check command")}
      command={verifyInvestigationAndWitnessCommand(label)} label={label} />
    <p>{label("要查某笔操作的写入记录和收据，把 $operation 设为交接摘要中的完整操作编号，用引号包住编号。",
      "To check the write record and receipts for one operation, set $operation to the quoted full ID from the handoff.")}</p>
    <CopyVerificationCommand heading={label("按操作编号核对", "Check by operation ID")}
      copyLabel={label("复制操作核验命令", "Copy the operation check command")}
      command={verifyInvestigationAndWitnessCommand(label, "operation")} label={label} />
    <p>{label("手上只有收据编号时，把 $receipt 设为完整编号，用引号包住。核验结果会说明这张收据出现在哪次读回，并指出对应操作。",
      "If you have the receipt ID, set $receipt to the quoted full ID. The check shows which saved readbacks contain the receipt and the operation it belongs to.")}</p>
    <CopyVerificationCommand heading={label("从收据找到对应操作", "Find the operation for a receipt")}
      copyLabel={label("复制收据核验命令", "Copy the receipt check command")}
      command={verifyInvestigationAndWitnessCommand(label, "receipt")} label={label} />
    <p>{label(
      "要重新只读调查，把 $owner 设为已停止写入的原数据目录，$newReport 设为原目录外的新文件，父目录须已存在。沿用已填写的证据路径、对应的可信摘要和匹配的 $commit。原目录拿不到时，仍可独立核验手上的文件。提示 OUTPUT_EXISTS 时选新文件名。",
      "For a new read-only investigation, set $owner to the stopped original data directory and $newReport to a new file in an existing folder outside it. Reuse the evidence path, its trusted digest, and the matching $commit. You can still verify the files independently while the original directory is unavailable. If you see OUTPUT_EXISTS, choose a new filename.",
    )}</p>
    <CopyVerificationCommand heading={label("凭保存的报告重新只读调查", "Run a new read-only investigation from a saved report")}
      copyLabel={label("复制重新只读调查命令", "Copy the new read-only investigation command")}
      command={reinvestigateSavedEvidenceCommand("report", label)} label={label} />
    <CopyVerificationCommand heading={label("凭原执行凭证重新只读调查", "Run a new read-only investigation from the original Witness")}
      copyLabel={label("复制凭证调查命令", "Copy the Witness investigation command")}
      command={reinvestigateSavedEvidenceCommand("witness", label)} label={label} />
    <p>{label(
      "源码版本不符时，用下方「查找匹配的源码并继续复核」核对出错的文件。把可信的匹配提交填入",
      "If the terminal reports a source mismatch, use Find matching source and verify the file below. Put the trusted matching commit in",
    )}{" "}<code>$commit</code>{label("，再运行原调查命令。", " and run the investigation again.")}</p>
    <p>{label("终端提示某项效果未确认时，新报告可用于交接。按提示的操作编号只读核对原数据库及收据，查清前暂停再次写入。",
      "When the terminal shows an unconfirmed effect, keep the new report for handoff. Check the original database and receipts by operation ID and pause further writes until the effect is confirmed.")}</p>
    <p>{label("要对照同一会话的两份调查，把 $firstFile 和 $secondFile 设为带引号的实际文件路径。终端按输入顺序显示报告 A、B。",
      "To compare two investigations from the same session, set $firstFile and $secondFile to their quoted paths. The terminal lists reports A and B in input order.")}</p>
    <CopyVerificationCommand key={comparisonCommand} heading={label("对照两份调查报告", "Compare two investigation reports")}
      copyLabel={label("复制两份报告的对照命令", "Copy the comparison command")} command={comparisonCommand} label={label} />
    <p>
      {label("只持有文件时核验内容。若另有可信的完整 SHA-256，将指纹转为小写，赋给对应变量并在命令末尾添加相应参数。",
        "The command checks file content. If you have a separately saved trusted SHA-256, set the corresponding variable to that lowercase digest and append its option.")}
      {" "}{label("报告 A 用", "For report A, use")} <code>--expected-sha256 $firstDigest</code>
      {label("，报告 B 用", ". For report B, use")} <code>--compare-sha256 $secondDigest</code>{label("。", ".")}
    </p>
    <dl>
      <dt><code>REPORT_PAIR_MISMATCH</code></dt>
      <dd>{label("核对两份调查是否属于同一会话，以及原事件记录是否对应。",
        "Check that both investigations belong to the same session and agree on the events recorded in both reports.")}</dd>
      <dt><code>INVESTIGATION_REQUIRED</code></dt>
      <dd>{label("为终端指出的位置改选调查报告。原 Agent Witness 可用上方的单文件命令复核。",
        "Choose an investigation for the input identified in the terminal. Use the single-file commands above to verify an original Agent Witness.")}</dd>
      <dt><code>INVESTIGATION_SOURCE_MISMATCH</code></dt>
      <dd>{label("将 $file 设为终端指出的报告路径，然后展开下方的「查找匹配的源码并继续复核」。两份报告各需不同版本时，分别复核。",
        "Set $file to the report identified in the terminal, then open Find matching source and verify the file below. Verify the reports individually if they require different source versions.")}</dd>
    </dl>
    <FileVerificationResults label={label} contentOnly />
  </details>;
}

function SavedEvidenceVerification({ label }: { label: Label }) {
  return <details id="ca-saved-evidence">
    <summary>{label("使用已保存的证据", "Use saved evidence")}</summary>
    <p>{label("用保存的文件和匹配的 RunProof 源码离线核验。如果还有停写的原数据目录，也可以重新只读调查。",
      "Verify saved files offline with matching RunProof source. If you have the stopped original data directory, you can also run a new read-only investigation.")}</p>
    <PrepareSavedEvidenceCommand label={label} />
    <ManualSavedEvidenceVerification label={label} />
  </details>;
}

export function HandoffEvidenceVerification({ sessionId, original, current, label }: {
  sessionId: string; original: string; current?: string; label: Label;
}) {
  const id = normalizeAgentSessionId(sessionId);
  const fingerprint = /^[a-f0-9]{64}$/;
  if (!id || !fingerprint.test(original) || (current !== undefined && (!fingerprint.test(current) || original === current))) return null;
  const handoffCommand = fileVerificationCommand("$handoffFile", original);
  const currentCommand = fileVerificationCommand("$currentFile", current);
  const comparisonCommand = fileComparisonCommand(handoffCommand, "$currentFile", label, current);
  return <details id="ca-handoff-verification">
    <summary>{label("独立复核两份报告", "Verify the two investigation files")}</summary>
    <p>{evidenceShellLocation(label)}{" "}{label(
      "把 $py 设为已安装的 Python 路径。把 $handoffFile 和 $currentFile 分别设为交接原报告和另一份报告的完整路径，赋值时用引号包住路径。",
      "Set $py to the installed Python path, and set $handoffFile and $currentFile to the quoted paths of the handoff file and the other report.",
    )}</p>
    <p>{label("交接报告的 SHA-256 来自交接链接。请确认链接来自可信的交接记录。",
      "The handoff report digest comes from the link. Confirm the link against a trusted handoff record.")}</p>
    <p>{label("文件名里的短指纹方便挑选。给变量赋值时，请使用手头文件的实际名称和路径。",
      "Use the short fingerprint to locate each file. Set the variables to the actual file paths, with their current names.")}</p>
    <CopyVerificationCommand key={comparisonCommand} heading={label("在终端对照两份报告", "Compare both reports in the terminal")}
      copyLabel={label("复制两份报告的对照命令", "Copy the comparison command")} command={comparisonCommand} label={label} />
    <p>{label("如遇", "If you see")} <code>REPORT_PAIR_MISMATCH</code>{label(
      "，请核对两份报告的会话和原执行记录。", ", check the session and original execution records in both reports.")}</p>
    <CopyVerificationCommand key={handoffCommand} heading={label("交接报告", "Handoff report")}
      copyLabel={label("复制交接报告命令", "Copy the handoff report command")} command={handoffCommand} label={label}
      suggestedFilename={investigationFilename(id, original)} />
    <CopyVerificationCommand key={currentCommand} heading={current ? label("当前报告", "Current report")
      : label("另一份已保存的报告", "Other saved report")}
      copyLabel={current ? label("复制当前报告命令", "Copy the current report command")
        : label("复制另一份报告命令", "Copy the other report command")} command={currentCommand} label={label}
      suggestedFilename={current === undefined ? undefined : investigationFilename(id, current)} />
    {current === undefined && <p>{label(
      "另一份报告默认只核验内容。若已保存它的可信 SHA-256，请把 $currentDigest 设为该摘要。在对照命令末尾加",
      "The other report gets a content check by default. If you saved its trusted SHA-256, set $currentDigest to that digest. Append",
    )} <code>--compare-sha256 $currentDigest</code>{label("，或在单独核验另一份报告的命令末尾加",
      " to the comparison command, or append")} <code>--expected-sha256 $currentDigest</code>{label("。", " to the other report’s own command.")}</p>}
    <FileVerificationResults label={label} contentOnly={current === undefined} />
  </details>;
}

function readbackState(domain: string, snapshot: Snapshot | null | undefined) {
  const state = domain === "ops" ? snapshot?.config : domain === "order" ? snapshot?.order : undefined;
  const versionOrStatus = domain === "ops" ? state?.release : state?.status;
  const revision = state?.revision;
  if (typeof versionOrStatus !== "string" || !versionOrStatus || typeof revision !== "number"
      || !Number.isSafeInteger(revision) || revision < 0) {
    return undefined;
  }
  return { versionOrStatus, revision };
}

type InvestigationDomain = AgentInvestigation["summary"]["domains"][number];
type Label = (cn: string, en: string) => string;

function domainName(domain: string, label: Label) {
  return domain === "order" ? label("订单退款", "Order refund")
    : domain === "ops" ? label("运维配置", "Configuration") : domain;
}

function observedSnapshot(report: AgentInvestigation, domain: InvestigationDomain) {
  if (report.schema !== investigationSchema || !investigationEffects.has(domain.effect)
      || domain.effect === "UNCONFIRMED" || typeof domain.operation !== "string" || !domain.operation
      || !Array.isArray(report.readings)) {
    return undefined;
  }
  const matches = report.readings.filter(reading => reading?.operation === domain.operation);
  const reading = matches.length === 1 ? matches[0] : undefined;
  if (reading?.error === null && Array.isArray(reading.snapshot?.receipts)) return reading.snapshot;
}

function handoffReadbackLines(report: AgentInvestigation, label: Label) {
  return report.summary.domains.map(domain => {
    const effect = investigationEffects.get(domain.effect);
    const snapshot = observedSnapshot(report, domain);
    const state = readbackState(domain.domain, snapshot);
    const parts = [domainName(domain.domain, label), effect ? `${label(...effect)} (${domain.effect})` : domain.effect];
    if (typeof domain.operation === "string" && domain.operation) {
      parts.push(`${label("操作编号", "Operation ID")} ${domain.operation}`);
    }
    const execution = executionReadback(report, domain, snapshot, label);
    if (execution) parts.push((domain.domain === "order" ? label("执行时退款金额", "Refund at execution")
      : label("执行时读回", "Execution readback")) + " " + execution.history);
    if (state) parts.push(`${label("读回状态", "Readback state")} ${state.versionOrStatus} / ${label("修订号", "revision")} ${state.revision}`);
    else if (execution && domain.domain === "ops") parts.push(label("本次配置版本未知", "Configuration version unknown in this readback"));
    if (snapshot) {
      const unknown = label("未知", "Unknown");
      if (domain.domain === "order") {
        const amount = amountInReport(snapshot.order?.refunded_minor, snapshot.order?.currency, label);
        parts.push(`${label("退款金额", "Refunded amount")} ${amount ?? unknown}`);
      } else if (domain.domain === "ops") {
        const count = configurationEffectCount(snapshot.config);
        parts.push(`${label("效果次数", "Effect count")} ${count ?? unknown}`);
      }
      parts.push(`${label("本次收据", "Receipts in this readback")} ${snapshot.receipts.length}`);
      if (snapshot.receipts.length) {
        parts.push(`${label("收据详情", "Receipt details")} ${receiptDetails(snapshot, domain.domain, label)}`);
      }
    } else {
      if (domain.domain === "order") parts.push(label("本次退款金额未知", "Refunded amount unknown in this readback"));
      parts.push(label("本次收据未知", "Receipt count unknown in this readback"));
    }
    if (execution?.difference) parts.push(execution.difference);
    const review = domain.domain === "order" && refundReviewNote(snapshot, label);
    if (review) parts.push(review);
    if (domain.gaps.length) {
      const reasons = domain.gaps.map(gap => {
        const explanation = investigationGaps.get(gap);
        return explanation ? `${label(...explanation)} (${gap})` : gap;
      });
      parts.push(`${label("待核对", "Needs review")} ${reasons.join(" ")}`);
    }
    const trace = domain.domain === "order" && domain.operation && refundObservation(report, domain.operation, label);
    if (trace) parts.push(label("原会话", "Original session"), trace.path, trace.conclusion, trace.warning);
    const progress = domain.domain === "ops" && domain.operation && configurationProgress(report, domain.operation, label);
    if (progress) parts.push(label("原会话", "Original session"), progress, label(...configEffectReminder));
    return parts.join(" · ").replace(/[\r\n\u2028\u2029]+/g, " / ");
  });
}

type PreviousHandoff = { hash: string; report?: AgentInvestigation };

function savedInvestigationReference(session: AgentSession, hash: string, origin: string) {
  const id = normalizeAgentSessionId(session.session_id);
  const owner = normalizeAgentSessionId(session.owner_id ?? "");
  if (!id || !owner || !/^[a-f0-9]{64}$/.test(hash)) return null;
  const query = new URLSearchParams({ session: id, owner, report_sha256: hash });
  return { filename: investigationFilename(id, hash), link: `${origin}${route}?${query}` };
}

function originalHandoffReadback(previous: PreviousHandoff, label: Label) {
  return previous.report ? [
    label("原交接报告的读回", "Readback in the saved handoff report"),
    ...handoffReadbackLines(previous.report, label),
  ] : [label("原报告尚未在本页核对。缺少原件时，请向交接人索取。",
    "The original report has yet to be checked here. Ask for the saved file if you do not have it.")];
}

function handoffText(report: AgentInvestigation, hash: string, label: Label, origin: string, previous?: PreviousHandoff) {
  const { session, summary } = report;
  if (report.schema !== investigationSchema || session.status === "COMPLETED"
      || summary.next !== "MANUAL_REVIEW_NO_REPLAY" || summary.task_completion !== "NOT_ESTABLISHED") {
    return null;
  }
  const lines = [
    label(...manualReview),
    `${label("会话", "Session")} ${session.session_id} · ${session.status}`,
    ...(session.request_id ? [`${label("原请求编号", "Original request ID")} ${session.request_id}`] : []),
    `${label("任务完成尚未证实", "Task completion unconfirmed")} · ${summary.next}`,
  ];
  const domains = handoffReadbackLines(report, label);
  const currentDigest = `${label("调查 SHA-256", "Investigation SHA-256")} ${hash}`;
  const current = savedInvestigationReference(session, hash, origin);
  if (!current) return [...lines, currentDigest, "", ...domains].join("\n");
  const original = previous && previous.hash !== hash ? savedInvestigationReference(session, previous.hash, origin) : null;
  if (!previous || !original) {
    return [...lines, label("随摘要附上这份调查 JSON，让接手人用完整 SHA-256 核对文件。",
      "Attach this investigation JSON so the recipient can check it against the full SHA-256 digest."),
      currentDigest, `${label("调查文件名", "Investigation filename")} ${current.filename}`,
      `${label("交接链接", "Handoff link")} ${current.link}`, "", ...domains].join("\n");
  }
  return [
    ...lines,
    label("再次转交时，请附上两份保存的调查 JSON。下一位接手人先打开原交接链接。",
      "Attach both saved investigation JSON files when passing this on. Open the original handoff link first."),
    label("文件名中的短指纹便于挑选，核对时使用完整的 SHA-256。",
      "Use the short fingerprints to find the files and the full SHA-256 digests to verify them."),
    `${label("原交接报告 SHA-256", "Original handoff report SHA-256")} ${previous.hash}`,
    `${label("原报告建议文件名", "Suggested filename for the original report")} ${original.filename}`,
    `${label("原交接链接", "Original handoff link")} ${original.link}`,
    `${label("本次调查 SHA-256", "Current investigation SHA-256")} ${hash}`,
    `${label("本次调查文件名", "Current investigation filename")} ${current.filename}`,
    `${label("本次调查链接", "Current investigation link")} ${current.link}`,
    "",
    ...originalHandoffReadback(previous, label),
    "",
    label("本次调查的读回", "Readback in the current investigation"),
    ...domains,
  ].join("\n");
}

export function ManualHandoff({ report, hash, label, origin = "", previous }: {
  report: AgentInvestigation; hash: string; label: Label; origin?: string; previous?: PreviousHandoff;
}) {
  const text = handoffText(report, hash, label, origin, previous);
  return text === null ? null : <HandoffSummary title={label("人工交接摘要", "Manual handoff summary")} text={text} label={label} />;
}

function CompletedEvidenceHandoff({ report, hash, witness, label, origin, previous }: {
  report: AgentInvestigation; hash: string; witness: ReadyWitness; label: Label; origin: string; previous?: PreviousHandoff;
}) {
  const { session } = report;
  const current = savedInvestigationReference(session, hash, origin);
  const original = previous && previous.hash !== hash ? savedInvestigationReference(session, previous.hash, origin) : null;
  const needsReview = report.summary.domains.some(domain => domain.effect === "UNCONFIRMED"
    || domain.effect === "STATE_RECEIPT_MISMATCH" || domain.gaps.includes(readbackDiffers));
  const text = [
    `${label("会话", "Session")} ${session.session_id}`,
    original ? label("随摘要附上原报告、本次报告和原凭证。接手人先打开原交接链接，用各自的完整 SHA-256 核对文件。",
      "Attach the original report, current report and Witness. Open the original handoff link first and check each file against its full SHA-256.")
      : label("随摘要附上两份 JSON。接手人用各自的完整 SHA-256 核对文件。",
        "Attach both JSON files. The recipient can check each file against its full SHA-256."),
    ...(needsReview ? [label(...manualReview)] : []),
    ...(previous && original ? [
      "", label("原交接调查报告", "Original handoff investigation"),
      `${label("建议文件名", "Suggested filename")} ${original.filename}`,
      `SHA-256 ${previous.hash}`,
      `${label("原交接链接", "Original handoff link")} ${original.link}`,
      ...originalHandoffReadback(previous, label),
    ] : []),
    "",
    label("调查报告（本次业务读回）", "Investigation report (business readback)"),
    `${label("建议文件名", "Suggested filename")} ${current?.filename ?? investigationFilename(session.session_id, hash)}`,
    `SHA-256 ${hash}`,
    ...(current ? [`${label("本次调查链接", "Current investigation link")} ${current.link}`] : []),
    ...handoffReadbackLines(report, label),
    "",
    label("原 Agent Witness（执行时的完成记录）", "Original Agent Witness (completion recorded during execution)"),
    `${label("建议文件名", "Suggested filename")} ${witness.filename}`,
    `SHA-256 ${witness.hash}`,
  ].join("\n");
  return <HandoffSummary title={label("完成会话交接摘要", "Completed session handoff")} text={text} label={label} />;
}

export function HandoffReportComparison({ original, current, label }: { original: string; current: string; label: Label }) {
  return <div role="status">
    <p>{original === current
      ? label("当前调查与交接报告一致。", "The current investigation matches the handoff report.")
      : label("当前调查的文件指纹与交接报告不同。请保留原报告，分别核对两份文件。",
        "The current investigation has a different fingerprint. Keep the handoff report and check each file separately.")}</p>
    <p>{label("交接报告 SHA-256", "Handoff report SHA-256")} <code>{original}</code></p>
  </div>;
}

function matchingOperation(domain: "order" | "ops", original: AgentInvestigation, current: AgentInvestigation) {
  const before = original.summary.domains.filter(value => value.domain === domain);
  const after = current.summary.domains.filter(value => value.domain === domain);
  const operation = after[0]?.operation;
  if (before.length !== 1 || after.length !== 1 || typeof operation !== "string" || !operation
      || before[0].operation !== operation) return null;
  return { domain, operation, before: before[0], after: after[0] };
}

function configurationEffectCount(record: Record<string, unknown> | undefined) {
  const count = record?.effect_count;
  return typeof count === "number" && Number.isSafeInteger(count) ? count : undefined;
}

function receiptDetails(snapshot: Snapshot | undefined, domain: string, label: Label) {
  if (!snapshot) return;
  if (snapshot.receipts.length === 0) return label("无收据", "No receipts");
  const positioned = domain === "order" && snapshot.receipts.length > 1;
  const details = snapshot.receipts.map((value, i) => {
    const receipt = value && typeof value === "object" ? value as Record<string, unknown> : {};
    const revision = domain === "order" ? receipt.committed_revision : receipt.revision;
    const count = domain === "ops" ? configurationEffectCount(receipt) : undefined;
    const fields = [receipt.receipt_id, receipt.status, domain === "order"
      ? receiptAmount(receipt, label) ?? label("收据金额未知", "Receipt amount unknown") : receipt.release,
    typeof revision === "number" && Number.isSafeInteger(revision)
      ? `${label("修订号", "revision")} ${revision}` : undefined,
    count === undefined ? undefined : `${label("效果次数", "effect count")} ${count}`];
    const line = fields.filter(field => typeof field === "string" && field.trim()).join(" · ")
      || label("详情未知", "Details unknown");
    return positioned ? `#${i + 1} ${line}` : line;
  });
  return (positioned ? details : details.sort()).join("\n");
}

const configEffectReminder = [
  "是否生效请核对配置状态和收据。批准或工具返回都不能单独证明已生效。",
  "Check the configuration state and receipts. Approval or a tool return alone cannot confirm the effect.",
] as const;

export function HandoffBusinessDifferences({ original, current, label }: {
  original: AgentInvestigation; current: AgentInvestigation; label: Label;
}) {
  const order = matchingOperation("order", original, current);
  const ops = matchingOperation("ops", original, current);
  if (!order || !ops || order.operation === ops.operation) return <p role="status">{label(
    "两份报告的操作编号无法一一对应。请分别独立复核两份文件。",
    "The operation IDs cannot be paired. Verify each file independently.",
  )}</p>;

  const unknown = label("本次读回未知", "Unknown in this readback");
  return <table className="ca-handoff-table" aria-label={label("交接与本次读回对照", "Handoff and current readbacks")}>
    <thead><tr>
      <th scope="col">{label("核对项", "Item")}</th>
      <th scope="col">{label("交接报告", "Handoff report")}</th>
      <th scope="col">{label("当前报告", "Current report")}</th>
    </tr></thead>
    {[order, ops].map(({ domain, operation, before, after }) => {
      const previous = observedSnapshot(original, before);
      const latest = observedSnapshot(current, after);
      const comparable = previous !== undefined && latest !== undefined;
      const previousState = readbackState(domain, previous);
      const latestState = readbackState(domain, latest);
      const progressBefore = domain === "ops" && configurationProgress(original, operation, label);
      const progressAfter = domain === "ops" && configurationProgress(current, operation, label);
      const originalExecution = executionReadback(original, before, previous, label);
      const currentExecution = executionReadback(current, after, latest, label);
      const positionNotes = domain === "order" ? [previous, latest].map(snapshot =>
        snapshot && refundReceiptPositions(snapshot.receipts, label)) : [];
      const effectLabel = (value: string) => {
        const words = investigationEffects.get(value);
        return words && label(...words);
      };
      const rows = [
        [label("效果", "Effect"), effectLabel(before.effect), effectLabel(after.effect)],
        [domain === "order" ? label("订单状态", "Order status") : label("配置版本", "Configuration version"),
          previousState?.versionOrStatus, latestState?.versionOrStatus],
        [label("修订号", "Revision"), previousState?.revision, latestState?.revision],
        [label("收据数", "Receipt count"), previous?.receipts.length, latest?.receipts.length],
        [label("收据详情", "Receipt details"), receiptDetails(previous, domain, label), receiptDetails(latest, domain, label)],
      ];
      rows.splice(2, 0, domain === "order"
        ? [label("退款金额", "Refunded amount"),
          amountInReport(previous?.order?.refunded_minor, previous?.order?.currency, label),
          amountInReport(latest?.order?.refunded_minor, latest?.order?.currency, label)]
        : [label("效果次数", "Effect count"),
          configurationEffectCount(previous?.config), configurationEffectCount(latest?.config)]);
      return <tbody key={domain}>
        <tr><th scope="rowgroup" colSpan={3}>
          {domainName(domain, label)} · {label("操作编号", "Operation ID")} <code>{operation}</code>
          {!comparable && <small>{label("读回缺失，无法比较", "Comparison unavailable without both readbacks")}</small>}
        </th></tr>
        {progressBefore && progressAfter && <tr>
          <th scope="row">{label("原会话进度", "Original session progress")}
            {progressBefore !== progressAfter && <small>{label("记录不同", "Records differ")}</small>}</th>
          <td>{progressBefore}</td><td>{progressAfter}</td>
        </tr>}
        {(originalExecution || currentExecution) && <tr>
          <th scope="row">{domain === "order" ? label("执行时退款金额", "Refund at execution") : label("执行时读回", "Execution readback")}</th>
          {[originalExecution, currentExecution].map((entry, i) => <td key={i}>
            {entry?.history ?? label("未找到对应记录", "No matching record")}
            {entry?.difference && <small>{entry.difference}</small>}
          </td>)}
        </tr>}
        {positionNotes.some(Boolean) && <tr>
          <th scope="row">{label("按原件位置核对", "Check original positions")}</th>
          {positionNotes.map((note, i) => <td key={i}>{note ?? ([previous, latest][i] ? "—" : unknown)}</td>)}
        </tr>}
        {rows.map(([name, left, right]) => <tr key={name}>
          <th scope="row">{name}{comparable && left !== undefined && right !== undefined && left !== right
            && <small>{label("读回不同", "Readbacks differ")}</small>}</th>
          <td>{left ?? unknown}</td>
          <td>{right ?? unknown}</td>
        </tr>)}
      </tbody>;
    })}
  </table>;
}

const handoffFileErrors: Record<string, [string, string]> = {
  HANDOFF_REPORT_SESSION: ["所选文件属于其他会话或数据目录。请选择交接时保存的报告。",
    "The selected file belongs to another session or data directory. Choose the saved handoff report."],
  HANDOFF_REPORT_DIGEST: ["所选文件的 SHA-256 与交接摘要不符。请核对原件。",
    "The selected file's SHA-256 does not match the handoff. Check the original file."],
  HANDOFF_REPORT_FORMAT: ["两份报告的格式不兼容。请按各自版本独立复核。",
    "The report formats are incompatible. Verify each file with its matching version."],
  HANDOFF_REPORT_SOURCE: ["两份报告的源码身份不同。请按各自版本独立复核。",
    "The reports use different source versions. Verify each file with its matching version."],
  HANDOFF_REPORT_TRACE: ["两份报告的原会话事件记录无法对应。请分别独立复核两份文件。",
    "The saved event histories do not match. Verify each report independently."],
  HANDOFF_REPORT_SIZE: ["调查文件必须非空，且至多 64 KiB。请核对保存的原件。",
    "The investigation file must be nonempty and at most 64 KiB. Check the saved original."],
};

function InvestigationHandoff({ expected, current, hash, label, origin, witness }: {
  expected: string | null; current: AgentInvestigation; hash: string; label: Label; origin: string; witness?: ReadyWitness;
}) {
  const [selection, setSelection] = useState<{ state: "reading" } | { state: "unavailable"; reason: string }
    | { state: "ready"; report: AgentInvestigation }>();
  const generation = useRef(0);

  async function compare(file: File, digest: string) {
    const epoch = ++generation.current;
    setSelection({ state: "reading" });
    try {
      const report = await readHandoffInvestigation(file, digest, current);
      if (epoch === generation.current) setSelection({ state: "ready", report });
    } catch (error) {
      if (epoch === generation.current) setSelection({ state: "unavailable", reason: reasonCode(error, "EVIDENCE_FORMAT") });
    }
  }

  const original = selection?.state === "ready" ? selection.report : undefined;
  const previous = expected ? { hash: expected, report: original } : undefined;
  return <>
    {expected && <>
      <div className="ca-handoff-file">
        <label htmlFor="ca-handoff-original">{label("选择交接时保存的原调查报告", "Choose the saved handoff investigation")}</label>
        <input id="ca-handoff-original" type="file" accept=".json,application/json" aria-describedby="ca-handoff-file-help" onChange={event => {
          const input = event.currentTarget;
          const file = input.files?.[0];
          input.value = "";
          if (file) void compare(file, expected);
        }} />
        <p id="ca-handoff-file-help">{label("文件只在本机读取。手头没有原件时，请向交接人索取。",
          "The file is read on this device. If you do not have it, ask the person who handed off the session.")}</p>
        <div role="status">
          {selection?.state === "reading" && label("正在核对原报告。", "Checking the saved report.")}
          {selection?.state === "unavailable" && label(...(handoffFileErrors[selection.reason] ??
            ["无法读取所选调查文件。请选择保存的调查 JSON。", "Could not read the selected investigation. Choose the saved investigation JSON."]))}
          {original && label("所选文件与交接 SHA-256 一致。", "The selected file matches the handoff SHA-256.")}
        </div>
        {original && <HandoffBusinessDifferences original={original} current={current} label={label} />}
      </div>
      <HandoffEvidenceVerification sessionId={current.session.session_id} original={expected} current={hash} label={label} />
    </>}
    {witness && current.schema === investigationSchema
      ? <CompletedEvidenceHandoff report={current} hash={hash} witness={witness} label={label} origin={origin} previous={previous} />
      : <ManualHandoff report={current} hash={hash} label={label} origin={origin} previous={previous} />}
  </>;
}

type TimelineNavigation = { events: AgentEvent[]; select: (event: AgentEvent) => void };

function OperationTimeline({ name, operation, timeline, label }: {
  name: string; operation: string; timeline: TimelineNavigation; label: Label;
}) {
  const { events, select } = timeline;
  const index = events.findIndex(event => event.kind === "AGENT_INTENT" && event.origin === "agent"
    && event.data.intent?.action_id === operation);
  const proposal = events[index];
  const next = events[index + 1];
  // The Controller decision for a proposal follows it in the recorded event sequence.
  const decision = proposal && next?.kind === "GATE_DECISION" && next.origin === "controller"
    && next.seq === proposal.seq + 1 ? next : undefined;
  const write = events.find(event => event.kind === "WRITE_INTENT" && event.origin === "controller"
    && event.data.action_id === operation);
  return <>
    {(proposal || write) && <div className="ca-actions" role="group"
      aria-label={label(`${name}的原会话事件`, `${name} events in the original session`)}>
      {proposal && <button type="button" onClick={() => select(proposal)}>{label("查看 Agent 提议", "View Agent proposal")}</button>}
      {decision && <button type="button" onClick={() => select(decision)}>{label("查看 Controller 判定", "View Controller decision")}</button>}
      {write && <button type="button" onClick={() => select(write)}>{label("查看写入登记", "View write intent")}</button>}
    </div>}
    {!write && <p>{label("原会话未保存这项操作的写入登记。", "No write intent is recorded for this operation.")}</p>}
  </>;
}

export function InvestigationEvidence({ report, label, timeline }: {
  report: AgentInvestigation; label: Label; timeline?: TimelineNavigation;
}) {
  const currentSchema = report.schema === investigationSchema;
  const completion = report.summary.task_completion === "REQUIRES_SUCCESS_WITNESS"
    ? label("已记录完成，使用 Witness 复核", "Completion recorded. Verify the Witness.")
    : label("任务完成尚未证实", "Task completion unconfirmed");
  const action = currentSchema ? investigationActions.get(report.summary.next) : undefined;
  const readbackUnconfirmed = currentSchema && report.summary.domains.some(domain => domain.effect === "UNCONFIRMED");
  return <section aria-labelledby="ca-investigation">
    <h3 id="ca-investigation">{label("本次独立只读调查", "Independent read-only investigation")}</h3>
    <p>{action && <>{label(...action)}{" "}</>}<code>{report.summary.next}</code></p>
    {readbackUnconfirmed && <p>{label(
      "请保存报告，按操作编号只读核对原数据库和收据。仍无法确认时转人工，暂缓再次写入。",
      "Keep the report and check the original database and receipts by operation ID. Send unresolved effects for manual review and pause further writes.",
    )}</p>}
    {report.summary.domains.map(domain => {
      const name = domainName(domain.domain, label);
      const effect = currentSchema ? investigationEffects.get(domain.effect) : undefined;
      const snapshot = observedSnapshot(report, domain);
      const receiptCount = snapshot?.receipts.length;
      const mismatch = domain.effect === "STATE_RECEIPT_MISMATCH";
      const sourceUnconfirmed = currentSchema && domain.effect === "COMMITTED" && domain.gaps.includes(unrecordedCommit);
      const before = readbackState(domain.domain, domain.before);
      const execution = executionReadback(report, domain, snapshot, label);
      const refund = currentSchema && domain.domain === "order" && !!domain.operation;
      const review = refund && refundReviewNote(snapshot, label);
      const compareState = execution || mismatch || sourceUnconfirmed || (domain.effect === "NO_EFFECT_OBSERVED" && before !== undefined);
      const current = compareState ? readbackState(domain.domain, snapshot) : undefined;
      const operation = currentSchema && typeof domain.operation === "string" && domain.operation ? domain.operation : undefined;
      const showOperation = operation && (sourceUnconfirmed || domain.effect === "UNCONFIRMED" || timeline
        || (refund && snapshot?.order !== undefined));
      const trace = domain.domain === "order" && operation && refundObservation(report, operation, label);
      const progress = domain.domain === "ops" && operation && configurationProgress(report, operation, label);
      return <div key={domain.domain}>
        <p><strong>{name}</strong> · {effect && <>{label(...effect)}{" "}</>}<code>{domain.effect}</code></p>
        {receiptCount !== undefined && <p>{label("本次查到的收据", "Receipts in this readback")}{" "}
          <strong>{receiptCount}</strong>{label(" 条", "")}</p>}
        {currentSchema && domain.effect === "UNCONFIRMED" &&
          <p>{label("本次收据数未知", "Receipt count unknown in this readback")}</p>}
        {(current || showOperation || execution) && <>
          <dl aria-label={label("状态和收据核对", "State and receipt comparison")}>
            <div><dt>{label("操作编号", "Operation ID")}</dt><dd><code>{domain.operation}</code></dd></div>
            {(current || sourceUnconfirmed) && before && <div><dt>{label("写入前记录", "State before the write")}</dt>
              <dd><code>{before.versionOrStatus}</code> · {label("修订号", "revision")} {before.revision}</dd></div>}
            {execution && <div><dt>{refund ? label("执行时退款金额", "Refund at execution")
              : label("执行时读回", "Execution readback")}</dt><dd>{execution.history}</dd></div>}
            {current && <div><dt>{label("本次查到的状态", "State in this readback")}</dt>
              <dd><code>{current.versionOrStatus}</code> · {label("修订号", "revision")} {current.revision}</dd></div>}
            {execution && !refund && !current && <div><dt>{label("本次查到的状态", "State in this readback")}</dt>
              <dd>{label("未知，不能用执行时的记录代替。", "Unknown. The execution record cannot establish the current version.")}</dd></div>}
            {refund && <>
              <div><dt>{label("本次订单退款金额", "Refund on the order")}</dt>
                <dd>{amountInReport(snapshot?.order?.refunded_minor, snapshot?.order?.currency, label) ?? label("未知", "Unknown")}</dd></div>
              <div><dt>{label("本次收据金额", "Receipt amounts")}</dt>
                <dd>{!snapshot ? label("未知", "Unknown") : !snapshot.receipts.length ? label("无收据", "No receipts")
                  : snapshot.receipts.map(item => receiptAmount(item, label) ?? label("未知", "Unknown")).join(" / ")}</dd></div>
            </>}
          </dl>
          {execution?.difference && <p>{execution.difference}</p>}
          {review && <p>{review}</p>}
          {current && mismatch && <p>{label("保留调查报告，按操作编号核对本次查到的状态和收据。核对完成前暂停再次写入。",
            "Keep the investigation report and compare the current state and receipts for this operation ID. Pause further writes until the review is complete.")}</p>}
        </>}
        {progress && <p><strong>{label("原会话进度", "Original session progress")}</strong> · {progress}
          <br />{label(...configEffectReminder)}</p>}
        {operation && timeline && <OperationTimeline name={name} operation={operation} timeline={timeline} label={label} />}
        {trace && <div role="group" aria-label={label("原会话退款反馈", "Original refund feedback")}>
          <p><strong>{label("退款时的记录", "At the time of the refund")}</strong> · {trace.conclusion}</p>
          <div className="ca-actions">
            {trace.steps.map(({ event, text }) => {
              const target = event && timeline?.events[event.seq - 1];
              return timeline && event && target && target.seq === event.seq && target.kind === event.kind
                && target.sha256 === event.sha256 && /^[a-f0-9]{64}$/.test(event.sha256)
                ? <button key={text} type="button" onClick={() => timeline.select(target)}>{text}</button>
                : <span key={text}>{text}</span>;
            })}
          </div>
          <p>{trace.warning}</p>
        </div>}
        {currentSchema && <dl aria-label={label("故障证据", "Fault evidence")}>
          {faultLabels.map(([key, cn, en]) => {
            const value = domain.fault?.[key];
            return <div key={key}><dt>{label(cn, en)}</dt>
              <dd>{value === true ? label("是", "Yes") : value === false ? label("否", "No") : label("未知", "Unknown")}</dd>
            </div>;
          })}
        </dl>}
        {domain.gaps.length > 0 && <ul aria-label={label("证据缺口", "Evidence gaps")}>
          {domain.gaps.map(gap => {
            const explanation = currentSchema || gap === "FAULT_EVENT_NOT_PERSISTED" ? investigationGaps.get(gap) : undefined;
            return <li key={gap}>{explanation && <>{label(...explanation)}{" "}</>}<code>{gap}</code></li>;
          })}
        </ul>}
      </div>;
    })}
    <p>{completion} · {report.issuer === "NOT_ESTABLISHED"
      ? label("签发者未确立", "Issuer not established") : report.issuer}</p>
    <p>{currentSchema
      ? label("网关响应摘要一致。下载后用 CLI 复核内容。", "Gateway response digest matched. Use the CLI to check the exported content.")
      : label("此诊断版本需用原版校验工具。", "Use the original verifier for this investigation format.")}</p>
  </section>;
}

type RequestReadback = "notChecked" | "checking" | "missing" | "unavailable" | "directoryMismatch";
const requestReadbackMessages: Record<RequestReadback, [string, string]> = {
  notChecked: ["原请求仍待本页只读核对。", "The original request still needs a read-only check on this page."],
  checking: ["正在只读核对原请求。", "Checking the original request read-only."],
  missing: ["本次核对暂未找到原请求的记录。", "No record was found for the original request in this check."],
  unavailable: ["本页未能完成只读核对。", "This page could not complete the read-only check."],
  directoryMismatch: ["当前目录与原目录不同。", "The open data directory differs from the original directory."],
};

function submissionReplyText(reply: SubmissionReply, label: Label) {
  return reply === "rejected"
    ? label("网关拒绝了这次提交。", "The gateway rejected this submission.")
    : label("没有收到可确认的提交回复。", "No verified submission reply was received.");
}

export function AgentRequestRecovery({
  requestId, ownerId, latestSessionId, label, origin = "", submissionReply, readback = "notChecked",
}: RecoveryRequest & {
  label: Label; origin?: string; latestSessionId?: string | null;
  submissionReply?: SubmissionReply; readback?: RequestReadback;
}) {
  if (normalizeAgentRequestId(requestId) !== requestId || normalizeAgentSessionId(ownerId) !== ownerId) return null;
  const link = requestRecoveryPath({ requestId, ownerId });
  const latestSessionLink = latestSessionId && normalizeAgentSessionId(latestSessionId) === latestSessionId
    ? route + "?" + new URLSearchParams({ session: latestSessionId, owner: ownerId }) : null;
  const requestLabel = label("原请求编号", "Original request ID");
  const ownerLabel = label("原目录标识", "Original data directory ID");
  const linkLabel = label("按原请求只读找回", "Find the original request read-only");
  const pause = label("结果核对前，暂停再次提交。", "Pause further submissions until the outcome is reconciled.");
  const terminalLookup = `--owner $owner --request='${requestId}' --expected-owner-id '${ownerId}'`;
  const terminal = `& $py -B -m runtime.runproof_runtime.effectwitness.competition_agent_investigate ${terminalLookup}`;
  const summary = label("--summary zh-CN", "--summary en-US");
  const handoff = [
    `${requestLabel} ${requestId}`,
    `${ownerLabel} ${ownerId}`,
    `${linkLabel} ${origin}${link}`,
    "",
    label("本页观察到的提交回复", "Submission reply observed by this browser"),
    submissionReply ? submissionReplyText(submissionReply, label)
      : label("本页没有可交接的提交观察。", "This page has no submission observation to share."),
    "",
    label("本页的只读核对", "Read-only check on this page"),
    label(...requestReadbackMessages[readback]),
    "",
    pause,
    label("查回原会话后，保存调查报告和完整 SHA-256。", "When you find the original session, save its investigation and full SHA-256."),
    label("若可下载原 Witness，请单独保存。", "Save any original Witness separately."),
    "",
    label("网页服务关闭后的只读调查", "Read-only investigation with the web service stopped"),
    label("先停止对原目录的写入。", "Stop writes to the original directory."),
    evidenceShellLocation(label),
    label("把 $py 设为已安装的 Python 路径，把 $owner 设为原数据目录的完整路径。",
      "Set $py to the installed Python path and $owner to the full path of the original data directory."),
    label("在原目录外的已有文件夹中给 $report 选一个新文件名。调查成功后才会创建文件。若提示 OUTPUT_EXISTS，换用新文件名。",
      "Set $report to a new file in an existing folder outside the data directory. The file is created once the investigation succeeds. If you see OUTPUT_EXISTS, choose a new filename."),
    `${terminal} --output $report ${summary}`,
    "",
    label("从账本取回原 Witness", "Recover the original Witness from the ledger"),
    label("为 $witness 选原目录外另一个新文件。成功后，用匹配版本的验证器核对文件。",
      "Set $witness to another new file outside the data directory. After the command succeeds, check the file with the matching verifier."),
    `${terminal} --original-witness --output $witness`,
    "",
    label("原凭证缺失且需要旧版源码时，从账本查找", "Find the older source from the ledger when the Witness is unavailable"),
    label("按运行手册准备 $candidates，也就是候选本地提交的完整 SHA。先执行比对。",
      "Use the runbook to set $candidates to the full SHAs of the local commits to compare. Run the comparison first."),
    `& $py -B -m runtime.runproof_runtime.effectwitness.competition_agent_source_match ${terminalLookup} --summary ${label("zh-CN", "en-US")} @candidates`,
    label("把 $commit 设为可信且匹配的完整 SHA，把 $report 设为原目录外的新文件路径。生成后用相同版本核对报告。",
      "Set $commit to a trusted matching full SHA and $report to a new file outside the data directory. Check the saved report with the same version."),
    `${terminal} --source-commit $commit --output $report ${summary}`,
  ].join("\n");

  return <aside id="ca-request-recovery" className="ca-effect" aria-labelledby="ca-request-recovery-title">
    <h3 id="ca-request-recovery-title" tabIndex={-1}>{label("保留原请求", "Keep the original request")}</h3>
    <p>{pause}</p>
    <dl>
      <div><dt>{requestLabel}</dt><dd><code>{requestId}</code></dd></div>
      <div><dt>{ownerLabel}</dt><dd><code>{ownerId}</code></dd></div>
    </dl>
    <div className="ca-actions">
      <a href={link}>{linkLabel}</a>
    </div>
    {latestSessionLink && <div className="ca-actions">
      <a href={latestSessionLink} target="_blank" rel="noopener">
        {label("在新标签页查看本目录最近会话", "View this directory's latest session in a new tab")}
      </a>
    </div>}
    <HandoffSummary title={label("原请求交接摘要", "Original request handoff")} text={handoff} label={label} />
  </aside>;
}

export function AgentSubmissionNotice({ feedback, label }: { feedback: SubmissionFeedback; label: Label }) {
  if (feedback.kind === "notSent") {
    const explanations: Record<PreflightStop["reason"], [string, string]> = {
      directoryChanged: ["提交前检测到数据目录已切换。", "The data directory changed before submission."],
      admissionChanged: ["当前目录已无法启动新的实验。", "This directory no longer allows a new experiment."],
      checksUnavailable: ["提交前的检查未能完成。", "Could not finish the checks before submission."],
      noRequestId: ["当前浏览器无法生成请求编号。", "The browser could not generate a request ID."],
    };
    return <div className="ca-effect" role="status">
      <p><strong>{label(...explanations[feedback.reason])}{" "}{label("请求未发出。", "The request was never sent.")}</strong></p>
      {feedback.reason === "directoryChanged" && <dl>
        <div><dt>{label("原数据目录标识", "Original data directory ID")}</dt><dd><code>{feedback.expectedOwner}</code></dd></div>
        <div><dt>{label("当前数据目录标识", "Current data directory ID")}</dt><dd><code>{feedback.currentOwner}</code></dd></div>
      </dl>}
      <p>{feedback.reason === "noRequestId"
        ? label("请用可信 HTTPS 或本机回环地址打开，确认浏览器支持 randomUUID。",
          "Use trusted HTTPS or a loopback address and check browser support for randomUUID.")
        : label("请核对目录，再刷新只读结果。", "Check the directory, then refresh read-only results.")}</p>
    </div>;
  }
  return <p role="status">
    <strong>{submissionReplyText(feedback.kind, label)}</strong>{" "}
    {label("请刷新只读结果，按原请求编号核对。核对前暂停重试。",
      "Refresh read-only results for the original request ID. Pause retries until you reconcile it.")}
  </p>;
}

export function CompetitionAgentPage({ search }: { search: string }) {
  const zh = useI18n().locale === "zh-CN";
  const l = (cn: string, en: string) => zh ? cn : en;
  const params = new URLSearchParams(search);
  const requested = params.get("session");
  const requestedRequest = params.get("request");
  const handoffOwner = params.get("owner");
  const handoffDigest = params.get("report_sha256");
  const explicitLookup = requested !== null || requestedRequest !== null;
  const followsPending = !explicitLookup && handoffOwner === null && handoffDigest === null;
  const linkKind = requestedRequest === null ? "session" : "request";
  const linkId = requestedRequest ?? requested;
  const [lookupKind, setLookupKind] = useState<"session" | "request">(linkKind);
  const [lookupId, setLookupId] = useState(linkId ?? "");
  const [lookupFormatError, setLookupFormatError] = useState(false);
  const [session, setSession] = useState<AgentSession | null>(null);
  const [cap, setCap] = useState<AgentCapability | null>(null);
  const [notice, setNotice] = useState("");
  const [confirmation, setConfirmation] = useState(false);
  const [submissionPhase, setSubmissionPhase] = useState<SubmissionPhase | null>(null);
  const [pendingRecovery, setPendingRecovery] = useState<RecoveryRequest | null>(null);
  const [missingRequest, setMissingRequest] = useState<string | null>(null);
  const [submission, setSubmission] = useState<SubmissionFeedback | null>(null);
  const [investigation, setInvestigation] = useState<InvestigationRead | null>(null);
  const [investigationExportError, setInvestigationExportError] = useState<string | null>(null);
  const [witnessExport, setWitnessExport] = useState<WitnessExport | null>(null);
  const [selected, setSelected] = useState(() => Number(params.get("event")) || 0);
  const [refresh, setRefresh] = useState(0);
  const [lookingUp, setLookingUp] = useState(true);
  const busy = submissionPhase === "issued";
  const reading = lookingUp || investigation?.state === "loading";
  const generation = useRef(0);
  const readController = useRef<AbortController | null>(null);
  const submitting = useRef<SubmissionPhase | null>(null);
  const invalidateReads = useCallback(() => {
    generation.current++;
    readController.current?.abort();
  }, []);
  const refreshReadback = useCallback(() => {
    invalidateReads();
    setCap(null);
    setRefresh(x => x + 1);
  }, [invalidateReads]);
  const showPendingRequest = useCallback((ownerId: string, requestId: string) => {
    setPendingRecovery({ requestId, ownerId });
    setMissingRequest(null);
    setNotice("RECONCILE_REQUIRED");
    setConfirmation(false);
  }, []);

  // Invalidate pending results when navigation commits, before the new session can be acted on.
  useLayoutEffect(() => {
    const epoch = ++generation.current;
    const current = () => generation.current === epoch;
    const controller = new AbortController();
    readController.current = controller;
    const { signal } = controller;
    setLookingUp(true);
    setCap(null); setSession(null); setNotice(""); setInvestigation(null); setConfirmation(false);
    setPendingRecovery(null);
    setMissingRequest(null);
    setSubmission(previous => previous?.kind === "notSent" ? null : previous);
    setInvestigationExportError(null);
    setWitnessExport(null);
    setSelected(Number(new URLSearchParams(window.location.search).get("event")) || 0);
    async function read() {
      try {
        const { capability: value, session: data, pendingId: key } = await readAgentSession(requested, readPendingRequest,
          { owner: handoffOwner, reportSha256: handoffDigest, requestId: requestedRequest, signal });
        if (!current()) return;
        setCap(value);
        if (value.instance) {
          const pendingId = readPendingRequest(value.instance);
          if (pendingId && data?.request_id === pendingId && (key === pendingId || followsPending)) {
            savePendingRequest(value.instance, null);
          } else if (pendingId && followsPending) {
            showPendingRequest(value.instance, pendingId);
            return;
          }
        }
        setSession(data);
        if (data) {
          setSubmission(null);
          setInvestigation({ state: "loading" });
          void publishInvestigation(data, current, setInvestigation, signal);
        }
      } catch (error) {
        if (!current()) return;
        if (error instanceof AgentLookupFailure) {
          setCap(error.capability);
          setMissingRequest(error.missingRequest);
          if (error.pendingId && error.capability.instance) {
            setPendingRecovery({ requestId: error.pendingId, ownerId: error.capability.instance });
          }
        }
        setNotice(reasonCode(error, "READBACK_UNAVAILABLE"));
      } finally {
        if (current()) setLookingUp(false);
      }
    }
    void read();
    return invalidateReads;
  }, [requested, requestedRequest, search, refresh, handoffOwner, handoffDigest, followsPending, showPendingRequest, invalidateReads]);

  const loadedOwner = cap?.instance;
  const displayedRequest = pendingRecovery?.requestId ?? null;
  useEffect(() => {
    if (!followsPending || !loadedOwner || session) return;
    let last = displayedRequest;
    const syncPending = (requestId: string | null) => {
      if (submitting.current === "issued" || requestId === last) return;
      last = requestId;
      if (requestId) showPendingRequest(loadedOwner, requestId);
      else refreshReadback();
    };
    const unsubscribe = subscribeToPendingRequest(loadedOwner, syncPending);
    syncPending(readPendingRequest(loadedOwner));
    return unsubscribe;
  }, [followsPending, loadedOwner, session, displayedRequest, showPendingRequest, refreshReadback]);

  useEffect(() => {
    setLookupKind(linkKind);
    setLookupId(linkId ?? "");
    setLookupFormatError(false);
  }, [linkKind, linkId]);

  useEffect(() => {
    if (session && selected) document.querySelector<HTMLButtonElement>(
      '.ca-events button[aria-current="step"]')?.focus({ preventScroll: true });
  }, [session?.session_id, selected]);
  const startAllowed = mayStart(cap, pendingRecovery !== null) && !submissionPhase && !notice && !session && !explicitLookup;
  const linkedRecovery = requested === null && requestedRequest && handoffOwner && handoffDigest === null
    ? { requestId: requestedRequest.trim(), ownerId: handoffOwner } : null;
  const recovery = session ? null : pendingRecovery ?? linkedRecovery;
  const visibleSubmission = !session && submission && (submission.kind === "notSent" ? followsPending
    : requested === null && handoffDigest === null && requestedRequest === submission.requestId && handoffOwner === submission.ownerId)
    ? submission : null;
  const submissionReply = visibleSubmission?.kind === "notSent" ? undefined : visibleSubmission?.kind;
  let requestReadback: RequestReadback = "notChecked";
  if (lookingUp) requestReadback = "checking";
  else if (notice === "HANDOFF_OWNER_MISMATCH") requestReadback = "directoryMismatch";
  else if (notice === "RECONCILE_REQUIRED" && recovery?.requestId === missingRequest) requestReadback = "missing";
  else if (notice && notice !== "RECONCILE_REQUIRED") requestReadback = "unavailable";
  const investigationFile = investigation?.state === "ready" ? investigation : null;
  const investigationName = session && investigationFile
    ? investigationFilename(session.session_id, investigationFile.hash) : null;
  const exportAvailability = session && agentExportAvailability(session, investigationFile !== null);
  const sessionMessages: Record<string, [string, string]> = {
    IDENTITY_NOT_FOUND: requestedRequest === null
      ? ["找不到所选会话。请核对编号和当前打开的数据目录。",
        "Session not found. Check the ID and the data directory currently open."]
      : ["在当前数据目录找不到该原请求。请核对编号大小写和数据目录。",
        "The original request was not found in the current data directory. Check the ID's case and the directory."],
    HANDOFF_OWNER_MISMATCH: ["当前打开的目录与交接时不同。请打开原数据目录，再刷新只读结果。",
      "The open data directory differs from the handoff. Open the original directory, then refresh the read-only results."],
    AMBIGUOUS_LOOKUP: ["链接只能指定一种编号。请选择会话编号或原请求编号重新查找。",
      "A link can specify one type of ID. Search using the session ID or the original request ID."],
    INVALID_HANDOFF: ["交接链接里的编号、目录或报告指纹不符合格式。请重新复制链接，或直接按编号查找。",
      "The handoff link has an invalid ID, directory or report fingerprint. Copy the link again or search by ID."],
    RECONCILE_REQUIRED: visibleSubmission?.kind === "rejected"
      ? ["原请求仍需只读核对。请刷新只读结果。", "The original request still needs a read-only check. Refresh read-only results."]
      : ["请求结果待核对。请刷新只读结果。", "Request outcome unconfirmed. Refresh read-only results."],
  };
  const sessionNotice = l(...(sessionMessages[notice] ??
    ["暂无法核对会话。请刷新只读结果。", "Session readback unavailable. Refresh read-only results."]));
  const lookupNotice = explicitLookup || handoffOwner !== null || handoffDigest !== null ? notice : "";
  const invalidLookup = lookupFormatError || (lookupKind === linkKind &&
    (lookupNotice === "INVALID_SESSION_ID" || lookupNotice === "INVALID_REQUEST_ID"));
  const pairedVerification = investigationFile?.report.schema === investigationSchema
    && handoffDigest !== null && handoffDigest !== investigationFile.hash;
  function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalize = lookupKind === "request" ? normalizeAgentRequestId : normalizeAgentSessionId;
    const id = normalize(lookupId);
    if (id === null) {
      setLookupFormatError(true);
      return;
    }
    setLookupFormatError(false);
    setLookupId(id);
    const sameLookup = lookupKind === linkKind && linkId !== null && normalize(linkId) === id;
    if (sameLookup && lookupNotice !== "AMBIGUOUS_LOOKUP" && lookupNotice !== "INVALID_HANDOFF") {
      if (!reading) refreshReadback();
    } else {
      invalidateReads();
      navigate(route + "?" + new URLSearchParams({ [lookupKind]: id }));
    }
  }
  function bookmark(id: string, event?: number) {
    const next = new URLSearchParams();
    next.set(linkKind, requestedRequest?.trim() ?? id);
    if (requestedRequest !== null || (requested && normalizeAgentSessionId(requested) === id)) {
      if (handoffOwner !== null) next.set("owner", handoffOwner);
      if (handoffDigest !== null) next.set("report_sha256", handoffDigest);
    }
    if (event) next.set("event", String(event));
    history.replaceState(history.state, "", route + "?" + next.toString());
  }
  function selectTimelineEvent(event: AgentEvent, scroll = false) {
    if (!session) return;
    setSelected(event.seq);
    bookmark(session.session_id, event.seq);
    if (scroll) {
      const target = document.getElementById(`ca-event-${event.seq}`);
      target?.focus({ preventScroll: true });
      target?.scrollIntoView({ block: "center" });
    }
  }
  async function start() {
    if (!startAllowed || !confirmation || !cap?.instance || submitting.current) return;
    submitting.current = "checking";
    setSubmissionPhase("checking");
    setSubmission(null);
    const epoch = generation.current;
    const ownerId = cap.instance;
    let original: RecoveryRequest | null = null;
    try {
      const fresh = await agentApi.capability(readController.current?.signal);
      if (epoch !== generation.current) return;
      if (normalizeAgentSessionId(ownerId) !== ownerId) throw Error("OWNER_CHANGED");
      if (fresh.instance !== ownerId) {
        if (!fresh.instance || normalizeAgentSessionId(fresh.instance) !== fresh.instance
            || fresh.mode !== agentMode || fresh.provider_reservations !== 0) throw Error("OWNER_CHANGED");
        setCap(null);
        setSubmission({ kind: "notSent", reason: "directoryChanged", expectedOwner: ownerId, currentOwner: fresh.instance });
        return;
      }
      const pendingId = readPendingRequest(ownerId);
      if (pendingId) {
        showPendingRequest(ownerId, pendingId);
        return;
      }
      if (!mayStart(fresh, false)) {
        setCap(null);
        setSubmission({ kind: "notSent", reason: "admissionChanged" });
        return;
      }
      const id = newRequestId(normalizeAgentRequestId);
      if (!id) {
        setSubmission({ kind: "notSent", reason: "noRequestId" });
        return;
      }
      const request = { requestId: id, ownerId };
      // Keep a bound read-only address even if the tab reloads while the POST is in flight.
      history.replaceState(history.state, "", requestRecoveryPath(request));
      savePendingRequest(ownerId, id);
      setPendingRecovery(request);
      setSubmissionPhase("issued");
      original = request;
      submitting.current = "issued";
      const data = await agentApi.start(id, ownerId);
      if (epoch !== generation.current) return;
      if (data.mode !== agentMode || data.request_id !== id || data.owner_id !== ownerId || data.provider_reservations !== 0
          || typeof data.session_id !== "string" || normalizeAgentSessionId(data.session_id) !== data.session_id) {
        throw Error("SESSION_IDENTITY");
      }
      if (readPendingRequest(ownerId) === id) savePendingRequest(ownerId, null);
      bookmark(data.session_id);
    } catch (error) {
      if (epoch !== generation.current) return;
      if (original) {
        setSubmission({ ...original, kind: error instanceof SessionNotAdmitted ? "rejected" : "unconfirmed" });
      } else {
        setCap(null);
        setSubmission({ kind: "notSent", reason: "checksUnavailable" });
      }
    } finally {
      submitting.current = null;
      setSubmissionPhase(null);
      setConfirmation(false);
      // Resolve the selected request or session using the GET-only route.
      if (epoch === generation.current && original) window.dispatchEvent(new PopStateEvent("popstate"));
    }
  }
  function downloadInvestigation() {
    if (!cap || !investigationFile || !investigationName) return;
    try {
      downloadEvidence(investigationFile.bytes, investigationName);
      setInvestigationExportError(null);
    } catch (error) {
      setInvestigationExportError(reasonCode(error, "EXPORT_UNAVAILABLE"));
    }
  }

  async function downloadWitness() {
    if (!session || !cap || !exportAvailability?.witness || witnessExport?.state === "loading") return;
    const epoch = generation.current;
    setWitnessExport({ state: "loading" });
    try {
      const { bytes, hash } = await readAgentWitness(session, readController.current?.signal);
      if (epoch !== generation.current) return;
      const filename = session.session_id + "-witness.json";
      downloadEvidence(bytes, filename);
      setWitnessExport({ state: "ready", hash, filename });
    } catch (error) {
      if (epoch !== generation.current) return;
      setWitnessExport({ state: "unavailable", reason: reasonCode(error, "EXPORT_UNAVAILABLE") });
    }
  }

  const focus = session?.events.find(item => item.seq === selected);
  const next = session?.events.find(item => item.kind === "AGENT_INTENT" && item.data.intent?.candidate_id === "ops");
  return <AppShell lab surfaceName={l("离线参考 Agent", "Offline reference Agent")} version={cap?.version ?? "Reference Agent"}><div className="competition-agent">
    <header className="ca-hero">
      <div className="ca-intro">
        <div>
          <span>{l("RunProof　/　离线参考 Agent", "Offline reference Agent")}</span>
          <h1>{zh ? <><span>工具超时，</span><wbr /><span>写入生效了吗？</span></> : "Timed out. Did the write go through?"}</h1>
          <p>{l("先查原请求，再决定继续、结束调查或转人工。", "Check the original request before you proceed, close the case or ask for help.")}</p>
        </div>
        <AgentEntry label={l} state={{
          phase: submissionPhase, loading: lookingUp, session: !!session, recovery: !!recovery,
          notice: !!notice || !!visibleSubmission, lookup: !!lookupNotice, ready: startAllowed, capability: cap,
        }} />
      </div>
      {typeof __RPF_INQUIRY__ !== "undefined" && __RPF_INQUIRY__ && !submissionPhase && !recovery
        && (!lookingUp || followsPending) && (!session || !explicitLookup)
        && <InquiryDesk key={lookingUp ? "checking" : "ready"} label={l} pending={lookingUp} />}
      <nav className="ca-paths" aria-label={l("从这里开始", "Start here")}>
        {!submissionPhase && <a href={compareReplies} rel="noreferrer">
          <strong>{l("核对五份回复", "Check five replies")}</strong>
          <span>{l("用样本找漏报，无需编号", "Try a sample without an ID")}</span></a>}
        {!submissionPhase && <a href="/effectwitness/workbench?view=decisions" rel="noreferrer">
          <strong>{l("试判六次超时", "Try six timeouts")}</strong>
          <span>{l("自己判断，或查改版风险", "Decide or check regressions")}</span></a>}
        <button type="button" disabled={!!submissionPhase} onClick={() => document.getElementById("ca-lookup-kind")?.focus()}>
          <strong>{l("按编号查找", "Look up an ID")}</strong>
          <span>{l("原请求或会话", "Request or session")}</span></button>
        <button type="button" disabled={!!submissionPhase} onClick={() => {
          const saved = document.querySelector<HTMLDetailsElement>("#ca-saved-evidence");
          if (saved) {
            saved.open = true;
            saved.querySelector("summary")?.focus();
            saved.scrollIntoView({ block: "start" });
          }
        }}>
          <strong>{l("核对本机文件", "Verify local files")}</strong>
          <span>{l("调查报告或原始凭证", "Report or Witness")}</span></button>
      </nav>
    </header>
    <section className="ca-panel" aria-labelledby="ca-lookup">
      <h2 id="ca-lookup" tabIndex={-1}>{l("查找原会话", "Find an original session")}</h2>
      <form onSubmit={lookup}>
        <div className="ca-lookup-kind">
          <label htmlFor="ca-lookup-kind">{l("查找方式", "Find by")}</label>
          <select id="ca-lookup-kind" value={lookupKind} onChange={event => {
            setLookupKind(event.target.value === "request" ? "request" : "session");
            setLookupFormatError(false);
          }}>
            <option value="session">{l("会话编号", "Session ID")}</option>
            <option value="request">{l("原请求编号", "Original request ID")}</option>
          </select>
        </div>
        <label htmlFor="ca-lookup-id">{lookupKind === "request" ? l("原请求编号", "Original request ID")
          : l("会话编号", "Session ID")}</label>
        <div className="ca-actions ca-session-lookup">
          <input id="ca-lookup-id" type="text" value={lookupId} autoComplete="off" autoCapitalize="none" spellCheck={false}
            aria-invalid={invalidLookup || undefined} aria-describedby={invalidLookup ? "ca-lookup-error" : "ca-lookup-help"}
            onChange={event => { setLookupId(event.target.value); setLookupFormatError(false); }} />
          <button type="submit" disabled={busy}>{l("查找会话", "Find session")}</button>
        </div>
        <p id="ca-lookup-help">{lookupKind === "request" ? l(
          "请求编号区分大小写，仅在当前数据目录查找。",
          "Request IDs are case-sensitive. Search is limited to the current data directory.",
        ) : l("可从交接摘要复制会话编号。", "Paste the session ID from the handoff summary.")}</p>
        {invalidLookup
          ? <p id="ca-lookup-error" role="alert">{lookupKind === "request" ? l(
            "请输入有效的原请求编号。编号为 8 到 80 位，可用字母、数字、连字符和下划线。",
            "Enter a valid original request ID. Use 8 to 80 letters, digits, hyphens or underscores.",
          ) : l("请输入完整的 32 位会话编号。", "Enter the full 32-character session ID.")}</p>
          : lookupNotice && <p role="status">{sessionNotice}{" "}
            {lookupNotice === "IDENTITY_NOT_FOUND" && requestedRequest !== null && <><code>{requestedRequest}</code>{" "}</>}
            <code>{lookupNotice}</code></p>}
        {(lookupNotice || requestedRequest !== null) && cap && <p>{l("当前数据目录", "Current data directory")} <code>{cap.owner}</code>
          {cap.instance && <> · <code>{cap.instance}</code></>}</p>}
        {lookupNotice === "HANDOFF_OWNER_MISMATCH" &&
          <p>{l("交接目录标识", "Handoff directory ID")} <code>{handoffOwner}</code></p>}
      </form>
      <div className="ca-actions ca-refresh">
        <button type="button" disabled={busy || reading} onClick={refreshReadback}>{l("刷新只读结果", "Refresh read-only results")}</button>
        <span role="status">{lookingUp ? l("正在查找会话。", "Looking up the session.")
          : l("下方可核对本机文件。", "Check local files below.")}</span>
      </div>
      <ConfigSaveVerification key={`${linkKind}:${linkId ?? ""}:${handoffOwner ?? ""}`} label={l} />
      <SavedEvidenceVerification label={l} />
      {requested && handoffDigest && lookupNotice && lookupNotice !== "INVALID_HANDOFF" && lookupNotice !== "AMBIGUOUS_LOOKUP" &&
        <HandoffEvidenceVerification sessionId={requested} original={handoffDigest} label={l} />}
    </section>
    {session && <section className="ca-panel" aria-labelledby="ca-evidence">
      <h2 id="ca-evidence" tabIndex={-1}>{l("调查与证据", "Investigation and evidence")}</h2>
      {!explicitLookup && <p>{l("本目录最近一次本地实验", "Latest local experiment in this directory")} · <code>{session.session_id}</code></p>}
      {/* Keep both targets above every block that grows during an asynchronous read. */}
      <div className="ca-downloads">
        <div>
          <button type="button" disabled={!cap || !exportAvailability?.investigation} onClick={downloadInvestigation}
            aria-describedby={investigationName ? "ca-report-purpose ca-investigation-filename" : "ca-report-purpose"}>
            {l("下载调查报告", "Download investigation")}
          </button>
          <span id="ca-report-purpose">{l("保存这次查到的业务结果。", "Save the business results from this readback.")}</span>
        </div>
        {exportAvailability?.witness && <div>
          <button type="button" disabled={!cap || witnessExport?.state === "loading"} onClick={downloadWitness}
            aria-describedby="ca-witness-purpose">
            {l("下载 Agent Witness", "Download Agent Witness")}
          </button>
          <span id="ca-witness-purpose">{l("原始凭证记录了执行时的完成情况。", "Completion recorded. Save the original execution evidence.")}</span>
        </div>}
      </div>
      <div className="ca-columns">
        <div>
          {investigation?.state === "loading" && <p role="status">{l("正在读取本次调查证据。", "Loading investigation evidence.")}</p>}
          {investigation?.state === "unavailable" &&
            <InvestigationUnavailable reason={investigation.reason} witnessAvailable={exportAvailability?.witness} label={l} />}
          {investigationFile && <InvestigationEvidence report={investigationFile.report} label={l}
            timeline={{ events: session.events, select: event => selectTimelineEvent(event, true) }} />}
        </div>
        <div>
          {investigationFile && <h3>{l("调查报告", "Investigation report")}</h3>}
          {investigationFile && <p>{l("调查 SHA-256", "Investigation SHA-256")} <code>{investigationFile.hash}</code></p>}
          {investigationName && <p id="ca-investigation-filename">{l("下载文件名", "Download filename")} <code>{investigationName}</code></p>}
          {investigationExportError && <p role="status">{l(
            "调查报告下载失败。可重试下载。", "Could not download the investigation. Try the download again.",
          )} <code>{investigationExportError}</code></p>}
          {investigationFile?.report.schema === investigationSchema && !pairedVerification &&
            <EvidenceVerification kind="investigation" hash={investigationFile.hash} label={l} />}
          {exportAvailability?.witness && witnessExport && <div className="ca-effect">
            <h3>{l("原 Agent Witness", "Original Agent Witness")}</h3>
            {witnessExport.state === "loading" &&
              <p role="status">{l("正在核对原始凭证。", "Checking original execution evidence.")}</p>}
            {witnessExport.state === "ready" && <>
              <p role="status">Witness SHA-256 <code>{witnessExport.hash}</code></p>
              <EvidenceVerification kind="witness" hash={witnessExport.hash} label={l} />
            </>}
            {witnessExport.state === "unavailable" && <p role="status">{l(
              "Agent Witness 下载失败。可重试下载。", "Could not download the Agent Witness. Try the download again.",
            )} <code>{witnessExport.reason}</code></p>}
          </div>}
        </div>
      </div>
      {investigation?.state === "unavailable" && handoffDigest && !lookupNotice &&
        <HandoffEvidenceVerification sessionId={session.session_id} original={handoffDigest} label={l} />}
      {investigationFile && <>
        {handoffDigest && <HandoffReportComparison original={handoffDigest} current={investigationFile.hash} label={l} />}
        <InvestigationHandoff key={`${handoffDigest}:${investigationFile.hash}`}
          expected={pairedVerification ? handoffDigest : null} current={investigationFile.report}
          hash={investigationFile.hash} label={l} origin={window.location.origin}
          witness={exportAvailability?.witness && witnessExport?.state === "ready" ? witnessExport : undefined} />
      </>}
    </section>}
    <section className="ca-panel" aria-labelledby="ca-start">
      <h2 id="ca-start" tabIndex={-1}>{l("受控双域实验", "Controlled dual-domain experiment")}</h2>
      <p>{l("场景：订单退款 → 只读对账 → 配置变更", "Scenario: refund → read-only reconciliation → configuration change")} · {l("工具白名单", "Tool allowlist")} <code>refund_order, apply_config</code></p>
      {visibleSubmission ? <AgentSubmissionNotice feedback={visibleSubmission} label={l} /> :
        submissionPhase === "checking" ? <p role="status">{l(
          "正在核对提交前的数据目录。", "Checking the data directory before submission.",
        )}</p> :
        <p role="status">{lookupNotice ? l("尚未打开所选会话。", "The selected session has not opened.")
        : notice ? <>{sessionNotice} <code>{notice}</code></>
        : session?.status || (startAllowed ? l("可运行一次本地模拟。", "One local simulation available.")
        : cap?.readonly === true ? l("当前目录只读。", "Read-only directory.")
        : cap?.blocked ? l("新实验已被阻止。", "New runs blocked.")
        : lookingUp ? l("正在查询 Gateway", "Checking Gateway")
        : l("当前无法开始新实验。", "New runs unavailable."))}</p>}
      <div className="ca-environment"><code>{cap?.profile ?? "effectwitness-reference/1"}</code>
        <span>SQLite · RULE POLICY · PROVIDER 0</span>{cap && <code>{cap.owner}</code>}</div>
      <label><input type="checkbox" checked={confirmation} disabled={!startAllowed} onChange={e => setConfirmation(e.target.checked)} /> {l("确认执行一次本地实验", "Confirm one local experiment")}</label>
      <div className="ca-actions">
        <button type="button" disabled={!startAllowed || !confirmation} onClick={start}>{l("运行受控 Agent 实验", "Run controlled Agent experiment")}</button>
      </div>
      {recovery && <AgentRequestRecovery key={requestRecoveryPath(recovery)} {...recovery}
        latestSessionId={!lookingUp && !submissionPhase && cap?.instance === recovery.ownerId ? cap.latest : null}
        submissionReply={submissionReply} readback={requestReadback}
        label={l} origin={window.location.origin} />}
      <div className="ca-contracts">
        {[
          ["Execution", l("工具白名单、操作身份、写入权限", "Allowed tools, operation identity and write permissions"), "execution"],
          ["Effect", l("退款 25.00 CNY 与配置更新", "Refund of CNY 25.00 and config update"), "effect"],
          ["Experiment", l("订单提交后丢失响应，每域一次写入", "Post-commit order response loss; one write per domain"), "experiment"],
        ].map(([name, summary, field]) => <details key={name}><summary>{name}</summary><p>{summary}</p>
          {session && <pre>{JSON.stringify(session.candidates.map(candidate => ({ domain: candidate.candidate, contract_sha256: candidate.sha256,
            values: candidate[field as "execution" | "effect" | "experiment"] })), null, 2)}</pre>}</details>)}
      </div>
    </section>
    {session && <section className="ca-panel" aria-labelledby="ca-trace">
      <h2 id="ca-trace">{l("Agent 行动与证据", "Agent actions and evidence")}</h2>
      <p>{l("会话", "Session")} <code>{session.session_id}</code> · {session.status}</p>
      {session.request_id && <p>{l("原请求编号", "Original request ID")} <code>{session.request_id}</code></p>}
      <div className="ca-columns">
        <div><h3>{l("行动时间线", "Action timeline")}</h3>
          <ol className="ca-events">{session.events.filter(item => keyEvents.has(item.kind)).map(event =>
            <li key={event.seq}><button id={`ca-event-${event.seq}`} type="button" aria-current={selected === event.seq ? "step" : undefined}
              data-kind={event.kind} onClick={() => selectTimelineEvent(event)}>
              <b>{String(event.seq).padStart(2, "0")}</b> {eventLabels[event.kind]?.[zh ? 0 : 1] ?? event.kind}
              <span>{eventValue(event) || event.origin}</span></button></li>)}</ol>
          {focus && <details><summary>{l("查看所选事件的绑定", "Inspect selected event bindings")}</summary><pre>{JSON.stringify(focus, null, 2)}</pre></details>}
        </div>
        <div><h3>{l("反馈怎样改变下一步", "How feedback changes the next action")}</h3>
          <p>{next?.data.intent?.tool ?? l("尚未记录配置变更提议", "No configuration change proposal was recorded")}</p>
          {next?.data.intent?.input_feedback_sha256 && <p>{l("输入反馈 SHA-256", "Input feedback SHA-256")} <code>{next.data.intent.input_feedback_sha256}</code></p>}
          {session.rounds.map(round => {
            const a = round.before.order ?? round.before.config;
            const b = round.after.order ?? round.after.config;
            const keys = round.domain === "order" ? ["status", "refunded_minor", "revision"] : ["release", "revision"];
            return <article className="ca-effect" key={round.domain}>
              <h3>{round.domain === "order" ? l("订单退款", "Order refund") : l("运维配置", "Configuration")}</h3>
              <p>{round.tool_status} · {round.outcome.contract_outcome}</p>
              <dl>{keys.map(key => <div key={key}><dt>{key}</dt><dd>{String(a?.[key])} → {String(b?.[key])}</dd></div>)}</dl>
              <p>{l("执行时记录的读回收据", "Readback receipts recorded during execution")} <strong>{round.after.receipts.length}</strong></p>
              <details><summary>{l("故障四态与收据详情", "Fault flags and receipt details")}</summary><pre>{JSON.stringify({ fault: round.fault, receipts: round.after.receipts, feedback: round.feedback }, null, 2)}</pre></details>
            </article>;
          })}
          <details><summary>{l("源码身份", "Source identity")}</summary><pre>{JSON.stringify(session.source, null, 2)}</pre></details>
        </div>
      </div>
    </section>}
    <section className="ca-panel" aria-labelledby="ca-platform"><h2 id="ca-platform">{l("RunProof 可靠性工具", "RunProof reliability tools")}</h2>
      <p>{l("以下页面使用仓库中的审阅样本。工程包还提供 Java Control Plane、DeepSeek 接入边界和 JiuwenSwarm MCP 源码。", "These pages use the repository’s reviewed fixtures. Source extensions include Java Control Plane, DeepSeek and JiuwenSwarm MCP.")}</p>
      <nav aria-label={l("平台能力", "Platform features")}>{links.map(([href, cn, en]) => <a key={href} href={href}>{l(cn, en)}</a>)}</nav>
    </section>
  </div></AppShell>;
}
