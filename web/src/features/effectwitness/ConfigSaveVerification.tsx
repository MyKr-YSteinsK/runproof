import { lazy, useEffect, useRef, useState, type FormEvent } from "react";
import {
  configSaveFingerprint as fingerprint, configSaveHandoffLimit, configSaveHandoffText,
  configSaveRequestNumber as requestNumber, parseConfigSaveHandoff, readConfigSaveVerdict,
  type ConfigSaveHandoff, type ConfigSaveVerdict,
} from "./configSaveHandoff";
import { HandoffSummary } from "./HandoffSummary";
import { ConfigSaveReceiver } from "./ConfigSaveReceiver";
import { SupplementFinder } from "./SupplementFinder";
import { FollowUpResults, prepareFollowUps, ReviewDownload, type FollowUpResult } from "./ConfigFollowUps";
import { evidenceSha256 } from "./productLocalApi";
import { configVerifierOrigin, verifyConfigSettings, type SettingsMatch } from "./configVerifier";
import { ConfigSettings } from "./ConfigSettings";
import "./competition-agent.css";

const ConfigPractice = lazy(() => import("./ConfigPractice"));
const maxFileBytes = 32 * 1024;
type Label = (zh: string, en: string) => string;
type Rejected = { status: "REJECTED"; reason: string; file: "intent" | "snapshot" | null };
type Result = ConfigSaveVerdict | Rejected;
type Checked = { result: Result; snapshotSha256: string | null; settings?: SettingsMatch };
type ResultCheck = { kind: "result"; original: Checked; extra?: Checked | "unavailable"; pair?: FollowUpResult;
  intentSha256: string; handoffMismatch: boolean };
type Check = { kind: "checking" } | { kind: "error"; reason: string; slot?: number } | ResultCheck | FollowUpResult;
type Translation = [string, string];

const reasons = new Map<string, Translation>([
  ["LOWER_VERSION", ["采集时版本降低，请核对补件顺序。", "Lower version. Check the supplied order."]],
  ["VERSION_CONTENT_CONFLICT", ["同版本的配置内容不一致。", "Settings differ at the same version."]],
  ["HANDOFF_RESULT_MISMATCH", ["交接说明与原件复核不一致。", "The handoff differs from the original evidence."]],
  ["SERIES_TOO_LARGE", ["材料合计超过网页限制，请用终端连续核对。", "Combined files exceed the page limit. Use the terminal verifier."]],
  ["ORIGINAL_RECEIPT_AND_HISTORY_MATCH", ["原请求的成功回执与历史一致。", "The original success receipt matches its history."]],
  ["OBSERVED_ROLLBACK_AND_UNCHANGED_STATE", ["回滚证据与保存前的配置一致。", "The rollback evidence matches the pre-save configuration."]],
  ["READBACK_UNAVAILABLE", ["缺少只读快照。", "The read-only snapshot is missing."]],
  ["ORIGINAL_RECEIPT_MISSING", ["快照中缺少原请求的回执。", "The snapshot has no receipt for this request."]],
  ["ORIGINAL_REQUEST_MISMATCH", ["快照对应另一笔配置请求。", "The snapshot belongs to a different configuration request."]],
  ["TARGET_MISMATCH", ["快照来自另一套数据库。", "The snapshot comes from a different database."]],
  ["DIFFERENT_REQUEST", ["快照中的回执对应另一笔请求。", "The snapshot receipt belongs to a different request."]],
  ["INVALID_RECEIPT", ["原请求的回执记录无效。", "The original request receipt is invalid."]],
  ["HISTORY_OR_STATE_MISMATCH", ["回执、历史或配置版本对不上。", "The receipt, history or configuration version does not match."]],
  ["CONTRADICTORY_EVIDENCE", ["现有证据互相矛盾。", "The available evidence is contradictory."]],
  ["REQUEST_NUMBER_MISMATCH", ["原意图中的请求号与输入不符。", "The intent has a different request number."]],
  ["INVALID_REQUEST_NUMBER", ["请输入原请求号，可用字母、数字、点、下划线和连字符，最多 128 位。",
    "Enter the original request number with up to 128 letters, digits, dots, underscores or hyphens."]],
  ["INVALID_INTENT", ["请选择原意图文件并填写其完整 SHA-256。", "Select the original intent file and enter its full SHA-256."]],
  ["INVALID_SNAPSHOT", ["请同时提供快照文件与完整 SHA-256，或清空两项。", "Supply both the snapshot and its full SHA-256, or clear both fields."]],
  ["HANDOFF_SNAPSHOT_REQUIRED", ["请选择原交接中的只读快照。", "Choose the original snapshot from the handoff."]],
  ["HANDOFF_FILE_REQUIRED", ["请选择 RunProof 交接说明文件。", "Select a RunProof handoff file."]],
  ["HANDOFF_FILE_TOO_LARGE", ["交接说明文件最多 2 KiB。", "The handoff file may be at most 2 KiB."]],
  ["INVALID_HANDOFF_FILE", ["无法载入这份交接文件。请选择完整的 UTF-8 RunProof 交接说明。",
    "This handoff file could not be loaded. Select a complete UTF-8 RunProof handoff."]],
  ["INVALID_ADDITIONAL_SNAPSHOT", ["请同时提供补充快照与它的完整 SHA-256，或清空两项。",
    "Supply both the additional snapshot and its full SHA-256, or clear both fields."]],
  ["INVALID_FILE_SHA256", ["请核对可信 SHA-256 的格式。", "Check the format of the trusted SHA-256."]],
  ["FILE_DIGEST_MISMATCH", ["文件与可信 SHA-256 不一致。", "The file does not match the trusted SHA-256."]],
  ["FILE_TOO_LARGE", ["每份文件最多 32 KiB。", "Each file may be at most 32 KiB."]],
  ["MALFORMED_EVIDENCE", ["文件格式有误，请核对交接原件。", "The file format is invalid. Check the original handoff files."]],
  ["VERIFIER_UNAVAILABLE", ["本机核验暂不可用。保留文件，确认源码或完整包在本机 4187 端口运行，或按手册在终端核对。",
    "Local verification is unavailable. Keep your files. Check that the source or complete package is running on local port 4187, or use the terminal verifier in the runbook."]],
]);

