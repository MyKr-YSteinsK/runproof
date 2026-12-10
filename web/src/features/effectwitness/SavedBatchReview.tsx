import { useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { openBatchReport, type SavedBatch } from "./batchReportModel";
import { HandoffSummary } from "./HandoffSummary";

const copy = {
  "zh-CN": {
    title: "查看已保存的批量复核", intro: "打开本机报告和可信指纹，查看保存时的结论。业务证据可在终端从原件重算。",
    file: "批量报告 JSON", pin: "报告 SHA-256", open: "打开报告", loading: "正在核对报告指纹",
    matched: "报告指纹已匹配", manualOnly: "仅显示待人工", manual: "待人工", original: "登记指纹",
    reference: "Reference Agent", config: "ConfigCenter", details: "登记指纹与结论依据",
    effect: "已确认效果", commit: "已确认保存", rollback: "已确认回滚", noManual: "这份报告没有人工待办。",
    countLabel: "笔原请求", badPin: "请输入可信来源提供的 64 位 SHA-256。",
    changed: "文件与提供的指纹不符。", size: "请选择非空且不超过 128 KiB 的报告。",
    invalid: "无法读取这份批量报告。请检查文件格式。",
    handoff: "人工交接摘要", request: "原请求", savedResult: "报告中的结论",
    pause: "保留原请求并暂停相关写入。",
    followUp: {
      readback: "缺少读回。请向原数据维护者取得这笔请求的只读快照或读回原件。",
      witness: "请取得同一原会话的 Witness 和可信指纹。",
      investigation: "请取得这笔原请求的调查 JSON 和可信指纹。",
      source: "请在与原证据匹配的 RunProof 源码版本中重核。",
      conflict: "有互相矛盾的证据。保留两份材料，请业务维护者核对原回执和历史。",
      review: "请用原登记及原件在终端重核，再由业务维护者确认缺口。",
    },
  },
  "en-US": {
    title: "Open a saved batch review", intro: "Use a local report and its trusted fingerprint to read the saved conclusions. Recompute the business evidence from the originals in the terminal.",
    file: "Batch report JSON", pin: "Report SHA-256", open: "Open report", loading: "Checking the report fingerprint",
    matched: "Report fingerprint matched", manualOnly: "Only manual review", manual: "Manual review", original: "Registration SHA-256",
    reference: "Reference Agent", config: "ConfigCenter", details: "Fingerprint and recorded reason",
    effect: "Effect confirmed", commit: "Save confirmed", rollback: "Rollback confirmed", noManual: "This report has no cases for manual review.",
    countLabel: "requests",
    badPin: "Enter the 64-character SHA-256 from your trusted handoff.",
    changed: "The file does not match the supplied fingerprint.", size: "Choose a nonempty report of at most 128 KiB.",
    invalid: "This batch report could not be opened. Check the file format.",
    handoff: "Manual handoff summary", request: "Original request", savedResult: "Recorded conclusion",
    pause: "Keep the original request and pause related writes.",
    followUp: {
      readback: "Readback is missing. Ask the data owner for a read-only snapshot or the original readback for this request.",
      witness: "Obtain the original Witness and trusted fingerprint for this session.",
      investigation: "Obtain the original investigation JSON and its trusted fingerprint for this request.",
      source: "Recheck the original evidence with the matching RunProof source version.",
      conflict: "The evidence conflicts. Keep both copies and ask the maintainer to check the original receipt and history.",
      review: "Recheck the original registration and files in the terminal, then ask the maintainer to review the gap.",
    },
  },
} as const;

export function SavedBatchReview() {
  const { locale } = useI18n();
  const c = copy[locale];
  const label = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const [file, setFile] = useState<File | null>(null);
  const [pin, setPin] = useState("");
  const [report, setReport] = useState<SavedBatch | null>(null);
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [manualOnly, setManualOnly] = useState(false);
  const revision = useRef(0);

  function invalidate() {
    revision.current += 1;
    setReport(null);
    setWaiting(false);
    setError("");
    setManualOnly(false);
  }

  async function open() {
    if (!file) return;
    invalidate();
    const active = revision.current;
    setWaiting(true);
    try {
      const checked = await openBatchReport(file, pin);
      if (revision.current === active) setReport(checked);
    } catch (problem) {
      if (revision.current === active) setError(problem instanceof Error ? problem.message : "INVALID_BATCH_REPORT");
    } finally {
      if (revision.current === active) setWaiting(false);
    }
  }

  const notice = error === "BATCH_REPORT_DIGEST_MISMATCH" ? c.changed
    : error === "INVALID_BATCH_REPORT_SHA256" ? c.badPin : error === "BATCH_REPORT_SIZE" ? c.size : c.invalid;
  const rows = report?.rows.filter(row => !manualOnly || row.manual) ?? [];
  return <section className="wb-panel wb-batch" aria-labelledby="wb-batch">
    <h2 id="wb-batch">{c.title}</h2>
    <p className="wb-note">{c.intro}</p>
    <div className="wb-batch-inputs">
      <label htmlFor="wb-batch-file">{c.file}
        <input id="wb-batch-file" type="file" accept=".json,application/json" onChange={event => {
          invalidate();
          setFile(event.currentTarget.files?.[0] ?? null);
        }} />
      </label>
      <label htmlFor="wb-batch-pin">{c.pin}
        <input id="wb-batch-pin" value={pin} autoComplete="off" spellCheck={false} size={30}
          onChange={event => { invalidate(); setPin(event.currentTarget.value); }} />
      </label>
      <button type="button" disabled={!file || waiting} onClick={() => void open()}>{c.open}</button>
    </div>
    {waiting && <p role="status">{c.loading}</p>}
    {error && <p className="wb-alert" role="alert">{notice}</p>}
    {report && <div className="wb-batch-result">
      <p role="status">{c.matched} · {report.rows.length} {c.countLabel} · {c.manual} {report.manualCount}</p>
      <label><input type="checkbox" checked={manualOnly} onChange={event => setManualOnly(event.currentTarget.checked)} /> {c.manualOnly}</label>
      {rows.length === 0 && <p>{c.noManual}</p>}
      <ul className="wb-batch-rows">
        {rows.map(row => <li key={row.key}>
          <div><strong>{row.tool === "inspect_saved_request" ? c.reference : c.config}</strong> <code>{row.request}</code></div>
          <p>{row.manual ? c.manual : row.status === "CONFIRMED_COMMITTED" ? c.commit
            : row.status === "CONFIRMED_ROLLED_BACK" ? c.rollback : c.effect}</p>
          {row.followUp ? <>
            <p>{c.followUp[row.followUp]} {c.pause}</p>
            <div className="wb-batch-handoff"><HandoffSummary title={c.handoff} label={label} filePrefix={"runproof-" + row.request}
              text={[
                "RunProof · " + c.handoff,
                c.request + " " + row.request,
                c.savedResult + " " + [row.status, row.reason].filter(Boolean).join(" · "),
                c.followUp[row.followUp],
                c.pause,
                c.pin + " " + report.sha256,
                c.original + " " + row.registrationSha256,
              ].join("\n") + "\n"} /></div>
          </> : <details className="wb-source">
            <summary>{c.details}</summary>
            <div><span>{c.original} <code>{row.registrationSha256}</code></span>
              <code>{row.reason ?? row.status}</code></div>
          </details>}
        </li>)}
      </ul>
    </div>}
  </section>;
}
