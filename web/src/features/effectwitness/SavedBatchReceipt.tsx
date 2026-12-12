import { useLayoutEffect, useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { batchEvidenceGuidance } from "./batchEvidenceGuidance";
import { openBatchManualReceipt, type SavedManualReceipt } from "./batchReceiptModel";
import type { ReceiptSource } from "./batchReceiptModel";
import { CopyVerificationCommand } from "./CopyVerificationCommand";

const copy = {
  "zh-CN": {
    title: "核对人工接手回执", file: "回执 JSON", pin: "回执 SHA-256", open: "核对回执", loading: "正在核对回执",
    matched: (count: number, total: number) => `回执已匹配 · ${total} 项中的 ${count} 项有接手记录`,
    wrong: "回执与提供的指纹不符。", wrongBatch: "回执对应另一份交接。", invalid: "无法核对这份回执，请检查文件和可信指纹。",
    terminal: "在终端用原件复核回执", button: "复制回执核验命令",
  },
  "en-US": {
    title: "Check a manual handoff receipt", file: "Receipt JSON", pin: "Receipt SHA-256", open: "Check receipt", loading: "Checking the receipt",
    matched: (count: number, total: number) => `Receipt matched · ${count} of ${total} requests recorded as handed over`,
    wrong: "The receipt does not match the supplied fingerprint.", wrongBatch: "The receipt belongs to a different handoff.",
    invalid: "The receipt could not be checked. Verify the file and its trusted fingerprint.",
    terminal: "Recheck the receipt with the original evidence in the terminal", button: "Copy the receipt verification command",
  },
} as const;

export function SavedBatchReceipt({ batch, progress, onReceipt }: {
  onReceipt?: (result: SavedManualReceipt | null) => void;
  batch: ReceiptSource;
  progress?: (result: SavedManualReceipt) => React.ReactNode;
}) {
  const id = progress ? "wb-earlier-receipt" : "wb-manual-receipt";
  const { locale } = useI18n();
  const c = copy[locale];
  const label = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const [file, setFile] = useState<File | null>(null);
  const [pin, setPin] = useState("");
  const [result, setResult] = useState<SavedManualReceipt | null>(null);
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState(false);
  const revision = useRef(0);
  useLayoutEffect(() => () => { revision.current += 1; }, []);

  function invalidate() {
    revision.current += 1;
    setResult(null);
    onReceipt?.(null);
    setError("");
    setWaiting(false);
  }

  async function open() {
    if (!file) return;
    invalidate();
    const active = revision.current;
    setWaiting(true);
    try {
      const checked = await openBatchManualReceipt(file, pin, batch);
      if (active === revision.current) {
        setResult(checked);
        onReceipt?.(checked);
      }
    } catch (problem) {
      if (active === revision.current) setError(problem instanceof Error ? problem.message : "INVALID_BATCH_RECEIPT");
    } finally {
      if (active === revision.current) setWaiting(false);
    }
  }

  const notice = error === "BATCH_RECEIPT_DIGEST_MISMATCH" ? c.wrong
    : error === "BATCH_RECEIPT_SOURCE_MISMATCH" ? c.wrongBatch : c.invalid;
  return <details className="wb-source wb-receipt">
    <summary>{progress ? label("追踪前批人工接手回执", "Track an earlier handoff receipt") : c.title}</summary>
    <div className="wb-batch-inputs">
      <label htmlFor={id}>{c.file}
        <input id={id} type="file" accept=".json,application/json" onChange={event => {
          invalidate();
          setFile(event.currentTarget.files?.[0] ?? null);
        }} />
      </label>
      <label htmlFor={id + "-pin"}>{c.pin}
        <input id={id + "-pin"} value={pin} autoComplete="off" spellCheck={false} onChange={event => {
          invalidate();
          setPin(event.currentTarget.value);
        }} />
      </label>
      <button type="button" disabled={!file || waiting} onClick={() => void open()}>{c.open}</button>
    </div>
    {waiting && <p role="status">{c.loading}</p>}
    {error && <p role="alert" className="wb-alert">{notice}</p>}
    {result && <>
      <p role="status">{c.matched(result.selected.length, batch.manualCount)}</p>
      {progress ? progress(result) : <><ul>{result.selected.map(item => <li key={item.key}>
        {item.tool === "inspect_config_save" ? "ConfigCenter" : "Reference Agent"} <code>{item.request}</code>
      </li>)}</ul>
      <p>{batchEvidenceGuidance[locale].pause}</p>
      <details className="wb-receipt-command">
        <summary>{c.terminal}</summary>
        <CopyVerificationCommand label={label} copyLabel={c.button} command={[
          `$runProofIncoming = (Read-Host '${label("收件目录", "Received directory")}').Trim().Trim('"')`,
          `$runProofReceipt = (Read-Host '${label("回执文件", "Receipt file")}').Trim().Trim('"')`,
          `& $py -E -S -B -X utf8 -m integrations.openjiuwen.manual_receipt verify --index-sha256 '${batch.indexSha256}' --receipt $runProofReceipt --receipt-sha256 '${result.sha256}' -- $runProofIncoming`,
        ].join("\n")} />
      </details></>}
    </>}
  </details>;
}