const statuses: Record<Result["status"], Translation> = {
  CONFIRMED_COMMITTED: ["已确认保存", "Save confirmed"],
  CONFIRMED_ROLLED_BACK: ["已确认回滚", "Rollback confirmed"],
  NEEDS_REVIEW: ["待人工核对", "Manual review needed"],
  REJECTED: ["文件核验未通过", "File verification rejected"],
};

function readResult(value: unknown, number: string): Result {
  if (value && typeof value === "object" && "status" in value && "reason" in value
      && typeof value.reason === "string" && reasons.has(value.reason)) {
    if (value.status === "REJECTED" && "file" in value
        && (value.file === null || value.file === "intent" || value.file === "snapshot")) {
      return { status: value.status, reason: value.reason, file: value.file };
    }
    const verdict = readConfigSaveVerdict(value, number);
    if (verdict) return verdict;
  }
  throw new Error("INVALID_VERIFICATION_REPLY");
}

async function upload(file: File, sha256: string) {
  let binary = "";
  for (const byte of new Uint8Array(await file.arrayBuffer())) binary += String.fromCharCode(byte);
  return { sha256, bytes: btoa(binary) };
}

function pickedFile(fields: FormData, key: string) {
  const file = fields.get(key);
  return file instanceof File && file.name ? file : null;
}

function resultHandoff(checked: Checked, intentSha256: string): ConfigSaveHandoff | null {
  const { result, snapshotSha256 } = checked;
  if (result.status === "REJECTED" || result.reason === "ORIGINAL_REQUEST_MISMATCH" || result.reason === "TARGET_MISMATCH") return null;
  return { ...result, intentSha256, snapshotSha256 };
}

