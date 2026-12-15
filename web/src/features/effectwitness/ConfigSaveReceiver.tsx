import { useEffect, useRef, useState, type FormEvent } from "react";
import { FollowUpResults } from "./ConfigFollowUps";
import { folderCommand, readReceipt, type Receipt } from "./configReceipt";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { evidenceSha256, requestLocalProduct } from "./productLocalApi";

type Label = (zh: string, en: string) => string;

export function ConfigSaveReceiver({ label, explain }: { label: Label; explain: (reason: string) => string }) {
  const [pins, setPins] = useState({ record: "", handoff: "" });
  const [files, setFiles] = useState<File[]>([]);
  const [result, setResult] = useState<Receipt>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const command = folderCommand(pins.record, pins.handoff, label("zh", "en") === "zh");
  const roles = {
    intent: label("原意图", "Intent"), snapshot: label("原快照", "Original snapshot"),
    record: label("调查记录", "Review record"), handoff: label("交接说明", "Handoff"),
    followUp: label("补件", "Follow-up"),
  };
  const role = (item: Receipt["missing"][number]) =>
    roles[item.role] + (item.slot === undefined ? "" : " #" + item.slot);
  function clear() {
    active.current?.abort();
    active.current = null;
    setBusy(false);
    setError("");
    setResult(undefined);
  }

  function editFiles(next: File[]) {
    clear();
    if (next.length > 16) return setError(label("最多选 16 份，已保留原选择。", "Choose up to 16 files. Previous selection kept."));
    if (next.some(file => file.size > 32768)) return setError(label(
      "每份文件最多 32 KiB，已保留原选择。", "Each file must be at most 32 KiB. Previous selection kept."));
    setFiles(next);
  }

  async function verify(event: FormEvent) {
    event.preventDefault();
    clear();
    if (!command || !files.length) return;
    if (window.location.origin !== "http://127.0.0.1:4187") return setError(explain("VERIFIER_UNAVAILABLE"));
    const controller = new AbortController();
    active.current = controller;
    const { signal } = controller;
    setBusy(true);
    try {
      const inputs = await Promise.all(files.map(async file => {
        const bytes = await file.arrayBuffer();
        const sha256 = await evidenceSha256(bytes);
        let binary = "";
        for (const byte of new Uint8Array(bytes)) binary += String.fromCharCode(byte);
        return { bytes, sha256, encoded: btoa(binary) };
      }));
      signal.throwIfAborted();
      const body = JSON.stringify({ receive: {
        recordSha256: pins.record, handoffSha256: pins.handoff, files: inputs.map(file => file.encoded),
      } });
      if (body.length > 90_000) return setError(explain("SERIES_TOO_LARGE"));
      const response = await requestLocalProduct("/config-save/verify", {
        method: "POST", headers: { "Content-Type": "application/json" }, body, signal, redirect: "error", credentials: "omit",
      });
      const reply = await response.json();
      signal.throwIfAborted();
      if (reply?.status === "REJECTED") return setError(label(
        "原件与记录未能相互印证。暂停写入，核对说明、记录和对应材料。",
        "Verification rejected. Pause writes and check the handoff, record and original files."));
      setResult(readReceipt(reply, inputs, pins.record, pins.handoff));
    } catch {
      if (!signal.aborted) setError(label("本机未能完成复核。保留文件，使用下方命令独立核对。",
        "Local verification could not finish. Keep the files and use the command below."));
    } finally {
      if (active.current === controller) {
        active.current = null;
        setBusy(false);
      }
    }
  }

  return <form className="ca-config-save-form ca-receiver" onSubmit={verify}>
    <p>{label("先填独立取得的两份指纹，再选择调查记录、交接说明、原意图和全部快照。顺序不限，相同内容只需选一份。",
      "Enter both trusted digests. Choose the record, handoff, intent and snapshots in any order. One copy of each is enough.")}</p>
    <div className="ca-prepared-fields">
      {(["record", "handoff"] as const).map(key => <label key={key}>{roles[key]} SHA-256
        <input type="text" autoComplete="off" spellCheck={false} name={key + "Pin"} value={pins[key]}
          onChange={event => { editFiles([]); setPins({ ...pins, [key]: event.target.value.trim().toLowerCase() }); }} />
      </label>)}
    </div>
    {!command && pins.record && pins.handoff && <p role="alert">{label("请填两份不同的完整 SHA-256。", "Enter two distinct SHA-256 digests.")}</p>}
    <label>{label("添加文件，可多选或继续补交", "Add files together or in stages")}
      <input type="file" name="receivedFiles" multiple disabled={!command} onChange={event => {
        const selected = Array.from(event.target.files ?? []);
        event.target.value = "";
        if (selected.length) editFiles([...files, ...selected]);
      }} /></label>
    {files.length > 0 && <ol>{files.map((file, i) => {
      const problem = result?.unexpected.find(item => item.position === i + 1);
      const matched = result?.matched.filter(item => item.position === i + 1);
      return <li key={i}><div><span>{file.name}</span>
        {problem && <strong>{problem.reason === "EXTRA_COPY" ? label("多余副本", "Extra copy") : label("不在清单内或无法读取", "Unlisted or unreadable file")}</strong>}
        {matched?.length ? <span>{matched.map(role).join(" · ")}</span> : null}
        <button type="button" onClick={() => editFiles(files.filter((_, j) => j !== i))}>
          {label("移除", "Remove")} #{i + 1}</button></div></li>;
    })}</ol>}
    <div className="ca-actions">
      <button type="submit" disabled={!command || busy || !files.length}>{label("从原件重算", "Recompute from files")}</button>
      <button type="button" onClick={() => editFiles([])}>{label("清空所选文件", "Clear selected files")}</button>
    </div>
    {error && <p role="alert">{error}</p>}
    <div role="status">
      {busy && label("正在重算。", "Recomputing.")}
      {result && (result.review ? <>
        <p><strong>{label("原件重算与调查记录一致。", "Original files match the review record.")}</strong></p>
        <FollowUpResults result={result.review} label={label} explain={explain} />
      </> : <>
        <p><strong>{label("材料未齐，暂停写入。", "Evidence incomplete. Pause writes.")}</strong>{" "}
          {label("请补齐缺件并移除标出的多余文件，再从原件重算。", "Add missing files, remove extras and recompute.")}</p>
        {result.missing.map(item => <p key={role(item)}>{label("缺少 ", "Missing ")}{role(item)} · <code>{item.sha256}</code></p>)}
      </>)}
    </div>
    {command && <details className="ca-folder-command">
      <summary>{label("在终端核对整个目录", "Check a folder in the terminal")}</summary>
      <p>{label("在源码根目录、离线评审目录或完整包的 app 目录启动 PowerShell。将 $py 设为 CPython 的绝对路径。把这笔请求的材料单独放进一个目录，按提示输入目录路径。",
        "Open PowerShell in the checkout, review folder or full package’s app directory. Set $py to the absolute CPython path. At the prompt, enter the folder containing just this review.")}</p>
      <CopyVerificationCommand key={command} label={label} command={command} previewAfterButton
        copyLabel={label("复制目录复核命令", "Copy folder check")} />
      <p>{label("退出 2 需人工处理，3 表示拒收。补齐后重跑同一条命令。", "Exit 2 requires review, 3 means rejection. Rerun after adding the missing files.")}</p>
    </details>}
  </form>;
}
