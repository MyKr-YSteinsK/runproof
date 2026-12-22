import { useState } from "react";
import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { batchCommand, batchProgress, maxBatches, previewContribution, type Contribution } from "./sessionBatchModel";
import type { RequestFile } from "./sessionFolderModel";

export function SessionBatches({ request }: { request: RequestFile }) {
  const { locale } = useI18n();
  const zh = locale === "zh-CN";
  const l = (cn: string, en: string) => zh ? cn : en;
  const [batches, setBatches] = useState<Contribution[]>([]);
  const [files, setFiles] = useState<File[]>([]);
  const [pin, setPin] = useState("");
  const [busy, setBusy] = useState(false);
  const [generation, setGeneration] = useState(0);
  const messages = {
    pin: l("未找到匹配这项指纹的批次清单。", "No batch manifest matches that digest."),
    files: l("请检查文件名、重复件、大小和目录层级。", "Check names, duplicates, sizes and folder depth."),
    unexpected: l("没有请求的原件或混入了单外文件。", "Missing requested originals or unexpected files."),
    mismatch: l("这批文件不齐或对应另一张缺件单。", "The batch is incomplete or belongs to a different request."),
  };
  const [error, setError] = useState<keyof typeof messages>();
  function reset() {
    setPin("");
    setFiles([]);
    setError(undefined);
    setGeneration(value => value + 1);
  }
  async function add() {
    setBusy(true);
    try {
      const result = await previewContribution(files, pin, request);
      if (result.error) setError(result.error);
      else {
        setBatches(current => [...current, result.batch]);
        reset();
      }
    } catch {
      setError("files");
    } finally {
      setBusy(false);
    }
  }
  const { count, rows, remaining } = batchProgress(request, batches);
  const pending = busy || files.length || pin;
  const command = !pending && batchCommand(request, batches, zh, remaining.length === 0);
  return <details className="wb-session-batches">
    <summary>{l("分批接收多位保管人的补件", "Collect batches from multiple custodians")}</summary>
    <p>{l("每次选择一批中的全部文件，包括 batch.json。单独核对保管人提供的批次 SHA-256。关闭页面会清空预览，请保留各批原件。",
      "Select every file in one batch, including batch.json. Use the separately supplied batch SHA-256. Keep all batches. Closing the page clears this preview.")}</p>
    <div className="wb-batch-inputs">
      <label>{l("本批全部文件", "All files in this batch")}
        <input key={generation} type="file" multiple disabled={busy} onChange={e => {
          setFiles(Array.from(e.target.files ?? [])); setError(undefined);
        }} /></label>
      <label>{l("批次清单 SHA-256", "Batch manifest SHA-256")}
        <input type="text" spellCheck={false} value={pin} disabled={busy} onChange={e => {
          setPin(e.target.value); setError(undefined);
        }} /></label>
      <button type="button" disabled={busy || !files.length || !pin.trim() || rows.length >= maxBatches}
        onClick={add}>{l("核对并加入本批", "Check and add batch")}</button>
      {!!pending && <button type="button" disabled={busy} onClick={reset}>{l("取消本批", "Discard selection")}</button>}
    </div>
    {error && <p className="wb-alert" role="alert">{l("本批未加入。", "Batch not added. ")}{messages[error]}</p>}
    <div className="wb-collection-progress" role="status">
      <strong>{l("已匹配原件", "Originals matched")} {count}/{request.missing.length}</strong>
      <progress aria-label={l("已匹配原件", "Originals matched")} value={count} max={request.missing.length} />
      {remaining.length ? l("仍缺", "Missing") + " " + remaining.length
        : l("已收齐，仍需终端重算", "Complete. Offline rebuild required.")}
    </div>
    {rows.map((row, i) => <div key={i} className="wb-collection-row">
      <details>
        <summary>{l("第 " + (i + 1) + " 批", "Batch " + (i + 1))} · {l("新增", "Added")} {row.added.length}
          {" · "}{l("重复", "Duplicates")} {row.duplicates.length} · <code>{row.pin.slice(0, 12)}</code></summary>
        <p>SHA-256 <code>{row.pin}</code></p>
        {row.added.map(hash => <p key={hash}>{l("新增", "Added")} <code>{hash}</code></p>)}
        {row.duplicates.map(hash => <p key={hash}>{l("重复", "Duplicate")} <code>{hash}</code></p>)}
      </details>
      <button type="button" disabled={busy} onClick={() => setBatches(current => current.filter((_, n) => n !== i))}>
        {l("移除第 " + (i + 1) + " 批", "Remove batch " + (i + 1))}</button>
    </div>)}
    {rows.length >= maxBatches && <p>{l("已达 32 批，请移除重复批次。", "32 batches reached. Remove repeated batches.")}</p>}
    {remaining.length > 0 && <ul>{remaining.map(item => <li key={item.sha256}>
      {item.role === "witness" ? l("原凭证", "Witness") : l("调查", "Investigation")}
      {" · "}{zh ? { before: "仅旧版", review: "仅新版", both: "两版共用" }[item.version] : item.version}
      {" · "}<code>{item.sha256}</code>
    </li>)}</ul>}
    {command && <CopyVerificationCommand key={command} command={command} label={l} previewAfterButton
      copyLabel={remaining.length ? l("复制进度核验命令", "Copy progress check") : l("复制分批复原命令", "Copy batch restore command")} />}
  </details>;
}