function ResultEvidence({ result, settings, label, title }: {
  result: Result; settings?: SettingsMatch; label: Label; title?: string;
}) {
  const explanation = reasons.get(result.reason);
  const unknownVersion = label("未核实", "Unverified");
  return <div className="ca-effect">
    {title && <h3>{title}</h3>}
    {result.status === "REJECTED" ? <p role="alert">
      <strong>{label(...statuses.REJECTED)}</strong>{" · "}
      {result.file === "snapshot" ? label("快照", "Snapshot") : result.file === "intent" ? label("原意图", "Intent") : null}{" "}
      {explanation && label(...explanation)}
    </p> : <>
      <p><strong>{label(...statuses[result.status])}</strong> · <code>{result.requestNumber}</code></p>
      {explanation && <p>{label(...explanation)}</p>}
      <dl>
        <div><dt>{label("保存前版本", "Version before save")}</dt><dd>{result.beforeVersion}</dd></div>
        <div><dt>{label("原请求保存版本", "Version saved by this request")}</dt>
          <dd>{result.originalVersion ?? (result.status === "CONFIRMED_ROLLED_BACK" ? label("未产生", "None") : unknownVersion)}</dd></div>
        <div><dt>{label("快照采集时版本", "Version at snapshot time")}</dt><dd>{result.currentVersion ?? unknownVersion}</dd></div>
      </dl>
      <ConfigSettings match={settings} result={result} label={label} />
    </>}
  </div>;
}

type ConfigMode = "check" | "receive" | "find" | "practice";

export function ConfigSaveVerification({ label }: { label: Label }) {
  const [mode, switchMode] = useState<ConfigMode>("check");
  return <details id="ca-config-save">
    <summary>{label("核对 ConfigCenter 配置保存", "Check a ConfigCenter save")}</summary>
    <div className="ca-actions">
      <button type="button" onClick={() => switchMode(mode === "receive" ? "check" : "receive")}>
        {mode === "receive" ? label("返回逐件调查", "Back to individual checks") : label("接收已有调查记录", "Receive a review record")}
      </button>
      <button type="button" onClick={() => switchMode(mode === "find" ? "check" : "find")}>
        {mode === "find" ? label("返回逐件调查", "Back to individual checks") : label("按补交清单找文件", "Find requested files")}
      </button>
    </div>
    <ConfigSaveTask label={label} mode={mode} />
  </details>;
}

export function ConfigSaveTask({ mode, label }: { mode: ConfigMode; label: Label }) {
  if (mode === "find") return <SupplementFinder label={label} />;
  const explain = (reason: string) => label(...(reasons.get(reason) ?? [reason, reason] as Translation));
  if (mode === "practice") return <ConfigPractice label={label} explain={explain} />;
  if (mode === "receive") return <ConfigSaveReceiver label={label} explain={explain} />;
  return <CheckOriginals label={label} explain={explain} />;
}

