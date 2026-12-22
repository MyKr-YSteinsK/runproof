import { useState } from "react";
import { useI18n } from "../../i18n";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { batchCommand, batchProgress, compareProgress, maxBatches, openProgress, previewContribution,
  type Contribution, type Previous } from "./sessionBatchModel";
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
  const [previousFile, setPreviousFile] = useState<File>();
  const [digest, setDigest] = useState("");
  const [previous, setPrevious] = useState<Previous>();
  const [rejected, setRejected] = useState(false);
  const [revision, setRevision] = useState(0);
  async function loadPrevious() {
    if (!previousFile) return;
    setBusy(true);
    try {
      setPrevious(await openProgress(previousFile, digest, request));
      setRejected(false);
    } catch {
      setPrevious(undefined);
      setRejected(true);
    } finally {
      setBusy(false);
    }
  }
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
  const pending = busy || files.length || pin || ((previousFile || digest) && !previous);
  const complete = remaining.length === 0;
  const command = !pending && (complete || !previous) && batchCommand(request, batches, zh, complete);
  const compare = !pending && previous && batchCommand(request, batches, zh, false, previous.pin);
  const save = !pending && batchCommand(request, batches, zh, false, previous?.pin, true);
  const changes = compare && previous && compareProgress(request, previous.batches, batches);
  const describe = (item: RequestFile["missing"][number]) =>
    (item.role === "witness" ? l("原凭证", "Witness") : l("调查", "Investigation")) + " · "
    + (zh ? { before: "仅旧版", review: "仅新版", both: "两版共用" }[item.version] : item.version);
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
    {!changes && remaining.length > 0 && <ul>{remaining.map(item => <li key={item.sha256}>
      {describe(item)} · <code>{item.sha256}</code>
    </li>)}</ul>}
    <section className="wb-shift">
      <h4>{l("换班核对", "Shift handoff")}</h4>
      <p>{l("可选。选上次由终端保存的进度记录，另行核对其指纹。只统计这次提交的原件。",
        "Optional. Select the previous terminal receipt and its independently supplied digest. Only files presented now count.")}</p>
      <div className="wb-batch-inputs">
        <label>{l("上次进度记录", "Previous receipt")}
          <input key={revision} type="file" disabled={busy} onChange={e => {
            setPreviousFile(e.target.files?.[0]); setPrevious(undefined); setRejected(false); setDigest("");
          }} /></label>
        <label>{l("进度记录 SHA-256", "Receipt SHA-256")}
          <input type="text" spellCheck={false} disabled={busy} value={digest} onChange={e => {
            setDigest(e.target.value); setPrevious(undefined); setRejected(false);
          }} /></label>
        <button type="button" disabled={busy || !previousFile || !digest.trim() || !!previous}
          onClick={loadPrevious}>{l("对照上次记录", "Compare previous receipt")}</button>
        {(previousFile || digest) && <button type="button" disabled={busy} onClick={() => {
          setPreviousFile(undefined); setDigest(""); setPrevious(undefined); setRejected(false); setRevision(v => v + 1);
        }}>{l("清除上次记录", "Clear previous receipt")}</button>}
      </div>
      {rejected && <p className="wb-alert" role="alert">{l("记录未通过核对。检查原文件、指纹和缺件单。", "Check receipt bytes, digest and request.")}</p>}
      {changes && <>
        <p>{l("按原件指纹对照。未交可能是漏选，先找原件。重新分批也会改变批次指纹。",
          "Compared by digest. Check for omitted files. Regrouping files also changes batch digests.")}</p>
        {([
          [l("上次有，本次未交", "Not presented again"), changes.absent],
          [l("两次都缺", "Missing both times"), changes.missing],
          [l("本次新增", "New this time"), changes.added],
          [l("两次都有", "Present both times"), changes.retained],
        ] as const).map(([label, items]) => <details key={label} open={items === changes.absent && !!items.length}>
          <summary>{label} · {items.length}</summary>
          {items.map(item => <p key={item.sha256}>{describe(item)} <code>{item.sha256}</code></p>)}
        </details>)}
        {([[l("未再提交的批次", "Absent batch manifests"), changes.absentBatches],
          [l("新批次", "New batch manifests"), changes.newBatches]] as const).map(([label, pins]) =>
          <details key={label}><summary>{label} · {pins.length}</summary>
            {pins.map(hash => <p key={hash}><code>{hash}</code></p>)}
          </details>)}
      </>}
    </section>
    {compare && <CopyVerificationCommand key={compare} command={compare} label={l} previewAfterButton
      copyLabel={l("复制换班核验命令", "Copy shift check")} />}
    {save && <details>
      <summary>{l("给下一班保存进度", "Save progress for the next shift")}</summary>
      <p>{l("用终端执行命令，保留输出的 JSON 和原件。另行传递本次记录 SHA-256。", "Run in the terminal. Keep the JSON and originals. Share the printed digest separately.")}</p>
      <CopyVerificationCommand key={save} command={save} label={l} previewAfterButton
        copyLabel={l("复制保存进度命令", "Copy save command")} />
    </details>}
    {command && <CopyVerificationCommand key={command} command={command} label={l} previewAfterButton
      copyLabel={remaining.length ? l("复制进度核验命令", "Copy progress check") : l("复制分批复原命令", "Copy batch restore command")} />}
  </details>;
}
