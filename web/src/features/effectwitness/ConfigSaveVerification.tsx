import { useEffect, useRef, useState, type FormEvent } from "react";
import { requestLocalProduct } from "./productLocalApi";

const localPage = "http://127.0.0.1:4187";
const maxFileBytes = 32 * 1024;
const requestNumber = /^[A-Za-z0-9._-]{1,128}$/;
const fingerprint = /^[a-f0-9]{64}$/;
type Label = (zh: string, en: string) => string;
type Version = string | null;
type Rejected = { status: "REJECTED"; reason: string; file: "intent" | "snapshot" | null };
type Verified = { status: "CONFIRMED_COMMITTED" | "CONFIRMED_ROLLED_BACK" | "NEEDS_REVIEW"; reason: string;
  requestNumber: string; beforeVersion: string; originalVersion: Version; currentVersion: Version };
type Result = Verified | Rejected;
type Check = { kind: "checking" } | { kind: "error"; reason: string } | { kind: "result"; result: Result };
type Translation = [string, string];

const reasons = new Map<string, Translation>([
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
  ["INVALID_FILE_SHA256", ["请核对可信 SHA-256 的格式。", "Check the format of the trusted SHA-256."]],
  ["FILE_DIGEST_MISMATCH", ["文件与可信 SHA-256 不一致。", "The file does not match the trusted SHA-256."]],
  ["FILE_TOO_LARGE", ["每份文件最多 32 KiB。", "Each file may be at most 32 KiB."]],
  ["MALFORMED_EVIDENCE", ["文件格式有误，请核对交接原件。", "The file format is invalid. Check the original handoff files."]],
  ["VERIFIER_UNAVAILABLE", ["本机核验暂不可用。请从 RunProof 源码启动本机调查页，或按手册用终端核验。",
    "Local verification is unavailable. Start the investigation page from the RunProof checkout or use the terminal verifier in the runbook."]],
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
    const { requestNumber, beforeVersion, originalVersion, currentVersion } = value as Partial<Verified>;
    const version = (v: unknown): v is string => typeof v === "string" && /^[1-9][0-9]{0,18}$/.test(v);
    if ((value.status === "CONFIRMED_COMMITTED" || value.status === "CONFIRMED_ROLLED_BACK" || value.status === "NEEDS_REVIEW")
        && requestNumber === number && version(beforeVersion) && (originalVersion === null || version(originalVersion))
        && (currentVersion === null || version(currentVersion))) {
      return { status: value.status, reason: value.reason, requestNumber, beforeVersion, originalVersion, currentVersion };
    }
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

export function ConfigSaveVerification({ label }: { label: Label }) {
  const [check, setCheck] = useState<Check | null>(null);
  const [hasSnapshot, setHasSnapshot] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);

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

  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    clearResult();
    const fields = new FormData(event.currentTarget);
    const number = String(fields.get("requestNumber")).trim();
    const intent = pickedFile(fields, "intent");
    const intentSha = String(fields.get("intentSha")).trim().toLowerCase();
    const snapshot = pickedFile(fields, "snapshot");
    const snapshotSha = String(fields.get("snapshotSha")).trim().toLowerCase();
    const reject = (reason: string) => setCheck({ kind: "error", reason });
    if (!requestNumber.test(number)) return reject("INVALID_REQUEST_NUMBER");
    if (!intent || !fingerprint.test(intentSha)) return reject("INVALID_INTENT");
    if (snapshot ? !fingerprint.test(snapshotSha) : snapshotSha !== "") return reject("INVALID_SNAPSHOT");
    if (intent.size > maxFileBytes || (snapshot && snapshot.size > maxFileBytes)) return reject("FILE_TOO_LARGE");
    if (window.location.origin !== localPage) return reject("VERIFIER_UNAVAILABLE");

    const controller = new AbortController();
    active.current = controller;
    const { signal } = controller;
    setCheck({ kind: "checking" });
    try {
      const body = { requestNumber: number, intent: await upload(intent, intentSha),
        ...(snapshot ? { snapshot: await upload(snapshot, snapshotSha) } : {}) };
      const response = await requestLocalProduct("/config-save/verify", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
        redirect: "error", credentials: "omit", signal,
      });
      const result = readResult(await response.json(), number);
      if (!signal.aborted) setCheck({ kind: "result", result });
    } catch {
      if (!signal.aborted) reject("VERIFIER_UNAVAILABLE");
    } finally {
      if (active.current === controller) active.current = null;
    }
  }

  const result = check?.kind === "result" ? check.result : null;
  const reason = check?.kind === "error" ? check.reason : result?.reason;
  const explanation = reason && reasons.get(reason);
  const unknownVersion = label("未核实", "Unverified");
  const plainInput = { type: "text", autoComplete: "off", autoCapitalize: "none", spellCheck: false };
  return <details id="ca-config-save">
    <summary>{label("核对 ConfigCenter 配置保存", "Check a ConfigCenter save")}</summary>
    <form className="ca-config-save-form" aria-describedby="ca-config-save-help"
      onSubmit={verify} onChange={clearResult} onReset={() => { setHasSnapshot(false); clearResult(); }}>
      <p id="ca-config-save-help">{label("从可信交接记录取得原请求号和文件摘要。没有只读快照时，可以先核对原意图。",
        "Use the request number and fingerprints from a trusted handoff. You can check the original intent while the snapshot is missing.")}</p>
      <label>{label("ConfigCenter 原请求号", "Original ConfigCenter request number")}
        <input name="requestNumber" {...plainInput} /></label>
      <div className="ca-prepared-fields">
        <label>{label("原意图文件", "Original intent file")}<input name="intent" type="file" accept=".json,application/json" /></label>
        <label>{label("原意图 SHA-256", "Intent SHA-256")}<input name="intentSha" {...plainInput} /></label>
        <label>{label("只读快照（可选）", "Read-only snapshot (optional)")}
          <input name="snapshot" type="file" accept=".json,application/json"
            onChange={event => setHasSnapshot(Boolean(event.currentTarget.files?.length))} /></label>
        <label>{label("快照 SHA-256", "Snapshot SHA-256")}<input name="snapshotSha" {...plainInput} /></label>
      </div>
      <div className="ca-actions">
        <button type="submit" disabled={check?.kind === "checking"}>{label("核对配置证据", "Verify configuration evidence")}</button>
        {hasSnapshot && <button type="button" onClick={event => clearSnapshot(event.currentTarget.form)}>
          {label("移除快照", "Remove snapshot")}</button>}
        <button type="reset">{label("清空配置证据", "Clear configuration evidence")}</button>
      </div>
      <div role="status">
        {check?.kind === "checking" && label("正在核对已选文件。", "Checking the selected files.")}
        {result && result.status !== "REJECTED" && <div className="ca-effect">
          <p><strong>{label(...statuses[result.status])}</strong> · <code>{result.requestNumber}</code></p>
          {explanation && <p>{label(...explanation)}</p>}
          <dl>
            <div><dt>{label("保存前版本", "Version before save")}</dt><dd>{result.beforeVersion}</dd></div>
            <div><dt>{label("原请求保存版本", "Version saved by this request")}</dt>
              <dd>{result.originalVersion ?? (result.status === "CONFIRMED_ROLLED_BACK" ? label("未产生", "None") : unknownVersion)}</dd></div>
            <div><dt>{label("快照采集时版本", "Version at snapshot time")}</dt><dd>{result.currentVersion ?? unknownVersion}</dd></div>
          </dl>
          {result.status === "NEEDS_REVIEW" && <p>{label("保留原请求号，暂停再次写入，补齐可信证据后再决定下一步。",
            "Keep the original request number, pause further writes, and obtain trusted evidence before deciding what to do next.")}</p>}
        </div>}
      </div>
      {explanation && (check?.kind === "error" || result?.status === "REJECTED") && <p role="alert">
        {result?.status === "REJECTED" && <><strong>{label(...statuses.REJECTED)}</strong>{" · "}
          {result.file === "snapshot" ? label("快照", "Snapshot") : result.file === "intent" ? label("原意图", "Intent") : null}{" "}</>}
        {label(...explanation)}
      </p>}
    </form>
  </details>;
}
