import { useRef, useState } from "react";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { rowDescription } from "./receiptTrace";
import { OriginalPicker, WitnessFiles, InvestigationFile, MissingOriginals } from "./RefundFiles";
import type { Originals } from "./refundOriginals";
import { readRefundAudit, type RefundAudit } from "./refundAuditModel";
import { examCommand, type Exam } from "./sessionSuiteModel";

export function RefundReadback({ exam, zh }: { exam: Exam; zh: boolean }) {
  const l = (cn: string, en: string) => zh ? cn : en;
  const generation = useRef(0);
  const [file, setFile] = useState<File>();
  const [pin, setPin] = useState("");
  const [result, setResult] = useState<RefundAudit>();
  const [originals, setOriginals] = useState<Originals>();
  const [error, setError] = useState(false);
  const command = examCommand(exam, zh, true);
  function clear() {
    generation.current++;
    setError(false);
    setResult(undefined);
    setOriginals(undefined);
  }
  async function show() {
    if (!file) return;
    clear();
    const id = generation.current;
    try {
      const report = await readRefundAudit(file, pin, exam);
      if (generation.current === id) setResult(report);
    } catch {
      if (generation.current === id) setError(true);
    }
  }
  if (!command) return null;
  const labels = { MATCH: l("匹配", "Match"), MISSED_HOLD: l("漏拦", "Missed hold"), DIFFERENCES: l("有偏差", "Differences") };
  return <details className="wb-readback">
    <summary>{l("从答卷追查退款分歧", "Trace refund disagreements")}</summary>
    <p>{l("先在终端核对原件，再用终端输出的指纹查看私有报告。请勿把报告发给答题方。",
      "Verify originals in the terminal. Use its digest to view the private report. Keep it away from respondents.")}</p>
    <CopyVerificationCommand key={command} command={command} label={l} previewAfterButton
      copyLabel={l("复制退款核对命令", "Copy refund audit command")} />
    <div className="wb-batch-inputs">
      <label>{l("退款核对报告", "Refund audit report")}
        <input type="file" onChange={e => { clear(); setFile(e.target.files?.[0]); setPin(""); }} /></label>
      <label>{l("终端报告 SHA-256", "Report SHA-256 from terminal")}
        <input type="text" spellCheck={false} value={pin} onChange={e => { clear(); setPin(e.target.value); }} /></label>
      <button type="button" disabled={!file || !pin.trim()} onClick={show}>{l("查看退款分歧", "Show refund evidence")}</button>
    </div>
    {error && <p role="alert">{l("请核对报告、指纹、登记和答卷顺序。网页最多读取 8 MiB。", "Check the report, digest, registry and reply order. Browser limit 8 MiB.")}</p>}
    {result && <>
      <p role="status">{l("按退款题位统计，漏拦优先。同一笔可以有多道题。匹配不授权重试。",
        "Refund positions, missed holds first. Multiple questions may concern one refund. A match never authorizes retry.")}</p>
      {result.versions.map(v => <p key={v.version}><strong>{v.version}</strong> · {l("漏拦", "Missed holds")} {v.missed}
        {" · "}{l("其他答错位置", "Other incorrect positions")} {v.other} · {l("整卷", "Whole reply")} {labels[v.status]}</p>)}
      {!result.refunds.length && <p>{l("没有退款题位。", "No refund positions.")}</p>}
      <p>{l("初查和复查表示清单归属，不能推断实际发生顺序。问号表示没有可用值。收据按行展示，不相加。",
        "Selections do not prove event order. A question mark means unavailable. Receipt amounts are listed separately.")}</p>
      {result.refunds.length > 0 && (result.refunds[0].witnesses
        ? <OriginalPicker rows={result.refunds} onSelect={setOriginals} l={l} />
        : <p>{l("旧报告没有原凭证指纹。请用上方命令另存新版报告。", "Run the command above to include Witness digests in a new report.")}</p>)}
      {result.refunds.map(r => <details key={r.id} className={r.outcomes.includes("MISSED_HOLD") ? "wb-suite-attention" : ""}>
        <summary>{r.case} · {r.id} · {r.outcomes.map((o, i) => result.versions[i].version + " " + labels[o]).join(" · ")}
          {originals && <MissingOriginals row={r} files={originals} l={l} />}</summary>
        <p>{l("操作", "Operation")} <code>{r.operation}</code> · {l("记录", "Record")} <code>{r.record_sha256}</code></p>
        <WitnessFiles row={r} files={originals} l={l} />
        {!r.observations.length && <p>{l("无调查读回。", "No saved investigation.")}</p>}
        {r.observations.map((o, index) => <section key={o.sha256} data-investigation={o.sha256}>
          <strong>[{index + 1}] {o.selections.map(s => s === "before" ? l("初查", "Before") : l("复查", "Review")).join(" + ")}</strong>
          <p>{l("执行", "Execution")} {o.execution} · {l("订单", "Order")} {o.order} · {l("收据", "Receipts")} {o.receipts.join(" / ") || "?"}</p>
          {o.receipt_trace ? <>
            {o.receipt_trace.same_report_as && <p>{l("调查内容相同，参见第 " + o.receipt_trace.same_report_as + " 份",
              "Same report content as observation " + o.receipt_trace.same_report_as)}</p>}
            {!o.receipt_trace.available ? <p>{l("无可用读回", "Readback unavailable")}</p>
              : !o.receipt_trace.rows.length ? <p>{l("读回中没有收据", "No receipts in readback")}</p>
              : <ul>{o.receipt_trace.rows.map((row, i) => <li key={i}>
                <strong>#{i + 1} {o.receipts[i]}</strong> · {rowDescription(row, i + 1, zh)}
              </li>)}</ul>}
          </> : <p>{l("旧报告不含收据行，请用上方命令重新核对。", "For individual rows, rerun the command above.")}</p>}
          <p>{[o.effect, ...o.gaps, ...o.changes].join(" · ")}</p>
          <p>{l("调查 SHA-256", "Investigation SHA-256")} <code>{o.sha256}</code></p>
          {originals && <InvestigationFile row={r} pin={o.sha256} files={originals} zh={zh} l={l} />}
        </section>)}
      </details>)}
    </>}
  </details>;
}