function CheckOriginals({ label, explain }: { label: Label; explain: (reason: string) => string }) {
  const [check, setCheck] = useState<Check | null>(null);
  const [hasSnapshot, setHasSnapshot] = useState(false);
  const [handoff, setHandoff] = useState<ConfigSaveHandoff | null>(null);
  const [fieldsVersion, setFieldsVersion] = useState(0);
  const [slots, setSlots] = useState(1);
  function resizeSlots(count: number) {
    clearResult();
    setSlots(count);
  }
  const [invalidHandoff, setInvalidHandoff] = useState(false);
  const [handoffFileStatus, setHandoffFileStatus] = useState<string | null>(null);
  const active = useRef<AbortController | null>(null);
  const handoffRead = useRef(0);
  useEffect(() => () => {
    active.current?.abort();
    handoffRead.current += 1;
  }, []);

  function cancelHandoffRead() {
    handoffRead.current += 1;
    setHandoffFileStatus(null);
  }

  function clearResult() {
    active.current?.abort();
    active.current = null;
    setCheck(null);
  }

  function clearSnapshot(form: HTMLFormElement | null) {
    const input = form?.elements.namedItem("snapshot");
    const pin = form?.elements.namedItem("snapshotSha");
    if (pin instanceof HTMLInputElement) pin.value = "";
    if (input instanceof HTMLInputElement) {
      input.value = "";
      input.focus();
    }
    setHasSnapshot(false);
    clearResult();
  }

  function resetFiles(incoming: ConfigSaveHandoff | null) {
    setHandoff(incoming);
    setSlots(1);
    setFieldsVersion(version => version + 1);
    setHasSnapshot(false);
    clearResult();
  }

  function editFields(event: FormEvent<HTMLFormElement>) {
    cancelHandoffRead();
    const name = event.target instanceof HTMLElement ? event.target.getAttribute("name") : null;
    if (name === "handoff" || name === "handoffFile" || name === "handoffFileSha") {
      setInvalidHandoff(false);
      if (handoff) {
        resetFiles(null);
        return;
      }
    }
    clearResult();
  }

  function loadHandoff(form: HTMLFormElement | null) {
    const input = form?.elements.namedItem("handoff");
    if (!(input instanceof HTMLTextAreaElement)) return;
    cancelHandoffRead();
    const incoming = parseConfigSaveHandoff(input.value);
    resetFiles(incoming);
    setInvalidHandoff(!incoming);
  }

  async function loadHandoffFile(form: HTMLFormElement | null) {
    if (!form) return;
    const fields = new FormData(form);
    const file = pickedFile(fields, "handoffFile");
    const anchor = String(fields.get("handoffFileSha") ?? "").trim().toLowerCase();
    const reading = ++handoffRead.current;
    resetFiles(null);
    setInvalidHandoff(false);
    if (!file) return setHandoffFileStatus("HANDOFF_FILE_REQUIRED");
    if (file.size > configSaveHandoffLimit) return setHandoffFileStatus("HANDOFF_FILE_TOO_LARGE");
    if (!fingerprint.test(anchor)) return setHandoffFileStatus("INVALID_FILE_SHA256");
    setHandoffFileStatus("reading");
    try {
      const bytes = await file.arrayBuffer();
      if (reading !== handoffRead.current) return;
      const actual = await evidenceSha256(bytes);
      if (reading !== handoffRead.current) return;
      if (actual !== anchor) return setHandoffFileStatus("FILE_DIGEST_MISMATCH");
      const incoming = parseConfigSaveHandoff(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
      resetFiles(incoming);
      setHandoffFileStatus(incoming ? null : "INVALID_HANDOFF_FILE");
    } catch {
      if (reading === handoffRead.current) setHandoffFileStatus("INVALID_HANDOFF_FILE");
    }
  }

  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (handoffFileStatus === "reading") return;
    clearResult();
    const fields = new FormData(event.currentTarget);
    const field = (name: string) => String(fields.get(name) ?? "").trim();
    const number = handoff?.requestNumber ?? field("requestNumber");
    const intent = pickedFile(fields, "intent");
    const intentSha = handoff?.intentSha256 ?? field("intentSha").toLowerCase();
    const snapshot = pickedFile(fields, "snapshot");
    const snapshotSha = handoff ? handoff.snapshotSha256 ?? "" : field("snapshotSha").toLowerCase();
    const extra = handoff && pickedFile(fields, "additionalSnapshot");
    const extraSha = handoff ? field("additionalSha").toLowerCase() : "";
    const reject = (reason: string, slot?: number) => setCheck({ kind: "error", reason, slot });
    if (!requestNumber.test(number)) return reject("INVALID_REQUEST_NUMBER");
    if (!intent || !fingerprint.test(intentSha)) return reject("INVALID_INTENT");
    if (handoff?.snapshotSha256 && !snapshot) return reject("HANDOFF_SNAPSHOT_REQUIRED");
    if (snapshot ? !fingerprint.test(snapshotSha) : snapshotSha !== "") return reject("INVALID_SNAPSHOT");
    if ([intent, snapshot].some(file => file && file.size > maxFileBytes)) return reject("FILE_TOO_LARGE");
    const series: { file: File; pin: string }[] = [];
    if (handoff && (slots > 1 || extra || extraSha)) {
      for (let i = 1; i <= slots; i++) {
        const file = i === 1 ? extra : pickedFile(fields, "additionalSnapshot" + i);
        const pin = i === 1 ? extraSha : field("additionalSha" + i).toLowerCase();
        if (!file || !fingerprint.test(pin)) return reject("INVALID_ADDITIONAL_SNAPSHOT", i);
        if (file.size > maxFileBytes) return reject("FILE_TOO_LARGE", i);
        series.push({ file, pin });
      }
    }
    if (window.location.origin !== configVerifierOrigin) return reject("VERIFIER_UNAVAILABLE");

    const controller = new AbortController();
    active.current = controller;
    const { signal } = controller;
    setCheck({ kind: "checking" });
    try {
      const originalIntent = await upload(intent, intentSha);
      const initial = snapshot ? await upload(snapshot, snapshotSha) : undefined;
      async function checkFiles(file?: Awaited<ReturnType<typeof upload>>): Promise<Checked> {
        signal.throwIfAborted();
        const body = { requestNumber: number, intent: originalIntent, snapshot: file };
        const { reply, settings } = await verifyConfigSettings(JSON.stringify(body), signal);
        return { result: readResult(reply, number), snapshotSha256: file?.sha256 ?? null, settings: settings[0] };
      }

      async function reviewFiles(note: ConfigSaveHandoff) {
        const body = JSON.stringify({
          handoff: configSaveHandoffText(note), intent: originalIntent.bytes, snapshot: initial?.bytes,
          followUps: await Promise.all(series.map(({ file, pin }) => upload(file, pin))),
        });
        signal.throwIfAborted();
        if (new TextEncoder().encode(body).length > 90_000) { reject("SERIES_TOO_LARGE"); return; }
        const { reply, settings } = await verifyConfigSettings(body, signal);
        if (reply?.status === "REJECTED" && reasons.has(reply.reason)) {
          if (!signal.aborted) reject(reply.reason);
          return;
        }
        return { ...await prepareFollowUps(reply, note, series.map(item => item.pin)), settings };
      }
      if (handoff && series.length > 1) {
        const prepared = await reviewFiles(handoff);
        if (prepared && !signal.aborted) setCheck(prepared);
        return;
      }
      const original = await checkFiles(initial);
      const rechecked = resultHandoff(original, intentSha);
      const handoffMismatch = Boolean(handoff && rechecked && configSaveHandoffText(handoff) !== configSaveHandoffText(rechecked));
      const verified: ResultCheck = { kind: "result", original, intentSha256: intentSha, handoffMismatch };
      if (extra && rechecked && !handoffMismatch && !signal.aborted) {
        try {
          if (initial) {
            // Reuse the exact original bytes. A second standalone verdict cannot detect version conflicts.
            const pair = await reviewFiles(rechecked);
            if (!pair || signal.aborted) return;
            const row = pair.record.rows[1];
            const result = row.snapshotSha256 === undefined
              ? readResult({ status: "REJECTED", file: "snapshot", reason: row.reason }, number)
              : readResult({ ...row, requestNumber: number, beforeVersion: rechecked.beforeVersion }, number);
            verified.extra = { result, snapshotSha256: extraSha, settings: pair.settings[1] };
            if (row.snapshotSha256 !== undefined) verified.pair = pair;
          } else {
            verified.extra = await checkFiles(await upload(extra, extraSha));
          }
        } catch {
          verified.extra = "unavailable";
        }
      }
      if (!signal.aborted) setCheck(verified);
    } catch {
      if (!signal.aborted) reject("VERIFIER_UNAVAILABLE");
    } finally {
      if (active.current === controller) active.current = null;
    }
  }

  const checked = check?.kind === "result" ? check : null;
  const extra = checked?.extra === "unavailable" ? null : checked?.extra;
  const earlierHandoff = checked && resultHandoff(checked.original, checked.intentSha256);
  const laterHandoff = checked && extra && resultHandoff(extra, checked.intentSha256);
  const originalPin = earlierHandoff?.snapshotSha256;
  const sameSnapshot = Boolean(originalPin && originalPin === laterHandoff?.snapshotSha256);
  const handoffMismatch = checked?.handoffMismatch;
  const issues = checked?.pair?.record.issues ?? [];
  const conflict = !sameSnapshot && (issues.length > 0 || laterHandoff?.reason === "CONTRADICTORY_EVIDENCE");
  const summary = conflict || handoffMismatch ? null : sameSnapshot ? earlierHandoff : laterHandoff || earlierHandoff;
  const comparison = Boolean(earlierHandoff && laterHandoff && !sameSnapshot);
  const latestResult = extra?.result ?? checked?.original.result;
  const supplementFailed = Boolean(checked?.extra && !laterHandoff);
  const needsReview = conflict || handoffMismatch || supplementFailed || latestResult?.status === "NEEDS_REVIEW";
  const rollbackConfirmed = !needsReview && latestResult?.status === "CONFIRMED_ROLLED_BACK";
  const inputError = check?.kind === "error" && reasons.get(check.reason);
  const handoffFileError = handoffFileStatus && reasons.get(handoffFileStatus);
  const plainInput = { type: "text", autoComplete: "off", autoCapitalize: "none", spellCheck: false };
  const fileInput = { type: "file", accept: ".json,application/json" };
  return <form className="ca-config-save-form" aria-describedby="ca-config-save-help"
      onSubmit={verify} onChange={editFields}
      onReset={() => { cancelHandoffRead(); resetFiles(null); setInvalidHandoff(false); }}>
      <p id="ca-config-save-help">{label("从可信交接记录取得原请求号和文件摘要。没有只读快照时，可以先核对原意图。",
        "Use the request number and fingerprints from a trusted handoff. You can check the original intent while the snapshot is missing.")}</p>
      <details id="ca-config-save-import">
        <summary>{label("从交接说明载入", "Load from handoff")}</summary>
        <div className="ca-prepared-fields">
          <label>{label("交接说明文件", "Handoff file")}
            <input name="handoffFile" type="file" accept=".txt,text/plain" /></label>
          <label>{label("说明文件可信 SHA-256", "Trusted handoff file SHA-256")}
            <input name="handoffFileSha" {...plainInput} /></label>
        </div>
        <div className="ca-actions"><button type="button" disabled={handoffFileStatus === "reading"}
          onClick={event => void loadHandoffFile(event.currentTarget.form)}>
          {label("载入交接文件", "Load handoff file")}</button></div>
        {handoffFileStatus === "reading" && <p role="status">{label("正在核对交接文件指纹。", "Checking the handoff file fingerprint.")}</p>}
        {handoffFileError && <p role="alert">{label(...handoffFileError)}</p>}
        <label>{label("配置证据交接说明", "Configuration evidence handoff")}
          <textarea name="handoff" rows={4} maxLength={configSaveHandoffLimit + 1} spellCheck={false} /></label>
        <div className="ca-actions"><button type="button" onClick={event => loadHandoff(event.currentTarget.form)}>
          {label("载入交接说明", "Load handoff summary")}</button></div>
        {invalidHandoff && <p role="alert">{label("交接说明格式有误，请粘贴从 RunProof 复制的完整文本。",
          "The handoff text is invalid. Paste the entire summary copied from RunProof.")}</p>}
      </details>
      {handoff && <p role="status">{label("已载入交接的请求号与摘要。请选择交接原件后核验。",
        "Handoff request and fingerprints loaded. Choose the original files to verify.")}{" "}
        {!handoff.snapshotSha256 && label("这份交接只有原意图。", "This handoff contains the original intent only.")}</p>}
      <div className="ca-config-save-fields" key={fieldsVersion}>
        <label>{label("ConfigCenter 原请求号", "Original ConfigCenter request number")}
          <input name="requestNumber" {...plainInput} defaultValue={handoff?.requestNumber} readOnly={!!handoff} /></label>
        <div className="ca-prepared-fields">
          <label>{label("原意图文件", "Original intent file")}<input name="intent" {...fileInput} /></label>
          <label>{label("原意图 SHA-256", "Intent SHA-256")}
            <input name="intentSha" {...plainInput} defaultValue={handoff?.intentSha256} readOnly={!!handoff} /></label>
          {(!handoff || handoff.snapshotSha256) && <>
            <label>{handoff ? label("交接时的快照", "Original handoff snapshot")
              : label("只读快照（可选）", "Read-only snapshot (optional)")}
              <input name="snapshot" {...fileInput} onChange={event => setHasSnapshot(Boolean(event.currentTarget.files?.length))} /></label>
            <label>{label("快照 SHA-256", "Snapshot SHA-256")}
              <input name="snapshotSha" {...plainInput} defaultValue={handoff?.snapshotSha256 ?? undefined} readOnly={!!handoff} /></label>
          </>}
        </div>
        {handoff && <>
          {slots > 1 && <p>{label("按接手顺序添加，各填一份可信指纹。交接原件为 #0。", "Add each file and trusted digest in order. The handoff is #0.")}</p>}
          {Array.from({ length: slots }, (_, index) => <div className="ca-prepared-fields" key={index}>
            <label>{slots === 1 ? label("补充快照（可选）", "Additional snapshot (optional)") : label("补件", "Follow-up") + " #" + (index + 1)}
              <input name={"additionalSnapshot" + (index ? index + 1 : "")} {...fileInput} /></label>
            <label>{slots === 1 ? label("补充快照 SHA-256", "Additional snapshot SHA-256") : "#" + (index + 1) + " SHA-256"}
              <input name={"additionalSha" + (index ? index + 1 : "")} {...plainInput} /></label>
          </div>)}
          <div className="ca-actions">
            {slots < 8 && <button type="button" onClick={() => resizeSlots(slots + 1)}>
              {label("再加一份补件", "Add another snapshot")}</button>}
            {slots > 1 && <button type="button" onClick={() => resizeSlots(slots - 1)}>
              {label("移除最后一份", "Remove last snapshot")}</button>}
          </div>
        </>}
      </div>
      <div className="ca-actions">
        <button type="submit" disabled={check?.kind === "checking" || handoffFileStatus === "reading"}>
          {label("核对配置证据", "Verify configuration evidence")}</button>
        {hasSnapshot && !handoff && <button type="button" onClick={event => clearSnapshot(event.currentTarget.form)}>
          {label("移除快照", "Remove snapshot")}</button>}
        <button type="reset">{label("清空配置证据", "Clear configuration evidence")}</button>
      </div>
      <div role="status">
        {check?.kind === "checking" && label("正在核对已选文件。", "Checking the selected files.")}
        {check?.kind === "series" && <FollowUpResults result={check} label={label} explain={explain} />}
        {conflict && <div className="ca-config-dispute">
          <strong>{label("整笔仍需人工核对", "Manual review needed for this request")}</strong>
          {issues.map((issue, index) => <p key={index}>
            {issue.against === undefined ? (issue.slot ? label("补件", "Supplement") : label("原件", "Original"))
              : label("原件与补件", "Original and supplement")} · {issue.reason === "CONTRADICTORY_EVIDENCE" && issue.against !== undefined
              ? label("同一请求的提交与回滚证据冲突。", "The save and rollback evidence conflict for the same request.")
              : explain(issue.reason)}
          </p>)}
        </div>}
        {checked && <div className={comparison ? "ca-columns" : undefined}
          role={comparison ? "group" : undefined}
          aria-label={comparison ? label("交接与补件的核验对照", "Handoff and additional evidence comparison") : undefined}>
          <ResultEvidence result={checked.original.result} label={label}
            settings={conflict || handoffMismatch || supplementFailed ? null : checked.original.settings}
            title={handoff ? label("交接材料复核", "Handoff recheck") : undefined} />
          {extra && !sameSnapshot && <ResultEvidence result={extra.result} settings={conflict ? null : extra.settings}
            label={label} title={label("补充快照核验", "Additional snapshot check")} />}
        </div>}
        {sameSnapshot && <p>{label("补充文件与已核对的原快照逐字节相同。",
          "The additional file matches the verified original snapshot byte for byte.")}</p>}
        {supplementFailed && <p><strong>{label("补充快照核验失败。交接摘要仅对应已核验的原件。",
          "Additional snapshot verification failed. The handoff summary covers the verified original evidence.")}</strong></p>}
        {needsReview && <p>{label("保留原请求号，暂停再次写入，补齐可信证据后再决定下一步。",
          "Keep the original request number, pause further writes, and obtain trusted evidence before deciding what to do next.")}</p>}
        {conflict && checked?.pair?.file && <div className="ca-config-pair">
          <ReviewDownload file={checked.pair.file} label={label} />
        </div>}
        {rollbackConfirmed && <p>{label("记录此次保存未生效并结束此次调查。再次写入需要单独批准。",
          "Record that this save had no effect and close this investigation. Any further write requires separate approval.")}</p>}
      </div>
      {inputError && <p role="alert">{check?.kind === "error" && check.slot && `#${check.slot} · `}{label(...inputError)}</p>}
      {handoffMismatch && <p role="alert">{label("交接说明里的结论与原件复核不一致。请向交接人重新核对说明。",
        "The reported conclusion differs from this recheck. Confirm the summary with the sender.")}</p>}
      {checked?.extra === "unavailable" && <p role="alert">{label("补充快照暂时无法核验。可重试核验。",
        "The additional snapshot could not be verified. Try verification again.")}</p>}
      {summary && <HandoffSummary title={supplementFailed ? label("原件核验交接摘要", "Verified original evidence handoff summary")
        : laterHandoff && !sameSnapshot ? label("补件交接摘要", "Additional snapshot handoff summary")
          : label("配置保存交接摘要", "ConfigCenter handoff summary")} text={configSaveHandoffText(summary)}
        filePrefix="config-save" label={label} />}
    </form>;
}
